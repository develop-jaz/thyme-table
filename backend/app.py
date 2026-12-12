import streamlit as st
from dotenv import load_dotenv
from google import genai
import os
from engine import plan
from live import interpret,discover,adapt_recipes
from engine import FOODS
load_dotenv()
st.set_page_config(page_title='Thyme Table',page_icon='🌱',layout='centered')
st.markdown('''<style>.stApp{background:#FFF9E8;color:#182E24} h1,h2,h3{color:#2539B9!important;font-weight:900!important;letter-spacing:-1px} .stButton button,.stFormSubmitButton button{background:#2539B9;color:white;border:0;border-radius:40px;font-weight:800} [data-testid=stMetric]{background:#C8ED42;padding:14px;border-radius:14px} .brand{font-size:38px;font-weight:950;color:#2539B9;letter-spacing:-2px}.quilt{height:12px;background:repeating-conic-gradient(#C8ED42 0% 25%,#FF7836 0% 50%,#2539B9 0% 75%,#A92D43 0% 100%) 0 0/24px 24px;border-radius:5px} input,textarea{border-radius:14px!important}</style><div class="quilt"></div><div class="brand">thyme table.</div>''',unsafe_allow_html=True)
st.markdown('<div style="background:#C8ED42;color:#2539B9;padding:20px;border-radius:18px;font-size:24px;font-weight:900">Fresh food. Fresh thinking. ✳</div>',unsafe_allow_html=True)
st.title('Plan your week')
st.caption('Good food. More thyme.')
with st.form('inputs'):
 a,b=st.columns(2)
 budget=a.number_input('Weekly grocery budget ($)',1.,10000.,60.);days=b.selectbox('Number of days',range(1,8),index=6,format_func=lambda n:f'{n} days')
 people=a.number_input('People',1,12,1);cal=b.number_input('Daily calorie target (optional)',0,6000,1400,100)
 protein=a.number_input('Daily protein goal (g)',0,400,100,5);maxstores=b.selectbox('Maximum stores',[1,2,3],index=1,format_func=lambda n:f'{n} stores')
 location=st.text_input('Neighborhood or ZIP code','10025');prefs=st.text_area('Meal preferences and dietary restrictions',"Organic where possible. I don't like plain Greek yogurt.",height=90);pantry=st.text_area('Ingredients you already own','Half a dozen eggs. Ranch seasoning, salt, pepper, sage, cinnamon',height=75)
 priority=st.radio('Shopping priority',['Lowest possible price','Fewest stores and shortest travel','Balance savings and convenience'],index=2)
 run=st.form_submit_button('Generate my plan',use_container_width=True)
if run:
 st.session_state.pop('result',None)
 if not os.getenv('GEMINI_API_KEY'): st.error('Add GEMINI_API_KEY to your .env file and restart.');st.stop()
 if not os.getenv('TAVILY_API_KEY'): st.error('Add TAVILY_API_KEY to your .env file and restart.');st.stop()
 if not location.strip():st.error('Enter a ZIP code or neighborhood.');st.stop()
 stage='Connecting to Gemini'
 try:
  client=genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
  stage='Preference interpretation'
  with st.spinner('Understanding your preferences…'): 
   k=(prefs,pantry)
   if st.session_state.get('interpret_key')!=k:
    st.session_state.interpreted=interpret(client,prefs,pantry);st.session_state.interpret_key=k
   d=st.session_state.interpreted
  if d.get('unresolved'): st.warning('Some preferences need clarification: '+str(d['unresolved']));st.stop()
  stage='Grocery research'
  with st.spinner('Searching nearby stores and published grocery prices…'): 
   k=(location,prefs,pantry,tuple(d['avoid']),tuple(dict.fromkeys(list(FOODS)+list(d['dynamic_foods']))))
   if st.session_state.get('research_key')!=k:
    status=st.empty()
    st.session_state.research=discover(client,location,d['avoid'],list(k[4]),status.caption);st.session_state.research_key=k
    status.empty()
    st.session_state.pop('adapted',None)
   stores,offers=st.session_state.research
  if len({o['food'] for o in offers}|set(d['pantry']))<5:
   st.error(f'Insufficient grocery price coverage: {len(offers)} offers. This is a data limitation, not a dietary or budget failure.');st.dataframe(offers);st.stop()
  stage='Recipe generation'
  with st.spinner('Creating meals from available groceries…'):
   if 'adapted' not in st.session_state: st.session_state.adapted=adapt_recipes(client,d,prefs,offers)
   recipes=st.session_state.adapted
  if len({r['slot'] for r in recipes})<3:
   st.error('Available groceries did not support all three meal slots. No budget conclusion can be made.');st.dataframe(offers);st.stop()
  stage='Optimization'
  with st.spinner('Balancing your basket and meals…'):
   r=plan(budget,days,people,cal,protein,d['diet'],d['avoid'],d.get('organic',False),maxstores,{'Lowest possible price':'Lowest cost','Fewest stores and shortest travel':'Fewest stops','Balance savings and convenience':'Balanced'}[priority],d['pantry'],location,offers,stores,recipes,d['dynamic_foods'],strict_live=True)
  st.session_state.result=(r,stores,offers,d)
 except Exception as e: st.error(f'{stage} stopped ({type(e).__name__}). See the specific reason below.');st.caption(str(e).replace(os.getenv('GEMINI_API_KEY') or 'NO_KEY', '[redacted]').replace(os.getenv('TAVILY_API_KEY') or 'NO_KEY','[redacted]')[:500]);st.stop()
