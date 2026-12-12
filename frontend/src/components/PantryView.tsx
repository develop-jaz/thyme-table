import { Check, Minus, Plus, RefreshCw, Wheat } from 'lucide-react';
import { useState } from 'react';
import type { PantryItem } from '@/types/plan';

interface PantryViewProps {
  items: PantryItem[];
}

export function PantryView({ items }: PantryViewProps) {
  const [quantities, setQuantities] = useState<Record<string, number>>(() => Object.fromEntries(items.map((item) => [item.id, 1])));

  const adjust = (id: string, delta: number) => setQuantities((current) => ({ ...current, [id]: Math.max(0, (current[id] ?? 0) + delta) }));

  return <div className="results-stack"><div className="section-heading-row"><div><div className="eyebrow">Use what you have</div><h2 className="page-heading">Your pantry, put to work</h2></div><button className="secondary-button" type="button"><RefreshCw size={16} /> Regenerate plan</button></div><p className="section-intro">We found a few staples to carry into this week&apos;s meals. Update what&apos;s left and we&apos;ll keep the next basket honest.</p><div className="pantry-banner"><div className="pantry-banner__icon"><Wheat size={25} /></div><div><strong>{items.length} {items.length === 1 ? 'ingredient' : 'ingredients'} from your pantry</strong><span>Counted toward this week&apos;s meals, so we only priced what you still need.</span></div></div><div className="pantry-list">{items.map((item) => <div className="pantry-row" key={item.id}><span className="pantry-check"><Check size={15} /></span><div className="pantry-row__name"><strong>{item.name}</strong><span>Used in {item.usedIn.join(' and ')}</span></div><div className="quantity-control"><button type="button" onClick={() => adjust(item.id, -1)} aria-label={`Decrease ${item.name}`}><Minus size={15} /></button><span>{quantities[item.id]} <small>left</small></span><button type="button" onClick={() => adjust(item.id, 1)} aria-label={`Increase ${item.name}`}><Plus size={15} /></button></div></div>)}</div><button className="outline-button" type="button">Add pantry item <Plus size={16} /></button></div>;
}
