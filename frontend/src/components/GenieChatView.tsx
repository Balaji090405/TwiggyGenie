"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  Clock,
  Plus,
  Send,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Star,
  User as UserIcon,
  Wrench,
} from "lucide-react";
import { DietMark } from "@/components/BrandLogo";
import { FoodImage } from "@/components/FoodImage";
import { VoiceControls, speakText } from "@/components/VoiceControls";
import { twiggyApi } from "@/lib/api";
import { resolveDishImage } from "@/lib/foodImages";
import type {
  Cart,
  ChatStatus,
  Dish,
  Order,
  OrderPreview,
  ToolCallTrace,
  User,
} from "@/lib/types";

interface ChatEntry {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  tool_calls?: ToolCallTrace[];
  recommendations?: Dish[];
  pending_confirmation?: OrderPreview | null;
  warnings?: string[];
}

interface GenieChatViewProps {
  user: User;
  cart: Cart | null;
  chatStatus: ChatStatus | null;
  onCartUpdated: (cart: Cart) => void;
  onOrderPlaced: (order: Order) => void;
  onGoToCart: () => void;
  onToast: (message: string, tone?: "success" | "error") => void;
}

const SAMPLE_PROMPTS = [
  "Find spicy vegetarian food under ₹300.",
  "Mujhe 300 rupaye ke andar spicy veg food chahiye.",
  "Suggest Jain-friendly food.",
  "Peanuts mat add karna, suggest snacks.",
  "Mera order kaha tak aaya?",
  "Recommend something healthy under ₹200.",
];

