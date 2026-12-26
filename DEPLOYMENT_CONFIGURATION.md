# Twiggy Genie — Deployment Configuration Guide
**Target Stack:** Vercel (Next.js frontend) + Render (FastAPI backend & MCP) + Render PostgreSQL  
**Status:** Prepared and verified locally. Nothing has been deployed.

---

## 1. Exact Root Directories

| Component | Repository Root Directory | Entry Point |
| --- | --- | --- |
| **Next.js Frontend** | `frontend` | `frontend/src/app/page.tsx` |
| **FastAPI Backend & MCP** | `backend` | `app.main:app` (`backend/app/main.py`) |
| **Dataset (committed)** | `dataset/twiggy_genie_v1` (`0.93 MB`, 8 files) | Auto-discovered by `backend/scripts/import_dataset.py` at `../dataset` |

> **Render dataset note:** When Render sets `rootDir: backend`, Render still clones the entire repository, so `PROJECT_ROOT / "dataset"` (`../dataset`) resolves directly to `dataset/twiggy_genie_v1/`. Make sure `dataset/` is committed to Git (it is **not** excluded by `.gitignore`).

---

## 2. Exact Render Backend Configuration (`render.yaml`)

- **Service Type:** Web Service (`runtime: python`)
- **Root Directory:** `backend`
- **Python Version:** `3.12.10` (`PYTHON_VERSION`)
- **Build Command:**
  ```bash
  pip install -r requirements.txt
  ```
- **Start Command:**
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port $PORT
  ```
- **Health Check Path:** `/health` (returns HTTP `200` with `status: "ok" | "degraded"`, `database.dialect`, and `database.status`)
- **MCP Endpoint:** `https://<your-render-service>.onrender.com/mcp` (exact path, Streamable HTTP, Bearer JWT required)
- **Database:** Render PostgreSQL (`name: twiggy-db`, `databaseName: twiggy`, `user: twiggy`)

