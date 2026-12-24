# SPDX-License-Identifier: LGPL-2.1-or-later

# ***************************************************************************
# *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
# *                                                                         *
# *   This file is part of FreeCAD.                                         *
# *                                                                         *
# *   FreeCAD is free software: you can redistribute it and/or modify it    *
# *   under the terms of the GNU Lesser General Public License as           *
# *   published by the Free Software Foundation, either version 2.1 of the  *
# *   License, or (at your option) any later version.                       *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful, but        *
# *   WITHOUT ANY WARRANTY; without even the implied warranty of            *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU     *
# *   Lesser General Public License for more details.                       *
# *                                                                         *
# *   You should have received a copy of the GNU Lesser General Public      *
# *   License along with FreeCAD. If not, see                               *
# *   <https://www.gnu.org/licenses/>.                                      *
# *                                                                         *
# ***************************************************************************

"""The task panel that edits a container's Elements group.

Elements are declared on geometry picked in the 3D view. Tree and 3D view
selection are synchronised, so dragging a pick onto an element in the tree
means scrolling the tree back and forth; this panel lists the elements
instead, and Add, Replace and Remove take the 3D selection as it is
(docs/AssemblyObjectModel.md sec 4.3).

A pick is turned into what an element stores: a direct child of the
container and the rest of the path into it. A pick of another container's
element (its Elements group in the path) is stored as "$$Elements.$Label.",
which survives renaming the group.
"""

import html
import re

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets

translate = App.Qt.translate

# The colour of a reference found again when the panel opened, as the
# PartDesign panels show theirs (PartDesignGui refoundColor())
REFOUND = QtGui.QColor(0xB0, 0x70, 0x00)

# An element's kind, for "one of the faces"
KINDS = {"Face": "faces", "Edge": "edges", "Vertex": "vertices"}
# and for "not the same face"
KIND = {"Face": "face", "Edge": "edge", "Vertex": "vertex"}

# At the end of an element's FoundOnEdit: what was found is only related to
# what the target was (Part::Element::relatedMark())
RELATED = "~"


def quoted(label):
    """A user's label as a message shows it: quoted, without the spaces
    around it or a trailing ' -'"""
    label = label.strip()
    if label.endswith(" -"):
        label = label[:-2].strip()
    return '"%s"' % label


def referenceText(obj, sub):
    """What a link refers to as the user sees it: 'Face6 of "Body"' -- the
    element without the missing marker, of the object that has it"""
    prefix, _, element = (sub or "").rpartition(".")
    element = element.replace("?", "")
    owner = obj
    if prefix:
        path = obj.getSubObjectList(prefix + ".")
        owner = path[-1] if path else obj
    if not element:
        return quoted(owner.Label)
    return "%s of %s" % (element, quoted(owner.Label))


def guessNote(element):
    """What the guess is, in plain words: a guess is taken only where the
    naming history answers several elements (the user, 2026-12-13)"""
    target = element.Target
    sub = target[1][0] if target[1] else ""
    old = element.FoundOnEdit.rpartition(".")[2]
    kind = re.match(r"[A-Za-z]*", sub.rpartition(".")[2]).group(0)
    if old.endswith(RELATED):
        # not what the old one became: another element that came of the same
        # one as it did (Part::Element::relatedMark())
        return translate(
            "PartElements",
            "Guessed when this edit opened: %s is related to the old %s, which is gone, and "
            "is not the same %s: both came of one. Check it carefully: OK keeps it, Cancel "
            "leaves it missing.",
        ) % (referenceText(target[0], sub), old[: -len(RELATED)], KIND.get(kind, "element"))
    return translate(
        "PartElements",
        "Guessed when this edit opened: %s, one of the %s the old %s became. Check it "
        "carefully: OK keeps it, Cancel leaves it missing.",
    ) % (referenceText(target[0], sub), KINDS.get(kind, "elements"), old)


