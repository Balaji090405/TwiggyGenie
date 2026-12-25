/**
 * Centralized, visually verified food photography mapping for Twiggy.
 *
 * Resolution priority (dish):
 *   1. Valid dish-specific image_url from the original dataset / API response.
 *   2. Verified dish-specific local photo mapped by exact dish ID (D0001..D3000).
 *   3. Verified dish-specific local photo mapped by normalized base dish name.
 *   4. `null` (renders a tasteful neutral category placeholder — NEVER an unrelated dish photo).
 */

import manifestJson from "@/lib/dishImageManifest.json";

export const HERO_FOOD_IMAGE = "/images/hero-spread.jpg";

interface VerifiedDishMeta {
  image: string;
  alt: string;
  status: string;
  source: string;
  category: string;
  shared_group?: string;
}

interface RestaurantCoverMeta {
  image: string;
  alt: string;
  cuisine: string;
}

interface DishImageManifest {
  dishes_by_base: Record<string, VerifiedDishMeta>;
  unverified_categories: Record<string, string>;
  dish_id_map: Record<string, string>;
  restaurant_id_map: Record<string, RestaurantCoverMeta>;
}

const MANIFEST = manifestJson as DishImageManifest;

export interface ResolvedFoodImage {
  src: string | null;
  alt: string;
  category: string;
  isVerified: boolean;
  status: "dataset" | "verified_exact" | "verified_exact_variant" | "verified_close" | "placeholder";
}

export const CATEGORY_CARDS: {
  key: string;
  label: string;
  cuisineParam: string;
  image: string;
}[] = [
  { key: "all", label: "All Food", cuisineParam: "", image: "/images/hero-spread.jpg" },
  { key: "biryani", label: "Biryani", cuisineParam: "Biryani", image: "/images/dishes/hyderabadi-chicken-biryani.jpg" },
  { key: "south-indian", label: "South Indian", cuisineParam: "South Indian", image: "/images/dishes/masala-dosa.jpg" },
  { key: "north-indian", label: "North Indian", cuisineParam: "North Indian", image: "/images/dishes/paneer-butter-masala.jpg" },
  { key: "chinese", label: "Chinese", cuisineParam: "Chinese", image: "/images/dishes/veg-hakka-noodles.jpg" },
  { key: "street-food", label: "Street Food", cuisineParam: "Street Food", image: "/images/dishes/pav-bhaji.jpg" },
  { key: "seafood", label: "Seafood", cuisineParam: "Seafood", image: "/images/dishes/prawn-curry.jpg" },
  { key: "healthy", label: "Healthy", cuisineParam: "Healthy", image: "/images/dishes/quinoa-salad.jpg" },
  { key: "desserts", label: "Desserts", cuisineParam: "Desserts", image: "/images/dishes/gulab-jamun.jpg" },
  { key: "chaat", label: "Chaat", cuisineParam: "Street Food", image: "/images/dishes/pani-puri.jpg" },
];

const CUISINE_POOLS: Record<string, string[]> = {
  biryani: [
    "/images/dishes/hyderabadi-chicken-biryani.jpg",
    "/images/dishes/veg-dum-biryani.jpg",
    "/images/dishes/mutton-biryani.jpg",
  ],
  "south indian": [
    "/images/dishes/masala-dosa.jpg",
    "/images/dishes/idli-sambar.jpg",
    "/images/dishes/medu-vada.jpg",
  ],
  "north indian": [
    "/images/dishes/paneer-butter-masala.jpg",
    "/images/dishes/butter-chicken.jpg",
    "/images/dishes/kadai-paneer.jpg",
    "/images/dishes/dal-fry.jpg",
    "/images/dishes/rogan-josh.jpg",
  ],
  chinese: [
    "/images/dishes/veg-hakka-noodles.jpg",
    "/images/dishes/kung-pao-chicken.jpg",
    "/images/dishes/egg-fried-rice.jpg",
  ],
  "street food": [
    "/images/dishes/pav-bhaji.jpg",
    "/images/dishes/pani-puri.jpg",
  ],
  seafood: [
    "/images/dishes/prawn-curry.jpg",
    "/images/dishes/fish-fry.jpg",
  ],
  healthy: [
    "/images/dishes/quinoa-salad.jpg",
    "/images/dishes/grilled-chicken-bowl.jpg",
  ],
  desserts: [
    "/images/dishes/gulab-jamun.jpg",
    "/images/dishes/rasmalai.jpg",
    "/images/dishes/chocolate-brownie.jpg",
    "/images/dishes/fruit-custard.jpg",
  ],
};

