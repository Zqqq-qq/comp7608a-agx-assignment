"""Double-sided triangle rays and conservative sphere sweeps on identified assets.
This query implementation is independent of AGX NativeCollisionWorld.
"""
import array
import hashlib
import json
import math
import sys
from pathlib import Path


def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def add(a,b):return tuple(x+y for x,y in zip(a,b))
def mul(a,t):return tuple(x*t for x in a)
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def unit(a):
    n=math.sqrt(dot(a,a));return mul(a,1/n) if n>1e-12 else (0.,0.,1.)


def ray_triangle(a,b,tri):
    v0,v1,v2=tri;d=sub(b,a);e1=sub(v1,v0);e2=sub(v2,v0)
    h=cross(d,e2);det=dot(e1,h)
    if abs(det)<1e-10:return None
    s=sub(a,v0);u=dot(s,h)/det
    if u< -1e-8 or u>1+1e-8:return None
    q=cross(s,e1);v=dot(d,q)/det
    if v< -1e-8 or u+v>1+1e-8:return None
    t=dot(e2,q)/det
    if not 1e-6<t<=1:return None
    normal=unit(cross(e1,e2))
    if dot(normal,d)>0:normal=mul(normal,-1)
    return t,normal


def closest_triangle(p,tri):
    # Region tests from the standard closest-point construction; includes edges.
    a,b,c=tri;ab=sub(b,a);ac=sub(c,a);ap=sub(p,a);d1=dot(ab,ap);d2=dot(ac,ap)
    if d1<=0 and d2<=0:return a
    bp=sub(p,b);d3=dot(ab,bp);d4=dot(ac,bp)
    if d3>=0 and d4<=d3:return b
    vc=d1*d4-d3*d2
    if vc<=0 and d1>=0 and d3<=0:return add(a,mul(ab,d1/(d1-d3)))
    cp=sub(p,c);d5=dot(ab,cp);d6=dot(ac,cp)
    if d6>=0 and d5<=d6:return c
    vb=d5*d2-d1*d6
    if vb<=0 and d2>=0 and d6<=0:return add(a,mul(ac,d2/(d2-d6)))
    va=d3*d6-d5*d4
    if va<=0 and d4-d3>=0 and d5-d6>=0:return add(b,mul(sub(c,b),(d4-d3)/((d4-d3)+(d5-d6))))
    denom=va+vb+vc
    if abs(denom)<1e-15:return a
    return add(a,add(mul(ab,vb/denom),mul(ac,vc/denom)))


def intersects(lo,hi,qlo,qhi):return all(lo[i]<=qhi[i] and hi[i]>=qlo[i] for i in range(3))


