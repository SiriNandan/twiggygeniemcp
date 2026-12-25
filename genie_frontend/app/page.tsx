"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertCircle, Compass, ShoppingBag, Sparkles, X } from "lucide-react";
import {
  ApiError,
  CartState,
  OrderPreview,
  OrderState,
  UserProfile,
  fetchCart,
  fetchMe,
  fetchOrders,
  formatFriendlyError,
  mutateCartItem,
} from "@/lib/api";
import OnboardingView from "@/components/OnboardingView";
import ProfileBar, { AppViewMode } from "@/components/ProfileBar";
import RestaurantBrowser from "@/components/RestaurantBrowser";
import RestaurantMenuView from "@/components/RestaurantMenuView";
import ReplaceCartDialog, {
  PendingReplaceCartAction,
} from "@/components/ReplaceCartDialog";
import ChatPanel from "@/components/ChatPanel";
import CartSidebar, { FREE_DELIVERY_THRESHOLD } from "@/components/CartSidebar";
import OrderConfirmationModal from "@/components/OrderConfirmationModal";
import OrderTracker from "@/components/OrderTracker";
import { GenieMood } from "@/components/TiffinGenie";

const EMPTY_CART: CartState = {
  restaurant: null,
  items: [],
  subtotal: 0,
  delivery_fee: 0,
  taxes: 0,
  estimated_total: 0,
  eta_minutes: null,
};

