"""A line format on a projected edge follows that edge, found again by its
geometry -- and is applied to no other (docs/TechDrawErrors.md 4).

A box with a hole and a step cut from it, fused with a box beside it; a view
from the top and a section of the first box. Formats (invisible) are put on
three edges of each. Toggling the fuse's Refine changes the solid's faces
away from the cut: the drawn edges are the same set, renumbered, and their
names are dealt again -- a section's cut edge name ("SectionPlane;:G3;CUT")
lands on another edge. Claims, threaded and with MakeInline:
  - made: each format keeps its edge's name and geometry;
  - after the Refine toggle and a recompute: the same edges are formatted,
    told by geometry, though numbers moved; each format carries the name of
    the edge it is on, and that edge is the one it was made on;
  - the same after a save and an open;
  - an edge really gone (the step moved off the box): its formats are
    inactive -- on no edge, their name and geometry kept, the view says so
    -- and no edge that has their old number is formatted; the step put
    back, they are on their edges again;
  - a file written before the geometry was kept (the attribute stripped from
    the saved file): at the open each format records the geometry of the
    edge it is on, and then follows it through the Refine toggle;
  - a model edit that changes a formatted edge whose name follows it (a
    mapped name, in the top view): the format stays on it.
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
# the edges formatted, by their ends in the view (unscaled page units)
SECTION = {"side": ((-5.0, -5.0), (-5.0, -2.0)),      # a cut edge, kept throughout
           "step top": ((3.0, 5.0), (5.0, 5.0)),      # named by number; goes with the step
           "step floor": ((3.0, 3.0), (5.0, 3.0))}    # a cut edge; goes with the step
VIEW = {"front": ((-3.0, -5.0), (0.0, -5.0)),         # a mapped name that survives
        "corner": ((-10.0, -5.0), (-7.0, -5.0)),      # a name the refine drops
        "rear": ((0.0, 5.0), (10.0, 5.0))}            # the second box's, a mapped name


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
    """Each projected edge's ends, by its number"""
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


def formatted(view):
    """The ends of the edges a format is on, sorted; and the inactive ones"""
    drawn = ends(view)
    on = sorted(drawn[g.GeomIndex] for g in view.GeomFormats
                if 0 <= g.GeomIndex < len(drawn))
    off = [(g.LostIndex, g.GeomName, g.GeomSignature) for g in view.GeomFormats
           if g.GeomIndex < 0]
    return on, off


def names_are_their_edges(view):
    """No format carries a name that is not the name of the edge it is on"""
    return all(g.GeomName == view.getGeometryName("Edge%d" % g.GeomIndex)
               for g in view.GeomFormats if g.GeomIndex >= 0)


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
    for obj, keys in ((section, SECTION), (view, VIEW)):
        for key in keys.values():
            obj.formatGeometricEdge(number(obj, key), 1, 0.5, (0.0, 0.0, 0.0, 0.0), 0)
    return doc


def want(keys, without=()):
    return sorted(tuple(sorted(v)) for k, v in keys.items() if k not in without)


