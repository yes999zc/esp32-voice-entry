# Changelog

All notable changes to this project are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.2.5] - 2026-12-02

### Privacy & Fixtures
- Replaced purged real microphone WAV fixtures in `tests/fixtures/segments/` with
  deterministic synthetic 16 kHz mono PCM waveforms matching the target RMS and
  duration envelopes in `tests/test_noise_gate_real_audio.py`.
- Removed personal paths/nicknames from `config.example.yaml`, `scripts/flash.sh`,
  `scripts/make_nvs_ota.py`, and `src/session.py`.
- Expanded `.github/workflows/privacy-scan.yml` to block hardcoded `/Users/<user>`
  paths, hardware MAC addresses, and leaked `sk-`/`ghp_` secret prefixes alongside
  private LAN IP and `PRIVACY_TERMS` checks.

### Security & Reliability
- **MEDIA containment & SSRF guard**: restricted local `MEDIA:` paths to scratch
  directories with symlink/extension checks, randomized `SCREEN_DIR` output names,
  bounded `sips` error handling, and restricted HTTP(S) `MEDIA:` URLs to the
  server's own origin.
- **MCP bridge & tool authorization**: added explicit allowlist enforcement in
  `scripts/mcp_device.py`, `withUserTools` protocol coordination in
  `src/protocol.py`, `allow_raw_self` / `allow_user_only` / `update_face` flags on
  `Session.call_device_tool`, and firmware-name matching for `SLOW_TOOLS` /
  `SESSION_ENDING`.
- **WeChat send safety**: gated voice WeChat sending behind the two-step spoken
  confirmation flow (`wechat.require_confirm: true` by default), added clipboard
  save/restore in `scripts/wechat-*.applescript`, removed dead stage branches, and
  added ephemeral 15 s cleanup for private `SCREEN_DIR` previews.
- **Detached Hermes turn isolation**: isolated timed-out Hermes turns from live
  session speech/tool calls, cancelled slow-ack tasks, avoided duplicate proactive
  queueing, and cancelled Hermes tasks directly on explicit abort/barge/disconnect.
- **`/debug/upload` hardening**: rejected cross-origin `Origin` headers (403),
  enforced JPEG magic bytes (`\xff\xd8\xff`, 415), streamed raw bodies against
  `upload_max_bytes`, and returned basename `"file"` instead of absolute `"path"`.
- **Audio & WebSocket resilience**: created a dedicated `OpusCodec` per session,
  guarded Opus decode errors, added non-blocking `audio.resample_async()` with
  timeout + child reaping, and capped max concurrent WebSocket connections (1013).
- **Proactive, voice parsing & `/admin` fixes**: verified `speak_announcement()`
  return value and re-checked mute/idle after `emotion_lead_ms`; unwound barge-in
  turns cleanly; resolved pending MCP futures and cancelled tracked background and
  catch-up tasks on shutdown; prevented reminder double-speaking and guarded
  confirm/reminder with turn timeouts; fixed screenshot trigger precedence,
  rotation negations/exclusions, `strip_wake()` variants, and muted wake ack; added
  auth-gated `POST /debug/snapshot` and `/admin` UI/auth/signOut fixes; hardened
  `SiliconFlowTts` (timeout + `FallbackTts`), `VolcTts` (PCM cap), `Llm.chat`
  error truncation, `netguard.port_is_free`, `run_service.sh` PATH/config
  defaults, `fake_device.py` Bearer token support, and bounded memory/daily reset.
- Added comprehensive regression tests in `tests/test_audit_fixes_20261202.py`.

## [0.2.4] - 2026-12-02

### Added
- Pre-synthesized spoken wake acknowledgement (`conversation.wake_ack_phrase`,
  default `"我在。"` with `wake_ack_cooldown_s: 1.5`) so saying only the wake
  word ("你好小智") gives immediate audible feedback without opening an LLM
  turn or emitting `stt`.
- Deterministic direct voice screen-rotation commands in `src/session.py`
  (`parse_rotation_command` / `_handle_rotation_command`: toggle, `auto`,
  `lock` to disable auto-rotate, `0`, `180`, and `query` while excluding
  camera-flip phrases), responding in ~1 s even before an upstream MCP client
  reloads its tool list.
- Unit tests in `tests/test_voice_ux.py`.

### Changed
- Lowered default `audio.device_volume` from `85` to `65` in
  `config.example.yaml` to avoid PA amplifier clipping and nonlinear echo
  spikes (0.37–0.53 RMS) on USB-hub / inverted desk placement that broke device
  AEC and caused 0.5 s self-barge-in.

## [0.2.3] - 2026-12-02

### Security & Fixes
- Fixed `POST /debug/reminder` returning `500` on non-object JSON (now `400` via
  `_read_json_object`).
- Replaced raw `request.multipart()` reads on `/debug/upload` and
  `/xiaozhi/vision` with a bounded streaming helper (`_read_multipart_bounded`)
  that caps cumulative bytes across *all* parts (including unknown fields) and
  returns `400` instead of `500` on malformed multipart payloads.
