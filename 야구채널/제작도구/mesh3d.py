"""3D 선수(GLB)를 body3d의 자세(T)로 움직여 그린다. 자세·궤적 계산은 바꾸지 않고 겉모습만 입힌다.
모델 파일: assets/3d/batter.glb, pitcher.glb (없으면 episode.py가 예전 원통 인형으로 그린다)"""
import json,struct,math,os,io,numpy as np,cv2
from numba import njit
from body3d import V,nrm,ik
FT=3.28084; UPv=V(0,0,1)
def fr(d,s):
    a=nrm(d); b=s-a*(s@a); n=np.linalg.norm(b)
    if n<1e-4: b=V(.3,.5,.8); b=b-a*(b@a); n=np.linalg.norm(b)
    b=b/n; return np.column_stack([a,b,np.cross(a,b)])
def hinge(T,k,u,pole):
    """팔꿈치·무릎이 접히는 축. 바로 앞 순간의 축을 이어받아서 관절이 갑자기 뒤집히지 않는다"""
    u=nrm(u); q=np.cross(pole,u); c=np.linalg.norm(q)/(np.linalg.norm(pole)+1e-9)
    if k in T.get("hin",()): h=T["hin"][k]; return nrm(h-u*(h@u))
    st=T.get("st")
    if st is None or k not in st: return nrm(q)
    h=st[k]; h=nrm(h-u*(h@u)); q=nrm(q); a=math.atan2(np.cross(h,q)@u,h@q); a=max(-STEP,min(STEP,a*.12))*min(1,c*1.6); return nrm(h*math.cos(a)+np.cross(u,h)*math.sin(a))
