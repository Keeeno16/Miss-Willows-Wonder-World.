"""Build the original, reference-guided Miss Willow mesh (0.4.2).

The user's illustration guides hair, skin, glasses, expression and pink palette.
This is an editable stylized approximation, not a scan or a claim of exact likeness.
Run: python tools/build_miss_willow.py
Requires numpy and trimesh only; runtime Godot has no Python dependency.
"""
from __future__ import annotations
import math
import numpy as np
import trimesh
from asset_primitives import Model

SKIN = 'BF875F'
HAIR = '30221E'
HAIR_LIGHT = '443028'
HAIR_RIDGE = '4C352B'
CREAM = 'FFF1D7'
GOLD = 'E5B34F'
INK = '271B18'
PINK = 'C7477D'
ROSE = 'DE6293'
DRESS_DARK = 'A93462'


def smooth_path(points: list, count: int = 40) -> np.ndarray:
    """Centripetal-looking interpolated curve using a cardinal cubic spline."""
    p = np.asarray(points, dtype=float)
    padded = np.vstack((p[0], p, p[-1]))
    out = []
    for t in np.linspace(0, len(p) - 1, count):
        k = min(int(t), len(p) - 2)
        u = t - k
        a,b,c,d = padded[k:k+4]
        out.append(.5 * ((2*b) + (-a+c)*u + (2*a-5*b+4*c-d)*u*u + (-a+3*b-3*c+d)*u**3))
    return np.asarray(out)


def swept_tube(m: Model, pts: np.ndarray, radius, color: str,
               parent='Head', sides=8, capped=True):
    """One continuous surface per strand: no cylinder-joint artifacts."""
    pts = np.asarray(pts, dtype=float)
    rad = np.full(len(pts), radius) if np.isscalar(radius) else np.asarray(radius)
    tangent = np.gradient(pts, axis=0)
    if np.linalg.norm(pts[0]-pts[-1]) < 1e-7:
        tangent[0] = pts[1]-pts[-2]
        tangent[-1] = tangent[0]
    tangent /= np.maximum(np.linalg.norm(tangent, axis=1)[:,None], 1e-9)
    vertices = []
    previous = None
    for i,t in enumerate(tangent):
        ref = np.array([0.,0.,1.]) if abs(t[2]) < .88 else np.array([1.,0.,0.])
        u = np.cross(t, ref); u /= np.linalg.norm(u)
        if previous is not None and np.dot(u, previous) < 0: u = -u
        v = np.cross(t,u); previous=u
        for a in np.linspace(0, math.tau, sides, endpoint=False):
            vertices.append(pts[i] + rad[i]*(math.cos(a)*u+math.sin(a)*v))
    faces=[]
    for i in range(len(pts)-1):
        for j in range(sides):
            k=(j+1)%sides; a=i*sides+j; b=i*sides+k
            faces.extend([[a,b,a+sides],[b,b+sides,a+sides]])
    if capped:
        vertices.extend([pts[0], pts[-1]])
        for j in range(sides):
            k=(j+1)%sides
            faces.extend([[len(vertices)-2,k,j],[len(vertices)-1,(len(pts)-1)*sides+j,(len(pts)-1)*sides+k]])
    mesh=trimesh.Trimesh(vertices,faces,process=False)
    mesh.fix_normals()
    m.add(mesh,color,parent=parent)


def oval_loop(m,cx,cy,cz,rx,ry,r,color,parent='Head',tilt=0):
    pts=[]
    for a in np.linspace(0,math.tau,49):
        x=rx*math.cos(a);y=ry*math.sin(a)
        pts.append([cx+x*math.cos(tilt)-y*math.sin(tilt),cy+x*math.sin(tilt)+y*math.cos(tilt),cz])
    swept_tube(m,np.array(pts),r,color,parent,8,False)


def face_patch(m,points,color,parent='Head'):
    """A slightly domed colored patch, facing +Z, with closed backface."""
    points=np.asarray(points)
    center=np.mean(points,axis=0);center[2]+=0.012
    vv=np.vstack((center,points))
    faces=[[0,i+1,(i+1)%len(points)+1] for i in range(len(points))]
    mesh=trimesh.Trimesh(vv,faces,process=False)
    # Orient patch toward the camera/front rather than relying on inferred volume.
    if np.mean(mesh.face_normals[:,2])<0:mesh.invert()
    m.add(mesh,color,parent=parent)


