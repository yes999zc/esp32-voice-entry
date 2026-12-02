"""Tests for voice UX fixes: standalone wake acknowledgement and direct screen rotation."""
import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

sys.modules.setdefault("opuslib", types.ModuleType("opuslib"))

import session as voice_session  # noqa: E402

RATE = 16000


def _make_cfg(wake_ack_phrase: str = "", wake_ack_cooldown_s: float = 1.5) -> dict:
    return {
        "audio": {"sample_rate": RATE, "frame_ms": 60, "channels": 1},
        "llm": {
            "provider": "deepseek",
            "model": "fake",
            "routing": {"enabled": False},
            "max_tool_rounds": 1,
            "device_tools": True,
            "stream_tts": False,
            "history_rounds": 4,
            "system_prompt": "test",
        },
        "conversation": {
            "thinking_face": "",
            "cue_restore_face": "",
            "filler_chime_ms": 0,
            "barge_in": True,
            "filler_phrases": [],
            "wake_ack_phrase": wake_ack_phrase,
            "wake_ack_cooldown_s": wake_ack_cooldown_s,
        },
        "safety": {"confirm_tools": []},
    }


class FakeWs:
    def __init__(self):
        self.sent = []

    async def send(self, data):
        self.sent.append(data)


class FakeAsr:
    def __init__(self, text: str):
        self.text = text

    def transcribe(self, seg, rate):
        return self.text


class FakeTts:
    def __init__(self):
        self.calls: list[str] = []

    async def synth(self, text: str):
        self.calls.append(text)
        return np.zeros(160, dtype=np.int16), RATE


class FailingLlm:
    provider = "deepseek"
    model = "fake"

    async def chat(self, *args, **kwargs):
        raise AssertionError("LLM must not be called")


def _speech(seconds: float = 0.8) -> np.ndarray:
    return np.full(int(RATE * seconds), 3000, dtype=np.int16)


@pytest.mark.parametrize("text,expected", [
    ("旋转屏幕。", "toggle"),
    ("把屏幕翻转一下", "toggle"),
    ("把屏幕旋转180度", "180"),
    ("屏幕倒过来", "180"),
    ("把屏幕转成正向", "0"),
    ("屏幕转回零度", "0"),
    ("开启屏幕自动旋转", "auto"),
    ("画面切到重力自动", "auto"),
    ("关闭屏幕自动旋转", "lock"),
    ("取消自动旋转", "lock"),
    ("屏幕现在多少度", "query"),
    ("查询屏幕方向", "query"),
    ("翻转摄像头", None),
    ("把摄像头旋转180度", None),
    ("屏幕亮度调到80", None),
    ("把屏幕换成深色主题", None),
    ("今天天气怎么样", None),
])
def test_parse_rotation_command(text, expected):
    assert voice_session.parse_rotation_command(text) == expected


async def test_wake_only_speaks_pre_synthesized_ack_with_cooldown(monkeypatch):
    ws = FakeWs()
    tts = FakeTts()
    pcm = np.zeros(320, dtype=np.int16)
    s = voice_session.Session(
        ws, _make_cfg(wake_ack_phrase="我在。", wake_ack_cooldown_s=1.5),
        codec=None, tts=tts, asr=FakeAsr("你好，小志。"), llm=FailingLlm(),
        wake_ack_pcm=pcm,
    )
    spoken = []

    async def fake_speak(text, data, t0, label="tts", answer=False, announce=True):
        spoken.append((text, label, answer, len(data)))

    monkeypatch.setattr(s, "_speak", fake_speak)

    await s._handle_turn(_speech(0.8))
    assert spoken == [("我在。", "wake", False, 320)]
    assert tts.calls == []  # used pre-synthesized buffer
    assert all(
        (json.loads(m).get("type") != "stt")
        for m in ws.sent if isinstance(m, str)
    )

    # Immediate repeat within cooldown is suppressed.
    await s._handle_turn(_speech(0.8))
    assert len(spoken) == 1

    # After cooldown expires, ack fires again.
    s._last_wake_ack_at -= 5.0
    await s._handle_turn(_speech(0.8))
    assert len(spoken) == 2