function nowTime() {
  return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function renderFormattedText(text: string) {
  return text.split("\n").map((line, i) => {
    const parts = line.split(/(\*\*[^*]+\*\*)/g);
    return (
      <p key={i} className={i > 0 ? "mt-1.5" : ""}>
        {parts.map((part, j) =>
          part.startsWith("**") && part.endsWith("**") ? (
            <strong key={j} className="font-semibold">
              {part.slice(2, -2)}
            </strong>
          ) : (
            <span key={j}>{part}</span>
          ),
        )}
      </p>
    );
  });
}

export function GenieChatView({
  user,
  cart,
  chatStatus,
  onCartUpdated,
  onOrderPlaced,
  onGoToCart,
  onToast,
}: GenieChatViewProps) {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatEntry[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [streamStage, setStreamStage] = useState<string>("");
  const [liveTools, setLiveTools] = useState<ToolCallTrace[]>([]);
  const [ttsEnabled, setTtsEnabled] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [highValueAck, setHighValueAck] = useState<Record<string, boolean>>({});
  const endRef = useRef<HTMLDivElement>(null);
  const msgSeqRef = useRef(0);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const sendMessage = async (rawText: string) => {
    const text = rawText.trim();
    if (!text || loading) return;
    setInput("");
    setStreamStage("Thinking…");
    setLiveTools([]);
    msgSeqRef.current += 2;
    const userMsgId = `u-${msgSeqRef.current - 1}`;
    const streamMsgId = `a-${msgSeqRef.current}`;
    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: text, timestamp: nowTime() },
    ]);
    setLoading(true);
    try {
      let streamedText = "";
      const resp = await twiggyApi.sendChatStream(text, sessionId, {
        onStatus: (stage) => setStreamStage(stage),
        onToolCall: (tc) => setLiveTools((prev) => [...prev, tc]),
        onDelta: (chunk) => {
          streamedText += chunk;
          setMessages((prev) => {
            const exists = prev.some((m) => m.id === streamMsgId);
            if (exists) {
              return prev.map((m) =>
                m.id === streamMsgId ? { ...m, content: streamedText } : m,
              );
            }
            return [
              ...prev,
              { id: streamMsgId, role: "assistant", content: streamedText, timestamp: nowTime() },
            ];
          });
        },
      });
      setSessionId(resp.session_id);
      if (resp.cart) onCartUpdated(resp.cart);
      if (resp.order) onOrderPlaced(resp.order);
      if (ttsEnabled) speakText(resp.reply);
      setMessages((prev) => {
        const finalEntry: ChatEntry = {
          id: streamMsgId,
          role: "assistant",
          content: resp.reply,
          timestamp: nowTime(),
          tool_calls: resp.tool_calls,
          recommendations: resp.recommendations,
          pending_confirmation: resp.pending_confirmation,
          warnings: resp.warnings,
        };
        return prev.some((m) => m.id === streamMsgId)
          ? prev.map((m) => (m.id === streamMsgId ? finalEntry : m))
          : [...prev, finalEntry];
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to reach Genie.";
      onToast(msg, "error");
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: "assistant",
          content: `I ran into a problem: ${msg}`,
          timestamp: nowTime(),
        },
      ]);
    } finally {
      setLoading(false);
      setStreamStage("");
      setLiveTools([]);
    }
  };

  const quickAddDish = async (dish: Dish) => {
    setActionBusy(true);
    try {
      const updated = await twiggyApi.addToCart(
        dish.external_id || dish.dish_id || dish.id,
        1,
      );
      onCartUpdated(updated);
      onToast(`Added ${dish.name} · Cart ₹${updated.total.toFixed(0)}`);
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Could not add dish.", "error");
    } finally {
      setActionBusy(false);
    }
  };

  const confirmOrderDirect = async (preview: OrderPreview) => {
    if (
      preview.high_value_confirmation_required &&
      !highValueAck[preview.confirmation_id]
    ) {
      onToast("Please explicitly approve this order exceeding ₹2,000.", "error");
      return;
    }
    setActionBusy(true);
    try {
      const order = await twiggyApi.confirmOrder(preview.confirmation_id);
      onOrderPlaced(order);
      onCartUpdated(await twiggyApi.getCart());
      onToast(`Order #${order.id} placed!`);
      setMessages((prev) => [
        ...prev,
        {
          id: `ord-${Date.now()}`,
          role: "assistant",
          content: `Order **#${order.id}** is confirmed and **${order.status}** at **${order.restaurant_name_snapshot || order.restaurant_name}** for **₹${order.total.toFixed(2)}**.`,
          timestamp: nowTime(),
        },
      ]);
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Confirmation failed.", "error");
    } finally {
      setActionBusy(false);
    }
  };

  const cartCount = cart?.items.reduce((s, i) => s + i.quantity, 0) || 0;

  return (
    <div className="grid gap-5 lg:grid-cols-3">
      {/* Main Chat Container */}
      <div className="flex h-[calc(100vh-9.5rem)] min-h-[580px] flex-col overflow-hidden rounded-3xl border border-border bg-surface shadow-sm lg:col-span-2">
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-surface px-5 py-3.5">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-brand text-white shadow-sm shadow-brand/30">
              <Sparkles className="h-5 w-5" />
            </span>
            <div>
              <h2 className="text-base font-bold leading-tight">Genie AI</h2>
              <p className="inline-flex items-center gap-1 text-[11px] text-muted">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                {user.profile.city} · {user.profile.diet}
                {user.profile.allergens.length > 0
                  ? ` · Blocking ${user.profile.allergens.join(", ")}`
                  : ""}
              </p>
            </div>
          </div>

          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-semibold ${
              chatStatus?.mode === "llm"
                ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                : "border-amber-200 bg-amber-50 text-amber-800"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                chatStatus?.mode === "llm" ? "bg-emerald-500" : "bg-amber-500"
              }`}
            />
            {chatStatus?.mode === "llm"
              ? `LLM: ${chatStatus.provider}`
              : "Demo Mode (Deterministic)"}
          </span>
        </div>

        {/* Messages or Welcome State */}
        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5">
          {messages.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center py-6 text-center">
              <div className="flex h-16 w-16 items-center justify-center rounded-3xl bg-brand-soft text-brand shadow-sm">
                <Sparkles className="h-8 w-8" />
              </div>
              <h1 className="mt-5 text-3xl font-extrabold tracking-tight">
                Hi! I&apos;m Genie.
              </h1>
              <p className="mt-2 max-w-md text-sm text-muted">
                Tell me what you&apos;re craving. I&apos;ll find the perfect food
                for you across real menus, respect your allergens, and ask before
                placing any order.
              </p>

              <div className="mt-7 grid w-full max-w-xl gap-2.5 sm:grid-cols-2">
                {SAMPLE_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => sendMessage(prompt)}
                    className="rounded-2xl border border-border bg-background px-4 py-3 text-left text-xs font-semibold text-foreground shadow-xs transition hover:-translate-y-0.5 hover:border-brand hover:bg-brand-soft/40 hover:text-brand"
                  >
                    &ldquo;{prompt}&rdquo;
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`animate-fade-up flex gap-3 ${
                  msg.role === "user" ? "flex-row-reverse" : "flex-row"
                }`}
              >
                <span
                  className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-xl ${
                    msg.role === "user"
                      ? "bg-zinc-900 text-white"
                      : "bg-brand-soft text-brand"
                  }`}
                >
                  {msg.role === "user" ? (
                    <UserIcon className="h-4 w-4" />
                  ) : (
                    <Bot className="h-4 w-4" />
                  )}
                </span>

                <div
                  className={`flex max-w-[85%] flex-col ${
                    msg.role === "user" ? "items-end" : "items-start"
                  }`}
                >
                  <div
                    className={`rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-xs ${
                      msg.role === "user"
                        ? "rounded-tr-sm bg-brand text-white"
                        : "rounded-tl-sm border border-border bg-background text-foreground"
                    }`}
                  >
                    {renderFormattedText(msg.content)}
                  </div>
                  <span className="mt-1 px-1 text-[10px] text-muted">
                    {msg.timestamp}
                  </span>

                  {msg.tool_calls && msg.tool_calls.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {msg.tool_calls.map((tc, idx) => (
                        <span
                          key={`${msg.id}-tc-${idx}`}
                          title={tc.error || tc.summary}
                          className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 font-mono text-[10px] ${
                            tc.is_error
                              ? "border-rose-200 bg-rose-50 text-rose-700"
                              : "border-border bg-surface text-muted"
                          }`}
                        >
                          <Wrench className="h-2.5 w-2.5" />
                          <span className="font-semibold text-foreground">
                            {tc.tool}
                          </span>
                          <span>{tc.duration_ms.toFixed(0)}ms</span>
                        </span>
                      ))}
                    </div>
                  )}

                  {msg.warnings && msg.warnings.length > 0 && (
                    <div className="mt-2 space-y-1">
                      {msg.warnings.map((w, idx) => (
                        <p
                          key={idx}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs text-amber-900"
                        >
                          <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                          {w}
                        </p>
                      ))}
                    </div>
                  )}

                  {/* Image-based Dish Recommendation Cards */}
                  {msg.recommendations && msg.recommendations.length > 0 && (
                    <div className="mt-3 grid w-full max-w-2xl gap-3 sm:grid-cols-2">
                      {msg.recommendations.map((dish, idx) => {
                        const dishImg = resolveDishImage({
                          external_id: dish.external_id,
                          name: dish.name,
                        });
                        return (
                        <article
                          key={`${dish.external_id || dish.dish_id || dish.id}-${idx}`}
                          className="group overflow-hidden rounded-2xl border border-border bg-surface shadow-xs transition hover:-translate-y-0.5 hover:shadow-md"
                        >
                          <div className="relative aspect-[16/9] w-full overflow-hidden bg-surface-muted">
                            <FoodImage
                              src={dishImg.src}
                              alt={dishImg.alt}
                              category={dishImg.category}
                              className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
                            />
                            <div className="absolute left-2.5 top-2.5 flex items-center gap-1.5">
                              <DietMark
                                isVeg={dish.is_veg}
                                containsEgg={dish.contains_egg}
                              />
                              {dish.is_jain_friendly && (
                                <span className="rounded bg-lime-600 px-1.5 py-0.5 text-[9px] font-bold uppercase text-white">
                                  Jain
                                </span>
                              )}
                            </div>
                            <span className="absolute bottom-2 right-2 inline-flex items-center gap-1 rounded-full bg-black/70 px-2 py-0.5 text-[11px] font-bold text-white">
                              <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
                              {dish.rating.toFixed(1)}
                            </span>
                          </div>

                          <div className="p-3.5">
                            <div className="flex items-start justify-between gap-2">
                              <div className="min-w-0">
                                <p className="truncate text-sm font-bold text-foreground">
                                  {dish.name}
                                </p>
                                <p className="truncate text-xs text-muted">
                                  {dish.restaurant_name}
                                </p>
                              </div>
                              <span className="shrink-0 text-sm font-extrabold text-brand">
                                ₹{Math.round(dish.price)}
                              </span>
                            </div>

                            <div className="mt-3 flex items-center justify-between">
                              <span className="inline-flex items-center gap-1 text-[11px] font-medium text-muted">
                                <Clock className="h-3 w-3" />
                                {dish.eta_minutes
                                  ? `${dish.eta_minutes} min`
                                  : `${dish.prep_time}m prep`}
                              </span>
                              <button
                                type="button"
                                disabled={actionBusy}
                                onClick={() => quickAddDish(dish)}
                                className="inline-flex items-center gap-1 rounded-lg bg-brand px-3 py-1.5 text-xs font-bold text-white transition hover:bg-brand-hover disabled:opacity-50"
                              >
                                <Plus className="h-3.5 w-3.5" />
                                Add
                              </button>
                            </div>
                          </div>
                        </article>
                        );
                      })}
                    </div>
                  )}

                  {/* Explicit Order Preview & Confirmation Card */}
                  {msg.pending_confirmation && (
                    <div className="mt-3 w-full max-w-md rounded-2xl border-2 border-brand/40 bg-brand-soft/40 p-4 shadow-sm">
                      <div className="flex items-center justify-between">
                        <p className="text-sm font-bold text-foreground">
                          Confirm Order · {msg.pending_confirmation.restaurant_name}
                        </p>
                        <span className="rounded-full bg-surface px-2 py-0.5 text-[10px] font-semibold text-brand">
                          Approval required
                        </span>
                      </div>
                      <ul className="mt-2.5 space-y-1 text-xs text-muted">
                        {msg.pending_confirmation.items.map((it, idx) => (
                          <li key={idx} className="flex justify-between">
                            <span>
                              {it.quantity}× {it.dish_name}
                            </span>
                            <span className="font-semibold text-foreground">
                              ₹{it.line_total.toFixed(2)}
                            </span>
                          </li>
                        ))}
                      </ul>
                      <div className="mt-2.5 border-t border-border pt-2 text-xs">
                        <div className="flex justify-between text-muted">
                          <span>Subtotal</span>
                          <span>₹{msg.pending_confirmation.subtotal.toFixed(2)}</span>
                        </div>
                        <div className="flex justify-between text-muted">
                          <span>Delivery</span>
                          <span>₹{msg.pending_confirmation.delivery_fee.toFixed(2)}</span>
                        </div>
                        <div className="mt-1 flex justify-between text-sm font-extrabold text-foreground">
                          <span>Total</span>
                          <span>₹{msg.pending_confirmation.total.toFixed(2)}</span>
                        </div>
                      </div>

                      {msg.pending_confirmation.high_value_confirmation_required && (
                        <label className="mt-3 flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 p-2.5 text-xs text-amber-900">
                          <input
                            type="checkbox"
                            checked={Boolean(
                              highValueAck[msg.pending_confirmation.confirmation_id],
                            )}
                            onChange={(e) =>
                              setHighValueAck((prev) => ({
                                ...prev,
                                [msg.pending_confirmation!.confirmation_id]:
                                  e.target.checked,
                              }))
                            }
                            className="mt-0.5"
                          />
                          <span>
                            This order exceeds ₹2,000. I explicitly approve placing it.
                          </span>
                        </label>
                      )}

                      <div className="mt-3 flex gap-2">
                        <button
                          type="button"
                          disabled={actionBusy}
                          onClick={() => confirmOrderDirect(msg.pending_confirmation!)}
                          className="flex-1 rounded-xl bg-brand py-2 text-xs font-bold text-white transition hover:bg-brand-hover disabled:opacity-50"
                        >
                          Confirm &amp; Place Order
                        </button>
                        <button
                          type="button"
                          disabled={loading}
                          onClick={() => sendMessage("cancel")}
                          className="rounded-xl border border-border bg-surface px-3.5 py-2 text-xs font-semibold text-muted hover:text-foreground"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ))
          )}

          {loading && (
            <div className="space-y-2 text-xs font-medium text-muted">
              <div className="flex items-center gap-2.5">
                <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-soft text-brand">
                  <Bot className="h-4 w-4" />
                </span>
                <span className="inline-flex items-center gap-1 rounded-full bg-surface-muted px-3 py-1.5">
                  <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-brand" />
                  <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-brand [animation-delay:120ms]" />
                  <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-brand [animation-delay:240ms]" />
                  <span className="ml-1.5">{streamStage || "Genie is checking menus…"}</span>
                </span>
              </div>
              {liveTools.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pl-10">
                  {liveTools.map((tc, i) => (
                    <span
                      key={i}
                      className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2.5 py-0.5 font-mono text-[10px]"
                    >
                      <Wrench className="h-2.5 w-2.5 text-brand" />
                      {tc.tool} ({tc.duration_ms.toFixed(0)}ms)
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
          <div ref={endRef} />
        </div>

        {/* Input Bar */}
        <div className="border-t border-border bg-surface px-5 py-3.5">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
            className="flex items-center gap-2"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask in English or Hinglish, or tap mic to speak (review before send)…"
              className="flex-1 rounded-2xl border border-border bg-background px-4 py-2.5 text-sm outline-none focus:border-brand"
            />
            <VoiceControls
              onTranscriptChange={setInput}
              ttsEnabled={ttsEnabled}
              onToggleTts={() => setTtsEnabled((v) => !v)}
              onError={(msg) => onToast(msg, "error")}
              disabled={loading}
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              aria-label="Send message to Genie"
              className="inline-flex h-10 w-10 items-center justify-center rounded-2xl bg-brand text-white shadow-sm transition hover:bg-brand-hover disabled:opacity-40"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>
      </div>

      {/* Live Cart Sidebar (Desktop) */}
      <aside className="hidden lg:block">
        <div className="sticky top-24 rounded-3xl border border-border bg-surface p-5 shadow-sm">
          <div className="flex items-center gap-2 border-b border-border pb-3">
            <ShoppingBag className="h-5 w-5 text-brand" />
            <h3 className="text-base font-bold">Live Cart</h3>
            {cartCount > 0 && (
              <span className="ml-auto rounded-full bg-brand-soft px-2.5 py-0.5 text-xs font-bold text-brand">
                {cartCount}
              </span>
            )}
          </div>

          {!cart || cart.items.length === 0 ? (
            <div className="py-10 text-center">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-surface-muted text-muted">
                <ShoppingBag className="h-6 w-6" />
              </div>
              <p className="mt-3 text-sm font-semibold">Nothing in your cart yet</p>
              <p className="mt-1 text-xs text-muted">
                Add dishes from Genie&apos;s recommendations or Discover.
              </p>
            </div>
          ) : (
            <div className="mt-4 space-y-3">
              <p className="text-xs text-muted">
                From{" "}
                <strong className="font-semibold text-foreground">
                  {cart.restaurant_name}
                </strong>
              </p>
              <ul className="max-h-60 space-y-2.5 overflow-y-auto pr-1">
                {cart.items.map((item) => {
                  const itemImg = resolveDishImage({
                    external_id: item.dish_external_id,
                    name: item.dish_name,
                  });
                  return (
                  <li key={item.id} className="flex items-center gap-2.5">
                    <div className="h-11 w-11 shrink-0 overflow-hidden rounded-lg bg-surface-muted">
                      <FoodImage
                        src={itemImg.src}
                        alt={itemImg.alt}
                        category={itemImg.category}
                        compact
                        className="h-full w-full object-cover"
                      />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs font-semibold">
                        {item.dish_name}
                      </p>
                      <p className="text-[11px] text-muted">
                        Qty {item.quantity} × ₹{item.unit_price.toFixed(0)}
                      </p>
                    </div>
                    <span className="text-xs font-bold">
                      ₹{item.line_total.toFixed(0)}
                    </span>
                  </li>
                  );
                })}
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
                <div className="flex justify-between pt-1 text-sm font-extrabold">
                  <span>Total</span>
                  <span>₹{cart.total.toFixed(2)}</span>
                </div>
              </div>
              <button
                type="button"
                onClick={onGoToCart}
                className="w-full rounded-xl bg-brand py-2.5 text-sm font-bold text-white transition hover:bg-brand-hover"
              >
                Review Order
              </button>
              <button
                type="button"
                onClick={() => sendMessage("order it")}
                className="w-full rounded-xl border border-brand bg-brand-soft py-2 text-xs font-bold text-brand transition hover:bg-brand hover:text-white"
              >
                Preview with Genie
              </button>
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}
