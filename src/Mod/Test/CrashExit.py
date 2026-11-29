# SPDX-License-Identifier: LGPL-2.1-or-later
"""A crashed process ends, and leaves its dump (Windows).

Run headless with:  FreeCADCmd -t CrashExit

Each case starts a console program of its own that faults on purpose, with
Python's own means, no command of the product's: faulthandler._read_null(), a
real access violation (not _sigsegv(), which on Windows only raise()s a
SIGSEGV with no exception record), and os.abort(). The child must be gone
within LIMIT seconds and leave crash.dmp and a crash-*.log in its profile.

Two ways it did not, both measured on main c4c0efab8e (2026-11-30):
  - after the handler ran, its C++ throw had unwound through CPython's own C
    frames and the interpreter thought the GIL still held: the process hung
    for good at exit, in InterpreterSingleton::finalize's
    PyEval_RestoreThread; and ThunderealCmd wrote no crash.dmp at all;
  - a handler that itself never ends (dbghelp stalling, a lock the faulting
    thread holds) was ended by nothing. FC_CRASH_TEST_HANG=1, read once at
    start, makes the handler hang on purpose after the dump; the crash
    watchdog must then end the process with the crash's own code.

The child is given its parameter files by name (-u, -s) in the scratch
folder as well as FREECAD_USER_HOME (see UserPaths.py): it never touches the
profile of whoever runs it.
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

import FreeCAD

# The dump's bound (20 s), the handler's (10 s) and the exit's (10 s), with
# room for a slow box: past this the child is taken to hang.
LIMIT = 60

ACCESS_VIOLATION = 0xC0000005
ABORT_EXIT = 3  # what the CRT's abort() ends with


def consoleExe():
    ext = ".exe" if sys.platform == "win32" else ""
    base = os.path.splitext(os.path.basename(sys.executable))[0]
    for name in (base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd"):
        exe = os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
        if os.path.isfile(exe):
            return exe
    return None


@unittest.skipUnless(sys.platform == "win32", "the Windows crash path (POSIX: crash-handler-alarm)")
class CrashExit(unittest.TestCase):
    def setUp(self):
        self.exe = consoleExe()
        if not self.exe:
            self.skipTest("no FreeCADCmd beside this build")
        self.root = tempfile.mkdtemp(prefix="crashexit-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def crash(self, how, hang=False):
        """Runs a child that faults by `how` (Python code); returns its exit
        code, the seconds it took, its home folder and its output."""
        home = os.path.join(self.root, "home")
        os.makedirs(home)
        script = os.path.join(self.root, "crash.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write("import faulthandler, os\nprint('faulting', flush=True)\n%s\n" % how)
        env = dict(os.environ)
        env["FREECAD_USER_HOME"] = home
        env.pop("FREECAD_USER_DATA", None)
        env.pop("FREECAD_USER_TEMP", None)
        if hang:
            env["FC_CRASH_TEST_HANG"] = "1" if hang is True else hang
        else:
            env.pop("FC_CRASH_TEST_HANG", None)
        args = [self.exe,
                "-u", os.path.join(self.root, "user.cfg"),
                "-s", os.path.join(self.root, "system.cfg"),
                script]
        start = time.monotonic()
        try:
            done = subprocess.run(args, env=env, capture_output=True, timeout=LIMIT,
                                  stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"")[-1500:].decode(errors="replace")
            self.fail("the child was still running after %d s (killed); its output:\n%s"
                      % (LIMIT, out))
        took = time.monotonic() - start
        out = (done.stdout + done.stderr)[-1500:].decode(errors="replace")
        return done.returncode & 0xFFFFFFFF, took, home, out

    def assertLeftItsRecord(self, home, out, log=True):
        """crash.dmp, not empty, and -- unless the handler hung on purpose
        right after the dump, before its log -- a crash-*.log"""
        found = [os.path.relpath(p, home) for p in glob.glob(os.path.join(home, "**", "*"),
                                                              recursive=True)]
        dump = [p for p in found if os.path.basename(p) == "crash.dmp"]
        self.assertTrue(dump, "no crash.dmp; the profile has %s\n%s" % (found, out))
        self.assertGreater(os.path.getsize(os.path.join(home, dump[0])), 0, "crash.dmp empty")
        logs = [p for p in found if os.path.basename(p).startswith("crash-")
                and p.endswith(".log")]
        if log:
            self.assertTrue(logs, "no crash-*.log; the profile has %s\n%s" % (found, out))

    def testAnAccessViolationEnds(self):
        code, took, home, out = self.crash("faulthandler._read_null()")
        self.assertLeftItsRecord(home, out)

    def testAnAbortEnds(self):
        code, took, home, out = self.crash("os.abort()")
        self.assertLeftItsRecord(home, out)

    def testAHungHandlerIsEnded(self):
        code, took, home, out = self.crash("faulthandler._read_null()", hang=True)
        self.assertEqual(code, ACCESS_VIOLATION, "exit code %#x\n%s" % (code, out))
        self.assertLeftItsRecord(home, out, log=False)

    def testAHungExitAfterACrashIsEnded(self):
        # The handler finishes and the process goes on to its exit, which then
        # hangs (FC_CRASH_TEST_HANG=exit, right after the exit's bound is
        # armed): the bound ends it, with the crash's code, the log written.
        code, took, home, out = self.crash("faulthandler._read_null()", hang="exit")
        self.assertEqual(code, ACCESS_VIOLATION, "exit code %#x\n%s" % (code, out))
        self.assertLeftItsRecord(home, out)

    def testAHungAbortHandlerIsEnded(self):
        code, took, home, out = self.crash("os.abort()", hang=True)
        self.assertEqual(code, ABORT_EXIT, "exit code %#x\n%s" % (code, out))
        self.assertLeftItsRecord(home, out, log=False)


if __name__ == "__main__":
    unittest.main()