function normalizeDishName(name: string): string {
  const base = name.trim().replace(/(?:\s*\([^)]*\))+\s*$/, "");
  return base.replace(/\s+/g, " ").toLowerCase().trim();
}

function stableHash(seed: string | number): number {
  const str = String(seed);
  let hash = 0;
  for (let i = 0; i < str.length; i++) {
    hash = (hash * 31 + str.charCodeAt(i)) >>> 0;
  }
  return hash;
}

function isValidImageUrl(url: string | null | undefined): url is string {
  if (!url) return false;
  const trimmed = url.trim();
  return (
    trimmed.startsWith("/images/") ||
    trimmed.startsWith("https://") ||
    trimmed.startsWith("http://")
  );
}

/**
 * Resolve the exact visually verified image for a dish record.
 * Never returns an unrelated dish photograph.
 */
export function resolveDishImage(dish: {
  external_id?: string | null;
  name: string;
  image_url?: string | null;
  cuisine?: string | null;
}): ResolvedFoodImage {
  // 1. Original dataset / API image URL if present
  if (isValidImageUrl(dish.image_url)) {
    return {
      src: dish.image_url.trim(),
      alt: dish.name,
      category: dish.cuisine || inferCategoryLabel(dish.name),
      isVerified: true,
      status: "dataset",
    };
  }

  // 2. Stable mapping by external dish ID (D0001..D3000)
  const extId = dish.external_id?.trim().toUpperCase();
  if (extId && extId in MANIFEST.dish_id_map) {
    const baseKey = MANIFEST.dish_id_map[extId];
    const meta = MANIFEST.dishes_by_base[baseKey];
    if (meta) {
      return {
        src: meta.image,
        alt: `${dish.name} — ${meta.alt}`,
        category: meta.category,
        isVerified: true,
        status: meta.status as ResolvedFoodImage["status"],
      };
    }
  }

  // 3. Normalized base dish name fallback (for cart/order snapshots lacking external_id)
  const norm = normalizeDishName(dish.name);
  if (norm in MANIFEST.dishes_by_base) {
    const meta = MANIFEST.dishes_by_base[norm];
    return {
      src: meta.image,
      alt: `${dish.name} — ${meta.alt}`,
      category: meta.category,
      isVerified: true,
      status: meta.status as ResolvedFoodImage["status"],
    };
  }

  // 4. Honest neutral placeholder (do NOT display an unrelated dish photo)
  const category =
    MANIFEST.unverified_categories[norm] ||
    dish.cuisine ||
    inferCategoryLabel(dish.name);

  return {
    src: null,
    alt: dish.name,
    category,
    isVerified: false,
    status: "placeholder",
  };
}

/**
 * Return a cuisine-accurate cover photo mapped deterministically by restaurant external_id.
 */
