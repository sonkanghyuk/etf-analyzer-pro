"""소리: 목소리 다듬기(-14 LUFS), 인트로 벨·로고 스팅·효과음 합성, 완성본 시간축에 맞춘 믹스.

레퍼런스는 본문에 배경음악과 효과음이 없고, 인트로 벨과 로고 스팅에만 소리가 있다. 그래서 효과음(sfx)은 기본 꺼짐이다.
assets/sfx/ 에 chime.wav, sting.wav, pop.wav, tick.wav, swish.wav, whoosh.wav 를 넣으면 합성음 대신 그것을 쓴다.
"""
from __future__ import annotations

import functools
import re
import subprocess
import wave
from pathlib import Path

import numpy as np

from . import media
from .brand import PKG, brand

SR = 48000


# ───────────────────────── 합성음 ─────────────────────────
def _env(n: int, attack: float, decay: float) -> np.ndarray:
    t = np.arange(n) / SR
    return np.minimum(1, t / max(attack, 1e-4)) * np.exp(-t / decay)


def bell(freq: float, sec: float, decay: float = 0.35) -> np.ndarray:
    """맑은 벨: 정수배가 아닌 배음을 빠르게 줄인다."""
    n = int(sec * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for k, a, d in ((1.0, 1.0, 1.0), (2.0, 0.42, 0.7), (3.01, 0.22, 0.45), (4.2, 0.12, 0.3), (5.43, 0.07, 0.2)):
        out += a * np.sin(2 * np.pi * freq * k * t) * _env(n, 0.002, decay * d)
    return out


def noise_sweep(sec: float, f0: float, f1: float, seed: int = 1) -> np.ndarray:
    """바람 소리: 중심 주파수가 움직이는 대역 잡음."""
    n = int(sec * SR)
    x = np.random.default_rng(seed).normal(0, 1, n)
    out, lo, bp = np.zeros(n), 0.0, 0.0
    f = 2 * np.sin(np.pi * np.geomspace(f0, f1, n) / SR)
    for i in range(n):                         # 상태변수 필터
        hp = x[i] - lo - 0.55 * bp
        bp += f[i] * hp
        lo += f[i] * bp
        out[i] = bp
    return out / (np.abs(out).max() + 1e-9)


def _place(parts: list[tuple[float, np.ndarray]], sec: float) -> np.ndarray:
    out = np.zeros(int(sec * SR))
    for t, x in parts:
        i = int(t * SR)
        x = x[: max(0, len(out) - i)]
        out[i:i + len(x)] += x
    return out


def _norm(x: np.ndarray, peak: float) -> np.ndarray:
    k = min(len(x), int(0.01 * SR))
    x = x.copy()
    x[-k:] *= np.linspace(1, 0, k)
    return x * peak / (np.abs(x).max() + 1e-9)


def chime() -> np.ndarray:
    """인트로 벨: 짧은 세 음(라-도#-미, 직접 만든 음형)."""
    return _norm(_place([(0.0, bell(880.0, 1.2, 0.28)), (0.11, 0.9 * bell(1108.7, 1.1, 0.3)), (0.22, bell(1318.5, 1.3, 0.42))], 1.5), 0.42)


def sting() -> np.ndarray:
    """로고 등장 3초: 바람(0.35~1.25) → 쿵(1.27, 로고가 자리 잡는 순간) → 화음 여운."""
    n = int(0.9 * SR)
    wind = noise_sweep(0.9, 260, 3400) * np.linspace(0, 1, n) ** 2
    t = np.arange(int(0.9 * SR)) / SR
    thump = np.sin(2 * np.pi * (52 * t + 60 * 0.05 * (1 - np.exp(-t / 0.05)))) * np.exp(-t / 0.22)
    chord = sum(a * bell(f, 1.7, 0.55) for f, a in ((440.0, 0.5), (554.4, 0.45), (659.3, 0.45), (880.0, 0.3)))
    return _norm(_place([(0.36, 0.35 * wind), (1.27, 0.95 * thump), (1.27, 0.3 * chord)], 3.0), 0.55)


def _fx_pop() -> np.ndarray:
    t = np.arange(int(0.12 * SR)) / SR
    return _norm(np.sin(2 * np.pi * (420 * t + 260 * 0.03 * (1 - np.exp(-t / 0.03)))) * _env(len(t), 0.002, 0.03), 0.8)


def _fx_tick() -> np.ndarray:
    return _norm(bell(1900, 0.09, 0.018), 0.6)


def _fx_swish() -> np.ndarray:
    n = int(0.3 * SR)
    return _norm(noise_sweep(0.3, 900, 4200, 3) * np.sin(np.linspace(0, np.pi, n)) ** 2, 0.55)


def _fx_whoosh() -> np.ndarray:
    n = int(0.5 * SR)
    return _norm(noise_sweep(0.5, 300, 2400, 4) * np.sin(np.linspace(0, np.pi, n)) ** 2, 0.75)


MAKE = {"chime": chime, "sting": sting, "pop": _fx_pop, "tick": _fx_tick, "swish": _fx_swish, "whoosh": _fx_whoosh}


def fx_sound(fx: str) -> str:
    """등장 효과 → 효과음 이름."""
    return "whoosh" if fx.startswith("fly") else "pop" if fx in ("zoom", "float", "wheel") else "tick" if fx == "compress" else "swish"


@functools.lru_cache(maxsize=None)
def get(name: str) -> np.ndarray:
    """(표본 수, 2) 실수 배열."""
    for ext in ("wav", "mp3", "m4a"):
        p = PKG / "assets" / "sfx" / f"{name}.{ext}"
        if p.exists():
            return decode(p)
    return np.repeat(MAKE[name]()[:, None], 2, 1)


def decode(path: Path, start: float = 0, sec: float | None = None) -> np.ndarray:
    a = ["ffmpeg", "-v", "error", *(["-ss", f"{start:.3f}"] if start else []), "-i", str(path), *(["-t", f"{sec:.3f}"] if sec else []),
         "-vn", "-f", "s16le", "-ac", "2", "-ar", str(SR), "-"]
    r = subprocess.run(a, capture_output=True)
    return np.frombuffer(r.stdout, np.int16).reshape(-1, 2).astype(np.float32) / 32768


# ───────────────────────── 목소리 ─────────────────────────
def loudness(path: Path, pre: str = "") -> tuple[float, float]:
    """(통합 라우드니스 LUFS, 크기 변화폭 LRA)."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-vn", "-af", (pre + "," if pre else "") + "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    i, l = re.findall(r"I:\s+(-?[\d.]+|-inf) LUFS", r), re.findall(r"LRA:\s+(-?[\d.]+) LU", r)
    v = float(i[-1]) if i and i[-1] != "-inf" else -70.0
    return v, float(l[-1]) if l else 0.0


def voice_filter(src: Path) -> str:
    """낮은 웅웅거림 제거 → 크기 고르게 → 목표 라우드니스 → 피크 제한. 두 번 재서 목표에 맞춘다."""
    a = brand()["audio"]
    pre = "highpass=f=70" + (",acompressor=threshold=-22dB:ratio=2.6:attack=6:release=140:knee=4" if a.get("compress") else "")
    lim = "alimiter=limit=0.84:attack=4:release=70:level=disabled"
    i, _ = loudness(src, pre)
    if i <= -60:                      # 소리가 사실상 없는 원본
        return pre
    gain = a["target_lufs"] - i
    i2, _ = loudness(src, f"{pre},volume={gain:.2f}dB,{lim}")
    gain += min(3.0, max(-3.0, a["target_lufs"] - i2))
    return f"{pre},volume={gain:.2f}dB,{lim}"


def mix(ctx: dict, tl, events: list[tuple[float, str]], out: Path) -> Path:
    """완성본 길이에 맞춘 스테레오 wav. 끼워 넣은 장면 동안 목소리는 멈춘다."""
    total = round(tl.total / tl.fps * SR)
    raw = out.with_suffix(".raw")
    buf = np.memmap(raw, np.float32, "w+", shape=(max(1, total), 2))
    if ctx["info"]["has_audio"]:
        vw = out.with_name("voice.wav")
        media.run(["ffmpeg", "-y", "-v", "error", "-i", str(ctx["src"]), "-vn", "-af", voice_filter(ctx["src"]) + ",aresample=48000",
                   "-ac", "2", "-c:a", "pcm_s16le", str(vw)])
        with wave.open(str(vw)) as w:
            voice = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2)
        fade = np.linspace(0, 1, int(0.008 * SR), dtype=np.float32)[:, None]
        run: list[list[int]] = []                      # 끊김 없이 이어지는 목소리 구간 (원본, 완성본, 길이)
        for s in tl.segs:
            if s.insert:
                continue
            a, o, n = (round(v / tl.fps * SR) for v in (s.src0, s.out0, s.n))
            if run and run[-1][0] + run[-1][2] == a and run[-1][1] + run[-1][2] == o:
                run[-1][2] += n
            else:
                run.append([a, o, n])
        for a, o, n in run:
            x = voice[a:a + n].astype(np.float32) / 32768
            x = x[: max(0, total - o)]
            if len(x) > 2 * len(fade) and len(run) > 1:
                x[:len(fade)] *= fade
                x[-len(fade):] *= fade[::-1]
            buf[o:o + len(x)] += x
        del voice
        vw.unlink(missing_ok=True)

    def put(t: float, x: np.ndarray, gain: float = 1.0) -> None:
        i = max(0, round(t * SR))
        x = x[: max(0, total - i)]
        buf[i:i + len(x)] += x * gain

    db = brand()["audio"]["sfx_db"]
    for s in tl.segs:
        p, t = s.scene["params"], s.out0 / tl.fps
        if p.get("clip") and p.get("sound", "1" if s.insert else "0") != "0":       # 끼운 영상(로고 등)의 원래 소리
            put(t, decode(ctx["ep"] / p["clip"], s.shot[2] / 30 if s.shot else 0, s.n / tl.fps), float(p.get("vol", 0.8)))
        elif s.insert and s.scene["kind"] == "notice" and p.get("mute") != "1":
            put(t + brand()["audio"]["chime_at"], get("chime"))
        elif s.insert and s.scene["kind"] == "sting" and p.get("mute") != "1":
            put(t, get("sting"))
    last = -9.0
    for t, fx in sorted(events):
        if t - last >= 0.12:                       # 겹쳐 울리지 않게
            put(t, get(fx_sound(fx)), 10 ** (db / 20))
            last = t
    buf.flush()
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        for i in range(0, total, SR * 20):
            w.writeframes((np.clip(buf[i:i + SR * 20], -0.98, 0.98) * 32767).astype("<i2").tobytes())
    del buf
    try:
        raw.unlink(missing_ok=True)
    except PermissionError:                        # 윈도우에서 파일이 잠깐 잡혀 있으면 두고, 다음 렌더 때 덮어쓴다
        pass
    return out
