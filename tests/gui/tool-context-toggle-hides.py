"""A click on a checked tool context toggle takes its tool bars away, whatever asks (register 1118).

The user, 2026-12-25: "I thought the toolbar visibility is controlled by
Std_ToolContext_PMI, which by the way can only activate when pressed, but cannot
be deactivated when pressed again", and of a session with another document whose
dimension was in edit: "no pmi group is active, and no annotation is edited, yet
that Std_ToolContext_PMI button in the toolbar cannot be toggled".

In Part Design, claims for Sheet Metal, Surface and PMI, an object active in the view
under the context's key:
  - its tool bar is shown and the toggle checked; a click on the toggle hides the one
    and unchecks the other, stores no pin, and the object stays active;
  - hidden it stays through a recompute, an undo, another workbench and back, another
    document brought to the front and back, the same object made active again;
  - another object made active under the key: shown again;
  - none active any more: hidden, the toggle unchecked with it.
For PMI, a dimension in edit:
  - shown; a click hides it for that edit, a recompute in it too; the next edit shows it;
  - another document in front while it is in edit: hidden there, the toggle unchecked,
    a click shows and one more hides it; back in the first document it is shown.
"""
import os

_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "pd-extensions-toolbar.py"), encoding="utf-8").read()
# the helpers of the test of the toggles alone: the tool bars, the toggles, the pins
exec(compile(_src[: _src.index("def run():")], "pd-extensions-toolbar.py", "exec"))

# PMI has none: its group is not something to make active
KEYS = {"Sheet Metal": "pdsheetmetal", "Surface": "pdsurface"}


def state_of(cmd, bar):
    act = action(cmd)
    return shown(bar), act.isChecked()


def click(cmd):
    """The toggle's button on the tool bar, pressed; its action where there is none"""
    from PySide6 import QtTest
    act = action(cmd)
    host = toolbar("Part Design Extensions")
    for b in host.findChildren(QtWidgets.QToolButton) if host else []:
        if b.defaultAction() == act and b.isVisible():
            QtTest.QTest.mouseClick(b, QtCore.Qt.LeftButton)
            settle(0.6)
            return
    act.trigger()
    settle(0.6)


