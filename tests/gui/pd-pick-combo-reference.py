# SPDX-License-Identifier: LGPL-2.1-or-later
"""A pattern's "Select reference..." shows that it waits, and Esc ends it.

Register 369, group 5: choosing "Select reference..." in a pattern's
reference combo (a Linear's direction, a Path's path) or a Mirrored's plane
combo waits for a pick in the 3D view. Nothing showed it was waiting, and
Esc did not end it: the status bar said Esc does not end the edit, and the
next pick still replaced the reference.

For each kind, claims:
  - chosen, the entry blinks "Selecting" at a steady width;
  - Esc with the focus in the 3D view: the combo back on the reference as it
    stands, not blinking, the panel open, the edit on, no Esc notice; and a
    pick after it is not taken;
  - chosen again, Esc with the focus on the combo in the panel: the same;
  - the combo's list open while it waits: nothing blinks in the list, Esc
    closes the list first and it still waits; the next Esc ends it.
A Path pattern takes edge after edge while it waits, and Esc ends it.
A MultiTransform's sub-panel (one row: it shares the classes): Esc ends it.

The Revolution's and Helix's axis and the Pad's direction combos: their
"Select reference..." waits with a widget of their own blinking, and Esc
ended it but left the combo on "Select reference...". Esc in the 3D view or
the panel now puts the combo back on the reference as it stands, not
waiting, no Esc notice, and a pick after it is not taken. The Revolution's
entry chose nothing (its panel opens waiting for the axis, which hid it):
chosen, it now waits as the Axis button does.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector

state = {"done": False, "n": 0}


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
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def view_param():
    return FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")


def action_label():
    return next((w for w in mw().statusBar().findChildren(QtWidgets.QLabel)
                 if w.objectName() in ("actionLabel", "SB_ActionLabel")), None)


def reset_notice():
    """no notice shown, none counted: main's in-view notice shows once per
    edit and three times in all; 338's status text each time"""
    view_param().SetInt("EscapeEndsEditNoticeShown", 0)
    for w in mw().findChildren(QtWidgets.QFrame, "EscapeEndsEditNotice"):
        w.close()
    label = action_label()
    if label is not None:
        label.setText("")
    settle(0.2)


def notice():
    frames = [w for w in mw().findChildren(QtWidgets.QFrame, "EscapeEndsEditNotice")
              if w.isVisible()]
    label = action_label()
    said = label.text() if label is not None else ""
    found = []
    if frames:
        found.append("in-view notice")
    if "Esc" in said and "edit" in said:
        found.append("status %r" % said[:50])
    return found


def texts(widget, seconds=1.2):
    seen = []
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        t = widget.text()
        if not seen or seen[-1] != t:
            seen.append(t)
        time.sleep(0.05)
    return seen


def gl(gdoc):
    return gdoc.mdiViewsOfType("Gui::View3DInventor")[0].graphicsView().viewport()


def esc_view(gdoc):
    w = gl(gdoc)
    w.setFocus()
    settle(0.2)
    for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                 QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            w, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    settle(0.8)


def esc_panel(widget):
    widget.setFocus()
    settle(0.2)
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key_Escape)
    settle(0.8)


def rect(body, name, x0, y0, x1, y1, z):
    sketch = body.newObject("Sketcher::SketchObject", name)
    sketch.MapMode = "Deactivated"
    sketch.Placement = FreeCAD.Placement(V(0, 0, z), FreeCAD.Rotation())
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        sketch.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    return sketch


def fresh(name):
    state["n"] += 1
    doc = FreeCAD.newDocument("%s%d" % (name, state["n"]))
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    doc.recompute()
    return doc, body, box


def button(pred):
    found = [b for b in mw().findChildren(QtWidgets.QAbstractButton)
             if b.isVisible() and pred(b)]
    return found[0] if found else None


