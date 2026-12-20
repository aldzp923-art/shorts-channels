import json, subprocess, sys, math, numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
cfg=json.load(open(sys.argv[1],encoding="utf-8"))
W,H,FPS=1080,1920,30
CREAM=(246,242,233); NAVY=(27,38,64); GREY=(128,134,150); WHITE=(255,255,255); LIGHT=(236,232,224)
LV={1:("기초",(224,122,95)),2:("초등",(232,152,72)),3:("중학",(214,176,62)),4:("수능",(96,160,120)),
    5:("토익",(70,130,190)),6:("고급",(72,88,160)),7:("끝판왕",(124,76,150))}
_fc={}
def F(w,s):
    k=(w,int(s))
    if k not in _fc: _fc[k]=ImageFont.truetype(f"fonts/Pretendard-{w}.otf",int(s))
    return _fc[k]
def EN(s):
    k=("EN",int(s))
    if k not in _fc: _fc[k]=ImageFont.truetype("/usr/share/fonts/truetype/higgsfield/Montserrat-ExtraBold.ttf",int(s))
    return _fc[k]
lv=cfg["level"]; NAME,AC=LV[lv]
EP=int(cfg.get("ep",1))  # 회차 번호. 2편부터 영상 안에도 표시
words=cfg["words"]  # [word,pos,meaning]
# ---------- timeline
T_INTRO=2.3; Q=4.6; T_BOSS=1.4
qstart=[T_INTRO+i*Q for i in range(4)]; boss_s=T_INTRO+4*Q; qstart.append(boss_s+T_BOSS)
score_s=qstart[4]+Q; T=30.0
# ---------- backgrounds
def bg():
    im=Image.new("RGB",(W,H),CREAM); d=ImageDraw.Draw(im)
    for x in range(36,W,54):
        for y in range(36,H,54): d.ellipse((x-2,y-2,x+2,y+2),fill=(232,226,212))
    t=f"LV.{lv}  {NAME}"+(f"  #{EP}" if EP>=2 else ""); f=F("Bold",40); tw=d.textlength(t,font=f)
    d.rounded_rectangle((W-90-tw-56,152,W-90,228),radius=38,fill=AC); d.text((W-90-tw/2-28,190),t,font=f,fill=WHITE,anchor="mm")
    d.text((W/2,1790),"바쁜 하루를 위한 30초 영어",font=F("Medium",34),fill=GREY,anchor="mm")
    return im
def card(im,fill):
    sh=Image.new("L",(W,H),0); ImageDraw.Draw(sh).rounded_rectangle((100,380,980,1500),radius=48,fill=70)
    sh=sh.filter(ImageFilter.GaussianBlur(28)); im.paste((200,192,176),(0,14),sh)
    d=ImageDraw.Draw(im); d.rounded_rectangle((100,380,980,1500),radius=48,fill=fill)
    d.rounded_rectangle((100,380,980,404),radius=12,fill=AC); d.rectangle((100,392,980,404),fill=AC)
    return d
def make_stamp():
    st=Image.new("RGBA",(360,150),(0,0,0,0)); d=ImageDraw.Draw(st); c=AC+(255,)
    d.rounded_rectangle((6,6,354,144),radius=18,outline=c,width=7)
    d.rounded_rectangle((18,18,342,132),radius=12,outline=c,width=2)
    d.text((180,66),"3초 영단어",font=F("Black",60),fill=c,anchor="mm")
    d.text((180,112),"매일 30초 영어 퀴즈",font=F("Bold",24),fill=c,anchor="mm")
    a=np.array(st); rng=np.random.default_rng(3); m=rng.random(a.shape[:2])<0.12
    a[...,3][m]=(a[...,3][m]*0.3).astype("uint8")
    return Image.fromarray(a).rotate(6,resample=Image.BICUBIC,expand=True)
