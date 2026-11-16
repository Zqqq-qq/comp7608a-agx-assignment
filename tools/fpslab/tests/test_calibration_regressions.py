"""Local invariants and recorded-value regressions; not official engine lockstep."""
import math
import unittest
from fpslab.maps import Map,prism_hit
from fpslab.engine import World
from fpslab.actions import validate
from fpslab.combat import clock_ticks,velocity,armor_damage,swept_body_collision,CATALOG,reload_commit_ticks


def fixture(layers=(0,),walls=(),missing=()):
    raw=Map.arena();raw['boundary_polygon_xy']=[[0,0],[10,0],[10,10],[0,10]]
    raw['walkable_surface_candidates']['cells']=[[x,y,z] for x in range(1,9) for y in range(1,9) for z in layers if (x,y) not in missing]
    raw['wall_cover_contours']=list(walls)
    raw['bombsites']=[{'id':'A','center':[7.5,7.5,0],'radius_m':2}]
    raw['spawn_zones']=[{'side':side,'pads':[{'position':[2+i,2 if side=='attack' else 7,0],'yaw':0} for i in range(5)]} for side in ['attack','defend']]
    return Map(raw_data=raw)


class GeometryTests(unittest.TestCase):
    def test_layers_are_preserved_without_teleport_edges(self):
        m=fixture((0,3));self.assertEqual(len(m.cells),128)
        self.assertEqual(m.point(m.nearest([2.5,2.5,3]))[2],3)
        self.assertEqual(m.move([2.5,2.5,3],1,0)[2],3)
        self.assertEqual(m.route([2.5,2.5,0],[2.5,2.5,3]),[])

    def test_low_cover_blocks_body_but_not_ray_above_it(self):
        wall={'polygon_xy':[[4,1],[5,1],[5,9],[4,9]],'height_range_m':[0,1.2]}
        m=fixture(walls=[wall]);self.assertFalse(m.sight([2,3,1],[7,3,1]))
        self.assertTrue(m.sight([2,3,1.6],[7,3,1.6]))
        self.assertEqual(m.sight([2,3,1],[7,3,1]),m.sight([7,3,1],[2,3,1]))

    def test_wall_contour_also_blocks_movement_even_if_ground_cells_exist(self):
        wall={'polygon_xy':[[4,1],[5,1],[5,9],[4,9]],'height_range_m':[0,1.2]}
        m=fixture(walls=[wall]);self.assertEqual(m.move([3.5,3.5,0],1,0),[3.5,3.5,0])

    def test_missing_ground_cell_is_not_an_infinite_sight_wall(self):
        m=fixture(missing=[(4,y) for y in range(1,9)])
        self.assertFalse(m.walk_line([2.5,3.5,0],[7.5,3.5,0]))
        self.assertTrue(m.sight([2.5,3.5,1.6],[7.5,3.5,1.6]))

    def test_stacked_floor_blocks_vertical_ray(self):
        m=fixture((0,3));self.assertFalse(m.sight([2.5,3.5,1.6],[2.5,3.5,4.6]))
        self.assertTrue(m.sight([2.5,3.5,4.6],[6.5,3.5,4.6]))
        with self.assertRaises(ValueError):m.sight([2,3],[7,3])

    def test_vertical_ray_inside_prism(self):
        poly=[[1,1],[3,1],[3,3],[1,3]]
        self.assertTrue(prism_hit([2,2,-1],[2,2,4],poly,[0,2]))
        self.assertFalse(prism_hit([4,4,-1],[4,4,4],poly,[0,2]))

    def test_body_sweep_blocks_crossing_but_not_separate_floors(self):
        self.assertTrue(swept_body_collision([1,1,0],[3,1,0],[3,1,0],[1,1,0],.3))
        self.assertFalse(swept_body_collision([1,1,0],[3,1,0],[3,1,3],[1,1,3],.3))
        self.assertFalse(swept_body_collision([1,1,0],[2,1,0],[1,3,0],[2,3,0],.3))

    def test_world_players_cannot_walk_through_one_another(self):
        w=World(map_data=fixture());w.phase='live'
        a,b=w.players[0],w.players[5];a.update(x=3.5,y=3.5,vx=5,vy=0)
        b.update(x=4.2,y=3.5,vx=-5,vy=0,yaw=math.pi)
        actions=[validate({}) for _ in range(10)]
        actions[0]=validate({'move_forward':1});actions[5]=validate({'move_forward':1})
        w.physics(actions);self.assertGreaterEqual(math.dist([a['x'],a['y']],[b['x'],b['y']]),.6)


