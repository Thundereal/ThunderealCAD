"""A drawing page exported where the file cannot be written says so (register 910).

Exported as PDF onto a file that did not open, the page was drawn all the same
on a painter that had not started: 2588 warnings, nothing to the user, and no
file. The SVG export said "failed to open file for writing" in the Report view
only, and wrote on into nothing. And a file that was there was emptied before
the first line was drawn (register 902).

A page with a view and a leader. PDF by exportPageAsPdf(), all pages to one PDF
by printPages(), SVG by exportPageAsSvg(). Onto a read-only file, into a folder
that is not there, and on Windows onto a file another program holds. Claims:
  - an exception that names the file and gives a reason;
  - what was there is there, byte for byte, and nothing else is left beside it;
  - Qt has no complaint of a painter that is not active;
  - the page is as before: its frames shown as they were, and exported after
    onto a good name the file is as large as the one made before;
  - File > Export (TechDrawGui.export) raises the same.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import stat
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GOOD = b"GOOD " * 2000
painter = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def listen(kind, context, message):
    if "ainter" in message:
        painter.append(message)


def make():
    doc = FreeCAD.newDocument("Refused")
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                     "A4_Landscape_blank.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.X, view.Y = 120.0, 110.0
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(2.5)
    return page


def hold(path):
    """The file open in this process as another program would have it, shared
    with nobody; gives it back when called"""
    import ctypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = ctypes.c_void_p
    k.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                              ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = k.CreateFileW(path, 0x80000000, 0, None, 3, 0, None)
    return lambda: k.CloseHandle(handle)


def refused(what, export, path, there):
    del painter[:]
    folder = os.path.dirname(path)
    before = sorted(os.listdir(folder)) if os.path.isdir(folder) else None
    try:
        export(path)
        said = None
    except Exception as e:
        said = "%s: %s" % (type(e).__name__, e)
    settle(0.3)
    name = os.path.basename(path)
    check("%s: refused, the file named" % what, said is not None and name in said, said)
    # more than the two words every failure had
    reason = (said or "").replace(path, "").replace(path.replace("\\", "/"), "")
    check("%s: with a reason" % what, len(reason) > 40, reason)
    check("%s: no painter that is not active" % what, not painter,
          "%d messages, %s" % (len(painter), painter[:1]))
    after = sorted(os.listdir(folder)) if os.path.isdir(folder) else None
    check("%s: nothing left beside it" % what, after == before, (before, after))
    if there:
        there()


def run():
    old = None
    try:
        import TechDrawGui

        page = make()
        old = QtCore.qInstallMessageHandler(listen)
        kinds = (("PDF", "a.pdf", lambda p: TechDrawGui.exportPageAsPdf(page, p)),
                 ("all pages to PDF", "all.pdf", lambda p: TechDrawGui.printPages([page], "", p)),
                 ("SVG", "a.svg", lambda p: TechDrawGui.exportPageAsSvg(page, p)),
                 ("File > Export, PDF", "e.pdf", lambda p: TechDrawGui.export([page], p)),
                 ("File > Export, SVG", "e.svg", lambda p: TechDrawGui.export([page], p)))
        for kind, name, export in kinds:
            folder = os.path.join(OUT, "f-" + name.replace(".", "-"))
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, name)
            export(path)
            settle(0.3)
            size = os.path.getsize(path)
            check("%s: a good export" % kind, size > 1000, size)
            frames = page.ViewObject.ShowFrames

            def as_it_was():
                with open(path, "rb") as f:
                    check("%s: what was there is there" % kind, f.read() == GOOD)

            with open(path, "wb") as f:
                f.write(GOOD)
            os.chmod(path, stat.S_IREAD)
            if os.access(path, os.W_OK):
                note("INFO this user writes read-only files: that case left out")
            else:
                refused("%s, read-only" % kind, export, path, as_it_was)
            os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
            if sys.platform == "win32":
                free = hold(path)
                refused("%s, held by another" % kind, export, path, None)
                free()
                as_it_was()
            refused("%s, no such folder" % kind, export, os.path.join(folder, "none", name), None)
            check("%s: the frames as they were" % kind, page.ViewObject.ShowFrames == frames)
            export(path)
            settle(0.3)
            again = os.path.getsize(path)
            check("%s: exported after, the same file" % kind, abs(again - size) < size * 0.02 + 40,
                  (size, again))
            check("%s: alone in its folder" % kind, os.listdir(folder) == [name],
                  os.listdir(folder))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        QtCore.qInstallMessageHandler(old)
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
