"""OFFLINE logic tests using hand-written fixtures. These prove parser/validator/gate logic ONLY.
They say nothing about whether any real retailer or API integration works - that is what thyme_research.probe is for."""
import http.server, json, os, tempfile, threading, unittest
from thyme_research import extractors as X
from thyme_research.cache import Cache
from thyme_research.config import Budget
from thyme_research.fetch import Fetcher
from thyme_research.llm import GeminiExtractor
from thyme_research.matching import FOOD_RULES, match_food
from thyme_research.models import Catalog, Offer, Store
from thyme_research.retailers import RETAILERS, retailer_for_url
from thyme_research.units import parse_size
from thyme_research.validate import to_offers
from engine import FOODS, RECIPES

LD = '<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Organic Old Fashioned Rolled Oats 42 oz","sku":"1","offers":{"@type":"Offer","price":"5.49","priceCurrency":"USD"}}</script></head></html>'
TJ = RETAILERS["trader_joes"]


class Units(unittest.TestCase):
    def test_sizes(self):
        self.assertAlmostEqual(parse_size("42 oz canister")[0], 1190.7, 0)
        self.assertAlmostEqual(parse_size("16 oz (1 lb)")[0], 453.6, 0)           # agreeing duplicates ok
        self.assertIsNone(parse_size("16 oz or 2 lb value pack"))                  # conflicting -> refuse
        self.assertEqual(parse_size("Large Eggs 12 ct", "Eggs")[0], 600)
        self.assertEqual(parse_size("dozen eggs", "Eggs")[0], 600)
        self.assertAlmostEqual(parse_size("3 x 8 oz")[0], 680.4, 0)
        self.assertTrue(parse_size("33.8 fl oz extra virgin olive oil", "Olive oil")[1])  # approximate flagged
        self.assertIsNone(parse_size("Fresh bananas"))


class Matching(unittest.TestCase):
    def test_rules_cover_engine_foods(self): self.assertEqual(set(FOOD_RULES), set(FOODS))
    def test_match(self):
        self.assertEqual(match_food("Old Fashioned Rolled Oats"), "Oats")
        self.assertIsNone(match_food("Oatmeal Cookie Bar"))
        self.assertEqual(match_food("Boneless Skinless Chicken Breast"), "Chicken")
        self.assertIsNone(match_food("Breaded Chicken Breast Nuggets"))
        self.assertIsNone(match_food("Peanut Butter Cups"))


class Extract(unittest.TestCase):
    def test_jsonld(self):
        p = X.structured_products(LD); self.assertEqual((p[0].price, p[0].method), (5.49, "jsonld"))
    def test_microdata(self):
        h = '<div itemscope itemtype="https://schema.org/Product"><span itemprop="name">Large Eggs 12 ct</span><meta itemprop="price" content="3.99"></div>'
        self.assertEqual(X.structured_products(h)[0].price, 3.99)
    def test_single_price_and_multi(self):
        self.assertEqual(len(X.single_price_product("# Creamy Peanut Butter 16 oz\nOnly $3.29 today", "")), 1)
        self.assertEqual(X.single_price_product("# Oats\n$3.29 related $4.99 $5.99"), [])   # ambiguous page -> none


class Validate(unittest.TestCase):
    def test_offer(self):
        o, d = to_offers(X.structured_products(LD), TJ, "https://www.traderjoes.com/x", "2026-12-11T00:00:00Z", "published")
        self.assertEqual((o[0].food, o[0].organic, o[0].provenance), ("Oats", True, "published")); self.assertEqual(d, {})
    def test_rejections(self):
        raw = X.structured_products(LD.replace("5.49", "0.05"))     # $0.05 for 42 oz oats -> unit price below band
        o, d = to_offers(raw, TJ, "https://www.traderjoes.com/x", "t", "published"); self.assertEqual((o, d["unit-price-out-of-band"]), ([], 1))
        o, d = to_offers(X.structured_products(LD), TJ, "http://insecure/x", "t", "published"); self.assertEqual(o, [])


