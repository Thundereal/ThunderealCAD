#!/bin/bash
# GUI test driver: runs one FreeCAD-driven test script under xvfb in an
# isolated configuration, with an external timeout, and judges it by the
# result file the script writes.
#
# Usage:
#   scripts/gui-test.sh <test.py> <outdir> [--timeout N] [--window]
#                       [--gl nvidia|radeon|sw]
#
# The script gets GT_OUT (the output directory) and GT_RESULT (the result
# file) in its environment and is expected to append PASS/FAIL lines and
# end with DONE; anything else -- no DONE, a FAIL line, an ABORT line --
# fails the test. The exit status of the process is reported but is not
# the verdict: the work the test does is what it writes, and a process
# that died after DONE is reported as that, on its own line.
#
# Before the test's script FreeCAD is handed scripts/gui-test-profile.py,
# which states what the tests start from where a default would otherwise
# decide it -- no multisampling, which the pictures they read were written
# against.
#
# Never the live desktop session: private XDG dirs + user.cfg, xvfb with
# WAYLAND_DISPLAY unset (WSLg's survives into xvfb-run's child otherwise
# and the window lands on the desktop), and `timeout` around the whole
# process group so a modal dialog or a hung teardown cannot leak a
# FreeCAD + Xvfb pair (timeout signals its process group, which is
# xvfb-run, Xvfb and FreeCAD together).
#
# --window is the exception, and only ever on request: the same isolated
# configuration and the same timeout, but in a window on the desktop's X
# server (GT_DISPLAY, :0 by default) and no Xvfb. For a measurement that
# has to be seen, or checked against what Xvfb says
# (docs/DocumentLoad.md sec 18.14). No ctest entry uses it.
#
# --gl picks the GL driver, under Xvfb or in a window: `sw` is what a
# plain run gets (llvmpipe), `radeon` and `nvidia` are Mesa's D3D12
# driver on WSL, on the default adapter and on the one named NVIDIA. A
# measurement names its display; the script should read GL_RENDERER back.
set -u
REPO=$(cd "$(dirname "$0")/.." && pwd)
RUN="$REPO/.conda/run.sh"
# The standard build, the one every test run uses (CLAUDE.md,
# docs/DevEnvironment.md); FC_BUILD repoints at another tree. Under ctest
# FC_BUILD is the test's own tree, set per test (tests/gui/CMakeLists.txt), so
# an exported one never reaches here: GT_FC_BUILD wins over it, to run the
# suite against another build -- an AddressSanitizer one, say.
BUILD=${GT_FC_BUILD:-${FC_BUILD:-"$REPO/build/conda-relwithdebinfo-801"}}
FCBIN="$BUILD/bin/FreeCAD"
[ -x "$FCBIN" ] || {
    echo "no FreeCAD binary at $FCBIN (set FC_BUILD to another build tree)"
    exit 2
}
# An AddressSanitizer build refuses to start unless its runtime is the first
# library loaded, and a test that preloads its own (the clock-step shim)
# would come before it: the runtime goes in front.
ASAN_LIB=$(ldd "$FCBIN" 2>/dev/null | awk '/libasan/ {print $3; exit}')
if [ -n "$ASAN_LIB" ] && [ -n "${LD_PRELOAD:-}" ] && [[ "$LD_PRELOAD" != *libasan* ]]; then
    export LD_PRELOAD="$ASAN_LIB:$LD_PRELOAD"
fi

SCRIPT=${1:?usage: gui-test.sh <test.py> <outdir> [--timeout N]}
OUT=${2:?usage: gui-test.sh <test.py> <outdir> [--timeout N]}
shift 2
TIMEOUT=300
WINDOW=0
GL=()
while [ $# -gt 0 ]; do
    case "$1" in
        --timeout) TIMEOUT=$2; shift 2;;
        --window) WINDOW=1; shift;;
        --gl)
            case "$2" in
                sw) GL=();;
                radeon|nvidia)
                    GL=(LIBGL_ALWAYS_SOFTWARE=0 GALLIUM_DRIVER=d3d12
                        MESA_LOADER_DRIVER_OVERRIDE=d3d12
                        __GLX_VENDOR_LIBRARY_NAME=mesa)
                    [ "$2" = nvidia ] && GL+=(MESA_D3D12_DEFAULT_ADAPTER_NAME=NVIDIA);;
                *) echo "unknown GL driver: $2 (sw, radeon, nvidia)"; exit 2;;
            esac
            shift 2;;
        *) echo "unknown option: $1"; exit 2;;
    esac
