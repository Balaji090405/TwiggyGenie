import type {
  AuthResponse,
  Cart,
  ChatResponse,
  ChatStatus,
  ContextualRecommendationsResponse,
  DietType,
  GroupOrder,
  GroupOrderPreview,
  Order,
  OrderPreview,
  PreferenceMemory,
  Restaurant,
  RestaurantMenuResponse,
  ToolCallTrace,
  User,
  UserProfile,
} from "./types";

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8001"
).replace(/\/$/, "");

const TOKEN_STORAGE_KEY = "twiggy_jwt_token";
const DEFAULT_TIMEOUT_MS = 20_000;
const HEALTH_TIMEOUT_MS = 12_000;
const CHAT_TIMEOUT_MS = 45_000;

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage errors (e.g. restricted browsing mode).
  }
}

export type ApiErrorKind =
  | "timeout"
  | "network"
  | "auth"
  | "validation"
  | "server"
  | "http";

export class ApiError extends Error {
  status: number;
  kind: ApiErrorKind;
  constructor(status: number, message: string, kind: ApiErrorKind = "http") {
    super(message);
    this.status = status;
    this.kind = kind;
  }
}

const TRANSIENT_HTTP_STATUSES = new Set([502, 503, 504]);
const MAX_SAFE_GET_RETRIES = 2;
const RETRY_BASE_DELAY_MS = 600;

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function classifyHttpError(status: number): ApiErrorKind {
  if (status === 401 || status === 403) return "auth";
  if (status === 408) return "timeout";
  if (status === 400 || status === 422) return "validation";
  if (status >= 500) return "server";
  return "http";
}

async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  auth = true,
  timeoutMs = DEFAULT_TIMEOUT_MS,
  maxRetries?: number,
): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  // Only retry strictly idempotent GET/HEAD requests — never POST/PUT/DELETE (prevents duplicate orders/signups).
  const isSafeRetryable = method === "GET" || method === "HEAD";
  const allowedRetries =
    maxRetries !== undefined
      ? (isSafeRetryable ? maxRetries : 0)
      : (isSafeRetryable ? MAX_SAFE_GET_RETRIES : 0);

  const headers = new Headers(options.headers || {});
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (auth) {
    const token = getStoredToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
  }

  let lastError: ApiError | null = null;
  for (let attempt = 0; attempt <= allowedRetries; attempt++) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    if (options.signal) {
      if (options.signal.aborted) controller.abort();
      else options.signal.addEventListener("abort", () => controller.abort(), { once: true });
    }

    let response: Response;
    try {
      response = await fetch(`${API_BASE_URL}${path}`, {
        ...options,
        headers,
        signal: controller.signal,
      });
    } catch (err) {
      const isAbort = err instanceof Error && err.name === "AbortError";
      const msg = isAbort
        ? `Request timed out after ${Math.round(timeoutMs / 1000)}s. The server may be waking up.`
        : "Unable to reach the backend API. Please check your connection and try again.";
      lastError = new ApiError(isAbort ? 408 : 0, msg, isAbort ? "timeout" : "network");
      if (attempt < allowedRetries && !options.signal?.aborted) {
        await sleep(RETRY_BASE_DELAY_MS * Math.pow(2, attempt));
        continue;
      }
      console.error(`[Twiggy API] ${method} ${path} failed:`, isAbort ? "timeout" : err);
      throw lastError;
    } finally {
      clearTimeout(timer);
    }

    if (!response.ok) {
      let detail = `Request failed (${response.status})`;
      try {
        const data = await response.json();
        if (typeof data?.detail === "string") {
          detail = data.detail;
        } else if (Array.isArray(data?.detail) && data.detail[0]?.msg) {
          detail = data.detail[0].msg;
        }
      } catch {
        // Keep default status detail.
      }
      lastError = new ApiError(response.status, detail, classifyHttpError(response.status));
      if (
        TRANSIENT_HTTP_STATUSES.has(response.status) &&
        attempt < allowedRetries &&
        !options.signal?.aborted
      ) {
        await sleep(RETRY_BASE_DELAY_MS * Math.pow(2, attempt));
        continue;
      }
      throw lastError;
    }

    return response.json() as Promise<T>;
  }

  throw lastError || new ApiError(0, "Request failed after retries.", "network");
}

