# SPDX-License-Identifier: LGPL-2.1-or-later

# ***************************************************************************
# *                                                                         *
# *   Copyright (c) 2022 Yorik van Havre <yorik@uncreated.net>              *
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
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU      *
# *   Lesser General Public License for more details.                       *
# *                                                                         *
# *   You should have received a copy of the GNU Lesser General Public      *
# *   License along with FreeCAD. If not, see                               *
# *   <https://www.gnu.org/licenses/>.                                      *
# *                                                                         *
# ***************************************************************************

"""Document observer to act on documents containing NativeIFC objects"""

import os

import FreeCAD
from importers import importIFCHelper
from . import has_ifcopenshell

params = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/NativeIFC")
translate = FreeCAD.Qt.translate


def add_observer():
    """Adds this observer to the running FreeCAD instance"""

    if not has_ifcopenshell(report=True):
        return

    FreeCAD.BIMobserver = ifc_observer()
    FreeCAD.addDocumentObserver(FreeCAD.BIMobserver)


def remove_observer():
    """Removes this observer if present"""

    if hasattr(FreeCAD, "BIMobserver"):
        FreeCAD.removeDocumentObserver(FreeCAD.BIMobserver)
        del FreeCAD.BIMobserver


# The IFC file paths chosen, or agreed to, since a document is open: {its name: paths}
# (register 1351)
_agreed = {}


def _document(project):
    """The document of a project, an object or a document that is one"""

    return project.Document if isinstance(project, FreeCAD.DocumentObject) else project


def agree_to_path(project):
    """The IFC file path of this project is the choice of the user, or of a script"""

    if project.IfcFilePath:
        _agreed.setdefault(_document(project).Name, set()).add(project.IfcFilePath)


# The undo steps of a document as it had gone back to a version of its history: {its name: names}
_versions_restored = {}


def _is_version_step(names):
    return bool(names) and names[0].startswith("Restore version ")


def _is_version_restored(document):
    """True while the document goes back to a version of its history. That is a step like
    any other to the document, which only its name tells"""

    names = document.UndoNames
    return _is_version_step(names) and names != _versions_restored.get(document.Name)


def _agree_to_change(project, prop):
    """What a change of a property says: a path set by hand or by a script is agreed to, one
    that an expression, an undo, a redo or a version of the history gives is not"""

    document = _document(project)
    if prop != "IfcFilePath" or document.Restoring or document.Recomputing or document.Transacting:
        return
    if _is_version_restored(document):
        return
    expressions = [path.lstrip(".") for path, _ in getattr(project, "ExpressionEngine", ())]
    if prop not in expressions:
        agree_to_path(project)


def is_path_unknown(project):
    """True for an IFC file that is not beside the document, or in a folder below it, and
    whose path was not chosen since the document is open"""

    from . import ifc_tools  # lazy loading

    path = ifc_tools.get_linked_path(project)
    document = _document(project)
    if not path or project.IfcFilePath in _agreed.get(document.Name, ()):
        return False
    if not document.FileName:
        return True
    # links resolved
    path = os.path.normcase(os.path.realpath(path))
    folder = os.path.normcase(os.path.dirname(os.path.realpath(document.FileName)))
    try:
        return os.path.commonpath([folder, path]) != folder
    except ValueError:
        # another drive
        return True


def ask_before_saving(projects, ask=False):
    """Names the IFC files about to be written and returns if they may be: when ask is set, and
    without it when one is_path_unknown(). Without the interface there is nobody to ask"""

    if not FreeCAD.GuiUp:
        return True
    if not ask and not any(is_path_unknown(p) for p in projects):
        return True

    import Arch_rc
    import FreeCADGui
    from PySide import QtCore
    from . import ifc_tools  # lazy loading

    paths = [path for path in map(ifc_tools.get_linked_path, projects) if path]
    dlg = FreeCADGui.PySideUic.loadUi(":/ui/dialogExport.ui")
    dlg.label.setTextFormat(QtCore.Qt.PlainText)
    dlg.label.setText("\n\n".join([dlg.label.text(), "\n".join(paths)]))
    preference = params.GetBool("AskBeforeSaving", True)
    dlg.checkAskBeforeSaving.setChecked(preference)
    if not dlg.exec_():
        return False
    params.SetBool("AskBeforeSaving", dlg.checkAskBeforeSaving.isChecked())
    for project in projects:
        agree_to_path(project)
    return True


