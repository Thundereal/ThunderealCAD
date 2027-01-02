"""A fillet's default radius is shown beside its active arrow and typed there.

docs/HandsOnQueue.md entry 117, docs/OnViewValueEditing.md section 4 step 1:
the default radius's label beside its active arrow (entry 241; it was always
at the top middle of the view), at the top middle while an expression
drives it; its arrow
the handle that takes typing once active (made so by Tab or a click on it);
keys while it is active -- a digit opens its label with that digit, Enter
opens it with the value selected, Escape leaves no handle active; a click on
the label opens it too. In the open label (entry 136, the reporter 10:13, and
the user, 2026-12-25, register 1110): Enter commits and closes it, Escape drops
what was typed and closes it, Tab commits and closes it, the focus going
elsewhere commits and closes it.

A 10 mm PartDesign box, a fillet on Edge1 at 1 mm, in edit. Claims:
  - no label while no value is active; Tab: one label of the text-only kind
    reading "Radius 1 mm", not at the top middle of the view;
  - 3 and Enter: Radius is 3 mm, the label closed, the handle still active;
  - 8 typed, then Escape: Radius stays 3 mm, the label closed and reading so;
  - Enter (the handle still active), 2.5 and Tab: Radius is 2.5 mm, the label
    closed;
  - 9 then Escape in the label: Radius stays 2.5 mm, still in edit;
  - Escape, then 7: no box opens and Radius stays 2.5 mm;
  - Tab, a click on the label, 4 and Enter: Radius is 4 mm; 5 typed and the focus
    taken away: Radius is 5 mm, the label closed;
  - Radius driven by an expression: the label shows it, at the top middle,
    and Tab then 6 opens no box.

Keys go to the viewer widget through QTest, which asks for a shortcut first
(ShortcutOverride) as a real key does; the typed digits go to the box that
has the focus. Runs with QT_QPA_PLATFORM=offscreen; the pointer is moved
inside the FreeCAD window only. With GT_PICTURE set it also saves the view.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide.QtCore import Qt

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import view_ratio, view_to_window  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "FilletRadiusTypedInView"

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


def field_text(node, name):
    value = node.getField(name).get()
    return value.getString() if hasattr(value, "getString") else str(value)


def anchored_point(root):
    """Where a label stands, in world coordinates, from its root (register
    470): its screen anchor -- the AutoZoom node after its transform --
    resolved against the view as it is now; for a label placed by its
    transform, that transform's point"""
    from pivy import coin

    transform = None
    for i in range(root.getNumChildren()):
        child = root.getChild(i)
        if transform is None and child.isOfType(coin.SoTransform.getClassTypeId()):
            transform = child
            continue
        field = child.getField("anchor") if transform is not None else None
        if field is None:
            continue
        kind = str(field.get()).strip()
        if kind == "PIXEL":
            v = child.getField("anchorPixel").getValue()
            px = (v[0], v[1])
            height = view().getSize()[1]
            x, y = int(round(px[0])), int(round(height - 1 - px[1]))
        elif kind == "POINT":
            v = child.getField("anchorPoint").getValue()
            pt = (v[0], v[1], v[2])
            v = child.getField("anchorOffset").getValue()
            off = (v[0], v[1])
            sx, sy = view().getPointOnViewport(FreeCAD.Vector(*pt))[:2]
            x, y = int(round(sx + off[0])), int(round(sy + off[1]))
        else:
            break
        return view().getPoint(x, y)
    if transform is not None:
        return FreeCAD.Vector(*transform.translation.getValue().getValue())
    return None


def text_labels():
    """(text, world point) of each text-only datum label under the on-view
    root, the values' -- not the step label"""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setName(coin.SbName("OnViewRoot"))
    search.setInterest(coin.SoSearchAction.FIRST)
    search.apply(view().getAuxSceneGraph())
    path = search.getPath()
    if not path:
        return []
    root = path.getTail()
    search = coin.SoSearchAction()
    search.setType(coin.SoType.fromName("SoDatumLabel"))
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(root)
    found = []
    for p in search.getPaths():
        label = p.getTail()
        # pivy gives an SbString
        if field_text(label, "datumtype") != "TEXT":
            continue
        text = field_text(label, "string").strip().strip('"')
        # the top row's step label (docs/OnViewValueEditing.md 8.9) is no
        # value's
        if text.startswith("Step "):
            continue
        found.append((text, anchored_point(p.getNodeFromTail(1))))
    return found


def viewer_widget():
    return view().graphicsView()


def real_key(widget, k):
    """Press on `widget`, release to whichever widget has the focus then, as a
    keyboard does: a key that moves the focus is let go somewhere else"""
    QtTest.QTest.keyPress(widget, k, Qt.NoModifier)
    pump(5)
    target = QtWidgets.QApplication.focusWidget() or widget
    QtTest.QTest.keyRelease(target, k, Qt.NoModifier)
    pump(10)


