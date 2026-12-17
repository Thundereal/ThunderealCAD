"""A stack order set through the property changes what is drawn on top, with the
page renderer on and off (registers 613, 614).

Found on Windows: a view's StackOrder set in the property editor changed the
property and the Qt item's z, but the page renderer kept drawing the views in
the order they were put on the page -- its layers were laid out once, when the
set of views changed, from the page's own order. Redraw Page did not help.

Claims, two filled symbols overlapping, red put on the page first, blue second,
each with the page renderer off (Qt) and on (read back into a raster viewport):
  - at the start blue is on top;
  - red's StackOrder 10 (in a transaction, as the property editor sets it):
    red on top;
  - blue's 20: blue on top; red's 30: red on top again;
  - and after a recompute, still red;
  - Blue selected, Move view to top of stack: blue on top; to bottom: red;
  - both at 0, Red selected, Move view up one level: red on top; down: blue;
  - all of it again with two bitmap images in place of the symbols: an image
    view's provider passed its property changes past the drawing view's, so
    its Stack Order never reached its item (614);
  - a balloon's Stack Order is its Qt item's z (its provider skipped the
    drawing view's the same way).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD_GEN = {k: GEN.GetBool(k, d) for k, d in (("PageRendererVg", False),
                                             ("PageRendererVgComposite", True),
                                             ("PageRendererVgVerify", False),
                                             ("PageRendererVgRoundLineWidth", True))}
SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="40mm" '
       'viewBox="0 0 60 40"><rect x="0" y="0" width="60" height="40" fill="%s"/></svg>')


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible():
            return v
    return None


def renderer(on):
    """the page renderer read back into a raster viewport (a widget grab
    cannot read a GL one), or Qt"""
    GEN.SetBool("PageRendererVgComposite", False)
    GEN.SetBool("PageRendererVgVerify", False)
    GEN.SetBool("PageRendererVgRoundLineWidth", False)
    GEN.SetBool("PageRendererVg", on)
    settle(1.0)


def image_file(colour):
    path = os.path.join(OUT, "%s.png" % colour)
    if not os.path.exists(path):
        img = QtGui.QImage(600, 400, QtGui.QImage.Format_RGB32)
        img.fill(QtGui.QColor(colour))
        img.save(path)
    return path


def add_view(doc, page, kind, name, colour, x):
    if kind == "symbol":
        v = doc.addObject("TechDraw::DrawViewSymbol", name)
        v.Symbol = SVG % QtGui.QColor(colour).name()
    else:
        v = doc.addObject("TechDraw::DrawViewImage", name)
        v.ImageFile = image_file(colour)
        v.Width, v.Height = 60, 40
    page.addView(v)
    v.X, v.Y = x, 120
    return v


def one(on, shots, kind="symbol"):
    what = "renderer %s, %s views" % ("on" if on else "off", kind)
    renderer(on)
    doc = FreeCAD.newDocument("Stack%d%s" % (on, kind))
    FreeCADGui.runCommand("TechDraw_PageDefault")
    settle(1.5)
    page = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"][0]
    page.ViewObject.ShowFrames = False
    red = add_view(doc, page, kind, "Red", "red", 140)
    blue = add_view(doc, page, kind, "Blue", "blue", 160)
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(2.0)
    gv = page_view()
    gv.resetTransform()
    # the overlap's middle: x 150 mm, y 120 mm (the scene is in 0.1 mm, y down)
    middle = QtCore.QPointF(1500, -1200)
    gv.centerOn(middle)
    settle(1.0)
    at = gv.mapFromScene(middle)

    def on_top():
        gv.viewport().update()
        settle(0.8)
        img = gv.viewport().grab().toImage()
        shots[0] += 1
        img.save(os.path.join(OUT, "stack-%02d.png" % shots[0]))
        c = QtGui.QColor(img.pixel(at))
        if c.red() > 200 and c.green() < 80 and c.blue() < 80:
            return "red"
        if c.blue() > 200 and c.red() < 80 and c.green() < 80:
            return "blue"
        return c.name()

    def orders():
        return [red.ViewObject.StackOrder, blue.ViewObject.StackOrder]

    got = on_top()
    check("%s: at the start blue is on top" % what, got == "blue", (got, orders()))
    for view, z, want in ((red, 10, "red"), (blue, 20, "blue"), (red, 30, "red")):
        doc.openTransaction("Change StackOrder")
        view.ViewObject.StackOrder = z
        doc.commitTransaction()
        got = on_top()
        check("%s: %s's StackOrder %d puts %s on top" % (what, view.Name, z, want),
              got == want, (got, orders()))
    doc.recompute()
    got = on_top()
    check("%s: after a recompute, red still on top" % what, got == "red", (got, orders()))
    for cmd, want in (("TechDraw_StackTop", "blue"), ("TechDraw_StackBottom", "red")):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, blue.Name)
        FreeCADGui.runCommand(cmd)
        got = on_top()
        check("%s: %s on Blue puts %s on top" % (what, cmd, want), got == want,
              (got, orders()))
    # Move view up / down one level on red, the two level: a tie is drawn
    # in page order, blue over red
    for view in (red, blue):
        doc.openTransaction("Change StackOrder")
        view.ViewObject.StackOrder = 0
        doc.commitTransaction()
    for cmd, want in (("TechDraw_StackUp", "red"), ("TechDraw_StackDown", "blue")):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, red.Name)
        FreeCADGui.runCommand(cmd)
        got = on_top()
        check("%s: both at 0, %s on Red puts %s on top" % (what, cmd, want), got == want,
              (got, orders()))
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def balloon_stack():
    """a balloon's Stack Order reaches its Qt item, as any view's does"""
    doc = FreeCAD.newDocument("StackBalloon")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    FreeCADGui.runCommand("TechDraw_PageDefault")
    settle(1.5)
    page = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"][0]
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    bal = doc.addObject("TechDraw::DrawViewBalloon", "Balloon")
    bal.SourceView = view
    bal.OriginX, bal.OriginY = 5, 5
    page.addView(bal)
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(2.0)
    # the balloon's item (QGIViewBalloon, UserType + 140)
    items = [i for i in page_view().scene().items()
             if i.type() == QtWidgets.QGraphicsItem.UserType + 140]
    if check("the balloon has its Qt item", len(items) == 1, len(items)):
        doc.openTransaction("Change StackOrder")
        bal.ViewObject.StackOrder = 7
        doc.commitTransaction()
        settle(0.5)
        check("the balloon's StackOrder 7 is its item's z", items[0].zValue() == 7,
              items[0].zValue())
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1500, 950)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        shots = [0]
        for kind in ("symbol", "image"):
            one(False, shots, kind)
            one(True, shots, kind)
        balloon_stack()
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for k, v in HAD_GEN.items():
            GEN.SetBool(k, v)
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
