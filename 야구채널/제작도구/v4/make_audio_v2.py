#!/usr/bin/env python3
"""v2 audio: built-in `speech` caster clips (audio_v2) + punchy baseball SFX + crowd
-> audio_v2/mix.wav (raw) -> two-pass loudnorm (-14 LUFS, TP -1.5 dBTP) -> audio_v2/mix_norm.wav
"""
import os, sys, subprocess, wave, math, json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as C

ROOT = C.ROOT
RAW = os.path.join(ROOT, "audio_v2")
OUT = os.path.join(ROOT, "audio_v2")
SR = 48000
TOTAL = C.TOTAL
N = int(round(TOTAL * SR))
rng = np.random.RandomState(42)


# ------------------------------------------------------------------ wav io
def read_wav(path):
    w = wave.open(path)
    sr = w.getframerate(); ch = w.getnchannels()
    x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1: x = x.reshape(-1, ch)
    else: x = x[:, None]
    return sr, x


def write_wav(path, x, sr=SR):
    x = np.clip(x, -1, 1); w = wave.open(path, "wb")
    w.setnchannels(x.shape[1]); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes((x * 32767).astype(np.int16).tobytes()); w.close()


def fft_band(x, lo, hi, order=4):
    n = len(x); X = np.fft.rfft(x); f = np.fft.rfftfreq(n, 1.0 / SR)
    g = 1.0 / (1.0 + (lo / np.maximum(f, 1.0)) ** order) / (1.0 + (f / hi) ** order)
    return np.fft.irfft(X * g, n)


def t_axis(dur): return np.arange(int(dur * SR)) / SR


def place(buf, sig, t, gain=1.0, pan=0.0):
    i0 = int(round(t * SR))
    if i0 >= len(buf): return
    if i0 < 0:
        sig = sig[-i0:]; i0 = 0
    sig = sig[: max(0, len(buf) - i0)]
    if sig.ndim == 2:
        buf[i0:i0 + len(sig)] += sig * gain
        return
    l = gain * (1 - max(0, pan)); r = gain * (1 + min(0, pan))
    buf[i0:i0 + len(sig), 0] += sig * l; buf[i0:i0 + len(sig), 1] += sig * r


# ------------------------------------------------------------------ sfx
def whoosh(dur=0.5, lo=350, hi=3600):
    t = t_axis(dur); n = len(t)
    x = fft_band(rng.standard_normal(n), lo, hi)
    env = np.sin(np.clip(t / dur, 0, 1) * np.pi) ** 1.6 * (0.5 + 0.5 * np.clip(t / (dur * 0.7), 0, 1))
    return (x * env).astype(np.float32) / (np.abs(x * env).max() + 1e-9)


def swing_whoosh(dur=0.24):
    t = t_axis(dur); n = len(t)
    x = fft_band(rng.standard_normal(n), 700, 5200)
    env = (t / dur) ** 1.2 * np.exp(-((t - dur * 0.55) / (dur * 0.32)) ** 2 * 2.2)
    return (x * env).astype(np.float32) / (np.abs(x * env).max() + 1e-9)


