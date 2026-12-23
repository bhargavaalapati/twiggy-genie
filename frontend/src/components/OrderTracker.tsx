"use client";

import { useEffect, useState } from "react";
import { OrderState, streamSSE } from "@/lib/api";

const STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

interface Props {
  token: string;
  order: OrderState | null;
  onOrderUpdated: (updated: OrderState) => void;
  onCancelOrder: (orderId: string) => void;
}

export default function OrderTracker({ token, order, onOrderUpdated, onCancelOrder }: Props) {
  const [liveConnected, setLiveConnected] = useState(false);

  useEffect(() => {
    if (!order || order.status === "DELIVERED" || order.status === "CANCELLED") {
      setLiveConnected(false);
      return;
    }

    const controller = new AbortController();
    setLiveConnected(true);

    streamSSE(
      `/api/orders/${order.order_id}/stream`,
      { method: "GET", token, signal: controller.signal },
      (_event, data) => {
        if (data && typeof data === "object" && "order_id" in (data as Record<string, unknown>)) {
          onOrderUpdated(data as OrderState);
        }
      }
    )
      .catch(() => {})
      .finally(() => setLiveConnected(false));

    return () => controller.abort();
  }, [order?.order_id, token]);

  if (!order) {
    return (
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 text-xs text-slate-500">
        <h2 className="text-sm font-semibold text-white mb-2">Live Order Tracking</h2>
        No active order yet. Confirm an order in chat to watch live status transitions here.
      </div>
    );
  }

  const currentIdx = STAGES.indexOf(order.status);

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3 text-xs">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold text-white">Live Order</h2>
          <p className="text-slate-400">
            {order.restaurant_name} · ₹{order.total_amount} · ETA {order.eta_minutes}m
          </p>
        </div>
        <span
          className={`px-2 py-0.5 rounded-full font-semibold ${
            order.status === "CANCELLED"
              ? "bg-red-500/20 text-red-300"
              : order.status === "DELIVERED"
              ? "bg-emerald-500/20 text-emerald-300"
              : "bg-orange-500/20 text-orange-300"
          }`}
        >
          {liveConnected ? "● " : ""}
          {order.status}
        </span>
      </div>

      {order.status !== "CANCELLED" && (
        <div className="space-y-1.5">
          {STAGES.map((stage, idx) => {
            const done = idx <= currentIdx;
            return (
              <div key={stage} className="flex items-center gap-2">
                <span
                  className={`w-2.5 h-2.5 rounded-full ${
                    done ? "bg-emerald-400" : "bg-slate-700"
                  }`}
                />
                <span className={done ? "text-slate-100 font-medium" : "text-slate-500"}>
                  {stage.replaceAll("_", " ")}
                </span>
              </div>
            );
          })}
        </div>
      )}

      {order.can_cancel && (
        <button
          type="button"
          onClick={() => onCancelOrder(order.order_id)}
          className="w-full py-1.5 rounded-lg border border-red-500/40 text-red-300 hover:bg-red-500/15 transition font-medium"
        >
          Cancel Order
        </button>
      )}
    </div>
  );
}