def front(doc):
    FreeCADGui.getMainWindow().setActiveWindow(
        FreeCADGui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")[0])
    FreeCAD.setActiveDocument(doc.Name)
    settle(0.8)


def by_key(doc, other, pins, cmd, bar):
    key = KEYS[bar]
    view = FreeCADGui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")[0]
    one, two = doc.getObject("One"), doc.getObject("Two")
    on, off = (True, True), (False, False)
    check("%s: nothing asks: hidden, unchecked" % bar, state_of(cmd, bar) == off, state_of(cmd, bar))
    view.setActiveObject(key, one)
    settle(0.6)
    check("%s: an object active: shown, checked" % bar, state_of(cmd, bar) == on, state_of(cmd, bar))
    click(cmd)
    check("%s: a click takes it away and unchecks the toggle" % bar, state_of(cmd, bar) == off,
          state_of(cmd, bar))
    check("%s: ... no pin, the object still active" % bar,
          not pins.GetBool(cmd.split("_")[-1], False) and view.getActiveObject(key) == one)
    doc.openTransaction("a label")
    one.Label = "Other name"
    doc.commitTransaction()
    doc.recompute()
    settle(0.4)
    a = state_of(cmd, bar)
    doc.undo()
    settle(0.6)
    check("%s: ... stays so through a recompute and an undo" % bar,
          a == off and state_of(cmd, bar) == off, (a, state_of(cmd, bar)))
    activate("PartWorkbench")
    activate("PartDesignWorkbench")
    check("%s: ... another workbench and back" % bar, state_of(cmd, bar) == off, state_of(cmd, bar))
    front(other)
    a = state_of(cmd, bar)
    front(doc)
    check("%s: ... another document and back" % bar, a == off and state_of(cmd, bar) == off,
          (a, state_of(cmd, bar)))
    view.setActiveObject(key, one)
    settle(0.6)
    check("%s: ... the same object made active again" % bar, state_of(cmd, bar) == off,
          state_of(cmd, bar))
    view.setActiveObject(key, two)
    settle(0.6)
    check("%s: another object made active: shown again" % bar, state_of(cmd, bar) == on,
          state_of(cmd, bar))
    view.setActiveObject(key, None)
    settle(0.1)
    check("%s: none active: hidden, and the toggle with it" % bar, state_of(cmd, bar) == off,
          state_of(cmd, bar))


def by_edit(doc, other, cmd, bar):
    on, off = (True, True), (False, False)
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    doc.recompute()
    faces = [next("%s.Face%d" % (box.Name, i + 1) for i, f in enumerate(box.Shape.Faces)
                  if abs(f.CenterOfMass.x - x) < 1e-6) for x in (0, 10)]
    FreeCADGui.Selection.clearSelection()
    for f in faces:
        FreeCADGui.Selection.addSelection(doc.Name, body.Name, f)
    FreeCADGui.runCommand("PMI_Dimension")
    settle(1)
    FreeCADGui.Control.closeDialog()
    gui = FreeCADGui.getDocument(doc.Name)
    gui.resetEdit()
    settle(0.6)
    check("the Body's first annotation switched the toggle on", state_of(cmd, bar) == on,
          state_of(cmd, bar))
    click(cmd)
    dims = [o for o in doc.Objects if o.TypeId == "PMI::Dimension"]
    if not check("a dimension is there, nothing asks", len(dims) == 1 and state_of(cmd, bar) == off,
                 (len(dims), state_of(cmd, bar))):
        return
    gui.setEdit(dims[0])
    settle(0.8)
    check("in edit: shown, checked", state_of(cmd, bar) == on, state_of(cmd, bar))
    click(cmd)
    a = state_of(cmd, bar)
    doc.recompute()
    settle(0.5)
    check("a click hides it for that edit, a recompute too", a == off and state_of(cmd, bar) == off,
          (a, state_of(cmd, bar)))
    check("... and the edit goes on", gui.getInEdit() is not None)
    gui.resetEdit()
    settle(0.6)
    gui.setEdit(dims[0])
    settle(0.8)
    check("the next edit shows it", state_of(cmd, bar) == on, state_of(cmd, bar))
    front(other)
    check("another document in front, the edit open behind it: hidden, unchecked",
          state_of(cmd, bar) == off and gui.getInEdit() is not None,
          (state_of(cmd, bar), gui.getInEdit() is not None))
    click(cmd)
    a = state_of(cmd, bar)
    click(cmd)
    check("... a click there shows it, one more hides it", (a, state_of(cmd, bar)) == (on, off),
          (a, state_of(cmd, bar)))
    front(doc)
    check("... back in the first: shown", state_of(cmd, bar) == on, state_of(cmd, bar))
    gui.resetEdit()
    settle(0.5)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        pins = FreeCAD.ParamGet(PINS)
        for cmd, _ in TOGGLES:
            pins.RemBool(cmd.split("_")[-1])
        other = FreeCAD.newDocument("Behind")
        doc = FreeCAD.newDocument("Toggles")
        doc.UndoMode = 1
        for n in ("One", "Two"):
            doc.addObject("App::DocumentObjectGroup", n)
        doc.recompute()
        activate("PartDesignWorkbench")
        for cmd, bar in TOGGLES:
            if bar in KEYS:
                by_key(doc, other, pins, cmd, bar)
        by_edit(doc, other, "Std_ToolContext_PMI", "PMI")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    pins = FreeCAD.ParamGet(PINS)
    for cmd, _ in TOGGLES:
        pins.RemBool(cmd.split("_")[-1])
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCADGui.getDocument(name).resetEdit()
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
