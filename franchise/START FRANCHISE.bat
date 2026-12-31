@echo off
rem NFL Prime Time Franchise - opens the franchise screen in your browser. Keep this window open while you play.
cd /d "%~dp0"
where py >NUL 2>nul
if %errorlevel%==0 (
  py -3 prime_time_franchise_v4.py
) else (
  python prime_time_franchise_v4.py
)
pause
