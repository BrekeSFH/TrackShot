@echo off
rem Arranca Trackshot en la bandeja. Crea el entorno la primera vez.
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    echo Preparando el entorno por primera vez...
    python -m venv .venv || goto :error
    ".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet || goto :error
)

start "" ".venv\Scripts\pythonw.exe" -m trackshot
exit /b 0

:error
echo.
echo No se pudo preparar el entorno. Revisa que Python este instalado.
pause
exit /b 1
