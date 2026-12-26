"""A recovered document has the tabs it had, not more (register 1202).

The user, after a crash: "one of the document is opened twice". It was one
document in two tabs: its drawing page beside an empty pane, and its 3D view
in a tab of its own, both named after the document. The page had been made
after the last version the history held. Replaying the rows after it opened
the page beside the 3D view, and the version's tab layout, applied later,
took the 3D view away from there.

A crashed session is a copy of an open document's transient folder. Claims:
  - a page made after the last version: recovered in one tab, page and 3D
    view side by side, no pane empty, as it was;
  - a version with the page in it: the same;
  - a page alone in a tab, saved and opened: the tab says Page.
"""
import glob
import os
import shutil
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PREFS = App.ParamGet("User parameter:BaseApp/Preferences/Document")
PLACES = App.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
VERSIONS = "TransactionLogSnapshotTransactions"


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
        time.sleep(0.005)


def kind(widget):
    return widget.metaObject().className()


def tabs():
    """Each tab of a document: its title, and what each pane holds"""
    found = []
    for area in Gui.getMainWindow().findChildren(QtWidgets.QMdiArea):
        for sub in area.subWindowList():
            panes = ["page"] if kind(sub.widget()) == "TechDrawGui::MDIViewPage" else []
            for cell in sub.widget().findChildren(QtWidgets.QWidget):
                if kind(cell) == "Gui::ViewAreaCell":
                    inside = [kind(w) for w in cell.findChildren(QtWidgets.QWidget)]
                    panes.append("3D" if "Gui::View3DInventor" in inside
                                 else "page" if "TechDrawGui::MDIViewPage" in inside
                                 else "empty")
            if panes:
                found.append((sub.windowTitle().replace("[*]", ""), sorted(panes)))
    return found


def document(page_versioned):
    """A box, a version, and a page after it (or in a version of its own)"""
    PREFS.SetInt(VERSIONS, 1)
    doc = App.newDocument("Side")
    doc.UndoMode = 1
    doc.openTransaction("Box")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    doc.commitTransaction()
    settle(1)
    PREFS.SetInt(VERSIONS, 0)
    doc.openTransaction("Page")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = glob.glob(App.getResourceDir() + "Mod/TechDraw/Templates/**/*A4*.svg",
                                  recursive=True)[0]
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "Front")
    page.addView(view)
    view.Source = [box]
    doc.recompute()
    doc.commitTransaction()
    page.ViewObject.doubleClicked()
    settle(1)
    if page_versioned:
        PREFS.SetInt(VERSIONS, 1)
        doc.openTransaction("Longer")
        box.Length = 12
        doc.recompute()
        doc.commitTransaction()
        settle(1)
        PREFS.SetInt(VERSIONS, 0)
    return doc


def recovered(what, page_versioned):
    doc = document(page_versioned)
    settle(1.5)
    want = [["3D", "page"]]
    before = tabs()
    note("INFO %s: %d versions" % (what, len(doc.getTransactionVersions())))
    if not check(what + ": page and 3D view in one tab first",
                 [p for _t, p in before] == want, before):
        return
    crashed = os.path.join(App.getUserCachePath(),
                           "FreeCAD_Doc_crashed_abc_9999900%d" % page_versioned)
    shutil.copytree(doc.TransientDir, crashed)
    App.closeDocument(doc.Name)
    settle(0.5)
    back = App.recoverDocument(crashed)
    settle(2.5)
    after = tabs()
    check(what + ": recovered as it was", [p for _t, p in after] == want, after)
    App.closeDocument(back.Name)
    settle(0.5)


def page_alone():
    PLACES.SetString("DocViewTarget", "Tab")
    doc = document(False)
    before = tabs()
    check("the page in a tab of its own first",
          sorted(p for _t, p in before) == [["3D"], ["page"]], before)
    path = os.path.join(OUT, "alone.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    settle(0.5)
    back = App.openDocument(path)
    settle(2.5)
    after = tabs()
    named = [t for t, p in after if p == ["page"]]
    check("saved and opened: two tabs, and the page's says Page",
          len(after) == 2 and named == ["Page"], after)
    App.closeDocument(back.Name)


def run():
    try:
        recovered("a page made after the last version", False)
        recovered("a page in the last version", True)
        page_alone()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    PREFS.RemInt(VERSIONS)
    PLACES.RemString("DocViewTarget")
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
