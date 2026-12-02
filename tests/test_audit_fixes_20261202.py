"""Regression tests for 2026-12-02 P0/P1/P2 audit fixes (H1-H7, M1-M10, L1-L4)."""
import asyncio
import base64
import datetime
import errno
import importlib.util
import json
import os
import socket
import subprocess
import sys
import time
import types
from contextlib import asynccontextmanager
from pathlib import Path

import aiohttp
import numpy as np
import pytest
from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

sys.modules.setdefault("opuslib", types.ModuleType("opuslib"))

# Load real audio module cleanly (other test files may stub sys.modules["audio"]).
_audio_spec = importlib.util.spec_from_file_location("audio_audit_real", ROOT / "src" / "audio.py")
audio_real = importlib.util.module_from_spec(_audio_spec)
_audio_spec.loader.exec_module(audio_real)
sys.modules["audio"] = audio_real

import llm as llm_mod  # noqa: E402
import netguard  # noqa: E402
import ota  # noqa: E402
import proactive  # noqa: E402
import protocol  # noqa: E402
import session as voice_session  # noqa: E402
import tools as devtools  # noqa: E402
import tts as tts_mod  # noqa: E402
import vision  # noqa: E402
import wechat_send  # noqa: E402

RATE = 16000
CONTROL = "audit-control-token-20261202"


def _make_cfg(tmp_path: Path, **overrides) -> dict:
    cfg = {
        "server": {
            "ws_url": "ws://127.0.0.1:4410",
            "vision_url": "http://127.0.0.1:4411/xiaozhi/vision",
            "vision_token": "",
            "timezone_minutes": 480,
            "ota_port": 4411,
        },
        "security": {
            "control_token_file": str(tmp_path / "control.token"),
            "device_token_file": str(tmp_path / "device.token"),
        },
        "audio": {"sample_rate": RATE, "frame_ms": 60, "channels": 1},
        "llm": {
            "provider": "deepseek",
            "model": "fake",
            "routing": {"enabled": False},
            "max_tool_rounds": 2,
            "device_tools": True,
            "stream_tts": False,
            "history_rounds": 2,
            "system_prompt": "test",
        },
        "conversation": {
            "thinking_face": "",
            "cue_restore_face": "",
            "filler_chime_ms": 0,
            "barge_in": True,
            "filler_phrases": [],
            "wake_ack_phrase": "我在。",
            "wake_ack_cooldown_s": 0.0,
        },
        "safety": {"confirm_tools": ["self.reboot"], "confirm_timeout": 60},
        "wechat": {"require_confirm": True},
    }
    cfg.update(overrides)
    return cfg


class FakeWs:
    def __init__(self):
        self.sent = []
        self.closed = False

    async def send(self, data):
        self.sent.append(data)

    async def close(self, *args, **kwargs):
        self.closed = True


class FakeTts:
    def __init__(self, delay: float = 0.0):
        self.calls: list[str] = []
        self.delay = delay

    async def synth(self, text: str):
        self.calls.append(text)
        if self.delay:
            await asyncio.sleep(self.delay)
        return np.zeros(160, dtype=np.int16), RATE


class FakeAsr:
    def __init__(self, text: str = ""):
        self.text = text

    def transcribe(self, seg, rate):
        return self.text


class FakeLlm:
    def __init__(self, provider: str = "deepseek", model: str = "fake", replies=None):
        self.provider = provider
        self.model = model
        self._replies = list(replies or [])
        self.calls = 0

    async def chat(self, messages, session_id, tools=None, on_sentence=None):
        self.calls += 1
        if self._replies:
            item = self._replies.pop(0)
            if callable(item):
                return await item(messages, session_id, tools, on_sentence)
            return item
        return llm_mod.LlmReply("默认回复")


@asynccontextmanager
async def running_app(app):
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        yield client
    finally:
        await client.close()


def _auth(token: str = CONTROL) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ---------------- H1: MEDIA: containment, SSRF, sips error guard ----------------

