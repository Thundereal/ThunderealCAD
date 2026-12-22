# SPDX-License-Identifier: LGPL-2.1-or-later
"""No field of a PartDesign panel is squeezed below what it needs; the panel scrolls (936).

In a Linear pattern's panel the groups "Direction 1" and "Direction 2" were empty strips on a
1920 x 1080 screen, no direction, length or occurrences to be seen, and no scroll bar: the form
in the splitter had a fixed least height, 150 px, in the place of what its layout needs, so the
panel took itself for low enough.

Every PartDesign panel in windows 1920 x 1052 -- what a 1080 screen leaves -- with and without
a panel along the bottom, and 1280 x 700, docked; and overlaid. For each, claims:
  - every widget shown in the panel is at least as high as its own least height, and stands whole
    in every widget it is in, so that the scroll bar reaches it;
  - the scroll bar covers what the panel is higher than its view.
For the Linear pattern with five features in its list, and for the MultiTransform with a sub-panel
open and closed again:
  - the same, the list still showing four rows; its panel's box folded and unfolded; the splitter's
    handle dragged to close the form and to open it.
Pictures low-<panel>-<phase>.png go to notes.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or scripts/gui-test.sh (xvfb).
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
V = FreeCAD.Vector
counts = {"pass": 0, "fail": 0}
FIELDS = (QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox, QtWidgets.QLineEdit,
          QtWidgets.QAbstractButton, QtWidgets.QLabel, QtWidgets.QGroupBox,
          QtWidgets.QAbstractItemView)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    cond = bool(cond)
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def combo_dock():
    return next((d for d in mw().findChildren(QtWidgets.QDockWidget)
                 if d.objectName() == "Combo View"), None)


def show_tasks():
    d = combo_dock()
    d.show()
    tabs = d.widget().findChild(QtWidgets.QTabWidget)
    for i in range(tabs.count() if tabs else 0):
        if tabs.tabText(i).replace("&", "") == "Tasks":
            tabs.setCurrentIndex(i)
    settle(0.4)


def task_area():
    for a in combo_dock().findChildren(QtWidgets.QScrollArea):
        w = a.widget()
        if a.isVisible() and w is not None and cls(w) == "Gui::TaskView::TaskPanel":
            return a
    return None


def told(w):
    text = ""
    for name in ("title", "text", "currentText"):
        if hasattr(w, name) and not isinstance(w, QtWidgets.QAbstractSpinBox):
            text = getattr(w, name)()
            break
    return "%s %s%r" % (cls(w), w.objectName(), text[:20])


def squeezed():
    """The panel's widgets lower than they need, or cut by one they stand in"""
    panel = task_area().widget()
    bad = []
    for w in panel.findChildren(QtWidgets.QWidget):
        if not isinstance(w, FIELDS) or not w.isVisibleTo(panel) or w.isWindow():
            continue
        # a box's title: its header sets its height, the same in every window
        if cls(w.parentWidget()).endswith("TaskHeader"):
            continue
        # what is inside a list, a spin box or an editable combo is theirs
        p, inner, cut = w.parentWidget(), False, None
        while p is not None and p is not panel:
            if isinstance(p, (QtWidgets.QAbstractScrollArea, QtWidgets.QAbstractSpinBox,
                              QtWidgets.QComboBox, QtWidgets.QHeaderView)):
                inner = True
                break
            top = w.mapTo(p, QtCore.QPoint(0, 0)).y()
            if cut is None and (top < -1 or top + w.height() > p.height() + 1):
                cut = cls(p)
            p = p.parentWidget()
        if inner:
            continue
        need = w.minimumHeight() or w.minimumSizeHint().height()
        need = min(max(need, 0), w.maximumHeight())
        if w.height() < need - 1:
            bad.append("%s %d<%d" % (told(w), w.height(), need))
        elif cut:
            bad.append("%s cut by %s" % (told(w), cut))
    return bad


