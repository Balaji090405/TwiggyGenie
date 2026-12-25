# Twiggy — AI Food Ordering Platform

Complete end-to-end **Twiggy** platform integrating:
1. **Twiggy Commerce API** (FastAPI, SQLAlchemy 2, SQLite/PostgreSQL, Argon2id + JWT auth, distance-based ETA, orders lifecycle simulator)
2. **Twiggy MCP Server** (Official `mcp 2.4.0` Streamable HTTP at `/mcp`, Bearer JWT per user, 8 typed tools, atomic single-use hashed order confirmations)
3. **Genie AI Assistant & Web App** (Next.js App Router, TypeScript, Tailwind CSS, conversational multi-turn ordering, live MCP tool trace, restaurant discovery, cart, order tracking, profile preferences)
4. **Real Dataset & Evaluation Harness** (`dataset/twiggy_genie_v1/`: **120** restaurants, **3,000** dishes, **40** real evaluation intents)

---

## Quick Start (Windows PowerShell)

### 1. Backend API & MCP Server (Port 8001)

```powershell
cd c:\Users\91971\Documents\TWIGGY\backend

# Activate or invoke venv directly (PowerShell ExecutionPolicy safe)
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

# Initialize schema (9 tables)
.\.venv\Scripts\python.exe -c "from app.database import init_db; init_db()"

# Validate and import the official dataset (idempotent)
.\.venv\Scripts\python.exe scripts\validate_dataset.py
.\.venv\Scripts\python.exe scripts\import_dataset.py

# Start backend + Streamable HTTP MCP server on port 8001
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

Once running:
- **Health:** `http://127.0.0.1:8001/health`
- **Swagger Docs:** `http://127.0.0.1:8001/docs`
- **MCP Endpoint (Streamable HTTP):** `http://127.0.0.1:8001/mcp`
- **Genie Mode Status:** `http://127.0.0.1:8001/api/chat/status`

### 2. Frontend Web App (Port 3000)

```powershell
cd c:\Users\91971\Documents\TWIGGY\frontend
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:3000`. Configure `NEXT_PUBLIC_API_URL` in `frontend/.env.local` (defaults to `http://127.0.0.1:8001`; see [frontend/.env.example](frontend/.env.example)).

---

## Environment Configuration

Copy `.env.example` to `.env` (never commit real secrets):

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./twiggy.db` | SQLite locally or `postgresql+psycopg://...` in deployment |
| `JWT_SECRET` | Ephemeral CSPRNG in dev; **required** in prod | Shared JWT signing key for REST API and `/mcp` |
| `HIGH_VALUE_ORDER_THRESHOLD` | `2000.0` | Orders above ₹2,000 require extra confirmation |
| `ORDER_CONFIRMATION_TTL_MINUTES` | `5` | Expiry window for `preview_order` confirmations |
| `RATE_LIMIT_ENABLED` | `true` | Sliding-window rate limiting on auth/eval/chat routes |
| `LLM_PROVIDER` | `auto` | `auto`, `groq`, `gemini`, or `demo` |
| `GROQ_API_KEY` | Placeholder | Optional Groq tool-calling API key |
| `GEMINI_API_KEY` | Placeholder | Optional Gemini API key |
| `FRONTEND_URL` | `http://localhost:3000` | Allowed CORS origin(s) |

> **LLM Mode Transparency:** When neither `GROQ_API_KEY` nor `GEMINI_API_KEY` is configured, Genie runs in clearly labeled **Demo Mode (Deterministic)** using real MCP tools and backend guardrails — it never pretends an LLM is running.

---

## MCP Client Setup

1. Create a test token:
   ```powershell
   POST http://127.0.0.1:8001/api/eval/token
   {
     "diet": "veg",
     "allergens": ["peanuts"],
     "city": "Chennai",
     "budget": 500
   }
   ```
2. Connect MCP Inspector (`npx.cmd @modelcontextprotocol/inspector`):
   - **Transport:** Streamable HTTP (`stateless_http=True, json_response=True`)
   - **URL:** `http://127.0.0.1:8001/mcp`
   - **Header:** `Authorization: Bearer YOUR_TOKEN`

### Eight MCP Tools
1. `search_restaurants` (`city`, `cuisine?`, `is_veg?`, `is_jain_friendly?`, `min_rating?`, `max_price?`, `max_eta?`, `limit?`)
2. `get_menu` (`restaurant_id` — supports integer ID or `"R001"`)
3. `add_to_cart` (`dish_id` — supports integer ID or `"D0001"`, `quantity`)
4. `view_cart` *(no arguments)*
5. `preview_order` (`delivery_instructions?`) → returns single-use `confirmation_id`, `expires_at`, totals, ETA, `confirmation_required=true`, `high_value_confirmation_required`
6. `place_order` (`confirmation_id`) → atomic single-use consume & order creation
7. `track_order` (`order_id`)
8. `cancel_order` (`order_id`)

---

## Automated Testing & 40-Intent Evaluation

```powershell
cd c:\Users\91971\Documents\TWIGGY\backend

# Run full Pytest suite (Commerce API + MCP Server + Genie Agent + Guardrails)
.\.venv\Scripts\python.exe -m pytest -v

# Run reproducible evaluation against dataset/twiggy_genie_v1/intents.json
.\.venv\Scripts\python.exe -m evals.run_eval --limit 40
```

Evaluation outputs:
- `backend/evals/outputs/eval_results.json`
- `backend/evals/outputs/eval_report.md`

---

## Deployment

### Backend (Docker / Render / Railway / Fly.io)
- Dockerfile provided at [backend/Dockerfile](backend/Dockerfile).
- Set `ENVIRONMENT=production`, a strong random `JWT_SECRET`, `DATABASE_URL=postgresql+psycopg://...`, `FRONTEND_URL=https://your-frontend.example`, and optional `GROQ_API_KEY`.
- Install `psycopg[binary]` when using PostgreSQL.
- Run `init_db()` and `scripts/import_dataset.py` once during release.

### Frontend (Vercel / Netlify)
- Set root directory to `frontend/`.
- Configure `NEXT_PUBLIC_API_URL=https://your-backend.example`.
- Build command: `npm run build`. Start command: `npm run start`.
