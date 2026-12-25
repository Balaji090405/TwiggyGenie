# Twiggy Genie — Codebase Guide

A concise map of the repository, data flow, and security-critical modules so any engineer can navigate and explain every part of Twiggy.

## Architecture Overview

```text
Next.js 16 Frontend (:3000)
   │  REST + SSE (Authorization: Bearer <JWT>)
   ▼
FastAPI Commerce API & MCP Host (:8001)
   ├── /api/auth, /api/profile, /api/profile/memory, /api/eval/token
   ├── /api/restaurants, /api/recommendations
   ├── /api/cart, /api/orders (+ /preview, /confirm, /{id}/stream)
   ├── /api/groups (secure share-token group ordering)
   ├── /api/chat (+ /stream SSE Genie AI assistant)
   └── /mcp (Official Python MCP SDK — Streamable HTTP, 8 typed tools)
   │
   ▼
Service & Security Layer (reused by both REST and MCP)
   ├── app/security/{jwt_auth,password,policy,dependencies,rate_limit}.py
   └── app/services/{auth,restaurant,eta,cart,confirmation,order,order_simulator,memory,group_order,recommendation}_service.py
   │
   ▼
SQLAlchemy 2 ORM (SQLite local dev / PostgreSQL production)
   └── 12 tables: users, user_profiles, restaurants, dishes, carts, cart_items,
       orders, order_items, order_confirmations, group_orders,
       group_order_participants, group_order_items
```

## Folder Structure

- `backend/app/main.py` — creates FastAPI app, registers CORS & sliding-window rate limiter, starts `OrderLifecycleSimulator`, mounts exact `/mcp` route wrapped in Bearer JWT middleware.
- `backend/app/models/` — SQLAlchemy 2 models with check constraints and foreign keys (`PRAGMA foreign_keys=ON` on SQLite to match PostgreSQL).
- `backend/app/schemas/` — Pydantic v2 request/response schemas using `extra="forbid"` to block client-supplied `user_id`, `price`, `total`, or `status`.
- `backend/app/security/policy.py` — canonical allergen alias normalization, `has_unknown_allergens()` guard (never treats `None`/`"unknown"` as safe), strict `check_diet_allowed()`, and control-char sanitization for untrusted catalog text.
- `backend/app/services/eta_service.py` — Haversine distance + documented urban travel speed + dish prep time (no hardcoded fake ETAs).
- `backend/app/services/confirmation_service.py` — generates cryptographically secure `secrets.token_urlsafe(32)` tokens, stores **only SHA-256 hash**, binds user ID, cart snapshot, total, and 5-min expiry, and consumes atomically via conditional SQL `UPDATE ... WHERE consumed_at IS NULL AND expires_at > now` (`synchronize_session=False`).
- `backend/app/services/memory_service.py` — aggregates each user's real non-cancelled order history into favourite restaurants, frequent dishes, spice level, and spend range.
- `backend/app/services/group_order_service.py` — multi-participant collaborative carts using expiring share tokens, per-participant dietary/allergen enforcement, owner-only preview & atomic confirmation.
- `backend/app/services/recommendation_service.py` — time-of-day meal slot scoring + preference memory + optional live OpenWeatherMap lookup (returns `weather_status: "not_configured"` when `OPENWEATHER_API_KEY` is unset; never fabricates weather).
- `backend/mcp_server/` — official `mcp 2.4.0` Streamable HTTP server exposing the exact 8 tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`) sharing the service layer.
- `backend/agent/` — Genie orchestrator (`intent_parser.py` for English + Hinglish + multi-turn follow-ups, `genie_agent.py` with MCP tool traces & streaming callback, `llm_providers.py` for optional Groq tool calling, `session_store.py` scoped per user).
- `backend/evals/run_eval.py` — reproducible evaluation runner against `dataset/twiggy_genie_v1/intents.json` writing both `backend/evals/outputs/*` and `reports/evaluation_*`.
- `backend/scripts/` — dataset importer/validator + complete 3,000-dish image manifest builder & acceptance verifier.
- `frontend/src/components/` — modular React 19 + Tailwind CSS v4 views (`DiscoverView`, `RestaurantMenuView`, `GenieChatView`, `VoiceControls`, `GroupOrderView`, `CartPanel`, `OrdersView`, `ProfileView`, `AuthPanel`, `FoodImage`).
- `frontend/src/lib/` — typed API client with SSE helpers (`api.ts`), strict dish-ID/restaurant-ID image resolver (`foodImages.ts`), and runtime manifest (`dishImageManifest.json`).

## Key Data Flows

1. **Ordering flow:** `search_restaurants` → `get_menu` → `add_to_cart` (server validates open status, availability, diet, allergen, unknown-allergen guard) → `view_cart` → `preview_order` (stores SHA-256 hashed single-use token + snapshot) → user approves explicitly → `place_order(confirmation_id)` (atomic conditional SQL update + snapshot/total check + order creation).
2. **Genie SSE streaming:** `POST /api/chat/stream` streams `status`, `tool_call`, progressive `delta` chunks, and `done` payload containing structured recommendations, cart state, warnings, and confirmation preview.
3. **Live order tracking:** `OrderLifecycleSimulator` advances due orders (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`). `GET /api/orders/{order_id}/stream` checks ownership upfront and streams real DB state transitions over SSE.
