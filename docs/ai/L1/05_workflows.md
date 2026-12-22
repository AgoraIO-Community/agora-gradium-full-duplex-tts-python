# 05 Workflows

> Step-by-step recipes for the tasks contributors actually do in this repo.

## Add a New Backend Endpoint

1. Add a route in `server/src/server.py` (`@router.get("/path")` or `@router.post(...)`).
2. Implement the handler `async def`. Use existing pydantic models or add a new one. Validate via FastAPI's automatic validation; for cross-field rules, raise `HTTPException` directly.
3. If the endpoint needs new service logic, add a method to `Agent` in `server/src/agent.py`.
4. Add the corresponding rewrite in `web/next.config.ts`:
   ```ts
   { source: '/api/<name>', destination: `${backendUrl}/<name>` }
   ```
5. Add a fetch helper in `web/src/services/api.ts`.
6. Extend `web/scripts/verify-api-contracts.ts` with at least one happy-path and one validation case.
7. Run `bun run verify:backend && bun run verify:web:api`. Extend `verify-local-proxy.ts` / `verify-local-fastapi.ts` if the route belongs in the smoke flow.

## Change Agent Prompt, VAD, Model, or Voice

Edit `server/src/agent.py`:

- **Prompt:** edit `build_system_prompt(first, second)` and update `server/tests/fixtures/system-prompt.txt` to match. Keep the `{Name}` tag rules (start every reply with a tag, tag every turn, no other braces or markdown); Gradium switches voice on those tags. Follow Gradium's full-duplex TTS guidance (https://docs.gradium.ai/guides/full-duplex-tts): short turns, frequent switches, each line adds something, plain punctuation, numbers as words.
- **Greeting:** edit `build_greeting(first, second)`. The cascaded pipeline speaks it through Gradium, so keep it tagged.
- **Speakers / voices:** defaults are Sydney (`jtEKaLYNn6iif5PR`) and John (`KWJiFWu2O9nMPYcR`). Override with `GRADIUM_VOICE_ID_1/2` and `GRADIUM_SPEAKER_1/2_NAME` in `server/.env`, or change `gradium_config_from_env` in `server/src/agent.py` to pick voices another way (per-user choice, database, UI picker).
- **ASR language:** change `ASR_LANGUAGE` (sent as `asr.language` through the turn detection language).
- **LLM model:** change `MANAGED_LLM_MODEL` to another Agora-managed OpenAI model (`gpt-4o-mini`, `gpt-4.1-mini`, `gpt-5-nano`, `gpt-5-mini`). Any other model needs an OpenAI key and URL (BYOK).
- **TTS:** `GradiumTTS(api_key=..., speakers=[...])`. Do not also set `voice_id`; dropping `speakers` moves the session back to the production endpoint.
- **Agent options:** edit `AgoraAgent(instructions=..., greeting=..., turn_detection=...)` in `Agent.configuration()`. v3 has no `parameters` or `advanced_features`; RTM delivery is always on.
- **Session:** edit `create_async_session(...)` parameters (`idle_timeout`, `max_duration`, `audio_scenario`).

After editing, run `bun run verify:backend && bun run verify:web:api`.

## Deploy the Web and Backend Separately

- **Web (Next.js):** build via `cd web && bun run build`. Configure `AGENT_BACKEND_URL` on the deploy target to the public URL of your FastAPI service. Serve with `bun run start` or any Node hosting platform.
- **Backend (FastAPI):** install deps from `server/requirements.txt`, set `AGORA_APP_ID`, `AGORA_APP_CERTIFICATE`, and optionally `PORT`, then run `python3 server/src/server.py` or `uvicorn server.src.server:app --host 0.0.0.0 --port $PORT`.
- The two deploys never share env vars. The browser only ever needs `/api/*` to resolve via the rewrite layer.

## Verify Locally

```bash
bun run doctor              # quick gate
bun run doctor:local        # adds python3 + env checks
bun run verify:backend      # py_compile sanity
bun run verify:web:api      # contract harness on the rewrite shape
bun run verify:web:proxy    # static fake-server smoke
bun run verify:local:fastapi # spawns FakeAgent inside FastAPI
bun run verify:web:build    # production build
bun run verify              # alias for production-bound web checks
bun run verify:local        # full chain including backend + fastapi + proxy + build
```

## Run `bun run dev`

```bash
bun run dev
# concurrently {
#   dev:backend  → python3 server/src/server.py
#   dev:frontend → cd web && AGENT_BACKEND_URL=http://localhost:8000 bun run dev
# }
```

`concurrently` propagates Ctrl-C to both processes. If one crashes, both exit.

## Token Renewal

The browser receives `token-privilege-will-expire` from RTC and calls `getConfig()` twice — once with the RTC `client.uid`, once with the stored `agoraData.uid`. The Python backend re-issues RTM-capable RTC tokens via `generate_clnvo_ai_token`. If a request passes `uid=0`, the backend generates a non-zero UID because Agora RTC treats `0` as auto-assign but RTM token subjects cannot use `0`.

## Update Module Guides After Behavior Changes

If you change runtime behavior, also update:

- `README.md`
- Repo-root `ARCHITECTURE.md` and `AGENTS.md`
- The relevant file in `docs/ai/L1/` (often `02_architecture.md` and `03_code_map.md`) and `Last Reviewed` in `docs/ai/L0_repo_card.md`

## Implement a Baseline Recipe Repo

1. Treat this repo as the Python-backed Gradium Full-Duplex TTS recipe baseline.
2. Do not recreate Agora ConvoAI integration from memory.
3. Follow [from_scratch_bootstrap.md](L2/from_scratch_bootstrap.md) for the implementation map and checklist.
4. Preserve the recipe invariants in `docs/ai/RECIPE.md`.
5. Run the verification commands before publishing a derivative.

## Roll Back a Bad Deploy

- **Web:** redeploy the previous Next build on the host platform.
- **Backend:** redeploy the previous Python source tarball or container. FastAPI is a single-process service — restart with the older artifact.

## Related Deep Dives

- [From-Scratch Bootstrap](L2/from_scratch_bootstrap.md) — Baseline implementation checklist for recipe consumers.
- [Managed Agent Config](L2/managed_agent_config.md) — Every tunable field on the agent.
- [Session Lifecycle](L2/session_lifecycle.md) — Renewal sequence in detail.