export default function HomePage() {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [cart, setCart] = useState<CartState>(EMPTY_CART);
  const [orders, setOrders] = useState<OrderState[]>([]);
  const [activeOrder, setActiveOrder] = useState<OrderState | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [externalPrompt, setExternalPrompt] = useState<string | null>(null);
  const [bootstrapping, setBootstrapping] = useState(true);

  // Navigation, cart mutation & order confirmation state
  const [activeTab, setActiveTab] = useState<AppViewMode>("explore");
  const [selectedRestaurantId, setSelectedRestaurantId] = useState<
    string | null
  >(null);
  const [busyDishId, setBusyDishId] = useState<string | null>(null);
  const [pendingReplace, setPendingReplace] =
    useState<PendingReplaceCartAction | null>(null);
  const [replacingCart, setReplacingCart] = useState(false);
  const [uiNotice, setUiNotice] = useState<string | null>(null);
  const [liveGenieMood, setLiveGenieMood] = useState<GenieMood | null>(null);
  const [liveGenieText, setLiveGenieText] = useState<string | null>(null);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);

  // Order Confirmation Modal state
  const [confirmModalOpen, setConfirmModalOpen] = useState(false);
  const [preloadedPreview, setPreloadedPreview] = useState<OrderPreview | null>(
    null
  );

  const hydrateSession = useCallback(
    async (jwt: string, preloadedUser?: UserProfile) => {
      const [me, c, ords] = await Promise.all([
        preloadedUser ? Promise.resolve(preloadedUser) : fetchMe(jwt),
        fetchCart(jwt),
        fetchOrders(jwt),
      ]);
      setToken(jwt);
      setUser(me);
      setCart(c);
      setOrders(ords.orders);
      setActiveOrder(ords.orders[0] || null);
      localStorage.setItem("twiggy_token", jwt);
    },
    []
  );

  useEffect(() => {
    const saved = localStorage.getItem("twiggy_token");
    if (!saved) {
      setBootstrapping(false);
      return;
    }
    hydrateSession(saved)
      .catch(() => localStorage.removeItem("twiggy_token"))
      .finally(() => setBootstrapping(false));
  }, [hydrateSession]);

  function handleLogout() {
    localStorage.removeItem("twiggy_token");
    setToken(null);
    setUser(null);
    setCart(EMPTY_CART);
    setOrders([]);
    setActiveOrder(null);
    setSessionId(null);
    setSelectedRestaurantId(null);
    setPendingReplace(null);
    setConfirmModalOpen(false);
    setPreloadedPreview(null);
    setUiNotice(null);
    setActiveTab("explore");
  }

  function handleAskGenie(prompt: string) {
    setActiveTab("chat");
    setExternalPrompt(prompt);
  }

  const upsertOrder = useCallback((updated: OrderState) => {
    setActiveOrder(updated);
    setOrders((prev) => {
      const exists = prev.some((o) => o.id === updated.id);
      if (!exists) return [updated, ...prev];
      return prev.map((o) => (o.id === updated.id ? updated : o));
    });
  }, []);

  async function handleOrderPlacedFromModal(placed: OrderState) {
    upsertOrder(placed);
    setConfirmModalOpen(false);
    setPreloadedPreview(null);
    if (token) {
      const [freshCart, freshMe] = await Promise.all([
        fetchCart(token).catch(() => EMPTY_CART),
        fetchMe(token).catch(() => null),
      ]);
      setCart(freshCart);
      if (freshMe) setUser(freshMe);
    } else {
      setCart(EMPTY_CART);
    }
  }

  async function handleMutateDish(opts: {
    dishId: string;
    dishName: string;
    restaurantName?: string;
    quantity: number;
    setQuantity?: boolean;
  }) {
    if (!token) return;
    setBusyDishId(opts.dishId);
    setUiNotice(null);
    try {
      const updated = await mutateCartItem(token, {
        dish_id: opts.dishId,
        quantity: Math.max(0, opts.quantity),
        set_quantity: opts.setQuantity,
      });
      setCart(updated);
    } catch (err) {
      if (err instanceof ApiError && err.code === "DIFFERENT_RESTAURANT_IN_CART") {
        setPendingReplace({
          dishId: opts.dishId,
          dishName: opts.dishName,
          newRestaurantName: opts.restaurantName,
          quantity: Math.max(1, opts.quantity),
          setQuantity: opts.setQuantity,
        });
      } else {
        setUiNotice(formatFriendlyError(err));
      }
    } finally {
      setBusyDishId(null);
    }
  }

  async function handleConfirmReplaceCart() {
    if (!token || !pendingReplace) return;
    setReplacingCart(true);
    setUiNotice(null);
    try {
      const updated = await mutateCartItem(token, {
        dish_id: pendingReplace.dishId,
        quantity: pendingReplace.quantity,
        set_quantity: pendingReplace.setQuantity,
        replace_cart: true,
      });
      setCart(updated);
      setPendingReplace(null);
    } catch (err) {
      setUiNotice(formatFriendlyError(err));
      setPendingReplace(null);
    } finally {
      setReplacingCart(false);
    }
  }

  function openCheckoutPreview(existingPreview?: OrderPreview) {
    setPreloadedPreview(existingPreview || null);
    setConfirmModalOpen(true);
  }

  const derivedMood: GenieMood =
    confirmModalOpen
      ? "preview"
      : liveGenieMood ||
        (activeOrder &&
        activeOrder.status !== "DELIVERED" &&
        activeOrder.status !== "CANCELLED"
          ? "delivering"
          : cart.items.length > 0
          ? "cart"
          : user && user.allergens.length > 0
          ? "guardrail"
          : "idle");

  const derivedStatusText =
    confirmModalOpen
      ? "Awaiting your order confirmation"
      : liveGenieText ||
        (activeOrder &&
        activeOrder.status !== "DELIVERED" &&
        activeOrder.status !== "CANCELLED"
          ? `Order ${activeOrder.status.replaceAll("_", " ").toLowerCase()}`
          : cart.items.length > 0
          ? `${cart.items.reduce((acc, i) => acc + i.quantity, 0)} items in tiffin`
          : "Guarding your plate");

  if (bootstrapping) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-cream text-ink">
        <p className="font-display text-lg font-semibold text-ink/70">
          Warming up Twiggy Genie…
        </p>
      </main>
    );
  }

  if (!token || !user) {
    return <OnboardingView onAuthenticated={hydrateSession} />;
  }

  return (
    <div className="min-h-screen bg-cream pb-32 text-ink lg:pb-8">
      <ProfileBar
        user={user}
        token={token}
        activeTab={activeTab}
        onSelectTab={(tab) => {
          setActiveTab(tab);
        }}
        genieMood={derivedMood}
        genieStatusText={derivedStatusText}
        onUserUpdated={setUser}
        onLogout={handleLogout}
      />

      {uiNotice && (
        <div className="mx-auto max-w-7xl px-4 pt-3">
          <div
            role="alert"
            className="flex items-center justify-between gap-3 rounded-2xl border border-chilli/40 bg-chilli/10 px-4 py-3 text-xs font-semibold text-ink"
          >
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0 text-chilli" />
              <span>{uiNotice}</span>
            </div>
            <button
              type="button"
              onClick={() => setUiNotice(null)}
              aria-label="Dismiss message"
              className="rounded-lg p-1 text-ink/60 hover:text-ink"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      <main className="mx-auto grid max-w-7xl gap-6 p-4 lg:grid-cols-12">
        <section className="min-w-0 space-y-5 lg:col-span-8">
          {/* Mobile Live Order Tracker right at the top when active */}
          {activeOrder && (
            <div className="lg:hidden">
              <OrderTracker
                order={activeOrder}
                recentOrders={orders}
                token={token}
                onOrderUpdated={upsertOrder}
                onSelectOrder={setActiveOrder}
              />
            </div>
          )}

          <div className={activeTab === "explore" ? "block" : "hidden"}>
            {selectedRestaurantId ? (
              <RestaurantMenuView
                token={token}
                user={user}
                restaurantId={selectedRestaurantId}
                cart={cart}
                busyDishId={busyDishId}
                onBack={() => setSelectedRestaurantId(null)}
                onAskGenie={handleAskGenie}
                onMutateDish={handleMutateDish}
              />
            ) : (
              <RestaurantBrowser
                token={token}
                user={user}
                onAskGenie={handleAskGenie}
                onSelectRestaurant={(id) => setSelectedRestaurantId(id)}
              />
            )}
          </div>

          <div className={activeTab === "chat" ? "block" : "hidden"}>
            <ChatPanel
              token={token}
              user={user}
              cart={cart}
              busyDishId={busyDishId}
              sessionId={sessionId}
              onSessionId={setSessionId}
              onCartUpdate={setCart}
              onOrderUpdate={upsertOrder}
              onOpenRestaurant={(rid) => {
                setSelectedRestaurantId(rid);
                setActiveTab("explore");
              }}
              onMutateDish={handleMutateDish}
              onOpenOrderPreview={(preview) => openCheckoutPreview(preview)}
              onGenieActivityChange={(mood, text) => {
                setLiveGenieMood(mood);
                setLiveGenieText(text);
              }}
              externalPrompt={externalPrompt}
              onExternalPromptConsumed={() => setExternalPrompt(null)}
            />
          </div>
        </section>

        <aside className="hidden space-y-4 lg:col-span-4 lg:block">
          <div className="sticky top-28 space-y-4">
            <CartSidebar
              cart={cart}
              token={token}
              userBudget={user.budget}
              busyDishId={busyDishId}
              onCartChange={setCart}
              onMutateDish={handleMutateDish}
              onOpenRestaurant={(rid) => {
                setSelectedRestaurantId(rid);
                setActiveTab("explore");
              }}
              onReviewOrder={() => openCheckoutPreview()}
              onErrorNotice={setUiNotice}
            />

            <OrderTracker
              order={activeOrder}
              recentOrders={orders}
              token={token}
              onOrderUpdated={upsertOrder}
              onSelectOrder={setActiveOrder}
            />
          </div>
        </aside>
      </main>

      <ReplaceCartDialog
        pending={pendingReplace}
        currentRestaurantName={cart.restaurant?.name}
        busy={replacingCart}
        onConfirmReplace={handleConfirmReplaceCart}
        onCancel={() => setPendingReplace(null)}
      />

      <OrderConfirmationModal
        open={confirmModalOpen}
        token={token}
        initialPreview={preloadedPreview}
        onClose={() => {
          setConfirmModalOpen(false);
          setPreloadedPreview(null);
        }}
        onOrderPlaced={handleOrderPlacedFromModal}
      />

      {/* Mobile Cart Bottom-Sheet Drawer */}
      {mobileCartOpen && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 backdrop-blur-[2px] lg:hidden"
          onClick={(e) => {
            if (e.target === e.currentTarget) setMobileCartOpen(false);
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Mobile Tiffin Cart Drawer"
            className="max-h-[88vh] w-full overflow-y-auto rounded-t-3xl border-t-2 border-ink/15 bg-cream p-4 shadow-2xl"
          >
            <div className="mb-2 flex items-center justify-between px-1">
              <span className="text-xs font-bold uppercase tracking-wider text-ink/55">
                Tiffin Summary
              </span>
              <button
                type="button"
                onClick={() => setMobileCartOpen(false)}
                aria-label="Close cart drawer"
                className="rounded-xl border border-ink/15 bg-semolina p-1.5 text-ink"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <CartSidebar
              cart={cart}
              token={token}
              userBudget={user.budget}
              busyDishId={busyDishId}
              onCartChange={setCart}
              onMutateDish={handleMutateDish}
              onOpenRestaurant={(rid) => {
                setMobileCartOpen(false);
                setSelectedRestaurantId(rid);
                setActiveTab("explore");
              }}
              onReviewOrder={() => {
                setMobileCartOpen(false);
                openCheckoutPreview();
              }}
              onErrorNotice={setUiNotice}
            />
          </div>
        </div>
      )}

      {/* Floating Mobile Cart Bar when items are in cart */}
      {cart.items.length > 0 && !mobileCartOpen && (
        <div className="fixed inset-x-3 bottom-16 z-30 lg:hidden">
          <button
            type="button"
            onClick={() => setMobileCartOpen(true)}
            className="flex w-full items-center justify-between gap-3 rounded-2xl bg-ink px-4 py-3 text-left text-cream shadow-xl"
          >
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-xs font-extrabold tabular-nums">
                <ShoppingBag className="h-4 w-4 text-turmeric" />
                <span>
                  {cart.items.reduce((acc, i) => acc + i.quantity, 0)} item
                  {cart.items.reduce((acc, i) => acc + i.quantity, 0) === 1
                    ? ""
                    : "s"}{" "}
                  · Rs. {cart.estimated_total}
                </span>
              </div>
              <div className="truncate text-[11px] text-cream/80">
                {cart.subtotal >= FREE_DELIVERY_THRESHOLD
                  ? "FREE delivery unlocked!"
                  : `Add Rs. ${
                      FREE_DELIVERY_THRESHOLD - cart.subtotal
                    } more for FREE delivery`}
              </div>
            </div>
            <span className="shrink-0 rounded-xl bg-chilli px-3 py-1.5 text-xs font-bold text-cream">
              View Tiffin
            </span>
          </button>
        </div>
      )}

      {/* Mobile Bottom Navigation */}
      <nav
        aria-label="Mobile navigation"
        className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-3 gap-1 border-t border-ink/15 bg-cream/95 px-3 py-2 backdrop-blur lg:hidden"
      >
        <button
          type="button"
          onClick={() => setActiveTab("explore")}
          className={`flex items-center justify-center gap-1.5 rounded-xl py-2.5 text-xs font-bold transition ${
            activeTab === "explore"
              ? "bg-chilli text-cream"
              : "text-ink/75 hover:bg-semolina"
          }`}
        >
          <Compass className="h-4 w-4" />
          Explore
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("chat")}
          className={`flex items-center justify-center gap-1.5 rounded-xl py-2.5 text-xs font-bold transition ${
            activeTab === "chat"
              ? "bg-chilli text-cream"
              : "text-ink/75 hover:bg-semolina"
          }`}
        >
          <Sparkles className="h-4 w-4" />
          Genie
        </button>
        <button
          type="button"
          onClick={() => setMobileCartOpen(true)}
          className="flex items-center justify-center gap-1.5 rounded-xl py-2.5 text-xs font-bold text-ink/75 transition hover:bg-semolina"
        >
          <ShoppingBag className="h-4 w-4" />
          <span>
            Tiffin
            {cart.items.length > 0
              ? ` (${cart.items.reduce((acc, i) => acc + i.quantity, 0)})`
              : ""}
          </span>
        </button>
      </nav>
    </div>
  );
}
