"""A PMI view of a part that is seen only through a link (register 1276).

A view's camera is the document's, the annotations are the part's: the one was
taken to the other by where the part itself stands, not by where the link has
it, which may be turned. For a Body and for a plain box, hidden, each behind a
turned and moved link; behind a link in a moved App::Part; a Body that is itself
in a moved App::Part; and the Body itself, not behind a link, as it was before. Looked at straight on its top where it is
seen, PMI_View:

  - shows what was selected and nothing else;
  - gives its plane to what is made in it, as it is straight on the part;
  - what is made in it lies toward the reader;
  - leaves the 3D view's camera where it is, and has it so when it is
    activated again; so too when the document was saved and opened again;
  - on a drawing page the part is seen from its top, and in a STEP file,
    read again, too: of the part, and of all that is seen, the link in it;
  - after the link has moved, Save current camera takes the view anew, the
    place with the camera, in one undo step; so it does for a view made
    before the place was kept, which has none.

  scripts/gui-test.sh tests/gui/pmi-view-through-a-link.py /tmp/pmi-link
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
App.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("UseSpinningAnimations", False)
V = App.Vector
P = App.Placement
R = App.Rotation
TOP = V(0, 0, 1)
THERE = P(V(50, 7, -3), R(V(1, 2, 3), 50))
OUTER = P(V(-20, 30, 5), R(V(0, 1, 1), -70))
KINDS = ("a Body behind a link", "a box behind a link", "behind a link in a part",
         "a Body of a moved part behind a link", "the Body itself")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.4):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def answer():
    """A message box that is up is closed"""
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QMessageBox):
        note("INFO box: " + box.text())
        box.reject()


def named(shape, kind, middle):
    for i, e in enumerate(getattr(shape, kind + "s")):
        if (e.CenterOfMass - middle).Length < 1e-6:
            return "%s%d" % (kind, i + 1)
    raise AssertionError("no %s at %s" % (kind, middle))


def camera():
    return R(*Gui.ActiveDocument.ActiveView.getCameraOrientation().Q)


def on_face(doc, solid, pmi, name, middle, plane):
    """A flatness on a face, lying in that plane"""
    import PMI

    obj = doc.addObject("PMI::GeometricTolerance", name)
    pmi.addObject(obj)
    obj.Characteristic = "Flatness"
    obj.References = [(solid, [named(solid.Shape, "Face", middle)])]
    obj.Plane = plane
    obj.AutoPlace = False
    return obj


def tree():
    for t in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if t.metaObject().className() == "Gui::TreeWidget" and t.isVisible():
            return t
    return None


def save_camera(view):
    """Save current camera, chosen from the menu of the view's line in the tree"""
    t = tree()
    t.expandAll()
    settle()
    found = t.model().match(t.model().index(0, 0), QtCore.Qt.DisplayRole, view.Label, -1,
                            QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive)
    item = QtCore.QPersistentModelIndex(found[0])
    t.scrollTo(QtCore.QModelIndex(item))
    t.setCurrentIndex(QtCore.QModelIndex(item))
    where = t.visualRect(QtCore.QModelIndex(item)).center()
    chosen = []

    def look():
        menu = QtWidgets.QApplication.activePopupWidget()
        if not isinstance(menu, QtWidgets.QMenu):
            return
        chosen.extend(a for a in menu.actions() if a.objectName() == "PMISaveCamera")
        menu.close()
        if chosen:
            chosen[0].trigger()

    QtCore.QTimer.singleShot(500, look)
    QtWidgets.QApplication.sendEvent(
        t.viewport(), QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, where,
                                              t.viewport().mapToGlobal(where)))
    settle(0.9)
    return bool(chosen)


