export type DietType = "veg" | "nonveg" | "jain" | "eggetarian";

export interface UserProfile {
  user_id: number;
  name: string;
  email: string;
  address: string;
  city: string;
  latitude: number | null;
  longitude: number | null;
  diet: DietType;
  allergens: string[];
  default_budget: number | null;
  updated_at: string;
}

export interface User {
  id: number;
  name: string;
  email: string;
  is_eval_user: boolean;
  created_at: string;
  profile: UserProfile;
}

export interface AuthResponse {
  token: string;
  token_type: string;
  user: User;
}

export interface ETA {
  prep_time_minutes: number;
  distance_km: number | null;
  travel_time_minutes: number | null;
  eta_minutes: number | null;
  eta_source: string;
}

export interface Restaurant {
  id: number;
  external_id: string | null;
  name: string;
  description: string;
  cuisine: string;
  city: string;
  latitude: number;
  longitude: number;
  rating: number;
  is_open: boolean;
  opening_hours: string;
  average_prep_time: number;
  eta: ETA;
  min_dish_price: number | null;
  matching_dishes_count: number | null;
}

export interface Dish {
  id: number;
  dish_id?: number;
  external_id: string | null;
  restaurant_id: number;
  restaurant_name?: string;
  restaurant_external_id?: string | null;
  eta_minutes?: number | null;
  name: string;
  description: string;
  price: number;
  is_veg: boolean;
  contains_egg: boolean;
  is_jain_friendly: boolean;
  spice_level: string | number;
  allergens: string[];
  prep_time: number;
  rating: number;
  availability: boolean;
}

export interface RestaurantMenuResponse {
  restaurant: Restaurant;
  items: Dish[];
  total: number;
}

export interface CartItem {
  id: number;
  item_id?: number;
  dish_id: number;
  dish_external_id?: string | null;
  dish_name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
  is_veg: boolean;
  is_jain_friendly: boolean;
  allergens: string[];
  prep_time: number;
  availability: boolean;
}

export interface Cart {
  id: number | null;
  restaurant_id: number | null;
  restaurant_external_id?: string | null;
  restaurant_name: string | null;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  total: number;
  estimated_eta_minutes: number | null;
  distance_km: number | null;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  restaurant_id: number;
  restaurant_name: string;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  total: number;
  delivery_eta_minutes: number | null;
  distance_km: number | null;
  delivery_instructions: string;
  confirmation_required: boolean;
  high_value_confirmation_required: boolean;
}

export interface OrderItem {
  id?: number;
  dish_id: number | null;
  dish_external_id?: string | null;
  dish_name_snapshot?: string;
  dish_name?: string;
  unit_price_snapshot?: number;
  unit_price?: number;
  quantity: number;
  line_total_snapshot?: number;
  line_total?: number;
}

export interface Order {
  id: number;
  order_id?: number;
  restaurant_id: number | null;
  restaurant_external_id?: string | null;
  restaurant_name_snapshot?: string;
  restaurant_name?: string;
  status: string;
  delivery_address: string;
  subtotal: number;
  delivery_fee: number;
  total: number;
  estimated_eta_minutes: number | null;
  distance_km: number | null;
  status_updated_at: string;
  created_at: string;
  items: OrderItem[];
}

export interface ToolCallTrace {
  tool: string;
  arguments: Record<string, unknown>;
  is_error: boolean;
  duration_ms: number;
  summary: string;
  error: string | null;
}

export interface ChatStatus {
  mode: "llm" | "deterministic_demo";
  provider: string | null;
  model: string | null;
  description: string;
}

export interface ChatResponse {
  session_id: string;
  reply: string;
  mode: "llm" | "deterministic_demo";
  provider: string | null;
  model: string | null;
  tool_calls: ToolCallTrace[];
  recommendations: Dish[];
  cart: Cart | null;
  pending_confirmation: OrderPreview | null;
  order: Order | null;
  warnings: string[];
}

export interface PreferenceMemory {
  user_id: number;
  total_completed_or_active_orders: number;
  favourite_restaurants: {
    restaurant_id: number | null;
    restaurant_name: string;
    order_count: number;
  }[];
  frequent_dishes: {
    dish_external_id: string | null;
    dish_name: string;
    restaurant_id: number | null;
    restaurant_name: string;
    total_quantity: number;
  }[];
  preferred_spice_level: number | null;
  preferred_spice_label: string | null;
  spending_range: { min: number; max: number; average: number } | null;
  diet: DietType;
  allergens: string[];
  default_budget: number | null;
  usual_suggestion: string | null;
}

export interface GroupParticipant {
  id: number;
  user_id: number;
  display_name: string;
  diet: DietType;
  allergens: string[];
  is_owner: boolean;
}

export interface GroupItem {
  id: number;
  participant_id: number;
  participant_user_id: number;
  participant_name: string;
  dish_id: number;
  dish_external_id: string | null;
  dish_name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
  is_veg: boolean;
  is_jain_friendly: boolean;
  allergens: string[];
  can_remove: boolean;
}

export interface GroupOrder {
  id: number;
  share_token: string;
  share_path: string;
  title: string;
  owner_id: number;
  is_owner: boolean;
  restaurant_id: number | null;
  restaurant_external_id: string | null;
  restaurant_name: string | null;
  status: string;
  order_id: number | null;
  expires_at: string;
  participants: GroupParticipant[];
  items: GroupItem[];
  subtotal: number;
  delivery_fee: number;
  total: number;
  high_value_confirmation_required: boolean;
  warnings: string[];
}

export interface GroupOrderPreview {
  confirmation_id: string;
  expires_at: string;
  group: GroupOrder;
  confirmation_required: boolean;
  high_value_confirmation_required: boolean;
}

export interface ContextualRecommendationItem extends Dish {
  cuisine: string;
  reasons: string[];
}

export interface ContextualRecommendationsResponse {
  meal_slot: string;
  meal_label: string;
  headline: string;
  city: string;
  diet: DietType;
  allergens_excluded: string[];
  budget: number | null;
  weather: { condition: string; temp_c: number | null; city: string } | null;
  weather_status: "live" | "not_configured" | "unavailable";
  items: ContextualRecommendationItem[];
  usual_suggestion: string | null;
}

export const CITIES = [
  "Bengaluru",
  "Chennai",
  "Delhi",
  "Hyderabad",
  "Mumbai",
  "Pune",
] as const;

export const CUISINES = [
  "South Indian",
  "North Indian",
  "Biryani",
  "Chinese",
  "Street Food",
  "Healthy",
  "Desserts",
  "Seafood",
] as const;

export const ALLERGEN_OPTIONS = [
  { value: "peanut", label: "Peanuts" },
  { value: "tree_nut", label: "Tree Nuts" },
  { value: "dairy", label: "Dairy" },
  { value: "gluten", label: "Gluten" },
  { value: "soy", label: "Soy" },
  { value: "egg", label: "Egg" },
  { value: "shellfish", label: "Shellfish" },
] as const;
