"""OFFLINE logic tests for the prompt-centred pipeline. External services (Gemini, USDA, Tavily, retailers) are STUBBED:
these prove validation, wiring and optimizer integration with non-built-in foods - not that any live integration works."""
import tempfile, unittest
from unittest import mock
from thyme_research import agent, planner
from thyme_research.cache import Cache
from thyme_research.config import Budget
from thyme_research.foodspec import make_spec, match_in
from thyme_research.models import Catalog, Offer, Store
from thyme_research.nutrition import Usda, UsdaError, parse_candidates, pick, plausible
from thyme_research.pipeline import Ctx
from thyme_research.units import parse_size

FDC = {"foods": [
    {"fdcId": 1, "description": "Salmon, Atlantic, farmed, cooked, dry heat", "dataType": "SR Legacy", "foodNutrients": [{"nutrientId": 1008, "unitName": "KCAL", "value": 206}, {"nutrientId": 1003, "unitName": "G", "value": 22.1}]},
    {"fdcId": 2, "description": "Fish, salmon, Atlantic, farmed, raw", "dataType": "SR Legacy", "foodNutrients": [{"nutrientId": 1008, "unitName": "KCAL", "value": 208}, {"nutrientId": 1003, "unitName": "G", "value": 20.4}]},
    {"fdcId": 3, "description": "Salmon pate", "dataType": "Foundation", "foodNutrients": [{"nutrientId": 1008, "unitName": "KCAL", "value": 100}, {"nutrientId": 1003, "unitName": "G", "value": 60}]},    # implausible: protein energy > total
    {"fdcId": 4, "description": "Kale, raw", "dataType": "Foundation", "foodNutrients": [{"nutrientId": 2047, "unitName": "KCAL", "value": 35}, {"nutrientId": 1003, "unitName": "G", "value": 2.9}]},
    {"fdcId": 5, "description": "No energy", "dataType": "Foundation", "foodNutrients": [{"nutrientId": 1003, "unitName": "G", "value": 2.9}]}]}


class Nutrition(unittest.TestCase):
    def test_parse_and_pick(self):
        c = parse_candidates(FDC); self.assertEqual({x[0] for x in c}, {1, 2, 3, 4})            # id 5 has no energy
        b = pick("Fish, salmon, Atlantic, farmed, raw", c); self.assertEqual((b[1], b[4], b[5]), (2, 208.0, 20.4))   # raw, not cooked; implausible pate rejected
        self.assertFalse(plausible(100, 60)); self.assertTrue(plausible(35, 2.9))
        self.assertEqual(pick("kale raw", c)[1], 4)                                            # Atwater energy id 2047 accepted
    def test_lookup_errors_and_cache(self):
        class R:
            def __init__(s, code, js=None): s.status_code, s.ok, s._j = code, code < 400, js
            def json(s): return s._j
        u = Usda(Cache(tempfile.mktemp(), True), key="k")
        with mock.patch("thyme_research.nutrition.requests.get", return_value=R(403)):
            with self.assertRaises(UsdaError): u.lookup("Kale", "Kale, raw")
        with mock.patch("thyme_research.nutrition.requests.get", return_value=R(429)):
            with self.assertRaises(UsdaError) as e: u.lookup("Kale", "Kale, raw")
            self.assertIn("rate limit", str(e.exception))
        with mock.patch("thyme_research.nutrition.requests.get", return_value=R(200, FDC)) as g:
            n = u.lookup("Kale", "Kale, raw"); u.lookup("Kale", "Kale, raw")
            self.assertEqual((n.fdc_id, n.kcal, g.call_count), (4, 35.0, 1))                   # second call served from cache


class DynamicSpecs(unittest.TestCase):
    def test_matching_exclusions_and_count_size(self):
        sp = {"Salmon fillet": make_spec("Salmon fillet", "salmon fillet", ["salmon"], ["smoked", "burger"], "raw", "Fish, salmon, raw"),
              "Avocado": make_spec("Avocado", "avocados", ["avocado"], [], "raw", "Avocados, raw", each_g=170)}
        self.assertEqual(match_in(sp, "Atlantic Salmon Fillets 1 lb"), "Salmon fillet")
        self.assertIsNone(match_in(sp, "Smoked Salmon 4 oz")); self.assertIsNone(match_in(sp, "Salmon Burger 12 oz")); self.assertIsNone(match_in(sp, "Salmon Teriyaki Bowl"))   # generic 'bowl'
        self.assertIsNone(match_in(sp, "Guacamole with avocado"))                              # ingredient position
        self.assertEqual(parse_size("Hass Avocados 4 ct", "Avocado", 170)[0], 680)
        self.assertIsNone(parse_size("Hass Avocados 4 ct", "Avocado"))                          # no piece weight known -> refuse to guess


