"""A drag that fails below zero is held at the last value that worked (register 1260)

A handle's drag past a value that fails goes back to the last that worked, and is held
there while the pointer stays on that side: its further moves write nothing, so nothing
fails again. A drag over the start of a value that turns its feature is the exception,
the turned value is tried. A value that never turns, a tolerance or a taper angle, is
negative itself, and was taken for turned: from 0 every further move was written,
recomputed and failed. For a Pad of 10 x 6:

  - its Tolerance dragged from 0 in one move to a value it can not take, and on the
    same way: one failed recompute, and the value that worked stays;
  - back over 0 the drag follows the pointer again;
  - the same for its taper angle.

  scripts/gui-test.sh tests/gui/failed-drag-held-below-zero.py /tmp/failed-drag-held
"""
import math
import os

_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "pd-tolerance-handle.py"), encoding="utf-8").read()
# its helpers: the handle found and pulled, the panel's field
exec(compile(_src[: _src.index("def run():")], "pd-tolerance-handle.py", "exec"))


class Failed:
    """Counts the pad's recomputes that failed"""

    def __init__(self):
        self.count = 0

    def slotRecomputedObject(self, obj):
        if obj.Name == "Pad" and not obj.isValid():
            self.count += 1


def go(pixels, value):
    """The button pressed at the first pixel, held over the others and let go: after
    each move the value, and how many recomputes had failed"""
    watch = Failed()
    FreeCAD.addDocumentObserver(watch)
    win = mw().windowHandle()
    seen = []
    try:
        p = to_window(*pixels[0])
        QtTest.QTest.mouseMove(win, p)
        pump(8)
        QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, p)
        pump(5)
        for pixel in pixels[1:]:
            p = to_window(*pixel)
            QtTest.QTest.mouseMove(win, p)
            pump(40)
            seen.append((round(value(), 3), watch.count))
        QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, p)
        pump(60)
        QtTest.QTest.mouseMove(win, to_window(5, 5))
        pump(20)
    finally:
        FreeCAD.removeDocumentObserver(watch)
    return seen


def rotation_handle():
    width, height = view().getSize()
    hits = [(x, y) for y in range(0, height, 3) for x in range(0, width, 3)
            if dragger_at(x, y, "RotationDraggerContainer")]
    return hits[len(hits) // 2] if hits else None


def judge(what, pad, seen, back):
    """`seen`: one move to a value that fails, five on, then `back` moves over 0"""
    held = seen[: len(seen) - back]
    note("INFO %s: %s" % (what, seen))
    check("%s: precondition, the first move failed" % what, held[0][1] >= 1, held[0])
    check("%s: held from then on, one failed recompute" % what, held[-1][1] == 1, held)
    check("%s: at the value that worked" % what, all(v == 0 for v, _ in held), held)
    check("%s: back over 0 it follows the pointer again" % what,
          seen[-1][0] > 0 and seen[-1][1] == held[-1][1], seen[-back:])
    check("%s: the pad is one that worked" % what, pad.isValid(), pad.State)


def run():
    doc = FreeCAD.newDocument("Held")
    FreeCADGui.activateWorkbench("PartDesignWorkbench")
    view().setCameraType("Orthographic")
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    rectangle(sk, 0, 0, 10, 6)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sk
    pad.Length = 10
    doc.recompute()
    edit(pad)

    # ---- the tolerance: ten times itself on this profile, and from -3 on it fails ----
    cam = view().getCameraNode()
    cam.height.setValue(110)
    pump(40)
    line = None
    for at, out in ((V(10, 3, 0), V(1, 0, 0)), (V(0, 3, 0), V(-1, 0, 0))):
        x, y = view().getPointOnViewport(at)
        if dragger_at(x, y, "LinearDraggerContainer"):
            line = (at, out)
    if check("the tolerance's handle is on the outline", line is not None):
        at, out = line
        way = [0, -36, -37, -38, -39, -40, -41, 4, 8]
        judge("the tolerance", pad,
              go([view().getPointOnViewport(at + out * d) for d in way], lambda: pad.Fit.Value), 2)
    leave()

    # ---- the taper angle ----
    pad.Fit = 0
    doc.recompute()
    edit(pad)
    view().viewFront()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    pump(20)
    cam = view().getCameraNode()
    cam.height.setValue(40)
    pump(40)
    handle = rotation_handle()
    if check("the taper's handle is found", handle is not None):
        cx, cy = view().getPointOnViewport(V(5, 3, 0))
        dx, dy = handle[0] - cx, handle[1] - cy

        def turned(degrees):
            a = math.radians(degrees)
            return (cx + dx * math.cos(a) - dy * math.sin(a),
                    cy + dx * math.sin(a) + dy * math.cos(a))

        # which way is negative, by a drag that works both ways
        probe = go([turned(0), turned(4)], lambda: pad.TaperAngle.Value)
        sign = -1 if probe[-1][0] > 0 else 1
        doc.undo()
        pump(40)
        note("INFO 4 degrees on the screen: %s; back at %s" % (probe, pad.TaperAngle))
        way = [0, 50, 52, 54, 56, 58, 60, -4, -8]
        judge("the taper", pad, go([turned(sign * d) for d in way],
                                   lambda: pad.TaperAngle.Value), 2)
    leave()


def start():
    try:
        mw().showNormal()
        mw().resize(1200, 850)
        pump(20)
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    finally:
        try:
            for name in list(FreeCAD.listDocuments()):
                FreeCAD.closeDocument(name)
        finally:
            note("DONE")
            QtCore.QTimer.singleShot(500, QtWidgets.QApplication.quit)


QtCore.QTimer.singleShot(1500, start)
