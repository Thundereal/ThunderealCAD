"""A recompute failing under a handle's drag does not move the view.

What the user's words are, apart from our readings: docs/HandsOnQueue.md
entry 143, the reporter verbatim: "when dragging if recompute fails for
that dragging fillet, change cursor to stop sign" -- the stop sign is the
in-drag signal of a failing recompute. Not said by the user, and ours: that
the Report view is not popped while a handle is dragged.

Found on the Mac mini: a Pad's length arrow dragged through its failing zero
("Length too small") -- the error popped the Report view (its
ShowReportViewOnError, on by default), its dock took room, and the 3D view
shrank under a pointer that had not moved (866x311 -> 866x300), the model
with it.

Now while a handle is dragged the error is written but the pop held
(Gui::DragInProgress); once the drag has ended the pop comes if the edited
object is still in error.

The Pad's failing value is a RANGE here, not that zero: a pad tapered -30
deg on its 10 mm square fails for every length past 5 cot 30 = 8.66 mm
("makeOffset2D: offset result has no wires"), and its arrow is dragged up
from 5 to 12, every move past 8.66 a failing one. The zero is a single
value a move writes only if its pixel lands within half the panel's decimal
of it, and Windows' did not (dwin's trace, 2026-11-29: 0.1 written where the
mini's pixel wrote 0.0) -- the leg had nothing to fail there. What it tests
does not need the zero; the drag through it, and the turn, stay with
drag-measures-the-pointer and pad-drag-reverse.

Claims:
  - a tapered Pad dragged into the lengths it fails at, the Report view tabbed behind
    the Python console, and again with it hidden: the view's size and
    place the same at every move; the error written in the Report view;
    the length arrow shown and the stop-sign cursor up at the failing move
    (both so before this change too); after the release (the pad working
    again, the error no longer standing) the Report view not popped;
  - a fillet beside a missing edge (in error throughout) with one of its
    working edges dragged: no pop during the drag, the view the same; after
    the release, the error standing, the Report view popped -- with the
    notification area's bubbles off. With them on (register 640, and 491's
    case: an error mid-drag), the error comes up in a bubble and the Report
    view is not popped, in the drag or after it.
"""
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets
from PySide.QtCore import Qt

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "DragKeepsTheView"
# The pad's taper, and the length past which it fails: its 10 mm square
# narrows to nothing at 5 cot 30 deg
TAPER = -30.0
FAILS_PAST = 5.0 / math.tan(math.radians(30.0))

state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def view():
    return FreeCADGui.getDocument(DOC).ActiveView


def viewer_widget():
    return view().graphicsView()


def to_window(x, y):
    width, height = view().getSize()
    w = viewer_widget()
    local = QtCore.QPoint(int(round(x)), int(round(height - 1 - y)))
    g = w.viewport().mapToGlobal(local) if hasattr(w, "viewport") else w.mapToGlobal(local)
    return mw().mapFromGlobal(g)


def view_place():
    w = viewer_widget()
    vp = w.viewport() if hasattr(w, "viewport") else w
    g = vp.mapToGlobal(QtCore.QPoint(0, 0))
    return tuple(view().getSize()) + (g.x(), g.y())


def dragger_at(x, y):
    from pivy import coin

    rm = view().getViewer().getSoRenderManager()
    action = coin.SoRayPickAction(rm.getViewportRegion())
    action.setPoint(coin.SbVec2s(int(x), int(y)))
    action.setRadius(1)
    action.apply(rm.getSceneGraph())
    picked = action.getPickedPoint()
    if picked is None:
        return False
    path = picked.getPath()
    return any(path.getNode(i).getTypeId().getName().getString().endswith("LinearDraggerContainer")
               for i in range(path.getLength()))


def length_arrow_shown():
    """Whether a length arrow is shown: a linear dragger of the edit's,
    visible. Asked of the gizmo rather than picked at pixels: on the tapered
    pad the arrow stands on a small top face, and a pick along the axis
    missed it where it was drawn (the mini, 2026-11-29)"""
    from pivy import coin

    root = view().getViewer().getSoRenderManager().getSceneGraph()
    search = coin.SoSearchAction()
    search.setType(coin.SoType.fromName("SoLinearDraggerContainer"))
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(root)
    for path in search.getPaths():
        value = path.getTail().getField("visible").get()
        if (value.getString() if hasattr(value, "getString") else str(value)) in ("TRUE", "1"):
            return True
    return False


def arrow_on_axis(z_from, z_to):
    """A pixel of a length arrow on the pad's axis between z_from and z_to"""
    z = z_from
    while z <= z_to:
        x, y = view().getPointOnViewport(FreeCAD.Vector(5, 5, z))
        for dx in (0, -1, 1, -2, 2):
            if dragger_at(x + dx, y):
                return (x + dx, y)
        z += 0.25
    return None


