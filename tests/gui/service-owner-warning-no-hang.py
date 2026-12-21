# SPDX-License-Identifier: LGPL-2.1-or-later
"""A helper's owner thread that warns does not hang a recompute.

Register 839. A Box recomputed from Python has its view meshed by a helper
process (Workers/MeshInWorker): the GUI thread waits for the helper's owner
thread, holding the GIL. With a Python console observer attached
(FreeCAD.Console.AttachObserver -- the MCP console attaches one), anything
the owner said while starting its helper was handed to the observer on the
owner thread, which took the GIL to do it: the owner waited for the GUI
thread, the GUI thread for the owner, and the application hung for good. On
Linux a Qt warning was enough -- an XDG_RUNTIME_DIR Qt cannot make, met
when the owner names its socket.

FC_SERVICE_TEST_OWNER_WARNING (the row's environment) has the first owner
say two console warnings and one Qt warning (through the GUI's message
handler, as the runtime folder's was) before it names its socket, and the
first call's caller one once its call is met.

Claims:
  - no helper was started before the observer was attached (or the row
    proves nothing; said, not failed);
  - the recompute returns, and the Box's view is meshed;
  - the observer hears each of the four lines once, on the GUI thread;
  - the owner's three in the order said, and the caller's after them.

Run through scripts/gui-test.sh; a hang is its timeout ("no DONE").
"""
import os
import re
import threading
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
HOOK = "ServiceWorkers test hook"
WANTED = [
    "the owner's warning 1 of 2",
    "the owner's warning 2 of 2",
    "the owner's Qt warning",
    "the caller's warning, its call met",
]
MAIN = threading.get_ident()
heard = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observer(notifier, msg, level):
    if HOOK in msg:
        heard.append((msg.strip(), threading.get_ident() == MAIN))


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        time.sleep(0.02)


def run():
    try:
        check("the hook is set for the row (FC_SERVICE_TEST_OWNER_WARNING)",
              os.environ.get("FC_SERVICE_TEST_OWNER_WARNING") == "1",
              os.environ.get("FC_SERVICE_TEST_OWNER_WARNING"))
        spawned = Part.meshServiceInfo().get("Spawned", 0)
        if spawned:
            note("INFO a helper was started before the observer: %d; the hook has spoken"
                 % spawned)
        FreeCAD.Console.AttachObserver(observer)
        doc = FreeCAD.newDocument("OwnerWarning")
        doc.addObject("Part::Box", "Box")
        t0 = time.monotonic()
        doc.recompute()
        took = time.monotonic() - t0
        check("the recompute returns", True, "%.2f s" % took)
        settle(1.0)
        info = Part.meshServiceInfo()
        check("the Box's view was meshed by a helper", info.get("Worker", 0) >= 1, info)
        FreeCAD.Console.DetachObserver(observer)
        # a warning on a thread running an object's recompute names it at
        # its end (ConsoleContext): " [OwnerWarning#Box]"
        lines = [re.sub(r" \[[^\]]*\]$", "", m.split(HOOK + ": ", 1)[-1]) for m, _ in heard]
        if spawned:
            note("SKIP what the observer heard: the hook spoke before it was attached")
        else:
            check("the observer heard each line once", sorted(lines) == sorted(WANTED), lines)
            check("each on the GUI thread", all(main for _, main in heard), heard)
            check("the owner's in the order said, the caller's after them", lines == WANTED,
                  lines)
        FreeCAD.closeDocument(doc.Name)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
