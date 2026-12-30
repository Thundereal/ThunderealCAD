# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a panel's script calls is there, and does what the line meant.

Register 1511. Our Python asked for names the program does not have, each met
only by the user who came there: a script does not say so before the line runs.

  - Assembly's "Insert Component" opens in a document with a group, which raised
    out of the panel. Groups are listed for what they hold to insert, at any
    depth; a group with nothing of that is not, nor the joints of an assembly;
    one that holds the active assembly offers what is beside it. What is
    clicked in a group is inserted.
  - FEM's flow velocity panel: the formula of Z is switched as that of X and Y.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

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


def run():
    try:
        FreeCADGui.activateWorkbench("AssemblyWorkbench")
        settle()
        step("Insert Component", insertComponent)
        step("flow velocity", flowVelocity)
    finally:
        note("DONE")
        os._exit(0)


QtCore.QTimer.singleShot(1500, run)
