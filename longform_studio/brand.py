"""brand.yaml 로드, 폰트 찾기, 색 변환."""
from __future__ import annotations

import functools
import os
from pathlib import Path

import yaml
from PIL import ImageFont

PKG = Path(__file__).resolve().parent
ROOT = PKG.parent
FONT_DIRS = [PKG / "fonts", ROOT / "johnber_shorts_studio" / "fonts",
             Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
             Path.home() / "AppData/Local/Microsoft/Windows/Fonts",
             Path("/usr/share/fonts"), Path.home() / "Library/Fonts", Path("/Library/Fonts")]


@functools.lru_cache(maxsize=1)
def brand() -> dict:
    b = yaml.safe_load((PKG / "brand.yaml").read_text(encoding="utf-8"))
    if b.get("color_convention") == "kr":
        b["colors"]["up"], b["colors"]["down"] = b["colors"]["up_kr"], b["colors"]["down_kr"]
    return b


def set_convention(conv: str | None) -> None:
    if conv and conv != brand().get("color_convention"):
        b = brand()
        c = b["colors"]
        if conv == "kr":
            c["up"], c["down"] = c["up_kr"], c["down_kr"]
        b["color_convention"] = conv


def color(name) -> tuple[int, int, int]:
    if isinstance(name, tuple):
        return name[:3]
    h = brand()["colors"].get(name, {"white": "#FFFFFF", "black": "#000000"}.get(name, name)).lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


@functools.lru_cache(maxsize=None)
def _find(name: str) -> Path | None:
    for d in FONT_DIRS:
        if d.is_dir():
            hits = d.rglob(name) if d.name in ("fonts", "Fonts") and len(str(d)) < 40 else [d / name]
            for p in hits:
                if p.is_file():
                    return p
    return None


@functools.lru_cache(maxsize=None)
def font_path(role: str) -> Path:
    for name in brand()["fonts"][role]["files"]:
        p = _find(name)
        if p:
            return p
    raise FileNotFoundError(f"{role} 폰트를 찾지 못했습니다: {brand()['fonts'][role]['files']}")


@functools.lru_cache(maxsize=None)
def font(role: str, px: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(font_path(role)), px)


@functools.lru_cache(maxsize=None)
def embolden(role: str) -> float:
    """획 두께 보정값(글자 크기 대비). 얇은 굵기만 있을 때 굵은 굵기처럼 보이게 한다."""
    return float(brand()["fonts"][role].get("embolden", {}).get(font_path(role).name, 0))


@functools.lru_cache(maxsize=None)
def ass_font(role: str = "subtitle", px: int | None = None) -> dict:
    """libass 용 글꼴 이름·크기. libass는 크기를 OS/2 win ascent+descent 기준으로 잡으므로 실제 글자 px로 환산한다."""
    from fontTools.ttLib import TTFont
    p = font_path(role)
    f = TTFont(str(p), fontNumber=0, lazy=True)
    fam = f["name"].getDebugName(16) or f["name"].getDebugName(1)
    os2 = f["OS/2"]
    ratio = (os2.usWinAscent + os2.usWinDescent) / f["head"].unitsPerEm
    spec = brand()["fonts"][role]
    px = px or spec["px"]
    out = {"name": fam, "bold": 1 if os2.usWeightClass >= 600 else 0, "size": round(px * ratio, 1),
           "outline": spec.get("outline", 0), "spacing": round(px * spec.get("track", 0), 2)}
    f.close()
    return out
