@echo off
setlocal
pushd "%~dp0" || exit /b 1
if "%~1"=="" goto usage
set "G4_RESOLVED_IMAGE="
for /f "delims=" %%I in ('powershell.exe -NoProfile -NonInteractive -File "scripts\resolve_runtime.ps1"') do set "G4_RESOLVED_IMAGE=%%I"
if not defined G4_RESOLVED_IMAGE (
    popd
    exit /b 1
)
docker run --rm --mount "type=bind,source=%CD%,target=/g4" --workdir /g4 --env "G4_DEVICE=%COMPUTERNAME%" "%G4_RESOLVED_IMAGE%" %*
set "g4exit=%errorlevel%"
popd
exit /b %g4exit%
:usage
echo Usage: g4-env.cmd python scripts/verify_release.py check
popd
exit /b 2
