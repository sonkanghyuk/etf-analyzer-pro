"""화면 템플릿 — 바이블 §7 카탈로그. 각 함수는 장면 값(p)을 받아 Slide(배경 + 등장 순서)를 만든다.

좌표·크기는 레퍼런스 1080p 프레임 실측값이다. 항목은 한 개가 한 단계(step)이고, plan.md의 cues 시각에 하나씩 나온다.
"""
from __future__ import annotations

import calendar as _cal
import datetime as dt
import functools
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import draw
from .brand import brand, color
from .draw import Pic, box, disc, frame, group, icon, lines, norm, number, text
from .motion import Slide

W, H = 1920, 1080


# ───────────────────────── 공통 ─────────────────────────
def canvas(p: dict, bg: str = "paper") -> Image.Image:
    img = {"paper": draw.paper, "white": draw.white, "news": draw.newspaper}[p.get("bg", bg)]().copy()
    if p.get("title"):
        L = brand()["layout"]["title"]
        t = text(p["title"], "title", L["px"], "ink", max_w=L["max_w"])
        img.paste(t.img, (int(L["cx"] - t.w / 2), int(L["cy"] - t.mid)), t.img)
    credit(img, p.get("credit"))
    return img


def credit_text(s: str) -> str:
    s = str(s).strip()
    return s if s.startswith("(") else f"({s})" if re.match(r"(출처|기준|단위|자료|직접|영상)", s) else f"(출처: {s})"


def credit(img: Image.Image, s: str | None) -> None:
    if s:
        C = brand()["layout"]["credit"]
        t = text(credit_text(s), "credit", C["px"], "credit", max_w=1500)
        img.paste(t.img, (int(C["right"] - t.w), int(C["cy"] - t.h / 2)), t.img)


def put(s: Slide, q: Pic, *, cx=None, x=None, right=None, cy=None, mid=None, top=None, base=None, fx="compress",
        step=None, **kw):
    X = x if x is not None else cx - q.w / 2 if cx is not None else right - q.w
    Y = cy - q.h / 2 if cy is not None else mid - q.mid if mid is not None else top if top is not None else base - q.base
    return s.add(q.img, X - q.ox, Y - q.oy, fx, step, **kw)


def items(p: dict, key: str = "data") -> list[dict]:
    """'라벨:값!|라벨:값' → [{label, value, raw, hi}] ('!' = 레드 강조). 값이 없으면 글자 항목."""
    out = []
    for raw in [x.strip() for x in str(p.get(key, "")).split("|") if x.strip()]:
        hi = raw.endswith("!")
        raw = raw.rstrip("!").strip() if hi else raw
        if ":" in raw:
            lab, val = raw.rsplit(":", 1)
            m = re.search(r"[+\-−]?\d[\d,]*\.?\d*", val)
            v = float(m.group(0).replace(",", "").replace("−", "-")) if m else None
            out.append({"label": norm(lab.strip()), "value": v, "raw": val.strip(), "hi": hi})
        else:
            out.append({"label": norm(raw), "value": None, "raw": "", "hi": hi})
    return out


def split(p: dict, key: str) -> list[str]:
    return [x.strip() for x in str(p.get(key, "")).split("|")] if p.get(key) else []


def shown(it: dict, unit: str = "%") -> str:
    """화면에 쓸 값: 숫자만 있으면 단위를 붙이고, 단위까지 적었으면 그대로."""
    return it["raw"] + unit if re.fullmatch(r"[+\-−]?[\d.,]+", it["raw"] or "x") else it["raw"]


def fmt(v: float, unit: str = "%") -> str:
    return (f"{v:,.1f}" if abs(v) < 1000 else f"{v:,.0f}") + unit


def scaled(q: Pic, k: float) -> Pic:
    if abs(k - 1) < 0.01:
        return q
    im = q.img.resize((max(1, round(q.img.width * k)), max(1, round(q.img.height * k))), Image.LANCZOS)
    return Pic(im, round(q.w * k), round(q.h * k), round(q.ox * k), round(q.oy * k), q.base * k, q.mid * k)


def label_rows(s: str, px: int, fill, max_w: float, gap: int = 12, role: str = "label") -> Pic:
    """'/' 로 줄을 나눈 라벨."""
    rows = [text(r.strip(), role, px, fill, max_w=max_w) for r in s.split("/")]
    return lines(rows, gap) if len(rows) > 1 else rows[0]


# ───────────────────────── 원형 링 ─────────────────────────
@functools.lru_cache(maxsize=8)
def _dial(dia: int) -> Pic:
    k = dia / 365

    def f(d, s, o):
        c, r1, r0 = o + dia / 2 * s, dia / 2 * s, 150 * k * s
        d.ellipse((c - r1, c - r1, c + r1, c + r1), fill=(228, 228, 226, 255), outline=(110, 111, 109, 255), width=2 * s)
        for i in range(110):
            a = i * 2 * np.pi / 110
            d.line((c + np.sin(a) * r0, c - np.cos(a) * r0, c + np.sin(a) * r1, c - np.cos(a) * r1),
                   fill=(104, 105, 103, 255), width=round(5 * k * s))
        r = 148.5 * k * s
        d.ellipse((c - r, c - r, c + r, c + r), fill=(0, 0, 0, 255))
        d.arc((c - r * 0.965, c - r * 0.965, c + r * 0.965, c + r * 0.965), 205, 300, fill=(62, 62, 62, 255), width=round(4 * k * s))
    return draw.add_shadow(draw.shape(dia, dia, f), 0, 4, 7, 90)


def _arc(value: float, scale: float, dia: int) -> tuple[Pic, dict]:
    k, ext = dia / 365, max(4.0, 360 * min(1.0, abs(value) / scale))
    a = (-90, -90 + ext) if value >= 0 else (-90 - ext, -90)

    def f(d, s, o):
        d.pieslice((o, o, o + dia * s, o + dia * s), *a, fill=(*color("up" if value >= 0 else "down"), 255))
        c, r = o + dia / 2 * s, 150 * k * s
        d.ellipse((c - r, c - r, c + r, c + r), fill=(0, 0, 0, 0))
    return draw.shape(dia, dia, f), {"extent": ext, "ccw": value < 0}


def _ring_row(s: Slide, its, centers, cy, dia, scale, unit):
    for k, (it, cx) in enumerate(zip(its, centers)):
        put(s, _dial(dia), cx=cx, cy=cy, fx="float")
        put(s, label_rows(it["label"], 58, "ink", 390), cx=cx, mid=cy + 253 * dia / 365, fx="float")
        if it["value"] is not None:
            a, kw = _arc(it["value"], scale, dia)
            put(s, a, cx=cx, cy=cy, fx="wheel", step=k, **kw)
            put(s, number(shown(it, unit), round(92 * dia / 365), "white", "label", max_w=dia * 0.72), cx=cx, mid=cy, fx="fade", step=k)


def rings(p: dict) -> Slide:
    """지수 현황 원형 링 1~5개. 플러스는 시계 방향 초록, 마이너스는 반대 방향 빨강. 한 바퀴 = scale(기본 8%)."""
    s, its = Slide(canvas(p), gap=9), items(p)
    n = max(1, len(its))
    pitch = 409 if n == 4 else min(520, 1690 / n)
    dia = int(min(365, pitch - 40))
    mx = max([abs(i["value"] or 0) for i in its] or [1])
    scale = float(p.get("scale", 8 if mx <= 8 else mx * 1.25))
    _ring_row(s, its, [960 + (k - (n - 1) / 2) * pitch for k in range(n)], 508, dia, scale, p.get("unit", "%"))
    return s


def equation(p: dict) -> Slide:
    """주가 + 환율 = 내 계좌. 두 값만 주면 계좌를 자동 계산한다."""
    s, its = Slide(canvas({"title": "주가 & 환율", **p}), gap=12), items(p)[:3]
    if len(its) == 2:
        a, b = its[0]["value"] or 0, its[1]["value"] or 0
        v = round(((1 + a / 100) * (1 + b / 100) - 1) * 100, 1)
        its.append({"label": p.get("result", "계좌"), "value": v, "raw": f"{v}", "hi": False})
    scale = float(p.get("scale", max(8, max(abs(i["value"] or 0) for i in its) * 1.25)))
    _ring_row(s, its, (424, 956, 1500), 518, 365, scale, "%")
    a, b = 44, 128
    c = [((b - a) / 2, 0), ((b + a) / 2, 0), ((b + a) / 2, (b - a) / 2), (b, (b - a) / 2), (b, (b + a) / 2), ((b + a) / 2, (b + a) / 2),
         ((b + a) / 2, b), ((b - a) / 2, b), ((b - a) / 2, (b + a) / 2), (0, (b + a) / 2), (0, (b - a) / 2), ((b - a) / 2, (b - a) / 2)]
    put(s, draw.polygon((b, b), c, "box", 6), cx=690, cy=518, fx="float")
    eq = box(122, 36, "box", line=6)
    put(s, group(122, 92, [(eq, 0, 0), (eq, 0, 56)]), cx=1228, cy=518, fx="float")
    return s


