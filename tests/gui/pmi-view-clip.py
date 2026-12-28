"""A PMI view's clipping: the cut is filled, and an edit of it leaves the
camera alone (registers 1305 and 1308).

Two boxes of different colours, cut by one plane that a PMI view holds. The
script runs once per backend (GT_CLIP_BACKEND, set by the row; the row's
GT_SEED_CFG names it in the profile), since the cut was filled on OpenGL and
left open on Vulkan. What is checked:

  - the backend asked for is the one that draws (Metal on macOS, which has no OpenGL one);
  - with the PMI view active, the cut of either box is filled: with the
    preference SectionFill off the same pixels show the inside of the box;
  - a clipping plane of the 3D view (toggleClippingPlane) fills the same, and
    so does the plane of View > Clipping Plane's panel;
  - the section style the user set by hand in the 3D view is after the PMI
    view what it was before it;
  - another PMI view made active, its own cut is filled, and let go, the
    parts are whole again;
  - the clip switched, the clip plane moved and the objects changed while the
    user has turned and zoomed the 3D view: the camera stays where it is, and
    the picture follows the change;
  - the PMI view's own camera changed: the 3D view takes it, as before, and
    so it does when the PMI view is made active again.

  scripts/gui-test.sh tests/gui/pmi-view-clip.py /tmp/pmi-view-clip
"""

import json
import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
BACKEND = os.environ.get("GT_CLIP_BACKEND", "")
if BACKEND and sys.platform == "darwin":
    BACKEND = "Metal"
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
V = App.Vector
W, H = 600, 400


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=40):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def shot(view, name):
    pump()
    path = os.path.join(OUT, name + ".png")
    view.saveImage(path, W, H, "#FFFFFF")
    return QtGui.QImage(path)


def differing(one, other, x0, x1):
    """The share of the pixels between the columns x0 and x1 (0..1 of the
    width), in the middle fifth of the height, that differ"""
    n = total = 0
    for y in range(int(H * 0.4), int(H * 0.6), 2):
        for x in range(int(W * x0), int(W * x1), 2):
            a, b = QtGui.QColor(one.pixel(x, y)), QtGui.QColor(other.pixel(x, y))
            total += 1
            if (
                abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue())
                > 24
            ):
                n += 1
    return n / float(total)


def camera_of(view):
    cam = view.getCameraNode()
    return (
        cam.getTypeId().getName().getString(),
        tuple(cam.position.getValue().getValue()),
        tuple(cam.orientation.getValue().getValue()),
        cam.height.getValue() if hasattr(cam, "height") else cam.heightAngle.getValue(),
    )


def same(one, other):
    return one[0] == other[0] and all(
        abs(a - b) < 1e-4
        for a, b in zip(one[1] + one[2] + (one[3],), other[1] + other[2] + (other[3],))
    )


def filled(view, name):
    """The cut of the left box and of the right one, each as the share of its
    pixels that change when the fill is switched off"""
    VIEW.SetBool("SectionFill", True)
    on = shot(view, name + "-fill")
    VIEW.SetBool("SectionFill", False)
    off = shot(view, name + "-open")
    VIEW.SetBool("SectionFill", True)
    pump()
    return differing(on, off, 0.22, 0.42), differing(on, off, 0.58, 0.78)


def from_panel(view):
    """View > Clipping Plane, driven by its panel"""
    main = Gui.getMainWindow()
    Gui.runCommand("Std_ToggleClipPlane")
    pump()
    group = main.findChild(QtWidgets.QGroupBox, "groupBoxY")
    place = main.findChild(QtWidgets.QDoubleSpinBox, "clipY")
    if not check("View > Clipping Plane opens its panel", group and place):
        return
    group.setChecked(True)
    place.setValue(20)
    pump()
    share = filled(view, "panel")
    check("its plane fills the same", min(share) > 0.9, share)
    group.setChecked(False)
    pump()
    Gui.Control.closeDialog()
    pump()
    share = filled(view, "panel-gone")
    check("its panel closed, nothing is there to fill", max(share) < 0.02, share)


def style_of(view):
    return {
        name: getattr(view, name) for name in view.PropertiesList if name.startswith("Section_")
    }


def by_hand(view, cut):
    """The section style of this 3D view, set by the user, is the user's"""
    for kind, name, value in (
        ("App::PropertyBool", "Section_Fill", True),
        ("App::PropertyBool", "Section_Hatch", True),
        ("App::PropertyFloat", "Section_HatchScale", 2.5),
        ("App::PropertyBool", "Section_FillInvert", True),
    ):
        if name not in view.PropertiesList:
            view.addProperty(kind, name)
        setattr(view, name, value)
    pump()
    mine = style_of(view)
    prefs = {name: VIEW.GetBool(name, True) for name in ("SectionFill", "NoSectionOnTop")}
    view.setActiveObject("pmiview", cut)
    pump()
    during = style_of(view)
    view.setActiveObject("pmiview", None)
    pump()
    check(
        "a section style set by hand is the user's, during a PMI view and after it",
        len(mine) >= 4 and during == mine and style_of(view) == mine,
        (mine, during, style_of(view)),
    )
    check(
        "and so are the preferences",
        prefs == {name: VIEW.GetBool(name, True) for name in prefs},
    )
    for name in mine:
        view.removeProperty(name)
    pump()


