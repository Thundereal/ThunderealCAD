"""A line format that has never been on an edge of the drawing is told from
one whose edge went (docs/TechDrawErrors.md 4).

An older file keeps a format by its edge's number only. One whose number is
past the view's edges, or is a cosmetic edge's (a format never styled one),
was drawn with nothing in the program that wrote the file: the view is not
wrong, and is not marked. A format whose edge a model change takes away is,
and the view says why.

The model of td-edge-formats-follow-their-edges.py: a box with a hole and a
step cut, fused with a box beside it; a section of the first box with a
cosmetic edge. Four formats on the section: the side's cut edge, the step's
top edge, and two more whose numbers the saved file then points past the
view's edges and at the cosmetic edge, every name and geometry taken out
(the file as an older program wrote it). Claims, threaded and with
MakeInline:
  - opened: the two are inactive and stale, each with its reason; the other
    two on their edges; the view has no warning;
  - the step moved off: its top edge's format is inactive and not stale,
    and the view says so with the reason; the stale two are not in it;
  - the step put back: that format is on its edge again, no warning; the
    stale two are still inactive, on no edge.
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
SIDE = ((-5.0, -5.0), (-5.0, -2.0))
STEP_TOP = ((3.0, 5.0), (5.0, 5.0))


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


def settle(doc, most=90):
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
    """Each edge's ends, by its number (cosmetic edges included)"""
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


def number(view, key):
    found = [i for i, e in enumerate(ends(view)) if e == tuple(sorted(key))]
    return found[0] if len(found) == 1 else -1


def cosmetic(view, index):
    try:
        return bool(view.getCosmeticEdgeBySelection("Edge%d" % index))
    except Exception:
        return False


def build(name):
    doc = FreeCAD.newDocument(name)
    a = doc.addObject("Part::Box", "A")
    hole = doc.addObject("Part::Cylinder", "Hole")
    hole.Radius = 2
    hole.Height = 30
    hole.Placement.Base = V(5, 5, -10)
    step = doc.addObject("Part::Box", "Step")
    step.Length = 4
    step.Width = 3
    step.Height = 20
    step.Placement.Base = V(3, -1, 8)
    tools = doc.addObject("Part::MultiFuse", "Tools")
    tools.Shapes = [hole, step]
    body = doc.addObject("Part::Cut", "Body")
    body.Base = a
    body.Tool = tools
    b = doc.addObject("Part::Box", "B")
    b.Placement.Base = V(10, 0, 0)
    fuse = doc.addObject("Part::MultiFuse", "Fuse")
    fuse.Shapes = [body, b]
    fuse.Refine = True
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [fuse]
    view.Direction = V(0, 0, 1)
    doc.recompute()
    settle(doc)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = view
    section.Source = [fuse]
    section.SectionNormal = V(1, 0, 0)
    section.Direction = V(1, 0, 0)
    section.SectionOrigin = V(5, 5, 5)
    doc.recompute()
    settle(doc)
    section.makeCosmeticLine(V(-4, 0, 0), V(4, 0, 0))
    doc.recompute()
    settle(doc)
    return doc


