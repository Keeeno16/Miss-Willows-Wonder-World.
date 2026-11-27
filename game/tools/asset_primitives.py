from pathlib import Path
import numpy as np, trimesh, json, math
from trimesh.visual.material import PBRMaterial
from trimesh.visual import TextureVisuals
from color_pipeline import recolor_glb
ROOT=Path(__file__).resolve().parents[1]
def model_path(name):
    folder = ROOT/'worlds/garden' if name == 'storybook_garden' else ROOT/'characters'/name
    folder.mkdir(parents=True, exist_ok=True)
    return folder/(name+'.glb')
def rgba(h):
    h=h.strip('#');return np.array([int(h[i:i+2],16) for i in (0,2,4)]+[255],dtype=np.uint8)
MATS={}
def material(h):
    if h not in MATS:MATS[h]=PBRMaterial(name='mat_'+h,baseColorFactor=rgba(h),metallicFactor=0.0,roughnessFactor=.86,doubleSided=False)
    return MATS[h]
def trans(v):
    m=np.eye(4);m[:3,3]=v;return m
class Model:
    def __init__(self,name):
        self.name=name;self.scene=trimesh.Scene(base_frame='Root');self.groups={};self.count=0
    def pivot(self,name,pos=(0,0,0),parent='Root',rot=None):
        m=trans(pos)
        if rot is not None:m=m@trimesh.transformations.euler_matrix(*rot)
        self.scene.graph.update(frame_to=name,frame_from=parent,matrix=m)
        return name
    def add(self,mesh,h,pos=(0,0,0),parent='Root',rot=None):
        mesh=mesh.copy();mesh.apply_translation(pos) if rot is None else mesh.apply_transform(trans(pos)@trimesh.transformations.euler_matrix(*rot))
        self.groups.setdefault((parent,h),[]).append(mesh)
    def ell(self,pos,size,h,parent='Root',rot=None,detail=2):
        m=trimesh.creation.icosphere(subdivisions=detail,radius=1);m.apply_scale(size);self.add(m,h,pos,parent,rot)
    def box(self,pos,size,h,parent='Root',rot=None):self.add(trimesh.creation.box(extents=size),h,pos,parent,rot)
    def cyl(self,pos,r,hgt,h,parent='Root',r2=None,rot=None):
        n=16;vs=[]
        for y,radius in [(-hgt/2,r),(hgt/2,r if r2 is None else r2)]:
            vs.extend([[radius*math.cos(i*math.tau/n),y,radius*math.sin(i*math.tau/n)] for i in range(n)])
        vs.extend([[0,-hgt/2,0],[0,hgt/2,0]])
        fs=[]
        for i in range(n):
            j=(i+1)%n;fs.extend([[i,j,n+i],[j,n+j,n+i],[2*n,j,i],[2*n+1,n+i,n+j]])
        m=trimesh.Trimesh(vs,fs,process=False);m.fix_normals();self.add(m,h,pos,parent,rot)
    def rod(self,a,b,r,h,parent='Root'):
        a=np.array(a);b=np.array(b);d=b-a;m=trimesh.creation.cylinder(radius=r,height=np.linalg.norm(d),sections=12)
        mat=trimesh.geometry.align_vectors([0,0,1],d/np.linalg.norm(d));mat[:3,3]=(a+b)/2;m.apply_transform(mat);self.add(m,h,parent=parent)
    def tube(self,pts,r,h,parent='Root'):
        for a,b in zip(pts,pts[1:]):self.rod(a,b,r,h,parent)
    def rings(self,profile,h,parent='Root',pleat=0):
        n=40;vs=[];fs=[]
        for y,rx,rz in profile:
            for i in range(n):
                a=i*math.tau/n;f=1+pleat*math.cos(a*10);vs.append([math.cos(a)*rx*f,y,math.sin(a)*rz*f])
        for j in range(len(profile)-1):
            for i in range(n):
                a=j*n+i;b=j*n+(i+1)%n;fs.extend([[a,b,a+n],[b,b+n,a+n]])
        vs.append([0,profile[0][0],0]);lo=len(vs)-1;vs.append([0,profile[-1][0],0]);hi=len(vs)-1
        for i in range(n):fs.extend([[lo,(i+1)%n,i],[hi,(len(profile)-1)*n+i,(len(profile)-1)*n+(i+1)%n]])
        m=trimesh.Trimesh(vs,fs,process=False);m.fix_normals();self.add(m,h,parent=parent)
    def finish(self):
        for (parent,h),meshes in self.groups.items():
            m=trimesh.util.concatenate(meshes);m.update_faces(m.area_faces > 1e-10);m.remove_unreferenced_vertices();m.visual=TextureVisuals(material=material(h));self.scene.add_geometry(m,node_name=parent+'_'+h,geom_name=parent+'_'+h,parent_node_name=parent)
        file=model_path(self.name);file.write_bytes(recolor_glb(self.scene.export(file_type='glb',include_normals=True), garden=self.name == 'storybook_garden'))
        print(self.name,'mesh groups',len(self.groups),'triangles',sum(len(g.faces) for g in self.scene.geometry.values()),'bytes',file.stat().st_size)
        return self.scene
