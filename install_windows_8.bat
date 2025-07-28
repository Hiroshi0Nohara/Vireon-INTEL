
@echo off
echo ===============================================
echo    Vireon-INTEL Windows 8.1 Installation
echo ===============================================
echo.
echo This installer is optimized for Windows 8.1
echo with older hardware (i5 3rd gen).
echo.

REM Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH
    echo.
    echo For Windows 8.1, please install Python 3.11 (NOT 3.13)
    echo Download from: https://www.python.org/downloads/release/python-3118/
    echo Make sure to check "Add Python to PATH" during installation
    pause
    exit /b 1
)

echo ✓ Python found
echo.

REM Check Python version compatibility
for /f "tokens=2" %%i in ('python --version') do set PYTHON_VERSION=%%i
echo Python version: %PYTHON_VERSION%

echo %PYTHON_VERSION% | findstr /r "3\.13" >nul
if not errorlevel 1 (
    echo.
    echo WARNING: Python 3.13 detected!
    echo Python 3.13 has compatibility issues on Windows 8.1
    echo Please install Python 3.11 instead for better compatibility
    echo.
    echo Continue anyway? Press any key or Ctrl+C to cancel
    pause
)

REM Upgrade pip first
echo Upgrading pip...
python -m pip install --upgrade pip --user --no-warn-script-location

echo ✓ Pip upgraded
echo.

REM Install basic requirements only
echo Installing core dependencies...
python -m pip install --user --no-warn-script-location flask==2.3.3 requests==2.31.0 beautifulsoup4==4.12.2

echo Installing networking packages...
python -m pip install --user --no-warn-script-location pysocks==1.7.1 dnspython==2.4.2

echo Installing utilities...
python -m pip install --user --no-warn-script-location python-dotenv==1.0.0 colorama==0.4.6 psutil==5.9.6

echo Installing text processing...
python -m pip install --user --no-warn-script-location chardet==5.2.0 python-magic-bin==0.4.14

echo.
echo ✓ Core dependencies installed successfully
echo.

REM Create necessary directories
echo Creating application directories...
if not exist "data" mkdir data
if not exist "logs" mkdir logs  
if not exist "reports" mkdir reports
if not exist "screenshots" mkdir screenshots
if not exist "temp" mkdir temp

echo ✓ Directories created
echo.

REM Check for Tor installation
echo Checking Tor installation...
tor --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo WARNING: Tor is not installed or not in PATH
    echo.
    echo To install Tor on Windows 8.1:
    echo 1. Download Tor Browser from: https://www.torproject.org/download/
    echo 2. Extract and find tor.exe in the Browser\TorBrowser\Tor folder
    echo 3. Add that folder to your system PATH
    echo.
    echo The application will work but Tor features will be limited.
    echo.
) else (
    echo ✓ Tor found and ready
)

echo.
echo ===============================================
echo        Installation Complete!
echo ===============================================
echo.
echo To run Vireon-INTEL:
echo   python main.py
echo.
echo To access the web interface:
echo   Open your browser to: http://localhost:5000
echo.
echo Note: This installation uses minimal dependencies
echo optimized for Windows 8.1 and older hardware.
echo.
echo Press any key to exit...
pause >nul
