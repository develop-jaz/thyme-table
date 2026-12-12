import type { PlanResponse, PlanningRequest } from '@/types/plan';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL;

const samplePlan: PlanResponse = {
  summary: {
    total: 86.42,
    remaining: 13.58,
    stops: 2,
    meals: 18,
    calories: 2020,
    protein: 91,
  },
  stores: [
    {
      id: 'market-basket',
      name: 'Market Basket',
      address: '1840 N Damen Ave',
      distance: '1.4 mi away',
      subtotal: 54.18,
      items: [
        { id: 'chicken', name: 'Boneless chicken thighs', quantity: '2 lb family pack', price: 11.98, category: 'Protein' },
        { id: 'eggs', name: 'Free-range eggs', quantity: '1 dozen', price: 4.99, category: 'Protein' },
        { id: 'rice', name: 'Brown rice', quantity: '2 lb bag', price: 3.49, category: 'Pantry' },
        { id: 'greens', name: 'Baby spinach', quantity: '10 oz bag', price: 3.99, category: 'Produce' },
        { id: 'sweet-potatoes', name: 'Sweet potatoes', quantity: '3 medium', price: 3.25, category: 'Produce' },
        { id: 'yogurt', name: 'Plain Greek yogurt', quantity: '32 oz tub', price: 6.49, category: 'Dairy' },
        { id: 'lemons', name: 'Lemons', quantity: '4 count', price: 2.79, category: 'Produce' },
        { id: 'tortillas', name: 'Whole wheat tortillas', quantity: '10 count', price: 3.19, category: 'Bakery' },
        { id: 'beans', name: 'Black beans', quantity: '2 cans', price: 2.38, category: 'Pantry' },
        { id: 'oats', name: 'Old-fashioned oats', quantity: '18 oz canister', price: 3.19, category: 'Pantry' },
        { id: 'olive-oil', name: 'Olive oil', quantity: 'Already have', price: 0, category: 'Pantry', inPantry: true },
      ],
    },
    {
      id: 'green-grocer',
      name: 'Green Grocer',
      address: '932 W Armitage Ave',
      distance: '2.1 mi away',
      subtotal: 32.24,
      items: [
        { id: 'tomatoes', name: 'Cherry tomatoes', quantity: '1 pint', price: 4.49, category: 'Produce' },
        { id: 'avocados', name: 'Avocados', quantity: '3 count', price: 4.50, category: 'Produce' },
        { id: 'onions', name: 'Yellow onions', quantity: '3 lb bag', price: 2.99, category: 'Produce' },
        { id: 'broccoli', name: 'Broccoli crowns', quantity: '2 crowns', price: 4.49, category: 'Produce' },
        { id: 'apples', name: 'Honeycrisp apples', quantity: '3 lb bag', price: 7.99, category: 'Produce' },
        { id: 'feta', name: 'Crumbled feta', quantity: '6 oz tub', price: 4.99, category: 'Dairy' },
        { id: 'cilantro', name: 'Fresh cilantro', quantity: '1 bunch', price: 1.49, category: 'Produce' },
        { id: 'garlic', name: 'Garlic', quantity: '1 bulb', price: 1.29, category: 'Produce' },
      ],
    },
  ],
  meals: [
    { id: 'mon-breakfast', day: 'Monday', date: 'Jun 16', type: 'Breakfast', name: 'Berry almond overnight oats', ingredients: ['oats', 'Greek yogurt', 'apples'], calories: 410, protein: 21 },
    { id: 'mon-lunch', day: 'Monday', date: 'Jun 16', type: 'Lunch', name: 'Lemony chicken grain bowl', ingredients: ['chicken thighs', 'brown rice', 'spinach', 'lemon'], calories: 560, protein: 39 },
    { id: 'mon-dinner', day: 'Monday', date: 'Jun 16', type: 'Dinner', name: 'Sheet-pan chicken & sweet potatoes', ingredients: ['chicken thighs', 'sweet potatoes', 'broccoli'], calories: 620, protein: 42 },
    { id: 'tue-breakfast', day: 'Tuesday', date: 'Jun 17', type: 'Breakfast', name: 'Savory spinach egg tacos', ingredients: ['eggs', 'spinach', 'tortillas', 'feta'], calories: 390, protein: 24 },
    { id: 'tue-lunch', day: 'Tuesday', date: 'Jun 17', type: 'Lunch', name: 'Smoky black bean salad', ingredients: ['black beans', 'tomatoes', 'avocado', 'cilantro'], calories: 480, protein: 18 },
    { id: 'tue-dinner', day: 'Tuesday', date: 'Jun 17', type: 'Dinner', name: 'Crispy lemon chicken wraps', ingredients: ['chicken thighs', 'tortillas', 'spinach', 'yogurt'], calories: 590, protein: 37 },
    { id: 'wed-breakfast', day: 'Wednesday', date: 'Jun 18', type: 'Breakfast', name: 'Apple cinnamon yogurt bowl', ingredients: ['Greek yogurt', 'apples', 'oats'], calories: 370, protein: 20 },
    { id: 'wed-lunch', day: 'Wednesday', date: 'Jun 18', type: 'Lunch', name: 'Leftover sheet-pan plate', ingredients: ['chicken thighs', 'sweet potatoes', 'broccoli'], calories: 520, protein: 36 },
    { id: 'wed-dinner', day: 'Wednesday', date: 'Jun 18', type: 'Dinner', name: 'Tomato feta rice skillet', ingredients: ['brown rice', 'tomatoes', 'feta', 'onions'], calories: 570, protein: 19 },
  ],
  pantry: [
    { id: 'pantry-oil', name: 'Olive oil', quantity: 'about 1 cup', usedIn: ['Sheet-pan chicken', 'Tomato feta rice'] },
    { id: 'pantry-spices', name: 'Smoked paprika', quantity: 'half jar', usedIn: ['Black bean salad', 'Chicken wraps'] },
    { id: 'pantry-vinegar', name: 'Apple cider vinegar', quantity: 'about 3 tbsp', usedIn: ['Black bean salad'] },
  ],
  alternatives: [
    { id: 'one-stop', label: 'One-stop save', total: 94.70, stores: 1, distance: '1.4 mi total', fit: '96% goal fit', note: 'A little more at checkout, but everything is at Market Basket.' },
    { id: 'lowest-price', label: 'Lowest price', total: 82.10, stores: 3, distance: '5.8 mi total', fit: '92% goal fit', note: 'Saves $4.32, but adds one extra stop and longer travel.' },
  ],
  interpretedPreferences: ['High-protein', 'No shellfish', 'Weeknight-friendly', 'Uses your olive oil + spices'],
  priceStatus: 'illustrative',
};

