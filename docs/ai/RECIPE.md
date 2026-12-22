---
recipe_version: 0.1.0
recipe_slug: agora-gradium-full-duplex-tts-python
recipe_name: Gradium Full-Duplex TTS Agent for Python
recipe_status: experimental
extension_points:
  - id: api.routes
    name: Browser-facing API routes
  - id: agent.managed-config
    name: Voice-agent planning prompt, greeting, speakers, LLM model and ASR language
  - id: web.conversation-ui
    name: Conversation UI panels and controls
  - id: web.agent-label
    name: Agents label and {Name} tag stripping for agent transcripts
  - id: verification.contracts
    name: Contract and local smoke verification
invariants:
  - id: api.rewrite-boundary
    summary: Browser calls stay on /api/* and Next rewrites to FastAPI.
  - id: secrets.server-only
    summary: Agora App Certificate and Gradium API key stay in the Python backend.
  - id: token.uid-concrete
    summary: Backend resolves missing, zero, or negative UIDs before issuing RTC+RTM tokens.
  - id: gradium.speakers-ephemeral-session
    summary: Keep GradiumTTS speakers set; the v3 SDK starts sessions with Gradium speakers as ephemeral sessions with agora-feature avatar-actions, and refuses to save them as agents.
  - id: speakers.tag-contract
    summary: The system prompt and greeting share the {Name} tag format; every reply starts with a tag and either speaker may open; speaker names never contain braces. The web client labels every agent line Agents and strips any tags.
  - id: audio.mute-sends-silence
    summary: muting sends silence before releasing the mic so turn detection can end the user's turn
stable_contracts:
  - id: env.required
    summary: AGORA_APP_ID, AGORA_APP_CERTIFICATE and GRADIUM_API_KEY are required by FastAPI; GRADIUM_VOICE_ID_1, GRADIUM_VOICE_ID_2, GRADIUM_SPEAKER_1_NAME and GRADIUM_SPEAKER_2_NAME are optional; AGENT_BACKEND_URL is required by deployed web rewrites.
  - id: api.core-routes
    summary: GET /api/get_config, POST /api/startAgent, and POST /api/stopAgent remain the browser-facing contract; startAgent returns agent_id, channel_name and status.
  - id: response.envelope
    summary: Successful backend responses use { code, msg, data }.
---

# Gradium Full-Duplex TTS Agent (Python)

## Goal

Add a voice agent with two assistants to a Python application. In this repo they help the caller plan and brainstorm a voice AI agent. Each host has its own Gradium voice and both answer in the same reply. The pipeline is cascaded: Agora's built-in ASR transcribes the user, an Agora-managed OpenAI model writes a reply with each host's lines tagged `{Name}`, and Gradium TTS speaks each tagged part in that host's voice. The browser shows live transcripts, agent state and latency metrics; the transcript does not say which voice spoke, so agent lines are labelled Agents. A FastAPI backend issues Agora tokens and starts and stops the agent with the Agora Python Agent SDK. A Next.js client handles audio and the UI. Gradium Full-Duplex TTS is a preview feature; the SDK routes it automatically.

If you are adding this to an existing Python app, you need the backend half (token generation, the agent, start and stop) and, if your transcript UI shows agent text, the `stripSpeakerTags` helper. The web client in `web/` is the reference for the browser half.

## Stack and prerequisites

- Python 3.10 or newer (FastAPI, uvicorn) for `server/`.
- [bun](https://bun.sh), Node.js 22+; Next.js 16 and React 19 for `web/`.
- SDK: `agora-agents==3.0.0b1` (import name `agora_agent`), the v3 SDK for `https://agents.api.agora.io`. It is a PyPI pre-release, so pin it exactly.
- An Agora project with an App ID and App Certificate, with Conversational AI enabled ([Agora Console](https://console.agora.io)).
- A Gradium API key and two Gradium voice IDs.

No OpenAI key and no ASR key: both run in Agora-managed mode.

## Quick start

With the Agora CLI (clones the repo and writes `server/.env` with the Agora values):

```bash
agora init my-full-duplex-tts-agent --recipe agora-gradium-full-duplex-tts-python
cd my-full-duplex-tts-agent
```

Without it:

```bash
git clone https://github.com/AgoraIO-Community/agora-gradium-full-duplex-tts-python
cd agora-gradium-full-duplex-tts-python
cp server/.env.example server/.env
agora project use <your-project>        # or pass --project <name-or-id> below
agora project env write server/.env     # or: agora quickstart env write .
```

Add the Gradium values to `server/.env`, then install and run:

| Variable | Required | Purpose |
| -------- | -------- | ------- |
| `AGORA_APP_ID` | yes | Agora project App ID. |
| `AGORA_APP_CERTIFICATE` | yes | Signs tokens. Server-only. |
| `GRADIUM_API_KEY` | yes | Gradium API key. Server-only. |
| `GRADIUM_VOICE_ID_1` | no | Voice of the first host, default `jtEKaLYNn6iif5PR`. |
| `GRADIUM_VOICE_ID_2` | no | Voice of the second host, default `KWJiFWu2O9nMPYcR`. |
| `GRADIUM_SPEAKER_1_NAME` | no | First host's name, default `Sydney`. |
| `GRADIUM_SPEAKER_2_NAME` | no | Second host's name, default `John`. |
| `PORT` | no | FastAPI port, default `8000`. |

```bash
bun run setup
bun run dev
```

Open http://localhost:3000, allow the microphone and click Start conversation. `bun run dev` sets `AGENT_BACKEND_URL=http://localhost:8000` for the web process. `server/src/server.py` loads `server/.env` with `python-dotenv`. If a required Gradium value is missing, the server still starts, logs `configuration error: missing required Gradium settings: ...`, and every route returns 500 with that message.

## Architecture

Two processes: `web/` (Next.js client) and `server/` (FastAPI). The browser only calls `/api/*`; Next.js rewrites those paths to FastAPI (`AGENT_BACKEND_URL`).

1. `GET /api/get_config`: FastAPI returns the App ID, one RTC+RTM token for a concrete user UID, a channel name and the agent UID.
2. The browser joins the RTC channel, logs in to RTM with the same token and publishes the microphone.
3. `POST /api/startAgent` with `{ channelName, rtcUid, userUid }`: FastAPI builds the agent, starts it in the channel and returns the agent ID.
4. The agent transcribes the user (Ares), asks the managed LLM for a tagged reply, and Gradium speaks it in two voices.
5. Transcripts, agent state, metrics and errors arrive in the browser over RTM. The transcript does not say which voice spoke, so the client labels every agent line Agents and strips any `{Name}` tags.
6. `POST /api/stopAgent` with `{ agentId }` ends the session.

Key files:

- [server/src/server.py](../../server/src/server.py): routes, request models, token generation, error mapping.
- [server/src/agent.py](../../server/src/agent.py): speaker config, prompt and greeting, builds, starts and stops the agent.
- [web/src/lib/speaker-tags.ts](../../web/src/lib/speaker-tags.ts): the `Agents` label and `stripSpeakerTags`, unit-tested in `speaker-tags.test.ts`.
- [web/src/components/QuickstartTranscriptPanel.tsx](../../web/src/components/QuickstartTranscriptPanel.tsx): renders the transcript; every agent line is labelled Agents.
- [web/next.config.ts](../../web/next.config.ts): the `/api/*` rewrites.
- [web/src/services/api.ts](../../web/src/services/api.ts): browser fetch helpers.
- [web/src/components/LandingPage.tsx](../../web/src/components/LandingPage.tsx): config fetch, agent start, RTM login, token renewal, teardown.
- [web/src/components/ConversationComponent.tsx](../../web/src/components/ConversationComponent.tsx): RTC join, microphone, `AgoraVoiceAI`, transcript, state and metrics listeners.

## How the agent is configured

### Tokens

Two kinds of token are involved:

- User token (RTC and RTM in one string), issued in `get_config` for a concrete non-zero UID (RTM rejects UID 0):

```python
token = generate_client_token(  # from agora_agent import generate_client_token
    app_id=app_id,
    app_certificate=app_certificate,
    channel_name=channel_name,
    uid=user_uid,
    token_expire=3600,
)
```

- REST auth and the agent's own RTC + RTM token. `AsyncAgora(app_id=..., app_certificate=...)` creates both for you; you never build them by hand.

### Speakers

`gradium_config_from_env()` requires `GRADIUM_API_KEY` and picks the two speakers, returning `[GradiumSpeaker(name=..., voice_id=...), GradiumSpeaker(...)]`. Voices default to Sydney (`jtEKaLYNn6iif5PR`) and John (`KWJiFWu2O9nMPYcR`); the optional env vars override them and blank values count as unset. This function is the one place to swap in another source (per-user choice, database, UI picker): the SDK just takes a `speakers` list. It raises `ValueError` if the key is missing, and rejects names that contain braces or are identical.

### Building and starting the agent

From `server/src/agent.py`:

```python
first, second = self.speaker_names[0], self.speaker_names[1]

agora_agent = (
    AgoraAgent(
        client=self.client,
        instructions=build_system_prompt(first, second),  # agent.instructions
        greeting=build_greeting(first, second),            # agent.greeting, tagged
        turn_detection={"language": ASR_LANGUAGE},         # "en-US", sent as asr.language
    )
    .with_stt(AresSTT())
    .with_llm(OpenAI(model=MANAGED_LLM_MODEL))  # "gpt-4o-mini": Agora-managed, no key or URL
    .with_tts(GradiumTTS(api_key=self.gradium_api_key, speakers=self.speakers))
)

session = agora_agent.create_async_session(
    channel=channel_name,
    agent_uid=str(agent_uid),
    remote_uids=[str(user_uid)],
    idle_timeout=30,
    max_duration=3600,        # seconds; replaces v2 expires_in
    audio_scenario="chorus",  # sent as transport.audio_scenario
)
session_id = await session.start()  # returned to the browser as agent_id
```

Imports: `from agora_agent import AsyncAgora`, `from agora_agent.agentkit import Agent as AgoraAgent`, `from agora_agent.agentkit.vendors import AresSTT, GradiumSpeaker, GradiumTTS, OpenAI`. Keep the `AsyncAgora` client for the process lifetime and the session objects by `agent_id` so you can stop them later.

### Prompt and greeting

`build_system_prompt(first, second)` keeps both hosts on helping the caller plan and brainstorm a voice AI agent: its purpose and users, persona and prompt, cascading pipeline or speech-to-speech, vendors and voices, latency and turn-taking, tools and data, and testing and launch. If the caller drifts, they answer in a sentence and steer back, and they do not get pulled into debates. The first host is the planner, who turns what the caller wants into a goal, constraints and a next step; the second is the ideas person, who suggests concrete options, an unexpected angle or a friendly counterpoint. Either can speak first. They know a short summary of Agora's Conversational AI Engine, and since they have no tools or live data they point to the Agora documentation instead of inventing prices or limits. The format rules: start every reply with a speaker tag and put the speaker's name in braces before each turn (`{Sydney} Hi! {John} Hello.`); use only the two names in braces and no other braces, square brackets or tags; use only full stops, commas, question marks and exclamation marks, with numbers, percentages and units written as words; end with at most one question. `build_greeting` returns `{Sydney} Hi, I'm Sydney. {John} And I'm John. We help you plan and brainstorm voice agents. What would you like to build?`. Cascaded pipelines speak the greeting through the TTS, so it is tagged too.

`server/tests/fixtures/system-prompt.txt` holds the default prompt rendered with Sydney and John. The Go and Next.js versions of this recipe keep a byte-identical copy, and each repo's tests check the builder against it.

### Prompting two voices

The prompt follows Gradium's [full-duplex TTS guidance](https://docs.gradium.ai/guides/full-duplex-tts):

- Short turns, and switch speakers often: one to three sentences, no more than about thirty-five words a turn.
- Every line adds something; no empty agreement.
- Plain punctuation (full stops, commas, question marks and exclamation marks), contractions, and a plain ending.
- Numbers, percentages and units written as words.
- No quoted example phrases in the prompt, because the model tends to repeat them.

Gradium only needs each reply to start with a tag, so either speaker may open. That makes the hand-offs more fluid than always starting with the same voice.

### What the SDK does for you

- Sends the managed model as `llm: { vendor: "openai", model: "gpt-4o-mini", credential: { mode: "managed" } }`, with no key or URL. The prompt and greeting go to `agent.instructions` and `agent.greeting`.
- Sends `asr: { vendor: "ares", language: "en-US" }` from `AresSTT()` and the turn detection language.
- Sends `tts: { vendor: "gradium", credential: { mode: "byok", fields: { api_key } }, params: { speakers: [{ name, voice_id }, { name, voice_id }] } }`, in order and without a top-level `voice_id`.
- Starts an ephemeral session (`POST /v1/projects/{appid}/sessions/ephemeral` on `https://agents.api.agora.io`) with `agora-feature: avatar-actions`, because the Gradium `speakers` list is early access. It refuses to save this pipeline as an agent.

To see the exact request without calling Agora: `cd server && venv/bin/python -m pytest -q -k dry_run -s`.

### Transcripts and the Agents label

The agent transcript text does not say which voice spoke, so `QuickstartTranscriptPanel` shows each agent message as one bubble labelled `AGENT_LABEL` (`Agents`). If `{Name}` tags ever appear in the text, `stripSpeakerTags(text)` in `web/src/lib/speaker-tags.ts` removes them, so braces never show:

- complete tags are removed, stray braces are stripped and whitespace is collapsed;
- an unfinished tag at the end of streaming text (for example `{Jo`) is hidden.

`/api/startAgent` returns no speaker names, because the client has no use for them.

### Stopping by agent ID

`session.stop()` works while the process still holds the session. After a restart, stop by session ID with `client.stop_agent()`. From `Agent.stop`:

```python
session = self._sessions.pop(agent_id, None)
if session:
    await session.stop()
else:
    # sessions/{id}:stop; no agora-feature header is needed after start.
    # 404 TaskNotFound and 409 TaskNotRunning count as already stopped.
    await self.client.stop_agent(agent_id)
```

Both calls treat 404 `TaskNotFound` and 409 `TaskNotRunning` as already stopped, so a double stop is safe.

## API contract

All successful responses are `{ "code": 0, "msg": "success", "data": ... }`.

| Endpoint | Request | Response |
| -------- | ------- | -------- |
| `GET /api/get_config` | Query `channel?`, `uid?`. A missing, zero or negative `uid` is replaced by a generated one. | `data.app_id`, `data.token`, `data.uid`, `data.channel_name`, `data.agent_uid` |
| `POST /api/startAgent` | `{ channelName, rtcUid, userUid }`. Extra fields such as the v2 `parameters` are ignored. | `data.agent_id`, `data.channel_name`, `data.status` |
| `POST /api/stopAgent` | `{ agentId }` | `{ code: 0, msg: "success" }` |

`ValueError` (empty channel, non-positive UID) maps to 400; other errors map to 500. A misconfigured server returns 500 with `Service not configured: <reason>`. FastAPI serves the same routes without the `/api` prefix.

## Customize

| Change | Edit |
| ------ | ---- |
| Personas, topic and format rules | `build_system_prompt` in `server/src/agent.py`. Keep the tag rules, and update `server/tests/fixtures/system-prompt.txt`. |
| Greeting | `build_greeting` in `server/src/agent.py`. Keep it tagged. |
| Voices and names | `GRADIUM_VOICE_ID_1/2`, `GRADIUM_SPEAKER_1/2_NAME` in `server/.env`, or edit `gradium_config_from_env`. |
| LLM model | `MANAGED_LLM_MODEL` (Agora-managed: `gpt-4o-mini`, `gpt-4.1-mini`, `gpt-5-nano`, `gpt-5-mini`). |
| ASR language | `ASR_LANGUAGE`. |
| Idle timeout and session length | `idle_timeout` and `max_duration` in `create_async_session`. |
| Backend port | Launch with `PORT=<n>` and point `AGENT_BACKEND_URL` at it. |
| UI | `web/src/components/` (pre-call card, transcript, metrics, status). |
| New API route | FastAPI route in `server/src/server.py`, a rewrite in `web/next.config.ts`, a helper in `web/src/services/api.ts`, then extend `web/scripts/verify-api-contracts.ts`. |

## Verify

```bash
bun run test                 # pytest (server) + bun test (web)
bun run typecheck:web
bun run verify:backend
bun run verify:web
bun run verify:local:fastapi
bun run verify:web:proxy
```

These need no cloud credentials. Check the installed SDK: `server/venv/bin/python -c "import agora_agent.agentkit.vendors as v; print(v.GradiumSpeaker)"` must succeed (`agora-agents==3.0.0b1`). For a live check, run `bun run dev` with real credentials: both hosts greet you in two different voices, your speech appears in the transcript, agent replies appear labelled Agents, and the metrics panel fills in. If the agent does not join, run `agora project doctor --deep`.

## Gotchas

- Do not drop `speakers` or also set `voice_id`. Without speakers the session goes to the production endpoint, which has no Gradium Full-Duplex TTS support; with both, the SDK raises.
- Speaker names must be unique and must not contain `{` or `}`. The prompt and greeting depend on the `{Name}` format.
- If the LLM omits a tag, Gradium speaks in the first speaker's voice.
- The transcript text does not say which voice spoke, so do not try to label agent lines by speaker; the client labels them all Agents.
- `MANAGED_LLM_MODEL` must be one of the Agora-managed models. Any other model needs an OpenAI key and URL.
- Keep `AGORA_APP_CERTIFICATE` and `GRADIUM_API_KEY` on the server. Never return them from a route or expose them to the browser.
- Gradium speakers is early access: it runs only as an ephemeral session, never as a saved agent. `client.stop_agent()` stops it by session ID with no extra header.
- If you add `temperature` or `top_p` to the LLM, use at most one decimal place (`0.9`, not `0.95`); the v3 API rejects more.
- `idle_timeout=30` stops the agent 30 seconds after the last remote user leaves the channel. Raise it if users reconnect slowly.
- The token must be issued for a concrete non-zero UID, because RTM rejects UID 0.
- `AGENT_BACKEND_URL` must be set for the web process; without it Next registers no rewrites and `/api/*` returns 404.
- Do not add `web/app/api/**/route.ts` handlers; `verify:web:api` fails on them.
- CORS is open (`*`) for local use. Restrict it before exposing the backend publicly.
- A mute control must not stop or unpublish the mic track immediately. Send silence first (`track.setVolume(0)` for about 1.5 s), then call `track.setEnabled(false)` to release the device. Otherwise the user's turn may never end if they mute mid-sentence, because turn detection never hears the pause. Clear the pending release timer on unmute and on unmount. See `web/src/components/ConversationComponent.tsx`:

```ts
const MUTE_RELEASE_DELAY_MS = 1500

