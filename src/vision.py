"""Device camera endpoint.

The firmware's `self.camera.take_photo` tool captures a frame, encodes it to
JPEG and POSTs it here as multipart/form-data (`question` + `file`). The
explain URL itself arrives from the MCP `initialize` capabilities we send on
handshake, so this server owns where the photo goes.

We save every photo to disk (proof + replay) and describe it with the local
oMLX vision model, returning the description as the tool result.
"""
import asyncio
import base64
import datetime
import json
import math
import os
import re
import secrets
import shutil
import sys
import time
from contextlib import suppress
from pathlib import Path

import aiohttp
from aiohttp import web

import persona
import proactive
import tools as devtools
import mute

PHOTO_DIR = Path.home() / ".hermes/cache/scratch/esp32-voice/photos"
# `latest` only ever answers an image: snapshot uploads are .jpg, the
# preview_image test path is .png, and raw bodies arrive as .bin.
_IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png")
NOTIFY_DIR = PHOTO_DIR.parent / "notify"
SCREEN_DIR = PHOTO_DIR.parent / "screen"

_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_DEFAULT_UPLOAD_RATE_PER_MIN = 30
_DEFAULT_UPLOAD_MAX_BYTES = 2 << 20
_DEFAULT_PHOTO_MAX_FILES = 100
_DEFAULT_PHOTO_MAX_BYTES = 50 << 20
_DEFAULT_NOTIFY_MAX_FILES = 40
_DEFAULT_NOTIFY_MAX_BYTES = 20 << 20
_DEFAULT_SCREEN_MAX_FILES = 40
_DEFAULT_SCREEN_MAX_BYTES = 20 << 20
_MAX_NOTIFY_TEXT_CHARS = 500
_MAX_MULTIPART_PARTS = 16


def _ffmpeg_bin() -> str:
    mod = sys.modules.get("audio")
    if mod is not None and getattr(mod, "FFMPEG", None):
        return mod.FFMPEG
    return shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"


def _http_base(cfg: dict) -> str:
    ws_url = cfg["server"].get("ws_url", "")
    if ws_url.startswith("wss://"):
        base = "https://" + ws_url[len("wss://"):]
    elif ws_url.startswith("ws://"):
        base = "http://" + ws_url[len("ws://"):]
    else:
        base = ws_url
    return f"{base.rsplit(':', 1)[0]}:{cfg['server']['ota_port']}"


async def _read_multipart_bounded(
    request: web.Request,
    *,
    max_bytes: int,
    want_fields: set[str],
) -> tuple[dict[str, bytes] | None, int | None]:
    """Stream multipart fields with a strict total byte budget across all parts.

    aiohttp's ``request.multipart()`` streams the body and bypasses
    ``client_max_size``, so every part (including unknown/skipped ones) must be
    counted against ``max_bytes``. Returns ``(fields, None)`` on success or
    ``(None, http_status)`` (400 malformed / 413 too large).
    """
    try:
        reader = await request.multipart()
    except (ValueError, AssertionError, aiohttp.ClientError):
        return None, 400
    fields: dict[str, bytes] = {}
    total_bytes = 0
    parts_seen = 0
    try:
        while True:
            part = await reader.next()
            if part is None:
                break
            parts_seen += 1
            if parts_seen > _MAX_MULTIPART_PARTS:
                return None, 400
            keep = part.name in want_fields
            chunks: list[bytes] = []
            while True:
                chunk = await part.read_chunk(65536)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    return None, 413
                if keep:
                    chunks.append(chunk)
            if keep:
                fields[part.name] = b"".join(chunks)
    except (ValueError, AssertionError, aiohttp.ClientError):
        return None, 400
    return fields, None


def _sanitize_log(value, limit: int = 80) -> str:
    text = str(value) if value is not None else "?"
    cleaned = "".join(ch if (" " <= ch <= "~" or ord(ch) >= 0x80) else " " for ch in text)
    return cleaned.strip()[:limit] or "?"


def _safe_child(base_dir: Path, name: str) -> Path | None:
    """Resolve `base_dir / name`, rejecting traversal, hidden files, and symlink escapes."""
    if not isinstance(name, str) or not _SAFE_NAME_RE.fullmatch(name):
        return None
    if name in (".", "..") or ".." in name:
        return None
    try:
        base = base_dir.resolve()
        candidate = (base_dir / name).resolve()
    except OSError:
        return None
    if not candidate.is_relative_to(base) or candidate == base:
        return None
    if not candidate.is_file():
        return None
    return candidate