class GeminiVerification(unittest.TestCase):
    """raw_call is stubbed: tests the verbatim-verification gate against hallucinated/injected output, not Gemini itself."""
    def test_drops_unverifiable(self):
        text = "Quaker Old Fashioned Oats 42 oz canister $5.49\nDelivery fee $5.99"
        g = GeminiExtractor(Cache(tempfile.mktemp(), True), Budget())
        g.raw_call = lambda t: {"products": [{"source": 0, "name": "Quaker Old Fashioned Oats 42 oz canister", "price_text": "$5.49", "size_text": "42 oz"},
                                             {"source": 0, "name": "Quaker Old Fashioned Oats", "price_text": "$4.99", "size_text": "42 oz"},   # price not in text
                                             {"source": 0, "name": "Imaginary Oats", "price_text": "$5.49", "size_text": "10 oz"}]}              # name not in text
        r, st = g.extract(text); self.assertEqual((len(r), st["dropped"]), (1, 2))
    def test_batch_cross_source_check(self):
        """One call, two sources: an item attributed to the wrong source must be dropped; the right one kept."""
        g = GeminiExtractor(Cache(tempfile.mktemp(), True), Budget()); calls = []
        def fake(prompt): calls.append(1); return {"products": [{"source": 0, "name": "Penne Rigate", "price_text": "$0.99", "size_text": "16 oz"},
                                                                {"source": 1, "name": "Penne Rigate", "price_text": "$0.99", "size_text": "16 oz"}]}
        g.raw_call = fake
        per, st = g.extract_many(["Penne Rigate 16 oz $0.99", "Whole Wheat Bread 20 oz $1.99"])
        self.assertEqual((len(calls), len(per[0]), len(per[1]), st["dropped"]), (1, 1, 0, 1))
    def test_budget(self):
        g = GeminiExtractor(Cache(tempfile.mktemp(), True), Budget(gemini=0)); self.assertTrue(g.extract("x $1.00")[1]["budget_exhausted"])


class FetchLocal(unittest.TestCase):
    """Real HTTP against a localhost server: robots.txt, block detection, no bypass, caching."""
    @classmethod
    def setUpClass(cls):
        class H(http.server.BaseHTTPRequestHandler):
            hits = []
            def log_message(self, *a): pass
            def do_GET(self):
                H.hits.append(self.path)
                if self.path == "/robots.txt": body, code = b"User-agent: *\nDisallow: /private", 200
                elif self.path == "/walled": body, code = b"<html>captcha</html>", 403
                else: body, code = LD.encode(), 200
                self.send_response(code); self.send_header("content-type", "text/html"); self.end_headers(); self.wfile.write(body)
        cls.H = H; cls.srv = http.server.HTTPServer(("127.0.0.1", 0), H); cls.port = cls.srv.server_port
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()
    def test_behaviour(self):
        f = Fetcher(Cache(tempfile.mktemp(), True), Budget(), min_interval=0); u = f"http://127.0.0.1:{self.port}"
        self.assertTrue(f.get(u + "/ok").ok)
        n = len(self.H.hits); self.assertTrue(f.get(u + "/ok").from_cache); self.assertEqual(len(self.H.hits), n)      # cached
        r = f.get(u + "/private/x"); self.assertEqual((r.ok, r.reason.split(":")[0]), (False, "robots-disallowed")); self.assertNotIn("/private/x", self.H.hits)
        r = f.get(u + "/walled"); self.assertEqual(r.reason, "bot-protection"); h = len(self.H.hits); f.get(u + "/walled"); self.assertEqual(len(self.H.hits), h)  # no retry


def _fixture_catalog(n_foods=None):
    """TEST-ONLY synthetic catalog (never used by the app) to exercise gate + engine wiring."""
    offers = [Offer(f, f + " fixture", "trader_joes", round(FOODS[f][3], 2), FOODS[f][2], f"{FOODS[f][2]} g", 1.0, False, "https://www.traderjoes.com/x", "2026-12-11T00:00:00Z", "published", "chain-wide", "jsonld")
              for f in list(FOODS)[:n_foods]]
    return Catalog("10025", "2026-12-11T00:00:00Z", [Store("trader_joes", "Trader Joe's", "670 Columbus Ave", 40.78, -73.97, .6, "store", "osm", "u", True)], offers)


