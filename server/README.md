# Agora Agent Service

Agora Conversational AI Agent service built with FastAPI.

## Quick Start

Use the repo-root [README.md](../README.md) for the normal full-stack local flow. This document is for working on the Python backend module directly.

Recommended from the repo root.

Repo setup:

```bash
bun run setup
```

Setup preserves a configured `server/.env` and copies a legacy `server/.env.local` when needed. The completion message reflects the credential state. Setup and `doctor:local` replace an untouched example file with configured legacy credentials.

Agora credentials (copy the example first so the Gradium lines are kept):

```bash
cp server/.env.example server/.env
agora project env write server/.env   # or: agora quickstart env write .
```

Run the app:

```bash
bun run dev
```

This assumes the Agora CLI is installed and logged in. The command uses the project selected in your Agora CLI context, which is usually your default account project.

If you are not using the Agora CLI, edit `server/.env` and fill in all five required values by hand.

From `server/`:

### 1. Configure Environment

Copy the example first, then write the Agora values (this keeps the Gradium lines):

```bash
cp server/.env.example server/.env
agora project env write server/.env   # or: agora quickstart env write .
```

`.env.example` is the reference template. If you are not using the Agora CLI, edit `.env` and fill in your Agora credentials:
- `AGORA_APP_ID` - Your Agora App ID (Required)
- `AGORA_APP_CERTIFICATE` - Your Agora App Certificate (Required)
- `GRADIUM_API_KEY` - Gradium API key (Required)
- `GRADIUM_VOICE_ID_1`, `GRADIUM_VOICE_ID_2` - Gradium voices (Optional, default `jtEKaLYNn6iif5PR` and `KWJiFWu2O9nMPYcR`)
- `GRADIUM_SPEAKER_1_NAME`, `GRADIUM_SPEAKER_2_NAME` - Host names (Optional, default `Sydney` and `John`)
- Agora Conversational AI should be enabled for this project

If you still need to authenticate with the CLI:

```bash
agora login
```

To select a specific existing project before writing env values (run `cp server/.env.example server/.env` first):

```bash
agora project use <project-id-or-name>
agora project env write server/.env
```

To create a new project instead of using your default project:

```bash
agora project create my-first-voice-agent --feature rtc --feature convoai
agora project use my-first-voice-agent
agora project env write server/.env
```

**Note**: The service uses Token007 authentication generated from `AGORA_APP_ID` and `AGORA_APP_CERTIFICATE`. The agent is a cascaded pipeline: `AresSTT` (Agora ASR, `en-US`), `OpenAI(model="gpt-4o-mini")` in Agora-managed mode (no OpenAI key; the SDK sends it as `preset: openai_gpt_4o_mini`), and `GradiumTTS(speakers=[...])` with two voices. It needs only `GRADIUM_API_KEY` in `server/.env`; the voices and names default to Sydney (`jtEKaLYNn6iif5PR`) and John (`KWJiFWu2O9nMPYcR`), and blank overrides count as unset. Voice selection lives in one function, `gradium_config_from_env` in `src/agent.py`; change it to pick voices another way (per-user choice, database, UI picker), since the SDK just takes a `speakers` list. The SDK routes sessions with Gradium speakers to the preview endpoint (`PreviewFeatures.GRADIUM_SPEAKERS`). Stopping an agent not held in memory goes through `create_preview_session_clients` because `client.stop_agent()` only reaches production. The FastAPI sample uses `AsyncAgora` so the request path matches the Agora guidance for async frameworks.

If `GRADIUM_API_KEY` is missing, the service still starts, logs `configuration error: missing required Gradium settings: ...`, and returns `500` with that message from every route.

### 2. Install Dependencies

**Option A: Using Virtual Environment (Recommended)**
```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

**Option B: Global Installation (Not Recommended)**
```bash
pip install -r requirements.txt
```

### 3. Start Service

```bash
# If using virtual environment, make sure it's activated first
python src/server.py
```

The service will start on port 8000 (or the port specified in `.env`).

## How This Fits The Repo

- Full-stack local development: run `bun run dev` from the repo root. The browser still calls Next `/api/*`, and Next rewrites those requests to this FastAPI service.
- Module-local backend work: use the commands in this README when you only need to run or inspect the Python service itself.
- Deployment: this Python service is required because the web app only forwards API requests through `AGENT_BACKEND_URL`.

### 4. Test API

```bash
# Test config generation
curl http://localhost:8000/get_config

# Test agent start
curl -X POST http://localhost:8000/startAgent \
  -H "Content-Type: application/json" \
  -d '{"channelName": "test_channel", "rtcUid": 123456, "userUid": 789012}'

# Test agent stop (use agent_id from start response)
curl -X POST http://localhost:8000/stopAgent \
  -H "Content-Type: application/json" \
  -d '{"agentId": "your_agent_id"}'
```

## Inspect the start request

`tests/test_agent.py` drives the real SDK session against an `httpx.MockTransport`, so it asserts the exact JSON and URL the SDK would send without calling Agora. To print that body:

```bash
venv/bin/python -m pytest -q -k dry_run -s
```

## API Endpoints

- `GET /get_config` - Generate connection configuration
- `POST /startAgent` - Start an agent
- `POST /stopAgent` - Stop an agent

`/get_config` now issues one-hour RTC plus RTM tokens. The web client renews both before expiry, matching the reference Next.js session model.

The repo-level `bun run verify:local:fastapi` check exercises this FastAPI app through the Next proxy path, but it swaps in a fake agent implementation so route wiring can be verified without depending on a live agent start.

## Requirements

- Python >= 3.10
- Dependencies listed in `requirements.txt`

## SDK

This project uses `agora-agents` (import `agora_agent`):
- Package: `agora_agent`
- Agent builder: `agora_agent.agentkit.Agent` with fluent `.with_stt()`, `.with_llm()`, `.with_tts()`
- Vendors: `AresSTT`, `OpenAI`, `GradiumTTS` and `GradiumSpeaker` from `agora_agent.agentkit.vendors`
- Version: `agora-agents` 2.21.0 or later (Gradium Full-Duplex TTS); `requirements.txt` pins `agora-agents>=2.21.0,<3.0.0`
- Token: `agora_agent.agentkit.token.generate_convo_ai_token`