def _prune_dir(directory: Path, *, max_files: int, max_bytes: int) -> None:
    """Keep disk usage bounded by removing oldest regular files first."""
    if not directory.is_dir():
        return
    entries: list[tuple[float, int, Path]] = []
    for item in directory.iterdir():
        try:
            if not item.is_file() or item.is_symlink():
                continue
            st = item.stat()
            entries.append((st.st_mtime, st.st_size, item))
        except OSError:
            continue
    entries.sort(key=lambda row: row[0])
    total_bytes = sum(row[1] for row in entries)
    count = len(entries)
    for _, size, path in entries:
        if count <= max_files and total_bytes <= max_bytes:
            break
        with suppress(OSError):
            path.unlink()
            count -= 1
            total_bytes -= size


async def _read_json_object(request: web.Request) -> tuple[dict | None, web.Response | None]:
    """Parse a JSON object body, returning a clean 400 response on bad input."""
    try:
        body = await request.json()
    except Exception:
        return None, web.json_response({"ok": False, "error": "invalid json"}, status=400)
    if not isinstance(body, dict):
        return None, web.json_response({"ok": False, "error": "json object required"}, status=400)
    return body, None


async def describe(jpeg: bytes, question: str, cfg: dict) -> str:
    v = cfg["vision"]
    key = os.environ.get(v.get("api_key_env", ""), "") or v.get("api_key", "")
    if not key:
        key_file = Path(v.get("api_key_file", "~/.hermes/keys/omlx.key")).expanduser()
        if key_file.exists():
            key = key_file.read_text().strip()
    prompt = question or "描述这张照片里有什么。"
    prompt += "\n用中文口语回答，40 字以内，不要 markdown、不要列表、不要分点。"
    payload = {
        "model": v["model"],
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {
                    "url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()}},
            ],
        }],
        "max_tokens": 300,
        "temperature": 0.2,
    }
    timeout = aiohttp.ClientTimeout(total=float(v.get("timeout", 60)))
    async with aiohttp.ClientSession(timeout=timeout) as sess:
        async with sess.post(v["base_url"].rstrip("/") + "/chat/completions",
                             json=payload,
                             headers={"Authorization": f"Bearer {key}"}) as resp:
            if resp.status != 200:
                body = await resp.text()
                raise RuntimeError(f"vision http {resp.status}: {body[:200]}")
            data = await resp.json()
    return (data["choices"][0]["message"]["content"] or "").strip()


