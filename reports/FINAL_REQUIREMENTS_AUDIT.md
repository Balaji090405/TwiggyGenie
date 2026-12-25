# Twiggy Genie — Final Requirements Audit (Round 2)

Status legend: **PASS** (implemented & verified by execution), **BLOCKED** (requires external credentials/infrastructure), **FAIL**, **NOT IMPLEMENTED**.

| ID | Category | Requirement | Status | Evidence / Notes |
| --- | --- | --- | --- | --- |
| M1 | Mandatory (10) | Auth, hashing, JWT, profile, address, diet (`veg`/`nonveg`/`eggetarian`/`jain`), allergens, budget, `/api/eval/token`, isolation | **PASS** | `test_commerce_api.py`, `test_adversarial_security.py` |
| M2 | Mandatory (15) | Commerce API: 120 restaurants, 3,000 dishes, 40 intents, filters, Haversine ETA, cart, server-side pricing, order lifecycle & simulator | **PASS** | Verified DB counts + `test_commerce_api.py` |
| M3 | Mandatory (20) | Official MCP SDK Streamable HTTP `/mcp`, exact 8 tools, Bearer JWT, single-use SHA-256 confirmation IDs, atomic replay/race protection | **PASS** | `test_mcp_server.py`, `test_adversarial_security.py` |
| M4 | Mandatory (20) | Multi-turn Genie agent using the 8 MCP tools, follow-ups (`make it two`, `remove first`, `cheaper`, `less spicy`), clarifying questions, preview-before-order | **PASS** | `test_genie_agent.py`, `reports/evaluation_report.md` |
| M5 | Mandatory (15) | Backend guardrails: allergens (incl. unknown allergen block), diet, `> ₹2,000` extra confirmation, prompt-injection resistance | **PASS** | `test_adversarial_security.py` (20 cases) |
| M6 | Mandatory (10) | Evaluation runner on all 40 intents, JSON + Markdown reports, honest token/cost accounting | **PASS** | **40/40 (100.0%)**, 0 violations, `reports/evaluation_results.json`, `reports/evaluation_report.md` |
| G1 | Good-to-Have | SSE streaming Genie responses & visible live tool traces | **PASS** | `POST /api/chat/stream` + `GenieChatView.tsx` |
| G2 | Good-to-Have | Per-user preference memory from real past orders | **PASS** | `GET /api/profile/memory` + `ProfileView.tsx` + Genie `usual_order` |
| G3 | Good-to-Have | Live order tracking via SSE | **PASS** | `GET /api/orders/{order_id}/stream` + `OrdersView.tsx` |
| B1 | Bonus | Hinglish natural-language ordering with full safety preservation | **PASS** | `intent_parser.py` + `test_adversarial_security.py` |
| B2 | Bonus | Voice ordering (mic, editable live transcript, TTS toggle, graceful fallback) | **PASS** | `VoiceControls.tsx` + `GenieChatView.tsx` (browser SpeechRecognition API) |
| B3 | Bonus | Real DB-backed Group Ordering (share tokens, join, per-participant diet/allergen checks, owner-only atomic confirm) | **PASS** | `models/group_order.py`, `api/groups.py`, `GroupOrderView.tsx`, tested end-to-end |
| B4 | Bonus | Contextual recommendations (time-of-day, history, profile, optional real weather) | **PASS** | `GET /api/recommendations` + `DiscoverView.tsx` (`weather_status: "not_configured"` when `OPENWEATHER_API_KEY` unset) |
| IMG | Quality | Complete dish image coverage for all 3,000 dishes + 120 restaurants | **PASS** | **3,000/3,000 (100.0%)**, 46/46 base dishes, 45/45 valid local JPEGs, 0 broken, 0 pending |
| DEP | Phase 7 | Production deployment files (`Dockerfile`, `docker-compose.yml`, `render.yaml`) | **PASS** | Ready for Render/Railway/Docker + PostgreSQL |
| LIVE | Phase 7/8 | Deployed public HTTPS URL & public GitHub repo URL | **BLOCKED** | Requires user cloud account credentials & GitHub repo authorization (cannot deploy externally from sandbox) |
| LLM | Optional | Live external LLM key (`GROQ_API_KEY` / `GEMINI_API_KEY`) | **BLOCKED** | No API key configured in `.env`; Genie honestly executes in `deterministic_demo` mode with real MCP tools |

## Key Verified Metrics
- **Dataset:** 120 restaurants, 3,000 dishes, 40 intents.
- **Image Coverage:** 3,000/3,000 verified (45 local JPEGs, 0 pending, 0 broken, 0 diet mismatches).
- **Evaluation:** **40/40 (100.0%)** · 0 diet / 0 allergen / 0 budget violations · avg `4.0` MCP tool calls · avg `70.55 ms` · `$0.00` (deterministic demo mode).
- **Backend Tests (`pytest -q`):** **23 passed, 1 warning in 19.14s** (includes all 20 adversarial checks, MCP server, Commerce API, Genie agent, SSE streaming, live order tracking, preference memory, group ordering, contextual recommendations).
- **Frontend:** `npm.cmd run lint` (`0` errors, `1` `@next/next/no-img-element` warning), `npm.cmd run build` (`BUILD_EXIT=0`).
