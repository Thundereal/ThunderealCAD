"""A compound of compounds is built instanced, its elements on the right leaf.

The instanced build (shape instancing, render cache mode 3 with the render
engine) takes a compound in which some part repeats: each distinct part is
meshed once and drawn under one transform per place. Its element names --
FaceN, EdgeN, VertexN, which picks, per-face colours and the highlight use --
are the global numbering of the whole compound, which the build maps onto
its leaves by counting in the order it collected them, and a contiguity
check refuses the shape when that order is not the numbering's.

The leaves were collected with a stack: a sub-compound was pushed while the
loose leaves beside it were taken at once, and the sub-compounds came off
the stack last first. For any compound holding a sub-compound that is not
its last child the order was not the numbering's, the check refused it, and
the shape was built flat: [C1, A], [C1, C2], three levels deep, a
sub-compound repeated under two placements (register 300). Now the leaves
are collected depth first in the order the compound holds them.

What is done: one document per case, made with shape instancing on, and the
same shape again in a document made with it off (the flat build, the
reference). In each, an isometric view fitted to the shape. The cases:
  - nest: [[A, B], [A moved]];
  - leading: [C1, A moved], C1 = [A, B];
  - two: [C1, C2], C2 = [A moved, B moved];
  - deep: [[[A, B], A moved], A moved again];
  - repeated: [C1, C1 moved] (the same compound twice: its leaves repeat
    with composed placements);
  - empty: [an empty compound, A, A moved] (built instanced before too);
  - trailing: [A, A moved, C1] (built instanced before too).
A compound with a null child cannot be made from Python (Part drops it);
the walk skips a null child as before.

What is asserted, per case:
  - without a view: global FaceN is, for a face of every leaf (so of every
    depth), the leaf's own face when the leaves are taken depth first in the
    order the compound holds them -- the same face, its centre the same
    through the composed location (the walk the fix makes);
  - it is built instanced (the instanced face root holds nodes);
  - the scene's Coin bounding box holds the shape's and is at most 5% of
    its diagonal larger (Coin bounds an instance by its local box
    transformed, which a rotation of a cylinder's square box makes larger:
    'repeated', 1.12 in Y); where the boxes agree, fitAll gives the camera
    the flat build gets. The pictures below are taken with the flat build's
    camera, so they compare the drawing alone;
  - a pick at a point inside each face that is not seen edge-on names the
    same element as the flat build's pick there, and that is the face itself
    for at least one face of every leaf (faces hidden behind others name
    what is in front, in both builds);
  - the picture matches the flat build's, plain and with per-face colours;
    with one face of the last leaf selected, the highlight is where the flat
    build's is (the pixels the selection turned green: box within 2 px,
    count within 5%):
    the instanced build draws its edges a little thinner, so that picture is
    not compared whole. Each build is
    asked everything while its document's view is the active one, and is
    closed before the next is made (an inactive view draws its edges
    differently); a picture counts once two shots in a row agree, and a
    case nobody scores goes first, for the first window to settle on.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Scored against the tree before the change: see the commit
message.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui
from pivy import coin

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
P = FreeCAD.Placement
R = FreeCAD.Rotation
PART = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Part")
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
SIZE = (640, 480)
# a pixel counts as different past this, out of 255 per channel summed
TOLERANCE = 60
# the share of pixels allowed to differ (edges' antialiasing)
SHARE = 0.003


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


CLAIMS = {"made": 0}
# per case: the numbering, instanced, bounding box, camera, picks, leaves,
# two pictures, the highlight
PER_CASE = 9


def check(name, cond, detail=""):
    CLAIMS["made"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def wait(seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec_()


def placed(shape, x=0.0, y=0.0, z=0.0, angle=0.0):
    s = Part.Shape(shape)
    s.Placement = P(V(x, y, z), R(V(0, 0, 1), angle)).multiply(shape.Placement)
    return s


def cases():
    A = Part.makeBox(10, 10, 10)
    B = Part.makeCylinder(4, 12)
    B.Placement = P(V(20, 5, 0), R())
    C1 = Part.makeCompound([A, B])
    C2 = Part.makeCompound([placed(A, 0, 30), placed(B, 0, 30)])
    return [
        ("nest", Part.makeCompound([C1, Part.makeCompound([placed(A, 0, 0, 20)])])),
        ("leading", Part.makeCompound([C1, placed(A, 40, 0, 0, 30)])),
        ("two", Part.makeCompound([C1, C2])),
        ("deep", Part.makeCompound([
            Part.makeCompound([Part.makeCompound([A, B]), placed(A, 0, 25)]),
            placed(A, 40, 25, 0, 45)])),
        ("repeated", Part.makeCompound([C1, placed(C1, 0, 30, 5, 20)])),
        ("empty", Part.makeCompound([Part.makeCompound([]), A, placed(A, 0, 20)])),
        ("trailing", Part.makeCompound([A, placed(A, 0, 20), placed(C1, 40, 0)])),
    ]


def leaves(shape):
    out = []
    for child in shape.childShapes():
        if child.ShapeType == "Compound":
            out.extend(leaves(child))
        else:
            out.append(child)
    return out


def instanced(vp):
    """The instanced face root: the group after the face set, when filled."""
    sa = coin.SoSearchAction()
    sa.setType(coin.SoType.fromName("SoBrepFaceSet"))
    sa.setInterest(coin.SoSearchAction.FIRST)
    sa.setSearchingAll(True)
    sa.apply(vp.RootNode)
    path = sa.getPath()
    if path is None:
        return -1
    parent = path.getNodeFromTail(1)
    index = parent.findChild(path.getTail())
    if index + 1 >= parent.getNumChildren():
        return -1
    return parent.getChild(index + 1).getNumChildren()


def show(name, shape, instancing):
    PART.SetBool("ShapeInstancing", instancing)
    doc = FreeCAD.newDocument(name)
    obj = doc.addObject("Part::Feature", "Shape")
    obj.Shape = shape
    doc.recompute()
    gdoc = FreeCADGui.getDocument(doc.Name)
    view = gdoc.activeView()
    mdi = FreeCADGui.getMainWindow().findChild(QtGui.QMdiArea)
    if mdi is not None and mdi.activeSubWindow() is not None:
        mdi.activeSubWindow().showMaximized()
    view.setAnimationEnabled(False)
    view.viewIsometric()
    view.fitAll()
    wait(1.0)
    return doc, obj, view


def picture(view, path):
    view.saveImage(path, SIZE[0], SIZE[1], "#ffffff")
    return QtGui.QImage(path)


def differs(a, b):
    if a.isNull() or b.isNull() or a.size() != b.size():
        return 1.0
    n = 0
    w, h = a.width(), a.height()
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            p, q = a.pixel(x, y), b.pixel(x, y)
            d = abs(((p >> 16) & 255) - ((q >> 16) & 255)) \
                + abs(((p >> 8) & 255) - ((q >> 8) & 255)) + abs((p & 255) - (q & 255))
            if d > TOLERANCE:
                n += 1
    return n / float((w // 2) * (h // 2))


def centres(shape, direction):
    """A point inside each face that faces the camera at all: a face seen
    edge-on has no area on the screen, and a pick on it names whatever is
    drawn on that line (deep's Face16, normal at 90 deg to the isometric
    view: flat against flat, one pick said Edge28, the other Face18)."""
    out = []
    for i, face in enumerate(shape.Faces):
        u0, u1, v0, v1 = face.ParameterRange
        u, v = u0 + 0.37 * (u1 - u0), v0 + 0.41 * (v1 - v0)
        if abs(face.normalAt(u, v).dot(direction)) < 0.1:
            continue
        # off the middle: a parameter midpoint can lie under a drawn edge
        # (a seam), where a pick names the edge in one drawing and the face
        # in the next, flat against flat
        point = face.Surface.value(u, v)
        if not face.isInside(point, 1e-6, True):
            point = face.CenterOfMass
        out.append((i + 1, point))
    return out


def picks(view, points):
    out = {}
    for index, point in points:
        x, y = view.getPointOnViewport(point)
        info = view.getObjectInfo((int(x), int(y)))
        out[index] = info.get("Component", "") if info else ""
    return out


def colours(obj):
    count = len(obj.Shape.Faces)
    obj.ViewObject.DiffuseColor = [((i * 53) % 256 / 255.0, (i * 97) % 256 / 255.0,
                                    (i * 151) % 256 / 255.0, 0.0) for i in range(count)]
    wait(0.8)


def settled(view, path):
    """A picture once two shots in a row agree (the first window settles)."""
    last = picture(view, path)
    for _ in range(5):
        wait(0.3)
        again = picture(view, path)
        if differs(last, again) == 0.0:
            return again
        last = again
    return last


def scene_box(vp, view):
    """The Coin bounding box of the object's scene, as fitAll sees it."""
    action = coin.SoGetBoundingBoxAction(view.getViewer().getSoRenderManager().getViewportRegion())
    action.apply(vp.RootNode)
    box = action.getBoundingBox()
    lo, hi = box.getMin().getValue(), box.getMax().getValue()
    return [round(v, 3) for v in (lo[0], lo[1], lo[2], hi[0], hi[1], hi[2])]


