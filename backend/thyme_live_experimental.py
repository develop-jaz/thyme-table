"""EXPERIMENTAL live-research entry point.  Run: python -m streamlit run thyme_live_experimental.py
The original thyme_demo_open.py and engine.py are untouched. This file is a thin dev UI over thyme_research.service."""
import os, re
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from thyme_research import service
from thyme_research.prefs import interpret, normalize
from thyme_research.retailers import RETAILERS, PRIORITY
from thyme_research.adapter import to_engine

load_dotenv()
st.set_page_config(page_title='Thyme Table (live research)', page_icon='🌱')
st.markdown('''<style>.stApp{background:#FFF9E8} h1,h2,h3{color:#2539B9!important} [data-testid=stMetric]{background:#C8ED42;padding:14px;border-radius:14px}.stButton button,.stFormSubmitButton button{background:#2539B9;color:white;border-radius:30px}</style><div style="height:14px;background:repeating-conic-gradient(#2539B9 0% 25%,#C8ED42 0% 50%,#FF7836 0% 75%,#A92D43 0% 100%) 0 0/28px 28px"></div>''', unsafe_allow_html=True)
st.title('thyme table.'); st.markdown('**Good food. More thyme.**')
st.warning('EXPERIMENTAL live research. Prices come from public retailer pages/search results and may differ from in-store prices. No mock prices are ever substituted. Not allergy-safe.')
with st.form('plan'):
    st.header('Plan your week')
    a, b = st.columns(2); budget = a.number_input('Weekly grocery budget ($)', 1., 1000., 60.); days = b.selectbox('Number of days', range(1, 8), index=6)
    people = a.number_input('People', 1, 6, 1); cal = b.number_input('Daily calorie target (optional)', 0, 6000, 1400); protein = a.number_input('Daily protein goal (g)', 0, 400, 100); maxstores = b.selectbox('Maximum stores', [1, 2, 3], index=1)
    location = st.text_input('NYC ZIP code (any borough)', '10025')
    prefs = st.text_area('Meal preferences and dietary restrictions', "Organic where possible. I don't like plain Greek yogurt.")
    pantry = st.text_area('Ingredients you already own', 'Half a dozen eggs. Ranch seasoning, salt, pepper, sage, cinnamon')
    priority = st.radio('Shopping priority', ['Lowest cost', 'Fewest stops', 'Balanced'], index=2)
    chosen = st.multiselect('Retailers to research', PRIORITY, default=PRIORITY, format_func=lambda k: RETAILERS[k].name)
    refresh = st.checkbox('Ignore cache (uses more API credits)', False)
    go = st.form_submit_button('Research groceries & plan', use_container_width=True)
if go:
    from thyme_research.nyc import borough_for_zip
    if not borough_for_zip(location.strip()): st.error('Enter a NYC ZIP code (Manhattan, Brooklyn, Queens, Bronx or Staten Island).'); st.stop()
    for k in ('GEMINI_API_KEY', 'TAVILY_API_KEY'):
        if not os.getenv(k): st.error(f'{k} missing from .env'); st.stop()
    if not os.getenv('FDC_API_KEY'): st.info('FDC_API_KEY not set: using the shared USDA DEMO_KEY (~30 lookups/hour). Free key: https://fdc.nal.usda.gov/api-key-signup')
    if re.search(r'allerg|anaphyla|celiac|intoleran', prefs, re.I): st.warning('Cannot verify allergens or medical dietary safety.')
    with st.status('Gemini plans -> USDA nutrition -> real grocery prices -> optimizer…', expanded=True) as status:
        res = service.plan_from_prompt(location.strip(), prefs, pantry, budget=budget, days=days, people=people, calories=cal, protein=protein,
                                       max_stores=maxstores, priority=priority, retailers=chosen, progress=lambda m: st.write(m), use_cache=not refresh)
        status.update(label=('Plan ready' if res['ok'] else f"Stopped at stage: {res['stage']}"), state='complete' if res['ok'] else 'error')
    st.session_state.res = res
res = st.session_state.get('res')
if res:
    for n in res.get('notes', []): st.warning(n)
    prop = res.get('proposal') or {}
    if prop: st.caption(f"Gemini understood: diet={prop.get('diet')} · avoid={prop.get('avoid')} · organic={prop.get('organic')} · pantry={list((prop.get('pantry') or {}).keys())} · {len(prop.get('foods', []))} foods researched")
    if not res['ok']: st.error(res['message'] + ' No substitute or mock prices were used.')
    cat = None
    if res.get('catalog'):
        from thyme_research.models import Catalog
        c = res['catalog']; st.caption(f"Catalog retrieved {c['created_at']} · ZIP {c['zip']} · {len(c['offers'])} validated offers · gate {'PASSED' if c['gate']['ok'] else 'FAILED'}")
    tabs = st.tabs(['Shopping plan', 'Weekly meals', 'Catalog & sources', 'Diagnostics'])
    with tabs[0]:
        if res['ok']:
            r = res['plan']
            a, b, c3 = st.columns(3); a.metric('Basket total', f"${r['cost']:.2f}"); b.metric('Budget left', f"${r['budget']-r['cost']:.2f}"); c3.metric('Stores', len(r['stores']))
            for w in r['warnings']: st.warning(w)
            for s in r['stores']:
                st.subheader(s)
                for j, src in enumerate(x for x in r.get('sources', []) if x['store'] == s):
                    st.checkbox(f"{src['food']} · {src['packs']} × {src['size_text']} · ${src['cost']:.2f} — {src['product'][:60]}  [{src['label']} · {src['location_scope']}]", key=r['id'] + s + str(j))
                    st.caption(f"{src['source_url']} · retrieved {src['retrieved_at']} · via {src['method']}")
    with tabs[1]:
        if res['ok']:
            r = res['plan']
            for day in range(1, r['days'] + 1):
                with st.expander(f'Day {day}', expanded=day == 1):
                    for m in r['meals']:
                        if m['day'] == day: st.write(f"**{m['slot']}: {m['name']}** · {m['cal']:.0f} kcal · {m['protein']:.0f}g protein"); st.write(m['instructions'])
    with tabs[2]:
        if res.get('catalog'):
            st.write('Stores'); st.dataframe(pd.DataFrame(res['catalog']['stores']))
            st.write('Offers'); st.dataframe(pd.DataFrame(res['catalog']['offers']))
        if res.get('nutrition'): st.write('Nutrition sources (USDA FoodData Central)'); st.dataframe(pd.DataFrame(res['nutrition']).T)
    with tabs[3]:
        st.json({k: res.get(k) for k in ('stage', 'proposal', 'recipes_priceable_by_slot')}); st.json((res.get('catalog') or {}).get('diagnostics', {}))
