"""인스타그램 릴스 만들기(쇼츠와 별도 경로).

python tools/make_reel.py 계획.json --out 출력폴더 [--only 01] [--preview]

계획 파일 형식: docs/REELS.md
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("JSS_DATA_DIR", tempfile.mkdtemp(prefix="jss_reels_"))


def main() -> int:
    ap = argparse.ArgumentParser(description="롱폼 → 인스타그램 릴스(1080×1920, 35~45초)")
    ap.add_argument("plan", type=Path)
    ap.add_argument("--out", type=Path, default=None, help="기본값: 계획 파일 옆 reels_out/")
    ap.add_argument("--only", action="append", default=[], help="이 id의 릴스만 만들기(여러 번 지정 가능)")
    ap.add_argument("--preview", action="store_true", help="540×960 빠른 미리보기")
    a = ap.parse_args()

    from app import reels
    from app.errors import StudioError

    plan = reels.load_plan(a.plan)
    out = a.out or a.plan.parent / "reels_out"
    out.mkdir(parents=True, exist_ok=True)
    if plan.get("candidates"):
        (out / "candidates.md").write_text(reels.candidates_markdown(plan), encoding="utf-8")
        print(f"후보 구간표: {out / 'candidates.md'}")
    failed = 0
    for reel in plan["reels"]:
        if a.only and reel["id"] not in a.only:
            continue
        print(f"\n== 릴스 {reel['id']} 렌더링 중…")
        try:
            res = reels.build_reel(plan, reel, out, preview=a.preview)
        except (reels.ReelPlanError, StudioError) as e:
            failed += 1
            print(f"   실패: {e}")
            continue
        print(f"   폴더: {res['dir']}  ({res['duration_s']:.1f}s)")
        for q in res["qa"]:
            print(f"   [{q['status']:5}] {q['check']} — {q['detail'][:110]}")
        for w in res["warnings"]:
            print(f"   경고: {w}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
