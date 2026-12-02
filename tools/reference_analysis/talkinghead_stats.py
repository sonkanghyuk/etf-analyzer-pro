"""토킹헤드형 레퍼런스의 화면 유형·전환·펀치인(줌) 주기를 스토리보드 프레임으로 계산한다.

사용: python -I talkinghead_stats.py <storyboard 폴더> [영상ID ...]
유형(휴리스틱):
  aroll     밝은 회색 벽(가운데 밝고 모서리 어두운 비네팅) + 가운데 인물
  pip       어두운 배경 + 오른쪽 위 밝은 세로 박스(x 75~97%, y 14~70%)
  dark      어두운 전체 화면 그래픽(다이어그램·키네틱·챕터 카드)
  parchment 베이지(양피지·지도) 화면
  broll     그 외(실사 B-roll·외부 영상)
펀치인: A-roll 프레임의 머리 꼭대기 y와 머리 폭으로 줌 단계를 추정, 연속 A-roll 사이 폭이 4% 이상 변하면 줌 변경으로 센다.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def classify(a):
    h, w, _ = a.shape
    Y = a.mean(2)
    r, g, b = a[..., 0].mean(), a[..., 1].mean(), a[..., 2].mean()
    centre = Y[int(h * .05):int(h * .3), int(w * .3):int(w * .7)].mean()
    corner = np.concatenate([Y[:int(h * .15), :int(w * .08)].ravel(), Y[:int(h * .15), -int(w * .08):].ravel()]).mean()
    pipbox = Y[int(h * .16):int(h * .68), int(w * .76):int(w * .96)].mean()
    left = Y[int(h * .1):int(h * .85), :int(w * .7)].mean()
    if pipbox > 120 and left < 70:
        return "pip"
    if r > g + 8 and g > b + 15 and Y.mean() > 90:
        return "parchment"
    if Y.mean() < 45:
        return "dark"
    if 110 < centre < 230 and abs(r - b) < 25 and centre > corner:
        return "aroll"
    return "broll"


def head_metrics(a):
    """머리 꼭대기 y(비율)와 머리 폭(비율). 가운데 40% 열에서 어두운 머리카락을 찾는다."""
    h, w, _ = a.shape
    Y = a.mean(2)
    c0, c1 = int(w * .3), int(w * .7)
    dark = Y[:, c0:c1] < 70
    rows = [y for y in range(int(h * .02), int(h * .6)) if dark[y].sum() >= max(3, w // 80)]
    if not rows:
        return None
    top = rows[0]
    yy = min(h - 1, top + int(h * .07))
    xs = np.where(dark[yy])[0]
    if len(xs) < 3:
        return None
    return top / h, (xs[-1] - xs[0]) / w


def main():
    root = Path(sys.argv[1])
    meta = json.loads((root / "meta.json").read_text())
    ids = sys.argv[2:] or list(meta)
    out = {}
    for vid in ids:
        m = meta[vid]
        files = sorted((root / vid).glob("sb_*.jpg"))
        frames = [np.asarray(Image.open(p).convert("RGB")).astype(float) for p in files]
        types = [classify(a) for a in frames]
        iv = m["interval_s"]
        # 구간(같은 유형 연속)
        segs, cur, start = [], types[0], 0
        for i, t in enumerate(types[1:], 1):
            if t != cur:
                segs.append((cur, start * iv, i * iv))
                cur, start = t, i
        segs.append((cur, start * iv, len(types) * iv))
        # A-roll 줌 단계
        zoom_changes, widths = 0, []
        prev = None
        for i, (a, t) in enumerate(zip(frames, types)):
            if t != "aroll":
                prev = None
                continue
            hm = head_metrics(a)
            if hm is None:
                continue
            widths.append(hm[1])
            if prev is not None and abs(hm[1] - prev[1]) / prev[1] > 0.04 and abs(hm[0] - prev[0]) > 0.015:
                zoom_changes += 1
            prev = hm
        aroll_runs = [e - s for t, s, e in segs if t == "aroll"]
        cnt = {k: types.count(k) for k in sorted(set(types))}
        out[vid] = {
            "interval_s": round(iv, 2), "frames": len(types),
            "type_ratio": {k: round(v / len(types), 3) for k, v in cnt.items()},
            "segments": len(segs), "mean_segment_s": round(m["duration"] / len(segs), 1),
            "aroll_run_s(median/max)": [round(float(np.median(aroll_runs)), 1) if aroll_runs else None,
                                       round(max(aroll_runs), 1) if aroll_runs else None],
            "aroll_zoom_changes": zoom_changes,
            "aroll_head_width(p10/p50/p90)": [round(float(np.percentile(widths, q)), 3) for q in (10, 50, 90)] if widths else None,
            "timeline": [[t, round(s, 1), round(e, 1)] for t, s, e in segs],
        }
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
