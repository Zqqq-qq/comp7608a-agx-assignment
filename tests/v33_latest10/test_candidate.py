import copy
import importlib.util
import math
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('v33_latest10',ROOT/'fps/candidates/v3.3-171630/agent.py')
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)

def gun(kind='ak47'):
    return dict(id=kind,ammo=30,reserve=90,shot_ready=0,reload_until=None,
                aim_punch=dict(yaw=0,pitch=0),trigger_state={'pressed':False})

def observation():
    return dict(map_id='synthetic',static_schema_hash='test',round_index=0,
                match_tick=900,round_tick=900,phase='live',seat=0,side='attack',
                me=dict(x=0.,y=0.,z=0.,yaw=0.,pitch=0.,vx=0.,vy=0.,vz=0.,
                        alive=True,grounded=True,hp=100,armor=0,cash=3000,
                        carrying_bomb=False,has_kit=False,blind_ticks=0,
                        crouch=False,active_slot=0,switch_until=0,
                        weapons=[gun(),gun('pistol'),None]),
                visible=[],sounds=[],teammates=[],bomb={'state':'held','fuse_end_tick':None},
                map={'sites':[{'id':'A','center':[20.,0.,0.],'radius':4.},
                              {'id':'B','center':[0.,20.,0.],'radius':4.}],
                     'nav':{'nodes':[{'id':'s','position':[0.,0.,0.]},
                                     {'id':'a','position':[20.,0.,0.]},
                                     {'id':'b','position':[0.,20.,0.]}],
                            'edges':[{'from':'s','to':'a','kind':'walk'},
                                     {'from':'s','to':'b','kind':'walk'}]}})

def enemy(x=50.,seat=5):
    return dict(seat=seat,x=x,y=0.,z=0.44,parts=['chest'],crouch=False)

def policy(o):
    p=v.Player();p.load_map(o['map']);return p