def _parse_reminder_when(value: str, now: datetime.datetime) -> datetime.datetime | None:
    """`+300s` / `+5m` / `+1h` / ISO8601 -> naive local datetime, or None.

    The server (and proactive) work in naive local wall-clock time, so an aware
    timestamp is converted to local time and stripped; a bare time is taken as
    local. Returning None lets the route answer 400 instead of scheduling a
    reminder at a surprising instant.
    """
    raw = (value or "").strip()
    if not raw:
        return None
    if raw.startswith("+"):
        match = re.fullmatch(r"\+(\d+(?:\.\d+)?)([smhSMH]?)", raw)
        if match is None:
            return None
        amount = float(match.group(1))
        unit = (match.group(2) or "s").lower()
        seconds = amount * {"s": 1, "m": 60, "h": 3600}[unit]
        if seconds <= 0:
            return None
        return now + datetime.timedelta(seconds=seconds)
    try:
        parsed = datetime.datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def make_router(cfg: dict, sessions, tts=None, resample=None, mute_state=None):
    """Return an `app -> None` registrar for the OTA aiohttp app."""

    # The board polls /debug/mute even while its WebSocket is closed. Keep a
    # wake request until the board acknowledges it on a later poll, so an HTTP
    # response lost in transit does not silently discard the command.
    wake_pending: str | None = None
    wake_last_ack: str | None = None

    sec_cfg = cfg.get("security") or {}
    upload_rate_per_min = max(1, int(sec_cfg.get("upload_rate_limit_per_min",
                                                 _DEFAULT_UPLOAD_RATE_PER_MIN)))
    upload_max_bytes = max(4096, int(sec_cfg.get("upload_max_bytes",
                                                 _DEFAULT_UPLOAD_MAX_BYTES)))
    photo_max_files = max(5, int(sec_cfg.get("photo_max_files",
                                             _DEFAULT_PHOTO_MAX_FILES)))
    photo_max_bytes = max(1 << 20, int(sec_cfg.get("photo_max_bytes",
                                                   _DEFAULT_PHOTO_MAX_BYTES)))
    notify_max_files = max(5, int(sec_cfg.get("notify_max_files",
                                              _DEFAULT_NOTIFY_MAX_FILES)))
    notify_max_bytes = max(1 << 20, int(sec_cfg.get("notify_max_bytes",
                                                    _DEFAULT_NOTIFY_MAX_BYTES)))
    upload_hits: dict[str, list[float]] = {}

    def _allow_upload(remote: str) -> bool:
        now = time.monotonic()
        cutoff = now - 60.0
        bucket = [ts for ts in upload_hits.get(remote, ()) if ts >= cutoff]
        if len(bucket) >= upload_rate_per_min:
            upload_hits[remote] = bucket
            return False
        bucket.append(now)
        upload_hits[remote] = bucket
        if len(upload_hits) > 256:
            stale = [k for k, v in upload_hits.items() if not v or v[-1] < cutoff]
            for k in stale:
                upload_hits.pop(k, None)
        return True

    def _catchup_status() -> dict:
        """Queue depth + catch-up counters, without creating a controller."""
        controller = proactive.get_controller()
        if controller is None:
            return {"pending": 0, "missed": 0, "spoken": 0, "last_at": None,
                    "running": False, "last_result": None}
        return controller.catchup_status()

    # B1: the changed decision + persist + catch-up start must be one critical
    # section, otherwise two concurrent `off` calls can both report changed=true.
    mute_switch_lock = asyncio.Lock()

    async def vision_post(request: web.Request) -> web.Response:
        if not request.content_type.startswith("multipart/"):
            return web.json_response({"success": False, "error": "multipart required"}, status=400)
        dev = _sanitize_log(request.headers.get("Device-Id", "?"))
        fields, status = await _read_multipart_bounded(
            request, max_bytes=max(upload_max_bytes, 4 << 20), want_fields={"question", "file"})
        if status == 413:
            return web.json_response({"success": False, "error": "upload too large"}, status=413)
        if fields is None:
            return web.json_response({"success": False, "error": "invalid multipart"}, status=400)
        question = fields.get("question", b"").decode("utf-8", "replace").strip()
        jpeg = fields.get("file", b"")
        if not jpeg:
            print("[vision] empty upload", flush=True)
            return web.json_response({"success": False, "error": "no image"}, status=400)

        PHOTO_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        path = PHOTO_DIR / f"{stamp}-{secrets.token_hex(3)}.jpg"
        path.write_bytes(jpeg)
        _prune_dir(PHOTO_DIR, max_files=photo_max_files, max_bytes=photo_max_bytes)
        print(f"[vision] {len(jpeg)} bytes from {dev} q={question!r} -> {path}",
              flush=True)
        try:
            text = await describe(jpeg, question, cfg)
        except Exception as exc:
            print(f"[vision] describe failed: {type(exc).__name__}: {exc}", flush=True)
            return web.json_response({"success": False, "error": str(exc)[:200]})
        print(f"[vision] -> {text[:200]}", flush=True)
        # The firmware hands this body back verbatim as the tool result, so keep
        # it JSON: both a human and the LLM can read it.
        return web.json_response({"success": True, "text": text, "path": str(path)})

    async def debug_mcp(request: web.Request) -> web.Response:
        body, err = await _read_json_object(request)
        if err is not None:
            return err
        name = body.get("name")
        args = body.get("arguments")
        if args is None:
            args = {}
        if not isinstance(name, str) or not name.strip():
            return web.json_response({"error": "name required"}, status=400)
        if not isinstance(args, dict):
            return web.json_response({"error": "arguments must be an object"}, status=400)
        name = name.strip()
        # Raw tool calls bypass `Session.call_device_tool`, so the spoken-confirm
        # gate never runs here. Destructive tools must go through /debug/tool with
        # a live session instead; they are refused even with a valid token.
        # Normalize exactly like `call_device_tool`: aliases map to firmware names,
        # `self.*` is passed through, unknown names are left untouched (bench use).
        if name.startswith("self."):
            device_name = name
        else:
            device_name = devtools.DEVICE_NAME.get(name) or name
        confirm_tools = (cfg.get("safety") or {}).get("confirm_tools") or ()
        if device_name in confirm_tools:
            print(f"[debug] mcp BLOCKED {name} (-> {device_name}): needs spoken confirmation",
                  flush=True)
            return web.json_response({"ok": False, "blocked": name,
                                      "reason": "requires spoken confirmation; "
                                                "use /debug/tool with a live session"},
                                     status=403)
        sent = 0
        for sess in list(sessions()):
            await sess.send_tool_call(device_name, args)
            sent += 1
        safe_args = devtools.redacted_arguments(args)
        print(f"[debug] mcp {name} (-> {device_name}) {json.dumps(safe_args, ensure_ascii=False)} -> {sent} session(s)",
              flush=True)
        return web.json_response({"sent": sent, "name": name})

    async def debug_tool(request: web.Request) -> web.Response:
        """Call a tool and wait for the device's result; for bench sweeps (M3)."""
        body, err = await _read_json_object(request)
        if err is not None:
            return err
        name = body.get("name")
        args = body.get("arguments")
        if args is None:
            args = {}
        if not isinstance(name, str) or not name.strip():
            return web.json_response({"error": "name required"}, status=400)
        if not isinstance(args, dict):
            return web.json_response({"error": "arguments must be an object"}, status=400)
        name = name.strip()
        live = list(sessions())
        if not live:
            return web.json_response({"sent": 0, "error": "no live session"}, status=503)
        results = []
        for sess in live:
            t0 = time.perf_counter()
            result = await sess.call_device_tool(
                name, args, allow_raw_self=True, allow_user_only=True)
            results.append({"session": sess.session_id[:6],
                            "ms": round((time.perf_counter() - t0) * 1000),
                            "result": result})
        return web.json_response({"sent": len(live), "name": name, "results": results})

    async def debug_snapshot(request: web.Request) -> web.Response:
        """Trigger self.screen.snapshot using the server's LAN-reachable base URL."""
        live = list(sessions())
        if not live:
            return web.json_response({"sent": 0, "error": "no live session"}, status=503)
        vision_url = (cfg.get("server") or {}).get("vision_url") or ""
        if vision_url and "/xiaozhi/" in vision_url:
            base = vision_url.split("/xiaozhi/", 1)[0].rstrip("/")
        else:
            base = _http_base(cfg)
        upload_url = f"{base}/debug/upload"
        results = []
        for sess in live:
            t0 = time.perf_counter()
            result = await sess.call_device_tool(
                "self.screen.snapshot", {"url": upload_url},
                allow_raw_self=True, allow_user_only=True)
            results.append({"session": sess.session_id[:6],
                            "ms": round((time.perf_counter() - t0) * 1000),
                            "result": result})
        return web.json_response({"sent": len(live), "name": "self.screen.snapshot",
                                  "results": results})

    async def debug_upload(request: web.Request) -> web.Response:
        """Sink for self.screen.snapshot (multipart `file`) and raw JPEG uploads."""
        if "Origin" in request.headers:
            return web.json_response(
                {"ok": False, "error": "cross-origin upload forbidden"}, status=403)
        remote = request.remote or "unknown"
        if not _allow_upload(remote):
            return web.json_response({"ok": False, "error": "rate limit exceeded"}, status=429)
        body = b""
        if request.content_type.startswith("multipart/"):
            # Must not pre-read the body: aiohttp's reader needs the stream.
            fields, status = await _read_multipart_bounded(
                request, max_bytes=upload_max_bytes, want_fields={"file"})
            if status == 413:
                return web.json_response({"ok": False, "error": "upload too large"}, status=413)
            if fields is None:
                return web.json_response({"ok": False, "error": "invalid multipart"}, status=400)
            if "file" in fields:
                body = fields["file"]
        else:
            chunks: list[bytes] = []
            total = 0
            async for chunk in request.content.iter_chunked(65536):
                total += len(chunk)
                if total > upload_max_bytes:
                    return web.json_response(
                        {"ok": False, "error": "upload too large"}, status=413)
                chunks.append(chunk)
            body = b"".join(chunks)
        if not body:
            print("[debug] upload empty", flush=True)
            return web.json_response({"ok": False, "error": "empty body"}, status=400)
        if not body.startswith(b"\xff\xd8\xff"):
            return web.json_response(
                {"ok": False, "error": "jpeg image required"}, status=415)
        PHOTO_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        path = PHOTO_DIR / f"snapshot-{stamp}-{secrets.token_hex(3)}.jpg"
        path.write_bytes(body)
        _prune_dir(PHOTO_DIR, max_files=photo_max_files, max_bytes=photo_max_bytes)
        print(f"[debug] upload {len(body)} bytes -> {path}", flush=True)
        return web.json_response({"ok": True, "file": path.name, "bytes": len(body)})

    async def debug_turn(request: web.Request) -> web.Response:
        """Run a full turn from text (no microphone): bench for filler/tool timing."""
        body, err = await _read_json_object(request)
        if err is not None:
            return err
        raw_text = body.get("text")
        text = raw_text.strip() if isinstance(raw_text, str) else ""
        if not text:
            return web.json_response({"error": "text required"}, status=400)
        live = list(sessions())
        if not live:
            return web.json_response({"sent": 0, "error": "no live session"}, status=503)
        started = [sess for sess in live if sess.start_text_turn(text) is not None]
        if not started:
            return web.json_response(
                {"sent": 0, "busy": len(live), "error": "turn in flight"}, status=409)
        print(f"[debug] text turn {text!r} -> {len(started)} session(s)", flush=True)
        return web.json_response({"sent": len(started), "busy": len(live) - len(started),
                                  "text": text})

    async def debug_emotion(request: web.Request) -> web.Response:
        """Push an expression to live sessions (`llm`/`emotion`, no turn).

        The firmware dispatches `llm` + `emotion` in every device state
        (`main/application.cc:683-689`), so this also works while the board is
        Listening or Speaking. A fully idle board has no WS session at all, so
        there is nobody to push to: that is `{"sent": 0}`, not an error.
        """
        body, err = await _read_json_object(request)
        if err is not None:
            return err
        raw = body.get("emotion")
        name = raw.strip().lower() if isinstance(raw, str) else ""
        if not name:
            return web.json_response({"error": "emotion required"}, status=400)
        if not persona.is_emotion(name):
            return web.json_response(
                {"error": f"unknown emotion: {name}",
                 "known": sorted(persona.EMOTION_NAMES)}, status=400)
        raw_prefix = body.get("session")
        prefix = raw_prefix.strip() if isinstance(raw_prefix, str) else ""
        targets = [sess for sess in list(sessions())
                   if not prefix or sess.session_id.startswith(prefix)]
        for sess in targets:
            await sess.push_emotion(name)
        print(f"[debug] emotion {name} -> {len(targets)} session(s)"
              + (f" matching {prefix!r}" if prefix else ""), flush=True)
        return web.json_response({"sent": len(targets), "emotion": name})

    async def debug_file(request: web.Request) -> web.Response:
        """Serve a saved photo so we can test self.screen.preview_image.

        `latest` is the console's shortcut to the newest image: `snapshot`
        uploads through the anonymous POST /debug/upload, so the browser never
        learns the server-side filename. It resolves inside this same route and
        stays behind the Bearer gate - no directory listing is exposed.
        """
        name = request.match_info["name"]
        if name == "latest":
            newest = None
            if PHOTO_DIR.is_dir():
                # Raw /debug/upload bodies land here as .bin too; feeding one to
                # an <img> would just break the console preview.
                newest_mtime = -1.0
                for p in PHOTO_DIR.iterdir():
                    try:
                        if not p.is_file() or p.is_symlink():
                            continue
                        if p.suffix.lower() not in _IMAGE_SUFFIXES:
                            continue
                        mtime = p.stat().st_mtime
                    except OSError:
                        continue
                    if mtime >= newest_mtime:
                        newest_mtime = mtime
                        newest = p
            if newest is None:
                raise web.HTTPNotFound()
            return web.FileResponse(newest,
                                    headers={"Cache-Control": "no-store",
                                             "X-Content-Type-Options": "nosniff"})
        path = _safe_child(PHOTO_DIR, name)
        if path is None:
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={"X-Content-Type-Options": "nosniff"})

    async def debug_notify(request: web.Request) -> web.Response:
        """Speak a line on the device right now (one-way `notify`, no mic)."""
        body, err = await _read_json_object(request)
        if err is not None:
            return err
        raw_text = body.get("text")
        text = raw_text.strip() if isinstance(raw_text, str) else ""
        if not text:
            return web.json_response({"error": "text required"}, status=400)
        if len(text) > _MAX_NOTIFY_TEXT_CHARS:
            return web.json_response({"error": "text too long"}, status=400)
        if tts is None:
            return web.json_response({"error": "tts not wired"}, status=500)
        import wave

        NOTIFY_DIR.mkdir(parents=True, exist_ok=True)
        stamp = f"{datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')}-{secrets.token_hex(3)}"
        wav_path = NOTIFY_DIR / f"{stamp}.wav"
        ogg_path = NOTIFY_DIR / f"{stamp}.ogg"
        pcm, rate = await tts.synth(text)
        ogg_ready = False
        try:
            with wave.open(str(wav_path), "wb") as fh:
                fh.setnchannels(1)
                fh.setsampwidth(2)
                fh.setframerate(rate)
                fh.writeframes(pcm.tobytes())
            # The firmware only accepts single-stream mono Ogg Opus on http(s).
            proc = await asyncio.create_subprocess_exec(
                _ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(wav_path), "-c:a", "libopus", "-b:a", "32k",
                "-ac", "1", "-f", "ogg", str(ogg_path),
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
            try:
                _, err_bytes = await asyncio.wait_for(proc.communicate(), timeout=30.0)
            except asyncio.TimeoutError:
                with suppress(ProcessLookupError):
                    proc.kill()
                await proc.wait()
                return web.json_response({"error": "ffmpeg timed out"}, status=504)
            if proc.returncode != 0 or not ogg_path.exists():
                return web.json_response(
                    {"error": f"ffmpeg failed: {err_bytes[:200].decode(errors='replace')}"},
                    status=500)
            ogg_ready = True
        finally:
            with suppress(OSError):
                wav_path.unlink()
            if not ogg_ready:
                with suppress(OSError):
                    ogg_path.unlink()
        _prune_dir(NOTIFY_DIR, max_files=notify_max_files, max_bytes=notify_max_bytes)
        url = f"{_http_base(cfg)}/notify/{ogg_path.name}"
        pushed = 0
        for sess in list(sessions()):
            if await sess.send_notify(url, text):
                pushed += 1
        queued = 0
        if pushed == 0:
            from session import queue_notification
            queued = queue_notification(text)
        print(f"[notify] {text[:40]!r} -> {pushed} session(s), queued={queued} {url}",
              flush=True)
        return web.json_response({"pushed": pushed, "queued": queued, "url": url,
                                  "bytes": ogg_path.stat().st_size})

    matrix_state = {"on": False, "task": None, "rain": None, "fps": 3.0}

    def _screen_base() -> str:
        return _http_base(cfg)

    async def matrix_loop() -> None:
        """Render the data stream and push each frame to the device.

        The stock firmware has no custom UI, so the only way in is preview_image:
        it takes a URL, downloads it and shows it (auto-hiding after 5 s, which is
        why we keep pushing).
        """
        from matrix import MatrixRain, render_png

        SCREEN_DIR.mkdir(parents=True, exist_ok=True)
        rain = MatrixRain()
        matrix_state["rain"] = rain
        frame = 0
        while matrix_state["on"]:
            rain.step()
            frame += 1
            name = f"frame-{frame % 2}.png"
            path = SCREEN_DIR / name
            try:
                render_png(str(path), rain)
            except Exception as exc:
                print(f"[matrix] render failed: {exc}", flush=True)
                await asyncio.sleep(1.0)
                continue
            url = f"{_screen_base()}/screen/{name}?f={frame}"
            for sess in list(sessions()):
                try:
                    await asyncio.wait_for(
                        sess.call_device_tool(
                            "self.screen.preview_image", {"url": url},
                            allow_raw_self=True, allow_user_only=True),
                        timeout=2.5)
                except Exception:
                    pass                    # a dropped frame is not a failure
            await asyncio.sleep(max(0.05, 1.0 / float(matrix_state["fps"])))
        print("[matrix] stopped", flush=True)

    async def debug_matrix(request: web.Request) -> web.Response:
        body, err = await _read_json_object(request)
        if err is not None:
            return err
        on = bool(body.get("on", True))
        try:
            fps = float(body.get("fps", 3))
        except (TypeError, ValueError):
            return web.json_response({"ok": False, "error": "invalid fps"}, status=400)
        if not math.isfinite(fps) or fps < 0.1 or fps > 30.0:
            return web.json_response({"ok": False, "error": "fps must be between 0.1 and 30"}, status=400)
        matrix_state["on"] = on
        matrix_state["fps"] = fps
        if on and (matrix_state["task"] is None or matrix_state["task"].done()):
            matrix_state["task"] = asyncio.create_task(matrix_loop())
        print(f"[matrix] {'on' if on else 'off'} at {fps} fps", flush=True)
        return web.json_response({"on": on, "fps": fps})

    async def screen_file(request: web.Request) -> web.Response:
        path = _safe_child(SCREEN_DIR, request.match_info["name"])
        if path is None:
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={"Content-Type": "image/png",
                                              "Cache-Control": "no-store",
                                              "X-Content-Type-Options": "nosniff"})

    async def debug_reminder_list(request: web.Request) -> web.Response:
        """List pending reminders with their absolute local fire time.

        Absolute times are echoed on purpose: bench scenarios are built by hand,
        and a bare "+300s" cannot be checked against a wall clock afterwards.
        """
        controller = proactive.get_controller()
        if controller is None:
            return web.json_response({"ok": False,
                                      "error": "proactive not configured"},
                                     status=503)
        now = controller._now()
        return web.json_response({"ok": True,
                                  "now": now.isoformat(timespec="seconds"),
                                  "count": len(controller.state.reminders),
                                  "reminders": controller.list_reminders(now)})

    async def debug_reminder_create(request: web.Request) -> web.Response:
        """Create a reminder from `when` + `text`, or from natural-language text.

        `when` accepts an ISO8601 local timestamp (`2026-10-27T15:05:00`) or a
        relative offset (`+300s`, `+5m`, `+1h`). Without `when` the text is
        parsed like a spoken request (`3 分钟后提醒我喝水`).
        """
        controller = proactive.get_controller()
        if controller is None:
            return web.json_response({"ok": False,
                                      "error": "proactive not configured"},
                                     status=503)
        body, err = await _read_json_object(request)
        if err is not None:
            return err
        text = str(body.get("text") or "").strip()
        if not text:
            return web.json_response({"ok": False, "error": "text required"},
                                     status=400)
        now = controller._now()
        raw_when = str(body.get("when") or "").strip()
        if raw_when:
            when = _parse_reminder_when(raw_when, now)
            if when is None:
                return web.json_response(
                    {"ok": False, "when": raw_when,
                     "error": "bad when: use ISO8601 local time or +300s / +5m / +1h"},
                    status=400)
            reminder = controller.add_reminder(text, when, now)
        else:
            reminder = controller.schedule_from_text(text, now)
            if reminder is None:
                return web.json_response(
                    {"ok": False, "text": text,
                     "error": "cannot parse a reminder time from text"}, status=400)
        at = datetime.datetime.fromisoformat(reminder["at"])
        return web.json_response({
            "ok": True,
            "now": now.isoformat(timespec="seconds"),
            "reminder": reminder,
            # Whole seconds: `at` is stored truncated to the second (see
            # `ProactiveController.add_reminder`), so echoing 299.7 here would
            # only leak the sub-second offset of the request itself.
            "in_seconds": round((at - now).total_seconds()),
        })

    async def debug_reminder_delete(request: web.Request) -> web.Response:
        controller = proactive.get_controller()
        if controller is None:
            return web.json_response({"ok": False,
                                      "error": "proactive not configured"},
                                     status=503)
        reminder_id = request.match_info["reminder_id"]
        if not controller.delete_reminder(reminder_id):
            return web.json_response({"ok": False, "id": reminder_id,
                                      "error": "unknown reminder"}, status=404)
        return web.json_response({"ok": True, "deleted": reminder_id})

    async def debug_proactive_status(request: web.Request) -> web.Response:
        """Proactive v0 counters: attempts, rejections, mute, socket state.

        Bearer-protected like every other /debug route; no side effects apart
        from the daily counter rollover inside `status()`.
        """
        controller = proactive.get_controller()
        if controller is None:
            return web.json_response({"enabled": False,
                                      "error": "proactive not configured"},
                                     status=503)
        return web.json_response(controller.status())

    async def debug_mute_get(request: web.Request) -> web.Response:
        """B1 mute status: the switch, mode A note, frame counters, catch-up."""
        nonlocal wake_pending, wake_last_ack
        state = mute_state if mute_state is not None else mute.get_state()
        if state is None:
            return web.json_response({"ok": False, "error": "mute not configured"},
                                     status=503)
        body = {"ok": True}
        body.update(state.status())
        body["catchup"] = _catchup_status()
        if request.headers.get("X-Wake-Poll") == "1":
            ack = request.headers.get("X-Wake-Ack", "")
            if wake_pending is not None and ack == wake_pending:
                wake_last_ack, wake_pending = wake_pending, None
                print(f"[wake] acknowledged {wake_last_ack}", flush=True)
            body["wake_id"] = wake_pending if not state.muted else None
        return web.json_response(body)

    async def debug_wake_get(request: web.Request) -> web.Response:
        """Inspect the one-shot remote wake command without consuming it."""
        return web.json_response({"ok": True, "pending": wake_pending,
                                  "last_ack": wake_last_ack})

    async def debug_wake_post(request: web.Request) -> web.Response:
        """Queue a wake for the next board poll; the microphone must be unmuted."""
        nonlocal wake_pending
        state = mute_state if mute_state is not None else mute.get_state()
        if state is None:
            return web.json_response({"ok": False, "error": "mute not configured"},
                                     status=503)
        if state.muted:
            return web.json_response({"ok": False, "error": "unmute before wake"},
                                     status=409)
        queued = wake_pending is None
        if queued:
            wake_pending = secrets.token_hex(8)
            print(f"[wake] queued {wake_pending}", flush=True)
        return web.json_response({"ok": True, "wake_id": wake_pending,
                                  "queued": queued})

    async def debug_mute_set(request: web.Request) -> web.Response:
        """Flip the server-side mute switch and persist it (same truth as 4410).

        Body must be `{"muted": true|false}`. A failed persistence answers 500
        and leaves the in-memory state untouched (see mute.MuteState.set_muted).
        Turning it off starts the catch-up in a background task and answers
        immediately (`catchup_started`), so a slow TTS cannot time out the CLI;
        GET /debug/mute reports `catchup.running` / `catchup.last_result`.
        """
        state = mute_state if mute_state is not None else mute.get_state()
        if state is None:
            return web.json_response({"ok": False, "error": "mute not configured"},
                                     status=503)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "invalid json"},
                                     status=400)
        value = body.get("muted") if isinstance(body, dict) else None
        if not isinstance(value, bool):
            return web.json_response(
                {"ok": False, "error": 'body must be {"muted": true|false}'},
                status=400)
        async with mute_switch_lock:
            changed = value != state.muted
            ok, error = state.set_muted(value, changed_by="http")
            if not ok:
                return web.json_response({"ok": False, "error": error,
                                          "muted": state.muted}, status=500)
            catchup_started = False
            if changed and not value:
                controller = proactive.get_controller()
                if controller is not None:
                    catchup_started = controller.start_catchup()
            result = {"ok": True, "changed": changed,
                      "catchup_started": catchup_started}
            result.update(state.status())
            result["catchup"] = _catchup_status()
        return web.json_response(result)

    async def notify_file(request: web.Request) -> web.Response:
        path = _safe_child(NOTIFY_DIR, request.match_info["name"])
        if path is None:
            raise web.HTTPNotFound()
        print(f"[notify] device fetched {path.name} ({path.stat().st_size} bytes)",
              flush=True)
        return web.FileResponse(path, headers={"Content-Type": "audio/ogg",
                                              "X-Content-Type-Options": "nosniff"})

    async def _proactive_startup(app: web.Application) -> None:
        """Build the process-wide controller and start the reminder ticker.

        The worker only runs when proactive is enabled; a disabled deployment
        still gets `/debug/proactive/status` with counters at zero.
        """
        try:
            controller = proactive.configure(
                cfg, sessions,
                mute=mute_state if mute_state is not None else mute.get_state())
        except Exception as exc:
            # A proactive typo must not take the whole HTTP app down.
            print(f"[proactive] init failed {type(exc).__name__}: {exc}", flush=True)
            controller = proactive.configure({"proactive": {"enabled": False}},
                                             sessions,
                                             mute=mute_state if mute_state
                                             is not None else mute.get_state())
        if not controller.cfg.enabled:
            print("[proactive] disabled by config", flush=True)
            return
        if not bool((cfg.get("proactive") or {}).get("worker", True)):
            print("[proactive] worker disabled by config", flush=True)
            return
        controller.worker_task = asyncio.create_task(
            controller.run_forever(), name="proactive")
        print("[proactive] worker started", flush=True)

    async def _proactive_cleanup(app: web.Application) -> None:
        """Stop the ticker and matrix task; dead tasks must not fail shutdown."""
        matrix_state["on"] = False
        matrix_task = matrix_state.get("task")
        if matrix_task is not None:
            matrix_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await matrix_task
            matrix_state["task"] = None
        controller = proactive.get_controller()
        catchup_task = getattr(controller, "_catchup_task", None) if controller is not None else None
        if catchup_task is not None:
            catchup_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await catchup_task
            controller._catchup_task = None
        task = controller.worker_task if controller is not None else None
        if task is not None:
            task.cancel()
            # CancelledError is the expected path; Exception covers a worker
            # that already crashed before shutdown (task.exception() consumed).
            with suppress(asyncio.CancelledError, Exception):
                await task
            print("[proactive] worker stopped", flush=True)

    def register(app: web.Application) -> None:
        app.on_startup.append(_proactive_startup)
        app.on_cleanup.append(_proactive_cleanup)
        app.router.add_post("/xiaozhi/vision", vision_post)
        app.router.add_post("/debug/mcp", debug_mcp)
        app.router.add_post("/debug/tool", debug_tool)
        app.router.add_post("/debug/snapshot", debug_snapshot)
        app.router.add_post("/debug/turn", debug_turn)
        app.router.add_post("/debug/emotion", debug_emotion)
        app.router.add_post("/debug/upload", debug_upload)
        app.router.add_post("/debug/notify", debug_notify)
        app.router.add_get("/debug/photo/{name}", debug_file)
        app.router.add_get("/notify/{name}", notify_file)
        app.router.add_post("/debug/matrix", debug_matrix)
        app.router.add_get("/debug/proactive/status", debug_proactive_status)
        app.router.add_get("/debug/mute", debug_mute_get)
        app.router.add_post("/debug/mute", debug_mute_set)
        app.router.add_get("/debug/wake", debug_wake_get)
        app.router.add_post("/debug/wake", debug_wake_post)
        app.router.add_post("/debug/reminder", debug_reminder_create)
        app.router.add_get("/debug/reminder", debug_reminder_list)
        app.router.add_delete("/debug/reminder/{reminder_id}", debug_reminder_delete)
        app.router.add_get("/screen/{name}", screen_file)

    return register
