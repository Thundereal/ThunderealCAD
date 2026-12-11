"""The drain claims an instanced compound's leaves; it meshes none of them itself.

A progressive load builds its Part visuals in slices on the GUI thread. A
build that would mesh hands its shape to the pre-mesh as a claim and parks
(register 298, docs/DocumentLoad.md sec 18.21). The instanced build -- a
compound in which a part repeats, each distinct part meshed once and drawn
under one transform per place -- meshed its distinct leaves itself, on the
GUI thread, once register 300 let compounds of compounds take it. Now a
drain build the instanced build takes claims the distinct leaves whose
resident mesh does not answer its ask, those on screen first, and parks
(register 298 step 3).

Files made by a headless FreeCADCmd (no meshes in them), opened in one
process: progressive load and the pre-mesh on, render cache mode 3 with the
render engine, shape instancing on. Plates of round holes, extruded, are
the leaves; their face counts tell them apart (P 46, Q 36, R 26).

shared -- "Nest1" and "Nest2", each [[P, Q], [P moved]], Nest2 beside
Nest1; the two hold the same leaves after the open's parse. While a claim
is out a second 3D view of the document is opened. Asserted: the drain
meshed nothing itself (no call "a shape a view shows" from the open to the
drain's end); the two distinct leaves were meshed once each (two calls "a
shape pre-meshed at an open"), not once per object; both objects are built
instanced; the GUI thread's longest gap is under 2.5 times the open's; the
second view was opened while a claim was out. Then the picture: the same
file opened with shape instancing off, its view fitted, that camera set
explicitly on it and on the instanced document's view (claimed held in
both, near and far aside: a view sets those to its scene at every frame),
and the two pictures compared, shaded: the instanced build draws its edges
a little thinner, which on these plates of holes alone came to 0.35%.

fallback -- [[P, Q, R], [P moved]], the one view looking at empty space
before the drain's first slice: the drain meshed nothing itself, and the
claim's order from its log line is P, Q, R (none on screen, so by
instances, then the compound's order); and the view provider's
leafClaimOrder() -- the claim's own function, run dry -- answers the same
for the same views.

The on-screen rule, through leafClaimOrder() on that document after its
drain, the views made and arranged first with the event loop free. Each
row then sets its cameras with near 1 and far 100 -- what a view's
autoclipping leaves before it has drawn a leaf that lies 500 away -- and
asks at once, before any frame: a leaf in ANY visible 3D view of the
document is on screen, whatever its depth. Then a frame is let through and
the row asks again (the control: a drawn view's near and far reach the
leaf). Rows: none (the only view minimized: no view visible -> P Q R);
ortho (one view, at R -> R P Q); perspective (one perspective view, at Q
-> Q P R); tiled (two tiled views, at R and at Q -> Q R P); minimized (the
same with the view at Q minimized -> R P Q); hidden tab (tabbed, the tab
shown at empty space, a second view at Q in a tab not shown -> P Q R);
other document (the view at empty space, another document's visible view
looking where Q is -> P Q R). (A split view's cells are judged by the
cell the view is shown in -- the cell's view itself is kept hidden behind
the area's one canvas -- but no row drives a split here: the test's
Std_ViewSplitRight stayed a no-op.)

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Scored against the tree before the change: see the commit
message.
"""
import os
import re
import shutil
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = "a shape a view shows"
PREMESH = "a shape pre-meshed at an open"
VISUAL = re.compile(r"progressive load (\S+): (\d+) of (\d+) visuals")
CLAIM = re.compile(r"claims (\d+) of (\d+) distinct leaves for the instanced build, "
                   r"in order \(faces\): (.*)$")
# the leaves: holes in a plate, so faces = holes + 6
HOLES = {"P": 40, "Q": 30, "R": 20}
FACES = {k: v + 6 for k, v in HOLES.items()}
NAMES = {v: k for k, v in FACES.items()}
GAP_RATIO = 2.5
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
PART = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Part")
# where the leaves are (x, y of a camera looking down at one)
AT = {"P": (40, 40), "Q": (-365, 35), "R": (430, 30), "empty": (-5000, -5000)}

