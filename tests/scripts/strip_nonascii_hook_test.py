#!/usr/bin/env python3
"""The no-non-ASCII post-commit hook (scripts/strip-nonascii.py through
scripts/post-commit-hook.sh), installed in scratch repos and driven by real
git commands. Register 533.

What it must rewrite:
  - a line a commit adds with a non-ASCII character in it, and the
    message: the em dash becomes "--" (the control: the hook runs at all);
  - in a commit that flips a file's line endings, the one new line, while
    the file's old non-ASCII line, reported added by git too, stays (the
    pre-image rule);
What it must leave alone, byte for byte:
  - a block of old non-ASCII lines the commit only moves;
  - a line carrying the nonascii-ok token;
  - a message that names an escape (a backslash-u sequence): it is ASCII;
  - every commit git replays: a clean cherry-pick, one finished with
    --continue after a conflict, one finished with "git commit", a range
    with a conflict on its first pick, a clean revert, a revert finished
    with --continue, and a rebase continued after a conflict -- their
    picked lines and messages as the source commit has them;
  - and --check after such a replay says it would stand down.

Runs anywhere git and Python run; on Windows, through Git's own sh, as the
installed hook does. Exit 0 when every row passes.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
EM = chr(0x2014)  # EM DASH
SQUARE = chr(0x25A1)  # WHITE SQUARE
DIAMETER = chr(0x2300)  # DIAMETER SIGN
JORG = "J" + chr(0xF6) + "rg"  # an upstream author name
FAILS = []


def row(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


class Repo:
    def __init__(self, root, name):
        self.dir = os.path.join(root, name)
        os.makedirs(self.dir)
        self.env = dict(os.environ, STRIP_NONASCII_PYTHON=sys.executable,
                        GIT_EDITOR="true", GIT_AUTHOR_NAME="t", GIT_COMMITTER_NAME="t",
                        GIT_AUTHOR_EMAIL="t@example.invalid",
                        GIT_COMMITTER_EMAIL="t@example.invalid")
        for k in ("NO_STRIP_NONASCII", "STRIP_NONASCII_RUNNING", "GIT_DIR", "GIT_WORK_TREE"):
            self.env.pop(k, None)
        self.git("init", "-q", "-b", "master")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "core.autocrlf", "false")
        hooks = os.path.join(self.dir, ".git", "hooks")
        shutil.copy(os.path.join(REPO, "scripts", "post-commit-hook.sh"),
                    os.path.join(hooks, "post-commit"))
        shutil.copy(os.path.join(REPO, "scripts", "strip-nonascii.py"), hooks)
        os.chmod(os.path.join(hooks, "post-commit"), 0o755)

    def git(self, *args, check=True, raw=False, env=None):
        res = subprocess.run(("git",) + args, cwd=self.dir, env=env or self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if check and res.returncode != 0:
            raise RuntimeError("git %s: %s" % (" ".join(args),
                                               res.stderr.decode("utf-8", "replace")))
        return res if raw else res.stdout.decode("utf-8")

    def write(self, path, text, newline="\n"):
        with open(os.path.join(self.dir, path), "wb") as f:
            f.write(text.replace("\n", newline).encode("utf-8"))

    def read(self, rev, path):
        return self.git("show", "%s:%s" % (rev, path))

    def commit(self, msg, *paths, hook=True):
        self.git("add", "--", *paths)
        env = None if hook else dict(self.env, NO_STRIP_NONASCII="1")
        self.git("commit", "-q", "-m", msg, env=env)
        return self.git("rev-parse", "HEAD").strip()

    def message(self, rev="HEAD"):
        return self.git("log", "-1", "--format=%B", rev).strip()


class guarded:
    """a case whose git commands fail is a FAIL row, and the rest still run"""

    def __init__(self, name):
        self.name = name

    def __enter__(self):
        return self

    def __exit__(self, kind, exc, tb):
        if exc is not None:
            row("%s: runs through" % self.name, False,
                "%s: %s" % (kind.__name__, " | ".join(str(exc).split("\n"))[:400]))
        return True


def picked_rows(r, what, rev, path, line, msg):
    """the replayed commit has the picked line and message as written"""
    text = r.read(rev, path)
    row("%s: the picked line is kept" % what, line in text, repr(text))
    # the subject: "git commit --no-edit" after a conflict keeps git's
    # "# Conflicts:" lines below it
    subject = r.message(rev).split("\n")[0]
    row("%s: the message is kept" % what, subject == msg, repr(r.message(rev)))


def base(root, name):
    """master: f.txt; side: three commits whose lines and messages carry
    non-ASCII, made with the hook off, so the source is as an author wrote"""
    r = Repo(root, name)
    r.write("f.txt", "a\nb\nc\n")
    r.commit("base", "f.txt")
    r.git("checkout", "-q", "-b", "side")
    r.write("f.txt", "a\nb side %s\nc\n" % EM)
    s1 = r.commit("side 1 %s" % EM, "f.txt", hook=False)
    r.write("g.txt", "draw %s and %s\n" % (DIAMETER, SQUARE))
    s2 = r.commit("side 2 %s" % DIAMETER, "g.txt", hook=False)
    r.write("h.txt", "x %s\n" % EM)
    s3 = r.commit("side 3", "h.txt", hook=False)
    r.git("checkout", "-q", "master")
    r.write("f.txt", "a\nb main\nc\n")
    r.commit("main 1", "f.txt")
    return r, s1, s2, s3


def resolve(r):
    r.write("f.txt", "a\nb side %s\nc\n" % EM)
    r.git("add", "f.txt")


def main():
    root = tempfile.mkdtemp(prefix="stripnonascii.")
    try:
        # the control: a plain commit is cleaned
        with guarded("plain"):
            r = Repo(root, "plain")
            r.write("a.txt", "one %s two\n" % EM)
            r.commit("note %s here" % EM, "a.txt")
            row("a plain commit: its added line is rewritten",
                r.read("HEAD", "a.txt") == "one -- two\n", repr(r.read("HEAD", "a.txt")))
            row("a plain commit: its message is rewritten",
                r.message() == "note -- here", repr(r.message()))

        # the pre-image rule: a line-ending flip reports every line added
        with guarded("preimage"):
            r = Repo(root, "preimage")
            r.write("u.txt", "// (c) %s Upstream\nint a;\n" % JORG, newline="\r\n")
            r.commit("upstream", "u.txt", hook=False)
            r.write("u.txt", "// (c) %s Upstream\nint a;\nint b; // %s new\n" % (JORG, EM))
            r.commit("flip to LF and add a line", "u.txt")
            text = r.read("HEAD", "u.txt")
            row("an ending flip: the old non-ASCII line stays", JORG in text, repr(text))
            row("an ending flip: the new line is rewritten", "int b; // -- new" in text, repr(text))
            # a moved block of old lines
            r.write("u.txt", "int a;\nint b; // -- new\n// (c) %s Upstream\n" % JORG)
            r.commit("move the header line", "u.txt")
            row("a moved old line stays", JORG in r.read("HEAD", "u.txt"),
                repr(r.read("HEAD", "u.txt")))
            # the allow token
            r.write("k.txt", "sym = '%s'  # nonascii-ok\n" % DIAMETER)
            r.commit("a deliberate symbol", "k.txt")
            row("a nonascii-ok line stays", DIAMETER in r.read("HEAD", "k.txt"))

        # a message naming an escape is ASCII and stays as written
        with guarded("escape"):
            r = Repo(root, "escape")
            r.write("e.txt", "e\n")
            msg = "Name the escape \\u2014, \\U0001F600 and \\N{EM DASH}"
            r.commit(msg, "e.txt")
            row("a message naming an escape is kept byte for byte", r.message() == msg,
                repr(r.message()))

        # replays
        with guarded("pick-clean"):
            r, s1, s2, s3 = base(root, "pick-clean")
            r.git("cherry-pick", s2)
            picked_rows(r, "a clean cherry-pick", "HEAD", "g.txt", DIAMETER, "side 2 %s" % DIAMETER)
            out = subprocess.run([sys.executable, os.path.join(REPO, "scripts", "strip-nonascii.py"),
                                  "--check"], cwd=r.dir, env=r.env, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE)
            err = out.stderr.decode("utf-8", "replace")
            row("--check after a cherry-pick says it would stand down",
                out.returncode == 0 and "would stand down" in err, "rc %d: %s" % (out.returncode, err))

        with guarded("pick-continue"):
            r, s1, s2, s3 = base(root, "pick-continue")
            r.git("cherry-pick", s1, check=False)
            resolve(r)
            r.git("cherry-pick", "--continue")
            picked_rows(r, "a cherry-pick --continue", "HEAD", "f.txt", EM, "side 1 %s" % EM)

        with guarded("pick-commit"):
            r, s1, s2, s3 = base(root, "pick-commit")
            r.git("cherry-pick", s1, check=False)
            resolve(r)
            r.git("commit", "-q", "--no-edit")
            picked_rows(r, "a cherry-pick finished with git commit", "HEAD", "f.txt", EM,
                        "side 1 %s" % EM)

        with guarded("pick-range"):
            r, s1, s2, s3 = base(root, "pick-range")
            r.git("cherry-pick", s1, s2, s3, check=False)
            resolve(r)
            r.git("cherry-pick", "--continue")
            picked_rows(r, "a range, its conflicted first pick", "HEAD~2", "f.txt", EM,
                        "side 1 %s" % EM)
            picked_rows(r, "a range, its second pick", "HEAD~1", "g.txt", SQUARE,
                        "side 2 %s" % DIAMETER)
            picked_rows(r, "a range, its last pick", "HEAD", "h.txt", EM, "side 3")

        # a revert puts back the old line a commit took out
        with guarded("revert-clean"):
            r = Repo(root, "revert-clean")
            r.write("v.txt", "keep %s\nother\n" % EM)
            r.commit("old", "v.txt", hook=False)
            r.write("v.txt", "other\n")
            r.commit("drop it", "v.txt")
            r.git("revert", "--no-edit", "HEAD")
            text = r.read("HEAD", "v.txt")
            row("a clean revert: the line it puts back is kept", EM in text, repr(text))

        with guarded("revert-continue"):
            r = Repo(root, "revert-continue")
            r.write("v.txt", "keep %s\nother\n" % EM)
            r.commit("old", "v.txt", hook=False)
            r.write("v.txt", "other\n")
            r.commit("drop it", "v.txt")
            r.write("v.txt", "other changed\n")
            r.commit("change the rest", "v.txt")
            r.git("revert", "HEAD~1", check=False)
            r.write("v.txt", "keep %s\nother changed\n" % EM)
            r.git("add", "v.txt")
            r.git("revert", "--continue")
            text = r.read("HEAD", "v.txt")
            row("a revert --continue: the line it puts back is kept", EM in text, repr(text))

        with guarded("rebase"):
            r, s1, s2, s3 = base(root, "rebase")
            r.git("checkout", "-q", "side")
            r.git("rebase", "master", check=False)
            resolve(r)
            r.git("rebase", "--continue")
            picked_rows(r, "a rebase --continue, the conflicted pick", "HEAD~2", "f.txt", EM,
                        "side 1 %s" % EM)
            picked_rows(r, "a rebase --continue, a later pick", "HEAD~1", "g.txt", DIAMETER,
                        "side 2 %s" % DIAMETER)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("DONE: %d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