STAMP=make_stamp(); SPOS=(60,95); SC=(SPOS[0]+STAMP.width//2,SPOS[1]+STAMP.height//2)
BASE_NS=bg(); WHITE_NS=BASE_NS.copy(); card(WHITE_NS,WHITE)
BASE=BASE_NS.copy(); BASE.paste(STAMP,SPOS,STAMP)
WHITE_CARD=BASE.copy(); card(WHITE_CARD,WHITE)
NAVY_CARD=BASE.copy(); card(NAVY_CARD,NAVY)
ST0,STD=0.15,0.16
def stamp_on(im,t):
    x=(t-ST0)/STD
    if x<=0: return im
    k=1.8-0.8*ease(x); a=min(1,x)
    s=STAMP.resize((int(STAMP.width*k),int(STAMP.height*k)),Image.BICUBIC)
    if a<1:
        al=np.array(s); al[...,3]=(al[...,3]*a).astype("uint8"); s=Image.fromarray(al)
    im.paste(s,(SC[0]-s.width//2,SC[1]-s.height//2),s); return im
def dots(d,done,cur):
    for i in range(5):
        cx=W/2+(i-2)*56; c=AC if i<done else (226,222,214); r=18 if i==cur else 14
        if i==cur and i>=done: c=AC
        d.ellipse((cx-r,300-r,cx+r,300+r),fill=c)
def ease(x): x=max(0,min(1,x)); return 1-(1-x)**3
def pop(x):  # overshoot scale
    x=max(0,min(1,x)); return 1+0.12*math.sin(math.pi*x)*(1-x)*2 if x<1 else 1
def fit(d,t,font_fn,fs,maxw):
    while d.textlength(t,font=font_fn(fs))>maxw: fs-=4
    return fs
def frame(t):
    if t<T_INTRO:
        im=WHITE_CARD.copy() if t>=ST0+STD else stamp_on(WHITE_NS.copy(),t); d=ImageDraw.Draw(im); a=ease(t/0.35)
        d.text((W/2,620),f"LV.{lv}",font=EN(170*(0.7+0.3*a)),fill=AC,anchor="mm")
        d.text((W/2,800),f"{NAME} 영단어 5문제",font=F("ExtraBold",80),fill=NAVY,anchor="mm")
        if EP>=2: d.text((W/2,470),f"#{EP}",font=EN(56),fill=NAVY,anchor="mm")
        b=ease((t-0.25)/0.35)
        if b>0:
            d.text((W/2,1000),"3초 안에",font=F("Black",120*(0.8+0.2*b)),fill=NAVY,anchor="mm")
            d.text((W/2,1150),"맞혀보세요",font=F("Black",120*(0.8+0.2*b)),fill=NAVY,anchor="mm")
        d.text((W/2,1350),"몇 개 맞히는지 세어보세요",font=F("Medium",44),fill=GREY,anchor="mm")
        return im
    if boss_s<=t<qstart[4]:
        im=BASE.copy(); d=ImageDraw.Draw(im); x=t-boss_s
        sc=ease(x/0.25)
        r=(100+(1-sc)*200,380+(1-sc)*300,980-(1-sc)*200,1500-(1-sc)*300)
        d.rounded_rectangle(r,radius=48,fill=NAVY); dots(d,4,4)
        if sc>0.9:
            d.text((W/2,820),"마지막 문제",font=F("Black",130),fill=WHITE,anchor="mm")
            d.text((W/2,990),(f"난이도 UP  ·  LV.{cfg['boss_level']} 단어" if lv<7 else "LV.7 최고 난도 단어"),font=F("Bold",50),fill=AC,anchor="mm")
        return im
    if t>=score_s:
        im=WHITE_CARD.copy(); d=ImageDraw.Draw(im); x=t-score_s; dots(d,5,-1)
        a=ease(x/0.3)
        d.text((W/2,540),"오늘 당신의 점수는?",font=F("Black",92*(0.85+0.15*a)),fill=NAVY,anchor="mm")
        rows=[("5개","완벽해요. 다음 단계로!" if lv<7 else "완벽해요. 진짜 고수!"),("3-4개","충분히 잘하고 있어요"),("0-2개","내일은 더 맞힐 거예요")]
        for i,(p,q) in enumerate(rows):
            b=ease((x-0.5-i*0.25)/0.3)
            if b<=0: continue
            y=760+i*190+(1-b)*40
            d.rounded_rectangle((180,y-70,900,y+70),radius=36,fill=AC if i==0 else (248,246,241))
            col=WHITE if i==0 else NAVY
            d.text((250,y),p,font=F("Black",56),fill=col,anchor="lm"); d.text((450,y),q,font=F("Bold",44),fill=col,anchor="lm")
        if x>1.4:
            d.text((W/2,1360),"댓글로 점수를 남겨주세요",font=F("ExtraBold",56),fill=NAVY,anchor="mm")
            nxt=f"다음은 LV.{lv+1}" if lv<7 else "LV.7 정복을 축하해요"
            d.text((W/2,1590),nxt,font=F("Bold",46),fill=AC,anchor="mm")
        return im
    qi=max(i for i in range(5) if t>=qstart[i]); x=t-qstart[qi]; boss=qi==4
    word,pos,mean=words[qi]
    im=(NAVY_CARD if boss else WHITE_CARD).copy(); d=ImageDraw.Draw(im)
    fg=WHITE if boss else NAVY; sub=(170,178,196) if boss else GREY
    answered=x>=3.6
    dots(d,qi+(1 if answered else 0),qi)
    lab=(f"마지막 문제  ·  난이도 UP" if lv<7 else "마지막 문제  ·  최고 난도") if boss else f"QUESTION {qi+1}"
    d.text((W/2,480),lab,font=F("Bold",38),fill=AC,anchor="mm")
    fs=fit(d,word,EN,150,760)*pop(x/0.3)
    d.text((W/2,700),word,font=EN(fs),fill=fg,anchor="mm")
    d.text((W/2,830),pos,font=F("Medium",44),fill=sub,anchor="mm")
    if not answered:
        if x>=0.6:
            c=x-0.6; frac=max(0,1-c/3)
            d.rounded_rectangle((220,1000,860,1024),radius=12,fill=(60,72,100) if boss else LIGHT)
            if frac>0.01: d.rounded_rectangle((220,1000,220+640*frac,1024),radius=12,fill=AC)
            n=3-int(c); k=c-int(c)
            d.text((W/2,1200),str(n),font=F("Black",200*(1+0.15*max(0,1-k/0.15))),fill=fg,anchor="mm")
    else:
        a=ease((x-3.6)/0.2)
        d.line((260,980,820,980),fill=(60,72,100) if boss else LIGHT,width=4)
        d.text((W/2,1120),"정답",font=F("Bold",40),fill=AC,anchor="mm")
        mfs=fit(d,mean,lambda s:F("ExtraBold",s),96,760)
        d.text((W/2,1260+(1-a)*30),mean,font=F("ExtraBold",mfs*(0.9+0.1*a)),fill=fg,anchor="mm")
    d.text((W/2,1590),("한 단계 위 단어입니다" if lv<7 else "LV.7에서 가장 어려운 단어") if boss else "3초 안에 뜻을 맞혀보세요",font=F("Bold",46),fill=NAVY,anchor="mm")
    return im
# ---------- thumbnail (python3 render.py cfg.json --thumb out.jpg)
def thumb(path):
    im=WHITE_CARD.copy(); d=ImageDraw.Draw(im)
    d.text((W/2,560),f"LV.{lv}",font=EN(220),fill=AC,anchor="mm")
    d.text((W/2,770),f"{NAME} 영단어",font=F("Black",120),fill=NAVY,anchor="mm")
    d.line((260,890,820,890),fill=LIGHT,width=4)
    w=words[0][0]; d.text((W/2,1020),w,font=EN(fit(d,w,EN,140,720)),fill=NAVY,anchor="mm")
    d.text((W/2,1160),"뜻은?",font=F("Black",80),fill=AC,anchor="mm")
    t=f"#{EP}"; f=EN(84); tw=d.textlength(t,font=f)
    d.rounded_rectangle((W/2-tw/2-56,1275,W/2+tw/2+56,1405),radius=65,fill=NAVY)
    d.text((W/2,1340),t,font=f,fill=WHITE,anchor="mm")
    d.text((W/2,1640),"3초 안에 맞혀보세요",font=F("Black",76),fill=NAVY,anchor="mm")
    im.save(path,quality=92)
if "--thumb" in sys.argv:
    thumb(sys.argv[sys.argv.index("--thumb")+1]); sys.exit(0)
# ---------- audio
SR=44100; N=int(T*SR); mix=np.zeros(N); voice=np.zeros(N)
def load(p,a,b):
    r=subprocess.run(["ffmpeg","-v","error","-ss",str(a),"-to",str(b),"-i",p,"-ac","1","-ar",str(SR),"-f","f32le","-"],capture_output=True)
    s=np.frombuffer(r.stdout,np.float32).astype(float); s/=max(1e-6,np.abs(s).max()); return s*0.9
def place(buf,s,t,g=1.0):
    i=int(t*SR); s=s[:max(0,N-i)]; buf[i:i+len(s)]+=s*g
def tone(fs,dur,dec,amps=None):
    tt=np.arange(int(dur*SR))/SR; amps=amps or [1]*len(fs)
    return sum(a*np.sin(2*np.pi*f*tt) for f,a in zip(fs,amps))*np.exp(-tt/dec)
tick=tone([2200],0.04,0.008); ding=tone([1318.5,1975.5,2637],0.7,0.18,[1,0.6,0.3])
tt=np.arange(int(0.09*SR))/SR; popfx=np.sin(2*np.pi*(380+5000*tt)*tt)*np.exp(-tt/0.03)
rng=np.random.default_rng(1); nz=rng.standard_normal(int(0.45*SR)); env=np.sin(np.linspace(0,np.pi,len(nz)))**2
whoosh=np.convolve(nz,np.ones(40)/40,"same")*env
fan=np.zeros(int(1.2*SR))
for i,f in enumerate([523.25,659.25,783.99,1046.5]):
    s=tone([f,2*f],0.9 if i==3 else 0.25,0.25 if i==3 else 0.08,[1,0.3]); j=int(i*0.09*SR); fan[j:j+len(s)]+=s
hs=cfg["host_seg"]; ws=cfg["word_seg"]
place(voice,load("host.wav",*hs[f"lv{lv}"]),0.1)
place(voice,load("host.wav",*hs["last"]),boss_s+0.05)
place(voice,load("host.wav",*hs["score"]),score_s+0.15)
for i in range(5):
    s=qstart[i]; w=load(cfg.get("words_file","words.wav"),*ws[i])
    place(voice,w,s+0.05); place(voice,w,s+3.7)
    place(mix,popfx,s,0.35)
    for k in range(3): place(mix,tick,s+0.6+k,0.45)
    place(mix,ding,s+3.6,0.35)
place(mix,whoosh,boss_s-0.1,0.25); place(mix,fan,score_s,0.3)
tt2=np.arange(int(0.35*SR))/SR; thud=np.sin(2*np.pi*(95-40*tt2)*tt2)*np.exp(-tt2/0.07)+0.5*rng.standard_normal(len(tt2))*np.exp(-tt2/0.012)
place(mix,thud,ST0+STD-0.01,0.55)
# light music: plucked arpeggio, 112 bpm, C Am F G
beat=60/112; chords=[[261.63,329.63,392.0],[220.0,261.63,329.63],[174.61,220.0,261.63],[196.0,246.94,293.66]]
mus=np.zeros(N); step=beat/2; k=0; t0=0
while t0<T:
    ch=chords[int(t0/(beat*4))%4]; f=ch[k%3]*(2 if k%4==3 else 1)
    place(mus,tone([f,2*f],0.4,0.12,[1,0.25]),t0,0.12);
    if k%8==0: place(mus,tone([ch[0]/2],1.2,0.6),t0,0.18)
    k+=1; t0+=step
fade=np.ones(N); fl=int(1.0*SR); fade[-fl:]=np.linspace(1,0,fl)
duck=np.ones(N)  # music lower under voice
out=voice*0.95+mix+mus*0.55
out*=fade; out/=max(1,np.abs(out).max()/0.95)
out.astype(np.float32).tofile("mix.f32")
# ---------- video
p=subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-",
  "-f","f32le","-ar",str(SR),"-ac","1","-i","mix.f32","-c:v","libx264","-preset","medium","-crf","18","-pix_fmt","yuv420p",
  "-c:a","aac","-b:a","192k","-ac","2","-shortest","-movflags","+faststart",cfg["out"]],stdin=subprocess.PIPE)
for i in range(int(T*FPS)):
    p.stdin.write(frame(i/FPS).tobytes())
p.stdin.close(); p.wait(); print("done",p.returncode)
