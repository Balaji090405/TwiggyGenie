"use client";

import Link from "next/link";
import { useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { twiggyApi, setStoredToken } from "@/lib/api";
import type { BackendHealthState } from "@/lib/backendHealth";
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
  backendState?: BackendHealthState;
}

export function AuthPanel({
  onAuthenticated,
  onClose,
  externalError = null,
  backendState = "online",
}: AuthPanelProps) {
  const [mode, setMode] = useState<"login" | "signup">("signup");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [city, setCity] = useState<string>("Chennai");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState("500");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(externalError);

  const toggleAllergen = (value: string) => {
    setAllergens((prev) =>
      prev.includes(value) ? prev.filter((a) => a !== value) : [...prev, value],
    );
  };

  const isBackendReady = backendState === "online";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;
    if (!isBackendReady) {
      // Do not send duplicate/failing login or signup requests while Render is waking up; preserve input.
      setError(
        "The server is starting up. Your details are saved — please submit again once the status shows API Online.",
      );
      return;
    }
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

  const isWaitingMessage =
    typeof error === "string" && error.startsWith("The server is starting up.");
  const displayedError = isBackendReady && isWaitingMessage ? externalError : error || externalError;

  return (
    <div className="w-full max-w-md rounded-2xl border border-border bg-surface p-6 shadow-sm">
      <div className="flex items-center justify-between">
        <div className="flex gap-2 rounded-full bg-surface-muted p-1">
          <button
            type="button"
            disabled={loading}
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
            disabled={loading}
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
          <div className="relative mt-1">
            <input
              required
              type={showPassword ? "text" : "password"}
              autoComplete={mode === "signup" ? "new-password" : "current-password"}
              minLength={mode === "signup" ? 8 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === "signup" ? "Minimum 8 characters" : "Your password"}
              className="w-full rounded-xl border border-border bg-background px-3.5 py-2 pr-10 text-sm outline-none focus:border-brand"
            />
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              className="absolute inset-y-0 right-0 flex items-center px-3 text-muted transition hover:text-foreground focus:outline-none"
            >
              {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>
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

        {!isBackendReady && (
          <p
            role="status"
            aria-live="polite"
            className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
          >
            {backendState === "db_connecting"
              ? "Connecting to the database — almost ready…"
              : backendState === "unavailable"
                ? "Server is temporarily unavailable. Checking automatically every few seconds…"
                : "Server is waking up. You can fill in your details now — sign-in will be ready automatically."}
          </p>
        )}

        {displayedError && (
          <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {displayedError}
          </p>
        )}

        <button
          type="submit"
          disabled={loading}
          className="w-full rounded-xl bg-brand py-2.5 text-sm font-semibold text-white transition hover:bg-brand-hover focus:outline-none focus:ring-2 focus:ring-brand/40 disabled:opacity-60"
        >
          {loading
            ? "Please wait…"
            : !isBackendReady
              ? "Waiting for server…"
              : mode === "signup"
                ? "Create Twiggy account"
                : "Log in to Twiggy"}
        </button>
      </form>
    </div>
  );
}
