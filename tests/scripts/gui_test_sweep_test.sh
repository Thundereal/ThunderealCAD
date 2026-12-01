#!/bin/bash
# The GUI test launcher's sweep (scripts/gui-test-sweep.sh), its selection
# only: what it would end, on processes this test starts and ends itself.
# Nothing is killed through the sweep: sweep_select is called, and sweep_end
# only with GT_SWEEP_DRY_RUN=1.
#   - empty marks and an empty group select nothing;
#   - degenerate marks (/, /tmp, $HOME, a relative path, a short one, one
#     with "..", the base TMPDIR itself, a path that is not a folder) select
#     nothing by mark, though a process carries a path under each;
#   - this shell's own group is refused as a group;
#   - a real mark selects its process and not another's whose path only a
#     regular expression would match (a dot in the folder's name);
#   - GT_OUT whole: the process with GT_OUT=<out> is selected, the one with
#     GT_OUT=<out>2 is not;
#   - the dry run names what it would end and ends nothing.
set -u
# With no HOME (env -i), the account's home, as scripts/gui-test.sh takes it:
# the sweep refuses the $HOME of its environment, and the launcher's sweep
# always runs with that home set -- the "$HOME selects nothing" claim is
# about the folder the real sweep protects, not some made one
if [ -z "${HOME:-}" ]; then
    HOME=$(cd ~ 2>/dev/null && pwd -P)
    if [ -z "$HOME" ]; then
        echo "FAIL HOME is not set, and this account has no home directory"
        exit 2
    fi
    export HOME
    echo "HOME was not set; the account's home is taken: $HOME"
fi
# The interpreter for the processes that carry GT_OUT: not a system binary
# -- macOS's ps -E shows no environment of /usr/bin's or /bin's (ctest passes
# the build's Python)
PY=${1:-python3}
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../../scripts/gui-test-sweep.sh"

FAILS=0
check() {
    if [ "$2" = "$3" ]; then
        echo "PASS $1"
    else
        echo "FAIL $1 | got [$2] want [$3]"
        FAILS=$((FAILS + 1))
    fi
}

BASE=$(cd "${TMPDIR:-/tmp}" && pwd -P)
ROOT=$(mktemp -d "$BASE/gtsweep.XXXXXX")
ROOT=$(cd "$ROOT" && pwd -P)
mkdir -p "$ROOT/a.c" "$ROOT/abc" "$ROOT/out" "$ROOT/out2"
PIDS=()
start() {
    # a process whose command line carries $1, and whose environment has
    # GT_OUT=$2 when given
    if [ -n "${2:-}" ]; then
        GT_OUT="$2" "$PY" -c 'import time; time.sleep(300)' "$1" &
    else
        perl -e 'sleep 300' "$1" &
    fi
    PIDS+=($!)
}
cleanup() {
    kill "${PIDS[@]}" 2>/dev/null
    rm -rf "$ROOT"
}
trap cleanup EXIT

start "$ROOT/a.c/user.cfg"
P_DOT=${PIDS[0]}
start "$ROOT/abc/x"
P_ABC=${PIDS[1]}
start "$ROOT/marked" "$ROOT/out"
P_OUT=${PIDS[2]}
start "$ROOT/marked2" "$ROOT/out2"
P_OUT2=${PIDS[3]}
start "/tmp/gtsweep-under-tmp/x"
start "$HOME/gtsweep-under-home/x"
sleep 0.5
SWEEP_BASE_TMP=$BASE

sel() {
    sweep_select "$@" 2>/dev/null | tr '\n' ' ' | sed 's/ $//'
}

check "empty marks and no group select nothing" "$(sel '' '' '' '')" ""
check "/ selects nothing by mark" "$(sel '' / / /)" ""
check "/tmp selects nothing by mark" "$(sel '' /tmp /tmp /tmp)" ""
check "\$HOME selects nothing by mark" "$(sel '' "$HOME" "$HOME" "$HOME")" ""
check "the base TMPDIR itself selects nothing by mark" "$(sel '' "$BASE" "$BASE" "$BASE")" ""
check "a relative path selects nothing" "$(sel '' gtsweep gtsweep gtsweep)" ""
check "a path with .. selects nothing" "$(sel '' "$ROOT/a.c/.." "$ROOT/a.c/.." "$ROOT/a.c/..")" ""
check "a path that is not a folder selects nothing" "$(sel '' "$ROOT/none" "$ROOT/none" "$ROOT/none")" ""
SWEEP_MIN_PATH=4096 check "a path shorter than the floor selects nothing" \
    "$(SWEEP_MIN_PATH=4096 sel '' "$ROOT/a.c" "$ROOT/a.c" "$ROOT/a.c")" ""
SELF_PG=$(ps -o pgid= -p $$ | tr -d ' ')
check "this shell's own group is refused" "$(sel "$SELF_PG" '' '' '')" ""
check "group 1 is refused" "$(sel 1 '' '' '')" ""
check "a group that is not a number is refused" "$(sel '1 or 2' '' '' '')" ""

check "the temporary folder's mark selects its process alone, not one a regex would match" \
    "$(sel '' "$ROOT/a.c" '' '')" "$P_DOT"
check "the profile folder's mark (user.cfg) selects its process" \
    "$(sel '' '' "$ROOT/a.c" '')" "$P_DOT"
check "GT_OUT whole: <out> is selected, <out>2 is not" \
    "$(sel '' '' '' "$ROOT/out")" "$P_OUT"

dry=$(GT_SWEEP_DRY_RUN=1 sweep_end '' "$ROOT/a.c" '' '' 2>&1)
check "the dry run names what it would end" "$(printf '%s\n' "$dry" | grep -c "^gui-test: would end: $P_DOT ")" "1"
check "and ends nothing" "$(kill -0 "$P_DOT" 2>/dev/null && echo alive)" "alive"
check "the others are alive too" \
    "$(for p in "$P_ABC" "$P_OUT" "$P_OUT2"; do kill -0 "$p" 2>/dev/null && echo -n a; done)" "aaa"

echo "the refusals say why, on stderr:"
sweep_select '' /tmp '' '' 2>&1 >/dev/null | sed 's/^/  /'

[ "$FAILS" = 0 ] && echo "OK" || echo "FAILED ($FAILS)"
exit "$FAILS"
