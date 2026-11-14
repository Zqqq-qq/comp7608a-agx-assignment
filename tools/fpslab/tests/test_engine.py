import gzip
import hashlib
import json
import math
import tempfile
import unittest
from pathlib import Path

from fpslab.engine import Config, World
from fpslab.actions import validate
from fpslab.runner import run_match


class RulesTests(unittest.TestCase):
    def world(self):
        w=World({'buy_seconds':.05,'live_seconds':2,'plant_seconds':.1,'kit_seconds':.1,'no_kit_seconds':.2,'fuse_seconds':.5,'post_seconds':.05})
        w.phase='live'
        return w

    def test_legal_views_do_not_expose_enemy_private_state_or_seed(self):
        w=self.world();p,q=w.players[0],w.players[5]
        p.update(x=7.5,y=10.5,yaw=0);q.update(x=10.5,y=10.5)
        o=w.observe(0,True)
        self.assertTrue(o['visible'])
        for key in ['hp','cash','ammo','weapons','inventory']:self.assertNotIn(key,o['visible'][0])
        self.assertNotIn('seed',o);self.assertNotIn('map',w.observe(0,False))
        self.assertEqual(o['rules_version'],'fpslab-approx-0.3')

    def test_planted_bomb_survives_attackers_elimination(self):
        w=self.world();w.bomb.update(state='planted',position=[49,10,0],carrier=None,fuse_end_tick=15,site='A')
        for p in w.players[:5]:p['alive']=False
        w.objectives([validate({}) for _ in range(10)])
        self.assertEqual(w.phase,'live')
        w.tick=15;w.objectives([validate({}) for _ in range(10)])
        self.assertEqual(w.wins,[1,0]);self.assertEqual(w.round_history[0]['reason'],'bomb_explode')

    def test_fuse_expiration_precedes_same_tick_defuse(self):
        w=self.world();w.tick=10;p=w.players[5];p.update(x=49,y=10,z=0,vx=0,vy=0,has_kit=True)
        w.bomb.update(state='planted',position=[49,10,0],carrier=None,fuse_end_tick=10,site='A',defuser=5,defuse_duration=6,defuse_progress=5)
        a=[validate({}) for _ in range(10)];a[5]=validate({'use':'defuse'})
        w.objectives(a);self.assertEqual(w.round_history[0]['reason'],'bomb_explode')

    def test_defuse_progress_persists_and_cancel_resets(self):
        w=self.world();p=w.players[5];p.update(x=49,y=10,z=0,vx=0,vy=0,has_kit=True)
        w.bomb.update(state='planted',position=[49,10,0],carrier=None,fuse_end_tick=1000,site='A')
        a=[validate({}) for _ in range(10)];a[5]=validate({'use':'defuse'})
        for _ in range(4):w.tick+=1;w.objectives(a)
        self.assertEqual(w.bomb['defuse_progress'],4)
        w.objectives([validate({}) for _ in range(10)])
        self.assertEqual(w.bomb['defuse_progress'],0)
        for _ in range(6):w.tick+=1;w.objectives(a)
        self.assertEqual(w.round_history[-1]['reason'],'defuse')

    def test_half_time_resets_equipment_and_keeps_seats(self):
        w=self.world();w.players[0].update(cash=9000,has_kit=True,armor=100)
        w.round=w.cfg.win_target-1;w.reset_round()
        self.assertEqual(w.attack_team,1);self.assertEqual(w.players[0]['seat'],0)
        self.assertEqual(w.players[0]['cash'],800);self.assertIsNone(w.players[0]['weapons'][0])

    def test_invalid_actions_do_not_silently_clip(self):
        for action in [{'move_forward':2},{'fire':1},{'yaw_rate':float('nan')},{'invented':True}]:
            with self.assertRaises(ValueError):validate(action)

    def test_purchase_charged_once(self):
        w=self.world();w.phase='buy';p=w.players[0];p['cash']=6000
        a=validate({'buy':'ak47'});w.buy(p,a);cash=p['cash'];w.buy(p,a)
        self.assertEqual(p['cash'],cash);self.assertEqual(cash,3300)

    def test_moving_player_cannot_start_plant(self):
        w=self.world();p=w.players[0];p.update(x=49.5,y=10.5,z=0,vx=.11,vy=0)
        a=[validate({}) for _ in range(10)];a[0]=validate({'use':'plant'})
        w.objectives(a);self.assertEqual(w.bomb['plant_progress'],0)
        p['vx']=0;w.objectives(a);self.assertEqual(w.bomb['plant_progress'],1)

    def test_hidden_bomb_position_is_not_exposed_behind_viewer(self):
        w=self.world();p=w.players[5];p.update(x=12.5,y=10.5,z=0,yaw=0)
        w.bomb.update(state='world',carrier=None,position=[7.5,10.5,0])
        o=w.observe(5);self.assertNotIn('position',o['bomb']);self.assertEqual(o['bomb']['state'],'unknown')

    def test_simultaneous_shots_allow_trade(self):
        w=self.world();w.cfg.spread_scale=1e-8
        a,b=w.players[0],w.players[5]
        a.update(x=7.5,y=10.5,z=0,yaw=0,pitch=math.atan2(-.44,3),hp=1)
        b.update(x=10.5,y=10.5,z=0,yaw=math.pi,pitch=math.atan2(-.44,3),hp=1)
        actions=[validate({}) for _ in range(10)]
        actions[0]=validate({'fire':True});actions[5]=validate({'fire':True})
        w.physics(actions);self.assertFalse(a['alive']);self.assertFalse(b['alive'])

    def test_determinism_and_training_integrity(self):
        cfg={'map':'arena','seed':99,'buy_seconds':.05,'live_seconds':.5,'post_seconds':.05}
        with tempfile.TemporaryDirectory() as tmp:
            a=run_match(cfg,record=True,output_root=tmp,match_id='one')
            b=run_match(cfg,record=False,output_root=tmp,match_id='two')
            self.assertEqual(a['round_wins'],b['round_wins']);self.assertEqual(a['players'],b['players'])
            h=hashlib.sha256();count=0;size=0
            with gzip.open(Path(tmp)/'one/training-seat0.jsonl.gz','rb') as f:
                for raw in f:
                    row=json.loads(raw)
                    if 'observation' in row:h.update(raw);count+=1;size+=len(raw)
                    if row.get('type')=='export_complete':footer=row
            self.assertTrue(footer['complete']);self.assertEqual(count,footer['rows'])
            self.assertEqual(size,footer['raw_bytes']);self.assertEqual(h.hexdigest(),footer['sha256'])


if __name__=='__main__':unittest.main()
