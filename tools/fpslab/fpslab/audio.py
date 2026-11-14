"""Categorical actor audio plus public replay events; propagation is approximate."""
import math

# Local audibility profiles, not recovered AGX attenuation/occlusion formulas.
PROFILES={'footstep':(22,.6),'gunfire':(90,1.),'reload':(16,.5),'draw':(12,.4),
          'pickup':(12,.4),'throw':(18,.5),'grenade_bounce':(22,.5),
          'he_exploded':(100,1.),'flash_exploded':(55,.8),'smoke_bloom':(30,.6),
          'fire_ignite':(35,.7),'decoy_fire':(65,.8),'bomb_beep':(55,.6),
          'bomb_beep_fast':(60,.8),'bomb_planted':(100,1.),'bomb_exploded':(120,1.)}


class Audio:
    def __init__(self,world):self.world=world;self.events=[]

    def reset(self):self.events=[]

    def emit(self,kind,position,source=None):
        w=self.world
        if w.cfg.sound_model=='disabled':return
        timestamp=w.tick+1 if getattr(w,'applying_requests',False) else w.tick
        event={'tick':timestamp,'type':kind,'position':list(position),'source':source}
        self.events=[e for e in self.events if w.tick-e['tick']<3][-127:]+[event]
        # Public spectator event is distinct from actor observations.
        public_event=w.emit('audio',sound=kind,position=list(position),source=source)
        public_event['match_tick']=timestamp

    def observe(self,p):
        w=self.world
        if w.cfg.sound_model=='disabled' or not p['alive']:return []
        out=[]
        for e in self.events:
            if not 0<=w.tick-e['tick']<3:continue
            own=e['source']==p['seat'];dx=e['position'][0]-p['x'];dy=e['position'][1]-p['y'];d=math.dist([p['x'],p['y'],p['z']],e['position'])
            radius,gain=PROFILES.get(e['type'],(40,.5))
            if d>=radius and not own:continue
            occluded=w.cfg.sound_model=='spatial' and not w.map.sight(w.eye(p),[e['position'][0],e['position'][1],e['position'][2]+.1])
            strength=gain*max(0,1-d/radius)*(.35 if occluded else 1)
            if strength<.025 and not own:continue
            relative=(math.atan2(-dy,dx)-p['yaw']+math.pi)%(2*math.pi)-math.pi
            direction='self' if own else 'unknown' if occluded else 'center' if abs(math.sin(relative))<.2 else 'left' if math.sin(relative)>0 else 'right'
            band='self' if own else 'unknown' if occluded else 'near' if d<8 else 'mid' if d<20 else 'far'
            out.append((strength,{'type':e['type'],'direction':direction,'distance_band':band}))
        return [cue for strength,cue in sorted(out,key=lambda x:-x[0])[:16]]
