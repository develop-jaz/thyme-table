import unittest
from live import validate
from engine import plan
class LiveTests(unittest.TestCase):
 def test_source_gate(self):
  s={'name':'Test','address':'Test address','distance':1,'source':'https://example.com/store'}
  o={'food':'Oats','store':'Test','grams':500,'price':3,'organic':False,'source':'https://example.com/oats','product':'Oats','scope':'retailer-published'}
  self.assertEqual(validate({'stores':[s],'offers':[o]},{s['source']})[1],[])
  self.assertEqual(len(validate({'stores':[s],'offers':[o]},{s['source'],o['source']})[1]),1)
 def test_no_fallback(self):
  self.assertFalse(plan(60,7,1,1400,100,'Omnivore',[],False,2,'Balanced',{},'10025',[],{'Test':{'distance':1}})['ok'])

class FlexibleTests(unittest.TestCase):
 def test_user_input_interpretation(self):
  from live import normalize
  d=normalize({'diet':'Omnivore','avoid':['Plain Greek yogurt'],'organic':True,'pantry':{'eggs':300,'Ranch seasoning':None},'pantry_seasonings':['salt','pepper','sage','cinnamon'],'foods':{'Turkey': [120,24]},'recipes':[{'slot':'Lunch','name':'Turkey bowl','ingredients':{'turkey':150,'Brown rice':80},'instructions':'Cook turkey and rice.'}]})
  self.assertEqual(d['pantry']['Eggs'],300)
  self.assertEqual(d['avoid'],[])
  self.assertIn('Turkey',d['dynamic_foods'])
  self.assertEqual(d['recipes'][0]['ingredients']['Turkey'],150)
