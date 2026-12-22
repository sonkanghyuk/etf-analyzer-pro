"""세로 쇼츠: 계획서 읽기·받아쓰기 고치기·시간축·화면 배치·얼굴 가리기·아주 짧은 한 편."""
import shutil
import subprocess
import wave

import numpy as np
import pytest
from PIL import Image

from longform_studio import shorts, subtitles, vertical
from longform_studio.brand import brand

ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg 없음")
SRT = """1
00:00:00,000 --> 00:00:02,000
최고가가 2억 3천 9백 50만원

2
00:00:02,000 --> 00:00:04,000
이라고 하고요 다음에

3
00:00:10,000 --> 00:00:12,000
배터리는 네 대가 똑같습니다
"""
PLAN = """---
sources:
  main: {srt: a.srt, audio: a.wav}
fix: ["2억 3천 9백 50만원 => 2억 3,950만원"]
---
<!-- 설명 -->
# 1억 더 냈는데 | 배터리가 같다
file: 01_시험
say: 10-12, 0-4
fix: 하고요 다음에 => 하고요 |다음에
title: 올릴 제목
desc: 첫 줄
desc: 둘째 줄
tags: #GV90
pin: 어떠세요?
::: say at=10 lines="배터리|*똑같다*" \\
    cues=10.2,11.0
::: big at=0 value="2억 3,950만원" label="최고가" cues=1.0
"""


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "a.srt").write_text(SRT, encoding="utf-8")
    (tmp_path / "shorts.md").write_text(PLAN, encoding="utf-8")
    rng = np.random.default_rng(1)
    Image.fromarray(rng.integers(0, 255, (600, 1000, 3), np.uint8)).save(tmp_path / "p.jpg")
    return tmp_path


# ───────────────────────── 계획서와 자막 ─────────────────────────
def test_plan_is_read(folder):
    meta, (s,) = shorts.load(folder / "shorts.md")
    assert s.title == ("1억 더 냈는데", "배터리가 같다") and s.name == "01_시험"
    assert s.meta["say"] == [("main", 10.0, 12.0), ("main", 0.0, 4.0)] and s.meta["desc"] == "첫 줄\n둘째 줄"
    assert [q["kind"] for q in s.scenes] == ["say", "big"] and s.scenes[0]["cues"] == [("main", 10.2), ("main", 11.0)]
    assert s.scenes[0]["line"] == 16                 # 오류를 알려 줄 때 쓰는 줄 번호


@pytest.mark.parametrize("bad, msg", [("::: 없는화면 at=0", "없습니다"), ("::: say lines=a", "at= 시각"), ("뭐지: 1", "알 수 없는 줄"), ("::: say at=0 그냥글자", "key=value")])
def test_plan_mistakes_name_the_line(folder, bad, msg):
    p = folder / "shorts.md"
    p.write_text(PLAN + bad + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"19행.*" + msg):
        shorts.load(p)


def test_fix_words_joins_splits_and_keeps_particles():
    ws = [{"s": i * 1.0, "e": i + 1.0, "w": w} for i, w in enumerate(["2억", "3천", "9백", "50만원이라고", "홍치가", "홍치과"])]
    out = shorts.fix_words(ws, shorts.pairs(["2억 3천 9백 50만원 => 2억 3,950만원", "홍치 => 훙치"]))
    assert [w["w"] for w in out] == ["2억", "3,950만원이라고", "훙치가", "훙치과"]
    assert out[0]["s"] == 0 and out[1]["e"] == pytest.approx(4, abs=0.01)
    assert shorts.fix_words([{"s": 0, "e": 1, "w": "GV90"}], shorts.pairs(["GV => 지브이"]))[0]["w"] == "GV90"      # 낱말 속은 건드리지 않는다


def test_money_is_never_split_between_subtitles():
    r = brand()["shorts"]["subtitle_rules"]
    for s in ("그래서 이게 전부 1억 4,550만원 다음에", "차이가 거의 1억 1,280만 원이 나와요 그래서", "대략 2억 4천만 원짜리에 지금"):
        t = s.split()
        rows = [" ".join(t[i:j]) for i, j in subtitles.split_sentence(t, rules={**brand()["subtitle_rules"], **r})]
        assert not any(a.split()[-1].endswith(("억", "만")) and b[0] in "0123456789원" for a, b in zip(rows, rows[1:])), rows


