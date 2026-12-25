#!/bin/bash
# The GUI test launcher (scripts/gui-test.sh) empties a row's own folder at its
# start, and nothing else (register 1057), end to end, on a stand-in for
# FreeCAD: a build folder whose bin/FreeCAD writes down what it finds in the
# run's folder and says PASS and DONE. Nothing of FreeCAD runs.
#   - a folder under the build's Testing/gui: what an earlier run left is gone
#     before the test starts, Qt's shader cache stays, and what the run itself
#     wrote is there after it;
#   - a link in it goes, what it points to stays whole -- a folder, a file, the
#     run's private folder or its cache as a link;
#   - a folder that is itself a link, one inside a row's, one named by hand:
#     not emptied, on whatever tree;
#   - one a caller names as the run's own (GT_OWN_OUT=1): emptied if this
#     launcher ran in it before, and only then.
set -u
if [ -z "${HOME:-}" ]; then
    HOME=$(cd ~ 2>/dev/null && pwd -P)
    export HOME
fi
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
# GT_CHECK_DRIVER: another gui-test.sh to check (an older one, for the red)
GT=${GT_CHECK_DRIVER:-$REPO/scripts/gui-test.sh}
BASE=$(cd "${TMPDIR:-/tmp}" && pwd -P)
ROOT=$(mktemp -d "$BASE/gtempties.XXXXXX") || exit 1
# A hold and a lock of its own: no FreeCAD runs here, and with the account's own
# files this test failed whenever another round held the GUI tests (register 1108)
export GT_HOLD_FILE="$ROOT/hold" GT_LOCK_FILE="$ROOT/lock"
trap 'rm -rf "$ROOT"' EXIT
unset GT_OWN_OUT FC_BUILD

mkdir -p "$ROOT/build/bin" "$ROOT/build/Testing/gui"
cat > "$ROOT/build/bin/FreeCAD" <<'EOS'
#!/bin/bash
ls -A "$GT_OUT" > "$GT_OUT/seen.txt"
printf 'PASS a claim\nDONE\n' >> "$GT_RESULT"
exit 0
EOS
chmod +x "$ROOT/build/bin/FreeCAD"
echo '# nothing' > "$ROOT/row.py"

FAILS=0
check() { # what, then the command that says so
    local what=$1
    shift
    if "$@"; then
        echo "PASS $what"
    else
        echo "FAIL $what"
        FAILS=$((FAILS + 1))
    fi
}
not() { ! "$@"; }
run() { # output folder, then the variables of the run
    local out=$1
    shift
    env GT_FC_BUILD="$ROOT/build" "$@" bash "$GT" "$ROOT/row.py" "$out" --timeout 60 \
        > "$ROOT/run.log" 2>&1 || { echo "FAIL the run in $out: exit $?"; tail -n 5 "$ROOT/run.log"
                                    FAILS=$((FAILS + 1)); }
}
outside() { # a folder of somebody's, made anew
    rm -rf "$ROOT/outside"
    mkdir -p "$ROOT/outside/config" "$ROOT/outside/deep"
    for f in one deep/two config/three; do echo kept > "$ROOT/outside/$f"; done
}
whole() {
    [ "$(cat "$ROOT/outside/one" "$ROOT/outside/deep/two" "$ROOT/outside/config/three" \
         2>/dev/null | grep -c '^kept$')" = 3 ]
}
plant() { # what an earlier run may leave
    mkdir -p "$1/a folder/deeper"
    echo old > "$1/a folder/deeper/old.txt"
    echo old > "$1/old.txt"
    echo old > "$1/.hidden"
}

ROW="$ROOT/build/Testing/gui/GuiRow_tests_run"
run "$ROW"
check "the finished run's files stay" test -f "$ROW/seen.txt" -a -f "$ROW/result.txt" -a -f "$ROW/run.log"
plant "$ROW"
mkdir -p "$ROW/.iso/cache/qtshadercache-x"
echo kept > "$ROW/.iso/cache/qtshadercache-x/shader"
outside
ln -s "$ROOT/outside" "$ROW/a link"
ln -s "$ROOT/outside/one" "$ROW/a file's link"
run "$ROW"
check "an old file is gone before the test starts" not grep -q 'old.txt' "$ROW/seen.txt"
check "an old hidden file too" not grep -q 'hidden' "$ROW/seen.txt"
check "an old folder too" not test -e "$ROW/a folder"
check "links are gone" not test -L "$ROW/a link" -o -L "$ROW/a file's link"
check "what they pointed to is whole" whole
check "Qt's shader cache stays" test -f "$ROW/.iso/cache/qtshadercache-x/shader"

rm -rf "$ROW/.iso/cache"
ln -s "$ROOT/outside" "$ROW/.iso/cache"
run "$ROW"
check "a cache that is a link: what it points to is whole" whole
check "and the run has a cache of its own" test -d "$ROW/.iso/cache" -a ! -L "$ROW/.iso/cache"
rm -rf "$ROW/.iso"
ln -s "$ROOT/outside" "$ROW/.iso"
run "$ROW"
check "a private folder that is a link: what it points to is whole" whole
check "and the run has one of its own" test -d "$ROW/.iso" -a ! -L "$ROW/.iso"

outside
ln -s "$ROOT/outside" "$ROOT/build/Testing/gui/GuiLinked_tests_run"
run "$ROOT/build/Testing/gui/GuiLinked_tests_run"
check "a row's folder that is itself a link is not emptied" whole

plant "$ROW/inner"
run "$ROW/inner"
check "a folder inside a row's is not emptied" test -f "$ROW/inner/old.txt"

HAND="$ROOT/by hand"
run "$HAND"
plant "$HAND"
run "$HAND"
check "a folder named by hand is not emptied" test -f "$HAND/old.txt" -a -f "$HAND/a folder/deeper/old.txt"
run "$HAND" GT_OWN_OUT=1
check "one the caller says is the run's own is" not test -e "$HAND/old.txt" -o -e "$HAND/a folder"
NEW="$ROOT/somebody's"
plant "$NEW"
run "$NEW" GT_OWN_OUT=1
check "but not one this launcher never ran in" test -f "$NEW/old.txt" -a -f "$NEW/a folder/deeper/old.txt"

if [ "$FAILS" = 0 ]; then
    echo "DONE: all as wanted"
    exit 0
fi
echo "DONE: $FAILS wrong"
exit 1
