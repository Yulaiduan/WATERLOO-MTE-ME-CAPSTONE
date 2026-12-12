@echo off
rem Start the local Horizon IMU viewer. No arguments reads SSH at 460800 baud.
rem Use --demo for simulated orientation. Output is localhost only. No flashing.
setlocal
cd /d "%~dp0" || goto fail
where python >nul 2>nul || (echo Install Python 3.10 or newer and add it to PATH. & goto fail)
set "openopt=--open"
if defined HORIZON_NO_BROWSER set "openopt="
if /i "%~1"=="--demo" (
  python viewer.py --demo %openopt%
) else (
  where ssh >nul 2>nul || (echo Install the Windows OpenSSH client. & goto fail)
  python viewer.py --ssh horizon %openopt% %*
)
if errorlevel 1 goto fail
exit /b 0
:fail
echo IMU viewer failed to start. See the message above.
pause
exit /b 1
