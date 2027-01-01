#!/bin/bash
# GUI test driver: runs one FreeCAD-driven test script under xvfb in an
# isolated configuration, with an external timeout, and judges it by the
# result file the script writes.
#
# Usage:
#   scripts/gui-test.sh <test.py> <outdir> [--timeout N] [--window | --vdesk]
#                       [--gl nvidia|radeon|sw]
#
# The script gets GT_OUT (the output directory) and GT_RESULT (the result
# file) in its environment and is expected to append PASS/FAIL lines and
# end with DONE; anything else -- no DONE, a FAIL line, an ABORT line, a
# DONE with no PASS or SKIP line before it -- fails the test. So does a
# process that died after DONE, which is said on a line of its own: an exit
# status other than 0, or a crash log in its home that says FATAL.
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
# --vdesk (Linux, opt-in, off by default): no Xvfb, and not the desktop's
# X server either -- a private headless GNOME Shell with a virtual monitor
# (scripts/gui-test-wayland.sh --vdesk: its own bus, HOME, XDG and runtime
# folders, ended with the run, never the desktop session's), the test an X
# client of the shell's Xwayland. The shell composites on the GPU and its
# Xwayland gives the GPU's GL, so a test runs on the real GPU with the
# monitor off or none at all -- for a frame time or a picture that llvmpipe
# cannot stand in for. An X read of its screen is all black: a test reads
# pictures through the shell's screenshot service (tests/gui/vdesk_screen.py).
# GT_VDESK_SIZE sets the monitor (1920x1080). No gnome-shell: a SKIP with the
# reason. Not with --window, nor for a `# gui-test: wayland` test (that has
# its own shell). No ctest entry uses it. docs/Testing.md, "Testing on the
# GPU with no monitor".
#
# --gl picks the GL driver, under Xvfb or in a window: `sw` is what a
# plain run gets (llvmpipe), `radeon` and `nvidia` are Mesa's D3D12
# driver on WSL, on the default adapter and on the one named NVIDIA. A
# measurement names its display; the script should read GL_RENDERER back.
#
# What a test script says about where it runs -- a line at the start of a
# line in the script; the same lines are read by scripts/gui-test.cmd:
#
#   (no line)                     Linux: xcb under Xvfb. macOS: the window
#                                 system's own. Windows: a hidden desktop of
#                                 its own (real windows, GL, D3D).
#   # gui-test: offscreen         Linux: as with no line (Xvfb is the run's
#                                 own, its clipboard too). Windows and macOS:
#                                 QT_QPA_PLATFORM=offscreen -- offscreen the
#                                 clipboard is the process's own, where the
#                                 window system's is the USER's (a hidden
#                                 desktop shares its window station's; a Mac
#                                 account has one): a test that copies must not
#                                 overwrite what the user copied. Only for a
#                                 test that reads no pixels (offscreen has no
#                                 GL on Windows).
#   # gui-test: offscreen-only    Every platform: QT_QPA_PLATFORM=offscreen
#                                 (on Linux still under Xvfb). For a test that
#                                 holds only there -- it moves the pointer or
#                                 asks who has the focus -- and says SKIP
#                                 anywhere else.
#   # gui-test: window-manager    Linux under Xvfb only: a window manager on
#                                 the run's display, for a test that needs
#                                 what only one gives -- a window that
#                                 maximizes. GT_WM names the command, or
#                                 openbox on PATH is taken; it starts on the
#                                 display xvfb-run made (scripts/gui-test-wm.sh)
#                                 and ends with the run. None found: the run
#                                 says so in one line and goes on without --
#                                 the test says itself what it then cannot
#                                 claim. Only a marked test gets one: a window
#                                 manager moves where a window lands and who
#                                 has the focus, which every other test would
#                                 see. macOS, Windows and --window: no effect.
#   # gui-test: wayland           Linux: no Xvfb; a private headless GNOME
#                                 Shell instead, the test a native Wayland
#                                 client of it (scripts/gui-test-wayland.sh:
#                                 its own bus, HOME, XDG and runtime folders,
#                                 ended with the run). No gnome-shell, or one
#                                 that does not come up: the run is a SKIP
#                                 with the reason. macOS: a SKIP, nothing
#                                 started. With --window: refused. Windows
#                                 (gui-test.cmd): no effect, the test says
#                                 SKIP itself off Wayland.
#   # gui-test: wayland-session   Linux: as `wayland`, but the compositor runs
#                                 inside Xvfb's display, so the test sees a
#                                 Wayland session with an X server beside it
#                                 (DISPLAY and WAYLAND_DISPLAY both set) and
#                                 QT_QPA_PLATFORM is the caller's, unset by
#                                 default: the program picks its platform as
#                                 on a desktop. The same SKIPs and refusals.
#
# GT_SEED_CFG=<user.cfg>: the run's own profile starts from a copy of it (in
# the run's isolated home, never the user's) -- for a preference the main
# window takes when it is built. Named and missing, the run fails at once.
#
# GT_ADDONS=<a Mod folder>: linked as the Mod folder of the run's own home,
# as gui-test.cmd does, so the addons in it load as a user's would. Only the
# run's made home is ever given the link, never a profile of the user's.
# Named and missing, the run fails at once. The addons are run in place: a
# Python cache they write lands in that folder.
#
# GT_NEUTRAL_HOME=1: the run's home, temporary and XDG folders in a fresh
# /tmp/fc-shot.XXXXXX instead of under the output folder, removed after the
# run -- for pictures that get published (the manual's, the guides'): what
# FreeCAD shows of its paths then names neither the account nor the box's
# folders. gui-test.cmd: %PUBLIC%\fc-shot.<n>.
#
# GT_PRIVATE_DISPLAY=1 is set for the test when the display is this run's own
# (its Xvfb, or the headless compositor it started): only there may a test
# write or read the clipboard. On the user's display (--window), on macOS
# and on Windows the clipboard is the user's, and a test leaves it alone.
# GT_FORCE_WAYLAND=1 (Linux): a test that would run on xcb under Xvfb runs as
# a native Wayland client of the private headless compositor instead, exactly
# as a `# gui-test: wayland` test does -- for running the suite natively on
# demand. A test marked `offscreen-only` or `wayland-session` keeps its own
# platform, and with --window the switch does nothing. What a native run
# cannot show headless (menus and drags need real input) is in
# docs/Testing.md, "Running the GUI suite natively on Wayland".
set -u
# HOME unset -- a caller that cleared the environment, `env -i` -- stopped
# the script part way, at the first line that read it ("HOME: unbound
# variable"), and the conda wrapper reads it too. The account's own home is
# what HOME would have said, and bash finds it without HOME (a tilde with
# HOME unset is the password database's). Nothing of the user's profile
# depends on it: the run's FreeCAD homes are its own, below.
if [ -z "${HOME:-}" ]; then
    HOME=$(cd ~ 2>/dev/null && pwd -P)
    if [ -z "$HOME" ]; then
        echo "GUI TEST FAILED: HOME is not set, and this account has no home directory"
        exit 2
    fi
    export HOME
    echo "gui-test: HOME was not set; the account's home is taken: $HOME"