def open_edit(doc, feature):
    gdoc = FreeCADGui.getDocument(doc.Name)
    FreeCADGui.Selection.clearSelection()
    gdoc.setEdit(feature.Name)
    settle(3)
    return gdoc


def close(doc):
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    FreeCADGui.getDocument(doc.Name).resetEdit()
    settle(1)
    FreeCAD.closeDocument(doc.Name)
    settle(1)


SELECT = "Select reference..."


def ref_of(prop):
    v = prop()
    return (v[0].Name, list(v[1])) if v else None


def reference_combo():
    for c in mw().findChildren(QtWidgets.QComboBox):
        if c.isVisible() and c.findText(SELECT) >= 0:
            return c
    return None


def arm(kind, combo):
    idx = combo.findText(SELECT)
    combo.setCurrentIndex(idx)
    combo.activated.emit(idx)
    settle(0.3)
    seen = texts_of(combo)
    ok = check("%s: chosen, the entry blinks 'Selecting'" % kind,
               "Selecting" in seen and SELECT in seen, seen)
    if ok:
        w = widths(combo)
        check("%s: its width steady while it blinks" % kind, len(w) == 1, w)
    return idx


def texts_of(combo, seconds=1.2):
    seen = []
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        t = combo.currentText()
        if not seen or seen[-1] != t:
            seen.append(t)
        time.sleep(0.05)
    return seen


def widths(widget, seconds=1.2):
    seen = set()
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        seen.add(widget.width())
        time.sleep(0.05)
    return sorted(seen)


def ended(kind, where, combo, gdoc, prop, before, box, edge):
    seen = texts_of(combo)
    check("%s: Esc in the %s puts the combo back on the reference, not blinking"
          % (kind, where), len(seen) == 1 and seen[0] != SELECT and seen[0] != "Selecting",
          seen)
    check("%s: Esc in the %s leaves the reference, the panel open, the edit on"
          % (kind, where),
          ref_of(prop) == before and FreeCADGui.Control.activeDialog()
          and gdoc.getInEdit() is not None,
          (before, ref_of(prop), gdoc.getInEdit()))
    check("%s: Esc in the %s, no Esc notice" % (kind, where), not notice(), notice())
    FreeCADGui.Selection.addSelection(box, edge)
    settle(1.0)
    check("%s: after Esc in the %s, a pick is not taken" % (kind, where),
          ref_of(prop) == before, (before, ref_of(prop)))
    FreeCADGui.Selection.clearSelection()
    settle(0.3)


def esc_rows(kind, doc, gdoc, prop, box, edge):
    combo = reference_combo()
    if not check("%s: its reference combo shown" % kind, combo is not None):
        return
    before = ref_of(prop)
    for where in ("3D view", "panel"):
        reset_notice()
        arm("%s, %s" % (kind, where), combo)
        if where == "3D view":
            esc_view(gdoc)
        else:
            esc_panel(combo)
        ended(kind, where, combo, gdoc, prop, before, box, edge)

    # the list open: Qt's Esc closes it first
    reset_notice()
    idx = arm("%s, list" % kind, combo)
    combo.showPopup()
    # the entry is put back at the blink's next turn, half a second at most
    settle(0.9)
    view = combo.view()
    items = []
    end = time.time() + 1.2
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        t = combo.itemText(idx)
        if not items or items[-1] != t:
            items.append(t)
        time.sleep(0.05)
    check("%s: the list open, nothing blinks in it" % kind,
          view.isVisible() and items == [SELECT], (view.isVisible(), items))
    QtTest.QTest.keyClick(view, QtCore.Qt.Key_Escape)
    settle(0.5)
    seen = texts_of(combo)
    check("%s: Esc closes the list first, and it still waits" % kind,
          not view.isVisible() and "Selecting" in seen and not notice(),
          (view.isVisible(), seen, notice()))
    esc_panel(combo)
    ended(kind, "panel after the list", combo, gdoc, prop, before, box, edge)


