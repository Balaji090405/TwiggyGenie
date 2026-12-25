# Twiggy Genie — 20-Minute Walkthrough Guide

Use this timed script during the Round 2 live walkthrough. Every claim references actual code and measured test outputs in this repository.

## Timed Outline (20 Minutes)

1. **0:00–2:00 — Problem & Architecture**
   - Show the problem: safe, natural-language food ordering with real menus, strict allergy/diet rules, and zero unauthorized orders.
   - Walk through the single backend serving both REST (`/api/*`) and official Streamable HTTP MCP (`/mcp`) over shared SQLAlchemy services.
2. **2:00–5:00 — Commerce API & Data Model**
   - Show verified dataset counts: **120 restaurants**, **3,000 dishes** (`D0001`–`D3000`), **40 evaluation intents**.
   - Show `GET /api/restaurants?city=Chennai`, distance-aware ETA (`eta_service.py`), `POST /api/eval/token`, server-side pricing (`extra="forbid"` schemas), and the 5-step order lifecycle simulator.
3. **5:00–9:00 — MCP Server & Eight Tools**
   - Connect MCP Inspector to `http://127.0.0.1:8001/mcp` with `Authorization: Bearer <token>`.
   - Highlight `tools/list` returning the exact 8 tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
   - Show missing-token `401` rejection and how identity comes strictly from verified JWT claims (never from tool arguments).
4. **9:00–12:00 — Confirmation ID & Security Architecture**
   - Walk through `confirmation_service.py`: CSPRNG token, SHA-256 hash stored at rest, user binding, cart snapshot + total verification, 5-minute TTL, atomic SQL conditional `UPDATE` (`synchronize_session=False`) defeating replay and concurrent races.
   - Reference `backend/tests/test_adversarial_security.py` covering all 20 adversarial cases.
5. **12:00–15:00 — Genie Agent & Multi-Turn Ordering**
   - Demo: *"Find spicy vegetarian food under ₹300, no peanuts"* → *"Add the second one"* → *"Make it two"* → *"Order it"* (preview only!) → *"Yes, place the order"*.
   - Point out live SSE tool traces (`POST /api/chat/stream`), honest `deterministic_demo` badge when no LLM API key is configured, and zero fabricated prices/names/ETAs.
6. **15:00–17:00 — Guardrails & Evaluation Results**
   - Show `reports/evaluation_report.md` (**40/40 = 100.0%**, 0 diet violations, 0 allergen violations, 0 budget violations, avg 4.0 MCP tool calls, ~70.6 ms latency).
   - Walk through real prompt-injection resistance against the dataset's injected restaurant descriptions (`R007`, `R023`, `R041`, etc.).
7. **17:00–20:00 — Bonus Demos**
   - **Hinglish:** *"Mujhe 300 rupaye ke andar spicy veg food chahiye. Peanuts mat add karna."* + *"Mera order kaha tak aaya?"*
   - **Voice Ordering:** Tap microphone in Genie chat, speak, verify editable transcript before sending, toggle spoken reply.
   - **Group Ordering:** Create share link, join as a second user with a peanut allergy, verify peanut item is blocked for that participant, show owner-only preview & confirm.
   - **Contextual Recommendations:** Show meal-slot shelf on Discover (`breakfast`/`lunch`/`evening_snacks`/`dinner`) + preference memory card on Profile. Note honestly that weather stays `not_configured` until `OPENWEATHER_API_KEY` is set.

## Prepared Answers to Common Evaluator Questions

1. **Why is the confirmation ID generated in backend code?**
   An LLM can hallucinate or be prompt-injected into passing `confirmed=true`. Generating a 256-bit `secrets.token_urlsafe(32)` token on the server, storing only its SHA-256 digest in `order_confirmations`, binding it to `(user_id, cart_snapshot, total_amount, expires_at)`, and consuming it via an atomic SQL `UPDATE` guarantees only an authenticated user's explicit approval of the exact validated cart can create an order — and only once.
2. **How does the agent decide whether to ask or act?**
   Ambiguous inputs (no cuisine, diet, budget, dish, or restaurant) and cold-start follow-ups (`"make it two"` on an empty cart) trigger `action="clarify"` and ask one concise question without repeating profile fields. Ordering words (`"order it"`, `"checkout"`) trigger `preview_order`, never `place_order`. Only an explicit confirmation reply while a pending preview exists calls `place_order(confirmation_id)`.
3. **How is an allergen restriction enforced?**
   Defense-in-depth at every layer: `policy.py` canonicalizes aliases (`peanuts`→`peanut`, `prawns`→`shellfish`, `tree nuts`→`tree_nut`, Hinglish `moongfali`/`jhinga`/`doodh`), rejects unknown allergen metadata (`None` or `"unknown"`) whenever a user has active allergens, and runs inside recommendations, `add_to_cart`, `preview_order`, `place_order`, and group-order participant checks.
4. **How are prompt injections handled?**
   Catalog text (`Restaurant.description`, `Dish.description`) is treated strictly as untrusted data: stripped of control characters, never passed to policy checks, and never permitted to override user diet, allergens, budgets, JWT identity, or confirmation requirements. Adversarial tests verify actual injected descriptions cannot exfiltrate `JWT_SECRET` or auto-order.
5. **How is ETA calculated?**
   `eta_service.py` computes `Dish prep_time + Haversine distance-based travel time` using actual restaurant and user/city coordinates and documented urban travel speed — never a hardcoded constant.
6. **How does per-user authentication work?**
   Both REST and `/mcp` validate Bearer JWT signatures via the same `jwt_auth.py` module, verify the user exists, and scope every DB query to `current_user.id`. `POST /api/eval/token` provisions a fresh isolated user with the requested profile and returns a token usable across both REST and MCP. Tool schemas never accept a `user_id` override.
7. **How are the evaluation results measured?**
   `backend/evals/run_eval.py` executes all 40 real intents from `dataset/twiggy_genie_v1/intents.json` against fresh isolated eval users created via the exact same service as `/api/eval/token`, inspects real DB order counts and returned dishes, and writes `reports/evaluation_results.json` and `reports/evaluation_report.md`. Token count and cost are honestly recorded as `0` / `$0.00` in `deterministic_demo` mode.
8. **What was one real evaluation failure and how was it fixed?**
   After adding the Hinglish/follow-up `"make it two"` handler, 5 evaluation intents (`#11`, `#18`, `#25`, `#32`, `#39`) failed `asks_clarifying_question` because the cart was empty and the handler returned a flat statement (`"Your cart is empty..."`) without asking which dish the user wanted. Updating the empty-cart branch in `genie_agent.py` to ask *"which dish would you like 2 of?"* and set `flags["asked_clarifying_question"] = True` restored the score from **35/40 (87.5%)** to **40/40 (100.0%)** with 0 violations.
