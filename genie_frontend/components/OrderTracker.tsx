"use client";

import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  Bike,
  Check,
  ChefHat,
  ChevronDown,
  ChevronUp,
  Clock,
  Home,
  MapPin,
  Receipt,
  RefreshCw,
  UtensilsCrossed,
  XOctagon,
} from "lucide-react";
import {
  API_BASE,
  OrderState,
  cancelOrderApi,
  fetchOrder,
  formatFriendlyError,
} from "@/lib/api";

const STAGE_META: {
  key: string;
  label: string;
  subtitle: string;
  Icon: React.ComponentType<{ className?: string }>;
}[] = [
  {
    key: "PLACED",
    label: "Order Placed",
    subtitle: "Sent to kitchen",
    Icon: Receipt,
  },
  {
    key: "ACCEPTED",
    label: "Kitchen Accepted",
    subtitle: "Chef confirmed",
    Icon: UtensilsCrossed,
  },
  {
    key: "PREPARING",
    label: "Cooking Fresh",
    subtitle: "Spicing & packing",
    Icon: ChefHat,
  },
  {
    key: "OUT_FOR_DELIVERY",
    label: "Out for Delivery",
    subtitle: "Tiffin on the move",
    Icon: Bike,
  },
  {
    key: "DELIVERED",
    label: "Delivered",
    subtitle: "At your doorstep",
    Icon: Home,
  },
];