# ───────────────────────── 시간축 ─────────────────────────
def test_reordered_speech_keeps_subtitles_apart(folder):
    job = shorts.prepare(folder)[0]
    txt = [c["text"] for c in job.cues]
    assert not job.voiced and job.unused == []
    assert "배터리" in txt[0] and "2억 3,950만원" in " ".join(txt)
    cut = job.ps[1].out0
    assert not any(c["s"] < cut - 0.3 and c["e"] > cut + 0.3 for c in job.cues)          # 잘라 붙인 자리를 넘는 자막은 없다
    assert any(t.startswith("다음에") for t in txt)                                       # '|다음에' 부터 새 자막
    assert all(len(t) <= brand()["shorts"]["subtitle_rules"]["max_chars"] for t in txt)
    assert job.scenes[0]["f0"] == 0 and sum(q["n"] for q in job.scenes) == job.total


def test_locate_picks_the_piece_that_belongs_to_the_scene():
    P = shorts.Piece
    ps = [P("main", 5, 9, [(0, 4)], 0.0, 4.0), P("main", 1, 5, [(0, 4)], 4.0, 4.0)]
    assert shorts.locate(ps, ("main", 5.0), "x") == 0.0                                  # 조각의 끝(8초)보다 시작(0초)
    assert shorts.locate(ps, ("main", 5.0), "x", 4.0, 8.0) == 8.0                        # 장면 안에 드는 쪽
    with pytest.raises(ValueError, match="말\\(say\\) 밖"):
        shorts.locate(ps, ("main", 20.0), "x")


def test_wrong_order_and_short_length_are_reported(folder):
    p = folder / "shorts.md"
    job = shorts.prepare(folder)[0]
    assert any(i["level"] == "error" and "길이" in i["msg"] for i in shorts.check(job))      # 70초보다 짧다
    p.write_text(PLAN.replace("lines=\"배터리|*똑같다*\"", "photo=p.jpg lines=a").replace("::: say", "::: full"), encoding="utf-8")
    assert any("출처" in i["msg"] for i in shorts.check(shorts.prepare(folder)[0]))
    p.write_text(PLAN.replace("say: 10-12, 0-4", "say: 0-4, 10-12"), encoding="utf-8")
    with pytest.raises(ValueError, match="장면 순서"):
        shorts.prepare(folder)
    p.write_text(PLAN.replace("하고요 다음에 =>", "없는 말 =>"), encoding="utf-8")
    assert any("맞는 말이 없음" in i["msg"] for i in shorts.check(shorts.prepare(folder)[0]))


def test_upload_text_has_everything_to_paste(folder):
    t = shorts.upload_text(shorts.prepare(folder))
    for q in ("[제목]\n올릴 제목", "[표지 문구]\n1억 더 냈는데 / 배터리가 같다", "첫 줄\n둘째 줄", "#GV90", "[고정 댓글]\n어떠세요?"):
        assert q in t


def test_flash_of_a_subtitle_joins_the_one_before():
    ws = lambda t, *q: [{"s": t + i * 0.15, "e": t + (i + 1) * 0.15, "w": w} for i, w in enumerate(q)]
    sents = [ws(0, "좋다고", "하고요", "그러니까", "봐요"), ws(0.6, "디밍")]
    r = {**brand()["shorts"]["subtitle_rules"], "max_chars": 30}
    n = lambda **k: len(subtitles.make_cues(sents, rules={**r, **k}))
    assert n(flash=0) == n() + 1                                                         # 0.15초짜리 자막은 앞 자막에 붙는다


# ───────────────────────── 실제 목소리 ─────────────────────────
def _wav(path, *spans, sec=12, sr=48000):
    t = np.arange(sec * sr) / sr
    x = 0.3 * np.sin(2 * np.pi * 220 * t) * sum((t >= a) & (t < b) for a, b in spans)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())


def test_exact_time_is_marked_with_a_bang():
    (_, a, b), (src, c, _) = shorts._says("187.72!-195.55, reel1@0-2.3")
    assert isinstance(a, shorts.Exact) and a == 187.72 and not isinstance(b, shorts.Exact) and (src, c) == ("reel1", 0.0)