fi
REPO=$(cd "$(dirname "$0")/.." && pwd)
RUN="$REPO/.conda/run.sh"
# The GUI lock: what one session's runs and another's agree on, so a gate
# that needs the box to itself is not run beside someone's ctest. A gate
# holds the lock EXCLUSIVE -- scripts/gui-test-registered.py does, for its
# whole column -- and every run of this script takes it SHARED: ctest's GUI
# rows still run side by side with each other, but queue behind a gate, and
# a gate waits for the rows that were running when it asked. GT_LOCK_HELD=1:
# the caller holds the lock already (gui-test-registered.py sets it for its
# runs). GT_LOCK_EXCLUSIVE=1: this run takes it exclusive itself. A run that
# cannot have it within GT_LOCK_WAIT seconds (default 3600) exits 3 having
# started nothing. Without flock(1) -- macOS by default -- no lock, as before.
#
# A hold reserves the GUI for one session for longer than a run (its gate
# of many): while the file GT_HOLD_FILE exists, a run starts nothing and
# exits 4, "held" (GT_HELD_EXIT: ctest's rows say 77, a skip with the
# reason) -- unless GT_HOLD_TOKEN equals the file's first line, the token its
# owner wrote there. A hold is looked at again once the lock is had, so one
# made while a run waited holds that run too.
GT_LOCK_FILE=${GT_LOCK_FILE:-/var/tmp/gui-test-registered.$(id -u).lock}
GT_HOLD_FILE=${GT_HOLD_FILE:-/var/tmp/gui-test-registered.$(id -u).hold}
if [ -e "$GT_HOLD_FILE" ]; then
    HOLD_OWNER=
    read -r HOLD_OWNER < "$GT_HOLD_FILE" 2> /dev/null || true
    if [ -z "${GT_HOLD_TOKEN:-}" ] || [ "$GT_HOLD_TOKEN" != "$HOLD_OWNER" ]; then
        echo "SKIP gui-test: held: $GT_HOLD_FILE (${HOLD_OWNER:-no owner named}): nothing started"
        exit "${GT_HELD_EXIT:-4}"
    fi
