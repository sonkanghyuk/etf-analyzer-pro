"""파워스타일 데모 자료를 만든다(전부 이 저장소에서 직접 만든 가상의 자료).

python tools/make_power_demo.py [출력 폴더=samples/power]

만드는 것
  input/talk.mp4, talk.srt   '내가 찍은 영상' 자리에 넣는 가상 촬영본(그림으로 그린 진행자 + 기계 합성 음성)
  broll/*.png, transfer.mp4  자료화면(가계부·구독 목록·달력 그림, 막대가 자라는 짧은 영상)
  assets/mascot.png          리액션 스티커용 직접 그린 임시 캐릭터(내 캐릭터 PNG로 바꿔 쓰세요)
  demo_plan.json             위 자료를 쓰는 파워스타일 계획 파일

대본과 숫자는 가상입니다. 음성은 espeak-ng(있을 때)로 합성하고, 없으면 말소리 대신 낮은 신호음을 넣습니다.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_B = str(ROOT / "fonts" / "NanumGothicBold.ttf")
FONT_X = str(ROOT / "fonts" / "NanumSquareB.ttf")
FPS = 30

# (화면 자막, 읽을 문장, 뒤 쉼(초)) — None은 편집에서 잘라낼 군말
SCRIPT = [
    ("월급은 들어왔는데 통장은 왜 항상 비어 있을까요?", "월급은 들어왔는데, 통장은 왜 항상 비어 있을까요?", 0.30),
    ("범인은 커피값이 아니었습니다.", "범인은 커피값이 아니었습니다.", 0.35),
    (None, "어, 그러니까, 음.", 0.35),
    ("한 달 고정 지출을 전부 적어 봤더니", "한 달 고정 지출을 전부 적어 봤더니", 0.25),
    ("구독료만 여덟 개, 합쳐서 9만 7천 원이 나왔습니다.", "구독료만 여덟 개, 합쳐서 구만 칠천 원이 나왔습니다.", 0.30),
    ("\"이걸 내가 다 쓰고 있었다고?\"", "이걸 내가 다 쓰고 있었다고?", 0.35),
    ("안 쓰는 구독 다섯 개를 끊고 그 돈을 자동이체로 돌렸습니다.", "안 쓰는 구독 다섯 개를 끊고, 그 돈을 자동이체로 돌렸습니다.", 0.30),
    ("그런데 석 달 뒤, 잔고는 그대로였습니다.", "그런데 석 달 뒤, 잔고는 그대로였습니다.", 0.35),
    ("알고 보니 자동이체 날짜가 월급날보다 하루 빨랐던 겁니다.", "알고 보니, 자동이체 날짜가 월급날보다 하루 빨랐던 겁니다.", 0.30),
    ("순서만 바꿨더니 저축이 시작됐습니다.", "순서만 바꿨더니 저축이 시작됐습니다.", 0.40),
    ("돈은 의지가 아니라 순서였네..", "돈은 의지가 아니라, 순서였네.", 0.60),
]


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, capture_output=True)


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


# ---------------------------------------------------------------- 음성

def make_voice(work: Path) -> tuple[Path, list[tuple[float, float, str | None]], bool]:
    """문장마다 소리를 만들고 이어 붙인다. 반환: (wav, [(시작, 끝, 자막 또는 None)], 합성 음성 여부)."""
    tts = shutil.which("espeak-ng")
    parts: list[Path] = []
    cues: list[tuple[float, float, str | None]] = []
    t = 0.40
    inputs: list[str] = ["-f", "lavfi", "-t", "0.40", "-i", "anullsrc=r=48000:cl=mono"]
    n = 1
    for i, (shown, spoken, pause) in enumerate(SCRIPT):
        wav = work / f"line{i}.wav"
        if tts:
            raw = work / f"raw{i}.wav"
            run([tts, "-v", "ko", "-s", "150", "-p", "42", "-a", "170", "-w", str(raw), spoken])
            # 앞뒤 무음 제거 + 48kHz
            run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-af",
                 "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
                 "silenceremove=start_periods=1:start_threshold=-45dB,areverse,aresample=48000", str(wav)])
        else:
            d = max(1.0, len(spoken.replace(" ", "")) * 0.17)
            run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                 f"aevalsrc='(0.25*sin(2*PI*150*t)+0.15*sin(2*PI*300*t)+0.1*sin(2*PI*450*t))*(0.55+0.45*sin(2*PI*4.6*t))':"
                 f"d={d:.2f}:s=48000", str(wav)])
        d = duration(wav)
        cues.append((t, t + d, shown))
        parts.append(wav)
        inputs += ["-i", str(wav), "-f", "lavfi", "-t", f"{pause:.2f}", "-i", "anullsrc=r=48000:cl=mono"]
        n += 2
        t += d + pause
    out = work / "voice.wav"
    graph = "".join(f"[{k}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=mono[s{k}];" for k in range(n))
    graph += "".join(f"[s{k}]" for k in range(n)) + f"concat=n={n}:v=0:a=1[a]"
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", graph, "-map", "[a]", str(out)])
    return out, cues, bool(tts)


# ---------------------------------------------------------------- 그림

def studio_background() -> Image.Image:
    im = Image.new("RGB", (1280, 720), "#22304a")
    d = ImageDraw.Draw(im)
    for y in range(720):                                   # 벽: 위에서 아래로 살짝 어두워짐
        k = y / 720
        d.line([(0, y), (1280, y)], fill=(int(52 - 16 * k), int(70 - 22 * k), int(104 - 30 * k)))
    glow = Image.new("RGB", (1280, 720), (0, 0, 0))
    ImageDraw.Draw(glow).ellipse([820, -160, 1380, 300], fill=(120, 96, 50))
    im = Image.blend(im, Image.composite(glow, im, glow.convert("L").point(lambda v: 255 if v else 0)).filter(
        ImageFilter.GaussianBlur(80)), 0.55)
    d = ImageDraw.Draw(im)
    d.rectangle([70, 150, 400, 164], fill="#6b4a2f")        # 선반
    for i, (c, h) in enumerate([("#d9534f", 92), ("#f0ad4e", 110), ("#5bc0de", 84), ("#5cb85c", 100), ("#e8e8e8", 76), ("#9b6fd1", 104)]):
        d.rectangle([92 + i * 44, 150 - h, 92 + i * 44 + 34, 150], fill=c)
    d.rectangle([985, 120, 1160, 360], fill="#1b263b", outline="#7f8fa6", width=5)   # 액자
    d.polygon([(1005, 330), (1050, 250), (1085, 290), (1120, 200), (1145, 330)], fill="#3e8e7e")
    d.rectangle([0, 610, 1280, 720], fill="#5b4031")        # 책상
    d.rectangle([0, 610, 1280, 622], fill="#7a5a44")
    return im


def presenter() -> Image.Image:
    """직접 그린 진행자(특정 인물이 아닌 단순한 그림)."""
    im = Image.new("RGBA", (560, 640), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([60, 360, 500, 700], radius=120, fill="#1f3a5f", outline="#0c1a2c", width=6)   # 후드 몸통
    d.polygon([(230, 370), (280, 450), (330, 370)], fill="#e9eef5")
    d.rectangle([252, 300, 308, 380], fill="#e8b48e", outline="#0c1a2c", width=4)                      # 목
    d.ellipse([160, 90, 400, 350], fill="#f2c7a0", outline="#0c1a2c", width=6)                         # 얼굴
    d.pieslice([150, 70, 410, 300], 180, 360, fill="#2b2118", outline="#0c1a2c", width=6)              # 머리
    d.ellipse([222, 205, 252, 240], fill="#1b1b1b")
    d.ellipse([308, 205, 338, 240], fill="#1b1b1b")
    d.ellipse([230, 211, 240, 221], fill="#ffffff")
    d.ellipse([316, 211, 326, 221], fill="#ffffff")
    d.arc([240, 245, 320, 305], 20, 160, fill="#7a2e1d", width=7)                                      # 입
    d.rounded_rectangle([262, 560, 298, 640], radius=10, fill="#30343b", outline="#0c1a2c", width=4)   # 마이크
    d.ellipse([240, 500, 320, 580], fill="#4a4f59", outline="#0c1a2c", width=5)
    return im


# 자료화면은 영상 상자와 같은 15:14로 그리고, 자막이 놓이는 아래쪽 30%에는 중요한 내용을 두지 않는다.
BW, BH = 1500, 1400


def ledger() -> Image.Image:
    im = Image.new("RGB", (BW, BH), "#f4efe3")
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, BW, 170], fill="#2f5d50")
    d.text((80, 85), "3월 고정 지출", font=font(FONT_X, 84), fill="#ffffff", anchor="lm")
    rows = [("월세·관리비", "620,000"), ("통신비", "58,000"), ("보험", "112,000"), ("구독 서비스 8개", "97,000")]
    for i, (name, amt) in enumerate(rows):
        y = 220 + i * 130
        d.line([(80, y + 105), (BW - 80, y + 105)], fill="#c9bfa8", width=4)
        hot = i == len(rows) - 1
        d.text((90, y + 50), name, font=font(FONT_B, 66), fill="#c0392b" if hot else "#2c2c2c", anchor="lm")
        d.text((BW - 90, y + 50), amt + "원", font=font(FONT_X, 70), fill="#c0392b" if hot else "#2c2c2c", anchor="rm")
    d.rounded_rectangle([80, 790, BW - 80, 900], radius=24, fill="#e6dcc6")
    d.text((110, 845), "출금 계좌  123-456-789012", font=font(FONT_B, 60), fill="#444444", anchor="lm")
    return im


def subscriptions() -> Image.Image:
    im = Image.new("RGB", (BW, BH), "#15202e")
    d = ImageDraw.Draw(im)
    d.text((BW // 2, 110), "매달 빠져나가는 구독 8개", font=font(FONT_X, 84), fill="#ffffff", anchor="mm")
    tiles = [("영상", "#e74c3c"), ("음악", "#27ae60"), ("클라우드", "#2980b9"), ("뉴스", "#8e44ad"),
             ("게임", "#d35400"), ("쇼핑", "#16a085"), ("운동", "#c0392b"), ("전자책", "#7f8c8d")]
    for i, (name, color) in enumerate(tiles):
        x, y = 90 + (i % 4) * 340, 230 + (i // 4) * 340
        d.rounded_rectangle([x, y, x + 300, y + 300], radius=64, fill=color)
        d.text((x + 150, y + 150), name, font=font(FONT_X, 72 if len(name) < 4 else 58), fill="#ffffff", anchor="mm")
    return im


def calendar() -> Image.Image:
    im = Image.new("RGB", (BW, BH), "#141d2b")
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, BW, 150], fill="#27364d")
    d.text((BW // 2, 75), "자동이체 24일  →  월급 25일", font=font(FONT_X, 76), fill="#ffffff", anchor="mm")
    start = 17                                              # 월급날 주변 3주만 크게 보여 준다
    for r in range(3):
        for c in range(7):
            day = start + r * 7 + c
            x, y = 50 + c * 200, 200 + r * 250
            d.rectangle([x, y, x + 192, y + 240], fill="#1c2738", outline="#3a4a63", width=3)
            if day <= 31:
                d.text((x + 22, y + 48), str(day), font=font(FONT_B, 58), fill="#ff8a80" if c == 0 else "#dfe6f0", anchor="lm")
                for target, label, color in ((24, "출금", "#ff5c4d"), (25, "월급", "#3ddc84")):
                    if day == target:
                        d.ellipse([x + 14, y + 96, x + 178, y + 220], outline=color, width=10)
                        d.text((x + 96, y + 158), label, font=font(FONT_X, 52), fill=color, anchor="mm")
    return im


def mascot() -> Image.Image:
    """리액션 스티커용 임시 캐릭터(직접 그린 곰돌이). 굵은 검은 선 + 단색 — 내 캐릭터로 바꿔 쓰는 자리."""
    S = 2
    im = Image.new("RGBA", (800 * S, 900 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    line, w = "#141414", 12 * S

    def e(box, **kw):
        d.ellipse([v * S for v in box], **kw)

    d.rounded_rectangle([150 * S, 610 * S, 650 * S, 1000 * S], radius=150 * S, fill="#2456c9", outline=line, width=w)   # 옷
    e([130, 60, 300, 230], fill="#c98a4b", outline=line, width=w)       # 귀
    e([500, 60, 670, 230], fill="#c98a4b", outline=line, width=w)
    e([178, 108, 252, 182], fill="#f3c9a0")
    e([548, 108, 622, 182], fill="#f3c9a0")
    e([110, 110, 690, 680], fill="#c98a4b", outline=line, width=w)      # 얼굴
    e([250, 400, 550, 640], fill="#f6dcc0", outline=line, width=w)      # 주둥이
    e([355, 420, 445, 490], fill=line)                                  # 코
    d.arc([330 * S, 470 * S, 470 * S, 590 * S], 20, 160, fill=line, width=w)   # 입
    e([220, 280, 340, 400], fill="#ffffff", outline=line, width=w)      # 눈
    e([460, 280, 580, 400], fill="#ffffff", outline=line, width=w)
    e([262, 318, 322, 378], fill=line)
    e([502, 318, 562, 378], fill=line)
    e([282, 326, 302, 346], fill="#ffffff")
    e([522, 326, 542, 346], fill="#ffffff")
    d.arc([200 * S, 215 * S, 350 * S, 330 * S], 200, 320, fill=line, width=w)  # 눈썹(곤란한 표정)
    d.arc([450 * S, 215 * S, 600 * S, 330 * S], 220, 340, fill=line, width=w)
    d.polygon([(628 * S, 240 * S), (600 * S, 310 * S), (656 * S, 310 * S)], fill="#8fd3ff", outline=line)  # 식은땀
    e([596, 290, 660, 350], fill="#8fd3ff", outline=line, width=8 * S)
    e([470, 600, 610, 740], fill="#c98a4b", outline=line, width=w)      # 턱에 댄 손
    return im.resize((800, 900), Image.LANCZOS)


def growth_video(out: Path, work: Path, seconds: float = 6.0) -> None:
    """막대가 자라는 짧은 자료 영상(자동이체로 저축이 쌓이는 그림)."""
    frames = work / "growth"
    frames.mkdir(exist_ok=True)
    n = int(seconds * FPS)
    for i in range(n):
        k = i / (n - 1)
        im = Image.new("RGB", (1080, 1008), "#101a2b")
        d = ImageDraw.Draw(im)
        d.text((540, 90), "자동이체로 옮긴 돈", font=font(FONT_X, 64), fill="#ffffff", anchor="mm")
        d.line([(110, 640), (970, 640)], fill="#5c6b82", width=5)
        for b in range(6):
            grow = max(0.0, min(1.0, k * 7 - b))
            h = int((90 + b * 70) * (1 - (1 - grow) ** 3))
            x = 140 + b * 140
            d.rounded_rectangle([x, 640 - h, x + 100, 640], radius=14, fill="#2ecc71" if b < 5 else "#ffe14d")
            d.text((x + 50, 684), f"{b + 1}월", font=font(FONT_B, 36), fill="#aab7c9", anchor="mm")
        im.save(frames / f"f{i:04d}.png")
    run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", str(frames / "f%04d.png"), "-c:v", "libx264",
         "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)])


def make_talk(out: Path, work: Path, voice: Path, total: float) -> None:
    bg, who = work / "bg.png", work / "who.png"
    studio_background().save(bg)
    presenter().save(who)
    fontfile = FONT_B.replace("\\", "/").replace(":", "\\:")
    graph = (f"[0:v][1:v]overlay=x=360:y='84+5*sin(2*PI*t/2.6)':shortest=0[v0];"
             f"[v0]drawtext=fontfile='{fontfile}':text='REC %{{pts\\:hms}}':x=292:y=28:fontsize=30:fontcolor=white@0.85,"
             f"drawbox=x=262:y=34:w=18:h=18:color=red@0.9:t=fill,format=yuv420p[v]")
    run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(FPS), "-t", f"{total:.3f}", "-i", str(bg),
         "-loop", "1", "-framerate", str(FPS), "-t", f"{total:.3f}", "-i", str(who), "-i", str(voice),
         "-filter_complex", graph, "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-preset", "medium", "-crf", "24",
         "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", "-t", f"{total:.3f}", "-movflags", "+faststart", str(out)])


def srt_tc(x: float) -> str:
    ms = int(round(x * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def main() -> int:
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg가 필요합니다")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "samples" / "power"
    for sub in ("input", "broll", "assets"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="jss_power_demo_") as tmp:
        work = Path(tmp)
        voice, cues, spoken = make_voice(work)
        total = math.ceil((cues[-1][1] + 0.8) * FPS) / FPS
        make_talk(out / "input" / "talk.mp4", work, voice, total)
        growth_video(out / "broll" / "transfer.mp4", work)
    shown = [(a, b, t) for a, b, t in cues if t]
    (out / "input" / "talk.srt").write_text(
        "\n".join(f"{i}\n{srt_tc(a)} --> {srt_tc(b)}\n{t}\n" for i, (a, b, t) in enumerate(shown, 1)), encoding="utf-8")
    ledger().save(out / "broll" / "ledger.png", optimize=True)
    subscriptions().save(out / "broll" / "subscriptions.png", optimize=True)
    calendar().save(out / "broll" / "calendar.png", optimize=True)
    mascot().save(out / "assets" / "mascot.png", optimize=True)

    filler = next((a, b) for a, b, t in cues if t is None)
    prev_end = max(b for a, b, t in cues if b <= filler[0])
    next_start = min(a for a, b, t in cues if a >= filler[1])
    plan = {
        "_note": "파워스타일 렌더링 데모 — 대본·숫자·그림·음성(기계 합성)은 모두 가상의 자료입니다. 실제 금융 정보가 아닙니다.",
        "project_title": "파워스타일 데모(가상 대본)",
        "source": "input/talk.mp4",
        "subtitles": "input/talk.srt",
        "videos": [{
            "id": "01",
            "slug": "salary-order",
            "title": ["월급날마다 통장이", "텅 비는 진짜 이유"],
            "speed": 1.15,
            "clips": [{"start": 0, "end": round(cues[-1][1] + 0.5, 2), "focus": [0.5, 0.42],
                       "cuts": [[round(prev_end + 0.12, 2), round(next_start - 0.10, 2)]], "punch_in": 1.12}],
            "caption_style": "gothic",
            "caption_rules": [
                {"match": "범인은 커피값이 아니었습니다", "style": "brush", "text": "범인은 커피값이\n아니었습니다.."},
                {"match": "9만 7천 원이 나왔습니다", "style": "label", "text": "9만 7천 원"},
                {"match": "그런데 석 달 뒤, 잔고는 그대로였습니다", "style": "serif", "text": "그런데 석 달 뒤,\n잔고는 그대로였습니다"},
                {"match": "알고 보니 자동이체 날짜가 월급날보다 하루 빨랐던 겁니다", "style": "serif_yellow"},
                {"match": "돈은 의지가 아니라 순서였네", "text": "돈은 의지가 아니라\n순서였네.."},
            ],
            "inserts": [
                {"on": "한 달 고정 지출을", "until": "적어 봤더니", "file": "broll/ledger.png", "zoom": [1.0, 1.08]},
                {"on": "구독료만", "until": "나왔습니다", "file": "broll/subscriptions.png", "zoom": [1.0, 1.06]},
                {"on": "안 쓰는 구독", "until": "돌렸습니다", "file": "broll/transfer.mp4"},
                {"on": "알고 보니", "until": "빨랐던 겁니다", "file": "broll/calendar.png", "zoom": [1.12, 1.0]},
            ],
            "mosaic": [{"insert": 1, "box": [0.26, 0.55, 0.52, 0.11]}],
            "stickers": [{"on": "돈은 의지가 아니라", "to_end": True, "image": "assets/mascot.png", "mode": "bottom"}],
            "sfx_auto": {"insert": "whoosh", "sticker": "pop", "brush": "impact"},
        }],
    }
    (out / "demo_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"만든 곳: {out}  (촬영본 {total:.1f}초, 음성: {'espeak-ng 합성' if spoken else '신호음 대체'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
