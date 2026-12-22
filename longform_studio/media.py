"""ffmpeg 호출, 원본 정보, 긴 무음 줄이기."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

from .brand import brand


def need(tool: str = "ffmpeg") -> None:
    if not shutil.which(tool):
        raise SystemExit(f"{tool} 이(가) 없습니다. Windows: winget install Gyan.FFmpeg / Mac: brew install ffmpeg")


def run(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg 실패: {' '.join(args[:6])} …\n{r.stderr[-2500:]}")
    return r


def ffmpeg_major() -> int:
    """ffmpeg 주 버전(개발 빌드처럼 숫자가 없으면 최신으로 간주)."""
    out = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout
    m = re.search(r"ffmpeg version n?(\d+)\.", out)
    return int(m.group(1)) if m else 99


def probe(path: Path) -> dict:
    need("ffprobe")
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
             "-of", "json", str(path)])
    j = json.loads(r.stdout)
    v = [s for s in j.get("streams", []) if s.get("codec_type") == "video" and s.get("width")]
    a = [s for s in j.get("streams", []) if s.get("codec_type") == "audio"]
    return {"duration": float(j["format"]["duration"]), "has_video": bool(v), "has_audio": bool(a),
            "width": v[0]["width"] if v else None, "height": v[0]["height"] if v else None}


HOP = 0.01      # 소리 크기를 재는 간격(초)


def levels(path: Path) -> np.ndarray:
    """10ms마다의 소리 크기(dB). 낮은 웅웅거림은 뺀다."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-af", "highpass=f=90", "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                       capture_output=True)
    x = np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768
    k = int(16000 * HOP)
    x = x[: len(x) // k * k].reshape(-1, k)
    return 10 * np.log10((x ** 2).mean(1) + 1e-10)


def threshold(db: np.ndarray) -> float:
    """쉼 판단 기준: 이 녹음의 잡음 바닥과 목소리 크기 사이. 마이크·방 소음이 달라도 맞는다."""
    t = brand()["trim"]
    if t.get("mode", "auto") != "auto" or len(db) < 100:
        return float(t["noise_db"])
    noise, voice = np.percentile(db, 4), np.percentile(db, 88)
    if voice - noise < 14:                         # 배경음악·큰 소음이 깔려 있으면 자르지 않는다
        return -99.0
    return float(min(max(noise + 9, voice - 34), voice - 12))


def silences(path: Path) -> list[tuple[float, float]]:
    """긴 쉼 [(시작, 끝)]. 숨소리·입소리처럼 짧게 튀는 소리(60ms 미만)는 쉼으로 본다."""
    db = levels(path)
    loud = db > threshold(db)
    edge = np.flatnonzero(np.diff(np.r_[0, loud.astype(np.int8), 0]))
    voiced = [(a, b) for a, b in zip(edge[::2], edge[1::2]) if b - a >= 6]
    out, cur = [], 0
    for a, b in voiced + [(len(db), len(db))]:
        if (a - cur) * HOP >= brand()["trim"]["min_silence"]:
            out.append((round(float(cur * HOP), 3), round(float(a * HOP), 3)))
        cur = b
    return out


def keep_ranges(duration: float, sil: list[tuple[float, float]], drop: list[tuple[float, float]] = ()) -> list[tuple[float, float]]:
    """남길 구간. 말끝 뒤 keep_after, 다음 말 앞 keep_before 만 남기고, drop(지울 구간)은 통째로 뺀다. 경계는 프레임에 맞춘다."""
    t, fps = brand()["trim"], brand()["canvas"]["fps"]
    holes = []
    for s, e in sil:
        a, b = (s + t["keep_after"] if s > 0.02 else s), (e - t["keep_before"] if e < duration - 0.02 else e)
        if e - s >= t["min_silence"] and b - a > 0.05:
            holes.append((a, b))
    holes += [(max(0.0, a), min(duration, b)) for a, b in drop]
    keep, cur, end = [], 0, int(duration * fps)
    for a, b in sorted(holes):
        fa, fb = round(a * fps), min(end, round(b * fps))
        if fa > cur:
            keep.append((cur, fa))
        cur = max(cur, fb)
    if end > cur:
        keep.append((cur, end))
    return [(round(a / fps, 4), round(b / fps, 4)) for a, b in keep if b - a >= 2]


def map_time(t: float, keep: list[tuple[float, float]]) -> float:
    """원본 시각 → 줄인 뒤 시각."""
    acc = 0.0
    for a, b in keep:
        if t < a:
            return acc
        if t <= b:
            return acc + (t - a)
        acc += b - a
    return acc


def unmap_time(t: float, keep: list[tuple[float, float]]) -> float:
    """줄인 뒤 시각 → 원본 시각."""
    for a, b in keep:
        if t <= b - a:
            return a + t
        t -= b - a
    return keep[-1][1] if keep else 0.0


def within(ranges: list[tuple[int, int]]) -> str:
    """프레임 번호 n이 구간들 중 하나에 들면 1이 되는 ffmpeg 식.
    새 ffmpeg(8 이후 확인)는 100개 넘게 한 줄로 더한 식을 거부하므로, 반씩 괄호로 묶어 깊이를 줄인다."""
    if len(ranges) == 1:
        return "between(n,{},{})".format(*ranges[0])
    h = len(ranges) // 2
    return f"({within(ranges[:h])}+{within(ranges[h:])})"


def trim(src: Path, out: Path, keep: list[tuple[float, float]], has_video: bool) -> None:
    """keep 구간만 이어 붙인다. 소리는 이음새마다 5ms로 겹쳐 틱 소리를 막고, 화면은 프레임 단위로 고른다."""
    fps, sr = brand()["canvas"]["fps"], 48000
    wav = out.with_suffix(".cut.wav")
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vn", "-f", "s16le", "-ac", "2", "-ar", str(sr), "-"], capture_output=True)
    x = np.frombuffer(r.stdout, np.int16).reshape(-1, 2)
    k = int(0.005 * sr)
    ramp = np.linspace(0, 1, k)[:, None]
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(sr)
        for a, b in keep:
            i, n = round(a * sr), round(b * sr) - round(a * sr)
            y = np.zeros((n, 2), np.float32)
            part = x[i:i + n]
            y[:len(part)] = part
            if n > 2 * k:
                y[:k] *= ramp
                y[-k:] *= ramp[::-1]
            w.writeframes(y.astype("<i2").tobytes())
    try:
        if has_video:
            script = out.with_suffix(".filter.txt")
            pick = within([(round(a * fps), round(b * fps) - 1) for a, b in keep])
            script.write_text(f"[0:v]fps={fps},select='{pick}',setpts=N/{fps}/TB[v]", encoding="utf-8")
            # 7.0부터 -filter_complex_script 는 폐지 예정 → 파일에서 읽는 -/filter_complex 사용
            opt = ["-/filter_complex", str(script)] if ffmpeg_major() >= 7 else ["-filter_complex_script", str(script)]
            run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-i", str(wav), *opt, "-map", "[v]", "-map", "1:a", "-r", str(fps), "-c:v", "libx264",
                 "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "224k", str(out)])
            script.unlink(missing_ok=True)
        else:
            run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-c:a", "aac", "-b:a", "224k", str(out)])
    finally:
        wav.unlink(missing_ok=True)