fi
if [ -z "${GT_LOCK_HELD:-}" ]; then
    if command -v flock > /dev/null 2>&1; then
        LOCK_MODE=-s
        [ "${GT_LOCK_EXCLUSIVE:-0}" != 0 ] && LOCK_MODE=-x
        if ! flock -n $LOCK_MODE "$GT_LOCK_FILE" true 2> /dev/null; then
            echo "gui-test: $GT_LOCK_FILE is held by another run;" \
                 "waiting for it (at most ${GT_LOCK_WAIT:-3600} s)"
        fi
        # flock holds the lock for the whole run; -o: what the run starts
        # does not, so a FreeCAD left behind cannot keep it
        GT_LOCK_HELD=1 exec flock $LOCK_MODE -o -E 3 -w "${GT_LOCK_WAIT:-3600}" \
            "$GT_LOCK_FILE" "$BASH" "$0" "$@"
    fi
    echo "gui-test: no flock(1) here: this run takes no GUI lock"
fi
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
VDESK=0
GL=()
while [ $# -gt 0 ]; do
    case "$1" in
        --timeout) TIMEOUT=$2; shift 2;;
        --window) WINDOW=1; shift;;
        --vdesk) VDESK=1; shift;;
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
# A seed named and not there fails the run: started on an empty profile
# instead, a test that needs it says SKIP or passes for the wrong reason.
if [ -n "${GT_SEED_CFG:-}" ] && [ ! -f "$GT_SEED_CFG" ]; then
    echo "GUI TEST FAILED: GT_SEED_CFG names no file: $GT_SEED_CFG"
    exit 2
fi
# The same for an addons folder: without it the test runs with none
if [ -n "${GT_ADDONS:-}" ] && [ ! -d "$GT_ADDONS" ]; then
    echo "GUI TEST FAILED: GT_ADDONS names no folder: $GT_ADDONS"
    exit 2
fi
SCRIPT=$(cd "$(dirname "$SCRIPT")" && pwd)/$(basename "$SCRIPT")
# As many open files as macOS gives a program started from the Finder. A shell's
# limit can be a million, and each child process a run starts then closes a
# million numbers before it begins: 0.15 s of the first OK that hands work to a
# worker (register 941), which no user has.
if [ "$(uname -s)" = Darwin ]; then
    ulimit -Sn 256
fi
# The platform: xcb under xvfb (or in --window), and the window system's own
# on macOS -- except for a script with a line `# gui-test: offscreen-only`,
# one that moves the pointer or asks who has the focus and so holds only on
# QT_QPA_PLATFORM=offscreen, and says SKIP anywhere else; gui-test.cmd runs
# it offscreen too. `# gui-test: offscreen` alone is the clipboard: on macOS
# it runs offscreen as well, where the clipboard is the process's own and not
# the account's (on Linux Xvfb is the run's own; gui-test.cmd does the same
# on Windows).
PLATFORM_ENV=()
LINUX_PLATFORM=xcb
if grep -q '^# gui-test: offscreen-only' "$SCRIPT"; then
    PLATFORM_ENV=(QT_QPA_PLATFORM=offscreen)
    LINUX_PLATFORM=offscreen
elif grep -q '^# gui-test: offscreen' "$SCRIPT" && [ "$(uname -s)" = Darwin ]; then
    PLATFORM_ENV=(QT_QPA_PLATFORM=offscreen)
