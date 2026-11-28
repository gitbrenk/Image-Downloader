@echo off
setlocal
cd /d "%~dp0"

set "CONDA="
for /f "delims=" %%i in ('where conda 2^>nul') do if not defined CONDA set "CONDA=%%i"
if not defined CONDA if exist "%USERPROFILE%\miniconda3\Scripts\conda.exe" set "CONDA=%USERPROFILE%\miniconda3\Scripts\conda.exe"

if not defined CONDA (
    choice /m "Conda is required. Install Miniconda now"
    if errorlevel 2 exit /b 1
    winget install --id Anaconda.Miniconda3 -e --accept-package-agreements --accept-source-agreements
    set "CONDA=%USERPROFILE%\miniconda3\Scripts\conda.exe"
)

if not exist "env\pythonw.exe" (
    choice /m "Create the app's Python environment (Python 3.15, httpx, beautifulsoup4, Pillow)"
    if errorlevel 2 exit /b 1
    call "%CONDA%" env create -p "%~dp0env" -f environment.yml
    if errorlevel 1 (
        pause
        exit /b 1
    )
)

start "" "env\pythonw.exe" app.py
