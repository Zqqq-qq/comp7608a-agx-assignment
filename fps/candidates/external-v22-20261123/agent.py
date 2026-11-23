"""o55man FPS agent: template routes plus head-first aim, saved economy and
pre-aim along killer directions learned from public replays, extended with
modular v14 trajectory-mined capabilities (walkgraph, headcenter, unpeek,
ct_rotate, postplant_v14, smart_econ, ct_m4a4, airhold)."""
import gc
import math
from collections import deque
from heapq import heappop, heappush

try:
    from danger import BINS, CELL, PRIOR
except ImportError:  # the policy still runs without the learned prior
    BINS, CELL, PRIOR = 16, 4.0, {}
try:
    from chokes import CHOKES
except ImportError:
    CHOKES = {}
try:
    from navfix import BLOCKED
except ImportError:
    BLOCKED = {}
try:
    from walkgraph import decode_walkgraph
except ImportError:
    decode_walkgraph = None
try:
    from postplant import POSTPLANT_SPOTS
except ImportError:
    POSTPLANT_SPOTS = {}
try:
    from postplant import POSTPLANT_SPOTS_V20
except ImportError:
    POSTPLANT_SPOTS_V20 = POSTPLANT_SPOTS
try:
    from top_smokes import TOP_SMOKES
except ImportError:
    TOP_SMOKES = {}
try:
    from rat_corners import RAT_CORNERS
except ImportError:
    RAT_CORNERS = {}
try:
    from rat_corners import RAT_CORNERS_V20, RAT_VIS
except ImportError:
    RAT_CORNERS_V20, RAT_VIS = RAT_CORNERS, {}
try:
    from ct_holds import CT_HOLDS
except ImportError:
    CT_HOLDS = {}
try:
    # Behaviours switched per build so each can be A/B-tested in the simulator.
    # Absent means all off (= v7).
    from features import FEATURES
except ImportError:
    FEATURES = {}

# Rifles with a large movement spread penalty (inacc_move 0.07-0.09 rad).
RIFLES = frozenset(("ak47", "m4a1", "m4a4", "galilar", "famas", "aug", "sg553"))


