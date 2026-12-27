#!/usr/bin/env python3
"""Shared timeline / data config for the Lee Jung-hoo vs Misiorowski 1 at-bat short (v2)."""
import math, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLATE_Y = 17 / 12

# ------------------------------------------------------------------ pitch data
EP01 = os.path.join(os.path.dirname(ROOT), "..", "repos", "shorts-channels", "야구채널", "제작도구", "ep01_misiorowski.json")
_ep = None
try:
    _ep = json.load(open(EP01, encoding="utf-8"))
except Exception:
    _ep = None

REAL_P4 = _ep["pitch"] if _ep else {}


def make_pitch(mph, px, pz, ax, ay, az, x0, z0, ext):
    """Synthetic Statcast-style pitch that lands exactly at (px, pz)."""
    p = dict(mph=mph, extension_ft=ext, y0=50.0, x0=x0, z0=z0, ax=ax, ay=ay, az=az,
             plate_x=px, plate_z=pz, sz_top=3.202, sz_bot=1.616, slowmo=10)
    p["vy0"] = -1.467 * mph

    def at(y):
        a, b, c = ay / 2, p["vy0"], p["y0"] - y
        return (-b - math.sqrt(b * b - 4 * a * c)) / (2 * a)

    t1 = at(PLATE_Y)  # total t from y0=50 to the plate plane (release t0 is negative)
    p["vx0"] = (px - x0 - ax * t1 * t1 / 2) / t1
    p["vz0"] = (pz - z0 - az * t1 * t1 / 2) / t1
    return p


REAL = dict(mph=105.5, extension_ft=REAL_P4.get("extension_ft", 7.4777), y0=REAL_P4.get("y0", 50.002),
            x0=REAL_P4.get("x0", -1.4535), z0=REAL_P4.get("z0", 5.3396), vx0=REAL_P4.get("vx0", 7.9329),
            vy0=REAL_P4.get("vy0", -153.345), vz0=REAL_P4.get("vz0", -6.4446), ax=REAL_P4.get("ax", -15.479),
            ay=REAL_P4.get("ay", 36.937), az=REAL_P4.get("az", -9.382), plate_x=REAL_P4.get("plate_x", 0.3215),
            plate_z=REAL_P4.get("plate_z", 2.7025), sz_top=REAL_P4.get("sz_top", 3.202),
            sz_bot=REAL_P4.get("sz_bot", 1.616), slowmo=10)

P1_PITCH = make_pitch(100.7, 0.55, 3.05, -14.5, 33.67, -9.0, -1.40, 5.50, 7.0)   # 4-seam, up & in
P2_PITCH = make_pitch(95.7, 0.60, 2.45, -2.5, 30.41, -12.5, -1.30, 5.60, 6.8)     # cutter, in on the hands
P3_PITCH = make_pitch(88.2, -0.10, 1.20, 6.0, 25.82, -33.0, -1.10, 6.10, 6.6)     # curve, drops below the zone
P4_PITCH = REAL

# breakdown rows: (label, key, pct)  -- each set sums to exactly 100
PITCHES = [
    dict(no=1, pitch=P1_PITCH, pill="1구 포심 162km", pill_col=(255, 88, 70), outcome="whiff",
         bd=[("헛스윙", "whiff", 22), ("파울", "foul", 16), ("땅볼 아웃", "gb", 4), ("뜬공·직선타 아웃", "fb", 5),
             ("안타", "hit", 4), ("지켜봄: 스트라이크", "take_s", 34), ("지켜봄: 볼", "take_b", 15)],
         head="헛스윙!", head_col=(255, 92, 72),
         sub="162km 몸쪽 높은 포심, 배트가 공 아래를 지났다",
         badge=("batter_sd_shock", (255, 84, 72)), small="pitcher_sd_smirk", small_ring=(70, 130, 220),
         prob=(20, 16), b=(0, 0), s=(0, 1), stance="swing"),
    dict(no=2, pitch=P2_PITCH, pill="2구 커터 154km", pill_col=(255, 166, 48), outcome="foul",
         bd=[("헛스윙", "whiff", 18), ("파울", "foul", 26), ("땅볼 아웃", "gb", 12), ("뜬공·직선타 아웃", "fb", 9),
             ("안타", "hit", 5), ("지켜봄: 스트라이크", "take_s", 20), ("지켜봄: 볼", "take_b", 10)],
         head="파울!", head_col=(255, 206, 60),
         sub="154km 커터, 간신히 걸어 3루 쪽 관중석으로",
         badge=("batter_sd_grit", (255, 206, 60)), small="pitcher_sd_smirk", small_ring=(70, 130, 220),
         prob=(16, 14), b=(0, 0), s=(1, 2), stance="swing"),
    dict(no=3, pitch=P3_PITCH, pill="3구 커브 142km", pill_col=(56, 200, 255), outcome="take_b",
         bd=[("헛스윙", "whiff", 26), ("파울", "foul", 12), ("땅볼 아웃", "gb", 8), ("뜬공·직선타 아웃", "fb", 8),
             ("안타", "hit", 4), ("지켜봄: 스트라이크", "take_s", 4), ("지켜봄: 볼", "take_b", 38)],
         head="볼!", head_col=(76, 224, 140),
         sub="142km 커브, 뚝 떨어지는 유인구를 참았다",
         badge=("batter_sd_happy", (76, 224, 140)), small="pitcher_sd_sweat", small_ring=(70, 130, 220),
         prob=(14, 15), b=(0, 1), s=(2, 2), stance="take"),
    dict(no=4, pitch=P4_PITCH, pill="4구 포심 169.8km", pill_col=(255, 70, 50), outcome="hit",
         bd=[("헛스윙", "whiff", 31), ("파울", "foul", 19), ("땅볼 아웃", "gb", 11), ("뜬공·직선타 아웃", "fb", 14),
             ("안타", "hit", 15), ("지켜봄: 스트라이크", "take_s", 9), ("지켜봄: 볼", "take_b", 1)],
         head="좌전 안타!", head_col=(255, 214, 64),
         sub="169.8km를 받아쳤다! 높은 포심 타율 .263",
         badge=("batter_sd_happy", (255, 214, 64)), small="pitcher_sd_sweat", small_ring=(70, 130, 220),
         prob=(15, None), b=(1, 1), s=(2, 2), stance="swing"),
]

