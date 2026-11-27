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
SKIN='BD8A64';HAIR='3E281F';CREAM='FFF3DD';INK='2E2928';DRESS='658F89';PINK='D49783';GOLD='D8AC54'
def eyes(m,parent,spacing,y,z,scale=1):
    for side,nm in [(-1,'LeftEye'),(1,'RightEye')]:
        p=m.pivot(nm,(side*spacing,y,z),parent)
        m.ell((0,0,0),(.105*scale,.135*scale,.035*scale),CREAM,p)
        m.ell((0,-.002*scale,.029*scale),(.061*scale,.090*scale,.024*scale),INK,p)
        m.ell((-.021*scale,.038*scale,.052*scale),(.022*scale,.027*scale,.010*scale),'FFFFFF',p,detail=1)
def face(m,parent='Head',s=1):
    eyes(m,parent,.175*s,.045*s,.355*s,s)
    for side in [-1,1]:
        m.ell((side*.47*s,-.04*s,0),(.091*s,.12*s,.087*s),SKIN,parent)
        m.ell((side*.285*s,-.12*s,.30*s),(.092*s,.043*s,.035*s),PINK,parent)
        m.tube([(side*.09*s,.24*s,.32*s),(side*.17*s,.26*s,.315*s),(side*.26*s,.24*s,.29*s)],.019*s,HAIR,parent)
    m.ell((0,-.065*s,.39*s),(.063*s,.075*s,.067*s),SKIN,parent)
    pts=[[math.sin(a)*.17*s,-.14*s-math.cos(a)*.085*s,.358*s] for a in np.linspace(-1.05,1.05,12)]
    m.tube(pts,.014*s,'784533',parent)
def human(name,teacher):
    if teacher:
        from build_miss_willow import make_teacher
        return make_teacher()
    m=Model(name);root=m.pivot('Body');s=1 if teacher else .85
    # Each limb has an explicit shoulder/hip pivot for a true articulated walk cycle.
    yhead=2.02 if teacher else 1.35
    head=m.pivot('Head',(0,yhead,0),root)
    m.ell((0,0,0),(.46*s,.49*s,.37*s),SKIN,head,detail=3)
    face(m,head,s)
    # dark-brown swept hair cap; the face is left unobstructed, unlike v0.3.
    m.ell((0,.27*s,-.09*s),(.47*s,.28*s,.36*s),HAIR,head,detail=3)
    if teacher:
        m.ell((0,.02,-.25),(.43,.46,.20),HAIR,head)
        for side in [-1,1]:
            m.ell((side*.385,-.08,-.08),(.15,.41,.20),HAIR,head,rot=(0,0,side*.13))
            m.ell((side*.39,-.37,-.11),(.15,.18,.16),'4B3126',head)
        m.ell((-.13,.32,.22),(.30,.13,.12),HAIR,head,rot=(0,0,-.16))
        m.ell((.22,.28,.24),(.20,.11,.12),HAIR,head,rot=(0,0,.3))
        m.ell((.38,.18,.16),(.048,.048,.020),GOLD,head)
        # A-line teacher dress, rounded hem, modest cream collar and cardigan.
        m.rings([(.407,.578,.36),(.43,.58,.36),(.68,.49,.32),(1.03,.34,.255),(1.20,.30,.23),(1.48,.36,.24),(1.58,.29,.20)],DRESS,root,.025)
        m.rings([(.365,.57,.356),(.406,.582,.364)],CREAM,root,.025)
        m.ell((0,1.62,0),(.11,.15,.12),SKIN,root)
        for side in [-1,1]:
            m.ell((side*.22,1.36,.05),(.17,.30,.24),'E8C18E',root,rot=(0,0,-side*.1))
            m.ell((side*.10,1.57,.20),(.11,.045,.075),CREAM,root,rot=(0,0,side*.25))
            m.ell((side*.29,.76,.27),(.12,.095,.031),'83ABA0',root)
        for y in [1.42,1.30,1.18]:m.ell((0,y,.251),(.021,.021,.015),GOLD,root,detail=1)
        # Scattered little embroidered-looking daisies; meshes, not noisy textures.
        for x,y,z in [(-.26,.54,.31),(.27,.54,.31),(-.08,.88,.30),(.09,.63,.35)]:
            for a in np.linspace(0,math.tau,6,endpoint=False):m.ell((x+math.cos(a)*.037,y+math.sin(a)*.037,z),(.022,.025,.009),CREAM,root,detail=1)
            m.ell((x,y,z+.01),(.022,.022,.010),GOLD,root,detail=1)
    else:
        m.ell((-.10,.27,.18),(.29,.13,.14),HAIR,head)
        m.ell((0,.80,0),(.30,.36,.23),'DDA953',root)
        m.cyl((0,1.04,0),.16,.10,CREAM,root)
        m.box((0,.52,0),(.43,.20,.33),'567C8B',root)
        m.ell((0,.84,-.23),(.23,.26,.09),'D58A6D',root)
        m.ell((0,.84,.22),(.065,.065,.016),CREAM,root)
    for side,nm in [(-1,'LeftLeg'),(1,'RightLeg')]:
        leg=m.pivot(nm,(side*(.21 if teacher else .15),.52 if teacher else .48,0),root)
        length=.32 if teacher else .33
        m.ell((0,-length/2,0),(.092,length/2+.025,.10),SKIN if teacher else '567C8B',leg)
        m.ell((0,-length,.075),(.13,.095,.20),'5B3D32' if teacher else 'F5E4C9',leg)
        m.ell((0,-length-.05,.075),(.13,.04,.195),'D9CBB5',leg,detail=1)
    for side,nm in [(-1,'LeftArm'),(1,'RightArm')]:
        arm=m.pivot(nm,(side*(.37 if teacher else .30),1.46 if teacher else .98,0),root)
        m.ell((side*.035,-.16,0),(.125 if teacher else .105,.22,.125),'E8C18E' if teacher else 'DDA953',arm)
        m.ell((side*.055,-.40,.015),(.075,.16,.08),SKIN,arm)
        m.ell((side*.06,-.54,.025),(.08,.105,.067),SKIN,arm)
        m.ell((side*.11,-.50,.07),(.04,.06,.035),SKIN,arm,detail=1)
    return m.finish()
