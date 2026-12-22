"""ETF Analyzer Pro를 내 PC에서 실행한다(127.0.0.1에서만 접속 가능).

이미 켜져 있으면 새로 띄우지 않고 브라우저만 연다. --no-browser: 브라우저를 열지 않는다.
"""
from __future__ import annotations

import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 8601  # Streamlit 기본 포트(8501)를 쓰는 다른 앱과 겹치지 않게 따로 둔다.
URL = f"http://{HOST}:{PORT}/"


def is_running() -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(URL + "_stcore/health", timeout=3) as r:
            return r.read().strip() == b"ok"
    except OSError:
        return False


def open_when_ready() -> None:
    for _ in range(120):
        if is_running():
            webbrowser.open(URL)
            return
        time.sleep(0.5)


def main() -> int:
    browser = "--no-browser" not in sys.argv
    if is_running():
        print(f"이미 실행 중입니다: {URL}")
        if browser:
            webbrowser.open(URL)
        return 0
    print(f"ETF Analyzer Pro 실행: {URL}\n종료하려면 이 창에서 Ctrl+C\n")
    if browser:
        threading.Thread(target=open_when_ready, daemon=True).start()
    return subprocess.call(
        [sys.executable, "-m", "streamlit", "run", str(ROOT / "app.py"),
         "--server.address", HOST, "--server.port", str(PORT), "--server.headless", "true"],
        cwd=ROOT,
    )


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
