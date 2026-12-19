#!/bin/bash
# The GUI test launcher's Wayland display (scripts/gui-test.sh, for a script
# with a line `# gui-test: wayland`): a private headless GNOME Shell, and the
# test's command run on it as a native Wayland client.
#
#   gui-test-wayland.sh [--with-x11 | --vdesk] <the test's command...>
#
# --with-x11 (`# gui-test: wayland-session`, run inside xvfb-run): DISPLAY is
# kept and QT_QPA_PLATFORM left as the caller has it, XDG_SESSION_TYPE is
# wayland, so the command sees a Wayland desktop session with an X server
# (Xvfb standing in for Xwayland) beside it and picks its platform itself.
#
# --vdesk (gui-test.sh --vdesk): the same private shell with its Xwayland,
# a virtual monitor of GT_VDESK_SIZE (1920x1080 by default), and the command
# an X client of that Xwayland (DISPLAY, XAUTHORITY; QT_QPA_PLATFORM as the
# caller set it). The shell composites on the GPU's render node and its
# Xwayland hands X clients the GPU's GL, so a test draws on the real GPU
# with no monitor and no desktop session. GT_VDESK=1 and GT_VDESK_BUS (the
# private bus) are set for the command: an X read of this screen is all
# black (rootless Xwayland), so a test reads its pictures through the
# shell's screenshot service on that bus (tests/gui/vdesk_screen.py).
#
# Linux only. The compositor is `gnome-shell --headless --virtual-monitor
# 1280x1024 --no-x11` (with --vdesk: its Xwayland kept, the monitor
# GT_VDESK_SIZE), on a session bus of its own (dbus-run-session), with a
# HOME, XDG_CONFIG/DATA/CACHE/STATE_HOME and XDG_RUNTIME_DIR of its own under
# the run's temporary folder: it never sees the desktop's bus, settings or
# runtime folder, so the desktop session -- if there is one -- is not
# touched. The test's command keeps the launcher's environment, with
# XDG_RUNTIME_DIR, WAYLAND_DISPLAY and the session bus pointed at the
# private ones, DISPLAY unset and QT_QPA_PLATFORM=wayland. The shell's
# Overview, open at its start, is closed before the command runs, so the
# command's window gets the keyboard focus as on a desktop.
#
# The compositor and everything its bus started run in a process group of
# their own; it is ended when the command is, however the command ends, and
# then anything still holding the private runtime folder. If this script is
# itself killed, the launcher's sweep finds them by GT_OUT in their
# environment.
#
# No gnome-shell, or one that does not come up within 30 s: the result file
# gets a SKIP line with the reason and DONE, and the command is not run --
# the launcher counts it as skipped. What the compositor prints is in
# wayland.log beside the run's log, with the device it took.
set -u
WITH_X11=0
VDESK=0
if [ "${1:-}" = --with-x11 ]; then
    WITH_X11=1
    shift
elif [ "${1:-}" = --vdesk ]; then
    VDESK=1
    shift
fi
if [ "$(uname -s)" != Linux ]; then
    echo "gui-test: a Wayland test runs on Linux only" >&2
    exit 2
fi
RESULT=${GT_RESULT:?gui-test-wayland.sh runs under scripts/gui-test.sh}
WLLOG=/dev/null
if [ -n "${GT_OUT:-}" ] && [ -d "$GT_OUT" ]; then
    WLLOG="$GT_OUT/wayland.log"
fi
skip() {
    echo "gui-test: $1"
    printf 'SKIP %s\nDONE\n' "$1" >> "$RESULT"
    exit 0
}
SHELL_BIN=$(command -v gnome-shell 2>/dev/null || true)
[ -n "$SHELL_BIN" ] || skip "no gnome-shell on PATH: a Wayland test needs its headless compositor"
# the system's, with the system's daemon and service files (SHELL_KEEP, below)
DBUS_RUN=$(PATH=/usr/local/bin:/usr/bin:/bin command -v dbus-run-session 2> /dev/null || true)
[ -n "$DBUS_RUN" ] \
    || skip "no dbus-run-session on PATH: the compositor needs a session bus of its own"

# Under the run's temporary folder (TMPDIR, set by the launcher): short, so the
# socket's path fits, and swept with the run.
WL=$(mktemp -d "${TMPDIR:-/tmp}/wl.XXXXXX") || { echo "gui-test: no folder for the compositor"; exit 2; }
mkdir -p "$WL/home" "$WL/config" "$WL/data" "$WL/cache" "$WL/state" "$WL/run"
chmod 700 "$WL/run"
SOCKET=gt-wayland
BUS_FILE="$WL/bus"
GROUP_FILE="$WL/group"
SHELL_ARGS=(--headless --virtual-monitor 1280x1024 --wayland-display "$SOCKET" --no-x11)
if [ "$VDESK" = 1 ]; then
    SHELL_ARGS=(--headless --virtual-monitor "${GT_VDESK_SIZE:-1920x1080}"
                --wayland-display "$SOCKET")
