import unittest
from engine import plan
class Tests(unittest.TestCase):
 def test_cases(self):
  cases=[(60,7,1,'Omnivore',[],2),(45,7,1,'Omnivore',[],1),(70,7,1,'Vegan',[],2),(70,7,1,'Vegetarian',[],1),(80,3,2,'Omnivore',['Chicken'],2),(30,2,1,'Omnivore',['Flavored yogurt'],1),(1,7,1,'Omnivore',[],1),(60,7,1,'Vegan',['Oats','Bread','Tofu'],2),(60,3,1,'Omnivore',['Peanut butter'],3),(100,2,4,'Omnivore',[],2)]
  for idx,(b,d,p,diet,avoid,m) in enumerate(cases):
   with self.subTest(case=idx+1):
    r=plan(b,d,p,1400,100,diet,avoid,True,m,'Balanced',{'Eggs':300},'10025')
    if idx in (6,7):self.assertFalse(r['ok']);continue
    self.assertTrue(r['ok'],r);self.assertLessEqual(r['cost'],b);self.assertLessEqual(len(r['stores']),m);self.assertEqual(len(r['meals']),3*d);self.assertTrue(all(a['leftover']>=0 for a in r['accounting']))
    banned=set(avoid)|({'Chicken','Tuna'} if diet!='Omnivore' else set())|({'Eggs','Flavored yogurt'} if diet=='Vegan' else set())
    self.assertFalse(any(banned.intersection(x['ingredients']) for x in r['meals']))
if __name__=='__main__':unittest.main()