def _gather(cells, tag, points, reach):
    hist = [0.0] * BINS
    slope = n = 0.0
    for x, y, z in points:
        cx, cy, cz = int(x // CELL), int(y // CELL), int(round(z / 3))
        for i in range(-reach, reach + 1):
            for j in range(-reach, reach + 1):
                for k in (-1, 0, 1):
                    c = cells.get(f"{tag}{cx + i},{cy + j},{cz + k}")
                    if c:
                        w = 1.0 if i == j == k == 0 else 0.5
                        slope += w * c[0]
                        n += w * c[1]
                        for b in range(BINS):
                            hist[b] += w * c[2 + b]
    return hist, slope, n


def danger_look(map_id, side, points):
    """Yaw/pitch toward where killers usually stand near `points`, or None."""
    cells = PRIOR.get(map_id)
    if not cells:
        return None
    tag = side[:1]
    for reach in (1, 2):
        hist, slope, n = _gather(cells, tag, points, reach)
        if n >= 3:
            break
    else:
        return None
    best = max(range(BINS), key=lambda b: hist[b - 1] + hist[b] + hist[(b + 1) % BINS])
    vx = vy = 0.0
    for b in (best - 1, best, (best + 1) % BINS):
        centre = -math.pi + (b % BINS + 0.5) * 2 * math.pi / BINS
        vx += hist[b] * math.cos(centre)
        vy += hist[b] * math.sin(centre)
    return math.atan2(vy, vx), math.atan(slope / n)


def danger_peaks(map_id, side, points):
    """Primary + secondary (>=45 deg apart, weight >=0.24x) threat peaks for v16."""
    cells = PRIOR.get(map_id)
    if not cells:
        return None
    tag = side[:1]
    for reach in (1, 2):
        hist, slope, n = _gather(cells, tag, points, reach)
        if n >= 3:
            break
    else:
        return None
    scores = [hist[b - 1] + hist[b] + hist[(b + 1) % BINS] for b in range(BINS)]
    best = max(range(BINS), key=lambda b: scores[b])
    best_w = scores[best]
    if best_w <= 0.0:
        return None
    vx = vy = 0.0
    for b in (best - 1, best, (best + 1) % BINS):
        centre = -math.pi + (b % BINS + 0.5) * 2 * math.pi / BINS
        vx += hist[b % BINS] * math.cos(centre)
        vy += hist[b % BINS] * math.sin(centre)
    p1 = math.atan2(vy, vx)
    cands = [b for b in range(BINS) if min((b - best) % BINS, (best - b) % BINS) >= 3]
    sec = max(cands, key=lambda b: scores[b]) if cands else None
    p2 = None
    if sec is not None and scores[sec] >= 0.24 * best_w:
        svx = svy = 0.0
        for b in (sec - 1, sec, (sec + 1) % BINS):
            centre = -math.pi + (b % BINS + 0.5) * 2 * math.pi / BINS
            svx += hist[b % BINS] * math.cos(centre)
            svy += hist[b % BINS] * math.sin(centre)
        p2 = math.atan2(svy, svx)
    return p1, math.atan(slope / n), p2


def solve_molotov_pitch(d_xy, dz):
    """Closed-form low-arc pitch for full-strength throw (v0=17.145, g=8.128)."""
    if d_xy < 3.5 or d_xy > 25.0:
        return None
    v0, g = 17.145, 8.128
    disc = v0 ** 4 - g * (g * d_xy ** 2 + 2.0 * dz * v0 ** 2)
    if disc < 0:
        return None
    elev = math.atan((v0 ** 2 - math.sqrt(disc)) / (g * d_xy))
    ten_deg = math.radians(10.0)
    pitch = (elev - ten_deg) * (9.0 / 8.0 if elev >= ten_deg else 9.0 / 10.0)
    return pitch if abs(pitch) <= 0.92 else None


def clip(value):
    return max(-1.0, min(1.0, value))


def distance(a, b):
    return math.sqrt(sum((x - y)**2 for x, y in zip(a, b)))


def angle(value):
    return (value + math.pi) % (2 * math.pi) - math.pi


PICKUP_PRIMARIES = frozenset((
    "ak47", "m4a1", "m4a4", "galilar", "famas", "aug", "sg553",
    "mp9", "mac10", "mp7", "mp5sd", "ump45", "p90", "bizon"))
LEAD_SECONDS = 0.04
PICKUP_PATIENCE_TICKS = 480


def interact(action, **use):
    """An objective action; reloading would interrupt plant/defuse/pickup."""
    out = {k: v for k, v in action.items() if k != "reload"}
    out.update(use)
    return out


class Player:
    def __init__(self):
        self.nodes, self.edges, self.sites = {}, {}, []
        self.wg = None                  # `walkgraph`: decoded 2m verified walk graph
        self.raw_nav, self.shortest = False, False
        self.blocked = 0
        self.spawn_pads = {}
        self.pending_map = None
        self.path, self.goal = [], None
        self.path_ids, self.last_node, self.stalls = [], None, {}
        self.round = None
        self.last_position, self.stuck = None, 0
        self.anchor, self.anchor_tick = None, 0
        self.escape_until, self.escape_yaw, self.escapes = 0, 0.0, 0
        self.fired_last = False
        self.attack_site, self.late_switch = None, False
        self.bomb_trail = deque(maxlen=40)
        self.enemy_prev, self.target_seat, self.last_enemy_tick = {}, None, -10**9
        self.contact_start_tick = None  # `unpeek`: continuous contact onset tick
        self.magazine = {}
        self.pickup_target, self.pickup_failed = None, set()
        self.retake_searched, self.near_bomb_ticks = set(), 0
        self.util_state = {}
        self.turn_away = (0, 0.0)
        # `ct_rotate` & `postplant_v14` & `v15` per-round state
        self.ally_zone = {}
        self.rotated_site = None
        self.own_site_contact_tick = -10**9
        self.molo_done = False
        self.audio_bomb_site = None
        self.sound_look = (0, 0.0)
        self.prev_hp = 100.0
        self.last_enemy_spot = None
        self.crouch_peek_tick = -10**9
        self.no_crouch_until = 0
        self.cleared_corners = set()
        self.sweep_expired = set()
        self.sweep_start = {}
        self.sweep_ticks = {}
        self.sweep_seen = {}
        self.crouch_hist = {}
        self.smart_duck_tick = -10**9
        self.hw_probe_tick = -10**9

    def load_map(self, row):
        self.sites = row["sites"]
        self.spawn_pads = row.get("spawn_pads_by_side") or {}
        self.nodes = {n["id"]: n["position"]
                      for n in row["nav"]["nodes"]}
        self.edges = {key: [] for key in self.nodes}
        self.raw_nav = row["nav"].get("validated") is False
        blocked = set()
        if FEATURES.get("navfix") and self.raw_nav:
            blocked = {tuple(e) for e in BLOCKED.get(row.get("id", ""), [])}
            if FEATURES.get("mirage_rampfix") and row.get("id") == "mirage-cs2-v54":
                blocked.difference_update({("2524", "2502"), ("2502", "2480"), ("2480", "2441")})
                blocked.update({("2449", "2400"), ("2502", "2449")})
            if FEATURES.get("mirage_navfix_v22") and row.get("id") == "mirage-cs2-v54":
                blocked.update({
                    ("1304", "1295"), ("1295", "1304"),
                    ("1077", "1058"), ("1058", "1077"),
                })
            if FEATURES.get("mirage_winsill_v22") == "pure" and row.get("id") == "mirage-cs2-v54":
                blocked.update({("1304", "1295"), ("1295", "1304")})
            elif FEATURES.get("mirage_winsill_v22") and row.get("id") == "mirage-cs2-v54":
                sill_ids = {
                    nid for nid, np in self.nodes.items()
                    if 71.0 <= np[0] <= 77.2 and 65.4 <= np[1] <= 67.3 and np[2] >= 15.5
                }
                for e in row["nav"]["edges"]:
                    if e["from"] in sill_ids or e["to"] in sill_ids:
                        blocked.add((e["from"], "to" if False else e["to"]))
                        blocked.add((e["to"], e["from"]))
            if FEATURES.get("dust2_rampfix") and row.get("id") == "dust2-cs2-v54":
                blocked.add(("1530", "1546"))
            if FEATURES.get("dust2_navfix_v21") and row.get("id") == "dust2-cs2-v54":
                blocked.update({
                    ("585", "543"), ("543", "585"),
                    ("1995", "2001"), ("2001", "1995"),
                    ("1727", "1746"), ("1746", "1727"),
                    ("1757", "1906"), ("1906", "1757"),
                })
        for edge in row["nav"]["edges"]:
            if edge["kind"] != "ladder" and (edge["from"], edge["to"]) not in blocked:
                self.edges[edge["from"]].append(edge["to"])
                if edge["kind"] == "walk":
                    self.edges[edge["to"]].append(edge["from"])
        maps = FEATURES.get("dijkstra_maps")
        self.shortest = bool(FEATURES.get("dijkstra")) and (maps is None or row.get("id") in maps)
        wg_maps = FEATURES.get("walkgraph_maps")
        if (FEATURES.get("walkgraph") and decode_walkgraph is not None
                and (wg_maps is None or row.get("id") in wg_maps)):
            self.wg = decode_walkgraph(row.get("id", ""))
        else:
            self.wg = None

    def _plan_wg(self, start, goal):
        nodes = self.wg["nodes"]
        edges = self.wg["edges"]
        risk = self.wg["risk"]
        rw = float(FEATURES.get("walkgraph_risk", 0.35))
        first = min(nodes, key=lambda k: math.dist(start[:2], nodes[k][:2]) + 1.8 * abs(start[2] - nodes[k][2]))
        last = min(nodes, key=lambda k: math.dist(goal[:2], nodes[k][:2]) + 1.8 * abs(goal[2] - nodes[k][2]))
        parent, cost, heap = {first: None}, {first: 0.0}, [(0.0, first)]
        while heap:
            c, here = heappop(heap)
            if here == last:
                break
            if c > cost[here]:
                continue
            nh = nodes[here]
            for there in edges[here]:
                nt = nodes[there]
                step_d = distance(nh, nt)
                nc = c + step_d * (1.0 + rw * max(0.0, risk[there] - 1.0))
                if nc < cost.get(there, float("inf")):
                    cost[there], parent[there] = nc, here
                    heappush(heap, (nc, there))
        if last not in parent:
            return [goal], [None]
        ids, cursor = [], last
        while cursor is not None:
            ids.append(cursor)
            cursor = parent[cursor]
        ids.reverse()
        if len(ids) > 1 and math.dist(start[:2], nodes[ids[0]][:2]) < 1.8:
            ids.pop(0)
        return [nodes[k] for k in ids] + [goal], ids + [None]

    def plan(self, start, goal):
        if self.wg is not None:
            return self._plan_wg(start, goal)
        if not self.nodes:
            return [goal], [None]
        first = min(self.nodes,
                    key=lambda k: distance(start, self.nodes[k]))
        last = min(self.nodes,
                   key=lambda k: distance(goal, self.nodes[k]))
        if self.shortest:
            parent, cost, heap = {first: None}, {first: 0.0}, [(0.0, first)]
            while heap:
                c, here = heappop(heap)
                if here == last:
                    break
                if c > cost[here]:
                    continue
                for there in self.edges[here]:
                    nc = c + distance(self.nodes[here], self.nodes[there])
                    if nc < cost.get(there, float("inf")):
                        cost[there], parent[there] = nc, here
                        heappush(heap, (nc, there))
        else:
            queue, parent = deque([first]), {first: None}
            while queue and last not in parent:
                here = queue.popleft()
                for there in self.edges[here]:
                    if there not in parent:
                        parent[there] = here
                        queue.append(there)
        if last not in parent:
            return [goal], [None]
        ids, cursor = [], last
        while cursor is not None:
            ids.append(cursor)
            cursor = parent[cursor]
        ids.reverse()
        return [self.nodes[k] for k in ids] + [goal], ids + [None]

    def route(self, start, goal):
        return self.plan(start, goal)[0]

    def route_length(self, start, goal):
        path = self.route(start, goal)
        points = [start] + path
        return sum(distance(a, b) for a, b in zip(points, points[1:]))

    def nearest_site(self, pos, by_route):
        if by_route:
            return min(self.sites,
                       key=lambda s: self.route_length(pos, s["center"]))
        return min(self.sites, key=lambda s: distance(pos, s["center"]))

    def choose_attack_site(self, o, pos):
        m, bomb = o["me"], o["bomb"]
        if m["carrying_bomb"]:
            if self.attack_site is None:
                self.attack_site = self.nearest_site(pos, by_route=True)
            if not self.late_switch and o.get("phase_remaining_ticks", 1e9) < 2400:
                self.late_switch = True
                self.attack_site = self.nearest_site(pos, by_route=True)
            return self.attack_site
        position = bomb.get("position")
        if bomb.get("state") == "held" and position:
            self.bomb_trail.append(position)
            old = self.bomb_trail[0]
            closing = {s["id"]: distance(old, s["center"]) - distance(position, s["center"])
                       for s in self.sites}
            best = max(self.sites, key=lambda s: closing[s["id"]])
            if self.attack_site is None:
                self.attack_site = self.nearest_site(position, by_route=False)
            elif (best is not self.attack_site
                  and closing[best["id"]] - closing[self.attack_site["id"]] > 4.0):
                self.attack_site = best
        if self.attack_site is None:
            self.attack_site = self.sites[(o["round_index"] + o["seat"] % 2) % len(self.sites)]
        return self.attack_site

    def choose_defend_site(self, o, pos):
        own = self.sites[(o["round_index"] + o["seat"] % 2) % len(self.sites)]
        if not self.v14_on(o, "ct_rotate") or len(self.sites) < 2:
            return own
        for t in o.get("teammates") or []:
            if t.get("alive") and t.get("zone"):
                self.ally_zone[t["seat"]] = t["zone"]
        if o["visible"] and math.dist(pos[:2], own["center"][:2]) < 28.0:
            self.own_site_contact_tick = o["match_tick"]
            self.rotated_site = None
            return own
        if self.rotated_site is not None:
            return self.rotated_site
        if o["visible"] or o["match_tick"] - self.own_site_contact_tick <= 240:
            return own
        other = next((s for s in self.sites if s is not own), own)
        bomb = o["bomb"]
        if bomb.get("position"):
            bp = bomb["position"]
            if math.dist(bp[:2], other["center"][:2]) + 12.0 < math.dist(bp[:2], own["center"][:2]):
                self.rotated_site = other
                return other
        dead_other = dead_own = 0
        for t in o.get("teammates") or []:
            if not t.get("alive"):
                zn = self.ally_zone.get(t["seat"])
                if zn == other["id"]:
                    dead_other += 1
                elif zn == own["id"]:
                    dead_own += 1
        if dead_other >= 2 and dead_own == 0:
            self.rotated_site = other
            return other
        live_s = (o["round_tick"] - 360) / 60.0
        abt = o.get("alive_by_team") or [5, 5]
        my_team = o.get("team", 0 if o["seat"] < 5 else 1)
        if live_s > 34.0 and abt[my_team] <= 2 and abt[1 - my_team] >= 3 and self.own_site_contact_tick < 0:
            self.rotated_site = other
            return other
        return own

    def buy(self, o):
        m = o["me"]
        cash = m["cash"]
        attack = o["side"] == "attack"
        ct_gun = "m4a4" if self.v14_on(o, "ct_m4a4") else "m4a1"
        rifle = "ak47" if attack else ct_gun
        price = 2700 if attack else 2900
        primary = m["weapons"][0]
        has_rifle = primary is not None
        if not has_rifle:
            if cash >= price:
                return {"buy": rifle}
            pistol_round = o["round_index"] in (0, 12)
            if pistol_round and m["armor"] < 50 and cash >= 650:
                return {"buy": "armor"}
            if (self.v14_on(o, "smart_econ") or FEATURES.get("must_buy_v22")) and not pistol_round:
                rw = o.get("round_wins") or [0, 0]
                my_team = o.get("team", 0 if o["seat"] < 5 else 1)
                must_buy = o["round_index"] in (11, 23) or rw[1 - my_team] >= 12
                if must_buy:
                    if FEATURES.get("must_buy_v22"):
                        armor_thr = 1700 if attack else 1900
                        if m["armor"] < 50 and cash >= armor_thr:
                            return {"buy": "armor"}
                        opts = (("galilar", 1800), ("mac10", 1050)) if attack else (("mp9", 1250),)
                    else:
                        if m["armor"] < 50 and cash >= 1700:
                            return {"buy": "armor"}
                        opts = (("galilar", 1800), ("mac10", 1050)) if attack else (("famas", 2050), ("mp9", 1250))
                    for w_id, w_cost in opts:
                        if cash >= w_cost:
                            return {"buy": w_id}
                    if m["armor"] < 50 and cash >= 650:
                        return {"buy": "armor"}
                    sec = m["weapons"][1]
                    if (sec is None or sec.get("id") in ("pistol", "usp")) and cash >= 300:
                        return {"buy": "deagle" if cash >= 700 else "p250"}
            return {}
        if ((self.v14_on(o, "smart_econ") or FEATURES.get("must_buy_v22"))
                and primary.get("id") in ("mac10", "mp9") and cash >= price + 650):
            return {"buy": rifle}
        if m["armor"] < 50 and cash >= 650:
            return {"buy": "armor"}
        if m["armor"] > 0 and m.get("helmet") is False and cash >= 350:
            return {"buy": "helmet"}
        if not attack and not m["has_kit"] and cash >= 400:
            return {"buy": "defusekit"}
        held = m.get("throwable_kinds") or []
        if (self.top_smokes_enabled(o) and "smokegrenade" not in held and cash >= 300
                and any(p["side"] == o["side"] for p in TOP_SMOKES.get(o.get("map_id", ""), []))):
            return {"buy": "smokegrenade"}
        if self.v14_on(o, "postplant_v14") and attack and "molotov" not in held and cash >= 400:
            return {"buy": "molotov"}
        if self.choke_enabled(o):
            kinds = FEATURES.get("choke_kinds", ("smokegrenade", "flashbang"))
            wanted = {p["kind"] for p in CHOKES.get(o.get("map_id", ""), [])
                      if p["side"] == o["side"] and p["kind"] in kinds}
            for kind, price in (("smokegrenade", 300), ("flashbang", 200)):
                if kind in wanted and kind not in held and cash >= price:
                    return {"buy": kind}
        return {}

    @staticmethod
    def v14_on(o, key):
        val = FEATURES.get(key)
        if not val:
            return val
        maps = FEATURES.get(f"{key}_maps", FEATURES.get("v14_maps"))
        if maps is not None and o.get("map_id") not in maps:
            return False
        return val

    @staticmethod
    def v15_on(o, key, maps_key=None):
        val = FEATURES.get(key)
        if not val:
            return val
        maps = FEATURES.get(maps_key) if maps_key else None
        if maps is not None and o.get("map_id") not in maps:
            return False
        return val

    @staticmethod
    def top_smokes_enabled(o):
        if (FEATURES.get("d2_ct_midsmoke") and o.get("map_id") == "dust2-cs2-v54"
                and o.get("side") == "defend" and o.get("round_index", 0) not in (0, 12)):
            return True
        ts = FEATURES.get("top_smokes")
        if not ts:
            return False
        if ts == "attack" and o.get("side") != "attack":
            return False
        maps = FEATURES.get("top_smokes_maps")
        return maps is None or o.get("map_id") in maps

    @staticmethod
    def choke_enabled(o):
        maps = FEATURES.get("choke_maps")
        return bool(FEATURES.get("choke")) and (maps is None or o.get("map_id") in maps)

    def combat(self, o, action, gun):
        m = o["me"]
        enemy = self.pick_target(o)
        ex, ey, ez = self.lead(o, enemy)
        dx, dy = ex-m["x"], ey-m["y"]
        part = next((p for p in ("head", "chest", "abdomen")
                     if p in enemy["parts"]), "chest")
        as_mode = FEATURES.get("anti_strobe")
        ch_entry = self.crouch_hist.get(enemy.get("seat"))
        strobing = bool(as_mode and ch_entry is not None and ch_entry[-1] > o["match_tick"])
        torso_vis = ("chest" in enemy["parts"] or "abdomen" in enemy["parts"])
        inacc = (gun or {}).get("inaccuracy", 0.0)
        dist = math.hypot(dx, dy)
        if strobing and torso_vis:
            height = 1.01
        elif self.v14_on(o, "headcenter"):
            # Calibrated cylinder centres (dynamics.md): standing head [1.62,1.86]->1.74,
            # crouched head [0.88,1.14]->1.01 (1.64 clipped head-glitch cover).
            if enemy["crouch"]:
                height = {"head": 1.01, "chest": 0.68, "abdomen": 0.50}[part]
            else:
                height = {"head": 1.74, "chest": 1.22, "abdomen": 0.90}[part]
                if (FEATURES.get("burst_v20") and part == "head" and torso_vis
                        and inacc >= 0.0022 and dist < 50.0):
                    height = 1.44
        else:
            heights = {"head": 1.64, "chest": 1.18, "abdomen": 0.88}
            height = heights[part] * (0.6 if enemy["crouch"] else 1.0)
        unpeek_mode = self.v14_on(o, "unpeek")
        reloading_unpeek = bool(unpeek_mode and gun and gun.get("reload_until"))
        halfwall_stand = bool(self.v15_on(o, "reflex_v15", "reflex_maps")
                              and o["match_tick"] < self.no_crouch_until)
        crouch = True
        if halfwall_stand or reloading_unpeek:
            crouch = False
        punch = gun.get("aim_punch", {}) if gun else {}
        yaw = angle(math.atan2(-dy, dx) - m["yaw"]
                    - 2 * punch.get("yaw", 0.0))
        ready = bool(gun and gun["ammo"]
                     and not gun["reload_until"])
        if FEATURES.get("burst_v20"):
            spread_ok = (dist < 36.0 or inacc * dist <= 0.32)
        else:
            spread_ok = (dist < 30 or inacc * dist <= 0.2)
        trigger = action["weapon_slot"] == 0 or (
            not self.fired_last
            and (gun or {}).get("shot_ready", 0) <= o["match_tick"] + 2)
        tolerance = max(0.015, min(0.04, 0.4 / max(1.0, dist)))
        duck_dodge = False
        if (FEATURES.get("smart_duck") and crouch and m["grounded"]
                and torso_vis and dist <= 32.0):
            on_cd = ((gun or {}).get("shot_ready", 0) > o["match_tick"] + 3
                     or (action["weapon_slot"] == 1 and self.fired_last))
            far_turn = (abs(yaw) > 0.18 + tolerance
                        and ((o["match_tick"] // 3 + o["seat"]) % 2 == 1))
            if on_cd or far_turn:
                duck_dodge = True
                crouch = False
        if FEATURES.get("feedforward_eye"):
            eye = 0.95 if (crouch or duck_dodge) else 1.62
        else:
            eye = 0.95 if m["crouch"] else 1.62
        dz = ez + height - m["z"] - eye
        pitch = math.atan2(dz, max(0.1, dist))
        pitch -= m["pitch"] + 2 * punch.get("pitch", 0.0)
        if FEATURES.get("ff_aim_v20"):
            k_fire = max(1, min(3, (gun or {}).get("shot_ready", 0) - o["match_tick"]))
            yaw_chk = yaw - k_fire * clip(yaw / 0.15) * 0.05
            pitch_chk = pitch - k_fire * clip(pitch / 0.1) * (0.1 / 3.0)
        else:
            yaw_chk, pitch_chk = yaw, pitch
        if strobing and as_mode == "v2":
            if enemy["crouch"]:
                up_tol = max(0.010, min(0.03, 0.21 / max(1.0, dist))) if FEATURES.get("sky_guard") else tolerance
                pitch_ok = (-up_tol < pitch_chk < max(tolerance, 0.45 / max(1.0, dist)))
            else:
                pitch_ok = (-max(tolerance, 0.78 / max(1.0, dist)) < pitch_chk
                            < max(tolerance, 0.35 / max(1.0, dist)))
        elif FEATURES.get("ff_aim_v20") and not strobing and torso_vis and not enemy["crouch"]:
            pitch_ok = (-tolerance < pitch_chk < max(tolerance, 0.35 / max(1.0, dist)))
        elif FEATURES.get("sky_guard") and not strobing:
            up_tol = max(0.010, min(0.03, 0.21 / max(1.0, dist)))
            pitch_ok = (-up_tol < pitch_chk < tolerance)
        else:
            pitch_tol = max(tolerance, 0.75 / max(1.0, dist)) if strobing else tolerance
            pitch_ok = abs(pitch_chk) < pitch_tol
        fire = (not duck_dodge and ready and trigger and spread_ok
                and abs(yaw_chk) < tolerance and pitch_ok)
        if self.v15_on(o, "reflex_v15", "reflex_maps"):
            self.blocked = 0
            if FEATURES.get("escape_reset_v20"):
                self.escape_until = 0
                self.anchor, self.anchor_tick = [m["x"], m["y"], m["z"]], o["match_tick"]
            self.last_enemy_spot = (o["match_tick"], ex, ey, ez, bool(enemy["crouch"]))
            if halfwall_stand:
                crouch = False
                if m["crouch"]:
                    # tiny wish speed unlatches crouch (dynamics.py L95) with 0 move spread (<1.85 m/s)
                    action.setdefault("move_right", 0.05)
            elif FEATURES.get("halfwall_v2"):
                if (not m["crouch"]
                        and o["match_tick"] - getattr(self, "smart_duck_tick", -999) > 15
                        and math.hypot(m["vx"], m["vy"]) < 1.8):
                    self.crouch_peek_tick = o["match_tick"]
            elif not m["crouch"] and o["match_tick"] - getattr(self, "smart_duck_tick", -999) > 6:
                self.crouch_peek_tick = o["match_tick"]
        if duck_dodge:
            self.smart_duck_tick = o["match_tick"]
        if FEATURES.get("stopfire"):
            vx, vy = m["vx"], m["vy"]
            speed = math.hypot(vx, vy)
            if speed > 0.8:
                rel = math.atan2(-vy, vx) - m["yaw"]
                ahead, right = speed * math.cos(rel), -speed * math.sin(rel)
                action.update(move_forward=-clip(ahead / 0.8) if abs(ahead) > 0.4 else 0.0,
                              move_right=-clip(right / 0.8) if abs(right) > 0.4 else 0.0)
            if (fire and speed > 2.4 and dist > 10
                    and (gun or {}).get("id") in RIFLES):
                fire = False
        unpeek_mode = self.v14_on(o, "unpeek")
        if unpeek_mode:
            reloading = bool(gun and gun.get("reload_until"))
            bloomed_far = (unpeek_mode != "reload"
                           and dist > 38.0 and not fire
                           and (gun or {}).get("inaccuracy", 0.0) * dist > 0.23)
            if reloading or bloomed_far:
                # Never sit frozen crouched while unable to shoot accurately:
                # strafe laterally / slightly back to evade headshots & seek cover.
                crouch = False
                fire = False
                lat = 1.0 if ((o["match_tick"] // 36 + o["seat"]) % 2 == 0) else -1.0
                action.update(move_forward=-0.35 if reloading else 0.0,
                              move_right=0.9 * lat)
        if self.v15_on(o, "slice_pie", "slice_maps") and len(o["visible"]) >= 2 and dist > 14.0 and not (fire and dist < 20.0):
            # Outnumbered crossfire isolation (#10 / #1 tactic): retreat toward our last cover node
            # while tracking target until wall occludes 2nd enemy into a clean 1v1.
            crouch = False
            back_pt = None
            if self.wg is not None and self.last_node in self.wg["nodes"]:
                cand = self.wg["nodes"][self.last_node]
                if 0.8 < math.dist((m["x"], m["y"]), cand[:2]) < 9.0:
                    back_pt = cand
            elif self.last_node in self.nodes:
                cand = self.nodes[self.last_node]
                if 0.8 < math.dist((m["x"], m["y"]), cand[:2]) < 9.0:
                    back_pt = cand
            if back_pt is not None:
                byaw = angle(math.atan2(-(back_pt[1] - m["y"]), back_pt[0] - m["x"]) - m["yaw"])
                action.update(move_forward=0.95 * math.cos(byaw),
                              move_right=-0.95 * math.sin(byaw))
            else:
                lat = 1.0 if ((o["match_tick"] // 30 + o["seat"]) % 2 == 0) else -1.0
                action.update(move_forward=-0.75, move_right=0.65 * lat)
        if self.v14_on(o, "airhold") and not m["grounded"]:
            sah = FEATURES.get("safe_airhold")
            vz_abs = abs(m.get("vz", 0.0))
            if not sah:
                fire = False
            elif sah == "v2":
                ok_air = ((action["weapon_slot"] != 0 and vz_abs <= 1.8)
                          or vz_abs <= 0.55
                          or (dist < 7.5 and vz_abs <= 2.2))
                if not ok_air:
                    fire = False
            elif action["weapon_slot"] == 0 or vz_abs > 1.8:
                fire = False
        if (duck_dodge and not crouch and m["crouch"]
                and abs(action.get("move_forward", 0.0)) < 1e-4
                and abs(action.get("move_right", 0.0)) < 1e-4):
            action["move_right"] = 0.03 if ((o["match_tick"] // 3 + o["seat"]) % 2 == 0) else -0.03
        action.update(yaw_rate=clip(yaw / 0.15),
                      pitch_rate=clip(pitch / 0.1), crouch=crouch, fire=fire)
        return action

    def pick_target(self, o):
        m = o["me"]

        def cost(e):
            off = abs(angle(math.atan2(-(e["y"]-m["y"]), e["x"]-m["x"]) - m["yaw"]))
            return off + 0.005 * math.hypot(e["x"]-m["x"], e["y"]-m["y"])

        best = min(o["visible"], key=cost)
        current = next((e for e in o["visible"]
                        if e.get("seat") == self.target_seat), None)
        if current is not None and cost(current) < cost(best) + 0.1:
            best = current
        self.target_seat = best.get("seat")
        return best

    def lead(self, o, enemy):
        x, y, z = enemy["x"], enemy["y"], enemy["z"]
        prev = self.enemy_prev.get(enemy.get("seat"))
        if prev is not None:
            dt = (o["match_tick"] - prev[0]) / 60
            if 0 < dt <= 0.2:
                vx, vy = (x - prev[1]) / dt, (y - prev[2]) / dt
                speed = math.hypot(vx, vy)
                if speed > 8.0:
                    vx, vy = vx * 8.0 / speed, vy * 8.0 / speed
                x, y = x + vx * LEAD_SECONDS, y + vy * LEAD_SECONDS
        return x, y, z

    def observe(self, o):
        visible = o.get("visible") or []
        self.enemy_prev = {e.get("seat"): (o["match_tick"], e["x"], e["y"], e["z"])
                           for e in visible}
        if visible:
            self.last_enemy_tick = o["match_tick"]

    def weapon_pickup(self, o, pos, action):
        m, tick = o["me"], o["match_tick"]
        if m["weapons"][0] is not None:
            self.pickup_target = None
            return None
        for item in o.get("world_items") or []:
            where = item.get("position")
            if (item.get("kind") not in PICKUP_PRIMARIES or not where
                    or item.get("id") in self.pickup_failed
                    or distance(pos, where) > 15 or abs(where[2] - pos[2]) > 1.5):
                continue
            if (self.pickup_target is None
                    or distance(pos, where) < distance(pos, self.pickup_target[1])):
                self.pickup_target = (item["id"], list(where), tick)
        if self.pickup_target is None:
            return None
        item_id, where, since = self.pickup_target
        if tick - since > PICKUP_PATIENCE_TICKS:
            self.pickup_failed.add(item_id)
            self.pickup_target = None
            return None
        if distance(pos, where) < 1.2:
            if m.get("pickup_ready_tick", 0) > tick:
                return action
            return interact(action, use="pickup", pickup_id=item_id)
        return self.move(o, where, action)

    def retake_site(self, o, pos):
        own = self.sites[(o["round_index"] + o["seat"] % 2) % len(self.sites)]
        order = [own] + [s for s in self.sites if s is not own]
        for s in order:
            if s["id"] in self.retake_searched:
                continue
            if distance(pos, s["center"]) < 4.0:
                self.retake_searched.add(s["id"])
                continue
            return s
        self.retake_searched.clear()
        return own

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
            (self.path, self.path_ids), self.goal = self.plan(pos, goal), list(goal)
        reach_xy = 1.35 if self.wg is not None else 1.0
        while (len(self.path) > 1 and
               math.dist(pos[:2], self.path[0][:2]) < reach_xy and
               abs(pos[2] - self.path[0][2]) < 2.0):
            self.path.pop(0)
            self.last_node = self.path_ids.pop(0)
        point = self.path[0]
        dx, dy = point[0]-pos[0], point[1]-pos[1]
        yaw = angle(math.atan2(-dy, dx) - m["yaw"])
        moved = (self.last_position is None
                 or distance(pos, self.last_position) > 0.01)
        self.stuck = 0 if moved else self.stuck + 1
        self.last_position = pos
        walk_move = False
        if (self.v15_on(o, "audio_sense", "audio_maps")
                and distance(pos, goal) < 18.0
                and all(not t.get("alive") for t in (o.get("teammates") or []))):
            urgent_def = (o["side"] == "defend" and o["bomb"].get("state") == "planted"
                          and o["bomb"].get("fuse_end_tick") is not None
                          and o["bomb"]["fuse_end_tick"] - tick < 960)
            if not urgent_def and o.get("phase_remaining_ticks", 9999) > 1200:
                walk_move = True
        action.update(move_forward=math.cos(yaw),
                      move_right=-math.sin(yaw),
                      yaw_rate=clip(yaw / 0.15),
                      pitch_rate=clip(-m["pitch"] / 0.1), walk=walk_move)
        ahead = [pos[0] + 4 * dx / max(1e-6, math.hypot(dx, dy)),
                 pos[1] + 4 * dy / max(1e-6, math.hypot(dx, dy)), pos[2]]
        self.aim_prior(o, [pos, ahead], action)
        if self.anchor is None or math.dist(pos[:2], self.anchor[:2]) > 0.6:
            self.anchor, self.anchor_tick = pos, tick
        if tick >= self.escape_until and tick - self.anchor_tick > 60:
            if FEATURES.get("navfix") and self.wg is None:
                self.drop_stalled_edge(pos)
            self.escapes += 1
            turn = (1 if (o["seat"] + self.escapes) % 2 else -1)
            self.escape_yaw = m["yaw"] + turn * (1.2 + 0.4 * (self.escapes % 3))
            self.escape_until = tick + 120
            self.anchor, self.anchor_tick = pos, self.escape_until
            self.path, self.path_ids = [], []
        if tick < self.escape_until:
            yaw = angle(self.escape_yaw - m["yaw"])
            action.update(move_forward=0.9 * math.cos(yaw),
                          move_right=-0.9 * math.sin(yaw),
                          yaw_rate=clip(yaw / 0.15),
                          jump=bool(m["grounded"] and tick % 30 == 0))
        elif (self.wg is not None and self.path_ids
              and (self.last_node, self.path_ids[0]) in self.wg["jump"]
              and math.hypot(dx, dy) < 2.8):
            action["jump"] = bool(m["grounded"] and tick % 18 == 0)
        elif point[2] - pos[2] > 0.45 and math.hypot(dx, dy) < 1.8:
            action["jump"] = bool(m["grounded"] and tick % 24 == 0)
        elif FEATURES.get("ledgejump") == "step":
            if point[2] - pos[2] > 0.3 and math.hypot(dx, dy) < 6.0:
                self.blocked = self.blocked + 1 if math.hypot(m["vx"], m["vy"]) < 1.0 else 0
                if self.blocked >= 4 and m["grounded"]:
                    action["jump"] = True
                    self.blocked = 0
            else:
                self.blocked = 0
        elif FEATURES.get("ledgejump"):
            self.blocked = self.blocked + 1 if math.hypot(m["vx"], m["vy"]) < 1.0 else 0
            if self.blocked >= 4 and m["grounded"]:
                action["jump"] = True
                self.blocked = 0
        if (FEATURES.get("dust2_mid_cross") is True and o.get("map_id") == "dust2-cs2-v54"
                and 153.5 <= pos[0] <= 162.0 and pos[2] < 19.0):
            if (dy < -0.2 and 89.7 <= pos[1] <= 91.5) or (dy > 0.2 and 87.5 <= pos[1] <= 89.3):
                action["jump"] = bool(m["grounded"])
        return action

    def drop_stalled_edge(self, pos):
        target = self.path_ids[0] if self.path_ids else None
        if target is None or not self.raw_nav or self.goal is None:
            return
        self.stalls[target] = self.stalls.get(target, 0) + 1
        if self.stalls[target] < 2:
            return
        before = self.route_length(pos, self.goal)
        sources = {key for key, node in self.nodes.items()
                   if math.dist(node[:2], pos[:2]) < 2.5 and abs(node[2] - pos[2]) < 2.5}
        if self.last_node is not None:
            sources.add(self.last_node)
        removed = [key for key in sources if target in self.edges[key]]
        for key in removed:
            self.edges[key].remove(target)
        _, ids = self.plan(pos, self.goal)
        if len(ids) < 2 or self.route_length(pos, self.goal) > before + 10.0:
            for key in removed:
                self.edges[key].append(target)
            return
        self.path, self.path_ids = [], []

    def sweep_aim(self, o, pos, action):
        """`corner_sweep`: pre-clear BVH-verified close CT ambush corners when entering a bombsite."""
        if not self.sites:
            return False
        site = self.attack_site or min(self.sites, key=lambda s: math.dist(pos[:2], s["center"][:2]))
        sc = site["center"]
        map_id = o.get("map_id", "")
        use_v20 = (bool(FEATURES.get("rat_vis_v20"))
                   and (FEATURES.get("rat_vis_v20") is True
                        or map_id in FEATURES.get("rat_vis_v20", ())))
        strict_vis = (bool(FEATURES.get("rat_vis_strict"))
                      and (FEATURES.get("rat_vis_strict") is True
                           or map_id in FEATURES.get("rat_vis_strict", ())))
        dm_sw = (bool(FEATURES.get("d2_mir_sweep_v20"))
                 and map_id in ("dust2-cs2-v54", "mirage-cs2-v54"))
        sw_m = FEATURES.get("sweep_fix_v21")
        sw_v21 = ((sw_m is True and map_id in ("dust2-cs2-v54", "mirage-cs2-v54"))
                  or (sw_m == "d2" and map_id == "dust2-cs2-v54"))
        fast_sw = bool(FEATURES.get("sweep_fast"))
        if dm_sw:
            r_pad = 6.5 if (map_id == "dust2-cs2-v54" and site["id"] == "A") else 5.5
            z_lim = 4.0
        elif use_v20 and not fast_sw:
            r_pad = 16.0 if (map_id == "dust2-cs2-v54" and site["id"] == "A") else 6.5
            z_lim = 4.5
        elif use_v20 and fast_sw:
            r_pad, z_lim = 5.5, 4.0
        else:
            r_pad, z_lim = 5.5, 3.5
        if math.dist(pos[:2], sc[:2]) > site.get("radius", 5.0) + r_pad or abs(pos[2] - sc[2]) > z_lim:
            return False
        rc_tab = RAT_CORNERS_V20 if (use_v20 or dm_sw) else RAT_CORNERS
        corners = rc_tab.get(map_id, {}).get(site["id"]) or []
        if not corners:
            return False
        m, tick = o["me"], o["match_tick"]
        eye_z = pos[2] + (0.95 if m["crouch"] else 1.62)
        if use_v20 and fast_sw:
            max_d, max_wait, seen_ang_need = 22.0, 21, (1, 0.65)
        elif use_v20 and not dm_sw:
            max_d = 33.5 if (map_id == "dust2-cs2-v54" and site["id"] == "A") else 26.0
            max_wait, seen_ang_need = 42, (2, 0.45)
        else:
            max_d, max_wait, seen_ang_need = 26.0, 36, (2, 0.45)
        cell_xy = (int(math.floor(pos[0] / 2.0)), int(math.floor(pos[1] / 2.0)))
        for ci, c in enumerate(corners):
            key = (site["id"], ci)
            if key in self.cleared_corners or (sw_v21 and key in self.sweep_expired):
                continue
            d_xy = math.hypot(c[0] - pos[0], c[1] - pos[1])
            if d_xy < 1.8 or d_xy > max_d:
                continue
            if sw_v21:
                if map_id == "dust2-cs2-v54" and site["id"] == "B" and ci == 0 and pos[0] < 167.2 and pos[1] > 59.2:
                    continue
                if d_xy >= 3.0:
                    vset = RAT_VIS.get((map_id, site["id"], ci))
                    if vset is not None and cell_xy not in vset:
                        continue
            elif dm_sw:
                if ((FEATURES.get("mirage_pp_aim_v22") or FEATURES.get("mirage_winsill_v22") is True)
                        and map_id == "mirage-cs2-v54"
                        and site["id"] == "B" and ci == 0 and pos[0] < 109.0 and pos[1] > 50.6):
                    continue
                if d_xy >= 7.5:
                    vset = RAT_VIS.get((map_id, site["id"], ci))
                    if vset is not None and cell_xy not in vset:
                        continue
            elif use_v20 or strict_vis:
                vset = RAT_VIS.get((map_id, site["id"], ci))
                if vset is not None and cell_xy not in vset:
                    continue
            if sw_v21:
                used = self.sweep_ticks.get(key, 0) + 3
                self.sweep_ticks[key] = used
                if used > 66:
                    self.sweep_expired.add(key)
                    continue
            else:
                t0 = self.sweep_start.setdefault(key, tick)
                if tick - t0 > max_wait:
                    self.cleared_corners.add(key)
                    continue
            cyaw = math.atan2(-(c[1] - pos[1]), c[0] - pos[0])
            cpitch = math.atan2(c[2] - eye_z, max(0.5, d_xy))
            dyaw = angle(cyaw - m["yaw"])
            if abs(dyaw) < seen_ang_need[1]:
                self.sweep_seen[key] = self.sweep_seen.get(key, 0) + 1
                if self.sweep_seen[key] >= seen_ang_need[0]:
                    self.cleared_corners.add(key)
            action.update(yaw_rate=clip(dyaw / 0.15),
                          pitch_rate=clip((cpitch - m["pitch"]) / 0.1))
            return True
        return False

    def aim_prior(self, o, points, action, stationary=False):
        if (self.v15_on(o, "reflex_v15", "reflex_maps") and self.last_enemy_spot is not None
                and 0 < o["match_tick"] - self.last_enemy_spot[0] <= 72):
            m = o["me"]
            _, ex, ey, ez, ecr = self.last_enemy_spot
            eye = 0.95 if m["crouch"] else 1.62
            th = 1.01 if ecr else 1.74
            dx, dy = ex - m["x"], ey - m["y"]
            tyaw = math.atan2(-dy, dx)
            tpitch = math.atan2(ez + th - m["z"] - eye, max(0.1, math.hypot(dx, dy)))
            action.update(yaw_rate=clip(angle(tyaw - m["yaw"]) / 0.15),
                          pitch_rate=clip((tpitch - m["pitch"]) / 0.1))
            return True
        if ((self.v15_on(o, "audio_sense", "audio_maps") or self.v15_on(o, "reflex_v15", "reflex_maps"))
                and o["match_tick"] < self.sound_look[0]):
            m = o["me"]
            action.update(yaw_rate=clip(angle(self.sound_look[1] - m["yaw"]) / 0.15),
                          pitch_rate=clip(-m["pitch"] / 0.1))
            return True
        cra = FEATURES.get("ct_retake_aim_v20")
        if (cra and o["side"] == "defend" and o.get("bomb", {}).get("state") == "planted"
                and self.goal is not None
                and (cra is True
                     or (cra == "d2" and o.get("map_id") == "dust2-cs2-v54")
                     or (cra == "d2_nev" and o.get("map_id") in ("dust2-cs2-v54", "nevaio-r3-v54"))
                     or (cra == "dm" and o.get("map_id") in ("dust2-cs2-v54", "mirage-cs2-v54")))):
            p0 = points[0]
            dg = math.hypot(self.goal[0] - p0[0], self.goal[1] - p0[1])
            max_dg = 32.0 if (cra == "d2_nev" and o.get("map_id") == "nevaio-r3-v54") else 22.0
            if 2.2 < dg < max_dg:
                m = o["me"]
                tyaw = math.atan2(-(self.goal[1] - p0[1]), self.goal[0] - p0[0])
                tpitch = math.atan2(self.goal[2] - p0[2], max(1.0, dg))
                action.update(yaw_rate=clip(angle(tyaw - m["yaw"]) / 0.15),
                              pitch_rate=clip((tpitch - m["pitch"]) / 0.1))
                return True
        if self.v15_on(o, "corner_sweep", "sweep_maps") and o["side"] == "attack":
            bstate = o.get("bomb", {}).get("state")
            f_end = o.get("bomb", {}).get("fuse_end_tick")
            sw_m = FEATURES.get("sweep_fix_v21")
            mp_id = o.get("map_id")
            early_pp = (((sw_m is True and mp_id in ("dust2-cs2-v54", "mirage-cs2-v54"))
                         or (sw_m == "d2" and mp_id == "dust2-cs2-v54"))
                        and bstate == "planted" and f_end is not None
                        and f_end - o["match_tick"] > 1980)
            if bstate != "planted" or early_pp:
                if self.sweep_aim(o, points[0], action):
                    return True
        if (not stationary and FEATURES.get("mirage_pp_aim_v22")
                and o.get("map_id") == "mirage-cs2-v54" and o["side"] == "attack"
                and o.get("bomb", {}).get("state") == "planted"
                and o.get("bomb", {}).get("site") == "A"):
            p0 = points[0]
            if 38.0 <= p0[0] <= 62.0 and 86.0 <= p0[1] <= 106.0:
                m = o["me"]
                tyaw = math.atan2(-(76.0 - p0[1]), 56.5 - p0[0])
                action.update(yaw_rate=clip(angle(tyaw - m["yaw"]) / 0.15),
                              pitch_rate=clip(-m["pitch"] / 0.1))
                return True
        if (stationary and self.v15_on(o, "bimodal_glance", "glance_maps")
                and o.get("round_tick", 0) >= 360 + 960):
            pk = danger_peaks(o.get("map_id", ""), o["side"], points)
            if pk is None:
                return False
            p1, pitch, p2 = pk
            tyaw = p1
            if p2 is not None:
                delta = angle(p2 - p1)
                ad = abs(delta)
                if ad <= 1.71:
                    shift = min(0.47, max(0.0, ad - 0.76))
                    tyaw = angle(p1 + math.copysign(shift, delta))
                else:
                    phase = (o["match_tick"] // 3 + o["seat"] * 7) % 38
                    if phase >= 30:
                        shift = max(0.0, ad - 0.65)
                        tyaw = angle(p1 + math.copysign(shift, delta))
            m = o["me"]
            action.update(yaw_rate=clip(angle(tyaw - m["yaw"]) / 0.15),
                          pitch_rate=clip((pitch - m["pitch"]) / 0.1))
            return True
        look = danger_look(o.get("map_id", ""), o["side"], points)
        if look is None:
            return False
        m = o["me"]
        action.update(yaw_rate=clip(angle(look[0] - m["yaw"]) / 0.15),
                      pitch_rate=clip((look[1] - m["pitch"]) / 0.1))
        return True

    def _retake_yaw(self, sid, ref_xy):
        pads = (self.spawn_pads or {}).get("defend") or []
        vx = vy = 0.0
        if pads:
            cx = sum(p[0] for p in pads) / len(pads) - ref_xy[0]
            cy = sum(p[1] for p in pads) / len(pads) - ref_xy[1]
            n = math.hypot(cx, cy)
            if n > 1e-3:
                vx += 0.65 * (cx / n)
                vy += 0.65 * (cy / n)
        other = next((s for s in self.sites if s.get("id") != sid), None)
        if other is not None:
            ox = other["center"][0] - ref_xy[0]
            oy = other["center"][1] - ref_xy[1]
            n2 = math.hypot(ox, oy)
            if n2 > 1e-3:
                vx += 0.35 * (ox / n2)
                vy += 0.35 * (oy / n2)
        return math.atan2(-vy, vx) if math.hypot(vx, vy) > 1e-3 else None

    def postplant_act(self, o, pos, site, bomb, action):
        """`postplant_v14`: hold from an 8-14m cover spot with micro-jiggle and
        throw a closed-form 0.27m ballistic molotov onto the bomb during CT retake."""
        m, tick = o["me"], o["match_tick"]
        bp = bomb.get("position")
        # 1. Ballistic post-plant molotov onto C4 during prime defuse window
        if (not self.molo_done and bp and "molotov" in (m.get("throwable_kinds") or [])
                and m.get("grounded", True)):
            fuse_end = bomb.get("fuse_end_tick")
            fuse_rem = (fuse_end - tick) if fuse_end is not None else 9999
            if 390 <= fuse_rem <= 1260:
                d_xy = math.hypot(bp[0] - pos[0], bp[1] - pos[1])
                eye_h = 0.95 if m["crouch"] else 1.62
                pitch_t = solve_molotov_pitch(d_xy, bp[2] - (pos[2] + eye_h))
                if pitch_t is not None:
                    yaw_t = math.atan2(-(bp[1] - pos[1]), bp[0] - pos[0])
                    dyaw = angle(yaw_t - m["yaw"])
                    dpitch = pitch_t - m["pitch"]
                    out = dict(action, move_forward=0.0, move_right=0.0,
                               crouch=False,
                               yaw_rate=clip(dyaw / 0.15),
                               pitch_rate=clip(dpitch / 0.1))
                    if (abs(dyaw) < 0.012 and abs(dpitch) < 0.012
                            and math.hypot(m["vx"], m["vy"]) < 0.15
                            and m.get("throw_ready", 0) <= tick):
                        out["throw"] = "molotov"
                        self.molo_done = True
                    self.anchor, self.anchor_tick = pos, tick
                    return out
        # 2. Move to a verified 8-14m cover spot watching the site
        sid = bomb.get("site") or site.get("id")
        pp_guard = bool(FEATURES.get("pp_guard_v20"))
        pp_tab = POSTPLANT_SPOTS_V20 if FEATURES.get("dust2_b_backplat") else POSTPLANT_SPOTS
        spots = pp_tab.get(o.get("map_id", ""), {}).get(sid) or []
        if FEATURES.get("mirage_pp_aim_v22") == "safe_spots" and o.get("map_id") == "mirage-cs2-v54" and sid == "A":
            spots = [sp for sp in spots if sp[0] > 40.0] or spots
        bref = bp or site["center"]
        if spots:
            if pp_guard and len(spots) > 1:
                scored = []
                for sp in spots:
                    yb_sp = math.atan2(-(bref[1] - sp[1]), bref[0] - sp[0])
                    ry_sp = self._retake_yaw(sid, sp)
                    off = abs(angle(ry_sp - yb_sp)) if ry_sp is not None else 0.0
                    scored.append((off, sp))
                min_off = min(x[0] for x in scored)
                good = [sp for off, sp in scored if off <= min_off + 0.55 and off < 2.1]
                pool = good if good else [min(scored, key=lambda x: x[0])[1]]
                sp = pool[o["seat"] % len(pool)]
            else:
                sp = spots[o["seat"] % len(spots)]
            cgoal = [sp[0], sp[1], sp[2]]
            if math.dist(pos[:2], cgoal[:2]) > 1.8 or abs(pos[2] - cgoal[2]) > 2.0:
                return self.move(o, cgoal, action)
        elif bp and math.dist(pos[:2], bp[:2]) > 9.0:
            return self.move(o, list(bp), action)
        # 3. Hold at cover spot facing bomb/retake with subtle anti-prefire jiggle
        jig = 0.55 if ((tick // 42 + o["seat"]) % 2 == 0) else -0.55
        hold = dict(action, walk=True, move_forward=0.0, move_right=jig)
        if bp and math.dist(pos[:2], bp[:2]) > 2.5:
            yaw_b = math.atan2(-(bp[1] - pos[1]), bp[0] - pos[0])
            fuse_end = bomb.get("fuse_end_tick")
            fuse_rem = (fuse_end - tick) if fuse_end is not None else 9999
            if pp_guard and fuse_rem > 420:
                ry = self._retake_yaw(sid, pos)
                if ry is not None:
                    d_ry = angle(ry - yaw_b)
                    ad_ry = abs(d_ry)
                    if ad_ry <= 1.55:
                        # Single FOV cone covers BOTH bomb and CT retake approach!
                        w = 0.60 if fuse_rem > 660 else 0.35
                        yaw_b = angle(yaw_b + w * d_ry)
                    else:
                        # Spot sits between bomb and CT retake: watch CT approach first, check bomb periodically
                        cyc = (tick // 3 + o["seat"] * 7) % 44
                        if fuse_rem > 660:
                            if cyc < 30:
                                yaw_b = ry
                        elif cyc >= 26:
                            yaw_b = ry
            elif self.v15_on(o, "bimodal_glance", "glance_maps"):
                if fuse_rem > 420:
                    pk = danger_peaks(o.get("map_id", ""), "attack", [pos])
                    flank_yaw = None
                    if pk is not None:
                        if abs(angle(pk[0] - yaw_b)) >= 0.75:
                            flank_yaw = pk[0]
                        elif pk[2] is not None and abs(angle(pk[2] - yaw_b)) >= 0.75:
                            flank_yaw = pk[2]
                    if flank_yaw is not None:
                        dpp = angle(flank_yaw - yaw_b)
                        adp = abs(dpp)
                        if adp <= 1.71:
                            yaw_b = angle(yaw_b + math.copysign(min(0.48, max(0.0, adp - 0.76)), dpp))
                        elif (tick // 3 + o["seat"] * 7) % 36 >= 27:
                            yaw_b = angle(yaw_b + math.copysign(max(0.0, adp - 0.65), dpp))
            hold.update(yaw_rate=clip(angle(yaw_b - m["yaw"]) / 0.15),
                        pitch_rate=clip(-m["pitch"] / 0.1))
        elif not self.aim_prior(o, [pos], hold, stationary=True):
            hold["yaw_rate"] = 0.15
        self.anchor, self.anchor_tick = pos, tick
        return hold

    def act(self, o):
        if "map" in o:
            self.pending_map = o["map"]
        if self.pending_map is not None and ("map" not in o or o["phase"] == "live"):
            self.load_map(self.pending_map)
            self.pending_map = None
        if self.round != o["round_index"]:
            self.round = o["round_index"]
            self.path, self.goal = [], None
            self.path_ids, self.last_node = [], None
            self.last_position, self.stuck = None, 0
            self.anchor, self.anchor_tick = None, 0
            self.escape_until, self.escapes = 0, 0
            self.attack_site, self.late_switch = None, False
            self.bomb_trail.clear()
            self.contact_start_tick = None
            self.pickup_target, self.pickup_failed = None, set()
            self.retake_searched, self.near_bomb_ticks = set(), 0
            self.util_state, self.turn_away = {}, (0, 0.0)
            self.ally_zone = {}
            self.rotated_site = None
            self.own_site_contact_tick = -10**9
            self.molo_done = False
            self.audio_bomb_site = None
            self.sound_look = (0, 0.0)
            self.prev_hp = 100.0
            self.last_enemy_spot = None
            self.crouch_peek_tick = -10**9
            self.no_crouch_until = 0
            self.cleared_corners = set()
            self.sweep_expired = set()
            self.sweep_start = {}
            self.sweep_ticks = {}
            self.sweep_seen = {}
            self.crouch_hist = {}
            self.smart_duck_tick = -10**9
            self.hw_probe_tick = -10**9
        m = o["me"]
        if not m["alive"] or o["phase"] not in ("buy", "live"):
            return {}
        if o["phase"] == "buy":
            self.prev_hp = m["hp"]
            return self.buy(o)
        pos = [m["x"], m["y"], m["z"]]
        reflex = self.v15_on(o, "reflex_v15", "reflex_maps")
        if o["visible"]:
            as_mode = FEATURES.get("anti_strobe")
            if as_mode:
                tk = o["match_tick"]
                for en in o["visible"]:
                    es = en.get("seat")
                    ec = bool(en.get("crouch"))
                    prev_c = self.crouch_hist.get(es)
                    if as_mode == "v2":
                        ft = prev_c[2] if prev_c is not None else -999
                        su = prev_c[3] if prev_c is not None else 0
                        if prev_c is not None and prev_c[1] != ec and 0 < tk - prev_c[0] <= 18:
                            if 0 < tk - ft <= 24:
                                su = tk + 90
                            ft = tk
                        self.crouch_hist[es] = (tk, ec, ft, su)
                    else:
                        su = prev_c[2] if prev_c is not None else 0
                        if prev_c is not None and prev_c[1] != ec and 0 < tk - prev_c[0] <= 18:
                            su = tk + 90
                        self.crouch_hist[es] = (tk, ec, su)
            if self.contact_start_tick is None:
                self.contact_start_tick = o["match_tick"]
            self.sound_look = (0, 0.0)
        else:
            self.contact_start_tick = None
            if reflex:
                if 0 < o["match_tick"] - self.crouch_peek_tick <= 6 and m["crouch"]:
                    if FEATURES.get("halfwall_v2"):
                        if math.hypot(m["vx"], m["vy"]) < 1.2:
                            if 0 < o["match_tick"] - self.hw_probe_tick <= 24:
                                self.no_crouch_until = o["match_tick"] + 150
                            else:
                                self.no_crouch_until = o["match_tick"] + 9
                                self.hw_probe_tick = o["match_tick"]
                    else:
                        self.no_crouch_until = o["match_tick"] + 150
                hurt_thr = (float(FEATURES.get("mirage_hurt_hp", 8.0))
                            if o.get("map_id") == "mirage-cs2-v54" else 8.0)
                if self.prev_hp - m["hp"] >= hurt_thr and m["grounded"]:
                    dir_snd = None
                    for snd in (o.get("sounds") or []):
                        if snd.get("type") in ("gunshot", "footstep") and snd.get("direction") in ("left", "right"):
                            dir_snd = snd["direction"]
                            break
                    rf_mode = FEATURES.get("reflex_fix_v20")
                    rf_active = bool(rf_mode is True
                                     or (rf_mode == "dm_clean"
                                         and o.get("map_id") in ("dust2-cs2-v54", "mirage-cs2-v54")))
                    if rf_active:
                        sw_m = FEATURES.get("sweep_fix_v21")
                        mp_id = o.get("map_id")
                        sw_v21_r = ((sw_m is True and mp_id in ("dust2-cs2-v54", "mirage-cs2-v54"))
                                    or (sw_m == "d2" and mp_id == "dust2-cs2-v54"))
                        if dir_snd is not None and (not sw_v21_r or o["match_tick"] >= self.sound_look[0]):
                            turn_rad = 1.75 if dir_snd == "left" else -1.75
                            self.sound_look = (o["match_tick"] + 33, angle(m["yaw"] + turn_rad))
                            self.last_enemy_spot = None
                        elif dir_snd is None and o["match_tick"] >= self.sound_look[0]:
                            map_id = o.get("map_id", "")
                            cell_xy = (int(math.floor(pos[0] / 2.0)), int(math.floor(pos[1] / 2.0)))
                            snap_yaw = None
                            best_d = 22.0
                            vis_min_d = 3.0 if sw_v21_r else 7.5
                            for sid_k, clist in RAT_CORNERS_V20.get(map_id, {}).items():
                                for ci, c in enumerate(clist):
                                    if rf_mode == "dm_clean" and (ci > 0 or (sid_k, ci) in self.cleared_corners):
                                        continue
                                    if sw_v21_r and map_id == "dust2-cs2-v54" and sid_k == "B" and ci == 0 and pos[0] < 167.2 and pos[1] > 59.2:
                                        continue
                                    d_c = math.hypot(c[0] - pos[0], c[1] - pos[1])
                                    if d_c < best_d and abs(c[2] - pos[2]) <= 4.5:
                                        vset = RAT_VIS.get((map_id, sid_k, ci))
                                        if d_c < vis_min_d or vset is None or cell_xy in vset:
                                            cy = math.atan2(-(c[1] - pos[1]), c[0] - pos[0])
                                            if abs(angle(cy - m["yaw"])) >= 0.90:
                                                best_d, snap_yaw = d_c, cy
                            if snap_yaw is None and rf_mode is True:
                                pk = danger_peaks(map_id, o["side"], [pos])
                                if pk is not None:
                                    for py in (pk[0], pk[2]):
                                        if py is not None and abs(angle(py - m["yaw"])) >= 0.90:
                                            snap_yaw = py
                                            break
                            if snap_yaw is None:
                                tr = 1.85 if (o["seat"] % 2 == 0) else -1.85
                                snap_yaw = angle(m["yaw"] + tr)
                            self.sound_look = (o["match_tick"] + 36, snap_yaw)
                            self.last_enemy_spot = None
                    else:
                        turn_rad = 1.85 if (o["seat"] % 2 == 0) else -1.85
                        if dir_snd is not None:
                            turn_rad = 1.75 if dir_snd == "left" else -1.75
                        self.sound_look = (o["match_tick"] + 33, angle(m["yaw"] + turn_rad))
                        self.last_enemy_spot = None
            if self.v15_on(o, "audio_sense", "audio_maps") and self.sites and o["match_tick"] >= self.sound_look[0]:
                my_zone = min(self.sites, key=lambda s: math.dist(pos[:2], s["center"][:2]))["id"]
                mates = o.get("teammates") or []
                no_ally_all = all(not t.get("alive") for t in mates)
                no_ally_zone = no_ally_all or all(not t.get("alive") or t.get("zone") != my_zone for t in mates)
                if no_ally_zone:
                    for snd in (o.get("sounds") or []):
                        if (snd.get("type") in ("footstep", "jump", "land_hard", "land_soft", "gunshot", "reload")
                                and snd.get("direction") in ("left", "right")):
                            bd = snd.get("distance_band")
                            if bd == "near" or (no_ally_all and bd == "mid"):
                                turn_rad = 0.95 if snd["direction"] == "left" else -0.95
                                self.sound_look = (o["match_tick"] + 24, angle(m["yaw"] + turn_rad))
                                break
        self.prev_hp = m["hp"]
        slot = 0 if m["weapons"][0] is not None else 1
        gun = m["weapons"][slot]
        action = {"weapon_slot": slot}
        if gun:
            self.magazine[gun["id"]] = max(self.magazine.get(gun["id"], 0), gun["ammo"])
        if gun and gun["ammo"] == 0 and gun["reserve"]:
            action["reload"] = True
        elif (gun and gun["reserve"] and not gun.get("reload_until")
              and not o["visible"]
              and o["match_tick"] - self.last_enemy_tick > 40
              and gun["ammo"] < 0.4 * self.magazine.get(gun["id"], 0)):
            action["reload"] = True
        bomb = o["bomb"]
        defending = o["side"] == "defend"
        if defending:
            site = self.choose_defend_site(o, pos)
        else:
            site = self.choose_attack_site(o, pos)
        goal = list(site["center"])
        anchor, anchor_radius = list(site["center"]), 2.0
        planted = bomb["state"] == "planted"
        if defending and not planted and self.v15_on(o, "ct_holds", "ct_hold_maps"):
            holds = [h for h in (CT_HOLDS.get(o.get("map_id", ""), {}).get(site.get("id")) or [])
                     if abs(h[2] - site["center"][2]) <= 1.35]
            if holds:
                hs = holds[o["seat"] % len(holds)]
                goal = [hs[0], hs[1], hs[2]]
                anchor, anchor_radius = list(goal), 1.8
        if planted:
            if defending and (self.v15_on(o, "beep_retake", "reflex_maps") or self.v15_on(o, "audio_sense", "audio_maps")) and self.sites:
                near_s = min(self.sites, key=lambda s: distance(pos, s["center"]))
                d_near = distance(pos, near_s["center"])
                for snd in (o.get("sounds") or []):
                    if snd.get("type") in ("bomb_beep", "bomb_beep_fast"):
                        bd = snd.get("distance_band")
                        if bd in ("near", "mid") and d_near < 30.0:
                            self.audio_bomb_site = near_s["id"]
                        elif bd == "far" and d_near < 18.5 and len(self.sites) >= 2:
                            self.retake_searched.add(near_s["id"])
                            other_s = next((s for s in self.sites if s is not near_s), near_s)
                            self.audio_bomb_site = other_s["id"]
            planted_site = next((s for s in self.sites
                                 if s.get("id") == (bomb.get("site") or self.audio_bomb_site)), None)
            if planted_site is not None:
                goal = list(planted_site["center"])
            elif defending:
                goal = list(self.retake_site(o, pos)["center"])
        if planted and bomb.get("position"):
            goal = list(bomb["position"])
        if o["side"] == "attack" and bomb["state"] == "world" and bomb.get("position"):
            goal = list(bomb["position"])
            if distance(pos, goal) < 1.2:
                return interact(action, use="pickup", pickup_id=bomb["id"])
            if (self.v14_on(o, "unpeek") and o["visible"] and distance(pos, goal) < 14.0
                    and all(math.hypot(e["x"] - pos[0], e["y"] - pos[1]) > 38.0 for e in o["visible"])
                    and (bool(gun and gun.get("reload_until"))
                         or (self.contact_start_tick is not None and o["match_tick"] - self.contact_start_tick > 90))):
                return self.move(o, goal, action)
        if defending and planted:
            fuse_end = bomb.get("fuse_end_tick")
            need = (300 if m["has_kit"] else 600) + distance(pos, goal) / 5.0 * 60
            if fuse_end is not None and fuse_end - o["match_tick"] < need:
                if o["visible"] and not m["blind_ticks"]:
                    return self.combat(o, action, gun)
                self.aim_prior(o, [pos], action)
                return action
            if bomb.get("position"):
                gap = distance(pos, goal)
                self.near_bomb_ticks = self.near_bomb_ticks + 1 if gap < 2.0 else 0
                if gap < 1.0 or self.near_bomb_ticks > 20:
                    return interact(action, use="defuse")
        radius = site["radius"] * 0.5
        at_site = distance(pos, site["center"]) < radius
        if m["carrying_bomb"] and at_site:
            if self.v15_on(o, "corner_sweep", "sweep_maps"):
                if o["visible"] and not m["blind_ticks"]:
                    stick = (o.get("phase_remaining_ticks", 9999) <= 270
                             or (bomb.get("plant_progress", 0) >= 135 and m["hp"] >= 60
                                 and min(math.hypot(e["x"] - pos[0], e["y"] - pos[1]) for e in o["visible"]) > 18.0))
                    if not stick:
                        return self.combat(o, action, gun)
                elif not self.sweep_aim(o, pos, action):
                    action.update(yaw_rate=0.85 if o["seat"] % 2 == 0 else -0.85,
                                  pitch_rate=clip(-m["pitch"] / 0.1))
            return interact(action, use="plant")
        if o["visible"] and not m["blind_ticks"]:
            dmc = FEATURES.get("dust2_mid_cross")
            mid_xlim = 143.5 if dmc == "slit2" else 132.0
            mid_dlim = 16.5 if dmc == "slit2" else 32.0
            skip_mid_snipe = (
                bool(dmc)
                and o.get("map_id") == "dust2-cs2-v54"
                and 150.5 <= pos[0] <= 162.5 and 86.8 <= pos[1] <= 92.8 and pos[2] < 19.0
                and math.hypot(goal[0] - pos[0], goal[1] - pos[1]) > 5.0
                and all(e["x"] < mid_xlim and math.hypot(e["x"] - pos[0], e["y"] - pos[1]) > mid_dlim
                        for e in o["visible"])
            )
            if not skip_mid_snipe:
                return self.combat(o, action, gun)
        if o["side"] == "attack" and planted:
            if self.v14_on(o, "postplant_v14"):
                return self.postplant_act(o, pos, site, bomb, action)
            if distance(pos, goal) < 8:
                hold = dict(action, walk=True)
                if not self.aim_prior(o, [pos], hold):
                    hold["yaw_rate"] = 0.15
                return hold
        if not planted:
            picked = self.weapon_pickup(o, pos, action)
            if picked is not None:
                return picked
            if o["match_tick"] < self.turn_away[0]:
                return dict(action, move_forward=0.0, move_right=0.0,
                            yaw_rate=clip(angle(self.turn_away[1] - m["yaw"]) / 0.15))
            if self.top_smokes_enabled(o):
                thrown_ts = self.top_smoke_lineup(o, pos, site, action)
                if thrown_ts is not None:
                    return thrown_ts
            if self.choke_enabled(o):
                for kind in FEATURES.get("choke_kinds", ("smokegrenade", "flashbang")):
                    thrown = self.utility_lineup(o, pos, site, action, kind)
                    if thrown is not None:
                        return thrown
        stagger = (o["seat"] % 5) * int(FEATURES.get("stagger_ticks", 90))
        if defending and FEATURES.get("ct_stagger_cap") is not None:
            stagger = min(stagger, int(FEATURES["ct_stagger_cap"]))
        if (defending and FEATURES.get("ct_stagger_dm") is not None
                and o.get("map_id") in ("dust2-cs2-v54", "mirage-cs2-v54")):
            stagger = min(stagger, int(FEATURES["ct_stagger_dm"]))
        if (FEATURES.get("dust2_mid_cross") is True and o.get("map_id") == "dust2-cs2-v54"
                and defending and site.get("id") == "B"):
            stagger = 0
        if self.v15_on(o, "carrier_pace") and o["side"] == "attack" and m["carrying_bomb"]:
            stagger = max(stagger, 270)
        if o["round_tick"] < 360 + stagger:
            self.aim_prior(o, [pos], action)
            return action
        if (not planted and not m["carrying_bomb"]
                and not (o["side"] == "attack" and bomb["state"] == "world")
                and math.dist(pos[:2], anchor[:2]) < anchor_radius
                and abs(pos[2] - anchor[2]) < 2.0):
            self.hold(o, pos, action)
            return action
        return self.move(o, goal, action)

    def top_smoke_lineup(self, o, pos, site, action):
        m, tick = o["me"], o["match_tick"]
        st = self.util_state.setdefault("top_smoke", {"lineup": None, "since": 0, "done": False})
        if (st["done"] or "smokegrenade" not in (m.get("throwable_kinds") or [])
                or (o["side"] == "attack" and m["carrying_bomb"])):
            return None
        live_s = (o["round_tick"] - 360) / 60.0
        if st["lineup"] is None or (st["since"] == 0 and st["lineup"]["site"] != site.get("id")):
            options = [l for l in TOP_SMOKES.get(o.get("map_id", ""), [])
                       if l["side"] == o["side"] and l["site"] == site.get("id")]
            if not options:
                st["done"] = True
                return None
            st["lineup"], st["since"] = max(options, key=lambda l: l["count"]), 0
        lu = st["lineup"]
        t_pad = float(FEATURES.get("smoke_t_pad", 0.0))
        if live_s > lu["t_until"] + t_pad:
            st["done"] = True
            return None
        if st["since"] == 0 and live_s < lu["t_from"]:
            return None
        gap = math.dist(pos[:2], lu["stand"][:2])
        if st["since"] == 0:
            # Only throw when on-way (<=18m) and not walking backward away from our objective
            if (gap > 18.0 or abs(pos[2] - lu["stand"][2]) > 3.5
                    or math.dist(lu["stand"][:2], site["center"][:2]) > math.dist(pos[:2], site["center"][:2]) + 4.5):
                return None
            st["since"] = tick
        if tick - st["since"] > 6 * 60:
            st["done"] = True
            return None
        if gap > lu.get("tol_xy", 0.48):
            return self.move(o, list(lu["stand"]), action)
        dyaw = angle(lu["yaw"] - m["yaw"])
        dpitch = lu["pitch"] - m["pitch"]
        vx, vy = m["vx"], m["vy"]
        spd = math.hypot(vx, vy)
        mf = mr = 0.0
        if not FEATURES.get("smoke_fix") and spd > 0.25:
            rel = math.atan2(-vy, vx) - m["yaw"]
            ahead, right = spd * math.cos(rel), -spd * math.sin(rel)
            mf = -clip(ahead / 0.8) if abs(ahead) > 0.15 else 0.0
            mr = -clip(right / 0.8) if abs(right) > 0.15 else 0.0
        out = dict(action, move_forward=mf, move_right=mr, crouch=False,
                   yaw_rate=clip(dyaw / 0.15), pitch_rate=clip(dpitch / 0.1))
        if (abs(dyaw) < 0.008 and abs(dpitch) < 0.008
                and spd < 0.12 and m["grounded"]
                and m.get("throw_ready", 0) <= tick):
            out["throw"] = "smokegrenade"
            st["done"] = True
        self.anchor, self.anchor_tick = pos, tick
        return out

    def utility_lineup(self, o, pos, site, action, kind):
        m, tick = o["me"], o["match_tick"]
        st = self.util_state.setdefault(kind, {"lineup": None, "since": 0, "done": False})
        if (st["done"] or kind not in (m.get("throwable_kinds") or [])
                or (o["side"] == "attack" and m["carrying_bomb"])):
            return None
        live_s = (o["round_tick"] - 360) / 60
        if st["lineup"] is None or (st["since"] == 0 and st["lineup"]["site"] != site.get("id")):
            options = [l for l in CHOKES.get(o.get("map_id", ""), [])
                       if l["kind"] == kind and l["side"] == o["side"]
                       and l["site"] == site.get("id") and l["site_dist"] <= 30]
            if not options:
                st["done"] = True
                return None
            st["lineup"], st["since"] = max(options, key=lambda l: l["count"]), 0
        lu = st["lineup"]
        if live_s > lu["t_until"]:
            st["done"] = True
            return None
        if st["since"] == 0 and live_s < lu["t_from"]:
            return None
        gap = math.dist(pos[:2], lu["stand"][:2])
        if st["since"] == 0:
            if gap > 40:
                return None
            st["since"] = tick
        if tick - st["since"] > 15 * 60:
            st["done"] = True
            return None
        if gap > 0.35:
            return self.move(o, list(lu["stand"]), action)
        dyaw = angle(lu["yaw"] - m["yaw"])
        dpitch = lu["pitch"] - m["pitch"]
        out = dict(action, move_forward=0.0, move_right=0.0,
                   yaw_rate=clip(dyaw / 0.15), pitch_rate=clip(dpitch / 0.1))
        if (abs(dyaw) < 0.004 and abs(dpitch) < 0.004
                and math.hypot(m["vx"], m["vy"]) < 0.1 and m["grounded"]
                and m.get("throw_ready", 0) <= tick):
            out["throw"] = kind
            st["done"] = True
            if kind == "flashbang":
                self.turn_away = (tick + 100, lu["yaw"] + math.pi)
        self.anchor, self.anchor_tick = pos, tick
        return out

    def hold(self, o, pos, action):
        if o["side"] == "defend" and self.v15_on(o, "ct_holds", "ct_hold_maps"):
            jig = 0.45 if ((o["match_tick"] // 45 + o["seat"]) % 2 == 0) else -0.45
            action.update(walk=True, move_forward=0.0, move_right=jig)
        if not self.aim_prior(o, [pos], action, stationary=True):
            m = o["me"]
            enemy_side = "attack" if o["side"] == "defend" else "defend"
            pads = (self.spawn_pads or {}).get(enemy_side) or []
            if pads:
                tx = sum(p[0] for p in pads) / len(pads)
                ty = sum(p[1] for p in pads) / len(pads)
                yaw = math.atan2(-(ty - pos[1]), tx - pos[0])
                action.update(yaw_rate=clip(angle(yaw - m["yaw"]) / 0.15),
                              pitch_rate=clip(-m["pitch"] / 0.1))
        self.anchor, self.anchor_tick = pos, o["match_tick"]


_player = Player()


def init(context):
    global _player
    gc.disable()
    _player = Player()


def act(observation):
    try:
        action = _player.act(observation)
    except Exception:
        action = {}
    _player.fired_last = bool(action.get("fire"))
    try:
        _player.observe(observation)
    except Exception:
        pass
    return action
