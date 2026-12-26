"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { twiggyApi, setStoredToken } from "@/lib/api";
import {
  ALLERGEN_OPTIONS,
  CITIES,
  type DietType,
  type User,
} from "@/lib/types";

interface AuthPanelProps {
  onAuthenticated: (user: User) => void;
  onClose?: () => void;
  externalError?: string | null;
}

function GoogleIcon() {
  return (
    <svg className="h-4 w-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.49 12.27c0-.79-.07-1.54-.19-2.27H12v4.51h6.47c-.29 1.48-1.14 2.73-2.4 3.58v3h3.86c2.26-2.09 3.56-5.17 3.56-8.82z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.86-3c-1.08.72-2.45 1.16-4.07 1.16-3.13 0-5.78-2.11-6.73-4.96H1.29v3.09C3.26 21.3 7.31 24 12 24z"
      />
      <path
        fill="#FBBC05"
        d="M5.27 14.29A7.18 7.18 0 0 1 4.9 12c0-.79.14-1.56.37-2.29V6.62H1.29A11.97 11.97 0 0 0 0 12c0 1.92.46 3.74 1.29 5.38l3.98-3.09z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.98 3.09c.95-2.85 3.6-4.96 6.73-4.96z"
      />
    </svg>
  );
}

function MicrosoftIcon() {
  return (
    <svg className="h-4 w-4 shrink-0" viewBox="0 0 21 21" aria-hidden="true">
      <rect x="1" y="1" width="9" height="9" fill="#F25022" />
      <rect x="11" y="1" width="9" height="9" fill="#7FBA00" />
      <rect x="1" y="11" width="9" height="9" fill="#00A4EF" />
      <rect x="11" y="11" width="9" height="9" fill="#FFB900" />
    </svg>
  );
}