class GateAndEngine(unittest.TestCase):
    def test_gate_refuses_thin_catalog(self):
        from thyme_research.catalog import assess
        c = _fixture_catalog(5); g = assess(c); self.assertFalse(g["ok"]); self.assertTrue(g["reasons"])
        from thyme_research.service import plan_from_catalog
        r = plan_from_catalog(Catalog(**{**c.__dict__, "gate": g}), budget=60, days=7, people=1, calories=1400, protein=100, diet="Omnivore", avoid=[], organic=False, max_stores=1, priority="Balanced", pantry={}, generate_recipes=False)
        self.assertFalse(r["ok"])
    def test_full_fixture_plans_and_carries_provenance(self):
        from thyme_research.catalog import assess
        from thyme_research.service import plan_from_catalog
        c = _fixture_catalog(); c.gate = assess(c); self.assertTrue(c.gate["ok"], c.gate)
        r = plan_from_catalog(c, budget=60, days=7, people=1, calories=1400, protein=100, diet="Omnivore", avoid=[], organic=False, max_stores=1, priority="Balanced", pantry={"Eggs": 300}, generate_recipes=False)
        self.assertTrue(r["ok"], r); self.assertTrue(r["sources"] and all(s["source_url"] and s["retrieved_at"] for s in r["sources"]))


class RealWorldRegressions(unittest.TestCase):
    """Defects observed in the user's first real probe run."""
    def test_breadsticks_not_olive_oil(self):
        self.assertIsNone(match_food("JENNIFERS HOMEMADE Salt & Pepper Breadsticks made with Olive Oil"))
        self.assertEqual(match_food("365 by Whole Foods Market, Organic Extra Virgin Olive Oil"), "Olive oil")
    def test_ingredient_position_guard(self):
        self.assertIsNone(match_food("Granola with Peanut Butter and Oats"))
    def test_recipe_validation_rejects_unpriced_and_banned(self):
        from thyme_research.recipes import validate_recipes
        raw = [{"slot": "Lunch", "name": "ok", "ingredients": {"Oats": 80}, "instructions": "x"}, {"slot": "Lunch", "name": "unpriced", "ingredients": {"Oats": 80, "Tuna": 50}, "instructions": "x"},
               {"slot": "Lunch", "name": "banned", "ingredients": {"Oats": 80, "Tofu": 50}, "instructions": "x"}, {"slot": "Brunch", "name": "slot", "ingredients": {"Oats": 80}, "instructions": "x"}]
        self.assertEqual([r["name"] for r in validate_recipes(raw, {"Oats", "Tofu"}, {"Tofu"})], ["ok"])
    def test_far_store_rejected(self):
        from thyme_research.stores import haversine_km
        self.assertGreater(haversine_km(40.7975, -73.9683, 40.5795, -74.1502), 20)    # UWS -> Staten Island (the ShopRite bug)


class SecondRunRegressions(unittest.TestCase):
    def test_name_price_pairing(self):
        g = GeminiExtractor(Cache(tempfile.mktemp(), True), Budget())
        filler = " ".join(["Lorem ipsum dolor"] * 80)          # >350 chars apart
        text = f"Organic Eggs 15 ct {filler} Cage Free Eggs dozen $6.49"
        g.raw_call = lambda p: {"products": [{"source": 0, "name": "Organic Eggs 15 ct", "price_text": "$6.49", "size_text": "dozen"}]}
        self.assertEqual(len(g.extract(text)[0]), 0)           # price belongs to a different product line -> dropped
        g2 = GeminiExtractor(Cache(tempfile.mktemp(), True), Budget())
        g2.raw_call = lambda p: {"products": [{"source": 0, "name": "Cage Free Eggs", "price_text": "$6.49", "size_text": "dozen"}]}
        self.assertEqual(len(g2.extract(text)[0]), 1)
    def test_brand_proximity_and_duplicate_address(self):
        from thyme_research.stores import _brand_near, find_stores
        self.assertTrue(_brand_near(RETAILERS["trader_joes"], "Visit Trader Joe\u2019s at 2073 Broadway"))
        self.assertFalse(_brand_near(RETAILERS["target"], "Visit Trader Joe's at 123 W 125th St"))
        class T:                                              # stub search returning ONE snippet naming both chains' address (no separation)
            def search(s, q, d, n): return [{"url": "https://" + d[0] + "/x", "title": "", "content": "Target Trader Joe's 123 W 125th St, New York, NY 10027"}], None
        from unittest import mock
        with mock.patch("thyme_research.stores.geocode_zip", lambda z, c: {"lat": 40.7975, "lon": -73.9683, "place": "x", "source": "t"}), \
             mock.patch("thyme_research.stores.osm_stores", lambda g, c, r: ([], "osm down")), \
             mock.patch("thyme_research.stores.nominatim_stores", lambda g, r, k, c, *a: ([], "nominatim down")), \
             mock.patch("thyme_research.stores.geocode_address", lambda a, c: (40.8, -73.95)):
            st, notes, _ = find_stores("10025", ["trader_joes", "target"], Cache(tempfile.mktemp(), True), T())
        self.assertEqual([x.retailer for x in st if x.kind == "store"], [])
        self.assertTrue(any("Ambiguous" in n for n in notes))


