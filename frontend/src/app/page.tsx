"use client";

import { useEffect, useRef, useState } from "react";
import AuthView from "@/components/AuthView";
import CartPanel from "@/components/CartPanel";
import OrderTracker from "@/components/OrderTracker";
import ProfileModal from "@/components/ProfileModal";
import ToolTraceCard from "@/components/ToolTraceCard";
import FormattedMessage from "@/components/FormattedMessage";
import {
  apiFetch,
  CartState,
  ChatTurnMessage,
  OrderState,
  PendingConfirmation,
  streamSSE,
  ToolTraceItem,
  UserProfile,
} from "@/lib/api";

const QUICK_PROMPTS = [
  "Order something spicy under ₹300 that arrives in 30 mins",
  "Make it two",
  "Bhai kuch tasty aur mild veg dikhao under ₹250",
  "Order my usual",
];

export default function HomePage() {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatTurnMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [liveStatus, setLiveStatus] = useState<string | null>(null);
  const [cart, setCart] = useState<CartState | null>(null);
  const [pendingConfirm, setPendingConfirm] = useState<PendingConfirmation | null>(null);
  const [activeOrder, setActiveOrder] = useState<OrderState | null>(null);
  const [showProfile, setShowProfile] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const saved = localStorage.getItem("twiggy_token");
    if (!saved) return;
    apiFetch<{ user: UserProfile }>("/api/auth/me", {}, saved)
      .then((res) => {
        setToken(saved);
        setUser(res.user);
      })
      .catch(() => localStorage.removeItem("twiggy_token"));
  }, []);

  useEffect(() => {
    if (!token) return;
    apiFetch<CartState>("/api/cart", {}, token).then(setCart).catch(() => {});
    apiFetch<{ orders: OrderState[] }>("/api/orders", {}, token)
      .then((res) => {
        if (res.orders?.length) setActiveOrder(res.orders[0]);
      })
      .catch(() => {});
  }, [token]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, liveStatus]);

  const handleAuthSuccess = (newToken: string, newUser: UserProfile) => {
    localStorage.setItem("twiggy_token", newToken);
    setToken(newToken);
    setUser(newUser);
    setMessages([]);
    setSessionId(null);
  };

  const logout = () => {
    localStorage.removeItem("twiggy_token");
    setToken(null);
    setUser(null);
    setCart(null);
    setActiveOrder(null);
    setPendingConfirm(null);
    setMessages([]);
    setSessionId(null);
  };

  const sendMessage = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text || !token || sending) return;

    setInput("");
    setSending(true);
    setLiveStatus("Thinking...");

    const userMsgId = `u_${Date.now()}`;
    const assistantMsgId = `a_${Date.now()}`;

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: text, tool_trace: [] },
      { id: assistantMsgId, role: "assistant", content: "", tool_trace: [], streaming: true },
    ]);

    try {
      await streamSSE(
        "/api/chat/stream",
        { method: "POST", token, body: { message: text, session_id: sessionId } },
        (event, rawData) => {
          const data = rawData as Record<string, unknown>;
          if (event === "session" && typeof data.session_id === "string") {
            setSessionId(data.session_id);
          } else if (event === "tool_start") {
            setLiveStatus(`Calling ${String(data.tool)}()...`);
          } else if (event === "tool_end") {
            const item = data as unknown as ToolTraceItem;
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, tool_trace: [...m.tool_trace, item] } : m
              )
            );
          } else if (event === "cart_update") {
            setCart(data as unknown as CartState);
          } else if (event === "order_update") {
            setActiveOrder(data as unknown as OrderState);
          } else if (event === "token" && typeof data.chunk === "string") {
            setLiveStatus(null);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, content: m.content + data.chunk } : m
              )
            );
          } else if (event === "done") {
            setLiveStatus(null);
            if (data.cart) setCart(data.cart as CartState);
            setPendingConfirm((data.pending_confirmation as PendingConfirmation) || null);
            if (data.active_order) setActiveOrder(data.active_order as OrderState);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      content: (data.reply as string) || m.content,
                      tool_trace: (data.tool_trace as ToolTraceItem[]) || m.tool_trace,
                      streaming: false,
                    }
                  : m
              )
            );
          } else if (event === "error") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? { ...m, content: `Error: ${String(data.message || "Request failed")}`, streaming: false }
                  : m
              )
            );
          }
        }
      );
    } catch (err) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId
            ? {
                ...m,
                content: err instanceof Error ? err.message : "Failed to reach Genie backend.",
                streaming: false,
              }
            : m
        )
      );
    } finally {
      setSending(false);
      setLiveStatus(null);
    }
  };

  const confirmPendingOrder = async () => {
    if (!token || !pendingConfirm || sending) return;
    setSending(true);
    setLiveStatus("Placing order...");
    const t0 = performance.now();
    try {
      const order = await apiFetch<OrderState>(
        "/api/orders/place",
        {
          method: "POST",
          body: JSON.stringify({
            confirmation_id: pendingConfirm.confirmation_id,
            high_value_confirmed: pendingConfirm.requires_high_value_confirm,
          }),
        },
        token
      );
      const latency = Math.round(performance.now() - t0);
      setActiveOrder(order);
      setPendingConfirm(null);
      const emptyCart = await apiFetch<CartState>("/api/cart", {}, token);
      setCart(emptyCart);

      setMessages((prev) => [
        ...prev,
        { id: `u_${Date.now()}`, role: "user", content: "Yes, place order.", tool_trace: [] },
        {
          id: `a_${Date.now()}`,
          role: "assistant",
          content: `Order placed! Order **${order.order_id.slice(0, 8)}** from **${order.restaurant_name}** (₹${order.total_amount}, ETA ~${order.eta_minutes} mins) is now **${order.status}**. Watch live updates in the tracker on the right.`,
          tool_trace: [
            {
              tool: "place_order",
              args: {
                confirmation_id: pendingConfirm.confirmation_id,
                high_value_confirmed: pendingConfirm.requires_high_value_confirm,
              },
              ok: true,
              latency_ms: latency,
              error_code: null,
              summary: `Order ${order.order_id.slice(0, 8)} placed — status ${order.status}.`,
            },
          ],
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `a_${Date.now()}`,
          role: "assistant",
          content: `Could not place order: ${err instanceof Error ? err.message : "Unknown error"}`,
          tool_trace: [],
        },
      ]);
    } finally {
      setSending(false);
      setLiveStatus(null);
    }
  };

  const clearCart = async () => {
    if (!token) return;
    const updated = await apiFetch<CartState>("/api/cart", { method: "DELETE" }, token);
    setCart(updated);
    setPendingConfirm(null);
  };

  const cancelOrder = async (orderId: string) => {
    if (!token) return;
    const updated = await apiFetch<OrderState>(
      `/api/orders/${orderId}/cancel`,
      { method: "POST", body: JSON.stringify({ reason: "Cancelled from Genie UI" }) },
      token
    );
    setActiveOrder(updated);
  };

  if (!token || !user) {
    return <AuthView onAuthSuccess={handleAuthSuccess} />;
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Header */}
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur px-5 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="text-lg font-bold text-orange-400">Twiggy Genie</span>
          <span className="text-xs px-2 py-0.5 rounded-full bg-slate-800 text-slate-300">
            {user.city} · {user.diet.toUpperCase()}
          </span>
          {user.allergens.length > 0 && (
            <span className="text-xs px-2 py-0.5 rounded-full bg-red-500/15 text-red-300 border border-red-500/30">
              No {user.allergens.join(", ")}
            </span>
          )}
          <span className="text-xs text-slate-400">Budget ₹{user.default_budget}</span>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <button
            type="button"
            onClick={() => setShowProfile(true)}
            className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 transition"
          >
            Edit Profile
          </button>
          <button
            type="button"
            onClick={logout}
            className="px-3 py-1.5 rounded-lg border border-slate-700 hover:bg-slate-800 text-slate-300 transition"
          >
            Logout
          </button>
        </div>
      </header>

      {/* Main 2-column Workspace */}
      <main className="flex-1 max-w-6xl w-full mx-auto p-4 grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Chat Column */}
        <section className="lg:col-span-8 bg-slate-900 border border-slate-800 rounded-2xl flex flex-col h-[calc(100vh-110px)]">
          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {messages.length === 0 && (
              <div className="py-10 text-center space-y-4">
                <h2 className="text-xl font-semibold">What are you craving in {user.city}?</h2>
                <p className="text-sm text-slate-400 max-w-md mx-auto">
                  Every recommendation and cart edit runs through Twiggy&apos;s MCP tools with code-enforced diet, allergen, and confirmation guardrails.
                </p>
                <div className="flex flex-wrap justify-center gap-2 pt-2">
                  {QUICK_PROMPTS.map((p) => (
                    <button
                      key={p}
                      type="button"
                      onClick={() => sendMessage(p)}
                      className="text-xs px-3 py-1.5 rounded-full bg-slate-800 hover:bg-slate-700 text-slate-200 transition"
                    >
                      {p}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m) => (
              <div
                key={m.id}
                className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div className={`max-w-[85%] ${m.role === "user" ? "" : "w-full"}`}>
                  {m.role === "assistant" && <ToolTraceCard trace={m.tool_trace} />}
                  <div
                    className={`rounded-2xl px-4 py-2.5 text-sm whitespace-pre-wrap leading-relaxed ${
                      m.role === "user"
                        ? "bg-orange-500 text-white"
                        : "bg-slate-800/90 text-slate-100 border border-slate-700/60"
                    }`}
                  >
                    {m.content ? <FormattedMessage content={m.content} /> : m.streaming ? "..." : ""}
                  </div>
                </div>
              </div>
            ))}

            {liveStatus && (
              <div className="text-xs text-orange-300 animate-pulse px-1">{liveStatus}</div>
            )}
            <div ref={endRef} />
          </div>

          {/* One-click confirmation banner when preview_order is awaiting "yes" */}
          {pendingConfirm && !sending && (
            <div className="mx-4 mb-2 p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/40 flex flex-wrap items-center justify-between gap-2 text-xs">
              <div>
                <span className="font-semibold text-emerald-300">
                  Order Preview Ready (₹{pendingConfirm.cart_summary.total_amount})
                </span>
                <span className="text-slate-300 ml-2">
                  {pendingConfirm.requires_high_value_confirm
                    ? "High-value order (> ₹2,000) — explicit re-confirmation required."
                    : "Confirm to place your order."}
                </span>
              </div>
              <button
                type="button"
                onClick={confirmPendingOrder}
                className="px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-600 text-slate-950 font-semibold transition"
              >
                Yes, Place Order
              </button>
            </div>
          )}

          {/* Input Bar */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
            className="p-3 border-t border-slate-800 flex gap-2"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={sending}
              placeholder="Ask Genie in English or Hinglish... (e.g. 'swap for less spicy', 'make it two')"
              className="flex-1 bg-slate-950 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm focus:outline-none focus:border-orange-500"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="px-5 py-2.5 rounded-xl bg-orange-500 hover:bg-orange-600 disabled:opacity-50 text-white text-sm font-semibold transition"
            >
              Send
            </button>
          </form>
        </section>

        {/* Right Sidebar: Live Cart + Live Order Tracker */}
        <aside className="lg:col-span-4 space-y-4">
          <CartPanel cart={cart} onClearCart={clearCart} onQuickPrompt={sendMessage} />
          <OrderTracker
            token={token}
            order={activeOrder}
            onOrderUpdated={setActiveOrder}
            onCancelOrder={cancelOrder}
          />
        </aside>
      </main>

      {showProfile && (
        <ProfileModal
          token={token}
          user={user}
          onClose={() => setShowProfile(false)}
          onSaved={(updated) => setUser(updated)}
        />
      )}
    </div>
  );
}