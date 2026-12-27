"use client";

import { useEffect, useRef, useState } from "react";
import { twiggyApi } from "./api";
import {
  HEALTHY_MONITOR_INTERVAL_MS,
  classifyFailureState,
  classifyHealthResponse,
  getNextRetryDelayMs,
  type BackendHealthState,
} from "./backendHealth";

interface UseBackendHealthOptions {
  /** Fired each time the backend transitions into the "online" state. */
  onOnline?: (recoveredFromOutage: boolean) => void;
}

/**
 * Continuously monitors the Render backend with:
 * - Immediate check on mount
 * - Exponential backoff with jitter (2s -> 4s -> 8s -> 15s -> 20-30s indefinitely)
 * - Single-flight guard (never sends duplicate overlapping health probes)
 * - Automatic periodic monitoring once online (every 60s while tab is visible)
 * - Visibility pause/resume and full cleanup on unmount
 */
export function useBackendHealth({ onOnline }: UseBackendHealthOptions = {}) {
  const [state, setState] = useState<BackendHealthState>("connecting");
  const [statusDetail, setStatusDetail] = useState<string | null>(null);
  const [failedAttempts, setFailedAttempts] = useState(0);

  const onOnlineRef = useRef(onOnline);
  useEffect(() => {
    onOnlineRef.current = onOnline;
  }, [onOnline]);

  useEffect(() => {
    let cancelled = false;
    let inFlight = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let wakingHintTimer: ReturnType<typeof setTimeout> | null = null;
    let consecutiveFailures = 0;
    let hadConnectedOnce = false;
    let wasOnline = false;

    const clearTimers = () => {
      if (timer) {
        clearTimeout(timer);
        timer = null;
      }
      if (wakingHintTimer) {
        clearTimeout(wakingHintTimer);
        wakingHintTimer = null;
      }
    };

    const scheduleNext = (delayMs: number) => {
      if (cancelled) return;
      if (timer) clearTimeout(timer);
      timer = setTimeout(() => {
        if (typeof document !== "undefined" && document.visibilityState === "hidden") {
          // Pause active polling while tab is hidden; visibilitychange triggers immediate check.
          return;
        }
        void runProbe();
      }, delayMs);
    };

    const runProbe = async () => {
      if (cancelled || inFlight) return;
      inFlight = true;

      if (!wasOnline && consecutiveFailures === 0) {
        wakingHintTimer = setTimeout(() => {
          if (!cancelled && !wasOnline) {
            setState("waking");
          }
        }, 3000);
      }

      try {
        // maxRetries=0 so this monitor owns the exact 2s->4s->8s->15s->20-30s backoff.
        const health = await twiggyApi.health(0);
        if (cancelled) return;
        const nextState = classifyHealthResponse(health);

        if (nextState === "online") {
          const recovered = hadConnectedOnce && !wasOnline;
          const justConnected = !wasOnline;
          consecutiveFailures = 0;
          hadConnectedOnce = true;
          wasOnline = true;
          setFailedAttempts(0);
          setState("online");
          setStatusDetail(null);
          if (justConnected) {
            onOnlineRef.current?.(recovered);
          }
          scheduleNext(HEALTHY_MONITOR_INTERVAL_MS);
        } else {
          // Server is reachable, but Neon PostgreSQL is still connecting / degraded.
          consecutiveFailures += 1;
          wasOnline = false;
          setFailedAttempts(consecutiveFailures);
          setState("db_connecting");
          setStatusDetail("Backend responded, waiting for database connection...");
          scheduleNext(getNextRetryDelayMs(consecutiveFailures));
        }
      } catch (err) {
        if (cancelled) return;
        consecutiveFailures += 1;
        wasOnline = false;
        setFailedAttempts(consecutiveFailures);
        const failureState = classifyFailureState(consecutiveFailures);
        setState(failureState);
        setStatusDetail(
          err instanceof Error
            ? err.message
            : "Backend is temporarily unavailable. Retrying automatically...",
        );
        scheduleNext(getNextRetryDelayMs(consecutiveFailures));
      } finally {
        if (wakingHintTimer) {
          clearTimeout(wakingHintTimer);
          wakingHintTimer = null;
        }
        inFlight = false;
      }
    };

    const handleVisibilityChange = () => {
      if (cancelled || document.visibilityState !== "visible") return;
      if (!inFlight) {
        if (timer) {
          clearTimeout(timer);
          timer = null;
        }
        void runProbe();
      }
    };

    void runProbe();
    if (typeof document !== "undefined") {
      document.addEventListener("visibilitychange", handleVisibilityChange);
    }

    return () => {
      cancelled = true;
      clearTimers();
      if (typeof document !== "undefined") {
        document.removeEventListener("visibilitychange", handleVisibilityChange);
      }
    };
  }, []);

  return { state, statusDetail, failedAttempts };
}
