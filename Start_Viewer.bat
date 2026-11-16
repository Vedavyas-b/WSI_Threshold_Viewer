@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=.venv\Scripts\python.exe"

echo ============================================================
echo  WSI Anomaly Heatmap Visualizer
echo ============================================================
echo [%date% %time%] Project folder: %CD%

if not exist "%PYTHON%" (
    echo [%date% %time%] ERROR: Python environment not found: %CD%\%PYTHON%
    echo.
    echo Create the Windows environment once from this folder:
    echo   py -3 -m venv .venv
    echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
    echo.
    echo Then run Start_Viewer.bat again.
    pause
    exit /b 1
)

for /f "delims=" %%v in ('"%PYTHON%" --version 2^>^&1') do echo [%date% %time%] Using %%v
echo [%date% %time%] Starting viewer...
echo [%date% %time%] Keep this window open while the viewer is running.

"%PYTHON%" app.py --preview
set "EXIT_CODE=%errorlevel%"

if "%EXIT_CODE%"=="0" (
    echo [%date% %time%] Viewer closed normally.
) else (
    echo [%date% %time%] ERROR: Viewer exited with code %EXIT_CODE%. See the messages above.
    echo After a dependency change, install requirements.txt into the Windows .venv.
    pause
)
exit /b %EXIT_CODE%
