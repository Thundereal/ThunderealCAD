"""Enter closes a value's box in the view, and the wheel steps the value (1110).

The user, 2026-12-25: "in partdesign on view edit, after clicking a label, an
edit box appear to let user enter value. after change, user click enter, the
value is applied but the edit box is still there. I would expect the edit box
to close. Also add support for mouse wheel like a spin box with step be the
same as drag stepping".

A Pad, Length 10.3, in edit, the drag's step pinned at 2 mm. Claims:
  - a click on the length's label, 12, Enter: Length is 12, the box closed, one
    undo step, the length still the active value: 15 typed opens the box again;
  - Enter held down does not open it again;
  - what is no value, and Enter: the box stays, Length is as it was; Escape;
  - a value out of the range, and Enter: the box stays;
  - Tab: written, closed, as before;
  - the wheel over the open box: from 10.3 one notch up is 12, the model with it
    while the box is open, then 14, the pointer standing still though the box
    goes with the length's handle; down from 10.3 is 10, then 8; with Shift held
    0.2 at a time; the camera stands still;
  - eight notches at once: Length on by eight steps, the pad recomputed once or
    twice, not eight times;
  - a track pad's 30 of 120 four times: one step, and none before the fourth;
  - Enter after the wheel: one undo step for all of it, taken back by one undo;
  - Escape after the wheel: the length the box opened with, no undo step;
  - the drag's settings hold: "Snap to the step" off, a tenth of the step on
    from where it is; "Disable recompute while dragging", the model at Enter;
  - the wheel beside the box is the view's: it zooms, Length is as it was.
A Fillet, whose step the panel holds itself: the wheel, Escape: its radius is back
and there is no undo step; the wheel, Enter: one.
"""
import os

_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "on-view-step-label.py"), encoding="utf-8").read()
# the helpers of the step label's test: the labels found, clicked and typed in
exec(compile(_src[: _src.index("def dragger_at(")], "on-view-step-label.py", "exec"))

DOC = "OnViewBoxWheel"


class Counter:
    """How often an object was recomputed"""

    def __init__(self):
        self.seen = {}

    def slotRecomputedObject(self, obj):
        self.seen[obj.Name] = self.seen.get(obj.Name, 0) + 1


def value_label(title):
    """The world point of the label "Length 10.3 mm" shown in the view, or None"""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setName(coin.SbName("OnViewRoot"))
    search.setInterest(coin.SoSearchAction.FIRST)
    search.apply(view().getAuxSceneGraph())
    path = search.getPath()
    if not path:
        return None
    labels = coin.SoSearchAction()
    labels.setType(coin.SoType.fromName("SoDatumLabel"))
    labels.setInterest(coin.SoSearchAction.ALL)
    labels.setSearchingAll(True)
    labels.apply(path.getTail())
    for p in labels.getPaths():
        node = p.getTail()
        text = field_text(node, "string").strip().strip('"')
        if field_text(node, "datumtype") == "TEXT" and text.startswith(title):
            return anchored_point(p.getNodeFromTail(1))
    return None


def click_value(title):
    """The value made active by Tab if it is not, its label clicked: its box"""
    # a longer pad's handle, and the label by it, may be out of the view
    FreeCADGui.SendMsgToActiveView("ViewFit")
    pump(20)
    at = value_label(title)
    for _ in range(4):  # as many as a pad shows: its length, taper and tolerance
        if at is not None:
            break
        key(Qt.Key_Tab)
        pump(20)
        at = value_label(title)
    if at is None:
        return None
    win, p = mw().windowHandle(), to_window(*view().getPointOnViewport(at))
    QtTest.QTest.mouseMove(win, p)
    pump(10)
    QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(5)
    QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(30)
    return open_box()


def wheel(at, delta, modifiers=Qt.NoModifier):
    """The wheel turned with the pointer at a place of the window: sent to the
    widget there, over the 3D view to the viewer, whose surface takes none
    from a script (overlay-pass-through.py)"""
    at = mw().mapToGlobal(at)
    under = QtWidgets.QApplication.widgetAt(at)
    if under is not None and under.metaObject().className() == "QOpenGLWidget":
        while under is not None and "View3DInventorViewer" not in under.metaObject().className():
            under = under.parentWidget()
    if under is None:
        note("INFO no widget at %s for the wheel" % at)
        return
    ev = QtGui.QWheelEvent(QtCore.QPointF(under.mapFromGlobal(at)), QtCore.QPointF(at),
                           QtCore.QPoint(), QtCore.QPoint(0, delta), Qt.NoButton, modifiers,
                           Qt.NoScrollPhase, False)
    QtWidgets.QApplication.sendEvent(under, ev)


