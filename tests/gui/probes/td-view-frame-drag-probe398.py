"""398 probe (local, not committed): what the user sees of a page after a
view is dragged by its frame -- the page viewport grabbed (the widget's own
grab, never the screen) before the drag, 0.3 / 1 / 3 s after it, and after
a recompute, with the scene's item counts and the views it holds. W398_VG=1
for the page layer (PageRendererVg on, read back into a raster viewport)."""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
    import shiboken6 as shiboken
except ImportError:
    from PySide2 import QtTest
    import shiboken2 as shiboken

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VG = os.environ.get("W398_VG") == "1"
TAG = "vg" if VG else "qt"
TDGEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
USER = 65536
BORDER = USER + 136


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.005)


def page_view():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if w.metaObject().className() == "TechDrawGui::QGVPage" and w.isVisible():
            return w
    return None


def owner(it):
    while it is not None:
        if it.data(0) == "QGIV":
            return it.data(1)
        it = it.parentItem()
    return None


def scene_state(gv):
    items = [it for it in gv.scene().items() if shiboken.isValid(it)]
    views = sorted({it.data(1) for it in items if it.data(0) == "QGIV"})
    return len(items), views


def shot(gv, name):
    port = gv.viewport()
    port.repaint()
    settle(0.2)
    img = port.grab().toImage()
    path = os.path.join(OUT, "398-%s-%s.png" % (TAG, name))
    img.save(path)
    n, views = scene_state(gv)
    note("SHOT %-22s | %d items, views %s | viewport %s %dx%d"
         % (name, n, views, port.metaObject().className(), img.width(), img.height()))


def run():
    try:
        if VG:
            TDGEN.SetBool("PageRendererVg", True)
            TDGEN.SetBool("PageRendererVgComposite", False)
            TDGEN.SetBool("PageRendererVgVerify", False)
        note("INFO layer %s" % ("page (vg)" if VG else "Qt"))
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1500, 950)
        doc = FreeCAD.newDocument("P398")
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Box")
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                     "A4_LandscapeTD.svg")
        page.Template = tmpl
        dvp = doc.addObject("TechDraw::DrawViewPart", "View")
        dvp.Source = [box]
        dvp.Direction = FreeCAD.Vector(0, 0, 1)
        dvp.X, dvp.Y = 100, 120
        page.addView(dvp)
        for i in range(3):
            dim = doc.addObject("TechDraw::DrawViewDimension", "Dim%d" % i)
            dim.Type = "Distance"
            dim.References2D = [(dvp, "Edge%d" % i)]
            page.addView(dim)
        doc.recompute()
        page.ViewObject.doubleClicked()
        settle(2.0)
        page.ViewObject.ShowFrames = True
        settle(1.5)
        gv = page_view()
        shot(gv, "1 before the drag")
        grips = []
        for it in gv.scene().items():
            if shiboken.isValid(it) and it.type() == BORDER and owner(it) == dvp.Name:
                grips.append(it.sceneBoundingRect())
        if not grips:
            note("ABORT no frame to drag by")
            return
        x0 = dvp.X.Value
        vp = gv.viewport()
        p = gv.mapFromScene(grips[0].center())
        QtTest.QTest.mouseMove(vp, p)
        settle(0.15)
        QtTest.QTest.mousePress(vp, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, p)
        settle(0.1)
        for i in range(1, 11):
            QtTest.QTest.mouseMove(vp, p + QtCore.QPoint(40, 25) * i / 10)
            settle(0.03)
        QtTest.QTest.mouseRelease(vp, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                                  p + QtCore.QPoint(40, 25))
        t = time.monotonic()
        note("INFO dragged: X %.1f -> %.1f, touched %s"
             % (x0, dvp.X.Value, [o.Name for o in doc.Objects if "Touched" in o.State]))
        settle(0.3)
        note("INFO the view after: in the document %s, on the page %s, Visibility %s/%s, "
             "X %.1f Y %.1f, selected %s, undo %s"
             % (doc.getObject("View") is not None, dvp in page.Views, dvp.Visibility,
                dvp.ViewObject.Visibility, dvp.X.Value, dvp.Y.Value,
                [(s.ObjectName, list(s.SubElementNames)) for s in
                 FreeCADGui.Selection.getSelectionEx()], doc.UndoNames[:3]))
        settle(max(0.0, 0.3 - (time.monotonic() - t)))
        shot(gv, "2 0.3 s after")
        settle(max(0.0, 1.0 - (time.monotonic() - t)))
        shot(gv, "3 1 s after")
        settle(max(0.0, 3.0 - (time.monotonic() - t)))
        shot(gv, "4 3 s after")
        doc.recompute()
        end = time.monotonic() + 20
        while time.monotonic() < end and dvp.waitingForResult():
            settle(0.05)
        settle(1.0)
        shot(gv, "5 after a recompute")
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


def watchdog():
    dlg = QtWidgets.QApplication.activeModalWidget()
    if dlg is not None:
        buttons = [b.text().replace("&", "") for b in dlg.findChildren(QtWidgets.QAbstractButton)]
        text = dlg.text()[:200] if hasattr(dlg, "text") else ""
        note("INFO a modal %s, buttons %s, says %r: closed"
             % (dlg.metaObject().className(), buttons[:6], text))
        dlg.reject() if hasattr(dlg, "reject") else dlg.close()


WATCH = QtCore.QTimer()
WATCH.setInterval(2000)
WATCH.timeout.connect(watchdog)
WATCH.start()
QtCore.QTimer.singleShot(2000, run)
