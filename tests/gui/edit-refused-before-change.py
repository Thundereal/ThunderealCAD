"""A refused edit leaves nothing written: the guard asks before the change.

App::Document::UserEditGuard refuses a user's change to a document that is
still loading (LiveImport): at the write, it says why in the report and
throws Base::AbortException, which Command::_invoke takes as "stopped, and
explained". For a property it was asked in DocumentObject::onChanged, after
the value was set: the report said "Stopped at Props.Flag", and Props.Flag
kept the new value. And a command that wrote elsewhere first kept that
write, committed as an undo step, because the command's transaction commits
whatever it holds as it unwinds (register 308). It is now asked in
onBeforeChange as well, before the value changes, and the outermost guard
aborts the active transaction when anything was refused under it.

The property editor, the tree's rename and an expression binding are no
commands, and wrote a loading document unrefused: they now raise the guard
a command has. Std_Delete showed the guard's abort in a modal "Delete
failed" box, and so did the Link commands and Std_Group / Std_Part in
boxes of their own; they now let the abort through.

What is done: two documents, made here. "EditLive" holds Nest (a
Part::Feature box) and Props (a FeaturePython with a bool, an enum, a
colour and a length); "EditOther" holds Keep. EditLive is held loading with
FreeCADGui.setLiveImport, as an import holds it; a watchdog closes any modal
box that opens, and says so. Then, while it is held:
  - a command sets Props.Flag;
  - a command sets Keep.Label in EditOther, then Props.Flag;
  - a command sets an expression on Props.Length;
  - a command sets Nest's view property LineWidth (a view property: lets
    through, as before -- the guard exempts the object's ViewObject mirror);
  - a command sets Keep.Label alone (EditOther is not loading: lands);
  - a Label is typed into the property editor, and an expression ("=7")
    into Props.Length's row; a bool, an enum and a colour of Props are
    changed by their editors' own widgets, as a mouse does;
  - Nest is renamed in the tree (F2's editor); Std_Delete is run on Nest,
    then Std_LinkMake on it, then Std_Group;
  - Nest is double clicked in the tree, and dropped on Props there (both
    refused whole by the tree, before the guard: said, nothing written);
  - the placement dialog is opened on Nest, its x set and OK pressed;
  - Props.Flag is removed, and set Hidden, by the property editor's context
    menu;
  - Std_LinkReplace on an object in a group, and Std_LinkUnlink on a link in
    it (register 364: the guard's abort was taken for a cancelled recompute
    and shown in a "Recompute cancelled" box).
First, in a document of its own with nothing loading: a replacement whose
recompute is cancelled (a script feature presses Esc while it is recomputed,
and Esc's question is answered Yes) still says so in its box.
And once EditLive is no longer held: an expression set on Props.Length is
evaluated by a recompute, and the bool's box writes again.

What is asserted: each refused edit is said by the guard, opens no box,
leaves the value as it was and leaves no undo step, in either document; the
widget shows the old value; the edits the guard lets through land.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Scored against the tree before the change: see the commit
message.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GUARD = "still being filled in"
# what the tree says when it refuses a drop or a double click whole
TREE_REFUSAL = "cannot be edited until that finishes"
LIVE = "EditLive"
OTHER = "EditOther"

state = {"done": False, "said": [], "tree": [], "modals": [], "watch": None, "pick": None}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if GUARD in msg:
        state["said"].append(msg.strip()[:200])
    if TREE_REFUSAL in msg:
        state["tree"].append(msg.strip()[:200])


def watchdog():
    """A modal box is noted and closed: a test must not wait on one. A
    context menu is answered by state["pick"]: the entry of that text is
    chosen (toggled, for a check box), else the menu is closed."""
    menu = QtWidgets.QApplication.activePopupWidget()
    if isinstance(menu, QtWidgets.QMenu):
        text, state["pick"] = state["pick"], None
        chosen = None
        for action in menu.actions():
            if text and action.text().replace("&", "").split("\t")[0] == text:
                chosen = action
        if chosen is not None and chosen.isVisible() and chosen.isEnabled():
            menu.setActiveAction(chosen)
            QtTest.QTest.keyClick(menu, QtCore.Qt.Key_Return)
        else:
            if text:
                state["modals"].append("no entry %r in the context menu" % text)
            menu.close()
        return
    box = QtWidgets.QApplication.activeModalWidget()
    if box is not None:
        text = box.windowTitle()
        if isinstance(box, QtWidgets.QMessageBox):
            text += ": " + box.text()
        state["modals"].append(text[:200])
        if isinstance(box, QtWidgets.QMessageBox) and "really want to abort" in box.text():
            # Esc's own question during a recompute: answered as the user
            # who pressed Esc answers it (cancelled_recompute)
            box.button(QtWidgets.QMessageBox.Yes).click()
        else:
            box.reject()


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def find(model, parent, text):
    for row in range(model.rowCount(parent)):
        index = model.index(row, 0, parent)
        if str(model.data(index, QtCore.Qt.DisplayRole)) == text:
            return index
        if model.rowCount(index):
            inner = find(model, index, text)
            if inner is not None:
                return inner
    return None


def property_editor():
    for view in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeView):
        if view.metaObject().className() == "Gui::PropertyEditor::PropertyEditor" \
                and view.isVisible() and view.model() is not None \
                and find(view.model(), QtCore.QModelIndex(), "Label") is not None:
            return view
    return None


def model_tree():
    for view in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if view.metaObject().className() == "Gui::TreeWidget" and view.isVisible():
            return view
    return None


def item_of(tree, label):
    found = tree.findItems(label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive, 0)
    return found[0] if found else None


def select_nest(doc):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Nest")
    pump(0.3)


def verdict(what, doc, shown):
    nest = doc.getObject("Nest")
    check("%s: refused by the edit guard" % what, bool(state["said"]), state["said"][:1])
    check("%s: no modal box opened" % what, not state["modals"], state["modals"])
    check("%s: the document still holds Nest, labelled Nest" % what,
          nest is not None and nest.Label == "Nest", nest.Label if nest else None)
    check("%s: the widget shows the old value" % what, shown == "Nest", repr(shown))
    del state["said"][:]
    del state["modals"][:]
    # a step that wrote must not decide the next one's outcome
    if nest is not None and nest.Label != "Nest":
        nest.Label = "Nest"
        pump(0.3)


def editor_row(doc, name):
    """The property editor showing Props, and the value index of a row."""
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Props")
    pump(0.3)
    view = property_editor()
    if view is None:
        return None, None
    model = view.model()
    row = find(model, QtCore.QModelIndex(), name)
    if row is None:
        return view, None
    return view, model.index(row.row(), 1, row.parent())


def shown_at(view, name):
    model = view.model()
    row = find(model, QtCore.QModelIndex(), name)
    return str(model.data(model.index(row.row(), 1, row.parent()), QtCore.Qt.DisplayRole))


def by_mouse(doc, name, what, act):
    """A value set the way a mouse sets it: the editor's own widget changed,
    and the signal the editor commits on."""
    props = doc.getObject("Props")
    old = getattr(props, name)
    view, index = editor_row(doc, name)
    if index is None:
        check("%s: found" % what, False, "no property editor row %s" % name)
        return
    before = shown_at(view, name)
    view.setCurrentIndex(index)
    view.clicked.emit(index)
    pump(0.3)
    box = view.indexWidget(index)
    if box is None:
        check("%s: the editor opened" % what, False)
        return
    act(box)
    pump(0.5)
    now = getattr(props, name)
    check("%s: refused by the edit guard" % what, bool(state["said"]), state["said"][:1])
    check("%s: no modal box opened" % what, not state["modals"], state["modals"])
    check("%s: the document keeps the old value" % what, now == old, "%r -> %r" % (old, now))
    shown = shown_at(view, name)
    check("%s: the widget shows the old value" % what, shown == before,
          "%r -> %r" % (before, shown))
    del state["said"][:]
    del state["modals"][:]
    if now != old:
        setattr(props, name, old)
        pump(0.3)


def pick_other(box):
    combo = box if isinstance(box, QtWidgets.QComboBox) else box.findChild(QtWidgets.QComboBox)
    other = 1 if combo.currentIndex() == 0 else 0
    combo.setCurrentIndex(other)
    combo.activated.emit(other)


def pick_red(box):
    button = box
    if button.metaObject().className() != "Gui::ColorButton":
        for child in box.findChildren(QtWidgets.QPushButton):
            if child.metaObject().className() == "Gui::ColorButton":
                button = child
    button.setProperty("color", QtGui.QColor(255, 0, 0))
    QtCore.QMetaObject.invokeMethod(button, "changed")


def property_value(doc):
    del state["said"][:]
    del state["modals"][:]
    select_nest(doc)
    view = property_editor()
    if view is None:
        check("property editor: found", False, "no property editor showing Label")
        return
    model = view.model()
    name = find(model, QtCore.QModelIndex(), "Label")
    index = model.index(name.row(), 1, name.parent())
    view.setCurrentIndex(index)
    view.clicked.emit(index)
    pump(0.3)
    box = view.indexWidget(index)
    edit = box if isinstance(box, QtWidgets.QLineEdit) else \
        (box.findChild(QtWidgets.QLineEdit) if box else None)
    if edit is None:
        edit = QtWidgets.QApplication.focusWidget()
    edit.setFocus()
    edit.selectAll()
    QtTest.QTest.keyClicks(edit, "Renamed")
    QtTest.QTest.keyClick(edit, QtCore.Qt.Key_Return)
    pump(0.5)
    name = find(model, QtCore.QModelIndex(), "Label")
    shown = model.data(model.index(name.row(), 1, name.parent()), QtCore.Qt.DisplayRole)
    verdict("a Label typed into the property editor", doc, str(shown))


def tree_rename(doc):
    del state["said"][:]
    del state["modals"][:]
    select_nest(doc)
    tree = model_tree()
    item = item_of(tree, "Nest") if tree else None
    if item is None:
        check("tree rename: found", False, "no tree item Nest")
        return
    tree.setCurrentItem(item)
    tree.setFocus()
    pump(0.1)
    QtTest.QTest.keyClick(tree, QtCore.Qt.Key_F2)
    pump(0.3)
    edit = QtWidgets.QApplication.focusWidget()
    if not isinstance(edit, QtWidgets.QLineEdit):
        # No window holds the focus when the documents are made in this
        # process, and F2 goes nowhere: open the same editor F2 opens (the
        # rename commits through DocumentObjectItem::setData either way)
        tree.editItem(item, 0)
        pump(0.3)
        edit = tree.viewport().findChild(QtWidgets.QLineEdit) or \
            QtWidgets.QApplication.focusWidget()
    if not isinstance(edit, QtWidgets.QLineEdit):
        check("tree rename: the editor opened", False, type(edit).__name__)
        return
    edit.setFocus()
    edit.selectAll()
    QtTest.QTest.keyClicks(edit, "Renamed")
    QtTest.QTest.keyClick(edit, QtCore.Qt.Key_Return)
    pump(0.5)
    item = item_of(tree, "Nest")
    verdict("a rename by F2 in the tree", doc, item.text(0) if item else None)


def delete(doc):
    del state["said"][:]
    del state["modals"][:]
    select_nest(doc)
    FreeCADGui.runCommand("Std_Delete")
    pump(0.5)
    tree = model_tree()
    item = item_of(tree, "Nest") if tree else None
    verdict("Std_Delete", doc, item.text(0) if item else None)



def live():
    return FreeCAD.getDocument(LIVE)


def other():
    return FreeCAD.getDocument(OTHER)


class Probe:
    """A command that runs what it is given: a write through Command::_invoke."""

    def __init__(self, text, work):
        self.text = text
        self.work = work

    def GetResources(self):
        return {"MenuText": self.text}

    def IsActive(self):
        return True

    def Activated(self):
        self.work()


def set_flag():
    live().getObject("Props").Flag = True


def two_writes():
    other().getObject("Keep").Label = "Changed"
    live().getObject("Props").Flag = True


def set_expression():
    live().getObject("Props").setExpression("Length", "7")


def view_width():
    live().getObject("Nest").ViewObject.LineWidth = 3


def other_only():
    other().getObject("Keep").Label = "Fine"


PROBES = {
    "Test_EditSetFlag": ("Set Flag", set_flag),
    "Test_EditTwoWrites": ("Two writes", two_writes),
    "Test_EditSetExpression": ("Set an expression", set_expression),
    "Test_EditViewWidth": ("Set a view property", view_width),
    "Test_EditOtherOnly": ("Write the other document", other_only),
}


def run(name):
    del state["said"][:]
    del state["modals"][:]
    counts = (live().UndoCount, other().UndoCount)
    FreeCADGui.runCommand(name)
    pump(0.3)
    return counts


def refused_quietly(what):
    check("%s: refused by the edit guard" % what, bool(state["said"]), state["said"][:1])
    check("%s: no modal box opened" % what, not state["modals"], state["modals"])


def no_undo_step(what, counts):
    now = (live().UndoCount, other().UndoCount)
    check("%s: no undo step in either document" % what, now == counts,
          "%s -> %s" % (counts, now))


def by_command():
    props = live().getObject("Props")

    counts = run("Test_EditSetFlag")
    what = "a command setting a property of the loading document"
    refused_quietly(what)
    check("%s: the value is unchanged" % what, props.Flag is False, props.Flag)
    no_undo_step(what, counts)
    props.Flag = False

    counts = run("Test_EditTwoWrites")
    what = "a command writing the other document, then the loading one"
    keep = other().getObject("Keep")
    refused_quietly(what)
    check("%s: the loading document's value is unchanged" % what, props.Flag is False,
          props.Flag)
    check("%s: the first write, in the other document, is rolled back" % what,
          keep.Label == "Keep", keep.Label)
    no_undo_step(what, counts)
    keep.Label = "Keep"
    props.Flag = False

    counts = run("Test_EditSetExpression")
    what = "a command setting an expression in the loading document"
    refused_quietly(what)
    check("%s: no expression is set" % what, not props.ExpressionEngine,
          props.ExpressionEngine)
    no_undo_step(what, counts)
    if props.ExpressionEngine:
        props.setExpression("Length", None)

    nest = live().getObject("Nest")
    run("Test_EditViewWidth")
    what = "a command setting a view property of the loading document"
    check("%s: lands, as before (the guard lets view properties through)" % what,
          nest.ViewObject.LineWidth == 3 and not state["said"],
          "LineWidth %s, said %s" % (nest.ViewObject.LineWidth, state["said"][:1]))
    nest.ViewObject.LineWidth = 2

    counts = run("Test_EditOtherOnly")
    what = "a command writing only the other document"
    keep = other().getObject("Keep")
    check("%s: lands, with its undo step" % what,
          keep.Label == "Fine" and other().UndoCount == counts[1] + 1
          and not state["said"],
          "Label %s, undo %s -> %s" % (keep.Label, counts[1], other().UndoCount))
    keep.Label = "Keep"


def made_by(doc, command, what):
    """A command that adds an object to the loading document, and catches
    every Base::Exception itself to show it in a box (Std_LinkMake's
    "Create link failed", Std_Group's "Error")."""
    select_nest(doc)
    del state["said"][:]
    del state["modals"][:]
    names = sorted(o.Name for o in doc.Objects)
    counts = (live().UndoCount, other().UndoCount)
    FreeCADGui.runCommand(command)
    pump(0.5)
    refused_quietly(what)
    now = sorted(o.Name for o in doc.Objects)
    check("%s: no object is added" % what, now == names, set(now) - set(names))
    no_undo_step(what, counts)


def expression_typed(doc):
    """An expression typed into the property editor: '=' opens the binding."""
    props = doc.getObject("Props")
    view, index = editor_row(doc, "Length")
    what = "an expression typed into the property editor"
    if index is None:
        check("%s: found" % what, False, "no property editor row Length")
        return
    del state["said"][:]
    del state["modals"][:]
    view.setCurrentIndex(index)
    view.clicked.emit(index)
    pump(0.3)
    box = view.indexWidget(index)
    edit = QtWidgets.QApplication.focusWidget() or box
    QtTest.QTest.keyClicks(edit, "=")
    pump(0.3)
    edit = QtWidgets.QApplication.focusWidget()
    QtTest.QTest.keyClicks(edit, "7")
    QtTest.QTest.keyClick(edit, QtCore.Qt.Key_Return)
    pump(0.3)
    edit = QtWidgets.QApplication.focusWidget()
    if edit is not None and edit is not view:
        QtTest.QTest.keyClick(edit, QtCore.Qt.Key_Return)
        pump(0.5)
    refused_quietly(what)
    check("%s: no expression is set" % what, not props.ExpressionEngine,
          props.ExpressionEngine)
    if props.ExpressionEngine:
        props.setExpression("Length", None)
        pump(0.3)


def tree_gestures(doc):
    """A double click and a drop in the tree are refused whole while a
    document is held loading (TreeWidget, refuseWhileImporting), before
    the guard is asked: nothing is written and nothing goes into edit."""
    tree = model_tree()
    nest = item_of(tree, "Nest") if tree else None
    props = item_of(tree, "Props") if tree else None
    if nest is None or props is None:
        check("tree gestures: found", False, "no tree items Nest, Props")
        return
    gui = FreeCADGui.getDocument(doc.Name)
    for what, act in (
            ("a double click on Nest in the tree",
             lambda: QtTest.QTest.mouseDClick(tree.viewport(), QtCore.Qt.LeftButton,
                                              QtCore.Qt.NoModifier,
                                              tree.visualItemRect(nest).center())),
            ("a drop of Nest on Props in the tree", lambda: drop(tree, nest, props))):
        del state["tree"][:]
        del state["said"][:]
        del state["modals"][:]
        counts = (live().UndoCount, other().UndoCount)
        names = sorted(o.Name for o in doc.Objects)
        act()
        pump(0.5)
        check("%s: refused by the tree, said in the report" % what, bool(state["tree"]),
              state["tree"][:1])
        check("%s: no modal box opened" % what, not state["modals"], state["modals"])
        check("%s: nothing goes into edit" % what, gui.getInEdit() is None, gui.getInEdit())
        check("%s: no object added or taken" % what,
              sorted(o.Name for o in doc.Objects) == names)
        no_undo_step(what, counts)
        if gui.getInEdit() is not None:
            gui.resetEdit()
            pump(0.3)


def drop(tree, source, target):
    """The tree's own drag data of source, dropped on target."""
    data = tree.mimeData([source]) if hasattr(tree, "mimeData") else QtCore.QMimeData()
    if data is None:
        data = QtCore.QMimeData()
    at = QtCore.QPointF(tree.visualItemRect(target).center())
    for kind in (QtCore.QEvent.DragEnter, QtCore.QEvent.DragMove):
        cls = QtGui.QDragEnterEvent if kind == QtCore.QEvent.DragEnter else QtGui.QDragMoveEvent
        QtWidgets.QApplication.sendEvent(tree.viewport(), cls(
            at.toPoint(), QtCore.Qt.MoveAction, data, QtCore.Qt.LeftButton,
            QtCore.Qt.NoModifier))
    QtWidgets.QApplication.sendEvent(tree.viewport(), QtGui.QDropEvent(
        at, QtCore.Qt.MoveAction, data, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier))


def placement(doc):
    """The placement dialog: OK writes through a command of its own (no
    Command::_invoke around it) and was refused nowhere. Refused now, said,
    no box, and the dialog stays open."""
    what = "the placement dialog's OK"
    select_nest(doc)
    nest = doc.getObject("Nest")
    old = nest.Placement.Base.x
    FreeCADGui.runCommand("Std_Placement")
    pump(0.8)
    widget = None
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        if w.metaObject().className() == "Gui::Dialog::Placement" and w.isVisible():
            widget = w
    if widget is None:
        check("%s: the dialog opened" % what, False)
        return
    spin = widget.findChild(QtWidgets.QAbstractSpinBox, "xPos")
    if spin is None:
        check("%s: the x box found" % what, False)
        FreeCADGui.Control.closeDialog()
        return
    del state["said"][:]
    del state["modals"][:]
    counts = (live().UndoCount, other().UndoCount)
    spin.setProperty("rawValue", 5.0)
    pump(0.3)
    dialog = FreeCADGui.Control.activeDialog()
    QtCore.QMetaObject.invokeMethod(widget, "accept")
    pump(0.8)
    refused_quietly(what)
    check("%s: Nest keeps its placement" % what, abs(nest.Placement.Base.x - old) < 1e-9,
          "%s -> %s" % (old, nest.Placement.Base.x))
    no_undo_step(what, counts)
    check("%s: the dialog stays open" % what, dialog and widget.isVisible())
    FreeCADGui.Control.closeDialog()
    pump(0.5)
    check("%s: closed, Nest still where it was" % what,
          abs(nest.Placement.Base.x - old) < 1e-9, nest.Placement.Base.x)
    if abs(nest.Placement.Base.x - old) > 1e-9:
        # a case that wrote must not decide the next one's outcome
        placement_now = nest.Placement
        placement_now.Base.x = old
        nest.Placement = placement_now
        pump(0.3)


def context_pick(view, index, text):
    state["pick"] = text
    rect = view.visualRect(index)
    view.setCurrentIndex(index)
    QtWidgets.QApplication.sendEvent(view.viewport(), QtGui.QContextMenuEvent(
        QtGui.QContextMenuEvent.Mouse, rect.center(), view.viewport().mapToGlobal(rect.center())))
    pump(0.5)
    state["pick"] = None


def context_menu(doc):
    """The property editor's context menu: removing a property and the
    status flags write without a property's value changing, so the guard
    was never asked. Refused now, said, no box."""
    props = doc.getObject("Props")
    view, index = editor_row(doc, "Flag")
    if index is None:
        check("the property editor's context menu: found", False)
        return
    name_index = index.sibling(index.row(), 0)
    context_pick(view, name_index, "Show all")
    pump(0.3)
    for entry, what, holds in (
            ("Remove property", "the context menu's Remove property",
             lambda: "Flag" in props.PropertiesList),
            ("Hidden", "the context menu's Hidden flag",
             lambda: "Hidden" not in props.getPropertyStatus("Flag"))):
        view, index = editor_row(doc, "Flag")
        if index is None:
            check("%s: the row found" % what, False)
            continue
        del state["said"][:]
        del state["modals"][:]
        counts = (live().UndoCount, other().UndoCount)
        context_pick(view, index.sibling(index.row(), 0), entry)
        refused_quietly(what)
        check("%s: Props.Flag as it was" % what, holds(),
              (props.PropertiesList if "Flag" not in props.PropertiesList
               else props.getPropertyStatus("Flag")))
        no_undo_step(what, counts)
        # a case that wrote must not decide the next one's outcome
        if "Flag" not in props.PropertiesList:
            props.addProperty("App::PropertyBool", "Flag")
            props.Flag = False
        if "Hidden" in props.getPropertyStatus("Flag"):
            props.setPropertyStatus("Flag", "-Hidden")
        pump(0.3)
    view, index = editor_row(doc, "Flag")
    if index is not None:
        context_pick(view, index.sibling(index.row(), 0), "Show all")


def link_convert(doc, command, sub, what):
    """Std_LinkReplace / Std_LinkUnlink on an object inside Holder: the
    command's own catch took the guard's abort for a cancelled recompute and
    showed a "Recompute cancelled" box (register 364)."""
    holder = doc.getObject("Holder")
    del state["said"][:]
    del state["modals"][:]
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Holder", sub)
    pump(0.3)
    group = [o.Name for o in holder.Group]
    names = sorted(o.Name for o in doc.Objects)
    counts = (live().UndoCount, other().UndoCount)
    FreeCADGui.runCommand(command)
    pump(0.5)
    refused_quietly(what)
    check("%s: Holder holds what it held" % what, [o.Name for o in holder.Group] == group,
          [o.Name for o in holder.Group])
    check("%s: no object added or taken" % what, sorted(o.Name for o in doc.Objects) == names)
    no_undo_step(what, counts)


class Stopper:
    """A script feature that presses Esc while it is recomputed, as a user
    does during a long recompute: the progress bar asks whether to abort,
    the watchdog says Yes, and the recompute stops at the next object."""

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        # armed only for the recompute the case starts: a recompute of the
        # new document while it is set up must not get the Esc
        if not state.get("arm_stop"):
            return
        state["arm_stop"] = False
        mw = FreeCADGui.getMainWindow()
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            QtWidgets.QApplication.sendEvent(
                mw, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))


