"use client";

import { useMemo, useState } from "react";
import {
  ArrowLeft,
  Clock,
  Flame,
  MapPin,
  Minus,
  Plus,
  Search,
  ShoppingBag,
  Sparkles,
  Star,
} from "lucide-react";
import { DietMark } from "@/components/BrandLogo";
import { FoodImage } from "@/components/FoodImage";
import {
  categorizeDish,
  getSpiceInfo,
  resolveDishImage,
  resolveRestaurantImage,
} from "@/lib/foodImages";
import type { Cart, Dish, RestaurantMenuResponse } from "@/lib/types";

interface RestaurantMenuViewProps {
  menu: RestaurantMenuResponse;
  cart: Cart | null;
  onBack: () => void;
  onAddDish: (dish: Dish) => Promise<void>;
  onUpdateQty: (itemId: number, quantity: number) => Promise<void>;
  onGoToCart: () => void;
}

export function RestaurantMenuView({
  menu,
  cart,
  onBack,
  onAddDish,
  onUpdateQty,
  onGoToCart,
}: RestaurantMenuViewProps) {
  const [search, setSearch] = useState("");
  const [activeCategory, setActiveCategory] = useState("All");
  const [vegOnly, setVegOnly] = useState(false);
  const [jainOnly, setJainOnly] = useState(false);
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const rest = menu.restaurant;
  const coverImage = resolveRestaurantImage(rest);

  const cartItemByDish = useMemo(() => {
    const map = new Map<number, { itemId: number; quantity: number }>();
    for (const item of cart?.items || []) {
      map.set(item.dish_id, { itemId: item.id, quantity: item.quantity });
    }
    return map;
  }, [cart]);

  const filteredDishes = useMemo(() => {
    const q = search.trim().toLowerCase();
    return menu.items.filter((dish) => {
      if (vegOnly && !dish.is_veg) return false;
      if (jainOnly && !(dish.is_veg && dish.is_jain_friendly)) return false;
      if (q && !dish.name.toLowerCase().includes(q) && !dish.description.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [menu.items, search, vegOnly, jainOnly]);

  const grouped = useMemo(() => {
    const groups = new Map<string, Dish[]>();
    const recommended = [...filteredDishes]
      .sort((a, b) => b.rating - a.rating)
      .slice(0, 4);
    if (recommended.length > 0 && !search.trim()) {
      groups.set("Recommended", recommended);
    }
    for (const dish of filteredDishes) {
      const cat = categorizeDish(dish.name);
      const list = groups.get(cat) || [];
      list.push(dish);
      groups.set(cat, list);
    }
    return groups;
  }, [filteredDishes, search]);

  const categoryNames = useMemo(() => ["All", ...Array.from(grouped.keys())], [grouped]);

  const visibleGroups =
    activeCategory === "All"
      ? Array.from(grouped.entries())
      : Array.from(grouped.entries()).filter(([name]) => name === activeCategory);

  const cartCount = cart?.items.reduce((sum, item) => sum + item.quantity, 0) || 0;

  const handleAdd = async (dish: Dish) => {
    setBusyKey(`dish-${dish.id}`);
    try {
      await onAddDish(dish);
    } finally {
      setBusyKey(null);
    }
  };

  const handleStep = async (dishId: number, itemId: number, nextQty: number) => {
    setBusyKey(`dish-${dishId}`);
    try {
      await onUpdateQty(itemId, nextQty);
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div className="animate-fade-up space-y-6 pb-20">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-2 rounded-full border border-border bg-surface px-4 py-2 text-sm font-medium text-foreground shadow-xs transition hover:border-brand hover:text-brand"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Discover
      </button>

      {/* Large Restaurant Cover Banner */}
      <section className="relative overflow-hidden rounded-3xl bg-zinc-900 shadow-lg">
        <div className="relative aspect-[21/8] min-h-[220px] w-full sm:min-h-[280px]">
          <FoodImage
            src={coverImage.src}
            alt={coverImage.alt}
            category={rest.cuisine}
            priority
            className={`h-full w-full object-cover ${rest.is_open ? "" : "grayscale"}`}
          />
          <div className="absolute inset-0 bg-gradient-to-t from-black/85 via-black/40 to-black/15" />
          <div className="absolute inset-x-0 bottom-0 p-6 sm:p-8 text-white">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full bg-white/20 px-3 py-1 text-xs font-semibold backdrop-blur-sm">
                {rest.cuisine}
              </span>
              <span
                className={`rounded-full px-3 py-1 text-xs font-semibold ${
                  rest.is_open
                    ? "bg-emerald-500 text-white"
                    : "bg-rose-600 text-white"
                }`}
              >
                {rest.is_open ? "Open now" : "Currently closed"}
              </span>
              {rest.external_id && (
                <span className="rounded-full bg-black/40 px-2.5 py-1 font-mono text-[11px] text-white/90">
                  {rest.external_id}
                </span>
              )}
            </div>

            <h1 className="mt-3 text-3xl font-extrabold tracking-tight sm:text-4xl">
              {rest.name}
            </h1>

            <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-white/90">
              <span className="inline-flex items-center gap-1.5 font-semibold">
                <Star className="h-4 w-4 fill-amber-400 text-amber-400" />
                {rest.rating.toFixed(1)}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Clock className="h-4 w-4 text-brand" />
                {rest.eta.eta_minutes !== null
                  ? `${rest.eta.eta_minutes} min delivery`
                  : `${rest.average_prep_time} min prep`}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <MapPin className="h-4 w-4" />
                {rest.city}
                {rest.eta.distance_km !== null ? ` · ${rest.eta.distance_km} km` : ""}
              </span>
              <span>{rest.opening_hours}</span>
              {rest.min_dish_price !== null && (
                <span>Dishes from ₹{Math.round(rest.min_dish_price)}</span>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* Menu Controls + Layout */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          {/* Search & Dietary Toggles */}
          <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-border bg-surface p-3.5 shadow-xs">
            <div className="relative min-w-[200px] flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search dishes in this menu…"
                className="w-full rounded-xl border border-border bg-background py-2 pl-9 pr-3 text-sm outline-none focus:border-brand"
              />
            </div>
            <button
              type="button"
              onClick={() => setVegOnly((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-2 text-xs font-semibold transition ${
                vegOnly
                  ? "border-emerald-600 bg-emerald-50 text-emerald-700"
                  : "border-border bg-background text-muted hover:text-foreground"
              }`}
            >
              <DietMark isVeg />
              Veg only
            </button>
            <button
              type="button"
              onClick={() => setJainOnly((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-2 text-xs font-semibold transition ${
                jainOnly
                  ? "border-lime-600 bg-lime-50 text-lime-800"
                  : "border-border bg-background text-muted hover:text-foreground"
              }`}
            >
              <Sparkles className="h-3.5 w-3.5" />
              Jain-friendly
            </button>
          </div>

          {/* Horizontal Menu Categories */}
          <div className="no-scrollbar flex gap-2 overflow-x-auto pb-1">
            {categoryNames.map((cat) => (
              <button
                key={cat}
                type="button"
                onClick={() => setActiveCategory(cat)}
                className={`shrink-0 rounded-full px-4 py-2 text-xs font-semibold transition ${
                  activeCategory === cat
                    ? "bg-zinc-900 text-white shadow-sm"
                    : "border border-border bg-surface text-muted hover:border-brand hover:text-brand"
                }`}
              >
                {cat}
              </button>
            ))}
          </div>

          {/* Categorized Dish Cards */}
          {visibleGroups.length === 0 ? (
            <div className="rounded-2xl border border-border bg-surface p-12 text-center">
              <p className="text-sm font-semibold">No dishes match your filter</p>
              <p className="mt-1 text-xs text-muted">
                Try clearing your search or dietary toggle.
              </p>
            </div>
          ) : (
            <div className="space-y-8">
              {visibleGroups.map(([catName, dishes]) => (
                <section key={catName} className="space-y-3">
                  <div className="flex items-center justify-between">
                    <h2 className="text-lg font-bold tracking-tight">
                      {catName}
                    </h2>
                    <span className="text-xs font-medium text-muted">
                      {dishes.length} item{dishes.length === 1 ? "" : "s"}
                    </span>
                  </div>

                  <div className="grid gap-4 sm:grid-cols-2">
                    {dishes.map((dish) => {
                      const inCart = cartItemByDish.get(dish.id);
                      const spice = getSpiceInfo(dish.spice_level);
                      const isBusy = busyKey === `dish-${dish.id}`;
                      const disabled = !rest.is_open || !dish.availability || isBusy;
                      const dishImg = resolveDishImage({
                        external_id: dish.external_id,
                        name: dish.name,
                        cuisine: rest.cuisine,
                      });

                      return (
                        <article
                          key={`${catName}-${dish.id}`}
                          className="group flex flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-xs transition hover:-translate-y-0.5 hover:shadow-md"
                        >
                          <div className="relative aspect-[16/10] w-full overflow-hidden bg-surface-muted">
                            <FoodImage
                              src={dishImg.src}
                              alt={dishImg.alt}
                              category={dishImg.category}
                              className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
                            />
                            <div className="absolute left-3 top-3 flex items-center gap-1.5">
                              <DietMark
                                isVeg={dish.is_veg}
                                containsEgg={dish.contains_egg}
                              />
                              {dish.is_jain_friendly && (
                                <span className="rounded-md bg-lime-600/95 px-2 py-0.5 text-[10px] font-bold uppercase text-white shadow-sm">
                                  Jain
                                </span>
                              )}
                            </div>
                            <span className="absolute bottom-2.5 right-2.5 inline-flex items-center gap-1 rounded-full bg-black/70 px-2.5 py-0.5 text-xs font-semibold text-white backdrop-blur-sm">
                              <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
                              {dish.rating.toFixed(1)}
                            </span>
                          </div>

                          <div className="flex flex-1 flex-col justify-between p-4">
                            <div>
                              <div className="flex items-start justify-between gap-2">
                                <h3 className="text-sm font-bold leading-snug text-foreground">
                                  {dish.name}
                                </h3>
                                <span className="shrink-0 text-base font-extrabold text-foreground">
                                  ₹{Math.round(dish.price)}
                                </span>
                              </div>

                              <p className="mt-1.5 line-clamp-2 text-xs text-muted">
                                {dish.description ||
                                  `${rest.cuisine} specialty prepared fresh in ${dish.prep_time} minutes.`}
                              </p>

                              <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[11px] text-muted">
                                <span className="inline-flex items-center gap-1 rounded-full bg-surface-muted px-2 py-0.5 font-medium">
                                  <Clock className="h-3 w-3" />
                                  {dish.prep_time}m
                                </span>
                                <span className="inline-flex items-center gap-0.5 rounded-full bg-orange-50 px-2 py-0.5 font-medium text-brand">
                                  <Flame className="h-3 w-3" />
                                  {spice.label}
                                </span>
                                {dish.allergens.map((a) => (
                                  <span
                                    key={a}
                                    className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-800"
                                  >
                                    {a}
                                  </span>
                                ))}
                              </div>
                            </div>

                            <div className="mt-4 flex items-center justify-between pt-1">
                              {!dish.availability ? (
                                <span className="text-xs font-semibold text-rose-600">
                                  Sold out
                                </span>
                              ) : !rest.is_open ? (
                                <span className="text-xs font-semibold text-muted">
                                  Restaurant closed
                                </span>
                              ) : (
                                <span className="font-mono text-[10px] text-muted">
                                  {dish.external_id || `#${dish.id}`}
                                </span>
                              )}

                              {inCart ? (
                                <div className="inline-flex items-center overflow-hidden rounded-xl border border-brand bg-brand-soft shadow-xs">
                                  <button
                                    type="button"
                                    disabled={isBusy}
                                    onClick={() =>
                                      handleStep(dish.id, inCart.itemId, inCart.quantity - 1)
                                    }
                                    className="px-2.5 py-1.5 text-brand transition hover:bg-brand hover:text-white"
                                    aria-label={`Remove one ${dish.name}`}
                                  >
                                    <Minus className="h-3.5 w-3.5" />
                                  </button>
                                  <span className="min-w-[2rem] text-center text-xs font-extrabold text-brand">
                                    {inCart.quantity}
                                  </span>
                                  <button
                                    type="button"
                                    disabled={isBusy}
                                    onClick={() =>
                                      handleStep(dish.id, inCart.itemId, inCart.quantity + 1)
                                    }
                                    className="px-2.5 py-1.5 text-brand transition hover:bg-brand hover:text-white"
                                    aria-label={`Add one more ${dish.name}`}
                                  >
                                    <Plus className="h-3.5 w-3.5" />
                                  </button>
                                </div>
                              ) : (
                                <button
                                  type="button"
                                  disabled={disabled}
                                  onClick={() => handleAdd(dish)}
                                  className="inline-flex items-center gap-1 rounded-xl bg-brand px-4 py-1.5 text-xs font-bold text-white shadow-xs transition hover:bg-brand-hover active:scale-95 disabled:bg-zinc-300"
                                >
                                  <Plus className="h-3.5 w-3.5" />
                                  Add
                                </button>
                              )}
                            </div>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                </section>
              ))}
            </div>
          )}
        </div>

        {/* Sticky Live Cart Summary Sidebar */}
        <aside className="hidden lg:block">
          <div className="sticky top-24 rounded-2xl border border-border bg-surface p-5 shadow-sm">
            <div className="flex items-center gap-2 border-b border-border pb-3">
              <ShoppingBag className="h-5 w-5 text-brand" />
              <h3 className="text-base font-bold">Your Cart</h3>
              {cartCount > 0 && (
                <span className="ml-auto rounded-full bg-brand-soft px-2.5 py-0.5 text-xs font-bold text-brand">
                  {cartCount} item{cartCount === 1 ? "" : "s"}
                </span>
              )}
            </div>

            {!cart || cart.items.length === 0 ? (
              <div className="py-10 text-center">
                <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-surface-muted text-muted">
                  <ShoppingBag className="h-6 w-6" />
                </div>
                <p className="mt-3 text-sm font-semibold">Cart is empty</p>
                <p className="mt-1 text-xs text-muted">
                  Add delicious dishes from the menu to get started.
                </p>
              </div>
            ) : (
              <div className="mt-4 space-y-3">
                <p className="text-xs font-medium text-muted">
                  From <span className="font-semibold text-foreground">{cart.restaurant_name}</span>
                </p>
                <ul className="max-h-64 space-y-2.5 overflow-y-auto pr-1">
                  {cart.items.map((item) => (
                    <li key={item.id} className="flex items-center justify-between gap-2 text-xs">
                      <span className="truncate font-medium text-foreground">
                        {item.quantity}× {item.dish_name}
                      </span>
                      <span className="shrink-0 font-bold">
                        ₹{item.line_total.toFixed(0)}
                      </span>
                    </li>
                  ))}
                </ul>
                <div className="space-y-1 border-t border-border pt-3 text-xs">
                  <div className="flex justify-between text-muted">
                    <span>Subtotal</span>
                    <span>₹{cart.subtotal.toFixed(2)}</span>
                  </div>
                  <div className="flex justify-between text-muted">
                    <span>Delivery fee</span>
                    <span>₹{cart.delivery_fee.toFixed(2)}</span>
                  </div>
                  <div className="flex justify-between pt-1 text-sm font-extrabold text-foreground">
                    <span>Total</span>
                    <span>₹{cart.total.toFixed(2)}</span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={onGoToCart}
                  className="w-full rounded-xl bg-brand py-2.5 text-sm font-bold text-white shadow-sm transition hover:bg-brand-hover"
                >
                  Review Order
                </button>
              </div>
            )}
          </div>
        </aside>
      </div>

      {/* Mobile Floating Cart Bar */}
      {cartCount > 0 && (
        <div className="fixed inset-x-4 bottom-4 z-30 lg:hidden">
          <button
            type="button"
            onClick={onGoToCart}
            className="flex w-full items-center justify-between rounded-2xl bg-brand px-5 py-3.5 text-sm font-bold text-white shadow-xl"
          >
            <span>
              {cartCount} item{cartCount === 1 ? "" : "s"} · ₹{cart?.total.toFixed(0)}
            </span>
            <span className="inline-flex items-center gap-1.5">
              View Cart <ShoppingBag className="h-4 w-4" />
            </span>
          </button>
        </div>
      )}
    </div>
  );
}
