# SPDX-License-Identifier: LGPL-2.1-or-later
"""A view's printPdf() in Python saves a PDF (register 1510).

It opened the print preview instead, and a script stood still. Claims, for a 3D view, a
drawing page, a spreadsheet and the dependency graph (where Graphviz is there):
  - printPdf(filename) writes a PDF of that name, and no dialog comes;
  - one that is there is replaced;
  - without a name it raises an error that says so, and no dialog comes either;
  - a name that cannot be written is an error;
  - printPreview() still opens the preview.
And File, Export PDF asks for the file and writes it, for each.
Every dialog is answered or closed by the row, whichever one comes.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def dialogs_of(call, path=None):
    """`call` run, the dialogs it opened by their classes; a file dialog is
    answered with `path`, or cancelled, any other one closed"""
    seen = []
    timer = QtCore.QTimer()
    timer.setInterval(200)

    def answer():
        dlg = QtWidgets.QApplication.activeModalWidget()
        if dlg is None:
            return
        file_dialog = isinstance(dlg, QtWidgets.QFileDialog)
        seen.append("QFileDialog" if file_dialog else dlg.metaObject().className())
        if file_dialog and path:
            dlg.findChild(QtWidgets.QLineEdit, "fileNameEdit").setText(path)
            dlg.accept()
        else:
            dlg.reject()

    timer.timeout.connect(answer)
    timer.start()
    try:
        call()
    finally:
        timer.stop()
    return seen


def is_pdf(path):
    if not os.path.isfile(path):
        return False
    with open(path, "rb") as f:
        return f.read(5) == b"%PDF-"


def raised(call, *args):
    try:
        call(*args)
    except Exception as e:
        return "%s: %s" % (type(e).__name__, e)
    return None


def claims(what, view, preview=True):
    path = os.path.join(OUT, what.replace(" ", "-") + ".pdf")
    said = []
    seen = dialogs_of(lambda: said.append(raised(view.printPdf, path)))
    check("%s: given a name, no dialog comes" % what, seen == [] and said == [None], (seen, said))
    check("%s: the file is a PDF" % what, is_pdf(path),
          os.path.getsize(path) if os.path.isfile(path) else "no file")
    with open(path, "w") as f:
        f.write("an older one")
    seen = dialogs_of(lambda: raised(view.printPdf, path))
    check("%s: one that is there is replaced" % what, seen == [] and is_pdf(path), seen)
    del said[:]
    seen = dialogs_of(lambda: said.append(raised(view.printPdf)))
    check("%s: without a name an error says so, and no dialog comes" % what,
          seen == [] and "filename" in str(said[0]), (seen, said))
    del said[:]
    bad = os.path.join(OUT, "no such folder", "a.pdf")
    seen = dialogs_of(lambda: said.append(raised(view.printPdf, bad)))
    check("%s: a name that cannot be written is an error" % what,
          seen == [] and said != [None], (seen, said))
    if preview:
        seen = dialogs_of(view.printPreview)
        check("%s: printPreview() opens the preview" % what, seen == ["QPrintPreviewDialog"],
              seen)
    asked = os.path.join(OUT, what.replace(" ", "-") + "-asked.pdf")
    FreeCADGui.getMainWindow().setActiveWindow(view)
    settle(0.5)
    seen = dialogs_of(lambda: FreeCADGui.runCommand("Std_PrintPdf"), asked)
    check("%s: Export PDF asks for the file, and writes it" % what,
          seen == ["QFileDialog"] and is_pdf(asked), seen)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog").SetBool(
            "DontUseNativeDialog", True)
        doc = FreeCAD.newDocument("PrintPdf")
        box = doc.addObject("Part::Box", "Box")
        page = doc.addObject("TechDraw::DrawPage", "Page")
        template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(
            FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
        page.Template = template
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        doc.recompute()
        gdoc = FreeCADGui.getDocument(doc.Name)
        three = gdoc.mdiViewsOfType("Gui::View3DInventor")[0]
        three.fitAll()
        settle(1.0)
        claims("3D view", three)
        page.ViewObject.show()
        settle(2.0)
        claims("drawing page", gdoc.mdiViewsOfType("TechDrawGui::MDIViewPage")[0])
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "text")
        doc.recompute()
        sheet.ViewObject.doubleClicked()
        settle(1.0)
        claims("spreadsheet", gdoc.mdiViewsOfType("SpreadsheetGui::SheetView")[0])
        main = FreeCADGui.getMainWindow()
        seen = dialogs_of(lambda: (FreeCADGui.runCommand("Std_DependencyGraph"), settle(3.0)))
        # without Graphviz a box says so, and the view opens all the same, empty
        if not seen and [w for w in main.findChildren(QtWidgets.QWidget)
                if w.metaObject().className() == "Gui::GraphvizView"]:
            claims("graph", main.getActiveWindow(), False)
        else:
            note("SKIP the dependency graph did not open: no Graphviz here %s" % seen)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
