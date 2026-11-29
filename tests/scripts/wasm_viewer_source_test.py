"""The stale-viewer check (scripts/wasm-viewer-source.py) on a git tree of
its own, so that the day its rule is wrong this test fails and not every
browser GUI test: no viewer is built, no browser runs.

  - a viewer recorded as built from the tree as it is: not stale;
  - one recorded with another digest: the one line, naming both;
  - no record at all (a viewer built before the record was written): the
    line;
  - a file under the viewer's sources edited and not committed: the line --
    the digest is of content;
  - that edit committed, the content unchanged: not stale again;
  - an untracked file there, or an edit outside the sources: not stale.
"""
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "..", "scripts", "wasm-viewer-source.py")
M = runpy.run_path(SCRIPT)
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_NOSYSTEM="1", HOME=tempfile.gettempdir())


def git(repo, *args):
    subprocess.run(["git", "-C", repo, "-c", "core.autocrlf=false"] + list(args),
                   check=True, capture_output=True, env=ENV)


def put(repo, rel, text):
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write(text)


class WasmViewerSource(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp(prefix="wasm-viewer-source-")
        self.wasm = os.path.join(self.repo, "build", "wasm")
        os.makedirs(self.wasm)
        git(self.repo, "init", "-q")
        put(self.repo, "src/Gui/Renderer/BGFXFrame.cpp", "int frame;\n")
        put(self.repo, "src/Gui/Renderer/web/main.ts", "export {};\n")
        put(self.repo, "src/3rdParty/vg-renderer/vg.cpp", "int vg;\n")
        put(self.repo, "src/App/Document.cpp", "int doc;\n")
        put(self.repo, ".gitignore", "build/\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "tree")

    def tearDown(self):
        shutil.rmtree(self.repo, ignore_errors=True)

    def built(self):
        M["write"](os.path.join(self.wasm, M["SOURCE_FILE"]), self.repo)

    def stale(self):
        return M["stale"](self.wasm, self.repo)

    def test_built_from_the_tree_is_not_stale(self):
        self.built()
        self.assertIsNone(self.stale())

    def test_another_digest_is_the_line(self):
        with open(os.path.join(self.wasm, M["SOURCE_FILE"]), "w") as f:
            f.write("%s %s\n" % ("0" * 64, "1" * 40))
        line = self.stale()
        self.assertTrue(line and line.startswith(M["STALE"]), line)
        self.assertIn("built from 000000000000 at 111111111111", line)
        self.assertIn("the tree is at %s" % M["digest"](self.repo)[:12], line)
        self.assertIn("cmake --build build/wasm", line)

    def test_no_record_is_the_line(self):
        line = self.stale()
        self.assertTrue(line and line.startswith(M["STALE"]), line)
        self.assertIn("records no source", line)

    def test_an_uncommitted_edit_counts(self):
        self.built()
        put(self.repo, "src/Gui/Renderer/BGFXFrame.cpp", "int frame2;\n")
        self.assertTrue((self.stale() or "").startswith(M["STALE"]))
        put(self.repo, "src/Gui/Renderer/web/main.ts", "export {}; // edited\n")
        self.assertTrue((self.stale() or "").startswith(M["STALE"]))

    def test_built_with_an_edit_then_committed_is_not_stale(self):
        put(self.repo, "src/3rdParty/vg-renderer/vg.cpp", "int vg2;\n")
        self.built()
        self.assertIsNone(self.stale())
        git(self.repo, "commit", "-q", "-am", "the edit")
        self.assertIsNone(self.stale())

    def test_a_deleted_source_counts(self):
        self.built()
        os.remove(os.path.join(self.repo, "src/Gui/Renderer/BGFXFrame.cpp"))
        self.assertTrue((self.stale() or "").startswith(M["STALE"]))

    def test_untracked_and_outside_do_not_count(self):
        self.built()
        put(self.repo, "src/Gui/Renderer/Scratch.cpp", "int scratch;\n")
        put(self.repo, "src/App/Document.cpp", "int doc2;\n")
        self.assertIsNone(self.stale())


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=2).result
    sys.exit(0 if result.wasSuccessful() else 1)
