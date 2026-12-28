"""한 타석 대결 영상. 선수·글·숫자는 전부 편 설정(json)과 추첨 파일에서 온다.
미리보기: python3 episode.py 편.json --still 1.5,5,9 /tmp/s   (초를 안 쓰고 auto 라고 쓰면 중요한 장면을 고른다)
소리만 교체: python3 episode.py 편.json --sound 기존.mp4 새영상.mp4   (그림은 그대로 둔다)
영상:     python3 episode.py 편.json 완성.mp4   (두 토막을 동시에 그리고 소리까지 합친다)"""
import sys,os,json,math,subprocess,random
A0=sys.argv; sys.argv=["x"]
import numpy as np,cv2
import ui as U
from ui import *
from render_baseball import F
from body3d import *
from traj import Path
import traj
HERE=os.path.dirname(os.path.abspath(__file__)); EPF=os.path.abspath(A0[1]); E=json.load(open(EPF,encoding="utf-8")); _d=json.load(open(os.path.join(os.path.dirname(EPF),E["추첨파일"]),encoding="utf-8")); DR,PROB=_d["추첨"],_d["예상확률"]; PT=DR["투구"]
if E["타자"].get("스윙폼"):                   # 선수별 스윙폼. 공 궤적·타구·확률은 바뀌지 않는다
    import body3d; body3d.swing_set(json.load(open(os.path.join(os.path.dirname(EPF),E["타자"]["스윙폼"]),encoding="utf-8"))); AZ=body3d.AZ
KEYK=dict(포심="FF",커터="FC",커브="CU",슬라이더="SL",체인지업="FF"); EASY=dict(포심="직구"); CD=U.Cards(E); versus,how=CD.versus,CD.how; MSG=E["문구"]; HZ=E.get("히트존")
RH=E["타자"]["손"]=="우"; MX=-1 if RH else 1               # 우타자는 좌타자 몸을 좌우로 뒤집어 쓴다
KIT=dict(RED_KIT,**{k:tuple(v) for k,v in E["타자"].get("유니폼",{}).items()}); PKIT=dict(CREAM,**{k:tuple(v) for k,v in E["투수"].get("유니폼",{}).items()})
CALLS=os.environ.get("BASEBALL_CALLS") or os.path.join(HERE,"..","콜")
END=[(l,PROB[l],c) for l,c in(("삼진",RED),("뜬공·직선타 아웃",GREY),("땅볼 아웃",GREY),("안타",YEL),("볼넷",GRN))]
def bparts(T,kit=None):
    P=parts(T,kit or KIT); m=V(MX,1,1); return P if MX==1 else [(q[0],q[1]*m)+((q[2]*m,)+tuple(q[3:]) if q[0]=="c" else tuple(q[2:])) for q in P]