# ───────────────────────── 막대·선 ─────────────────────────
def _axis(s: Slide, x0=None, x1=None, y=None):
    A = brand()["layout"]["axis"]
    x0, x1, y = x0 or A["x0"], x1 or A["x1"], y or A["y"]
    put(s, draw.bar_line(int(x1 - x0), A["thick"]), x=x0, cy=y, fx="wipe_r", dur=9)


def vbar(p: dict) -> Slide:
    """세로 막대. '라벨:값' / 쌓기 '라벨:16.3/2.7'(뒤 값이 빨강) / inner='막대 안 글자|...'. 모두 음수면 아래로 자란다."""
    s, its = Slide(canvas(p)), items(p)
    unit, inner = p.get("unit", "%"), split(p, "inner")
    n = max(1, len(its))
    pitch = min(660, 1400 / n)
    bw = {1: 360, 2: 330, 3: 282, 4: 230}.get(n, pitch * 0.66)
    x0 = 960 - pitch * (n - 1) / 2
    parts = []
    for it in its:
        seg = [float(v.replace(",", "")) for v in re.findall(r"-?[\d.,]*\d", it["raw"])] if "/" in it["raw"] else [it["value"] or 0]
        parts.append(seg)
    tot = [sum(q) for q in parts]
    neg = all(v <= 0 for v in tot) and any(tot)
    mx = float(p.get("max", max(abs(v) for v in tot) or 1))
    lo = float(p.get("min", 0))
    A, full = brand()["layout"]["axis"], brand()["layout"]["bar_max_h"]
    y = 300 if neg else A["y"]
    span = max(700, pitch * (n - 1) + bw + 170)
    _axis(s, max(120, 960 - span / 2), min(1800, 960 + span / 2), y)
    lab_px = min(50, *(draw.fit_px(i["label"].split("/")[0], "label", 50, pitch - 24) for i in its)) if its else 50
    for k, it in enumerate(its):
        cx = x0 + k * pitch
        put(s, label_rows(it["label"], lab_px, "ink", pitch - 16), cx=cx, mid=None if not neg else y - 48,
            top=None if neg else y + 34, fx="fade", delay=6)
        acc = 0.0
        for j, v in enumerate(parts[k]):
            h = max(6, full * (abs(v) - (lo if j == 0 else 0)) / (mx - lo))
            col = "red" if (j > 0 or it["hi"]) else p.get("color", "navy")
            b = box(bw, h, col, line=2)
            top = y + acc if neg else y - 4 - acc - h
            put(s, b, cx=cx, top=top, fx="wipe_d" if neg else "wipe_u", step=k, dur=10, delay=j * 8)
            if len(parts[k]) > 1 and j == 0 and h > 70:
                put(s, number(f"{v:g}{unit}", 58, "white", max_w=bw - 24), cx=cx, mid=top + h - 54, fx="fade", step=k, delay=8)
            acc += h
        d = 8 * (len(parts[k]) - 1) + 3
        val = (f"+{parts[k][-1]:g}{unit}" if len(parts[k]) > 1 else shown(it, unit))
        red = it["hi"] or len(parts[k]) > 1
        t = number(val, 64, "red" if red else "ink", max_w=pitch - 14)
        put(s, t, cx=cx, mid=(y + acc + 66) if neg else (y - 4 - acc - 66), step=k, delay=d)
        if k < len(inner) and inner[k] and not neg:
            q = label_rows(inner[k], 46, "white", bw - 24)
            put(s, q, cx=cx, top=y - 30 - q.h, fx="fade", step=k, delay=d + 4)
    if p.get("avg"):        # 평균 점선
        v = float(p["avg"])
        yy = y + full * abs(v) / mx if neg else y - full * (v - lo) / (mx - lo)
        dash = group(1500, 8, [(box(34, 7, "red"), i * 56, 0) for i in range(27)])
        put(s, dash, x=210, cy=yy, fx="wipe_r", step=n, dur=18)
        put(s, text(p.get("avg_label", f"평균 {v:g}{unit}"), "label", 44, "red"), right=1800, mid=yy - 38, step=n, delay=10)
    return s


def hbar(p: dict) -> Slide:
    """가로 비교 막대. style=button|folder|jar|label, note='막대 위 작은 글자|...', inner='회색 칸 두 줄(/로 구분)|...', side='오른쪽 글자/강조|...'"""
    s, its = Slide(canvas(p), gap=14), items(p)
    n = max(1, len(its))
    style = p.get("style", "button" if n <= 4 else "label")
    unit, note, inner, side, tint = p.get("unit", "%"), split(p, "note"), split(p, "inner"), split(p, "side"), split(p, "tint")
    h = {1: 170, 2: 158, 3: 150, 4: 126, 5: 104, 6: 88}.get(n, max(46, 560 / n))
    pitch = {1: 0, 2: 312, 3: 249, 4: 186, 5: 150, 6: 125}.get(n, 745 / n)
    if style == "jar":
        h, pitch = min(h, 176), max(pitch, 342) if n == 2 else pitch
    y0 = 556 - pitch * (n - 1) / 2 + (14 if style == "folder" else 0)
    k_ic = h / 158 if style in ("button", "label") else min(1.0, pitch / 300 if style == "jar" else pitch / 236, 1.0) if n > 1 else 1
    x_ic = 270 if n <= 4 else 240
    gx = 0
    if inner:
        gx = max(text(r.strip(), "label", round(h * 0.29)).w for q in inner for r in q.split("/")) + 70
    ic_w = {"button": 296, "label": 296, "folder": 296, "jar": 292}[style] * k_ic
    x_bar = x_ic + ic_w - 26
    room = (1340 if side else 1770) - x_bar - gx
    vals = [abs(i["value"] or 0) for i in its]
    mx = float(p.get("max", max(vals) if vals and max(vals) else 1))
    lw = max(4, round(8 * min(1, h / 150)))
    for k, it in enumerate(its):
        cy = y0 + k * pitch
        ic = {"folder": lambda t: draw.folder(t), "jar": lambda t: draw.jar(t, tint[k] if k < len(tint) else "blue"),
              "button": lambda t: draw.button(t, "red" if it["hi"] or p.get("label_color") == "red" else p.get("label_color", "gray")),
              "label": lambda t: draw.button(t, "gray")}[style](it["label"])
        ic = scaled(ic, k_ic)
        v = number(shown(it, unit), round(h * 0.46), "white", "label")
        nt = text(note[k], "label", round(h * 0.28), "white") if k < len(note) and note[k] else None
        need = max(v.w, nt.w if nt else 0) + 70
        L = max(60, room * vals[k] / mx)
        inside = L >= need
        bw = int(26 + gx + L)
        layers = [(box(bw, h, "red" if it["hi"] and style != "button" else p.get("color", "navy"), line=lw, radius=round(h * 0.15)), 0, 0)]
        if gx:
            layers.append((box(26 + gx, h, "gray", line=lw, radius=round(h * 0.15)), 0, 0))
            if k < len(inner):
                q = lines([text(r.strip(), "label", round(h * 0.29), "white") for r in inner[k].split("/")], round(h * 0.09), "right")
                layers.append((q, 26 + gx - 34 - q.w, h / 2 - q.h / 2))
        if inside:
            if nt:
                layers += [(nt, bw - 30 - nt.w, h * 0.26 - nt.mid), (v, bw - 30 - v.w, h * 0.66 - v.mid)]
            else:
                layers.append((v, bw - 34 - v.w, h / 2 - v.mid))
        put(s, group(bw, h, layers), x=x_bar, cy=cy, fx="peek_l", step=k, delay=6)
        s.add(ic.img, x_ic - ic.ox, cy - ic.mid - ic.oy, "fly_r" if style in ("folder", "jar") else "compress", k, front=True)
        if not inside:
            t = number(shown(it, unit), round(h * 0.46), "red" if it["hi"] else "ink", "label")
            put(s, t, x=x_bar + bw + 22, mid=cy, step=k, delay=16)
        if k < len(side) and side[k]:
            a, _, b = side[k].partition("/")
            rows = [text(a, "title", 54, "ink", max_w=400)] + ([text(b, "title", 66, "red", max_w=400)] if b else [])
            q = lines(rows, 26) if b else rows[0]
            put(s, q, cx=1585, cy=cy, step=k, delay=22)
    return s


