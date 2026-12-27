#!/usr/bin/env python3
"""Generate v2 Korean caster narration with the built-in `speech` command (ko-kr-podcaster-9).

Usage: python3 make_narration_v2.py [start_idx end_idx]
Writes audio_v2/<name>.mp3 (from speech) and audio_v2/<name>.wav (48k stereo) and reports durations.
"""
import os, sys, json, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "audio_v2")
WS = os.path.dirname(os.path.dirname(ROOT))          # /workspace
VOICE = "ko-kr-podcaster-9"

CLIPS = [
    ("s0",  "169.8킬로! 사이영상 투수 미시오로스키! 한국 1번 타자 이정후, 과연 받아칠 수 있을까요?"),
    ("p1a", "초구, 162킬로 높은 포심!"),
    ("p1b", "헛스윙! 방망이가 따라가질 못합니다!"),
    ("p2a", "2구, 154킬로 커터!"),
    ("p2b", "걷어냈습니다, 파울! 끈질기게 버팁니다!"),
    ("p3a", "3구, 142킬로 낙차 큰 커브!"),
    ("p3b", "참았어요! 기가 막힌 선구안, 볼!"),
    ("p4a", "운명의 4구! 최고 구속 169.8킬로!"),
    ("p4b", "받아쳤다! 좌전 안타! 이정후가 기적을 씁니다!"),
    ("s5",  "안타 확률 약 20퍼센트. 열 번 중 두 번의 승부! 다음 대결, 댓글로 남겨 주세요!"),
]


def run(a=0, b=None):
    b = b or len(CLIPS)
    res = {}
    for name, text in CLIPS[a:b]:
        mp3 = os.path.join(OUT, name + ".mp3")
        wav = os.path.join(OUT, name + ".wav")
        rel = os.path.relpath(mp3, WS)
        r = subprocess.run(["speech", text, "--voice", VOICE, "--out", rel], cwd=WS,
                           capture_output=True, text=True)
        if r.returncode != 0:
            print("speech failed", name, r.stdout[-400:], r.stderr[-400:]); sys.exit(1)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-ar", "48000", "-ac", "2", wav], check=True)
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav],
                                 capture_output=True, text=True).stdout.strip())
        res[name] = round(d, 3)
        print(f"{name:4s} {d:.3f}s  {text}")
    jp = os.path.join(OUT, "clips_v2.json")
    old = json.load(open(jp)) if os.path.exists(jp) else {}
    old.update(res)
    json.dump(old, open(jp, "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    a = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    b = int(sys.argv[2]) if len(sys.argv) > 2 else None
    run(a, b)