class ClockMovementEconomyTests(unittest.TestCase):
    def world(self):
        w=World(map_data=fixture());w.phase='live';return w

    def test_stop_is_isotropic_and_does_not_reverse(self):
        vx,vy=velocity(3,4,0,0,10,13.208,.05)
        self.assertAlmostEqual(vx/vy,.75);self.assertAlmostEqual(math.hypot(vx,vy),5-.6604)
        self.assertEqual(velocity(.01,.01,0,0,10,16,.05),(0,0))

    def test_recorded_ak47_stop_segment_can_be_expressed_without_axis_bias(self):
        # e85b7249 own trace tick 8325 -> 8328 scalar speeds. This is one value
        # regression, not a general movement fit or independent match validation.
        vx,vy=velocity(1.4887339387688405,0,0,0,10,13.208,.05)
        self.assertAlmostEqual(vx,.8283339387688406);self.assertEqual(vy,0)

    def test_public_clock_values_match_recorded_usp_and_ak47(self):
        self.assertEqual(clock_ticks(CATALOG['usp']['interval']),11)
        self.assertEqual(clock_ticks(CATALOG['ak47']['interval']),6)
        self.assertEqual(clock_ticks(2.266667),137)

    def test_semiauto_requires_release_and_respects_clock(self):
        w=self.world();p=w.players[0];g=p['weapons'][1]
        a=[validate({}) for _ in range(10)];a[0]=validate({'fire':True})
        for _ in range(30):w.tick+=1;w.physics(a)
        self.assertEqual(g['shots'],1)
        a[0]=validate({});w.tick+=1;w.physics(a)
        a[0]=validate({'fire':True});w.tick+=1;w.physics(a)
        self.assertEqual(g['shots'],2)

    def test_switch_cancels_reload_without_granting_ammo(self):
        w=self.world();p=w.players[0];p['weapons'][0]=w.gun('ak47');g=p['weapons'][1];g['ammo']=0
        a=[validate({}) for _ in range(10)];a[0]=validate({'reload':True})
        w.tick=1;w.physics(a);self.assertIsNotNone(g['reload_until'])
        a[0]=validate({'weapon_slot':0});w.tick=2;w.physics(a)
        self.assertIsNone(g['reload_until']);self.assertEqual(g['ammo'],0)
        self.assertGreater(p['switch_until'],w.tick)

    def test_m4_reload_commits_at_observed_92_ticks_and_keeps_ammo_on_later_switch(self):
        w=self.world();p=w.players[5];p['weapons'][0]=w.gun('m4a1');p['active_slot']=0
        gun=p['weapons'][0];gun.update(ammo=0,reserve=60)
        a=[validate({}) for _ in range(10)];a[5]=validate({'reload':True,'weapon_slot':0})
        w.tick=61798;w.physics(a);state=gun['reload_state']
        self.assertEqual(state['commit'],61890);self.assertEqual(state['finish'],61983)
        a[5]=validate({'weapon_slot':0});w.tick=61889;w.physics(a);self.assertEqual(gun['ammo'],0)
        w.tick=61890;w.physics(a);self.assertEqual(gun['ammo'],20);self.assertEqual(gun['reserve'],40)
        a[5]=validate({'weapon_slot':1});w.tick=61891;w.physics(a)
        self.assertEqual(gun['ammo'],20);self.assertIsNone(gun['reload_until'])

    def test_pistol_reload_commit_is_not_a_generic_half_duration(self):
        self.assertEqual(reload_commit_ticks('pistol',137),76)
        self.assertEqual(reload_commit_ticks('usp',132),55)
        w=self.world();p=w.players[0];g=p['weapons'][1];g.update(ammo=0,reserve=60)
        a=[validate({}) for _ in range(10)];a[0]=validate({'reload':True})
        w.tick=100;w.physics(a);self.assertEqual(g['reload_state']['commit'],176)
        a[0]=validate({});w.tick=175;w.physics(a);self.assertEqual(g['ammo'],0)
        w.tick=176;w.physics(a);self.assertEqual(g['ammo'],20)

    def test_reload_cannot_fire_early_and_conserves_ammunition(self):
        w=self.world();p=w.players[0];g=p['weapons'][1];g.update(ammo=0,reserve=3)
        a=[validate({}) for _ in range(10)];a[0]=validate({'reload':True})
        w.tick=1;w.physics(a);deadline=g['reload_until']
        a[0]=validate({'fire':True});w.tick=deadline-1;w.physics(a);self.assertEqual(g['shots'],0)
        a[0]=validate({});w.tick=deadline;w.physics(a)
        self.assertEqual(g['ammo'],3);self.assertEqual(g['reserve'],0)

    def test_armor_exhaustion_and_head_without_helmet(self):
        self.assertEqual(armor_damage(100,5,1.5),(90,5))
        self.assertEqual(armor_damage(100,100,1.5,False,'head'),(100,0))
        self.assertEqual(armor_damage(100,100,1.5,True,'head'),(75,12.5))

    def test_recorded_lower_hit_is_not_absorbed_by_body_armor(self):
        # e85b7249 public event tick 3121: raw=HP=15.161139965348362, armor absorbed=0.
        self.assertEqual(armor_damage(15.161139965348362,85.2520086643096,1.01,False,'lower'),
                         (15.161139965348362,0))

    def test_defused_attacker_bonus_includes_all_five_players(self):
        w=self.world();before=[p['cash'] for p in w.players];w.end_round(1,'defuse')
        self.assertEqual([p['cash']-before[i] for i,p in enumerate(w.players[:5])],[2500]*5)
        self.assertEqual(w.players[5]['cash']-before[5],3500)

    def test_retained_weapon_refills_reserve_and_clears_helmet_on_death(self):
        w=self.world();p=w.players[0];p['weapons'][1].update(ammo=0,reserve=1)
        w.round=1;w.reset_round();self.assertEqual(p['weapons'][1]['reserve'],60)
        p.update(alive=False,helmet=True);w.round=2;w.reset_round();self.assertFalse(p['helmet'])

    def test_catalog_slot_and_utility_purchase_limit(self):
        w=self.world();p=w.players[0];p['cash']=6000
        w.buy(p,validate({'buy':'elite'}));self.assertEqual(p['weapons'][1]['id'],'elite')
        cash=p['cash'];w.buy(p,validate({'buy':'smokegrenade'}));self.assertEqual(p['cash'],cash-300)
        w.buy(p,validate({'buy':'smokegrenade'}));self.assertEqual(p['cash'],cash-300)
        self.assertEqual(p['receipts'][-1]['reason'],'inventory_limit')

    def test_buy_deadline_inclusive_then_rejected(self):
        w=self.world();p=w.players[0];p['cash']=6000
        w.tick=w.round_start_tick+1860;w.buy(p,validate({'buy':'ak47'}))
        self.assertEqual(p['weapons'][0]['id'],'ak47');cash=p['cash']
        w.tick+=1;w.buy(p,validate({'buy':'armor'}));self.assertEqual(p['cash'],cash)

    def test_wrong_floor_and_throw_conflict_cannot_plant(self):
        w=self.world();p=w.players[0];p.update(x=7.5,y=7.5,z=3)
        a=[validate({}) for _ in range(10)];a[0]=validate({'use':'plant'})
        w.objectives(a);self.assertEqual(w.bomb['plant_progress'],0)
        p['z']=0;a[0]=validate({'use':'plant','throw_state':'prime','throw':'smokegrenade'})
        w.objectives(a);self.assertEqual(w.bomb['plant_progress'],0)

    def test_invalid_plant_request_does_not_freeze_movement(self):
        w=self.world();p=w.players[0];x=p['x']
        a=[validate({}) for _ in range(10)];a[0]=validate({'use':'plant','move_forward':1})
        w.physics(a);self.assertGreater(p['x'],x);self.assertEqual(w.bomb['plant_progress'],0)

    def test_categorical_sound_has_no_source_identity_or_coordinates(self):
        w=self.world();p=w.players[0];p.update(x=2,y=3,z=0,yaw=0)
        w.cfg.sound_model='disabled';w.emit_sound('gunfire',[3,2,0],5);self.assertEqual(w.sounds_for(p),[])
        w.cfg.sound_model='coarse';w.emit_sound('gunfire',[3,2,0],5)
        sound=w.observe(0)['sounds'][0]
        self.assertEqual(set(sound),{'type','direction','distance_band'})
        self.assertEqual(sound['direction'],'left');self.assertEqual(sound['distance_band'],'near')
        w.tick=3;self.assertEqual(w.sounds_for(p),[])

    def test_missing_item_refund_and_throw_are_explicit_without_cash_or_progress(self):
        w=self.world();p=w.players[0];cash=p['cash']
        w.step([{'refund_item_id':'item:unknown','throw_state':'prime'}]+[{} for _ in range(9)])
        self.assertEqual(p['cash'],cash)
        self.assertEqual(p['receipts'][0]['reason'],'not_refundable')
        self.assertTrue(any(r['reason']=='missing_item_or_cooldown' for r in p['receipts']))


if __name__=='__main__':unittest.main()
