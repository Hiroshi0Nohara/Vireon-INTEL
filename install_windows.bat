@echo off
setlocal enabledelayedexpansion
echo ===============================================
echo    Vireon-INTEL - Windows Installation
echo ===============================================
echo.
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Install Python 3.11+ with "Add to PATH".
    pause & exit /b 1
)
echo [OK] Python found.
echo.
if not exist "venv" (
    echo Creating virtual environment...
    python -m venv venv
    if errorlevel 1 ( echo [ERROR] venv failed. & pause & exit /b 1 )
)
call venv\Scripts\activate.bat
python -m pip install --upgrade pip
echo Installing dependencies (into the venv)...
pip install -r requirements_windows.txt
pip install --only-binary=all numpy pandas
echo Building native DLL...
call native\build_native.bat
for %%d in (data logs reports screenshots temp) do if not exist "%%d" mkdir "%%d"
echo.
echo Installation complete. Run: run_windows.bat
echo Verify: python verify_install.py
pause
endlocal
