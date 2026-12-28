"""3D 관절 모형: 투구 폼·스윙 폼을 시간으로 계산해 어떤 시점에서든 그린다. 좌표(ft): x +1루쪽, y +마운드쪽, z 위"""
import math,numpy as np,cairocffi as cairo
from scipy.interpolate import PchipInterpolator as PC
V=lambda *a:np.array(a,float); nrm=lambda v:v/(np.linalg.norm(v)+1e-9); D=math.radians
class Cam:
    def __init__(s,pos,tgt=None,f=1757,cy=960,cx=540):
        s.p=V(*pos); s.f,s.cx,s.cy=f,cx,cy; F=nrm(V(*tgt)-s.p) if tgt is not None else V(0,1,0); X=nrm(np.cross(F,V(0,0,1))); s.R=np.array([X,np.cross(X,F),F])
    def to(s,q): return s.R@(np.asarray(q,float)-s.p)
    def pj(s,q):
        a=s.to(q); w=max(a[2],.05); return s.cx+s.f*a[0]/w,s.cy-s.f*a[1]/w,s.f/w,a[2]
class K:                                  # 시간표 -> 부드러운 값
    def __init__(s,rows): t=[r[0] for r in rows]; s.f=PC(t,np.array([r[1:] for r in rows],float)); s.a,s.b=t[0],t[-1]
    def __call__(s,t): return s.f(min(s.b,max(s.a,t)))
def ik(a,b,l1,l2,pole):                    # 관절 두 개짜리 팔·다리
    d=b-a; L=np.linalg.norm(d); L2=min(L,(l1+l2)*.999); u=d/(L+1e-9); c=(l1*l1+L2*L2-l2*l2)/(2*l1*L2); h=l1*math.sqrt(max(0,1-c*c)); p=pole-u*(pole@u); return a+u*l1*c*(L/L2)+nrm(p)*h
face=lambda deg:V(math.cos(D(deg)),math.sin(D(deg)),0)
def torso(pel,ph,ps,lean,wid=(.42,.68),hh=1.62):
    F,S=face(ph),face(ps); left=lambda f:V(-f[1],f[0],0); up=nrm(V(*lean)); ch=pel+up*hh; return dict(pel=pel,ch=ch,hipL=pel+left(F)*wid[0],hipR=pel-left(F)*wid[0],shL=ch+left(S)*wid[1],shR=ch-left(S)*wid[1],F=F,S=S,up=up)
# ---------- 타자(좌타) : 시간 0 = 배트가 홈플레이트와 직각이 되는 순간 ----------
AZ=K([(-1.2,-62,58),(-.5,-66,60),(-.20,-72,48),(-.15,-78,36),(-.10,-94,12),(-.05,-126,-12),(-.02,-157,-22),(0,-180,-25),(.02,-208,-23),(.05,-252,-12),(.10,-318,8),(.18,-390,24),(.35,-440,12),(.8,-452,4)])
HND=K([(-1.2,3.05,-1.05,5.15),(-.5,3.1,-1.35,5.15),(-.20,3.15,-1.55,5.2),(-.15,3.1,-1.4,5.05),(-.10,2.85,-.9,4.65),(-.05,2.4,0,4.2),(0,0,0,0)])
AFT=K([(0,0,0,0),(.03,.45,.45,.05),(.08,1.1,.35,.6),(.18,1.75,-.5,1.35),(.35,1.8,-1.2,1.55),(.8,1.8,-1.3,1.5)])
YP=K([(-1.2,182,184),(-.5,190,196),(-.20,184,196),(-.12,160,184),(-.05,122,146),(0,98,116),(.05,82,88),(.15,66,50),(.35,58,30),(.8,58,28)])
PEL=K([(-1.2,3.35,-.1,3.05),(-.5,3.35,-.45,3.05),(-.20,3.3,.05,2.95),(-.05,3.25,.45,2.9),(0,3.25,.55,2.92),(.3,3.25,.7,3.0),(.8,3.25,.7,3.0)])
FTR=K([(-1.2,3.05,.95,.15),(-.62,3.0,.9,.2),(-.42,3.0,.85,1.0),(-.24,2.95,1.75,.15),(.8,2.95,1.75,.15)])
SW_KEYS=dict(배트="AZ",손="HND",따라돌기="AFT",몸통="YP",골반="PEL",앞발="FTR"); SW_WID=dict(배트=2,손=3,따라돌기=3,몸통=2,골반=3,앞발=3)
def swing_set(d):
    """선수별 스윙폼(데이터/스윙폼_*.json)을 넣는다. 공이 맞는 순간(-0.05~0.05초)의 배트는 타격 계산에 쓰이므로 바꿀 수 없다"""
    for k,v in d.items():
        if k not in SW_KEYS: continue
        t=[r[0] for r in v]; old=globals()[SW_KEYS[k]]
        if any(len(r)!=SW_WID[k]+1 or any(x is None for x in r) for r in v): raise SystemExit(f"[스윙폼] {k}: 칸 수가 {SW_WID[k]+1}개가 아니거나 빈칸이 있다. 모르는 값은 기본값을 그대로 둔다")
        if any(b<=a for a,b in zip(t,t[1:])): raise SystemExit(f"[스윙폼] {k}: 시각이 앞에서 뒤로 커져야 한다")
        if t[0]>old.a or t[-1]<old.b: raise SystemExit(f"[스윙폼] {k}: {old.a}초부터 {old.b}초까지 모두 있어야 한다")
        new=K(v)
        if k=="배트" and max(np.abs(new(x)-old(x)).max() for x in np.arange(-.05,.0501,.005))>3: raise SystemExit("[스윙폼] 배트: -0.05초부터 0.05초까지는 기본값을 그대로 둬야 한다")
        if k in("손","따라돌기") and np.abs(new(0.)).max()>1e-6: raise SystemExit(f"[스윙폼] {k}: 0초 줄은 0, 0, 0 이어야 한다")
        globals()[SW_KEYS[k]]=new