export default function OrderTracker({
  order,
  recentOrders = [],
  token,
  onOrderUpdated,
  onSelectOrder,
}: {
  order: OrderState | null;
  recentOrders?: OrderState[];
  token: string;
  onOrderUpdated: (o: OrderState) => void;
  onSelectOrder?: (o: OrderState) => void;
}) {
  const [cancelling, setCancelling] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [receiptOpen, setReceiptOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setError(null);
  }, [order?.id, order?.status]);

  useEffect(() => {
    if (!order || order.status === "DELIVERED" || order.status === "CANCELLED") {
      return;
    }

    const url = `${API_BASE}/api/orders/${encodeURIComponent(
      order.id
    )}/events?token=${encodeURIComponent(token)}`;
    const es = new EventSource(url);

    es.addEventListener("order_status", (ev) => {
      try {
        const updated = JSON.parse((ev as MessageEvent).data) as OrderState;
        onOrderUpdated(updated);
        if (updated.status === "DELIVERED" || updated.status === "CANCELLED") {
          es.close();
        }
      } catch {
        // Ignore non-JSON keepalive
      }
    });

    return () => {
      es.close();
    };
  }, [order?.id, order?.status, token, onOrderUpdated]);

  if (!order) return null;

  const activeIdx = STAGE_META.findIndex((s) => s.key === order.status);
  const progressPct =
    activeIdx < 0
      ? 0
      : Math.round((activeIdx / (STAGE_META.length - 1)) * 100);

  async function handleCancel() {
    if (!order || !order.can_cancel) return;
    setCancelling(true);
    setError(null);
    try {
      const updated = await cancelOrderApi(token, order.id);
      onOrderUpdated(updated);
    } catch (err) {
      setError(formatFriendlyError(err));
      try {
        const latest = await fetchOrder(token, order.id);
        onOrderUpdated(latest);
      } catch {
        // Ignore secondary fetch failure
      }
    } finally {
      setCancelling(false);
    }
  }

  async function handleManualRefresh() {
    if (!order) return;
    setRefreshing(true);
    setError(null);
    try {
      const latest = await fetchOrder(token, order.id);
      onOrderUpdated(latest);
    } catch (err) {
      setError(formatFriendlyError(err));
    } finally {
      setRefreshing(false);
    }
  }

  const isTerminal =
    order.status === "DELIVERED" || order.status === "CANCELLED";

  return (
    <section
      aria-label="Live Order Tracker"
      className="rounded-3xl border-2 border-ink/12 bg-semolina/75 p-4 shadow-sm sm:p-5"
    >
      {/* Header */}
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <span
              className={`inline-flex h-2.5 w-2.5 rounded-full ${
                order.status === "CANCELLED"
                  ? "bg-chilli"
                  : order.status === "DELIVERED"
                  ? "bg-curry"
                  : "bg-curry motion-safe:animate-ping"
              }`}
            />
            <h3 className="font-display text-base font-extrabold text-ink">
              Order {order.id}
            </h3>
          </div>
          <p className="mt-0.5 text-xs font-semibold text-ink/70">
            {order.restaurant.name || order.restaurant.id} ·{" "}
            <span className="tabular-nums text-ink">
              Rs. {order.total_amount}
            </span>
          </p>
        </div>

        <div className="flex items-center gap-1.5">
          {!isTerminal && (
            <span className="inline-flex items-center gap-1 rounded-full bg-curry/15 px-2.5 py-1 text-[11px] font-extrabold tabular-nums text-curry">
              <Clock className="h-3 w-3" />
              ~{order.remaining_eta_minutes}m
            </span>
          )}
          <button
            type="button"
            disabled={refreshing}
            onClick={handleManualRefresh}
            aria-label="Refresh order status"
            title="Refresh order status"
            className="rounded-xl border border-ink/15 bg-cream p-1.5 text-ink/70 transition hover:text-ink"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`}
            />
          </button>
        </div>
      </div>

      {/* Past Orders Switcher if multiple orders exist */}
      {recentOrders.length > 1 && onSelectOrder && (
        <div className="mt-2.5">
          <label htmlFor="order-switcher" className="sr-only">
            Switch tracked order
          </label>
          <select
            id="order-switcher"
            value={order.id}
            onChange={(e) => {
              const found = recentOrders.find((o) => o.id === e.target.value);
              if (found) onSelectOrder(found);
            }}
            className="w-full rounded-xl border border-ink/15 bg-cream px-2.5 py-1.5 text-xs font-bold text-ink focus:border-chilli focus:outline-none"
          >
            {recentOrders.map((o) => (
              <option key={o.id} value={o.id}>
                {o.id} · {o.restaurant.name || o.restaurant.id} ({o.status.replaceAll("_", " ")})
              </option>
            ))}
          </select>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="mt-3 flex items-start gap-2 rounded-xl border border-chilli/40 bg-chilli/10 p-2.5 text-xs font-semibold text-ink"
        >
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-chilli" />
          <span>{error}</span>
        </div>
      )}

      {/* Cancelled Banner vs Animated 5-Stage Tracker */}
      {order.status === "CANCELLED" ? (
        <div className="mt-3.5 rounded-2xl border border-chilli/35 bg-chilli/10 p-3.5 text-xs">
          <div className="font-display text-sm font-bold text-chilli">
            Order Cancelled
          </div>
          <p className="mt-0.5 text-ink/75">
            This order was cancelled before cooking began. No charges apply.
          </p>
        </div>
      ) : (
        <div className="mt-4 rounded-2xl border border-ink/10 bg-cream p-3.5">
          {/* Smooth Animated Progress Bar */}
          <div
            role="progressbar"
            aria-label="Order delivery stage progress"
            aria-valuenow={activeIdx + 1}
            aria-valuemin={1}
            aria-valuemax={5}
            className="mb-3.5 h-2 w-full overflow-hidden rounded-full bg-semolina"
          >
            <div
              style={{ width: `${Math.max(10, progressPct)}%` }}
              className="h-full rounded-full bg-curry transition-all duration-500"
            />
          </div>

          {/* 5 Stages */}
          <ol className="space-y-2.5">
            {STAGE_META.map((stage, idx) => {
              const isCompleted = idx < activeIdx || order.status === "DELIVERED";
              const isCurrent =
                idx === activeIdx && order.status !== "DELIVERED";
              const Icon = stage.Icon;

              return (
                <li
                  key={stage.key}
                  aria-current={isCurrent ? "step" : undefined}
                  className="flex items-center gap-3 text-xs"
                >
                  <div
                    className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-xl border transition-colors ${
                      isCompleted
                        ? "border-curry bg-curry text-cream"
                        : isCurrent
                        ? "border-turmeric bg-turmeric/25 text-ink motion-safe:animate-pulse"
                        : "border-ink/10 bg-semolina/60 text-ink/35"
                    }`}
                  >
                    {isCompleted ? (
                      <Check className="h-3.5 w-3.5" />
                    ) : (
                      <Icon className="h-3.5 w-3.5" />
                    )}
                  </div>

                  <div className="min-w-0 flex-1">
                    <div
                      className={`font-bold ${
                        isCompleted || isCurrent ? "text-ink" : "text-ink/45"
                      }`}
                    >
                      {stage.label}
                    </div>
                    <div className="text-[11px] text-ink/55">
                      {stage.subtitle}
                    </div>
                  </div>

                  {isCurrent && (
                    <span className="rounded-full bg-turmeric/25 px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-wide text-ink">
                      Now
                    </span>
                  )}
                </li>
              );
            })}
          </ol>
        </div>
      )}

      {/* Delivery Address & Itemized Receipt Toggle */}
      <div className="mt-3 space-y-2 text-xs">
        <div className="flex items-start gap-1.5 text-ink/70">
          <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-chilli" />
          <span className="truncate">{order.delivery_address}</span>
        </div>

        <button
          type="button"
          onClick={() => setReceiptOpen((v) => !v)}
          aria-expanded={receiptOpen}
          className="flex w-full items-center justify-between rounded-xl border border-ink/10 bg-cream px-3 py-2 text-xs font-bold text-ink/80 hover:text-ink"
        >
          <span>
            Order Receipt ({order.items.reduce((a, i) => a + i.quantity, 0)}{" "}
            items)
          </span>
          {receiptOpen ? (
            <ChevronUp className="h-3.5 w-3.5" />
          ) : (
            <ChevronDown className="h-3.5 w-3.5" />
          )}
        </button>

        {receiptOpen && (
          <div className="space-y-1.5 rounded-2xl border border-ink/10 bg-cream p-3 text-xs">
            {order.items.map((it) => (
              <div key={it.dish_id} className="flex justify-between text-ink/80">
                <span className="truncate pr-2">
                  {it.quantity}× {it.name}
                </span>
                <span className="shrink-0 font-semibold tabular-nums">
                  Rs. {it.line_total}
                </span>
              </div>
            ))}
            <div className="border-t border-ink/10 pt-1.5 text-[11px] text-ink/65">
              <div className="flex justify-between">
                <span>Subtotal</span>
                <span className="tabular-nums">Rs. {order.subtotal}</span>
              </div>
              <div className="flex justify-between">
                <span>Delivery</span>
                <span className="tabular-nums">
                  {order.delivery_fee === 0
                    ? "FREE"
                    : `Rs. ${order.delivery_fee}`}
                </span>
              </div>
              <div className="flex justify-between">
                <span>GST (5%)</span>
                <span className="tabular-nums">Rs. {order.taxes}</span>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Cancel Button — Strictly rendered ONLY when order.can_cancel is true */}
      {order.can_cancel ? (
        <button
          type="button"
          disabled={cancelling}
          onClick={handleCancel}
          className="mt-3.5 flex w-full items-center justify-center gap-1.5 rounded-2xl border-2 border-chilli/40 bg-chilli/10 py-2.5 text-xs font-bold text-chilli transition hover:bg-chilli hover:text-cream disabled:opacity-50"
        >
          <XOctagon className="h-4 w-4" />
          <span>{cancelling ? "Cancelling Order…" : "Cancel Order"}</span>
        </button>
      ) : !isTerminal ? (
        <p className="mt-3 text-center text-[11px] font-medium text-ink/55">
          Kitchen is preparing your meal — cancellation window has closed.
        </p>
      ) : null}
    </section>
  );
}
