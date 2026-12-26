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
| `DATABASE_URL` | `sqlite:///./twiggy.db` | SQLite locally or `postgresql+psycopg://...` in deployment (Neon / Render Postgres) |
| `AUTO_IMPORT_DATASET` | `true` | Safely seeds `dataset/twiggy_genie_v1/` on startup **only** when restaurants or dishes are empty |
| `JWT_SECRET` | Ephemeral CSPRNG in dev; **required** in prod | Shared JWT signing key for REST API and `/mcp` |
| `HIGH_VALUE_ORDER_THRESHOLD` | `2000.0` | Orders above ₹2,000 require extra confirmation |
| `ORDER_CONFIRMATION_TTL_MINUTES` | `5` | Expiry window for `preview_order` confirmations |
| `RATE_LIMIT_ENABLED` | `true` | Sliding-window rate limiting on auth/eval/chat routes |
| `LLM_PROVIDER` | `auto` | `auto`, `groq`, `gemini`, or `demo` |
| `GROQ_API_KEY` | Placeholder | Optional Groq tool-calling API key |
| `GEMINI_API_KEY` | Placeholder | Optional Gemini API key |
| `FRONTEND_URL` | `http://localhost:3000` | Allowed CORS origin(s) |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `GOOGLE_REDIRECT_URI` | Placeholder | Optional Google OAuth 2.0 / OIDC login & signup |
| `MICROSOFT_CLIENT_ID` / `MICROSOFT_CLIENT_SECRET` / `MICROSOFT_TENANT_ID` / `MICROSOFT_REDIRECT_URI` | Placeholder | Optional Microsoft Entra ID OAuth 2.0 / OIDC login & signup (`common` supports personal + org) |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` / `EMAIL_FROM` | Placeholder | Optional SMTP delivery for Forgot / Reset Password emails |
| `PASSWORD_RESET_TTL_MINUTES` | `20` | Expiry window for single-use password reset links (clamped to `15–30`) |

### OAuth & Password Reset Setup

Twiggy supports email/password authentication alongside optional **Google OAuth 2.0**, **Microsoft Entra ID OAuth 2.0**, and **SMTP-backed Forgot / Reset Password** flows:
- **Callback URLs (local dev):**
  - `http://127.0.0.1:8001/api/auth/oauth/google/callback`
  - `http://127.0.0.1:8001/api/auth/oauth/microsoft/callback`
- **Callback URLs (production):**
  - `https://<your-backend>.onrender.com/api/auth/oauth/google/callback`
  - `https://<your-backend>.onrender.com/api/auth/oauth/microsoft/callback`
- Password resets use CSPRNG single-use SHA-256 hashed tokens (`password_reset_tokens`) and bump `user_security_states.token_version` to immediately revoke prior JWT sessions across both the REST API and `/mcp`.
- See [docs/OAUTH_AND_PASSWORD_RESET_SETUP.md](docs/OAUTH_AND_PASSWORD_RESET_SETUP.md) for full Google Cloud Console, Microsoft Entra ID, and SMTP provider setup instructions.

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

### Live Production Endpoints
- **GitHub Repository:** https://github.com/Balaji090405/TwiggyGenie
- **Backend API (Render):** https://twiggy-api-wlha.onrender.com
- **API Docs (Swagger):** https://twiggy-api-wlha.onrender.com/docs
- **MCP Endpoint (Streamable HTTP):** `https://twiggy-api-wlha.onrender.com/mcp` *(requires `Authorization: Bearer <JWT>`)*
- **Health Check:** https://twiggy-api-wlha.onrender.com/health

### Backend (Render + Neon PostgreSQL)
- Configured via [render.yaml](render.yaml) (`rootDir: backend`, `buildCommand: pip install -r requirements.txt`, `startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
- Dockerfile also provided at [backend/Dockerfile](backend/Dockerfile).
- Required Render env vars (never commit values): `ENVIRONMENT=production`, `DATABASE_URL` (Neon PostgreSQL URL — `postgres://` and `postgresql://` auto-normalize to `postgresql+psycopg://`), strong random `JWT_SECRET`, `FRONTEND_URL` (exact Vercel origin), `PUBLIC_BASE_URL=https://twiggy-api-wlha.onrender.com`.
- On startup, `init_db()` creates missing tables non-destructively and `ensure_dataset_seeded_if_empty()` idempotently imports the 120 restaurants and 3,000 dishes **only if** the database is empty (no Render Shell required).

### Frontend (Vercel)
- Connect `Balaji090405/TwiggyGenie` (`main` branch).
- Set **Root Directory** to `frontend`.
- Set `NEXT_PUBLIC_API_URL=https://twiggy-api-wlha.onrender.com` (no trailing slash).
- Build command: `npm run build`. Start command: `npm run start`.
