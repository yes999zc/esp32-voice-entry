"""WebSocket entrypoint for the ESP32 desktop terminal."""
import argparse
import asyncio
import hmac
import signal
import time
from pathlib import Path

import yaml
from websockets.asyncio.server import serve

from audio import Asr, OpusCodec, resample, resample_async
from llm import Llm
from session import Session, active_sessions
from tts import build_tts
import mute
import netguard
import ota
import vision

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MAX_WS_CONNECTIONS = 16


def load_config(path: Path) -> dict:
    with open(path) as fh:
        return yaml.safe_load(fh)


async def main(config_path: Path):
    cfg = load_config(config_path)
    # Single-instance gate: both ports must be free before any expensive init.
    # launchd KeepAlive would otherwise restart a second instance every 10 s and
    # turn one bind failure into a traceback loop (2026-10-30). Exits with a
    # single "[fatal] port ..." line and status 1.
    host = cfg["server"].get("host") or "0.0.0.0"
    port = int(cfg["server"]["port"])
    ota_port = int(cfg["server"]["ota_port"])
    netguard.ensure_ports_free(host, (port, ota_port))
    # The single mute truth: loaded before the first session can connect, then
    # injected into both the 4410 pipeline and the 4411 control handlers.
    mute_cfg = cfg.get("mute") or {}
    mute_state = mute.configure(
        path=mute_cfg.get("path"),
        log_interval_s=mute_cfg.get("log_interval_s", mute.DEFAULT_LOG_INTERVAL_S))
    t0 = time.perf_counter()
    asr = Asr(cfg["asr"]["model_dir"])
    tts = build_tts(cfg["tts"])
    llm = Llm(cfg["llm"])
    try:
        info = await llm.hermes_info()
        cfg["llm"]["hermes_version"] = info.get("version") or "unknown"
        cfg["llm"]["hermes_model"] = info.get("model") or cfg["llm"].get("model", "unknown")
    except Exception:
        cfg["llm"].setdefault("hermes_version", "unknown")
        cfg["llm"].setdefault("hermes_model", cfg["llm"].get("model", "unknown"))
    print(f"[init] backend version={cfg['llm']['hermes_version']}", flush=True)
    print(f"[init] models {time.perf_counter() - t0:.1f}s, "
          f"tts={cfg['tts']['provider']} llm={cfg['llm']['provider']}", flush=True)

    filler_cache = {}
    for phrase in cfg["conversation"].get("filler_phrases") or []:
        pcm, rate = await tts.synth(phrase)
        filler_cache[phrase] = await resample_async(pcm, rate, cfg["audio"]["sample_rate"])
    if filler_cache:
        print(f"[init] filler ready: {list(filler_cache)}", flush=True)

    wake_ack_pcm = None
    wake_ack_phrase = str(cfg["conversation"].get("wake_ack_phrase") or "").strip()
    if wake_ack_phrase:
        pcm, rate = await tts.synth(wake_ack_phrase)
        wake_ack_pcm = await resample_async(pcm, rate, cfg["audio"]["sample_rate"])
        print(f"[init] wake ack ready: {wake_ack_phrase!r}", flush=True)

    max_conns = max(1, int(cfg["server"].get("max_connections", DEFAULT_MAX_WS_CONNECTIONS)))

    async def handler(ws):
        auth = ws.request.headers.get("Authorization", "")
        scheme, _, presented = auth.partition(" ")
        if scheme.lower() != "bearer" or not hmac.compare_digest(
                presented.strip(), device_token):
            print(f"[auth] rejected WebSocket client {ws.remote_address}", flush=True)
            await ws.close(code=1008, reason="device pairing required")
            return
        if len(active_sessions()) >= max_conns:
            print(f"[conn] rejected {ws.remote_address}: max_connections={max_conns} reached",
                  flush=True)
            await ws.close(code=1013, reason="too many connections")
            return
        codec = OpusCodec(cfg["audio"]["sample_rate"], cfg["audio"]["frame_ms"],
                          cfg["audio"]["channels"])
        session = Session(ws, cfg, codec, tts, asr, llm, filler_cache=filler_cache,
                          mute=mute_state, wake_ack_pcm=wake_ack_pcm)
        print(f"[conn] {ws.remote_address}", flush=True)
        await session.run()

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    control_token = ota.resolve_control_token(cfg)
    device_token = ota.resolve_device_token(cfg)
    # The device expects the camera token on POST /xiaozhi/vision; empty config
    # means "reuse the control token" so no extra secret has to be managed.
    cfg["server"]["vision_token"] = ota.effective_vision_token(cfg, control_token)

    # A bind can still be lost to another process that grabbed the port between
    # the probe and listen(); report it exactly like the pre-flight failure.
    ota_runner = None
    try:
        ota_runner = await ota.start(cfg,
                                     extras=(vision.make_router(cfg, active_sessions, tts=tts,
                                                                resample=resample,
                                                                mute_state=mute_state),),
                                     control_token=control_token)
        # The board spends most of its life in Wi-Fi modem sleep and answers a ping
        # hundreds of milliseconds late (measured 789-840 ms round trip against 5-10 ms
        # awake). The library defaults are 20 s / 20 s, which is fine for a laptop but
        # turns a sleepy device into a flapping connection; be generous instead.
        async with serve(handler, host, port, max_size=1 << 20,
                         ping_interval=30, ping_timeout=90):
            print(f"[ready] ws://{host}:{port}", flush=True)
            await stop.wait()
    except OSError as exc:
        netguard.handle_bind_error(exc, host, (port, ota_port))
    finally:
        if ota_runner is not None:
            await ota_runner.cleanup()
    print("[exit]", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    local_cfg = ROOT / "config.local.yaml"
    default_cfg = local_cfg if local_cfg.exists() else ROOT / "config.example.yaml"
    ap.add_argument("--config", default=str(default_cfg))
    args = ap.parse_args()
    asyncio.run(main(Path(args.config)))