class NycScope(unittest.TestCase):
    def test_boroughs(self):
        from thyme_research.nyc import borough_for_zip, max_km_for
        cases = {"10025": "Manhattan", "10309": "Staten Island", "10451": "Bronx", "11201": "Brooklyn", "11217": "Brooklyn", "11101": "Queens", "11375": "Queens", "11691": "Queens", "11004": "Queens"}
        for z, b in cases.items(): self.assertEqual(borough_for_zip(z), b, z)
        for z in ("07030", "90210", "11550", "1002", "abcde"): self.assertIsNone(borough_for_zip(z), z)
        self.assertGreater(max_km_for("10309"), max_km_for("10025"))     # outer boroughs search wider
    def test_non_nyc_rejected_before_any_network(self):
        from thyme_research.nyc import require_nyc_zip
        with self.assertRaises(ValueError): require_nyc_zip("07030")


class StoreDiscoveryRegression(unittest.TestCase):
    """Strings and failures taken from the user's real 2026-12-11 probe output."""
    def test_address_regex_on_real_garbage(self):
        from thyme_research.stores import ADDR
        m = ADDR.search("5532 Broadway in Bronx . 5532 Broadway, Bronx, NY 10463"); self.assertEqual(m.group(1), "5532 Broadway")
        m = ADDR.search("Hours 9:00 PM 540 West 235th Street, Bronx, NY 10463"); self.assertEqual(m.group(1), "540 West 235th Street")
        m = ADDR.search("00 PM 540 West 235th Street, Bronx, NY 10463"); self.assertEqual(m.group(1), "540 West 235th Street")
        self.assertEqual(ADDR.search("130 Court St, Brooklyn, NY 11201").group(1), "130 Court St")
        self.assertEqual(ADDR.search("8 Howard Avenue, Brooklyn, NY 11221").group(1), "8 Howard Avenue")
    def test_nominatim_brand_search_filters(self):
        from unittest import mock
        from thyme_research.stores import nominatim_stores
        data = [{"category": "shop", "type": "supermarket", "name": "Key Food", "lat": "40.7300", "lon": "-73.8500", "osm_type": "node", "osm_id": 1, "address": {"house_number": "71-24", "road": "Austin St", "city": "Queens", "postcode": "11375"}},
                {"category": "shop", "name": "Key Food Liquors", "lat": "40.73", "lon": "-73.85", "osm_type": "node", "osm_id": 2, "address": {}},      # not the chain (name too long)
                {"category": "amenity", "name": "Key Food", "lat": "40.73", "lon": "-73.85", "osm_type": "node", "osm_id": 3, "address": {}},          # not a shop
                {"category": "shop", "name": "Key Food Pharmacy", "lat": "40.73", "lon": "-73.85", "osm_type": "node", "osm_id": 4, "address": {}}]
        class R:  json = staticmethod(lambda: data)
        with mock.patch("thyme_research.stores.requests.get", return_value=R()), mock.patch("time.sleep"):
            out, err = nominatim_stores({"lat": 40.7229, "lon": -73.8473}, RETAILERS["key_food"], 10, Cache(tempfile.mktemp(), True))
        self.assertEqual((err, len(out), out[0].address.startswith("71-24 Austin St"), out[0].verified), (None, 1, True, True))
    def test_find_stores_prefers_structured_over_snippets(self):
        from unittest import mock
        from thyme_research.models import Store
        from thyme_research.stores import find_stores
        st = Store("key_food", "Key Food", "x", 40.7, -73.8, 1.0, "store", "osm-nominatim", "u", True)
        class T:
            def search(s, *a): raise AssertionError("Tavily fallback must not run when Nominatim found the store")
        with mock.patch("thyme_research.stores.geocode_zip", lambda z, c: {"lat": 40.72, "lon": -73.84, "place": "x", "source": "t"}), \
             mock.patch("thyme_research.stores.osm_stores", lambda g, c, r: ([], "down")), \
             mock.patch("thyme_research.stores.nominatim_stores", lambda g, r, k, c, *a: ([st], None) if r.key == "key_food" else ([], None)):
            out, notes, _ = find_stores("11375", ["key_food"], Cache(tempfile.mktemp(), True), None)
        self.assertEqual([x.source for x in out], ["osm-nominatim"])


