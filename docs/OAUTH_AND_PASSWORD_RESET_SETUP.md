# Twiggy Genie — Google OAuth, Microsoft OAuth & Password Reset Setup

> **Security notice:** Never commit real credentials or put secrets in `NEXT_PUBLIC_*` variables. Set all private credentials inside Render Environment Variables.

## 1. Google Cloud Console Setup (OAuth 2.0 / OIDC)

1. Open [Google Cloud Console](https://console.cloud.google.com/) → **APIs & Services → OAuth consent screen**.
   - Select **External**, fill App Name (`Twiggy Genie`), support email, and developer contact email.
   - Add scopes: `openid`, `email`, `profile`.
   - Add test users while in Testing mode (or publish once ready).
2. Go to **Credentials → Create Credentials → OAuth client ID → Web application**.
3. Configure:
   - **Authorized JavaScript origins:**
     - `http://localhost:3000`
     - `https://<your-vercel-domain>.vercel.app`
   - **Authorized redirect URIs:**
     - `http://127.0.0.1:8001/api/auth/oauth/google/callback` *(local dev)*
     - `https://<your-render-backend>.onrender.com/api/auth/oauth/google/callback` *(production)*
4. Copy **Client ID** and **Client Secret** into Render env vars:
   - `GOOGLE_CLIENT_ID`
   - `GOOGLE_CLIENT_SECRET`
   - `GOOGLE_REDIRECT_URI=https://<your-render-backend>.onrender.com/api/auth/oauth/google/callback`

*(Note: Our backend uses the Authorization Code + PKCE + `state` + `nonce` flow and verifies the RS256 ID token against Google's JWKS. `NEXT_PUBLIC_GOOGLE_CLIENT_ID` is optional and only needed if you later add a client-side One Tap button.)*

---

## 2. Microsoft Entra ID Setup (Personal + Organizational Accounts)

1. Open [Microsoft Entra admin center](https://entra.microsoft.com/) → **Identity → Applications → App registrations → New registration**.
2. Set:
   - **Name:** `Twiggy Genie`
   - **Supported account types:** *Accounts in any organizational directory (Any Microsoft Entra ID tenant – Multitenant) and personal Microsoft accounts (e.g. Skype, Xbox)* → matches `MICROSOFT_TENANT_ID=common`.
   - **Redirect URI (Web):**
     - `http://127.0.0.1:8001/api/auth/oauth/microsoft/callback` *(local dev)*
     - `https://<your-render-backend>.onrender.com/api/auth/oauth/microsoft/callback` *(production)*
3. Copy **Application (client) ID** → `MICROSOFT_CLIENT_ID`.
4. Go to **Certificates & secrets → New client secret** → copy the **Value** immediately → `MICROSOFT_CLIENT_SECRET`.
5. Under **API permissions**, ensure delegated permissions include `openid`, `email`, `profile`, and `User.Read`.
6. Set in Render:
   - `MICROSOFT_CLIENT_ID`
   - `MICROSOFT_CLIENT_SECRET`
   - `MICROSOFT_TENANT_ID=common`
   - `MICROSOFT_REDIRECT_URI=https://<your-render-backend>.onrender.com/api/auth/oauth/microsoft/callback`

---

## 3. SMTP Email Delivery Setup (Forgot / Reset Password)

Set these variables in **Render** (never in Vercel):
- `SMTP_HOST` (e.g. `smtp.gmail.com`, `smtp.resend.com`, `smtp-relay.brevo.com`, or `email-smtp.<region>.amazonaws.com`)
- `SMTP_PORT` (`587` for STARTTLS, `465` for SSL)
- `SMTP_USERNAME`
- `SMTP_PASSWORD` *(use an App Password or SMTP API key, never your primary login password)*
- `EMAIL_FROM` (e.g. `no-reply@your-domain.com` — must be verified with your SMTP provider)
- `PASSWORD_RESET_TTL_MINUTES` (`20`, clamped safely to `15–30` minutes)

If SMTP env vars are unset, `email_service.py` logs a warning (never logs the token), refuses to pretend an email was sent, and the API still returns the generic anti-enumeration message.

---

## 4. Environment Variable Reference

### Render (Backend Web Service — `rootDir: backend`)
- Existing required: `DATABASE_URL` (Neon PostgreSQL URL — `postgres://` and `postgresql://` auto-normalize to `postgresql+psycopg://`), `JWT_SECRET`, `ENVIRONMENT=production`, `FRONTEND_URL=https://<your-vercel-domain>.vercel.app`, `PUBLIC_BASE_URL=https://<your-render-backend>.onrender.com`
- Google: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`
- Microsoft: `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, `MICROSOFT_TENANT_ID=common`, `MICROSOFT_REDIRECT_URI`
- SMTP: `SMTP_HOST`, `SMTP_PORT=587`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `EMAIL_FROM`, `PASSWORD_RESET_TTL_MINUTES=20`

### Vercel (Frontend — `rootDir: frontend`)
- `NEXT_PUBLIC_API_URL=https://<your-render-backend>.onrender.com` *(no trailing slash)*
- `NEXT_PUBLIC_GOOGLE_CLIENT_ID` *(optional)*

---

## 5. Neon PostgreSQL Schema Safety & Deployment Steps

1. **No destructive migrations:** `oauth_accounts`, `password_reset_tokens`, and `user_security_states` are **new** tables created automatically via `Base.metadata.create_all()` on FastAPI startup (`lifespan()`). Existing `users`, `user_profiles`, `restaurants`, `dishes`, `carts`, and `orders` rows in Neon remain completely untouched.
   - `user_security_states.token_version` allows immediate session revocation across both REST API and `/mcp` after a password reset without requiring an `ALTER TABLE` on `users`.
   - Microsoft Entra tokens are verified with nOAuth protection (`email_verified` / `xms_edov` checks) so unverified email claims cannot link to or take over existing accounts.
2. **Deploy Backend (Render):** Push changes to GitHub → Render installs `requirements.txt` (now includes `PyJWT[crypto]`, `httpx`, `psycopg[binary]`) → starts `uvicorn app.main:app --host 0.0.0.0 --port $PORT` → add the Google, Microsoft, and SMTP env vars in Render dashboard.
3. **Deploy Frontend (Vercel):** Ensure `NEXT_PUBLIC_API_URL` is set → Vercel deploys `frontend/` including `/`, `/forgot-password`, and `/reset-password`.
4. **Verify live:**
   - `GET https://<render-url>/api/auth/providers` → confirm `google: true`, `microsoft: true`, `email_reset: true`.
   - Test Google & Microsoft buttons from both Sign Up and Log In.
   - Test `Forgot password?` → email delivery → `/reset-password?token=...` → login with new password.
