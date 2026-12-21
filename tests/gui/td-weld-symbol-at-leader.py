"""A welding symbol is drawn at the end of its leader line (registers 841 and 842).

Found writing the WeldSymbol manual page: a welding symbol added to a leader with Add Welding
Information to Leaderline was drawn at the sheet's bottom left corner, the page's origin, and
stayed there. Every point of a welding symbol is measured from its leader, so its item is
drawn inside the leader's; ours made the symbol's item when the symbol was added to the page,
before its Leader was set, found no leader to draw it in, and nothing drew it there once the
Leader was set. FreeCAD sets the Leader first; its own scripting example sets it after, as
ours did.

And the Symbol Chooser, the dialog a symbol is picked in, listed every symbol twice: it read
its folder when the folder was set, and again after.

GT_PAGE_RENDERER=1 draws the page with the 3D renderer (Draw Pages with the 3D Renderer);
unset, the page is drawn as Qt draws it.

Claims, on a box's view on a page, with a leader line on it:
  - the leader selected, Add Welding Information, a text and All Around, OK: the symbol is
    drawn where the leader ends, and nothing of it at the page's origin;
  - a welding symbol a script adds to the page before it sets its Leader, as FreeCAD's
    scripting example does: drawn where its leader ends too;
  - the Symbol Chooser lists each symbol of its folder once.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
TDGEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
RENDERER = os.environ.get("GT_PAGE_RENDERER") == "1"
REZ = 10.0
PPM = 4.0
STATE = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def render(crop):
    """the page's scene in crop (x, y, w, h mm from the sheet's bottom left), on white"""
    x, y, w, h = crop
    src = QtCore.QRectF(x * REZ, -(y + h) * REZ, w * REZ, h * REZ)
    img = QtGui.QImage(int(w * PPM), int(h * PPM), QtGui.QImage.Format_ARGB32)
    img.fill(QtGui.QColor("white"))
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    page_view().scene().render(p, QtCore.QRectF(0, 0, img.width(), img.height()), src,
                               QtCore.Qt.KeepAspectRatio)
    p.end()
    return img


def ink(crop):
    img = render(crop)
    n = 0
    for yy in range(img.height()):
        for xx in range(img.width()):
            if QtGui.QColor(img.pixel(xx, yy)).green() < 150:
                n += 1
    return n


def widget(name):
    for w in mw().findChildren(QtWidgets.QWidget, name):
        if w.isVisible():
            return w
    return None


def panel_ok():
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(QtWidgets.QDialogButtonBox.Ok):
            box.button(QtWidgets.QDialogButtonBox.Ok).click()
            settle(1.5)
            return True
    return False


def mouse(kind, pos, button, buttons):
    port = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(port.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(port, ev)


def at(view, x, y):
    """the viewport point of a place x, y mm from the view's middle, y up"""
    scene = QtCore.QPointF((view.X.Value + x) * REZ, -(view.Y.Value + y) * REZ)
    return page_view().mapFromScene(scene)


def leader(doc, view, points):
    """a leader on the view as a user makes it: the view selected, Add Leaderline, the
    points clicked on the page (x, y mm from the view's middle), Save Points, OK. Returns
    it and where it ends on the sheet"""
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name)
    FreeCADGui.runCommand("TechDraw_LeaderLine")
    settle(1.5)
    tracker = widget("pbTracker")
    tracker.click()
    settle(1.0)
    L = QtCore.Qt.LeftButton
    for x, y in points:
        p = at(view, x, y)
        mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
        settle(0.1)
        mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
        mouse(QtCore.QEvent.MouseButtonRelease, p, L, QtCore.Qt.NoButton)
        settle(0.4)
    tracker.click()
    settle(1.0)
    panel_ok()
    doc.recompute()
    settle(1.5)
    made = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawLeaderLine"]
    x, y = points[-1]
    return (made[-1] if made else None), (view.X.Value + x, view.Y.Value + y)


def near(end):
    """the sheet round a leader's end: the symbol sits along its last stretch and its kink"""
    return (end[0] - 35, end[1] - 15, 60, 30)


# the sheet round its bottom left corner: a symbol drawn with no leader to draw it in
# lands there, its points taken as the page's own
ORIGIN = (0, 0, 70, 30)


