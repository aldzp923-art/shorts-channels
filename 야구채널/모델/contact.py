"""공 하나의 스윙·타구 물리 시뮬레이션. 단위: 인치, ms, mph. 실측값에 맞춰 보정한다.
t: 스윙 타이밍(-늦음, +빠름), v: 공이 배트보다 위(+)/아래(-)."""
import json, numpy as np
from scipy.optimize import minimize
N=120000; rg=np.random.default_rng(1); Z=rg.standard_normal((5,N))
MPH=1.609344; IN=2.54
# 실측: 평균구속, 회전수, 헛스윙 때 배트-공 거리(in), 타자 헛스윙 추정. model.py가 편마다 바꿔 넣는다
P=dict(포심=dict(mph=100.7,rpm=2635,gap=1.3,wh=.53,late=-3.0),커터=dict(mph=96.0,rpm=2581,gap=3.2,wh=.26,late=0.),
       슬라이더=dict(mph=91.9,rpm=2547,gap=4.4,wh=.45,late=3.),커브=dict(mph=88.0,rpm=2219,gap=5.6,wh=.48,late=4.))
VTH,TTH=2.4,13.; BAT=70.; BSD=3.2; TWO=1.6
def raw(q,dt=0): 
    mt,st,mv,sv=q; return mt+dt+st*Z[0], mv+sv*Z[1]
def miss(t,v):
    ev=np.maximum(0,np.abs(v)-VTH); et=np.maximum(0,np.abs(t)-TTH)*1.2; return np.hypot(ev,et)
def fit(k):
    p=P[k]; under=.63 if k=="포심" else .31   # 포심: 배트가 공 밑 63%(실측). 변화구: 배트가 공 위 31%(실측)
    def f(q):
        q=np.array([q[0],abs(q[1])+1,q[2],abs(q[3])+.2]); t,v=raw(q); g=miss(t,v); w=g>0
        off=(v>1.0).mean() if k=="포심" else (v<-1.6).mean()
        return 60*(w.mean()-p["wh"])**2+1.0*(g[w].mean()/p["gap"]-1)**2+(6*(off-under)**2 if k!="커터" else .5*(q[2]+.25)**2)+.004*(q[0]-p["late"])**2+.002*(q[1]-8)**2
    best=min((minimize(f,x0,method="Nelder-Mead",options=dict(maxiter=500)) for x0 in([p["late"],7,1.5 if k=="포심" else -1.,1.8],[p["late"],11,0.3,3.5])),key=lambda r:r.fun).x
    return np.array([best[0],abs(best[1])+1,best[2],abs(best[3])+.2])
def fly(ev,la,spin):
    v=ev*.44704; a=np.radians(la); x=np.zeros_like(v); y=np.full_like(v,.9); vx,vy=v*np.cos(a),v*np.sin(a); live=np.ones_like(v,bool); dt=.02
    K=.5*1.19*.00426/.145
    for _ in range(450):
        s=np.hypot(vx,vy)+1e-9; cd=.36; cl=np.clip(.09+.0045*la,-.1,.21)*(la>0)
        ax=-K*s*(cd*vx+cl*vy); ay=-9.81-K*s*(cd*vy-cl*vx)
        x+=np.where(live,vx*dt,0); y+=np.where(live,vy*dt,0); vx=vx+ax*dt; vy=vy+ay*dt; live&=y>0
        if not live.any(): break
    return x
FOUL=.50                                     # 맞힌 공 중 파울 비율(가정 46~54%)
def setvf(Q):
    for k in P:
        lo,hi=.2,2.4
        for _ in range(30):
            P[k]["vf"]=(lo+hi)/2; r=contact(k,Q[k]); x=r["foul"].sum()/(~r["w"]).sum(); lo,hi=(lo,(lo+hi)/2) if x<FOUL else ((lo+hi)/2,hi)
def contact(k,q,dt=0,two=False,dbat=0):
    p=P[k]; t,v=raw(q,dt); g=miss(t,v); w=g>0
    bat=BAT+dbat-(TWO if two else 0)+BSD*Z[2]
    spray=4.5*t+10*Z[3]                       # +당김(1루쪽) -밀림(3루쪽). 약 ±10ms가 페어 범위라는 가정
    la=9+24*v+7*Z[3]                          # v>0: 공 아래를 때려 뜬다
    e=np.clip(.17-.052*v**2-.0011*t**2,-.12,.17); ev=np.clip(e*p["mph"]*.92+(1+e)*bat+9*Z[4],35,None)
    c=~w; vf=p.get("vf",9.); foul=c&((np.abs(spray)>45)|(np.abs(v)>vf)); fair=c&~foul
    return dict(t=t,v=v,g=g,w=w,bat=bat,spray=spray,la=la,ev=ev,foul=foul,fair=fair,back=foul&(np.abs(v)>vf))
if __name__=="__main__":
    Q={k:fit(k) for k in P}; setvf(Q)
    A=[]
    for k in P:
        r=contact(k,Q[k]); f=r["fair"]; w=r["w"]
        A.append((dict(포심=.64,커터=.15,슬라이더=.06,커브=.14)[k],r["ev"][f].mean(),(r["la"][f]<10).mean(),(r["ev"][f]>95).mean(),f.mean()))
        print(k,round(P[k]["vf"],2),Q[k].round(2),"헛스윙",round(w.mean(),3),"거리",round(r["g"][w].mean(),2),"| 파울/접촉",round(r["foul"].sum()/(~w).sum(),2),"EV",round(r["ev"][f].mean(),1),"LA",round(r["la"][f].mean(),1),"GB",round((r["la"][f]<10).mean(),2),"95+",round((r["ev"][f]>95).mean(),2))
    A=np.array(A); W=A[:,0]*A[:,4]; W/=W.sum(); print('전체 타구속도·땅볼·강한타구',(W@A[:,1:4]).round(3),'실측 87.2 / .442 / .333')
    # 거리 계산 점검: 100mph/28도는 약 390~405ft
    for ev,la in((100,28),(103.8,28),(98.8,28)): print(ev,la,round(float(fly(np.array([ev]),np.array([float(la)]),0)[0]),1),"m")
