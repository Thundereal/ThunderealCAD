# SPDX-License-Identifier: LGPL-2.1-or-later
"""A dress-up's panel takes a reference by a click in the view, whatever it shows.

Register 1042. While a dress-up is edited its preview takes the picks: a
fillet's face stands for the edge it was made of. The hollow of a thickness
stands for nothing, lies before every face of the part and took the click all
the same: no second face could be picked. With "Show preview" off the made
shape is shown, and the view passed over it as the object in edit
(2026-10-02): the panel, which traces such a pick back to the base, never got
one.

Thickness, Draft, Fillet and Chamfer, each with the preview and without, new and
opened again: a face (an edge) of the part is lit, a click puts it in the list,
a second click takes it out; a click beside changes nothing, nor does one at
another part. A fillet's preview still stands for its edge: a click at it takes
the edge out. Draft's neutral plane and pull direction take their clicks.

All of it with the renderer, and again with the legacy render type (View/Render
Type = Legacy, render cache 0), where another part of the view takes a pick;
not on macOS, which has no legacy type.
"""

import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navi_cube_box import viewport_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
Qt = QtCore.Qt
reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "Traceback" in msg:
        reported.append("%s: %s" % (level, msg.strip()[-300:]))


def settle(seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        # a closed panel goes with the main loop, and this runs in a timer of it
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete.value)
        time.sleep(0.005)


def view():
    return FreeCADGui.activeDocument().activeView()


def port():
    return [
        w
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget)
        if "View3DInventorViewer" in w.metaObject().className() and w.isVisible()
    ][0]


def pixel(at):
    """The place of a point of the scene in the view's widget, in the widget's
    own points: the view counts the screen's pixels, two a point at 2x"""
    ratio = port().devicePixelRatioF()
    return QtCore.QPoint(*viewport_point(view(), FreeCAD.Vector(*at), ratio))


def window(p):
    """The window and the point in it. Events go in there, as the window
    system's do: the view asks the application which buttons are held"""
    main = FreeCADGui.getMainWindow()
    at = port().mapToGlobal(p)
    QtGui.QCursor.setPos(at)
    return main.windowHandle(), main.mapFromGlobal(at)


def move(p):
    QtTest.QTest.mouseMove(*window(p))


def press(p):
    w, at = window(p)
    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, at)


def release(p):
    w, at = window(p)
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, at)


def hover(at):
    """The pointer comes to the point; what is lit there"""
    p = pixel(at)
    move(p + QtCore.QPoint(3, 0))
    settle(0.3)
    move(p)
    settle(0.3)
    pre = FreeCADGui.Selection.getPreselection()
    return pre.SubElementNames[0] if pre and pre.SubElementNames else ""


def click(at):
    lit = hover(at)
    p = pixel(at)
    press(p)
    settle(0.1)
    release(p)
    settle(0.8)  # longer than a double click
    return lit


def panel(cls, named=None, text=None):
    """The visible widget of the task panel with that name or text"""
    for w in FreeCADGui.getMainWindow().findChildren(cls):
        if w.isVisible() and (w.objectName() == named or (text and text == w.text())):
            return w
    return None


def rows():
    tree = panel(QtWidgets.QTreeWidget, "treeWidgetReferences")
    return [tree.topLevelItem(i).text(0).strip() for i in range(tree.topLevelItemCount())]


def switch(box, on):
    if box.isChecked() != on:
        box.click()
        settle(0.6)


def element(shape, kind, center):
    """The name of the face or edge around that point"""
    for i, sub in enumerate(shape.Faces if kind == "Face" else shape.Edges):
        if (sub.CenterOfMass - FreeCAD.Vector(*center)).Length < 1e-6:
            return "%s%d" % (kind, i + 1)
    raise ValueError(center)


def scene(primitive):
    """Seen from x, from -y and from above. A primitive names its faces itself,
    a pad by its sketch"""
    doc = FreeCAD.newDocument("Dress")
    body = doc.addObject("PartDesign::Body", "Body")
    if primitive:
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 30, 30, 10
    else:
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        points = [FreeCAD.Vector(*p) for p in ((0, 0), (30, 0), (30, 30), (0, 30), (0, 0))]
        for p, q in zip(points, points[1:]):
            sketch.addGeometry(Part.LineSegment(p, q))
        box = body.newObject("PartDesign::Pad", "Box")
        box.Profile, box.Length = sketch, 10
        sketch.Visibility = False
    other = doc.addObject("Part::Box", "Other")
    other.Placement.Base = FreeCAD.Vector(20, -40, 0)
    doc.recompute()
    view().setActiveObject("pdbody", body)
    view().viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(0.6)
    return doc, box