def over(box):
    return box.mapTo(mw(), box.rect().center())


def camera():
    cam = view().getCameraNode()
    return (round(cam.height.getValue(), 6) if hasattr(cam, "height") else 0,
            tuple(round(c, 5) for c in cam.position.getValue().getValue()))


def typed(box, text, k=Qt.Key_Return):
    box.selectAll()
    QtTest.QTest.keyClicks(box, text)
    pump(5)
    real_key(box, k)
    pump(40)


def close(a, b):
    return abs(a - b) < 1e-6


def pad_claims(doc, pad):
    def length():
        return pad.Length.Value

    def steps():
        return len(doc.UndoNames)

    def fresh(value=10.3):
        """The box closed and the length as at first"""
        b = open_box()
        if b is not None:
            real_key(b, Qt.Key_Escape)
        if not close(length(), value):
            typed(click_value("Length"), str(value))
        pump(20)

    box = click_value("Length")
    if not check("a click on the length's label opens its box", box is not None):
        return
    n = steps()
    typed(box, "12")
    check("12, Enter: Length is 12", close(length(), 12), length())
    check("... the box is closed", open_box() is None, open_box())
    check("... one undo step", steps() == n + 1, (n, steps(), doc.UndoNames[:3]))
    key(Qt.Key_1)
    box = open_box()
    check("... the length is still the active value: a digit opens the box", box is not None)
    if box is not None:
        QtTest.QTest.keyClicks(box, "5")
        pump(5)
        QtTest.QTest.keyPress(box, Qt.Key_Return)
        pump(20)
        for _ in range(4):
            to = QtWidgets.QApplication.focusWidget() or viewer_widget()
            for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress):
                QtWidgets.QApplication.sendEvent(
                    to, QtGui.QKeyEvent(kind, Qt.Key_Return, Qt.NoModifier, "\r", True))
            pump(5)
        check("Enter held down: Length is 15, and the box stays closed",
              close(length(), 15) and open_box() is None, (length(), open_box()))
        QtTest.QTest.keyRelease(QtWidgets.QApplication.focusWidget() or viewer_widget(),
                                Qt.Key_Return)
        pump(10)

    box = click_value("Length")
    typed(box, "1 kg")
    check("what is no length, Enter: the box stays, Length as it was",
          open_box() is not None and close(length(), 15), (open_box(), length()))
    fresh()
    box = click_value("Length")
    typed(box, "14", Qt.Key_Tab)
    check("14, Tab: Length is 14, the box closed", close(length(), 14) and open_box() is None,
          (length(), open_box()))

    fresh()
    n = steps()
    box = click_value("Length")
    if box is None:
        note("ABORT no box for the wheel")
        return
    cam = camera()
    at = over(box)
    wheel(at, 120)
    pump(20)
    check("a notch up from 10.3 with the step at 2: 12, in the model too, the box open",
          close(length(), 12) and open_box() is not None, (length(), open_box(), box.text()))
    wheel(at, 120)
    pump(20)
    check("... and one more: 14", close(length(), 14), length())
    check("... the view stands still", camera() == cam, (cam, camera()))
    real_key(box, Qt.Key_Return)
    pump(40)
    check("Enter after the wheel: Length is 14, the box closed, one undo step",
          close(length(), 14) and open_box() is None and steps() == n + 1,
          (length(), open_box(), n, steps()))
    FreeCADGui.runCommand("Std_Undo")
    pump(60)
    check("... one undo takes all of it back", close(length(), 10.3), length())

    box = click_value("Length")
    n = steps()
    at = over(box)
    wheel(at, -120)
    pump(20)
    first = length()
    wheel(at, -120)
    pump(20)
    check("a notch down from 10.3: 10, then 8", close(first, 10) and close(length(), 8),
          (first, length()))
    wheel(at, 120, Qt.ShiftModifier)
    pump(20)
    check("with Shift held a tenth of the step: 8.2", close(length(), 8.2), length())
    real_key(box, Qt.Key_Escape)
    pump(60)
    check("Escape after the wheel: Length is 10.3 again, the box closed, no undo step",
          close(length(), 10.3) and open_box() is None and steps() == n,
          (length(), open_box(), n, steps(), doc.UndoNames[:3]))

    fresh(10)
    box = click_value("Length")
    at = over(box)
    count = Counter()
    FreeCAD.addDocumentObserver(count)
    for _ in range(8):
        wheel(at, 120)
    pump(40)
    FreeCAD.removeDocumentObserver(count)
    check("eight notches at once: 26, the pad recomputed for the last of them",
          close(length(), 26) and 1 <= count.seen.get("Pad", 0) <= 2, (length(), count.seen))
    for _ in range(3):
        wheel(at, -30)
    pump(20)
    check("three quarters of a notch, as a track pad sends it: nothing yet",
          close(length(), 26), length())
    wheel(at, -30)
    pump(20)
    check("... the fourth: one step", close(length(), 24), length())
    real_key(box, Qt.Key_Return)
    pump(40)

    gizmos().SetBool("EnableCoarseSnap", False)
    box = click_value("Length")
    wheel(over(box), 120)
    pump(20)
    check("'Snap to the step' off: a tenth of the step on, 24.2", close(length(), 24.2), length())
    real_key(box, Qt.Key_Escape)
    pump(40)
    gizmos().SetBool("EnableCoarseSnap", True)
    gizmos().SetBool("DelayedGizmoUpdate", True)
    box = click_value("Length")
    wheel(over(box), 120)
    pump(30)
    held = length()
    real_key(box, Qt.Key_Return)
    pump(40)
    check("'Disable recompute while dragging' on: 26 with Enter, not before",
          close(held, 24) and close(length(), 26), (held, length()))
    gizmos().SetBool("DelayedGizmoUpdate", False)

    box = click_value("Length")
    cam, was = camera(), length()
    beside = over(box) + QtCore.QPoint(0, 120)
    wheel(beside, 120)
    pump(40)
    check("beside the box the wheel is the view's: it zooms, Length as it was",
          camera() != cam and close(length(), was), (cam, camera(), length()))
    b = open_box()
    if b is not None:
        real_key(b, Qt.Key_Escape)
        pump(20)