export function resolveRestaurantImage(restaurant: {
  external_id?: string | null;
  id?: number | string | null;
  name: string;
  cuisine?: string | null;
}): { src: string | null; alt: string } {
  const extId = restaurant.external_id?.trim().toUpperCase();
  if (extId && extId in MANIFEST.restaurant_id_map) {
    const meta = MANIFEST.restaurant_id_map[extId];
    return { src: meta.image, alt: meta.alt };
  }

  // Fallback for integer-only restaurant IDs (e.g. Orders history)
  if (restaurant.id !== undefined && restaurant.id !== null) {
    const numericId = Number(restaurant.id);
    if (!Number.isNaN(numericId) && numericId > 0) {
      const candidateKey = `R${String(numericId).padStart(3, "0")}`;
      if (candidateKey in MANIFEST.restaurant_id_map) {
        const meta = MANIFEST.restaurant_id_map[candidateKey];
        return { src: meta.image, alt: meta.alt };
      }
    }
  }

  const cuisineKey = restaurant.cuisine?.trim().toLowerCase() || "";
  const pool = CUISINE_POOLS[cuisineKey];
  if (pool && pool.length > 0) {
    const seed = restaurant.external_id || restaurant.id || restaurant.name;
    return {
      src: pool[stableHash(seed) % pool.length],
      alt: `${restaurant.name} — ${restaurant.cuisine} cuisine`,
    };
  }

  return { src: null, alt: restaurant.name };
}

/** Format numeric or textual spice levels into a friendly label + flame count. */
export function getSpiceInfo(spiceLevel: string | number): {
  label: string;
  flames: number;
} {
  const num = Number(spiceLevel);
  if (!Number.isNaN(num)) {
    if (num <= 0) return { label: "No spice", flames: 0 };
    if (num === 1) return { label: "Mild", flames: 1 };
    if (num === 2) return { label: "Medium", flames: 2 };
    if (num === 3) return { label: "Zesty", flames: 3 };
    if (num === 4) return { label: "Spicy", flames: 4 };
    return { label: "Fiery", flames: 5 };
  }
  const low = String(spiceLevel).toLowerCase();
  if (low.includes("hot") || low.includes("spicy")) return { label: "Spicy", flames: 4 };
  if (low.includes("mild")) return { label: "Mild", flames: 1 };
  return { label: "Medium", flames: 2 };
}

function inferCategoryLabel(dishName: string): string {
  const low = dishName.toLowerCase();
  if (low.includes("biryani")) return "Biryani";
  if (low.includes("dosa") || low.includes("idli") || low.includes("vada") || low.includes("upma") || low.includes("lemon rice"))
    return "South Indian";
  if (low.includes("brownie") || low.includes("gulab") || low.includes("rasmalai") || low.includes("custard") || low.includes("chikki"))
    return "Desserts";
  if (low.includes("prawn") || low.includes("crab") || low.includes("fish"))
    return "Seafood";
  if (low.includes("salad") || low.includes("quinoa") || low.includes("sprouts") || low.includes("bowl") || low.includes("khichdi"))
    return "Healthy";
  if (low.includes("noodle") || low.includes("fried rice") || low.includes("manchurian") || low.includes("kung pao") || low.includes("chilli"))
    return "Chinese";
  if (low.includes("pani puri") || low.includes("bhel") || low.includes("pav") || low.includes("dabeli") || low.includes("chaat") || low.includes("roll"))
    return "Street Food";
  return "North Indian";
}

/** Infer a clean menu section group from a dish name for rich menu layouts. */
export function categorizeDish(dishName: string): string {
  const low = dishName.toLowerCase();
  if (low.includes("biryani")) return "Biryani";
  if (low.includes("dosa") || low.includes("idli") || low.includes("vada") || low.includes("upma"))
    return "South Indian Classics";
  if (low.includes("brownie") || low.includes("gulab") || low.includes("rasmalai") || low.includes("custard") || low.includes("chikki"))
    return "Desserts & Sweets";
  if (low.includes("prawn") || low.includes("crab") || low.includes("fish"))
    return "Seafood Specials";
  if (low.includes("salad") || low.includes("quinoa") || low.includes("sprouts") || low.includes("bowl") || low.includes("khichdi"))
    return "Healthy Bowls";
  if (low.includes("noodle") || low.includes("fried rice") || low.includes("manchurian") || low.includes("kung pao") || low.includes("chilli"))
    return "Indo-Chinese";
  if (low.includes("pani puri") || low.includes("bhel") || low.includes("pav") || low.includes("dabeli") || low.includes("chaat") || low.includes("roll"))
    return "Street Food & Chaat";
  return "Main Course";
}
