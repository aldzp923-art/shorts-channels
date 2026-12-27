# 하나부터 열까지 - 모자 지구본 디자인 렌더러 (노란 바탕). fig_1..10.png(숫자 카드 든 지구본), profile2.png 필요.
import json, subprocess, sys, math, numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
cfg=json.load(open(sys.argv[1],encoding="utf-8"))
W,H,FPS=1080,1920,30
Y=(249,205,89); NAVY=(27,38,64); GREY=(128,134,150); WHITE=(255,255,255); LIGHT=(236,232,224); DIM=(150,112,30)
AC=tuple(cfg.get("accent",[188,0,45]))
FD=cfg.get("font_dir","fonts"); AD=cfg.get("asset_dir",".")
NF=cfg.get("native_font","NotoSansJP.ttf"); FLAG=cfg.get("flag","jp")
PAL=[(224,122,95),(232,152,72),(214,176,62),(150,170,80),(96,160,120),(70,150,160),(70,130,190),(72,88,160),(124,76,150),(176,82,120)]
_fc={}
def F(w,s):
    k=("P",w,int(s))
    if k not in _fc: _fc[k]=ImageFont.truetype(f"{FD}/Pretendard-{w}.otf",int(s))
    return _fc[k]
def EN(s):
    k=("EN",int(s))
    if k not in _fc: _fc[k]=ImageFont.truetype(f"{FD}/Montserrat-ExtraBold.ttf",int(s))
    return _fc[k]
def JP(w,s):
    k=("JP",w,int(s))
    if k not in _fc:
        f=ImageFont.truetype(f"{FD}/{NF}",int(s)); f.set_variation_by_name(w); _fc[k]=f
    return _fc[k]
EP=int(cfg.get("ep",1)); LANG=cfg["lang"]; NUMS=cfg["nums"]; CH=cfg["channel"]
T_INTRO=float(cfg.get("t_intro",2.5)); STEP=2.2; T_END=3.0
nstart=[T_INTRO+i*STEP for i in range(10)]; end_s=T_INTRO+10*STEP; T=round(end_s+T_END,2)
def ease(x): x=max(0,min(1,x)); return 1-(1-x)**3
def bounce(x):
    x=max(0,min(1,x)); return 1+0.10*math.sin(math.pi*x)*(1-x)*2 if x<1 else 1
def fit(d,t,font_fn,fs,maxw):
    while d.textlength(t,font=font_fn(fs))>maxw: fs-=4
    return fs
def star(d,cx,cy,r,fill,rot=-math.pi/2):
    pts=[]
    for k in range(10):
        rr=r if k%2==0 else r*0.382; a=rot+k*math.pi/5
        pts.append((cx+rr*math.cos(a),cy+rr*math.sin(a)))
    d.polygon(pts,fill=fill)
def flag(d,cx,cy,w):
    h=w*2/3; x0,y0=cx-w/2,cy-h/2
    if FLAG=="cn":  # 중국 국기: 빨강 바탕 + 큰 별 + 작은 별 4개
        d.rectangle((x0,y0,x0+w,y0+h),fill=(222,41,16),outline=(210,204,192),width=max(2,int(w/60)))
        YL=(255,222,0); bx,by=x0+w*0.167,y0+h*0.25
        star(d,bx,by,w*0.105,YL)
        for sx,sy in [(0.333,0.09),(0.433,0.20),(0.433,0.36),(0.333,0.47)]:
            px,py=x0+w*sx,y0+h*sy
            star(d,px,py,w*0.035,YL,rot=math.atan2(by-py,bx-px)+math.pi/2)
        return
    if FLAG=="jp":  # 일본 국기: 흰 바탕 + 빨간 원
        d.rectangle((x0,y0,x0+w,y0+h),fill=WHITE,outline=(210,204,192),width=max(2,int(w/60)))
        r=h*3/10; d.ellipse((cx-r,cy-r,cx+r,cy+r),fill=AC); return
    if FLAG=="es":  # 스페인 국기: 빨강-노랑-빨강 가로 줄(노랑 두 배, 문장 생략)
        d.rectangle((x0,y0,x0+w,y0+h),fill=(198,11,30))
        d.rectangle((x0,y0+h*0.25,x0+w,y0+h*0.75),fill=(255,196,0))
        d.rectangle((x0,y0,x0+w,y0+h),outline=(210,204,192),width=max(2,int(w/60))); return
    if FLAG=="vn":  # 베트남 국기: 빨강 바탕 + 가운데 노란 별 하나
        d.rectangle((x0,y0,x0+w,y0+h),fill=(218,37,29))
        star(d,cx,cy,w*0.20,(255,222,0))
        d.rectangle((x0,y0,x0+w,y0+h),outline=(210,204,192),width=max(2,int(w/60))); return
    if FLAG=="fr":  # 프랑스 국기: 파랑-흰색-빨강 세로 3줄
        d.rectangle((x0,y0,x0+w/3,y0+h),fill=(0,35,149))
        d.rectangle((x0+w/3,y0,x0+2*w/3,y0+h),fill=WHITE)
        d.rectangle((x0+2*w/3,y0,x0+w,y0+h),fill=(237,41,57))
        d.rectangle((x0,y0,x0+w,y0+h),outline=(210,204,192),width=max(2,int(w/60))); return
    raise SystemExit(f"flag()에 없는 국기 코드: {FLAG}")
