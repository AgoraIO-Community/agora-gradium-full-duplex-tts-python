# agora-gradium-full-duplex-tts-python

A voice agent with two assistants, Sydney and John, who help you plan and brainstorm a voice AI agent of your own, each in its own Gradium voice. It is built with the Agora Python Agent SDK. A Next.js voice client talks to a FastAPI backend that starts a cascaded agent: Agora's built-in ASR hears you, an Agora-managed OpenAI model writes a reply for both hosts, and Gradium speaks each host's lines in that host's voice. The UI shows live transcripts, agent state and latency metrics.

The hosts help you plan a voice AI agent: what it is for, its persona and prompt, a cascading pipeline or a speech-to-speech model, vendors and voices, latency and turn-taking, tools, and testing. The first host is the planner (organised and warm, turns what you want into a goal, constraints and a next step) and the second is the ideas person (inventive and a little playful, suggests concrete options or a friendly counterpoint). Either can speak first. They talk to each other in short turns, then hand the choice back to you. They have no tools or live data, so they never invent prices or limits and point you to the Agora documentation instead.

This recipe uses the Agora Conversational AI **v3** platform (`https://agents.api.agora.io`) through `agora-agents==3.0.0b1`. Gradium Full-Duplex TTS is an early access feature: the SDK starts these sessions as ephemeral sessions and adds the `agora-feature: avatar-actions` header automatically, so there is nothing extra to configure. The v2 version of this recipe is on the [`v2` branch](https://github.com/AgoraIO-Community/agora-gradium-full-duplex-tts-python/tree/v2).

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
agora init my-full-duplex-tts-agent --recipe agora-gradium-full-duplex-tts-python
cd my-full-duplex-tts-agent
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

Open [http://localhost:3000](http://localhost:3000) and click **Start conversation**. Sydney and John greet you, and their replies appear in the transcript labelled Agents.

### Manual setup

1. `git clone https://github.com/AgoraIO-Community/agora-gradium-full-duplex-tts-python` and `cd agora-gradium-full-duplex-tts-python`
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
| `GRADIUM_SPEAKER_1_NAME` | no | `Sydney` | Name of the first host. |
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

The backend passes both hosts to `GradiumTTS(speakers=[...])` in order. Gradium switches voice at each `{Name}` tag and does not speak the tags. Untagged text is spoken in the first speaker's voice, so the prompt asks for a tag at the start of every reply. Either host can open, whoever has the most useful thing to say, which keeps the hand-offs natural. The system prompt, built from the configured names in `build_system_prompt`, keeps the hosts on planning your voice agent, tells the LLM to tag every turn, and asks for short spoken turns with plain punctuation and no other braces or markdown. The greeting is spoken through the same TTS, so it is tagged too: `{Sydney} Hi, I'm Sydney. {John} And I'm John. We help you plan and brainstorm voice agents. What would you like to build?`

The transcript text the browser receives does not say which voice spoke, so the client labels every agent line **Agents**. `stripSpeakerTags` in [`web/src/lib/speaker-tags.ts`](./web/src/lib/speaker-tags.ts) removes any `{Name}` tags that do reach the browser, so braces never show.

### Prompting two voices

The prompt follows Gradium's [full-duplex TTS guidance](https://docs.gradium.ai/guides/full-duplex-tts). Keep these in mind if you edit it:

- Keep turns short and switch speakers often: one to three sentences, no more than about thirty-five words a turn.
- Make every line add something. A reply that only agrees sounds empty when spoken.
- Use plain punctuation (full stops, commas, question marks and exclamation marks), contractions, and a plain ending.
- Write numbers, percentages and units as words.
- Avoid quoted example phrases in the prompt, because the model tends to repeat them word for word.
- Give the hosts a clear identity. The prompt tells them to introduce themselves by name and role when asked, lets the host the caller names answer first, and reminds them that earlier replies may appear in the history without the name tags.
- Let them explain the demo. Whenever the caller asks who they are, how they work or how the demo is built, they describe the setup: Ares speech recognition, the Agora-managed OpenAI model writing tagged turns, Gradium Full-Duplex TTS, the Agora Agents SDK server, and RTM transcripts.
- Teach them about the voice model. The prompt includes a short factual summary of Gradium's Full-Duplex TTS (released December 17, 2026): it generates the whole conversation together so the voices hear each other, supports two or three speakers with natural gaps, overlaps and reactions, and streams audio as it is generated. Callers can ask about it without being sent to the docs. See Gradium's [launch post](https://gradium.ai/blog/full-duplex-tts-dec-2026).

## How it works

1. The browser calls `/api/get_config`. FastAPI returns the App ID, one RTC+RTM token for a concrete user UID, a channel name and the agent UID.
2. The browser joins the RTC channel, logs in to RTM and publishes the microphone.
3. The browser calls `/api/startAgent`. FastAPI builds the agent with `AresSTT`, `OpenAI(model="gpt-4o-mini")` and `GradiumTTS(speakers=[...])` and starts it in the channel. The SDK sees Gradium speakers in the request, starts an ephemeral v3 session with `agora-feature: avatar-actions` The agent joins the channel.
4. Transcripts, agent state, metrics and errors arrive in the browser over RTM.
5. On hang-up the browser calls `/api/stopAgent` with the agent ID. If the in-memory session is gone, for example after a restart, the backend stops it by session ID with `client.stop_agent` (`sessions/{id}:stop`). A session that already ended (404, or 409 `TaskNotRunning`) counts as stopped.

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

These run without cloud credentials. To print the exact start request the SDK would send (ASR, LLM and TTS blocks, the ephemeral session URL and `agora-feature` header) without calling Agora:

```bash
cd server && venv/bin/python -m pytest -q -k dry_run -s
```

For a real session, start the app with valid credentials and confirm both hosts greet you in their own voices and the transcript shows their replies labelled Agents. If the agent does not join, run `agora project doctor --deep`.

## SDK version

The recipe uses the v3 SDK, `agora-agents==3.0.0b1`, on the Conversational AI v3 platform (`https://agents.api.agora.io`). It is a PyPI pre-release, so `server/requirements.txt` and `pyproject.toml` (for uv) both pin it exactly, and `bun run setup` (or `pip install -r server/requirements.txt`) installs it.

## Deploy

Deploy `web/` as a Next.js app and `server/` as a reachable Python service. Set `AGENT_BACKEND_URL` in the web deployment to the public FastAPI URL, and keep `AGORA_APP_CERTIFICATE` and `GRADIUM_API_KEY` on the server. A `Dockerfile` for the backend is in the repo root.

See [ARCHITECTURE.md](./ARCHITECTURE.md), [AGENTS.md](./AGENTS.md), and the [recipe guide](./docs/ai/RECIPE.md) for the request flow and extension points. Licensed under [MIT](./LICENSE).