MAKER = r"""
import math
import FreeCAD, Part
V = FreeCAD.Vector


def plate(holes, tag):
    side = int(math.ceil(math.sqrt(holes)))
    pitch = 10.0 + 0.001 * tag
    size = pitch * (side + 1)
    wires = [Part.makePolygon([V(0, 0, 0), V(size, 0, 0), V(size, size, 0), V(0, size, 0),
                               V(0, 0, 0)])]
    for k in range(holes):
        circle = Part.Circle(V(pitch * (k %% side + 1), pitch * (k // side + 1), 0),
                             V(0, 0, 1), 3.0)
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(V(0, 0, 2))


KIND = %r
TAG = %d
doc = FreeCAD.newDocument("Leaves")
P = plate(%d, TAG)
Q = plate(%d, TAG).translated(V(-400, 0, 0))
if KIND == "shared":
    nest = Part.makeCompound([Part.makeCompound([P, Q]),
                              Part.makeCompound([P.translated(V(0, 0, 10))])])
    one = doc.addObject("Part::Feature", "Nest1")
    one.Shape = nest
    two = doc.addObject("Part::Feature", "Nest2")
    two.Shape = nest.copy(False)
    two.Placement.Base = V(0, 300, 0)
else:
    R = plate(%d, TAG).translated(V(400, 0, 0))
    obj = doc.addObject("Part::Feature", "Nest")
    obj.Shape = Part.makeCompound([Part.makeCompound([P, Q, R]),
                                   Part.makeCompound([P.translated(V(0, 0, 10))])])
doc.recompute()
doc.saveAs(%r)
print("MADE")
"""

state = {"drained": False, "claims": []}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if VISUAL.search(msg):
        state["drained"] = True
    m = CLAIM.search(msg)
    if m:
        state["claims"].append(m.group(3).strip())


def calls():
    return dict(Part.meshServiceInfo().get("Calls", {}))


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def make(kind, tag):
    path = os.path.join(OUT, "leaves-%s.FCStd" % kind)
    script = os.path.join(OUT, "make-%s.py" % kind)
    with open(script, "w", encoding="utf-8") as f:
        f.write(MAKER % (kind, tag, HOLES["P"], HOLES["Q"], HOLES["R"], path))
    from freecad import hiddenprocess
    cmd = FreeCAD.ConfigGet("ExeName") + "Cmd"
    exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd + ".exe")
    if not os.path.exists(exe):
        exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd)
    proc = hiddenprocess.run([exe, script], capture_output=True, text=True, timeout=300)
    if not os.path.exists(path):
        raise RuntimeError("not made: rc %s %s" % (proc.returncode, proc.stderr[-400:]))
    return path


def camera_at(where, perspective=False, near=1, far=100):
    """A camera at height 500 looking down at a place; near and far as given
    (by default leaving out what lies 500 away, as before a first frame)."""
    x, y = AT[where]
    if perspective:
        return ("#Inventor V2.1 ascii\nPerspectiveCamera {\n viewportMapping ADJUST_CAMERA\n"
                " position %g %g 500\n orientation 0 0 1 0\n nearDistance %g\n"
                " farDistance %g\n aspectRatio 1\n focalDistance 500\n heightAngle 0.2\n}\n"
                % (x, y, near, far))
    return ("#Inventor V2.1 ascii\nOrthographicCamera {\n viewportMapping ADJUST_CAMERA\n"
            " position %g %g 500\n orientation 0 0 1 0\n nearDistance %g\n farDistance %g\n"
            " aspectRatio 1\n focalDistance 500\n height 120\n}\n" % (x, y, near, far))


def same_camera(a, b, rel=1e-4):
    """The same camera but for near and far, which a view sets to its scene
    at every frame (autoclipping); numbers to a relative tolerance, as a
    camera written out again differs in its last digits."""
    def words(text):
        return [w for line in text.splitlines()
                if line.split()[:1] not in (["nearDistance"], ["farDistance"])
                for w in line.split()]
    ta, tb = words(a), words(b)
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


