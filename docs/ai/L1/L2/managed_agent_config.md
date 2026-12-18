# Managed Agent Config

> **When to Read This:** Load this document when you are changing the agent's prompt, voice, model selection, session options, or changing the ASR / managed LLM / Gradium Full-Duplex TTS wiring on the Python side.

## Where It Lives

All managed agent configuration is in `server/src/agent.py`. The browser sends `{ channelName, rtcUid, userUid }` to `POST /startAgent`, which the FastAPI handler forwards to `agent.start(...)`. That method builds an SDK-driven agent and creates an async session.

## The Agent Builder Chain

`AsyncAgora` is constructed once at `Agent.__init__` time and held as `self.client` (tests inject their own client through `Agent(client=...)`). The pipeline is cascaded: Agora ASR (`AresSTT`), an Agora-managed OpenAI model, and Gradium TTS with two speakers. `advanced_features`, `parameters` and the turn detection language live on `AgoraAgent`. The SDK (`agora-agents` 2.21.0+) routes the session to the preview endpoint because the resolved `tts` block is Gradium with a non-empty `speakers` list.

```python
from agora_agent import Area, AsyncAgora
from agora_agent.agentkit import Agent as AgoraAgent
from agora_agent.agentkit.vendors import AresSTT, GradiumSpeaker, GradiumTTS, OpenAI

# --- at __init__ time (only GRADIUM_API_KEY required; voices default to Sydney / John) ---
self.gradium_api_key, self.speakers = gradium_config_from_env()
self.client = client or AsyncAgora(area=Area.US, app_id=self.app_id, app_certificate=self.app_certificate)

# --- at start() time ---
first, second = self.speaker_names[0], self.speaker_names[1]
agora_agent = (
    AgoraAgent(
        client=self.client,
        advanced_features={"enable_rtm": True},
        parameters={"data_channel": "rtm", "enable_error_message": True, "enable_metrics": True},
        turn_detection={"language": ASR_LANGUAGE},  # sent as asr.language
    )
    .with_stt(AresSTT())
    .with_llm(OpenAI(
        model=MANAGED_LLM_MODEL,  # "gpt-4o-mini", Agora-managed
        greeting_message=build_greeting(first, second),
        system_messages=[{"role": "system", "content": build_system_prompt(first, second)}],
    ))
    .with_tts(GradiumTTS(api_key=self.gradium_api_key, speakers=self.speakers))
)

session = agora_agent.create_async_session(
    channel=channel_name,
    agent_uid=str(agent_uid),
    remote_uids=[str(user_uid)],
    enable_string_uid=False,
    idle_timeout=30,
    expires_in=3600,
)
agent_id = await session.start()
return {"agent_id": agent_id, "channel_name": channel_name, "status": "started"}
```

The resolved request has `asr: {vendor: "ares", language: "en-US"}`, a top-level `preset: "openai_gpt_4o_mini"` with an `llm` block that carries only `system_messages`, `greeting_message`, `style` and `input_modalities`, and `tts: {vendor: "gradium", params: {api_key, speakers: [{name, voice_id}, {name, voice_id}]}}`. Print it with `venv/bin/python -m pytest -q -k dry_run -s` from `server/`.

## Editing Each Surface

### Change the prompt

