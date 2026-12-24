"""A finished guest wheel of the sandbox holds no path of the box that built
it (register 997).

The guest's compiled module keeps the name of a source file wherever one
throws or asserts: the path the compiler was given. A wheel is published, and
what it holds of the builder's folders -- the account's name among them --
goes out with it. The guest's build maps those paths out; the check of
src/Tools/bindings/sandboxSourceStamp.py (--paths, and as part of --check)
reads every entry of a finished wheel and names the entries that hold one.

  - a wheel whose compiled entry holds a source file by its whole path, of a
    Unix box or of a Windows one: refused, the entry named, the path not
    repeated;
  - one that holds an account's folder in a text entry: refused, that entry
    named;
  - one with the names the guest's build leaves (src/Base/Unit.cpp): passes;
  - the guest wheels this build has staged: pass. Where none is staged the
    row says so and has looked at the three above only.

Arguments: the script, and the folder of the staged wheels.
"""

import glob
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile

TOOL, STAGED = sys.argv[1], sys.argv[2]
MODULE = "_fcx_image.cpython-314-wasm32-emscripten.so"
UNIX = b"/work/someone/checkout/src/Base/Unit.cpp"
WINDOWS = b"D:\\work\\checkout\\src\\App\\Range.cpp"
ACCOUNT = b"made in /home/someone/build/tree\n"
LEFT = b"src/Base/Unit.cpp\0include/boost/throw_exception.hpp\0generated/App/DocumentPy.cpp"


def wheel(folder, name, entries):
    path = os.path.join(folder, name)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for entry, data in entries.items():
            z.writestr(entry, data)
    return path


def paths(path):
    run = subprocess.run(
        [sys.executable, TOOL, "--paths", path],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    return run.returncode, run.stdout.decode("utf-8", "replace")


class GuestWheelNoBuildPath(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def made(self, name, entries):
        return paths(wheel(self.folder.name, name, entries))

    def test_a_source_by_its_whole_path_is_refused(self):
        for which, path in (("unix", UNIX), ("windows", WINDOWS)):
            code, said = self.made(
                which + ".whl",
                {MODULE: b"\0\1\2" + path + b"\0\3", "fcx_image-0.1.0.dist-info/METADATA": b"x\n"},
            )
            self.assertNotEqual(code, 0, said)
            self.assertIn(MODULE, said)
            self.assertNotIn("METADATA", said)
            self.assertNotIn("checkout", said)

    def test_an_account_folder_in_a_text_entry_is_refused(self):
        code, said = self.made(
            "account.whl", {MODULE: LEFT, "fcx_image-0.1.0.dist-info/METADATA": ACCOUNT}
        )
        self.assertNotEqual(code, 0, said)
        self.assertIn("METADATA", said)
        self.assertNotIn(MODULE, said)
        self.assertNotIn("someone", said)

    def test_the_names_the_build_leaves_pass(self):
        code, said = self.made(
            "left.whl", {MODULE: b"\0" + LEFT + b"\0", "fcx_image-0.1.0.dist-info/METADATA": b"x\n"}
        )
        self.assertEqual(code, 0, said)

    def test_the_staged_wheels_hold_none(self):
        staged = sorted(glob.glob(os.path.join(STAGED, "fcx_image-*.whl")))
        if not staged:
            self.skipTest("no guest wheel staged in " + STAGED)
        for path in staged:
            code, said = paths(path)
            self.assertEqual(code, 0, said)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1], verbosity=2)
