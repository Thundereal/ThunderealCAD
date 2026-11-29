# SPDX-License-Identifier: LGPL-2.1-or-later
"""A crash ends the process within a bound, whatever its handler meets.

segmentation_fault_handler() writes after the fault: the frames named through
dladdr(), which takes the dynamic loader's lock, then a log entry, which
allocates. After a heap corruption either can block, and the process was left
running until whatever waited for it killed it -- a TestAssemblyWorkbench crash
("double free or corruption") sat to pytest-split's 1800 s limit, its log
ending at frame #17 (2026-11-29). The handler now arms alarm(10), SIGALRM at
its default, as its first act.

Claims, each in a child console program (POSIX only: the handler's bound is
alarm(); the Windows handler, by reading, has none -- it prints through
dbghelp, which allocates, and throws):
  - a child that frees a block twice is gone within the bound, and its raw
    backtrace ends with its "--- end of raw backtrace ---" line;
  - a child whose handler hangs (FC_TEST_CRASH_HANDLER_HANGS, the handler
    stopping where a lock it cannot take would stop it) is gone within the
    bound too, ended by SIGALRM.
"""

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from Document import consoleExe

BOUND = 30  # seconds: the handler's alarm is 10

DOUBLE_FREE = r"""
import ctypes
libc = ctypes.CDLL(None)
libc.malloc.restype = ctypes.c_void_p
libc.free.argtypes = [ctypes.c_void_p]
block = libc.malloc(64)
libc.free(block)
libc.free(block)
print("STILL ALIVE")
"""


@unittest.skipIf(sys.platform == "win32", "the handler's bound is alarm(), POSIX only")
class TestCrashHandlerBound(unittest.TestCase):
    def setUp(self):
        self.exe = consoleExe()
        if not self.exe:
            self.fail("no console program beside this build")
        self.root = tempfile.mkdtemp(prefix="fc-crashbound-")
        home = os.path.join(self.root, "home")
        os.makedirs(home)
        self.env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in (
                "FREECAD_USER_HOME",
                "FREECAD_USER_DATA",
                "FREECAD_USER_TEMP",
                "FC_TEST_CRASH_HANDLER_HANGS",
            )
        }
        self.env["FREECAD_USER_HOME"] = home

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def crash(self, **variables):
        env = dict(self.env)
        env.update(variables)
        started = time.monotonic()
        try:
            done = subprocess.run(
                [
                    self.exe,
                    "-u",
                    os.path.join(self.root, "user.cfg"),
                    "-s",
                    os.path.join(self.root, "system.cfg"),
                    "-c",
                    DOUBLE_FREE,
                ],
                env=env,
                capture_output=True,
                timeout=BOUND,
            )
        except subprocess.TimeoutExpired as e:
            self.fail(
                "the crashed process was still running after %d s: %s"
                % (BOUND, (e.stderr or b"")[-1500:])
            )
        return done, time.monotonic() - started

    def testADoubleFreeEndsTheProcessWithItsBacktrace(self):
        """freed twice: gone within the bound, the raw backtrace written whole"""
        done, took = self.crash()
        err = done.stderr.decode("utf-8", "replace")
        self.assertNotIn("STILL ALIVE", done.stdout.decode("utf-8", "replace"))
        self.assertNotEqual(done.returncode, 0, err[-1500:])
        self.assertIn("--- raw backtrace, before anything that allocates ---", err, err[-1500:])
        self.assertIn("--- end of raw backtrace ---", err, err[-1500:])
        print("double free: ended in %.1f s, exit %d" % (took, done.returncode))

    def testAHungHandlerIsEndedByItsAlarm(self):
        """the handler made to hang: the process still ends, by SIGALRM"""
        done, took = self.crash(FC_TEST_CRASH_HANDLER_HANGS="1")
        self.assertEqual(done.returncode, -signal.SIGALRM, (done.returncode, done.stderr[-1500:]))
        self.assertLess(took, BOUND)
        print("hung handler: ended by SIGALRM in %.1f s" % took)


if __name__ == "__main__":
    unittest.main()
