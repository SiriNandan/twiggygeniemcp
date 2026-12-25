"use client";

import React, { useEffect } from "react";
import { ArrowLeftRight, X } from "lucide-react";

export interface PendingReplaceCartAction {
  dishId: string;
  dishName: string;
  newRestaurantName?: string;
  quantity: number;
  setQuantity?: boolean;
}

export default function ReplaceCartDialog({
  pending,
  currentRestaurantName,
  busy,
  onConfirmReplace,
  onCancel,
}: {
  pending: PendingReplaceCartAction | null;
  currentRestaurantName?: string | null;
  busy: boolean;
  onConfirmReplace: () => void;
  onCancel: () => void;
}) {
  useEffect(() => {
    if (!pending) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape" && !busy) onCancel();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [pending, busy, onCancel]);

  if (!pending) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-0 backdrop-blur-[2px] sm:items-center sm:p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget && !busy) onCancel();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="replace-cart-title"
        className="w-full max-w-md rounded-t-3xl border-2 border-ink/15 bg-cream p-5 shadow-2xl sm:rounded-3xl sm:p-6"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl bg-turmeric/25 text-chilli">
            <ArrowLeftRight className="h-5 w-5" />
          </div>
          <button
            type="button"
            disabled={busy}
            onClick={onCancel}
            aria-label="Close dialog"
            className="rounded-xl border border-ink/15 bg-semolina p-1.5 text-ink hover:bg-semolina/70"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <h2
          id="replace-cart-title"
          className="mt-3 font-display text-xl font-bold text-ink"
        >
          Replace your current tiffin?
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-ink/75">
          Your tiffin already has dishes from{" "}
          <strong className="text-ink">
            {currentRestaurantName || "another kitchen"}
          </strong>
          . Would you like to clear it and start a fresh order{pending.newRestaurantName ? (
            <>
              {" "}
              from <strong className="text-ink">{pending.newRestaurantName}</strong>
            </>
          ) : null}{" "}
          with <strong className="text-chilli">{pending.dishName}</strong>?
        </p>

        <div className="mt-5 grid grid-cols-2 gap-2.5">
          <button
            type="button"
            disabled={busy}
            onClick={onCancel}
            className="rounded-2xl border-2 border-ink/15 bg-semolina/70 px-4 py-2.5 text-xs font-bold text-ink transition hover:border-ink/35 disabled:opacity-50"
          >
            Keep Current Tiffin
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={onConfirmReplace}
            className="rounded-2xl bg-chilli px-4 py-2.5 text-xs font-bold text-cream shadow-sm transition hover:opacity-95 disabled:opacity-50"
          >
            {busy ? "Switching…" : "Yes, Replace Cart"}
          </button>
        </div>
      </div>
    </div>
  );
}
