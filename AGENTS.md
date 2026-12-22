# Agent Development Guide

This guide is for coding agents making changes in `agora-gradium-full-duplex-tts-python`, a voice agent recipe with two hosts on Gradium Full-Duplex TTS.

## How to Load

This repository uses progressive disclosure documentation. Docs live under `docs/ai/` in three levels.

1. Read [docs/ai/L0_repo_card.md](docs/ai/L0_repo_card.md) to identify the repo.
2. This repo declares `Recipe Role: base`; read [docs/ai/RECIPE.md](docs/ai/RECIPE.md) before changing reusable recipe contracts.
3. Load ALL 8 files in [docs/ai/L1/](docs/ai/L1/). They are small — load all upfront.
4. Follow L2 deep-dive links only when L1 isn't detailed enough. The index is at [docs/ai/L1/L2/_index.md](docs/ai/L1/L2/_index.md).

The sections below (Start Here, Patterns, Anti-Patterns, etc.) remain the canonical contributor handbook for hands-on work; the `docs/ai/` tree is the structured summary used by AI agents.

## Start Here

- Read [README.md](./README.md) for setup, supported run modes, and verification.
- Use [ARCHITECTURE.md](./ARCHITECTURE.md) for system-level request flow.
- For layout and responsibilities inside `web/` vs `server/`, use [docs/ai/L1/03_code_map.md](docs/ai/L1/03_code_map.md) and [docs/ai/L1/02_architecture.md](docs/ai/L1/02_architecture.md).

## Current System Shape

- Frontend: Next.js 16, React 19, TypeScript, Tailwind CSS, `agora-rtc-react`, `agora-rtm`, `agora-agent-client-toolkit`, and `agora-agent-uikit`
- Backend: Python FastAPI in `server`
- Web API facade: Next rewrites in `web/next.config.ts`
- Auth: Token007 generated from `AGORA_APP_ID` and `AGORA_APP_CERTIFICATE`
- Default agent config: cascaded pipeline. `AresSTT` (Agora ASR, `en-US` via the turn detection language), `OpenAI(model="gpt-4o-mini")` in Agora-managed mode (no key or URL; `credential.mode: managed`), and `GradiumTTS(speakers=[...])` with two speakers. Gradium with speakers is early access: the v3 SDK starts an ephemeral session and adds `agora-feature: avatar-actions` automatically
- Requires only `GRADIUM_API_KEY`; `GRADIUM_VOICE_ID_1` / `GRADIUM_VOICE_ID_2` default to `jtEKaLYNn6iif5PR` / `KWJiFWu2O9nMPYcR` and `GRADIUM_SPEAKER_1_NAME` / `GRADIUM_SPEAKER_2_NAME` to Sydney and John. Voice selection lives in `gradium_config_from_env`
- SDK: `agora-agents==3.0.0b1` from PyPI (a pre-release, pinned exactly in `server/requirements.txt` and `pyproject.toml`); v3 platform host `https://agents.api.agora.io`. The v2 recipe lives on the `v2` branch.
- The system prompt keeps the two hosts on helping the caller plan and brainstorm a voice AI agent. It and the greeting are built from the speaker names (`build_system_prompt`, `build_greeting`) and use `{Name}` tags; every reply starts with a tag, and either host may open. The prompt follows Gradium's full-duplex TTS guidance (https://docs.gradium.ai/guides/full-duplex-tts): short turns, frequent switches, each line adds something, plain punctuation, numbers as words
- The transcript does not say which voice spoke, so the web client labels every agent line `Agents` and `stripSpeakerTags` in `web/src/lib/speaker-tags.ts` removes any `{Name}` tags
- Stop-by-ID fallback is `client.stop_agent(session_id)` (v3 `sessions/{id}:stop`, no feature header); the SDK treats 404 and 409 `TaskNotRunning` as already stopped

## Supported Modes

### Local Python-Backed Development

- Run from the repo root with `bun run dev`.
- Root scripts start FastAPI on `http://localhost:8000` and Next.js on `http://localhost:3000`.
- The web app calls `/api/*`; Next rewrites those requests to the Python service through `AGENT_BACKEND_URL=http://localhost:8000`.

### Deployment

- Deploy `web` as a Next.js app.
- Deploy or provide a reachable Python FastAPI backend.
- Set `AGENT_BACKEND_URL` in the web deployment target.

## Routing / Ownership

- UI and RTC/RTM client lifecycle live in `web`.
- Browser-facing `/api/*` paths are declared in `web/next.config.ts` rewrites.
- Python agent lifecycle logic lives in `server/src`.
- For deployability changes, update README and architecture docs when the owner of `/api/*` changes.

## Key Files

- `README.md`: setup, local vs deploy modes, troubleshooting, and verification.
- `ARCHITECTURE.md`: top-level environment model.
- `web/next.config.ts`: `/api/*` rewrite mappings to the Python backend.
- `web/src/components/LandingPage.tsx`: conversation entry point, RTM login, token renewal.
- `web/src/components/ConversationComponent.tsx`: core real-time UI, RTC join, `AgoraVoiceAI`, mic UI.
- `web/src/services/api.ts`: browser API client.
- `server/src/server.py`: FastAPI entrypoints.
- `server/src/agent.py`: async Agora agent lifecycle wrapper, speaker config, system prompt and greeting.
- `web/src/lib/speaker-tags.ts`: the `Agents` label and `stripSpeakerTags` for agent transcripts (unit-tested).
- `web/src/components/QuickstartTranscriptPanel.tsx`: renders the transcript; every agent line is labelled `Agents`.
- `server/tests/fixtures/system-prompt.txt`: the default prompt rendered with Sydney and John; byte-identical in the Go, Python and Next.js versions of this recipe.

