"""Security & robustness regression tests for the 2026-12-01 audit."""
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import aiohttp
import pytest
from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ota  # noqa: E402
import tools as devtools  # noqa: E402
import vision  # noqa: E402

CONTROL = "test-control-token-hardening"


def make_cfg(tmp_path, **sec_overrides):
    sec = {
        "control_token_file": str(tmp_path / "control.token"),
        "device_token_file": str(tmp_path / "device.token"),
    }
    sec.update(sec_overrides)
    return {
        "server": {
            "ws_url": "ws://127.0.0.1:4410",
            "vision_url": "http://127.0.0.1:4411/xiaozhi/vision",
            "vision_token": "",
            "timezone_minutes": 480,
            "ota_port": 4411,
        },
        "security": sec,
    }


def build_app(cfg, control_token=CONTROL):
    return ota.build_app(
        cfg,
        extras=(vision.make_router(cfg, lambda: []),),
        control_token=control_token,
    )


@asynccontextmanager
async def running(app):
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        yield client
    finally:
        await client.close()


def auth(token=CONTROL):
    return {"Authorization": f"Bearer {token}"}


# 1. Path traversal & symlink escape containment on file-serving routes

def test_safe_child_rejects_traversal_and_symlink_escape(tmp_path):
    base = tmp_path / "base"
    base.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    good = base / "snap.jpg"
    good.write_bytes(b"ok")
    escape_link = base / "link.jpg"
    escape_link.symlink_to(outside)
    hidden = base / ".hidden"
    hidden.write_text("no", encoding="utf-8")

    assert vision._safe_child(base, "snap.jpg") == good.resolve()
    for bad in ("", ".", "..", "../secret.txt", "a/b.jpg", "a\\b.jpg",
                ".hidden", "link.jpg", "bad..name.jpg", "missing.jpg"):
        assert vision._safe_child(base, bad) is None, bad


