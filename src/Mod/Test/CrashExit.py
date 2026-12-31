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
import ctypes
import glob
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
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
        # in a folder as a user of that name has it: its log was not opened (register 1460)
        self.root = tempfile.mkdtemp(prefix="crashexit-M\u00fcller-\u0394\u94a2-")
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
        return [os.path.join(home, p) for p in logs]

    def assertHasRawFrames(self, logs, module=None, cut=False):
        """The frames from the unwind tables, written before the symbolised
        walk that the bound may cut short (Base::CrashWatchdog::rawFrames):
        a #0 line and the table of modules, with `module` in it if given;
        then the walk's last line, "stack complete" -- or, `cut`, the
        bounder's "stack cut at N s, raw frames above" and no "complete" """
        text = ""
        for p in logs:
            with open(p, encoding="utf-8", errors="replace") as f:
                text += f.read()
        self.assertIn("raw frames (unwind tables, no symbols):", text, text[-1500:])
        self.assertRegex(text, r"#0  0x[0-9a-f]{16}  0x[0-9a-f]{16}\+0x[0-9a-f]+", text[-1500:])
        self.assertIn("raw frames' modules:", text, text[-1500:])
        if module:
            modules = text.split("raw frames' modules:", 1)[1]
            self.assertIn(module.lower(), modules.lower(), modules[:1500])
        if cut:
            self.assertRegex(text, r"stack cut at \d+ s, raw frames above", text[-1500:])
            self.assertNotIn("stack complete", text, text[-1500:])
        else:
            self.assertIn("stack complete", text, text[-1500:])
            self.assertNotIn("stack cut at", text, text[-1500:])

    def testAnAccessViolationEnds(self):
        code, took, home, out = self.crash("faulthandler._read_null()")
        # the fault is in faulthandler's _read_null, in the interpreter's DLL
        self.assertHasRawFrames(self.assertLeftItsRecord(home, out), "python312.dll")

    def testAnAbortEnds(self):
        code, took, home, out = self.crash("os.abort()")
        self.assertHasRawFrames(self.assertLeftItsRecord(home, out))

    def testACutWalkLeavesTheRawFrames(self):
        # The symbolised walk never ends (FC_CRASH_TEST_HANG=walk, as one that
        # loads symbols through a DLP hook took longer than the bound): the
        # bound ends the process, the raw frames are in the log above the
        # bounder's "stack cut" line.
        code, took, home, out = self.crash("faulthandler._read_null()", hang="walk")
        self.assertEqual(code, ACCESS_VIOLATION, "exit code %#x\n%s" % (code, out))
        self.assertHasRawFrames(self.assertLeftItsRecord(home, out), "python312.dll", cut=True)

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


@unittest.skipUnless(sys.platform == "win32", "the stack is the system's own setting elsewhere")
class StackRoom(unittest.TestCase):
    """The programs have the stack they have on Linux, 8 MB (register 1603).

    With the linker's 1 MB a pad up to a solid of 420 small faces ended the
    program: the kernel calls itself for face after face.
    """

    ROOM = 8 * 1024 * 1024

    def testOfThePrograms(self):
        exe = consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        folder, name = os.path.split(exe)
        named = name[:-len("Cmd.exe")]
        for name in (named + ".exe", named + "Cmd.exe"):
            path = os.path.join(folder, name)
            if name == named + ".exe" and not os.path.isfile(path):
                continue  # built without the GUI
            with open(path, "rb") as f:
                head = f.read(4096)
            start = struct.unpack_from("<I", head, 0x3C)[0]
            self.assertEqual(head[start:start + 4], b"PE\0\0", name)
            # SizeOfStackReserve of a 64 bit program's optional header
            self.assertEqual(struct.unpack_from("<H", head, start + 24)[0], 0x20B, name)
            reserve = struct.unpack_from("<Q", head, start + 24 + 72)[0]
            self.assertGreaterEqual(reserve, self.ROOM, name)

    def testOfASideThread(self):
        """One that asks for no stack of its own is given the program's"""
        found = []

        def measure():
            low, high = ctypes.c_size_t(), ctypes.c_size_t()
            ctypes.windll.kernel32.GetCurrentThreadStackLimits(
                ctypes.byref(low), ctypes.byref(high))
            found.append(high.value - low.value)

        thread = threading.Thread(target=measure)
        thread.start()
        thread.join()
        self.assertGreaterEqual(found[0], self.ROOM - 65536)


LEAVES = """
import os
import time
import FreeCAD

doc = FreeCAD.newDocument("Leaves")
doc.UndoMode = 1
holder = doc.addObject("App::FeaturePython", "Holder")
holder.addProperty("App::PropertyString", "Text")
for i in range(6):
    doc.openTransaction("change%d" % i)
    holder.Text = os.urandom(6000000).hex()
    doc.commitTransaction()
time.sleep(float(os.environ["LATE"]))
print("before the end", flush=True)
os._exit(0)
"""


class ExitWhileTheLogWrites(unittest.TestCase):
    """A process that ends while its change log is writing ends (register 1611).

    Windows ends every other thread before the exit handlers run, but one in the
    middle of a write only as the disk is done with it. The log's writer was asked
    at once whether it is gone, passed for alive, and was waited for for ever: 4 of
    12 such processes stayed.
    """

    RUNS = 12

    def testItEnds(self):
        exe = consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        root = tempfile.mkdtemp(prefix="fc-leaves-")
        self.addCleanup(shutil.rmtree, root, True)
        script = os.path.join(root, "leaves.py")
        with open(script, "w") as f:
            f.write(LEAVES)
        for run in range(self.RUNS):
            home = os.path.join(root, "run%d" % run)
            temp = os.path.join(home, "temp")
            os.makedirs(temp)
            env = dict(os.environ, FREECAD_USER_HOME=home, FREECAD_USER_TEMP=temp,
                       LATE=str(run * 0.05))
            env.pop("FREECAD_USER_DATA", None)
            with self.subTest(late=env["LATE"]):
                try:
                    done = subprocess.run([exe, script], env=env, capture_output=True,
                                          stdin=subprocess.DEVNULL, timeout=LIMIT)
                except subprocess.TimeoutExpired as e:
                    self.fail("still there after %d s, it had said %r" % (LIMIT, e.stdout))
                self.assertIn(b"before the end", done.stdout)
                self.assertEqual(done.returncode, 0)
            shutil.rmtree(home, True)


if __name__ == "__main__":
    unittest.main()
