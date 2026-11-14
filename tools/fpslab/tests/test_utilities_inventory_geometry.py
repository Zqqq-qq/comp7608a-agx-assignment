"""Functional local contracts; these tests do NOT certify official AGX dynamics."""
import array
import hashlib
import math
import tempfile
import unittest
from pathlib import Path
from fpslab.actions import validate
from fpslab.engine import World
from fpslab.geometry import TriangleScene,ray_triangle
from fpslab.combat import reload_commit_ticks
from test_calibration_regressions import fixture


class TriangleTests(unittest.TestCase):
    def scene(self):return TriangleScene([((4.,1.,0.),(4.,9.,0.),(4.,9.,4.)),((4.,1.,0.),(4.,9.,4.),(4.,1.,4.))])

    def test_triangle_rays_double_sided_and_segment_limited(self):
        s=self.scene();a,b=[2,3,1],[8,3,1]
        self.assertAlmostEqual(s.raycast(a,b)['point'][0],4)
        self.assertAlmostEqual(s.raycast(b,a)['point'][0],4)
        self.assertIsNone(s.raycast([2,3,5],[8,3,5]));self.assertIsNone(s.raycast(a,[3,3,1]))

    def test_sphere_sweep_catches_fast_motion_and_edge(self):
        hit=self.scene().sweep_sphere([1,3,1],[9,3,1],.2)
        self.assertIsNotNone(hit);self.assertAlmostEqual(hit['point'][0],3.8,places=4)
        self.assertIsNotNone(self.scene().sweep_sphere([1,.9,1],[9,.9,1],.2))

    def test_sphere_tangent_or_away_is_not_frozen(self):
        s=self.scene();self.assertIsNone(s.sweep_sphere([3.8,3,1],[3.8,5,1],.2))
        self.assertIsNone(s.sweep_sphere([3.8,3,1],[2,3,1],.2))

    def test_floor_and_ceiling_stay_separate(self):
        s=TriangleScene([((0,0,3),(9,0,3),(0,9,3))])
        self.assertIsNotNone(s.raycast([2,2,1],[2,2,5]));self.assertIsNone(s.raycast([2,2,4],[5,2,4]))

    def test_binary_assets_identity_transform_and_mismatch(self):
        raw=array.array('f',[0,0,0, 0,1,0, 0,0,1]).tobytes();material=b'\x02'
        d={'id':'fixture','collision':[{'positions':{'path':'p.f32','triangles':1,'sha256':hashlib.sha256(raw).hexdigest()},'materials':{'path':'m.u8','sha256':hashlib.sha256(material).hexdigest()},'offset':[4,0,0]}]}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'p.f32').write_bytes(raw);(root/'m.u8').write_bytes(material)
            s=TriangleScene.from_binary(root,d);hit=s.raycast([3,.2,.2],[5,.2,.2]);self.assertEqual(hit['material'],2);self.assertAlmostEqual(hit['point'][0],4)
            (root/'p.f32').write_bytes(raw+b'0')
            with self.assertRaises(ValueError):TriangleScene.from_binary(root,d)
            d['collision'][0]['positions']['path']='../p.f32'
            with self.assertRaises(ValueError):TriangleScene.from_binary(root,d)


