"""What is lit under the pointer and changes there is lit in every picture (register 1253)

The user: "when dragging dimension in edit mode, it dimension color flashing between green
(selected) to cyan (preselection + selection) color". The render backend draws its picture
before the scene is gone through, and only that lit anew what a change had put out: the
first picture after each move had the selection's colour alone.

The screen is read after every turn of the event loop, in the two colours of the preferences,
set far from each other and from everything else. On Windows the window's own grab is read and
never the screen, which is the user's there (window_picture.py). A grab is a picture drawn for
it: so that the first one after a change is not missed, the view draws nothing during the change
and the grab is that first one. Claims, with what is selected shown on top and without:
  - a dimension in edit, selected, the pointer on it, dragged: no picture without the colour
    of what the pointer is over, and it moves;
  - the button up and the pointer gone, no picture has that colour, all the selection's;
  - a box whose length a script sets, the pointer resting on its top: no picture without it.
Accepted, and not claimed against: the box NOT selected, its first picture after the change
may have the new light over the old shape, the shape's own drawing coming a picture later
(register 1255).
Said beside them: the time a move takes.

  scripts/gui-test.sh tests/gui/highlight-in-the-same-picture.py /tmp/highlight-same-picture
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import PMI
import numpy
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navi_cube_box import viewport_point  # noqa: E402
from window_picture import reads_screen, widget_image  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
VIEW.SetUnsigned("SelectionColor", 0x00FF00FF)
VIEW.SetUnsigned("HighlightColor", 0xFF00FFFF)
Qt = QtCore.Qt
V = App.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def port():
    return [w for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget)
            if "View3DInventorViewer" in w.metaObject().className() and w.isVisible()][0]


def pixel(at):
    return QtCore.QPoint(*viewport_point(Gui.ActiveDocument.ActiveView, at,
                                         port().devicePixelRatioF()))


def window(p):
    main = Gui.getMainWindow()
    at = port().mapToGlobal(p)
    QtGui.QCursor.setPos(at)
    return main.windowHandle(), main.mapFromGlobal(at)


def move(p):
    QtTest.QTest.mouseMove(*window(p))


def colours():
    """How many pixels of the 3D view on the screen are in the pointer's colour, and in
    the selection's"""
    image = widget_image(port())
    rows = numpy.frombuffer(image.constBits(), dtype=numpy.uint8)
    rows = rows.reshape(image.height(), image.bytesPerLine())[:, : image.width() * 4]
    b, g, r = (rows[:, i::4].astype(int) for i in (0, 1, 2))
    lit = (r - g > 90) & (b - g > 90)
    picked = (g - r > 90) & (g - b > 90)
    return int(lit.sum()), int(picked.sum())


def lit():
    """The last object of the way to the one the pointer is over"""
    pre = Gui.Selection.getPreselection()
    if not pre or not pre.ObjectName:
        return ""
    names = [n for n in (pre.SubElementNames or [""])[0].split(".")[:-1] if n]
    return names[-1] if names else pre.ObjectName


def light(at, name):
    """The pointer on the point until the object is lit there"""
    for i in range(12):
        move(pixel(at) + QtCore.QPoint(i % 2, 0))
        settle(0.2)
        if lit() == name:
            settle(0.3)
            return True
    return False


def film(change, times):
    """Pictures after each change, the ones without the pointer's colour, the most time one
    change took"""
    seen, dark, took = 0, 0, []
    for i in range(1, times + 1):
        start = time.monotonic()
        if not reads_screen():
            port().setUpdatesEnabled(False)
        change(i)
        if not reads_screen():
            port().setUpdatesEnabled(True)
        for turn in range(6):
            if turn or reads_screen():
                QtWidgets.QApplication.processEvents()
            if turn == 0:
                took.append(time.monotonic() - start)
            seen += 1
            dark += colours()[0] == 0
            time.sleep(0.01)
    return seen, dark, "%.1f ms a change" % (1000 * sorted(took)[len(took) // 2])


def dimension(how):
    doc = App.newDocument("Same")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    doc.recompute()
    group = PMI.getSet(body)
    doc.recompute()
    solid = body.SolidBodies[0]
    faces = ["Face%d" % (i + 1) for i, f in enumerate(solid.Shape.Faces)
             if abs(abs(f.normalAt(0, 0).y) - 1) < 1e-6]
    dim = doc.addObject("PMI::Dimension", "Depth")
    group.addObject(dim)
    dim.Type = "Width"
    dim.References = [(solid, faces)]
    doc.recompute()
    Gui.ActiveDocument.ActiveView.viewTop()
    Gui.SendMsgToActiveView("ViewFit")
    settle(0.5)
    spots = [e.valueAt(0.5 * (e.FirstParameter + e.LastParameter))
             for e in dim.Presentation.Edges]
    at = next((p for p in spots if light(p, "Depth")), None)
    if not check(how + "precondition, the pointer lights the dimension", at is not None):
        App.closeDocument(doc.Name)
        return
    dim.ViewObject.doubleClicked()
    settle(0.5)
    light(at, "Depth")
    w, p = window(pixel(at))
    QtTest.QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.5)
    ready = light(at, "Depth")
    check(how + "precondition, in edit, selected and lit",
          ready and Gui.Control.activeDialog() and colours()[0] > 0
          and [s.Object.Name for s in Gui.Selection.getSelectionEx()] == ["Depth"],
          (lit(), colours()))
    was = dim.Plane.Base
    start = pixel(at)
    w, p = window(start)
    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.1)
    seen, dark, took = film(lambda i: move(start + QtCore.QPoint(5 * i, 0)), 12)
    check(how + "a dimension dragged is lit in every picture", dark == 0,
          "%d of %d without, %s" % (dark, seen, took))
    w, p = window(start + QtCore.QPoint(60, 0))
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.4)
    check(how + "it moved", dim.Plane.Base.distanceToPoint(was) > 0.5, dim.Plane.Base)
    move(QtCore.QPoint(12, port().height() - 12))
    settle(0.6)
    after = colours()
    check(how + "the pointer gone, so is its colour, the selection's stays",
          after[0] == 0 and after[1] > 0, after)
    Gui.ActiveDocument.resetEdit()
    settle(0.3)
    App.closeDocument(doc.Name)
    settle(0.3)


def box(how):
    doc = App.newDocument("Length")
    obj = doc.addObject("Part::Box", "Box")
    obj.Length, obj.Width, obj.Height = 40, 20, 10
    doc.recompute()
    Gui.ActiveDocument.ActiveView.viewTop()
    Gui.SendMsgToActiveView("ViewFit")
    settle(0.5)
    if check(how + "precondition, the pointer lights the box", light(V(10, 10, 10), "Box")
             and colours()[0] > 0, (lit(), colours())):

        def longer(i):
            obj.Length = 40 - i
            doc.recompute()

        seen, dark, took = film(longer, 10)
        check(how + "a box changed by a script is lit in every picture", dark == 0,
              "%d of %d without, %s" % (dark, seen, took))
    App.closeDocument(doc.Name)
    settle(0.3)


def run():
    try:
        for ontop in (True, False):
            VIEW.SetBool("ShowSelectionOnTop", ontop)
            how = "selection %s: " % ("on top" if ontop else "not on top")
            dimension(how)
            box(how)
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
