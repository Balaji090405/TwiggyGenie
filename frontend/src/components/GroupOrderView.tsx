"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Copy,
  Link2,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react";
import { DietMark } from "@/components/BrandLogo";
import { FoodImage } from "@/components/FoodImage";
import { twiggyApi } from "@/lib/api";
import { resolveDishImage } from "@/lib/foodImages";
import type {
  Dish,
  GroupOrder,
  GroupOrderPreview,
  Order,
  Restaurant,
  User,
} from "@/lib/types";

interface GroupOrderViewProps {
  user: User;
  initialShareToken?: string | null;
  onOrderPlaced: (order: Order) => Promise<void>;
  onToast: (message: string, tone?: "success" | "error") => void;
}

export function GroupOrderView({
  user,
  initialShareToken,
  onOrderPlaced,
  onToast,
}: GroupOrderViewProps) {
  const [groups, setGroups] = useState<GroupOrder[]>([]);
  const [active, setActive] = useState<GroupOrder | null>(null);
  const [title, setTitle] = useState(`${user.name.split(" ")[0]}'s Group Feast`);
  const [joinToken, setJoinToken] = useState(initialShareToken || "");
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [selectedRestId, setSelectedRestId] = useState<string>("");
  const [menuDishes, setMenuDishes] = useState<Dish[]>([]);
  const [preview, setPreview] = useState<GroupOrderPreview | null>(null);
  const [highValueAck, setHighValueAck] = useState(false);
  const [busy, setBusy] = useState(false);

  const loadGroups = async () => {
    try {
      const list = await twiggyApi.listGroups();
      setGroups(list);
      if (!active && list.length > 0) setActive(list[0]);
    } catch {
      // Ignore initial empty error.
    }
  };

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      twiggyApi.listGroups(),
      twiggyApi.searchRestaurants({ city: user.profile.city, open_only: true, limit: 30 }),
    ])
      .then(([list, rests]) => {
        if (cancelled) return;
        setGroups(list);
        setRestaurants(rests.items);
        if (rests.items[0]) setSelectedRestId(rests.items[0].external_id || String(rests.items[0].id));
        if (list.length > 0) setActive(list[0]);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [user.profile.city]);

  useEffect(() => {
    const targetRest =
      active?.restaurant_external_id ||
      active?.restaurant_id ||
      selectedRestId;
    if (!targetRest) return;
    let cancelled = false;
    twiggyApi
      .getMenu(targetRest)
      .then((res) => {
        if (!cancelled) setMenuDishes(res.items.slice(0, 12));
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [active?.restaurant_external_id, active?.restaurant_id, selectedRestId]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setPreview(null);
    try {
      const g = await twiggyApi.createGroup(title, selectedRestId || null);
      setActive(g);
      await loadGroups();
      onToast("Group order created! Share the token with friends.");
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Could not create group.", "error");
    } finally {
      setBusy(false);
    }
  };

  const handleJoin = async (e: React.FormEvent) => {
    e.preventDefault();
    const tok = joinToken.trim();
    if (!tok) return;
    setBusy(true);
    setPreview(null);
    try {
      const g = await twiggyApi.joinGroup(tok);
      setActive(g);
      setJoinToken("");
      await loadGroups();
      onToast(`Joined "${g.title}"!`);
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Could not join group.", "error");
    } finally {
      setBusy(false);
    }
  };

  const handleCopyShare = async (g: GroupOrder) => {
    const url = `${window.location.origin}${g.share_path}`;
    try {
      await navigator.clipboard.writeText(url);
      onToast("Share link copied to clipboard!");
    } catch {
      onToast(`Share token: ${g.share_token}`);
    }
  };

  const handleAddItem = async (dish: Dish) => {
    if (!active) return;
    setBusy(true);
    setPreview(null);
    try {
      const g = await twiggyApi.addGroupItem(
        active.share_token,
        dish.external_id || dish.id,
        1,
      );
      setActive(g);
      await loadGroups();
      onToast(`Added ${dish.name} under ${user.name}`);
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Could not add item.", "error");
    } finally {
      setBusy(false);
    }
  };

  const handleRemoveItem = async (itemId: number) => {
    if (!active) return;
    setBusy(true);
    setPreview(null);
    try {
      const g = await twiggyApi.removeGroupItem(active.share_token, itemId);
      setActive(g);
      await loadGroups();
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Could not remove item.", "error");
    } finally {
      setBusy(false);
    }
  };

  const handlePreview = async () => {
    if (!active) return;
    setBusy(true);
    setHighValueAck(false);
    try {
      setPreview(await twiggyApi.previewGroup(active.share_token));
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Preview failed.", "error");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirm = async () => {
    if (!active || !preview) return;
    if (preview.high_value_confirmation_required && !highValueAck) {
      onToast("Please approve orders exceeding ₹2,000.", "error");
      return;
    }
    setBusy(true);
    try {
      const order = await twiggyApi.confirmGroup(
        active.share_token,
        preview.confirmation_id,
      );
      setPreview(null);
      await loadGroups();
      setActive(await twiggyApi.getGroup(active.share_token));
      await onOrderPlaced(order);
      onToast(`Group order #${order.id} placed!`);
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Confirmation failed.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-extrabold tracking-tight">Group Ordering</h2>
          <p className="text-xs text-muted">
            Create a shared cart with a secure expiring link. Every participant&apos;s
            diet and allergen rules are verified server-side.
          </p>
        </div>
        <button
          type="button"
          onClick={loadGroups}
          className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-4 py-2 text-xs font-semibold hover:border-brand hover:text-brand"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {/* Create & Join Forms */}
      <div className="grid gap-4 md:grid-cols-2">
        <form
          onSubmit={handleCreate}
          className="space-y-3 rounded-3xl border border-border bg-surface p-5 shadow-sm"
        >
          <div className="flex items-center gap-2">
            <Users className="h-5 w-5 text-brand" />
            <h3 className="text-base font-bold">Start a Group Order</h3>
          </div>
          <input
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g. Friday Team Lunch"
            className="w-full rounded-xl border border-border bg-background px-3.5 py-2 text-sm outline-none focus:border-brand"
          />
          <select
            value={selectedRestId}
            onChange={(e) => setSelectedRestId(e.target.value)}
            className="w-full rounded-xl border border-border bg-background px-3.5 py-2 text-sm outline-none focus:border-brand"
          >
            <option value="">Choose restaurant when adding first dish</option>
            {restaurants.map((r) => (
              <option key={r.id} value={r.external_id || r.id}>
                {r.name} ({r.cuisine} · {r.city})
              </option>
            ))}
          </select>
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-xl bg-brand py-2.5 text-sm font-bold text-white transition hover:bg-brand-hover disabled:opacity-50"
          >
            Create Share Link
          </button>
        </form>

        <form
          onSubmit={handleJoin}
          className="space-y-3 rounded-3xl border border-border bg-surface p-5 shadow-sm"
        >
          <div className="flex items-center gap-2">
            <UserPlus className="h-5 w-5 text-emerald-600" />
            <h3 className="text-base font-bold">Join a Friend&apos;s Group</h3>
          </div>
          <p className="text-xs text-muted">
            Paste the share token from your friend&apos;s group link. Your{" "}
            <strong className="capitalize">{user.profile.diet}</strong> diet and allergen
            settings will be attached automatically.
          </p>
          <input
            required
            value={joinToken}
            onChange={(e) => setJoinToken(e.target.value)}
            placeholder="Paste group share token…"
            className="w-full rounded-xl border border-border bg-background px-3.5 py-2 font-mono text-sm outline-none focus:border-brand"
          />
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-xl bg-zinc-900 py-2.5 text-sm font-bold text-white transition hover:bg-zinc-800 disabled:opacity-50"
          >
            Join Group Order
          </button>
        </form>
      </div>

      {/* Group Selector + Active Group */}
      {groups.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {groups.map((g) => (
            <button
              key={g.share_token}
              type="button"
              onClick={() => {
                setActive(g);
                setPreview(null);
              }}
              className={`rounded-full border px-4 py-1.5 text-xs font-semibold transition ${
                active?.share_token === g.share_token
                  ? "border-brand bg-brand text-white"
                  : "border-border bg-surface text-muted hover:text-foreground"
              }`}
            >
              {g.title} · {g.status} ({g.items.length})
            </button>
          ))}
        </div>
      )}

      {active && (
        <div className="grid gap-5 lg:grid-cols-3">
          <div className="space-y-4 lg:col-span-2">
            <div className="rounded-3xl border border-border bg-surface p-5 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
                <div>
                  <h3 className="text-lg font-bold">{active.title}</h3>
                  <p className="text-xs text-muted">
                    {active.restaurant_name || "Any open restaurant"} · Status:{" "}
                    <strong className="text-brand">{active.status}</strong>
                    {active.order_id ? ` · Order #${active.order_id}` : ""}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => handleCopyShare(active)}
                  className="inline-flex items-center gap-1.5 rounded-full border border-border bg-background px-3.5 py-1.5 text-xs font-semibold hover:border-brand hover:text-brand"
                >
                  <Link2 className="h-3.5 w-3.5" />
                  Copy Share Link
                  <Copy className="h-3 w-3 opacity-60" />
                </button>
              </div>

              {/* Participants */}
              <div className="mt-3 flex flex-wrap gap-2">
                {active.participants.map((p) => (
                  <span
                    key={p.id}
                    className="inline-flex items-center gap-1.5 rounded-full bg-surface-muted px-3 py-1 text-xs font-medium"
                  >
                    <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                    <strong>{p.display_name}</strong>
                    {p.is_owner && <span className="text-[10px] text-brand">(owner)</span>}
                    <span className="text-muted">· {p.diet}</span>
                    {p.allergens.length > 0 && (
                      <span className="text-amber-700">· no {p.allergens.join(", ")}</span>
                    )}
                  </span>
                ))}
              </div>

              {active.warnings.length > 0 && (
                <div className="mt-3 space-y-1">
                  {active.warnings.map((w, i) => (
                    <p
                      key={i}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs text-amber-900"
                    >
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                      {w}
                    </p>
                  ))}
                </div>
              )}

              {/* Combined Cart Items */}
              <ul className="mt-4 divide-y divide-border">
                {active.items.length === 0 ? (
                  <li className="py-6 text-center text-xs text-muted">
                    No items added yet. Pick dishes below to start the shared cart.
                  </li>
                ) : (
                  active.items.map((it) => {
                    const img = resolveDishImage({
                      external_id: it.dish_external_id,
                      name: it.dish_name,
                    });
                    return (
                      <li key={it.id} className="flex items-center gap-3 py-3">
                        <div className="h-12 w-12 shrink-0 overflow-hidden rounded-xl bg-surface-muted">
                          <FoodImage
                            src={img.src}
                            alt={img.alt}
                            category={img.category}
                            compact
                            className="h-full w-full object-cover"
                          />
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1.5">
                            <DietMark isVeg={it.is_veg} />
                            <p className="truncate text-sm font-bold">{it.dish_name}</p>
                          </div>
                          <p className="text-xs text-muted">
                            Added by <strong>{it.participant_name}</strong> · {it.quantity}× ₹
                            {it.unit_price.toFixed(0)}
                          </p>
                        </div>
                        <span className="text-sm font-extrabold">₹{it.line_total.toFixed(0)}</span>
                        {it.can_remove && active.status !== "PLACED" && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleRemoveItem(it.id)}
                            aria-label={`Remove ${it.dish_name}`}
                            className="rounded-lg p-1.5 text-muted hover:bg-rose-50 hover:text-rose-600"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        )}
                      </li>
                    );
                  })
                )}
              </ul>
            </div>

            {/* Quick Dish Picker */}
            {active.status !== "PLACED" && menuDishes.length > 0 && (
              <div className="rounded-3xl border border-border bg-surface p-5 shadow-sm">
                <h4 className="mb-3 text-sm font-bold">Add dishes as {user.name}</h4>
                <div className="grid gap-3 sm:grid-cols-2">
                  {menuDishes.map((d) => {
                    const img = resolveDishImage({
                      external_id: d.external_id,
                      name: d.name,
                    });
                    return (
                      <div
                        key={d.id}
                        className="flex items-center gap-3 rounded-2xl border border-border bg-background p-2.5"
                      >
                        <div className="h-12 w-12 shrink-0 overflow-hidden rounded-xl bg-surface-muted">
                          <FoodImage
                            src={img.src}
                            alt={img.alt}
                            category={img.category}
                            compact
                            className="h-full w-full object-cover"
                          />
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-xs font-bold">{d.name}</p>
                          <p className="text-[11px] text-muted">₹{Math.round(d.price)}</p>
                        </div>
                        <button
                          type="button"
                          disabled={busy || !d.availability}
                          onClick={() => handleAddItem(d)}
                          className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-brand text-white hover:bg-brand-hover disabled:bg-zinc-300"
                        >
                          <Plus className="h-4 w-4" />
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>

          {/* Owner Summary & Confirmation Panel */}
          <div className="h-fit rounded-3xl border border-border bg-surface p-5 shadow-sm">
            <h3 className="text-base font-bold">Group Summary</h3>
            <div className="mt-3 space-y-1.5 text-sm">
              <div className="flex justify-between text-muted">
                <span>Subtotal</span>
                <span>₹{active.subtotal.toFixed(2)}</span>
              </div>
              <div className="flex justify-between text-muted">
                <span>Delivery fee</span>
                <span>₹{active.delivery_fee.toFixed(2)}</span>
              </div>
              <div className="flex justify-between border-t border-border pt-2 text-base font-extrabold">
                <span>Total</span>
                <span>₹{active.total.toFixed(2)}</span>
              </div>
            </div>

            {active.status === "PLACED" ? (
              <p className="mt-4 rounded-xl bg-emerald-50 p-3 text-xs font-semibold text-emerald-700">
                Group order placed as Order #{active.order_id}. Track it under Orders!
              </p>
            ) : !active.is_owner ? (
              <p className="mt-4 rounded-xl bg-surface-muted p-3 text-xs text-muted">
                Only the group owner can preview and place the final order.
              </p>
            ) : !preview ? (
              <button
                type="button"
                disabled={busy || active.items.length === 0}
                onClick={handlePreview}
                className="mt-4 w-full rounded-xl bg-brand py-2.5 text-sm font-bold text-white hover:bg-brand-hover disabled:opacity-50"
              >
                Preview Group Order
              </button>
            ) : (
              <div className="mt-4 space-y-3 rounded-2xl border-2 border-brand/40 bg-brand-soft/40 p-3.5">
                <p className="text-xs font-bold">
                  Verified total: ₹{preview.group.total.toFixed(2)}
                </p>
                {preview.high_value_confirmation_required && (
                  <label className="flex items-start gap-2 text-xs text-amber-900">
                    <input
                      type="checkbox"
                      checked={highValueAck}
                      onChange={(e) => setHighValueAck(e.target.checked)}
                    />
                    <span>Order exceeds ₹2,000. I explicitly approve placing it.</span>
                  </label>
                )}
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleConfirm}
                  className="w-full rounded-xl bg-brand py-2 text-xs font-bold text-white hover:bg-brand-hover"
                >
                  Confirm &amp; Place Group Order
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
