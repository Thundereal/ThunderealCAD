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
"""Provides the TechDraw PageFromPMIViews GuiCommand: a page drawing the
selected PMI views, each with its annotations (TechDrawPMI); and
SyncPMIViews: such a page's views made to look again as their PMI views'
cameras do."""

from PySide import QtCore
from PySide.QtCore import QT_TRANSLATE_NOOP

import FreeCAD as App
import FreeCADGui as Gui

from TechDrawTools.CommandImportModelAnnotations import tell

translate = App.Qt.translate

# How long the views' projections are waited for before importing, in ms
WAIT_MS = 60000
STEP_MS = 100


def _pmi_views():
    return [o for o in Gui.Selection.getSelection() if o.TypeId == "PMI::View"]


class _Step:
    """The one undo step a command makes, though it ends before its views are
    projected and their annotations come after (register 872): open until
    done(). If something else opened a step of its own meanwhile, which ends
    this one, the rest goes into another of the same name"""

    def __init__(self, name, title):
        """\a title: the name as the user reads it, for what there is to tell"""
        self.name, self.title = name, title
        self.results = []
        self.whole = []  # the PMI views to tell of as drawn whole: _whole()
        self.id = 0
        self.resume()

    def _open(self):
        now = App.getActiveTransaction()
        return bool(self.id and now and now[1] == self.id)

    def resume(self):
        if not self._open():
            self.id = App.setActiveTransaction(self.name, True)

    def done(self):
        if self._open():
            App.closeActiveTransaction()
        self.id = 0


# The cut and the camera each view drawn whole was told of with last
_told = {}


def _whole(views, new=False):
    """The names of the PMI views that \a views draw whole though they are cut
    open, those not told of yet as they are now (register 1481); of \a new ones
    all, which may have the name of one that was told of and is gone"""
    import TechDrawPMI

    news = []
    # not one that a sync has put another in the place of
    views = [v for v in views if _alive(v) and v.isAttachedToDocument()]
    tilted = TechDrawPMI.drawnWhole(views)
    for view in views:
        key = (view.Document.Name, view.Name)
        if view not in tilted:
            _told.pop(key, None)
            continue
        cut = (str(view.PMIView.ClipPlane), str(view.PMIView.Camera))
        if new or _told.get(key) != cut:
            _told[key] = cut
            news.append(view.PMIView.Label)
    return news


def _annotate(step, views, left, turned=None):
    """Import each view's annotations once it is projected, into \a step, and
    close that with the last; those still projecting are looked at again a
    moment later. For a sync \a turned has the views that look another way
    now: in those what was placed before is placed again
    (TechDrawPMI.importAnnotations)"""
    try:
        waiting = _import(step, views, turned)
    except Exception:
        step.done()
        raise
    if waiting and left > 0:
        QtCore.QTimer.singleShot(STEP_MS,
                                 lambda: _annotate(step, waiting, left - STEP_MS, turned))
        return
    step.done()
    if waiting:
        App.Console.PrintTranslatedUserWarning(
            ", ".join(v.Label for v in waiting),
            translate("TechDraw_PageFromPMIViews",
                      "Not drawn yet: run Import Model Annotations on it later") + "\n")
    results = [(v, got) for v, got in step.results if _alive(v)]
    if turned is not None:
        # A sync tells of what it left out and nothing else, each time, but
        # holds the user up with a box only for what is new
        results = [(v, got) for v, got in results if got is not None and got.left]
        tell(step.title, results, whole=step.whole,
             box=bool(step.whole) or any(got.news for _v, got in results))
        return
    tell(step.title, results, box=True, whole=step.whole)


def _alive(view):
    try:
        return view.Document is not None
    except Exception:
        return False  # deleted meanwhile


def _import(step, views, turned):
    """Import into those of \a views that are projected; returns the others"""
    import TechDrawPMI

    waiting = []
    for view in views:
        if not _alive(view):
            continue
        # A view projecting again still names the edges it had before
        if view.waitingForResult() or not view.getEdgeNames():
            waiting.append(view)
            continue
        step.resume()
        got = TechDrawPMI.importAnnotations(view, replace=bool(turned) and view in turned,
                                            sync=turned is not None)
        step.results.append((view, got))
        view.Document.recompute()
    return waiting