Edit `build_system_prompt(first, second)`. The prompt keeps the hosts on planning a voice AI agent. It must keep the tag rules: a `{Name}` tag at the start of every reply and before each speaker's words, plain punctuation, and no other braces or markdown. Gradium switches voice on the tags. Follow Gradium's full-duplex guidance (https://docs.gradium.ai/guides/full-duplex-tts): short turns, frequent switches, each line adds something, numbers as words, and no quoted example phrases. Update `server/tests/fixtures/system-prompt.txt` with the new default; `test_system_prompt_matches_golden` checks it.

### Change the greeting

Edit `build_greeting(first, second)`. Cascaded pipelines speak the greeting through the TTS, so keep it tagged.

### Change the voices or names

Voices default to Sydney (`jtEKaLYNn6iif5PR`) and John (`KWJiFWu2O9nMPYcR`). Optionally set `GRADIUM_VOICE_ID_1`, `GRADIUM_VOICE_ID_2`, `GRADIUM_SPEAKER_1_NAME` / `GRADIUM_SPEAKER_2_NAME` in `server/.env`, or change `gradium_config_from_env` to pick voices another way (per-user choice, database, UI picker). `gradium_config_from_env` rejects names with braces and identical names.

### Change the LLM or ASR language

`MANAGED_LLM_MODEL` must be an Agora-managed OpenAI model (`gpt-4o-mini`, `gpt-4.1-mini`, `gpt-5-nano`, `gpt-5-mini`); others need `api_key` and `base_url`. `ASR_LANGUAGE` is the turn detection language, which the SDK sends as `asr.language`.

### Session-Level Tuning

- `idle_timeout` (seconds) — drop to 15 for short demos.
- `expires_in` (seconds) — keep aligned with `token_expire` in `get_config`.
- `agent_uid` — the UID the agent occupies in the channel; must match the value the browser expects.
- `enable_string_uid` — `False` keeps UIDs numeric for both RTC and RTM. Flipping to `True` requires matching changes in the browser join path.

`data_channel`, `enable_error_message`, and `enable_metrics` are session-level parameters but live in the `parameters=` dict on `AgoraAgent`, not in `create_async_session`.

## Async Lifetime

`Agent` is constructed once at module import (`agent = Agent()` in `server.py`). Every request reuses the same instance. `Agent.start` returns the new session metadata; `Agent.stop(agent_id)` ends the corresponding session.

Do not hold per-request state on `Agent`. If you need correlation, use the returned `agent_id` and pass it through subsequent calls.

## Response Contract

`startAgent` returns:

```json
{
  "code": 0,
  "msg": "success",
  "data": {
    "agent_id": "string",
    "channel_name": "string",
    "status": "started"
  }
}
```

The client stores `agent_id` in `agoraData` and later passes it to `/api/stopAgent`. The response carries no speaker names: the transcript does not say which voice spoke, so the client labels every agent line `Agents`.

Stop is idempotent: `Agent.stop` tries `session.stop()` on the in-memory session first, and falls back to stop-by-ID through `create_preview_session_clients(client, [PreviewFeatures.GRADIUM_SPEAKERS])` with a ConvoAI token header if the session is stale or unknown (`client.stop_agent` only reaches production and cannot stop preview agents). Both paths succeed without error.

## Verification

`bun run verify:backend` runs `py_compile` so syntax errors surface. `bun run test:backend` runs pytest, including the request-body tests in `server/tests/test_agent.py`. `bun run verify:local:fastapi` runs the FastAPI app with `FakeAgent` patched in to ensure routes match expected shapes without touching the real Agora cloud.

After editing `agent.py`, run:

```bash
bun run verify:backend
bun run test:backend
bun run verify:local:fastapi
bun run verify:web:api
```

## Failure Modes

| Symptom                                                | Cause                                                                  |
| ------------------------------------------------------ | ---------------------------------------------------------------------- |
| Routes return `500 Service not configured: ...`       | Missing `AGORA_APP_ID`, `AGORA_APP_CERTIFICATE`, or `GRADIUM_API_KEY`, or an invalid speaker name; `Agent()` raises `ValueError` at import, `agent` stays `None`, and the detail names the problem. |
| `400` from `/startAgent` on a valid request            | `Agent.start` raised `ValueError` — usually missing UID fields.         |
| Agent joins but never speaks                           | Wrong Gradium API key or voice ID.                                       |
| Only one voice speaks, or braces are read aloud        | The LLM did not follow the tag format; check `build_system_prompt`.      |
| Agent state stuck in `IDLE`                            | `enable_rtm` missing from `advanced_features` or RTM not subscribed yet. |
| Transcript fragments arrive but no metrics             | `parameters.enable_metrics` not set.                                     |
| Import error on `from agora_agent.agentkit import ...` | SDK install mismatch; re-run `pip install -r server/requirements.txt` (installs `agora-agents>=2.21.0,<3.0.0`).                                                     |

## See Also

- [Back to Architecture](../02_architecture.md)
- [Back to Workflows](../05_workflows.md)
- [Session Lifecycle](session_lifecycle.md)
