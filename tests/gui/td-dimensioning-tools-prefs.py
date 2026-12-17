"""TechDraw's Dimensions preferences page: the Dimension tool's two
settings (register 541, upstream 26.3's combos).

- "Dimensioning tools on the toolbar" shows Single tool for the default
  (Single on, Separated off: one button holding them all, register 596), and
  Separated tools when only that one is on; "Insert Dimension on a circle or arc" shows Auto for the
  default (Dimensioning Diameter and Radius both on).
- Single tool and Radius chosen, OK: Single on, Separated off, Diameter off,
  Radius on.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GRP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/dimensioning")
KEYS = ("SingleDimensioningTool", "SeparatedDimensioningTools", "DimensioningDiameter",
        "DimensioningRadius")


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def combos(dialog):
    """the TechDraw Dimensions page's: the Sketcher's page has a combo of the
    same name"""
    page = next((w for w in dialog.findChildren(QtWidgets.QWidget)
                 if w.metaObject().className() == "TechDrawGui::DlgPrefsTechDrawDimensionsImp"),
                None)
    if page is None:
        return None, None
    return (page.findChild(QtWidgets.QComboBox, "dimensioningMode"),
            page.findChild(QtWidgets.QComboBox, "radiusDiameterMode"))


def in_dialog(act):
    """the preferences opened at TechDraw, act(dialog) run once they are up,
    closed with OK"""
    state = {}

    def sweep():
        box = QtWidgets.QApplication.activeModalWidget()
        if isinstance(box, QtWidgets.QMessageBox):
            note("INFO a box: %s" % box.text())
            box.reject()

    sweeper = QtCore.QTimer()
    sweeper.timeout.connect(sweep)
    sweeper.start(400)

    def press():
        dialog = QtWidgets.QApplication.activeModalWidget()
        if dialog is None or isinstance(dialog, QtWidgets.QMessageBox):
            state["error"] = "no preferences dialog"
            return
        try:
            state["result"] = act(dialog)
        except Exception:
            state["error"] = traceback.format_exc().replace("\n", " | ")
        dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok).click()

    QtCore.QTimer.singleShot(2500, press)
    FreeCADGui.showPreferences("TechDraw")
    sweeper.stop()
    return state


def shown(dialog):
    tools, circles = combos(dialog)
    return (tools.currentText() if tools else None, circles.currentText() if circles else None,
            [tools.itemText(i) for i in range(tools.count())] if tools else None)


def run():
    had = {k: (k in GRP.GetBools(), GRP.GetBool(k)) for k in KEYS}
    try:
        import TechDrawGui  # noqa: F401
        for k in KEYS:
            GRP.RemBool(k)
        state = in_dialog(shown)
        tools, circles, items = state.get("result", (None, None, None))
        # register 596: the single tool alone by default, one button holding them all
        check("the defaults: Single tool, Auto", (tools, circles) == ("Single tool", "Auto"),
              (tools, circles, state.get("error")))
        check("the toolbar's three choices", items == ["Single tool", "Separated tools", "Both"],
              items)

        GRP.SetBool("SingleDimensioningTool", False)
        GRP.SetBool("SeparatedDimensioningTools", True)
        GRP.SetBool("DimensioningDiameter", True)
        GRP.SetBool("DimensioningRadius", False)
        state = in_dialog(shown)
        tools, circles, _ = state.get("result", (None, None, None))
        check("separate buttons only, diameter only: Separated tools, Diameter",
              (tools, circles) == ("Separated tools", "Diameter"),
              (tools, circles, state.get("error")))

        def choose(dialog):
            t, c = combos(dialog)
            t.setCurrentIndex(0)
            c.setCurrentIndex(2)
            return True
        state = in_dialog(choose)
        got = tuple(GRP.GetBool(k) for k in KEYS)
        check("Single tool and Radius chosen, OK: Single on, Separated off, Diameter off, "
              "Radius on", got == (True, False, False, True), (got, state.get("error")))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for k, (present, value) in had.items():
            if present:
                GRP.SetBool(k, value)
            else:
                GRP.RemBool(k)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
