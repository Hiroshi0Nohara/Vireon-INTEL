@echo off
REM Build the Vireon-INTEL v3 edge runtime (Rust) on Windows.
REM Requires: Rust toolchain. Install via https://rustup.rs
cd /d "%~dp0v3"
echo Building vireon_v3 (release)...
cargo build --release
if errorlevel 1 ( echo [ERROR] cargo build failed. & pause & exit /b 1 )
echo.
echo Built: target\release\vireon_v3.dll  and  vireon_v3_cli.exe
echo.
echo Sanity check:
target\release\vireon_v3_cli.exe validate aaaqeayeaudaocajbifqydiob4ibceqtcqkrmfyydenbwha5dyp3kead.onion
pause