class Batter:
    def __init__(s,barrel=(-.1,1.9,2.6),scale=1.,swing=True):   # barrel: 0초에 배트 중심이 있을 자리
        s.sc,s.sw=scale,swing; a,e=AZ(0); s.hc=V(*barrel)-s.bd(a,e)*2.25
    bd=staticmethod(lambda a,e:V(math.cos(D(e))*math.cos(D(a)),math.cos(D(e))*math.sin(D(a)),math.sin(D(e))))
    def pose(s,t):
        t=t*s.sc if t>-.2*1 else t
        if not s.sw: t=min(t,-.17)
        a,e=AZ(t); B=s.bd(a,e)
        if t<=-.05: H=HND(t)
        elif t<=0: u=(t+.05)/.05; H=HND(-.05)*(1-u)+s.hc*u
        else: H=s.hc+AFT(t)
        ph,ps=YP(t); T=torso(PEL(t),ph,ps,(-.16,.03 if t<-.1 else -.10,1)); T.update(H=H,B=B,fR=FTR(t),fL=V(3.15,-1.15,.15 if t<-.1 else min(.45,.15+(t+.1)*3)),t=t); T["head"]=T["ch"]+V(-.12,.12 if t<0 else .05,.72); T["look"]=nrm(V(-.55,1,-.05 if t<-.1 else -.35)); ls=V(-T["S"][1],T["S"][0],0); T["poL"]=nrm(V(0,0,-1)+ls*.34-T["F"]*.04); T["poR"]=nrm(V(0,0,-1)-ls*.10+T["F"]*.16); return T
    def tip(s,t): q=s.pose(t); return q["H"]+q["B"]*2.75
# ---------- 투수(우투) : 시간 0 = 공을 놓는 순간 ----------
class Pitcher:
    def __init__(s,rel):
        rx,ry,rz=rel; s.rel=V(*rel)
        s.pel=K([(-1.6,.1,60.2,3.35),(-1.1,.1,60.3,3.35),(-.75,.1,60.2,3.4),(-.35,0,58.2,2.95),(-.12,-.1,56.2,2.65),(0,-.1,55.4,2.65),(.2,.1,54.5,2.75),(.6,.2,53.9,3.1),(1.5,.2,53.7,3.2)])
        s.y=K([(-1.6,180,180),(-1.1,184,186),(-.75,192,200),(-.35,190,200),(-.15,232,196),(-.06,262,238),(0,276,284),(.12,290,318),(.35,292,320),(1.5,275,285)])
        s.l=K([(-1.6,0,0),(-.75,0,.08),(-.35,0,.1),(-.12,.05,.02),(0,.28,-.42),(.12,.3,-.85),(.35,.2,-.8),(.8,0,-.25),(1.5,0,-.15)])
        s.r=K([(-1.6,-.65,59.7,4.3),(-1.1,-.65,59.7,4.5),(-.75,-.7,59.7,4.9),(-.5,-.5,60.4,3.9),(-.32,-.9,60.3,4.5),(-.16,-1.3,58.1,5.7),(-.07,-1.75,56.2,6.0),(0,rx,ry,rz),(.06,rx+.75,ry-.8,rz-1.0),(.14,.7,ry-.3,2.7),(.3,1.5,53.4,2.2),(.8,.6,52.9,3.4),(1.5,.3,52.8,3.5)])
        s.g=K([(-1.6,-.65,59.6,4.35),(-1.1,-.65,59.6,4.55),(-.75,-.7,59.6,4.95),(-.5,-.4,58.2,4.7),(-.32,-.2,55.8,4.7),(-.16,.2,54.2,4.5),(0,.9,54.3,4.1),(.3,1.0,54.6,3.6),(1.5,.6,52.9,3.6)])
        s.fl=K([(-1.6,.1,59.1,.15),(-1.15,.1,59.1,.15),(-.75,-.35,59.4,2.6),(-.45,0,57.3,1.6),(-.2,.05,54.3,.35),(-.14,.05,53.9,.15),(1.5,.05,53.9,.15)])
        s.fr=K([(-1.6,.1,60.4,.15),(-.2,.1,60.4,.15),(-.05,.1,59.4,.5),(.12,-.3,57.6,1.5),(.35,-1.0,55.6,1.3),(.7,-1.1,53.6,.15),(1.5,-1.1,53.6,.15)])
    def pose(s,t):
        lx,ly=s.l(t); ph,ps=s.y(t); T=torso(s.pel(t),ph,ps,(lx,ly,1),hh=1.72); T.update(R=s.r(t),G=s.g(t),fL=s.fl(t),fR=s.fr(t),t=t); T["head"]=T["ch"]+T["up"]*.35+V(0,-.1,.42); T["look"]=V(0,-1,-.06); return T
