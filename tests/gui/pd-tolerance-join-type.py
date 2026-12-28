"""The join type of a Tolerance taken from its handle in the view (register 1318)

The user: "add join type selection in tolerance handle on view edit". A Pad of 100 x 60
grown by 8, in edit: the menu of the Tolerance's handle, by a right click on it and by
Space, offers the panel's "Join type", the one in use checked:
  - "Intersection" makes the rounded corners sharp, the panel says so, the Tolerance and
    the inner outlines' join type are left alone, the handle stays;
  - it is one undo step, and undone the corners are round again and the panel says so;
  - the length's own menu does not have it;
  - a Pocket, a Revolution and a Groove have it;
  - one the outline can not take ends as it does in the panel, and Arc works again;
  - an open profile and a Hole, which have no Tolerance, do not offer it;
  - with the handles off Space on the value offers it.

  scripts/gui-test.sh tests/gui/pd-tolerance-join-type.py /tmp/pd-tolerance-join-type
"""
import os
import runpy

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets
from PySide.QtCore import Qt

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

V = FreeCAD.Vector
shared = runpy.run_path(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "pd-tolerance-handle.py"),
    {"HELPERS_ONLY": True})
check, pump, mw, view, viewer_widget, gizmos, to_window, middle_of, rectangle, edit, leave, near = (
    shared[name] for name in (
        "check", "pump", "mw", "view", "viewer_widget", "gizmos", "to_window", "middle_of",
        "rectangle", "edit", "leave", "near"))


def answer_menu(opens, choice=None, title="Join type"):
    """`opens` opens a menu: `title` in it as [(text, checked)], None without it, and
    `choice` of it taken; the menu's own texts"""
    seen = {"texts": None, "joins": None, "tries": 0}

    def answer():
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QMenu) and w.isVisible():
                actions = [a for a in w.actions() if a.text()]
                seen["texts"] = [a.text().replace("&", "") for a in actions]
                for a in actions:
                    if a.text().replace("&", "") == title and a.menu():
                        joins = a.menu().actions()
                        seen["joins"] = [(b.text(), b.isChecked()) for b in joins]
                        for b in joins:
                            if b.text() == choice:
                                b.trigger()
                w.close()
                return
        seen["tries"] += 1
        if seen["tries"] < 40:
            QtCore.QTimer.singleShot(100, answer)

    QtCore.QTimer.singleShot(300, answer)
    opens()
    pump(120)
    return seen["joins"], seen["texts"]


def right_click(line, about=None):
    p = to_window(*view().getPointOnViewport(line[0] + line[1] * middle_of(line, about=about)))
    win = mw().windowHandle()
    QtTest.QTest.mouseMove(win, p)
    pump(8)
    QtTest.QTest.mouseClick(win, Qt.RightButton, Qt.NoModifier, p)


def key(k):
    QtTest.QTest.keyClick(viewer_widget(), k)
    pump(12)


def value_labels():
    """The texts of the values' labels in the view"""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setName(coin.SbName("OnViewRoot"))
    search.apply(view().getAuxSceneGraph())
    path = search.getPath()
    if not path:
        return []
    labels = coin.SoSearchAction()
    labels.setType(coin.SoType.fromName("SoDatumLabel"))
    labels.setInterest(coin.SoSearchAction.ALL)
    labels.setSearchingAll(True)
    labels.apply(path.getTail())
    found = []
    for p in labels.getPaths():
        text = p.getTail().getField("string").get()
        text = text.getString() if hasattr(text, "getString") else str(text)
        found.append(text.strip().strip('"'))
    return found


def tab_to_tolerance(title="Tolerance"):
    """Tab until the label of the Tolerance, or of `title`, is up beside its handle"""
    viewer_widget().setFocus()
    pump(5)
    for _ in range(8):
        key(Qt.Key_Tab)
        if any(t.startswith(title) for t in value_labels()):
            return True
    return False