def crack(strength=1.0, dur=0.16):
    t = t_axis(dur); n = len(t)
    hi = fft_band(rng.standard_normal(n), 1100, 9000) * np.exp(-t * 55)
    mid = fft_band(rng.standard_normal(n), 350, 1600) * np.exp(-t * 80) * 0.6
    thump = np.sin(2 * np.pi * (170 * t - 220 * t * t)) * np.exp(-t * 60) * 0.55
    x = hi + mid + thump
    x[: int(0.002 * SR)] += rng.standard_normal(int(0.002 * SR)) * 0.8
    return (strength * x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def big_crack(dur=0.26):
    """P4 money-bat crack: brighter snap + wood body + sub thump."""
    t = t_axis(dur); n = len(t)
    snap = fft_band(rng.standard_normal(n), 1800, 11000) * np.exp(-t * 70)
    body = fft_band(rng.standard_normal(n), 500, 2400) * np.exp(-t * 42) * 0.85
    ring = np.sin(2 * np.pi * 860 * t) * np.exp(-t * 36) * 0.28 + np.sin(2 * np.pi * 1320 * t) * np.exp(-t * 52) * 0.16
    thump = np.sin(2 * np.pi * (200 * t - 260 * t * t)) * np.exp(-t * 48) * 0.85
    x = snap + body + ring + thump
    x[: int(0.003 * SR)] += rng.standard_normal(int(0.003 * SR)) * 1.1
    return (x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def mitt_pop():
    t = t_axis(0.10)
    x = np.sin(2 * np.pi * (190 * t - 500 * t * t)) * np.exp(-t * 46) + fft_band(rng.standard_normal(len(t)), 250, 1400) * np.exp(-t * 75) * 0.5
    return (x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def boom(dur=0.85):
    t = t_axis(dur)
    f = 115 * np.exp(-t * 2.6) + 36
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) * np.exp(-t * 5.2) + fft_band(rng.standard_normal(len(t)), 40, 260) * np.exp(-t * 10) * 0.45
    return (x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def riser(dur=0.55):
    t = t_axis(dur); n = len(t)
    x = fft_band(rng.standard_normal(n), 900, 6500) * (t / dur) ** 2.6
    return (x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def pop_ui(freq=560, dur=0.07):
    t = t_axis(dur)
    x = np.sin(2 * np.pi * freq * t * (1 - 0.6 * t / dur)) * np.exp(-t * 85)
    return (x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def tick(freq=1100, dur=0.045):
    t = t_axis(dur)
    x = np.sin(2 * np.pi * freq * t) * np.exp(-t * 120)
    return (x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def thud_dirt(dur=0.22):
    t = t_axis(dur)
    x = fft_band(rng.standard_normal(len(t)), 70, 520) * np.exp(-t * 26) + np.sin(2 * np.pi * 78 * t) * np.exp(-t * 34) * 0.5
    return (x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def chime(dur=1.1):
    t = t_axis(dur)
    x = (np.sin(2 * np.pi * 880 * t) + 0.6 * np.sin(2 * np.pi * 1318 * t) + 0.3 * np.sin(2 * np.pi * 1760 * t) * np.exp(-t * 6)) * np.exp(-t * 4.2)
    x[: int(0.004 * SR)] = 0
    return (x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def cheer(dur=2.6, seed=3, swell=0.16, decay=1.45, bright=1.0):
    r = np.random.RandomState(seed)
    t = t_axis(dur); n = len(t)
    out = []
    for ch in range(2):
        x = fft_band(r.standard_normal(n), 380, 3200, order=2) + fft_band(r.standard_normal(n), 150, 700, order=2) * 0.5
        if bright > 1.5:
            x = x + fft_band(r.standard_normal(n), 1800, 6500, order=2) * 0.55
        mod = 0.75 + 0.25 * np.sin(2 * np.pi * (1.3 + 0.4 * ch) * t + r.rand() * 6) * np.sin(2 * np.pi * 0.37 * t + r.rand())
        env = np.clip(t / swell, 0, 1) ** 1.4 * np.exp(-t * decay)
        out.append(x * mod * env)
    y = np.stack(out, axis=1)
    return (y / (np.abs(y).max() + 1e-9)).astype(np.float32)


def roar(dur=3.2, seed=5):
    """Huge P4 crowd eruption: fast swell, sustained hold, slow decay + high sparkle."""
    r = np.random.RandomState(seed)
    t = t_axis(dur); n = len(t)
    out = []
    for ch in range(2):
        lo = fft_band(r.standard_normal(n), 180, 900, order=2)
        mid = fft_band(r.standard_normal(n), 600, 2600, order=2)
        hi = fft_band(r.standard_normal(n), 2200, 6000, order=2)
        mod = 0.80 + 0.20 * np.sin(2 * np.pi * (1.1 + 0.5 * ch) * t + r.rand() * 6) * np.sin(2 * np.pi * 0.31 * t + r.rand())
        env = np.clip(t / 0.10, 0, 1) ** 1.2 * np.exp(-np.clip(t - 0.35, 0, None) * 0.95)
        out.append((lo * 0.9 + mid * 1.0 + hi * 0.42) * mod * env)
    y = np.stack(out, axis=1)
    return (y / (np.abs(y).max() + 1e-9)).astype(np.float32)


# ------------------------------------------------------------------ narration prep
def prep_clip(name, report=True):
    max_gap, speed = C.CLIP_FX[name]
    sr, x = read_wav(os.path.join(RAW, name + ".wav"))
    assert sr == SR
    mono = x.mean(axis=1)
    hop = int(sr * 0.01); ns = len(mono) // hop
    rms = np.sqrt((mono[:ns * hop].reshape(ns, hop) ** 2).mean(axis=1) + 1e-12)
    th = 0.012 * rms.max()
    idx = np.nonzero(rms > th)[0]
    a = max(0, idx[0] * hop - int(0.02 * sr)); b = min(len(x), (idx[-1] + 1) * hop + int(0.04 * sr))
    seg = x[a:b].copy()

    # compress internal silence gaps longer than max_gap
    m = seg.mean(axis=1); nsg = len(m) // hop
    r2 = np.sqrt((m[:nsg * hop].reshape(nsg, hop) ** 2).mean(axis=1) + 1e-12)
    silent = r2 < th * 0.55
    cuts = []; i = 0; keep_s = int(max_gap * sr)
    while i < nsg:
        if silent[i]:
            j = i
            while j < nsg and silent[j]: j += 1
            L = (j - i) * hop
            if i > 0 and j < nsg and L > keep_s:
                s0 = i * hop + keep_s // 2
                s1 = j * hop - (keep_s - keep_s // 2)
                cuts.append((s0, s1))
            i = j
        else:
            i += 1
    pieces = []; prev = 0
    for (s0, s1) in cuts:
        pieces.append(seg[prev:s0]); prev = s1
    pieces.append(seg[prev:])
    y = np.concatenate(pieces, axis=0)
    # short edge fades
    fi = int(0.010 * sr); fo = int(0.06 * sr)
    y[:fi] *= np.linspace(0, 1, fi)[:, None]; y[-fo:] *= np.linspace(1, 0, fo)[:, None]
    comp_dur = len(y) / sr
    if abs(speed - 1.0) > 0.005:
        tmp_in = os.path.join(RAW, f"_{name}_comp.wav"); tmp_out = os.path.join(RAW, f"_{name}_fit.wav")
        write_wav(tmp_in, y, sr)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp_in,
                        "-af", f"atempo={speed:.4f},afade=t=out:st={max(0, len(y)/sr/speed - 0.05):.3f}:d=0.05",
                        "-ar", str(sr), "-ac", "2", tmp_out], check=True)
        _, y = read_wav(tmp_out)
    # level: RMS-normalise speech body, cap peak
    mm = y.mean(axis=1)
    body = mm[np.abs(mm) > 0.01]
    r = float(np.sqrt((body ** 2).mean())) if len(body) else 1e-6
    y = y * (0.125 / r)
    pk = float(np.abs(y).max())
    if pk > 0.96: y = y * (0.96 / pk)
    if report:
        print(f"  {name:4s} raw {len(x)/sr:5.2f}s  comp {comp_dur:5.2f}s  speed x{speed:.2f} -> {len(y)/sr:5.2f}s  (peak {np.abs(y).max():.2f})")
    return y.astype(np.float32)


def main():
    clips = {k: prep_clip(k) for k in C.CLIP_FX}

    print("timeline:")
    for sc in C.SCENES:
        for name, off in sc["clips"]:
            t0 = sc["start"] + off; t1 = t0 + len(clips[name]) / SR
            print(f"  {name:4s} @ {t0:6.2f} -> {t1:6.2f}  (scene {sc['start']:.2f}-{sc['end']:.2f})")
            assert t1 <= sc["end"] - 0.04, f"{name} overflows scene {sc['id']} {sc.get('pi','')}: {t1:.2f} > {sc['end']-0.04:.2f}"

    bed = np.zeros((N, 2), np.float32)
    t = np.arange(N) / SR
    # ---- crowd bed (whole video)
    for ch in range(2):
        r = np.random.RandomState(100 + ch)
        b = fft_band(r.standard_normal(N), 110, 1300, order=2)
        b = b / (np.abs(b).max() + 1e-9)
        mod = 0.75 + 0.25 * np.sin(2 * np.pi * 0.09 * t + ch) * np.sin(2 * np.pi * 0.023 * t + 1.7 * ch)
        bed[:, ch] += 0.070 * b * mod
    rum = fft_band(np.random.RandomState(7).standard_normal(N), 45, 160, order=2)
    rum = rum / (np.abs(rum).max() + 1e-9)
    bed[:, 0] += 0.042 * rum; bed[:, 1] += 0.042 * np.roll(rum, 400)

    # ---- narration
    narr = np.zeros((N, 2), np.float32)
    for sc in C.SCENES:
        for name, off in sc["clips"]:
            place(narr, clips[name], sc["start"] + off, 1.0)

    # ---- sfx
    sfx = np.zeros((N, 2), np.float32)
    def S(sig, t_, g=1.0, pan=0.0): place(sfx, sig, t_, g, pan)

    # VS scene
    S(pop_ui(520), 0.08, 0.30)
    S(whoosh(0.35, 250, 2200), 0.22, 0.20, 0.4)
    S(whoosh(0.35, 250, 2200), 0.40, 0.20, -0.4)
    S(riser(0.62), 0.26, 0.28)
    S(boom(0.9), 0.86, 0.80)
    S(crack(0.45, 0.2), 0.86, 0.35)
    S(pop_ui(640), 1.45, 0.30)
    S(pop_ui(760), 1.68, 0.24)
    S(cheer(5.6, seed=11, swell=0.05, decay=0.30), 0.05, 0.15)
    # caster roll-call accents: "사이영상 투수 미시오로스키!" (~2.35) / "한국 1번 타자 이정후" (~4.5)
    S(whoosh(0.30, 500, 3000), 2.30, 0.22, 0.35)
    S(pop_ui(700), 2.36, 0.22)
    S(whoosh(0.30, 500, 3000), 4.42, 0.22, -0.35)
    S(pop_ui(820), 4.48, 0.22)

    # pitch scenes
    for sc in C.SCENES:
        if sc["id"] != "p": continue
        pi = sc["pi"]; ph = C.PITCHES[pi]; st = sc["start"]; To = sc["t_out"]; Tr = sc["t_rel"]; D = sc["dur"]
        # windup: foot scuff on the rubber + soft effort breath
        S(thud_dirt(0.14), st + 0.10, 0.15)
        S(whoosh(0.38, 240, 1500), st + max(0.12, Tr - 0.42), 0.24)
        # stride + push-off: fast swoosh
        S(thud_dirt(0.18), st + Tr - 0.40, 0.34)
        S(whoosh(0.28, 420, 3600), st + Tr - 0.34, 0.46, 0.1)
        # release snap
        S(whoosh(0.40, 500, 4600), st + Tr - 0.05, 0.50)
        if pi in (0, 1, 3):
            S(swing_whoosh(0.24), st + To - 0.24, 0.56, 0.15)      # bat swing whoosh
        if pi == 0:                                                 # whiff -> mitt
            S(swing_whoosh(0.18), st + To - 0.02, 0.40)
            S(mitt_pop(), st + To + 0.10, 0.66)
        elif pi == 1:                                               # foul crack
            S(crack(0.72, 0.18), st + To, 0.74)
            S(boom(0.35), st + To, 0.22)
        elif pi == 2:                                               # curve in the dirt (taken)
            S(thud_dirt(0.24), st + To + 0.02, 0.64)
        elif pi == 3:                                               # hit!
            S(riser(0.40), st + To - 0.42, 0.34)                     # pre-contact riser
            S(big_crack(0.26), st + To, 1.00)
            S(boom(0.75), st + To, 0.72)
            S(roar(3.4, seed=5), st + To + 0.04, 0.82)
            S(thud_dirt(0.2), st + To + 0.95, 0.20)
        # breakdown panel slide + badges
        S(whoosh(0.30, 500, 2600), st + To + 0.24, 0.20)
        S(pop_ui(600), st + To + 0.46, 0.26)
        S(pop_ui(470), st + To + 0.64, 0.18)
        if pi in (0, 1, 3):
            S(tick(1300), st + To + 0.10, 0.16)
        if pi in (0, 1):
            S(thud_dirt(0.12), st + To + (0.16 if pi == 0 else 0.62), 0.10)

    # final scene
    F = C.SCENES[-1]["start"]
    S(pop_ui(560), F + 0.08, 0.28)
    S(whoosh(0.35, 350, 2400), F + 0.42, 0.22)
    for i in range(5):
        S(pop_ui(420 + 40 * i), F + 0.62 + i * 0.10, 0.13)
    S(pop_ui(700), F + 1.25, 0.30)
    S(chime(1.2), F + 1.95, 0.26)
    S(pop_ui(520), F + 1.95, 0.26)
    S(cheer(5.4, seed=21, swell=0.05, decay=0.28), F + 0.10, 0.13)
    S(whoosh(0.3, 500, 2800), F + 3.55, 0.16)
    S(pop_ui(760), F + 3.62, 0.20)

    # ---- mix with ducking (sfx + bed pulled down while caster speaks)
    hop = int(0.04 * SR)
    nm = np.abs(narr.mean(axis=1))
    n_env = np.sqrt((nm[: len(nm) // hop * hop].reshape(-1, hop) ** 2).mean(axis=1) + 1e-12)
    n_env = np.interp(np.arange(N), np.arange(len(n_env)) * hop + hop // 2, n_env)
    sp = np.clip(n_env / 0.045, 0, 1)
    duck_sfx = 1.0 - 0.52 * sp
    duck_bed = 1.0 - 0.45 * sp
    out = narr + sfx * duck_sfx[:, None] + bed * duck_bed[:, None]
    peak = np.abs(out).max()
    print("mix peak before norm:", round(float(peak), 3))
    write_wav(os.path.join(OUT, "mix.wav"), out / peak * 0.96, SR)
    print("wrote audio_v2/mix.wav dur", round(len(out) / SR, 2))

    # ---- two-pass loudnorm to -14 LUFS, TP -1.5 dBTP
    src = os.path.join(OUT, "mix.wav"); dst = os.path.join(OUT, "mix_norm.wav")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", src, "-af",
                        "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    js = r.stderr[r.stderr.rfind("{"): r.stderr.rfind("}") + 1]
    m = json.loads(js)
    print("loudnorm pass1:", {k: m[k] for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")})
    af = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-af", af, "-ar", "48000", "-ac", "2", dst], check=True)
    print("wrote audio_v2/mix_norm.wav")

    # ---- true-peak safety limiter (keeps inter-sample peak <= -1.5 dBTP after AAC)
    fin = os.path.join(OUT, "mix_final.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", dst, "-af",
                    "alimiter=limit=0.735:attack=2:release=60:level=disabled", "-ar", "48000", "-ac", "2", fin], check=True)
    r2 = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", fin, "-af",
                         "loudnorm=I=-14:TP=-1.5:print_format=json", "-f", "null", "-"], capture_output=True, text=True)
    j2 = r2.stderr[r2.stderr.rfind("{"): r2.stderr.rfind("}") + 1]
    m2 = json.loads(j2)
    print("wrote audio_v2/mix_final.wav | I = %s LUFS, TP = %s dBTP, LRA = %s LU" % (m2["input_i"], m2["input_tp"], m2["input_lra"]))


if __name__ == "__main__":
    main()
