"""12카운트 모델 (Claude 전담, 2026-12-29 → 2026-12-31 수정). model.py의 Model을 이어받아 카운트마다 다른 구종 배분·존 비율·스윙·헛스윙을 쓴다.
데이터 A(기본, 기존): ../데이터/hierarchical/pitch_calling_12count_battery_tier.json (피클 수집, Statcast 실측 + EB 보정)
  셀 고르는 순서: 투수×포수×좌우×카운트×타자티어 eb → 배터리 eb → 투수 eb → 전체 사전분포(root_priors)
  기본 투수·포수 = 694819(미시오로스키)×661388(콘트레라스) — 미시오로스키 편 재현용 그대로 유지.
데이터 B(2026-12-31 사용자 승인 수정): 투수 JSON에 "12카운트_statcast"(예: "../데이터/투수_슐리틀러_12카운트_statcast.json")가 있으면
  계층 데이터셋의 하드코딩 대신 그 파일의 vs_L/vs_R 셀(카운트별 구종 배분·존·스윙·체이스·헛스윙/스윙 실측)을 그대로 쓴다.
  이 실측 셀에는 타자 티어 구분이 없다(티어 인자는 무시됨). 스윙이 없어 whiff_per_swing_pct가 빈 카운트(3-0)는 그 타석 전체 헛스윙/스윙 실측 평균으로 채운다.
가정(데이터에 없는 것, 설명에 꼭 표기):
  - KBO 타자의 티어는 MLB 타자 OPS 티어에 매핑한 가설이다. 김주원은 B(중간)로 두고 A·C도 같이 계산한다.
  - 존 안 스윙률 = (스윙률 - 존 밖 비율 × 체이스율) / 존 비율. 존 안에서 안 친 공은 루킹 스트라이크, 존 밖에서 안 친 공은 볼.
  - 헛스윙/스윙은 투수 실측에 타자 삼진율 보정(odds × MLB_삼진배수)을 곱한다. 구종별 차이는 투수 파일 비율을 유지.
  - 파울 비율 0.5, 인플레이 안타율·땅볼 비율은 model.py와 같다.
"""
import json,os
from functools import lru_cache
import numpy as np
from model import Model,KS,RES
MAP=dict(FF="FF",SI="FF",FC="FC",CU="CU",KC="CU",SL="SL",ST="SL",SV="SL",CH="CH",FS="CH")
HERE=os.path.dirname(os.path.abspath(__file__))
def cnt(b,k): return f"{b}-{k}"
def _own12(f, st):
    """투수 본인 12카운트 Statcast 파일(vs_L/vs_R)을 그대로 읽는다. 반환: (셀 dict, 그 타석 전체 헛스윙/스윙 비율).
    셀 값은 투구 수 n·구종 배분·존·스윙·체이스·헛스윙/스윙(%, Statcast 실측 집계)."""
    D = json.load(open(f, encoding="utf-8"))
    cells = D["vs_" + st]
    num = sum((c.get("whiff_pct") or 0) * c["n"] for c in cells.values())
    den = sum((c.get("swing_pct") or 0) * c["n"] for c in cells.values())
    return cells, (num / den if den else None)

