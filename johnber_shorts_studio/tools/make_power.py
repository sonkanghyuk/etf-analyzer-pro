"""파워스타일 쇼츠 만들기(기존 쇼츠·릴스와 별도 경로).

python tools/make_power.py 계획.json --out 출력폴더 [--only 01] [--preview]

계획 파일 형식과 스타일 설명: docs/POWER_STYLE.md
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("JSS_DATA_DIR", tempfile.mkdtemp(prefix="jss_power_"))


def main() -> int:
    ap = argparse.ArgumentParser(description="내 영상 → 파워스타일 쇼츠(1080×1920, 제목 2줄 + 15:14 영상 상자)")
    ap.add_argument("plan", type=Path)
    ap.add_argument("--out", type=Path, default=None, help="기본값: 계획 파일 옆 power_out/")
    ap.add_argument("--only", action="append", default=[], help="이 id의 영상만 만들기(여러 번 지정 가능)")
    ap.add_argument("--preview", action="store_true", help="540×960 빠른 미리보기")
    a = ap.parse_args()

    from app import power
    from app.errors import StudioError

    try:
        plan = power.load_plan(a.plan)
    except (power.PowerPlanError, OSError) as e:
        print(f"계획 파일을 읽지 못했습니다: {e}")
        return 1
    out = a.out or a.plan.parent / "power_out"
    out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for video in plan["videos"]:
        if a.only and str(video.get("id")) not in a.only:
            continue
        print(f"\n== 파워스타일 {video.get('id')} 렌더링 중…")
        try:
            res = power.build_video(plan, video, out, preview=a.preview)
        except (power.PowerPlanError, StudioError) as e:
            failed += 1
            print(f"   실패: {e}")
            continue
        st = res["stats"]
        print(f"   폴더: {res['dir']}  ({res['duration_s']:.1f}s, 장면 {st['shots']}개·평균 {st['shot_avg_s']:.2f}s, 자막 {st['captions']}개)")
        for q in res["qa"]:
            print(f"   [{q['status']:5}] {q['check']} — {q['detail'][:120]}")
        for w in res["warnings"]:
            print(f"   경고: {w}")
        for adj in res.get("adjustments") or []:
            print(f"   자동 보정: {adj}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
