"""화면 배치 검사(모든 화면 종류)와 아주 짧은 영상 한 편을 처음부터 끝까지 만들어 보는 테스트."""
import json
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from longform_studio import __main__ as cli
from longform_studio import compose, draw, media, motion, plan, templates
from longform_studio.samples import SAMPLES

ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg 없음")
NAMES = {f"{n}{i}": (n, p) for i, (n, p) in enumerate(SAMPLES)}


def test_samples_cover_every_template():
    need = set(templates.REGISTRY) - set(templates.ALIAS)
    assert need - {n for n, _ in SAMPLES} == {"image", "popup", "person", "chart"}        # 파일·시세가 필요한 종류는 아래 테스트에서


@pytest.mark.parametrize("key", NAMES)
def test_layout_stays_inside_safe_area(key):
    """글자·도형이 화면 밖으로 나가거나 자막 바(y 950)를 덮지 않는다. 계획서에 적은 글자 수가 많아도 마찬가지다."""
    name, p = NAMES[key]
    s = templates.get(name).build({**p, "_dir": Path(".")})
    full = name in ("notice", "sting")
    for L in s.pre + [q for st in s.steps for q in st]:
        b = L.img.getchannel("A").point(lambda v: 255 if v > 60 else 0).getbbox()
        if not b or b[2] - b[0] >= 1900:                     # 화면 전체를 덮는 막은 제외
            continue
        x0, y0, x1, y1 = L.x + b[0], L.y + b[1], L.x + b[2], L.y + b[3]
        assert x0 >= 20 and x1 <= 1912 and y0 >= 20, (key, (x0, y0, x1, y1))
        credit = x1 > 1850 and y0 > 1030
        assert y1 <= (1070 if full else 948) or credit, (key, (x0, y0, x1, y1))
    n = 600
    total = sum(k for _, k in motion.play(s, n, s.starts([], n)))
    assert total == n


def test_long_text_is_shrunk_not_cut():
    long = "아주 긴 제목이 들어와도 화면 밖으로 나가지 않고 글자가 줄어들어야 합니다 정말로"
    for name, p in (("vbar", dict(data="가:1|나:2", title=long)), ("hub", dict(items=long + "|" + long)), ("bullets", dict(items=f"{long}:o")),
                    ("folders", dict(items=f"동결:{long}")), ("quote", dict(quote=long)), ("bignum", dict(label=long, value="1억"))):
        s = templates.get(name).build({**p, "_dir": Path(".")})
        for L in s.pre + [q for st in s.steps for q in st]:
            b = L.img.getchannel("A").getbbox()
            if b and b[2] - b[0] < 1900:
                assert L.x + b[0] >= 10 and L.x + b[2] <= 1915, name


def test_icons_exist_and_unknown_icon_is_explained():
    assert len(draw.icon_names()) > 100 and {"car", "robot", "globe", "bank", "flag-us", "flag-kr"} <= set(draw.icon_names())
    with pytest.raises(FileNotFoundError, match="쓸 수 있는 이름"):
        draw.icon("없는아이콘", 100)


def test_file_templates(tmp_path):
    Image.new("RGB", (900, 600), "white").save(tmp_path / "a.png")
    Image.new("RGBA", (300, 700), (60, 70, 90, 255)).save(tmp_path / "p.png")
    d = np.datetime64("2026-06-01") + np.arange(120)
    (tmp_path / "t.csv").write_text("Date,Open,High,Low,Close\n" + "".join(f"{x},{100 + i},{103 + i},{98 + i},{101 + i}\n" for i, x in enumerate(d)), encoding="utf-8")
    for name, p in (("image", dict(file="a.png", title="기사", hl="box:10%,10%,30%,10%")), ("popup", dict(file="a.png")),
                    ("image", dict(file="a.png", full="1", banner="첫 문장|둘째 문장")),
                    ("person", dict(file="p.png", left="flag-us:수출/허가", right="flag-cn:반도체!")),
                    ("chart", dict(ticker="TEST", csv="t.csv", title="차트", marks="tag:2026-08-01:신고가|big:-12.3%"))):
        s = templates.get(name).build({**p, "_dir": tmp_path})
        assert sum(k for _, k in motion.play(s, 200, s.starts([], 200))) == 200


