"""Annotations on a part that is in something moved and turned (register 1275).

A pick in the 3D view comes through what the part is in, and its point is where
it is seen. For a Body and a plain box, each in a moved App::Part, in a
component moved in an assembly, in one component inside another, and a Body
behind a link:

  - a datum target lies at the point picked, not in the middle of its face;
  - a dimension's reader is the way to the user in the part's coordinates;
  - the panel's pick takes another edge;
  - "What applies" lists the dimension on that edge;
  - dragged, the dimension goes with the pointer;
  - one part seen in two places: a dimension from one to the other is refused.

  scripts/gui-test.sh tests/gui/pmi-in-a-moved-container.py /tmp/pmi-moved
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navi_cube_box import viewport_point  # noqa: E402

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
Qt = QtCore.Qt
V = App.Vector
P = App.Placement
R = App.Rotation
reported = []
asked = []
state = {"done": False}

OUTER = P(V(50, 7, -3), R(V(1, 2, 3), 50))
INNER = P(V(-20, 30, 5), R(V(0, 1, 1), -70))
ASIDE = V(0.567, -0.616, 0.547).normalize()


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "Traceback" in msg:
        reported.append("%s: %s" % (level, msg.strip()[-300:]))


def answer():
    """A message box that is up is read and closed"""
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QMessageBox):
        asked.append(box.text())
        box.reject()


def shown(name):
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, name):
        if w.isVisible():
            return w
    return None


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            return True
    return False


def port():
    return [
        w
        for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget)
        if "View3DInventorViewer" in w.metaObject().className() and w.isVisible()
    ][0]


def pixel(at):
    ratio = port().devicePixelRatioF()
    return QtCore.QPoint(*viewport_point(Gui.ActiveDocument.ActiveView, at, ratio))


def window(p):
    main = Gui.getMainWindow()
    # the desktop's own pointer stays where it is
    return main.windowHandle(), main.mapFromGlobal(port().mapToGlobal(p))


def named(shape, kind, middle):
    for i, e in enumerate(getattr(shape, kind + "s")):
        if (e.CenterOfMass - middle).Length < 1e-6:
            return "%s%d" % (kind, i + 1)
    raise AssertionError("no %s at %s" % (kind, middle))


def newest(doc, kind):
    objs = [o for o in doc.Objects if o.TypeId == "PMI::" + kind]
    return objs[-1] if objs else None


def part(doc, kind):
    """A box of 40 x 20 x 10, and the way from it down to its elements"""
    if kind == "Body":
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Feature")
        way = "Feature."
    else:
        body = box = doc.addObject("Part::Box", "Box")
        way = ""
    box.Length, box.Width, box.Height = 40, 20, 10
    doc.recompute()
    return body, box, way


def placed(doc, how, kind):
    """The part in what it is in: what a pick starts at, the way down, where its
    annotations' coordinates are seen, the part"""
    body, box, way = part(doc, kind)
    if how == "a link":
        link = doc.addObject("App::Link", "Link")
        link.LinkedObject = body
        link.Placement = OUTER
        body.Visibility = False
        return link, way, OUTER, box
    if how == "a component":
        top = doc.addObject("Assembly::AssemblyObject", "Assembly")
        holder = doc.addObject("App::Part", "Component")
        top.addObject(holder)
        holder.addObject(body)
        holder.Placement = OUTER
        return top, "Component.%s.%s" % (body.Name, way), OUTER, box
    top = doc.addObject("App::Part", "Outer")
    top.Placement = OUTER
    if how == "a container":
        top.addObject(body)
        return top, "%s.%s" % (body.Name, way), OUTER, box
    holder = doc.addObject("App::Part", "Inner")
    top.addObject(holder)
    holder.addObject(body)
    holder.Placement = INNER
    return top, "Inner.%s.%s" % (body.Name, way), OUTER * INNER, box


def pick(doc, top, sub, at):
    Gui.Selection.addSelection(doc.Name, top.Name, sub, at.x, at.y, at.z)


