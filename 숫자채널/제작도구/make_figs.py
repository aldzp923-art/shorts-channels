# 모자 지구본 10개(fig_1.png ~ fig_10.png) 만들기. 크레딧 없음.
# 준비: 샌드박스 작업 폴더에 원본 두 장을 hatsA.png(1~5), hatsB.png(6~10)로 받아 둔다.
#   (원본 = Higgsfield job e565eb69-f756-4808-b32f-fec3ccbcc676, 1ce0fb0e-74b2-4d98-ab99-15d8bc0d003b. CLAUDE.md 6절)
# 사용: python3 make_figs.py   -> fig_1.png ... fig_10.png (투명 배경, 카드에 빨간 숫자)
# 원리: 가장자리 색으로 노란 바탕의 2차(Lab) 모델을 만들어 거리로 배경을 지우고,
#       캐릭터마다 가장 네모난 흰 덩어리(카드)를 찾아 그 기울기대로 숫자를 그린다.
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
EN = "/usr/share/fonts/truetype/higgsfield/Montserrat-ExtraBold.ttf"
RED = (237, 58, 64)

def bgdist(src):
    lab = cv2.cvtColor(src, cv2.COLOR_BGR2LAB).astype(float); H, W = src.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]
    band = np.zeros((H, W), bool); band[:30] = 1; band[-30:] = 1; band[:, :30] = 1; band[:, -30:] = 1
    X = np.stack([np.ones(H*W), xx.ravel()/W, yy.ravel()/H, (xx.ravel()/W)**2, (yy.ravel()/H)**2, (xx.ravel()*yy.ravel())/(W*H)], 1)
    bg = np.zeros_like(lab)
    for c in range(3):
        coef, *_ = np.linalg.lstsq(X[band.ravel()], lab[..., c].ravel()[band.ravel()], rcond=None)
        bg[..., c] = (X @ coef).reshape(H, W)
    return np.sqrt(((lab - bg) ** 2).sum(2))

def cutouts(path):
    src = cv2.imread(path); d = bgdist(src)
    hard = (d > 22).astype(np.uint8) * 255
    hard = cv2.morphologyEx(hard, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    ff = (255 - hard).copy(); m2 = np.zeros((ff.shape[0]+2, ff.shape[1]+2), np.uint8); cv2.floodFill(ff, m2, (0, 0), 0)
    hard = hard | ff
    n, lab, st, _ = cv2.connectedComponentsWithStats(hard)
    comps = [i for i in range(1, n) if st[i, 4] > 30000]
    comps.sort(key=lambda i: (st[i, 1] + st[i, 3]//2)//500*10000 + st[i, 0])  # 위 줄 왼→오, 아래 줄 왼→오
    soft = np.clip((d - 12) / 14, 0, 1); rgb = src[..., ::-1]; out = []
    for i in comps:
        x, y, w, h = st[i, :4]; p = 6
        x0, y0 = max(0, x-p), max(0, y-p); x1, y1 = min(src.shape[1], x+w+p), min(src.shape[0], y+h+p)
        reg = cv2.dilate((lab[y0:y1, x0:x1] == i).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        a = np.where(reg, np.maximum(soft[y0:y1, x0:x1], (lab[y0:y1, x0:x1] == i) * 1.0), 0)
        a = (cv2.GaussianBlur(a.astype(np.float32), (3, 3), 0) * 255).astype(np.uint8)
        out.append((rgb[y0:y1, x0:x1].copy(), a))
    return out

def find_card(crop, a):
    c = crop.astype(int); sat = c.max(2) - c.min(2)
    for thr in (195, 170):
        for er in (0, 5, 9, 13):
            white = ((c.min(2) > thr) & (sat < 45) & (a > 150)).astype(np.uint8)
            if er: white = cv2.erode(white, np.ones((er, er), np.uint8))
            k, l2, s2, _ = cv2.connectedComponentsWithStats(white); best = None
            for j in range(1, k):
                if s2[j, 4] < 1200: continue
                pts = np.column_stack(np.nonzero(l2 == j))[:, ::-1].astype(np.float32)
                (cx, cy), (rw, rh), ang = cv2.minAreaRect(pts)
                ar = max(rw, rh) / (min(rw, rh) + 1); rect = s2[j, 4] / (rw*rh + 1)
                if ar >= 1.6 or rect < 0.6: continue  # 머리띠·요리사 모자 같은 흰 소품은 제외
                if best is None or s2[j, 4] > best[0]: best = (s2[j, 4], cx, cy, rw+er, rh+er, ang)
            if best: return best
    raise SystemExit("카드를 못 찾았다: 원본을 눈으로 확인할 것")

def draw_number(crop, a, n):
    _, cx, cy, rw, rh, ang = find_card(crop, a)
    while ang > 45: ang -= 90
    while ang <= -45: ang += 90
    im = Image.fromarray(crop).convert("RGBA"); im.putalpha(Image.fromarray(a))
    t = str(n); side = min(rw, rh); fs = int(side); f = ImageFont.truetype(EN, fs)
    while True:
        bb = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), t, font=f)
        if bb[2]-bb[0] <= side*0.82 and bb[3]-bb[1] <= side*0.72: break
        fs -= 2; f = ImageFont.truetype(EN, fs)
    S = int(side*2); L = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(L)
    sh = max(2, fs//28)
    d.text((S/2+sh, S/2+sh*1.3), t, font=f, fill=(150, 30, 35, 255), anchor="mm")
    d.text((S/2, S/2), t, font=f, fill=RED+(255,), anchor="mm")
    im.alpha_composite(L.rotate(-ang, resample=Image.BICUBIC), (int(cx-S/2), int(cy-S/2)))
    return im

if __name__ == "__main__":
    chars = cutouts("hatsA.png") + cutouts("hatsB.png")
    assert len(chars) == 10, f"지구본이 {len(chars)}개로 잘렸다(10개여야 함)"
    for n, (crop, a) in enumerate(chars, 1):
        draw_number(crop, a, n).save(f"fig_{n}.png")
    print("fig_1.png ~ fig_10.png 완성")
