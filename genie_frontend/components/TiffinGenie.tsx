"use client";

import React from "react";

export type GenieMood =
  | "idle"
  | "searching"
  | "guardrail"
  | "cart"
  | "preview"
  | "delivering";

const MOOD_META: Record<
  GenieMood,
  { badge: string; auraClass: string; ariaText: string }
> = {
  idle: {
    badge: "Genie ready",
    auraClass: "bg-turmeric/20 border-turmeric/40 text-ink",
    ariaText: "Twiggy Genie is ready for your craving",
  },
  searching: {
    badge: "Scouting kitchens…",
    auraClass: "bg-turmeric/25 border-turmeric text-ink",
    ariaText: "Twiggy Genie is scouting nearby kitchens",
  },
  guardrail: {
    badge: "Safety Shield active",
    auraClass: "bg-curry/15 border-curry/50 text-curry",
    ariaText: "Twiggy Genie is checking diet and allergen guardrails",
  },
  cart: {
    badge: "Packing your tiffin…",
    auraClass: "bg-chilli/15 border-chilli/40 text-chilli",
    ariaText: "Twiggy Genie is packing dishes into your tiffin cart",
  },
  preview: {
    badge: "Awaiting your nod",
    auraClass: "bg-turmeric/25 border-ink/30 text-ink",
    ariaText: "Twiggy Genie prepared your bill and awaits your confirmation",
  },
  delivering: {
    badge: "Tiffin on the move",
    auraClass: "bg-curry/15 border-curry text-curry",
    ariaText: "Your order is on its way",
  },
};

