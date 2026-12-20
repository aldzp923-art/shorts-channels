# 쇼츠 채널 2개: 규칙과 제작 도구

| 채널 | 규칙 | 작업 절차(스킬) |
|---|---|---|
| 손해 없는 철학 (사상가 명언 위로 쇼츠) | `철학채널/CLAUDE.md` | `.claude/skills/philosophy-short/` |
| 3초 영단어 (LV.1~7 영단어 퀴즈) | `영어채널/CLAUDE.md` | `.claude/skills/english-quiz-short/` |
| 공통: 완성본 내 컴퓨터로 저장 | 루트 `CLAUDE.md` | `.claude/skills/shorts-deliver/` |

- 별도 사업: `크몽_B2B/` — 크몽 B2B 숏폼 월 관리 대행(에이아이릴스랩, #956544) 규칙·프롬프트·고객사 템플릿. 개인 채널 2개와 규칙을 섞지 않는다.

## 새 세션(PC·모바일)에서 시작할 때
1. `git pull`
2. 루트 `CLAUDE.md` → 해당 채널 `CLAUDE.md`(끝의 "사용자 피드백 기록"까지) → 해당 스킬 순서로 읽는다.
3. 대본/단어는 생성 전에 반드시 승인받는다. 비용이 늘면 먼저 묻는다.
4. 규칙을 고쳤으면 바로 commit + push.

## 폴더
- `공통도구/` korean_tts.mjs(Microsoft 한국어 목소리), word_times.py(단어 시각)
- `철학채널/제작도구/` build_short.py(이미지 6장 + 내레이션 + 자막 편집)
- `영어채널/제작도구/` render_all.py(7단계 렌더러), 재사용 SunHi 멘트 mp3
- `크몽_B2B/` 크몽 B2B 대행 규칙(`CLAUDE.md`), `고객사_템플릿/`(신규 고객사 복사용)

영상·이미지·wav는 저장소에 올리지 않는다. 각 컴퓨터의 채널 폴더에만 둔다.
