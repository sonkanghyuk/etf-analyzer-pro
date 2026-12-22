"""장면 계획서 plan.md 읽기/뼈대 쓰기.

형식:
    ---
    source: trimmed.mp4          # 에피소드 폴더 기준 경로(또는 절대경로)
    title: 영상 제목
    color_convention: us
    logo: logo.png               # 선택. 없으면 longform_studio/assets/logo.png → 임시 텍스트 로고
    ---
    ## 챕터 이름                  # 설명란 타임스탬프가 된다
    ::: video at=00:00
    ::: vbar at=01:23.4 title="헤지펀드의 기술주 쏠림" data="통상 10년:27.0|2026년:40.0!" cues=01:25.0
    <!-- [01:22.0] 받아쓴 문장 (참고용 주석) -->

장면은 at 부터 다음 장면 at 까지 이어진다. cues = 빌드(항목 추가) 시각 목록.
notice·sting(또는 insert=초를 적은 장면)은 그 자리에 끼워 넣는 장면이라 목소리가 잠시 멈추고 영상이 그만큼 길어진다.
"""
from __future__ import annotations

import re
import shlex
from pathlib import Path

import yaml

from . import templates
from .brand import brand
from .transcript import mmss, sentences


def parse_time(s: str) -> float:
    s = str(s).strip()
    if re.fullmatch(r"[\d.]+", s):
        return float(s)
    parts = [float(x) for x in s.split(":")]
    t = 0.0
    for x in parts:
        t = t * 60 + x
    return t


def is_insert(scene: dict) -> bool:
    if "insert" in scene["params"]:
        return float(scene["params"]["insert"]) > 0
    return scene["kind"] not in templates.MEDIA_KINDS and templates.get(scene["kind"]).insert > 0


def snap(scenes: list[dict], cues: list[dict]) -> int:
    """장면 전환을 가장 가까운 자막 시작으로 옮긴다(레퍼런스는 전환의 90%가 자막 교체와 같은 프레임). 옮긴 수를 돌려준다."""
    r, n = brand()["snap"], 0
    if not r or not cues:
        return 0
    ts = [c["s"] for c in cues]
    for i, s in enumerate(scenes):
        if s["at"] <= 0.05 or s["params"].get("snap") == "0":
            continue
        t = min(ts, key=lambda v: abs(v - s["at"]))
        lo = max((q["at"] for q in scenes[:i] if not is_insert(q)), default=-1) + 0.5
        hi = min((q["at"] for q in scenes[i + 1:] if q["at"] - s["at"] > 0.2), default=1e9) - 0.5
        if abs(t - s["at"]) <= r and lo <= t <= hi and t != s["at"]:
            old = s["at"]
            for q in scenes:                     # 같은 시각에 붙어 있는 끼움 장면도 함께 옮긴다
                if abs(q["at"] - old) < 0.05:
                    q["at"] = t
            n += 1
    return n


def load(ep: Path) -> dict:
    text = (ep / "plan.md").read_text(encoding="utf-8")
    meta = {}
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if m:
        meta = yaml.safe_load(m.group(1)) or {}
        text = "\n" * m.group(0).count("\n") + text[m.end():]                          # 오류 메시지의 행 번호가 파일과 같도록 줄 수는 지킨다
    text = re.sub(r"<!--.*?-->", lambda q: "\n" * q.group(0).count("\n"), text, flags=re.S)
    scenes, chapter = [], None
    for ln_no, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if line.startswith("## "):
            chapter = line[3:].strip()
        elif line.startswith(":::"):
            toks = shlex.split(line[3:].strip())
            if not toks:
                raise ValueError(f"plan.md {ln_no}행: 템플릿 이름이 없습니다")
            kind, params = toks[0], {}
            for t in toks[1:]:
                k, eq, v = t.partition("=")
                if not eq:
                    raise ValueError(f"plan.md {ln_no}행: '{t}' 는 key=value 형식이어야 합니다")
                params[k] = v
            if "at" not in params:
                raise ValueError(f"plan.md {ln_no}행: at= 시각이 필요합니다")
            if kind not in templates.MEDIA_KINDS:
                templates.get(kind)
            scenes.append({"kind": kind, "at": parse_time(params.pop("at")), "chapter": chapter,
                           "cues": [parse_time(c) for c in params.pop("cues", "").split(",") if c.strip()],
                           "params": params, "line": ln_no})
    scenes.sort(key=lambda s: s["at"])
    body = [s for s in scenes if not is_insert(s)]
    if not body or body[0]["at"] > 0.05:
        scenes.insert(sum(1 for s in scenes if is_insert(s) and s["at"] <= 0.05), {"kind": "video", "at": 0.0, "chapter": scenes[0]["chapter"] if scenes else None,
                          "cues": [], "params": {}, "line": 0})
    for a, b in zip(scenes, scenes[1:]):
        if b["at"] - a["at"] < 0.2 and not (is_insert(a) or is_insert(b)):
            raise ValueError(f"plan.md {b['line']}행: 장면 시각이 앞 장면({a['line']}행)과 너무 가깝습니다")
    return {"meta": meta, "scenes": scenes}


def retime(text: str, move, gone) -> str:
    """plan.md 글 안의 at=·cues=·[mm:ss.s] 시각을 move로 옮긴다. 지워진 구간의 참고 주석은 뺀다."""
    out = []
    for ln in text.split("\n"):
        m = re.match(r"\s*<!-- \[([\d:.]+)\]", ln)
        if m and gone(parse_time(m.group(1)) + 0.05):
            continue
        ln = re.sub(r"\bat=([\d:.]+)", lambda q: f"at={mmss(move(parse_time(q.group(1))))}", ln)
        ln = re.sub(r"\bcues=([\d:.,]+)", lambda q: "cues=" + ",".join(
            mmss(move(parse_time(c))) for c in q.group(1).split(",") if c and not gone(parse_time(c))), ln)
        ln = re.sub(r"<!-- \[([\d:.]+)\]", lambda q: f"<!-- [{mmss(move(parse_time(q.group(1))))}]", ln)
        out.append(ln)
    return "\n".join(out)


def chapters(scenes: list[dict]) -> list[tuple[float, str]]:
    out, seen = [], None
    for s in scenes:
        if s["chapter"] and s["chapter"] != seen:
            out.append((s["at"], s["chapter"]))
            seen = s["chapter"]
    if out and out[0][0] > 0:
        out[0] = (0.0, out[0][1])
    return out


def write_skeleton(ep: Path, source: str, words: list[dict], has_video: bool, title: str) -> Path:
    base = "video" if has_video else f'paper title="{title}"'
    lines = ["---", f"source: {source}", f"title: {title}", "color_convention: us", "---", "",
             "## 본편", f"::: {base} at=00:00", ""]
    for s in sentences(words):
        lines.append(f"<!-- [{mmss(s[0]['s'])}] {' '.join(w['w'] for w in s)} -->")
    p = ep / "plan.md"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p
