"use client";

import { useState } from "react";
import { ToolTraceItem } from "@/lib/api";

export default function ToolTraceCard({ trace }: { trace: ToolTraceItem[] }) {
  const [open, setOpen] = useState(false);
  if (!trace || trace.length === 0) return null;

  const blockedCount = trace.filter((t) => !t.ok).length;

  return (
    <div className="mb-2 rounded-xl border border-slate-800 bg-slate-950/70 text-xs overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="w-full flex items-center justify-between px-3 py-2 text-slate-300 hover:bg-slate-900 transition"
      >
        <span className="flex items-center gap-2 font-medium">
          <span className="text-orange-400">⚙</span>
          <span>
            {trace.length} MCP tool call{trace.length > 1 ? "s" : ""}
          </span>
          {blockedCount > 0 && (
            <span className="px-1.5 py-0.5 rounded bg-red-500/20 text-red-300 font-semibold">
              {blockedCount} guardrail blocked
            </span>
          )}
        </span>
        <span className="text-slate-500">{open ? "Hide" : "Inspect"}</span>
      </button>

      {open && (
        <div className="divide-y divide-slate-800 border-t border-slate-800">
          {trace.map((item, idx) => (
            <div key={idx} className="px-3 py-2 space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-mono font-semibold text-orange-300">{item.tool}()</span>
                <div className="flex items-center gap-2">
                  <span className="text-slate-500">{item.latency_ms}ms</span>
                  <span
                    className={`px-1.5 py-0.5 rounded font-semibold ${
                      item.ok
                        ? "bg-emerald-500/15 text-emerald-300"
                        : "bg-red-500/20 text-red-300"
                    }`}
                  >
                    {item.ok ? "OK" : item.error_code || "BLOCKED"}
                  </span>
                </div>
              </div>
              <div className="text-slate-300">{item.summary}</div>
              <pre className="text-[11px] text-slate-400 bg-slate-900 p-1.5 rounded overflow-x-auto">
                {JSON.stringify(item.args)}
              </pre>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}