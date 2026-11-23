"""Jun-specific boundary tests, supplementing the attributed peer regressions."""
import copy
import unittest
from test_peer_regressions import v, observation, enemy, policy, gun


class JunCandidate(unittest.TestCase):
    def setUp(self):
        v.CONFIG.clear()
        v.CONFIG.update(v.DEFAULT_CONFIG)

    def tearDown(self):
        v.CONFIG.clear()
        v.CONFIG.update(v.DEFAULT_CONFIG)

    def test_default_sound_ignores_identical_inputs(self):
        a = observation()
        b = copy.deepcopy(a)
        b['sounds'] = [dict(type='footstep', direction='left', distance_band='near')]
        self.assertEqual(policy(a).act(a), policy(b).act(b))

    def test_sound_can_be_enabled_without_memory_or_scanning(self):
        v.CONFIG.update(memory=False, scan=False, sound=True)
        o = observation()
        o['sounds'] = [dict(type='footstep', direction='left', distance_band='near')]
        p = policy(o)
        a = p.act(o)
        self.assertGreater(a['yaw_rate'], 0)
        self.assertIsNone(p.memory)
        self.assertFalse(a.get('fire', False))

    def test_sound_changes_gaze_without_changing_movement(self):
        o = observation()
        o['sounds'] = [dict(type='footstep', direction='right', distance_band='near')]
        a = policy(o).act(o)
        v.CONFIG['sound'] = True
        b = policy(o).act(o)
        self.assertEqual(a['move_forward'], b['move_forward'])
        self.assertEqual(a['move_right'], b['move_right'])
        self.assertNotEqual(a['yaw_rate'], b['yaw_rate'])

    def test_sound_not_coupled_to_navigation_switch(self):
        v.CONFIG.update(navigation=False, sound=True, scan=False, memory=False)
        o = observation()
        o['sounds'] = [dict(type='footstep', direction='right', distance_band='near')]
        self.assertLess(policy(o).act(o)['yaw_rate'], 0)

    def test_switching_sound_off_clears_an_existing_hint(self):
        v.CONFIG['sound'] = True
        o = observation()
        o['sounds'] = [dict(type='footstep', direction='right', distance_band='near')]
        p = policy(o)
        p.act(o)
        v.CONFIG['sound'] = False
        o['match_tick'] += 3
        p.act(o)
        self.assertIsNone(p.sound_hint)

    def test_memory_off_does_not_store_visible_positions(self):
        v.CONFIG['memory'] = False
        o = observation()
        o['visible'] = [enemy()]
        p = policy(o)
        p.act(o)
        self.assertIsNone(p.memory)

    def test_expired_memory_is_discarded(self):
        o = observation()
        o['visible'] = [enemy()]
        p = policy(o)
        p.act(o)
        o.update(visible=[], match_tick=961)
        p.act(o)
        self.assertIsNone(p.memory)

    def test_unreported_parts_do_not_freeze_navigation_or_create_memory(self):
        for parts in ([], ['unrecognised']):
            o = observation()
            e = enemy(10.)
            e['parts'] = parts
            o['visible'] = [e]
            p = policy(o)
            a = p.act(o)
            self.assertGreater(abs(a['move_forward'])+abs(a['move_right']), 0)
            self.assertFalse(a.get('fire', False))
            self.assertIsNone(p.memory)

    def test_pickup_uses_only_observed_handle_without_combat_controls(self):
        o = observation()
        o['bomb'].update(state='world', position=[1., 0., 0.], id='observed-handle')
        o['me']['active_slot'] = 1
        o['me']['weapons'][0]['ammo'] = 0
        o['visible'] = [enemy(5.)]
        self.assertEqual(policy(o).act(o), dict(weapon_slot=1, use='pickup', pickup_id='observed-handle'))

    def test_pickup_brakes_before_interaction(self):
        o = observation()
        o['bomb'].update(state='world', position=[1., 0., 0.], id='observed-handle')
        o['me']['vx'] = 1.
        a = policy(o).act(o)
        self.assertNotIn('use', a)
        self.assertNotIn('reload', a)
        self.assertEqual(a['move_forward'], 0)

    def test_missing_pickup_handle_is_not_invented(self):
        o = observation()
        o['bomb'].update(state='world', position=[1., 0., 0.])
        self.assertNotEqual(policy(o).act(o).get('use'), 'pickup')

    def test_mobile_combat_can_be_disabled_independently(self):
        v.CONFIG['combat_mobility'] = False
        o = observation()
        o['visible'] = [enemy()]
        p = policy(o)
        p.act(o)
        o['match_tick'] += 15
        a = p.act(o)
        self.assertEqual(a['move_right'], 0.)
        self.assertTrue(a['fire'])

    def test_buy_helmet_when_rifle_and_armour_present(self):
        o = observation()
        o['phase'] = 'buy'
        o['me'].update(armor=100, helmet=False, cash=1000)
        self.assertEqual(policy(o).act(o), {'buy': 'helmet'})

    def test_all_off_is_exact_official_control(self):
        v.CONFIG.update({key: False for key in v.CONFIG})
        a, b = v.Player(), v.BaselineV2()
        o = observation()
        for tick in range(900, 960, 3):
            o['match_tick'] = tick
            self.assertEqual(a.act(copy.deepcopy(o)), b.act(copy.deepcopy(o)))


if __name__ == '__main__':
    unittest.main()
