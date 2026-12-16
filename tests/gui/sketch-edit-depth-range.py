"""A sketch in edit keeps the view's depth range to what it shows (register 472).

The sketch's axes reach out to ten kilometres either way, under a group whose comment said
it kept them out of the bounding box -- but the group's mode was left at INCLUDE, and the
box Coin sets the near and far planes from asks for no exclusion. With a sketch in edit
the planes of an oblique view stood at +-6.3e6 against a 10 mm box: 24 bits of depth over
that range is 0.75 mm a step, and faces, sketch lines and grid lying together drew in the
wrong order, with a staircase on the box's side face.

A 10 mm box, a sketch on its bottom face holding one line, the sketch in edit.

Claims:
  1. isometric, orthographic and perspective: the near and far planes stand within a few
     times the box -- far - near at most five box diagonals in orthographic, ten in
     perspective, where the plane seen out to the screen's top corners lies past the box --
     and in perspective near above zero;
  2. isometric, orthographic, zoomed out to twenty times the fit: the horizontal axis is
     still drawn near the screen's edge -- an axis left out of the box altogether would be
     cut there by the near or far plane;
  3. perspective, looking along the sketch plane nearly at the horizon: the horizontal
     axis is still drawn near the screen's edge, and near and far are finite, with near
     above zero and closer than the sketch -- Coin keeps near within a fixed ratio of far,
     so a far plane out at the horizon would put the near one past the model.
"""
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def planes(view):
    view.redraw()
    settle(0.6)
    cam = view.getCameraNode()
    return cam.nearDistance.getValue(), cam.farDistance.getValue()


def grab(view, tag):
    path = os.path.join(OUT, "%s.png" % tag)
    view.saveRenderDump(path, "framebuffer")
    return QtGui.QImage(path)


def reddish(img, x, y, r=4):
    """the horizontal axis's colour (#CC6666, red above green and blue, which the
    background never is) anywhere within r pixels"""
    h = img.height()
    for dx in range(-r, r + 1):
        for dy in range(-r, r + 1):
            px, py = int(x) + dx, int(h - 1 - y) + dy
            if 0 <= px < img.width() and 0 <= py < h:
                c = QtGui.QColor(img.pixel(px, py))
                if c.red() - c.green() > 25 and c.red() - c.blue() > 25:
                    return True
    return False


def edge_point(view, sk, side):
    """a point of the sketch's horizontal axis, in global coordinates, whose image is
    about 85% of the way from the screen's centre to its edge on that side"""
    w, h = view.getSize()
    best = None
    for k in range(-30, 80):
        x = side * 10 ** (k / 10.0)
        g = sk.Placement.multVec(FreeCAD.Vector(x, 0, 0))
        sx, sy = view.getPointOnViewport(g)
        if 0 <= sx < w and 0 <= sy < h:
            frac = max(abs(sx - w / 2.0) / (w / 2.0), abs(sy - h / 2.0) / (h / 2.0))
            if frac <= 0.85 and (best is None or frac > best[0]):
                best = (frac, x, sx, sy)
    return best


def axis_reaches(view, sk, tag):
    img = grab(view, tag)
    found = []
    for side in (1, -1):
        p = edge_point(view, sk, side)
        if p is None:
            continue
        frac, x, sx, sy = p
        found.append((side, round(frac, 2), "%.3g" % x, reddish(img, sx, sy)))
    return found


def run():
    try:
        V = FreeCAD.Vector
        FreeCADGui.getMainWindow().showMaximized()
        doc = FreeCAD.newDocument("SketchEditDepthRange")
        box = doc.addObject("Part::Box", "Box")
        box.Length = box.Width = box.Height = 10
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.AttachmentSupport = [(box, "Face5")]
        sk.MapMode = "FlatFace"
        doc.recompute()
        import Part

        sk.addGeometry(Part.LineSegment(V(1, 1, 0), V(8, 1, 0)), False)
        doc.recompute()
        FreeCADGui.activeDocument().setEdit(sk)
        settle(2.5)
        view = FreeCADGui.activeDocument().activeView()
        state.update(doc=doc, sk=sk, view=view)
        QtCore.QTimer.singleShot(200, probe)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
        finish()


def probe():
    try:
        view, sk, doc = state["view"], state["sk"], state["doc"]
        diag = doc.getObject("Box").Shape.BoundBox.DiagonalLength
        note("INFO box diagonal %.3f" % diag)

        for kind in ("Orthographic", "Perspective"):
            view.setCameraType(kind)
            view.viewIsometric()
            settle(0.5)
            view.fitAll()
            settle(0.8)
            near, far = planes(view)
            note("INFO isometric %s: near %.6g far %.6g" % (kind, near, far))
            limit = (10 if kind == "Perspective" else 5) * diag
            ok = (far - near) <= limit
            if kind == "Perspective":
                ok = ok and near > 0
            check("1. isometric %s: near and far within a few times the box" % kind, ok,
                  (near, far, "range %.6g, limit %.6g" % (far - near, limit)))

        view.setCameraType("Orthographic")
        view.viewIsometric()
        settle(0.5)
        view.fitAll()
        settle(0.8)
        cam = view.getCameraNode()
        cam.height.setValue(cam.height.getValue() * 20)
        settle(0.8)
        near, far = planes(view)
        found = axis_reaches(view, sk, "ortho-zoomed-out")
        note("INFO isometric orthographic zoomed out: near %.6g far %.6g, axis %s"
             % (near, far, found))
        check("2. isometric orthographic, zoomed out: the horizontal axis is drawn near "
              "the screen's edge on both sides",
              len(found) == 2 and all(f[3] for f in found), found)

        view.setCameraType("Perspective")
        view.viewIsometric()
        settle(0.5)
        view.fitAll()
        settle(0.8)
        # tip the view until it looks along the sketch plane, 5 degrees above it
        cam = view.getCameraNode()
        target = sk.Placement.Base
        dist = 5 * diag
        rot = FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), 85)
        view.setCameraOrientation(rot.Q)
        d = rot.multVec(FreeCAD.Vector(0, 0, 1))
        pos = target + d * dist
        cam.position.setValue(pos.x, pos.y, pos.z)
        settle(0.8)
        near, far = planes(view)
        found = axis_reaches(view, sk, "persp-horizon")
        note("INFO perspective near the horizon: near %.6g far %.6g, axis %s"
             % (near, far, found))
        check("3. perspective near the horizon: near and far finite, near above zero and "
              "closer than the sketch",
              0 < near < dist and math.isfinite(far) and far > near and far < 1e8,
              (near, far, "sketch at %.4g" % dist))
        check("3. perspective near the horizon: the horizontal axis is drawn near the "
              "screen's edge on both sides",
              len(found) == 2 and all(f[3] for f in found), found)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        FreeCADGui.activeDocument().resetEdit()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