def line(p: dict) -> Slide:
    """꺾은선. 한 줄: data="'26.12:1.4|'27.03:2.7" / 여러 줄: x="1월|2월|..." data="PPI:4.0,4.1,...!|CPI:3.3,..." show=last|all|max"""
    s, unit = Slide(canvas(p), gap=20), p.get("unit", "%")
    if p.get("x"):
        xs = split(p, "x")
        series = []
        for raw in split(p, "data"):
            hi = raw.endswith("!")
            nm, _, v = raw.rstrip("!").partition(":")
            series.append((nm.strip(), [float(q) for q in v.replace(" ", "").split(",") if q], hi))
        show = p.get("show", "last")
    else:
        its = items(p)
        xs, series, show = [i["label"] for i in its], [("", [i["value"] or 0 for i in its], its[-1]["hi"] if its else False)], p.get("show", "all")
    n = max(2, len(xs))
    pitch = 1535 / n
    px = [190 + pitch * (i + 0.5) for i in range(n)]
    if len(series) > 1:       # 위에 있는 선이 첫 번째가 되게(이름표를 바깥쪽에 두기 위해)
        series.sort(key=lambda q: -sum(q[1]) / max(1, len(q[1])))
    allv = [v for _, q, _ in series for v in q]
    lo, hi_ = float(p.get("min", min(allv))), float(p.get("max", max(allv)))
    Y = lambda v: 640 - (v - lo) / ((hi_ - lo) or 1) * 310
    _axis(s, 190, 1725, 768)
    lab_px = min(50, *(draw.fit_px(x, "label", 50, pitch - 14) for x in xs))
    for i, x in enumerate(xs):
        put(s, text(x, "label", lab_px), cx=px[i], mid=828, fx="fade", delay=6)
    pal = ["navy", "gray", "steel", "caption"] if any(q[2] for q in series) else ["navy", "red", "gray", "steel"]
    dense = n > 14
    for k, (nm, v, hi) in enumerate(series):
        c = "red" if hi else pal[[q[0] for q in series if not q[2]].index(nm) % 4 if len(series) > 1 else 0]
        pts = [(px[i], Y(q)) for i, q in enumerate(v)]
        q, x, y = draw.polyline(pts, 18 if len(series) > 1 else 14, c, 0 if dense else (50 if len(series) > 1 else 42))
        s.add(q.img, x, y, "wipe_r", k, dur=22)
        idx = {"all": range(len(v)), "last": [len(v) - 1], "max": sorted({int(np.argmax(v)), len(v) - 1})}.get(show, [])
        for i in idx:
            up = not (len(series) > 1 and k > 0 and Y(v[i]) > Y(series[0][1][min(i, len(series[0][1]) - 1)]))
            one = len(series) == 1
            t = number(f"{v[i]:g}{unit}" if v[i] % 1 else f"{v[i]:.1f}{unit}", 60 if one else 46, "ink", "number" if one else "label",
                       small=1.0, max_w=pitch * 1.5 if n < 8 else 200)
            put(s, t, cx=pts[i][0], mid=pts[i][1] + (-62 if up else 66), step=k, delay=round(22 * i / max(1, len(v) - 1)))
        if nm and len(series) > 1:
            free = [j for j in range(1, len(v) - 1) if all(abs(j - i) > 1 for i in idx)] or [0]
            j = free[min(k * 3, len(free) - 1)]
            up = k == 0
            put(s, text(nm, "label", 50, c), cx=pts[j][0], mid=pts[j][1] + (-72 if up else 76), step=k, delay=12)
    return s


def _node(hi: bool) -> Pic:
    return group(121, 121, [(disc(121, "black"), 0, 0), (disc(82, "red" if hi else "white"), 19.5, 19.5)])


def nodes(p: dict) -> Slide:
    """노드 라인(단계·연표·전망 비교). items='이름:설명줄1/설명줄2|이름:설명!|이름!:설명' 이름은 선 아래 검정, 설명은 선 위 회색.
    설명 끝 ! = 설명과 원을 빨강, 이름 끝 ! = 이름과 원을 빨강."""
    s, its = Slide(canvas(p), gap=14), items(p, "items" if p.get("items") else "data")
    n = max(2, len(its))
    pitch = min(660, 1326 / (n - 1)) if n > 1 else 0
    x0, y = 960 - pitch * (n - 1) / 2, 578
    put(s, draw.bar_line(int(pitch * (n - 1) + 60), 30), x=x0 - 30, cy=y, fx="wipe_r", dur=22)
    for k, it in enumerate(its):
        cx = x0 + k * pitch
        nhi = it["label"].endswith("!")
        put(s, _node(it["hi"] or nhi), cx=cx, cy=y, step=k)
        if it["raw"]:
            rows = [text(r.strip(), "label", 64 if it["hi"] else 52, "red" if it["hi"] else "gray", max_w=pitch - 26 if n > 2 else 620) for r in it["raw"].split("/")]
            q = lines(rows, 20) if len(rows) > 1 else rows[0]
            put(s, q, cx=cx, top=488 - q.h, fx="fade", step=k, delay=6)
        put(s, label_rows(it["label"].rstrip("!"), 57, "red" if nhi else "ink", pitch - 20 if n > 2 else 620, role="title"), cx=cx, top=664, fx="fade", step=k, delay=6)
    if p.get("note"):
        put(s, text(p["note"], "label", 60, "ink", max_w=1500), cx=960, mid=850, step=len(its))
    return s


def slider(p: dict) -> Slide:
    """축 위에서 빨간 점이 값까지 미끄러진다. data='과거 평균:-6.5%|현재:-10.7%' max=-10.7 left='나스닥' right='등락률'. 두 줄이면 data2/left2/right2/max2."""
    s = Slide(canvas(p), gap=20)
    rows = [r for r in ("", "2") if p.get("data" + r)]
    x0, x1, step = 300, 1560, 0
    for j, r in enumerate(rows):
        y = (610 if len(rows) == 1 else 376 + j * 326)
        its = items(p, "data" + r)
        mx = float(p.get("max" + r, max((abs(i["value"] or 0) for i in its), default=1) * (1 if len(its) > 1 else 1.25)))
        put(s, draw.bar_line(x1 - x0 + 60, 30), x=x0, cy=y, fx="wipe_r", dur=15)
        put(s, _node(False), cx=x1, cy=y, fx="fade", delay=10)
        if p.get("left" + r):
            put(s, text(p["left" + r], "label", 54, "caption"), x=x0 + 12, mid=y + (62 if len(rows) == 1 else -52), fx="fade", delay=8)
        if p.get("right" + r):
            put(s, text(p["right" + r], "label", 56, "caption", max_w=420), cx=x1, mid=y + 108, fx="fade", delay=10)
        qs, cs = [], [x0 + 60 + (x1 - x0 - 60) * min(1.0, abs(i["value"] or 0) / abs(mx)) for i in its]
        for it in its:
            q = number(shown(it, p.get("unit", "%")), 80, "ink")
            qs.append(lines([text(it["label"], "label", 54, "caption", max_w=480), q], 22) if it["label"] else q)
        lx = list(cs)
        for a in range(len(qs) - 1, 0, -1):
            over = (qs[a].w + qs[a - 1].w) / 2 + 36 - (lx[a] - lx[a - 1])
            if over > 0:
                lx[a] = min(lx[a] + over / 2, 1880 - qs[a].w / 2)
                lx[a - 1] = min(lx[a - 1], lx[a] - (qs[a].w + qs[a - 1].w) / 2 - 36)
        for a, cx in enumerate(cs):
            dot = _node(True)
            put(s, dot, cx=cx, cy=y, fx="slide", step=step, dur=28, frm=(x0 + 60 - 60 - dot.ox, y - 60 - dot.oy), grow=8)
            put(s, qs[a], cx=lx[a], top=y - 92 - qs[a].h, step=step, delay=22)
            step += 1
    if p.get("note"):
        a, _, b = p["note"].partition(":")
        q = text([(a + " ", "title", 64, "ink"), (b, "title", 116, "red")] if b else a, "title", 64)
        put(s, q, cx=960, mid=840 if len(rows) == 1 else 880, step=step)
    return s


# ───────────────────────── 비중·칸 ─────────────────────────
def _squarify(vals: list[float], x, y, w, h) -> list[tuple]:
    out, rest = [], list(vals)
    tot = sum(rest) or 1
    area = [v / tot * w * h for v in rest]
    while area:
        short, row, best = min(w, h), [], 1e9
        while area:
            t = row + [area[0]]
            sm = sum(t)
            worst = max(max(short * short * a / sm ** 2, sm ** 2 / (short * short * a)) for a in t)
            if row and worst > best:
                break
            row, best = t, worst
            area.pop(0)
        sm = sum(row)
        th = sm / short
        pos = 0.0
        for a in row:
            ln = a / th
            out.append((x, y + pos, th, ln) if w >= h else (x + pos, y, ln, th))
            pos += ln
        if w >= h:
            x, w = x + th, w - th
        else:
            y, h = y + th, h - th
    return out


def treemap(p: dict) -> Slide:
    """비중 타일. 첫 항목(또는 '!')은 빨강, 두 번째 네이비, 나머지 회색."""
    s, its, unit = Slide(canvas(p), gap=8), items(p), p.get("unit", "%")
    its = sorted(its, key=lambda i: (i["label"] == "기타", -(i["value"] or 0)))
    shade = ["gray", "#7B7C7A", "#BDBEBC", "white"]
    any_hi = any(i["hi"] for i in its)
    for k, (it, (x, y, w, h)) in enumerate(zip(its, _squarify([i["value"] or 0.01 for i in its], 250, 194, 1420, 700))):
        c = "red" if it["hi"] or (not any_hi and k == 0) else "navy" if k <= 1 else shade[min(k - 2, 3)]
        b = box(w - 3, h - 3, c)
        ink = "gray" if c in shade[2:] else "white"
        nm = text(it["label"], "label", int(min(76, h * 0.24, w * 0.28)), ink, max_w=w - 24)
        v = number(shown(it, unit), int(min(96, h * 0.3, w * 0.32)), ink, max_w=w - 24)
        q = lines([nm, v], int(min(24, h * 0.06)))
        put(s, group(w - 3, h - 3, [(b, 0, 0), (q, (w - 3 - q.w) / 2, (h - 3 - q.h) / 2)]), x=x, top=y, fx="wipe_r", dur=12, step=k)
    return s


