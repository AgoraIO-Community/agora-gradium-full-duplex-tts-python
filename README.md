# agora-gradium-two-voice-python

A voice agent with two assistants, each with its own Gradium voice, built with the Agora Python Agent SDK. A Next.js voice client talks to a FastAPI backend that starts a cascaded agent: Agora's built-in ASR hears you, an Agora-managed OpenAI model writes a reply for both hosts, and Gradium speaks each host's lines in that host's voice. The UI shows live transcripts labelled by speaker, agent state and latency metrics. the first host is the planner (organised and warm, opens every reply, reflects back the goal, constraints and next step) and the second host is the ideas person (inventive and a little playful, builds on the first host with concrete ideas or a friendly counterpoint); they also talk to each other, then hand the choice back to you. They have no tools or live data, so they plan around that and never invent prices or bookings.

Two-voice Gradium is a preview feature. The SDK routes these sessions to the preview endpoint automatically, so there is nothing extra to configure. It needs `agora-agents` 2.21.0 or later.

## Pipeline

| Stage | Provider | Key needed | Set in |
| --- | --- | :---: | --- |
| ASR | Agora ASR (`AresSTT`), `en-US` | no | `server/src/agent.py` (`ASR_LANGUAGE`) |
| LLM | OpenAI `gpt-4o-mini`, Agora-managed | no | `server/src/agent.py` (`MANAGED_LLM_MODEL`) |
| TTS | Gradium (`GradiumTTS`) with two `speakers` | `GRADIUM_API_KEY` | `server/.env` |

## Requirements

