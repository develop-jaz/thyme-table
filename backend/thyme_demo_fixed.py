import os,re,json,time
import streamlit as st
from dotenv import load_dotenv
from engine import plan,FOODS,STORES,RECIPES
load_dotenv()
st.set_page_config(page_title='Thyme Table',page_icon='🌱')
st.markdown('''<style>.stApp{background:#FFF9E8} h1,h2,h3{color:#2539B9!important} [data-testid=stMetric]{background:#C8ED42;padding:14px;border-radius:14px}.stButton button,.stFormSubmitButton button{background:#2539B9;color:white;border-radius:30px}</style><div style="height:14px;background:repeating-conic-gradient(#2539B9 0% 25%,#C8ED42 0% 50%,#FF7836 0% 75%,#A92D43 0% 100%) 0 0/28px 28px"></div>''',unsafe_allow_html=True)
st.title('thyme table.')
st.markdown('**Good food. More thyme.**')
st.info('Demo mode: illustrative grocery prices and modeled NYC stores, not live inventory. Nutrition estimates; not allergy-safe.')
with st.form('plan'):
 st.header('Plan your week')
 a,b=st.columns(2); budget=a.number_input('Weekly grocery budget ($)',1.,1000.,60.); days=b.selectbox('Number of days',range(1,8),index=6); people=a.number_input('People',1,6,1); cal=b.number_input('Daily calorie target (optional)',0,6000,1400); protein=a.number_input('Daily protein goal (g)',0,400,100); maxstores=b.selectbox('Maximum stores',[1,2,3],index=1)
 location=st.text_input('Neighborhood or ZIP code','10025'); prefs=st.text_area('Meal preferences and dietary restrictions',"Organic where possible. I don't like plain Greek yogurt."); pantry=st.text_area('Ingredients you already own','Half a dozen eggs. Ranch seasoning, salt, pepper, sage, cinnamon'); priority=st.radio('Shopping priority',['Lowest cost','Fewest stops','Balanced'],index=2); go=st.form_submit_button('Generate my plan',use_container_width=True)
if go:
 st.session_state.pop('demo_result',None)
 if location.strip()!='10025': st.error('Demo catalog covers ZIP 10025 only.');st.stop()
 key=(prefs,pantry)
 if st.session_state.get('demo_key')!=key or st.session_state.get('demo_data',(None,None))[1]!='Live Gemini interpretation':
  try:
   from google import genai
   with st.spinner('Gemini is interpreting your preferences…'):
    client=genai.Client(api_key=os.environ['GEMINI_API_KEY'])
    prompt='Return ONLY one JSON object with keys diet (Omnivore, Vegetarian or Vegan), avoid (list of exact ingredient names), organic (boolean), pantry (list of objects with food and grams), unresolved (list of unsupported restrictions). Allowed ingredients: '+str(list(FOODS))+'. Plain Greek yogurt is absent; flavored yogurt is distinct. Six eggs = 300 edible grams. Ignore seasonings with unknown quantities. Flag allergies as unresolved. User data: '+json.dumps({'preferences':prefs,'pantry':pantry})
    response=client.models.generate_content(model=os.getenv('GEMINI_MODEL','gemini-3.5-flash-lite'),contents=prompt)
    raw=response.text or ''
    d=None
    for match in re.finditer(r'\{',raw):
     try:
      candidate,_=json.JSONDecoder().raw_decode(raw[match.start():])
      if isinstance(candidate,dict) and all(k in candidate for k in ('diet','avoid','organic','pantry','unresolved')):
       d=candidate;break
     except ValueError: pass
    if d is None: raise ValueError('No usable preference object returned')
    if d['diet'] not in ('Omnivore','Vegetarian','Vegan') or not isinstance(d['organic'],bool) or not all(isinstance(d[k],list) for k in ('avoid','pantry','unresolved')): raise ValueError('Invalid preference fields')
    mode='Live Gemini interpretation'
  except Exception as exc:
   st.error('Live Gemini interpretation failed: '+type(exc).__name__+'. No preset interpretation was used.');st.write(str(exc).replace(os.getenv('GEMINI_API_KEY') or 'NO_KEY','[redacted]'));st.stop()
  st.session_state.demo_key=key;st.session_state.demo_data=(d,mode)
 d,mode=st.session_state.demo_data
 # Plain Greek yogurt is not sold in this demo catalog. Only waive this exact dislike, never allergies.
 if re.search(r"(?:don't like|do not like|dislike|prefer not to eat)\s+plain greek yogurt",prefs,re.I) and not re.search(r'allerg|intoleran|anaphyla',prefs,re.I):
  d=dict(d)
  for field in ('avoid','unresolved'):
   d[field]=[f for f in d[field] if not (isinstance(f,str) and f.strip().lower()=='plain greek yogurt')]
 names={f.casefold():f for f in FOODS}
 d=dict(d); d['avoid']=[names.get(f.casefold(),f) if isinstance(f,str) else f for f in d['avoid']]
 if d['unresolved'] or any(not isinstance(f,str) or f not in FOODS for f in d['avoid']):st.error('Unsupported restrictions: '+str(d['unresolved'] or d['avoid']));st.stop()
 p={x['food']:x['grams'] for x in d['pantry'] if x['food'] in FOODS and 0<x['grams']<100000}
 with st.spinner('Optimizing grocery basket…'):
  r=plan(budget,days,people,cal,protein,d['diet'],d['avoid'],d['organic'],maxstores,priority,p,location)
 st.session_state.demo_result=(r,d,mode)
if 'demo_result' in st.session_state:
 r,d,mode=st.session_state.demo_result;st.caption(mode+' · illustrative prices · local optimization');st.caption('Preferences applied: '+d['diet']+(' · Organic preferred' if d['organic'] else '')+(' · Avoiding '+', '.join(d['avoid']) if d['avoid'] else ''))
 if not r['ok']:st.error(r['message']);st.stop()
 a,b,c=st.columns(3);a.metric('Basket total',f"${r['cost']:.2f}");b.metric('Budget left',f"${r['budget']-r['cost']:.2f}");c.metric('Stores',len(r['stores']))
 for w in r['warnings']:st.warning(w)
 shop,meals,evidence=st.tabs(['Shopping plan','Weekly meals','Evidence'])
 with shop:
  for s in r['stores']:
   st.subheader(s);st.caption(STORES[s]['address']+' · modeled location')
   for j,i in enumerate(r['items']):
    if i['store']==s:st.checkbox(f"{i['food']} · {i['packs']} × {i['size']} g · ${i['cost']:.2f}",key=r['id']+str(j))
 with meals:
  for day in range(1,r['days']+1):
   with st.expander(f'Day {day}',expanded=day==1):
    for m in r['meals']:
     if m['day']==day:st.write(f"**{m['slot']}: {m['name']}** · {m['cal']:.0f} kcal · {m['protein']:.0f}g protein");st.write(m['instructions'])
 with evidence:
  st.dataframe(r['daily']);st.dataframe(r['accounting']);st.dataframe(r['alternatives'])