def axis_point_under(pixel):
    best = None
    z = -20.0
    while z <= 30.0:
        x, y = view().getPointOnViewport(FreeCAD.Vector(5, 5, z))
        d = (x - pixel[0]) ** 2 + (y - pixel[1]) ** 2
        if best is None or d < best[0]:
            best = (d, z)
        z += 0.01
    return best[1]


def docks():
    return {d.objectName(): d for d in mw().findChildren(QtWidgets.QDockWidget)}


def report_up():
    """The Report view's dock shown and, tabbed with others, its tab the one
    up"""
    d = docks().get("Report view")
    if not (d and d.isVisible()):
        return False
    title = d.windowTitle()
    for bar in mw().findChildren(QtWidgets.QTabBar):
        titles = [bar.tabText(i) for i in range(bar.count())]
        if title in titles and bar.isVisible():
            return bar.tabText(bar.currentIndex()) == title
    return True


def report_text():
    d = docks().get("Report view")
    if not d:
        return ""
    for w in d.findChildren(QtWidgets.QTextEdit):
        return w.toPlainText()
    return ""


def set_report(how):
    """'behind': tabbed behind the Python console; 'hidden': not shown"""
    ds = docks()
    report, console = ds["Report view"], ds["Python console"]
    if how == "behind":
        console.show()
        report.show()
        mw().tabifyDockWidget(console, report)
        pump(10)
        # the console's tab the one up: through the tab bar the docks share
        for bar in mw().findChildren(QtWidgets.QTabBar):
            for i in range(bar.count()):
                if bar.tabText(i) == console.windowTitle():
                    bar.setCurrentIndex(i)
        console.raise_()
    else:
        report.hide()
    pump(30)
    note("INFO the Report view set %s: up %s" % (how, report_up()))


class Failures:
    def __init__(self, name):
        self.name = name
        self.count = 0
        # The stop sign as it stands right after the first failing
        # recompute: TaskFeatureParameters::updateFailCursor sets it when
        # that recompute returns, and the drag then writes the last working
        # value back, whose recompute -- an interval later -- takes the sign
        # down again. Read at the next move, it could already be gone (dwin,
        # Windows, 1 run in 20: "'cursor': None ... 'pad in error': False").
        # A zero-delay timer from here fires after the recompute's caller
        # has returned and before the write-back's recompute.
        self.seen = None

    def slotRecomputedObject(self, obj):
        if obj.Name == self.name and not obj.isValid():
            self.count += 1
            if self.seen is None:
                self.seen = {}
                QtCore.QTimer.singleShot(0, lambda: self.look(obj))

    def look(self, obj):
        cursor = QtWidgets.QApplication.overrideCursor()
        self.seen = {
            "cursor": cursor.shape() if cursor is not None else None,
            "left down": bool(QtWidgets.QApplication.mouseButtons() & Qt.LeftButton),
            "pad in error": not obj.isValid(),
        }

    def rest(self, before, seconds=4.0):
        """The pointer still on a failing value: wait for a recompute of it
        to fail. The throttle recomputes a drag once an interval
        (EditRecomputeWait), not at each value, and a box whose moves pass
        the failing value inside one interval never recomputed it (Windows,
        2026-11-28): the test rests until one is seen, not assumes it"""
        end = time.monotonic() + seconds
        while self.count <= before and time.monotonic() < end:
            pump(2)
        return self.count > before


