import { UtensilsCrossed } from "lucide-react";

export function BrandLogo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand text-white shadow-sm shadow-brand/30">
        <UtensilsCrossed className="h-5 w-5" strokeWidth={2.2} />
      </span>
      <div className="leading-tight">
        <span className="block text-lg font-extrabold tracking-tight text-foreground">
          Twiggy
        </span>
        {!compact && (
          <span className="hidden text-[10px] font-semibold uppercase tracking-[0.12em] text-brand sm:block">
            with Genie AI
          </span>
        )}
      </div>
    </div>
  );
}

/** Standard Indian vegetarian / egg / non-veg square emblem */
export function DietMark({
  isVeg,
  containsEgg,
}: {
  isVeg: boolean;
  containsEgg?: boolean;
}) {
  const color = isVeg
    ? "border-emerald-600 text-emerald-600"
    : containsEgg
      ? "border-amber-600 text-amber-600"
      : "border-rose-600 text-rose-600";
  const dot = isVeg
    ? "bg-emerald-600"
    : containsEgg
      ? "bg-amber-600"
      : "bg-rose-600";
  const title = isVeg ? "Vegetarian" : containsEgg ? "Contains Egg" : "Non-Vegetarian";
  return (
    <span
      title={title}
      aria-label={title}
      className={`inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[3px] border-[1.5px] bg-white ${color}`}
    >
      <span className={`h-2 w-2 rounded-full ${dot}`} />
    </span>
  );
}
