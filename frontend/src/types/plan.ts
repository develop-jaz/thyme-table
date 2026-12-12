export type ShoppingPriority = 'lowest-price' | 'fewest-stops' | 'balanced';

export interface PlanningRequest {
  budget: number;
  days: number;
  people: number;
  calories?: number;
  protein?: number;
  location: string;
  maxStores: number;
  preferences: string;
  pantry: string;
  priority: ShoppingPriority;
}

export interface PlanSummary {
  total: number;
  remaining: number;
  stops: number;
  meals: number;
  calories?: number;
  protein?: number;
}

export interface GroceryItem {
  id: string;
  name: string;
  quantity: string;
  price: number;
  inPantry?: boolean;
  category: string;
  /** Page the price was read from (may be a search/category page, not a product page). */
  sourceUrl?: string;
  /** published | cached (Nh old) — never 'live'. */
  priceLabel?: string;
  locationScope?: string;
  retrievedAt?: string;
}

export interface StorePlan {
  id: string;
  name: string;
  address: string;
  distance: string;
  subtotal: number;
  items: GroceryItem[];
}

export interface Meal {
  id: string;
  day: string;
  date: string;
  type: 'Breakfast' | 'Lunch' | 'Dinner';
  name: string;
  ingredients: string[];
  calories: number;
  protein: number;
  instructions?: string;
}

export interface PantryItem {
  id: string;
  name: string;
  quantity: string;
  usedIn: string[];
}

export interface AlternativePlan {
  id: string;
  label: string;
  total: number;
  stores: number;
  distance: string;
  fit: string;
  note: string;
}

export interface PlanResponse {
  summary: PlanSummary;
  stores: StorePlan[];
  meals: Meal[];
  pantry: PantryItem[];
  alternatives: AlternativePlan[];
  interpretedPreferences: string[];
  priceStatus: 'illustrative' | 'estimated' | 'cached' | 'published' | 'verified';
  warnings?: string[];
  notes?: string[];
  catalogRetrievedAt?: string;
  zip?: string;
}
