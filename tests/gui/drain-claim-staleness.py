"""A drain build's claim in flight, and the document changing under it.

A progressive load builds its Part visuals in slices on the GUI thread. A
build that would mesh hands its shape to the pre-mesh as a claim of its own
and parks; a worker meshes a private twin of the shape, in a mesh helper,
and the drain builds the visual once the mesh is on the shape (register 298,
docs/DocumentLoad.md sec 18.21). While the claim is out, anything can happen
to the document. This takes each of those in turn, with the claim out.

The shape: "Nest", a compound of a plate of round holes, a second one, the
first plate again (one TShape, moved) and one face of the first -- 978
faces, a second or so to mesh. It qualifies for the instanced build by its
shape (a part repeats), so the open's pre-mesh leaves it, but the build
refuses it -- the loose face is numbered inside the first plate already, so
the leaves' numbering is not contiguous -- and builds it flat: so it is the drain's own build that
claims it. Each case opens its own file, made by a headless FreeCADCmd so
that it holds no meshes, and acts once the claim has gone to the helper
(the mesh service counted its call) and the drain has not ended.

The cases, and what is asserted of each:
  - close: the document is closed. No document is left, the process lives.
  - delete: Nest is deleted. The drain ends, Nest is gone.
  - recompute: Nest is given a new shape. The drain ends, and the visual is
    of the new shape (its box) with the new shape meshed.
  - deviation: Nest's Deviation is changed. The drain ends with the visual
    built. (With the bgfx renderer the ask is a mesh level's, which the
    Deviation does not enter; the case is that the change comes while the
    claim is out.)
  - killed: the helper dies meshing Nest's twin (FC_TEST_PREMESH_CRASH_FACES,
    Part::meshShape's crashForTest). The drain ends, the death is counted
    once, and the process lives; Nest is left unmeshed, as a shape that
    killed a helper is today.
With GT_NEST=nested (its own row) Nest is [[A, B], [A moved]], which the
instanced build takes: the claims are its distinct leaves' (register 298
step 3), and killed names the leaf A.
And for all of them: a claim was out when the case acted (else the case did
not arise). The killed case does not act -- the helper's death is its event,
and a helper told to die at once can die, and the drain end, before any
moment the row could pick: on a Mac it did, inside the 50 ms the other
cases wait (register 844). Its claim is that the mesh service took the
claim, counted when the case has settled. After the cases a file of the same kind is opened and left
alone: its drain ends, every claim made is meshed and none failed -- so no
claim of the cases before was left over to take its place.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Scored against the tree before the change: see the commit
message.
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PATH = os.path.join(OUT, "claim-%d.FCStd")
HOLES = int(os.environ.get("GT_HOLES", "320"))
CASES = ["close", "delete", "recompute", "deviation", "killed", "control"]
# "loose-face": Nest is [plate A, plate B, A moved, a face of A], which the
# instanced build refuses, so the flat build claims it whole; "nested"
# (its own row): [[A, B], [A moved]], which the instanced build takes, so the
# drain claims its distinct leaves, A and B (register 298 step 3). B has one
# hole fewer there, so the crash hook's count names A alone.
NEST = os.environ.get("GT_NEST", "loose-face")
# the faces the crash hook counts (TopExp_Explorer): loose-face -- three
# plates and the loose face counted again; nested -- the leaf A
FACES = HOLES + 6 if NEST == "nested" else 3 * (HOLES + 6) + 1
PREMESH = "a shape pre-meshed at an open"
CRASH = "FC_TEST_PREMESH_CRASH_FACES"

VISUAL = re.compile(r"progressive load (\S+): (\d+) of (\d+) visuals in (\d+) slices")
MESHED = re.compile(r"pre-mesh (\S+): (\d+) of (\d+) claimed shapes meshed in ([-+.\de]+)s, "
                    r"(\d+) failed")

MAKER = r'''
import math
import FreeCAD, Part

HOLES = %d
NEST = %r


def plate(index, case, holes=HOLES):
    side = int(math.ceil(math.sqrt(holes)))
    pitch = 10.0 + 0.01 * index + 0.001 * case
    size = pitch * (side + 1)
    wires = [Part.makePolygon([FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(size, 0, 0),
                               FreeCAD.Vector(size, size, 0), FreeCAD.Vector(0, size, 0),
                               FreeCAD.Vector(0, 0, 0)])]
    for k in range(holes):
        circle = Part.Circle(FreeCAD.Vector(pitch * (k %% side + 1), pitch * (k // side + 1), 0),
                             FreeCAD.Vector(0, 0, 1), 3.0)
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(FreeCAD.Vector(0, 0, 2))


def nest(case, base=0):
    first = plate(base, case)
    if NEST == "nested":
        return Part.makeCompound([
            Part.makeCompound([first, plate(base + 1, case, HOLES - 1)]),
            Part.makeCompound([first.translated(FreeCAD.Vector(0, 0, 10))])])
    return Part.makeCompound([first, plate(base + 1, case),
                              first.translated(FreeCAD.Vector(0, 0, 10)), first.Faces[0]])


for case in range(%d):
    doc = FreeCAD.newDocument("Claim")
    obj = doc.addObject("Part::Feature", "Nest")
    obj.Shape = nest(case)
    doc.recompute()
    doc.saveAs(%r %% case)
    FreeCAD.closeDocument(doc.Name)
# the recompute case's new shape, saved alone: made here, not by the GUI
nest(99, 10).exportBrep(%r)
print("MADE")
'''

state = {"done": False, "case": -1, "cur": None, "results": {}}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def info():
    return Part.meshServiceInfo()


def observe(notifier, msg, level):
    cur = state["cur"]
    if cur is None:
        return
    m = VISUAL.search(msg)
    if m and m.group(1) == cur.get("name") and "drained" not in cur:
        cur["drained"] = (int(m.group(2)), int(m.group(3)))
        QtCore.QTimer.singleShot(0, settled)
        return
    m = MESHED.search(msg)
    if m and m.group(1) == cur.get("name"):
        cur["meshed"] = (int(m.group(2)), int(m.group(3)), int(m.group(5)))


def next_case():
    if state["done"]:
        return
    try:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        os.environ.pop(CRASH, None)
        state["case"] += 1
        if state["case"] >= len(CASES):
            verdict()
            return
        kind = CASES[state["case"]]
        cur = {"kind": kind, "info0": info(), "acted": False}
        state["cur"] = cur
        if kind == "killed":
            os.environ[CRASH] = str(FACES)
        doc = FreeCAD.openDocument(PATH % state["case"])
        cur["name"] = doc.Name
        if kind not in ("control", "killed"):
            watch(state["case"], time.monotonic())
        case = state["case"]
        QtCore.QTimer.singleShot(60000, lambda: unfinished(case))
    except Exception:
        note("ABORT case %d:\n%s" % (state["case"], traceback.format_exc()))
        finish()


def watch(case, began):
    """Act once the claim has gone to the helper, and the drain has not
    ended"""
    cur = state["cur"]
    if state["done"] or state["case"] != case or cur is None or cur["acted"]:
        return
    if "drained" in cur:
        note("INFO case %s: the drain ended before a claim was out" % cur["kind"])
        return
    calls = info().get("Calls", {}).get(PREMESH, 0) - cur["info0"].get("Calls", {}).get(
        PREMESH, 0)
    if calls < 1:
        if time.monotonic() - began < 20:
            QtCore.QTimer.singleShot(10, lambda: watch(case, began))
        return
    # out to the helper: give it a moment to be in the mesher
    QtCore.QTimer.singleShot(50, lambda: act(case))


def act(case):
    cur = state["cur"]
    if state["done"] or state["case"] != case or cur is None:
        return
    try:
        cur["outWhenActed"] = "drained" not in cur
        cur["acted"] = True
        kind = cur["kind"]
        doc = FreeCAD.getDocument(cur["name"])
        if kind == "close":
            FreeCAD.closeDocument(cur["name"])
            cur["left"] = cur["name"] in FreeCAD.listDocuments()
            # no drain line comes for a closed document
            QtCore.QTimer.singleShot(2000, settled)
        elif kind == "delete":
            doc.removeObject("Nest")
        elif kind == "recompute":
            shape = Part.Shape()
            shape.importBrep(os.path.join(OUT, "claim-new.brep"))
            cur["unmeshed"] = Part.meshDigest(shape)
            cur["newBox"] = shape.BoundBox
            doc.getObject("Nest").Shape = shape
            doc.recompute()
        elif kind == "deviation":
            vobj = doc.getObject("Nest").ViewObject
            vobj.Deviation = 0.2 if abs(vobj.Deviation - 0.2) > 1e-6 else 0.3
    except Exception:
        note("ABORT acting on case %s:\n%s" % (cur["kind"], traceback.format_exc()))
        finish()


def unfinished(case):
    cur = state["cur"]
    if state["case"] == case and cur is not None and not state["done"]:
        note("ABORT case %d (%s): it did not settle: %s" % (case, cur["kind"], cur))
        finish()


def settled():
    cur = state["cur"]
    if cur is None or state["done"] or "settled" in cur:
        return
    cur["settled"] = True
    state["cur"] = None
    try:
        i0, i1 = cur["info0"], info()
        cur["died"] = i1["Died"] - i0["Died"]
        cur["calls"] = (i1.get("Calls", {}).get(PREMESH, 0)
                        - i0.get("Calls", {}).get(PREMESH, 0))
        kind = cur["kind"]
        doc = FreeCAD.listDocuments().get(cur["name"]) if kind != "close" else None
        nest = doc.getObject("Nest") if doc else None
        if nest:
            box = nest.ViewObject.getBoundingBox()
            cur["built"] = box.isValid() and box.DiagonalLength > 0
            cur["box"] = box
            cur["digest"] = Part.meshDigest(nest.Shape)
            cur["shapeBox"] = nest.Shape.BoundBox
        cur["nest"] = nest is not None
        state["results"][kind] = cur
        note("INFO case %s: out when acted %s, drained %s, pre-mesh %s, died %d, claims"
             " taken by the mesh service %d"
             % (kind, cur.get("outWhenActed"), cur.get("drained"), cur.get("meshed"),
                cur["died"], cur["calls"]))
    except Exception:
        note("ABORT after case %s:\n%s" % (cur["kind"], traceback.format_exc()))
        finish()
        return
    QtCore.QTimer.singleShot(700, next_case)


def same_box(a, b, tol=1e-3):
    return (abs(a.XMin - b.XMin) < tol and abs(a.YMin - b.YMin) < tol
            and abs(a.ZMin - b.ZMin) < tol and abs(a.XMax - b.XMax) < tol
            and abs(a.YMax - b.YMax) < tol and abs(a.ZMax - b.ZMax) < tol)


def verdict():
    try:
        res = state["results"]
        for kind in CASES[:-1]:
            r = res.get(kind)
            if kind == "killed":
                if not check("killed: the claim went to the helper (the mesh service took it)",
                             bool(r and r.get("calls", 0) >= 1), r and r.get("calls")):
                    continue
            elif not check("%s: a claim was out when the case acted" % kind,
                           bool(r and r.get("outWhenActed")), r and r.get("outWhenActed")):
                continue
            if kind == "close":
                check("close: no document is left", not r["left"])
            elif kind == "delete":
                check("delete: the drain ended and Nest is gone",
                      r.get("drained") is not None and not r["nest"], r.get("drained"))
            elif kind == "recompute":
                check("recompute: the drain ended with the visual of the new shape",
                      r.get("drained") is not None and r.get("built")
                      and same_box(r["box"], r["shapeBox"])
                      and same_box(r["shapeBox"], r["newBox"]),
                      "visual %s, shape %s" % (r.get("box"), r.get("shapeBox")))
                check("recompute: the new shape is meshed",
                      r.get("digest") is not None and r["digest"] != r["unmeshed"])
            elif kind == "deviation":
                check("deviation: the drain ended with the visual built",
                      r.get("drained") is not None and r.get("built"), r.get("drained"))
            elif kind == "killed":
                check("killed: the drain ended, the helper's death counted once",
                      r.get("drained") is not None and r["died"] == 1,
                      "drained %s, died %d" % (r.get("drained"), r["died"]))
        r = res.get("control")
        meshed = r and r.get("meshed")
        check("control: a later load drains, every claim meshed, none failed",
              bool(r and r.get("drained") and meshed and meshed[0] == meshed[1]
                   and meshed[2] == 0), meshed)
        check("every case settled", len(res) == len(CASES), sorted(res))
    except Exception:
        note("ABORT verdict:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    os.environ.pop(CRASH, None)
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def build():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        view.SetBool("ShowNaviCube", False)
        view.SetBool("UseNavigationAnimations", False)
        render = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
        render.SetBool("ProgressiveLoad", True)
        render.SetBool("PreMeshOnLoad", True)
        FreeCAD.setLogLevel("Part", "Log")
        FreeCAD.Console.AttachObserver(observe)
        from freecad import hiddenprocess
        script = os.path.join(OUT, "make_claim_files.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(MAKER % (HOLES, NEST, len(CASES), PATH, os.path.join(OUT, "claim-new.brep")))
        cmd = FreeCAD.ConfigGet("ExeName") + "Cmd"
        exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd + ".exe")
        if not os.path.exists(exe):
            exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd)
        proc = hiddenprocess.run([exe, script], capture_output=True, text=True, timeout=300)
        made = all(os.path.exists(PATH % i) for i in range(len(CASES)))
        if not check("the files were made headless", made,
                     "rc %s %s" % (proc.returncode, proc.stderr[-500:])):
            finish()
            return
    except Exception:
        note("ABORT build:\n" + traceback.format_exc())
        finish()
        return
    QtCore.QTimer.singleShot(1000, next_case)


QtCore.QTimer.singleShot(1500, build)
