"""A start says nothing of a graphics card maker's library that is not there.

The Cycles engine looks for the library of every maker as the compute devices
are listed, which a 3D view does as it is made. On a computer without the card
the terminal had, at each start, "WARNING: HIPEW initialization failed: Error
opening HIP dynamic library" (AMD), or the like of it for NVIDIA. The user took
it for an error (entry 1332). With such a card in the computer the warning is
right: the card is not used for want of its library.

Claims, of what the program wrote to its terminal (the run's own log):
  - what is written to the terminal is found there, or the rest says nothing;
  - with the devices listed, a library that could not be opened is warned of
    only if a card of its maker is in the computer.

The cards are read from Linux's list of PCI devices; elsewhere, without Cycles,
or where the run keeps no such log, it skips.
"""

import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
LOG = os.path.join(OUT, "run.log")
PCI = "/sys/bus/pci/devices"
MARK = "written to the terminal by the test"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def written():
    with open(LOG, encoding="utf-8", errors="replace") as f:
        return f.read()


def cards():
    """The PCI numbers of the makers of this computer's display cards"""
    found = set()
    for device in os.listdir(PCI):
        with open(os.path.join(PCI, device, "class"), encoding="ascii") as f:
            kind = int(f.read(), 16) >> 16
        with open(os.path.join(PCI, device, "vendor"), encoding="ascii") as f:
            if kind == 3:
                found.add(int(f.read(), 16))
    return found


def run():
    try:
        FreeCAD.newDocument("Start")
        devices = FreeCADGui.cyclesDevices()
        if not devices:
            note("SKIP this build has no Cycles")
            return
        note("INFO devices %s" % (devices,))
        if not os.path.isfile(LOG) or not os.path.isdir(PCI):
            note("SKIP the run keeps no log of the terminal, or no list of the cards")
            return
        os.write(2, (MARK + "\n").encode("ascii"))
        end = time.monotonic() + 10
        while MARK not in written() and time.monotonic() < end:
            QtCore.QCoreApplication.processEvents()
            time.sleep(0.05)
        if not check("what is written to the terminal is found in the log", MARK in written()):
            return
        # HIPEW and CUEW are the engine's loaders of AMD's and NVIDIA's library
        here = cards()
        note("INFO makers of the cards here: %s" % sorted(hex(v) for v in here))
        for maker, loader, vendor in (("AMD", "HIPEW", 0x1002), ("NVIDIA", "CUEW", 0x10DE)):
            pattern = r"WARNING.*\b%s initialization failed: Error opening" % loader
            said = [line for line in written().splitlines() if re.search(pattern, line)]
            if vendor in here:
                note("INFO a card of %s is here, and may be warned of: %s" % (maker, said))
            else:
                check("no card of %s, and no warning of its library" % maker, not said, said)
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc())
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(0, QtGui.QApplication.instance().quit)


QtCore.QTimer.singleShot(1000, run)
