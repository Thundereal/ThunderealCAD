"""The name of a tree row that has a colour of its own reads on that colour (register 904).

The row of the object in edit is yellow in the Classic look, and in an overlay
the tree writes in the overlay sheet's near-white: 1.1 to 1, the name gone
(notes, 2026-12-22, in the pictures of register 899). The row's colour is a
setting of the theme (TreeEditColor, TreeActiveColor), the text the tree's.

A Body, active, and a Pad in it, in edit; the looks Classic, Light and Dark,
the tree docked and overlaid. Claims, for each of the two rows:
  - the row has its colour from the settings;
  - the name in it is 3 to 1 or more against it: of the pixels of the name,
    the last run of ink in the row, the one farthest from the row's colour.
    3, not WCAG's 4.5 for a text: Dark's white on its blue edit row is 4.3
    docked and 3.8 overlaid, Light's on its violet 4.3 overlaid, and those
    looks are left as they were chosen.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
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
FLOOR = 3.0
TREE = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/TreeView")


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
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    import shiboken6
    return w.metaObject().className() if shiboken6.isValid(w) else ""


def in_overlay(w):
    while w is not None:
        if cls(w) == "Gui::OverlayTabWidget":
            return True
        w = w.parentWidget()
    return False


def tree():
    return next((t for t in mw().findChildren(QtWidgets.QTreeWidget)
                 if cls(t) == "Gui::TreeWidget" and t.isVisible()), None)


def overlaid(want):
    for _ in range(2):
        t = tree()
        if t is not None and in_overlay(t) == want:
            return True
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(2)
    t = tree()
    return t is not None and in_overlay(t) == want


def row(obj, label):
    """The obj's row, labelled so: its pixels as the main window shows them"""
    obj.Label = label
    settle(0.8)
    t = tree()
    hits = t.model().match(t.model().index(0, 0), QtCore.Qt.DisplayRole, label, 1,
                           QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive)
    if not hits:
        return None
    t.scrollTo(hits[0])
    r = t.visualRect(hits[0]) & t.viewport().rect()
    top = t.viewport().mapTo(mw(), r.topLeft())
    img = mw().grab(QtCore.QRect(top, r.size())).toImage()
    obj.Label = obj.Name
    return img


def luminance(c):
    parts = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
             for v in (c.redF(), c.greenF(), c.blueF())]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def name_columns(img, ground):
    """The columns the name is in: from the right end of the row's colour to
    the left, the ink up to the first gap of 4 columns, the icons' distance
    -- 4 of Qt's units: the picture has the screen's pixels"""
    wide = 4 * img.devicePixelRatio()
    of = [sum(1 for y in range(img.height()) if img.pixelColor(x, y).rgb() == ground.rgb())
          for x in range(img.width())]
    coloured = [x for x, n in enumerate(of) if n * 2 > img.height()]
    if not coloured:
        return []
    ink, gap = [], 0
    for x in range(coloured[-1], coloured[0], -1):
        if of[x] < img.height():
            ink.append(x)
            gap = 0
        elif ink:
            gap += 1
            if gap >= wide:
                break
    return ink


def reads(where, obj, key, default):
    want = QtGui.QColor("#%06x" % (TREE.GetUnsigned(key, default) >> 8))
    img = row(obj, "88888888")
    if img is None:
        return check("%s: the row is found" % where, False)
    img.save(os.path.join(OUT, where.replace(", ", "-").replace(" ", "_") + ".png"))
    ground = sum(1 for y in range(img.height()) for x in range(img.width())
                 if img.pixelColor(x, y).rgb() == want.rgb())
    if not check("%s: the row has its colour" % where, ground > 200,
                 "%s, %d pixels" % (want.name(), ground)):
        return False
    columns = name_columns(img, want)
    fm = tree().fontMetrics()
    name = len(columns) / img.devicePixelRatio()
    if not check("%s: the name is found in it" % where,
                 abs(name - fm.horizontalAdvance("88888888")) <= 14,
                 "%d wide the ink, %d the name's width"
                 % (name, fm.horizontalAdvance("88888888"))):
        return False
    ink = [img.pixelColor(x, y) for x in columns for y in range(1, img.height() - 1)]
    best = max(ink, key=lambda c: contrast(c, want))
    ratio = contrast(best, want)
    return check("%s: its text reads" % where, ratio >= FLOOR,
                 "%.2f to 1, %s on %s" % (ratio, best.name(), want.name()))


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(1.5)
        doc = FreeCAD.newDocument("Rows")
        body = doc.addObject("PartDesign::Body", "Body")
        sk = body.newObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.Circle(FreeCAD.Vector(), FreeCAD.Vector(0, 0, 1), 5))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sk
        doc.recompute()
        gui = FreeCADGui.getDocument(doc.Name)
        for theme in ("Classic", "Light", "Dark"):
            check("%s: the look is applied" % theme, FreeCADGui.applyTheme(theme))
            settle(2)
            for over in (False, True):
                name = "%s, %s" % (theme, "overlaid" if over else "docked")
                if not check("%s: the tree is so" % name, overlaid(over)):
                    continue
                FreeCADGui.Selection.clearSelection()
                tree().expandAll()
                # made active again: the row's colour is taken then
                gui.activeView().setActiveObject("pdbody", None)
                gui.activeView().setActiveObject("pdbody", body)
                settle(0.5)
                reads("%s, the active body" % name, body, "TreeActiveColor", 0xe6e6ffff)
                gui.setEdit(pad)
                settle(1.5)
                FreeCADGui.Selection.clearSelection()
                reads("%s, the object in edit" % name, pad, "TreeEditColor", 0x929200ff)
                gui.resetEdit()
                settle(1)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
