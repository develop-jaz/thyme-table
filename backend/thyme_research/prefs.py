"""Gemini preference/pantry interpretation (copied logic from thyme_demo_open.py, Streamlit-free). Unrestricted natural language in."""
from __future__ import annotations
import json, os, re
from engine import FOODS
from .config import gemini_model


def interpret(prefs: str, pantry: str) -> dict:
    from google import genai
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    prompt = ('Interpret preferences and pantry independently. Return ONLY one JSON object with diet (Omnivore, Vegetarian or Vegan), avoid (list of exact catalog ingredient names to exclude), organic (boolean), pantry (list of objects with food and grams), unresolved (list of preferences not supported). Never treat pantry entries as exclusions. For dislikes of absent foods, return no exclusion. For nut avoidance exclude Peanut butter. Do not invent restrictions. Six eggs = 300 edible grams. Unknown pantry seasonings are optional and need no quantities. Catalog: '
              + str(list(FOODS)) + '. User data: ' + json.dumps({'preferences': prefs, 'pantry': pantry}))
    raw = client.models.generate_content(model=gemini_model(), contents=prompt).text or ''
    for m in re.finditer(r'\{', raw):
        try:
            c, _ = json.JSONDecoder().raw_decode(raw[m.start():])
        except ValueError:
            continue
        if isinstance(c, dict) and all(k in c for k in ('diet', 'avoid', 'organic', 'pantry', 'unresolved')):
            if c['diet'] in ('Omnivore', 'Vegetarian', 'Vegan') and isinstance(c['organic'], bool) and all(isinstance(c[k], list) for k in ('avoid', 'pantry', 'unresolved')):
                return c
    raise ValueError('No usable preference object returned')


def normalize(d, prefs, pantry):
    names = {f.casefold(): f for f in FOODS}
    d = dict(d); avoid = set(); notes = []; p = {}
    pantry_words = {x.strip().casefold() for x in re.split(r'[,;.]', pantry)}
    for f in d['avoid'] + d['unresolved']:
        if not isinstance(f, str): continue
        k = f.strip().casefold()
        if k in pantry_words and k not in prefs.casefold(): continue
        if k in names: avoid.add(names[k]); continue
        if 'plain greek yogurt' in k: continue
        if re.search(r'\bnuts?\b|peanuts?', k): avoid.add('Peanut butter'); continue
        notes.append('Not fully supported by this catalog: ' + f)
    if re.search(r'\bnuts?\b|peanuts?', prefs, re.I) and re.search(r'allerg|avoid|no |dislike|don.t like|free', prefs, re.I): avoid.add('Peanut butter')
    for x in d['pantry']:
        if not isinstance(x, dict): continue
        f = names.get(str(x.get('food', '')).casefold()); g = x.get('grams')
        if f and isinstance(g, (int, float)) and 0 < g < 100000: p[f] = g
    if re.search(r'half a dozen eggs|six eggs|6 eggs', pantry, re.I): p['Eggs'] = 300
    d['avoid'] = sorted(avoid); d['unresolved'] = []
    return d, p, notes