class ItemUtilityTests(unittest.TestCase):
    def world(self):
        w=World({'sound_model':'spatial'},map_data=fixture());w.phase='live'
        for p in w.players:p['cash']=16000
        return w

    def buy(self,w,p,kind):
        w.buy(p,validate({'buy':kind}));self.assertTrue(p['receipts'][-1]['ok']);return p['receipts'][-1]['item_id']

    def actions(self,seat=0,**a):
        actions=[{} for _ in range(10)];actions[seat]=a;return actions

    def projectile(self,kind='smokegrenade',position=(5,3.5,.1),owner=0,detonate=0):
        return {'id':'fixture:grenade','kind':kind,'position':list(position),'velocity':[0.,0.,0.],
                'owner':owner,'team':owner//5,'resting':True,'detonate_tick':detonate}

    def test_opaque_handles_owner_and_idempotent_refund(self):
        w=self.world();p=w.players[0];iid=self.buy(w,p,'flashbang');cash=p['cash']
        self.assertNotIn(str(w.cfg.seed),iid)
        w.inventory.refund(w.players[1],iid);self.assertEqual(p['cash'],cash)
        w.inventory.refund(p,iid);self.assertEqual(p['cash'],cash+200)
        w.inventory.refund(p,iid);self.assertEqual(p['cash'],cash+200);self.assertFalse(p['receipts'][-1]['ok'])

    def test_flash_count_two_and_total_four_limit(self):
        w=self.world();p=w.players[0]
        for kind in ['flashbang','flashbang','smokegrenade','hegrenade']:self.buy(w,p,kind)
        cash=p['cash'];w.buy(p,validate({'buy':'decoy'}));self.assertEqual(p['cash'],cash)
        self.assertEqual(len(p['throwables']),4)

    def test_used_weapon_and_dropped_item_cannot_be_refunded(self):
        w=self.world();p=w.players[0];iid=self.buy(w,p,'ak47');w.inventory.mark_used(p['weapons'][0]);cash=p['cash']
        w.inventory.refund(p,iid);self.assertEqual(p['cash'],cash)
        iid=self.buy(w,p,'flashbang');cash=p['cash'];w.inventory.drop_item(p,iid);w.inventory.refund(p,iid)
        self.assertEqual(p['cash'],cash)

    def test_drop_pickup_transfers_exactly_one_owner(self):
        w=self.world();p,q=w.players[0],w.players[1];iid=self.buy(w,p,'ak47')
        w.inventory.drop(p,'primary');q.update(x=p['x'],y=p['y'],z=p['z']);w.inventory.pickup(q,iid)
        self.assertEqual(q['weapons'][0]['item_id'],iid);self.assertIsNone(p['weapons'][0]);self.assertNotIn(iid,w.inventory.dropped)
        w.inventory.pickup(p,iid);self.assertIsNone(p['weapons'][0]);self.assertEqual(w.inventory.items[iid]['owner'],q['seat'])

    def test_death_drops_weapons_and_kit_but_not_armor(self):
        w=self.world();p=w.players[5];kit=self.buy(w,p,'defusekit');self.buy(w,p,'armor')
        p['alive']=False;w.inventory.death(p)
        self.assertIn(kit,w.inventory.dropped);self.assertFalse(p['has_kit'])
        self.assertTrue(all(i['kind']!='armor' for i in w.inventory.dropped.values()))

    def test_world_items_respect_view_blindness_and_smoke(self):
        w=self.world();p,q=w.players[0],w.players[1];p.update(x=2.5,y=3.5,yaw=0);q.update(x=6.5,y=3.5)
        iid=self.buy(w,q,'flashbang');w.inventory.drop_item(q,iid)
        items=w.observe(0)['world_items'];self.assertEqual(items[0]['id'],iid);self.assertEqual(set(items[0]),{'id','kind','position'})
        p['blind_ticks']=10;self.assertEqual(w.observe(0)['world_items'],[])
        p['blind_ticks']=0;p['yaw']=math.pi;self.assertEqual(w.observe(0)['world_items'],[])

    def test_buy_and_refund_reject_wrong_floor_or_closed_window(self):
        w=self.world();p=w.players[0];iid=self.buy(w,p,'flashbang');cash=p['cash']
        p['z']=20;w.inventory.refund(p,iid);self.assertEqual(p['cash'],cash)
        p['z']=0;w.tick=1861;w.inventory.refund(p,iid);self.assertEqual(p['cash'],cash)

    def test_prime_release_consumes_once_and_preserves_request_state(self):
        w=self.world();p=w.players[0];iid=self.buy(w,p,'smokegrenade')
        w.step(self.actions(throw='smokegrenade',throw_state='prime'));self.assertIn(iid,p['throwables'])
        w.step(self.actions());self.assertEqual(w.tick,6)
        w.step(self.actions(throw='smokegrenade',throw_state='release'))
        self.assertNotIn(iid,p['throwables']);self.assertEqual(len(w.utilities.projectiles),1)
        w.step(self.actions(throw='smokegrenade',throw_state='release'));self.assertEqual(len(w.utilities.projectiles),1)

    def test_cancelled_prime_does_not_consume_and_can_refund(self):
        w=self.world();p=w.players[0];iid=self.buy(w,p,'flashbang')
        w.step(self.actions(throw='flashbang',throw_state='prime'));w.step(self.actions(throw_state='cancel'))
        self.assertIsNone(p['primed']);self.assertIn(iid,p['throwables']);cash=p['cash']
        w.inventory.refund(p,iid);self.assertEqual(p['cash'],cash+200)

    def test_release_not_ready_conflict_and_wrong_kind_do_not_consume(self):
        w=self.world();p=w.players[0];iid=self.buy(w,p,'flashbang')
        w.step(self.actions(throw='flashbang',throw_state='prime'));w.step(self.actions(throw='flashbang',throw_state='release'))
        self.assertIn(iid,p['throwables']);self.assertEqual(w.utilities.projectiles,[])
        w.step(self.actions(throw='hegrenade',throw_state='release'));self.assertIn(iid,p['throwables'])
        w.step(self.actions(throw='flashbang',throw_state='release',fire=True));self.assertIn(iid,p['throwables'])

    def test_action_phase_throw_sound_survives_until_next_observation(self):
        w=self.world();p=w.players[0];self.buy(w,p,'smokegrenade')
        w.step(self.actions(throw='smokegrenade',throw_state='prime'));w.step(self.actions())
        w.step(self.actions(throw='smokegrenade',throw_state='release'))
        self.assertTrue(any(s['type']=='throw' for s in w.observe(0)['sounds']))
        w.step(self.actions());self.assertFalse(any(s['type']=='throw' for s in w.observe(0)['sounds']))

    def test_flash_clock_expires_during_post_as_well_as_live(self):
        w=self.world();p=w.players[0];p.update(blind_until=2,blind_ticks=2);w.phase='post';w.phase_end=1000
        w.step([{} for _ in range(10)]);self.assertEqual(p['blind_ticks'],0)

    def test_projectile_cap_does_not_destroy_inventory(self):
        w=self.world();p=w.players[0];iid=self.buy(w,p,'flashbang')
        w.utilities.projectiles=[self.projectile(detonate=9999) for _ in range(40)]
        p['primed']={'item_id':iid,'kind':'flashbang','ready_tick':0}
        w.utilities.request(p,validate({'throw':'flashbang','throw_state':'release'}))
        self.assertIn(iid,p['throwables']);self.assertEqual(p['receipts'][-1]['reason'],'projectile_capacity')

    def test_smoke_blooms_blocks_then_expires(self):
        w=self.world();p,q=w.players[0],w.players[5];p.update(x=2.5,y=3.5,yaw=0);q.update(x=7.5,y=3.5)
        self.assertTrue(w.can_see(p,q));w.utilities.detonate(self.projectile())
        w.tick=108;self.assertFalse(w.can_see(p,q))
        self.assertFalse(w.utilities.smoke_blocks([2,3.5,8],[8,3.5,8]))
        w.tick=1080;w.utilities.advance();self.assertTrue(w.can_see(p,q))

    def test_smoke_bullet_hole_is_temporary_not_permanent_reveal(self):
        w=self.world();w.utilities.detonate(self.projectile());w.tick=108
        a,b=[2,3.5,1.62],[8,3.5,1.62]
        self.assertTrue(w.utilities.smoke_blocks(a,b));w.utilities.bullet(a,b)
        self.assertFalse(w.utilities.smoke_blocks(a,b));w.tick+=43;self.assertTrue(w.utilities.smoke_blocks(a,b))

    def test_flash_blocks_visible_until_expiry_and_wall_stops_it(self):
        w=self.world();p,q=w.players[0],w.players[5];p.update(x=2.5,y=3.5,yaw=0);q.update(x=7.5,y=3.5)
        w.utilities.detonate(self.projectile('flashbang',(5,3.5,1.5)))
        self.assertGreater(p['blind_ticks'],0);self.assertEqual(w.observe(0)['visible'],[])
        w.tick=p['blind_until'];w.utilities.advance();self.assertEqual(p['blind_ticks'],0)
        wall={'polygon_xy':[[4,1],[5,1],[5,9],[4,9]],'height_range_m':[0,4]}
        blocked=World(map_data=fixture(walls=[wall]));blocked.phase='live';blocked.players[0].update(x=2.5,y=3.5)
        blocked.utilities.detonate(self.projectile('flashbang',(6,3.5,1.5)))
        self.assertEqual(blocked.players[0]['blind_ticks'],0)

    def test_explosive_damages_enemy_and_thrower_not_other_teammate(self):
        w=self.world();p,q,r=w.players[0],w.players[1],w.players[5]
        p.update(x=3,y=3.5);q.update(x=3,y=3.5);r.update(x=4,y=3.5)
        w.utilities.projectiles=[self.projectile('hegrenade',(3,3.5,.9))]
        w.tick=1;w.physics([validate({}) for _ in range(10)])
        self.assertLess(p['hp'],100);self.assertEqual(q['hp'],100);self.assertLess(r['hp'],100)
        self.assertTrue(any(e['type']=='hit' and e['kind']=='explosive' for e in w.events))

    def test_smoke_extinguishes_fire_and_round_reset_clears_effects(self):
        w=self.world();w.utilities.detonate(self.projectile('molotov'))
        self.assertEqual(len(w.utilities.fires),1)
        w.utilities.detonate(self.projectile());w.tick=108;w.utilities.advance();self.assertEqual(w.utilities.fires,[])
        w.round=1;w.reset_round();self.assertEqual(w.utilities.smokes,[]);self.assertEqual(w.utilities.projectiles,[])

    def test_projectile_sweeps_wall_and_does_not_tunnel(self):
        wall={'polygon_xy':[[4,1],[4.1,1],[4.1,9],[4,9]],'height_range_m':[0,4]}
        w=World(map_data=fixture(walls=[wall]));w.phase='live'
        p=self.projectile('hegrenade',(3.5,3.5,1.5),detonate=999);p.update(velocity=[200.,0.,0.],resting=False)
        w.utilities.projectiles=[p];w.tick=1;w.utilities.advance()
        self.assertLess(p['position'][0],4);self.assertLess(p['velocity'][0],0)

    def test_audio_contract_occlusion_does_not_leak_source(self):
        wall={'polygon_xy':[[4,1],[5,1],[5,9],[4,9]],'height_range_m':[0,4]}
        w=World(map_data=fixture(walls=[wall]));p=w.players[0];p.update(x=2.5,y=3.5)
        w.emit_sound('gunfire',[7,3.5,1],5);sounds=w.observe(0)['sounds']
        self.assertTrue(sounds);self.assertEqual(sounds[0]['direction'],'unknown');self.assertEqual(sounds[0]['distance_band'],'unknown')
        self.assertEqual(set(sounds[0]),{'type','direction','distance_band'})
        self.assertTrue(any(e['type']=='audio' for e in w.events))

    def test_suicide_does_not_award_cash_or_kill_credit(self):
        w=self.world();p=w.players[0];p.update(x=3,y=3.5,hp=1);cash=p['cash']
        for q in w.players[1:]:q.update(x=100,y=100)
        w.utilities.projectiles=[self.projectile('hegrenade',(3,3.5,.9))]
        w.tick=1;w.physics([validate({}) for _ in range(10)])
        self.assertFalse(p['alive']);self.assertEqual(p['kills'],0);self.assertEqual(p['cash'],cash)
        self.assertEqual(p['damage'],0)

    def test_decoy_emits_categorical_sound_then_expires(self):
        w=self.world();w.utilities.detonate(self.projectile('decoy'))
        w.tick=54;w.utilities.advance()
        self.assertTrue(any(e['type']=='decoy_fire' for e in w.audio_bus.events))
        w.tick=900;w.utilities.advance();self.assertEqual(w.utilities.decoys,[])

    def test_explicit_bomb_pickup_has_success_receipt(self):
        w=self.world();p,q=w.players[0],w.players[1];w.inventory.drop(p,'bomb')
        q.update(x=p['x'],y=p['y'],z=p['z']);w.inventory.pickup(q,w.bomb['id'])
        self.assertTrue(q['receipts'][-1]['ok']);self.assertTrue(q['carrying_bomb'])

    def test_survivor_grenades_keep_identity_and_dead_inventory_resets(self):
        w=self.world();p=w.players[0];iid=self.buy(w,p,'smokegrenade');w.round=1;w.reset_round()
        self.assertIn(iid,p['throwables']);self.assertFalse(w.inventory.items[iid]['refundable'])
        p['alive']=False;w.round=2;w.reset_round();self.assertEqual(p['throwables'],[])
        self.assertNotIn(iid,w.inventory.items)

    def test_dropped_bomb_self_cooldown_other_attacker_can_pick_up(self):
        w=self.world();p=w.players[0];w.inventory.drop(p,'bomb')
        w.objectives([validate({}) for _ in range(10)]);self.assertFalse(p['carrying_bomb'])
        q=w.players[1];q.update(x=p['x'],y=p['y'],z=p['z']);w.objectives([validate({}) for _ in range(10)])
        self.assertTrue(q['carrying_bomb'])

    def test_peer_data_distinguishes_empty_usp_commit(self):
        self.assertEqual(reload_commit_ticks('usp',132,empty=True),61)
        self.assertEqual(reload_commit_ticks('usp',132,empty=False),55)

    def test_throw_enum_rejects_unknown(self):
        with self.assertRaises(ValueError):validate({'throw':'invented'})


if __name__=='__main__':unittest.main()
