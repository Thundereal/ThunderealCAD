"""An older file's line formats on a view that had nothing drawn when the
file was opened are placed by their numbers at its first making that draws,
and the view says so (docs/TechDrawErrors.md 4, "Placed by number").

A box with a hole; a section of it, ten edges, with formats on four. The
file is saved with the section plane outside the box (the cut leaves
nothing), without stored projections, its formats as an older program
wrote them: by number only. Claims, threaded and with MakeInline:
  - opened: the section in error with nothing drawn; the four formats as
    saved, none placed, nothing said of them; the same after a recompute;
  - the plane put back where the formats were made: each on its own edge,
    placed by number, and the view says so once -- its next recompute says
    nothing; saved and opened, still marked;
  - editing one (formatGeometricEdge) and setting another's GeomIndex
    takes their marks off;
  - the plane put elsewhere instead: the formats with an edge at their
    number are placed and marked (some on other edges: what the mark is
    for), the one past the edges is stale, and the view says so;
  - an older file whose view draws at the open: the formats at their
    numbers, none marked, nothing said.
And by a worker (the Recompute command's, projections stored): recomputed
as opened -- nothing drawn there either -- then the plane put back, the
section made by the worker, which says so, and put in here, its projection
installed: the formats placed and the view saying so, and the report
saying it once -- the worker's line relayed, not said again by the install.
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
ELSEWHERE = V(3, 5, 5)
SAID = "placed by their numbers alone"
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")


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


def report():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTextEdit):
        if w.metaObject().className() == "Gui::DockWnd::ReportOutput":
            return w.toPlainText()
    return ""


def busy(doc):
    try:
        if FreeCAD.workerPool(doc).recomputing():
            return True
    except Exception:
        pass
    return bool(waiting(doc)) or doc.Recomputing


def settleWorker(doc, most=120):
    end = time.time() + most
    quiet = 0
    pump(0.3)
    while time.time() < end and quiet < 3:
        pump(0.5)
        quiet = 0 if busy(doc) else quiet + 1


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


def formats(view):
    """(index, placed by number, stale, the ends of the edge it is on)"""
    drawn = ends(view)
    return [(g.GeomIndex, g.PlacedByNumber, g.Stale,
             drawn[g.GeomIndex] if 0 <= g.GeomIndex < len(drawn) else None)
            for g in view.GeomFormats]


def build(path, plane):
    """The section made with the plane at MADE, formats on four edges, then
    the plane put at `plane` and the file saved by number only"""
    doc = FreeCAD.newDocument("Placed")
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
    picks = [0, 2, 5, len(drawn) - 1]
    for index in picks:
        section.formatGeometricEdge(index, 1, 0.5, (0.0, 0.0, 0.0, 0.0), 0)
    made = [drawn[i] for i in picks]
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
                data = re.sub(r'<GeomIndex value="(-?\d+)"[^/]*/>', r'<GeomIndex value="\1"/>',
                              data.decode("utf-8")).encode("utf-8")
            dst.writestr(item, data)
    return picks, made, len(drawn)


def scenario(tag):
    pref = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    pref.SetBool("StoreProjectedGeometry", False)
    path = os.path.join(OUT, tag + "-outside.FCStd")
    picks, made, count = build(path, OUTSIDE)
    note("INFO %s: %d edges, formats on %s" % (tag, count, picks))

    doc = FreeCAD.openDocument(path)
    settle(doc)
    section = doc.Section
    got = formats(section)
    check("%s: opened with nothing drawn, the formats as saved and none placed" % tag,
          "Invalid" in section.State and not ends(section)
          and [(g[0], g[1]) for g in got] == [(i, False) for i in picks], (section.State, got))
    check("... nothing said of them", SAID not in section.getLateWarnings(),
          section.getLateWarnings())
    doc.recompute()
    settle(doc)
    check("%s: a recompute, the same" % tag,
          [(g[0], g[1]) for g in formats(section)] == [(i, False) for i in picks]
          and SAID not in section.getLateWarnings(), formats(section))

    section.SectionOrigin = MADE
    doc.recompute()
    settle(doc)
    got = formats(section)
    check("%s: the plane put back, each format on its own edge, placed by number" % tag,
          [g[3] for g in got] == made and all(g[1] for g in got), got)
    said = section.getLateWarnings()
    check("... and the view says so", "4 line format(s) of this view were " + SAID in said,
          said)
    # a late warning lasts until the view's next recompute
    section.touch()
    doc.recompute()
    settle(doc)
    check("%s: the view's next recompute says nothing, the marks stay" % tag,
          SAID not in section.getLateWarnings() and all(g[1] for g in formats(section)),
          (section.getLateWarnings(), formats(section)))
    again = os.path.join(OUT, tag + "-placed.FCStd")
    doc.saveAs(again)
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(again)
    settle(doc)
    section = doc.Section
    got = formats(section)
    check("%s: saved and opened, still on their edges and marked" % tag,
          [g[3] for g in got] == made and all(g[1] for g in got)
          and SAID not in section.getLateWarnings(), got)
    section.formatGeometricEdge(picks[0], 2, 0.7, (0.0, 0.0, 0.0, 0.0), 1)
    gfs = section.GeomFormats
    gfs[1].GeomIndex = picks[1]
    section.GeomFormats = gfs
    got = formats(section)
    check("... edited and re-set, those two are no longer marked, the others are",
          [g[1] for g in got] == [False, False, True, True], got)
    FreeCAD.closeDocument(doc.Name)

    doc = FreeCAD.openDocument(path)
    settle(doc)
    section = doc.Section
    section.SectionOrigin = ELSEWHERE
    doc.recompute()
    settle(doc)
    got = formats(section)
    placed = [g for g in got if g[0] >= 0]
    note("INFO %s: the plane elsewhere %s" % (tag, got))
    check("%s: the plane put elsewhere, the formats with an edge at their number placed and "
          "marked, the one past the edges stale" % tag,
          placed and all(g[1] for g in placed)
          and [g for g in got if g[0] < 0] == [(-1, False, True, None)], got)
    check("... some of them on other edges than their own: what the mark says",
          any(g[3] not in made for g in placed), got)
    said = section.getLateWarnings()
    check("... and the view says so", "%d line format(s) of this view were %s"
          % (len(placed), SAID) in said, said)
    FreeCAD.closeDocument(doc.Name)

    path = os.path.join(OUT, tag + "-drawn.FCStd")
    build(path, MADE)
    doc = FreeCAD.openDocument(path)
    settle(doc)
    section = doc.Section
    got = formats(section)
    check("%s: an older file whose view draws at the open: at their numbers, none marked, "
          "nothing said" % tag,
          [g[3] for g in got] == made and not any(g[1] for g in got)
          and SAID not in section.getLateWarnings(), (got, section.getLateWarnings()))
    FreeCAD.closeDocument(doc.Name)


def byWorker():
    """The plane put back, recomputed by a worker: the section made there,
    put in and installed here"""
    pref = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    pref.SetBool("StoreProjectedGeometry", False)
    path = os.path.join(OUT, "workers-outside.FCStd")
    picks, made, count = build(path, OUTSIDE)
    # stored from now on: a view a worker makes is put in, not made here
    pref.SetBool("StoreProjectedGeometry", True)
    WORKERS.SetBool("RecomputeCommand", True)
    doc = FreeCAD.openDocument(path)
    settleWorker(doc)
    section = doc.Section
    FreeCAD.setActiveDocument(doc.Name)
    # recomputed by a worker as it is, the cut leaving nothing: the worker
    # keeps the document open, and its view, too, has drawn nothing since
    section.touch()
    FreeCADGui.runCommand("Std_Refresh")
    settleWorker(doc)
    check("workers: recomputed as opened, nothing drawn, nothing said",
          not ends(section) and SAID not in section.getLateWarnings(),
          section.getLateWarnings())
    section.SectionOrigin = MADE
    pool = FreeCAD.workerPool(doc)
    before = pool.recomputeInfo()
    logged = len(report())
    FreeCAD.setActiveDocument(doc.Name)
    FreeCADGui.runCommand("Std_Refresh")
    settleWorker(doc)
    pump(2.0)
    said = report()[logged:]
    after = pool.recomputeInfo()
    check("workers: the recompute made by a worker and put in, the section not made here",
          after["Applied"] == before["Applied"] + 1
          and "Section" not in after["ExecutedHereNames"], (before, after))
    got = formats(section)
    check("workers: the plane put back, each format on its own edge, placed by number",
          [g[3] for g in got] == made and all(g[1] for g in got), got)
    check("... and the view says so",
          "4 line format(s) of this view were " + SAID in section.getLateWarnings(),
          section.getLateWarnings())
    lines = [ln for ln in said.splitlines() if SAID in ln]
    note("INFO workers: report lines %s" % lines)
    check("... said once in the report", len(lines) == 1, lines)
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
        pref.RemBool("MakeInline")
        byWorker()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        pref.RemBool("MakeInline")
        pref.RemBool("StoreProjectedGeometry")
        WORKERS.RemBool("RecomputeCommand")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
