@echo off
rem fetch-private-models.cmd: scripts/fetch-private-models.sh on Windows, run
rem by Git's bash (docs/Testing.md, "Private models"). FC_PRIVATE_MODELS and
rem FC_PRIVATE_MODELS_SRC as there. GIT_BASH names another bash.
setlocal EnableExtensions
set "BASH=%GIT_BASH%"
if not defined BASH if exist "%ProgramFiles%\Git\bin\bash.exe" set "BASH=%ProgramFiles%\Git\bin\bash.exe"
if not defined BASH for /f "delims=" %%G in ('where git 2^>nul') do if not defined BASH if exist "%%~dpG..\bin\bash.exe" set "BASH=%%~dpG..\bin\bash.exe"
if not defined BASH (
    echo fetch-private-models: no bash found; install Git for Windows or set GIT_BASH
    exit /b 1
)
"%BASH%" "%~dp0fetch-private-models.sh"
exit /b %errorlevel%