## Patterns

- Keep the web client calling `/api/*`; hide backend placement behind Next rewrites.
- Keep token generation behavior in the Python backend.
- Keep RTC client creation StrictMode-safe.
- Keep transcript speaker mapping based on actual UIDs, not heuristics.
- Mute sends silence before releasing the mic: `setVolume(0)`, then `setEnabled(false)` after `MUTE_RELEASE_DELAY_MS` (1.5 s). Never stop or unpublish the track immediately, or turn detection never ends the user's turn.
- Keep the `{Name}` tag contract aligned in the system prompt and the greeting. Speaker names must not contain braces.
- Do not label agent transcript lines by speaker: the transcript does not say which voice spoke.
- Keep `speaker-tags.ts`, its test, and the rendered prompt (`server/tests/fixtures/system-prompt.txt`) identical across the Go, Python and Next.js versions of this recipe.
- Keep Gradium `speakers` set; without them the session is plain single-voice Gradium and the `{Name}` tags are not turned into voices.

## Working Rules

- Prefer the smallest change that keeps local mode and deployed mode aligned.
- Keep Python-specific agent lifecycle changes in `server`.
- Keep browser state and RTC/RTM lifecycle changes in `web`.
- Treat `server/.env` as CLI-managed by default.
- If you change request or response contracts, update the web client, backend, contract checks, and README together.

## Commands

From the repo root:

```bash
bun install
bun run doctor
bun run doctor:local
bun run test
bun run dev
bun run verify
bun run verify:local
```

Useful narrower checks:

```bash
bun run verify:web
bun run verify:local:fastapi
bun run verify:web:proxy
bun run verify:backend
```

Inside `web/`, use:

```bash
bun run doctor
bun run verify
```

## Verification Safety

- Safe without live Agora credentials:
  - `bun run doctor`
  - `bun run verify:web:api`
  - `bun run verify:web:proxy`
  - `bun run verify:backend`
- Requires local env setup but not a live Agora session:
  - `bun run doctor:local`
  - `bun run verify:local`
- Exercises the FastAPI route layer through Next with a fake agent implementation:
  - `bun run verify:local:fastapi`
- Often blocked inside restricted sandboxes because of port binding or Turbopack process spawning:
  - `bun run dev`
  - `bun run verify:web:build`
  - `bun run verify:local`

## Anti-Patterns / What NOT To Do

- Do not reintroduce Next Route Handlers or `web/proxy.ts` for agent/token logic.
- Do not assume Zustand or a separate client-side store exists.
- Do not add further third-party vendor API keys beyond `GRADIUM_API_KEY` without need; ASR and LLM are Agora-managed.
- Do not move token generation into the web app.
- Do not change `/api/*` ownership without updating README, architecture docs, root `AGENTS.md`, and the relevant `docs/ai/L1/` files.

## Done Criteria

Before finishing a change:

1. Run the narrowest relevant verification command.
2. If the change affects the deployable web app, ensure `bun run verify:web` passes.
3. If the change affects local Python-backed development, ensure `bun run verify:local` or the narrower `bun run verify:local:fastapi`, `bun run verify:web:proxy`, or `bun run verify:backend` command passes as appropriate.
4. If you change required env vars or setup steps, update both the root README and the module README.
5. Update README or architecture docs when developer workflow, request flow, or deployment guidance changes.
6. If the change touches workflows, interfaces, gotchas, or security details, update the matching file under [docs/ai/L1/](docs/ai/L1/) and bump `Last Reviewed` in [docs/ai/L0_repo_card.md](docs/ai/L0_repo_card.md).

## Git Conventions

### Commit messages — conventional commits

- **Format:** `type: description` or `type(scope): description`
- **Types:** `feat:` (new feature), `fix:` (bug fix), `chore:` (maintenance, version bumps), `test:` (test additions/changes), `docs:` (documentation)
- **Scoped variant:** `feat(scope):`, `fix(scope):` — e.g. `feat(server): enable_metrics`
- **Lowercase after prefix** — `feat: add feature`, not `feat: Add feature`
- **Present tense** — "add feature", not "added feature"
- **PR number appended** — `feat: add feature (#123)`

### Branch names

- **Format:** `type/short-description` — lowercase, hyphen-separated
- **Types match commit types:** `feat/`, `fix/`, `chore/`, `test/`, `docs/`
- **Examples:** `feat/fastapi-metrics`, `fix/rtm-presence-race`, `docs/progressive-disclosure`

### General rules

- **No AI tool names** — never mention claude, cursor, copilot, cody, aider, gemini, codex, chatgpt, or gpt-3/4 in commit messages or PR descriptions.
- **No Co-Authored-By trailers** — omit AI attribution lines.
- **No `--no-verify`** — let git hooks run normally.
- **No git config changes** — do not modify `user.name` or `user.email`.

## Doc Commands

| Command         | When to use                                                  |
| --------------- | ------------------------------------------------------------ |
| generate docs   | No `docs/ai/` directory exists yet                           |
| update docs     | Code changed since the `Last Reviewed` date in L0            |
| test docs       | Verify docs give agents the right context (writes `docs/ai/test-results.md`) |
| fix docs        | Close findings from a docs review or test run                |

The generator and tester live in the [AgoraIO-Community/ai-devkit](https://github.com/AgoraIO-Community/ai-devkit) skill set. See the [progressive disclosure standard](https://github.com/AgoraIO-Community/ai-devkit/blob/main/docs/progressive-disclosure-standard.md) for the full specification.
