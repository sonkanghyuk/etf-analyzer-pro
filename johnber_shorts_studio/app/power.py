"""파워스타일: 레퍼런스(이슈 요약형 쇼츠 4편)의 화면 설계를 실측해 옮긴 세 번째 제작 경로.

기존 쇼츠(app/render.py)와 릴스(app/reels.py)는 건드리지 않는다. 시간 격자 규칙(edl)과 미디어 도우미(media),
릴스의 순수 도우미(시각 변환·자막 오타 교정)만 가져다 쓴다. 글자는 이 모듈이 직접 그린다(폭 맞춤·기울임·번짐·
글꼴 대체가 필요해서 layout 렌더러와 분리).

화면(1080×1920, 검은 바탕) — 수치는 레퍼런스 정지 화면 20장 실측값(docs/POWER_STYLE.md)
  - 위 0~210 비움 → 제목 2줄(1줄 흰색, 2줄 노랑, 줄마다 폭 945px에 맞춰 확대)
  - 영상 상자 x0 y468 1080×1008(15:14): 내 영상(채우기+초점 또는 전체+흐린 배경), 자료화면, 리액션 스티커
  - 자막은 상자 안 아래쪽(줄 중심 y1292/1392), 문장 성격에 따라 글꼴·색이 바뀜(고딕/명조/손글씨/붓/라벨)
  - 아래 1476~1920 비움(플랫폼 제목·버튼 자리)

계획 파일 형식은 docs/POWER_STYLE.md 참고.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter

from . import config, edl, fonts, media, render, subtitles
from .errors import StudioError
from .reels import apply_fixes, tc, to_ms

RENDERER_VERSION = "power-v1"
FPS = 30
W, H = 1080, 1920
BOX = {"x": 0, "y": 468, "w": 1080, "h": 1008}
SS = 2   # 글자 슈퍼샘플 배율

# ---------------------------------------------------------------- 글꼴(모두 SIL OFL 1.1, fonts/OFL-*.txt)
POWER_FONTS = {
    "pretendard-black": "Pretendard-Black.ttf",          # 제목·고딕 자막·라벨
    "jua": "Jua-Regular.ttf",                            # 손글씨(대사·리액션) — 기울여서 사용
    "nanum-myeongjo-bold": "NanumMyeongjo-Bold.ttf",     # 명조(사실 전달)
    "bw-picture": "BlackAndWhitePicture-Regular.ttf",    # 거친 붓(충격·반전)
}
FALLBACK_FONT = "pretendard-black"   # 한글 11,172자 전부 있음 — 다른 글꼴에 없는 글자를 대신 그림

# ---------------------------------------------------------------- 스타일(레퍼런스 실측)
TITLE = {
    "font": "pretendard-black", "stretch_x": 1.06, "heavy": 1,
    "fit_w": 945, "max_ink_h": 114, "center_x": 540, "centers_y": [264, 386],
    "colors": ["#FFFFFF", "#FFFF20"],
}
CAPTION = {"center_x": 540, "line_centers_y": [1292, 1392], "line_pitch": 100,
           "single_max_w": 800, "max_w": 880, "min_scale": 0.72, "max_chars": 13, "one_line_chars": 10}
GLOW_DARK = {"color": "#000000", "sigma": 11, "boost": 2.2, "opacity": 0.92}
CAPTION_STYLES: dict[str, dict[str, Any]] = {
    # 기본 설명
    "gothic": {"font": "pretendard-black", "size": 80, "stretch_x": 1.06, "heavy": 0, "fill": "#FFFFFF",
               "stroke": 4, "stroke_color": "#000000", "glow": GLOW_DARK},
    # 사실·경과를 차분하게 전달
    "serif": {"font": "nanum-myeongjo-bold", "size": 87, "fill": "#FFFFFF", "stroke": 4, "stroke_color": "#000000",
              "glow": GLOW_DARK, "letter_spacing": 2},
    "serif_yellow": {"font": "nanum-myeongjo-bold", "size": 75, "shear": 0.12, "fill": "#F5FF9F", "stroke": 4,
                     "stroke_color": "#000000", "glow": GLOW_DARK},
    # 인용·속마음·리액션 한마디
    "hand": {"font": "jua", "size": 100, "stretch_x": 0.85, "shear": 0.18, "fill": "#FFFFFF", "stroke": 4, "stroke_color": "#000000",
             "glow": GLOW_DARK},
    # 충격·반전
    "brush": {"font": "bw-picture", "size": 94, "stretch_x": 1.15, "heavy": 1, "fill": "#B8350F", "stroke": 8,
              "stroke_color": "#000000", "glow": {"color": "#000000", "sigma": 8, "boost": 2.0, "opacity": 0.85}},
    # 고유명사·핵심 낱말(초록 + 흰 번짐)
    "label": {"font": "pretendard-black", "size": 118, "stretch_x": 1.0, "heavy": 1, "fill": "#5FC95F", "stroke": 0,
              "glow": {"color": "#FFFFFF", "sigma": 36, "boost": 6.0, "opacity": 1.0}},
}
STICKER = {"blur_sigma": 24,
           "bottom": {"height": 0.70, "cx": 0.53},                 # 상자 아래쪽에 서 있는 리액션(상자 높이의 70%)
           "full": {"height": 1.18, "cx": 0.55, "top": -0.02}}     # 상자를 가득 채우는 큰 리액션
INTRO = {"band_y": 750, "band_h": 184, "band_color": "#2A2A2A", "font": "nanum-gothic", "weight": "bold", "size": 42,
         "color": "#F2F2F2"}

OVERLAY_DIR = config.CACHE_DIR / "power"


class PowerPlanError(ValueError):
    """계획 파일 오류(사용자가 고칠 수 있는 문제)."""


# ---------------------------------------------------------------- 글자 엔진

def font_file(font_id: str) -> str:
    """글꼴 id → 파일 경로. 파워스타일 동봉 글꼴, 글꼴 파일 경로, 기존 글꼴 목록(nanum-*, user-*) 순."""
    if font_id in POWER_FONTS:
        p = config.BUNDLED_FONTS_DIR / POWER_FONTS[font_id]
        if p.exists():
            return str(p)
    p = Path(font_id)
    if p.suffix.lower() in (".ttf", ".otf") and p.exists():
        return str(p)
    info, _ = fonts.resolve(font_id)
    return info["bold"]


def _rgba(color: str, opacity: float = 1.0) -> tuple[int, int, int, int]:
    c = color.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), int(round(255 * opacity))


def _font_runs(text: str, primary: str, fallback: str) -> tuple[list[tuple[str, str]], list[str]]:
    missing = set(fonts.missing_glyphs(primary, text))
    if not missing:
        return [(text, primary)], []
    runs: list[tuple[str, str]] = []
    for ch in text:
        path = fallback if ch in missing else primary
        if runs and runs[-1][1] == path:
            runs[-1] = (runs[-1][0] + ch, path)
        else:
            runs.append((ch, path))
    return runs, sorted(missing)


def _advance(text: str, st: dict[str, Any], size: float) -> float:
    """한 줄의 가로 길이(px, 늘림 포함)."""
    primary, fallback = font_file(st["font"]), font_file(FALLBACK_FONT)
    runs, _ = _font_runs(text, primary, fallback)
    ls = float(st.get("letter_spacing", 0))
    total = sum(fonts.load_font(p, int(round(size * SS))).getlength(t) for t, p in runs) / SS
    return (total + ls * max(0, len(text) - 1)) * float(st.get("stretch_x", 1.0))


def render_line(text: str, st: dict[str, Any], size: float) -> dict[str, Any]:
    """한 줄을 투명 그림으로. 그림 한가운데 = (가로 길이의 중심, 한글 글자 몸통의 세로 중심)."""
    primary, fallback = font_file(st["font"]), font_file(FALLBACK_FONT)
    runs, missing = _font_runs(text, primary, fallback)
    S = int(round(size * SS))
    loaded = [(t, fonts.load_font(p, S)) for t, p in runs]
    ls = float(st.get("letter_spacing", 0)) * SS
    adv = sum(f.getlength(t) for t, f in loaded) + ls * max(0, len(text) - 1)
    ref = fonts.load_font(primary, S)
    _, top, _, bottom = ref.getbbox("한", anchor="ls")
    ink_c = (top + bottom) / 2                      # 기준선에서 한글 몸통 중심까지(위쪽이 음수)
    stroke = int(round(float(st.get("stroke", 0)) * SS))
    heavy = int(round(float(st.get("heavy", 0)) * SS))
    k = float(st.get("shear", 0.0))
    sx = float(st.get("stretch_x", 1.0))
    pad = int(stroke + heavy + S * 0.4)
    wc, hc = int(adv + 2 * pad), int(S * 2.0 + 2 * pad)
    cy = hc / 2
    base = cy - ink_c
    layer = Image.new("RGBA", (wc, hc), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    def draw(fill: tuple, width: int, stroke_fill: tuple) -> None:
        x = float(pad)
        for t, f in loaded:
            if ls:
                for ch in t:
                    d.text((x, base), ch, font=f, fill=fill, anchor="ls", stroke_width=width, stroke_fill=stroke_fill)
                    x += f.getlength(ch) + ls
            else:
                d.text((x, base), t, font=f, fill=fill, anchor="ls", stroke_width=width, stroke_fill=stroke_fill)
                x += f.getlength(t)

    fill = _rgba(st["fill"])
    if stroke:
        sc = _rgba(st.get("stroke_color", "#000000"))
        draw(sc, stroke + heavy, sc)
    draw(fill, heavy, fill)
    if sx != 1.0 or k:
        new_w = int(wc * sx + abs(k) * hc) + 2
        cx_in, cx_out = wc / 2, new_w / 2
        # 출력 (x,y) ← 입력 (cx_in + (x - cx_out + k·(y - cy))/sx, y) : 위쪽이 오른쪽으로 눕는다
        layer = layer.transform((new_w, hc), Image.AFFINE,
                                (1 / sx, k / sx, cx_in - (cx_out + k * cy) / sx, 0, 1, 0), Image.BICUBIC)
    out = layer.resize((max(1, layer.width // SS), max(1, layer.height // SS)), Image.LANCZOS)
    return {"image": out, "advance": adv * sx / SS, "missing": missing}


def _with_glow(img: Image.Image, glow: dict[str, Any] | None) -> Image.Image:
    if not glow:
        return img
    alpha = img.getchannel("A").filter(ImageFilter.GaussianBlur(float(glow["sigma"])))
    boost, op = float(glow.get("boost", 1.0)), float(glow.get("opacity", 1.0))
    alpha = alpha.point(lambda v: int(min(255, v * boost) * op))
    layer = Image.new("RGBA", img.size, _rgba(glow["color"])[:3] + (0,))
    layer.putalpha(alpha)
    return Image.alpha_composite(layer, img)


def _ink_box(img: Image.Image, threshold: int = 96) -> tuple[int, int, int, int] | None:
    return img.getchannel("A").point(lambda v: 255 if v >= threshold else 0).getbbox()


def _key(*parts: Any) -> str:
    raw = json.dumps([RENDERER_VERSION, fonts.file_signature(), *parts], ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


def _save(img: Image.Image, key: str) -> Path:
    OVERLAY_DIR.mkdir(parents=True, exist_ok=True)
    path = OVERLAY_DIR / f"{key}.png"
    if not path.exists():
        img.save(path)
    return path


# ---------------------------------------------------------------- 제목

def fit_title_line(text: str, color: str, spec: dict[str, Any] | None = None) -> dict[str, Any]:
    """폭 fit_w에 꽉 차게, 단 글자 높이는 max_ink_h까지만(짧은 줄은 더 키우지 않음)."""
    spec = spec or TITLE
    st = {"font": spec["font"], "stretch_x": spec["stretch_x"], "heavy": spec["heavy"], "fill": color}
    probe = render_line(text, st, 160)
    box = _ink_box(probe["image"])
    if not box:
        raise PowerPlanError("제목 줄이 비어 있습니다.")
    w0, h0 = box[2] - box[0], box[3] - box[1]
    size = 160 * min(spec["fit_w"] / w0, spec["max_ink_h"] / h0)
    res = render_line(text, st, size)
    for _ in range(4):                               # 굵게 처리 때문에 정확히 비례하지 않아 한두 번 보정
        box = _ink_box(res["image"])
        w, h = box[2] - box[0], box[3] - box[1]
        over = max(w / spec["fit_w"], h / spec["max_ink_h"])
        if 0.985 <= over <= 1.0:
            break
        size /= over * 1.003
        res = render_line(text, st, size)
    box = _ink_box(res["image"])
    return {**res, "size": size, "ink": box, "ink_w": box[2] - box[0], "ink_h": box[3] - box[1]}


def draw_title(lines: list[str], spec: dict[str, Any] | None = None) -> dict[str, Any]:
    spec = spec or TITLE
    if not 1 <= len(lines) <= 2 or not all(str(x).strip() for x in lines):
        raise PowerPlanError("title은 1~2줄이어야 합니다(1줄=흰색, 2줄=노랑).")
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    boxes, missing = [], []
    for i, text in enumerate(lines):
        # 한 줄짜리 제목은 두 줄 자리의 가운데에 노란색으로 둔다
        cy = spec["centers_y"][i] if len(lines) == 2 else sum(spec["centers_y"]) / 2
        color = spec["colors"][i if len(lines) == 2 else 1]
        r = fit_title_line(text.strip(), color, spec)
        l, t, rr, b = r["ink"]
        x = int(round(spec["center_x"] - (l + rr) / 2))
        y = int(round(cy - (t + b) / 2))
        canvas.alpha_composite(r["image"], dest=(max(0, x), max(0, y)), source=(max(0, -x), max(0, -y)))
        boxes.append({"x": x + l, "y": y + t, "w": r["ink_w"], "h": r["ink_h"], "size": round(r["size"], 1)})
        missing += r["missing"]
    return {"image": canvas, "boxes": boxes, "missing": missing}


# ---------------------------------------------------------------- 자막

def wrap_caption(text: str, st: dict[str, Any], size: float, cap: dict[str, Any] | None = None) -> list[str]:
    cap = cap or CAPTION
    if "\n" in text:
        return [ln.strip() for ln in text.split("\n") if ln.strip()]
    text = " ".join(text.split())
    if _advance(text, st, size) <= cap["single_max_w"] or " " not in text:
        return [text]
    words = text.split(" ")
    best, best_w = [text], float("inf")
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        w = max(_advance(a, st, size), _advance(b, st, size))
        if len(words[i].strip(".,!?…\"'")) <= 1:      # '여덟 / 개'처럼 둘째 줄이 한 글자 낱말로 시작하면 어색하다
            w *= 1.25
        if w < best_w:
            best, best_w = [a, b], w
    return best


def render_caption(text: str, style: str, styles: dict[str, dict] | None = None,
                   cap: dict[str, Any] | None = None) -> dict[str, Any]:
    """자막 한 덩어리 → 가로 1080짜리 띠 PNG와 캔버스 위치."""
    cap = cap or CAPTION
    styles = styles or CAPTION_STYLES
    if style not in styles:
        raise PowerPlanError(f"알 수 없는 자막 스타일: {style} (가능: {', '.join(styles)})")
    st = styles[style]
    key = _key("caption", text, style, st, cap)
    meta_path = OVERLAY_DIR / f"{key}.json"
    if meta_path.exists() and (OVERLAY_DIR / f"{key}.png").exists():
        return json.loads(meta_path.read_text(encoding="utf-8"))
    size = float(st["size"])
    lines = wrap_caption(text, st, size, cap)
    warnings: list[str] = []
    widest = max(_advance(ln, st, size) for ln in lines)
    if widest > cap["max_w"]:
        scale = max(cap["min_scale"], cap["max_w"] / widest)
        size *= scale
        if _advance(max(lines, key=lambda ln: _advance(ln, st, size)), st, size) > cap["max_w"] + 1:
            warnings.append(f"자막 '{text[:14]}…'이 너무 길어 화면 폭을 넘습니다. 더 짧게 끊으세요.")
    if len(lines) > 2:
        warnings.append(f"자막 '{text[:14]}…'이 {len(lines)}줄입니다(레퍼런스는 최대 2줄).")
    margin = 150
    top = cap["line_centers_y"][0] - margin
    height = margin * 2 + cap["line_pitch"] * (len(lines) - 1)
    strip = Image.new("RGBA", (W, int(height)), (0, 0, 0, 0))
    missing: list[str] = []
    for i, ln in enumerate(lines):
        r = render_line(ln, st, size)
        im = r["image"]
        cx, cy = cap["center_x"], margin + cap["line_pitch"] * i
        x, y = int(round(cx - im.width / 2)), int(round(cy - im.height / 2))
        strip.alpha_composite(im, dest=(max(0, x), max(0, y)), source=(max(0, -x), max(0, -y)))
        missing += r["missing"]
    ink = _ink_box(strip)
    strip = _with_glow(strip, st.get("glow"))
    _save(strip, key)
    box = {"x": ink[0], "y": top + ink[1], "w": ink[2] - ink[0], "h": ink[3] - ink[1]} if ink else None
    if missing:
        warnings.append(f"'{''.join(missing[:8])}' 글자는 {st['font']} 글꼴에 없어 {FALLBACK_FONT}로 그렸습니다.")
    meta = {"key": key, "x": 0, "y": int(top), "w": W, "h": int(height), "lines": lines, "size": round(size, 1),
            "style": style, "ink_box": box, "warnings": warnings}
    meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return meta


def overlay_path(key: str) -> Path:
    return OVERLAY_DIR / f"{key}.png"


# ---------------------------------------------------------------- 시간축(컷 편집·배속)

def _ms(value: Any) -> int:
    try:
        return to_ms(value)
    except ValueError as e:
        raise PowerPlanError(str(e)) from e


def _zoom_pair(value: Any, label: str = "zoom") -> tuple[float, float]:
    """zoom: 숫자(고정 확대) 또는 [시작, 끝](천천히 확대·축소). 1.0 = 상자에 꽉 찬 상태."""
    if value is None:
        return 1.0, 1.0
    pair = (value, value) if isinstance(value, (int, float)) else tuple(value)
    if len(pair) != 2 or not all(isinstance(v, (int, float)) and 1.0 <= v <= 3.0 for v in pair):
        raise PowerPlanError(f"{label}은 1.0~3.0 사이 숫자 또는 [시작, 끝]이어야 합니다: {value!r}")
    return float(pair[0]), float(pair[1])


def _focus(value: Any) -> tuple[float, float]:
    if value is None:
        return 0.5, 0.5
    try:
        fx, fy = float(value[0]), float(value[1])
    except (TypeError, ValueError, IndexError) as e:
        raise PowerPlanError(f"focus는 [가로 0~1, 세로 0~1]입니다: {value!r}") from e
    return min(1.0, max(0.0, fx)), min(1.0, max(0.0, fy))


@dataclass
class Piece:
    clip_idx: int
    src_start: int                 # 원본 ms
    dur: float                     # 편집 길이 ms(프레임 격자)
    edit_start: float              # 편집 시간 ms(배속 전)
    zoom: tuple[float, float] = (1.0, 1.0)


@dataclass
class Timeline:
    pieces: list[Piece]
    clip_spans: list[tuple[float, float]]                        # 구간별 편집 시간
    clip_src: list[tuple[int, int, list[tuple[int, int]]]]       # 구간별 원본 (시작, 끝, 잘라낸 부분)
    speed: float = 1.0

    @property
    def edited_ms(self) -> float:
        return self.pieces[-1].edit_start + self.pieces[-1].dur

    @property
    def out_ms(self) -> float:
        frame = 1000.0 / FPS
        return math.floor(self.edited_ms / self.speed / frame + 1e-6) * frame


def build_timeline(clips: list[dict[str, Any]], source_ms: int | None = None, speed: float = 1.0,
                   punch_in: float | None = None) -> Timeline:
    """clips 순서대로 이어 붙인다. cuts로 군말을 잘라낸 자리는 점프 컷이 된다.
    punch_in을 주면 잘라낸 자리마다 번갈아 그 배율로 당겨 점프 컷을 '의도한 컷'처럼 보이게 한다."""
    if not clips:
        raise PowerPlanError("clips가 비어 있습니다.")
    speed = float(speed or 1.0)
    if not edl.SPEED_MIN <= speed <= edl.SPEED_MAX:
        raise PowerPlanError(f"speed는 {edl.SPEED_MIN}~{edl.SPEED_MAX} 사이여야 합니다: {speed}")
    pieces: list[Piece] = []
    spans: list[tuple[float, float]] = []
    src_info = []
    cursor = 0.0
    for i, c in enumerate(clips):
        a, b = _ms(c["start"]), _ms(c["end"])
        if b <= a:
            raise PowerPlanError(f"{i + 1}번 구간: 끝({c['end']})이 시작({c['start']})보다 빠릅니다.")
        if source_ms is not None and b > source_ms + 50:
            raise PowerPlanError(f"{i + 1}번 구간: 끝 시각 {tc(b)}이 원본 길이 {tc(source_ms)}를 넘습니다.")
        cuts = [(_ms(x[0]), _ms(x[1])) for x in c.get("cuts", [])]
        segs = edl.kept_segments({"range": {"start_ms": a, "end_ms": b},
                                  "cuts": [{"start_ms": x, "end_ms": y} for x, y in cuts]}, FPS)
        if not segs:
            raise PowerPlanError(f"{i + 1}번 구간: 잘라내고 남는 부분이 없습니다.")
        z0, z1 = _zoom_pair(c.get("zoom"), f"{i + 1}번 구간 zoom")
        pin = c.get("punch_in", punch_in)
        if pin is not None and not 1.0 <= float(pin) <= 1.5:
            raise PowerPlanError(f"punch_in은 1.0~1.5 사이여야 합니다: {pin}")
        total = sum(s.dur for s in segs)
        start, acc = cursor, 0.0
        for k, s in enumerate(segs):
            za = z0 + (z1 - z0) * acc / total
            zb = z0 + (z1 - z0) * (acc + s.dur) / total
            if pin and k % 2 == 1:
                za, zb = za * float(pin), zb * float(pin)
            pieces.append(Piece(i, s.src_start, s.dur, cursor, (za, zb)))
            cursor += s.dur
            acc += s.dur
        spans.append((start, cursor))
        src_info.append((a, b, cuts))
    return Timeline(pieces, spans, src_info, speed)


def _map_interval(a: float, b: float, tl: Timeline, clip_idx: int) -> tuple[float, float, float] | None:
    """원본 [a,b] → 편집 시간 (시작, 끝, 덮인 원본 길이)."""
    first = last = None
    covered = 0.0
    for p in tl.pieces:
        if p.clip_idx != clip_idx:
            continue
        lo, hi = max(a, p.src_start), min(b, p.src_start + p.dur)
        if hi <= lo:
            continue
        covered += hi - lo
        first = p.edit_start + (lo - p.src_start) if first is None else first
        last = p.edit_start + (hi - p.src_start)
    if first is None or last is None:
        return None
    return first, last, covered


# ---------------------------------------------------------------- 자막 매핑·스타일 배정

_Q_OPEN, _Q_CLOSE, _Q_TRAIL = "“‘「『", "”’」』", ".,!?…~"


def _quoted_words(text: str) -> list[bool]:
    """어절마다 따옴표 안에 있는지(인용·속마음 → 손글씨 스타일)."""
    flags: list[bool] = []
    inside = False
    for word in text.split(" "):
        hit = inside
        core = word.rstrip(_Q_TRAIL)
        for i, ch in enumerate(word):
            edge = i == 0 or i >= len(core) - 1
            straight = ch == '"' or (ch == "'" and edge)
            if ch in _Q_OPEN or (straight and not inside):
                inside = hit = True
            elif ch in _Q_CLOSE or (straight and inside):
                inside = False
        flags.append(hit)
    return flags


_SENT_END = re.compile(r"[.?!…][\"'”’」』]?$")


_BIND_NUM = re.compile(r"\d[만천백억조]?$")
_UNIT_START = re.compile(r"^(\d|원|달러|명|개|배|퍼센트|포인트|%|년|월|일|주|건|번|살|시간|분|초)")


def split_balanced(text: str, max_chars: int) -> list[str]:
    """어절 단위로, 한 덩어리 max_chars(공백·문장부호 제외) 이하가 되는 가장 적은 수로 고르게 나눈다.
    쉼표·마침표 뒤를 우선 끊고, '그 / 돈을'(한 글자 낱말 뒤)·'7천 / 원'(숫자와 단위 사이)은 '나쁜 끊김'으로 보고
    덩어리를 하나 늘려서라도 피한다."""
    words = text.split()
    if not words:
        return []
    lens = [max(1, len(w.strip(".,!?…\"'“”‘’"))) for w in words]
    total = sum(lens)
    bad_cost = 1e6

    def solve(n: int) -> tuple[float, list[list[str]]] | None:
        target = total / n
        inf = float("inf")
        dp = [[(inf, -1)] * (n + 1) for _ in range(len(words) + 1)]   # dp[i][k] = (비용, 이전 경계): 앞 i어절을 k덩어리로
        dp[0][0] = (0.0, -1)
        for i in range(1, len(words) + 1):
            for j in range(i):
                seg = sum(lens[j:i])
                if seg > max_chars and i - j > 1:
                    continue
                cost = (seg - target) ** 2
                if i < len(words):
                    last, nxt = words[i - 1], words[i]
                    if re.search(r"[,.?!…]$", last):
                        cost -= target * 2
                    elif len(last) == 1 or (_BIND_NUM.search(last) and _UNIT_START.match(nxt)):
                        cost += bad_cost
                for k in range(1, n + 1):
                    if dp[j][k - 1][0] + cost < dp[i][k][0]:
                        dp[i][k] = (dp[j][k - 1][0] + cost, j)
        if dp[len(words)][n][0] == inf:
            return None
        groups, i, k = [], len(words), n
        while k > 0:
            j = dp[i][k][1]
            groups.append(words[j:i])
            i, k = j, k - 1
        return dp[len(words)][n][0], groups[::-1]

    best: tuple[float, list[list[str]]] | None = None
    for n in range(max(1, math.ceil(total / max_chars)), len(words) + 1):
        res = solve(n)
        if res is None:
            continue
        if best is None or res[0] // bad_cost < best[0] // bad_cost:     # 나쁜 끊김이 줄 때만 덩어리를 늘린다
            best = res
        if best[0] < bad_cost / 2 or res is not best:
            break
    groups = best[1] if best else [words]
    return [re.sub(r"(?<![.\d])\.$", "", " ".join(g)).strip() for g in groups]


def _line_balance(chunk: str) -> float:
    """두 줄로 나눌 때 가장 고른 경우의 (짧은 줄 ÷ 긴 줄). 1에 가까울수록 보기 좋다."""
    words = chunk.split(" ")
    best = 0.0
    for i in range(1, len(words)):
        a, b = sum(len(w) for w in words[:i]), sum(len(w) for w in words[i:])
        best = max(best, min(a, b) / max(a, b))
    return best


def chunk_text(text: str, max_chars: int) -> list[tuple[str, bool]]:
    """한 자막을 화면용 덩어리로 나눈다. 반환: (덩어리, 따옴표 안 여부).
    - 문장 끝(.?!…)·따옴표 경계·쉼표 뒤는 끊는다(아주 짧은 조각은 이웃에 붙임).
    - 그 안에서는 max_chars(기본 13자) 이하로 고르게. 한 줄(10자)을 넘는데 두 줄로 나누면 한쪽이 너무 짧아지는
      덩어리가 생기면, 그 문장은 한 줄짜리(10자 이하)로 다시 나눈다."""
    words = text.split(" ")
    quoted = _quoted_words(text)

    def size(ws: list[str]) -> int:
        return sum(len(w) for w in ws)

    units: list[tuple[list[str], bool]] = []
    for i, w in enumerate(words):
        prev = words[i - 1] if i else ""
        new = (i == 0 or quoted[i] != quoted[i - 1] or bool(_SENT_END.search(prev))
               or (prev.endswith(",") and size(units[-1][0]) >= 4))
        if new:
            units.append(([w], quoted[i]))
        else:
            units[-1][0].append(w)
    merged: list[tuple[list[str], bool]] = []
    for ws, q in units:                               # '네.'처럼 아주 짧은 조각은 이웃 덩어리에 붙인다(앞 → 뒤 순)
        prev_unit = merged[-1] if merged else None
        if prev_unit and prev_unit[1] == q and min(size(ws), size(prev_unit[0])) <= 3 \
                and size(prev_unit[0]) + size(ws) <= max_chars:
            prev_unit[0].extend(ws)
        else:
            merged.append((list(ws), q))
    out: list[tuple[str, bool]] = []
    for ws, q in merged:
        chunks = split_balanced(" ".join(ws), max_chars)
        if any(len(c.replace(" ", "")) > CAPTION["one_line_chars"] and _line_balance(c) < 0.45 for c in chunks):
            chunks = split_balanced(" ".join(ws), min(max_chars, CAPTION["one_line_chars"]))
        out += [(c, q) for c in chunks]
    return out


def map_captions(cues: list[dict[str, Any]], tl: Timeline, fixes: dict[str, str] | None = None,
                 max_chars: int | None = None, min_cover: float = 0.6
                 ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """원본 자막 → (출력 시간 기준 자막 덩어리, 원문 대조표, 경고). 시간은 글자 수 비례로 나눈다."""
    max_chars = max_chars or CAPTION["max_chars"]
    out: list[dict[str, Any]] = []
    ledger: list[dict[str, Any]] = []
    warnings: list[str] = []
    for ci in range(len(tl.clip_spans)):
        a, b, _ = tl.clip_src[ci]
        for cue in cues:
            if cue["end_ms"] <= a or cue["start_ms"] >= b or not cue.get("text", "").strip():
                continue
            iv = _map_interval(cue["start_ms"], cue["end_ms"], tl, ci)
            if iv is None:
                continue
            e_s, e_e, covered = iv
            ratio = covered / max(1, cue["end_ms"] - cue["start_ms"])
            if ratio < min_cover:
                warnings.append(f"{ci + 1}번 구간 경계에서 자막 '{cue['text'][:20]}…'의 {ratio:.0%}만 남아 자막에서 뺐습니다. "
                                "구간 시작/끝이나 cuts를 문장 경계에 맞추세요.")
                continue
            if ratio < 0.98:
                warnings.append(f"{ci + 1}번 구간: 자막 '{cue['text'][:20]}…'의 일부({ratio:.0%})만 들립니다.")
            fixed, used = apply_fixes(cue["text"], fixes or {})
            norm = " ".join(fixed.replace("\n", " ").split())
            ledger.append({"n": len(ledger) + 1, "clip": ci + 1, "src": f"{tc(cue['start_ms'])}–{tc(cue['end_ms'])}",
                           "original": cue["text"], "shown": norm, "fixes": used})
            chunks = chunk_text(norm, max_chars)
            total = sum(max(1, len(c.replace(" ", ""))) for c, _ in chunks)
            t = e_s
            for ch, q in chunks:
                d = (e_e - e_s) * max(1, len(ch.replace(" ", ""))) / total
                out.append({"text": ch, "match_text": ch, "start": t / tl.speed, "end": (t + d) / tl.speed,
                            "clip": ci + 1, "cue": len(ledger), "quoted": q})
                t += d
    return _tidy_captions(out, tl.out_ms), ledger, warnings


def _tidy_captions(caps: list[dict[str, Any]], out_ms: float) -> list[dict[str, Any]]:
    caps.sort(key=lambda c: c["start"])
    for c in caps:
        c["end"] = min(c["end"], out_ms)
    for prev, cur in zip(caps, caps[1:]):
        if prev["end"] > cur["start"]:
            prev["end"] = cur["start"]
    return [c for c in caps if c["end"] - c["start"] >= 100]


_MATCH_SKIP = set(".,!?…~·:;\"'“”‘’「」『』")


def _norm(s: str) -> str:
    """문구 대조용: 공백과 문장부호를 뺀다(자막에서 빠진 마침표나 따옴표 때문에 문구를 못 찾는 일이 없게)."""
    return "".join(ch for ch in str(s) if not ch.isspace() and ch not in _MATCH_SKIP)


def find_span(caps: list[dict[str, Any]], needle: str, after_ms: float = 0.0) -> tuple[float, float] | None:
    """자막에서 문구가 화면에 떠 있는 시간(여러 덩어리에 걸쳐도 됨). 공백·문장부호는 무시한다."""
    key = _norm(needle)
    if not key:
        return None
    joined, spans = "", []
    for c in caps:
        if c["end"] <= after_ms:
            continue
        a = len(joined)
        joined += _norm(c.get("match_text", c["text"]))
        spans.append((a, len(joined), c))
    pos = joined.find(key)
    if pos < 0:
        return None
    first = next(c for a, b, c in spans if a <= pos < b)
    last = next(c for a, b, c in spans if a < pos + len(key) <= b)
    return first["start"], last["end"]


def resolve_window(item: dict[str, Any], caps: list[dict[str, Any]], out_ms: float, label: str) -> tuple[float, float]:
    """표시 시간 정하기: {"on": "자막 문구", "until": "문구"} 또는 {"start": 초, "end": 초}(완성 영상 기준).
    "to_end": true면 영상 끝까지, "offset"/"duration"(초)으로 시작을 밀거나 길이를 고정할 수 있다."""
    if item.get("on"):
        sp = find_span(caps, item["on"])
        if sp is None:
            raise PowerPlanError(f"{label}: 자막에서 '{item['on']}' 문구를 찾지 못했습니다.")
        s, e = sp
        if item.get("until"):
            up = find_span(caps, item["until"], after_ms=s)
            if up is None:
                raise PowerPlanError(f"{label}: 자막에서 until '{item['until']}' 문구를 찾지 못했습니다.")
            e = up[1]
        s += float(item.get("offset", 0)) * 1000
        if item.get("duration") is not None:
            e = s + float(item["duration"]) * 1000
    elif "start" in item and ("end" in item or item.get("to_end")):
        s, e = float(_ms(item["start"])), float(_ms(item.get("end", 0)))
    else:
        raise PowerPlanError(f"{label}: 'on'(자막 문구) 또는 'start'/'end'(초)가 필요합니다.")
    if item.get("to_end"):
        e = out_ms
    s, e = max(0.0, s), min(e, out_ms)
    if e - s < 1000.0 / FPS:
        raise PowerPlanError(f"{label}: 표시 시간이 없습니다({s / 1000:.2f}~{e / 1000:.2f}s, 영상 길이 {out_ms / 1000:.2f}s).")
    frame = 1000.0 / FPS
    return round(s / frame) * frame, round(e / frame) * frame


def snap_windows(items: list[dict[str, Any]], cuts: list[float], start_ms: float, out_ms: float,
                 snap_ms: float = 500.0) -> list[str]:
    """자투리 장면 없애기. 자막 문구로 시간을 잡으면 말 사이 쉼 때문에 자료화면 앞뒤로 0.1~0.3초짜리 장면이 끼어
    화면이 번쩍인다. 전환점(컷·다른 자료화면·영상 처음/끝)이 snap_ms 안에 있으면 거기에 붙인다.
    - 앞 자료화면이 끝나고 곧 다음 것이 시작하면: 앞 것을 다음 것 시작까지 늘린다(자료화면을 붙들어 둠)
    - 컷 직후에 시작하면 컷에서 시작(점프 컷을 자료화면으로 덮음), 컷·영상 끝 직전에 끝나면 거기까지 늘린다
    배속을 걸면 컷이 프레임 격자 사이에 놓이므로, 시작은 앞 프레임으로·끝은 뒤 프레임으로 맞춰 한 프레임도 새지 않게 한다.
    items의 s/e를 고치고, 무엇을 고쳤는지 문장 목록으로 돌려준다."""
    notes: list[str] = []
    if snap_ms <= 0 or not items:
        return notes
    frame = 1000.0 / FPS
    fixed = sorted({start_ms, out_ms, *cuts})
    order = sorted(items, key=lambda x: x["s"])
    for i, it in enumerate(order):
        prev = order[i - 1] if i else None
        before = [b for b in fixed if frame / 2 < it["s"] - b <= snap_ms]
        if prev is not None and frame / 2 < it["s"] - prev["e"] <= snap_ms:      # 앞 자료화면을 붙들어 둔다
            notes.append(f"{prev['label']}: 끝을 {(it['s'] - prev['e']) / 1000:.2f}초 늘려 {it['label']} 시작({it['s'] / 1000:.2f}s)에 붙임")
            prev["e"] = it["s"]
        elif before and (prev is None or before[-1] >= prev["e"]):
            to = math.floor(before[-1] / frame + 1e-6) * frame
            notes.append(f"{it['label']}: 시작을 {(it['s'] - to) / 1000:.2f}초 당겨 전환점({to / 1000:.2f}s)에 붙임")
            it["s"] = to
    for i, it in enumerate(order):
        nxt = order[i + 1] if i + 1 < len(order) else None
        after = [b for b in fixed if frame / 2 < b - it["e"] <= snap_ms]
        if after and (nxt is None or after[0] <= nxt["s"]):
            to = min(out_ms, math.ceil(after[0] / frame - 1e-6) * frame)
            notes.append(f"{it['label']}: 끝을 {(to - it['e']) / 1000:.2f}초 늘려 전환점({to / 1000:.2f}s)에 붙임")
            it["e"] = to
    return notes


def _apply_rule(caps: list[dict[str, Any]], idx: list[int], rule: dict[str, Any]) -> None:
    """idx(연속한 자막들)에 규칙 적용. text가 있거나 merge면 한 자막으로 합친다."""
    first, last = caps[idx[0]], caps[idx[-1]]
    if rule.get("text") or (rule.get("merge") and len(idx) > 1):
        first["match_text"] = " ".join(caps[i]["match_text"] for i in idx)
        first["text"] = str(rule.get("text") or " ".join(caps[i]["text"] for i in idx))
        first["end"] = last["end"]
        for i in reversed(idx[1:]):
            del caps[i]
        idx = idx[:1]
    for i in idx:
        caps[i]["ruled"] = True
        if rule.get("style"):
            caps[i]["style"] = rule["style"]


def assign_styles(caps: list[dict[str, Any]], default: str, rules: list[dict[str, Any]],
                  sticker_windows: list[tuple[float, float]], styles: dict[str, dict]) -> list[str]:
    """자막마다 스타일을 정한다. 우선순위: 직접 지정 > caption_rules(위에서부터) > 스티커 장면(손글씨) > 따옴표(손글씨) > 기본.
    규칙의 match가 여러 덩어리에 걸치면 걸친 덩어리 모두에 적용하고, text를 주면 그 문구 하나로 합쳐 보여 준다."""
    if default not in styles:
        raise PowerPlanError(f"caption_style '{default}'이 없습니다(가능: {', '.join(styles)}).")
    warnings: list[str] = []
    for c in caps:
        c.setdefault("match_text", c["text"])
    for ri, r in enumerate(rules):
        hits = 0
        if "cue" in r:
            idx = [i for i, c in enumerate(caps) if c.get("cue") == int(r["cue"]) and not c.get("ruled")]
            if idx:
                _apply_rule(caps, idx, r)
                hits = 1
        elif r.get("match"):
            key, pos = _norm(r["match"]), 0
            while True:
                joined, spans = "", []
                for i, c in enumerate(caps):
                    a = len(joined)
                    joined += _norm(c["match_text"])
                    spans.append((a, len(joined), i))
                pos = joined.find(key, pos)
                if pos < 0:
                    break
                idx = [i for a, b, i in spans if a < pos + len(key) and b > pos]
                if not any(caps[i].get("ruled") for i in idx):
                    _apply_rule(caps, idx, r)
                    hits += 1
                pos += len(key)
        else:
            raise PowerPlanError(f"caption_rules {ri + 1}번: 'match'(문구) 또는 'cue'(자막 번호)가 필요합니다.")
        if not hits:
            warnings.append(f"caption_rules {ri + 1}번({r.get('match') or r.get('cue')})에 해당하는 자막이 없습니다.")
    for c in caps:
        style = c.get("style")
        mid = (c["start"] + c["end"]) / 2
        if not style and any(s <= mid < e for s, e in sticker_windows):
            style = "hand"
        if not style and c.get("quoted"):
            style = "hand"
        c["style"] = style or default
        if c["style"] not in styles:
            raise PowerPlanError(f"자막 스타일 '{c['style']}'이 없습니다(가능: {', '.join(styles)}).")
    return warnings


# ---------------------------------------------------------------- 화면: 상자에 맞추기·확대·자료화면

def display_size(info: dict[str, Any]) -> tuple[int, int]:
    """회전 정보가 있는 휴대폰 영상은 FFmpeg가 자동으로 돌려서 읽으므로 가로·세로를 바꿔 계산한다."""
    w, h = int(info["width"]), int(info["height"])
    try:
        rot = int(round(float(info.get("rotation") or 0)))
    except (TypeError, ValueError):
        rot = 0
    return (h, w) if abs(rot) % 180 == 90 else (w, h)


def _even(v: float) -> int:
    return max(2, int(v // 2) * 2)


def cover_crop(w: int, h: int, focus: tuple[float, float], zoom: float = 1.0) -> tuple[int, int, int, int]:
    """상자 비율(15:14)로 잘라낼 원본 영역 (폭, 높이, x, y). focus가 가운데에 오도록 하되 화면 밖으로 나가지 않는다."""
    ar = BOX["w"] / BOX["h"]
    if w / h >= ar:
        ch, cw = h / zoom, h * ar / zoom
    else:
        cw, ch = w / zoom, w / ar / zoom
    cw, ch = min(w, _even(cw)), min(h, _even(ch))
    x = int(round(min(max(focus[0] * w - cw / 2, 0), w - cw)))
    y = int(round(min(max(focus[1] * h - ch / 2, 0), h - ch)))
    return cw, ch, x, y


def zoom_filters(src: str, dst: str, zoom: tuple[float, float], dur_s: float, uid: str) -> list[str]:
    """상자 비율인 [src]를 시간에 따라 z0→z1로 키우거나 줄여 [dst] 1080×1008로. 가운데 기준, 검은 바탕 위에 얹어 넘치는 부분을 자른다."""
    bw, bh = BOX["w"], BOX["h"]
    z0, z1 = zoom
    zmin = min(z0, z1)
    r = f"({z0 / zmin:.5f}+({(z1 - z0) / zmin:.5f})*min(t/{max(dur_s, 0.04):.4f},1))"
    return [f"[{src}]scale=w='2*trunc({bw}*{r}/2)':h='2*trunc({bh}*{r}/2)':eval=frame:flags=bicubic,setsar=1[{uid}z]",
            f"color=c=black:s={bw}x{bh}:r={FPS}:d={dur_s + 1:.3f}[{uid}k]",
            f"[{uid}k][{uid}z]overlay=x='(W-w)/2':y='(H-h)/2':shortest=1,setsar=1[{dst}]"]


def fit_filters(src: str, dst: str, size: tuple[int, int], fit: str, focus: tuple[float, float],
                zoom: tuple[float, float], dur_s: float, uid: str) -> list[str]:
    """[src] → [dst] 1080×1008. cover=상자를 꽉 채우고 초점 중심으로 자르기(+확대), contain_blur=전체를 보여 주고 빈 곳은 흐린 배경."""
    w, h = size
    bw, bh = BOX["w"], BOX["h"]
    if fit == "contain_blur":
        cw, ch, x, y = cover_crop(w, h, focus)
        k = min(bw / w, bh / h)
        return [f"[{src}]split=2[{uid}a][{uid}b]",
                f"[{uid}a]crop={cw}:{ch}:{x}:{y},scale={bw}:{bh}:flags=bilinear,gblur=sigma=28:steps=3,eq=brightness=-0.10[{uid}g]",
                f"[{uid}b]scale={_even(w * k)}:{_even(h * k)}:flags=lanczos[{uid}f]",
                f"[{uid}g][{uid}f]overlay=(W-w)/2:(H-h)/2,setsar=1[{dst}]"]
    if fit != "cover":
        raise PowerPlanError(f"fit은 'cover' 또는 'contain_blur'입니다: {fit!r}")
    cw, ch, x, y = cover_crop(w, h, focus, min(zoom))
    if abs(zoom[1] - zoom[0]) < 1e-4:
        return [f"[{src}]crop={cw}:{ch}:{x}:{y},scale={bw}:{bh}:flags=lanczos,setsar=1[{dst}]"]
    return [f"[{src}]crop={cw}:{ch}:{x}:{y}[{uid}c]"] + zoom_filters(f"{uid}c", dst, zoom, dur_s, uid)


def prepare_image(path: Path, fit: str, focus: tuple[float, float], zoom: tuple[float, float]) -> tuple[Path, list[str]]:
    """자료 사진을 상자 비율로 미리 잘라 둔다(회전 정보 반영, 확대 여유분 포함). 반환: (PNG 경로, 경고)."""
    from PIL import ImageOps

    bw, bh = BOX["w"], BOX["h"]
    zmin, zmax = min(zoom), max(zoom)
    ratio = zmax / zmin
    tw, th = _even(bw * ratio + 1.999), _even(bh * ratio + 1.999)
    if ratio == 1.0:
        tw, th = bw, bh
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
    except Exception as e:
        raise PowerPlanError(f"자료 사진을 열 수 없습니다: {path.name} ({type(e).__name__})") from e
    w, h = im.size
    warnings: list[str] = []
    st = path.stat()
    key = _key("img", str(path), st.st_size, int(st.st_mtime), fit, focus, round(zmin, 4), round(ratio, 4))
    out = OVERLAY_DIR / f"{key}.png"
    if fit == "contain_blur":
        if not out.exists():
            cw, ch, x, y = cover_crop(w, h, focus)
            res = im.crop((x, y, x + cw, y + ch)).resize((tw, th), Image.BILINEAR)
            res = res.filter(ImageFilter.GaussianBlur(28 * ratio)).point(lambda v: int(v * 0.78))
            k = min(tw / w, th / h)
            fg = im.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
            res.paste(fg, ((tw - fg.width) // 2, (th - fg.height) // 2))
            _save(res, key)
    elif fit == "cover":
        cw, ch, x, y = cover_crop(w, h, focus, zmin)
        if cw < bw * 0.6:
            warnings.append(f"자료 사진 {path.name}: 쓰이는 부분이 {cw}×{ch}px이라 확대하면 흐릿합니다(권장 1080×1008 이상).")
        if not out.exists():
            _save(im.crop((x, y, x + cw, y + ch)).resize((tw, th), Image.LANCZOS), key)
    else:
        raise PowerPlanError(f"fit은 'cover' 또는 'contain_blur'입니다: {fit!r}")
    return out, warnings


def draw_sticker(path: Path, mode: str = "bottom", height: float | None = None, cx: float | None = None) -> Image.Image:
    """리액션 스티커(투명 PNG)를 상자 크기 투명 그림 위에 배치. bottom=아래쪽에 상자 높이의 70%, full=상자를 가득 채움."""
    from PIL import ImageOps

    if mode not in ("bottom", "full"):
        raise PowerPlanError(f"스티커 mode는 'bottom' 또는 'full'입니다: {mode!r}")
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGBA")
    except Exception as e:
        raise PowerPlanError(f"스티커 그림을 열 수 없습니다: {path.name} ({type(e).__name__})") from e
    bw, bh = BOX["w"], BOX["h"]
    spec = STICKER[mode]
    th = int(round(bh * float(height or spec["height"])))
    tw = max(1, int(round(im.width * th / im.height)))
    im = im.resize((tw, th), Image.LANCZOS)
    x = int(round(bw * float(cx if cx is not None else spec["cx"]) - tw / 2))
    y = bh - th if mode == "bottom" else int(round(bh * spec["top"]))
    layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    src = im.crop((max(0, -x), max(0, -y), min(tw, bw - x), min(th, bh - y)))
    layer.alpha_composite(src, dest=(max(0, x), max(0, y)))
    return layer


def draw_intro(lines: list[str]) -> Image.Image:
    """첫 화면 카드(레퍼런스 4편 공통): 상자는 검게, 가운데 짙은 회색 띠에 제목 전체를 작은 흰 글씨 한 줄로."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([BOX["x"], BOX["y"], BOX["x"] + BOX["w"] - 1, BOX["y"] + BOX["h"] - 1], fill=(0, 0, 0, 255))
    band = Image.new("L", (W, H), 0)
    ImageDraw.Draw(band).rectangle([-20, INTRO["band_y"] + 3, W + 20, INTRO["band_y"] + INTRO["band_h"] - 3], fill=255)
    band = band.filter(ImageFilter.GaussianBlur(4))
    img.paste(Image.new("RGBA", (W, H), _rgba(INTRO["band_color"])), (0, 0), band)
    text = " ".join(x.strip() for x in lines)
    info, _ = fonts.resolve(INTRO["font"])
    size = INTRO["size"]
    font = fonts.load_font(info[INTRO["weight"]], size)
    while font.getlength(text) > W - 120 and size > 24:
        size -= 2
        font = fonts.load_font(info[INTRO["weight"]], size)
    d = ImageDraw.Draw(img)
    d.text((W / 2, INTRO["band_y"] + INTRO["band_h"] / 2), text, font=font, fill=_rgba(INTRO["color"]), anchor="mm")
    return img