rgb=lambda v:tuple(int(x) for x in v)
# ---------- 구장 ----------
S=8; X0,Y0,NX,NY=-280,-90,560,520      # 바닥 그림: 1ft = 8px
def ground():
    g=np.random.default_rng(5); w,h=NX*S,NY*S; im=np.zeros((h,w,3),np.uint8); yy=np.arange(h)/S+Y0; xx=np.arange(w)/S+X0; st=((np.floor((xx+400)/14)%2)*13)[None,:,None]; im[:]=np.clip(np.array([52,104,62])[None,None]+st*np.array([.8,1,.7]),0,255)
    px=lambda x,y:(int((x-X0)*S),int((y-Y0)*S)); DI=(70,104,172)
    cv2.circle(im,px(0,0),410*S,(60,92,150),-1); cv2.circle(im,px(0,0),392*S,(0,0,0),-1); m=(im.sum(2)==0); base=np.clip(np.array([52,104,62])[None,None]+st*np.array([.8,1,.7]),0,255); im[m]=np.broadcast_to(base,im.shape)[m]
    cv2.circle(im,px(0,60.5),95*S,DI,-1); r=63.6; im2=im.copy(); cv2.fillPoly(im2,[np.array([px(0,3),px(-r+3,63.6),px(0,124),px(r-3,63.6)])],(0,0,1)); q=(im2[...,2]==1)&(im2[...,1]==0); im[q]=np.broadcast_to(base,im.shape)[q]
    for sx in(-1,1):                    # 파울라인 바깥은 잔디
        P=np.array([px(sx*6,0),px(sx*150,144),px(sx*280,144),px(sx*280,-60),px(sx*6,-60)]); M=np.zeros((h,w),np.uint8); cv2.fillPoly(M,[P],1); d=np.abs(xx[None,:]*sx-yy[:,None])/1.414; M[(d<3.2)]=0; im[M==1]=np.broadcast_to(base,im.shape)[M==1]
    cv2.circle(im,px(0,0),13*S,DI,-1); cv2.circle(im,px(0,60.5),9*S,DI,-1); cv2.rectangle(im,px(-280,-90),px(280,-58),DI,-1)
    n=g.normal(0,1,(h//2,w//2)).astype(np.float32); n=cv2.resize(n,(w,h),interpolation=cv2.INTER_LINEAR)*7; im=np.clip(im+n[...,None],0,255).astype(np.uint8); WL=(238,240,240)
    for sx in(-1,1): cv2.line(im,px(sx*1.2,1.2),px(sx*233,233),WL,3); cv2.rectangle(im,px(sx*1.2,-3),px(sx*5.2,3+.0),WL,3)
    cv2.fillPoly(im,[np.array([px(-.71,1.417),px(.71,1.417),px(.71,.71),px(0,0),px(-.71,.71)])],(250,250,250)); cv2.rectangle(im,px(-1,60.2),px(1,60.8),(250,250,250),-1)
    for b in((63.6,63.6),(0,127.3),(-63.6,63.6)): cv2.rectangle(im,px(b[0]-.9,b[1]-.9),px(b[0]+.9,b[1]+.9),(250,250,250),-1)
    return im
GR=ground(); _p=cv2.cvtColor(np.array(U.STAD),cv2.COLOR_RGB2BGR)[0:545]; _p=np.clip(_p*.9,0,255).astype(np.uint8); PANO=np.hstack([_p,_p[:,::-1]]*2); PX=1757*.8
if os.path.isfile(U.STANDS): _p=cv2.imread(U.STANDS); PANO=np.hstack([_p,_p[:,::-1]]); PX=PANO.shape[1]*3/(2*math.pi)   # 한 바퀴에 세 번 이어 붙인다
PH,PW=PANO.shape[:2]; PANO=np.hstack([PANO,PANO[:,:4]]); SKY=np.percentile(PANO[:40].reshape(-1,3),35,axis=0) if PX>2000 else None
# ---------- 3D 선수 (assets/3d 에 모델이 있을 때만) ----------
M3=None
if all(os.path.isfile(os.path.join(U.D3,f)) for f in("batter.glb","pitcher.glb")):
    import mesh3d as M3; MB=M3.Model(os.path.join(U.D3,"batter.glb"),1.06); MBm=MB.mirror(); MP=M3.Model(os.path.join(U.D3,"pitcher.glb"),1.0,(0,2),skin=1.45)
    same=lambda k,d:all(tuple(k[q])==tuple(d[q]) for q in("jersey","pants","cap")); RB=None if same(KIT,RED_KIT) else ((("red",KIT["jersey"]),),(("white",KIT["pants"]),("red",KIT["jersey"])),(("red",KIT["cap"]),)); RP=None if same(PKIT,CREAM) else ((("cream",PKIT["jersey"]),),(("cream",PKIT["pants"]),),(("navy",PKIT["cap"]),))
    RU=((("red",(46,50,62)),),(("white",(104,108,120)),("red",(30,32,40))),(("red",(26,28,36)),)); RC=((("cream",(38,56,112)),),(("cream",PKIT["pants"]),),(("navy",(34,46,96)),))
_sm={}
def P_bat(q,t):                            # 관절이 이어지게 다듬은 타자·투수 자세
    if not M3: return q.bat(t)
    k=("b",id(q))
    if k not in _sm: _sm[k]=M3.Smooth(MBm,q.bat,RED_KIT["toe"])
    return _sm[k](t)
def tuck(T,t):                             # 글러브가 어깨에 너무 붙어 팔꿈치가 튀지 않게 던진 뒤 가슴 앞으로 뺀다
    g=lambda x:min(1,max(0,x))**2*(3-2*min(1,max(0,x))); T["G"]=T["G"]+V(.3,-.8,-.55)*g((t+.22)/.22)*(1-g((t-.45)/.5)); return T
def P_pit(q,t):
    if not M3: return q.pt.pose(t)
    k=("p",id(q))
    if k not in _sm: _sm[k]=M3.Smooth(MP,lambda s:tuck(q.pt.pose(s),s),PKIT["toe"])
    return _sm[k](t)
def d_bat(A,cam,T):                        # 타석의 타자
    if M3: M3.man(A,cam,MBm,T,RED_KIT["toe"],RB,wm=MX<0)
    else: A.shadow(cam,(3.1*MX,.4,0),1.,1.55,.38); draw(A,cam,bparts(T))
def d_pit(A,cam,T,only=None):
    if M3: M3.man(A,cam,MP,T,PKIT["toe"],RP,only=only,shadow=only is None,glove=True)
    else: A.shadow(cam,(0,58,0),2.2,1.6,.3); draw(A,cam,parts(T,PKIT))
def d_back(A,cam):                         # 주심과 포수
    if M3: M3.man(A,cam,MB,UM,(0,1,0),RU); M3.man(A,cam,MP,CR,(0,1,0),RC,glove=True)
    else: A.shadow(cam,(0,-5,0),3,2,.35); draw(A,cam,parts(UM,BLK)); draw(A,cam,parts(CR,GEAR))
def d_run(A,cam,x,y,f,ph,amp=1.,team="B"): # 뛰거나 서 있는 선수
    T,to=M3.run_pose(x,y,f,ph,amp); M3.man(A,cam,(MB if RH else MBm) if team=="B" else MP,T,to,RB if team=="B" else RP,glove=team!="B")
_PL={1:PANO}
def _lod(l):                               # 멀리 볼 때 반짝거리지 않게 줄여 둔 그림
    q=1
    while l>q*1.5 and q<8: q*=2
    if q not in _PL: _PL[q]=cv2.resize(PANO,None,fx=1/q,fy=1/q,interpolation=cv2.INTER_AREA)
    return _PL[q]
def world(cam,far,near=False):                       # far: 담장까지 거리(ft)
    F=cam.R[2]; q=2; kp=1/3 if near and PX>2000 else 1; w,h=W//q,H//q; u=(np.arange(w)*q-cam.cx)/cam.f; v=-(np.arange(h)*q-cam.cy)/cam.f; U,VV=np.meshgrid(u,v); d=U[...,None]*cam.R[0]+VV[...,None]*cam.R[1]+F; az=np.arctan2(d[...,0],d[...,1]); el=np.arctan2(d[...,2],np.hypot(d[...,0],d[...,1])); e0=-math.atan(cam.p[2]/far)
    mx=(az*PX*kp+(PW/4 if PX>2000 else 0)).astype(np.float32); my=(PH-1-(el-e0)*PX*kp).astype(np.float32)
    if PX<2000: im=cv2.remap(PANO,mx%PW,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE); im=cv2.resize(im,(W,H),interpolation=cv2.INTER_LINEAR)
    else:                                  # 원래 해상도로 뽑고, 그림 위쪽은 밤하늘 색으로 잇는다
        a0=float(mx[h//2,w//2]); mx=(mx-a0+PX*kp*math.pi)%(2*math.pi*PX*kp)-PX*kp*math.pi+a0; mx=cv2.resize(mx,(W,H),interpolation=cv2.INTER_LINEAR)%PW; my=cv2.resize(my,(W,H),interpolation=cv2.INTER_LINEAR); lod=PX*kp/cam.f; src=_lod(lod); sc=src.shape[0]/PH; im=cv2.remap(src,mx*sc,my*sc,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE); k=np.clip((110-my)/260,0,1)[...,None]; im=(im*(1-k)+SKY*k).astype(np.uint8)
        if kp<1: im=cv2.GaussianBlur(im,(0,0),4.5)     # 가까운 뒤쪽 관중석은 초점 밖으로
    Hm=np.array([[1/S,0,X0],[0,1/S,Y0],[0,0,1]],float); K3=np.array([[cam.f,0,cam.cx],[0,-cam.f,cam.cy],[0,0,1]],float); G=np.column_stack([cam.R[:,0],cam.R[:,1],-cam.R@cam.p]); M=K3@G@Hm
    # 카메라 뒤쪽 바닥이 접히지 않게 지평선 아래만 쓴다
    g=cv2.warpPerspective(GR,M,(W,H),flags=cv2.INTER_LINEAR,borderValue=(60,92,150)); mk=cv2.resize((el<e0).astype(np.uint8)*255,(W,H),interpolation=cv2.INTER_LINEAR)[...,None]/255.; im=(im*(1-mk)+g*mk).astype(np.uint8); return im
_w={}
def wcache(key,cam,far):
    if key not in _w: _w[key]=world(cam,far)
    return _w[key]
UMPBG=cv2.cvtColor(np.array(U.BG),cv2.COLOR_RGB2BGR)
UCAM=Cam((0,-14.2,8.6),None,f=1757,cy=632)
# ---------- 공 하나의 시간표 ----------
def flight(o):                            # 타구: 추첨된 속도·발사각·방향각으로 계산
    v=o["타구속도_kmh"]/3.6; a=D(o["발사각"]); sp=o["방향각"]; sp=math.copysign(45+abs(sp)*.5,sp) if o["결과"]=="파울" and abs(sp)<=45 else sp; x,y=0.,o["도착_z"]*.3048; vx,vy=v*math.cos(a),v*math.sin(a); K_=.5*1.19*.00426/.145; P=[(0,0,y)]; t=0; la=o["발사각"]; b=0
    while t<7:
        s=math.hypot(vx,vy)+1e-9; cl=min(.21,.09+.0045*la) if la>0 and b==0 else 0; vx+=(-K_*s*(.36*vx+cl*vy))*.01; vy+=(-9.81-K_*s*(.36*vy-cl*vx))*.01; x+=vx*.01; y+=vy*.01; t+=.01
        if y<.04: y=.04; b+=1; vy=abs(vy)*.42 if b<4 else 0; vx*=.72 if b<3 else .985; 
        if b>3: y=.04; vy=0
        P.append((t,x,y))
        if vx<1: break
    P=np.array(P); d=V(math.sin(D(sp)),math.cos(D(sp))); q=V(o["도착_x"],o["_yc"]); return lambda t:V(*(q+d*np.interp(t,P[:,0],P[:,1])*3.28084),np.interp(t,P[:,0],P[:,2])*3.28084),sp
class Shot:
    def __init__(s,o):
        s.o=o; k=KEYK[o["구종"]]; P=traj.P[k]; old=P["avg"]; P["avg"]=[o["구속_kmh"]/1.609344]+list(old[1:]); s.a=Path(k,o["도착_x"],o["도착_z"]); P["avg"]=old; s.T=s.a.T; s.res=o["결과"]; s.sw=s.res not in("볼","루킹 스트라이크")
        ms=o.get("타이밍_ms",0)/1000; o["_yc"]=1.9+ms*120 if s.sw else 1.42; o["_yc"]=max(.6,min(3.3,o["_yc"])); ts=np.arange(0,s.T+.03,.0005); ys=np.array([s.a.pos(t)[1] for t in ts]); s.tc=float(ts[np.argmin(abs(ys-o["_yc"]))]) if s.sw else s.T
        c=V(*s.a.pos(s.tc))*V(MX,1,1); off=o.get("공이_배트보다_위_cm",0)/30.48
        if s.res=="헛스윙": off=math.copysign(o["빗나간거리_cm"]/30.48+.2,off or 1)
        s.fly=None; s.hit=s.res in("파울","안타","땅볼 아웃","뜬공 아웃")
        if s.hit: s.fly,s.sp=flight(o)
        lean=MX*o.get("방향각",0) if s.hit else 0; s.sc=o.get("스윙속도_kmh",113)/113; tt=np.arange(-.05,.05,.0005); s.tau=float(tt[np.argmin([abs(AZ(t)[0]-(-180-max(-35,min(35,lean)))) for t in tt])])
        # 맞는 순간(tau)의 배트 중심이 공 자리에 오도록 역산
        bt=Batter((0,0,0),s.sc); p=bt.pose(s.tau); d=c-V(0,0,off)-(p["H"]+p["B"]*2.25); u=min(1,(s.tau+.05)/.05) if s.tau<0 else 1; s.bt=Batter(tuple(d/max(.3,u)),s.sc,s.sw); s.pt=Pitcher(s.a.pos(0))
    def ball(s,t):
        if t<0: return s.pt.pose(t)["R"]
        if s.hit and t>s.tc: return s.fly(t-s.tc)
        return V(*s.a.pos(min(t,s.T+.02 if not s.hit else s.tc)))
    def bat(s,t): return s.bt.pose((t-s.tc)*1.+s.tau/s.sc if s.sw else (t-s.tc))
SH=[Shot(o) for o in PT]; N=len(SH)
PLAY_T=4.20                                 # 내야 땅볼 수비 시퀀스 길이(영상 초)
class Clock:                              # 영상 시간 -> 경기 시간
    def __init__(s,q,last,hitlast):
        T,tc=q.T,q.tc; s.cut=tc*.62; a=1.35 if not last else 1.7; u1=a+s.cut*5.2; u2=u1+(tc-s.cut)*11; s.uc=u2; s.u1=u1
        s.k=[(0,-a),(a,0),(u1,s.cut),(u2,tc),(u2+.5,tc+.012),(u2+1.1,tc+.10),(u2+2.0,tc+.9)]
        if hitlast: s.k=s.k[:-2]+[(u2+.95,tc+.08)]; s.ub=u2+.95; s.k+=[(s.ub+3.4,tc+4.4),(s.ub+4.8,tc+5.2)]; s.dur=s.ub+(PLAY_T if q.o["결과"]=="땅볼 아웃" else 4.8)
        else: s.ub=None; s.dur=u2+3.4
        s.x,s.y=zip(*s.k)
    def __call__(s,u): return float(np.interp(u,s.x,s.y))
INP=PT[-1]["결과"] in("안타","땅볼 아웃","뜬공 아웃"); CK_=[Clock(q,i==N-1,i==N-1 and INP) for i,q in enumerate(SH)]
NB={"2루타":2,"3루타":3,"홈런":4}.get(PT[-1].get("안타종류"),0); RUN={0:0,2:3.6,3:5.6,4:8.2}[NB]      # 2루타 이상이면 1루를 지나 끝까지 뛰는 장면을 붙인다
CROWD=os.path.join(U.D3,"crowd.mp4"); CW=2.4 if NB==4 and os.path.isfile(CROWD) else 0
if NB: CK_[-1].cw=CK_[-1].ub+4.1; CK_[-1].rn=CK_[-1].ub+4.3+CW; CK_[-1].dur=CK_[-1].rn+RUN
PICK=E.get("결말")=="지정"; ONCE="확률로 뽑지 않고 직접 정한 결말이에요" if PICK else "확률대로 딱 한 번 뽑은 결과예요"
VS,ZN,HW,FN,MT=2.8,(4.2 if HZ else 0),5.4,4.4,(8.0 if E.get("지표화면",True) else 0); ST_=[VS+ZN]
for c in CK_: ST_.append(ST_[-1]+c.dur)
DUR=ST_[-1]+HW+FN+MT
# ---------- 장면 ----------
CR=crouch(-3.2,1.55,-.1,(-.15,-1.3,2.3)); UM=crouch(-6.2,2.5,.55)
def blk(im,cam,p,r,trail=None):
    x,y,k,z=cam.pj(p)
    if z<.4: return
    ball(ImageDraw.Draw(im),x,y,max(r,.121*k))
def trails(A,cam,q,t,n=14,dt=.012):
    pr_=None
    for i in range(n,0,-1):
        s=t-i*dt
        if s<0: continue
        x,y,k,z=cam.pj(q.ball(s))
        if z<.6: continue
        if pr_: A.poly([pr_,(x,y)],(255,236,150),.55*(1-i/n),max(3,.16*k*(1-i/n)+2))
        pr_=(x,y)
def compose(bg,cam,layers,after=None):
    a=np.ascontiguousarray(np.dstack([bg,np.full(bg.shape[:2],255,np.uint8)])); A=Art(a)
    for l in layers: l(A)
    A.s.flush(); return Image.fromarray(cv2.cvtColor(a[...,:3],cv2.COLOR_BGR2RGB))
def v_ump(q,t,shake_=0):
    cam=UCAM; by=q.ball(t)[1]; bp=lambda A:(trails(A,cam,q,t),)
    L=[lambda A:d_pit(A,cam,P_pit(q,t))]
    b=lambda A:d_bat(A,cam,P_bat(q,t))
    L+= [bp,b] if by>2 else [b,bp]; im=compose(UMPBG,cam,L); d=ImageDraw.Draw(im); zbox(d,cam); x,y,k,z=cam.pj(q.ball(t)); 
    if z>.5 and t>=0: ball(d,x,y,max(9,.121*k*1.7))
    return im
def zbox(d,cam,al=None):
    c=[cam.pj((x,1.417,z))[:2] for x,z in((-.83,3.35),(.83,3.35),(.83,1.6),(-.83,1.6))]; d.line(c+[c[0]],fill=WHITE,width=4)
def v_pit(q,t):                           # 투수 눈: 던진 뒤 공을 따라 당겨 본다
    z=ease((t+.05)/.35); h=q.pt.pose(min(t,.05))["head"]; hd=V(.1+.25*h[0],h[1],h[2]+.15); f=3300+2500*z; tg=V(.5*(1-z),0,3.0); cam=Cam(hd,tg,f=f,cy=1010); hc=Cam(hd+V(.0,1.2,.1),hd+V(-.55,-3,-.55),f=1150,cy=1120); far=68
    bg=world(cam,far,True); L=[lambda A:d_back(A,cam),lambda A:d_bat(A,cam,P_bat(q,t)),lambda A:trails(A,cam,q,t) if t>0 else None]
    if M3 and t<.09: L.append(lambda A:d_pit(A,hc,P_pit(q,t),("eLeft",)+(() if t>.0 else ("eRight",))))
    elif t<.09: L.append(lambda A:draw(A,hc,[p for p in parts(q.pt.pose(t),PKIT,skip=("head","body","leg")+(("thr",) if t>.02 else ())) if not(p[0]=="c" and p[5]==PKIT["jersey"])])) 
    im=compose(bg,cam,L); d=ImageDraw.Draw(im); zbox(d,cam)
    if t>=0: blk(im,cam,q.ball(t),9)
    elif t>-.5: x,y,k,z=hc.pj(q.ball(t)); z>.4 and ball(d,x,y,.13*k)
    return im
def v_bat(q,t):                           # 타자 눈
    p=q.bat(t); hd=V(2.75*MX,.55,5.35); k=ease(t/.25) if t>0 else 0; b=q.ball(max(0,t)); tg=V(-.9,54,4.6)*(1-.45*k)+b*.45*k; f=5600-3300*k; cam=Cam(hd,tg,f=f,cy=1010); bg=world(cam,400)
    L=[lambda A:d_pit(A,cam,P_pit(q,t)),lambda A:trails(A,cam,q,t) if t>0 else None]
    im=compose(bg,cam,L); 
    if t>0: blk(im,cam,b,12)
    return im
def v_fly(q,t):                           # 타구를 따라가는 높은 카메라
    s=t-q.tc; b=q.ball(t); e=q.fly(min(s,1.8)); u=ease(s/2.2); tg=V(b[0]*.75,max(60,b[1]*.8+30),b[2]*.35); cam=Cam((14,-62+30*u,46-6*u),tg,f=1500+500*u,cy=1094); bg=world(cam,400)
    base=((-46,92),(-6,140),(46,92),(66,72),(-150,250),(0,318),(140,262))   # 유격·2루·1루 등 수비 위치
    GB=q.o["결과"]=="땅볼 아웃"; HR=q.o.get("안타종류")=="홈런"; lt=1.1 if GB else 2.9
    lf=min(range(0,4) if GB else range(4,7),key=lambda i:np.hypot(base[i][0]-q.fly(lt-.3)[0],base[i][1]-q.fly(lt-.3)[1]))
    def men(A):
        for i,(x,y) in enumerate(base):
            if i==lf: g=q.fly(lt); w=min(1,s/(lt-.1)); g=g*min(1,385/max(1,np.hypot(g[0],g[1]))); x,y=x+(g[0]-x)*w*.97,y+(g[1]-y)*w*.97
            if M3: go=i==lf and s<lt-.1; g=q.fly(lt); d_run(A,cam,x,y,(g[0]-base[i][0],g[1]-base[i][1]) if go else (-x,-y),s*11,1. if go else 0.,"D"); continue
            r=math.sin(s*13) if i==lf and s<lt-.1 else 0; T=torso(V(x,y,3.2),270,270,(0,-.15,1)); T.update(R=V(x-.9,y-.7,3+r*.5),G=V(x+.9,y-.7,3-r*.5),fL=V(x+.45,y+r*1.1,.2+max(0,r)*.5),fR=V(x-.45,y-r*1.1,.2+max(0,-r)*.5),head=V(x,y-.2,5.6),look=V(0,-1,0),t=-1); A.shadow(cam,(x,y,0),1.8,1.4,.3); draw(A,cam,parts(T,PKIT))
        # 타자 주자
        w=min(1,max(0,(s-.5)/4.1)); x,y=2.5*MX+(62-2.5*MX)*w,1+(62-1)*w; r=math.sin(s*15) if w<1 else 0
        if M3 and s>.45: d_run(A,cam,x,y,(1,1),s*11,1. if w<1 else 0.)
        elif M3: d_bat(A,cam,P_bat(q,t))
        T=torso(V(x,y,3.2),45,45,(.12,.12,1)); T.update(R=V(x+.9,y-.2+r*.7,3.6),G=V(x-.4,y+.8-r*.7,3.6),fL=V(x-.4+r*1.2,y+.4+r*1.2,.2+max(0,r)*.7),fR=V(x+.4-r*1.2,y-.4-r*1.2,.2+max(0,-r)*.7),head=V(x+.2,y+.2,5.6),look=V(.7,.7,0),t=-1); K_=dict(KIT,glove=None,toe=(.7,.7,0)); M3 or (A.shadow(cam,(x,y,0),1.8,1.4,.3),draw(A,cam,parts(T,K_)))
        pp=[cam.pj(q.fly(z)) for z in np.arange(0,s,.05)]; pp=[p[:2] for p in pp if p[3]>1]
        for i in range(1,len(pp)): A.poly([pp[i-1],pp[i]],(255,220,90),.35+.6*i/len(pp),7)
        A.shadow(cam,(b[0],b[1],0),1.2,1.2,.5)
    im=compose(bg,cam,[men]); x,y,k,z=cam.pj(b); ball(ImageDraw.Draw(im),x,y,15); return im
# 주루: 1루부터 도착 베이스까지. 내야 안쪽 카메라가 주자를 따라간다
from scipy.interpolate import CubicSpline
_B=63.64; _c=[(0,0),(_B,_B),(0,2*_B),(-_B,_B),(0,0)]; _k=[]
for a,b in zip(_c,_c[1:]): m=V(*a)/2+V(*b)/2; o_=m-V(0,_B); _k+=[a,tuple(m+o_/np.linalg.norm(o_)*5)]
_k=np.array(_k+[_c[-1]],float); _sp=CubicSpline(np.arange(len(_k))/2,_k); _u=np.linspace(1,4,900); _xy=_sp(_u); _L=np.r_[0,np.cumsum(np.hypot(*np.diff(_xy,axis=0).T))]
def runner(A,cam,x,y,f,ph,kit,amp=1.):
    if M3: return d_run(A,cam,x,y,f,ph,amp,"D" if kit is PKIT else "B")
    f=V(f[0],f[1],0); f=f/np.linalg.norm(f); g=V(f[1],-f[0],0); r=math.sin(ph)*amp; P=V(x,y,0); a=math.degrees(math.atan2(f[1],f[0])); T=torso(P+V(0,0,3.2),a,a,tuple(f*.17+V(0,0,1)))
    T.update(R=P+g*.95+f*(.35+r*1.1)+V(0,0,3.7+r*.3),G=P-g*.95+f*(.35-r*1.1)+V(0,0,3.7-r*.3),fL=P-g*.4+f*r*1.7+V(0,0,.2+max(0,-r)*.9),fR=P+g*.4-f*r*1.7+V(0,0,.2+max(0,r)*.9),head=P+f*.28+V(0,0,5.6),look=f,t=-1); A.shadow(cam,(x,y,0),1.8,1.4,.3); draw(A,cam,parts(T,dict(kit,toe=(f[0],f[1],0))))
def v_run(w,tm=0.):                             # w: 0~1
    end=_L[np.argmin(abs(_u-NB))]; l=end*(w if NB==4 else 1-(1-w)**1.25); at=lambda q:V(*[np.interp(q,_L,_xy[:,j]) for j in(0,1)]); p=at(l); f=at(min(end,l+4))-at(max(0,min(end,l+4)-6)); c=V(0,_B-4)
    o_=p-c; n=np.linalg.norm(o_); cp=p-o_/n*min(n,39); cam=Cam((cp[0],cp[1],10.5),(p[0],p[1],4.2),f=1500,cy=1010); bg=world(cam,400 if o_[1]>-20 else 400-300*min(1,(-20-o_[1])/25))
    fld=((-46,92),(-6,140),(46,92),(66,82),(-72,82),(-150,250),(0,318),(140,262)); F_=V(*(o_/n),0)
    def men(A):
        M=[((x,y),"D") for x,y in fld if np.hypot(x-p[0],y-p[1])>9]+([((4.5,-7),"T"),((-1,-9),"T"),((-6,-6),"T")] if NB==4 else [])
        M=[m for m in M if (V(*m[0])-cp)@F_[:2]>4]+[(tuple(p),"R")]
        for (x,y),k in sorted(M,key=lambda m:-((V(*m[0])-cp)@F_[:2])):
            if k=="R": runner(A,cam,x,y,f,l*2*math.pi/(17 if M3 else 12),dict(KIT,glove=None),ease(max(0.,(end-l)/12)) if M3 else 1.)
            elif k=="D": runner(A,cam,x,y,cp-V(x,y)+1e-3,0,PKIT,.0)
            else:                          # 홈에서 두 팔 들고 기다리는 동료
                j=.35*(.5-.5*math.cos(tm*9+x)); T=torso(V(x,y,3.2+j),90,90,(0,.05,1)); T.update(R=V(x+1.1,y+.4,7+j),G=V(x-1.1,y+.4,7+j),fL=V(x-.45,y,.2+j),fR=V(x+.45,y,.2+j),head=V(x,y+.15,5.6+j),look=V(0,1,0),t=-1); M3.man(A,cam,MB,dict(T,fL=T["fL"],poL=V(-.6,-.3,.2),poR=V(.6,-.3,.2)),(0,1,0),RB) if M3 else (A.shadow(cam,(x,y,0),1.8,1.4,.3),draw(A,cam,parts(T,dict(KIT,glove=None,toe=(0,1,0)))))
    im=compose(bg,cam,[men]); d=ImageDraw.Draw(im); done=1+float(np.interp(l,_L,_u))-1+1e-3
    cx,cy,q=540,1482,74; rr(d,(cx-190,cy-140,cx+190,cy+140),fill=(10,14,28),out=(92,108,146)); pt=[(cx,cy+q),(cx+q*1.25,cy),(cx,cy-q),(cx-q*1.25,cy)]; d.line(pt+[pt[0]],fill=(92,108,146),width=5)
    for i,(x,y) in enumerate(pt):
        on=i==(0 if NB==4 and w>=.985 else min(3,int(done))); z=25; d.polygon([(x,y-z),(x+z,y),(x,y+z),(x-z,y)],fill=YEL if on else (50,60,88),outline=WHITE)
    return im
# ---------- 화면 글 ----------
TOP=164                                    # 아이폰 쇼츠 화면에서 위쪽이 잘리지 않는 시작 높이
def head(d,i,o,lab,done=False):
    rr(d,(50,TOP,1030,TOP+170),fill=(10,14,28),out=(92,108,146)); b,s=o["카운트"]; b,s=((b+1,s) if o["결과"]=="볼" else (b,min(3,s+1)) if o["결과"] in("헛스윙","루킹 스트라이크") else (b,min(2,s+1)) if o["결과"]=="파울" else (b,s)) if done else (b,s); text(d,(84,TOP+56),f"{i+1}구",70,YEL,"lm"); text(d,(84,TOP+130),lab,38,CYAN,"lm")
    for j,(l,n,m,c) in enumerate((("볼",b,3,GRN),("스트라이크",s,2,YEL))):
        y=TOP+52+j*66; text(d,(790,y),l,38,WHITE,"rm")
        for z in range(m): x=830+z*56; d.ellipse((x-19,y-19,x+19,y+19),fill=c if z<n else (50,60,88))
nm=lambda o:EASY.get(o["구종"],o["구종"])
MV=E.get("구종_움직임_cm",{}); KA=json.load(open(os.path.join(os.path.dirname(EPF),E["KBO평균파일"]),encoding="utf-8")) if E.get("KBO평균파일") else {}
def kbo(o,k,f):                            # 값 옆에 작게 붙는 괄호. 자료가 없으면 아무것도 안 쓴다
    v=KA.get("구종",{}).get(o["구종"],{}).get(k) if k in("구속_kmh","회전수_rpm","세로_cm","가로_cm") else KA.get("타자",{}).get(k); yr=""
    if isinstance(v,dict): yr=f" ’{v['연도']%100}"; v=v["값"]            # 올해 자료가 아니면 연도를 붙인다
    return f"(KBO 평균 {f(v)}{yr})" if v is not None else ""
def rows(o):
    k=lambda v:f"{v:.0f}km"; L=[("던진 공",f'{nm(o)} {k(o["구속_kmh"])}',kbo(o,"구속_kmh",lambda v:f"{v}km")),("공 회전",f'1분에 {o["회전수_rpm"]:,}번',kbo(o,"회전수_rpm",lambda v:f"{v:,}번"))]
    if o["구종"] in MV:
        m=MV[o["구종"]]; z,x=m["세로_cm"],m["가로_cm"]; n=lambda v:f"{abs(v)}cm"
        L+=[("위아래 움직임",f'{abs(z):.0f}cm {"덜" if z>0 else "더"} 떨어짐',kbo(o,"세로_cm",n)),("옆 움직임",f'{"몸쪽" if (x<0)==RH else "바깥쪽"} {abs(x):.0f}cm',kbo(o,"가로_cm",n))]
    if "스윙속도_kmh" in o:
        m=o["타이밍_ms"]; L.append(("스윙 속도",k(o["스윙속도_kmh"]),kbo(o,"스윙속도_kmh",lambda v:f"{v}km"))); L.append(("타이밍",f"{abs(m)/1000:.3f}초 {'늦음' if m<0 else '빠름'}" if abs(m)>=1 else "거의 정확"))
    if o["결과"]=="헛스윙": L.append(("배트와 공 사이",f'{o["빗나간거리_cm"]:.1f}cm'))
    elif "타구속도_kmh" in o:
        sp=o["방향각"]; w="1루 쪽" if sp>0 else "3루 쪽"; L.append(("타구 속도",k(o["타구속도_kmh"]),kbo(o,"타구속도_kmh",lambda v:f"{v}km")))
        if o["결과"]=="파울": L.append(("간 곳",w))
        else: L.append(("첫 바운드까지" if o["결과"]=="땅볼 아웃" else "비거리",f'{o["첫낙하_m"]}m'))
    return L
CALL={"파울":("파울!",YEL),"헛스윙":("스트라이크!",RED),"루킹 스트라이크":("스트라이크!",RED),"볼":("볼!",GRN),"안타":("쳤다!",YEL),"땅볼 아웃":("쳤다!",YEL),"뜬공 아웃":("쳤다!",YEL)}; WHY={"헛스윙":"배트가 공을 놓쳤다","볼":"참았다","루킹 스트라이크":"지켜봤다"}
def why(o):
    v=o.get("공이_배트보다_위_cm",0); return ("배트 위쪽에 맞은 공" if v>1 else "배트 아래쪽에 맞은 공" if v<-1 else "타이밍이 살짝 어긋난 공") if o["결과"]=="파울" else WHY.get(o["결과"])
def card(im,o,h):                           # 세 칸 표: 이름(왼쪽 맞춤) | 값(오른쪽 맞춤) | KBO 평균(왼쪽 맞춤)
    d=ImageDraw.Draw(im); L=rows(o); y0=TOP+198; mv=o["구종"] in MV; p=72 if len(L)<7 else 64; kb=any(len(q)>2 and q[2] for q in L); X=684 if kb else 990; hh=44+p*len(L)+(38 if mv else 0)
    rr(d,(50,y0,1030,y0+hh),fill=(10,14,28),out=(92,108,146))
    for j,q in enumerate(L):
        if h>.08*j:
            y=y0+22+p*j+p//2
            if j: d.line((84,y-p//2,996,y-p//2),fill=(36,45,74),width=2)
            text(d,(88,y),q[0],38,GREY,"lm"); text(d,(X,y),q[1],46,WHITE if j and q[0]!="비거리" else YEL,"rm",maxw=X-88-d.textlength(q[0],font=F(38))-16)
            if len(q)>2 and q[2]: text(d,(X+18,y+3),q[2],28,(176,186,210),"lm",maxw=996-X-18)
    if mv and h>.4: text(d,(540,y0+hh-28),"움직임은 이 구종의 평균값 · KBO 움직임은 오른손 투수 평균",24,(150,160,186))
def s_zone(t):
    GX=470 if RH else 70; q=SH[0]; im=v_ump(q,-1.35); d=ImageDraw.Draw(im); rr(d,(50,TOP,1030,TOP+175),fill=(10,14,28),out=(92,108,146)); text(d,(W/2,TOP+58),f"{E['타자']['이름']}{HZ['조사']} 잘 치는 곳은?",74,YEL,maxw=920); text(d,(W/2,TOP+136),HZ["기준"]+" · 주심이 본 모습",36,WHITE)
    for r in range(3):
        for c in range(3):
            k0=ease((t-.2-.09*(r*3+c))/.25)
            if k0<=0: continue
            v=HZ["값"][r][c]; k=min(1,max(0,(v-.26)/.24)); col=mix((60,120,235),(240,54,40),k); X,Y=GX+c*180,454+r*180; m=90*(1-k0); d.rectangle((X+m,Y+m,X+180-m,Y+180-m),fill=col,outline=WHITE,width=5); text(d,(X+90,Y+90),f"{int(v*100+.5+1e-9)}%",66,WHITE,sh=True)
    text(d,(GX+270,404),"몸쪽  ←  →  바깥쪽" if RH else "바깥쪽  ←  →  몸쪽",36,WHITE,sh=True)
    if t>1.9:                              # 직구가 평균적으로 오는 자리
        X=GX+540*(HZ["직구_평균위치"][0]+.83)/1.66; Y=454+540*(3.35-HZ["직구_평균위치"][1])/1.75; p=1+.12*math.sin(t*9); d.ellipse((X-62*p,Y-62*p,X+62*p,Y+62*p),outline=YEL,width=9); text(d,(GX+270,1054),HZ["직구문구"],60,YEL,sh=True); text(d,(GX+270,1129),"평균 여기로 와요",60,YEL,sh=True)
    text(d,(W/2,1660),"히트존 자료: "+HZ["자료"],28,GREY,sh=True); return im
def far_m(q,ck,u):                         # 비거리(m): 공이 나아간 만큼 올라가다가 마지막에 추첨 파일의 값에 멈춘다
    d=lambda t:float(np.hypot(*(q.fly(t-q.tc)[:2]-q.fly(0)[:2]))); e=d(ck(ck.ub+3.2)); return round(q.o["첫낙하_m"]*min(1,d(ck(u))/max(1e-6,e))) if u<ck.ub+3.2 else round(q.o["첫낙하_m"])
def dist_box(d,m):
    rr(d,(250,TOP+194,830,TOP+344),fill=(10,14,28),out=YEL); text(d,(292,TOP+270),"비거리",58,WHITE,"lm"); text(d,(790,TOP+268),f"{m}m",112,YEL,"rm")
_cw=[]
def crowd(t):                              # AI로 만든 관중 환호 영상(실제 경기 화면이 아니다)
    if not _cw:
        v=cv2.VideoCapture(CROWD); fps=v.get(5) or 24
        while True:
            ok,f=v.read()
            if not ok: break
            _cw.append(cv2.resize(f,(W,H),interpolation=cv2.INTER_CUBIC))
        v.release(); _cw.append(fps)
    fps=_cw[-1]; return Image.fromarray(cv2.cvtColor(_cw[min(len(_cw)-2,int((t+.6)*fps))],cv2.COLOR_BGR2RGB))
def s_pitch(i,u):
    q,ck,o=SH[i],CK_[i],PT[i]; t=ck(u); last=i==N-1; pov=("투수 1인칭",v_pit) if i%2==0 else ("타자 1인칭",v_bat); h=u-ck.uc
    if last and CW and ck.cw<=u<ck.rn:
        im=crowd(u-ck.cw); d=ImageDraw.Draw(im); head(d,i,o,"관중석",True); text(d,(W/2,1010),"넘어갔다!",190,YEL,sh=True); dist_box(d,round(o["첫낙하_m"])); return im
    if last and NB and u>=ck.rn:
        w=min(1,(u-ck.rn)/(RUN-.9)); im=v_run(w,u-ck.rn); d=ImageDraw.Draw(im); head(d,i,o,"베이스 도는 중 · 빠르게 보기",True); e=u-ck.rn-(RUN-.9)
        if e>0: text(d,(W/2,1225),"홈인!" if NB==4 else f"{NB}루 도착!",int(200*(1+.8*(1-ease(e/.16)))),YEL,sh=True)
        return im
    if last and o["결과"]=="땅볼 아웃" and u>=ck.ub: return s_play(q,u-ck.ub)
    if ck.ub and u>=ck.ub: im=v_fly(q,t); lab="타구 추적"
    elif u<ck.u1: im=pov[1](q,t); lab=pov[0]
    else: im=v_ump(q,t); lab="주심 시점"
    if u<ck.u1 and u<ck.u1 and last and N>1 and u<1.7: text(ImageDraw.Draw(im),(W/2,1480),MSG["마지막공_긴장"],78,YEL,sh=True,maxw=1000)
    if h>=0 and h<.12: im=Image.blend(im,Image.new("RGB",(W,H),WHITE),.55*(1-h/.12))
    if 0<=h<.45: im=shake(im,h,18)
    d=ImageDraw.Draw(im); head(d,i,o,lab,h>.5)
    if t>0 and h<0: text(d,(W/2,1560 if u<ck.u1 else 1590),f'실제로는 {q.T:.2f}초 만에 도착',40,WHITE,sh=True)
    if h>=.12:
        c,col=CALL[o["결과"]]
        if not(ck.ub and u>=ck.ub):
            fk=last and not INP and h>1.5
            if fk: c,col=(DR["최종결과"]+"!",RED if DR["최종결과"]=="삼진" else GRN); z=1+.8*(1-ease((h-1.5)/.16)); text(d,(W/2,1580),ONCE,42,CYAN,sh=True)
            else: z=1+.8*(1-ease((h-.12)/.16))
            text(d,(W/2,1430 if o["결과"]!="안타" else 1470),c,int(190*z),col,sh=True,maxw=1000 if h>.3 else None)
            if h>.6 and why(o) and not (last and h>1.5): text(d,(W/2,1580),why(o),46,WHITE,sh=True)
        if h>.45 and not(last and NB==4 and u>ck.ub+1.3): card(im,o,h-.45)      # 홈런은 공이 보이게 카드를 치운다
        if last and NB==4 and u>ck.ub+1.3: dist_box(d,far_m(q,ck,u))
        if ck.ub and u>ck.ub+2.0:
            w=u-ck.ub-2.0; nmH=o.get("안타종류","") ; T_={"안타":(nmH and {"단타":"안타!"}.get(nmH,nmH+"!"),YEL)}.get(o["결과"],("아웃!",RED)); text(d,(W/2,1330),T_[0],int(230*(1+.8*(1-ease(w/.16)))),T_[1],sh=True)
            if w>.6: text(d,(W/2,1480),f'안타 확률 {PROB["안타"]}%를 뚫었다!' if o["결과"]=="안타" and not PICK else "",72,WHITE,sh=True,maxw=1000)
            if w>.6: text(d,(W/2,1560),ONCE,42,CYAN,sh=True)
    return im
GP={"안타":3,"땅볼 아웃":2,"뜬공 아웃":1}
def s_fin(t):
    im=blurbg(190); d=ImageDraw.Draw(im); e=DR["최종결과"]; key={"삼진":0,"뜬공 아웃":1,"땅볼 아웃":2,"볼넷":4}.get(e,3); text(d,(W/2,300),"한 타석, 모든 결말",86,WHITE,sh=True); text(d,(W/2,390),"시작하기 전에 계산한 예상 확률",44,GREY,sh=True); rr(d,(60,450,1020,1090),fill=(10,14,28),out=(92,108,146))
    for i,(l,v,cc) in enumerate(END):
        k=ease((t-.15-i*.12)/.35); y=525+i*122; on=i==key and t>1.2
        if k>0:
            if on: rr(d,(74,y-60,1006,y+60),fill=(66,56,14),out=YEL,r=20,w=5)
            text(d,(100,y-14),l,46,YEL if on else WHITE,"lm"); text(d,(980,y-14),f"{v*k:.0f}%",62,YEL if on else (170,178,204),"rm"); d.rounded_rectangle((100,y+26,100+max(12,880*v/45*k),y+46),10,fill=YEL if on else (110,120,152))
    if t>1.2: text(d,(W/2,1180),f"오늘{' 고른' if PICK else ' 뽑힌'} 결말은 {(e if NB else '안타') if key==3 else e}!",84,YEL,sh=True,maxw=1000)
    if t>2.2: rr(d,(90,1290,990,1410),fill=YEL,out=YEL,r=56); text(d,(W/2,1350),MSG["마지막_질문"],60,(16,20,34),maxw=860)
    return im
METR=[(m["제목"],dict(빨강=RED,하늘=CYAN,노랑=YEL)[m["색"]],m["줄"]) for m in E["지표"]]
def s_met(t):                             # 계산에 쓴 지표 총정리
    im=blurbg(215); d=ImageDraw.Draw(im); text(d,(W/2,120),"주요 지표 총정리",80,WHITE,sh=True); y=195; n=0
    for ti,c,L in METR:
        k=ease((t-.1-n*.22)/.3); n+=1; h=84+60*len(L)
        if k>0:
            x=(1-k)*80; rr(d,(40+x,y,1040+x,y+h),fill=(14,20,42),out=c,r=26,w=4); text(d,(72+x,y+37),ti,42,c,"lm")
            for j,(a,b) in enumerate(L):
                q=y+100+60*j; d.line((72+x,q-30,1008+x,q-30),fill=(44,54,86),width=2); text(d,(72+x,q),a,34,(186,194,216),"lm"); text(d,(1008+x,q),b,36,WHITE,"rm",maxw=600)
        y+=h+22
    if t>1: text(d,(W/2,y+30),E["지표_참고글"],31,GREY,sh=True); text(d,(W/2,y+92),"화면을 멈추고 천천히 보세요",44,YEL,sh=True)
    if t>1: text(d,(W/2,y+150),"자료: "+E["자료"],26,GREY,sh=True)
    return im
# ---------- 내야 땅볼 수비 플레이: 2루수 포구 → 1루 송구 → 1루수 포구 · 아웃 ----------
# 타구 궤적(q.fly)·속도·방향·첫 바운드·결말 값은 하나도 바꾸지 않고, 그 공을 수비수가 받아 1루로 던지는 장면만 붙인다.
_PS=K([(0.00,.08),(1.20,1.00),(1.55,1.10),(2.05,1.42),(2.95,1.82),(4.20,3.05)])   # 영상 시간 -> 경기 시간(타격 후 초)
def play_s(tau): return float(np.ravel(_PS(min(PLAY_T,max(0.,tau))))[0])
T_C2B,T_S2,T_REL,T_S3,T_C1B=1.20,1.55,2.05,2.85,2.95     # 영상 시간(수비 시퀀스 시작 기준): 포구·송구샷 전환·릴리스·1루샷 전환·1루 포구
S_REL,S_C1B=1.42,1.82                                     # 릴리스·1루 포구 경기 시간(타격 후 초)
def _ss(x): x=min(1.,max(0.,x)); return x*x*(3-2*x)
_PQ=SH[-1]; _pb=_PQ.fly(1.00); PB=V(float(_pb[0]),float(_pb[1]),0.)
F2H=nrm(V(-PB[0],-PB[1],0)); L2H=V(-F2H[1],F2H[0],0)                  # 포구 때 2루수가 보는 방향(홈 쪽)과 왼쪽
F2T=nrm(V(63.64-PB[0],63.64-PB[1],0)); L2T=V(-F2T[1],F2T[0],0)        # 송구 방향(1루 쪽)
BP=V(PB[0]-F2H[0]*2.00,PB[1]-F2H[1]*2.00,0.)                          # 포구 때 2루수 몸 중심
P2B0=V(16.,111.,0.); R2B_DIR=nrm(BP-P2B0)                              # 2루수 출발 위치(1·2루 사이 오른쪽)
P1A=V(62.71,64.87,0.)                                                  # 1루수 몸 중심(왼발은 베이스에)
F1B=nrm(V(PB[0]-P1A[0],PB[1]-P1A[1],0)); L1B=V(-F1B[1],F1B[0],0)
C1=V(P1A[0]+F1B[0]*2.50+L1B[0]*0.30,P1A[1]+F1B[1]*2.50+L1B[1]*0.30,3.30)  # 1루 글러브 포구 지점
REL=V(BP[0]+F2T[0]*1.70+L2T[0]*0.15,BP[1]+F2T[1]*1.70+L2T[1]*0.15,5.45)   # 2루수 릴리스 지점
def _throw_pos(g):                                                     # 송구 공의 경기 시간별 위치
    u=min(1.,max(0.,(g-S_REL)/(S_C1B-S_REL))); P=REL+(C1-REL)*u; P[2]+=1.05*4*u*(1-u); return P
def _basis(deg):
    F=face(deg); return F,V(-F[1],F[0],0)
def _pos2b(s):
    u=1-(1-min(1.,max(0.,s)))**1.6; return P2B0[0]+(BP[0]-P2B0[0])*u,P2B0[1]+(BP[1]-P2B0[1])*u
# 2루수: 뛰어 들어와 포구 → 일어나 pivot → 1루 송구 → 팔로스루
# 값: pelz, 몸방향, 어깨방향, 기울기, 왼발 f/l/z, 오른발 f/l/z, 글러브 f/l/z, 오른손 f/l/z, 글러브팔 꺾임방향(l,f,위), 송구팔 꺾임방향(l,f,위)
# 발·손의 f/l 은 포구 자리(BP)에서 홈 쪽(F2H)·2루수 왼쪽(L2H)으로 잰 거리(ft). 엉덩이 xy 는 _pos2b(s)를 따라간다.
_K2B=K([
 (0.56, 2.82, -78, -82, 0.30,  0.35, 0.50,0.15, -0.40,-0.45,0.55,  1.05, 0.40,2.70,  0.55,-0.50,2.80,  0.50, 0.00,-0.85, -0.35, 0.00,-0.90),
 (0.72, 2.72, -88, -92, 0.40,  0.52, 0.46,0.15, -0.55,-0.48,0.30,  1.30, 0.30,2.20,  0.75,-0.45,2.35,  0.50, 0.00,-0.85, -0.35, 0.00,-0.90),
 (0.86, 2.45,-100,-104, 0.80,  0.70, 0.42,0.15, -0.45,-0.50,0.30,  1.62, 0.24,1.35,  1.10,-0.30,1.50,  0.52, 0.02,-0.85, -0.38, 0.00,-0.90),
 (0.94, 1.95,-104,-102, 1.75,  0.86, 0.42,0.15, -0.86,-0.50,0.15,  1.92, 0.32,0.50,  1.56,-0.12,0.80,  0.56, 0.05,-0.84, -0.42,-0.02,-0.88),
 (1.00, 1.72,-106,-100, 2.25,  1.05, 0.42,0.15, -1.05,-0.52,0.15,  2.00, 0.32,0.20,  1.74,-0.06,0.60,  0.60, 0.05,-0.80, -0.45,-0.05,-0.85),
 (1.06, 1.80,-104,-100, 2.15,  1.02, 0.42,0.15, -1.04,-0.52,0.15,  1.94, 0.30,0.32,  1.82, 0.00,0.50,  0.60, 0.05,-0.80, -0.45,-0.05,-0.85),
 (1.16, 2.20, -98,-112, 1.20,  0.78, 0.40,0.15, -0.55,-0.36,0.34,  1.35, 0.28,1.45,  1.32,-0.42,1.55,  0.50, 0.00,-0.85, -0.75,-0.15,-0.45),
 (1.26, 2.55, -84,-116, 0.60,  0.76, 0.40,0.15, -0.08, 0.25,0.38,  0.95, 0.30,3.15,  0.98,-0.62,3.05,  0.50, 0.00,-0.80, -0.85,-0.30,-0.05),
 (1.34, 2.85, -62, -98, 0.32,  0.66, 0.42,0.15,  0.06, 0.80,0.15,  0.80, 0.32,3.90,  0.94,-0.35,4.55,  0.50, 0.00,-0.80, -0.85,-0.25, 0.30),
 (1.42, 3.00, -42, -78, 0.22,  0.78, 0.36,0.26,  0.02, 1.04,0.15,  0.75, 0.35,4.10,  0.576,1.602,5.45, 0.50, 0.10,-0.80, -0.90,-0.10, 0.35),
 (1.52, 2.98, -38, -60, 0.35,  0.76, 0.32,0.34,  0.02, 1.04,0.15,  0.70, 0.40,3.95,  1.05, 1.95,4.10,  0.50, 0.10,-0.80, -0.60, 0.40,-0.20),
 (1.70, 2.90, -40, -46, 0.32,  0.62, 0.28,0.15,  0.04, 1.00,0.15,  0.55, 0.45,3.80,  1.15, 1.70,3.05,  0.50, 0.10,-0.80, -0.35, 0.45,-0.55),
 (2.00, 2.95, -40, -42, 0.22,  0.48, 0.16,0.15,  0.06, 0.96,0.15,  0.50, 0.45,3.75,  0.55,-0.60,2.90,  0.50, 0.10,-0.80, -0.30, 0.20,-0.90),
 (2.60, 3.05, -42, -42, 0.12,  0.36, 0.06,0.15,  0.20, 0.86,0.15,  0.50, 0.45,3.72,  0.45,-0.65,2.85,  0.50, 0.10,-0.80, -0.30, 0.20,-0.90)])
def _p2b(s):
    pelz,fd,sd,ln,ffl,fll,flz,ffr,flr,frz,gf,gl,gz,rf,rl,rz,ll,lf,lu,rl_,rf_,ru=_K2B(s); x,y=_pos2b(s)
    F,L=_basis(fd); S=_basis(sd)[0]; up=nrm(F*ln+V(0,0,1)); pel=V(x,y,pelz); ch=pel+up*1.56
    P_=lambda f_,l_,z_:V(x+F2H[0]*f_+L2H[0]*l_,y+F2H[1]*f_+L2H[1]*l_,z_)      # 포구 자리 기준(발이 땅에 붙어 있어도 미끄러지지 않는다)
    if s<1.04: lt=_PQ.fly(s)
    elif s<1.22: k=_ss((s-1.04)/.18); lt=_PQ.fly(1.04)*(1-k)+C1*k
    else: lt=_throw_pos(s)
    hd=ch+up*.42+F*.14
    lk=nrm(lt-hd); wk=_ss((1.12-s)/.12)                                               # 공을 파고들 때 고개가 꺾여 묻히지 않게 앞쪽도 함께 본다
    look=nrm(lk*(1-.45*wk)+nrm(F+V(0,0,-.55))*(.45*wk))
    return dict(pel=pel,ch=ch,F=F,S=S,up=up,head=hd,look=look,fL=P_(ffl,fll,flz),fR=P_(ffr,flr,frz),G=P_(gf,gl,gz),R=P_(rf,rl,rz),poL=nrm(L*ll+F*lf+V(0,0,lu)),poR=nrm(L*rl_+F*rf_+V(0,0,ru)),poLegL=nrm(F+L*.55+V(0,0,.12)),poLegR=nrm(F-L*.55+V(0,0,.12)),t=-1)
def _run2b(s):
    x,y=_pos2b(s); T,toe=M3.run_pose(x,y,(float(R2B_DIR[0]),float(R2B_DIR[1])),11.5*s,1.0); return T
def _mixT(Ta,Tb,k):
    T={kk:(Ta[kk] if kk in Ta else Tb[kk])*(1-k)+Tb[kk]*k for kk in("pel","ch","F","S","up","head","look","fL","fR","G","R","poL","poR","poLegL","poLegR")}
    for kk in("F","S","up","look","poL","poR","poLegL","poLegR"): T[kk]=nrm(T[kk])
    T["t"]=-1.; return T
def pose2B(s):
    w=_ss((s-0.56)/0.30); Tf=_p2b(s)
    if w<=0: return _run2b(s)
    if w>=1: return Tf
    return _mixT(_run2b(s),Tf,w)
def _toe2b(s): return _toe(_basis(float(_K2B(s)[2]))[0])
# 1루수: 베이스에 왼발을 붙이고 송구 쪽으로 몸을 뻗어 받는다
# 값: pelz, 기울기, 왼발 f/l/z, 오른발 f/l/z, 글러브 f/l/z, 오른손 f/l/z, 글러브팔 꺾임방향(l,f,위), 오른팔 꺾임방향(l,f,위)
_K1B=K([
 (0.30, 3.00, 0.25, -1.50,0.30,0.15,  0.20,-0.30,0.15,  0.70, 0.32,3.35,  0.25,-0.55,2.90,  0.50, 0.05,-0.85, -0.35,-0.25,-0.88),
 (1.00, 2.95, 0.30, -1.50,0.30,0.15,  0.22,-0.32,0.15,  0.75, 0.32,3.30,  0.28,-0.58,2.85,  0.50, 0.05,-0.85, -0.35,-0.25,-0.88),
 (1.42, 2.86, 0.38, -1.50,0.30,0.15,  0.60,-0.32,0.30,  1.60, 0.32,3.30,  0.10,-0.75,2.80,  0.50, 0.05,-0.85, -0.35,-0.25,-0.88),
 (1.62, 2.80, 0.42, -1.50,0.30,0.15,  1.36,-0.32,0.15,  2.30, 0.30,3.30, -0.45,-0.85,2.90,  0.50, 0.05,-0.85, -0.35,-0.30,-0.85),
 (1.78, 2.72, 0.44, -1.50,0.30,0.15,  1.48,-0.30,0.15,  2.50, 0.30,3.30, -0.90,-1.05,3.00,  0.50, 0.05,-0.85, -0.35,-0.30,-0.85),
 (1.86, 2.73, 0.45, -1.50,0.30,0.15,  1.48,-0.30,0.15,  2.48, 0.30,3.32, -0.95,-1.08,3.02,  0.50, 0.05,-0.85, -0.35,-0.30,-0.85),
 (1.98, 2.79, 0.40, -1.50,0.30,0.15,  1.46,-0.30,0.15,  2.05, 0.30,3.60, -0.45,-0.85,2.95,  0.50, 0.05,-0.85, -0.35,-0.30,-0.85),
 (2.10, 2.95, 0.28, -1.50,0.30,0.15,  1.20,-0.32,0.15,  1.25, 0.30,3.85,  0.00,-0.70,2.95,  0.50, 0.05,-0.85, -0.35,-0.25,-0.88),
 (2.40, 3.05, 0.15, -1.50,0.30,0.15,  0.60,-0.32,0.15,  0.80, 0.32,3.55,  0.25,-0.58,2.95,  0.50, 0.05,-0.85, -0.35,-0.25,-0.88),
 (3.05, 3.02, 0.10, -1.50,0.30,0.15,  0.35,-0.30,0.15,  0.65, 0.33,3.40,  0.28,-0.55,2.95,  0.50, 0.05,-0.85, -0.35,-0.25,-0.88)])
def pose1B(s):
    pelz,ln,ffl,fll,flz,ffr,flr,frz,gf,gl,gz,rf,rl,rz,ll,lf,lu,rl_,rf_,ru=_K1B(s)
    F,L=F1B,L1B; up=nrm(F*ln+V(0,0,1)); pel=V(P1A[0],P1A[1],pelz); ch=pel+up*1.56
    W_=lambda f_,l_,z_:V(pel[0]+F[0]*f_+L[0]*l_,pel[1]+F[1]*f_+L[1]*l_,z_)
    if s<S_REL: lt=_PQ.fly(s)
    elif s<S_C1B: lt=_throw_pos(s)
    elif s<2.05: lt=C1
    else:
        k=_ss((s-2.05)/.25); rx,ry=runner_xy(s); lt=C1*(1-k)+V(rx,ry,4.6)*k
    hd=ch+up*.42+F*.14
    return dict(pel=pel,ch=ch,F=F,S=F,up=up,head=hd,look=nrm(lt-hd),fL=W_(ffl,fll,flz),fR=W_(ffr,flr,frz),G=W_(gf,gl,gz),R=W_(rf,rl,rz),poL=nrm(L*ll+F*lf+V(0,0,lu)),poR=nrm(L*rl_+F*rf_+V(0,0,ru)),poLegL=nrm(F+L*.45+V(0,0,.10)),poLegR=nrm(F-L*.45+V(0,0,.10)),t=-1)

# 타자 주자 김도영: 홈 → 1루 전력 질주
def _run_d(s): s=max(0.,s); return 29.5*(s-0.55*(1-math.exp(-s/0.55)))
def runner_xy(s):
    u=min(1.,_run_d(s)/90.0); off=2.8*_ss((u-0.45)/0.25); return 63.64*u+0.7071*off,63.64*u-0.7071*off
def runner_T(s):
    x,y=runner_xy(s); return M3.run_pose(x,y,(1.,1.),10.5*s+0.5,1.0)[0]
if M3:
    SM2B=M3.Smooth(MP,pose2B,(float(F2H[0]),float(F2H[1]),0.),a=0.05,b=3.10)
    SM1B=M3.Smooth(MP,pose1B,(float(F1B[0]),float(F1B[1]),0.),a=0.05,b=3.10)
_ST_CTX=[(-22.,124.),(-60.,86.)]                                       # 유격수·3루수(서서 보는 자세)
def _toe(F): return (float(F[0]),float(F[1]),0.)
def ball2b(s):                                                         # 2루수가 잡은 뒤 손→송구로 이어지는 공 위치
    if s<=1.10: return SM2B(s)["G"]
    if s<=1.24:
        k=_ss((s-1.10)/.14); T=SM2B(s); return T["G"]*(1-k)+T["R"]*k
    if s<=S_REL: return SM2B(s)["R"]
    return _throw_pos(s)
def _men3(A,cam,items):
    for T,toe,mdl,rule in sorted(items,key=lambda m:-cam.to(m[0]["pel"])[2]):
        M3.man(A,cam,mdl,T,toe,rule,glove=(mdl is MP))
def _trail(A,cam,fn,g,n=14,dg=.012,col=(255,226,120),w=7):
    pr=None
    for i in range(n,0,-1):
        s_=g-i*dg
        if s_<0: continue
        x,y,k,z=cam.pj(fn(s_))
        if z<.6: continue
        if pr is not None: A.poly([pr,(x,y)],col,.5*(1-i/n)+.12,w*(1-i/n*.7))
        pr=(x,y)
def _ttrail(A,cam,g,n=24):
    pts=[cam.pj(_throw_pos(S_REL+(min(g,S_C1B)-S_REL)*i/n)) for i in range(n+1)]; pts=[(p[0],p[1]) for p in pts if p[3]>1]
    for i in range(1,len(pts)): A.poly([pts[i-1],pts[i]],(255,226,120),.3+.55*i/len(pts),7)
def _ball(d,cam,P,rmin=12,mult=1.6):
    x,y,k,z=cam.pj(P)
    if z>.5: ball(d,x,y,max(rmin,.121*k*mult))
def _ctx(it):
    for x,y in _ST_CTX:
        d=nrm(V(-x,-y,0)); it.append((M3.run_pose(x,y,(float(d[0]),float(d[1])),0.,0.)[0],(float(d[0]),float(d[1]),0.),MP,RP))
    return it
def _shot1(q,tau):
    s=play_s(tau)
    if tau<0.95: cam=Cam((20.0,44.0,13.0),(27.0,94.0,1.8),f=1900,cy=1260); far=400      # ①-1 타구가 내야로 굴러온다
    else: cam=Cam((20.0,70.0,11.5),(27.0,96.5,2.3),f=1720+200*_ss((tau-0.95)/0.55),cy=1210); far=400   # ①-2 포구 클로즈업
    bg=world(cam,far)
    it=[(SM2B(s),_toe2b(s),MP,RP),(SM1B(s),_toe(F1B),MP,RP)]; _ctx(it)
    def men(A):
        _trail(A,cam,q.fly,s,n=18,dg=.010)
        _men3(A,cam,it)
    im=compose(bg,cam,[men]); d=ImageDraw.Draw(im)
    if s<0.99: _ball(d,cam,q.fly(s),12,1.7)
    elif s<=1.10: _ball(d,cam,ball2b(s),11,1.6)
    card(im,q.o,0.5+tau); head(d,2,q.o,"내야 포구",True)
    return im
def _shot2(q,tau):
    s=play_s(tau); w=_ss((s-1.14)/0.46); tg=BP*(1-w)+C1*w; tg=V(tg[0],tg[1],2.6)
    cam=Cam((8.0,-42.0,30.0),tg,f=2450,cy=1040); bg=world(cam,400)
    it=[(SM2B(s),_toe2b(s),MP,RP),(SM1B(s),_toe(F1B),MP,RP),(runner_T(s),(0.7,0.7,0.),MB,None)]; _ctx(it)
    def men(A):
        if s>S_REL: _ttrail(A,cam,s)
        elif s<=1.0: _trail(A,cam,q.fly,s,n=18,dg=.010)
        _men3(A,cam,it)
    im=compose(bg,cam,[men]); d=ImageDraw.Draw(im)
    if s<=S_C1B: _ball(d,cam,ball2b(s),13,1.6)
    head(d,2,q.o,"1루 송구",True)
    if tau>T_REL:
        u=tau-T_REL; text(d,(W/2,1560),"1루로 송구!",int(64*(1+.6*(1-ease(u/.16)))),YEL,sh=True)
    return im
def _shot3(q,tau):
    s=play_s(tau); cam=Cam((88.0,92.0,10.0),(50.0,52.0,3.0),f=1700,cy=760); bg=world(cam,150)
    it=[(SM2B(s),_toe2b(s),MP,RP),(SM1B(s),_toe(F1B),MP,RP),(runner_T(s),(0.7,0.7,0.),MB,None)]
    def men(A):
        if s<=S_C1B+0.02: _ttrail(A,cam,min(s,S_C1B))
        _men3(A,cam,it)
    im=compose(bg,cam,[men]); d=ImageDraw.Draw(im)
    if s<S_C1B: _ball(d,cam,_throw_pos(s),14,1.6)
    head(d,2,q.o,"1루 포구",True)
    if tau>=T_C1B:
        w=tau-T_C1B; text(d,(W/2,1230),"아웃!",int(220*(1+.8*(1-ease(w/.16)))),RED,sh=True)
        if w>.25: text(d,(W/2,1400),"1루 송구 → 아웃!",56,WHITE,sh=True)
        if w>.45: text(d,(W/2,1510),ONCE,42,CYAN,sh=True)
    return im
def s_play(q,tau):
    if tau<T_S2: return _shot1(q,tau)
    if tau<T_S3: return _shot2(q,tau)
    return _shot3(q,tau)

def frame(t):
    if t<VS: im=versus(t)
    elif t<VS+ZN: im=s_zone(t-VS)
    elif t<ST_[-1]: i=max(j for j in range(N) if t>=ST_[j]); im=s_pitch(i,t-ST_[i])
    elif t<ST_[-1]+HW: im=how((t-ST_[-1])*1.5)
    elif t<ST_[-1]+HW+FN: im=s_fin(t-ST_[-1]-HW)
    else: im=s_met(t-ST_[-1]-HW-FN)
    D_=ImageDraw.Draw(im); text(D_,(W/2,1700 if t>=VS else 1660),"실제 기록 기반 가상 시뮬레이션 · 확률은 추정",28,GREY,sh=True); E.get("시험영상") and text(D_,(W/2,1752),"시험 영상 · 실제 추첨 결과가 아니에요",32,(255,120,110),sh=True); return im
def audio(path,sr=44100):
    import wave,soundfile as sf
    g=np.random.default_rng(3); n=int(DUR*sr); f=np.fft.rfftfreq(n,1/sr); c=np.fft.irfft(np.fft.rfft(g.standard_normal(n))*np.exp(-(np.log(np.maximum(f,1)/880)/.9)**2),n); c/=abs(c).max(); tt=np.arange(n)/sr; env=np.full(n,.13); y=np.zeros(n); e=np.arange(int(.6*sr))/sr; Nz=lambda:g.standard_normal(len(e))
    crack=1.1*np.exp(-e*60)*(np.sin(2*np.pi*1150*e)+.6*np.sin(2*np.pi*2300*e))+.7*Nz()*np.exp(-e*90); boom=np.exp(-e*7)*np.sin(2*np.pi*(46*e+9*(1-np.exp(-e*14)))); mitt=.9*np.exp(-e*38)*np.sin(2*np.pi*(150-120*e)*e)+.3*Nz()*np.exp(-e*75); wh=np.convolve(Nz(),np.ones(40)/40,"same")*3*np.exp(-((e-.12)/.07)**2)
    vo=np.zeros(n); duck=np.ones(n)
    def add(t,x):
        i=int(t*sr); m=min(len(x),n-i); y[i:i+m]+=x[:m] if m>0 else 0
    def say(t,k):
        p=os.path.join(CALLS,k+".mp3")
        if not os.path.isfile(p): print(f"[알림] 심판 콜 {k}.mp3 가 없어서 소리 없이 간다 (make_calls.py로 만든다)"); return
        x,r0=sf.read(p); x=x.mean(1) if x.ndim>1 else x; x=np.interp(np.arange(int(len(x)*sr/r0))*r0/sr,np.arange(len(x)),x) if r0!=sr else x; x=x/abs(x).max(); i=int(t*sr); m=min(len(x),n-i); vo[i:i+m]+=x[:m]; j=min(n,i+int(.75*sr)); duck[max(0,i-int(.12*sr)):j]=.22
    add(.02,.6*boom); add(.55,boom); say(VS+.05,"play"); add(VS+1.9,.5*boom) if HZ else None
    for i,(q,ck,o) in enumerate(zip(SH,CK_,PT)):
        b=ST_[i]
        for j in range(3): add(b+.15+j*.42,(.35+.12*(i==N-1))*boom)
        add(b+(1.35 if i<N-1 else 1.7),.6*wh); tc=b+ck.uc; r=o["결과"]
        if q.hit: add(tc,crack); add(tc,.6*boom)
        else: add(tc+.05,mitt)
        if r=="헛스윙": add(tc-.1,wh)
        if not ck.ub: say(tc+.16,{"파울":"foul","헛스윙":"strike","루킹 스트라이크":"strike","볼":"ball"}.get(r,"out"))
        if i==N-1 and DR["최종결과"]=="삼진": say(tc+1.5,"out")
        w=tt-tc-.15; am=.5 if r=="안타" else .14; env+=np.where(w>0,am*np.minimum(1,np.maximum(w,0)/.5)*np.exp(-np.maximum(w-(4.6+(RUN+CW if i==N-1 else 0) if r=="안타" else .6),0)*1.1),0)
        if i==N-1 and NB:
            for j in range(1,NB): add(b+ck.rn+(RUN-.9)*j/(NB-1),.35*boom)
        if ck.ub:
            if i==N-1 and r=="땅볼 아웃":
                t0=b+ck.ub; add(t0+T_C2B,1.0*mitt); add(t0+T_C2B,.35*boom); add(t0+T_REL-.10,.55*wh); add(t0+T_C1B,1.1*mitt); add(t0+T_C1B,.35*boom); say(t0+T_C1B+.12,"out")
                w2=tt-(t0+T_C1B+.1); env+=np.where(w2>0,.24*np.minimum(1,w2/.35)*np.exp(-np.maximum(w2-2.4,0)*1.1),0)
            else: say(b+(ck.rn+RUN-.85 if NB in(2,3) else ck.ub+3.35),"homerun" if o.get("안타종류")=="홈런" else "safe" if r=="안타" else "out")
    add(ST_[-1]+HW+1.2,.8*boom); add(ST_[-1]+HW+FN+.1,.5*boom); w=wave.open(path,"wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); duck=np.convolve(duck,np.ones(3000)/3000,"same"); z=np.tanh(y+c*env*1.5)*.6*duck+vo*.92; z=z/max(1,abs(z).max()/.97); w.writeframes((z*32767).astype("<i2").tobytes()); w.close()
if __name__=="__main__":
    print("길이",round(DUR,1),"초 | 공",N,"개 |",DR["최종결과"])
    if A0[2]=="--still":
        L=[1.5]+([VS+3] if HZ else [])
        for c,b in zip(CK_,ST_): L+=[b+c.u1*.8,b+c.uc,b+c.uc+1.2]+([b+c.ub+1.5,b+c.ub+3.6]+([b+c.rn+RUN*z for z in(.05,.3,.6,.8,.97)] if NB and c is CK_[-1] else []) if c.ub else [b+c.uc+2.5])
        L+=[ST_[-1]+4,ST_[-1]+HW+3,DUR-1]
        for a in (L if A0[3]=="auto" else map(float,A0[3].split(","))): frame(a).save(f"{A0[4]}_{a:05.1f}.jpg",quality=90)
        sys.exit()
    AF=["-af","loudnorm=I=-14:TP=-1.2:LRA=14","-ar","48000","-c:a","aac","-b:a","192k","-shortest","-movflags","+faststart"]
    if A0[2]=="--audio": audio(A0[3]); sys.exit()
    if A0[2]=="--sound":
        import tempfile; a=os.path.join(tempfile.mkdtemp(),"a.wav"); L=float(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",A0[3]],capture_output=True,text=True).stdout)
        if abs(L-DUR)>.2: sys.exit(f"영상 길이({L:.1f}초)가 이 편({DUR:.1f}초)과 다르다")
        audio(a); sys.exit(subprocess.call(["ffmpeg","-y","-loglevel","error","-i",A0[3],"-i",a,"-map","0:v","-map","1:a","-c:v","copy",*AF,A0[4]]))
    out=A0[2]; cnt=round(DUR*30)
    if len(A0)<4:                          # 전체: 두 토막을 동시에 만들고 합친다
        import tempfile; T=tempfile.mkdtemp(); q=lambda n:os.path.join(T,n); ps=[subprocess.Popen([sys.executable,os.path.abspath(__file__),EPF,q(f"{i}.mp4"),str(i)]) for i in(0,1)]; audio(q("a.wav"))
        if any([p.wait() for p in ps]): sys.exit("영상 토막 만들기 실패")
        open(q("l.txt"),"w").write("file '0.mp4'\nfile '1.mp4'\n"); sys.exit(subprocess.call(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",q("l.txt"),"-i",q("a.wav"),"-map","0:v","-map","1:a","-c:v","copy",*AF,out]))
    i,n=map(int,(A0[3]+"/2").split("/")[:2]); a,b=cnt*i//n,cnt*(i+1)//n      # 토막 번호/토막 수
    ff=subprocess.Popen(["ffmpeg","-y","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r","30","-i","-","-c:v","libx264","-preset","veryfast","-crf","19","-pix_fmt","yuv420p","-g","30",out],stdin=subprocess.PIPE)
    for i in range(a,b): ff.stdin.write(frame(i/30).tobytes())
    ff.stdin.close(); sys.exit(ff.wait())
