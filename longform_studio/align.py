"""자막 파일의 낱말 시각을 실제 목소리에 맞춘다(말소리 인식기 없이).

자막 시각은 한 줄 단위라, 그 안의 낱말 시각은 글자 수로 나눈 어림값이다(0.2~0.4초씩 어긋난다).
말하는 사람은 2초에 한 번쯤 쉬고, 쉼은 거의 낱말과 낱말 사이에 온다. 그래서 쉼마다 어느 낱말 사이인지 고르고
(자막 시각과 가깝고, 그사이 음절 수가 실제로 말한 시간과 맞는 쪽), 나머지 낱말은 음절 수에 맞춰 나눈다.
소리로 직접 확인한 낱말은 핀(pins)으로 고정한다.
"""
from __future__ import annotations

import re

import numpy as np

from .media import HOP

LETTER = dict.fromkeys("BCDEGLMNOPQRTUZ", 1) | dict.fromkeys("AFIJKSVXY", 2) | {"H": 3, "W": 3}      # 알파벳을 소리 낸 음절 수
SPOKEN = {"TOPS": 2, "web": 1, "km": 2, "kw": 4, "kW": 4, "kWh": 5, "%": 3, ".": 1}                # 한 낱말처럼 읽는 것
PAUSE = 0.12            # 이보다 길게 조용하면 쉼 후보(짧은 것은 ㅋ·ㅌ 같은 막힘소리)
FAR = 1.0               # 쉼은 자막 시각에서 이만큼 안에 있는 낱말 사이하고만 짝지을 수 있다


def _number(n: int) -> int:
    """숫자를 한국어로 읽을 때의 음절 수. 1200 → 천이백 → 3"""
    c = 0
    for k, d in enumerate(reversed(str(n))):
        c += (d != "0" and not (d == "1" and k % 4)) + (d != "0" and k % 4 > 0)
        c += k in (4, 8) and int(str(n)[:-k][-4:]) > 0
    return c or 1


def syllables(word: str) -> int:
    """말할 때 몇 음절인가. 'GV90이' → 지브이구십이 → 6"""
    n = 0
    for t in re.findall(r"TOPS|web|kWh|kW|kw|km|%|\d+|[A-Za-z]|[가-힣]|(?<=\d)\.(?=\d)", word.replace(",", "")):
        n += SPOKEN.get(t) or (_number(int(t)) if t.isdigit() else LETTER.get(t.upper(), 1))
    return max(1, n)


def _runs(loud: np.ndarray) -> list[tuple[float, float]]:
    """소리가 나는 구간들. 사이가 PAUSE 보다 짧으면 이어진 것으로 본다."""
    e = np.flatnonzero(np.diff(np.r_[0, loud.astype(np.int8), 0]))
    out: list[list[float]] = []
    for a, b in zip(e[::2] * HOP, e[1::2] * HOP):
        if out and a - out[-1][1] < PAUSE:
            out[-1][1] = b
        elif b - a >= 0.03:
            out.append([a, b])
    return [(float(a), float(b)) for a, b in out]


