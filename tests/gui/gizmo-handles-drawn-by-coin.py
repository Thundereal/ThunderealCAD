"""An on-view edit's gizmo handles are drawn when Coin draws them (register 550).

A PartDesign edit's handles -- the gizmos of a Pad, a Fillet, a Revolution --
sit in a So3DAnnotation, which does not draw in the pass that meets it: it
holds its path back to be drawn after the pass, on top. Nothing drew what it
held back, so with Coin drawing the edit (the Legacy render type) the handles
were never drawn; the render backend, which captures the edit for itself,
drew them.

Per edit -- a Pad, a Fillet, a Revolution -- the frame with the gizmos'
annotation in place is held against the frame with it taken out of the edit.
Claims, per edit:
  1. the instrument: the edit has a gizmo annotation, with its draggers;
  2. the handles are drawn: taking the annotation out changes the frame.
GT_RENDER_TYPE "Legacy" runs it with Coin alone; unset, the platform's render
backend, which drew them all along.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

try:
    from PySide6.QtOpenGLWidgets import QOpenGLWidget
except ImportError:
    from PySide2.QtWidgets import QOpenGLWidget

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
KIND = os.environ.get("GT_RENDER_TYPE") or ""
GIZMOS = "User parameter:BaseApp/Preferences/Gui/Gizmos"
# fewer changed pixels than this is noise, not a handle
DRAWN = 40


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
        time.sleep(0.01)


def view():
    return FreeCADGui.ActiveDocument.ActiveView


def gl_widget():
    for w in FreeCADGui.getMainWindow().findChildren(QOpenGLWidget):
        if w.isVisible():
            return w
    return None


def frame():
    pump(40)
    return gl_widget().grabFramebuffer()


def changed(a, b):
    """Pixels that differ between two frames, every other one counted"""
    if a.size() != b.size():
        return -1
    n = 0
    for y in range(0, a.height(), 2):
        for x in range(0, a.width(), 2):
            if a.pixel(x, y) != b.pixel(x, y):
                n += 1
    return n


def gizmo_annotations():
    """The So3DAnnotation nodes of the edit that hold draggers, each with the
    group it is in"""
    from pivy import coin

    found = coin.SoSearchAction()
    found.setType(coin.SoType.fromName("So3DAnnotation"))
    found.setInterest(coin.SoSearchAction.ALL)
    found.setSearchingAll(True)
    found.apply(view().getViewer().getSoRenderManager().getSceneGraph())
    out = []
    for path in found.getPaths():
        node = path.getTail()
        parent = path.getNodeFromTail(1)
        if parent.isOfType(coin.SoBaseKit.getClassTypeId()):
            continue
        draggers = coin.SoSearchAction()
        draggers.setType(coin.SoType.fromName("SoInteractionKit"), True)
        draggers.setInterest(coin.SoSearchAction.ALL)
        draggers.setSearchingAll(True)
        draggers.apply(node)
        holds = draggers.getPaths().getLength()
        if holds:
            out.append((parent, node, holds))
    return out


def sketch(body, pts):
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.addGeometry([Part.LineSegment(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))],
                   False)
    return sk


def square(body):
    V = FreeCAD.Vector
    return sketch(body, [V(0, 0, 0), V(10, 0, 0), V(10, 10, 0), V(0, 10, 0)])


def pad(doc):
    body = doc.addObject("PartDesign::Body", "Body")
    p = body.newObject("PartDesign::Pad", "Pad")
    p.Profile = square(body)
    p.Length = 5
    doc.recompute()
    return p


def fillet(doc):
    body = doc.addObject("PartDesign::Body", "Body")
    p = body.newObject("PartDesign::Pad", "Pad")
    p.Profile = square(body)
    p.Length = 10
    doc.recompute()
    f = body.newObject("PartDesign::Fillet", "Fillet")
    f.Base = (p, ["Edge1"])
    f.Radius = 1
    doc.recompute()
    return f


def revolution(doc):
    V = FreeCAD.Vector
    body = doc.addObject("PartDesign::Body", "Body")
    sk = sketch(body, [V(2, 0, 0), V(6, 0, 0), V(6, 4, 0), V(2, 4, 0)])
    r = body.newObject("PartDesign::Revolution", "Revolution")
    r.Profile = sk
    r.ReferenceAxis = (sk, ["V_Axis"])
    r.Angle = 270
    doc.recompute()
    return r


def one(name, make):
    doc = FreeCAD.newDocument("Gizmo550")
    pump()
    obj = make(doc)
    view().viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    pump(40)
    gdoc = FreeCADGui.getDocument(doc.Name)
    gdoc.setEdit(obj, 0)
    pump(120)
    try:
        found = gizmo_annotations()
        if not check("%s: the instrument -- the edit has a gizmo annotation, with its "
                     "draggers" % name, bool(found), [holds for _, _, holds in found]):
            return
        shown = frame()
        for parent, node, _ in found:
            node.ref()
            parent.removeChild(node)
        hidden = frame()
        for parent, node, _ in found:
            parent.addChild(node)
            node.unref()
        diff = changed(shown, hidden)
        check("%s: the handles are drawn -- taking their annotation out changes the frame"
              % name, diff >= DRAWN, "%d pixels changed (counting every other)" % diff)
    finally:
        gdoc.resetEdit()
        pump(30)
        FreeCAD.closeDocument(doc.Name)
        pump(30)


def run():
    try:
        FreeCADGui.getMainWindow().showMaximized()
        prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        if KIND:
            prefs.GetGroup("Render").SetString("Type", KIND)
        prefs.SetBool("UseNavigationAnimations", False)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet(GIZMOS).SetBool("EnableGizmos", True)
        note("INFO render type %s" % (KIND or "the platform's default"))
        for name, make in (("a Pad", pad), ("a Fillet", fillet), ("a Revolution", revolution)):
            one(name, make)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
