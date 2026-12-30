"""A drawing page without a template, or whose template has not both sizes, is A3 landscape (1470).

Such a page answered its size with an error: its window did not open, a view could not be put on
it, and a leader line's points could not be picked. Claims:
  - 420 x 297, landscape, for no template, a template of 0 x 0, and one with a width alone;
  - its window opens, after its template was deleted and after saving and opening again, and the
    report view says once per page what it is shown as; the page's Template stays empty;
  - a template taken away with the page's window open: the scene follows to A3, Fit shows the
    whole sheet, and points are picked;
  - a view and a leader line are put on it, the leader's points picked with the mouse;
  - PDF and SVG are of an A3 sheet, DXF is written, a projection group is scaled to fit it;
  - a template given again gives its own size.
"""

import os
import re
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import TechDraw
import TechDrawGui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
Box = QtWidgets.QDialogButtonBox
Qt = QtCore.Qt


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def attempt(name, call):
    """call() throws nothing"""
    try:
        value = call()
        check(name, True)
        return value
    except Exception as err:
        check(name, False, "%s: %s" % (type(err).__name__, err))
        return None


def press(role):
    for box in Gui.getMainWindow().findChildren(Box):
        if box.isVisible() and box.button(role):
            QtCore.QTimer.singleShot(0, box.button(role).click)
            return True
    return False


def shown(kind, name=None):
    found = Gui.getMainWindow().findChildren(kind, name) if name else \
        Gui.getMainWindow().findChildren(kind)
    return [w for w in found if w.isVisible()]


def drawing_view():
    # the 3D view is a QGraphicsView too
    views = [v for v in shown(QtWidgets.QGraphicsView)
             if v.metaObject().className() == "TechDrawGui::QGVPage"]
    return views[0] if views else None


def template(kind="A4_Landscape"):
    for root, _dirs, files in os.walk(App.getResourceDir() + "Mod/TechDraw/Templates"):
        for name in sorted(files):
            if name.startswith(kind) and name.endswith(".svg"):
                return os.path.join(root, name)
    raise RuntimeError("no template " + kind)


def size(page):
    try:
        return page.PageWidth, page.PageHeight, page.PageOrientation
    except Exception as err:
        return "%s: %s" % (type(err).__name__, err)


A3 = (420.0, 297.0, "Landscape")


def said(label):
    """how often the report view has the line about the page of that label"""
    text = "".join(e.toPlainText() for e in Gui.getMainWindow().findChildren(QtWidgets.QTextEdit))
    return text.count("%s has no template with a size, and is shown as A3 landscape" % label)


def scene_is(label, width, height):
    view = drawing_view()
    rect = view.scene().sceneRect() if view else QtCore.QRectF()
    check(label + ": its scene is one sheet wider on every side",
          abs(rect.width() - 30 * width) < 1 and abs(rect.height() - 30 * height) < 1,
          (rect.width(), rect.height()))


def is_open(page, label):
    attempt(label + ": a double-click on the page", page.ViewObject.doubleClicked)
    yield 1200
    check(label + ": the page's window opens", drawing_view() is not None)
    scene_is(label, 420, 297)


def close_window():
    for window in Gui.getMainWindow().findChildren(QtWidgets.QWidget):
        if window.metaObject().className() == "TechDrawGui::MDIViewPage":
            window.close()


def taken_away():
    """the template deleted with the page's window open"""
    doc = App.newDocument("Away")
    doc.UndoMode = 1
    page = doc.addObject("TechDraw::DrawPage", "Page")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    page.Template.Template = template("A4_Portrait")
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    view.Source = [doc.addObject("Part::Box", "Box")]
    view.Scale = 4
    page.addView(view)
    doc.recompute()
    yield 300
    page.ViewObject.doubleClicked()
    yield 1200
    scene_is("a portrait template", 210, 297)
    doc.removeObject("Template")
    yield 800
    scene_is("template taken away with the window open", 420, 297)
    attempt("taken away: Fit", lambda: Gui.runCommand("Std_ViewFitAll"))
    yield 800
    sheet = drawing_view()
    seen = sheet.mapToScene(sheet.viewport().rect()).boundingRect()
    check("taken away: Fit shows the whole sheet",
          seen.contains(QtCore.QRectF(1, -2969, 4198, 2968)) and seen.width() < 3 * 4200, seen)
    yield from leader(doc, page, view)
    App.closeDocument(doc.Name)
    yield 500