# ---------- 그리기 ----------
def lit(c,k): return tuple(max(0,min(1,v*k/255)) for v in c)
class Art:
    def __init__(s,arr): h,w=arr.shape[:2]; s.a=arr; s.s=cairo.ImageSurface(cairo.FORMAT_ARGB32,w,h,data=memoryview(arr.reshape(-1)),stride=w*4); s.c=cairo.Context(s.s)
    def cap(s,cam,a,b,ra,rb,col):                                     # 원통형 팔다리
        xa,ya,ka,za=cam.pj(a); xb,yb,kb,zb=cam.pj(b)
        if za<.25 or zb<.25: return
        ra,rb=max(1.2,ra*ka),max(1.2,rb*kb); dx,dy=xb-xa,yb-ya; L=math.hypot(dx,dy); c=s.c
        th=math.atan2(dy,dx) if L>1e-6 else 0; ph=math.acos(max(-1,min(1,(ra-rb)/L))) if L>abs(ra-rb) else (0 if rb>ra else math.pi); nx,ny=-math.sin(th),math.cos(th)
        if nx*-.6+ny*-.8<0: nx,ny=-nx,-ny
        r=max(ra,rb); mx,my=(xa+xb)/2,(ya+yb)/2; g=cairo.LinearGradient(mx+nx*r,my+ny*r,mx-nx*r,my-ny*r); g.add_color_stop_rgb(0,*lit(col,1.12)); g.add_color_stop_rgb(.3,*lit(col,1.2)); g.add_color_stop_rgb(.62,*lit(col,.86)); g.add_color_stop_rgb(1,*lit(col,.46))
        c.new_path()
        if L<=abs(ra-rb): c.arc(xa if ra>rb else xb,ya if ra>rb else yb,r,0,2*math.pi)
        else: c.arc(xa,ya,ra,th+ph,th-ph+2*math.pi); c.arc(xb,yb,rb,th-ph,th+ph); c.close_path()
        c.set_source(g); c.fill()
    def sph(s,cam,p,r,col,sy=1.):
        x,y,k,z=cam.pj(p); r*=k
        if z<.25: return
        c=s.c; c.save(); c.translate(x,y); c.scale(1,sy); g=cairo.RadialGradient(-r*.35,-r*.45,r*.1,0,0,r); g.add_color_stop_rgb(0,*lit(col,1.35)); g.add_color_stop_rgb(.55,*lit(col,.98)); g.add_color_stop_rgb(1,*lit(col,.45)); c.set_source(g); c.arc(0,0,r,0,2*math.pi); c.fill(); c.restore()
    def shadow(s,cam,p,rx,ry,a=.42):
        q=[cam.pj((p[0]+rx*math.cos(t),p[1]+ry*math.sin(t),0)) for t in np.linspace(0,2*math.pi,28)]
        if min(k[3] for k in q)<.5: return
        s.c.new_path(); [s.c.line_to(k[0],k[1]) for k in q]; s.c.close_path(); s.c.set_source_rgba(0,0,0,a); s.c.fill()
    def poly(s,pts,col,a=1.,line=None):
        s.c.new_path(); [s.c.line_to(*p) for p in pts]; 
        if line: s.c.set_line_width(line); s.c.set_line_join(cairo.LINE_JOIN_ROUND); s.c.set_line_cap(cairo.LINE_CAP_ROUND); s.c.set_source_rgba(*lit(col,1),a); s.c.stroke()
        else: s.c.close_path(); s.c.set_source_rgba(*lit(col,1),a); s.c.fill()
