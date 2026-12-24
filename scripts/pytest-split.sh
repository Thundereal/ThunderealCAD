#!/bin/bash
# The Python unit tests, one FreeCADCmd per test module, several at a time.
#
# Usage:
#   scripts/pytest-split.sh [--build DIR] [--jobs N] [--out DIR] [--cap KB]
#                           [--timeout SEC] [module ...]
#
# `FreeCADCmd -t 0` runs every module in one process: about six minutes on
# this box, and an address space that grows to 16.8 GB though it uses 1.6 --
# every thread pool is sized to the cores and each thread reserves a malloc
# arena, V8 reserves 4.8 GB for the expression sandbox, OpenBLAS a buffer per
# thread (docs/Testing.md, "Python, split by module"). Under an address-space
# limit below that the run does not fail a test, it dies near its end.
#
# Split, each module is a process of its own with its own profile and its own
# temporary directory -- tests save under fixed names -- and the whole suite
# takes two and a half minutes six at a time, no process past 8 GB of address
# space. The totals are those of `-t 0`.
#
# The longest module sets the time, so the long ones start first (FIRST,
# below), and one longer than all the others together at four a time is run in
# two (PARTS, below): the tests of one of its files, and all the rest of it.
#
#   --build DIR    the build tree (default build/conda-relwithdebinfo-801)
#   --jobs N       modules at a time (default 6)
#   --out DIR      logs, profiles, summary.txt (default a new temporary
#                  directory, named on the last line)
#   --cap KB       address-space limit per process, 0 for none (default
#                  8000000; not on macOS, whose ulimit has no -v)
#   --timeout SEC  per module (default 1800)
#   module ...     only these (default: all of FreeCAD.__unit_test__)
#
# env RUN: the wrapper that puts a command in the build's environment
# (default ~/works/sw/fcad/.conda/run.sh when it exists, else none).
# env FCX_PYODIDE_USER: a made folder holding the sandbox's runtime, used by
# every module; else FCX_PYODIDE or the build's share/Pyodide, each module's
# user folder in its own home; else none. Never the account's own data
# folder: a variable naming it stops the run.
#
# Exit status 0 when every module ran and reported OK and nothing in the
# account's own data folders changed during the run.
set -u
REPO=$(cd "$(dirname "$0")/.." && pwd)
BUILD=$REPO/build/conda-relwithdebinfo-801
JOBS=6
OUT=
CAP=8000000
TIMEOUT=1800
ONE=
MODULES=()
# The modules known to be long, longest first (docs/Testing.md, "Python, split
# by module"); the others follow in their order. Only the order hangs on it.
FIRST="TestFluidWorkbench TestAssemblyWorkbench TestPMIApp TestPartDesignApp TestWorkerPool \
Document TestPartApp TestCAMApp"
# A module run in two, "module:file": <module>_part has the tests whose class
# is defined in that file, <module>_rest every other one, whatever is added.
PARTS="TestFluidWorkbench:FluidTests.TestOpenFoam"
while [ $# -gt 0 ]; do
    case "$1" in
        --build) BUILD=$2; shift 2 ;;
        --jobs) JOBS=$2; shift 2 ;;
        --out) OUT=$2; shift 2 ;;
        --cap) CAP=$2; shift 2 ;;
        --timeout) TIMEOUT=$2; shift 2 ;;
        --one) ONE=$2; shift 2 ;;  # internal: run this one module
        -h|--help) sed -n '2,37p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        -*) echo "unknown option $1" >&2; exit 2 ;;
        *) MODULES+=("$1"); shift ;;
    esac
done
if [ -z "${RUN+x}" ]; then
    RUN=
    # ${HOME:-}: a caller may run it with no HOME at all (env -i)
    [ -x "${HOME:-}/works/sw/fcad/.conda/run.sh" ] && RUN=${HOME:-}/works/sw/fcad/.conda/run.sh
