"""세로 쇼츠 화면(1080×1920) — 수페TV 롱폼의 색·글꼴·움직임을 세로 화면에 맞게 다시 배치한 것.

수페TV에는 쇼츠가 없으므로 가로 화면을 줄여 넣지 않고, 같은 재료(종이 배경·검정/빨강 제목·남색 막대·표·검은 테두리 아이콘)로
세로 화면을 새로 짠다. 각 함수는 장면 값(p)을 받아 (Slide, Live|None)을 돌려준다.
  Slide = 차례로 나오는 요소(motion.py), Live = 천천히 다가가는 사진이나 영상처럼 매 프레임 바뀌는 배경.

p 에는 계획서 값 말고도 _dir(폴더), _title(제목 두 줄)이 들어온다.
"""
from __future__ import annotations

import functools
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import draw, media
from .brand import brand, color
from .draw import Pic, box, disc, group, icon, lines, number, text
from .motion import Slide
from .templates import _tick, credit_text, items, label_rows, put, split

W, H = 1080, 1920
STILL = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def spec() -> dict:
    return brand()["shorts"]


# ───────────────────────── 글자 ─────────────────────────
def rich(s: str, role: str, px: int, fill="ink", hi="red", max_w: float | None = None, **kw) -> Pic:
    """'배터리도 *똑같다*' — 별표로 감싼 부분만 강조색."""
    parts = [(q, role, px, hi if i % 2 else fill) for i, q in enumerate(str(s).split("*")) if q]
    return text(parts, max_w=max_w, **kw)


def rich_rows(s: str, role: str, px: int, fill="ink", hi="red", max_w: float | None = None, gap: int = 14, align="center", **kw) -> Pic:
    """'/' 로 줄을 나눈 rich. 한 줄이라도 길면 모든 줄을 같은 크기로 줄인다."""
    rows = [r.strip() for r in str(s).split("/")]
    if max_w:
        px = min(draw.fit_px(r.replace("*", ""), role, px, max_w) for r in rows)
    pics = [rich(r, role, px, fill, hi, **kw) for r in rows]
    return lines(pics, gap, align) if len(pics) > 1 else pics[0]


def figure(s: str, px: int, fill="ink", max_w: float | None = None) -> Pic:
    """'1억 1,280만원'·'1.89배'처럼 숫자뿐이면 단위를 작게, '1년 넘게'처럼 말이 섞이면 모두 같은 크기로."""
    s = str(s).strip()
    if all(re.search(r"\d|^[:~]$", w) for w in s.split()):
        return number(s, px, fill, max_w=max_w)
    return text(s, "title", px, fill, max_w=max_w)


# ───────────────────────── 종이 화면 ─────────────────────────
@functools.lru_cache(maxsize=24)
def _board(title: tuple, credit: str | None, folder: str, logo: str | None) -> Image.Image:
    img = draw.paper(W, H).copy()
    paste_logo(img, folder, logo)
    T = spec()["title"]
    for s, y, px, c in zip(title, (T["y1"], T["y2"]), (T["px1"], T["px2"]), ("ink", "red")):
        if s:
            t = rich(s, "title", px, c, hi="red" if c == "ink" else "ink", max_w=T["max_w"])
            img.paste(t.img, (int(T["cx"] - t.w / 2 - t.ox), int(y - t.mid - t.oy)), t.img)
    if credit:
        paste_credit(img, credit)
    return img


def board(p: dict) -> Image.Image:
    return _board(tuple(p.get("_title") or ("", "")), p.get("credit"), str(p.get("_dir") or "."), p.get("_logo")).copy()


def paste_logo(img: Image.Image, folder=None, name: str | None = None) -> None:
    L = spec()["logo"]
    q = draw.logo_image(folder, name, L["w"], L["h"])
    img.paste(q, (int(L["cx"] - q.width / 2), int(L["cy"] - q.height / 2)), q)


def paste_credit(img: Image.Image, s: str, light: bool = False) -> None:
    C = spec()["credit"]
    t = text(credit_text(s), "credit", C["px"], "white" if light else "#444444", outline=3 if light else 0, max_w=900)
    img.paste(t.img, (int(C["cx"] - t.w / 2 - t.ox), int(C["cy"] - t.h / 2 - t.oy)), t.img)


def zone(note: bool = False) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = spec()["zone"]
    return x0, y0, x1, y1 - (58 if note else 0)


def foot_note(s: Slide, p: dict, step: int | None = None) -> None:
    """그림 아래 작은 설명(조건·기준)."""
    if p.get("note"):
        x0, _, x1, y1 = zone()
        put(s, text(p["note"], "label", 34, "#555555", max_w=spec()["safe_right"] - x0), cx=540, cy=y1 - 22, fx="fade", step=step)


def area(s: Slide, p: dict, last: int | None = None) -> tuple[int, int, int, int]:
    """그림 자리. head= 는 맨 위 작은 제목(처음부터), stamp= 는 맨 아래 빨간 상자(last 단계), note= 는 그 아래 조건 설명."""
    x0, y0, x1, y1 = zone(bool(p.get("note")))
    if p.get("head"):
        put(s, rich(p["head"], "title", 70, "ink", max_w=spec()["safe_right"] - x0), cx=530, mid=y0 + 40, fx="compress")
        y0 += 108
    if p.get("stamp") and last is not None:
        st = sticker(p["stamp"], 66)
        put(s, st, cx=530, cy=y1 - st.h / 2 - 6, fx="zoom", step=last, dur=9)
        y1 -= st.h + 26
    foot_note(s, p)
    return x0, y0, x1, y1


# ───────────────────────── 사진·영상 ─────────────────────────
def _nums(v: str, w: int, h: int) -> list[int]:
    out = []
    for q, full in zip(str(v).split(","), (w, h, w, h)):
        q = q.strip()
        out.append(round(float(q[:-1]) / 100 * full) if q.endswith("%") else round(float(q)))
    return out