def drag(start, by):
    QtTest.QTest.mouseMove(*window(start + QtCore.QPoint(2, 0)))
    yield 0.15
    w, p = window(start)
    QtTest.QTest.mouseMove(w, p)
    yield 0.15
    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
    yield 0.1
    for i in range(1, 5):
        w, p = window(start + QtCore.QPoint(by.x() * i // 4, by.y() * i // 4))
        QtTest.QTest.mouseMove(w, p)
        yield 0.1
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
    yield 0.3


def middle_of(dim):
    pts = [v.Point for v in dim.Presentation.childShapes()[1].Vertexes]
    return V(*[(min(p[i] for p in pts) + max(p[i] for p in pts)) / 2 for i in range(3)])


def one(how, kind):
    said = "%s in %s: " % (kind, how)
    doc = App.newDocument("PMIMoved")
    top, way, seen, box = placed(doc, how, kind)
    doc.recompute()
    view = Gui.ActiveDocument.ActiveView
    view.setCameraType("Orthographic")
    view.setCameraOrientation(seen.Rotation * R(V(1, 0, 0), V(0, 0, 1), ASIDE, "ZYX"))
    Gui.SendMsgToActiveView("ViewFit")
    yield 0.2

    at = V(31, 6, 10)
    Gui.Selection.clearSelection()
    pick(doc, top, way + named(box.Shape, "Face", V(20, 10, 10)), seen.multVec(at))
    Gui.runCommand("PMI_DatumTarget")
    yield 0.3
    target = newest(doc, "DatumTarget")
    check(said + "a datum target lies where it was picked",
          target is not None and target.Target.Base.isEqual(at, 1e-4)
          and target.Target.Rotation.multVec(V(0, 0, 1)).isEqual(V(0, 0, 1), 1e-6),
          (target.Target if target else None, asked[-1:]))
    if Gui.Control.activeDialog():
        press(QtWidgets.QDialogButtonBox.Ok)
        yield 0.2

    edge = named(box.Shape, "Edge", V(20, 0, 10))
    Gui.Selection.clearSelection()
    pick(doc, top, way + edge, seen.multVec(V(20, 0, 10)))
    Gui.runCommand("PMI_Dimension")
    yield 0.4
    dim = newest(doc, "Dimension")
    if not check(said + "a dimension on an edge", dim is not None, asked[-1:]):
        App.closeDocument(doc.Name)
        return
    out = view.getCameraOrientation().multVec(V(0, 0, 1))
    wanted = seen.Rotation.inverted().multVec(out)
    check(said + "it is read from where the user looks",
          dim.Reader.isEqual(wanted, 1e-4)
          and dim.Plane.Rotation.multVec(V(0, 0, 1)).isEqual(V(0, -1, 0), 1e-6),
          (dim.Reader, wanted, dim.Plane.Rotation.multVec(V(0, 0, 1))))

    button = shown("PMITaskCallout")
    button = button and button.findChild(QtWidgets.QAbstractButton, "pick0")
    if check(said + "its panel has its pick button", button is not None):
        button.click()
        yield 0.1
        other = named(box.Shape, "Edge", V(40, 10, 10))
        pick(doc, top, way + other, seen.multVec(V(40, 10, 10)))
        yield 0.4
        check(said + "the panel's pick takes another edge", dim.EquivalentText.startswith("20"),
              (dim.EquivalentText, asked[-1:]))
    press(QtWidgets.QDialogButtonBox.Ok)
    yield 0.3

    Gui.Selection.clearSelection()
    Gui.runCommand("PMI_Query")
    yield 0.2
    pick(doc, top, way + named(box.Shape, "Edge", V(40, 10, 10)), seen.multVec(V(40, 10, 10)))
    yield 0.2
    applies = shown("applies")
    listed = [applies.item(i).text() for i in range(applies.count())] if applies else None
    check(said + "what applies to the edge", bool(listed) and any("20" in t for t in listed),
          listed)
    Gui.Control.closeDialog()
    yield 0.2

    if how != "a link":
        # Behind a link the part's own annotations are where the part is
        Gui.Selection.clearSelection()
        Gui.SendMsgToActiveView("ViewFit")
        dim.ViewObject.doubleClicked()
        yield 0.5
        was = middle_of(dim)
        strokes = [e.valueAt((e.FirstParameter + e.LastParameter) / 2)
                   for e in dim.Presentation.childShapes()[1].Edges]
        hit = min(strokes, key=lambda p: (p - was).Length)
        by = QtCore.QPoint(-36, 24)
        start = pixel(seen.multVec(hit))
        yield from drag(start, by)
        now = middle_of(dim)
        went = pixel(seen.multVec(now)) - pixel(seen.multVec(was))
        # The value may be held to its line: what goes along with the
        # pointer goes no other way than it, and it does go
        along = went.x() * by.x() + went.y() * by.y()
        check(said + "dragged, it goes with the pointer",
              along > 0.8 * (by.x() ** 2 + by.y() ** 2)
              and abs(went.x() - by.x()) < 8 and abs(went.y() - by.y()) < 8,
              ((went.x(), went.y()), (by.x(), by.y())))
        press(QtWidgets.QDialogButtonBox.Ok)
        yield 0.2
    App.closeDocument(doc.Name)
    yield 0.1


def twice(kind):
    """One part seen at two places"""
    said = "one %s seen twice: " % kind
    doc = App.newDocument("PMITwice")
    body, box, way = part(doc, kind)
    links = []
    for i in range(2):
        link = doc.addObject("App::Link", "Link%d" % i)
        link.LinkedObject = body
        link.Placement = P(V(0, 60 * (i + 1), 0), R())
        links.append(link)
    doc.recompute()
    top = named(box.Shape, "Face", V(20, 10, 10))
    low = named(box.Shape, "Face", V(20, 10, 0))
    had = len(doc.Objects)
    for name, a, b in (("two faces", top, low), ("the same face", top, top)):
        del asked[:]
        Gui.Selection.clearSelection()
        for link, face in zip(links, (a, b)):
            pick(doc, link, way + face, link.Placement.multVec(V(20, 10, 10 if face == top else 0)))
        Gui.runCommand("PMI_Dimension")
        yield 0.3
        check(said + "a dimension from one to the other is refused, " + name,
              newest(doc, "Dimension") is None and len(asked) == 1 and "two places" in asked[0],
              (asked, len(doc.Objects) - had))
        if Gui.Control.activeDialog():
            press(QtWidgets.QDialogButtonBox.Cancel)
            yield 0.2
    del asked[:]
    Gui.Selection.clearSelection()
    for face, z in ((top, 10), (low, 0)):
        pick(doc, links[1], way + face, links[1].Placement.multVec(V(20, 10, z)))
    Gui.runCommand("PMI_Dimension")
    yield 0.3
    dim = newest(doc, "Dimension")
    check(said + "in one of the places it is made", dim is not None, asked)
    said += "in the panel, "
    button = shown("pick0")
    if check(said + "its pick button", button is not None):
        for name, a, b, taken in (
                ("two faces, one on each, are refused", links[0], links[1], False),
                ("two on one are taken", links[0], links[0], True)):
            Gui.Selection.clearSelection()
            if not button.isChecked():
                button.click()
            yield 0.1
            for link, face, z in ((a, top, 10), (b, low, 0)):
                pick(doc, link, way + face, link.Placement.multVec(V(20, 10, z)))
                yield 0.2
            told = shown("pickNote")
            check(said + name,
                  (told is None) if taken else (told and "two places" in told.text()),
                  told and told.text())
    press(QtWidgets.QDialogButtonBox.Ok)
    yield 0.2
    # A distance has two sides, each with a pick of its own
    spots = [V(20, 0, 10), V(20, 20, 10), V(20, 0, 0), V(20, 20, 0)]
    edges = [named(box.Shape, "Edge", p) for p in spots]
    Gui.Selection.clearSelection()
    for i in (0, 1):
        pick(doc, links[1], way + edges[i], links[1].Placement.multVec(spots[i]))
    Gui.runCommand("PMI_Dimension")
    yield 0.3
    dim = newest(doc, "Dimension")
    for side, link, i, name, taken in (
            (0, links[0], 2, "one side on one", True),
            (1, links[1], 3, "the other side on the other is refused", False),
            (1, links[0], 3, "the other side on the same is taken", True)):
        button = shown("pick%d" % side)
        if not check(said + "the pick button of side %d" % side, button is not None):
            break
        Gui.Selection.clearSelection()
        if not button.isChecked():
            button.click()
        yield 0.1
        pick(doc, link, way + edges[i], link.Placement.multVec(spots[i]))
        yield 0.3
        told = shown("pickNote")
        check(said + name, (told is None) if taken else (told and "two places" in told.text()),
              (told and told.text(), dim.References, dim.SecondReferences))
    if Gui.Control.activeDialog():
        press(QtWidgets.QDialogButtonBox.Ok)
        yield 0.2
    App.closeDocument(doc.Name)
    yield 0.1


def claims():
    main = Gui.getMainWindow()
    main.showNormal()
    main.resize(1280, 800)
    Gui.activateWorkbench("PMIWorkbench")
    yield 0.3
    for how in ("a container", "a component", "one in another"):
        for kind in ("Body", "Box"):
            yield from one(how, kind)
    yield from one("a link", "Body")
    for kind in ("Body", "Box"):
        yield from twice(kind)
    check("nothing was reported as an error", not reported, reported[:3])


def finish():
    if state["done"]:
        return
    state["done"] = True
    App.Console.DetachObserver(observe)
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def step():
    try:
        QtCore.QTimer.singleShot(int(1000 * next(run)), step)
    except StopIteration:
        finish()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
        finish()


App.Console.AttachObserver(observe)
answers = QtCore.QTimer()
answers.timeout.connect(answer)
answers.start(300)
run = claims()
QtCore.QTimer.singleShot(1500, step)