done
[ -f "$SCRIPT" ] || { echo "no test script at $SCRIPT"; exit 2; }
SCRIPT=$(cd "$(dirname "$SCRIPT")" && pwd)/$(basename "$SCRIPT")
# A slower build -- AddressSanitizer's, 2 to 3 times -- gets proportionally
# longer than the test asks for: GT_TIMEOUT_SCALE=3 triples it.
if [ -n "${GT_TIMEOUT_SCALE:-}" ]; then
    TIMEOUT=$(( TIMEOUT * GT_TIMEOUT_SCALE ))
fi

mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
ISO="$OUT/.iso"
# Every run starts fresh: what an earlier run stored -- a theme, a
# language, a window's geometry in Thundereal.conf, and in the application's
# cache the documents' transient folders and what a run that died left to
# recover -- fails the next run of any test that reads a default (a run of
# GuiOmniSearchRecentItems that died once failed every run after it in the
# same directory, 2026-11-04). Only Qt's shader cache is kept, as it only
# makes the start faster; Mesa's is shared, below.
rm -rf "$ISO/user.cfg" "$ISO/config" "$ISO/data"
find "$ISO/cache" -mindepth 1 -maxdepth 1 ! -name 'qtshadercache*' -exec rm -rf {} + 2>/dev/null
# The data directory too: without it every run read the desktop's
# ~/.local/share/FreeCAD ("Copied the user settings and files from ...")
# and wrote there -- a crash log of a test landed in the user's profile.
mkdir -p "$ISO/cache" "$ISO/config" "$ISO/data"
# And FreeCAD's own user home, as gui-test.cmd has it on Windows: XDG's
# variables say nothing on macOS, where a run without this read and wrote
# ~/Library -- and found there the transient folders that processes long
# dead left, which open Document Recovery at the start
# (close-during-view-provider-drain failed on it, 2026-11-28). Wiped each
# run like the rest.
rm -rf "$ISO/home"
mkdir -p "$ISO/home"
# The system's temporary folder too, the run's own: what the test leaves
# there is listed after the run (the temp guard, below) rather than lost in
# the shared one, where a run's leftovers used to pile up unseen (8 Start
# page thumbnails a launch, 2026-11-28).
# SHORT, and linked as $ISO/tmp for the guard to find: Qt puts
# a local server's socket in the temporary folder, and a Unix socket's path
# holds 104 bytes on macOS, 108 on Linux. Under ctest $ISO is deep
# (.../Testing/gui/<Test>_tests_run/.iso), the socket's path passed that,
# and every listen failed -- the worker pool's, the standby's, the service
# helpers' -- the mesh service falling back to meshing in-process, so most
# tests passed quietly and the ones that need workers failed (dell, Linux,
# 2026-11-29: GuiAnimationWorkers, GuiBuiltinsByWorker,
# GuiPerViewShownEviction). The last run's, if kept, goes first.
if [ -L "$ISO/tmp" ]; then
    old=$(readlink "$ISO/tmp")
    case "$old" in */fcgt.*) rm -rf "$old" ;; esac
