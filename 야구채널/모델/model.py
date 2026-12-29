"""한 타석 확률 모델 (Claude 전담). 투수·타자 설정 파일을 받아 확률을 계산하고 결말을 한 번 뽑는다.
python3 model.py 투수설정.json 타자설정.json 20261227 결과.json
"""
import json,sys,os
from functools import lru_cache
import numpy as np
import contact as K
odds=lambda p:p/(1-p); inv=lambda o:o/(1+o); KS=("FF","FC","CU","SL","CH"); NM=dict(FF="포심",FC="커터",CU="커브",SL="슬라이더",CH="체인지업")
RES=("헛스윙","파울","땅볼 아웃","뜬공 아웃","안타","루킹 스트라이크","볼")
class Model:
    def __init__(s,P,B):
        s.P,s.B=P,B; a=P["가정"]; s.sw=a["스윙률"]; s.f=a["파울비율"]; q=P["구종"]
        s.all={k:(q[k]["공"],q[k]["헛스윙"]) for k in KS}; s.two={k:(q[k]["공_2S"],q[k]["헛스윙_2S"]) for k in KS}
        mix=lambda d:{k:v/sum(d.values()) for k,v in d.items()}; s.M0=mix({k:s.all[k][0]-s.two[k][0] for k in KS}); s.M2=mix({k:s.two[k][0] for k in KS})
        s.r=1; s.c=min(np.linspace(.25,.75,51),key=lambda c:abs(s.pa(c,.2)[1]-P["평균타자"]["볼넷률"])); o=s.pa(s.c,.2); h=P["평균타자"]["피안타율"]*(1-o[1])/(o[2]+o[3])
        s.r=odds(B["삼진율"]*a["MLB_삼진배수"])/odds(a["리그_삼진율"]); s.h=h*a["인플레이안타_배수"]
        g,l,f=B["땅볼"]*.76,B["직선타"]*.33,B["뜬공"]*.80; s.gs=g/(g+l+f)                     # 타구 종류별 아웃 비율
    def adj(s,p): return inv(odds(p)*s.r)
    def mixat(s,b,k): return s.M2 if k==2 else s.M0                                            # 카운트별 구종 배분(이 모델은 2스트라이크 전후 2구간)
    def pitch(s,p,k,b=0):                                                                          # 공 하나의 결과 확률
        sw=s.sw[k==2]; w=s.adj((s.two if k==2 else s.all)[p][1]); cs=(1-sw)*(s.c*.6 if k==2 else s.c); ip=sw*(1-w)*(1-s.f)
        return dict(zip(RES,(sw*w,sw*(1-w)*s.f,ip*(1-s.h)*s.gs,ip*(1-s.h)*(1-s.gs),ip*s.h,cs,1-sw-cs)))
    def pa(s,c,h):                                                                             # 삼진/볼넷/안타/범타
        w=[sum(M[k]*s.adj(D[k][1]) for k in KS) for M,D in((s.M0,s.all),(s.M2,s.two))]
        @lru_cache(None)
        def go(b,k):
            if k==3: return np.array([1.,0,0,0])
            if b==4: return np.array([0,1.,0,0])
            t=k==2; sw=s.sw[t]; cs=(1-sw)*(c*.6 if t else c); bl=1-sw-cs; miss=sw*w[t]; fo=sw*(1-w[t])*s.f; ip=sw*(1-w[t])-fo; out=ip*np.array([0,0,h,1-h])
            return out+(miss+cs+fo)*go(b,k+1)+bl*go(b+1,k) if not t else (out+(miss+cs)*go(b,3)+bl*go(b+1,k))/(1-fo)
        return go(0,0)
    def ends(s):                                                                               # 타석 결말 확률(%), 합이 100이 되게 반올림
        k,bb,hit,out=s.pa(s.c,s.h)*100; v={"삼진":k,"뜬공·직선타 아웃":out*(1-s.gs),"땅볼 아웃":out*s.gs,"안타":hit,"볼넷":bb}; n={a:int(b) for a,b in v.items()}
        for a in sorted(v,key=lambda a:n[a]-v[a])[:100-sum(n.values())]: n[a]+=1
        return n,{a:round(float(b),2) for a,b in v.items()}
    def draw(s,seed):
        q=s.P["구종"]
        for k in ("FF","FC","SL","CU"): K.P[NM[k]].update(mph=q[k]["구속"],rpm=q[k]["회전"],gap=q[k]["빗나감_in"],wh=round(s.adj(q[k]["헛스윙"]),2))
        K.BAT=s.P["가정"]["스윙속도_mph"]; Q={k:K.fit(k) for k in K.P}; K.setvf(Q); g=np.random.default_rng(seed)
        def loc(p,res):
            while True:
                x,z=q[p]["도착"][0]+.75*g.standard_normal(),q[p]["도착"][1]+.80*g.standard_normal(); d=max(abs(x)-.83,1.6-z,z-3.35)
                if res=="볼" and d>.12 and z>.3: return x,z
                if res=="루킹 스트라이크" and d<0: return x,z
                if res not in("볼","루킹 스트라이크") and d<.35: return x,z
        b=k=0; L=[]
        while True:
            M=s.mixat(b,k); p=KS[g.choice(5,p=[M[x] for x in KS])]; pr=s.pitch(p,k,b); ps=np.array(list(pr.values())); res=RES[g.choice(7,p=ps/ps.sum())]; x,z=loc(p,res)
            o=dict(번호=len(L)+1,구종=NM[p],카운트=[b,k],결과=res,확률={a:round(100*v) for a,v in pr.items()},구속_kmh=round((q[p]["구속"]+g.standard_normal())*1.609344,1),회전수_rpm=int(round(q[p]["회전"]+80*g.standard_normal())),도착_x=round(x,2),도착_z=round(z,2))
            if res not in("볼","루킹 스트라이크"):
                n=NM[p] if NM[p] in K.P else "커브"; c=K.contact(n,Q[n],two=k==2); la=c["la"]; F=c["fair"]
                m={"헛스윙":c["w"]&(c["g"]>.4),"파울":c["foul"],"땅볼 아웃":F&(la<10),"뜬공 아웃":F&(la>=20)}.get(res,F&(la>=2)&(la<30))
                if res=="안타": hk=("단타","2루타","3루타","홈런")[g.choice(4,p=np.array(s.B["안타종류"])/sum(s.B["안타종류"]))]; o["안타종류"]=hk
                while True:
                    j=g.choice(np.flatnonzero(m)); d=float(K.fly(c["ev"][j:j+1],la[j:j+1],0)[0]) if la[j]>-20 else 2.
                    if res=="뜬공 아웃" and d>108: continue
                    if res=="안타":
                        if hk=="홈런" and not(d>112 or la[j]>=18): continue
                        if hk=="홈런":
                            m=F&(la>=18)&(la<38)
                            if d<113: continue
                        elif d>108: continue
                    break
                o.update(스윙속도_kmh=round(float(c["bat"][j])*1.609344),타이밍_ms=round(float(c["t"][j]),1),공이_배트보다_위_cm=round(float(c["v"][j])*2.54,1))
                if res=="헛스윙": o["빗나간거리_cm"]=round(float(c["g"][j])*2.54,1)
                else: o.update(타구속도_kmh=round(float(c["ev"][j])*1.609344),발사각=round(float(la[j])),방향각=round(float(np.clip(c["spray"][j],-88,88)))*(-1 if s.B["손"]=="우" else 1),첫낙하_m=round(d))
            L.append(o)
            if res in("땅볼 아웃","뜬공 아웃","안타"): return dict(시드=seed,최종결과=res if res!="안타" else hk,투구=L)
            if res=="볼": b+=1
            elif not(res=="파울" and k==2): k+=1
            if k==3 or b==4: return dict(시드=seed,최종결과="삼진" if k==3 else "볼넷",투구=L)
if __name__=="__main__":
    P,B=(json.load(open(a,encoding="utf-8")) for a in sys.argv[1:3]); m=Model(P,B); n,v=m.ends(); print("결말 확률",n,v)
    if len(sys.argv)>4:
        if os.path.exists(sys.argv[4]): sys.exit("이미 뽑은 파일이 있다. 다시 뽑지 않는다: "+sys.argv[4])
        d=m.draw(int(sys.argv[3])); json.dump(dict(예상확률=n,추첨=d),open(sys.argv[4],"w",encoding="utf-8"),ensure_ascii=False,indent=1); print("최종결과",d["최종결과"],[(o["구종"],o["결과"]) for o in d["투구"]])
