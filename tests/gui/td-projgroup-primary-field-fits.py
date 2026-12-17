# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Projection Group panel's Primary direction field shows its whole text at the
panel's least width (register 583).

Found on the manual's pictures (opwin): at its least width, 370, the panel's Primary
field clipped '[0.00 -1.00 0.00]' -- the text needs 127 px, the field had 116. The
panel's least width followed its widgets' least sizes, and a line edit's least width
holds a few characters, not its text.

The run starts from the Light theme's look (td-projgroup-primary-field-fits.user.cfg:
its Theme, StyleSheet, QtStyle and ColorScheme, nothing else), whose stylesheet gave the
clip; on the plain profile the field has room to spare. A part and
a page; a new projection group, its panel open, the dock it is in narrowed to the least
it goes. Claims:
  - the field shows a direction, '[x.xx y.yy z.zz]';
  - its text fits in it: the field's width less its frame and margins holds the text;
  - and so would the widest a direction can be written, '[-0.00 -0.00 -0.00]' (a view
    along a diagonal, its three parts below zero).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
WIDEST = "[-0.00 -0.00 -0.00]"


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


def mw():
    return FreeCADGui.getMainWindow()


def panel_button(which):
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(which):
            box.button(which).click()
            settle(1.5)
            return True
    return False


def room(le):
    """the pixels a line edit has for its text: its width less its frame, Qt's
    horizontal margin of 2 a side, its text margins and its contents margins"""
    fw = le.style().pixelMetric(QtWidgets.QStyle.PM_DefaultFrameWidth, None, le)
    tm = le.textMargins()
    cm = le.contentsMargins()
    return le.width() - 2 * fw - 4 - tm.left() - tm.right() - cm.left() - cm.right()


def run():
    try:
        import TechDrawGui  # noqa: F401
        doc = FreeCAD.newDocument("PrimaryField")
        part = doc.addObject("Part::Box", "Block")
        doc.recompute()
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
        page.Template = tmpl
        doc.recompute()
        page.ViewObject.doubleClicked()
        settle(2)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, part.Name)
        FreeCADGui.Selection.addSelection(doc.Name, page.Name)
        FreeCADGui.runCommand("TechDraw_ProjectionGroup", 0)
        settle(2)
        le = next((w for w in mw().findChildren(QtWidgets.QLineEdit, "lePrimary")
                   if w.isVisible()), None)
        if not check("the panel is open, its Primary field shown", le is not None):
            return
        # the dock it is in, narrowed to the least it goes
        dock = le.parentWidget()
        while dock is not None and not isinstance(dock, QtWidgets.QDockWidget):
            dock = dock.parentWidget()
        if dock is not None:
            mw().resizeDocks([dock], [10], QtCore.Qt.Horizontal)
            settle(1.0)
        panel = le.window()
        note("INFO the dock %s, %s px wide; the field %d px"
             % (dock.objectName() if dock else None, dock.width() if dock else None,
                le.width()))
        text = le.text()
        import re
        check("the field shows the group's direction",
              re.match(r"^\[-?\d[.,]\d\d -?\d[.,]\d\d -?\d[.,]\d\d\]$", text) is not None, text)
        fm = le.fontMetrics()
        need = fm.horizontalAdvance(text)
        check("at the panel's least width the field holds its text",
              room(le) >= need, "the text %d px, the field has %d" % (need, room(le)))
        widest = fm.horizontalAdvance(WIDEST)
        check("... and would hold the widest direction, %s" % WIDEST,
              room(le) >= widest, "%d px, the field has %d" % (widest, room(le)))
        del panel
        panel_button(QtWidgets.QDialogButtonBox.Cancel)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
