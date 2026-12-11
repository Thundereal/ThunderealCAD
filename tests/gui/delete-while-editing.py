# SPDX-License-Identifier: LGPL-2.1-or-later
"""Delete removes no object while an edit is open, in whatever window it runs.

Register 405. The rule: while an object is in edit (its task panel open),
Delete removes no object; only elements of the object in edit go, to its
editor (a sketch's lines). Delete asked whether an edit was open through the
active window alone: an edit begun on a TechDraw page (the dimension panel)
was not seen from a 3D window, and Delete there deleted the selected object
under the open panel -- the view that drew it lost its source, and the panel
stayed open.

Rows, each Delete as the key runs it (Std_Delete), then: what exists, the
undo steps, the selection and the edit.
  - the dimension panel opened on the page, a 3D window made active, the
    source of the dimension's view selected: nothing deleted;
  - the mirror: a sketch in edit in a 3D window, the page made active, a
    view selected: nothing deleted;
  - one edit per view (View/PerViewEdit on): a sketch in edit in one 3D
    window, a second 3D window of the document active: a whole object is
    not deleted, and a line of the sketch selected goes to the sketch;
  - an assembly in edit takes deletions (it says so itself): an object of
    it selected is deleted;
  - no edit open: the object selected is deleted.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "DeleteWhileEditing"
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
STATE = {"done": False}
BOXES = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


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


def close_boxes():
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        BOXES.append(w.text().replace("\n", " / ")[:200])
        w.reject()


GUARD = QtCore.QTimer()
GUARD.timeout.connect(close_boxes)


def gdoc():
    return FreeCADGui.getDocument(DOC)


def doc():
    return FreeCAD.getDocument(DOC)


def mdi():
    return mw().findChild(QtWidgets.QMdiArea)


def activate(sub):
    mdi().setActiveSubWindow(sub)
    settle(0.5)


def windows(kind):
    """the document's MDI sub-windows of a kind: "3d" or "page" """
    found = []
    for sub in mdi().subWindowList():
        w = sub.widget()
        if w is None:
            continue
        name = w.metaObject().className()
        if (kind == "3d" and name == "Gui::View3DInventor") or \
                (kind == "page" and name == "TechDrawGui::MDIViewPage"):
            found.append(sub)
    return found


def edit_name():
    """what is in edit, whichever window asks: the edit the document
    describes (InEditInfo), not the active window's (getInEdit())"""
    info = gdoc().InEditInfo
    return info[0].Name if info else None


def selected():
    return sorted("%s%s" % (s.ObjectName, ("." + ",".join(s.SubElementNames))
                             if s.SubElementNames else "")
                  for s in FreeCADGui.Selection.getSelectionEx("", 0))


def select(pairs):
    FreeCADGui.Selection.clearSelection()
    for obj, sub in pairs:
        FreeCADGui.Selection.addSelection(DOC, obj, sub)
    settle(0.3)


def press(names):
    """Delete as the key runs it; what it left"""
    before = {"exist": [n for n in names if doc().getObject(n) is not None],
              "undo": doc().UndoCount, "sel": selected(), "panel": FreeCADGui.Control.activeDialog()}
    del BOXES[:]
    FreeCADGui.runCommand("Std_Delete", 0)
    settle(0.8)
    after = {"exist": [n for n in names if doc().getObject(n) is not None],
             "undo": doc().UndoCount, "sel": selected(), "panel": FreeCADGui.Control.activeDialog(),
             "boxes": list(BOXES)}
    return before, after


def kept(tag, before, after, edit_before, panel_in=None):
    """the refusal: nothing deleted, no undo step, selection and edit as they
    were; the panel looked for in \a panel_in, the window the edit runs in
    (with an edit per view, the task panel is that window's)"""
    check("%s: nothing is deleted" % tag, after["exist"] == before["exist"],
          (before["exist"], after["exist"]))
    check("%s: no undo step" % tag, after["undo"] == before["undo"],
          (before["undo"], after["undo"]))
    check("%s: the selection is as it was" % tag, after["sel"] == before["sel"],
          (before["sel"], after["sel"]))
    if panel_in is not None:
        activate(panel_in)
        after["panel"] = FreeCADGui.Control.activeDialog()
    check("%s: the edit is still open" % tag,
          after["panel"] and edit_name() == edit_before, (edit_before, edit_name()))


def end_edit():
    for name in list(FreeCAD.listDocuments()):
        g = FreeCADGui.getDocument(name)
        if g is not None:
            g.resetEdit()
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
    settle(0.8)


def make():
    import TechDrawGui  # noqa: F401  the view providers
    d = FreeCAD.newDocument(DOC)
    box = d.addObject("Part::Box", "Box")
    cyl = d.addObject("Part::Cylinder", "Cylinder")
    cyl.Placement.Base = FreeCAD.Vector(30, 0, 0)
    d.addObject("Part::Cone", "Cone").Placement.Base = FreeCAD.Vector(-30, 0, 0)
    d.addObject("Part::Sphere", "Sphere").Placement.Base = FreeCAD.Vector(0, 40, 0)
    sk = d.addObject("Sketcher::SketchObject", "Sketch")
    sk.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(10, 0, 0)))
    sk.addGeometry(Part.LineSegment(FreeCAD.Vector(10, 0, 0), FreeCAD.Vector(10, 10, 0)))
    page = d.addObject("TechDraw::DrawPage", "Page")
    tpl = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                "A4_Landscape_blank.svg")
    page.Template = tpl
    v1 = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(v1)
    v1.Source = [box]
    v1.X, v1.Y = 100, 100
    v2 = d.addObject("TechDraw::DrawViewPart", "View001")
    page.addView(v2)
    v2.Source = [cyl]
    v2.X, v2.Y = 200, 100
    d.recompute()
    dim = d.addObject("TechDraw::DrawViewDimension", "Dimension")
    dim.Type = "DistanceX"
    dim.References2D = [(v1, "Edge1")]
    page.addView(dim)
    d.recompute()
    return d


