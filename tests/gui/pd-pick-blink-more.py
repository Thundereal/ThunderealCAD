# SPDX-License-Identifier: LGPL-2.1-or-later
"""The other PartDesign pick buttons blink while they wait, and Esc ends them.

The user (register 369), on the dress-up "Toggle mode" checkbox: "yes blink
too". The pick buttons that did not go through the blinking -- the dress-up
"Toggle mode" checkbox (a Fillet's, a Draft's), the Draft's "Neutral plane"
and "Pull direction", the ShapeBinder's "Object", "Add Geometry" and "Remove
Geometry" -- stayed still while they waited, and Esc did not end them.

For each, claims:
  - pressed, it is down and blinks "Selecting", its width steady;
  - Esc with the focus in the 3D view: up, its text its own and steady, the
    reference as it was, the panel open, the edit on, and no Esc notice;
  - a second Esc there is a plain Esc again: the notice shows;
  - pressed again, Esc with the focus on it in the panel: the same, and a
    second Esc leaves it up, the panel open, the edit on.
And one armed at a time: in the Draft, "Neutral plane" pressed while
"Toggle mode" is down takes "Toggle mode" up, its text its own; "Pull
direction" pressed then takes "Neutral plane" up; one Esc leaves none down.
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


def widths(widget, seconds=1.2):
    """the widths it takes while it blinks: one, if it is steady"""
    seen = set()
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        seen.add(widget.width())
        time.sleep(0.05)
    return sorted(seen)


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


def arm(kind, b, own):
    if not b.isChecked():
        b.click()
        settle(0.3)
    seen = texts(b)
    ok = check("%s: pressed, down and blinking 'Selecting'" % kind,
               b.isChecked() and "Selecting" in seen and own in seen, (b.isChecked(), seen))
    if ok:
        w = widths(b)
        check("%s: its width steady while it blinks" % kind, len(w) == 1, w)
    # the Esc rows go on for a button down that does not blink
    return b.isChecked()


def esc_rows(kind, doc, b, own, ref):
    """ref(): the reference the button picks, as the feature has it"""
    gdoc = FreeCADGui.getDocument(doc.Name)
    before = ref()
    for where in ("3D view", "panel"):
        reset_notice()
        if not arm("%s, %s" % (kind, where), b, own):
            continue
        if where == "3D view":
            esc_view(gdoc)
        else:
            esc_panel(b)
        seen = texts(b)
        check("%s: Esc in the %s takes it up, its text '%s' steady" % (kind, where, own),
              not b.isChecked() and seen == [own], (b.isChecked(), seen))
        check("%s: Esc in the %s leaves the reference, the panel open, the edit on"
              % (kind, where),
              ref() == before and FreeCADGui.Control.activeDialog()
              and gdoc.getInEdit() is not None,
              (before, ref(), FreeCADGui.Control.activeDialog(), gdoc.getInEdit()))
        check("%s: Esc in the %s, no Esc notice" % (kind, where), not notice(), notice())
        if where == "3D view":
            esc_view(gdoc)
            check("%s: a second Esc in the 3D view is a plain one: the notice shows" % kind,
                  bool(notice()) and gdoc.getInEdit() is not None,
                  (notice(), gdoc.getInEdit()))
        else:
            esc_panel(b)
            check("%s: a second Esc in the panel: still up, the panel open, the edit on"
                  % kind,
                  not b.isChecked() and FreeCADGui.Control.activeDialog()
                  and gdoc.getInEdit() is not None,
                  (b.isChecked(), gdoc.getInEdit()))


def visible(name):
    found = [b for b in mw().findChildren(QtWidgets.QAbstractButton, name) if b.isVisible()]
    return found[0] if found else None


def link(prop):
    return lambda: (prop()[0].Name, list(prop()[1])) if prop() else None


def fillet_toggle():
    doc, body, box = fresh("Fillet")
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (box, ["Edge1"])
    fillet.Radius = 1
    doc.recompute()
    open_edit(doc, fillet)
    toggle = visible("buttonRefAdd")
    if check("Fillet: its Toggle mode checkbox shown",
             toggle is not None and toggle.text() == "Toggle mode",
             toggle.text() if toggle else None):
        esc_rows("Fillet Toggle mode", doc, toggle, "Toggle mode", link(lambda: fillet.Base))
    close(doc)


def draft_buttons():
    doc, body, box = fresh("Draft")
    draft = body.newObject("PartDesign::Draft", "Draft")
    draft.Base = (box, ["Face1"])
    draft.NeutralPlane = (box, ["Face5"])
    draft.Angle = 2
    doc.recompute()
    gdoc = open_edit(doc, draft)
    plane = visible("buttonPlane")
    line = visible("buttonLine")
    toggle = visible("buttonRefAdd")
    if check("Draft: its Neutral plane, Pull direction and Toggle mode shown",
             plane is not None and line is not None and toggle is not None):
        esc_rows("Draft Neutral plane", doc, plane, "Neutral plane",
                 link(lambda: draft.NeutralPlane))
        FreeCADGui.Control.closeDialog()
        gdoc.resetEdit()
        settle(1)
        gdoc = open_edit(doc, draft)
        plane, line, toggle = visible("buttonPlane"), visible("buttonLine"), visible("buttonRefAdd")
        esc_rows("Draft Pull direction", doc, line, "Pull direction",
                 link(lambda: draft.PullDirection))
        FreeCADGui.Control.closeDialog()
        gdoc.resetEdit()
        settle(1)
        gdoc = open_edit(doc, draft)
        plane, line, toggle = visible("buttonPlane"), visible("buttonLine"), visible("buttonRefAdd")
        esc_rows("Draft Toggle mode", doc, toggle, "Toggle mode", link(lambda: draft.Base))

        # one armed at a time
        reset_notice()
        toggle.click()
        settle(0.5)
        plane.click()
        settle(0.5)
        seen = texts(toggle)
        check("one at a time: Neutral plane pressed while Toggle mode is down takes it up",
              plane.isChecked() and not toggle.isChecked() and seen == ["Toggle mode"],
              (toggle.isChecked(), plane.isChecked(), seen))
        line.click()
        settle(0.5)
        seen = texts(plane)
        check("one at a time: Pull direction pressed takes Neutral plane up",
              line.isChecked() and not plane.isChecked() and seen == ["Neutral plane"],
              (plane.isChecked(), line.isChecked(), seen))
        esc_view(gdoc)
        check("one at a time: one Esc then leaves none down",
              not (toggle.isChecked() or plane.isChecked() or line.isChecked())
              and not notice(),
              (toggle.isChecked(), plane.isChecked(), line.isChecked(), notice()))
    close(doc)


def shape_binder():
    doc, body, box = fresh("Binder")
    binder = body.newObject("PartDesign::ShapeBinder", "Binder")
    binder.Support = [(box, ["Face1", "Face6"])]
    doc.recompute()
    gdoc = open_edit(doc, binder)

    def support():
        return [(o.Name, list(s)) for o, s in binder.Support]

    names = (("buttonBase", "Object"), ("buttonRefAdd", "Add Geometry"),
             ("buttonRefRemove", "Remove Geometry"))
    shown = [visible(n) for n, _ in names]
    if check("ShapeBinder: its Object, Add Geometry and Remove Geometry shown",
             all(b is not None for b in shown), [b.text() if b else None for b in shown]):
        for i, (name, own) in enumerate(names):
            if i:
                FreeCADGui.Control.closeDialog()
                gdoc.resetEdit()
                settle(1)
                gdoc = open_edit(doc, binder)
            esc_rows("ShapeBinder " + own, doc, visible(name), own, support)
    close(doc)


def run():
    try:
        note("INFO EscapeEndsEdit %s" % view_param().GetBool("EscapeEndsEdit", False))
        for f in (fillet_toggle, draft_buttons, shape_binder):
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
