"""A dimension kept on its edge by the edge's number alone, on a view that
had nothing drawn when the file was opened, where no edge has its saved
geometry, is in error and marked (docs/TechDrawErrors.md 4, "Kept by
number"; until 288 it was kept valid, measured and said).

A box with a hole; a section of it across the hole, with two Distance
dimensions: one on an outer edge (the same at any plane through the box)
and one on an edge of the hole (moved by a plane moved along the hole). The
file is saved with the section plane outside the box (the cut leaves
nothing), without stored projections, the dimensions' saved names taken
out as an older program wrote them: by number only. Claims, threaded and
with MakeInline:
  - opened: the section with nothing drawn, both dimensions in error,
    neither marked, nothing said of them;
  - the plane put back where they were made: both found by their geometry,
    valid, neither marked, nothing said;
  - the plane put elsewhere along the hole: the outer one follows its edge
    by its geometry, silently; the hole's, whose saved geometry no edge
    has, stays on its edge, missing: in error, marked (MissingReferences; register 449,
    nothing guessed in a recompute),
    said in its status in the words approved (2026-12-13); still in error
    and marked at its own next recompute, at the view's next drawing, saved
    and opened; the mark read only; its references set again, valid and the
    mark gone;
  - an older file whose view draws at the open, the plane then moved the
    same way: neither marked, nothing of this said.
"""
import os
import re
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
OUTSIDE = V(-5, 5, 5)
MADE = V(5, 5, 5)
ELSEWHERE = V(4, 5, 5)
SAID = "is missing"
REMEDY = ("Edit the dimension to check a guessed element or pick the right one, or put the "
          "section plane back.")
# the words the user approved on 2026-12-13: the view's Label quoted, the view and the element
# said once, no "Not measured"
MISSING_SAID = ('Distance dimension on %s of "Section": the element it was made on is missing '
                "(neither its name nor its shape is found). " + REMEDY)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def waiting(doc):
    return [o.Name for o in doc.Objects
            if hasattr(o, "waitingForResult") and o.waitingForResult()]


def settle(doc, most=60):
    end = time.time() + most
    pump(0.3)
    while time.time() < end:
        if not waiting(doc):
            pump(1.0)
            if not waiting(doc):
                return True
        pump(0.05)
    return False


def ends(view):
    out = []
    while True:
        try:
            edge = view.getEdgeByIndex(len(out))
        except Exception:
            break
        if edge is None:
            break
        out.append(tuple(sorted(tuple(round(c, 2) + 0.0 for c in (v.Point.x, v.Point.y))
                                for v in edge.Vertexes)))
    return out


def picks(drawn):
    """an outer edge and an edge of the hole: straight, 10 long, across the
    view; the outer one at the edge of the drawing, the hole's inside it"""
    def length(e):
        (x1, y1), (x2, y2) = e[0], e[-1]
        return ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
    long_ = [i for i, e in enumerate(drawn) if len(e) == 2 and abs(length(e) - 10.0) < 0.01]
    across = [i for i in long_ if drawn[i][0][0] == drawn[i][1][0]]
    if not across:
        across = [i for i in long_ if drawn[i][0][1] == drawn[i][1][1]]
        axis = 1
    else:
        axis = 0
    at = lambda i: drawn[i][0][axis]
    lo = min(at(i) for i in across)
    hi = max(at(i) for i in across)
    outer = [i for i in across if at(i) in (lo, hi)]
    inner = [i for i in across if at(i) not in (lo, hi)]
    return outer[0], inner[0]


def state(dim):
    """(in error, marked, said in its status); nothing of it is a warning"""
    return ("Invalid" in dim.State, list(dim.MissingReferences),
            SAID in dim.getStatusString() and not dim.getLateWarnings())


def build(path, plane):
    """The section made with the plane at MADE and a dimension on an outer
    edge and on one of the hole, then the plane put at `plane` and the file
    saved by number only"""
    doc = FreeCAD.newDocument("Kept")
    box = doc.addObject("Part::Box", "Box")
    hole = doc.addObject("Part::Cylinder", "Hole")
    hole.Radius = 2
    hole.Height = 30
    hole.Placement.Base = V(5, 5, -10)
    body = doc.addObject("Part::Cut", "Body")
    body.Base = box
    body.Tool = hole
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [body]
    view.Direction = V(0, 0, 1)
    doc.recompute()
    settle(doc)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = view
    section.Source = [body]
    section.SectionNormal = V(1, 0, 0)
    section.Direction = V(1, 0, 0)
    section.SectionOrigin = MADE
    doc.recompute()
    settle(doc)
    drawn = ends(section)
    outer, inner = picks(drawn)
    for name, index in (("Outer", outer), ("Inner", inner)):
        dim = doc.addObject("TechDraw::DrawViewDimension", name)
        dim.Type = "Distance"
        dim.References2D = [(section, "Edge%d" % index)]
        page.addView(dim)
    doc.recompute()
    settle(doc)
    made = {"Outer": drawn[outer], "Inner": drawn[inner]}
    section.SectionOrigin = plane
    doc.recompute()
    settle(doc)
    saved = os.path.join(OUT, "saved.FCStd")
    doc.BlobCompression = "Deflate"
    doc.saveAs(saved)
    FreeCAD.closeDocument(doc.Name)
    with zipfile.ZipFile(saved) as src, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "Document.xml":
                data = re.sub(r'(<Property name="SavedNames" type="App::PropertyStringList"'
                              r'[^>]*>\s*<StringList count=")\d+("\s*>).*?(</StringList>)',
                              r"\g<1>0\g<2>\g<3>", data.decode("utf-8"),
                              flags=re.S).encode("utf-8")
            dst.writestr(item, data)
    return {"Outer": "Edge%d" % outer, "Inner": "Edge%d" % inner}, made


