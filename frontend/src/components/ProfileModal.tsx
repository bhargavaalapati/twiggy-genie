"use client";

import { useState } from "react";
import { apiFetch, UserProfile } from "@/lib/api";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS: UserProfile["diet"][] = ["veg", "jain", "eggetarian", "nonveg"];
const ALLERGENS = ["peanut", "tree_nut", "dairy", "gluten", "shellfish", "egg", "soy"];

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
  const [budget, setBudget] = useState(user.default_budget);
  const [saving, setSaving] = useState(false);

  const toggleAllergen = (a: string) =>
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await apiFetch<{ user: UserProfile }>(
        "/api/auth/profile",
        {
          method: "PATCH",
          body: JSON.stringify({ city, address, diet, allergens, default_budget: budget }),
        },
        token
      );
      onSaved(res.user);
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/70 flex items-center justify-center p-4 z-50">
      <form
        onSubmit={save}
        className="w-full max-w-md bg-slate-900 border border-slate-700 rounded-2xl p-5 space-y-3.5 text-sm text-slate-100"
      >
        <div className="flex justify-between items-center">
          <h3 className="font-semibold text-base">Safety &amp; Delivery Profile</h3>
          <button type="button" onClick={onClose} className="text-slate-400 hover:text-white">✕</button>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs text-slate-400 mb-1">City</label>
            <select value={city} onChange={(e) => setCity(e.target.value)} className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-2">
              {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Diet</label>
            <select value={diet} onChange={(e) => setDiet(e.target.value as UserProfile["diet"])} className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-2">
              {DIETS.map((d) => <option key={d} value={d}>{d}</option>)}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Address</label>
            <input value={address} onChange={(e) => setAddress(e.target.value)} className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-2" />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Default Budget (₹)</label>
            <input type="number" min={50} value={budget} onChange={(e) => setBudget(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-2" />
          </div>
        </div>

        <div>
          <label className="block text-xs text-slate-400 mb-1.5">Restricted Allergens</label>
          <div className="flex flex-wrap gap-1.5">
            {ALLERGENS.map((a) => (
              <button
                key={a}
                type="button"
                onClick={() => toggleAllergen(a)}
                className={`px-2.5 py-1 rounded-full text-xs border ${
                  allergens.includes(a)
                    ? "bg-red-500/20 border-red-500 text-red-300"
                    : "bg-slate-950 border-slate-700 text-slate-400"
                }`}
              >
                {a}
              </button>
            ))}
          </div>
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <button type="button" onClick={onClose} className="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300">Cancel</button>
          <button type="submit" disabled={saving} className="px-4 py-1.5 rounded-lg bg-orange-500 text-white font-semibold">
            {saving ? "Saving..." : "Save Profile"}
          </button>
        </div>
      </form>
    </div>
  );
}