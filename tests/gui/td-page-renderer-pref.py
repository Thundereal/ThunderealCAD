"""The page renderer has its box in the preferences (register 629).

TechDraw > Advanced has "Draw Pages with the 3D Renderer" next to Round Line
Widths, on the TechDraw/General PageRendererVg setting. With a page open:
  - the box is there, unticked as the setting is (off by default), and its
    tooltip is the setting's user doc;
  - ticked, the setting is on and the open page is drawn by the renderer at
    once (its layer covers the page's items), the dialog still open;
  - unticked again, the setting is off and Qt draws the page again;
Composite and Verify (testing switches) have no box.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "PageRendererPref"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
KEYS = ("PageRendererVg", "PageRendererVgComposite", "PageRendererVgVerify")
APPLY = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
STATE = {}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = QtCore.QTime.currentTime().addMSecs(int(seconds * 1000))
    while QtCore.QTime.currentTime() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible():
            return v
    return None


def covered():
    """how many page items the renderer's layer took at the last paint: 0
    while Qt draws the page"""
    gv = page_view()
    if gv is None:
        return None
    gv.viewport().update()
    settle(1.5)
    n = gv.property("vgItemsCovered")
    return int(n) if n is not None else None


def make():
    import TechDrawGui  # noqa: F401
    # the renderer read back into a raster viewport, as the other page
    # renderer rows run it; the switch under test starts off
    GEN.SetBool("PageRendererVgComposite", False)
    GEN.SetBool("PageRendererVgVerify", False)
    GEN.SetBool("PageRendererVg", False)
    # a box ticked is stored at once, before OK ("apply at once")
    APPLY.SetBool("AutoApplyPreference", True)
    d = FreeCAD.newDocument(DOC)
    plate = d.addObject("Part::Feature", "Plate")
    plate.Shape = Part.makeBox(40, 20, 5)
    page = d.addObject("TechDraw::DrawPage", "Page")
    template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    v = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(v)
    v.Source = [plate]
    v.Direction = FreeCAD.Vector(0, 0, 1)
    v.ScaleType = "Custom"
    v.Scale = 2.0
    v.X, v.Y = 140.0, 110.0
    d.recompute()
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    FreeCADGui.getDocument(DOC).getObject("Page").show()
    settle(4.0)


def in_dialog(dialog):
    box = dialog.findChild(QtWidgets.QCheckBox, "cbPageRendererVg")
    if not check("TechDraw > Advanced has the page renderer's box", box is not None):
        return
    round_box = dialog.findChild(QtWidgets.QCheckBox, "cbRoundLineWidth")
    check("... named for what it does", box.text().replace("&", "")
          == "Draw Pages with the 3D Renderer", box.text())
    note("INFO tooltip: %s" % box.toolTip())
    check("... its tooltip says what it does and when to turn it off",
          "3D view's renderer" in box.toolTip() and "Turn it off" in box.toolTip(),
          box.toolTip()[:80])
    check("... next to Round Line Widths, in the same column",
          round_box is not None and abs(box.x() - round_box.x()) < 2
          and 0 < round_box.y() - box.y() < 3 * box.height(),
          (box.geometry(), round_box.geometry() if round_box else None))
    check("... unticked, as the setting is", not box.isChecked() and not GEN.GetBool(
        "PageRendererVg", False))
    check("Composite and Verify have no box",
          dialog.findChild(QtWidgets.QCheckBox, "cbPageRendererVgComposite") is None
          and dialog.findChild(QtWidgets.QCheckBox, "cbPageRendererVgVerify") is None)
    STATE["before"] = covered()
    box.setChecked(True)
    settle(0.8)
    check("ticked: the setting is on", GEN.GetBool("PageRendererVg", False))
    STATE["on"] = covered()
    box.setChecked(False)
    settle(0.8)
    check("unticked again: the setting is off", not GEN.GetBool("PageRendererVg", True))
    STATE["off"] = covered()


def run():
    try:
        make()
        got = {}

        def act():
            dialog = QtWidgets.QApplication.activeModalWidget()
            try:
                if dialog is None:
                    got["error"] = "no modal dialog"
                    return
                in_dialog(dialog)
            except Exception:
                got["error"] = traceback.format_exc().replace("\n", " | ")
            finally:
                if dialog is not None:
                    dialog.findChild(QtWidgets.QDialogButtonBox).button(
                        QtWidgets.QDialogButtonBox.Ok).click()

        QtCore.QTimer.singleShot(2500, act)
        FreeCADGui.showPreferences("TechDraw", 6)
        settle(1.0)
        if "error" in got:
            note("ABORT in the dialog: " + got["error"])
        check("before: Qt draws the open page", STATE.get("before") == 0, STATE.get("before"))
        check("ticked: the open page is drawn by the renderer at once",
              (STATE.get("on") or 0) > 0, STATE.get("on"))
        check("unticked again: Qt draws the page again", STATE.get("off") == 0,
              STATE.get("off"))
    except Exception:
        note("ABORT: " + traceback.format_exc().replace("\n", " | "))
    finally:
        for k in KEYS:
            GEN.RemBool(k)
        APPLY.RemBool("AutoApplyPreference")
        try:
            FreeCAD.closeDocument(DOC)
        except Exception:
            pass
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(1000, run)
