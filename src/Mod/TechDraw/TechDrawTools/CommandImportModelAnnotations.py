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


def tell(command, results, box=False, whole=()):
    """Say, in a notice the user sees, what \a results -- [(view, what
    TechDrawPMI.importAnnotations returned)] -- did not bring over, and why;
    nothing when everything is there (register 873). With \a box in a box that
    stays until it is closed, with how many are shown and what helps, and in
    the Report view (register 1124). And which of the PMI views, \a whole their
    names, are drawn whole though cut open (register 1481)"""
    import TechDrawPMI

    results = [(view, got) for view, got in results if got is not None]
    if not results and not whole:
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
        TechDrawPMI.POINT: translate(context, "a distance to an edge or a curved face, not "
                                              "supported yet: %d"),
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
    elif results and not kept and not any(any(got) for _view, got in results):
        # A view drawn from a PMI view takes the annotations that are in that
        # one: where none is, that is why, not the model (register 1124)
        empty = TechDrawPMI.emptyViews(
            [view.PMIView for view, _got in results if getattr(view, "PMIView", None)])
        for pview, count, _facing in empty:
            lines.append(translate(context, "The PMI view '%s' is empty: none of the part's %d "
                                            "annotations is in it. To put one in it, right-click "
                                            "the annotation and choose it under PMI views.")
                         % (pview.Label, count) if count else
                         translate(context, "The PMI view '%s' is empty: the part has no "
                                            "annotations yet.") % pview.Label)
        if not empty:
            lines.append(translate(context, "The 3D model has no annotations for this drawing"))
    if kept:
        lines.append(translate(context, "Marks you moved, left as they are though the view no "
                                        "longer shows their face: %d") % kept)
    tilted = [] if not whole else [
        translate(context, "Drawn whole and not cut open, because the cut is tilted against the "
                           "PMI view: {}").format(", ".join(whole)),
        translate(context, "To get a section, choose Set Up Clipping in the PMI view's menu, press "
                           "Face the Reader there, and then use Sync PMI Views.")]
    if not lines and not tilted:
        return
    if not box:
        lines += tilted
        App.Console.PrintTranslatedUserWarning(command, "\n".join(lines) + "\n")
        return
    shown = set()
    for _view, (made, updated, _removed) in results:
        shown.update((o.Source.Document.Name, o.Source.Name) for o in made + updated
                     if getattr(o, "Source", None) is not None)
    count = sum(n for _why, n in left)
    if left:
        lines[0] = translate(context, "%d of %d annotations are on the drawing. Not shown:") \
            % (len(shown), len(shown) + count)
    if any(why in (TechDrawPMI.FACES_ELSEWHERE, TechDrawPMI.NOT_SEEN, TechDrawPMI.NOT_TRUE)
           for why, _n in left):
        lines += ["", translate(context, "To have them on a drawing, turn the model so that they "
                                         "face you, make a PMI view there, and draw that one "
                                         "too.")]
    if tilted:
        lines += ([""] if lines else []) + tilted
    text = "\n".join(lines)
    App.Console.PrintWarning("%s: %s\n" % (command, text))
    if App.GuiUp:
        _show(command, text)


# The boxes up now, each until it is closed: held by nothing else on Python's side
_boxes = []


def _show(title, text):
    """A box that stays until it is closed and stops nothing: the import ends a
    while after its command, when the user may be at something else"""
    from PySide import QtCore, QtWidgets

    box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Information, title, text,
                                QtWidgets.QMessageBox.Ok, Gui.getMainWindow())
    box.setObjectName("TechDrawNotShown")
    box.setAttribute(QtCore.Qt.WA_DeleteOnClose)
    box.setModal(False)
    _boxes.append(box)
    box.finished.connect(lambda _result: _boxes.remove(box) if box in _boxes else None)
    box.show()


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
