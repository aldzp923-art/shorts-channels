#!/usr/bin/env python3
"""이정후 vs 미시오로스키 한 타석 — v2 (multi-pose motion + caster cut) 1080x1920 30fps Short.

  python3 render_atbat.py --still 2.0 out.jpg
  python3 render_atbat.py --stills 7.9 a.jpg 10.1 b.jpg
  python3 render_atbat.py --render out.mp4 [audio.wav]
"""
import os, sys, math, time, subprocess, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as C

ROOT = C.ROOT
ASSETS = os.path.join(ROOT, "assets")
FONTS = os.path.join(ROOT, "fonts")
W, H, FPS = 1080, 1920, 30
HITSTOP = 0.10          # P4 contact freeze (3 frames @30fps)

WHITE = (255, 255, 255)
GREY = (172, 186, 210)
YEL = (255, 210, 66)
RED = (255, 92, 72)
GREEN = (76, 224, 140)
CYAN = (60, 200, 255)
DARK = (8, 10, 18)
PANEL_FILL = (10, 18, 34, 240)
PANEL_LINE = (88, 108, 148, 255)

# ------------------------------------------------------------------ helpers
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x

def ease_out(u):
    u = clamp(u); return 1 - (1 - u) ** 3

def ease_in(u):
    u = clamp(u); return u ** 3

def ease_io(u):
    u = clamp(u); return u * u * (3 - 2 * u)

def ease_back(u):
    u = clamp(u); c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (u - 1) ** 3 + c1 * (u - 1) ** 2

def lerp(a, b, k):
    return a + (b - a) * k

def mixc(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))

# ------------------------------------------------------------------ fonts & text images
_FP = {"black": "Pretendard-Black.otf", "xb": "Pretendard-ExtraBold.otf", "bold": "Pretendard-Bold.otf"}
_fc = {}

def F(size, kind="xb"):
    k = (int(size), kind)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(os.path.join(FONTS, _FP[kind]), int(size))
    return _fc[k]

_tc = {}
_probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))