@pytest.mark.parametrize("raw_text", ["", "   ", "。", "..."])
async def test_empty_or_punctuation_asr_never_triggers_wake_ack(raw_text, monkeypatch):
    ws = FakeWs()
    tts = FakeTts()
    pcm = np.zeros(320, dtype=np.int16)
    s = voice_session.Session(
        ws, _make_cfg(wake_ack_phrase="我在。", wake_ack_cooldown_s=1.5),
        codec=None, tts=tts, asr=FakeAsr(raw_text), llm=FailingLlm(),
        wake_ack_pcm=pcm,
    )
    spoken = []
    monkeypatch.setattr(s, "_speak", lambda *a, **kw: spoken.append(a))
    await s._handle_turn(_speech(0.8))
    assert spoken == []
    assert tts.calls == []


async def test_wake_only_stays_silent_when_ack_disabled(monkeypatch):
    ws = FakeWs()
    tts = FakeTts()
    s = voice_session.Session(
        ws, _make_cfg(wake_ack_phrase=""),
        codec=None, tts=tts, asr=FakeAsr("你好，小志。"), llm=FailingLlm(),
    )
    spoken = []
    monkeypatch.setattr(s, "_speak", lambda *a, **kw: spoken.append(a))
    await s._handle_turn(_speech(0.8))
    assert spoken == []
    assert tts.calls == []


async def test_voice_rotation_toggle_auto_query_and_error(monkeypatch):
    ws = FakeWs()
    tts = FakeTts()
    s = voice_session.Session(
        ws, _make_cfg(), codec=None, tts=tts, asr=FakeAsr(""), llm=FailingLlm(),
    )
    tool_calls = []
    replies = []

    async def fake_call_device_tool(name, args, **kwargs):
        tool_calls.append((name, args))
        if name == "get_screen_rotation":
            return json.dumps({"mode": "auto", "angle": 180, "imu_present": True})
        if name == "set_screen_rotation":
            mode = args["mode"]
            if mode == "fail":
                return json.dumps({"ok": False, "error": "boom"})
            angle = 0 if mode == "0" else 180
            return json.dumps({"ok": True, "mode": mode, "angle": angle, "imu_present": True})
        raise AssertionError(f"unexpected tool {name}")

    async def fake_say_text(t0, sentence):
        replies.append(sentence)

    monkeypatch.setattr(s, "call_device_tool", fake_call_device_tool)
    monkeypatch.setattr(s, "_say_text", fake_say_text)

    await s._run_turn(0.0, "旋转屏幕。")
    assert tool_calls[-2:] == [
        ("get_screen_rotation", {}),
        ("set_screen_rotation", {"mode": "0"}),
    ]
    assert "正向" in replies[-1]

    await s._run_turn(0.0, "开启屏幕自动旋转")
    assert tool_calls[-1] == ("set_screen_rotation", {"mode": "auto"})
    assert "自动旋转" in replies[-1]

    await s._run_turn(0.0, "关闭屏幕自动旋转")
    assert tool_calls[-2:] == [
        ("get_screen_rotation", {}),
        ("set_screen_rotation", {"mode": "180"}),
    ]
    assert "关闭自动旋转" in replies[-1]

    await s._run_turn(0.0, "屏幕现在多少度")
    assert tool_calls[-1] == ("get_screen_rotation", {})
    assert "180" in replies[-1]

    # Firmware error path on toggle must not fall through to set_screen_rotation
    fail_calls = []

    async def fail_tool(name, args, **kwargs):
        fail_calls.append((name, args))
        return json.dumps({"ok": False, "error": "device did not answer"})

    monkeypatch.setattr(s, "call_device_tool", fail_tool)
    await s._run_turn(0.0, "旋转屏幕")
    assert fail_calls == [("get_screen_rotation", {})]
    assert "没读到屏幕方向" in replies[-1]

    await s._run_turn(0.0, "把屏幕旋转180度")
    assert "没切换成功" in replies[-1]