@ffmpeg
def test_cut_in_mid_speech_is_reported_unless_exact(folder):
    _wav(folder / "a.wav", (0, 1.9), (2.05, 3.9), (10, 12))
    p = folder / "shorts.md"

    def run(say):
        p.write_text(PLAN.replace("say: 10-12, 0-4", f"say: 10-12, {say}"), encoding="utf-8")
        j = shorts.prepare(folder)[0]
        return j, [i["msg"] for i in shorts.check(j) if "중간에서 잘림" in i["msg"]]
    assert run("0-4")[1] == []                                                           # 쉼에서 잘렸다
    assert len(run("0-3")[1]) == 1                                                       # 3초는 말하는 중간
    job, msgs = run("0-3!")
    assert msgs == [] and job.ps[1].b == 3.0
    tail = np.abs(job.ps[1].pcm[-200:]).max()
    assert tail < 0.1 < np.abs(job.ps[1].pcm[-4000:]).max()                              # 끝은 0.03초에 걸쳐 줄인다
    assert run("0-3, 3-4")[1] == []                                                      # 바로 이어지는 조각끼리는 끊기지 않는다


@ffmpeg
def test_joined_parts_rest_as_long_as_a_sentence_break(folder):
    _wav(folder / "a.wav", (0, 5), (10, 12))
    T = brand()["trim"]
    rest = (T["keep_after"] + T["keep_before"]) / 1.1
    p = folder / "shorts.md"

    def gap(say):
        p.write_text(PLAN.replace("say: 10-12, 0-4", "say: " + say), encoding="utf-8")
        a, b, *_ = shorts.pieces({"main": shorts.Source(folder, "main", shorts.load(p)[0]["sources"]["main"])}, shorts.load(p)[1][0].meta["say"])
        return b.out0 - a.dur
    assert gap("10.1!-11.5!, 0.5!-3!") == pytest.approx(rest, abs=0.02)                  # 말끼리 딱 붙은 자리는 벌린다
    assert gap("10.1!-11.5!, 11.5!-12") == pytest.approx(0, abs=1e-6)                    # 이어지는 말은 그대로
    _wav(folder / "a.wav", (0.4, 5), (10, 11.4))
    assert gap("10.1!-11.5!, 0.3!-3!") == pytest.approx(0, abs=0.02)                     # 이미 0.1초씩 조용하면 더 벌리지 않는다


def test_subtitles_change_on_the_same_frame_as_the_picture(folder):
    job = shorts.prepare(folder)[0]
    first = lambda t: int(np.ceil(t * 30 - 1e-6))                                        # 자막은 시작 시각이 지난 첫 프레임에 나온다
    assert all(abs(c["s"] * 30 - (first(c["s"]) - 0.4)) < 0.02 for c in job.cues[1:])
    assert all(any(first(c["s"]) == q["f0"] for c in job.cues) for q in job.scenes)


@ffmpeg
def test_skip_removes_a_filler_and_pins_move_the_words(folder):
    _wav(folder / "a.wav", (0, 1.9), (2.2, 2.6), (2.9, 3.9), (10.3, 12))
    p = folder / "shorts.md"
    p.write_text(PLAN, encoding="utf-8")
    full = shorts.prepare(folder)[0]
    p.write_text(PLAN.replace("audio: a.wav}", "audio: a.wav, skip: 2.1-2.7, pins: 3.2 하고요 | 10.9 네}"), encoding="utf-8")
    job = shorts.prepare(folder)[0]
    assert 0.3 < full.ps[1].dur - job.ps[1].dur < 0.8                                    # "음…" 과 그 앞뒤 쉼이 빠졌다
    src = shorts.Source(folder, "main", shorts.load(p)[0]["sources"]["main"])
    at = {w["w"]: w["s"] for w in src.words}
    assert at["하고요"] == pytest.approx(3.2, abs=0.02) and at["네"] == pytest.approx(10.9, abs=0.02) and at["배터리는"] == pytest.approx(10.3, abs=0.03)
    raw = {w["w"]: w["s"] for w in src.raw}
    assert src.heard(raw["네"]) == at["네"]                                               # 계획서의 자막 시각은 들리는 시각으로 옮겨진다
    assert list((folder / "out").glob(".levels_main_*.npy"))                             # 소리 크기는 한 번만 잰다