async def test_file_routes_block_symlink_escape_and_set_nosniff(tmp_path, monkeypatch):
    photos = tmp_path / "photos"
    screen = tmp_path / "screen"
    notify = tmp_path / "notify"
    for d in (photos, screen, notify):
        d.mkdir()
    secret = tmp_path / "secret.txt"
    secret.write_text("top-secret", encoding="utf-8")
    (photos / "escape.jpg").symlink_to(secret)
    (screen / "escape.png").symlink_to(secret)
    (notify / "escape.ogg").symlink_to(secret)
    (screen / "ok.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (notify / "ok.ogg").write_bytes(b"OggS")

    monkeypatch.setattr(vision, "PHOTO_DIR", photos)
    monkeypatch.setattr(vision, "SCREEN_DIR", screen)
    monkeypatch.setattr(vision, "NOTIFY_DIR", notify)

    async with running(build_app(make_cfg(tmp_path))) as client:
        assert (await client.get("/debug/photo/escape.jpg", headers=auth())).status == 404
        assert (await client.get("/screen/escape.png")).status == 404
        assert (await client.get("/notify/escape.ogg")).status == 404
        # Normal files still work and carry nosniff
        r_scr = await client.get("/screen/ok.png")
        assert r_scr.status == 200
        assert r_scr.headers["X-Content-Type-Options"] == "nosniff"
        r_not = await client.get("/notify/ok.ogg")
        assert r_not.status == 200
        assert r_not.headers["X-Content-Type-Options"] == "nosniff"


# 2. /debug/upload rate limiting, size cap, unique filenames, and disk quota pruning

async def test_upload_rate_limit_and_size_cap(tmp_path, monkeypatch):
    photos = tmp_path / "photos"
    monkeypatch.setattr(vision, "PHOTO_DIR", photos)
    cfg = make_cfg(tmp_path, upload_rate_limit_per_min=2, upload_max_bytes=4096)
    async with running(build_app(cfg)) as client:
        # Oversized body rejected with 413 (still consumes a rate slot)
        big = await client.post("/debug/upload", data=b"x" * 5000)
        assert big.status == 413
        ok = await client.post("/debug/upload", data=b"\xff\xd8\xff\xd9")
        assert ok.status == 200
        # 3rd request within 60 s triggers 429
        limited = await client.post("/debug/upload", data=b"\xff\xd8\xff\xd9")
        assert limited.status == 429


async def test_upload_unique_filenames_and_disk_quota_pruning(tmp_path, monkeypatch):
    photos = tmp_path / "photos"
    monkeypatch.setattr(vision, "PHOTO_DIR", photos)
    cfg = make_cfg(tmp_path, upload_rate_limit_per_min=20, photo_max_files=5)
    names = set()
    async with running(build_app(cfg)) as client:
        for i in range(8):
            resp = await client.post("/debug/upload", data=f"payload-{i}".encode())
            assert resp.status == 200
            names.add(Path((await resp.json())["path"]).name)
    assert len(names) == 8
    remaining = list(photos.iterdir())
    assert len(remaining) == 5


# 3. Malformed / non-dict JSON returns 400 (never 500) and OTA survives bad JSON

async def test_malformed_and_non_object_json_return_400(tmp_path):
    async with running(build_app(make_cfg(tmp_path))) as client:
        for route in ("/debug/mcp", "/debug/tool", "/debug/turn",
                      "/debug/emotion", "/debug/notify", "/debug/matrix"):
            r_bad = await client.post(route, data="{not-json", headers={
                **auth(), "Content-Type": "application/json"})
            assert r_bad.status == 400, route
            r_arr = await client.post(route, json=["not", "an", "object"], headers=auth())
            assert r_arr.status == 400, route
            assert r_arr.headers["X-Content-Type-Options"] == "nosniff"
            assert r_arr.headers["Cache-Control"] == "no-store"


async def test_ota_survives_non_object_and_null_application(tmp_path):
    async with running(build_app(make_cfg(tmp_path))) as client:
        for payload in (["list"], {"application": None}, {"application": "str"}):
            resp = await client.post("/xiaozhi/ota/", json=payload)
            assert resp.status == 200
            data = await resp.json()
            assert "websocket" in data and "token" not in data["websocket"]


async def test_debug_matrix_rejects_invalid_fps(tmp_path):
    async with running(build_app(make_cfg(tmp_path))) as client:
        for bad in (0, -1, 100, "nope"):
            resp = await client.post("/debug/matrix", json={"on": True, "fps": bad},
                                     headers=auth())
            assert resp.status == 400, bad


async def test_vision_post_rejects_non_multipart(tmp_path):
    async with running(build_app(make_cfg(tmp_path))) as client:
        resp = await client.post("/xiaozhi/vision", data=b"raw-bytes", headers=auth())
        assert resp.status == 400


# 4. Log redaction on /debug/mcp

async def test_debug_mcp_redacts_sensitive_arguments_in_logs(tmp_path, capsys):
    async with running(build_app(make_cfg(tmp_path))) as client:
        resp = await client.post(
            "/debug/mcp",
            json={"name": "self.screen.set_rotation",
                  "arguments": {"mode": "auto", "wifi_password": "super-secret-value"}},
            headers=auth(),
        )
        assert resp.status == 200
    out = capsys.readouterr().out
    assert "super-secret-value" not in out
    assert "***" in out


# 5. Device token env var & rotation tools & AppleScript focus guard

def test_device_token_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv("ESP32_DEVICE_TOKEN", "env-device-secret-token")
    assert ota.resolve_device_token(make_cfg(tmp_path)) == "env-device-secret-token"
    assert not (tmp_path / "device.token").exists()


def test_rotation_tools_registered():
    assert devtools.DEVICE_NAME["set_screen_rotation"] == "self.screen.set_rotation"
    assert devtools.DEVICE_NAME["get_screen_rotation"] == "self.screen.get_rotation"
    spec_names = {t["function"]["name"] for t in devtools.DEVICE_TOOLS}
    assert "set_screen_rotation" in spec_names
    assert "get_screen_rotation" in spec_names


def test_wechat_applescripts_check_frontmost_before_keystrokes():
    for name in ("wechat-prepare.applescript", "wechat-send-key.applescript"):
        text = (ROOT / "scripts" / name).read_text(encoding="utf-8")
        assert "if frontmost is not true then error" in text, name
