// Microsoft 한국어 신경망 음성으로 mp3를 만든다 (크레딧 없음).
// 철학 채널 내레이션 = ko-KR-HyunsuNeural (기본, 조정 없음)
// 숫자 채널(하나부터 열까지) 한국어 멘트 = ko-KR-SunHiNeural, 숫자 = 그 언어 원어민 목소리(일본어 ja-JP-NanamiNeural)
//
// Higgsfield 샌드박스에서 실행:
//   mkdir -p /home/user/tts && cd /home/user/tts
//   export HOME=/home/user npm_config_cache=/home/user/.npmcache
//   [ -d node_modules/msedge-tts ] || (npm init -y >/dev/null && npm install --silent msedge-tts)
//   (이 파일 내용을 korean_tts.mjs로 저장한 뒤)
//   node korean_tts.mjs ko-KR-HyunsuNeural "대본 전체" narr.mp3
//   node korean_tts.mjs ko-KR-SunHiNeural "일본어로 숫자 세기! 같이 따라 해 보세요." intro.mp3
//   node korean_tts.mjs ja-JP-NanamiNeural "いち。 に。 さん。 …" nums.mp3 "+0Hz" "-10%"
//   (선택) 4번째 인자 pitch, 5번째 인자 rate: 예 "-12%" "-12%"
//
// 주의
// - 무료 경로에서 열리는 한국어 목소리는 SunHi(여), InJoon·Hyunsu(남)뿐이다. 나머지는 실패한다.
// - 외국어: ja-JP-NanamiNeural·KeitaNeural은 된다(2026-12-23). es-ES-ElviraNeural은 파일이 안 만들어졌다. 새 언어는 먼저 짧게 테스트한다.
// - toFile은 출력 폴더가 미리 있어야 한다(여기서 임시 폴더를 만든다).
// - Edge "소리 내어 읽기"의 비공식 경로라 언제든 막힐 수 있다. 막히면 Azure Speech(같은 목소리, 정식)로 옮긴다.
import { MsEdgeTTS, OUTPUT_FORMAT } from "msedge-tts";
import fs from "fs";
import path from "path";

const [voice, text, out, pitch, rate] = process.argv.slice(2);
if (!voice || !text || !out) {
  console.error('사용법: node korean_tts.mjs <voice> "<text>" <out.mp3> [pitch] [rate]');
  process.exit(1);
}
const dir = fs.mkdtempSync(path.join(process.cwd(), "tts_"));
const tts = new MsEdgeTTS();
await tts.setMetadata(voice, OUTPUT_FORMAT.AUDIO_24KHZ_96KBITRATE_MONO_MP3);
const opt = {};
if (pitch) opt.pitch = pitch;
if (rate) opt.rate = rate;
const { audioFilePath } = await tts.toFile(dir, text, opt);
fs.copyFileSync(audioFilePath, out);
fs.rmSync(dir, { recursive: true, force: true });
console.log("saved", out);
process.exit(0);
