"""자막 나누기·컷 편집·계획서·시간축·움직임 단위 테스트(그림이나 영상은 만들지 않는다)."""
import re
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from longform_studio import compose, media, motion, plan, qa, sound, subtitles, transcript
from longform_studio.subtitles import clean_text, make_cues, split_sentence


def words(*items, dur=0.3, gap=0.05, t=0.0):
    """'낱말' 또는 (앞쉼, '낱말') 목록 → 단어 타임라인."""
    out = []
    for it in items:
        g, w = it if isinstance(it, tuple) else (gap, it)
        t += g
        out.append({"s": round(t, 3), "e": round(t + dur, 3), "w": w})
        t += dur
    return out


def chunks(s: str) -> list[str]:
    t = s.split()
    return [clean_text(" ".join(t[i:j])) for i, j in split_sentence(t)]


# ───────────────────────── 자막 ─────────────────────────
@pytest.mark.parametrize("sentence", [
    "다우존스는 이번주 2.1% 상승했고 S&P 500은 2.6% 올랐습니다.",
    "두 기업이 하나가 되면 현재 기준으로 시총은 3조 4천억 달러가 됩니다.",
    "엔비디아의 경쟁사를 보면 AI GPU를 직접 만들고 있는 AMD, 맞춤형 AI 칩을 만들고 있는 브로드컴, 자체 칩을 보유하고 있는 구글과 아마존이 있습니다.",
])
def test_chunks_fit_and_keep_units(sentence):
    out = chunks(sentence)
    assert all(len(c) <= 25 for c in out)
    joined = " / ".join(out)
    for bad in ("S&P / 500", "3조 / 4천억", "4천억 / 달러", "보유하고 / 있는", "만들고 / 있는"):
        assert bad not in joined


def test_breaks_after_connective_endings():
    assert chunks("이번주는 매매 버튼을 잘못 누르면 큰일나는 한주였죠.") == ["이번주는 매매 버튼을 잘못 누르면", "큰일나는 한주였죠"]
    assert chunks("보면 이론상 1시간에 24대 8시간에 192대 24시간에 576대가 나오는 속도입니다")[:2] == ["보면 이론상 1시간에 24대", "8시간에 192대"]


def test_line_end_punctuation():
    assert chunks("감사합니다.") == ["감사합니다"]
    assert clean_text("그런데,") == "그런데" and clean_text("영국, 호주") == "영국, 호주"
    assert clean_text("맞다고 생각하시나요?") == "맞다고 생각하시나요?"


def test_fillers_are_dropped_only_when_hesitating():
    hes = words("어", "오늘은", "그", (0.4, "시장이"), "올랐습니다")
    assert make_cues([hes])[0]["text"] == "오늘은 시장이 올랐습니다"
    keep = words("그", "다음에", "시장이", "올랐습니다")
    assert make_cues([keep])[0]["text"] == "그 다음에 시장이 올랐습니다"


def test_cues_are_contiguous_and_lead_the_voice():
    w = words("오늘은", "시장이", "올랐습니다", (0.6, "그런데"), "환율은", "내렸죠")
    a, b = make_cues([w[:3], w[3:]])
    assert (a["text"], b["text"]) == ("오늘은 시장이 올랐습니다", "그런데 환율은 내렸죠")
    assert a["e"] == b["s"]                                                  # 빈틈 없이 이어진다
    assert b["s"] == pytest.approx(w[3]["s"] - 0.11, abs=0.002)              # 말보다 조금 먼저 바뀐다


def test_long_gap_clears_text():
    w = words("오늘은", "시장이", "올랐습니다", (4.0, "그런데"), "환율은", "내렸죠")
    a, b = make_cues([w[:3], w[3:]])
    assert a["e"] == pytest.approx(w[2]["e"] + 0.6, abs=0.002) and b["s"] > a["e"] + 3


def test_no_flash_subtitles():
    fast = words("이거는", "왜", "그러냐면", dur=0.13, gap=0.02)             # 0.45초 만에 지나간 말
    rest = words("로봇", "산업에서", "가장", "중요한", "기술은", dur=0.4, gap=0.02, t=fast[-1]["e"])
    cues = make_cues([fast + rest])
    assert [c["text"] for c in cues] == ["이거는 왜 그러냐면 로봇 산업에서", "가장 중요한 기술은"]