class SpecRegression(unittest.TestCase):
    def test_generic_exclusions_are_whole_words(self):
        sp = {"Barley": make_spec("Barley", "pearl barley", ["barley"]), "Peas": make_spec("Peas", "petite peas", ["peas"])}
        self.assertEqual(match_in(sp, "Pearl Barley 16 oz"), "Barley")       # 'bar' must not exclude barley
        self.assertEqual(match_in(sp, "Petite Peas 12 oz"), "Peas")          # 'pet' must not exclude petite
        self.assertIsNone(match_in(sp, "Peas Snack Bar"))


class PlannerValidation(unittest.TestCase):
    def _data(self, diet="Vegan", avoid=None, pantry=None):
        foods = [{"name": n, "search_query": n, "match_terms": [n.split()[0].lower()], "exclude_terms": [], "usda_query": n, "form": "raw"} for n in ("Kale", "Salmon fillet", "Greek yogurt", "Tofu", "Mango", "Almond milk", "Peanut butter")]
        rec = lambda n, ing: {"slot": "Lunch", "name": n, "instructions": "cook", "ingredients": [{"food": f, "grams": g} for f, g in ing.items()]}
        return {"interpretation": {"diet": diet, "avoid": avoid or [], "organic": False, "pantry": pantry or [], "seasonings": [], "unresolved": []}, "foods": foods,
                "recipes": [rec("ok", {"Kale": 100, "Tofu": 150}), rec("fish", {"Kale": 100, "Salmon fillet": 150}), rec("dairy", {"Greek yogurt": 100, "Mango": 100}),
                            rec("plantmilk", {"Almond milk": 200, "Peanut butter": 30}), rec("unknown", {"Kale": 100, "Quinoa": 50}), rec("grams", {"Kale": 5000})]}
    def test_vegan_rules(self):
        p = planner.validate(self._data()); self.assertEqual(sorted(r["name"] for r in p.recipes), ["ok", "plantmilk"])      # plant milk / peanut butter are fine
        self.assertNotIn("Salmon fillet", p.specs); self.assertNotIn("Greek yogurt", p.specs); self.assertIn("Almond Milk", p.specs)
        self.assertEqual((p.dropped["recipe-unknown-ingredient"], p.dropped["recipe-bad-grams"]), (3, 1))   # fish/dairy recipes lose their (diet-removed) foods first
    def test_avoid_terms_and_pantry_not_exclusion(self):
        d = self._data("Omnivore", avoid=["mango", "tofu"], pantry=[{"food": "Tofu", "grams": 400}])
        p = planner.validate(d, prefs="no mango please", pantry_text="Tofu, salt")
        self.assertNotIn("Mango", p.specs)
        self.assertIn("Tofu", p.specs)            # owned pantry item must not be excluded even if the model listed it under avoid
        self.assertEqual(p.pantry, {"Tofu": 400.0})
    def test_canonical_names_reuse_builtins(self):
        self.assertEqual(planner.canonical_name("tomatoes"), "Tomatoes"); self.assertEqual(planner.canonical_name("black beans"), "Black beans")


def _offer(food, retailer, price, grams, org=False):
    return Offer(food, f"{food} product", retailer, price, grams, f"{grams} g", round(price / grams * 1000, 2), org, "https://www.traderjoes.com/x", "2026-12-11T00:00:00Z", "published", "chain-wide", "jsonld")


