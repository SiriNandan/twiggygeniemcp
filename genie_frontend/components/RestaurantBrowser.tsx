"use client";

import React, { FormEvent, useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  Clock,
  Flame,
  Navigation,
  RotateCcw,
  Search,
  Sparkles,
  Star,
  Store,
} from "lucide-react";
import {
  ALLERGEN_LABELS,
  DIET_LABELS,
  RestaurantSummary,
  SUPPORTED_CUISINES,
  UserProfile,
  fetchRestaurants,
  formatFriendlyError,
} from "@/lib/api";
import CuisineArt from "./CuisineArt";

const CRAVING_CHIPS = [
  "Something spicy under Rs. 300 in 30 minutes",
  "Get me a comforting light Jain lunch",
  "Crispy South Indian tiffin for evening",
  "Fragrant biryani with high ratings",
  "Wholesome healthy bowl under Rs. 350",
  "Order 8 paneer biryanis for the office",
];

type SpicePreset = "any" | "mild" | "medium" | "spicy";

export default function RestaurantBrowser({
  token,
  user,
  onAskGenie,
  onSelectRestaurant,
}: {
  token: string;
  user: UserProfile;
  onAskGenie: (prompt: string) => void;
  onSelectRestaurant: (restaurantId: string) => void;
}) {
  const [cravingInput, setCravingInput] = useState("");

  // Backend-supported GET /api/restaurants filter state
  const [searchInput, setSearchInput] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [cuisine, setCuisine] = useState<string>("");
  const [onlyOpen, setOnlyOpen] = useState<boolean>(true);
  const [maxEta, setMaxEta] = useState<number | undefined>(undefined);
  const [minRating, setMinRating] = useState<number | undefined>(undefined);
  const [maxPrice, setMaxPrice] = useState<number | undefined>(undefined);
  const [spicePreset, setSpicePreset] = useState<SpicePreset>("any");
  const [limit, setLimit] = useState<number>(24);

  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [totalFound, setTotalFound] = useState<number>(0);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedQuery(searchInput.trim()), 260);
    return () => clearTimeout(t);
  }, [searchInput]);

  const loadRestaurants = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const spiceParams =
        spicePreset === "mild"
          ? { max_spice_level: 2 }
          : spicePreset === "medium"
          ? { spice_level: 3 }
          : spicePreset === "spicy"
          ? { min_spice_level: 4 }
          : {};

      const res = await fetchRestaurants(token, {
        city: user.city,
        cuisine: cuisine || undefined,
        query: debouncedQuery || undefined,
        only_open: onlyOpen,
        max_eta: maxEta,
        min_rating: minRating,
        max_price: maxPrice,
        ...spiceParams,
        limit,
      });
      setRestaurants(res.restaurants);
      setTotalFound(res.total_found);
    } catch (err) {
      setError(formatFriendlyError(err));
    } finally {
      setLoading(false);
    }
  }, [
    token,
    user.city,
    user.diet,
    user.allergens,
    cuisine,
    debouncedQuery,
    onlyOpen,
    maxEta,
    minRating,
    maxPrice,
    spicePreset,
    limit,
  ]);

  useEffect(() => {
    loadRestaurants();
  }, [loadRestaurants]);

  function handleCravingSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = cravingInput.trim();
    if (!trimmed) return;
    setCravingInput("");
    onAskGenie(trimmed);
  }

  const hasActiveFilters =
    Boolean(debouncedQuery) ||
    Boolean(cuisine) ||
    !onlyOpen ||
    maxEta !== undefined ||
    minRating !== undefined ||
    maxPrice !== undefined ||
    spicePreset !== "any";

  function resetFilters() {
    setSearchInput("");
    setDebouncedQuery("");
    setCuisine("");
    setOnlyOpen(true);
    setMaxEta(undefined);
    setMinRating(undefined);
    setMaxPrice(undefined);
    setSpicePreset("any");
    setLimit(24);
  }

  const firstName = user.name.split(" ")[0] || "Friend";

  return (
    <div className="space-y-6">
      {/* Craving Hero Section */}
      <section
        aria-labelledby="craving-hero-heading"
        className="rounded-3xl border-2 border-ink/10 bg-semolina/75 p-5 shadow-sm sm:p-6"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-curry/30 bg-curry/10 px-2.5 py-0.5 text-[11px] font-bold text-curry">
              <Sparkles className="h-3 w-3" />
              Tailored for {DIET_LABELS[user.diet]}
              {user.allergens.length > 0
                ? ` · No ${user.allergens
                    .map((a) => ALLERGEN_LABELS[a] || a)
                    .join(", ")}`
                : ""}
            </span>
            <h1
              id="craving-hero-heading"
              className="mt-2 font-display text-2xl font-extrabold tracking-tight text-ink sm:text-3xl"
            >
              What are you craving in {user.city}, {firstName}?
            </h1>
          </div>

          {user.preferences?.last_order && (
            <button
              type="button"
              onClick={() =>
                onSelectRestaurant(user.preferences.last_order!.restaurant_id)
              }
              className="rounded-2xl border border-ink/15 bg-cream px-3 py-2 text-left text-xs transition hover:border-chilli/50"
            >
              <div className="font-bold text-ink/60">Last ordered from</div>
              <div className="font-display font-bold text-chilli">
                {user.preferences.last_order.restaurant_name} →
              </div>
            </button>
          )}
        </div>

        <form
          onSubmit={handleCravingSubmit}
          className="mt-4 flex flex-col gap-2 sm:flex-row"
        >
          <input
            type="text"
            value={cravingInput}
            onChange={(e) => setCravingInput(e.target.value)}
            placeholder="Tell the genie what you're craving… e.g. 'Hot masala dosa under Rs. 200'"
            className="flex-1 rounded-2xl border-2 border-ink/15 bg-cream px-4 py-3 text-sm text-ink placeholder:text-ink/45 focus:border-chilli focus:outline-none"
          />
          <button
            type="submit"
            disabled={!cravingInput.trim()}
            className="inline-flex items-center justify-center gap-2 rounded-2xl bg-chilli px-5 py-3 text-sm font-bold text-cream shadow-sm transition hover:opacity-95 disabled:opacity-45"
          >
            <Sparkles className="h-4 w-4" />
            <span>Ask Genie</span>
            <ArrowRight className="h-4 w-4" />
          </button>
        </form>

        <div className="mt-3.5 flex flex-wrap gap-2">
          {CRAVING_CHIPS.map((prompt) => (
            <button
              key={prompt}
              type="button"
              onClick={() => onAskGenie(prompt)}
              className="rounded-full border border-ink/15 bg-cream px-3 py-1.5 text-xs font-semibold text-ink/85 transition hover:border-chilli hover:bg-chilli/5 hover:text-chilli focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-chilli"
            >
              “{prompt}”
            </button>
          ))}
        </div>
      </section>

      {/* Restaurant Browser & Filters */}
      <section aria-labelledby="browser-heading" className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h2
              id="browser-heading"
              className="font-display text-xl font-extrabold text-ink sm:text-2xl"
            >
              Safe Kitchens in {user.city}
            </h2>
            <p className="text-xs text-ink/65">
              Every spot below serves dishes verified safe for your diet &amp;
              allergen shield.
            </p>
          </div>
          <div className="text-xs font-bold tabular-nums text-ink/70">
            {loading
              ? "Checking kitchens…"
              : `${totalFound} kitchen${totalFound === 1 ? "" : "s"} match`}
          </div>
        </div>

        {/* Cuisine Pill Strip */}
        <div
          role="group"
          aria-label="Filter by cuisine"
          className="flex gap-2 overflow-x-auto pb-1"
        >
          <button
            type="button"
            aria-pressed={cuisine === ""}
            onClick={() => setCuisine("")}
            className={`shrink-0 rounded-full border-2 px-3.5 py-1.5 text-xs font-bold transition ${
              cuisine === ""
                ? "border-ink bg-ink text-cream"
                : "border-ink/15 bg-cream text-ink/80 hover:border-ink/35"
            }`}
          >
            All Cuisines
          </button>
          {SUPPORTED_CUISINES.map((c) => {
            const active = cuisine === c;
            return (
              <button
                key={c}
                type="button"
                aria-pressed={active}
                onClick={() => setCuisine(active ? "" : c)}
                className={`shrink-0 rounded-full border-2 px-3.5 py-1.5 text-xs font-bold transition ${
                  active
                    ? "border-chilli bg-chilli text-cream"
                    : "border-ink/15 bg-cream text-ink/80 hover:border-ink/35"
                }`}
              >
                {c}
              </button>
            );
          })}
        </div>

        {/* Search + Backend Filter Bar */}
        <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-ink/10 bg-semolina/55 p-3">
          <div className="relative min-w-[200px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink/50" />
            <input
              type="search"
              aria-label="Search kitchens or dishes"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search dish or restaurant name…"
              className="w-full rounded-xl border border-ink/15 bg-cream py-2 pl-9 pr-3 text-xs font-medium text-ink placeholder:text-ink/45 focus:border-chilli focus:outline-none"
            />
          </div>

          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-ink/15 bg-cream px-3 py-2 text-xs font-bold text-ink">
            <input
              type="checkbox"
              checked={onlyOpen}
              onChange={(e) => setOnlyOpen(e.target.checked)}
              className="h-3.5 w-3.5 accent-curry"
            />
            <span>Open Now</span>
          </label>

          <select
            aria-label="Maximum delivery time"
            value={maxEta ?? ""}
            onChange={(e) =>
              setMaxEta(e.target.value ? Number(e.target.value) : undefined)
            }
            className="rounded-xl border border-ink/15 bg-cream px-2.5 py-2 text-xs font-bold text-ink focus:border-chilli focus:outline-none"
          >
            <option value="">Any ETA</option>
            <option value="25">Under 25 min</option>
            <option value="35">Under 35 min</option>
            <option value="45">Under 45 min</option>
          </select>

          <select
            aria-label="Minimum rating"
            value={minRating ?? ""}
            onChange={(e) =>
              setMinRating(e.target.value ? Number(e.target.value) : undefined)
            }
            className="rounded-xl border border-ink/15 bg-cream px-2.5 py-2 text-xs font-bold text-ink focus:border-chilli focus:outline-none"
          >
            <option value="">Any Rating</option>
            <option value="4">4.0★ &amp; up</option>
            <option value="4.3">4.3★ &amp; up</option>
            <option value="4.5">4.5★ &amp; up</option>
          </select>

          <select
            aria-label="Maximum dish price"
            value={maxPrice ?? ""}
            onChange={(e) =>
              setMaxPrice(e.target.value ? Number(e.target.value) : undefined)
            }
            className="rounded-xl border border-ink/15 bg-cream px-2.5 py-2 text-xs font-bold tabular-nums text-ink focus:border-chilli focus:outline-none"
          >
            <option value="">Any Dish Price</option>
            <option value="200">Dishes ≤ Rs. 200</option>
            <option value="300">Dishes ≤ Rs. 300</option>
            <option value="500">Dishes ≤ Rs. 500</option>
            {user.budget != null &&
              ![200, 300, 500].includes(user.budget) && (
                <option value={String(user.budget)}>
                  Within Budget (≤ Rs. {user.budget})
                </option>
              )}
          </select>

          <select
            aria-label="Spice level preference"
            value={spicePreset}
            onChange={(e) => setSpicePreset(e.target.value as SpicePreset)}
            className="rounded-xl border border-ink/15 bg-cream px-2.5 py-2 text-xs font-bold text-ink focus:border-chilli focus:outline-none"
          >
            <option value="any">Any Spice</option>
            <option value="mild">Mild (1–2)</option>
            <option value="medium">Medium (3)</option>
            <option value="spicy">Spicy (4–5)</option>
          </select>

          {hasActiveFilters && (
            <button
              type="button"
              onClick={resetFilters}
              className="inline-flex items-center gap-1 rounded-xl border border-chilli/35 bg-chilli/10 px-3 py-2 text-xs font-bold text-chilli hover:bg-chilli/15"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset
            </button>
          )}
        </div>

        {/* Error / Loading / Empty / Grid */}
        {error ? (
          <div
            role="alert"
            className="flex items-center justify-between gap-3 rounded-2xl border border-chilli/40 bg-chilli/10 p-4 text-sm text-ink"
          >
            <div className="flex items-center gap-2.5">
              <AlertCircle className="h-5 w-5 shrink-0 text-chilli" />
              <span>{error}</span>
            </div>
            <button
              type="button"
              onClick={loadRestaurants}
              className="shrink-0 rounded-xl bg-chilli px-3.5 py-1.5 text-xs font-bold text-cream"
            >
              Retry
            </button>
          </div>
        ) : loading ? (
          <div className="grid gap-4 sm:grid-cols-2">
            {Array.from({ length: 6 }).map((_, idx) => (
              <div
                key={idx}
                className="h-56 rounded-3xl border border-ink/10 bg-semolina/60 p-4 motion-safe:animate-pulse"
              />
            ))}
          </div>
        ) : restaurants.length === 0 ? (
          <div className="rounded-3xl border-2 border-dashed border-ink/15 bg-semolina/40 px-6 py-12 text-center">
            <Store className="mx-auto h-9 w-9 text-ink/45" />
            <h3 className="mt-3 font-display text-lg font-bold text-ink">
              No kitchens match those exact filters
            </h3>
            <p className="mx-auto mt-1 max-w-md text-xs text-ink/70">
              Try relaxing your delivery time, price cap, or spice filter—or ask
              Genie to hunt for creative alternatives in {user.city}.
            </p>
            {hasActiveFilters && (
              <button
                type="button"
                onClick={resetFilters}
                className="mt-4 inline-flex items-center gap-1.5 rounded-xl bg-chilli px-4 py-2 text-xs font-bold text-cream"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Clear Filters
              </button>
            )}
          </div>
        ) : (
          <>
            <div className="grid gap-4 sm:grid-cols-2">
              {restaurants.map((r) => (
                <article
                  key={r.id}
                  className="group flex flex-col justify-between rounded-3xl border-2 border-ink/10 bg-cream p-4 shadow-sm transition hover:border-chilli/50 hover:shadow-md"
                >
                  <div>
                    <CuisineArt
                      cuisine={r.cuisine}
                      priceBand={r.price_band}
                      isOpen={r.is_open}
                    />

                    <div className="mt-3.5 flex items-start justify-between gap-2">
                      <h3 className="font-display text-lg font-bold leading-snug text-ink group-hover:text-chilli">
                        {r.name}
                      </h3>
                      <span className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-turmeric/40 bg-turmeric/20 px-2 py-0.5 text-xs font-extrabold tabular-nums text-ink">
                        <Star className="h-3.5 w-3.5 fill-turmeric text-turmeric" />
                        {r.rating.toFixed(1)}
                      </span>
                    </div>

                    <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-ink/70">
                      {r.description}
                    </p>

                    <div className="mt-3 flex flex-wrap items-center gap-3 text-xs font-semibold text-ink/80">
                      <span className="inline-flex items-center gap-1 text-curry">
                        <Clock className="h-3.5 w-3.5" />
                        <span className="tabular-nums">{r.eta_minutes} min</span>
                      </span>
                      <span className="inline-flex items-center gap-1 text-ink/65">
                        <Navigation className="h-3 w-3" />
                        <span className="tabular-nums">{r.distance_km} km</span>
                      </span>
                      {r.min_dish_price != null && (
                        <span className="tabular-nums text-ink/80">
                          From <strong>Rs. {r.min_dish_price}</strong>
                        </span>
                      )}
                      {!r.is_open && (
                        <span className="text-chilli">
                          Hours: {r.open_hours}
                        </span>
                      )}
                    </div>

                    {r.matching_dishes_preview &&
                      r.matching_dishes_preview.length > 0 && (
                        <div className="mt-3 border-t border-ink/10 pt-2.5">
                          <div className="mb-1.5 text-[11px] font-bold uppercase tracking-wider text-ink/55">
                            Safe Picks Here
                          </div>
                          <div className="flex flex-wrap gap-1.5">
                            {r.matching_dishes_preview.map((d) => (
                              <span
                                key={d.id}
                                className="inline-flex items-center gap-1 rounded-lg border border-ink/10 bg-semolina/70 px-2 py-1 text-[11px] font-semibold text-ink"
                              >
                                <span className="truncate max-w-[140px]">
                                  {d.name}
                                </span>
                                <span className="tabular-nums font-bold text-chilli">
                                  Rs. {d.price}
                                </span>
                                {d.spice_level >= 4 && (
                                  <Flame className="h-3 w-3 fill-chilli text-chilli" />
                                )}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}
                  </div>

                  <button
                    type="button"
                    onClick={() => onSelectRestaurant(r.id)}
                    className="mt-4 flex w-full items-center justify-between rounded-2xl border border-ink/15 bg-semolina/75 px-4 py-2.5 text-xs font-bold text-ink transition group-hover:border-chilli group-hover:bg-chilli group-hover:text-cream focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chilli"
                  >
                    <span>
                      {r.is_open ? "Explore Safe Menu" : "Inspect Menu (Closed)"}
                    </span>
                    <ArrowRight className="h-4 w-4" />
                  </button>
                </article>
              ))}
            </div>

            {totalFound > restaurants.length && limit < 50 && (
              <div className="pt-2 text-center">
                <button
                  type="button"
                  onClick={() => setLimit(50)}
                  className="rounded-2xl border-2 border-ink/20 bg-semolina px-5 py-2.5 text-xs font-bold text-ink transition hover:border-chilli hover:text-chilli"
                >
                  Show all {Math.min(50, totalFound)} matching kitchens
                </button>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}
