"""376 probe (local, not committed). MODE=make: a plate as the user's, a top
view with the wire joiner, its faces listed, a hatch, a geometric hatch and
a face centre line on chosen faces, saved. MODE=open: that file opened,
its faces listed, and what each face user is on now."""
import json
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MODE = os.environ.get("W376_MODE", "make")
FILE = os.environ.get("W376_FILE", os.path.join(OUT, "plate376.FCStd"))
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def settle(doc, most=60):
    end = time.time() + most
    pump(0.3)
    while time.time() < end:
        if not any(hasattr(o, "waitingForResult") and o.waitingForResult() for o in doc.Objects):
            pump(1.0)
            return
        pump(0.1)


def rounded(cx, cy, w, h, r, z):
    x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
    up = V(0, 0, 1)

    def arc(c, a0, a1):
        return Part.ArcOfCircle(Part.Circle(c, up, r), a0, a1).toShape()

    return Part.Wire([
        Part.LineSegment(V(x0 + r, y0, z), V(x1 - r, y0, z)).toShape(),
        arc(V(x1 - r, y0 + r, z), -math.pi / 2, 0.0),
        Part.LineSegment(V(x1, y0 + r, z), V(x1, y1 - r, z)).toShape(),
        arc(V(x1 - r, y1 - r, z), 0.0, math.pi / 2),
        Part.LineSegment(V(x1 - r, y1, z), V(x0 + r, y1, z)).toShape(),
        arc(V(x0 + r, y1 - r, z), math.pi / 2, math.pi),
        Part.LineSegment(V(x0, y1 - r, z), V(x0, y0 + r, z)).toShape(),
        arc(V(x0 + r, y0 + r, z), math.pi, 1.5 * math.pi),
    ])


def plate():
    s = Part.makeBox(100, 60, 5)
    s = s.cut(Part.Face(rounded(50, 30, 40, 30, 5, 3.0)).extrude(V(0, 0, 3)))
    for x, y in ((42, 30), (58, 30), (15, 10), (85, 10)):
        s = s.cut(Part.makeCylinder(3, 10, V(x, y, -2)))
    return s.removeSplitter()


def faces(view):
    out = []
    for i in range(len(view.getFaceNames())):
        f = view.getFaceByIndex(i)
        c = f.CenterOfMass
        out.append({"i": i, "wires": len(f.Wires), "area": round(f.Area, 1),
                    "at": [round(c.x, 1), round(c.y, 1)]})
    return out


def face_of(view, sub):
    try:
        i = int(sub[4:])
        f = view.getFaceByIndex(i)
        c = f.CenterOfMass
        return {"sub": sub, "area": round(f.Area, 1), "at": [round(c.x, 1), round(c.y, 1)],
                "wires": len(f.Wires)}
    except Exception as e:
        return {"sub": sub, "error": str(e)}


def users(doc):
    view = doc.getObject("Top")
    out = {}
    for name in ("Hatch", "GeomHatch"):
        h = doc.getObject(name)
        subs = list(h.Source[0][1]) if h.Source else []
        out[name] = {"subs": [face_of(view, s) for s in subs], "valid": h.isValid(),
                     "why": h.getStatusString() if not h.isValid() else ""}
    try:
        cl = view.getCenterLine(view.CLTag)
        out["CenterLine"] = {"faces": [face_of(view, s) for s in cl.Faces]}
    except Exception as e:
        out["CenterLine"] = {"error": str(e)}
    out["viewWarning"] = view.getStatusString() if not view.isValid() else ""
    return out


def run():
    try:
        if MODE == "make":
            doc = FreeCAD.newDocument("Plate376")
            part = doc.addObject("Part::Feature", "Plate")
            part.Shape = plate()
            page = doc.addObject("TechDraw::DrawPage", "Page")
            tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
            tpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                        "TestTemplate.svg")
            page.Template = tpl
            view = doc.addObject("TechDraw::DrawViewPart", "Top")
            page.addView(view)
            view.Source = [part]
            view.Direction = V(0, 0, 1)
            view.ScaleType = "Custom"
            view.Scale = 1.0
            view.UseWireJoiner = True
            doc.recompute()
            settle(doc)
            fs = faces(view)
            note("FACES " + json.dumps(fs))
            big = max(fs, key=lambda f: f["area"])
            small = min(fs, key=lambda f: f["area"])
            hatch = doc.addObject("TechDraw::DrawHatch", "Hatch")
            hatch.Source = (view, ["Face%d" % big["i"]])
            page.addView(hatch) if hasattr(page, "addView") else None
            gh = doc.addObject("TechDraw::DrawGeomHatch", "GeomHatch")
            gh.Source = (view, ["Face%d" % small["i"]])
            page.addView(gh) if hasattr(page, "addView") else None
            tag = view.makeCenterLine(["Face%d" % big["i"]], 0)
            view.addProperty("App::PropertyString", "CLTag").CLTag = tag
            doc.recompute()
            settle(doc)
            note("USERS " + json.dumps(users(doc)))
            doc.saveAs(FILE)
        else:
            doc = FreeCAD.openDocument(FILE)
            settle(doc)
            note("OPENED FACES " + json.dumps(faces(doc.getObject("Top"))))
            note("OPENED USERS " + json.dumps(users(doc)))
            for o in doc.Objects:
                o.touch()
            doc.recompute()
            settle(doc)
            note("RECOMPUTED FACES " + json.dumps(faces(doc.getObject("Top"))))
            note("RECOMPUTED USERS " + json.dumps(users(doc)))
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