# ------------------------------------------------------------------ narration clips (built-in speech, v2)
# name -> (max internal pause seconds, gentle atempo speed)
CLIP_FX = {
    "s0": (0.42, 1.10), "p1a": (0.30, 1.04), "p1b": (0.28, 1.05), "p2a": (0.28, 1.05), "p2b": (0.30, 1.05),
    "p3a": (0.36, 1.08), "p3b": (0.30, 1.05), "p4a": (0.36, 1.08), "p4b": (0.26, 1.10), "s5": (0.36, 1.10),
}

# ------------------------------------------------------------------ scenes (v2, natural caster pace ~39s)
# pitch scenes: t_rel = ball leaves hand, t_out = ball reaches the plate
SCENES = [
    dict(id="vs", dur=7.00, clips=[("s0", 0.30)]),
    dict(id="p", pi=0, dur=5.90, t_out=2.70, t_rel=0.78, clips=[("p1a", 0.08), ("p1b", 2.84)]),
    dict(id="p", pi=1, dur=5.50, t_out=2.60, t_rel=0.62, clips=[("p2a", 0.08), ("p2b", 2.74)]),
    dict(id="p", pi=2, dur=5.90, t_out=2.96, t_rel=0.88, clips=[("p3a", 0.08), ("p3b", 3.10)]),
    dict(id="p", pi=3, dur=8.50, t_out=3.20, t_rel=1.78, clips=[("p4a", 0.08), ("p4b", 3.34)]),
    dict(id="fin", dur=6.25, clips=[("s5", 0.30)]),
]
_t = 0.0
for s in SCENES:
    s["start"] = round(_t, 3)
    _t += s["dur"]
    s["end"] = round(_t, 3)
TOTAL = round(_t, 3)

FINAL_ROWS = [("삼진", 28, (255, 92, 72)), ("뜬공·직선타 아웃", 23, (176, 190, 218)),
              ("땅볼 아웃", 20, (146, 164, 196)), ("안타", 20, (255, 210, 66)), ("볼넷", 9, (76, 224, 140))]

DISCLAIMER = "실제 기록 기반 가상 시뮬레이션 · 확률은 추정"

# v4: VS opening card title pills
VS_TITLES = dict(pitcher="전세계 최고의 투수", batter="KBO 최고의 타자")

# ------------------------------------------------------------------ v2 sprite canvas mapping
# cut_meta.json bbox (in 864x1152 source canvas) -> screen:  screen = (OX + S*ox, OY + S*oy)
PITCHER_MAP = dict(scale=0.22, ox=447.0, oy=626.0)
BATTER_MAP = dict(scale=0.761, bx=475.0, by=1017.0)

if __name__ == "__main__":
    for s in SCENES:
        print(s["id"], s.get("pi", ""), s["start"], "->", s["end"], "dur", s["dur"])
    print("TOTAL", TOTAL)
    for p in PITCHES:
        print(p["no"], p["pill"], "breakdown sum", sum(x[2] for x in p["bd"]))
    print("final sum", sum(r[1] for r in FINAL_ROWS))
