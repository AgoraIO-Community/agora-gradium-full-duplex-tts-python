"""Agent env validation and the resolved Gradium Full-Duplex TTS start request.

The start-body tests drive the real SDK session with an httpx MockTransport, so
they show the exact JSON the SDK would send, and where it would send it,
without calling Agora.
"""
import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest


def _fresh_agent_module():
    sys.modules.pop("agent", None)
    import agent

    return agent


@pytest.mark.parametrize("missing", ["AGORA_APP_ID", "AGORA_APP_CERTIFICATE"])
def test_agent_requires_agora_env(fake_env, monkeypatch, missing):
    monkeypatch.delenv(missing, raising=False)
    agent = _fresh_agent_module()
    with pytest.raises(ValueError):
        agent.Agent()


@pytest.mark.parametrize("value", ["", "  "])
def test_agent_requires_gradium_api_key(fake_env, monkeypatch, value):
    monkeypatch.setenv("GRADIUM_API_KEY", value)
    agent = _fresh_agent_module()
    with pytest.raises(ValueError) as excinfo:
        agent.Agent()
    assert str(excinfo.value) == "missing required Gradium settings: GRADIUM_API_KEY (set it in server/.env)"


def test_agent_requires_gradium_api_key_when_unset(fake_env, monkeypatch):
    monkeypatch.delenv("GRADIUM_API_KEY", raising=False)
    agent = _fresh_agent_module()
    with pytest.raises(ValueError, match="GRADIUM_API_KEY"):
        agent.Agent()


DEFAULT_SPEAKERS = [("Sydney", "jtEKaLYNn6iif5PR"), ("John", "KWJiFWu2O9nMPYcR")]
OVERRIDE_KEYS = (
    "GRADIUM_VOICE_ID_1",
    "GRADIUM_VOICE_ID_2",
    "GRADIUM_SPEAKER_1_NAME",
    "GRADIUM_SPEAKER_2_NAME",
)


def test_default_speakers_when_unset(fake_env):
    agent = _fresh_agent_module()
    instance = agent.Agent()
    assert instance.gradium_api_key == "gradium-key"
    assert [(s.name, s.voice_id) for s in instance.speakers] == DEFAULT_SPEAKERS


@pytest.mark.parametrize("blank", ["", "   "])
def test_default_speakers_when_blank(fake_env, monkeypatch, blank):
    for key in OVERRIDE_KEYS:
        monkeypatch.setenv(key, blank)
    agent = _fresh_agent_module()
    assert [(s.name, s.voice_id) for s in agent.Agent().speakers] == DEFAULT_SPEAKERS


def test_overrides_are_applied(fake_env, monkeypatch):
    monkeypatch.setenv("GRADIUM_VOICE_ID_1", " voice-one ")
    monkeypatch.setenv("GRADIUM_VOICE_ID_2", "voice-two")
    monkeypatch.setenv("GRADIUM_SPEAKER_1_NAME", " Ivy ")
    monkeypatch.setenv("GRADIUM_SPEAKER_2_NAME", "Max")
    agent = _fresh_agent_module()
    instance = agent.Agent()
    assert [(s.name, s.voice_id) for s in instance.speakers] == [
        ("Ivy", "voice-one"),
        ("Max", "voice-two"),
    ]
    assert instance.speaker_names == ["Ivy", "Max"]


def test_overrides_are_independent(fake_env, monkeypatch):
    monkeypatch.setenv("GRADIUM_VOICE_ID_2", "voice-two")
    agent = _fresh_agent_module()
    assert [(s.name, s.voice_id) for s in agent.Agent().speakers] == [
        ("Sydney", "jtEKaLYNn6iif5PR"),
        ("John", "voice-two"),
    ]


@pytest.mark.parametrize(
    "first,second,match",
    [
        ("{Ivy}", "Max", "GRADIUM_SPEAKER_1_NAME"),
        ("Max", "Max", "must differ"),
        ("", "Sydney", "must differ"),
    ],
)
def test_invalid_speaker_names(fake_env, monkeypatch, first, second, match):
    monkeypatch.setenv("GRADIUM_SPEAKER_1_NAME", first)
    monkeypatch.setenv("GRADIUM_SPEAKER_2_NAME", second)
    agent = _fresh_agent_module()
    with pytest.raises(ValueError, match=match):
        agent.Agent()