- Python 3.10+, [Bun](https://bun.sh), and Node.js 22+
- The [Agora CLI](https://github.com/AgoraIO/cli)
- An Agora project with an App ID and App Certificate ([Agora Console](https://console.agora.io)), with Conversational AI enabled
- A Gradium API key and two Gradium voice IDs, one per host

## Quick start

Install the CLI and sign in (skip if `agora` is already on your PATH):

```bash
curl -fsSL https://raw.githubusercontent.com/AgoraIO/cli/main/install.sh | sh -s -- --add-to-path
agora login
```

Create the project. This clones the repo and writes `server/.env` with your Agora App ID and certificate:

```bash
agora init my-two-voice-agent --recipe agora-gradium-two-voice-python
cd my-two-voice-agent
```

Add your Gradium key to `server/.env`:

```bash
GRADIUM_API_KEY=your_gradium_api_key
```

The two assistants, Sydney and John, already have default Gradium voices. See [Environment variables](#environment-variables) to override them.

Install and run:

```bash
bun run setup
bun run dev            # FastAPI on :8000, Next.js on :3000
```

Open [http://localhost:3000](http://localhost:3000) and click **Start conversation**. Sydney and John greet you, and each reply shows one labelled bubble per host.

### Manual setup

1. `git clone https://github.com/AgoraIO-Community/agora-gradium-two-voice-python` and `cd agora-gradium-two-voice-python`
2. `cp server/.env.example server/.env`
3. `agora project env write server/.env` (run `agora project use <project>` first, or pass `--project <name-or-id>`), or `agora quickstart env write .`
4. Fill in `GRADIUM_API_KEY` in `server/.env`.

Run `cp` first: `agora project env write` on a clone without an env file writes only the two Agora keys and no Gradium lines.

Then run `bun run setup` and `bun run dev`.

## Environment variables

The backend reads `server/.env` (loaded in `server/src/server.py`).

| Variable | Required | Default | Description |
| --- | :---: | :---: | --- |
| `AGORA_APP_ID` | yes | | Agora App ID |
| `AGORA_APP_CERTIFICATE` | yes | | Agora App Certificate. Server only. |
| `GRADIUM_API_KEY` | yes | | Gradium API key. Server only. |
| `GRADIUM_VOICE_ID_1` | no | `jtEKaLYNn6iif5PR` | Gradium voice for the first host (flagship, feminine, en-US, joyful and airy). |
| `GRADIUM_VOICE_ID_2` | no | `KWJiFWu2O9nMPYcR` | Gradium voice for the second host (flagship, masculine, en-US, warm low radio-broadcaster). |
| `GRADIUM_SPEAKER_1_NAME` | no | `Sydney` | Name of the first host. It opens every reply. |
| `GRADIUM_SPEAKER_2_NAME` | no | `John` | Name of the second host. |
| `PORT` | no | `8000` | FastAPI port. |
| `AGENT_BACKEND_URL` | deploy only | | URL the Next.js app rewrites `/api/*` to. The dev scripts set it for you. |

Voice IDs are not secrets, so the defaults are hard-coded. Empty or whitespace-only values count as unset. Speaker names must differ and must not contain `{` or `}`.

Voice selection lives in one function, `gradium_config_from_env` in [`server/src/agent.py`](./server/src/agent.py). To choose voices another way (a per-user choice, a database, a UI picker), change that function. The SDK just takes a `speakers` list of names and voice IDs.

If `GRADIUM_API_KEY` is missing, the server still starts, logs `configuration error: missing required Gradium settings: ...`, and every `/api/*` call returns `500` with the same message.

## How two voices work

The LLM writes each host's name in braces before that host's words:

```text
{Sydney} Good question! {John} Short answer: yes.
```

The backend passes both hosts to `GradiumTTS(speakers=[...])` in order. Gradium starts every reply in the first speaker's voice and switches voice at each `{Name}` tag. The system prompt, built from the configured names in `build_system_prompt`, tells the LLM to start every reply with the first host, to tag each turn, to keep replies short and spoken, and to use no other braces or markdown. The greeting is spoken through the same TTS, so it is tagged too: `{Sydney} Hi, I'm Sydney. {John} And I'm John. We're here to help you plan and brainstorm — what are you working on?`

The agent transcript reaches the browser with the tags still in it. `parseSpeakerSegments` in [`web/src/lib/speaker-tags.ts`](./web/src/lib/speaker-tags.ts) splits it into one segment per host, strips the braces and labels each bubble with the host's name. Untagged text belongs to the first host. `/api/startAgent` returns the names as `speakers`, so the labels follow your `GRADIUM_SPEAKER_*_NAME` settings.

## How it works

1. The browser calls `/api/get_config`. FastAPI returns the App ID, one RTC+RTM token for a concrete user UID, a channel name and the agent UID.
2. The browser joins the RTC channel, logs in to RTM and publishes the microphone.
3. The browser calls `/api/startAgent`. FastAPI builds the agent with `AresSTT`, `OpenAI(model="gpt-4o-mini")` and `GradiumTTS(speakers=[...])` and starts it in the channel. The SDK sees Gradium speakers in the request and sends the session to the preview endpoint.
4. Transcripts, agent state, metrics and errors arrive in the browser over RTM.
5. On hang-up the browser calls `/api/stopAgent` with the agent ID. If the in-memory session is gone, for example after a restart, the backend stops the agent by ID through the preview route (`PreviewFeatures.GRADIUM_SPEAKERS`).

## Muting

Muting sends about 1.5 s of silence before it releases the microphone, so Agora's turn detection hears the pause and closes your turn. The delay is `MUTE_RELEASE_DELAY_MS` in [`web/src/components/ConversationComponent.tsx`](./web/src/components/ConversationComponent.tsx).

## Verify

```bash
bun run test               # pytest + web unit tests
bun run typecheck:web      # tsc + biome
bun run verify:backend
bun run verify:web
bun run verify:local:fastapi
bun run verify:web:proxy
```

These run without cloud credentials. To print the exact start request the SDK would send (ASR, LLM and TTS blocks, preview URL and `agora-feature` header) without calling Agora:

```bash
cd server && venv/bin/python -m pytest -q -k dry_run -s
```

For a real session, start the app with valid credentials and confirm both hosts greet you and the transcript shows their names. If the agent does not join, run `agora project doctor --deep`.

## SDK version

The recipe needs `agora-agents` 2.21.0 or later, the first release with `GradiumTTS(speakers=...)` and the `PreviewFeatures.GRADIUM_SPEAKERS` route. `server/requirements.txt` notes how the dependency is pinned.

## Deploy

Deploy `web/` as a Next.js app and `server/` as a reachable Python service. Set `AGENT_BACKEND_URL` in the web deployment to the public FastAPI URL, and keep `AGORA_APP_CERTIFICATE` and `GRADIUM_API_KEY` on the server. A `Dockerfile` for the backend is in the repo root.

See [ARCHITECTURE.md](./ARCHITECTURE.md), [AGENTS.md](./AGENTS.md), and the [recipe guide](./docs/ai/RECIPE.md) for the request flow and extension points. Licensed under [MIT](./LICENSE).