def pad_leg(how):
    doc = FreeCAD.newDocument(DOC)
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    pts = [FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(10, 0, 0),
           FreeCAD.Vector(10, 10, 0), FreeCAD.Vector(0, 10, 0)]
    sk.addGeometry([Part.LineSegment(pts[i], pts[(i + 1) % 4]) for i in range(4)], False)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sk
    pad.Length = 5
    pad.TaperAngle = TAPER
    doc.recompute()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    FreeCADGui.activeDocument().activeView().viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    pump()
    gdoc = FreeCADGui.getDocument(DOC)
    gdoc.setEdit(pad, 0)
    pump(100)
    FreeCADGui.SendMsgToActiveView("ViewFit")
    pump(40)
    set_report(how)
    # room above the pad for the drag up to 12 and its arrow: fitted to the
    # pad of 5, the arrow at the failing lengths was past the view's top
    view().getCameraNode().scaleHeight(1.8)
    pump(20)
    what = "a tapered Pad, the Report view %s" % (
        "behind the console" if how == "behind" else "hidden")
    arrow = arrow_on_axis(5.5, 15.0)
    if not check("%s: the length arrow is found" % what, arrow is not None):
        return
    z0 = axis_point_under(arrow)
    failures = Failures("Pad")
    FreeCAD.addDocumentObserver(failures)
    win = mw().windowHandle()
    places = []
    at_failure = None
    rested = None
    try:
        p = to_window(*arrow)
        QtTest.QTest.mouseMove(win, p)
        pump(5)
        QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, p)
        pump(5)
        q = p
        places.append(view_place())
        for k in range(1, 15):
            x, y = view().getPointOnViewport(FreeCAD.Vector(5, 5, z0 + 0.5 * k))
            q = to_window(x, y)
            before = failures.count
            QtTest.QTest.mouseMove(win, q)
            pump(8)
            if rested is None and 5.0 + 0.5 * k > FAILS_PAST and failures.count == before:
                # the first move past the length the taper allows: rest
                # there for its recompute, which fails at any length past it
                rested = failures.rest(before)
            places.append(view_place())
            if at_failure is None and failures.count > before:
                cursor = QtWidgets.QApplication.overrideCursor()
                pump(2)  # the zero-delay read of Failures.look, if not yet
                at_failure = {
                    "move": k,
                    "arrow": length_arrow_shown(),
                    # at the failing recompute itself (Failures.seen), not
                    # at this later move
                    "cursor": (failures.seen or {}).get(
                        "cursor", cursor.shape() if cursor is not None else None),
                    "at the move": cursor.shape() if cursor is not None else None,
                    "report up": report_up(),
                }
                if at_failure["cursor"] is None:
                    # What TaskFeatureParameters::updateFailCursor decides
                    # the stop sign by, read at the move it is missing at:
                    # the left button down as Qt has it, and the Pad in
                    # error. Missing 3 of 6 on Windows with the camera
                    # animation off (dwin, 2026-11-30) and never with it on;
                    # by reading nothing in that path looks at the
                    # animation, so the run is to say which of these was
                    # not so.
                    buttons = QtWidgets.QApplication.mouseButtons()
                    at_failure["left down"] = bool(buttons & Qt.LeftButton)
                    at_failure["pad in error"] = not pad.isValid()
                    at_failure["failures"] = failures.count
                    at_failure["at the recompute"] = failures.seen
        pump(30)
        QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, q)
        pump(250)   # past the pop's wait for the release's recompute
    finally:
        FreeCAD.removeDocumentObserver(failures)
    note("INFO %s: the view's size and place %s; at the failing move %s; ended Reversed %s %s"
         % (what, sorted(set(places)), at_failure, pad.Reversed, pad.Length))
    check("%s: a recompute failed in the drag (rested past the taper's bound up to 4 s)" % what,
          failures.count >= 1, (failures.count, rested))
    check("%s: the view's size and place the same at every move" % what,
          len(set(places)) == 1, sorted(set(places)))
    check("%s: the error written in the Report view" % what,
          "offset result has no wires" in report_text(), report_text()[-200:])
    if at_failure is not None:
        check("%s: the length arrow shown at the failing move" % what, at_failure["arrow"],
              at_failure)
        check("%s: the stop-sign cursor up at the failing move" % what,
              at_failure["cursor"] == Qt.ForbiddenCursor, at_failure)
        check("%s: the Report view not popped in the drag" % what, not at_failure["report up"],
              at_failure)
    check("%s: after the release, the pad working, the Report view not popped" % what,
          pad.isValid() and not report_up(), (pad.State, report_up()))
    gdoc.resetEdit()
    pump(40)
    FreeCAD.closeDocument(DOC)
    pump(20)


def wedge_edges(wedge):
    shape = wedge.Shape
    top = bottom = None
    for i, e in enumerate(shape.Edges):
        ends = e.Vertexes
        if len(ends) != 2:
            continue
        if (all(abs(v.Point.y - shape.BoundBox.YMax) < 1e-7 for v in ends)
                and all(abs(v.Point.z - wedge.Z2min.Value) < 1e-7 for v in ends)):
            top = "Edge%d" % (i + 1)
        if (all(abs(v.Point.y - shape.BoundBox.YMin) < 1e-7 for v in ends)
                and all(abs(v.Point.z - wedge.Zmin.Value) < 1e-7 for v in ends)):
            bottom = "Edge%d" % (i + 1)
    return top, bottom


def bubble_up():
    return any(w.objectName() == "NotificationBox_label" and w.isVisible()
               for w in QtWidgets.QApplication.allWidgets())