export function getPreviewPlan(): PlanResponse {
  return samplePlan;
}

const POLL_MS = 2500;
const MAX_WAIT_MS = 20 * 60 * 1000;

interface JobStatus {
  status: 'running' | 'done' | 'error';
  progress: string[];
  plan?: PlanResponse;
  error?: { stage: string; message: string };
}

async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body?.detail === 'string') return body.detail;
  } catch { /* fall through */ }
  return 'The planning service could not build a plan.';
}

/** With VITE_API_BASE_URL unset this returns the labeled sample plan (offline demo). Otherwise it starts a job and polls it. */
export async function buildPlan(request: PlanningRequest, onProgress?: (messages: string[]) => void): Promise<PlanResponse> {
  if (!API_BASE_URL) {
    await new Promise<void>((resolve) => window.setTimeout(resolve, 900));
    return samplePlan;
  }

  const start = await fetch(`${API_BASE_URL}/plans`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  });
  if (!start.ok) throw new Error(await readError(start));
  const { jobId } = (await start.json()) as { jobId: string };

  const deadline = Date.now() + MAX_WAIT_MS;
  while (Date.now() < deadline) {
    await new Promise<void>((resolve) => window.setTimeout(resolve, POLL_MS));
    const poll = await fetch(`${API_BASE_URL}/plans/${jobId}`);
    if (!poll.ok) throw new Error(await readError(poll));
    const job = (await poll.json()) as JobStatus;
    onProgress?.(job.progress);
    if (job.status === 'done' && job.plan) return job.plan;
    if (job.status === 'error') throw new Error(job.error?.message ?? 'The planning service could not build a plan.');
  }
  throw new Error('Planning is taking longer than expected. Please try again.');
}
