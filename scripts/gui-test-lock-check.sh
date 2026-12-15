#!/bin/bash
# gui-test-lock-check.sh: the rows that prove scripts/gui-test.sh's GUI lock
# and holds (docs/Testing.md, "The GUI lock and holds"). Runs FreeCAD a few
# times, two at once in one row, so it takes the account's real GUI lock
# EXCLUSIVE for its whole length (and honours a real hold); the rows
# themselves use a private lock file and hold file, never the real ones.
#
#   scripts/gui-test-lock-check.sh [build tree]
#
# Rows:
#   1. a held run exits 4, says "held", and starts nothing
#   2. a held run under GT_HELD_EXIT=77 (a ctest row's) exits 77
#   3. the hold's owner (GT_HOLD_TOKEN) runs through it
#   4. a run queues behind an exclusive holder, and starts once it lets go
#   5. two runs take the lock shared: they run side by side
#   6. a ctest GUI row queues behind an exclusive holder
#   7. a ctest GUI row under a hold is a skip, not a failure
# Prints PASS/FAIL lines and ends with DONE; exit 1 on any FAIL.
set -u
REPO=$(cd "$(dirname "$0")/.." && pwd)
BUILD=${1:-$REPO/build/conda-relwithdebinfo-801}
export FC_BUILD=$BUILD
W=$(mktemp -d "${TMPDIR:-/tmp}/gt-lock-check.XXXXXX")
fails=0
pass() { echo "PASS $*"; }
fail() { echo "FAIL $*"; fails=$((fails + 1)); }

REAL_LOCK=/var/tmp/gui-test-registered.$(id -u).lock
REAL_HOLD=/var/tmp/gui-test-registered.$(id -u).hold
if [ -e "$REAL_HOLD" ]; then
    read -r owner < "$REAL_HOLD" || true
    if [ -z "${GT_HOLD_TOKEN:-}" ] || [ "$GT_HOLD_TOKEN" != "$owner" ]; then
        echo "held: $REAL_HOLD ($owner): nothing run"
        exit 4
    fi
fi
exec 8> "$REAL_LOCK"
flock -x -w 3600 8 || { echo "the real GUI lock is not free: nothing run"; exit 3; }

# the rows' own lock and hold, and a test that says when it ran
export GT_LOCK_FILE=$W/lock GT_HOLD_FILE=$W/hold
unset GT_LOCK_HELD GT_HOLD_TOKEN GT_HELD_EXIT GT_LOCK_EXCLUSIVE
cat > "$W/t.py" << 'EOF'
import os
import time
from PySide import QtCore
R = os.environ["GT_RESULT"]
with open(R, "a") as f:
    f.write("PASS started %.3f\n" % time.time())
def end():
    with open(R, "a") as f:
        f.write("PASS ended %.3f\nDONE\n" % time.time())
    QtCore.QCoreApplication.quit()
QtCore.QTimer.singleShot(int(float(os.environ.get("T_SLEEP", "0.5")) * 1000), end)
EOF
# GT_CHECK_DRIVER: another gui-test.sh to check (an older one, for the red)
GT=${GT_CHECK_DRIVER:-$REPO/scripts/gui-test.sh}
stamp() { awk -v k="$2" '$1 == "PASS" && $2 == k {print $3}' "$1/result.txt" 2>/dev/null; }

# 1
echo "check-$$" > "$GT_HOLD_FILE"
"$GT" "$W/t.py" "$W/r1" --timeout 120 > "$W/r1.log" 2>&1; rc=$?
if [ $rc = 4 ] && grep -q "held" "$W/r1.log" && [ ! -e "$W/r1/result.txt" ]; then
    pass "1 a held run exits 4 and starts nothing"
else
    fail "1 a held run exits 4 and starts nothing | rc=$rc $(tail -1 "$W/r1.log")"
fi
# 2
GT_HELD_EXIT=77 "$GT" "$W/t.py" "$W/r2" --timeout 120 > "$W/r2.log" 2>&1; rc=$?
[ $rc = 77 ] && pass "2 a ctest row's held run exits 77" \
    || fail "2 a ctest row's held run exits 77 | rc=$rc"