def fillet_leg(bubbles):
    """A fillet in error throughout (its other edge missing): the error
    stands after the release, and the pop comes then"""
    doc = FreeCAD.newDocument(DOC)
    body = doc.addObject("PartDesign::Body", "Body")
    wedge = body.newObject("PartDesign::AdditiveWedge", "Wedge")
    doc.recompute()
    top, bottom = wedge_edges(wedge)
    bottom_edge = wedge.Shape.getElement(bottom)
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (wedge, [top, bottom])
    fillet.Radius = 2.0
    fillet.Segments = [(top, [(0.0, 1.0), (1.0, 1.5)])]
    doc.recompute()
    wedge.X2min = 5
    wedge.X2max = 5
    doc.recompute()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    FreeCADGui.activeDocument().activeView().viewIsometric()
    pump()
    gdoc = FreeCADGui.getDocument(DOC)
    gdoc.setEdit(fillet, 0)
    pump(80)
    area = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/NotificationArea")
    area.SetBool("NonIntrusiveNotificationsEnabled", bubbles)
    # the bubbles shown whether or not the rig's window is the active one
    area.SetBool("PreventNonIntrusiveNotificationsWhenWindowNotActive", False)
    area.SetBool("HideNonIntrusiveNotificationsWhenWindowDeactivated", False)
    set_report("hidden")
    what = "a fillet beside a missing edge, the Report view hidden, bubbles %s" % (
        "on" if bubbles else "off")
    middle = bottom_edge.valueAt((bottom_edge.FirstParameter + bottom_edge.LastParameter) / 2)
    cx, cy = view().getPointOnViewport(middle)
    arrow = None
    for r in range(0, 70, 2):
        for dx in range(-r, r + 1, 2):
            for dy in ((-r, r) if abs(dx) != r else range(-r, r + 1, 2)):
                if arrow is None and dragger_at(cx + dx, cy + dy):
                    arrow = (cx + dx, cy + dy)
        if arrow is not None:
            break
    if not check("%s: the bottom edge's arrow is found" % what, arrow is not None):
        return
    check("%s: the fillet in error before the drag" % what, not fillet.isValid(), fillet.State)
    win = mw().windowHandle()
    places = []
    up_in_drag = False
    bubbled = False
    dx, dy = cx - arrow[0], cy - arrow[1]
    length = max(1.0, (dx * dx + dy * dy) ** 0.5)
    p = to_window(*arrow)
    QtTest.QTest.mouseMove(win, p)
    pump(5)
    QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(5)
    q = p
    places.append(view_place())
    failures = Failures("Fillet")
    FreeCAD.addDocumentObserver(failures)
    try:
        for k in range(1, 7):
            q = to_window(arrow[0] + dx / length * 2 * k, arrow[1] + dy / length * 2 * k)
            QtTest.QTest.mouseMove(win, q)
            pump(20)
            places.append(view_place())
            up_in_drag = up_in_drag or report_up()
            bubbled = bubbled or bubble_up()
        # in error throughout: a recompute in the drag fails, which is what
        # would pop the Report view -- rested for, not assumed (Failures.rest)
        rested = failures.count > 0 or failures.rest(0)
        places.append(view_place())
        up_in_drag = up_in_drag or report_up()
        pump(60)
        QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, q)
        for _ in range(25):
            pump(10)
            bubbled = bubbled or bubble_up()
    finally:
        FreeCAD.removeDocumentObserver(failures)
    check("%s: a recompute failed in the drag (rested for it up to 4 s)" % what, rested,
          failures.count)
    note("INFO %s: radius after %s; the view %s; the Report view up in the drag %s, after %s"
         % (what, fillet.Radius, sorted(set(places)), up_in_drag, report_up()))
    check("%s: the Report view not popped in the drag" % what, not up_in_drag)
    check("%s: the view's size and place the same in the drag" % what, len(set(places)) == 1,
          sorted(set(places)))
    if bubbles:
        check("%s: the error came up in a bubble" % what, bubbled)
        check("%s: after the release, the error standing, the Report view not popped" % what,
              not fillet.isValid() and not report_up(), (fillet.State, report_up()))
    else:
        check("%s: after the release, the error standing, the Report view popped" % what,
              not fillet.isValid() and report_up(), (fillet.State, report_up()))
    gdoc.resetEdit()
    pump(40)
    FreeCAD.closeDocument(DOC)
    pump(20)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/OutputWindow").SetBool(
            "checkShowReportViewOnError", True)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Gui/Gizmos").SetBool(
            "EnableCoarseSnap", False)
        mw().activateWindow()
        # hidden first, on the rig's layout as it comes: the Report view
        # shown by a pop then takes room of its own
        pad_leg("hidden")
        pad_leg("behind")
        fillet_leg(bubbles=False)
        fillet_leg(bubbles=True)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
            pump()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
