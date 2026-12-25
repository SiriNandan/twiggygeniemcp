"use client";

import React from "react";

const CUISINE_THEMES: Record<
  string,
  {
    bgClass: string;
    tagline: string;
  }
> = {
  Biryani: {
    bgClass: "bg-turmeric/20 border-turmeric/35",
    tagline: "Slow-sealed saffron handi",
  },
  "South Indian": {
    bgClass: "bg-curry/15 border-curry/30",
    tagline: "Stone-ground batter & leaf",
  },
  "North Indian": {
    bgClass: "bg-chilli/15 border-chilli/30",
    tagline: "Charred tandoor & copper pot",
  },
  "Street Food": {
    bgClass: "bg-turmeric/25 border-chilli/30",
    tagline: "Tangy chaat & crispy bites",
  },
  Chinese: {
    bgClass: "bg-chilli/15 border-ink/20",
    tagline: "High-flame wok & chilli oil",
  },
  Healthy: {
    bgClass: "bg-curry/15 border-curry/30",
    tagline: "Fresh greens & wholesome grains",
  },
  Desserts: {
    bgClass: "bg-semolina border-turmeric/40",
    tagline: "Cardamom syrup & kulfi",
  },
  Seafood: {
    bgClass: "bg-semolina border-ink/20",
    tagline: "Coastal masala & catch",
  },
};

export function formatPriceBand(band: number): string {
  const count = Math.max(1, Math.min(4, Math.round(band || 2)));
  return "₹".repeat(count);
}

const INK = "rgb(var(--rgb-ink))";
const CREAM = "rgb(var(--rgb-cream))";
const CHILLI = "rgb(var(--rgb-chilli))";
const TURMERIC = "rgb(var(--rgb-turmeric))";
const CURRY = "rgb(var(--rgb-curry))";

