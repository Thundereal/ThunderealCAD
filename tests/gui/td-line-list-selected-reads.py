# SPDX-License-Identifier: LGPL-2.1-or-later
"""A selected line of Change Appearance of Lines reads in every look: its style
sample, and a hidden line's name (register 863).

Found on the manual's pictures. The list draws a line's style sample itself, and
the name of a hidden line with the grey tag after it, and drew both of a selected
row in the palette's text colour for a selection. That colour is meant for a
selection painted in the highlight colour: Windows 11's own style, the classic
look's there, tints the row a little instead and leaves its text dark. White on
nearly white, the sample and the name of the line being worked on could not be
seen.

GT_THEME picks the look (FreeCADGui.applyTheme): Classic, Light or Dark. The front
view of a box with a hole, its hidden edges drawn; one visible and one hidden line
picked, the panel opened, the two rows selected. Claims, the list in the focus and
out of it:
  - the style sample of each selected row, and of one that is not selected,
    contrasts CONTRAST to 1 or more with the row's ground, both read off the list
    as it draws;
  - so does the selected hidden line's name.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
THEME = os.environ.get("GT_THEME", "Light")
# text and lines against their ground (WCAG's ratio): 4.5 is asked of text, 3 of a
# picture a user has to make out
CONTRAST = 3.0
COL_LINE, COL_STYLE = 1, 2
TAG_ROLE = QtCore.Qt.UserRole + 3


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


def light(c):
    def part(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * part(c.red()) + 0.7152 * part(c.green()) + 0.0722 * part(c.blue())


def contrast(tree, item, column):
    """the most any pixel of a cell stands out from the cell's ground, the colour
    most of it has, read off the list as it draws"""
    r = tree.visualItemRect(item)
    left = tree.header().sectionViewportPosition(column)
    img = tree.viewport().grab().toImage()
    ratio = img.devicePixelRatio()
    count = {}
    for x in range(int((left + 8) * ratio), int((left + tree.columnWidth(column) - 8) * ratio)):
        for y in range(int((r.top() + 4) * ratio), int((r.bottom() - 4) * ratio)):
            c = img.pixelColor(x, y)
            count[c.rgb()] = count.get(c.rgb(), 0) + 1
    ground = light(QtGui.QColor(max(count, key=count.get)))
    best = 1.0
    for rgb in count:
        a, b = sorted((ground, light(QtGui.QColor(rgb))))
        best = max(best, (b + 0.05) / (a + 0.05))
    return round(best, 2)


def body():
    FreeCADGui.applyTheme(THEME)
    settle(2)
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    doc = FreeCAD.newDocument("Reads")
    src = doc.addObject("Part::Feature", "Shape")
    src.Shape = Part.makeBox(60, 40, 30).cut(
        Part.makeCylinder(8, 60, FreeCAD.Vector(30, 20, -5)))
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [src]
    view.Direction = (0.0, -1.0, 0.0)
    view.HardHidden = True
    doc.recompute()
    page.ViewObject.show()
    settle(3)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name)
    FreeCADGui.runCommand("TechDraw_DecorateLine")
    settle(1.5)
    tree = next((t for t in mw().findChildren(QtWidgets.QTreeWidget, "tw_Lines")
                 if t.isVisible()), None)
    if not check("the list of lines is open", tree is not None):
        return
    rows = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    hidden = [r for r in rows if r.data(COL_LINE, TAG_ROLE)]
    plain = [r for r in rows if not r.data(COL_LINE, TAG_ROLE)]
    if not check("it has visible lines and a hidden one", len(plain) > 1 and hidden,
                 (len(plain), len(hidden))):
        return
    tree.scrollToItem(hidden[0])
    tree.clearSelection()
    for r in (plain[0], hidden[0]):
        r.setSelected(True)
    other = next(b for b in mw().findChildren(QtWidgets.QPushButton) if b.isVisible())
    for where, w in (("in the focus", tree), ("out of it", other)):
        w.setFocus()
        settle(0.5)
        tree.viewport().grab().save(os.path.join(OUT, "list-%s.png" % where.split()[0]))
        for name, item, column in (
                ("a selected line's style sample", plain[0], COL_STYLE),
                ("a selected hidden line's style sample", hidden[0], COL_STYLE),
                ("a selected hidden line's name", hidden[0], COL_LINE),
                ("a line's style sample, not selected", plain[1], COL_STYLE)):
            tree.scrollToItem(item)
            settle(0.2)
            got = contrast(tree, item, column)
            check("%s, the list %s: %s stands out" % (THEME, where, name), got >= CONTRAST, got)


def run():
    try:
        body()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        FreeCADGui.Control.closeDialog()
        settle(0.5)
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
