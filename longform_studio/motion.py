"""등장 모션 엔진 — 레퍼런스의 파워포인트 '나타내기' 효과를 프레임 단위로 재현한다(바이블 §8).

한 장면 = Slide(배경 + 장면 시작 때 나오는 pre + 차례로 나오는 steps). 각 요소는 Layer(투명 그림 + 위치 + 효과).
효과 이름과 실측값(30fps, 0.5초 = 15프레임):
  bars      실선 무늬   가로줄이 무작위 순서로 드러남, 일정 속도             차트·표·캡처 이미지
  compress  압축        폭이 (자기 폭 + 화면 폭 30%)에서 줄어들며 진해짐, 끝이 느림   숫자·라벨·빨간 원
  wipe_r/l/u/d 닦아내기  진행 방향으로 드러남, 경계 12% 부드러움                 선(→)·막대(↑)·표 줄(↓)
  fly_l/r/u/d  날아오기  화면 밖에서 일정 속도로 들어옴                        아이콘·이슈 상자
  peek_l/r/u/d 살며시   제자리 틀 안에서 밀려 나옴                          아이콘 뒤에서 나오는 막대·배너
  float     떠오르기    아래에서 올라오며 진해짐, 끝이 느림                   원판
  zoom      확대        중심에서 0→100%, 일정 속도                         실사 위 글자·팝업 캡처
  split     나누기      양쪽 끝에서 가운데로 드러남                         강조 사각형
  wheel     시계        12시부터 돌아가며 드러남                            링 게이지
  slide     이동 경로   시작점에서 제자리로 이동                            슬라이더 점
  fade / cut
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from PIL import Image

W, H = 1920, 1080
DUR = {"bars": 12, "compress": 15, "wipe_r": 15, "wipe_l": 15, "wipe_u": 10, "wipe_d": 14, "fly_l": 15, "fly_r": 15,
       "fly_u": 15, "fly_d": 15, "peek_l": 15, "peek_r": 15, "peek_u": 12, "peek_d": 12, "float": 15, "zoom": 15,
       "split": 15, "wheel": 15, "slide": 24, "fade": 8, "cut": 1}
SOFT = 0.12     # 닦아내기 경계 폭(진행 방향 길이 대비)


@dataclass
class Layer:
    img: Image.Image
    x: int
    y: int
    fx: str = "compress"
    dur: int = 15
    delay: int = 0
    front: bool = False        # 움직이는 요소보다 항상 위에(막대를 가리는 아이콘 등)
    out_step: int | None = None  # 이 단계가 시작되면 사라짐
    args: dict = field(default_factory=dict)


class Slide:
    def __init__(self, base: Image.Image | None, gap: int = 10, lead: int | None = None, size: tuple[int, int] | None = None):
        self.base = base                      # RGB 배경. None = 실사 위에 얹는 투명 화면
        self.size = size or (base.size if base is not None else (W, H))      # 세로(1080x1920) 화면에서도 같은 모션을 쓴다
        self.pre: list[Layer] = []
        self.steps: list[list[Layer]] = []
        self.gap = gap
        self.lead = lead

    def add(self, img, x, y, fx="compress", step: int | None = None, dur: int | None = None, delay=0, front=False,
            out_step=None, **args) -> Layer:
        L = Layer(img, int(round(x)), int(round(y)), fx, dur or DUR[fx], int(delay), front, out_step, args)
        if step is None:
            self.pre.append(L)
        else:
            while len(self.steps) <= step:
                self.steps.append([])
            self.steps[step].append(L)
        return L

    def starts(self, cues: list[int], n: int) -> list[int]:
        """단계별 시작 프레임. cues는 뒤쪽 단계부터 배정하고, 남는 앞 단계는 장면 시작부터 gap 간격으로 잇는다."""
        k = len(self.steps)
        c = [min(max(int(v), 0), max(0, n - 1)) for v in sorted(cues)][:k]
        auto = k - len(c)
        lead = self.lead if self.lead is not None else \
            (max((L.delay + round(L.dur * 0.7) for L in self.pre), default=0) or 4)
        room = (c[0] if c else n) - lead - 4
        gap = self.gap if auto <= 1 else max(1, min(self.gap, room // auto if room > 0 else 1))
        return [min(lead + i * gap, max(0, n - 1)) for i in range(auto)] + c


def _alpha(img: Image.Image, mask) -> Image.Image:
    """알파에 mask(0~1 숫자 또는 (h,w) 배열)를 곱한다."""
    out = img.copy()
    a = out.getchannel("A")
    if np.isscalar(mask):
        a = a.point(lambda v, m=float(mask): int(v * m))
    else:
        a = Image.fromarray((np.asarray(a, np.float32) * mask).astype(np.uint8))
    out.putalpha(a)
    return out


def _ramp(n: int, t: float) -> np.ndarray:
    """길이 n 축을 t(0~1)만큼 닦아낸 마스크. 경계는 SOFT 비율로 부드럽다."""
    s = max(2.0, n * SOFT)
    return np.clip((t * (n + s) - np.arange(n)) / s, 0, 1)


def apply(L: Layer, t: float, size: tuple[int, int] = (W, H)) -> tuple[Image.Image, int, int]:
    """진행도 t(0~1]에서의 (그림, x, y). size = 화면 크기."""
    img, x, y, fx = L.img, L.x, L.y, L.fx
    SW, SH = size
    if t >= 1 or fx == "cut":
        return img, x, y
    w, h = img.size
    slow = (1 - t) ** 2                       # 끝이 느려지는 감속
    if fx == "fade":
        return _alpha(img, t), x, y
    if fx == "compress":
        w2 = max(1, round(w + 0.3 * SW * slow))
        return _alpha(img.resize((w2, h), Image.BILINEAR), 1 - slow), x - (w2 - w) // 2, y
    if fx == "float":
        return _alpha(img, 1 - slow), x, round(y + 0.1 * SH * slow)
    if fx == "zoom":
        w2, h2 = max(1, round(w * t)), max(1, round(h * t))
        return _alpha(img.resize((w2, h2), Image.BILINEAR), min(1.0, t * 1.2)), x + (w - w2) // 2, y + (h - h2) // 2
    if fx == "bars":
        band = 4
        k = (h + band - 1) // band
        order = np.random.default_rng(w * 7 + h).permutation(k)
        rows = np.repeat(order < t * k, band)[:h]
        return _alpha(img, rows[:, None].astype(np.float32)), x, y
    if fx.startswith("wipe_"):
        d = fx[-1]
        if d in "rl":
            m = _ramp(w, t)
            return _alpha(img, (m if d == "r" else m[::-1])[None, :]), x, y
        m = _ramp(h, t)
        return _alpha(img, (m if d == "d" else m[::-1])[:, None]), x, y
    if fx == "split":
        m = _ramp(w // 2 + 1, t)
        return _alpha(img, np.maximum(np.r_[m, np.zeros(w - len(m))], np.r_[np.zeros(w - len(m)), m[::-1]])[None, :]), x, y
    if fx.startswith("fly_"):
        dx, dy = {"l": (-(x + w), 0), "r": (SW - x, 0), "u": (0, -(y + h)), "d": (0, SH - y)}[fx[-1]]
        return img, round(x + dx * (1 - t)), round(y + dy * (1 - t))
    if fx.startswith("peek_"):
        d, k = fx[-1], 1 - t
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        off = {"l": (-round(w * k), 0), "r": (round(w * k), 0), "u": (0, -round(h * k)), "d": (0, round(h * k))}[d]
        out.paste(img, off)
        return out, x, y
    if fx == "slide":
        x0, y0 = L.args.get("frm", (x, y))
        a = min(1.0, L.args.get("grow", 0) and t * L.dur / L.args["grow"] or 1.0)
        k = max(0.0, (t * L.dur - L.args.get("grow", 0)) / max(1, L.dur - L.args.get("grow", 0)))
        im = _alpha(img, a) if a < 1 else img
        return im, round(x0 + (x - x0) * k), round(y0 + (y - y0) * k)
    if fx == "wheel":
        yy, xx = np.mgrid[0:h, 0:w]
        ang = np.degrees(np.arctan2(xx - w / 2, h / 2 - yy)) % 360
        if L.args.get("ccw"):
            ang = (360 - ang) % 360
        return _alpha(img, (ang <= L.args.get("extent", 360) * t).astype(np.float32)), x, y
    raise KeyError(f"모르는 효과 {fx}")


def blit(dst: Image.Image, img: Image.Image, x: int, y: int) -> None:
    """화면 밖으로 나가는 부분을 잘라 붙인다."""
    x0, y0, x1, y1 = max(0, x), max(0, y), min(dst.width, x + img.width), min(dst.height, y + img.height)
    if x1 <= x0 or y1 <= y0:
        return
    part = img if (x1 - x0, y1 - y0) == img.size else img.crop((x0 - x, y0 - y, x1 - x, y1 - y))
    if dst.mode == "RGB":
        dst.paste(part, (x0, y0), part)
    else:
        dst.alpha_composite(part, (x0, y0))


OUT_FRAMES = 14     # 사라질 때 서서히 흐려지는 길이


def play(slide: Slide, n: int, starts: list[int]):
    """0..n-1 프레임을 (화면, 반복 수)로 차례로 낸다. 마지막 정지 구간도 한 번에 낸다."""
    ev = [[L.delay, L] for L in slide.pre]
    ev += [[starts[i] + L.delay, L] for i, st in enumerate(slide.steps) for L in st]
    order = {id(L): k for k, (_, L) in enumerate(ev)}
    outs = {}
    for _, L in ev:
        if L.out_step is not None and L.out_step < len(starts):
            outs[id(L)] = starts[L.out_step]
    base = slide.base if slide.base is not None else Image.new("RGBA", slide.size, (0, 0, 0, 0))
    pending = sorted(ev, key=lambda e: (e[0], order[id(e[1])]))
    active: list = []
    settled: list[Layer] = []
    baked: list[Layer] = []           # done 에 이미 그려 넣은 것
    done = base.copy()
    f = 0
    while f < n:
        while pending and pending[0][0] <= f:
            active.append(pending.pop(0))
        for e in list(active):
            if (f - e[0] + 1) >= e[1].dur:
                active.remove(e)
                settled.append(e[1])
                if not e[1].front and id(e[1]) not in outs:
                    baked.append(e[1])
                    if any(order[id(q)] > order[id(e[1])] for q in baked):      # 아래에 깔릴 것이 늦게 끝났다 → 순서대로 다시 쌓는다
                        done = base.copy()
                        for q in sorted(baked, key=lambda v: order[id(v)]):
                            blit(done, q.img, q.x, q.y)
                    else:
                        blit(done, e[1].img, e[1].x, e[1].y)
        special = [L for L in settled if L.front or id(L) in outs]
        fading = [L for L in special if id(L) in outs and outs[id(L)] <= f < outs[id(L)] + OUT_FRAMES]
        im = done
        if active or special:
            im = done.copy()
            for s, L in sorted(active, key=lambda e: order[id(e[1])]):
                blit(im, *apply(L, (f - s + 1) / L.dur, slide.size))
            for L in sorted(special, key=lambda q: order[id(q)]):
                if id(L) in outs and f >= outs[id(L)]:
                    k = 1 - (f - outs[id(L)] + 1) / OUT_FRAMES
                    if k > 0:
                        blit(im, _alpha(L.img, k), L.x, L.y)
                else:
                    blit(im, L.img, L.x, L.y)
        if active or fading:
            yield im, 1
            f += 1
            continue
        nxt = [e[0] for e in pending] + [v for v in outs.values() if v > f] + [n]
        hold = max(1, min(nxt) - f)
        yield im, min(hold, n - f)
        f += hold


def events(slide: Slide, starts: list[int]) -> list[tuple[int, str]]:
    """효과음용: (프레임, 효과 이름). 한 단계에서 가장 눈에 띄는 효과 하나만."""
    rank = ["fly_l", "fly_r", "fly_u", "fly_d", "zoom", "wheel", "slide", "bars", "split", "wipe_u", "wipe_r", "peek_l",
            "compress", "float", "wipe_d"]
    out = []
    for s, layers in [(0, slide.pre)] + list(zip(starts, slide.steps)):
        fx = [L for L in layers if L.fx in rank]
        if fx:
            L = min(fx, key=lambda q: rank.index(q.fx))
            out.append((s + L.delay, L.fx))
    return out