def animal(kind):
    m=Model(kind);p=m.pivot('Body')
    if kind=='bunny':
        coat='E8DAC6';m.ell((0,.38,0),(.31,.37,.37),coat,p)
        m.ell((0,.40,.27),(.23,.27,.13),CREAM,p)
        h=m.pivot('Head',(0,.83,.10),p);m.ell((0,0,0),(.29,.27,.26),coat,h)
        for side in [-1,1]:
            e=m.pivot('Ear'+str(side),(side*.15,.19,0),h,rot=(0,0,-side*.12))
            m.ell((0,.28,0),(.085,.36,.067),coat,e)
            m.ell((0,.29,.055),(.047,.28,.021),'D49A96',e)
            m.ell((side*.23,.13,.20),(.16,.12,.23),coat,p)
            m.ell((side*.12,.02,.235),(.043,.06,.026),INK,h)
            m.ell((side*.12-.012,.045,.254),(.012,.016,.008),CREAM,h,detail=1)
            m.ell((side*.08,-.105,.23),(.095,.065,.045),CREAM,h)
        m.ell((0,-.065,.27),(.041,.029,.025),'BC7F7C',h)
        tail=m.pivot('Tail',(0,.38,-.36),p);m.ell((0,0,0),(.13,.13,.13),CREAM,tail)
    elif kind=='fox':
        coat='CC7844';m.ell((0,.39,0),(.29,.34,.44),coat,p)
        h=m.pivot('Head',(0,.79,.19),p);m.ell((0,0,0),(.34,.27,.27),coat,h)
        for side in [-1,1]:
            m.cyl((side*.22,.30,-.04),.13,.38,coat,h,r2=0,rot=(0,0,-side*.20))
            m.cyl((side*.22,.28,.013),.073,.23,'784D43',h,r2=0,rot=(0,0,-side*.20))
            m.ell((side*.15,-.105,.215),(.185,.11,.08),CREAM,h,rot=(0,0,side*.2))
            m.ell((side*.13,.045,.245),(.044,.057,.027),INK,h)
            m.ell((side*.14,.06,.267),(.011,.014,.01),CREAM,h,detail=1)
            for z in [-.21,.24]:m.ell((side*.22,.12,z),(.10,.14,.15),'714632',p)
        m.ell((0,-.06,.30),(.048,.034,.032),INK,h)
        t=m.pivot('Tail',(.14,.30,-.3),p,rot=(0,-.2,-.2))
        m.ell((.20,.14,-.33),(.20,.22,.46),coat,t,rot=(0,-.35,0))
        m.ell((.34,.25,-.68),(.16,.16,.20),CREAM,t)
    else:
        m.ell((0,.64,0),(.23,.31,.25),'5B9C9B',p)
        m.ell((0,.64,.18),(.16,.23,.10),'E3C37C',p)
        h=m.pivot('Head',(0,.96,.025),p);m.ell((0,0,0),(.23,.23,.22),'67ABA7',h)
        for side in [-1,1]:
            m.ell((side*.11,.02,.19),(.052,.065,.028),CREAM,h)
            m.ell((side*.11,.015,.212),(.024,.038,.012),INK,h)
            w=m.pivot('Wing'+str(side),(side*.20,.69,0),p)
            m.ell((side*.025,-.03,-.04),(.085,.24,.17),'47778A',w,rot=(.25,0,-side*.2))
            m.rod((side*.08,.36,0),(side*.08,.25,.04),.025,'9F6C3F',p)
            for k in [-1,1]:m.rod((side*.08,.25,.04),(side*.08+k*.05,.24,.14),.018,'9F6C3F',p)
        m.cyl((0,-.04,.265),.07,.18,GOLD,h,r2=.0,rot=(math.pi/2,0,0))
        t=m.pivot('Tail',(0,.48,-.18),p);m.ell((0,-.05,-.11),(.09,.16,.19),'47778A',t,rot=(-.6,0,0))
        m.rod((-.45,.21,0),(.45,.21,0),.07,'8C6446')
        m.rod((0,0,0),(0,.2,0),.055,'8C6446')
    return m.finish()
