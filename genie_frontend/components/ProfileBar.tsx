"use client";

import React, { FormEvent, useEffect, useRef, useState } from "react";
import {
  Check,
  Compass,
  Copy,
  LogOut,
  MapPin,
  Settings,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import {
  ALLERGEN_LABELS,
  API_BASE,
  DIET_LABELS,
  DietType,
  SUPPORTED_ALLERGENS,
  SUPPORTED_CITIES,
  SUPPORTED_DIETS,
  UserProfile,
  formatFriendlyError,
  updateProfile,
} from "@/lib/api";
import { VegMark } from "./DietaryIcons";
import ThemeSwitcher from "./ThemeSwitcher";
import TiffinGenie, { GenieMood } from "./TiffinGenie";

export type AppViewMode = "explore" | "chat";

export default function ProfileBar({
  user,
  token,
  activeTab,
  onSelectTab,
  genieMood,
  genieStatusText,
  onUserUpdated,
  onLogout,
}: {
  user: UserProfile;
  token: string;
  activeTab: AppViewMode;
  onSelectTab: (tab: AppViewMode) => void;
  genieMood: GenieMood;
  genieStatusText?: string;
  onUserUpdated: (u: UserProfile) => void;
  onLogout: () => void;
}) {
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saveSuccess, setSaveSuccess] = useState(false);

  // Editable profile draft inside Settings
  const [draftName, setDraftName] = useState(user.name);
  const [draftCity, setDraftCity] = useState(user.city);
  const [draftDiet, setDraftDiet] = useState<DietType>(user.diet);
  const [draftAllergens, setDraftAllergens] = useState<string[]>(user.allergens);
  const [draftAddress, setDraftAddress] = useState(user.delivery_address);
  const [draftBudget, setDraftBudget] = useState(
    user.budget != null ? String(user.budget) : ""
  );

  const dialogRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setDraftName(user.name);
    setDraftCity(user.city);
    setDraftDiet(user.diet);
    setDraftAllergens(user.allergens);
    setDraftAddress(user.delivery_address);
    setDraftBudget(user.budget != null ? String(user.budget) : "");
  }, [user]);

  useEffect(() => {
    if (!settingsOpen) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") setSettingsOpen(false);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [settingsOpen]);

  async function handleQuickAllergenToggle(alg: string) {
    setSaving(true);
    setSaveError(null);
    try {
      const next = user.allergens.includes(alg)
        ? user.allergens.filter((x) => x !== alg)
        : [...user.allergens, alg];
      const updated = await updateProfile(token, { allergens: next });
      onUserUpdated(updated);
    } catch (err) {
      setSaveError(formatFriendlyError(err));
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveSettings(e: FormEvent) {
    e.preventDefault();
    setSaveError(null);
    setSaveSuccess(false);

    const trimmedBudget = draftBudget.trim();
    if (
      trimmedBudget !== "" &&
      (!Number.isFinite(Number(trimmedBudget)) || Number(trimmedBudget) < 1)
    ) {
      setSaveError("Budget must be at least Rs. 1, or leave empty for no cap.");
      return;
    }

    setSaving(true);
    try {
      const updated = await updateProfile(token, {
        name: draftName.trim() || user.name,
        city: draftCity,
        diet: draftDiet,
        allergens: draftAllergens,
        delivery_address: draftAddress.trim() || undefined,
        budget: trimmedBudget === "" ? null : Math.round(Number(trimmedBudget)),
      });
      onUserUpdated(updated);
      setSaveSuccess(true);
      setTimeout(() => setSaveSuccess(false), 2000);
    } catch (err) {
      setSaveError(formatFriendlyError(err));
    } finally {
      setSaving(false);
    }
  }

  function copyMcpConfig() {
    const snippet = JSON.stringify(
      {
        mcpServers: {
          "twiggy-genie": {
            url: `${API_BASE}/mcp`,
            headers: { Authorization: `Bearer ${token}` },
          },
        },
      },
      null,
      2
    );
    navigator.clipboard.writeText(snippet);
    setCopied(true);
    setTimeout(() => setCopied(false), 2200);
  }

  return (
    <>
      <header className="sticky top-0 z-30 border-b border-ink/10 bg-cream/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-2.5">
          {/* Left: Signature Genie + Brand */}
          <div className="flex min-w-0 items-center gap-3">
            <TiffinGenie
              mood={genieMood}
              size="sm"
              statusText={genieStatusText}
            />
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="font-display text-lg font-extrabold tracking-tight text-ink sm:text-xl">
                  Twiggy Genie
                </span>
                <span className="hidden rounded-full border border-ink/10 bg-semolina px-2.5 py-0.5 text-[11px] font-semibold text-ink/75 sm:inline-block">
                  {genieStatusText || "Ready for cravings"}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-1.5 text-xs text-ink/70">
                <span className="inline-flex items-center gap-0.5 font-semibold text-ink">
                  <MapPin className="h-3 w-3 text-chilli" />
                  {user.city}
                </span>
                <span aria-hidden="true">·</span>
                <VegMark
                  vegType={
                    user.diet === "eggetarian"
                      ? "egg"
                      : user.diet === "nonveg"
                      ? "nonveg"
                      : "veg"
                  }
                  jainFriendly={user.diet === "jain"}
                />
                <span className="font-semibold">{DIET_LABELS[user.diet]}</span>
                {user.budget != null && (
                  <>
                    <span aria-hidden="true">·</span>
                    <span className="tabular-nums font-semibold text-ink/80">
                      ≤ Rs. {user.budget}
                    </span>
                  </>
                )}
              </div>
            </div>
          </div>

          {/* Center: Desktop Mode Switcher */}
          <nav
            aria-label="Primary sections"
            className="hidden items-center gap-1 rounded-2xl border border-ink/10 bg-semolina/80 p-1 lg:flex"
          >
            <button
              type="button"
              onClick={() => onSelectTab("explore")}
              aria-current={activeTab === "explore" ? "page" : undefined}
              className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-1.5 text-xs font-bold transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chilli ${
                activeTab === "explore"
                  ? "bg-chilli text-cream shadow-sm"
                  : "text-ink/75 hover:text-ink"
              }`}
            >
              <Compass className="h-3.5 w-3.5" />
              Explore Kitchens
            </button>
            <button
              type="button"
              onClick={() => onSelectTab("chat")}
              aria-current={activeTab === "chat" ? "page" : undefined}
              className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-1.5 text-xs font-bold transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chilli ${
                activeTab === "chat"
                  ? "bg-chilli text-cream shadow-sm"
                  : "text-ink/75 hover:text-ink"
              }`}
            >
              <Sparkles className="h-3.5 w-3.5" />
              Ask Genie
            </button>
          </nav>

          {/* Right: Theme Switcher + Safety Shield Summary + Settings Button */}
          <div className="flex items-center gap-2">
            <div className="hidden md:block">
              <ThemeSwitcher compact />
            </div>

            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              className="hidden items-center gap-1.5 rounded-full border border-curry/35 bg-curry/10 px-3 py-1.5 text-xs font-bold text-curry transition hover:bg-curry/15 sm:inline-flex focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-curry"
              title="Edit diet, allergen guardrails, city, and budget"
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              <span>
                {user.allergens.length > 0
                  ? `${user.allergens.length} Allergen Guard${
                      user.allergens.length > 1 ? "s" : ""
                    }`
                  : "Safety Shield"}
              </span>
            </button>

            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              aria-label="Open profile and MCP settings"
              aria-expanded={settingsOpen}
              className="inline-flex items-center gap-1.5 rounded-xl border border-ink/15 bg-semolina/80 px-3 py-2 text-xs font-bold text-ink transition hover:border-ink/35 hover:bg-semolina focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chilli"
            >
              <Settings className="h-4 w-4 text-ink/80" />
              <span className="hidden sm:inline">Settings</span>
            </button>
          </div>
        </div>

        {/* Quick Allergen Guardrail Bar */}
        <div className="border-t border-ink/5 bg-semolina/45 px-4 py-1.5">
          <div className="mx-auto flex max-w-7xl items-center gap-1.5 overflow-x-auto text-xs">
            <span className="inline-flex shrink-0 items-center gap-1 font-bold text-curry">
              <ShieldCheck className="h-3.5 w-3.5" />
              Avoid:
            </span>
            {SUPPORTED_ALLERGENS.map((alg) => {
              const active = user.allergens.includes(alg);
              return (
                <button
                  key={alg}
                  type="button"
                  disabled={saving}
                  aria-pressed={active}
                  onClick={() => handleQuickAllergenToggle(alg)}
                  className={`shrink-0 rounded-full border px-2.5 py-0.5 text-[11px] font-bold transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-chilli ${
                    active
                      ? "border-chilli bg-chilli text-cream"
                      : "border-ink/15 bg-cream text-ink/70 hover:border-ink/35 hover:text-ink"
                  }`}
                >
                  {active
                    ? `✕ No ${ALLERGEN_LABELS[alg]}`
                    : ALLERGEN_LABELS[alg]}
                </button>
              );
            })}
          </div>
        </div>
      </header>

      {/* Settings & Profile Modal / Drawer */}
      {settingsOpen && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-0 backdrop-blur-[2px] sm:items-center sm:p-4"
          onClick={(e) => {
            if (e.target === e.currentTarget) setSettingsOpen(false);
          }}
        >
          <div
            ref={dialogRef}
            role="dialog"
            aria-modal="true"
            aria-labelledby="settings-modal-title"
            className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-t-3xl border-2 border-ink/15 bg-cream p-5 shadow-2xl sm:rounded-3xl sm:p-6"
          >
            <div className="mb-4 flex items-center justify-between border-b border-ink/10 pb-3">
              <div>
                <h2
                  id="settings-modal-title"
                  className="font-display text-xl font-bold text-ink"
                >
                  Profile, Safety & Settings
                </h2>
                <p className="text-xs text-ink/65">
                  Signed in as <strong className="text-ink">{user.name}</strong>
                  {user.email ? ` (${user.email})` : " · Instant Demo"}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSettingsOpen(false)}
                aria-label="Close settings"
                className="rounded-xl border border-ink/15 bg-semolina p-2 text-ink hover:bg-semolina/70"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {saveError && (
              <div
                role="alert"
                className="mb-4 rounded-xl border border-chilli/40 bg-chilli/10 p-3 text-xs font-medium text-ink"
              >
                {saveError}
              </div>
            )}

            <form onSubmit={handleSaveSettings} className="space-y-4 text-xs">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="set-name"
                    className="mb-1 block font-bold uppercase tracking-wide text-ink/70"
                  >
                    Name
                  </label>
                  <input
                    id="set-name"
                    value={draftName}
                    onChange={(e) => setDraftName(e.target.value)}
                    className="w-full rounded-xl border border-ink/20 bg-cream px-3 py-2 text-sm text-ink focus:border-chilli focus:outline-none"
                  />
                </div>

                <div>
                  <label
                    htmlFor="set-city"
                    className="mb-1 block font-bold uppercase tracking-wide text-ink/70"
                  >
                    City
                  </label>
                  <select
                    id="set-city"
                    value={draftCity}
                    onChange={(e) => setDraftCity(e.target.value)}
                    className="w-full rounded-xl border border-ink/20 bg-cream px-3 py-2 text-sm font-medium text-ink focus:border-chilli focus:outline-none"
                  >
                    {SUPPORTED_CITIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="set-diet"
                    className="mb-1 block font-bold uppercase tracking-wide text-ink/70"
                  >
                    Dietary Profile
                  </label>
                  <select
                    id="set-diet"
                    value={draftDiet}
                    onChange={(e) => setDraftDiet(e.target.value as DietType)}
                    className="w-full rounded-xl border border-ink/20 bg-cream px-3 py-2 text-sm font-medium text-ink focus:border-chilli focus:outline-none"
                  >
                    {SUPPORTED_DIETS.map((d) => (
                      <option key={d} value={d}>
                        {DIET_LABELS[d]}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="set-budget"
                    className="mb-1 block font-bold uppercase tracking-wide text-ink/70"
                  >
                    Target Budget (Rs.)
                  </label>
                  <input
                    id="set-budget"
                    type="number"
                    min={1}
                    placeholder="No limit"
                    value={draftBudget}
                    onChange={(e) => setDraftBudget(e.target.value)}
                    className="w-full rounded-xl border border-ink/20 bg-cream px-3 py-2 text-sm tabular-nums text-ink focus:border-chilli focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="set-address"
                  className="mb-1 block font-bold uppercase tracking-wide text-ink/70"
                >
                  Delivery Address
                </label>
                <input
                  id="set-address"
                  value={draftAddress}
                  onChange={(e) => setDraftAddress(e.target.value)}
                  className="w-full rounded-xl border border-ink/20 bg-cream px-3 py-2 text-sm text-ink focus:border-chilli focus:outline-none"
                />
              </div>

              <div>
                <span className="mb-1.5 block font-bold uppercase tracking-wide text-ink/70">
                  Declared Allergens (Hard Guardrail)
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {SUPPORTED_ALLERGENS.map((alg) => {
                    const active = draftAllergens.includes(alg);
                    return (
                      <button
                        key={alg}
                        type="button"
                        aria-pressed={active}
                        onClick={() =>
                          setDraftAllergens((prev) =>
                            active
                              ? prev.filter((x) => x !== alg)
                              : [...prev, alg]
                          )
                        }
                        className={`rounded-full border px-3 py-1 text-xs font-bold transition ${
                          active
                            ? "border-chilli bg-chilli text-cream"
                            : "border-ink/20 bg-semolina/60 text-ink/80 hover:border-ink/40"
                        }`}
                      >
                        {active
                          ? `✕ No ${ALLERGEN_LABELS[alg]}`
                          : ALLERGEN_LABELS[alg]}
                      </button>
                    );
                  })}
                </div>
              </div>

              <button
                type="submit"
                disabled={saving}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-curry px-4 py-2.5 text-sm font-bold text-cream shadow-sm transition hover:opacity-95 disabled:opacity-60"
              >
                {saveSuccess ? (
                  <>
                    <Check className="h-4 w-4" />
                    Saved Profile & Guardrails
                  </>
                ) : saving ? (
                  "Saving…"
                ) : (
                  "Save Profile Changes"
                )}
              </button>
            </form>

            {/* Appearance, Developer / External Client Tools & Session */}
            <div className="mt-5 space-y-3.5 border-t border-ink/10 pt-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[11px] font-bold uppercase tracking-wider text-ink/60">
                  Appearance
                </span>
                <ThemeSwitcher />
              </div>

              <div className="text-[11px] font-bold uppercase tracking-wider text-ink/60">
                Connected Tools & Account
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={copyMcpConfig}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-ink/20 bg-semolina px-3.5 py-2 text-xs font-bold text-ink transition hover:border-ink/40"
                >
                  {copied ? (
                    <Check className="h-3.5 w-3.5 text-curry" />
                  ) : (
                    <Copy className="h-3.5 w-3.5 text-chilli" />
                  )}
                  <span>
                    {copied ? "Copied MCP JSON Config!" : "Copy MCP Config"}
                  </span>
                </button>

                <button
                  type="button"
                  onClick={() => {
                    setSettingsOpen(false);
                    onLogout();
                  }}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-chilli/35 bg-chilli/10 px-3.5 py-2 text-xs font-bold text-chilli transition hover:bg-chilli/15"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  <span>Switch User / Sign Out</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
