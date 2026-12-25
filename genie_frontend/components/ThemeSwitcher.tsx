"use client";

import React from "react";
import { Monitor, Moon, Sun } from "lucide-react";
import { ThemePreference, useTheme } from "./ThemeProvider";

const OPTIONS: {
  id: ThemePreference;
  label: string;
  Icon: React.ComponentType<{ className?: string }>;
}[] = [
  { id: "light", label: "Light", Icon: Sun },
  { id: "dark", label: "Dark", Icon: Moon },
  { id: "system", label: "Default", Icon: Monitor },
];

export default function ThemeSwitcher({
  compact = false,
}: {
  compact?: boolean;
}) {
  const { preference, setPreference } = useTheme();

  return (
    <div
      role="group"
      aria-label="Color theme"
      className="inline-flex items-center gap-0.5 rounded-xl border border-ink/15 bg-semolina/80 p-1"
    >
      {OPTIONS.map(({ id, label, Icon }) => {
        const active = preference === id;
        return (
          <button
            key={id}
            type="button"
            aria-pressed={active}
            title={`${label} theme${id === "system" ? " (follows OS)" : ""}`}
            onClick={() => setPreference(id)}
            className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-bold transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-chilli ${
              active
                ? "bg-chilli text-cream shadow-sm"
                : "text-ink/70 hover:text-ink"
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            <span className={compact ? "hidden xl:inline" : "inline"}>
              {label}
            </span>
          </button>
        );
      })}
    </div>
  );
}
