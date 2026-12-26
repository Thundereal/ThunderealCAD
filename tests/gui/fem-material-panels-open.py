"""FEM's material panels open, and a material picked in one is the material made.

Register 763. Model > Material for solid crashed FreeCAD the moment its panel
opened: the panel wraps the .ui's material list for Python
(MatGui.MaterialTreeWidget) and sets its 'expanded', and the wrapper kept the
widget's address where the generated code reads a Base::BaseClass one. The
widget is a QWidget first and a BaseClass second, so every use of the wrapper
landed a QWidget's size before the widget.

Claims:
  - the wrapper around the material list of FEM's Material.ui reads the
    list's state: not expanded, as a new list is;
  - it makes no list beside the one it is given. It made one each time, which
    stayed for good, with all the materials in it (register 1226); with none
    given it makes one, and something that is no list is refused;
  - opening the list through the wrapper shows its drop-down, and closing it
    hides it again;
  - Model > Material for solid opens its panel on a part of an analysis;
    Steel-Generic picked in the panel's list and OK make a solid material of
    that card: its identifier, Young's modulus and Poisson ratio;
  - Model > Reinforced material opens its panel (two lists through the same
    wrapper) and OK makes the material.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "FemMaterialPanels"
STEPS = []
STATE = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def mw():
    return FreeCADGui.getMainWindow()


def settle(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def press(button):
    """A standard button of the task panel, clicked"""
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if not box.isVisible():
            continue
        for b in box.buttons():
            if b.isVisible() and box.standardButton(b) == button:
                b.click()
                return True
    return False


def popup_of(tree_widget):
    for frame in tree_widget.findChildren(QtWidgets.QFrame):
        if frame.windowFlags() & QtCore.Qt.Popup == QtCore.Qt.Popup:
            return frame
    return None


def steel():
    import Materials
    manager = Materials.MaterialManager()
    for uuid in manager.Materials:
        material = manager.getMaterial(uuid)
        if material.Name == "Steel-Generic":
            return material
    return None


def lists_there():
    """How many material lists the program has, shown or not"""
    return sum(w.metaObject().className() == "MatGui::MaterialTreeWidget"
               for w in QtWidgets.QApplication.allWidgets())


@step(1500)
def the_wrapper():
    import MatGui
    ui = FreeCADGui.PySideUic.loadUi(
        os.path.join(FreeCAD.getHomePath(), "Mod", "Fem", "Resources", "ui", "Material.ui"))
    STATE["ui"] = ui
    widget = ui.wgt_material_tree
    before = lists_there()
    tree = MatGui.MaterialTreeWidget(widget)
    check("the wrapper makes no list beside the one it is given", lists_there() == before,
          "%d, before %d" % (lists_there(), before))
    check("the wrapper reads a new list as not expanded", tree.expanded is False,
          "expanded %r" % tree.expanded)
    again = MatGui.MaterialTreeWidget(tree)
    check("nor does a wrapper given another one, and it reads the same list",
          lists_there() == before and again.expanded is False,
          "%d, before %d" % (lists_there(), before))
    refused = []
    for wrong in (5, ui):
        try:
            MatGui.MaterialTreeWidget(wrong)
        except TypeError as err:
            refused.append(str(err))
    check("what is no list is refused, and makes none",
          len(refused) == 2 and lists_there() == before,
          "%s; %d, before %d" % (refused, lists_there(), before))
    STATE["own"] = MatGui.MaterialTreeWidget()
    check("with none given it makes one", lists_there() == before + 1
          and STATE["own"].expanded is False, "%d, before %d" % (lists_there(), before))
    ui.show()
    settle(300)
    tree.expanded = True
    settle(300)
    popup = popup_of(widget)
    check("expanded through the wrapper, the list's drop-down shows",
          tree.expanded is True and popup is not None and popup.isVisible(),
          "expanded %r, drop-down %s" % (tree.expanded, popup is not None and popup.isVisible()))
    tree.expanded = False
    settle(300)
    check("closed through the wrapper, the drop-down is hidden",
          tree.expanded is False and popup is not None and not popup.isVisible(),
          "expanded %r, drop-down %s" % (tree.expanded, popup is not None and popup.isVisible()))
    ui.hide()


@step(500)
def a_part_in_an_analysis():
    import ObjectsFem
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Block")
    analysis = ObjectsFem.makeAnalysis(doc, "Analysis")
    doc.recompute()
    FreeCADGui.activateWorkbench("FemWorkbench")
    import FemGui
    FemGui.setActiveAnalysis(analysis)
    STATE["doc"] = doc
    check("an analysis with a part to give a material", box.Shape.isValid())


@step(1000)
def material_for_solid():
    doc = STATE["doc"]
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Block")
    before = set(o.Name for o in doc.Objects)
    FreeCADGui.runCommand("FEM_MaterialSolid")
    settle(1500)
    made = [doc.getObject(n) for n in set(o.Name for o in doc.Objects) - before]
    STATE["solid"] = made[0] if made else None
    if not check("Material for solid opens its panel",
                 bool(FreeCADGui.Control.activeDialog()) and STATE["solid"] is not None,
                 "made %s" % [o.Name for o in made]):
        return
    card = steel()
    if not check("the Steel-Generic card is installed", card is not None):
        return
    STATE["card"] = card
    lists = [w for w in mw().findChildren(QtWidgets.QWidget)
             if w.metaObject().className() == "MatGui::MaterialTreeWidget" and w.isVisible()]
    if not check("the panel has its material list", len(lists) == 1, len(lists)):
        return
    # the person opens the list and picks the card in it
    import MatGui
    MatGui.MaterialTreeWidget(lists[0]).expanded = True
    settle(500)
    view = popup_of(lists[0]).findChild(QtWidgets.QTreeView)
    model = view.model()
    hits = model.match(model.index(0, 0), QtCore.Qt.UserRole, card.UUID, 1,
                       QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive)
    if not check("Steel-Generic is in the panel's list", bool(hits)):
        return
    view.setCurrentIndex(hits[0])
    view.selectionModel().select(hits[0], QtCore.QItemSelectionModel.ClearAndSelect)
    view.clicked.emit(hits[0])
    settle(800)
    check("OK closes the panel", press(QtWidgets.QDialogButtonBox.Ok)
          and (settle(800) or not FreeCADGui.Control.activeDialog()))


@step(500)
def the_solid_material_made():
    solid, card = STATE.get("solid"), STATE.get("card")
    if solid is None or card is None:
        check("a solid material was made", False)
        return
    mat = solid.Material
    check("the material made is Steel-Generic's card", solid.UUID == card.UUID,
          "UUID %s, card %s" % (solid.UUID, card.UUID))
    check("with its Young's modulus and Poisson ratio",
          mat.get("YoungsModulus") == card.Properties.get("YoungsModulus")
          and mat.get("PoissonRatio") == card.Properties.get("PoissonRatio"),
          "E %r nu %r, card E %r nu %r" % (mat.get("YoungsModulus"), mat.get("PoissonRatio"),
                                          card.Properties.get("YoungsModulus"),
                                          card.Properties.get("PoissonRatio")))


@step(800)
def reinforced_material():
    doc = STATE["doc"]
    FreeCADGui.Selection.clearSelection()
    before = set(o.Name for o in doc.Objects)
    FreeCADGui.runCommand("FEM_MaterialReinforced")
    settle(1500)
    made = [doc.getObject(n) for n in set(o.Name for o in doc.Objects) - before]
    lists = [w for w in mw().findChildren(QtWidgets.QWidget)
             if w.metaObject().className() == "MatGui::MaterialTreeWidget" and w.isVisible()]
    check("Reinforced material opens its panel, with its two material lists",
          bool(FreeCADGui.Control.activeDialog()) and len(lists) == 2,
          "made %s, lists %d" % ([o.Name for o in made], len(lists)))
    ok = press(QtWidgets.QDialogButtonBox.Ok)
    settle(800)
    check("OK closes it and the reinforced material is made",
          ok and not FreeCADGui.Control.activeDialog()
          and any(getattr(getattr(o, "Proxy", None), "Type", "") == "Fem::MaterialReinforced"
                  for o in made),
          [(o.Name, getattr(getattr(o, "Proxy", None), "Type", None)) for o in made])


def finish():
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
