"use client";

import React, { useState } from "react";
import {
  ArrowRight,
  Bike,
  Clock,
  Lock,
  Minus,
  Plus,
  ShoppingBag,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  CartState,
  clearCart,
  formatFriendlyError,
} from "@/lib/api";
import { VegMark } from "./DietaryIcons";

export const FREE_DELIVERY_THRESHOLD = 500;

export default function CartSidebar({
  cart,
  token,
  userBudget,
  busyDishId,
  onCartChange,
  onMutateDish,
  onOpenRestaurant,
  onReviewOrder,
  onErrorNotice,
}: {
  cart: CartState;
  token: string;
  userBudget?: number | null;
  busyDishId?: string | null;
  onCartChange: (c: CartState) => void;
  onMutateDish: (opts: {
    dishId: string;
    dishName: string;
    restaurantName?: string;
    quantity: number;
    setQuantity?: boolean;
  }) => Promise<void>;
  onOpenRestaurant?: (restaurantId: string) => void;
  onReviewOrder: () => void;
  onErrorNotice?: (msg: string) => void;
}) {
  const [clearing, setClearing] = useState(false);

  const totalItemsCount = cart.items.reduce((acc, it) => acc + it.quantity, 0);
  const progressPct = Math.min(
    100,
    Math.round((cart.subtotal / FREE_DELIVERY_THRESHOLD) * 100)
  );
  const amountToFreeDelivery = Math.max(
    0,
    FREE_DELIVERY_THRESHOLD - cart.subtotal
  );
  const freeDeliveryUnlocked = cart.subtotal >= FREE_DELIVERY_THRESHOLD;
  const overBudget =
    userBudget != null &&
    cart.estimated_total > 0 &&
    cart.estimated_total > userBudget;

  async function handleClear() {
    setClearing(true);
    try {
      const updated = await clearCart(token);
      onCartChange(updated);
    } catch (err) {
      onErrorNotice?.(formatFriendlyError(err));
    } finally {
      setClearing(false);
    }
  }

  return (
    <section
      aria-label="Your Tiffin Cart"
      className="rounded-3xl border-2 border-ink/10 bg-semolina/70 p-4 shadow-sm sm:p-5"
    >
      {/* Header */}
      <div className="mb-3.5 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-chilli/15 text-chilli">
            <ShoppingBag className="h-4 w-4" />
          </div>
          <div>
            <h2 className="font-display text-base font-extrabold text-ink">
              Your Tiffin
            </h2>
            {totalItemsCount > 0 && (
              <p className="text-[11px] font-semibold tabular-nums text-ink/65">
                {totalItemsCount} item{totalItemsCount === 1 ? "" : "s"}
              </p>
            )}
          </div>
        </div>

        {cart.items.length > 0 && (
          <button
            type="button"
            disabled={clearing}
            onClick={handleClear}
            className="inline-flex items-center gap-1 rounded-xl border border-ink/15 bg-cream px-2.5 py-1 text-xs font-bold text-ink/70 transition hover:border-chilli hover:text-chilli disabled:opacity-50"
          >
            <Trash2 className="h-3.5 w-3.5" />
            {clearing ? "Clearing…" : "Clear"}
          </button>
        )}
      </div>

      {cart.items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-ink/15 bg-cream/70 px-4 py-8 text-center">
          <Sparkles className="mx-auto h-6 w-6 text-turmeric" />
          <p className="mt-2 font-display text-sm font-bold text-ink">
            Your tiffin is waiting to be filled
          </p>
          <p className="mt-1 text-xs leading-relaxed text-ink/65">
            Pick safe dishes from any kitchen or tell Genie what you&apos;re
            craving! Free delivery kicks in at{" "}
            <strong className="text-ink">Rs. 500</strong>.
          </p>
        </div>
      ) : (
        <div className="space-y-3.5">
          {/* Restaurant Badge */}
          {cart.restaurant && (
            <div className="rounded-2xl border border-ink/12 bg-cream px-3.5 py-2.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                {onOpenRestaurant ? (
                  <button
                    type="button"
                    onClick={() => onOpenRestaurant(cart.restaurant!.id)}
                    className="truncate font-display text-sm font-bold text-ink hover:text-chilli"
                  >
                    {cart.restaurant.name} →
                  </button>
                ) : (
                  <div className="truncate font-display text-sm font-bold text-ink">
                    {cart.restaurant.name}
                  </div>
                )}

                {cart.eta_minutes != null && (
                  <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-curry/10 px-2 py-0.5 font-bold tabular-nums text-curry">
                    <Clock className="h-3 w-3" />
                    {cart.eta_minutes}m
                  </span>
                )}
              </div>
              <div className="mt-0.5 flex items-center justify-between text-[11px] text-ink/65">
                <span>
                  {cart.restaurant.cuisine} · {cart.restaurant.city}
                </span>
                {!cart.restaurant.is_open && (
                  <span className="inline-flex items-center gap-1 font-bold text-chilli">
                    <Lock className="h-3 w-3" />
                    Closed now
                  </span>
                )}
              </div>
            </div>
          )}

          {/* Free Delivery Progress Bar (Rs. 500 threshold) */}
          <div className="rounded-2xl border border-ink/10 bg-cream px-3.5 py-2.5">
            <div className="mb-1.5 flex items-center justify-between gap-2 text-xs">
              <span className="inline-flex items-center gap-1.5 font-bold text-ink">
                <Bike
                  className={`h-3.5 w-3.5 ${
                    freeDeliveryUnlocked ? "text-curry" : "text-turmeric"
                  }`}
                />
                {freeDeliveryUnlocked ? (
                  <span className="text-curry">
                    FREE delivery unlocked! (Saved Rs. 29)
                  </span>
                ) : (
                  <span>
                    Add{" "}
                    <strong className="tabular-nums text-chilli">
                      Rs. {amountToFreeDelivery}
                    </strong>{" "}
                    for FREE delivery
                  </span>
                )}
              </span>
              <span className="text-[11px] font-bold tabular-nums text-ink/60">
                {Math.min(cart.subtotal, FREE_DELIVERY_THRESHOLD)}/
                {FREE_DELIVERY_THRESHOLD}
              </span>
            </div>

            <div
              role="progressbar"
              aria-label="Progress towards free delivery at Rs. 500"
              aria-valuenow={Math.min(cart.subtotal, FREE_DELIVERY_THRESHOLD)}
              aria-valuemin={0}
              aria-valuemax={FREE_DELIVERY_THRESHOLD}
              className="h-2 w-full overflow-hidden rounded-full bg-semolina"
            >
              <div
                style={{ width: `${progressPct}%` }}
                className={`h-full rounded-full transition-all duration-300 ${
                  freeDeliveryUnlocked ? "bg-curry" : "bg-turmeric"
                }`}
              />
            </div>
          </div>

          {/* Itemized Dish List */}
          <div className="max-h-64 space-y-2 overflow-y-auto pr-0.5">
            {cart.items.map((item) => {
              const isBusy = busyDishId === item.dish_id;
              return (
                <div
                  key={item.dish_id}
                  className="flex items-center justify-between gap-2.5 rounded-2xl border border-ink/10 bg-cream px-3 py-2.5 text-xs"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <VegMark
                        vegType={item.veg_type}
                        jainFriendly={item.jain_friendly}
                      />
                      <span className="truncate font-bold text-ink">
                        {item.name}
                      </span>
                    </div>
                    <div className="mt-0.5 pl-5 text-[11px] tabular-nums text-ink/65">
                      Rs. {item.unit_price} × {item.quantity} ={" "}
                      <strong className="text-ink">Rs. {item.line_total}</strong>
                    </div>
                  </div>

                  <div className="inline-flex shrink-0 items-center gap-1 rounded-xl border border-chilli/40 bg-semolina/55 px-1.5 py-1">
                    <button
                      type="button"
                      disabled={isBusy}
                      aria-label={`Decrease quantity of ${item.name}`}
                      onClick={() =>
                        onMutateDish({
                          dishId: item.dish_id,
                          dishName: item.name,
                          restaurantName: cart.restaurant?.name,
                          quantity: item.quantity - 1,
                          setQuantity: true,
                        })
                      }
                      className="rounded-md p-1 text-chilli transition hover:bg-cream disabled:opacity-40"
                    >
                      <Minus className="h-3 w-3" />
                    </button>
                    <span className="w-5 text-center font-extrabold tabular-nums text-ink">
                      {item.quantity}
                    </span>
                    <button
                      type="button"
                      disabled={isBusy}
                      aria-label={`Increase quantity of ${item.name}`}
                      onClick={() =>
                        onMutateDish({
                          dishId: item.dish_id,
                          dishName: item.name,
                          restaurantName: cart.restaurant?.name,
                          quantity: item.quantity + 1,
                          setQuantity: true,
                        })
                      }
                      className="rounded-md p-1 text-chilli transition hover:bg-cream disabled:opacity-40"
                    >
                      <Plus className="h-3 w-3" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Clear Bill & GST Breakdown */}
          <div className="space-y-1.5 rounded-2xl border border-ink/10 bg-cream p-3.5 text-xs">
            <div className="flex justify-between text-ink/75">
              <span>Item Subtotal</span>
              <span className="font-semibold tabular-nums text-ink">
                Rs. {cart.subtotal}
              </span>
            </div>

            <div className="flex justify-between text-ink/75">
              <span>Delivery Partner Fee</span>
              {cart.delivery_fee === 0 ? (
                <span className="inline-flex items-center gap-1.5 font-bold tabular-nums text-curry">
                  <span className="text-ink/40 line-through">Rs. 29</span>
                  <span>FREE</span>
                </span>
              ) : (
                <span className="font-semibold tabular-nums text-ink">
                  Rs. {cart.delivery_fee}
                </span>
              )}
            </div>

            <div className="flex justify-between text-ink/75">
              <span>GST &amp; Taxes (5%)</span>
              <span className="font-semibold tabular-nums text-ink">
                Rs. {cart.taxes}
              </span>
            </div>

            <div className="flex items-baseline justify-between border-t border-ink/10 pt-2 text-sm font-extrabold text-ink">
              <span>Estimated Total</span>
              <span className="font-display text-base tabular-nums text-chilli">
                Rs. {cart.estimated_total}
              </span>
            </div>

            {overBudget && (
              <div className="mt-1 rounded-xl border border-turmeric/45 bg-turmeric/15 px-2.5 py-1.5 text-[11px] font-semibold text-ink">
                Heads up: Rs. {cart.estimated_total - (userBudget || 0)} above
                your Rs. {userBudget} target budget.
              </div>
            )}
          </div>

          {/* Primary Review & Confirm CTA */}
          <button
            type="button"
            disabled={cart.restaurant?.is_open === false}
            onClick={onReviewOrder}
            className="flex w-full items-center justify-center gap-2 rounded-2xl bg-chilli px-4 py-3 text-sm font-bold text-cream shadow-sm transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chilli"
          >
            <span>
              {cart.restaurant?.is_open === false
                ? "Kitchen Currently Closed"
                : "Review & Confirm Order"}
            </span>
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      )}
    </section>
  );
}
