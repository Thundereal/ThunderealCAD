#!/bin/bash
# The GUI test launcher's window manager (scripts/gui-test.sh, for a script
# with a line `# gui-test: window-manager`): run inside xvfb-run, so DISPLAY
# and XAUTHORITY are the run's own display's.
#
#   gui-test-wm.sh <window manager command> <the test's command...>
#
# Starts the window manager, waits until the root window names it
# (_NET_SUPPORTING_WM_CHECK) -- 5 s at most, and no longer than it lives --
# and then becomes the test's command. The window manager is a process of the
# run's group: it goes when xvfb-run takes the display away, and the
# launcher's sweep ends it if it did not. What it prints is in wm.log beside
# the run's log. A window manager that does not come up is said in a line and
# is no failure here: the test goes on and says what it cannot claim.
set -u
WM=$1
shift
WMLOG=/dev/null
if [ -n "${GT_OUT:-}" ] && [ -d "$GT_OUT" ]; then
    WMLOG="$GT_OUT/wm.log"
fi
bash -c "exec $WM" > "$WMLOG" 2>&1 < /dev/null &
wm=$!
up=0
if command -v xprop > /dev/null 2>&1; then
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 \
             26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 43 44 45 46 47 48 49 50; do
        if xprop -root _NET_SUPPORTING_WM_CHECK 2> /dev/null | grep -q 'window id'; then
            up=1
            break
        fi
        kill -0 "$wm" 2> /dev/null || break
        sleep 0.1
    done
else
    # nothing to ask the display with: a moment, and whether it still runs
    sleep 1
    kill -0 "$wm" 2> /dev/null && up=1
fi
if [ "$up" = 1 ]; then
    echo "gui-test: the window manager is up on $DISPLAY (pid $wm)"
elif kill -0 "$wm" 2> /dev/null; then
    echo "gui-test: the window manager did not answer on $DISPLAY within 5 s; the test goes on"
else
    echo "gui-test: the window manager ended at once (see $WMLOG); the test goes on without one"
fi
exec "$@"