SCENES={n:human(n,n=='miss_willow') for n in ['miss_willow','child']}
for n in ['bunny','bird','fox']:SCENES[n]=animal(n)
# Environment geometry is merged per material, not thousands of individual draw calls.
m=Model('storybook_garden');rng=np.random.default_rng(27)
GROUND='8AB387';PATH='E5CEA7';WOOD='A47650';LEAF=['659967','77A273','90B68A','A8BD83']
m.box((0,-.35,0),(80,.6,80),GROUND)
# Intersecting paths and a welcoming round plaza, all above ground.
m.box((0,-.017,-6),(3.6,.08,36),PATH)
m.box((0,-.012,-4),(19,.08,3.2),PATH)
m.cyl((0,-.005,-4),5.0,.08,PATH)
for z in np.arange(-20,9,1.65):
    for x in [-1.92,1.92]:m.ell((x,.014,z),(.17,.09,.30),'C2B496',detail=1)
# Hills beyond the fenced playable garden.
for i in range(14):
    a=i*math.tau/14;x=math.sin(a)*32;z=math.cos(a)*32
    m.ell((x,-.5,z),(8,3.2+rng.random()*3,7),LEAF[i%4],detail=2)
# Storybook cottage: gables, trim, porch, arched doorway, flower boxes.
def cottage(x,z,col,roofcol,sc=1):
    p=m.pivot('Cottage'+str(x),(x,0,z));s=sc
    m.box((0,1.6*s,0),(4.7*s,3.2*s,3.5*s),col,p)
    m.box((0,.15*s,.15*s),(5.1*s,.30*s,4.0*s),'CFBE9B',p)
    for a in [-1,1]:
        m.box((a*1.30*s,3.83*s,0),(2.95*s,.22*s,4.2*s),roofcol,p,rot=(0,0,-a*.46))
        m.rod((0,4.47*s,2.12*s),(a*2.7*s,3.22*s,2.12*s),.09*s,CREAM,p)
    verts=np.array([[-2.35,3.2,1.75],[2.35,3.2,1.75],[0,4.36,1.75],[-2.35,3.2,-1.75],[2.35,3.2,-1.75],[0,4.36,-1.75]])*s
    faces=[[0,1,2],[5,4,3],[0,3,4],[0,4,1],[2,1,4],[2,4,5],[0,2,5],[0,5,3]]
    mesh=trimesh.Trimesh(verts,faces);mesh.fix_normals();m.add(mesh,col,parent=p)
    m.box((1.6*s,4.15*s,-.6*s),(.5*s,1.3*s,.65*s),'BC9078',p)
    m.box((1.6*s,4.82*s,-.6*s),(.65*s,.15*s,.80*s),CREAM,p)
    for side in [-1,1]:
        m.box((side*2.28*s,1.6*s,1.79*s),(.16*s,3.1*s,.15*s),CREAM,p)
        m.box((side*1.37*s,1.9*s,1.78*s),(1.02*s,1.15*s,.13*s),'547F82',p)
        m.box((side*1.37*s,1.9*s,1.87*s),(.07*s,1.25*s,.06*s),CREAM,p)
        m.box((side*1.37*s,1.9*s,1.87*s),(1.14*s,.07*s,.06*s),CREAM,p)
        for h in [1.28,2.53]:m.box((side*1.37*s,h*s,1.84*s),(1.2*s,.10*s,.16*s),CREAM,p)
        for dx in [-.59,.59]:m.box(((side*1.37+dx)*s,1.9*s,1.84*s),(.09*s,1.22*s,.14*s),CREAM,p)
        m.box((side*1.37*s,1.05*s,1.98*s),(1.23*s,.34*s,.45*s),WOOD,p)
        for dx in [-.4,0,.4]:
            m.ell(((side*1.37+dx)*s,1.29*s,2.03*s),(.23*s,.17*s,.21*s),'67906A',p)
            m.ell(((side*1.37+dx)*s,1.44*s,2.03*s),(.09*s,.08*s,.09*s),['DCAB87','C6B0CA','E9D287'][int((dx+.4)*5)%3],p,detail=1)
    m.box((0,1.0*s,1.81*s),(.85*s,1.8*s,.15*s),'698E87',p)
    m.ell((0,1.84*s,1.81*s),(.425*s,.40*s,.085*s),'698E87',p)
    arc=[(.52*math.cos(a)*s,(1.82+.48*math.sin(a))*s,1.91*s) for a in np.linspace(0,math.pi,20)]
    m.tube(arc,.07*s,CREAM,p)
    for a in [-1,1]:m.rod((a*.52*s,.15*s,1.91*s),(a*.52*s,1.82*s,1.91*s),.07*s,CREAM,p)
    m.ell((.26*s,1.0*s,1.92*s),(.055*s,.055*s,.045*s),GOLD,p)
    m.box((0,.10*s,2.05*s),(1.8*s,.22*s,.70*s),'D9CCAD',p)
    # attic round window
    m.ell((0,3.55*s,1.80*s),(.38*s,.38*s,.08*s),CREAM,p)
    m.ell((0,3.55*s,1.88*s),(.29*s,.29*s,.035*s),'658E91',p)
    m.box((0,3.55*s,1.93*s),(.045*s,.6*s,.04*s),CREAM,p)
    m.box((0,3.55*s,1.93*s),(.6*s,.045*s,.04*s),CREAM,p)
    m.box((0,2.85*s,1.92*s),(2.25*s,.36*s,.17*s),'496F63',p)
