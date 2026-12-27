#!/usr/bin/env python3
"""야구 채널 렌더러: 데이터 JSON -> 1080x1920 mp4 (Pillow + ffmpeg만 사용)
  python3 render_baseball.py ep01_misiorowski.json out.mp4
  python3 render_baseball.py ep01_misiorowski.json --still 10.5 a.jpg   # 한 장면만
  python3 render_baseball.py ep01_misiorowski.json --check              # 데이터 검사만
글꼴: 환경변수 BASEBALL_FONT > 공통도구/fonts > 시스템 후보. 굵은 글꼴이 없으면 테두리로 굵게 보정.
이미지: 야구채널/assets/<파일명>.png (투명 배경, 전신). 없으면 임시 실루엣을 쓰고 화면에 표시.
좌표: 포수 시점, 피트. 투구 값은 y=50ft 기준 속도·가속도이며 궤적은 여기서 계산한다."""
import json, math, os, subprocess, sys, time
from PIL import Image, ImageDraw, ImageFont, ImageFilter
HERE=os.path.dirname(os.path.abspath(__file__)); ASSETS=os.path.join(HERE,"..","assets")
NAVY=(12,20,38); PANEL=(20,31,56); WHITE=(255,255,255); GREY=(168,180,204); YEL=(255,209,71); RED=(255,92,80); CYAN=(92,205,255); LINE=(62,80,120)

# ---------- 데이터 검사 ----------
PITCH=["mph","extension_ft","y0","x0","z0","vx0","vy0","vz0","ax","ay","az","plate_x","plate_z","sz_top","sz_bot","slowmo"]
def check(c):
    bad=[f"pitch.{k}" for k in PITCH if c["pitch"].get(k) is None]
    bad+=[f"pitcher.{k}" for k in("name","avg_mph","max_mph","era","so","ba_against") if c["pitcher"].get(k) is None]
    for b in c["batters"]:
        bad+=[f"{b.get('id')}.{k}" for k in("rank","name","bats","prob","zone_data") if b.get(k) is None]
        if b.get("zone_data")=="statcast" and not b.get("high_fastball"): bad.append(f"{b['id']}.high_fastball")
    if bad: sys.exit("필수값이 비어 있어 멈춤: "+", ".join(bad))
    rk=sorted(c["batters"],key=lambda b:b["rank"])
    if [b["rank"] for b in rk]!=list(range(1,len(rk)+1)) or any(a["prob"]<b["prob"] for a,b in zip(rk,rk[1:])): sys.exit("순위와 확률 순서가 맞지 않음")
    s=c["scenes"]
    if any(a["end"]!=b["start"] for a,b in zip(s,s[1:])): sys.exit("장면 시간이 이어지지 않음")

# ---------- 궤적 ----------
PLATE_Y=17/12
class Pitch:
    def __init__(s,p):
        s.p=p; s.t0=s.at(60.5-p["extension_ft"]); s.t1=s.at(PLATE_Y); s.T=s.t1-s.t0
        x,_,z=s.pos(s.T)
        if abs(x-p["plate_x"])>.1 or abs(z-p["plate_z"])>.1: sys.exit(f"궤적 계산이 기록된 도착 위치와 다름: {x:.2f},{z:.2f}")
        t=s.t1; s.vaa=math.degrees(math.atan2(p["vz0"]+p["az"]*t,-(p["vy0"]+p["ay"]*t)))
    def at(s,y):
        p=s.p; a,b,c=p["ay"]/2,p["vy0"],p["y0"]-y; return (-b-math.sqrt(b*b-4*a*c))/(2*a)
    def pos(s,t):
        t+=s.t0; p=s.p; return tuple(p[k+"0"]+p["v"+k+"0"]*t+p["a"+k]*t*t/2 for k in "xyz")

