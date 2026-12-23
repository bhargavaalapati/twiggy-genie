export const API_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export interface UserProfile {
  id: string;
  email: string;
  name: string;
  city: string;
  address: string;
  lat: number;
  lng: number;
  diet: "veg" | "jain" | "eggetarian" | "nonveg";
  allergens: string[];
  default_budget: number;
}

export interface ToolTraceItem {
  tool: string;
  args: Record<string, unknown>;
  ok: boolean;
  latency_ms: number;
  error_code: string | null;
  summary: string;
}

export interface CartItem {
  dish_id: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  quantity: number;
  unit_price: number;
  line_total: number;
}

export interface CartState {
  restaurant: { id: string; name: string; city: string; is_open: boolean } | null;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  eta_minutes: number;
  default_budget: number;
  over_budget: boolean;
  budget_warning?: string | null;
  requires_high_value_confirm: boolean;
  high_value_warning?: string | null;
  high_value_threshold: number;
}

export interface OrderTimelineEvent {
  status: string;
  message: string;
  timestamp: string;
}

export interface OrderState {
  order_id: string;
  restaurant_id: string;
  restaurant_name: string;
  status: string;
  total_amount: number;
  eta_minutes: number;
  items: CartItem[];
  can_cancel: boolean;
  created_at: string;
  updated_at: string;
  timeline: OrderTimelineEvent[];
}

export interface PendingConfirmation {
  confirmation_id: string;
  expires_at: string;
  ttl_seconds: number;
  requires_high_value_confirm: boolean;
  delivery_address: string;
  cart_summary: CartState;
}

export interface ChatTurnMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  tool_trace: ToolTraceItem[];
  streaming?: boolean;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_URL}${path}`, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data?.detail;
    const msg =
      typeof detail === "string"
        ? detail
        : detail?.message || data?.message || `HTTP ${res.status}`;
    throw new Error(msg);
  }
  return data as T;
}

export async function streamSSE(
  path: string,
  options: { method?: string; body?: unknown; token: string; signal?: AbortSignal },
  onEvent: (event: string, data: unknown) => void
): Promise<void> {
  const res = await fetch(`${API_URL}${path}`, {
    method: options.method || "GET",
    headers: {
      Authorization: `Bearer ${options.token}`,
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: options.body ? JSON.stringify(options.body) : undefined,
    signal: options.signal,
  });

  if (!res.ok || !res.body) {
    throw new Error(`Stream error: HTTP ${res.status}`);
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
      if (!block.trim()) continue;
      let eventName = "message";
      const dataLines: string[] = [];

      for (const line of block.split(/\r?\n/)) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }

      if (dataLines.length > 0) {
        try {
          onEvent(eventName, JSON.parse(dataLines.join("\n")));
        } catch {
          onEvent(eventName, dataLines.join("\n"));
        }
      }
    }
  }
}