def missingNote(element, several=0):
    """One line for an element whose reference is missing and nothing was
    guessed, or None. With several: so many elements are related to what the
    target was, none of them it for certain, and none was taken"""
    for prop in ("Target", "Vertex"):
        link = getattr(element, prop, None)
        if link is None or link[0] is None or not link[1] or "?" not in link[1][0]:
            continue
        if several and prop == "Target":
            return translate(
                "PartElements",
                "%s: %s %s is missing, and %d elements are related to it, none of them it "
                "for certain: none is taken. Pick it again with Replace, or Cancel to leave "
                "it as it was.",
            ) % (quoted(element.Label), prop, referenceText(link[0], link[1][0]), several)
        return translate(
            "PartElements",
            "%s: %s %s is missing. Pick it again with Replace, or Cancel to leave it as it was.",
        ) % (quoted(element.Label), prop, referenceText(link[0], link[1][0]))
    return None


def getContainer(obj):
    """The container whose elements obj is, or obj itself when it declares
    elements; None when it is neither"""
    if obj is None:
        return None
    if obj.isDerivedFrom("Part::Element"):
        for parent in obj.InList:
            container = getContainer(parent)
            if container is not None and container.Elements is not None:
                if obj in container.Elements.Group:
                    return container
        return None
    if obj.isDerivedFrom("App::AuxGroup"):
        for parent in obj.InList:
            if getattr(parent, "Elements", None) == obj:
                return parent
        return None
    if hasattr(obj, "Elements") and (
        obj.isDerivedFrom("App::Part") or obj.isDerivedFrom("PartDesign::Body")
    ):
        return obj
    return None


def elementsOf(container):
    group = getattr(container, "Elements", None)
    return list(group.Group) if group is not None else []


def _elementsGroupOf(obj):
    """The Elements group an object (or what it links to) holds, or None"""
    linked = obj.getLinkedObject(True)
    return getattr(linked, "Elements", None)


def relativePick(container, root, sub):
    """(target, subname) for a pick of root.sub, as an element of container
    stores it, or None when the pick is not inside the container.

    The target is the last object of the path that is a direct child of the
    container: a body owns its features flat, so a face picked through a
    solid body is declared on its feature, as sec 5.3 has it. The element is
    stored by its plain name: a selection's mapped name is the shape's it was
    picked on (a body's, say), not the target's, and the link property makes
    its own mapped name from the plain one.
    """
    path, _mapped, element = Part.splitSubname(sub)
    objs = root.getSubObjectList(path) if path else [root]
    tokens = path.split(".")[:-1] if path else []
    # objs[k] is the object tokens[k - 1] names; objs[0] is root
    start = None
    for i, obj in enumerate(objs):
        if obj == container or obj.getLinkedObject(True) == container:
            start = i
    if start is None:
        return None
    children = set(o.Name for o in getattr(container, "Group", []))
    target = None
    for i in range(start + 1, len(objs)):
        if objs[i].Name in children and objs[i].Document == container.Document:
            target = i
    if target is None:
        tip = getattr(container, "Tip", None)
        if tip is None or not element:
            return None
        # A body's own shape is its tip's
        return tip, ".".join(tokens[start:] + [element])
    # An element of the target's Elements group is taken whole, by property
    # and label, whatever of its copy was picked
    group = _elementsGroupOf(objs[target])
    if group is not None and target + 2 < len(objs) and objs[target + 1] == group:
        return objs[target], "$$Elements.$%s." % objs[target + 2].Label
    if not element:
        return None  # a whole object, not geometry
    return objs[target], ".".join(tokens[target:] + [element])


