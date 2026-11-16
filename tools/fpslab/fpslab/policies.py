"""Baselines use only their observation and public, preloaded geometry."""
import math
from .engine import angle, CATALOG

BUILTINS = {
    'utility-demo': {'name':'烟闪流程演示', 'description':'只演示购买、预备、投出和本地效果，不是竞技优化', 'params':{'stop_speed':.25,'aim_tolerance':.045,'max_wait':.35,'pace':.7,'utility_demo':True}},
    'baseline': {'name':'目标基线', 'description':'寻路、安拆包与基础交火', 'params':{'stop_speed':.25,'aim_tolerance':.045,'max_wait':.35,'pace':.8}},
    'cautious': {'name':'稳健候选', 'description':'更低开火速度阈值、更严格瞄准', 'params':{'stop_speed':.10,'aim_tolerance':.03,'max_wait':.5,'pace':.68}},
    'aggressive': {'name':'快速候选', 'description':'更快移动、更短停步等待', 'params':{'stop_speed':.8,'aim_tolerance':.065,'max_wait':.12,'pace':1.0}},
}


class Policy:
    def __init__(self, game_map, name='baseline', params=None):
        self.map=game_map;self.params=dict(BUILTINS[name]['params'],**(params or {}))
        self.round=None;self.path=[];self.goal=None;self.last_replan=-1000;self.fight_start=None

    def act(self,o):
        p=o['me'];tick=o['match_tick']
        if self.round!=o['round_index']:
            self.round=o['round_index'];self.path=[];self.goal=None;self.fight_start=None;self.last_replan=-1000
        if not p['alive']:return {}
        if o['phase']=='buy':
            if self.params.get('utility_demo'):
                kinds=p.get('throwable_kinds',[])
                if 'smokegrenade' not in kinds and p['cash']>=300:return {'buy':'smokegrenade'}
                if 'flashbang' not in kinds and p['cash']>=200:return {'buy':'flashbang'}
            if o['side']=='defend' and not p['has_kit'] and p['cash']>=400:return {'buy':'defusekit'}
            kind='ak47' if o['side']=='attack' else 'm4a1'
            if p['weapons'][0] is None and p['cash']>=CATALOG[kind]['price']:return {'buy':kind}
            if p['armor']<50 and p['cash']>=650:return {'buy':'armor'}
            return {}
        if o['phase']!='live':return {}
        if self.params.get('utility_demo') and tick>=p.get('throw_ready',0) and o['round_tick']>120:
            primed=p.get('weapon_status',{}).get('local_throw_state')
            if primed:
                return {'weapon_slot':p['active_slot'],'throw':primed['kind'],'throw_state':'release' if tick>=primed['ready_tick'] else 'prime'}
            kinds=p.get('throwable_kinds',[])
            if kinds:return {'weapon_slot':p['active_slot'],'throw':kinds[0],'throw_state':'prime'}
        slot=0 if p['weapons'][0] else 1;g=p['weapons'][slot];a={'weapon_slot':slot}
        if g and g['ammo']==0 and g['reserve']:a['reload']=True
        pos=[p['x'],p['y'],p['z']];bomb=o['bomb'];sites=self.map.sites
        site=sites[(o['round_index']+o['seat']%2)%len(sites)]
        if p['carrying_bomb']:site=sites[o['round_index']%len(sites)]
        goal=list(site['center'])
        if bomb['state']=='planted' and bomb.get('position'):
            goal=list(bomb['position'])
            if o['side']=='defend' and math.dist(pos[:2],goal[:2])<2.2:
                return dict(a,use='defuse')
        if bomb['state']=='world' and o['side']=='attack' and bomb.get('position'):goal=list(bomb['position'])
        if p['carrying_bomb'] and math.dist(pos[:2],site['center'][:2])<site['radius']*.65:
            return dict(a,use='plant')
        if o['visible']:
            if self.fight_start is None:self.fight_start=tick
            e=min(o['visible'],key=lambda e:(e['x']-p['x'])**2+(e['y']-p['y'])**2)
            dx,dy=e['x']-p['x'],e['y']-p['y'];dist=math.hypot(dx,dy)
            yaw=angle(math.atan2(-dy,dx)-p['yaw']-2*(g or {}).get('aim_punch',{}).get('yaw',0))
            pitch=math.atan2(e['z']+(.7 if e['crouch'] else 1.18)-p['z']-(.95 if p['crouch'] else 1.62),max(.1,dist))-p['pitch']-2*(g or {}).get('aim_punch',{}).get('pitch',0)
            ready=g and g['ammo']>0 and not g['reload_until'] and tick>=g['shot_ready']
            steady=math.hypot(p['vx'],p['vy'])<=self.params['stop_speed'] or tick-self.fight_start>=self.params['max_wait']*60
            a.update(yaw_rate=max(-1,min(1,yaw/.15)),pitch_rate=max(-1,min(1,pitch/.1)),
                     crouch=True,fire=bool(ready and steady and abs(yaw)<self.params['aim_tolerance'] and abs(pitch)<self.params['aim_tolerance']))
            return a
        self.fight_start=None
        if o['side']=='attack' and bomb['state']=='planted' and math.dist(pos[:2],goal[:2])<9:
            return dict(a,yaw_rate=.25)
        # Defenders hold an approach instead of circling a bombsite forever.
        if o['side']=='defend' and bomb['state']!='planted' and math.dist(pos[:2],goal[:2])<7:
            return dict(a,yaw_rate=.28)
        key=tuple(round(x,1) for x in goal)
        if key!=self.goal or tick-self.last_replan>180 or not self.path:
            self.path=self.map.route(pos,goal);self.goal=key;self.last_replan=tick
        while len(self.path)>1 and math.dist(pos[:2],self.path[0][:2])<.8:self.path.pop(0)
        if not self.path:
            # Unknown gaps are not silently crossed; this limitation remains visible.
            return dict(a,yaw_rate=.3)
        target=self.path[0];dx,dy=target[0]-p['x'],target[1]-p['y']
        yaw=angle(math.atan2(-dy,dx)-p['yaw']);pace=self.params['pace']
        return dict(a,move_forward=pace*math.cos(yaw),move_right=-pace*math.sin(yaw),
                    yaw_rate=max(-1,min(1,yaw/.15)),pitch_rate=max(-1,min(1,-p['pitch']/.1)))
