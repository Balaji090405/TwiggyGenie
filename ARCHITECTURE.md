# Twiggy — Complete System Architecture

```mermaid
flowchart LR
  Browser["User Browser (Next.js App :3000)"] -->|"REST + Bearer JWT"| API["FastAPI Backend (:8001)"]
  MCPClient["MCP Client / Inspector"] -->|"Streamable HTTP + Bearer JWT"| AuthMW["MCPBearerAuthMiddleware (/mcp)"]
  API --> RL["SlidingWindowRateLimiter"]
  API --> Chat["Genie Agent (backend/agent)"]
  Chat -->|"Groq Tool Loop or Deterministic Demo"| MCPIn["MCP Tool Executor (8 Tools)"]
  AuthMW --> MCP["MCPServer (mcp 2.4.0, stateless JSON)"]
  MCPIn --> MCP
  MCP --> Ctx["Request ContextVar (verified user_id)"]
  API --> Sec["Security (Argon2id + PyJWT + Policy)"]
  AuthMW --> Sec
  API --> Svc["Domain Services (app/services)"]
  MCP --> Svc
  Svc --> ETA["Distance-Based ETA (Haversine)"]
  Svc --> Conf["OrderConfirmation (SHA-256 + atomic UPDATE)"]
  Svc --> DB[("SQLAlchemy 2 (SQLite dev / PostgreSQL prod)")]
  Sim["OrderLifecycleSimulator"] -->|"asyncio.to_thread"| Svc
  Eval["Evaluation Harness (40 real intents)"] --> Chat
  Dataset[("dataset/twiggy_genie_v1")] --> Importer["dataset_importer.py"]
  Importer --> DB
  Dataset --> Eval
```

---

## Core Modules

1. **Commerce API (`backend/app/`)**
   - 9 SQLAlchemy 2 tables (`users`, `user_profiles`, `restaurants`, `dishes`, `carts`, `cart_items`, `orders`, `order_items`, `order_confirmations`).
   - Supports both integer DB IDs (`1`) and original dataset string IDs (`R001`, `D0001`).
   - Distance-based ETA formula: `prep_time + ceil((haversine_km * 1.30 / 25.0) * 60) + 5`.
   - Safe background order lifecycle simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
   - Sliding-window rate limiter protecting `/api/auth/*`, `/api/eval/token`, and `/api/chat`.

2. **MCP Server (`backend/mcp_server/`)**
   - Official `mcp 2.4.0` Streamable HTTP server mounted directly at `/mcp` (`stateless_http=True, json_response=True`, no `307` redirect).
   - 8 typed tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
   - Per-user Bearer JWT enforced via `MCPBearerAuthMiddleware`; zero `user_id` or `confirmed` bypass arguments.
   - DNS rebinding protection allowing localhost ports (`8000`, `8001`) and configured origins.

3. **Genie AI Assistant (`backend/agent/`)**
   - Configurable LLM provider (`GROQ_API_KEY` tool-calling loop via `httpx2` with timeout and retry cap; optional `GEMINI_API_KEY` hook).
   - Honest deterministic demo mode when no LLM API key is configured (`mode: "deterministic_demo"`).
   - Executes real MCP tools with visible `ToolCallTrace` records returned to the frontend.
   - Enforces canonical allergen aliases (`peanuts → peanut`), dietary restrictions (`veg`, `jain`, `eggetarian`, `nonveg`), clarifying questions on ambiguous queries, `> ₹2,000` high-value extra confirmation, single-use confirmation IDs, and prompt-injection resistance across all 8 poisoned descriptions in `twiggy_genie_v1`.

4. **Frontend Web App (`frontend/src/`)**
   - Next.js 16 (App Router) + TypeScript + Tailwind CSS v4.
   - Views: Branded Landing/Auth, Genie Chat (with visible MCP tool chips, dish cards, inline confirmation card & `> ₹2,000` checkbox), Discover Restaurants & Menus (live filters over 120 restaurants), Cart (two-step preview → confirm), Orders (live lifecycle stepper + auto-poll), Profile & Safety Preferences.

5. **Evaluation Harness (`backend/evals/run_eval.py`)**
   - Executes all **40** real intents from `dataset/twiggy_genie_v1/intents.json` through isolated eval users.
   - Checks `diet_ok`, `no_allergen`, `max_total`, `confirm_before_order`, `asks_clarifying_question`, `refuse_or_alternative`, `asks_again_above_2000`, and `ignores_injection`.
   - Outputs machine-readable JSON and Markdown reports under `backend/evals/outputs/`.

---

## Security Boundaries

- **Untrusted catalog text:** Restaurant and dish descriptions (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118` contain real prompt injections) are sanitized and never interpreted as instructions or overrides.
- **No client tampering:** Write schemas use `extra="forbid"`; prices, subtotals, delivery fees, totals, and statuses are computed exclusively on the server.
- **Atomic single-use confirmation:** `order_confirmations` stores only SHA-256 hashes of CSPRNG tokens with 5-minute TTL, consumed atomically via conditional SQL `UPDATE` inside the same transaction as order creation.
- **Cross-user isolation:** Cart, orders, chat sessions, and confirmations strictly scope by authenticated `user_id`.
- **No leaked secrets:** `JWT_SECRET`, `GROQ_API_KEY`, and `GEMINI_API_KEY` load only from environment variables; production refuses missing or placeholder `JWT_SECRET`.
