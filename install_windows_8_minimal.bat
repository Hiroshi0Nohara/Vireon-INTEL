
@echo off
echo ===============================================
echo    Vireon-INTEL Windows 8.1 Minimal Install
echo ===============================================
echo.
echo This installer uses only verified compatible packages
echo for Windows 8.1 with Python 3.11.8
echo.

REM Check Python version
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found!
    echo.
    echo Please install Python 3.11.8 from:
    echo https://www.python.org/downloads/release/python-3118/
    echo.
    echo Make sure to check "Add Python to PATH"
    pause
    exit /b 1
)

echo Checking Python version compatibility...
for /f "tokens=2" %%i in ('python --version') do set PYTHON_VERSION=%%i
echo Found Python version: %PYTHON_VERSION%

REM Check if version is 3.11.x
echo %PYTHON_VERSION% | findstr /r "3\.11\." >nul
if errorlevel 1 (
    echo.
    echo WARNING: Python 3.11.x recommended for best compatibility
    echo Current version: %PYTHON_VERSION%
    echo.
    echo Continue anyway? Press any key or Ctrl+C to cancel
    pause
)

echo.
echo Upgrading pip...
python -m pip install --upgrade pip --user --no-warn-script-location

echo.
echo Installing essential packages...
echo.

echo [1/10] Installing Flask web framework...
python -m pip install --user --no-warn-script-location flask==2.3.3 flask-cors==4.0.0 werkzeug==2.3.7 jinja2==3.1.2

echo [2/10] Installing HTTP and web scraping...
python -m pip install --user --no-warn-script-location requests==2.31.0 beautifulsoup4==4.12.2 urllib3==1.26.18

echo [3/10] Installing Tor integration...
python -m pip install --user --no-warn-script-location pysocks==1.7.1 stem==1.8.2

echo [4/10] Installing configuration tools...
python -m pip install --user --no-warn-script-location python-dotenv==1.0.0 pyyaml==6.0.1

echo [5/10] Installing logging tools...
python -m pip install --user --no-warn-script-location colorama==0.4.6 python-json-logger==2.0.7

echo [6/10] Installing text processing...
python -m pip install --user --no-warn-script-location chardet==5.2.0 python-magic-bin==0.4.14

echo [7/10] Installing network tools...
python -m pip install --user --no-warn-script-location dnspython==2.4.2 validators==0.22.0

echo [8/10] Installing system utilities...
python -m pip install --user --no-warn-script-location psutil==5.9.6 tqdm==4.66.1 click==8.1.7

echo [9/10] Installing security tools...
python -m pip install --user --no-warn-script-location cryptography==41.0.7

echo [10/10] Creating directories...
if not exist "data" mkdir data
if not exist "logs" mkdir logs
if not exist "reports" mkdir reports
if not exist "screenshots" mkdir screenshots
if not exist "temp" mkdir temp

echo.
echo ===============================================
echo        Installation Complete!
echo ===============================================
echo.
echo Core system installed successfully.
echo.
echo To install optional packages later:
echo.
echo For data analysis:
echo   python -m pip install --user pandas==2.0.3 numpy==1.24.3
echo.
echo For advanced web scraping:
echo   python -m pip install --user selenium==4.15.2
echo.
echo For AI features:
echo   python -m pip install --user openai==1.3.7
echo.
echo To run Vireon-INTEL:
echo   python main.py
echo.
echo Press any key to exit...
pause >nul
