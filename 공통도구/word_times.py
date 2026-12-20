# 음성 파일의 단어별 시각을 출력한다 (자막 타이밍, 단어 자르기, 발음 확인용).
# Higgsfield 샌드박스에서: python3 word_times.py narr.mp3 ko
#   언어: ko(한국어) / en(영어). 모델은 medium (small보다 한국어 인식이 정확).
# 사용 예
#   - 철학 내레이션: 문장 끝 시각으로 자막 구간과 장면 경계를 정한다.
#   - 잘라낸 조각을 다시 넣어 "무슨 말로 들리는지" 확인한다(Claude는 소리를 직접 들을 수 없다).
#   - 참고: "맞혔나요"는 발음대로 "마쳤나요"로 인식되는 게 정상이다.
import sys
from faster_whisper import WhisperModel

path = sys.argv[1]
lang = sys.argv[2] if len(sys.argv) > 2 else "ko"
m = WhisperModel("medium", device="cpu", compute_type="int8")
segs, _ = m.transcribe(path, language=lang, word_timestamps=True)
for s in segs:
    for w in s.words:
        print(f"{w.start:.2f}-{w.end:.2f} {w.word}")