def cancelled_recompute():
    """Once nothing is loading: a replacement whose recompute is cancelled
    keeps its "Recompute cancelled" box (docs/HandsOnQueue.md entry 107)."""
    what = "a replacement whose recompute is cancelled"
    doc = FreeCAD.newDocument("EditCancel")
    holder = doc.addObject("App::DocumentObjectGroup", "Holder")
    inner = doc.addObject("Part::Feature", "Inner")
    inner.Shape = Part.makeBox(1, 1, 1)
    holder.addObject(inner)
    Stopper(doc.addObject("App::FeaturePython", "Stop"))
    # an object recomputed after Stop, where the cancel is acted on
    after = doc.addObject("App::FeaturePython", "After")
    after.addProperty("App::PropertyLink", "Source").Source = doc.getObject("Stop")
    # settle the new document, Stop unarmed, then arm it for the one
    # recompute the replacement starts
    state["arm_stop"] = False
    doc.recompute()
    pump(0.3)
    state["arm_stop"] = True
    doc.getObject("Stop").touch()
    FreeCAD.setActiveDocument(doc.Name)
    FreeCADGui.ActiveDocument = FreeCADGui.getDocument(doc.Name)
    del state["said"][:]
    del state["modals"][:]
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Holder", "Inner.")
    # Std_LinkReplace reads the tree's own selection: wait until the tree
    # has followed the selection
    tree = model_tree()
    end = time.monotonic() + 3.0
    while time.monotonic() < end:
        pump(0.1)
        if tree and any(i.text(0) == "Inner" for i in tree.selectedItems()):
            break
    check("%s: the tree holds the selection" % what,
          tree is not None and any(i.text(0) == "Inner" for i in tree.selectedItems()),
          [i.text(0) for i in tree.selectedItems()] if tree else None)
    check("%s: Std_LinkReplace is active" % what, FreeCADGui.isCommandActive("Std_LinkReplace"))
    note("INFO %s: active %s, gui active %s, selection %s, command active %s" % (
        what, FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None,
        FreeCADGui.ActiveDocument.Document.Name if FreeCADGui.ActiveDocument else None,
        [(x.DocumentName, x.ObjectName, x.SubElementNames)
         for x in FreeCADGui.Selection.getSelectionEx("*", 0)],
        FreeCADGui.isCommandActive("Std_LinkReplace")))
    FreeCADGui.runCommand("Std_LinkReplace")
    pump(0.8)
    check("%s: the box says the recompute was cancelled" % what,
          any("Recompute cancelled" in m for m in state["modals"]), state["modals"])
    check("%s: it was Esc's question that was answered" % what,
          any("really want to abort" in m for m in state["modals"]), state["modals"])
    check("%s: the replacement is kept" % what,
          any(o.TypeId == "App::Link" for o in holder.Group),
          [o.TypeId for o in holder.Group])
    check("%s: not taken for the edit guard" % what, not state["said"], state["said"][:1])
    state["arm_stop"] = False
    del state["modals"][:]
    FreeCAD.closeDocument(doc.Name)
    pump(0.3)


