"""A plain object bound to a particle effect is drawn once and emits once (672).

freecad.rendereffects.activate("waterjet", [box]) makes an App::ShaderBinding,
a link group whose children are the effect and the box. The group claims the
box: the box's own view provider is hidden (its mode switch shows nothing)
and the group's instance of it is the one that draws. With Scope=Object the
binding puts the effect into the box's view provider, so that every
instance of the box carries it; for a particle effect that is the emitter's
seed geometry. The seed sat at the head of the box's view-provider root,
ahead of the mode switch, so the hidden root occurrence still drew it: one
bound box, two emitters, each with its own particle state, both simulated
every frame (FC_BGFX_DEBUG_PARTICLES showed two keys, one the box at the
document root, one the binding's instance of it).

The scene: a box off the origin, bound to the waterjet. Claims:
  - the box is drawn once: half transparent, its pixel is the same bound
    as alone (a second coincident draw would blend over it);
  - its emitter seed is reached once by a traversal that obeys the
    switches, as the render capture does: the binding's instance;
  - that emitter is at the box;
  - a link to the box, elsewhere, is a second instance the user made, and
    emits too: with it the seed is reached twice;
  - each emitter is at its own instance. The seed was built from the
    box's bounds in the world, ahead of the placement, so a link -- which
    brings its own placement in place of the box's -- carried it shifted
    by the box's.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
BOX_X = 10.0    # the box stands here, 10 wide
LINK_X = 40.0   # and its link here
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetInt("RenderCache", 3)


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def pixel(view, tag, at):
    path = os.path.join(OUT, tag + ".png")
    view.saveImage(path, 400, 300, "White")
    img = QtGui.QImage(path)
    w, h = view.getSize()
    c = view.getPointOnViewport(at)
    x = int(c[0] * img.width() / float(w))
    y = int(img.height() - 1 - c[1] * img.height() / float(h))
    col = QtGui.QColor(img.pixel(x, y))
    return (col.red(), col.green(), col.blue())


def seeds(obj):
    """the emitter seed roots the binding put into obj's view provider: the
    selection roots under its root other than the root itself"""
    from pivy import coin
    root = obj.ViewObject.RootNode
    sa = coin.SoSearchAction()
    sa.setType(coin.SoType.fromName("SoFCSelectionRoot"))
    sa.setInterest(coin.SoSearchAction.ALL)
    sa.setSearchingAll(True)
    sa.apply(root)
    found = []
    for i in range(sa.getPaths().getLength()):
        tail = sa.getPaths().get(i).getTail()
        if tail != root and tail not in found:
            found.append(tail)
    return found


def paths(view, node):
    """the paths of the scene that reach node, obeying the switches"""
    from pivy import coin
    sa = coin.SoSearchAction()
    sa.setNode(node)
    sa.setInterest(coin.SoSearchAction.ALL)
    sa.setSearchingAll(False)
    sa.apply(view.getSceneGraph())
    # copies: the action's own paths go with it
    out = []
    for i in range(sa.getPaths().getLength()):
        path = sa.getPaths().get(i).copy()
        path.ref()
        out.append(path)
    return out


def centres(view, node):
    """the x of the centre of node's seed points in the world, through each
    path that reaches it: the points' own centre, carried by the transform
    the path has gathered"""
    from pivy import coin
    coords = None
    for i in range(node.getNumChildren()):
        if node.getChild(i).isOfType(coin.SoCoordinate3.getClassTypeId()):
            coords = node.getChild(i)
    if coords is None or coords.point.getNum() == 0:
        return []
    pts = [coords.point[i].getValue() for i in range(coords.point.getNum())]
    mid = coin.SbVec3f(*[sum(p[k] for p in pts) / len(pts) for k in range(3)])
    region = view.getViewer().getSoRenderManager().getViewportRegion()
    out = []
    for p in paths(view, node):
        ma = coin.SoGetMatrixAction(region)
        ma.apply(p)
        world = ma.getMatrix().multVecMatrix(mid)
        out.append(round(world[0], 1))
    return sorted(out)


def run():
    try:
        doc = FreeCAD.newDocument("EmitsOnce")
        box = doc.addObject("Part::Box", "Nozzle")
        box.Placement.Base = FreeCAD.Vector(BOX_X, 0, 0)
        doc.recompute()
        box.ViewObject.ShapeColor = (0.8, 0.1, 0.1)
        box.ViewObject.Transparency = 60
        box.ViewObject.DisplayMode = "Shaded"
        settle(1.0)
        view = FreeCADGui.ActiveDocument.ActiveView
        view.viewIsometric()
        view.fitAll()
        settle(1.0)
        at = FreeCAD.Vector(BOX_X + 5, 5, 10)
        alone = pixel(view, "alone", at)

        import freecad.rendereffects as fx
        look = fx.activate("waterjet", [box], doc)
        doc.recompute()
        settle(2.0)
        bound = pixel(view, "bound", at)
        check("the bound box is drawn once", bound == alone,
              "pixel alone %s, bound %s" % (alone, bound))
        found = seeds(box)
        note("INFO %s: box Visibility %s, shown on its own %s; %d seed root(s) in it" % (
            look.Name, box.Visibility, box.ViewObject.isVisible(), len(found)))
        if not check("the binding put an emitter seed into the box", len(found) == 1,
                     len(found)):
            return
        n = len(paths(view, found[0]))
        check("the emitter seed is reached once: one bound box, one emitter", n == 1,
              "%d path(s)" % n)
        got = centres(view, found[0])
        check("the emitter is at the box", got and all(abs(x - (BOX_X + 5)) < 2.5 for x in got),
              "seed centre x %s, the box's %s" % (got, BOX_X + 5))

        link = doc.addObject("App::Link", "Second")
        link.LinkedObject = box
        link.Placement.Base = FreeCAD.Vector(LINK_X, 0, 0)
        doc.recompute()
        settle(1.0)
        # the bindings are rebuilt on the recompute: the seed is a new node
        found = seeds(box)
        if not check("the binding's seed is still one node", len(found) == 1, len(found)):
            return
        n = len(paths(view, found[0]))
        check("a link to the box is a second instance and emits too: reached twice", n == 2,
              "%d path(s)" % n)
        got = centres(view, found[0])
        want = [BOX_X + 5, LINK_X + 5]
        check("each emitter is at its own instance: the box and the link",
              len(got) == 2 and all(abs(a - b) < 2.5 for a, b in zip(got, want)),
              "seed centres x %s, the instances' %s" % (got, want))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            FreeCAD.closeDocument("EmitsOnce")
        except Exception:
            pass
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
