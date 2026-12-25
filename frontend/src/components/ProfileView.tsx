"use client";

import { useEffect, useState } from "react";
import { Mail, MapPin, ShieldCheck, Sparkles, User as UserIcon, Wallet } from "lucide-react";
import { twiggyApi } from "@/lib/api";
import {
  ALLERGEN_OPTIONS,
  CITIES,
  type DietType,
  type PreferenceMemory,
  type User,
} from "@/lib/types";

interface ProfileViewProps {
  user: User;
  onUserUpdated: (user: User) => void;
  onToast: (message: string, tone?: "success" | "error") => void;
}

export function ProfileView({
  user,
  onUserUpdated,
  onToast,
}: ProfileViewProps) {
  const [name, setName] = useState(user.name);
  const [city, setCity] = useState(user.profile.city || "Chennai");
  const [address, setAddress] = useState(user.profile.address || "");
  const [diet, setDiet] = useState<DietType>(user.profile.diet);
  const [allergens, setAllergens] = useState<string[]>(user.profile.allergens);
  const [budget, setBudget] = useState(
    user.profile.default_budget !== null
      ? String(user.profile.default_budget)
      : "",
  );
  const [saving, setSaving] = useState(false);
  const [memory, setMemory] = useState<PreferenceMemory | null>(null);

  useEffect(() => {
    let cancelled = false;
    twiggyApi
      .getPreferenceMemory()
      .then((m) => {
        if (!cancelled) setMemory(m);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [user.id]);

  const toggleAllergen = (value: string) => {
    setAllergens((prev) =>
      prev.includes(value) ? prev.filter((a) => a !== value) : [...prev, value],
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const updated = await twiggyApi.updateProfile({
        name,
        city,
        address,
        diet,
        allergens,
        default_budget: budget ? Number(budget) : null,
      });
      onUserUpdated({ ...user, name: updated.name, profile: updated });
      onToast("Profile & dietary safety preferences saved.");
    } catch (err) {
      onToast(
        err instanceof Error ? err.message : "Failed to save profile.",
        "error",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <div className="flex items-center gap-4 rounded-3xl border border-border bg-surface p-6 shadow-sm">
        <span className="flex h-16 w-16 items-center justify-center rounded-2xl bg-brand text-2xl font-extrabold text-white shadow-sm">
          {user.name.slice(0, 1).toUpperCase()}
        </span>
        <div>
          <h2 className="text-xl font-extrabold">{user.name}</h2>
          <p className="inline-flex items-center gap-1.5 text-sm text-muted">
            <Mail className="h-3.5 w-3.5" />
            {user.email}
          </p>
          <p className="mt-1 inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
            <ShieldCheck className="h-3.5 w-3.5" />
            Server-enforced {diet} profile
          </p>
        </div>
      </div>

      <form
        onSubmit={handleSave}
        className="space-y-5 rounded-3xl border border-border bg-surface p-6 shadow-sm"
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="inline-flex items-center gap-1 text-xs font-semibold text-muted">
              <UserIcon className="h-3.5 w-3.5" />
              Full Name
            </label>
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm outline-none focus:border-brand"
            />
          </div>
          <div>
            <label className="inline-flex items-center gap-1 text-xs font-semibold text-muted">
              <MapPin className="h-3.5 w-3.5" />
              City
            </label>
            <select
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm outline-none focus:border-brand"
            >
              {CITIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-semibold text-muted">
              Dietary Preference
            </label>
            <select
              value={diet}
              onChange={(e) => setDiet(e.target.value as DietType)}
              className="mt-1.5 w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm outline-none focus:border-brand"
            >
              <option value="veg">Vegetarian</option>
              <option value="jain">Jain</option>
              <option value="eggetarian">Eggetarian</option>
              <option value="nonveg">Non-Vegetarian</option>
            </select>
          </div>
          <div>
            <label className="inline-flex items-center gap-1 text-xs font-semibold text-muted">
              <Wallet className="h-3.5 w-3.5" />
              Default Budget (₹)
            </label>
            <input
              type="number"
              min={0}
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm outline-none focus:border-brand"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-muted">
            Delivery Address
          </label>
          <input
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="Street, apartment, landmark…"
            className="mt-1.5 w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm outline-none focus:border-brand"
          />
        </div>

        <div>
          <span className="block text-xs font-semibold text-muted">
            Blocked Allergens (strictly enforced across cart, orders &amp; Genie)
          </span>
          <div className="mt-2 flex flex-wrap gap-2">
            {ALLERGEN_OPTIONS.map((opt) => {
              const active = allergens.includes(opt.value);
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => toggleAllergen(opt.value)}
                  className={`rounded-full border px-4 py-1.5 text-xs font-semibold transition ${
                    active
                      ? "border-brand bg-brand-soft text-brand shadow-xs"
                      : "border-border bg-background text-muted hover:text-foreground"
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>

        <button
          type="submit"
          disabled={saving}
          className="w-full rounded-2xl bg-brand py-3 text-sm font-bold text-white shadow-sm transition hover:bg-brand-hover disabled:opacity-60"
        >
          {saving ? "Saving changes…" : "Save preferences"}
        </button>
      </form>

      {memory && (
        <section className="space-y-3 rounded-3xl border border-border bg-surface p-6 shadow-sm">
          <div className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-brand" />
            <h3 className="text-base font-bold">Your Preference Memory</h3>
          </div>
          {memory.total_completed_or_active_orders === 0 ? (
            <p className="text-xs text-muted">
              No past orders yet. Once you order, Twiggy remembers your favourite
              restaurants, frequent dishes, spice level, and spend range.
            </p>
          ) : (
            <div className="grid gap-3 text-xs sm:grid-cols-2">
              <div className="rounded-2xl bg-background p-3">
                <p className="font-semibold text-muted">Favourite Restaurants</p>
                <ul className="mt-1.5 space-y-1">
                  {memory.favourite_restaurants.slice(0, 3).map((r, i) => (
                    <li key={i} className="font-bold text-foreground">
                      {r.restaurant_name} ({r.order_count}×)
                    </li>
                  ))}
                </ul>
              </div>
              <div className="rounded-2xl bg-background p-3">
                <p className="font-semibold text-muted">Frequent Dishes</p>
                <ul className="mt-1.5 space-y-1">
                  {memory.frequent_dishes.slice(0, 3).map((d, i) => (
                    <li key={i} className="font-bold text-foreground">
                      {d.dish_name} ({d.total_quantity}×)
                    </li>
                  ))}
                </ul>
              </div>
              {memory.preferred_spice_label && (
                <div className="rounded-2xl bg-background p-3">
                  <p className="font-semibold text-muted">Preferred Spice</p>
                  <p className="mt-1 text-sm font-extrabold text-brand">
                    {memory.preferred_spice_label} ({memory.preferred_spice_level}/5)
                  </p>
                </div>
              )}
              {memory.spending_range && (
                <div className="rounded-2xl bg-background p-3">
                  <p className="font-semibold text-muted">Typical Spend</p>
                  <p className="mt-1 text-sm font-extrabold text-foreground">
                    ₹{memory.spending_range.min.toFixed(0)} – ₹
                    {memory.spending_range.max.toFixed(0)} (avg ₹
                    {memory.spending_range.average.toFixed(0)})
                  </p>
                </div>
              )}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