class Candidate(unittest.TestCase):
    def setUp(self):
        for k in v.CONFIG:v.CONFIG[k]=True
    def test_rifle_before_kit(self):
        o=observation();o.update(phase='buy',side='defend');o['me'].update(cash=3100,weapons=[None,gun('usp'),None]);self.assertEqual(policy(o).act(o),{'buy':'m4a1'})
    def test_continue_plant_keeps_active_slot(self):
        o=observation();o['me'].update(carrying_bomb=True,active_slot=1);o['bomb']['plant_progress']=30
        self.assertEqual(policy(o).act(o),{'weapon_slot':1,'use':'plant'})
    def test_continue_defuse_even_near_expiry(self):
        o=observation();o['side']='defend';o['bomb'].update(state='planted',defuse_progress=250,fuse_end_tick=903)
        self.assertEqual(policy(o).act(o),{'weapon_slot':0,'use':'defuse'})
    def test_plant_brakes_first(self):
        o=observation();o['me'].update(x=20.,vx=2.,carrying_bomb=True)
        a=policy(o).act(o);self.assertNotIn('use',a);self.assertEqual(a['move_forward'],0);self.assertNotIn('fire',a)
    def test_airborne_not_planting(self):
        o=observation();o['me'].update(x=20.,grounded=False,carrying_bomb=True);self.assertNotIn('use',policy(o).act(o))
    def test_defuse_in_legal_radius(self):
        o=observation();o['side']='defend';o['bomb'].update(state='planted',position=[2.5,0.,0.],fuse_end_tick=1800);self.assertEqual(policy(o).act(o)['use'],'defuse')
    def test_defuse_too_late_does_not_start(self):
        o=observation();o['side']='defend';o['bomb'].update(state='planted',position=[1.,0.,0.],fuse_end_tick=1000);self.assertNotIn('use',policy(o).act(o))
    def test_fifty_metre_rifle_can_return_fire(self):
        o=observation();o['visible']=[enemy()];a=policy(o).act(o);self.assertTrue(a['fire']);self.assertEqual(a['move_forward'],0.)
    def test_braking_does_not_silence_fire(self):
        o=observation();o['visible']=[enemy()];o['me']['vx']=3.;a=policy(o).act(o);self.assertTrue(a['fire']);self.assertEqual(a['move_right'],0.)
    def test_distant_enemy_keeps_navigation(self):
        o=observation();o['visible']=[enemy(300.)];a=policy(o).act(o);self.assertFalse(a['fire']);self.assertGreater(abs(a['move_forward'])+abs(a['move_right']),0.)
    def test_out_of_range_target_does_not_displace_in_range(self):
        o=observation();e=enemy(200.);e['y']=20.;o['visible']=[e,enemy(220.,6)];a=policy(o).act(o);self.assertEqual(a.get('move_forward'),0.)
    def test_reload_clock_blocks_fire(self):
        o=observation();o['visible']=[enemy()];o['me']['weapons'][0]['reload_until']=1000;self.assertFalse(policy(o).act(o)['fire'])
    def test_expired_reload_does_not_block(self):
        o=observation();o['visible']=[enemy()];o['me']['weapons'][0]['reload_until']=800;self.assertTrue(policy(o).act(o)['fire'])
    def test_automatic_fire_keeps_request_through_cooldown(self):
        o=observation();o['visible']=[enemy()];o['me']['weapons'][0]['shot_ready']=905;self.assertTrue(policy(o).act(o)['fire'])
    def test_semi_auto_waits_for_clock(self):
        o=observation();o['visible']=[enemy()];o['me']['weapons'][0]=None;o['me']['active_slot']=1;o['me']['weapons'][1]['shot_ready']=905;self.assertFalse(policy(o).act(o)['fire'])
    def test_semi_auto_can_prime_remaining_physics_ticks(self):
        o=observation();o['visible']=[enemy()];o['me']['weapons'][0]=None;o['me']['active_slot']=1;o['me']['weapons'][1]['shot_ready']=902;self.assertTrue(policy(o).act(o)['fire'])
    def test_switch_clock_blocks_fire(self):
        o=observation();o['visible']=[enemy()];o['me']['switch_until']=1000;self.assertFalse(policy(o).act(o)['fire'])
    def test_semi_auto_release(self):
        o=observation();o['me']['weapons'][0]=None;o['me']['active_slot']=1;o['visible']=[enemy(15.)];o['me']['weapons'][1]['trigger_state']['pressed']=True;self.assertFalse(policy(o).act(o)['fire'])
    def test_empty_rifle_uses_loaded_pistol(self):
        o=observation();o['me']['weapons'][0]['ammo']=0;o['visible']=[enemy(10.)];self.assertEqual(policy(o).act(o)['weapon_slot'],1)
    def test_no_ammunition_keeps_moving(self):
        o=observation();o['visible']=[enemy(10.)]
        for g in o['me']['weapons'][:2]:g.update(ammo=0,reserve=0)
        a=policy(o).act(o);self.assertEqual(a['weapon_slot'],2);self.assertNotIn('fire',a)
    def test_blind_never_fires(self):
        o=observation();o['visible']=[enemy()];o['me']['blind_ticks']=12;self.assertFalse(policy(o).act(o).get('fire',False))
    def test_no_memory_fire(self):
        o=observation();p=policy(o);o['visible']=[enemy()];p.act(o);o['match_tick']+=3;o['visible']=[];o.pop('map');self.assertFalse(p.act(o).get('fire',False))
    def test_round_resets_memory(self):
        o=observation();p=policy(o);o['visible']=[enemy()];p.act(o);o.update(round_index=1,visible=[]);p.act(o);self.assertIsNone(p.memory)
    def test_no_map_returns_neutral(self):
        o=observation();o.pop('map');self.assertEqual(v.Player().act(o),{})
    def test_null_optional_progress(self):
        o=observation();o['side']='defend';o['bomb'].update(defuse_progress=None,plant_progress=None);self.assertIsInstance(policy(o).act(o),dict)
    def test_post_neutral(self):
        o=observation();o['phase']='post';self.assertEqual(policy(o).act(o),{})
    def test_stuck_side_step_and_replan(self):
        o=observation();p=policy(o);p.act(o);o['match_tick']+=61;a=p.act(o);self.assertEqual(a['move_forward'],0.);self.assertGreater(abs(a['move_right']),0.);self.assertTrue(p.penalties)
    def test_weighted_route_over_bfs_hops(self):
        p=v.Player();p.nodes={'s':[0,0,0],'a':[100,100,0],'b':[3,0,0],'c':[6,0,0],'t':[10,0,0]};p.edges={'s':['a','b'],'a':['t'],'b':['c'],'c':['t'],'t':[]};p.route([0,0,0],[10,0,0]);self.assertEqual(p.path_ids,['s','b','c','t'])
    def test_all_flags_off_matches_v2(self):
        o=observation()
        for k in v.CONFIG:v.CONFIG[k]=False
        a=v.Player();b=v.BaselineV2()
        for tick in range(900,960,3):
            o['match_tick']=tick;self.assertEqual(a.act(copy.deepcopy(o)),b.act(copy.deepcopy(o)))

    def test_legacy_periodic_mobility_compatibility_switch(self):
        v.CONFIG['reactive_mobility']=False
        o=observation();o['visible']=[enemy()];p=policy(o)
        actions=[]
        for t in range(900,1008,3):
            o['match_tick']=t;actions.append(p.act(o))
        self.assertEqual(actions[0]['move_right'],0.)
        self.assertEqual(actions[4]['move_right'],0.65)
        self.assertTrue(actions[4]['fire'])
        self.assertEqual(actions[16]['move_right'],-0.65)
        self.assertEqual(sum(a['move_right']==0 for a in actions),12)

    def test_close_visible_enemy_moves_immediately(self):
        o=observation();o['visible']=[enemy(4.)]
        self.assertNotEqual(policy(o).act(o)['move_right'],0.)

    def test_reload_and_switch_keep_evading(self):
        for field in ['reload','switch']:
            o=observation();o['visible']=[enemy()]
            if field=='reload':o['me']['weapons'][0]['reload_until']=1100
            else:o['me']['switch_until']=1100
            a=policy(o).act(o);self.assertNotEqual(a['move_right'],0.);self.assertFalse(a['fire'])

    def test_damage_interrupts_aim_but_new_round_clears_it(self):
        o=observation();o['visible']=[enemy()];p=policy(o);p.act(o)
        o['match_tick']+=3;o['me']['hp']=70
        self.assertNotEqual(p.act(o)['move_right'],0.)
        o['round_index']=1;o['me']['hp']=100
        self.assertEqual(p.act(o)['move_right'],0.);self.assertEqual(p.evade_until,0)

    def test_mobility_can_be_ablated(self):
        o=observation();o['visible']=[enemy()];p=policy(o);p.act(o)
        o['match_tick']+=15;v.CONFIG['combat_mobility']=False
        self.assertEqual(p.act(o)['move_right'],0.)

    def test_new_encounter_resets_aim_window(self):
        o=observation();o['visible']=[enemy()];p=policy(o);p.act(o)
        o['match_tick']+=80
        self.assertEqual(p.act(o)['move_right'],0.)

    def test_sound_is_only_a_brief_relative_look(self):
        for side,sign in [('left',1),('right',-1)]:
            o=observation();o['sounds']=[dict(type='footstep',direction=side,distance_band='near')]
            o['me']['yaw']=0.4;p=policy(o);a=p.act(o)
            self.assertGreater(a['yaw_rate']*sign,0.)
            self.assertFalse(a.get('fire',False));self.assertIsNone(p.memory)
            self.assertGreater(abs(a['move_forward'])+abs(a['move_right']),0.)
            first=p.sound_hint;o['match_tick']+=3;o['me']['yaw']=0.8;p.act(o)
            self.assertEqual(first,p.sound_hint)
            o['match_tick']=first[1];o['sounds']=[];p.act(o)
            self.assertLessEqual(p.sound_hint[1],o['match_tick'])

    def test_ambiguous_self_or_distant_sound_is_ignored(self):
        variants=[[],[dict(type='footstep',direction='self',distance_band='self')],
                  [dict(type='footstep',direction='left',distance_band='far')],
                  [dict(type='bomb_beep',direction='unknown',distance_band='unknown')],
                  [dict(type='footstep',direction=d,distance_band='near') for d in ['left','right']]]
        for sounds in variants:
            o=observation();o['sounds']=sounds;p=policy(o);p.act(o);self.assertIsNone(p.sound_hint)

    def test_visible_memory_takes_priority_over_sound(self):
        o=observation();p=policy(o);o['visible']=[enemy()];p.act(o)
        o['match_tick']+=3;o['visible']=[];o['sounds']=[dict(type='footstep',direction='left',distance_band='near')]
        self.assertAlmostEqual(p.act(o)['yaw_rate'],0.)

    def test_objective_progress_has_priority_over_evade_and_sound(self):
        o=observation();o['side']='defend';p=policy(o);p.act(o)
        o['match_tick']+=3;o['me']['hp']=50;o['visible']=[enemy()]
        o['sounds']=[dict(type='footstep',direction='left',distance_band='near')]
        o['bomb'].update(state='planted',defuse_progress=200,fuse_end_tick=950)
        self.assertEqual(p.act(o),{'weapon_slot':0,'use':'defuse'})