def test_price_download_is_retried_and_kept(tmp_path, monkeypatch):
    import pandas as pd
    calls = []

    def fake(ticker, period):
        calls.append(ticker)
        if len(calls) < 2:
            return pd.DataFrame()                             # 처음에는 막힌다
        i = pd.date_range("2026-01-01", periods=30)
        return pd.DataFrame({c: range(100, 130) for c in ("Open", "High", "Low", "Close")}, index=i)
    monkeypatch.setattr(templates, "_download", fake)
    a = templates._prices("^IXIC", "1y", None, str(tmp_path), (0, 0))
    templates._prices.cache_clear()
    b = templates._prices("^IXIC", "1y", None, str(tmp_path), (0, 0))
    assert len(calls) == 2 and len(a) == len(b) == 30 and (tmp_path / "prices" / "_IXIC_1y.csv").is_file()
    monkeypatch.setattr(templates, "_download", lambda *a: pd.DataFrame())
    with pytest.raises(RuntimeError, match="csv="):
        templates._prices("NOPE", "1y", None, str(tmp_path), ())


# ───────────────────────── 처음부터 끝까지 ─────────────────────────
FPS = 30


@pytest.fixture(scope="module")
def episode(tmp_path_factory):
    """말(440Hz)할 때만 화면 위쪽이 초록색인 12초짜리 녹화 → 준비(쉼 줄이기) → 계획서 → 미리보기 렌더."""
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg 없음")
    d = tmp_path_factory.mktemp("ep")
    talk = [(0.5, 2.5), (3.5, 5.5), (5.7, 7.7), (9.0, 11.5)]
    sr, n = 48000, 12 * 48000
    t = np.arange(n) / sr
    on = np.zeros(n)
    for a, b in talk:
        on[int(a * sr):int(b * sr)] = 1
    x = (0.25 * np.sin(2 * np.pi * 440 * t) * on + np.random.default_rng(0).normal(0, 0.0003, n)) * 32767
    with wave.open(str(d / "a.wav"), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(sr)
        w.writeframes(x.astype("<i2").tobytes())
    en = "+".join(f"between(n,{round(a * FPS)},{round(b * FPS) - 1})" for a, b in talk)
    media.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x335577:s=1280x720:r=30:d=12", "-i", str(d / "a.wav"),
               "-vf", f"drawbox=0:0:1280:80:color=0x00cc00:t=fill:enable='{en}'", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
               "-c:a", "aac", str(d / "rec.mp4")])
    say = ["오늘은 시장이 크게 올랐습니다", "그런데 환율은 조금 내렸습니다", "금리는 그대로 멈춰 있습니다", "다음 주 일정을 함께 살펴보겠습니다"]
    f = lambda v: f"00:00:{int(v):02d},{round(v % 1 * 1000):03d}"
    (d / "a.srt").write_text("".join(f"{i}\n{f(a)} --> {f(b)}\n{q}\n\n" for i, ((a, b), q) in enumerate(zip(talk, say), 1)), encoding="utf-8")
    cli.main(["prepare", str(d / "rec.mp4"), "--srt", str(d / "a.srt"), "--name", "t", "--episodes", str(d)])
    ep = d / "t"
    p = plan.load(ep)
    (ep / "plan.md").write_text(f"---\nsource: {p['meta']['source']}\ntitle: 시험\n---\n## 하나\n::: notice at=0\n::: video at=0\n::: sting at=2.2 text=시험\n"
                                '::: rings at=2.2 title="지수" data="가:1.1|나:-2.2" credit=시험\n## 둘\n::: video at=6.4\n', encoding="utf-8")
    cli.main(["render", str(ep), "--preview"])
    return ep


def _gray(path, w, h, vf):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"{vf},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, h, w, 3).astype(int)


