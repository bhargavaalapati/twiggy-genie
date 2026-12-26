"use client";

import { useState } from "react";
import { apiFetch, UserProfile } from "@/lib/api";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS: UserProfile["diet"][] = ["veg", "jain", "eggetarian", "nonveg"];
const COMMON_ALLERGENS = ["peanut", "tree_nut", "dairy", "gluten", "shellfish", "egg", "soy"];

interface Props {
  onAuthSuccess: (token: string, user: UserProfile) => void;
}

export default function AuthView({ onAuthSuccess }: Props) {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("Twiggy Foodie");
  const [city, setCity] = useState("Bengaluru");
  const [address, setAddress] = useState("Indiranagar, Bengaluru");
  const [diet, setDiet] = useState<UserProfile["diet"]>("veg");
  const [allergens, setAllergens] = useState<string[]>(["peanut"]);
  const [budgetInput, setBudgetInput] = useState("500");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const endpoint = mode === "login" ? "/api/auth/login" : "/api/auth/signup";
      const body =
        mode === "login"
          ? { email, password }
          : { email, password, name, city, address, diet, allergens, default_budget: Math.min(50000, Math.max(50, parseInt(budgetInput, 10) || 500)) };

      const res = await apiFetch<{ token: string; user: UserProfile }>(endpoint, {
        method: "POST",
        body: JSON.stringify(body),
      });
      onAuthSuccess(res.token, res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  const loginDemo = async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await apiFetch<{ token: string; user: UserProfile }>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: "demo@twiggy.app", password: "demo1234" }),
      });
      onAuthSuccess(res.token, res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo login failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl">
        <div className="mb-6">
          <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-orange-500/15 text-orange-400 text-xs font-semibold mb-3">
            MCP-Powered Food Ordering Agent
          </div>
          <h1 className="text-2xl font-bold tracking-tight">Twiggy Genie</h1>
          <p className="text-sm text-slate-400 mt-1">
            Order safely with code-enforced diet, allergen &amp; confirmation guardrails.
          </p>
        </div>

        <div className="grid grid-cols-2 gap-1 bg-slate-800 p-1 rounded-lg mb-5 text-sm">
          <button
            type="button"
            onClick={() => setMode("login")}
            className={`py-1.5 rounded-md font-medium transition ${
              mode === "login" ? "bg-orange-500 text-white" : "text-slate-300 hover:text-white"
            }`}
          >
            Log In
          </button>
          <button
            type="button"
            onClick={() => setMode("signup")}
            className={`py-1.5 rounded-md font-medium transition ${
              mode === "signup" ? "bg-orange-500 text-white" : "text-slate-300 hover:text-white"
            }`}
          >
            Sign Up
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3.5 text-sm">
          {mode === "signup" && (
            <div>
              <label className="block text-slate-300 mb-1">Name</label>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2"
              />
            </div>
          )}

          <div>
            <label className="block text-slate-300 mb-1">Email</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              placeholder="you@example.com"
              className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2"
            />
          </div>

          <div>
            <label className="block text-slate-300 mb-1">Password</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={6}
              placeholder="Min 6 characters"
              className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2"
            />
          </div>

          {mode === "signup" && (
            <>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-300 mb-1">City</label>
                  <select
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2"
                  >
                    {CITIES.map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-slate-300 mb-1">Diet</label>
                  <select
                    value={diet}
                    onChange={(e) => setDiet(e.target.value as UserProfile["diet"])}
                    className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2"
                  >
                    {DIETS.map((d) => (
                      <option key={d} value={d}>{d}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-300 mb-1">Address</label>
                  <input
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block text-slate-300 mb-1">Budget (₹)</label>
                  <input
                      type="text"
                      inputMode="numeric"
                      value={budgetInput}
                      onChange={(e) => setBudgetInput(e.target.value.replace(/\D/g, ""))}
                      placeholder="500"
                      className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2"
                    />
                </div>
              </div>

              <div>
                <label className="block text-slate-300 mb-1.5">Allergens (hard-blocked in code)</label>
                <div className="flex flex-wrap gap-1.5">
                  {COMMON_ALLERGENS.map((a) => (
                    <button
                      key={a}
                      type="button"
                      onClick={() => toggleAllergen(a)}
                      className={`px-2.5 py-1 rounded-full text-xs border transition ${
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
            </>
          )}

          {error && (
            <div className="p-2.5 rounded-lg bg-red-500/15 border border-red-500/40 text-red-300 text-xs">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full bg-orange-500 hover:bg-orange-600 disabled:opacity-50 text-white font-semibold py-2.5 rounded-lg transition"
          >
            {loading ? "Please wait..." : mode === "login" ? "Log In" : "Create Account"}
          </button>
        </form>

        <div className="mt-4 pt-4 border-t border-slate-800">
          <button
            type="button"
            onClick={loginDemo}
            disabled={loading}
            className="w-full bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium py-2 rounded-lg transition"
          >
            Quick Demo Login (demo@twiggy.app · Veg · No Peanuts · Bengaluru)
          </button>
        </div>
      </div>
    </div>
  );
}