- Preserved `X-Content-Type-Options: nosniff` (and `Cache-Control: no-store` on
  `/debug/*`) across raised `web.HTTPException` responses (404/405).
- Fixed `wechat_send._osascript()` to kill and reap timed-out `osascript`
  children; unlinked temporary WeChat screenshots after preview; added
  `SCREEN_DIR` quota pruning and safe filename resolution in `_show_screen()`.
- Hardened `/debug/notify` (unique suffix, partial `.ogg` cleanup on error,
  `wss://` -> `https://` base), `/debug/matrix` (dynamic `fps`, cleanup on
  shutdown), and `/debug/photo/latest` (`stat()` race guard).
- Updated `/admin` to sync live rotation mode/angle/IMU state via
  `self.screen.get_rotation` on refresh and report firmware `set_rotation` errors.

## [0.2.2] - 2026-12-01

### Added
- Voice/MCP tools `set_screen_rotation` / `get_screen_rotation` and a Screen
  Rotation control (`Auto (IMU)` / `0°` / `180°`) in `/admin` for firmware with
  ICM-42607 auto-rotation (`v2.5.3-persona.9`).
- Redacted 2026-12-01 functional & security audit (`docs/audit-2026-12-01.md`)
  and regression suite (`tests/test_security_hardening.py`).

### Security & Fixes
- Hardened `/screen/{name}`, `/notify/{name}`, and `/debug/photo/{name}` with
  strict basename/containment checks blocking traversal and symlink escapes,
  plus `X-Content-Type-Options: nosniff` and `Cache-Control: no-store` on
  `/debug/*` responses.
- Added per-IP rate limiting (`429`), 2 MiB size cap (`413`), unique filenames,
  and disk quota pruning for `/debug/upload`, `PHOTO_DIR`, and `NOTIFY_DIR`
  (plus `.wav` temp cleanup and `ffmpeg` timeout on `/debug/notify`).
- Redacted sensitive arguments in `/debug/mcp` logs and sanitized untrusted
  headers/OTA fields before logging.
- Returned `400` instead of `500` on malformed/non-object JSON across `/debug/*`
  and `/xiaozhi/ota/`, invalid `fps` in `/debug/matrix`, and non-multipart
  requests on `/xiaozhi/vision`.
- Added explicit `WeChat` frontmost verification to `scripts/wechat-*.applescript`,
  moved temporary screenshots in `src/session.py` out of predictable `/tmp`
  paths into a `0700` cache directory with cleanup, and offloaded blocking
  subprocess calls with `asyncio.to_thread`.
- Added `pythonpath = .` to `pytest.ini`, removed dead
  `conversation.timeout_seconds` from `config.example.yaml`, and added
  `ESP32_DEVICE_TOKEN` env support in `resolve_device_token`.

## [0.2.1] - 2026-11-06

### Added
- Desk Mate / 桌面伙伴 branding in the console, with the logo served from `/admin/logo.png`.
- Console, on-device screen and Desk Mate Cube previews in the README.
- A pytest GitHub Actions workflow (`.github/workflows/tests.yml`) running the full
  suite on Python 3.13 against `config.example.yaml`.

### Changed
- The macOS launchd entrypoint (`scripts/run_service.sh`) is part of the repository;
  restart with `launchctl kickstart -k gui/$(id -u)/com.bakey.esp32-voice`.
- Committed the redacted 2026-11-04 security audit (`docs/audit-2026-11-04.md`).
- `docs/HANDOFF.md` records the 2026-11-06 state check and the remaining security work.

## [0.2.0] - 2026-11-04

- Refreshed bilingual console with onboarding, device overview and remote wake.
- Added a bilingual introduction, deployment guide and AI-assisted setup prompts.
- Added device pairing and acknowledged remote wake for compatible firmware.

## [0.1.0] - 2026-10-28

First externally usable release.

### Added
- Voice entry over WebSocket/Opus: wake word, VAD, ASR, Hermes/DeepSeek LLM, Volc TTS, barge-in.
- Six-state expression protocol and server-side state/emotion cues.
- Mute truth on the server (`MuteState`, `/debug/mute`) with device-side sync and avatar mute trigger.
- Home Assistant light aliases and device tools (photo, volume, brightness, theme, status).
- A/B/C information views plus A idle Chromium-dino strip and D 480x150 dino game view.
- Hermes self-awareness: backend/version/model answers via `hermes_info`, and screen self-view via `show_screen`.
- Chinese UI font stack and paper/ink UI v2 visual language.

### Known limitations
- Dino game: pterodactyl uses one official frame (no wing animation); measured ~25 fps, 30 fps target not reached.
- Validated on one ESP32-S3 board and 2.4 GHz Wi-Fi only.
- Firmware is a fork build; see companion tag `v2.5.3-persona.1`.