SKIN=(214,164,128)
def parts(T,kit,skip=()):
    """(깊이용 점, 그리기 인자) 목록"""
    P=[]; add=lambda *q,n="":None if n in skip else P.append(q)
    j,pn,cp,gl=kit["jersey"],kit["pants"],kit["cap"],kit["glove"]; F=T["F"]; out=lambda foot,hip:F*1.0+nrm(foot-hip)*.05+V(0,0,.1)
    for f,h,sd in((T["fL"],T["hipL"],1),(T["fR"],T["hipR"],-1)):
        an=f+V(0,0,.2); kn=ik(h,an,1.62,1.55,out(f,h)); add("c",h,kn,.36,.25,pn,n="leg"); add("c",kn,an,.25,.15,pn,n="leg"); toe=kit["toe"]; add("c",an-V(0,0,.12),an+V(*toe)*.62-V(0,0,.17),.16,.13,(26,26,32),n="leg")
    add("c",T["pel"],T["pel"]+T["up"]*.55,.52,.5,pn if kit.get("belt",1)==0 else j,n="body"); add("c",T["pel"]-T["up"]*.05,T["pel"]+T["up"]*.12,.52,.52,pn,n="body"); add("c",T["pel"]+T["up"]*.6,T["ch"]-T["up"]*.12,.5,.6,j,n="body"); add("c",T["shL"]-T["up"]*.02,T["shR"]-T["up"]*.02,.33,.33,j,n="body")
    lk=T["look"]; hd=T["head"]; sd=nrm(np.cross(lk,V(0,0,1))); add("c",T["ch"]+V(0,0,.12),hd,.17,.17,SKIN,n="head"); add("s",hd,.36,SKIN,1.12,n="head"); add("s",hd+V(0,0,.17)-lk*.03,.385,cp,.86,-.45,n="head"); vz=hd+lk*.43+V(0,0,.13); add("c",vz-sd*.17,vz+sd*.17,.085,.085,cp,-.5,n="head")
    if "H" in T:
        B,H=T["B"],T["H"]; hb,hf=H-B*.12,H+B*.22          # 좌타: 왼손이 위
        for sh,hd2,pl in((T["shL"],hf,V(.4,-.6,-1)),(T["shR"],hb,V(-.3,.5,-1))):
            el=ik(sh,hd2,1.05,1.0,pl); add("c",sh,el,.26,.2,j,n="arm"); add("c",el,hd2,.17,.13,kit.get("sleeve",SKIN),n="arm"); add("s",hd2,.17,gl,1.,n="arm")
        add("c",H-B*.32,H+B*1.0,.055,.06,(196,148,92),n="bat"); add("c",H+B*1.0,H+B*1.7,.06,.105,(204,156,98),n="bat"); add("c",H+B*1.7,H+B*2.68,.108,.108,(210,162,104),n="bat")
    else:
        for sh,hd2,pl,g in((T["shR"],T["R"],V(-.8,.4,-.5) if T["t"]>-.4 else V(-.3,.3,-1),0),(T["shL"],T["G"],V(.5,-.2,-1),1)):
            el=ik(sh,hd2,1.12,1.08,pl); add("c",sh,el,.27,.2,j,n="arm" if g else "thr"); add("c",el,hd2,.18,.13,SKIN,n="arm" if g else "thr"); add("s",hd2,.34 if g and gl else .17,gl if g and gl else SKIN,1.,n="arm" if g else "thr")
    return P
def draw(art,cam,P):
    dep=lambda q:cam.to((q[1]+q[2])/2 if q[0]=="c" else q[1])[2]+(q[6] if q[0]=="c" and len(q)>6 else q[5] if q[0]=="s" and len(q)>5 else 0)
    for q in sorted(P,key=dep,reverse=True): art.cap(cam,*q[1:6]) if q[0]=="c" else art.sph(cam,q[1],q[2],q[3],q[4])
RED_KIT=dict(jersey=(196,34,44),pants=(236,236,240),cap=(150,20,30),glove=(36,36,42),toe=(-1,.12,0)); CREAM=dict(jersey=(238,230,208),pants=(238,230,208),cap=(24,42,92),glove=(122,70,40),toe=(-.2,-1,0)); GEAR=dict(jersey=(30,44,84),pants=(150,154,164),cap=(26,34,64),glove=(110,62,36),toe=(0,1,0)); BLK=dict(jersey=(26,28,36),pants=(70,74,84),cap=(18,19,26),glove=(26,28,36),toe=(0,1,0))
def crouch(y,z,x=0.,glove=None):           # 포수·주심
    T=torso(V(x,y,z),90,90,(0,.35,1),hh=1.45); g=V(*glove) if glove is not None else V(x-.2,y+1.6,z+.3); T.update(R=V(x+.5,y+.7,z-.1),G=g,fL=V(x-.95,y+.25,.15),fR=V(x+.95,y+.25,.15),t=-1,look=V(0,1,-.05)); T["head"]=T["ch"]+V(0,.15,.62); return T