async def test_h1_media_path_containment_ssrf_and_sips_errors(tmp_path, monkeypatch):
    photos = tmp_path / "photos"
    screen = tmp_path / "screen"
    scratch_tmp = tmp_path / "tmp"
    outside = tmp_path / "outside"
    for d in (photos, screen, scratch_tmp, outside):
        d.mkdir()
    monkeypatch.setattr(vision, "PHOTO_DIR", photos)
    monkeypatch.setattr(vision, "SCREEN_DIR", screen)

    secret_png = outside / "secret.png"
    secret_png.write_bytes(b"\x89PNG\r\n\x1a\n")
    escape_link = photos / "escape.png"
    escape_link.symlink_to(secret_png)
    bad_ext = photos / "notes.txt"
    bad_ext.write_text("not an image")
    valid_img = scratch_tmp / "ok.png"
    valid_img.write_bytes(b"\x89PNG\r\n\x1a\n")

    assert voice_session._resolve_allowed_media_path(str(secret_png)) is None
    assert voice_session._resolve_allowed_media_path(str(escape_link)) is None
    assert voice_session._resolve_allowed_media_path(str(bad_ext)) is None
    assert voice_session._resolve_allowed_media_path(str(valid_img)) == valid_img.resolve()

    s = voice_session.Session(
        FakeWs(), _make_cfg(tmp_path), codec=None, tts=FakeTts(), asr=FakeAsr(), llm=FakeLlm(),
    )
    shown_urls: list[str] = []

    async def fake_call(name, args, **kwargs):
        shown_urls.append(args["url"])
        return '{"ok": true}'

    monkeypatch.setattr(s, "call_device_tool", fake_call)

    def fake_sips(cmd, **kwargs):
        out_path = Path(cmd[cmd.index("--out") + 1])
        out_path.write_bytes(b"\x89PNG\r\n\x1a\n")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(voice_session.subprocess, "run", fake_sips)

    await s._show_media([
        "http://evil.example.com/ssrf.png",
        "https://127.0.0.1:4411/wrong-scheme.png",
        "http://127.0.0.1:4411/screen/same-origin.png",
        str(secret_png),
        str(escape_link),
        str(bad_ext),
        str(valid_img),
    ])
    assert len(shown_urls) == 2
    assert shown_urls[0] == "http://127.0.0.1:4411/screen/same-origin.png"
    assert shown_urls[1].startswith("http://127.0.0.1:4411/screen/media-")
    assert shown_urls[1].endswith(".png")

    # sips failure must not crash the turn
    def failing_sips(cmd, **kwargs):
        raise subprocess.CalledProcessError(1, cmd)

    monkeypatch.setattr(voice_session.subprocess, "run", failing_sips)
    before = len(shown_urls)
    await s._show_media([str(valid_img)])
    assert len(shown_urls) == before


# ---------------- H2: MCP bridge allowlist + withUserTools + call_device_tool ----------------

