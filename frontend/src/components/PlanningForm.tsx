import { ArrowRight, CalendarDays, CircleDollarSign, MapPin, Users } from 'lucide-react';
import type { PlanningRequest, ShoppingPriority } from '@/types/plan';

interface PlanningFormProps {
  value: PlanningRequest;
  onChange: (value: PlanningRequest) => void;
  onSubmit: () => void;
  isLoading: boolean;
}

const priorities: { value: ShoppingPriority; label: string; description: string }[] = [
  { value: 'lowest-price', label: 'Spend less', description: 'Stretch your budget furthest' },
  { value: 'fewest-stops', label: 'Keep it simple', description: 'Get it all in fewer stops' },
  { value: 'balanced', label: 'Find the sweet spot', description: 'Balance cost and convenience' },
];

export function PlanningForm({ value, onChange, onSubmit, isLoading }: PlanningFormProps) {
  const update = <K extends keyof PlanningRequest>(key: K, nextValue: PlanningRequest[K]) => {
    onChange({ ...value, [key]: nextValue });
  };

  return (
    <form className="planning-card" onSubmit={(event) => { event.preventDefault(); onSubmit(); }}>
      <div className="card-kicker"><span className="kicker-dot" /> Your weekly brief</div>
      <div className="planning-card__header">
        <div>
          <h2>Let&apos;s make a grocery plan.</h2>
          <p>A few details in, a smarter basket out.</p>
        </div>
        <div className="sticker">takes 2 min</div>
      </div>

      <div className="form-section">
        <div className="section-label">Your household</div>
        <div className="field-grid field-grid--three">
          <label className="field">
            <span className="field__icon"><CircleDollarSign size={16} /></span>
            <span className="field__label">Weekly budget</span>
            <span className="field__control"><span>$</span><input type="number" min="1" value={value.budget} onChange={(event) => update('budget', Number(event.target.value))} /></span>
          </label>
          <label className="field">
            <span className="field__icon"><CalendarDays size={16} /></span>
            <span className="field__label">Days to plan</span>
            <select value={value.days} onChange={(event) => update('days', Number(event.target.value))}><option value="3">3 days</option><option value="5">5 days</option><option value="7">7 days</option></select>
          </label>
          <label className="field">
            <span className="field__icon"><Users size={16} /></span>
            <span className="field__label">People</span>
            <select value={value.people} onChange={(event) => update('people', Number(event.target.value))}><option value="1">1 person</option><option value="2">2 people</option><option value="3">3 people</option><option value="4">4 people</option></select>
          </label>
        </div>
        <div className="field-grid field-grid--three field-grid--secondary">
          <label className="field field--optional"><span className="field__label">Daily calories <em>optional</em></span><input type="number" placeholder="e.g. 2,000" value={value.calories ?? ''} onChange={(event) => update('calories', event.target.value ? Number(event.target.value) : undefined)} /></label>
          <label className="field field--optional"><span className="field__label">Daily protein <em>optional</em></span><span className="field__control"><input type="number" placeholder="e.g. 90" value={value.protein ?? ''} onChange={(event) => update('protein', event.target.value ? Number(event.target.value) : undefined)} /><span>g</span></span></label>
          <label className="field"><span className="field__label">Max. store stops</span><select value={value.maxStores} onChange={(event) => update('maxStores', Number(event.target.value))}><option value="1">1 stop</option><option value="2">2 stops</option><option value="3">3 stops</option></select></label>
        </div>
      </div>

      <div className="form-section">
        <div className="section-label">Make it yours</div>
        <label className="field field--full"><span className="field__icon"><MapPin size={16} /></span><span className="field__label">Where do you shop?</span><input value={value.location} onChange={(event) => update('location', event.target.value)} placeholder="NYC ZIP code, e.g. 10025" /></label>
        <label className="field field--full"><span className="field__label">Any food preferences or no-go&apos;s?</span><textarea value={value.preferences} onChange={(event) => update('preferences', event.target.value)} placeholder="e.g. high-protein, no shellfish, quick weeknight dinners" rows={2} /></label>
        <label className="field field--full"><span className="field__label">What&apos;s already in your pantry?</span><textarea value={value.pantry} onChange={(event) => update('pantry', event.target.value)} placeholder="e.g. olive oil, rice, smoked paprika" rows={2} /></label>
      </div>

      <div className="form-section form-section--last">
        <div className="section-label">What matters most?</div>
        <div className="priority-grid">{priorities.map((priority) => <button type="button" className={`priority-option ${value.priority === priority.value ? 'priority-option--selected' : ''}`} key={priority.value} onClick={() => update('priority', priority.value)}><span className="priority-option__radio" /><span><strong>{priority.label}</strong><small>{priority.description}</small></span></button>)}</div>
      </div>

      <button className="primary-button" type="submit" disabled={isLoading}>{isLoading ? <><span className="button-loader" />Building your plan...</> : <>Build my plan <ArrowRight size={18} /></>}</button>
      <p className="form-note">Prices come from public grocery pages and search results (not live in-store prices), so they may differ at checkout. NYC ZIP codes only for now.</p>
    </form>
  );
}