def cameras_agree(a, b, rel=1e-4):
    """Two camera strings the same, numbers to a relative tolerance."""
    ta, tb = a.split(), b.split()
    if len(ta) != len(tb):
        return False
    for x, y in zip(ta, tb):
        try:
            fx, fy = float(x), float(y)
        except ValueError:
            if x != y:
                return False
            continue
        if abs(fx - fy) > rel * max(1.0, abs(fx), abs(fy)):
            return False
    return True


def highlight(plain, selected):
    """The pixels the selection turned its colour (green), at full
    resolution: their count and box. Not every pixel the selection changed:
    it redraws thin edges all over the object too (in both builds), and a
    box of those, sampled, moved by 18 px on one antialiased row."""
    xs, ys = [], []
    w, h = plain.width(), plain.height()
    for y in range(h):
        for x in range(w):
            p, q = plain.pixel(x, y), selected.pixel(x, y)
            d = abs(((p >> 16) & 255) - ((q >> 16) & 255)) \
                + abs(((p >> 8) & 255) - ((q >> 8) & 255)) + abs((p & 255) - (q & 255))
            r, g, b = (q >> 16) & 255, (q >> 8) & 255, q & 255
            if d > TOLERANCE and g > r + 40 and g > b + 40:
                xs.append(x)
                ys.append(y)
    if not xs:
        return 0, None
    return len(xs), (min(xs), min(ys), max(xs), max(ys))