async def test_h2_mcp_device_allowlist_and_protocol_user_tools(tmp_path, monkeypatch):
    try:
        import anyio as _anyio  # noqa: F401
        import mcp.types as _mcp_types  # noqa: F401
    except ModuleNotFoundError:
        fake_anyio = types.ModuleType("anyio")

        class _ToThread:
            @staticmethod
            async def run_sync(fn, *a, **kw):
                return fn(*a, **kw)

        fake_anyio.to_thread = _ToThread
        fake_anyio.run = lambda fn: None
        fake_mcp = types.ModuleType("mcp")
        fake_mcp_types = types.ModuleType("mcp.types")
        fake_mcp_types.Tool = lambda **kw: types.SimpleNamespace(**kw)
        fake_mcp_types.ListToolsResult = lambda **kw: types.SimpleNamespace(**kw)
        fake_mcp_types.CallToolResult = lambda **kw: types.SimpleNamespace(**kw)
        fake_mcp_types.TextContent = lambda **kw: types.SimpleNamespace(**kw)
        fake_mcp_types.PaginatedRequestParams = object
        fake_mcp_types.CallToolRequestParams = object
        fake_mcp_server = types.ModuleType("mcp.server")

        class _Server:
            def __init__(self, name):
                self.name = name

            def add_request_handler(self, *a, **kw):
                pass

        fake_mcp_server.Server = _Server
        fake_mcp_stdio = types.ModuleType("mcp.server.stdio")
        fake_mcp_stdio.stdio_server = lambda: None
        monkeypatch.setitem(sys.modules, "anyio", fake_anyio)
        monkeypatch.setitem(sys.modules, "mcp", fake_mcp)
        monkeypatch.setitem(sys.modules, "mcp.types", fake_mcp_types)
        monkeypatch.setitem(sys.modules, "mcp.server", fake_mcp_server)
        monkeypatch.setitem(sys.modules, "mcp.server.stdio", fake_mcp_stdio)

    spec = importlib.util.spec_from_file_location("mcp_device_test", ROOT / "scripts" / "mcp_device.py")
    mcp_device = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mcp_device)

    forwarded = []
    monkeypatch.setattr(mcp_device, "_call_device",
                        lambda name, args: forwarded.append((name, args)) or {"results": [{"result": "ok"}]})

    for forbidden in ("self.reboot", "set_aec_mode", "self.system.reconfigure_wifi", "bogus"):
        res = await mcp_device.handle_call_tool(None, types.SimpleNamespace(name=forbidden, arguments={}))
        assert res.is_error is True
        assert forwarded == []

    ok = await mcp_device.handle_call_tool(None, types.SimpleNamespace(name="get_device_status", arguments={}))
    assert ok.is_error is False
    assert forwarded == [("get_device_status", {})]

    # protocol.mcp_tool_call withUserTools
    wire_default = json.loads(protocol.mcp_tool_call("self.get_device_status", {}))
    assert "withUserTools" not in wire_default["payload"]["params"]
    wire_user = json.loads(protocol.mcp_tool_call("self.reboot", {}, allow_user_only=True))
    assert wire_user["payload"]["params"]["withUserTools"] is True

    # Session.call_device_tool rejects raw self.* when allow_raw_self=False
    ws = FakeWs()
    s = voice_session.Session(
        ws, _make_cfg(tmp_path), codec=None, tts=FakeTts(), asr=FakeAsr(), llm=FakeLlm(),
    )
    denied = json.loads(await s.call_device_tool("self.reboot", {}, allow_raw_self=False))
    assert denied["ok"] is False
    assert "not allowed" in denied["error"]
    assert s.pending_confirm is None

    # SLOW_TOOLS & SESSION_ENDING include firmware names
    assert "self.camera.take_photo" in devtools.SLOW_TOOLS
    assert "self.screen.snapshot" in devtools.SLOW_TOOLS
    assert "self.AEC.set_mode" in devtools.SESSION_ENDING


# ---------------- H3: WeChat confirm gate + clipboard safety + ephemeral PNG ----------------

async def test_h3_wechat_confirm_gate_clipboard_and_ephemeral_cleanup(tmp_path, monkeypatch):
    # Clipboard save/restore present in AppleScripts
    for script_name in ("wechat-prepare.applescript", "wechat-send-key.applescript"):
        src = (ROOT / "scripts" / script_name).read_text(encoding="utf-8")
        assert "set savedClip to the clipboard" in src
        assert "set the clipboard to savedClip" in src

    # WeChat send gated behind pending_confirm by default
    s = voice_session.Session(
        FakeWs(), _make_cfg(tmp_path), codec=None, tts=FakeTts(), asr=FakeAsr(), llm=FakeLlm(),
    )
    spoken = []
    sent_msgs = []

    async def fake_say(t0, text):
        spoken.append(text)

    async def fake_send(who, body, log=None):
        sent_msgs.append((who, body))
        return {"ok": True, "stage": "sent", "chat": who, "box": ""}

    async def no_shot():
        return []

    monkeypatch.setattr(s, "_say_text", fake_say)
    monkeypatch.setattr(wechat_send, "send_message", fake_send)
    monkeypatch.setattr(s, "_wechat_shot", no_shot)

    await s._run_turn(time.perf_counter(), "给张三发微信说晚上见")
    assert sent_msgs == []
    assert s.pending_confirm is not None
    assert s.pending_confirm["kind"] == "wechat_send"
    assert "发微信" in spoken[-1] and "张三" in spoken[-1] and "晚上见" in spoken[-1]

    # Confirmed after echo guard -> executes once
    consumed = await s._resolve_confirm(s._confirm_prompt_end_at + 1.0, "确认")
    assert consumed is True
    assert sent_msgs == [("张三", "晚上见")]
    assert s.pending_confirm is None

    # Ephemeral SCREEN_DIR file cleanup
    png = tmp_path / "ephemeral.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")
    s._schedule_ephemeral_unlink(png, 0.05)
    assert png.exists()
    await asyncio.sleep(0.12)
    assert not png.exists()


# ---------------- H4: Detached Hermes turn isolation ----------------