function CuisineMotifSvg({ cuisine }: { cuisine: string }) {
  switch (cuisine) {
    case "Biryani":
      return (
        <svg viewBox="0 0 64 48" className="h-11 w-14 shrink-0" aria-hidden="true">
          <path
            d="M24 11C23 8 26 6 25 3M32 10C31 7 34 5 33 2M40 11C39 8 42 6 41 3"
            stroke={CHILLI}
            strokeWidth="2"
            strokeLinecap="round"
          />
          <ellipse cx="32" cy="17" rx="15" ry="4" fill={TURMERIC} stroke={INK} strokeWidth="2" />
          <path
            d="M19 19C16 26 17 37 25 41H39C47 37 48 26 45 19"
            fill={CREAM}
            stroke={INK}
            strokeWidth="2.2"
            strokeLinejoin="round"
          />
          <path d="M20 28H44" stroke={CHILLI} strokeWidth="2" strokeDasharray="3 3" />
        </svg>
      );
    case "South Indian":
      return (
        <svg viewBox="0 0 64 48" className="h-11 w-14 shrink-0" aria-hidden="true">
          <path
            d="M10 34C16 18 38 12 54 20C48 36 26 42 10 34Z"
            fill={CURRY}
            fillOpacity="0.25"
            stroke={CURRY}
            strokeWidth="2.2"
          />
          <path
            d="M16 30L48 22L45 31L18 35Z"
            fill={TURMERIC}
            stroke={INK}
            strokeWidth="2"
            strokeLinejoin="round"
          />
          <circle cx="24" cy="21" r="3.5" fill={CREAM} stroke={INK} strokeWidth="1.8" />
        </svg>
      );
    case "North Indian":
      return (
        <svg viewBox="0 0 64 48" className="h-11 w-14 shrink-0" aria-hidden="true">
          <path
            d="M15 22C11 20 11 15 15 15M49 22C53 20 53 15 49 15"
            stroke={INK}
            strokeWidth="2.2"
            strokeLinecap="round"
          />
          <path
            d="M14 21H50C49 33 41 40 32 40C23 40 15 33 14 21Z"
            fill={CHILLI}
            fillOpacity="0.85"
            stroke={INK}
            strokeWidth="2.2"
          />
          <path
            d="M21 21C24 16 29 17 32 15C35 17 40 16 43 21"
            fill={TURMERIC}
            stroke={INK}
            strokeWidth="1.8"
          />
        </svg>
      );
    case "Street Food":
      return (
        <svg viewBox="0 0 64 48" className="h-11 w-14 shrink-0" aria-hidden="true">
          <circle cx="24" cy="21" r="7" fill={TURMERIC} stroke={INK} strokeWidth="2" />
          <circle cx="39" cy="20" r="7" fill={CREAM} stroke={INK} strokeWidth="2" />
          <path
            d="M13 26L19 39H45L51 26Z"
            fill={CURRY}
            fillOpacity="0.28"
            stroke={INK}
            strokeWidth="2.2"
            strokeLinejoin="round"
          />
          <path d="M22 19C24 17 26 17 27 19" stroke={CHILLI} strokeWidth="2" strokeLinecap="round" />
        </svg>
      );
    case "Chinese":
      return (
        <svg viewBox="0 0 64 48" className="h-11 w-14 shrink-0" aria-hidden="true">
          <path d="M22 9L49 21M26 6L52 17" stroke={INK} strokeWidth="2.1" strokeLinecap="round" />
          <path
            d="M13 24H49C47 35 39 41 31 41C23 41 15 35 13 24Z"
            fill={CREAM}
            stroke={INK}
            strokeWidth="2.2"
          />
          <path
            d="M20 24C23 19 28 21 32 18C36 21 40 20 42 24"
            stroke={CHILLI}
            strokeWidth="2.4"
            strokeLinecap="round"
          />
        </svg>
      );
    case "Healthy":
      return (
        <svg viewBox="0 0 64 48" className="h-11 w-14 shrink-0" aria-hidden="true">
          <path
            d="M32 23V12M32 15C26 15 23 10 23 10C28 9 32 12 32 15ZM32 17C38 17 41 11 41 11C36 10 32 13 32 17Z"
            fill={CURRY}
            stroke={CURRY}
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M15 24H49C48 34 41 40 32 40C23 40 16 34 15 24Z"
            fill={CREAM}
            stroke={INK}
            strokeWidth="2.2"
          />
        </svg>
      );
    case "Desserts":
      return (
        <svg viewBox="0 0 64 48" className="h-11 w-14 shrink-0" aria-hidden="true">
          <path
            d="M32 24C32 21 35 20 36 23C37 27 31 30 27 27C22 23 25 15 32 14C40 13 44 21 41 29C38 36 26 38 20 31"
            stroke={CHILLI}
            strokeWidth="2.6"
            strokeLinecap="round"
            fill="none"
          />
          <circle cx="46" cy="14" r="2.5" fill={CURRY} />
        </svg>
      );
    case "Seafood":
      return (
        <svg viewBox="0 0 64 48" className="h-11 w-14 shrink-0" aria-hidden="true">
          <path
            d="M16 24C23 15 36 15 43 24C36 33 23 33 16 24ZM43 24L51 17V31L43 24Z"
            fill={TURMERIC}
            fillOpacity="0.45"
            stroke={INK}
            strokeWidth="2.2"
            strokeLinejoin="round"
          />
          <circle cx="24" cy="23" r="1.8" fill={INK} />
          <path
            d="M13 38C18 35 23 41 28 38C33 35 38 41 43 38C48 35 51 39 53 38"
            stroke={CURRY}
            strokeWidth="2"
            strokeLinecap="round"
          />
        </svg>
      );
    default:
      return (
        <div
          aria-hidden="true"
          className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-ink/20 bg-cream font-display text-lg font-extrabold text-chilli"
        >
          {(cuisine || "F").slice(0, 1).toUpperCase()}
        </div>
      );
  }
}

export default function CuisineArt({
  cuisine,
  priceBand,
  isOpen,
  compact = false,
}: {
  cuisine: string;
  priceBand?: number;
  isOpen?: boolean;
  compact?: boolean;
}) {
  const theme = CUISINE_THEMES[cuisine] || {
    bgClass: "bg-semolina border-ink/15",
    tagline: "Freshly prepared kitchen",
  };

  if (compact) {
    return (
      <div
        className={`inline-flex items-center gap-2 rounded-xl border px-2.5 py-1.5 ${theme.bgClass}`}
      >
        <CuisineMotifSvg cuisine={cuisine} />
        <div className="min-w-0">
          <div className="font-display text-xs font-bold tracking-wide text-ink">
            {cuisine}
          </div>
          <div className="text-[11px] text-ink/65">{theme.tagline}</div>
        </div>
      </div>
    );
  }

  return (
    <div
      className={`flex items-center justify-between gap-3 rounded-2xl border px-3.5 py-3 ${theme.bgClass}`}
    >
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="font-display text-sm font-bold uppercase tracking-wider text-ink">
            {cuisine}
          </span>
          {priceBand != null && (
            <span className="rounded-md bg-cream/80 px-1.5 py-0.5 text-[11px] font-bold text-ink/75">
              {formatPriceBand(priceBand)}
            </span>
          )}
          {isOpen === false && (
            <span className="rounded-full bg-ink px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-cream">
              Closed
            </span>
          )}
        </div>
        <p className="mt-0.5 truncate text-xs text-ink/70">{theme.tagline}</p>
      </div>
      <CuisineMotifSvg cuisine={cuisine} />
    </div>
  );
}