def one_build(name, shape, instancing, select, camera=None):
    """Everything one build is asked, while its document's view is active,
    and the document closed after: the next build gets the same window."""
    kind = "inst" if instancing else "flat"
    shot = os.path.join(OUT, "%s-%s" % (name, kind))
    doc, obj, view = show(name + kind.title(), shape, instancing)
    out = {"roots": instanced(obj.ViewObject), "pics": [],
           "fitted": view.getCamera(), "box": scene_box(obj.ViewObject, view)}
    if camera is not None:
        # the flat build's camera: the pictures compare the drawing alone
        view.setCamera(camera)
        wait(0.5)
    out["pics"].append(settled(view, shot + "-plain.png"))
    direction = FreeCAD.Vector(*view.getViewDirection()).normalize()
    points = centres(obj.Shape, direction)
    out["picks"] = picks(view, points)
    out["leaves"] = [len(leaf.Faces) for leaf in leaves(obj.Shape)]
    # the selection before the per-face colours: in the plain grey picture
    # nothing but the highlight is green (a green face of the palette, its
    # edges redrawn by the selection, counted as highlight in 'empty')
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Shape", "Face%d" % select)
    wait(0.5)
    selected = settled(view, shot + "-selected.png")
    FreeCADGui.Selection.clearSelection()
    wait(0.5)
    colours(obj)
    out["pics"].append(settled(view, shot + "-colours.png"))
    out["pics"].append(selected)
    FreeCAD.closeDocument(doc.Name)
    wait(0.5)
    return out


def numbering(shape):
    """The global face numbering against the leaves taken depth first in
    the order the compound holds them, which is the walk the fix makes:
    for a face of each leaf (so of each depth), global FaceN is the leaf's
    local face, the same face, its centre the same through the composed
    location. Needs no view."""
    bad, seen, base = [], 0, 0
    for path, leaf in paths(shape):
        for local in sorted({1, len(leaf.Faces)}):
            g = shape.Faces[base + local - 1]
            f = leaf.Faces[local - 1]
            seen += 1
            if not g.isSame(f) or (g.CenterOfMass - f.CenterOfMass).Length > 1e-6:
                bad.append("Face%d: leaf %s Face%d" % (base + local, path, local))
        base += len(leaf.Faces)
    return seen, bad


def paths(shape, path=()):
    out = []
    for k, child in enumerate(shape.childShapes()):
        if child.ShapeType == "Compound":
            out.extend(paths(child, path + (k,)))
        else:
            out.append((path + (k,), child))
    return out


