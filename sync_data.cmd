@echo off
setlocal
pushd "%~dp0" || exit /b 1
".venv\Scripts\python.exe" -X utf8 -m testscript.sync_market
set "rc=%errorlevel%"
popd
if not "%rc%"=="0" pause
exit /b %rc%
