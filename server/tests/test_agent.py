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


def _start_and_capture(agent_module):
    """Start through the real SDK session; capture the join request."""
    from agora_agent import Area, AsyncAgora

    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"agent_id": "agent-xyz", "create_ts": 1, "status": "RUNNING"})

    client = AsyncAgora(
        area=Area.US,
        app_id="0123456789abcdef0123456789abcdef",
        app_certificate="fedcba9876543210fedcba9876543210",
        httpx_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    instance = agent_module.Agent(client=client)
    result = asyncio.run(instance.start(channel_name="room-1", agent_uid=1234, user_uid=5678))
    assert len(requests) == 1
    return result, requests[0]


def test_start_sends_gradium_full_duplex_tts_pipeline_to_preview_endpoint(fake_env):
    agent = _fresh_agent_module()
    from agora_agent.agentkit.preview import PREVIEW_API_BASE_URL, PreviewFeatures

    result, request = _start_and_capture(agent)
    assert result == {
        "agent_id": "agent-xyz",
        "channel_name": "room-1",
        "status": "started",
    }

    # Preview route: preview base URL and the Gradium speakers gate.
    assert str(request.url).startswith(PREVIEW_API_BASE_URL)
    assert str(request.url).endswith("/join")
    assert request.headers["agora-feature"] == PreviewFeatures.GRADIUM_SPEAKERS

    body = json.loads(request.content)
    props = body["properties"]
    assert "mllm" not in props

    # ASR: Agora's built-in Ares, English.
    assert props["asr"]["vendor"] == "ares"
    assert props["asr"]["language"] == "en-US"

    # LLM: Agora-managed OpenAI. The SDK turns the model into a top-level preset
    # and sends no key, URL, vendor or model in the llm block.
    assert body["preset"] == "openai_gpt_4o_mini"
    llm = props["llm"]
    for key in ("api_key", "url", "vendor", "params"):
        assert key not in llm, f"managed llm must not send {key}"
    assert llm["greeting_message"] == agent.build_greeting("Sydney", "John")
    assert llm["system_messages"] == [
        {"role": "system", "content": agent.build_system_prompt("Sydney", "John")}
    ]

    # TTS: Gradium with two speakers in order, and no single voice_id.
    tts = props["tts"]
    assert tts["vendor"] == "gradium"
    assert tts["params"]["api_key"] == "gradium-key"
    assert "voice_id" not in tts["params"]
    assert tts["params"]["speakers"] == [
        {"name": "Sydney", "voice_id": "jtEKaLYNn6iif5PR"},
        {"name": "John", "voice_id": "KWJiFWu2O9nMPYcR"},
    ]

    assert props["advanced_features"]["enable_rtm"] is True
    assert props["parameters"]["data_channel"] == "rtm"
    assert props["parameters"]["enable_error_message"] is True
    assert props["parameters"]["enable_metrics"] is True
    assert props["remote_rtc_uids"] == ["5678"]


def test_dry_run_start_body(fake_env, capsys):
    """Print the resolved start request. Run with: pytest -k dry_run -s"""
    agent = _fresh_agent_module()
    _, request = _start_and_capture(agent)
    body = json.loads(request.content)
    with capsys.disabled():
        print(f"\nPOST {request.url}\nagora-feature: {request.headers['agora-feature']}")
        print(json.dumps(body, indent=2, sort_keys=True))


def test_start_validates_arguments(fake_env, monkeypatch):
    agent = _fresh_agent_module()
    from agora_agent.agentkit import Agent as AgoraAgent

    monkeypatch.setattr(AgoraAgent, "create_async_session", lambda self, **k: None)
    instance = agent.Agent()
    with pytest.raises(ValueError):
        asyncio.run(instance.start(channel_name="", agent_uid=1, user_uid=2))
    with pytest.raises(ValueError):
        asyncio.run(instance.start(channel_name="c", agent_uid=0, user_uid=2))


def test_stop_uses_active_session_then_falls_back(fake_env, monkeypatch):
    agent = _fresh_agent_module()

    class FakeSession:
        def __init__(self):
            self.stopped = False

        async def start(self):
            return "agent-xyz"

        async def stop(self):
            self.stopped = True

    session = FakeSession()
    from agora_agent.agentkit import Agent as AgoraAgent

    monkeypatch.setattr(AgoraAgent, "create_async_session", lambda self, **k: session)
    instance = agent.Agent()

    fallback_calls = []

    class FakePreviewAgents:
        async def stop(self, app_id, agent_id, request_options=None):
            fallback_calls.append((app_id, agent_id, request_options))

    seen_features = []

    def fake_create_preview_session_clients(client, features):
        seen_features.append(list(features))
        return FakePreviewAgents(), None

    monkeypatch.setattr(agent, "create_preview_session_clients", fake_create_preview_session_clients)

    async def production_stop(agent_id):
        raise AssertionError("client.stop_agent must not be used for preview agents")

    monkeypatch.setattr(instance.client, "stop_agent", production_stop)

    asyncio.run(instance.start(channel_name="ch", agent_uid=111, user_uid=222))
    asyncio.run(instance.stop("agent-xyz"))
    assert session.stopped is True
    assert fallback_calls == []

    asyncio.run(instance.stop("unknown-id"))
    assert seen_features == [[agent.PreviewFeatures.GRADIUM_SPEAKERS]]
    assert len(fallback_calls) == 1
    app_id, stopped_id, options = fallback_calls[0]
    assert app_id == instance.app_id
    assert stopped_id == "unknown-id"
    assert options["additional_headers"]["Authorization"].startswith("agora token=")


def test_preview_stop_uses_preview_endpoint_and_gate(fake_env):
    """The real stop-by-ID fallback hits the preview host with the gate header."""
    agent = _fresh_agent_module()
    from agora_agent import Area, AsyncAgora
    from agora_agent.agentkit.preview import PREVIEW_API_BASE_URL, PreviewFeatures

    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={})

    client = AsyncAgora(
        area=Area.US,
        app_id="0123456789abcdef0123456789abcdef",
        app_certificate="fedcba9876543210fedcba9876543210",
        httpx_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    asyncio.run(agent.Agent(client=client).stop("agent-9"))
    assert len(requests) == 1
    assert str(requests[0].url).startswith(PREVIEW_API_BASE_URL)
    assert str(requests[0].url).endswith("/agents/agent-9/leave")
    assert requests[0].headers["agora-feature"] == PreviewFeatures.GRADIUM_SPEAKERS