class TriangleScene:
    def __init__(self,triangles,materials=None,identity=None):
        source=list(triangles)
        if materials is not None and len(materials)!=len(source):raise ValueError('Triangle/material count mismatch')
        keep=[i for i,tri in enumerate(source) if dot(cross(sub(tri[1],tri[0]),sub(tri[2],tri[0])),cross(sub(tri[1],tri[0]),sub(tri[2],tri[0])))>1e-18]
        self.triangles=tuple(source[i] for i in keep)
        self.materials=[materials[i] for i in keep] if materials is not None else [None]*len(keep)
        self.identity=identity or {'kind':'synthetic-fixture'};self.asset_content={}
        self.bounds=[(tuple(min(v[i] for v in t) for i in range(3)),tuple(max(v[i] for v in t) for i in range(3))) for t in self.triangles]
        self.root=self.build(list(range(len(self.triangles)))) if self.triangles else None

    def build(self,ids):
        lo=tuple(min(self.bounds[k][0][i] for k in ids) for i in range(3));hi=tuple(max(self.bounds[k][1][i] for k in ids) for i in range(3))
        if len(ids)<=12:return lo,hi,ids,None
        axis=max(range(3),key=lambda i:hi[i]-lo[i]);ids.sort(key=lambda k:sum(self.bounds[k][j][axis] for j in (0,1)))
        n=len(ids)//2;return lo,hi,self.build(ids[:n]),self.build(ids[n:])

    def candidates(self,a,b,radius=0):
        lo=tuple(min(a[i],b[i])-radius for i in range(3));hi=tuple(max(a[i],b[i])+radius for i in range(3));stack=[self.root] if self.root else []
        while stack:
            node=stack.pop()
            if not intersects(node[0],node[1],lo,hi):continue
            if node[3] is None:yield from node[2]
            else:stack.extend((node[2],node[3]))

    def raycast(self,a,b):
        best=None
        for k in self.candidates(a,b):
            hit=ray_triangle(a,b,self.triangles[k])
            if hit and (best is None or hit[0]<best['fraction']):
                t,n=hit;best={'fraction':t,'point':list(add(a,mul(sub(b,a),t))), 'normal':list(n),'triangle':k,'material':self.materials[k]}
        return best

    def sweep_sphere(self,a,b,radius):
        direction=sub(b,a);speed=math.sqrt(dot(direction,direction));best=None
        if speed<1e-12:return None
        for k in self.candidates(a,b,radius):
            tri=self.triangles[k];t=0.0
            for _ in range(80):
                p=add(a,mul(direction,t));closest=closest_triangle(p,tri);delta=sub(p,closest);distance=math.sqrt(dot(delta,delta))
                normal=unit(delta)
                if distance<=radius+1e-6:
                    # Resting/tangent contacts must not prevent moving away/parallel.
                    if t==0 and dot(normal,direction)>=-1e-9:break
                    hit={'fraction':t,'point':list(p),'normal':list(normal),'triangle':k,'material':self.materials[k]}
                    if best is None or t<best['fraction']:best=hit
                    break
                t+=max(1e-7,(distance-radius)/speed*.9)
                if t>1 or best and t>best['fraction']:break
        return best

    @classmethod
    def from_binary(cls,folder,descriptor):
        triangles=[];mats=[];identities=[];asset_content={}
        for mesh in descriptor.get('collision',[]):
            spec=mesh['positions'];name=spec['path']
            if Path(name).name!=name:raise ValueError('Geometry asset paths must be basenames')
            raw=(Path(folder)/name).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=spec['sha256']:raise ValueError('Geometry positions SHA-256 mismatch')
            if len(raw)!=int(spec['triangles'])*9*4:raise ValueError('Geometry float/triangle count mismatch')
            asset_content[name]=raw
            values=array.array('f');values.frombytes(raw)
            if sys.byteorder!='little':values.byteswap()
            if not all(math.isfinite(x) for x in values):raise ValueError('Non-finite geometry')
            mat_spec=mesh.get('materials');material=None
            if mat_spec:
                if Path(mat_spec['path']).name!=mat_spec['path']:raise ValueError('Unsafe material path')
                material=(Path(folder)/mat_spec['path']).read_bytes()
                asset_content[mat_spec['path']]=material
                if hashlib.sha256(material).hexdigest()!=mat_spec['sha256'] or len(material)!=spec['triangles']:raise ValueError('Geometry material identity/count mismatch')
            basis=mesh.get('basis',[[1,0,0],[0,1,0],[0,0,1]]);offset=mesh.get('offset',[0,0,0])
            if len(basis)!=3 or any(len(row)!=3 for row in basis) or len(offset)!=3:raise ValueError('Invalid geometry transform')
            for j in range(0,len(values),9):
                tri=[]
                for k in (0,3,6):
                    v=values[j+k:j+k+3];tri.append(tuple(dot(row,v)+offset[i] for i,row in enumerate(basis)))
                if dot(cross(sub(tri[1],tri[0]),sub(tri[2],tri[0])),cross(sub(tri[1],tri[0]),sub(tri[2],tri[0])))>1e-18:
                    triangles.append(tuple(tri));mats.append(material[j//9] if material else None)
            identities.append({'positions':spec,'materials':mat_spec,'basis':basis,'offset':offset})
        if not triangles:raise ValueError('Empty geometry')
        scene=cls(triangles,mats,{'kind':'hash-verified-triangle-assets','map_id':descriptor['id'],
            'geometry_hash':descriptor.get('geometry_hash'),'assets':identities,'native_solver':False})
        scene.asset_content=asset_content;return scene


def primitive_scene(descriptor):
    triangles=[]
    def quad(a,b,c,d):triangles.extend([(a,b,c),(a,c,d)])
    for b in descriptor.get('boxes',[]):
        x0,x1=b['x']-b['w']/2,b['x']+b['w']/2;y0,y1=b['y']-b['d']/2,b['y']+b['d']/2;z0,z1=b['z'],b['z']+b['h']
        for a,c,d,e in [((x0,y0,z0),(x1,y0,z0),(x1,y0,z1),(x0,y0,z1)),((x1,y0,z0),(x1,y1,z0),(x1,y1,z1),(x1,y0,z1)),((x1,y1,z0),(x0,y1,z0),(x0,y1,z1),(x1,y1,z1)),((x0,y1,z0),(x0,y0,z0),(x0,y0,z1),(x0,y1,z1)),((x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1))]:quad(a,c,d,e)
    for r in descriptor.get('ramps',[]):
        x0,x1=r['x']-r['w']/2,r['x']+r['w']/2;y0,y1=r['y']-r['d']/2,r['y']+r['d']/2
        z0,z1=r['z0'],r['z1']
        if r['axis']=='x':quad((x0,y0,z0),(x1,y0,z1),(x1,y1,z1),(x0,y1,z0))
        else:quad((x0,y0,z0),(x1,y0,z0),(x1,y1,z1),(x0,y1,z1))
    return TriangleScene(triangles,identity={'kind':'recorded-boxes-and-ramp-tops','map_id':descriptor['id'],
        'geometry_hash':descriptor.get('geometry_hash'),'native_mesh_complete':False,'native_solver':False})
