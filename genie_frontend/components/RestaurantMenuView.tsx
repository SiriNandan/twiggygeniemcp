"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  Clock,
  Lock,
  Minus,
  Navigation,
  Plus,
  RotateCcw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Star,
} from "lucide-react";
import {
  ALLERGEN_LABELS,
  CartState,
  MenuDish,
  RestaurantSummary,
  UserProfile,
  fetchRestaurantMenu,
  formatFriendlyError,
  formatPlainIneligibleReason,
} from "@/lib/api";
import CuisineArt, { formatPriceBand } from "./CuisineArt";
import { SpiceMeter, VegMark } from "./DietaryIcons";

type MenuSpiceFilter = "any" | "mild" | "medium" | "spicy";

export default function RestaurantMenuView({
  token,
  user,
  restaurantId,
  cart,
  busyDishId,
  onBack,
  onAskGenie,
  onMutateDish,
}: {
  token: string;
  user: UserProfile;
  restaurantId: string;
  cart: CartState;
  busyDishId: string | null;
  onBack: () => void;
  onAskGenie: (prompt: string) => void;
  onMutateDish: (opts: {
    dishId: string;
    dishName: string;
    restaurantName?: string;
    quantity: number;
    setQuantity?: boolean;
  }) => Promise<void>;
}) {
  const [restaurant, setRestaurant] = useState<RestaurantSummary | null>(null);
  const [dishes, setDishes] = useState<MenuDish[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Backend-supported GET /api/restaurants/{id}/menu filters
  const [searchInput, setSearchInput] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [maxPrice, setMaxPrice] = useState<number | undefined>(undefined);
  const [spiceFilter, setSpiceFilter] = useState<MenuSpiceFilter>("any");
  const [hideIneligible, setHideIneligible] = useState<boolean>(false);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedQuery(searchInput.trim()), 240);
    return () => clearTimeout(t);
  }, [searchInput]);

  const loadMenu = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const spiceParams =
        spiceFilter === "mild"
          ? { max_spice_level: 2 }
          : spiceFilter === "medium"
          ? { spice_level: 3 }
          : spiceFilter === "spicy"
          ? { min_spice_level: 4 }
          : {};

      const res = await fetchRestaurantMenu(token, restaurantId, {
        include_ineligible: !hideIneligible,
        query: debouncedQuery || undefined,
        max_price: maxPrice,
        ...spiceParams,
      });
      setRestaurant(res.restaurant);
      setDishes(res.dishes);
    } catch (err) {
      setError(formatFriendlyError(err));
    } finally {
      setLoading(false);
    }
  }, [
    token,
    restaurantId,
    user.diet,
    user.allergens,
    hideIneligible,
    debouncedQuery,
    maxPrice,
    spiceFilter,
  ]);

  useEffect(() => {
    loadMenu();
  }, [loadMenu]);

  const qtyByDishId = useMemo(() => {
    const map: Record<string, number> = {};
    for (const item of cart.items) {
      map[item.dish_id] = item.quantity;
    }
    return map;
  }, [cart.items]);

  const eligibleCount = useMemo(
    () => dishes.filter((d) => d.eligible).length,
    [dishes]
  );
  const ineligibleCount = useMemo(
    () => dishes.filter((d) => !d.eligible).length,
    [dishes]
  );

  const hasFilters =
    Boolean(debouncedQuery) || maxPrice !== undefined || spiceFilter !== "any";

  return (
    <div className="space-y-5">
      {/* Top Breadcrumb + Ask Genie */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 rounded-xl border border-ink/15 bg-semolina/80 px-3.5 py-2 text-xs font-bold text-ink transition hover:border-chilli hover:text-chilli focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chilli"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Kitchens
        </button>

        {restaurant && (
          <button
            type="button"
            onClick={() =>
              onAskGenie(
                `Show me the best dishes for my diet and budget from ${restaurant.name} (${restaurant.id}).`
              )
            }
            className="inline-flex items-center gap-1.5 rounded-xl border border-chilli/35 bg-chilli/10 px-3.5 py-2 text-xs font-bold text-chilli transition hover:bg-chilli hover:text-cream"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Ask Genie to Pick From Here
          </button>
        )}
      </div>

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
            onClick={loadMenu}
            className="rounded-xl bg-chilli px-3.5 py-1.5 text-xs font-bold text-cream"
          >
            Retry
          </button>
        </div>
      ) : loading && !restaurant ? (
        <div className="space-y-4">
          <div className="h-36 rounded-3xl border border-ink/10 bg-semolina/60 motion-safe:animate-pulse" />
          <div className="grid gap-3 sm:grid-cols-2">
            {Array.from({ length: 6 }).map((_, i) => (
              <div
                key={i}
                className="h-36 rounded-2xl border border-ink/10 bg-semolina/50 motion-safe:animate-pulse"
              />
            ))}
          </div>
        </div>
      ) : restaurant ? (
        <>
          {/* Restaurant Header Card */}
          <section className="rounded-3xl border-2 border-ink/10 bg-semolina/70 p-5 sm:p-6">
            <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
              <div className="space-y-2">
                <CuisineArt
                  cuisine={restaurant.cuisine}
                  priceBand={restaurant.price_band}
                  isOpen={restaurant.is_open}
                  compact
                />
                <h1 className="font-display text-2xl font-extrabold tracking-tight text-ink sm:text-3xl">
                  {restaurant.name}
                </h1>
                <p className="max-w-xl text-xs leading-relaxed text-ink/75 sm:text-sm">
                  {restaurant.description}
                </p>
              </div>

              <div className="flex shrink-0 flex-wrap items-center gap-2 sm:flex-col sm:items-end">
                <span className="inline-flex items-center gap-1 rounded-xl border border-turmeric/50 bg-turmeric/25 px-3 py-1 text-sm font-extrabold tabular-nums text-ink">
                  <Star className="h-4 w-4 fill-turmeric text-turmeric" />
                  {restaurant.rating.toFixed(1)}
                </span>
                <span className="text-xs font-semibold text-ink/70">
                  {formatPriceBand(restaurant.price_band)} · {restaurant.city}
                </span>
              </div>
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-4 border-t border-ink/10 pt-3.5 text-xs font-semibold text-ink/80">
              <span className="inline-flex items-center gap-1 text-curry">
                <Clock className="h-3.5 w-3.5" />
                <span className="tabular-nums">~{restaurant.eta_minutes} min delivery</span>
              </span>
              <span className="inline-flex items-center gap-1 text-ink/70">
                <Navigation className="h-3.5 w-3.5" />
                <span className="tabular-nums">{restaurant.distance_km} km away</span>
              </span>
              <span className="text-ink/70">Hours: {restaurant.open_hours}</span>
              <span className="inline-flex items-center gap-1 rounded-full border border-curry/30 bg-curry/10 px-2.5 py-0.5 text-[11px] font-bold text-curry">
                <ShieldCheck className="h-3.5 w-3.5" />
                {eligibleCount} safe for you
                {!hideIneligible && ineligibleCount > 0
                  ? ` · ${ineligibleCount} guarded`
                  : ""}
              </span>
            </div>

            {!restaurant.is_open && (
              <div
                role="status"
                className="mt-4 flex items-center gap-2 rounded-2xl border border-chilli/40 bg-chilli/10 px-4 py-3 text-xs font-bold text-chilli"
              >
                <Lock className="h-4 w-4 shrink-0" />
                <span>
                  This kitchen is currently closed (open hours:{" "}
                  {restaurant.open_hours}). You can browse the menu, or switch to
                  an open kitchen to order now.
                </span>
              </div>
            )}
          </section>

          {/* Menu Filter Controls */}
          <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-ink/10 bg-semolina/50 p-3">
            <div className="relative min-w-[190px] flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink/50" />
              <input
                type="search"
                aria-label="Search dishes on this menu"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search dishes on this menu…"
                className="w-full rounded-xl border border-ink/15 bg-cream py-2 pl-9 pr-3 text-xs font-medium text-ink placeholder:text-ink/45 focus:border-chilli focus:outline-none"
              />
            </div>

            <select
              aria-label="Filter menu by maximum price"
              value={maxPrice ?? ""}
              onChange={(e) =>
                setMaxPrice(e.target.value ? Number(e.target.value) : undefined)
              }
              className="rounded-xl border border-ink/15 bg-cream px-2.5 py-2 text-xs font-bold tabular-nums text-ink focus:border-chilli focus:outline-none"
            >
              <option value="">Any Price</option>
              <option value="180">≤ Rs. 180</option>
              <option value="250">≤ Rs. 250</option>
              <option value="400">≤ Rs. 400</option>
              {user.budget != null &&
                ![180, 250, 400].includes(user.budget) && (
                  <option value={String(user.budget)}>
                    ≤ Rs. {user.budget} (Budget)
                  </option>
                )}
            </select>

            <select
              aria-label="Filter menu by spice level"
              value={spiceFilter}
              onChange={(e) =>
                setSpiceFilter(e.target.value as MenuSpiceFilter)
              }
              className="rounded-xl border border-ink/15 bg-cream px-2.5 py-2 text-xs font-bold text-ink focus:border-chilli focus:outline-none"
            >
              <option value="any">Any Spice</option>
              <option value="mild">Mild (1–2)</option>
              <option value="medium">Medium (3)</option>
              <option value="spicy">Spicy (4–5)</option>
            </select>

            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-ink/15 bg-cream px-3 py-2 text-xs font-bold text-ink">
              <input
                type="checkbox"
                checked={hideIneligible}
                onChange={(e) => setHideIneligible(e.target.checked)}
                className="h-3.5 w-3.5 accent-curry"
              />
              <span>Safe dishes only</span>
            </label>

            {hasFilters && (
              <button
                type="button"
                onClick={() => {
                  setSearchInput("");
                  setDebouncedQuery("");
                  setMaxPrice(undefined);
                  setSpiceFilter("any");
                }}
                className="inline-flex items-center gap-1 rounded-xl border border-chilli/35 bg-chilli/10 px-3 py-2 text-xs font-bold text-chilli"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Reset
              </button>
            )}
          </div>

          {/* Dishes Grid */}
          {dishes.length === 0 ? (
            <div className="rounded-3xl border-2 border-dashed border-ink/15 bg-semolina/35 px-6 py-10 text-center">
              <p className="font-display text-base font-bold text-ink">
                No dishes match those menu filters
              </p>
              <p className="mt-1 text-xs text-ink/65">
                Try clearing your search, price, or spice filter to see the full
                menu.
              </p>
            </div>
          ) : (
            <div className="grid gap-3.5 sm:grid-cols-2">
              {dishes.map((dish) => {
                const qty = qtyByDishId[dish.id] || 0;
                const isBusy = busyDishId === dish.id;
                const disabledForOrder = !dish.eligible || !restaurant.is_open;
                const plainReason = !dish.eligible
                  ? formatPlainIneligibleReason(dish.ineligible_reason)
                  : null;

                return (
                  <article
                    key={dish.id}
                    aria-disabled={!dish.eligible}
                    className={`flex flex-col justify-between rounded-2xl border-2 p-4 transition ${
                      dish.eligible
                        ? "border-ink/10 bg-cream shadow-sm hover:border-ink/25"
                        : "border-dashed border-ink/15 bg-semolina/45 opacity-80"
                    }`}
                  >
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <VegMark
                          vegType={dish.veg_type}
                          jainFriendly={dish.jain_friendly}
                          showLabel
                        />
                        <span className="inline-flex items-center gap-1 text-xs font-bold tabular-nums text-ink/75">
                          <Star className="h-3.5 w-3.5 fill-turmeric text-turmeric" />
                          {dish.rating.toFixed(1)}
                        </span>
                      </div>

                      <h2
                        className={`mt-2 font-display text-base font-bold leading-snug ${
                          dish.eligible ? "text-ink" : "text-ink/65"
                        }`}
                      >
                        {dish.name}
                      </h2>

                      <div className="mt-1.5 flex flex-wrap items-center gap-3 text-xs">
                        <span className="font-extrabold tabular-nums text-ink">
                          Rs. {dish.price}
                        </span>
                        <SpiceMeter level={dish.spice_level} />
                        <span className="inline-flex items-center gap-1 tabular-nums text-ink/65">
                          <Clock className="h-3 w-3" />
                          {dish.eta_minutes}m
                        </span>
                      </div>

                      {dish.allergens.length > 0 && (
                        <div className="mt-2 flex flex-wrap gap-1">
                          {dish.allergens.map((a) => {
                            const isUserAllergen = user.allergens.includes(a);
                            return (
                              <span
                                key={a}
                                className={`rounded-md px-1.5 py-0.5 text-[10px] font-bold ${
                                  isUserAllergen
                                    ? "bg-chilli/15 text-chilli"
                                    : "bg-semolina text-ink/65"
                                }`}
                              >
                                {ALLERGEN_LABELS[a] || a}
                              </span>
                            );
                          })}
                        </div>
                      )}

                      {/* Plain-English ineligible reason */}
                      {!dish.eligible && plainReason && (
                        <div className="mt-2.5 inline-flex items-center gap-1.5 rounded-xl border border-chilli/30 bg-chilli/10 px-2.5 py-1.5 text-xs font-bold text-chilli">
                          <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                          <span>{plainReason}</span>
                        </div>
                      )}
                    </div>

                    <div className="mt-4 flex items-center justify-between border-t border-ink/10 pt-3">
                      <span className="text-[11px] font-medium text-ink/55">
                        Prep {dish.prep_minutes} min
                      </span>

                      {!dish.eligible ? (
                        <button
                          type="button"
                          disabled
                          className="inline-flex cursor-not-allowed items-center gap-1.5 rounded-xl border border-ink/15 bg-semolina px-3 py-1.5 text-xs font-bold text-ink/50"
                        >
                          <Lock className="h-3.5 w-3.5" />
                          Unavailable for You
                        </button>
                      ) : !restaurant.is_open ? (
                        <button
                          type="button"
                          disabled
                          className="inline-flex cursor-not-allowed items-center gap-1.5 rounded-xl border border-ink/15 bg-semolina px-3 py-1.5 text-xs font-bold text-ink/50"
                        >
                          <Lock className="h-3.5 w-3.5" />
                          Kitchen Closed
                        </button>
                      ) : qty > 0 ? (
                        <div className="inline-flex items-center gap-1 rounded-xl border-2 border-chilli bg-cream px-1.5 py-1">
                          <button
                            type="button"
                            disabled={isBusy}
                            aria-label={`Decrease quantity of ${dish.name}`}
                            onClick={() =>
                              onMutateDish({
                                dishId: dish.id,
                                dishName: dish.name,
                                restaurantName: restaurant.name,
                                quantity: qty - 1,
                                setQuantity: true,
                              })
                            }
                            className="rounded-lg p-1 text-chilli transition hover:bg-chilli/10 disabled:opacity-40"
                          >
                            <Minus className="h-3.5 w-3.5" />
                          </button>
                          <span className="w-6 text-center text-xs font-extrabold tabular-nums text-ink">
                            {qty}
                          </span>
                          <button
                            type="button"
                            disabled={isBusy}
                            aria-label={`Increase quantity of ${dish.name}`}
                            onClick={() =>
                              onMutateDish({
                                dishId: dish.id,
                                dishName: dish.name,
                                restaurantName: restaurant.name,
                                quantity: qty + 1,
                                setQuantity: true,
                              })
                            }
                            className="rounded-lg p-1 text-chilli transition hover:bg-chilli/10 disabled:opacity-40"
                          >
                            <Plus className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          disabled={disabledForOrder || isBusy}
                          onClick={() =>
                            onMutateDish({
                              dishId: dish.id,
                              dishName: dish.name,
                              restaurantName: restaurant.name,
                              quantity: 1,
                            })
                          }
                          className="inline-flex items-center gap-1.5 rounded-xl bg-chilli px-4 py-1.5 text-xs font-bold text-cream shadow-sm transition hover:opacity-95 disabled:opacity-45 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chilli"
                        >
                          <Plus className="h-3.5 w-3.5" />
                          {isBusy ? "Adding…" : "Add"}
                        </button>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </>
      ) : null}
    </div>
  );
}
