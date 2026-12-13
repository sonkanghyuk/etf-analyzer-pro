"""레퍼런스(또는 내 출력) 영상의 화면 배치와 편집 리듬을 재는 측정 도구.

두 가지 용도로 쓴다.
  1. 파워스타일 출력이 레퍼런스 실측 배치와 같은지 자동 검수(app/power.py의 QA) — Pillow만 사용.
  2. 레퍼런스 영상 파일을 넣으면 컷 길이·확대·자막 교체 주기·첫 화면 카드 길이·흐림 장면·소리(음량, 쉼, 효과음 후보)를
     숫자로 뽑아 준다(tools/analyze_reference.py) — numpy 필요(requirements-dev.txt).

모든 좌표는 1080×1920 기준이다. 여기서 나온 값은 '측정값'이고, 장면의 의미(무슨 효과음인지 등)는 사람이 확인해야 한다.
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageStat

from . import media

W, H = 1080, 1920

# 레퍼런스 4편(에어포켓 쇼츠)의 정지 화면 20장에서 잰 값 — docs/POWER_STYLE.md 2장
REF_LAYOUT = {
    "title_centers_y": [264, 386],          # 제목 1·2줄 글자 몸통의 세로 중심
    "title_fit_w": 945, "title_max_h": 114,  # 줄마다 폭 945에 맞추되 글자 높이는 114까지만
    "title_colors": ["흰색", "노랑"],
    "box": {"top": 468, "bottom": 1476},     # 영상 상자(1080×1008)
    "caption_line_centers_y": [1292, 1392],  # 자막 1·2줄 중심
    "intro_band": {"top": 750, "bottom": 934},
}


# ---------------------------------------------------------------- 정지 화면

def classify_color(rgb: tuple[float, float, float]) -> str:
    r, g, b = rgb
    if min(r, g, b) >= 200:
        return "흰색"
    if r >= 200 and g >= 200 and b < 110:
        return "노랑"
    if r >= 215 and g >= 215 and b < 200:
        return "연노랑"
    if r >= 140 and g < 110 and b < 90:
        return "주황빨강"
    if g >= 150 and r < 160 and b < 160:
        return "초록"
    if max(r, g, b) < 60:
        return "검정"
    return "기타"


def _row_counts(mask: Image.Image) -> list[int]:
    """행마다 켜진 화소 수(대략값, 4px 단위)."""
    w, h = mask.size
    return [round(v * w / 255) for v in mask.resize((1, h), Image.BOX).tobytes()]


def _runs(flags: list[bool], max_gap: int = 0, min_len: int = 1) -> list[tuple[int, int]]:
    """True가 이어지는 구간 [시작, 끝) 목록. max_gap 이하의 끊김은 잇는다."""
    out: list[list[int]] = []
    for i, f in enumerate(flags):
        if not f:
            continue
        if out and i - out[-1][1] <= max_gap:
            out[-1][1] = i + 1
        else:
            out.append([i, i + 1])
    return [(a, b) for a, b in out if b - a >= min_len]


def _norm_frame(im: Image.Image) -> Image.Image:
    im = im.convert("RGB")
    return im if im.size == (W, H) else im.resize((W, H), Image.BILINEAR)


def measure_layout(frames: Image.Image | list[Image.Image]) -> dict[str, Any]:
    """제목 줄(위치·폭·색)과 영상 상자의 위·아래 경계를 잰다.
    여러 장을 주면 '가장 밝은 값'으로 겹쳐 상자를 찾으므로 어두운 장면이 섞여도 경계가 잡힌다. 제목은 첫 장에서 잰다."""
    seq = [_norm_frame(f) for f in (frames if isinstance(frames, list) else [frames])]
    first = seq[0]
    comp = first
    for f in seq[1:]:
        comp = ImageChops.lighter(comp, f)
    lit = comp.convert("L").point(lambda v: 255 if v > 40 else 0)
    # 영상 상자: 화면 양쪽 끝(40px)까지 무언가 있는 행. 제목 글자는 좌우 60px 이상 여백이 있어 여기에 걸리지 않는다.
    left, right = _row_counts(lit.crop((0, 0, 40, H))), _row_counts(lit.crop((W - 40, 0, W, H)))
    edge = _runs([a >= 2 or b >= 2 for a, b in zip(left, right)], max_gap=40, min_len=100)
    box = None
    if edge:
        top, bottom = max(edge, key=lambda r: r[1] - r[0])
        box = {"top": top, "bottom": bottom, "h": bottom - top}
    limit = box["top"] if box else H // 3
    ink = first.convert("L").point(lambda v: 255 if v > 110 else 0)
    ink_counts = _row_counts(ink.crop((0, 0, W, limit)))
    lines = []
    for y0, y1 in _runs([c >= 8 for c in ink_counts], max_gap=2, min_len=24):   # 한글 한 줄 안에는 빈 행이 없다
        band = ink.crop((0, y0, W, y1))
        bb = band.getbbox()
        if not bb:
            continue
        x0, x1 = bb[0], bb[2]
        med = ImageStat.Stat(first.crop((0, y0, W, y1)), mask=band).median
        lines.append({"y": y0, "h": y1 - y0, "cy": (y0 + y1) / 2, "x": x0, "w": x1 - x0, "cx": (x0 + x1) / 2,
                      "rgb": [int(v) for v in med], "color": classify_color(tuple(med))})
    return {"title_lines": lines, "box": box, "frames": len(seq)}


def compare_layout(lay: dict[str, Any], ref: dict[str, Any] | None = None, tol: int = 5) -> list[str]:
    """실측 배치가 레퍼런스와 다른 점(없으면 빈 목록)."""
    ref = ref or REF_LAYOUT
    issues: list[str] = []
    lines = lay["title_lines"]
    if len(lines) == 2:
        for i, ln in enumerate(lines):
            want = ref["title_centers_y"][i]
            if abs(ln["cy"] - want) > tol:
                issues.append(f"제목 {i + 1}줄 세로 중심 {ln['cy']:.0f}(기준 {want})")
            if ln["w"] > ref["title_fit_w"] + tol or ln["h"] > ref["title_max_h"] + tol:
                issues.append(f"제목 {i + 1}줄 크기 {ln['w']}×{ln['h']}(기준 폭 {ref['title_fit_w']}·높이 {ref['title_max_h']} 이하)")
            elif ln["w"] < ref["title_fit_w"] - 3 * tol and ln["h"] < ref["title_max_h"] - 3 * tol:
                issues.append(f"제목 {i + 1}줄이 작음 {ln['w']}×{ln['h']}(폭 {ref['title_fit_w']} 또는 높이 {ref['title_max_h']}에 닿아야 함)")
            if abs(ln["cx"] - W / 2) > 2 * tol:
                issues.append(f"제목 {i + 1}줄 가로 중심 {ln['cx']:.0f}(기준 {W // 2})")
            if ln["color"] != ref["title_colors"][i]:
                issues.append(f"제목 {i + 1}줄 색 {ln['color']}(기준 {ref['title_colors'][i]})")
    elif len(lines) != 1:
        issues.append(f"제목 줄 수 {len(lines)}(기준 2줄)")
    box = lay["box"]
    if box is None:
        issues.append("영상 상자 경계를 찾지 못함(화면이 너무 어두움)")
    else:
        for key in ("top", "bottom"):
            if abs(box[key] - ref["box"][key]) > 2:
                issues.append(f"영상 상자 {'위' if key == 'top' else '아래'} 경계 {box[key]}(기준 {ref['box'][key]})")
    return issues


def measure_intro_band(im: Image.Image) -> dict[str, int] | None:
    """첫 화면 카드의 회색 띠 위치. 상자 자리가 검고, 그 안에 화면 양 끝까지 이어진 짙은 회색 가로띠가 있을 때만 값을 낸다."""
    im = _norm_frame(im)
    gray = im.convert("L")
    band = gray.point(lambda v: 255 if 28 <= v <= 80 else 0)
    left, right = _row_counts(band.crop((0, 0, 40, H))), _row_counts(band.crop((W - 40, 0, W, H)))
    runs = [r for r in _runs([a >= 30 and b >= 30 for a, b in zip(left, right)], max_gap=4, min_len=60)
            if r[0] >= 468 + 40 and r[1] <= 1476 - 40]
    if not runs:
        return None
    top, bottom = max(runs, key=lambda r: r[1] - r[0])
    lit = gray.point(lambda v: 255 if v > 24 else 0)
    outside = sum(_row_counts(lit.crop((0, 468, W, top - 12)))) + sum(_row_counts(lit.crop((0, bottom + 12, W, 1476))))
    if outside > 0.03 * W * (1008 - (bottom - top)):
        return None                                   # 띠 위아래가 검지 않으면 일반 장면이다
    return {"top": top, "bottom": bottom, "h": bottom - top}


def grab_frames(path: Path, times_s: list[float]) -> list[Image.Image]:
    """영상에서 지정 시각의 프레임을 꺼낸다(원본 크기)."""
    ff, _ = media.require_ffmpeg()
    out = []
    for t in times_s:
        raw = subprocess.run([ff, "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(path), "-frames:v", "1",
                              "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True, timeout=120).stdout
        if raw:
            import io

            out.append(Image.open(io.BytesIO(raw)).convert("RGB"))
    return out


# ---------------------------------------------------------------- 영상(움직임·소리) — numpy 필요

def _np():
    try:
        import numpy as np
    except ImportError as e:                                    # pragma: no cover - 설치 안내용
        raise RuntimeError("영상 분석에는 numpy가 필요합니다: pip install -r requirements-dev.txt") from e
    return np


SCAN_W, SCAN_H = 270, 480          # 분석용 축소 크기(1080×1920의 1/4)


def crispness(head, rows: int = 2, cols: int = 6) -> tuple[float, float]:
    """(가장자리 또렷함, 무늬 없는 칸의 비율). 칸마다 '가장 급한 밝기 변화 ÷ 밝기 퍼짐'을 재고 그 중앙값을 쓴다.
    또렷한 경계는 한두 픽셀 사이에 밝기가 확 바뀌어 1 안팎이 되고, 흐리게 처리한 화면은 같은 밝기 차이가 여러 픽셀에
    퍼져 0.4 아래로 떨어진다. 화면에 무늬가 많고 적음과는 상관이 없다.
    레퍼런스 정지 화면 16장 실측: 배경을 흐린 스티커 장면 0.34·0.39, 그 밖의 장면 0.75~1.81."""
    np = _np()
    h, w = head.shape
    vals, flat = [], 0
    for r in range(rows):
        for c in range(cols):
            t = head[r * h // rows:(r + 1) * h // rows, c * w // cols:(c + 1) * w // cols].astype(np.float32)
            sd = float(t.std())
            if sd < 3.0:
                flat += 1
                continue
            g = np.concatenate([np.abs(np.diff(t, axis=1)).ravel(), np.abs(np.diff(t, axis=0)).ravel()])
            vals.append(float(np.percentile(g, 98)) / (sd + 2.0))
    return (float(np.median(vals)) if vals else 0.0), flat / (rows * cols)


BLUR_LIMIT = 0.55          # 또렷함이 이 아래면 '흐림 처리'로 본다(위 실측의 두 무리 사이)
FLAT_LIMIT = 0.8           # 칸의 80% 이상에 무늬가 없으면 '단색 화면'


def _features(path: Path, fps: int, box: dict[str, int]) -> dict[str, Any]:
    """프레임을 한 장씩 읽으며 상자 위쪽(그림)·자막 띠의 변화량, 또렷함, 어두운 정도를 모은다."""
    np = _np()
    ff, _ = media.require_ffmpeg()
    k = SCAN_H / H
    top, bottom = int(round(box["top"] * k)), int(round(box["bottom"] * k))
    cap_top = top + int((bottom - top) * 0.72)                  # 상자 아래 28% = 자막 자리
    cmd = [ff, "-v", "error", "-i", str(path), "-an", "-vf", f"fps={fps},scale={SCAN_W}:{SCAN_H}:flags=area,format=gray",
           "-f", "rawvideo", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    size = SCAN_W * SCAN_H
    d_pic, d_cap, crisp, flat, dark, thumbs = [], [], [], [], [], []
    prev = None
    assert proc.stdout is not None
    while True:
        buf = proc.stdout.read(size)
        if len(buf) < size:
            break
        f = np.frombuffer(buf, dtype=np.uint8).reshape(SCAN_H, SCAN_W).astype(np.int16)
        pic, cap = f[top:cap_top], f[cap_top:bottom]
        if prev is not None:
            d_pic.append(float(np.abs(pic - prev[top:cap_top]).mean()))
            d_cap.append(float(np.abs(cap - prev[cap_top:bottom]).mean()))
        else:
            d_pic.append(0.0)
            d_cap.append(0.0)
        head = f[top:top + max(8, (bottom - top) // 4)]         # 상자 위쪽 1/4: 아래쪽 스티커에 가려지지 않는 배경
        cr, fl = crispness(head)
        crisp.append(cr)
        flat.append(fl)
        dark.append(float((f[top:bottom] < 20).mean()))
        thumbs.append(pic[::2, ::2].astype(np.uint8))
        prev = f
    proc.wait()
    return {"d_pic": np.array(d_pic), "d_cap": np.array(d_cap), "crisp": np.array(crisp), "flat": np.array(flat),
            "dark": np.array(dark), "thumbs": thumbs, "fps": fps}


def _local_median(x, i: int, half: int):
    np = _np()
    lo, hi = max(0, i - half), min(len(x), i + half + 1)
    seg = np.concatenate([x[lo:i], x[i + 1:hi]])
    return float(np.median(seg)) if len(seg) else 0.0


def find_cuts(d, fps: int, hard: float = 9.0, ratio: float = 4.0) -> tuple[list[int], list[tuple[int, int]]]:
    """(하드 컷 프레임 번호, 점진 전환 구간). 한 프레임에서 그림이 확 바뀌면 컷, 여러 프레임에 걸쳐 바뀌면 전환."""
    np = _np()
    cuts: list[int] = []
    for i in range(1, len(d)):
        base = _local_median(d, i, fps // 3)
        if d[i] >= hard and d[i] >= ratio * max(base, 0.6):
            if not cuts or i - cuts[-1] > 2:
                cuts.append(i)
    soft: list[tuple[int, int]] = []
    med = float(np.median(d)) if len(d) else 0.0
    run_start = None
    for i in range(1, len(d) + 1):
        on = i < len(d) and d[i] >= max(2.5, 3 * med) and all(abs(i - c) > 2 for c in cuts)
        if on and run_start is None:
            run_start = i
        elif not on and run_start is not None:
            if i - run_start >= max(4, fps // 6) and float(d[run_start:i].sum()) >= 25:
                soft.append((run_start, i))
            run_start = None
    return cuts, soft


def estimate_zoom(a, b) -> tuple[float, float]:
    """두 그림(같은 장면의 처음·끝) 사이의 확대 비율과 그 때의 남은 차이. 1.05 = 5% 확대.
    확대 중심을 모르므로 중심 후보 9곳 × 배율 0.85~1.30을 훑고, 가장 잘 맞는 곳 주변을 한 번 더 촘촘히 본다."""
    np = _np()
    h, w = a.shape
    ia = Image.fromarray(a)
    target = b.astype(np.float32)
    m = 4

    def err_at(s: float, cx: float, cy: float) -> float:
        sw, sh = max(2 * m + 2, int(round(w * s))), max(2 * m + 2, int(round(h * s)))
        r = np.asarray(ia.resize((sw, sh), Image.BILINEAR), dtype=np.float32)
        if s >= 1:
            x0, y0 = int(round(cx * (sw - w))), int(round(cy * (sh - h)))
            cand, ref = r[y0:y0 + h, x0:x0 + w], target
        else:
            x0, y0 = int(round(cx * (w - sw))), int(round(cy * (h - sh)))
            cand, ref = r, target[y0:y0 + sh, x0:x0 + sw]
        return float(np.abs(cand[m:-m, m:-m] - ref[m:-m, m:-m]).mean())

    best = (1.0, err_at(1.0, 0.5, 0.5), 0.5, 0.5)
    for s in [x / 100 for x in range(85, 131)]:
        for cx in (0.3, 0.5, 0.7):
            for cy in (0.3, 0.5, 0.7):
                e = err_at(s, cx, cy)
                if e < best[1]:
                    best = (s, e, cx, cy)
    s0, _, cx0, cy0 = best
    for s in [s0 + d / 400 for d in range(-4, 5)]:
        for cx in (cx0 - 0.1, cx0, cx0 + 0.1):
            for cy in (cy0 - 0.1, cy0, cy0 + 0.1):
                e = err_at(s, min(1, max(0, cx)), min(1, max(0, cy)))
                if e < best[1]:
                    best = (s, e, cx, cy)
    return best[0], best[1]


def triggered_gain(db, events_s: list[float], hop_s: float = 0.01, before: float = 0.3, after: float = 0.4) -> float | None:
    """사건(컷 등) 직후 소리가 평소보다 얼마나 커지는지(dB). 사건마다 [-before, +after] 구간의 음량을 겹쳐 평균한 뒤
    '직후 0.3초 평균 − 직전 0.3초 평균'을 낸다. 효과음이 컷마다 들어가 있으면 뚜렷한 양수가 나온다."""
    np = _np()
    pre, post = int(before / hop_s), int(after / hop_s)
    rows = []
    for t in events_s:
        i = int(round(t / hop_s))
        if i - pre >= 0 and i + post <= len(db):
            rows.append(db[i - pre:i + post])
    if len(rows) < 3:
        return None
    mean = np.mean(np.maximum(np.array(rows), -70.0), axis=0)
    return round(float(mean[pre:pre + int(0.3 / hop_s)].mean() - mean[:pre].mean()), 1)


def scan_audio(path: Path) -> dict[str, Any]:
    """음량(LUFS), 쉼(무음) 비율, 쉼 구간의 바닥 소리(배경음 여부), 말 빠르기 추정."""
    np = _np()
    ff, _ = media.require_ffmpeg()
    rate = 16000
    raw = subprocess.run([ff, "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"],
                         capture_output=True, timeout=600).stdout
    x = np.frombuffer(raw, dtype=np.float32)
    if len(x) < rate // 2:
        return {"has_audio": False}
    out: dict[str, Any] = {"has_audio": True, "duration_s": round(len(x) / rate, 2)}
    log = subprocess.run([ff, "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace").stderr
    tail = log[log.rfind("Summary:"):] if "Summary:" in log else ""
    for key, label in (("I:", "lufs"), ("LRA:", "lra")):
        if key in tail:
            try:
                out[label] = float(tail.split(key, 1)[1].split()[0])
            except (ValueError, IndexError):
                pass
    hop = rate // 100                                            # 10ms
    n = len(x) // hop
    rms = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    peak = float(np.percentile(db, 95))
    quiet = db < peak - 30
    pauses, start = [], None
    for i in range(n + 1):
        q = i < n and bool(quiet[i])
        if q and start is None:
            start = i
        elif not q and start is not None:
            if i - start >= 15:
                pauses.append((start / 100, i / 100))
            start = None
    pause_total = sum(b - a for a, b in pauses)
    out.update({"speech_level_db": round(peak, 1), "pause_count": len(pauses), "pause_ratio": round(pause_total / (n / 100), 3),
                "pause_avg_s": round(pause_total / len(pauses), 2) if pauses else 0.0,
                "floor_db": round(float(np.percentile(db, 5)), 1)})
    out["background_sound"] = bool(out["floor_db"] > -55 and out["floor_db"] > peak - 38)
    out["_db"] = db                                              # 사건 정렬 평균용(보고서에는 넣지 않음)
    win, step = 512, 160
    frames = 1 + (len(x) - win) // step
    idx = np.arange(win)[None, :] + step * np.arange(frames)[:, None]
    spec = np.abs(np.fft.rfft(x[idx] * np.hanning(win), axis=1))
    freqs = np.fft.rfftfreq(win, 1 / rate)
    # 말 빠르기: 말소리 대역(300~3000Hz) 에너지의 봉우리 수 ≈ 음절 수(대략값)
    voice = spec[:, (freqs >= 300) & (freqs <= 3000)].sum(axis=1)
    kernel = np.hanning(9)
    env = np.convolve(voice, kernel / kernel.sum(), mode="same")
    floor = float(np.percentile(env, 20))
    top = float(np.percentile(env, 95))
    peaks, last = 0, -99
    for i in range(2, len(env) - 2):
        if env[i] > floor + 0.18 * (top - floor) and env[i] == env[i - 2:i + 3].max() and i - last >= 9:
            peaks += 1
            last = i
    speech_s = max(0.5, n / 100 - pause_total)
    out["syllables_per_s"] = round(peaks / speech_s, 2)
    return out


def scan_video(path: Path, fps: int = 30) -> dict[str, Any]:
    """영상 한 편의 편집 리듬을 숫자로: 배치, 컷, 장면 길이, 확대, 자막 교체, 첫 화면 카드, 흐림 장면, 소리."""
    np = _np()
    info = media.probe(path)
    if not info.get("has_video") or not info.get("duration_ms"):
        raise ValueError(f"영상으로 읽을 수 없습니다: {path}")
    dur = info["duration_ms"] / 1000
    w, h = info["width"], info["height"]
    samples = grab_frames(path, [dur * k for k in (0.12, 0.3, 0.5, 0.7, 0.88)])
    layout = measure_layout(samples) if samples else {"title_lines": [], "box": None, "frames": 0}
    box = layout["box"] or dict(REF_LAYOUT["box"])
    ft = _features(path, fps, box)
    n = len(ft["d_pic"])
    cuts, soft = find_cuts(ft["d_pic"], fps)
    bounds = [0] + cuts + [n]
    shots = []
    for a, b in zip(bounds, bounds[1:]):
        if b - a < 2:
            continue
        shot = {"start": round(a / fps, 3), "end": round(b / fps, 3), "dur": round((b - a) / fps, 3)}
        inner = ft["d_pic"][a + 1:b]
        shot["motion"] = round(float(inner.mean()) if len(inner) else 0.0, 2)
        if b - a >= max(8, fps // 3):
            s, err = estimate_zoom(ft["thumbs"][a + 1], ft["thumbs"][b - 2])
            base = float(np.abs(ft["thumbs"][a + 1].astype(np.float32) - ft["thumbs"][b - 2].astype(np.float32)).mean())
            ok = abs(s - 1) >= 0.012 and err < 0.6 * max(base, 1e-6)
            shot["zoom"] = round(s, 3) if ok else 1.0
            shot["zoom_per_s"] = round((s - 1) / ((b - a - 3) / fps), 4) if ok else 0.0
            shot["kind"] = "확대" if ok and s > 1 else "축소" if ok else ("움직이는 영상" if shot["motion"] > 1.2 else "정지 화면")
        else:
            shot["zoom"], shot["zoom_per_s"], shot["kind"] = 1.0, 0.0, "짧은 장면"
        shots.append(shot)
    durs = np.array([s["dur"] for s in shots]) if shots else np.array([dur])
    # 자막 띠가 바뀐 시점. 0.35초 안에 이어지는 변화(사라졌다 바로 나타남)는 한 번의 교체로 묶는다.
    cap_events: list[int] = []
    for i in range(1, n):
        base = _local_median(ft["d_cap"], i, fps // 3)
        if ft["d_cap"][i] >= 5.0 and ft["d_cap"][i] >= 4 * max(base, 0.5):
            if not cap_events or i - cap_events[-1] > int(0.35 * fps):
                cap_events.append(i)
    cap_only = [i for i in cap_events if all(abs(i - c) > 2 for c in cuts)]
    gaps = np.diff([0] + cap_events + [n]) / fps if cap_events else np.array([dur])
    # 자막이 한 프레임 만에 바뀌는지(여러 프레임이면 페이드·팝 같은 등장 효과 가능성)
    ramps = [int(sum(1 for j in range(max(1, i - 4), min(n, i + 5)) if ft["d_cap"][j] >= 0.25 * ft["d_cap"][i])) for i in cap_only]
    # 첫 화면 카드: 시작부터 상자가 거의 검은 동안
    intro_frames = 0
    while intro_frames < n and ft["dark"][intro_frames] > 0.72:
        intro_frames += 1
    intro = {"frames": intro_frames, "seconds": round(intro_frames / fps, 3),
             "band": measure_intro_band(grab_frames(path, [0.0])[0]) if intro_frames else None}
    # 배경을 흐리게 처리한 장면(리액션 스티커 등)과 무늬 없는 단색 화면: 0.4초 이상 이어질 때만.
    # 원래부터 배경이 부드러운 촬영본을 흐림으로 오인하지 않게, 그 영상의 또렷한 장면(상위 20% 선)의 60%도 넘지 않게 한다.
    is_flat = ft["flat"] >= FLAT_LIMIT
    body = ft["crisp"][intro_frames:][~is_flat[intro_frames:]]
    limit = min(BLUR_LIMIT, 0.6 * float(np.percentile(body, 80))) if len(body) else BLUR_LIMIT
    is_blur = ~is_flat & (ft["crisp"] < limit)

    def spans(mask) -> list[tuple[float, float]]:
        return [(round(a / fps, 2), round(b / fps, 2)) for a, b in _runs(list(mask), max_gap=2, min_len=int(0.4 * fps))
                if a >= intro_frames]

    blur, flat = spans(is_blur), spans(is_flat)
    audio = scan_audio(path) if info.get("has_audio") else {"has_audio": False}
    sync = {}
    db = audio.pop("_db", None)
    if db is not None:
        sync = {"cut_gain_db": triggered_gain(db, [c / fps for c in cuts]), "cuts": len(cuts)}
    return {
        "file": path.name, "duration_s": round(dur, 2), "size": [w, h], "fps": round(info.get("fps") or 0, 2),
        "layout": layout, "layout_issues": compare_layout(layout),
        "cuts": [round(c / fps, 3) for c in cuts], "soft_transitions": [[round(a / fps, 2), round(b / fps, 2)] for a, b in soft],
        "shots": shots,
        "shot_stats": {"count": len(shots), "avg_s": round(float(durs.mean()), 2), "median_s": round(float(np.median(durs)), 2),
                       "min_s": round(float(durs.min()), 2), "max_s": round(float(durs.max()), 2),
                       "zooming": sum(1 for s in shots if s["kind"] in ("확대", "축소")),
                       "still": sum(1 for s in shots if s["kind"] == "정지 화면"),
                       "moving": sum(1 for s in shots if s["kind"] == "움직이는 영상")},
        "captions": {"changes": len(cap_events), "caption_only_changes": len(cap_only),
                     "avg_interval_s": round(float(gaps.mean()), 2), "median_interval_s": round(float(np.median(gaps)), 2),
                     "instant_ratio": round(sum(1 for r in ramps if r <= 2) / len(ramps), 2) if ramps else None,
                     "times": [round(i / fps, 3) for i in cap_events]},
        "intro": intro, "blur_spans": blur, "flat_spans": flat, "audio": audio, "sound_sync": sync,
    }


def report_markdown(res: dict[str, Any]) -> str:
    st, cp, au = res["shot_stats"], res["captions"], res["audio"]
    L = [f"# 편집 분석 — {res['file']}", "",
         f"- 길이 {res['duration_s']}초 · {res['size'][0]}×{res['size'][1]} · {res['fps']}fps", ""]
    L += ["## 화면 배치", ""]
    for i, ln in enumerate(res["layout"]["title_lines"]):
        L.append(f"- 제목 {i + 1}줄: {ln['color']} rgb{tuple(ln['rgb'])} · 세로 중심 y{ln['cy']:.0f} · 폭 {ln['w']} · 높이 {ln['h']}")
    box = res["layout"]["box"]
    L.append(f"- 영상 상자: y{box['top']}~{box['bottom']} (높이 {box['h']})" if box else "- 영상 상자: 찾지 못함")
    L.append("- 파워스타일 기준과 " + ("일치" if not res["layout_issues"] else "다른 점: " + " / ".join(res["layout_issues"])))
    L += ["", "## 컷 편집", "",
          f"- 장면 {st['count']}개 · 평균 {st['avg_s']}초 · 중앙값 {st['median_s']}초 · 최단 {st['min_s']}초 · 최장 {st['max_s']}초",
          f"- 확대/축소 {st['zooming']}개 · 정지 화면 {st['still']}개 · 움직이는 영상 {st['moving']}개",
          f"- 화면 전환: 하드 컷 {len(res['cuts'])}곳, 여러 프레임에 걸친 전환(디졸브·밀기 추정) {len(res['soft_transitions'])}곳", "",
          "| 시작 | 끝 | 길이 | 종류 | 확대 비율 | 초당 |", "|---|---|---|---|---|---|"]
    for s in res["shots"]:
        L.append(f"| {s['start']:.2f} | {s['end']:.2f} | {s['dur']:.2f} | {s['kind']} | {s['zoom']:.3f} | {s['zoom_per_s'] * 100:+.1f}% |")
    inst = cp.get("instant_ratio")
    L += ["", "## 자막", "",
          f"- 자막 교체 {cp['changes']}회 · 평균 {cp['avg_interval_s']}초마다 · 중앙값 {cp['median_interval_s']}초",
          f"- 그림은 그대로인데 자막만 바뀐 경우 {cp['caption_only_changes']}회"
          + ("" if inst is None else f" · 그중 한두 프레임 만에 바뀐 비율 {inst * 100:.0f}%(낮으면 등장 효과가 있다는 뜻)"), "",
          "## 첫 화면·흐림 장면", "",
          f"- 첫 화면 카드(상자가 검은 동안): {res['intro']['seconds']}초({res['intro']['frames']}프레임)"
          + (f", 회색 띠 y{res['intro']['band']['top']}~{res['intro']['band']['bottom']}" if res["intro"].get("band") else ""),
          "- 배경 흐림 장면(상자 위쪽 기준, 추정): " + (", ".join(f"{a}~{b}초" for a, b in res["blur_spans"]) or "없음"),
          "- 무늬 없는 단색 화면(상자 위쪽 기준, 추정): " + (", ".join(f"{a}~{b}초" for a, b in res.get("flat_spans", [])) or "없음"),
          "", "## 소리", ""]
    if not au.get("has_audio"):
        L.append("- 소리 없음")
    else:
        L += [f"- 음량 {au.get('lufs', '?')} LUFS · 음량 변화 폭(LRA) {au.get('lra', '?')}",
              f"- 쉼 {au['pause_count']}번 · 전체의 {au['pause_ratio'] * 100:.0f}% · 평균 {au['pause_avg_s']}초",
              f"- 쉼 구간 바닥 소리 {au['floor_db']} dB → 배경음악/환경음 {'있음(추정)' if au['background_sound'] else '없음(추정)'}",
              f"- 말 빠르기 약 {au['syllables_per_s']}음절/초(추정)"]
        sy = res["sound_sync"]
        if sy:
            g = sy["cut_gain_db"]
            L.append(f"- 컷 {sy['cuts']}곳 직후 0.3초의 음량이 직전보다 " + ("(표본 부족)" if g is None else f"{g:+.1f}dB")
                     + " — 컷마다 효과음이 있으면 양수로 커진다. 다만 말이 시작되는 자리와 겹쳐도 커지므로 귀로 확인해야 한다.")
    return "\n".join(L) + "\n"