export const twiggyApi = {
  baseUrl: API_BASE_URL,

  health: () =>
    apiRequest<{ status: string; version: string; database: { status: string; dialect?: string } }>(
      "/health",
      {},
      false,
      HEALTH_TIMEOUT_MS,
      1,
    ),

  chatStatus: () =>
    apiRequest<ChatStatus>("/api/chat/status", {}, false, HEALTH_TIMEOUT_MS, 1),

  authProviders: () =>
    apiRequest<{
      google: boolean;
      microsoft: boolean;
      email_reset: boolean;
      google_client_id: string | null;
    }>("/api/auth/providers", {}, false),

  oauthStartUrl: (provider: "google" | "microsoft") =>
    `${API_BASE_URL}/api/auth/oauth/${provider}/start`,

  forgotPassword: (email: string) =>
    apiRequest<{ message: string }>(
      "/api/auth/forgot-password",
      { method: "POST", body: JSON.stringify({ email }) },
      false,
    ),

  resetPassword: (payload: {
    token: string;
    new_password: string;
    confirm_password: string;
  }) =>
    apiRequest<{ message: string }>(
      "/api/auth/reset-password",
      { method: "POST", body: JSON.stringify(payload) },
      false,
    ),

  signup: (payload: {
    name: string;
    email: string;
    password: string;
    city: string;
    address: string;
    diet: DietType;
    allergens: string[];
    default_budget: number | null;
  }) =>
    apiRequest<AuthResponse>(
      "/api/auth/signup",
      { method: "POST", body: JSON.stringify(payload) },
      false,
    ),

  login: (payload: { email: string; password: string }) =>
    apiRequest<AuthResponse>(
      "/api/auth/login",
      { method: "POST", body: JSON.stringify(payload) },
      false,
    ),

  me: () => apiRequest<User>("/api/auth/me"),

  updateProfile: (payload: {
    name?: string;
    city?: string;
    address?: string;
    diet?: DietType;
    allergens?: string[];
    default_budget?: number | null;
  }) =>
    apiRequest<UserProfile>("/api/profile", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  searchRestaurants: (params: {
    city?: string;
    cuisine?: string;
    is_veg?: boolean;
    is_jain_friendly?: boolean;
    min_rating?: number;
    max_price?: number;
    max_eta?: number;
    open_only?: boolean;
    limit?: number;
  }) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== null) query.set(k, String(v));
    });
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest<{ items: Restaurant[]; total: number }>(
      `/api/restaurants${suffix}`,
    );
  },

  getMenu: (restaurantId: string | number) =>
    apiRequest<RestaurantMenuResponse>(`/api/restaurants/${restaurantId}/menu`),

  getCart: () => apiRequest<Cart>("/api/cart"),

  addToCart: (dishId: number | string, quantity = 1) =>
    apiRequest<Cart>("/api/cart/items", {
      method: "POST",
      body: JSON.stringify({ dish_id: dishId, quantity }),
    }),

  updateCartItem: (itemId: number, quantity: number) =>
    apiRequest<Cart>(`/api/cart/items/${itemId}`, {
      method: "PUT",
      body: JSON.stringify({ quantity }),
    }),

  removeCartItem: (itemId: number) =>
    apiRequest<Cart>(`/api/cart/items/${itemId}`, { method: "DELETE" }),

  clearCart: () => apiRequest<Cart>("/api/cart", { method: "DELETE" }),

  previewOrder: (deliveryInstructions?: string) =>
    apiRequest<OrderPreview>("/api/orders/preview", {
      method: "POST",
      body: JSON.stringify({
        delivery_instructions: deliveryInstructions || null,
      }),
    }),

  confirmOrder: (confirmationId: string) =>
    apiRequest<Order>("/api/orders/confirm", {
      method: "POST",
      body: JSON.stringify({ confirmation_id: confirmationId }),
    }),

  listOrders: () => apiRequest<Order[]>("/api/orders"),

  cancelOrder: (orderId: number) =>
    apiRequest<Order>(`/api/orders/${orderId}/cancel`, { method: "POST" }),

  sendChat: (message: string, sessionId?: string | null) =>
    apiRequest<ChatResponse>(
      "/api/chat",
      {
        method: "POST",
        body: JSON.stringify({ message, session_id: sessionId || null }),
      },
      true,
      CHAT_TIMEOUT_MS,
    ),

  sendChatStream: async (
    message: string,
    sessionId: string | null | undefined,
    handlers: {
      onStatus?: (stage: string) => void;
      onToolCall?: (trace: ToolCallTrace) => void;
      onDelta?: (text: string) => void;
    },
  ): Promise<ChatResponse> => {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE_URL}/api/chat/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ message, session_id: sessionId || null }),
    });
    if (!res.ok || !res.body) {
      return twiggyApi.sendChat(message, sessionId);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalPayload: ChatResponse | null = null;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() || "";
      for (const block of blocks) {
        const eventMatch = block.match(/^event:\s*(.+)$/m);
        const dataMatch = block.match(/^data:\s*(.+)$/m);
        if (!eventMatch || !dataMatch) continue;
        const ev = eventMatch[1].trim();
        const data = JSON.parse(dataMatch[1]);
        if (ev === "status" && handlers.onStatus) handlers.onStatus(data.stage);
        else if (ev === "tool_call" && handlers.onToolCall) handlers.onToolCall(data as ToolCallTrace);
        else if (ev === "delta" && handlers.onDelta) handlers.onDelta(String(data.text || ""));
        else if (ev === "done") finalPayload = data as ChatResponse;
        else if (ev === "error") throw new ApiError(500, data.detail || "Streaming error");
      }
    }
    if (!finalPayload) {
      throw new ApiError(500, "Stream ended without final response.");
    }
    return finalPayload;
  },

  streamOrder: async (
    orderId: number,
    onUpdate: (ev: {
      order_id: number;
      status: string;
      status_updated_at: string;
      estimated_eta_minutes: number | null;
      terminal: boolean;
    }) => void,
    signal: AbortSignal,
  ): Promise<void> => {
    const token = getStoredToken();
    const res = await fetch(
      `${API_BASE_URL}/api/orders/${orderId}/stream?max_ticks=25&poll_seconds=2`,
      {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        signal,
      },
    );
    if (!res.ok || !res.body) return;
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() || "";
      for (const block of blocks) {
        const eventMatch = block.match(/^event:\s*(.+)$/m);
        const dataMatch = block.match(/^data:\s*(.+)$/m);
        if (eventMatch?.[1].trim() === "status" && dataMatch) {
          onUpdate(JSON.parse(dataMatch[1]));
        }
      }
    }
  },

  getPreferenceMemory: () => apiRequest<PreferenceMemory>("/api/profile/memory"),

  getRecommendations: (city?: string) => {
    const suffix = city ? `?city=${encodeURIComponent(city)}` : "";
    return apiRequest<ContextualRecommendationsResponse>(`/api/recommendations${suffix}`);
  },

  createGroup: (title: string, restaurantId?: string | number | null) =>
    apiRequest<GroupOrder>("/api/groups", {
      method: "POST",
      body: JSON.stringify({ title, restaurant_id: restaurantId || null }),
    }),

  listGroups: () => apiRequest<GroupOrder[]>("/api/groups"),

  getGroup: (shareToken: string) =>
    apiRequest<GroupOrder>(`/api/groups/${encodeURIComponent(shareToken)}`),

  joinGroup: (shareToken: string) =>
    apiRequest<GroupOrder>(`/api/groups/${encodeURIComponent(shareToken)}/join`, {
      method: "POST",
    }),

  addGroupItem: (shareToken: string, dishId: string | number, quantity = 1) =>
    apiRequest<GroupOrder>(`/api/groups/${encodeURIComponent(shareToken)}/items`, {
      method: "POST",
      body: JSON.stringify({ dish_id: dishId, quantity }),
    }),

  removeGroupItem: (shareToken: string, itemId: number) =>
    apiRequest<GroupOrder>(
      `/api/groups/${encodeURIComponent(shareToken)}/items/${itemId}`,
      { method: "DELETE" },
    ),

  previewGroup: (shareToken: string) =>
    apiRequest<GroupOrderPreview>(
      `/api/groups/${encodeURIComponent(shareToken)}/preview`,
      { method: "POST" },
    ),

  confirmGroup: (shareToken: string, confirmationId: string) =>
    apiRequest<Order>(
      `/api/groups/${encodeURIComponent(shareToken)}/confirm`,
      { method: "POST", body: JSON.stringify({ confirmation_id: confirmationId }) },
    ),
};