def _fill(pviews):
    """The PMI views no annotation is in, though some of their part's face them:
    asked whether to put those in. False when the user will not have the page"""
    import PMI
    import TechDrawPMI
    from PySide import QtWidgets

    context = "TechDraw_PageFromPMIViews"
    empty = [(pv, facing) for pv, _count, facing in TechDrawPMI.emptyViews(pviews) if facing]
    if not empty:
        return True
    lines = [translate(context, "The PMI view '%s' is empty; annotations of its part that face "
                                "it: %d") % (pv.Label, len(facing)) for pv, facing in empty]
    box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Question,
                                translate(context, "Page From PMI Views"),
                                "\n".join(lines) + "\n\n"
                                + translate(context, "Put them in, so that the drawing has them?"),
                                parent=Gui.getMainWindow())
    put = box.addButton(translate(context, "Put them in"), QtWidgets.QMessageBox.AcceptRole)
    put.setObjectName("putIn")
    without = box.addButton(translate(context, "Draw without"),
                            QtWidgets.QMessageBox.DestructiveRole)
    without.setObjectName("drawWithout")
    box.addButton(QtWidgets.QMessageBox.Cancel)
    box.setDefaultButton(put)
    box.exec_()
    if box.clickedButton() == put:
        for pv, facing in empty:
            PMI.show(pv, facing)
        empty[0][0].Document.recompute()
        return True
    return box.clickedButton() == without


def _front_page():
    """The page in front, or None"""
    front = Gui.ActiveDocument.ActiveView if Gui.ActiveDocument else None
    return front.getPage() if hasattr(front, "getPage") else None


def _choose_page(doc):
    """The page to draw the PMI views on: the one selected with them, else the
    one the user chooses among those of \a doc and a new one, the page in
    front offered first. (whether to go on, the page or None for a new one)"""
    from PySide import QtWidgets

    pages = doc.findObjects("TechDraw::DrawPage")
    selected = [o for o in Gui.Selection.getSelection() if o in pages]
    if len(selected) == 1 or not pages:
        return True, selected[0] if selected else None
    context = "TechDraw_PageFromPMIViews"
    box = QtWidgets.QDialog(Gui.getMainWindow())
    box.setObjectName("PMIViewsPage")
    box.setWindowTitle(translate(context, "Page From PMI Views"))
    layout = QtWidgets.QVBoxLayout(box)
    layout.addWidget(QtWidgets.QLabel(translate(context, "Draw the PMI views on:"), box))
    choice = QtWidgets.QComboBox(box)
    choice.addItem(translate(context, "A new page"))
    choice.addItems([page.Label for page in pages])
    if _front_page() in pages:
        choice.setCurrentIndex(1 + pages.index(_front_page()))
    layout.addWidget(choice)
    buttons = QtWidgets.QDialogButtonBox(
        QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel, parent=box)
    buttons.accepted.connect(box.accept)
    buttons.rejected.connect(box.reject)
    layout.addWidget(buttons)
    on = box.exec_() == QtWidgets.QDialog.Accepted
    index = choice.currentIndex()
    box.deleteLater()
    return on, pages[index - 1] if index > 0 else None


class CommandPageFromPMIViews:
    """The selected PMI views drawn on a page, a new one or one there is"""

    def GetResources(self):
        return {"Pixmap": "actions/TechDraw_PageFromPMIViews",
                "MenuText": QT_TRANSLATE_NOOP("TechDraw_PageFromPMIViews",
                                              "Page From PMI Views"),
                "ToolTip": QT_TRANSLATE_NOOP(
                    "TechDraw_PageFromPMIViews",
                    "The selected PMI views drawn on a page: for each, a view looking as "
                    "its camera does at what it shows, with its annotations imported. On a "
                    "new page, or on one that is there: select that with them, or choose it "
                    "when asked. What is on it stays where it is")}

    def IsActive(self):
        return bool(_pmi_views())

    def Activated(self):
        import TechDrawPMI

        pviews = _pmi_views()
        on, onto = _choose_page(pviews[0].Document)
        if not on:
            return
        step = _Step("Page From PMI Views",
                     translate("TechDraw_PageFromPMIViews", "Page From PMI Views"))
        try:
            page, views = (TechDrawPMI.pageFromViews(pviews, page=onto, annotate=False)
                           if _fill(pviews) else (None, []))
        except Exception:
            step.done()
            raise
        if page is None:
            step.done()
            return
        page.ViewObject.show()
        beside = [v.Label for v in views if v.X.Value > page.PageWidth]
        if beside:
            Gui.getMainWindow().statusBar().showMessage(translate(
                "TechDraw_PageFromPMIViews",
                "No room left on the page, put beside it: {}").format(", ".join(beside)), 10000)
        step.whole = _whole(views, new=True)
        _annotate(step, views, WAIT_MS)


