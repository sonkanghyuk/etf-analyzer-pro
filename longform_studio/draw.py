"""그리기 도구 — 글자·상자·화살표·아이콘을 투명 그림(Pic)으로 만든다. 위치는 templates가 정한다."""
from __future__ import annotations

import functools
import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .brand import PKG, brand, color, embolden, font

W, H = 1920, 1080
HANGUL = re.compile(r"[가-힣]")
SS = 3      # 도형 안티앨리어싱 배율


@dataclass
class Pic:
    img: Image.Image
    w: int                 # 본체 크기(그림자·테두리 제외)
    h: int
    ox: int = 0            # 본체 왼쪽 위가 img 안에서 놓인 자리
    oy: int = 0
    base: float = 0        # 글자 기준선(본체 위쪽 기준)
    mid: float = 0         # 눈으로 보는 세로 가운데(본체 위쪽 기준)


def rgba(c, a: int = 255) -> tuple[int, int, int, int]:
    return (*color(c), a)


HANJA = {"美": "미", "中": "중", "日": "일", "韓": "한", "英": "영", "北": "북", "與": "여", "野": "야",
         "株": "주", "銀": "은", "獨": "독", "佛": "불", "露": "러", "伊": "이", "加": "캐", "印": "인", "對": "대"}


def norm(text) -> str:
    """글꼴에 없는 헤드라인 약어 한자를 한글로(美 → 미)."""
    return "".join(HANJA.get(ch, ch) for ch in str(text))


# ───────────────────────── 글자 ─────────────────────────
def width(s: str, role: str, px: int, track: float = 0.0) -> float:
    return font(role, px).getlength(s) + track * px * max(0, len(s) - 1) + 2 * embolden(role) * px


def fit_px(s: str, role: str, px: int, max_w: float, min_px: int = 22, track: float = 0.0) -> int:
    """max_w 안에 들어오는 가장 큰 글자 크기."""
    w = width(s, role, px, track)
    return px if w <= max_w else max(min_px, int(px * max_w / w))


