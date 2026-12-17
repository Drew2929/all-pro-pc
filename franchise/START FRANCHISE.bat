@echo off
rem APF 2K8 Franchise v1 - opens the franchise screen in your browser. Keep this window open while you play.
cd /d "%~dp0"
where py >NUL 2>nul
if %errorlevel%==0 (
  py -3 apf_franchise_v4.py
) else (
  python apf_franchise_v4.py
)
pause