# Avoid duplicating the inherited test suite; attach only new checks.
class NewBehavior(unittest.TestCase):
    def setUp(self):
        for k in v.CONFIG:v.CONFIG[k]=True
    def zones(self):
        o=observation()
        o['map']['plant_zones']={
            'A':dict(polygon=[[16,-4],[24,-4],[24,4],[16,4]],min_z=-1,max_z=1),
            'B':dict(polygon=[[-4,16],[4,16],[4,24],[-4,24]],min_z=-1,max_z=1)}
        o['me'].update(carrying_bomb=True,active_slot=1)
        return o
    def test_other_legal_site_plants_without_detour(self):
        o=self.zones();o['me']['y']=20
        self.assertEqual(policy(o).act(o),{'weapon_slot':1,'use':'plant'})
    def test_legal_zone_outer_part_is_accepted(self):
        o=self.zones();o['me'].update(x=23.8,y=3.8)
        self.assertEqual(policy(o).act(o)['use'],'plant')
    def test_wrong_floor_cannot_plant(self):
        o=self.zones();o['me'].update(x=20,z=2)
        self.assertNotIn('use',policy(o).act(o))
    def test_braking_in_other_site_does_not_fire(self):
        o=self.zones();o['me'].update(y=20,vx=3);o['visible']=[enemy()]
        a=policy(o).act(o);self.assertEqual(a,{'weapon_slot':1,'move_forward':0.,'move_right':0.})
    def test_polygon_edge_and_outside(self):
        o=self.zones();p=policy(o);site=p.sites[0]
        self.assertTrue(p.in_plant_zone([24,4,1],site))
        self.assertFalse(p.in_plant_zone([24.001,4,0],site))
    def test_site_latch_survives_drift_and_resets_on_round(self):
        o=self.zones();o['me']['y']=20;p=policy(o);p.act(o)
        o['me']['y']=25;o['match_tick']+=3;o.pop('map');p.act(o)
        self.assertEqual(p.opportunity_site,'B');self.assertEqual(p.goal,[0.,20.,0.])
        o['round_index']+=1;p.act(o);self.assertIsNone(p.opportunity_site)
    def test_missing_polygon_preserves_conservative_fallback(self):
        o=observation();p=policy(o)
        self.assertTrue(p.in_plant_zone([20,0,0],p.sites[0]))
        self.assertFalse(p.in_plant_zone([23,0,0],p.sites[0]))
    def test_site_fix_can_be_ablated(self):
        o=self.zones();o['me']['y']=20;v.CONFIG['site_opportunities']=False
        self.assertNotIn('use',policy(o).act(o))
    def test_distant_contact_has_no_periodic_strafe(self):
        o=observation();o['visible']=[enemy()];p=policy(o)
        for tick in range(900,1080,3):
            o['match_tick']=tick;a=p.act(o)
            self.assertEqual(a['move_right'],0.);self.assertTrue(a['fire'])
    def test_no_oracle_fields_affect_action(self):
        a=self.zones();b=copy.deepcopy(a);b['omniscient_enemies']=[enemy(1.)]
        self.assertEqual(policy(a).act(a),policy(b).act(b))

if __name__=='__main__':unittest.main()