# ───────────────────────── 화면 ─────────────────────────
LONG = "아주 긴 글이 들어와도 줄어들어야 한다"
SAMPLES = [
    ("hook", dict(photo="p.jpg", top="1억 더 냈는데", main="배터리·모터가/똑같다?", label="GV90", tags="최고가/2억 3,950만원|이 돈이면/아파트", credit="누구, CC0")),
    ("hook", dict(photo="p.jpg", photo2="p.jpg", mid="VS", top=LONG, main="9판 붙여 봤다", label="가|나", tags="2억 3,950만|1억 2,670만")),
    ("hook", dict(photo="p.jpg", photo2="p.jpg", side="1", mid="=", main="둘이 같다", label="가|나", tags="2억 3,950만|1억 2,670만")),
    ("full", dict(photo="p.jpg", label="직접 촬영", lines=LONG + "|*강조*")),
    ("rank", dict(head="가격 줄 세우기", stamp="딱 1억 차이", note="환산 기준", data="니오:12670|" + "|".join(f"차{i}:{9000 + i}" for i in range(5)) + "|GV90:?!", show="1억 2,670만")),
    ("same", dict(heads="1억/3,950만|1억/4,550만|2억/3,950만!", subs="가|나|다", rows="배터리:123.5:kWh|출력:490:kW|충전:22:분", note="주행거리는 다름")),
    ("vs", dict(topic="스피커", icon="speaker", a="GV90:25개", b="ES9:47개", sub_a="뱅앤올룹슨", sub_b="라이라", win="b")),
    ("vs", dict(topic=LONG, a="GV90:소프트웨어/중심 개발", b="ES9:자체 화면", win="=", mark="둘 다 있다", note="기준")),
    ("score", dict(a="GV90", b="ES9", rounds="|".join(f"항목{i}/2억 3,950만/1억 2,670만:{'ab'[i % 2]}" for i in range(9)))),
    ("check", dict(cols="GV90|니오/화웨이", rows="|".join(f"{LONG}:{'xo'[i % 2]},o" for i in range(7)), note="공식 사양 기준")),
    ("screen", dict(a="주행할 때:23.6인치:플레오스 커넥트:현대차", b="정차:24.6인치:webOS:LG", stamp="앱도 따로 돈다")),
    ("road", dict(head="시간표", items="2026년 11월/고속도로|2028년/엔비디아|2028년 하반기/도심|2029년/자체 AI!", stamp="아직은 계획")),
    ("cards", dict(head="필요한 것", items="gear:하나|brain:둘/설명!|cloud:셋|door:넷|seat:다섯", stamp="여섯", note="일곱")),
    ("pic", dict(photo="p.jpg", photo2="p.jpg", label="가|나", cap=LONG + "|둘째 줄", credit="누구, CC0")),
    ("pic", dict(photo="p.jpg", label="가", cap="이것이 *라이다*", ring="30,20,30,24", tags="1개|2개")),
    ("big", dict(icon="car", label="가장 싼 GV90", value="1억 3,950만원", sub="이것도 비싸다", note="기준")),
    ("say", dict(icon="think", lines=LONG + "|*강조*|셋째", note="기준")),
    ("ask", dict(q="성능은 같은데/1억 더 낸다?", a="낸다", b="거의/두 대")),
]


def test_every_scene_kind_has_a_sample():
    assert {k for k, _ in SAMPLES} == set(vertical.REGISTRY)


@pytest.mark.parametrize("k", range(len(SAMPLES)))
def test_layout_stays_clear_of_subtitles_and_buttons(folder, k):
    """글자·그림이 화면 밖이나 자막 바(y 1384)로 나가지 않는다. 오른쪽 아래 버튼 자리(x 1000 밖)도 비운다."""
    kind, p = SAMPLES[k]
    s, live = vertical.build(kind, {**p, "_dir": str(folder), "_title": ("1억 더 냈는데", "배터리·모터가 똑같다")})
    bar = brand()["shorts"]["subtitle_bar"]["y0"]
    for L in s.pre + [q for st in s.steps for q in st]:
        b = L.img.getchannel("A").point(lambda v: 255 if v > 60 else 0).getbbox()
        if not b:
            continue
        x0, y0, x1, y1 = L.x + b[0], L.y + b[1], L.x + b[2], L.y + b[3]
        assert x0 >= 10 and x1 <= 1070 and y0 >= 40 and y1 <= bar, (kind, (x0, y0, x1, y1))
        assert y0 < 700 or x1 <= 1000, (kind, (x0, y0, x1, y1))
    if live:
        assert live.frame(0, 30).size == (1080, 1920) and live.frame(29, 30).size == (1080, 1920)