def key(k, text=""):
    real_key(viewer_widget(), k)


def open_box():
    """The label's box, if one is open: a Gui::QuantitySpinBox outside the task panel"""
    focus = QtWidgets.QApplication.focusWidget()
    if focus is not None and focus.metaObject().className() == "Gui::QuantitySpinBox":
        task = focus
        while task is not None and task.metaObject().className() != "Gui::TaskView::TaskView":
            task = task.parentWidget()
        if task is None:
            return focus
    for w in mw().findChildren(QtWidgets.QAbstractSpinBox):
        if not w.isVisible() or w.metaObject().className() != "Gui::QuantitySpinBox":
            continue
        parent = w
        while parent is not None and parent.metaObject().className() != "Gui::TaskView::TaskView":
            parent = parent.parentWidget()
        if parent is None:
            return w
    return None


def type_into_box(text, enter=True):
    box = open_box()
    if box is None:
        return None
    for ch in text:
        QtTest.QTest.keyClicks(box, ch)
    pump(5)
    seen = box.text()
    if enter:
        real_key(box, Qt.Key_Return)
        pump(40)
    return seen


def radius(fillet):
    return round(fillet.Radius.Value, 6)


def label_screen_point(point):
    """Where a label is and the view's size, in points"""
    ratio = view_ratio(view())
    width, height = view().getSize()
    x, y = view().getPointOnViewport(point)
    # Coin counts from the bottom, Qt from the top
    return x / ratio, (height - y) / ratio, width / ratio, height / ratio


