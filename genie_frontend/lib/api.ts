export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") ||
  "http://localhost:8000";

export type DietType = "veg" | "jain" | "eggetarian" | "nonveg";

export const SUPPORTED_CITIES = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Hyderabad",
  "Chennai",
  "Pune",
] as const;

export const SUPPORTED_DIETS: DietType[] = [
  "veg",
  "jain",
  "eggetarian",
  "nonveg",
];

export const SUPPORTED_ALLERGENS = [
  "peanut",
  "tree_nut",
  "shellfish",
  "dairy",
  "egg",
  "gluten",
  "soy",
] as const;

export const SUPPORTED_CUISINES = [
  "Biryani",
  "South Indian",
  "North Indian",
  "Street Food",
  "Chinese",
  "Healthy",
  "Desserts",
  "Seafood",
] as const;

export const ALLERGEN_LABELS: Record<string, string> = {
  peanut: "Peanuts",
  tree_nut: "Tree Nuts",
  shellfish: "Shellfish",
  dairy: "Dairy",
  egg: "Egg",
  gluten: "Gluten",
  soy: "Soy",
};

export const DIET_LABELS: Record<DietType, string> = {
  veg: "Pure Veg",
  jain: "Jain",
  eggetarian: "Eggetarian",
  nonveg: "Non-Veg",
};

export interface UserPreferences {
  favorite_restaurants?: string[];
  last_order?: {
    order_id: string;
    restaurant_id: string;
    restaurant_name: string;
    dishes: string[];
    total_amount: number;
  };
  [key: string]: unknown;
}

export interface UserProfile {
  id: string;
  email: string | null;
  name: string;
  diet: DietType;
  allergens: string[];
  city: string;
  lat: number;
  lng: number;
  delivery_address: string;
  budget: number | null;
  preferences: UserPreferences;
  is_eval_user: boolean;
}

export interface MatchingDishPreview {
  id: string;
  name: string;
  price: number;
  spice_level: number;
  eta_minutes: number;
  rating: number;
}

export interface RestaurantSummary {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  distance_km: number;
  eta_minutes: number;
  min_dish_price?: number | null;
  matching_dishes_preview?: MatchingDishPreview[];
}

export interface RestaurantSearchResponse {
  restaurants: RestaurantSummary[];
  total_found: number;
}

export interface MenuDish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg" | string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  eta_minutes: number;
  rating: number;
  eligible: boolean;
  ineligible_reason: string | null;
}

export interface MenuResponse {
  restaurant: RestaurantSummary;
  dishes: MenuDish[];
}

export interface CartItem {
  dish_id: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  unit_price: number;
  quantity: number;
  line_total: number;
}

export interface CartState {
  cart_id?: string;
  version?: number;
  restaurant: {
    id: string;
    name: string;
    city: string;
    cuisine: string;
    is_open: boolean;
  } | null;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  estimated_total: number;
  eta_minutes: number | null;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  restaurant: CartState["restaurant"];
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  total_amount: number;
  eta_minutes: number | null;
  delivery_address: string;
  requires_high_value_confirm: boolean;
  budget_limit: number | null;
  budget_exceeded: boolean;
  warnings: string[];
}

export interface OrderState {
  id: string;
  user_id?: string;
  status: string;
  lifecycle: string[];
  can_cancel: boolean;
  restaurant: { id: string; name?: string; city?: string; cuisine?: string };
  items: {
    dish_id: string;
    name: string;
    unit_price: number;
    quantity: number;
    line_total: number;
  }[];
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  total_amount: number;
  eta_minutes: number;
  remaining_eta_minutes: number;
  delivery_address: string;
  created_at: string;
  updated_at?: string;
}

export interface ToolCallTrace {
  name: string;
  args: Record<string, unknown>;
  result?: Record<string, unknown>;
  running?: boolean;
}

export interface ChatSessionSummary {
  id: string;
  title: string;
  updated_at: string;
}

export interface ChatHistoryMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  tool_calls: ToolCallTrace[];
  created_at: string;
}