def leader(doc, page, view):
    """a leader line, its points picked with the mouse"""
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, view.Name)
    Gui.runCommand("TechDraw_LeaderLine")
    yield 700
    pick = shown(QtWidgets.QPushButton, "pbTracker")
    check("leader line: its panel is open", bool(pick))
    sheet = drawing_view()
    if not pick or not sheet:
        return
    pick[0].click()
    yield 400
    port = sheet.viewport()
    for dx, dy in ((0, 0), (40, -40), (90, -40)):
        at = port.rect().center() + QtCore.QPoint(dx, dy)
        # to the window's handle: the desktop's own pointer never moves
        top = port.window()
        QTest.mouseMove(top.windowHandle(), top.mapFromGlobal(port.mapToGlobal(at)))
        yield 100
        QTest.mouseClick(port, Qt.LeftButton, Qt.NoModifier, at)
        # no double click of two
        yield QtWidgets.QApplication.doubleClickInterval() + 200
    pick[0].click()
    yield 400
    press(Box.Ok)
    yield 900
    made = [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawLeaderLine")]
    check("leader line: it is on the page, with its points",
          len(made) == 1 and made[0] in page.Views and len(made[0].WayPoints) >= 2,
          [(o.Name, len(o.WayPoints)) for o in made])
    check("leader line: no step is left open", not doc.HasPendingTransaction
          and not App.getActiveTransaction(), App.getActiveTransaction())


def exports(page):
    pdf, svg, dxf = (os.path.join(OUT, "sheet." + e) for e in ("pdf", "svg", "dxf"))
    attempt("PDF is written", lambda: TechDrawGui.exportPageAsPdf(page, pdf))
    yield 500
    data = open(pdf, "rb").read() if os.path.exists(pdf) else b""
    box = re.search(rb"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", data)
    points = [float(n) for n in box.groups()] if box else []
    check("PDF is an A3 sheet", len(points) == 4 and abs(points[2] - 1190.55) < 2
          and abs(points[3] - 841.89) < 2, points)
    attempt("SVG is written", lambda: TechDrawGui.exportPageAsSvg(page, svg))
    yield 500
    text = open(svg, encoding="utf-8").read() if os.path.exists(svg) else ""
    head = (re.findall(r"<svg[^>]*>", text) or [""])[0]
    check("SVG is an A3 sheet", ' width="420mm"' in head and ' height="297mm"' in head, head[:200])
    attempt("DXF is written", lambda: TechDraw.writeDXFPage(page, dxf))
    check("DXF has the drawing", os.path.exists(dxf) and os.path.getsize(dxf) > 1000)


def group(doc, page, box):
    made = doc.addObject("TechDraw::DrawProjGroup", "Group")
    attempt("a projection group is put on the page", lambda: page.addView(made))
    made.Source = [box]
    made.addProjection("Front")
    made.Anchor.Direction = App.Vector(0, 0, 1)
    made.addProjection("Right")
    made.ScaleType = "Automatic"
    attempt("a projection group is computed", doc.recompute)
    yield 800
    check("a projection group is scaled to fit", made.isValid() and 0 < made.Scale < 0.5,
          made.Scale)


def steps():
    Gui.activateWorkbench("TechDrawWorkbench")
    doc = App.newDocument("Bare")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    big = doc.addObject("Part::Box", "Big")
    big.Length = big.Width = big.Height = 900
    page = doc.addObject("TechDraw::DrawPage", "Page")
    page.Label = "Bare sheet"
    check("no template: A3 landscape", size(page) == A3, size(page))
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    check("a template without a file: A3 landscape", size(page) == A3, size(page))
    page.Template.Width = 100
    check("a template with a width alone: A3 landscape", size(page) == A3, size(page))
    page.Template.Template = template()
    doc.recompute()
    check("a template with both sizes gives them", size(page) == (297.0, 210.0, "Landscape"),
          size(page))
    doc.recompute()
    page.ViewObject.doubleClicked()
    yield 1200
    check("with a template nothing is said", said("Bare sheet") == 0)

    doc.removeObject("Template")
    yield 500
    check("template deleted: A3 landscape, and none is made up",
          size(page) == A3 and page.Template is None, (size(page), page.Template))
    for label in ("template deleted", "opened once more"):
        close_window()
        yield 800
        check(label + ": the page's window was closed", drawing_view() is None)
        yield from is_open(page, label)
    check("the report view says it once", said("Bare sheet") == 1, said("Bare sheet"))

    path = os.path.join(OUT, "bare.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    yield 800
    doc = App.openDocument(path)
    doc.UndoMode = 1
    yield 1500
    page, box, big = doc.Page, doc.Box, doc.Big
    yield from is_open(page, "opened again")

    view = doc.addObject("TechDraw::DrawViewPart", "View")
    view.Source = [box]
    view.Scale = 4
    attempt("a view is put on the page", lambda: page.addView(view))
    check("it stands in the middle of the sheet",
          (view.X.Value, view.Y.Value) == (210.0, 148.5), (view.X, view.Y))
    doc.recompute()
    yield 1000
    yield from leader(doc, page, view)
    yield from exports(page)
    yield from group(doc, page, big)

    again = doc.addObject("TechDraw::DrawSVGTemplate", "Again")
    again.Template = template()
    page.Template = again
    doc.recompute()
    yield 800
    check("a template given again gives its size", size(page) == (297.0, 210.0, "Landscape"),
          size(page))
    sheet = drawing_view()
    check("and the scene follows it", sheet is not None
          and abs(sheet.scene().sceneRect().width() - 3 * 2970) < 1,
          sheet and sheet.scene().sceneRect().width())
    App.closeDocument(doc.Name)
    yield 500
    yield from taken_away()


running = steps()


def end():
    note("DONE")
    QtCore.QTimer.singleShot(200, lambda: os._exit(0))


def step():
    try:
        wait = next(running)
    except StopIteration:
        return end()
    except Exception:
        note("FAIL " + traceback.format_exc().replace("\n", " | "))
        return end()
    QtCore.QTimer.singleShot(wait, step)


QtCore.QTimer.singleShot(3000, step)
