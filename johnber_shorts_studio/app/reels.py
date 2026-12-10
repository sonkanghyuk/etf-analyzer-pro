"""인스타그램 릴스 전용 파이프라인(블랙 헤드라인 스타일).

기존 쇼츠 경로(app/render.py · 템플릿 · 웹 UI)는 건드리지 않는다. 이 모듈은 같은 텍스트 렌더러(layout)와
같은 시간 격자 규칙(edl)만 빌려 쓰고, 릴스에 필요한 것을 따로 처리한다.

쇼츠와 다른 점
  - 원본 순서를 바꿔 이어 붙인다(결론 구간을 맨 앞에). 구간마다 원본 시각을 기록한다.
  - 0~2초 '훅 카드'(표지와 같은 그림)를 띄우고, 이후 상단에 고정 헤드라인을 둔다.
  - 자막은 원본 SRT 문장을 짧게(한 줄) 끊고 숫자를 자동으로 노란색 강조한다.
  - 숫자·표·목록·배경 설명 카드를 출력 시각 기준으로 영상 영역 위에 띄운다(숫자·표는 3초 이상).
  - 인스타그램 버튼·캡션 영역(안전영역)을 피해 배치하고, 벗어나면 검수에서 FAIL로 표시한다.
  - 표지(cover.jpg), 캡션·해시태그·고정 댓글·원본 시각을 담은 package.md, 자동 검수(qa)를 함께 만든다.

계획 파일 형식은 docs/REELS.md 참고. 강조 표기: 문장 안의 {중괄호} 부분이 노란색.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter

from . import config, edl, fonts, layout, media, render, subtitles
from .errors import StudioError

FPS = 30
W, H = layout.CANVAS_W, layout.CANVAS_H

# ---------------------------------------------------------------- 길이 규칙
MAX_MS = 45_000
MIN_MS = 35_000
HOOK_MIN_MS, HOOK_MAX_MS = 1_500, 2_500
DATA_CARD_MIN_MS = 3_000

# ---------------------------------------------------------------- 인스타그램 안전영역(1080×1920 기준, 보수적으로 잡은 값)
# 위: 상단 'Reels'·카메라 아이콘 / 아래: 아이디·캡션·음원 / 오른쪽: 좋아요·댓글·공유 버튼 열
SAFE = {"top": 220, "bottom": 1480, "left": 40, "right": 1040, "right_buttons_x": 920, "right_buttons_top": 1180}
# 프로필 그리드는 표지의 가운데 3:4(1080×1440)만 보여준다
GRID_CROP = {"top": 240, "bottom": 1680}

# ---------------------------------------------------------------- 블랙 헤드라인 스타일
COLORS = {
    "bg": "#000000",
    "white": "#FFFFFF",
    "accent": "#FFD400",     # 핵심 숫자·결론
    "down": "#FF4D4F",       # 하락·위험(표에서 선택적으로)
    "muted": "#A3A3A3",
    "panel": "#121212",
    "panel_line": "#2A2A2A",
}
VIDEO_BOX = {"x": 0, "y": 560, "w": 1080, "h": 608}          # 16:9 원본이 잘리지 않는 전체 폭
CARD_BOX = {"x": 40, "y": 548, "w": 1000, "h": 632}           # 숫자·표·목록 카드 영역(영상 영역 위)
HEADLINE_STYLE = dict(font="nanum-square", size=82, color=COLORS["white"], box={"x": 60, "y": 262, "w": 960},
                      anchor_y="top", max_lines=2, line_height=1.18, min_size=60, stroke_width=0)
SUBTITLE_STYLE = dict(font="nanum-square", size=64, color=COLORS["white"], box={"x": 60, "y": 1236, "w": 860},
                      anchor_y="top", max_lines=2, line_height=1.22, min_size=50, stroke_width=7,
                      stroke_color="#000000")
EMPH = {"color": COLORS["accent"], "bold": True, "scale": 1.0, "bg_enabled": False, "bg_color": "#000000"}
SUB_MAX_CHARS = 14   # 한 덩어리 최대 글자 수(공백 제외) — 한 줄에 들어가는 길이

SECTION_LABELS = {
    "결론": "결론", "what": "무슨 일이", "why": "왜 중요한가", "korea": "한국 투자자 영향", "next": "결론 · 다음 일정",
}


class ReelPlanError(ValueError):
    """계획 파일 오류(사용자가 고칠 수 있는 문제)."""


# ---------------------------------------------------------------- 표기 도우미

_BRACE = re.compile(r"\{([^{}]+)\}")
_NUM = re.compile(
    r"(?:[+\-−]?\$?\d[\d,]*(?:\.\d+)?\s?(?:%p|%|bp|배|년물|원|달러|만원|억원|조원|억|조|만|년|개월|월|일|주|회|명|포인트|p|위|세|차례|bp)?)"
)


def parse_markup(text: str) -> tuple[str, list[list[int]]]:
    """'금리 {4.6%}' → ('금리 4.6%', [[3,7]])"""
    out, spans, pos = [], [], 0
    for m in _BRACE.finditer(text):
        out.append(text[pos:m.start()])
        start = sum(len(s) for s in out)
        out.append(m.group(1))
        spans.append([start, start + len(m.group(1))])
        pos = m.end()
    out.append(text[pos:])
    return "".join(out), spans


def number_spans(text: str) -> list[list[int]]:
    return [[m.start(), m.end()] for m in _NUM.finditer(text) if any(ch.isdigit() for ch in m.group())]


def merge_spans(*groups: list[list[int]]) -> list[list[int]]:
    rngs = edl.merge_ranges((a, b) for g in groups for a, b in g)
    return [[a, b] for a, b in rngs]


def numbers_in(text: str) -> list[str]:
    """비교용 숫자 토큰(쉼표 제거, 부호 통일)."""
    plain = parse_markup(text)[0]
    found = []
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", plain):
        found.append(m.group().replace(",", ""))
    return found


def to_ms(value: Any) -> int:
    if isinstance(value, (int, float)):
        return int(round(float(value) * 1000))
    try:
        return subtitles.parse_time(str(value))
    except StudioError as e:
        raise ReelPlanError(f"시각 형식 오류: {value!r} (예: '00:12:03.4' 또는 723.4)") from e


def tc(ms: float) -> str:
    return subtitles.fmt_tc(int(round(ms)), ".")


# ---------------------------------------------------------------- 시간선

@dataclass
class Piece:
    clip_idx: int
    src_start: int
    dur: float
    out_start: float


@dataclass
class Timeline:
    pieces: list[Piece]
    clip_spans: list[tuple[float, float]]           # 클립별 출력 [시작, 끝) ms
    clip_src: list[tuple[int, int, list[tuple[int, int]]]] = field(default_factory=list)  # (시작, 끝, 삭제구간)

    @property
    def out_ms(self) -> float:
        return sum(p.dur for p in self.pieces)


def build_timeline(clips: list[dict[str, Any]], source_ms: int | None = None) -> Timeline:
    if not clips:
        raise ReelPlanError("clips가 비어 있습니다.")
    pieces: list[Piece] = []
    spans: list[tuple[float, float]] = []
    src_info = []
    cursor = 0.0
    for i, c in enumerate(clips):
        a, b = to_ms(c["start"]), to_ms(c["end"])
        if b <= a:
            raise ReelPlanError(f"{i + 1}번 구간: 끝({c['end']})이 시작({c['start']})보다 빠릅니다.")
        if source_ms is not None and b > source_ms + 50:
            raise ReelPlanError(f"{i + 1}번 구간: 끝 시각 {tc(b)}이 원본 길이 {tc(source_ms)}를 넘습니다.")
        cuts = [(to_ms(x[0]), to_ms(x[1])) for x in c.get("cuts", [])]
        segs = edl.kept_segments({"range": {"start_ms": a, "end_ms": b},
                                  "cuts": [{"start_ms": x, "end_ms": y} for x, y in cuts]}, FPS)
        start = cursor
        for s in segs:
            pieces.append(Piece(i, s.src_start, s.dur, cursor))
            cursor += s.dur
        spans.append((start, cursor))
        src_info.append((a, b, cuts))
    return Timeline(pieces, spans, src_info)


def source_to_out(t: float, tl: Timeline, clip_idx: int) -> float | None:
    for p in tl.pieces:
        if p.clip_idx == clip_idx and p.src_start <= t <= p.src_start + p.dur:
            return p.out_start + (t - p.src_start)
    return None


def _map_interval(a: float, b: float, tl: Timeline, clip_idx: int) -> tuple[float, float, float] | None:
    """원본 [a,b] → 출력 (시작, 끝, 덮인 원본 길이)."""
    first = last = None
    covered = 0.0
    for p in tl.pieces:
        if p.clip_idx != clip_idx:
            continue
        lo, hi = max(a, p.src_start), min(b, p.src_start + p.dur)
        if hi <= lo:
            continue
        covered += hi - lo
        o_lo, o_hi = p.out_start + (lo - p.src_start), p.out_start + (hi - p.src_start)
        first = o_lo if first is None else first
        last = o_hi
    if first is None or last is None:
        return None
    return first, last, covered


# ---------------------------------------------------------------- 자막

def split_chunks(text: str, max_chars: int = SUB_MAX_CHARS) -> list[str]:
    """짧게 끊기: 어절 단위로, 한 덩어리 max_chars(공백 제외) 이하가 되도록 가장 적은 수로 나누되
    길이를 고르게 맞춘다(‘…무서운 건 장기 / 금리’처럼 꼬리가 남지 않게). 쉼표·마침표 뒤를 우선 끊는다."""
    text = re.sub(r"\s+", " ", text.replace("\n", " ")).strip()
    if not text:
        return []
    words = text.split(" ")
    lens = [len(w) for w in words]
    total = sum(lens)
    import math

    n_min = max(1, math.ceil(total / max_chars))
    best: list[list[str]] | None = None
    for n in range(n_min, len(words) + 1):
        target = total / n
        # dp[i][k] = (비용, 이전 경계) : 앞 i어절을 k덩어리로
        INF = float("inf")
        dp = [[(INF, -1)] * (n + 1) for _ in range(len(words) + 1)]
        dp[0][0] = (0.0, -1)
        for i in range(1, len(words) + 1):
            for j in range(i):
                seg = sum(lens[j:i])
                if seg > max_chars and i - j > 1:
                    continue
                cost = (seg - target) ** 2
                if i < len(words) and re.search(r"[,.?!…]$", words[i - 1]):
                    cost -= target * 2          # 문장부호 뒤에서 끊으면 가산점
                if i < len(words) and re.search(r"\d(?:년|월|분기)?$", words[i - 1]) and re.match(r"[\d~\-]", words[i]):
                    cost += target ** 2 * 4     # '12월 / 17일'처럼 날짜·숫자 묶음 사이는 끊지 않는다
                for k in range(1, n + 1):
                    if dp[j][k - 1][0] + cost < dp[i][k][0]:
                        dp[i][k] = (dp[j][k - 1][0] + cost, j)
        if dp[len(words)][n][0] < INF:
            groups, i, k = [], len(words), n
            while k > 0:
                j = dp[i][k][1]
                groups.append(words[j:i])
                i, k = j, k - 1
            best = list(reversed(groups))
            break
    chunks = [" ".join(g) for g in (best or [words])]
    return [re.sub(r"(?<![.\d])\.$", "", c).strip() for c in chunks]


def apply_fixes(text: str, fixes: dict[str, str]) -> tuple[str, list[tuple[str, str]]]:
    used = []
    for a, b in (fixes or {}).items():
        if a in text:
            text = text.replace(a, b)
            used.append((a, b))
    return text, used


def map_subtitles(cues: list[dict[str, Any]], tl: Timeline, fixes: dict[str, str] | None = None,
                  min_cover: float = 0.6) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """원본 자막 → (출력 자막 덩어리, 원문 대조표, 경고)."""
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
            o_s, o_e, covered = iv
            ratio = covered / max(1, cue["end_ms"] - cue["start_ms"])
            if ratio < min_cover:
                warnings.append(f"{ci + 1}번 구간 경계에서 자막 '{cue['text'][:20]}…'의 {ratio:.0%}만 사용됨 — "
                                "구간 시작/끝을 문장 경계에 맞추거나 cuts로 정리하세요. (자막에서 제외)")
                continue
            if ratio < 0.98:
                warnings.append(f"{ci + 1}번 구간: 자막 '{cue['text'][:20]}…'의 일부({ratio:.0%})만 들립니다. 문장이 잘리지 않았는지 확인하세요.")
            fixed, used = apply_fixes(cue["text"], fixes or {})
            plain, brace = parse_markup(fixed)
            ledger.append({"clip": ci + 1, "src": f"{tc(cue['start_ms'])}–{tc(cue['end_ms'])}", "original": cue["text"],
                           "shown": plain, "fixes": used})
            chunks = split_chunks(fixed)
            total = sum(max(1, len(parse_markup(c)[0].replace(" ", ""))) for c in chunks)
            t = o_s
            for ch in chunks:
                text, spans = parse_markup(ch)
                share = max(1, len(text.replace(" ", ""))) / total
                d = (o_e - o_s) * share
                out.append({"text": text, "emphasis": merge_spans(spans, number_spans(text)),
                            "out_start_ms": t, "out_end_ms": t + d, "clip": ci + 1})
                t += d
    out.sort(key=lambda c: c["out_start_ms"])
    for prev, cur in zip(out, out[1:]):
        if prev["out_end_ms"] > cur["out_start_ms"]:
            prev["out_end_ms"] = cur["out_start_ms"]
    return [c for c in out if c["out_end_ms"] - c["out_start_ms"] >= 120], ledger, warnings


# ---------------------------------------------------------------- 그림 요소

def _style(**kw: Any) -> dict[str, Any]:
    return layout._text_style(**kw)


def text_meta(text: str, style_kw: dict[str, Any], spans: list[list[int]] | None = None, heavy: int = 0) -> dict[str, Any]:
    """heavy>0: 글자 획을 heavy px만큼 두껍게(동봉 나눔스퀘어 B보다 더 굵은 헤드라인용, 색은 그대로)."""
    plain, brace = parse_markup(text)
    sp = merge_spans(brace, spans or [])
    meta = layout.cached_text(plain, sp, _style(**style_kw), EMPH)
    if heavy > 0:
        key = f"{meta['key']}_h{heavy}"
        path = layout.overlay_path(key)
        if not path.exists():
            with Image.open(layout.overlay_path(meta["key"])) as im:
                im.convert("RGBA").filter(ImageFilter.MaxFilter(2 * heavy + 1)).save(path)
        meta = {**meta, "key": key}
    return meta


def _paste(canvas: Image.Image, meta: dict[str, Any]) -> None:
    with Image.open(layout.overlay_path(meta["key"])) as im:
        im = im.convert("RGBA")
        x, y = meta["x"], meta["y"]
        canvas.alpha_composite(im, dest=(max(0, x), max(0, y)), source=(max(0, -x), max(0, -y)))


def _blank() -> Image.Image:
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def _panel(canvas: Image.Image, box: dict[str, int], fill: str = COLORS["panel"], outline: str | None = COLORS["panel_line"],
           radius: int = 28, opacity: float = 1.0) -> None:
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([box["x"], box["y"], box["x"] + box["w"], box["y"] + box["h"]], radius=radius,
                        fill=layout.rgba(fill, opacity), outline=layout.rgba(outline) if outline else None, width=3)


@dataclass
class Drawn:
    image: Image.Image
    text_boxes: list[tuple[str, dict[str, float]]]
    warnings: list[str]


def _collect(metas: list[tuple[str, dict]], canvas: Image.Image) -> Drawn:
    boxes, warns = [], []
    for name, m in metas:
        _paste(canvas, m)
        boxes.append((name, m["text_box"]))
        warns += [f"{name}: {w['message']}" for w in m["warnings"] if w["code"] != "auto_shrink"]
    return Drawn(canvas, boxes, warns)


def draw_hook(cover_text: str, kicker: str | None) -> Drawn:
    """0~2초 훅 카드 = 표지. 검은 화면, 아주 큰 흰 글씨 + 노란 핵심 숫자."""
    img = Image.new("RGBA", (W, H), layout.rgba(COLORS["bg"]))
    metas: list[tuple[str, dict]] = []
    if kicker:
        k = text_meta(kicker, dict(font="nanum-square", size=46, color="#000000", box={"x": 140, "y": 430, "w": 800},
                                   bg={"enabled": True, "color": COLORS["accent"], "opacity": 1, "pad_x": 26, "pad_y": 12,
                                       "radius": 14, "mode": "line"}, max_lines=1, min_size=34))
        metas.append(("표지 소제목", k))
    big = text_meta(cover_text, dict(font="nanum-square", size=132, color=COLORS["white"],
                                     box={"x": 60, "y": 800, "w": 960}, anchor_y="center", max_lines=3,
                                     line_height=1.14, min_size=92, letter_spacing=-2), heavy=2)
    metas.append(("표지 문구", big))
    d = _collect(metas, img)
    bar_y = int(big["text_box"]["y"] + big["text_box"]["h"] + 40)
    ImageDraw.Draw(img).rectangle([440, bar_y, 640, bar_y + 10], fill=layout.rgba(COLORS["accent"]))
    return d


def draw_frame(headline: str) -> Drawn:
    """훅 이후 계속 보이는 상단 고정 헤드라인."""
    img = _blank()
    return _collect([("헤드라인", text_meta(headline, HEADLINE_STYLE, heavy=1))], img)


def draw_section(label: str) -> Drawn:
    img = _blank()
    m = text_meta(label, dict(font="nanum-square", size=38, color="#000000", box={"x": 60, "y": 492, "w": 600}, align="left",
                              bg={"enabled": True, "color": COLORS["accent"], "opacity": 1, "pad_x": 18, "pad_y": 8,
                                  "radius": 10, "mode": "line"}, max_lines=1, min_size=30))
    return _collect([("구간 표시", m)], img)


def draw_number(ov: dict[str, Any]) -> Drawn:
    img = _blank()
    _panel(img, CARD_BOX)
    metas = []
    if ov.get("label"):
        metas.append(("숫자 카드 제목", text_meta(ov["label"], dict(font="nanum-square", size=50, color=COLORS["white"],
                                                              box={"x": 90, "y": 610, "w": 900}, max_lines=2, min_size=38))))
    value = ov["value"] if "{" in ov["value"] else "{" + ov["value"] + "}"
    metas.append(("숫자 카드 값", text_meta(value, dict(font="nanum-square", size=170, color=COLORS["white"],
                                                    box={"x": 70, "y": 880, "w": 940}, anchor_y="center", max_lines=1,
                                                    min_size=90, letter_spacing=-3), heavy=2)))
    if ov.get("sub"):
        metas.append(("숫자 카드 설명", text_meta(ov["sub"], dict(font="nanum-gothic", size=42, color=COLORS["muted"],
                                                             box={"x": 90, "y": 1030, "w": 900}, max_lines=2, min_size=32))))
    if ov.get("source"):
        metas.append(("출처", _source_meta(ov["source"])))
    return _collect(metas, img)


def _source_meta(src: str) -> dict:
    return text_meta("출처: " + src, dict(font="nanum-gothic", size=28, bold=False, color="#8A8A8A",
                                        box={"x": 80, "y": 1168, "w": 920}, anchor_y="bottom", align="right",
                                        max_lines=1, min_size=22))


def draw_table(ov: dict[str, Any]) -> Drawn:
    """비교표: 첫 열 = 항목, 나머지 열 = 값. highlight_row(1부터) 행은 노란색."""
    img = _blank()
    _panel(img, CARD_BOX)
    metas: list[tuple[str, dict]] = []
    columns: list[str] = ov.get("columns") or []
    rows: list[list[str]] = ov["rows"]
    ncol = max(len(columns), *(len(r) for r in rows))
    nrows = len(rows) + (1 if columns else 0)
    area_top = CARD_BOX["y"] + 36
    area_bottom = CARD_BOX["y"] + CARD_BOX["h"] - (64 if ov.get("source") else 30)
    title_h = 50 * 1.25 + 22 if ov.get("title") else 0
    row_h = min(118, (area_bottom - area_top - title_h) / max(1, nrows))
    # 표가 카드 가운데 오도록 위 여백을 나눈다
    top = area_top + max(0.0, (area_bottom - area_top - title_h - row_h * nrows) / 2)
    if ov.get("title"):
        t = text_meta(ov["title"], dict(font="nanum-square", size=50, color=COLORS["white"],
                                        box={"x": 80, "y": top, "w": 920}, max_lines=1, min_size=36))
        metas.append(("표 제목", t))
        top = t["text_box"]["y"] + t["text_box"]["h"] + 22 - 12  # 글자 상자 안쪽 여백 보정
    size = int(min(54, row_h * 0.48))
    x0, x1 = 70, 1010
    first_w = (x1 - x0) * (0.40 if ncol > 2 else 0.5)
    other_w = ((x1 - x0) - first_w) / max(1, ncol - 1)
    col_x = [x0] + [x0 + first_w + i * other_w for i in range(ncol - 1)]
    col_w = [first_w] + [other_w] * (ncol - 1)
    d = ImageDraw.Draw(img)
    hl = int(ov.get("highlight_row") or 0)
    y = top
    all_rows = ([("head", columns)] if columns else []) + [("row", r) for r in rows]
    for ri, (kind, cells) in enumerate(all_rows):
        data_idx = ri - (1 if columns else 0) + 1
        if kind == "head":
            d.rounded_rectangle([x0, y + 4, x1, y + row_h - 4], radius=12, fill=layout.rgba("#262626"))
        elif data_idx == hl:
            d.rounded_rectangle([x0, y + 4, x1, y + row_h - 4], radius=12, fill=layout.rgba(COLORS["accent"], 0.16),
                                outline=layout.rgba(COLORS["accent"]), width=3)
        else:
            d.line([x0 + 10, y + row_h - 1, x1 - 10, y + row_h - 1], fill=layout.rgba(COLORS["panel_line"]), width=2)
        for ci in range(ncol):
            cell = cells[ci] if ci < len(cells) else ""
            if not str(cell).strip():
                continue
            color = COLORS["muted"] if kind == "head" else (COLORS["accent"] if data_idx == hl else COLORS["white"])
            st = dict(font="nanum-square" if kind != "head" else "nanum-gothic", size=size if kind != "head" else int(size * 0.8),
                      color=color, box={"x": col_x[ci] + 12, "y": y + row_h / 2, "w": col_w[ci] - 24},
                      anchor_y="center", align="left" if ci == 0 else "center", max_lines=1, min_size=max(20, size - 16))
            spans = number_spans(parse_markup(str(cell))[0]) if (kind == "row" and ci > 0 and data_idx != hl) else []
            metas.append((f"표 {ri + 1}행", text_meta(str(cell), st, spans)))
        y += row_h
    if ov.get("source"):
        metas.append(("출처", _source_meta(ov["source"])))
    return _collect(metas, img)


def draw_list(ov: dict[str, Any]) -> Drawn:
    img = _blank()
    _panel(img, CARD_BOX)
    metas = []
    y = CARD_BOX["y"] + 40
    if ov.get("title"):
        t = text_meta(ov["title"], dict(font="nanum-square", size=52, color=COLORS["accent"],
                                        box={"x": 80, "y": y, "w": 920}, max_lines=1, min_size=38))
        metas.append(("목록 제목", t))
        y = int(t["text_box"]["y"] + t["text_box"]["h"] + 24)
    items = ov["items"]
    gap = (CARD_BOX["y"] + CARD_BOX["h"] - 40 - y) / max(1, len(items))
    for i, it in enumerate(items):
        m = text_meta(f"{i + 1}. {it}", dict(font="nanum-square", size=int(min(56, gap * 0.42)), color=COLORS["white"],
                                             box={"x": 90, "y": y + gap / 2, "w": 900}, anchor_y="center", align="left",
                                             max_lines=2, min_size=30), number_spans(it))
        metas.append((f"목록 {i + 1}", m))
        y += gap
    return _collect(metas, img)


def draw_note(ov: dict[str, Any]) -> Drawn:
    """맥락 보충 자막: 영상 위쪽에 작은 띠."""
    img = _blank()
    m = text_meta(ov["text"], dict(font="nanum-gothic", size=38, color="#111111", box={"x": 70, "y": 584, "w": 940},
                                   bg={"enabled": True, "color": "#F5F5F5", "opacity": 0.96, "pad_x": 22, "pad_y": 12,
                                       "radius": 12, "mode": "block"}, max_lines=2, min_size=30))
    return _collect([("배경 설명", m)], img)


DRAWERS = {"number": draw_number, "table": draw_table, "list": draw_list, "note": draw_note}
DATA_TYPES = {"number", "table", "list"}


def save_png(img: Image.Image, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


# ---------------------------------------------------------------- 안전영역 검사

def safe_zone_issues(name: str, b: dict[str, float]) -> list[str]:
    issues = []
    x0, y0, x1, y1 = b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]
    if y0 < SAFE["top"]:
        issues.append(f"{name}: 위쪽 상단 메뉴 영역(y<{SAFE['top']})에 걸침")
    if y1 > SAFE["bottom"]:
        issues.append(f"{name}: 아래 캡션 영역(y>{SAFE['bottom']})에 걸침 (끝 y={y1:.0f})")
    if x0 < SAFE["left"] or x1 > SAFE["right"]:
        issues.append(f"{name}: 좌우 가장자리를 벗어남")
    if y1 > SAFE["right_buttons_top"] and x1 > SAFE["right_buttons_x"]:
        issues.append(f"{name}: 오른쪽 버튼 열(x>{SAFE['right_buttons_x']}, y>{SAFE['right_buttons_top']})에 걸침")
    return issues


# ---------------------------------------------------------------- 계획 검사

def load_plan(path: Path) -> dict[str, Any]:
    plan = json.loads(path.read_text(encoding="utf-8"))
    base = path.parent
    for key in ("source", "subtitles"):
        if plan.get(key):
            p = Path(plan[key])
            plan[key] = str(p if p.is_absolute() else (base / p).resolve())
    return plan


def validate_reel(reel: dict[str, Any]) -> list[str]:
    errs = []
    for key in ("id", "cover_text", "clips", "caption", "hashtags", "pinned_comment"):
        if not reel.get(key):
            errs.append(f"'{key}' 항목이 없습니다.")
    tags = reel.get("hashtags") or []
    if len(tags) != 5:
        errs.append(f"해시태그는 정확히 5개여야 합니다(현재 {len(tags)}개).")
    if reel.get("caption") and not reel["caption"].rstrip().endswith("?"):
        errs.append("캡션 마지막 문장은 댓글로 답할 수 있는 질문(?)으로 끝나야 합니다.")
    for ov in reel.get("overlays", []):
        if ov.get("type") not in DRAWERS:
            errs.append(f"알 수 없는 카드 종류: {ov.get('type')} (number/table/list/note)")
    return errs


# ---------------------------------------------------------------- 렌더

def build_reel(plan: dict[str, Any], reel: dict[str, Any], out_root: Path, *, preview: bool = False,
               cues: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    errs = validate_reel(reel)
    if errs:
        raise ReelPlanError(f"[{reel.get('id')}] " + " / ".join(errs))
    media.require_ffmpeg()
    src = Path(plan["source"])
    if not src.exists():
        raise ReelPlanError(f"원본 영상이 없습니다: {src}")
    info = media.probe(src)
    media.validate_source(info)
    if cues is None:
        if not plan.get("subtitles"):
            raise ReelPlanError("자막(SRT/VTT) 경로가 없습니다. 모든 대사에 자막을 넣으려면 원본 자막이 필요합니다.")
        parsed = subtitles.parse_subtitles(Path(plan["subtitles"]).read_bytes())
        cues = parsed["cues"]

    tl = build_timeline(reel["clips"], info["duration_ms"])
    out_ms = tl.out_ms
    stem = render.safe_filename(f"{reel['id']}_{reel.get('slug') or 'reel'}", 60)
    out_dir = out_root / stem
    work = out_dir / "_layers"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    qa: list[dict[str, str]] = []
    warns: list[str] = []
    text_boxes: list[tuple[str, dict]] = []

    # 1) 레이어 그리기
    hook_ms = int(reel.get("hook_ms", 2000))
    hook = draw_hook(reel["cover_text"], reel.get("cover_kicker"))
    hook_png = save_png(hook.image, work / "hook.png")
    frame = draw_frame(reel.get("headline") or reel["cover_text"])
    frame_png = save_png(frame.image, work / "frame.png")
    text_boxes += hook.text_boxes + frame.text_boxes
    warns += hook.warnings + frame.warnings

    timed: list[dict[str, Any]] = []   # {png, start, end, z}
    for ci, c in enumerate(reel["clips"]):
        if c.get("section"):
            sec = draw_section(SECTION_LABELS.get(c["section"], c["section"]))
            s, e = tl.clip_spans[ci]
            timed.append({"png": save_png(sec.image, work / f"section_{ci + 1}.png"), "start": max(s, hook_ms), "end": e, "z": 1})
            text_boxes += sec.text_boxes
            warns += sec.warnings
    data_cards = []
    for oi, ov in enumerate(reel.get("overlays", [])):
        dr = DRAWERS[ov["type"]](ov)
        s, e = to_ms(ov["start"]), to_ms(ov["end"])
        if e <= s or s < 0:
            raise ReelPlanError(f"{oi + 1}번 카드 시간 오류: {ov['start']}–{ov['end']}")
        if e > out_ms + 1:
            warns.append(f"{oi + 1}번 카드가 영상 길이({out_ms / 1000:.1f}s)를 넘어 잘립니다.")
            e = out_ms
        if s < hook_ms:
            warns.append(f"{oi + 1}번 카드가 훅({hook_ms / 1000:.1f}s) 안에서 시작합니다.")
        timed.append({"png": save_png(dr.image, work / f"card_{oi + 1}_{ov['type']}.png"), "start": s, "end": e,
                      "z": 2 if ov["type"] != "note" else 3})
        text_boxes += dr.text_boxes
        warns += dr.warnings
        if ov["type"] in DATA_TYPES:
            data_cards.append((oi + 1, ov, e - s))
    timed.append({"png": hook_png, "start": 0, "end": hook_ms, "z": 4})

    subs, ledger, sub_warn = map_subtitles(cues, tl, reel.get("subtitle_fixes"))
    warns += sub_warn
    sub_layers = []
    for si, sc in enumerate(subs):
        m = layout.cached_text(sc["text"], sc["emphasis"], _style(**SUBTITLE_STYLE), EMPH)
        text_boxes.append((f"자막 {si + 1}", m["text_box"]))
        warns += [f"자막 {si + 1} '{sc['text']}': {w['message']}" for w in m["warnings"] if w["code"] != "auto_shrink"]
        sub_layers.append({"png": layout.overlay_path(m["key"]), "x": m["x"], "y": m["y"],
                           "start": sc["out_start_ms"], "end": sc["out_end_ms"], "z": 5})

    # 2) 영상 배치(원본 전체 보존 = 얼굴·자료가 잘리지 않음). 필요하면 계획의 video.crop으로 확대
    vstyle = {"box": dict(VIDEO_BOX), "fit": "contain", "crop": {"enabled": False, "x": 0, "y": 0, "w": 1, "h": 1}}
    if reel.get("video"):
        vstyle = layout.deep_merge(vstyle, reel["video"])
    place = layout.video_placement(vstyle, info["width"], info["height"])
    warns += [w["message"] for w in place["warnings"]]

    # 3) FFmpeg
    tmp_dir = config.TMP_DIR
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp = tmp_dir / f"reel_{stem}_{os.getpid()}{'_pv' if preview else ''}.part.mp4"
    args = _ffmpeg_args(src, tl, place, frame_png, sorted(timed, key=lambda t: t["z"]), sub_layers, out_ms,
                        bool(info["has_audio"]), preview, tmp)
    log: list[str] = []
    handle = media.ProcessHandle()
    code = media.run_ffmpeg(args, int(out_ms), None, handle, log)
    if code != 0:
        raise StudioError("RENDER_FAILED", "\n".join(log[-6:]))
    vinfo = render.verify_output(tmp, out_ms, preview, bool(info["has_audio"]))
    mp4 = out_dir / ("preview.mp4" if preview else "reel.mp4")
    os.replace(tmp, mp4)

    # 4) 표지·자막·검수용 장면
    cover = out_dir / "cover.jpg"
    hook.image.convert("RGB").save(cover, quality=95)
    grid = hook.image.convert("RGB").crop((0, GRID_CROP["top"], W, GRID_CROP["bottom"]))
    grid.save(out_dir / "cover_grid_3x4.jpg", quality=92)
    (out_dir / "reel.srt").write_text(subtitles.to_srt(
        [{"start_ms": c["out_start_ms"], "end_ms": c["out_end_ms"], "text": c["text"]} for c in subs]), encoding="utf-8-sig")
    contact = _contact_sheet(mp4, out_dir / "qa_frames.jpg", out_ms, tl, reel, subs)

    # 5) 검수
    dur = vinfo["duration_ms"]
    qa.append(_qa("첫 2초 결론", hook_ms >= HOOK_MIN_MS and hook_ms <= HOOK_MAX_MS and bool(reel["cover_text"].strip()),
                  f"0~{hook_ms / 1000:.1f}s 훅 카드: “{parse_markup(reel['cover_text'])[0].replace(chr(10), ' ')}”, "
                  f"첫 구간 = 원본 {tc(tl.clip_src[0][0])}–{tc(tl.clip_src[0][1])}"))
    qa.append(_qa("길이 45초 이하", dur <= MAX_MS, f"{dur / 1000:.2f}s"
                  + ("" if dur >= MIN_MS else f" (권장 35초보다 짧음)"), warn=dur < MIN_MS))
    qa.append(_qa("1080×1920 · H.264/AAC", True, f"{vinfo['width']}×{vinfo['height']} {vinfo['vcodec']}/{vinfo['acodec']}"))
    long_cards = [(i, o, d) for i, o, d in data_cards if o["type"] in ("number", "table")]
    short = [f"{i}번 {o['type']} {d / 1000:.1f}s" for i, o, d in long_cards if d < DATA_CARD_MIN_MS]
    qa.append(_qa("저장할 표·숫자 화면(3초 이상)", bool(long_cards) and not short,
                  ", ".join(f"{i}번 {o['type']} {d / 1000:.1f}s" for i, o, d in long_cards) or "숫자/표 카드 없음"))
    zone = [msg for n, b in text_boxes for msg in safe_zone_issues(n, b)]
    qa.append(_qa("인스타 버튼·캡션 영역 회피", not zone, "모든 글자 상자가 안전영역 안" if not zone else " / ".join(zone[:6])))
    grid_ok = all(GRID_CROP["top"] <= b["y"] and b["y"] + b["h"] <= GRID_CROP["bottom"]
                  for n, b in hook.text_boxes)
    qa.append(_qa("표지가 프로필 3:4 격자에서도 보임", grid_ok, "cover_grid_3x4.jpg 참고"))
    transcript = " ".join(l["original"] for l in ledger)
    src_nums = set(numbers_in(transcript))
    claims = [("표지", reel["cover_text"]), ("헤드라인", reel.get("headline") or "")]
    for ov in reel.get("overlays", []):
        claims.append((f"{ov['type']} 카드", json.dumps({k: v for k, v in ov.items() if k not in ("start", "end", "type", "source", "highlight_row")},
                                                       ensure_ascii=False)))
    claims += [("캡션", reel["caption"]), ("고정 댓글", reel["pinned_comment"])]
    unverified = []
    for label, txt in claims:
        for n in numbers_in(txt):
            if n not in src_nums and n not in reel.get("verified_numbers", []):
                unverified.append(f"{label}:{n}")
    qa.append(_qa("숫자가 원본 발언과 일치", not unverified,
                  "화면·캡션의 모든 숫자가 사용 구간 자막에 있음" if not unverified else
                  "사용 구간 자막에 없는 숫자 → 원본 다른 부분/출처 확인 후 verified_numbers에 등록: " + ", ".join(sorted(set(unverified)))))
    fix_list = [f"{a}→{b}" for l in ledger for a, b in l["fixes"]]
    qa.append(_qa("의미 보존(원문 대조)", not any("일부만" in w or "제외" in w for w in sub_warn),
                  f"원문 문장 {len(ledger)}개 그대로 사용, 교정 {len(fix_list)}건" + (f": {', '.join(fix_list)}" if fix_list else "")
                  + " — package.md의 원문 대조표로 최종 확인", warn=True))
    qa.append(_qa("자막 누락 없음", all(_covered(subs, p) for p in tl.pieces if p.dur > 800) and bool(subs),
                  f"자막 덩어리 {len(subs)}개"))

    pkg = {
        "id": reel["id"], "cover_text": parse_markup(reel["cover_text"])[0], "caption": reel["caption"],
        "hashtags": reel["hashtags"], "pinned_comment": reel["pinned_comment"],
        "source_ranges": [{"order": i + 1, "start": tc(a), "end": tc(b), "cuts": [[tc(x), tc(y)] for x, y in cuts],
                           "section": reel["clips"][i].get("section"),
                           "out": [round(tl.clip_spans[i][0] / 1000, 2), round(tl.clip_spans[i][1] / 1000, 2)]}
                          for i, (a, b, cuts) in enumerate(tl.clip_src)],
        "duration_s": round(dur / 1000, 2), "qa": qa, "warnings": warns, "ledger": ledger,
        "files": {"video": mp4.name, "cover": cover.name, "cover_grid": "cover_grid_3x4.jpg", "srt": "reel.srt",
                  "qa_frames": contact.name if contact else None},
    }
    (out_dir / "package.json").write_text(json.dumps(pkg, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "package.md").write_text(package_markdown(plan, reel, pkg), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    return {"dir": str(out_dir), **pkg}


def _covered(subs: list[dict], p: Piece) -> bool:
    mid = p.out_start + p.dur / 2
    return any(s["out_start_ms"] - 1500 <= mid <= s["out_end_ms"] + 1500 for s in subs)


def _qa(name: str, ok: bool, detail: str, warn: bool = False) -> dict[str, str]:
    status = "PASS" if ok and not warn else ("CHECK" if ok else "FAIL")
    return {"check": name, "status": status, "detail": detail}


def _ffmpeg_args(src: Path, tl: Timeline, place: dict, frame_png: Path, timed: list[dict], subs: list[dict],
                 out_ms: float, has_audio: bool, preview: bool, out_path: Path) -> list[str]:
    ff, _ = media.require_ffmpeg()
    out_s = out_ms / 1000
    args: list[str] = []
    for p in tl.pieces:
        args += ["-ss", f"{p.src_start / 1000:.3f}", "-t", f"{p.dur / 1000 + 0.5:.3f}", "-i", str(src)]
    n = len(tl.pieces)
    idx = n
    args += ["-f", "lavfi", "-t", f"{out_s:.3f}", "-i", f"color=c=black:s={W}x{H}:r={FPS}"]
    bg_idx = idx
    idx += 1
    args += ["-i", str(frame_png)]
    frame_idx = idx
    idx += 1
    layer_idx = []
    for t in timed + subs:
        args += ["-i", str(t["png"])]
        layer_idx.append(idx)
        idx += 1
    silent_idx = None
    if not has_audio:
        args += ["-f", "lavfi", "-t", f"{out_s:.3f}", "-i", f"anullsrc=r={render.AUDIO_RATE}:cl=stereo"]
        silent_idx = idx

    f: list[str] = []
    cat = ""
    for i, p in enumerate(tl.pieces):
        frames = int(round(p.dur * FPS / 1000))
        f.append(f"[{i}:v]setpts=PTS-STARTPTS,fps={FPS},tpad=stop_mode=clone:stop_duration=1,"
                 f"trim=end_frame={frames},setpts=PTS-STARTPTS[v{i}]")
        if has_audio:
            samples = int(round(p.dur * render.AUDIO_RATE / 1000))
            d = p.dur / 1000
            fade = min(0.012, d / 4)
            f.append(f"[{i}:a]asetpts=PTS-STARTPTS,aresample={render.AUDIO_RATE},aformat=sample_fmts=fltp:channel_layouts=stereo,"
                     f"apad,atrim=end_sample={samples},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d={fade:.3f},afade=t=out:st={max(0, d - fade):.3f}:d={fade:.3f}[a{i}]")
            cat += f"[v{i}][a{i}]"
        else:
            cat += f"[v{i}]"
    f.append(f"{cat}concat=n={n}:v=1:a={1 if has_audio else 0}" + ("[vc][ac]" if has_audio else "[vc]"))
    c = place["crop"]
    f.append(f"[vc]crop={c['w']}:{c['h']}:{c['x']}:{c['y']},scale={place['w']}:{place['h']}:flags=lanczos,setsar=1[vs]")
    f.append(f"[{bg_idx}:v]format=rgba[bg]")
    f.append(f"[bg][vs]overlay={place['x']}:{place['y']}:eof_action=repeat[s0]")
    f.append(f"[s0][{frame_idx}:v]overlay=0:0[s1]")
    last = "s1"
    for j, t in enumerate(timed + subs):
        nxt = f"s{j + 2}"
        x, y = t.get("x", 0), t.get("y", 0)
        f.append(f"[{last}][{layer_idx[j]}:v]overlay={x}:{y}:enable='between(t,{t['start'] / 1000:.4f},{t['end'] / 1000 - 0.0005:.4f})'[{nxt}]")
        last = nxt
    f.append(f"[{last}]" + ("scale=540:960:flags=bicubic," if preview else "") + "format=yuv420p[vout]")
    if has_audio:
        # 인스타그램 재생 기준(약 -14 LUFS)에 맞춘 1패스 음량 정규화
        f.append(f"[ac]loudnorm=I=-14:TP=-1.5:LRA=11,aresample={render.AUDIO_RATE},apad[aout]")
    else:
        f.append(f"[{silent_idx}:a]anull[aout]")
    args += ["-filter_complex", ";".join(f), "-map", "[vout]", "-map", "[aout]"]
    if preview:
        args += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "30"]
    else:
        args += ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-profile:v", "high", "-maxrate", "12M", "-bufsize", "24M"]
    args += ["-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", str(render.AUDIO_RATE), "-ac", "2",
             "-t", f"{out_s:.3f}", "-movflags", "+faststart", str(out_path)]
    return args


def _contact_sheet(mp4: Path, out: Path, out_ms: float, tl: Timeline, reel: dict, subs: list[dict]) -> Path | None:
    """검수용: 훅·각 구간·각 카드 시점의 실제 출력 프레임을 한 장에."""
    times = [0.5]
    times += [(s + e) / 2000 for s, e in tl.clip_spans]
    times += [(to_ms(o["start"]) + to_ms(o["end"])) / 2000 for o in reel.get("overlays", [])]
    times = sorted({round(min(t, out_ms / 1000 - 0.1) * 2) / 2 for t in times})[:12]
    tiles = []
    tmpd = out.parent / "_layers"
    tmpd.mkdir(exist_ok=True)
    for i, t in enumerate(times):
        p = tmpd / f"f{i}.png"
        try:
            media.extract_frame(mp4, p, t)
            with Image.open(p) as im:
                tiles.append((t, im.convert("RGB").resize((270, 480))))
        except Exception:
            continue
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
        # 안전영역 경계(빨강)
        sc = 270 / W
        d.rectangle([x + SAFE["left"] * sc, y + SAFE["top"] * sc, x + SAFE["right"] * sc, y + SAFE["bottom"] * sc], outline=(255, 60, 60))
        d.rectangle([x + SAFE["right_buttons_x"] * sc, y + SAFE["right_buttons_top"] * sc, x + 270, y + 480], outline=(255, 60, 60))
        d.text((x + 4, y + 486), f"{t:.1f}s", font=font, fill=(255, 255, 255))
    sheet.save(out, quality=88)
    return out


# ---------------------------------------------------------------- 문서

def package_markdown(plan: dict[str, Any], reel: dict[str, Any], pkg: dict[str, Any]) -> str:
    L = [f"# 릴스 {reel['id']} — {pkg['cover_text'].replace(chr(10), ' ')}", ""]
    L += [f"- 원본: `{Path(plan['source']).name}`", f"- 길이: **{pkg['duration_s']:.1f}초** · 1080×1920 · 9:16", ""]
    L += ["## 1. 파일", "", "| 항목 | 파일 |", "|---|---|",
          f"| 편집 완료 영상 | `{pkg['files']['video']}` |", f"| 표지 이미지 | `{pkg['files']['cover']}` (그리드 확인: `{pkg['files']['cover_grid']}`) |",
          f"| 자막 | `{pkg['files']['srt']}` |", f"| 검수용 장면 모음 | `{pkg['files']['qa_frames']}` |", ""]
    L += ["## 2. 표지 문구", "", "```", pkg["cover_text"], "```", ""]
    L += ["## 3. 인스타그램 캡션", "", "```", reel["caption"].strip(), "", " ".join(reel["hashtags"]), "```", ""]
    L += ["## 4. 해시태그 5개", "", " ".join(reel["hashtags"]), ""]
    L += ["## 5. 고정 댓글", "", "```", reel["pinned_comment"].strip(), "```", ""]
    L += ["## 6. 원본 롱폼 사용 구간", "", "| 릴스 순서 | 구성 | 원본 시작 | 원본 끝 | 잘라낸 부분 | 릴스 내 시각 |", "|---|---|---|---|---|---|"]
    for r in pkg["source_ranges"]:
        cuts = ", ".join(f"{a}–{b}" for a, b in r["cuts"]) or "-"
        L.append(f"| {r['order']} | {SECTION_LABELS.get(r['section'] or '', r['section'] or '-')} | {r['start']} | {r['end']} | {cuts} | {r['out'][0]:.1f}–{r['out'][1]:.1f}s |")
    L += ["", "## 7. 최종 검수", "", "| 항목 | 결과 | 내용 |", "|---|---|---|"]
    for q in pkg["qa"]:
        L.append(f"| {q['check']} | **{q['status']}** | {q['detail']} |")
    if pkg["warnings"]:
        L += ["", "### 경고", ""] + [f"- {w}" for w in pkg["warnings"]]
    L += ["", "## 8. 원문 대조표 (의미 왜곡 확인용)", "", "| 구간 | 원본 시각 | 원문 | 화면 자막 |", "|---|---|---|---|"]
    for l in pkg["ledger"]:
        same = "(동일)" if l["original"].replace("\n", " ") == l["shown"].replace("\n", " ") else l["shown"]
        L.append(f"| {l['clip']} | {l['src']} | {l['original'].replace(chr(10), ' ')} | {same} |")
    return "\n".join(L) + "\n"


def candidates_markdown(plan: dict[str, Any]) -> str:
    cands = plan.get("candidates") or []
    L = [f"# 릴스 후보 구간 — {plan.get('project_title', Path(plan['source']).stem)}", "",
         "| 순위 | 시작 | 종료 | 핵심 문장 | 선정 이유 | 릴스 |", "|---|---|---|---|---|---|"]
    for c in cands:
        L.append(f"| {c.get('rank', '')} | {c['start']} | {c['end']} | {c['key_sentence']} | {c['reason']} | {c.get('reel_id', '-')} |")
    return "\n".join(L) + "\n"
