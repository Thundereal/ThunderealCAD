# SPDX-License-Identifier: LGPL-2.1-or-later
"""The tools that add a line to a view start with a dashed one, threads too, and all
take the style chosen in Select Line Attributes.

Register 618 gave a circle's centre lines the centre line style and, by the way, made
every other tool's line solid. 26.3 starts them dashed, and so did we before. The
user, 2026-12-23, asked whether they should be dashed again: "Thread also dash".

A plate with a 20 mm bore and four 9 mm holes, seen from above. Claims:
  - Select Line Attributes opens on line 2, the standard's dashed one;
  - each tool, by its own selection, makes its line or lines with line 2: parallel and
    perpendicular line, circle, circle through 3 points, arc, the four threads, and the
    panels of Add Cosmetic Circle and Add Cosmetic Line Through 2 Points;
  - with another line chosen there, each of them takes that one;
  - lines already in a drawing keep theirs: saved and opened again, and in a file that
    names only a pen style, as those from before 618 do.
"""
import os
import re
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
HOLES = [(-38, -18), (38, -18), (-38, 18), (38, 18)]
OK = QtWidgets.QDialogButtonBox.Ok


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def make():
    doc = FreeCAD.newDocument("ToolLines")
    plate = Part.makeBox(100, 60, 10, V(-50, -30, 0))
    for x, y, r in [(0, 0, 10)] + [(x, y, 4.5) for x, y in HOLES]:
        plate = plate.cut(Part.makeCylinder(r, 30, V(x, y, -10)))
    part = doc.addObject("Part::Feature", "Plate")
    part.Shape = plate
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [part]
    view.Direction = (0.0, 0.0, 1.0)
    view.XDirection = (1.0, 0.0, 0.0)
    view.ScaleType = "Custom"
    view.Scale = 1.0
    view.X, view.Y = 150, 110
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(4)
    return doc, view


def edge(view, test):
    for i in range(len(view.getEdgeNames())):
        e = view.getEdgeByIndex(i)
        if e is not None and test(e):
            return "Edge%d" % i
    return None


def corners(view):
    """the plate's four corners, by name"""
    out = []
    for i in range(64):
        try:
            p = view.getVertexByIndex(i).Point
        except Exception:
            break
        if abs(abs(p.x) - 50) < 1e-3 and abs(abs(p.y) - 30) < 1e-3:
            out.append("Vertex%d" % i)
    return out


def tags(view):
    return [e.Tag for e in view.CosmeticEdges]


def lines(view):
    return {t: view.getCosmeticEdge(t).Format["lineNumber"] for t in tags(view)}


def press_ok():
    for b in mw().findChildren(QtWidgets.QDialogButtonBox):
        if b.isVisible() and b.button(OK):
            b.button(OK).click()
            settle(1)
            return True
    return False


def run_tool(doc, view, command, names):
    """the tool run on the elements named; the line numbers of what it made"""
    before = set(tags(view))
    FreeCADGui.Selection.clearSelection()
    for n in names:
        FreeCADGui.Selection.addSelection(doc.Name, view.Name, n)
    FreeCADGui.runCommand(command, 0)
    settle(1)
    if FreeCADGui.Control.activeDialog():
        press_ok()
    FreeCADGui.Selection.clearSelection()
    doc.recompute()
    settle(0.3)
    new = [t for t in tags(view) if t not in before]
    got = [view.getCosmeticEdge(t).Format["lineNumber"] for t in new]
    for t in new:
        view.removeCosmeticEdge(t)
    doc.recompute()
    settle(0.3)
    return got


def tools(view):
    bore = edge(view, lambda e: e.Curve.TypeId == "Part::GeomCircle"
                and abs(e.Curve.Radius - 10) < 1e-3)
    sides = [edge(view, lambda e, x=x: e.BoundBox.XLength < 1e-6
                  and abs(e.BoundBox.XMin - x) < 1e-3) for x in (-50, 50)]
    v = corners(view)
    note("INFO bore %s sides %s corners %s" % (bore, sides, v))
    ext = "TechDraw_Extension"
    return [(ext + "LineParallel", [sides[0], v[-1]], 1),
            (ext + "LinePerpendicular", [sides[0], v[-1]], 1),
            (ext + "DrawCosmCircle", v[:2], 1),
            (ext + "DrawCosmCircle3Points", v[:3], 1),
            (ext + "DrawCosmArc", v[:3], 1),
            (ext + "ThreadHoleBottom", [bore], 1),
            (ext + "ThreadBoltBottom", [bore], 1),
            (ext + "ThreadHoleSide", sides, 2),
            (ext + "ThreadBoltSide", sides, 2),
            ("TechDraw_CosmeticCircle", v[:1], 1),
            ("TechDraw_2PointCosmeticLine", v[:2], 1)]


def attributes(choose=None):
    """Select Line Attributes opened: the line it stands on; another chosen, OK"""
    FreeCADGui.runCommand("TechDraw_ExtensionSelectLineAttributes", 0)
    settle(1.5)
    box = [w for w in mw().findChildren(QtWidgets.QComboBox, "cbLineStyle") if w.isVisible()]
    at = (box[0].currentIndex() + 1, box[0].currentText()) if box else None
    if box and choose is not None:
        box[0].setCurrentIndex(choose - 1)
        settle(0.3)
        press_ok()
    else:
        FreeCADGui.Control.closeDialog()
        settle(0.5)
    return at


def without_numbers(path, out):
    """the file as a version from before 618 wrote it: no line's number of its own"""
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "Document.xml":
                text, n = re.subn(r'\s*<LineNumber value="-?\d+"\s*/>', "",
                                  data.decode("utf-8"))
                note("INFO %d line numbers taken out" % n)
                data = text.encode("utf-8")
            dst.writestr(item, data)


def reopened(path):
    doc = FreeCAD.openDocument(path)
    settle(3)
    got = sorted(lines(doc.getObject("View")).values())
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)
    return got


def run():
    try:
        import TechDrawGui  # noqa: F401
        # deflate: this Python takes no zstd apart, and the file is rewritten below
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "BlobCompression", 1)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        settle(0.5)
        doc, view = make()
        all_tools = tools(view)
        at = attributes()
        check("Select Line Attributes opens on the dashed line (2)", at is not None and at[0] == 2,
              at)
        for command, names, count in all_tools:
            got = run_tool(doc, view, command, names)
            check("%s: %d dashed" % (command, count), got == [2] * count, got)

        attributes(1)
        for command, names, count in all_tools:
            got = run_tool(doc, view, command, names)
            check("%s: the solid line chosen in Select Line Attributes" % command,
                  got == [1] * count, got)
        at = attributes()
        check("... on which it opens now", at is not None and at[0] == 1, at)

        for style in (1, 2, 3):
            view.makeCosmeticLine(V(-50, 35 + 3 * style, 0), V(50, 35 + 3 * style, 0), style)
        doc.recompute()
        had = sorted(lines(view).values())
        path = os.path.join(OUT, "lines.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        settle(1)
        got = reopened(path)
        check("a drawing's lines, solid, dashed and dotted, opened again: as they were",
              len(had) == 3 and got == had, (had, got))
        old = os.path.join(OUT, "old.FCStd")
        without_numbers(path, old)
        got = reopened(old)
        check("... and from a file that names only their pen styles", got == had, (had, got))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
