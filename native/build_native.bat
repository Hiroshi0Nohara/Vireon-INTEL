@echo off
REM Build vireon_native.dll for Windows.
REM Requires MinGW-w64 gcc (https://www.mingw-w64.org/) or MSVC cl.
echo Building vireon_native.dll ...
REM Prefer MinGW gcc; fall back to MSVC cl.
where gcc >nul 2>&1
if %errorlevel%==0 (
    gcc -O2 -shared -o vireon_native.dll vireon_native.c
    echo Built vireon_native.dll
    exit /b 0
)
where cl >nul 2>&1
if %errorlevel%==0 (
    cl /O2 /LD vireon_native.c /Fe:vireon_native.dll
    echo Built vireon_native.dll (MSVC)
    exit /b 0
)
echo [ERROR] No C compiler found. Install MinGW-w64 gcc or MSVC, then re-run.
pause
exit /b 1