if 'result' not in st.session_state:st.stop()
r,stores,offers,d=st.session_state.result
st.caption(f'Web-researched offers · {len(offers)} price records · {len(stores)} candidate stores. Prices and distances are AI-extracted, not independently verified; stock is not confirmed.')
for note in d.get('pantry_notes',[]):st.caption(note)
if d.get('pantry_seasonings'):st.caption('Optional pantry seasonings: '+', '.join(d['pantry_seasonings']))
if any(not s.get('distance_known',True) for s in stores.values()):st.warning('Some distances are unavailable; travel ranking is incomplete.')
if not r['ok']:st.error(r['message']);st.write('Available price records',offers);st.stop()
a,b,c=st.columns(3);a.metric('Basket total',f"${r['cost']:.2f}");b.metric('Budget left',f"${r['budget']-r['cost']:.2f}");c.metric('Stops',len(r['stores']))
for w in r['warnings']:st.warning(w)
shop,meals,evidence=st.tabs(['Shopping plan','Weekly table','Evidence'])
with shop:
 for s in r['stores']:
  st.subheader(s);st.caption(stores[s]['address']+(f" · approx. {stores[s]['distance']} mi" if stores[s].get('distance_known',True) else ' · distance unavailable'))
  for j,i in enumerate(r['items']):
   if i['store']!=s:continue
   o=next(o for o in offers if o['store']==s and o['food']==i['food'] and o['grams']==i['size'] and abs(o['price']*i['packs']-i['cost'])<.011 and o['organic']==i['organic'])
   st.checkbox(f"{o['product']} · {i['packs']} × {i['size']} g · ${i['cost']:.2f}",key=f"{r['id']}-{j}");st.markdown(f"[Price source]({o['source']}) · {o['scope']}")
 st.download_button('Download shopping list','\n'.join(f"{i['store']}: {i['food']} × {i['packs']} packages — ${i['cost']:.2f}" for i in r['items']),'shopping.txt')
with meals:
 for day in range(1,r['days']+1):
  with st.expander(f'Day {day}',expanded=day==1):
   for m in r['meals']:
    if m['day']==day:st.markdown(f"**{m['slot']} · {m['name']}** — {m['cal']:.0f} kcal / {m['protein']:.0f} g protein");st.caption(str(m['ingredients']));st.write(m['instructions'])
with evidence:
 st.write('Interpreted preferences', {k:v for k,v in d.items() if k!='recipes'});st.dataframe(r['daily']);st.dataframe(r['alternatives']);st.dataframe(r['accounting']);st.dataframe(offers);st.caption('Nutrition uses approximate generic ingredient values; daily goals are soft. No allergy safety guarantee. Travel is estimated, not routed.')