fi
# Absolute: each module runs from inside the build tree, where a relative
# name of it points nowhere -- the sandbox's runtime was then not found
# under it, and the tests that need the sandbox skipped themselves.
[ -d "$BUILD" ] && BUILD=$(cd "$BUILD" && pwd)
CMD=$BUILD/bin/FreeCADCmd
[ -x "$CMD" ] || { echo "no FreeCADCmd in $BUILD/bin" >&2; exit 2; }
MAC=
[ "$(uname)" = Darwin ] && MAC=1

# macOS has no timeout(1): perl's alarm ends the module there, the command
# run in its place so that nothing is left behind.
if command -v timeout > /dev/null 2>&1; then
    LIMIT="timeout $TIMEOUT"
else
    LIMIT="perl -e 'alarm shift; exec @ARGV' $TIMEOUT"
fi

# FreeCADCmd needs a pty for -t (a CAM test dies on a bad file descriptor
# without one); GNU and BSD script take their arguments differently.
in_pty() {  # in_pty <log> <command line>
    if [ -n "$MAC" ]; then
        script -q /dev/null /bin/bash -c "$2" > "$1" 2>&1
    else
        script -qec "$2" /dev/null > "$1" 2>&1
    fi
}

# The rule: a run never uses the account's own data folder -- not to read,
# not to write -- on any platform (2026-12-04). Every module had its home's
# Pyodide linked to the real one there (~/.local/share/Thundereal/Pyodide,
# ~/Library/Application Support/Thundereal/Pyodide) whenever that existed,
# and a test that installed a package or moved the runtime's `current`
# marker wrote into the user's profile through the link. The sandbox's
# runtime is now, in this order: the folder the caller named in
# FCX_PYODIDE_USER; else the runtime the build carries (<build>/share/
# Pyodide, the one the GUI tests boot) as FCX_PYODIDE, each module's user
# folder in its own home; else none, and the sandbox's tests skip on their
# own reason. The real folders are named below only so that a run can
# refuse them and say afterwards whether anything in them changed.
# The account's home, by HOME and, with none given (env -i), as the shell
# finds it for a bare ~ (the password database); each also canonical.
ACCOUNT=~
HOMES=()
for h in "${HOME:-}" "$ACCOUNT"; do
    [ -n "$h" ] || continue
    HOMES+=("$h")
    c=$(cd "$h" 2>/dev/null && pwd -P) && [ -n "$c" ] && HOMES+=("$c")
done
REAL=()
real_base() {  # real_base <data dir>: the account's data folders under it, once each
    local d r
    for d in "$1/Thundereal" "$1/FreeCAD"; do
        for r in "${REAL[@]+"${REAL[@]}"}"; do
            [ "$r" = "$d" ] && continue 2
        done
        REAL+=("$d")
    done
}
if [ -n "$MAC" ]; then
    for h in "${HOMES[@]+"${HOMES[@]}"}"; do
        real_base "$h/Library/Application Support"
    done
else
    [ -n "${XDG_DATA_HOME:-}" ] && real_base "$XDG_DATA_HOME"
    for h in "${HOMES[@]+"${HOMES[@]}"}"; do
        real_base "$h/.local/share"
    done