export interface ChatUsage {
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  estimated_cost_usd: number;
  tool_call_count: number;
}

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export function formatFriendlyError(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 0) {
      return "Couldn't reach Twiggy Genie right now. Please check your connection or make sure the backend server is running.";
    }
    if (err.status === 429 || err.message.toLowerCase().includes("rate limit")) {
      return "Too many requests right now — give the Genie a few seconds to catch its breath and try again.";
    }
    switch (err.code) {
      case "RESTAURANT_CLOSED":
        return "This kitchen is currently closed and resting. Pick an open kitchen to add dishes!";
      case "ALLERGEN_CONFLICT":
        return `Safety Shield blocked that dish — ${err.message}`;
      case "DIET_VIOLATION":
        return "Safety Shield blocked that dish because it doesn't match your dietary profile.";
      case "DIFFERENT_RESTAURANT_IN_CART":
        return "Your tiffin already holds dishes from another restaurant.";
      case "HIGH_VALUE_CONFIRMATION_REQUIRED":
        return "Because this order is over Rs. 2,000, please tick the extra large-order confirmation box first.";
      case "CONFIRMATION_EXPIRED":
      case "CONFIRMATION_INVALIDATED":
      case "CONFIRMATION_ALREADY_USED":
        return "Your order summary changed or timed out. We've refreshed it — please review and confirm again.";
      case "ORDER_NOT_CANCELLABLE":
        return "The kitchen has already started cooking your meal, so it can no longer be cancelled.";
      case "CART_EMPTY":
        return "Your tiffin is empty — add a dish or two before checking out!";
    }
    if (err.status === 401) {
      return err.message.toLowerCase().includes("password")
        ? "Incorrect email or password. Double-check your details or try Instant Demo."
        : "Your session expired — please start a fresh session or sign in again.";
    }
    if (err.status === 409 && err.message.toLowerCase().includes("email")) {
      return "An account with this email already exists. Switch to Sign In instead!";
    }
    return err.message;
  }

  if (err instanceof TypeError) {
    return "Couldn't reach Twiggy Genie right now. Please check your internet connection or make sure the backend server is running.";
  }

  if (err instanceof Error) {
    return err.message;
  }
  return "Something went wrong. Please try again.";
}

export function formatPlainIneligibleReason(reason: string | null): string {
  if (!reason) return "Doesn't match your safety filters";
  const dietMatch = reason.match(/Incompatible with '([^']+)' diet/i);
  if (dietMatch) {
    const d = dietMatch[1].toLowerCase() as DietType;
    if (d === "jain") return "Not Jain-friendly";
    if (d === "veg") return "Contains meat or egg (not Pure Veg)";
    if (d === "eggetarian") return "Contains meat or fish (not Eggetarian)";
    return `Doesn't fit your ${DIET_LABELS[d] || dietMatch[1]} diet`;
  }
  const algMatch = reason.match(/Contains declared allergen\(s\):\s*(.+)/i);
  if (algMatch) {
    const names = algMatch[1]
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean)
      .map((k) => ALLERGEN_LABELS[k]?.toLowerCase() || k.replaceAll("_", " "));
    return `Skipped for you: contains ${names.join(" & ")}`;
  }
  return reason;
}

async function apiFetch<T>(
  path: string,
  token: string | null,
  init: RequestInit = {}
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...((init.headers as Record<string, string>) || {}),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  } catch {
    throw new ApiError("Network request failed", 0, "NETWORK_ERROR");
  }

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    const detail = errBody?.detail;
    let msg = `Request failed (${res.status})`;
    let code: string | undefined;

    if (typeof detail === "string") {
      msg = detail;
    } else if (Array.isArray(detail) && detail.length > 0) {
      msg = detail.map((d) => d?.msg || "Invalid input").join("; ");
    } else if (detail && typeof detail === "object") {
      msg = detail.message || msg;
      code = detail.code;
    }
    throw new ApiError(msg, res.status, code);
  }
  return res.json() as Promise<T>;
}