async def test_h4_detached_hermes_timeout_vs_explicit_abort(tmp_path, monkeypatch):
    queued_tasks = []
    monkeypatch.setattr(proactive, "note_pending_task",
                        lambda text, tid: queued_tasks.append((text, tid)) or True)

    # Case 1: turn timeout detaches cleanly, cancels ack, blocks speak_sentence, queues once
    release = asyncio.Event()
    spoke_sentences = []
    tool_invoked = []

    async def slow_hermes(messages, session_id, tools, on_sentence):
        await release.wait()
        if on_sentence:
            await on_sentence("迟到的句子。")
        return llm_mod.LlmReply("后台完成的结果")

    cfg = _make_cfg(tmp_path)
    cfg["llm"]["provider"] = "hermes"
    cfg["llm"]["stream_tts"] = True
    cfg["llm"]["agent_ack"] = "我去办。"
    cfg["llm"]["agent_ack_delay_s"] = 5.0
    cfg["session"] = {"turn_timeout_s": 5}

    s = voice_session.Session(
        FakeWs(), cfg, codec=None, tts=FakeTts(), asr=FakeAsr(),
        llm=FakeLlm(provider="hermes", replies=[slow_hermes]),
    )
    s.turn_timeout_s = 0.08  # fast test timeout
    monkeypatch.setattr(s, "_speak", lambda text, *a, **kw: spoke_sentences.append(text) or asyncio.sleep(0))
    monkeypatch.setattr(s, "call_device_tool", lambda *a, **kw: tool_invoked.append(a) or asyncio.sleep(0))

    ok = await s._guard_turn(s._run_turn(time.perf_counter(), "帮我查一下复杂任务"), time.perf_counter())
    assert ok is False
    release.set()
    await asyncio.sleep(0.05)
    assert spoke_sentences == []
    assert len(queued_tasks) == 1
    assert queued_tasks[0][0] == "后台完成的结果"

    # Case 2: explicit abort cancels upstream Hermes task directly (does NOT detach)
    cancelled_upstream = []

    async def abortable_hermes(messages, session_id, tools, on_sentence):
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            cancelled_upstream.append(True)
            raise
        return llm_mod.LlmReply("should not happen")

    s2 = voice_session.Session(
        FakeWs(), cfg, codec=None, tts=FakeTts(), asr=FakeAsr(),
        llm=FakeLlm(provider="hermes", replies=[abortable_hermes]),
    )
    s2.turn = asyncio.create_task(s2._run_turn(time.perf_counter(), "帮我查一下"))
    await asyncio.sleep(0.03)
    await s2._interrupt()
    await asyncio.sleep(0.05)
    assert cancelled_upstream == [True]
    assert len(queued_tasks) == 1  # no new detached delivery


# ---------------- H5: /debug/upload CSRF, JPEG magic, path redaction, stream cap ----------------

async def test_h5_debug_upload_csrf_jpeg_magic_and_no_path_disclosure(tmp_path, monkeypatch):
    photos = tmp_path / "photos"
    monkeypatch.setattr(vision, "PHOTO_DIR", photos)
    cfg = _make_cfg(tmp_path)
    cfg["security"]["upload_max_bytes"] = 4096
    app = ota.build_app(cfg, extras=(vision.make_router(cfg, lambda: []),), control_token=CONTROL)

    async with running_app(app) as client:
        # Origin header -> 403 CSRF guard
        r_csrf = await client.post(
            "/debug/upload",
            data=b"\xff\xd8\xff\xd9",
            headers={"Origin": "https://evil.example"},
        )
        assert r_csrf.status == 403

        # Non-JPEG raw body -> 415
        r_raw_bad = await client.post("/debug/upload", data=b"<html>xss</html>")
        assert r_raw_bad.status == 415

        # Non-JPEG multipart -> 415
        mp = aiohttp.MultipartWriter("form-data")
        p = mp.append(b"not a jpeg")
        p.set_content_disposition("form-data", name="file", filename="fake.jpg")
        r_mp_bad = await client.post("/debug/upload", data=mp)
        assert r_mp_bad.status == 415

        # Valid JPEG -> 200 with file (basename only) and no path
        r_ok = await client.post("/debug/upload", data=b"\xff\xd8\xff\xe0test")
        assert r_ok.status == 200
        body = await r_ok.json()
        assert body["ok"] is True
        assert "path" not in body
        assert body["file"].startswith("snapshot-") and body["file"].endswith(".jpg")
        assert body["bytes"] == 8


# ---------------- H6: Corrupted Opus decode guard & per-session codec ----------------

