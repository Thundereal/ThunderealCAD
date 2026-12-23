# SPDX-License-Identifier: LGPL-2.1-or-later
"""New centre lines are drawn in the centre line style, new cosmetic lines start
dashed, and the stale setting behind both is gone.

Register 618 (opwin, stage 17): new centre lines were drawn as hidden lines.
Two settings: Decorations/LineStyleCenter, the Centre line style of the
preferences, and Decorations/CenterLineStyle, 2, which no preference shows: a
pen style (dashed) every new line format started with, which the line standard
reads as Hidden. Circle Centerlines took the second; every new cosmetic line
did too, and Select Line Attributes opened on Hidden. 26.3 gives Circle
Centerlines the centre line style and starts the other tools' lines dashed; 618
had made those solid as well, and the user wants them dashed (2026-12-23).

The run starts from a user.cfg that stores CenterLineStyle 2, as an older
version could have (GT_SEED_CFG). A cylinder seen from the top. Claims:
  - the stored CenterLineStyle is gone once TechDraw is loaded, and stays gone
    after a save of the settings;
  - Circle Centerlines on the circle: both lines in the centre line style
    (LineStyleCenter + 1);
  - a cosmetic line made from Python with no style: dashed (line 2);
  - saved and opened again, each of those lines keeps its line (a cosmetic
    line's line was not saved before);
  - Select Line Attributes opens on the same line.
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "CentreLineStyle"
DECOR = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations")
STATE = {"done": False}
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def line_numbers(view):
    """{tag: line number} of the view's cosmetic edges, as they are saved
    (the property's content: a zip holding Persistence.xml)"""
    import io
    import zipfile

    raw = bytes(view.dumpPropertyContent("CosmeticEdges", Compression=0))
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        text = z.read("Persistence.xml").decode("utf-8", "replace")
    out = {}
    for block in re.findall(r"<CosmeticEdge\b.*?</CosmeticEdge>", text, re.S):
        tag = re.search(r'<Tag value="([^"]*)"', block)
        num = re.search(r'<LineNumber value="(-?\d+)"', block)
        if tag and num:
            out[tag.group(1)] = int(num.group(1))
    return out


def make():
    doc = FreeCAD.newDocument(DOC)
    cyl = doc.addObject("Part::Cylinder", "Cyl")
    cyl.Radius, cyl.Height = 20, 10
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [cyl]
    view.Direction = (0.0, 0.0, 1.0)
    view.X, view.Y = 120, 120
    doc.recompute()
    settle(4)
    doc.recompute()
    settle(1)
    page.ViewObject.doubleClicked()
    settle(2)
    return doc, view


def circle_edge(view):
    for i in range(len(view.getEdgeNames())):
        try:
            e = view.getEdgeByIndex(i)
        except Exception:
            continue
        if e is not None and e.Curve.TypeId == "Part::GeomCircle":
            return "Edge%d" % i
    return None


def line_dialog_style():
    for w in mw().findChildren(QtWidgets.QComboBox, "cbLineStyle"):
        if w.isVisible():
            return w.currentIndex() + 1, w.currentText()
    return None


def run():
    try:
        import TechDraw  # noqa: F401  (registers its settings)
        import TechDrawGui  # noqa: F401
        settle(0.5)
        check("the stored CenterLineStyle is gone once TechDraw is loaded",
              "CenterLineStyle" not in DECOR.GetInts(), DECOR.GetInts())
        FreeCAD.saveParameter()
        check("... and a save of the settings does not write it",
              "CenterLineStyle" not in DECOR.GetInts(), DECOR.GetInts())
        centre = DECOR.GetInt("LineStyleCenter", 4) + 1
        note("INFO the centre line style: line %d" % centre)

        doc, view = make()
        sub = circle_edge(view)
        if check("the circle is on the page", sub is not None):
            before = set(line_numbers(view))
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(doc.Name, view.Name, sub)
            settle(0.3)
            FreeCADGui.runCommand("TechDraw_ExtensionCircleCenterLines", 0)
            settle(1.5)
            FreeCADGui.Selection.clearSelection()
            now = line_numbers(view)
            made = dict((t, n) for t, n in now.items() if t not in before)
            check("Circle Centerlines: two lines, both in the centre line style (line %d)"
                  % centre, len(made) == 2 and all(n == centre for n in made.values()), made)

        tag = view.makeCosmeticLine(V(-30, 30, 0), V(30, 30, 0))
        doc.recompute()
        settle(1)
        num = line_numbers(view).get(tag)
        check("a cosmetic line made with no style: dashed (line 2)", num == 2, num)

        # saved and opened again: each line keeps its line (618: a cosmetic
        # line's was not saved, and came back as a new line's default)
        kept = line_numbers(view)
        path = os.path.join(OUT, "centre-line-style.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        settle(1)
        doc = FreeCAD.openDocument(path)
        settle(3)
        view = doc.getObject("View")
        again = line_numbers(view)
        check("saved and opened again: every cosmetic line keeps its line",
              bool(kept) and again == kept, (kept, again))

        FreeCADGui.runCommand("TechDraw_ExtensionSelectLineAttributes", 0)
        settle(1.5)
        got = line_dialog_style()
        check("Select Line Attributes opens on the same (line 2)",
              got is not None and got[0] == 2, got)
        FreeCADGui.Control.closeDialog()
        settle(0.5)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