fi
# A window manager, for the script that asks for one and only under Xvfb:
# WM_WRAP is empty everywhere else, and the Xvfb command line is then what it
# was. The command is one word here (GT_WM, or openbox found on PATH); what
# starts it on the run's display is scripts/gui-test-wm.sh, inside xvfb-run.
WM_WRAP=()
if grep -q '^# gui-test: window-manager' "$SCRIPT" && [ "$(uname -s)" != Darwin ] \
        && [ "$WINDOW" = 0 ]; then
    WM_CMD=${GT_WM:-}
    if [ -z "$WM_CMD" ]; then
        WM_CMD=$(command -v openbox 2>/dev/null || true)
    fi
    # its first word is what has to be there to run
    if [ -n "$WM_CMD" ] && command -v "${WM_CMD%% *}" > /dev/null 2>&1; then
        WM_WRAP=(bash "$REPO/scripts/gui-test-wm.sh" "$WM_CMD")
        echo "gui-test: a window manager for this test: $WM_CMD"
    else
        echo "gui-test: this test asks for a window manager and none was found" \
             "(GT_WM${GT_WM:+=$GT_WM}, or openbox on PATH): it runs without one"
    fi
fi
# A Wayland test: the script's line `# gui-test: wayland`. Its display is a
# private headless compositor (scripts/gui-test-wayland.sh), which --window's
# desktop X server cannot stand in for.
WAYLAND=0
if grep -qE '^# gui-test: wayland[[:space:]]*$' "$SCRIPT"; then
    WAYLAND=1
elif grep -qE '^# gui-test: wayland-session[[:space:]]*$' "$SCRIPT"; then
    WAYLAND=2
elif [ -n "${GT_FORCE_WAYLAND:-}" ] && [ "$GT_FORCE_WAYLAND" != 0 ] \
        && [ "$LINUX_PLATFORM" = xcb ] && [ "$WINDOW" = 0 ] \
        && [ "$(uname -s)" = Linux ]; then
    # asked for: an xcb test as a native client (the header, GT_FORCE_WAYLAND)
    WAYLAND=1
    echo "gui-test: GT_FORCE_WAYLAND: this test runs as a native Wayland client"
fi
if [ "$VDESK" = 1 ]; then
    if [ "$(uname -s)" != Linux ]; then
        echo "--vdesk runs on Linux only"
        exit 2
    fi
    if [ "$WINDOW" = 1 ]; then
        echo "--vdesk and --window are two different displays: name one"
        exit 2
    fi
    if [ "$WAYLAND" != 0 ]; then
        echo "a Wayland test (# gui-test: wayland) runs on its own headless compositor;" \
             "--vdesk does not apply to it"
        exit 2
    fi
fi
if [ "$WAYLAND" != 0 ]; then
    if [ "$WINDOW" = 1 ]; then
        echo "a Wayland test (# gui-test: wayland) runs on its own headless compositor;" \
             "--window does not apply to it"
        exit 2
    fi
fi
# A slower build -- AddressSanitizer's, 2 to 3 times -- gets proportionally
# longer than the test asks for: GT_TIMEOUT_SCALE=3 triples it.
if [ -n "${GT_TIMEOUT_SCALE:-}" ]; then
    TIMEOUT=$(( TIMEOUT * GT_TIMEOUT_SCALE ))
fi

mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
ISO="$OUT/.iso"
# A row's own folder is emptied before the run, as gui-test.cmd does it: what
# an earlier run left made a row fail (a folder it wanted to make) or pass (a
# file it wanted to see written) for the wrong reason (register 1057). Only a
# folder that is provably the row's: one right under Testing/gui of the build
# tree, or one the caller says is this run's own (GT_OWN_OUT=1,
# gui-test-registered.py) and this launcher ran in before -- never one named
# by hand, where somebody may keep the pictures of many runs. Not when it is
# itself a link, and a link in it goes as a link: rm -rf does not follow one.
# The private folder stays for what is kept in it, below. After the run
# everything stays, for a look.
OWN_OUT=
if [ ! -L "$OUT" ]; then
    REAL_OUT=$(cd "$OUT" && pwd -P)
    for tree in "${FC_BUILD:-}" "$BUILD"; do
        [ -n "$tree" ] || continue
        rows=$(cd "$tree/Testing/gui" 2> /dev/null && pwd -P) || continue
        case "$rows" in */Testing/gui) ;; *) continue ;; esac
        [ "$(dirname "$REAL_OUT")" = "$rows" ] && OWN_OUT=$REAL_OUT
    done
    if [ "${GT_OWN_OUT:-}" = 1 ] && [ -d "$ISO" ] && [ -f "$OUT/run.log" ]; then
        OWN_OUT=$REAL_OUT
    fi