class _Part:
    """핀과 핀 사이 한 토막."""

    def __init__(self, words: list[dict], runs: list[tuple[float, float]], t0: float | None, t1: float | None):
        self.words, self.runs, self.pinned = words, runs, (t0 is not None, t1 is not None)
        self.S = np.r_[0, np.cumsum([syllables(w["w"]) for w in words])].astype(float)       # S[j] = j번째 낱말 앞까지의 음절 수
        self.B = np.array([words[0]["s"]] + [(a["e"] + b["s"]) / 2 for a, b in zip(words, words[1:])] + [words[-1]["e"]])
        self.V = np.r_[0, np.cumsum([b - a for a, b in runs])]                              # V[k] = k번째 쉼까지 말한 시간
        self.gaps = [(runs[0][0] - 1, runs[0][0])] + [(a[1], b[0]) for a, b in zip(runs, runs[1:])] + [(runs[-1][1], runs[-1][1] + 1)]

    def solve(self, rate_at) -> list[tuple[int, int]]:
        """쉼 k ↔ 낱말 사이 j 짝짓기(앞에서부터 가장 싼 길)."""
        S, B, V, gaps, N, K = self.S, self.B, self.V, self.gaps, len(self.words), len(self.gaps)
        best: list[dict[int, tuple[float, int, int]]] = [{} for _ in range(K)]
        for k, (p, q) in enumerate(gaps):
            js = range(max(0, int(np.searchsorted(B, p - FAR))), min(N, int(np.searchsorted(B, q + FAR))) + 1)
            if k == 0 and self.pinned[0]:
                best[0][0] = (0.0, -1, -1)
                continue
            if k == K - 1 and self.pinned[1]:
                js = [N]
            for j in js:
                off = 0.0 if k == K - 1 and self.pinned[1] else max(p - B[j], B[j] - q, 0.0)
                c = (3.0 * k + 0.25 * S[j], -1, -1) if k < 3 and not self.pinned[0] else (np.inf, -1, -1)
                skipped = 0.0
                for k0 in range(k - 1, max(-1, k - 6), -1):
                    v, r = V[k] - V[k0], rate_at(gaps[k0][1])
                    for j0, (c0, *_) in best[k0].items():
                        if j0 > j:
                            continue
                        want = (S[j] - S[j0]) * r
                        # 같은 자리에 쉼이 둘이면 그사이 소리는 자막에 없는 군말
                        seg = 2.0 + 1.5 * v if j0 == j else min(((v - want) / (0.15 + 0.45 * want)) ** 2, 14.0)
                        if c0 + seg + skipped < c[0]:
                            c = (c0 + seg + skipped, k0, j0)
                    skipped += min(2.0 + 4 * (gaps[k0][1] - gaps[k0][0] - PAUSE), 4.0)
                if np.isfinite(c[0]):
                    best[k][j] = (c[0] + 0.5 * (off / 0.22) ** 2, c[1], c[2])
        k = max((q for q in range(K) if best[q]), default=-1)
        if k < 1 or (self.pinned[1] and k < K - 1):
            return [(0, 0), (K - 1, N)]
        j = min(best[k], key=lambda v: best[k][v][0] + 0.25 * (S[-1] - S[v]))
        out = []
        while k >= 0:
            out.append((k, j))
            _, k, j = best[k][j]
        return out[::-1]

    def times(self, path: list[tuple[int, int]]) -> list[dict]:
        """짝지은 쉼 사이의 '말한 시간'을 음절 수로 나눈다. 짝 없는 짧은 쉼은 낱말 안에 든다."""
        S, V, out = self.S, self.V, [dict(w) for w in self.words]
        for (k0, j0), (k1, j1) in zip(path, path[1:]):
            if j1 == j0:
                continue
            cuts = V[k0] + (S[j0:j1 + 1] - S[j0]) / (S[j1] - S[j0]) * (V[k1] - V[k0])

            def at(v: float, end: bool) -> float:
                k = next((k for k in range(k0, k1) if v < V[k + 1] + (1e-6 if end else -1e-6)), k1 - 1)
                return round(float(self.runs[k][0] + v - V[k]), 3)
            for i, j in enumerate(range(j0, j1)):
                out[j]["s"], out[j]["e"] = at(cuts[i], False), at(cuts[i + 1], True)
        return out


def find(words: list[dict], text: str, t: float, reach: float = 1.6) -> int:
    """t초 가까이에서 말한 낱말의 번호."""
    c = [i for i, w in enumerate(words) if w["w"].strip(".,?!") == text.strip(".,?!") and abs(w["s"] - t) <= reach]
    if not c:
        raise ValueError(f"핀 '{t} {text}': 자막의 그 시각 가까이에 '{text}' 이 없습니다")
    return min(c, key=lambda i: abs(words[i]["s"] - t))


def align(words: list[dict], db: np.ndarray, threshold: float, pins: list[tuple[int, float]] = ()) -> list[dict]:
    """낱말마다 s·e 를 목소리에 맞춘 새 목록. pins = [(낱말 번호, 실제 시작 초)]. 소리가 없으면 자막 시각 그대로 둔다."""
    runs = _runs(db > threshold + 3)
    if len(words) < 2 or not runs:
        return [dict(w) for w in words]
    ends = [(0, None), *sorted(pins), (len(words), None)]
    if ends[1][0] == 0:
        ends.pop(0)
    parts: list[tuple[_Part | None, list[dict]]] = []
    for (i0, t0), (i1, t1) in zip(ends, ends[1:]):
        lo, hi = -1e9 if t0 is None else t0, 1e9 if t1 is None else t1
        rr = [(max(a, lo), min(b, hi)) for a, b in runs if min(b, hi) - max(a, lo) >= 0.02]
        parts.append((_Part(words[i0:i1], rr, t0, t1) if rr and i1 > i0 else None, words[i0:i1]))
    live = [p for p, _ in parts if p]
    rate = sum(p.V[-1] for p in live) / sum(p.S[-1] for p in live)          # 음절 하나에 걸리는 시간
    # 말 빠르기는 대목마다 다르다. 한 번 맞춘 결과로 앞뒤 15초의 빠르기를 재서 다시 맞춘다
    T, C, n = [], [], np.zeros(2)
    for p in live:
        for k, j in p.solve(lambda t: rate):
            T.append(p.gaps[k][1]), C.append(n + (p.V[k], p.S[j]))
        n = n + (p.V[-1], p.S[-1])
    T, C = np.array(T), np.array(C)

    def local(t: float) -> float:
        d = C[min(len(T) - 1, int(np.searchsorted(T, t + 15)))] - C[int(np.searchsorted(T, t - 15))]
        return float(np.clip(d[0] / d[1], 0.7 * rate, 1.4 * rate)) if d[1] > 20 else rate
    out = []
    for p, ws in parts:
        out += p.times(p.solve(local)) if p else [dict(w) for w in ws]
    for a, b in zip(out, out[1:]):
        b["s"] = max(b["s"], a["s"] + 0.01)
        a["e"] = min(max(a["e"], a["s"] + 0.01), b["s"])
    return out