FIGS=[Image.open(f"{AD}/fig_{i}.png").convert("RGBA") for i in range(1,11)]
def fig(i,h):
    k=("fig",i,int(h))
    if k not in _fc:
        im=FIGS[i]; _fc[k]=im.resize((max(1,int(im.width*h/im.height)),int(h)),Image.LANCZOS)
    return _fc[k]
prof=Image.open(f"{AD}/profile2.png").convert("RGB").resize((96,96),Image.LANCZOS)
pm=Image.new("L",(96,96),0); ImageDraw.Draw(pm).ellipse((0,0,95,95),fill=255)
def bg():
    im=Image.new("RGB",(W,H),Y); d=ImageDraw.Draw(im)
    for x in range(36,W,54):
        for y in range(36,H,54): d.ellipse((x-2,y-2,x+2,y+2),fill=(240,192,74))
    im.paste(prof,(56,140),pm); d.ellipse((55,139,152,236),outline=WHITE,width=4)
    d.text((170,188),CH,font=F("Black",44),fill=NAVY,anchor="lm")
    t=f"{LANG}  #{EP}"; f=F("Bold",38); tw=d.textlength(t,font=f); fw=50
    L=W-60-tw-50-fw-16
    d.rounded_rectangle((L,152,W-60,224),radius=36,fill=NAVY)
    flag(d,L+25+fw/2,188,fw); d.text((L+25+fw+16,188),t,font=f,fill=WHITE,anchor="lm")
    return im
BASE=bg()
def panel(im,top,bot):
    sh=Image.new("L",(W,H),0); ImageDraw.Draw(sh).rounded_rectangle((90,top,990,bot),radius=48,fill=60)
    sh=sh.filter(ImageFilter.GaussianBlur(24)); im.paste((205,160,60),(0,12),sh)
    d=ImageDraw.Draw(im); d.rounded_rectangle((90,top,990,bot),radius=48,fill=WHITE); return d
def dots(d,done,cur,y=290):
    for i in range(10):
        cx=W/2+(i-4.5)*52; r=17 if i==cur else 13
        c=PAL[i] if (i<done or i==cur) else (236,214,150)
        d.ellipse((cx-r,y-r,cx+r,y+r),fill=c)
def paste_c(im,s,cx,bottom):
    im.paste(s,(int(cx-s.width/2),int(bottom-s.height)),s)
