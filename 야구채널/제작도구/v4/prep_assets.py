#!/usr/bin/env python3
"""Chroma-key magenta sprites to RGBA, record alignment metadata, build preview sheets."""
import os, sys, json
import numpy as np
from PIL import Image, ImageFilter, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "assets")

PITCHER = ["pitcher_windup", "pitcher_stride", "pitcher_release", "pitcher_follow"]
BATTER = ["batter_stance", "batter_load", "batter_swing", "batter_follow"]


def cut(name_in, name_out, thr_lo=28, thr_hi=95):
    im = Image.open(os.path.join(A, name_in)).convert("RGB")
    W0, H0 = im.size
    c = np.asarray(im).astype(np.float32)
    R, G, B = c[..., 0], c[..., 1], c[..., 2]
    mag = np.minimum(R, B) - G          # pure magenta ~255, white 0, skin <0
    alpha = np.clip(1.0 - (mag - thr_lo) / (thr_hi - thr_lo), 0.0, 1.0)
    # unmix magenta from partially transparent edge pixels
    a3 = alpha[..., None]
    fg = (c - (1 - a3) * np.array([255, 0, 255], dtype=np.float32)) / np.maximum(a3, 0.30)
    fg = np.clip(fg, 0, 255)
    fg = np.where(a3 >= 0.999, c, fg)
    out = np.dstack([fg, alpha * 255]).astype(np.uint8)
    rgba = Image.fromarray(out, "RGBA")
    arr = np.asarray(rgba).copy()
    al = arr[..., 3]
    ys, xs = np.nonzero(al > 40)
    y0, y1, x0, x1 = int(ys.min()), int(ys.max()) + 1, int(xs.min()), int(xs.max()) + 1
    rgba = rgba.crop((x0, y0, x1, y1))
    rgba.save(os.path.join(A, name_out))
    # foot / ground anchor: center-x of the bottom-most opaque rows, bottom row y
    sub = al[y1 - 30:y1]
    fys, fxs = np.nonzero(sub > 120)
    foot_cx = float(x0 + fxs.mean()) if len(fxs) else (x0 + x1) / 2.0
    # head top (for scale reference): top-most opaque row
    meta = dict(file=name_out, src=name_in, src_w=W0, src_h=H0,
                bbox=[x0, y0, x1, y1], w=int(x1 - x0), h=int(y1 - y0),
                foot=[round(foot_cx, 1), float(y1)], top=int(y0))
    print(name_out, rgba.size, "bbox", meta["bbox"], "foot", meta["foot"])
    return rgba, meta


def main():
    meta = {}
    for n in PITCHER + BATTER:
        _, m = cut(n + ".png", "cut_" + n + ".png")
        meta[n] = m
    json.dump(meta, open(os.path.join(A, "cut_meta.json"), "w"), indent=1)

    # QA preview: every cut over stadium-ish dark green, aligned by foot anchor on a baseline
    cols = 4
    cell_w, cell_h = 380, 470
    sheet = Image.new("RGB", (cell_w * cols, cell_h * 2 + 30), (40, 80, 45))
    d = ImageDraw.Draw(sheet)
    for row, grp in enumerate([PITCHER, BATTER]):
        base_y = cell_h * (row + 1) + row * 30 - 24
        d.line((0, base_y, cell_w * cols, base_y), fill=(255, 255, 255), width=2)
        for i, n in enumerate(grp):
            im = Image.open(os.path.join(A, "cut_" + n + ".png")).convert("RGBA")
            sc = 0.36
            im = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.LANCZOS)
            fcx = meta[n]["foot"][0] * sc - meta[n]["bbox"][0] * sc
            x = int(cell_w * i + cell_w / 2 - fcx)
            y = int(base_y - im.height)
            sheet.paste(im, (x, y), im)
            d.text((cell_w * i + 8, row * (cell_h + 30) + 6), n, fill=(255, 255, 255))
    sheet.save(os.path.join(ROOT, "frames", "preview_cut_v2.jpg"), quality=88)
    print("meta keys:", list(meta))


if __name__ == "__main__":
    main()