def whole(tag):
    area = task_area()
    if not check("%s: its panel is shown" % tag, area is not None):
        return
    bad = squeezed()
    check("%s: no field is squeezed" % tag, not bad, (len(bad), bad[:5]))
    more = area.widget().height() - area.viewport().height()
    check("%s: the scroll bar covers the rest" % tag,
          area.verticalScrollBar().maximum() >= more - 1,
          (more, area.verticalScrollBar().maximum()))


def picture(name):
    name = name.replace(" ", "-").replace(",", "")
    combo_dock().grab().save(os.path.join(OUT, "low-%s.png" % name))


def body_of(doc, tag):
    body = doc.addObject("PartDesign::Body", "Body" + tag)
    box = body.newObject("PartDesign::AdditiveBox", "Box" + tag)
    box.Length = box.Width = box.Height = 10
    return body, box


def sketch_of(body, tag, face=None):
    sk = body.newObject("Sketcher::SketchObject", "Sketch" + tag)
    if face:
        sk.Support = face
        sk.MapMode = "FlatFace"
    sk.addGeometry(Part.Circle(V(5, 5, 0), V(0, 0, 1), 2))
    return sk


def make(doc):
    made = {}
    dress = ("Fillet", "Chamfer", "Draft", "Thickness")
    patterns = ("LinearPattern", "PolarPattern", "Mirrored", "Scaled", "PathPattern",
                "MultiTransform")
    profiles = ("Pad", "Pocket", "Revolution", "Groove", "Hole", "AdditiveHelix",
                "AdditiveLoft", "AdditivePipe")
    for kind in dress + patterns + profiles + ("AdditiveCylinder", "Plane"):
        try:
            body, box = body_of(doc, kind)
            if kind in profiles:
                sk = sketch_of(body, kind, (box, ["Face6"]))
            if kind == "LinearPattern":
                # five features to choose from: more than the list's four rows
                for i in range(4):
                    more = body.newObject("PartDesign::AdditiveBox", "More%d" % i)
                    more.Length = more.Width = more.Height = 2 + i
            f = body.newObject("PartDesign::" + kind, kind)
            if kind in dress:
                f.Base = (box, ["Edge1"] if kind in ("Fillet", "Chamfer") else ["Face1"])
            elif kind in patterns:
                f.Originals = [box]
            elif kind in profiles:
                f.Profile = sk
            if kind == "LinearPattern":
                f.Direction = (box, ["Edge1"])
                f.Length = 100
            elif kind == "PolarPattern":
                f.Axis = (box, ["Edge1"])
            elif kind == "Mirrored":
                f.MirrorPlane = (box, ["Face1"])
            elif kind == "PathPattern":
                f.Path = (box, ["Edge1"])
            elif kind in ("Revolution", "Groove", "AdditiveHelix"):
                f.ReferenceAxis = (sk, ["V_Axis"])
            elif kind == "MultiTransform":
                sub = body.newObject("PartDesign::LinearPattern", "Sub")
                sub.Direction = (box, ["Edge1"])
                sub.Length = 100
                sub.Occurrences = 2
                f.Transformations = [sub]
            doc.recompute()
            made[kind] = f
        except Exception as e:
            check("%s: made" % kind, False, e)
    return made


def edit(f):
    show_tasks()
    FreeCADGui.getDocument(f.Document.Name).setEdit(f, 0)
    settle(1.8)


def end(f):
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    FreeCADGui.getDocument(f.Document.Name).resetEdit()
    settle(0.8)


def pattern_list():
    # the features to be patterned: the tree in the splitter
    split = next((s for s in task_area().widget().findChildren(QtWidgets.QSplitter)
                  if s.isVisible()), None)
    return split, next((t for t in split.findChildren(QtWidgets.QTreeWidget)
                        if t.isVisible()), None) if split else None


def rows_shown(tree):
    seen, item = 0, tree.topLevelItem(0)
    while item is not None:
        r = tree.visualItemRect(item)
        if r.isValid() and r.bottom() <= tree.viewport().height() + 1 and r.top() >= -1:
            seen += 1
        item = tree.itemBelow(item)
    return seen