def shaded(doc):
    """Faces only: the instanced build draws its edges a little thinner
    (shape-instancing-nested.py), and these plates are mostly hole edges."""
    for obj in doc.Objects:
        if hasattr(obj.ViewObject, "DisplayMode"):
            obj.ViewObject.DisplayMode = "Shaded"


def field(camera, name):
    for line in camera.splitlines():
        parts = line.split()
        if parts and parts[0] == name:
            return float(parts[1])
    return None


def instanced_root(vp):
    from pivy import coin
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


def drain(began, deadline=120):
    """The event loop turned until the drain has ended; the longest gap."""
    longest, last = 0.0, time.monotonic()
    while not state["drained"] and time.monotonic() - began < deadline:
        QtWidgets.QApplication.processEvents()
        now = time.monotonic()
        longest = max(longest, now - last)
        last = now
        time.sleep(0.005)
    pump(0.5)
    return longest


def mdi():
    return FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)


def aim(sub, camera):
    """A view's camera, the view reached through its sub-window (Python
    wrappers of one view are new objects at every ask)."""
    mdi().setActiveSubWindow(sub)
    view = FreeCADGui.activeView()
    view.setAnimationEnabled(False)
    view.setCamera(camera)
    return view.getCamera()


def new_view(doc_name):
    """A second 3D view of the document; waits for its sub-window."""
    area = mdi()
    count = len(area.subWindowList())
    FreeCADGui.runCommand("Std_ViewCreate", 0)
    end = time.monotonic() + 5
    while len(area.subWindowList()) == count and time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
    return area.subWindowList()[-1] if len(area.subWindowList()) > count else None


def order_names(order):
    return "".join(NAMES.get(f, "?") for f, _, _ in order)


def open_case(kind, tag, path=None):
    state["drained"] = False
    del state["claims"][:]
    path = path or make(kind, tag)
    before = calls()
    t0 = time.monotonic()
    doc = FreeCAD.openDocument(path)
    return doc, before, time.monotonic() - t0


