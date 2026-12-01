# The GUI test launcher's sweep (scripts/gui-test.sh): which processes a
# test run left, and ending them. Sourced; bash 3.2 (macOS's) and later.
#
# A process is the run's when it is in the run's own process group, or
# carries one of the run's marks: its temporary folder ("<dir>/") or its
# user.cfg in the command line, or GT_OUT=<its output folder>, whole, in its
# environment. A sweep that kills by a path fragment takes everything that
# path is a prefix of when the path is empty or a common folder, so a mark
# is used only when it is provably this run's (sweep_mark_ok): non-empty,
# absolute, an existing folder, at least SWEEP_MIN_PATH characters, without
# "..", and none of /, $HOME, /tmp, /var/tmp, /private/tmp, /private/var/tmp
# or the TMPDIR the run's own folder was made in. Otherwise the sweep says
# so on stderr and goes by the process group alone. Every pattern is a fixed
# string (grep -F), never a regular expression: a path with a dot or a
# bracket matches itself and nothing wider.
#
# macOS shows no environment of a system binary (/usr/bin, /bin: ps -E
# prints its command alone), so there the GT_OUT leg finds what tests start
# -- node, Chrome, the env's python -- and the group leg the rest.
#
# Never selected, whatever matches: pid 1, the calling shell ($$), its
# parent, and any process of another user. A group is used only when it is a
# number other than 0 and 1 and not the calling shell's own group.
#
#   sweep_select PGID RUNTMP ISO OUT   the pids, one a line (nothing killed)
#   sweep_end    PGID RUNTMP ISO OUT   ends them, naming each on stderr;
#                                      with GT_SWEEP_DRY_RUN=1 it names what
#                                      it would end and ends nothing
# tests/scripts/gui_test_sweep_test.sh tests the selection.

SWEEP_MIN_PATH=${SWEEP_MIN_PATH:-12}

sweep_mark_ok() {
    # $1: the mark; $2: the TMPDIR the run's folder was made in, if any
    local p=$1 x
    [ -n "$p" ] || return 1
    case "$p" in
        /*) ;;
        *) return 1 ;;
    esac
    case "$p" in
        *..*) return 1 ;;
    esac
    [ -d "$p" ] || return 1
    [ ${#p} -ge "$SWEEP_MIN_PATH" ] || return 1
    for x in / "${HOME:-}" /tmp /var/tmp /private/tmp /private/var/tmp "${2:-}"; do
        [ -n "$x" ] || continue
        x=${x%/}
        [ "${p%/}" = "$x" ] && return 1
    done
    return 0
}

sweep_select() {
    local pg=$1 runtmp=$2 iso=$3 out=$4 me selfpg listing
    me=$(id -u)
    selfpg=$(ps -o pgid= -p $$ | tr -d ' ')
    listing=$(ps -axww -o pid=,uid=,pgid=,command=)
    {
        case "$pg" in
            '' | *[!0-9]*) ;;
            *)
                if [ "$pg" != 0 ] && [ "$pg" != 1 ] && [ "$pg" != "$selfpg" ]; then
                    printf '%s\n' "$listing" | awk -v g="$pg" -v u="$me" '$3 == g && $2 == u { print $1 }'
                else
                    echo "gui-test: not sweeping by process group $pg: not one of this run's" >&2
                fi ;;
        esac
        if sweep_mark_ok "$runtmp" "${SWEEP_BASE_TMP:-}"; then
            printf '%s\n' "$listing" | grep -F -e "$runtmp/" | awk -v u="$me" '$2 == u { print $1 }'
        else
            echo "gui-test: not sweeping by the temporary folder '$runtmp': not provably this run's; by the group only" >&2
        fi
        if sweep_mark_ok "$iso" "${SWEEP_BASE_TMP:-}"; then
            printf '%s\n' "$listing" | grep -F -e "$iso/user.cfg" | awk -v u="$me" '$2 == u { print $1 }'
        else
            echo "gui-test: not sweeping by the profile folder '$iso': not provably this run's; by the group only" >&2
        fi
        if sweep_mark_ok "$out" "${SWEEP_BASE_TMP:-}"; then
            if [ -d /proc/self ]; then
                local f pid
                for f in /proc/[0-9]*/environ; do
                    pid=${f#/proc/}
                    pid=${pid%/environ}
                    [ -O "$f" ] || continue
                    # the whole value, not a longer folder's that begins with it
                    # (the braces: a process of this user's that may not be
                    # read all the same -- the session's systemd -- fails at
                    # the redirection, which is the shell's to report, and it
                    # did on every run: "/proc/850/environ: Permission denied")
                    if { tr '\0' '\n' < "$f"; } 2>/dev/null | grep -qxF -e "GT_OUT=$out"; then
                        echo "$pid"
                    fi
                done
            else
                # macOS: ps -E puts the environment after the command (a space
                # after each line: the variable may be the last)
                local environ
                environ=$(ps -axwwE -o pid=,uid=,command= 2>/dev/null)
                printf '%s\n' "$environ" | sed 's/$/ /' | grep -F -e " GT_OUT=$out " |
                    awk -v u="$me" '$2 == u { print $1 }'
            fi
        else
            echo "gui-test: not sweeping by the output folder '$out': not provably this run's; by the group only" >&2
        fi
    } | sort -un | grep -vxF -e 1 -e "$$" -e "$PPID" || true
}

sweep_end() {
    local pids p i
    pids=$(sweep_select "$@")
    [ -n "$pids" ] || return 0
    if [ "${GT_SWEEP_DRY_RUN:-}" = 1 ]; then
        for p in $pids; do
            echo "gui-test: would end: $p $(ps -o command= -p "$p" 2>/dev/null | cut -c1-150)" >&2
        done
        return 0
    fi
    for p in $pids; do
        echo "gui-test: ending what the test left: $p $(ps -o command= -p "$p" 2>/dev/null | cut -c1-150)" >&2
    done
    kill -TERM $pids 2>/dev/null
    # node under puppeteer takes SIGTERM to close its browser and does not exit
    for i in 1 2 3 4 5 6 7 8 9 10; do
        sleep 0.5
        pids=$(sweep_select "$@" 2>/dev/null)
        [ -n "$pids" ] || return 0
    done
    for p in $pids; do
        echo "gui-test: killing what did not end: $p $(ps -o command= -p "$p" 2>/dev/null | cut -c1-150)" >&2
    done
    kill -KILL $pids 2>/dev/null
    return 0
}
