# Test results

Verification record, 2026-12-17.

- Recipe: `agora-gradium-full-duplex-tts-python`
- SDK: Python `agora-agents` with Gradium Full-Duplex TTS support, installed from a local checkout ahead of the 2.21.0 release (see `server/requirements.txt`)
- Update, 2026-12-17: the recipe now builds against the published `agora-agents` 2.21.0 from PyPI (`agora-agents>=2.21.0,<3.0.0`); `pip show agora-agents` reports 2.21.0

## Automated checks

| Command | Result |
| --- | --- |
| `bun run test:backend` (pytest in `server/`) | pass (30 passed, including the golden prompt check) |
| `bun run test:web` (`bun test` in `web/`) | pass (13 passed, 7 of them for `speaker-tags.ts`) |
| `bun run typecheck:web` (tsc + biome) | pass |
| `bun run verify:backend` | pass |
| `bun run verify:web` (doctor, web tests, API contract, Next build) | pass |
| `bun run verify:local:fastapi` | pass |
| `bun run verify:web:proxy` | pass |

`server/tests/test_agent.py` drives the real SDK session against an `httpx.MockTransport` and asserts the resolved start request: `asr` is Ares with `en-US`, the LLM is the Agora-managed `preset: openai_gpt_4o_mini` with no key or URL, `tts` is Gradium with both `speakers` in order and no `voice_id`, and the request goes to the preview base URL with the `agora-feature` gate. The stop-by-ID fallback is checked the same way.

## Startup without Gradium settings

Started `server/src/server.py` with only the Agora values set. The process stayed up, logged `configuration error: missing required Gradium settings: GRADIUM_API_KEY (set it in server/.env)`, and `GET /get_config` returned 500 with the same message.

## Live session (Go version)

The Go version of this recipe was live-tested with a microphone on 2026-12-17: both hosts spoke in their own Gradium voices and the session ran on the preview route. That test found that every agent line in the transcript was labelled with the first speaker's name, because the transcript text the client receives does not carry the `{Name}` tags. The same fix is applied here: every agent line is labelled `Agents`, and the start response no longer returns `speakers`.

## Not yet verified

- A live session of this Python version with real Gradium credentials and voices.
- `agora init --recipe agora-gradium-full-duplex-tts-python` against the recipes catalog.
