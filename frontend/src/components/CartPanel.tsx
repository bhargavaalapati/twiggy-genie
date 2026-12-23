"use client";

import { CartState } from "@/lib/api";

interface Props {
  cart: CartState | null;
  onClearCart: () => void;
  onQuickPrompt: (text: string) => void;
}

export default function CartPanel({ cart, onClearCart, onQuickPrompt }: Props) {
  const items = cart?.items || [];

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-white">Live Cart</h2>
        {items.length > 0 && (
          <button
            type="button"
            onClick={onClearCart}
            className="text-xs text-slate-400 hover:text-red-400 transition"
          >
            Clear
          </button>
        )}
      </div>

      {items.length === 0 ? (
        <p className="text-xs text-slate-500 py-4 text-center">
          Your cart is empty. Ask Genie to search and add dishes!
        </p>
      ) : (
        <>
          {cart?.restaurant && (
            <div className="text-xs text-slate-300 bg-slate-950 px-2.5 py-1.5 rounded-lg flex items-center justify-between">
              <span className="font-medium">{cart.restaurant.name}</span>
              <span className="text-slate-400">ETA ~{cart.eta_minutes} min</span>
            </div>
          )}

          <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
            {items.map((item) => (
              <div
                key={item.dish_id}
                className="flex items-start justify-between text-xs border-b border-slate-800 pb-2"
              >
                <div>
                  <div className="font-medium text-slate-100">
                    {item.quantity}x {item.name}
                  </div>
                  <div className="text-slate-400 text-[11px]">
                    {item.dish_id} · {item.veg_type}
                    {item.jain_friendly ? " · Jain" : ""} · Spice {item.spice_level}/5
                  </div>
                </div>
                <span className="font-semibold text-slate-200">₹{item.line_total}</span>
              </div>
            ))}
          </div>

          <div className="pt-1 space-y-1.5 text-xs">
            <div className="flex justify-between font-semibold text-sm text-white">
              <span>Total</span>
              <span>₹{cart?.total_amount}</span>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>Default Budget</span>
              <span>₹{cart?.default_budget}</span>
            </div>

            {cart?.over_budget && (
              <div className="p-2 rounded-lg bg-amber-500/15 border border-amber-500/40 text-amber-300">
                Over your ₹{cart.default_budget} budget.
              </div>
            )}

            {cart?.requires_high_value_confirm && (
              <div className="p-2 rounded-lg bg-red-500/15 border border-red-500/40 text-red-300 font-medium">
                High-Value Gate: Order exceeds ₹{cart.high_value_threshold}. Explicit re-confirmation required.
              </div>
            )}

            <button
              type="button"
              onClick={() => onQuickPrompt("Preview my order")}
              className="w-full mt-1 py-2 rounded-lg bg-orange-500/20 hover:bg-orange-500/30 text-orange-300 font-medium transition"
            >
              Ask Genie to Preview Order
            </button>
          </div>
        </>
      )}
    </div>
  );
}