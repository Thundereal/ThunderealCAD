"""Insert Clip Group puts the clip on the page, and views go in and out of it (register 534).

Insert Clip Group made the clip object but ran "addView(<clip>))" -- one
parenthesis too many -- so the line failed and the clip never reached the
page. Add View to Clip Group then always answered "Clip and View must be from
same Page.", and no view could go into a clip.

Claims, a part's view on a default page:
  - Insert Clip Group: one Clip, on the page, one undo step "Create Clip";
  - the clip and the view selected, Add View to Clip Group: no message box, the
    view in the clip's Views;
  - the view selected, Remove View from Clip Group: no message box, the clip's
    Views empty, the view still on the page.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
BOXES = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    tail = (" | %s" % (detail,)) if detail != "" else ""
    note("%s %s%s" % ("PASS" if cond else "FAIL", name, tail))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.005)


def watchdog():
    """a message box: noted and closed, so a refusal cannot hold the run"""
    dlg = QtWidgets.QApplication.activeModalWidget()
    if isinstance(dlg, QtWidgets.QMessageBox):
        BOXES.append(dlg.text())
        dlg.accept()


def run_cmd(doc, names, cmd):
    del BOXES[:]
    FreeCADGui.Selection.clearSelection()
    for n in names:
        FreeCADGui.Selection.addSelection(doc.Name, n)
    FreeCADGui.runCommand(cmd)
    settle(1.5)
    return list(BOXES)


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1500, 950)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("Clip")
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        FreeCADGui.runCommand("TechDraw_PageDefault")
        settle(1.5)
        page = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"][0]
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        doc.recompute()
        settle(1.0)

        undo0 = len(doc.UndoNames)
        said = run_cmd(doc, [], "TechDraw_ClipGroup")
        clips = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawViewClip"]
        check("Insert Clip Group makes one clip", len(clips) == 1, [o.Name for o in clips])
        if not clips:
            note("DONE")
            return
        clip = clips[0]
        check("the clip is on the page", clip in page.Views, [o.Name for o in page.Views])
        added = doc.UndoNames[:len(doc.UndoNames) - undo0]
        check("one undo step, Create Clip", added == ["Create Clip"], added)
        check("and no message box", not said, said)

        said = run_cmd(doc, [clip.Name, view.Name], "TechDraw_ClipGroupAdd")
        check("Add View to Clip Group: no message box", not said, said)
        check("the view is in the clip", [o.Name for o in clip.Views] == ["View"],
              [o.Name for o in clip.Views])

        said = run_cmd(doc, [view.Name], "TechDraw_ClipGroupRemove")
        check("Remove View from Clip Group: no message box", not said, said)
        check("the clip is empty again", not clip.Views, [o.Name for o in clip.Views])
        check("and the view is still on the page", view in page.Views,
              [o.Name for o in page.Views])
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


WATCH = QtCore.QTimer()
WATCH.setInterval(300)
WATCH.timeout.connect(watchdog)
WATCH.start()
QtCore.QTimer.singleShot(2000, run)