def test_mosaic_uses_original_coordinates_even_when_cropped(folder):
    im = Image.new("RGB", (1000, 600), "white")
    im.paste("red", (303, 204, 317, 218))
    im.save(folder / "face.png")
    p = {"_dir": str(folder), "photo": "face.png", "crop": "200,100,400,300"}
    red = lambda q: int(((np.asarray(q, int) - (255, 0, 0)) ** 2).sum(-1).min())
    assert red(vertical.photo(p)) == 0                                             # 가리기 전에는 보인다
    q = vertical.photo({**p, "mosaic": "270,170,90,90"})
    assert red(q) > 5000 and q.getpixel((10, 10)) == (255, 255, 255)
    x, y = 270 - 200, 170 - 100
    assert len(q.crop((x, y, x + 90, y + 90)).getcolors(9999)) <= 81                 # 9×9칸으로 뭉갠다


# ───────────────────────── 직접 찍은 영상 ─────────────────────────
RED = (228, 1, 1)


@pytest.fixture
def clip(folder):
    """2초(60장) 영상: 바탕은 한 장마다 4씩 밝아지고, 오른쪽에 빨간 점(얼굴 속 눈 하나 대신)이 있다."""
    raw = bytearray()
    for f in range(60):
        im = Image.new("RGB", (640, 360), (f * 4,) * 3)
        im.paste(RED, (516, 116, 524, 124))
        raw += im.tobytes()
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "640x360", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "4",
                    "-pix_fmt", "yuv420p", str(folder / "c.mp4")], input=bytes(raw), check=True)
    return {"_dir": str(folder), "_title": ("", ""), "clip": "c.mp4", "from": "0.5", "band": "1", "label": "직접 촬영", "lines": "한 줄"}


def _frames(p, n):
    s, live = vertical.build("full", p)
    try:
        return [np.asarray(live.frame(f, n), int) for f in range(n)]
    finally:
        live.close()


@ffmpeg
def test_clip_plays_from_the_given_time_then_holds(clip):
    fr = _frames(clip, 60)
    mid = [f[900:1000, 200:600].mean() for f in fr]                                 # 띠 한가운데(원래 밝기)
    assert abs(mid[0] - 60) < 6 and abs(mid[30] - 180) < 6                          # 0.5초(15번째 장)부터, 한 장에 4씩
    assert mid[44] == mid[59]                                                       # 영상이 끝나면 마지막 화면
    assert (fr[0][1600:1800] == fr[40][1600:1800]).all()                            # 띠 밖은 흐린 배경이라 그대로
    assert fr[0][1600:1800].mean() < mid[0]


@ffmpeg
def test_clip_crop_and_mosaic_hide_the_face(clip):
    red = lambda p: int(((_frames(p, 3)[2] - RED) ** 2).sum(-1).min())
    assert red(clip) < 900                                                          # 가리기 전에는 보인다
    assert red({**clip, "crop": "0,0,480,360"}) > 9000
    assert red({**clip, "mosaic": "80%,18%,20%,30%"}) > 2500


@ffmpeg
def test_clip_shorter_than_the_scene_is_reported(folder, clip):
    big = '::: big at=0 value="2억 3,950만원" label="최고가" cues=1.0'
    p = folder / "shorts.md"
    msgs = lambda q: [i["msg"] for i in shorts.check(shorts.prepare(folder)[0])]
    p.write_text(PLAN.replace(big, '::: full at=0 clip=c.mp4 label="직접 촬영"'), encoding="utf-8")
    assert any("모자라" in m for m in msgs(p)) and not any("출처" in m for m in msgs(p))
    p.write_text(PLAN.replace(big, '::: full at=0 clip=c.mp4 label="매장"'), encoding="utf-8")
    assert any("출처" in m for m in msgs(p))


# ───────────────────────── 아주 짧은 한 편 ─────────────────────────
@ffmpeg
def test_render_a_tiny_short_with_voice(folder):
    _wav(folder / "a.wav", (0, 1.9), (2.05, 3.9), (10, 12))
    job = shorts.prepare(folder)[0]
    assert job.voiced and job.ps[1].a == 0.0                                        # 원본 맨 앞에서 시작하는 말은 깎지 않는다
    out = folder / "out"
    f = shorts.render(job, out, preview=True)
    assert f.name == "01_시험_preview.mp4" and (out / "01_시험.srt").exists() and not list(out.glob("work_*"))
    iss = shorts.check_file(f, job, preview=True)
    assert not [i for i in iss if i["level"] == "error"], iss
    assert abs(job.total / 30 - (6 / 1.1 + 0.5)) < 0.4                              # 1.1배속 + 끝 여백
