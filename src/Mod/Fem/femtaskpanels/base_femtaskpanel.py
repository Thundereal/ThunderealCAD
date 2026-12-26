# SPDX-License-Identifier: LGPL-2.1-or-later

# ***************************************************************************
# *   Copyright (c) 2024 Mario Passaglia <mpassaglia[at]cbc.uba.ar>         *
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

__title__ = "FreeCAD FEM base task panel object"
__author__ = "Mario Passaglia"
__url__ = "https://www.freecad.org"

## @package base_femtaskpanel
#  \ingroup FEM
#  \brief base object for FEM task panels


from femguiutils import selection_widgets
from femtools import membertools


class _BaseTaskPanel:
    """
    Base task panel
    """

    def __init__(self, obj):
        self.obj = obj
        self._mesh = None
        self._part = None
        self._mesh_visible = None
        self._part_visible = None

    def _selection_widgets(self):
        return [
            w
            for w in vars(self).values()
            if isinstance(w, selection_widgets.GeometryElementsSelection)
        ]

    def _find_part(self):
        """
        The mesh of the analysis and the shape it was made from, shown in place of
        the mesh while the panel is open (_show_part). A mesh that was read from a
        file has no such shape: the panel says so
        """
        analysis = self.obj.getParentGroup()
        if analysis is not None:
            self._mesh = membertools.get_single_member(analysis, "Fem::FemMeshObject")
        self._part = getattr(self._mesh, "Shape", None)
        if self._mesh is not None and self._part is None:
            for widget in self._selection_widgets():
                widget.show_mesh_without_shape()

    def _show_part(self):
        if self._mesh is None or self._part is None:
            return
        self._mesh_visible = self._mesh.ViewObject.isVisible()
        self._part_visible = self._part.ViewObject.isVisible()
        self._mesh.ViewObject.hide()
        self._part.ViewObject.show()

    def _restore_visibility(self):
        """
        Undoes what _show_part() did and no more, once: after Cancel its step is
        taken back already, and what that shows again is not to be hidden here
        """
        if self._mesh_visible is None:
            return
        mesh_visible, self._mesh_visible = self._mesh_visible, None
        if mesh_visible and not self._mesh.ViewObject.Visibility:
            self._mesh.ViewObject.show()
        if not self._part_visible and self._part.ViewObject.Visibility:
            self._part.ViewObject.hide()

    def let_go(self):
        """
        Gives back what the open panel holds, called once the panel is removed,
        by OK, by Cancel or without them -- the edit ended by Shift+Esc, another
        panel in its place, the document closed
        """
        widgets = self._selection_widgets()
        for widget in widgets:
            # all of them before the rest, which may find its objects gone
            widget.detachSelection()
        for widget in widgets:
            widget.finish_selection()
        self._restore_visibility()

    def closed(self):
        """
        Called by the task view as the panel is removed, however that came
        """
        try:
            self.let_go()
        except (ReferenceError, RuntimeError):
            # its document or its widgets are gone already
            pass

    def accept(self):
        # in the step, before it is committed
        self._restore_visibility()
        gui_doc = self.obj.ViewObject.Document
        gui_doc.Document.recompute()
        gui_doc.resetEdit()
        gui_doc.Document.commitTransaction()

        return True

    def reject(self):
        gui_doc = self.obj.ViewObject.Document
        gui_doc.Document.abortTransaction()
        gui_doc.resetEdit()
        gui_doc.Document.recompute()

        return True

    def activate(self):
        if self._selectionWidget:
            self._selectionWidget.attachSelection()

    def deactivate(self):
        if self._selectionWidget:
            self._selectionWidget.detachSelection()
