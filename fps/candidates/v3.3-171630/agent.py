"""PPT starter: public-map routes, persistent escape, combat and bomb objectives."""
import math
import gc
from collections import deque


def clip(value):
    return max(-1.0, min(1.0, value))


def distance(a, b):
    return math.sqrt(sum((x - y)**2 for x, y in zip(a, b)))


def angle(value):
    return (value + math.pi) % (2 * math.pi) - math.pi


class BaselineV2:
    def __init__(self):
        self.nodes, self.edges, self.sites = {}, {}, []
        self.pending_map = None
        self.path, self.goal = [], None
        self.round = None
        self.last_position, self.stuck = None, 0
        self.anchor, self.anchor_tick = None, 0
        self.escape_until, self.escape_yaw, self.escapes = 0, 0.0, 0

    def load_map(self, row):
        self.sites = row["sites"]
        self.nodes = {n["id"]: n["position"]
                      for n in row["nav"]["nodes"]}
        self.edges = {key: [] for key in self.nodes}
        for edge in row["nav"]["edges"]:
            if edge["kind"] != "ladder":
                self.edges[edge["from"]].append(edge["to"])
                if edge["kind"] == "walk":
                    self.edges[edge["to"]].append(edge["from"])

    def route(self, start, goal):
        if not self.nodes:
            return [goal]
        first = min(self.nodes,
                    key=lambda k: distance(start, self.nodes[k]))
        last = min(self.nodes,
                   key=lambda k: distance(goal, self.nodes[k]))
        queue, parent = deque([first]), {first: None}
        while queue and last not in parent:
            here = queue.popleft()
            for there in self.edges[here]:
                if there not in parent:
                    parent[there] = here
                    queue.append(there)
        if last not in parent:
            return [goal]
        path, cursor = [goal], last
        while cursor is not None:
            path.append(self.nodes[cursor])
            cursor = parent[cursor]
        return list(reversed(path))

    def buy(self, o):
        m = o["me"]
        if (o["side"] == "defend" and not m["has_kit"]
                and m["cash"] >= 400):
            return {"buy": "defusekit"}
        rifle = "ak47" if o["side"] == "attack" else "m4a1"
        price = 2700 if o["side"] == "attack" else 2900
        if m["weapons"][0] is None and m["cash"] >= price:
            return {"buy": rifle}
        if m["armor"] < 50 and m["cash"] >= 650:
            return {"buy": "armor"}
        return {}

    def combat(self, o, action, gun):
        m = o["me"]
        enemy = min(o["visible"], key=lambda e:
                    (e["x"]-m["x"])**2 + (e["y"]-m["y"])**2)
        dx, dy = enemy["x"]-m["x"], enemy["y"]-m["y"]
        heights = {"head": 1.64, "chest": 1.18, "abdomen": 0.88}
        part = next((p for p in ("chest", "head", "abdomen")
                     if p in enemy["parts"]), "chest")
        height = heights[part] * (0.6 if enemy["crouch"] else 1.0)
        eye = 0.95 if m["crouch"] else 1.62
        dz = enemy["z"] + height - m["z"] - eye
        punch = gun.get("aim_punch", {}) if gun else {}
        yaw = angle(math.atan2(-dy, dx) - m["yaw"]
                    - 2 * punch.get("yaw", 0.0))
        pitch = math.atan2(dz, max(0.1, math.hypot(dx, dy)))
        pitch -= m["pitch"] + 2 * punch.get("pitch", 0.0)
        ready = bool(gun and gun["ammo"]
                     and not gun["reload_until"])
        # Release the trigger between pistol shots.
        trigger = (action["weapon_slot"] == 0
                   or (o["match_tick"] // 3) % 4 == 0)
        action.update(yaw_rate=clip(yaw / 0.15),
                      pitch_rate=clip(pitch / 0.1), crouch=True,
                      fire=ready and trigger and abs(yaw) < 0.04
                      and abs(pitch) < 0.04)
        return action

    def move(self, o, goal, action):
        m = o["me"]
        pos = [m["x"], m["y"], m["z"]]
        tick = o["match_tick"]
        if tick < self.escape_until:
            yaw = angle(self.escape_yaw - m["yaw"])
            return dict(action, move_forward=0.9 * math.cos(yaw),
                        move_right=-0.9 * math.sin(yaw),
                        yaw_rate=clip(yaw / 0.15),
                        pitch_rate=clip(-m["pitch"] / 0.1), walk=False,
                        jump=bool(m["grounded"] and tick % 30 == 0))
        if self.goal != goal or not self.path:
            self.path, self.goal = self.route(pos, goal), list(goal)
        # Navmesh samples can be above the actual foot position on a slope.
        while (len(self.path) > 1 and
               math.dist(pos[:2], self.path[0][:2]) < 1.0 and
               abs(pos[2] - self.path[0][2]) < 2.0):
            self.path.pop(0)
        point = self.path[0]
        dx, dy = point[0]-pos[0], point[1]-pos[1]
        yaw = angle(math.atan2(-dy, dx) - m["yaw"])
        moved = (self.last_position is None
                 or distance(pos, self.last_position) > 0.01)
        self.stuck = 0 if moved else self.stuck + 1
        self.last_position = pos
        action.update(move_forward=0.75 * math.cos(yaw),
                      move_right=-0.75 * math.sin(yaw),
                      yaw_rate=clip(yaw / 0.15),
                      pitch_rate=clip(-m["pitch"] / 0.1), walk=False)
        if self.anchor is None or math.dist(pos[:2], self.anchor[:2]) > 0.6:
            self.anchor, self.anchor_tick = pos, tick
        if tick >= self.escape_until and tick - self.anchor_tick > 60:
            # Commit to leaving a blocked corner; small sidesteps must not
            # immediately reset recovery and send us into the same obstacle.
            self.escapes += 1
            turn = (1 if (o["seat"] + self.escapes) % 2 else -1)
            self.escape_yaw = m["yaw"] + turn * (1.2 + 0.4 * (self.escapes % 3))
            self.escape_until = tick + 120
            self.anchor, self.anchor_tick = pos, self.escape_until
            self.path = []
        if tick < self.escape_until:
            yaw = angle(self.escape_yaw - m["yaw"])
            action.update(move_forward=0.9 * math.cos(yaw),
                          move_right=-0.9 * math.sin(yaw),
                          yaw_rate=clip(yaw / 0.15),
                          jump=bool(m["grounded"] and tick % 30 == 0))
        elif point[2] - pos[2] > 0.45 and math.hypot(dx, dy) < 1.8:
            action["jump"] = bool(m["grounded"] and tick % 24 == 0)
        return action

    def act(self, o):
        if "map" in o:
            self.pending_map = o["map"]
        # The opening observation is large. Build the navigation graph on a
        # later buy callback so JSON decoding and graph work use separate budgets.
        if self.pending_map is not None and ("map" not in o or o["phase"] == "live"):
            self.load_map(self.pending_map)
            self.pending_map = None
        if self.round != o["round_index"]:
            self.round = o["round_index"]
            self.path, self.goal = [], None
            self.last_position, self.stuck = None, 0
            self.anchor, self.anchor_tick = None, 0
            self.escape_until, self.escapes = 0, 0
        m = o["me"]
        if not m["alive"] or o["phase"] not in ("buy", "live"):
            return {}
        if o["phase"] == "buy":
            return self.buy(o)
        slot = 0 if m["weapons"][0] is not None else 1
        gun = m["weapons"][slot]
        action = {"weapon_slot": slot}
        if gun and gun["ammo"] == 0 and gun["reserve"]:
            action["reload"] = True
        pos = [m["x"], m["y"], m["z"]]
        bomb = o["bomb"]
        patrol = 0 if m["carrying_bomb"] else o["round_tick"] // 1800
        index = (o["round_index"] + o["seat"] % 2 + patrol) % len(self.sites)
        site = self.sites[index]
        goal = list(site["center"])
        planted = bomb["state"] == "planted"
        if planted and bomb.get("position"):
            goal = list(bomb["position"])
        if o["side"] == "attack" and bomb["state"] == "world" and bomb.get("position"):
            goal = list(bomb["position"])
            if distance(pos, goal) < 1.2:
                return dict(action, use="pickup", pickup_id=bomb["id"])
        if (o["side"] == "defend" and planted
                and bomb.get("position")
                and distance(pos, goal) < 2.0):
            return dict(action, use="defuse")
        radius = site["radius"] * 0.5
        at_site = distance(pos, site["center"]) < radius
        if m["carrying_bomb"] and at_site:
            return dict(action, use="plant")
        if o["visible"] and not m["blind_ticks"]:
            return self.combat(o, action, gun)
        if (o["side"] == "attack" and planted
                and distance(pos, goal) < 8):
            return dict(action, yaw_rate=0.15, walk=True)
        # Give each teammate room to leave its spawn before entering a narrow route.
        if o["round_tick"] < 360 + (o["seat"] % 5) * 90:
            return action
        return self.move(o, goal, action)



"""V3.3: legal plant-zone opportunities and reactive combat movement, from V3.2.

Only recorded legal observations are used; no exported seeds or public replay
states are loaded by this agent. Constants below are hypotheses, not fitted wins.
"""
import heapq

CONFIG = dict(combat=True, objectives=True, navigation=True, perception=True,
              economy=True, combat_mobility=True, reactive_mobility=True, site_opportunities=True)
PARAMS = dict(rifle_engage_m=208.0768, pistol_engage_m=104.0384,
              close_m=7.0, stop_speed=0.09,
              memory_ticks=60, scan_angle=0.22, stuck_ticks=60,
              escape_ticks=24, blocked_edge_ticks=600, spawn_stagger_ticks=12,
              defuse_margin_s=0.35, safe_reload_distance_m=10.0,
              aim_settle_ticks=12, combat_strafe_ticks=24, combat_lateral=0.65,
              damage_evade_ticks=24, sound_scan_ticks=18,
              sound_scan_cooldown_ticks=60, sound_scan_angle=0.45)
AUTOMATIC = {'ak47', 'm4a1', 'm4a1_silencer', 'galilar', 'famas',
             'aug', 'sg556', 'mac10', 'mp9', 'mp7', 'mp5sd', 'ump45',
             'p90', 'bizon', 'negev', 'm249'}


class Player(BaselineV2):
    def __init__(self):
        super().__init__()
        self.path_ids = []
        self.penalties = {}
        self.current_tick = 0
        self.memory = None
        self.target_seat = None
        self._context = None
        self.fight_started = None
        self.last_contact_tick = -10000
        self.last_hp = None
        self.evade_until = 0
        self.sound_hint = None
        self.next_sound_scan = 0
        self.plant_zones = {}
        self.opportunity_site = None

    def reset_memory(self):
        self.memory = None
        self.target_seat = None
        self.penalties = {}
        self.path_ids = []
        self.fight_started = None
        self.last_contact_tick = -10000
        self.last_hp = None
        self.evade_until = 0
        self.sound_hint = None
        self.next_sound_scan = 0
        self.opportunity_site = None

    def update_cues(self, o):
        """Own damage and coarse legal sounds; no enemy/team/location inference."""
        m,tick=o['me'],o['match_tick']
        if self.last_hp is not None and m['hp']<self.last_hp:
            self.evade_until=tick+PARAMS['damage_evade_ticks']
        self.last_hp=m['hp']
        if not CONFIG['perception'] or tick<self.next_sound_scan:
            return
        hints=[s for s in o.get('sounds',[])
               if s.get('type') in ('footstep','land_hard','land_soft')
               and s.get('direction') in ('left','right')
               and s.get('distance_band')=='near']
        sides={s['direction'] for s in hints}
        # Simultaneous left+right has no reliable preference. Footsteps may
        # belong to teammates; this is only a brief look offset, not a target.
        if len(sides)==1:
            direction=next(iter(sides))
            self.sound_hint=(angle(m['yaw']+(1 if direction=='left' else -1)*PARAMS['sound_scan_angle']),
                             tick+PARAMS['sound_scan_ticks'])
            self.next_sound_scan=tick+PARAMS['sound_scan_cooldown_ticks']

    def route(self, start, goal):
        if not CONFIG['navigation']:
            return super().route(start, goal)
        if not self.nodes:
            self.path_ids = []
            return [list(goal)]
        def metric(p, q):
            return (p[0]-q[0])**2 + (p[1]-q[1])**2 + 4*(p[2]-q[2])**2
        first = min(self.nodes, key=lambda n: metric(start, self.nodes[n]))
        last = min(self.nodes, key=lambda n: metric(goal, self.nodes[n]))
        distances, parent, heap = {first: 0.0}, {first: None}, [(0.0, first)]
        while heap:
            cost, here = heapq.heappop(heap)
            if cost != distances[here]:
                continue
            if here == last:
                break
            for there in self.edges[here]:
                extra = 8.0 if self.penalties.get((here, there), 0) > self.current_tick else 1.0
                weight = max(0.05, distance(self.nodes[here], self.nodes[there])) * extra
                trial = cost + weight
                if trial < distances.get(there, float('inf')):
                    distances[there], parent[there] = trial, here
                    heapq.heappush(heap, (trial, there))
        if last not in parent:
            self.path_ids = []
            return [list(goal)]
        ids, cursor = [], last
        while cursor is not None:
            ids.append(cursor)
            cursor = parent[cursor]
        self.path_ids = list(reversed(ids))
        return [list(self.nodes[n]) for n in self.path_ids] + [list(goal)]

    def load_map(self, row):
        super().load_map(row)
        # Static geometry delivered by the legal observation, never replay files.
        self.plant_zones = row.get('plant_zones') or {}

    @staticmethod
    def in_polygon(x, y, polygon):
        inside = False
        for i, a in enumerate(polygon):
            b = polygon[i-1]
            cross = (x-a[0])*(b[1]-a[1])-(y-a[1])*(b[0]-a[0])
            if (abs(cross) <= 1e-7 and min(a[0],b[0])-1e-7 <= x <= max(a[0],b[0])+1e-7
                    and min(a[1],b[1])-1e-7 <= y <= max(a[1],b[1])+1e-7):
                return True
            if (a[1]>y) != (b[1]>y):
                if x < (b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:
                    inside = not inside
        return inside

    def in_plant_zone(self, pos, site):
        zone = self.plant_zones.get(site['id']) or {}
        polygon = zone.get('polygon')
        if polygon and zone.get('min_z') is not None and zone.get('max_z') is not None:
            return (zone['min_z'] <= pos[2] <= zone['max_z']
                    and self.in_polygon(pos[0],pos[1],polygon))
        # Compatibility fallback is the old conservative 3-D circle, not an
        # invented official zone. A request still needs the engine's approval.
        return distance(pos,site['center']) < site['radius']*0.65

    def opportunistic_site(self, pos, default_site):
        available = [s for s in self.sites if self.in_plant_zone(pos,s)]
        if available:
            chosen = min(available,key=lambda s:distance(pos,s['center']))
            self.opportunity_site = chosen['id']
            return chosen
        # Keep the newly chosen site even if braking carries us just outside it.
        # Otherwise A/B selection can oscillate while the player stops.
        return next((s for s in self.sites if s['id']==self.opportunity_site),default_site)

    def buy(self, o):
        if not CONFIG['economy']:
            return super().buy(o)
        m = o['me']
        # Preserve the baseline catalogue; avoid spending 400 on a kit before
        # an affordable rifle and thereby falling below the rifle threshold.
        rifle, price = ('ak47', 2700) if o['side'] == 'attack' else ('m4a1', 2900)
        if m['weapons'][0] is None and m['cash'] >= price:
            return {'buy': rifle}
        if o['side'] == 'defend' and not m['has_kit'] and m['cash'] >= 400:
            return {'buy': 'defusekit'}
        if m['armor'] < 50 and m['cash'] >= 650:
            return {'buy': 'armor'}
        return {}

    @staticmethod
    def ready(gun, m, tick, slot):
        return bool(gun and gun['ammo'] > 0
                    and (gun.get('reload_until') or 0) <= tick
                    # Automatic fire is held across three physics ticks;
                    # the engine schedules its own shot clock. Semi-auto can
                    # prime a shot in the two remaining ticks of this action.
                    and (gun['id'] in AUTOMATIC or (gun.get('shot_ready') or 0) <= tick+2)
                    and (m.get('switch_until') or 0) <= tick
                    and m.get('active_slot', slot) == slot)

    def combat(self, o, action, gun):
        if not CONFIG['combat']:
            return super().combat(o, action, gun)
        m, tick = o['me'], o['match_tick']
        visible = [e for e in o['visible'] if e.get('parts')]
        if not visible:
            return action
        slot = action['weapon_slot']
        limit = PARAMS['rifle_engage_m'] if slot == 0 else PARAMS['pistol_engage_m']
        in_range = [e for e in visible if math.hypot(e['x']-m['x'],e['y']-m['y']) <= limit]
        if in_range:
            visible = in_range
        def score(e):
            d = math.hypot(e['x']-m['x'], e['y']-m['y'])
            yaw = abs(angle(math.atan2(m['y']-e['y'], e['x']-m['x'])-m['yaw']))
            return d + yaw*12 - (6 if e.get('seat') == self.target_seat else 0)
        enemy = min(visible, key=score)
        if self.fight_started is None or tick-self.last_contact_tick>PARAMS['memory_ticks']:
            self.fight_started=tick
        self.last_contact_tick=tick
        self.target_seat = enemy.get('seat')
        dx, dy = enemy['x']-m['x'], enemy['y']-m['y']
        dist = math.hypot(dx, dy)
        part = next((p for p in ('chest', 'abdomen', 'head') if p in enemy['parts']), 'chest')
        heights = {'head':1.64, 'chest':1.18, 'abdomen':0.88}
        target_z = enemy['z'] + heights[part]*(0.6 if enemy['crouch'] else 1.0)
        punch = gun.get('aim_punch') or {} if gun else {}
        yaw = angle(math.atan2(-dy, dx)-m['yaw']-2*punch.get('yaw',0.0))
        pitch = math.atan2(target_z-m['z']-(0.95 if m['crouch'] else 1.62), max(0.1,dist))
        pitch -= m['pitch']+2*punch.get('pitch',0.0)
        action.update(yaw_rate=clip(yaw/0.15), pitch_rate=clip(pitch/0.1))
        close = dist <= PARAMS['close_m']
        # Outside the chosen engagement envelope, retain navigation and aim;
        # unlike v3, merely seeing a distant enemy never stops the whole agent.
        if dist > limit:
            action['fire'] = False
            return action
        tolerance = 0.075 if close else 0.04  # Preserve v2's uncalibrated far tolerance.
        ready = self.ready(gun,m,tick,slot) and not m['blind_ticks']
        # Semi-auto release is tied to the observed trigger, not global tick %.
        pressed = bool((gun.get('trigger_state') or {}).get('pressed', False)) if gun else False
        trigger = bool(gun and (gun['id'] in AUTOMATIC or not pressed))
        action['fire'] = bool(ready and trigger and abs(yaw)<tolerance and abs(pitch)<tolerance)
        if not close:
            action.update(move_forward=0.0, move_right=0.0, crouch=True)
        if CONFIG['combat_mobility']:
            cycle=PARAMS['aim_settle_ticks']+PARAMS['combat_strafe_ticks']
            elapsed=max(0,tick-self.fight_started)
            relocating=(not CONFIG['reactive_mobility']
                        and (elapsed%cycle)>=PARAMS['aim_settle_ticks'])
            busy=bool(action.get('reload') or not gun or gun['ammo']==0
                      or (gun.get('reload_until') or 0)>tick
                      or (m.get('switch_until') or 0)>tick
                      or m.get('active_slot',slot)!=slot)
            hurt=tick<self.evade_until
            if close or relocating or busy or hurt:
                direction=1 if (o['seat']+(elapsed//cycle))%2==0 else -1
                action.update(move_forward=0.0,
                              move_right=PARAMS['combat_lateral']*direction,
                              crouch=False)
                # Keep aligned legal return-fire requests while relocating.
                # A fixed strafe timer must not become another firing gate;
                # engine movement spread still makes this a tradeoff to test.
        # Do not suppress an aligned return shot solely because we're braking.
        # Movement settles under engine friction; no fake counter-strafe model.
        return action

    def move(self, o, goal, action):
        if not CONFIG['navigation']:
            return super().move(o,goal,action)
        m, tick = o['me'], o['match_tick']
        pos = [m['x'],m['y'],m['z']]
        if self.anchor is None or math.dist(pos[:2],self.anchor[:2]) > 0.6:
            self.anchor,self.anchor_tick = pos,tick
        if tick >= self.escape_until and tick-self.anchor_tick >= PARAMS['stuck_ticks']:
            if len(self.path_ids)>1:
                edge=(self.path_ids[0],self.path_ids[1])
                self.penalties[edge]=tick+PARAMS['blocked_edge_ticks']
            self.escapes+=1
            self.escape_yaw=m['yaw']+(1 if (o['seat']+self.escapes)%2 else -1)*1.2
            self.escape_until=tick+PARAMS['escape_ticks']
            self.path=[]
            self.anchor,self.anchor_tick=pos,self.escape_until
        if tick < self.escape_until:
            direction=1.0 if (o['seat']+self.escapes)%2 else -1.0
            return dict(action,move_forward=0.0,move_right=0.8*direction,
                        yaw_rate=clip(angle(self.escape_yaw-m['yaw'])/0.15),
                        jump=bool(self.escapes%3==0 and m['grounded'] and tick%12==0))
        if self.goal != goal or not self.path:
            self.path,self.goal=self.route(pos,goal),list(goal)
        while len(self.path)>1 and math.dist(pos[:2],self.path[0][:2])<1.0 and abs(pos[2]-self.path[0][2])<2.0:
            self.path.pop(0)
            # Retain the just-crossed node so a failed following edge can be
            # penalised; pop only when another transition has been completed.
            if len(self.path_ids)>2 and math.dist(pos[:2],self.nodes[self.path_ids[1]][:2])<1.0:
                self.path_ids.pop(0)
        point=self.path[0]
        dx,dy=point[0]-pos[0],point[1]-pos[1]
        yaw=angle(math.atan2(-dy,dx)-m['yaw'])
        action.update(move_forward=0.75*math.cos(yaw),move_right=-0.75*math.sin(yaw),
                      yaw_rate=clip(yaw/0.15),pitch_rate=clip(-m['pitch']/0.1),walk=False)
        if point[2]-pos[2]>0.45 and math.hypot(dx,dy)<1.8:
            action['jump']=bool(m['grounded'] and tick%24==0)
        if CONFIG['perception']:
            if self.memory and tick-self.memory[1]<=PARAMS['memory_ticks']:
                p=self.memory[0]
                look=math.atan2(m['y']-p[1],p[0]-m['x'])
                # Only look at a recent legal position, never shoot from memory.
                offset=clip(angle(look-math.atan2(-dy,dx))/0.65)*0.65
            else:
                if self.sound_hint and tick<self.sound_hint[1]:
                    # Freeze a coarse heading relative to the listening yaw,
                    # not the route heading, and never keep rotating on repeats.
                    action['yaw_rate']=clip(angle(self.sound_hint[0]-m['yaw'])/0.15)
                    return action
                else:
                    offset=PARAMS['scan_angle']*math.sin(tick/45.0+o['seat'])
            action['yaw_rate']=clip(angle(math.atan2(-dy,dx)+offset-m['yaw'])/0.15)
        return action

    def act(self, o):
        if not any(CONFIG.values()):
            return super().act(o)
        self.current_tick=o['match_tick']
        context=(o.get('map_id'),o.get('static_schema_hash'),o['round_index'])
        if context != self._context:
            self.reset_memory()
            self.path,self.goal=[],None
            self.anchor,self.anchor_tick=None,self.current_tick
            self.escape_until,self.escapes=0,0
            self._context=context
        if 'map' in o:
            self.pending_map=o['map']
        if self.pending_map is not None and ('map' not in o or o['phase']=='live'):
            self.load_map(self.pending_map);self.pending_map=None
        m=o['me'];tick=o['match_tick']
        if not m['alive'] or o['phase'] not in ('buy','live'):
            return {}
        if o['phase']=='buy':
            return self.buy(o)
        self.update_cues(o)
        if not self.sites:
            return {}  # Missing legal static map: neutral, no invented geometry.
        bomb=o['bomb'];pos=[m['x'],m['y'],m['z']]
        speed=math.hypot(m['vx'],m['vy']);hold=m.get('active_slot',1)
        if CONFIG['objectives']:
            # These progress fields belong to this observer, not a teammate.
            if o['side']=='defend' and (bomb.get('defuse_progress') or 0)>0:
                return {'weapon_slot':hold,'use':'defuse'}
            if m['carrying_bomb'] and (bomb.get('plant_progress') or 0)>0:
                return {'weapon_slot':hold,'use':'plant'}
        patrol=0 if m['carrying_bomb'] else o['round_tick']//1800
        site=self.sites[(o['round_index']+o['seat']%2+patrol)%len(self.sites)]
        if CONFIG['objectives'] and CONFIG['site_opportunities'] and m['carrying_bomb']:
            site=self.opportunistic_site(pos,site)
        goal=list(site['center'])
        planted=bomb['state']=='planted';bp=bomb.get('position')
        if bp and (planted or (o['side']=='attack' and bomb['state']=='world')):
            goal=list(bp)
        use=None
        if o['side']=='defend' and planted and bp and distance(pos,bp)<2.6:
            remain=((bomb['fuse_end_tick']-tick)/60 if isinstance(bomb.get('fuse_end_tick'),(int,float)) else None)
            needed=(5 if m['has_kit'] else 10)+PARAMS['defuse_margin_s']
            if remain is None or remain>needed:
                use='defuse'
        plant_here=(self.in_plant_zone(pos,site) if CONFIG['site_opportunities']
                    else distance(pos,site['center'])<site.get('radius',4)*0.65)
        if m['carrying_bomb'] and plant_here:
            use='plant'
        if use:
            if not CONFIG['objectives'] or (m['grounded'] and speed<=PARAMS['stop_speed']):
                return {'weapon_slot':hold,'use':use}
            return {'weapon_slot':hold,'move_forward':0.0,'move_right':0.0}
        weapons=m['weapons'];slot=0 if weapons[0] else 1
        near=min((math.hypot(e['x']-m['x'],e['y']-m['y']) for e in o['visible'] if e.get('parts')),default=float('inf'))
        if CONFIG['combat'] and weapons[slot] and weapons[slot]['ammo']==0 and weapons[1] and weapons[1]['ammo']>0 and near<20:
            slot=1
        gun=weapons[slot];action={'weapon_slot':slot}
        if CONFIG['combat'] and not any(g and (g['ammo']>0 or g['reserve']>0) for g in weapons[:2]):
            return self.move(o,goal,{'weapon_slot':2})
        reloading=bool(gun and (gun.get('reload_until') or 0)>tick)
        if gun and gun['reserve']>0 and not reloading:
            if gun['ammo']==0 or (CONFIG['combat'] and gun['ammo']<=3 and not o['visible'] and distance(pos,goal)>PARAMS['safe_reload_distance_m'] and (not self.memory or tick-self.memory[1]>PARAMS['memory_ticks'])):
                action['reload']=True
        if o['visible'] and not m['blind_ticks']:
            e=min(o['visible'],key=lambda e:math.hypot(e['x']-m['x'],e['y']-m['y']))
            self.memory=([e['x'],e['y'],e['z']],tick)
        # Preserve v2's broad engagement rather than importing v3.1's 25m cap.
        visible=bool(o['visible'] and not m['blind_ticks'])
        engage=PARAMS['rifle_engage_m'] if slot==0 else PARAMS['pistol_engage_m']
        if visible and (not CONFIG['combat'] or near<=engage):
            return self.combat(o,action,gun)
        if o['side']=='attack' and planted and bp and distance(pos,goal)<8:
            return dict(action,yaw_rate=0.12,walk=True,pitch_rate=clip(-m['pitch']/0.1))
        stagger=PARAMS['spawn_stagger_ticks'] if CONFIG['navigation'] else 90
        if o['round_tick']<360+(o['seat']%5)*stagger:
            return action
        action=self.move(o,goal,action)
        if visible:
            return self.combat(o,action,gun)
        return action


_player = Player()


def init(context):
    global _player
    gc.disable()
    _player = Player()


def act(observation):
    return _player.act(observation)