cottage(-6.8,-6.8,'F0D8AE','AA7065',1.05)
cottage(7.7,-15.8,'D5C8DD','668D87',.90)
# Garden trees, curved trunks, clustered canopies in several silhouettes.
def tree(x,z,size,seed):
    p=m.pivot('Tree'+str(seed),(x,0,z));rr=np.random.default_rng(seed)
    m.rod((0,0,0),(.10*size,2.7*size,0),.18*size,WOOD,p)
    for side in [-1,1]:m.rod((0,1.6*size,0),(side*.75*size,2.65*size,.10),.09*size,WOOD,p)
    for dx,dy,dz in [(0,3.1,0),(-.65,2.8,.20),(.65,2.9,0),(.1,3.7,-.10),(-.15,3.0,-.6)]:
        r=.85+rr.random()*.15;m.ell((dx*size,dy*size,dz*size),(r*size,r*.9*size,r*size),LEAF[int(rr.integers(0,4))],p,detail=2)
    m.ell((0,.11,0),(.95*size,.20,.85*size),'7EA57B',p)
for i,(x,z,s) in enumerate([(-11,3,1.12),(10,3,.9),(-12,-8,1.2),(13,-7,1.05),(-10,-19,1.15),(1,-23,1.35),(11,-24,1.05),(-4,-24,.9),(-18,-2,1.5),(19,-17,1.6),(-20,-24,1.7),(20,1,1.7)]):tree(x,z,s,100+i)
# Fences and an entry arch; keep the central path unobstructed.
for z in [11,-23]:
    for lo,hi in [(-13,-2.5),(2.5,13)]:
        for x in np.arange(lo,hi,.9):
            m.cyl((x,.65,z),.075,1.3,'E7D5B2');m.ell((x,1.30,z),(.08,.08,.08),CREAM,detail=1)
        for y in [.40,.91]:m.rod((lo,y,z),(hi,y,z),.065,'E7D5B2')