def join_box(feature, place=0):
    """The panel's "Join type", the first choice of its Fitting group; or that at `place`"""
    for group in mw().findChildren(QtWidgets.QGroupBox):
        if group.isVisible() and group.title() == "Fitting":
            boxes = list(group.findChildren(QtWidgets.QComboBox))
            boxes.sort(key=lambda w: w.mapTo(group, QtCore.QPoint(0, 0)).y())
            return boxes[place] if boxes else None
    return None


JOINS = ["Arc", "Tangent", "Intersection"]


def run():
    doc = FreeCAD.newDocument("JoinType")
    FreeCADGui.activateWorkbench("PartDesignWorkbench")
    view().setCameraType("Orthographic")
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "JoinSketch")
    rectangle(sk, 0, 700, 100, 60)
    pad = body.newObject("PartDesign::Pad", "JoinPad")
    pad.Profile = sk
    pad.Length = 20
    pad.Fit = 8
    doc.recompute()
    edit(pad)
    sides = [(V(50, 700, 0), V(0, -1, 0)), (V(50, 760, 0), V(0, 1, 0))]
    lines = [e for e in sides if near(middle_of(e), 8, 1.5)]
    if not check("join type: the handle is on the grown side", lines,
                 [middle_of(e) for e in sides]):
        return
    sharp = 116 * 76 * 20
    volume = pad.AddSubShape.Volume
    check("join type: precondition, the corners are round", 1000 < sharp - volume < 1200,
          sharp - volume)
    before = list(doc.UndoNames)
    joins, texts = answer_menu(lambda: right_click(lines[0]), "Intersection")
    check("a right click on the handle offers the three join types, the one in use checked",
          joins == [(j, j == "Arc") for j in JOINS], (joins, texts))
    check("Intersection taken is the feature's", pad.FitJoin == "Intersection", pad.FitJoin)
    check("and its corners are sharp", near(pad.AddSubShape.Volume, sharp, 1),
          pad.AddSubShape.Volume)
    check("the panel says so", join_box(pad).currentIndex() == 2, join_box(pad).currentText())
    check("the Tolerance and the inner join type are left alone",
          pad.Fit.Value == 8 and pad.InnerFitJoin == "Arc", (pad.Fit, pad.InnerFitJoin))
    check("the handle stays on the side", near(middle_of(lines[0]), 8, 1.5),
          middle_of(lines[0]))
    check("the choice is one undo step",
          list(doc.UndoNames) == ["JoinPad: join type"] + before, (doc.UndoNames, before))
    if list(doc.UndoNames) != before:
        doc.undo()
        pump(80)
    check("undone, the type, the corners and the panel are as before",
          pad.FitJoin == "Arc" and near(pad.AddSubShape.Volume, volume, 1)
          and join_box(pad).currentIndex() == 0,
          (pad.FitJoin, pad.AddSubShape.Volume, join_box(pad).currentText()))
    answer_menu(lambda: right_click(lines[0]), "Intersection")
    check("and it can be taken again", pad.FitJoin == "Intersection", pad.FitJoin)
    joins, texts = answer_menu(lambda: right_click((V(50, 730, 0), V(0, 0, 1))))
    check("the length's own menu does not have it", texts and "Type" in texts and joins is None,
          (joins, texts))
    check("Tab goes to the Tolerance", tab_to_tolerance(), value_labels())
    joins, texts = answer_menu(lambda: key(Qt.Key_Space), "Arc")
    check("Space on it offers them too", joins == [(j, j == "Intersection") for j in JOINS],
          (joins, texts))
    check("Arc taken, the corners are round again",
          pad.FitJoin == "Arc" and near(pad.AddSubShape.Volume, volume, 1),
          (pad.FitJoin, pad.AddSubShape.Volume))
    leave()

    for i, kind in enumerate(("Pocket", "Revolution", "Groove")):
        sk = body.newObject("Sketcher::SketchObject", "JoinFor" + kind)
        rectangle(sk, 10, 710 + 5 * i, 30, 20)
        f = body.newObject("PartDesign::" + kind, "Join" + kind)
        f.Profile = sk
        if kind == "Pocket":
            f.Length = 5
            f.Reversed = True
        else:
            f.ReferenceAxis = (sk, ["V_Axis"])
            f.Angle = 90
        f.Fit = 1
        doc.recompute()
        edit(f)
        there = tab_to_tolerance()
        joins, texts = answer_menu(lambda: key(Qt.Key_Space), "Intersection")
        check("a %s has it" % kind,
              there and joins == [(j, j == "Arc") for j in JOINS] and f.FitJoin == "Intersection"
              and f.isValid(), (there, joins, texts, f.FitJoin, f.State))
        leave()

    # ---- one the outline can not take, from the menu and from the panel ----
    # a wavy top on three straight sides: by "Tangent" its offset is nothing
    sk = body.newObject("Sketcher::SketchObject", "Wave")
    wave = Part.BSplineCurve()
    wave.interpolate([V(0, 850, 0), V(10, 864, 0), V(25, 844, 0), V(40, 850, 0)])
    sk.addGeometry([wave] + [Part.LineSegment(V(*a, 0), V(*b, 0)) for a, b in (
        ((40, 850), (40, 820)), ((40, 820), (0, 820)), ((0, 820), (0, 850)))], False)
    wave_pad = body.newObject("PartDesign::Pad", "WavePad")
    wave_pad.Profile = sk
    wave_pad.Length = 5
    wave_pad.Fit = 5
    doc.recompute()
    ends = []
    for way in ("panel", "menu"):
        edit(wave_pad)
        there = wave_pad.isValid() and tab_to_tolerance()
        if way == "menu":
            answer_menu(lambda: key(Qt.Key_Space), "Tangent")
        else:
            box = join_box(wave_pad)
            box.setFocus()
            QtTest.QTest.keyClick(box, Qt.Key_Down)
            pump(120)
        failed = (wave_pad.FitJoin, wave_pad.isValid(), wave_pad.getStatusString(),
                  join_box(wave_pad).currentText())
        QtTest.QTest.keyClick(join_box(wave_pad), Qt.Key_Up)
        pump(120)
        ends.append((there, failed, wave_pad.FitJoin, wave_pad.isValid()))
        leave()
    check("one the outline can not take ends as in the panel",
          ends[0] == ends[1] and ends[0][0] and ends[0][1][:2] == ("Tangent", False), ends)
    check("and Arc taken again it works", ends[1][2:] == ("Arc", True), ends)

    # ---- none without a Tolerance ----
    sk = body.newObject("Sketcher::SketchObject", "JoinOpen")
    rectangle(sk, 10, 900, 30, 20, closed=False)
    f = body.newObject("PartDesign::Revolution", "JoinOpenRevolution")
    f.Profile = sk
    f.ReferenceAxis = (sk, ["V_Axis"])
    f.Angle = 90
    sk = body.newObject("Sketcher::SketchObject", "JoinHoleSketch")
    sk.Placement.Base.z = 20
    sk.addGeometry(Part.Circle(V(50, 730, 0), V(0, 0, 1), 4), False)
    hole = body.newObject("PartDesign::Hole", "JoinHole")
    hole.Profile = sk
    doc.recompute()
    for f in (f, hole):
        edit(f)
        there = tab_to_tolerance()
        joins, texts = answer_menu(lambda: key(Qt.Key_Space))
        check("%s: no Tolerance, and no join type in the menu" % f.TypeId,
              not there and texts and joins is None, (there, joins, texts, f.State))
        leave()

    gizmos().SetBool("EnableGizmos", False)
    try:
        edit(pad)
        # Without handles all the labels are up at once: the menu says which is active
        viewer_widget().setFocus()
        asked, joins = [], None
        for _ in range(8):
            key(Qt.Key_Tab)
            joins, texts = answer_menu(lambda: key(Qt.Key_Space), "Intersection")
            asked.append(texts and texts[0])
            if joins:
                break
        check("with the handles off Space on the value offers it",
              joins and pad.FitJoin == "Intersection", (asked, joins, pad.FitJoin))
        leave()
    finally:
        gizmos().SetBool("EnableGizmos", True)


if "HELPERS_ONLY" not in globals():
    QtCore.QTimer.singleShot(1500, lambda: shared["start"](run))