def click_label(point):
    win = mw().windowHandle()
    p = view_to_window(view(), *view().getPointOnViewport(point))
    QtTest.QTest.mouseMove(win, p)
    pump(5)
    QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(5)
    QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(40)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        mw().activateWindow()
        doc = FreeCAD.newDocument(DOC)
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length = box.Width = box.Height = 10
        doc.recompute()
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (box, ["Edge1"])
        fillet.Radius = 1
        doc.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        pump()

        gdoc = FreeCADGui.getDocument(DOC)
        gdoc.setEdit(fillet, 0)
        pump(80)
        check("the fillet is in edit", gdoc.getInEdit() is not None)

        # The label beside the active arrow (entry 241): none before Tab
        check("no label while no value is active", not text_labels(), text_labels())

        # Tab makes the radius's handle active; a digit opens its label
        viewer_widget().setFocus()
        pump(5)
        key(Qt.Key_Tab)
        labels = text_labels()
        note("INFO text labels: %s" % [(t, None if p is None else tuple(round(c, 3) for c in p))
                                       for t, p in labels])
        if not check("Tab: one text label in the view", len(labels) == 1, len(labels)):
            return
        text, point = labels[0]
        check("it reads 'Radius 1 mm'", text == "Radius 1 mm", text)
        x, y, width, height = label_screen_point(point)
        check("it stands by the arrow, not at the top middle of the view",
              not (abs(x - width / 2) <= 2 and 10 <= y <= 50), (x, y, width, height))

        if os.environ.get("GT_PICTURE"):
            view().saveRenderDump(os.path.join(OUT, "fillet-in-edit.png"), metadata=False)

        key(Qt.Key_3)
        typed = type_into_box("", enter=True)
        check("Tab, 3, Enter: the label opened with the digit", typed is not None
              and typed.strip().startswith("3"), typed)
        check("and Radius is 3 mm", radius(fillet) == 3.0, radius(fillet))
        check("Enter closes the label", open_box() is None)

        # Typed and not entered: Escape drops it and closes the label
        key(Qt.Key_Return)
        check("the handle is still active: Enter opens it again", open_box() is not None)
        opened = open_box()
        if opened is not None:
            opened.selectAll()
            QtTest.QTest.keyClicks(opened, "8")
            pump(5)
            real_key(opened, Qt.Key_Escape)
            pump(20)
        check("8 then Escape: Radius stays 3 mm, the label closed",
              radius(fillet) == 3.0 and open_box() is None, (radius(fillet), open_box()))
        labels = text_labels()
        check("the label reads 'Radius 3 mm'", labels and labels[0][0] == "Radius 3 mm",
              labels and labels[0][0])

        # Enter with the handle still active: the value selected, replaced;
        # Tab commits and closes
        key(Qt.Key_Return)
        opened = open_box()
        if opened is not None:
            QtTest.QTest.keyClicks(opened, "2.5")
            pump(5)
            real_key(opened, Qt.Key_Tab)
            pump(40)
        check("Enter, 2.5, Tab: Radius is 2.5 mm, the label closed",
              radius(fillet) == 2.5 and open_box() is None, (radius(fillet), open_box()))

        # Still active after a commit: a digit opens the label; Escape in the
        # label restores the value and keeps the handle active
        focus = QtWidgets.QApplication.focusWidget()
        note("INFO focus after the commit: %s" % (focus.metaObject().className() if focus else None))
        key(Qt.Key_9)
        opened = open_box()
        check("after a commit the handle is still active: 9 opens its label",
              opened is not None, opened and opened.text())
        if opened is not None:
            real_key(opened, Qt.Key_Escape)
            pump(20)
        check("Escape in the label: Radius stays 2.5 mm, still in edit",
              radius(fillet) == 2.5 and gdoc.getInEdit() is not None,
              (radius(fillet), gdoc.getInEdit() is not None))
        focus = QtWidgets.QApplication.focusWidget()
        note("INFO focus after Escape in the label: %s"
             % (focus.metaObject().className() if focus else None))

        # Escape: no handle active, a digit opens nothing
        key(Qt.Key_Escape)
        note("INFO after Escape: in edit %s, labels %s" % (gdoc.getInEdit() is not None,
                                                         [t for t, _ in text_labels()]))
        key(Qt.Key_7)
        note("INFO after 7: in edit %s, labels %s" % (gdoc.getInEdit() is not None,
                                                    [t for t, _ in text_labels()]))
        check("Escape, then 7: no box opens", open_box() is None)
        check("and the edit goes on", gdoc.getInEdit() is not None)
        check("and Radius stays 2.5 mm", radius(fillet) == 2.5, radius(fillet))

        # A click on the label opens it: shown once the value is active
        viewer_widget().setFocus()
        pump(5)
        key(Qt.Key_Tab)
        labels = text_labels()
        click_label(labels[0][1])
        typed = type_into_box("4", enter=True)
        check("a click on the label, 4, Enter: Radius is 4 mm", radius(fillet) == 4.0,
              (typed, radius(fillet)))
        key(Qt.Key_Return)
        opened = open_box()
        if opened is not None:
            opened.selectAll()
            QtTest.QTest.keyClicks(opened, "5")
            pump(5)
            viewer_widget().setFocus()
            pump(40)
        check("5 typed, the focus taken away: Radius is 5 mm, the label closed",
              radius(fillet) == 5.0 and open_box() is None, (radius(fillet), open_box()))

        # The other decimal sign (register 1727): the label stays open and says
        # what to write, with Enter, Tab and a click elsewhere alike
        for how in ("Enter", "Tab", "the focus taken away"):
            viewer_widget().setFocus()
            pump(5)
            if open_box() is None:
                key(Qt.Key_Return)
            opened = open_box()
            if not check("%s: a label to type in" % how, opened is not None):
                break
            opened.selectAll()
            QtTest.QTest.keyClicks(opened, "4,5")
            pump(5)
            if how == "the focus taken away":
                viewer_widget().setFocus()
            else:
                real_key(opened, Qt.Key_Return if how == "Enter" else Qt.Key_Tab)
            pump(40)
            hints = [h.text() for h in mw().findChildren(QtWidgets.QLabel, "FieldHint")
                     if h.isVisible()]
            check("4,5 and %s: the label stays open, with the sentence" % how,
                  open_box() is not None and len(hints) == 1 and "4.5" in hints[0], hints)
            check("4,5 and %s: Radius stays 5 mm" % how, radius(fillet) == 5.0, radius(fillet))
            if os.environ.get("GT_PICTURE"):
                mw().grab().save(os.path.join(OUT, "refused-%s.png" % how.split()[0]))
            if open_box() is not None:
                open_box().setFocus()
                real_key(open_box(), Qt.Key_Escape)
                pump(20)
            check("%s, then Escape: closed, Radius 5 mm" % how,
                  open_box() is None and radius(fillet) == 5.0, (open_box(), radius(fillet)))

        # Driven by an expression: shown, not typed
        gdoc.resetEdit()
        pump(40)
        fillet.setExpression("Radius", "1.5 mm")
        doc.recompute()
        gdoc.setEdit(fillet, 0)
        pump(80)
        labels = text_labels()
        check("with an expression the label shows it",
              labels and "=" in labels[0][0] and labels[0][0].startswith("Radius 1.5 mm"),
              labels and labels[0][0])
        if labels and labels[0][1] is not None:
            x, y, width, height = label_screen_point(labels[0][1])
            check("at the top middle: never active, it stands by no arrow",
                  abs(x - width / 2) <= 2 and 10 <= y <= 50, (x, y, width, height))
        viewer_widget().setFocus()
        pump(5)
        key(Qt.Key_Tab)
        key(Qt.Key_6)
        check("Tab, 6: no box opens for a value an expression drives", open_box() is None)
        check("and Radius stays 1.5 mm", radius(fillet) == 1.5, radius(fillet))
        gdoc.resetEdit()
        pump(40)
        check("leaving the edit takes the label away", not text_labels(), text_labels())
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        FreeCADGui.getDocument(DOC).resetEdit()
        pump()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