def test_system_prompt_and_greeting_use_speaker_tags():
    agent = _fresh_agent_module()
    prompt = agent.build_system_prompt("Ivy", "Max")
    for expected in (
        "You are Ivy and Max,",
        "plan and brainstorm a voice AI agent",
        "Either of you can speak first",
        "{Ivy} Hi! {Max} Hello.",
        "Start every reply with a speaker tag",
        "Only use the names Ivy and Max in braces.",
        "Write numbers, percentages and units as words.",
    ):
        assert expected in prompt
    assert "Sydney" not in prompt and "John" not in prompt
    assert (
        agent.build_greeting("Sydney", "John")
        == "{Sydney} Hi, I'm Sydney. {John} And I'm John. We help you plan and brainstorm voice agents. What would you like to build?"
    )


def test_system_prompt_matches_golden():
    """Pins the exact default prompt. The Go and Next.js recipes keep a
    byte-identical copy of tests/fixtures/system-prompt.txt."""
    agent = _fresh_agent_module()
    golden = (Path(__file__).parent / "fixtures" / "system-prompt.txt").read_text(encoding="utf-8")
    assert agent.build_system_prompt("Sydney", "John") == golden


def _mock_platform(monkeypatch, stop_status=200, stop_body=None):
    """Answer the SDK's v3 Platform API requests; record (method, url, headers, body)."""
    requests = []

    async def send(self, request, **kwargs):
        requests.append((request.method, str(request.url), dict(request.headers), json.loads(request.content or "{}")))
        if str(request.url).endswith(":stop"):
            body = stop_body if stop_body is not None else {
                "agent_session_id": "session-id", "status": "stopping", "create_ts": 1, "stop_ts": None, "failure": None
            }
            return httpx.Response(stop_status, json=body, request=request)
        return httpx.Response(200, json={"agent_session_id": "session-id", "create_ts": 1, "status": "running"}, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    return requests


def _start_and_capture(agent_module, monkeypatch):
    """Start through the real SDK session; capture the ephemeral start request."""
    requests = _mock_platform(monkeypatch)
    instance = agent_module.Agent()
    result = asyncio.run(instance.start(channel_name="room-1", agent_uid=1234, user_uid=5678))
    assert len(requests) == 1
    return result, requests[0]


def test_start_sends_gradium_full_duplex_tts_as_ephemeral_session(fake_env, monkeypatch):
    agent = _fresh_agent_module()

    result, (method, url, headers, body) = _start_and_capture(agent, monkeypatch)
    assert result == {
        "agent_id": "session-id",
        "channel_name": "room-1",
        "status": "started",
    }

    # Early access: an ephemeral v3 session with the avatar-actions feature header.
    assert (method, url) == (
        "POST",
        f"https://agents.api.agora.io/v1/projects/{fake_env['AGORA_APP_ID']}/sessions/ephemeral",
    )
    assert headers["agora-feature"] == "avatar-actions"

    config = body["agent"]
    assert {"advanced_features", "parameters"}.isdisjoint(config)
    assert config["instructions"] == agent.build_system_prompt("Sydney", "John")
    assert config["greeting"] == {"mode": "text", "text": agent.build_greeting("Sydney", "John")}
    pipeline = config["pipeline"]
    assert "mllm" not in pipeline

    # ASR: Agora's built-in Ares, English.
    assert pipeline["asr"]["vendor"] == "ares"
    assert pipeline["asr"]["language"] == "en-US"

    # LLM: Agora-managed OpenAI, with no key or URL.
    llm = pipeline["llm"]
    assert llm["vendor"] == "openai" and llm["model"] == "gpt-4o-mini"
    assert llm["credential"] == {"mode": "managed"}
    for key in ("api_key", "url"):
        assert key not in llm, f"managed llm must not send {key}"

    # TTS: Gradium with two speakers in order, and no single voice_id.
    tts = pipeline["tts"]
    assert tts["vendor"] == "gradium"
    assert "gradium-key" in json.dumps(tts["credential"])
    assert "voice_id" not in tts.get("params", {})
    assert tts["params"]["speakers"] == [
        {"name": "Sydney", "voice_id": "jtEKaLYNn6iif5PR"},
        {"name": "John", "voice_id": "KWJiFWu2O9nMPYcR"},
    ]

    # v2-only fields are gone; RTC settings live on the transport.
    raw = json.dumps(body)
    for gone in ("enable_rtm", "data_channel", "enable_metrics", "enable_error_message", "enable_string_uid", "expires_in"):
        assert gone not in raw, f"v3 body must not contain {gone}"
    transport = body["transport"]
    assert transport["type"] == "rtc" and transport["channel"] == "room-1"
    assert transport["uid"] == "1234" and transport["subscribe_uids"] == ["5678"]
    assert transport["audio_scenario"] == "chorus" and transport["token"]
    assert body["lifecycle"] == {"idle_timeout_ms": 30000, "max_duration_ms": 3600000}


def test_dry_run_start_body(fake_env, monkeypatch, capsys):
    """Print the resolved start request. Run with: pytest -k dry_run -s"""
    agent = _fresh_agent_module()
    _, (method, url, headers, body) = _start_and_capture(agent, monkeypatch)
    body["transport"]["token"] = "<agent token>"
    redacted = json.dumps(body, indent=2, sort_keys=True).replace("gradium-key", "<GRADIUM_API_KEY>")
    with capsys.disabled():
        print(f"\n{method} {url}\nagora-feature: {headers.get('agora-feature')}")
        print(redacted)


def test_start_validates_arguments(fake_env, monkeypatch):
    agent = _fresh_agent_module()
    from agora_agent.agentkit import Agent as AgoraAgent

    monkeypatch.setattr(AgoraAgent, "create_async_session", lambda self, **k: None)
    instance = agent.Agent()
    with pytest.raises(ValueError):
        asyncio.run(instance.start(channel_name="", agent_uid=1, user_uid=2))
    with pytest.raises(ValueError):
        asyncio.run(instance.start(channel_name="c", agent_uid=0, user_uid=2))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"channel_name": "c" * 65, "agent_uid": 1, "user_uid": 2},
        {"channel_name": "\u00e9" * 33, "agent_uid": 1, "user_uid": 2},  # 66 UTF-8 bytes
        {"channel_name": "c", "agent_uid": 2147483648, "user_uid": 2},
        {"channel_name": "c", "agent_uid": 1, "user_uid": 2147483648},
    ],
)
def test_start_rejects_values_beyond_rtc_limits(fake_env, monkeypatch, kwargs):
    agent = _fresh_agent_module()
    from agora_agent.agentkit import Agent as AgoraAgent

    created = []
    monkeypatch.setattr(AgoraAgent, "create_async_session", lambda self, **k: created.append(k))
    with pytest.raises(ValueError):
        asyncio.run(agent.Agent().start(**kwargs))
    assert created == []


