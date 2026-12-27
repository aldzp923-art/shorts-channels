---
name: counting-short
description: 「하나부터 열까지」 채널의 외국어 숫자 세기 쇼츠(한 언어로 1부터 10까지, 약 28초, 시리즈 "전 세계 숫자 도장깨기")를 언어 선정부터 표기 확인, 녹음, 렌더링, 썸네일, 전달, 업로드 문구까지 만든다. 사용자가 숫자 채널, 하나부터 열까지, 외국어 숫자, 도장깨기, 다음 나라 영상을 말하면 사용한다.
---

# 외국어 숫자 세기 쇼츠 만들기

**먼저 `숫자채널/CLAUDE.md`를 끝(사용자 피드백 기록)까지 읽는다.** 철학 채널 규칙과 섞지 않는다. 시작 전 `git pull`. 3초 영단어는 폐지됐다(만들지 않는다).

## 1. 언어와 표기 승인
- `숫자채널/used_languages.txt`에 없는 언어를 고른다. 사용자가 댓글에서 나온 나라를 알려 주면 그걸 우선한다.
- 표로 보여준다: 숫자 / 현지 글자 / 현지 발음 표기 / 한글 발음 / 로마자 / 다른 읽기. 자료 2곳 이상으로 확인하고 출처를 적는다.
- 회차 #n = used_languages.txt의 마지막 번호 + 1. 예상 크레딧(기본 0)도 함께 보여주고 승인받는다.

## 2. 녹음 (무료)
- Higgsfield 샌드박스에 `공통도구/korean_tts.mjs`를 두고 그 첫머리 설명대로 msedge-tts를 설치한다.
- 원어민 목소리를 짧게 먼저 테스트한다(파일이 안 생기면 그 목소리는 무료 경로에서 안 열린 것 → 다른 목소리 또는 비용을 물은 뒤 Higgsfield TTS).
- 숫자: `node korean_tts.mjs {목소리} "1。 2。 … 10。 {짧은 마무리 문장}" nums.mp3 "+0Hz" "-10%"` → 44.1kHz 모노 wav.
- 한국어 멘트: 내장 `speech --voice ko-kr-assistant-3`(밝은 여성 톤, 2026-12-26 확정)로 인트로 `"{언어}로 숫자 세기! 같이 따라 해 보세요!"`, 끝 `"다음은 어느 나라 말일까요? 댓글로 알려주세요!"` → `segments.py`로 각 첫 문장 구간을 설정에 넣는다. 끝 멘트는 첫 문장만 따로 녹음하면 whisper 인식이 더 안정적이다. (`speech` 일시 실패 시에만 `edge-tts ko-KR-SunHiNeural` 폴백)
- `silencedetect=n=-40dB:d=0.15`로 숫자 10조각 시간을 찾아 앞뒤 0.07~0.15초 여유를 두고 `num_seg`에 넣는다. 조각을 이어 faster-whisper(그 언어)로 10개가 순서대로 들리는지 확인한다. Claude는 소리를 못 들으니 whisper가 유일한 확인 수단이다.

## 3. 캐릭터와 렌더링
- `fig_1.png`~`fig_10.png`가 없으면 `숫자채널/제작도구/make_figs.py`로 만든다(원본 job은 CLAUDE.md 6절). `profile2.png`(프로필 지구본)도 작업 폴더에 둔다.
- 글꼴: `fonts/Pretendard-{Black,ExtraBold,Bold,Medium}.otf`(jsdelivr pretendard@1.3.9 static), 현지 글자용 Noto 글꼴(일본어 `fonts/NotoSansJP.ttf` = google/fonts ofl/notosansjp 가변 글꼴). **새 언어면 렌더러의 `JP()` 글꼴과 `flag()` 국기를 그 언어·나라에 맞게 바꾼다.** 한글이 없는 글꼴로 한글을 쓰지 않는다(네모로 깨진다).
- 설정: `숫자채널/제작도구/cfg_ja_01.json`을 복사해 `ep`, `out`, `lang`, `accent`, `nums`, `num_seg`, 멘트 구간을 바꾼다. 인트로 길이 실험 중이면 `t_intro`·`intro_at`도 넣는다(CLAUDE.md 2절, 없으면 2.5초·0.55초).
- 미리보기: `python3 render_count.py cfg.json --frames 1.6,3.2,9.9,26.5` → 이어 붙여 `image_paths`로 확인.
- 썸네일: `python3 render_count.py cfg.json --thumb {코드}_{nn}_thumb.jpg`
- 영상: `python3 render_count.py cfg.json`(background, xl) → `ffmpeg -i in.mp4 -c:v copy -af loudnorm=I=-14:TP=-1.5 -ar 48000 -c:a aac -b:a 192k {코드}_{nn}_final.mp4`
- 확인: 길이 약 27.5초, 약 -14 LUFS, 숫자 구간(2.4~24.6초) whisper, 인트로·끝 멘트 whisper.

## 4. 전달 (아이폰 바로 저장)
- `media_upload` → 샌드박스에서 `curl -X PUT -H 'Content-Type: …' -H 'If-None-Match: *' -H 'Content-Disposition: attachment; filename="…"' --upload-file …` → 200 확인 → `curl -sI`로 `content-disposition: attachment`와 크기 확인 → `media_confirm` → 링크 전달(24시간 유효라고 안내).
- PC 세션이면 `shorts-deliver` 스킬로 `숫자채널/`에도 저장한다.

## 5. 업로드 문구와 기록
- CLAUDE.md 4절 양식으로 `숫자채널/{코드}_{nn}_upload.txt`를 만든다(#6부터 새 제목 `{언어} 숫자 1부터 10까지 …`, 설명 첫 줄에 `{언어} 숫자`). **제목과 설명은 따로따로** 코드 블록으로 보낸다.
- `used_languages.txt`에 `#n 언어 (국기, 목소리, 날짜)` 한 줄을 추가하고 commit, push.
- 업로드는 사용자가 직접 한다. 하루 1편, 같은 시간 예약 공개를 권한다.
