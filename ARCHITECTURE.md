# Gradium Full-Duplex TTS Python Recipe — Architecture

This recipe keeps the web UI and backend responsibilities separate. The Next.js app owns the browser-facing `/api/*` URLs, and `next.config.ts` rewrites them to the Python FastAPI service that owns token generation and agent lifecycle.

## Python-Backed Request Flow

```
Browser
  ↓
Next.js app
  ↓
/api/* rewrites through AGENT_BACKEND_URL
  ↓
FastAPI service
  ↓
Agora Cloud Services
```

- `web` owns the browser UI and the `/api/*` entrypoints
- `server` owns the actual token generation and agent start/stop logic
- this is the mode used by `bun run dev`

## Shared Conversation Flow

### 1. Connection

```
Frontend: GET /api/get_config
  → Generate Token007 config for a user UID, agent UID, and channel
  → Frontend joins RTC and logs into RTM
```

### 2. Agent Start

```
Frontend: POST /api/startAgent { channelName, rtcUid, userUid }
  → Build agent session: AresSTT (en-US) + managed OpenAI gpt-4o-mini + GradiumTTS(speakers)
  → Scope remote_uids to the requesting user
  → SDK sees Gradium speakers, starts an ephemeral v3 session
    (agents.api.agora.io) and adds agora-feature: avatar-actions
  → Start session and return agent_id
```

### 3. Conversation

```
User audio → RTC
  → Agora ASR (Ares) → managed OpenAI LLM writes "{Sydney} ... {John} ..."
  → Gradium TTS speaks each tagged part in that speaker's voice
  → Agent audio + RTM transcript events
  → Transcript text does not say which voice spoke, so the web app labels every agent line Agents and strips any {Name} tags
```

### 4. Agent Stop

```
Frontend: POST /api/stopAgent { agentId }
  → Stop session directly, or by session ID with client.stop_agent
    (sessions/{id}:stop) when the session is not in memory
  → Client cleans up RTC and RTM state
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/get_config` | GET | Generate connection config (Token007, channel, UIDs) |
| `/startAgent` | POST | Start the agent session |
| `/stopAgent` | POST | Stop the agent by `agent_id` |

Frontend calls these as `/api/*`. Next rewrites those calls to `AGENT_BACKEND_URL`; the Next app does not run token or AgentKit logic in-process.

## Authentication

Token007 (AccessToken2) — generated from `AGORA_APP_ID` + `AGORA_APP_CERTIFICATE` only. No API_KEY/API_SECRET needed. The SDK handles token generation and API auth internally. ASR and LLM are Agora-managed, so the only third-party credential is `GRADIUM_API_KEY`, read by FastAPI and sent in the `tts` block. The v3 SDK (`agora-agents==3.0.0b1`) starts Gradium Full-Duplex TTS sessions as ephemeral sessions on `https://agents.api.agora.io` and adds the `agora-feature: avatar-actions` header automatically.

## Detailed Documentation

- [docs/ai/L1/02_architecture.md](./docs/ai/L1/02_architecture.md) — web ↔ FastAPI topology, rewrites, lifecycle
- [docs/ai/L1/03_code_map.md](./docs/ai/L1/03_code_map.md) — where code lives under `web/` and `server/`
- [AGENTS.md](./AGENTS.md) — AI agent development guide
- [README.md](./README.md) — Quick start, configuration, deployment
