@echo off
chcp 65001 >nul
pushd "%~dp0"

if exist "..\.venv\Scripts\pythonw.exe" (
    start "" "..\.venv\Scripts\pythonw.exe" "main.py"
    popd
    exit /b 0
)

if not exist ".venv\Scripts\pythonw.exe" (
    python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

start "" ".venv\Scripts\pythonw.exe" "main.py"
popd
exit /b 0