def strip_geometry(path, stripped):
    """The file as a build before the geometry was kept wrote it"""
    count = 0
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(stripped, "w",
                                                       zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename.endswith(".xml"):
                text = data.decode("utf-8")
                text, n = re.subn(r'(<GeomIndex value="-?\d+" name="[^"]*") geometry="[^"]*"',
                                  r"\1", text)
                count += n
                data = text.encode("utf-8")
            dst.writestr(item, data)
    return count


def scenario(tag):
    doc = build("Formats" + tag)
    section, view = doc.Section, doc.View
    numbers = {k: number(section, v) for k, v in SECTION.items()}
    names = {k: section.getGeometryName("Edge%d" % numbers[k]) for k in SECTION}
    note("INFO %s: the section's formatted edges %s, named %s" % (tag, numbers, names))
    check("%s: made, the formats are on their edges" % tag,
          formatted(section) == (want(SECTION), []) and formatted(view) == (want(VIEW), []),
          (formatted(section), formatted(view)))
    check("... each keeps its edge's name and geometry",
          all(g.GeomName and g.GeomSignature
              for o in (section, view) for g in o.GeomFormats)
          and names_are_their_edges(section) and names_are_their_edges(view),
          [(g.GeomIndex, g.GeomName, g.GeomSignature) for g in section.GeomFormats])

    doc.Fuse.Refine = False
    doc.recompute()
    settle(doc)
    moved = {k: number(section, v) for k, v in SECTION.items()}
    renamed = {k: section.getGeometryName("Edge%d" % moved[k]) for k in SECTION}
    note("INFO %s: after the Refine toggle %s, named %s" % (tag, moved, renamed))
    check("%s: the Refine toggle renumbers or renames the formatted edges" % tag,
          moved != numbers or renamed != names, (numbers, moved))
    check("%s: after it the same edges are formatted, by geometry" % tag,
          formatted(section) == (want(SECTION), []) and formatted(view) == (want(VIEW), []),
          (formatted(section), formatted(view)))
    check("... and no format carries the name of an edge it is not on",
          names_are_their_edges(section) and names_are_their_edges(view))
    doc.recompute()
    settle(doc)
    check("%s: a second recompute leaves them" % tag,
          formatted(section) == (want(SECTION), []) and formatted(view) == (want(VIEW), []),
          (formatted(section), formatted(view)))

    path = os.path.join(OUT, tag + ".FCStd")
    # what any zip tool reads, so that the old file can be made of it
    doc.BlobCompression = "Deflate"
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(path)
    settle(doc)
    section, view = doc.Section, doc.View
    check("%s: saved and opened, the same edges are formatted" % tag,
          formatted(section) == (want(SECTION), []) and formatted(view) == (want(VIEW), []),
          (formatted(section), formatted(view)))

    # an edge really gone
    kept = {g.Tag: (g.GeomName, g.GeomSignature) for g in section.GeomFormats}
    old = {k: number(section, v) for k, v in SECTION.items()}
    doc.Step.Placement.Base = V(3, -1, 30)
    doc.recompute()
    settle(doc)
    on, off = formatted(section)
    gone = ("step top", "step floor")
    check("%s: the step moved off, its two formats are inactive, the third on its edge" % tag,
          on == want(SECTION, gone) and len(off) == 2
          and sorted(o[0] for o in off) == sorted(old[k] for k in gone), (on, off, old))
    check("... what they kept of their edges is kept",
          all((g.GeomName, g.GeomSignature) == kept[g.Tag] for g in section.GeomFormats
              if g.GeomIndex < 0), off)
    said = section.getLateWarnings()
    check("... and the view says so", "2 line format(s) are not applied" in said, said)
    doc.recompute()
    settle(doc)
    check("%s: a second recompute, still inactive and still said" % tag,
          formatted(section)[0] == want(SECTION, gone) and len(formatted(section)[1]) == 2
          and "not applied" in section.getLateWarnings(), formatted(section))
    doc.Step.Placement.Base = V(3, -1, 8)
    doc.recompute()
    settle(doc)
    check("%s: the step put back, they are on their edges again" % tag,
          formatted(section) == (want(SECTION), []) and section.getLateWarnings() == "",
          (formatted(section), section.getLateWarnings()))

    # a mapped name follows its edge through a model edit: the second box
    # made longer, its rear edge with it
    before = number(view, VIEW["rear"])
    name = view.getGeometryName("Edge%d" % before)
    doc.B.Length = 14
    doc.recompute()
    settle(doc)
    after = [g.GeomIndex for g in view.GeomFormats if g.GeomName == name]
    check("%s: an edge changed by the model keeps its format where its name follows it" % tag,
          FreeCAD.ActiveDocument is not None and len(after) == 1 and after[0] >= 0
          and view.getGeometryName("Edge%d" % after[0]) == name
          and len(formatted(view)[0]) == 3 and formatted(view)[1] == [],
          (name, after, formatted(view)))
    FreeCAD.closeDocument(doc.Name)
    return path


def old_file(path, tag):
    """`path` holds the formats after the Refine toggle. Without their
    geometry, opened, then the toggle back"""
    stripped = os.path.join(OUT, tag + "-old.FCStd")
    count = strip_geometry(path, stripped)
    check("%s: the old file is made, six formats without their geometry" % tag, count == 6,
          count)
    doc = FreeCAD.openDocument(stripped)
    settle(doc)
    section, view = doc.Section, doc.View
    check("%s: an old file opened, each format records its edge's geometry" % tag,
          all(g.GeomSignature for o in (section, view) for g in o.GeomFormats)
          and formatted(section) == (want(SECTION), [])
          and formatted(view) == (want(VIEW), []),
          (formatted(section), [g.GeomSignature for g in section.GeomFormats]))
    doc.Fuse.Refine = True
    doc.recompute()
    settle(doc)
    check("... and follows it through the Refine toggle",
          formatted(section) == (want(SECTION), []) and formatted(view) == (want(VIEW), [])
          and names_are_their_edges(section) and names_are_their_edges(view),
          (formatted(section), formatted(view)))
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
            tag = "inline" if inline else "threaded"
            path = scenario(tag)
            old_file(path, tag)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        pref.RemBool("MakeInline")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