async def test_h6_corrupted_opus_frame_dropped_cleanly(tmp_path):
    class BrokenCodec:
        def decode(self, frame):
            raise RuntimeError("corrupted opus packet")

    s = voice_session.Session(
        FakeWs(), _make_cfg(tmp_path), codec=BrokenCodec(),
        tts=FakeTts(), asr=FakeAsr(), llm=FakeLlm(),
    )
    # Must not raise
    await s._on_audio(b"\x00\x01bad", vad=None)
    assert s.alive is True

    # Verify server.py creates OpusCodec inside handler (per-session)
    server_src = (ROOT / "src" / "server.py").read_text(encoding="utf-8")
    handler_part = server_src.split("async def handler(ws):", 1)[1]
    assert "OpusCodec(" in handler_part


# ---------------- H7: Async resample timeout + child kill ----------------

async def test_h7_resample_async_passthrough_and_timeout_kill(monkeypatch):
    pcm = np.array([1, 2, 3, 4], dtype=np.int16)
    out = await audio_real.resample_async(pcm, 16000, 16000)
    assert np.array_equal(out, pcm)

    killed = []
    waited = []

    class SlowFfmpeg:
        returncode = None

        async def communicate(self, data=None):
            await asyncio.sleep(10)
            return b"", b""

        def kill(self):
            killed.append(True)

        async def wait(self):
            waited.append(True)
            return -9

    async def fake_exec(*args, **kwargs):
        return SlowFfmpeg()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    with pytest.raises(asyncio.TimeoutError):
        await audio_real.resample_async(pcm, 24000, 16000, timeout=0.02)
    assert killed == [True]
    assert waited == [True]


# ---------------- M1: Proactive _speak return check + post-sleep re-check ----------------

async def test_m1_proactive_speak_false_and_post_sleep_recheck():
    now = datetime.datetime(2026, 10, 28, 14, 0, 0)

    class Sess:
        def __init__(self, speak_ok=True):
            self.alive = True
            self.speaking = False
            self.turn = None
            self.speak_ok = speak_ok
            self.spoken = []

        async def push_emotion(self, e):
            pass

        async def speak_announcement(self, text):
            self.spoken.append(text)
            return self.speak_ok

    # speak_announcement returning False -> face_only, not spoke
    sess_fail = Sess(speak_ok=False)
    ctrl = proactive.ProactiveController(
        lambda: [sess_fail],
        {"proactive": {"enabled": True, "dry_run": False, "emotion_lead_ms": 600}},
        clock=lambda: now,
        sleep=lambda _s: asyncio.sleep(0),
    )
    rec = await ctrl.fire(proactive.Trigger(proactive.TriggerKind.SCHEDULED, "t1", "喝水"), now)
    assert rec["spoke"] is False
    assert rec["outcome"] == "face_only"

    # Muted during emotion_lead_ms sleep -> aborted before speaking
    mute_box = types.SimpleNamespace(muted=False)
    sess_ok = Sess(speak_ok=True)

    async def mute_during_sleep(_s):
        mute_box.muted = True

    ctrl2 = proactive.ProactiveController(
        lambda: [sess_ok],
        {"proactive": {"enabled": True, "dry_run": False, "emotion_lead_ms": 600}},
        clock=lambda: now,
        sleep=mute_during_sleep,
        mute=mute_box,
    )
    rec2 = await ctrl2.fire(proactive.Trigger(proactive.TriggerKind.SCHEDULED, "t2", "喝水"), now)
    assert rec2["outcome"] == "muted"
    assert sess_ok.spoken == []


# ---------------- M2: call_device_tool update_face default False ----------------

async def test_m2_call_device_tool_no_face_push_by_default(tmp_path):
    ws = FakeWs()
    s = voice_session.Session(
        ws, _make_cfg(tmp_path), codec=None, tts=FakeTts(), asr=FakeAsr(), llm=FakeLlm(),
    )
    orig_send = s._safe_send

    async def auto_reply(data):
        await orig_send(data)
        if isinstance(data, str):
            msg = json.loads(data)
            if msg.get("type") == "mcp":
                fut = s._pending.get(msg["payload"]["id"])
                if fut and not fut.done():
                    fut.set_result('{"ok": true}')

    s._safe_send = auto_reply
    await s.call_device_tool("get_device_status", {}, allow_raw_self=True)
    emots = [json.loads(m)["emotion"] for m in ws.sent if isinstance(m, str) and json.loads(m).get("type") == "llm"]
    assert emots == []


