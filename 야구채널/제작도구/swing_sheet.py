"""스윙폼 확인표: 스윙폼 파일을 연속 그림으로 뽑아 실제 영상과 나란히 비교한다.
python3 swing_sheet.py ../데이터/스윙폼_김도영.json 확인.jpg 우      (마지막은 타자 손: 우/좌)
윗줄 = 중계 카메라(투수 뒤 중견수 쪽), 아랫줄 = 타자 가슴 쪽 옆모습. 3D 재료가 있으면 3D 선수로 그린다"""
import sys,os,json
A0=sys.argv; sys.argv=["x"]
import body3d as B; from body3d import *; from PIL import Image,ImageDraw; from render_baseball import F
if len(A0)>1 and A0[1]!="-": B.swing_set(json.load(open(A0[1],encoding="utf-8")))
MX=-1 if len(A0)>3 and A0[3]=="우" else 1; D3=os.environ.get("BASEBALL_3D") or os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","assets","3d"); g=os.path.join(D3,"batter.glb"); bt=B.Batter((-.1,1.9,2.6),1.); fn=bt.pose
if os.path.isfile(g):
    import mesh3d as M; md=M.Model(g,1.06).mirror(); fn=M.Smooth(md,bt.pose,(-1,.12,0))
W,H=260,400; TS=(-1.0,-.7,-.5,-.4,-.3,-.2,-.1,-.05,0,.05,.15,.35); out=Image.new("RGB",(W*len(TS),H*2+40),(20,24,34))
for r,(p,f) in enumerate((((-1.5*MX,60,9),3400),((-9*MX,1.2,4.6),470))):
    for i,t in enumerate(TS):
        cam=Cam(p,(2.7*MX,.6,3.2),f=f*(.8 if r==0 else 1),cx=W/2,cy=H/2); a=np.zeros((H,W,4),np.uint8); a[...,:3]=(72,112,78); a[...,3]=255; A=Art(a); T=fn(t)
        if os.path.isfile(g): M.man(A,cam,md,T,(-1,.12,0),None,wm=MX<0)
        else:
            m=V(MX,1,1); draw(A,cam,[(q[0],q[1]*m)+((q[2]*m,)+tuple(q[3:]) if q[0]=="c" else tuple(q[2:])) for q in parts(T,RED_KIT)])
        A.s.flush(); out.paste(Image.fromarray(a[...,2::-1].copy()),(i*W,40+r*H))
d=ImageDraw.Draw(out)
for i,t in enumerate(TS): d.text((i*W+W/2,20),"맞는 순간" if t==0 else f"{t:+.2f}초",font=F(24),fill=(255,214,60) if t==0 else (255,255,255),anchor="mm")
out.save(A0[2] if len(A0)>2 else "swing.jpg",quality=90)