def eye(m,side):
    x=side*.18; y=.052; z=.326
    eye_pivot=m.pivot('LeftEye' if side<0 else 'RightEye',(x,y,z),'Head')
    # Oval eyes with brown irises; less circular than the early prototype.
    m.ell((0,0,0),(.118,.092,.034),CREAM,eye_pivot,detail=2)
    m.ell((side*.006,-.001,.032),(.069,.076,.023),'70462C',eye_pivot,detail=2)
    m.ell((side*.006,.0,.052),(.043,.059,.014),INK,eye_pivot,detail=2)
    m.ell((-.022,.028,.063),(.020,.022,.009),'FFF9E8',eye_pivot,detail=1)
    m.ell((.026,-.028,.062),(.008,.009,.005),'FFF9E8',eye_pivot,detail=1)
    # Delicate upper lid and two outer lashes, attached to the blink pivot.
    pts=[[.113*math.cos(a),.089*math.sin(a),.024] for a in np.linspace(0,math.pi,19)]
    swept_tube(m,np.array(pts),.010,HAIR,eye_pivot,6)
    for j in range(2):
        m.rod((side*(.098-j*.014),.05+j*.015,.02),(side*(.126-j*.012),.078+j*.013,.023),.006,HAIR,eye_pivot)
    brow=smooth_path([(side*.07,.208,.305),(side*.18,.242,.308),(side*.29,.216,.255)],20)
    swept_tube(m,brow,np.linspace(.017,.024,20),'5C3A27','Head',8)


def glasses(m):
    p=m.pivot('Glasses',(0,0,0),'Head')
    # Closed softly angular cat-eye frames. No opaque lenses hiding the eyes.
    for side in [-1,1]:
        raw=[(.045,.140,.397),(.16,.177,.401),(.34,.197,.348),
             (.323,.029,.359),(.276,-.059,.377),(.125,-.071,.407),(.062,-.026,.406),(.045,.140,.397)]
        points=[[side*x,y,z] for x,y,z in raw]
        points=smooth_path(points,57)
        swept_tube(m,points,.017,GOLD,p,8)
        temple=smooth_path([(side*.335,.151,.352),(side*.415,.155,.23),(side*.452,.099,.01),(side*.435,.031,-.048)],24)
        swept_tube(m,temple,.014,GOLD,p,8)
    swept_tube(m,smooth_path([(-.052,.090,.403),(0,.116,.427),(.052,.090,.403)],15),.013,GOLD,p,8)


def hair(m):
    # Cap stays behind the forehead; ropes carry the silhouette and texture.
    m.ell((0,.246,-.135),(.445,.275,.335),HAIR,'Head',detail=3)
    m.ell((0,-.03,-.225),(.435,.43,.17),HAIR,'Head',detail=2)
    h=m.pivot('Twists',(0,0,0),'Head')
    rng=np.random.default_rng(4202)
    def twist(points,radius,seed):
        path=smooth_path(points,37)
        tang=np.gradient(path,axis=0);tang/=np.linalg.norm(tang,axis=1)[:,None]
        n=np.cross(tang,np.tile([0.,0.,1.],(len(path),1)))
        norm=np.linalg.norm(n,axis=1);n[norm<1e-5]=[1,0,0]
        n/=np.linalg.norm(n,axis=1)[:,None];b=np.cross(tang,n)
        t=np.linspace(0,1,len(path));phase=2*math.pi*(5.0+seed%2)*t+seed*.91
        taper=1-.52*np.clip((t-.8)/.2,0,1)
        # Main dark rope and a pair of continuous helical ridges.
        swept_tube(m,path,radius*.76*taper,HAIR,h,7)
        for j in range(2):
            angle=phase+j*math.pi
            pts=path+radius*.36*taper[:,None]*(np.cos(angle)[:,None]*n+np.sin(angle)[:,None]*b)
            swept_tube(m,pts,radius*.49*taper,HAIR_LIGHT if seed%4!=0 else HAIR_RIDGE,h,6)
    # Rear and side ropes drape down to the shoulders, varying in length.
    for i,ang in enumerate(np.linspace(.28,math.tau-.28,17)):
        x=math.sin(ang); z=-math.cos(ang)
        # Omit the central face sector; add deliberately swept front ropes below.
        if z>.65:continue
        yy=-.55-rng.uniform(0,.19)
        pts=[(.34*x,.36,-.10+.25*z),(.47*x,.18,-.08+.34*z),
             (.51*x,-.13,-.06+.34*z),(.54*x,-.40,-.01+.34*z),
             (.53*x+math.sin(i)*.04,yy,.04+.32*z)]
        twist(pts,.052+float(rng.uniform(0,.009)),i)
    # Crown twists sweep from a side part over the top and toward the temples.
    for i in range(5):
        zz=.21-i*.095
        twist([(.17,.40,zz),(.05,.49,zz),(-.18,.47,zz+.02),
               (-.39,.34,zz+.035),(-.47,.08,zz+.05),
               (-.49,-.29,zz+.025),(-.43,-.59-.02*i,zz+.055)],.051,61+i)
    # Front ropes sweep away from the face, rather than covering the glasses.
    for side in [-1,1]:
        for i in range(6):
            start=(-.11+.065*i if side<0 else .08+.044*i)
            pts=[(start,.40+.018*i,-.04-.04*i),
                 (side*.32,.36+.01*i,.06-.025*i),
                 (side*(.47+.025*i),.13,.11-.018*i),
                 (side*(.50+.022*i),-.19,.06+.025*i),
                 (side*(.49+.020*i),-.53-.04*(i%3),.12+.027*i),
                 (side*(.43+.025*i),-.67-.035*(i%2),.18+.013*i)]
            twist(pts,.047+float(rng.uniform(0,.008)),30+i+(10 if side>0 else 0))


