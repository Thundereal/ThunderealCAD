#!/bin/bash
# The GUI test launcher's verdict (scripts/gui-test.sh), end to end, on a
# stand-in for FreeCAD: a build folder whose bin/FreeCAD copies the lines of
# the "test script" it is handed into the run's result file, leaves a crash
# log where a case asks for one, and exits 0 or as the case says.
# Nothing of FreeCAD runs. Per result, what the launcher says and exits:
#   - PASS lines and DONE: GUI TEST OK, 0;
#   - SKIP lines and DONE: GUI TEST SKIPPED, 77 (ctest counts it skipped);
#   - a FAIL line: GUI TEST HAD FAILURES, 1;
#   - no DONE: GUI TEST FAILED, 1;
#   - DONE and no claim at all, or NOTE/INFO lines and DONE: GUI TEST
#     FAILED: DONE with no claim, 1 (register 409: a test that threw before
#     its first claim and still wrote DONE was reported OK);
#   - PASS, DONE and an exit status other than 0, or a crash log that says
#     FATAL: GUI TEST FAILED, 1; a crash log that says CAUGHT, of a worker
#     that crashed: GUI TEST OK (register 1633).
# tests/scripts/gui_test_verdict_cmd_test.py asks the same of gui-test.cmd.
set -u
if [ -z "${HOME:-}" ]; then
    HOME=$(cd ~ 2>/dev/null && pwd -P)
    export HOME
fi
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
BASE=$(cd "${TMPDIR:-/tmp}" && pwd -P)
ROOT=$(mktemp -d "$BASE/gtverdict.XXXXXX")
# A hold and a lock of its own: no FreeCAD runs here, and with the account's own
# files this test failed whenever another round held the GUI tests (register 1108)
export GT_HOLD_FILE="$ROOT/hold" GT_LOCK_FILE="$ROOT/lock"
trap 'rm -rf "$ROOT"' EXIT

# the stand-in: its last argument is the test script; it writes that file's
# lines to GT_RESULT. STANDIN_CRASH: the word an entry of its crash log says,
# written as Base::CrashLog does; STANDIN_EXIT: its exit status
mkdir -p "$ROOT/build/bin"
cat > "$ROOT/build/bin/FreeCAD" <<'EOF'
#!/bin/bash
for last; do :; done
cat "$last" >> "$GT_RESULT"
if [ -n "${STANDIN_CRASH:-}" ]; then
    printf '===== 2027-01-01 04:29:58.060  %-6s  pid 1  thread 1  a stand-in =====\n\n' \
        "$STANDIN_CRASH" > "$FREECAD_USER_HOME/crash-2027_01_01-04_29_58_060.log"
fi
exit "${STANDIN_EXIT:-0}"
EOF
chmod +x "$ROOT/build/bin/FreeCAD"

FAILS=0
case_() { # name, lines of the result, wanted exit, wanted verdict line
    local name=$1 lines=$2 want_rc=$3 want=$4
    local script="$ROOT/$name.py" out="$ROOT/out-$name"
    printf '%b' "$lines" > "$script"
    GT_FC_BUILD="$ROOT/build" bash "$REPO/scripts/gui-test.sh" "$script" "$out" --timeout 60 \
        > "$ROOT/$name.log" 2>&1
    local rc=$?
    local said
    said=$(grep -m1 '^GUI TEST' "$ROOT/$name.log")
    if [ "$rc" = "$want_rc" ] && [[ "$said" == "$want"* ]]; then
        echo "PASS $name: exit $rc, $said"
    else
        echo "FAIL $name: exit $rc (want $want_rc), said [$said] (want [$want...])"
        tail -n 5 "$ROOT/$name.log" | sed 's/^/    /'
        FAILS=$((FAILS + 1))
    fi
}

case_ pass 'PASS a claim\nDONE\n' 0 "GUI TEST OK"
case_ skip 'SKIP not here\nDONE\n' 77 "GUI TEST SKIPPED"
case_ fail 'PASS one\nFAIL another\nDONE\n' 1 "GUI TEST HAD FAILURES"
case_ no-done 'PASS a claim\n' 1 "GUI TEST FAILED: no DONE"
case_ done-only 'DONE\n' 1 "GUI TEST FAILED: DONE with no claim"
case_ notes-only 'NOTE the display cannot show it\nINFO a number\nDONE\n' 1 \
    "GUI TEST FAILED: DONE with no claim"
STANDIN_EXIT=139 case_ dies-after-done 'PASS a claim\nDONE\n' 1 \
    "GUI TEST FAILED: the process wrote DONE but exited with status 139"
STANDIN_CRASH=FATAL case_ fatal-and-exit-0 'PASS a claim\nDONE\n' 1 \
    "GUI TEST FAILED: the process wrote DONE but its crash log says FATAL"
STANDIN_CRASH=CAUGHT case_ a-worker-crashed 'PASS a claim\nDONE\n' 0 "GUI TEST OK"

if [ "$FAILS" = 0 ]; then
    echo "DONE: every verdict as wanted"
    exit 0
fi
echo "DONE: $FAILS verdict(s) wrong"
exit 1
