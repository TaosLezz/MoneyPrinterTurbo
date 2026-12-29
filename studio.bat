@echo off
rem Studio launcher for Windows. Run from anywhere: the script moves to its own folder.
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo Chưa có môi trường Python của dự án ^(.venv^).
    echo Mở PowerShell trong thư mục này và chạy: uv sync --frozen
    echo Xem hướng dẫn đầy đủ trong docs\migration\WINDOWS_HANDOFF.md
    pause
    exit /b 1
)
"%PY%" -X utf8 -m app.studio.launcher %*
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" (
    echo.
    echo Studio dừng với mã %CODE%. Xem nhật ký trong thư mục storage\studio.
    pause
)
exit /b %CODE%