@ffmpeg
def test_prepare_shortens_pauses(episode):
    pre = json.loads((episode / "prepare.json").read_text(encoding="utf-8"))
    dur = media.probe(episode / "trimmed.mp4")["duration"]
    assert dur == pytest.approx(sum(b - a for a, b in pre["keep"]), abs=0.05)
    assert 8.5 < dur < 10.0                                   # 말 8.5초 + 짧은 쉼


@ffmpeg
def test_render_length_and_files(episode):
    out = episode / "out"
    src = media.probe(episode / "trimmed.mp4")["duration"]
    info = media.probe(out / "preview.mp4")
    assert info["duration"] == pytest.approx(src + 1.2 + 3.0, abs=0.12) and (info["width"], info["height"]) == (1920, 1080)
    assert not [i for i in json.loads((out / "qa_report.json").read_text(encoding="utf-8")) if i["level"] == "error"]
    ch = (out / "chapters.txt").read_text(encoding="utf-8").split("\n")
    assert ch[0] == "00:00 하나" and ch[1].endswith(" 둘")
    assert (out / "subtitles.srt").read_text(encoding="utf-8").count("-->") >= 4


@ffmpeg
def test_picture_and_voice_stay_in_sync(episode):
    """화면의 초록 띠와 목소리가 켜지는 프레임이, 끼워 넣은 화면 앞뒤 모두에서 1프레임 안으로 맞는다."""
    f = episode / "out" / "preview.mp4"
    v = _gray(f, 1, 1, "crop=200:20:300:20")[:, 0, 0]
    on = v[:, 1] > v[:, 0] + 40
    a = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-vn", "-af", "bandpass=f=440:w=60", "-f", "s16le", "-ac", "1", "-ar", "48000", "-"],
                                     capture_output=True).stdout, np.int16).astype(float) / 32768
    e = np.sqrt((a[: len(a) // 1600 * 1600].reshape(-1, 1600) ** 2).mean(1))
    A = np.flatnonzero(np.diff((e > 0.08).astype(int))) + 1
    tl = compose.timeline(episode, plan.load(episode)["scenes"], media.probe(episode / "trimmed.mp4")["duration"])
    shown = [s for s in tl.segs if s.scene["kind"] == "video"]
    edges = [q for q in np.flatnonzero(np.diff(on.astype(int))) + 1 if any(s.out0 + 2 < q < s.out0 + s.n - 2 for s in shown)]
    assert len(edges) >= 2 and all(np.abs(A - q).min() <= 1 for q in edges), (edges, A)


@ffmpeg
def test_subtitle_bar_hidden_only_during_inserts(episode):
    px = _gray(episode / "out" / "preview.mp4", 1, 1, "crop=20:60:290:962").reshape(-1, 3).sum(1)
    tl = compose.timeline(episode, plan.load(episode)["scenes"], media.probe(episode / "trimmed.mp4")["duration"])
    for s in tl.segs:
        mid = px[s.out0 + s.n // 2]
        if s.scene["kind"] == "sting":
            assert mid > 520                                 # 밝은 종이만 보인다
        elif not s.insert:
            assert mid < 300                                 # 검은 바


@ffmpeg
def test_same_scene_twice_can_render_at_once(episode):
    """똑같은 장면이 두 번 나오면 두 작업이 같은 파일을 동시에 만든다. 서로의 임시 파일을 지우면 안 된다."""
    from concurrent.futures import ThreadPoolExecutor
    pl = plan.load(episode)
    ctx = compose.make_context(episode, pl)
    tl = compose.timeline(episode, pl["scenes"], ctx["info"]["duration"])
    seg = next(s for s in tl.segs if s.scene["kind"] == "rings")
    compose.render_seg(ctx, seg, None).unlink()
    with ThreadPoolExecutor(3) as ex:
        made = list(ex.map(lambda _: compose.render_seg(ctx, seg, None), range(3)))
    assert len(set(made)) == 1 and made[0].stat().st_size > 1000
    assert not list(ctx["work"].glob("tmp_*"))
