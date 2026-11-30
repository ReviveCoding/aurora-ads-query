@echo off
setlocal
pushd "%~dp0" || exit /b 1
call :runtime || goto error
if "%~1"=="" goto check
if /i "%~1"=="--check" goto check
call g4-env.cmd %*
goto done
:check
call g4-env.cmd python scripts/verify_release.py check
:done
set "g4exit=%errorlevel%"
popd
exit /b %g4exit%
:runtime
docker info --format "{{.ServerVersion}}" >nul 2>&1
if not errorlevel 1 goto image
docker desktop start
if errorlevel 1 exit /b 1
:image
powershell.exe -NoProfile -NonInteractive -File "scripts\resolve_runtime.ps1" -Prepare
exit /b %errorlevel%
:error
popd
exit /b 1