class NominatimRealWorld(unittest.TestCase):
    """Cases from the user's real stores_*.json output."""
    def _run(self, data, key="shoprite", allow=False):
        from unittest import mock
        from thyme_research.stores import nominatim_stores
        class R:  json = staticmethod(lambda: data)
        with mock.patch("thyme_research.stores.requests.get", return_value=R()), mock.patch("time.sleep"):
            return nominatim_stores({"lat": 40.694, "lon": -73.9903}, RETAILERS[key], 7, Cache(tempfile.mktemp(), True), allow)
    def test_outside_nyc_allowed_by_default_but_labelled(self):
        nj = [{"category": "shop", "name": "ShopRite", "lat": "40.7236", "lon": "-74.0393", "osm_type": "node", "osm_id": 9, "address": {"house_number": "99", "road": "Provost Street", "city": "Jersey City", "postcode": "07302", "ISO3166-2-lvl4": "US-NJ"}}]
        out, err = self._run(nj, allow=True)
        self.assertEqual((err, out[0].address, "Outside NYC" in out[0].note), (None, "99 Provost Street, Jersey City, NJ 07302", True))
    def test_strict_mode_rejects_new_jersey_stores_and_reports(self):
        out, err = self._run([{"category": "shop", "name": "ShopRite", "lat": "40.7236", "lon": "-74.0393", "osm_type": "node", "osm_id": 9, "address": {"house_number": "99", "road": "Provost Street", "city": "Jersey City", "postcode": "07302"}},
                              {"category": "shop", "name": "ShopRite", "lat": "40.85", "lon": "-74.00", "osm_type": "node", "osm_id": 8, "address": {"road": "West Central Boulevard", "postcode": "07650"}}])
        self.assertEqual((out, err), ([], "2 result(s) outside the five boroughs ignored"))
    def test_borough_label_and_multivalue_housenumber(self):
        out, _ = self._run([{"category": "shop", "name": "Key Food", "lat": "40.727", "lon": "-73.86", "osm_type": "way", "osm_id": 5, "address": {"house_number": "9202;92-2", "road": "63rd Drive", "city": "New York", "postcode": "11374"}},
                            {"category": "shop", "name": "Key Food", "lat": "40.69", "lon": "-73.99", "osm_type": "node", "osm_id": 6, "address": {"house_number": "102", "road": "Montague Street", "city": "New York", "postcode": "11201"}},
                            {"category": "shop", "name": "Key Food", "lat": "40.70", "lon": "-73.99", "osm_type": "node", "osm_id": 7, "address": {"road": "Foo St", "county": "Nassau County"}},          # no postcode, wrong county
                            {"category": "shop", "name": "Key Food", "lat": "40.68", "lon": "-73.97", "osm_type": "node", "osm_id": 10, "address": {"road": "Bar St", "county": "Kings County"}}], "key_food")   # no postcode, NYC county
        addrs = sorted(x.address for x in out)
        self.assertEqual(addrs, ["102 Montague Street, Brooklyn, NY 11201", "63rd Drive, Queens, NY".replace("63rd", "9202 / 92-2 63rd") + " 11374", "Bar St, Brooklyn, NY"])