def fillet_claims(doc, fillet):
    def radius():
        return fillet.Radius.Value

    box = click_value("Radius")
    if not check("the fillet's box opens", box is not None):
        return
    n = len(doc.UndoNames)
    wheel(over(box), 120)
    pump(40)
    check("fillet: a notch up from 1: 2", close(radius(), 2), radius())
    real_key(box, Qt.Key_Escape)
    pump(80)
    check("... Escape: 1 again, no undo step",
          close(radius(), 1) and len(doc.UndoNames) == n and open_box() is None,
          (radius(), n, len(doc.UndoNames), doc.UndoNames[:3]))
    box = click_value("Radius")
    if check("... its box opens again", box is not None):
        wheel(over(box), 120)
        pump(40)
        real_key(box, Qt.Key_Return)
        pump(80)
        check("... the wheel, Enter: 2, one undo step",
              close(radius(), 2) and len(doc.UndoNames) == n + 1 and open_box() is None,
              (radius(), n, len(doc.UndoNames), open_box()))


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        gizmos().SetFloat("LinearDragStep", 2.0)
        mw().activateWindow()
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        body = doc.addObject("PartDesign::Body", "Body")
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        p = [V(0, 0), V(10, 0), V(10, 10), V(0, 10)]
        for i in range(4):
            sketch.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]), False)
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        pad.Length = 10.3
        doc.recompute()
        FreeCADGui.ActiveDocument.ActiveView.viewIsometric()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        pump()
        gdoc = FreeCADGui.getDocument(DOC)
        gdoc.setEdit(pad, 0)
        pump(80)
        pad_claims(doc, pad)
        gdoc.resetEdit()
        pump(40)
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (pad, ["Edge1"])
        fillet.Radius = 1
        doc.recompute()
        gdoc.setEdit(fillet, 0)
        pump(80)
        fillet_claims(doc, fillet)
        gdoc.resetEdit()
        pump(40)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    note("DONE")
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
