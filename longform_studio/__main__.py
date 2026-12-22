"""존버나드TV 롱폼 편집기(수페TV 스타일).

  python -m longform_studio prepare <원본.mp4|m4a|wav> [--name 이름] [--srt 자막.srt] [--no-trim]
      → episodes/<이름>/ 에 쉼을 줄인 원본, 받아쓰기(words.json·transcript.txt), 다시 말한 곳(retakes.txt), 계획서 뼈대(plan.md)
  python -m longform_studio cut    episodes/<이름> 01:12.3-01:18.9 [...]   말실수·다시 말한 구간 지우기(plan.md 시각도 함께 옮김)
  (plan.md 에 장면 추가 — Claude에게 "plan.md 채워줘" 라고 시키면 된다)
  python -m longform_studio still  episodes/<이름>      장면마다 완성된 화면 한 장씩(빠른 확인용) → out/stills_*.jpg
  python -m longform_studio check  episodes/<이름>      자막·장면 규격 검사만
  python -m longform_studio render episodes/<이름> [--preview]
      → out/final.mp4, subtitles.srt, chapters.txt, qa_report.json, contact_*.jpg
  python -m longform_studio shorts <폴더> [--still|--check|--preview] [--only 1,3]
      → <폴더>/shorts.md 에 적은 세로 쇼츠 여러 편을 한 번에 만든다(1080×1920) → out/*.mp4, upload.txt
  python -m longform_studio gallery <폴더>              모든 화면 종류의 견본 → gallery_*.jpg
  python -m longform_studio fonts                       글꼴 내려받기(prepare·render 때 자동으로도 받는다)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import compose, fonts, media, plan, qa, subtitles, transcript
from .brand import set_convention


def cmd_prepare(a) -> None:
    media.need()
    src = Path(a.input).resolve()
    if not src.exists():
        sys.exit(f"파일이 없습니다: {src}")
    fonts.ensure()
    name = a.name or re.sub(r"[^\w가-힣-]+", "_", src.stem).strip("_")
    ep = Path(a.episodes) / name
    ep.mkdir(parents=True, exist_ok=True)
    if (ep / "plan.md").exists() and not a.force:
        sys.exit(f"{ep} 에 이미 계획서가 있습니다. 덮어쓰려면 --force, 다른 이름은 --name")
    info = media.probe(src)
    print(f"원본: {src.name}  {info['duration'] / 60:.1f}분  영상={'있음' if info['has_video'] else '없음(음성만)'}")
    sil = [] if a.no_trim or not info["has_audio"] else media.silences(src)
    keep = media.keep_ranges(info["duration"], sil)
    work_src = src
    if sil:
        work_src = ep / ("trimmed.mp4" if info["has_video"] else "trimmed.m4a")
        print(f"긴 쉼 {len(sil)}곳 줄이는 중… ({info['duration'] / 60:.1f}분 → {sum(b - a for a, b in keep) / 60:.1f}분)")
        media.trim(src, work_src, keep, info["has_video"])
    (ep / "prepare.json").write_text(json.dumps({"original": str(src), "duration": info["duration"], "silences": sil, "drops": [],
                                                 "keep": keep}, ensure_ascii=False), encoding="utf-8")
    if a.srt:
        words = transcript.from_subtitle_file(Path(a.srt))
        for w in words if sil else []:
            w["s"], w["e"] = media.map_time(w["s"], keep), media.map_time(w["e"], keep)
    else:
        print(f"받아쓰는 중(faster-whisper {a.model})…")
        words = transcript.from_whisper(work_src, a.model, a.prompt)
    transcript.save(words, ep)
    _retakes(ep, words)
    if info["has_video"]:
        (ep / "preview").mkdir(exist_ok=True)
        n = len(qa.contact_sheets(work_src, ep / "preview", every=10, prefix="source"))
        print(f"원본 미리보기: preview/source_*.jpg {n}장 (10초 간격)")
    source = work_src.name if work_src.parent in (ep, ep.resolve()) else str(work_src)
    plan.write_skeleton(ep, source, words, info["has_video"], a.title or src.stem)
    print(f"완료: {ep}\n  transcript.txt 확인 → (필요하면 cut) → plan.md 에 장면 추가 → still 로 화면 확인 → render")


def _retakes(ep: Path, words: list[dict]) -> None:
    r = transcript.retakes(words)
    (ep / "retakes.txt").write_text("".join(f"{plan.mmss(q['s'])}-{plan.mmss(q['e'])}  지울 말: {q['drop']}\n    남길 말: {q['keep']}\n" for q in r),
                                    encoding="utf-8")
    if r:
        print(f"다시 말한 듯한 곳 {len(r)}군데 → retakes.txt (맞으면 cut 명령으로 지운다)")


def cmd_cut(a) -> None:
    """지운 뒤 원본에서 다시 잘라 화질을 지키고, 받아쓰기와 plan.md의 시각을 함께 옮긴다."""
    ep = Path(a.episode)
    pre = json.loads((ep / "prepare.json").read_text(encoding="utf-8"))
    if "original" not in pre:
        sys.exit("예전 버전으로 준비한 에피소드입니다. prepare 를 다시 실행한 뒤 cut 을 쓰세요.")
    src, old = Path(pre["original"]), [tuple(k) for k in pre["keep"]]
    if not src.exists():
        sys.exit(f"원본이 없습니다: {src}")
    cuts = []
    for r in a.ranges:
        s, _, e = r.partition("-")
        cuts.append((plan.parse_time(s), plan.parse_time(e)))
    pre["drops"] += [(media.unmap_time(s + 1e-3, old), media.unmap_time(e - 1e-3, old)) for s, e in cuts]
    keep = media.keep_ranges(pre["duration"], [tuple(q) for q in pre["silences"]], [tuple(q) for q in pre["drops"]])
    info = media.probe(src)
    out = ep / ("trimmed.mp4" if info["has_video"] else "trimmed.m4a")
    media.trim(src, out, keep, info["has_video"])
    move = lambda t: round(media.map_time(media.unmap_time(t, old), keep), 3)
    gone = lambda t: any(s <= t < e for s, e in cuts)
    words = [{**w, "s": move(w["s"]), "e": move(w["e"])} for w in transcript.load(ep) if not gone((w["s"] + w["e"]) / 2)]
    transcript.save(words, ep)
    pre["keep"] = keep
    (ep / "prepare.json").write_text(json.dumps(pre, ensure_ascii=False), encoding="utf-8")
    p = ep / "plan.md"
    if p.exists():
        text = plan.retime(p.read_text(encoding="utf-8"), move, gone)
        p.write_text(re.sub(r"(?m)^source:.*$", f"source: {out.name}", text, count=1), encoding="utf-8")
    print(f"{len(cuts)}곳, {sum(e - s for s, e in cuts):.1f}초를 지웠습니다. 길이 {sum(b - a for a, b in keep) / 60:.1f}분")


def _cues(ep: Path) -> list[dict]:
    return subtitles.make_cues(transcript.sentences(transcript.load(ep)))


def cmd_check(a) -> list[dict]:
    ep = Path(a.episode)
    pl = plan.load(ep)
    set_convention(pl["meta"].get("color_convention"))
    src = compose.source_path(ep, pl["meta"])
    dur = media.probe(src)["duration"]
    cues = _cues(ep)
    plan.snap(pl["scenes"], cues)
    issues = qa.check_cues(cues) + qa.check_pace(pl["scenes"], dur, ep)
    for i in issues:
        print(f"[{i['level']:5s}] {i['at']}  {i['msg']}")
    print(f"장면 {len(pl['scenes'])}개 · 자막 {len(cues)}개 · 오류 {sum(i['level'] == 'error' for i in issues)} · "
          f"경고 {sum(i['level'] == 'warn' for i in issues)}")
    return issues


def _open(a) -> tuple[Path, dict, list[dict]]:
    fonts.ensure()
    ep = Path(a.episode)
    pl = plan.load(ep)
    set_convention(pl["meta"].get("color_convention"))
    cues = _cues(ep)
    plan.snap(pl["scenes"], cues)
    (ep / "out").mkdir(exist_ok=True)
    return ep, pl, cues


def _sheets(pics: list[tuple[str, "Image.Image"]], out: Path, prefix: str, per: int = 12) -> None:
    """(이름, 1920×1080 화면) 목록을 3칸짜리 시트로 묶어 저장한다."""
    from PIL import Image, ImageDraw

    from .brand import font
    for q in range(0, len(pics), per):
        part = pics[q:q + per]
        sheet = Image.new("RGB", (1920, 360 * ((len(part) + 2) // 3)), "black")
        d = ImageDraw.Draw(sheet)
        for i, (t, im) in enumerate(part):
            x, y = i % 3 * 640, i // 3 * 360
            sheet.paste(im.resize((638, 358), Image.LANCZOS), (x, y))
            f = font("bold", 18)
            d.rectangle((x, y, x + f.getlength(t) + 12, y + 25), fill=(255, 230, 0))
            d.text((x + 6, y + 2), t, fill="black", font=f)
        sheet.save(out / f"{prefix}_{q // per:02d}.jpg", quality=88)


def cmd_gallery(a) -> None:
    """모든 화면 종류를 예시 값으로 그려 견본 시트를 만든다."""
    from PIL import Image

    from . import motion, templates
    from .samples import SAMPLES
    fonts.ensure()
    out = Path(a.folder)
    out.mkdir(parents=True, exist_ok=True)
    pics = []
    for name, p in SAMPLES:
        s = templates.get(name).build({**p, "_dir": out})
        for im, _ in motion.play(s, 600, s.starts([], 600)):
            pass
        if im.mode == "RGBA":                        # 실사 위 화면은 회색으로 대신한다
            bg = Image.new("RGBA", im.size, (112, 122, 132, 255))
            bg.alpha_composite(im)
            im = bg.convert("RGB")
        pics.append((name, im.copy()))
    _sheets(pics, out, "gallery")
    print(f"견본 {len(pics)}장 → {out}/gallery_*.jpg")


def cmd_still(a) -> None:
    """장면마다 다 나온 화면을 한 장씩 그려 시트로 묶는다. 자막·로고 없이 화면 내용만 빠르게 확인하는 용도."""
    ep, pl, _ = _open(a)
    ctx = compose.make_context(ep, pl)
    tl = compose.timeline(ep, pl["scenes"], ctx["info"]["duration"])
    pics = []
    for s in tl.segs:
        if not s.cont:
            pics.append((f"{plan.mmss(s.out0 / 30)} {s.scene['kind']} (plan {s.scene['line']}행)",
                         compose.still(ctx, s)))
    _sheets(pics, ep / "out", "stills")
    print(f"화면 {len(pics)}장 → {ep / 'out'}/stills_*.jpg")


def cmd_render(a) -> None:
    ep, pl, cues = _open(a)
    out = ep / "out"
    print(f"렌더 시작: 장면 {len(pl['scenes'])}개, 자막 {len(cues)}개")
    final, tl = compose.render(ep, pl, cues, preview=a.preview, jobs=a.jobs)
    chs = [(tl.start(t), n) for t, n in plan.chapters(pl["scenes"])]
    chs = [(0.0 if i == 0 else t, n) for i, (t, n) in enumerate(chs)]
    (out / "chapters.txt").write_text("".join(f"{int(t // 60):02d}:{int(t % 60):02d} {n}\n" for t, n in chs), encoding="utf-8")
    issues = qa.check_cues(cues) + qa.check_pace(pl["scenes"], media.probe(compose.source_path(ep, pl["meta"]))["duration"], ep) + \
        qa.check_output(final, loudness=not a.preview, want=tl.total / tl.fps)
    (out / "qa_report.json").write_text(json.dumps(issues, ensure_ascii=False, indent=1), encoding="utf-8")
    sheets = qa.contact_sheets(final, out)
    errs = sum(i["level"] == "error" for i in issues)
    warns = sum(i["level"] == "warn" for i in issues)
    print(f"완료: {final}  (오류 {errs}, 경고 {warns}, 컨택트시트 {len(sheets)}장)")
    for i in issues:
        if i["level"] != "info":
            print(f"  [{i['level']}] {i['at']} {i['msg']}")


def cmd_shorts(a) -> None:
    from . import shorts
    media.need()
    fonts.ensure()
    shorts.main(a)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="longform_studio", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("input")
    p.add_argument("--name")
    p.add_argument("--title")
    p.add_argument("--episodes", default="episodes")
    p.add_argument("--srt", help="받아쓰기 대신 쓸 자막 파일(SRT/VTT, 원본 기준 시각)")
    p.add_argument("--no-trim", action="store_true", help="무음 줄이기 생략")
    p.add_argument("--model", default="large-v3")
    p.add_argument("--prompt", help="받아쓰기 힌트(티커·인명 목록)")
    p.add_argument("--force", action="store_true", help="이미 있는 계획서를 덮어쓴다")
    p.set_defaults(fn=cmd_prepare)
    u = sub.add_parser("cut")
    u.add_argument("episode")
    u.add_argument("ranges", nargs="+", help="시작-끝 (예: 01:12.3-01:18.9)")
    u.set_defaults(fn=cmd_cut)
    t = sub.add_parser("still")
    t.add_argument("episode")
    t.set_defaults(fn=cmd_still)
    v = sub.add_parser("shorts")
    v.add_argument("folder", help="shorts.md 가 있는 폴더")
    v.add_argument("--only", help="만들 편 번호(예: 1,3)")
    v.add_argument("--check", action="store_true", help="길이·자막·출처 검사만")
    v.add_argument("--still", action="store_true", help="장면마다 완성된 화면 한 장씩 → out/still_*.jpg")
    v.add_argument("--preview", action="store_true", help="빠른 저화질")
    v.add_argument("--jobs", type=int, help="동시에 만들 편 수(기본 2)")
    v.set_defaults(fn=cmd_shorts)
    g = sub.add_parser("gallery")
    g.add_argument("folder")
    g.set_defaults(fn=cmd_gallery)
    f = sub.add_parser("fonts")
    f.set_defaults(fn=lambda a: print("받지 못한 글꼴: " + (", ".join(fonts.ensure()) or "없음")))
    c = sub.add_parser("check")
    c.add_argument("episode")
    c.set_defaults(fn=cmd_check)
    r = sub.add_parser("render")
    r.add_argument("episode")
    r.add_argument("--preview", action="store_true", help="빠른 저화질 렌더")
    r.add_argument("--jobs", type=int, help="동시에 만들 장면 수(기본: CPU 절반, 최대 4)")
    r.set_defaults(fn=cmd_render)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):      # 한글 윈도우(cp949)에서 '—' 같은 글자 때문에 멈추지 않게
        stream.reconfigure(encoding="utf-8", errors="replace")
    main()
