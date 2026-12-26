"use client";

import { useEffect, useState } from "react";

interface TourStep {
  target?: string;
  title: string;
  badge: string;
  body: string;
}

const STEPS: TourStep[] = [
  {
    title: "Welcome to Twiggy Genie",
    badge: "MCP Food Agent",
    body: "Order food naturally in English or Hinglish. Every search, cart mutation, and checkout runs through 8 typed MCP tools backed by Neon PostgreSQL.",
  },
  {
    target: "profile-card",
    title: "Code-Enforced Safety Profile",
    badge: "Hard Guardrails",
    body: "Your Diet (Veg / Jain / Eggetarian / Non-Veg), Allergens, and Budget are enforced in Python backend code—not just prompts. Edit them anytime to test live blocks.",
  },
  {
    target: "guardrail-prompts",
    title: "1-Click Test & Guardrail Prompts",
    badge: "Try These",
    body: "Test multi-turn ordering, Hinglish queries, past-order memory ('my usual'), or deliberate diet/allergen traps straight from the sidebar.",
  },
  {
    target: "chat-composer",
    title: "Streaming Chat & 0-LLM Confirmation",
    badge: "LangGraph FSM",
    body: "Genie always previews your cart and mints a single-use SHA-256 confirmation token before ordering. Replying 'yes' (or clicking Confirm) executes in 0 LLM calls.",
  },
  {
    target: "right-rail",
    title: "Live Cart & Real-Time SSE Tracker",
    badge: "Live Updates",
    body: "Track cart totals, > ₹2,000 high-value warnings, and watch your order automatically advance from PLACED → DELIVERED over Server-Sent Events.",
  },
];

interface Props {
  open: boolean;
  onClose: () => void;
}

export default function TutorialTour({ open, onClose }: Props) {
  const [stepIdx, setStepIdx] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);

  useEffect(() => {
    if (!open) {
      setStepIdx(0);
      return;
    }

    const updateRect = () => {
      const targetName = STEPS[stepIdx]?.target;
      if (!targetName) {
        setRect(null);
        return;
      }
      const el = document.querySelector(`[data-tour="${targetName}"]`);
      if (el) {
        const r = el.getBoundingClientRect();
        if (r.width > 0 && r.height > 0) {
          setRect(r);
          return;
        }
      }
      setRect(null);
    };

    updateRect();
    window.addEventListener("resize", updateRect);
    window.addEventListener("scroll", updateRect, true);
    return () => {
      window.removeEventListener("resize", updateRect);
      window.removeEventListener("scroll", updateRect, true);
    };
  }, [open, stepIdx]);

  if (!open) return null;

  const step = STEPS[stepIdx];
  const isLast = stepIdx === STEPS.length - 1;

  const finish = () => {
    localStorage.setItem("twiggy_tour_done", "1");
    onClose();
  };

  // Position tooltip neatly near the spotlighted element (fallback to center)
  let cardStyle: React.CSSProperties = {};
  if (rect && typeof window !== "undefined" && window.innerWidth >= 1024) {
    const cardW = 340;
    const margin = 16;
    const fitsRight = rect.right + margin + cardW < window.innerWidth;
    const fitsLeft = rect.left - margin - cardW > 0;
    const fitsAbove = rect.top - 220 > 0;

    if (fitsRight) {
      cardStyle = {
        position: "fixed",
        top: Math.min(Math.max(16, rect.top), window.innerHeight - 240),
        left: rect.right + margin,
      };
    } else if (fitsLeft) {
      cardStyle = {
        position: "fixed",
        top: Math.min(Math.max(16, rect.top), window.innerHeight - 240),
        left: rect.left - cardW - margin,
      };
    } else if (fitsAbove) {
      cardStyle = {
        position: "fixed",
        top: rect.top - 220,
        left: Math.min(Math.max(16, rect.left), window.innerWidth - cardW - 16),
      };
    }
  }

  const hasFloatingPos = Object.keys(cardStyle).length > 0;

  const pad = 6;
  const cutTop = rect ? Math.max(0, rect.top - pad) : 0;
  const cutLeft = rect ? Math.max(0, rect.left - pad) : 0;
  const cutWidth = rect ? rect.width + pad * 2 : 0;
  const cutHeight = rect ? rect.height + pad * 2 : 0;

  return (
    <div className="fixed inset-0 z-50 pointer-events-none">
      {/* Backdrop: 4 surrounding panels leave the spotlighted element 100% sharp & unblurred */}
      {rect ? (
        <>
          <div
            onClick={finish}
            className="fixed left-0 right-0 top-0 bg-black/65 backdrop-blur-[2px] pointer-events-auto"
            style={{ height: cutTop }}
          />
          <div
            onClick={finish}
            className="fixed left-0 right-0 bottom-0 bg-black/65 backdrop-blur-[2px] pointer-events-auto"
            style={{ top: cutTop + cutHeight }}
          />
          <div
            onClick={finish}
            className="fixed left-0 bg-black/65 backdrop-blur-[2px] pointer-events-auto"
            style={{ top: cutTop, width: cutLeft, height: cutHeight }}
          />
          <div
            onClick={finish}
            className="fixed right-0 bg-black/65 backdrop-blur-[2px] pointer-events-auto"
            style={{ top: cutTop, left: cutLeft + cutWidth, height: cutHeight }}
          />
          {/* Crisp Glowing Ring */}
          <div
            className="fixed pointer-events-none rounded-2xl border-2 border-orange-400 shadow-[0_0_24px_rgba(249,115,22,0.55)] transition-all duration-300"
            style={{ top: cutTop, left: cutLeft, width: cutWidth, height: cutHeight }}
          />
        </>
      ) : (
        <div
          onClick={finish}
          className="fixed inset-0 bg-black/70 backdrop-blur-[2px] pointer-events-auto"
        />
      )}

      {/* Popover Card */}
      <div
        style={cardStyle}
        className={`pointer-events-auto w-[340px] max-w-[calc(100vw-2rem)] bg-zinc-900 border border-zinc-700/90 rounded-2xl p-5 shadow-2xl text-zinc-100 z-10 ${
          hasFloatingPos ? "" : "fixed top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2"
        }`}
      >
        <div className="flex items-center justify-between mb-2">
          <span className="text-[11px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded-full bg-orange-500/15 text-orange-400">
            {step.badge}
          </span>
          <span className="text-xs text-zinc-500">
            {stepIdx + 1} / {STEPS.length}
          </span>
        </div>

        <h3 className="text-base font-semibold text-white mb-1.5">{step.title}</h3>
        <p className="text-xs text-zinc-300 leading-relaxed mb-4">{step.body}</p>

        <div className="flex items-center justify-between pt-3 border-t border-zinc-800">
          <button
            type="button"
            onClick={finish}
            className="text-xs text-zinc-400 hover:text-zinc-200 transition"
          >
            Skip tour
          </button>

          <div className="flex items-center gap-2">
            {stepIdx > 0 && (
              <button
                type="button"
                onClick={() => setStepIdx((i) => i - 1)}
                className="px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs text-zinc-200 transition"
              >
                Back
              </button>
            )}
            <button
              type="button"
              onClick={isLast ? finish : () => setStepIdx((i) => i + 1)}
              className="px-3.5 py-1.5 rounded-lg bg-orange-500 hover:bg-orange-600 text-xs text-white font-semibold transition"
            >
              {isLast ? "Start Ordering" : "Next →"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}