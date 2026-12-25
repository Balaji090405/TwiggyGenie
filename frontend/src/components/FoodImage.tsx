"use client";

import { useState } from "react";
import { UtensilsCrossed } from "lucide-react";

interface FoodImageProps {
  src: string | null | undefined;
  alt: string;
  className?: string;
  priority?: boolean;
  /** Optional culinary category label shown inside neutral placeholder. */
  category?: string;
  /** Compact mode for small cart/order thumbnails. */
  compact?: boolean;
}

const CATEGORY_TINTS: Record<string, string> = {
  "south indian": "from-amber-50 to-orange-50 text-amber-800 border-amber-100",
  "north indian": "from-orange-50 to-rose-50 text-orange-800 border-orange-100",
  biryani: "from-amber-50 to-yellow-50 text-amber-900 border-amber-100",
  chinese: "from-red-50 to-orange-50 text-red-800 border-red-100",
  "street food": "from-orange-50 to-amber-50 text-orange-900 border-orange-100",
  seafood: "from-sky-50 to-cyan-50 text-sky-900 border-sky-100",
  healthy: "from-emerald-50 to-lime-50 text-emerald-800 border-emerald-100",
  desserts: "from-pink-50 to-amber-50 text-rose-800 border-rose-100",
};

/**
 * Displays a verified dish/restaurant photograph or a tasteful neutral
 * placeholder when no verified matching photo exists yet. Never silently
 * substitutes an unrelated food image.
 */
export function FoodImage({
  src,
  alt,
  className = "h-full w-full object-cover",
  priority = false,
  category,
  compact = false,
}: FoodImageProps) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const [loadedSrc, setLoadedSrc] = useState<string | null>(null);

  const shouldShowPlaceholder = !src || failedSrc === src;
  const loaded = Boolean(src && loadedSrc === src);

  if (shouldShowPlaceholder) {
    const tintKey = (category || "").trim().toLowerCase();
    const tint =
      CATEGORY_TINTS[tintKey] ||
      "from-stone-100 to-amber-50/50 text-stone-600 border-stone-200/70";
    const shortName = alt.split(" — ")[0];

    return (
      <div
        role="img"
        aria-label={`${shortName} (photo coming soon)`}
        className={`flex h-full w-full flex-col items-center justify-center border bg-gradient-to-br p-3 text-center select-none ${tint}`}
      >
        <div
          className={`flex items-center justify-center rounded-2xl bg-white/80 shadow-xs ${
            compact ? "h-7 w-7" : "h-11 w-11"
          }`}
        >
          <UtensilsCrossed className={compact ? "h-3.5 w-3.5 opacity-75" : "h-5 w-5 opacity-75"} />
        </div>
        {!compact && (
          <>
            <span className="mt-2.5 line-clamp-1 max-w-[90%] text-xs font-semibold tracking-tight opacity-90">
              {shortName}
            </span>
            <span className="mt-0.5 text-[10px] font-medium uppercase tracking-wider opacity-60">
              {category ? `${category} · Photo pending` : "Photo pending"}
            </span>
          </>
        )}
      </div>
    );
  }

  return (
    <img
      src={src}
      alt={alt}
      loading={priority ? "eager" : "lazy"}
      decoding={priority ? "sync" : "async"}
      fetchPriority={priority ? "high" : "auto"}
      onLoad={() => setLoadedSrc(src)}
      onError={() => setFailedSrc(src)}
      className={`${className} transition-opacity duration-300 ${
        loaded ? "opacity-100" : "opacity-80"
      }`}
    />
  );
}