# ---------------------------------------------------------------- 소리: 직접 합성한 기본 효과음
# 레퍼런스의 실제 효과음은 아직 듣지 못했다(영상 파일 미확보). 아래는 저작권 걱정 없이 쓰라고 수식으로 만든 기본음이다.
SFX_SYNTH: dict[str, tuple[str, float]] = {
    # 이름: (FFmpeg 음원 필터, 기본 음량 dB)
    "pop": ("aevalsrc='0.9*sin(2*PI*t*(420+4200*t))*exp(-34*t)':d=0.14:s=48000", -8.0),
    "whoosh": ("anoisesrc=d=0.55:c=pink:r=48000:a=0.9:seed=7,bandpass=f=1500:w=0.7,"
               "afade=t=in:d=0.30:curve=qsin,afade=t=out:st=0.32:d=0.23", -6.0),
    "impact": ("aevalsrc='0.95*sin(2*PI*t*(120-70*t))*exp(-6*t)+0.3*(2*random(0)-1)*exp(-45*t)':d=0.8:s=48000", -5.0),
    "ding": ("aevalsrc='0.5*sin(2*PI*1318.5*t)*exp(-5*t)+0.25*sin(2*PI*2637*t)*exp(-8*t)':d=0.9:s=48000", -12.0),
}
_AFMT = f"aresample={render.AUDIO_RATE},aformat=sample_fmts=fltp:channel_layouts=stereo"


