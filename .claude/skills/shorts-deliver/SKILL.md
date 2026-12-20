---
name: shorts-deliver
description: Higgsfield 샌드박스에서 만든 쇼츠 영상·썸네일·음성 파일을 사용자 컴퓨터의 채널 폴더에 저장하고 다운로드 링크를 준다. 쇼츠 완성 직후, 또는 파일을 내 컴퓨터로 옮겨 달라는 요청에 사용한다.
---

# 완성본을 내 컴퓨터로 옮기기

샌드박스 파일은 사용자 PC에서 바로 보이지 않는다. 아래 순서로 옮긴다. 사용자는 "완성본은 내 컴퓨터에 저장"을 항상 원한다(링크만 주고 끝내면 안 된다).

1. `media_upload`에 파일 이름과 content_type을 넣어 호출한다(여러 개면 `files` 배열). 영상 `video/mp4`, 썸네일 `image/jpeg`, 음성 `audio/mpeg`.
2. 샌드박스에서 PUT한다. **`If-None-Match: *` 헤더를 꼭 넣는다**(서명에 포함돼 있어서 빠지면 실패한다).
   ```bash
   curl -s -o /dev/null -w "%{http_code}\n" -X PUT -H 'Content-Type: video/mp4' -H 'If-None-Match: *' --upload-file out.mp4 '<upload_url>'
   ```
   200이 나와야 한다.
3. `media_confirm` (type: video / image / audio).
4. 사용자 PC에서 내려받는다(Bash):
   ```bash
   curl -sf -o "철학채널/{사상가}_{주제}_short.mp4" "<media_upload가 준 url>"
   ```
   다시 만든 영상은 같은 이름으로 덮어써서 교체한다. 주제가 바뀌었으면 파일 이름도 바꾼다.
5. `ls -la`로 크기를 확인하고, 보고할 때 경로와 다운로드 링크(24시간 유효라고 안내)를 함께 준다.

## 모바일·클라우드 세션일 때
사용자 PC에 쓸 수 없다. 다운로드 링크와 업로드 문구만 주고, 다음 PC 세션에서 4번을 해 달라고 루트 `CLAUDE.md`의 안내대로 남긴다. 업로드 문구 txt와 규칙 변경은 저장소에 commit, push 한다.

## 보고에 넣을 것
- 저장 경로(링크 형식), 영상 길이, 쓴 크레딧과 남은 크레딧(`balance`)
- 제목·설명·태그를 각각 코드 블록으로(바로 붙여 넣을 수 있게)
- 확인한 것과 확인하지 못한 것(Claude는 소리를 들을 수 없다 → 음성은 whisper로만 확인했다고 밝힌다)