class AgentEndToEnd(unittest.TestCase):
    """Stubs: Gemini proposal, USDA, catalog retrieval. REAL: validation, nutrition wiring, gate, recipe feasibility, unchanged engine."""
    def test_dynamic_foods_reach_the_optimizer(self):
        foods = {"Kale": 35, "Mango": 60, "Tofu": 145, "Lentils": 350, "Brown rice": 360, "Oats": 380, "Banana": 89, "Spinach": 23, "Chickpeas": 164, "Peanut butter": 590, "Pasta": 350, "Tomatoes": 25, "Onion": 40, "Olive oil": 884}
        slots = {"Breakfast": [("Oat bowl", {"Oats": 80, "Banana": 120, "Peanut butter": 30}), ("Mango oats", {"Oats": 70, "Mango": 150}), ("Tofu scramble", {"Tofu": 180, "Spinach": 40, "Olive oil": 8})],
                 "Lunch": [("Lentil rice", {"Lentils": 90, "Brown rice": 90, "Kale": 80}), ("Chickpea pasta", {"Chickpeas": 180, "Pasta": 90, "Tomatoes": 100, "Kale": 50}), ("Tofu rice", {"Tofu": 200, "Brown rice": 90, "Kale": 60, "Olive oil": 8})],
                 "Dinner": [("Kale lentil stew", {"Lentils": 100, "Kale": 100, "Tomatoes": 120, "Onion": 30}), ("Tofu pasta", {"Tofu": 150, "Pasta": 90, "Spinach": 50}), ("Chickpea rice", {"Chickpeas": 150, "Brown rice": 100, "Onion": 40})]}
        recipes = [{"slot": s, "name": n, "ingredients": i, "instructions": "cook"} for s, rs in slots.items() for n, i in rs]
        specs = {f: (planner.builtin_specs().get(f) or make_spec(f, f, [f.lower()])) for f in foods}
        prop = planner.Proposal("Vegan", [], False, {}, [], [], specs, recipes)
        usda_hits = {"Kale": 35.0, "Mango": 60.0}
        class U:
            using_demo_key = False
            def lookup(s, food, q):
                from thyme_research.nutrition import Nutrition
                return Nutrition(food, usda_hits[food], 2.0, 99, f"{food}, raw", "Foundation")
        offers = [_offer(f, r, p, g) for f, g, p in [("Kale", 200, 1.5), ("Mango", 400, 2.0), ("Tofu", 400, 2.5), ("Lentils", 450, 2.0), ("Brown rice", 900, 3.0), ("Oats", 500, 2.5), ("Banana", 600, 1.5), ("Spinach", 140, 2.0),
                                      ("Chickpeas", 400, 1.2), ("Peanut butter", 450, 2.5), ("Pasta", 450, 1.4), ("Tomatoes", 400, 1.3), ("Onion", 900, 2.0), ("Olive oil", 500, 6.0), ("Kale", 400, 2.8), ("Oats", 1000, 4.0)] for r in ("trader_joes",)]
        cat = Catalog("10025", "t", [Store("trader_joes", "Trader Joe's", "670 Columbus Ave, New York, NY 10025", 40.78, -73.97, .7, "store", "osm-nominatim", "u", True)], offers)
        from thyme_research.catalog import assess
        from engine import FOODS
        nut = {f: ((usda_hits[f], 2.0) if f in usda_hits else (FOODS[f][0], FOODS[f][1])) for f in foods}
        cat.gate = assess(cat, list(foods), nut)
        cctx = Ctx(Cache(tempfile.mktemp(), True), Budget(), None, None, None)
        with mock.patch("thyme_research.agent.planner.propose", return_value=prop), mock.patch("thyme_research.agent.build_catalog", return_value=cat):
            res = agent.run(cctx, U(), "10025", "vegan, I love mango and kale", "", budget=40, days=3, calories=1800, protein=60)
        self.assertTrue(res["ok"], res.get("message"))
        self.assertEqual(res["nutrition"]["Kale"]["source"], "usda-fdc"); self.assertEqual(res["nutrition"]["Tofu"]["source"], "engine-table")
        r = res["plan"]; self.assertLessEqual(r["cost"], 40); self.assertEqual(len(r["meals"]), 9)
        self.assertTrue(r["sources"] and all(s["source_url"] and s["retrieved_at"] and s["label"] for s in r["sources"]))
        self.assertIn("Kale", {i["food"] for i in r["items"]})      # every lunch needs kale, so a USDA-only food must be purchased
    def test_missing_nutrition_drops_food_without_guessing(self):
        specs = {"Dragonfruit": make_spec("Dragonfruit", "dragonfruit", ["dragonfruit"]), "Oats": planner.builtin_specs()["Oats"]}
        recipes = [{"slot": s, "name": s + "x", "ingredients": {"Oats": 80, "Dragonfruit": 100}, "instructions": "x"} for s in planner.SLOTS]
        prop = planner.Proposal("Omnivore", [], False, {}, [], [], specs, recipes)
        class U:
            def lookup(s, f, q): return None
        with mock.patch("thyme_research.agent.planner.propose", return_value=prop):
            res = agent.run(Ctx(Cache(tempfile.mktemp(), True), Budget(), None, None, None), U(), "10025", "x", "")
        self.assertFalse(res["ok"]); self.assertEqual(res["stage"], "nutrition"); self.assertIn("Dragonfruit", res["notes"][0] if "notes" in res else res["message"] + str(res.get("missing")))
    def test_thin_catalog_stops_before_optimizer(self):
        specs = {"Oats": planner.builtin_specs()["Oats"]}; recipes = [{"slot": s, "name": s, "ingredients": {"Oats": 80}, "instructions": "x"} for s in planner.SLOTS]
        prop = planner.Proposal("Omnivore", [], False, {}, [], [], specs, recipes)
        class U:
            def lookup(s, f, q): raise AssertionError("builtin foods must not hit USDA")
        cat = Catalog("10025", "t", [], [_offer("Oats", "trader_joes", 2.5, 500)]); from thyme_research.catalog import assess; cat.gate = assess(cat, ["Oats"], {"Oats": (380, 13)})
        with mock.patch("thyme_research.agent.planner.propose", return_value=prop), mock.patch("thyme_research.agent.build_catalog", return_value=cat):
            res = agent.run(Ctx(Cache(tempfile.mktemp(), True), Budget(), None, None, None), U(), "10025", "x", "")
        self.assertEqual((res["ok"], res["stage"]), (False, "catalog")); self.assertIn("NOT attempted", res["message"])

