@echo off
echo Vireon-INTEL - Launcher (Windows)
if not exist "venv\Scripts\activate.bat" (
    echo [ERROR] Run install_windows.bat first. & pause & exit /b 1
)
call venv\Scripts\activate.bat
if "%HOST%"=="" set HOST=0.0.0.0
if "%PORT%"=="" set PORT=5000
echo Starting Vireon-INTEL on %HOST%:%PORT%  (http://localhost:%PORT%)
python main.py --host %HOST% --port %PORT%
pause
