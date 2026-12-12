import { ChevronDown, Flame, Utensils } from 'lucide-react';
import { useState } from 'react';
import type { Meal } from '@/types/plan';

interface MealPlanViewProps {
  meals: Meal[];
}

export function MealPlanView({ meals }: MealPlanViewProps) {
  const [openMeal, setOpenMeal] = useState<string | null>(meals[0]?.id ?? null);
  const days = [...new Set(meals.map((meal) => meal.day))];

  return <div className="results-stack"><div className="section-heading-row"><div><div className="eyebrow">Breakfast, lunch, dinner</div><h2 className="page-heading">Meals from your basket</h2></div><span className="page-heading-note"><Utensils size={16} /> {days.length} {days.length === 1 ? 'day' : 'days'}</span></div><p className="section-intro">Every meal below is built from the same ingredients in your shopping plan, so nothing gets left behind in the crisper drawer.</p><div className="meal-days">{days.map((day) => <section className="meal-day" key={day}><div className="meal-day__header"><span className="day-marker" /><h3>{day}</h3><span>{meals.find((meal) => meal.day === day)?.date}</span></div><div className="meal-list">{meals.filter((meal) => meal.day === day).map((meal) => { const isOpen = openMeal === meal.id; return <article className={`meal-card ${isOpen ? 'meal-card--open' : ''}`} key={meal.id}><button type="button" className="meal-card__button" onClick={() => setOpenMeal(isOpen ? null : meal.id)}><span className={`meal-type meal-type--${meal.type.toLowerCase()}`}>{meal.type}</span><strong>{meal.name}</strong><span className="meal-metrics"><span><Flame size={14} /> {meal.calories}</span><span>{meal.protein}g protein</span></span><ChevronDown size={18} className="meal-chevron" /></button>{isOpen && <div className="meal-card__details">{meal.instructions && <p>{meal.instructions}</p>}<span>Uses: {meal.ingredients.join(' · ')}</span><span className="meal-link">Ingredients are in your basket</span></div>}</article>; })}</div></section>)}</div></div>;
}
