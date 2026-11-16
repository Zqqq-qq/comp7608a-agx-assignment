"""Public catalog values plus explicitly uncalibrated local hit/armor models."""
import json
import math
from .maps import ROOT

PUBLIC_CATALOG_BYTES=(ROOT/'data/reference/catalog.json').read_bytes()
PUBLIC_CATALOG=json.loads(PUBLIC_CATALOG_BYTES)
CATALOG={}
for w in PUBLIC_CATALOG['weapons']:
    CATALOG[w['id']]=dict(w,interval=w.get('fireInterval',.5),reload=w.get('reloadTime',0),
        speed=w.get('maxSpeed',6.4),moving=w.get('movingSpread',0),spread=w.get('spread',0),
        magazine=w.get('magazine',0),reserve=w.get('reserve',0))
# Multi-pellet, shell reload, scopes and melee are deliberately not claimed as working.
SUPPORTED_WEAPONS={k for k,w in CATALOG.items() if w.get('reloadStyle')=='magazine'
                   and w.get('pellets',1)==1 and len(w.get('zoomFovs',[]))<=1}


def clock_ticks(seconds):
    """Never end a real-valued public duration early (USP .17s -> 11 ticks)."""
    return max(1,math.ceil(seconds*60-1e-9))


# Observed in e85b7249 (M4) and dd6e3dc0 (others). Not a universal half-time
# commit rule: pistol 76/137, USP 55/132, AK 74/149, M4 92/185.
OBSERVED_RELOAD_COMMIT={'pistol':(137,76),'usp':(132,55),'ak47':(149,74),'m4a1':(185,92)}


def reload_commit_ticks(weapon,duration,empty=False):
    # Nevaio F001 public events: 7 empty USP reloads commit at 61; prior
    # Dust2 nonempty USP sample commits at 55. Keep this distinction explicit.
    if weapon=='usp' and duration==132 and empty:return 61
    observed=OBSERVED_RELOAD_COMMIT.get(weapon)
    return observed[1] if observed and observed[0]==duration else duration//2


def velocity(vx,vy,tx,ty,acceleration,deceleration,dt):
    """Isotropic speed reduction; acceleration toward a requested velocity is local."""
    if abs(tx)+abs(ty)<1e-12:
        speed=math.hypot(vx,vy)
        scale=max(0,1-deceleration*dt/speed) if speed else 0
        return vx*scale,vy*scale
    dx,dy=tx-vx,ty-vy;change=math.hypot(dx,dy)
    scale=min(1,acceleration*dt/change) if change else 0
    return vx+dx*scale,vy+dy*scale


def body_parts(p):
    height=1.12 if p['crouch'] else 1.8  # Local volumes, NOT fitted native hitboxes.
    return [('head',p['z']+height-.16,.17),('chest',p['z']+height*.65,.30),
            ('abdomen',p['z']+height*.30,.29)]


def armor_damage(raw,armor,ratio,helmet=False,part='chest'):
    """Conventional ratio hypothesis; must be validated against AGX hit/armor deltas.
    Limited armor is consumed once and cannot shield a second simultaneous shot.
    """
    if armor<=0 or part in ('lower','legs','abdomen') or part=='head' and not helmet:return raw,0.0
    reduced=raw*max(0,min(1,ratio*.5));cost=(raw-reduced)*.5
    spent=min(armor,cost)
    return raw-2*spent,spent


def swept_body_collision(a0,a1,b0,b1,radius):
    # No cross-floor collisions. Body height is an approximate standing capsule proxy.
    if min(a0[2]+1.8,b0[2]+1.8)<=max(a0[2],b0[2]):return False
    x,y=a0[0]-b0[0],a0[1]-b0[1]
    dx,dy=(a1[0]-a0[0])-(b1[0]-b0[0]),(a1[1]-a0[1])-(b1[1]-b0[1])
    old=math.hypot(x,y);new=math.hypot(x+dx,y+dy)
    if old<2*radius-1e-8:return new<old-1e-8  # Permit already-overlapping spawns to separate.
    denom=dx*dx+dy*dy;t=max(0,min(1,-(x*dx+y*dy)/denom)) if denom else 0
    return math.hypot(x+dx*t,y+dy*t)<2*radius-1e-8