# ---------- 글꼴 ----------
def find_font():
    c=[os.environ.get("BASEBALL_FONT","")]
    d=os.path.join(HERE,"..","..","공통도구","fonts")
    if os.path.isdir(d): c+=[os.path.join(d,f) for f in sorted(os.listdir(d)) if f.lower().endswith((".ttf",".otf",".ttc"))]
    n="/usr/share/fonts/"
    c+=[n+"opentype/noto/NotoSansCJK-Black.ttc",n+"opentype/noto/NotoSansCJK-Bold.ttc",n+"pickle-hwp/NotoSansCJKkr-Regular.ttf",n+"opentype/noto/NotoSansCJK-Regular.ttc"]
    for f in c:
        if f and os.path.isfile(f): return f
    try:
        f=subprocess.run(["fc-match","-f","%{file}",":lang=ko"],capture_output=True,text=True).stdout.strip()
        if os.path.isfile(f): return f
    except OSError: pass
    sys.exit("한글 글꼴을 찾지 못함. BASEBALL_FONT에 글꼴 경로를 넣어 주세요.")
FONT=find_font(); BOLD=any(k in os.path.basename(FONT) for k in("Bold","Black","Heavy")); _f={}
def F(s):
    s=int(s)
    if s not in _f: _f[s]=ImageFont.truetype(FONT,s,index=1 if "CJK" in FONT and FONT.endswith(".ttc") else 0)
    return _f[s]
def text(d,xy,t,s,fill=WHITE,anchor="mm",maxw=None,sh=False):
    while maxw and d.textlength(t,font=F(s))>maxw: s-=2
    w=0 if BOLD else max(1,round(s/34))
    if sh: d.text((xy[0],xy[1]+s*.06),t,font=F(s),fill=(0,0,0),anchor=anchor,stroke_width=w+5,stroke_fill=(0,0,0))
    d.text(xy,t,font=F(s),fill=fill,anchor=anchor,stroke_width=w,stroke_fill=fill)
ease=lambda x:1-(1-max(0,min(1,x)))**3
mix=lambda a,b,k:tuple(int(p+(q-p)*k) for p,q in zip(a,b))

# ---------- 캐릭터(이미지 없으면 실루엣) ----------
# 관절 좌표: 가로는 몸 중심 기준, 세로는 발=0, 키=1. 타자는 투수가 오른쪽에 있는 우타자 기준.
POSE={
 "stance":dict(head=(.02,.91),body=[(0,.79),(-.04,.5)],legs=[[(-.05,.5),(-.13,.27),(-.2,.02)],[(-.02,.5),(.12,.27),(.19,.02)]],arms=[[(-.02,.77),(-.18,.66),(-.17,.82)],[(.03,.76),(-.02,.66),(-.17,.82)]],bat=[(-.17,.84),(-.33,1.16)]),
 "swing":dict(head=(-.03,.89),body=[(-.03,.78),(-.02,.49)],legs=[[(-.04,.5),(-.12,.24),(-.27,.03)],[(0,.5),(.15,.27),(.25,.02)]],arms=[[(-.05,.75),(.1,.64),(.24,.62)],[(.02,.75),(.14,.68),(.24,.62)]],bat=[(.22,.62),(.62,.66)]),
 "windup":dict(head=(0,.92),body=[(0,.8),(-.01,.5)],legs=[[(-.04,.5),(-.05,.26),(-.05,.02)],[(.03,.5),(.2,.6),(.13,.33)]],arms=[[(-.08,.78),(-.13,.64),(.02,.68)],[(.08,.78),(.14,.64),(.02,.68)]]),
 "release":dict(head=(.05,.8),body=[(.02,.68),(.02,.42)],legs=[[(.0,.42),(-.16,.27),(-.3,.12)],[(.04,.42),(.1,.22),(.08,.0)]],arms=[[(-.06,.68),(-.2,.72),(-.27,.88)],[(.1,.66),(.2,.55),(.12,.48)]])}