HZ_=240; STEP=math.radians(3.2)              # 1/240초마다 최대 3.2도까지만 원하는 쪽으로 돌아간다
class Smooth:
    """자세 함수 fn(t)를 미리 훑어 관절 축을 매끄럽게 이어 둔다. 어느 시각을 먼저 그려도 결과가 같다"""
    def __init__(s,mdl,fn,toe,a=-1.75,b=1.75):
        s.fn,s.t=fn,np.arange(a,b,1/HZ_); st={}; R=[]
        for t in s.t: T=dict(fn(t),st=st); mdl.bones(T,toe); st=T["new"]; R.append(st)
        s.h={}
        for k in R[0]:
            H=np.array([r[k] for r in R]); n=9; w=np.hanning(n+2)[1:-1]; w/=w.sum(); H=np.column_stack([np.convolve(np.pad(H[:,i],n//2,mode="edge"),w,"valid") for i in range(3)]); s.h[k]=H/np.linalg.norm(H,axis=1,keepdims=True)
    def __call__(s,t): return dict(s.fn(t),hin={k:V(*[np.interp(t,s.t,H[:,i]) for i in range(3)]) for k,H in s.h.items()})
def M_(Rt,Rr,sc,o_t,o_r): A=Rt@np.diag(sc)@Rr.T; return np.column_stack([A,o_t-A@o_r])
@njit(cache=True,fastmath=True)
def raster(xy,iz,uv,sh,sp,tri,tex,col,zb,al):
    h,w=zb.shape; th,tw=tex.shape[0],tex.shape[1]
    for k in range(tri.shape[0]):
        a,b,c=tri[k,0],tri[k,1],tri[k,2]
        if iz[a]<=0 or iz[b]<=0 or iz[c]<=0: continue
        x0,y0,x1,y1,x2,y2=xy[a,0],xy[a,1],xy[b,0],xy[b,1],xy[c,0],xy[c,1]; ar=(x1-x0)*(y2-y0)-(x2-x0)*(y1-y0)
        if abs(ar)<1e-6: continue
        xa=max(0,int(math.floor(min(x0,x1,x2)))); xb=min(w-1,int(math.ceil(max(x0,x1,x2)))); ya=max(0,int(math.floor(min(y0,y1,y2)))); yb=min(h-1,int(math.ceil(max(y0,y1,y2))))
        for y in range(ya,yb+1):
            for x in range(xa,xb+1):
                px=x+.5; py=y+.5; w1=((px-x0)*(y2-y0)-(x2-x0)*(py-y0))/ar; w2=((x1-x0)*(py-y0)-(px-x0)*(y1-y0))/ar; w0=1-w1-w2
                if w0<0 or w1<0 or w2<0: continue
                z=w0*iz[a]+w1*iz[b]+w2*iz[c]
                if z<=zb[y,x]: continue
                zb[y,x]=z; al[y,x]=1.; p0=w0*iz[a]/z; p1=w1*iz[b]/z; p2=w2*iz[c]/z
                u=(p0*uv[a,0]+p1*uv[b,0]+p2*uv[c,0])*tw-.5; v=(p0*uv[a,1]+p1*uv[b,1]+p2*uv[c,1])*th-.5; ui=int(math.floor(u)); vi=int(math.floor(v)); fu=u-ui; fv=v-vi
                u0=min(tw-1,max(0,ui)); u1=min(tw-1,max(0,ui+1)); v0=min(th-1,max(0,vi)); v1=min(th-1,max(0,vi+1))
                for j in range(3):
                    s=p0*sh[a,j]+p1*sh[b,j]+p2*sh[c,j]; q=p0*sp[a]+p1*sp[b]+p2*sp[c]
                    t=(tex[v0,u0,j]*(1-fu)+tex[v0,u1,j]*fu)*(1-fv)+(tex[v1,u0,j]*(1-fu)+tex[v1,u1,j]*fu)*fv; col[y,x,j]=t*s+q
KEY=nrm(V(-.55,-.45,.9)); KEY2=nrm(V(.7,.35,.55)); SUN=nrm(V(-.28,-.2,1))      # 조명탑 두 방향과 그림자 방향
def shade(P,N,eye):
    v=eye-P; v/=np.linalg.norm(v,axis=1,keepdims=True)+1e-9; f=np.sign((N*v).sum(1)); N=N*np.where(f==0,1,f)[:,None]; d=np.clip(N@KEY,0,1); e=np.clip(N@KEY2,0,1); up=N[:,2]*.5+.5
    L=np.array([.40,.39,.40])*(.55+.75*up[:,None])+np.array([.62,.68,.74])*d[:,None]+np.array([.28,.28,.28])*e[:,None]; nv=np.clip((N*v).sum(1),0,1); rim=(1-nv)**3*26*(.3+.7*up)       # BGR
    hv=v+KEY; hv/=np.linalg.norm(hv,axis=1,keepdims=True)+1e-9; return L,rim+np.clip((N*hv).sum(1),0,1)**28*22
def put(art,cam,P,N,uv,tri,tex,shadow=True,alpha=1.):
    """점·면을 카메라로 투영해 art 위에 얹는다"""
    H,W=art.a.shape[:2]; C=(P-cam.p)@cam.R.T; z=C[:,2]; ok=z>.3; zz=np.where(ok,z,1); x=cam.cx+cam.f*C[:,0]/zz; y=cam.cy-cam.f*C[:,1]/zz; T3=tri[ok[tri].all(1)]
    if not len(T3): return
    if shadow: cast(art,cam,P,T3)
    use=np.unique(T3); xa,xb,ya,yb=max(0,int(x[use].min())-2),min(W,int(x[use].max())+3),max(0,int(y[use].min())-2),min(H,int(y[use].max())+3)
    if xb<=xa or yb<=ya: return
    SS=2 if (yb-ya)>260 else 3; w,h=(xb-xa)*SS,(yb-ya)*SS; xy=np.column_stack([(x-xa)*SS,(y-ya)*SS]).astype(np.float32); col=np.zeros((h,w,3),np.float32); zb=np.zeros((h,w),np.float32); al=np.zeros((h,w),np.float32); L,sp=shade(P,N,cam.p)
    lv=0; px=cam.f/float(np.median(z[use]))*SS
    while lv<len(tex)-1 and px<tex[0].shape[1]/10./2**lv*.7: lv+=1
    raster(xy,np.where(ok,1/zz,0).astype(np.float32),uv,L.astype(np.float32),sp.astype(np.float32),T3,tex[lv],col,zb,al)
    c=cv2.resize(col,(w//SS,h//SS),interpolation=cv2.INTER_AREA); a=cv2.resize(al,(w//SS,h//SS),interpolation=cv2.INTER_AREA)[...,None]*alpha; art.s.flush(); r=art.a[ya:yb,xa:xb,:3]; r[:]=np.clip(r*(1-a)+c*alpha,0,255).astype(np.uint8); art.s.mark_dirty()
def cast(art,cam,P,tri,q=4,k=.5):
    H,W=art.a.shape[:2]; S=P-SUN*(P[:,2:3]/SUN[2]); S[:,2]=0; C=(S-cam.p)@cam.R.T; z=C[:,2]; ok=z>.5; T3=tri[ok[tri].all(1)]
    if not len(T3): return
    zz=np.where(ok,z,1); x=(cam.cx+cam.f*C[:,0]/zz)/q; y=(cam.cy-cam.f*C[:,1]/zz)/q; m=np.zeros((H//q,W//q),np.uint8); pt=np.clip(np.column_stack([x,y]),-9000,9000)
    if x.max()<0 or y.max()<0 or x[ok].min()>W/q or y[ok].min()>H/q: return
    pts=(pt[T3]*16).astype(np.int32)
    for t in pts: cv2.fillConvexPoly(m,t,255,cv2.LINE_8,4)
    r=max(.8,cam.f/float(np.median(z[ok]))*.09/q); m=cv2.GaussianBlur(m,(0,0),r); ys,xs=np.nonzero(m)
    if not len(ys): return
    ya,yb,xa,xb=ys.min(),ys.max()+1,xs.min(),xs.max()+1; a=cv2.resize(m[ya:yb,xa:xb],None,fx=q,fy=q,interpolation=cv2.INTER_LINEAR).astype(np.float32)[...,None]/255*k; art.s.flush(); R=art.a[ya*q:yb*q,xa*q:xb*q,:3]; R[:]=(R*(1-a[:R.shape[0],:R.shape[1]])).astype(np.uint8); art.s.mark_dirty()
class Model:
    def __init__(s,path,g=1.05,fist=(1,1),skin=1.):
        b=open(path,"rb").read(); n=struct.unpack("<I",b[12:16])[0]; j=json.loads(b[20:20+n]); B=b[28+n:]; pr=j["meshes"][0]["primitives"][0]; A=pr["attributes"]
        def acc(i):
            a=j["accessors"][i]; v=j["bufferViews"][a["bufferView"]]; c={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4,"MAT4":16}[a["type"]]; d={5121:np.uint8,5123:np.uint16,5125:np.uint32,5126:np.float32}[a["componentType"]]; return np.frombuffer(B,d,a["count"]*c,v.get("byteOffset",0)+a.get("byteOffset",0)).reshape(-1,c)
        cv=lambda p:np.column_stack([-p[:,0],p[:,2],p[:,1]]).astype(float)                # 앞=+y, 왼쪽=-x, 위=+z
        s.P=cv(acc(A["POSITION"]))*FT; s.N=cv(acc(A["NORMAL"])); s.uv=acc(A["TEXCOORD_0"]).astype(np.float32); s.tri=acc(pr["indices"]).reshape(-1,3).astype(np.int64); s.J=acc(A["JOINTS_0"]).astype(int); s.W=acc(A["WEIGHTS_0"]).astype(float); s.W/=s.W.sum(1,keepdims=True)
        sk=j["skins"][0]; s.name=[j["nodes"][q]["name"] for q in sk["joints"]]; ib=acc(sk["inverseBindMatrices"]).reshape(-1,4,4).transpose(0,2,1); jp=cv(np.array([np.linalg.inv(m)[:3,3] for m in ib]))*FT; s.rest=dict(zip(s.name,jp)); s.g=g
        s.wr={}; im=j["images"][0]; v=j["bufferViews"][im["bufferView"]]; s.img=cv2.imdecode(np.frombuffer(B,np.uint8,v["byteLength"],v.get("byteOffset",0)),1); s.fist=fist; s.skin=skin; s.tx={}; s.setup()
    def setup(s):
        nm=s.name; s.pz=s.rest["LeftUpLeg"][2]; s.shz=(s.rest["LeftArm"][2]+s.rest["RightArm"][2])/2; s.grip={}; s.hand={}
        s.wm=np.zeros((len(s.P),len(nm))); [np.add.at(s.wm,(np.arange(len(s.P)),s.J[:,k]),s.W[:,k]) for k in range(4)]
        w=lambda *k:s.wm[:,[i for i,n in enumerate(nm) if any(q in n for q in k)]].sum(1)
        for i,sd in enumerate(("Left","Right")):               # 손가락을 말아 쥔 손으로 바꾼다
            R=s.rest; wr=R[sd+"Hand"]; d=nrm(R[sd+"Hand_End"]-wr); f=nrm(V(0,1,0)-d*d[1]); n=np.cross(d,f); n*=np.sign(n[0]*-wr[0]) or 1; s.hand[sd]=(d,f,n); mk=w(sd+"Hand")>.5; r=.1; q=s.P[mk]-wr; t,h=q@d,q@n; tm=float(t.max()) if mk.any() else .6; t0=tm*.52
            if s.fist[i]:
                r=.1 if s.fist[i]==1 else .17; cap=3.6 if s.fist[i]==1 else 1.9; th=np.clip((t-t0)/r,0,cap); ex=np.maximum(0,t-t0-cap*r); c=t>t0; hh=np.clip(h-np.median(h[t<t0]) if (t<t0).any() else h,-.09,.07); rr=r-hh; f_=(q@f)[:,None]*f
                new=wr+f_+(t0+rr*np.sin(th)+ex*np.cos(th))[:,None]*d+(r-rr*np.cos(th)+ex*np.sin(th))[:,None]*n; p=s.P[mk]; p[c]=new[c]; s.P[mk]=p; nn=s.N[mk]; a,b=nn@d,nn@n; rot=(nn@f)[:,None]*f+(a*np.cos(th)-b*np.sin(th))[:,None]*d+(a*np.sin(th)+b*np.cos(th))[:,None]*n; nn[c]=rot[c]; s.N[mk]=nn
            s.grip[sd]=t0*d+r*n
        s.part=np.where(w("Head","head","neck")>.5,2,np.where(w("Leg","Foot","Toe")+w("Hips")*.6>.5,1,0)); s.tl=s.part[s.tri].min(1); s.arm={sd:(w(sd+"Arm",sd+"ForeArm",sd+"Hand")>.75)[s.tri].all(1) for sd in("Left","Right")}; [s.arm.__setitem__("e"+sd,(w(sd+"ForeArm",sd+"Hand")>.8)[s.tri].all(1)) for sd in("Left","Right")]
    def mirror(s):                                             # 좌우를 뒤집은 몸(귀 덮개·글러브가 반대쪽)
        o=object.__new__(Model); o.__dict__.update(s.__dict__); m=V(-1,1,1); sw=lambda n:n.replace("Left","@").replace("Right","Left").replace("@","Right"); o.P=s.P*m; o.N=s.N*m; ix=np.array([s.name.index(sw(n)) for n in s.name]); o.J=ix[s.J]; o.wm=s.wm[:,ix]; o.rest={sw(n):p*m for n,p in s.rest.items()}
        o.hand={sw(k):tuple(q*m for q in v) for k,v in s.hand.items()}; o.grip={sw(k):v*m for k,v in s.grip.items()}; o.arm={sw(k):v for k,v in s.arm.items()}; o.wr={}; return o
    def tex(s,rule):
        """rule: (몸, 다리, 머리)마다 [(어떤 색, 바꿀 색 RGB)]. 세 겹을 세로로 이어 붙인다"""
        k=repr(rule)
        if k not in s.tx:
            b,g,r=[s.img[...,i].astype(int) for i in range(3)]; mx,mn=np.maximum(np.maximum(b,g),r),np.minimum(np.minimum(b,g),r); lum=.114*b+.587*g+.299*r
            cl=dict(red=(r>70)&(g<.5*r)&(b<.55*r),white=(mx-mn<34)&(mx>120),cream=(mx>95)&(r-b>8)&(r-b<.36*r)&(r-g<.15*r),navy=(b>r+6)&(mx<130)); lay=[]
            for L in rule or ((),(),()):
                t=s.img.astype(np.float32).copy()
                if s.skin!=1: m=((r>45)&(r-b>.36*r)&(r-g>.12*r)).astype(np.float32); m=cv2.GaussianBlur(m,(0,0),1.5)[...,None]; t=t*(1-m)+np.clip(255*(t/255)**(1/s.skin),0,255)*m
                for c,to in L:
                    m=cl[c]; m=cv2.GaussianBlur(m.astype(np.float32),(0,0),1.2)[...,None]; ref=max(20,np.percentile(lum[cl[c]],70)) if cl[c].any() else 128; t=t*(1-m)+np.clip((lum/ref)[...,None]*np.array(to[::-1]),0,255)*m
                lay.append(t)
            py=[]
            while lay[0].shape[0]>=64: py.append(np.vstack(lay).astype(np.float32)); lay=[cv2.resize(t,None,fx=.5,fy=.5,interpolation=cv2.INTER_AREA) for t in lay]
            s.tx[k]=py
        return s.tx[k]
    def bones(s,T,toe):
        R,g=s.rest,s.g; O={}; up=T["up"]; pel,ch=T["pel"],T["ch"]; hh=np.linalg.norm(ch-pel); kz=hh/(s.shz-s.pz); left=lambda f:V(-f[1],f[0],0); a0=math.atan2(T["F"][1],T["F"][0]); da=(math.atan2(T["S"][1],T["S"][0])-a0+math.pi)%(2*math.pi)-math.pi; RT=fr(UPv,V(-1,0,0)); c0=V(0,0,s.pz)
        def tor(u): a=a0+da*u; return M_(fr(up,left(V(math.cos(a),math.sin(a),0))),RT,(kz,g,g),pel,c0)
        O["Hips"]=tor(0); O["Spine02"]=tor(.3); O["Spine01"]=tor(.65); O["Spine"]=O["LeftShoulder"]=O["RightShoulder"]=tor(1)
        ap=lambda M,p:M[:,:3]@p+M[:,3]
        lk=T["look"]; hr=(R["Head"]+R["head_end"])/2; hu=nrm(up*.5+V(0,0,1)); hu=nrm(hu-lk*(hu@lk)); Hm=M_(fr(hu,np.cross(UPv,lk)),RT,(g,g,g),T["head"],V(0,hr[1],hr[2])); O["Head"]=O["head_end"]=O["headfront"]=Hm
        nb,nt=ap(O["Spine"],R["neck"]),ap(Hm,R["Head"]); O["neck"]=M_(fr(nt-nb,left(T["S"])),fr(R["Head"]-R["neck"],V(-1,0,0)),(np.linalg.norm(nt-nb)/np.linalg.norm(R["Head"]-R["neck"]),g,g),nb,R["neck"])
        T["new"]={}
        def limb(n1,n2,n3,a,m,b,h,rp):                          # 두 뼈 모두 접히는 축을 기준으로 돌려서 비틀림이 이어진다
            rh=np.cross(rp,nrm(R[n3]-R[n1])); T["new"][n1]=h
            for x,y,p,q in((n1,n2,a,m),(n2,n3,m,b)): O[x]=M_(fr(q-p,h),fr(R[y]-R[x],rh),(np.linalg.norm(q-p)/np.linalg.norm(R[y]-R[x]),g,g),p,R[x])
        for sd,c in(("Left","L"),("Right","R")):
            h=ap(O["Hips"],R[sd+"UpLeg"]); ft=T["f"+c]; ah=R[sd+"Foot"][2]*g; an=V(ft[0],ft[1],ft[2]-.15+ah); po=T.get("poLeg"+c); po=po if po is not None else T["F"]*1.+nrm(ft-h)*.05+V(0,0,.1); l1,l2=[np.linalg.norm(R[sd+x]-R[sd+y])*g*1.05 for x,y in(("UpLeg","Leg"),("Leg","Foot"))]
            te=nrm(V(*toe)); lift=min(1,max(0,(ft[2]-.15)/1.25)); lift=lift*lift*(3-2*lift); back=-.35*nrm(V(te[0],te[1],0)); an=an-te*.12
            hx=hinge(T,sd+"UpLeg",an-h,po); kn=ik(h,an,l1,l2,np.cross(nrm(an-h),hx)); limb(sd+"UpLeg",sd+"Leg",sd+"Foot",h,kn,an,hx,V(0,1,0)); sn=nrm(an-kn); td=nrm(te*(1-lift)+nrm(np.cross(sn,hx)+sn*.45)*lift*1.6)      # 발을 들면 발끝이 정강이를 따라 자연스럽게 처진다
            rd=R[sd+"ToeBase"]-R[sd+"Foot"]; rd=V(rd[0],rd[1],0); O[sd+"Foot"]=M_(fr(td,np.cross(np.cross(te,UPv),td)),fr(rd,UPv),(g,g,g),an,R[sd+"Foot"]); O[sd+"ToeBase"]=O[sd+"Toe_end"]=O[sd+"Foot"]
            # 팔
            sh=ap(O["Spine"],R[sd+"Arm"]); d,f,n=s.hand[sd]; Hr=fr(d,f); l1,l2=[np.linalg.norm(R[sd+x]-R[sd+y])*g*1.08 for x,y in(("Arm","ForeArm"),("ForeArm","Hand"))]; gp=s.grip[sd]*g
            if "H" in T:
                B=T["B"]; tg=T["H"]+(B*.24 if c=="L" else -B*.1); po=T.get("po"+c); po=po if po is not None else (V(.4,-.6,-1) if c=="L" else V(-.3,.5,-1))
                gx=hinge(T,sd+"Grip",B,(tg-sh)*.5-nrm(po)*.45); T["new"][sd+"Grip"]=gx; Rt=fr(np.cross(B,gx),B); wr=tg-Rt@(Hr.T@gp); hx=hinge(T,sd+"Arm",wr-sh,po); el=ik(sh,wr,l1,l2,np.cross(nrm(wr-sh),hx))
            else:
                tg=T["R" if c=="R" else "G"]; po=T.get("po"+c); po=po if po is not None else ((V(-.8,.4,-.5) if T["t"]>-.4 else V(-.3,.3,-1)) if c=="R" else V(.5,-.2,-1)); dd=nrm(tg-sh)
                for _ in range(3): wr=tg-dd*np.linalg.norm(gp)*.9; hx=hinge(T,sd+"Arm",wr-sh,po); el=ik(sh,wr,l1,l2,np.cross(nrm(wr-sh),hx)); dd=nrm(wr-el)
                a_=nrm(R[sd+"Hand"]-R[sd+"ForeArm"]); rh=np.cross(V(0,-1,0),nrm(R[sd+"Hand"]-R[sd+"Arm"])); Rt=fr(dd,hx)@fr(a_,rh).T@Hr      # 손은 팔뚝을 그대로 따라간다
            limb(sd+"Arm",sd+"ForeArm",sd+"Hand",sh,el,wr,hx,V(0,-1,0)); s.wr[sd]=(wr,Rt,el); O[sd+"Hand"]=O[sd+"Hand_End"]=M_(Rt,Hr,(g,g,g),wr,R[sd+"Hand"])
        return np.array([O[n] for n in s.name])
    def pose(s,T,toe):
        B=s.bones(T,toe); X=np.zeros_like(s.P); N=np.zeros_like(s.N)
        for k in range(4): M=B[s.J[:,k]]; w=s.W[:,k,None]; X+=w*(np.einsum("nij,nj->ni",M[:,:,:3],s.P)+M[:,:,3]); N+=w*np.einsum("nij,nj->ni",M[:,:,:3],s.N)
        N/=np.linalg.norm(N,axis=1,keepdims=True)+1e-9; return X,N
# 배트: 깎은 나무 모양
_pr=[(-.36,.0),(-.36,.075),(-.31,.08),(-.27,.05),(0,.046),(.6,.05),(1.2,.068),(1.7,.1),(2.1,.108),(2.6,.106),(2.72,.08),(2.75,0)]; _n=20
_g=np.zeros((256,64,3),np.float32); _r=np.random.default_rng(4); _g[:]=(112,164,212); _g+=(cv2.GaussianBlur(_r.normal(0,1,(256,64)).astype(np.float32),(0,0),sigmaX=.8,sigmaY=26)*150)[...,None]; _g[196:206]=(60,80,110); _g=np.clip(_g,0,255); BTEX=[_g]
def bat_mesh(H,B):
    a=nrm(np.cross(B,V(.2,.3,.9))); b=np.cross(B,a); P=[];N=[];uv=[];tri=[]
    for i,(l,r) in enumerate(_pr):
        for k in range(_n): t=2*math.pi*k/(_n-1); o=a*math.cos(t)+b*math.sin(t); P.append(H+B*l+o*r); N.append(o if 0<i<len(_pr)-1 else B*(1 if i else -1)); uv.append((k/(_n-1),1-i/(len(_pr)-1)))
    for i in range(len(_pr)-1):
        for k in range(_n-1): q=i*_n+k; tri+=[(q,q+1,q+_n),(q+1,q+_n+1,q+_n)]
    return np.array(P),np.array(N),np.array(uv,np.float32),np.array(tri,np.int64)
_gt=np.zeros((128,128,3),np.float32); _gt[:]=(44,78,138); _gt+=(cv2.GaussianBlur(_r.normal(0,1,(128,128)).astype(np.float32),(0,0),1.5)*32)[...,None]
for _q in range(6,128,16): _gt[:,_q:_q+2]*=.55
_gt[60:64]*=.6; GTEX=np.clip(_gt,0,255)
def glove_mesh(c,d,a,n):                                       # 글러브: 손가락 네 개와 엄지 주머니가 있는 납작한 가죽
    P=[];uv=[];tri=[];A_,B_=36,12
    for i in range(B_+1):
        ph=math.pi*i/B_; z=math.cos(ph); r=math.sin(ph)**.7
        for k in range(A_+1):
            t=2*math.pi*k/A_; ct,st=math.cos(t),math.sin(t); lob=1+.07*math.cos(t*9)*(ct>.1)+(.16*math.exp(-((t-1.15)/.25)**2))-(.2*math.exp(-((t-.72)/.12)**2)); x=.47*r*ct*lob+.05; y=.37*r*st*lob; h=-.17*z if z>0 else -.04*z-.10*(1-min(1,r*1.15))*-1
            h=(-.17*z) if z>0 else .10*(r**3); P.append(c+d*x+a*y+n*h); uv.append((k/A_,i/B_))
    for i in range(B_):
        for k in range(A_): q=i*(A_+1)+k; tri+=[(q,q+1,q+A_+1),(q+1,q+A_+2,q+A_+1)]
    P=np.array(P); tri=np.array(tri,np.int64); N=np.zeros_like(P); f=np.cross(P[tri[:,1]]-P[tri[:,0]],P[tri[:,2]]-P[tri[:,0]]); [np.add.at(N,tri[:,i],f) for i in range(3)]; N/=np.linalg.norm(N,axis=1,keepdims=True)+1e-9; return P,N,np.array(uv,np.float32),tri
def man(art,cam,mdl,T,toe,rule=None,wm=False,only=None,shadow=True,glove=False):
    """only: 보일 팔 목록(1인칭). wm: 세계 좌표에서 좌우 뒤집기"""
    X,N=mdl.pose(T,toe)
    if only is not None:                                       # 1인칭 팔: 팔꿈치를 화면 아래로 끌어내려 잘린 면이 안 보이게
        for o in only: sd=o[1:]; a,_,e=mdl.wr[sd]; g=1 if sd=="Right" else -1; E=cam.p+cam.R[0]*.75*g-cam.R[1]*1.7+cam.R[2]*.5; ix=np.unique(mdl.tri[mdl.arm[o]]); u=np.clip((X[ix]-a)@(e-a)/((e-a)@(e-a)),0,1.2); X[ix]+=(u**1.2)[:,None]*(E-e)
    m=V(-1,1,1); X,N=(X*m,N*m) if wm else (X,N); tri=mdl.tri; tl=mdl.tl
    if only is not None: k=np.zeros(len(tri),bool); [k.__ior__(mdl.arm[o]) for o in only]; tri,tl=tri[k],tl[k]
    if not len(tri): return
    # 면마다 옷 겹을 고르므로 겹별로 점을 나눈다
    n=len(X); tx=mdl.tex(rule); uv=np.concatenate([np.column_stack([mdl.uv[:,0],(mdl.uv[:,1]+l)/3]) for l in range(3)]).astype(np.float32); X3,N3=np.tile(X,(3,1)),np.tile(N,(3,1)); tri=tri+(tl*n)[:,None]
    ex=None
    if glove and "H" not in T and (only is None or "eLeft" in only): w_,Rt,_=mdl.wr["Left"]; ex=glove_mesh(w_+Rt[:,0]*.36,Rt[:,0],Rt[:,1],Rt[:,2]*(1 if (mdl.hand["Left"][2]@np.cross(mdl.hand["Left"][0],mdl.hand["Left"][1]))>0 else -1)),GTEX,"+glove"
    if "H" in T:                                               # 배트는 몸과 같은 깊이 그림에 넣어 손에 제대로 쥐인다
        H,B=T["H"],T["B"]; H,B=(H*m,B*m) if wm else (H,B); ex=bat_mesh(H,B),BTEX[0],"+bat"
    if ex:
        (P,Nb,u,tr),et,ek=ex; q=len(X3); h0=tx[0].shape[0]; k=repr(rule)+ek
        if k not in mdl.tx: mdl.tx[k]=[np.vstack([t,cv2.resize(et,(t.shape[1],max(8,t.shape[0]//8)))]) for t in tx]
        tx=mdl.tx[k]; r=8/9; uv=np.column_stack([uv[:,0],uv[:,1]*r]).astype(np.float32); u=np.column_stack([u[:,0],r+.004+u[:,1]*(1-r-.008)]).astype(np.float32); X3=np.vstack([X3,P]); N3=np.vstack([N3,Nb]); uv=np.vstack([uv,u]); tri=np.vstack([tri,tr+q])
    put(art,cam,X3,N3,uv,tri,tx,shadow)
_bb={}
def _bob(amp,L1,L2,ph):                                        # 골반 높이: 디딘 발에 맞추되 물결처럼 매끄럽게 오르내린다
    k=(round(L1,3),)
    if k not in _bb:
        q=np.linspace(0,2*math.pi,96,endpoint=False); v=[]
        for p in q:
            z=[]
            for e in(0,math.pi): a=math.radians(12+37*math.sin(p+e)); fx=math.radians(14+94*((1+math.cos(p+e-.25))/2)**2.2)+.06; z.append(math.cos(a)*L1+math.cos(a-fx)*L2)
            v.append(max(z))
        v=np.array(v); _bb[k]=(v.mean()+.05,2*(v*np.cos(2*q)).mean()*.75,2*(v*np.sin(2*q)).mean()*.75)
    m,c,s=_bb[k]; stand=L1+math.cos(.06)*L2; return stand*(1-amp)+amp*(m+c*math.cos(2*ph)+s*math.sin(2*ph))
def run_pose(x,y,f,ph,amp=1.,g=1.05):
    """달리기 자세. amp 0이면 서 있는 자세"""
    f=nrm(V(f[0],f[1],0)); l=V(-f[1],f[0],0); L1,L2=1.27*g,1.3*g; leg=[]
    for k in(0,math.pi):
        a=math.radians(12+37*math.sin(ph+k))*amp; fx=math.radians(14+94*((1+math.cos(ph+k-.25))/2)**2.2)*amp+.06; d=lambda q:f*math.sin(q)-V(0,0,math.cos(q)); leg.append(d(a)*L1+d(a-fx)*L2)
    pz=_bob(amp,L1,L2,ph)+.57*g; pel=V(x,y,pz); up=nrm(f*.16*amp+V(0,0,1)); tw=.32*amp*math.sin(ph); F=f; S=nrm(f*math.cos(tw)+l*math.sin(tw)); ch=pel+up*1.62; T=dict(pel=pel,ch=ch,F=F,S=S,up=up,look=nrm(f+V(0,0,-.03)),t=-1); T["head"]=ch+f*(.1+.1*amp)+V(0,0,.74)
    for c,q,sg in(("L",leg[0],1),("R",leg[1],-1)):
        F_=pel+l*.34*sg+q+V(0,0,-.57*g+.15); z=F_[2]-.15; F_[2]=.15+(z+math.sqrt(z*z+.012))/2; T["f"+c]=F_; sw=-math.sin(ph if sg>0 else ph+math.pi)*amp; sh=ch+nrm(V(-S[1],S[0],0))*.68*sg; ua=nrm(f*(.92*sw)+l*(.10*sg)*amp+V(0,0,-1.)); el=sh+ua*.88; fa=nrm(f*amp+V(0,0,.92*sw*amp-1.12*(1-amp))-l*.06*sg*amp); T["G" if c=="L" else "R"]=el+fa*1.30; T["po"+c]=nrm(-f*1.+l*.35*sg-V(0,0,.35)); T["hin"]=dict(T.get("hin",{}),**{("Left" if c=="L" else "Right")+"Arm":-l,("Left" if c=="L" else "Right")+"UpLeg":np.cross(f,V(0,0,-1))})
    return T,tuple(f)
