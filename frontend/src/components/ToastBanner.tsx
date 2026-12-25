"use client";

import { CheckCircle2, AlertCircle, X } from "lucide-react";

interface ToastBannerProps {
  message: string;
  tone?: "success" | "error";
  onDismiss: () => void;
}

export function ToastBanner({
  message,
  tone = "success",
  onDismiss,
}: ToastBannerProps) {
  const isErr = tone === "error";
  return (
    <div
      role="status"
      className={`animate-fade-up fixed bottom-5 right-5 z-50 flex max-w-sm items-center gap-2.5 rounded-2xl border px-4 py-3 text-sm font-medium shadow-lg ${
        isErr
          ? "border-rose-200 bg-rose-50 text-rose-800"
          : "border-emerald-200 bg-zinc-900 text-white"
      }`}
    >
      {isErr ? (
        <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
      ) : (
        <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
      )}
      <span className="flex-1">{message}</span>
      <button
        type="button"
        onClick={onDismiss}
        aria-label="Dismiss notification"
        className="rounded-full p-0.5 opacity-70 hover:opacity-100"
      >
        <X className="h-4 w-4" />
      </button>
    </div>
  );
}