def linear():
    doc, body, box = fresh("Linear")
    lp = body.newObject("PartDesign::LinearPattern", "Linear")
    lp.Originals = [box]
    lp.Direction = (box, ["Edge1"])
    lp.Length = 100
    lp.Occurrences = 2
    doc.recompute()
    gdoc = open_edit(doc, lp)
    esc_rows("Linear direction", doc, gdoc, lambda: lp.Direction, box, "Edge4")
    close(doc)


def mirrored():
    doc, body, box = fresh("Mirror")
    m = body.newObject("PartDesign::Mirrored", "Mirror")
    m.Originals = [box]
    m.MirrorPlane = (body.Origin.OriginFeatures[3], [""])
    doc.recompute()
    gdoc = open_edit(doc, m)
    esc_rows("Mirrored plane", doc, gdoc, lambda: m.MirrorPlane, box, "Face1")
    close(doc)


def path():
    doc, body, box = fresh("Path")
    pp = body.newObject("PartDesign::PathPattern", "PathPattern")
    pp.Originals = [box]
    pp.Path = (box, ["Edge1"])
    doc.recompute()
    gdoc = open_edit(doc, pp)
    combo = reference_combo()
    if not check("Path: its path combo shown", combo is not None):
        close(doc)
        return
    reset_notice()
    arm("Path", combo)
    FreeCADGui.Selection.addSelection(box, "Edge2")
    settle(1.0)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(box, "Edge3")
    settle(1.0)
    FreeCADGui.Selection.clearSelection()
    got = ref_of(lambda: pp.Path)
    seen = texts_of(combo)
    check("Path: edge after edge taken while it waits, and it still blinks",
          got is not None and "Edge2" in got[1] and "Edge3" in got[1] and "Selecting" in seen,
          (got, seen))
    esc_view(gdoc)
    seen = texts_of(combo)
    check("Path: Esc ends it, not blinking, no notice",
          "Selecting" not in seen and not notice(), (seen, notice()))
    FreeCADGui.Selection.addSelection(box, "Edge4")
    settle(1.0)
    check("Path: after Esc a pick is not taken", ref_of(lambda: pp.Path) == got,
          (got, ref_of(lambda: pp.Path)))
    FreeCADGui.Selection.clearSelection()
    close(doc)


def multi():
    doc, body, box = fresh("Multi")
    mt = body.newObject("PartDesign::MultiTransform", "Multi")
    mt.Originals = [box]
    lp = body.newObject("PartDesign::LinearPattern", "Sub")
    lp.Direction = (box, ["Edge1"])
    lp.Length = 100
    lp.Occurrences = 2
    mt.Transformations = [lp]
    doc.recompute()
    gdoc = open_edit(doc, mt)
    lists = [w for w in mw().findChildren(QtWidgets.QListWidget, "listTransformFeatures")
             if w.isVisible()]
    if not check("MultiTransform: its list shown", bool(lists)):
        close(doc)
        return
    lw = lists[0]
    lw.setCurrentRow(0)
    lw.activated.emit(lw.model().index(0, 0))
    settle(1.5)
    combo = reference_combo()
    if not check("MultiTransform: the sub-panel's reference combo shown", combo is not None):
        close(doc)
        return
    before = ref_of(lambda: lp.Direction)
    reset_notice()
    arm("MultiTransform sub-panel", combo)
    esc_view(gdoc)
    seen = texts_of(combo)
    check("MultiTransform sub-panel: Esc ends it, the combo back, no notice",
          len(seen) == 1 and seen[0] not in (SELECT, "Selecting") and not notice(),
          (seen, notice()))
    FreeCADGui.Selection.addSelection(box, "Edge4")
    settle(1.0)
    check("MultiTransform sub-panel: after Esc a pick is not taken",
          ref_of(lambda: lp.Direction) == before, (before, ref_of(lambda: lp.Direction)))
    FreeCADGui.Selection.clearSelection()
    close(doc)


