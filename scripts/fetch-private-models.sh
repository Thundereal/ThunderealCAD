#!/bin/bash
# Fetch the private test models (docs/Testing.md, "Private models") into the
# folder FC_PRIVATE_MODELS names, from the place FC_PRIVATE_MODELS_SRC names.
#
#   FC_PRIVATE_MODELS      the folder on this box; made if it is not there
#   FC_PRIVATE_MODELS_SRC  where they are kept: `account@host:folder` (taken
#                          with scp) or a local folder. The repository names
#                          no host and no account: whoever may read the
#                          models knows the place.
#   FC_PRIVATE_MODELS_SSH  further options for scp, e.g. "-o Name=value"
#
# Fetched: every file of tests/private-models.sha256, and no other. A file
# already here with the manifest's sha256 is left alone; a fetched one is
# checked before it takes its name, and one that does not match is deleted
# and counted. Exit 0 with every file in place, 1 otherwise.
#
# A model is a user's own document. It goes into that folder and nowhere
# else: never into the repository, a build tree, a log or a message.
set -u
REPO=$(cd "$(dirname "$0")/.." && pwd)
MANIFEST="$REPO/tests/private-models.sha256"
DEST=${FC_PRIVATE_MODELS:-}
SRC=${FC_PRIVATE_MODELS_SRC:-}
if [ -z "$DEST" ] || [ -z "$SRC" ]; then
    echo "fetch-private-models: set FC_PRIVATE_MODELS (the folder here) and" >&2
    echo "FC_PRIVATE_MODELS_SRC (account@host:folder, or a folder)" >&2
    exit 1
fi

digest() {
    if command -v sha256sum > /dev/null 2>&1; then
        sha256sum "$1" | cut -d' ' -f1
    else
        shasum -a 256 "$1" | cut -d' ' -f1
    fi
}

mkdir -p "$DEST" || exit 1
chmod 700 "$DEST" 2> /dev/null
bad=0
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
[ "$bad" -eq 0 ]
