"""글꼴 준비 — 저장소에 넣지 않는 무료 글꼴(SB 어그로 B, 에스코어 드림 3 Light)을 처음 한 번 내려받는다.

Pretendard(OFL)는 fonts/ 에 들어 있다. 에스코어 드림 8 Heavy(SCDream8.otf)를 PC에 설치하면 그것을 먼저 쓴다.
"""
from __future__ import annotations

import hashlib
import io
import tarfile
import urllib.request

from .brand import PKG, _find, font, font_path

NPM = "https://registry.npmjs.org/@noonnu"
FILES = {
    "sbaggrob-normal.woff": (f"{NPM}/sb-aggro-b/-/sb-aggro-b-0.1.0.tgz", "2aaa53a12066f3174ddbe2bc1e57726bd4b248114d226a4b21bbb5008f658e99"),
    "s-coredream-3light-normal.woff": (f"{NPM}/s-core-dream-3-light/-/s-core-dream-3-light-0.1.0.tgz", "14c2bdc5882226f3f9f3cd023f63ed3bc96899af21006a825f91e4344e893df8"),
}


def ensure(log=print) -> list[str]:
    """없는 글꼴을 받아 fonts/ 에 둔다. 실패해도 멈추지 않고 대체 글꼴로 그린다. 못 받은 이름 목록을 돌려준다."""
    missing = []
    for name, (url, sha) in FILES.items():
        if _find(name):
            continue
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                data = r.read()
            with tarfile.open(fileobj=io.BytesIO(data)) as t:
                body = next(t.extractfile(m).read() for m in t.getmembers() if m.name.endswith("/" + name))
            if hashlib.sha256(body).hexdigest() != sha:
                raise ValueError("파일 내용이 예상과 다릅니다")
            (PKG / "fonts").mkdir(exist_ok=True)
            (PKG / "fonts" / name).write_bytes(body)
            log(f"글꼴 받음: {name}")
        except Exception as e:  # 네트워크가 없어도 편집은 계속한다
            missing.append(name)
            log(f"글꼴 {name} 을(를) 받지 못했습니다({e}). 비슷한 글꼴로 대신 그립니다.")
    if len(missing) < len(FILES):
        _find.cache_clear(), font_path.cache_clear(), font.cache_clear()
    return missing
