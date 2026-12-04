@echo off
cd /d "%~dp0"
if not exist iperf3.exe (
  echo [ERROR] iperf3.exe not found in this folder.
  echo Extract iperf-3.22.1-win64.zip first, then put this .bat in the same folder.
  pause
  exit /b 1
)
echo ============================================
echo  iperf3 server starting on port 5201 ...
echo  Keep this window OPEN while testing.
echo  Close this window to stop the server.
echo ============================================
iperf3.exe -s
echo.
echo iperf3 server exited.
pause
