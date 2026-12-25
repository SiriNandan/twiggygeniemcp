"use client";

import React, { useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Code2,
  Loader2,
  ShieldAlert,
} from "lucide-react";
import {
  ALLERGEN_LABELS,
  DIET_LABELS,
  DietType,
  ToolCallTrace,
} from "@/lib/api";

export function describeToolActivity(
  trace: ToolCallTrace,
  userDiet?: DietType,
  userAllergens: string[] = []
): string {
  const allergenWords = userAllergens
    .map((a) => ALLERGEN_LABELS[a]?.toLowerCase() || a.replaceAll("_", " "))
    .join(" & ");
  const dietWord = userDiet ? DIET_LABELS[userDiet] : "";
  const safetyClause = allergenWords
    ? `checking for ${allergenWords}`
    : dietWord
    ? `filtering for ${dietWord}`
    : "checking safety guardrails";

  const hasError = Boolean(trace.result && "error" in trace.result);
  const args = trace.args || {};
  const result = trace.result || {};

  switch (trace.name) {
    case "search_restaurants": {
      const cuisineOrQuery =
        (typeof args.cuisine === "string" && args.cuisine) ||
        (typeof args.query === "string" && args.query) ||
        "open kitchens";
      if (trace.running) {
        return `Searching ${cuisineOrQuery} · ${safetyClause}…`;
      }
      if (hasError) return "Couldn't search kitchens";
      const count = Array.isArray(result.restaurants)
        ? result.restaurants.length
        : 0;
      return `Found ${count} safe kitchen${count === 1 ? "" : "s"} (${safetyClause})`;
    }
    case "get_menu": {
      if (trace.running) {
        return `Reading menu & ${safetyClause}…`;
      }
      if (hasError) return "Kitchen menu wasn't found";
      const restObj = result.restaurant as { name?: string } | undefined;
      const dishArr = Array.isArray(result.dishes) ? result.dishes : [];
      return `Checked ${dishArr.length} dishes at ${
        restObj?.name || String(args.restaurant_id || "kitchen")
      } (${safetyClause})`;
    }
    case "add_to_cart": {
      const qty = typeof args.quantity === "number" ? args.quantity : 1;
      if (trace.running) {
        return qty === 0
          ? "Removing item from your tiffin…"
          : "Adding dish to your tiffin…";
      }
      if (hasError) {
        const code = String(result.error || "");
        if (code === "ALLERGEN_CONFLICT" || code === "DIET_VIOLATION") {
          return "Safety Shield blocked an unsafe dish";
        }
        if (code === "DIFFERENT_RESTAURANT_IN_CART") {
          return "Paused before replacing dishes from another kitchen";
        }
        if (code === "RESTAURANT_CLOSED") {
          return "Skipped closed kitchen";
        }
        return "Couldn't update your tiffin";
      }
      const items = Array.isArray(result.items) ? result.items : [];
      return qty === 0
        ? "Removed dish from your tiffin"
        : `Updated your tiffin (${items.length} dish${items.length === 1 ? "" : "es"})`;
    }
    case "view_cart":
      return trace.running
        ? "Checking your tiffin…"
        : "Checked your current tiffin";
    case "preview_order":
      if (trace.running) return "Calculating itemized bill & 5% GST…";
      if (hasError) return "Couldn't prepare order summary";
      return "Prepared your itemized order summary";
    case "place_order":
      if (trace.running) return "Sending confirmed order to the kitchen…";
      if (hasError) {
        const code = String(result.error || "");
        if (code === "TURN_GATE_BLOCKED") {
          return "Waiting for your explicit confirmation first";
        }
        if (code === "HIGH_VALUE_CONFIRMATION_REQUIRED") {
          return "Waiting for large-order (> Rs. 2,000) confirmation";
        }
        return "Order wasn't placed yet";
      }
      return `Order ${String(result.id || "")} placed!`;
    case "track_order":
      return trace.running
        ? "Checking live kitchen & rider progress…"
        : `Checked status of ${String(args.order_id || "your order")}`;
    case "cancel_order":
      if (trace.running) return "Requesting cancellation…";
      if (hasError) return "Order is already cooking and cannot be cancelled";
      return `Cancelled order ${String(args.order_id || "")}`;
    default:
      return trace.running
        ? `Working on ${trace.name.replaceAll("_", " ")}…`
        : `Completed ${trace.name.replaceAll("_", " ")}`;
  }
}

export default function ToolTrace({
  traces,
  showDeveloperJson,
  userDiet,
  userAllergens = [],
}: {
  traces: ToolCallTrace[];
  showDeveloperJson: boolean;
  userDiet?: DietType;
  userAllergens?: string[];
}) {
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null);

  if (!traces.length) return null;

  return (
    <div className="mb-2.5 space-y-1.5">
      <div className="flex flex-wrap gap-1.5">
        {traces.map((t, idx) => {
          const hasError = Boolean(t.result && "error" in t.result);
          const friendlyText = describeToolActivity(t, userDiet, userAllergens);
          const isOpen = showDeveloperJson && expandedIdx === idx;

          const pillClasses = t.running
            ? "border-turmeric bg-turmeric/20 text-ink"
            : hasError
            ? "border-chilli/35 bg-chilli/10 text-chilli"
            : "border-curry/30 bg-curry/10 text-curry";

          if (!showDeveloperJson) {
            return (
              <span
                key={`${t.name}-${idx}`}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-bold ${pillClasses}`}
              >
                {t.running ? (
                  <Loader2 className="h-3 w-3 animate-spin" />
                ) : hasError ? (
                  <ShieldAlert className="h-3 w-3" />
                ) : (
                  <CheckCircle2 className="h-3 w-3" />
                )}
                <span>{friendlyText}</span>
              </span>
            );
          }

          return (
            <button
              key={`${t.name}-${idx}`}
              type="button"
              onClick={() => setExpandedIdx(isOpen ? null : idx)}
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-bold transition ${pillClasses}`}
            >
              {t.running ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : hasError ? (
                <ShieldAlert className="h-3 w-3" />
              ) : (
                <CheckCircle2 className="h-3 w-3" />
              )}
              <span>{friendlyText}</span>
              <Code2 className="ml-0.5 h-3 w-3 opacity-70" />
              {isOpen ? (
                <ChevronDown className="h-3 w-3" />
              ) : (
                <ChevronRight className="h-3 w-3" />
              )}
            </button>
          );
        })}
      </div>

      {showDeveloperJson && expandedIdx !== null && traces[expandedIdx] && (
        <div className="rounded-2xl border border-ink/20 bg-semolina/90 p-3 font-mono text-[11px] text-ink">
          <div className="mb-1 font-bold text-chilli">
            Tool: {traces[expandedIdx].name}
          </div>
          <div className="mb-1.5 text-ink/75">
            Args: {JSON.stringify(traces[expandedIdx].args)}
          </div>
          {traces[expandedIdx].result && (
            <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded-xl bg-cream p-2.5 text-ink">
              {JSON.stringify(traces[expandedIdx].result, null, 2)}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}