INTRO_POS=[(150,620,250,-6),(930,600,240,6),(130,1560,250,5),(950,1580,250,-5),(320,1820,220,-3),(760,1830,230,4),(540,560,0,0)]
def frame(t):
    if t<nstart[0]:
        im=BASE.copy(); d=ImageDraw.Draw(im)
        for k,(x,b,h,r) in enumerate(INTRO_POS[:6]):
            a=ease((t-0.05-k*0.06)/0.3)
            if a>0:
                s=fig([0,1,2,5,6,9][k],h*(0.6+0.4*a)).rotate(r,expand=True,resample=Image.BICUBIC); paste_c(im,s,x,b)
        d=panel(im,720,1330)
        a=ease((t-0.05)/0.3)
        if a>0: flag(d,W/2,850,200*(0.7+0.3*a))
        b=ease((t-0.4)/0.3)
        if b>0:
            d.text((W/2,1030),f"{LANG}로",font=F("Black",104*(0.85+0.15*b)),fill=NAVY,anchor="mm")
            d.text((W/2,1170),"1부터 10까지",font=F("Black",112*(0.85+0.15*b)),fill=AC,anchor="mm")
        c=ease((t-0.9)/0.3)
        if c>0: d.text((W/2,1270),"소리 내서 같이 세어 보세요",font=F("Bold",44),fill=GREY,anchor="mm")
        return im
    if t>=end_s:
        im=BASE.copy(); d=ImageDraw.Draw(im); x=t-end_s; dots(d,10,-1)
        for k,(i,cx,b,h,r) in enumerate([(0,190,1860,300,-5),(9,890,1860,300,5)]):
            a=ease((x-0.2)/0.3)
            if a>0: paste_c(im,fig(i,h*(0.6+0.4*a)).rotate(r,expand=True,resample=Image.BICUBIC),cx,b)
        d=panel(im,390,1500)
        a=ease(x/0.3)
        d.text((W/2,500),"잘했어요!",font=F("Black",84*(0.85+0.15*a)),fill=AC,anchor="mm")
        for i,n in enumerate(NUMS):
            b=ease((x-0.15-i*0.05)/0.25)
            if b<=0: continue
            row,col=divmod(i,5); cx=W/2+(col-2)*158; cy=690+row*170
            d.ellipse((cx-62,cy-62,cx+62,cy+62),fill=PAL[i])
            d.text((cx,cy-12),n[2],font=F("Black",fit(d,n[2],lambda s:F("Black",s),46,110)),fill=WHITE,anchor="mm")
            d.text((cx,cy+30),str(i+1),font=EN(26),fill=WHITE,anchor="mm")
        if x>0.6: d.text((W/2,1120),"다음은 어느 나라 말?",font=F("Black",84),fill=NAVY,anchor="mm")
        if x>1.0:
            d.text((W/2,1260),"댓글로 알려주세요",font=F("ExtraBold",60),fill=GREY,anchor="mm")
            d.text((W/2,1400),"매일 새로운 나라 말로 숫자 세기",font=F("Bold",42),fill=NAVY,anchor="mm")
        return im
    i=max(k for k in range(10) if t>=nstart[k]); x=t-nstart[i]
    kanji,kana,hangul,roma,alt=NUMS[i]
    im=BASE.copy(); d=ImageDraw.Draw(im); dots(d,i,i)
    sc=bounce(x/0.35)*(0.75+0.25*ease(x/0.2)); s=fig(i,600*sc)
    sway=math.sin(x*3.0)*3; s=s.rotate(sway,expand=True,resample=Image.BICUBIC)
    paste_c(im,s,W/2,960+(1-ease(x/0.2))*40)
    d=panel(im,990,1680)
    a=ease((x-0.08)/0.25)
    d.text((W/2-150,1105),str(i+1),font=EN(130),fill=NAVY,anchor="mm")
    d.text((W/2-40,1105),"=",font=EN(90),fill=LIGHT,anchor="mm")
    if a>0:
        d.text((560,1110),kanji,font=JP("Black",fit(d,kanji,lambda s:JP("Black",s),130,395)),fill=NAVY,anchor="lm")
        d.text((W/2,1270+(1-a)*15),kana,font=JP("Bold",fit(d,kana,lambda s:JP("Bold",s),100,760)),fill=AC,anchor="mm")
        d.text((W/2,1420+(1-a)*15),hangul,font=F("Black",130),fill=NAVY,anchor="mm")
        d.text((W/2,1540),roma,font=EN(44),fill=GREY,anchor="mm")
        if alt:
            parts=[("또는  ",F("Medium",38)),(alt[0],JP("Medium",38)),(f" ({alt[1]})",F("Medium",38))]
            tw=sum(d.textlength(q,font=f) for q,f in parts); x0=W/2-tw/2
            for q,f in parts:
                d.text((x0,1612),q,font=f,fill=GREY,anchor="lm"); x0+=d.textlength(q,font=f)
    d=ImageDraw.Draw(im); d.text((W/2,1770),"소리 내서 따라 해 보세요",font=F("Black",50),fill=NAVY,anchor="mm")
    return im
