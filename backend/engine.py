import itertools, math, uuid
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
# kcal and protein per 100g; package grams; illustrative base price; organic available
FOODS={'Oats':(380,13,500,2.99,True),'Banana':(89,1.1,600,1.99,True),'Flavored yogurt':(90,9,150,1.29,False),'Eggs':(143,13,600,3.99,True),'Chicken':(120,23,454,6.99,True),'Tofu':(145,16,454,2.99,True),'Black beans':(130,8,250,1.29,True),'Brown rice':(360,7.5,907,4.49,True),'Broccoli':(35,2.4,454,1.99,True),'Spinach':(23,2.9,142,2.29,True),'Corn tortillas':(218,5.7,300,1.99,False),'Salsa':(35,1,340,2.49,False),'Peanut butter':(590,25,454,2.49,False),'Lentils':(350,25,454,2.49,True),'Pasta':(350,12,454,1.49,False),'Tomatoes':(25,1,400,1.49,True),'Onion':(40,1,300,0.99,False),'Olive oil':(884,0,250,4.99,False),'Chickpeas':(164,9,250,1.29,True),'Apple':(52,.3,600,2.99,True),'Potato':(77,2,900,2.99,True),'Carrots':(41,.9,454,1.49,True),'Tuna':(116,26,113,1.49,False),'Bread':(250,10,450,2.49,False)}
STORES={'Trader Joe’s':{'address':'670 Columbus Ave, New York, NY','distance':0.6},'Whole Foods':{'address':'808 Columbus Ave, New York, NY','distance':0.8},'Target':{'address':'795 Columbus Ave, New York, NY','distance':0.8}}
# Each recipe uses raw/dry weights except drained beans and ready-to-eat items.
RECIPES=[]
def add(slot,name,ingredients,instructions): RECIPES.append(dict(slot=slot,name=name,ingredients=ingredients,instructions=instructions))
add('Breakfast','Banana peanut butter oats',{'Oats':80,'Banana':120,'Peanut butter':30},'Cook oats in water; top with banana and peanut butter.')
add('Breakfast','Berry-style yogurt oats',{'Oats':65,'Flavored yogurt':150,'Banana':100,'Peanut butter':20},'Soak oats in water or cook; add yogurt, banana and peanut butter.')
add('Breakfast','Egg and potato skillet',{'Eggs':150,'Potato':250,'Spinach':40,'Olive oil':8},'Dice and cook potato in oil, add spinach and eggs; cook through.')
add('Breakfast','Tofu breakfast tacos',{'Tofu':180,'Corn tortillas':90,'Salsa':40,'Spinach':30},'Crumble and heat tofu with spinach; serve in warmed tortillas with salsa.')
add('Breakfast','Apple peanut butter toast',{'Bread':120,'Apple':150,'Peanut butter':35},'Toast bread and spread peanut butter; serve with apple.')
for slot in ['Lunch','Dinner']:
 for name,ing,ins in [
 ('Chicken rice bowl',{'Chicken':160,'Brown rice':90,'Broccoli':100,'Salsa':40},'Cook rice and chicken thoroughly; steam broccoli and top with salsa.'),
 ('Chicken bean tacos',{'Chicken':140,'Black beans':100,'Corn tortillas':90,'Salsa':40},'Cook chicken thoroughly; heat beans and tortillas; assemble with salsa.'),
 ('Tofu broccoli bowl',{'Tofu':200,'Brown rice':90,'Broccoli':100,'Olive oil':8},'Cook rice; sauté tofu and broccoli in oil.'),
 ('Lentil tomato pasta',{'Lentils':90,'Pasta':85,'Tomatoes':120,'Onion':30},'Simmer lentils until tender; cook pasta and combine with simmered tomatoes and onion.'),
 ('Black bean rice bowl',{'Black beans':200,'Brown rice':100,'Salsa':50,'Spinach':40},'Cook rice; heat beans and spinach; finish with salsa.'),
 ('Chickpea potato stew',{'Chickpeas':180,'Potato':250,'Tomatoes':100,'Carrots':80,'Olive oil':8},'Simmer diced vegetables and chickpeas in water until tender; finish with oil.'),
 ('Tuna tomato pasta',{'Tuna':113,'Pasta':100,'Tomatoes':100,'Olive oil':8},'Cook pasta; toss with warmed tomatoes, tuna and oil.'),
 ('Egg fried rice',{'Eggs':150,'Brown rice':100,'Carrots':80,'Olive oil':8},'Cook rice; sauté carrots and scramble eggs thoroughly; combine.')]: add(slot,name,ing,ins)