fi
under_real() {  # under_real <path>: true when the path is in one of them
    local p=$1 c=$1 r
    [ -d "$p" ] && c=$(cd "$p" && pwd -P)
    for r in "${REAL[@]+"${REAL[@]}"}"; do
        case "$p/" in "$r"/*) return 0 ;; esac
        case "$c/" in "$r"/*) return 0 ;; esac
    done
    return 1
}
refuse_real() {  # refuse_real <who>: stop if a sandbox variable names a real folder
    local v val
    for v in FCX_PYODIDE FCX_PYODIDE_USER FCX_PYODIDE_PACKAGES; do
        val=${!v:-}
        if [ -n "$val" ] && under_real "$val"; then
            echo "$1: $v=$val is in the account's own data folder; a test run never uses it" >&2
            exit 2
        fi
    done
}

if [ -n "$ONE" ]; then
    m=$ONE
    mkdir -p "$OUT/home/$m" "$OUT/tmp/$m"
    # The sandbox's runtime as the run chose it (see REAL above): with the
    # build's, this module's user folder -- its packages, the `current`
    # marker -- is in its own home.
    [ "${PYTEST_SPLIT_SANDBOX:-}" = build ] && export FCX_PYODIDE_USER="$OUT/home/$m/Pyodide"
    refuse_real "pytest-split ($m)"
    limit=
    cap=$CAP
    # TestAssemblyWorkbench runs uncapped: its flexible-body reductions
    # (Chrono's modal assembly, Eigen's SparseLU) need more address space than
    # the default cap leaves, and one that fails its allocation there corrupts
    # the heap inside Eigen 3.5 (DenseStorage.h:381, SparseLU_Memory.h:59), so
    # a later test of the module crashes with "double free or corruption" --
    # a crash of the suite made by the rig's cap, not a result (2026-11-29, on
    # two boxes). What an out-of-memory says is tested by its own child process
    # (TestFlexibleOutOfMemory), not by squeezing the module.
    [ "$m" = TestAssemblyWorkbench ] && cap=0
    [ -z "$MAC" ] && [ "$cap" != 0 ] && limit="ulimit -v $cap;"
    start=$(date +%s)
    in_pty "$OUT/$m.log" "$limit cd '$BUILD' && PYTHONPATH='$OUT/parts${PYTHONPATH:+:$PYTHONPATH}' \
QT_QPA_PLATFORM=offscreen MALLOC_ARENA_MAX=8 \
OPENBLAS_NUM_THREADS=1 FREECAD_USER_HOME='$OUT/home/$m' TMPDIR='$OUT/tmp/$m' \
$RUN $LIMIT ./bin/FreeCADCmd -t $m"
    verdict=$(tr '\r' '\n' < "$OUT/$m.log" | grep -a '^Ran \|^OK\|^FAILED\|terminate called' | tr '\n' ' ')
    echo "$m $(($(date +%s) - start))s $verdict" >> "$OUT/summary.txt"
    exit 0
fi

[ -n "$OUT" ] || OUT=$(mktemp -d "${TMPDIR:-/tmp}/pytest-split.XXXXXX")
# By its real name: a document keeps the canonical name of its file, and on
# macOS the temporary directory is under /var, a link to /private/var --
# the transaction log's tests compared the two and failed.
mkdir -p "$OUT" && OUT=$(cd "$OUT" && pwd -P)
mkdir -p "$OUT/home/_list"
# Each module's FREECAD_USER_HOME is the whole of its profile only with
# FREECAD_USER_DATA and FREECAD_USER_TEMP not inherited: either, set in the
# caller's shell, wins over the home (Application.cpp, getCustomPaths) and
# sends the run's data or temporary files wherever it names, a user's real
# profile among the places (2026-11-30). Unset, both follow the home.
unset FREECAD_USER_DATA FREECAD_USER_TEMP
# The sandbox's runtime, once for the run (the rule is at REAL above)
refuse_real "pytest-split"
if [ -n "${FCX_PYODIDE_USER:-}" ] && [ -d "$FCX_PYODIDE_USER" ]; then
    PYTEST_SPLIT_SANDBOX=named
    echo "sandbox runtime: FCX_PYODIDE_USER=$FCX_PYODIDE_USER, as named"
else
    [ -n "${FCX_PYODIDE_USER:-}" ] && echo "FCX_PYODIDE_USER=$FCX_PYODIDE_USER is no folder: not used"
    unset FCX_PYODIDE_USER
    if [ -n "${FCX_PYODIDE:-}" ] && [ -d "$FCX_PYODIDE" ]; then
        PYTEST_SPLIT_SANDBOX=build
        echo "sandbox runtime: FCX_PYODIDE=$FCX_PYODIDE, as named; each module's user folder in its own home"
    elif [ -d "$BUILD/share/Pyodide" ]; then
        export FCX_PYODIDE="$BUILD/share/Pyodide"
        PYTEST_SPLIT_SANDBOX=build
        echo "sandbox runtime: the build's, FCX_PYODIDE=$FCX_PYODIDE; each module's user folder in its own home"
    else
        unset FCX_PYODIDE
        PYTEST_SPLIT_SANDBOX=none
        echo "sandbox runtime: none (no FCX_PYODIDE_USER, no $BUILD/share/Pyodide); the sandbox's tests skip on their own reason"
    fi
fi
export PYTEST_SPLIT_SANDBOX
# Afterwards: did anything in the account's data folders change during the
# run? Asked of the file times only, against this mark.
: > "$OUT/.started"
: > "$OUT/summary.txt"
if [ ${#MODULES[@]} -eq 0 ]; then
    # asked of FreeCADCmd through a file: a script's stdout does not reach us
    cat > "$OUT/list.py" <<EOF
import FreeCAD
open(r"$OUT/modules.txt", "w").write("\n".join(FreeCAD.__unit_test__) + "\n")
EOF
    in_pty "$OUT/list.log" "cd '$BUILD' && QT_QPA_PLATFORM=offscreen \
FREECAD_USER_HOME='$OUT/home/_list' $RUN ./bin/FreeCADCmd '$OUT/list.py'"
    [ -s "$OUT/modules.txt" ] || { echo "could not list the test modules, see $OUT/list.log" >&2; exit 2; }
else
    printf '%s\n' "${MODULES[@]}" > "$OUT/modules.txt"
fi

# In the order they start: the long ones first, a module in parts as its two
mkdir -p "$OUT/parts"
part() {  # part <name> <module> <file> <True for its tests, False for the rest>
    # `-t` loads it as any module of tests; unittest asks load_tests()
    cat > "$OUT/parts/$1.py" <<EOF
import unittest


def load_tests(loader, _tests, _pattern):
    def each(suite):
        for t in suite:
            if isinstance(t, unittest.TestSuite):
                yield from each(t)
            else:
                yield t

    tests = list(each(loader.loadTestsFromName("$2")))
    mine = [t for t in tests if (type(t).__module__ == "$3") == $4]
    if not mine or len(mine) == len(tests):
        raise RuntimeError("$2 has no tests of $3, or no others: see PARTS in pytest-split.sh")
    return unittest.TestSuite(mine)
EOF
    echo "$1"
}
{
    for m in $FIRST; do grep -Fx -- "$m" "$OUT/modules.txt"; done
    grep -Fxv -f <(printf '%s\n' $FIRST) "$OUT/modules.txt"
} | while read -r m; do
    file=
    for p in $PARTS; do [ "${p%%:*}" = "$m" ] && file=${p#*:}; done
    if [ -n "$file" ]; then
        part "${m}_part" "$m" "$file" True
        part "${m}_rest" "$m" "$file" False
    else
        echo "$m"
    fi
done > "$OUT/order.txt"

export RUN
xargs -P "$JOBS" -n 1 "$0" --build "$BUILD" --out "$OUT" --cap "$CAP" --timeout "$TIMEOUT" --one \
    < "$OUT/order.txt"

sort "$OUT/summary.txt"
total=$(awk '{for (i = 1; i <= NF; i++) if ($i == "Ran") n += $(i + 1)} END {print n + 0}' "$OUT/summary.txt")
modules=$(grep -c . "$OUT/order.txt")
ok=$(grep -c ' OK' "$OUT/summary.txt")
echo "$total tests in $modules modules, $ok OK; logs in $OUT"
touched=0
for r in "${REAL[@]+"${REAL[@]}"}"; do
    [ -d "$r" ] || continue
    changed=$(find "$r" -newer "$OUT/.started" 2>/dev/null | head -5)
    if [ -n "$changed" ]; then
        touched=1
        echo "THE ACCOUNT'S DATA FOLDER CHANGED DURING THE RUN (this run or anything else): $r" >&2
        echo "$changed" | sed 's/^/  /' >&2
    fi
done
[ "$touched" = 0 ] && echo "the account's data folders: nothing in them changed during the run"
[ "$ok" -eq "$modules" ] && [ "$touched" = 0 ]
