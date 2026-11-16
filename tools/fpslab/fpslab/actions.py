import math

NUMBERS = {'move_forward','move_right','yaw_rate','pitch_rate','climb'}
BOOLS = {'jump','crouch','duck','walk','fire','fire_secondary','reload','sprint','ads'}
ENUMS = {'use':{'none','plant','defuse','pickup'}, 'ladder':{'none','attach','detach'},
         'throw':{'none','hegrenade','flashbang','smokegrenade','molotov','incgrenade','decoy'},
         'throw_state':{'idle','prime','release','cancel'}, 'throw_mode':{'full','lob','drop'}}
STRINGS = {'buy','drop'}
NULLSTR = {'refund_item_id','pickup_id'}
ALLOWED = NUMBERS | BOOLS | set(ENUMS) | STRINGS | NULLSTR | {'weapon_slot','zoom_level','signal','message'}


def validate(action):
    if not isinstance(action, dict): raise ValueError('act() must return an object')
    extra = set(action)-ALLOWED
    if extra: raise ValueError('Unknown action fields: '+', '.join(sorted(extra)))
    for k,v in action.items():
        if k in NUMBERS and (type(v) not in (int,float) or not math.isfinite(v) or not -1 <= v <= 1):
            raise ValueError(k+' must be a finite number in [-1,1]')
        if k in BOOLS and type(v) is not bool: raise ValueError(k+' must be boolean')
        if k in ENUMS and v not in ENUMS[k]: raise ValueError('Invalid '+k)
        if k in STRINGS and (not isinstance(v,str) or not 0 < len(v) <= 128): raise ValueError('Invalid '+k)
        if k in NULLSTR and v is not None and (not isinstance(v,str) or not 0 < len(v) <= 128): raise ValueError('Invalid '+k)
        if k in ('weapon_slot','zoom_level','signal'):
            bound = 15 if k == 'signal' else 2
            if type(v) is not int or not 0 <= v <= bound: raise ValueError('Invalid '+k)
        if k == 'message':
            if not isinstance(v,dict) or set(v) != {'kind','zone','value'} or not isinstance(v['kind'],str) or not isinstance(v['zone'],str) or type(v['value']) is not int or not 0 <= v['value'] <= 15:
                raise ValueError('Invalid message')
    base = {k:0.0 for k in NUMBERS}; base.update({k:False for k in BOOLS})
    base.update(weapon_slot=1, zoom_level=0, signal=0, use='none', buy='none', drop='none',
                throw='none', throw_state='idle', throw_mode='full', ladder='none',
                pickup_id=None, refund_item_id=None)
    base.update(action)
    base['crouch'] = base['crouch'] or base['duck']
    return base
