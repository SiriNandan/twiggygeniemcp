"use client";

import React from "react";
import { Flame } from "lucide-react";

/**
 * Indian FSSAI-inspired food safety symbols (Pure Veg green dot, Egg ochre dot,
 * Non-Veg terracotta triangle, plus Jain leaf star).
 */
export function VegMark({
  vegType,
  jainFriendly,
  showLabel = false,
}: {
  vegType: string;
  jainFriendly?: boolean;
  showLabel?: boolean;
}) {
  const norm = (vegType || "veg").toLowerCase();

  if (norm === "veg") {
    return (
      <span className="inline-flex items-center gap-1.5">
        <span
          aria-label={jainFriendly ? "Vegetarian, Jain-friendly" : "Pure Vegetarian"}
          title={jainFriendly ? "Vegetarian · Jain-friendly" : "Pure Vegetarian"}
          className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[3px] border-[1.5px] border-curry bg-cream"
        >
          <span className="h-2 w-2 rounded-full bg-curry" />
        </span>
        {showLabel && (
          <span className="text-xs font-semibold text-curry">Pure Veg</span>
        )}
        {jainFriendly && (
          <span className="inline-flex items-center rounded-full border border-curry/30 bg-curry/10 px-1.5 py-0.5 text-[10px] font-bold tracking-wide text-curry">
            Jain
          </span>
        )}
      </span>
    );
  }

  if (norm === "egg" || norm === "eggetarian") {
    return (
      <span className="inline-flex items-center gap-1.5">
        <span
          aria-label="Contains Egg"
          title="Contains Egg"
          className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[3px] border-[1.5px] border-turmeric bg-cream"
        >
          <span className="h-2 w-2 rounded-full bg-turmeric" />
        </span>
        {showLabel && (
          <span className="text-xs font-semibold text-ink/80">Egg</span>
        )}
      </span>
    );
  }

  return (
    <span className="inline-flex items-center gap-1.5">
      <span
        aria-label="Non-Vegetarian"
        title="Non-Vegetarian"
        className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[3px] border-[1.5px] border-chilli bg-cream"
      >
        <svg
          viewBox="0 0 10 10"
          className="h-2.5 w-2.5 fill-chilli"
          aria-hidden="true"
        >
          <polygon points="5,1.5 9,8.5 1,8.5" />
        </svg>
      </span>
      {showLabel && (
        <span className="text-xs font-semibold text-chilli">Non-Veg</span>
      )}
    </span>
  );
}

export function SpiceMeter({ level }: { level: number }) {
  const clamped = Math.max(0, Math.min(5, Math.round(level || 0)));
  if (clamped === 0) {
    return (
      <span className="text-[11px] font-medium text-ink/60" title="Mild / No spice">
        Mild
      </span>
    );
  }
  const label =
    clamped <= 2 ? "Mild-Medium" : clamped === 3 ? "Medium" : clamped === 4 ? "Spicy" : "Fiery";
  return (
    <span
      className="inline-flex items-center gap-0.5 text-[11px] font-medium text-chilli"
      aria-label={`Spice level ${clamped} of 5 (${label})`}
      title={`Spice ${clamped}/5 · ${label}`}
    >
      {Array.from({ length: Math.min(clamped, 3) }).map((_, i) => (
        <Flame key={i} className="h-3 w-3 fill-chilli/80 text-chilli" />
      ))}
      <span className="ml-0.5 tabular-nums text-ink/70">{clamped}/5</span>
    </span>
  );
}
