"""FPS v3.1: 先出枪再停车、远距不站桩、拆包按进度继续、分级脱困。

基于官方示例（v2）改造。只使用合法 observation 与文档字段。
v3.1 相对 v3 的修正：
  1. 交火不再因"刹车"屏蔽开火；只要对准就开火，刹车只清移动输入。
  2. 远距离可见敌人不再 return combat（v3 因此整局站桩）；>FIRE_RANGE 交给移动分支。
  3. 拆包/安包按已进行进度继续，不再用倒计时门槛中断自己。
  4. STOP_SPEED 由 0.12 降到 0.09（官方目标规则要求 <= 0.1）。
  5. 一级脱困改为真正侧移（v3 实际仍在向前推）。
"""
import math
import gc
from collections import deque

# --- 可调常量 ---------------------------------------------------------------
FIRE_RANGE = 25.0          # 超过此距离不主动交火，继续走位
CLOSE_RANGE = 6.0          # 贴脸：允许移动射击，角度容差放宽
FIRE_MAX_SPEED = 1.2       # 高于此速度先刹车（只清移动，不影响开火）
STOP_SPEED = 0.09          # 目标交互要求速度 <= 0.1，取 0.09 留余量
YAW_TOL = 0.04             # 远距开火角度容差（弧度）
YAW_TOL_CLOSE = 0.10       # 近距离放宽到约 5.7 度
PITCH_TOL = 0.04
DEFUSE_KIT_S = 5.5         # 有拆弹器：5 s + 余量
DEFUSE_NOKIT_S = 10.5      # 无拆弹器：10 s + 余量
SAVE_CASH = 2000           # 低于此金额且处于败补档位则不买枪
STUCK_SIDE = 15            # 阶段 1：侧移
STUCK_REPLAN = 40          # 阶段 2：重规划 + 约 34 度转向
STUCK_JUMP = 90            # 阶段 3：跳跃 + 约 90 度转向
SIDE_MOVE = 0.8            # 阶段 1 的侧移量


def clip(value):
    return max(-1.0, min(1.0, value))