export default function TiffinGenie({
  mood = "idle",
  size = "md",
  statusText,
  showCaption = false,
}: {
  mood?: GenieMood;
  size?: "sm" | "md" | "lg";
  statusText?: string;
  showCaption?: boolean;
}) {
  const meta = MOOD_META[mood];
  const dims =
    size === "sm"
      ? "h-11 w-11"
      : size === "lg"
      ? "h-24 w-24"
      : "h-16 w-16";

  return (
    <div className="inline-flex items-center gap-3">
      <div
        role="img"
        aria-label={statusText || meta.ariaText}
        className={`relative flex shrink-0 items-center justify-center rounded-2xl border ${meta.auraClass} ${dims} shadow-sm transition-colors`}
      >
        <svg
          viewBox="0 0 96 96"
          className="h-full w-full p-1 motion-safe:animate-genie-float"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          {/* Warm Turmeric Aura */}
          <circle
            cx="48"
            cy="50"
            r="34"
            fill={mood === "guardrail" || mood === "delivering" ? "#1F7A4C" : "#E89B1E"}
            fillOpacity="0.14"
          />

          {/* Aromatic Steam Wisps */}
          <g className="motion-safe:animate-steam-rise">
            <path
              d="M36 24C34 19 39 16 37 11"
              stroke={mood === "guardrail" ? "#1F7A4C" : "#C8431F"}
              strokeWidth="2.4"
              strokeLinecap="round"
            />
            <path
              d="M48 21C46 15 52 13 49 8"
              stroke="#E89B1E"
              strokeWidth="2.6"
              strokeLinecap="round"
            />
            <path
              d="M60 24C58 19 63 16 61 12"
              stroke={mood === "guardrail" ? "#1F7A4C" : "#C8431F"}
              strokeWidth="2.4"
              strokeLinecap="round"
            />
          </g>

          {/* Top Tiffin Latch / Lid */}
          <g
            transform={
              mood === "cart" ? "translate(0, -5) rotate(-6 48 34)" : undefined
            }
          >
            <path
              d="M35 30C35 26.5 41 25 48 25C55 25 61 26.5 61 30H35Z"
              fill="#E89B1E"
              stroke="rgb(var(--rgb-ink))"
              strokeWidth="2.4"
              strokeLinejoin="round"
            />
            <path
              d="M42 25V21.5C42 20.1 43.1 19 44.5 19H51.5C52.9 19 54 20.1 54 21.5V25"
              stroke="rgb(var(--rgb-ink))"
              strokeWidth="2.4"
              strokeLinecap="round"
            />
          </g>

          {/* Genie Lamp Spout (Left) & Handle (Right) */}
          <path
            d="M28 50C21 48 17 42 13 40C16 47 20 55 28 57"
            fill="#E89B1E"
            stroke="rgb(var(--rgb-ink))"
            strokeWidth="2.4"
            strokeLinejoin="round"
          />
          <path
            d="M68 45C75 45 79 49 79 54C79 59 74 62 68 60"
            stroke="rgb(var(--rgb-ink))"
            strokeWidth="2.6"
            strokeLinecap="round"
          />

          {/* Stacked Dabbawala Tiffin Tiers (Brass + Cream Enamel) */}
          {/* Tier 1: Genie Face Tier */}
          <rect
            x="28"
            y="31"
            width="40"
            height="22"
            rx="6"
            fill="#FFFBF4"
            stroke="#241914"
            strokeWidth="2.5"
          />

          {/* Genie Eyes & Expression */}
          {mood === "searching" ? (
            <>
              {/* Curious scouting eyes + brass monocle */}
              <circle cx="41" cy="41" r="2.4" fill="#241914" />
              <circle
                cx="55"
                cy="41"
                r="4.8"
                fill="#E89B1E"
                fillOpacity="0.3"
                stroke="#C8431F"
                strokeWidth="2"
              />
              <circle cx="55" cy="41" r="1.8" fill="#241914" />
              <path
                d="M45 47C47 48.5 49 48.5 51 47"
                stroke="#241914"
                strokeWidth="2.2"
                strokeLinecap="round"
              />
            </>
          ) : mood === "preview" ? (
            <>
              {/* Polite, calm folded smile waiting for confirmation */}
              <path
                d="M38 41C39.5 39 42.5 39 44 41"
                stroke="#241914"
                strokeWidth="2.3"
                strokeLinecap="round"
              />
              <path
                d="M52 41C53.5 39 56.5 39 58 41"
                stroke="#241914"
                strokeWidth="2.3"
                strokeLinecap="round"
              />
              <path
                d="M43 46.5C45.5 49 50.5 49 53 46.5"
                stroke="#C8431F"
                strokeWidth="2.3"
                strokeLinecap="round"
              />
            </>
          ) : (
            <>
              {/* Warm cheerful eyes + smile */}
              <circle cx="41" cy="41" r="2.3" fill="#241914" />
              <circle cx="55" cy="41" r="2.3" fill="#241914" />
              <circle cx="37" cy="44.5" r="2.2" fill="#C8431F" fillOpacity="0.28" />
              <circle cx="59" cy="44.5" r="2.2" fill="#C8431F" fillOpacity="0.28" />
              <path
                d="M43.5 46C45.5 48.8 50.5 48.8 52.5 46"
                stroke="#241914"
                strokeWidth="2.2"
                strokeLinecap="round"
              />
            </>
          )}

          {/* Tier 2: Brass Spice Band */}
          <rect
            x="28"
            y="53"
            width="40"
            height="14"
            rx="4"
            fill="#E89B1E"
            stroke="#241914"
            strokeWidth="2.5"
          />
          <path
            d="M34 60H62"
            stroke="#FFFBF4"
            strokeWidth="2"
            strokeLinecap="round"
            strokeDasharray="3 4"
          />

          {/* Pedestal Foot */}
          <path
            d="M36 67L33 76H63L60 67"
            fill="#C8431F"
            stroke="#241914"
            strokeWidth="2.4"
            strokeLinejoin="round"
          />

          {/* Dynamic Mood Prop Badge (Bottom-Right Corner) */}
          {mood === "guardrail" && (
            <g transform="translate(58, 54)">
              <path
                d="M12 2L22 6V14C22 20.5 17.6 25.8 12 28C6.4 25.8 2 20.5 2 14V6L12 2Z"
                fill="#1F7A4C"
                stroke="#FFFBF4"
                strokeWidth="2.2"
              />
              <path
                d="M8 14.5L11 17.5L16.5 11.5"
                stroke="#FFFBF4"
                strokeWidth="2.4"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </g>
          )}

          {mood === "cart" && (
            <g transform="translate(60, 56)">
              <circle
                cx="11"
                cy="11"
                r="10"
                fill="#C8431F"
                stroke="#FFFBF4"
                strokeWidth="2.2"
              />
              <path
                d="M11 6.5V15.5M6.5 11H15.5"
                stroke="#FFFBF4"
                strokeWidth="2.4"
                strokeLinecap="round"
              />
            </g>
          )}

          {mood === "preview" && (
            <g transform="translate(59, 54)">
              <rect
                x="3"
                y="2"
                width="17"
                height="22"
                rx="3"
                fill="#FFFBF4"
                stroke="#241914"
                strokeWidth="2.2"
              />
              <path
                d="M7 8H16M7 12.5H16M7 17H12"
                stroke="#C8431F"
                strokeWidth="2"
                strokeLinecap="round"
              />
            </g>
          )}

          {mood === "delivering" && (
            <g transform="translate(58, 56)">
              <circle
                cx="12"
                cy="12"
                r="10.5"
                fill="#1F7A4C"
                stroke="#FFFBF4"
                strokeWidth="2.2"
              />
              <path
                d="M7 13H14.5L12.5 9.5M9 16.5A1.5 1.5 0 1 0 9 13.5A1.5 1.5 0 0 0 9 16.5ZM15.5 16.5A1.5 1.5 0 1 0 15.5 13.5A1.5 1.5 0 0 0 15.5 16.5Z"
                stroke="#FFFBF4"
                strokeWidth="1.9"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </g>
          )}
        </svg>
      </div>

      {showCaption && (
        <div className="min-w-0">
          <div className="text-xs font-bold uppercase tracking-wider text-ink/60">
            Brass Tiffin Genie
          </div>
          <div className="truncate text-sm font-semibold text-ink">
            {statusText || meta.badge}
          </div>
        </div>
      )}
    </div>
  );
}