def picking(what, box, first, picks, preview):
    """Every pick is taken by a click and given back by a second; without the
    preview the shape is made, and what was picked is not there to click at"""
    check(what + "starts with its reference", rows() == [first], rows())
    for where, kind, at in picks:
        sub = element(box.Shape, kind, at)
        reported.clear()
        lit = click(at)
        check(what + where + " is lit", bool(lit), lit)
        check(what + where + " is taken", rows() == [first, sub], rows())
        if preview:
            click(at)
        else:
            FreeCADGui.Selection.addSelection(box.getParentGeoFeatureGroup(), "Box." + sub)
            settle(0.8)
        check(what + where + " is given back", rows() == [first], rows())
        check(what + where + ": nothing is reported", not reported, reported[:2])
    for where, at in (("beside", (-20, -40, 0)), ("at another part", (25, -35, 10))):
        click(at)
        check(what + "a click " + where + " changes nothing", rows() == [first], rows())


def modes():
    """The renderer, and the legacy render type -- which "render cache 0" alone
    is not: the type is what switches the backend off. macOS has no legacy
    type; there the pass is left out"""
    if sys.platform == "darwin":
        note("INFO macOS has no legacy render type: that pass is left out")
        return [("", None)]
    return [("", None), ("legacy render type: ", "Legacy")]


def set_mode(kind):
    if kind:
        RENDER.SetString("Type", kind)
        VIEW.SetInt("RenderCache", 0)
    else:
        RENDER.RemString("Type")
        VIEW.SetInt("RenderCache", 3)
    settle(0.5)


def backend():
    """Whether the active view draws by a backend of the renderer"""
    try:
        FreeCADGui.activeDocument().activeView().getRenderStats()
    except RuntimeError as e:
        if "No external renderer" in str(e):
            return False
    return True


def dressup(name, preview, where="", kind=None):
    doc, box = scene(name in ("Thickness", "Fillet"))
    check(
        "%s%s, preview %s: the view draws %s"
        % (where, name, "on" if preview else "off", "by no backend" if kind else "by a backend"),
        backend() == (kind is None),
        "render type %r, render cache %d"
        % (RENDER.GetString("Type", "(default)"), VIEW.GetInt("RenderCache", -1)),
    )
    edges = name in ("Fillet", "Chamfer")
    if edges:
        first = element(box.Shape, "Edge", (15, 0, 10))
        picks = [
            ("the edge right on top", "Edge", (30, 15, 10)),
            ("the front corner", "Edge", (30, 0, 5)),
        ]
    else:
        # the back: the preview lies behind the faces picked, or right on them
        first = element(box.Shape, "Face", (15, 30, 5))
        picks = [("the right side", "Face", (30, 15, 5)), ("the front", "Face", (15, 0, 5))]
        if name == "Thickness":
            picks.append(("the top", "Face", (15, 15, 10)))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(box, first)
    FreeCADGui.runCommand("PartDesign_" + name)
    settle(0.8)
    feature = doc.ActiveObject
    try:
        for opened in ("new", "again"):
            what = "%s%s, preview %s, %s: " % (where, name, "on" if preview else "off", opened)
            switch(panel(QtWidgets.QCheckBox, text="Show preview"), preview)
            if name == "Draft":
                draft(what, box, feature)
            switch(panel(QtWidgets.QCheckBox, "buttonRefAdd"), True)
            picking(what, box, first, picks, preview)
            if name == "Thickness" and preview:
                # over the hollow's own edge, 1 mm inside the part's
                rim = (30, 15, 9)
                click(rim)
                right = element(box.Shape, "Face", (30, 15, 5))
                check(
                    what + "a face at the hollow's rim is taken", rows() == [first, right], rows()
                )
                click(rim)
            if edges and preview:
                mid = (15, 0.3, 9.7)  # on the fillet, the chamfer
                click(mid)
                check(what + "a click at the preview takes its edge out", rows() == [], rows())
                click((15, 0, 10))
                check(what + "and the edge is taken again", rows() == [first], rows())
            FreeCADGui.activeDocument().resetEdit()
            settle(0.4)
            check(what + "the feature is made", feature.isValid() and not feature.Shape.isNull())
            if opened == "new":
                FreeCADGui.activeDocument().setEdit(feature)
                settle(0.8)
    finally:
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        FreeCADGui.activeDocument().resetEdit()
        FreeCAD.closeDocument(doc.Name)
        settle(0.3)


def draft(what, box, feature):
    """The panel's two other fields, from the same view"""
    for button, line, kind, at in (
        ("buttonPlane", "linePlane", "Face", (15, 15, 10)),
        ("buttonLine", "lineLine", "Edge", (30, 0, 5)),
    ):
        panel(QtWidgets.QToolButton, button).click()
        settle(0.4)
        click(at)
        sub = element(box.Shape, kind, at)
        text = panel(QtWidgets.QWidget, line)
        text = text.text() if text else "no field"
        check(what + "a click gives " + button, text.endswith(sub), text)


def main():
    FreeCAD.Console.AttachObserver(observe)
    params = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Part")
    before = params.GetBool("PreviewOnEdit", True)
    try:
        FreeCADGui.getMainWindow().showMaximized()
        settle(0.5)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        for where, kind in modes():
            set_mode(kind)
            for name in ("Thickness", "Draft", "Fillet", "Chamfer"):
                for preview in (True, False):
                    dressup(name, preview, where, kind)
        note("PASS ran")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    set_mode(None)
    params.SetBool("PreviewOnEdit", before)
    FreeCAD.Console.DetachObserver(observe)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