def run():
    had = TDGEN.GetBool("PageRendererVg", False)
    try:
        TDGEN.SetBool("PageRendererVg", RENDERER)
        note("INFO the page drawn %s" % ("with the 3D renderer" if RENDERER else "by Qt"))
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("WeldAt")
        src = doc.addObject("Part::Feature", "Shape")
        src.Shape = Part.makeBox(40, 20, 10)
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
        page.Template = tmpl
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [src]
        view.Direction = (0.0, 0.0, 1.0)
        view.ScaleType = "Custom"
        view.Scale = 1.0
        view.X, view.Y = 100, 120
        doc.recompute()
        page.ViewObject.doubleClicked()
        settle(3)
        if not check("the page is shown", page_view() is not None):
            return

        # the command, on a leader
        lead, end = leader(doc, view, ((5, 10), (20, 22), (40, 22)))
        before = (ink(near(end)), ink(ORIGIN))
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, lead.Name)
        FreeCADGui.runCommand("TechDraw_WeldSymbol")
        settle(1.5)
        if not check("the leader selected, Add Welding Information: its panel opens",
                     bool(FreeCADGui.Control.activeDialog())):
            return
        text = widget("leArrowTextL")
        text.setText("5")
        around = widget("cbAllAround")
        around.setChecked(True)
        panel_ok()
        doc.recompute()
        settle(2)
        welds = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawWeldSymbol"]
        check("a leader made on the view", lead is not None, lead)
        check("OK: a welding symbol on the leader", welds and welds[0].Leader == lead,
              [(o.Name, o.Leader and o.Leader.Name) for o in welds])
        after = (ink(near(end)), ink(ORIGIN))
        check("... drawn where the leader ends", after[0] > before[0] + 20,
              "ink there %d, before it %d" % (after[0], before[0]))
        check("... and nothing of it at the page's origin", after[1] <= before[1] + 5,
              "ink there %d, before it %d" % (after[1], before[1]))

        # a script: added to the page, then its Leader set
        lead2, end2 = leader(doc, view, ((-5, -10), (-20, -22), (-40, -22)))
        before = (ink(near(end2)), ink(ORIGIN))
        weld = doc.addObject("TechDraw::DrawWeldSymbol", "WeldSymbol")
        page.addView(weld)
        weld.Leader = lead2
        weld.AllAround = True
        weld.TailText = "111"
        doc.recompute()
        settle(2)
        after = (ink(near(end2)), ink(ORIGIN))
        check("a symbol a script adds to the page, then gives its Leader: drawn where the "
              "leader ends", after[0] > before[0] + 20,
              "ink there %d, before it %d" % (after[0], before[0]))
        check("... and nothing of it at the page's origin", after[1] <= before[1] + 5,
              "ink there %d, before it %d" % (after[1], before[1]))

        # the Symbol Chooser
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, lead2.Name)
        lead3, _ = leader(doc, view, ((15, -10), (30, -25), (50, -25)))
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, lead3.Name)
        FreeCADGui.runCommand("TechDraw_WeldSymbol")
        settle(1.5)
        seen = {}

        def chooser():
            dlg = QtWidgets.QApplication.activeModalWidget()
            if dlg is None:
                dlg = next((w for w in QtWidgets.QApplication.topLevelWidgets()
                            if w.isVisible() and w.isModal()
                            and isinstance(w, QtWidgets.QDialog)), None)
            if dlg is None:
                if seen.get("tries", 0) < 20:
                    seen["tries"] = seen.get("tries", 0) + 1
                    QtCore.QTimer.singleShot(200, chooser)
                return
            try:
                lw = dlg.findChild(QtWidgets.QListWidget, "lwSymbols")
                box = dlg.findChild(QtWidgets.QWidget, "fcSymbolDir")
                edit = box.findChild(QtWidgets.QLineEdit) if box is not None else None
                seen["items"] = [lw.item(i).text() for i in range(lw.count())] if lw else None
                seen["folder"] = edit.text() if edit is not None else None
            finally:
                dlg.reject()

        QtCore.QTimer.singleShot(300, chooser)
        widget("pbArrowSymbol").click()
        settle(1.0)
        FreeCADGui.Control.closeDialog()
        settle(1.0)
        items = seen.get("items") or []
        folder = seen.get("folder") or ""
        files = sorted(os.path.splitext(f)[0] for f in os.listdir(folder)
                       if os.path.isfile(os.path.join(folder, f))) if os.path.isdir(folder) else []
        check("the Symbol Chooser: its folder's symbols", bool(files), folder)
        check("... each listed once", sorted(items) == files,
              "%d listed for %d files" % (len(items), len(files)))
        FreeCAD.closeDocument(doc.Name)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        TDGEN.SetBool("PageRendererVg", had)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