def distance(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def angle(value):
    return (value + math.pi) % (2 * math.pi) - math.pi


class Player:
    def __init__(self):
        self.nodes, self.edges, self.sites = {}, {}, []
        self.pending_map = None
        self.path, self.goal = [], None
        self.round = None
        self.last_position, self.stuck = None, 0
        self.escape_until, self.escape_yaw, self.escape_mode = 0, 0.0, 0
        self.escape_dir = 1
        self.escapes = 0

    # --- 地图与寻路（沿用官方示例） ---------------------------------------
    def load_map(self, row):
        self.sites = row["sites"]
        self.nodes = {n["id"]: n["position"] for n in row["nav"]["nodes"]}
        self.edges = {key: [] for key in self.nodes}
        for edge in row["nav"]["edges"]:
            if edge["kind"] != "ladder":
                self.edges[edge["from"]].append(edge["to"])
                if edge["kind"] == "walk":
                    self.edges[edge["to"]].append(edge["from"])

    def route(self, start, goal):
        if not self.nodes:
            return [goal]
        first = min(self.nodes, key=lambda k: distance(start, self.nodes[k]))
        last = min(self.nodes, key=lambda k: distance(goal, self.nodes[k]))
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

    # --- 经济 --------------------------------------------------------------
    def buy(self, o):
        m = o["me"]
        cash = m["cash"]
        # 防守先补拆弹器：5 秒与 10 秒差一整个回合。
        if o["side"] == "defend" and not m["has_kit"] and cash >= 400:
            return {"buy": "defusekit"}
        # loss_level 是己队败补档位（不是"上一回合一定输"）；档位 > 0 且钱少时存钱。
        if cash < SAVE_CASH and o.get("loss_level", 0) > 0:
            return {}
        rifle = "ak47" if o["side"] == "attack" else "m4a1"
        price = 2700 if o["side"] == "attack" else 2900
        if m["weapons"][0] is None and cash >= price:
            return {"buy": rifle}
        if m["armor"] < 50 and cash >= 650:
            return {"buy": "armor"}
        if not m.get("helmet") and cash >= 1000:
            return {"buy": "helmet"}
        return {}

    # --- 交火 --------------------------------------------------------------
    def combat(self, o, action, gun):
        m = o["me"]
        enemy = min(o["visible"], key=lambda e:
                    (e["x"] - m["x"]) ** 2 + (e["y"] - m["y"]) ** 2)
        dx, dy = enemy["x"] - m["x"], enemy["y"] - m["y"]
        dist = math.hypot(dx, dy)
        heights = {"head": 1.64, "chest": 1.18, "abdomen": 0.88}
        part = next((p for p in ("chest", "head", "abdomen")
                     if p in enemy["parts"]), "chest")
        height = heights[part] * (0.6 if enemy["crouch"] else 1.0)
        eye = 0.95 if m["crouch"] else 1.62
        dz = enemy["z"] + height - m["z"] - eye
        punch = gun.get("aim_punch", {}) if gun else {}
        yaw = angle(math.atan2(-dy, dx) - m["yaw"] - 2 * punch.get("yaw", 0.0))
        pitch = math.atan2(dz, max(0.1, math.hypot(dx, dy)))
        pitch -= m["pitch"] + 2 * punch.get("pitch", 0.0)
        speed = math.hypot(m.get("vx", 0.0), m.get("vy", 0.0))
        close = dist <= CLOSE_RANGE
        # 刹车只清移动输入，**不屏蔽开火**：先出枪，再谈站定。
        braking = (not close) and speed > FIRE_MAX_SPEED
        tol = YAW_TOL_CLOSE if close else YAW_TOL
        ready = bool(gun and gun["ammo"] and not gun["reload_until"])
        trigger = (action["weapon_slot"] == 0
                   or (o["match_tick"] // 3) % 4 == 0)
        fire = (ready and trigger and not m["blind_ticks"]
                and abs(yaw) < tol and abs(pitch) < PITCH_TOL)
        action.update(yaw_rate=clip(yaw / 0.15),
                      pitch_rate=clip(pitch / 0.1),
                      fire=fire)
        if braking:
            action["move_forward"] = 0.0
            action["move_right"] = 0.0
        return action

    # --- 移动与分级脱困 ----------------------------------------------------
    def move(self, o, goal, action):
        m = o["me"]
        pos = [m["x"], m["y"], m["z"]]
        tick = o["match_tick"]

        if tick < self.escape_until:
            yaw = angle(self.escape_yaw - m["yaw"])
            if self.escape_mode == 1:
                # 阶段 1：贴着障碍侧移，不再向前顶。
                return dict(action,
                            move_forward=0.0,
                            move_right=SIDE_MOVE * self.escape_dir,
                            yaw_rate=clip(yaw / 0.15),
                            pitch_rate=clip(-m["pitch"] / 0.1))
            forward = 0.7 if self.escape_mode == 2 else 0.9
            return dict(action,
                        move_forward=forward * math.cos(yaw),
                        move_right=-0.9 * math.sin(yaw),
                        yaw_rate=clip(yaw / 0.15),
                        pitch_rate=clip(-m["pitch"] / 0.1),
                        jump=bool(self.escape_mode == 3
                                  and m["grounded"] and tick % 24 == 0))

        if self.goal != goal or not self.path:
            self.path, self.goal = self.route(pos, goal), list(goal)
        # 导航采样点可能高于斜坡上的实际脚下高度。
        while (len(self.path) > 1
               and math.dist(pos[:2], self.path[0][:2]) < 1.0
               and abs(pos[2] - self.path[0][2]) < 2.0):
            self.path.pop(0)
        point = self.path[0]
        dx, dy = point[0] - pos[0], point[1] - pos[1]
        yaw = angle(math.atan2(-dy, dx) - m["yaw"])

        moved = (self.last_position is None
                 or distance(pos, self.last_position) > 0.02)
        self.stuck = 0 if moved else self.stuck + 1
        self.last_position = pos

        if self.stuck >= STUCK_JUMP:
            self.escapes += 1
            self.stuck = STUCK_SIDE
            self.path = []
            self.escape_mode = 3
            self.escape_dir = 1 if self.escapes % 2 else -1
            self.escape_yaw = m["yaw"] + self.escape_dir * 1.57
            self.escape_until = tick + 20
        elif self.stuck >= STUCK_REPLAN:
            self.path = []
            self.escape_mode = 2
            self.escape_dir = 1 if o["seat"] % 2 == 0 else -1
            self.escape_yaw = m["yaw"] + self.escape_dir * 0.6
            self.escape_until = tick + 12
        elif self.stuck >= STUCK_SIDE:
            self.escape_mode = 1
            self.escape_dir = 1 if o["seat"] % 2 == 0 else -1
            self.escape_yaw = m["yaw"]
            self.escape_until = tick + 10

        if tick < self.escape_until:
            yaw = angle(self.escape_yaw - m["yaw"])
            if self.escape_mode == 1:
                action.update(move_forward=0.0,
                              move_right=SIDE_MOVE * self.escape_dir,
                              yaw_rate=clip(yaw / 0.15))
            else:
                forward = 0.7 if self.escape_mode == 2 else 0.9
                action.update(move_forward=forward * math.cos(yaw),
                              move_right=-0.9 * math.sin(yaw),
                              yaw_rate=clip(yaw / 0.15),
                              jump=bool(self.escape_mode == 3
                                        and m["grounded"] and tick % 24 == 0))
            action["pitch_rate"] = clip(-m["pitch"] / 0.1)
            return action

        action.update(move_forward=0.75 * math.cos(yaw),
                      move_right=-0.75 * math.sin(yaw),
                      yaw_rate=clip(yaw / 0.15),
                      walk=False)
        # 行进时保持水平视线；上坡点由跳跃处理。
        action["pitch_rate"] = clip(-m["pitch"] / 0.1)
        if point[2] - pos[2] > 0.45 and math.hypot(dx, dy) < 1.8:
            action["jump"] = bool(m["grounded"] and tick % 24 == 0)
        return action

    def brake(self, action):
        """目标交互要求速度 <= 0.1 m/s；先清空移动输入。"""
        action["move_forward"] = 0.0
        action["move_right"] = 0.0
        return action

    def nearest_enemy(self, o):
        m = o["me"]
        if not o["visible"] or m["blind_ticks"]:
            return None, None
        enemy = min(o["visible"], key=lambda e:
                    (e["x"] - m["x"]) ** 2 + (e["y"] - m["y"]) ** 2)
        return enemy, math.hypot(enemy["x"] - m["x"], enemy["y"] - m["y"])

    # --- 主决策 ------------------------------------------------------------
    def act(self, o):
        if "map" in o:
            self.pending_map = o["map"]
        # 首帧很大：把建图推迟到直播阶段，分开计预算。
        if self.pending_map is not None and ("map" not in o or o["phase"] == "live"):
            self.load_map(self.pending_map)
            self.pending_map = None
        if self.round != o["round_index"]:
            self.round = o["round_index"]
            self.path, self.goal = [], None
            self.last_position, self.stuck = None, 0
            self.escape_until, self.escapes, self.escape_mode = 0, 0, 0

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
        speed = math.hypot(m.get("vx", 0.0), m.get("vy", 0.0))
        bomb = o["bomb"]
        planted = bomb["state"] == "planted"
        bomb_pos = bomb.get("position")

        # 按席位奇偶分点，避免全队挤同一个包点；已安包则回包点。
        index = (o["seat"] % 2) if len(self.sites) > 1 else 0
        site = self.sites[index % len(self.sites)]
        goal = list(site["center"])
        if planted and bomb_pos:
            goal = list(bomb_pos)
        elif o["side"] == "attack" and bomb["state"] == "world" and bomb_pos:
            goal = list(bomb_pos)

        # 捡包：先停住再交互。
        if (o["side"] == "attack" and bomb["state"] == "world"
                and bomb_pos and distance(pos, goal) < 1.2):
            if speed > STOP_SPEED:
                return self.brake(action)
            return dict(action, use="pickup", pickup_id=bomb["id"])

        # 防守拆包：已在拆就继续，不重新计时；否则按剩余引信决定是否起手。
        if (o["side"] == "defend" and planted and bomb_pos
                and distance(pos, goal) < 2.0):
            progress = bomb.get("defuse_progress") or 0.0
            if progress > 0:
                return dict(action, use="defuse")
            if speed > STOP_SPEED:
                return self.brake(action)
            need = DEFUSE_KIT_S if m["has_kit"] else DEFUSE_NOKIT_S
            fuse = bomb.get("fuse_end_tick")
            remain = None
            if isinstance(fuse, (int, float)):
                remain = (fuse - o["match_tick"]) / 60.0
            if remain is None or remain >= need:
                return dict(action, use="defuse")
            # 时间不够：蹲守，不空拆。
            return dict(action, move_forward=0.0, move_right=0.0, crouch=True)

        # 安包：已在安就继续；否则先停住再安。
        at_site = distance(pos, site["center"]) < site["radius"] * 0.5
        if m["carrying_bomb"] and at_site:
            if (bomb.get("plant_progress") or 0.0) > 0:
                return dict(action, use="plant")
            if speed > STOP_SPEED:
                return self.brake(action)
            return dict(action, use="plant")

        # 交火只在有效射程内接管决策；远处可见敌人不能把角色钉住。
        enemy, enemy_dist = self.nearest_enemy(o)
        if enemy is not None and enemy_dist <= FIRE_RANGE:
            return self.combat(o, action, gun)

        if o["side"] == "attack" and planted and distance(pos, goal) < 8:
            return dict(action, yaw_rate=0.15, walk=True,
                        pitch_rate=clip(-m["pitch"] / 0.1))

        # 给队友让出出生点通道。
        if o["round_tick"] < 360 + (o["seat"] % 5) * 90:
            return action
        return self.move(o, goal, action)


_player = Player()


def init(context):
    global _player
    # 观察与策略里都是无环容器，引用计数即可释放，不必反复扫描大地图。
    gc.disable()
    _player = Player()


def act(observation):
    return _player.act(observation)
