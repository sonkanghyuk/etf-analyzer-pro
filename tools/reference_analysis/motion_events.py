"""영상의 모든 화면 변화를 30fps 프레임 단위로 찾아 유형·길이·방향·이징을 분류한다.

입력: decode 단계에서 만든 <W>/<id>.gray.raw (240x135 gray8, 전체 프레임)
출력: <W>/<id>.events.json  [{f0,f1,dur,kind,dir,area,bbox,screen,curve,...}]

방법: 정지 화면 사이의 '움직임 묶음'을 찾고, 시작 화면 I 와 끝 화면 F 를 기준으로 픽셀별 진행도 p=(x-I)/(F-I) 를 구한다.
- 1프레임에 끝나면 cut
- 진행도가 화면 전체에서 고르면 fade(디졸브/페이드), 좌우·상하 좌표와 상관이 높으면 wipe(방향), 그 외 move(확대·이동·성장)
자막 바·로고 영역은 제외한다.
"""
import json
import sys

import numpy as np

W0, H0 = 240, 135
SUB = (slice(117, 131), slice(33, 207))   # 자막 바 (1080p y950~1034, x280~1638)
LOGO = (slice(3, 20), slice(204, 239))


def load(path):
    n = np.memmap(path, dtype=np.uint8, mode="r").size // (W0 * H0)
    return np.memmap(path, dtype=np.uint8, mode="r", shape=(n, H0, W0))


def mask():
    m = np.ones((H0, W0), bool)
    m[SUB] = False
    m[LOGO] = False
    return m


def frame_diffs(g, m, step=4000):
    n = len(g)
    d = np.zeros(n, np.float32)      # 평균 변화
    a = np.zeros(n, np.float32)      # 바뀐 픽셀 비율(>10)
    for s in range(1, n, step):
        e = min(n, s + step)
        x = g[s - 1:e].astype(np.int16)
        q = np.abs(np.diff(x, axis=0))[:, m]
        d[s:e] = q.mean(1)
        a[s:e] = (q > 10).mean(1)
    return d, a


def analyse(g, m, d, a, quiet=0.0012, gap=3, max_len=75):
    n = len(g)
    active = a > quiet
    ev, i = [], 1
    while i < n:
        if not active[i]:
            i += 1
            continue
        j = i
        last = i
        while j < n and j - last <= gap:
            if active[j]:
                last = j
            j += 1
        ev.append((i, last))
        i = last + 1
    out = []
    ys, xs = np.mgrid[0:H0, 0:W0]
    for f0, f1 in ev:
        dur = f1 - f0 + 1
        I = g[max(0, f0 - 1)].astype(np.float32)
        F = g[min(n - 1, f1)].astype(np.float32)
        D = F - I
        ch = (np.abs(D) > 12) & m
        area = float(ch.mean())
        rec = {"f0": int(f0), "f1": int(f1), "dur": int(dur), "area": round(area, 4), "peak": round(float(a[f0:f1 + 1].max()), 3)}
        if area < 0.0004:
            rec["kind"] = "transient"
            out.append(rec)
            continue
        yy, xx = np.where(ch)
        rec["bbox"] = [int(xx.min() * 8), int(yy.min() * 8), int((xx.max() + 1) * 8), int((yy.max() + 1) * 8)]
        if dur == 1:
            rec["kind"] = "cut"
            out.append(rec)
            continue
        if dur > max_len:
            rec["kind"] = "footage"
            out.append(rec)
            continue
        idx = range(f0, f1 + 1)
        P = np.stack([(g[k].astype(np.float32)[ch] - I[ch]) / D[ch] for k in idx])
        P = np.clip(P, -0.5, 1.5)
        curve = P.mean(1)
        rec["curve"] = [round(float(v), 3) for v in curve]
        # 한 프레임에 대부분(>85%) 끝나면 컷 + 미세 움직임
        jump = np.diff(np.concatenate([[0], curve]))
        if jump.max() > 0.85:
            rec["kind"] = "cut"
            rec["cut_at"] = int(f0 + int(jump.argmax()))
            out.append(rec)
            continue
        # 픽셀별 50% 도달 시각
        t50 = np.argmax(P >= 0.5, axis=0).astype(np.float32)
        spread = float(np.percentile(t50, 90) - np.percentile(t50, 10))
        cx = np.corrcoef(xx, t50)[0, 1] if t50.std() > 0 else 0
        cy = np.corrcoef(yy, t50)[0, 1] if t50.std() > 0 else 0
        rec.update({"spread": round(spread, 1), "cx": round(float(np.nan_to_num(cx)), 2), "cy": round(float(np.nan_to_num(cy)), 2)})
        mid = int(np.argmin(np.abs(curve - 0.5)))
        rec["mid_std"] = round(float(P[mid].std()), 3)
        if spread <= max(1.0, 0.18 * dur) and P[mid].std() < 0.33:
            rec["kind"] = "fade"
        elif abs(rec["cx"]) > 0.75 and abs(rec["cx"]) >= abs(rec["cy"]):
            rec["kind"], rec["dir"] = "wipe", ("LR" if rec["cx"] > 0 else "RL")
        elif abs(rec["cy"]) > 0.75:
            rec["kind"], rec["dir"] = "wipe", ("TB" if rec["cy"] > 0 else "BT")
        else:
            rec["kind"] = "move"
        out.append(rec)
    return out


def main():
    wd, vid = sys.argv[1], sys.argv[2]
    g = load(f"{wd}/{vid}.gray.raw")
    m = mask()
    d, a = frame_diffs(g, m)
    np.savez_compressed(f"{wd}/{vid}.diff.npz", d=d, a=a)
    ev = analyse(g, m, d, a)
    json.dump({"frames": len(g), "events": ev}, open(f"{wd}/{vid}.events.json", "w"))
    from collections import Counter
    print(vid, "frames", len(g), "events", len(ev), dict(Counter(e["kind"] for e in ev)))


if __name__ == "__main__":
    main()