NAMES = ["Box", "Cylinder", "Cone", "Sphere", "Sketch", "View", "View001", "Dimension",
         "Part2"]


def run():
    try:
        GUARD.start(200)
        STATE["area"] = VIEW.GetBool("UseViewArea", True)
        STATE["perview"] = VIEW.GetBool("PerViewEdit", False)
        VIEW.SetBool("UseViewArea", False)
        VIEW.SetBool("PerViewEdit", False)
        d = make()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        gdoc().getObject("Page").doubleClicked()
        settle(2.0)
        three, pages = windows("3d"), windows("page")
        if not check("a 3D window and the page are open", three and pages,
                     (len(three), len(pages))):
            return
        d.clearUndos()

        # -- the dimension panel, a 3D window active ----------------------
        activate(pages[0])
        gdoc().getObject("Dimension").doubleClicked()
        settle(1.5)
        if check("the dimension panel is open", edit_name() == "Dimension", edit_name()):
            activate(three[0])
            select([("View001", "")])
            select([("Cylinder", "")])
            b, a = press(NAMES)
            kept("dimension panel, 3D window active, the view's source selected", b, a,
                 "Dimension")
            check("... no box", not a["boxes"], a["boxes"])
            activate(pages[0])
            check("... back on the page the panel is still on the dimension",
                  edit_name() == "Dimension" and FreeCADGui.Control.activeDialog(),
                  edit_name())
        end_edit()

        # -- the mirror: a sketch in a 3D window, the page active -----------
        activate(three[0])
        gdoc().setEdit("Sketch")
        settle(1.5)
        if check("the sketch is in edit", edit_name() == "Sketch", edit_name()):
            activate(pages[0])
            select([("View", "")])
            b, a = press(NAMES)
            kept("sketch in edit, the page active, a view selected", b, a, "Sketch")
            activate(three[0])
            select([("Box", "")])
            b, a = press(NAMES)
            kept("sketch in edit, its 3D window active, an object selected", b, a, "Sketch")
            select([("Sketch", "Edge1")])
            g0 = len(d.Sketch.Geometry)
            b, a = press(NAMES)
            check("sketch in edit, a line of it selected: the line goes",
                  len(d.Sketch.Geometry) == g0 - 1 and "Sketch" in a["exist"],
                  (g0, len(d.Sketch.Geometry)))
            check("... the sketch is still in edit", edit_name() == "Sketch", edit_name())
        end_edit()

        # -- one edit per view ---------------------------------------------
        VIEW.SetBool("PerViewEdit", True)
        activate(three[0])
        FreeCADGui.runCommand("Std_ViewCreate", 0)
        settle(1.5)
        second = [w for w in windows("3d") if w not in three]
        if check("PerViewEdit: a second 3D window", len(second) == 1, len(second)):
            activate(three[0])
            gdoc().setEdit("Sketch")
            settle(1.5)
            if check("PerViewEdit: the sketch is in edit in the first window",
                     edit_name() == "Sketch", edit_name()):
                activate(second[0])
                select([("Cone", "")])
                b, a = press(NAMES)
                kept("PerViewEdit, the second window active, an object selected", b, a,
                     "Sketch", panel_in=three[0])
                activate(second[0])
                select([("Sketch", "Edge1")])
                g0 = len(d.Sketch.Geometry)
                b, a = press(NAMES)
                check("PerViewEdit, the second window active, a line of the sketch: the line "
                      "goes, the sketch stays", len(d.Sketch.Geometry) == g0 - 1
                      and "Sketch" in a["exist"], (g0, len(d.Sketch.Geometry), a["exist"]))
            end_edit()
            second[0].close()
            settle(0.8)
        VIEW.SetBool("PerViewEdit", False)

        # -- an assembly takes deletions in edit ------------------------------
        try:
            import AssemblyGui  # noqa: F401
            asm = d.addObject("Assembly::AssemblyObject", "Assembly")
            part = d.addObject("Part::Box", "Part2")
            asm.addObject(part)
            d.recompute()
            activate(three[0])
            gdoc().setEdit(asm)
            settle(1.5)
            if check("the assembly is in edit", edit_name() == "Assembly", edit_name()):
                select([("Assembly", "Part2.")])
                b, a = press(NAMES)
                check("assembly in edit, an object of it selected: deleted, as it was",
                      "Part2" not in a["exist"] and "Part2" in b["exist"],
                      (b["exist"], a["exist"]))
            end_edit()
        except ImportError as e:
            note("INFO no assembly: %s" % e)

        # -- no edit --------------------------------------------------------
        activate(three[0])
        select([("Sphere", "")])
        b, a = press(NAMES)
        check("no edit: the object selected is deleted",
              "Sphere" in b["exist"] and "Sphere" not in a["exist"]
              and a["undo"] == b["undo"] + 1, (b, a))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    GUARD.stop()
    try:
        end_edit()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    if "area" in STATE:
        VIEW.SetBool("UseViewArea", STATE["area"])
        VIEW.SetBool("PerViewEdit", STATE["perview"])
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
