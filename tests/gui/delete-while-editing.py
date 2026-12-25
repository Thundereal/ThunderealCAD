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

Only an editor that deletes elements is handed the elements selected of its
object (Gui::ViewProvider::deletesElementsInEdit): a sketch, and a TechDraw
view for its cosmetic elements. The others read onDelete() as their object
being deleted -- a PartDesign feature in edit, a face of it selected, left
its body, the next feature losing its base. Rows:
  - a Pad in edit, a face of it: the body, the tip, the next feature's base
    and the panel as they were, no undo step; the same for a Pocket, the tip;
  - a MultiTransform in edit, a face of it: its transformations stay;
  - a TechDraw view in edit: a cosmetic vertex of it goes, an edge of it
    that is not cosmetic is refused;
  - a Python view provider whose proxy says yes (deletesElementsInEdit) is
    handed the elements; one with no such method is not;
  - with no edit open, a PartDesign feature deleted goes as before (its
    body takes the tip back).

What is refused is said: a line in the status bar naming the edit by its
label, and the same line once in the report view; no box. With a task panel
open for the edit the line says to press OK or Cancel in it; an edit with no
panel (a TechDraw view's, a Python one's) is told to be finished, no button
named. An edit open in one document leaves the objects of another alone that
it has nothing to do with: Delete deletes them (register 1123; those it is
linked with are edit-blocks-its-own-document.py's). An element delete that works,
and a Delete with no edit open, say nothing. An element the editor deletes
nothing for (a sketch's origin) leaves no undo step.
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
    if not info:
        return None
    # a feature edited in its body: the body, and the feature by subname
    obj = info[0].getSubObject(info[1], 1) if info[1] else info[0]
    return obj.Name if obj is not None else info[0].Name


def selected():
    return sorted("%s%s" % (s.ObjectName, ("." + ",".join(s.SubElementNames))
                             if s.SubElementNames else "")
                  for s in FreeCADGui.Selection.getSelectionEx("", 0))


def select(pairs):
    FreeCADGui.Selection.clearSelection()
    for obj, sub in pairs:
        FreeCADGui.Selection.addSelection(DOC, obj, sub)
    settle(0.3)


LINE = "Delete is not available while editing"
PANEL = "Press OK or Cancel in the task panel first."
FINISH = "Finish the edit first."


WARNINGS = []


def heard(notifier, message, level):
    """every console warning, as sent: the report view shows a line that
    repeats a recent one once, with a count, so it is not what is counted"""
    if level == "Warning":
        WARNINGS.append(message)


def action_label():
    """the status bar's message line (MainWindow::showMessage): named
    actionLabel once the status bar items have it, SB_ActionLabel before"""
    return next((w for w in mw().statusBar().findChildren(QtWidgets.QLabel)
                 if w.objectName() in ("actionLabel", "SB_ActionLabel")), None)


def status_text():
    label = action_label()
    return label.text() if label is not None else ""


def press(names):
    """Delete as the key runs it; what it left, and what it said"""
    before = {"exist": [n for n in names if doc().getObject(n) is not None],
              "undo": doc().UndoCount, "sel": selected(), "panel": FreeCADGui.Control.activeDialog()}
    del BOXES[:]
    mark = len(WARNINGS)
    label = action_label()
    if label is not None:
        label.clear()
    FreeCADGui.runCommand("Std_Delete", 0)
    status = status_text()
    settle(0.8)
    said = [m for m in WARNINGS[mark:] if LINE in m]
    after = {"exist": [n for n in names if doc().getObject(n) is not None],
             "undo": doc().UndoCount, "sel": selected(), "panel": FreeCADGui.Control.activeDialog(),
             "boxes": list(BOXES), "status": status, "said": said}
    return before, after


def silent(tag, after):
    check("%s: nothing is said" % tag,
          LINE not in after["status"] and not after["said"] and not after["boxes"],
          (after["status"], after["said"], after["boxes"]))


def kept(tag, before, after, edit_before, panel_in=None, wording="panel"):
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
    label = doc().getObject(edit_before).Label if doc().getObject(edit_before) else edit_before
    check("%s: the status bar says why, naming the edit" % tag,
          after["status"].startswith(LINE) and label in after["status"], after["status"])
    tail = PANEL if wording == "panel" else FINISH
    check("%s: ... %s" % (tag, "to press OK or Cancel in its panel" if wording == "panel"
                          else "to finish the edit, naming no button"),
          after["status"].endswith(tail), after["status"])
    check("%s: ... and the report view, once (one warning sent)" % tag,
          len(after["said"]) == 1 and label in after["said"][0] and not after["boxes"],
          (after["said"], after["boxes"]))


def undo_damage(d, b, a):
    """a row that failed by changing the document: taken back, so that the
    next row starts from what it expects"""
    if a["undo"] > b["undo"]:
        end_edit()
        for _ in range(a["undo"] - b["undo"]):
            d.undo()
        d.recompute()
        settle(0.8)
        note("INFO taken back: %d undo step(s)" % (a["undo"] - b["undo"]))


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
    import Sketcher
    sk.addConstraint(Sketcher.Constraint("Coincident", 0, 2, 1, 1))
    sk.Label = "Outline"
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
CALLS = {}


class ProxyVP:
    """a Python view provider that takes an edit; says yes to elements in
    edit when \a yes, has no deletesElementsInEdit at all otherwise"""

    def __init__(self, vobj, tag):
        self.tag = tag
        vobj.Proxy = self

    def setEdit(self, vobj, mode=0):
        return True

    def unsetEdit(self, vobj, mode=0):
        return True

    def onDelete(self, vobj, subelements):
        CALLS.setdefault(self.tag, []).append(list(subelements))
        return False


class YesVP(ProxyVP):
    def deletesElementsInEdit(self, subelements):
        return True


def make_body(d):
    body = d.addObject("PartDesign::Body", "Body")
    body.Placement.Base = FreeCAD.Vector(0, -80, 0)
    sk = body.newObject("Sketcher::SketchObject", "Profile")
    sk.AttachmentSupport = (body.Origin.OriginFeatures[3], [""])
    sk.MapMode = "FlatFace"
    pts = [FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(20, 0, 0),
           FreeCAD.Vector(20, 20, 0), FreeCAD.Vector(0, 20, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sk
    pad.Length = 10
    sk2 = body.newObject("Sketcher::SketchObject", "Hole")
    sk2.AttachmentSupport = (body.Origin.OriginFeatures[3], [""])
    sk2.MapMode = "FlatFace"
    sk2.addGeometry(Part.Circle(FreeCAD.Vector(5, 5, 0), FreeCAD.Vector(0, 0, 1), 2))
    pocket = body.newObject("PartDesign::Pocket", "Pocket")
    pocket.Profile = sk2
    pocket.Type = "ThroughAll"
    pocket.Reversed = True
    d.recompute()
    return body


def body_state(d):
    body = d.getObject("Body")
    pocket = d.getObject("Pocket")
    return {"group": [o.Name for o in body.Group],
            "tip": body.Tip.Name if body.Tip else None,
            "pocket base": pocket.BaseFeature.Name if pocket and pocket.BaseFeature else None}


def face_rows(d, target):
    """\a target in edit, a face of it selected through the body"""
    activate(windows("3d")[0])
    gdoc().setEdit(target)
    settle(1.5)
    if not check("%s: in edit" % target, edit_name() == target, edit_name()):
        end_edit()
        return
    s0 = body_state(d)
    select([("Body", "%s.Face1" % target)])
    b, a = press(NAMES + ["Body", "Pad", "Pocket", "MultiTransform"])
    s1 = body_state(d)
    check("%s in edit, a face of it: the body, its tip and the next feature's base are as "
          "they were" % target, s1 == s0, (s0, s1))
    kept("%s in edit, a face of it" % target, b, a, target)
    end_edit()
    undo_damage(d, b, a)


def run():
    try:
        GUARD.start(200)
        FreeCAD.Console.AttachObserver(heard)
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
            c0 = len(d.Sketch.Constraints)
            b, a = press(NAMES)
            check("sketch in edit, a line deleted still takes its coincidence with it, and "
                  "the sketch solves", len(d.Sketch.Constraints) == c0 - 1
                  and d.Sketch.solve() == 0, (c0, len(d.Sketch.Constraints)))
            check("sketch in edit, a line of it selected: the line goes",
                  len(d.Sketch.Geometry) == g0 - 1 and "Sketch" in a["exist"],
                  (g0, len(d.Sketch.Geometry)))
            silent("sketch in edit, a line of it", a)
            other = FreeCAD.newDocument("OtherDocument")
            other.addObject("Part::Box", "OtherBox")
            other.recompute()
            FreeCAD.setActiveDocument(DOC)
            activate(three[0])
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection("OtherDocument", "OtherBox", "")
            settle(0.3)
            mark = len(WARNINGS)
            label = action_label()
            if label is not None:
                label.clear()
            FreeCADGui.runCommand("Std_Delete", 0)
            status = status_text()
            settle(0.8)
            check("sketch in edit, an object of another document selected: it is deleted",
                  other.getObject("OtherBox") is None)
            check("... nothing is refused, and the sketch is still in edit",
                  not [m for m in WARNINGS[mark:] if LINE in m] and edit_name() == "Sketch",
                  (status, edit_name()))
            FreeCAD.closeDocument("OtherDocument")
            FreeCAD.setActiveDocument(DOC)
            settle(0.5)
            activate(three[0])
            select([("Sketch", "RootPoint")])
            g0 = len(d.Sketch.Geometry)
            b, a = press(NAMES)
            check("sketch in edit, its origin selected: nothing is deleted, no undo step",
                  len(d.Sketch.Geometry) == g0 and a["undo"] == b["undo"],
                  (g0, len(d.Sketch.Geometry), b["undo"], a["undo"]))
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
                silent("assembly in edit", a)
            end_edit()
        except ImportError as e:
            note("INFO no assembly: %s" % e)

        # -- element deletes go only to an editor that deletes elements ------
        d.clearUndos()
        make_body(d)
        settle(1.0)
        face_rows(d, "Pad")
        face_rows(d, "Pocket")
        try:
            body = d.getObject("Body")
            mt = body.newObject("PartDesign::MultiTransform", "MultiTransform")
            mt.Originals = [d.getObject("Pocket")]
            mir = body.newObject("PartDesign::Mirrored", "Mirrored")
            mir.MirrorPlane = (body.Origin.OriginFeatures[4], [""])
            mt.Transformations = [mir]
            body.Tip = mt
            d.recompute()
            note("INFO MultiTransform: valid %s, transformations %s, in body %s" % (
                mt.isValid(), [o.Name for o in mt.Transformations],
                [o.Name for o in body.Group]))
            activate(windows("3d")[0])
            gdoc().setEdit(mt)
            settle(1.5)
            if check("MultiTransform: in edit", edit_name() == "MultiTransform", edit_name()):
                select([("Body", "MultiTransform.Face1")])
                b, a = press(NAMES + ["MultiTransform", "Mirrored"])
                check("MultiTransform in edit, a face of it: its transformations stay",
                      d.getObject("Mirrored") is not None
                      and [o.Name for o in mt.Transformations] == ["Mirrored"],
                      (d.getObject("Mirrored"), [o.Name for o in mt.Transformations]))
                kept("MultiTransform in edit, a face of it", b, a, "MultiTransform")
                undo_damage(d, b, a)
            end_edit()
        except Exception:
            note("ABORT MultiTransform " + traceback.format_exc().replace("\n", " | "))

        # a TechDraw view in edit: a cosmetic vertex of it, and a plain edge
        view = d.getObject("View")
        view.makeCosmeticVertex(FreeCAD.Vector(5, 5, 0))
        d.recompute()
        settle(1.0)
        cosmetic = None
        for i in range(64):
            if view.getCosmeticVertexBySelection("Vertex%d" % i) is not None:
                cosmetic = "Vertex%d" % i
                break
        activate(windows("page")[0])
        gdoc().setEdit(view)
        settle(1.5)
        td_panel = FreeCADGui.Control.activeDialog()
        note("INFO TechDraw view in edit: a task panel %s" % td_panel)
        if check("the TechDraw view is in edit, with a cosmetic vertex",
                 edit_name() == "View" and cosmetic is not None, (edit_name(), cosmetic)):
            n0 = len(view.CosmeticVertexes)
            select([("View", cosmetic)])
            b, a = press(NAMES)
            check("TechDraw view in edit, a cosmetic vertex of it: it goes, the view stays",
                  len(view.CosmeticVertexes) == n0 - 1 and "View" in a["exist"],
                  (n0, len(view.CosmeticVertexes), a["exist"]))
            select([("View", "Edge1")])
            b, a = press(NAMES)
            if not td_panel:
                # an edit with no panel of its own: what is kept is the edit
                a["panel"] = b["panel"] = True
            kept("TechDraw view in edit, an edge of it that is not cosmetic", b, a, "View",
                 wording="panel" if td_panel else "finish")
            undo_damage(d, b, a)
        end_edit()

        # Python view providers: a yes from the proxy, and no such method
        for tag, cls in (("PyYes", YesVP), ("PySilent", ProxyVP)):
            obj = d.addObject("Part::FeaturePython", tag)
            obj.Shape = Part.makeBox(5, 5, 5, FreeCAD.Vector(60, 60, 0))
            cls(obj.ViewObject, tag)
            d.recompute()
            activate(windows("3d")[0])
            gdoc().setEdit(obj)
            settle(1.0)
            if not check("%s: in edit" % tag, edit_name() == tag, edit_name()):
                end_edit()
                continue
            select([(tag, "Edge1")])
            u0 = d.UndoCount
            b, a = press(NAMES + [tag])
            got = CALLS.get(tag, [])
            if tag == "PyYes":
                check("a Python editor that says yes is handed the element",
                      got == [["Edge1"]] and d.getObject(tag) is not None, got)
            else:
                check("a Python editor with no deletesElementsInEdit is not handed it",
                      got == [] and d.getObject(tag) is not None and d.UndoCount == u0,
                      (got, d.UndoCount - u0))
                check("... and, with no task panel open for it, the line says to finish the "
                      "edit", a["status"] == "%s %s. %s" % (LINE, tag, FINISH)
                      and len(a["said"]) == 1, (a["status"], a["said"]))
            end_edit()

        # with no edit open, a PartDesign feature deleted goes as before
        activate(windows("3d")[0])
        s0 = body_state(d)
        tip = s0["tip"]
        if not check("the body has a tip", tip is not None, s0):
            return
        select([("Body", "%s." % tip)])
        b, a = press([tip])
        s1 = body_state(d) if d.getObject("Pocket") else {"group": [], "tip": None}
        check("no edit: a PartDesign feature deleted goes, its body takes the tip back",
              d.getObject(tip) is None and tip not in s1["group"] and s1["tip"] != tip,
              (s0, s1, BOXES))

        # -- no edit --------------------------------------------------------
        activate(three[0])
        select([("Sphere", "")])
        b, a = press(NAMES)
        check("no edit: the object selected is deleted",
              "Sphere" in b["exist"] and "Sphere" not in a["exist"]
              and a["undo"] == b["undo"] + 1, (b, a))
        silent("no edit", a)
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
        FreeCAD.Console.DetachObserver(heard)
    except Exception:
        pass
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
