---
name: english-quiz-short
description: 「3초 영단어」 채널의 7단계 영단어 퀴즈 쇼츠(LV.1~LV.7 한 문제씩, 약 40초)를 단어 선정부터 녹음, 렌더링, 썸네일, 저장, 업로드 문구까지 만든다. 사용자가 영어 채널, 영단어 퀴즈, LV, 레벨 테스트 영상, 영어 쇼츠 업로드 문구를 말하면 사용한다.
---

# 7단계 영단어 퀴즈 쇼츠 만들기

**먼저 `영어채널/CLAUDE.md`를 읽는다** (특히 0절 "기본 구성: 7단계 한 편"). 철학 채널 규칙(Hyunsu, 명화, 평서체)과 섞지 않는다. 시작 전 `git pull`.

## 1. 단어 7개 승인
- LV.1 기초 → LV.7 끝판왕, 단계마다 1개. 기준은 CLAUDE.md 2절(LV.1~5 시험 기준, LV.6 원어민 교양, LV.7 GRE·SAT급).
- `영어채널/used_words.txt`에 있는 단어는 쓰지 않는다.
- 표로 보여준다: 단계 / 단어 / 품사 / 뜻(대표 뜻 1~2개, 짧게). 승인받고 진행.
- 회차 번호: 마지막 `ALL #n` 다음 번호. 2편부터 영상 안에도 표시(`"ep": n`).

## 2. 녹음 (약 1크레딧)
- 영어 단어: Higgsfield `generate_audio`, `model: "seed_audio"`, `voice_type: "preset"`, Maya `b0f766b7-8703-4bd1-b973-f857c36837b6`.
  프롬프트: `w1. w2. w3. w4. w5. w6. w7. That's all for today, great job.` (끝맺음 문장으로 길이 확보 → 마지막 단어 잘림 방지. 빈 줄 넣지 않는다.)
- 한국어 멘트는 **새로 만들지 않는다.** `영어채널/제작도구/sunhi_intro.mp3`, `sunhi_score.mp3`, `sunhi_last.mp3`(Microsoft SunHi)를 재사용.

## 3. 단어 자르기
- 샌드박스에 words.wav를 받아 `silencedetect=n=-40dB:d=0.25`로 경계를 찾는다.
- 붙어 있는 단어는 `공통도구/word_times.py words.wav en`의 시각 사이에서 RMS가 가장 낮은 지점으로 자른다.
- 자른 7조각 + 멘트 3조각을 각각 0.5초 패딩해 whisper로 다시 확인한다(Claude는 소리를 들을 수 없으므로 이게 유일한 확인 수단).

## 4. 렌더링
샌드박스 작업 폴더에 `render_all.py`(저장소 `영어채널/제작도구/`), `fonts/Pretendard-{Black,ExtraBold,Bold,Medium}.otf`(jsdelivr pretendard@1.3.9 static), `words.wav`, `sunhi_*.wav`(mp3를 `-ar 44100 -ac 1` wav로 변환)를 둔다.
```json
{"ep":1,"out":"ALL_01.mp4",
 "words":[["kitchen","명사","부엌"], ...7개],
 "word_seg":[[a,b], ...7개],
 "host_seg":{"last":[19.29,20.6]},
 "intro":["sunhi_intro.wav",0.15,1.60],"score":["sunhi_score.wav",0.15,1.80],"last":["sunhi_last.wav",0.15,1.30]}
```
1. 미리보기: `python3 render_all.py cfg.json --frames 1.5,6.5,20,30,34,38` → 이어 붙여 `image_paths`로 확인.
2. 썸네일: `python3 render_all.py cfg.json --thumb ALL_{nn}_thumb.jpg`
3. 영상: `python3 render_all.py cfg.json` (background, xl) → `ffmpeg -i ALL_nn.mp4 -c:v copy -af loudnorm=I=-14:TP=-1.5 -ar 48000 -c:a aac -b:a 192k ALL_nn_final.mp4`
4. 확인: 길이 약 40.4초, 음량 약 -14 LUFS, 인트로(0~3초)·마지막 문제(약 30.6초)·점수판(약 36.6초) 구간을 잘라 whisper로 멘트 확인.

## 5. 저장과 업로드 문구
- `shorts-deliver` 스킬로 `영어채널/ALL_{nn}_short.mp4`, `_thumb.jpg` 저장.
- `ALL_{nn}_upload.txt`는 CLAUDE.md 0절 양식(제목 `당신의 영어 레벨은? LV.1부터 LV.7까지 3초 영단어 | #n`, 단어 7줄, 태그 고정).
- `used_words.txt`에 `ALL #n (7단계 구성): 단어(LV1), ...` 추가 → commit, push.
- 업로드는 하루 1편, 같은 시간 예약 공개를 권한다.

## 기존 단계별 5문제 영상 (LV1~7 #1)
이미 만든 7편만 하루 한 편씩 올리는 중이다. 새로 만들지 않는다. 업로드 문구를 요청받으면 `영어채널/LV{n}_01_upload.txt`를 그대로 보여준다.