def run():
    # The plain colour of each box: no hatch, not inverted
    VIEW.SetBool("SectionHatchTextureEnable", False)
    VIEW.SetBool("SectionFillInvert", False)
    doc = App.newDocument("Clip")
    left = doc.addObject("Part::Box", "Left")
    left.Length, left.Width, left.Height = 40, 40, 30
    right = doc.addObject("Part::Box", "Right")
    right.Length, right.Width, right.Height = 40, 40, 30
    right.Placement = App.Placement(V(50, 0, 0), App.Rotation())
    left.ViewObject.ShapeColor = (0.9, 0.2, 0.1)
    right.ViewObject.ShapeColor = (0.1, 0.7, 0.2)
    pmi = doc.addObject("PMI::AnnotationSet", "PMI")
    doc.recompute()

    view = Gui.ActiveDocument.ActiveView
    view.setCameraType("Orthographic")
    front = App.Rotation(V(1, 0, 0), 90)
    cuts = []
    for name, depth in (("Middle", 20), ("Back", 30)):
        cut = doc.addObject("PMI::View", name)
        pmi.addObject(cut)
        cut.Camera = App.Placement(V(45, 0, 15), front)
        cut.Height = 80
        cut.ClipPlane = App.Placement(V(0, depth, 0), front)
        cut.Clip = True
        cuts.append(cut)
    middle, back = cuts
    doc.recompute()

    view.setActiveObject("pmiview", middle)
    pump()
    if BACKEND:
        dump = os.path.join(OUT, "dump.png")
        view.saveRenderDump(dump)
        ran = ""
        for path in (dump + ".json", os.path.splitext(dump)[0] + ".json"):
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    ran = json.dumps(json.load(f).get("device", {}))
        check("the backend asked for draws", BACKEND.lower() in ran.lower(), ran[:200])

    # Filled
    share = filled(view, "middle")
    check("a PMI view's cut is filled, on either part", min(share) > 0.9, share)
    view.setActiveObject("pmiview", back)
    share = filled(view, "back")
    check("another one made active, its cut is filled too", min(share) > 0.9, share)
    view.setActiveObject("pmiview", None)
    pump()
    check("let go, nothing is cut", not view.hasClippingPlane())
    view.viewFront()
    view.getCameraNode().height.setValue(80)
    view.getCameraNode().position.setValue(45, -200, 15)
    share = filled(view, "whole")
    check("and nothing is there to fill", max(share) < 0.02, share)
    view.toggleClippingPlane(1, False, True, middle.ClipPlane)
    share = filled(view, "toggled")
    check("a clipping plane of the 3D view fills the same", min(share) > 0.9, share)
    view.toggleClippingPlane(0)
    pump()
    from_panel(view)
    by_hand(view, middle)

    # Edited, with the 3D view turned by hand meanwhile
    view.setActiveObject("pmiview", middle)
    pump()
    view.viewIsometric()
    pump()
    view.getCameraNode().height.setValue(123)
    view.getCameraNode().position.setValue(180, -130, 160)
    pump()
    mine = camera_of(view)
    before = shot(view, "edit-0")
    middle.ClipPlane = App.Placement(V(0, 8, 0), front)
    doc.recompute()
    after = shot(view, "edit-1")
    check("the clip plane moved, the camera stays", same(camera_of(view), mine), camera_of(view))
    check("and the cut moves", differing(before, after, 0.0, 1.0) > 0.02)
    middle.Clip = False
    doc.recompute()
    pump()
    check(
        "the clip switched off, the camera stays",
        same(camera_of(view), mine) and not view.hasClippingPlane(),
        camera_of(view),
    )
    middle.Clip = True
    doc.recompute()
    pump()
    check(
        "and switched on again",
        same(camera_of(view), mine) and view.hasClippingPlane(),
        camera_of(view),
    )
    before = shot(view, "edit-2")
    middle.Objects = [left]
    doc.recompute()
    after = shot(view, "edit-3")
    check("its objects changed, the camera stays", same(camera_of(view), mine), camera_of(view))
    check("and the other part goes", differing(before, after, 0.0, 1.0) > 0.02)
    middle.Label = "Renamed"
    doc.recompute()
    pump()
    check("renamed, the camera stays", same(camera_of(view), mine), camera_of(view))

    # Its own camera is what the 3D view takes
    middle.Height = 60
    doc.recompute()
    pump()
    now = camera_of(view)
    check(
        "its own camera changed, the 3D view takes it",
        abs(now[3] - 60) < 1e-3 and not same(now, mine),
        now,
    )
    view.setActiveObject("pmiview", None)
    pump()
    view.viewIsometric()
    pump()
    view.setActiveObject("pmiview", middle)
    pump()
    check("made active again, it turns the 3D view", same(camera_of(view), now), camera_of(view))


def start():
    try:
        Gui.getMainWindow().resize(1100, 850)
        pump()
        run()
    except Exception:
        note("FAIL " + traceback.format_exc())
    note("DONE")
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    QtCore.QTimer.singleShot(200, QtWidgets.QApplication.quit)


QtCore.QTimer.singleShot(1500, start)
