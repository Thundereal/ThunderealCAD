# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a panel's script calls is there, and does what the line meant.

Register 1511. Our Python asked for names the program does not have, each met
only by the user who came there: a script does not say so before the line runs.

  - Assembly's "Insert Component" opens in a document with a group, which raised
    out of the panel. Groups are listed for what they hold to insert, at any
    depth; a group with nothing of that is not, nor the joints of an assembly;
    one that holds the active assembly offers what is beside it. What is
    clicked in a group is inserted.
    Its list's own menu shows what is hidden in the tree.
  - Assembly's bill of materials is exported to the file that is given.
  - BIM: a floor becomes a building part with what it held; a new layer goes to
    the IFC project; a project template's settings are taken.
  - Draft's circle, arc and polygon to tangents: two edges and a radius, or a point;
    a round edge, which most of these have no way for, ends nothing.
  - FEM's flow velocity panel: the formula of Z is switched as that of X and Y.
"""

import json
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
ASSEMBLY = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly")
ASSEMBLY.SetInt("GroundFirstPart", 2)  # never, and not asked


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def step(name, fn):
    try:
        fn()
    except Exception:
        check(name, False, traceback.format_exc()[-700:])
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    settle()


def view():
    return FreeCADGui.activeDocument().activeView()


def listed(item):
    """An item of the list as "name" or "name(what is below)" """
    below = " ".join(listed(item.child(i)) for i in range(item.childCount()))
    return item.text(0) + ("(%s)" % below if below else "")


def find(item, name):
    if item.text(0) == name:
        return item
    for i in range(item.childCount()):
        found = find(item.child(i), name)
        if found:
            return found
    return None


def insertComponent():
    import CommandInsertLink

    doc = FreeCAD.newDocument("Machine")
    doc.UndoMode = 1

    def group(name, *objs):
        made = doc.addObject("App::DocumentObjectGroup", name)
        made.Group = list(objs)
        return made

    def box(name):
        return doc.addObject("Part::Box", name)

    active = doc.addObject("Assembly::AssemblyObject", "Active")
    sub = doc.addObject("Assembly::AssemblyObject", "Sub")
    joints = sub.newObject("Assembly::JointGroup", "SubJoints")
    sub.addObject(box("InSub"))
    part = doc.addObject("App::Part", "Part")
    part.addObject(group("InPart", box("Deep")))
    group("Outer", group("Inner", box("Bolt")), group("Bare"))
    group("Notes", doc.addObject("App::FeaturePython", "Note"))
    group("Assemblies", sub)
    group("Mine", active, box("Beside"))
    group("Alone")
    doc.recompute()
    doc.saveAs(os.path.join(OUT, "machine.TStd"))
    check("the other assembly has its joints' group", joints in sub.Group, sub.Group)
    settle()

    def shown(parts):
        ASSEMBLY.SetBool("InsertShowOnlyParts", parts)
        panel = CommandInsertLink.TaskAssemblyInsertLink(
            active, FreeCADGui.activeDocument().activeView()
        )
        tree = panel.form.partList
        check("the list has the document", tree.topLevelItemCount() == 1, tree.topLevelItemCount())
        return panel, tree.topLevelItem(0)

    panel, top = shown(False)
    names = sorted(listed(top.child(i)) for i in range(top.childCount()))
    want = ["Assemblies(Sub(InSub))", "Mine(Beside)", "Outer(Inner(Bolt))", "Part(InPart(Deep))"]
    check("groups are listed for what they hold", names == want, names)
    bolt = find(top, "Bolt")
    if check("the part in the inner group is in the list", bolt is not None):
        before = len(active.Group)
        panel.onItemClicked(bolt)
        settle()
        check("clicked, it is inserted", panel.accept() and len(active.Group) == before + 1)
        links = [o.LinkedObject.Name for o in active.Group if hasattr(o, "LinkedObject")]
        check("... as a link to it", links == ["Bolt"], links)
    panel, top = shown(True)
    names = sorted(listed(top.child(i)) for i in range(top.childCount()))
    check("only parts: no group of solids alone", names == ["Assemblies(Sub)", "Part"], names)
    panel.reject()
    ASSEMBLY.RemBool("InsertShowOnlyParts")


def insertMenu():
    import CommandInsertLink

    doc = FreeCAD.newDocument("Menu")
    active = doc.addObject("Assembly::AssemblyObject", "Active")
    doc.addObject("Part::Box", "Shown")
    doc.addObject("Part::Box", "Hidden").ViewObject.ShowInTree = False
    doc.recompute()
    panel = CommandInsertLink.TaskAssemblyInsertLink(active, view())
    tree = panel.form.partList
    check("what is hidden in the tree is not listed", find(tree.topLevelItem(0), "Hidden") is None)
    menus = []

    def choose():
        menu = QtWidgets.QApplication.activePopupWidget()
        if menu:
            menus.append([a.text() for a in menu.actions()])
            menu.actions()[0].trigger()
            menu.close()

    QtCore.QTimer.singleShot(500, choose)
    beside = QtCore.QPoint(5, 5000)
    event = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, beside, QtCore.QPoint(50, 50))
    panel.eventFilter(tree, event)
    check("the list's menu opens beside its items", len(menus) == 1, menus)
    check("... and lists what is hidden", find(tree.topLevelItem(0), "Hidden") is not None)
    panel.reject()


def assemblyGone():
    """The assembly deleted, its edit over, while the panel is open (register 1679)"""
    import CommandInsertLink

    for kept in (True, False):
        doc = FreeCAD.newDocument("Gone")
        doc.UndoMode = 1
        active = doc.addObject("Assembly::AssemblyObject", "Active")
        doc.addObject("Part::Box", "Bolt")
        doc.recompute()
        panel = CommandInsertLink.TaskAssemblyInsertLink(active, view())
        item = find(panel.form.partList.topLevelItem(0), "Bolt")
        check("the part is listed while the assembly is there", item is not None)
        doc.removeObject(active.Name)
        if not kept:
            doc.clearUndos()
        before = len(doc.Objects)
        how = "deleted, but for Undo" if kept else "deleted for good"
        try:
            panel.onItemClicked(item)
            wrong = None
        except ReferenceError as err:
            wrong = err
        check(how + ": a part clicked makes nothing", not wrong and len(doc.Objects) == before,
              wrong or [o.Name for o in doc.Objects])
        check("... and nothing is listed any more", panel.form.partList.topLevelItemCount() == 0)
        panel.reject()


def billOfMaterials():
    import CommandCreateBom

    doc = FreeCAD.newDocument("Bill")
    active = doc.addObject("Assembly::AssemblyObject", "Active")
    active.addObject(doc.addObject("Part::Box", "Plate"))
    doc.recompute()
    view().setActiveObject("part", active)
    panel = CommandCreateBom.TaskAssemblyCreateBom()
    sheets = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Spreadsheet")
    sheets.SetString("ImportExportDelimiter", "|")
    path, other = os.path.join(OUT, "bill.csv"), os.path.join(OUT, "bill.txt")
    real, asked = QtWidgets.QFileDialog.getSaveFileName, []
    for answer in ("", path, other):
        QtWidgets.QFileDialog.getSaveFileName = lambda *a, **k: (
            asked.append(a[2]),
            (answer, ""),
        )[1]
        try:
            panel.form.btnExport.click()
        finally:
            QtWidgets.QFileDialog.getSaveFileName = real
        check("asked for the file", len(asked) == ("", path, other).index(answer) + 1, asked)
        check("... and written if one is given",
              [os.path.isfile(p) for p in (path, other)] == [bool(answer), answer == other])
    sheets.RemString("ImportExportDelimiter")
    for name, mark in ((path, ","), (other, "|")):
        text = open(name, encoding="utf-8").read() if os.path.isfile(name) else ""
        check("the file has the part, divided by " + mark, "Plate" in text and mark in text,
              repr(text[:200]))
    panel.reject()


def floorToBuildingPart():
    import ArchBuilding
    import ArchFloor
    import Draft

    doc = FreeCAD.newDocument("House")
    # the kinds that older documents hold; Arch.makeFloor makes building parts now
    olds = ((ArchFloor.makeFloor, "Building Storey"), (ArchBuilding.makeBuilding, "Building"))
    for make, kind in olds:
        box = doc.addObject("Part::Box", "Box")
        made = make([box])
        made.Label = "My " + kind
        doc.recompute()
        old = made.Name
        made.ViewObject.Proxy.convertToBuildingPart()
        settle(1)
        new = [o for o in box.InList if Draft.getType(o) == "BuildingPart"]
        check(kind + ": a building part holds what it held", len(new) == 1, box.InList)
        check(kind + ": it is of that type, under its label",
              bool(new) and (new[0].IfcType, new[0].Label) == (kind, "My " + kind),
              [(o.IfcType, o.Label) for o in new])
        check(kind + ": the old one is gone", doc.getObject(old) is None)


def ifcLayer():
    from bimcommands import BimLayers
    from nativeifc import ifc_tools

    def add(name):
        """A row for an IFC layer added in the dialog, and OK"""
        dialog = BimLayers.BIM_Layers()
        dialog.Activated()
        dialog.addItem()
        item = dialog.model.item(dialog.model.rowCount() - 1, 1)
        item.setText(name)
        item.setIcon(dialog.ifcicon)
        dialog.dialog.buttonOK.click()
        settle()
        return [o for o in FreeCAD.ActiveDocument.Objects if o.Label == name]

    doc = FreeCAD.newDocument("Layers")
    check("without an IFC project no layer is made", add("Nowhere") == [])
    project = ifc_tools.create_document_object(doc, silent=True)
    doc.recompute()
    made = add("Walls")
    check("a new layer is made", len(made) == 1, made)
    names = [e.Name for e in project.Proxy.ifcfile.by_type("IfcPresentationLayerAssignment")]
    check("... in the IFC project", names == ["Walls"], names)
    # Each save writes the view providers: one that gave its object to be written had an
    # error in the Report view for it, every time (register 1680)
    for obj in [o for o in doc.Objects if hasattr(o.ViewObject, "Proxy")]:
        proxy = obj.ViewObject.Proxy
        state = getattr(proxy, "dumps", proxy.__getstate__)()
        try:
            wrong = not isinstance(json.dumps(state), str)
        except TypeError as err:
            wrong = err
        check("what is saved of %s can be written" % type(proxy).__name__, not wrong, wrong)


def projectTemplate():
    from bimcommands import BimProjectManager

    path = os.path.join(OUT, "template.TStd")
    template = FreeCAD.newDocument("Template")
    template.Meta = {"unit": "5", "textsize": "7.5", "linewidth": "3"}
    template.saveAs(path)
    FreeCAD.closeDocument(template.Name)
    FreeCAD.newDocument("Project")
    units = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Units")
    was = units.GetInt("UserSchema", 0)
    FreeCADGui.activateWorkbench("BIMWorkbench")
    settle(1)
    bar = FreeCADGui.getMainWindow().statusBar().findChild(QtWidgets.QToolBar, "BIMStatusWidget")
    manager = BimProjectManager.BIM_ProjectManager()
    closed = []
    manager.reject = lambda: closed.append(True)
    real = QtWidgets.QFileDialog.getOpenFileName
    QtWidgets.QFileDialog.getOpenFileName = lambda *a, **k: (path, "")
    try:
        manager.loadTemplate()
    finally:
        QtWidgets.QFileDialog.getOpenFileName = real
        nudges = [a.text() for a in bar.nudge.menu().actions()]
        FreeCAD.Units.setSchema(was)
        units.SetInt("UserSchema", was)
        FreeCADGui.activateWorkbench("AssemblyWorkbench")
    draft = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Draft")
    lines = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
    check("a template is loaded to its end", closed == [True])
    check("... its text size and line width are set",
          (draft.GetFloat("textheight"), lines.GetInt("DefaultShapeLineWidth")) == (7.5, 3))
    check("... and the nudge is in its unit", '1"' in nudges, nudges)


def tangents():
    import Draft

    doc = FreeCAD.newDocument("Tangents")
    V = FreeCAD.Vector
    across = Draft.make_line(V(0, 0, 0), V(100, 0, 0))
    up = Draft.make_line(V(0, 0, 0), V(0, 100, 0))
    slope = Draft.make_line(V(100, 0, 0), V(0, 100, 0))
    ring = Draft.make_circle(10, placement=FreeCAD.Placement(V(50, 50, 0), FreeCAD.Rotation()))
    doc.recompute()
    view().viewTop()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle()
    edges = [o.Shape.Edges[0] for o in (across, up, slope, ring)]

    def start(command, tangents, points=()):
        FreeCADGui.runCommand(command)
        settle()
        tool = FreeCAD.activeDraftCommand
        tool.tangents, tool.tanpoints, tool.step = list(tangents), list(points), 1
        return tool

    def made(before):
        settle(1)
        new = [o for o in doc.Objects if o.Name not in before]
        return new[0] if len(new) == 1 else None

    def finishRadius(tool, radius):
        tool.numericRadius(radius)
        if tool.featureName == "Arc":  # goes on to its two angles
            tool.numericRadius(10)
            tool.numericRadius(80)

    def move(tool, point):
        x, y = view().getPointOnViewport(point)
        tool.action({"Type": "SoLocation2Event", "Position": (int(x), int(y)), "ShiftDown": False,
                     "CtrlDown": False, "AltDown": False, "Time": ""})

    for command in ("Draft_Circle", "Draft_Arc", "Draft_Polygon"):
        before = [o.Name for o in doc.Objects]
        finishRadius(start(command, edges[:2]), 5)
        new = made(before)
        base = new.Placement.Base if new else None
        check(command + ": to two lines and of a radius",
              new is not None and abs(abs(base.x) - 5) + abs(abs(base.y) - 5) < 1e-6, base)
        before = [o.Name for o in doc.Objects]
        finishRadius(start(command, edges[:1], [V(30, 20, 0)]), 15)
        new = made(before)
        base = new.Placement.Base if new else None
        check(command + ": to a line and a point, of a radius",
              new is not None and abs(abs(base.y) - 15) < 1e-6
              and abs(base.distanceToPoint(V(30, 20, 0)) - 15) < 1e-6, base)
        for where, at in (("on their bisector", V(30, 30, 0)), ("beside it", V(30, 24, 0)),
                          ("in the quarter beside theirs", V(-30, 24, 0))):
            tool = start(command, edges[:2])
            move(tool, at)
            center = tool.center
            check(command + ": to two lines, through the pointer " + where,
                  center is not None and abs(abs(center.x) - abs(center.y)) < 1e-6
                  and abs(tool.rad - abs(center.x)) < 1 and center.x * at.x > 0,
                  (center, tool.rad))
            tool.finish()
            settle()
        before = [o.Name for o in doc.Objects]
        tool = start(command, [edges[0], edges[3]])
        move(tool, V(30, 30, 0))
        tool.numericRadius(5)
        check(command + ": to a line and a circle, which has no way: nothing is made",
              made(before) is None and tool.center is None, tool.center)
        tool.finish()
        settle()


def flowVelocity():
    import ObjectsFem
    from femtaskpanels import task_constraint_flowvelocity as flow

    doc = FreeCAD.newDocument("Flow")
    ObjectsFem.makeAnalysis(doc).addObject(ObjectsFem.makeConstraintFlowVelocity(doc))
    obj = doc.FlowVelocity
    panel = flow._TaskPanel(obj)
    form = panel._paramWidget
    for axis in "XYZ":
        value, formula = getattr(form, "velocity" + axis), getattr(form, "formula" + axis)
        switch = getattr(form, "formula%sCB" % axis)
        getattr(form, "velocity%sBox" % axis).setChecked(False)  # "unspecified"
        switch.setChecked(False)
        switch.setChecked(True)
        check(
            axis + ": with a formula, the formula is open and the value not",
            formula.isEnabled() and not value.isEnabled(),
        )
        switch.setChecked(False)
        check(
            axis + ": without one, the value is and the formula not",
            value.isEnabled() and not formula.isEnabled(),
        )


def manyLinks():
    """A text with two links: asked before both are opened"""
    import Draft
    from draftguitools import gui_hyperlink

    doc = FreeCAD.newDocument("Links")
    text = Draft.make_text(["see https://example.com/a.html", "and https://example.com/b.html"])
    doc.recompute()
    tool = gui_hyperlink.Draft_Hyperlink()
    opened = []
    tool.open_hyperlink = opened.append
    for answer, count in (("Cancel", 0), ("Ok", 2)):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(text)
        asked = []

        def press():
            box = QtWidgets.QApplication.activeModalWidget()
            if isinstance(box, QtWidgets.QMessageBox):
                asked.append(box.text())
                box.button(getattr(QtWidgets.QMessageBox, answer)).click()

        QtCore.QTimer.singleShot(700, press)
        tool.Activated()
        settle()
        check("two links, %s: asked once, %d opened" % (answer, count),
              len(asked) == 1 and len(opened) == count, (asked, opened))


def run():
    try:
        FreeCADGui.activateWorkbench("AssemblyWorkbench")
        settle()
        step("Insert Component", insertComponent)
        step("Insert Component's menu", insertMenu)
        step("Insert Component, the assembly deleted", assemblyGone)
        step("bill of materials", billOfMaterials)
        step("floor to building part", floorToBuildingPart)
        step("IFC layer", ifcLayer)
        step("project template", projectTemplate)
        step("tangents", tangents)
        step("flow velocity", flowVelocity)
        step("links of a text", manyLinks)
    finally:
        note("DONE")
        os._exit(0)


QtCore.QTimer.singleShot(1500, run)