def on(doc, name):
    dim = doc.getObject(name)
    sub = dim.References2D[0][1][0]
    drawn = ends(doc.Section)
    index = int(sub[4:])
    return sub, drawn[index] if 0 <= index < len(drawn) else None


def scenario(tag):
    pref = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    pref.SetBool("StoreProjectedGeometry", False)
    path = os.path.join(OUT, tag + "-outside.FCStd")
    subs, made = build(path, OUTSIDE)
    note("INFO %s: dimensions on %s" % (tag, subs))

    doc = FreeCAD.openDocument(path)
    settle(doc)
    check("%s: opened with nothing drawn, both dimensions in error, neither marked, nothing "
          "said" % tag,
          not ends(doc.Section) and state(doc.Outer) == (True, [], False)
          and state(doc.Inner) == (True, [], False)
          and not doc.Outer.SavedNames and not doc.Inner.SavedNames,
          (state(doc.Outer), state(doc.Inner), doc.Outer.SavedNames))

    doc.Section.SectionOrigin = MADE
    doc.recompute()
    settle(doc)
    check("%s: the plane put back, both on their own edges by their geometry, valid, neither "
          "marked, nothing said" % tag,
          on(doc, "Outer")[1] == made["Outer"] and on(doc, "Inner")[1] == made["Inner"]
          and state(doc.Outer) == (False, [], False) and state(doc.Inner) == (False, [], False),
          (on(doc, "Outer"), on(doc, "Inner"), state(doc.Outer), state(doc.Inner)))
    FreeCAD.closeDocument(doc.Name)

    doc = FreeCAD.openDocument(path)
    settle(doc)
    doc.Section.SectionOrigin = ELSEWHERE
    doc.recompute()
    settle(doc)
    inner = on(doc, "Inner")
    note("INFO %s: the plane elsewhere, outer %s, inner %s" % (tag, on(doc, "Outer"), inner))
    check("%s: the plane elsewhere, the outer one follows its edge by its geometry, valid, not "
          "marked, nothing said" % tag,
          on(doc, "Outer")[1] == made["Outer"] and state(doc.Outer) == (False, [], False),
          (on(doc, "Outer"), state(doc.Outer)))
    check("... the hole's, its saved geometry on no edge, left on its edge by its number: "
          "in error, marked and said",
          inner[0] == subs["Inner"] and inner[1] != made["Inner"]
          and state(doc.Inner) == (True, [subs["Inner"]], True),
          (inner, state(doc.Inner), doc.Inner.getStatusString(), doc.Inner.getLateWarnings()))
    said = doc.Inner.getStatusString()
    check("... in the words approved", said == MISSING_SAID % subs["Inner"],
          (said, MISSING_SAID % subs["Inner"]))
    doc.Inner.touch()
    doc.recompute()
    settle(doc)
    check("%s: its own next recompute: still in error, marked, said" % tag,
          state(doc.Inner) == (True, [subs["Inner"]], True), state(doc.Inner))
    doc.Section.touch()
    doc.recompute()
    settle(doc)
    check("%s: the view's next drawing: still in error, marked, said" % tag,
          state(doc.Inner) == (True, [subs["Inner"]], True), state(doc.Inner))
    again = os.path.join(OUT, tag + "-kept.FCStd")
    doc.saveAs(again)
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(again)
    settle(doc)
    check("%s: saved and opened, still on its edge, in error, marked, said" % tag,
          on(doc, "Inner") == inner and state(doc.Inner) == (True, [subs["Inner"]], True),
          (on(doc, "Inner"), state(doc.Inner)))
    try:
        doc.Inner.MissingReferences = []
        written = True
    except Exception:
        written = False
    check("... the mark is read only", not written and list(doc.Inner.MissingReferences)
          == [subs["Inner"]], doc.Inner.MissingReferences)
    doc.Inner.References2D = [(doc.Section, subs["Inner"])]
    doc.recompute()
    settle(doc)
    check("... its references set again, the mark goes, valid",
          state(doc.Inner) == (False, [], False), state(doc.Inner))
    FreeCAD.closeDocument(doc.Name)

    path = os.path.join(OUT, tag + "-drawn.FCStd")
    build(path, MADE)
    doc = FreeCAD.openDocument(path)
    settle(doc)
    doc.Section.SectionOrigin = ELSEWHERE
    doc.recompute()
    settle(doc)
    check("%s: an older file whose view draws at the open, the plane then moved: neither "
          "marked, nothing of this said" % tag,
          state(doc.Outer)[1:] == ([], False) and state(doc.Inner)[1:] == ([], False),
          (state(doc.Outer), state(doc.Inner), doc.Inner.getLateWarnings()))
    FreeCAD.closeDocument(doc.Name)


def run():
    pref = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    try:
        import Part  # noqa: F401
        import TechDraw  # noqa: F401

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        for inline in (False, True):
            pref.SetBool("MakeInline", inline)
            scenario("inline" if inline else "threaded")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        pref.RemBool("MakeInline")
        pref.RemBool("StoreProjectedGeometry")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
