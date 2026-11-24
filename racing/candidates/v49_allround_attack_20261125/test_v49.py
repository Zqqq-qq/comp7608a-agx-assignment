import unittest
import agent as A
def obs(wet=0., lap=1, k=.008):
    return {"phase":"race","weather":{"track_wetness":wet,"rain_intensity":0.,"condition":"dry"},
     "self":{"status":"racing","pit_state":0,"pit_stops":0,"lap":lap,
     "compound":"soft","speed_mps":40.,"n":.1,"heading_error":.005,
     "yaw_rate":.01,"front_sliding":False,"rear_sliding":False,
     "steer":0.,"ers_soc_mj":3.,"tyre_wear":[.04]*4,"tyre_temp_c":[80.]*4},
     "preview":{"rows":[[i*15.,k,0.,8.,8.,0] for i in range(1,25)]},"rivals":[]}
class TestV49(unittest.TestCase):
 def setUp(self): A.init({})
 def test_corner_open(self):
  o=obs(); self.assertGreater(A._v49_corner_lift(o,A._road_preview(o),0.,40.,.1,.005),0.)
 def test_corner_slide(self):
  o=obs(); o["self"]["rear_sliding"]=True
  self.assertEqual(A._v49_corner_lift(o,A._road_preview(o),0.,40.,.1,.005),0.)
 def test_corner_wet(self):
  o=obs(.95);self.assertEqual(A._v49_corner_lift(o,A._road_preview(o),.95,40.,.1,.005),0.)
 def test_pit_late(self):
  self.assertEqual(A._pit_action(obs(lap=1)),(False,None))
  A.init({});self.assertEqual(A._pit_action(obs(lap=2)),(True,"medium"))
 def test_pit_wear(self):
  o=obs();o["self"]["tyre_wear"]=[.08]*4
  self.assertEqual(A._pit_action(o),(True,"medium"))
 def test_ers(self):
  o=obs(k=.002);self.assertEqual(A._v49_ers_mode(o,A._road_preview(o),40.,.1,.005,.8,0.,1),3)
 def test_action_range(self):
  for wet in (0.,.5,.95):
   A.init({});a=A.act(obs(wet))
   self.assertTrue(0<=a["throttle"]<=1 and 0<=a["brake"]<=1)
   self.assertTrue(-1<=a["steer"]<=1 and a["ers_mode"] in (0,1,2,3))
if __name__=="__main__":unittest.main()
