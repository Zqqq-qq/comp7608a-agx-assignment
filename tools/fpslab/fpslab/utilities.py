"""Independent utility state machine with bounded projectiles and local effects.
Catalog durations/radii are public; trajectories, flashes and smoke holes need calibration.
"""
import json
import math
from .maps import ROOT
from .combat import PUBLIC_CATALOG
from .geometry import add,sub,mul,dot

PROFILE_BYTES=(ROOT/'data/reference/utility-profile.json').read_bytes()
PROFILE=json.loads(PROFILE_BYTES);PHYS=PROFILE['historical_public_parameters'];LOCAL=PROFILE['local_assumptions']
UTILITIES=PUBLIC_CATALOG['utilities']


def segment_distance(p,a,b):
    d=sub(b,a);den=dot(d,d);t=max(0,min(1,dot(sub(p,a),d)/den)) if den else 0
    return math.dist(p,add(a,mul(d,t)))


def chord(a,b,center,radius):
    d=sub(b,a);f=sub(a,center);aa=dot(d,d)
    if aa<1e-12:return (0.,1.) if dot(f,f)<radius*radius else None
    bb=2*dot(f,d);cc=dot(f,f)-radius*radius;disc=bb*bb-4*aa*cc
    if disc<0:return None
    root=math.sqrt(disc);lo=max(0,(-bb-root)/(2*aa));hi=min(1,(-bb+root)/(2*aa))
    return (lo,hi) if lo<hi else None