// mute
track.setVolume(0) // still published, so silence is sent
muteReleaseTimer.current = setTimeout(() => {
  muteReleaseTimer.current = null
  track.setEnabled(false).catch((error) => {
    console.error('Failed to release microphone:', error)
  })
}, MUTE_RELEASE_DELAY_MS)

// unmute (also clear any pending release timer first)
await track.setEnabled(true)
track.setVolume(100)
```

## Related docs

- [README](../../README.md): setup and run steps.
- [L0 repo card](L0_repo_card.md): identity and index of the L1 docs.
- [L1/01_setup.md](L1/01_setup.md): setup, env and command reference.
- [L1/02_architecture.md](L1/02_architecture.md): request flow and topology.
- [L1/05_workflows.md](L1/05_workflows.md): common modification workflows.
- [L1/06_interfaces.md](L1/06_interfaces.md): routes, rewrites, env and event contracts.
- [L1/07_gotchas.md](L1/07_gotchas.md): detailed pitfalls.
- [L1/L2/managed_agent_config.md](L1/L2/managed_agent_config.md): full agent config.
- [L1/L2/session_lifecycle.md](L1/L2/session_lifecycle.md): RTC, RTM and session orchestration.
- [L1/L2/verification_scripts.md](L1/L2/verification_scripts.md): each verify script.
- [L1/L2/from_scratch_bootstrap.md](L1/L2/from_scratch_bootstrap.md): recreating this recipe from scratch.
