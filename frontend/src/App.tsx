import { useState, type ReactNode } from 'react';
import { ArrowUpRight, ClipboardList, Leaf, Menu, PackageOpen, Sparkles, Utensils, X } from 'lucide-react';
import { BrandMark } from '@/components/BrandMark';
import { MealPlanView } from '@/components/MealPlanView';
import { PantryView } from '@/components/PantryView';
import { PlanningForm } from '@/components/PlanningForm';
import { ShoppingPlanView } from '@/components/ShoppingPlanView';
import { buildPlan, getPreviewPlan } from '@/lib/planApi';
import type { PlanResponse, PlanningRequest } from '@/types/plan';

type AppView = 'plan' | 'shopping' | 'meals' | 'pantry';

const initialRequest: PlanningRequest = {
  budget: 100,
  days: 5,
  people: 2,
  calories: 2000,
  protein: 90,
  location: '10025',
  maxStores: 2,
  preferences: 'High-protein, no shellfish, quick weeknight dinners',
  pantry: 'Olive oil, smoked paprika, apple cider vinegar',
  priority: 'balanced',
};

function App() {
  const [activeView, setActiveView] = useState<AppView>('plan');
  const [request, setRequest] = useState<PlanningRequest>(initialRequest);
  const [plan, setPlan] = useState<PlanResponse | null>(() => getPreviewPlan());
  const [checkedItems, setCheckedItems] = useState<string[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [progress, setProgress] = useState<string[]>([]);
  const [isMobileNavOpen, setIsMobileNavOpen] = useState(false);

  const handleBuildPlan = async () => {
    setIsLoading(true);
    setError(null);
    setProgress([]);
    try {
      const nextPlan = await buildPlan(request, setProgress);
      setPlan(nextPlan);
      setActiveView('shopping');
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Something went wrong while building your plan.');
    } finally {
      setIsLoading(false);
    }
  };

  const toggleItem = (id: string) => setCheckedItems((current) => current.includes(id) ? current.filter((itemId) => itemId !== id) : [...current, id]);

  const navigate = (view: AppView) => {
    setActiveView(view);
    setIsMobileNavOpen(false);
  };

  return <div className="app-shell">
    <aside className="sidebar">
      <BrandMark />
      <div className="sidebar-rule" />
      <nav className="main-nav" aria-label="Main navigation">
        <NavItem icon={<Sparkles size={18} />} label="Plan" active={activeView === 'plan'} onClick={() => navigate('plan')} />
        <NavItem icon={<ClipboardList size={18} />} label="Shopping list" active={activeView === 'shopping'} onClick={() => navigate('shopping')} />
        <NavItem icon={<Utensils size={18} />} label="Meal plan" active={activeView === 'meals'} onClick={() => navigate('meals')} />
        <NavItem icon={<PackageOpen size={18} />} label="Pantry" active={activeView === 'pantry'} onClick={() => navigate('pantry')} />
      </nav>
      <div className="sidebar-bottom"><div className="sidebar-tip"><span className="tip-sun"><Leaf size={15} /></span><strong>Small steps,<br />better meals.</strong><p>Your plan gets smarter as you shop.</p></div><div className="sidebar-footer"><span>THYME TABLE</span><span>v0.1 preview</span></div></div>
    </aside>

    <main className="main-content">
      <header className="topbar"><button className="mobile-menu" type="button" aria-label={isMobileNavOpen ? 'Close navigation' : 'Open navigation'} aria-expanded={isMobileNavOpen} aria-controls="mobile-navigation" onClick={() => setIsMobileNavOpen((isOpen) => !isOpen)}><Menu size={21} /></button><div className="breadcrumb"><span className="breadcrumb-home"><Leaf size={14} /></span><span>/</span><span>{activeView === 'plan' ? 'New plan' : activeView === 'shopping' ? 'Shopping list' : activeView === 'meals' ? 'Meal plan' : 'Pantry'}</span></div><div className="topbar-actions"><span className="fresh-label"><span className="status-dot" /> Freshly picked</span><button className="avatar" type="button" aria-label="Open profile">JM</button></div></header>
      {isMobileNavOpen && <MobileNav activeView={activeView} onNavigate={navigate} onClose={() => setIsMobileNavOpen(false)} />}

      {activeView === 'plan' && <PlanView request={request} setRequest={setRequest} onBuildPlan={handleBuildPlan} isLoading={isLoading} error={error} progress={progress} plan={plan} onOpenShopping={() => navigate('shopping')} />}
      {activeView === 'shopping' && plan && <ShoppingPlanView plan={plan} checkedItems={checkedItems} onToggleItem={toggleItem} />}
      {activeView === 'meals' && plan && <MealPlanView meals={plan.meals} />}
      {activeView === 'pantry' && plan && <PantryView items={plan.pantry} />}
      {!plan && activeView !== 'plan' && <EmptyPlan onPlan={() => navigate('plan')} />}
    </main>
  </div>;
}

interface NavItemProps { icon: ReactNode; label: string; active: boolean; disabled?: boolean; onClick: () => void; }
function NavItem({ icon, label, active, disabled, onClick }: NavItemProps) { return <button className={`nav-item ${active ? 'nav-item--active' : ''}`} type="button" disabled={disabled} onClick={onClick}>{icon}<span>{label}</span>{active && <span className="nav-active-mark" />}</button>; }

interface MobileNavProps { activeView: AppView; onNavigate: (view: AppView) => void; onClose: () => void; }
function MobileNav({ activeView, onNavigate, onClose }: MobileNavProps) { return <><button className="mobile-nav-backdrop" type="button" aria-label="Close navigation" onClick={onClose} /><div className="mobile-nav-panel" id="mobile-navigation" role="dialog" aria-label="Thyme Table navigation"><div className="mobile-nav-panel__header"><BrandMark compact /><button className="mobile-nav-close" type="button" aria-label="Close navigation" onClick={onClose}><X size={20} /></button></div><nav className="mobile-nav-list" aria-label="Mobile navigation"><NavItem icon={<Sparkles size={18} />} label="Plan" active={activeView === 'plan'} onClick={() => onNavigate('plan')} /><NavItem icon={<ClipboardList size={18} />} label="Shopping list" active={activeView === 'shopping'} onClick={() => onNavigate('shopping')} /><NavItem icon={<Utensils size={18} />} label="Meal plan" active={activeView === 'meals'} onClick={() => onNavigate('meals')} /><NavItem icon={<PackageOpen size={18} />} label="Pantry" active={activeView === 'pantry'} onClick={() => onNavigate('pantry')} /></nav></div></> }

interface PlanViewProps { request: PlanningRequest; setRequest: (value: PlanningRequest) => void; onBuildPlan: () => void; isLoading: boolean; error: string | null; progress: string[]; plan: PlanResponse | null; onOpenShopping: () => void; }
function PlanView({ request, setRequest, onBuildPlan, isLoading, error, progress, plan, onOpenShopping }: PlanViewProps) { return <div className="plan-view"><section className="hero"><div className="hero-pattern" aria-hidden="true"><span /><span /><span /><span /><span /><span /></div><div className="hero-copy"><div className="eyebrow eyebrow--lime"><span className="eyebrow-spark">✦</span> A better way to grocery shop</div><h1>Your groceries,<br /><em>figured out.</em></h1><p>Tell us your budget, what you like, and what you already have. We&apos;ll help you figure out the rest.</p><div className="hero-meta"><span><span className="meta-mark meta-mark--lime" /> Shopping-first planning</span><span><span className="meta-mark meta-mark--orange" /> Made for real life</span></div></div><div className="hero-art" aria-hidden="true"><div className="art-sun" /><div className="art-leaf art-leaf--one"><Leaf size={72} /></div><div className="art-leaf art-leaf--two"><Leaf size={48} /></div><div className="art-basket"><div className="basket-handle" /><div className="basket-body"><span /><span /><span /></div></div><div className="art-label">good food<br /><strong>more thyme</strong></div></div></section><div className="plan-layout"><PlanningForm value={request} onChange={setRequest} onSubmit={onBuildPlan} isLoading={isLoading} /><aside className="plan-aside"><div className="aside-card aside-card--blue"><div className="aside-card__top"><span className="aside-icon"><Leaf size={18} /></span><span>What you&apos;ll get</span></div><h3>One smart basket.<br />Less mental load.</h3><ul><li><span>01</span> A budget-aware grocery list</li><li><span>02</span> Store stops that make sense</li><li><span>03</span> Meals built around your basket</li></ul><div className="scribble">no more <br /><strong>what&apos;s for dinner?</strong></div></div><div className="aside-card aside-card--cream"><div className="aside-card__top"><span className="aside-icon aside-icon--orange"><ArrowUpRight size={18} /></span><span>Already have a plan?</span></div><h3>Your latest grocery run is waiting.</h3><button type="button" className="text-button" onClick={plan ? onOpenShopping : undefined} disabled={!plan}>{plan ? 'View your list' : 'Build a plan to see it'} <ArrowUpRight size={16} /></button></div></aside></div>{isLoading && <div className="transparency-note" role="status"><span><strong>Working on it:</strong> {progress.length ? progress[progress.length - 1] : 'Starting up…'} <em>(a fresh search can take a few minutes; repeat searches are much faster)</em></span></div>}{error && <div className="error-banner" role="alert">{error}</div>}</div>; }

function EmptyPlan({ onPlan }: { onPlan: () => void }) { return <div className="empty-plan"><div className="empty-plan__icon"><Leaf size={28} /></div><h2>Your plan is still at the market.</h2><p>Start with a few details and we&apos;ll build your grocery list here.</p><button className="primary-button" type="button" onClick={onPlan}>Start planning <ArrowUpRight size={17} /></button></div>; }

export default App;
