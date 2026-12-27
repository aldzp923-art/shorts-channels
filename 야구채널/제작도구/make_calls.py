"""심판 콜 7개를 이정후 영상과 같은 캐스터 목소리(ko-kr-podcaster-9)로 만든다. 피클 환경의 speech 명령이 필요하다.
python3 make_calls.py            전부   |   python3 make_calls.py foul strike   일부만 다시
결과: 야구채널/콜/{play,strike,ball,foul,out,safe,homerun}.mp3 (저장소에 올려도 되는 파일)"""
import os,sys,subprocess,shutil
OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","콜"); VOICE="ko-kr-podcaster-9"; SPEED=1.05      # 이정후 영상의 짧은 외침과 같은 빠르기
CALLS=dict(play="플레이볼!",strike="스트라이크!",ball="볼!",foul="파울!",out="아웃!",safe="세이프!",homerun="홈런!")
def trim(src,dst):                         # 앞뒤 빈 소리만 자르고 음색은 건드리지 않는다
    cut="silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.02"; subprocess.run(["ffmpeg","-y","-loglevel","error","-i",src,"-af",f"{cut},areverse,{cut},afade=t=in:d=0.03,areverse,atempo={SPEED}","-ar","44100","-ac","1","-b:a","192k",dst],check=True)
    return float(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",dst],capture_output=True,text=True,check=True).stdout)
if __name__=="__main__":
    if not shutil.which("speech"): sys.exit("speech 명령이 없다. 이 목소리는 피클 환경에서만 만들 수 있다.")
    os.makedirs(OUT,exist_ok=True); os.chdir(OUT)
    for k in sys.argv[1:] or CALLS:
        subprocess.run(["speech",CALLS[k],"--voice",VOICE,"--out","_raw.mp3"],check=True); d=trim("_raw.mp3",k+".mp3"); os.remove("_raw.mp3"); print(k,CALLS[k],f"{d:.2f}초","" if .2<d<1.6 else "<- 길이가 이상하다. 들어 보고 다시 만든다")