fi
# not for a launcher the test itself starts
unset GT_OWN_OUT
case "$OWN_OUT" in
    /?*/?*)
        find "$OWN_OUT" -mindepth 1 -maxdepth 1 ! -name .iso -exec rm -rf {} +
        # a link where the private folder or its cache belongs goes too: the
        # lines below delete inside them
        [ -L "$OWN_OUT/.iso" ] && rm -f "$OWN_OUT/.iso"
        [ -L "$OWN_OUT/.iso/cache" ] && rm -f "$OWN_OUT/.iso/cache"
        if [ -n "$(find "$OWN_OUT" -mindepth 1 -maxdepth 1 ! -name .iso | head -n 1)" ]; then
            echo "GUI TEST FAILED: what an earlier run left cannot be removed: $OWN_OUT"
            exit 2
        fi ;;
esac
# Every run starts fresh: what an earlier run stored -- a theme, a
# language, a window's geometry in Thundereal.conf, and in the application's
# cache the documents' transient folders and what a run that died left to
# recover -- fails the next run of any test that reads a default (a run of
# GuiOmniSearchRecentItems that died once failed every run after it in the
# same directory, 2026-11-04). Only Qt's shader cache is kept, as it only
# makes the start faster; Mesa's is shared, below.
rm -rf "$ISO/user.cfg" "$ISO/config" "$ISO/data"
# GT_SEED_CFG: a user.cfg the test starts from, as gui-test.cmd has it -- for
# a preference the main window takes when it is built, which neither the test
# nor gui-test-profile.py can set (they run after it). The profile adds only
# what is not stored yet.
if [ -n "${GT_SEED_CFG:-}" ]; then
    mkdir -p "$ISO"
    cp "$GT_SEED_CFG" "$ISO/user.cfg" \
        || { echo "GUI TEST FAILED: GT_SEED_CFG not copied: $GT_SEED_CFG"; exit 2; }
fi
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
# GT_NEUTRAL_HOME=1: the run's home, temporary and XDG folders out of the
# output folder, in a folder of their own under /tmp that names nobody --
# for pictures (the manual's, the guides'). FreeCAD says paths under its
# home in the window -- the transaction panel's log, a file dialog -- and
# runs with the home in the account's folders put /home/<account>/... into
# published pictures (2026-12-18). Linked as $ISO/home, so what reads it
# below still finds it; removed after the run.
NEUTRAL=
if [ "${GT_NEUTRAL_HOME:-}" = 1 ]; then
    NEUTRAL=$(mktemp -d /tmp/fc-shot.XXXXXX) \
        || { echo "GUI TEST FAILED: no neutral home"; exit 2; }
    mkdir -p "$NEUTRAL/home" "$NEUTRAL/cache" "$NEUTRAL/config" "$NEUTRAL/data"
    ln -s "$NEUTRAL/home" "$ISO/home"
    echo "gui-test: the run's home $NEUTRAL/home (GT_NEUTRAL_HOME)"
else
    mkdir -p "$ISO/home"