def test_stop_uses_active_session_then_stops_by_id(fake_env, monkeypatch):
    agent = _fresh_agent_module()

    class FakeSession:
        def __init__(self):
            self.stopped = False

        async def start(self):
            return "session-xyz"

        async def stop(self):
            self.stopped = True

    session = FakeSession()
    from agora_agent.agentkit import Agent as AgoraAgent

    monkeypatch.setattr(AgoraAgent, "create_async_session", lambda self, **k: session)
    instance = agent.Agent()

    by_id = []

    async def stop_agent(agent_id):
        by_id.append(agent_id)

    monkeypatch.setattr(instance.client, "stop_agent", stop_agent)

    asyncio.run(instance.start(channel_name="ch", agent_uid=111, user_uid=222))
    asyncio.run(instance.stop("session-xyz"))
    assert session.stopped is True
    assert by_id == []

    # Not started by this process, for example after a restart.
    asyncio.run(instance.stop("unknown-id"))
    assert by_id == ["unknown-id"]


def test_stop_by_id_uses_v3_session_stop(fake_env, monkeypatch):
    """The stop-by-ID fallback calls sessions/{id}:stop with no feature header."""
    agent = _fresh_agent_module()
    requests = _mock_platform(monkeypatch)
    asyncio.run(agent.Agent().stop("agent-9"))
    (method, url, headers, _), = requests
    assert (method, url) == (
        "POST",
        f"https://agents.api.agora.io/v1/projects/{fake_env['AGORA_APP_ID']}/sessions/agent-9:stop",
    )
    assert "agora-feature" not in headers


@pytest.mark.parametrize(
    "status,reason",
    [(409, "TaskNotRunning"), (404, "TaskNotFound")],
)
def test_stop_treats_finished_sessions_as_stopped(fake_env, monkeypatch, status, reason):
    agent = _fresh_agent_module()
    _mock_platform(monkeypatch, stop_status=status, stop_body={"reason": reason, "message": "done"})
    asyncio.run(agent.Agent().stop("gone"))