if __name__ == "__main__": unittest.main()


def test_regressions_from_real_probe_output():
    from thyme_research.matching import match_food
    assert match_food("Kerrygold, Butter Irish Olive Oil, 7.5 Ounce", "Olive oil") is None
    assert match_food("Fresh Green Cooking Bananas", "Banana") is None
    assert match_food("Tofu & Meat Alternatives Same-Day Delivery or Pickup - ALDI", "Tofu") is None
    assert match_food("Organic Extra Firm Tofu", "Tofu") == "Tofu"
    assert match_food("365 Organic Extra Virgin Olive Oil", "Olive oil") == "Olive oil"


def test_canned_chicken_is_not_raw_chicken_breast():
    from thyme_research.matching import match_food
    assert match_food("Brookdale Chunk Chicken Breast 12.5 oz", "Chicken") is None
    assert match_food("Boneless Skinless Chicken Breast", "Chicken") == "Chicken"


def test_prompt_demands_liked_foods_and_min_recipes():
    from thyme_research.planner import build_prompt
    p = build_prompt("I love salmon", "eggs", 7, 1, 60)
    assert "MUST be central" in p and "At least 5 recipes" in p


def test_pescatarian_allows_fish_not_meat():
    from thyme_research.planner import violates_diet
    assert not violates_diet("Salmon Fillet", "Pescatarian") and not violates_diet("Tuna", "Pescatarian")
    assert violates_diet("Chicken", "Pescatarian") and violates_diet("Ground beef", "Pescatarian")
    assert violates_diet("Salmon Fillet", "Vegetarian")


def test_apply_likes_assigns_distinct_slots_and_skips_unpriced():
    from thyme_research.planner import apply_likes
    rs = [{"slot": "Dinner", "name": "a", "ingredients": {"Salmon": 150}}, {"slot": "Dinner", "name": "b", "ingredients": {"Chicken": 150}},
          {"slot": "Lunch", "name": "c", "ingredients": {"Mango": 100}}, {"slot": "Lunch", "name": "d", "ingredients": {"Tuna": 100}}, {"slot": "Breakfast", "name": "e", "ingredients": {"Eggs": 100}}]
    pool, got, notes = apply_likes(rs, ["Salmon", "Mango", "Kiwi"], {"Salmon", "Mango", "Chicken"})
    assert got == {"Dinner": "Salmon", "Lunch": "Mango"} and {r["name"] for r in pool} == {"a", "c", "e"} and any("Kiwi" in n for n in notes)


def test_mango_carrot_puffs_excluded():
    from thyme_research.foodspec import make_spec, match_in
    sp = {"Mango": make_spec("Mango", "mango")}
    assert match_in(sp, "Little Journey Organic Mango Carrot Puffs", "Mango") is None