def make_teacher():
    m=Model('miss_willow');root=m.pivot('Body')
    head=m.pivot('Head',(0,2.08,0),root)
    # Sculpt-like profile: softer cheeks, tapered chin and a flatter front plane.
    sphere=trimesh.creation.icosphere(subdivisions=4,radius=1)
    v=sphere.vertices.copy()
    taper=1-.19*np.clip((-v[:,1]-.15)/.85,0,1)
    v[:,0]*=.448*taper
    v[:,1]*=.474
    v[:,2]*=.352
    # Slight forward cheek fullness, without adding spherical cheek ornaments.
    v[:,2]+=np.exp(-((v[:,1]+.05)/.24)**2)*np.maximum(v[:,2],0)*.035
    sphere.vertices=v
    m.add(sphere,SKIN,parent=head)
    # Chin is part of the head surface, not an additional floating oval.
    for side in [-1,1]:
        m.ell((side*.434,-.04,0),(.077,.111,.061),SKIN,head)
        m.ell((side*.466,-.047,.043),(.027,.067,.025),'A56E4E',head)
        # Hoops sit forward of the rope curls and remain visible at game scale.
        oval_loop(m,side*.47,-.205,.16,.070,.111,.012,GOLD,head)
        m.ell((side*.464,-.091,.144),(.023,.025,.020),GOLD,head,detail=1)
        # Muted blush, integrated into the face volume.
        m.ell((side*.282,-.098,.265),(.075,.032,.021),'C78969',head,rot=(0,side*.35,0))
        eye(m,side)
    m.ell((0,-.043,.345),(.069,.083,.050),SKIN,head)
    m.ell((0,-.076,.378),(.071,.044,.040),'C58D61',head)
    for side in [-1,1]:m.ell((side*.037,-.093,.393),(.014,.008,.007),'9B603F',head,detail=1)
    # Smile strips hug the curved face; a strip avoids fan-triangulation seams.
    def front_z(x, y, offset):
        taper=1-.19*max(0,min(1,(-y/.474-.15)/.85))
        return .352*math.sqrt(max(.01,1-(x/(.448*taper))**2-(y/.474)**2)) + offset
    def smile_strip(width, top, bottom, color, offset):
        pts=[];fs=[]
        for x in np.linspace(-width,width,39):
            q=x/width
            for fn in (top,bottom):
                y=fn(q);pts.append([x,y,front_z(x,y,offset)])
        for i in range(38):
            j=2*i;fs.extend([[j,j+1,j+2],[j+1,j+3,j+2]])
        mesh=trimesh.Trimesh(pts,fs,process=False)
        if np.mean(mesh.face_normals[:,2])<0:mesh.invert()
        m.add(mesh,color,parent=head)
    smile_strip(.187,lambda q:-.155+.041*q*q,lambda q:-.254+.14*q*q,'71362A',.013)
    smile_strip(.174,lambda q:-.160+.045*q*q,lambda q:-.202+.086*q*q,'FFF7E2',.020)
    lip=[]
    for x in np.linspace(-.178,.178,29):
        q=x/.187;y=-.254+.14*q*q
        lip.append([x,y,front_z(x,y,.022)])
    swept_tube(m,np.asarray(lip),.012,'AC614D',head,8)
    glasses(m)
    hair(m)
    # Modest short-sleeve A-line teacher dress, in the reference's pink family.
    m.rings([(.34,.53,.325),(.37,.54,.33),(.62,.49,.315),(.93,.39,.273),
             (1.12,.30,.236),(1.31,.32,.24),(1.48,.345,.229),(1.60,.25,.18)],PINK,root,.018)
    m.rings([(.318,.52,.319),(.34,.533,.328),(.37,.54,.331)],DRESS_DARK,root,.018)
    m.ell((0,1.66,0),(.115,.15,.12),SKIN,root)
    # Peter Pan collar and small front placket; readable without noisy fabric.
    for side in [-1,1]:
        m.ell((side*.098,1.59,.178),(.105,.041,.075),CREAM,root,rot=(0,0,side*.24))

    m.rings([(1.08,.316,.249),(1.125,.307,.245)],DRESS_DARK,root)
    for yy in [1.49,1.38,1.27]:m.ell((0,yy,.248),(.018,.018,.011),GOLD,root,detail=1)
    # Gold pendant rests over the dress and the cream crossbody book satchel.
    swept_tube(m,smooth_path([(-.096,1.64,.14),(-.09,1.52,.25),(0,1.44,.271),(.09,1.52,.25),(.096,1.64,.14)],27),.006,GOLD,root,6)
    m.ell((0,1.433,.278),(.025,.034,.012),GOLD,root,detail=1)
    for x,y,z in [(-.25,.57,.287),(.28,.48,.285),(-.08,.80,.292)]:
        for a in np.linspace(0,math.tau,6,endpoint=False):m.ell((x+.030*math.cos(a),y+.030*math.sin(a),z),(.017,.021,.007),CREAM,root,detail=1)
        m.ell((x,y,z+.01),(.017,.017,.008),GOLD,root,detail=1)
    # Each shoulder remains an animation pivot compatible with the existing wave.
    for side,nm in [(-1,'LeftArm'),(1,'RightArm')]:
        arm=m.pivot(nm,(side*.355,1.48,0),root)
        m.ell((side*.035,-.115,0),(.122,.195,.123),ROSE,arm)
        m.cyl((side*.041,-.235,.005),.104,.057,PINK,arm)
        m.ell((side*.048,-.359,.018),(.068,.149,.071),SKIN,arm)
        m.ell((side*.048,-.499,.022),(.073,.085,.048),SKIN,arm)
        for j in range(4):
            xx=side*.048+(j-1.5)*.033
            m.ell((xx,-.556+(abs(j-1.5)*.012),.023),(.018,.052,.023),SKIN,arm,detail=1)
        m.ell((side*.111,-.493,.043),(.029,.053,.029),SKIN,arm,rot=(0,0,side*.37),detail=2)
        if side<0:
            m.cyl((side*.048,-.438,.018),.074,.022,GOLD,arm)
        leg=m.pivot('LeftLeg' if side<0 else 'RightLeg',(side*.19,.49,0),root)
        m.ell((0,-.15,0),(.082,.185,.085),SKIN,leg)
        m.ell((0,-.355,.071),(.115,.085,.181),'F2DCB9',leg)
        m.ell((0,-.402,.064),(.117,.029,.184),'856449',leg,detail=1)
        m.ell((0,-.348,.205),(.047,.019,.016),GOLD,leg,detail=1)
    # Reference-inspired practical cream satchel; dark strap diagonal on the front.
    bag=m.pivot('Satchel',(0,0,0),root)
    strap=smooth_path([(.24,1.57,.18),(.15,1.39,.27),(.01,1.16,.28),(-.19,.94,.30)],28)
    swept_tube(m,strap,.026,'473D36',bag,8)
    m.ell((-.22,.91,.32),(.188,.144,.057),'F3E5CC',bag,detail=2)
    m.box((-.22,.92,.348),(.28,.17,.035),'F3E5CC',bag)
    m.ell((-.22,.897,.384),(.135,.069,.013),'53463D',bag,detail=2)
    m.rod((-.31,.94,.398),(-.13,.94,.398),.006,GOLD,bag)
    return m.finish()


if __name__ == '__main__':
    make_teacher()