def linear_more(f, phase):
    tag = "LinearPattern, %s" % phase
    edit(f)
    split, tree = pattern_list()
    if check("%s: its list and form are shown" % tag, tree is not None):
        total = tree.topLevelItemCount()
        check("%s: precondition, the list has more than four features" % tag, total > 4, total)
        check("%s: the list shows four rows" % tag, rows_shown(tree) >= 4,
              (rows_shown(tree), total))
        head = next(w for w in task_area().widget().findChildren(QtWidgets.QWidget)
                    if w.isVisible() and cls(w).endswith("TaskHeader"))
        at = head.mapToGlobal(QtCore.QPoint(8, 8))
        for word in ("folded", "unfolded"):
            for kind in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonRelease):
                QtWidgets.QApplication.sendEvent(head, QtGui.QMouseEvent(
                    kind, QtCore.QPointF(8, 8), QtCore.QPointF(at),
                    QtCore.Qt.LeftButton, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier))
            settle(1.5)
            note("INFO %s, %s: splitter shown %s" % (tag, word, split.isVisible()))
        whole("%s, its box folded and unfolded" % tag)
        sizes = split.sizes()
        split.setSizes([0, sum(sizes), 0])
        settle(0.6)
        note("INFO %s: form closed %s" % (tag, split.sizes()))
        split.setSizes(sizes)
        settle(0.6)
        whole("%s, its form closed and opened by the handle" % tag)
    end(f)


def multi_more(f, phase):
    tag = "MultiTransform, %s" % phase
    edit(f)
    names = [w for w in task_area().widget().findChildren(QtWidgets.QListWidget)
             if w.objectName() == "listTransformFeatures" and w.isVisible()]
    if check("%s: its list is shown" % tag, names):
        names[0].setCurrentRow(0)
        names[0].activated.emit(names[0].model().index(0, 0))
        settle(1.5)
        sub = [w for w in task_area().widget().findChildren(QtWidgets.QGroupBox)
               if w.isVisible() and "Direction" in w.title()]
        check("%s: the sub-panel is open" % tag, sub)
        whole("%s, the sub-panel open" % tag)
        picture("MultiTransform-sub-%s" % phase)
        ok = next((w for w in task_area().widget().findChildren(QtWidgets.QPushButton)
                   if w.isVisible() and w.objectName() == "buttonOK"), None)
        if check("%s: the sub-panel has its OK" % tag, ok is not None):
            ok.click()
            settle(1.2)
            whole("%s, the sub-panel closed again" % tag)
    end(f)


def every(made, phase):
    for kind, f in made.items():
        edit(f)
        tag = "%s, %s" % (kind, phase)
        area = task_area()
        if area is not None:
            note("INFO %s: view %d, panel %d, least %d" % (
                tag, area.viewport().height(), area.widget().height(),
                area.widget().minimumSizeHint().height()))
        whole(tag)
        picture("%s-%s" % (kind, phase))
        end(f)
    if "LinearPattern" in made:
        linear_more(made["LinearPattern"], phase)
    if "MultiTransform" in made:
        multi_more(made["MultiTransform"], phase)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCADGui.applyTheme("Classic")
        settle(2)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(1.5)
        doc = FreeCAD.newDocument("Low")
        made = make(doc)
        mw().showNormal()
        report = next(d for d in mw().findChildren(QtWidgets.QDockWidget)
                      if d.objectName() == "Report view")
        for d in mw().findChildren(QtWidgets.QDockWidget):
            if mw().dockWidgetArea(d) == QtCore.Qt.BottomDockWidgetArea:
                d.hide()
        mw().addDockWidget(QtCore.Qt.BottomDockWidgetArea, report)
        for w, h, low in ((1920, 1052, False), (1920, 1052, True), (1280, 700, False)):
            mw().resize(w, h)
            report.setVisible(low)
            settle(1)
            note("INFO window asked %dx%d, is %dx%d, along the bottom %s" % (
                w, h, mw().width(), mw().height(), report.height() if low else "nothing"))
            every(made, "docked %d%s" % (h, ", a panel along the bottom" if low else ""))
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(2)
        every(made, "overlaid 700")
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(1)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
