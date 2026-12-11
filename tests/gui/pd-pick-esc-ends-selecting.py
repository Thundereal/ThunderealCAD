# SPDX-License-Identifier: LGPL-2.1-or-later
"""Esc ends a PartDesign pick button's selecting; the panel and the edit go on.

The user (register 369): "in PartDesign selection mode, does ESC cancel's the
mode. Add that if not". It did not: with a pick button down, Esc in the 3D
view or in the panel left it down and blinking, and the Esc notice said
nothing had taken the key.

For each kind of blinking pick button -- the Pad's "Face" (up to face) and
"Profile" (LinkSubWidget), the Revolution's "Axis" button -- claims:
  - pressed, it is down and blinks "Selecting" (the precondition);
  - Esc with the focus in the 3D view: up, its text its own and steady, the
    reference as it was, the panel open, the edit on, and no Esc notice (the
    in-view one, or the status bar's "Esc does not end the edit");
  - a second Esc there is a plain Esc again: the notice shows;
  - pressed again, Esc with the focus on the button in the panel: the same.
And:
  - one armed at a time: the Pad's Profile pressed while its Face is down
    takes Face up (as PartDesign did before), and one Esc then leaves
    neither down;
  - a box selection keeps Esc first: with Face down and a box selection
    started in the 3D view, Esc ends the box selection, Face stays down and
    nothing is said; the next Esc takes Face up;
  - so does the preselection, as the 3D view has it: with Face down and an
    element preselected, Esc puts the preselection out, Face stays down and
    nothing is said; the next Esc takes Face up.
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


def arm(kind, b, own):
    if not b.isChecked():
        b.click()
        settle(0.3)
    seen = texts(b)
    return check("%s: pressed, down and blinking 'Selecting'" % kind,
                 b.isChecked() and "Selecting" in seen and own in seen, (b.isChecked(), seen))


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


def pad_face():
    doc, body, box = fresh("PadFace")
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = rect(body, "Square", 5, 5, 15, 15, 30)
    pad.Reversed = True
    pad.Type = "UpToFace"
    pad.UpToFace = (box, ["Face6"])
    doc.recompute()
    gdoc = open_edit(doc, pad)
    face = button(lambda b: b.isCheckable() and b.text() == "Face")
    profile = button(lambda b: b.isCheckable() and b.text() == "Profile")
    if check("Pad: its Face and Profile buttons shown", face is not None and profile is not None):
        esc_rows("Pad Face", doc, face, "Face",
                 lambda: (pad.UpToFace[0].Name, list(pad.UpToFace[1]))
                 if pad.UpToFace else None)
        # a new edit: main's notice shows once per edit
        FreeCADGui.Control.closeDialog()
        gdoc.resetEdit()
        settle(1)
        gdoc = open_edit(doc, pad)
        face = button(lambda b: b.isCheckable() and b.text() == "Face")
        profile = button(lambda b: b.isCheckable() and b.text() == "Profile")
        esc_rows("Pad Profile", doc, profile, "Profile",
                 lambda: (pad.Profile[0].Name, list(pad.Profile[1])) if pad.Profile else None)

        # one armed at a time
        reset_notice()
        face.click()
        settle(0.5)
        profile.click()
        settle(0.5)
        seen = texts(face)
        check("one at a time: Profile pressed while Face is down takes Face up",
              profile.isChecked() and not face.isChecked() and seen == ["Face"],
              (face.isChecked(), profile.isChecked(), seen))
        esc_view(gdoc)
        check("one at a time: one Esc then leaves neither down",
              not face.isChecked() and not profile.isChecked() and not notice(),
              (face.isChecked(), profile.isChecked(), notice()))

        # a box selection keeps Esc first
        reset_notice()
        face.click()
        settle(0.5)
        gl(gdoc).setFocus()
        settle(0.2)
        FreeCADGui.runCommand("Std_BoxSelection")
        settle(0.5)
        esc_view(gdoc)
        check("a box selection keeps Esc first: Face still down, nothing said",
              face.isChecked() and not notice(), (face.isChecked(), notice()))
        esc_view(gdoc)
        check("a box selection keeps Esc first: the next Esc takes Face up",
              not face.isChecked(), face.isChecked())

        # the preselection keeps Esc first, as the 3D view has it
        reset_notice()
        face.click()
        settle(0.5)
        FreeCADGui.Selection.setPreselection(box, "Face1")
        settle(0.3)
        lit = [n for n in FreeCADGui.Selection.getPreselection().SubElementNames if n]
        esc_view(gdoc)
        check("the preselection keeps Esc first: put out, Face still down, nothing said",
              bool(lit)
              and not [n for n in FreeCADGui.Selection.getPreselection().SubElementNames if n]
              and face.isChecked() and not notice(),
              (lit, FreeCADGui.Selection.getPreselection().SubElementNames,
               face.isChecked(), notice()))
        esc_view(gdoc)
        check("the preselection keeps Esc first: the next Esc takes Face up",
              not face.isChecked(), face.isChecked())
    close(doc)


def revolution_axis():
    doc, body, box = fresh("Rev")
    rev = body.newObject("PartDesign::Revolution", "Revolution")
    rev.Profile = rect(body, "Square", 50, 0, 60, 5, 0)
    rev.ReferenceAxis = (body.Origin.OriginFeatures[2], [""])
    rev.Angle = 90
    doc.recompute()
    open_edit(doc, rev)
    axis = button(lambda b: b.objectName() == "buttonAxis")
    if check("Revolution: its Axis button shown", axis is not None):
        esc_rows("Revolution Axis", doc, axis, "Axis",
                 lambda: (rev.ReferenceAxis[0].Name, list(rev.ReferenceAxis[1]))
                 if rev.ReferenceAxis else None)
    close(doc)


def run():
    try:
        note("INFO EscapeEndsEdit %s" % view_param().GetBool("EscapeEndsEdit", False))
        for f in (pad_face, revolution_axis):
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
