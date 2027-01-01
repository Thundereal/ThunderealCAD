@echo off
rem gui-test.cmd <test.py> <outdir> [timeout seconds]
rem
rem The Windows GUI test driver, scripts/gui-test.sh's counterpart: runs one
rem FreeCAD-driven test script (tests/gui) in a configuration of its own and
rem judges it by the result file the script writes and by how the program
rem ends -- DONE, a PASS or SKIP line, no FAIL or ABORT line, exit code 0 and
rem no crash log that says FATAL passes, anything else fails (exit 1).
rem The script gets GT_OUT, GT_RESULT and GT_TIMEOUT, and runs through
rem scripts/gui-test-guard.py, which ends the session if the script fails
rem to start or hangs.
rem
rem Where it runs, GT_DESKTOP:
rem   hidden    (default) a desktop of its own (scripts/run-on-hidden-desktop.ps1):
rem             real windows, so OpenGL, Direct3D and saveRenderDump work, and
rem             nothing shows on the user's screen. No system pointer there;
rem             QTest events still reach the widgets.
rem   screen    a window on the user's screen.
rem   offscreen QT_QPA_PLATFORM=offscreen. On Windows that platform has no
rem             OpenGL at all -- the 3D view never draws and every render dump
rem             times out -- so only for tests that need no pixels.
rem A test that needs the system clipboard and no pixels says so with a line
rem `# gui-test: offscreen` at the start of a line: unless the caller named
rem GT_DESKTOP, it runs offscreen, where Qt's clipboard is the process's own.
rem `# gui-test: offscreen-only` (the same prefix, so the same here) is a test
rem that holds only offscreen anywhere -- it moves the pointer or asks who has
rem the focus -- and gui-test.sh runs those offscreen on Linux and macOS too.
rem Both markers on every platform, in one place: scripts/gui-test.sh's header.
rem On a desktop the clipboard may be refused to a process (a managed box's
rem DLP agent did, OleSetClipboard "OpenClipboard Failed"), and a copy and
rem paste test then copies nothing.
rem
rem Other settings, all optional:
rem   FC_BUILD    the build tree, build\win-relwithdebinfo-801 by default
rem   FC_EXE      the program, %FC_BUILD%\bin\Thundereal.exe by default
rem   FC_RUNNER   a .cmd called as `<runner> <program> <args>` that puts the
rem               run-time on PATH (the conda env, OCCT, Coin) and runs the
rem               rest; without it the caller's PATH must already have them.
rem               It runs for every test: one that sets up Visual Studio and
rem               conda took 9 s each time (register 1046). For more than a
rem               test or two start this from an environment made once
rem               instead, as scripts\gui-test-suite.py does
rem   GT_SEED_CFG a user.cfg the test starts from
rem   GT_ADDONS   a Mod directory of addons, linked as the test's own Mod
rem   GT_CLONE    a profile folder (%APPDATA%\Thundereal) to run on a COPY of:
rem               its user.cfg and system.cfg, as the user has them -- the
rem               test profile's normalising (gui-test-profile.py) is not
rem               run, the window keeps its stored size (GT_SCREEN=full), the
rem               screen keeps its own DPI, and GT_CHECKS is on
rem               (docs/SmokeTesting.md sec 3, step 1). The folder is only
rem               read; the copy is the test's own.
rem   GT_CHECKS   1: the checks that hold whatever a test does -- the log's
rem               errors and warnings, every message box, and the end (exit
rem               code, crash files, transient folders left, documents left
rem               open, the configuration's changed keys) -- into
rem               <outdir>\checks.txt. Needs FC_PYTHON, a python to run
rem               scripts\gui-test-checks.py with.
rem
rem The configuration and the app data live under <outdir>\home
rem (FREECAD_USER_HOME): never the user's own.
setlocal EnableExtensions
if "%~2"=="" goto :usage
for %%d in ("%~dp0..") do set "REPO=%%~fd"
set "SCRIPT=%~f1"
set "OUT=%~f2"
if not exist "%SCRIPT%" goto :no_script
rem A deep outdir is a warning, not an error: a test writes up to about 140
rem characters below it (a document's temporary history files), so past 119
rem some of its paths pass 260 and fail on a box without long paths -- the
rem browser drivers' profile did (gui-test-node-tmp.js), and so does anything
rem else that opens a file down there.
if not "%OUT:~119,1%"=="" echo gui-test: WARNING: %OUT% is over 119 characters; paths under it will pass 260 1>&2
set "GT_TIMEOUT=300"
if not "%~3"=="" set "GT_TIMEOUT=%~3"
rem A number of seconds, or the run is refused: anything else reached
rem gui-test-guard.py's int() and ended the guard, and FreeCAD ran with
rem nothing to stop it (dwin, 2026-12-19: "--timeout" as the third argument,
rem 22 minutes until stopped by hand). Digits as delimiters leave a token
rem only where there is something else.
set "NONNUM="
for /f "delims=0123456789" %%c in ("%GT_TIMEOUT%") do set "NONNUM=%%c"
if defined NONNUM goto :bad_timeout
if not defined GT_DESKTOP findstr /b /c:"# gui-test: offscreen" "%SCRIPT%" > nul 2>&1 && set "GT_DESKTOP=offscreen"
if not defined GT_DESKTOP set "GT_DESKTOP=hidden"
if not defined FC_BUILD set "FC_BUILD=%REPO%\build\win-relwithdebinfo-801"
if not defined FC_EXE set "FC_EXE=%FC_BUILD%\bin\Thundereal.exe"
if not exist "%FC_EXE%" goto :no_exe
rem A seed named and not there fails the run: started on an empty profile
rem instead, a test that needs it says SKIP or passes for the wrong reason.
rem The rows in tests/gui/CMakeLists.txt name theirs with forward slashes, and
rem so does who runs one by hand: "if exist" takes them, "copy" does not
rem (register 867).
if defined GT_SEED_CFG set "GT_SEED_CFG=%GT_SEED_CFG:/=\%"
if defined GT_SEED_CFG if not exist "%GT_SEED_CFG%" goto :no_seed

rem A directory of an earlier run is replaced; anything else in the way is not
rem deleted -- the marker says this script made it.
if not exist "%OUT%" goto :fresh
if not exist "%OUT%\gui-test.out" goto :not_ours
rmdir /s /q "%OUT%"
rem A run.log that survives is held open by a run that hung: the redirect
rem below would fail and the test would not run at all.
if exist "%OUT%" goto :held
:fresh
mkdir "%OUT%\home"
> "%OUT%\gui-test.out" echo %SCRIPT%
if defined GT_SEED_CFG copy /y "%GT_SEED_CFG%" "%OUT%\home\user.cfg" > nul || goto :seed_not_copied
if defined GT_ADDONS if exist "%GT_ADDONS%" mklink /J "%OUT%\home\Mod" "%GT_ADDONS%" > nul
if not defined GT_CLONE goto :cloned
if not exist "%GT_CLONE%\user.cfg" goto :no_clone
copy /y "%GT_CLONE%\user.cfg" "%OUT%\home\user.cfg" > nul
if exist "%GT_CLONE%\system.cfg" copy /y "%GT_CLONE%\system.cfg" "%OUT%\home\system.cfg" > nul
set "GT_NO_PROFILE=1"
set "GT_SCREEN=full"
set "GT_CHECKS=1"
:cloned
rem the configuration as the test got it, for the end check to compare with
if defined GT_CHECKS if exist "%OUT%\home\user.cfg" copy /y "%OUT%\home\user.cfg" "%OUT%\user.cfg.start" > nul

set "GT_OUT=%OUT%"
set "GT_RESULT=%OUT%\result.txt"
set "GT_SCRIPT=%SCRIPT%"
set "GT_PROFILE=%~dp0gui-test-profile.py"
set "FREECAD_USER_HOME=%OUT%\home"
rem FreeCAD's own temporary folder set here too, not inherited: with
rem FREECAD_USER_TEMP from the caller FreeCAD took that as its temporary and
rem cache folder while the guard watched %OUT%\home\temp (dell, 2026-11-29)
if not exist "%OUT%\home\temp" mkdir "%OUT%\home\temp"
set "FREECAD_USER_TEMP=%OUT%\home\temp"
rem GT_NEUTRAL_HOME=1: FreeCAD's home and temporary folder under
rem %PUBLIC%\fc-shot.<n>, a folder that names nobody -- for pictures (the
rem manual's, the guides'). FreeCAD says paths under its home in the window
rem -- the transaction panel's log, a file dialog -- and %OUT% is often under
rem C:\Users\<account>; runs like that put the account's name into
rem published pictures (2026-12-18). C:\Users\Public needs no admin and names
rem no one. The configuration stays in %OUT%\home (--user-cfg names it);
rem removed after the run.
set "NEUTRAL="
if not "%GT_NEUTRAL_HOME%"=="1" goto :homed
set "NEUTRAL=%PUBLIC%\fc-shot.%RANDOM%%RANDOM%"
mkdir "%NEUTRAL%\temp" || goto :no_neutral
if defined GT_ADDONS if exist "%GT_ADDONS%" mklink /J "%NEUTRAL%\Mod" "%GT_ADDONS%" > nul
set "FREECAD_USER_HOME=%NEUTRAL%"
set "FREECAD_USER_TEMP=%NEUTRAL%\temp"
echo gui-test: the run's home %NEUTRAL% (GT_NEUTRAL_HOME)
:homed
rem And FREECAD_USER_DATA not inherited at all: one set in the caller's
rem environment wins over FREECAD_USER_HOME (Application.cpp, getCustomPaths)
rem and the run would write its data wherever it names, a user's real
rem profile in %APPDATA% among the places (2026-11-30). Cleared, the data
rem folder is the test home.
set "FREECAD_USER_DATA="
rem The system's temporary folder too, the run's own: what the test leaves
rem there is listed after the run (the temp guard, below) rather than lost in
rem the shared one (8 Start page thumbnails a launch, 2026-11-28).
if exist "%OUT%\tmp" rmdir /s /q "%OUT%\tmp"
mkdir "%OUT%\tmp"
rem ...except for node, the browser drivers: their browser profile goes to a
rem short folder of the box's own temporary one, removed at the end
rem (scripts/gui-test-node-tmp.js). Under <outdir>\tmp it passed 260
rem characters and the browser viewer's local store broke (2026-11-29).
set "GT_HOST_TEMP=%TEMP%"
rem Forward slashes: inside NODE_OPTIONS quotes node reads a backslash as an
rem escape (C:\works\sw came out as C:worksswfcad).
set "GT_NODE_TMP=%REPO:\=/%/scripts/gui-test-node-tmp.js"
set "NODE_OPTIONS=%NODE_OPTIONS% --require "%GT_NODE_TMP%""
set "TEMP=%OUT%\tmp"
set "TMP=%OUT%\tmp"
set "FC_MCP_PORT=0"
set "QT_QPA_PLATFORM="
if /i "%GT_DESKTOP%"=="offscreen" set "QT_QPA_PLATFORM=offscreen"
rem Device pixel ratio 1, as xvfb gives on Linux: the tests measure pixels
rem against sizes set in logical units, and a monitor at 125% made every one
rem of those 1.25x off (a maximized window: 4096 logical, 5120 real) -- 35 of the 52
rem tests that failed on such a box passed with this. A test after another
rem ratio still asks for it, QT_SCALE_FACTOR on top of this.
rem Not on a clone: it runs at the user's own scaling.
if not defined GT_CLONE if not defined QT_ENABLE_HIGHDPI_SCALING set "QT_ENABLE_HIGHDPI_SCALING=0"
rem Fonts at xvfb's 96 dpi too: without it a point is still 1.25 of xvfb's pixels
rem at 125% (the ratio above stays 1), and widths fitted to text come out wider
rem (a spin box's fitted minimum 87 px where 80 is the most it may be).
if not defined GT_CLONE if not defined QT_FONT_DPI set "QT_FONT_DPI=96"

set "RUNCALL="
if defined FC_RUNNER set RUNCALL=call "%FC_RUNNER%"
rem The test's temporary folder is set in launch.cmd itself: the powershell
rem below runs with one of its own (%OUT%\pstmp), and the test must not
rem inherit that.
rem %OUT% itself is not written into it but asked for as its own folder: the cmd
rem that reads it takes it in another code page than this one writes, and a
rem folder with other letters than ASCII was not found (register 1460).
> "%OUT%\launch.cmd" echo @set "TEMP=%%~dp0tmp"
>> "%OUT%\launch.cmd" echo @set "TMP=%%~dp0tmp"
>> "%OUT%\launch.cmd" echo @%RUNCALL% "%FC_EXE%" --user-cfg "%%~dp0home\user.cfg" --system-cfg "%%~dp0home\system.cfg" --log-file "%%~dp0FreeCAD.log" "%~dp0gui-test-guard.py" ^> "%%~dp0run.log" 2^>^&1
echo gui-test: %~nx1 on the %GT_DESKTOP% desktop, %GT_TIMEOUT% s, in %OUT%
rem Every mode through run-on-hidden-desktop.ps1: it runs the test in a job
rem object, and what the test started -- a browser driver's node, its Chrome --
rem is ended with it, and past GT_TIMEOUT + 60 s the whole tree is (2026-11-30).
set "GT_ON=hidden"
if /i not "%GT_DESKTOP%"=="hidden" set "GT_ON=current"
rem PowerShell 5.1 with a temporary folder of its own, %OUT%\pstmp, which the
rem guard does not count: what it leaves there -- csc's Add-Type log, the
rem __PSScriptPolicyTest_*.psm1 probe, which sometimes survive their deletion
rem on these boxes -- is the launcher's, not the test's (dwin, 2026-12-19).
rem Not there where %OUT% has other letters than ASCII -- a token left by these
rem delimiters: csc writes nothing into such a folder, and no test ran (1460).
set "PSTMP=%OUT%\pstmp"
set "LETTERS="
for /f "delims=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789:\/.,;_-+=~#$@!'`()[]{}&^ " %%c in ("%OUT%") do set "LETTERS=%%c"
if defined LETTERS set "PSTMP=%GT_HOST_TEMP%\gui-test-ps-%RANDOM%-%RANDOM%"
if exist "%PSTMP%" rmdir /s /q "%PSTMP%"
mkdir "%PSTMP%"
setlocal
set "TEMP=%PSTMP%"
set "TMP=%PSTMP%"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run-on-hidden-desktop.ps1" "%OUT%\launch.cmd" -Desktop %GT_ON%
endlocal & set "PSRC=%errorlevel%"
rmdir /s /q "%PSTMP%" 2> nul
:ran
set "RC=%PSRC%"
rem the redirect goes first: "EXIT 0>>" would redirect handle 0
>> "%OUT%\run.log" echo EXIT %RC%
rem GT_NEUTRAL_HOME: what the run left in its home that the end checks are
rem about -- a crash log or dump, the leftovers in FreeCAD's temporary folder
rem -- comes back into %OUT%\home before the checks and the guard read it,
rem and stays there for a look as any run's does. Left in the neutral home,
rem it went with it: a crash reported clean and its stack was deleted (dwin,
rem 2026-12-19). robocopy by its full path, as find.exe below; its exit code
rem is non-zero on success and nothing below reads it.
if not defined NEUTRAL goto :carried
for %%f in ("%NEUTRAL%\crash*") do move /y "%%~f" "%OUT%\home\" > nul
"%SystemRoot%\System32\robocopy.exe" "%NEUTRAL%\temp" "%OUT%\home\temp" /e /move /r:0 /w:0 /np /njh /njs /nfl /ndl > nul
:carried
rem A crash log or dump FreeCAD wrote in its home (<UserAppData>crash.log,
rem crash.dmp, MainGui.cpp). Reported; an entry that says FATAL (CrashLog.cpp)
rem fails the test below -- a fault met while the program closes can be caught
rem there and the exit code still be 0. One that says CAUGHT does not: a
rem worker that crashed, which the program outlived.
for %%f in ("%OUT%\home\crash*") do echo gui-test: crash file left: %%~f
set "FATAL="
for %%f in ("%OUT%\home\crash*.log") do findstr /r /c:"^===== .*  FATAL " < "%%~f" > nul && set "FATAL=%%~f"
rem The checks report; they do not change the test's verdict
if not defined GT_CHECKS goto :checked
if not defined FC_PYTHON (
    echo gui-test: GT_CHECKS needs FC_PYTHON, checks SKIPPED
    goto :checked
)
"%FC_PYTHON%" "%~dp0gui-test-checks.py" "%OUT%" %RC%
:checked

rem The temp guard: what the run left in its temporary folders, the system's
rem and FreeCAD's own. It reports, and does not change the verdict.
rem Windows' own find.exe, by its full path: started from Git Bash -- as
rem gui-tests-all.py and the sessions on the Windows boxes start it -- PATH has
rem Git's usr\bin ahead of System32, and a bare "find" is GNU find, which
rem takes /c for the C: drive and walks all of it. Every test passed and the
rem launcher then sat in it until the timeout (g1pro, 2026-11-29: 0/31, all
rem TIMEOUT, each result.txt PASS ... DONE). The same holds for any tool Git
rem ships a namesake of (sort, timeout, more, tree, link, expand): this file
rem calls none of them but find.
set "FINDEXE=%SystemRoot%\System32\find.exe"
set "LEFT=0"
for /f %%n in ('dir /b /a "%OUT%\tmp" 2^>nul ^| "%FINDEXE%" /c /v ""') do set "LEFT=%%n"
set "LEFTOWN=0"
for /f %%n in ('dir /b /a "%OUT%\home\temp" 2^>nul ^| "%FINDEXE%" /c /v ""') do set "LEFTOWN=%%n"
echo gui-test: temp guard: %LEFT% left in the run's temporary folder, %LEFTOWN% in FreeCAD's own
for /f "delims=" %%f in ('dir /b /a "%OUT%\tmp" 2^>nul') do echo gui-test: temp left: %OUT%\tmp\%%f
for /f "delims=" %%f in ('dir /b /a "%OUT%\home\temp" 2^>nul') do echo gui-test: temp left: %OUT%\home\temp\%%f
rem The neutral home goes: %PUBLIC% is not where a run's leftovers are kept
rem (what the checks are about was taken out of it above)
rem (its Mod junction first, so the addons it points to are never touched)
if defined NEUTRAL if exist "%NEUTRAL%\Mod" rmdir "%NEUTRAL%\Mod"
if defined NEUTRAL rmdir /s /q "%NEUTRAL%"

if not exist "%GT_RESULT%" goto :no_result
type "%GT_RESULT%"
rem By <, as cmd opens a file of any name and findstr does not
findstr /b /c:"FAIL" /c:"ABORT" < "%GT_RESULT%" > nul && goto :failed
findstr /b /c:"DONE" < "%GT_RESULT%" > nul || goto :no_done
rem A program that died after DONE did not pass, as in gui-test.sh: until
rem 2027-01-01 this was said on a line of its own and the test passed, and a
rem crash at closing went by in a whole round (register 1633)
if not "%RC%"=="0" goto :died
if defined FATAL goto :died
rem DONE and no claim, neither a PASS nor a SKIP line: a test that threw
rem before its first claim and still wrote DONE judged nothing (register
rem 409); NOTE and INFO lines are not claims
findstr /b /c:"PASS" /c:"SKIP" < "%GT_RESULT%" > nul || goto :no_claim
rem A skip: SKIP lines and nothing else (no PASS; a FAIL went to :failed
rem above). Exit 77, as gui-test.sh, which ctest counts as skipped
findstr /b /c:"SKIP" < "%GT_RESULT%" > nul || goto :passed
findstr /b /c:"PASS" < "%GT_RESULT%" > nul && goto :passed
echo gui-test: SKIP, see %GT_RESULT%
exit /b 77
:passed
echo gui-test: PASS
exit /b 0

:failed
echo gui-test: FAIL (exit %RC%), see %OUT%
exit /b 1
:died
if not "%RC%"=="0" echo gui-test: FAIL, the process wrote DONE but exited with %RC%, see %OUT%\run.log
if defined FATAL echo gui-test: FAIL, the process wrote DONE but its crash log says FATAL, see %FATAL%
exit /b 1
:no_claim
echo gui-test: FAIL, DONE with no claim (no PASS or SKIP line), see %OUT%\run.log
exit /b 1
:no_done
echo gui-test: FAIL, no DONE (exit %RC%), see %OUT%\run.log
exit /b 1
:no_result
echo gui-test: FAIL, no result file (exit %RC%), see %OUT%\run.log
exit /b 1
:bad_timeout
echo gui-test: the timeout "%GT_TIMEOUT%" is not a number of seconds; nothing run
echo usage: gui-test.cmd ^<test.py^> ^<outdir^> [timeout seconds]
exit /b 2
:usage
echo usage: gui-test.cmd ^<test.py^> ^<outdir^> [timeout seconds]
exit /b 2
:no_script
echo gui-test: no script "%SCRIPT%"
exit /b 2
:no_exe
echo gui-test: no program "%FC_EXE%" (set FC_BUILD or FC_EXE)
exit /b 2
:no_clone
echo gui-test: GT_CLONE "%GT_CLONE%" has no user.cfg
exit /b 2
:no_neutral
echo gui-test: FAIL, no neutral home made: "%NEUTRAL%"
exit /b 2
:no_seed
echo gui-test: FAIL, GT_SEED_CFG names no file: "%GT_SEED_CFG%"
exit /b 2
:seed_not_copied
echo gui-test: FAIL, GT_SEED_CFG is there but was not copied: "%GT_SEED_CFG%"
exit /b 2
:not_ours
echo gui-test: "%OUT%" exists and is not a gui-test.cmd output directory; not touching it
exit /b 2
:held
echo gui-test: "%OUT%" is held by an earlier run, use another directory
exit /b 1
