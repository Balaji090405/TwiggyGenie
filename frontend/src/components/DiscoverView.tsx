"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  Clock,
  Heart,
  MapPin,
  Search,
  SlidersHorizontal,
  Sparkles,
  Star,
  X,
} from "lucide-react";
import { DietMark } from "@/components/BrandLogo";
import { FoodImage } from "@/components/FoodImage";
import { RestaurantMenuView } from "@/components/RestaurantMenuView";
import { twiggyApi } from "@/lib/api";
import {
  CATEGORY_CARDS,
  HERO_FOOD_IMAGE,
  resolveDishImage,
  resolveRestaurantImage,
} from "@/lib/foodImages";
import {
  CITIES,
  CUISINES,
  type Cart,
  type ContextualRecommendationsResponse,
  type Dish,
  type Restaurant,
  type RestaurantMenuResponse,
} from "@/lib/types";

interface DiscoverViewProps {
  defaultCity: string;
  cart: Cart | null;
  onCartUpdated: (cart: Cart) => void;
  onGoToCart: () => void;
  onToast: (message: string, tone?: "success" | "error") => void;
}

const FAV_STORAGE_KEY = "twiggy_fav_restaurants";

export function DiscoverView({
  defaultCity,
  cart,
  onCartUpdated,
  onGoToCart,
  onToast,
}: DiscoverViewProps) {
  const [city, setCity] = useState(defaultCity || "Chennai");
  const [cuisine, setCuisine] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [activeCategoryKey, setActiveCategoryKey] = useState("all");
  const [isVeg, setIsVeg] = useState(false);
  const [isJain, setIsJain] = useState(false);
  const [openOnly, setOpenOnly] = useState(true);
  const [minRating, setMinRating] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [maxEta, setMaxEta] = useState("");
  const [showFilters, setShowFilters] = useState(false);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [availableCuisines, setAvailableCuisines] = useState<string[]>([...CUISINES]);
  const [contextual, setContextual] =
    useState<ContextualRecommendationsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedMenu, setSelectedMenu] =
    useState<RestaurantMenuResponse | null>(null);
  const [menuLoading, setMenuLoading] = useState(false);
  const [favorites, setFavorites] = useState<number[]>(() => {
    if (typeof window === "undefined") return [];
    try {
      const raw = window.localStorage.getItem(FAV_STORAGE_KEY);
      return raw ? (JSON.parse(raw) as number[]) : [];
    } catch {
      return [];
    }
  });
  const listRef = useRef<HTMLElement>(null);

  useEffect(() => {
    let cancelled = false;
    twiggyApi
      .searchRestaurants({
        city,
        cuisine: cuisine || undefined,
        is_veg: isVeg || undefined,
        is_jain_friendly: isJain || undefined,
        min_rating: minRating ? Number(minRating) : undefined,
        max_price: maxPrice ? Number(maxPrice) : undefined,
        max_eta: maxEta ? Number(maxEta) : undefined,
        open_only: openOnly,
        limit: 120,
      })
      .then((resp) => {
        if (!cancelled) {
          setRestaurants(resp.items);
          setError(null);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : "Failed to load restaurants.",
          );
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [city, cuisine, isVeg, isJain, minRating, maxPrice, maxEta, openOnly]);

  // Compute cuisines backed by real restaurants/dishes in the selected city so
  // unsupported categories (e.g. North Indian / Street Food / Desserts in Chennai)
  // are never shown as empty dead-end filters.
  useEffect(() => {
    let cancelled = false;
    twiggyApi
      .searchRestaurants({
        city,
        open_only: openOnly,
        limit: 120,
      })
      .then((resp) => {
        if (cancelled) return;
        const present = Array.from(
          new Set(resp.items.map((r) => r.cuisine).filter(Boolean)),
        ).sort();
        setAvailableCuisines(present);
        if (cuisine && !present.includes(cuisine)) {
          setCuisine("");
          setActiveCategoryKey("all");
        }
      })
      .catch(() => {
        // Keep previous list on transient error.
      });
    return () => {
      cancelled = true;
    };
  }, [city, openOnly, cuisine]);

  const visibleCategoryCards = useMemo(
    () =>
      CATEGORY_CARDS.filter(
        (cat) => !cat.cuisineParam || availableCuisines.includes(cat.cuisineParam),
      ),
    [availableCuisines],
  );

  useEffect(() => {
    let cancelled = false;
    twiggyApi
      .getRecommendations(city || undefined)
      .then((res) => {
        if (!cancelled) setContextual(res);
      })
      .catch(() => {
        if (!cancelled) setContextual(null);
      });
    return () => {
      cancelled = true;
    };
  }, [city]);

  const toggleFavorite = (id: number) => {
    setFavorites((prev) => {
      const next = prev.includes(id)
        ? prev.filter((item) => item !== id)
        : [...prev, id];
      try {
        window.localStorage.setItem(FAV_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // Ignore storage errors.
      }
      return next;
    });
  };

  const visibleRestaurants = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return restaurants;
    return restaurants.filter(
      (r) =>
        r.name.toLowerCase().includes(q) ||
        r.cuisine.toLowerCase().includes(q) ||
        r.city.toLowerCase().includes(q),
    );
  }, [restaurants, searchQuery]);

  const openMenu = async (rest: Restaurant) => {
    setMenuLoading(true);
    setError(null);
    try {
      const menu = await twiggyApi.getMenu(rest.external_id || rest.id);
      setSelectedMenu(menu);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      onToast(
        err instanceof Error ? err.message : "Failed to load restaurant menu.",
        "error",
      );
    } finally {
      setMenuLoading(false);
    }
  };

  const handleAddDish = async (dish: Dish) => {
    try {
      const updatedCart = await twiggyApi.addToCart(
        dish.external_id || dish.id,
        1,
      );
      onCartUpdated(updatedCart);
      onToast(`Added ${dish.name} · ₹${updatedCart.total.toFixed(0)} total`);
    } catch (err) {
      onToast(
        err instanceof Error ? err.message : "Could not add dish.",
        "error",
      );
    }
  };

  const handleUpdateQty = async (itemId: number, quantity: number) => {
    try {
      const updatedCart = await twiggyApi.updateCartItem(itemId, quantity);
      onCartUpdated(updatedCart);
    } catch (err) {
      onToast(
        err instanceof Error ? err.message : "Could not update cart.",
        "error",
      );
    }
  };

  const clearFilters = () => {
    setCuisine("");
    setActiveCategoryKey("all");
    setSearchQuery("");
    setIsVeg(false);
    setIsJain(false);
    setMinRating("");
    setMaxPrice("");
    setMaxEta("");
    setOpenOnly(true);
  };

  const activeFilterCount = [
    cuisine,
    isVeg,
    isJain,
    minRating,
    maxPrice,
    maxEta,
    !openOnly,
  ].filter(Boolean).length;

  if (selectedMenu) {
    return (
      <RestaurantMenuView
        menu={selectedMenu}
        cart={cart}
        onBack={() => setSelectedMenu(null)}
        onAddDish={handleAddDish}
        onUpdateQty={handleUpdateQty}
        onGoToCart={onGoToCart}
      />
    );
  }

  return (
    <div className="space-y-8 pb-8">
      {/* Editorial Hero Banner */}
      <section className="relative overflow-hidden rounded-3xl bg-zinc-900 shadow-lg">
        <div className="relative min-h-[300px] sm:min-h-[340px]">
          <FoodImage
            src={HERO_FOOD_IMAGE}
            alt="Appetizing spread of Indian dishes on a wooden table"
            priority
            className="absolute inset-0 h-full w-full object-cover"
          />
          <div className="absolute inset-0 bg-gradient-to-r from-black/85 via-black/60 to-black/25" />

          <div className="relative z-10 flex max-w-2xl flex-col justify-center p-7 sm:p-12">
            <span className="inline-flex w-fit items-center gap-1.5 rounded-full bg-white/15 px-3.5 py-1 text-xs font-semibold text-white backdrop-blur-md">
              <Sparkles className="h-3.5 w-3.5 text-orange-400" />
              Powered by Twiggy Genie AI
            </span>

            <h1 className="mt-4 text-4xl font-extrabold tracking-tight text-white sm:text-5xl">
              Good food. Great mood.
            </h1>
            <p className="mt-3 max-w-lg text-sm leading-relaxed text-white/85 sm:text-base">
              Discover delicious food around you, powered by Twiggy Genie.
              Real menus, live delivery ETAs, and strict dietary protection.
            </p>

            {/* Integrated Search + City Selector */}
            <div className="mt-6 flex flex-col gap-2 rounded-2xl bg-white p-2 shadow-xl sm:flex-row sm:items-center">
              <div className="flex items-center gap-2 border-b border-border px-3 py-2 sm:border-b-0 sm:border-r sm:py-0">
                <MapPin className="h-4 w-4 shrink-0 text-brand" />
                <select
                  aria-label="Select city"
                  value={city}
                  onChange={(e) => {
                    setLoading(true);
                    setCity(e.target.value);
                  }}
                  className="bg-transparent text-sm font-semibold text-foreground outline-none"
                >
                  <option value="">All cities</option>
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>

              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
                <input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search restaurants, dishes or cuisines..."
                  className="w-full bg-transparent py-2 pl-9 pr-3 text-sm text-foreground outline-none placeholder:text-muted/80"
                />
              </div>

              <button
                type="button"
                onClick={() =>
                  listRef.current?.scrollIntoView({ behavior: "smooth" })
                }
                className="shrink-0 rounded-xl bg-brand px-5 py-2.5 text-sm font-bold text-white transition hover:bg-brand-hover"
              >
                Explore Food
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Scrollable Food Categories with Real Photo Thumbnails */}
      {contextual && contextual.items.length > 0 && (
        <section aria-label="Contextual recommendations" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-xl font-bold tracking-tight">
                {contextual.meal_label} Picks
              </h2>
              <p className="text-xs text-muted">
                {contextual.headline}
                {contextual.weather_status === "live" && contextual.weather
                  ? ` · Live weather: ${contextual.weather.condition} ${contextual.weather.temp_c ?? ""}°C`
                  : ""}
                {contextual.usual_suggestion ? ` · ${contextual.usual_suggestion}` : ""}
              </p>
            </div>
            <span className="rounded-full border border-border bg-surface px-3 py-1 text-[11px] font-semibold text-muted">
              Safe for {contextual.diet}
            </span>
          </div>

          <div className="no-scrollbar flex gap-4 overflow-x-auto pb-2 pt-1">
            {contextual.items.slice(0, 6).map((item) => {
              const dishImg = resolveDishImage({
                external_id: item.external_id,
                name: item.name,
                cuisine: item.cuisine,
              });
              return (
                <article
                  key={`ctx-${item.id}`}
                  className="flex w-60 shrink-0 flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-xs transition hover:-translate-y-0.5 hover:shadow-md"
                >
                  <div className="relative aspect-[16/10] w-full overflow-hidden bg-surface-muted">
                    <FoodImage
                      src={dishImg.src}
                      alt={dishImg.alt}
                      category={dishImg.category}
                      className="h-full w-full object-cover"
                    />
                    <span className="absolute left-2 top-2 rounded-full bg-black/70 px-2 py-0.5 text-[10px] font-semibold text-white">
                      {item.reasons[0]}
                    </span>
                  </div>
                  <div className="flex flex-1 flex-col justify-between p-3">
                    <div>
                      <p className="truncate text-sm font-bold">{item.name}</p>
                      <p className="truncate text-[11px] text-muted">
                        {item.restaurant_name} · ₹{Math.round(item.price)}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleAddDish(item)}
                      className="mt-2.5 w-full rounded-xl bg-brand-soft py-1.5 text-xs font-bold text-brand transition hover:bg-brand hover:text-white"
                    >
                      + Add to Cart
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}

      <section aria-label="Food categories" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-xl font-bold tracking-tight">
            What are you craving?
          </h2>
          {cuisine && (
            <button
              type="button"
              onClick={() => {
                setLoading(true);
                setCuisine("");
                setActiveCategoryKey("all");
              }}
              className="text-xs font-semibold text-brand hover:underline"
            >
              Show all
            </button>
          )}
        </div>

        <div className="no-scrollbar flex gap-4 overflow-x-auto pb-2 pt-1">
          {visibleCategoryCards.map((cat) => {
            const active = activeCategoryKey === cat.key;
            return (
              <button
                key={cat.key}
                type="button"
                onClick={() => {
                  setLoading(true);
                  setActiveCategoryKey(cat.key);
                  setCuisine(cat.cuisineParam);
                }}
                className="group flex shrink-0 flex-col items-center gap-2 focus:outline-none"
              >
                <div
                  className={`h-20 w-20 overflow-hidden rounded-full border-2 p-0.5 transition-all duration-200 sm:h-24 sm:w-24 ${
                    active
                      ? "border-brand shadow-md shadow-brand/25 scale-105"
                      : "border-transparent bg-surface shadow-sm group-hover:border-brand/50"
                  }`}
                >
                  <div className="h-full w-full overflow-hidden rounded-full bg-surface-muted">
                    <FoodImage
                      src={cat.image}
                      alt={cat.label}
                      className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-110"
                    />
                  </div>
                </div>
                <span
                  className={`text-xs font-semibold transition ${
                    active ? "text-brand" : "text-foreground/80 group-hover:text-brand"
                  }`}
                >
                  {cat.label}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {/* Filter Bar + Quick Chips */}
      <section ref={listRef} className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-bold tracking-tight">
              {city ? `Top restaurants in ${city}` : "Top restaurants"}
            </h2>
            <p className="text-xs text-muted">
              {visibleRestaurants.length} restaurant
              {visibleRestaurants.length === 1 ? "" : "s"} available
              {cuisine ? ` · ${cuisine}` : ""}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setLoading(true);
                setIsVeg((v) => !v);
              }}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                isVeg
                  ? "border-emerald-600 bg-emerald-50 text-emerald-700"
                  : "border-border bg-surface text-foreground hover:border-brand"
              }`}
            >
              <DietMark isVeg />
              Veg
            </button>
            <button
              type="button"
              onClick={() => {
                setLoading(true);
                setIsJain((v) => !v);
              }}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                isJain
                  ? "border-lime-600 bg-lime-50 text-lime-800"
                  : "border-border bg-surface text-foreground hover:border-brand"
              }`}
            >
              Jain
            </button>
            <button
              type="button"
              onClick={() => {
                setLoading(true);
                setOpenOnly((v) => !v);
              }}
              className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                openOnly
                  ? "border-brand bg-brand-soft text-brand"
                  : "border-border bg-surface text-foreground hover:border-brand"
              }`}
            >
              Open Now
            </button>
            <button
              type="button"
              onClick={() => setShowFilters((s) => !s)}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                showFilters || activeFilterCount > 0
                  ? "border-zinc-900 bg-zinc-900 text-white"
                  : "border-border bg-surface text-foreground hover:border-zinc-400"
              }`}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              Filters
              {activeFilterCount > 0 && (
                <span className="rounded-full bg-brand px-1.5 py-0.2 text-[10px] font-bold text-white">
                  {activeFilterCount}
                </span>
              )}
            </button>
          </div>
        </div>

        {showFilters && (
          <div className="animate-fade-up grid gap-3 rounded-2xl border border-border bg-surface p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-5">
            <div>
              <label className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                Cuisine
              </label>
              <select
                value={cuisine}
                onChange={(e) => {
                  setLoading(true);
                  setCuisine(e.target.value);
                  setActiveCategoryKey(
                    CATEGORY_CARDS.find((c) => c.cuisineParam === e.target.value)?.key || "all",
                  );
                }}
                className="mt-1 w-full rounded-xl border border-border bg-background px-3 py-2 text-sm outline-none focus:border-brand"
              >
                <option value="">All cuisines</option>
                {availableCuisines.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                Min Rating
              </label>
              <select
                value={minRating}
                onChange={(e) => {
                  setLoading(true);
                  setMinRating(e.target.value);
                }}
                className="mt-1 w-full rounded-xl border border-border bg-background px-3 py-2 text-sm outline-none focus:border-brand"
              >
                <option value="">Any rating</option>
                <option value="3.5">3.5★ & up</option>
                <option value="4.0">4.0★ & up</option>
                <option value="4.5">4.5★ & up</option>
              </select>
            </div>
            <div>
              <label className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                Max Dish Price (₹)
              </label>
              <input
                type="number"
                min={0}
                placeholder="e.g. 300"
                value={maxPrice}
                onChange={(e) => {
                  setLoading(true);
                  setMaxPrice(e.target.value);
                }}
                className="mt-1 w-full rounded-xl border border-border bg-background px-3 py-2 text-sm outline-none focus:border-brand"
              />
            </div>
            <div>
              <label className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                Max ETA (min)
              </label>
              <input
                type="number"
                min={0}
                placeholder="e.g. 40"
                value={maxEta}
                onChange={(e) => {
                  setLoading(true);
                  setMaxEta(e.target.value);
                }}
                className="mt-1 w-full rounded-xl border border-border bg-background px-3 py-2 text-sm outline-none focus:border-brand"
              />
            </div>
            <div className="flex items-end">
              <button
                type="button"
                onClick={clearFilters}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-border bg-surface-muted px-3 py-2 text-sm font-semibold text-foreground transition hover:bg-border/60"
              >
                <X className="h-4 w-4" />
                Clear all
              </button>
            </div>
          </div>
        )}

        {error && (
          <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        )}

        {/* Restaurant Card Grid (Skeletons -> Rich Cards) */}
        {loading ? (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {Array.from({ length: 8 }).map((_, i) => (
              <div
                key={i}
                className="overflow-hidden rounded-2xl border border-border bg-surface shadow-xs"
              >
                <div className="aspect-[16/10] w-full animate-pulse bg-surface-muted" />
                <div className="space-y-2.5 p-4">
                  <div className="h-4 w-2/3 animate-pulse rounded bg-surface-muted" />
                  <div className="h-3 w-1/2 animate-pulse rounded bg-surface-muted" />
                  <div className="h-3 w-1/3 animate-pulse rounded bg-surface-muted" />
                </div>
              </div>
            ))}
          </div>
        ) : visibleRestaurants.length === 0 ? (
          <div className="rounded-3xl border border-border bg-surface p-14 text-center shadow-xs">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-soft text-brand">
              <Search className="h-7 w-7" />
            </div>
            <h3 className="mt-4 text-lg font-bold">No restaurants found</h3>
            <p className="mt-1 text-sm text-muted">
              Try widening your budget, ETA, or switching cities.
            </p>
            <button
              type="button"
              onClick={clearFilters}
              className="mt-5 rounded-full bg-brand px-5 py-2.5 text-sm font-bold text-white transition hover:bg-brand-hover"
            >
              Reset Filters
            </button>
          </div>
        ) : (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {visibleRestaurants.map((rest) => {
              const isFav = favorites.includes(rest.id);
              const cover = resolveRestaurantImage(rest);
              return (
                <article
                  key={rest.id}
                  className="group relative flex flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-xs transition-all duration-200 hover:-translate-y-1 hover:shadow-lg"
                >
                  <button
                    type="button"
                    onClick={() => toggleFavorite(rest.id)}
                    aria-label={isFav ? "Remove from favourites" : "Save to favourites"}
                    className="absolute right-3 top-3 z-10 flex h-8 w-8 items-center justify-center rounded-full bg-white/90 text-zinc-700 shadow-sm backdrop-blur-sm transition hover:scale-110"
                  >
                    <Heart
                      className={`h-4 w-4 transition ${
                        isFav ? "fill-rose-500 text-rose-500" : "text-zinc-600"
                      }`}
                    />
                  </button>

                  <button
                    type="button"
                    onClick={() => openMenu(rest)}
                    disabled={menuLoading}
                    className="flex flex-1 flex-col text-left"
                  >
                    <div className="relative aspect-[16/10] w-full overflow-hidden bg-surface-muted">
                      <FoodImage
                        src={cover.src}
                        alt={cover.alt}
                        category={rest.cuisine}
                        className={`h-full w-full object-cover transition-transform duration-300 group-hover:scale-105 ${
                          rest.is_open ? "" : "grayscale"
                        }`}
                      />
                      <div className="absolute inset-x-0 bottom-0 h-20 bg-gradient-to-t from-black/75 to-transparent" />

                      <div className="absolute bottom-2.5 left-3 right-3 flex items-center justify-between text-white">
                        <span className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2 py-0.5 text-xs font-bold shadow-sm">
                          <Star className="h-3 w-3 fill-white text-white" />
                          {rest.rating.toFixed(1)}
                        </span>
                        <span className="inline-flex items-center gap-1 rounded-lg bg-black/65 px-2 py-0.5 text-xs font-semibold backdrop-blur-sm">
                          <Clock className="h-3 w-3 text-orange-400" />
                          {rest.eta.eta_minutes !== null
                            ? `${rest.eta.eta_minutes} min`
                            : `${rest.average_prep_time}m`}
                        </span>
                      </div>

                      {!rest.is_open && (
                        <div className="absolute inset-0 flex items-center justify-center bg-black/45">
                          <span className="rounded-full bg-white px-3 py-1 text-xs font-bold text-zinc-900 shadow">
                            Currently Closed
                          </span>
                        </div>
                      )}
                    </div>

                    <div className="flex flex-1 flex-col justify-between p-4">
                      <div>
                        <h3 className="truncate text-base font-bold text-foreground group-hover:text-brand">
                          {rest.name}
                        </h3>
                        <p className="mt-0.5 truncate text-xs font-medium text-muted">
                          {rest.cuisine} · {rest.city}
                        </p>
                      </div>

                      <div className="mt-3 flex items-center justify-between border-t border-border/70 pt-2.5 text-xs">
                        <span className="font-semibold text-foreground">
                          {rest.min_dish_price !== null
                            ? `From ₹${Math.round(rest.min_dish_price)}`
                            : "View menu"}
                        </span>
                        <div className="flex items-center gap-1.5">
                          {(isVeg || rest.cuisine === "Healthy" || rest.cuisine === "South Indian") && (
                            <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-1.5 py-0.5 text-[10px] font-bold text-emerald-700">
                              Veg
                            </span>
                          )}
                          {isJain && (
                            <span className="rounded-md bg-lime-50 px-1.5 py-0.5 text-[10px] font-bold text-lime-800">
                              Jain
                            </span>
                          )}
                        </div>
                      </div>
                    </div>
                  </button>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