# 3
GT_HOLD_TOKEN="check-$$" "$GT" "$W/t.py" "$W/r3" --timeout 120 > "$W/r3.log" 2>&1; rc=$?
[ $rc = 0 ] && grep -q '^DONE' "$W/r3/result.txt" 2>/dev/null \
    && pass "3 the hold's owner runs through it" \
    || fail "3 the hold's owner runs through it | rc=$rc $(tail -1 "$W/r3.log")"
rm -f "$GT_HOLD_FILE"

# 4
flock -x "$GT_LOCK_FILE" sleep 20 & holder=$!
sleep 1
t0=$(date +%s.%N)
"$GT" "$W/t.py" "$W/r4" --timeout 120 > "$W/r4.log" 2>&1; rc=$?
started=$(stamp "$W/r4" started)
wait $holder
waited=$(awk -v a="$t0" -v b="${started:-0}" 'BEGIN {printf "%.1f", b - a}')
if [ $rc = 0 ] && grep -q "waiting for it" "$W/r4.log" \
        && awk -v w="$waited" 'BEGIN {exit !(w >= 17)}'; then
    pass "4 a run queues behind an exclusive holder | started ${waited} s after it asked"
else
    fail "4 a run queues behind an exclusive holder | rc=$rc waited=${waited} s"
fi

# 5
T_SLEEP=8 "$GT" "$W/t.py" "$W/r5a" --timeout 120 > "$W/r5a.log" 2>&1 & a=$!
sleep 1
T_SLEEP=8 "$GT" "$W/t.py" "$W/r5b" --timeout 120 > "$W/r5b.log" 2>&1 & b=$!
wait $a; ra=$?; wait $b; rb=$?
overlap=$(awk -v s2="$(stamp "$W/r5b" started)" -v e1="$(stamp "$W/r5a" ended)" \
    'BEGIN {print (s2 != "" && e1 != "" && s2 < e1) ? 1 : 0}')
[ $ra = 0 ] && [ $rb = 0 ] && [ "$overlap" = 1 ] \
    && pass "5 two runs share the lock and run side by side" \
    || fail "5 two runs share the lock and run side by side | rc=$ra/$rb overlap=$overlap"

# 6 and 7: a registered row through ctest, as a whole-tree ctest runs it
ROW=${GT_CHECK_ROW:-GuiServeSelectionEcho_tests_run}
flock -x "$GT_LOCK_FILE" sleep 30 & holder=$!
sleep 1
t0=$(date +%s)
(cd "$BUILD" && "$REPO/.conda/run.sh" ctest -R "^$ROW\$" -V) > "$W/r6.log" 2>&1; rc=$?
t1=$(date +%s)
wait $holder
if [ $rc = 0 ] && grep -q "waiting for it" "$W/r6.log" && [ $((t1 - t0)) -ge 29 ]; then
    pass "6 a ctest GUI row queues behind an exclusive holder | $ROW, $((t1 - t0)) s"
else
    fail "6 a ctest GUI row queues behind an exclusive holder | $ROW rc=$rc $((t1 - t0)) s"
fi
echo "someone-else" > "$GT_HOLD_FILE"
(cd "$BUILD" && "$REPO/.conda/run.sh" ctest -R "^$ROW\$" -V) > "$W/r7.log" 2>&1; rc=$?
rm -f "$GT_HOLD_FILE"
if [ $rc = 0 ] && grep -qiE "skipped|Not Run" "$W/r7.log" && grep -q "held" "$W/r7.log"; then
    pass "7 a ctest GUI row under a hold is a skip | $ROW"
else
    fail "7 a ctest GUI row under a hold is a skip | $ROW rc=$rc $(grep -E 'tests passed|Skipped|Failed' "$W/r7.log" | tail -1)"
fi

echo "logs: $W"
echo DONE
[ $fails = 0 ]
