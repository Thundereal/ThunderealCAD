#!/bin/bash
# The GUI test launcher's verdict (scripts/gui-test.sh), end to end, on a
# stand-in for FreeCAD: a build folder whose bin/FreeCAD copies the lines of
# the "test script" it is handed into the run's result file and exits 0.
# Nothing of FreeCAD runs. Per result, what the launcher says and exits:
#   - PASS lines and DONE: GUI TEST OK, 0;
#   - SKIP lines and DONE: GUI TEST SKIPPED, 77 (ctest counts it skipped);
#   - a FAIL line: GUI TEST HAD FAILURES, 1;
#   - no DONE: GUI TEST FAILED, 1;
#   - DONE and no claim at all, or NOTE/INFO lines and DONE: GUI TEST
#     FAILED: DONE with no claim, 1 (register 409: a test that threw before
#     its first claim and still wrote DONE was reported OK).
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
# lines to GT_RESULT and nothing else
mkdir -p "$ROOT/build/bin"
cat > "$ROOT/build/bin/FreeCAD" <<'EOF'
#!/bin/bash
for last; do :; done
cat "$last" >> "$GT_RESULT"
exit 0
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

if [ "$FAILS" = 0 ]; then
    echo "DONE: every verdict as wanted"
    exit 0
fi
echo "DONE: $FAILS verdict(s) wrong"
exit 1
