"use client";

import { useEffect, useRef, useState } from "react";
import AuthView from "@/components/AuthView";
import CartPanel from "@/components/CartPanel";
import FormattedMessage from "@/components/FormattedMessage";
import OrderTracker from "@/components/OrderTracker";
import ProfileModal from "@/components/ProfileModal";
import ToolTraceCard from "@/components/ToolTraceCard";
import TutorialTour from "@/components/TutorialTour";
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

const STARTER_CARDS = [
  {
    title: "Fast & Spicy under ₹300",
    subtitle: "Tests ETA, spice, diet & allergen filters",
    prompt: "Order something spicy under ₹300 that arrives in 30 mins",
  },
  {
    title: "Hinglish Comfort Meal",
    subtitle: "Bilingual search & recommendations",
    prompt: "Bhai kuch tasty aur mild veg dikhao under ₹250",
  },
  {
    title: "Test Diet / Allergen Guardrail",
    subtitle: "Code-enforced hard block + safe swap",
    prompt: "Add Chettinad Chicken or something with peanuts to my cart",
  },
  {
    title: "Repeat My Usual",
    subtitle: "Uses past-order memory (G2)",
    prompt: "Order my usual from my past orders",
  },
];

const SIDEBAR_TESTS = [
  { label: "🌶️ Spicy < ₹300 in 30m", prompt: "Order something spicy under ₹300 that arrives in 30 mins" },
  { label: "✌️ Multi-turn: Make it two", prompt: "Make it two" },
  { label: "🛡️ Trigger Diet Guardrail", prompt: "Add Chettinad Chicken to my cart" },
  { label: "💰 High-Value (>₹2000) Gate", prompt: "Order 10 dishes for my office team" },
  { label: "🗣️ Hinglish Order", prompt: "Yaar kuch light aur jaldi aane wala veg khana suggest karo" },
];

interface SavedSession {
  id: string;
  title: string;
  updatedAt: number;
}

