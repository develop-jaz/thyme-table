"""Maps the agent result (service.plan_from_prompt) onto the React frontend's PlanResponse (src/types/plan.ts). Pure functions, no I/O."""
from __future__ import annotations
import datetime as dt
import re

PRIORITY = {"lowest-price": "Lowest cost", "fewest-stops": "Fewest stops", "balanced": "Balanced"}
CATEGORY = {"Eggs": "Protein", "Chicken": "Protein", "Salmon": "Protein", "Tuna": "Protein", "Tofu": "Protein", "Black beans": "Pantry", "Chickpeas": "Pantry", "Lentils": "Pantry",
            "Brown rice": "Pantry", "Oats": "Pantry", "Pasta": "Pantry", "Olive oil": "Pantry", "Peanut butter": "Pantry", "Bread": "Bakery", "Corn tortillas": "Bakery",
            "Flavored yogurt": "Dairy", "Milk": "Dairy", "Cheese": "Dairy"}
PRODUCE = ("apple", "banana", "mango", "broccoli", "spinach", "kale", "carrot", "onion", "potato", "tomato", "pepper", "avocado", "lettuce", "berry")


def zip_from_location(text: str):
    m = re.search(r"\b(\d{5})\b", text or "")
    return m.group(1) if m else None


def _category(food: str) -> str:
    if food in CATEGORY: return CATEGORY[food]
    return "Produce" if any(p in food.lower() for p in PRODUCE) else "Groceries"


def _miles(km): return None if km is None else round(km * 0.621371, 1)


def _clean(s: str) -> str:
    s = re.sub(r"\s*(Same-Day )?Delivery or Pickup( Near Me)?|\s*\|\s*(ALDI|FreshDirect)\s*$|\s+-\s*ALDI$", "", str(s), flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def _qty(packs, size_text):
    st = str(size_text)
    return f"{packs} lb" if st.lower().startswith("per lb") else f"{packs} × {st}"


def to_ui(result: dict, today: dt.date | None = None) -> dict:
    """result must be ok=True. Raises ValueError otherwise."""
    if not result.get("ok"):
        raise ValueError(result.get("message", "no plan"))
    today = today or dt.date.today()
    p, cat, prop = result["plan"], result["catalog"], result["proposal"]
    cstores = {(s["name"], s["address"]): s for s in cat["stores"]}
    sources = p.get("sources", [])

    stores = []
    for i, label in enumerate(p["stores"]):
        name, _, addr = label.partition(" · ")
        meta = next((s for (n, a), s in cstores.items() if n.lower().startswith(name.lower()[:6]) and (not addr or addr.lower() in a.lower())), None)
        miles = _miles(meta["distance_km"]) if meta else None
        items = [{"id": f"{i}-{j}", "name": _clean(s["product"]), "quantity": _qty(s["packs"], s["size_text"]), "price": round(s["cost"], 2), "category": _category(s["food"]),
                  "sourceUrl": s.get("source_url"), "priceLabel": s.get("label"), "locationScope": s.get("location_scope"), "retrievedAt": s.get("retrieved_at")}
                 for j, s in enumerate(x for x in sources if x["store"] == label)]
        stores.append({"id": f"store-{i}", "name": name, "address": (meta["address"] if meta else addr) or "Delivery", "distance": ("delivery" if not meta or miles is None else f"{miles} mi away"),
                       "subtotal": round(sum(x["price"] for x in items), 2), "items": items})

    daily = p.get("daily") or []
    avg = lambda k: round(sum(d[k] for d in daily) / len(daily)) if daily else None
    summary = {"total": p["cost"], "remaining": round(p["budget"] - p["cost"], 2), "stops": len(p["stores"]), "meals": len(p["meals"]), "calories": avg("calories"), "protein": avg("protein")}

    meals = []
    for m in p["meals"]:
        d = today + dt.timedelta(days=m["day"] - 1)
        meals.append({"id": f'd{m["day"]}-{m["slot"].lower()}', "day": d.strftime("%A"), "date": d.strftime("%b ") + str(d.day), "type": m["slot"], "name": m["name"],
                      "ingredients": [f"{k} ({v:g} g)" for k, v in m["ingredients"].items()], "calories": round(m["cal"]), "protein": round(m["protein"]), "instructions": m.get("instructions", "")})

    used = {}
    for m in p["meals"]:
        for f in m["ingredients"]: used.setdefault(f, [])
        for f in m["ingredients"]:
            if m["name"] not in used[f]: used[f].append(m["name"])
    pantry = [{"id": f"pantry-{k}", "name": a["ingredient"], "quantity": f'{a["pantry"]:g} g on hand', "usedIn": used.get(a["ingredient"], [])[:3]}
              for k, a in enumerate(p.get("accounting", [])) if a.get("pantry", 0) > 0]
    pantry += [{"id": f"seasoning-{k}", "name": s, "quantity": "as needed", "usedIn": []} for k, s in enumerate(prop.get("seasonings", []))]

    alts, seen = [], {(round(p["cost"], 2), tuple(sorted(p["stores"])))}
    for c in p.get("alternatives", []):
        names = [x.strip() for x in c["stores"].split(", ")] if c["stores"] else []
        key = (round(c["cost"], 2), tuple(sorted(names)))
        if key in seen: continue
        seen.add(key)
        alts.append({"id": f"alt-{len(alts)}", "label": ("One-stop" if c["stops"] == 1 else f'{c["stops"]} stops'), "total": c["cost"], "stores": c["stops"], "distance": "",
                     "fit": "", "note": " + ".join(n.split(" · ")[0] for n in names) or "Pantry only"})
        if len(alts) == 2: break

    interp = [f'Diet: {prop["diet"]}']
    if prop.get("avoid"): interp.append("Avoiding: " + ", ".join(prop["avoid"]))
    if prop.get("organic"): interp.append("Organic where possible")
    for slot, food in (result.get("preferences_applied") or {}).items(): interp.append(f"{food} featured at {slot.lower()}")
    if prop.get("pantry"): interp.append("Uses your pantry: " + ", ".join(prop["pantry"]))

    labels = [s.get("label", "") for s in sources]
    status = "cached" if labels and all(l.startswith("cached") for l in labels) else "published"
    notes = list(result.get("notes") or [])
    return {"summary": summary, "stores": stores, "meals": meals, "pantry": pantry, "alternatives": alts, "interpretedPreferences": interp, "priceStatus": status,
            "warnings": list(p.get("warnings") or []), "notes": notes, "catalogRetrievedAt": cat.get("created_at"), "zip": cat.get("zip")}
