@echo off
REM Vireon-INTEL Windows build: desktop DLLs/exe + native DLL + Python dist.
REM Requires: .NET 8 SDK (dotnet) and MinGW-w64 gcc (for vireon_native.dll).
setlocal
echo ===============================================
echo   Vireon-INTEL - Windows Build
echo ===============================================

REM --- 1. Build native vireon_native.dll ---
echo [1/3] Building native library (vireon_native.dll)...
call native\build_native.bat
if errorlevel 1 (
    echo [WARN] Native DLL build skipped; Python fallback will be used.
)

REM --- 2. Build .NET desktop solution (real DLLs + exe) ---
echo [2/3] Building .NET desktop solution...
where dotnet >nul 2>&1
if %errorlevel%==0 (
    dotnet build VireonIntel.sln -c Release
    if errorlevel 1 ( echo [ERROR] .NET build failed. & pause & exit /b 1 )
    echo [OK] Desktop built: VireonIntel.Core.dll / Services.dll / Desktop.exe
) else (
    echo [WARN] dotnet not found. Install .NET 8 SDK to build the desktop client.
    echo        The Python web app does not require it.
)

REM --- 3. Build Python distribution (CD folder + zip) ---
echo [3/3] Building Python CD distribution...
python build_dist.py
if errorlevel 1 (
    echo [ERROR] Python distribution build failed.
    pause & exit /b 1
)
echo [OK] CD distribution built under dist\.

echo.
echo Build complete. See dist\vireon-intel-1.0.2\QUICKSTART.txt
pause
endlocal
