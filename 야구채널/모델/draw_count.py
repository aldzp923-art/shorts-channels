"""12카운트 모델로 한 타석을 한 번 뽑는다 (Claude 전담).
python3 draw_count.py 투수.json 타자.json 시드 티어 결과.json
scipy가 없으면 scipy대체/의 Nelder-Mead를 쓴다. 이 대체본으로 12/28 구자욱·12/29 김도영 추첨 파일을 다시 뽑아 완전히 같게 나오는 것을 확인했다(2026-12-29).
"""
import json,sys,os,copy
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
try: import scipy.optimize  # noqa
except ImportError: sys.path.insert(0,os.path.join(HERE,"scipy대체"))
from count_model import CountModel
P,B=(json.load(open(a,encoding="utf-8")) for a in sys.argv[1:3]); seed,tier,out=int(sys.argv[3]),sys.argv[4],sys.argv[5]
if os.path.exists(out): sys.exit("이미 뽑은 파일이 있다. 다시 뽑지 않는다: "+out)
f=lambda T:{c:{k:float(v) for k,v in d.items()} for c,d in T.items()}
m=CountModel(P,B,tier=tier); n,v=m.ends()
P1=copy.deepcopy(P); P1["가정"]["MLB_삼진배수"]=1.0; m1=CountModel(P1,B,tier=tier)
sens={t:f(CountModel(P,B,tier=t).table())["0-0"] for t in "ABC"}
d=m.draw(seed)
json.dump(dict(예상확률=n,예상확률_소수=v,카운트별_예상확률=f(m.table()),
  비교_보정없음_1배=dict(예상확률=m1.ends()[0],카운트별_예상확률=f(m1.table())),
  티어별_0_0=sens,
  모델=dict(이름="12카운트 모델 v1 (count_model.py)",MLB_삼진배수=P["가정"]["MLB_삼진배수"],타자티어=tier,
    볼넷_보정배수=round(m.cb,4),인플레이_안타율=round(m.h,4),카운트별_자료출처=m.src),
  추첨=d),open(out,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
print("결말 확률",n); print("최종결과",d["최종결과"],[(o["카운트"],o["구종"],o["결과"]) for o in d["투구"]])
