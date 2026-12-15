"""Every TechDraw task panel fits the task view's usual width.

The user, on stage 12f: "dimension task panel's minimum width is too wide
... I think it is mostly because of the two format specifier label is too
long. audit other techdraw task panel for minimum width. see if you can get
it to about the current task panel width, I think it is arong 300?"

Each TechDraw task panel's form (src/Mod/TechDraw/Gui/Task*.ui, loaded as
the panels load it) is measured by its minimum size hint, the width the
task view cannot go under while it is shown. The measure to keep under is
the larger of 300 px and the width of PartDesign's Pad panel, the panel the
task view is usually sized by, measured the same way in the same font.

The forms were wide mostly by Gui::QuantitySpinBox, whose minimum width is
the text of its largest value (about 180 px), beside a long label; and by
long labels ("OverTolerance Format Specifier:"), a long button text, and
the symbol buttons of Customize Format, each as wide as a word button.
"""
import glob
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FORMS = os.path.join(REPO, "src", "Mod", "TechDraw", "Gui")
PAD = os.path.join(REPO, "src", "Mod", "PartDesign", "Gui", "TaskPadPocketParameters.ui")
LEAST = 300


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def width(path):
    form = FreeCADGui.PySideUic.loadUi(path)
    try:
        return form.minimumSizeHint().width()
    finally:
        form.deleteLater()


def widest_parts(path, count=3):
    """what holds a form wide: its widest children, by their own minimum"""
    form = FreeCADGui.PySideUic.loadUi(path)
    try:
        parts = []
        for child in form.findChildren(QtWidgets.QWidget):
            if isinstance(child, QtWidgets.QGroupBox):
                continue
            least = child.minimumSize().width() or child.minimumSizeHint().width()
            text = child.text() if hasattr(child, "text") and callable(child.text) else ""
            parts.append((least, child.objectName(), (text or "")[:40]))
        parts.sort(reverse=True)
        return parts[:count]
    finally:
        form.deleteLater()


def run():
    try:
        forms = sorted(glob.glob(os.path.join(FORMS, "Task*.ui")))
        if not check("the TechDraw task forms are found", len(forms) > 20, (FORMS, len(forms))):
            return
        pad = width(PAD)
        limit = max(LEAST, pad)
        note("INFO the Pad panel is %d px wide at the least; the measure is %d px, font %s"
             % (pad, limit, QtWidgets.QApplication.font().toString()))
        for path in forms:
            name = os.path.basename(path)
            w = width(path)
            detail = "%d px" % w
            if w > limit:
                detail += ", held by %s" % (widest_parts(path),)
            check("%s fits %d px" % (name, limit), w <= limit, detail)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
