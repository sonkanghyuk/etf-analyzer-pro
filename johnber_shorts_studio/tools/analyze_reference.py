"""레퍼런스(또는 내 출력) 영상·정지 화면의 편집 요소를 숫자로 재서 보고서를 만든다.

python tools/analyze_reference.py 파일_또는_폴더 [...] --out 보고서폴더

  영상(mp4 등)  화면 배치, 컷 위치·장면 길이, 확대/축소 비율, 자막 교체 주기, 첫 화면 카드 길이, 배경 흐림 장면,
                음량·쉼·말 빠르기·컷 직후 음량 변화(효과음 단서)
  사진(jpg/png) 화면 배치(제목 줄 위치·폭·색, 영상 상자 경계), 첫 화면 카드의 회색 띠

영상 분석에는 numpy가 필요합니다(pip install -r requirements-dev.txt). 파일은 직접 준비한 것만 넣으세요.
측정값만 내며, 어떤 효과음인지·무슨 글꼴인지 같은 판단은 사람이 보고 정합니다. 기준값 설명: docs/POWER_STYLE.md
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("JSS_DATA_DIR", tempfile.mkdtemp(prefix="jss_refscan_"))

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}


def collect(paths: list[Path]) -> list[Path]:
    out: list[Path] = []
    for p in paths:
        if p.is_dir():
            out += sorted(x for x in p.iterdir() if x.suffix.lower() in IMAGE_EXT | VIDEO_EXT)
        elif p.exists():
            out.append(p)
        else:
            print(f"없는 경로: {p}")
    return out


def still_report(path: Path) -> tuple[dict, str]:
    from PIL import Image

    from app import refscan

    with Image.open(path) as im:
        im = im.convert("RGB")
        ratio = im.width / im.height
        if abs(ratio - 9 / 16) > 0.02:
            return {"file": path.name, "skipped": "9:16 화면이 아님"}, f"# {path.name}\n\n- 9:16 화면이 아니어서 건너뜀({im.width}×{im.height})\n"
        size = im.size
        lay = refscan.measure_layout(im)
        band = refscan.measure_intro_band(im)
    issues = refscan.compare_layout(lay) if not band else []
    L = [f"# 화면 배치 — {path.name}", ""]
    if size[0] < 1000:
        L.append(f"- 원본 {size[0]}×{size[1]}을 1080×1920으로 늘려서 잰 값이라 위치는 ±8px 정도 어긋날 수 있음")
    for i, ln in enumerate(lay["title_lines"]):
        L.append(f"- 제목 {i + 1}줄: {ln['color']} rgb{tuple(ln['rgb'])} · 세로 중심 y{ln['cy']:.0f} · 폭 {ln['w']} · 높이 {ln['h']}")
    box = lay["box"]
    if band:
        L.append(f"- 첫 화면 카드: 상자 자리는 검고 회색 띠가 y{band['top']}~{band['bottom']}에 있음(기준 750~934)")
    else:
        L.append(f"- 영상 상자: y{box['top']}~{box['bottom']}" if box else "- 영상 상자: 찾지 못함(어두운 장면이면 다른 장면으로 다시 재세요)")
        L.append("- 파워스타일 기준과 " + ("일치" if not issues else "다른 점: " + " / ".join(issues)))
    return {"file": path.name, "layout": lay, "intro_band": band, "layout_issues": issues}, "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="영상·정지 화면의 편집 요소 측정")
    ap.add_argument("inputs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, default=Path("refscan_out"))
    a = ap.parse_args()

    from app import refscan

    files = collect(a.inputs)
    if not files:
        print("분석할 파일이 없습니다.")
        return 1
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for f in files:
        try:
            if f.suffix.lower() in IMAGE_EXT:
                data, md = still_report(f)
            else:
                data = refscan.scan_video(f)
                md = refscan.report_markdown(data)
                st, cp, au = data["shot_stats"], data["captions"], data["audio"]
                rows.append((f.name, data["duration_s"], st["count"], st["avg_s"], cp["avg_interval_s"], data["intro"]["seconds"],
                             au.get("syllables_per_s", "-"), au.get("lufs", "-")))
        except Exception as e:                                   # 한 파일이 실패해도 나머지는 계속
            print(f"[실패] {f.name}: {type(e).__name__}: {e}")
            continue
        (a.out / f"{f.stem}.md").write_text(md, encoding="utf-8")
        (a.out / f"{f.stem}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(md)
    if rows:
        L = ["# 영상별 요약", "", "| 파일 | 길이(초) | 장면 수 | 평균 장면(초) | 자막 교체 간격(초) | 첫 화면 카드(초) | 말 빠르기(음절/초) | 음량(LUFS) |",
             "|---|---|---|---|---|---|---|---|"]
        L += [f"| {' | '.join(str(v) for v in r)} |" for r in rows]
        (a.out / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
        print("\n".join(L))
    print(f"\n보고서 폴더: {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
