#!/bin/bash
# Fetch the private test models (docs/Testing.md, "Private models") into the
# folder FC_PRIVATE_MODELS names, from the place FC_PRIVATE_MODELS_SRC names,
# and the addons their objects come from into the folder FC_PRIVATE_ADDONS
# names. Either half alone, by what is set.
#
#   FC_PRIVATE_MODELS      the folder on this box; made if it is not there
#   FC_PRIVATE_MODELS_SRC  where they are kept: `account@host:folder` (taken
#                          with scp) or a local folder. The repository names
#                          no host and no account: whoever may read the
#                          models knows the place.
#   FC_PRIVATE_MODELS_SSH  further options for scp, e.g. "-o Name=value"
#   FC_PRIVATE_ADDONS      a folder for the addons, laid out as a Mod folder:
#                          a checkout per addon. Outside the source tree and
#                          every build tree.
#
# Models: every file of tests/private-models.sha256, and no other. A file
# already here with the manifest's sha256 is left alone; a fetched one is
# checked before it takes its name, and one that does not match is deleted
# and counted.
#
# Addons: every line of tests/private-addons.txt -- folder, repository,
# commit -- cloned at that commit, detached, with no end-of-line conversion.
# A checkout already at its commit with nothing changed is left alone; a
# folder of that name that is no checkout, or one with changes, is not
# touched and counted. Where git reaches the repository another way than the
# manifest's URL, git's own url.<base>.insteadOf says so.
#
# Exit 0 with everything in place, 1 otherwise.
#
# A model is a user's own document. It goes into that folder and nowhere
# else: never into the repository, a build tree, a log or a message.
set -u
REPO=$(cd "$(dirname "$0")/.." && pwd)
MANIFEST="$REPO/tests/private-models.sha256"
DEST=${FC_PRIVATE_MODELS:-}
SRC=${FC_PRIVATE_MODELS_SRC:-}
ADDONS=${FC_PRIVATE_ADDONS:-}
if { [ -z "$DEST" ] || [ -z "$SRC" ]; } && [ -z "$ADDONS" ]; then
    echo "fetch-private-models: set FC_PRIVATE_MODELS (the folder here) and" >&2
    echo "FC_PRIVATE_MODELS_SRC (account@host:folder, or a folder), or" >&2
    echo "FC_PRIVATE_ADDONS (a folder for the addons), or all three" >&2
    exit 1
fi

digest() {
    if command -v sha256sum > /dev/null 2>&1; then
        sha256sum "$1" | cut -d' ' -f1
    else
        shasum -a 256 "$1" | cut -d' ' -f1
    fi
}

bad=0
if [ -n "$DEST" ] && [ -n "$SRC" ]; then
mkdir -p "$DEST" || exit 1
chmod 700 "$DEST" 2> /dev/null
while read -r want name; do
    case "$want" in ''|\#*) continue;; esac
    name=${name#\*}
    if [ -f "$DEST/$name" ] && [ "$(digest "$DEST/$name")" = "$want" ]; then
        echo "have     $name"
        continue
    fi
    part="$DEST/$name.part"
    rm -f "$part"
    case "$SRC" in
        *@*:*)
            # shellcheck disable=SC2086
            scp -q -o BatchMode=yes ${FC_PRIVATE_MODELS_SSH:-} "$SRC/$name" "$part" < /dev/null
            ;;
        *)
            cp "$SRC/$name" "$part"
            ;;
    esac
    if [ ! -f "$part" ]; then
        echo "MISSING  $name: not fetched"
        bad=$((bad + 1))
    elif [ "$(digest "$part")" != "$want" ]; then
        echo "WRONG    $name: sha256 $(digest "$part"), the manifest names $want"
        rm -f "$part"
        bad=$((bad + 1))
    else
        mv -f "$part" "$DEST/$name"
        chmod 600 "$DEST/$name" 2> /dev/null
        echo "fetched  $name"
    fi
done < "$MANIFEST"
fi

if [ -n "$ADDONS" ]; then
mkdir -p "$ADDONS" || exit 1
while read -r name url commit; do
    case "$name" in ''|\#*) continue;; esac
    dir="$ADDONS/$name"
    if [ -d "$dir/.git" ]; then
        if [ -n "$(git -C "$dir" status --porcelain 2> /dev/null)" ]; then
            echo "CHANGED  $name: the checkout has changes of its own; not touched"
            bad=$((bad + 1))
            continue
        fi
        if [ "$(git -C "$dir" rev-parse HEAD 2> /dev/null)" = "$commit" ]; then
            echo "have     $name at $commit"
            continue
        fi
    elif [ -e "$dir" ]; then
        echo "WRONG    $name: $dir is there and is no checkout; not touched"
        bad=$((bad + 1))
        continue
    else
        git init -q "$dir" && git -C "$dir" config core.autocrlf false
    fi
    git -C "$dir" fetch -q --depth 1 "$url" "$commit" < /dev/null \
        && git -C "$dir" checkout -q --detach FETCH_HEAD
    if [ "$(git -C "$dir" rev-parse HEAD 2> /dev/null)" = "$commit" ]; then
        echo "fetched  $name at $commit"
    else
        echo "MISSING  $name: $commit not fetched from $url"
        bad=$((bad + 1))
    fi
done < "$REPO/tests/private-addons.txt"
fi
[ "$bad" -eq 0 ]
