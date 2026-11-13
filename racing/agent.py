"""Experimental PDF-based driver. Synthetic checks only; no race validation.

Bundle with pdf_driver.py and the unchanged lecture design.json.
No NPZ files are needed by this implementation.
"""
import math

from pdf_driver import clip, choose_pit


class Driver:
    def __init__(self):
        self.phase = None
        self.tick = None
        self.steer = 0.0
        self.offset = 0.0
        self.pass_seat = None
        self.pass_side = 0.0
        self.recovering = False
        self.stable_seconds = 0.0
        self.diagnostic = {}

    def reset(self, phase):
        self.__init__()
        self.phase = phase

    @staticmethod
    def speed_target(o):
        """Lecture grip assumptions, full preview, explicit reaction distance.

        All coefficients are hypotheses, not calibrated physical limits.
        Reserve 0.30 seconds before applying the lecture braking estimate.
        """
        car = o['self']
        grip = (1.0 - 0.45 * o['weather']['track_wetness'])
        grip *= max(0.65, 1.0 - 0.4 * max(car['tyre_wear']))
        lateral, braking = 10.0 * grip, 7.0 * grip
        reaction = max(0.0, car['speed_mps']) * 0.30
        target = 45.0
        for row in o['preview']['rows']:
            corner = math.sqrt(lateral / max(abs(row[1]), 0.001))
            usable = max(0.0, row[0] - reaction)
            target = min(target, math.sqrt(corner**2 + 2 * braking * usable))
        # Retain the lecture's cap for the immediate three samples.
        curve = max(abs(row[1]) for row in o['preview']['rows'][:3])
        target = min(target, math.sqrt(lateral / max(curve, 0.001)))
        if car['fuel_kg'] < 5:
            target = min(target, 27.0)
        return target

    def recovery(self, car, dt):
        if abs(car['n']) > 3 or abs(car['heading_error']) > 0.3:
            self.recovering = True
            self.stable_seconds = 0.0
        elif self.recovering:
            stable = abs(car['n']) < 1.5 and abs(car['heading_error']) < 0.15
            self.stable_seconds = self.stable_seconds + dt if stable else 0.0
            if self.stable_seconds >= 0.5:
                self.recovering = False
                self.stable_seconds = 0.0
        return self.recovering

    @staticmethod
    def clear_side(side, car, rivals):
        # Current observed occupancy only; not a collision-free trajectory proof.
        return all(abs(r['gap_m']) > 15 or
                   abs(car['n'] + r['dn'] - side) > 2.5
                   for r in rivals)

    def traffic(self, o, target, dt):
        car = o['self']
        rivals = [r for r in o['rivals'] if r['status'] == 'racing']
        rows = o['preview']['rows'][:6]
        straight = max(abs(row[1]) for row in rows) < 0.002
        # Use the smaller side as a conservative symmetric corridor.
        width = min(min(row[3], row[4]) for row in rows)
        passing_allowed = (o['phase'] == 'race' and not self.recovering
                           and not car['pit_state'] and straight and width > 4)
        marked = next((r for r in rivals if r.get('seat') == self.pass_seat), None)
        if self.pass_seat is not None:
            expired = marked is None or not -8 < marked['gap_m'] < 40
            blocked = not self.clear_side(self.pass_side, car, rivals)
            if not passing_allowed or expired or blocked:
                self.pass_seat, self.pass_side = None, 0.0
        # Choose a side only when there is no active commitment. If a selected
        # corridor becomes blocked, wait until the reference returns to centre.
        if passing_allowed and self.pass_seat is None and abs(self.offset) < 0.1:
            front = min((r for r in rivals if 12 <= r['gap_m'] < 30
                         and abs(r['dn']) < 2.2 and 'seat' in r),
                        key=lambda r: r['gap_m'], default=None)
            if front:
                for side in (-2.5, 2.5):
                    if self.clear_side(side, car, rivals):
                        self.pass_seat, self.pass_side = front['seat'], side
                        break
        desired = self.pass_side if self.pass_seat is not None else 0.0
        self.offset += clip(desired - self.offset, -1.5 * dt, 1.5 * dt)
        # Never remove the close-front braking guard just because a lateral
        # manoeuvre was requested; it may not have physically happened yet.
        for rival in rivals:
            if 0 < rival['gap_m'] < 12 and abs(rival['dn']) < 2.2:
                target = min(target, max(0.0, rival['speed_mps'] - 2.0))
        return target

    def act(self, o):
        if self.phase != o['phase']:
            self.reset(o['phase'])
        dt = 1 / 30 if self.tick is None else clip((o['tick'] - self.tick) / 60, 0, 0.1)
        self.tick = o['tick']
        car = o['self']
        recovering = self.recovery(car, dt)
        target = self.speed_target(o)
        if recovering:
            target = min(target, 12.0)
        target = self.traffic(o, target, dt)
        curve = o['preview']['rows'][0][1]
        desired = (3.4 * curve - 0.6 * car['heading_error']
                   - 0.04 * (car['n'] - self.offset)) / 0.30
        desired = clip(desired, -1, 1)
        self.steer = clip(desired, self.steer - 4.5 * dt, self.steer + 4.5 * dt)
        error = target - car['speed_mps']
        throttle = clip(error * 0.25, 0.0, 1.0)
        brake = clip(-error * 0.15, 0.0, 1.0)
        if abs(car['heading_error']) > 0.6:
            throttle = min(throttle, 0.25)
        if car['fuel_kg'] < 5:
            throttle = min(throttle, 0.65)
        straight = max(abs(row[1]) for row in o['preview']['rows'][:6]) < 0.002
        boost = straight and error > 1 and car['ers_soc_mj'] > 1.5 and not recovering
        # Preserve the PDF pit policy; its current-rule compatibility is untested.
        pit, compound = choose_pit(o)
        if car['pit_state']:
            throttle, brake, self.steer = 0.0, 0.0, 0.0
        self.diagnostic = dict(target=target, offset=self.offset,
                               pass_seat=self.pass_seat, recovering=recovering)
        return dict(throttle=float(throttle), brake=float(brake), steer=float(self.steer),
                    ers_mode=2 if boost else 1, aero_mode=0,
                    pit_request=bool(pit), pit_compound=compound)


_driver = Driver()


def init(context):
    global _driver
    _driver = Driver()


def act(observation):
    return _driver.act(observation)
