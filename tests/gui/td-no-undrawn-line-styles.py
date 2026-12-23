# SPDX-License-Identifier: LGPL-2.1-or-later
"""A line style that draws nothing is offered in no list of styles (register 869).

The ASME standard's line 11, "Other plane", is "noline" in its file: the line that
has it is not drawn, and every list of styles showed it with an empty sample. Now a
style whose pen draws nothing is left out -- told by its pattern, so one of a user's
own standard too. The lists keep its place: their rows are the lines' numbers, which
the preferences store. Claims, under ASME:
  - it is not in a line's Style menu, whose other entries keep their numbers;
  - in the lists of Change Appearance of Lines, Select Line Attributes, the centre
    line panel and the preferences, its row is hidden and cannot be chosen, nor
    stepped to with the arrow keys, and there are as many rows as lines;
  - what has it keeps it: a line's row names it, its list shows it, and OK leaves it;
    so does the centre line panel, and the preferences;
  - under ISO, which has no such line, nothing is left out.
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
TD = "User parameter:BaseApp/Preferences/Mod/TechDraw/"
STANDARD = FreeCAD.ParamGet(TD + "Standards")
DECOR = FreeCAD.ParamGet(TD + "Decorations")
NAME, NUMBER, COUNT = "Other plane", 11, 17


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def widget(kind, name):
    return next((w for w in mw().findChildren(kind, name) if w.isVisible()), None)


def ok():
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(QtWidgets.QDialogButtonBox.Ok):
            box.button(QtWidgets.QDialogButtonBox.Ok).click()
            settle(1)
            return True
    return False


def offered(what, box, out=(NUMBER,)):
    """a drop-down of styles: which rows it leaves out, and its arrow keys past them"""
    if not check("%s: its list of styles" % what, box is not None):
        return
    rows = list(range(box.count()))
    hidden = [i + 1 for i in rows if box.view().isRowHidden(i)]
    off = [i + 1 for i in rows
           if not box.model().index(i, box.modelColumn()).flags() & Qt.ItemIsEnabled]
    check("%s: left out, and none beside it" % what, hidden == list(out) and off == list(out),
          (hidden, off))
    if out:
        check("... the rows are the lines' numbers still", box.count() == COUNT
              and box.itemText(NUMBER - 1) == NAME, (box.count(), box.itemText(NUMBER - 1)))
        had = box.currentIndex()
        quiet = QtCore.QSignalBlocker(box)
        box.setCurrentIndex(NUMBER - 2)
        QtTest.QTest.keyClick(box, Qt.Key_Down)
        settle(0.1)
        check("... an arrow key steps over it", box.currentIndex() == NUMBER,
              box.currentIndex())
        box.setCurrentIndex(had)
        del quiet


def numbers(view, prop, record):
    """the line numbers the records of a property hold, as stored"""
    body = bytes(view.dumpPropertyContent(prop, Compression=0)).decode("utf-8", "replace")
    return [int(n) for b in re.findall(r"<%s\b(.*?)</%s>" % (record, record), body, re.S)
            for n in re.findall(r'<LineNumber value="(\d+)"', b)]


def is_centre(view, i):
    try:
        return view.getCenterLineBySelection("Edge%d" % i) is not None
    except ValueError:
        return False


def menu_numbers(mdi, x, y):
    mdi.showMenuAt(x, y)
    settle(0.4)
    menu = QtWidgets.QApplication.activePopupWidget()
    # read as it is fetched: PySide 6.11.1 on macOS deletes a submenu's
    # wrapper at the next menu() call
    got = []
    for a in menu.actions() if menu else []:
        below = a.menu()
        if below and below.objectName() == "LineStyle":
            got = [(b.data(), b.text().split("\t")[0]) for b in below.actions()]
            break
    if menu:
        menu.close()
    settle(0.2)
    return got


def style_cell(row):
    """Change Appearance of Lines' list, the editor of a row's Style opened"""
    tree = widget(QtWidgets.QTreeWidget, "tw_Lines")
    item = tree.topLevelItem(row)
    tree.scrollToItem(item)
    settle(0.1)
    r = tree.visualItemRect(item)
    at = QtCore.QPoint(tree.header().sectionViewportPosition(2) + tree.columnWidth(2) // 2,
                       r.center().y())
    QtTest.QTest.mouseClick(tree.viewport(), Qt.LeftButton, Qt.NoModifier, at)
    settle(0.5)
    box = next((w for w in tree.viewport().findChildren(QtWidgets.QComboBox)
                if w.isVisible()), None)
    if box:
        box.hidePopup()
        settle(0.1)
    return tree, item, box


def lines_panel(doc, view, sub):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, sub)
    FreeCADGui.runCommand("TechDraw_DecorateLine")
    settle(1)


def prefs(out):
    page = None
    try:
        page = FreeCADGui.UiLoader().createWidget("TechDrawGui::DlgPrefsTechDrawAnnotationImp")
    except Exception:
        pass
    if not check("the preferences page is made", page is not None):
        return
    try:
        DECOR.SetInt("LineStyleCenter", NUMBER - 1)
        QtCore.QMetaObject.invokeMethod(page, "loadSettings")
        settle(0.3)
        for name in ("pcbSectionStyle", "pcbCenterStyle", "pcbHighlightStyle", "pcbHiddenStyle"):
            offered("preferences, " + name, page.findChild(QtWidgets.QComboBox, name), out)
        if out:
            box = page.findChild(QtWidgets.QComboBox, "pcbCenterStyle")
            check("a preference that has it: shown", box.currentText() == NAME, box.currentText())
            QtCore.QMetaObject.invokeMethod(page, "saveSettings")
            settle(0.2)
            check("... and kept", DECOR.GetInt("LineStyleCenter", -5) == NUMBER - 1,
                  DECOR.GetInt("LineStyleCenter", -5))
    finally:
        DECOR.RemInt("LineStyleCenter")
        page.deleteLater()


def body():
    STANDARD.SetInt("LineStandard", 1)  # ANSI, ASME, ISO
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    import TechDrawGui  # noqa: F401  the preferences page's class
    doc = FreeCAD.newDocument("Styles")
    src = doc.addObject("Part::Feature", "Shape")
    src.Shape = Part.makeBox(60, 40, 20)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [src]
    view.Direction = (0, 0, 1)
    view.X, view.Y = 100, 120
    doc.recompute()
    page.ViewObject.show()
    settle(3)
    mdi = FreeCADGui.ActiveDocument.mdiViewsOfType("TechDrawGui::MDIViewPage")[0]
    top = next(i for i in range(4) if view.getEdgeByIndex(i).BoundBox.YMin > 1)
    rest = [i for i in range(1, COUNT + 1) if i != NUMBER]

    got = menu_numbers(mdi, 110, 140)
    check("a line's Style menu: left out, the others with their numbers",
          [n for n, _t in got] == rest and NAME not in [t for _n, t in got], got)

    # Change Appearance of Lines, and a line that has the style
    lines_panel(doc, view, "Edge%d" % top)
    _tree, _item, box = style_cell(top)
    offered("Change Appearance of Lines", box)
    if box is not None:
        box.setCurrentIndex(NUMBER - 1)
        box.activated.emit(NUMBER - 1)
        settle(0.4)
    ok()
    check("a line is given it", numbers(view, "GeomFormats", "GeomFormat") == [NUMBER],
          numbers(view, "GeomFormats", "GeomFormat"))
    lines_panel(doc, view, "Edge%d" % top)
    _tree, item, box = style_cell(top)
    said = item.text(2) or item.toolTip(2)
    check("its row in the panel names it", NAME in said, said)
    check("... its list shows it", box is not None and box.currentText() == NAME,
          box and box.currentText())
    ok()
    check("... OK leaves it", numbers(view, "GeomFormats", "GeomFormat") == [NUMBER],
          numbers(view, "GeomFormats", "GeomFormat"))

    # a centre line that has it
    tag = view.makeCenterLine(["Face0"], 0)
    doc.recompute()
    settle(1)
    line = next((i for i in range(len(view.getEdgeNames())) if is_centre(view, i)), None)
    if check("a centre line", line is not None, tag):
        lines_panel(doc, view, "Edge%d" % line)
        _tree, _item, box = style_cell(line)
        box.setCurrentIndex(NUMBER - 1)
        box.activated.emit(NUMBER - 1)
        settle(0.4)
        ok()
        check("... is given it", numbers(view, "CenterLines", "CenterLine") == [NUMBER],
              numbers(view, "CenterLines", "CenterLine"))
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, view.Name, "Edge%d" % line)
        FreeCADGui.runCommand("TechDraw_FaceCenterLine")
        settle(1)
        box = widget(QtWidgets.QComboBox, "cboxStyle")
        check("the centre line panel shows it", box is not None and box.currentText() == NAME,
              box and box.currentText())
        offered("the centre line panel", box)
        ok()
        check("... OK leaves it", numbers(view, "CenterLines", "CenterLine") == [NUMBER],
              numbers(view, "CenterLines", "CenterLine"))

    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_ExtensionSelectLineAttributes")
    settle(1)
    offered("Select Line Attributes", widget(QtWidgets.QComboBox, "cbLineStyle"))
    FreeCADGui.Control.closeDialog()
    settle(0.5)

    prefs((NUMBER,))
    STANDARD.SetInt("LineStandard", 2)
    settle(0.3)
    got = menu_numbers(mdi, 70, 120)
    check("under ISO nothing is left out of the menu",
          len(got) > 5 and [n for n, _t in got] == list(range(1, len(got) + 1)), len(got))
    prefs(())


def run():
    try:
        body()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        FreeCADGui.Control.closeDialog()
        STANDARD.RemInt("LineStandard")
        settle(0.3)
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
