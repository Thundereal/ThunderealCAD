# SPDX-License-Identifier: LGPL-2.1-or-later
# ***************************************************************************
# *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
# *                                                                         *
# *   This file is part of the FreeCAD CAx development system.              *
# *                                                                         *
# *   This library is free software; you can redistribute it and/or         *
# *   modify it under the terms of the GNU Library General Public           *
# *   License as published by the Free Software Foundation; either          *
# *   version 2 of the License, or (at your option) any later version.      *
# *                                                                         *
# ***************************************************************************
"""Provides the TechDraw ImportModelAnnotations GuiCommand: the 3D model's
PMI callouts in the selected part views (TechDrawPMI)."""

from PySide.QtCore import QT_TRANSLATE_NOOP

import FreeCAD as App
import FreeCADGui as Gui

translate = App.Qt.translate


def tell(command, results):
    """Say, in a notice the user sees, what \a results -- [(view, what
    TechDrawPMI.importAnnotations returned)] -- did not bring over, and why;
    nothing when everything is there (register 873)"""
    import TechDrawPMI

    results = [(view, got) for view, got in results if got is not None]
    if not results:
        return
    context = "TechDraw_ImportModelAnnotations"
    left = TechDrawPMI.leftOut(results)
    kept = sum(len(those) for why, those in left if why == TechDrawPMI.KEPT)
    left = [(why, len(those)) for why, those in left if why != TechDrawPMI.KEPT]
    words = {
        TechDrawPMI.FACES_ELSEWHERE: translate(context, "facing another way than the view: %d"),
        TechDrawPMI.NOT_SEEN: translate(context, "on a face the view does not show: %d"),
        TechDrawPMI.NO_FACE: translate(context, "on no face of the part: %d"),
        TechDrawPMI.NOT_TRUE: translate(context, "a size the view does not show true: %d"),
        TechDrawPMI.ANGLE: translate(context, "the angle of a cone, not supported yet: %d"),
        TechDrawPMI.AXIS: translate(context, "an angle to a hole or a pin, not supported yet: "
                                             "%d"),
        TechDrawPMI.POINT: translate(context, "a distance to a point, an edge or a curved face, "
                                              "not supported yet: %d"),
        TechDrawPMI.KIND: translate(context, "spherical, depth and curve length dimensions, not "
                                             "supported yet: %d"),
        TechDrawPMI.NO_PAGE: translate(context, "for a view that is on no page: %d"),
        TechDrawPMI.DETAIL: translate(context, "for a detail view, not supported yet: %d"),
        TechDrawPMI.NOT_DRAWN: translate(context, "made, but missing on the page: %d"),
    }
    lines = []
    if left:
        came = any(made or updated for _view, (made, updated, _removed) in results)
        lines.append(translate(context, "Some of the 3D model's annotations were left out")
                     if came else
                     translate(context, "None of the 3D model's annotations came over"))
        lines += ["- " + words[why] % n for why, n in left]
    elif not kept and not any(any(got) for _view, got in results):
        lines.append(translate(context, "The 3D model has no annotations for this drawing"))
    if kept:
        lines.append(translate(context, "Marks you moved, left as they are though the view no "
                                        "longer shows their face: %d") % kept)
    if lines:
        App.Console.PrintTranslatedUserWarning(command, "\n".join(lines) + "\n")


def _views():
    return [o for o in Gui.Selection.getSelection()
            if o.isDerivedFrom("TechDraw::DrawViewPart")]


class CommandImportModelAnnotations:
    """Import or refresh the 3D model's PMI callouts in the selected views"""

    def GetResources(self):
        return {"Pixmap": "TechDraw_Balloon",
                "MenuText": QT_TRANSLATE_NOOP("TechDraw_ImportModelAnnotations",
                                              "Import Model Annotations"),
                "ToolTip": QT_TRANSLATE_NOOP(
                    "TechDraw_ImportModelAnnotations",
                    "The 3D model's GD&T in the selected views: each feature control frame, "
                    "datum, datum target and note whose plane faces the view and whose "
                    "feature it shows, and each dimension it shows true, linked to it. "
                    "Again, it follows the model and keeps what you moved")}

    def IsActive(self):
        return bool(_views())

    def Activated(self):
        import TechDrawPMI

        results = []
        App.ActiveDocument.openTransaction("Import Model Annotations")
        try:
            for view in _views():
                result = TechDrawPMI.importAnnotations(view)
                if result is None:
                    App.Console.PrintTranslatedUserWarning(
                        view.Label,
                        translate("TechDraw_ImportModelAnnotations",
                                  "Not drawn yet: recompute it, then import again") + "\n")
                    continue
                results.append((view, result))
                made, updated, removed = result
                App.Console.PrintMessage(
                    "%s: %d model annotations imported, %d updated, %d removed\n"
                    % (view.Label, len(made), len(updated), len(removed)))
            App.ActiveDocument.recompute()
        finally:
            App.ActiveDocument.commitTransaction()
        tell(translate("TechDraw_ImportModelAnnotations", "Import Model Annotations"), results)


Gui.addCommand("TechDraw_ImportModelAnnotations", CommandImportModelAnnotations())
