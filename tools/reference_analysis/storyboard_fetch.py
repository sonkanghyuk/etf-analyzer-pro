"""yt-dlp info.json 의 스토리보드(가장 큰 해상도)를 받아 타임스탬프가 붙은 개별 프레임으로 자른다.
고해상도 자동 프레임(maxres1~3)과 썸네일(maxresdefault)도 함께 받는다.

YouTube가 영상 본편을 막는 환경(클라우드 등)에서도 i.ytimg.com 만 열려 있으면 동작한다.

사용: python -I storyboard_fetch.py <info.json ...> --out <폴더>
결과: <out>/storyboard/<id>/sb_0000_t00m00s.jpg ..., <out>/hires/<id>_maxres{1,2,3,default}.jpg,
      <out>/storyboard/meta.json ({id: {interval_s, frames, duration, size}})
"""
from __future__ import annotations

import argparse
import io
import json
import subprocess
from pathlib import Path

from PIL import Image


def best_storyboard(info: dict) -> dict:
    sbs = [f for f in info["formats"] if f.get("format_id", "").startswith("sb")]
    return max(sbs, key=lambda f: (f["width"] * f["height"], -1 / f["fps"]))


def fetch(url: str) -> bytes:
    return subprocess.run(["curl", "-sfL", url], capture_output=True, check=True).stdout


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("infos", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    meta_path = out / "storyboard" / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    (out / "hires").mkdir(parents=True, exist_ok=True)
    for p in a.infos:
        info = json.loads(Path(p).read_text(encoding="utf-8"))
        vid, dur = info["id"], float(info["duration"])
        sb = best_storyboard(info)
        interval, w, h, cols, rows = 1 / sb["fps"], sb["width"], sb["height"], sb["columns"], sb["rows"]
        d = out / "storyboard" / vid
        d.mkdir(parents=True, exist_ok=True)
        idx = 0
        for frag in sb["fragments"]:
            sheet = Image.open(io.BytesIO(fetch(frag["url"]))).convert("RGB")
            n = min(cols * rows, round(frag.get("duration", interval * cols * rows) / interval))
            for k in range(n):
                t = idx * interval
                if t > dur:
                    break
                r, c = divmod(k, cols)
                tile = sheet.crop((c * w, r * h, c * w + w, r * h + h))
                tile.save(d / f"sb_{idx:04d}_t{int(t // 60):02d}m{int(t % 60):02d}s.jpg", quality=92)
                idx += 1
        meta[vid] = {"interval_s": interval, "frames": idx, "duration": dur, "size": [w, h]}
        for name in ("maxres1", "maxres2", "maxres3", "maxresdefault"):
            try:
                (out / "hires" / f"{vid}_{name}.jpg").write_bytes(fetch(f"https://i.ytimg.com/vi/{vid}/{name}.jpg"))
            except subprocess.CalledProcessError:
                pass
        print(vid, meta[vid])
    meta_path.write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