export function AuthPanel({
  onAuthenticated,
  onClose,
  externalError = null,
}: AuthPanelProps) {
  const [mode, setMode] = useState<"login" | "signup">("signup");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState<string>("Chennai");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState("500");
  const [loading, setLoading] = useState(false);
  const [oauthBusy, setOauthBusy] = useState<"google" | "microsoft" | null>(null);
  const [error, setError] = useState<string | null>(externalError);
  const [providers, setProviders] = useState<{ google: boolean; microsoft: boolean } | null>(null);

  useEffect(() => {
    let cancelled = false;
    twiggyApi
      .authProviders()
      .then((res) => {
        if (!cancelled) setProviders({ google: res.google, microsoft: res.microsoft });
      })
      .catch(() => {
        if (!cancelled) setProviders({ google: false, microsoft: false });
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const toggleAllergen = (value: string) => {
    setAllergens((prev) =>
      prev.includes(value) ? prev.filter((a) => a !== value) : [...prev, value],
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading || oauthBusy) return;
    setError(null);
    setLoading(true);
    try {
      const resp =
        mode === "signup"
          ? await twiggyApi.signup({
              name,
              email,
              password,
              city,
              address,
              diet,
              allergens,
              default_budget: budget ? Number(budget) : null,
            })
          : await twiggyApi.login({ email, password });
      setStoredToken(resp.token);
      onAuthenticated(resp.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleOAuth = (provider: "google" | "microsoft") => {
    if (loading || oauthBusy) return;
    setError(null);
    const isConfigured = providers?.[provider];
    if (isConfigured === false) {
      const label = provider === "google" ? "Google" : "Microsoft";
      setError(
        `${label} sign-in is not currently available. Please continue with email and password, or try again later.`,
      );
      return;
    }
    setOauthBusy(provider);
    window.location.assign(twiggyApi.oauthStartUrl(provider));
  };

  const displayedError = error || externalError;
  const busy = loading || oauthBusy !== null;

  return (
    <div className="w-full max-w-md rounded-2xl border border-border bg-surface p-6 shadow-sm">
      <div className="flex items-center justify-between">
        <div className="flex gap-2 rounded-full bg-surface-muted p-1">
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setMode("signup");
              setError(null);
            }}
            className={`rounded-full px-4 py-1.5 text-sm font-medium transition ${
              mode === "signup"
                ? "bg-surface text-foreground shadow-sm"
                : "text-muted hover:text-foreground"
            }`}
          >
            Sign up
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`rounded-full px-4 py-1.5 text-sm font-medium transition ${
              mode === "login"
                ? "bg-surface text-foreground shadow-sm"
                : "text-muted hover:text-foreground"
            }`}
          >
            Log in
          </button>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="text-sm text-muted hover:text-foreground"
            aria-label="Close authentication panel"
          >
            ✕
          </button>
        )}
      </div>

      <form onSubmit={handleSubmit} className="mt-5 space-y-4">
        {mode === "signup" && (
          <div>
            <label className="block text-xs font-medium text-muted">Full name</label>
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Asha Raman"
              className="mt-1 w-full rounded-xl border border-border bg-background px-3.5 py-2 text-sm outline-none focus:border-brand"
            />
          </div>
        )}

        <div>
          <label className="block text-xs font-medium text-muted">Email</label>
          <input
            required
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="asha@example.com"
            className="mt-1 w-full rounded-xl border border-border bg-background px-3.5 py-2 text-sm outline-none focus:border-brand"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-muted">Password</label>
          <input
            required
            type="password"
            autoComplete={mode === "signup" ? "new-password" : "current-password"}
            minLength={mode === "signup" ? 8 : 1}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={mode === "signup" ? "Minimum 8 characters" : "Your password"}
            className="mt-1 w-full rounded-xl border border-border bg-background px-3.5 py-2 text-sm outline-none focus:border-brand"
          />
          {mode === "login" && (
            <div className="mt-1.5 flex justify-end">
              <Link
                href="/forgot-password"
                className="rounded text-xs font-semibold text-brand transition hover:text-brand-hover hover:underline focus:outline-none focus:underline"
              >
                Forgot password?
              </Link>
            </div>
          )}
        </div>

        {mode === "signup" && (
          <>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-muted">City</label>
                <select
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-border bg-background px-3 py-2 text-sm outline-none focus:border-brand"
                >
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-muted">Diet</label>
                <select
                  value={diet}
                  onChange={(e) => setDiet(e.target.value as DietType)}
                  className="mt-1 w-full rounded-xl border border-border bg-background px-3 py-2 text-sm outline-none focus:border-brand"
                >
                  <option value="veg">Vegetarian</option>
                  <option value="jain">Jain</option>
                  <option value="eggetarian">Eggetarian</option>
                  <option value="nonveg">Non-Vegetarian</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-muted">Address</label>
                <input
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="Optional delivery address"
                  className="mt-1 w-full rounded-xl border border-border bg-background px-3.5 py-2 text-sm outline-none focus:border-brand"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-muted">
                  Default budget (₹)
                </label>
                <input
                  type="number"
                  min={0}
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-border bg-background px-3.5 py-2 text-sm outline-none focus:border-brand"
                />
              </div>
            </div>

            <div>
              <span className="block text-xs font-medium text-muted">
                Allergens to block
              </span>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {ALLERGEN_OPTIONS.map((opt) => {
                  const active = allergens.includes(opt.value);
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => toggleAllergen(opt.value)}
                      className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                        active
                          ? "border-brand bg-brand-soft text-brand"
                          : "border-border bg-background text-muted hover:text-foreground"
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            </div>
          </>
        )}

        {displayedError && (
          <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {displayedError}
          </p>
        )}

        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-xl bg-brand py-2.5 text-sm font-semibold text-white transition hover:bg-brand-hover focus:outline-none focus:ring-2 focus:ring-brand/40 disabled:opacity-60"
        >
          {loading
            ? "Please wait…"
            : mode === "signup"
              ? "Create Twiggy account"
              : "Log in to Twiggy"}
        </button>
      </form>

      {/* Subtle Divider */}
      <div className="my-5 flex items-center gap-3">
        <span className="h-px flex-1 bg-border" />
        <span className="text-[10px] font-semibold tracking-wider text-muted uppercase">
          or continue with email
        </span>
        <span className="h-px flex-1 bg-border" />
      </div>

      {/* Official OAuth Provider Buttons */}
      <div className="space-y-2.5">
        <p className="text-center text-xs font-semibold text-muted">Continue with</p>
        <button
          type="button"
          disabled={busy}
          onClick={() => handleOAuth("google")}
          className="flex w-full items-center justify-center gap-2.5 rounded-xl border border-border bg-surface px-4 py-2.5 text-sm font-semibold text-foreground shadow-xs transition hover:bg-surface-muted focus:outline-none focus:ring-2 focus:ring-brand/30 disabled:opacity-60"
        >
          <GoogleIcon />
          {oauthBusy === "google" ? "Redirecting to Google…" : "Continue with Google"}
        </button>

        <button
          type="button"
          disabled={busy}
          onClick={() => handleOAuth("microsoft")}
          className="flex w-full items-center justify-center gap-2.5 rounded-xl border border-border bg-surface px-4 py-2.5 text-sm font-semibold text-foreground shadow-xs transition hover:bg-surface-muted focus:outline-none focus:ring-2 focus:ring-brand/30 disabled:opacity-60"
        >
          <MicrosoftIcon />
          {oauthBusy === "microsoft"
            ? "Redirecting to Microsoft…"
            : "Continue with Microsoft"}
        </button>
      </div>
    </div>
  );
}
