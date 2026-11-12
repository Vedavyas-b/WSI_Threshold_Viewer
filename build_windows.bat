@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 goto location_failed

if not "%OS%"=="Windows_NT" goto windows_required
echo Building the WSI Anomaly Heatmap Visualizer release installer from main...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0packaging\build_from_main.ps1"
if errorlevel 1 goto failed
pause
popd
exit /b 0

:windows_required
echo Run this BAT from Windows Explorer or a Windows command prompt.
goto failed

:failed
echo.
echo Build failed. Review the error above.
pause
popd
exit /b 1

:location_failed
echo Could not access the project folder.
pause
exit /b 1
