"""MEASURE ONLY, NEVER LANDS: do opens and closes leave transactions alive?

Not a test and not registered. Two uses of the one file:

1. Under FreeCAD, as a GUI probe:

     FC_TXN_TRACE=1 TXN_MODELS=/path/a.FCStd:/path/b.FCStd \
       scripts/gui-test.sh tests/gui/measure-transaction-live-count.py OUT --timeout 1800

   Each model in TXN_MODELS (os.pathsep-separated) is opened and closed
   TXN_ROUNDS times (default 5), the event loop run TXN_OPEN_WAIT seconds
   after each open (default 3) and TXN_CLOSE_WAIT after each close
   (default 2). With FC_TXN_TRACE set, the build of this branch writes to
   stderr (OUT/run.log under gui-test.sh):
     TXN-OPEN <ptr> doc=.. restoring=.. closing=.. clearing=.. implicit=..
              live=<alive after the new one> name=..
       followed by its stack (where execinfo exists) and TXN-END-STACK;
     TXN-DEL <ptr> live=<alive after this one>
   and this probe writes "MEASURE open|close <model> <round>" between
   them, so each transaction is placed in the round that opened it.
   OUT/result.txt ends in DONE when the probe ran to its end.

2. With plain Python, to read that log:

     python3 tests/gui/measure-transaction-live-count.py --summary OUT/run.log

   It counts TXN-OPEN and TXN-DEL lines, pairs each open with the next
   delete of its pointer, and prints every transaction never deleted: the
   MEASURE phase it was opened in, its flags, and its stack. "unmatched 0"
   and the last live= at 0 mean opens and closes leave nothing alive.
"""
import os
import sys


def summary(path):
    opened = {}     # ptr -> (phase, line, stack lines)
    unmatched_del = 0
    n_open = n_del = 0
    phase = "(before the probe)"
    last_live = None
    with open(path, errors="replace") as f:
        lines = iter(f.read().splitlines())
    for line in lines:
        if line.startswith("MEASURE "):
            phase = line
        elif line.startswith("TXN-OPEN "):
            n_open += 1
            ptr = line.split()[1]
            stack = []
            for s in lines:
                if s.startswith("TXN-END-STACK"):
                    break
                stack.append(s)
            opened[ptr] = (phase, line, stack)
            last_live = line.split("live=")[1].split()[0]
        elif line.startswith("TXN-DEL "):
            n_del += 1
            ptr = line.split()[1]
            last_live = line.split("live=")[1].split()[0]
            if opened.pop(ptr, None) is None:
                unmatched_del += 1
    print("TXN-OPEN %d  TXN-DEL %d  last live=%s" % (n_open, n_del, last_live))
    print("unmatched %d (opened, never deleted); deletes of transactions not "
          "opened by a document: %d" % (len(opened), unmatched_del))
    for ptr, (ph, line, stack) in opened.items():
        print("\n== %s\n   in phase: %s" % (line, ph))
        for s in stack:
            print("   " + s)
    return 0


if __name__ == "__main__" and "--summary" in sys.argv:
    sys.exit(summary(sys.argv[sys.argv.index("--summary") + 1]))

import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MODELS = [m for m in os.environ.get("TXN_MODELS", "").split(os.pathsep) if m]
ROUNDS = int(os.environ.get("TXN_ROUNDS", "5"))
OPEN_WAIT = float(os.environ.get("TXN_OPEN_WAIT", "3"))
CLOSE_WAIT = float(os.environ.get("TXN_CLOSE_WAIT", "2"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def mark(msg):
    sys.stderr.write("MEASURE %s\n" % msg)
    sys.stderr.flush()


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def run():
    try:
        home = os.environ.get("FREECAD_USER_HOME", "")
        assert home and FreeCAD.getUserConfigDir().startswith(home), \
            "not in a made user home: %s" % FreeCAD.getUserConfigDir()
        assert MODELS, "TXN_MODELS names no model"
        note("INFO FC_TXN_TRACE %s" % ("set" if os.environ.get("FC_TXN_TRACE") else
                                       "NOT SET: the log will have no TXN lines"))
        for path in MODELS:
            base = os.path.basename(path)
            for i in range(ROUNDS):
                mark("open %s %d" % (base, i))
                doc = FreeCAD.openDocument(path)
                settle(OPEN_WAIT)
                name = doc.Name
                mark("close %s %d" % (base, i))
                FreeCAD.closeDocument(name)
                settle(CLOSE_WAIT)
            note("INFO %s: %d opens and closes" % (base, ROUNDS))
        mark("END")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
