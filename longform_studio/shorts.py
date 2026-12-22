"""긴 녹화 하나에서 세로 쇼츠 여러 편을 한 번에 만든다(1080×1920, 수페TV 스타일).

계획서 shorts.md 하나에 여러 편을 적는다. 시각은 모두 '원본 시각'이다 — 어느 말을 쓰는지 say 에 적으면
쉼 줄이기·1.1배속·자막·화면 시각을 알아서 맞춘다.

    ---
    sources:
      main: {srt: 자막.srt, audio: 원본.m4a}                 # audio가 없으면 소리 없이 자막 시각으로 만든다
      reel1: {srt: reel1.srt, audio: reel1.mp4, speed: 1}   # 이미 빠르게 한 소리는 speed: 1
                                                            # skip: 616.7-617.8 → 지울 군말("음…"), pins: 572.0 라이다가 | … → 소리로 확인한 낱말 시작
    fix: ["홍치 => 훙치"]                                    # 받아쓰기 고치기(모든 편)
    ---
    # 1억 더 냈는데 | 배터리·모터가 똑같다                      ← 제목 두 줄(검정 | 빨강)
    file: 01_배터리모터
    say: 187.9-195.5, 207.3-236.5!, reel1@0-2.3              ← 쓸 말(순서를 바꿔도 된다). 가까운 쉼에서 자르고, 끝에 ! 를 붙이면 정확히 그 시각에 자른다
    title: 업로드 제목   /  desc: 설명  /  tags: #GV90  /  pin: 고정 댓글
    ::: hook at=187.9 photo=a.jpg top="…" main="…"
    ::: rank at=207.3 data="…" cues=209.8,217.7
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import numpy as np
import yaml
from PIL import Image, ImageDraw

from . import align, media, motion, sound, subtitles, transcript, vertical
from .brand import brand, color, font, font_path
from .compose import TAGS, TO709
from .plan import parse_time

FPS = 30
META = {"file", "say", "title", "desc", "tags", "pin", "fix", "tail"}


# ───────────────────────── 계획서 ─────────────────────────
@dataclass
class Short:
    no: int
    title: tuple[str, str]
    line: int
    meta: dict = field(default_factory=dict)
    scenes: list[dict] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.meta.get("file") or f"{self.no:02d}_" + re.sub(r"[^\w가-힣]+", "", self.title[1] or self.title[0])[:20]


class Exact(float):
    """'205.98!' — 가까운 쉼으로 옮기지 말고 여기서 정확히 자른다."""


def _time(s: str) -> float:
    s = s.strip()
    return Exact(parse_time(s[:-1])) if s.endswith("!") else parse_time(s)


def _when(s: str) -> tuple[str, float]:
    """'reel1@2.33' 또는 '03:07.9' → (소리 이름, 초)."""
    src, at, t = s.strip().rpartition("@")
    return (src if at else "main"), _time(t)


def _says(s: str) -> list[tuple[str, float, float]]:
    out = []
    for q in (v.strip() for v in s.split(",")):
        if q:
            src, a = _when(q.split("-")[0])
            out.append((src, a, _time(q.split("-")[1])))
    return out


def load(path: Path) -> tuple[dict, list[Short]]:
    text = path.read_text(encoding="utf-8")
    meta = {}
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if m:
        meta = yaml.safe_load(m.group(1)) or {}
        text = "\n" * m.group(0).count("\n") + text[m.end():]
    text = re.sub(r"<!--.*?-->", lambda q: "\n" * q.group(0).count("\n"), text, flags=re.S)
    out: list[Short] = []
    rows = text.split("\n")
    i = 0
    while i < len(rows):
        no, ln = i + 1, rows[i].strip()
        while ln.endswith("\\") and i + 1 < len(rows):            # 긴 줄은 \ 로 이어 쓴다
            i += 1
            ln = ln[:-1].rstrip() + " " + rows[i].strip()
        i += 1
        if ln.startswith("# "):
            a, _, b = ln[2:].partition("|")
            out.append(Short(len(out) + 1, (a.strip(), b.strip()), no))
        elif ln.startswith(":::"):
            if not out:
                raise ValueError(f"{path.name} {no}행: 장면 앞에 '# 제목 | 제목' 이 필요합니다")
            toks = shlex.split(ln[3:])
            kind, p = toks[0], {}
            if kind not in vertical.REGISTRY:
                raise ValueError(f"{path.name} {no}행: 세로 화면 '{kind}' 은 없습니다({', '.join(vertical.REGISTRY)})")
            for t in toks[1:]:
                k, eq, v = t.partition("=")
                if not eq:
                    raise ValueError(f"{path.name} {no}행: '{t}' 는 key=value 형식이어야 합니다")
                p[k] = v
            if "at" not in p:
                raise ValueError(f"{path.name} {no}행: at= 시각이 필요합니다")
            out[-1].scenes.append({"kind": kind, "at": _when(p.pop("at")), "line": no,
                                   "cues": [_when(c) for c in p.pop("cues", "").split(",") if c.strip()], "params": p})
        elif ln and out:
            k, sep, v = ln.partition(":")
            if not sep or k.strip() not in META:
                raise ValueError(f"{path.name} {no}행: 알 수 없는 줄 '{ln[:30]}'")
            k = k.strip()
            if k == "say":
                out[-1].meta["say"] = out[-1].meta.get("say", []) + _says(v)
            elif k in ("fix", "desc") and k in out[-1].meta:
                out[-1].meta[k] += "\n" + v.strip()
            else:
                out[-1].meta[k] = v.strip()
    for s in out:
        if not s.meta.get("say"):
            raise ValueError(f"{path.name} {s.line}행: '{s.title[1]}' 편에 say: 가 없습니다")
        if not s.scenes:
            raise ValueError(f"{path.name} {s.line}행: '{s.title[1]}' 편에 장면이 없습니다")
    return meta, out


def fix_words(words: list[dict], pairs: list[tuple[list[str], list[str]]]) -> list[dict]:
    """받아쓰기 고치기. 여러 낱말에 걸친 것('2억 3천 9백 50만원' → '2억 3,950만원')도 시간을 나눠 바꾼다. 붙은 조사·문장부호는 지킨다."""
    for old, new in pairs:
        i, out = 0, []
        while i < len(words):
            seg = words[i:i + len(old)]
            tail = ""
            ok = len(seg) == len(old) and all(w["w"] == o for w, o in zip(seg[:-1], old[:-1]))
            if ok:
                ok = seg[-1]["w"].startswith(old[-1])
                tail = seg[-1]["w"][len(old[-1]):]
                ok = ok and not re.match(r"[A-Za-z0-9]", tail)
            if not ok:
                out.append(words[i])
                i += 1
                continue
            s, e = seg[0]["s"], seg[-1]["e"]
            toks = [*new[:-1], new[-1] + tail] if new else []
            tot, t = sum(map(len, toks)) or 1, s
            for q in toks:
                d = (e - s) * len(q) / tot
                out.append({"s": round(t, 3), "e": round(t + d, 3), "w": q})
                t += d
            i += len(old)
        words = out
    return words


def pairs(rows) -> list[tuple[list[str], list[str]]]:
    out = []
    for r in rows or []:
        a, sep, b = r.partition("=>")
        if sep:
            out.append((a.split(), b.split()))
    return out


# ───────────────────────── 소리와 시간축 ─────────────────────────
class Source:
    """원본 하나: 낱말 시각 + (있으면) 소리."""

    def __init__(self, folder: Path, name: str, cfg: dict):
        self.name, self.cfg, self.folder = name, cfg, folder
        self.speed = float(cfg.get("speed", brand()["shorts"]["speed"]))
        w = folder / (cfg.get("words") or cfg["srt"])
        self.known = w.suffix == ".json"                                  # 낱말마다 잰 시각이 있으면 맞출 필요가 없다
        self.raw = json.loads(w.read_text(encoding="utf-8")) if self.known else transcript.from_subtitle_file(w)
        a = folder / cfg["audio"] if cfg.get("audio") else None
        self.audio = a if a and a.exists() else None
        self.skip = [(parse_time(x), parse_time(y)) for x, y in (q.split("-") for q in str(cfg.get("skip", "")).split(",") if q.strip())]
        self.pins = [(parse_time(t), w) for t, w in (q.split() for q in str(cfg.get("pins", "")).split("|") if q.strip())]

    @cached_property
    def db(self) -> np.ndarray:
        """10ms마다의 소리 크기. 지울 군말(skip)은 조용한 것으로 친다. 긴 원본을 편마다 다시 풀지 않게 저장해 둔다."""
        st = self.audio.stat()
        c = self.folder / "out" / f".levels_{self.name}_{st.st_size}_{st.st_mtime_ns}.npy"
        if c.exists():
            db = np.load(c)
        else:
            db = media.levels(self.audio)
            c.parent.mkdir(exist_ok=True)
            tmp = c.with_name(f"{c.stem}_{os.getpid()}.npy")
            np.save(tmp, db)
            os.replace(tmp, c)
        db = db.copy()
        for a, b in self.skip:
            db[int(a / media.HOP):int(b / media.HOP)] = -100.0
        return db

    @cached_property
    def words(self) -> list[dict]:
        """낱말 시각. 소리가 있으면 자막 시각을 실제 말에 맞춘다."""
        if self.known or not self.audio:
            return self.raw
        return align.align(self.raw, self.db, media.threshold(self.db), [(align.find(self.raw, w, t), t) for t, w in self.pins])

    def heard(self, t: float) -> float:
        """계획서에 적은 자막 시각 → 그 낱말이 실제로 들리는 시각."""
        if self.words is self.raw:
            return t
        s = np.array([w["s"] for w in self.raw])
        i = int(np.argmin(abs(s - t)))
        if abs(s[i] - t) <= 0.12:                 # 낱말의 시작을 적은 것
            return self.words[i]["s"]
        i = max(0, int(np.searchsorted(s, t)) - 1)
        a, b = self.raw[i], self.words[i]
        return b["s"] + min(max((t - a["s"]) / max(a["e"] - a["s"], 0.01), 0.0), 1.0) * (b["e"] - b["s"])

    def quiet_near(self, t: float, reach: float = 0.2) -> float:
        """t 가까이에서 가장 조용한 순간. 자막 시각이 조금 틀려도 말이 잘리지 않게 한다."""
        h = media.HOP
        db = self.db
        if t < reach:                       # 원본의 맨 처음: 첫마디를 깎지 않는다
            return 0.0
        if t > len(db) * h - reach:         # 원본의 맨 끝
            return len(db) * h
        lo, hi = max(0, int((t - reach) / h)), min(len(db), int((t + reach) / h) + 1)
        if hi - lo < 6:
            return t
        k = np.convolve(db[lo:hi], np.ones(5) / 5, "same")
        cost = k + 7 * np.abs((np.arange(lo, hi) * h - t) / reach)
        return float((lo + int(np.argmin(cost[2:-2])) + 2) * h)


@dataclass
class Piece:
    src: str
    a: float
    b: float
    keep: list[tuple[float, float]]        # a 기준 남길 구간
    out0: float = 0.0
    dur: float = 0.0                       # 완성본에서의 길이
    pcm: np.ndarray | None = None
    plan: tuple[float, float] | None = None        # 계획서에 적은 시작·끝(실제로 자른 a·b 는 가까운 쉼으로 조금 옮겨진다)
    heard: Callable[[float], float] = float        # 자막 시각 → 실제로 들리는 시각
    rough: list[float] = field(default_factory=list)       # 말하는 중간에서 잘린 자리

    def __post_init__(self):
        self.plan = self.plan or (self.a, self.b)

    def out(self, t: float) -> float:
        raw = sum(y - x for x, y in self.keep) or 1e-6
        return self.out0 + media.map_time(min(max(t, self.a), self.b) - self.a, self.keep) * self.dur / raw


def _tempo(x: np.ndarray, speed: float) -> np.ndarray:
    if abs(speed - 1) < 1e-3:
        return x
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(sound.SR), "-ac", "2", "-i", "-", "-af", f"atempo={speed}", "-f", "f32le", "-"],
                       input=x.astype("<f4").tobytes(), capture_output=True)
    if r.returncode:
        raise RuntimeError("속도 바꾸기 실패: " + r.stderr.decode("utf-8", "replace")[-400:])
    return np.frombuffer(r.stdout, "<f4").reshape(-1, 2)


def _in_speech(loud: np.ndarray, t: float, room: float = 0.06) -> bool:
    """t 의 앞뒤로 room 초 넘게 소리가 이어지는가 = 말하는 중간인가."""
    i, n = int(t / media.HOP), int(room / media.HOP)
    return n <= i < len(loud) - n and bool(loud[i - n:i + n + 1].all())


def _gaps(words: list[dict], a: float, b: float) -> list[tuple[float, float]]:
    """소리가 없을 때: 자막 사이 빈칸을 쉼으로 본다."""
    out, cur = [], a
    for w in words:
        if w["s"] - cur > 0:
            out.append((round(cur - a, 3), round(w["s"] - a, 3)))
        cur = max(cur, w["e"])
    if b - cur > 0:
        out.append((round(cur - a, 3), round(b - a, 3)))
    return out


def _follows(p: Piece, src: str, a: float) -> bool:
    """바로 뒤로 이어지는 말인가(나눠 적었지만 원본에서는 붙어 있다)."""
    return p.src == src and abs(a - p.b) < 0.15


def pieces(sources: dict[str, Source], say: list[tuple[str, float, float]], voice: bool = True) -> list[Piece]:
    out, t, hush = [], 0.0, 0.0                 # hush = 앞 조각의 끝에 남은 조용한 시간
    T = brand()["trim"]
    mn, rest = T["min_silence"], T["keep_after"] + T["keep_before"]
    for name, a, b in say:
        if name not in sources:
            raise ValueError(f"say 에 적은 '{name}' 이 sources 에 없습니다")
        S = sources[name]
        if S.audio and voice:
            a2, b2 = (float(v) if isinstance(v, Exact) else S.quiet_near(v) for v in (a, b))
            db = S.db[int(a2 / media.HOP):int(b2 / media.HOP)]
            loud = db > media.threshold(S.db)
            edge = np.flatnonzero(np.diff(np.r_[0, loud.astype(np.int8), 0]))
            voiced = [(x, y) for x, y in zip(edge[::2], edge[1::2]) if y - x >= 6]
            sil, cur = [], 0
            for x, y in voiced + [(len(db), len(db))]:
                if (x - cur) * media.HOP >= mn:
                    sil.append((cur * media.HOP, x * media.HOP))
                cur = y
            keep = media.keep_ranges(b2 - a2, sil)
            raw = sum(y - x for x, y in keep)
            head, end = (media.map_time(v * media.HOP, keep) for v in (voiced[0][0], voiced[-1][1])) if voiced else (raw, 0.0)
            if out and not _follows(out[-1], name, a2):                # 다른 대목을 붙인 자리도 문장 사이만큼은 쉰다
                t += max(0.0, rest - hush - head) / S.speed
            hush = raw - end
            pcm = sound.decode(S.audio, a2, b2 - a2)
            n = int(0.005 * sound.SR)
            ramp = np.linspace(0, 1, n, dtype=np.float32)[:, None]
            part = []
            for x, y in keep:
                q = pcm[round(x * sound.SR):round(y * sound.SR)].copy()
                if len(q) > 2 * n:
                    q[:n] *= ramp
                    q[-n:] *= ramp[::-1]
                part.append(q)
            if isinstance(b, Exact) and part and len(part[-1]) > 4 * n:       # 말을 끊은 자리는 0.03초에 걸쳐 줄인다
                m = min(int(0.03 * sound.SR), len(part[-1]))
                part[-1][-m:] *= np.linspace(1, 0, m, dtype=np.float32)[:, None]
            x = _tempo(np.concatenate(part), S.speed)
            alls = S.db > media.threshold(S.db)
            p = Piece(name, a2, b2, keep, t, len(x) / sound.SR, x, (a, b), S.heard,
                      [c for v, c in ((a, a2), (b, b2)) if not isinstance(v, Exact) and _in_speech(alls, c)])
        else:
            ws = [w for w in S.words if a - 0.02 <= (w["s"] + w["e"]) / 2 <= b + 0.02]
            keep = media.keep_ranges(b - a, _gaps(ws, a, b))
            p = Piece(name, a, b, keep, t, sum(y - x for x, y in keep) / S.speed, plan=(a, b), heard=S.heard)
        out.append(p)
        t += p.dur
    return out


def out_sentences(sources: dict[str, Source], ps: list[Piece], fixes) -> list[dict]:
    """쓴 말만 완성본 시각으로 옮겨 문장으로 묶는다. 잘라 붙인 자리를 넘어가는 문장(자막)은 만들지 않는다.
    고치기(fix)에서 '|낱말' 이라고 쓰면 그 낱말부터 새 자막이 된다."""
    out = []
    for k, p in enumerate(ps):
        ws = [w for w in sources[p.src].words if p.a - 0.02 <= (w["s"] + w["e"]) / 2 <= p.b + 0.02]
        words = []
        for w in fix_words(ws, fixes):
            s, e = p.out(w["s"]), p.out(w["e"])
            words.append({"s": round(s, 3), "e": round(max(e, s + 0.04), 3), "w": w["w"].lstrip("|"), "new": w["w"].startswith("|")})
        joined = k + 1 < len(ps) and _follows(p, ps[k + 1].src, ps[k + 1].a)      # 이어지는 말이면 끊지 않는다
        out.append((words, joined))
    res, cur = [], []

    def close() -> None:
        nonlocal cur
        res.extend(transcript.sentences(cur) if cur else [])
        cur = []
    for words, joined in out:
        for w in words:
            if w["new"]:
                close()
            cur.append(w)
        if not joined:
            close()
    return res


def locate(ps: list[Piece], when: tuple[str, float], where: str, lo: float = 0.0, hi: float = 1e9) -> float:
    """원본 시각 → 완성본 시각. 같은 시각이 두 조각에 걸치면(한 조각의 끝 = 다른 조각의 시작) lo~hi 안에 드는 쪽, 그다음 조각의 시작 쪽을 고른다."""
    src, t = when
    c = [(p.out0 if abs(t - p.plan[0]) < 0.03 else p.out(p.heard(t)), p.plan[0] - t, t - p.plan[1])
         for p in ps if p.src == src and p.plan[0] - 0.3 <= t <= p.plan[1] + 0.3]
    if not c:
        raise ValueError(f"{where}: {src}@{t:.1f}초는 이 편에서 쓰는 말(say) 밖입니다")
    return min(c, key=lambda q: (not lo - 0.05 <= q[0] <= hi + 0.05, max(q[1], q[2], 0) > 0.05, abs(q[1]) > 0.05, q[0]))[0]


# ───────────────────────── 한 편 ─────────────────────────
@dataclass
class Job:
    short: Short
    folder: Path
    logo: str | None
    ps: list[Piece]
    cues: list[dict]
    scenes: list[dict]          # f0(시작 프레임), n, cues(프레임) 가 붙은 장면
    total: int
    voiced: bool
    unused: list[str] = field(default_factory=list)      # 이 편에 적었지만 맞는 말이 없던 고치기


def make_job(folder: Path, meta: dict, sources: dict[str, Source], s: Short) -> Job:
    S = brand()["shorts"]
    voiced = all(sources[n].audio for n, *_ in s.meta["say"] if n in sources)
    ps = pieces(sources, s.meta["say"], voiced)
    own = pairs(str(s.meta.get("fix", "")).split("\n"))
    fixes = own + pairs(meta.get("fix"))
    said = [w for p in ps for w in sources[p.src].words if p.a - 0.02 <= (w["s"] + w["e"]) / 2 <= p.b + 0.02]
    unused = [" ".join(q[0]) for q in own if fix_words(said, [q]) == said]
    cues = subtitles.make_cues(out_sentences(sources, ps, fixes), rules=S["subtitle_rules"])
    speech = ps[-1].out0 + ps[-1].dur
    total = round((speech + float(s.meta.get("tail", S["tail"]))) * FPS)
    for c in cues:                              # 자막은 시작 시각이 지난 첫 프레임에 나온다. 화면과 같은 프레임에서 바뀌게 맞춘다
        c["s"], c["e"] = (max(0.0, round((round(c[k] * FPS) - 0.4) / FPS, 3)) for k in "se")
    if cues:
        cues[0]["s"] = 0.0
        cues[-1]["e"] = round(total / FPS, 3)
    at = []
    for q in s.scenes:
        t = locate(ps, q["at"], f"{q['line']}행 {q['kind']} at", at[-1] if at else 0.0)
        near = min((c["s"] for c in cues), key=lambda v: abs(v - t), default=t)
        at.append(near if abs(near - t) <= 0.35 else t)
    if at != sorted(at):
        raise ValueError(f"{s.line}행 '{s.title[1]}': 장면 순서가 말 순서(say)와 다릅니다 → {[round(v, 1) for v in at]}")
    at[0] = 0.0
    out = []
    for k, q in enumerate(s.scenes):
        f0 = round(at[k] * FPS)
        f1 = round(at[k + 1] * FPS) if k + 1 < len(at) else total
        if f1 - f0 < 12:
            raise ValueError(f"{q['line']}행 {q['kind']}: 장면이 {(f1 - f0) / FPS:.1f}초뿐입니다")
        cs = [round(locate(ps, c, f"{q['line']}행 {q['kind']} cues", f0 / FPS, f1 / FPS) * FPS) - f0 - 2 for c in q["cues"]]      # 말보다 살짝 먼저
        if cs != sorted(cs) or any(c > f1 - f0 - 8 or c < -12 for c in cs):
            raise ValueError(f"{q['line']}행 {q['kind']}: cues가 장면(0~{(f1 - f0) / FPS:.1f}초) 밖이거나 순서가 다릅니다 → {[round(c / FPS, 1) for c in cs]}")
        out.append({**q, "f0": f0, "n": f1 - f0, "frames": [max(0, c) for c in cs]})
    return Job(s, folder, meta.get("logo"), ps, cues, out, total, voiced, unused)


def params(job: Job, sc: dict) -> dict:
    return {**sc["params"], "_dir": str(job.folder), "_title": job.short.title, "_logo": job.logo}


def scene_frames(job: Job, sc: dict):
    """장면의 프레임을 (화면, 반복 수)로 낸다."""
    slide, live = vertical.build(sc["kind"], params(job, sc))
    st = slide.starts(sc["frames"], sc["n"])
    if live is None:
        yield from motion.play(slide, sc["n"], st)
        return
    f = 0
    try:
        for ov, k in motion.play(slide, sc["n"], st):
            for _ in range(k):
                im = live.frame(f, sc["n"])
                im.paste(ov, (0, 0), ov)
                yield im, 1
                f += 1
    finally:
        live.close()


def changes(job: Job) -> list[float]:
    """화면에 새것이 나타나는 시각들."""
    out = []
    for sc in job.scenes:
        slide, _ = vertical.build(sc["kind"], params(job, sc))
        out += [sc["f0"] / FPS] + [(sc["f0"] + v) / FPS for v in slide.starts(sc["frames"], sc["n"])]
        if _:
            _.close()
    return sorted(set(round(v, 2) for v in out)) + [job.total / FPS]


def check(job: Job) -> list[dict]:
    S, out = brand()["shorts"], []
    sec = job.total / FPS
    mm = lambda t: f"{int(t // 60)}:{t % 60:04.1f}"
    if sec < S["min_seconds"]:
        out.append({"level": "error", "at": "-", "msg": f"길이 {sec:.1f}초 < {S['min_seconds']}초"})
    elif sec < S["aim_seconds"]:
        out.append({"level": "info", "at": "-", "msg": f"길이 {sec:.1f}초(목표 {S['aim_seconds']}초)"})
    out += [{"level": "warn", "at": "-", "msg": f"고치기(fix) '{u}' 와 맞는 말이 없음"} for u in job.unused]
    for k, p in enumerate(job.ps):
        for c in p.rough:                                          # 바로 이어지는 조각끼리는 붙여도 말이 끊기지 않는다
            near = [q for q in (job.ps[k - 1] if k and c == p.a else None, job.ps[k + 1] if c == p.b and k + 1 < len(job.ps) else None) if q]
            if not any(q.src == p.src and abs((q.b if c == p.a else q.a) - c) < 0.05 for q in near):
                out.append({"level": "warn", "at": mm(p.out(c)), "msg": f"말하는 중간에서 잘림({p.src} {c:.2f}초)"})
    r = S["subtitle_rules"]
    for c in job.cues:
        if len(c["text"]) > r["max_chars"]:
            out.append({"level": "error", "at": mm(c["s"]), "msg": f"자막 {len(c['text'])}자: {c['text']}"})
    ev = changes(job)
    for a, b in zip(ev, ev[1:]):
        if b - a > S["max_static_s"]:
            sc = next(q for q in reversed(job.scenes) if q["f0"] / FPS <= a + 0.02)
            if sc["kind"] not in ("hook", "full", "pic"):          # 사진·영상은 계속 움직인다
                out.append({"level": "warn", "at": mm(a), "msg": f"{sc['kind']} 화면이 {b - a:.1f}초 동안 그대로({sc['line']}행)"})
    for sc in job.scenes:
        p = sc["params"]
        first = (sc["frames"] or [0])[0] / FPS
        if first > S["max_empty_s"] and sc["kind"] not in ("hook", "full", "pic", "ask", "big"):
            out.append({"level": "warn", "at": mm(sc["f0"] / FPS), "msg": f"{sc['kind']} 화면에 {first:.1f}초 동안 내용이 없음({sc['line']}행)"})
        for n in ("", "2"):
            if p.get("clip" + n):                                  # 영상이 장면보다 짧으면 끝에서 화면이 멈춘다
                left = media.probe(job.folder / p["clip" + n])["duration"] - float(p.get("from" + n, 0)) - sc["n"] / FPS
                if left < 0:
                    out.append({"level": "warn", "at": mm(sc["f0"] / FPS), "msg": f"영상이 {-left:.1f}초 모자라 마지막 화면이 멈춤({sc['line']}행)"})
        if any(p.get(k) for k in vertical.PHOTO_KEYS) and not p.get("credit") and "직접 촬영" not in p.get("label", ""):
            out.append({"level": "error", "at": mm(sc["f0"] / FPS), "msg": f"사진에 출처(credit=)가 없음({sc['line']}행)"})
    return out


# ───────────────────────── 만들기 ─────────────────────────
def voice_wav(job: Job, out: Path) -> Path:
    n = round(job.total / FPS * sound.SR)
    x = np.zeros((n, 2), np.float32)
    for p in job.ps:
        i = round(p.out0 * sound.SR)
        q = p.pcm[: max(0, n - i)]
        x[i:i + len(q)] = q
    raw = out.with_suffix(".raw.wav")
    import wave
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(sound.SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    media.run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-af", sound.voice_filter(raw) + ",aresample=48000", "-c:a", "pcm_s16le", str(out)])
    raw.unlink(missing_ok=True)
    return out


def render(job: Job, out_dir: Path, preview: bool = False) -> Path:
    S = brand()["shorts"]
    work = out_dir / f"work_{job.short.no:02d}"
    (work / "fonts").mkdir(parents=True, exist_ok=True)
    shutil.copy(font_path("subtitle"), work / "fonts" / font_path("subtitle").name)
    total = job.total / FPS
    subtitles.write_ass(job.cues, work / "subs.ass", total, spec=S)
    subtitles.write_srt(job.cues, out_dir / f"{job.short.name}.srt")
    if job.voiced:
        voice_wav(job, work / "voice.wav")
        snd = ["-i", "voice.wav"]
    else:
        snd = ["-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    final = (out_dir / f"{job.short.name}{'' if job.voiced else '_소리없음'}{'_preview' if preview else ''}.mp4").resolve()      # 소리 없는 것을 잘못 올리지 않게
    vf = f"{TO709},format=yuv420p,subtitles=subs.ass:fontsdir=fonts" + (",scale=540:960" if preview else "") + ",format=yuv420p[v]"
    args = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{vertical.W}x{vertical.H}", "-r", str(FPS), "-i", "-", *snd,
            "-filter_complex", "[0:v]" + vf, "-map", "[v]", "-map", "1:a", "-frames:v", str(job.total), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(FPS),
            *TAGS, "-preset", "ultrafast" if preview else "veryfast", "-crf", "28" if preview else "17", "-c:a", "aac", "-b:a", "224k", "-t", f"{total:.3f}",
            "-movflags", "+faststart", str(final)]
    with open(work / "ffmpeg.log", "wb") as log:
        p = subprocess.Popen(args, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log)
        try:
            for sc in job.scenes:
                for im, k in scene_frames(job, sc):
                    b = im.convert("RGB").tobytes() if im.mode != "RGB" else im.tobytes()
                    for _ in range(k):
                        p.stdin.write(b)
            p.stdin.close()
        except BrokenPipeError:
            pass
        p.wait()
    if p.returncode:
        raise RuntimeError(f"{job.short.name}: ffmpeg 실패\n" + (work / "ffmpeg.log").read_text(errors="replace")[-1500:])
    shutil.rmtree(work, ignore_errors=True)
    return final


def check_file(path: Path, job: Job, preview: bool = False) -> list[dict]:
    r = media.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(path)])
    j = json.loads(r.stdout)
    v, d = j["streams"][0], float(j["format"]["duration"])
    out = []
    if not preview and (v["width"], v["height"], v["r_frame_rate"]) != (1080, 1920, "30/1"):
        out.append({"level": "error", "at": "-", "msg": f"출력 규격 {v['width']}x{v['height']} {v['r_frame_rate']}"})
    if abs(d - job.total / FPS) > 0.2:
        out.append({"level": "error", "at": "-", "msg": f"길이 {d:.1f}초(계획 {job.total / FPS:.1f}초)"})
    if job.voiced:
        i, lra = sound.loudness(path)
        out.append({"level": "info" if abs(i + 14) <= 1.5 else "warn", "at": "-", "msg": f"소리 크기 {i:.1f} LUFS(기준 -14), 변화폭 {lra:.1f}"})
    return out


# ───────────────────────── 미리 보기 ─────────────────────────
def with_subtitle(im: Image.Image, txt: str) -> Image.Image:
    """정지 화면 확인용 자막(완성본은 libass가 그린다)."""
    S = brand()["shorts"]
    L, F = S["subtitle_bar"], S["subtitle"]
    im = im.convert("RGBA")
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    d.rounded_rectangle((L["x0"], L["y0"], L["x1"], L["y1"]), L["radius"], fill=(0, 0, 0, round(255 * L["opacity"])))
    d.text(((L["x0"] + L["x1"]) / 2, (L["y0"] + L["y1"]) / 2), txt, font=font("subtitle", F["px"]), fill="white", anchor="mm",
           stroke_width=F["outline"], stroke_fill="black")
    im.alpha_composite(ov)
    return im.convert("RGB")


def stills(job: Job) -> list[tuple[str, Image.Image]]:
    """장면마다 다 나온 화면 한 장(자막 포함)."""
    out = []
    for sc in job.scenes:
        slide, live = vertical.build(sc["kind"], params(job, sc))
        im = None
        for im, _ in motion.play(slide, max(sc["n"], 600), slide.starts(sc["frames"], sc["n"])):
            pass
        if live is not None:
            bg = live.frame(0, 2)
            bg.paste(im, (0, 0), im)
            live.close()
            im = bg
        t = (sc["f0"] + sc["n"] - 2) / FPS
        cue = next((c["text"] for c in job.cues if c["s"] <= t < c["e"]), "")
        out.append((f"{job.short.no}-{len(out) + 1} {sc['kind']} {sc['f0'] / FPS:.1f}s ({sc['line']}행)", with_subtitle(im, cue)))
    return out


def sheet(pics: list[tuple[str, Image.Image]], out: Path, cols: int = 6, w: int = 360) -> Path:
    h = w * 16 // 9
    im = Image.new("RGB", (cols * (w + 8), ((len(pics) + cols - 1) // cols) * (h + 8)), "#202020")
    d = ImageDraw.Draw(im)
    f = font("bold", 17)
    for i, (t, q) in enumerate(pics):
        x, y = i % cols * (w + 8), i // cols * (h + 8)
        im.paste(q.resize((w, h), Image.LANCZOS), (x, y))
        d.rectangle((x, y, x + f.getlength(t) + 10, y + 23), fill=color("#FFE600"))
        d.text((x + 5, y + 2), t, fill="black", font=f)
    im.save(out, quality=88)
    return out


def contact(path: Path, out: Path, every: float = 2.0, cols: int = 10, w: int = 240) -> Path:
    h = w * 16 // 9
    n = int(media.probe(path)["duration"] / every) + 1
    media.run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-vf", f"fps=1/{every}:start_time=0:round=down,scale={w}:{h},tile={cols}x{(n + cols - 1) // cols}:padding=6",
               "-frames:v", "1", "-q:v", "3", str(out)])
    return out


def upload_text(jobs: list[Job]) -> str:
    """유튜브에 올릴 때 그대로 붙여 넣을 글(편마다 제목·표지 문구·설명·해시태그·고정 댓글)."""
    out = []
    for j in jobs:
        m = j.short.meta
        out.append(f"■ {j.short.no}. {j.short.name}.mp4 ({j.total / FPS:.0f}초)\n\n[제목]\n{m.get('title', ' '.join(j.short.title))}\n\n"
                   f"[표지 문구]\n{' / '.join(v for v in j.short.title if v)}\n\n[설명]\n{m.get('desc', '')}\n사진: {credits(j)}\n{m.get('tags', '')}\n\n"
                   f"[고정 댓글]\n{m.get('pin', '')}\n")
    return "\n".join(out)


def credits(job: Job) -> str:
    out = []
    for sc in job.scenes:
        for c in str(sc["params"].get("credit", "")).split(" / "):
            c = re.sub(r"^\(?출처:\s*|\)$", "", c.strip())
            if c and c not in out:
                out.append(c)
    return " / ".join(out) or "직접 촬영·직접 제작"


def _check(folder: str, no: int) -> tuple[str, list[dict], str]:
    """편 하나를 별도 프로세스에서 검사한다 → (요약, 고칠 것, 올릴 글)."""
    j = prepare(Path(folder), [no])[0]
    return (f"{no}. {j.short.title[0]} / {j.short.title[1]} — {j.total / FPS:.1f}초, 장면 {len(j.scenes)}, 자막 {len(j.cues)}, "
            f"{'목소리 있음' if j.voiced else '소리 없음(원본 소리 파일이 아직 없음)'}"), check(j), upload_text([j])


def _one(folder: str, no: int, preview: bool) -> tuple[int, str, list[dict]]:
    """편 하나를 별도 프로세스에서 만든다."""
    jobs = prepare(Path(folder), [no])
    j = jobs[0]
    out = Path(folder) / "out"
    f = render(j, out, preview)
    contact(f, out / f"contact_{no:02d}.jpg")
    return no, str(f), check_file(f, j, preview)


def prepare(folder: Path, only: list[int] | None = None) -> list[Job]:
    meta, shorts = load(folder / "shorts.md")
    sources = {n: Source(folder, n, c) for n, c in (meta.get("sources") or {}).items()}
    return [make_job(folder, meta, sources, s) for s in shorts if not only or s.no in only]


def main(a) -> None:
    folder = Path(a.folder)
    only = [int(v) for v in a.only.split(",")] if a.only else None
    nos = [q.no for q in load(folder / "shorts.md")[1] if not only or q.no in only]
    out = folder / "out"
    out.mkdir(exist_ok=True)
    with ProcessPoolExecutor(min(len(nos), a.jobs or os.cpu_count() or 2)) as ex:
        found = list(ex.map(_check, [str(folder)] * len(nos), nos))
    for name, iss, _ in found:
        print(name)
        for i in iss:
            print(f"   [{i['level']}] {i['at']} {i['msg']}")
    bad = sum(i["level"] == "error" for _, iss, _ in found for i in iss)
    (out / "upload.txt").write_text("\n".join(t for *_, t in found), encoding="utf-8")
    if a.check:
        return
    if a.still:
        for j in prepare(folder, only):
            print("   화면:", sheet(stills(j), out / f"still_{j.short.no:02d}.jpg"))
        return
    with ProcessPoolExecutor(a.jobs or 2) as ex:
        for no, f, iss in ex.map(_one, [str(folder)] * len(nos), nos, [a.preview] * len(nos)):
            print(f"완료 {no}: {f}")
            for i in iss:
                print(f"   [{i['level']}] {i['msg']}")
    if bad:
        print(f"고칠 것 {bad}개가 남아 있습니다(위 error).")
