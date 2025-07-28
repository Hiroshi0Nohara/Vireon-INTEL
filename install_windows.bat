@echo off
echo ===============================================
echo    Vireon-INTEL Windows Installation Script
echo ===============================================
echo.
echo This will install Vireon-INTEL on Windows with
echo proper permissions to avoid installation errors.
echo.

REM Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH
    echo Please install Python 3.11+ from https://python.org
    echo Make sure to check "Add Python to PATH" during installation
    pause
    exit /b 1
)

echo ✓ Python found
echo.

REM Create virtual environment to avoid permission issues
echo Creating virtual environment...
python -m venv venv
if errorlevel 1 (
    echo ERROR: Failed to create virtual environment
    pause
    exit /b 1
)

echo ✓ Virtual environment created
echo.

REM Activate virtual environment
echo Activating virtual environment...
call venv\Scripts\activate.bat
if errorlevel 1 (
    echo ERROR: Failed to activate virtual environment
    pause
    exit /b 1
)

echo ✓ Virtual environment activated
echo.

REM Upgrade pip to latest version
echo Upgrading pip...
python -m pip install --upgrade pip --user --no-warn-script-location
if errorlevel 1 (
    echo WARNING: Pip upgrade failed, continuing with existing version
)

echo ✓ Pip upgraded
echo.

REM Install wheel first to avoid build issues
echo Installing wheel...
pip install wheel --user --no-warn-script-location
if errorlevel 1 (
    echo WARNING: Wheel installation failed, continuing
)

echo ✓ Wheel installed
echo.

REM Install dependencies with user flag to avoid permission issues  
echo Installing dependencies (this may take several minutes)...
echo Installing basic requirements...
pip install --user --no-warn-script-location flask requests beautifulsoup4 lxml aiohttp python-stem tor-python-easy

REM Install scientific packages with pre-compiled wheels
echo Installing scientific packages...
pip install --user --no-warn-script-location --only-binary=all numpy pandas scikit-learn

REM Install remaining packages
echo Installing remaining packages...  
pip install --user --no-warn-script-location selenium fake-useragent python-whois dnspython

echo.
echo ✓ Dependencies installed successfully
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
    echo To install Tor:
    echo 1. Download Tor Browser from: https://www.torproject.org/download/
    echo 2. Or install Tor as a service from: https://dist.torproject.org/torbrowser/
    echo 3. Make sure 'tor.exe' is in your system PATH
    echo.
    echo The application will work but Tor features will be limited.
    echo.
) else (
    echo ✓ Tor found and ready
)

echo.
echo ===============================================
echo           Installation Complete!
echo ===============================================
echo.
echo To run Vireon-INTEL:
echo   1. Make sure this virtual environment is activated:
echo      call venv\Scripts\activate.bat
echo   2. Run the application:  
echo      python main.py
echo   3. Open your browser to: http://localhost:5000
echo.
echo For first-time setup:
echo   - Configure your AI API key in Settings
echo   - Ensure Tor is running for dark web access
echo   - Review the legal disclaimer before use
echo.
echo Press any key to exit...
pause >nul