class Utilities:
    def __init__(self,world):self.world=world;self.serial=0;self.reset()

    def reset(self):self.projectiles=[];self.smokes=[];self.fires=[];self.decoys=[];self.damage=[]

    def request(self,p,a):
        w=self.world;state=a['throw_state'];kind=a['throw']
        if state=='idle' and kind=='none':return
        receipt=lambda ok,reason,**fields:w.inventory.receipt(p,'throw',ok,reason,**fields)
        if not p['alive'] or w.phase!='live':receipt(False,'phase_or_dead');return
        if state=='cancel':p['primed']=None;receipt(True,'cancelled');return
        if state=='idle':receipt(False,'prime_required');return
        gun=p['weapons'][p['active_slot']]
        if (a['weapon_slot']!=p['active_slot'] and p['weapons'][a['weapon_slot']] is not None) or a['fire'] or a['reload'] or (gun or {}).get('reload_until') or w.tick<p['switch_until'] or a['use'] in ('plant','defuse'):
            receipt(False,'conflicting_action');return
        if state=='prime':
            if p['primed']:
                receipt(p['primed']['kind']==kind,'already_primed');return
            iid=next((i for i in p['throwables'] if w.inventory.items[i]['kind']==kind),None)
            if not iid or w.tick<p['throw_ready']:receipt(False,'missing_item_or_cooldown');return
            p['primed']={'item_id':iid,'kind':kind,'ready_tick':w.tick+math.ceil(LOCAL['prime_seconds']*60)}
            receipt(True,'primed',item_id=iid);return
        primed=p['primed']
        if not primed or kind not in ('none',primed['kind']) or w.tick<primed['ready_tick']:
            receipt(False,'not_primed_or_not_ready');return
        if len(self.projectiles)>=PHYS['max_projectiles']:receipt(False,'projectile_capacity');return
        kind=primed['kind'];strength=PHYS['throw_strength'][a['throw_mode']];pitch=p['pitch'];yaw=p['yaw']
        forward=[math.cos(yaw)*math.cos(pitch),-math.sin(yaw)*math.cos(pitch),math.sin(pitch)]
        origin=w.eye(p);muzzle=add(origin,mul(forward,.4))
        # Starting clearance is a query, never a teleport through a nearby wall.
        if w.map.sweep_sphere(origin,muzzle,PHYS['sweep_radius']):receipt(False,'release_obstructed');return
        velocity=[forward[0]*LOCAL['launch_speed']*strength+p['vx'],forward[1]*LOCAL['launch_speed']*strength+p['vy'],forward[2]*LOCAL['launch_speed']*strength+LOCAL['loft_speed']*strength+p['vz']]
        projectile={'id':'local:utility:%d'%self.serial,'kind':kind,'owner':p['seat'],'team':p['team'],
                    'position':list(muzzle),'velocity':velocity,'detonate_tick':w.tick+UTILITIES[kind]['fuse_ticks'],'resting':False}
        self.serial+=1;self.projectiles.append(projectile);w.inventory.consume(p,primed['item_id'])
        p['primed']=None;p['throw_ready']=w.tick+LOCAL['throw_cooldown_ticks']
        w.emit('throw_release',player=p['seat'],kind=kind,mode=a['throw_mode'],projectile_id=projectile['id'],position=list(muzzle),velocity=velocity)
        w.emit_sound('throw',muzzle,p['seat']);receipt(True,'released',projectile_id=projectile['id'])

    def advance(self):
        w=self.world;self.damage=[]
        for p in w.players:p['blind_ticks']=max(0,p.get('blind_until',0)-w.tick)
        for projectile in self.projectiles[:]:
            if not projectile['resting']:
                for _ in range(2):
                    dt=1/120;v=projectile['velocity'];v[2]-=PHYS['gravity']*dt
                    a=projectile['position'];b=add(a,mul(v,dt));hit=w.map.sweep_sphere(a,b,PHYS['sweep_radius'])
                    if hit:
                        n=hit['normal'];inward=dot(v,n)
                        projectile['position']=list(add(hit['point'],mul(n,.001)))
                        if inward<0:projectile['velocity']=list(sub(v,mul(n,(1+PHYS['bounce'])*inward)))
                        w.emit_sound('grenade_bounce',projectile['position'],projectile['owner'])
                        if n[2]>.5 and math.sqrt(dot(projectile['velocity'],projectile['velocity']))<PHYS['resting_speed']:
                            projectile['velocity']=[0.,0.,0.];projectile['resting']=True;break
                    else:projectile['position']=list(b)
            if w.tick>=projectile['detonate_tick']:
                self.projectiles.remove(projectile);self.detonate(projectile)
        self.smokes=[s for s in self.smokes if w.tick<s['end_tick']]
        for smoke in self.smokes:smoke['holes']=[h for h in smoke['holes'] if w.tick<h['end_tick']]
        self.fires=[f for f in self.fires if w.tick<f['end_tick']]
        for fire in self.fires[:]:
            if any(math.dist(fire['center'],s['center'])<self.smoke_radius(s)+fire['radius'] for s in self.smokes):
                self.fires.remove(fire);w.emit('fire_extinguished',effect_id=fire['id']);continue
            if (w.tick-fire['start_tick'])%PHYS['fire_interval_ticks']!=0:continue
            for p in w.players:
                if self.can_damage(fire,p) and math.dist([p['x'],p['y'],p['z']+.4],fire['center'])<fire['radius'] and w.map.sight(fire['center'],[p['x'],p['y'],p['z']+.4]):
                    self.damage.append((fire['owner'],p['seat'],fire['damage'],'lower',fire['kind'],'fire'))
        for decoy in self.decoys[:]:
            if w.tick>=decoy['end_tick']:
                self.decoys.remove(decoy);w.emit('decoy_end',effect_id=decoy['id'])
                for p in w.players:
                    target=[p['x'],p['y'],p['z']+.9];distance=math.dist(target,decoy['center'])
                    if self.can_damage(decoy,p) and distance<UTILITIES['decoy']['radius'] and w.map.sight(decoy['center'],target):
                        self.damage.append((decoy['owner'],p['seat'],UTILITIES['decoy']['damage']*(1-distance/UTILITIES['decoy']['radius']),'upper','decoy','explosive'))
                continue
            if (w.tick-decoy['start_tick'])%UTILITIES['decoy']['sound_interval']==0:w.emit_sound('decoy_fire',decoy['center'],decoy['owner'])

    def can_damage(self,effect,p):return p['alive'] and (p['team']!=effect['team'] or p['seat']==effect['owner'])

    def detonate(self,projectile):
        w=self.world;kind=projectile['kind'];config=UTILITIES[kind];center=projectile['position'][:]
        w.emit('utility_detonate',kind=kind,projectile_id=projectile['id'],position=center[:])
        base={k:projectile[k] for k in ('id','kind','owner','team')};base.update(center=center,start_tick=w.tick)
        if kind=='smokegrenade':
            if len(self.smokes)>=PHYS['max_smokes']:w.emit('effect_rejected',kind=kind,reason='capacity');return
            center[2]+=PHYS['smoke_center_lift']
            self.smokes.append(dict(base,radius=config['radius'],end_tick=w.tick+config['duration_ticks'],holes=[]))
            w.emit_sound('smoke_bloom',center,projectile['owner'])
        elif kind=='flashbang':
            w.emit_sound('flash_exploded',center,projectile['owner'])
            for p in w.players:
                eye=w.eye(p);distance=math.dist(eye,center)
                if not p['alive'] or distance>=config['radius'] or not w.map.sight(eye,center):continue
                relative=math.atan2(-(center[1]-eye[1]),center[0]-eye[0])-p['yaw']
                facing=max(LOCAL['flash_facing_scale'],(1+math.cos(relative))/2)
                duration=math.ceil(config['duration_ticks']*max(0,1-distance/config['radius'])*facing)
                p['blind_until']=max(p.get('blind_until',0),w.tick+duration);p['blind_ticks']=max(0,p['blind_until']-w.tick)
                w.emit('flash_applied',target=p['seat'],blind_until=p['blind_until'])
        elif kind=='hegrenade':
            w.emit_sound('he_exploded',center,projectile['owner'])
            for p in w.players:
                target=[p['x'],p['y'],p['z']+PHYS['he_measurement_height']];distance=math.dist(center,target)
                if self.can_damage(projectile,p) and distance<config['radius'] and w.map.sight(center,target):
                    amount=config['damage']*(1-distance/config['radius'])**2
                    self.damage.append((projectile['owner'],p['seat'],amount,'upper',kind,'explosive'))
            for s in self.smokes:
                s['holes'].append({'center':center[:],'radius':2.5,'end_tick':w.tick+round(PHYS['he_hole_seconds']*60)})
        elif kind in ('molotov','incgrenade'):
            if len(self.fires)>=PHYS['max_fires']:w.emit('effect_rejected',kind=kind,reason='capacity');return
            self.fires.append(dict(base,radius=config['radius'],damage=config['damage'],end_tick=w.tick+config['duration_ticks']))
            w.emit_sound('fire_ignite',center,projectile['owner'])
        elif kind=='decoy' and len(self.decoys)<40:self.decoys.append(dict(base,end_tick=w.tick+config['duration_ticks']))

    def smoke_radius(self,s):return s['radius']*min(1,max(0,(self.world.tick-s['start_tick'])/(PHYS['smoke_bloom_seconds']*60)))

    def smoke_blocks(self,a,b):
        tick=self.world.tick
        for smoke in self.smokes:
            radius=self.smoke_radius(smoke);interval=chord(a,b,smoke['center'],radius)
            if not interval or tick>=smoke['end_tick']:continue
            smoke['holes']=[h for h in smoke['holes'] if tick<h['end_tick']]
            lo,hi=interval
            for j in range(PHYS['smoke_chord_samples']):
                t=lo+(hi-lo)*(j+.5)/PHYS['smoke_chord_samples'];point=add(a,mul(sub(b,a),t))
                def hole_contains(h):
                    return math.dist(point,h['center'])<h['radius'] if 'center' in h else segment_distance(point,h['a'],h['b'])<h['radius']
                if not any(hole_contains(h) for h in smoke['holes']):return True
        return False

    def bullet(self,a,b):
        w=self.world
        for s in self.smokes:
            if chord(a,b,s['center'],self.smoke_radius(s)) and sum('a' in h for h in s['holes'])<PHYS['bullet_append_hole_limit']:
                s['holes'].append({'a':list(a),'b':list(b),'radius':LOCAL['smoke_hole_radius'],'end_tick':w.tick+round(PHYS['bullet_hole_seconds']*60)})

    def frame(self):
        return {'projectiles':self.projectiles,'smokes':[dict(s,current_radius=self.smoke_radius(s)) for s in self.smokes],
                'fires':self.fires,'decoys':self.decoys}