# ---------------- M3 & M4: Barge turn unwind, pending MCP futures, catchup cleanup ----------------

async def test_m3_m4_session_cleanup_resolves_pending_futures_and_bg_tasks(tmp_path, monkeypatch):
    class ClosingWs(FakeWs):
        async def recv(self):
            return json.dumps({"type": "hello", "audio_params": {"sample_rate": RATE, "frame_duration": 60}})

        def __aiter__(self):
            return self

        async def __anext__(self):
            raise StopAsyncIteration

    s = voice_session.Session(
        ClosingWs(), _make_cfg(tmp_path), codec=None, tts=FakeTts(), asr=FakeAsr(), llm=FakeLlm(),
    )
    monkeypatch.setattr(voice_session, "build_vad", lambda *a, **kw: None)

    fut = asyncio.get_running_loop().create_future()
    s._pending[999] = fut
    bg_cancelled = []

    async def sleeper():
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            bg_cancelled.append(True)
            raise

    bg = asyncio.create_task(sleeper())
    s._bg_tasks.add(bg)
    await asyncio.sleep(0)

    await s.run()
    assert fut.done()
    assert json.loads(fut.result()) == {"ok": False, "error": "session closed"}
    assert bg_cancelled == [True]


# ---------------- M5: Reminder returns early (no double-speak) & guarded by timeout ----------------

async def test_m5_reminder_short_circuits_without_calling_llm(tmp_path, monkeypatch):
    now = datetime.datetime(2026, 10, 28, 14, 0, 0)
    ctrl = proactive.ProactiveController(lambda: [], {"proactive": {"enabled": True}}, clock=lambda: now)
    prev = proactive._CONTROLLER
    proactive._CONTROLLER = ctrl
    try:
        llm = FakeLlm()
        s = voice_session.Session(
            FakeWs(), _make_cfg(tmp_path), codec=None, tts=FakeTts(),
            asr=FakeAsr("三分钟后提醒我喝水"), llm=llm,
        )
        spoken = []
        monkeypatch.setattr(s, "_say_text", lambda t0, text: spoken.append(text) or asyncio.sleep(0))
        await s._handle_turn(np.full(int(RATE * 0.8), 3000, dtype=np.int16))
        assert llm.calls == 0
        assert len(spoken) == 1 and "喝水" in spoken[0]
    finally:
        proactive._CONTROLLER = prev


# ---------------- M6: Screenshot trigger order, rotation negations, strip_wake, mute ack ----------------

async def test_m6_voice_parsing_and_screenshot_order(tmp_path, monkeypatch):
    # Rotation negations & exclusions
    assert voice_session.parse_rotation_command("不要旋转屏幕") is None
    assert voice_session.parse_rotation_command("别翻转屏幕") is None
    assert voice_session.parse_rotation_command("不用自动旋转") == "lock"
    assert voice_session.parse_rotation_command("屏幕亮度调到180") is None
    assert voice_session.parse_rotation_command("屏幕显示今天天气多少度") is None
    assert voice_session.parse_rotation_command("屏幕显示温度多少度") is None

    # strip_wake handles variants & ASCII punctuation while preserving 小日子/小石子
    assert voice_session.strip_wake("你好, 小石! 打开台灯") == "打开台灯"
    assert voice_session.strip_wake("小志: 几点了") == "几点了"
    assert voice_session.strip_wake("小日子") == "小日子"
    assert voice_session.strip_wake("小石子") == "小石子"

    # _maybe_ack_wake suppressed when muted
    mute_box = types.SimpleNamespace(muted=True)
    s = voice_session.Session(
        FakeWs(), _make_cfg(tmp_path), codec=None, tts=FakeTts(), asr=FakeAsr(),
        llm=FakeLlm(), mute=mute_box, wake_ack_pcm=np.zeros(160, dtype=np.int16),
    )
    assert await s._maybe_ack_wake(time.perf_counter()) is False

    # Device screen vs Mac desktop capture
    device_shots = []
    desktop_shots = []

    async def fake_show_screen():
        device_shots.append(True)
        return json.dumps({"ok": True})

    def fake_run(cmd, **kwargs):
        if cmd[0] == "screencapture":
            desktop_shots.append(cmd)
            Path(cmd[-1]).write_bytes(b"\x89PNG\r\n\x1a\n")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(s, "_show_screen", fake_show_screen)
    monkeypatch.setattr(s, "_show_media", lambda *a, **kw: asyncio.sleep(0))
    monkeypatch.setattr(s, "_say_text", lambda *a, **kw: asyncio.sleep(0))
    monkeypatch.setattr(voice_session.subprocess, "run", fake_run)

    await s._run_turn(time.perf_counter(), "截个屏")
    assert len(device_shots) == 1 and len(desktop_shots) == 0

    await s._run_turn(time.perf_counter(), "把屏幕截图给我看")
    assert len(device_shots) == 2 and len(desktop_shots) == 0

    await s._run_turn(time.perf_counter(), "帮我把桌面截屏")
    assert len(device_shots) == 2 and len(desktop_shots) == 1