class ifc_observer:
    """A general document observer that handles IFC objects"""

    def __init__(self):
        # if there is a document open when the observer starts,
        # check it
        if FreeCAD.ActiveDocument:
            self.slotActivateDocument(FreeCAD.ActiveDocument)

    def slotStartSaveDocument(self, doc, value):
        """Save all IFC documents in this doc"""
        if not has_ifcopenshell():
            return

        from PySide import QtCore  # lazy loading

        self.docname = doc.Name
        # delay execution to not get caught under the wait sursor
        # that occurs when the saveAs file dialog is shown
        # TODO find a more solid way
        QtCore.QTimer.singleShot(100, self.save)

    def slotDeletedDocument(self, doc):
        """What was agreed to goes with the document"""

        _agreed.pop(doc.Name, None)
        _versions_restored.pop(doc.Name, None)

    def slotCommitTransaction(self, doc):
        """The document has gone back to a version, what is set from now on is chosen"""

        names = doc.UndoNames
        if _is_version_step(names):
            _versions_restored[doc.Name] = names

    def slotDeletedObject(self, obj):
        """Deletes the corresponding object in the IFC document"""
        if not has_ifcopenshell():
            return

        from . import ifc_tools  # lazy loading

        proj = ifc_tools.get_project(obj)
        if not proj:
            return
        if not hasattr(obj, "Proxy"):
            return
        if getattr(obj.Proxy, "nodelete", False):
            return
        ifc_tools.remove_ifc_element(obj)

    def slotChangedObject(self, obj, prop):
        """A path set since the document is open is chosen"""

        _agree_to_change(obj, prop)

    def slotChangedDocument(self, doc, prop):
        """Watch document IFC properties"""
        _agree_to_change(doc, prop)
        if not has_ifcopenshell():
            return

        # only look at locked IFC documents
        if "IfcFilePath" not in doc.PropertiesList:
            return

        from . import ifc_tools  # lazy import

        if prop == "Schema":
            schema = doc.Schema
            ifcfile = ifc_tools.get_ifcfile(doc)
            if ifcfile:
                if schema != importIFCHelper.getSchema(ifcfile):
                    # TODO display warming
                    ifcfile, migration_table = ifc_tools.migrate_schema(ifcfile, schema)
                    doc.Proxy.ifcfile = ifcfile
                    # migrate children
                    for old_id, new_id in migration_table.items():
                        child = [o for o in doc.Objects if getattr(o, "StepId", None) == old_id]
                        if len(child) == 1:
                            child[0].StepId = new_id
        elif prop == "Label":
            ifcfile = ifc_tools.get_ifcfile(doc)
            project = ifc_tools.get_ifc_element(doc)
            ifc_tools.set_attribute(ifcfile, project, "Name", doc.Label)

    def slotCreatedObject(self, obj):
        """If this is an IFC document, turn the object into IFC"""
        if not has_ifcopenshell():
            return

        doc = getattr(obj, "Document", None)
        if doc:
            if hasattr(doc, "IfcFilePath"):
                from PySide import QtCore  # lazy loading

                self.objname = obj.Name
                self.docname = obj.Document.Name
                # delaying to make sure all other properties are set
                QtCore.QTimer.singleShot(100, self.convert)

    def slotActivateDocument(self, doc):
        """Check if we need to lock"""
        if not has_ifcopenshell():
            return

        from . import ifc_status

        ifc_status.on_activate()

    def slotRemoveDynamicProperty(self, obj, prop):
        if not has_ifcopenshell():
            return

        from . import ifc_psets

        ifc_psets.remove_property(obj, prop)

    # implementation methods

    def fit_all(self):
        """Fits the view"""

        if FreeCAD.GuiUp:
            import FreeCADGui

            FreeCADGui.SendMsgToActiveView("ViewFit")

    def save(self):
        """Saves all IFC documents contained in self.docname Document"""
        if not has_ifcopenshell():
            return

        if not hasattr(self, "docname"):
            return
        if self.docname not in FreeCAD.listDocuments():
            return
        doc = FreeCAD.getDocument(self.docname)
        del self.docname
        projects = []
        if hasattr(doc, "IfcFilePath") and hasattr(doc, "Modified"):
            if doc.Modified:
                projects.append(doc)
        else:
            for obj in doc.findObjects(Type="Part::FeaturePython"):
                if hasattr(obj, "IfcFilePath") and hasattr(obj, "Modified"):
                    if obj.Modified:
                        projects.append(obj)
        if not FreeCAD.GuiUp:
            # Nobody to ask: such a file is written by ifc_tools.save(), not along with the
            # document
            for project in [p for p in projects if is_path_unknown(p)]:
                projects.remove(project)
                FreeCAD.Console.PrintWarning(
                    translate(
                        "BIM",
                        "The IFC file {} was not written: it is not in the folder of the "
                        "document {}. To write it, call nativeifc.ifc_tools.save(), "
                        "or set another IfcFilePath",
                    ).format(project.IfcFilePath, doc.Name)
                    + "\n"
                )
        if projects:
            from . import ifc_tools  # lazy loading
            from . import ifc_viewproviders

            if not ask_before_saving(projects, params.GetBool("AskBeforeSaving", True)):
                return

            for project in projects:
                if getattr(project.Proxy, "ifcfile", None):
                    if project.IfcFilePath:
                        ifc_tools.save(project)
                    else:
                        ifc_viewproviders.get_filepath(project)
                        ifc_tools.save(project)

    def convert(self):
        """Converts an object to IFC"""
        if not has_ifcopenshell():
            return

        if not hasattr(self, "objname") or not hasattr(self, "docname"):
            return
        if self.docname not in FreeCAD.listDocuments():
            return
        doc = FreeCAD.getDocument(self.docname)
        if not doc:
            return
        obj = doc.getObject(self.objname)
        if not obj:
            return
        if "StepId" in obj.PropertiesList:
            return
        del self.docname
        del self.objname
        if (
            obj.isDerivedFrom("Part::Feature")
            or "IfcType" in obj.PropertiesList
            or "CreateSpreadsheet" in obj.PropertiesList
        ):
            FreeCAD.Console.PrintLog("Converting " + obj.Label + " to IFC\n")
            from . import ifc_geometry  # lazy loading
            from . import ifc_tools  # lazy loading

            newobj = ifc_tools.aggregate(obj, doc)
            ifc_geometry.add_geom_properties(newobj)
            doc.recompute()