def thumb(path):
    im=BASE.copy(); d=ImageDraw.Draw(im)
    d=panel(im,300,820)
    flag(d,W/2,420,170)
    d.text((W/2,590),f"{LANG}로",font=F("Black",120),fill=NAVY,anchor="mm")
    d.text((W/2,740),"1부터 10까지",font=F("Black",124),fill=AC,anchor="mm")
    for i,cx,b,h,r in [(1,250,1500,520,-6),(0,560,1560,600,0),(2,850,1500,520,6)]:
        paste_c(im,fig(i,h).rotate(r,expand=True,resample=Image.BICUBIC),cx,b)
    d=ImageDraw.Draw(im)
    _t5="  ".join(n[0] for n in NUMS[:5])
    d.text((W/2,1640), _t5, font=JP("Black",fit(d,_t5,lambda s:JP("Black",s),84,960)), fill=NAVY, anchor="mm")
    t=f"#{EP}"; f=EN(64); tw=d.textlength(t,font=f)
    d.rounded_rectangle((W/2-tw/2-46,1715,W/2+tw/2+46,1805),radius=45,fill=NAVY)
    d.text((W/2,1760),t,font=f,fill=WHITE,anchor="mm")
    im.save(path,quality=92)
if "--thumb" in sys.argv: thumb(sys.argv[sys.argv.index("--thumb")+1]); sys.exit(0)
if "--frames" in sys.argv:
    ts=[float(v) for v in sys.argv[sys.argv.index("--frames")+1].split(",")]
    for v in ts: frame(v).resize((360,640)).save(f"pv2_{v}.jpg",quality=80)
    print("T",T); sys.exit(0)
SR=44100; N=int(T*SR); mix=np.zeros(N); voice=np.zeros(N)
def load(p,a,b):
    r=subprocess.run(["ffmpeg","-v","error","-ss",str(a),"-to",str(b),"-i",p,"-ac","1","-ar",str(SR),"-f","f32le","-"],capture_output=True)
    s=np.frombuffer(r.stdout,np.float32).astype(float); s/=max(1e-6,np.abs(s).max()); return s*0.9
def place(buf,s,t,g=1.0):
    i=int(t*SR); s=s[:max(0,N-i)]; buf[i:i+len(s)]+=s*g
def tone(fs,dur,dec,amps=None):
    tt=np.arange(int(dur*SR))/SR; amps=amps or [1]*len(fs)
    return sum(a*np.sin(2*np.pi*f*tt) for f,a in zip(fs,amps))*np.exp(-tt/dec)
tt=np.arange(int(0.09*SR))/SR; popfx=np.sin(2*np.pi*(380+5000*tt)*tt)*np.exp(-tt/0.03)
fan=np.zeros(int(1.2*SR))
for i,f in enumerate([523.25,659.25,783.99,1046.5]):
    s=tone([f,2*f],0.9 if i==3 else 0.25,0.25 if i==3 else 0.08,[1,0.3]); j=int(i*0.09*SR); fan[j:j+len(s)]+=s
place(voice,load(*cfg["intro"]),float(cfg.get("intro_at",0.55))); place(mix,popfx,0.05,0.3); place(mix,popfx,0.4,0.25)
for i,(a,b) in enumerate(cfg["num_seg"]):
    place(voice,load(cfg["nums_file"],a,b),nstart[i]+0.12); place(mix,popfx,nstart[i],0.3)
place(voice,load(*cfg["end"]),end_s+0.7); place(mix,fan,end_s,0.3)
beat=60/112; chords=[[261.63,329.63,392.0],[220.0,261.63,329.63],[174.61,220.0,261.63],[196.0,246.94,293.66]]
mus=np.zeros(N); step=beat/2; k=0; t0=0
while t0<T:
    ch=chords[int(t0/(beat*4))%4]; f=ch[k%3]*(2 if k%4==3 else 1)
    place(mus,tone([f,2*f],0.4,0.12,[1,0.25]),t0,0.12)
    if k%8==0: place(mus,tone([ch[0]/2],1.2,0.6),t0,0.18)
    k+=1; t0+=step
fade=np.ones(N); fl=int(0.8*SR); fade[-fl:]=np.linspace(1,0,fl)
out=voice*0.95+mix+mus*0.5; out*=fade; out/=max(1,np.abs(out).max()/0.95)
out.astype(np.float32).tofile("mix2.f32")
p=subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-",
  "-f","f32le","-ar",str(SR),"-ac","1","-i","mix2.f32","-c:v","libx264","-preset","medium","-crf","18","-pix_fmt","yuv420p",
  "-c:a","aac","-b:a","192k","-ac","2","-shortest","-movflags","+faststart",cfg["out"]],stdin=subprocess.PIPE)
for i in range(int(T*FPS)):
    p.stdin.write(frame(i/FPS).tobytes())
p.stdin.close(); p.wait(); print("done",p.returncode,"T",T)
