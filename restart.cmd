@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo [错误] 未找到项目虚拟环境 .venv\Scripts\python.exe
    goto failed
)
".venv\Scripts\python.exe" -X utf8 -m testscript.restart_server
if errorlevel 1 goto failed
popd
exit /b 0

:failed
popd
echo 重启未完成，请检查上方提示。
pause
exit /b 1