def run_case(name, shape):
    seen, bad = numbering(shape)
    depths = sorted({len(p) for p, _ in paths(shape)})
    check("%s: global FaceN is the leaves' faces in walk order, at every depth" % name,
          not bad and seen > 0,
          "%d faces checked, leaves at depths %s%s" % (seen, depths, "; wrong: %s" % bad[:3] if bad else ""))
    counts = [len(leaf.Faces) for leaf in leaves(shape)]
    # the highlight: the last leaf's first face
    last = sum(counts[:-1]) + 1
    flat = one_build(name, shape, False, last)
    inst = one_build(name, shape, True, last, flat["fitted"])
    check("%s: built instanced" % name, inst["roots"] > 0,
          "instanced face root holds %d (flat build: %d)" % (inst["roots"], flat["roots"]))
    b = shape.BoundBox
    want = [round(v, 3) for v in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)]
    # Coin bounds an instance by its local box transformed: a rotated
    # instance of a part whose box is not tight under that rotation (a
    # cylinder's square box) gets a larger box than the shape's own. The
    # instanced box holds the shape's, and is no more than that larger.
    inside = all(i <= w + 1e-3 for i, w in zip(inst["box"][:3], want[:3])) \
        and all(i >= w - 1e-3 for i, w in zip(inst["box"][3:], want[3:]))
    diag = b.DiagonalLength
    extra = max(abs(x - y) for x, y in zip(inst["box"], want))
    check("%s: the scene's bounding box holds the shape's, at most 5%% of its "
          "diagonal larger" % name, inside and extra <= 0.05 * diag,
          "instanced %s, flat %s, shape %s (%.3f larger, diagonal %.1f)"
          % (inst["box"], flat["box"], want, extra, diag))
    tight = extra <= 1e-3
    same = cameras_agree(inst["fitted"], flat["fitted"])
    check("%s: fitAll sets the camera the flat build gets%s"
          % (name, "" if tight else " (n/a: the boxes differ, see above)"),
          same or not tight,
          "" if same else "instanced %s | flat %s" % (
              inst["fitted"].replace("\n", " ")[-140:], flat["fitted"].replace("\n", " ")[-140:]))
    fp, ip = flat["picks"], inst["picks"]
    note("INFO %s: %d of %d faces picked, %d skipped as seen edge-on"
         % (name, len(fp), len(shape.Faces), len(shape.Faces) - len(fp)))
    same = [i for i in fp if fp[i] == ip.get(i)]
    check("%s: every face centre picks what the flat build picks" % name,
          len(same) == len(fp),
          "%d of %d; first differing %s" % (
              len(same), len(fp), [(i, fp[i], ip.get(i)) for i in fp if fp[i] != ip.get(i)][:4]))
    base, hit = 0, []
    for count in inst["leaves"]:
        hit.append(any(ip.get(i) == "Face%d" % i for i in range(base + 1, base + count + 1)))
        base += count
    check("%s: some face of every leaf picks itself" % name, bool(hit) and all(hit),
          "leaves picked %s" % hit)
    for what, a, b in zip(("plain", "per-face colours"), flat["pics"], inst["pics"]):
        share = differs(a, b)
        check("%s: the picture, %s, matches the flat build's" % (name, what),
              share <= SHARE, "%.4f of the pixels differ" % share)
    # the highlight: on the same place in both (the instanced build draws
    # its edges a little thinner, so the pictures are not compared whole)
    fn, fb = highlight(flat["pics"][0], flat["pics"][2])
    inn, ib = highlight(inst["pics"][0], inst["pics"][2])
    near = fb is not None and ib is not None \
        and max(abs(x - y) for x, y in zip(fb, ib)) <= 2 and abs(fn - inn) <= 0.05 * fn
    check("%s: Face%d selected is highlighted where the flat build highlights it"
          % (name, last), near, "flat %d px in %s, instanced %d px in %s" % (fn, fb, inn, ib))


def main():
    old = PART.GetBool("ShapeInstancing", True)
    had = "ShapeInstancing" in PART.GetBools()
    try:
        VIEW.SetBool("ShowNaviCube", False)
        # a case nobody scores first: the first window settles on it
        one_build("warmup", Part.makeCompound([Part.makeBox(5, 5, 5)]), False, 1)
        for name, shape in cases():
            try:
                run_case(name, shape)
            except Exception:
                note("ABORT %s: %s" % (name, traceback.format_exc().replace("\n", " | ")))
        made = CLAIMS["made"]
        check("every case made its claims", made == PER_CASE * len(cases()),
              "%d of %d" % (made, PER_CASE * len(cases())))
    except Exception:
        note("ABORT main: %s" % traceback.format_exc().replace("\n", " | "))
    finally:
        if had:
            PART.SetBool("ShapeInstancing", old)
        else:
            PART.RemBool("ShapeInstancing")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1000, main)