def T_img(text, size, kind="xb", fill=WHITE, stroke=0, stroke_fill=(0, 0, 0), alpha=255, pad=12, sh=0):
    fill = tuple(fill) if len(fill) == 3 else tuple(fill[:3])
    key = (text, size, kind, fill, stroke, tuple(stroke_fill), alpha, pad, sh)
    if key in _tc:
        return _tc[key]
    f = F(size, kind)
    l, tp, r, b = _probe.textbbox((0, 0), text, font=f, stroke_width=stroke)
    w = int(r - l + 2 * pad + sh); h = int(b - tp + 2 * pad + sh)
    im = Image.new("RGBA", (max(1, w), max(1, h)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if sh:
        d.text((pad - l + sh * 0.35, pad - tp + sh), text, font=f, fill=(0, 0, 0, alpha),
               stroke_width=stroke + max(2, sh // 2), stroke_fill=(0, 0, 0, alpha))
    d.text((pad - l, pad - tp), text, font=f, fill=fill + (alpha,), stroke_width=stroke,
           stroke_fill=tuple(stroke_fill) + (alpha,))
    _tc[key] = im
    return im

def stack_text(layers):
    """layers: list of (text,size,kind,fill,stroke,stroke_fill,pad). Composes centered."""
    ims = [T_img(t, s, k, f, st, sf, 255, pd) for (t, s, k, f, st, sf, pd) in layers]
    w = max(i.width for i in ims); h = max(i.height for i in ims)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for i in ims:
        out.alpha_composite(i, ((w - i.width) // 2, (h - i.height) // 2))
    return out

def put(im, src, cx, cy, scale=1.0, alpha=1.0, anchor="mm"):
    if scale != 1.0:
        w = max(1, int(src.width * scale)); h = max(1, int(src.height * scale))
        src = src.resize((w, h), Image.BILINEAR)
    if alpha < 1.0:
        if alpha <= 0: return
        a = src.getchannel("A").point(lambda v: int(v * alpha))
        src = src.copy(); src.putalpha(a)
    if anchor == "mm":
        x = int(round(cx - src.width / 2)); y = int(round(cy - src.height / 2))
    elif anchor == "mb":
        x = int(round(cx - src.width / 2)); y = int(round(cy - src.height))
    elif anchor == "lm":
        x = int(round(cx)); y = int(round(cy - src.height / 2))
    elif anchor == "rm":
        x = int(round(cx - src.width)); y = int(round(cy - src.height / 2))
    else:
        x, y = int(cx), int(cy)
    im.paste(src, (x, y), src)

# ------------------------------------------------------------------ shapes (2x supersampled)
_sc = {}

def rrect_img(w, h, r, fill=None, outline=None, ow=0, ss=2):
    key = ("rr", w, h, r, fill, outline, ow)
    if key in _sc: return _sc[key]
    im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w * ss - 1, h * ss - 1), radius=r * ss, fill=fill, outline=outline,
                        width=int(ow * ss))
    im = im.resize((w, h), Image.LANCZOS)
    _sc[key] = im
    return im

def radial_glow(dm, color, power=2.0):
    key = ("rg", dm, color, power)
    if key in _sc: return _sc[key]
    yy, xx = np.mgrid[0:dm, 0:dm].astype(np.float32)
    r = np.sqrt((xx - dm / 2 + 0.5) ** 2 + (yy - dm / 2 + 0.5) ** 2) / (dm / 2)
    a = np.clip(1 - r, 0, 1) ** power
    arr = np.zeros((dm, dm, 4), np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = color
    arr[..., 3] = (a * 255).astype(np.uint8)
    im = Image.fromarray(arr, "RGBA")
    _sc[key] = im
    return im

def pill_banner(text, size, fg, bg, pad_x=28, pad_y=17, radius=None, shadow=6, kind="black"):
    """Cached bold highlight banner: rounded pill + centered text + drop shadow.
    Returns RGBA image (body top-aligned, shadow strip below); body height = text height + 2*pad_y."""
    key = ("tb", text, size, tuple(fg), tuple(bg), pad_x, pad_y, radius, shadow, kind)
    if key in _sc: return _sc[key]
    ss = 2
    f2 = F(size * ss, kind)
    l2, tp2, r2, b2 = _probe.textbbox((0, 0), text, font=f2)
    w = int(round((r2 - l2) / ss)) + pad_x * 2
    h = int(round((b2 - tp2) / ss)) + pad_y * 2
    if radius is None: radius = h // 2
    im = Image.new("RGBA", (w * ss, (h + shadow) * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if shadow:
        d.rounded_rectangle((0, shadow * ss, w * ss - 1, (h + shadow) * ss - 1), radius=radius * ss,
                            fill=(0, 0, 0, 135))
    d.rounded_rectangle((0, 0, w * ss - 1, h * ss - 1), radius=radius * ss, fill=tuple(bg) + (255,))
    d.text((pad_x * ss - l2, pad_y * ss - tp2), text, font=f2, fill=tuple(fg) + (255,))
    im = im.resize((w, h + shadow), Image.LANCZOS)
    _sc[key] = im
    return im

def vgrad(w, h, top, bot):
    g = Image.new("RGB", (1, h))
    g.putdata([mixc(top, bot, i / max(1, h - 1)) for i in range(h)])
    return g.resize((w, h))

# ------------------------------------------------------------------ pitch trajectory
class Pitch:
    def __init__(self, p):
        self.p = p
        self.t0 = self.at(60.5 - p["extension_ft"]); self.t1 = self.at(C.PLATE_Y); self.T = self.t1 - self.t0
        x, _, z = self.pos(self.T)
        if abs(x - p["plate_x"]) > 0.12 or abs(z - p["plate_z"]) > 0.12:
            raise SystemExit(f"trajectory mismatch {x:.2f},{z:.2f} vs {p['plate_x']},{p['plate_z']}")

    def at(self, y):
        p = self.p; a, b, c = p["ay"] / 2, p["vy0"], p["y0"] - y
        return (-b - math.sqrt(b * b - 4 * a * c)) / (2 * a)

    def pos(self, t):
        t = t + self.t0; p = self.p
        return tuple(p[k + "0"] + p["v" + k + "0"] * t + p["a" + k] * t * t / 2 for k in "xyz")

# projection calibrated to stadium_bg2 (shifted up 170px)
SHIFT = 170
def SP(y): return 120.0 * 13.417 / (y + 12.0)
def PX(x, y): return 540.0 + x * SP(y)
def PZ(z, y): return 652.0 - (z - 7.78) * SP(y)

def ball(d, x, y, r):
    d.ellipse((x - r, y - r, x + r, y + r), fill=(250, 250, 246, 255), outline=(130, 130, 130, 255),
              width=max(1, int(r / 6)))
    if r >= 7:
        w = max(2, int(r / 4.5))
        d.arc((x - r * 0.95, y - r * 0.95, x - r * 0.02, y + r * 0.95), -50, 50, fill=(220, 48, 48, 255), width=w)
        d.arc((x + r * 0.02, y - r * 0.95, x + r * 0.95, y + r * 0.95), 130, 230, fill=(220, 48, 48, 255), width=w)

# bat barrel tip path (screen coords): load tip -> contact -> wrap behind
ARC_CTRL = [(866, 1092), (760, 1128), (616, 1182), (506, 1244), (560, 1300), (716, 1340), (945, 1352)]

def catmull(ctrl, per=14):
    pts = []
    P = [ctrl[0]] + ctrl + [ctrl[-1]]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for j in range(per):
            t = j / per; t2 = t * t; t3 = t2 * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            pts.append((x, y))
    pts.append(ctrl[-1])
    return pts


# ------------------------------------------------------------------ Renderer
class Renderer:
    def __init__(self):
        raw = Image.open(os.path.join(ASSETS, "stadium_bg2.png")).convert("RGB").resize((W, H), Image.LANCZOS)
        ra = np.asarray(raw)
        ba = np.zeros((H, W, 3), np.uint8)
        ba[:H - SHIFT] = ra[SHIFT:]                            # shift field up 170 px
        XF = 70                                                # crossfade band above the seam
        fill = np.asarray(self.make_filler(raw, SHIFT + 8 + XF))   # cloned dirt + chalk lines
        fy = H - (SHIFT + 8)
        top = ba[fy - XF:fy].astype(np.float32)
        k = np.linspace(0, 1, XF, dtype=np.float32)[:, None, None]; k = k * k * (3 - 2 * k)
        ba[fy - XF:fy] = np.clip(top * (1 - k) + fill[:XF].astype(np.float32) * k, 0, 255).astype(np.uint8)
        ba[fy:] = fill[XF:XF + (H - fy)]
        bg = Image.fromarray(ba)
        self.bg = bg
        blur = bg.filter(ImageFilter.GaussianBlur(16))
        self.bg_final = Image.blend(blur, Image.new("RGB", (W, H), (8, 12, 24)), 0.66)
        self.bg_dark = Image.blend(bg.filter(ImageFilter.GaussianBlur(10)), Image.new("RGB", (W, H), (8, 12, 24)), 0.55)

        self.pitches = [Pitch(p["pitch"]) for p in C.PITCHES]
        p0 = C.PITCHES[0]["pitch"]
        self.ZB = (int(PX(-0.708, C.PLATE_Y)), int(PZ(p0["sz_top"], C.PLATE_Y)),
                   int(PX(0.708, C.PLATE_Y)), int(PZ(p0["sz_bot"], C.PLATE_Y)))

        self.disc = T_img(C.DISCLAIMER, 29, "bold", (228, 234, 246), stroke=4, stroke_fill=DARK, pad=8)
        self.disc_dark = T_img(C.DISCLAIMER, 29, "bold", (214, 222, 238), stroke=4, stroke_fill=DARK, pad=8)
        self.meta = json.load(open(os.path.join(ASSETS, "cut_meta.json")))
        self._cuts = {}
        self._rs = {}
        self._badges = {}
        self._markers = {}
        self._shells = {}
        self._bd = {}
        self._titles = {}
        self._head = {}
        self._sub = {}
        self._pills = {}
        self.arc_pts = catmull(ARC_CTRL, 14)

        # VS scene gradients
        self.gv_red = vgrad(W, 1200, (176, 22, 34), (92, 10, 22))
        self.gv_blue = vgrad(W, H, (18, 76, 152), (8, 26, 68))
        self.gv_mask = Image.new("L", (W, H), 0)
        yL, yR = 1085, 905
        ImageDraw.Draw(self.gv_mask).polygon([(0, yL), (W, yR), (W, H), (0, H)], fill=255)
        self.vs_base = Image.new("RGB", (W, H))
        self.vs_base.paste(self.gv_red, (0, 0))
        self.vs_base.paste(self.gv_blue, (0, 0), self.gv_mask)
        d = ImageDraw.Draw(self.vs_base, "RGBA")
        d.polygon([(0, yL - 7), (W, yR - 7), (W, yR + 7), (0, yL + 7)], fill=(255, 255, 255, 255))
        d.line((0, yL + 40, W, yR + 40), fill=(255, 255, 255, 46), width=3)
        vg = Image.new("L", (W, H), 0)
        dvg = ImageDraw.Draw(vg)
        for i in range(160):
            a = int(120 * (1 - i / 160) ** 2)
            dvg.rectangle((0, i, W, i + 1), fill=a); dvg.rectangle((0, H - 1 - i, W, H - i), fill=a)
        self.vs_base.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), vg)

    @staticmethod
    def make_filler(raw, hpx):
        """Extrapolate home-plate dirt below the cropped frame: mosaic of clean dirt patches + chalk lines."""
        a = np.asarray(raw).astype(np.float32)
        lum = a.mean(axis=2)
        white = (lum > 150).astype(np.float32)
        I = np.pad(white.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        def frac(y0, x0, h, w):
            return (I[y0 + h, x0 + w] - I[y0, x0 + w] - I[y0 + h, x0] + I[y0, x0]) / (h * w)
        cand = []
        for y0 in range(1380, 1920 - 120, 8):
            for x0 in range(0, 1080 - 160, 8):
                if frac(y0, x0, 120, 160) < 0.002:
                    seg = a[y0:y0 + 120, x0:x0 + 160]
                    mr, mg, mb = seg[..., 0].mean(), seg[..., 1].mean(), seg[..., 2].mean()
                    if mr - mb > 45 and 80 < seg.mean() < 150 and mr > mg > mb:
                        cand.append((y0, x0))
        cand = np.array(cand)
        rng = np.random.RandomState(5)
        canvas = np.zeros((hpx, W, 3), np.float32); wsum = np.zeros((hpx, W), np.float32)
        def stamp(y, x, ph, pw):
            y0, x0 = cand[rng.randint(len(cand))]
            patch = a[y0:y0 + ph, x0:x0 + pw].copy()
            if rng.rand() < 0.5: patch = patch[:, ::-1]
            if rng.rand() < 0.5: patch = patch[::-1]
            fe = 18
            wy = np.minimum(np.arange(ph), np.arange(ph)[::-1]) / fe
            wx = np.minimum(np.arange(pw), np.arange(pw)[::-1]) / fe
            wgt = np.clip(np.minimum(wy[:, None], wx[None, :]), 0.02, 1.0)
            dy0 = max(0, -y); dx0 = max(0, -x)
            dy1 = min(ph, hpx - y); dx1 = min(pw, W - x)
            if dy1 <= dy0 or dx1 <= dx0: return
            ys = slice(y + dy0, y + dy1); xs = slice(x + dx0, x + dx1)
            canvas[ys, xs] += patch[dy0:dy1, dx0:dx1] * wgt[dy0:dy1, dx0:dx1, None]
            wsum[ys, xs] += wgt[dy0:dy1, dx0:dx1]
        for r, yy in enumerate(range(-30, hpx, 90)):
            for c, xx in enumerate(range(-40 + (r % 2) * 60, W, 130)):
                stamp(yy, xx, 120, 160)
        fill = canvas / np.maximum(wsum, 1e-3)[:, :, None]
        fill = np.where(wsum[:, :, None] > 0, fill, a[1860:1920].mean(axis=(0, 1)))
        for (c, sl, w0) in [(33.5, -0.16, 26), (693.0, 0.03, 30), (1046.0, 0.20, 27)]:
            for y in range(hpx):
                cx = c + sl * (y - hpx + 1 + 4); x0 = int(cx - w0 / 2); x1 = int(cx + w0 / 2)
                xs = np.arange(max(0, x0), min(W, x1))
                if len(xs) == 0: continue
                edge = np.clip(np.minimum((xs - x0) / 3.5, (x1 - xs) / 3.5), 0, 1)
                al = (rng.uniform(0.60, 1.0, len(xs)) * edge * 0.80)[:, None]
                fill[y, xs] = fill[y, xs] * (1 - al) + np.array([224, 217, 204], np.float32) * al
        out = Image.fromarray(np.clip(fill, 0, 255).astype(np.uint8))
        return out.filter(ImageFilter.GaussianBlur(0.6))

    # ------------------------------------------------ sprite placement (canvas-mapped)
    def cut(self, name):
        if name not in self._cuts:
            self._cuts[name] = Image.open(os.path.join(ASSETS, "cut_" + name + ".png")).convert("RGBA")
        return self._cuts[name]

    def place_sprite(self, im, name, scale, ox, oy, alpha=1.0, sc_mul=1.0, dx=0.0, dy=0.0, rot=0.0):
        """Place a cut sprite so that original-canvas point (x,y) maps to (ox + s*x, oy + s*y).
        Scaling pivots on the sprite's foot anchor (keeps feet planted)."""
        m = self.meta[name]; x0, y0 = m["bbox"][0], m["bbox"][1]
        fx, fy = m["foot"]
        src = self.cut(name)
        s = scale * sc_mul
        w = max(2, int(round(src.width * s))); h = max(2, int(round(src.height * s)))
        if abs(rot) < 0.01:
            key = (name, w, h)
            if key not in self._rs:
                self._rs[key] = src.resize((w, h), Image.LANCZOS)
            sp = self._rs[key]
            if alpha < 0.999:
                if alpha <= 0.004: return None
                sp = sp.copy(); sp.putalpha(sp.getchannel("A").point(lambda v: int(v * alpha)))
            oxe = ox + fx * scale * (1.0 - sc_mul) + dx
            oye = oy + fy * scale * (1.0 - sc_mul) + dy
            px = int(round(oxe + x0 * s)); py = int(round(oye + y0 * s))
            im.paste(sp, (px, py), sp)
            return (px, py, w, h)
        # rotated placement (small angles only)
        sp = src.resize((w, h), Image.LANCZOS).rotate(rot, resample=Image.BICUBIC, expand=True)
        if alpha < 0.999:
            if alpha <= 0.004: return None
            sp = sp.copy(); sp.putalpha(sp.getchannel("A").point(lambda v: int(v * alpha)))
        oxe = ox + fx * scale * (1.0 - sc_mul) + dx
        oye = oy + fy * scale * (1.0 - sc_mul) + dy
        px = int(round(oxe + x0 * s)); py = int(round(oye + y0 * s))
        im.paste(sp, (px - (sp.width - w) // 2, py - (sp.height - h) // 2), sp)
        return (px, py, w, h)

    # ------------------------------------------------ 4-frame pitcher sequence
    def draw_pitcher(self, im, t, sc):
        Tr = sc["t_rel"]
        S, OX, OY = C.PITCHER_MAP["scale"], C.PITCHER_MAP["ox"], C.PITCHER_MAP["oy"]
        t_stride = max(0.10, Tr - 0.40)      # stride launch
        t_relp = t_stride + 0.20             # release pose starts (ball leaves at Tr)
        t_fol = Tr + 0.07                    # follow-through pose
        if t < t_stride:
            # windup: balance leg kick, coiled breathing (+ lean-in anticipation)
            dy = 3.0 * math.sin(t * 4.6) * min(1.0, t / 0.2)
            scm = 1.0 + 0.008 * math.sin(t * 3.9 + 0.4)
            ant = ease_in(clamp((t - (t_stride - 0.16)) / 0.16)) if t > t_stride - 0.16 else 0.0
            dy += 5.0 * ant; scm += 0.022 * ant
            self.place_sprite(im, "pitcher_windup", S, OX, OY, sc_mul=scm, dy=dy)
        elif t < t_relp:
            # stride + directional ghost trail toward the back of the mound
            u = clamp((t - t_stride) / (t_relp - t_stride))
            for k in (3, 2, 1):
                a = max(0.0, (0.40 - 0.09 * k) * (1.0 - 0.40 * u))
                if a > 0.01:
                    self.place_sprite(im, "pitcher_stride", S, OX, OY, alpha=a,
                                      sc_mul=1.0 - 0.055 * k - 0.02 * u, dx=-11.0 * k * (0.45 + 0.8 * u), dy=-9.0 * k * (0.45 + 0.8 * u))
            scm = 1.0 + 0.055 * ease_out(u)
            dy = -4.0 * math.sin(u * math.pi) + 2.0 * u
            self.place_sprite(im, "pitcher_stride", S, OX, OY, sc_mul=scm, dy=dy)
        elif t < t_fol:
            # release pose (whip forward)
            v = clamp((t - t_relp) / (t_fol - t_relp))
            scm = 1.05 - 0.035 * v
            dy = -2.5 * math.sin(v * math.pi)
            self.place_sprite(im, "pitcher_stride", S, OX, OY, alpha=0.42 * (1 - v),
                              sc_mul=1.0, dx=-24 * (1 - v) - 6, dy=-18 * (1 - v) - 3)
            self.place_sprite(im, "pitcher_release", S, OX, OY, sc_mul=scm, dy=dy)
        else:
            # full follow-through, recoil settling
            w = clamp((t - t_fol) / 0.24)
            scm = 1.02 - 0.04 * ease_out(w)
            dy = -4.0 * (1 - ease_out(w)) + 1.5 * math.sin(w * math.pi)
            self.place_sprite(im, "pitcher_follow", S, OX, OY, sc_mul=scm, dy=dy)

    # ------------------------------------------------ 4-frame batter sequence
    def draw_batter(self, im, pi, t, sc):
        To, Tr = sc["t_out"], sc["t_rel"]
        S, BX, BY = C.BATTER_MAP["scale"], C.BATTER_MAP["bx"], C.BATTER_MAP["by"]
        def P(name, alpha=1.0, dy=0.0, dx=0.0, scm=1.0):
            self.place_sprite(im, name, S, BX, BY, alpha=alpha, dy=dy, dx=dx, sc_mul=scm)
        XF = 0.04                   # 1-frame blend = soft motion blur without a double image
        if pi == 2:
            # curveball: stance -> quick check-swing load hold -> snap back to stance
            t1 = To - 0.42; t2 = To + 0.08
            if t < t1:
                P("batter_stance")
            elif t < t1 + XF:
                k = (t - t1) / XF; P("batter_stance", 1 - k); P("batter_load", k, dx=4 * k)
            elif t < t2:
                k = ease_out(clamp((t - (t2 - 0.20)) / 0.20))
                P("batter_load", 1.0, dx=6 + 9 * k, dy=3.0 * k, scm=1.0 - 0.008 * k)
            elif t < t2 + XF:
                k = (t - t2) / XF; P("batter_load", 1 - k, dx=15); P("batter_stance", k)
            else:
                s = math.sin((t - t2 - XF) * 5.0) * math.exp(-(t - t2 - XF) * 6)
                P("batter_stance", dy=2.0 * s)
            return
        t_load = Tr - 0.02          # hands load as the pitcher releases
        t_sw = To - 0.34            # swing launch
        t_fol = To + 0.11           # follow-through after contact
        if t < t_load:
            P("batter_stance")
        elif t < t_load + XF:
            k = (t - t_load) / XF; P("batter_stance", 1 - k); P("batter_load", k, dx=5 * k)
        elif t < t_sw:
            k = clamp((t - t_load) / (t_sw - t_load))
            P("batter_load", dx=6 - 8 * k, dy=1.6 * math.sin(t * 17), scm=1.0 + 0.007 * math.sin(k * math.pi))
        elif t < t_fol:
            k = ease_out((t - t_sw) / (To - t_sw)) if t < To else 1.0
            P("batter_swing", dx=12 * (1 - k), scm=1.0 + 0.012 * k)
        else:
            k = ease_out(clamp((t - t_fol) / 0.16))
            P("batter_follow", scm=1.0 + 0.014 * (1 - k), dx=7 * (1 - k), dy=-2.5 * (1 - k))

    # ------------------------------------------------ glowing bat-swing arc
    def draw_bat_arc(self, im, pi, t, sc):
        if pi == 2:
            return
        To = sc["t_out"]
        t_sw = To - 0.34
        ts = t_sw + 0.01
        if t < ts or t > To + 0.30:
            return
        if t < To:
            u = clamp((t - ts) / (To - ts)); prog = 0.58 * (u ** 1.45)
            fade = 1.0
        else:
            u = clamp((t - To) / 0.17); prog = 0.58 + 0.42 * ease_out(u)
            fade = 1.0 if t < To + 0.11 else clamp(1 - (t - To - 0.11) / 0.17)
        if fade <= 0.01 or prog <= 0.01:
            return
        pts = self.arc_pts
        n = max(3, int(round(len(pts) * prog)))
        seg = pts[:n]
        xs = [p[0] for p in seg]; ys = [p[1] for p in seg]
        pad = 24
        bx0 = max(0, int(min(xs) - pad)); by0 = max(0, int(min(ys) - pad))
        bx1 = min(W, int(max(xs) + pad + 40)); by1 = min(H, int(max(ys) + pad + 40))
        lw, lh = bx1 - bx0, by1 - by0
        if lw < 4 or lh < 4: return
        glow = Image.new("RGBA", (lw, lh), (0, 0, 0, 0)); dg = ImageDraw.Draw(glow)
        core = Image.new("RGBA", (lw, lh), (0, 0, 0, 0)); dc = ImageDraw.Draw(core)
        fg = ImageDraw.Draw(core)
        def loc(p): return (p[0] - bx0, p[1] - by0)
        m = len(seg)
        for i in range(1, m):
            u_i = i / max(1, m - 1)                   # 0 tail .. 1 head
            w_glow = (16 + 30 * u_i ** 1.1) * 2.1
            w_mid = 7 + 15 * u_i ** 1.1
            w_core = 2.5 + 6 * u_i ** 1.1
            a_g = int((0.10 + 0.24 * u_i) * 255 * fade)
            a_m = int((0.42 + 0.42 * u_i) * 255 * fade)
            a_c = int((0.50 + 0.48 * u_i) * 255 * fade)
            dg.line([loc(seg[i - 1]), loc(seg[i])], fill=(255, 170, 50, a_g), width=int(w_glow))
            dc.line([loc(seg[i - 1]), loc(seg[i])], fill=(255, 226, 110, a_m), width=int(w_mid))
            dc.line([loc(seg[i - 1]), loc(seg[i])], fill=(255, 255, 255, a_c), width=max(2, int(w_core)))
            p_ = loc(seg[i]); r_ = max(1, int(w_core / 2))
            dc.ellipse((p_[0] - r_, p_[1] - r_, p_[0] + r_, p_[1] + r_), fill=(255, 255, 255, a_c))
        glow = glow.filter(ImageFilter.GaussianBlur(10))
        im.paste(glow, (bx0, by0), glow)
        im.paste(core, (bx0, by0), core)
        # speed streaks trailing just outside the arc + sparks at the leading edge
        stk = Image.new("RGBA", (lw, lh), (0, 0, 0, 0)); ds = ImageDraw.Draw(stk)
        for off, aw, al in ((26, 3, 0.55), (40, 2, 0.38), (-22, 2, 0.30)):
            i0 = int(m * 0.25); i1 = m - 1
            if i1 - i0 < 3: continue
            line = []
            for i in range(i0, i1 + 1):
                a = seg[i - 1] if i > 0 else seg[i]; b = seg[i]
                tx, ty = b[0] - a[0], b[1] - a[1]; L = math.hypot(tx, ty) or 1.0
                nx, ny = -ty / L, tx / L
                line.append(loc((b[0] + nx * off, b[1] + ny * off)))
            ds.line(line, fill=(255, 250, 225, int(255 * al * fade)), width=aw)
        hx, hy = loc(seg[-1])
        rr = np.random.RandomState(int(t * 30) + 7)
        for i in range(7):
            ang = rr.uniform(0, 2 * math.pi); dd = rr.uniform(6, 46)
            x = hx + math.cos(ang) * dd; y = hy + math.sin(ang) * dd; r = rr.uniform(2, 5.5)
            ds.ellipse((x - r, y - r, x + r, y + r), fill=(255, 246, 200, int(230 * fade)))
        im.paste(stk, (bx0, by0), stk)

    # ------------------------------------------------ impact FX (P4 contact)
    def hit_impact(self, im, d, bx, by, dtr):
        if dtr < 0:
            return
        # double shock ring
        if dtr < 0.46:
            k = dtr / 0.46; r = 30 + 230 * ease_out(k); a = int(245 * (1 - k) ** 1.25)
            d.ellipse((bx - r, by - r, bx + r, by + r), outline=(255, 214, 90, a), width=16)
            d.ellipse((bx - r, by - r, bx + r, by + r), outline=(255, 255, 255, a), width=6)
        if 0.02 <= dtr < 0.52:
            k = (dtr - 0.02) / 0.50; r = 18 + 130 * ease_out(k); a = int(210 * (1 - k) ** 1.5)
            d.ellipse((bx - r, by - r, bx + r, by + r), outline=(255, 255, 255, a), width=5)
        # radial starburst rays
        if dtr < 0.34:
            k = dtr / 0.34; a = int(255 * (1 - k) ** 1.15); w_ = max(2, int(11 * (1 - k)))
            rng = np.random.RandomState(11)
            for i in range(18):
                ang = i * (2 * math.pi / 18) + rng.uniform(-0.10, 0.10)
                ln = rng.uniform(0.55, 1.0)
                rr0 = 20 + (170 * ln) * ease_out(k) * 0.85
                rr1 = rr0 + 60 * ln * (1 - k) ** 1.2 + 10
                d.line((bx + rr0 * math.cos(ang), by + rr0 * math.sin(ang),
                        bx + rr1 * math.cos(ang), by + rr1 * math.sin(ang)), fill=(255, 240, 150, a), width=w_)
                d.line((bx + rr0 * math.cos(ang), by + rr0 * math.sin(ang),
                        bx + rr1 * math.cos(ang), by + rr1 * math.sin(ang)), fill=(255, 255, 255, int(a * 0.8)), width=max(1, w_ // 3))
        # flying burst particles
        if dtr < 0.62:
            k = dtr / 0.62
            rng2 = np.random.RandomState(23)
            for i in range(28):
                ang = rng2.uniform(0, 2 * math.pi); sp = rng2.uniform(200, 660); sz = rng2.uniform(3.5, 10.5)
                x = bx + math.cos(ang) * sp * dtr
                y = by + math.sin(ang) * sp * dtr * 0.92 + 220 * dtr * dtr
                a = int(255 * (1 - k) ** 1.25)
                r = sz * (1 - 0.45 * k)
                col = (255, 236, 140) if i % 2 else (255, 255, 255)
                d.ellipse((x - r, y - r, x + r, y + r), fill=col + (a,))

    # ------------------------------------------------ sprite / badge caches
    BOX = {"batter_sd_normal": (30, 100, 870, 940), "batter_sd_shock": (30, 100, 870, 940),
           "batter_sd_grit": (30, 100, 870, 940), "batter_sd_happy": (30, 100, 870, 940),
           "pitcher_sd_smirk": (0, 140, 840, 980), "pitcher_sd_sweat": (0, 140, 840, 980)}

    def badge(self, name, dm, ring, ring_w=9):
        key = (name, dm, ring, ring_w)
        if key in self._badges: return self._badges[key]
        ss = 2; D = dm * ss
        src = Image.open(os.path.join(ASSETS, name + ".png")).convert("RGB").crop(self.BOX[name]).resize((D, D), Image.LANCZOS)
        mask = Image.new("L", (D, D), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, D - 1, D - 1), fill=255)
        out = Image.new("RGBA", (D, D), (0, 0, 0, 0))
        out.paste(src, (0, 0), mask)
        dd = ImageDraw.Draw(out)
        dd.ellipse((0, 0, D - 1, D - 1), outline=(6, 10, 20, 255), width=int((ring_w + 6) * ss))
        inset = int((ring_w + 2) * ss)
        dd.ellipse((inset, inset, D - 1 - inset, D - 1 - inset), outline=tuple(ring) + (255,), width=int(ring_w * ss))
        out = out.resize((dm, dm), Image.LANCZOS)
        self._badges[key] = out
        return out

    def marker_pos(self, po):
        p = po.p
        return PX(p["plate_x"], C.PLATE_Y), PZ(p["plate_z"], C.PLATE_Y)

    def marker(self, ph):
        no = ph["no"]; col = ph["pill_col"]
        key = (no, col)
        if key not in self._markers:
            ss = 3; S = 46 * ss
            im = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
            d.ellipse((2 * ss, 2 * ss, S - 2 * ss, S - 2 * ss), fill=tuple(col) + (255,), outline=(10, 12, 22, 255), width=3 * ss)
            f = F(26 * ss, "black"); d.text((S / 2, S / 2 - ss), str(no), font=f, fill=(14, 16, 26, 255), anchor="mm")
            self._markers[key] = im.resize((46, 46), Image.LANCZOS)
        return self._markers[key]

    # ------------------------------------------------ status bar
    def status_shell(self, pi, state):
        key = (pi, state)
        if key in self._shells: return self._shells[key]
        ph = C.PITCHES[pi]; ss = 2
        L = Image.new("RGBA", (W * ss, 230 * ss), (0, 0, 0, 0)); d = ImageDraw.Draw(L)
        d.rounded_rectangle((44 * ss, 40 * ss, 1036 * ss, 214 * ss), radius=38 * ss, fill=PANEL_FILL, outline=PANEL_LINE, width=3 * ss)
        d.rounded_rectangle((62 * ss, 54 * ss, 628 * ss, 126 * ss), radius=36 * ss, fill=tuple(ph["pill_col"]) + (255,))
        d.text((345 * ss, 90 * ss), ph["pill"], font=F(44 * ss, "black"), fill=(16, 18, 28, 255), anchor="mm")
        bf, sf = ph["b"][state], ph["s"][state]
        d.text((668 * ss, 88 * ss), "B", font=F(42 * ss, "black"), fill=(255, 255, 255, 255), anchor="mm")
        for i in range(3):
            cx = (716 + i * 46) * ss; cy = 90 * ss
            fill = (86, 224, 140, 255) if i < bf else (36, 52, 88, 255)
            d.ellipse((cx - 16 * ss, cy - 16 * ss, cx + 16 * ss, cy + 16 * ss), fill=fill, outline=(86, 106, 146, 255), width=2 * ss)
        d.text((878 * ss, 88 * ss), "S", font=F(42 * ss, "black"), fill=(255, 255, 255, 255), anchor="mm")
        for i in range(2):
            cx = (926 + i * 46) * ss; cy = 90 * ss
            fill = (255, 206, 60, 255) if i < sf else (36, 52, 88, 255)
            d.ellipse((cx - 16 * ss, cy - 16 * ss, cx + 16 * ss, cy + 16 * ss), fill=fill, outline=(86, 106, 146, 255), width=2 * ss)
        d.text((64 * ss, 172 * ss), "이 타석 안타 확률", font=F(34 * ss, "bold"), fill=GREY + (255,), anchor="lm")
        d.rounded_rectangle((352 * ss, 158 * ss, 902 * ss, 186 * ss), radius=14 * ss, fill=(38, 54, 92, 255))
        im = L.resize((W, 230), Image.LANCZOS)
        self._shells[key] = im
        return im

    def status_bar(self, im, pi, t, T_out):
        ph = C.PITCHES[pi]; pb, pa = ph["prob"]
        sw_t = T_out + 0.12
        state = 1 if t >= sw_t else 0
        fl = clamp(1 - abs(t - sw_t) / 0.30) if t >= sw_t else 0
        put(im, self.status_shell(pi, state), 0, 0, anchor="lt")
        d = ImageDraw.Draw(im, "RGBA")
        roll = ease_out((t - sw_t) / 0.65)
        if pa is None:            # 4th pitch: hit!
            if t < sw_t:
                val = pb; col = YEL; txt = f"{pb}%"; full = False
            else:
                val = lerp(pb, 25.0, roll); col = YEL; txt = "안타!"; full = True
        else:
            val = lerp(pb, pa, roll); txt = f"{val:.0f}%"
            if t < sw_t: col = YEL
            else: col = RED if pa < pb else GREEN
        bx0, bw = 352, 550
        wpx = int(bw * clamp(val / 25.0, 0, 1) // 4 * 4)
        if wpx > 6:
            bar = rrect_img(wpx, 28, 14, fill=tuple(col) + (255,))
            im.paste(bar, (bx0, 158), bar)
        ts = T_img(txt, 48, "black", col, stroke=4, stroke_fill=DARK, pad=6)
        put(im, ts, 1016, 172, anchor="rm", scale=1 + 0.16 * fl)

    # ------------------------------------------------ breakdown panel
    def bd_img(self, pi):
        if pi in self._bd: return self._bd[pi]
        ph = C.PITCHES[pi]; ss = 2
        L = Image.new("RGBA", (W * ss, 420 * ss), (0, 0, 0, 0)); d = ImageDraw.Draw(L)
        d.rounded_rectangle((44 * ss, 0, 1036 * ss, 414 * ss), radius=34 * ss, fill=(10, 18, 34, 242),
                            outline=PANEL_LINE, width=3 * ss)
        d.text((72 * ss, 20 * ss), "이 공에서 나올 수 있는 결과 (추정)", font=F(33 * ss, "bold"), fill=GREY + (255,))
        hl_col = tuple(ph["pill_col"]) + (255,)
        for i, (label, key, pct) in enumerate(ph["bd"]):
            y = 68 + i * 48
            hit = (key == ph["outcome"])
            if hit:
                d.rounded_rectangle((58 * ss, (y - 3) * ss, 1022 * ss, (y + 43) * ss), radius=12 * ss,
                                    fill=tuple(ph["pill_col"]) + (62,))
                tcol = (255, 255, 255, 255); pcol = hl_col
            else:
                tcol = (212, 220, 236, 255); pcol = (196, 206, 226, 255)
            d.text((78 * ss, (y + 20) * ss), label, font=F(33 * ss, "xb"), fill=tcol, anchor="lm")
            bx0, bx1 = 430, 800
            d.rounded_rectangle((bx0 * ss, (y + 10) * ss, bx1 * ss, (y + 32) * ss), radius=11 * ss, fill=(42, 56, 94, 255))
            w = max(12, (bx1 - bx0) * pct / 40.0)
            d.rounded_rectangle((bx0 * ss, (y + 10) * ss, (bx0 + w) * ss, (y + 32) * ss), radius=11 * ss, fill=pcol)
            d.text((1010 * ss, (y + 20) * ss), f"{pct}%", font=F(36 * ss, "black"), fill=pcol, anchor="rm")
        im = L.resize((W, 420), Image.LANCZOS)
        self._bd[pi] = im
        return im

    def panel_off(self, t, T_out, D):
        pin, pout = T_out + 0.26, D - 0.34
        if t < pin: return -440.0
        if t < pin + 0.26: return -440.0 * (1 - ease_out((t - pin) / 0.26))
        if t < pout: return 0.0
        if t < pout + 0.24: return -440.0 * ease_io((t - pout) / 0.24)
        return -440.0

    def head_imgs(self, pi):
        if pi in self._head: return self._head[pi], self._sub[pi]
        ph = C.PITCHES[pi]
        size = 150 if ph["outcome"] != "hit" else 120      # P4 shrunk so marker ③ below the zone stays readable
        h = T_img(ph["head"], size, "black", ph["head_col"], stroke=13 if size > 130 else 11, stroke_fill=DARK, sh=7, pad=18)
        sub = T_img(ph["sub"], 40 if pi != 3 else 37, "xb", (255, 255, 255), stroke=6, stroke_fill=DARK, sh=4, pad=10)
        strip = rrect_img(sub.width + 34, 74 if pi != 3 else 68, 20, fill=(8, 12, 24, 200)) if sub.width + 34 < 1000 else None
        self._head[pi] = h; self._sub[pi] = (sub, strip)
        return self._head[pi], self._sub[pi]

    # ------------------------------------------------ v4 VS title pills
    def vs_title(self, side):
        if side not in self._titles:
            txt = C.VS_TITLES["pitcher" if side == "p" else "batter"]
            self._titles[side] = pill_banner(txt, 52, (18, 20, 30), YEL, pad_x=28, pad_y=17, shadow=6)
        return self._titles[side]

    # ------------------------------------------------ name pills
    def pill(self, kind):
        if kind in self._pills: return self._pills[kind]
        ss = 2
        if kind == "pitcher":
            w, h = 500, 108
            L = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0)); d = ImageDraw.Draw(L)
            d.rounded_rectangle((44 * ss, 4 * ss, (w - 4) * ss, (h - 4) * ss), radius=50 * ss, fill=(10, 16, 30, 235),
                                outline=(120, 138, 176, 255), width=3 * ss)
            d.text((116 * ss, 52 * ss), "미시오로스키", font=F(40 * ss, "xb"), fill=(255, 255, 255, 255), anchor="lm")
            nw = d.textlength("미시오로스키", font=F(40 * ss, "xb"))
            d.text((116 * ss + nw + 14 * ss, 52 * ss), "#32", font=F(36 * ss, "black"), fill=YEL + (255,), anchor="lm")
            pill = L.resize((w, h), Image.LANCZOS)
            bd = self.badge("pitcher_sd_smirk", 102, (255, 96, 76), 7)
            out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            out.alpha_composite(pill, (0, 0)); out.alpha_composite(bd, (0, 3))
            self._pills[kind] = out
        else:
            w, h = 308, 96                                          # v3: +36px so "이정후 #51" keeps right padding
            L = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0)); d = ImageDraw.Draw(L)
            d.rounded_rectangle((40 * ss, 4 * ss, (w - 4) * ss, (h - 4) * ss), radius=44 * ss, fill=(10, 16, 30, 235),
                                outline=(120, 138, 176, 255), width=3 * ss)
            d.text((106 * ss, 46 * ss), "이정후", font=F(38 * ss, "xb"), fill=(255, 255, 255, 255), anchor="lm")
            nw = d.textlength("이정후", font=F(38 * ss, "xb"))
            d.text((106 * ss + nw + 12 * ss, 46 * ss), "#51", font=F(34 * ss, "black"), fill=YEL + (255,), anchor="lm")
            pill = L.resize((w, h), Image.LANCZOS)
            bd = self.badge("batter_sd_normal", 90, (255, 176, 64), 7)
            out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            out.alpha_composite(pill, (0, 0)); out.alpha_composite(bd, (0, 3))
            self._pills[kind] = out
        return self._pills[kind]

    # ------------------------------------------------ flight drawing
    @staticmethod
    def flight_xy(po, u):
        """Ball screen position for progress u: leaves the release hand, then converges onto the 3D trajectory."""
        x, y, z = po.pos(u * po.T)
        px, py = PX(x, y), PZ(z, y)
        if u < 0.12:
            w = (1.0 - ease_out(u / 0.12)) ** 2
            hx = C.PITCHER_MAP["ox"] + 674.0 * C.PITCHER_MAP["scale"]
            hy = C.PITCHER_MAP["oy"] + 706.0 * C.PITCHER_MAP["scale"]
            x0_, y0_, z0_ = po.pos(0.0)
            px0, py0 = PX(x0_, y0_), PZ(z0_, y0_)
            px += (hx - px0) * w; py += (hy - py0) * w
        return px, py

    def draw_flight(self, im, d, po, u, col, u0=0.0):
        n = 22; pts = []
        for i in range(n + 1):
            uu = u0 + (u - u0) * i / n
            x, y, z = po.pos(uu * po.T)
            pts.append((PX(x, y), PZ(z, y)))
        if len(pts) > 1:
            d.line(pts, fill=(col[0], col[1], col[2], 235), width=9, joint="curve")
            d.line(pts, fill=(255, 255, 255, 120), width=3, joint="curve")
        return self.flight_xy(po, u)

    # ------------------------------------------------ scenes
    def scene_vs(self, t):
        im = self.vs_base.copy()
        d = ImageDraw.Draw(im, "RGBA")
        rng = np.random.RandomState(7)
        for i in range(26):
            x0 = rng.uniform(30, 1050); y0 = rng.uniform(300, 1800); v = rng.uniform(40, 110); sp = rng.uniform(0, 6.28)
            y = (y0 - v * t) % (H + 40) - 20; x = x0 + 18 * math.sin(t * 0.9 + sp)
            r = rng.uniform(2.5, 5.5); a = int(120 + 80 * math.sin(t * 2.2 + sp))
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 226, 150, max(0, a)))
        if t >= 0.08:
            k = ease_back(clamp((t - 0.08) / 0.26))
            pill = rrect_img(470, 112, 56, fill=YEL + (255,))
            put(im, pill, 540, 150, scale=max(0.05, k))
            put(im, T_img("오늘의 대결", 62, "black", (18, 20, 30), pad=8), 540, 150, scale=max(0.05, k), alpha=clamp((t - 0.08) / 0.08))
        # badge glow pulses synced to the caster roll-call ("사이영상 투수..." ~2.36, "한국 1번 타자..." ~4.48)
        def pulse(t0, w=0.55):
            return math.exp(-((t - t0) / (w * 0.45)) ** 2) if t >= t0 - 0.05 else 0.0
        if t >= 0.20:
            s = ease_out(clamp((t - 0.20) / 0.38)); dx = (1 - s) * 330
            pp = pulse(2.36)
            put(im, radial_glow(700, (255, 90, 70)), 790 + dx, 560, alpha=min(0.7, 0.35 * s + 0.32 * pp), scale=1.0 + 0.14 * pp)
            put(im, self.badge("pitcher_sd_smirk", 520, (255, 96, 76), 11), 790 + dx, 560 + 3 * math.sin(t * 3.2), scale=1.0 + 0.045 * pp)
        if t >= 0.38:
            s = ease_out(clamp((t - 0.38) / 0.38)); dx = -(1 - s) * 330
            pb = pulse(4.48)
            put(im, radial_glow(700, (255, 190, 90)), 290 + dx, 1310, alpha=min(0.65, 0.30 * s + 0.32 * pb), scale=1.0 + 0.14 * pb)
            put(im, self.badge("batter_sd_normal", 520, (255, 176, 64), 11), 290 + dx, 1310 + 3 * math.sin(t * 3.2 + 1.2), scale=1.0 + 0.045 * pb)
        # ---- v4: bold yellow title pills — "전세계 최고의 투수" vs "KBO 최고의 타자" (stats kept cleanly below)
        pp_a = pulse(2.36); pp_b = pulse(4.48)
        # pitcher block (left)
        tt = 0.56
        if t >= tt:
            a = clamp((t - tt) / 0.22); dx = (1 - ease_out(a)) * -46
            put(im, T_img("미시오로스키", 86, "xb", WHITE, stroke=9, stroke_fill=DARK, sh=4, pad=10), 62 + dx, 510, anchor="lm", alpha=a)
        tt = 0.64
        if t >= tt:
            a = clamp((t - tt) / 0.20); u = clamp((t - tt) / 0.30)
            s = max(0.05, lerp(0.72, 1.0, ease_back(u))) * (1.0 + 0.045 * pp_a)
            dx = (1 - ease_out(clamp((t - tt) / 0.26))) * -46
            title = self.vs_title("p")
            put(im, title, 62 + dx, 608 + 3, scale=s, alpha=a, anchor="lm")   # +3: drop-shadow strip offset
        p_lines = [("평균 162km · 최고 169.8km", 34, "xb", WHITE, 5, 688),
                   ("탈삼진 252 · 피안타율 .157", 32, "xb", (208, 218, 236), 4, 738)]
        for i, (txt, sz, kd, col, st, yy) in enumerate(p_lines):
            tt = 0.80 + i * 0.07
            if t >= tt:
                a = clamp((t - tt) / 0.22); dx = (1 - ease_out(a)) * -46
                put(im, T_img(txt, sz, kd, col, stroke=st, stroke_fill=DARK, sh=4, pad=10), 62 + dx, yy, anchor="lm", alpha=a)
        # batter block (right)
        tt = 0.74
        if t >= tt:
            a = clamp((t - tt) / 0.22); dx = (1 - ease_out(a)) * 46
            put(im, T_img("이정후", 112, "xb", WHITE, stroke=10, stroke_fill=DARK, sh=4, pad=10), 1018 + dx, 1152, anchor="rm", alpha=a)
        tt = 0.82
        if t >= tt:
            a = clamp((t - tt) / 0.20); u = clamp((t - tt) / 0.30)
            s = max(0.05, lerp(0.72, 1.0, ease_back(u))) * (1.0 + 0.045 * pp_b)
            dx = (1 - ease_out(clamp((t - tt) / 0.26))) * 46
            title = self.vs_title("b")
            put(im, title, 1018 + dx, 1262 + 3, scale=s, alpha=a, anchor="rm")
        b_lines = [("높은 포심 타율 .263", 36, "xb", WHITE, 5, 1342), ("배트 스피드 110km/h", 30, "xb", (208, 218, 236), 4, 1394),
                   ("열린 스탠스 41°", 30, "xb", (208, 218, 236), 4, 1440)]
        for i, (txt, sz, kd, col, st, yy) in enumerate(b_lines):
            tt = 0.98 + i * 0.07
            if t >= tt:
                a = clamp((t - tt) / 0.22); dx = (1 - ease_out(a)) * 46
                put(im, T_img(txt, sz, kd, col, stroke=st, stroke_fill=DARK, sh=4, pad=10), 1018 + dx, yy, anchor="rm", alpha=a)
        tv = 0.86
        if t >= tv:
            k = clamp((t - tv) / 0.17)
            s = lerp(2.4, 1.0, ease_out(k)) * (1.0 + 0.018 * math.sin((t - tv) * 3.4)) if t > tv + 0.3 else lerp(2.4, 1.0, ease_out(k))
            dx = dy = 0
            if t - tv < 0.22:
                amp = 16 * (1 - (t - tv) / 0.22)
                dx = amp * math.sin((t - tv) * 95); dy = amp * 0.6 * math.cos((t - tv) * 80)
            vs_img = stack_text([("VS", 200, "black", (255, 70, 54), 26, (255, 255, 255), 30),
                                 ("VS", 200, "black", (255, 70, 54), 13, (10, 10, 18), 26),
                                 ("VS", 200, "black", (255, 70, 54), 0, (0, 0, 0), 26)])
            put(im, vs_img, 540 + dx, 985 + dy, scale=s, alpha=clamp(k * 4))
            if t - tv < 0.34:
                rr = 130 + 260 * ease_out((t - tv) / 0.34); aa = int(200 * (1 - (t - tv) / 0.34))
                d.ellipse((540 - rr, 985 - rr * 0.62, 540 + rr, 985 + rr * 0.62), outline=(255, 255, 255, aa), width=7)
        t1 = 1.45
        if t >= t1:
            s = ease_back(clamp((t - t1) / 0.24))
            put(im, T_img("169.8km 광속구, 맞힐 수 있을까?", 60, "black", YEL, stroke=8, stroke_fill=DARK, sh=5, pad=12),
                540, 1650 + 2.5 * math.sin(t * 2.4), scale=max(0.05, s), alpha=clamp((t - t1) / 0.08))
        t2 = 1.68
        if t >= t2:
            a = clamp((t - t2) / 0.25); dy = (1 - ease_out(a)) * 34
            put(im, T_img("기회는 단 한 타석", 80, "xb", WHITE, stroke=9, stroke_fill=DARK, sh=5, pad=12),
                540, 1748 + 2.0 * math.sin(t * 2.1 + 1) + dy, alpha=a)
        put(im, self.disc, 540, 1858)
        return im

    def scene_pitch(self, pi, sc, t):
        ph = C.PITCHES[pi]; po = self.pitches[pi]; T_out = sc["t_out"]; D = sc["dur"]; Tr = sc["t_rel"]
        # P4 hitstop: freeze the action for 3 frames at contact (FX/flash keep running on real time)
        ta = T_out if (pi == 3 and T_out <= t < T_out + HITSTOP) else t
        dtr = t - T_out
        im = self.bg.copy()
        d = ImageDraw.Draw(im, "RGBA")
        x0, y0, x1, y1 = self.ZB
        za = ease_out((t - 0.12) / 0.25)
        if za > 0:
            d.rectangle((x0, y0, x1, y1), fill=(255, 255, 255, int(16 * za)))
            # v3: 3x3 (9-zone) internal grid — two thin semi-transparent vertical + horizontal lines
            ga = int(140 * za); gw = 2
            zw, zh = x1 - x0, y1 - y0
            for i in (1, 2):
                gx = int(round(x0 + zw * i / 3.0)); gy = int(round(y0 + zh * i / 3.0))
                d.line((gx, y0, gx, y1), fill=(255, 255, 255, ga), width=gw)
                d.line((x0, gy, x1, gy), fill=(255, 255, 255, ga), width=gw)
            d.rectangle((x0 - 4, y0 - 4, x1 + 4, y1 + 4), outline=(255, 255, 255, int(52 * za)), width=11)
            d.rectangle((x0, y0, x1, y1), outline=(255, 255, 255, int(240 * za)), width=5)
        # previous pitch markers
        for k in range(pi):
            mp = self.marker_pos(self.pitches[k])
            put(im, self.marker(C.PITCHES[k]), mp[0], mp[1], alpha=0.95)

        # ---- pitcher 4-frame sequence (behind the ball)
        self.draw_pitcher(im, ta, sc)

        # ---- pitch flight
        t_fs = Tr + 0.02
        col = tuple(ph["pill_col"])
        bx = by = None
        if ta >= t_fs:
            u = clamp((ta - t_fs) / (T_out - t_fs))
            bx, by = self.draw_flight(im, d, po, u, col)
            if ta < T_out:
                rp = 20 + 16 * math.sin(ta * 26)
                d.ellipse((bx - rp, by - rp, bx + rp, by + rp), outline=col + (110,), width=3)
                ball(d, bx, by, 11)
        dt = ta - T_out
        if dt >= 0:
            if dtr < 0.55:
                r = 26 + 74 * ease_out(dtr / 0.55); a = int(230 * (1 - dtr / 0.55))
                d.ellipse((bx - r, by - r, bx + r, by + r), outline=col + (a,), width=6)
            put(im, self.marker(ph), bx, by)
            self.outcome_fx(im, d, ph, dt, bx, by, dtr)
            if pi == 3:
                self.hit_impact(im, d, bx, by, dtr)

        # ---- batter 4-frame sequence + glowing bat arc
        self.draw_batter(im, pi, ta, sc)
        self.draw_bat_arc(im, pi, ta, sc)

        # ---- breakdown panel + name pills (real time)
        off = self.panel_off(t, T_out, D)
        if off > -430:
            bd = self.bd_img(pi); yy0 = 232 + off
            a_bd = clamp((off + 440) / 60)
            if yy0 < 214:
                cut = int(214 - yy0)
                if cut < bd.height:
                    put(im, bd.crop((0, cut, W, bd.height)), 0, 214, anchor="lt", alpha=a_bd)
            else:
                put(im, bd, 0, yy0, anchor="lt", alpha=a_bd)
        pa = clamp(-off / 430.0)
        if pa > 0.01:
            put(im, self.pill("pitcher"), 52, 536, anchor="lt", alpha=pa)
            put(im, self.pill("batter"), 734, 1702, anchor="lt", alpha=pa)   # v3: widened +36px, right edge kept at x=1042

        # ---- status bar (covers the sliding panel)
        self.status_bar(im, pi, t, T_out)

        # ---- outcome headline + caption
        hd, (sub, strip) = self.head_imgs(pi)
        h_dt = t - (T_out + 0.08)
        hy = 1476 if pi != 3 else 1568        # P4: lower & smaller so ③ marker (below zone) stays clear
        sy = 1608 if pi != 3 else 1682
        if h_dt >= 0:
            sc_ = lerp(1.38, 1.0, ease_out(clamp(h_dt / 0.16)))
            put(im, hd, 66 + hd.width / 2, hy, scale=sc_, alpha=clamp(h_dt / 0.07))
            if h_dt >= 0.24:
                a = clamp((h_dt - 0.24) / 0.22); dx = (1 - ease_out(a)) * -40
                if strip is not None:
                    put(im, strip, 52 + dx, sy - strip.height // 2, anchor="lt", alpha=a * 0.96)
                put(im, sub, 70 + dx, sy, anchor="lm", alpha=a)

        # ---- SD badges
        b_dt = t - (T_out + 0.42)
        if b_dt >= 0:
            s = ease_back(clamp(b_dt / 0.24))
            put(im, self.badge(ph["badge"][0], 310, ph["badge"][1], 10), 226, 962 + 3 * math.sin(t * 3.4),
                scale=max(0.02, s), alpha=clamp(b_dt / 0.08))
        s_dt = t - (T_out + 0.60)
        if s_dt >= 0:
            s = ease_back(clamp(s_dt / 0.24))
            put(im, self.badge(ph["small"], 172, ph["small_ring"], 8), 170, 1228, scale=max(0.02, s), alpha=clamp(s_dt / 0.08))

        put(im, self.disc_dark, 486, 1858)

        # ---- P4 contact flash (runs during the hitstop)
        if pi == 3 and 0 <= dtr < 0.17:
            a = int(235 * (1 - dtr / 0.17) ** 2)
            im = Image.blend(im, Image.new("RGB", (W, H), (255, 255, 255)), a / 255)
        return im

    def outcome_fx(self, im, d, ph, dt, bx, by, dtr=None):
        oc = ph["outcome"]; col = tuple(ph["pill_col"])
        if dtr is None: dtr = dt
        if oc == "whiff":
            if dt < 0.16:
                y = by + 150 * ease_out(dt / 0.16); x = bx + 6 * ease_out(dt / 0.16)
                ball(d, x, y, 11)
            if 0.10 <= dt < 0.42:
                k = (dt - 0.10) / 0.32
                r = 16 + 52 * ease_out(k); a = int(220 * (1 - k))
                cx_, cy_ = bx + 6, by + 150
                d.ellipse((cx_ - r, cy_ - r * 0.7, cx_ + r, cy_ + r * 0.7), outline=(255, 255, 255, a), width=5)
        elif oc == "foul":
            k = clamp(dt / 0.62); e = ease_out(k)
            cx_, cy_ = 830, 880
            f = lambda q: ((1 - q) ** 2 * bx + 2 * (1 - q) * q * cx_ + q * q * 952,
                           (1 - q) ** 2 * by + 2 * (1 - q) * q * cy_ + q * q * 700)
            prev = f(max(0, e - 0.12))
            for i in range(1, 6):
                q = e - i * 0.028
                if q <= 0: continue
                px_, py_ = f(q); r = 10 - i * 1.3
                d.ellipse((px_ - r, py_ - r, px_ + r, py_ + r), fill=(255, 214, 90, int(200 - i * 32)))
            if k < 1:
                x, yy = f(e); ball(d, x, yy, 10 - 4 * k)
            if dt < 0.14:      # small contact star on the foul
                rr = 22 + 70 * (dt / 0.14); a = int(230 * (1 - dt / 0.14))
                d.line((bx - rr, by, bx + rr, by), fill=(255, 255, 255, a), width=5)
                d.line((bx, by - rr, bx, by + rr), fill=(255, 255, 255, a), width=5)
        elif oc == "take_b":
            if dt < 0.22:
                k = dt / 0.22; y = by + 44 * ease_out(k); x = bx + 5 * ease_out(k)
                ball(d, x, y, 11)
            if dt < 0.5:
                k = dt / 0.5
                for i, (ox, oy, rr) in enumerate([(-18, -4, 16), (14, -8, 14), (0, -20, 12)]):
                    r = rr * (1 + 1.6 * k); a = int(150 * (1 - k))
                    d.ellipse((bx + ox - r, by + oy - r * 0.55, bx + ox + r, by + oy + r * 0.55), fill=(206, 160, 110, a))
        elif oc == "hit":
            # line-drive single to left field (ball trail on action time; flash/star on real time via hit_impact)
            k = clamp(dt / 0.85); e = ease_out(k)
            cx_, cy_ = 300, 870
            f = lambda q: ((1 - q) ** 2 * bx + 2 * (1 - q) * q * cx_ + q * q * 120,
                           (1 - q) ** 2 * by + 2 * (1 - q) * q * cy_ + q * q * 600)
            for i in range(1, 11):
                q = e - i * 0.022
                if q <= 0: continue
                px_, py_ = f(q); r = 12 - i * 0.8
                d.ellipse((px_ - r, py_ - r, px_ + r, py_ + r), fill=(255, 226, 120, int(220 - i * 18)))
            if k < 1:
                x, yy = f(e); ball(d, x, yy, 11 - 5 * k)
            if 0.78 <= dt < 1.25:
                k2 = (dt - 0.78) / 0.47
                r = 10 + 36 * k2
                d.ellipse((120 - r, 600 - r * 0.6, 120 + r, 600 + r * 0.6), outline=(255, 255, 255, int(170 * (1 - k2))), width=4)

    def scene_final(self, t):
        im = self.bg_final.copy()
        d = ImageDraw.Draw(im, "RGBA")
        k = ease_back(clamp((t - 0.08) / 0.28))
        put(im, radial_glow(520, (80, 220, 130)), 540, 250, alpha=0.30 * clamp((t - 0.08) / 0.3))
        put(im, self.badge("batter_sd_normal", 292, (60, 220, 130), 10), 540, 250, scale=max(0.02, k), alpha=clamp((t - 0.08) / 0.1))
        if t >= 0.28:
            a = clamp((t - 0.28) / 0.25)
            put(im, T_img("한 타석, 모든 결말", 84, "black", WHITE, stroke=8, stroke_fill=DARK, sh=5, pad=14), 540, 468 + (1 - ease_out(a)) * 26, alpha=a)
        px0, py0, px1, py1 = 52, 530, 1028, 1190
        pnl = rrect_img(px1 - px0, py1 - py0, 40, fill=(10, 18, 34, 238), outline=PANEL_LINE, ow=3)
        put(im, pnl, px0, py0, anchor="lt", alpha=clamp((t - 0.42) / 0.25))
        if t >= 0.50:
            for i, (label, pct, col) in enumerate(C.FINAL_ROWS):
                ty = 530 + 34 + i * 124 + 26
                a = clamp((t - 0.50 - i * 0.08) / 0.2)
                put(im, T_img(label, 52, "xb", (240, 244, 252) if col != (255, 210, 66) else YEL, stroke=0, pad=6), 108, ty, anchor="lm", alpha=a)
                put(im, T_img(f"{pct}%", 64, "black", col, stroke=0, pad=6), 980, ty, anchor="rm", alpha=a)
                bx0, bx1 = 108, 972
                by = ty + 52
                d.rounded_rectangle((bx0, by, bx1, by + 26), radius=13, fill=(38, 52, 88, 255))
                g = ease_out((t - 0.62 - i * 0.10) / 0.55)
                if g > 0:
                    wpx = int((bx1 - bx0) * (pct / 28.0) * g // 4 * 4)
                    if wpx > 4:
                        bar = rrect_img(wpx, 26, 13, fill=tuple(col) + (255,))
                        im.paste(bar, (bx0, by), bar)
        if t >= 1.25:
            s = ease_back(clamp((t - 1.25) / 0.24))
            put(im, T_img("안타 확률 약 20%", 100, "black", YEL, stroke=10, stroke_fill=DARK, sh=6, pad=14), 540, 1280,
                scale=max(0.05, s), alpha=clamp((t - 1.25) / 0.08))
        if t >= 1.48:
            a = clamp((t - 1.48) / 0.25)
            put(im, T_img("열 번 중 두 번의 기적", 56, "xb", WHITE, stroke=6, stroke_fill=DARK, sh=4, pad=10), 540, 1396 + (1 - ease_out(a)) * 20, alpha=a)
        if t >= 1.95:
            s = ease_back(clamp((t - 1.95) / 0.26))
            pulse = 1 + 0.018 * math.sin((t - 1.95) * 4.2) if t > 2.25 else 1.0
            sc_ = max(0.05, s) * pulse
            pill = rrect_img(760, 116, 58, fill=YEL + (255,))
            put(im, pill, 540, 1502, scale=sc_)
            put(im, T_img("다음 대결은 누구? 댓글로!", 56, "black", (18, 20, 30), pad=8), 540, 1502, scale=sc_, alpha=clamp((t - 1.95) / 0.08))
        if t >= 2.3:
            a = clamp((t - 2.3) / 0.3)
            put(im, T_img("확률은 추정치 · 실제 결과와 다를 수 있음", 30, "bold", (188, 200, 222), stroke=4, stroke_fill=DARK, pad=8), 540, 1612, alpha=a)
        put(im, self.disc, 540, 1858)
        return im

    # ------------------------------------------------ camera shake / zoom punch
    @staticmethod
    def cam_transform(im, dx, dy, zoom):
        if abs(zoom - 1.0) < 1e-4 and abs(dx) < 0.5 and abs(dy) < 0.5:
            return im
        w2, h2 = int(round(W * zoom)), int(round(H * zoom))
        z = im.resize((w2, h2), Image.BILINEAR)
        cx = (w2 - W) / 2 + dx * zoom; cy = (h2 - H) / 2 + dy * zoom
        cx = clamp(cx, 0, w2 - W); cy = clamp(cy, 0, h2 - H)
        x0, y0 = int(round(cx)), int(round(cy))
        return z.crop((x0, y0, x0 + W, y0 + H))

    # ------------------------------------------------ master frame
    def frame(self, t):
        sc = None
        for s in C.SCENES:
            if t < s["end"]:
                sc = s; break
        if sc is None:
            sc = C.SCENES[-1]
        lt = t - sc["start"]
        if sc["id"] == "vs":
            im = self.scene_vs(lt)
        elif sc["id"] == "p":
            im = self.scene_pitch(sc["pi"], sc, lt)
            # P4 hit: camera shake + punch-in on contact
            if sc["pi"] == 3:
                dtr = lt - sc["t_out"]
                if 0 <= dtr < 0.46:
                    amp = 17.0 * (1 - dtr / 0.46) ** 1.6
                    dx = amp * math.sin(dtr * 92 + 0.8)
                    dy = amp * 0.85 * math.cos(dtr * 76)
                    zoom = 1.0 + 0.040 * (1 - clamp(dtr / 0.55)) ** 1.6
                    im = self.cam_transform(im, dx, dy, zoom)
            elif sc["pi"] == 1:
                # tiny crack jolt on the foul
                dtr = lt - sc["t_out"]
                if 0 <= dtr < 0.16:
                    amp = 5.0 * (1 - dtr / 0.16)
                    im = self.cam_transform(im, amp * math.sin(dtr * 95), amp * 0.7 * math.cos(dtr * 80), 1.0 + 0.012 * (1 - dtr / 0.16))
        else:
            im = self.scene_final(lt)
        a = 1.0
        if t < 0.25: a = clamp(t / 0.25)
        rem = sc["dur"] - lt
        if rem < 0.14 and sc is not C.SCENES[-1]: a = min(a, clamp(rem / 0.14))
        if lt < 0.10 and sc is not C.SCENES[0]: a = min(a, clamp(lt / 0.10))
        if C.TOTAL - t < 0.35: a = min(a, clamp((C.TOTAL - t) / 0.35))
        if a < 0.999:
            im = Image.blend(Image.new("RGB", (W, H), (0, 0, 0)), im, a)
        return im

# ------------------------------------------------------------------ main
def main():
    args = sys.argv[1:]
    R = Renderer()
    if args and args[0] == "--still":
        t = float(args[1]); im = R.frame(t); im.save(args[2], quality=92)
        print("still", args[2], "t=", t); return
    if args and args[0] == "--stills":
        rest = args[1:]
        for i in range(0, len(rest), 2):
            t = float(rest[i]); im = R.frame(t); im.save(rest[i + 1], quality=92); print("still", rest[i + 1], "t=", t, flush=True)
        return
    if args and args[0] == "--render":
        out = args[1]; audio = args[2] if len(args) > 2 else None
        n = int(round(C.TOTAL * FPS)); t0 = time.time()
        if audio:
            ai = ["-i", audio]          # audio is already mastered to -14 LUFS / -1.5 dBTP
        else:
            ai = ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                               "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", *ai, "-t", str(C.TOTAL),
                               "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                               "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                               "-movflags", "+faststart", out], stdin=subprocess.PIPE)
        for i in range(n):
            ff.stdin.write(R.frame(i / FPS).tobytes())
            if i % 150 == 0:
                print(f"  frame {i}/{n}  {time.time()-t0:.1f}s", flush=True)
        ff.stdin.close()
        if ff.wait(): raise SystemExit("ffmpeg failed")
        print(f"done {out} | {n} frames | {time.time()-t0:.1f}s")

if __name__ == "__main__":
    main()
