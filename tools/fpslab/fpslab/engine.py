"""Independent 2.5D prototype. Timing mirrors published FPS rules; physics does not."""
import copy
import math
import random
from dataclasses import dataclass

from .actions import validate
from .maps import Map
from .inventory import Inventory
from .utilities import Utilities
from .audio import Audio

from .combat import (CATALOG, PUBLIC_CATALOG, SUPPORTED_WEAPONS, clock_ticks,
                     velocity, body_parts, armor_damage, swept_body_collision, reload_commit_ticks)

RULES_VERSION = 'fpslab-approx-0.3'


def angle(x): return (x+math.pi) % (2*math.pi)-math.pi


@dataclass
class Config:
    map: str = 'arena'
    seed: int = 42
    preset: str = 'quick'
    win_target: int = 3
    buy_seconds: float = 1.0
    live_seconds: float = 35.0
    post_seconds: float = .7
    plant_seconds: float = 1.0
    fuse_seconds: float = 12.0
    kit_seconds: float = 2.0
    no_kit_seconds: float = 4.0
    acceleration: float = 10.0
    deceleration: float = 16.0
    view_range: float = 65.0
    fov_degrees: float = 120.0
    spread_scale: float = 1.0
    entity_radius: float = .30
    switch_seconds: float = .2
    sound_model: str = 'spatial'  # Local categorical propagation, not an AGX audio calibration.

    @classmethod
    def from_dict(cls, data=None):
        data = dict(data or {})
        if data.get('preset') == 'standard':
            base = dict(preset='standard', win_target=13, buy_seconds=6.0, live_seconds=115.0,
                        post_seconds=5.0, plant_seconds=3.0, fuse_seconds=40.0, kit_seconds=5.0, no_kit_seconds=10.0)
            base.update(data); data=base
        unknown = set(data)-set(cls.__dataclass_fields__)
        if unknown: raise ValueError('Unknown config: '+', '.join(sorted(unknown)))
        cfg=cls(**data)
        if cfg.sound_model not in ('disabled','coarse','spatial'):raise ValueError('Invalid sound_model')
        if cfg.preset not in ('quick','standard'): raise ValueError('Invalid preset')
        if type(cfg.seed) is not int or not 0 <= cfg.seed < 2**32: raise ValueError('Invalid seed')
        if type(cfg.win_target) is not int or not 2 <= cfg.win_target <= 13: raise ValueError('Invalid win target')
        for key in ['buy_seconds','live_seconds','post_seconds','plant_seconds','fuse_seconds','kit_seconds','no_kit_seconds','acceleration','deceleration','view_range','fov_degrees','spread_scale','entity_radius','switch_seconds']:
            v=getattr(cfg,key)
            if type(v) not in (int,float) or not math.isfinite(v) or v <= 0 or v > 360:
                raise ValueError('Invalid '+key)
        return cfg


