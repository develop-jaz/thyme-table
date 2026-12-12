import { Check, CircleHelp, Copy, Download, MapPin, Navigation, ShoppingBasket, Store, Tag } from 'lucide-react';
import { useState } from 'react';
import type { PlanResponse } from '@/types/plan';

interface ShoppingPlanViewProps {
  plan: PlanResponse;
  checkedItems: string[];
  onToggleItem: (id: string) => void;
}

export function ShoppingPlanView({ plan, checkedItems, onToggleItem }: ShoppingPlanViewProps) {
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'error'>('idle');
  const shoppingListText = createShoppingListText(plan, checkedItems);

  const copyList = async () => {
    if (!navigator.clipboard) {
      setCopyState('error');
      return;
    }

    try {
      await navigator.clipboard.writeText(shoppingListText);
      setCopyState('copied');
      window.setTimeout(() => setCopyState('idle'), 2200);
    } catch {
      setCopyState('error');
    }
  };

  const exportList = () => {
    const file = new Blob([shoppingListText], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(file);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'thyme-table-shopping-list.txt';
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="results-stack">
      <div className="section-heading-row"><div><div className="eyebrow">The main event</div><h2 className="page-heading">Your shopping plan</h2></div><div className="shopping-heading-side"><span className="price-status"><span className="status-dot" /> {plan.priceStatus} prices</span><div className="shopping-actions"><button className={`secondary-button ${copyState === 'copied' ? 'secondary-button--success' : ''}`} type="button" onClick={copyList} aria-live="polite">{copyState === 'copied' ? <Check size={15} /> : <Copy size={15} />}{copyState === 'copied' ? 'Copied' : copyState === 'error' ? 'Copy unavailable' : 'Copy list'}</button><button className="secondary-button" type="button" onClick={exportList}><Download size={15} /> Export .txt</button></div></div></div>
      <div className="summary-grid">
        <div className="summary-card summary-card--featured"><span className="summary-label">Estimated total</span><strong>${plan.summary.total.toFixed(2)}</strong><span className="summary-detail">of your target budget</span><div className="budget-bar"><span style={{ width: `${Math.round((plan.summary.total / (plan.summary.total + plan.summary.remaining)) * 100)}%` }} /></div><span className="budget-left">${plan.summary.remaining.toFixed(2)} left to flex</span></div>
        <div className="summary-card"><span className="summary-icon"><Store size={18} /></span><span className="summary-label">Stops</span><strong>{plan.summary.stops}</strong><span className="summary-detail">{plan.summary.stops === 1 ? "one-stop trip" : "store stops"}</span></div>
        <div className="summary-card"><span className="summary-icon summary-icon--orange"><ShoppingBasket size={18} /></span><span className="summary-label">Meals covered</span><strong>{plan.summary.meals}</strong><span className="summary-detail">for the week</span></div>
        <div className="summary-card"><span className="summary-icon summary-icon--berry"><Tag size={18} /></span><span className="summary-label">Daily average</span><strong>{plan.summary.calories} <small>cal</small></strong><span className="summary-detail">{plan.summary.protein}g protein</span></div>
      </div>

      <div className="transparency-note"><CircleHelp size={17} /><span><strong>How to read this:</strong> {plan.priceStatus === 'illustrative' ? 'These are sample prices for the offline preview.' : `Prices were read from public grocery pages and search results${plan.catalogRetrievedAt ? ` on ${new Date(plan.catalogRetrievedAt).toLocaleString()}` : ''}. They are "published" or "cached" prices, not live in-store prices, and may differ at checkout.`}{plan.warnings?.map((w) => <span key={w} className="plan-warning"><br />• {w}</span>)}{plan.notes?.map((n) => <span key={n} className="plan-warning"><br />• {n}</span>)}</span></div>

      <div className="store-list">{plan.stores.map((store, index) => <StoreCard key={store.id} store={store} index={index} checkedItems={checkedItems} onToggleItem={onToggleItem} />)}</div>

      <div className="alternative-card"><div className="section-heading-row section-heading-row--compact"><div><div className="eyebrow">Worth comparing</div><h3>Other ways to shop</h3></div><span className="compare-label">{plan.alternatives.length} {plan.alternatives.length === 1 ? 'alternative' : 'alternatives'}</span></div><div className="alternative-grid">{plan.alternatives.map((alternative) => <div className="alternative" key={alternative.id}><div className="alternative__top"><span className="alternative__label">{alternative.label}</span><strong>${alternative.total.toFixed(2)}</strong></div><div className="alternative__stats"><span>{alternative.stores} {alternative.stores === 1 ? 'store' : 'stores'}</span>{alternative.distance && <span>{alternative.distance}</span>}{alternative.fit && <span>{alternative.fit}</span>}</div><p>{alternative.note}</p></div>)}</div></div>
    </div>
  );
}

function createShoppingListText(plan: PlanResponse, checkedItems: string[]): string {
  const lines = [
    'THYME TABLE — SHOPPING LIST',
    `Estimated total: ${plan.summary.total.toFixed(2)}`,
    `Prices: ${plan.priceStatus}`,
    '',
  ];

  plan.stores.forEach((store) => {
    lines.push(`${store.name} — ${store.address}`);
    store.items.forEach((item) => {
      const marker = checkedItems.includes(item.id) ? '[x]' : '[ ]';
      const price = item.inPantry ? 'on hand' : `${item.price.toFixed(2)}`;
      lines.push(`${marker} ${item.name} — ${item.quantity} — ${price}`);
    });
    lines.push('');
  });

  return lines.join('\n').trim();
}

interface StoreCardProps {
  store: PlanResponse['stores'][number];
  index: number;
  checkedItems: string[];
  onToggleItem: (id: string) => void;
}

function StoreCard({ store, index, checkedItems, onToggleItem }: StoreCardProps) {
  return <section className="store-card"><div className="store-card__header"><div className="store-number">0{index + 1}</div><div className="store-info"><h3>{store.name}</h3><div><MapPin size={14} /> {store.address} <span className="store-dot" /> {store.distance}</div></div><div className="store-total"><span>Estimated subtotal</span><strong>${store.subtotal.toFixed(2)}</strong></div><button className="icon-button" type="button" aria-label={`Open directions to ${store.name}`}><Navigation size={17} /></button></div><div className="store-items">{store.items.map((item) => { const isChecked = checkedItems.includes(item.id); return <label className={`grocery-item ${isChecked ? 'grocery-item--checked' : ''} ${item.inPantry ? 'grocery-item--pantry' : ''}`} key={item.id}><input type="checkbox" checked={isChecked} onChange={() => onToggleItem(item.id)} /><span className="custom-checkbox">{isChecked && <Check size={13} strokeWidth={3} />}</span><span className="grocery-item__name"><strong>{item.name}</strong><small>{item.inPantry ? 'Already in your pantry' : item.quantity}{item.priceLabel && ` · ${item.priceLabel}`}{item.sourceUrl && <> · <a href={item.sourceUrl} target="_blank" rel="noreferrer" onClick={(event) => event.stopPropagation()}>price source</a></>}</small></span><span className="grocery-item__category">{item.category}</span><span className="grocery-item__price">{item.price ? `$${item.price.toFixed(2)}` : 'On hand'}</span></label>; })}</div></section>;
}
