@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo [ETF Analyzer Pro] 설치를 시작합니다.

where py >nul 2>nul
if %errorlevel%==0 (set PY=py -3) else (set PY=python)
%PY% -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>nul
if errorlevel 1 (
  echo [오류] Python 3.10 이상이 필요합니다.
  echo   https://www.python.org/downloads/windows/ 에서 설치하고 "Add python.exe to PATH"를 체크하세요.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo 가상환경을 만듭니다...
  %PY% -m venv .venv || (echo [오류] 가상환경 생성 실패 & pause & exit /b 1)
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo [오류] 패키지 설치 실패 - 인터넷 연결을 확인하세요 & pause & exit /b 1)

echo.
echo 설치가 끝났습니다. 실행.cmd 를 더블클릭하세요.
pause