Gui.addCommand("TechDraw_PageFromPMIViews", CommandPageFromPMIViews())


def _synced_views():
    """The views to sync: those selected, on the selected pages, or drawn from
    the selected PMI views; with none of these selected those on the page in
    front, else all of the document"""
    import TechDrawPMI

    chosen = []
    for obj in Gui.Selection.getSelection():
        chosen += obj.InList if obj.TypeId == "PMI::View" else [obj]
    views = TechDrawPMI.pmiViews(chosen)
    if views or App.ActiveDocument is None:
        return views
    page = _front_page()
    return (TechDrawPMI.pmiViews([page] if page else [])
            or TechDrawPMI.pmiViews(App.ActiveDocument.findObjects("TechDraw::DrawPage")))


def _may_lose(lost):
    """Whether the user lets go of \\a lost, what they put on views that have to
    be drawn anew"""
    from PySide import QtWidgets

    context = "TechDraw_SyncPMIViews"
    return QtWidgets.QMessageBox.question(
        Gui.getMainWindow(), translate(context, "Sync PMI Views"),
        translate(context,
                  "The PMI view is cut open now, or whole again, and its drawing has to be "
                  "drawn anew. What you added to that yourself goes with the old one:\n\n"
                  "{}\n\nSync all the same?").format("\n".join(o.Label for o in lost)),
        QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
        QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes


class CommandSyncPMIViews:
    """The views drawn from PMI views (_synced_views), made to look again as
    their PMI views' cameras do"""

    def GetResources(self):
        return {"Pixmap": "actions/TechDraw_SyncPMIViews",
                "MenuText": QT_TRANSLATE_NOOP("TechDraw_SyncPMIViews", "Sync PMI Views"),
                "ToolTip": QT_TRANSLATE_NOOP(
                    "TechDraw_SyncPMIViews",
                    "The views drawn from PMI views look again as their PMI views' cameras "
                    "do now, at what they show. Annotations put into the PMI views since "
                    "come, those taken out of them go. One cut open since, or whole again, is "
                    "drawn anew in its place. It works on the selected views, pages "
                    "or PMI views; with none selected on the page in front, else on every "
                    "page of the document. The page's scale and the views' places stay; what you "
                    "moved is kept, and what you deleted from the page stays away")}

    def IsActive(self):
        return bool(_synced_views())

    def Activated(self):
        import TechDrawPMI

        views = _synced_views()
        lost = TechDrawPMI.lostBySync(views)
        if lost and not _may_lose(lost):
            return
        turned = [v for v in views
                  if not isinstance(TechDrawPMI.outOfSync(v), str)
                  and TechDrawPMI.looksOtherwise(TechDrawPMI.outOfSync(v))]
        step = _Step("Sync PMI Views", translate("TechDraw_SyncPMIViews", "Sync PMI Views"))
        try:
            synced, left = TechDrawPMI.syncViews(views, annotate=False, lose=True)
        except Exception:
            step.done()
            raise
        step.whole = _whole(list(dict.fromkeys(views + list(synced))))
        if not synced:
            step.done()
            tell(step.title, [], box=True, whole=step.whole)
        if not synced and not left:
            App.Console.PrintMessage("Sync PMI views: %s already as their PMI views are\n"
                                     % ", ".join(v.Label for v in views))
            out = [o.Label for v in views for o in TechDrawPMI.missing(v)]
            if out:
                App.Console.PrintTranslatedUserWarning(
                    ", ".join(v.Label for v in views),
                    translate("TechDraw_SyncPMIViews",
                              "Not on the page, left out when it was drawn: {}. Import Model "
                              "Annotations on the view says why").format(", ".join(out)) + "\n")
            return
        if synced:
            App.Console.PrintMessage("Sync PMI views: %s synced\n"
                                     % ", ".join(v.Label for v in synced))
            # One drawn anew in the place of another: said, and all in it placed
            new = [v for v in synced if v not in views]
            if new:
                Gui.getMainWindow().statusBar().showMessage(translate(
                    "TechDraw_SyncPMIViews",
                    "Drawn anew, its PMI view being cut open now or whole again: {}").format(
                        ", ".join(v.Label for v in new)), 10000)
            _annotate(step, synced, WAIT_MS, turned + new)


Gui.addCommand("TechDraw_SyncPMIViews", CommandSyncPMIViews())