fi
rm -rf "$ISO/tmp"
# The longest name a socket gets there (thundereal-service-<pid>-<n>-<8 hex>
# and the pool's own are under 48), with room
case "$(uname -s)" in Darwin) SUN_PATH=104 ;; *) SUN_PATH=108 ;; esac
# IN THE CALLER'S TEMPORARY FOLDER: a launcher never moves a caller's temp
# to another file system than the one the caller named -- dell's /tmp is a
# tmpfs, RAM and swap, and the user ordered its runs onto /var/tmp
# (2026-11-28) after that box nearly froze; a GUI run's documents, log
# blobs and worker copies there would be in memory. Only a base too long
# itself to leave room for a socket name falls back to /tmp (macOS's
# per-user $TMPDIR, /var/folders/../T, is one).
BASE=${TMPDIR:-/tmp}
BASE=${BASE%/}
if [ $(( ${#BASE} + 13 + 64 )) -ge "$SUN_PATH" ]; then
    BASE=/tmp
fi
RUNTMP=$(mktemp -d "$BASE/fcgt.XXXXXX") || { echo "GUI TEST FAILED: no temporary folder"; exit 2; }
ln -s "$RUNTMP" "$ISO/tmp"
echo "gui-test: the run's temporary folder $RUNTMP"
# past the platform's limit the run fails here, with the reason, not three
# tests later
if [ $(( ${#RUNTMP} + 1 + 64 )) -ge "$SUN_PATH" ]; then
    echo "GUI TEST FAILED: the run's temporary folder $RUNTMP is too long for a local socket's" \
         "path ($SUN_PATH bytes with its name)"
    rm -rf "$RUNTMP" "$ISO/tmp"
    exit 2
fi
# FreeCAD's own temporary folder set here too, not left to what the caller's
# environment says: with FREECAD_USER_TEMP inherited, FreeCAD took that as its
# temporary and cache folder while the guard watched $ISO/home/temp (dell,
# a ctest root's, 2026-11-29: MaterialIcons/ landed there)
mkdir -p "$ISO/home/temp"
HOME_ENV=(FREECAD_USER_HOME="$ISO/home" FREECAD_USER_TEMP="$ISO/home/temp" TMPDIR="$RUNTMP")
# And FREECAD_USER_DATA not inherited at all: one set in the caller's shell
# wins over FREECAD_USER_HOME (Application.cpp, getCustomPaths), and the
# run would write its data -- the transient folders, a crash log, the macros
# -- wherever that names, a user's real profile among the places (2026-11-30).
# With it unset the data folder is the test home.
unset FREECAD_USER_DATA
# What a browser test's driver wrote in an earlier run: appended to, so a
# second run read the first's phases and sampled the host at the wrong times.
rm -f "$OUT/phases.txt"

# The font is stated too, the one the conda env brings. The box's default
# otherwise decides what a test sees: a panel's minimum widths, the room left
# for a view in a 1280 px window, a sketch's label size. Noto Sans, Ubuntu's
# default, is 3 px taller than DejaVu Sans at the same size, and that alone
# failed four tests on 26.04 (docs/Testing.md, the fifth trap).
FONT_ENV=()
CONDA_FONTS="$REPO/.conda/freecad/fonts"
if [ -z "${FONTCONFIG_FILE:-}" ] && [ -f "$CONDA_FONTS/DejaVuSans.ttf" ]; then
    {
        echo '<?xml version="1.0"?>'
        echo '<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">'
        echo '<fontconfig>'
        echo "  <include ignore_missing=\"yes\">$REPO/.conda/freecad/etc/fonts/fonts.conf</include>"
        echo "  <dir>$CONDA_FONTS</dir>"
        for family in "sans-serif" "Sans Serif" "Helvetica" "Arial" "Liberation Sans" \
                      "Noto Sans"; do
            echo "  <match target=\"pattern\"><test name=\"family\" qual=\"any\">"
            echo "    <string>$family</string></test>"
            echo "    <edit name=\"family\" mode=\"prepend\" binding=\"strong\">"
            echo "    <string>DejaVu Sans</string></edit></match>"
        done
        echo '</fontconfig>'
    } > "$ISO/fonts.conf"
    FONT_ENV=(FONTCONFIG_FILE="$ISO/fonts.conf")
fi

# Mesa's shader cache is shared by every run instead of living in $ISO:
# what llvmpipe compiles depends on the driver and the shader, not on the
# test, and a work directory's first run otherwise compiles every bgfx
# program from nothing -- an empty test took 11.5-13.6 s in a new
# directory and 5.1-5.3 s in a used one (2026-10-25). Mesa keeps the
# cache safe for processes sharing it. GT_MESA_CACHE points elsewhere;
# an empty value keeps the per-directory cache.
MESA_CACHE=${GT_MESA_CACHE-"${XDG_CACHE_HOME:-$HOME/.cache}/thundereal-gui-test"}
MESA_ENV=()
if [ -n "$MESA_CACHE" ]; then
    mkdir -p "$MESA_CACHE"
    MESA_ENV=(MESA_SHADER_CACHE_DIR="$MESA_CACHE")
fi
RESULT="$OUT/result.txt"
: > "$RESULT"
LOG="$OUT/run.log"

echo "GUI test $(basename "$SCRIPT") (log: $LOG)"

# What the test starts goes when it does, whichever way it ends: normally,
# by the profile guard's own bail at GT_TIMEOUT, or by the deadline. A test
# that started node, and node a headless Chrome, left both running when
# only FreeCAD was ended (2026-11-30: one timed-out run on the mini left
# node, Chrome and seven helpers; g1pro counted a node and 20 browser
# processes after one on Windows, where gui-test.cmd runs each test in a job
# object for it). So the command runs in a process group of its own, and
# when it is over the launcher ends what is left of that group and anything
# else that carries the run's marks -- its temporary folder or its user.cfg
# in the command line (puppeteer starts Chrome detached, in a group of its
# own, with its profile under TMPDIR), or GT_OUT=<this output folder> in the
# environment -- names each on stderr, and touches nothing else.
PGID_FILE="$ISO/pgid"
rm -f "$PGID_FILE"
# the command, in a group of its own and still in the foreground; the
# group's id (its pid: exec keeps it) written where the launcher reads it
OWN_GROUP=(perl -e 'setpgrp(0, 0) or die "setpgrp: $!\n";
    open(my $f, ">", $ENV{GT_PGID_FILE}) or die "pgid file: $!\n";
    print $f "$$\n"; close $f;
    exec { $ARGV[0] } @ARGV or die "exec $ARGV[0]: $!\n"' --)
run_group() {
    cat "$PGID_FILE" 2>/dev/null | tr -d ' \n'
}
# the processes this run left: the group's, and those with its marks
run_processes() {
    local pg listed environ
    pg=$(run_group)
    # read first and searched after: a grep given the run's folder carries it
    # in its own command line, and would find itself
    listed=$(ps -axww -o pid=,command=)
    {
        if [ -n "$pg" ]; then
            ps -axo pid=,pgid= | awk -v g="$pg" '$2 == g { print $1 }'
        fi
        printf '%s\n' "$listed" | grep -F -e "$RUNTMP/" -e "$ISO/user.cfg" | awk '{ print $1 }'
        if [ -d /proc/self ]; then
            grep -lsF -a -e "GT_OUT=$OUT" /proc/[0-9]*/environ 2>/dev/null |
                while read -r f; do
                    # the whole value, not a longer folder's that begins with it
                    if tr '\0' '\n' < "$f" 2>/dev/null | grep -qxF "GT_OUT=$OUT"; then
                        f=${f#/proc/}; echo "${f%/environ}"
                    fi
                done
        else
            # macOS: ps -E puts the environment after the command
            environ=$(ps -axwwE -o pid=,command= 2>/dev/null)
            # (a space after each line: the variable may be the last)
            printf '%s\n' "$environ" | sed 's/$/ /' | grep -F -e " GT_OUT=$OUT " | awk '{ print $1 }'
        fi
    } | sort -un | grep -vxF -e "$$" -e "$PPID" || true
}
end_run() {
    local pids p i
    pids=$(run_processes)
    [ -n "$pids" ] || return 0
    for p in $pids; do
        echo "gui-test: ending what the test left: $p $(ps -o command= -p "$p" 2>/dev/null | cut -c1-150)" >&2
    done
    kill -TERM $pids 2>/dev/null
    # node under puppeteer takes SIGTERM to close its browser and does not exit
    for i in 1 2 3 4 5 6 7 8 9 10; do
        sleep 0.5
        pids=$(run_processes)
        [ -n "$pids" ] || return 0
    done
    for p in $pids; do
        echo "gui-test: killing what did not end: $p $(ps -o command= -p "$p" 2>/dev/null | cut -c1-150)" >&2
    done
    kill -KILL $pids 2>/dev/null
    return 0
}
if [ "$(uname -s)" = Darwin ]; then
    # macOS: no X server and no xvfb -- the window is the platform's own,
    # as the tests are run on the mac -- and no timeout(1): a watchdog
    # ends the process, found by its own user.cfg, at the deadline, and
    # the run reads as one that timed out. The process runs in the
    # foreground: launched in the background and waited for, it exited 1
    # where the same run in the foreground exits 0.
    rm -f "$ISO/timed-out"
    ( sleep "$TIMEOUT"; touch "$ISO/timed-out"
      pg=$(run_group)
      if [ -n "$pg" ]; then kill -TERM -- "-$pg"; else pkill -TERM -f -- "$ISO/user.cfg"; fi
      sleep 15
      if [ -n "$pg" ]; then kill -KILL -- "-$pg"; else pkill -KILL -f -- "$ISO/user.cfg"; fi
    ) 2>/dev/null &
    watchdog=$!
    # (each array spelled so that bash 3.2, macOS's, takes an empty one
    # under set -u)
    env ${MESA_ENV[@]+"${MESA_ENV[@]}"} ${FONT_ENV[@]+"${FONT_ENV[@]}"} "${HOME_ENV[@]}" \
        XDG_CACHE_HOME="$ISO/cache" XDG_CONFIG_HOME="$ISO/config" XDG_DATA_HOME="$ISO/data" \
        GT_OUT="$OUT" GT_RESULT="$RESULT" GT_PGID_FILE="$PGID_FILE" \
        "${OWN_GROUP[@]}" "$RUN" "$FCBIN" --user-cfg "$ISO/user.cfg" \
        "$REPO/scripts/gui-test-profile.py" "$SCRIPT" \
        > "$LOG" 2>&1 </dev/null
    status=$?
    kill "$watchdog" 2>/dev/null
    wait "$watchdog" 2>/dev/null
    [ -f "$ISO/timed-out" ] && status=124
    # what the status=$? after this if is to read
    (exit "$status")
elif [ "$WINDOW" = 1 ]; then
    env -u WAYLAND_DISPLAY DISPLAY="${GT_DISPLAY:-:0}" "${GL[@]}" "${MESA_ENV[@]}" "${FONT_ENV[@]}" \
        "${HOME_ENV[@]}" \
        XDG_CACHE_HOME="$ISO/cache" XDG_CONFIG_HOME="$ISO/config" XDG_DATA_HOME="$ISO/data" \
        GT_OUT="$OUT" GT_RESULT="$RESULT" GT_PGID_FILE="$PGID_FILE" \
        QT_QPA_PLATFORM=xcb \
        "${OWN_GROUP[@]}" timeout -k 15 "$TIMEOUT" \
        "$RUN" "$FCBIN" --user-cfg "$ISO/user.cfg" \
        "$REPO/scripts/gui-test-profile.py" "$SCRIPT" \
        > "$LOG" 2>&1 </dev/null
else
    env -u WAYLAND_DISPLAY "${GL[@]}" "${MESA_ENV[@]}" "${FONT_ENV[@]}" \
        "${HOME_ENV[@]}" \
        XDG_CACHE_HOME="$ISO/cache" XDG_CONFIG_HOME="$ISO/config" XDG_DATA_HOME="$ISO/data" \
        GT_OUT="$OUT" GT_RESULT="$RESULT" GT_PGID_FILE="$PGID_FILE" \
        QT_QPA_PLATFORM=xcb \
        "${OWN_GROUP[@]}" timeout -k 15 "$TIMEOUT" \
        xvfb-run -a -s "-screen 0 1280x1024x24" \
        "$RUN" "$FCBIN" --user-cfg "$ISO/user.cfg" \
        "$REPO/scripts/gui-test-profile.py" "$SCRIPT" \
        > "$LOG" 2>&1 </dev/null
fi
status=$?
end_run

echo "---- $RESULT"
cat "$RESULT"
echo "---- exit status $status"

# The temp guard: what the run left in its temporary folders, FreeCAD's
# own and the system's. It reports, and does not change the verdict.
temp_left() {
    find "$RUNTMP" "$ISO/home/temp" -mindepth 1 -maxdepth 1 2>/dev/null
}
left=$(temp_left | wc -l | tr -d ' ')
echo "gui-test: temp guard: $left left in the run's temporary folders"
temp_left | head -n 20 | sed 's|^|gui-test: temp left: |'
# Empty, it goes with its link; what is left stays for a look, until this
# output folder's next run
if [ -z "$(ls -A "$RUNTMP" 2>/dev/null)" ]; then
    rm -rf "$RUNTMP" "$ISO/tmp"
fi

if ! grep -q "^DONE$" "$RESULT"; then
    if [ "$status" = 124 ] || [ "$status" = 137 ]; then
        echo "GUI TEST FAILED: no DONE within ${TIMEOUT}s"
    else
        echo "GUI TEST FAILED: no DONE (exit status $status)"
    fi
    echo "---- tail of $LOG"
    tail -n 40 "$LOG"
    exit 1
fi
if grep -q "^FAIL\|^ABORT" "$RESULT"; then
    echo "GUI TEST HAD FAILURES"
    exit 1
fi
if [ "$status" != 0 ]; then
    echo "GUI TEST FAILED: the process wrote DONE but exited with status $status"
    echo "---- tail of $LOG"
    tail -n 40 "$LOG"
    exit 1
fi
# A skip: SKIP lines and nothing else -- the test said why it could not run
# (no browser, a screen too short) and claimed nothing. Exit 77, which ctest
# counts as skipped (SKIP_RETURN_CODE, fc_add_gui_test), not as a pass. A
# result with a SKIP beside PASS lines is a pass: a part of it was skipped
if grep -q "^SKIP" "$RESULT" && ! grep -q "^PASS" "$RESULT"; then
    echo "GUI TEST SKIPPED: $(grep -m1 "^SKIP" "$RESULT" | cut -c6-)"
    exit 77
fi
echo "GUI TEST OK"