def after_load(doc):
    props = doc.getObject("Props")
    props.setExpression("Length", "9")
    doc.recompute()
    check("once the load ends: an expression set is evaluated by the recompute",
          abs(props.Length.Value - 9) < 1e-9, props.Length)
    props.setExpression("Length", None)
    del state["said"][:]
    view, index = editor_row(doc, "Flag")
    if index is None:
        check("once the load ends: found the bool's box", False)
        return
    view.setCurrentIndex(index)
    view.clicked.emit(index)
    pump(0.3)
    box = view.indexWidget(index)
    if box is None:
        check("once the load ends: the bool's box opened", False)
        return
    pick_other(box)
    pump(0.5)
    check("once the load ends: the bool's box writes again", props.Flag is True
          and not state["said"], "Flag %s, said %s" % (props.Flag, state["said"][:1]))


def main():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.Console.AttachObserver(observe)
        for name, (text, work) in PROBES.items():
            FreeCADGui.addCommand(name, Probe(text, work))
        # first, in a document of its own, before any case leaves a dialog,
        # a selection or a touched object behind
        state["watch"] = QtCore.QTimer()
        state["watch"].timeout.connect(watchdog)
        state["watch"].start(200)
        cancelled_recompute()
        doc = FreeCAD.newDocument(OTHER)
        doc.UndoMode = 1
        doc.addObject("App::FeaturePython", "Keep")
        doc.recompute()
        doc = FreeCAD.newDocument(LIVE)
        doc.UndoMode = 1
        nest = doc.addObject("Part::Feature", "Nest")
        nest.Shape = Part.makeBox(1, 2, 3)
        props = doc.addObject("App::FeaturePython", "Props")
        props.addProperty("App::PropertyBool", "Flag")
        props.Flag = False
        props.addProperty("App::PropertyEnumeration", "Choice")
        props.Choice = ["First", "Second"]
        props.Choice = "First"
        props.addProperty("App::PropertyColor", "Tint")
        props.Tint = (0.0, 0.0, 1.0)
        props.addProperty("App::PropertyLength", "Length")
        props.Length = 1
        doc.recompute()
        nest.ViewObject.LineWidth = 2
        # for Std_LinkReplace and Std_LinkUnlink: an object and a link in a
        # group
        holder = doc.addObject("App::DocumentObjectGroup", "Holder")
        inner = doc.addObject("Part::Feature", "Inner")
        inner.Shape = Part.makeBox(1, 1, 1)
        holder.addObject(inner)
        lnk = doc.addObject("App::Link", "Lnk")
        lnk.LinkedObject = inner
        holder.addObject(lnk)
        doc.recompute()
        FreeCADGui.getMainWindow().activateWindow()
        FreeCAD.setActiveDocument(LIVE)
        FreeCADGui.ActiveDocument = FreeCADGui.getDocument(LIVE)
        pump(0.5)
        doc.clearUndos()
        other().clearUndos()

        FreeCADGui.setLiveImport(doc, True)
        check("the document is held loading", bool(doc.LiveImport))
        by_command()
        property_value(doc)
        by_mouse(doc, "Flag", "a bool's box in the property editor", pick_other)
        by_mouse(doc, "Choice", "an enum's combo in the property editor", pick_other)
        by_mouse(doc, "Tint", "a colour button in the property editor", pick_red)
        expression_typed(doc)
        tree_rename(doc)
        delete(doc)
        made_by(doc, "Std_LinkMake", "Std_LinkMake on Nest")
        made_by(doc, "Std_Group", "Std_Group")
        tree_gestures(doc)
        placement(doc)
        context_menu(doc)
        link_convert(doc, "Std_LinkReplace", "Inner.", "Std_LinkReplace on Holder.Inner")
        link_convert(doc, "Std_LinkUnlink", "Lnk.", "Std_LinkUnlink on Holder.Lnk")
        check("the document was still held loading after the last of them",
              bool(doc.LiveImport))
        FreeCADGui.setLiveImport(doc, False)
        pump(0.3)
        after_load(doc)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    if state["watch"] is not None:
        state["watch"].stop()
    try:
        if FreeCAD.listDocuments().get(LIVE):
            FreeCADGui.setLiveImport(FreeCAD.getDocument(LIVE), False)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
