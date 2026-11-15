"""Layered public candidate surfaces and coarse extruded-contour ray tests.
These data are sampled/visual geometry, not AGX NativeCollisionWorld.
"""
import hashlib
import heapq
import json
import math
from collections import deque, defaultdict
from pathlib import Path
from .geometry import TriangleScene, primitive_scene

ROOT = Path(__file__).resolve().parents[1]


def inside(p, polygon):
    x,y=p[:2];hit=False
    for a,b in zip(polygon, polygon[1:]+polygon[:1]):
        if (a[1]>y)!=(b[1]>y) and x < (b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:hit=not hit
    return hit


def prism_hit(a,b,polygon,zrange):
    """Segment intersects an extruded polygon (including vertical/inside rays)."""
    times=[0.0,1.0];dx,dy=b[0]-a[0],b[1]-a[1]
    for c,d in zip(polygon,polygon[1:]+polygon[:1]):
        ex,ey=d[0]-c[0],d[1]-c[1];den=dx*ey-dy*ex
        if abs(den)<1e-12:continue
        cx,cy=c[0]-a[0],c[1]-a[1]
        t=(cx*ey-cy*ex)/den;u=(cx*dy-cy*dx)/den
        if 0<=t<=1 and 0<=u<=1:times.append(t)
    dz=b[2]-a[2]
    if abs(dz)>1e-12:
        times.extend(t for z in zrange if 0<=(t:=(z-a[2])/dz)<=1)
    ts=sorted(set(times))
    for lo,hi in zip(ts,ts[1:]):
        t=(lo+hi)/2;z=a[2]+dz*t
        if zrange[0]-1e-8<=z<=zrange[1]+1e-8 and inside([a[0]+dx*t,a[1]+dy*t],polygon):return True
    return False


class Map:
    # Uncalibrated local step threshold. No jump/ladder/teleport edges are invented.
    max_step=.6
    projection='layered-candidates+coarse-prisms'

    def __init__(self, name='arena', raw_data=None):
        self.key=name
        if raw_data is not None:self.raw=raw_data
        elif name=='arena':self.raw=self.arena()
        else:
            if name not in ('dust2','mirage','borgo','molo','nevaio'):raise ValueError('Unknown map')
            self.raw=json.loads((ROOT/'data'/'maps'/('fps-'+name+'.mapdata.json')).read_text(encoding='utf-8'))
        raw=self.raw;self.id=raw['map_id'];grid=raw['walkable_surface_candidates']
        self.origin=grid['origin_xy'];self.spacing=grid['cell_size_m']
        layers=defaultdict(set)
        for x,y,z in grid['cells']:layers[(int(x),int(y))].add(float(z))
        self.layers={xy:tuple(sorted(zs)) for xy,zs in layers.items()}
        self.cells=frozenset((x,y,z) for (x,y),zs in self.layers.items() for z in zs)
        self.components={};component=0
        for start in sorted(self.cells):
            if start in self.components:continue
            queue=deque([start]);self.components[start]=component
            while queue:
                for nxt in self.neighbors(queue.popleft()):
                    if nxt not in self.components:self.components[nxt]=component;queue.append(nxt)
            component+=1
        self.component_count=component
        self.sites=[dict(id=s['id'],center=s['center'],radius=s['radius_m']) for s in raw['bombsites']]
        self.spawns={s['side']:s['pads'] for s in raw['spawn_zones']}
        self.hash=hashlib.sha256(json.dumps(raw,sort_keys=True).encode()).hexdigest()
        self.walls=raw.get('wall_cover_contours',[]);self.wall_bins=defaultdict(set)
        for i,w in enumerate(self.walls):
            poly=w['polygon_xy'];xs=[p[0] for p in poly];ys=[p[1] for p in poly]
            for x in range(math.floor(min(xs)/4),math.floor(max(xs)/4)+1):
                for y in range(math.floor(min(ys)/4),math.floor(max(ys)/4)+1):self.wall_bins[x,y].add(i)
        self.source_geometry=None;self.triangle_scene=None;self.geometry_source_files={}
        self.geometry_status={'kind':'coarse-candidates-and-prisms','native_solver':False,'assets_missing':[],'descriptor_available':False}
        geometry_file=ROOT/'data/geometry'/(name+'.json')
        if raw_data is None and geometry_file.exists():
            record_bytes=geometry_file.read_bytes();record=json.loads(record_bytes);descriptor=record['map']
            self.geometry_source_files[geometry_file.relative_to(ROOT).as_posix()]=record_bytes
            if descriptor['id']!=self.id:raise ValueError('Geometry map identity mismatch')
            self.source_geometry=descriptor
            asset_root=ROOT/'data/geometry/assets'
            required=[mesh[k]['path'] for mesh in descriptor.get('collision',[]) for k in ('positions','materials') if mesh.get(k)]
            missing=[name for name in required if not (asset_root/name).is_file()]
            if required and not missing:self.triangle_scene=TriangleScene.from_binary(asset_root,descriptor)
            elif descriptor.get('boxes') or descriptor.get('ramps'):self.triangle_scene=primitive_scene(descriptor)
            if self.triangle_scene:
                self.geometry_status=dict(self.triangle_scene.identity)
                for filename,content in self.triangle_scene.asset_content.items():self.geometry_source_files['data/geometry/assets/'+filename]=content
            self.geometry_status['descriptor_available']=True
            self.geometry_status['assets_missing']=missing
            self.geometry_status['descriptor_sha256']=hashlib.sha256(geometry_file.read_bytes()).hexdigest()
        navcells=sorted(c for c in self.cells if c[0]%3==0 and c[1]%3==0)
        nodeids={c:'n%d'%i for i,c in enumerate(navcells)};edges=[]
        for c in navcells:
            for dx,dy in ((3,0),(0,3)):
                for z in self.layers.get((c[0]+dx,c[1]+dy),()):
                    other=(c[0]+dx,c[1]+dy,z)
                    if other in nodeids and self.walk_line(self.point(c),self.point(other)):
                        edges.append({'from':nodeids[c],'to':nodeids[other],'kind':'walk'})
        self.descriptor={'id':self.id,'sites':self.sites,
            'nav':{'nodes':[{'id':nodeids[c],'position':self.point(c)} for c in navcells],'edges':edges},
            'route_landmarks':{s['id']:s['center'] for s in self.sites},'local_approximation':True}

    def cell(self,p):
        return (math.floor((p[0]-self.origin[0])/self.spacing),math.floor((p[1]-self.origin[1])/self.spacing))

    def point(self,cell):
        return [self.origin[0]+(cell[0]+.5)*self.spacing,self.origin[1]+(cell[1]+.5)*self.spacing,cell[2]]

    def surface(self,p,reference_z=None):
        xy=self.cell(p);zs=self.layers.get(xy,())
        if not zs:return None
        z=reference_z if reference_z is not None else p[2] if len(p)>2 else zs[0]
        return (*xy,min(zs,key=lambda h:abs(h-z)))

    def nearest(self,p):
        same=self.surface(p)
        if same is not None:return same
        z=p[2] if len(p)>2 else 0
        return min(self.cells,key=lambda q:(self.point(q)[0]-p[0])**2+(self.point(q)[1]-p[1])**2+4*(q[2]-z)**2)

    def neighbors(self,c):
        for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
            for z in self.layers.get((c[0]+dx,c[1]+dy),()):
                if abs(c[2]-z)<=self.max_step:yield (c[0]+dx,c[1]+dy,z)

    def walk_line(self,a,b):
        start=self.surface(a)
        if start is None:return False
        z=start[2];count=max(1,math.ceil(math.dist(a[:2],b[:2])/(self.spacing*.35)))
        for i in range(1,count+1):
            t=i/count;node=self.surface([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t],z)
            if node is None or abs(node[2]-z)>self.max_step:return False
            z=node[2]
        return len(b)<3 or abs(z-b[2])<=self.max_step

    def sight(self,a,b):
        if len(a)!=3 or len(b)!=3:raise ValueError('Sight requires two 3D points')
        if self.triangle_scene and self.triangle_scene.raycast(a,b):return False
        if self.geometry_status['kind']=='hash-verified-triangle-assets':return True
        # Geometry independent of walkability: a missing ground cell is not an infinite wall.
        if any(not inside(p,self.raw['boundary_polygon_xy']) for p in (a,b)):return False
        indices=set()
        for x in range(math.floor(min(a[0],b[0])/4),math.floor(max(a[0],b[0])/4)+1):
            for y in range(math.floor(min(a[1],b[1])/4),math.floor(max(a[1],b[1])/4)+1):indices.update(self.wall_bins.get((x,y),()))
        for i in indices:
            w=self.walls[i]
            if prism_hit(a,b,w['polygon_xy'],w['height_range_m']):return False
        # Candidate floor planes prevent direct rays through stacked floors. Sampling
        # cannot recover exact holes, ceilings, material penetration or native meshes.
        dz=b[2]-a[2]
        if abs(dz)>1e-9:
            n=max(1,math.ceil(math.dist(a[:2],b[:2])/(self.spacing*.35)))
            checked=set()
            for i in range(n+1):
                t=i/n;xy=self.cell([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t])
                for z in self.layers.get(xy,()):
                    if z in checked:continue
                    crossing=(z-a[2])/dz
                    if 1e-5<crossing<1-1e-5:
                        at=self.cell([a[0]+(b[0]-a[0])*crossing,a[1]+(b[1]-a[1])*crossing])
                        if z in self.layers.get(at,()):return False
                    checked.add(z)
        return True

    def raycast(self,a,b):
        best=self.triangle_scene.raycast(a,b) if self.triangle_scene else None
        if self.geometry_status['kind']=='hash-verified-triangle-assets':return best
        # Coarse contour entry search; used only when verified binary meshes are absent.
        indices=set()
        for x in range(math.floor(min(a[0],b[0])/4),math.floor(max(a[0],b[0])/4)+1):
            for y in range(math.floor(min(a[1],b[1])/4),math.floor(max(a[1],b[1])/4)+1):indices.update(self.wall_bins.get((x,y),()))
        for index in indices:
            w=self.walls[index]
            if not prism_hit(a,b,w['polygon_xy'],w['height_range_m']):continue
            lo,hi=0.,1.
            for _ in range(22):
                mid=(lo+hi)/2;q=[a[i]+(b[i]-a[i])*mid for i in range(3)]
                if prism_hit(a,q,w['polygon_xy'],w['height_range_m']):hi=mid
                else:lo=mid
            t=hi
            if best and best['fraction']<=t:continue
            point=[a[i]+(b[i]-a[i])*t for i in range(3)]
            poly=w['polygon_xy'];distances=[]
            for c,d in zip(poly,poly[1:]+poly[:1]):
                ex,ey=d[0]-c[0],d[1]-c[1];length=math.hypot(ex,ey)
                if length:distances.append((abs(ex*(point[1]-c[1])-ey*(point[0]-c[0]))/length,[ey/length,-ex/length,0.]))
            for z in w['height_range_m']:distances.append((abs(point[2]-z),[0.,0.,1.]))
            normal=min(distances,key=lambda x:x[0])[1]
            if sum(normal[i]*(b[i]-a[i]) for i in range(3))>0:normal=[-v for v in normal]
            best={'fraction':t,'point':point,'normal':normal,'material':None,'coarse':True}
        # Crossing a sampled support surface is a local ground approximation.
        if b[2]<a[2]:
            for z in self.layers.get(self.cell(b),()):
                t=(z-a[2])/(b[2]-a[2])
                if 1e-6<t<=1 and (best is None or t<best['fraction']):
                    best={'fraction':t,'point':[a[i]+(b[i]-a[i])*t for i in range(3)],'normal':[0.,0.,1.],'coarse':True,'material':None}
        return best

    def sweep_sphere(self,a,b,radius):
        if self.triangle_scene and self.geometry_status['kind']=='hash-verified-triangle-assets':
            return self.triangle_scene.sweep_sphere(a,b,radius)
        # Multiple offset rays are a documented coarse sphere proxy, not exact CCD.
        best=None
        for offset in ((0,0,0),(radius,0,0),(-radius,0,0),(0,radius,0),(0,-radius,0),(0,0,radius),(0,0,-radius)):
            hit=self.raycast([a[i]+offset[i] for i in range(3)],[b[i]+offset[i] for i in range(3)])
            if hit and (best is None or hit['fraction']<best['fraction']):best=hit
        if best:best['point']=[a[i]+(b[i]-a[i])*best['fraction'] for i in range(3)]
        return best

    def move(self,p,dx,dy):
        x,y,z=p;radius=.18
        def candidate(px,py):
            node=self.surface([px,py],z)
            if node is None or abs(node[2]-z)>self.max_step:return None
            if not self.walk_line([x,y,z],[px,py,node[2]]):return None
            for ox,oy in ((radius,0),(-radius,0),(0,radius),(0,-radius)):
                edge=self.surface([px+ox,py+oy],node[2])
                if edge is None or abs(edge[2]-node[2])>self.max_step:return None
            for ox,oy in ((0,0),(radius,0),(-radius,0),(0,radius),(0,-radius)):
                if not self.sight([x+ox,y+oy,z+.75],[px+ox,py+oy,node[2]+.75]):return None
            if self.geometry_status['kind']=='hash-verified-triangle-assets':
                for height in (.3,.9,1.5):
                    if self.triangle_scene.sweep_sphere([x,y,z+height],[px,py,node[2]+height],.3):return None
            return [px,py,node[2]]
        q=candidate(x+dx,y+dy)
        if q is not None:return q
        q=candidate(x+dx,y)
        if q is not None:x,y,z=q
        q=candidate(x,y+dy)
        return q if q is not None else [x,y,z]

    def route(self,start,goal):
        first,last=self.nearest(start),self.nearest(goal)
        if self.components[first]!=self.components[last]:return []
        def h(c):return abs(c[0]-last[0])+abs(c[1]-last[1])
        queue=[(h(first),0,first)];costs={first:0};parent={first:None}
        while queue:
            _,cost,here=heapq.heappop(queue)
            if cost!=costs[here]:continue
            if here==last:
                path=[]
                while here is not None:path.append(self.point(here));here=parent[here]
                return path[::-1]
            for nxt in self.neighbors(here):
                if cost+1<costs.get(nxt,float('inf')):
                    costs[nxt]=cost+1;parent[nxt]=here
                    heapq.heappush(queue,(cost+1+h(nxt),cost+1,nxt))
        return []

    def public(self):
        return dict(self.raw,local_projection=self.projection,local_diagnostics={
            'component_count':self.component_count,'surface_nodes':len(self.cells),
            'multi_layer_xy':sum(len(z)>1 for z in self.layers.values()),'unknown_cells_blocked':True,
            'native_collision':False,'geometry':self.geometry_status,'step_threshold_m':self.max_step})

    @staticmethod
    def arena():
        width, height = 64, 44
        blocked = set()
        for x in (20, 42):
            for y in range(3, height-3):
                if not (9 <= y <= 14 or 29 <= y <= 34): blocked.add((x, y))
        for x in range(28, 36):
            for y in range(18, 26): blocked.add((x, y))
        for x, y in ((13, 19), (13, 24), (50, 18), (50, 25)):
            for dx in range(2):
                for dy in range(3): blocked.add((x+dx, y+dy))
        walls = [{'polygon_xy': [[x,y],[x+1,y],[x+1,y+1],[x,y+1]], 'height_range_m':[0,3]}
                 for x,y in sorted(blocked)]
        pads = lambda x: [{'position':[x, 18+i*1.7, 0], 'yaw': 0 if x < 32 else math.pi} for i in range(5)]
        return {'schema_version':'fpslab.training-arena.v1', 'map_id':'training-arena-v1',
                'name':{'en':'Foundry', 'zh':'铸造厂 · 训练场'},
                'bounds':{'min':[0,0,0], 'max':[width,height,3]},
                'boundary_polygon_xy':[[0,0],[width,0],[width,height],[0,height]],
                'walkable_surface_candidates':{'origin_xy':[0,0], 'cell_size_m':1,
                    'cells':[[x,y,0] for x in range(1,width-1) for y in range(1,height-1) if (x,y) not in blocked]},
                'wall_cover_contours':walls,
                'bombsites':[{'id':'A','center':[49,10,0],'radius_m':4.0}, {'id':'B','center':[49,33,0],'radius_m':4.0}],
                'spawn_zones':[{'side':'attack','pads':pads(7)}, {'side':'defend','pads':pads(56)}],
                'landmarks':[], 'limitations':['Original training arena; not an AGX map.']}


def map_list():
    return [{'id':k, 'name':v} for k,v in [('arena','铸造厂 · 训练场'), ('dust2','Dust2'),
        ('mirage','Mirage'), ('borgo','Borgo'), ('molo','Molo'), ('nevaio','Nevaio')]]
