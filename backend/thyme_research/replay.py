"""Replay a SAVED catalog through the unchanged optimizer. Zero network/API use unless --gemini-recipes is given.
  python -m thyme_research.replay probe_out/catalog_10025.json --budget 60 --days 7 --diet Omnivore --avoid "Peanut butter"
Re-applies current matching/location rules first, so old catalogs benefit from later fixes."""
from __future__ import annotations
import argparse, json
from collections import Counter
from .catalog import revalidate_catalog
from .models import Catalog, Offer, Store
from .service import plan_from_catalog, make_context


def load(path):
    d = json.load(open(path)); F = Offer.__dataclass_fields__
    return Catalog(d["zip"], d["created_at"], [Store(**s) for s in d["stores"]], [Offer(**{k: v for k, v in o.items() if k in F}) for o in d["offers"]], d.get("diagnostics", {}))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("catalog"); ap.add_argument("--budget", type=float, default=60); ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--people", type=int, default=1); ap.add_argument("--calories", type=int, default=1400); ap.add_argument("--protein", type=int, default=100)
    ap.add_argument("--diet", default="Omnivore", choices=["Omnivore", "Vegetarian", "Vegan"]); ap.add_argument("--avoid", default=""); ap.add_argument("--max-stores", type=int, default=2)
    ap.add_argument("--priority", default="Balanced", choices=["Lowest cost", "Fewest stops", "Balanced"]); ap.add_argument("--gemini-recipes", action="store_true")
    a = ap.parse_args()
    cat = load(a.catalog); n = len(cat.offers); drops = revalidate_catalog(cat)
    print(f"catalog {cat.zip} from {cat.created_at}: {n} offers -> {len(cat.offers)} after revalidation {drops}")
    print("scopes:", dict(Counter(o.location_scope for o in cat.offers)), "| gate:", "PASS" if cat.gate["ok"] else "FAIL " + "; ".join(cat.gate["reasons"]))
    r = plan_from_catalog(cat, budget=a.budget, days=a.days, people=a.people, calories=a.calories, protein=a.protein, diet=a.diet, avoid=[x.strip() for x in a.avoid.split(",") if x.strip()],
                          organic=False, max_stores=a.max_stores, priority=a.priority, pantry={}, generate_recipes=a.gemini_recipes, ctx=make_context() if a.gemini_recipes else None)
    if not r["ok"]:
        print("NO PLAN:", r["message"]); return
    print(f"plan ${r['cost']:.2f} of ${a.budget:.0f} | stores: {r['stores']}")
    for w in r["warnings"]: print("WARNING:", w)
    for s in r["sources"]: print(f"  {s['store'][:26]:26} {s['food']:14}{s['packs']}x {s['size_text']:>10} ${s['cost']:<6} {s['label']:>9} {s['location_scope'][:14]:14} {s['product'][:30]}\n      {s['source_url']}")
    for d in r["daily"]: print("  day", d)


if __name__ == "__main__":
    main()
