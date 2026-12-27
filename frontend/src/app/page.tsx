"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Compass,
  LogOut,
  MapPin,
  Receipt,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  User as UserIcon,
  Users,
} from "lucide-react";
import { AuthPanel } from "@/components/AuthPanel";
import { BrandLogo } from "@/components/BrandLogo";
import { CartPanel } from "@/components/CartPanel";
import { DiscoverView } from "@/components/DiscoverView";
import { FoodImage } from "@/components/FoodImage";
import { GenieChatView } from "@/components/GenieChatView";
import { GroupOrderView } from "@/components/GroupOrderView";
import { OrdersView } from "@/components/OrdersView";
import { ProfileView } from "@/components/ProfileView";
import { ToastBanner } from "@/components/ToastBanner";
import { getStoredToken, setStoredToken, twiggyApi } from "@/lib/api";
import { BACKEND_STATE_LABELS } from "@/lib/backendHealth";
import { HERO_FOOD_IMAGE } from "@/lib/foodImages";
import { useBackendHealth } from "@/lib/useBackendHealth";
import type { Cart, ChatStatus, Order, User } from "@/lib/types";

type TabKey = "discover" | "genie" | "groups" | "cart" | "orders" | "profile";

export default function Home() {
  const [user, setUser] = useState<User | null>(null);
  const [tab, setTab] = useState<TabKey>("discover");
  const [initialGroupToken, setInitialGroupToken] = useState<string | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [chatStatus, setChatStatus] = useState<ChatStatus | null>(null);
  const [toast, setToast] = useState<{
    message: string;
    tone: "success" | "error";
  } | null>(null);

  const userRef = useRef<User | null>(null);
  useEffect(() => {
    userRef.current = user;
  }, [user]);

  const showToast = useCallback(
    (message: string, tone: "success" | "error" = "success") => {
      setToast({ message, tone });
    },
    [],
  );

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 3200);
    return () => clearTimeout(t);
  }, [toast]);

  const loadUserData = useCallback(async () => {
    const [cartResult, ordersResult] = await Promise.allSettled([
      twiggyApi.getCart(),
      twiggyApi.listOrders(),
    ]);
    if (cartResult.status === "fulfilled") {
      setCart(cartResult.value);
    } else {
      console.error("[Twiggy] Cart load failed:", cartResult.reason);
    }
    if (ordersResult.status === "fulfilled") {
      setOrders(ordersResult.value);
    } else {
      console.error("[Twiggy] Orders load failed:", ordersResult.reason);
    }
  }, []);

  const initializeAfterOnline = useCallback(
    async (recoveredFromOutage: boolean) => {
      // Load Genie AI availability independently so failures never block the app.
      void twiggyApi
        .chatStatus()
        .then((cs) => setChatStatus(cs))
        .catch((err) => console.error("[Twiggy] Chat status check failed:", err));

      const existingToken = getStoredToken();
      if (!existingToken) return;

      if (!userRef.current) {
        try {
          const me = await twiggyApi.me();
          setUser(me);
          setAuthError(null);
          await loadUserData();
        } catch (err) {
          console.error("[Twiggy] Session restore failed:", err);
          const status = (err as { status?: number })?.status;
          if (status === 401 || status === 403) {
            setStoredToken(null);
          }
        }
      } else if (recoveredFromOutage) {
        await loadUserData();
      }
    },
    [loadUserData],
  );

  const { state: backendState, statusDetail: backendStatusDetail } = useBackendHealth({
    onOnline: (recovered) => {
      void initializeAfterOnline(recovered);
    },
  });

  // Read optional URL params synchronously on mount without blocking login/signup rendering.
  useEffect(() => {
    if (typeof window === "undefined") return;
    const grp = new URLSearchParams(window.location.search).get("group");
    if (grp) {
      queueMicrotask(() => {
        setInitialGroupToken(grp);
        setTab("groups");
      });
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    const hasActive = orders.some(
      (o) => o.status !== "DELIVERED" && o.status !== "CANCELLED",
    );
    if (!hasActive) return;
    const timer = setInterval(async () => {
      try {
        setOrders(await twiggyApi.listOrders());
      } catch {
        // Ignore transient poll error.
      }
    }, 10000);
    return () => clearInterval(timer);
  }, [user, orders]);

  const handleAuthenticated = async (authedUser: User) => {
    setUser(authedUser);
    setAuthError(null);
    setTab("discover");
    try {
      await loadUserData();
    } catch (err) {
      console.error("[Twiggy] Post-auth data load failed:", err);
      showToast(
        err instanceof Error ? err.message : "Could not load cart or orders yet.",
        "error",
      );
    }
  };

  const handleLogout = () => {
    setStoredToken(null);
    setUser(null);
    setCart(null);
    setOrders([]);
  };

  const refreshOrders = useCallback(async () => {
    setOrders(await twiggyApi.listOrders());
  }, []);

  const cartCount =
    cart?.items.reduce((acc, item) => acc + item.quantity, 0) || 0;

  if (!user) {
    const statusLabel = BACKEND_STATE_LABELS[backendState];
    const dotClass =
      backendState === "online"
        ? "bg-emerald-500"
        : backendState === "unavailable"
          ? "bg-rose-500 animate-pulse"
          : "bg-amber-400 animate-pulse";

    return (
      <div className="min-h-screen flex flex-col bg-background">
        <header className="sticky top-0 z-20 border-b border-border bg-surface/90 backdrop-blur-md">
          <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-3.5">
            <BrandLogo />
            <span
              role="status"
              aria-live="polite"
              title={backendStatusDetail || undefined}
              className="inline-flex items-center gap-2 rounded-full border border-border bg-background px-3 py-1 text-xs font-semibold text-muted"
            >
              <span className={`h-2 w-2 rounded-full ${dotClass}`} />
              {statusLabel}
            </span>
          </div>
        </header>

        <main className="mx-auto grid flex-1 max-w-7xl items-center gap-10 px-6 py-10 lg:grid-cols-12 lg:py-14">
          <div className="lg:col-span-7">
            <div className="relative overflow-hidden rounded-3xl bg-zinc-900 shadow-xl">
              <div className="relative min-h-[420px] sm:min-h-[480px]">
                <FoodImage
                  src={HERO_FOOD_IMAGE}
                  alt="Premium Indian food spread with biryani, dosa, and curries"
                  priority
                  className="absolute inset-0 h-full w-full object-cover"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-black/90 via-black/45 to-black/20" />
                <div className="relative z-10 flex h-full min-h-[420px] flex-col justify-end p-8 sm:min-h-[480px] sm:p-10 text-white">
                  <span className="inline-flex w-fit items-center gap-1.5 rounded-full bg-brand px-3.5 py-1 text-xs font-bold shadow-sm">
                    <Sparkles className="h-3.5 w-3.5" />
                    Twiggy Genie AI
                  </span>
                  <h1 className="mt-4 text-4xl font-extrabold tracking-tight sm:text-5xl">
                    Good food. Great mood.
                  </h1>
                  <p className="mt-3 max-w-lg text-sm leading-relaxed text-white/85 sm:text-base">
                    Order safely with an AI assistant powered by verified menus,
                    real-time delivery ETAs, strict allergen blocking, and
                    explicit order confirmation.
                  </p>
                  <div className="mt-6 flex flex-wrap gap-3 text-xs font-semibold">
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3.5 py-1.5 backdrop-blur-md">
                      <ShieldCheck className="h-4 w-4 text-emerald-400" />
                      Allergen &amp; diet guardrails
                    </span>
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3.5 py-1.5 backdrop-blur-md">
                      <Sparkles className="h-4 w-4 text-orange-400" />
                      8 authenticated MCP tools
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="flex justify-center lg:col-span-5 lg:justify-end">
            <AuthPanel
              onAuthenticated={handleAuthenticated}
              externalError={authError}
              backendState={backendState}
            />
          </div>
        </main>
      </div>
    );
  }

  const navItems: {
    key: TabKey;
    label: string;
    Icon: typeof Compass;
    badge?: number;
  }[] = [
    { key: "discover", label: "Discover", Icon: Compass },
    { key: "genie", label: "Genie Chat", Icon: Sparkles },
    { key: "groups", label: "Groups", Icon: Users },
    { key: "cart", label: "Cart", Icon: ShoppingBag, badge: cartCount },
    { key: "orders", label: "Orders", Icon: Receipt, badge: orders.length },
    { key: "profile", label: "Profile", Icon: UserIcon },
  ];

  return (
    <div className="min-h-screen flex flex-col bg-background">
      {/* Premium Sticky Top Navigation */}
      <header className="sticky top-0 z-30 border-b border-border bg-surface/95 backdrop-blur-md shadow-xs">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <button
            type="button"
            onClick={() => setTab("discover")}
            className="shrink-0 text-left focus:outline-none"
          >
            <BrandLogo />
          </button>

          <nav className="hidden items-center gap-1 md:flex">
            {navItems.map(({ key, label, Icon, badge }) => {
              const active = tab === key;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => setTab(key)}
                  className={`inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-semibold transition ${
                    active
                      ? "bg-brand text-white shadow-sm shadow-brand/25"
                      : "text-muted hover:bg-surface-muted hover:text-foreground"
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {label}
                  {badge !== undefined && badge > 0 && (
                    <span
                      className={`ml-0.5 rounded-full px-1.5 py-0.5 text-[10px] font-bold leading-none ${
                        active
                          ? "bg-white/25 text-white"
                          : "bg-brand-soft text-brand"
                      }`}
                    >
                      {badge}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>

          <div className="flex items-center gap-2.5">
            <div className="hidden items-center gap-1.5 rounded-full border border-border bg-background px-3 py-1.5 text-xs font-semibold text-foreground lg:flex">
              <MapPin className="h-3.5 w-3.5 text-brand" />
              <span>{user.profile.city}</span>
              <span className="text-border">·</span>
              <span className="capitalize text-emerald-700">
                {user.profile.diet}
              </span>
            </div>

            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-3.5 py-1.5 text-xs font-semibold text-muted transition hover:border-rose-300 hover:text-rose-600"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Logout</span>
            </button>
          </div>
        </div>
      </header>

      {backendState !== "online" && (
        <div
          role="status"
          aria-live="polite"
          className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-center text-xs font-medium text-amber-900"
        >
          {BACKEND_STATE_LABELS[backendState]} Reconnecting automatically — no refresh needed.
        </div>
      )}

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 pb-24 pt-6 sm:px-6 md:pb-10">
        {tab === "discover" && (
          <DiscoverView
            defaultCity={user.profile.city}
            cart={cart}
            onCartUpdated={setCart}
            onGoToCart={() => setTab("cart")}
            onToast={showToast}
          />
        )}
        {tab === "genie" && (
          <GenieChatView
            user={user}
            cart={cart}
            chatStatus={chatStatus}
            onCartUpdated={setCart}
            onOrderPlaced={async () => {
              await refreshOrders();
            }}
            onGoToCart={() => setTab("cart")}
            onToast={showToast}
          />
        )}
        {tab === "groups" && (
          <GroupOrderView
            user={user}
            initialShareToken={initialGroupToken}
            onOrderPlaced={async () => {
              await refreshOrders();
              setTab("orders");
            }}
            onToast={showToast}
          />
        )}
        {tab === "cart" && (
          <CartPanel
            user={user}
            cart={cart}
            onCartUpdated={setCart}
            onOrderPlaced={async () => {
              await refreshOrders();
              setTab("orders");
            }}
            onExplore={() => setTab("discover")}
            onToast={showToast}
          />
        )}
        {tab === "orders" && (
          <OrdersView
            orders={orders}
            onRefresh={refreshOrders}
            onToast={showToast}
          />
        )}
        {tab === "profile" && (
          <ProfileView
            user={user}
            onUserUpdated={setUser}
            onToast={showToast}
          />
        )}
      </main>

      {/* Responsive Mobile Bottom Navigation */}
      <nav
        aria-label="Mobile navigation"
        className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-surface/95 backdrop-blur-md md:hidden"
      >
        <div className="grid grid-cols-6 px-1 py-1.5">
          {navItems.map(({ key, label, Icon, badge }) => {
            const active = tab === key;
            return (
              <button
                key={key}
                type="button"
                onClick={() => setTab(key)}
                className={`relative flex flex-col items-center gap-0.5 rounded-xl py-1.5 text-[10px] font-semibold transition ${
                  active ? "text-brand" : "text-muted"
                }`}
              >
                <Icon className="h-5 w-5" />
                <span>{label.split(" ")[0]}</span>
                {badge !== undefined && badge > 0 && (
                  <span className="absolute right-3 top-0.5 rounded-full bg-brand px-1.5 text-[9px] font-bold text-white">
                    {badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </nav>

      {toast && (
        <ToastBanner
          message={toast.message}
          tone={toast.tone}
          onDismiss={() => setToast(null)}
        />
      )}
    </div>
  );
}
