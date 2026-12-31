# SPDX-License-Identifier: LGPL-2.1-or-later
"""The report of a CAM job has its pictures, and making it changes nothing seen (1512).

Each picture was to be taken in a view of its own, made by a function that is not there:
the report came out without one, and said so only in the Report view.

Claims, for a report of a job with a box, its stock and a tool:
  - the job's model, its stock and the tool have a picture in the page, and each shows
    something;
  - what was shown in the document is shown again, and what was hidden is hidden;
  - the view, its camera and the selection are as before, and no other view is left;
  - there is no undo step more, and a saved document is not marked as changed;
  - made with a spreadsheet or a drawing in front it has them too, from the document's 3D view; and
    where there is none the page says that there is no picture;
  - nothing about a failed picture is said;
  - all of it in a Wayland session too, where no picture was taken at all.
The command's own file is read as what the page says it is, UTF-8.
"""

import os
import re
import time
import traceback
from unittest import mock

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
# As a desktop on Wayland sets it, whichever platform the window is on
os.environ["XDG_SESSION_TYPE"] = "wayland"
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def said():
    pump(0.3)
    window = FreeCADGui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")
    return window.toPlainText() if window else ""


def colours(data):
    """How many colours a picture has, on a grid of its points"""
    image = QtGui.QImage()
    if not image.loadFromData(QtCore.QByteArray.fromBase64(data.encode())):
        return 0
    return len({image.pixel(int(x * image.width() / 60), int(y * image.height() / 60))
                for x in range(60) for y in range(60)})


def as_seen(doc):
    view = FreeCADGui.activeDocument().mdiViewsOfType("Gui::View3DInventor")[0]
    camera = view.getCameraNode()
    return {
        "shown": {o.Name: o.Visibility for o in doc.Objects},
        "camera": (camera.getTypeId().getName().getString(),
                   [round(x, 4) for x in camera.position.getValue().getValue()],
                   [round(x, 4) for x in camera.orientation.getValue().getValue()]),
        "in this view": (view.PerViewVisibilities, dict(view.ObjectVisibilities)),
        "undo": (doc.UndoCount, doc.RedoCount),
        "changed since it was saved": FreeCADGui.activeDocument().Modified,
        "active window": type(FreeCADGui.activeDocument().ActiveView).__name__,
        "windows": len(FreeCADGui.getMainWindow().getWindows()),
        "selected": [s.ObjectName for s in FreeCADGui.Selection.getSelectionEx()],
    }


def report_of(job):
    """By the command; the file is named for it, and no browser opened"""
    from Path.Main.Gui import SanityCmd

    path = os.path.join(OUT, "report.html")
    with mock.patch.object(SanityCmd, "QFileDialog") as asked, \
            mock.patch.object(SanityCmd, "webbrowser") as browser:
        asked.getSaveFileName.return_value = (path, "")
        SanityCmd.CommandCAMSanity().Activated()
        browser.open_new_tab.assert_called_once()
    with open(path, encoding="utf-8") as f:
        return f.read()


def pictures(page):
    """name -> data of the page's pictures"""
    return {t[1]: t[0] for t in re.findall(
        r"<img[^>]*?image/png;base64,([A-Za-z0-9+/=]+)[^>]*?alt=['\"]?([^'\" ]+)", page)}


def claims(where, doc, job):
    """A report made now has its pictures and leaves everything as it was"""
    before = as_seen(doc)
    text = said()
    page = report_of(job)
    pump(0.5)
    after = as_seen(doc)
    found = pictures(page)
    named = {"baseimage", "stockImage", "datumImage"}
    check(where + "the model, the job and the stock have a picture", named <= set(found),
          list(found))
    check(where + "a tool has a picture", len(set(found) - named) > 0)
    seen = {n: colours(d) for n, d in found.items()}
    check(where + "each picture shows something", seen and min(seen.values()) > 3, seen)
    check(where + "a label is in the page as it is written", "H\u00f6he \u03a9" in page)
    for what in before:
        check(where + "as before: " + what, after[what] == before[what],
              "" if after[what] == before[what] else (before[what], after[what]))
    new = [x for x in said()[len(text):].splitlines() if "mage" in x or "rror" in x]
    check(where + "nothing about a failed picture is said", not new, new[:3])
    return page


def run():
    try:
        FreeCADGui.activateWorkbench("CAMWorkbench")
        pump(1.0)
        doc = FreeCAD.newDocument("Report")
        box = doc.addObject("Part::Box", "Box")
        doc.addObject("Part::Sphere", "Hidden").Visibility = False
        doc.addObject("Part::Cylinder", "Beside").Placement.Base.x = 40
        doc.recompute()
        from Path.Main.Gui import Job as PathJobGui

        job = PathJobGui.Create([box], openTaskPanel=False)
        box.Label = "H\u00f6he \u03a9"
        doc.recompute()
        view = FreeCADGui.activeDocument().activeView()
        view.setCameraType("Perspective")
        view.viewTop()
        view.fitAll()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(job)
        pump(1.0)
        doc.saveAs(os.path.join(OUT, "report.FCStd"))
        pump(1.0)
        page = claims("", doc, job)
        nothing = "No picture"
        check("the page does not say that one is missing", nothing not in page)

        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        drawing = doc.addObject("TechDraw::DrawPage", "Drawing")
        drawing.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        doc.recompute()
        solid = "Gui::View3DInventor"
        for what, obj in (("a spreadsheet", sheet), ("a drawing page", drawing)):
            obj.ViewObject.doubleClicked()
            pump(1.0)
            doc.save()
            gui = FreeCADGui.activeDocument()
            check("setup: %s is in front" % what,
                  gui.ActiveView not in gui.mdiViewsOfType(solid), gui.ActiveView)
            claims("with %s in front: " % what, doc, job)

        for view in FreeCADGui.activeDocument().mdiViewsOfType(solid):
            view.close()
        pump(1.0)
        page = report_of(job)
        check("without a 3D view: the page says that there is no picture",
              page.count(nothing) == 4 and not pictures(page), page.count(nothing))
        FreeCAD.closeDocument(doc.Name)
    except Exception:
        check("the test ran", False, traceback.format_exc()[-900:])
    note("DONE")
    QtCore.QTimer.singleShot(0, QtWidgets.QApplication.instance().quit)


QtCore.QTimer.singleShot(1500, run)