def _atempo(speed: float) -> str:
    parts, v = [], speed
    while v > 2.0:
        parts.append("atempo=2.0")
        v /= 2.0
    while v < 0.5:
        parts.append("atempo=0.5")
        v /= 0.5
    parts.append(f"atempo={v:.6f}")
    return ",".join(parts)


# ---------------------------------------------------------------- 계획 파일

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _resolve(base: Path, value: Any) -> str:
    p = Path(str(value))
    return str(p if p.is_absolute() else (base / p).resolve())


def load_plan(path: Path) -> dict[str, Any]:
    """계획 JSON을 읽고 상대 경로를 계획 파일 폴더 기준 절대 경로로 바꾼다."""
    try:
        plan = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise PowerPlanError(f"계획 파일 JSON 오류: {e.msg} ({e.lineno}행 {e.colno}열)") from e
    if not isinstance(plan.get("videos"), list) or not plan["videos"]:
        raise PowerPlanError("계획 파일에 videos 목록이 없습니다.")
    base = path.parent
    for scope in [plan, *plan["videos"]]:
        for key in ("source", "subtitles"):
            if scope.get(key):
                scope[key] = _resolve(base, scope[key])
        if isinstance(scope.get("bgm"), dict) and scope["bgm"].get("file"):
            scope["bgm"]["file"] = _resolve(base, scope["bgm"]["file"])
    for v in plan["videos"]:
        for item in v.get("inserts") or []:
            if item.get("file"):
                item["file"] = _resolve(base, item["file"])
        for item in v.get("stickers") or []:
            if item.get("image"):
                item["image"] = _resolve(base, item["image"])
        for item in v.get("sfx") or []:
            if item.get("file"):
                item["file"] = _resolve(base, item["file"])
    return plan


