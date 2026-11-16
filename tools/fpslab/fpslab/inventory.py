"""Local item ledger: opaque identity, ownership, refunds, drops and pickups.
Public economic constants are used; eligibility details remain an independent model.
"""
import copy
import math
from .combat import CATALOG,PUBLIC_CATALOG,SUPPORTED_WEAPONS

UTILITIES=PUBLIC_CATALOG['utilities']


class Inventory:
    def __init__(self,world):
        self.world=world;self.items={};self.serial=0;self.dropped={}

    def receipt(self,p,action,ok,reason,**fields):
        p['receipts'].append(dict(action=action,ok=ok,reason=reason,**fields))

    def create(self,p,kind,weapon=None,price=0,refundable=False,previous=None):
        iid='local:item:%d'%self.serial;self.serial+=1
        item={'id':iid,'kind':kind,'owner':p['seat'],'weapon':weapon,'position':None,
              'price':price,'refundable':refundable,'used':False,'round':self.world.round,
              'buyer':p['seat'],'previous':previous}
        self.items[iid]=item
        if weapon is not None:weapon['item_id']=iid
        self.world.emit('item_create',seat=p['seat'],item_id=iid,kind=kind,default=not refundable)
        return iid

    def reset_round(self):
        self.dropped={};self.items={k:i for k,i in self.items.items() if i['owner'] is not None}
        live_ids=set()
        for p in self.world.players:
            p.setdefault('throwables',[]);p.setdefault('equipment_ids',{})
            if p.pop('inventory_reset',False):p['throwables']=[];p['equipment_ids']={}
            p.update(throw_ready=0,pickup_ready_tick=0,primed=None)
            for gun in p['weapons']:
                if gun is None:continue
                iid=gun.get('item_id')
                if iid not in self.items:iid=self.create(p,gun['id'],gun)
                live_ids.add(iid);self.items[iid].update(refundable=False,used=False)
            if p['has_kit'] and 'kit' not in p['equipment_ids']:p['equipment_ids']['kit']=self.create(p,'defusekit')
            ids=p['throwables']+list(p['equipment_ids'].values());live_ids.update(ids)
            for iid in ids:
                if iid in self.items:self.items[iid]['refundable']=False
        self.items={k:i for k,i in self.items.items() if k in live_ids}

    def in_buy_zone(self,p):
        w=self.world
        if not p['alive'] or w.phase not in ('buy','live') or w.tick>w.round_start_tick+1860:return False
        # No authority region is inferred when the static descriptor omits one.
        spawns=w.map.spawns[p['side']]
        return any(math.dist([p['x'],p['y'],p['z']],pad['position'])<=6 for pad in spawns)

    def buy(self,p,kind):
        if not self.in_buy_zone(p):self.receipt(p,'buy',False,'outside_window_or_buy_zone');return
        catalog=CATALOG.get(kind) or PUBLIC_CATALOG['equipment'].get(kind)
        if catalog is None:self.receipt(p,'buy',False,'unknown_item');return
        if kind not in SUPPORTED_WEAPONS and kind not in UTILITIES and kind not in ('armor','helmet','defusekit'):
            self.receipt(p,'buy',False,'not_implemented_in_approximation');return
        side='T' if p['side']=='attack' else 'CT';price=catalog['price']
        if side not in catalog['teams'] or p['cash']<price:self.receipt(p,'buy',False,'team_or_cash');return
        if kind in UTILITIES:
            kinds=[self.items[i]['kind'] for i in p['throwables']]
            limit=PUBLIC_CATALOG['utility_round_limits'][kind]
            if len(kinds)>=PUBLIC_CATALOG['max_grenades'] or kinds.count(kind)>=limit:
                self.receipt(p,'buy',False,'inventory_limit');return
        elif kind in ('armor','helmet','defusekit'):
            owned=kind=='armor' and p['armor']>=100 or kind=='helmet' and p['helmet'] and p['armor']>=100 or kind=='defusekit' and p['has_kit']
            if owned:self.receipt(p,'buy',False,'already_owned');return
        else:
            slot=catalog['slot']-1;old=p['weapons'][slot]
            if old and old['id']==kind:self.receipt(p,'buy',False,'already_owned');return
            if old:self.drop_item(p,old['item_id'])
        previous={'armor':p['armor'],'helmet':p['helmet']}
        gun=self.world.gun(kind) if kind in SUPPORTED_WEAPONS else None
        iid=self.create(p,kind,gun,price,True,previous);p['cash']-=price
        if kind in UTILITIES:p['throwables'].append(iid)
        elif kind in ('armor','helmet'):
            p['armor']=100
            if kind=='helmet':p['helmet']=True
            for key in ('armor','helmet'):
                if key in p['equipment_ids']:self.items[p['equipment_ids'][key]]['refundable']=False
            p['equipment_ids'][kind]=iid
        elif kind=='defusekit':p['has_kit']=True;p['equipment_ids']['kit']=iid
        else:p['weapons'][catalog['slot']-1]=gun
        self.receipt(p,'buy',True,'ok',item_id=iid,price=price)
        self.world.emit('buy',seat=p['seat'],kind=kind,item_id=iid,price=price)

    def refund(self,p,request):
        if not self.in_buy_zone(p):self.receipt(p,'refund',False,'outside_window_or_buy_zone');return
        item=self.items.get(request)
        if item is None:
            matching=[i for i in self.items.values() if i['kind']==request and i['owner']==p['seat'] and i['refundable']]
            item=matching[-1] if len(matching)==1 else None
        if not item or item['owner']!=p['seat'] or item['buyer']!=p['seat'] or item['round']!=self.world.round or not item['refundable'] or item['used']:
            self.receipt(p,'refund',False,'not_refundable');return
        iid=item['id'];kind=item['kind']
        if p['primed'] and p['primed']['item_id']==iid:self.receipt(p,'refund',False,'primed');return
        if kind in ('armor','helmet'):
            if p['armor']!=100:self.receipt(p,'refund',False,'equipment_used');return
            p.update(item['previous'])
        self.detach(p,iid);p['cash']=min(16000,p['cash']+item['price'])
        self.items.pop(iid);self.receipt(p,'refund',True,'ok',item_id=iid,price=item['price'])
        self.world.emit('refund',seat=p['seat'],item_id=iid,kind=kind,amount=item['price'])

    def detach(self,p,iid):
        for slot,gun in enumerate(p['weapons']):
            if gun and gun.get('item_id')==iid:
                p['weapons'][slot]=None
                if p['active_slot']==slot:p['active_slot']=next((i for i in (1,2,0) if p['weapons'][i]),slot)
        if iid in p['throwables']:p['throwables'].remove(iid)
        for slot,value in list(p['equipment_ids'].items()):
            if value==iid:
                del p['equipment_ids'][slot]
                if slot=='kit':p['has_kit']=False

    def drop_item(self,p,iid,death=False):
        item=self.items.get(iid)
        if not item or item['owner']!=p['seat']:return False
        self.detach(p,iid);position=[p['x'],p['y'],p['z']]
        item.update(owner=None,position=position,refundable=False);self.dropped[iid]=item
        self.world.emit('drop',seat=p['seat'],item_id=iid,position=position,death=death)
        return True

    def drop(self,p,slot):
        w=self.world
        if not p['alive'] or w.phase!='live':self.receipt(p,'drop',False,'phase_or_dead');return
        if slot in ('bomb','c4'):
            if not p['carrying_bomb']:self.receipt(p,'drop',False,'not_owned');return
            p['carrying_bomb']=False
            w.bomb.update(state='world',carrier=None,position=[p['x'],p['y'],p['z']],dropper=p['seat'],pickup_after_tick=w.tick+90)
            w.emit('drop',seat=p['seat'],item_id=w.bomb['id'],position=w.bomb['position'])
            self.receipt(p,'drop',True,'ok',item_id=w.bomb['id']);return
        index={'primary':0,'secondary':1,'knife':2}.get(slot)
        iid=(p['weapons'][index] or {}).get('item_id') if index is not None else p['equipment_ids'].get(slot)
        if not iid or p['primed']:
            self.receipt(p,'drop',False,'not_owned_or_primed');return
        if self.drop_item(p,iid):self.receipt(p,'drop',True,'ok',item_id=iid)

    def pickup(self,p,iid):
        w=self.world;item=self.dropped.get(iid)
        if not p['alive'] or w.phase!='live' or w.tick<p['pickup_ready_tick']:
            self.receipt(p,'pickup',False,'phase_or_cooldown');return
        if iid==w.bomb['id'] and w.bomb['state']=='world':
            pos=w.bomb['position']
            if (p['team']!=w.attack_team or math.dist([p['x'],p['y'],p['z']],pos)>=2.3
                or w.bomb.get('dropper')==p['seat'] and w.tick<w.bomb.get('pickup_after_tick',0)
                or not w.map.sight(w.eye(p),[pos[0],pos[1],pos[2]+.1])):
                self.receipt(p,'pickup',False,'unavailable_or_out_of_reach');return
            p['carrying_bomb']=True;w.bomb.update(state='held',carrier=p['seat'],position=None)
            self.receipt(p,'pickup',True,'ok',item_id=iid);w.emit('pickup',player=p['seat'],item_id=iid,kind='bomb');return
        if not item or math.dist([p['x'],p['y'],p['z']],item['position'])>=2.3 or not w.map.sight(w.eye(p),[item['position'][0],item['position'][1],item['position'][2]+.1]):
            self.receipt(p,'pickup',False,'unavailable_or_out_of_reach');return
        kind=item['kind']
        if kind in CATALOG:
            slot=CATALOG[kind]['slot']-1;old=p['weapons'][slot]
            if old:self.drop_item(p,old['item_id'])
            p['weapons'][slot]=item['weapon']
        elif kind=='defusekit':
            if p['side']!='defend' or p['has_kit']:self.receipt(p,'pickup',False,'unavailable');return
            p['has_kit']=True;p['equipment_ids']['kit']=iid
        elif kind in UTILITIES:
            kinds=[self.items[i]['kind'] for i in p['throwables']]
            if len(kinds)>=4 or kinds.count(kind)>=PUBLIC_CATALOG['utility_round_limits'][kind]:self.receipt(p,'pickup',False,'inventory_limit');return
            p['throwables'].append(iid)
        else:self.receipt(p,'pickup',False,'unsupported_kind');return
        self.dropped.pop(iid);item.update(owner=p['seat'],position=None,refundable=False)
        p['pickup_ready_tick']=w.tick+15
        self.receipt(p,'pickup',True,'ok',item_id=iid);w.emit('pickup',player=p['seat'],item_id=iid,kind=kind)
        w.emit_sound('pickup',[p['x'],p['y'],p['z']],p['seat'])

    def consume(self,p,iid):
        item=self.items[iid];self.detach(p,iid);self.items.pop(iid)
        self.world.emit('item_destroy',seat=p['seat'],item_id=iid,kind=item['kind'],reason='throw')

    def mark_used(self,gun):
        item=self.items.get((gun or {}).get('item_id'))
        if item:item['used']=True

    def death(self,p):
        for gun in p['weapons'][:]:
            if gun:self.drop_item(p,gun.get('item_id'),True)
        for iid in list(p['throwables'])+list(p['equipment_ids'].values()):
            item=self.items.get(iid)
            if item and (item['kind'] in UTILITIES or item['kind']=='defusekit'):self.drop_item(p,iid,True)
        p['primed']=None

    def observe_items(self,p):
        return [{'id':i['id'],'kind':i['kind'],'position':list(i['position'])} for i in self.dropped.values()
                if self.world.position_visible(p,i['position'])]

    def slots(self,p):
        slots={name:(p['weapons'][i] or {}).get('item_id') for i,name in enumerate(('primary','secondary','knife'))}
        slots['kit']=p['equipment_ids'].get('kit');return slots