fi
HOMEDIR=${NEUTRAL:+$NEUTRAL/home}
HOMEDIR=${HOMEDIR:-$ISO/home}
XCACHE=${NEUTRAL:+$NEUTRAL/cache}
XCACHE=${XCACHE:-$ISO/cache}
XCONFIG=${NEUTRAL:+$NEUTRAL/config}
XCONFIG=${XCONFIG:-$ISO/config}
XDATA=${NEUTRAL:+$NEUTRAL/data}
XDATA=${XDATA:-$ISO/data}
# GT_ADDONS: the folder linked as the made home's Mod, as gui-test.cmd has it
# (rm -rf above takes an earlier run's link, never what it points to). The
# home must be the run's own, under the output folder and in none of the
# user's profile folders: the link is never made anywhere else.
if [ -n "${GT_ADDONS:-}" ]; then
    MADE=$(cd "$ISO/home" && pwd -P)
    if [ -n "$NEUTRAL" ] && [ "$MADE" = "$(cd "$NEUTRAL/home" && pwd -P)" ]; then
        :   # the neutral home, made above for this run alone
    else
        case "$MADE/" in
            "$(cd "$OUT" && pwd -P)"/*) ;;
            *) echo "GUI TEST FAILED: the run's home $MADE is not under $OUT: no addons linked"
               exit 2;;
        esac
    fi
    for real in "$HOME/.local/share" "$HOME/.config" "$HOME/.FreeCAD" "$HOME/Library"; do
        case "$MADE/" in
            "$real"/*) echo "GUI TEST FAILED: the run's home $MADE is in $real: no addons linked"
                       exit 2;;
        esac
    done
    ln -s "$(cd "$GT_ADDONS" && pwd -P)" "$ISO/home/Mod" \
        || { echo "GUI TEST FAILED: GT_ADDONS not linked: $GT_ADDONS"; exit 2; }
fi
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
# set once: the sweep at the end kills by these (scripts/gui-test-sweep.sh)
readonly RUNTMP ISO OUT BASE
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
# GT_TEMP_LEAF: the made home's temporary folder one folder deeper, named so --
# a document's transient folder (its transaction log among it) then lives
# under that name, as under a deep profile path (Windows' AppData\Local\Temp)
USER_TEMP="$HOMEDIR/temp${GT_TEMP_LEAF:+/$GT_TEMP_LEAF}"
mkdir -p "$USER_TEMP"
HOME_ENV=(FREECAD_USER_HOME="$HOMEDIR" FREECAD_USER_TEMP="$USER_TEMP" TMPDIR="$RUNTMP")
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
#
# The NVIDIA driver's disk cache is shared the same way, in a folder of its
# own beside Mesa's: a run's isolated home starts it empty, so every run
# compiled each Vulkan pipeline from nothing -- the first see-through draw
# of a session (the transparent pass's pipeline) held one frame 0.43-0.47 s
# on dell's RTX in every run, and 0.11 s with the cache kept (register 740).
# A user's own session keeps that cache in their home and pays it once.
MESA_CACHE=${GT_MESA_CACHE-"${XDG_CACHE_HOME:-$HOME/.cache}/thundereal-gui-test"}
MESA_ENV=()
if [ -n "$MESA_CACHE" ]; then
    mkdir -p "$MESA_CACHE" "$MESA_CACHE/nvidia"
    MESA_ENV=(MESA_SHADER_CACHE_DIR="$MESA_CACHE"
              __GL_SHADER_DISK_CACHE=1
              __GL_SHADER_DISK_CACHE_PATH="$MESA_CACHE/nvidia"
              __GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1)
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
SELF_PG=$(ps -o pgid= -p $$ | tr -d ' ')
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
# scripts/gui-test-sweep.sh: which processes are the run's, and ending them,
# by marks that are provably this run's or by the group alone
SWEEP_BASE_TMP=$BASE
. "$REPO/scripts/gui-test-sweep.sh"
end_run() {
    sweep_end "$(run_group)" "$RUNTMP" "$ISO" "$OUT"
}
if [ "$WAYLAND" != 0 ] && [ "$(uname -s)" != Linux ]; then
    # Nothing is started: the compositor is Linux's
    echo "gui-test: a Wayland test runs on Linux only"
    printf 'SKIP a Wayland test runs on Linux only\nDONE\n' >> "$RESULT"
elif [ "$(uname -s)" = Darwin ]; then
    # macOS: no X server and no xvfb -- the window is the platform's own,
    # as the tests are run on the mac -- and no timeout(1): a watchdog
    # ends the process, found by its own user.cfg, at the deadline, and
    # the run reads as one that timed out. The process runs in the
    # foreground: launched in the background and waited for, it exited 1
    # where the same run in the foreground exits 0.
    #
    # The watchdog holds no output of the launcher's, and its sleep goes
    # with it. Killed at the end of a run, the subshell used to leave its
    # sleep running, an orphan with the launcher's stdout -- and a caller
    # that reads that pipe to its end, ctest, waited for it: every test
    # under ctest took its whole --timeout, however soon it wrote DONE
    # (2026-12-01, the seven registered offscreen tests: 180 s each).
    rm -f "$ISO/timed-out"
    ( nap=
      trap '[ -n "$nap" ] && kill "$nap" 2>/dev/null; exit 0' TERM
      # a sleep the trap can end: waited for, not run in the foreground
      pause() { sleep "$1" & nap=$!; wait "$nap"; nap=; }
      pause "$TIMEOUT"; touch "$ISO/timed-out"
      pg=$(run_group)
      # the group only when it is one of this run's: a number, not 0 or 1,
      # not the launcher's own
      case "$pg" in ''|*[!0-9]*|0|1|"$SELF_PG") pg= ;; esac
      if [ -n "$pg" ]; then kill -TERM -- "-$pg"; else pkill -TERM -f -- "$ISO/user.cfg"; fi
      pause 15
      if [ -n "$pg" ]; then kill -KILL -- "-$pg"; else pkill -KILL -f -- "$ISO/user.cfg"; fi
    ) </dev/null >/dev/null 2>&1 &
    watchdog=$!
    # (each array spelled so that bash 3.2, macOS's, takes an empty one
    # under set -u)
    env ${MESA_ENV[@]+"${MESA_ENV[@]}"} ${FONT_ENV[@]+"${FONT_ENV[@]}"} "${HOME_ENV[@]}" \
        ${PLATFORM_ENV[@]+"${PLATFORM_ENV[@]}"} \
        XDG_CACHE_HOME="$XCACHE" XDG_CONFIG_HOME="$XCONFIG" XDG_DATA_HOME="$XDATA" \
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
        XDG_CACHE_HOME="$XCACHE" XDG_CONFIG_HOME="$XCONFIG" XDG_DATA_HOME="$XDATA" \
        GT_OUT="$OUT" GT_RESULT="$RESULT" GT_PGID_FILE="$PGID_FILE" \
        QT_QPA_PLATFORM="$LINUX_PLATFORM" \
        "${OWN_GROUP[@]}" timeout -k 15 "$TIMEOUT" \
        "$RUN" "$FCBIN" --user-cfg "$ISO/user.cfg" \
        "$REPO/scripts/gui-test-profile.py" "$SCRIPT" \
        > "$LOG" 2>&1 </dev/null
elif [ "$VDESK" = 1 ]; then
    env -u WAYLAND_DISPLAY "${GL[@]}" "${MESA_ENV[@]}" "${FONT_ENV[@]}" \
        "${HOME_ENV[@]}" \
        XDG_CACHE_HOME="$ISO/cache" XDG_CONFIG_HOME="$ISO/config" XDG_DATA_HOME="$ISO/data" \
        GT_OUT="$OUT" GT_RESULT="$RESULT" GT_PGID_FILE="$PGID_FILE" GT_PRIVATE_DISPLAY=1 \
        QT_QPA_PLATFORM="$LINUX_PLATFORM" \
        "${OWN_GROUP[@]}" timeout -k 15 "$TIMEOUT" \
        bash "$REPO/scripts/gui-test-wayland.sh" --vdesk \
        "$RUN" "$FCBIN" --user-cfg "$ISO/user.cfg" \
        "$REPO/scripts/gui-test-profile.py" "$SCRIPT" \
        > "$LOG" 2>&1 </dev/null
elif [ "$WAYLAND" = 1 ]; then
    env "${GL[@]}" "${MESA_ENV[@]}" "${FONT_ENV[@]}" \
        "${HOME_ENV[@]}" \
        XDG_CACHE_HOME="$XCACHE" XDG_CONFIG_HOME="$XCONFIG" XDG_DATA_HOME="$XDATA" \
        GT_OUT="$OUT" GT_RESULT="$RESULT" GT_PGID_FILE="$PGID_FILE" GT_PRIVATE_DISPLAY=1 \
        "${OWN_GROUP[@]}" timeout -k 15 "$TIMEOUT" \
        bash "$REPO/scripts/gui-test-wayland.sh" \
        "$RUN" "$FCBIN" --user-cfg "$ISO/user.cfg" \
        "$REPO/scripts/gui-test-profile.py" "$SCRIPT" \
        > "$LOG" 2>&1 </dev/null
elif [ "$WAYLAND" = 2 ]; then
    env -u WAYLAND_DISPLAY "${GL[@]}" "${MESA_ENV[@]}" "${FONT_ENV[@]}" \
        "${HOME_ENV[@]}" \
        XDG_CACHE_HOME="$XCACHE" XDG_CONFIG_HOME="$XCONFIG" XDG_DATA_HOME="$XDATA" \
        GT_OUT="$OUT" GT_RESULT="$RESULT" GT_PGID_FILE="$PGID_FILE" GT_PRIVATE_DISPLAY=1 \
        "${OWN_GROUP[@]}" timeout -k 15 "$TIMEOUT" \
        xvfb-run -a -s "-screen 0 1280x1024x24" \
        bash "$REPO/scripts/gui-test-wayland.sh" --with-x11 \
        "$RUN" "$FCBIN" --user-cfg "$ISO/user.cfg" \
        "$REPO/scripts/gui-test-profile.py" "$SCRIPT" \
        > "$LOG" 2>&1 </dev/null
else
    env -u WAYLAND_DISPLAY "${GL[@]}" "${MESA_ENV[@]}" "${FONT_ENV[@]}" \
        "${HOME_ENV[@]}" \
        XDG_CACHE_HOME="$XCACHE" XDG_CONFIG_HOME="$XCONFIG" XDG_DATA_HOME="$XDATA" \
        GT_OUT="$OUT" GT_RESULT="$RESULT" GT_PGID_FILE="$PGID_FILE" GT_PRIVATE_DISPLAY=1 \
        QT_QPA_PLATFORM="$LINUX_PLATFORM" \
        "${OWN_GROUP[@]}" timeout -k 15 "$TIMEOUT" \
        xvfb-run -a -s "-screen 0 1280x1024x24" \
        "${WM_WRAP[@]}" \
        "$RUN" "$FCBIN" --user-cfg "$ISO/user.cfg" \
        "$REPO/scripts/gui-test-profile.py" "$SCRIPT" \
        > "$LOG" 2>&1 </dev/null
fi
status=$?
end_run

echo "---- $RESULT"
cat "$RESULT"
echo "---- exit status $status"

# GT_NEUTRAL_HOME: what the run left in its home that the end checks are
# about -- a crash log or dump, the leftovers in FreeCAD's temporary folder --
# comes back into the output folder before the neutral home is removed, so
# the guard counts it and it stays for a look as any run's does. Left in the
# neutral home, it went with it: a crash reported clean and its stack was
# deleted (dwin, 2026-12-19).
if [ -n "$NEUTRAL" ]; then
    rm -f "$ISO/home"    # the link
    mkdir -p "$ISO/home/temp"
    find "$NEUTRAL/home" -mindepth 1 -maxdepth 1 -name 'crash*' -exec mv -t "$ISO/home" {} +
    find "$NEUTRAL/home/temp" -mindepth 1 -maxdepth 1 -exec mv -t "$ISO/home/temp" {} +
fi
# A crash log or dump FreeCAD wrote in its home (<UserAppData>crash.log,
# crash.dmp, MainGui.cpp). Reported; an entry that says FATAL (CrashLog.cpp)
# fails the test below -- a fault met while the program closes can be caught
# there and the exit status still be 0. One that says CAUGHT does not: a
# worker that crashed, which the program outlived.
fatal=
for f in "$ISO/home"/crash*; do
    [ -f "$f" ] || continue
    echo "gui-test: crash file left: $f"
    case $f in
        *.log) grep -q "^===== .*  FATAL " "$f" && fatal=$f ;;
    esac
done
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
# The neutral home goes: /tmp is not where a run's leftovers are kept for a
# look (what the checks are about was taken out of it above)
if [ -n "$NEUTRAL" ]; then
    rm -rf "$NEUTRAL"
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
if [ "$status" != 0 ] || [ -n "$fatal" ]; then
    [ "$status" != 0 ] \
        && echo "GUI TEST FAILED: the process wrote DONE but exited with status $status"
    [ -n "$fatal" ] \
        && echo "GUI TEST FAILED: the process wrote DONE but its crash log says FATAL: $fatal"
    echo "---- tail of $LOG"
    tail -n 40 "$LOG"
    exit 1
fi
# DONE and no claim: neither a PASS nor a SKIP line. A test that threw before
# its first claim and still wrote DONE judged nothing, and was reported OK
# (register 409); NOTE and INFO lines are not claims
if ! grep -q "^PASS\|^SKIP" "$RESULT"; then
    echo "GUI TEST FAILED: DONE with no claim (no PASS or SKIP line)"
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