def nutrition(r): return tuple(sum(FOODS[f][i]*g/100 for f,g in r['ingredients'].items()) for i in [0,1])
def plan(budget,days,people,calories,protein,diet,avoid,organic,maxstores,priority,pantry,zip_code,live_offers=None,live_stores=None,extra_recipes=None, dynamic_foods=None, strict_live=False):
 food_db={**FOODS,**(dynamic_foods or {})}
 def nutrition(r): return tuple(sum(food_db[f][i]*g/100 for f,g in r["ingredients"].items()) for i in [0,1])
 stores_db=STORES if live_stores is None else live_stores
 banned=set(avoid)|({'Chicken','Tuna'} if diet!='Omnivore' else set())|({'Eggs','Flavored yogurt'} if diet=='Vegan' else set())
 recipes=[r for r in (([] if strict_live else RECIPES)+(extra_recipes or [])) if not banned.intersection(r['ingredients'])]; foods=list(food_db); R=len(recipes); F=len(foods)
 if any(not any(r['slot']==s for r in recipes) for s in ['Breakfast','Lunch','Dinner']):return {'ok':False,'message':'No compatible recipe for every meal slot. Try fewer exclusions.'}
 candidates=[]
 for count in range(1,min(maxstores,len(stores_db))+1):
  for stores in itertools.combinations(stores_db,count):
   offers=[]
   for f in foods:
    for s in stores:
     if live_offers is not None:
      offers.extend((f,s,o["grams"],o["price"],o["organic"]) for o in live_offers if o["food"]==f and o["store"]==s)
      continue
     base=FOODS[f][3]; factor={'Trader Joe’s':1,'Whole Foods':1.22,'Target':.94}[s]; org=FOODS[f][4] and s!='Target'; price=round(base*factor,2); offers.append((f,s,FOODS[f][2],price,org))
   if not offers and not pantry:continue
   O=len(offers); N=R+O+4; obj=np.zeros(N); obj[R:R+O]=[o[3]+(.35 if organic and food_db[o[0]][4] and not o[4] else 0) for o in offers];obj[-4:]=[.008,.004,.15,.04]; rows=[]; lo=[]; hi=[]
   def constraint(a,l,h):rows.append(a);lo.append(l);hi.append(h)
   for slot in ['Breakfast','Lunch','Dinner']:
    a=np.zeros(N);a[:R]=[int(r['slot']==slot) for r in recipes];constraint(a,days,days)
   for f in foods:
    a=np.zeros(N);a[:R]=[r['ingredients'].get(f,0)*people for r in recipes];a[R:R+O]=[-o[2] if o[0]==f else 0 for o in offers];constraint(a,-np.inf,pantry.get(f,0))
   a=np.zeros(N);a[R:R+O]=[o[3] for o in offers];constraint(a,0,budget+1e-7)
   for i,target in enumerate([calories,protein]):
    if target:
     a=np.zeros(N);a[:R]=[nutrition(r)[i] for r in recipes];a[-4+i*2]=1;a[-3+i*2]=-1;constraint(a,target*days,target*days)
   upper=np.full(N,np.inf);upper[:R]=days;
   for j,o in enumerate(offers):
    if o[0] in banned:upper[R+j]=0
   res=milp(obj,integrality=np.r_[np.ones(R+O),np.zeros(4)],bounds=Bounds(np.zeros(N),upper),constraints=LinearConstraint(np.array(rows),lo,hi),options={'time_limit':1.5})
   if res.x is None:continue
   x=np.rint(res.x[:R+O]).astype(int); items=[dict(food=o[0],store=o[1],size=o[2],packs=int(x[R+j]),cost=round(o[3]*x[R+j],2),organic=o[4]) for j,o in enumerate(offers) if x[R+j]>0];cost=round(sum(i['cost'] for i in items),2);used=sorted(set(i['store'] for i in items));
   if cost>budget+1e-6 or any(sum(r['ingredients'].get(f,0)*int(x[j])*people for j,r in enumerate(recipes))>pantry.get(f,0)+sum(i['packs']*i['size'] for i in items if i['food']==f) for f in foods):continue
   if any(sum(x[j] for j,r in enumerate(recipes) if r['slot']==s)!=days for s in ['Breakfast','Lunch','Dinner']):continue
   score=float(res.fun)+({'Lowest cost':0,'Balanced':3,'Fewest stops':100}[priority])*len(used)+(sum(stores_db[s]['distance'] for s in used) if priority=='Balanced' and (live_stores is not None or zip_code=='10025') else 0)
   candidates.append((score,cost,used,items,x,res.status))
 if not candidates:return {'ok':False,'message':'No feasible plan found within the budget and exclusions in this catalog. Increase budget or relax exclusions. Solver time limits may also prevent finding a plan.'}
 candidates.sort(key=lambda c:c[0]);_,cost,stores,items,x,status=candidates[0]; meals=[]; daily=[dict(day=d+1,calories=0,protein=0) for d in range(days)]
 for slot in ['Breakfast','Lunch','Dinner']:
  chosen=[r for j,r in enumerate(recipes) if r['slot']==slot for _ in range(x[j])];chosen.sort(key=lambda r:nutrition(r)[1],reverse=True);order=sorted(range(days),key=lambda d:daily[d]['protein']);
  for d,r in zip(order,chosen):
   cal,pro=nutrition(r);daily[d]['calories']+=cal;daily[d]['protein']+=pro;meals.append(dict(**r,day=d+1,cal=cal,protein=pro))
 warnings=[]
 if any((calories and abs(d['calories']-calories)>calories*.15) or (protein and d['protein']<protein) for d in daily):warnings.append('Some days miss nutrition goals; review daily totals.')
 if live_stores is None and zip_code!='10025':warnings.append('Only ZIP 10025 is modeled; store locations are not local to other ZIPs.')
 if status!=0:warnings.append('Solver returned a feasible plan without proving optimality.')
 accounting=[]
 for f in foods:
  need=sum(m['ingredients'].get(f,0)*people for m in meals);buy=sum(i['size']*i['packs'] for i in items if i['food']==f)
  if need or buy:accounting.append(dict(ingredient=f,required=need,pantry=pantry.get(f,0),purchased=buy,leftover=pantry.get(f,0)+buy-need))
 return dict(ok=True,id=uuid.uuid4().hex,cost=cost,budget=budget,days=days,stores=stores,items=items,meals=meals,daily=[{k:round(v,1) for k,v in d.items()} for d in daily],warnings=warnings,accounting=accounting,alternatives=[dict(stores=', '.join(c[2]) or 'Pantry only',cost=c[1],stops=len(c[2])) for c in candidates])