### PostgreSQL Compatibility Fixes Applied
1. Added **`psycopg[binary]>=3.2,<4.0`** to `backend/requirements.txt` (previously missing — Render PostgreSQL would have failed on startup with `ModuleNotFoundError: No module named 'psycopg2'`).
2. Updated `_normalize_database_url()` in `backend/app/config.py` so both `postgres://` and `postgresql://` (Render's default connection string formats) normalize automatically to **`postgresql+psycopg://`**.
3. Guarded CORS in `backend/app/main.py` with `allow_credentials=("*" not in settings.allowed_origins)` so wildcard origins with credentials can never be enabled.
4. Hardened `.gitignore` with `*.db.bak*`, `*.db-shm`, and `*.db-wal` so local backup SQLite files (e.g. `backend/twiggy.db.bak_round2`) cannot be committed accidentally.

---

## 3. Exact Vercel Frontend Configuration

- **Framework Preset:** Next.js (`16.5.3` with Turbopack)
- **Root Directory:** `frontend`
- **Install Command:** `npm install`
- **Build Command:** `npm run build`
- **Output Directory:** `.next` (Vercel default for Next.js)
- **Node.js Version:** `20.x` (matches `@types/node: ^20`)
- **Image Assets Note:** All **45 verified dish JPEGs** and category/hero images live locally under `frontend/public/images/` (`60` files, **`25.58 MB`** total), alongside `frontend/public/images/dish-image-manifest.json` (`2.15 MB`, 3,000 records) and `frontend/public/images/restaurant-image-manifest.json` (`46.8 KB`, 120 records). `frontend/next.config.ts` sets `images: { unoptimized: true }`, so Vercel serves all images and manifests directly as static CDN assets with zero external image runtime dependencies and no image-optimization quota usage.

---

## 4. Exact Environment Variable Names (Verified from Source Code)

### Backend Environment Variables (Render Web Service)

| Exact Name | Required? | Purpose | Example / Value |
| --- | --- | --- | --- |
| `DATABASE_URL` | **Required** | SQLAlchemy DB connection string (`postgres://` and `postgresql://` auto-normalized to `postgresql+psycopg://`) | Linked from Render Postgres `twiggy-db` |
| `JWT_SECRET` | **Required** | HS256 JWT signing secret (app refuses to start in `production` if unset/placeholder) | Render `generateValue: true` (≥32 random chars) |
| `ENVIRONMENT` | **Required** | Enables strict production checks (e.g. mandatory `JWT_SECRET`) | `production` |
| `FRONTEND_URL` | **Required** | Comma-separated exact frontend origin(s) for CORS (no trailing slash, no `*`) | `https://your-app.vercel.app` |
| `PUBLIC_BASE_URL` | **Required (for MCP)** | Final HTTPS backend URL; its hostname is added to MCP `allowed_hosts` while keeping DNS-rebinding protection enabled | `https://twiggy-api.onrender.com` |
| `MCP_ALLOWED_HOSTS` | Optional | Extra comma-separated hostnames allowed by MCP DNS-rebinding protection (`RENDER_EXTERNAL_HOSTNAME` is also read automatically by Render) | `twiggy-api.onrender.com` |
| `PYTHON_VERSION` | Recommended | Pins Python runtime on Render | `3.12.10` |
| `GROQ_API_KEY` | Optional | Enables live Groq tool-calling LLM in Genie (without it, Genie runs transparently in `deterministic_demo` mode) | *(secret)* |
| `GEMINI_API_KEY` | Optional | Reserved for Gemini LLM provider configuration | *(secret)* |
| `LLM_PROVIDER` | Optional | `auto` \| `groq` \| `gemini` \| `demo` (default: `auto`) | `auto` |
| `GROQ_MODEL` | Optional | Groq model name (default: `llama-3.3-70b-versatile`) | `llama-3.3-70b-versatile` |
| `GEMINI_MODEL` | Optional | Gemini model name (default: `gemini-2.0-flash`) | `gemini-2.0-flash` |
| `OPENWEATHER_API_KEY` | Optional | Enables live weather inside `/api/recommendations` (reports `weather_status: "not_configured"` when unset) | *(secret)* |
| `JWT_ALGORITHM` | Optional | JWT signing algorithm (default: `HS256`) | `HS256` |
| `JWT_EXPIRE_MINUTES` | Optional | User JWT lifetime in minutes (default: `1440`) | `1440` |
| `EVAL_TOKEN_EXPIRE_MINUTES` | Optional | Eval token lifetime in minutes (default: `120`) | `120` |
| `DELIVERY_FEE` | Optional | Server-side flat delivery fee in INR (default: `30.0`) | `30.0` |
| `ORDER_CONFIRMATION_TTL_MINUTES` | Optional | Single-use confirmation token TTL in minutes (default: `5`) | `5` |
| `HIGH_VALUE_ORDER_THRESHOLD` | Optional | Extra-confirmation threshold in INR (default: `2000.0`) | `2000.0` |
| `RATE_LIMIT_ENABLED` | Optional | Enable sliding-window rate limiter (default: `true`) | `true` |
| `ORDER_SIMULATOR_ENABLED` | Optional | Enable background order lifecycle simulator (default: `true`) | `true` |
| `ORDER_LIFECYCLE_INTERVAL_SECONDS` | Optional | Seconds between order status advances (default: `30.0`) | `30.0` |
| `GOOGLE_CLIENT_ID` | Optional | Google OAuth 2.0 Web Client ID (enables Continue with Google) | *(client id)* |
| `GOOGLE_CLIENT_SECRET` | Optional | Google OAuth 2.0 Client Secret (backend only, never `NEXT_PUBLIC_*`) | *(secret)* |
| `GOOGLE_REDIRECT_URI` | Optional | Exact Google callback URL (allow-listed server-side) | `https://twiggy-api.onrender.com/api/auth/oauth/google/callback` |
| `MICROSOFT_CLIENT_ID` | Optional | Microsoft Entra ID Application (client) ID | *(client id)* |
| `MICROSOFT_CLIENT_SECRET` | Optional | Microsoft Entra ID Client Secret (backend only) | *(secret)* |
| `MICROSOFT_TENANT_ID` | Optional | Entra tenant (`common` for personal + org accounts) | `common` |
| `MICROSOFT_REDIRECT_URI` | Optional | Exact Microsoft callback URL (allow-listed server-side) | `https://twiggy-api.onrender.com/api/auth/oauth/microsoft/callback` |
| `SMTP_HOST` | Optional | SMTP server for password-reset emails (e.g. `smtp.gmail.com`) | `smtp.example.com` |
| `SMTP_PORT` | Optional | SMTP port (`587` STARTTLS or `465` SSL) | `587` |
| `SMTP_USERNAME` | Optional | SMTP account username | *(secret)* |
| `SMTP_PASSWORD` | Optional | SMTP app password / API key (backend only) | *(secret)* |
| `EMAIL_FROM` | Optional | Verified sender address for password-reset emails | `no-reply@your-domain.com` |
| `PASSWORD_RESET_TTL_MINUTES` | Optional | Single-use reset token lifetime in minutes (clamped to `15–30`, default `20`) | `20` |

> **OAuth & Password Reset Setup:** See [docs/OAUTH_AND_PASSWORD_RESET_SETUP.md](docs/OAUTH_AND_PASSWORD_RESET_SETUP.md) for Google Cloud Console, Microsoft Entra ID, and SMTP setup steps. All new auth tables (`oauth_accounts`, `password_reset_tokens`, `user_security_states`) are created non-destructively via `Base.metadata.create_all()`. Password resets immediately revoke older JWT sessions on both REST endpoints and `/mcp`.

*(Render automatically injects `PORT` and `RENDER_EXTERNAL_HOSTNAME`.)*

### Frontend Environment Variables (Vercel Project)

| Exact Name | Required? | Purpose | Example / Value |
| --- | --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | **Required** | Public HTTPS base URL of the deployed Render FastAPI backend (used in `frontend/src/lib/api.ts`; falls back to `http://127.0.0.1:8001` only in local dev if unset) | `https://twiggy-api.onrender.com` |

> **Important:** `NEXT_PUBLIC_API_URL` must **not** have a trailing slash and must be set **before** running the Vercel production build so Next.js embeds it in the client bundle. Never place secrets in any `NEXT_PUBLIC_*` variable.

---

## 5. Safe Production Database Initialization & One-Time Dataset Import

1. **Schema creation (automatic & non-destructive):** On startup, `lifespan()` in `backend/app/main.py` runs `init_db()` (`Base.metadata.create_all()`), creating all 12 tables if missing without dropping or modifying existing tables/data.
2. **Idempotent dataset import (run once from Render Shell inside `backend/`):**
   ```bash
   python scripts/validate_dataset.py
   python scripts/import_dataset.py --dry-run
   python scripts/import_dataset.py
   ```
   - Imports the exact **120 restaurants** and **3,000 dishes** using upsert semantics keyed on `external_id` (`R001`–`R120`, `D0001`–`D3000`).
   - Verified locally to be completely idempotent: re-running creates `0` duplicates (`restaurants_created: 0`, `dishes_created: 0`).
   - Never runs destructive reset/drop operations.

---

## 6. Post-Deploy Verification Checklist (Run After You Deploy)

1. `GET https://<render-url>/health` → `200`, `database.dialect: "postgresql"`, `database.status: "connected"`.
2. `POST https://<render-url>/api/eval/token` → returns `{ "token": "..." }`.
3. `GET https://<render-url>/api/restaurants?city=Chennai` with Bearer token → `20` Chennai restaurants.
4. `POST https://<render-url>/mcp` without Bearer token → `401`; with Bearer token (`tools/list`) → `8` tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`).
5. Open `https://<vercel-url>/`, verify login, Discover images (`45/45` dish photos), Genie chat, Group Ordering, and Orders.

---

## 7. Remaining Blockers / Notes

1. **External accounts required:** Actual deployment requires pushing to your GitHub repository and connecting your Render and Vercel accounts (not executed in this step).
2. **Local venv note:** `psycopg[binary]>=3.2,<4.0` is now added to `backend/requirements.txt` so Render installs it cleanly; it was not installed into the local Windows SQLite `.venv`.
3. **Optional keys:** `GROQ_API_KEY` (live LLM) and `OPENWEATHER_API_KEY` (live weather) are optional; without them, Genie runs honestly in `deterministic_demo` mode and recommendations report `weather_status: "not_configured"`.
4. **Render Free Tier cold starts & ephemeral disk:** Free PostgreSQL works well for evaluation; Free web services spin down when idle (first request may take ~30–60s). Use PostgreSQL (`DATABASE_URL`), never SQLite, on Render.
5. **Pre-existing non-blocking frontend warning:** `FoodImage.tsx` emits one ESLint `@next/next/no-img-element` warning (does not affect build or runtime).