def shared(tag):
    doc, before, opened = open_case("shared", tag)
    began = time.monotonic()
    while not state["claims"] and not state["drained"] and time.monotonic() - began < 30:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)
    second = bool(state["claims"]) and not state["drained"]
    if second:
        FreeCADGui.runCommand("Std_ViewCreate", 0)
    gap = drain(began)
    after = calls()
    view_calls = after.get(VIEW, 0) - before.get(VIEW, 0)
    premesh = after.get(PREMESH, 0) - before.get(PREMESH, 0)
    roots = {o.Name: instanced_root(o.ViewObject) for o in doc.Objects}
    note("INFO shared: open %.3f s, longest gap %.3f s, calls '%s' %d, '%s' %d, claims %s, roots %s"
         % (opened, gap, VIEW, view_calls, PREMESH, premesh, state["claims"], roots))
    check("shared: the drain ended", state["drained"])
    check("shared: the drain meshed nothing itself", view_calls == 0,
          "%d calls '%s'" % (view_calls, VIEW))
    check("shared: the two distinct leaves were meshed once each, not once per object",
          premesh == 2, "%d calls '%s'" % (premesh, PREMESH))
    check("shared: both objects are built instanced",
          len(roots) == 2 and all(r > 0 for r in roots.values()), roots)
    bound = GAP_RATIO * opened
    check("shared: the GUI thread was not held", gap <= bound,
          "longest gap %.3f s, bound %.3f s (the open %.3f s)" % (gap, bound, opened))
    check("shared: a second 3D view was opened while a claim was out", second, state["claims"])
    path = doc.FileName
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    pump(0.5)

    # the picture: one explicit camera, the flat build's fit, on both
    flat_path = os.path.join(OUT, "leaves-shared-flat.FCStd")
    shutil.copyfile(path, flat_path)
    PART.SetBool("ShapeInstancing", False)
    try:
        flat_doc, _, _ = open_case("shared", tag, flat_path)
        drain(time.monotonic())
        view = FreeCADGui.getDocument(flat_doc.Name).activeView()
        view.setAnimationEnabled(False)
        shaded(flat_doc)
        view.viewIsometric()
        view.fitAll()
        pump(1.0)
        camera = view.getCamera()
        view.setCamera(camera)
        pump(1.0)
        held_flat = view.getCamera()
        view.saveImage(os.path.join(OUT, "shared-flat.png"), 480, 360, "#ffffff")
        flat = QtGui.QImage(os.path.join(OUT, "shared-flat.png"))
        FreeCAD.closeDocument(flat_doc.Name)
    finally:
        PART.RemBool("ShapeInstancing")
    pump(0.5)
    inst_doc, _, _ = open_case("shared", tag, path)
    drain(time.monotonic())
    view = FreeCADGui.getDocument(inst_doc.Name).activeView()
    view.setAnimationEnabled(False)
    shaded(inst_doc)
    view.setCamera(camera)
    pump(1.0)
    held_inst = view.getCamera()
    roots = {o.Name: instanced_root(o.ViewObject) for o in inst_doc.Objects}
    view.saveImage(os.path.join(OUT, "shared-instanced.png"), 480, 360, "#ffffff")
    inst = QtGui.QImage(os.path.join(OUT, "shared-instanced.png"))
    held = same_camera(held_flat, camera) and same_camera(held_inst, camera)
    check("shared: the one camera held in both views (near and far aside)", held,
          "" if held else "flat %s | instanced %s"
          % (held_flat.replace("\n", " ")[-160:], held_inst.replace("\n", " ")[-160:]))
    share = differs(inst, flat)
    check("shared: the instanced picture is the flat one under that camera", share <= 0.003,
          "%.4f of the pixels differ; instanced roots %s" % (share, roots))
    FreeCAD.closeDocument(inst_doc.Name)
    pump(0.5)