for x in [-14,14]:
    for z in np.arange(-23,11,.95):m.cyl((x,.57,z),.07,1.14,'E7D5B2')
    for y in [.37,.85]:m.rod((x,y,-23),(x,y,11),.06,'E7D5B2')
for x in [-2.4,2.4]:m.cyl((x,1.55,10.7),.12,3.1,WOOD)
m.box((0,3.0,10.7),(5.1,.24,.22),WOOD)
# Pond, river stones, stepping stones and a reading nook.
m.ell((7,.02,-5),(2.65,.11,1.8),'B5C1A1')
m.ell((7,.09,-5),(2.3,.06,1.48),'76BFC0')
for a in np.linspace(0,math.tau,18,endpoint=False):m.ell((7+math.cos(a)*2.5,.14,-5+math.sin(a)*1.65),(.29,.19,.25),'CDC7AC',detail=1)
for x,z in [(6,-4.8),(7.9,-5.4),(7.4,-4.2)]:m.ell((x,.18,z),(.23,.015,.18),'65916A',detail=1)
for side in [-1,1]:
    m.box((side*5,.58,2.3),(2.3,.16,.65),WOOD)
    for x in [-.85,.85]:m.box((side*5+x,.27,2.3),(.12,.55,.52),'65816C')
    m.box((side*5,.98,2.0),(2.3,.45,.12),WOOD)
# Garden patches. Static flowers, leaves & stones are batched by material.
for x,z in [(-4,1),(4,0),(-10,-11),(10,-11),(-4,-15),(4,-19),(-11,7),(10,7)]:
    m.ell((x,0,z),(1.25,.18,.85),'739B73',detail=2)
    for j in range(12):
        xx=x+rng.uniform(-1.1,1.1);zz=z+rng.uniform(-.65,.65);h=rng.uniform(.20,.48)
        m.rod((xx,.04,zz),(xx,h,zz),.018,'557C58')
        col=['F2DC90','E9B5A6','B8A1C8'][j%3]
        for a in np.linspace(0,math.tau,5,endpoint=False):m.ell((xx+math.cos(a)*.07,h,zz+math.sin(a)*.07),(.065,.025,.065),col,detail=1)
        m.ell((xx,h+.025,zz),(.042,.029,.042),GOLD,detail=1)
for i in range(80):
    x=rng.uniform(-13,13);z=rng.uniform(-22,9)
    if abs(x)<2.7 or (abs(z+4)<2.5) or (abs(x+6.8)<3 and abs(z+6.8)<3) or (abs(x-7.7)<3 and abs(z+15.8)<3) or (abs(x-7)<3 and abs(z+5)<2):continue
    for dx in [-.08,0,.09]:m.ell((x+dx,.12,z),(.035,.15,.04),'729C70',rot=(0,0,dx*4),detail=1)
# Little sign boards and book stacks
for x,z in [(-3.6,-1.0),(3.2,-9.7),(-3.6,-16.0)]:
    m.cyl((x,.57,z),.055,1.14,WOOD);m.box((x,1.06,z),(.95,.34,.13),'EAD8B0')
for i,col in enumerate(['B596B1','DCA675','759AA1']):m.box((-4.9,.73+i*.095,2.3),(.50,.085,.35),col,rot=(0,i*.13,0))
SCENES['storybook_garden']=m.finish()
