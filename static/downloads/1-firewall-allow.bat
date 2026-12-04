@echo off
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Requesting administrator privileges...
  powershell -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
netsh advfirewall firewall add rule name="iperf3-server-tcp-5201" dir=in action=allow protocol=TCP localport=5201
netsh advfirewall firewall add rule name="iperf3-server-udp-5201" dir=in action=allow protocol=UDP localport=5201
echo.
echo Firewall rules added for iperf3 (TCP/UDP 5201).
pause
