"use client";

import React, { FormEvent, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  Check,
  IndianRupee,
  MapPin,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import {
  ALLERGEN_LABELS,
  DietType,
  SUPPORTED_ALLERGENS,
  SUPPORTED_CITIES,
  UserProfile,
  createDemoToken,
  formatFriendlyError,
  loginUser,
  registerUser,
} from "@/lib/api";
import { VegMark } from "./DietaryIcons";
import ThemeSwitcher from "./ThemeSwitcher";
import TiffinGenie from "./TiffinGenie";

const CITY_VIBES: Record<string, string> = {
  Bengaluru: "Darshinis & filter kaapi",
  Mumbai: "Coastal spice & pav",
  Delhi: "Tandoor & chaat lanes",
  Hyderabad: "Slow-cooked dum handis",
  Chennai: "Banana-leaf tiffins",
  Pune: "Misal & Irani cafes",
};

const DIET_CARDS: {
  id: DietType;
  title: string;
  subtitle: string;
  vegType: string;
  jain?: boolean;
}[] = [
  {
    id: "veg",
    title: "Pure Veg",
    subtitle: "100% vegetarian kitchens & dishes",
    vegType: "veg",
  },
  {
    id: "jain",
    title: "Jain",
    subtitle: "Strictly Jain-friendly veg only",
    vegType: "veg",
    jain: true,
  },
  {
    id: "eggetarian",
    title: "Eggetarian",
    subtitle: "Vegetarian + egg dishes, no meat",
    vegType: "egg",
  },
  {
    id: "nonveg",
    title: "All Foods",
    subtitle: "Meats, seafood, egg & vegetarian",
    vegType: "nonveg",
  },
];

const BUDGET_PRESETS: { label: string; value: string }[] = [
  { label: "Rs. 300", value: "300" },
  { label: "Rs. 500", value: "500" },
  { label: "Rs. 800", value: "800" },
  { label: "No limit", value: "" },
];

export default function OnboardingView({
  onAuthenticated,
}: {
  onAuthenticated: (jwt: string, preloadedUser?: UserProfile) => Promise<void>;
}) {
  const [mode, setMode] = useState<"demo" | "login" | "register">("demo");
  const [city, setCity] = useState<string>("Bengaluru");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>(["peanut"]);
  const [budget, setBudget] = useState<string>("500");
  const [customBudgetOpen, setCustomBudgetOpen] = useState(false);

  // Credentials for login / register
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [deliveryAddress, setDeliveryAddress] = useState("");

  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const parsedBudget =
    budget.trim() === "" ? null : Math.max(1, Math.round(Number(budget)));

  function toggleAllergen(alg: string) {
    setAllergens((prev) =>
      prev.includes(alg) ? prev.filter((x) => x !== alg) : [...prev, alg]
    );
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);

    if (budget.trim() !== "" && (!Number.isFinite(Number(budget)) || Number(budget) < 1)) {
      setError("Please enter a budget of at least Rs. 1, or choose 'No limit'.");
      return;
    }

    setSubmitting(true);
    try {
      if (mode === "demo") {
        const jwt = await createDemoToken({
          diet,
          allergens,
          city,
          budget: parsedBudget,
        });
        await onAuthenticated(jwt);
      } else if (mode === "login") {
        const res = await loginUser(email, password);
        await onAuthenticated(res.token, res.user);
      } else {
        const res = await registerUser({
          email,
          password,
          name: name.trim() || "Twiggy Foodie",
          diet,
          allergens,
          city,
          delivery_address: deliveryAddress.trim() || null,
          budget: parsedBudget,
        });
        await onAuthenticated(res.token, res.user);
      }
    } catch (err) {
      setError(formatFriendlyError(err));
    } finally {
      setSubmitting(false);
    }
  }

  const showProfilePickers = mode === "demo" || mode === "register";

  return (
    <main className="min-h-screen bg-cream px-4 py-8 sm:py-12">
      <div className="mx-auto max-w-3xl">
        {/* Brand & Signature Genie Hero */}
        <div className="mb-6 flex flex-col items-start gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-4">
            <TiffinGenie
              mood={allergens.length > 0 ? "guardrail" : "idle"}
              size="lg"
            />
            <div>
              <div className="inline-flex items-center gap-1.5 rounded-full border border-curry/30 bg-curry/10 px-3 py-0.5 text-xs font-bold text-curry">
                <ShieldCheck className="h-3.5 w-3.5" />
                Allergen & Diet Guardrails Built In
              </div>
              <h1 className="mt-1.5 font-display text-3xl font-bold tracking-tight text-ink sm:text-4xl">
                Twiggy Genie
              </h1>
              <p className="mt-1 max-w-lg text-sm text-ink/75 sm:text-base">
                Tell the genie what you&apos;re craving, and it finds food that&apos;s safe
                for you.
              </p>
            </div>
          </div>

          <div className="self-end sm:self-start">
            <ThemeSwitcher />
          </div>
        </div>

        {/* Main Card */}
        <div className="rounded-3xl border-2 border-ink/10 bg-semolina/65 p-5 shadow-sm sm:p-8">
          {/* Mode Switcher — Instant Demo is primary */}
          <div
            role="tablist"
            aria-label="Account mode"
            className="mb-6 grid grid-cols-3 gap-1.5 rounded-2xl border border-ink/10 bg-cream p-1.5"
          >
            {(
              [
                { id: "demo", label: "Instant Demo" },
                { id: "login", label: "Sign In" },
                { id: "register", label: "Create Account" },
              ] as const
            ).map((tab) => {
              const active = mode === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => {
                    setMode(tab.id);
                    setError(null);
                  }}
                  className={`flex items-center justify-center gap-1.5 rounded-xl px-3 py-2.5 text-xs font-bold transition sm:text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chilli ${
                    active
                      ? "bg-chilli text-cream shadow-sm"
                      : "text-ink/70 hover:bg-semolina hover:text-ink"
                  }`}
                >
                  {tab.id === "demo" && <Sparkles className="h-3.5 w-3.5" />}
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </div>

          {error && (
            <div
              role="alert"
              className="mb-6 flex items-start gap-2.5 rounded-2xl border border-chilli/40 bg-chilli/10 p-3.5 text-sm text-ink"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-chilli" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-7">
            {/* Credentials Section when Sign In or Create Account */}
            {mode !== "demo" && (
              <section className="space-y-4 rounded-2xl border border-ink/10 bg-cream p-4 sm:p-5">
                <h2 className="font-display text-lg font-bold text-ink">
                  {mode === "login"
                    ? "Welcome back to your tiffin"
                    : "Your account details"}
                </h2>
                <div className="grid gap-4 sm:grid-cols-2">
                  {mode === "register" && (
                    <div>
                      <label
                        htmlFor="ob-name"
                        className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-ink/70"
                      >
                        Your Name
                      </label>
                      <input
                        id="ob-name"
                        type="text"
                        required
                        placeholder="e.g. Siri"
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        className="w-full rounded-xl border border-ink/20 bg-cream px-3.5 py-2.5 text-sm text-ink placeholder:text-ink/40 focus:border-chilli focus:outline-none focus:ring-2 focus:ring-chilli/20"
                      />
                    </div>
                  )}

                  <div className={mode === "login" ? "sm:col-span-1" : ""}>
                    <label
                      htmlFor="ob-email"
                      className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-ink/70"
                    >
                      Email
                    </label>
                    <input
                      id="ob-email"
                      type="email"
                      required
                      autoComplete="email"
                      placeholder="you@example.com"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="w-full rounded-xl border border-ink/20 bg-cream px-3.5 py-2.5 text-sm text-ink placeholder:text-ink/40 focus:border-chilli focus:outline-none focus:ring-2 focus:ring-chilli/20"
                    />
                  </div>

                  <div>
                    <label
                      htmlFor="ob-password"
                      className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-ink/70"
                    >
                      Password
                    </label>
                    <input
                      id="ob-password"
                      type="password"
                      required
                      minLength={6}
                      autoComplete={
                        mode === "login" ? "current-password" : "new-password"
                      }
                      placeholder="At least 6 characters"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="w-full rounded-xl border border-ink/20 bg-cream px-3.5 py-2.5 text-sm text-ink placeholder:text-ink/40 focus:border-chilli focus:outline-none focus:ring-2 focus:ring-chilli/20"
                    />
                  </div>

                  {mode === "register" && (
                    <div>
                      <label
                        htmlFor="ob-address"
                        className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-ink/70"
                      >
                        Delivery Address{" "}
                        <span className="font-normal lowercase text-ink/50">
                          (optional)
                        </span>
                      </label>
                      <input
                        id="ob-address"
                        type="text"
                        placeholder={`Defaults to Central ${city}`}
                        value={deliveryAddress}
                        onChange={(e) => setDeliveryAddress(e.target.value)}
                        className="w-full rounded-xl border border-ink/20 bg-cream px-3.5 py-2.5 text-sm text-ink placeholder:text-ink/40 focus:border-chilli focus:outline-none focus:ring-2 focus:ring-chilli/20"
                      />
                    </div>
                  )}
                </div>
              </section>
            )}

            {/* Visual Taste & Safety Pickers (Demo + Register) */}
            {showProfilePickers && (
              <>
                {/* 1. City */}
                <section aria-labelledby="step-city-heading">
                  <div className="mb-2.5 flex items-center justify-between">
                    <h2
                      id="step-city-heading"
                      className="font-display text-lg font-bold text-ink"
                    >
                      1. Where are we delivering?
                    </h2>
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-chilli">
                      <MapPin className="h-3.5 w-3.5" />
                      {city}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                    {SUPPORTED_CITIES.map((c) => {
                      const selected = city === c;
                      return (
                        <button
                          key={c}
                          type="button"
                          aria-pressed={selected}
                          onClick={() => setCity(c)}
                          className={`group flex flex-col items-start rounded-2xl border-2 p-3 text-left transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chilli ${
                            selected
                              ? "border-chilli bg-cream shadow-sm"
                              : "border-ink/10 bg-cream/60 hover:border-ink/30 hover:bg-cream"
                          }`}
                        >
                          <div className="flex w-full items-center justify-between">
                            <span className="font-display text-base font-bold text-ink">
                              {c}
                            </span>
                            {selected && (
                              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-chilli text-cream">
                                <Check className="h-3 w-3" />
                              </span>
                            )}
                          </div>
                          <span className="mt-0.5 text-xs text-ink/65">
                            {CITY_VIBES[c]}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </section>

                {/* 2. Diet */}
                <section aria-labelledby="step-diet-heading">
                  <h2
                    id="step-diet-heading"
                    className="mb-2.5 font-display text-lg font-bold text-ink"
                  >
                    2. What&apos;s on your plate?
                  </h2>
                  <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                    {DIET_CARDS.map((d) => {
                      const selected = diet === d.id;
                      return (
                        <button
                          key={d.id}
                          type="button"
                          aria-pressed={selected}
                          onClick={() => setDiet(d.id)}
                          className={`flex flex-col justify-between rounded-2xl border-2 p-3.5 text-left transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chilli ${
                            selected
                              ? "border-curry bg-cream shadow-sm"
                              : "border-ink/10 bg-cream/60 hover:border-ink/30 hover:bg-cream"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <VegMark vegType={d.vegType} jainFriendly={d.jain} />
                            {selected && (
                              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-curry text-cream">
                                <Check className="h-3 w-3" />
                              </span>
                            )}
                          </div>
                          <div className="mt-2.5">
                            <div className="font-display text-base font-bold text-ink">
                              {d.title}
                            </div>
                            <div className="mt-0.5 text-xs leading-snug text-ink/65">
                              {d.subtitle}
                            </div>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </section>

                {/* 3. Allergens */}
                <section aria-labelledby="step-allergens-heading">
                  <div className="mb-2.5 flex flex-wrap items-baseline justify-between gap-2">
                    <div>
                      <h2
                        id="step-allergens-heading"
                        className="font-display text-lg font-bold text-ink"
                      >
                        3. Keep these out of my food
                      </h2>
                      <p className="text-xs text-ink/65">
                        Genie blocks every dish containing your selected allergens—even
                        at checkout.
                      </p>
                    </div>
                    {allergens.length > 0 && (
                      <button
                        type="button"
                        onClick={() => setAllergens([])}
                        className="text-xs font-semibold text-ink/65 underline decoration-ink/30 underline-offset-2 hover:text-ink"
                      >
                        Clear all
                      </button>
                    )}
                  </div>

                  <div className="flex flex-wrap gap-2">
                    {SUPPORTED_ALLERGENS.map((alg) => {
                      const active = allergens.includes(alg);
                      return (
                        <button
                          key={alg}
                          type="button"
                          aria-pressed={active}
                          onClick={() => toggleAllergen(alg)}
                          className={`inline-flex items-center gap-1.5 rounded-full border-2 px-3.5 py-2 text-xs font-bold transition sm:text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chilli ${
                            active
                              ? "border-chilli bg-chilli text-cream shadow-sm"
                              : "border-ink/15 bg-cream text-ink/80 hover:border-ink/35 hover:text-ink"
                          }`}
                        >
                          {active ? (
                            <X className="h-3.5 w-3.5" />
                          ) : (
                            <span className="h-2 w-2 rounded-full bg-ink/25" />
                          )}
                          <span>
                            {active
                              ? `No ${ALLERGEN_LABELS[alg]}`
                              : ALLERGEN_LABELS[alg]}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </section>

                {/* 4. Budget */}
                <section aria-labelledby="step-budget-heading">
                  <div className="mb-2.5 flex items-center justify-between">
                    <h2
                      id="step-budget-heading"
                      className="font-display text-lg font-bold text-ink"
                    >
                      4. Comfortable meal budget
                    </h2>
                    <span className="tabular-nums text-xs font-bold text-curry">
                      {parsedBudget ? `Target: Rs. ${parsedBudget}` : "No budget cap"}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {BUDGET_PRESETS.map((preset) => {
                      const selected =
                        !customBudgetOpen && budget === preset.value;
                      return (
                        <button
                          key={preset.label}
                          type="button"
                          aria-pressed={selected}
                          onClick={() => {
                            setCustomBudgetOpen(false);
                            setBudget(preset.value);
                          }}
                          className={`rounded-xl border-2 px-4 py-2 text-xs font-bold tabular-nums transition sm:text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chilli ${
                            selected
                              ? "border-turmeric bg-turmeric/25 text-ink"
                              : "border-ink/15 bg-cream text-ink/75 hover:border-ink/35 hover:text-ink"
                          }`}
                        >
                          {preset.label}
                        </button>
                      );
                    })}

                    <button
                      type="button"
                      aria-pressed={customBudgetOpen}
                      onClick={() => {
                        setCustomBudgetOpen(true);
                        if (!budget) setBudget("400");
                      }}
                      className={`rounded-xl border-2 px-4 py-2 text-xs font-bold transition sm:text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chilli ${
                        customBudgetOpen
                          ? "border-turmeric bg-turmeric/25 text-ink"
                          : "border-ink/15 bg-cream text-ink/75 hover:border-ink/35 hover:text-ink"
                      }`}
                    >
                      Custom
                    </button>

                    {customBudgetOpen && (
                      <div className="relative flex items-center">
                        <IndianRupee className="pointer-events-none absolute left-3 h-3.5 w-3.5 text-ink/60" />
                        <input
                          type="number"
                          min={1}
                          step={50}
                          aria-label="Custom budget in Rupees"
                          value={budget}
                          onChange={(e) => setBudget(e.target.value)}
                          className="w-32 rounded-xl border-2 border-turmeric bg-cream py-1.5 pl-8 pr-3 text-sm font-bold tabular-nums text-ink focus:border-chilli focus:outline-none"
                        />
                      </div>
                    )}
                  </div>
                </section>
              </>
            )}

            {/* Submit CTA */}
            <div className="pt-1">
              <button
                type="submit"
                disabled={submitting}
                className="flex w-full items-center justify-center gap-2.5 rounded-2xl bg-chilli px-6 py-4 text-base font-bold text-cream shadow-md transition hover:opacity-95 disabled:opacity-60 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
              >
                <Sparkles className="h-5 w-5" />
                <span>
                  {submitting
                    ? "Warming up your tiffin…"
                    : mode === "demo"
                    ? "Summon My Genie — Start Instant Demo"
                    : mode === "login"
                    ? "Sign In & Open My Tiffin"
                    : "Create Account & Summon Genie"}
                </span>
                <ArrowRight className="h-5 w-5" />
              </button>

              {mode === "login" && (
                <p className="mt-3 text-center text-xs text-ink/65">
                  Just exploring?{" "}
                  <button
                    type="button"
                    onClick={() => setMode("demo")}
                    className="font-bold text-chilli underline underline-offset-2"
                  >
                    Try Instant Demo in one tap
                  </button>
                </p>
              )}
            </div>
          </form>
        </div>
      </div>
    </main>
  );
}