# ---------------- M7: /debug/snapshot + admin.html fixes ----------------

async def test_m7_debug_snapshot_and_admin_console_checks(tmp_path):
    cfg = _make_cfg(tmp_path)
    cfg["server"]["vision_url"] = "http://192.0.2.10:4411/xiaozhi/vision"
    calls = []

    class LiveSess:
        session_id = "abcdef123456"

        async def call_device_tool(self, name, args, **kwargs):
            calls.append((name, args, kwargs))
            return '{"ok": true}'

    app = ota.build_app(cfg, extras=(vision.make_router(cfg, lambda: [LiveSess()]),), control_token=CONTROL)
    async with running_app(app) as client:
        assert (await client.post("/debug/snapshot")).status == 401
        r = await client.post("/debug/snapshot", headers=_auth())
        assert r.status == 200
        data = await r.json()
        assert data["sent"] == 1
        assert calls == [(
            "self.screen.snapshot",
            {"url": "http://192.0.2.10:4411/debug/upload"},
            {"allow_raw_self": True, "allow_user_only": True},
        )]

    html = (ROOT / "src" / "admin.html").read_text(encoding="utf-8")
    assert 'api("/debug/snapshot"' in html
    assert "syncRotationUI();" in html
    assert "URL.revokeObjectURL(state.shotUrl)" in html
    assert "else if (ok === null)" in html


# ---------------- M8, M9, M10, L1-L4 ----------------

def test_m8_run_service_sh_and_paths():
    sh = (ROOT / "scripts" / "run_service.sh").read_text(encoding="utf-8")
    assert "/opt/homebrew/bin" in sh
    assert "config.local.yaml" in sh
    assert vision._ffmpeg_bin() == audio_real.FFMPEG


async def test_m9_json_guards_tts_caps_and_llm_truncation(tmp_path, monkeypatch):
    # Non-dict JSON ignored cleanly
    s = voice_session.Session(
        FakeWs(), _make_cfg(tmp_path), codec=None, tts=FakeTts(), asr=FakeAsr(), llm=FakeLlm(),
    )
    await s._on_json("[1,2,3]", vad=None)
    await s._on_json("123", vad=None)

    # SiliconFlowTts wrapped in FallbackTts
    monkeypatch.setenv("SILICONFLOW_API_KEY", "test-sf-key")
    sentinel = object()
    monkeypatch.setattr(tts_mod, "_build_matcha", lambda cfg: sentinel)
    sf_built = tts_mod.build_tts({
        "provider": "siliconflow",
        "siliconflow": {"voice": "v", "model": "m", "timeout": 12},
        "matcha": {"model_dir": "/none", "vocoder": "/none"},
    })
    assert isinstance(sf_built, tts_mod.FallbackTts)
    assert isinstance(sf_built.primary, tts_mod.SiliconFlowTts)
    assert sf_built.primary.timeout == 12.0

    # VolcTts max_bytes cap
    from tests.test_volc_tts import fake_volc, cfg as volc_cfg
    big_chunk = base64.b64encode(b"\x00" * 5000).decode()
    with fake_volc([{"code": 0, "data": big_chunk}, {"code": 20000000}]) as (url, _):
        client = tts_mod.VolcTts(volc_cfg(url, max_bytes=4096), api_key="k")
        with pytest.raises(RuntimeError, match="size cap"):
            await client.synth("hi")

    # Llm.chat truncates huge error bodies to <= 300 chars
    monkeypatch.setenv("HERMES_API_KEY", "test-hermes-key")
    async def err_handler(request):
        return aiohttp.web.Response(status=502, text="E" * 2000)

    err_app = aiohttp.web.Application()
    err_app.router.add_post("/chat/completions", err_handler)
    async with running_app(err_app) as client:
        c = llm_mod.Llm({"provider": "hermes", "hermes": {"base_url": str(client.make_url("")), "model": "m"}})
        c.url = str(client.make_url("/chat/completions"))
        c.key = "k"
        with pytest.raises(RuntimeError) as exc:
            await c.chat([{"role": "user", "content": "hi"}], "s1")
        assert "llm 502:" in str(exc.value)
        assert len(str(exc.value)) < 350


