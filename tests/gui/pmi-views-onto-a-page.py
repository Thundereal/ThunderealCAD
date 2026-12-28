"""Page From PMI Views onto a page that is there (register 1324)

The user, 2026-12-28: "why one can only create a new page for one select pmi view, instead
of just insert the view into any pages". A box with three PMI views, driven by the command:
  - with no page in the document it makes one and asks nothing;
  - with one it asks on which, the page in front offered; cancelled, nothing is changed;
  - on that page: drawn in free room, what is there stays, the scale too, one undo step;
  - a page selected with the PMI view: it asks nothing;
  - a new page chosen: a second page.

  scripts/gui-test.sh tests/gui/pmi-views-onto-a-page.py /tmp/pmi-onto-a-page
"""
import os
import runpy

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

COMMAND = "TechDraw_PageFromPMIViews"
shared = runpy.run_path(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "pmi-save-camera-while-active.py"),
    {"HELPERS_ONLY": True})
check, pump, box_with_views = (shared[name] for name in ("check", "pump", "box_with_views"))
asked = []
waiting = {"choice": None, "run": 0}


def answer(run):
    """Answer the question for the page when it comes, for as long as that \a run of the
    command lasts: a choice of its list, "" for the one offered, None to cancel. Noted in
    asked: what it offers, and first"""
    if waiting["run"] != run:
        return
    choice = waiting["choice"]
    box = QtWidgets.QApplication.activeModalWidget()
    if box is None or box.objectName() != "PMIViewsPage":
        QtCore.QTimer.singleShot(100, lambda: answer(run))
        return
    combo = box.findChild(QtWidgets.QComboBox)
    asked.append(([combo.itemText(i) for i in range(combo.count())], combo.currentText()))
    if choice:
        combo.setCurrentText(choice)
    buttons = box.findChild(QtWidgets.QDialogButtonBox)
    buttons.button(QtWidgets.QDialogButtonBox.Cancel if choice is None
                   else QtWidgets.QDialogButtonBox.Ok).click()


def draw(selection, choice=""):
    """Run the command with \a selection; what it asked"""
    del asked[:]
    Gui.Selection.clearSelection()
    for obj in selection:
        Gui.Selection.addSelection(obj)
    waiting["choice"] = choice
    answer(waiting["run"])
    Gui.runCommand(COMMAND)
    waiting["run"] += 1
    pump(150)
    Gui.Selection.clearSelection()
    return list(asked)


def run():
    Gui.activateWorkbench("TechDrawWorkbench")
    doc, (one, two, three) = box_with_views("One", "Two", "Three")

    def pages():
        return doc.findObjects("TechDraw::DrawPage")

    def drawn(page):
        return [v.PMIView for v in page.Views if getattr(v, "PMIView", None)]

    check("no page yet: it makes one and asks nothing",
          draw([one]) == [] and len(pages()) == 1 and drawn(pages()[0]) == [one], asked)
    page = pages()[0]
    first = page.Views[0]
    page.Scale = page.Scale / 4
    first.X, first.Y = 60, 170
    doc.recompute()
    page.ViewObject.show()
    pump(60)

    def there():
        return page.Scale, first.X.Value, first.Y.Value, first.Label, first in page.Views

    check("the page in front is the one of the document, to Python too",
          Gui.ActiveDocument.ActiveView.getPage() is page, Gui.ActiveDocument.ActiveView)
    was, steps = there(), doc.UndoCount
    got = draw([two], None)
    check("a page there: it asks on which, the one in front offered",
          got == [(["A new page", page.Label], page.Label)], got)
    check("cancelled, nothing is changed",
          pages() == [page] and drawn(page) == [one] and doc.UndoCount == steps,
          (drawn(page), doc.UndoCount - steps))
    draw([two])
    check("on that page: drawn, what is there stays as it was",
          pages() == [page] and drawn(page) == [one, two] and there() == was, (there(), was))
    new = page.Views[-1]
    check("in free room of the sheet",
          0 < new.X.Value < page.PageWidth and 0 < new.Y.Value < page.PageHeight
          and (abs(new.X.Value - 60) > 60 * page.Scale or abs(new.Y.Value - 170) > 40 * page.Scale),
          (new.X, new.Y, page.Scale))
    check("in one undo step", doc.UndoCount == steps + 1, doc.UndoNames[:3])
    Gui.getMainWindow().grab().save(os.path.join(os.environ["GT_OUT"], "page.png"))
    check("a page selected with the PMI view: on it, and nothing asked",
          draw([page, three]) == [] and drawn(page) == [one, two, three], (asked, drawn(page)))
    draw([three], "A new page")
    check("a new page chosen: a second one",
          len(pages()) == 2 and drawn(pages()[1]) == [three] and len(drawn(page)) == 3, pages())


QtCore.QTimer.singleShot(1500, lambda: shared["start"](run))