class World:
    physics_hz = 60
    action_hz = 20

    def __init__(self, cfg=None, map_data=None):
        self.cfg=cfg if isinstance(cfg,Config) else Config.from_dict(cfg)
        self.map=map_data or Map(self.cfg.map)
        self.rng=random.Random(self.cfg.seed)
        self.tick=0; self.round=0; self.round_tick=0; self.wins=[0,0]
        self.attack_team=0; self.phase='buy'; self.finished=False; self.winner=None
        self.events=[]; self.event_serial=0; self.round_history=[]; self.phase_end=0
        self.loss_level=[1,1]; self.last_actions=[validate({}) for _ in range(10)]
        self.players=[{'seat':i,'team':i//5,'cash':800,'armor':0,'helmet':False,
                       'weapons':[None,None,None],'has_kit':False,'alive':True,
                       'kills':0,'deaths':0,'assists':0,'damage':0.0,'faults':0,
                       'receipts':[],'shots':0,'hits':0} for i in range(10)]
        self.audio=[]; self.sound_serial=0
        self.inventory=Inventory(self);self.utilities=Utilities(self);self.audio_bus=Audio(self)
        self.reset_round(first=True)

    def emit(self, event_type, **fields):
        row=dict(type=event_type,event_id='local:%d:%d'%(self.cfg.seed,self.event_serial),
                 match_tick=self.tick, round_index=self.round, **fields)
        self.event_serial+=1; self.events.append(row)
        return row

    def gun(self, name):
        c=CATALOG[name]
        return dict(id=name,ammo=c['magazine'],reserve=c['reserve'],shot_ready=0,reload_until=None,
                    recoil_pitch=0.0,recoil_yaw=0.0,shots=0,last_shot=None,
                    aim_punch={'yaw':0.0,'pitch':0.0},trigger_pressed=False,reload_state=None)

    def reset_round(self, first=False):
        self.audio=[];self.audio_bus.reset();self.utilities.reset()
        self.round_tick=0; self.round_start_tick=self.tick; self.phase='buy'
        half=self.cfg.win_target-1
        swap=self.round == half and not first
        if swap:
            self.attack_team=1-self.attack_team; self.loss_level=[1,1]
            self.emit('side_swap',attack_team=self.attack_team)
        self.phase_end=self.tick+round(self.cfg.buy_seconds*60)
        self.live_end=self.phase_end+round(self.cfg.live_seconds*60)
        carrier=self.attack_team*5+self.round%5
        self.bomb={'id':'r%d:bomb'%self.round,'state':'held','carrier':carrier,'position':None,
                   'site':None,'fuse_end_tick':None,'planter':None,'plant_progress':0,
                   'defuser':None,'defuse_progress':0,'defuse_duration':None}
        for p in self.players:
            side='attack' if p['team']==self.attack_team else 'defend'
            pad=self.map.spawns[side][p['seat']%5]
            position=self.map.point(self.map.nearest(pad['position']))
            p['inventory_reset']=first or swap or not p['alive']
            if first or swap or not p['alive']:
                p['weapons']=[None,self.gun('pistol' if side=='attack' else 'usp'),self.gun('knife')]
                p['armor']=0; p['helmet']=False; p['has_kit']=False
            else:
                for g in p['weapons']:
                    if g: g.update(ammo=CATALOG[g['id']]['magazine'],reserve=CATALOG[g['id']]['reserve'],trigger_pressed=False,reload_state=None,shot_ready=0,reload_until=None,shots=0,
                                   aim_punch={'yaw':0.0,'pitch':0.0})
            if swap:p['cash']=800
            p.update(x=position[0],y=position[1],z=position[2],yaw=pad['yaw'],pitch=0.0,
                     vx=0.0,vy=0.0,vz=0.0,hp=100.0,alive=True,grounded=True,crouch=False,
                     active_slot=1,blind_ticks=0,blind_until=0,switch_until=0,receipts=[],damaged_by={},
                     carrying_bomb=p['seat']==carrier,side=side,last_footstep=-1000)
        self.inventory.reset_round()
        self.emit('round_start',attack_team=self.attack_team,defend_team=1-self.attack_team,
                  buy_freeze_end_tick=self.phase_end,live_end_tick=self.live_end,
                  preset=self.cfg.preset)

    def eye(self,p):return [p['x'],p['y'],p['z']+(.95 if p['crouch'] else 1.62)]

    def visible_parts(self,viewer,target):
        if not viewer['alive'] or not target['alive'] or viewer['blind_ticks']>0:return []
        origin=self.eye(viewer);dx=target['x']-origin[0];dy=target['y']-origin[1]
        dist=math.hypot(dx,dy)
        if dist>self.cfg.view_range:return []
        if abs(angle(math.atan2(-dy,dx)-viewer['yaw']))>math.radians(self.cfg.fov_degrees/2):return []
        return [name for name,z,r in body_parts(target)
                if abs(math.atan2(z-origin[2],max(.001,dist))-viewer['pitch'])<math.radians(self.cfg.fov_degrees/2)
                and self.map.sight(origin,[target['x'],target['y'],z])
                and not self.utilities.smoke_blocks(origin,[target['x'],target['y'],z])]

    def can_see(self,viewer,target):return bool(self.visible_parts(viewer,target))

    def position_visible(self,p,pos):
        if not p['alive'] or p['blind_ticks']>0:return False
        eye=self.eye(p);target=[pos[0],pos[1],pos[2]+.1];dx=pos[0]-p['x'];dy=pos[1]-p['y']
        return (math.hypot(dx,dy)<self.cfg.view_range and
            abs(angle(math.atan2(-dy,dx)-p['yaw']))<=math.radians(self.cfg.fov_degrees/2)
            and self.map.sight(eye,target) and not self.utilities.smoke_blocks(eye,target))

    def emit_sound(self,kind,position,source=None):self.audio_bus.emit(kind,position,source)

    def sounds_for(self,p):return self.audio_bus.observe(p)

    def observe(self, seat, first=False):
        p=self.players[seat]
        me={k:copy.deepcopy(p[k]) for k in ['seat','x','y','z','yaw','pitch','vx','vy','vz','hp','armor','helmet',
                'cash','alive','grounded','crouch','active_slot','weapons','blind_ticks','switch_until','carrying_bomb','has_kit']}
        gun=me['weapons'][me['active_slot']]
        me.update(ammo=gun['ammo'] if gun else 0,reload=max(0,((gun or {}).get('reload_until') or self.tick)-self.tick)/60,
                  recoil=0.0,stamina=100.0,lean_offset=0.0,ads_progress=0.0,sprinting=False,
                  slots=self.inventory.slots(p),
                  throwables=[{'id':i,'kind':self.inventory.items[i]['kind']} for i in p['throwables']],
                  pickup_ready_tick=p['pickup_ready_tick'],throw_ready=p['throw_ready'],
                  throwable_kinds=[self.inventory.items[i]['kind'] for i in p['throwables']],
                  weapon_status={'local_throw_state':copy.deepcopy(p['primed'])},
                  walk=False,quiet=False,duck=me['crouch'],zoom_level=0,ladder_id=None,movement_mode='ground',
                  shot_ready=(gun or {}).get('shot_ready',0))
        visible=[]
        for enemy in self.players:
            if enemy['team']!=p['team'] and self.can_see(p,enemy):
                g=enemy['weapons'][enemy['active_slot']]
                visible.append({k:enemy[k] for k in ['seat','team','x','y','z','yaw','pitch','crouch']}
                    | {'lean':0.0,'parts':self.visible_parts(p,enemy),'weapon':g['id'] if g else None})
        bomb={'state':self.bomb['state'] if self.bomb['state']=='planted' or p['team']==self.attack_team else 'unknown',
              'fuse_end_tick':self.bomb['fuse_end_tick']}
        pos=self.bomb['position']
        if self.bomb['carrier'] is not None:
            c=self.players[self.bomb['carrier']];pos=[c['x'],c['y'],c['z']]
        position_visible=pos is not None and self.position_visible(p,pos)
        if p['team']==self.attack_team or position_visible:
            bomb['state']=self.bomb['state']
            bomb.update({k:copy.deepcopy(self.bomb[k]) for k in ['id','carrier','site']})
            bomb['position']=copy.deepcopy(pos)
        if self.bomb['planter']==seat:bomb['plant_progress']=self.bomb['plant_progress']
        if self.bomb['defuser']==seat:
            bomb.update(defuse_progress=self.bomb['defuse_progress'],defuse_duration=self.bomb['defuse_duration'])
        o=dict(rules_version=RULES_VERSION,seat=seat,team=p['team'],side=p['side'],role=0,
               match_tick=self.tick,round_index=self.round,round_tick=self.round_tick,phase=self.phase,
               phase_remaining_ticks=max(0,(self.bomb['fuse_end_tick'] if self.bomb['state']=='planted' else self.live_end if self.phase=='live' else self.phase_end)-self.tick),
               round_wins=self.wins.copy(),alive_by_team=[sum(q['alive'] and q['team']==t for q in self.players) for t in (0,1)],
               attack_team=self.attack_team,period='regulation',overtime_number=0,win_target=self.cfg.win_target,
               buy_deadline_tick=self.round_start_tick+1860,loss_level=self.loss_level[p['team']],
               me=me,visible=visible,teammates=[{'seat':q['seat'],'alive':q['alive'],'cash':q['cash'],
                      'zone':None,'equipment':{'primary':(q['weapons'][0] or {}).get('id')}} for q in self.players if q['team']==p['team'] and q['seat']!=seat],
               sounds=self.sounds_for(p),heard=[],bomb=bomb,world_items=self.inventory.observe_items(p),messages=[],receipts=copy.deepcopy(p['receipts']),
               map_id=self.map.id,static_schema_hash=self.map.hash)
        if first:o['map']=self.map.descriptor
        return o

    def buy(self,p,a):
        if a['buy']!='none':self.inventory.buy(p,a['buy'])

    def step(self, actions):
        if self.finished:return
        if len(actions)!=10:raise ValueError('Ten simultaneous actions required')
        applied=[];self.applying_requests=True
        for p,action in zip(self.players,actions):
            p['receipts']=[]
            try:a=validate(action)
            except (ValueError,TypeError) as exc:
                a=validate({});p['faults']+=1
                self.emit('fault',seat=p['seat'],error=str(exc))
            applied.append(a);self.buy(p,a)
            if a.get('refund_item_id'):self.inventory.refund(p,a['refund_item_id'])
            if a['drop']!='none':self.inventory.drop(p,a['drop'])
            if a['use']=='pickup' or a.get('pickup_id'):self.inventory.pickup(p,a.get('pickup_id'))
            self.utilities.request(p,a)
            if a['ladder']!='none' or a.get('message') or a['signal'] or a['jump'] or a['climb'] or a['fire_secondary'] or a['sprint'] or a['ads'] or a['zoom_level']:
                p['receipts'].append({'action':'unsupported','ok':False,'reason':'not_implemented_in_approximation'})
        self.applying_requests=False
        self.last_actions=applied
        for _ in range(3):
            self.tick+=1;self.round_tick+=1
            for p in self.players:p['blind_ticks']=max(0,p.get('blind_until',0)-self.tick)
            if self.phase=='buy':
                if self.tick>=self.phase_end:self.phase='live'
            elif self.phase=='post':
                if self.tick>=self.phase_end:
                    if max(self.wins)>=self.cfg.win_target or self.round+1>=2*(self.cfg.win_target-1):
                        self.finish_match();break
                    self.round+=1;self.reset_round()
            elif self.phase=='live':self.physics(applied)
            if self.finished:break

    def physics(self, actions):
        dt=1/60
        old_positions={p['seat']:[p['x'],p['y'],p['z']] for p in self.players if p['alive']}
        for p,a in zip(self.players,actions):
            if not p['alive']:continue
            slot=a['weapon_slot']
            if p['weapons'][slot] is not None and p['active_slot']!=slot:
                oldgun=p['weapons'][p['active_slot']]
                if oldgun and oldgun['reload_until']:
                    oldgun['reload_until']=None;oldgun['reload_state']=None;self.emit('reload_cancel',player=p['seat'],reason='switch')
                p['active_slot']=slot;p['switch_until']=self.tick+clock_ticks(self.cfg.switch_seconds)
                self.emit_sound('draw',[p['x'],p['y'],p['z']],p['seat'])
            gun=p['weapons'][p['active_slot']]
            p['crouch']=a['crouch']
            p['yaw']=angle(p['yaw']+a['yaw_rate']*3*dt)
            p['pitch']=max(-1.4,min(1.4,p['pitch']+a['pitch_rate']*2*dt))
            f,r=a['move_forward'],a['move_right']
            if self.interaction_ready(p,a):f=r=0
            norm=max(1.0,math.hypot(f,r));f/=norm;r/=norm
            speed=CATALOG[gun['id']]['speed'] if gun else 5.0
            speed*=.4 if a['crouch'] else .52 if a['walk'] else 1.0
            tx=(f*math.cos(p['yaw'])+r*math.sin(p['yaw']))*speed
            ty=(-f*math.sin(p['yaw'])+r*math.cos(p['yaw']))*speed
            p['vx'],p['vy']=velocity(p['vx'],p['vy'],tx,ty,self.cfg.acceleration,self.cfg.deceleration,dt)
            old=(p['x'],p['y']);new=self.map.move([p['x'],p['y'],p['z']],p['vx']*dt,p['vy']*dt)
            p['x'],p['y'],p['z']=new
            p['vx']=(p['x']-old[0])/dt;p['vy']=(p['y']-old[1])/dt
            if gun:
                punch=gun['aim_punch'];punch['yaw']*=.94;punch['pitch']*=.94
                state=gun['reload_state']
                if state and not state['committed'] and self.tick>=state['commit']:
                    amount=min(CATALOG[gun['id']]['magazine']-gun['ammo'],gun['reserve'])
                    gun['ammo']+=amount;gun['reserve']-=amount;state['committed']=True
                    gun['aim_punch']={'yaw':0.0,'pitch':0.0}
                    self.emit('reload_commit',player=p['seat'],weapon=gun['id'])
                if gun['reload_until'] and self.tick>=gun['reload_until']:
                    gun['reload_until']=None;gun['reload_state']=None
                    self.emit('reload_finish',player=p['seat'],weapon=gun['id'])
                if a['reload'] and self.tick>=p['switch_until'] and not gun['reload_until'] and gun['reserve']>0 and gun['ammo']<CATALOG[gun['id']]['magazine']:
                    self.inventory.mark_used(gun)
                    self.emit_sound('reload',[p['x'],p['y'],p['z']],p['seat'])
                    duration=clock_ticks(CATALOG[gun['id']]['reload'])
                    gun['reload_until']=self.tick+duration
                    # Four weapons use observed commit clocks; others retain an
                    # explicit unvalidated half-time fallback (see combat.py).
                    gun['reload_state']={'commit':self.tick+reload_commit_ticks(gun['id'],duration,gun['ammo']==0),'finish':gun['reload_until'],
                                         'committed':False,'shell':False}
                    self.emit('reload_start',player=p['seat'],weapon=gun['id'],empty=gun['ammo']==0,duration=CATALOG[gun['id']]['reload'])
        # Resolve all proposed moves simultaneously. Stop colliding bodies rather than
        # order-dependent pushes. Radius, posture hull and response remain approximate.
        blocked=set()
        alive=[p for p in self.players if p['alive']]
        for _ in range(len(alive)+1):
            collided=set(blocked)
            for i,p in enumerate(alive):
                for q in alive[i+1:]:
                    proposed_p=old_positions[p['seat']] if p['seat'] in blocked else [p['x'],p['y'],p['z']]
                    proposed_q=old_positions[q['seat']] if q['seat'] in blocked else [q['x'],q['y'],q['z']]
                    if swept_body_collision(old_positions[p['seat']],proposed_p,
                            old_positions[q['seat']],proposed_q,self.cfg.entity_radius):
                        collided.update((p['seat'],q['seat']))
            if collided==blocked:break
            blocked=collided
        for p in alive:
            if p['seat'] in blocked:p['x'],p['y'],p['z']=old_positions[p['seat']];p['vx']=p['vy']=0.0
            a=actions[p['seat']]
            if math.hypot(p['vx'],p['vy'])>1 and not a['walk'] and not a['crouch'] and self.tick-p['last_footstep']>=24:
                self.emit_sound('footstep',[p['x'],p['y'],p['z']],p['seat']);p['last_footstep']=self.tick
        self.utilities.advance()
        pending=list(self.utilities.damage)
        for p,a in zip(self.players,actions):
            if not p['alive']:continue
            gun=p['weapons'][p['active_slot']]
            if not gun:continue
            was_pressed=gun['trigger_pressed'];gun['trigger_pressed']=a['fire']
            if not a['fire'] or a['use'] in ('plant','defuse'):continue
            if gun['id']=='knife' or gun['ammo']<=0 or gun['reload_until'] or self.tick<max(gun['shot_ready'],p['switch_until']):continue
            c=CATALOG[gun['id']]
            if not c['automatic'] and was_pressed:continue
            self.inventory.mark_used(gun)
            gun['ammo']-=1;gun['shots']+=1;gun['last_shot']=self.tick
            gun['shot_ready']=self.tick+clock_ticks(c['interval']);p['shots']+=1
            moving=min(1,math.hypot(p['vx'],p['vy'])/c['speed'])
            base=c.get('crouchingSpread',c['spread']) if p['crouch'] else c['spread']
            spread=(base+(c['moving']-base)*moving)*self.cfg.spread_scale
            shot_yaw=p['yaw']+2*gun['aim_punch']['yaw']+self.rng.gauss(0,spread)
            shot_pitch=p['pitch']+2*gun['aim_punch']['pitch']+self.rng.gauss(0,spread)
            origin=self.eye(p);hit=None;hitpart=None;best=c['range']
            for q in self.players:
                if q['team']==p['team'] or not q['alive']:continue
                dx,dy=q['x']-p['x'],q['y']-p['y'];dist=math.hypot(dx,dy)
                if dist<=.01 or dist>best:continue
                target_yaw=math.atan2(-dy,dx)
                for part,z,radius in body_parts(q):
                    target_pitch=math.atan2(z-origin[2],dist)
                    if (abs(angle(shot_yaw-target_yaw))<=math.atan2(radius,dist)
                        and abs(shot_pitch-target_pitch)<=math.atan2(radius,dist)
                        and self.map.sight(origin,[q['x'],q['y'],z])):
                        hit=q;hitpart=part;best=dist;break
            distance=min(40,c['range']);cp=math.cos(shot_pitch)
            endpoint=[origin[0]+math.cos(shot_yaw)*cp*distance,origin[1]-math.sin(shot_yaw)*cp*distance,origin[2]+math.sin(shot_pitch)*distance]
            if hit:endpoint=[hit['x'],hit['y'],next(z for part,z,r in body_parts(hit) if part==hitpart)]
            self.emit('fire',player=p['seat'],weapon=gun['id'],**{'from':origin,'to':endpoint})
            self.emit_sound('gunfire',origin,p['seat'])
            self.utilities.bullet(origin,endpoint)
            if hit:
                # 12.7m range unit and armor transfer are explicit hypotheses, not an
                # official formula. Damage and armor deltas must be compared externally.
                raw=c['damage']*c['rangeModifier']**(best/12.7)*(c['headMultiplier'] if hitpart=='head' else .75 if hitpart=='abdomen' else 1.0)
                pending.append((p['seat'],hit['seat'],raw,hitpart,gun['id'],'bullet'));p['hits']+=1
            gun['aim_punch']['pitch']+=.003;gun['aim_punch']['yaw']+=self.rng.uniform(-.001,.001)
        # All eligible shots are collected before damage, allowing simultaneous trades.
        last_attackers={}
        for attacker,target,raw,part,weapon,kind in pending:
            p,q=self.players[attacker],self.players[target]
            damage,armor_spent=armor_damage(raw,q['armor'],CATALOG.get(weapon,{}).get('armorRatio',1.),q['helmet'],part)
            amount=min(max(0,q['hp']),damage);q['hp']-=damage;q['armor']=max(0,q['armor']-armor_spent)
            if q['hp']<=0 and target not in last_attackers:last_attackers[target]=(attacker,weapon)
            if p['team']!=q['team']:p['damage']+=amount
            q['damaged_by'][attacker]=q['damaged_by'].get(attacker,0)+amount
            self.emit('hit',player=attacker,target=target,amount=damage,hp_damage=amount,armor_damage=armor_spent,kind=kind,part={'chest':'upper','abdomen':'lower'}.get(part,part))
        for q in self.players:
            if q['alive'] and q['hp']<=0:
                q['alive']=False;q['hp']=0;q['deaths']+=1
                self.inventory.death(q)
                attackers=sorted(q['damaged_by'],key=lambda s:q['damaged_by'][s],reverse=True)
                killer,kill_weapon=last_attackers.get(q['seat'],(None,None))
                if killer==q['seat']:killer=None  # No kill/cash reward for suicide.
                if killer is not None:
                    self.players[killer]['kills']+=1;self.players[killer]['cash']=min(16000,self.players[killer]['cash']+CATALOG.get(kill_weapon,{}).get('killReward',300))
                    for aid in [s for s in attackers if s!=killer]:self.players[aid]['assists']+=1
                self.emit('kill',target=q['seat'],attackers=attackers,killer=killer)
                if q['carrying_bomb']:
                    q['carrying_bomb']=False;self.bomb.update(state='world',carrier=None,position=[q['x'],q['y'],q['z']])
        self.objectives(actions)

    def interaction_ready(self,p,a):
        gun=p['weapons'][p['active_slot']]
        if not (p['alive'] and p['grounded'] and math.hypot(p['vx'],p['vy'])<=.1
            and not a['fire'] and not a['reload'] and a['throw']=='none' and a['throw_state']=='idle' and not p.get('primed')
            and not (gun or {}).get('reload_until') and self.tick>=p['switch_until']):return False
        pos=[p['x'],p['y'],p['z']]
        if a['use']=='plant':
            return p['carrying_bomb'] and p['team']==self.attack_team and any(
                math.dist(pos[:2],s['center'][:2])<s['radius'] and abs(pos[2]-s['center'][2])<.75 for s in self.map.sites)
        if a['use']=='defuse':
            return (self.bomb['state']=='planted' and p['team']!=self.attack_team
                and math.dist(pos,self.bomb['position'])<2.8
                and self.map.sight(self.eye(p),[self.bomb['position'][0],self.bomb['position'][1],self.bomb['position'][2]+.1]))
        return False

    def objectives(self, actions):
        bomb=self.bomb
        if bomb['state']=='planted' and self.tick>=bomb['fuse_end_tick']:
            self.emit_sound('bomb_exploded',bomb['position']);self.emit('bomb_explode',site=bomb['site']);self.end_round(self.attack_team,'bomb_explode');return
        if bomb['state']=='planted':
            remaining=bomb['fuse_end_tick']-self.tick;interval=24 if remaining<600 else 60
            if self.tick%interval==0:self.emit_sound('bomb_beep_fast' if remaining<600 else 'bomb_beep',bomb['position'])
        planter=None;defuser=None
        if bomb['state']=='world':
            for p in self.players:
                if p['alive'] and p['team']==self.attack_team and not (bomb.get('dropper')==p['seat'] and self.tick<bomb.get('pickup_after_tick',0)) and math.dist([p['x'],p['y'],p['z']],bomb['position'])<2.3 and self.map.sight(self.eye(p),[bomb['position'][0],bomb['position'][1],bomb['position'][2]+.1]):
                    p['carrying_bomb']=True;bomb.update(state='held',carrier=p['seat'],position=None)
                    self.emit('pickup',player=p['seat'],kind='bomb');break
        for p,a in zip(self.players,actions):
            gun=p['weapons'][p['active_slot']]
            eligible=self.interaction_ready(p,a)
            if not eligible:continue
            if a['use']=='plant' and p['carrying_bomb'] and p['team']==self.attack_team:
                site=next((s for s in self.map.sites if math.dist([p['x'],p['y']],s['center'][:2])<s['radius'] and abs(p['z']-s['center'][2])<.75),None)
                if site:planter=(p,site)
            if a['use']=='defuse' and bomb['state']=='planted' and p['team']!=self.attack_team and defuser is None:defuser=p
        if planter:
            p,site=planter
            if bomb['planter']!=p['seat']:
                bomb['planter']=p['seat'];bomb['plant_progress']=0
                self.emit('plant_start',player=p['seat'],site=site['id'])
            bomb['plant_progress']+=1
            if bomb['plant_progress']>=round(self.cfg.plant_seconds*60):
                p['carrying_bomb']=False;p['cash']=min(16000,p['cash']+300)
                bomb.update(state='planted',carrier=None,site=site['id'],position=[p['x'],p['y'],p['z']],fuse_end_tick=self.tick+round(self.cfg.fuse_seconds*60))
                self.emit_sound('bomb_planted',bomb['position'],p['seat'])
                self.emit('plant_complete_detail',player=p['seat'],site=site['id'],position=bomb['position'])
        elif bomb['state']!='planted' and bomb['plant_progress']:
            self.emit('plant_cancel',player=bomb['planter']);bomb['planter']=None;bomb['plant_progress']=0
        if defuser is not None:
            p=defuser
            if bomb['defuser']!=p['seat']:
                bomb['defuser']=p['seat'];bomb['defuse_progress']=0
                bomb['defuse_duration']=round((self.cfg.kit_seconds if p['has_kit'] else self.cfg.no_kit_seconds)*60)
                self.emit('defuse_start',player=p['seat'],duration_ticks=bomb['defuse_duration'])
            bomb['defuse_progress']+=1
            if bomb['defuse_progress']>=bomb['defuse_duration']:
                self.emit('defuse_complete_detail',player=p['seat']);p['cash']=min(16000,p['cash']+300)
                self.end_round(1-self.attack_team,'defuse');return
        elif bomb['defuse_progress']:
            self.emit('defuse_cancel',player=bomb['defuser']);bomb['defuser']=None;bomb['defuse_progress']=0
        alive=[sum(p['alive'] and p['team']==t for p in self.players) for t in (0,1)]
        if bomb['state']!='planted':
            if alive[self.attack_team]==0:self.end_round(1-self.attack_team,'elimination')
            elif alive[1-self.attack_team]==0:self.end_round(self.attack_team,'elimination')
            elif self.tick>=self.live_end:self.end_round(1-self.attack_team,'timeout')

    def end_round(self,winner,reason):
        if self.phase!='live':return
        self.wins[winner]+=1
        row=self.emit('round_end',round_winner=winner,reason=reason,round_wins=self.wins.copy())
        self.round_history.append(copy.deepcopy(row))
        loser=1-winner
        for p in self.players:
            reward=(3500 if reason in ('bomb_explode','defuse') else 3250) if p['team']==winner else [1400,1900,2400,2900,3400][self.loss_level[loser]]
            if reason=='timeout' and p['team']==self.attack_team and p['alive']:reward=0
            if reason=='defuse' and p['team']==self.attack_team:reward+=600
            p['cash']=min(16000,p['cash']+reward)
        self.loss_level[winner]=max(0,self.loss_level[winner]-1);self.loss_level[loser]=min(4,self.loss_level[loser]+1)
        self.phase='post';self.phase_end=self.tick+round(self.cfg.post_seconds*60)

    def finish_match(self):
        self.finished=True;self.phase='finished'
        self.winner=None if self.wins[0]==self.wins[1] else int(self.wins[1]>self.wins[0])
        self.emit('match_end',winner=self.winner,round_wins=self.wins.copy())

    def frame(self):
        return dict(match_tick=self.tick,t=self.tick/60,round_index=self.round,round_tick=self.round_tick,
                    phase=self.phase,attack_team=self.attack_team,round_wins=self.wins.copy(),
                    bomb=copy.deepcopy(self.bomb),effects=copy.deepcopy(self.utilities.frame()),
                    world_items=[{'id':i['id'],'kind':i['kind'],'position':i['position']} for i in self.inventory.dropped.values()],players=[{k:copy.deepcopy(p[k]) for k in
                        ['seat','team','x','y','z','yaw','pitch','alive','hp','armor','cash','kills','deaths','assists','damage','faults','carrying_bomb','crouch','active_slot','blind_ticks']}
                        | {'weapon':(p['weapons'][p['active_slot']] or {}).get('id'),'speed':math.hypot(p['vx'],p['vy'])} for p in self.players])