class AuditRegressions(unittest.TestCase):
    """False matches found auditing the user's real catalog_10025.json."""
    def test_prepared_meals_not_staples(self):
        for n, f in [("Earth Grown Butter Chickpea", None), ("Earth Grown Lentil and Veggie", None), ("French Toast Bread, White Chocolate", None)]:
            self.assertIsNone(match_food(n), n)
        self.assertEqual(match_food("Bob's Red Mill Red Lentils"), "Lentils"); self.assertEqual(match_food("Organic Chickpeas 15 oz"), "Chickpeas")
    def test_gemini_retries_transient_503_without_caching_failure(self):
        from unittest import mock
        g = GeminiExtractor(Cache(tempfile.mktemp(), True), Budget()); calls = []
        def flaky(p):
            calls.append(1)
            if len(calls) < 3: raise RuntimeError("503 UNAVAILABLE")
            return {"products": [{"source": 0, "name": "Penne", "price_text": "$0.99", "size_text": "16 oz"}]}
        g.raw_call = flaky
        with mock.patch("time.sleep"): per, st = g.extract_many(["Penne 16 oz $0.99"])
        self.assertEqual((len(calls), len(per[0])), (3, 1))
    def test_nearer_snippet_store_replaces_far_structured_one(self):
        from unittest import mock
        from thyme_research.models import Store
        from thyme_research.stores import find_stores
        far = Store("whole_foods", "Whole Foods", "301 West 50th Street", 40.76, -73.98, 4.18, "store", "osm-nominatim", "u", True)
        near = Store("whole_foods", "Whole Foods", "808 Columbus Ave", 40.79, -73.96, 0.36, "store", "tavily-snippet+geocoder", "u", True)
        with mock.patch("thyme_research.stores.geocode_zip", lambda z, c: {"lat": 40.7975, "lon": -73.9683, "place": "x", "source": "t"}), \
             mock.patch("thyme_research.stores.osm_stores", lambda g, c, r: ([], "down")), \
             mock.patch("thyme_research.stores.nominatim_stores", lambda g, r, k, c, *a: ([far], None)), \
             mock.patch("thyme_research.stores.tavily_store_fallback", lambda *a: [near]):
            out, _, _ = find_stores("10025", ["whole_foods"], Cache(tempfile.mktemp(), True), object())
        self.assertEqual(out[0].address, "808 Columbus Ave")


class LocationAudit(unittest.TestCase):
    """From the user's real catalog: Aldi URL with postal_code=74361 (Oklahoma) and Instacart-style storefront prices."""
    def test_url_zip(self):
        from thyme_research.nyc import url_postal_ok
        self.assertFalse(url_postal_ok("https://www.aldi.us/landing?product_id=1&retailer_id=12&postal_code=74361"))
        self.assertTrue(url_postal_ok("https://www.aldi.us/landing?postal_code=10025")); self.assertTrue(url_postal_ok("https://www.aldi.us/product/x"))
    def test_storefront_scope_and_wrong_zip_dropped(self):
        al = RETAILERS["aldi"]; raw = X.structured_products(LD.replace("Organic Old Fashioned Rolled Oats 42 oz", "Millville Old Fashioned Rolled Oats 42 oz"))
        o, _ = to_offers(raw, al, "https://shop.aldi.us/store/aldi/storefront", "t", "published"); self.assertEqual(o[0].location_scope, "storefront-unconfirmed-region")
        o, _ = to_offers(raw, al, "https://www.aldi.us/product/x-0001", "t", "published"); self.assertEqual(o[0].location_scope, "unknown")
        o, d = to_offers(raw, al, "https://www.aldi.us/landing?postal_code=74361", "t", "published"); self.assertEqual((o, d["url-points-to-non-nyc-zip"]), ([], 1))
    def test_flavored_tomatoes_excluded(self):
        self.assertIsNone(match_food("Casa Mamita Diced Tomatoes with Green Chilies")); self.assertEqual(match_food("Diced Tomatoes"), "Tomatoes")


class Registry(unittest.TestCase):
    def test_urls(self):
        self.assertEqual(retailer_for_url("https://www.traderjoes.com/home/products/pdp/x").key, "trader_joes")
        self.assertIsNone(retailer_for_url("https://evil.com/traderjoes.com"))
        self.assertEqual(set(RETAILERS), {"trader_joes", "whole_foods", "target", "freshdirect", "aldi", "shoprite", "key_food", "lidl"})

if __name__ == "__main__": unittest.main()