async def test_m10_history_pending_notify_and_proactive_daily_reset(tmp_path, monkeypatch):
    # self.history trimmed in place to history_rounds * 2
    s = voice_session.Session(
        FakeWs(), _make_cfg(tmp_path), codec=None, tts=FakeTts(), asr=FakeAsr(), llm=FakeLlm(),
    )
    monkeypatch.setattr(s, "_speak", lambda *a, **kw: asyncio.sleep(0))
    for i in range(5):
        await s._run_turn(time.perf_counter(), f"问题{i}")
    assert len(s.history) == 4  # history_rounds=2 -> max 4 messages

    # _PENDING_NOTIFY cap
    voice_session.take_notifications()
    for i in range(30):
        voice_session.queue_notification(f"msg-{i}")
    items = voice_session.take_notifications()
    assert len(items) == 20
    assert items[0] == "msg-10" and items[-1] == "msg-29"

    # Proactive _reset_day resets dry_run_total & _prune_slots prunes expired topics
    day1 = datetime.datetime(2026, 10, 28, 12, 0, 0)
    day2 = datetime.datetime(2026, 10, 29, 12, 0, 0)
    ctrl = proactive.ProactiveController(lambda: [], {"proactive": {"topic_cooldown_min": 30}}, clock=lambda: day1)
    ctrl.state.day = day1.date()
    ctrl.state.dry_run_total = 5
    ctrl.state.topic_last_at["old"] = day1 - datetime.timedelta(minutes=45)
    ctrl.state.topic_last_at["fresh"] = day1 - datetime.timedelta(minutes=5)
    ctrl._prune_slots(day1)
    assert "old" not in ctrl.state.topic_last_at
    assert "fresh" in ctrl.state.topic_last_at
    ctrl._reset_day(day2)
    assert ctrl.state.dry_run_total == 0


def test_l1_netguard_reraises_non_eaddrinuse(monkeypatch):
    class DenySock:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def setsockopt(self, *a):
            pass

        def bind(self, addr):
            raise OSError(errno.EACCES, "permission denied")

    monkeypatch.setattr(socket, "socket", lambda *a, **kw: DenySock())
    with pytest.raises(OSError) as exc:
        netguard.port_is_free("127.0.0.1", 4410)
    assert exc.value.errno == errno.EACCES


async def test_l2_l3_l4_mcp_normalize_fake_device_and_ws_cap(tmp_path, monkeypatch):
    # L2: POST /debug/mcp forwards normalized device_name
    sent = []

    class Sess:
        async def send_tool_call(self, name, args):
            sent.append((name, args))

    cfg = _make_cfg(tmp_path)
    app = ota.build_app(cfg, extras=(vision.make_router(cfg, lambda: [Sess()]),), control_token=CONTROL)
    async with running_app(app) as client:
        r = await client.post("/debug/mcp", json={"name": "set_volume", "arguments": {"volume": 50}}, headers=_auth())
        assert r.status == 200
    assert sent == [("self.audio_speaker.set_volume", {"volume": 50})]

    # L3: fake_device.py token resolution
    spec = importlib.util.spec_from_file_location("fake_device_test", ROOT / "scripts" / "fake_device.py")
    fake_dev = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fake_dev)
    tok_file = tmp_path / "device.token"
    tok_file.write_text("file-tok-123\n", encoding="utf-8")
    monkeypatch.delenv("ESP32_DEVICE_TOKEN", raising=False)
    assert fake_dev.resolve_token(str(tok_file)) == "file-tok-123"
    monkeypatch.setenv("ESP32_DEVICE_TOKEN", "env-tok-456")
    assert fake_dev.resolve_token(str(tok_file)) == "env-tok-456"

    # L4: server.py enforces max_connections with 1013
    server_src = (ROOT / "src" / "server.py").read_text(encoding="utf-8")
    assert "max_connections" in server_src and "1013" in server_src