def make_old(path, old, past, cosmeticAt):
    """The file as an older program wrote it: the section's formats by number
    only, the third pointing past the view's edges, the fourth at the
    cosmetic edge"""
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(old, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "Document.xml":
                text = data.decode("utf-8")
                m = re.search(r'(<Object name="Section"[^>]*>)(.*?)(</Object>)', text, re.S)
                body = m.group(2)
                seen = []

                def plain(found):
                    seen.append(int(found.group(1)))
                    value = {2: past, 3: cosmeticAt}.get(len(seen) - 1, seen[-1])
                    return '<GeomIndex value="%d"/>' % value

                body = re.sub(r'<GeomIndex value="(-?\d+)"[^/]*/>', plain, body)
                text = text[:m.start(2)] + body + text[m.end(2):]
                data = text.encode("utf-8")
            dst.writestr(item, data)
    return seen


def scenario(tag):
    doc = build("Stale" + tag)
    section = doc.Section
    drawn = ends(section)
    side, top = number(section, SIDE), number(section, STEP_TOP)
    at = [i for i in range(len(drawn)) if cosmetic(section, i)]
    spare = [i for i in range(len(drawn)) if i not in (side, top) and i not in at][:2]
    note("INFO %s: %d edges, side %d, step top %d, cosmetic %s, spare %s"
         % (tag, len(drawn), side, top, at, spare))
    if not check("%s: made, the section has a cosmetic edge and the edges" % tag,
                 side >= 0 and top >= 0 and len(at) == 1 and len(spare) == 2,
                 (side, top, at, spare)):
        return
    for index in (side, top) + tuple(spare):
        section.formatGeometricEdge(index, 1, 0.5, (0.0, 0.0, 0.0, 0.0), 0)
    path = os.path.join(OUT, tag + ".FCStd")
    doc.BlobCompression = "Deflate"
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    old = os.path.join(OUT, tag + "-old.FCStd")
    past = len(drawn) + 5
    seen = make_old(path, old, past, at[0])
    check("%s: the old file is made, four formats by number only" % tag, len(seen) == 4, seen)

    doc = FreeCAD.openDocument(old)
    settle(doc)
    section = doc.Section
    gfs = section.GeomFormats
    state = [(g.GeomIndex, g.LostIndex, g.Stale, g.WhyInactive) for g in gfs]
    note("INFO %s: opened %s" % (tag, state))
    check("%s: opened, the formats past the edges and on the cosmetic edge are inactive "
          "and stale" % tag,
          [(g.GeomIndex, g.LostIndex, g.Stale) for g in gfs[2:]]
          == [(-1, past, True), (-1, at[0], True)], state)
    check("... each with its reason",
          gfs[2].WhyInactive == "Edge%d is past the view's %d edges" % (past, len(drawn))
          and gfs[3].WhyInactive == "Edge%d is a cosmetic edge" % at[0],
          [g.WhyInactive for g in gfs[2:]])
    check("... the other two on their edges, not stale",
          [g.GeomIndex for g in gfs[:2]] == [number(section, SIDE), number(section, STEP_TOP)]
          and not any(g.Stale or g.WhyInactive for g in gfs[:2]), state)
    said = section.getLateWarnings()
    check("%s: the view has no warning" % tag, said == "", said)
    doc.recompute()
    settle(doc)
    check("%s: a recompute, still no warning and the two still stale" % tag,
          section.getLateWarnings() == ""
          and [g.Stale for g in section.GeomFormats] == [False, False, True, True],
          section.getLateWarnings())

    doc.Step.Placement.Base = V(3, -1, 30)
    doc.recompute()
    settle(doc)
    gfs = section.GeomFormats
    state = [(g.GeomIndex, g.LostIndex, g.Stale, g.WhyInactive) for g in gfs]
    note("INFO %s: the step off %s" % (tag, state))
    check("%s: the step moved off, its top edge's format is inactive and not stale" % tag,
          gfs[1].GeomIndex == -1 and not gfs[1].Stale and gfs[1].WhyInactive
          and gfs[0].GeomIndex == number(section, SIDE), state)
    said = section.getLateWarnings()
    check("... the view says so, with the reason, and only of it",
          "1 line format(s) are not applied" in said and gfs[1].WhyInactive in said
          and "cosmetic" not in said and "Edge%d is past" % past not in said, said)
    doc.Step.Placement.Base = V(3, -1, 8)
    doc.recompute()
    settle(doc)
    gfs = section.GeomFormats
    state = [(g.GeomIndex, g.LostIndex, g.Stale, g.WhyInactive) for g in gfs]
    check("%s: the step put back, its format is on its edge again, no warning" % tag,
          gfs[1].GeomIndex == number(section, STEP_TOP) and not gfs[1].WhyInactive
          and section.getLateWarnings() == "", (state, section.getLateWarnings()))
    check("... the stale two still on no edge",
          [(g.GeomIndex, g.Stale) for g in gfs[2:]] == [(-1, True), (-1, True)], state)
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
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