def test_ass_bar_text_and_zones(tmp_path):
    f = tmp_path / "a.ass"
    subtitles.write_ass([{"s": 1.0, "e": 2.5, "text": "테스트 자막"}, {"s": 6.0, "e": 8.0, "text": "위로 간 자막"}], f, 10.0, hidden=[(3.0, 5.0)], raised=[(6.0, 10.0)])
    s = f.read_text(encoding="utf-8")
    bars = re.findall(r"Dialogue: 0,(\S+?),(\S+?),Bar.*?\\pos\((\d+),(\d+)\)", s)
    assert bars == [("0:00:00.00", "0:00:03.00", "279", "950"), ("0:00:05.00", "0:00:06.00", "279", "950"), ("0:00:06.00", "0:00:10.00", "279", "830")]
    assert "{\\pos(960,992)}테스트 자막" in s and "{\\pos(960,872)}위로 간 자막" in s
    assert re.search(r"Style: Bar,[^\n]*&H4[CD]000000", s)                    # 검정 70%
    sub = next(ln for ln in s.splitlines() if ln.startswith("Style: Sub,")).split(",")
    assert sub[16] == "6"                                                    # 검은 테두리


# ───────────────────────── 받아쓰기 ─────────────────────────
def test_sentences_without_punctuation():
    w = words("시장이", "올랐습니다", "환율은", "내렸죠", "왜", "그럴까요")
    assert [len(s) for s in transcript.sentences(w)] == [2, 2, 2]


def test_retakes_found():
    w = words("오늘은", "엔비디아", "실적을", (1.2, "오늘은"), "엔비디아", "실적을", "살펴보겠습니다", "감사합니다")
    r = transcript.retakes(w)
    assert len(r) == 1 and r[0]["s"] == w[0]["s"] and r[0]["e"] == w[3]["s"]
    assert not transcript.retakes(words("다우는", "올랐습니다", "나스닥은", "내렸습니다"))


def test_srt_reader(tmp_path):
    (tmp_path / "a.srt").write_text("1\n00:00:01,000 --> 00:00:03,000\n시장이 올랐습니다\n\n2\n00:00:03,000 --> 00:00:04,000\n<i>환율은</i>\n", encoding="utf-8")
    w = transcript.from_subtitle_file(tmp_path / "a.srt")
    assert [q["w"] for q in w] == ["시장이", "올랐습니다", "환율은"] and w[0]["s"] == 1.0 and w[-1]["e"] == 4.0


# ───────────────────────── 컷 편집 ─────────────────────────
def test_keep_ranges_leaves_reference_pause():
    keep = media.keep_ranges(20.0, [(5.0, 8.0), (12.0, 12.2)])               # 0.2초 쉼은 그대로 둔다
    assert len(keep) == 2 and keep[-1][1] == 20.0
    assert keep[0][1] == pytest.approx(5.06, abs=0.018) and keep[1][0] == pytest.approx(7.90, abs=0.018)
    assert all(abs(v * 30 - round(v * 30)) < 0.01 for r in keep for v in r)  # 프레임 단위
    assert media.map_time(9.0, keep) == pytest.approx(9.0 - (keep[1][0] - keep[0][1]))
    assert media.map_time(6.5, keep) == pytest.approx(keep[0][1])            # 잘린 곳은 이음새로
    assert media.unmap_time(media.map_time(9.0, keep), keep) == pytest.approx(9.0)


def test_keep_ranges_drop():
    keep = media.keep_ranges(10.0, [], drop=[(2.0, 3.5), (9.0, 12.0)])
    assert keep == [(0.0, 2.0), (3.5, 9.0)]


def test_threshold_adapts_to_noise():
    rng = np.random.default_rng(0)
    quiet = np.r_[rng.normal(-70, 2, 300), rng.normal(-22, 4, 700)]
    noisy = np.r_[rng.normal(-45, 2, 300), rng.normal(-18, 4, 700)]
    assert -66 < media.threshold(quiet) < -34 and -42 < media.threshold(noisy) < -28
    assert media.threshold(rng.normal(-25, 2, 1000)) == -99.0                # 음악이 깔린 소리는 자르지 않는다


# ───────────────────────── 계획서 ─────────────────────────
PLAN = """---
source: a.mp4
---
## 시황
::: rings at=00:05 data="다우:+1|S&P500:-2" cues=00:06,7.5
<!-- ::: vbar at=1 -->
## 이슈
::: video at=00:12
"""


def test_plan_parse(tmp_path: Path):
    (tmp_path / "plan.md").write_text(PLAN, encoding="utf-8")
    p = plan.load(tmp_path)
    assert [s["kind"] for s in p["scenes"]] == ["video", "rings", "video"]
    assert p["scenes"][1]["cues"] == [6.0, 7.5] and p["scenes"][1]["params"]["data"] == "다우:+1|S&P500:-2"
    assert p["scenes"][2]["line"] == 8                                       # 오류 메시지의 줄 번호 = 파일의 줄 번호
    assert plan.chapters(p["scenes"]) == [(0.0, "시황"), (12.0, "이슈")]


