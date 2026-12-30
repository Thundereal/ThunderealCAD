# SPDX-License-Identifier: LGPL-2.1-or-later
"""A PMI view cut open askew to where it looks is drawn whole on a page, and the user is told so.

The user: "check why a clipped pmi view does not translate to a section view in techdraw page when
inserted" (register 1481). A section looks along its cut, so one that is tilted against the PMI
view's camera is none; a line in the Report view alone said so. Claims:
  1. a page from three PMI views, one cut square to its camera and two tilted: the first is a
     section, the others are whole, and one box, which holds nobody up, names those two and says
     what helps; the Report view has it once;
  2. Sync with nothing changed says nothing of it again;
  3. the square one tilted, Sync draws it whole and the box names it alone;
  4. one turned to the reader, Sync makes a section of it, and no box comes;
  5. a cut tilted on a view drawn plain is told of by Sync too;
  6. where annotations are left out as well, it is in the box that tells of those.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
UP = FreeCAD.Rotation()
TILTED = FreeCAD.Rotation(V(1, 0, 0), 25)
AT = V(120, 60, 10)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def boxes():
    return [w for w in QtWidgets.QApplication.topLevelWidgets()
            if w.objectName() == "TechDrawNotShown" and w.isVisible()]


def said():
    """What the boxes up say, taken away"""
    got = [w.text() for w in boxes()]
    for w in boxes():
        w.button(QtWidgets.QMessageBox.Ok).click()
    QTest.qWait(200)
    return got


def reported():
    text = ""
    for view in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTextEdit):
        if "Report" in view.objectName() or "Report" in view.metaObject().className():
            text += view.toPlainText()
    return text.count("Drawn whole and not cut open")


def run_command(name, page):
    """The command, waited for until the views are projected and its step is closed"""
    FreeCADGui.runCommand(name)
    for _ in range(150):
        QTest.qWait(100)
        drawn = [o for o in page().Views if o.isDerivedFrom("TechDraw::DrawViewPart")] \
            if page() else []
        if drawn and not any(o.waitingForResult() for o in drawn) \
                and not FreeCAD.getActiveTransaction():
            break
    QTest.qWait(500)


def kinds(page):
    """What each PMI view is drawn as"""
    return {o.PMIView.Label: "section" if o.isDerivedFrom("TechDraw::DrawViewSection") else "whole"
            for o in page.Views if getattr(o, "PMIView", None) is not None}


def model():
    """A plate with four PMI views: one cut square, two tilted, one not cut"""
    doc = FreeCAD.newDocument("TiltedCut")
    part = doc.addObject("Part::Box", "Part")
    part.Length, part.Width, part.Height = 100, 60, 20
    pset = doc.addObject("PMI::AnnotationSet", "PMI")
    pset.Part = part
    views = {}
    for name, turn in (("Square", UP), ("Tilted", TILTED), ("Leaning", TILTED), ("Plain", None)):
        v = views[name] = doc.addObject("PMI::View", name)
        pset.addObject(v)
        v.Label = name
        v.Standard = "Top"
        if turn is not None:
            v.Clip = True
            v.ClipPlane = FreeCAD.Placement(V(50, 30, 10), turn)
    # each shows something, or the box would tell of empty views
    note_ = doc.addObject("PMI::Note", "Note")
    pset.addObject(note_)
    note_.Text = ["Deburr"]
    note_.References = [(part, ("Face6",))]
    note_.Views = list(views.values())
    doc.recompute()
    return doc, part, pset, views


def run():
    try:
        import TechDrawGui  # noqa: F401 -- the view providers

        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc, part, pset, views = model()

        def page():
            return next((o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawPage")), None)

        def select(*what):
            FreeCADGui.Selection.clearSelection()
            for o in what:
                FreeCADGui.Selection.addSelection(o)

        def leaning():
            return next(o.Name for o in page().Views
                        if getattr(o, "PMIView", None) is views["Leaning"])

        select(*views.values())
        run_command("TechDraw_PageFromPMIViews", page)
        name = leaning()
        check("1. the square cut is a section, the tilted ones are whole", kinds(page()) == {
            "Square": "section", "Tilted": "whole", "Leaning": "whole", "Plain": "whole"},
            kinds(page()))
        up = boxes()
        check("1. one box, which holds nobody up", len(up) == 1 and not up[0].isModal(), len(up))
        if up:
            up[0].grab().save(os.path.join(OUT, "box.png"))
        text = said()
        check("1. it names the two and what helps", len(text) == 1 and "Tilted, Leaning" in text[0]
              and "Square" not in text[0] and "Face the Reader" in text[0], text)
        check("1. the Report view has it once", reported() == 1, reported())
        select(page())
        run_command("TechDraw_SyncPMIViews", page)
        text = said()
        check("2. a Sync with nothing changed says nothing of it", not text and reported() == 1,
              (text, reported()))
        views["Square"].ClipPlane = FreeCAD.Placement(V(50, 30, 10), TILTED)
        doc.recompute()
        select(page())
        run_command("TechDraw_SyncPMIViews", page)
        text = said()
        check("3. the square one tilted is drawn whole, and named alone",
              kinds(page())["Square"] == "whole" and len(text) == 1 and ": Square\n" in text[0],
              (kinds(page()), text))
        views["Tilted"].ClipPlane = FreeCAD.Placement(V(50, 30, 10), UP)
        doc.recompute()
        select(page())
        run_command("TechDraw_SyncPMIViews", page)
        text = said()
        check("4. one turned to the reader is a section, and nothing is said",
              kinds(page())["Tilted"] == "section" and not text, (kinds(page()), text))
        views["Plain"].Clip = True
        views["Plain"].ClipPlane = FreeCAD.Placement(V(50, 30, 10), TILTED)
        doc.recompute()
        select(page())
        run_command("TechDraw_SyncPMIViews", page)
        text = said()
        check("5. a tilted cut on one drawn plain is told of", len(text) == 1
              and ": Plain\n" in text[0], (kinds(page()), text))
        # one on a face the view does not show
        under = doc.addObject("PMI::Note", "Under")
        pset.addObject(under)
        under.Text = ["Below"]
        under.References = [(part, ("Face5",))]
        under.Views = [views["Leaning"]]
        doc.recompute()

        def no_page():
            for o in [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawPage")]:
                for v in list(o.Views):
                    if v.isAttachedToDocument():  # what is drawn on a view goes with it
                        doc.removeObject(v.Name)
                doc.removeObject(o.Name)
            doc.recompute()

        no_page()
        select(views["Leaning"])
        run_command("TechDraw_PageFromPMIViews", page)
        text = said()
        check("6. one box has both", len(text) == 1 and "Not shown" in text[0]
              and ": Leaning\n" in text[0], text)
        FreeCAD.closeDocument(doc.Name)
        doc, part, pset, views = model()
        select(*views.values())
        run_command("TechDraw_PageFromPMIViews", page)
        text = said()
        check("7. a page made anew says it, though its views have the names of those before",
              leaning() == name and len(text) == 1 and ": Tilted, Leaning\n" in text[0],
              (name, leaning(), text))
        select(page())
        run_command("TechDraw_SyncPMIViews", page)
        text = said()
        check("7. and a Sync after it does not", not any("Drawn whole" in t for t in text), text)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        said()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
