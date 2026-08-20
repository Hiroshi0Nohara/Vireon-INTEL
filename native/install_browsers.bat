@echo off
REM Vireon-INTEL browser install helper (Windows).
REM Installs Playwright Chromium (Python) and Puppeteer (Node).
setlocal
cd /d "%~dp0.."

echo === [1/2] Playwright (Python) Chromium ===
call venv\Scripts\activate.bat
python -m playwright install chromium
if errorlevel 1 echo WARN: playwright chromium download failed - static fallback remains active

echo.
echo === [2/2] Puppeteer (Node) ===
where node >nul 2>&1
if %errorlevel%==0 (
    if not exist browser_node\node_modules\puppeteer (
        mkdir browser_node 2>nul
        cd browser_node
        call npm init -y >nul 2>&1
        call npm install puppeteer
        cd ..
    ) else (
        echo Puppeteer already installed
    )
) else (
    echo WARN: node/npm not found - skipping Puppeteer
)

echo.
echo Browser setup complete.
endlocal
pause
