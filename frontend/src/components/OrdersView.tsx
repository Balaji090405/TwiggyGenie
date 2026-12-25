"use client";

import { useEffect, useState } from "react";
import {
  Bike,
  CheckCircle2,
  ChefHat,
  Clock,
  PackageCheck,
  Radio,
  Receipt,
  RefreshCw,
  XCircle,
} from "lucide-react";
import { FoodImage } from "@/components/FoodImage";
import { twiggyApi } from "@/lib/api";
import { resolveDishImage, resolveRestaurantImage } from "@/lib/foodImages";
import type { Order } from "@/lib/types";

const LIFECYCLE_STEPS = [
  { key: "PLACED", label: "Placed", Icon: Receipt },
  { key: "ACCEPTED", label: "Accepted", Icon: CheckCircle2 },
  { key: "PREPARING", label: "Preparing", Icon: ChefHat },
  { key: "OUT_FOR_DELIVERY", label: "On the way", Icon: Bike },
  { key: "DELIVERED", label: "Delivered", Icon: PackageCheck },
] as const;

interface OrdersViewProps {
  orders: Order[];
  onRefresh: () => Promise<void>;
  onToast: (message: string, tone?: "success" | "error") => void;
}

export function OrdersView({ orders, onRefresh, onToast }: OrdersViewProps) {
  const [busyId, setBusyId] = useState<number | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [liveUpdates, setLiveUpdates] = useState<
    Record<number, { status: string; status_updated_at: string }>
  >({});

  // G3: Subscribe to real SSE status stream for active orders.
  useEffect(() => {
    const active = orders.find(
      (o) => o.status !== "DELIVERED" && o.status !== "CANCELLED",
    );
    if (!active) return;
    const orderId = active.id || active.order_id || 0;
    if (!orderId) return;
    const ctrl = new AbortController();
    twiggyApi
      .streamOrder(
        orderId,
        (ev) => {
          setLiveUpdates((prev) => ({
            ...prev,
            [ev.order_id]: {
              status: ev.status,
              status_updated_at: ev.status_updated_at,
            },
          }));
          if (ev.status !== active.status) {
            onRefresh().catch(() => {});
          }
        },
        ctrl.signal,
      )
      .catch(() => {});
    return () => ctrl.abort();
  }, [orders, onRefresh]);

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      await onRefresh();
    } finally {
      setRefreshing(false);
    }
  };

  const handleCancel = async (orderId: number) => {
    setBusyId(orderId);
    try {
      await twiggyApi.cancelOrder(orderId);
      await onRefresh();
      onToast(`Order #${orderId} cancelled.`);
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Could not cancel order.", "error");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-extrabold tracking-tight">
            Orders &amp; Tracking
          </h2>
          <p className="text-xs text-muted">
            Real-time status synced from the Twiggy Commerce API.
          </p>
        </div>
        <button
          type="button"
          onClick={handleRefresh}
          className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-4 py-2 text-xs font-semibold shadow-xs transition hover:border-brand hover:text-brand"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {orders.length === 0 ? (
        <div className="rounded-3xl border border-border bg-surface p-14 text-center shadow-sm">
          <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-3xl bg-brand-soft text-brand">
            <Receipt className="h-8 w-8" />
          </div>
          <h3 className="mt-4 text-lg font-bold">No orders yet</h3>
          <p className="mt-1 text-sm text-muted">
            Confirm a cart preview to place your first order and track delivery live.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {orders.map((order) => {
            const orderId = order.id || order.order_id || 0;
            const restName =
              order.restaurant_name_snapshot || order.restaurant_name || "Restaurant";
            const live = liveUpdates[orderId];
            const effectiveStatus = live?.status || order.status;
            const currentIdx = LIFECYCLE_STEPS.findIndex(
              (s) => s.key === effectiveStatus,
            );
            const cancellable =
              effectiveStatus === "PLACED" || effectiveStatus === "ACCEPTED";
            const cover = resolveRestaurantImage({
              external_id: order.restaurant_external_id,
              id: order.restaurant_id,
              name: restName,
            });

            return (
              <article
                key={orderId}
                className="overflow-hidden rounded-3xl border border-border bg-surface p-5 shadow-sm"
              >
                <div className="flex flex-wrap items-center gap-4">
                  <div className="h-16 w-20 shrink-0 overflow-hidden rounded-2xl bg-surface-muted">
                    <FoodImage
                      src={cover.src}
                      alt={cover.alt}
                      compact
                      className="h-full w-full object-cover"
                    />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-bold text-foreground">
                        {restName}
                      </h3>
                      <span className="rounded-md bg-surface-muted px-2 py-0.5 font-mono text-[11px] font-semibold text-muted">
                        #{orderId}
                      </span>
                    </div>
                    <p className="mt-0.5 inline-flex items-center gap-2 text-xs text-muted">
                      <span>{new Date(order.created_at).toLocaleString()}</span>
                      {order.estimated_eta_minutes !== null && (
                        <span className="inline-flex items-center gap-1 font-medium text-foreground">
                          <Clock className="h-3 w-3 text-brand" />
                          ETA {order.estimated_eta_minutes} min
                        </span>
                      )}
                    </p>
                  </div>

                  <div className="flex items-center gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-bold ${
                        order.status === "CANCELLED"
                          ? "bg-zinc-100 text-zinc-600"
                          : order.status === "DELIVERED"
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-brand-soft text-brand"
                      }`}
                    >
                      {effectiveStatus === "CANCELLED" && (
                        <XCircle className="h-3.5 w-3.5" />
                      )}
                      {live && effectiveStatus !== "DELIVERED" && effectiveStatus !== "CANCELLED" && (
                        <Radio className="h-3 w-3 animate-pulse text-brand" />
                      )}
                      {effectiveStatus.replaceAll("_", " ")}
                    </span>
                    {cancellable && (
                      <button
                        type="button"
                        disabled={busyId === orderId}
                        onClick={() => handleCancel(orderId)}
                        className="rounded-full border border-rose-200 bg-rose-50 px-3 py-1 text-xs font-semibold text-rose-700 transition hover:bg-rose-100 disabled:opacity-50"
                      >
                        Cancel
                      </button>
                    )}
                  </div>
                </div>

                {/* Visual Order Lifecycle Timeline */}
                {order.status !== "CANCELLED" && (
                  <div className="mt-5 grid grid-cols-5 gap-2">
                    {LIFECYCLE_STEPS.map(({ key, label, Icon }, idx) => {
                      const active = currentIdx >= idx;
                      const isCurrent = currentIdx === idx;
                      return (
                        <div key={key} className="flex flex-col items-center text-center">
                          <span
                            className={`flex h-9 w-9 items-center justify-center rounded-full border-2 transition ${
                              active
                                ? isCurrent
                                  ? "border-brand bg-brand text-white shadow-sm shadow-brand/30"
                                  : "border-emerald-600 bg-emerald-50 text-emerald-700"
                                : "border-border bg-background text-muted/50"
                            }`}
                          >
                            <Icon className="h-4 w-4" />
                          </span>
                          <span
                            className={`mt-1.5 text-[11px] font-semibold ${
                              active ? "text-foreground" : "text-muted/60"
                            }`}
                          >
                            {label}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                )}

                <ul className="mt-5 space-y-2.5 border-t border-border pt-3.5 text-xs text-muted">
                  {order.items.map((item, idx) => {
                    const dishName = item.dish_name_snapshot || item.dish_name || "Dish";
                    const itemImg = resolveDishImage({
                      external_id: item.dish_external_id,
                      name: dishName,
                    });
                    return (
                    <li key={idx} className="flex items-center gap-3">
                      <div className="h-10 w-10 shrink-0 overflow-hidden rounded-lg bg-surface-muted">
                        <FoodImage
                          src={itemImg.src}
                          alt={itemImg.alt}
                          category={itemImg.category}
                          compact
                          className="h-full w-full object-cover"
                        />
                      </div>
                      <span className="min-w-0 flex-1 truncate">
                        <strong className="text-foreground">
                          {item.quantity}×
                        </strong>{" "}
                        {dishName}
                      </span>
                      <span className="shrink-0 font-semibold text-foreground">
                        ₹
                        {(item.line_total_snapshot ?? item.line_total ?? 0).toFixed(
                          2,
                        )}
                      </span>
                    </li>
                    );
                  })}
                </ul>

                <div className="mt-3 flex items-center justify-between border-t border-border pt-3 text-sm font-extrabold">
                  <span className="text-xs font-medium text-muted">
                    Total (incl. ₹{order.delivery_fee.toFixed(2)} delivery)
                  </span>
                  <span>₹{order.total.toFixed(2)}</span>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
