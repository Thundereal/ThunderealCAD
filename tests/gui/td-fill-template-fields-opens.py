"""Update template fields opens its dialog and fills the title block (486, 487, 488).

TechDraw > Page > Update template fields raised a TypeError before its dialog
showed: the dialog ticked each row with setChecked(Qt.Checked), and PySide6
6.11 no longer takes a CheckState where setChecked wants a bool. Nothing
appeared; the Report view had the traceback.

Claims, by the user's steps (a part; a page on the default template,
A4_LandscapeTD.svg, page scale 1:2; Insert View; the document's Created by and
Comment set; then the command):
  - the dialog opens, titled for the page ("Fill Template Fields in Page");
  - it has a row for each template field the file maps (Designed_by_Name,
    FC-SC, FC-Title, Subtitle, FC-Date), each row's Update box ticked, and
    Update All ticked, as the file means them to start;
  - the new texts offered: the document's Created by, the view's scale as
    "1 : 2", the document's label, the document's comment for Subtitle (487:
    the data file's "subtitle" had a space before its quote, and csv read it
    as a name with quotes in it, so Subtitle had no row);
  - OK writes the ticked rows into the template's fields; and a row unticked
    first is left as it was.
Then the page's template changed to A4_Landscape_ISO7200TD.svg and the command
pressed again (488: the field names of a press were kept in a list of the
module's, never emptied, and OK wrote each row into the name at the row's
place in it -- the first press's names):
  - the dialog has a row for each field the new template maps (AUTHOR_NAME,
    DRAWING_TITLE, FC-DATE, FC-SC, FreeCAD_DRAWING);
  - OK writes them into those fields, and adds no field the template lacks.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
SEEN = []
UNTICK = []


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
    """the dialog the command opens: read, a row unticked if asked, then OK"""
    # the dialog has no parent window: activeModalWidget() does not name it on
    # the hidden desktop, so the visible modal windows are looked through
    dlg = QtWidgets.QApplication.activeModalWidget()
    if dlg is None:
        dlg = next((w for w in QtWidgets.QApplication.topLevelWidgets()
                    if w.isVisible() and w.isModal() and isinstance(w, QtWidgets.QDialog)), None)
    if dlg is None or any(s["dialog"] is dlg for s in SEEN):
        return
    entry = {"dialog": dlg, "title": dlg.windowTitle(), "rows": {}, "all": None}
    for cb in dlg.findChildren(QtWidgets.QCheckBox):
        if cb.objectName():
            entry["rows"][cb.objectName()] = cb.isChecked()
        else:
            entry["all"] = cb.isChecked()
    lay = dlg.layout()
    entry["texts"] = {}
    for r in range(lay.rowCount() if lay is not None else 0):
        box = lay.itemAtPosition(r, 1)
        edit = lay.itemAtPosition(r, 3)
        if box is not None and edit is not None and \
                isinstance(box.widget(), QtWidgets.QCheckBox) and \
                isinstance(edit.widget(), QtWidgets.QLineEdit):
            entry["texts"][box.widget().objectName()] = edit.widget().text()
    SEEN.append(entry)
    for cb in dlg.findChildren(QtWidgets.QCheckBox):
        if cb.objectName() in UNTICK:
            cb.click()
    bb = dlg.findChild(QtWidgets.QDialogButtonBox)
    if bb is not None and bb.button(QtWidgets.QDialogButtonBox.Ok) is not None:
        bb.button(QtWidgets.QDialogButtonBox.Ok).click()
    elif hasattr(dlg, "reject"):
        dlg.reject()


def press():
    del SEEN[:]
    FreeCADGui.runCommand("TechDraw_FillTemplateFields")
    settle(1.5)
    return SEEN[0] if SEEN else None


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1500, 950)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("Bracket")
        doc.UndoMode = 1
        doc.CreatedBy = "A. Designer"
        doc.Comment = "Bracket, machined"
        box = doc.addObject("Part::Box", "Box")
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                     "A4_LandscapeTD.svg")
        page.Template = tmpl
        page.Scale = 0.5
        doc.recompute()
        page.ViewObject.doubleClicked()
        settle(1.0)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, box.Name)
        FreeCADGui.Selection.addSelection(doc.Name, page.Name)
        FreeCADGui.runCommand("TechDraw_View")
        settle(2.0)
        if FreeCADGui.Control.activeDialog():
            for bb in mw.findChildren(QtWidgets.QDialogButtonBox):
                if bb.isVisible() and bb.button(QtWidgets.QDialogButtonBox.Ok):
                    bb.button(QtWidgets.QDialogButtonBox.Ok).click()
                    settle(1.0)
                    break
        FreeCADGui.Selection.clearSelection()
        views = [v for v in page.Views if v.isDerivedFrom("TechDraw::DrawViewPart")]
        if not check("Insert View put a view on the page", len(views) == 1, page.Views):
            note("DONE")
            return
        settle(0.5)

        expect = ["Designed_by_Name", "FC-Date", "FC-SC", "FC-Title", "Subtitle"]
        before = dict(tmpl.EditableTexts)
        UNTICK[:] = ["FC-Date"]
        got = press()
        if not check("the command opens its dialog", got is not None):
            note("DONE")
            return
        check("the dialog is titled for the page", got["title"] == "Fill Template Fields in Page",
              got["title"])
        check("a row for each field the file maps", sorted(got["rows"]) == expect,
              sorted(got["rows"]))
        check("every row's Update box starts ticked", all(got["rows"].values()), got["rows"])
        check("Update All starts ticked", got["all"] is True, got["all"])
        t = got["texts"]
        check("Designed by offers the document's Created by",
              t.get("Designed_by_Name") == "A. Designer", t.get("Designed_by_Name"))
        check("Scale offers the view's scale", t.get("FC-SC") == "1 : 2", t.get("FC-SC"))
        check("Title offers the document's label", t.get("FC-Title") == doc.Label,
              t.get("FC-Title"))
        check("Subtitle offers the document's comment", t.get("Subtitle") == "Bracket, machined",
              t.get("Subtitle"))
        after = dict(tmpl.EditableTexts)
        written = {k: after[k] for k in after if before.get(k) != after[k]}
        check("OK writes the ticked rows into the template",
              written.get("Designed_by_Name") == "A. Designer"
              and written.get("FC-SC") == "1 : 2" and written.get("FC-Title") == doc.Label,
              written)
        check("the row unticked first is left as it was",
              after.get("FC-Date") == before.get("FC-Date"), after.get("FC-Date"))

        # a second press, the page now on another template
        tmpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                     "A4_Landscape_ISO7200TD.svg")
        doc.recompute()
        settle(1.0)
        before = dict(tmpl.EditableTexts)
        UNTICK[:] = []
        got = press()
        if not check("a second press opens the dialog again", got is not None):
            note("DONE")
            return
        expect = ["AUTHOR_NAME", "DRAWING_TITLE", "FC-DATE", "FC-SC", "FreeCAD_DRAWING"]
        check("its rows are the new template's fields", sorted(got["rows"]) == expect,
              sorted(got["rows"]))
        after = dict(tmpl.EditableTexts)
        written = {k: after[k] for k in after if before.get(k) != after.get(k)}
        check("OK writes them into the new template's own fields",
              after.get("AUTHOR_NAME") == "A. Designer" and after.get("FC-SC") == "1 : 2"
              and after.get("DRAWING_TITLE") == doc.Label
              and after.get("FreeCAD_DRAWING") == "Bracket, machined", written)
        check("and adds no field the template lacks", sorted(after) == sorted(before),
              sorted(set(after) - set(before)))
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            FreeCADGui.Control.closeDialog()
        except Exception:
            pass
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


WATCH = QtCore.QTimer()
WATCH.setInterval(300)
WATCH.timeout.connect(watchdog)
WATCH.start()
QtCore.QTimer.singleShot(2000, run)
