@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo   Inventor Tracker  -  Vue + FastAPI
echo ============================================
echo.

if not exist ".venv\" (
    echo [1/3] 가상환경 생성 중...
    python -m venv .venv
    if errorlevel 1 (
        echo.
        echo [오류] Python을 찾을 수 없습니다. python.org 에서 설치 후 다시 실행하세요.
        pause
        exit /b 1
    )
    echo [2/3] 패키지 설치 중... ^(1~2분 소요^)
    call .venv\Scripts\activate.bat
    python -m pip install --upgrade pip -q
    pip install -r requirements.txt -q
) else (
    echo [1/3] 가상환경 확인됨
    echo [2/3] 패키지 확인됨
    call .venv\Scripts\activate.bat
)

echo [3/3] 서버 시작
echo.
echo    브라우저에서 http://127.0.0.1:8000  접속
echo    종료하려면 이 창에서 Ctrl+C
echo.

start "" http://127.0.0.1:8000
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

pause
