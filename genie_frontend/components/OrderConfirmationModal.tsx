"use client";

import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Clock,
  MapPin,
  RefreshCw,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  ApiError,
  OrderPreview,
  OrderState,
  formatFriendlyError,
  placeOrderApi,
  previewOrderApi,
} from "@/lib/api";
import { VegMark } from "./DietaryIcons";
import TiffinGenie from "./TiffinGenie";

export default function OrderConfirmationModal({
  open,
  token,
  initialPreview,
  onClose,
  onOrderPlaced,
}: {
  open: boolean;
  token: string;
  initialPreview: OrderPreview | null;
  onClose: () => void;
  onOrderPlaced: (order: OrderState) => Promise<void> | void;
}) {
  const [preview, setPreview] = useState<OrderPreview | null>(initialPreview);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [placing, setPlacing] = useState(false);
  const [highValueChecked, setHighValueChecked] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);

  async function loadFreshPreview() {
    setLoadingPreview(true);
    setError(null);
    setHighValueChecked(false);
    try {
      const fresh = await previewOrderApi(token);
      setPreview(fresh);
    } catch (err) {
      setError(formatFriendlyError(err));
    } finally {
      setLoadingPreview(false);
    }
  }

  useEffect(() => {
    if (!open) {
      setPreview(null);
      setError(null);
      setHighValueChecked(false);
      return;
    }
    if (initialPreview) {
      setPreview(initialPreview);
      setError(null);
      setHighValueChecked(false);
    } else {
      loadFreshPreview();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initialPreview]);

  // Countdown timer for confirmation_id expiration
  useEffect(() => {
    if (!open || !preview?.expires_at) {
      setSecondsLeft(null);
      return;
    }
    const updateClock = () => {
      const diffSec = Math.max(
        0,
        Math.floor((new Date(preview.expires_at).getTime() - Date.now()) / 1000)
      );
      setSecondsLeft(diffSec);
    };
    updateClock();
    const id = setInterval(updateClock, 1000);
    return () => clearInterval(id);
  }, [open, preview?.expires_at]);

  useEffect(() => {
    if (!open) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape" && !placing) onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, placing, onClose]);

  if (!open) return null;

  const needsHighValueConfirm = Boolean(
    preview &&
      (preview.requires_high_value_confirm || preview.total_amount > 2000)
  );
  const isExpired = secondsLeft !== null && secondsLeft <= 0;

  async function handleConfirmPlaceOrder() {
    if (!preview || placing) return;
    if (needsHighValueConfirm && !highValueChecked) {
      setError(
        "Please tick the confirmation checkbox for orders over Rs. 2,000 before placing your order."
      );
      return;
    }

    setPlacing(true);
    setError(null);
    try {
      const placed = await placeOrderApi(token, {
        confirmation_id: preview.confirmation_id,
        high_value_confirmed: needsHighValueConfirm ? highValueChecked : false,
      });
      await onOrderPlaced(placed);
    } catch (err) {
      if (
        err instanceof ApiError &&
        (err.code === "CONFIRMATION_EXPIRED" ||
          err.code === "CONFIRMATION_INVALIDATED" ||
          err.code === "CONFIRMATION_ALREADY_USED")
      ) {
        setError(formatFriendlyError(err));
        try {
          const refreshed = await previewOrderApi(token);
          setPreview(refreshed);
          setHighValueChecked(false);
        } catch {
          // Keep friendly error visible
        }
      } else {
        setError(formatFriendlyError(err));
      }
    } finally {
      setPlacing(false);
    }
  }

  const formattedTimer =
    secondsLeft != null
      ? `${String(Math.floor(secondsLeft / 60)).padStart(2, "0")}:${String(
          secondsLeft % 60
        ).padStart(2, "0")}`
      : null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-0 backdrop-blur-[2px] sm:items-center sm:p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget && !placing) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirm-order-title"
        className="max-h-[92vh] w-full max-w-lg overflow-y-auto rounded-t-3xl border-2 border-ink/15 bg-cream p-5 shadow-2xl sm:rounded-3xl sm:p-6"
      >
        {/* Top Bar */}
        <div className="flex items-start justify-between gap-3 border-b border-ink/10 pb-4">
          <div className="flex items-center gap-3">
            <TiffinGenie mood="preview" size="sm" />
            <div>
              <h2
                id="confirm-order-title"
                className="font-display text-xl font-extrabold text-ink"
              >
                Review &amp; Confirm Order
              </h2>
              <p className="text-xs text-ink/65">
                Nothing is placed until you tap Confirm below.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {formattedTimer && (
              <span
                title="Preview lock timer"
                className={`rounded-full px-2.5 py-1 text-[11px] font-bold tabular-nums ${
                  isExpired
                    ? "bg-chilli/15 text-chilli"
                    : "bg-semolina text-ink/75"
                }`}
              >
                {isExpired ? "Expired" : `${formattedTimer}`}
              </span>
            )}
            <button
              type="button"
              disabled={placing}
              onClick={onClose}
              aria-label="Close confirmation screen"
              className="rounded-xl border border-ink/15 bg-semolina p-1.5 text-ink hover:bg-semolina/70"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="mt-4 flex items-start gap-2.5 rounded-2xl border border-chilli/40 bg-chilli/10 p-3.5 text-xs font-semibold text-ink"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-chilli" />
            <span>{error}</span>
          </div>
        )}

        {loadingPreview ? (
          <div className="py-12 text-center">
            <RefreshCw className="mx-auto h-6 w-6 animate-spin text-chilli" />
            <p className="mt-2 font-display text-sm font-bold text-ink">
              Checking guardrails &amp; calculating your bill…
            </p>
          </div>
        ) : preview ? (
          <div className="mt-4 space-y-4">
            {/* Kitchen & Delivery Destination */}
            <div className="rounded-2xl border border-ink/12 bg-semolina/65 p-3.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                <div className="font-display text-base font-bold text-ink">
                  {preview.restaurant?.name || "Selected Kitchen"}
                </div>
                {preview.eta_minutes != null && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-curry/15 px-2.5 py-0.5 font-bold tabular-nums text-curry">
                    <Clock className="h-3 w-3" />
                    ~{preview.eta_minutes} min
                  </span>
                )}
              </div>
              <div className="mt-1.5 flex items-start gap-1.5 text-ink/75">
                <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-chilli" />
                <span>
                  Delivering to:{" "}
                  <strong className="text-ink">{preview.delivery_address}</strong>
                </span>
              </div>
            </div>

            {/* Itemized Dishes */}
            <div className="rounded-2xl border border-ink/10 bg-cream p-3.5">
              <div className="mb-2 flex items-center justify-between text-[11px] font-bold uppercase tracking-wider text-ink/55">
                <span>Items Verified Safe</span>
                <span className="inline-flex items-center gap-1 text-curry">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Guardrails Passed
                </span>
              </div>
              <div className="divide-y divide-ink/10">
                {preview.items.map((it) => (
                  <div
                    key={it.dish_id}
                    className="flex items-center justify-between gap-2 py-2 text-xs"
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <VegMark
                        vegType={it.veg_type}
                        jainFriendly={it.jain_friendly}
                      />
                      <span className="truncate font-semibold text-ink">
                        {it.name}
                      </span>
                      <span className="shrink-0 rounded-md bg-semolina px-1.5 py-0.5 font-bold tabular-nums text-ink/75">
                        ×{it.quantity}
                      </span>
                    </div>
                    <span className="shrink-0 font-bold tabular-nums text-ink">
                      Rs. {it.line_total}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Bill Breakdown */}
            <div className="space-y-1.5 rounded-2xl border border-ink/10 bg-semolina/45 p-4 text-xs">
              <div className="flex justify-between text-ink/75">
                <span>Item Subtotal</span>
                <span className="font-semibold tabular-nums text-ink">
                  Rs. {preview.subtotal}
                </span>
              </div>
              <div className="flex justify-between text-ink/75">
                <span>Delivery Partner Fee</span>
                <span
                  className={`font-bold tabular-nums ${
                    preview.delivery_fee === 0 ? "text-curry" : "text-ink"
                  }`}
                >
                  {preview.delivery_fee === 0
                    ? "FREE"
                    : `Rs. ${preview.delivery_fee}`}
                </span>
              </div>
              <div className="flex justify-between text-ink/75">
                <span>GST &amp; Taxes (5%)</span>
                <span className="font-semibold tabular-nums text-ink">
                  Rs. {preview.taxes}
                </span>
              </div>
              <div className="flex items-baseline justify-between border-t border-ink/15 pt-2.5 text-base font-extrabold text-ink">
                <span>Total to Pay</span>
                <span className="font-display text-xl tabular-nums text-chilli">
                  Rs. {preview.total_amount}
                </span>
              </div>
            </div>

            {/* Budget Warning */}
            {preview.budget_exceeded && preview.budget_limit != null && (
              <div className="flex items-start gap-2.5 rounded-2xl border border-turmeric/60 bg-turmeric/20 p-3 text-xs font-semibold text-ink">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-chilli" />
                <span>
                  This order of{" "}
                  <strong className="tabular-nums">
                    Rs. {preview.total_amount}
                  </strong>{" "}
                  is above your stated target budget of{" "}
                  <strong className="tabular-nums">
                    Rs. {preview.budget_limit}
                  </strong>
                  .
                </span>
              </div>
            )}

            {/* Extra High-Value Confirmation Step (> Rs. 2,000) */}
            {needsHighValueConfirm && (
              <div className="rounded-2xl border-2 border-chilli/50 bg-chilli/10 p-4">
                <div className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-chilli">
                  <AlertTriangle className="h-4 w-4" />
                  Extra Confirmation Required (Above Rs. 2,000)
                </div>
                <label
                  htmlFor="high-value-confirm-check"
                  className="mt-2.5 flex cursor-pointer items-start gap-2.5 text-xs font-semibold leading-relaxed text-ink"
                >
                  <input
                    id="high-value-confirm-check"
                    type="checkbox"
                    checked={highValueChecked}
                    onChange={(e) => setHighValueChecked(e.target.checked)}
                    className="mt-0.5 h-4 w-4 shrink-0 accent-chilli"
                  />
                  <span>
                    Yes, I have reviewed the quantities and explicitly confirm
                    placing this large order of{" "}
                    <strong className="tabular-nums text-chilli">
                      Rs. {preview.total_amount}
                    </strong>
                    .
                  </span>
                </label>
              </div>
            )}

            {/* Footer Buttons */}
            <div className="grid grid-cols-1 gap-2.5 pt-1 sm:grid-cols-2">
              <button
                type="button"
                disabled={placing}
                onClick={onClose}
                className="rounded-2xl border-2 border-ink/15 bg-semolina/70 px-4 py-3 text-xs font-bold text-ink transition hover:border-ink/35 disabled:opacity-50"
              >
                Back to Tiffin
              </button>

              {isExpired ? (
                <button
                  type="button"
                  onClick={loadFreshPreview}
                  className="inline-flex items-center justify-center gap-1.5 rounded-2xl bg-turmeric px-4 py-3 text-xs font-extrabold text-cream shadow-sm"
                >
                  <RefreshCw className="h-4 w-4" />
                  Refresh Expired Summary
                </button>
              ) : (
                <button
                  type="button"
                  disabled={
                    placing || (needsHighValueConfirm && !highValueChecked)
                  }
                  onClick={handleConfirmPlaceOrder}
                  className="inline-flex items-center justify-center gap-2 rounded-2xl bg-curry px-4 py-3 text-sm font-bold text-cream shadow-md transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-curry"
                >
                  <CheckCircle2 className="h-4 w-4" />
                  <span>
                    {placing
                      ? "Placing Order…"
                      : `Confirm & Place · Rs. ${preview.total_amount}`}
                  </span>
                </button>
              )}
            </div>
          </div>
        ) : (
          <div className="py-6 text-center">
            <button
              type="button"
              onClick={loadFreshPreview}
              className="inline-flex items-center gap-1.5 rounded-xl bg-chilli px-4 py-2 text-xs font-bold text-cream"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Try Loading Summary Again
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
