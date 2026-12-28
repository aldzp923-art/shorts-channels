"""한 타석 영상의 공통 화면 부품. 선수별 글과 숫자는 모두 편 설정(json)에서 온다."""
import os,math
from PIL import Image,ImageDraw,ImageFilter
import render_baseball as R
from render_baseball import text,rr,ease,mix,ball,W,H,WHITE,YEL,GREY,CYAN,RED
GRN=(110,220,130); has=lambda n:bool(n) and os.path.isfile(os.path.join(R.ASSETS,n))
def A(n,alt):
    if not has(n): print(f"[알림] assets/{n} 이 없어서 {alt} 로 대신한다"); n=alt
    return Image.open(os.path.join(R.ASSETS,n))
def cover(im,w,h):
    s=max(w/im.width,h/im.height); im=im.resize((round(im.width*s),round(im.height*s)),Image.LANCZOS); x=(im.width-w)//2; return im.crop((x,0,x+w,h))
STAD=cover(A("stadium_pitch.jpg","stadium_bg2.png").convert("RGB"),W,H); D3=os.environ.get("BASEBALL_3D") or os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","assets","3d"); STANDS=os.path.join(D3,"stands.jpg")
if os.path.isfile(STANDS):                 # 선명한 관중석으로 위쪽을 바꾼다
    _s=Image.open(STANDS).convert("RGB"); _k=.3; _s=_s.resize((int(_s.width*_k),int(_s.height*_k)),Image.LANCZOS); _x=(_s.width-W)//2; _t=Image.new("RGB",(W,545),_s.getpixel((_s.width//2,2))); _t.paste(_s.crop((_x,max(0,_s.height-545),_x+W,_s.height)),(0,max(0,545-_s.height))); STAD.paste(_t,(0,0))
g=Image.new("L",(1,H)); g.putdata([int(120*max(0,1-y/640)+190*max(0,min(1,(y-1660)/80))) for y in range(H)]); BG=Image.composite(Image.new("RGB",(W,H),(6,10,22)),STAD,g.resize((W,H)))
def avatar(n,alt,bg):                      # 투명 배경 그림이면 색을 깔아 정사각형으로
    im=A(n,alt).convert("RGBA"); s=max(im.size); o=Image.new("RGBA",(s,s),bg+(255,)); o.alpha_composite(im,((s-im.width)//2,s-im.height)); return o.convert("RGB").resize((1080,1080),Image.LANCZOS)
def circ(im,s,col):
    a=im.resize((s,s),Image.LANCZOS); m=Image.new("L",(s,s),0); ImageDraw.Draw(m).ellipse((0,0,s-1,s-1),fill=255); o=Image.new("RGBA",(s+12,s+12)); ImageDraw.Draw(o).ellipse((0,0,s+11,s+11),fill=col); o.paste(a,(6,6),m); return o
def shake(im,h,amp=22):
    if not 0<=h<.35: return im
    k=(1-h/.35)**2*amp; return im.transform(im.size,Image.AFFINE,(.96,0,W*.02+k*math.sin(h*95),0,.96,H*.02+k*math.cos(h*80)),Image.BILINEAR)
def blurbg(a): return Image.composite(Image.new("RGB",(W,H),(8,12,26)),BG.filter(ImageFilter.GaussianBlur(9)),Image.new("L",(W,H),a))
class Cards:
    def __init__(s,E):
        s.E=E; s.AM=avatar(E["투수"].get("사진"),"pitcher_sd_smirk.png",(142,30,34)); s.AK=avatar(E["타자"].get("사진"),"batter_sd_normal.png",(62,128,178))
    def versus(s,t):
        E=s.E; m_=E["문구"]; im=Image.new("RGB",(W,H),(6,8,16)); k=ease(t/.28)*.35+.65 if t<.28 else 1; o=int((1-k)*W); T=Image.new("RGB",(W,H),(142,30,34)); T.paste(s.AM,(120-o,94)); B=Image.new("RGB",(W,H),(62,128,178)); B.paste(s.AK,(-190+o,740))
        m=Image.new("L",(W,H),0); ImageDraw.Draw(m).polygon([(0,0),(W,0),(W,860),(0,1010)],fill=255); im=Image.composite(T,B,m); g=Image.new("L",(1,H)); g.putdata([int(200*max(0,min(1,(y-1400)/110))+150*max(0,1-y/260)) for y in range(H)]); im=Image.composite(Image.new("RGB",(W,H),(6,10,22)),im,g.resize((W,H))); d=ImageDraw.Draw(im); d.line((0,1010,W,860),fill=WHITE,width=12)
        rr(d,(290,164,790,266),fill=YEL,out=YEL,r=50); text(d,(W/2,215),"오늘의 대결",62,(16,20,34))
        text(d,(50,715),E["투수"]["이름"],84,WHITE,"lm",sh=True,maxw=560); text(d,(50,803),E["투수"]["별칭"],48,(255,214,150),"lm",sh=True,maxw=560)
        text(d,(1030,1130),E["타자"]["이름"],130,WHITE,"rm",sh=True); text(d,(1030,1235),E["타자"]["별칭"],60,YEL,"rm",sh=True,maxw=560); h=t-.55
        if h>=0: text(d,(W/2+20,945),"VS",int(210*(1+1.4*(1-ease(h/.15)))),(255,64,48),sh=True)
        text(d,(W/2,1515),m_["첫화면_질문"],70,YEL,sh=True,maxw=1000)
        if t>1.2: text(d,(W/2,1590),m_["첫화면_작은글"],50,WHITE,sh=True,maxw=1000)
        return shake(im,h,36)
    def how(s,t):
        im=blurbg(200); d=ImageDraw.Draw(im); text(d,(W/2,209),"이 확률, 어떻게 나왔을까?",80,WHITE,sh=True,maxw=980)
        for i,(q,c) in enumerate(zip(s.E["계산방법"],(RED,CYAN,YEL))):
            k=ease((t-.3-i*1.5)/.35)
            if k<=0: continue
            y=290+i*370+(1-k)*60; rr(d,(50,y,1030,y+335),fill=(16,24,46),out=c,w=5); d.ellipse((85,y+40,175,y+130),fill=c); text(d,(130,y+85),str(i+1),58,(16,20,34)); text(d,(205,y+85),q["제목"],58,c,"lm",maxw=640 if i<2 else 780)
            for j,l in enumerate(q["줄"]): text(d,(90,y+190+j*74),l,45,WHITE if j==0 else (206,214,232),"lm",maxw=900)
            if i<2: a=circ((s.AM if i==0 else s.AK).crop((160,60,920,820)),130,c); im.paste(a,(870,int(y+14)),a); d=ImageDraw.Draw(im)
        if t>4.9: text(d,(W/2,1470),"정답이 아니라, 기록으로 해 본 예상이에요",50,YEL,sh=True,maxw=980)
        return im