def differs(a, b):
    if a.isNull() or b.isNull() or a.size() != b.size():
        return 1.0
    n = 0
    for y in range(0, a.height(), 2):
        for x in range(0, a.width(), 2):
            p, q = a.pixel(x, y), b.pixel(x, y)
            d = abs(((p >> 16) & 255) - ((q >> 16) & 255)) \
                + abs(((p >> 8) & 255) - ((q >> 8) & 255)) + abs((p & 255) - (q & 255))
            if d > 60:
                n += 1
    return n / float((a.width() // 2) * (a.height() // 2))


def fallback(tag):
    doc, before, opened = open_case("fallback", tag)
    sub = mdi().subWindowList()[-1]
    aim(sub, camera_at("empty", near=1, far=1000))
    early = list(state["claims"])
    drain(time.monotonic())
    after = calls()
    view_calls = after.get(VIEW, 0) - before.get(VIEW, 0)
    check("fallback: the camera was set before the first claim", not early, early)
    check("fallback: the drain ended", state["drained"])
    check("fallback: the drain meshed nothing itself", view_calls == 0,
          "%d calls '%s'" % (view_calls, VIEW))
    logged = [int(x.split()[0]) for x in state["claims"][0].split(",")] if state["claims"] else []
    check("fallback: the leaves were claimed P Q R (none on screen: by instances)",
          logged == [FACES["P"], FACES["Q"], FACES["R"]],
          "claimed %s" % "".join(NAMES.get(f, "?") for f in logged))
    vp = doc.getObject("Nest").ViewObject
    dry = vp.leafClaimOrder()
    check("fallback: leafClaimOrder() answers what the claim did",
          [f for f, _, _ in dry] == logged, "dry %s, claimed %s" % (dry, logged))
    return doc


def rule_rows(doc):
    """The on-screen rule through leafClaimOrder(), asked before a frame
    (near and far leaving the leaves out) and again after one."""
    area = mdi()
    vp = doc.getObject("Nest").ViewObject
    own = [s for s in area.subWindowList() if s.widget() and doc.Label in s.widget().windowTitle()]
    first = own[0]

    def ask(row, want, views, minimize=()):
        """Aim each view, minimize those named, make the last aimed one that
        is not minimized the active one, and ask -- with no frame between."""
        cams = [aim(sub, cam) for sub, cam in views]
        for sub in minimize:
            sub.showMinimized()
        shown = [sub for sub, _ in views if sub not in minimize]
        if shown:
            area.setActiveSubWindow(shown[-1])
        note("INFO %s: %s" % (row, ", ".join(
            "%s visible %s" % (sub.widget().windowTitle(), sub.widget().isVisible())
            for sub, _ in views)))
        dry = vp.leafClaimOrder()
        fars = [field(c, "farDistance") for c in cams]
        check("%s: before a frame the views' near and far leave the leaves out" % row,
              all(f is not None and f < 400 for f in fars), "farDistance %s" % fars)
        check("%s: claimed %s before a frame" % (row, want), order_names(dry) == want,
              "order %s %s" % (order_names(dry), dry))
        pump(1.0)
        again = vp.leafClaimOrder()
        check("%s: claimed %s after a frame (the control)" % (row, want),
              order_names(again) == want, "order %s %s" % (order_names(again), again))

    def arrange(mode, tile=False):
        area.setViewMode(mode)
        if tile:
            area.tileSubWindows()
        pump(0.5)

    # none: the only view minimized, no 3D view visible
    arrange(QtWidgets.QMdiArea.SubWindowView)
    ask("none", "PQR", [(first, camera_at("R"))], minimize=[first])
    first.showNormal()
    pump(0.5)
    # ortho and perspective, one view
    ask("ortho", "RPQ", [(first, camera_at("R"))])
    ask("perspective", "QPR", [(first, camera_at("Q", perspective=True))])
    # tiled: two views of the document
    second = new_view(doc.Name)
    check("tiled: a second view of the document was made", second is not None)
    if second is None:
        return
    arrange(QtWidgets.QMdiArea.SubWindowView, tile=True)
    ask("tiled", "QRP", [(first, camera_at("R")), (second, camera_at("Q"))])
    ask("minimized", "RPQ", [(first, camera_at("R")), (second, camera_at("Q"))],
        minimize=[second])
    second.showNormal()
    pump(0.5)
    # hidden tab: tabbed, the first view's tab shown
    arrange(QtWidgets.QMdiArea.TabbedView)
    area.setActiveSubWindow(first)
    pump(0.5)
    note("INFO hidden tab: first visible %s, second visible %s"
         % (first.widget().isVisible(), second.widget().isVisible()))
    ask("hidden tab", "PQR", [(second, camera_at("Q")), (first, camera_at("empty"))])
    # another document's visible view looking where Q is
    second.close()
    other = FreeCAD.newDocument("OtherDoc")
    pump(0.5)
    other_sub = area.subWindowList()[-1]
    arrange(QtWidgets.QMdiArea.SubWindowView, tile=True)
    ask("other document", "PQR", [(other_sub, camera_at("Q")), (first, camera_at("empty"))])
    FreeCAD.closeDocument(other.Name)


def main():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetBool(
            "ShowNaviCube", False)
        RENDER.SetBool("ProgressiveLoad", True)
        RENDER.SetBool("PreMeshOnLoad", True)
        RENDER.SetInt("CoarseDeferFaces", 100000)
        FreeCAD.setLogLevel("Part", "Log")
        FreeCAD.Console.AttachObserver(observe)
        try:
            doc = fallback(2)
            rule_rows(doc)
        except Exception:
            note("ABORT order: %s" % traceback.format_exc().replace("\n", " | "))
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        pump(0.5)
        try:
            shared(1)
        except Exception:
            note("ABORT shared: %s" % traceback.format_exc().replace("\n", " | "))
    except Exception:
        note("ABORT main: %s" % traceback.format_exc().replace("\n", " | "))
    finally:
        RENDER.RemInt("CoarseDeferFaces")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
