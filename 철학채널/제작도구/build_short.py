# 철학 쇼츠 편집기: 정지 이미지 6장 + 내레이션 + 자막 + 배경음 -> 1080x1920 MP4
# Higgsfield 샌드박스에서 실행: python3 build_short.py config.json
#
# config.json 예 (릴케 2026-12-20 실제 값):
# {
#   "images": ["s1.png","s2.png","s3.png","s4.png","s5.png","s6.png"],
#   "durations": [5.4,3.04,4.66,4.1,5.0,8.4],           # 장면 길이(초), 합계 = 영상 길이
#   "narration": "narr.mp3",
#   "pauses": [[7.84,0.6],[12.24,0.5],[15.89,0.5],[20.44,0.3],[22.72,0.6]],
#                                                          # (선택) 원본 내레이션의 [자를 시각, 넣을 쉼]. 문장 사이가 급할 때
#   "cues": [[0.0,1.9,["릴케는 말했다."],0],
#            [24.9,30.6,["답이 보이지 않는 지금도,","너는 잘 가고 있다."],1]],
#                                                          # [시작, 끝, [줄들], 노란색 여부] - 시각은 쉼을 넣은 뒤 기준
#   "font": "/home/user/fonts/NanumMyeongjo-Bold.ttf",
#   "out": "out.mp4"
# }
#
# 규칙(철학채널/CLAUDE.md 5절)에 맞춘 고정값:
# - 자막: 나눔명조 68px, 줄마다 가운데 정렬, y=330+줄번호*96, 반투명 검정 박스(boxborderw=14), 핵심 문장 노란색
#   (샌드박스 ffmpeg 5.1에는 text_align이 없어서 줄마다 drawtext를 따로 쓴다)
# - 한 줄은 12~13자 이내 (68px 기준 화면 폭 안에 들어감)
# - 장면은 느린 줌인/줌아웃을 번갈아, 장면 사이 0.5초 크로스페이드
# - 배경음: 잔잔한 앰비언트를 합성해서 작게(0.09), 끝 1초 영상 페이드아웃
# 끝나면 확인: ffprobe로 길이, 프레임 몇 장 뽑아 자막 위치 확인.
import json, os, subprocess, sys

cfg = json.load(open(sys.argv[1], encoding="utf-8"))
D = cfg["durations"]; T = round(sum(D), 2); FPS = 30; X = 0.5
F = cfg.get("font", "/home/user/fonts/NanumMyeongjo-Bold.ttf")
os.makedirs("sub", exist_ok=True)

# 1) 내레이션 (쉼 넣기)
narr = cfg["narration"]
if cfg.get("pauses"):
    cuts = [0] + [c for c, _ in cfg["pauses"]] + [None]
    fc, parts = [], []
    for i in range(len(cuts) - 1):
        end = f":{cuts[i+1]}" if cuts[i+1] is not None else ""
        fc.append(f"[0:a]atrim={cuts[i]}{end},asetpts=PTS-STARTPTS[a{i}]"); parts.append(f"[a{i}]")
        if i < len(cfg["pauses"]):
            fc.append(f"anullsrc=r=24000:cl=mono,atrim=0:{cfg['pauses'][i][1]}[g{i}]"); parts.append(f"[g{i}]")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", narr, "-filter_complex",
                    ";".join(fc) + ";" + "".join(parts) + f"concat=n={len(parts)}:v=0:a=1[o]",
                    "-map", "[o]", "-ar", "44100", "narr_padded.wav"], check=True)
    narr = "narr_padded.wav"

# 2) 배경음 (합성, 비용 없음)
if not os.path.exists("bgm.wav"):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
        "aevalsrc='0.25*sin(2*PI*110*t)*(0.6+0.4*sin(2*PI*0.07*t))+0.2*sin(2*PI*164.81*t)*(0.6+0.4*sin(2*PI*0.05*t+1))"
        "+0.15*sin(2*PI*220*t)*(0.6+0.4*sin(2*PI*0.09*t+2))+0.1*sin(2*PI*277.18*t)*(0.5+0.5*sin(2*PI*0.04*t+3))'"
        f":s=44100:d={T+1}", "-af", "lowpass=f=900,aecho=0.8:0.7:600|1100:0.35|0.25,volume=0.9", "-ac", "2", "bgm.wav"], check=True)

# 3) 영상
args = ["ffmpeg", "-y"]
for p in cfg["images"]: args += ["-i", p]
args += ["-i", narr, "-i", "bgm.wav"]
fc = []
for i, d in enumerate(D):
    L = d + (X if i < len(D) - 1 else 0); n = int(round(L * FPS))
    z = f"1+0.09*on/{n}" if i % 2 == 0 else f"1.09-0.09*on/{n}"
    fc.append(f"[{i}:v]scale=1620:2880,zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s=1080x1920:fps={FPS},setsar=1,format=yuv420p[v{i}]")
prev, acc = "v0", 0
for i in range(1, len(D)):
    acc += D[i-1]
    fc.append(f"[{prev}][v{i}]xfade=transition=fade:duration={X}:offset={acc:.2f}[x{i}]"); prev = f"x{i}"
dt, k = [], 0
for a, b, lines, yellow in cfg["cues"]:
    for j, t in enumerate(lines):
        fn = f"sub/{k}.txt"; open(fn, "w", encoding="utf-8").write(t); k += 1
        col = "#FFD84D" if yellow else "white"
        dt.append(f"drawtext=fontfile={F}:textfile={fn}:fontsize=68:fontcolor={col}:box=1:boxcolor=black@0.45:boxborderw=14"
                  f":x=(w-text_w)/2:y={330+j*96}:enable='between(t,{a},{b})'")
# 끝에 yuv420p로 고정: 빠지면 4:4:4로 인코딩돼 일부 휴대폰·윈도 플레이어에서 재생이 안 된다 (2026-12-20 세네카에서 발견)
fc.append(f"[{prev}]" + ",".join(dt) + f",fade=t=out:st={T-1}:d=1,format=yuv420p[vout]")
ni, nb = len(D), len(D) + 1
fc.append(f"[{ni}:a]apad=whole_dur={T}[n];[{nb}:a]volume=0.09,afade=t=in:d=2,afade=t=out:st={T-2.3}:d=2.3[m];"
          f"[n][m]amix=inputs=2:duration=first:normalize=0,atrim=0:{T}[aout]")
args += ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "medium",
         "-crf", "20", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-t", str(T), "-movflags", "+faststart", cfg["out"]]
subprocess.run(args, check=True)
print("done", cfg["out"], "T", T)