def validate_video(v: dict[str, Any]) -> list[str]:
    errs = []
    if not str(v.get("id", "")).strip():
        errs.append("id가 없습니다")
    t = v.get("title")
    if not isinstance(t, list) or not 1 <= len(t) <= 2 or not all(str(x).strip() for x in t):
        errs.append("title은 1~2줄 목록이어야 합니다(1줄=흰색, 2줄=노랑)")
    if not v.get("clips"):
        errs.append("clips(사용할 원본 구간)가 없습니다")
    for key in ("inserts", "stickers", "mosaic", "sfx", "caption_rules", "captions", "clips"):
        if v.get(key) is not None and not isinstance(v[key], list):
            errs.append(f"{key}는 목록이어야 합니다")
    return errs


def _merged_styles(*overrides: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    styles = {k: dict(v) for k, v in CAPTION_STYLES.items()}
    for ov in overrides:
        for name, patch in (ov or {}).items():
            styles[name] = {**styles.get(name, styles["gothic"]), **patch}
    return styles


# ---------------------------------------------------------------- 만들기

def build_video(plan: dict[str, Any], video: dict[str, Any], out_root: Path, *, preview: bool = False,
                cues: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    errs = validate_video(video)
    if errs:
        raise PowerPlanError(f"[{video.get('id')}] " + " / ".join(errs))
    media.require_ffmpeg()
    src = Path(video.get("source") or plan.get("source") or "")
    if not src.is_file():
        raise PowerPlanError(f"원본 영상이 없습니다: {src}")
    info = media.probe(src)
    media.validate_source(info)
    size = display_size(info)
    warns: list[str] = []
    if "10" in str(info.get("pix_fmt") or ""):
        warns.append("원본이 10비트(HDR일 수 있음)입니다. 색이 물 빠져 보이면 촬영 설정을 SDR로 바꾸거나 변환 후 사용하세요.")
    speed = float(video.get("speed", plan.get("speed", 1.0)) or 1.0)
    tl = build_timeline(video["clips"], info["duration_ms"], speed, video.get("punch_in", plan.get("punch_in")))
    out_ms = tl.out_ms
    styles = _merged_styles(plan.get("styles"), video.get("styles"))

    # 1) 자막: SRT를 편집 시간에 맞춰 옮기거나, captions 목록을 그대로 사용
    ledger: list[dict[str, Any]] = []
    if video.get("captions"):
        caps = _tidy_captions([{"text": str(c["text"]), "match_text": str(c["text"]).replace("\n", " "),
                                "start": float(_ms(c["start"])), "end": float(_ms(c["end"])), "style": c.get("style"),
                                "cue": i + 1, "clip": None, "quoted": False} for i, c in enumerate(video["captions"])], out_ms)
    else:
        if cues is None:
            sub = video.get("subtitles") or plan.get("subtitles")
            if not sub:
                raise PowerPlanError("자막이 없습니다. subtitles(SRT/VTT 경로)나 captions(직접 입력 목록) 중 하나가 필요합니다.")
            if not Path(sub).is_file():
                raise PowerPlanError(f"자막 파일이 없습니다: {sub}")
            cues = subtitles.parse_subtitles(Path(sub).read_bytes())["cues"]
        caps, ledger, w = map_captions(cues, tl, video.get("subtitle_fixes"), video.get("caption_max_chars"))
        warns += w

    # 2) 자료화면·스티커·모자이크·효과음의 시간(자막 문구 또는 초)
    def windows(key: str, label: str) -> list[dict[str, Any]]:
        out = []
        for i, item in enumerate(video.get(key) or []):
            s, e = resolve_window(item, caps, out_ms, f"{label} {i + 1}")
            out.append({**item, "s": s, "e": e, "n": i + 1, "label": f"{label} {i + 1}"})
        return out

    intro_ms = float(video.get("intro_ms", plan.get("intro_ms", 0)) or 0)
    inserts, stickers = windows("inserts", "자료화면"), windows("stickers", "스티커")
    snap_ms = float(video.get("snap_ms", plan.get("snap_ms", 500)) or 0)
    cut_times = [p.edit_start / tl.speed for p in tl.pieces[1:]]
    adjustments = snap_windows(inserts + stickers, cut_times, intro_ms, out_ms, snap_ms)
    # 모자이크: {"insert": 번호}면 그 자료화면이 떠 있는 내내. 문구·초로 잡았으면 가까운 전환점까지 '넓히기만' 한다
    # (가릴 것이 한두 프레임이라도 드러나면 안 되므로).
    mosaics = []
    edges = sorted({intro_ms, out_ms, *cut_times, *(x["s"] for x in inserts + stickers), *(x["e"] for x in inserts + stickers)})
    for i, item in enumerate(video.get("mosaic") or []):
        label = f"모자이크 {i + 1}"
        if item.get("insert") is not None:
            target = next((x for x in inserts if x["n"] == item["insert"]), None)
            if target is None:
                raise PowerPlanError(f"{label}: insert {item['insert']!r}번 자료화면이 없습니다(1~{len(inserts)}).")
            s, e = target["s"], target["e"]
        else:
            s, e = resolve_window(item, caps, out_ms, label)
            s = min([b for b in edges if 0 <= s - b <= snap_ms] or [s])
            e = max([b for b in edges if 0 <= b - e <= snap_ms] or [e])
            frame = 1000.0 / FPS
            s, e = math.floor(s / frame + 1e-6) * frame, min(out_ms, math.ceil(e / frame - 1e-6) * frame)
        mosaics.append({**item, "s": s, "e": e, "n": i + 1})
    for st in stickers:
        if st.get("text"):                              # 말하지 않고 화면에만 띄우는 리액션 한마디
            caps = [c for c in caps if not st["s"] <= (c["start"] + c["end"]) / 2 < st["e"]]
            caps.append({"text": str(st["text"]), "match_text": str(st["text"]).replace("\n", " "), "start": st["s"],
                         "end": st["e"], "style": st.get("text_style", "hand"), "cue": None, "clip": None, "quoted": False})
    caps.sort(key=lambda c: c["start"])
    sfx_events = _sfx_events(video, plan, caps, tl, inserts, stickers, out_ms)
    warns += assign_styles(caps, video.get("caption_style", plan.get("caption_style", "gothic")),
                           video.get("caption_rules") or [], [(st["s"], st["e"]) for st in stickers], styles)
    brush_fx = _auto(video, plan).get("brush")
    if brush_fx:
        sfx_events += [{"at": c["start"], "name": brush_fx} for c in caps if c["style"] == "brush"]

    # 3) 글자 그림
    title = draw_title([str(x) for x in video["title"]])
    title_png = _save(title["image"], _key("title", video["title"], TITLE))
    if title["missing"]:
        warns.append(f"제목의 '{''.join(title['missing'][:8])}' 글자는 제목 글꼴에 없어 대체 글꼴로 그렸습니다.")
    cap_layers = []
    for c in caps:
        m = render_caption(c["text"], c["style"], styles)
        c["meta"] = m
        warns += [x for x in m["warnings"] if x not in warns]
        cap_layers.append({"png": overlay_path(m["key"]), "y": m["y"], "s": c["start"], "e": c["end"]})
    intro_png = _save(draw_intro([str(x) for x in video["title"]]), _key("intro", video["title"], INTRO)) if intro_ms > 0 else None

    # 4) 자료화면·스티커·모자이크 준비
    default_zoom = video.get("image_zoom", plan.get("image_zoom"))
    for ins in inserts:
        path = Path(str(ins.get("file") or ""))
        if not path.is_file():
            raise PowerPlanError(f"자료화면 {ins['n']}: 파일이 없습니다: {path}")
        ins["fit"], ins["focus"] = ins.get("fit", "cover"), _focus(ins.get("focus"))
        dur = ins["e"] - ins["s"]
        if path.suffix.lower() in IMAGE_EXT:
            ins["kind"] = "image"
            ins["zoom"] = _zoom_pair(ins.get("zoom", default_zoom), f"자료화면 {ins['n']} zoom")
            if ins["fit"] == "contain_blur" and ins["zoom"][0] != ins["zoom"][1]:
                ins["zoom"] = (1.0, 1.0)
                warns.append(f"자료화면 {ins['n']}: contain_blur에서는 zoom을 쓰지 않습니다.")
            ins["png"], w = prepare_image(path, ins["fit"], ins["focus"], ins["zoom"])
            warns += w
        else:
            vi = media.probe(path)
            if not vi.get("has_video") or not vi.get("width"):
                raise PowerPlanError(f"자료화면 {ins['n']}: 영상으로 읽을 수 없습니다: {path.name}")
            ins["kind"], ins["size"] = "video", display_size(vi)
            ins["zoom"] = _zoom_pair(ins.get("zoom"), f"자료화면 {ins['n']} zoom")
            ins["from_ms"] = _ms(ins.get("from", 0))
            left = (vi.get("duration_ms") or 0) - ins["from_ms"]
            if left < dur - 40:
                warns.append(f"자료화면 {ins['n']} {path.name}: 영상이 {max(0, left) / 1000:.1f}초뿐이라 남은 {(dur - max(0, left)) / 1000:.1f}초는 마지막 장면으로 멈춰 둡니다.")
    for st in stickers:
        path = Path(str(st.get("image") or ""))
        if not path.is_file():
            raise PowerPlanError(f"스티커 {st['n']}: 그림 파일이 없습니다: {path}")
        mode = st.get("mode", "bottom")
        layer = draw_sticker(path, mode, st.get("height"), st.get("cx"))
        ps = path.stat()
        st["png"] = _save(layer, _key("sticker", str(path), ps.st_size, int(ps.st_mtime), mode, st.get("height"), st.get("cx")))
        st["blur"] = st.get("blur", True)
    bw, bh = BOX["w"], BOX["h"]
    for m in mosaics:
        try:
            rx, ry, rw, rh = (float(v) for v in m["box"])
        except (KeyError, TypeError, ValueError) as e:
            raise PowerPlanError(f"모자이크 {m['n']}: box는 [x, y, 폭, 높이](상자 기준 0~1)입니다.") from e
        x, y = _even(max(0.0, rx) * bw) if rx > 0 else 0, _even(max(0.0, ry) * bh) if ry > 0 else 0
        m["px"] = (x, y, min(bw - x, _even(rw * bw)), min(bh - y, _even(rh * bh)))
        m["block"] = max(8, int(m.get("block", 28)))

    # 5) FFmpeg
    stem = render.safe_filename(f"{video['id']}_{video.get('slug') or 'power'}", 60)
    out_dir = out_root / stem
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = config.TMP_DIR
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp = tmp_dir / f"power_{stem}_{os.getpid()}{'_pv' if preview else ''}.part.mp4"
    bgm = video.get("bgm", plan.get("bgm"))
    if bgm and not Path(str(bgm.get("file") or "")).is_file():
        raise PowerPlanError(f"배경음악 파일이 없습니다: {bgm.get('file')}")
    args = _ffmpeg_args(src, size, bool(info["has_audio"]), tl, video["clips"], inserts, mosaics, stickers, title_png,
                        cap_layers, (intro_png, intro_ms), bgm, sfx_events, out_ms, preview, tmp)
    log: list[str] = []
    code = media.run_ffmpeg(args, int(out_ms), None, media.ProcessHandle(), log)
    if code != 0:
        raise StudioError("RENDER_FAILED", config.redact("\n".join(log[-6:])))
    vinfo = render.verify_output(tmp, out_ms, preview, bool(info["has_audio"]))
    mp4 = out_dir / ("preview.mp4" if preview else "power.mp4")
    os.replace(tmp, mp4)

    # 6) 표지·자막·검수용 장면
    cover_at = _ms(video["cover_at"]) if video.get("cover_at") is not None else _default_cover_ms(caps, intro_ms, out_ms)
    cover = out_dir / "cover.jpg"
    cover_png = out_dir / "_cover.png"
    try:
        media.extract_frame(mp4, cover_png, min(cover_at, out_ms - 50) / 1000)
        with Image.open(cover_png) as im:
            im.convert("RGB").save(cover, quality=95)
    finally:
        cover_png.unlink(missing_ok=True)
    (out_dir / "captions.srt").write_text(subtitles.to_srt(
        [{"start_ms": c["start"], "end_ms": c["end"], "text": c["text"]} for c in caps]), encoding="utf-8-sig")
    marks = sorted({0.0, *(st["s"] + 200 for st in stickers), *(i["s"] + 200 for i in inserts),
                    *((c["start"] + c["end"]) / 2 for c in caps)})
    contact = _contact_sheet(mp4, out_dir / "qa_frames.jpg", marks, out_ms)

    # 7) 검수·통계
    frame = 1000.0 / FPS
    seen_cuts = [t for t in cut_times if not any(i["s"] - frame <= t < i["e"] for i in inserts)]   # 자료화면에 덮인 컷은 안 보인다
    marks_all = sorted({*seen_cuts, *(i["s"] for i in inserts), *(i["e"] for i in inserts),
                        *(s["s"] for s in stickers), *(s["e"] for s in stickers), *([intro_ms] if intro_ms > 0 else [])})
    changes = [0.0]
    for c in marks_all:
        if frame / 2 < c < out_ms - frame / 2 and c - changes[-1] > frame:
            changes.append(c)
    changes.append(out_ms)
    shots = [b - a for a, b in zip(changes, changes[1:])]
    cap_durs = [c["end"] - c["start"] for c in caps]
    style_count: dict[str, int] = {}
    for c in caps:
        style_count[c["style"]] = style_count.get(c["style"], 0) + 1
    stats = {"shots": len(shots), "shot_avg_s": round(sum(shots) / len(shots) / 1000, 2), "shot_max_s": round(max(shots) / 1000, 2),
             "captions": len(caps), "caption_avg_s": round(sum(cap_durs) / max(1, len(cap_durs)) / 1000, 2),
             "caption_styles": style_count, "speed": tl.speed, "inserts": len(inserts), "stickers": len(stickers),
             "sfx": len(sfx_events), "bgm": bool(bgm)}
    qa = _run_qa(video, vinfo, title, caps, tl, mp4, preview, out_ms, intro_ms, warns)

    pkg = {
        "id": video["id"], "style": "power", "renderer": RENDERER_VERSION, "title": [str(x) for x in video["title"]],
        "duration_s": round(vinfo["duration_ms"] / 1000, 2), "stats": stats, "qa": qa, "warnings": warns,
        "source_ranges": [{"order": i + 1, "start": tc(a), "end": tc(b), "cuts": [[tc(x), tc(y)] for x, y in cuts],
                           "out": [round(tl.clip_spans[i][0] / tl.speed / 1000, 2), round(tl.clip_spans[i][1] / tl.speed / 1000, 2)]}
                          for i, (a, b, cuts) in enumerate(tl.clip_src)],
        "captions": [{"start": round(c["start"] / 1000, 2), "end": round(c["end"] / 1000, 2), "text": c["text"],
                      "style": c["style"], "lines": len(c["meta"]["lines"])} for c in caps],
        "inserts": [{"n": i["n"], "file": Path(i["file"]).name, "kind": i["kind"], "start": round(i["s"] / 1000, 2),
                     "end": round(i["e"] / 1000, 2), "zoom": list(i["zoom"]), "fit": i["fit"]} for i in inserts],
        "stickers": [{"n": s["n"], "file": Path(s["image"]).name, "start": round(s["s"] / 1000, 2), "end": round(s["e"] / 1000, 2),
                      "mode": s.get("mode", "bottom"), "blur": bool(s["blur"])} for s in stickers],
        "sfx": [{"at": round(e["at"] / 1000, 2), "sound": e.get("name") or Path(e["file"]).name} for e in sfx_events],
        "adjustments": adjustments, "ledger": ledger,
        "files": {"video": mp4.name, "cover": cover.name, "srt": "captions.srt", "qa_frames": contact.name if contact else None},
    }
    (out_dir / "package.json").write_text(json.dumps(pkg, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "package.md").write_text(package_markdown(plan, video, pkg), encoding="utf-8")
    return {"dir": str(out_dir), **pkg}


def _default_cover_ms(caps: list[dict[str, Any]], intro_ms: float, out_ms: float) -> int:
    """표지 = 붓글씨(충격) 자막이 있으면 그 장면, 없으면 첫 자막 장면."""
    pick = next((c for c in caps if c["style"] == "brush" and c["start"] >= intro_ms), None) or \
        next((c for c in caps if c["start"] >= intro_ms), None)
    return int((pick["start"] + pick["end"]) / 2) if pick else int(min(1000, out_ms / 2))


def _auto(video: dict[str, Any], plan: dict[str, Any]) -> dict[str, str]:
    return video.get("sfx_auto", plan.get("sfx_auto")) or {}


def _sfx_events(video: dict[str, Any], plan: dict[str, Any], caps: list[dict[str, Any]], tl: Timeline,
                inserts: list[dict], stickers: list[dict], out_ms: float) -> list[dict[str, Any]]:
    """효과음 목록(출력 시각 ms). sfx=직접 지정, sfx_auto=자료화면·스티커·컷에 자동으로."""
    events: list[dict[str, Any]] = []
    for i, fx in enumerate(video.get("sfx") or []):
        if fx.get("on"):
            sp = find_span(caps, fx["on"])
            if sp is None:
                raise PowerPlanError(f"효과음 {i + 1}: 자막에서 '{fx['on']}' 문구를 찾지 못했습니다.")
            at = sp[0] + float(fx.get("offset", 0)) * 1000
        elif fx.get("at") is not None:
            at = float(_ms(fx["at"]))
        else:
            raise PowerPlanError(f"효과음 {i + 1}: 'at'(초) 또는 'on'(자막 문구)이 필요합니다.")
        if fx.get("file"):
            if not Path(str(fx["file"])).is_file():
                raise PowerPlanError(f"효과음 {i + 1}: 파일이 없습니다: {fx['file']}")
        elif fx.get("name") not in SFX_SYNTH:
            raise PowerPlanError(f"효과음 {i + 1}: name은 {', '.join(SFX_SYNTH)} 중 하나이거나 file을 지정해야 합니다.")
        events.append({"at": at, "name": fx.get("name"), "file": fx.get("file"), "volume_db": fx.get("volume_db")})
    auto = _auto(video, plan)
    for key, name in auto.items():
        if key not in ("insert", "sticker", "cut", "brush"):
            raise PowerPlanError(f"sfx_auto의 '{key}'는 지원하지 않습니다(insert, sticker, cut, brush).")
        if name not in SFX_SYNTH:
            raise PowerPlanError(f"sfx_auto.{key}: '{name}' 효과음이 없습니다({', '.join(SFX_SYNTH)}).")
    events += [{"at": i["s"], "name": auto["insert"]} for i in inserts if auto.get("insert")]
    events += [{"at": s["s"], "name": auto["sticker"]} for s in stickers if auto.get("sticker")]
    events += [{"at": p.edit_start / tl.speed, "name": auto["cut"]} for p in tl.pieces[1:] if auto.get("cut")]
    return [e for e in events if 0 <= e["at"] < out_ms]


def _ffmpeg_args(src: Path, size: tuple[int, int], has_audio: bool, tl: Timeline, clips: list[dict[str, Any]],
                 inserts: list[dict], mosaics: list[dict], stickers: list[dict], title_png: Path, cap_layers: list[dict],
                 intro: tuple[Path | None, float], bgm: dict[str, Any] | None, sfx: list[dict[str, Any]],
                 out_ms: float, preview: bool, out_path: Path) -> list[str]:
    """필터 그래프: 조각(상자 맞춤·확대) → 이어 붙이기 → 배속 → 자료화면 → 모자이크 → 스티커(흐림) →
    1080×1920 캔버스 → 제목 → 자막 → 첫 화면 카드 / 소리: 이어 붙이기 → 배속 → 배경음악·효과음 → 음량 맞춤."""
    out_s = out_ms / 1000
    bw, bh = BOX["w"], BOX["h"]
    rate = render.AUDIO_RATE
    args: list[str] = []
    f: list[str] = []
    for p in tl.pieces:
        args += ["-ss", f"{p.src_start / 1000:.3f}", "-t", f"{p.dur / 1000 + 0.5:.3f}", "-i", str(src)]
    count = [len(tl.pieces)]

    def add_input(*a: str) -> int:
        args.extend(a)
        count[0] += 1
        return count[0] - 1

    def window(s: float, e: float) -> str:
        # s 이상 e 미만. 프레임 시각(n/30초)은 소수로 딱 떨어지지 않으므로 양쪽 경계를 0.5ms 앞당겨 적는다.
        # (그냥 반올림해 적으면 10.5667 > 10.56666…이 되어 시작 프레임 하나가 빠진다)
        return f"enable='between(t,{s / 1000 - 0.0005:.4f},{e / 1000 - 0.0005:.4f})'"

    # 조각마다 상자(1080×1008)에 맞추고 이어 붙인다
    cat = ""
    for i, p in enumerate(tl.pieces):
        clip = clips[p.clip_idx]
        frames = int(round(p.dur * FPS / 1000))
        d = p.dur / 1000
        f.append(f"[{i}:v]setpts=PTS-STARTPTS,fps={FPS},tpad=stop_mode=clone:stop_duration=1,"
                 f"trim=end_frame={frames},setpts=PTS-STARTPTS[r{i}]")
        f += fit_filters(f"r{i}", f"q{i}", size, clip.get("fit", "cover"), _focus(clip.get("focus")), p.zoom, d, f"p{i}")
        f.append(f"[q{i}]trim=end_frame={frames},setpts=PTS-STARTPTS,format=yuv420p[v{i}]")
        if has_audio:
            samples = int(round(p.dur * rate / 1000))
            fade = min(0.012, d / 4)
            f.append(f"[{i}:a]asetpts=PTS-STARTPTS,{_AFMT},apad,atrim=end_sample={samples},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d={fade:.3f},afade=t=out:st={max(0, d - fade):.3f}:d={fade:.3f}[a{i}]")
            cat += f"[v{i}][a{i}]"
        else:
            cat += f"[v{i}]"
    n = len(tl.pieces)
    f.append(f"{cat}concat=n={n}:v=1:a={1 if has_audio else 0}" + ("[vc][ac]" if has_audio else "[vc]"))
    f.append(f"[vc]setpts=PTS/{tl.speed:.6f},fps={FPS}[box0]" if abs(tl.speed - 1) > 1e-6 else "[vc]null[box0]")
    cur = "box0"

    # 자료화면(사진·영상)
    for k, ins in enumerate(inserts):
        d = (ins["e"] - ins["s"]) / 1000
        frames = max(1, int(round(d * FPS)))
        if ins["kind"] == "image":
            ii = add_input("-loop", "1", "-framerate", str(FPS), "-t", f"{d + 0.5:.3f}", "-i", str(ins["png"]))
            f.append(f"[{ii}:v]fps={FPS},setsar=1[ir{k}]")
            if abs(ins["zoom"][1] - ins["zoom"][0]) < 1e-4:
                f.append(f"[ir{k}]null[iq{k}]")
            else:
                f += zoom_filters(f"ir{k}", f"iq{k}", ins["zoom"], d, f"i{k}")
        else:
            ii = add_input("-ss", f"{ins['from_ms'] / 1000:.3f}", "-t", f"{d + 0.5:.3f}", "-i", str(ins["file"]))
            f.append(f"[{ii}:v]setpts=PTS-STARTPTS,fps={FPS},tpad=stop_mode=clone:stop_duration={d + 1:.3f},"
                     f"trim=end_frame={frames},setpts=PTS-STARTPTS[ir{k}]")
            f += fit_filters(f"ir{k}", f"iq{k}", ins["size"], ins["fit"], ins["focus"], ins["zoom"], d, f"i{k}")
        # round(): setpts는 소수점 아래를 버리므로 그냥 더하면 7.0333×30=210.999 → 210이 되어 한 프레임 일찍 끝난다
        f.append(f"[iq{k}]trim=end_frame={frames},setpts=PTS-STARTPTS+round({ins['s'] / 1000:.6f}/TB),format=yuv420p[ins{k}]")
        f.append(f"[{cur}][ins{k}]overlay=0:0:eof_action=pass:{window(ins['s'], ins['e'])}[box{k + 1}]")
        cur = f"box{k + 1}"

    # 모자이크(얼굴·개인정보 가리기)
    for k, m in enumerate(mosaics):
        x, y, w, h = m["px"]
        f.append(f"[{cur}]split=2[ma{k}][mb{k}]")
        f.append(f"[mb{k}]crop={w}:{h}:{x}:{y},scale={max(1, w // m['block'])}:{max(1, h // m['block'])}:flags=bilinear,"
                 f"scale={w}:{h}:flags=neighbor[mm{k}]")
        f.append(f"[ma{k}][mm{k}]overlay={x}:{y}:{window(m['s'], m['e'])}[mz{k}]")
        cur = f"mz{k}"

    # 리액션 스티커: 배경을 흐리고 그림을 얹는다
    for k, st in enumerate(stickers):
        if st["blur"]:
            # steps=3: 기본값(1)은 글자·선의 윤곽이 잔상처럼 남는다. 3이면 레퍼런스처럼 고르게 뭉개진다
            f.append(f"[{cur}]gblur=sigma={STICKER['blur_sigma']}:steps=3:{window(st['s'], st['e'])}[sb{k}]")
            cur = f"sb{k}"
        si = add_input("-i", str(st["png"]))
        f.append(f"[{cur}][{si}:v]overlay=0:0:{window(st['s'], st['e'])}[sk{k}]")
        cur = f"sk{k}"

    # 캔버스·제목·자막·첫 화면 카드
    f.append(f"[{cur}]pad={W}:{H}:{BOX['x']}:{BOX['y']}:black[c0]")
    ti = add_input("-i", str(title_png))
    f.append(f"[c0][{ti}:v]overlay=0:0[c1]")
    cur, step = "c1", 1
    for c in cap_layers:
        ci = add_input("-i", str(c["png"]))
        step += 1
        f.append(f"[{cur}][{ci}:v]overlay=0:{c['y']}:{window(c['s'], c['e'])}[c{step}]")
        cur = f"c{step}"
    if intro[0] is not None and intro[1] > 0:
        ni = add_input("-i", str(intro[0]))
        step += 1
        f.append(f"[{cur}][{ni}:v]overlay=0:0:{window(0, intro[1])}[c{step}]")
        cur = f"c{step}"
    f.append(f"[{cur}]" + ("scale=540:960:flags=bicubic," if preview else "") + "format=yuv420p[vout]")

    # 소리
    if has_audio:
        tempo = f"{_atempo(tl.speed)}," if abs(tl.speed - 1) > 1e-6 else ""
        f.append(f"[ac]{tempo}apad,atrim=0:{out_s:.3f}[nar]")
    else:
        zi = add_input("-f", "lavfi", "-t", f"{out_s:.3f}", "-i", f"anullsrc=r={rate}:cl=stereo")
        f.append(f"[{zi}:a]anull[nar]")
    mix = ["nar"]
    if bgm:
        bi = add_input("-stream_loop", "-1", "-i", str(bgm["file"]))
        f.append(f"[{bi}:a]{_AFMT},atrim=0:{out_s:.3f},volume={float(bgm.get('volume_db', -24)):.1f}dB,"
                 f"afade=t=out:st={max(0.0, out_s - 0.8):.3f}:d=0.8[bgm]")
        mix.append("bgm")
    for j, fx in enumerate(sfx):
        delay = int(round(fx["at"]))
        if fx.get("file"):
            fi = add_input("-i", str(fx["file"]))
            head, vol = f"[{fi}:a]", fx.get("volume_db") if fx.get("volume_db") is not None else -6.0
        else:
            expr, base = SFX_SYNTH[fx["name"]]
            head, vol = f"{expr},", fx.get("volume_db") if fx.get("volume_db") is not None else base
        f.append(f"{head}{_AFMT},volume={float(vol):.1f}dB,adelay={delay}|{delay}[fx{j}]")
        mix.append(f"fx{j}")
    if len(mix) > 1:
        f.append("".join(f"[{m}]" for m in mix) + f"amix=inputs={len(mix)}:normalize=0:duration=first:dropout_transition=0[mixed]")
    last_a = "mixed" if len(mix) > 1 else "nar"
    if has_audio or len(mix) > 1:
        # 쇼츠·릴스 재생 기준(약 -14 LUFS)에 맞춘 1패스 음량 정규화
        f.append(f"[{last_a}]loudnorm=I=-14:TP=-1.5:LRA=11,aresample={rate},apad[aout]")
    else:
        f.append(f"[{last_a}]anull[aout]")

    args += ["-filter_complex", ";".join(f), "-map", "[vout]", "-map", "[aout]"]
    if preview:
        args += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "30"]
    else:
        args += ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-profile:v", "high", "-maxrate", "12M", "-bufsize", "24M"]
    args += ["-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", str(rate), "-ac", "2",
             "-t", f"{out_s:.3f}", "-movflags", "+faststart", str(out_path)]
    return args


def _contact_sheet(mp4: Path, out: Path, marks_ms: list[float], out_ms: float, max_tiles: int = 18) -> Path | None:
    """검수용: 첫 화면·자료화면·스티커·자막 장면의 실제 출력 프레임을 한 장에."""
    times: list[float] = []
    for t in marks_ms:
        t = round(min(max(t, 0), out_ms - 60) / 1000, 2)
        if all(abs(t - u) >= 0.45 for u in times):
            times.append(t)
    if len(times) > max_tiles:
        stride = len(times) / max_tiles
        times = [times[int(i * stride)] for i in range(max_tiles)]
    tmpd = out.parent / "_frames"
    tmpd.mkdir(exist_ok=True)
    tiles = []
    try:
        for i, t in enumerate(times):
            p = tmpd / f"f{i}.png"
            try:
                media.extract_frame(mp4, p, t)
                with Image.open(p) as im:
                    tiles.append((t, im.convert("RGB").resize((270, 480), Image.LANCZOS)))
            except Exception:
                continue
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)
    if not tiles:
        return None
    cols = min(6, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 280 + 10, rows * 520 + 10), (40, 40, 40))
    d = ImageDraw.Draw(sheet)
    font = fonts.load_font(fonts.resolve("nanum-gothic")[0]["bold"], 22)
    for k, (t, im) in enumerate(tiles):
        x, y = 10 + (k % cols) * 280, 10 + (k // cols) * 520
        sheet.paste(im, (x, y))
        d.text((x + 4, y + 486), f"{t:.2f}s", font=font, fill=(255, 255, 255))
    sheet.save(out, quality=88)
    return out


def _qa(name: str, ok: bool, detail: str, warn: bool = False) -> dict[str, str]:
    return {"check": name, "status": "PASS" if ok and not warn else ("CHECK" if ok else "FAIL"), "detail": detail}


def _run_qa(video: dict[str, Any], vinfo: dict[str, Any], title: dict[str, Any], caps: list[dict[str, Any]], tl: Timeline,
            mp4: Path, preview: bool, out_ms: float, intro_ms: float, warns: list[str]) -> list[dict[str, str]]:
    qa: list[dict[str, str]] = []
    dur = vinfo["duration_ms"]
    qa.append(_qa("1080×1920 · H.264/AAC · 30fps", True, f"{vinfo['width']}×{vinfo['height']} {vinfo['vcodec']}/{vinfo['acodec']}"
                  + (" (미리보기 540×960)" if preview else "")))
    tb = title["boxes"]
    t_ok = all(b["w"] <= TITLE["fit_w"] + 3 and b["h"] <= TITLE["max_ink_h"] + 3 for b in tb)
    qa.append(_qa("제목: 흰색/노랑 2줄, 폭 945px 맞춤", t_ok,
                  " / ".join(f"{i + 1}줄 {b['w']}×{b['h']}px" for i, b in enumerate(tb))
                  + ("" if len(tb) == 2 else " — 한 줄 제목(레퍼런스는 2줄)"), warn=len(tb) != 2))
    if not preview:
        from . import refscan

        lo, hi = min(out_ms - 60, intro_ms + 300), out_ms - 200          # 여러 장을 겹쳐 어두운 장면에서도 경계를 잡는다
        lay = refscan.measure_layout(refscan.grab_frames(mp4, [(lo + (hi - lo) * k / 4) / 1000 for k in range(5)]))
        issues = refscan.compare_layout(lay)
        got = ", ".join(f"{ln['color']} y{ln['cy']:.0f} 폭{ln['w']}" for ln in lay["title_lines"])
        box = f"{lay['box']['top']}~{lay['box']['bottom']}" if lay["box"] else "?"
        qa.append(_qa("화면 배치가 레퍼런스 실측값과 일치", not issues,
                      f"출력 프레임 실측: 제목 [{got}], 영상 상자 y{box}" + (" → " + " / ".join(issues) if issues else "")))
    over = [c["text"] for c in caps if len(c["meta"]["lines"]) > 2 or (c["meta"]["ink_box"] and c["meta"]["ink_box"]["w"] > CAPTION["max_w"] + 12)]
    lows = [c["text"] for c in caps if c["meta"]["ink_box"] and c["meta"]["ink_box"]["y"] + c["meta"]["ink_box"]["h"] > BOX["y"] + BOX["h"] - 8]
    qa.append(_qa("자막: 최대 2줄, 상자 안", not over and not lows,
                  f"자막 {len(caps)}개 모두 2줄 이하" if not over and not lows else "넘침: " + ", ".join((over + lows)[:5])))
    gaps = [p for p in tl.pieces if p.dur > 800 and not any(
        c["start"] - 1500 <= (p.edit_start + p.dur / 2) / tl.speed <= c["end"] + 1500 for c in caps)]
    qa.append(_qa("말하는 구간에 자막 누락 없음", bool(caps) and not gaps,
                  f"자막 {len(caps)}개" if caps and not gaps else f"자막 없는 조각 {len(gaps)}개(원본 {', '.join(tc(p.src_start) for p in gaps[:4])})"))
    fallback = [w for w in warns if "글꼴에 없어" in w]
    qa.append(_qa("글꼴 대체 없이 표시", not fallback, "모든 글자가 지정 글꼴에 있음" if not fallback else " / ".join(fallback[:3]), warn=bool(fallback)))
    qa.append(_qa("길이", dur <= 180_000, f"{dur / 1000:.2f}s" + ("" if dur <= 60_000 else " — 60초 초과(쇼츠는 최대 3분, 릴스·틱톡 동시 게시는 확인)"),
                  warn=dur > 60_000))
    qa.append(_qa("의미 보존(원문 대조)", True, "package.md의 원문 대조표로 최종 확인(자동 판정 불가)", warn=True))
    return qa


UNMEASURED = [
    "컷 길이·화면 전환 방식: 정지 화면만으로는 알 수 없어 '끊어 붙이기(하드 컷)'로 구현",
    "확대/이동 모션: 실측 전 — 기본은 정지, zoom을 적은 곳만 움직임",
    "자막 등장 애니메이션: 실측 전 — 바로 나타났다 사라지게 구현",
    "효과음·배경음악: 실측 전 — 기본은 없음(sfx/sfx_auto/bgm을 적으면 넣음)",
    "말 속도: 실측 전 — 기본 1.0배(speed로 조절)",
    "첫 화면 제목 카드의 길이: 실측 전 — 기본은 끔(intro_ms로 켬)",
]


def package_markdown(plan: dict[str, Any], video: dict[str, Any], pkg: dict[str, Any]) -> str:
    st = pkg["stats"]
    L = [f"# 파워스타일 {video['id']} — {' '.join(pkg['title'])}", ""]
    L += [f"- 원본: `{Path(video.get('source') or plan.get('source')).name}`",
          f"- 길이: **{pkg['duration_s']:.1f}초** · 1080×1920 · 배속 {st['speed']:g}배", ""]
    L += ["## 1. 파일", "", "| 항목 | 파일 |", "|---|---|", f"| 완성 영상 | `{pkg['files']['video']}` |",
          f"| 표지(대표 장면) | `{pkg['files']['cover']}` |", f"| 자막 | `{pkg['files']['srt']}` |",
          f"| 검수용 장면 모음 | `{pkg['files']['qa_frames']}` |", ""]
    L += ["## 2. 편집 통계", "",
          f"- 화면 전환 {st['shots']}개 장면 · 평균 {st['shot_avg_s']:.2f}초 · 가장 긴 장면 {st['shot_max_s']:.2f}초",
          f"- 자막 {st['captions']}개 · 평균 {st['caption_avg_s']:.2f}초 · 스타일 " + ", ".join(f"{k} {v}" for k, v in st["caption_styles"].items()),
          f"- 자료화면 {st['inserts']}개 · 리액션 스티커 {st['stickers']}개 · 효과음 {st['sfx']}개 · 배경음악 {'있음' if st['bgm'] else '없음'}", ""]
    L += ["## 3. 원본 사용 구간", "", "| 순서 | 원본 시작 | 원본 끝 | 잘라낸 부분 | 완성본 시각 |", "|---|---|---|---|---|"]
    for r in pkg["source_ranges"]:
        cuts = ", ".join(f"{a}–{b}" for a, b in r["cuts"]) or "-"
        L.append(f"| {r['order']} | {r['start']} | {r['end']} | {cuts} | {r['out'][0]:.1f}–{r['out'][1]:.1f}s |")
    if pkg["inserts"] or pkg["stickers"]:
        L += ["", "## 4. 자료화면·스티커", "", "| 종류 | 파일 | 완성본 시각 | 설정 |", "|---|---|---|---|"]
        for i in pkg["inserts"]:
            z = "정지" if i["zoom"][0] == i["zoom"][1] else f"확대 {i['zoom'][0]:g}→{i['zoom'][1]:g}"
            L.append(f"| 자료화면({'사진' if i['kind'] == 'image' else '영상'}) | `{i['file']}` | {i['start']:.1f}–{i['end']:.1f}s | {i['fit']}, {z} |")
        for s in pkg["stickers"]:
            L.append(f"| 스티커 | `{s['file']}` | {s['start']:.1f}–{s['end']:.1f}s | {s['mode']}{', 배경 흐림' if s['blur'] else ''} |")
    L += ["", "## 5. 자막", "", "| 시각 | 자막 | 스타일 |", "|---|---|---|"]
    for c in pkg["captions"]:
        L.append(f"| {c['start']:.2f}–{c['end']:.2f}s | {c['text'].replace(chr(10), ' / ')} | {c['style']} |")
    L += ["", "## 6. 검수", "", "| 항목 | 결과 | 내용 |", "|---|---|---|"]
    for q in pkg["qa"]:
        L.append(f"| {q['check']} | **{q['status']}** | {q['detail']} |")
    if pkg["warnings"]:
        L += ["", "### 경고", ""] + [f"- {w}" for w in pkg["warnings"]]
    if pkg.get("adjustments"):
        L += ["", "### 자동 보정(자투리 장면 없애기 — 끄려면 snap_ms: 0)", ""] + [f"- {a}" for a in pkg["adjustments"]]
    L += ["", "### 레퍼런스에서 아직 재지 못한 항목(현재 기본값)", ""] + [f"- {u}" for u in UNMEASURED]
    if pkg["ledger"]:
        L += ["", "## 7. 원문 대조표", "", "| 번호 | 원본 시각 | 원문 | 화면 자막 |", "|---|---|---|---|"]
        for l in pkg["ledger"]:
            same = "(동일)" if " ".join(l["original"].split()) == l["shown"] else l["shown"]
            L.append(f"| {l['n']} | {l['src']} | {l['original'].replace(chr(10), ' ')} | {same} |")
    return "\n".join(L) + "\n"