def own_blink(seconds=1.2):
    """whether a widget of the panel says "Selecting" meanwhile"""
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        for w in mw().findChildren(QtWidgets.QWidget):
            if w.isVisible() and isinstance(w, (QtWidgets.QAbstractButton, QtWidgets.QLabel)) \
                    and w.text() == "Selecting":
                return True
        time.sleep(0.05)
    return False


def sketch_based_rows(kind, doc, gdoc, prop, box, edge):
    combo = reference_combo()
    if not check("%s: its combo shown" % kind, combo is not None):
        return
    before = ref_of(prop)
    # a panel that opens waiting (the Revolution's Axis): ended first, so
    # that the waiting below is the entry's
    if own_blink(0.8):
        esc_view(gdoc)
    check("%s: before the entry is chosen, nothing waits" % kind, not own_blink(), True)
    for where in ("3D view", "panel"):
        reset_notice()
        idx = combo.findText(SELECT)
        combo.setCurrentIndex(idx)
        combo.activated.emit(idx)
        settle(0.3)
        check("%s, %s: chosen, it waits, a widget of its own blinking" % (kind, where),
              own_blink())
        if where == "3D view":
            esc_view(gdoc)
        else:
            esc_panel(combo)
        seen = texts_of(combo)
        check("%s: Esc in the %s puts the combo back on the reference, not waiting"
              % (kind, where),
              len(seen) == 1 and seen[0] not in (SELECT, "Selecting") and not own_blink(0.8),
              seen)
        check("%s: Esc in the %s leaves the reference, the panel open, the edit on, "
              "no Esc notice" % (kind, where),
              ref_of(prop) == before and FreeCADGui.Control.activeDialog()
              and gdoc.getInEdit() is not None and not notice(),
              (before, ref_of(prop), gdoc.getInEdit(), notice()))
        FreeCADGui.Selection.addSelection(box, edge)
        settle(1.0)
        check("%s: after Esc in the %s, a pick is not taken" % (kind, where),
              ref_of(prop) == before, (before, ref_of(prop)))
        FreeCADGui.Selection.clearSelection()
        settle(0.3)


def revolution():
    doc, body, box = fresh("Rev")
    r = body.newObject("PartDesign::Revolution", "Revolution")
    r.Profile = rect(body, "Square", 50, 0, 60, 5, 0)
    r.ReferenceAxis = (body.Origin.OriginFeatures[2], [""])
    r.Angle = 90
    doc.recompute()
    gdoc = open_edit(doc, r)
    sketch_based_rows("Revolution axis", doc, gdoc, lambda: r.ReferenceAxis, box, "Edge4")
    close(doc)


def helix():
    doc, body, box = fresh("Helix")
    h = body.newObject("PartDesign::AdditiveHelix", "Helix")
    h.Profile = rect(body, "Square", 50, 0, 52, 2, 0)
    h.ReferenceAxis = (body.Origin.OriginFeatures[2], [""])
    doc.recompute()
    gdoc = open_edit(doc, h)
    sketch_based_rows("Helix axis", doc, gdoc, lambda: h.ReferenceAxis, box, "Edge4")
    close(doc)


def pad():
    doc, body, box = fresh("Pad")
    p = body.newObject("PartDesign::Pad", "Pad")
    p.Profile = rect(body, "Square", 5, 5, 15, 15, 10)
    doc.recompute()
    gdoc = open_edit(doc, p)
    sketch_based_rows("Pad direction", doc, gdoc, lambda: p.ReferenceAxis, box, "Edge4")
    close(doc)


def run():
    try:
        note("INFO EscapeEndsEdit %s" % view_param().GetBool("EscapeEndsEdit", False))
        for f in (linear, mirrored, path, multi, revolution, helix, pad):
            try:
                f()
            except Exception:
                note("ABORT %s: %s" % (f.__name__, traceback.format_exc().replace("\n", " | ")))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