fi
# The X displays the shell's Xwayland takes (--vdesk), "N" each, as its log
# names them; their lock files and sockets in /tmp are the shell's, and are
# taken away at the end if a killed Xwayland left them
X_DISPLAYS=()

# In a session and group of its own (setsid), so the end takes the compositor
# and every service its bus activated together. The group's id is read from
# inside it: setsid forks when it is started as a group leader, and then $! is
# not the group.
# The shell (and, with --vdesk, its Xwayland) in the system's environment,
# not the caller's. Run from inside the conda env (--vdesk, 2026-12-19), the
# shell found conda's dbus-run-session and dbus-daemon first on PATH and
# conda's GSETTINGS_SCHEMA_DIR; its services then timed out one by one, the
# Overview would not close, and the X client waited on the shell until the
# deadline. The Wayland tests' shell got the caller's environment too, and
# passed, but on the same footing. GT_OUT is kept: the launcher's sweep finds
# what is left by it. Only the command below gets the caller's environment.
SHELL_KEEP=(PATH=/usr/local/bin:/usr/bin:/bin LANG="${LANG:-C.UTF-8}"
            USER="${USER:-$(id -un)}" GT_OUT="${GT_OUT:-}")
# and the GL driver's choice, which is the launcher's (--gl: Mesa's D3D12 on
# WSL) and the shell composites with: MESA_*, LIBGL_*, GALLIUM_*, __GLX_*,
# __EGL_*, __GL_*
while IFS= read -r name; do
    SHELL_KEEP+=("$name=${!name}")
done < <(compgen -e | grep -E '^(MESA_|LIBGL_|GALLIUM_|__GLX_|__EGL_|__GL_)')
env -i "${SHELL_KEEP[@]}" \
    HOME="$WL/home" XDG_CONFIG_HOME="$WL/config" XDG_DATA_HOME="$WL/data" \
    XDG_CACHE_HOME="$WL/cache" XDG_STATE_HOME="$WL/state" XDG_RUNTIME_DIR="$WL/run" \
    GT_WL_BUS_FILE="$BUS_FILE" GT_WL_GROUP_FILE="$GROUP_FILE" \
    setsid "$DBUS_RUN" -- bash -c \
        'ps -o pgid= -p $$ | tr -d " " > "$GT_WL_GROUP_FILE"
         echo "$DBUS_SESSION_BUS_ADDRESS" > "$GT_WL_BUS_FILE"; exec "$0" "$@"' \
        "$SHELL_BIN" "${SHELL_ARGS[@]}" \
    > "$WLLOG" 2>&1 < /dev/null &
leader=$!

stop_compositor() {
    local group
    group=$(cat "$GROUP_FILE" 2> /dev/null)
    case "$group" in ''|*[!0-9]*|0|1) group= ;; esac
    # never this script's own group (the run's)
    [ -n "$group" ] && [ "$group" = "$(ps -o pgid= -p $$ | tr -d ' ')" ] && group=
    if [ -n "$group" ]; then
        kill -TERM -- "-$group" 2> /dev/null
        for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
            pgrep -g "$group" > /dev/null 2>&1 || break
            sleep 0.25
        done
        kill -KILL -- "-$group" 2> /dev/null
    fi
    kill -KILL "$leader" 2> /dev/null
    # anything that left the group and still holds the private runtime folder
    for p in $(pgrep -u "$(id -u)" 2> /dev/null); do
        if { tr '\0' '\n' < "/proc/$p/environ"; } 2> /dev/null \
                | grep -qxF "XDG_RUNTIME_DIR=$WL/run"; then
            echo "gui-test: ended $p, left by the compositor: $(ps -o comm= -p "$p" 2> /dev/null)"
            kill -KILL "$p" 2> /dev/null
        fi
    done
    # an Xwayland ended by KILL leaves its lock and socket: they go only when
    # the lock names a process that is gone and was the shell's
    local n pid
    for n in ${X_DISPLAYS[@]+"${X_DISPLAYS[@]}"}; do
        pid=$(tr -d ' \n' < "/tmp/.X$n-lock" 2> /dev/null)
        case "$pid" in ''|*[!0-9]*) continue;; esac
        [ "$pid" = "${X_OWNER:-}" ] || continue
        kill -0 "$pid" 2> /dev/null && continue
        rm -f "/tmp/.X$n-lock" "/tmp/.X11-unix/X$n"
    done
    rm -rf "$WL"
}
trap stop_compositor EXIT
trap 'exit 143' TERM INT HUP