class ElementsTaskPanel:
    """Lists the elements of a container; Add, Replace and Remove take the
    current 3D selection"""

    def __init__(self, container, transaction=True):
        self.container = container
        self.doc = container.Document
        self.transaction = transaction
        self.own = None
        if transaction:
            self.doc.openTransaction(translate("PartElements", "Edit elements"))
            self.own = App.getActiveTransaction(self.doc)
        self.form = self.makeForm()
        # Element name -> what its target was, for the ones found again
        self.refound = {}
        # Element name -> how many elements are related to what its target
        # was, where none was taken for being several
        self.several = {}
        if transaction:
            self.findAgain()
        self.refresh()
        Gui.Selection.addObserver(self)
        self.observing = True
        # OK and Cancel let the selection go (close), but a dialog can also
        # go without either: Gui.Control.closeDialog(), which edit() itself
        # calls when the command runs again with a panel open. The observer
        # then stayed on a deleted form, and every selection change raised
        # "already deleted" from updateButtons. It goes with the form now,
        # however the form goes.
        self.form.destroyed.connect(self.letGo)
        self.updateButtons()

    # ------------------------------------------------------------ the form

    def makeForm(self):
        form = QtWidgets.QWidget()
        form.setWindowTitle(translate("PartElements", "Elements of %s") % self.container.Label)
        layout = QtWidgets.QVBoxLayout(form)

        hint = QtWidgets.QLabel(
            translate(
                "PartElements",
                "Select geometry in the 3D view, then add it as new elements,\n"
                "or replace the geometry of the element selected below.",
            )
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.list = QtWidgets.QTreeWidget()
        self.list.setColumnCount(2)
        self.list.setHeaderLabels(
            [translate("PartElements", "Element"), translate("PartElements", "Geometry")]
        )
        self.list.setRootIsDecorated(False)
        self.list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.list.setEditTriggers(
            QtWidgets.QAbstractItemView.DoubleClicked | QtWidgets.QAbstractItemView.EditKeyPressed
        )
        self.list.itemChanged.connect(self.onItemChanged)
        self.list.itemSelectionChanged.connect(self.onListSelection)
        layout.addWidget(self.list)

        buttons = QtWidgets.QHBoxLayout()
        self.addButton = QtWidgets.QPushButton(translate("PartElements", "Add"))
        self.addButton.setToolTip(
            translate("PartElements", "Declare an element on each selected geometry")
        )
        self.replaceButton = QtWidgets.QPushButton(translate("PartElements", "Replace"))
        self.replaceButton.setToolTip(
            translate(
                "PartElements",
                "Give the element selected in the list the selected geometry instead",
            )
        )
        self.removeButton = QtWidgets.QPushButton(translate("PartElements", "Remove"))
        self.removeButton.setToolTip(
            translate("PartElements", "Delete the elements selected in the list")
        )
        self.addButton.clicked.connect(self.add)
        self.replaceButton.clicked.connect(self.replace)
        self.removeButton.clicked.connect(self.remove)
        for button in (self.addButton, self.replaceButton, self.removeButton):
            buttons.addWidget(button)
        layout.addLayout(buttons)

        # What is guessed or missing, once: the panel does not repeat the
        # recompute error, which the tree and the status line keep (the user,
        # 2026-12-13)
        self.notice = QtWidgets.QLabel()
        self.notice.setWordWrap(True)
        self.notice.setTextFormat(QtCore.Qt.RichText)
        self.notice.hide()
        layout.addWidget(self.notice)

        self.status = QtWidgets.QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        return form

    def findAgain(self):
        """An element whose target names nothing now is offered the naming
        history's answer, in this panel's step: a recompute never guesses
        (the user, 2026-12-13), the edit does, and shows it. The element
        stays in error saying so (Part::Element FoundOnEdit) until OK; Cancel
        aborts the step, and the target is missing again."""
        for element in elementsOf(self.container):
            if element.Detach or not self._broken(element):
                continue
            target = element.Target
            if target is None or target[0] is None or not target[1]:
                continue
            # What the old element became, the first of it; where it became
            # nothing, the one element that is only related to it, marked as
            # that; of several such none (register 1048)
            found, related, several = Part.findElementAgain(element, True)
            if not found:
                if several:
                    self.several[element.Name] = several
                continue
            was = target[1][0].replace("?", "")
            element.Target = (target[0], [found])
            element.FoundOnEdit = was + (RELATED if related else "")
            self.refound[element.Name] = was
            App.Console.PrintWarning("%s: %s\n" % (quoted(element.Label), guessNote(element)))
        if self.refound:
            self.doc.recompute()

    @staticmethod
    def _broken(element):
        return "Invalid" in element.State or "Error" in element.State

    def describe(self, element):
        target = element.Target
        if target is None or target[0] is None:
            return translate("PartElements", "(none)")
        subs = target[1]
        text = target[0].Label
        if subs and subs[0]:
            text += "." + subs[0]
        if element.Detach:
            text += " " + translate("PartElements", "(detached)")
        elif "Invalid" in element.State or "Error" in element.State:
            text += " " + translate("PartElements", "(broken)")
        return text

    def refresh(self):
        selected = set(e.Name for e in self.selectedElements())
        self.list.blockSignals(True)
        self.list.clear()
        for element in elementsOf(self.container):
            item = QtWidgets.QTreeWidgetItem([element.Label, self.describe(element)])
            item.setData(0, QtCore.Qt.UserRole, element.Name)
            item.setFlags(item.flags() | QtCore.Qt.ItemIsEditable)
            was = self.refound.get(element.Name)
            if was is not None and element.FoundOnEdit:
                item.setForeground(1, QtGui.QBrush(REFOUND))
                item.setToolTip(1, guessNote(element))
            self.list.addTopLevelItem(item)
            if element.Name in selected:
                item.setSelected(True)
        self.list.resizeColumnToContents(0)
        self.list.blockSignals(False)
        self.showNotice()
        self.updateButtons()

    def showNotice(self):
        """A header and the guess notes, or the missing ones: "Reference
        guessed" ("References guessed"), or "Reference missing", each with
        one line per element"""
        elements = elementsOf(self.container)
        guessed = [e for e in elements if e.Name in self.refound and e.FoundOnEdit]
        missing = [
            note
            for e in elements
            if e not in guessed and not e.Detach and self._broken(e)
            for note in [missingNote(e, self.several.get(e.Name, 0))]
            if note
        ]
        parts = []
        if guessed:
            header = (
                translate("PartElements", "Reference guessed")
                if len(guessed) == 1
                else translate("PartElements", "References guessed")
            )
            lines = [
                guessNote(e) if len(guessed) == 1 else "%s: %s" % (quoted(e.Label), guessNote(e))
                for e in guessed
            ]
            parts.append((header, lines))
        if missing:
            header = (
                translate("PartElements", "Reference missing")
                if len(missing) == 1
                else translate("PartElements", "References missing")
            )
            parts.append((header, missing))
        self.notice.setText(
            "<br>".join(
                "<b>%s</b><br>%s" % (html.escape(h), "<br>".join(html.escape(l) for l in lines))
                for h, lines in parts
            )
        )
        self.notice.setVisible(bool(parts))

    def selectedElements(self):
        res = []
        for item in self.list.selectedItems():
            element = self.doc.getObject(item.data(0, QtCore.Qt.UserRole))
            if element is not None:
                res.append(element)
        return res

    def updateButtons(self):
        picks = len(self.picks())
        rows = len(self.list.selectedItems())
        self.addButton.setEnabled(picks > 0)
        self.replaceButton.setEnabled(picks == 1 and rows == 1)
        self.removeButton.setEnabled(rows > 0)

    def say(self, text):
        self.status.setText(text)

    # ------------------------------------------------------------ picks

    def picks(self):
        """The 3D selection as (target, subname) pairs of this container"""
        res = []
        for sel in Gui.Selection.getSelectionEx("", 0):
            for sub in sel.SubElementNames:
                if not sub:
                    continue
                pick = relativePick(self.container, sel.Object, sub)
                if pick is not None and not self.isOwnElement(pick[0]):
                    res.append(pick)
        return res

    def isOwnElement(self, target):
        group = getattr(self.container, "Elements", None)
        return group is not None and (target == group or target in group.Group)

    # ------------------------------------------------------------ actions

    def add(self):
        picks = self.picks()
        made = []
        for target, sub in picks:
            made.append(Part.makeElement(self.container, target, sub))
        self.doc.recompute()
        Gui.Selection.clearSelection()
        self.refresh()
        self.say(translate("PartElements", "%d element(s) added") % len(made))
        return made

    def replace(self):
        elements = self.selectedElements()
        picks = self.picks()
        if len(elements) != 1 or len(picks) != 1:
            return
        element = elements[0]
        target, sub = picks[0]
        element.Target = (target, [sub])  # clears FoundOnEdit
        self.refound.pop(element.Name, None)
        self.several.pop(element.Name, None)
        element.Detach = False
        self.doc.recompute()
        Gui.Selection.clearSelection()
        self.refresh()
        self.say(translate("PartElements", "%s replaced") % element.Label)

    def remove(self):
        names = [e.Name for e in self.selectedElements()]
        for name in names:
            if self.doc.getObject(name) is not None:
                self.doc.removeObject(name)
        self.doc.recompute()
        self.refresh()
        self.say(translate("PartElements", "%d element(s) removed") % len(names))

    def onItemChanged(self, item, column):
        if column != 0:
            return
        element = self.doc.getObject(item.data(0, QtCore.Qt.UserRole))
        if element is None:
            return
        label = item.text(0).strip()
        if label and label != element.Label:
            element.Label = label
        # The label may have been made unique among the siblings. The form is
        # the timer's context: a panel closed before it fires is not refreshed
        QtCore.QTimer.singleShot(0, self.form, self.refresh)

    def onListSelection(self):
        elements = self.selectedElements()
        # Shown on top while preselected, also when auto visibility hides it
        if len(elements) == 1 and self.container.Elements is not None:
            Gui.Selection.setPreselection(
                self.container, self.container.Elements.Name + "." + elements[0].Name + "."
            )
        self.updateButtons()

    # ------------------------------------------------------------ observer

    def addSelection(self, doc, obj, sub, pnt):
        self.updateButtons()

    def removeSelection(self, doc, obj, sub):
        self.updateButtons()

    def setSelection(self, doc):
        self.updateButtons()

    def clearSelection(self, doc):
        self.updateButtons()

    # ------------------------------------------------------------ task

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def letGo(self, *_):
        """Stop observing the selection; once, whichever way the panel goes"""
        if self.observing:
            self.observing = False
            Gui.Selection.removeObserver(self)

    def close(self):
        self.letGo()
        Gui.Selection.clearPreselection()

    def accept(self):
        self.own = None
        self.close()
        # What was found again is the user's now: the error goes with the
        # recompute below, in this step
        for name in self.refound:
            element = self.doc.getObject(name)
            if element is not None and element.FoundOnEdit:
                element.FoundOnEdit = ""
        if self.transaction:
            self.doc.commitTransaction()
        self.doc.recompute()
        Gui.Control.closeDialog()
        return True

    def reject(self):
        self.own = None
        self.close()
        if self.transaction:
            self.doc.abortTransaction()
        self.showMissingAgain()
        Gui.Control.closeDialog()
        return True


    def closed(self):
        """The dialog is gone without OK or Cancel -- Gui.Control.closeDialog(),
        a dialog replacing it: what Cancel would have aborted is aborted, if
        it is still the current step (docs/TaskPanelPerView.md sec 13.2)"""
        own, self.own = self.own, None
        self.letGo()
        if own is None:
            return
        try:
            current = App.getActiveTransaction(self.doc)
        except Exception:  # pylint: disable=broad-except
            return  # the document went with the dialog
        if current == own:
            self.doc.abortTransaction()
            self.showMissingAgain()

    def showMissingAgain(self):
        """After the step is aborted, an element found again is missing again:
        recomputed, it says so"""
        if self.refound:
            self.refound = {}
            self.doc.recompute()


def edit(container):
    """Open the panel for a container, an Elements group or an element"""
    owner = getContainer(container)
    if owner is None:
        raise ValueError("%s declares no elements" % container.Label)
    if Gui.Control.activeDialog():
        Gui.Control.closeDialog()
    panel = ElementsTaskPanel(owner)
    Gui.Control.showDialog(panel)
    return panel