def pixelate(im: Image.Image, spots: str | None) -> Image.Image:
    """mosaic="x,y,w,h; x,y,w,h" (원본 픽셀 또는 %) 자리를 알아볼 수 없게 뭉갠다. 얼굴·번호판용."""
    for q in str(spots or "").split(";"):
        if q.strip():
            x, y, w, h = _nums(q, *im.size)
            x, y = max(0, x), max(0, y)
            part = im.crop((x, y, min(im.width, x + w), min(im.height, y + h)))
            k = max(6, round(max(part.size) / 9))
            small = part.resize((max(1, part.width // k), max(1, part.height // k)), Image.BOX)
            im.paste(small.resize(part.size, Image.NEAREST), (x, y))
    return im


@functools.lru_cache(maxsize=24)
def _photo(path: str, crop: str | None, mosaic: str | None) -> Image.Image:
    im = pixelate(Image.open(path).convert("RGB"), mosaic)
    if crop:
        x, y, w, h = _nums(crop, *im.size)
        im = im.crop((x, y, min(im.width, x + w), min(im.height, y + h)))
    return im


def photo(p: dict, key: str = "photo") -> Image.Image:
    """값 이름은 photo·crop·mosaic, 두 번째 사진은 photo2·crop2·mosaic2."""
    n = key[len("photo"):] if key.startswith("photo") else ""
    return _photo(str(Path(p["_dir"]) / p[key]), p.get("crop" + n), p.get("mosaic" + n))


def cover(im: Image.Image, w: int, h: int, fx: float = 0.5, fy: float = 0.5) -> Image.Image:
    """w×h를 꽉 채우게 키우고 자른다. fx·fy = 남길 중심(0~1)."""
    k = max(w / im.width, h / im.height)
    a = im.resize((max(w, round(im.width * k)), max(h, round(im.height * k))), Image.LANCZOS)
    x, y = round((a.width - w) * fx), round((a.height - h) * fy)
    return a.crop((x, y, x + w, y + h))


def backdrop(im: Image.Image, dim: float = 0.42) -> Image.Image:
    """같은 사진을 흐리고 어둡게 해서 세로 화면을 채운다(가운데 선명한 사진은 원래 밝기 그대로 얹는다)."""
    a = cover(im, W // 6, H // 6).filter(ImageFilter.GaussianBlur(9)).resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(6))
    return Image.blend(Image.new("RGB", (W, H), "black"), a, dim)


@functools.lru_cache(maxsize=16)
def edge_mask(w: int, h: int, top: int, bottom: int) -> Image.Image:
    m = np.ones(h, np.float32)
    if top:
        m[:top] = np.linspace(0, 1, top) ** 1.4
    if bottom:
        m[-bottom:] = np.linspace(1, 0, bottom) ** 1.4
    return Image.fromarray((np.repeat(m[:, None], w, 1) * 255).astype(np.uint8))


@dataclass
class Tile:
    """화면 한 조각: 사진(천천히 확대) 또는 영상."""
    box: tuple[int, int, int, int]
    src: Image.Image | None = None
    zoom: float = 0.07
    out: bool = False                 # True면 멀어진다
    mask: Image.Image | None = None
    clip: dict | None = None
    _pipe: object = None
    _last: Image.Image | None = None

    def draw(self, dst: Image.Image, f: int, n: int) -> None:
        x, y, w, h = self.box
        im = self._clip(f) if self.clip else self._still(f, n)
        dst.paste(im, (x, y), self.mask)

    def _still(self, f: int, n: int) -> Image.Image:
        _, _, w, h = self.box
        t = f / max(1, n - 1)
        s = 1 + self.zoom * ((1 - t) if self.out else t)
        a = self.src.width / w / s
        b = self.src.height / h / s
        return self.src.transform((w, h), Image.AFFINE, (a, 0, (self.src.width - w * a) / 2, 0, b, (self.src.height - h * b) / 2), Image.BICUBIC)

    def _clip(self, f: int) -> Image.Image:
        """f는 0부터 차례로 불러야 한다. 영상이 끝나면 마지막 화면을 유지한다."""
        _, _, w, h = self.box
        if self._pipe is None:
            c = self.clip
            vf = f"{c['crop']}scale={w}:{h}:force_original_aspect_ratio=increase:flags=bicubic,crop={w}:{h},setsar=1,fps=30"
            self._pipe = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{c['from']:.3f}", "-i", c["path"], "-an", "-vf", vf, "-f", "rawvideo",
                                           "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
        b = self._pipe.stdout.read(w * h * 3)
        if len(b) == w * h * 3:
            im = Image.frombytes("RGB", (w, h), b)
            self._last = pixelate(im, self.clip.get("mosaic"))      # 영상의 모자이크 자리는 화면에 보이는 조각 기준 %
        elif self._last is None:
            raise RuntimeError(f"영상을 읽지 못했습니다: {self.clip['path']}")
        return self._last

    def close(self) -> None:
        if self._pipe is not None:
            self._pipe.kill()                  # 먼저 끝내고 닫는다(거꾸로 하면 ffmpeg가 쓰다 만 오류를 찍는다)
            self._pipe.stdout.close()
            self._pipe.wait()
            self._pipe = None


class Live:
    """매 프레임 다시 그리는 배경. base 위에 조각(Tile)들을 얹고, 그 위에 top(그림자·글자 받침)을 얹는다."""

    def __init__(self, base: Image.Image):
        self.base = base
        self.tiles: list[Tile] = []
        self.top: Image.Image | None = None

    def frame(self, f: int, n: int) -> Image.Image:
        im = self.base.copy()
        for t in self.tiles:
            t.draw(im, f, n)
        if self.top is not None:
            im.paste(self.top, (0, 0), self.top)
        return im

    def close(self) -> None:
        for t in self.tiles:
            t.close()


def tile(p: dict, box_: tuple[int, int, int, int], key: str = "photo", mask=None, zoom: float = 0.07, out: bool = False) -> Tile:
    """photo=사진 또는 clip=영상(from=초). 사진은 확대해도 흐려지지 않게 조금 크게 만들어 둔다."""
    _, _, w, h = box_
    ck = key.replace("photo", "clip")
    if p.get(ck):
        path = Path(p["_dir"]) / p[ck]
        n = key[len("photo"):]
        info = media.probe(path)
        crop = ""
        if p.get("crop" + n):
            x, y, cw, ch = _nums(p["crop" + n], info["width"], info["height"])
            crop = f"crop={cw // 2 * 2}:{ch // 2 * 2}:{x}:{y},"
        return Tile(box_, clip={"path": str(path), "from": float(p.get("from" + n, 0)), "crop": crop, "mosaic": p.get("mosaic" + n)}, mask=mask)
    im = photo(p, key)
    fx, fy = (float(v) for v in str(p.get("focus" + key[len("photo"):], "0.5,0.5")).split(","))
    k = 1 + zoom
    return Tile(box_, cover(im, round(w * k), round(h * k), fx, fy), zoom=zoom, out=out, mask=mask)


def still_of(p: dict, key: str = "photo") -> Image.Image:
    """배경을 만들 정지 화면(영상이면 첫 장면)."""
    ck = key.replace("photo", "clip")
    if p.get(ck):
        t = tile(p, (0, 0, W, W * 9 // 16), key)
        im = Image.new("RGB", (W, W * 9 // 16))
        t.draw(im, 0, 1)
        t.close()
        return im
    return photo(p, key)


def shade(top: float = 0.0, bottom: float = 0.0, y0: int = 0, y1: int = H) -> Image.Image:
    """글자가 놓일 위·아래만 어둡게 하는 받침."""
    a = np.zeros(H, np.float32)
    if top:
        a[:y0] = top * (1 - np.linspace(0, 1, max(1, y0)) ** 1.8)
    if bottom:
        a[y1:] = np.maximum(a[y1:], bottom * np.linspace(0, 1, max(1, H - y1)) ** 0.7)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    im.putalpha(Image.fromarray((np.repeat(a[:, None], W, 1) * 255).astype(np.uint8)))
    return im


def tag(s: str, px: int = 34) -> Pic:
    """사진 왼쪽 위 이름표: 검은 상자 + 흰 글자(무슨 차인지, 직접 찍은 것인지)."""
    t = text(s, "label", px, "white", max_w=760)
    b = box(t.w + 36, px + 26, "black", radius=8, alpha=205)
    return group(b.w, b.h, [(b, 0, 0), (t, 18, b.h / 2 - t.mid)])


def sticker(s: str, px: int = 96, fill="red", ink="white", max_w: int = 860, line: int = 6) -> Pic:
    """빨간 상자 + 흰 숫자. '작은 말/큰 숫자'면 위에 작은 줄을 얹는다."""
    small, _, big = s.partition("/") if "/" in s else ("", "", s)
    t = figure(big, px, ink, max_w - 60)
    w, h = t.w + 60, t.h + 44
    parts = [(box(w, h, fill, line=line, radius=14), 0, 0), (t, 30, h / 2 - t.h / 2)]
    if small:
        q = text(small.strip(), "label", round(px * 0.42), "white", max_w=max_w - 50)
        bw, bh = q.w + 36, round(px * 0.42) + 26
        w2 = max(w, bw)
        parts = [(parts[0][0], (w2 - w) / 2, bh - 6), (t, (w2 - t.w) / 2, bh - 6 + h / 2 - t.h / 2),
                 (box(bw, bh, "black", radius=8), (w2 - bw) / 2, 0), (q, (w2 - q.w) / 2, bh / 2 - q.mid)]
        w, h = w2, h + bh - 6
    return draw.add_shadow(group(w, h, parts), 5, 7, 6, 120)


# ───────────────────────── 첫 장면과 전체 화면 사진 ─────────────────────────
def _hook_text(p: dict, y: int) -> list[tuple[Pic, float]]:
    """노란 줄 + 흰 줄. '/'로 줄을 나눈다. (그림, 가운데 y) 목록."""
    K = spec()["hook"]
    out = []
    for key, px, c in (("top", K["px1"], K["yellow"]), ("main", K["px2"], "white")):
        rows = [r.strip() for r in str(p.get(key, "")).split("/") if r.strip()]
        if key == "main" and rows:                      # 짧은 글은 폭이 허락하는 만큼 키운다
            px = min(K["px2_max"], *(draw.fit_px(r.replace("*", ""), "title", K["px2_max"], K["max_w"] - 40) for r in rows))
        for r in rows:
            if r:
                t = rich(r, "title", px, c, hi="#FF3B30" if c == "white" else "white", max_w=K["max_w"], outline=11, shadow=(4, 7, 7, 150))
                out.append((t, y + t.h / 2))
                y += t.h + 30
    return out


def hook(p: dict) -> tuple[Slide, Live]:
    """첫 장면. 흐린 배경 + 선명한 사진 띠 + 노란 줄(top)·흰 줄(main). 글자는 첫 프레임부터 다 보인다.
    photo2가 있으면 위아래로(side=1 이면 좌우로) 나눈다(mid=VS). tags="최고가/2억 3,950만원|…" 는 cues 때 하나씩 튀어나오는 빨간 상자."""
    s = Slide(None, size=(W, H))
    two = bool(p.get("photo2") or p.get("clip2"))
    live = Live(backdrop(still_of(p), float(p.get("dim", 0.42))))
    ty = 205
    texts = _hook_text(p, ty)
    y0 = int(max([b + t.h / 2 for t, b in texts] or [420])) + (26 if two else 0)
    if two:
        end = spec()["credit"]["cy"] - 30
        if p.get("side"):                               # 왼쪽 | 오른쪽
            bw, bh = (W - 10) // 2, end - y0
            spots = [(0, y0, bw, bh), (bw + 10, y0, bw, bh)]
        else:                                           # 위 / 아래
            bw, bh = W, (end - y0 - 10) // 2
            spots = [(0, y0, bw, bh), (0, y0 + bh + 10, bw, bh)]
        live.tiles = [tile(p, spots[0], "photo"), tile(p, spots[1], "photo2", out=True)]
        ImageDraw.Draw(live.base).rectangle((0, y0 - 8, W, spots[1][1] + bh + 8), fill=color("red"))
    else:
        y0 -= 40
        bh = spec()["credit"]["cy"] + 26 - y0
        spots = [(0, y0, W, bh)]
        live.tiles = [tile(p, spots[0], "photo", mask=edge_mask(W, bh, 90, 70))]
    logo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    paste_logo(logo, p["_dir"], p.get("_logo"))
    s.add(logo, 0, 0, "cut")
    for t, cy in texts:
        put(s, t, cx=540, cy=cy, fx="cut")
    for k, lab in enumerate(split(p, "label")):
        if lab and k < len(spots):
            put(s, tag(lab), x=spots[k][0] + 24, top=spots[k][1] + (20 if two else 76), fx="cut")
    if two and p.get("mid"):
        c = disc(170, "red", line=8, edge="white")
        t = text(p["mid"], "title", 76, "white", max_w=130)
        put(s, draw.add_shadow(group(170, 170, [(c, 0, 0), (t, 85 - t.w / 2, 85 - t.mid)])), cx=540, cy=(spots[0][1] + spots[1][1] + bh) / 2, fx="cut")
    tags_ = split(p, "tags")
    for k, q in enumerate(tags_):
        st = sticker(q, 104 if not two else 84, max_w=bw - (100 if p.get("side") else 60) if two else 860)
        if two and p.get("side"):
            x, y, w, h = spots[min(k, 1)]
            put(s, st, cx=min(x + w / 2, spec()["zone"][2] - 6 - st.w / 2), cy=y + h - st.h / 2 - 34, fx="zoom", step=k, dur=8)      # 오른쪽 버튼 자리를 비운다
        elif two and len(tags_) >= 2:
            put(s, st, right=900, cy=spots[min(k, 1)][1] + bh * (0.42 if k == 0 else 0.66), fx="zoom", step=k, dur=8)
        else:                                       # 한 장짜리는 같은 자리에서 다음 것으로 바뀐다
            put(s, st, cx=540, cy=y0 + bh - 40 - st.h / 2 - 30, fx="zoom", step=k, dur=8, out_step=k + 1 if k + 1 < len(tags_) else None)
    if p.get("credit"):
        c = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        paste_credit(c, p["credit"], light=True)
        s.add(c, 0, 0, "cut")
    return s, live


def full(p: dict) -> tuple[Slide, Live]:
    """사진·영상이 화면을 꽉 채운다(원래 밝기). lines="줄1|*강조* 줄2" 는 cues 때 하나씩, label은 위 이름표.
    band=1 이면 가로 영상을 세로로 억지로 늘리지 않고, 흐린 배경 위에 선명한 띠로 놓는다."""
    s = Slide(None, size=(W, H))
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    paste_logo(ov, p["_dir"], p.get("_logo"))
    if p.get("credit"):
        paste_credit(ov, p["credit"], light=True)
    s.add(ov, 0, 0, "cut")
    y = 214
    if p.get("label"):
        put(s, tag(p["label"], 36), cx=540, top=y, fx="cut")
        y += 92
    rows = split(p, "lines")
    px = min([110] + [draw.fit_px(r.replace("*", ""), "title", 110, 980) for r in rows])
    for k, r in enumerate(rows):
        t = rich(r, "title", px, "white", hi=spec()["hook"]["yellow"], outline=10, shadow=(4, 7, 7, 150))
        put(s, t, cx=540, top=y, fx="compress", step=k)
        y += t.h + 26
    if p.get("band"):
        y1 = spec()["credit"]["cy"] + 26                    # 첫 장면의 사진 띠와 같은 자리에서 끝난다(바로 아래가 자막)
        y0 = max(y1 - W * 3 // 4, y - 6)                    # 4:3. 글이 길면 띠가 낮아진다
        live = Live(backdrop(still_of(p), float(p.get("dim", 0.42))))
        live.tiles = [tile(p, (0, y0, W, y1 - y0), "photo", mask=edge_mask(W, y1 - y0, 36, 36))]
    else:
        live = Live(Image.new("RGB", (W, H), "black"))
        live.tiles = [tile(p, (0, 0, W, H), "photo", zoom=0.06)]
        live.top = shade(top=0.55, y0=640, bottom=0.45, y1=1240)
    return s, live


# ───────────────────────── 막대·표 ─────────────────────────
def _dashed(w: int, h: int) -> Pic:
    """값을 알 수 없는 막대: 빨간 점선 상자 + 물음표."""
    def f(d, s, o):
        d.rectangle((o, o, o + w * s, o + h * s), fill=(255, 255, 255, 255))
        for x in range(0, w, 34):
            for y in (0, h - 5):
                d.rectangle((o + x * s, o + y * s, o + min(w, x + 20) * s, o + (y + 5) * s), fill=(*color("red"), 255))
        for x in (0, w - 5):
            d.rectangle((o + x * s, o, o + (x + 5) * s, o + h * s), fill=(*color("red"), 255))
    q = text("?  ?  ?", "title", round(h * 0.8), "red")
    return group(w, h, [(draw.shape(w, h, f), 0, 0), (q, (w - q.w) / 2, h / 2 - q.h / 2)])


def rank(p: dict) -> tuple[Slide, None]:
    """줄 세우기(head·stamp·note 가능). data="니오 ES9:12670|GV90 네오룬:23950!" show="1억 2,670만|2억 3,950만"(화면에 쓸 값).
    값이 ? 면 점선 막대 + show 글자. 이름 | 값 한 줄 아래에 막대."""
    s, its, show = Slide(board(p), gap=8), items(p), split(p, "show")
    x0, y0, _, y1 = area(s, p, len(its))
    x1 = spec()["safe_right"]
    n = max(1, len(its))
    pitch = min(236, (y1 - y0) / n)
    lp, vp, bh = (round(min(max(pitch * k, lo), hi)) for k, lo, hi in ((0.31, 44, 64), (0.40, 54, 92), (0.22, 17, 58)))
    y = y0 + (y1 - y0 - pitch * n) / 2
    mx = float(p.get("max", max([abs(i["value"] or 0) for i in its] or [1]) or 1))
    for k, it in enumerate(its):
        c = "red" if it["hi"] else p.get("color", "navy")
        base = y + k * pitch + vp * 0.92
        v = show[k] if k < len(show) and show[k] else it["raw"] + p.get("unit", "")
        q = number(v, vp, "red" if it["hi"] else "ink", max_w=440)
        put(s, q, right=x1, base=base, step=k)
        put(s, text(it["label"], "label", lp, "ink", max_w=x1 - x0 - q.w - 24), x=x0, base=base, fx="fade", step=k)
        top = base + pitch * 0.12
        if it["value"] is None:
            put(s, _dashed(x1 - x0, bh), x=x0, top=top, fx="wipe_r", step=k, dur=12)
        else:
            put(s, box(max(8, (x1 - x0) * abs(it["value"]) / mx), bh, c, line=2, radius=3), x=x0, top=top, fx="wipe_r", step=k, dur=12)
    return s, None


def same(p: dict) -> tuple[Slide, None]:
    """값은 다른데 내용은 같은 표. heads="1억 3,950만|…!" subs="스탠다드|…" rows="배터리:123.5:kWh|…" 줄마다 cues 하나."""
    s, heads, subs = Slide(board(p), gap=10), items({"data": p.get("heads", "")}), split(p, "subs")
    rows = [[c.strip() for c in r.split(":")] for r in split(p, "rows")]
    x0, y0, x1, y1 = zone(bool(p.get("note")))
    n = max(1, len(heads))
    cw = (x1 - x0) / n
    hh = 158
    for k, h in enumerate(heads):
        q = [(box(cw - 10, hh, "red" if h["hi"] else "navy", line=4, radius=12), 0, 0)]
        a = text(subs[k] if k < len(subs) else "", "label", 34, "white", max_w=cw - 30)
        b = rich_rows(h["label"], "number", 50, "white", max_w=cw - 26, gap=8)
        tot = a.h + 14 + b.h
        q += [(a, (cw - 10 - a.w) / 2, (hh - tot) / 2), (b, (cw - 10 - b.w) / 2, (hh - tot) / 2 + a.h + 14)]
        put(s, group(cw - 10, hh, q), x=x0 + k * cw + 5, top=y0, fx="zoom", delay=k * 3, dur=9)
    m = max(1, len(rows))
    rh = min(178, (y1 - y0 - hh - 16) / m)
    for j, r in enumerate(rows):
        lab, val, unit = (r + ["", ""])[:3]
        y = y0 + hh + 16 + j * rh
        cells = [(box(x1 - x0 - 10, rh - 14, "white", line=4, radius=12), 0, 0)]
        t = rich(lab, "label", 40, "#444444", max_w=420)
        cells.append((t, 22, 18 - t.mid + 22))
        v = number(val, 58, "ink", max_w=cw - 34) if not unit else text([(val, "number", 58, "ink"), (unit, "number", 32, "ink")], max_w=cw - 26)
        vy = (rh - 14) * 0.66
        for k in range(n):
            cells.append((v, k * cw + (cw - 10 - v.w) / 2, vy - v.mid))
        put(s, group(x1 - x0 - 10, rh - 14, cells), x=x0 + 5, top=y, fx="wipe_r", step=j)
        st = sticker(p.get("stamp", "전부 똑같음"), 34, line=4)
        put(s, st, right=spec()["safe_right"] - 6, cy=y + 24, fx="zoom", step=j, delay=9, dur=8)
    foot_note(s, p)
    return s, None


def _name_strip(w: int, h: int, s: str, fill) -> Pic:
    t = text(s, "label", 48, "white", max_w=w - 28)
    return group(w, h, [(box(w, h, fill, line=5, radius=14), 0, 0), (t, (w - t.w) / 2, h / 2 - t.mid)])


def vs(p: dict) -> tuple[Slide, None]:
    """한 판 대결. topic=스피커 icon=headphone a="GV90:25개" b="니오 ES9:47개" win=a|b|= sub_a sub_b. 값이 글이면 '/'로 줄을 나눈다.
    나오는 순서: a → b → 승 표시."""
    s = Slide(board(p), gap=12)
    x0, y0, x1, y1 = zone(bool(p.get("note")))
    ic = icon(p["icon"], 104, p["_dir"]) if p.get("icon") else None
    t = rich(p.get("topic", ""), "title", 80, "ink", max_w=700)
    w = t.w + (ic.w + 24 if ic else 0)
    if ic:
        put(s, ic, x=540 - w / 2, cy=y0 + 62, fx="cut")
    put(s, t, x=540 - w / 2 + (ic.w + 24 if ic else 0), mid=y0 + 62, fx="cut")
    cw, ch, top = 408, min(560, y1 - y0 - 150), y0 + 150
    for k, (key, cx, col) in enumerate((("a", x0 + cw / 2, "navy"), ("b", spec()["safe_right"] - cw / 2 + 24, "gray"))):
        name, _, val = str(p.get(key, "")).partition(":")
        win = p.get("win") == key
        cells = [(box(cw, ch, "white", line=6, edge="black", radius=16), 0, 0), (_name_strip(cw, 92, name, col), 0, 0)]
        put(s, group(cw, ch, cells), cx=cx, top=top, fx="cut")
        num = bool(re.match(r"^[+\-]?[\d.,]+\D{0,4}$", val.strip()))
        v = number(val.strip(), 170, "red" if win else "ink", max_w=cw - 44) if num else \
            rich_rows(val.strip(), "title", 62, "red" if win else "ink", max_w=cw - 40, gap=18)
        sub = p.get("sub_" + key)
        cy = top + 92 + (ch - 92) * (0.42 if sub else 0.5)
        put(s, v, cx=cx, cy=cy, fx="compress", step=k)
        if sub:
            put(s, label_rows(sub, 38, "#555555", cw - 40, 10), cx=cx, cy=top + 92 + (ch - 92) * 0.8, fx="fade", step=k, delay=6)
        if win:
            put(s, draw.frame(cw + 14, ch + 14, 12, "red"), cx=cx, cy=top + ch / 2, fx="split", step=2)
            d = group(128, 128, [(disc(128, "red", line=7, edge="white"), 0, 0)])
            q = text(p.get("mark", "승"), "title", 72, "white")
            put(s, draw.add_shadow(group(128, 128, [(d, 0, 0), (q, 64 - q.w / 2, 64 - q.mid)])), cx=cx + cw / 2 - 40, cy=top + ch - 34, fx="zoom",
                step=2, dur=9, delay=4)
    if p.get("win") == "=":
        st = sticker(p.get("mark", "비슷"), 72)
        put(s, st, cx=(x0 + spec()["safe_right"] + 24) / 2, top=min(top + ch + 14, y1 - st.h), fx="zoom", step=2, dur=9)
    foot_note(s, p)
    return s, None


def score(p: dict) -> tuple[Slide, None]:
    """판마다 점수가 오르는 대결표. a·b=이름 rounds="가격/2억 3,950만/1억 2,670만:b|배터리/123.5kWh/102kWh:a|…" 한 판에 cues 하나.
    사이에 사진을 넣을 때: upto=7 은 7판까지만 보이고, 다음 화면에서 done=7 을 주면 앞의 7판은 처음부터 보인다."""
    s = Slide(board(p), gap=8)
    x0, y0, x1, y1 = zone(bool(p.get("note")))
    rs = []
    for r in split(p, "rounds"):
        body, _, w = r.rpartition(":")
        q = [c.strip() for c in body.split("/")]
        rs.append((q[0], q[1] if len(q) > 1 else "", q[2] if len(q) > 2 else "", w.strip()))
    right = spec()["safe_right"] + 24
    mid = (x0 + right) / 2
    sb = 132                                                     # 점수판
    for name, cx, c in ((p.get("a", "A"), x0 + 125, "navy"), (p.get("b", "B"), right - 125, "red")):
        put(s, _name_strip(250, sb, name, c), cx=cx, top=y0, fx="cut")
    put(s, text(":", "title", 100, "ink"), cx=mid, cy=y0 + sb / 2, fx="cut")

    def digit(v: int, c) -> Pic:
        t = text(str(v), "number", 118, c)
        return group(124, sb, [(box(124, sb, "white", line=6, radius=12), 0, 0), (t, 62 - t.w / 2, sb / 2 - t.h / 2)])
    pos = {"a": mid - 96, "b": mid + 96}
    for k, c in (("a", "navy"), ("b", "red")):
        put(s, digit(0, c), cx=pos[k], top=y0, fx="cut")
    n = max(1, len(rs))
    rh = min(84, (y1 - y0 - sb - 18) / n)
    done = int(p.get("done", 0))
    cnt = {"a": 0, "b": 0}
    side = 292
    for k, (lab, va, vb, w) in enumerate(rs[: int(p.get("upto", n))]):
        y = y0 + sb + 18 + k * rh
        h = rh - 8
        cells = [(box(right - x0, h, "white", line=3, radius=10), 0, 0)]
        for key, val, x in (("a", va, 0), ("b", vb, right - x0 - side)):
            on = w == key
            if on:
                cells.append((box(side, h, "navy" if key == "a" else "red", line=3, radius=10), x, 0))
            t = text(val, "number" if re.search(r"\d", val) else "label", 40, "white" if on else "#8A8A8A", max_w=side - 24)
            cells.append((t, x + (side - t.w) / 2, h / 2 - t.h / 2 if re.search(r"\d", val) else h / 2 - t.mid))
        t = text(lab, "label", 40, "ink", max_w=right - x0 - 2 * side - 16)
        cells.append((t, (right - x0 - t.w) / 2, h / 2 - t.mid))
        st = {"fx": "cut"} if k < done else {"fx": "wipe_r", "step": k - done, "dur": 10}
        put(s, group(right - x0, h, cells), x=x0, top=y, **st)
        if w in cnt:
            cnt[w] += 1
            if k >= done:
                put(s, digit(cnt[w], "navy" if w == "a" else "red"), cx=pos[w], top=y0, fx="zoom", step=k - done, dur=6, delay=6)
            elif k == done - 1 or w not in [q[3] for q in rs[k + 1:done]]:
                put(s, digit(cnt[w], "navy" if w == "a" else "red"), cx=pos[w], top=y0, fx="cut")
    foot_note(s, p)
    return s, None


def check(p: dict) -> tuple[Slide, None]:
    """되는 것·안 되는 것 표. cols="GV90|니오·화웨이" rows="차선 유지:o,o|도심 신호등:x,o|…" 줄마다 cues 하나. x는 '없음' 글자로 쓴다."""
    s = Slide(board(p), gap=8)
    x0, y0, x1, y1 = zone(bool(p.get("note")))
    cols = split(p, "cols")
    rows = [(r.rpartition(":")[0].strip(), [c.strip().lower() for c in r.rpartition(":")[2].split(",")]) for r in split(p, "rows")]
    right = spec()["safe_right"] + 24
    cw = 186
    hh = 104
    m = max(1, len(cols))
    lx = right - m * cw
    for k, c in enumerate(cols):
        put(s, group(cw - 8, hh, [(box(cw - 8, hh, "navy" if k == 0 else "gray", line=4, radius=10), 0, 0),
                                  *(lambda t: [(t, (cw - 8 - t.w) / 2, hh / 2 - (t.h / 2 if "/" in c else t.mid))])(label_rows(c, 38, "white", cw - 28, 10))]),
            x=lx + k * cw + 4, top=y0, fx="cut")
    n = max(1, len(rows))
    rh = min(118, (y1 - y0 - hh - 14) / n)
    for j, (lab, marks) in enumerate(rows):
        y = y0 + hh + 14 + j * rh
        h = rh - 10
        bad = marks and marks[0] == "x"
        cells = [(box(right - x0, h, "#FFE3E3" if bad else "white", line=4, edge="red" if bad else "black", radius=10), 0, 0)]
        t = rich(lab, "label", 44, "ink", max_w=lx - x0 - 40)
        cells.append((t, 22, h / 2 - t.mid))
        for k, q in enumerate(marks[:m]):
            cx = lx - x0 + k * cw + cw / 2
            if q == "o":
                g = _tick(52)
                cells.append((g, cx - g.w / 2, h / 2 - g.h / 2))
            elif q in ("x", "-"):
                g = text(p.get("no", "없음"), "title", 48, "red" if q == "x" else "#888888")
                cells.append((g, cx - g.w / 2, h / 2 - g.mid))
        put(s, group(right - x0, h, cells), x=x0, top=y, fx="wipe_r", step=j, dur=11)
    foot_note(s, p)
    return s, None


# ───────────────────────── 그림 ─────────────────────────
def _display(w: int, h: int, c0, c1) -> Pic:
    """검은 테두리의 넓은 차량 화면(그라데이션)."""
    a, b = np.array(color(c0), float), np.array(color(c1), float)
    g = np.linspace(0, 1, w)[None, :, None]
    im = Image.fromarray((a + (b - a) * g).repeat(h, 0).astype(np.uint8)).convert("RGBA")
    m = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 2 - 1, h * 2 - 1), 44, fill=255)
    im.putalpha(m.resize((w, h), Image.LANCZOS))
    return draw.add_shadow(group(w + 36, h + 36, [(box(w + 36, h + 36, "#111111", radius=36), 0, 0), (Pic(im, w, h, 0, 0, h, h / 2), 18, 18)]), 4, 8, 8, 120)


def screen(p: dict) -> tuple[Slide, None]:
    """한 화면에 운영체제 두 개. a="주행할 때:23.6인치:플레오스 커넥트:현대차" b="정차·확장 화면:24.6인치:webOS:LG" stamp="서로 다른 OS".
    순서(7단계): a 화면 → a 인치 → a 이름 → b 화면 → b 인치 → b 이름 → 도장."""
    s = Slide(board(p), gap=9)
    _, y0, _, y1 = zone(bool(p.get("note")))
    cx, w, h = 522, 782, 216
    pitch = (y1 - y0) / 2
    for k, (key, c) in enumerate((("a", ("#0C304A", "#2F6F9F")), ("b", ("#7A0F35", "#C2185B")))):
        q = [v.strip() for v in str(p.get(key, "")).split(":")] + [""] * 4
        top = y0 + k * pitch + 14
        put(s, _name_strip(w + 36, 78, q[0], "gray"), cx=cx, top=top, fx="wipe_r", step=k * 3)
        put(s, _display(w, h, *c), cx=cx, top=top + 86, fx="zoom", step=k * 3, delay=3, dur=9)
        x, y = cx - w / 2, top + 86 + 18
        put(s, number(q[1], 100, "white", max_w=w * 0.42), x=x + 36, cy=y + h / 2, step=k * 3 + 1)
        put(s, text(q[2], "title", 66, "white", max_w=w * 0.48), x=x + w * 0.49, mid=y + h * 0.36, step=k * 3 + 2)
        put(s, text(q[3], "label", 40, "white", max_w=w * 0.48), x=x + w * 0.49, mid=y + h * 0.72, fx="fade", step=k * 3 + 2)
    if p.get("stamp"):
        put(s, sticker(p["stamp"], 72), right=spec()["safe_right"], cy=y0 + 2 * pitch - 26, fx="zoom", step=6, dur=9)
    foot_note(s, p)
    return s, None


def road(p: dict) -> tuple[Slide, None]:
    """세로 일정표(head·stamp·note 가능). items="2026.11/고속도로 보조로 출시|2028 상반기/엔비디아 L2+|…!" 하나에 cues 하나.
    upto=2 는 둘째까지만, done=2 는 둘째까지 처음부터 보인다."""
    s, its = Slide(board(p), gap=12), items(p, "items")
    done, upto = int(p.get("done", 0)), int(p.get("upto", len(its)))
    x0, y0, x1, y1 = area(s, p, upto - done)
    n = max(1, len(its))
    pitch = min(212, (y1 - y0) / n)
    y = y0 + (y1 - y0 - pitch * n) / 2
    cx = x0 + 34
    put(s, box(10, pitch * (n - 1) + 6, "black"), cx=cx, top=y + pitch / 2 - 3, fx="cut" if done else "wipe_d", dur=16)
    for k, it in enumerate(its[:upto]):
        a, _, b = it["label"].partition("/")
        if it["raw"]:
            b = f"{b}:{it['raw']}" if b else it["raw"]
        cy = y + pitch * (k + 0.5)
        put(s, disc(60, "red" if it["hi"] else "navy", line=8, edge="black"), cx=cx, cy=cy, **({"fx": "cut"} if k < done else {"fx": "zoom", "step": k - done, "dur": 8}))
        w, h = spec()["safe_right"] + 24 - (cx + 62), pitch - 26
        t1 = text(a.strip(), "number", round(min(62, h * 0.40)), "red" if it["hi"] else "ink", max_w=w - 50)
        t2 = rich_rows(b.strip().replace(" / ", "/"), "label", round(min(46, h * 0.32)), "ink", max_w=w - 50, gap=8, align="left")
        g = min(20, h * 0.10)
        tot = t1.h + g + t2.h
        card = [(box(w, h, "white", line=5, edge="red" if it["hi"] else "black", radius=14), 0, 0), (t1, 26, (h - tot) / 2), (t2, 26, (h - tot) / 2 + t1.h + g)]
        put(s, group(w, h, card), x=cx + 62, cy=cy, **({"fx": "cut"} if k < done else {"fx": "wipe_r", "step": k - done}))
    return s, None


def cards(p: dict) -> tuple[Slide, None]:
    """아이콘 카드. items="car:코치도어/문이 양쪽으로 열림|cold:냉장고!|…" 하나에 cues 하나(head·stamp·note 가능). 아이콘은 assets/icons 이름이나 PNG."""
    s = Slide(board(p), gap=10)
    rows = []
    for r in split(p, "items"):
        hi = r.endswith("!")
        ic, _, body = r.rstrip("!").partition(":")
        a, _, b = body.partition("/")
        rows.append((ic.strip(), a.strip(), b.strip(), hi))
    x0, y0, _, y1 = area(s, p, len(rows))
    right = spec()["safe_right"] + 24
    n = max(1, len(rows))
    pitch = min(216, (y1 - y0) / n)
    y = y0 + (y1 - y0 - pitch * n) / 2
    for k, (ic, a, b, hi) in enumerate(rows):
        w, h = right - x0, pitch - 24
        g = [(box(w, h, "white", line=6, edge="red" if hi else "black", radius=18), 0, 0)]
        q = icon(ic, round(min(128, h * 0.74)), p["_dir"])
        g.append((q, 92 - q.w / 2, h / 2 - q.h / 2))
        t1 = rich(a, "title", 66, "red" if hi else "ink", max_w=w - 210)
        if b:
            t2 = rich(b, "label", 42, "#444444", max_w=w - 210)
            tot = t1.h + 18 + t2.h
            g += [(t1, 180, (h - tot) / 2), (t2, 180, (h - tot) / 2 + t1.h + 18)]
        else:
            g.append((t1, 180, h / 2 - t1.mid))
        put(s, group(w, h, g), x=x0, top=y + k * pitch, fx="fly_r" if k % 2 else "fly_l", step=k, dur=12)
    return s, None


def pic(p: dict) -> tuple[Slide, Live]:
    """종이 화면 위의 사진(테두리 카드, 천천히 확대). label 이름표, cap 아래 큰 글, tags 는 cues 때 하나씩. photo2를 주면 위아래 두 장.
    ring="x,y,w,h" (사진 칸의 %)는 cap 첫 줄과 함께 나오는 빨간 동그라미."""
    base = board(p)
    x0, y0, x1, y1 = zone()
    two = bool(p.get("photo2") or p.get("clip2"))
    cap = split(p, "cap")
    s = Slide(None, size=(W, H))
    live = Live(base)
    n = 2 if two else 1
    caph = 0 if not cap else 104 * len(cap) + 12
    ph = min(int((y1 - y0 - caph - (n - 1) * 26) / n), 640 if not two else 380)
    top = y0 + max(0, (y1 - y0 - caph - n * ph - (n - 1) * 26) // 2)
    d = ImageDraw.Draw(live.base)
    labs = split(p, "label")
    boxes = []
    for k in range(n):
        y = top + k * (ph + 26)
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rectangle((x0 + 8, y + 12, x1 + 8, y + ph + 12), fill=(0, 0, 0, 120))
        live.base.paste(sh.filter(ImageFilter.GaussianBlur(11)), (0, 0), sh.filter(ImageFilter.GaussianBlur(11)))
        d.rectangle((x0 - 7, y - 7, x1 + 6, y + ph + 6), fill="black")
        live.tiles.append(tile(p, (x0, y, x1 - x0, ph), "photo2" if k else "photo", out=bool(k)))
        boxes.append((y, ph))
        if k < len(labs) and labs[k]:
            put(s, tag(labs[k], 36), x=x0 + 16, top=y + 16, fx="cut")
    if p.get("ring"):
        rx, ry, rw, rh = _nums(";".join([p["ring"]]).replace("%", ""), 100, 100)
        rx, rw, ry, rh = (x1 - x0) * rx / 100, (x1 - x0) * rw / 100, ph * ry / 100, ph * rh / 100

        def ell(d, k_, o):
            d.ellipse((o, o, o + rw * k_, o + rh * k_), outline=(*color("red"), 255), width=round(11 * k_))
        put(s, draw.add_shadow(draw.shape(round(rw), round(rh), ell), 3, 4, 4, 150), x=x0 + rx, top=top + ry, fx="zoom", step=0 if cap else None, dur=8)
    y = top + n * ph + (n - 1) * 26 + 34
    for k, c in enumerate(cap):
        put(s, rich(c, "title", 80, "ink", max_w=860), cx=540, mid=y + 40, fx="compress", step=k)
        y += 104
    tg = split(p, "tags")
    for k, q in enumerate(tg):
        st = sticker(q, 82)
        yy, hh = boxes[min(k, n - 1)]
        put(s, st, right=spec()["safe_right"] - 10, cy=yy + hh - st.h / 2 - 22, fx="zoom", step=len(cap) + k, dur=9,
            out_step=len(cap) + k + 1 if not two and k + 1 < len(tg) else None)
    return s, live


def big(p: dict) -> tuple[Slide, None]:
    """큰 숫자 하나. label=작은 말 value=1.89배 sub=설명 icon= . 순서: label(처음부터) → value → sub."""
    s = Slide(board(p), gap=12)
    _, y0, _, y1 = zone(bool(p.get("note")))
    parts = []                                          # (그림, 효과, 단계, 아래 여백)
    if p.get("icon"):
        parts.append((icon(p["icon"], 210, p["_dir"]), "zoom", None, 46))
    if p.get("label"):
        parts.append((rich_rows(p["label"], "label", 66, "ink", max_w=840, gap=16), "compress", None, 56))
    parts.append((figure(p.get("value", ""), 270, p.get("fill", "red"), 820), "zoom", 0, 60))
    if p.get("sub"):
        parts.append((rich_rows(p["sub"], "title", 74, "ink", max_w=840, gap=20), "compress", 1, 0))
    y = y0 + (y1 - y0 - sum(q[0].h + q[3] for q in parts) + parts[-1][3]) / 2
    for q, fx, step, gap in parts:
        put(s, q, cx=530, top=y, fx=fx, step=step)
        y += q.h + gap
    foot_note(s, p)
    return s, None


def say(p: dict) -> tuple[Slide, None]:
    """큰 글 몇 줄. lines="줄1|*강조* 줄2|…" 한 줄에 cues 하나. icon= 을 주면 위에 큰 아이콘(처음부터)."""
    s = Slide(board(p), gap=12)
    x0, y0, _, y1 = zone(bool(p.get("note")))
    rows = split(p, "lines")
    px = min([104] + [draw.fit_px(r.replace("*", ""), "title", 104, 840) for r in rows])
    pics = [rich(r, "title", px, "ink") for r in rows]
    ic = icon(p["icon"], 230, p["_dir"]) if p.get("icon") else None
    gap = 48
    tot = sum(t.h for t in pics) + gap * max(0, len(pics) - 1) + (ic.h + 60 if ic else 0)
    y = y0 + (y1 - y0 - tot) / 2
    if ic:
        put(s, ic, cx=530, top=y, fx="zoom")
        y += ic.h + 60
    for k, t in enumerate(pics):
        put(s, t, cx=530, top=y, fx="compress", step=k)
        y += t.h + gap
    foot_note(s, p)
    return s, None


def ask(p: dict) -> tuple[Slide, None]:
    """마지막 질문. q="2억 4천,/여러분이라면?" a="산다" b="안 산다" → 댓글 유도. 순서: 질문(처음부터) → A·B → 댓글 줄."""
    s = Slide(board(p), gap=12)
    x0, y0, _, y1 = zone()
    t = rich_rows(p.get("q", ""), "title", 104, "ink", max_w=860, gap=24)
    put(s, t, cx=530, top=y0 + 30, fx="compress")
    y = y0 + 30 + t.h + 70
    if p.get("a"):
        w, h = 398, 236
        for k, (key, cx, c) in enumerate((("a", x0 + w / 2, "navy"), ("b", spec()["safe_right"] + 24 - w / 2, "red"))):
            q = rich_rows(p.get(key, ""), "title", 74, "white", max_w=w - 50, gap=14)
            m = text("AB"[k], "number", 56, c)
            g = [(box(w, h, c, line=8, radius=24), 0, 40), (q, (w - q.w) / 2, 40 + h * 0.54 - q.h / 2),
                 (disc(92, "white", line=8, edge="black"), w / 2 - 46, 0), (m, w / 2 - m.w / 2, 46 - m.h / 2)]
            put(s, draw.add_shadow(group(w, h + 40, g)), cx=cx, top=y - 20, fx="zoom", step=0, delay=k * 5, dur=10)
        y += h + 84
    c = text(p.get("cta", "댓글로 남겨 주세요"), "title", 70, "ink", max_w=760)
    ic = icon("speech", 110)
    w = c.w + ic.w + 26
    put(s, group(w, 120, [(ic, 0, 60 - ic.h / 2), (c, ic.w + 26, 60 - c.mid)]), cx=530, top=y, fx="zoom", step=1 if p.get("a") else 0)
    return s, None


REGISTRY = {"hook": hook, "full": full, "rank": rank, "same": same, "vs": vs, "score": score, "check": check, "screen": screen, "road": road,
            "cards": cards, "pic": pic, "big": big, "say": say, "ask": ask}
PHOTO_KEYS = ("photo", "photo2", "clip", "clip2")


def build(kind: str, p: dict) -> tuple[Slide, Live | None]:
    if kind not in REGISTRY:
        raise ValueError(f"세로 화면 '{kind}' 은 없습니다. 쓸 수 있는 이름: {', '.join(REGISTRY)}")
    return REGISTRY[kind](p)