def text(parts, role: str = "label", px: int = 56, fill="ink", outline: float = 0, track: float = 0.0,
         shadow: tuple | None = None, max_w: float | None = None) -> Pic:
    """parts = 문자열 또는 [(문자열, 역할, px, 색), ...] — 같은 기준선에 이어 붙인다."""
    if isinstance(parts, str):
        parts = [(parts, role, px, fill)]
    parts = [(norm(s), r, p, c) for s, r, p, c in parts if s != ""]
    if not parts:
        return Pic(Image.new("RGBA", (2, 2), (0, 0, 0, 0)), 2, 2)
    if max_w:
        tot = sum(width(s, r, p, track) for s, r, p, _ in parts)
        if tot > max_w:
            k = max_w / tot
            parts = [(s, r, max(18, int(p * k)), c) for s, r, p, c in parts]
            outline *= k
    asc = max(font(r, p).getmetrics()[0] for _, r, p, _ in parts)
    desc = max(font(r, p).getmetrics()[1] for _, r, p, _ in parts)
    pad = int(outline + 0.05 * max(p for _, _, p, _ in parts)) + 6
    tot = sum(width(s, r, p, track) for s, r, p, _ in parts)
    im = Image.new("RGBA", (int(tot) + 2 * pad + 8, asc + desc + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    y = pad + asc
    for layer in (("line", "fill") if outline else ("fill",)):
        x = float(pad)
        for s, r, p, c in parts:
            f, e = font(r, p), embolden(r) * p
            sw = e + (outline if layer == "line" else 0)
            col = (0, 0, 0, 255) if layer == "line" else rgba(c)
            x += e
            if track:
                for ch in s:
                    _txt(d, x, y, ch, f, col, sw)
                    x += f.getlength(ch) + track * p
                x -= track * p
            else:
                _txt(d, x, y, s, f, col, sw)
                x += f.getlength(s)
            x += e
    big = max(parts, key=lambda q: q[2])
    b = font(big[1], big[2]).getbbox("가" if HANGUL.search(big[0]) else "0", anchor="ls")
    box = im.getbbox() or (0, 0, 2, 2)
    # 가로는 잉크 폭, 세로는 기준선이 유지되도록 잘라 낸다
    out = Pic(im.crop(box), box[2] - box[0], box[3] - box[1], 0, 0, y - box[1], y - box[1] + (b[1] + b[3]) / 2)
    return add_shadow(out, *shadow) if shadow else out


def _txt(d, x, y, s, f, col, sw):
    try:
        d.text((x, y), s, font=f, fill=col, anchor="ls", stroke_width=sw, stroke_fill=col)
    except TypeError:      # 오래된 Pillow는 정수 두께만 받는다
        d.text((x, y), s, font=f, fill=col, anchor="ls", stroke_width=int(round(sw)), stroke_fill=col)


NUM = re.compile(r"^([^\d+\-−$₩]*[+\-−]?[$₩]?\d[\d,.]*)(.*)$")


def number(s: str, px: int, fill="ink", role: str = "number", small: float = 0.62, **kw) -> Pic:
    """'5.8%' '+2.7만원' '$1,179억' — 숫자는 크게, 단위는 62%로."""
    s = norm(s).strip()
    m = NUM.match(s)
    if not m or not m.group(2).strip():
        return text(s, role, px, fill, **kw)
    unit = m.group(2)
    if len(unit.strip()) > 4 or re.search(r"\d", unit):      # '50만원 → 200만원' 같은 문장은 한 크기로
        return text(s, role, px, fill, **kw)
    return text([(m.group(1), role, px, fill), (unit, role, max(18, round(px * small)), fill)], **kw)


def lines(rows: list[Pic], gap: int, align: str = "center") -> Pic:
    """여러 줄 글자를 하나로 쌓는다."""
    w, h = max(r.w for r in rows), sum(r.h for r in rows) + gap * (len(rows) - 1)
    mx = max(max(r.ox, r.oy, r.img.width - r.w - r.ox, r.img.height - r.h - r.oy) for r in rows)
    im = Image.new("RGBA", (w + 2 * mx, h + 2 * mx), (0, 0, 0, 0))
    y = mx
    for r in rows:
        x = mx + {"center": (w - r.w) // 2, "left": 0, "right": w - r.w}[align]
        im.alpha_composite(r.img, (x - r.ox, y - r.oy))
        y += r.h + gap
    return Pic(im, w, h, mx, mx, h, h / 2)


# ───────────────────────── 도형 ─────────────────────────
def add_shadow(p: Pic, dx: int = 5, dy: int = 6, blur: float = 5, alpha: int = 110) -> Pic:
    m = int(blur * 2 + max(abs(dx), abs(dy)))
    big = Image.new("RGBA", (p.img.width + 2 * m, p.img.height + 2 * m), (0, 0, 0, 0))
    a = Image.new("L", big.size, 0)
    a.paste(p.img.getchannel("A"), (m + dx, m + dy))
    a = a.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: v * alpha // 255)
    big.putalpha(a)
    big.alpha_composite(p.img, (m, m))
    return Pic(big, p.w, p.h, p.ox + m, p.oy + m, p.base, p.mid)


def shape(w: int, h: int, fn, pad: int = 4) -> Pic:
    """fn(draw, 배율, 여백)로 3배 크기에 그린 뒤 줄인다."""
    im = Image.new("RGBA", ((w + 2 * pad) * SS, (h + 2 * pad) * SS), (0, 0, 0, 0))
    fn(ImageDraw.Draw(im), SS, pad * SS)
    return Pic(im.resize((w + 2 * pad, h + 2 * pad), Image.LANCZOS), w, h, pad, pad, h, h / 2)


def box(w: int, h: int, fill="white", line: int = 0, edge="black", radius: int = 0, shadow: bool = False,
        alpha: int = 255) -> Pic:
    w, h = max(2, int(w)), max(2, int(h))

    def f(d, s, o):
        d.rounded_rectangle((o, o, o + w * s - 1, o + h * s - 1), radius * s, fill=rgba(fill, alpha),
                            outline=rgba(edge) if line else None, width=line * s)
    p = shape(w, h, f)
    return add_shadow(p) if shadow else p


def frame(w: int, h: int, line: int = 6, edge="black") -> Pic:
    def f(d, s, o):
        d.rectangle((o, o, o + w * s - 1, o + h * s - 1), outline=rgba(edge), width=line * s)
    return shape(int(w), int(h), f)


def disc(d_: int, fill="red", line: int = 0, edge="black", alpha: int = 255) -> Pic:
    def f(d, s, o):
        d.ellipse((o, o, o + d_ * s - 1, o + d_ * s - 1), fill=rgba(fill, alpha), outline=rgba(edge) if line else None,
                  width=line * s)
    return shape(int(d_), int(d_), f)


def bar_line(w: int, h: int, fill="black") -> Pic:
    """끝이 둥근 두꺼운 가로선(노드·슬라이더·바닥선)."""
    return box(w, h, fill, radius=h // 2)


def arrow(p0, p1, thick: int = 28, fill="black", head: tuple = (58, 84), edge: int = 0) -> tuple[Pic, int, int]:
    """p0→p1 굵은 화살표. (그림, x, y)."""
    (x0, y0), (x1, y1) = p0, p1
    ln = math.hypot(x1 - x0, y1 - y0) or 1
    ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
    nx, ny = -uy, ux
    hl, hw = head
    bx, by = x1 - ux * hl, y1 - uy * hl
    t, k = thick / 2, hw / 2
    pts = [(x0 + nx * t, y0 + ny * t), (bx + nx * t, by + ny * t), (bx + nx * k, by + ny * k), (x1, y1),
           (bx - nx * k, by - ny * k), (bx - nx * t, by - ny * t), (x0 - nx * t, y0 - ny * t)]
    m = int(max(t, edge) + 6)
    X, Y = min(p[0] for p in pts) - m, min(p[1] for p in pts) - m
    w, h = int(max(p[0] for p in pts) - X + m), int(max(p[1] for p in pts) - Y + m)

    def f(d, s, o):
        q = [((x - X) * s, (y - Y) * s) for x, y in pts]
        r = t * s
        c = ((x0 - X) * s, (y0 - Y) * s)
        if edge:
            d.line(q + [q[0], q[1]], fill=(0, 0, 0, 255), width=2 * edge * s, joint="curve")
            d.ellipse((c[0] - r - edge * s, c[1] - r - edge * s, c[0] + r + edge * s, c[1] + r + edge * s), fill=(0, 0, 0, 255))
        d.polygon(q, fill=rgba(fill))
        d.ellipse((c[0] - r, c[1] - r, c[0] + r, c[1] + r), fill=rgba(fill))
    return shape(w, h, f, pad=0), int(X), int(Y)


def polyline(pts: list[tuple[float, float]], thick: int, fill, dot: int = 0) -> tuple[Pic, int, int]:
    m = max(thick, dot) + 4
    X, Y = min(p[0] for p in pts) - m, min(p[1] for p in pts) - m
    w, h = int(max(p[0] for p in pts) - X + m), int(max(p[1] for p in pts) - Y + m)

    def f(d, s, o):
        q = [((x - X) * s, (y - Y) * s) for x, y in pts]
        d.line(q, fill=rgba(fill), width=thick * s, joint="curve")
        for x, y in q:
            r = (dot or thick) / 2 * s
            d.ellipse((x - r, y - r, x + r, y + r), fill=rgba(fill))
    return shape(w, h, f, pad=0), int(X), int(Y)


def pen_arrow(p0, p1, fill="#E0234E", thick: int = 20, head: int = 54, edge: int = 8) -> tuple[Pic, int, int]:
    """검은 테두리의 둥근 화살표(→ 모양). 폴더→목록, 추세 표시에 쓴다. (그림, x, y)."""
    (x0, y0), (x1, y1) = p0, p1
    a = math.atan2(y1 - y0, x1 - x0)
    tips = [(x1 - head * math.cos(a + q), y1 - head * math.sin(a + q)) for q in (math.pi / 4, -math.pi / 4)]
    pts = [p0, p1, *tips]
    m = thick // 2 + edge + 6
    X, Y = min(p[0] for p in pts) - m, min(p[1] for p in pts) - m
    w, h = int(max(p[0] for p in pts) - X + m), int(max(p[1] for p in pts) - Y + m)

    def f(d, s, o):
        for wd, c in ((thick + 2 * edge, (0, 0, 0, 255)), (thick, rgba(fill))):
            for q in ([p0, p1], [tips[0], p1, tips[1]]):
                q = [((x - X) * s, (y - Y) * s) for x, y in q]
                d.line(q, fill=c, width=wd * s, joint="curve")
                for x, y in q:
                    r = wd / 2 * s
                    d.ellipse((x - r, y - r, x + r, y + r), fill=c)
    return shape(w, h, f, pad=0), int(X), int(Y)


def grad_bar(w: int, h: int, flip: bool = False) -> Pic:
    """표 안의 빨간 그라데이션 막대(진한 쪽이 기준선)."""
    w, h = max(3, int(w)), int(h)
    a, b = np.array([252, 214, 218], float), np.array([226, 0, 20], float)
    k = np.linspace(0, 1, w)[None, :, None]
    if flip:
        k = 1 - k
    arr = (a + (b - a) * np.clip((k - 0.05) / 0.9, 0, 1) ** 1.1).repeat(h, 0).astype(np.uint8)
    im = Image.fromarray(arr).convert("RGBA")
    ImageDraw.Draw(im).rectangle((0, 0, w - 1, h - 1), outline=(214, 0, 18, 255), width=2)
    return Pic(im, w, h, 0, 0, h, h / 2)


def polygon(size: tuple[int, int], pts, fill, line: int = 0, edge="black") -> Pic:
    def f(d, s, o):
        q = [(o + x * s, o + y * s) for x, y in pts]
        d.polygon(q, fill=rgba(fill))
        if line:
            d.line(q + [q[0], q[1]], fill=rgba(edge), width=line * s, joint="curve")
    return shape(*size, f, pad=line + 2)


def group(w: int, h: int, items: list[tuple[Pic, float, float]]) -> Pic:
    """여러 Pic을 (본체 왼쪽 위 x, y)에 놓아 한 장으로 묶는다."""
    m = 24
    im = Image.new("RGBA", (int(w) + 2 * m, int(h) + 2 * m), (0, 0, 0, 0))
    for p, x, y in items:
        X, Y = int(round(x - p.ox + m)), int(round(y - p.oy + m))
        cx, cy = max(0, -X), max(0, -Y)
        part = p.img.crop((cx, cy, min(p.img.width, im.width - X), min(p.img.height, im.height - Y)))
        if part.width > 0 and part.height > 0:
            im.alpha_composite(part, (X + cx, Y + cy))
    return Pic(im, int(w), int(h), m, m, h, h / 2)


# ───────────────────────── 아이콘 ─────────────────────────
ICONS = PKG / "assets" / "icons"


def icon_names() -> list[str]:
    return sorted(p.stem for p in ICONS.glob("*.png"))


@functools.lru_cache(maxsize=64)
def _icon_src(name: str, ep: str | None) -> Image.Image:
    for p in ([Path(ep) / name] if ep else []) + [ICONS / f"{name}.png", Path(name)]:
        if p.is_file():
            im = Image.open(p).convert("RGBA")
            return im.crop(im.getbbox() or (0, 0, im.width, im.height))
    raise FileNotFoundError(f"아이콘 '{name}' 이 없습니다. 쓸 수 있는 이름: {', '.join(icon_names())}")


def icon(name: str, size: int, ep=None, outline: float = 0.022) -> Pic:
    """플랫 아이콘 + 검은 테두리(레퍼런스 삽화 느낌). size = 긴 변."""
    src = _icon_src(name, str(ep) if ep else None)
    k = size / max(src.size)
    w, h = max(1, round(src.width * k)), max(1, round(src.height * k))
    o = max(0, round(size * outline))
    im = src.resize((w * 2, h * 2), Image.LANCZOS)
    if o:
        m = o * 2 + 4
        big = Image.new("RGBA", (w * 2 + 2 * m, h * 2 + 2 * m), (0, 0, 0, 0))
        big.paste(im, (m, m))
        a = big.getchannel("A").point(lambda v: 255 if v > 90 else 0)
        r = o * 2
        g = np.asarray(a, np.uint8) > 0
        # 원형 붓으로 넓히기
        acc = np.zeros_like(g)
        for dy in range(-r, r + 1):
            dx = int(math.sqrt(r * r - dy * dy))
            row = np.zeros_like(g)
            sh = np.roll(g, dy, 0)
            c = np.cumsum(np.pad(sh, ((0, 0), (dx + 1, dx))), 1, dtype=np.int32)
            row[:] = (c[:, 2 * dx + 1:] - c[:, :-(2 * dx + 1)]) > 0
            acc |= row
        line = Image.new("RGBA", big.size, (0, 0, 0, 255))
        line.putalpha(Image.fromarray((acc * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)))
        line.alpha_composite(big)
        out = line.resize((line.width // 2, line.height // 2), Image.LANCZOS)
        return Pic(out, w, h, m // 2, m // 2, h, h / 2)
    return Pic(im.resize((w, h), Image.LANCZOS), w, h, 0, 0, h, h / 2)


# ───────────────────────── 이름표 아이콘(폴더·버튼·병) ─────────────────────────
def folder(label: str) -> Pic:
    w, h = 296, 218

    def f(d, s, o):
        L = lambda *v: [o + x * s for x in v]
        d.rounded_rectangle(L(0, 4, w, h), 18 * s, fill=rgba("folder_dark"), outline=(0, 0, 0, 255), width=8 * s)
        d.rounded_rectangle(L(0, 0, 150, 60), 18 * s, fill=rgba("folder_dark"), outline=(0, 0, 0, 255), width=8 * s)
        d.rectangle(L(8, 40, w - 9, 70), fill=rgba("folder_dark"))
        d.rounded_rectangle(L(24, 44, w - 14, 110), 8 * s, fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), width=5 * s)
        d.rounded_rectangle(L(0, 78, w, h), 18 * s, fill=rgba("folder"), outline=(0, 0, 0, 255), width=8 * s)
        d.rounded_rectangle(L(0, 62, 128, 120), 14 * s, fill=rgba("folder"), outline=(0, 0, 0, 255), width=8 * s)
        d.rectangle(L(8, 82, w - 9, 130), fill=rgba("folder"))
        d.rectangle(L(8, 70, 119, 100), fill=rgba("folder"))
    p = shape(w, h, f)
    t = text(label, "label", 66, "ink", max_w=w - 40)
    g = group(w, h, [(p, 0, 0), (t, (w - t.w) / 2, 148 - t.mid)])
    g.mid = 143     # 막대와 맞출 세로 가운데(탭 제외)
    return g


def button(label: str, fill="red") -> Pic:
    p = box(296, 158, fill, line=8, radius=22)
    t = text(label, "label", 72, "white", max_w=250)
    return group(296, 158, [(p, 0, 0), (t, (296 - t.w) / 2, 79 - t.mid)])


JAR = {"blue": "#8ED0EE", "red": "#D94848", "green": "#9BD23C", "yellow": "#FBCC64", "gray": "#C9C9C9"}


def jar(label: str, tint: str = "blue") -> Pic:
    w, h = 292, 292
    c = JAR.get(tint, tint)

    def f(d, s, o):
        L = lambda *v: [o + x * s for x in v]
        k = (0, 0, 0, 255)
        d.rounded_rectangle(L(0, 64, w, h), 62 * s, fill=(250, 252, 250, 255), outline=k, width=10 * s)
        d.rectangle(L(36, 44, w - 36, 100), fill=(250, 252, 250, 255))
        d.line(L(36, 40, 36, 74), fill=k, width=10 * s)
        d.line(L(w - 36, 40, w - 36, 74), fill=k, width=10 * s)
        d.rounded_rectangle(L(24, 106, w - 24, h - 24), 40 * s, fill=rgba(c))
        d.rounded_rectangle(L(w - 78, 106, w - 24, h - 24), 40 * s, fill=(*[int(v * 0.88) for v in color(c)], 255))
        d.rounded_rectangle(L(14, 0, w - 14, 48), 8 * s, fill=(206, 206, 204, 255), outline=k, width=9 * s)
    p = shape(w, h, f)
    rows = [text(r, "label", 66, "ink", max_w=w - 64) for r in label.split("/")]
    t = lines(rows, 8) if len(rows) > 1 else rows[0]
    g = group(w, h, [(p, 0, 0), (t, (w - t.w) / 2, 188 - (t.h / 2 if len(rows) > 1 else t.mid))])
    g.mid = 188
    return g


def badge(txt: str, up: bool) -> Pic:
    """표 안 변동 표시: 회색 사각형 + 화살표."""
    t = text(txt, "label", 38, "ink")
    w = max(62, t.w + 14)
    b = box(w, 60, "box", line=3)
    (a, ax, ay) = arrow((w / 2, 2 if up else 60), (w / 2, -40 if up else 102), 11, "#3A3C3A", (26, 42))
    top = 44 if up else 0
    return group(w, 104, [(a, ax, ay + top), (b, 0, top), (t, (w - t.w) / 2, top + 30 - t.mid)])


# ───────────────────────── 배경 ─────────────────────────
def _blur(a: np.ndarray, sigma: float) -> np.ndarray:
    r = int(sigma * 3)
    k = np.exp(-np.arange(-r, r + 1) ** 2 / (2 * sigma ** 2))
    k /= k.sum()
    for ax in (0, 1):
        a = sum(w * np.roll(a, i - r, ax) for i, w in enumerate(k))
    return a


@functools.lru_cache(maxsize=2)
def paper(W: int = W, H: int = H) -> Image.Image:
    """구겨진 종이 배경(크기 W×H). assets/paper_bg.jpg|png 가 있으면 그것을 쓰고, 없으면 접힌 자국을 그려 만든다."""
    for ext in ("png", "jpg"):
        custom = PKG / "assets" / f"paper_bg.{ext}"
        if custom.exists():
            im = Image.open(custom).convert("RGB")
            if (im.width > im.height) != (W > H):      # 가로 배경을 세로 화면에 쓸 때는 돌려서 결을 살린다
                im = im.transpose(Image.ROTATE_90)
            return im.resize((W, H), Image.LANCZOS)
    rng = np.random.default_rng(3)
    m = 24                                    # 흐림 처리에서 가장자리가 말리지 않게 넓게 그린 뒤 자른다
    w, h = W // 2 + 2 * m, H // 2 + 2 * m
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    z = np.zeros((h, w), np.float32)
    for i in range(70):                       # 길이·방향이 다른 접힌 자국을 쌓는다
        a, ln = rng.uniform(0, np.pi), rng.uniform(90, 420) if i < 38 else rng.uniform(40, 130)
        cx, cy, wd = rng.uniform(-60, w + 60), rng.uniform(-60, h + 60), ln * rng.uniform(0.35, 0.8)
        u = (xx - cx) * np.cos(a) + (yy - cy) * np.sin(a)
        d = -(xx - cx) * np.sin(a) + (yy - cy) * np.cos(a) + u * u / ln * rng.uniform(-0.12, 0.12)
        z += rng.choice([-1, 1]) * rng.uniform(0.5, 1.2) * np.abs(d) * np.exp(-(u / ln) ** 2 - (d / wd) ** 2)
    z = _blur(z, 1.6)
    dy, dx = np.gradient(z)
    light = -(dx + dy) * 0.7                  # 왼쪽 위에서 비추는 빛
    light /= np.percentile(np.abs(light), 96)
    g = np.where(light > 0, np.clip(light, 0, 1.6) * 9, np.clip(light, -1.9, 0) * 15) + rng.normal(0, 0.8, (h, w))
    g = (color("paper")[0] - 3 + g)[m:-m, m:-m]
    a = np.asarray(Image.fromarray(np.clip(g, 180, 250).astype(np.uint8)).resize((W, H), Image.BICUBIC)
                   .filter(ImageFilter.GaussianBlur(0.8)), np.int16)
    return Image.fromarray(np.clip(np.stack([a, a + 1, a - 1], 2), 0, 255).astype(np.uint8))


@functools.lru_cache(maxsize=1)
def newspaper() -> Image.Image:
    """이슈 목록·기사 화면의 흐린 신문 더미. assets/newspaper_bg.jpg|png 가 있으면 그것을 쓴다."""
    for ext in ("jpg", "png"):
        p = PKG / "assets" / f"newspaper_bg.{ext}"
        if p.exists():
            return Image.open(p).convert("RGB").resize((W, H))
    rng = np.random.default_rng(5)
    im = Image.new("RGB", (W, H), (190, 192, 194))
    g = np.linspace(0, 1, W)[None, :, None]
    top = np.linspace(1, 0.75, H)[:, None, None]
    im = Image.fromarray(((np.array([205, 206, 208]) * (1 - g * 0.18)) * top).astype(np.uint8).repeat(1, 0))
    d = ImageDraw.Draw(im)
    y = 120.0
    while y < H + 60:       # 오른쪽에 쌓인 종이 모서리
        t = float(rng.uniform(9, 30))
        x = 1130 + 90 * math.sin(y / 90) + float(rng.normal(0, 26)) - (y - 120) * 0.12
        c = int(rng.uniform(150, 246))
        d.polygon([(x, y + 22), (W + 40, y - 70), (W + 40, y - 70 + t), (x, y + 22 + t)], fill=(c, c, c - 2))
        d.line([(x, y + 22 + t), (W + 40, y - 70 + t)], fill=(96, 96, 96), width=3)
        y += t + 3
    return im.filter(ImageFilter.GaussianBlur(9))


def white() -> Image.Image:
    return Image.new("RGB", (W, H), (255, 255, 255))


def tint_bg(p: Pic, m: float) -> Pic:
    im = p.img.copy()
    im.putalpha(ImageChops.multiply(im.getchannel("A"), Image.new("L", im.size, int(255 * m))))
    return Pic(im, p.w, p.h, p.ox, p.oy, p.base, p.mid)


# ───────────────────────── 로고 ─────────────────────────
def logo_image(ep=None, name: str | None = None, w: int = 252, h: int = 120) -> Image.Image:
    """채널 로고를 w×h 안에 맞춘다. 순서: 에피소드 폴더의 logo= → assets/logo.png → 글자 로고(흰 글자 + 검은 입체)."""
    cand = ([Path(ep) / name] if ep and name else []) + [PKG / "assets" / "logo.png"]
    src = next((c for c in cand if c.exists()), None)
    if src:
        im = Image.open(src).convert("RGBA")
        im = im.crop(im.getbbox() or (0, 0, im.width, im.height))
    else:
        px = 220
        d_ = 22
        t = text("존버나드TV", "title", px, "white", outline=12, track=-0.03)
        im = Image.new("RGBA", (t.img.width + d_ + 4, t.img.height + d_ + 4), (0, 0, 0, 0))
        a = t.img.getchannel("A")
        k = Image.new("RGBA", t.img.size, (0, 0, 0, 255))
        k.putalpha(a)
        for i in range(d_, 0, -1):
            im.alpha_composite(k, (i, i))
        im.alpha_composite(t.img, (0, 0))
    k = min(w / im.width, h / im.height)
    return im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
