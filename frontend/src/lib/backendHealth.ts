/**
 * Pure, testable state machine and backoff scheduler for automatic
 * Render backend wake-up and recovery.
 */

export type BackendHealthState =
  | "connecting"
  | "waking"
  | "db_connecting"
  | "online"
  | "unavailable";

export const BACKOFF_STEPS_MS: readonly number[] = [2000, 4000, 8000, 15000];
export const STEADY_RETRY_MIN_MS = 20_000;
export const STEADY_RETRY_MAX_MS = 30_000;
export const HEALTHY_MONITOR_INTERVAL_MS = 60_000;

export const BACKEND_STATE_LABELS: Record<BackendHealthState, string> = {
  connecting: "Connecting to Twiggy Genie...",
  waking: "Waking up the server...",
  db_connecting: "Connecting to database...",
  online: "API Online",
  unavailable: "Temporarily unavailable",
};

/**
 * Compute the next retry delay (ms) with jitter:
 * attemptIndex 0 -> ~2s, 1 -> ~4s, 2 -> ~8s, 3 -> ~15s, >=4 -> 20s..30s.
 * Never stops retrying (no retry cap) while the backend is unavailable.
 */
export function getNextRetryDelayMs(
  failedAttempts: number,
  randomFn: () => number = Math.random,
): number {
  const idx = Math.max(0, failedAttempts - 1);
  if (idx < BACKOFF_STEPS_MS.length) {
    const base = BACKOFF_STEPS_MS[idx];
    // Small ±15% jitter avoids synchronized bursts from multiple tabs/users.
    const jitter = (randomFn() * 0.3 - 0.15) * base;
    return Math.round(Math.max(500, base + jitter));
  }
  const span = STEADY_RETRY_MAX_MS - STEADY_RETRY_MIN_MS;
  return Math.round(STEADY_RETRY_MIN_MS + randomFn() * span);
}

/**
 * Derive the UI health state after a failed health attempt.
 * - First 1-2 failures (e.g. cold-start 502/503/504/timeout) -> "waking"
 * - Sustained failures (>=3) -> "unavailable" (still keeps retrying automatically)
 */
export function classifyFailureState(failedAttempts: number): BackendHealthState {
  return failedAttempts >= 3 ? "unavailable" : "waking";
}

/**
 * Evaluate a `/health` payload cleanly.
 */
export function classifyHealthResponse(payload: {
  status?: string;
  database?: { status?: string };
}): BackendHealthState {
  const dbStatus = payload.database?.status?.toLowerCase();
  if (payload.status === "ok" && dbStatus === "connected") {
    return "online";
  }
  return "db_connecting";
}