@pytest.mark.parametrize("bad, err", [("::: nope at=1\n", KeyError), ("::: rings data=1\n", ValueError), ("::: rings at=1 x\n", ValueError),
                                      ("::: rings at=1 data=가:1\n::: rings at=1.1 data=가:1\n", ValueError)])
def test_plan_rejects(tmp_path: Path, bad, err):
    (tmp_path / "plan.md").write_text(bad, encoding="utf-8")
    with pytest.raises(err):
        plan.load(tmp_path)


def test_retime_moves_times_and_drops_removed_comments():
    keep = [(0.0, 10.0), (14.0, 60.0)]
    move, gone = (lambda t: media.map_time(t, keep)), (lambda t: 10.0 <= t < 14.0)
    out = plan.retime("::: rings at=00:20.0 cues=00:11.0,00:21.5\n<!-- [00:12.0] 지운 말 -->\n<!-- [00:30.0] 남은 말 -->", move, gone)
    assert out == "::: rings at=00:16.0 cues=00:17.5\n<!-- [00:26.0] 남은 말 -->"


def test_snap_to_subtitle_start():
    sc = [{"kind": "video", "at": 0.0, "params": {}}, {"kind": "rings", "at": 5.3, "params": {}}, {"kind": "hub", "at": 9.0, "params": {}},
          {"kind": "hub", "at": 20.0, "params": {"snap": "0"}}]
    assert plan.snap(sc, [{"s": v} for v in (0, 5.0, 8.0, 20.2)]) == 1
    assert [s["at"] for s in sc] == [0.0, 5.0, 9.0, 20.0]                    # 가까우면 붙고, 멀거나 snap=0 이면 그대로


# ───────────────────────── 시간축 ─────────────────────────
def test_timeline_insert_pushes_later_things():
    S = lambda kind, at, **p: {"kind": kind, "at": at, "params": p, "cues": []}
    tl = compose.timeline(Path("."), [S("notice", 0), S("video", 0), S("sting", 10), S("rings", 10, data="가:1"), S("rings", 14, data="가:1")], 20.0)
    assert tl.total == round((20 + 1.2 + 3.0) * 30)
    assert tl.start(0) == pytest.approx(1.2) and tl.end(10) == pytest.approx(11.2) and tl.start(10) == pytest.approx(14.2)
    cue = tl.cues([{"s": 9.0, "e": 10.0, "text": "가"}, {"s": 10.0, "e": 12.0, "text": "나"}])
    assert cue[0]["e"] == pytest.approx(11.2) and cue[1]["s"] == pytest.approx(14.2)
    assert tl.zones(lambda s: s.insert) == [(0.0, 1.2), pytest.approx((11.2, 14.2))]


def test_sting_in_the_middle_of_a_scene():
    S = lambda kind, at, **p: {"kind": kind, "at": at, "params": p, "cues": []}
    tl = compose.timeline(Path("."), [S("video", 0), S("sting", 5)], 10.0)
    assert [(s.scene["kind"], s.src0, s.n, s.cont) for s in tl.segs] == [("video", 0, 150, False), ("sting", 150, 90, False), ("video", 150, 150, True)]
    assert tl.segs[2].shot == ("video", {}, 150)                             # 로고 뒤에 원본이 끊긴 자리부터 이어진다


def test_zoom_spec_percent_and_pixels():
    assert compose.zoom_crop("25%,25%,50%,50%", 1920, 1080) == ("crop=960:540:480:270,", 960, 540)
    assert compose.zoom_crop("0,0,1081,961", 1080, 1920) == ("crop=1080:960:0:0,", 1080, 960)      # 화면 밖은 잘라내고 짝수로
    assert compose.zoom_crop(None, 1920, 1080) == ("", 1920, 1080)


# ───────────────────────── 움직임 ─────────────────────────
def slide(n_steps=3, fx="compress"):
    s = motion.Slide(Image.new("RGB", (1920, 1080), "white"))
    s.add(Image.new("RGBA", (400, 90), (0, 0, 0, 255)), 760, 60, "fade")
    for k in range(n_steps):
        s.add(Image.new("RGBA", (200, 100), (200, 0, 0, 255)), 300 + 400 * k, 400, fx, step=k)
    return s