export async function createDemoToken(params: {
  diet: string;
  allergens: string[];
  city: string;
  budget?: number | null;
}): Promise<string> {
  const data = await apiFetch<{ token: string }>("/api/eval/token", null, {
    method: "POST",
    body: JSON.stringify(params),
  });
  return data.token;
}

export async function loginUser(
  email: string,
  password: string
): Promise<{ token: string; user: UserProfile }> {
  return apiFetch("/api/auth/login", null, {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function registerUser(payload: {
  email: string;
  password: string;
  name: string;
  diet: string;
  allergens: string[];
  city: string;
  delivery_address?: string | null;
  budget?: number | null;
}): Promise<{ token: string; user: UserProfile }> {
  return apiFetch("/api/auth/register", null, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchMe(token: string): Promise<UserProfile> {
  return apiFetch("/api/auth/me", token);
}

export async function updateProfile(
  token: string,
  patch: Partial<{
    name: string;
    diet: DietType;
    allergens: string[];
    city: string;
    delivery_address: string;
    budget: number | null;
  }>
): Promise<UserProfile> {
  return apiFetch("/api/auth/me", token, {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

export interface RestaurantFilterParams {
  city?: string;
  cuisine?: string;
  max_price?: number;
  min_rating?: number;
  max_eta?: number;
  spice_level?: number;
  min_spice_level?: number;
  max_spice_level?: number;
  only_open?: boolean;
  query?: string;
  limit?: number;
}

export async function fetchRestaurants(
  token: string,
  params: RestaurantFilterParams = {}
): Promise<RestaurantSearchResponse> {
  const sp = new URLSearchParams();
  if (params.city) sp.set("city", params.city);
  if (params.cuisine) sp.set("cuisine", params.cuisine);
  if (params.max_price != null && params.max_price >= 1) {
    sp.set("max_price", String(params.max_price));
  }
  if (params.min_rating != null) {
    sp.set("min_rating", String(params.min_rating));
  }
  if (params.max_eta != null && params.max_eta >= 5) {
    sp.set("max_eta", String(params.max_eta));
  }
  if (params.spice_level != null) {
    sp.set("spice_level", String(params.spice_level));
  }
  if (params.min_spice_level != null) {
    sp.set("min_spice_level", String(params.min_spice_level));
  }
  if (params.max_spice_level != null) {
    sp.set("max_spice_level", String(params.max_spice_level));
  }
  if (params.only_open !== undefined) {
    sp.set("only_open", String(params.only_open));
  }
  if (params.query?.trim()) {
    sp.set("query", params.query.trim());
  }
  if (params.limit != null) {
    sp.set("limit", String(params.limit));
  }
  const qs = sp.toString();
  return apiFetch(`/api/restaurants${qs ? `?${qs}` : ""}`, token);
}

export interface MenuFilterParams {
  include_ineligible?: boolean;
  max_price?: number;
  spice_level?: number;
  min_spice_level?: number;
  max_spice_level?: number;
  query?: string;
}

export async function fetchRestaurantMenu(
  token: string,
  restaurantId: string,
  params: MenuFilterParams = {}
): Promise<MenuResponse> {
  const sp = new URLSearchParams();
  if (params.include_ineligible !== undefined) {
    sp.set("include_ineligible", String(params.include_ineligible));
  }
  if (params.max_price != null && params.max_price >= 1) {
    sp.set("max_price", String(params.max_price));
  }
  if (params.spice_level != null) {
    sp.set("spice_level", String(params.spice_level));
  }
  if (params.min_spice_level != null) {
    sp.set("min_spice_level", String(params.min_spice_level));
  }
  if (params.max_spice_level != null) {
    sp.set("max_spice_level", String(params.max_spice_level));
  }
  if (params.query?.trim()) {
    sp.set("query", params.query.trim());
  }
  const qs = sp.toString();
  return apiFetch(
    `/api/restaurants/${encodeURIComponent(restaurantId)}/menu${qs ? `?${qs}` : ""}`,
    token
  );
}

export async function fetchCart(token: string): Promise<CartState> {
  return apiFetch("/api/cart", token);
}

export async function mutateCartItem(
  token: string,
  payload: {
    dish_id: string;
    quantity: number;
    set_quantity?: boolean;
    replace_cart?: boolean;
  }
): Promise<CartState> {
  return apiFetch("/api/cart/items", token, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function clearCart(token: string): Promise<CartState> {
  return apiFetch("/api/cart", token, { method: "DELETE" });
}

export async function previewOrderApi(token: string): Promise<OrderPreview> {
  return apiFetch("/api/orders/preview", token, { method: "POST" });
}

export async function placeOrderApi(
  token: string,
  payload: { confirmation_id: string; high_value_confirmed?: boolean }
): Promise<OrderState> {
  return apiFetch("/api/orders", token, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchOrders(
  token: string
): Promise<{ orders: OrderState[] }> {
  return apiFetch("/api/orders", token);
}

export async function fetchOrder(
  token: string,
  orderId: string
): Promise<OrderState> {
  return apiFetch(`/api/orders/${encodeURIComponent(orderId)}`, token);
}

export async function cancelOrderApi(
  token: string,
  orderId: string
): Promise<OrderState> {
  return apiFetch(`/api/orders/${encodeURIComponent(orderId)}/cancel`, token, {
    method: "POST",
  });
}

export async function fetchChatSessions(
  token: string
): Promise<{ sessions: ChatSessionSummary[] }> {
  return apiFetch("/api/chat/sessions", token);
}

export async function fetchChatSessionMessages(
  token: string,
  sessionId: string
): Promise<{ session_id: string; messages: ChatHistoryMessage[] }> {
  return apiFetch(
    `/api/chat/sessions/${encodeURIComponent(sessionId)}/messages`,
    token
  );
}

export async function streamChatTurn(params: {
  token: string;
  message: string;
  sessionId: string | null;
  onSession: (sid: string) => void;
  onToolStart: (t: { name: string; args: Record<string, unknown> }) => void;
  onToolEnd: (t: ToolCallTrace) => void;
  onCartUpdate: (cart: CartState) => void;
  onOrderUpdate: (order: OrderState) => void;
  onToken: (delta: string) => void;
  onDone: (payload: Record<string, unknown>) => void;
  onError: (err: string) => void;
}): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/chat/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${params.token}`,
      },
      body: JSON.stringify({
        message: params.message,
        session_id: params.sessionId,
      }),
    });
  } catch {
    throw new ApiError("Network request failed", 0, "NETWORK_ERROR");
  }

  if (!res.ok || !res.body) {
    const errBody = await res.json().catch(() => ({}));
    const detail = errBody?.detail;
    const msg =
      typeof detail === "string"
        ? detail
        : detail?.message || `Chat stream failed (${res.status})`;
    throw new ApiError(msg, res.status, detail?.code);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const blocks = buffer.split(/\r?\n\r?\n/);
    buffer = blocks.pop() || "";

    for (const block of blocks) {
      let eventName = "message";
      const dataLines: string[] = [];
      for (const line of block.split(/\r?\n/)) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (!dataLines.length) continue;
      try {
        const parsed = JSON.parse(dataLines.join("\n"));
        if (eventName === "session" && parsed.session_id) {
          params.onSession(parsed.session_id);
        } else if (eventName === "tool_start") {
          params.onToolStart(parsed);
        } else if (eventName === "tool_end") {
          params.onToolEnd(parsed);
        } else if (eventName === "cart_update") {
          params.onCartUpdate(parsed);
        } else if (eventName === "order_update") {
          params.onOrderUpdate(parsed);
        } else if (eventName === "token" && typeof parsed.delta === "string") {
          params.onToken(parsed.delta);
        } else if (eventName === "done") {
          params.onDone(parsed);
        } else if (eventName === "error") {
          params.onError(parsed.message || "Stream error");
        }
      } catch {
        // Ignore non-JSON keepalive comments
      }
    }
  }
}
