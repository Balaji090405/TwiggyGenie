"use client";

import { useState } from "react";
import {
  AlertTriangle,
  Clock,
  MapPin,
  Minus,
  Plus,
  ShieldCheck,
  ShoppingBag,
  Trash2,
} from "lucide-react";
import { DietMark } from "@/components/BrandLogo";
import { FoodImage } from "@/components/FoodImage";
import { twiggyApi } from "@/lib/api";
import { resolveDishImage } from "@/lib/foodImages";
import type { Cart, Order, OrderPreview, User } from "@/lib/types";

interface CartPanelProps {
  user: User;
  cart: Cart | null;
  onCartUpdated: (cart: Cart) => void;
  onOrderPlaced: (order: Order) => void;
  onExplore: () => void;
  onToast: (message: string, tone?: "success" | "error") => void;
}

export function CartPanel({
  user,
  cart,
  onCartUpdated,
  onOrderPlaced,
  onExplore,
  onToast,
}: CartPanelProps) {
  const [instructions, setInstructions] = useState("");
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [highValueAck, setHighValueAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const changeQty = async (itemId: number, quantity: number) => {
    setBusy(true);
    setError(null);
    setPreview(null);
    try {
      const next = await twiggyApi.updateCartItem(itemId, quantity);
      onCartUpdated(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update quantity.");
    } finally {
      setBusy(false);
    }
  };

  const handleClear = async () => {
    setBusy(true);
    setError(null);
    setPreview(null);
    try {
      onCartUpdated(await twiggyApi.clearCart());
      onToast("Cart cleared");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to clear cart.");
    } finally {
      setBusy(false);
    }
  };

  const handlePreview = async () => {
    setBusy(true);
    setError(null);
    setHighValueAck(false);
    try {
      setPreview(await twiggyApi.previewOrder(instructions));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirm = async () => {
    if (!preview) return;
    if (preview.high_value_confirmation_required && !highValueAck) {
      setError("Please explicitly approve orders exceeding ₹2,000.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const order = await twiggyApi.confirmOrder(preview.confirmation_id);
      setPreview(null);
      setInstructions("");
      onOrderPlaced(order);
      onCartUpdated(await twiggyApi.getCart());
      onToast(`Order #${order.id} placed successfully!`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Order confirmation failed.");
    } finally {
      setBusy(false);
    }
  };

  if (!cart || cart.items.length === 0) {
    return (
      <div className="mx-auto max-w-lg rounded-3xl border border-border bg-surface p-14 text-center shadow-sm">
        <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-3xl bg-brand-soft text-brand">
          <ShoppingBag className="h-8 w-8" />
        </div>
        <h2 className="mt-5 text-xl font-bold">Your cart is empty</h2>
        <p className="mt-2 text-sm text-muted">
          Explore 120 restaurants or ask Genie for personalized recommendations.
          Every price is calculated securely on the server.
        </p>
        <button
          type="button"
          onClick={onExplore}
          className="mt-6 rounded-full bg-brand px-6 py-2.5 text-sm font-bold text-white shadow-sm transition hover:bg-brand-hover"
        >
          Browse Restaurants
        </button>
      </div>
    );
  }

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      {/* Items List */}
      <div className="space-y-4 lg:col-span-2">
        <div className="rounded-3xl border border-border bg-surface p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-4">
            <div>
              <h2 className="text-xl font-bold">{cart.restaurant_name}</h2>
              {cart.estimated_eta_minutes !== null && (
                <p className="mt-0.5 inline-flex items-center gap-1.5 text-xs font-medium text-muted">
                  <Clock className="h-3.5 w-3.5 text-brand" />
                  Estimated delivery in {cart.estimated_eta_minutes} min
                  {cart.distance_km !== null ? ` · ${cart.distance_km} km` : ""}
                </p>
              )}
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={handleClear}
              className="inline-flex items-center gap-1 rounded-full border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-100"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear cart
            </button>
          </div>

          <ul className="divide-y divide-border">
            {cart.items.map((item) => {
              const itemImg = resolveDishImage({
                external_id: item.dish_external_id,
                name: item.dish_name,
              });
              return (
              <li
                key={item.id}
                className="flex flex-wrap items-center gap-4 py-4"
              >
                <div className="h-20 w-24 shrink-0 overflow-hidden rounded-xl bg-surface-muted">
                  <FoodImage
                    src={itemImg.src}
                    alt={itemImg.alt}
                    category={itemImg.category}
                    compact
                    className="h-full w-full object-cover"
                  />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <DietMark isVeg={item.is_veg} />
                    <p className="truncate text-sm font-bold text-foreground">
                      {item.dish_name}
                    </p>
                  </div>
                  <p className="mt-1 text-xs text-muted">
                    ₹{item.unit_price.toFixed(2)} each · {item.prep_time}m prep
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <div className="inline-flex items-center overflow-hidden rounded-xl border border-brand bg-brand-soft">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => changeQty(item.id, item.quantity - 1)}
                      className="px-2.5 py-1.5 text-brand hover:bg-brand hover:text-white"
                      aria-label={`Decrease quantity of ${item.dish_name}`}
                    >
                      <Minus className="h-3.5 w-3.5" />
                    </button>
                    <span className="min-w-[2rem] text-center text-xs font-extrabold text-brand">
                      {item.quantity}
                    </span>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => changeQty(item.id, item.quantity + 1)}
                      className="px-2.5 py-1.5 text-brand hover:bg-brand hover:text-white"
                      aria-label={`Increase quantity of ${item.dish_name}`}
                    >
                      <Plus className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <span className="w-20 text-right text-sm font-extrabold">
                    ₹{item.line_total.toFixed(2)}
                  </span>
                </div>
              </li>
              );
            })}
          </ul>
        </div>

        <div className="rounded-3xl border border-border bg-surface p-5 shadow-sm">
          <div className="flex items-start gap-3">
            <MapPin className="mt-0.5 h-5 w-5 shrink-0 text-brand" />
            <div className="flex-1">
              <p className="text-sm font-bold">Delivery details</p>
              <p className="text-xs text-muted">
                {user.profile.address || `Default city location (${user.profile.city})`}
              </p>
              <input
                value={instructions}
                onChange={(e) => {
                  setInstructions(e.target.value);
                  setPreview(null);
                }}
                placeholder="Add delivery instructions (e.g. Ring bell once, leave at gate)…"
                className="mt-3 w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm outline-none focus:border-brand"
              />
            </div>
          </div>
        </div>
      </div>

      {/* Order Summary Sidebar */}
      <div>
        <div className="sticky top-24 rounded-3xl border border-border bg-surface p-6 shadow-sm">
          <h3 className="text-lg font-bold">Order Summary</h3>
          <div className="mt-4 space-y-2 text-sm">
            <div className="flex justify-between text-muted">
              <span>Item subtotal</span>
              <span className="font-medium text-foreground">
                ₹{cart.subtotal.toFixed(2)}
              </span>
            </div>
            <div className="flex justify-between text-muted">
              <span>Delivery fee</span>
              <span className="font-medium text-foreground">
                ₹{cart.delivery_fee.toFixed(2)}
              </span>
            </div>
            <div className="flex justify-between border-t border-border pt-3 text-base font-extrabold">
              <span>Grand total</span>
              <span>₹{cart.total.toFixed(2)}</span>
            </div>
          </div>

          <p className="mt-3 inline-flex items-center gap-1.5 text-[11px] text-muted">
            <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-600" />
            Prices and allergy rules re-verified atomically at checkout.
          </p>

          {error && (
            <p className="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
              {error}
            </p>
          )}

          {!preview ? (
            <button
              type="button"
              disabled={busy}
              onClick={handlePreview}
              className="mt-5 w-full rounded-2xl bg-brand py-3 text-sm font-bold text-white shadow-sm transition hover:bg-brand-hover disabled:opacity-50"
            >
              {busy ? "Validating…" : "Review Order"}
            </button>
          ) : (
            <div className="mt-5 space-y-3 rounded-2xl border-2 border-brand/40 bg-brand-soft/40 p-4">
              <p className="text-sm font-bold">Ready to confirm</p>
              <p className="text-xs text-muted">
                Verified total: <strong>₹{preview.total.toFixed(2)}</strong>
                {preview.delivery_eta_minutes !== null
                  ? ` · ETA ${preview.delivery_eta_minutes} min`
                  : ""}
              </p>

              {preview.high_value_confirmation_required && (
                <label className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 p-2.5 text-xs text-amber-900">
                  <input
                    type="checkbox"
                    checked={highValueAck}
                    onChange={(e) => setHighValueAck(e.target.checked)}
                    className="mt-0.5"
                  />
                  <span className="inline-flex items-start gap-1">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                    Order exceeds ₹2,000. I explicitly approve placing it.
                  </span>
                </label>
              )}

              <button
                type="button"
                disabled={busy}
                onClick={handleConfirm}
                className="w-full rounded-xl bg-brand py-2.5 text-sm font-bold text-white transition hover:bg-brand-hover disabled:opacity-50"
              >
                {busy ? "Placing order…" : "Confirm & Place Order"}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => setPreview(null)}
                className="w-full rounded-xl border border-border bg-surface py-2 text-xs font-semibold text-muted hover:text-foreground"
              >
                Edit Cart
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
