"""실제 투구의 가속도(무브먼트)는 그대로 두고, 구속과 던진 방향만 조정해 원하는 도착 위치로 보내는 궤적 계산"""
import json,math,os
P=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"pitches.json"),encoding="utf-8")); PY=17/12
def tm(p,vy,y): a,b,c=p["ay"]/2,vy,p["y0"]-y; return (-b-math.sqrt(b*b-4*a*c))/(2*a)
class Path:
    def __init__(s,k,x=None,z=None,raw=False):
        p=s.p=P[k]; s.k=k; r=1 if raw else p["avg"][0]/p["mph"]; s.vy=p["vy0"]*r; t0=tm(p,s.vy,60.5-p["ext"]); T=tm(p,s.vy,PY)
        # 릴리스 지점은 실제 투구 그대로
        ro=tm(p,p["vy0"],60.5-p["ext"]); s.r=[p[c+"0"]+p["v"+c+"0"]*ro+p["a"+c]*ro*ro/2 for c in "xz"]; s.t0,s.T=t0,T-t0
        if raw: s.v=[p["v"+c+"0"]+p["a"+c]*ro for c in "xz"]
        else:
            q=(p["avg"][1] if x is None else x,p["avg"][2] if z is None else z); s.v=[(q[i]-s.r[i]-p["a"+c]*s.T**2/2)/s.T for i,c in enumerate("xz")]
    def pos(s,t):
        p=s.p; u=t+s.t0; return s.r[0]+s.v[0]*t+p["ax"]*t*t/2, p["y0"]+s.vy*u+p["ay"]*u*u/2, s.r[1]+s.v[1]*t+p["az"]*t*t/2
if __name__=="__main__":
    for k in "FF FC SL CU".split():
        a=Path(k,raw=True); x,y,z=a.pos(a.T); p=P[k]; print(k,"검증 도착",round(x-p["px"],3),round(z-p["pz"],3),"비행",round(Path(k).T,3))
    F=Path("FF"); 
    for tt in (.10,.15,.20,.25,.30):
        f=F.pos(tt); print(tt,"포심 y%.1f z%.2f"%(f[1],f[2]),{k:tuple(round(30.48*(Path(k).pos(tt)[i]-f[i])) for i in(0,2)) for k in("FC","CU")})
    import numpy as np
    for k in("FC","CU"):
        Q=Path(k)
        for y in(40,30,23.8,15,1.42):
            g=lambda A:next(A.pos(t) for t in np.arange(0,.45,.0005) if A.pos(t)[1]<=y); a,b=g(F),g(Q); print(k,"거리",y,"차이cm 좌우",round(30.48*(b[0]-a[0])),"높이",round(30.48*(b[2]-a[2])))
