"use client";

import { useState } from "react";
import { apiFetch, UserProfile } from "@/lib/api";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS: UserProfile["diet"][] = ["veg", "jain", "eggetarian", "nonveg"];
const ALLERGENS = ["peanut", "tree_nut", "dairy", "gluten", "shellfish", "egg", "soy"];
const BUDGET_PRESETS = [300, 500, 1000, 2500];

interface Props {
  token: string;
  user: UserProfile;
  onClose: () => void;
  onSaved: (user: UserProfile) => void;
}

export default function ProfileModal({ token, user, onClose, onSaved }: Props) {
  const [city, setCity] = useState(user.city);
  const [address, setAddress] = useState(user.address);
  const [diet, setDiet] = useState<UserProfile["diet"]>(user.diet);
  const [allergens, setAllergens] = useState<string[]>(user.allergens || []);
  const [budgetInput, setBudgetInput] = useState(String(user.default_budget));
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const toggleAllergen = (a: string) =>
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    const parsed = parseInt(budgetInput, 10);
    if (isNaN(parsed) || parsed < 50 || parsed > 50000) {
      setError("Enter a budget between ₹50 and ₹50,000.");
      return;
    }

    setError(null);
    setSaving(true);
    try {
      const res = await apiFetch<{ user: UserProfile }>(
        "/api/auth/profile",
        {
          method: "PATCH",
          body: JSON.stringify({
            city,
            address,
            diet,
            allergens,
            default_budget: parsed,
          }),
        },
        token
      );
      onSaved(res.user);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4 z-50">
      <form
        onSubmit={save}
        className="w-full max-w-md bg-zinc-900 border border-zinc-800 rounded-2xl p-5 space-y-4 text-sm text-zinc-100 shadow-2xl"
      >
        <div className="flex justify-between items-center">
          <div>
            <h3 className="font-semibold text-base">Safety &amp; Delivery Profile</h3>
            <p className="text-xs text-zinc-400">Enforced deterministically in backend code.</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-8 h-8 rounded-lg hover:bg-zinc-800 text-zinc-400 hover:text-white flex items-center justify-center"
          >
            ✕
          </button>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs text-zinc-400 mb-1">City</label>
            <select
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 focus:outline-none focus:border-orange-500"
            >
              {CITIES.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs text-zinc-400 mb-1">Diet</label>
            <select
              value={diet}
              onChange={(e) => setDiet(e.target.value as UserProfile["diet"])}
              className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 focus:outline-none focus:border-orange-500"
            >
              {DIETS.map((d) => (
                <option key={d} value={d}>{d}</option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label className="block text-xs text-zinc-400 mb-1">Delivery Address</label>
          <input
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            required
            className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 focus:outline-none focus:border-orange-500"
          />
        </div>

        <div>
          <label className="block text-xs text-zinc-400 mb-1">Default Budget (₹)</label>
          <div className="relative">
            <span className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500">₹</span>
            <input
              type="text"
              inputMode="numeric"
              value={budgetInput}
              onChange={(e) => setBudgetInput(e.target.value.replace(/\D/g, ""))}
              placeholder="500"
              className="w-full bg-zinc-950 border border-zinc-800 rounded-xl pl-7 pr-3 py-2 focus:outline-none focus:border-orange-500"
            />
          </div>
          <div className="flex gap-1.5 mt-2">
            {BUDGET_PRESETS.map((amt) => (
              <button
                key={amt}
                type="button"
                onClick={() => setBudgetInput(String(amt))}
                className={`px-2.5 py-1 rounded-lg text-xs border transition ${
                  budgetInput === String(amt)
                    ? "bg-orange-500/20 border-orange-500 text-orange-300"
                    : "bg-zinc-950 border-zinc-800 text-zinc-400 hover:text-zinc-200"
                }`}
              >
                ₹{amt}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="block text-xs text-zinc-400 mb-1.5">Restricted Allergens</label>
          <div className="flex flex-wrap gap-1.5">
            {ALLERGENS.map((a) => (
              <button
                key={a}
                type="button"
                onClick={() => toggleAllergen(a)}
                className={`px-2.5 py-1 rounded-full text-xs border transition ${
                  allergens.includes(a)
                    ? "bg-red-500/20 border-red-500 text-red-300"
                    : "bg-zinc-950 border-zinc-800 text-zinc-400 hover:text-zinc-200"
                }`}
              >
                {a}
              </button>
            ))}
          </div>
        </div>

        {error && (
          <div className="p-2.5 rounded-xl bg-red-500/15 border border-red-500/40 text-red-300 text-xs">
            {error}
          </div>
        )}

        <div className="flex justify-end gap-2 pt-2 border-t border-zinc-800">
          <button
            type="button"
            onClick={onClose}
            className="px-3.5 py-2 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-300 transition"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="px-4 py-2 rounded-xl bg-orange-500 hover:bg-orange-600 disabled:opacity-50 text-white font-semibold transition"
          >
            {saving ? "Saving..." : "Save Profile"}
          </button>
        </div>
      </form>
    </div>
  );
}