#!/usr/bin/env python3
"""What the WASM viewer in build/wasm was built from, and whether that is
still the tree.

The viewer (src/Gui/Renderer/wasm/CMakeLists.txt) compiles the renderer's
sources, its web shell and its shaders -- all under src/Gui/Renderer -- with
the bgfx and vg-renderer trees. Its build writes, beside fcviewer.wasm, the
file fcviewer.source: one line, the digest of those trees and the commit it
was built at. The browser GUI tests compare it with the tree's digest at
their start; a viewer built from other sources fails them in one line
(STALE) instead of failing a claim that only an older viewer cannot meet.

The digest is of CONTENT, not of commits: sha256 over the sorted path and
git blob id of every tracked file under PATHS, with the id of the working
file (git hash-object, which applies the same filters a commit would) for
each file git sees changed -- so a change built before it was committed
counts. A submodule counts by its checked-out commit and, the same way, by
its own changed files; one not checked out, by the commit the tree records.
Untracked files do not count: the build compiles only what its lists name,
and those are tracked.

  wasm-viewer-source.py write <file>      the build's step: writes the line
  wasm-viewer-source.py check <wasm dir>  prints the stale line, exit 1; or
                                          nothing, exit 0
The tests load this file in-process (runpy) and call stale().
"""
import hashlib
import os
import subprocess
import sys

PATHS = ("src/Gui/Renderer", "src/3rdParty/bgfx", "src/3rdParty/vg-renderer")
SOURCE_FILE = "fcviewer.source"
# The one line a browser test ends on, the same on every box: a suite counts
# it apart from the real failures (scripts/gui-test-suite.py)
STALE = "FAIL the WASM viewer in build/wasm is stale"


def repo_of_script():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run():
    """subprocess.run -- inside FreeCAD, freecad.hiddenprocess's: the GUI
    program has no console, so on Windows each git it started would get a
    console window of its own, and the tests start some twenty"""
    try:
        from freecad import hiddenprocess
    except ImportError:
        return subprocess.run
    return hiddenprocess.run


def git(repo, *args):
    return _run()(["git", "-C", repo] + list(args), capture_output=True, check=True).stdout


def entries(repo, paths):
    """(path, blob or commit id, is_submodule) of the tracked files"""
    out = []
    for rec in git(repo, "ls-files", "-s", "-z", "--", *paths).split(b"\0"):
        if not rec:
            continue
        meta, path = rec.split(b"\t", 1)
        mode, oid, _stage = meta.split(b" ")
        out.append((path.decode("utf-8"), oid.decode(), mode == b"160000"))
    return out


def changed(repo, paths):
    """Tracked files whose working content is not the index's"""
    out = git(repo, "diff", "--name-only", "-z", "--ignore-submodules=all", "--", *paths)
    return {p.decode("utf-8") for p in out.split(b"\0") if p}


def file_lines(repo, paths, prefix=""):
    lines = []
    dirty = changed(repo, paths)
    for path, oid, is_sub in entries(repo, paths):
        full = os.path.join(repo, path)
        if is_sub:
            if os.path.exists(os.path.join(full, ".git")):
                head = git(full, "rev-parse", "HEAD").decode().strip()
                lines.append("%s%s submodule %s" % (prefix, path, head))
                lines += file_lines(full, ["."], prefix + path + "/")
            else:
                lines.append("%s%s submodule %s" % (prefix, path, oid))
            continue
        if path in dirty:
            if os.path.exists(full):
                oid = git(repo, "hash-object", "--", path).decode().strip()
            else:
                oid = "deleted"
        lines.append("%s%s %s" % (prefix, path, oid))
    return lines


def digest(repo=None):
    repo = repo or repo_of_script()
    lines = sorted(file_lines(repo, PATHS))
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def head(repo=None):
    try:
        return git(repo or repo_of_script(), "rev-parse", "HEAD").decode().strip()
    except subprocess.CalledProcessError:
        return "unknown"


def write(path, repo=None):
    with open(path, "w", encoding="ascii") as f:
        f.write("%s %s\n" % (digest(repo), head(repo)))


def stale(wasm_dir, repo=None):
    """None when the viewer in wasm_dir was built from the tree as it is;
    else the one FAIL line saying so"""
    rebuild = "rebuild it (cmake --build build/wasm)"
    try:
        with open(os.path.join(wasm_dir, SOURCE_FILE), encoding="ascii") as f:
            built = f.read().split()
    except OSError:
        built = []
    now = digest(repo)
    if len(built) < 2:
        return "%s: it records no source (built before %s was written), the tree is at %s; %s" % (
            STALE, SOURCE_FILE, now[:12], rebuild)
    if built[0] == now:
        return None
    return "%s: built from %s at %s, the tree is at %s; %s" % (
        STALE, built[0][:12], built[1][:12], now[:12], rebuild)


def main(argv):
    if len(argv) == 3 and argv[1] == "write":
        write(argv[2])
        return 0
    if len(argv) == 3 and argv[1] == "check":
        line = stale(argv[2])
        if line:
            print(line)
            return 1
        return 0
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