_c={}; MISSING=set()
def figure(name,pose,h,flip=False,col=(214,224,244)):
    h=int(h); k=(name,pose,h,flip)
    if k in _c: return _c[k]
    path=os.path.join(ASSETS,name or "")
    if name and os.path.isfile(path):
        im=Image.open(path).convert("RGBA"); im=im.crop(im.getchannel("A").getbbox()); im=im.resize((max(1,im.width*h//im.height),h),Image.LANCZOS)
    else:
        MISSING.add(name); S=2; H=h*S; im=Image.new("RGBA",(int(H*1.4),int(H*1.25))); d=ImageDraw.Draw(im); P=POSE[pose]
        q=lambda p:(im.width/2+p[0]*H,im.height-4*S-p[1]*H*.97)
        def limb(pts,w,c):
            pts=[q(p) for p in pts]; w=int(w*H); d.line(pts,fill=c,width=w,joint="curve")
            for x,y in pts: d.ellipse((x-w/2,y-w/2,x+w/2,y+w/2),fill=c)
        dk=mix(col,(0,0,0),.28)
        if "bat" in P: limb(P["bat"],.03,(214,160,96))
        limb(P["legs"][0],.085,dk); limb(P["arms"][0],.06,dk); limb(P["legs"][1],.09,col); limb(P["body"],.19,col); limb(P["arms"][1],.062,col)
        x,y=q(P["head"]); r=.068*H; d.ellipse((x-r,y-r,x+r,y+r),fill=col); d.pieslice((x-r*1.12,y-r*1.2,x+r*1.12,y+r*1.0),180,360,fill=CYAN)
        im=im.resize((im.width//S,im.height//S),Image.LANCZOS)
    if flip: im=im.transpose(Image.FLIP_LEFT_RIGHT)
    _c[k]=im; return im
def put(im,s,cx,bottom): im.paste(s,(int(cx-s.width/2),int(bottom-s.height)),s)

# ---------- 배경 ----------
W,H=1080,1920
CAM_Y,CAM_Z,FOC,HOR=-5.0,3.6,1500,900      # 포수 뒤 카메라
def proj(x,y,z):
    k=FOC/(y-CAM_Y); return W/2+x*k,HOR-(z-CAM_Z)*k,k
def grad(a,b,h):
    g=Image.new("RGB",(1,h)); g.putdata([mix(a,b,i/max(1,h-1)) for i in range(h)]); return g.resize((W,h))
def field():
    im=Image.new("RGB",(W,H)); im.paste(grad((8,13,30),(34,54,98),820),(0,0)); d=ImageDraw.Draw(im)
    d.rectangle((0,640,W,850),fill=(24,34,60))
    import random; r=random.Random(7)
    for _ in range(2600):
        x,y=r.randrange(W),r.randrange(645,845); d.rectangle((x,y,x+4,y+5),fill=mix((40,54,90),(130,142,176),r.random()**2))
    d.rectangle((0,845,W,905),fill=(18,62,56))
    im.paste(grad((40,112,62),(24,76,44),H-905),(0,905)); d=ImageDraw.Draw(im)
    x,y,k=proj(0,60.5,0); d.ellipse((x-9*k,y-1.6*k-4,x+9*k,y+1.6*k+8),fill=(158,108,70))
    d.ellipse((-260,1500,W+260,2300),fill=(150,102,66))
    pl=[proj(a,b,0)[:2] for a,b in((-.71,1.42),(.71,1.42),(.71,.7),(0,0),(-.71,.7))]; d.polygon(pl,fill=(240,240,236))
    gl=Image.new("RGB",(W,H)); g=ImageDraw.Draw(gl)
    for cx in(170,910):
        g.ellipse((cx-190,150,cx+190,470),fill=(120,140,190))
    gl=gl.filter(ImageFilter.GaussianBlur(70)); from PIL import ImageChops; im=ImageChops.add(im,gl); d=ImageDraw.Draw(im)
    for cx in(170,910):
        d.rectangle((cx-6,360,cx+6,640),fill=(44,56,88))
        for i in range(4):
            for j in range(3): d.ellipse((cx-86+i*46,268+j*36,cx-56+i*46,298+j*36),fill=(255,250,226))
    return im
def dark(im,k): return Image.blend(im,Image.new("RGB",im.size,NAVY),k)
def ball(d,x,y,r):
    d.ellipse((x-r,y-r,x+r,y+r),fill=(250,250,246),outline=(190,190,190))
    if r>14:
        w=max(2,int(r/9)); d.arc((x-r*1.75,y-r,x-r*.25,y+r),-52,52,fill=(214,48,48),width=w); d.arc((x+r*.25,y-r,x+r*1.75,y+r),128,232,fill=(214,48,48),width=w)
def rr(d,b,fill=PANEL,out=LINE,r=34,w=3): d.rounded_rectangle(b,radius=r,fill=fill,outline=out,width=w)

class Show:
    def __init__(s,c):
        s.c=c; s.p=Pitch(c["pitch"]); s.bg=field(); s.dk=dark(s.bg,.72); s.sc={x["id"]:x for x in c["scenes"]}; s.dur=c["scenes"][-1]["end"]
        s.by={b["id"]:b for b in c["batters"]}; s.rk=sorted(c["batters"],key=lambda b:b["rank"]); s.km=lambda m:m*1.609344
    def frame(s,t):
        for x in s.c["scenes"]:
            if t<x["end"]: break
        im,d=getattr(s,"s_"+x["id"])(t-x["start"],x["end"]-x["start"])
        text(d,(W/2,1600),s.c["disclaimer"]+(" · 임시 그림" if MISSING else ""),30,GREY,sh=True)
        return im
    def pitcher_at(s,im,pose,scale=1):
        x,y,k=proj(0,58,.8); a=s.c["pitcher"]; put(im,figure(a["images"][pose],pose,6.6*k*scale,a.get("throws")=="L"),x,y)
    def trail(s,d,u,n=16,dt=.006):
        for i in range(n,0,-1):
            v=u-i*dt
            if v>0:
                x,y,k=proj(*s.p.pos(v)); r=max(2,.12*k*(1-i/(n+4))); d.ellipse((x-r,y-r,x+r,y+r),fill=mix((255,226,130),(214,120,60),i/n))
    def board(s,d,y,label,val,sub=None):
        rr(d,(150,y,930,y+250),fill=(8,14,26),out=(92,108,146)); text(d,(W/2,y+52),label,42,GREY); text(d,(W/2,y+150),val,120,YEL,maxw=720)
        if sub: text(d,(W/2,y+224),sub,30,GREY)
    def s_hook(s,t,D):
        rel=.75; im=s.bg.copy()
        z=1+.55*ease(t/rel) if t<rel else 1.55
        big=im.resize((int(W*z),int(H*z)),Image.BILINEAR,box=None); ox=int((W*z-W)/2); oy=int(HOR*z-HOR); im=big.crop((ox,oy,ox+W,oy+H))
        a=s.c["pitcher"]; pose="windup" if t<rel*.7 else "release"
        put(im,figure(a["images"][pose],pose,430,a.get("throws")=="L"),W/2,1130); d=ImageDraw.Draw(im)
        if t>=rel:
            u=min(1,(t-rel)/.62); x0,y0=W/2-116,752; e=u**2.6; x,y=x0+(W/2+40-x0)*e,y0+(980-y0)*e
            for i in range(10,0,-1):
                v=max(0,u-i*.02)**2.6; r=8+190*v; X,Y=x0+(W/2+40-x0)*v,y0+(980-y0)*v; d.ellipse((X-r*.7,Y-r*.7,X+r*.7,Y+r*.7),fill=mix((255,220,120),(180,120,70),i/10))
            ball(d,x,y,10+250*e)
        s.board(d,250,"최고 구속",f"{s.km(s.c['pitcher']['max_mph'])*ease(t/.7):.1f}km")
        cap=s.sc["hook"].get("caption",""); a,b=cap.split(", ",1) if ", " in cap else (cap,"")
        text(d,(W/2,1330),a+("," if b else ""),92,WHITE,sh=True,maxw=960); text(d,(W/2,1450),b,92,YEL,sh=True,maxw=960); return im,d
    def s_pitcher(s,t,D):
        im=s.dk.copy(); a=s.c["pitcher"]; d=ImageDraw.Draw(im)
        text(d,(W/2,240),a["team"],46,CYAN); text(d,(W/2,330),a["name"],92,maxw=960)
        put(im,figure(a["images"]["windup"],"windup",620,a.get("throws")=="L"),W/2,1030); d=ImageDraw.Draw(im)
        rows=[("평균 구속",f"{s.km(a['avg_mph']):.0f}km"),("피안타율",f"{a['ba_against']:.3f}"[1:]),("평균자책점",f"{a['era']:.2f}"),("탈삼진",f"{a['so']}개")]
        for i,(l,v) in enumerate(rows):
            k=ease((t-.25-i*.45)/.35)
            if k>0:
                x=90+(i%2)*460; y=1070+(i//2)*200+(1-k)*50; rr(d,(x,y,x+440,y+180)); text(d,(x+220,y+46),l,38,GREY); text(d,(x+220,y+118),v,78,YEL)
        if t>2.3 and a.get("award"): text(d,(W/2,1520),a["award"],60,WHITE,sh=True,maxw=900)
        return im,d
    def s_pitch(s,t,D):
        p=s.c["pitch"]; T=s.p.T; Q=(p.get("plate_time") or T)/T   # 화면 초는 공식 비행시간에 맞춘다(측정 끝점 차이 약 2%)
        a,b=.35,.35+T*Q+.3; slow=t>=b
        u=((t-b)/p["slowmo"] if slow else t-a)/Q
        im=s.bg.copy(); s.pitcher_at(im,"release" if u>=0 else "windup",1.25); d=ImageDraw.Draw(im); v=max(0,min(T,u))
        L,R=-.708,.708; q=[proj(x,PLATE_Y,z)[:2] for x,z in((L,p["sz_top"]),(R,p["sz_top"]),(R,p["sz_bot"]),(L,p["sz_bot"]))]
        d.line(q+[q[0]],fill=WHITE,width=5)
        if u>=0:
            s.trail(d,v); x,y,k=proj(*s.p.pos(v)); ball(d,x,y,max(13,.121*k*1.25))
        text(d,(W/2,250),"10배 느리게" if slow and p["slowmo"]==10 else f"{p['slowmo']}배 느리게" if slow else "실제 속도",76,YEL if slow else WHITE,sh=True)
        text(d,(W/2,350),f"{s.km(p['mph']):.1f}km 실제 투구 궤적",42,GREY,sh=True)
        text(d,(W/2,490),f"{v*Q:.2f}초",130,WHITE,sh=True); text(d,(W/2,590),"손을 떠나 홈플레이트까지",42,GREY,sh=True); return im,d
    def zone(s,d,box,b,k):
        p=s.c["pitch"]; x0,y0,x1,y1=box; rr(d,box)
        pw=(x1-x0)*.62; cx=(x0+x1)/2; S=pw/1.417; zh=(p["sz_top"]-p["sz_bot"])*S; top=y0+96; L=cx-pw/2
        if b["zone_data"]=="statcast":
            v=b["high_fastball"]["ba"]; d.rectangle((L,top,L+pw,top+zh/3),fill=mix((52,98,190),(222,72,62),min(1,v/.3)))
        for i in range(4):
            d.line((L+pw*i/3,top,L+pw*i/3,top+zh),fill=GREY,width=3); d.line((L,top+zh*i/3,L+pw,top+zh*i/3),fill=GREY,width=3)
        text(d,(cx,y0+48),"이 공이 온 자리",34,GREY)
        if k>0: ball(d,cx+p["plate_x"]*S,top+(p["sz_top"]-p["plate_z"])*S,26*(2-ease(k)))
        y=top+zh+44; h=b.get("high_fastball")
        if h:
            text(d,(cx,y),f"높은 강속구 타율 {h['ba']:.3f}".replace(" 0."," ."),36,WHITE,maxw=x1-x0-30); text(d,(cx,y+48),f"2025~26 · {h['ab']}타수"+(" (표본 적음)" if h["ab"]<30 else ""),28,GREY,maxw=x1-x0-30)
        else: text(d,(cx,y),"구역 데이터 없음",36,WHITE); text(d,(cx,y+48),"KBO 기록 환산 추정",28,GREY)
    def bar(s,d,y,b,k):
        m=.25; text(d,(100,y),"안타 확률(추정)",40,GREY,"lm"); text(d,(980,y),f"약 {b['prob']*100*k:.1f}%",84,YEL,"rm")
        d.rounded_rectangle((100,y+62,980,y+104),21,fill=(38,52,86)); w=880*b["prob"]/m*k
        if w>42: d.rounded_rectangle((100,y+62,100+w,y+104),21,fill=YEL)
    def card(s,b,t):
        im=s.dk.copy(); d=ImageDraw.Draw(im); k=ease(t/.3)
        text(d,(100-(1-k)*200,290),f"{b['rank']}위",150,YEL,"lm"); text(d,(980+(1-k)*200,290),b["name"],130,WHITE,"rm")
        text(d,(980,395),"좌타자" if b["bats"]=="L" else "우타자",40,CYAN,"rm")
        pose="swing" if t>1.1 else "stance"; put(im,figure(b["images"][pose],pose,570,b["bats"]=="L"),375 if b["bats"]=="L" else 215,1180); d=ImageDraw.Draw(im)
        s.zone(d,(570,480,1000,1180),b,(t-.75)/.35); s.bar(d,1330,b,ease((t-1.3)/.9))
        if b.get("note") and t>2.2: text(d,(W/2,1510),b["note"],50,CYAN,maxw=900)
        return im,d
    def s_batters(s,t,D):
        L=s.rk[:0:-1]; e=D/len(L); i=min(len(L)-1,int(t/e)); return s.card(L[i],t-i*e)
    def s_top1(s,t,D):
        b=s.rk[0]
        if t<4.6 or not b.get("swing"): return s.card(b,t)
        t-=4.6; w=b["swing"]; im=s.dk.copy(); d=ImageDraw.Draw(im); va=s.p.vaa
        text(d,(W/2,240),f"{b['name']}, 왜 1위일까?",84,maxw=960)
        rr(d,(70,350,1010,1010)); cx,cy=560,680; k=ease(t/1.0)
        # 옆에서 본 그림: 공은 왼쪽에서 내려오고 배트는 오른쪽에서 올라간다(각도만 실제 값)
        a=math.radians(va); x0=130; X=x0+(cx-x0)*k; Y=lambda x:cy+(cx-x)*math.tan(a)
        d.line((x0,Y(x0),X,Y(X)),fill=YEL,width=8); ball(d,X,Y(X),30)
        k2=ease((t-1.0)/.9); g=math.radians(w["attack_deg"]); x1=950
        if k2>0:
            Z=x1+(cx+40-x1)*k2; f=lambda x:cy+(x-cx)*math.tan(g); d.line((x1,f(x1),Z,f(Z)),fill=CYAN,width=12); d.ellipse((Z-22,f(Z)-22,Z+22,f(Z)+22),fill=(214,160,96))
        text(d,(120,440),f"공은 {abs(va):.1f}° 내려오고",46,YEL,"lm")
        if t>1.0: text(d,(960,930),f"배트는 {w['attack_deg']}° 올라간다",46,CYAN,"rm")
        rows=[("배트 스피드",f"{s.km(w['bat_mph']):.0f}km/h"),("열린 스탠스",f"{w['stance_open_deg']}°")]
        for i,(l,v) in enumerate(rows):
            if t>2.2+i*.5: x=90+i*460; rr(d,(x,1050,x+440,1230)); text(d,(x+220,1096),l,38,GREY); text(d,(x+220,1168),v,76,WHITE)
        s.bar(d,1330,b,1); return im,d
    def s_twist(s,t,D):
        w=s.c["twist"]; b=s.by[w["batter_id"]]; im=s.dk.copy(); pose="swing" if t>.9 else "stance"
        put(im,figure(b["images"][pose],pose,760,b["bats"]=="L"),W/2,1230); d=ImageDraw.Draw(im)
        text(d,(W/2,270),w["text"][0],82,WHITE,sh=True,maxw=960); text(d,(W/2,385),w["text"][1],82,WHITE,sh=True,maxw=960)
        if t>1.0:
            for i in range(26):
                u=i/25*ease((t-1.0)/1.4); x=W/2+180+u*330; y=760-math.sin(u*2.2)*300; r=7; d.ellipse((x-r,y-r,x+r,y+r),fill=YEL)
            ball(d,x,y,24)
        if t>1.4: text(d,(W/2,1370),b["name"],150,YEL,sh=True); text(d,(W/2,1490),b["note"],50,CYAN,maxw=900)
        return im,d
    def s_final(s,t,D):
        im=s.dk.copy(); d=ImageDraw.Draw(im); text(d,(W/2,225),"최종 순위",92); rr(d,(80,310,1000,1370),fill=(8,14,26),out=(92,108,146))
        for i,b in enumerate(s.rk):
            if t>i*.07:
                y=390+i*140; c=YEL if i==0 else WHITE; text(d,(140,y),str(b["rank"]),72,c,"lm"); text(d,(250,y),b["name"],72,c,"lm"); text(d,(940,y),f"{b['prob']*100:.1f}%",72,c,"rm")
        text(d,(W/2,1420),f"안타 확률 추정치, 오차 ±{s.c['prob_error']*100:.0f}%p",34,GREY); text(d,(W/2,1510),s.c["outro"],54,CYAN,maxw=940); return im,d

def main():
    a=sys.argv[1:]
    if len(a)<2: sys.exit(__doc__)
    c=json.load(open(a[0],encoding="utf-8")); check(c); s=Show(c); fps=c["video"]["fps"]
    print(f"글꼴 {os.path.basename(FONT)}{'' if BOLD else ' (테두리로 굵게)'} | 비행시간 {s.p.T:.4f}초 (공식 {c['pitch'].get('plate_time')}) | 진입각 {s.p.vaa:.2f}°")
    if a[1]=="--check": return
    if a[1]=="--still": s.frame(float(a[2])); s.frame(float(a[2])).save(a[3],quality=92); return
    s.frame(2.1); s.frame(12.5); n=round(s.dur*fps); t0=time.time()
    au=c.get("audio"); ai=["-i",os.path.join(os.path.dirname(os.path.abspath(a[0])),au),"-af","loudnorm=I=-14:TP=-1.5:LRA=11,apad"] if au else ["-f","lavfi","-i","anullsrc=r=48000:cl=stereo"]
    ff=subprocess.Popen(["ffmpeg","-y","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(fps),"-i","-",*ai,"-t",str(s.dur),"-c:v","libx264","-preset","veryfast","-crf","19","-pix_fmt","yuv420p","-c:a","aac","-b:a","160k","-ar","48000","-movflags","+faststart",a[1]],stdin=subprocess.PIPE)
    for i in range(n): ff.stdin.write(s.frame(i/fps).tobytes())
    ff.stdin.close()
    if ff.wait(): sys.exit("ffmpeg 실패")
    print(f"완료 {a[1]} | {n}프레임 | {time.time()-t0:.0f}초" + (f" | 임시 실루엣 {len(MISSING)}장" if MISSING else ""))
if __name__=="__main__": main()
