"use client";

import React, { useMemo, useState } from "react";
import {
  ArrowRight,
  Clock,
  Lock,
  Minus,
  Plus,
  ShieldAlert,
  Star,
} from "lucide-react";
import {
  CartState,
  MenuDish,
  RestaurantSummary,
  ToolCallTrace,
  formatPlainIneligibleReason,
} from "@/lib/api";
import CuisineArt from "./CuisineArt";
import { SpiceMeter, VegMark } from "./DietaryIcons";

export default function ChatResultCards({
  traces,
  cart,
  busyDishId,
  onOpenRestaurant,
  onMutateDish,
}: {
  traces: ToolCallTrace[];
  cart: CartState;
  busyDishId: string | null;
  onOpenRestaurant: (restaurantId: string) => void;
  onMutateDish: (opts: {
    dishId: string;
    dishName: string;
    restaurantName?: string;
    quantity: number;
    setQuantity?: boolean;
  }) => Promise<void>;
}) {
  const [showAllMenuDishes, setShowAllMenuDishes] = useState(false);

  const qtyByDishId = useMemo(() => {
    const map: Record<string, number> = {};
    for (const it of cart.items) {
      map[it.dish_id] = it.quantity;
    }
    return map;
  }, [cart.items]);

  // Extract deduplicated restaurants and menu results from completed tool calls
  const { searchedRestaurants, menuBlocks } = useMemo(() => {
    const restMap = new Map<string, RestaurantSummary>();
    const menus: { restaurant: RestaurantSummary; dishes: MenuDish[] }[] = [];

    for (const t of traces) {
      if (t.running || !t.result || "error" in t.result) continue;

      if (t.name === "search_restaurants" && Array.isArray(t.result.restaurants)) {
        for (const raw of t.result.restaurants as RestaurantSummary[]) {
          if (raw?.id && !restMap.has(raw.id)) {
            restMap.set(raw.id, raw);
          }
        }
      } else if (
        t.name === "get_menu" &&
        t.result.restaurant &&
        Array.isArray(t.result.dishes)
      ) {
        menus.push({
          restaurant: t.result.restaurant as RestaurantSummary,
          dishes: t.result.dishes as MenuDish[],
        });
      }
    }

    // If get_menu already rendered a restaurant's full dishes, avoid duplicating its search card
    for (const m of menus) {
      if (m.restaurant?.id) {
        restMap.delete(m.restaurant.id);
      }
    }

    return {
      searchedRestaurants: Array.from(restMap.values()),
      menuBlocks: menus,
    };
  }, [traces]);

  if (!searchedRestaurants.length && !menuBlocks.length) {
    return null;
  }

  return (
    <div className="mt-3 space-y-3 border-t border-ink/10 pt-3">
      {/* Restaurant Cards from search_restaurants (with matching dish add buttons) */}
      {searchedRestaurants.length > 0 && (
        <div className="space-y-2.5">
          <div className="text-[11px] font-bold uppercase tracking-wider text-ink/60">
            Matching Kitchens ({searchedRestaurants.length})
          </div>
          <div className="grid gap-2.5 sm:grid-cols-2">
            {searchedRestaurants.slice(0, 6).map((r) => (
              <div
                key={r.id}
                className="flex flex-col justify-between rounded-2xl border border-ink/15 bg-cream p-3 shadow-sm"
              >
                <div>
                  <CuisineArt
                    cuisine={r.cuisine}
                    priceBand={r.price_band}
                    isOpen={r.is_open}
                    compact
                  />
                  <div className="mt-2 flex items-start justify-between gap-2">
                    <button
                      type="button"
                      onClick={() => onOpenRestaurant(r.id)}
                      className="text-left font-display text-sm font-bold text-ink hover:text-chilli"
                    >
                      {r.name}
                    </button>
                    <span className="inline-flex shrink-0 items-center gap-0.5 text-xs font-extrabold tabular-nums text-ink">
                      <Star className="h-3 w-3 fill-turmeric text-turmeric" />
                      {r.rating.toFixed(1)}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center gap-2 text-[11px] font-semibold text-ink/70">
                    <span className="inline-flex items-center gap-0.5 text-curry">
                      <Clock className="h-3 w-3" />
                      {r.eta_minutes}m
                    </span>
                    <span>·</span>
                    <span>{r.distance_km} km</span>
                    {r.min_dish_price != null && (
                      <>
                        <span>·</span>
                        <span className="tabular-nums">
                          From Rs. {r.min_dish_price}
                        </span>
                      </>
                    )}
                  </div>

                  {/* Quick-add matching preview dishes */}
                  {r.matching_dishes_preview &&
                    r.matching_dishes_preview.length > 0 && (
                      <div className="mt-2.5 space-y-1.5 border-t border-ink/10 pt-2">
                        {r.matching_dishes_preview.slice(0, 2).map((d) => {
                          const qty = qtyByDishId[d.id] || 0;
                          const isBusy = busyDishId === d.id;
                          return (
                            <div
                              key={d.id}
                              className="flex items-center justify-between gap-2 rounded-xl bg-semolina/65 px-2.5 py-1.5 text-xs"
                            >
                              <div className="min-w-0">
                                <div className="truncate font-semibold text-ink">
                                  {d.name}
                                </div>
                                <div className="flex items-center gap-2 text-[11px] text-ink/70">
                                  <span className="font-bold tabular-nums text-ink">
                                    Rs. {d.price}
                                  </span>
                                  <SpiceMeter level={d.spice_level} />
                                </div>
                              </div>

                              {!r.is_open ? (
                                <span className="text-[10px] font-bold text-ink/50">
                                  Closed
                                </span>
                              ) : qty > 0 ? (
                                <div className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-chilli bg-cream px-1 py-0.5">
                                  <button
                                    type="button"
                                    disabled={isBusy}
                                    aria-label={`Remove one ${d.name}`}
                                    onClick={() =>
                                      onMutateDish({
                                        dishId: d.id,
                                        dishName: d.name,
                                        restaurantName: r.name,
                                        quantity: qty - 1,
                                        setQuantity: true,
                                      })
                                    }
                                    className="p-0.5 text-chilli"
                                  >
                                    <Minus className="h-3 w-3" />
                                  </button>
                                  <span className="w-4 text-center text-[11px] font-extrabold tabular-nums">
                                    {qty}
                                  </span>
                                  <button
                                    type="button"
                                    disabled={isBusy}
                                    aria-label={`Add one more ${d.name}`}
                                    onClick={() =>
                                      onMutateDish({
                                        dishId: d.id,
                                        dishName: d.name,
                                        restaurantName: r.name,
                                        quantity: qty + 1,
                                        setQuantity: true,
                                      })
                                    }
                                    className="p-0.5 text-chilli"
                                  >
                                    <Plus className="h-3 w-3" />
                                  </button>
                                </div>
                              ) : (
                                <button
                                  type="button"
                                  disabled={isBusy}
                                  onClick={() =>
                                    onMutateDish({
                                      dishId: d.id,
                                      dishName: d.name,
                                      restaurantName: r.name,
                                      quantity: 1,
                                    })
                                  }
                                  className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-chilli px-2.5 py-1 text-[11px] font-bold text-cream hover:opacity-95 disabled:opacity-45"
                                >
                                  <Plus className="h-3 w-3" />
                                  Add
                                </button>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}
                </div>

                <button
                  type="button"
                  onClick={() => onOpenRestaurant(r.id)}
                  className="mt-2.5 inline-flex w-full items-center justify-between rounded-xl border border-ink/15 bg-semolina/70 px-3 py-1.5 text-[11px] font-bold text-ink transition hover:border-chilli hover:text-chilli"
                >
                  <span>Full Menu</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Dish Cards from get_menu */}
      {menuBlocks.map((block, bIdx) => {
        const visibleDishes = showAllMenuDishes
          ? block.dishes
          : block.dishes.slice(0, 6);
        return (
          <div key={`${block.restaurant.id}-${bIdx}`} className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-[11px] font-bold uppercase tracking-wider text-ink/65">
                Dishes from{" "}
                <span className="text-ink">{block.restaurant.name}</span>
              </div>
              <button
                type="button"
                onClick={() => onOpenRestaurant(block.restaurant.id)}
                className="inline-flex items-center gap-1 text-[11px] font-bold text-chilli hover:underline"
              >
                Open Full Kitchen Menu
                <ArrowRight className="h-3 w-3" />
              </button>
            </div>

            <div className="grid gap-2 sm:grid-cols-2">
              {visibleDishes.map((dish) => {
                const qty = qtyByDishId[dish.id] || 0;
                const isBusy = busyDishId === dish.id;
                const eligible = dish.eligible !== false;

                return (
                  <div
                    key={dish.id}
                    className={`flex flex-col justify-between rounded-2xl border p-3 ${
                      eligible
                        ? "border-ink/15 bg-cream"
                        : "border-dashed border-ink/15 bg-semolina/50 opacity-80"
                    }`}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <VegMark
                          vegType={dish.veg_type}
                          jainFriendly={dish.jain_friendly}
                        />
                        <span className="inline-flex items-center gap-0.5 text-[11px] font-bold tabular-nums text-ink/75">
                          <Star className="h-3 w-3 fill-turmeric text-turmeric" />
                          {dish.rating.toFixed(1)}
                        </span>
                      </div>
                      <div className="mt-1.5 font-display text-sm font-bold text-ink">
                        {dish.name}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-xs">
                        <span className="font-extrabold tabular-nums text-ink">
                          Rs. {dish.price}
                        </span>
                        <SpiceMeter level={dish.spice_level} />
                        <span className="tabular-nums text-[11px] text-ink/65">
                          {dish.eta_minutes}m
                        </span>
                      </div>
                      {!eligible && dish.ineligible_reason && (
                        <div className="mt-1.5 inline-flex items-center gap-1 text-[11px] font-bold text-chilli">
                          <ShieldAlert className="h-3 w-3 shrink-0" />
                          <span>
                            {formatPlainIneligibleReason(dish.ineligible_reason)}
                          </span>
                        </div>
                      )}
                    </div>

                    <div className="mt-2.5 flex justify-end">
                      {!eligible || !block.restaurant.is_open ? (
                        <button
                          type="button"
                          disabled
                          className="inline-flex cursor-not-allowed items-center gap-1 rounded-lg border border-ink/15 bg-semolina px-2.5 py-1 text-[11px] font-bold text-ink/50"
                        >
                          <Lock className="h-3 w-3" />
                          {!block.restaurant.is_open ? "Closed" : "Blocked"}
                        </button>
                      ) : qty > 0 ? (
                        <div className="inline-flex items-center gap-1 rounded-lg border border-chilli bg-cream px-1.5 py-0.5">
                          <button
                            type="button"
                            disabled={isBusy}
                            aria-label={`Decrease ${dish.name}`}
                            onClick={() =>
                              onMutateDish({
                                dishId: dish.id,
                                dishName: dish.name,
                                restaurantName: block.restaurant.name,
                                quantity: qty - 1,
                                setQuantity: true,
                              })
                            }
                            className="p-0.5 text-chilli"
                          >
                            <Minus className="h-3 w-3" />
                          </button>
                          <span className="w-5 text-center text-xs font-extrabold tabular-nums">
                            {qty}
                          </span>
                          <button
                            type="button"
                            disabled={isBusy}
                            aria-label={`Increase ${dish.name}`}
                            onClick={() =>
                              onMutateDish({
                                dishId: dish.id,
                                dishName: dish.name,
                                restaurantName: block.restaurant.name,
                                quantity: qty + 1,
                                setQuantity: true,
                              })
                            }
                            className="p-0.5 text-chilli"
                          >
                            <Plus className="h-3 w-3" />
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() =>
                            onMutateDish({
                              dishId: dish.id,
                              dishName: dish.name,
                              restaurantName: block.restaurant.name,
                              quantity: 1,
                            })
                          }
                          className="inline-flex items-center gap-1 rounded-lg bg-chilli px-3 py-1 text-xs font-bold text-cream hover:opacity-95 disabled:opacity-45"
                        >
                          <Plus className="h-3 w-3" />
                          Add
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            {block.dishes.length > 6 && (
              <button
                type="button"
                onClick={() => setShowAllMenuDishes((v) => !v)}
                className="text-xs font-bold text-chilli underline underline-offset-2"
              >
                {showAllMenuDishes
                  ? "Show fewer dishes"
                  : `Show all ${block.dishes.length} dishes`}
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
}
