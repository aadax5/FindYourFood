export const categoryLabels = {
  main_course: "Main course",
  dessert: "Dessert",
  drink: "Drink",
  snack: "Snack",
  starter: "Starter",
  other: "Other",
} as const;

export const rankings = {
  best_balanced: "Best balanced",
  cheapest: "Cheapest",
  fewest_stops: "Fewest stops",
  closest: "Closest",
} as const;

export type Category = keyof typeof categoryLabels;
export type Ranking = keyof typeof rankings;
export type Diet = "any" | "vegetarian" | "non_vegetarian";
export type SourceMode = "auto" | "live" | "demo";
export type DataSource = Exclude<SourceMode, "auto">;

export interface Coordinates {
  latitude: number;
  longitude: number;
}

export interface DemoArea extends Coordinates {
  id: string;
  name: string;
}

export interface ComboRequest {
  budget_inr: string;
  location: Coordinates;
  radius_m: number;
  categories: Category[];
  dietary_preference: Diet;
  max_restaurants: number;
  source_mode: SourceMode;
  allow_partial: boolean;
  limit?: number;
}

export interface Restaurant {
  id: string;
  name: string;
  latitude: number | null;
  longitude: number | null;
  address: string | null;
  distance_m: number | null;
  source_url: string | null;
}

export interface MenuItem {
  id: string;
  restaurant_id: string;
  name: string;
  category: Category;
  price_paise: number;
  menu_updated_at: string | null;
}

export interface Combo {
  id: string;
  total_paise: number;
  remaining_paise: number;
  restaurant_count: number;
  source_mode: DataSource;
  restaurants: Restaurant[];
  items: MenuItem[];
  is_complete: boolean;
  missing_categories: Category[];
}

export interface ComboResponse {
  source_mode: DataSource;
  notice: string;
  demo_area: DemoArea | null;
  restaurants: Restaurant[];
  search_location: Coordinates;
  lowest_prices_paise: Record<string, number>;
  results: Combo[];
  partial_results: Combo[];
  orderings: Partial<Record<Ranking, string[]>>;
  partial_orderings: Partial<Record<Ranking, string[]>>;
  empty_reason: string | null;
  walking_routes_enabled?: boolean;
}

export interface WalkingRoute {
  distance_m: number;
  duration_s: number;
  path: Coordinates[];
}