up=0
for _ in $(seq 1 300); do
    if [ -S "$WL/run/$SOCKET" ] && [ -s "$BUS_FILE" ]; then
        up=1
        break
    fi
    kill -0 "$leader" 2> /dev/null || break
    sleep 0.1
done
if [ "$up" != 1 ]; then
    why="the headless gnome-shell did not come up within 30 s"
    kill -0 "$leader" 2> /dev/null || why="the headless gnome-shell ended at once"
    last=$(grep -v '^\s*$' "$WLLOG" 2> /dev/null | tail -n 1 | cut -c1-160)
    skip "$why${last:+ (last line: $last)}"
fi
device=$(grep -m1 -E 'selected as primary' "$WLLOG" 2> /dev/null)
[ -n "$device" ] || device=$(grep -m1 -E 'Created .* renderer|surfaceless' "$WLLOG" 2> /dev/null)
device=$(printf '%s' "$device" | sed -E 's/^.*: [0-9:.]+: //' | cut -c1-120)
echo "gui-test: a headless gnome-shell on Wayland display $SOCKET${device:+ ($device)}"
BUS=$(cat "$BUS_FILE")

# --vdesk: the shell's Xwayland, its display read from the log and its
# authority file from the private runtime folder
if [ "$VDESK" = 1 ]; then
    XDISP= XAUTH=
    for _ in $(seq 1 200); do
        line=$(grep -m1 'Using public X11 display' "$WLLOG" 2> /dev/null)
        XAUTH=$(ls "$WL/run"/.mutter-Xwaylandauth.* 2> /dev/null | head -n 1)
        if [ -n "$line" ] && [ -n "$XAUTH" ]; then
            XDISP=$(printf '%s' "$line" | sed -nE 's/.*public X11 display :([0-9]+).*/\1/p')
            managed=$(printf '%s' "$line" | sed -nE 's#.*/tmp/\.X11-unix/X([0-9]+).*#\1#p')
            X_DISPLAYS=($XDISP $managed)
            break
        fi
        kill -0 "$leader" 2> /dev/null || break
        sleep 0.1
    done
    [ -n "$XDISP" ] || skip "the headless gnome-shell gave no X display within 20 s"
    X_OWNER=$(tr -d ' \n' < "/tmp/.X$XDISP-lock" 2> /dev/null)
    echo "gui-test: --vdesk: X display :$XDISP of the private shell, monitor" \
         "${GT_VDESK_SIZE:-1920x1080}"
fi

# The shell starts in the Overview, as a session does at login: there no
# window has the keyboard focus, so the test's window never had it either --
# activateWindow() does nothing on Wayland, and the compositor takes the
# clipboard only from the client with the focus. Six tests of the suite run
# natively failed or skipped on that alone (2026-12-04, docs/Testing.md). The Overview
# is closed here, on the compositor's own bus, once the shell has opened it;
# the window the test then maps gets the focus as on a desktop.
overview() {
    gdbus call --address "$BUS" --dest org.gnome.Shell --object-path /org/gnome/Shell \
        --method org.freedesktop.DBus.Properties."$1" org.gnome.Shell OverviewActive \
        ${2:+"$2"} 2> /dev/null
}
if command -v gdbus > /dev/null 2>&1; then
    said="the Overview was not seen open within 10 s: left as it is"
    for _ in $(seq 1 100); do
        case "$(overview Get)" in
            *true*)
                overview Set "<false>" > /dev/null
                sleep 0.5
                case "$(overview Get)" in
                    *false*) said="the Overview closed";;
                    *) said="the Overview did not close";;
                esac
                break;;
        esac
        sleep 0.1
    done
    echo "gui-test: $said"
else
    echo "gui-test: no gdbus on PATH: the Overview is left open, and no window has the focus"
fi

if [ "$VDESK" = 1 ]; then
    env -u WAYLAND_DISPLAY DISPLAY=":$XDISP" XAUTHORITY="$XAUTH" \
        XDG_RUNTIME_DIR="$WL/run" DBUS_SESSION_BUS_ADDRESS="$BUS" \
        GT_VDESK=1 GT_VDESK_BUS="$BUS" \
        "$@"
elif [ "$WITH_X11" = 1 ]; then
    echo "gui-test: with an X server too (DISPLAY=${DISPLAY:-unset}), QT_QPA_PLATFORM" \
         "${QT_QPA_PLATFORM:-unset}"
    env XDG_RUNTIME_DIR="$WL/run" WAYLAND_DISPLAY="$SOCKET" XDG_SESSION_TYPE=wayland \
        DBUS_SESSION_BUS_ADDRESS="$BUS" \
        "$@"
else
    env -u DISPLAY XDG_RUNTIME_DIR="$WL/run" WAYLAND_DISPLAY="$SOCKET" \
        DBUS_SESSION_BUS_ADDRESS="$BUS" QT_QPA_PLATFORM=wayland \
        "$@"
fi
