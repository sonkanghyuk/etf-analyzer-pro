"""파워스타일 경로(app/power.py, app/refscan.py) 검증. 기존 쇼츠·릴스 테스트와 독립."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent


def _canvas(layer: Image.Image) -> Image.Image:
    bg = Image.new("RGB", (1080, 1920), (0, 0, 0))
    bg.paste(layer, (0, 0), layer)
    return bg


def test_title_fits_reference_geometry():
    """제목은 줄마다 폭 945px에 맞추되 글자 높이 114px을 넘지 않고, 줄 중심은 y264 / y386."""
    from app import power, refscan

    t = power.draw_title(["중국 전기차 시승하다", "피아노 고수"])
    long_line, short_line = t["boxes"]
    assert 930 <= long_line["w"] <= 948 and long_line["h"] <= 114          # 긴 줄: 폭에 맞춤
    assert short_line["w"] < 700 and 108 <= short_line["h"] <= 116          # 짧은 줄: 높이 한도에서 멈춤
    canvas = _canvas(t["image"])
    ImageDraw.Draw(canvas).rectangle([0, 468, 1079, 1475], fill=(90, 120, 150))
    lay = refscan.measure_layout(canvas)
    assert [ln["color"] for ln in lay["title_lines"]] == ["흰색", "노랑"]
    assert abs(lay["title_lines"][0]["cy"] - 264) <= 2 and abs(lay["title_lines"][1]["cy"] - 386) <= 2
    assert (lay["box"]["top"], lay["box"]["bottom"]) == (468, 1476)
    assert refscan.compare_layout(lay) == []
    with pytest.raises(power.PowerPlanError):
        power.draw_title(["한 줄", "두 줄", "세 줄"])


def test_caption_styles_render_inside_box():
    from app import power

    one = power.render_caption("그대로 악보에 옮겨 적어", "gothic")
    assert one["lines"] == ["그대로 악보에 옮겨 적어"]
    cy = one["ink_box"]["y"] + one["ink_box"]["h"] / 2
    assert abs(cy - 1292) <= 8 and abs(one["ink_box"]["x"] + one["ink_box"]["w"] / 2 - 540) <= 4
    assert 760 <= one["ink_box"]["w"] <= 800                                # 레퍼런스 실측 779px
    two = power.render_caption("그럼에도 불구하고\n1만 명 넘게", "serif")
    assert len(two["lines"]) == 2 and two["ink_box"]["h"] > 150
    for style in power.CAPTION_STYLES:
        m = power.render_caption("돈은 의지가 아니라 순서였네..", style)
        assert len(m["lines"]) <= 2 and m["ink_box"]["w"] <= 880 + 12
        assert m["ink_box"]["y"] + m["ink_box"]["h"] <= 1476, style
        with Image.open(power.overlay_path(m["key"])) as im:
            assert im.size == (1080, m["h"]) and im.mode == "RGBA"
    # 손글씨 글꼴(Jua)에 없는 글자는 대체 글꼴로 그리고 알려 준다
    miss = power.render_caption("벌써 뷁 시작됐구나…", "hand")
    assert any("글꼴에 없어" in w for w in miss["warnings"])
    with pytest.raises(power.PowerPlanError):
        power.render_caption("없는 스타일", "neon")


def test_chunking_keeps_phrases_together():
    from app import power

    def chunks(text):
        return [c for c, _ in power.chunk_text(text, 13)]

    assert chunks("월급은 들어왔는데 통장은 왜 항상 비어 있을까요?") == ["월급은 들어왔는데", "통장은 왜 항상", "비어 있을까요?"]
    # 쉼표 뒤에서 끊고, 숫자와 단위(7천 / 원)는 떼지 않는다
    assert chunks("구독료만 여덟 개, 합쳐서 9만 7천 원이 나왔습니다.") == ["구독료만 여덟 개,", "합쳐서 9만 7천 원이", "나왔습니다"]
    # 한 글자 낱말 뒤('그 / 돈을')에서는 끊지 않는다
    assert chunks("안 쓰는 구독 다섯 개를 끊고 그 돈을 자동이체로 돌렸습니다.") == ["안 쓰는 구독 다섯 개를 끊고", "그 돈을 자동이체로 돌렸습니다"]
    # 문장 끝과 따옴표 경계는 반드시 끊고, 따옴표 안은 손글씨 대상으로 표시
    got = power.chunk_text('범인은 커피값이 아니었습니다. "이걸 내가 다 쓰고 있었다고?"', 13)
    assert got == [("범인은 커피값이 아니었습니다", False), ('"이걸 내가 다 쓰고 있었다고?"', True)]
    # 숫자 표기(0.25%p, 4.6%)는 쪼개지 않고, '네.' 같은 짧은 조각은 이웃에 붙인다
    assert chunks("기준금리를 0.25%p 내렸지만 10년물 금리는 4.6%까지 올랐습니다") == [
        "기준금리를 0.25%p", "내렸지만 10년물 금리는", "4.6%까지 올랐습니다"]
    assert chunks("네. 맞습니다. 그럼에도 불구하고 1만 명 넘게 올랐습니다") == ["네. 맞습니다", "그럼에도 불구하고", "1만 명 넘게 올랐습니다"]
    # 어떤 문장이든 글자를 잃지 않고(끝 마침표만 뺌), 덩어리는 13자(공백·문장부호 제외) 이하
    for text in ("연금저축 세액공제는 연 600만 원까지 받을 수 있고 IRP를 합치면 900만 원입니다.",
                 "그래서 저는 매달 25일에 자동이체부터 걸어 둡니다"):
        cs = chunks(text)
        strip = lambda t: "".join(ch for ch in t if ch not in " .,")
        assert "".join(strip(c) for c in cs) == strip(text)
        assert all(len(strip(c)) <= 13 for c in cs), cs


def test_timeline_speed_cuts_and_caption_mapping():
    from app import power

    tl = power.build_timeline([{"start": 0, "end": 10, "cuts": [[4, 5]], "zoom": [1.0, 1.09], "punch_in": 1.1}], 20_000, 1.25)
    assert [(p.src_start, round(p.dur)) for p in tl.pieces] == [(0, 4000), (5000, 5000)]
    assert tl.edited_ms == pytest.approx(9000) and tl.out_ms == pytest.approx(7200)
    assert tl.pieces[0].zoom == pytest.approx((1.0, 1.04)) and tl.pieces[1].zoom == pytest.approx((1.04 * 1.1, 1.09 * 1.1))
    cues = [{"start_ms": 500, "end_ms": 3500, "text": '범인은 커피값이 아니었습니다. "이걸 내가 다 쓰고 있었다고?"'},
            {"start_ms": 4200, "end_ms": 4800, "text": "어 그러니까"},                # 잘라낸 구간 → 자막에서도 빠짐
            {"start_ms": 5200, "end_ms": 9000, "text": "구독료만 여덟 개, 합쳐서 9만 7천 원이 나왔습니다."}]
    caps, ledger, warns = power.map_captions(cues, tl)
    assert [c["text"] for c in caps] == ["범인은 커피값이 아니었습니다", '"이걸 내가 다 쓰고 있었다고?"',
                                         "구독료만 여덟 개,", "합쳐서 9만 7천 원이", "나왔습니다"]
    assert len(ledger) == 2 and warns == []
    assert [c["quoted"] for c in caps] == [False, True, False, False, False]
    # 원본 0.5초 → 출력 0.4초(1.25배속). 잘라낸 1초만큼 당겨져 원본 9초는 출력 6.4초
    assert caps[0]["start"] == pytest.approx(400) and caps[1]["end"] == pytest.approx(2800)
    assert caps[2]["start"] == pytest.approx(3360) and caps[-1]["end"] == pytest.approx((9000 - 1000) / 1.25)
    assert all(a["end"] <= b["start"] + 1e-6 for a, b in zip(caps, caps[1:]))
    # 자막 문구로 시간 잡기(여러 덩어리에 걸쳐도 됨)
    s, e = power.find_span(caps, "커피값이 아니었")
    assert s == pytest.approx(400) and e == pytest.approx(caps[0]["end"])
    s, e = power.find_span(caps, "아니었습니다 이걸 내가")                       # 두 덩어리에 걸친 문구
    assert s == pytest.approx(400) and e == pytest.approx(2800)
    w0, w1 = power.resolve_window({"on": "구독료만", "until": "나왔습니다"}, caps, tl.out_ms, "자료화면 1")
    assert w0 == pytest.approx(3360, abs=17) and w1 == pytest.approx(6400, abs=17)
    assert (w0 * 30 / 1000) == pytest.approx(round(w0 * 30 / 1000))            # 프레임 격자
    w0b, w1b = power.resolve_window({"on": "구독료만", "offset": 0.5, "duration": 1.0}, caps, tl.out_ms, "자료화면 1")
    assert w0b == pytest.approx(3860, abs=17) and w1b - w0b == pytest.approx(1000, abs=1)
    assert power.resolve_window({"start": 1, "end": 99}, caps, tl.out_ms, "모자이크 1") == (pytest.approx(1000), pytest.approx(7200))
    assert power.resolve_window({"on": "이걸 내가", "to_end": True}, caps, tl.out_ms, "스티커")[1] == pytest.approx(tl.out_ms)
    with pytest.raises(power.PowerPlanError):
        power.resolve_window({"on": "없는 문구"}, caps, tl.out_ms, "자료화면 2")
    # 스타일: 규칙(여러 덩어리 → 한 자막으로 합침) > 스티커 장면 > 따옴표 > 기본
    rules = [{"match": "범인은 커피값이 아니었습니다", "style": "brush", "text": "범인은 커피값이\n아니었습니다.."},
             {"match": "9만 7천 원이 나왔습니다", "style": "label", "text": "9만 7천 원"}, {"match": "없는 말", "style": "serif"}]
    unused = power.assign_styles(caps, "gothic", rules, [(w0, w1)], power.CAPTION_STYLES)
    assert len(unused) == 1 and "없는 말" in unused[0]
    assert [(c["text"], c["style"]) for c in caps] == [
        ("범인은 커피값이\n아니었습니다..", "brush"), ('"이걸 내가 다 쓰고 있었다고?"', "hand"),
        ("구독료만 여덟 개,", "hand"), ("9만 7천 원", "label")]
    with pytest.raises(power.PowerPlanError):
        power.build_timeline([{"start": 5, "end": 3}], 20_000)
    with pytest.raises(power.PowerPlanError):
        power.build_timeline([{"start": 0, "end": 3}], 20_000, speed=9)


def test_fit_and_zoom_filters():
    from app import power

    assert power.display_size({"width": 1920, "height": 1080, "rotation": -90}) == (1080, 1920)   # 휴대폰 세로 촬영
    assert power.cover_crop(1920, 1080, (0.5, 0.5)) == (1156, 1080, 382, 0)                        # 16:9 → 15:14 가운데
    cw, ch, x, y = power.cover_crop(1080, 1920, (0.5, 0.0))                                        # 세로 영상, 위쪽 초점
    assert (cw, ch, x, y) == (1080, 1008, 0, 0)
    cw, ch, x, y = power.cover_crop(1920, 1080, (1.0, 0.5), 1.2)                                   # 화면 밖으로 나가지 않는다
    assert x + cw == 1920 and ch == 900
    static = power.fit_filters("in", "out", (1920, 1080), "cover", (0.5, 0.5), (1.1, 1.1), 3.0, "u")
    assert len(static) == 1 and "eval=frame" not in static[0] and static[0].endswith("[out]")
    moving = power.fit_filters("in", "out", (1920, 1080), "cover", (0.5, 0.5), (1.0, 1.08), 3.0, "u")
    assert any("eval=frame" in f for f in moving) and "min(t/3.0000,1)" in "".join(moving) and moving[-1].endswith("[out]")
    blur = power.fit_filters("in", "out", (1920, 1080), "contain_blur", (0.5, 0.5), (1.0, 1.0), 3.0, "u")
    assert any("gblur" in f for f in blur) and any("scale=1080:606" in f for f in blur)
    with pytest.raises(power.PowerPlanError):
        power.fit_filters("in", "out", (1920, 1080), "stretch", (0.5, 0.5), (1.0, 1.0), 3.0, "u")
    with pytest.raises(power.PowerPlanError):
        power._zoom_pair([0.5, 1.0])


def test_refscan_zoom_cuts_and_intro_band():
    np = pytest.importorskip("numpy")
    from app import power, refscan

    rng = np.random.default_rng(3)
    base = Image.fromarray((rng.random((40, 60)) * 255).astype("uint8")).resize((300, 200), Image.BICUBIC)
    a = np.asarray(base.resize((150, 100), Image.BILINEAR))
    z = base.resize((330, 220), Image.BILINEAR).crop((15, 10, 315, 210)).resize((150, 100), Image.BILINEAR)   # 가운데 기준 1.10배
    s, err = refscan.estimate_zoom(a, np.asarray(z))
    assert s == pytest.approx(1.10, abs=0.012)
    d = np.full(120, 0.4)
    d[[30, 75]] = 40.0
    d[90:100] = 4.0                                     # 여러 프레임에 걸친 변화 = 점진 전환
    cuts, soft = refscan.find_cuts(d, 30)
    assert cuts == [30, 75] and soft == [(90, 100)]
    intro = _canvas(power.draw_intro(["국내 도입이 시급한", "일본의 구조비용"]))
    band = refscan.measure_intro_band(intro)
    assert band and abs(band["top"] - 754) <= 4 and abs(band["bottom"] - 931) <= 4      # 레퍼런스 첫 화면 4장 실측
    plain = Image.new("RGB", (1080, 1920), (0, 0, 0))
    ImageDraw.Draw(plain).rectangle([0, 468, 1079, 1475], fill=(52, 52, 52))
    assert refscan.measure_intro_band(plain) is None


@pytest.fixture(scope="module")
def power_demo(media_dir, tmp_path_factory):
    """자료 사진·스티커를 만들어 한 편을 실제로 렌더링한다(자막 직접 입력, 배속, 첫 화면 카드, 효과음 포함)."""
    from app import power

    work = tmp_path_factory.mktemp("power")
    photo = Image.new("RGB", (1600, 900), (200, 40, 40))
    d = ImageDraw.Draw(photo)
    d.rectangle([600, 300, 1000, 600], fill=(255, 255, 255))
    for cy in range(304, 420, 8):                       # 가릴 대상: 촘촘한 흑백 무늬(모자이크가 걸리면 회색으로 뭉개진다)
        for cx in range(738, 862, 8):
            d.rectangle([cx, cy, cx + 7, cy + 7], fill=(0, 0, 0) if (cx + cy) // 8 % 2 else (255, 255, 255))
    photo.save(work / "photo.png")
    Image.new("RGB", (1200, 1120), (240, 240, 240)).save(work / "photo2.png")
    sticker = Image.new("RGBA", (400, 500), (0, 0, 0, 0))
    ImageDraw.Draw(sticker).ellipse([20, 20, 380, 480], fill=(30, 200, 60, 255), outline=(0, 0, 0, 255), width=12)
    sticker.save(work / "sticker.png")
    plan = {
        "source": str(media_dir / "강의 샘플.mp4"),
        "videos": [{
            "id": "t1", "slug": "테스트", "title": ["테스트 영상의 제목", "둘째 줄은 노랑"], "speed": 1.25, "intro_ms": 400,
            "clips": [{"start": 10, "end": 15}, {"start": 30, "end": 32.5}],
            # 시각을 일부러 프레임 격자의 …333/…667초에 둔다(소수 반올림 때문에 프레임이 새던 자리)
            "captions": [{"start": 0.5, "end": 1.9, "text": "첫 자막입니다"},
                         {"start": 2.0333, "end": 3.4, "text": "자료화면이 나오는 자리"},
                         {"start": 3.5667, "end": 3.9, "text": "둘째 자료"},
                         {"start": 4.6, "end": 5.9, "text": "스티커 리액션이네.."}],
            "caption_rules": [{"match": "첫 자막", "style": "brush"}],
            "inserts": [{"on": "자료화면이 나오는", "file": str(work / "photo.png"), "zoom": [1.0, 1.1]},
                        {"on": "둘째 자료", "file": str(work / "photo2.png")}],
            "mosaic": [{"insert": 1, "box": [0.40, 0.30, 0.20, 0.20]}],
            "stickers": [{"on": "스티커 리액션", "to_end": True, "image": str(work / "sticker.png")}],
            "sfx_auto": {"insert": "whoosh", "sticker": "pop", "brush": "impact"},
        }],
    }
    res = power.build_video(plan, plan["videos"][0], work / "out")
    return res, Path(res["dir"])


def test_power_render_end_to_end(power_demo):
    np = pytest.importorskip("numpy")
    from tests.av_analysis import audio_samples, frame_rgb, region_series

    res, out = power_demo
    mp4 = out / "power.mp4"
    assert res["duration_s"] == pytest.approx(6.0, abs=0.05)                 # (5 + 2.5)초 ÷ 1.25배
    assert {q["check"]: q["status"] for q in res["qa"]}["화면 배치가 레퍼런스 실측값과 일치"] == "PASS"
    assert all(q["status"] != "FAIL" for q in res["qa"]), res["qa"]
    assert [c["style"] for c in res["captions"]] == ["brush", "gothic", "gothic", "hand"]
    assert res["stats"]["sfx"] == 4 and res["stats"]["speed"] == 1.25
    # 자투리 장면 없애기: 자료화면 1은 2 시작까지(쉼 0.17초), 자료화면 2는 원본 컷(4.0초)까지 늘어난다
    assert [(i["start"], i["end"]) for i in res["inserts"]] == [(2.03, 3.57), (3.57, 4.0)]
    assert len(res["adjustments"]) == 2
    for name in ("cover.jpg", "captions.srt", "qa_frames.jpg", "package.md", "package.json"):
        assert (out / name).stat().st_size > 100, name
    # 첫 화면 카드(0~0.4초): 상자는 검고 가운데 회색 띠
    f0 = frame_rgb(mp4, 0.1)
    assert f0.shape == (1920, 1080, 3)
    assert f0[600, 100].max() < 12 and abs(int(f0[842, 40].mean()) - 0x2A) <= 6
    # 본편: 제목 흰색/노랑, 상자 위·아래는 검정, 상자 안에는 영상
    f1 = frame_rgb(mp4, 1.2)
    title_white = f1[214:314, 68:1012].reshape(-1, 3)
    title_yellow = f1[336:436, 68:1012].reshape(-1, 3)
    assert (title_white.min(axis=1) > 235).sum() > 3000
    yellow = (title_yellow[:, 0] > 225) & (title_yellow[:, 1] > 225) & (title_yellow[:, 2] < 90)
    assert yellow.sum() > 3000
    assert f1[450:466].max() < 12 and f1[1478:1900].max() < 12 and f1[470:1470, 5:1075].mean() > 20
    # 붓글씨 자막(주황빨강)이 자막 자리에 있다
    cap = f1[1230:1360, 200:880].reshape(-1, 3)
    assert ((cap[:, 0] > 150) & (cap[:, 1] < 90) & (cap[:, 2] < 60)).sum() > 1500
    # 자료화면 시간에는 사진(빨강)이 상자를 채우고, 모자이크 자리의 촘촘한 흑백 무늬는 회색으로 뭉개져 있다
    f2 = frame_rgb(mp4, 2.7)
    assert f2[500, 60, 0] > 150 and f2[500, 60, 1] < 80
    hidden = f2[468 + 345:468 + 455, 480:600, 1].astype(float)
    assert hidden.std() < 45 and 60 < hidden.mean() < 200, (hidden.std(), hidden.mean())      # 안 가렸다면 표준편차 100 이상
    # 프레임 단위: 자료화면 1(61~106프레임) → 자료화면 2(107~119) → 컷 뒤 원본(120~). 사이에 원본이 한 프레임도 새지 않는다
    probe = region_series(mp4, 20, 480, 100, 100)
    assert len(probe) == 180
    talk, red, white = float(np.median(probe[20:56])), float(probe[80]), float(probe[112])
    assert talk < 70 and abs(red - 88) < 14 and white > 215
    assert abs(probe[60] - talk) < 6 and all(abs(v - red) < 6 for v in probe[61:107]), probe[58:64]
    assert all(abs(v - white) < 6 for v in probe[107:120]) and abs(probe[120] - talk) < 6, probe[104:122]
    # 스티커 장면: 배경이 흐려져 원본의 가는 선이 사라지고, 초록 스티커가 아래쪽에 있다
    f3 = frame_rgb(mp4, 5.4)
    stick = f3[900:1200, 380:760].reshape(-1, 3)
    assert ((stick[:, 1] > 150) & (stick[:, 0] < 90)).sum() > 20000
    sharp_before = np.abs(np.diff(frame_rgb(mp4, 1.2)[480:700, :, 1].astype(int), axis=1)).mean()
    sharp_blur = np.abs(np.diff(f3[480:700, :, 1].astype(int), axis=1)).mean()
    assert sharp_blur < 0.6 * sharp_before
    # 소리: 무음이 아니고 길이가 영상과 같다
    x = audio_samples(mp4)
    assert abs(len(x) / 48000 - 6.0) < 0.1 and float(np.abs(x).max()) > 0.05


def test_refscan_recovers_the_edit(power_demo):
    pytest.importorskip("numpy")
    from app import refscan

    res, out = power_demo
    scan = refscan.scan_video(out / "power.mp4")
    assert scan["layout_issues"] == []
    assert scan["intro"]["seconds"] == pytest.approx(0.4, abs=0.07) and scan["intro"]["band"]
    # 편집으로 생긴 전환: 카드 끝, 자료화면 1 시작, 자료화면 2로 교체, 자료화면 끝(=원본 컷), 스티커 시작
    truth = [0.4, 2.033, 3.567, 4.0, 4.6]
    assert all(any(abs(c - t) <= 0.04 for c in scan["cuts"]) for t in truth), scan["cuts"]
    zoomed = [s for s in scan["shots"] if s["kind"] == "확대"]
    assert len(zoomed) == 1 and zoomed[0]["zoom"] == pytest.approx(1.1, abs=0.03)
    # 스티커 장면은 '배경 흐림', 무늬 없는 사진 두 장은 '단색 화면'으로 구분한다
    assert len(scan["blur_spans"]) == 1 and scan["blur_spans"][0][0] == pytest.approx(4.6, abs=0.15)
    assert len(scan["flat_spans"]) == 1 and scan["flat_spans"][0] == (pytest.approx(2.03, abs=0.05), pytest.approx(4.0, abs=0.05))
    assert scan["audio"]["has_audio"] and -17 < scan["audio"]["lufs"] < -11
    md = refscan.report_markdown(scan)
    assert "## 컷 편집" in md and "## 소리" in md


def test_demo_plan_and_cli(tmp_path):
    from app import power

    plan = power.load_plan(ROOT / "samples" / "power" / "demo_plan.json")
    video = plan["videos"][0]
    assert power.validate_video(video) == [] and Path(plan["source"]).is_file() and Path(plan["subtitles"]).is_file()
    assert all(Path(i["file"]).is_file() for i in video["inserts"]) and Path(video["stickers"][0]["image"]).is_file()
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"source": "없는파일.mp4", "videos": [{"id": "x", "title": ["제목"], "clips": [{"start": 0, "end": 3}]}]}),
                   encoding="utf-8")
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "make_power.py"), str(bad), "--out", str(tmp_path / "o")],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 1 and "원본 영상이 없습니다" in r.stdout
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "make_power.py"), str(ROOT / "samples" / "power" / "demo_plan.json"),
                        "--out", str(tmp_path / "demo"), "--preview"], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "demo" / "01_salary-order" / "preview.mp4").stat().st_size > 50_000
    for name in ("OFL-PRETENDARD.txt", "OFL-JUA.txt", "OFL-NANUM-MYEONGJO.txt", "OFL-BLACK-AND-WHITE-PICTURE.txt"):
        assert "SIL OPEN FONT LICENSE" in (ROOT / "fonts" / name).read_text(encoding="utf-8", errors="replace").upper()
