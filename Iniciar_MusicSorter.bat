@echo off
chcp 65001 >nul
pushd "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    echo [MusicSorter] Ambiente virtual nao encontrado. Criando .venv e instalando dependencias...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERRO] Falha ao criar o ambiente virtual Python.
        pause
        popd
        exit /b 1
    )
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERRO] Falha ao instalar as dependencias de requirements.txt.
        pause
        popd
        exit /b 1
    )
)

start "" ".venv\Scripts\pythonw.exe" "main.py"
popd
exit /b 0
