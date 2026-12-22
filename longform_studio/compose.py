"""장면 → 세그먼트 mp4 → 이어 붙이기 → 로고·배너·자막·소리 → final.mp4.

시간축은 두 개다. 원본 시각(plan.md의 at·cues)과 완성본 시각. 로고 스팅처럼 끼워 넣는 장면(insert)이 있으면
그만큼 완성본이 길어지고, 뒤의 목소리·자막은 Timeline이 자동으로 민다.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from . import draw, media, motion, sound, subtitles, templates
from .brand import PKG, brand, font_path

W, H = 1920, 1080
TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
ENC = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30", *TAGS]
SEG = ["-an", *ENC, "-crf", "14", "-preset", "veryfast"]
TO709 = "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int"
FILL = "scale=1920:1080:force_original_aspect_ratio=increase:flags=bicubic,crop=1920:1080,setsar=1,fps=30,format=yuv420p,settb=1/30"
STILL = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
# 그리기 코드·디자인 토큰이 바뀌면 캐시된 장면을 다시 만든다
CODE_VER = hashlib.sha1(b"".join((PKG / f).read_bytes() for f in ("templates.py", "draw.py", "motion.py", "brand.yaml", "compose.py"))
                        ).hexdigest()[:8]


# ───────────────────────── 시간축 ─────────────────────────
@dataclass
class Seg:
    scene: dict
    src0: int                 # 원본 시작 프레임
    n: int                    # 길이(프레임)
    out0: int = 0             # 완성본 시작 프레임
    insert: bool = False
    cont: bool = False        # 끼워 넣은 장면 뒤에 앞 장면이 이어지는 구간(움직임 없이 완성된 화면)
    shot: tuple | None = None  # 실사 배경: (종류, 값, 시작 프레임)


@dataclass
class Timeline:
    segs: list[Seg]
    fps: int = 30
    total: int = 0
    inserts: list[tuple[float, float]] = field(default_factory=list)      # (원본 시각, 길이)

    def start(self, t: float) -> float:
        """시작 시각을 완성본 시각으로(같은 순간에 끼운 장면 뒤로 보낸다)."""
        return t + sum(d for a, d in self.inserts if a <= t + 0.02)

    def end(self, t: float) -> float:
        return t + sum(d for a, d in self.inserts if a < t - 0.02)

    def cues(self, cues: list[dict]) -> list[dict]:
        out = []
        for c in cues:
            e = min([c["e"]] + [a for a, _ in self.inserts if c["s"] + 0.02 < a < c["e"] - 0.02])
            out.append({**c, "s": self.start(c["s"]), "e": self.end(e)})
        return out

    def zones(self, test) -> list[tuple[float, float]]:
        """조건에 맞는 장면들의 완성본 시간 구간(붙어 있으면 합친다)."""
        out: list[list[float]] = []
        for s in self.segs:
            if test(s):
                a, b = s.out0 / self.fps, (s.out0 + s.n) / self.fps
                if out and abs(out[-1][1] - a) < 1e-6:
                    out[-1][1] = b
                else:
                    out.append([a, b])
        return [tuple(z) for z in out]


def insert_seconds(ep: Path, scene: dict) -> float:
    kind, p = scene["kind"], scene["params"]
    if "insert" in p:
        return float(p["insert"])
    if kind in templates.MEDIA_KINDS:
        return 0.0
    ins = templates.get(kind).insert
    if kind == "sting" and p.get("clip"):          # 직접 만든 로고 영상
        return round(media.probe(ep / p["clip"])["duration"], 2)
    return ins


def timeline(ep: Path, scenes: list[dict], duration: float, fps: int = 30) -> Timeline:
    end = round(duration * fps)
    tl, prev, out = Timeline([], fps), None, 0
    for i, sc in enumerate(scenes):
        f0 = min(end, round(sc["at"] * fps))
        nxt = min(end, round(scenes[i + 1]["at"] * fps)) if i + 1 < len(scenes) else end
        ins = insert_seconds(ep, sc)
        if ins > 0:
            n = max(1, round(ins * fps))
            tl.segs.append(Seg(sc, f0, n, out, insert=True))
            tl.inserts.append((f0 / fps, n / fps))
            out += n
            if nxt - f0 > 6 and prev is not None:   # 다음 장면이 바로 없으면 앞 장면을 이어 간다
                tl.segs.append(Seg(prev, f0, nxt - f0, out, cont=True))
                out += nxt - f0
        elif nxt > f0:
            tl.segs.append(Seg(sc, f0, nxt - f0, out))
            out += nxt - f0
            prev = sc
    tl.total = out
    _resolve_shots(tl)
    return tl


def _overlay(kind: str) -> bool:
    return kind not in templates.MEDIA_KINDS and templates.get(kind).overlay


def _resolve_shots(tl: Timeline) -> None:
    """실사 위에 글자를 얹는 장면의 배경을 정한다: clip= → 직전 클립을 이어서 → 원본 화면."""
    prev: Seg | None = None
    for s in tl.segs:
        kind, p = s.scene["kind"], s.scene["params"]
        if kind == "broll" or p.get("clip"):
            fr = round(plan_time(p.get("from", 0)) * tl.fps)
            s.shot = ("broll", p, fr + (prev.shot[2] + prev.n - fr if s.cont and prev and prev.shot else 0))
        elif kind == "video":
            s.shot = ("video", p, s.src0)
        elif _overlay(kind):
            if prev is not None and prev.shot and prev.shot[0] == "broll":
                s.shot = ("broll", prev.shot[1], prev.shot[2] + prev.n)
            else:
                s.shot = ("video", {}, s.src0)
        prev = s


def plan_time(v) -> float:
    from .plan import parse_time
    return parse_time(v)


# ───────────────────────── 실사 ─────────────────────────
def zoom_crop(spec: str | None, sw: int, sh: int) -> tuple[str, int, int]:
    """zoom="x,y,w,h"(원본 픽셀 또는 %) → crop 필터와 잘라낸 크기."""
    if not spec:
        return "", sw, sh
    vals = []
    for v, full in zip(str(spec).split(","), (sw, sh, sw, sh)):
        v = v.strip()
        vals.append(int(float(v[:-1]) / 100 * full) if v.endswith("%") else int(float(v)))
    x, y, w, h = vals
    w, h = min(w, sw - x) // 2 * 2, min(h, sh - y) // 2 * 2
    return f"crop={w}:{h}:{x}:{y},", w, h


def _paper_with_shadow(p: dict, box: tuple[int, int, int, int], out: Path) -> Path:
    img = templates.canvas({"title": p.get("title"), "credit": p.get("credit")})
    x, y, w, h = box
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle((x + 10, y + 14, x + w + 10, y + h + 14), fill=(0, 0, 0, 110))
    Image.alpha_composite(img.convert("RGBA"), sh.filter(ImageFilter.GaussianBlur(14))).convert("RGB").save(out)
    return out


def _covers(ctx: dict, p: dict) -> bool:
    """원본 화면을 꽉 채워 보일지(16:9이고 제목이 없을 때), 종이 배경 위에 통째로 얹을지."""
    if p.get("fit"):
        return p["fit"] == "cover"
    _, sw, sh = zoom_crop(p.get("zoom"), ctx["info"]["width"], ctx["info"]["height"])
    return abs(sw / sh - 16 / 9) < 0.03 and not p.get("title")


def _shot(ctx: dict, shot: tuple, n: int, i: int, tmp: Path) -> tuple[list[str], str]:
    """실사 한 컷 → (ffmpeg 입력, 라벨 [s{i}]를 내는 필터). i = 첫 입력 번호. 입력은 1개(여백이 있으면 2개)를 쓴다."""
    kind, p, f0 = shot
    tail = f"tpad=stop=-1:stop_mode=clone,trim=end_frame={n},setpts=PTS-STARTPTS[s{i}]"
    if kind == "broll":
        clip = ctx["ep"] / p["clip"]
        if clip.suffix.lower() in STILL:
            return ["-loop", "1", "-framerate", "30", "-i", str(clip)], f"[{i}:v]{FILL},{tail}"
        info = media.probe(clip)
        t0 = f0 / 30 % max(0.1, info["duration"])
        crop, _, _ = zoom_crop(p.get("zoom"), info["width"], info["height"])
        return ["-stream_loop", "-1", "-ss", f"{t0:.3f}", "-i", str(clip)], f"[{i}:v]{crop}{FILL},{tail}"
    info = ctx["info"]
    if not info["has_video"]:
        bg = tmp / "backdrop.png"
        draw.newspaper().save(bg)
        return ["-loop", "1", "-framerate", "30", "-i", str(bg)], f"[{i}:v]{TO709},format=yuv420p,settb=1/30,{tail}"
    crop, sw, sh = zoom_crop(p.get("zoom"), info["width"], info["height"])
    args = ["-ss", f"{f0 / 30:.3f}", "-i", str(ctx["src"])]
    if _covers(ctx, p):
        return args, f"[{i}:v]{crop}{FILL},{tail}"
    top = 180 if p.get("title") else 40           # 16:9가 아니거나 제목이 있으면 종이 배경 위에 통째로
    bw, bh = 1728, 930 - top
    k = min(bw / sw, bh / sh)
    w2, h2 = int(sw * k) // 2 * 2, int(sh * k) // 2 * 2
    x2, y2 = (W - w2) // 2, top + (bh - h2) // 2
    bg = _paper_with_shadow(p, (x2, y2, w2, h2), tmp / f"bg{i}.png")
    return (args + ["-loop", "1", "-framerate", "30", "-i", str(bg)],
            f"[{i}:v]{crop}scale={w2}:{h2}:flags=bicubic,setsar=1,fps=30,tpad=stop=-1:stop_mode=clone[v{i}];"
            f"[{i + 1}:v]{TO709},format=yuv420p[g{i}];[g{i}][v{i}]overlay={x2}:{y2}:shortest=1,format=yuv420p,settb=1/30,{tail}")


def _dissolve(prev: Seg | None, cur: Seg) -> bool:
    """실사 → 실사: 기본은 둘 다 4초 이상이고 다른 화면일 때만 0.5초 겹침. in=cut|dissolve 로 바꾼다."""
    if prev is None or prev.shot is None or cur.shot is None or prev.insert or cur.insert or cur.cont:
        return False
    want = cur.scene["params"].get("in")
    if want in ("cut", "dissolve"):
        return want == "dissolve"
    if _overlay(cur.scene["kind"]) and not cur.scene["params"].get("clip"):
        return False
    same = prev.shot[0] == cur.shot[0] and prev.shot[1].get("clip") == cur.shot[1].get("clip")
    return not same and min(prev.n, cur.n) >= 120


# ───────────────────────── 장면 하나 ─────────────────────────
def _key(*parts) -> str:
    return hashlib.sha1(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _stamp(p: Path) -> list:
    st = p.stat()
    return [str(p), st.st_size, int(st.st_mtime)]


def _files(ep: Path, p: dict) -> list:
    """값에 적힌 파일이 바뀌면 다시 만들도록 크기·시각을 키에 넣는다."""
    return [_stamp(ep / v) for k, v in sorted(p.items()) if k in ("file", "clip", "csv", "logo", "icons", "left", "right")
            and isinstance(v, str) and v and (ep / v.partition(":")[0]).is_file() and (ep / v).is_file()]


def _pipe(args: list[str], frames, last_clones: bool = True) -> None:
    """(그림, 반복 수) 흐름을 ffmpeg 표준입력으로 보낸다. 마지막 정지 화면은 한 장만 보내고 ffmpeg가 늘린다."""
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    err: list[bytes] = []
    import threading
    th = threading.Thread(target=lambda: err.append(p.stderr.read()), daemon=True)
    th.start()
    try:
        prev = None
        for img, k in frames:
            if prev is not None:
                b = prev[0].tobytes()
                for _ in range(prev[1]):
                    p.stdin.write(b)
            prev = (img, k)
        if prev is not None:
            b = prev[0].tobytes()
            for _ in range(1 if last_clones else prev[1]):
                p.stdin.write(b)
        p.stdin.close()
    except (BrokenPipeError, OSError):
        pass                                       # 필요한 프레임을 다 받으면 ffmpeg가 먼저 닫을 수 있다
    p.wait()
    th.join(5)
    if p.returncode != 0:
        raise RuntimeError("ffmpeg 실패: " + (err[0].decode("utf-8", "replace")[-2000:] if err else ""))


def build_slide(ctx: dict, seg: Seg) -> tuple[motion.Slide, list[int]]:
    """장면 값 → (Slide, 단계별 시작 프레임)."""
    kind, p = seg.scene["kind"], {**seg.scene["params"], "_dir": ctx["ep"]}
    if kind in templates.MEDIA_KINDS and seg.shot is not None and (kind == "broll" or ctx["info"]["has_video"]):
        s = motion.Slide(None)                     # 실사 화면: 오른쪽 아래 출처 글자만
        templates.foot_credit(s, p)
        return s, []
    if kind == "video":                            # 음성만 있는 원본: 종이 배경 + 제목
        kind, p = "paper", {**p, "title": p.get("title") or seg.scene.get("chapter") or ctx["meta"].get("title", "")}
    if kind == "sting":
        p.setdefault("logo", ctx["meta"].get("logo"))
    s = templates.get(kind).build(p)
    if seg.cont:
        for L in s.pre + [q for st in s.steps for q in st]:
            L.fx, L.dur, L.delay = "cut", 1, 0
        return s, [0] * len(s.steps)
    cues = [round((c - seg.src0 / 30) * 30) for c in seg.scene["cues"]]
    return s, s.starts([c for c in cues if 0 <= c < seg.n], seg.n)


def still(ctx: dict, seg: Seg) -> Image.Image:
    """장면이 다 나온 화면 한 장. 실사 위 장면은 그 순간의 실제 화면을 배경으로 쓴다."""
    s, st = build_slide(ctx, seg)
    im = None
    for im, _ in motion.play(s, max(seg.n, 400), st):
        pass
    if im.mode == "RGB":
        return im
    tmp = Path(tempfile.mkdtemp(prefix="tmp_", dir=ctx["work"]))
    try:
        args, graph = _shot(ctx, seg.shot or ("video", {}, seg.src0), 1, 0, tmp)
        media.run(["ffmpeg", "-y", "-v", "error", *args, "-filter_complex", graph, "-map", "[s0]", "-frames:v", "1", str(tmp / "a.png")])
        bg = Image.open(tmp / "a.png").convert("RGBA")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    bg.alpha_composite(im)
    return bg.convert("RGB")


def render_seg(ctx: dict, seg: Seg, prev: Seg | None) -> Path:
    ep, work, n = ctx["ep"], ctx["work"], seg.n
    kind, p = seg.scene["kind"], seg.scene["params"]
    if kind in templates.MEDIA_KINDS:
        over = bool(p.get("credit")) and (kind == "broll" or ctx["info"]["has_video"] and _covers(ctx, p))
    else:
        over = _overlay(kind) or kind == "notice" and bool(p.get("clip"))
    slide_only = seg.shot is None or (kind == "video" and not ctx["info"]["has_video"])
    mix = _dissolve(prev, seg)
    rel = [round((c - seg.src0 / 30) * 30) for c in seg.scene["cues"]]
    cp = {k: v for k, v in p.items() if k not in ("lower", "logo_off", "in", "sfx")}
    foot = None if slide_only else [seg.shot, _stamp(ctx["src"]) if seg.shot[0] == "video" else _files(ep, seg.shot[1]),
                                    [prev.shot, prev.n] if mix else None]
    out = work / f"seg_{_key(kind, cp, rel, n, seg.cont, foot, _files(ep, p), brand()['color_convention'], ctx['titles'](seg), CODE_VER)}.mp4"
    ctx["used"].add(out.name)
    if out.exists():
        return out
    tmp = Path(tempfile.mkdtemp(prefix="tmp_", dir=work))      # 똑같은 장면을 동시에 만들어도 겹치지 않게
    part = tmp / "part.mp4"
    try:
        if slide_only:
            s, st = build_slide(ctx, seg)
            _pipe(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "30", "-i", "-", "-vf",
                   f"{TO709},format=yuv420p,tpad=stop=-1:stop_mode=clone", "-frames:v", str(n), *SEG, str(part)], motion.play(s, n, st))
        else:
            args, graph = _shot(ctx, seg.shot, n, 0, tmp)
            idx = args.count("-i")
            label = "[s0]"
            if mix:
                a2, g2 = _shot(ctx, (prev.shot[0], prev.shot[1], prev.shot[2] + prev.n), brand()["motion"]["dissolve"], idx, tmp)
                graph += f";{g2};[s{idx}][s0]xfade=transition=fade:duration={brand()['motion']['dissolve'] / 30:.4f}:offset=0[x]"
                args += a2
                idx, label = args.count("-i"), "[x]"
            if over:
                s, st = build_slide(ctx, seg)
                args += ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", "30", "-i", "-"]
                graph += (f";[{idx}:v]{TO709},format=yuva420p,settb=1/30[o];{label}[o]overlay=eof_action=repeat:format=yuv420,format=yuv420p[z]")
                _pipe(["ffmpeg", "-y", "-v", "error", *args, "-filter_complex", graph, "-map", "[z]", "-frames:v", str(n), *SEG, str(part)],
                      motion.play(s, n, st))
            else:
                media.run(["ffmpeg", "-y", "-v", "error", *args, "-filter_complex", graph, "-map", label, "-frames:v", str(n), *SEG, str(part)])
        part.replace(out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


# ───────────────────────── 전체 ─────────────────────────
def source_path(ep: Path, meta: dict) -> Path:
    p = Path(meta["source"])
    return p if p.is_absolute() else (ep / p)


def logo_png(ep: Path, meta: dict, out: Path) -> Path:
    x0, y0, x1, y1 = brand()["layout"]["logo"]
    im = draw.logo_image(ep, meta.get("logo"), x1 - x0, y1 - y0)
    base = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    base.paste(im, ((x1 - x0 - im.width) // 2, (y1 - y0 - im.height) // 2))
    base.save(out)
    return out


def _enable(zones: list[tuple[float, float]], fps: int, inside: bool = True) -> str:
    if not zones:
        return ""
    q = media.within([(round(a * fps), round(b * fps) - 1) for a, b in zones])
    return f":enable='{q if inside else f'not({q})'}'"


def make_context(ep: Path, plan: dict) -> dict:
    src = source_path(ep, plan["meta"])
    work = ep / "out" / "work"
    work.mkdir(parents=True, exist_ok=True)

    def titles(seg: Seg) -> list:      # 음성만 있는 원본의 제목 화면, 스팅 로고처럼 바깥 값에 기대는 것들
        k = seg.scene["kind"]
        logo = [_stamp(q) for q in (PKG / "assets" / "logo.png", ep / str(plan["meta"].get("logo") or "-")) if q.is_file()]
        return [seg.scene.get("chapter"), plan["meta"].get("title")] if k == "video" else logo if k == "sting" else []
    return {"ep": ep, "work": work, "src": src, "info": media.probe(src), "meta": plan["meta"], "used": set(), "titles": titles}


def sfx_events(ctx: dict, tl: Timeline) -> list[tuple[float, str]]:
    """효과음을 켰을 때: 각 등장 효과의 완성본 시각."""
    on = str(ctx["meta"].get("sfx", brand()["audio"]["sfx"])).lower() in ("1", "true", "on", "yes")
    out = []
    for s in tl.segs:
        k = s.scene["kind"]
        flag = s.scene["params"].get("sfx")
        if s.insert or s.cont or k in templates.MEDIA_KINDS or not (on if flag is None else flag == "1"):
            continue
        sl, st = build_slide(ctx, s)
        out += [((s.out0 + f) / tl.fps, fx) for f, fx in motion.events(sl, st)]
    return out


def render(ep: Path, plan: dict, cues: list[dict], preview: bool = False, log=print, jobs: int | None = None) -> tuple[Path, Timeline]:
    media.need()
    ctx = make_context(ep, plan)
    meta, info, work = plan["meta"], ctx["info"], ctx["work"]
    fps = brand()["canvas"]["fps"]
    tl = timeline(ep, plan["scenes"], info["duration"], fps)
    out_dir = ep / "out"

    done = [0]

    def one(k: int) -> Path:
        s = tl.segs[k]
        fp = render_seg(ctx, s, tl.segs[k - 1] if k else None)
        done[0] += 1
        log(f"  장면 {done[0]:3d}/{len(tl.segs)}  {s.scene['kind']:8s} {s.out0 / fps:7.1f}s ~ {(s.out0 + s.n) / fps:7.1f}s")
        return fp
    with ThreadPoolExecutor(jobs or max(1, min(4, (os.cpu_count() or 2) // 2))) as ex:
        segs = list(ex.map(one, range(len(tl.segs))))
    (work / "segments.txt").write_text("".join(f"file '{s.name}'\n" for s in segs), encoding="utf-8")
    media.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "segments.txt", "-c", "copy", "visuals.mp4"], cwd=work)

    log("  소리 만드는 중…")
    sound.mix(ctx, tl, sfx_events(ctx, tl), out_dir / "mix.wav")

    hidden = tl.zones(lambda s: s.insert)
    lowers: dict[str, list] = {}
    for f in {s.scene["params"]["lower"] for s in tl.segs if s.scene["params"].get("lower")}:
        lowers[f] = tl.zones(lambda s, f=f: s.scene["params"].get("lower") == f)
    raised = sorted(z for zs in lowers.values() for z in zs)
    subtitles.write_ass(tl.cues(cues), out_dir / "subs.ass", tl.total / fps, hidden, raised)
    subtitles.write_srt(tl.cues(cues), out_dir / "subtitles.srt")

    # 최종 합성: 상대 경로로 실행해 Windows 경로의 ':' 이스케이프 문제를 피한다
    fonts = out_dir / "fonts"
    fonts.mkdir(exist_ok=True)
    shutil.copy(font_path("subtitle"), fonts / font_path("subtitle").name)
    logo_png(ep, meta, out_dir / "logo.png")
    x0, y0 = brand()["layout"]["logo"][:2]
    no_logo = tl.zones(lambda s: s.insert or s.scene["params"].get("logo_off") == "1")
    ins = ["-i", "work/visuals.mp4", "-i", "mix.wav", "-i", "logo.png"]
    graph = f"[2:v]{TO709},format=yuva420p[lg];[0:v][lg]overlay=x={x0}:y={y0}:format=yuv420{_enable(no_logo, fps, False)}[v0]"
    last = "[v0]"
    bx0, by0, bx1, by1 = brand()["layout"]["lower_banner"]
    for i, (f, zs) in enumerate(sorted(lowers.items())):
        im = Image.open(ep / f).convert("RGBA")
        k = min((bx1 - bx0) / im.width, (by1 - by0) / im.height)
        im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS).save(out_dir / f"lower{i}.png")
        ins += ["-i", f"lower{i}.png"]
        graph += (f";[{3 + i}:v]{TO709},format=yuva420p[lb{i}];{last}[lb{i}]overlay=x=(W-w)/2:y={by1}-h:format=yuv420{_enable(zs, fps)}[b{i}]")
        last = f"[b{i}]"
    graph += f";{last}subtitles=subs.ass:fontsdir=fonts,format=yuv420p[v]"
    final = out_dir / ("preview.mp4" if preview else "final.mp4")
    log("  자막·로고 입히는 중…")
    media.run(["ffmpeg", "-y", "-v", "error", *ins, "-filter_complex", graph, "-map", "[v]", "-map", "1:a", *ENC,
               "-preset", "ultrafast" if preview else "veryfast", "-crf", "27" if preview else "16", "-c:a", "aac", "-b:a", "224k",
               "-movflags", "+faststart", "-shortest", final.name], cwd=out_dir)
    for f in work.glob("seg_*.mp4"):               # 이번에 쓰지 않은 캐시는 지운다
        if f.name not in ctx["used"]:
            f.unlink(missing_ok=True)
    return final, tl
