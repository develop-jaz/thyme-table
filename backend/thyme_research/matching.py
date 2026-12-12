"""Deterministic product-name -> canonical food matching, plus sanity price bands ($/kg)."""
from __future__ import annotations
import re

def R(inc, exc, q, lo, hi): return dict(include=re.compile(inc, re.I), exclude=re.compile(exc, re.I), query=q, kg=(lo, hi))

_COMMON_EXC = r"\bcat\b|\bdog\b|\bpet\b|gift|sampler|\bkit\b|seasoning|candle|toy|breadstick|cracker|pretzel|crouton|sandwich cookie"
FOOD_RULES = {
 "Oats": R(r"\b(old[- ]fashioned|rolled)\b.*\boats?\b|\boats?\b.*\b(old[- ]fashioned|rolled)\b|\brolled oats\b", r"flavor|instant|\bbar|cookie|cereal|milk|granola|bites|snack|cup\b|packet|steel|muffin|"+_COMMON_EXC, "old fashioned rolled oats", 1, 14),
 "Banana": R(r"\bbananas?\b", r"chip|bread|baby|pur[eé]e|pudding|dried|flavor|yogurt|muffin|cake|plantain|cooking|smoothie|bar\b|"+_COMMON_EXC, "fresh bananas", .8, 9),
 "Flavored yogurt": R(r"\byogurt\b.*(strawberry|vanilla|blueberry|peach|raspberry|cherry|fruit|flavor)|(strawberry|vanilla|blueberry|peach|raspberry|cherry|fruit).*\byogurt\b", r"drink|smoothie|frozen|tube|kids|bar\b|parfait|"+_COMMON_EXC, "strawberry yogurt cup", 2, 28),
 "Eggs": R(r"\beggs?\b", r"substitute|white|noodle|nog|salad|plant|vegan|liquid|bites|chocolate|candy|hard|boiled|roll|bagel|sandwich|burrito|pasta|"+_COMMON_EXC, "large eggs dozen", 3, 26),
 "Chicken": R(r"chicken.*breast|breast.*chicken", r"bread|nugget|fried|cooked|canned|chunk|pouch|shelf|rotisserie|soup|broth|salad|sandwich|patt|tender|strip|cutlet|sausage|marinated|stuffed|"+_COMMON_EXC, "boneless skinless chicken breast", 5, 34),
 "Tofu": R(r"\btofu\b", r"sauce|marinated|noodle|soup|fried|baked|scramble|jerky|meat alternatives|"+_COMMON_EXC, "extra firm tofu", 3, 28),
 "Black beans": R(r"black beans?", r"refried|soup|dip|salsa|burrito|bowl|chip|rice|seasoned|"+_COMMON_EXC, "canned black beans", 1.5, 16),
 "Brown rice": R(r"brown rice", r"cake|cracker|chip|syrup|pasta|cooked|microwave|cup\b|bowl|ready|flour|seasoned|"+_COMMON_EXC, "long grain brown rice", 1.5, 14),
 "Broccoli": R(r"\bbroccoli\b", r"cheddar|cheese|soup|slaw|salad|burger|bites|tots|sauce|dressing|rice|stir|medley|"+_COMMON_EXC, "broccoli florets", 1.5, 18),
 "Spinach": R(r"\bspinach\b", r"dip|artichoke|pie|ravioli|tortellini|soup|wrap|pizza|salad kit|feta|tortilla|pasta|"+_COMMON_EXC, "fresh baby spinach", 3, 40),
 "Corn tortillas": R(r"corn tortillas?", r"chip|shell|taco kit|"+_COMMON_EXC, "corn tortillas", 2, 22),
 "Salsa": R(r"\bsalsa\b", r"chip|dip kit|queso|mix\b|dressing|"+_COMMON_EXC, "salsa jar", 3, 28),
 "Peanut butter": R(r"peanut butter", r"cup|cookie|bar\b|powder|pretzel|cracker|cereal|ice cream|filled|chocolate|granola|cookie|sandwich|"+_COMMON_EXC, "creamy peanut butter", 3, 32),
 "Lentils": R(r"\blentils?\b", r"soup|chip|pasta|snack|curry|ready|cooked|salad|crisps|veggie|vegetable|burger|patty|bolognese|masala|tikka|butter|"+_COMMON_EXC, "dry lentils", 2, 22),
 "Pasta": R(r"spaghetti|penne|rotini|fusilli|macaroni|linguine|rigatoni|\bpasta\b", r"sauce|salad|gnocchi|frozen|fresh|filled|stuffed|ravioli|tortellini|mac (&|and) cheese|cheese|kit|soup|meal|bowl|"+_COMMON_EXC, "dry spaghetti pasta", 1.5, 16),
 "Tomatoes": R(r"tomato(es)?", r"green chil|chilies|chiles|jalape|seasoned|with (garlic|basil|onion|herbs)|sun[- ]?dried|juice|soup|salsa|sauce|ketchup|pasta|paste|seed|plant|"+_COMMON_EXC, "canned diced tomatoes", 1.5, 22),
 "Onion": R(r"\bonions?\b", r"ring|dip|powder|soup|crispy|fried|salt|flakes|dried|green|bacon|dressing|pickled|sauce|"+_COMMON_EXC, "yellow onions", .8, 10),
 "Olive oil": R(r"olive oil", r"spray|mayo|dressing|vinaigrette|wipes|soap|tuna|sardine|chip|popcorn|sea salt|infused|butter|"+_COMMON_EXC, "extra virgin olive oil", 7, 55),
 "Chickpeas": R(r"chickpeas?|garbanzo", r"hummus|chip|flour|roasted|snack|pasta|salad|crisps|butter|veggie|vegetable|curry|masala|tikka|burger|patty|falafel|"+_COMMON_EXC, "canned chickpeas", 1.5, 16),
 "Apple": R(r"\bapples?\b", r"juice|sauce|cider|pie|chip|dried|butter|vinegar|fritter|turnover|sparkling|bar\b|pencil|pods|"+_COMMON_EXC, "fresh apples", 1, 12),
 "Potato": R(r"\bpotato(es)?\b", r"chip|fries|tots|mashed|frozen|sweet|salad|gnocchi|pierogi|bread|soup|hash|stick|"+_COMMON_EXC, "russet potatoes", .8, 10),
 "Carrots": R(r"\bcarrots?\b", r"cake|juice|baby food|dip|soup|ginger|pur[eé]e|ranch|dressing|"+_COMMON_EXC, "fresh carrots", .8, 12),
 "Tuna": R(r"\btuna\b", r"salad kit|noodle|casserole|helper|steak|sushi|"+_COMMON_EXC, "canned tuna", 6, 50),
 "Bread": R(r"\bbread\b", r"crumb|pudding|stick|cheesy|garlic|banana|dough|stuffing|bowl|pita|naan|flat|french toast|chocolate|cinnamon|brioche|cake|"+_COMMON_EXC, "whole wheat sandwich bread", 2.5, 20),
}
ORGANIC = re.compile(r"\borganic\b", re.I)


def match_food(name: str, hint: str | None = None):
    """Built-in 24-food matching (kept for compatibility); general matching lives in foodspec.match_in."""
    from .foodspec import builtin_specs, match_in
    return match_in(builtin_specs(), name, hint)


def price_band_ok(food: str, usd_per_kg: float) -> bool:
    lo, hi = FOOD_RULES[food]["kg"]
    return lo <= usd_per_kg <= hi