def test_starts_assigns_cues_to_last_steps():
    s = slide(4)
    assert s.starts([100, 200], 400)[2:] == [100, 200]                       # 적은 시각은 뒤쪽 항목에
    a, b = s.starts([100, 200], 400)[:2]
    assert 0 < a < b < 100
    assert s.starts([10, 50, 90, 130, 170], 400) == [10, 50, 90, 130]
    assert max(s.starts([], 12)) < 12                                        # 아주 짧은 장면에서도 넘치지 않는다


@pytest.mark.parametrize("fx", sorted(motion.DUR))
def test_every_effect_ends_exactly_in_place(fx):
    L = motion.Layer(Image.new("RGBA", (300, 200), (10, 20, 30, 255)), 500, 400, fx, motion.DUR[fx], args={"frm": (100, 400)} if fx == "slide" else {})
    for t in (0.05, 0.5, 0.95):
        motion.apply(L, t)
    img, x, y = motion.apply(L, 1.0)
    assert (img.size, x, y) == ((300, 200), 500, 400) and img.getextrema()[3] == (255, 255)


def test_compress_matches_measured_curve():
    L = motion.Layer(Image.new("RGBA", (200, 100), (0, 0, 0, 255)), 860, 500, "compress", 15)
    widths = [motion.apply(L, k / 15)[0].width for k in range(1, 16)]
    assert widths[0] == round(200 + 576 * (14 / 15) ** 2) and widths[-1] == 200 and widths == sorted(widths, reverse=True)


def test_play_frame_count_and_hold():
    s = slide()
    st = s.starts([], 120)
    frames = list(motion.play(s, 120, st))
    assert sum(k for _, k in frames) == 120 and frames[-1][1] > 30
    assert frames[-1][0].getpixel((1200, 450)) == (200, 0, 0)


def test_lower_layer_never_covers_upper_layer():
    s = motion.Slide(None)
    s.add(Image.new("RGBA", (1920, 1080), (0, 0, 0, 128)), 0, 0, "bars", dur=15)      # 어두운 막이 늦게 끝나도
    s.add(Image.new("RGBA", (100, 40), (255, 255, 255, 255)), 1700, 1000, "cut")      # 위의 글자는 밝은 그대로
    last = list(motion.play(s, 60, []))[-1][0]
    assert last.getpixel((1750, 1020)) == (255, 255, 255, 255) and last.getpixel((100, 100)) == (0, 0, 0, 128)


def test_empty_scene_warning():
    S = [{"kind": "bullets", "at": 0.0, "params": {"items": "가:o|나:x"}, "cues": [4.0, 6.0], "line": 3}]
    assert any("제목만" in i["msg"] for i in qa.check_pace(S, 10.0))
    S[0]["cues"] = [6.0]                                                     # 첫 항목은 저절로 바로 나온다
    assert not any("제목만" in i["msg"] for i in qa.check_pace(S, 10.0))


def test_generated_sounds():
    for name, sec in (("chime", 1.5), ("sting", 3.0), ("pop", 0.12), ("tick", 0.09), ("swish", 0.3), ("whoosh", 0.5)):
        x = sound.MAKE[name]()
        assert len(x) == pytest.approx(sec * sound.SR, abs=2) and 0.3 < np.abs(x).max() < 0.95 and abs(x[-1]) < 0.01


def test_help_works_on_korean_windows_console():
    """한글 윈도우에서 출력이 파이프로 넘어가면 기본 인코딩이 cp949라 '—' 같은 글자를 쓰지 못한다."""
    import os
    import subprocess
    import sys
    env = {**os.environ, "PYTHONIOENCODING": "cp949:strict", "PYTHONUTF8": "0"}
    r = subprocess.run([sys.executable, "-m", "longform_studio", "--help"], cwd=Path(__file__).parents[2], env=env, capture_output=True)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert "gallery" in r.stdout.decode("utf-8")


def test_long_cut_list_is_nested_not_chained():
    """새 ffmpeg는 더하기가 100개 넘게 이어진 식을 거부한다. 20분 녹화면 쉼이 400곳을 넘으므로 반씩 묶여 있어야 한다."""
    r = [(i * 10, i * 10 + 4) for i in range(150)]
    q = media.within(r)
    depth, plus, deepest = 0, [0], 0
    for c in q:
        if c == "(":
            depth += 1
            plus[depth:] = [0]
            deepest = max(deepest, depth)
        elif c == ")":
            depth -= 1
        elif c == "+":
            plus[depth] += 1
            assert plus[depth] == 1
    assert q.count("between") == 150 and deepest <= 10
    f = eval(f"lambda n, between: {q}")
    assert [f(n, lambda v, a, b: int(a <= v <= b)) for n in range(1500)] == [int(n % 10 <= 4) for n in range(1500)]
