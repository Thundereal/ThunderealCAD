# SPDX-License-Identifier: LGPL-2.1-or-later
"""A TechDraw panel opened for a view that is on no page fails cleanly (543).

Ports of upstream wwmayer's series (4e4d16795c, 1d42cfba60, 554041749a, 139a91d6f9,
b0f1918723, 030b4a29d6): the task panels of a section, a complex section, a detail, a
leader line, a rich text annotation and a projection group dereferenced their view's
page, or returned half built, when the view was on no page. Each object is made here
outside any page and its edit opened. Claims, for each: the process goes on, and no
task panel is left open.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def try_edit(doc, obj, name):
    note("INFO opening the edit of %s" % name)
    try:
        FreeCADGui.getDocument(doc.Name).setEdit(obj.Name, 0)
    except Exception as e:
        note("INFO %s raised %s" % (name, str(e).splitlines()[0] if str(e) else type(e).__name__))
    settle(1.0)
    open_panel = bool(FreeCADGui.Control.activeDialog())
    if open_panel:
        FreeCADGui.Control.closeDialog()
        settle(0.5)
    try:
        FreeCADGui.getDocument(doc.Name).resetEdit()
    except Exception:
        pass
    settle(0.3)
    check("%s on no page: the process goes on, no panel left open" % name, not open_panel,
          open_panel)


def run():
    try:
        import TechDrawGui  # noqa: F401
        doc = FreeCAD.newDocument("NoPage")
        box = doc.addObject("Part::Box", "Block")
        doc.recompute()
        base = doc.addObject("TechDraw::DrawViewPart", "Base")
        base.Source = [box]
        sec = doc.addObject("TechDraw::DrawViewSection", "Section")
        sec.BaseView = base
        sec.Source = [box]
        cplx = doc.addObject("TechDraw::DrawComplexSection", "Complex")
        cplx.BaseView = base
        cplx.Source = [box]
        det = doc.addObject("TechDraw::DrawViewDetail", "Detail")
        det.BaseView = base
        det.Source = [box]
        lead = doc.addObject("TechDraw::DrawLeaderLine", "Leader")
        lead.LeaderParent = base
        anno = doc.addObject("TechDraw::DrawRichAnno", "Anno")
        anno.AnnoParent = base
        group = doc.addObject("TechDraw::DrawProjGroup", "Group")
        group.Source = [box]
        settle(1.0)
        for obj, name in ((sec, "a section"), (cplx, "a complex section"), (det, "a detail"),
                          (lead, "a leader line"), (anno, "a rich text annotation"),
                          (group, "a projection group")):
            try_edit(doc, obj, name)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