def run(kind):
    import Import
    import PMI
    import TechDrawPMI

    doc = App.newDocument("ThroughALink")
    doc.UndoMode = 1
    if "box" in kind:
        body = box = doc.addObject("Part::Box", "Box")
        # A plain shape's annotations are beside it: its own place is none of theirs
        way = ""
    else:
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        way = "Box."
    box.Length, box.Width, box.Height = 40, 20, 10
    doc.recompute()
    pmi = PMI.getSet(body)
    doc.recompute()
    solid = body.SolidBodies[0] if way else body
    up = on_face(doc, solid, pmi, "Up", V(20, 10, 10), P(V(20, 10, 15), R()))
    aside = on_face(doc, solid, pmi, "Aside", V(20, 0, 5),
                    P(V(20, -5, 5), R(V(1, 0, 0), V(0, 0, 1), V(0, -1, 0), "ZXY")))
    doc.recompute()

    if "of a moved part" in kind:
        home = doc.addObject("App::Part", "Home")
        home.addObject(body)
        home.Placement = OUTER
    root, path, there = body, way, P()
    if "link" in kind:
        link = doc.addObject("App::Link", "There")
        link.LinkedObject = body
        link.Placement = there = THERE
        body.Visibility = False
        root = link
        if "link in a part" in kind:
            root = doc.addObject("App::Part", "Holder")
            root.addObject(link)
            root.Placement = OUTER
            path, there = "There." + path, OUTER * THERE
    doc.recompute()

    gview = Gui.ActiveDocument.ActiveView
    gview.setCameraType("Orthographic")
    gview.setCameraOrientation((there.Rotation * R()).Q)
    Gui.SendMsgToActiveView("ViewFit")
    settle()
    was = camera()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, root.Name,
                               path + named(solid.Shape, "Face", V(20, 10, 10)))
    # a new view has what is selected, and nothing else (1388)
    Gui.Selection.addSelection(up)
    Gui.runCommand("PMI_View")
    settle()
    made = [o for o in doc.Objects if o.TypeId == "PMI::View"]
    if not check(kind + ": the view is made", len(made) == 1, len(made)):
        App.closeDocument(doc.Name)
        return
    view = made[0]
    check(kind + ": what was selected is in it", view in up.Views)
    check(kind + ": and nothing else", not aside.Views)
    check(kind + ": it gives its plane", view.AnnotationPlane)
    check(kind + ": the camera stays", camera().isSame(was, 1e-5))

    late = on_face(doc, solid, pmi, "Late", V(20, 10, 0), P())
    late.AutoPlace = True
    late.Views = [view]
    doc.recompute()
    toward = late.Plane.Rotation.multVec(TOP)
    check(kind + ": what is made in it lies toward the reader", toward.dot(TOP) > 1 - 1e-5, toward)

    page, drawn = TechDrawPMI.pageFromViews([view], annotate=False)
    look = [round(c, 4) for c in drawn[0].Direction] if drawn else None
    check(kind + ": drawn on a page the part is seen from its top", look == [0, 0, 1], look)

    for what, objs in (("the part", [body]), ("all that is seen", [root])):
        step = os.path.join(OUT, "%d-%d.step" % (KINDS.index(kind), objs[0] is root))
        Import.export(objs, step)
        read = App.newDocument("Read")
        Import.insert(step, read.Name)
        # Where the part came to stand is the file's: by the flatness on its top
        looks, aside = [], []
        for o in read.Objects:
            if o.TypeId == "PMI::View":
                up = [c for c in read.Objects if o in getattr(c, "Views", [])][0]
                part, faces = up.References[0]
                face = part.Shape.getElement(faces[0])
                out = part.getGlobalPlacement() * part.Placement.inverse()
                normal = out.Rotation.multVec(face.normalAt(0, 0))
                looks.append(round(o.Camera.Rotation.multVec(TOP).dot(normal), 6))
                aside.append(round((o.Camera.Base - out.multVec(face.CenterOfMass))
                                   .cross(normal).Length, 3))
        # Past its middle by as much as the 3D view, whose fit took in more than the part
        by = (there.inverse().multVec(view.Camera.Base) - V(20, 10, 10)).cross(TOP).Length
        check(kind + ": in a STEP file of %s it looks at its top" % what,
              looks == [1.0] and abs(aside[0] - by) < 0.01, (looks, aside, by))
        App.closeDocument(read.Name)
    App.setActiveDocument(doc.Name)

    file = os.path.join(OUT, "%d.FCStd" % KINDS.index(kind))
    doc.saveAs(file)
    App.closeDocument(doc.Name)
    settle()
    doc = App.openDocument(file)
    settle(0.8)
    Gui.ActiveDocument.ActiveView.setCameraOrientation(R(V(1, 1, 0), 40).Q)
    Gui.ActiveDocument.ActiveView.setActiveObject("pmiview", None)
    view = doc.getObject(view_name(doc))
    check(kind + ": opened again, it faces the same", [o.Name for o in PMI.facing(view)]
          == ["Up", "Late"], [o.Name for o in PMI.facing(view)])
    Gui.ActiveDocument.ActiveView.setActiveObject("pmiview", view)
    settle()
    check(kind + ": activated, the camera is the one it was made with",
          camera().isSame(was, 1e-5))
    if "link" in kind:
        anew(kind, doc, view)
    App.closeDocument(doc.Name)
    settle()


def anew(kind, doc, view):
    """The link moved, the view taken anew"""
    import PMI

    gview = Gui.ActiveDocument.ActiveView
    gview.setActiveObject("pmiview", None)
    settle()
    link = doc.getObject("There")
    link.Placement = P(V(5, -60, 20), R(V(-1, 1, 0), 65))
    doc.recompute()
    seen = OUTER * link.Placement if "link in a part" in kind else link.Placement
    gview.setCameraOrientation(seen.Rotation.Q)
    Gui.SendMsgToActiveView("ViewFit")
    settle()
    was, old, steps = camera(), view.Camera, doc.UndoCount
    check(kind + ": the link moved, Save current camera is there", save_camera(view))
    faces = [o.Name for o in PMI.facing(view)]
    check(kind + ": and it faces the same again", faces == ["Up", "Late"], faces)
    check(kind + ": with the camera of the 3D view", view.Camera.Rotation.isSame(was, 1e-5))
    check(kind + ": in one undo step", doc.UndoCount == steps + 1, doc.UndoCount - steps)
    doc.undo()
    check(kind + ": undone, it looks as it did", view.Camera.isSame(old, 1e-9))
    # As one of an older file is, which kept no place
    if not hasattr(view, "PartSeenAt"):
        return
    view.PartSeenAt = []
    save_camera(view)
    faces = [o.Name for o in PMI.facing(view)]
    check(kind + ": taken anew it has one", len(view.PartSeenAt) == 1
          and view.PartSeenAt[0].isSame(seen, 1e-6) and faces == ["Up", "Late"],
          (view.PartSeenAt, faces))


def view_name(doc):
    return [o.Name for o in doc.Objects if o.TypeId == "PMI::View"][0]


def start():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(500)
    try:
        Gui.getMainWindow().resize(1200, 900)
        settle()
        for kind in KINDS:
            run(kind)
    except Exception:
        note("FAIL " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    QtCore.QTimer.singleShot(200, QtWidgets.QApplication.quit)


QtCore.QTimer.singleShot(1500, start)