def grid(p: dict) -> Slide:
    """100칸 비율 그림. data='가동 중:30|심사 통과:65|탈락:5!'"""
    s, its = Slide(canvas(p), gap=20), items(p)
    tot = sum(i["value"] or 0 for i in its) or 1
    pal, cell, k0 = ["gray", "navy", "steel"], [], 0
    cols, cw, ch, px, py = 20, 84, 98, 88.7, 142
    for i, it in enumerate(its):
        cnt = round((it["value"] or 0) / tot * 100) if i < len(its) - 1 else 100 - k0
        cell.append((k0, k0 + cnt, "red" if it["hi"] else pal[i % 3], it))
        k0 += cnt
    empty = box(cw, ch, "box", line=10)
    g = group(cols * px, 5 * py, [(empty, (j % cols) * px, (j // cols) * py) for j in range(100)])
    put(s, g, x=74, top=210, fx="bars")
    for i, (a, b, c, it) in enumerate(cell):
        q = box(cw, ch, c, line=10)
        for r in range(5):
            js = [j for j in range(a, b) if j // cols == r]
            if js:
                w = (js[-1] - js[0]) * px + cw
                put(s, group(w, ch, [(q, (j - js[0]) * px, 0) for j in js]), x=74 + (js[0] % cols) * px, top=210 + r * py, fx="wipe_r",
                    dur=10, step=i, delay=r * 3)
    return s


# ───────────────────────── 표·달력 ─────────────────────────
def _ellipsis(t: str, role: str, px: int, w: float) -> str:
    if draw.width(t, role, px) <= w:
        return t
    while t and draw.width(t + "…", role, px) > w:
        t = t[:-1]
    return t.rstrip() + "…"


def _tables_at(n: int) -> list[tuple[int, int, int, int]]:
    """표 상자 자리 (왼쪽, 위, 폭, 최대 줄 수)."""
    if n == 1:
        return [(310, 226, 1300, 10)]
    if n == 2:
        return [(158, 226, 768, 10), (990, 226, 768, 10)]
    return [(84, 222, 556, 11), (680, 222, 556, 4), (680, 645, 556, 4), (1276, 222, 556, 4), (1276, 645, 556, 4)]


def table(p: dict) -> Slide:
    """순위·하락률 표. heads='빅테크|고배당' data1='엔비디아,NVDA:-41.9:^0.3|...' data2=... total1='총 순매수:9,080억원'
    셋째 칸 ^0.3/v0.3 = 변동 배지(위/아래), 줄 끝 '!' = 초록 체크. 상자는 1·2·5개. note='단위: %' 는 상자 오른쪽 위 글자."""
    s = Slide(canvas(p), gap=12)
    tabs = [k for k in (f"data{i}" for i in range(1, 6)) if p.get(k)] or ["data"]
    heads, unit, notes = split(p, "heads") or [""] * len(tabs), p.get("unit", "%"), split(p, "note")
    spots, many = _tables_at(len(tabs)), len(tabs) > 2
    marks, top_all = [], 0.0
    if many:                  # 상자가 여럿이면 막대 길이 기준을 모두 같게
        vals = [re.search(r":\s*(-?[\d.]+)", raw) for key in tabs for raw in split(p, key)]
        top_all = max((abs(float(m.group(1))) for m in vals if m), default=0)
    for t, key in enumerate(tabs):
        rows = []
        for raw in split(p, key):
            hi = raw.endswith("!")
            c = [q.strip() for q in raw.rstrip("!").split(":")]
            m = re.search(r"-?[\d.,]*\d", c[1]) if len(c) > 1 else None
            rows.append((c[0].split(","), float(m.group(0).replace(",", "")) if m else 0.0, c[1] if len(c) > 1 else "",
                         c[2] if len(c) > 2 else "", hi))
        x, top, bw, cap = spots[t]
        n = max(1, len(rows))
        pitch = 61 if many else min(66, 660 / n)
        px = round(min(35 if many else 40, pitch * 0.62)) if len(tabs) > 1 else round(min(48, pitch * 0.7))
        h = pitch * (cap if many else n) + (26 if many else 40)
        neg = sum(r[1] < 0 for r in rows) > n / 2
        head = text(heads[t] if t < len(heads) else "", "label", 38 if many else 40, "white", max_w=bw - 60)
        fr = [(frame(bw, h, 6), 0, 60)]
        if head.w > 4:
            tw = max(head.w + 44, bw * (0.34 if many else 0.27))
            fr += [(box(tw, 62, "black"), 0, 0), (head, tw / 2 - head.w / 2, 31 - head.mid)]
        if t < len(notes) and notes[t]:
            q = text(f"({notes[t]})", "label", 30)
            fr.append((q, bw - q.w - 14, 34 - q.mid))
        # 이름 칸: 코드가 있으면 두 칸, 길면 왼쪽 정렬 + 말줄임
        long = max((draw.width(r[0][0], "label", px) for r in rows if len(r[0]) == 1), default=0) > bw * 0.3
        nw = 0.52 if long else 0.335
        names, bars, mx = [], [], top_all or max((abs(r[1]) for r in rows), default=1) or 1
        for i, (nm, v, raw, bd, hi) in enumerate(rows):
            cy = 60 + (13 if many else 22) + pitch * (i + 0.5)
            if len(nm) > 1:
                a = text(nm[0], "label", px, "ink", max_w=bw * 0.29)
                b = text(nm[1], "label", px, "ink", max_w=bw * 0.18)
                names += [(a, bw * (0.21 if many else 0.16) - a.w / 2, cy - a.mid), (b, bw * (0.53 if many else 0.445) - b.w / 2, cy - b.mid)]
            elif long:
                a = text(_ellipsis(nm[0], "label", px, bw * (0.49 if not neg else 0.62)), "label", px)
                names.append((a, 18, cy - a.mid))
            else:
                a = text(nm[0], "label", px, "ink", max_w=bw * (0.32 if not neg else 0.5))
                names.append((a, bw * (0.17 if not neg else 0.27) - a.w / 2, cy - a.mid))
            vt = text(raw + (unit if re.fullmatch(r"[+\-−]?[\d.,]+", raw) else ""), "label", px, "ink")
            if neg:
                L = bw * (0.33 if many or long else 0.45) * abs(v) / mx
                bars += [(draw.grad_bar(L, pitch - 8), bw - 22 - L, cy - (pitch - 8) / 2), (vt, bw - 26 - vt.w, cy - vt.mid)]
            else:
                L = bw * (0.955 - nw) * abs(v) / mx
                bars += [(draw.grad_bar(L, pitch - 8, True), bw * nw, cy - (pitch - 8) / 2), (vt, bw * nw + 8, cy - vt.mid)]
            if hi:
                marks.append((_tick(100), x + (bw * (nw + 0.225) if not neg else bw * 0.5), top - 74 + cy, "fly_r"))
            if bd:
                up = not bd.startswith("v")
                q = draw.badge(re.sub(r"[\^v]", "", bd), up)
                k = (pitch + 2) / 66
                marks.append((scaled(q, k), x + bw - 30 - vt.w - q.w * k / 2, top - 60 + cy + (-22 if up else 22) * k, "compress"))
        put(s, group(bw, h + 60, fr + names), x=x, top=top - 60, fx="bars", delay=t * 4)
        put(s, group(bw, h + 60, bars), x=x, top=top - 60, fx="wipe_d", dur=14, step=t)
        tl = split(p, f"total{t + 1}")
        if tl:
            a, _, b = tl[0].partition(":")
            q = lines([text(a, "label", 32), number(b, 52, "ink", "label")], 14, "right")
            put(s, q, right=x + bw - 26, top=top + h - q.h - 14, step=t, delay=10)
    for q, cx, cy, fx in marks:
        put(s, q, cx=cx, cy=cy, fx=fx, step=len(s.steps))
    return s


def _tick(size: int) -> Pic:
    k = size / 100
    pts = [(4, 56), (22, 38), (40, 56), (80, 8), (97, 24), (42, 92)]
    return draw.polygon((size, size), [(x * k, y * k) for x, y in pts], "#58C76A", 6)


WD = "월화수목금"


def calendar(p: dict) -> Slide:
    """배당락일 달력. month=2026-12 hl=2026-12-21~2027-01-01 items='12/23 메드트로닉(MDT)|...'"""
    s, its = Slide(canvas(p), gap=9), split(p, "items")
    y, m = [int(v) for v in str(p.get("month", dt.date.today().strftime("%Y-%m"))).split("-")[:2]]
    wide = not its
    x0, bw = (166, 808) if not wide else (400, 1120)
    col = bw / 5
    weeks = [[d for d in w[:5]] for w in _cal.Calendar(0).monthdatescalendar(y, m) if any(d.month == m for d in w[:5])]
    cells = [(box(bw, 82, "black"), 0, 0), (box(bw, 3, "black"), 0, 88)]
    for i, c in enumerate(WD):
        t = text(c, "label", 48, "white")
        cells.append((t, col * (i + 0.5) - t.w / 2, 41 - t.mid))
    pitch = min(106, 530 / len(weeks))
    if p.get("hl"):
        a, _, b = str(p["hl"]).partition("~")
        a, b = dt.date.fromisoformat(a), dt.date.fromisoformat(b or a)
        rows = [i for i, w in enumerate(weeks) if any(a <= d <= b for d in w)]
        if rows:
            put(s, box(bw, pitch * len(rows) + 6, "#BDBEBC", radius=22), x=x0, top=226 + 120 + rows[0] * pitch, fx="fade", step=0)
    for r, w in enumerate(weeks):
        for i, d in enumerate(w):
            if d < dt.date(y, m, 1):
                continue
            t = text(str(d.day), "label", 60, "ink")
            cells.append((t, col * (i + 0.5) - t.w / 2, 120 + pitch * (r + 0.5) - t.mid))
    put(s, group(bw, 130 + pitch * len(weeks), cells), x=x0, top=226, fx="bars", front=True)
    for k, it in enumerate(its):
        yy = 266 + k * min(134, 640 / max(1, len(its)))
        put(s, group(700, 96, [(_check_box(), 0, 0)] + [(q := text(it, "label", 50, "ink", max_w=610), 108, 58 - q.mid)]), x=1064, cy=yy,
            fx="wipe_r", step=k + (1 if p.get("hl") else 0))
    return s


def _check_box() -> Pic:
    def f(d, s, o):
        d.rectangle((o + 2 * s, o + 26 * s, o + 72 * s, o + 94 * s), outline=(0, 0, 0, 255), width=6 * s, fill=(222, 223, 220, 255))
        d.line([(o + 22 * s, o + 56 * s), (o + 38 * s, o + 76 * s), (o + 88 * s, o + 4 * s)], fill=(0, 0, 0, 255), width=6 * s, joint="curve")
    return draw.shape(96, 96, f)


def schedule(p: dict) -> Slide:
    """한 주 일정. days='21|22:수페 생일|23:PCE/3Q GDP|24:조기 폐장|25:휴장' icons='|cake|||xmas'"""
    s, its, ic = Slide(canvas({"title": "다음주 일정", **p}), gap=10), items(p, "days"), split(p, "icons")
    bw, col = 1608, 1608 / 5
    cells = [(box(bw, 90, "black"), 0, 0)]
    for i, c in enumerate(WD):
        t = text(c, "label", 52, "white")
        cells.append((t, col * (i + 0.5) - t.w / 2, 45 - t.mid))
        if i < len(its):
            t = text(its[i]["label"], "label", 58)
            cells.append((t, col * (i + 0.5) - t.w / 2, 158 - t.mid))
    put(s, group(bw, 200, cells), x=154, top=226, fx="bars")
    k = 0
    for i, it in enumerate(its[:5]):
        cx = 154 + col * (i + 0.5)
        if it["raw"]:
            q = label_rows(it["raw"], 48, "red" if it["hi"] else "ink", col - 20, 22)
            put(s, q, cx=cx, cy=500, step=k)
        if i < len(ic) and ic[i]:
            put(s, icon(ic[i], 190, p.get("_dir")), cx=cx, cy=690, fx="zoom", step=k, delay=6)
        if it["raw"] or (i < len(ic) and ic[i]):
            k += 1
    return s


# ───────────────────────── 이슈·흐름·아이콘 ─────────────────────────
def hub(p: dict) -> Slide:
    """중요 이슈 N가지. 흰 헤드라인 상자가 누적된다. show=k: k번째까지(마지막만 왼쪽에서 날아옴)."""
    its = items(p, "items")
    s = Slide(canvas({"title": f"중요 이슈 {len(its)}가지", **p}, "news"), gap=12, lead=8)
    show = int(p.get("show", 0)) or len(its)
    pitch = min(147, 735 / max(1, len(its)))
    h = round(pitch * 0.755)
    for k, it in enumerate(its[:show]):
        t = text(it["label"], "label", round(h * 0.6), "ink", max_w=1560)
        b = box(t.w + 44, h, "white", line=3, shadow=True)
        g = group(t.w + 44, h, [(b, 0, 0), (t, 22, h / 2 - t.mid)])
        settled = p.get("show") and k < show - 1
        put(s, g, cx=961, top=203 + k * pitch, fx="cut" if settled else "fly_l", step=None if settled else (0 if p.get("show") else k))
    return s


def flow(p: dict) -> Slide:
    """흐름도. items='3억원/현금 > 6,616주!/SCHD > 208만원/분기 배당 > 45주!/SCHD' 4개까지 한 줄, 넘으면 두 줄.
    loop=1: 마지막에서 두 번째로 되돌아가는 빨간 화살표(4개면 계단 배치)."""
    s = Slide(canvas(p), gap=16)
    its = [q.strip() for q in str(p.get("items", "")).split(">") if q.strip()]
    n, ic, loop = len(its), split(p, "icons"), str(p.get("loop", "")) == "1"
    per = n if n <= 4 else (n + 1) // 2
    wide = 1560 / per
    pos = []
    if loop and n == 4:
        pos, wide = [(402, 350), (960, 350), (960, 706), (1522, 706)], 520
    for k in range(len(pos), n):
        r, c = divmod(k, per)
        c2 = c if r == 0 else per - 1 - c                     # 아랫줄은 오른쪽에서 왼쪽으로
        pos.append((960 + (c2 - (per - 1) / 2) * wide, 520 if n <= per else (390 if r == 0 else 730)))
    cells = []
    for k, it in enumerate(its):
        a, _, b = it.partition("/")
        hi = a.endswith("!") or b.endswith("!")
        rows = [icon(ic[k], 170 if n <= 4 else 120, p.get("_dir"))] if k < len(ic) and ic[k] else []
        rows.append(text(a.rstrip("!"), "title", 84 if n <= 3 or loop and n == 4 else 72 if n <= 4 else 64, "red" if hi else "ink", max_w=wide - 150))
        if b:
            rows.append(text(b.rstrip("!"), "label", 58 if n <= 4 else 48, "caption", max_w=wide - 110))
        if k < len(ic) and ic[k] and len(rows) > 1:            # 그림과 글자 사이는 조금 더 띄운다
            rows = [rows[0], lines(rows[1:], 20) if len(rows) > 2 else rows[1]]
        cells.append(lines(rows, 38 if k < len(ic) and ic[k] else 20) if len(rows) > 1 else rows[0])

    def link(i, j, col, step, delay=0):
        """i칸에서 j칸으로 화살표. 같은 줄·같은 열이면 곧게, 아니면 모서리에서 모서리로."""
        (ax, ay), (bx, by), A, B = pos[i], pos[j], cells[i], cells[j]
        sx, sy = (bx > ax) - (bx < ax), (by > ay) - (by < ay)
        if ay == by:
            P0, P1 = (ax + sx * (A.w / 2 + 26), ay), (bx - sx * (B.w / 2 + 26), by)
        elif ax == bx:
            P0, P1 = (ax, ay + sy * (A.h / 2 + 24)), (bx, by - sy * (B.h / 2 + 24))
        else:
            P0, P1 = (ax, ay + sy * (A.h / 2 + 26)), (bx - sx * (B.w / 2 + 20), by - sy * 14)
        g, x, y = draw.arrow(P0, P1, 26, col, (54, 78))
        fx = f"wipe_{'r' if P1[0] > P0[0] else 'l'}" if abs(P1[0] - P0[0]) > abs(P1[1] - P0[1]) else f"wipe_{'d' if P1[1] > P0[1] else 'u'}"
        s.add(g.img, x, y, fx, step, dur=12, delay=delay)

    for k, q in enumerate(cells):
        put(s, q, cx=pos[k][0], cy=pos[k][1], step=k, delay=10 if k else 0)
        if k:
            link(k - 1, k, "black", k)
    if loop and n >= 3:
        link(n - 1, 1, "red", n)
    return s


def folders(p: dict) -> Slide:
    """분류 목록: 폴더 → 빨간 화살표 → 큰 글자. items='동결:영국!, 호주, 러시아/튀르키예, 스위스|인하:멕시코' (1~3개, / 는 줄바꿈, ! 는 그 낱말만 빨강)"""
    s = Slide(canvas(p), gap=16)
    raw = split(p, "items")
    n = max(1, len(raw))
    pitch = {1: 0, 2: 322}.get(n, 248)
    k_ = min(1.0, pitch / 300 if n > 2 else 1.0)
    y0 = {1: 500, 2: 383}.get(n, 318)
    px, gap = (68, 22) if n > 2 and any("/" in r for r in raw) else (84, 40)
    k = 0
    for i, r in enumerate(raw):
        lab, _, body = r.partition(":")
        cy = y0 + i * pitch
        f = scaled(draw.folder(lab.strip()), 0.92 * k_)
        put(s, f, x=268, cy=cy, step=k)
        a, x, y = draw.pen_arrow((580, cy + 4), (690, cy + 4))
        s.add(a.img, x, y, "wipe_r", k, delay=8, dur=10)
        rows = []
        for ln in body.split("/"):
            seg = [q for q in re.split(r"(?<=!)|(?=,)", ln.strip()) if q]
            rows.append(text([(q.replace("!", ""), "title", px, "red" if "!" in q else "ink") for q in seg], max_w=1130))
        q = lines(rows, gap, "left") if len(rows) > 1 else rows[0]
        put(s, q, x=742, cy=cy, fx="wipe_r", step=k + 1)
        k += 2
    return s


def shift(p: dict) -> Slide:
    """A → B 비교 줄. rows='미국주식 > 한국주식:2024년|배당주 > 성장주!:2025년' (: 뒤는 화살표 아래 회색 글자)"""
    s = Slide(canvas(p), gap=14)
    raw = split(p, "rows")
    n = max(1, len(raw))
    pitch = min(230, 640 / n)
    y0 = (540 if p.get("title") else 500) - pitch * (n - 1) / 2
    for k, r in enumerate(raw):
        ab, _, cap = r.partition(":")
        a, _, b = [q.strip() for q in ab.partition(">")]
        cy = y0 + k * pitch
        put(s, text(a.rstrip("!"), "title", 84, "red" if a.endswith("!") else "ink", max_w=560), right=690, mid=cy, step=k)
        g, x, y = draw.arrow((760, cy), (1160, cy), 28, "black", (58, 84))
        s.add(g.img, x, y, "wipe_r", k, delay=8, dur=12)
        if cap:
            put(s, text(cap.strip(), "label", 54, "caption", max_w=400), cx=950, mid=cy + 60, fx="fade", step=k, delay=12)
        put(s, text(b.rstrip("!"), "title", 84, "red" if b.endswith("!") else "ink", max_w=620), x=1210, mid=cy, step=k, delay=16)
    return s


def fork(p: dict) -> Slide:
    """갈림길: 한 원에서 위(빨강)·아래(검정) 두 길. start='채권발행/감소' up='빠른 성장|증가|유지' down='기대 이하|정체|축소' mid='AI 매출|현금흐름|설비투자'"""
    s = Slide(canvas(p), gap=14)
    up, down, mid = split(p, "up"), split(p, "down"), split(p, "mid")
    n = max(len(up), len(down), 1)
    X = [590 + i * (968 / max(1, n - 1)) for i in range(n)]
    x0, y0, yu, yd = 292, 531, 357, 708
    for y in (yu, yd):
        g, a, b = draw.polyline([(x0, y0), (X[0], y), (X[-1], y)], 30, "black")
        s.add(g.img, a, b, "wipe_r", None, dur=22)
    put(s, _node(False), cx=x0, cy=y0, fx="fade", front=True)
    a, _, b = str(p.get("start", "")).partition("/")
    for t, y in ((a, 429), (b, 628)):
        if t:
            put(s, text(t, "label", 54, "gray", max_w=420), cx=x0, mid=y, fx="fade")
    for i in range(n):
        for lab, y, hi, my in ((up, yu, True, yu - 114), (down, yd, False, yd + 110)):
            if i < len(lab):
                put(s, _node(hi), cx=X[i], cy=y, step=i)
                put(s, text(lab[i], "title", 74, "red" if hi else "ink", max_w=460), cx=X[i], mid=my, step=i, delay=4)
        if i < len(mid):
            put(s, text(mid[i], "label", 54, "gray", max_w=440), cx=X[i], mid=y0, fx="fade", step=i)
    return s


def person(p: dict) -> Slide:
    """가운데 인물(배경을 지운 PNG)이 아래에서 올라오고 양쪽에 아이콘. file=jensen.png left='flag-us:설명' right='flag-cn:반도체/밀반출!'"""
    s = Slide(canvas(p), gap=14)
    im = Image.open(p["_dir"] / p["file"]).convert("RGBA")
    im = im.crop(im.getbbox() or (0, 0, im.width, im.height))
    k = min((H - 300 - (40 if p.get("title") else 0)) / im.height, 1150 / im.width)
    im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
    s.add(im, 960 - im.width // 2, H - im.height, "fly_d", None)
    for j, (key, cx, sg) in enumerate((("left", 359, -1), ("right", 1560, 1))):
        if not p.get(key):
            continue
        nm, _, lab = str(p[key]).partition(":")
        a, x, y = draw.pen_arrow((960 + sg * 160, 361), (cx - sg * 205, 361), "#3F403E", 14, 60, 7)
        s.add(a.img, x, y, "wipe_r" if sg > 0 else "wipe_l", len(s.steps), dur=10)
        put(s, icon(nm.strip(), 349, p.get("_dir")), cx=cx, cy=361, fx="zoom", step=len(s.steps) - 1, delay=8)
        rows = [r for r in lab.rstrip("!").split("/") if r]
        for i, r in enumerate(rows):
            put(s, text(r, "label", 58, "red" if lab.endswith("!") else "ink", max_w=330), cx=960 + sg * 240, mid=361 + (i * 2 - 1) * 54,
                step=len(s.steps) - 1, delay=12)
    return s


def icons(p: dict) -> Slide:
    """아이콘 1~5개를 나란히. items='bank:은행 전망/5,000달러|gold:금 사이클!' arrow=1 이면 사이에 화살표."""
    s = Slide(canvas(p), gap=12)
    its = [(q.rstrip("!"), q.endswith("!")) for q in split(p, "items")]
    n = max(1, len(its))
    w = 1640 / n
    size = min(330, w * 0.72)
    for k, (raw, hi) in enumerate(its):
        nm, _, lab = raw.partition(":")
        cx = 960 + (k - (n - 1) / 2) * w
        a, _, b = lab.partition("/")
        ahi = a.endswith("!")                                  # '이름!/설명' = 이름만 빨강
        a = a.rstrip("!")
        put(s, icon(nm.strip(), int(size), p.get("_dir")), cx=cx, cy=430 if lab else 540, fx="zoom", step=k)
        if a:
            put(s, text(a, "title", 62, "red" if ahi or hi and not b else "ink", max_w=w - 30), cx=cx, mid=680, step=k, delay=8)
        if b:
            put(s, number(b, 74, "red" if hi else "caption", "label", max_w=w - 30), cx=cx, mid=788, step=k, delay=12)
        if k and str(p.get("arrow", "")) == "1":
            g, x, y = draw.arrow((cx - w / 2 - 50, 430), (cx - w / 2 + 50, 430), 24, "black", (50, 72))
            s.add(g.img, x, y, "wipe_r", k, dur=10)
    return s


def bullets(p: dict) -> Slide:
    """체크리스트. items='강세장 10.4년 경과:x|중앙은행 매수:o|그냥 항목' o=초록 체크, x=빨간 가위표, 없으면 검은 네모."""
    s = Slide(canvas(p), gap=12)
    its = items(p, "items")
    n = max(1, len(its))
    pitch = min(132, 700 / n)
    y0 = 550 - (n - 1) * pitch / 2
    px = round(min(62, pitch * 0.5))
    ww = max(text(i["label"] if i["raw"].lower() in ("o", "x", "") else f"{i['label']}: {i['raw']}", "label", px).w for i in its) if its else 0
    x0 = max(150, 960 - (min(1500, ww) + 120) / 2)
    for k, it in enumerate(its):
        y, r = y0 + k * pitch, it["raw"].lower()
        mk = _tick(round(px * 1.35)) if r == "o" else icon("cross", round(px * 1.05)) if r == "x" else box(22, 22, "red" if it["hi"] else "black")
        put(s, mk, cx=x0 + 40, cy=y, step=k)
        t = it["label"] if r in ("o", "x", "") else f"{it['label']}: {it['raw']}"
        put(s, text(t, "label", px, "red" if it["hi"] else "ink", max_w=1500), x=x0 + 112, mid=y, fx="fly_l" if p.get("fly") else "wipe_r", step=k)
    return s


def _fit_image(p: dict, key: str, box_: tuple[int, int, int, int]) -> Image.Image:
    src = Image.open(p["_dir"] / p[key]).convert("RGB")
    if p.get("crop"):
        v = [float(q.strip().rstrip("%")) / 100 for q in str(p["crop"]).split(",")]
        src = src.crop((int(v[0] * src.width), int(v[1] * src.height), int((v[0] + v[2]) * src.width), int((v[1] + v[3]) * src.height)))
    bw, bh = box_[2] - box_[0], box_[3] - box_[1]
    k = min(bw / src.width, bh / src.height)
    return src.resize((max(1, int(src.width * k)), max(1, int(src.height * k))), Image.LANCZOS)


def _marks(s: Slide, p: dict, x: int, y: int, w: int, h: int, step: int) -> None:
    """이미지 위 강조. hl='box:10%,20%,30%,8%|circle:50%,40%|under:10%,50%,40%|arrow:60%,30%' (이미지 기준 %)"""
    for raw in split(p, "hl"):
        kind, _, v = raw.partition(":")
        q = [float(t.strip().rstrip("%")) / 100 for t in v.split(",")]
        X, Y = x + q[0] * w, y + q[1] * h
        if kind == "circle":
            put(s, disc(int((q[2] if len(q) > 2 else 0.09) * w), "red", alpha=130), cx=X, cy=Y, step=step)
        elif kind == "under":
            put(s, box(q[2] * w, 9, "red"), x=X, top=Y, fx="wipe_r", step=step)
        elif kind == "arrow":
            g, ax, ay = draw.arrow((X - 130, Y - 130), (X - 14, Y - 14), 30, "#FF3B3B", (60, 88), edge=6)
            s.add(g.img, ax, ay, "wipe_r", step)
        else:
            put(s, frame(q[2] * w, q[3] * h, 10, "red" if kind == "red" else "black"), x=X, top=Y, fx="split", step=step)
        step += 1


def image(p: dict) -> Slide:
    """기사·공시·표 캡처. 제목이 있으면 종이 배경, 없으면 신문 배경. full=1 화면 가득, banner='핵심 문장|다음 문장' 흰 띠."""
    full = str(p.get("full", "")) == "1"
    if full:
        im = Image.open(p["_dir"] / p["file"]).convert("RGB")
        k = max(W / im.width, H / im.height)
        im = im.resize((int(im.width * k + 0.5), int(im.height * k + 0.5)), Image.LANCZOS)
        ox, oy = (im.width - W) // 2, (im.height - H) // 2 if str(p.get("top", "")) != "1" else 0
        base = im.crop((ox, oy, ox + W, oy + H))
        credit(base, p.get("credit"))
        s = Slide(base, gap=60)
        x, y, w, h = 0, 0, W, H
    else:
        s = Slide(canvas(p, "paper" if p.get("title") else "news"), gap=16)
        area = (60, 186, 1860, 925) if p.get("title") else (150, 60, 1620, 925)
        im = _fit_image(p, "file", area)
        w, h = im.size
        x, y = (area[0] + area[2] - w) // 2, area[1] + (area[3] - area[1] - h) // 2
        q = Pic(im.convert("RGBA"), w, h, 0, 0, h, h / 2)
        q = group(w + 4, h + 4, [(box(w + 4, h + 4, "black", shadow=True), 0, 0), (q, 2, 2)])
        put(s, q, x=x - 2, top=y - 2, fx=p.get("fx", "bars" if p.get("title") else "zoom"))
    bn = split(p, "banner")
    prev = None
    for k, b in enumerate(bn):
        t = text(b, "label", 72, "ink", max_w=1500)
        g = group(t.w + 44, 113, [(box(t.w + 44, 113, "white", line=3), 0, 0), (t, 22, 56 - t.mid)])
        if prev:
            prev.out_step = k
        prev = put(s, g, x=63, top=764, fx="peek_d", step=k)
    _marks(s, p, x, y, w, h, len(bn))
    return s


def paper(p: dict) -> Slide:
    """제목 + 큰 글자(줄은 |). 줄 끝 ! = 빨강."""
    s = Slide(canvas(p), gap=14)
    rows = split(p, "text")
    n = len(rows)
    for k, r in enumerate(rows):
        t = text(r.rstrip("!"), "title", 104 if n <= 3 else 80, "red" if r.endswith("!") else "ink", max_w=1640)
        put(s, t, cx=960, mid=550 + (k - (n - 1) / 2) * (150 if n <= 3 else 122), step=k)
    return s


# ───────────────────────── 실사 위 글자 ─────────────────────────
def _dim(s: Slide, p: dict) -> None:
    a = float(p.get("dim", brand()["motion"]["footage_dim"]))
    if a > 0:
        s.add(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * a))), 0, 0, "bars" if p.get("dimfx", "bars") == "bars" else "fade", None, dur=15)


def foot_credit(s: Slide, p: dict) -> None:
    """실사 위 출처: 흰 글자 + 검은 테두리, 종이 화면과 같은 자리."""
    if p.get("credit"):
        C = brand()["layout"]["credit"]
        put(s, text(credit_text(p["credit"]), "credit", C["px"], "white", max_w=1500, outline=2), right=C["right"], cy=C["cy"], fx="cut")


FOOT = dict(outline=3, shadow=(4, 5, 4, 170))


def bignum(p: dict) -> Slide:
    """실사를 어둡게 하고 라벨 + 큰 숫자. label/value 한 개, 또는 items='직장인:+2.7만원|지역:+16.3만원!' (2개 좌우, 3~4개 2×2)."""
    s = Slide(None, gap=16)
    _dim(s, p)
    its = items(p, "items") or [{"label": p.get("label", ""), "raw": str(p.get("value", "")), "hi": bool(p.get("red"))}]
    foot_credit(s, p)
    n = len(its)
    cen = {1: [(960, 500)], 2: [(560, 500), (1360, 500)], 3: [(560, 330), (1360, 330), (960, 690)]}.get(
        n, [(560, 330), (1360, 330), (560, 690), (1360, 690)])
    for k, it in enumerate(its[:4]):
        rows = [text(it["label"], "title", 88 if n == 1 else 78, "white", max_w=1500 if n == 1 else 760, **FOOT)] if it["label"] else []
        rows.append(number(it["raw"], 126 if n == 1 else 112, "red" if it["hi"] else "white", max_w=1500 if n == 1 else 760, **FOOT))
        q = lines(rows, 40) if len(rows) > 1 else rows[0]
        put(s, q, cx=cen[k][0], cy=cen[k][1], fx="zoom", step=k, delay=4 if k == 0 else 0)
    return s


def quote(p: dict) -> Slide:
    """명언. quote='줄1|줄2' by=이름. 어두운 실사 위 흰 글자 117px, 줄 간격 145."""
    s = Slide(None, gap=12)
    _dim(s, p)
    foot_credit(s, p)
    rows = split(p, "quote")
    n = len(rows)
    px = min([117] + [draw.fit_px(norm(r), "title", 117, 1640, track=-0.05) for r in rows])
    y0 = 525 - (n - 1) * 72.5 - (30 if p.get("by") else 0)
    for k, r in enumerate(rows):
        put(s, text(r, "title", px, "white", track=-0.05, **FOOT), cx=960, mid=y0 + k * 145, fx="wipe_r", dur=18, step=k, delay=4 if k == 0 else 0)
    if p.get("by"):
        put(s, text(f"- {p['by']} -", "title", 58, "white", **FOOT), cx=960, mid=y0 + n * 145 - 10, fx="fade", step=n)
    return s


def popup(p: dict) -> Slide:
    """실사 위에 캡처·트윗이 튀어나온다. file=이미지"""
    s = Slide(None)
    foot_credit(s, p)
    im = _fit_image(p, "file", (230, 70, 1690, 900))
    q = Pic(im.convert("RGBA"), im.width, im.height, 0, 0, im.height, im.height / 2)
    q = group(im.width + 4, im.height + 4, [(box(im.width + 4, im.height + 4, "black", shadow=True), 0, 0), (q, 2, 2)])
    put(s, q, cx=960, cy=485, fx="zoom", step=0)
    _marks(s, p, 960 - im.width // 2, 485 - im.height // 2, im.width, im.height, 1)
    return s


# ───────────────────────── 끼워 넣는 화면 ─────────────────────────
def notice(p: dict) -> Slide:
    """첫 1.2초 투자 주의 카드(실사 또는 검은 배경 위)."""
    s = Slide(None if p.get("clip") else Image.new("RGB", (W, H), (10, 11, 14)))
    rows = split(p, "text") or ["이 영상에서 다루는 내용은", "특정 종목의 투자 권유가 아니며", "투자 판단과 책임은", "본인에게 있습니다."]
    body = lines([text(r, "label", 50, "ink", max_w=720) for r in rows], 20)
    w, h = max(780, body.w + 90), body.h + 196
    t = text(p.get("head", "주  의"), "label", 60, "white")
    g = group(w, h, [(box(w, h, "white", line=10, radius=26), 0, 0), (box(w, 110, "black", radius=26), 0, 0), (box(w - 20, 40, "black"), 10, 72),
                     (box(w - 20, 11, "#C9C9C9"), 10, 110), (t, (w - t.w) / 2, 58 - t.mid), (body, (w - body.w) / 2, 121 + (h - 131 - body.h) / 2)])
    put(s, g, cx=960, cy=557, fx="compress", step=0)
    s.lead = 11
    return s


def sting(p: dict) -> Slide:
    """채널 로고 등장(3초). logo 파일이 없으면 글자 로고."""
    s = Slide(draw.paper().copy())
    im = draw.logo_image(p.get("_dir"), p.get("logo"), 980, 420)
    q = Pic(im, im.width, im.height, 0, 0, im.height, im.height / 2)
    put(s, draw.add_shadow(q, 8, 12, 10, 90), cx=960, cy=520, fx="fly_d", step=0, dur=34)
    s.lead = 4                                       # 1.27초에 자리 잡는다(소리의 '쿵'과 같은 순간)
    if p.get("text"):
        put(s, text(p["text"], "title", 64, "ink"), cx=960, mid=820, fx="fade", step=1)
        s.gap = 37
    return s


# ───────────────────────── 종목 차트 ─────────────────────────
def _marks_of(p) -> list[tuple[str, str]]:
    return [m.strip().partition(":")[::2] for m in str(p.get("marks", "")).split("|") if m.strip()]


def _download(ticker: str, period: str):
    import logging

    import yfinance as yf
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)
    df = yf.download(ticker, period=period, interval="1d", auto_adjust=False, progress=False)
    if hasattr(df.columns, "levels"):
        df.columns = df.columns.get_level_values(0)
    return df


@functools.lru_cache(maxsize=16)
def _prices(ticker: str, period: str, csv: str | None, folder: str, waits: tuple = (4, 12)):
    """일봉 시세. 한 번 받은 값은 에피소드 폴더의 prices/ 에 두고 계속 쓴다(다시 렌더해도 화면이 달라지지 않는다. 새로 받으려면 그 파일을 지운다)."""
    import time

    import pandas as pd
    keep = Path(folder) / "prices" / f"{re.sub(r'[^A-Za-z0-9.-]', '_', ticker)}_{period}.csv"
    src = csv or (str(keep) if keep.is_file() else None)
    if src:
        df = pd.read_csv(src, parse_dates=[0], index_col=0)
    else:
        for w in (*waits, None):
            df = _download(ticker, period)
            if not df.empty or w is None:
                break
            time.sleep(w)                             # 시세 사이트가 잠깐 막을 때가 있어 두 번 더 해 본다
        if df.empty:
            raise RuntimeError(f"{ticker} 시세를 받지 못했습니다. 티커를 확인하고 몇 분 뒤 다시 하거나, 시세 파일을 csv=파일이름.csv 로 적어 주세요.")
    df = df[["Open", "High", "Low", "Close"]].dropna()
    if not src:
        keep.parent.mkdir(exist_ok=True)
        df.round(4).to_csv(keep)
    return df


def chart(p: dict) -> Slide:
    """종목 차트(Yahoo 시세로 직접 그림, 흰 배경). style=candle|area
    marks='circle:날짜 | box:날짜~날짜 | line:날짜~날짜 | tag:날짜:글자 | big:-45.3%' 순서대로 나온다."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.patches import Rectangle

    from .brand import font_path
    fp = str(font_path("bold"))
    font_manager.fontManager.addfont(fp)
    plt.rcParams["font.family"] = font_manager.FontProperties(fname=fp).get_name()
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["font.weight"] = "bold"
    df = _prices(p.get("ticker", ""), p.get("period", "1y"), str(p["_dir"] / p["csv"]) if p.get("csv") else None, str(p["_dir"]))
    s = Slide(canvas({"credit": "Yahoo Finance", "title": p.get("ticker"), **p}, "white"), gap=16)
    CW, CH, X0, Y0 = 1880, 750, 20, 182
    fig = plt.figure(figsize=(CW / 100, CH / 100), dpi=100)
    ax = fig.add_axes([0.005, 0.06, 0.935, 0.92])
    days = mdates.date2num(df.index.to_pydatetime())
    x = np.arange(len(days), dtype=float)                       # 쉬는 날 빈칸 없이 거래일만 잇는다
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    up, dn = [tuple(v / 255 for v in color(k)) for k in ("up", "down")]
    if p.get("style", "candle") == "area":
        ax.fill_between(x, c, c.min() * 0.96, color=tuple(v / 255 for v in color("steel")), lw=0)
        ax.plot(x, c, color=(0.1, 0.1, 0.1), lw=1.6)
        ax.set_ylim(c.min() * 0.96, c.max() * 1.05)
    else:
        wb = (x[1] - x[0]) * 0.62 if len(x) > 1 else 0.6
        for xi, oi, hi_, li, ci in zip(x, o, h, l, c):
            col = up if ci >= oi else dn
            ax.vlines(xi, li, hi_, color=col, lw=1.3)
            ax.add_patch(Rectangle((xi - wb / 2, min(oi, ci)), wb, max(abs(ci - oi), (hi_ - li) * 0.01 + 1e-9), color=col, lw=0))
        ax.set_ylim(l.min() * 0.97, h.max() * 1.05)
    ax.set_xlim(-1, x[-1] + max(3, len(x) * 0.02))
    months = [i for i in range(1, len(x)) if df.index[i].month != df.index[i - 1].month]
    step = max(1, round(len(months) / 9))
    ax.set_xticks([x[i] for i in months[::step]], [f"{df.index[i]:%y.%m}" for i in months[::step]])
    ax.yaxis.tick_right()
    for q in ("top", "left", "right"):
        ax.spines[q].set_visible(False)
    ax.tick_params(labelsize=15, colors="#444444")
    ax.grid(axis="y", color="#E9E9E9", lw=1)
    ax.text(ax.get_xlim()[1], c[-1], f" {c[-1]:,.2f}", fontsize=16, va="center", ha="left", color="white",
            bbox=dict(boxstyle="square,pad=0.25", fc=up if c[-1] >= o[-1] else dn, ec="none"))
    fig.canvas.draw()
    im = Image.frombuffer("RGBA", fig.canvas.get_width_height(), fig.canvas.buffer_rgba()).copy()
    T = lambda a, b: (lambda v: (X0 + v[0], Y0 + CH - v[1]))(ax.transData.transform((a, b)))
    plt.close(fig)
    s.add(im, X0, Y0, "bars", None, delay=3)
    at = lambda d: int(np.argmin(abs(days - mdates.datestr2num(d))))
    for k, (kind, spec) in enumerate(_marks_of(p)):
        if kind == "circle":
            i = at(spec.split(":")[0])
            put(s, disc(120, "red", alpha=135), cx=T(x[i], c[i])[0], cy=T(x[i], c[i])[1], step=k)
        elif kind in ("box", "line"):
            a, b = [at(v) for v in spec.split("~")]
            if kind == "box":
                (xa, ya), (xb, yb) = T(x[a], h[a:b + 1].max()), T(x[b], l[a:b + 1].min())
                put(s, frame(xb - xa + 40, yb - ya + 44, 10), x=xa - 20, top=ya - 22, fx="split", step=k)
            else:
                q, qx, qy = draw.polyline([T(x[a], c[a]), T(x[b], c[b])], 14, "black")
                s.add(q.img, qx, qy, "wipe_r", k)
        elif kind == "tag":
            d_, _, t = spec.partition(":")
            i = at(d_)
            q = text(t or d_, "label", 54, "red" if t.startswith("-") else "ink")
            X, Y = T(x[i], h[i])
            put(s, q, cx=min(max(X, 200), 1650), top=max(190, Y - q.h - 34), step=k)
        elif kind == "big":
            put(s, number(spec, 150, "red" if spec.strip().startswith("-") else "ink"), cx=float(p.get("big_x", 960)), mid=float(p.get("big_y", 640)), step=k)
    return s


class Tpl:
    def __init__(self, fn, data: bool = False, overlay: bool = False, insert: float = 0):
        self.fn, self.data, self.overlay, self.insert = fn, data, overlay, insert

    def build(self, p: dict) -> Slide:
        return self.fn(p)

    def n_items(self, p: dict) -> int:
        return max(1, len(self.build(p).steps))


REGISTRY: dict[str, Tpl] = {
    "rings": Tpl(rings, True), "equation": Tpl(equation, True), "vbar": Tpl(vbar, True), "hbar": Tpl(hbar, True), "line": Tpl(line, True),
    "nodes": Tpl(nodes), "slider": Tpl(slider, True), "treemap": Tpl(treemap, True), "grid": Tpl(grid, True), "table": Tpl(table, True),
    "calendar": Tpl(calendar), "schedule": Tpl(schedule), "hub": Tpl(hub), "flow": Tpl(flow), "icons": Tpl(icons), "bullets": Tpl(bullets),
    "folders": Tpl(folders), "shift": Tpl(shift), "fork": Tpl(fork), "person": Tpl(person),
    "image": Tpl(image), "paper": Tpl(paper), "chart": Tpl(chart), "bignum": Tpl(bignum, overlay=True), "quote": Tpl(quote, overlay=True),
    "popup": Tpl(popup, overlay=True), "notice": Tpl(notice, insert=1.2), "sting": Tpl(sting, insert=3.0),
}
ALIAS = {"T01": "rings", "T06": "chart", "T07": "equation", "T10": "hub", "T11": "image", "T12": "hbar", "T13": "vbar", "T14": "bullets",
         "T18": "quote", "T21": "bignum"}
REGISTRY.update({a: REGISTRY[b] for a, b in ALIAS.items()})
MEDIA_KINDS = {"video", "broll"}


def get(name: str) -> Tpl:
    if name not in REGISTRY:
        raise KeyError(f"모르는 템플릿 '{name}'. 사용 가능: {', '.join(sorted((set(REGISTRY) - set(ALIAS)) | MEDIA_KINDS))}")
    return REGISTRY[name]