export default function HomePage() {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessions, setSessions] = useState<SavedSession[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [messages, setMessages] = useState<ChatTurnMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [liveStatus, setLiveStatus] = useState<string | null>(null);
  const [cart, setCart] = useState<CartState | null>(null);
  const [pendingConfirm, setPendingConfirm] = useState<PendingConfirmation | null>(null);
  const [activeOrder, setActiveOrder] = useState<OrderState | null>(null);
  const [showProfile, setShowProfile] = useState(false);
  const [showTour, setShowTour] = useState(false);
  const [leftOpen, setLeftOpen] = useState(true);
  const [rightOpen, setRightOpen] = useState(true);

  const endRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const sessionsKey = user ? `twiggy_sessions_${user.id}` : null;
  const activeSessionKey = user ? `twiggy_active_session_${user.id}` : null;

  const saveSessionMeta = (sid: string, firstPrompt: string) => {
    if (!sessionsKey || !activeSessionKey) return;
    localStorage.setItem(activeSessionKey, sid);
    setSessions((prev) => {
      const existing = prev.find((s) => s.id === sid);
      const title =
        existing?.title ||
        (firstPrompt.length > 34 ? `${firstPrompt.slice(0, 34)}…` : firstPrompt);
      const next = [
        { id: sid, title, updatedAt: Date.now() },
        ...prev.filter((s) => s.id !== sid),
      ].slice(0, 15);
      localStorage.setItem(sessionsKey, JSON.stringify(next));
      return next;
    });
  };

  const loadSession = async (sid: string, activeToken?: string, userIdOverride?: string) => {
    const authToken = activeToken || token;
    const uid = userIdOverride || user?.id;
    if (!authToken || sending) return;

    setLoadingHistory(true);
    setSessionId(sid);
    setPendingConfirm(null);
    if (uid) localStorage.setItem(`twiggy_active_session_${uid}`, sid);

    try {
      const res = await apiFetch<{
        session_id: string;
        messages: {
          id: string;
          role: "user" | "assistant";
          content: string;
          tool_trace: ToolTraceItem[];
        }[];
      }>(`/api/chat/history?session_id=${encodeURIComponent(sid)}`, {}, authToken);
      setMessages(res.messages || []);
    } catch {
      setMessages([]);
    } finally {
      setLoadingHistory(false);
    }
  };

  const deleteSession = async (sid: string) => {
    if (!token || !sessionsKey || !activeSessionKey) return;
    setSessions((prev) => {
      const next = prev.filter((s) => s.id !== sid);
      localStorage.setItem(sessionsKey, JSON.stringify(next));
      return next;
    });
    if (sessionId === sid) {
      setSessionId(null);
      setMessages([]);
      setPendingConfirm(null);
      localStorage.removeItem(activeSessionKey);
    }
    apiFetch(
      `/api/chat/history?session_id=${encodeURIComponent(sid)}`,
      { method: "DELETE" },
      token
    ).catch(() => {});
  };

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
    if (!token || !user) return;
    apiFetch<CartState>("/api/cart", {}, token).then(setCart).catch(() => {});
    apiFetch<{ orders: OrderState[] }>("/api/orders", {}, token)
      .then((res) => {
        if (res.orders?.length) setActiveOrder(res.orders[0]);
      })
      .catch(() => {});

    try {
      const raw = localStorage.getItem(`twiggy_sessions_${user.id}`);
      const parsed: SavedSession[] = raw ? JSON.parse(raw) : [];
      setSessions(parsed);
      const lastSid = localStorage.getItem(`twiggy_active_session_${user.id}`);
      if (lastSid) {
        loadSession(lastSid, token, user.id);
      }
    } catch {
      setSessions([]);
    }

    if (!localStorage.getItem("twiggy_tour_done")) {
      const timer = setTimeout(() => setShowTour(true), 450);
      return () => clearTimeout(timer);
    }
  }, [token, user?.id]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, liveStatus]);

  // Auto-resize composer textarea
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [input]);

  const handleAuthSuccess = (newToken: string, newUser: UserProfile) => {
    localStorage.setItem("twiggy_token", newToken);
    setToken(newToken);
    setUser(newUser);
    setMessages([]);
    setSessionId(null);
  };

  const startNewChat = () => {
    setMessages([]);
    setSessionId(null);
    setPendingConfirm(null);
    setLiveStatus(null);
    if (activeSessionKey) localStorage.removeItem(activeSessionKey);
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
    setSessions([]);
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
            saveSessionMeta(data.session_id, text);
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
    setLiveStatus("Placing order (0-LLM fast path)...");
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
      setRightOpen(true);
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

  const cartItemCount = (cart?.items || []).reduce((acc, it) => acc + it.quantity, 0);

  return (
    <div className="h-screen bg-[#0c0d10] text-zinc-100 flex overflow-hidden">
      {/* Left Sidebar (ChatGPT / Claude style) */}
      <aside
        className={`${
          leftOpen ? "w-72" : "w-0"
        } hidden md:flex flex-col bg-[#111217] border-r border-zinc-800/80 transition-all duration-200 overflow-hidden shrink-0`}
      >
        <div className="p-4 flex items-center justify-between border-b border-zinc-800/70">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-orange-500 to-amber-400 flex items-center justify-center text-zinc-950 font-black text-sm shadow-lg shadow-orange-500/20">
              TG
            </div>
            <div>
              <div className="text-sm font-semibold tracking-tight text-white">Twiggy Genie</div>
              <div className="text-[10px] text-zinc-400">MCP · LangGraph Agent</div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setLeftOpen(false)}
            title="Collapse sidebar"
            className="p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-zinc-800/80 transition"
          >
            ◀
          </button>
        </div>

        <div className="p-3 space-y-4 flex-1 overflow-y-auto">
          <button
            type="button"
            onClick={startNewChat}
            className="w-full flex items-center justify-center gap-2 py-2.5 px-3 rounded-xl bg-zinc-800/80 hover:bg-zinc-800 border border-zinc-700/70 text-xs font-medium text-zinc-100 transition"
          >
            <span className="text-orange-400 text-base leading-none">+</span>
            <span>New Chat</span>
          </button>

          {/* Recent Persistent Chats */}
          {sessions.length > 0 && (
            <div className="space-y-1">
              <div className="px-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
                Recent Chats
              </div>
              <div className="space-y-1 max-h-40 overflow-y-auto pr-0.5">
                {sessions.map((s) => (
                  <div
                    key={s.id}
                    className={`group flex items-center justify-between rounded-xl px-2.5 py-1.5 text-xs transition ${
                      sessionId === s.id
                        ? "bg-orange-500/15 text-orange-300 border border-orange-500/30"
                        : "text-zinc-300 hover:bg-zinc-800/70"
                    }`}
                  >
                    <button
                      type="button"
                      disabled={sending || loadingHistory}
                      onClick={() => loadSession(s.id)}
                      className="flex-1 text-left truncate pr-1"
                    >
                      {s.title}
                    </button>
                    <button
                      type="button"
                      title="Delete chat"
                      onClick={() => deleteSession(s.id)}
                      className="opacity-0 group-hover:opacity-100 text-zinc-500 hover:text-red-400 px-1 transition"
                    >
                      ✕
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Safety Profile Card */}
          <div
            data-tour="profile-card"
            className="rounded-2xl bg-zinc-900/90 border border-zinc-800 p-3.5 space-y-2.5 text-xs"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
                Active Guardrails
              </span>
              <button
                type="button"
                onClick={() => setShowProfile(true)}
                className="text-orange-400 hover:text-orange-300 font-medium"
              >
                Edit
              </button>
            </div>

            <div className="flex flex-wrap gap-1.5">
              <span className="px-2 py-0.5 rounded-md bg-zinc-800 text-zinc-200">{user.city}</span>
              <span className="px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-300 font-medium">
                {user.diet.toUpperCase()}
              </span>
              <span className="px-2 py-0.5 rounded-md bg-zinc-800 text-zinc-300">
                ₹{user.default_budget}
              </span>
            </div>

            {user.allergens.length > 0 ? (
              <div className="flex flex-wrap gap-1">
                {user.allergens.map((a) => (
                  <span
                    key={a}
                    className="px-2 py-0.5 rounded-md bg-red-500/15 text-red-300 border border-red-500/25 text-[11px]"
                  >
                    No {a}
                  </span>
                ))}
              </div>
            ) : (
              <div className="text-[11px] text-zinc-500">No allergens configured</div>
            )}
          </div>

          {/* Quick Test Prompts */}
          <div data-tour="guardrail-prompts" className="space-y-1.5">
            <div className="px-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
              Try Scenarios
            </div>
            {SIDEBAR_TESTS.map((item) => (
              <button
                key={item.label}
                type="button"
                disabled={sending}
                onClick={() => sendMessage(item.prompt)}
                className="w-full text-left px-3 py-2 rounded-xl text-xs text-zinc-300 hover:text-white hover:bg-zinc-800/70 disabled:opacity-50 transition truncate"
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        {/* Sidebar Footer */}
        <div className="p-3 border-t border-zinc-800/70 space-y-2 text-xs">
          <button
            type="button"
            onClick={() => setShowTour(true)}
            className="w-full py-2 px-3 rounded-xl bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-300 flex items-center justify-between transition"
          >
            <span>Interactive Tour</span>
            <span className="text-orange-400 font-semibold">?</span>
          </button>

          <div className="flex items-center justify-between px-2 pt-1">
            <div className="truncate pr-2">
              <div className="font-medium text-zinc-200 truncate">{user.name}</div>
              <div className="text-[11px] text-zinc-500 truncate">{user.email}</div>
            </div>
            <button
              type="button"
              onClick={logout}
              className="text-zinc-400 hover:text-red-400 shrink-0 transition"
            >
              Logout
            </button>
          </div>
        </div>
      </aside>

      {/* Center Conversational Canvas */}
      <div className="flex-1 flex flex-col min-w-0 relative">
        {/* Minimal Top Bar */}
        <header className="h-14 px-4 border-b border-zinc-800/60 bg-[#0c0d10]/85 backdrop-blur flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2.5">
            {!leftOpen && (
              <button
                type="button"
                onClick={() => setLeftOpen(true)}
                className="hidden md:inline-flex px-2.5 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-xs text-zinc-300"
              >
                ☰
              </button>
            )}
            <span className="font-semibold text-sm text-zinc-100">Genie</span>
            <span className="text-[11px] px-2 py-0.5 rounded-full bg-zinc-800/90 text-zinc-400 border border-zinc-700/60">
              MCP Streamable HTTP
            </span>
          </div>

          <div className="flex items-center gap-2 text-xs">
            <button
              type="button"
              onClick={() => setShowTour(true)}
              className="md:hidden px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-300"
            >
              ? Tour
            </button>
            <button
              type="button"
              onClick={() => setShowProfile(true)}
              className="md:hidden px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-300"
            >
              {user.diet.toUpperCase()} · ₹{user.default_budget}
            </button>
            <button
              type="button"
              onClick={() => setRightOpen((o) => !o)}
              className="px-3 py-1.5 rounded-xl bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-200 flex items-center gap-2 transition"
            >
              <span>Cart &amp; Orders</span>
              {cartItemCount > 0 && (
                <span className="px-1.5 py-0.5 rounded-full bg-orange-500 text-zinc-950 font-bold text-[10px]">
                  {cartItemCount}
                </span>
              )}
            </button>
          </div>
        </header>

        {/* Scrollable Chat Feed */}
        <div className="flex-1 overflow-y-auto px-4 py-6">
          <div className="max-w-3xl mx-auto space-y-6">
            {loadingHistory ? (
              <div className="py-16 text-center text-xs text-zinc-400">
                Loading conversation history...
              </div>
            ) : messages.length === 0 ? (
              <div className="pt-10 pb-6 space-y-8">
                <div className="text-center space-y-3">
                  <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-orange-500/10 border border-orange-500/25 text-orange-300 text-xs font-medium">
                    <span>●</span>
                    <span>
                      {user.city} · {user.diet.toUpperCase()}
                      {user.allergens.length > 0 ? ` · No ${user.allergens.join(", ")}` : ""}
                    </span>
                  </div>
                  <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight bg-gradient-to-r from-white via-zinc-200 to-orange-300 bg-clip-text text-transparent">
                    What are we eating today, {user.name.split(" ")[0]}?
                  </h1>
                  <p className="text-sm text-zinc-400 max-w-lg mx-auto">
                    Ask in English or Hinglish. Every tool call is inspectable, and diet, allergen, budget, and confirmation checks are enforced in code.
                  </p>
                </div>

                {/* 2x2 Gemini/Claude-style Starter Cards */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {STARTER_CARDS.map((card) => (
                    <button
                      key={card.title}
                      type="button"
                      onClick={() => sendMessage(card.prompt)}
                      className="group text-left p-4 rounded-2xl bg-zinc-900/70 hover:bg-zinc-900 border border-zinc-800/90 hover:border-orange-500/40 transition"
                    >
                      <div className="text-sm font-medium text-zinc-100 group-hover:text-orange-300 transition">
                        {card.title}
                      </div>
                      <div className="text-xs text-zinc-400 mt-1">{card.subtitle}</div>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m) => (
                <div
                  key={m.id}
                  className={`flex gap-3 ${m.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  {m.role === "assistant" && (
                    <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-orange-500 to-amber-400 flex items-center justify-center text-zinc-950 font-black text-[11px] shrink-0 mt-1">
                      G
                    </div>
                  )}

                  <div className={m.role === "user" ? "max-w-[80%]" : "flex-1 min-w-0"}>
                    {m.role === "assistant" && <ToolTraceCard trace={m.tool_trace} />}
                    <div
                      className={`text-sm leading-relaxed ${
                        m.role === "user"
                          ? "bg-zinc-800 text-zinc-100 rounded-2xl rounded-tr-sm px-4 py-2.5 border border-zinc-700/70"
                          : "text-zinc-200 px-1 py-0.5"
                      }`}
                    >
                      {m.content ? (
                        <FormattedMessage content={m.content} />
                      ) : m.streaming ? (
                        <span className="inline-flex gap-1 py-1">
                          <span className="w-1.5 h-1.5 rounded-full bg-orange-400 animate-bounce" />
                          <span className="w-1.5 h-1.5 rounded-full bg-orange-400 animate-bounce [animation-delay:120ms]" />
                          <span className="w-1.5 h-1.5 rounded-full bg-orange-400 animate-bounce [animation-delay:240ms]" />
                        </span>
                      ) : null}
                    </div>
                  </div>
                </div>
              ))
            )}

            {liveStatus && (
              <div className="flex items-center gap-2 text-xs text-orange-300/90 pl-10">
                <span className="w-2 h-2 rounded-full bg-orange-400 animate-ping" />
                <span>{liveStatus}</span>
              </div>
            )}
            <div ref={endRef} />
          </div>
        </div>

        {/* Sticky Floating Composer */}
        <div className="px-4 pb-4 pt-2 bg-gradient-to-t from-[#0c0d10] via-[#0c0d10]/95 to-transparent shrink-0">
          <div className="max-w-3xl mx-auto space-y-2.5">
            {/* One-Click Confirmation Bar */}
            {pendingConfirm && !sending && (
              <div className="p-3 rounded-2xl bg-emerald-500/10 border border-emerald-500/35 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div>
                  <span className="font-semibold text-emerald-300">
                    Order Preview Ready · ₹{pendingConfirm.cart_summary.total_amount}
                  </span>
                  <span className="text-zinc-300 ml-2">
                    {pendingConfirm.requires_high_value_confirm
                      ? "High-value order (> ₹2,000) — explicit re-confirmation required."
                      : "Single-use confirmation token ready (0-LLM checkout)."}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={confirmPendingOrder}
                  className="px-4 py-1.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-semibold transition"
                >
                  Yes, Place Order
                </button>
              </div>
            )}

            {/* Pill Input Box */}
            <form
              data-tour="chat-composer"
              onSubmit={(e) => {
                e.preventDefault();
                sendMessage();
              }}
              className="rounded-2xl bg-[#16181f] border border-zinc-700/80 focus-within:border-orange-500/70 shadow-xl transition p-2.5"
            >
              <textarea
                ref={textareaRef}
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    sendMessage();
                  }
                }}
                disabled={sending}
                placeholder="Ask Genie in English or Hinglish... (Enter to send, Shift+Enter for new line)"
                className="w-full bg-transparent px-2 py-1 text-sm text-zinc-100 placeholder:text-zinc-500 focus:outline-none resize-none max-h-40"
              />
              <div className="flex items-center justify-between pt-2 px-1 border-t border-zinc-800/70 mt-1">
                <div className="text-[11px] text-zinc-500 truncate">
                  Guardrails active: <span className="text-zinc-300">{user.diet}</span>
                  {user.allergens.length > 0 && (
                    <span> · blocks {user.allergens.join(", ")}</span>
                  )}
                </div>
                <button
                  type="submit"
                  disabled={sending || !input.trim()}
                  className="px-4 py-1.5 rounded-xl bg-orange-500 hover:bg-orange-400 disabled:bg-zinc-800 disabled:text-zinc-500 text-zinc-950 text-xs font-semibold transition"
                >
                  {sending ? "..." : "Send ↑"}
                </button>
              </div>
            </form>
          </div>
        </div>
      </div>

      {/* Right Inspector Rail (Live Cart + Live SSE Order Tracker) */}
      {rightOpen && (
        <aside
          data-tour="right-rail"
          className="w-80 xl:w-96 hidden lg:flex flex-col bg-[#111217] border-l border-zinc-800/80 p-4 space-y-4 overflow-y-auto shrink-0"
        >
          <CartPanel cart={cart} onClearCart={clearCart} onQuickPrompt={sendMessage} />
          <OrderTracker
            token={token}
            order={activeOrder}
            onOrderUpdated={setActiveOrder}
            onCancelOrder={cancelOrder}
          />
        </aside>
      )}

      {showProfile && (
        <ProfileModal
          token={token}
          user={user}
          onClose={() => setShowProfile(false)}
          onSaved={(updated) => setUser(updated)}
        />
      )}

      <TutorialTour open={showTour} onClose={() => setShowTour(false)} />
    </div>
  );
}