class CountModel(Model):
    def __init__(s,P,B,tier="B",pitcher=None,catcher=None,path=None):
        super().__init__(P,B)
        st="L" if B["손"]=="좌" else "R"; s.tier=tier; s.src={}; s.C={}
        own=P.get("12카운트_statcast") or P.get("statcast_12count_path")
        if own:
            # 2026-12-31 사용자 승인: 투수 본인 12카운트 실측(Statcast)을 그대로 사용. 타자 티어 구분은 실측에 없어 tier는 쓰지 않는다.
            f=own if os.path.isabs(own) else os.path.normpath(os.path.join(HERE,own))
            cells,ow=_own12(f,st); tag="투수 본인 12카운트 실측("+os.path.basename(f)+" vs_"+st+")"
            for b in range(4):
                for k in range(3):
                    c=cnt(b,k); cell=cells.get(c)
                    if cell and cell.get("zone_pct") is not None:
                        wp=cell.get("whiff_per_swing_pct"); wp=round(ow*100,1) if wp is None else wp
                        s.C[c]=dict(mix_pct=cell["mix_pct"],zone_pct=cell["zone_pct"],swing_pct=cell["swing_pct"],
                                    chase_pct=cell["chase_pct"],whiff_per_swing_pct=wp)
                        s.src[c]=dict(출처=tag,표본=cell["n"])
        else:
            # 기존(하위 호환): 계층 데이터셋. 기본값 미시오로스키×콘트레라스 — 기존 편 재현 그대로.
            pitcher=pitcher or "694819"; catcher=catcher or "661388"
            D=json.load(open(path or os.path.join(HERE,"../데이터/hierarchical/pitch_calling_12count_battery_tier.json"),encoding="utf-8"))
            pt=D["pitchers"][pitcher]; bt=pt["batteries"][catcher]
            for b in range(4):
                for k in range(3):
                    c=cnt(b,k); cell=bt["cells"].get(st,{}).get(c,{}).get(tier); n=0
                    for name,v in (("배터리×티어 eb",cell and cell.get("eb")),("배터리 eb",bt.get("battery_level_eb",{}).get(st,{}).get(c)),
                                   ("투수 eb",pt.get("pitcher_level_eb",{}).get(st,{}).get(c)),("전체 사전분포",D["root_priors"].get(st,{}).get(c))):
                        if v and v.get("zone_pct") is not None: s.C[c]=v; s.src[c]=dict(출처=name,표본=cell["n"] if cell else 0); break
        s.base={k:s.all[k][1] for k in KS}                                                    # 투수 파일의 구종별 헛스윙(비율 유지용)
        # 보정: model.py와 같은 방법. 평균 MLB 타자(r=1)일 때 볼넷률·피안타율이 투수 실제 값(투수 파일 평균타자)과 맞게 볼 비율 배수 cb와 인플레이 안타율 h를 맞춘다
        rk,s.r=s.r,1.; s.h=.2; lo,hi=.5,2.5
        for _ in range(40):
            s.cb=(lo+hi)/2
            if s.from_count()(0,0)[1]<P["평균타자"]["볼넷률"]: lo=s.cb
            else: hi=s.cb
        o=s.from_count()(0,0); s.h=.2*P["평균타자"]["피안타율"]/o[2]*P["가정"]["인플레이안타_배수"]; s.r=rk
    def mixat(s,b,k):
        m={x:0. for x in KS}
        for x,v in s.C[cnt(b,k)]["mix_pct"].items():
            if x in MAP: m[MAP[x]]+=v
        t=sum(m.values()); return {x:v/t for x,v in m.items()}
    def rates(s,b,k):
        v=s.C[cnt(b,k)]; z,sw,o=v["zone_pct"]/100,v["swing_pct"]/100,v["chase_pct"]/100
        zs=float(np.clip((sw-(1-z)*o)/z,0,1)); return z,sw,o,zs,v["whiff_per_swing_pct"]/100
    def whiff(s,p,b,k):                                                                      # 구종 p의 헛스윙/스윙(타자 보정 전)
        M=s.mixat(b,k); w=s.rates(b,k)[4]; avg=sum(M[x]*s.base[x] for x in KS); return float(np.clip(s.base[p]*w/avg,.01,.95))
    def pitch(s,p,k,b=0):
        z,sw,o,zs,_=s.rates(b,k); w=s.adj(s.whiff(p,b,k)); bl=min((1-z)*(1-o)*s.cb,1-sw); cs=1-sw-bl; swg=sw; ip=swg*(1-w)*(1-s.f)
        return dict(zip(RES,(swg*w,swg*(1-w)*s.f,ip*(1-s.h)*s.gs,ip*(1-s.h)*(1-s.gs),ip*s.h,cs,bl)))
    def from_count(s):                                                                       # 각 카운트에서 남은 타석의 결말 확률
        @lru_cache(None)
        def go(b,k):
            if k==3: return np.array([1.,0,0,0])
            if b==4: return np.array([0,1.,0,0])
            M=s.mixat(b,k); r=np.zeros(4); fo=0.
            for p in KS:
                q=s.pitch(p,k,b); m=M[p]
                r+=m*(q["땅볼 아웃"]+q["뜬공 아웃"])*np.array([0,0,0,1.])+m*q["안타"]*np.array([0,0,1.,0])+m*q["볼"]*go(b+1,k)
                if k<2: r+=m*(q["헛스윙"]+q["루킹 스트라이크"]+q["파울"])*go(b,k+1)
                else: r+=m*(q["헛스윙"]+q["루킹 스트라이크"])*go(b,3); fo+=m*q["파울"]
            return r/(1-fo)
        return go
    def table(s):
        go=s.from_count(); out={}
        for b in range(4):
            for k in range(3):
                K_,BB,H,O=go(b,k)*100; out[cnt(b,k)]={"삼진":round(K_,1),"볼넷":round(BB,1),"안타":round(H,1),"땅볼 아웃":round(O*s.gs,1),"뜬공·직선타 아웃":round(O*(1-s.gs),1)}
        return out
    def ends(s):
        t=s.table()["0-0"]; n={a:int(v) for a,v in t.items()}
        for a in sorted(t,key=lambda a:n[a]-t[a])[:100-sum(n.values())]: n[a]+=1
        return n,t
