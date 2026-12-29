"""The status bar's padlock when the sandbox is switched on and cannot start.

The sandbox is switched on from the first start, so a user without its
runtime had formulas run in the program's own process, and with a runtime
that does not start the padlock stayed shut over them. Claims:
  - a runtime that is there but broken: the padlock is shut before a formula
    asks for it, and open after the first one ran, with the reason in its
    tooltip; the formula has its result;
  - the tooltip is brought up to date as it is asked for, also once the pointer was over the
    model (1414: Gui::ToolTip's filter, there from the first preselection on, showed the text
    there was);
  - the Report view says once that formulas run without the sandbox;
  - no runtime there at all: a click on the padlock offers the install
    though the sandbox is switched on; No leaves everything as it was.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
SANDBOX = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Expression/Sandbox")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def padlock():
    bar = FreeCADGui.getMainWindow().statusBar()
    for button in bar.findChildren(QtWidgets.QToolButton):
        if button.metaObject().className().endswith("SandboxIndicator"):
            return button
    return None


def shows(button, name):
    """Whether the button has that icon, by its pixels."""
    size = QtCore.QSize(24, 24)
    a = button.icon().pixmap(size).toImage()
    b = QtGui.QIcon(":/icons/" + name).pixmap(size).toImage()
    return not a.isNull() and a == b


def reported():
    text = ""
    for view in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTextEdit):
        if "Report" in view.objectName() or "Report" in view.metaObject().className():
            text += view.toPlainText()
    return text


def use(folder):
    SANDBOX.SetString("PyodideDir", folder)
    FreeCAD.ExpressionSandbox.reset()


def run():
    info = FreeCAD.ExpressionSandbox.imageInfo()
    if not info["host"] or info["runtime"] != "pyodide":
        note("SKIP this build has no pyodide host")
        return
    button = padlock()
    if not check("the padlock is in the status bar", button is not None):
        return
    doc = FreeCAD.newDocument("Padlock")
    obj = doc.addObject("App::FeaturePython", "Owner")
    pump(0.5)

    broken = os.path.join(OUT, "broken")
    os.makedirs(broken, exist_ok=True)
    for name in ("pyodide.js", "pyodide.asm.wasm", "package.json"):
        with open(os.path.join(broken, name), "w") as f:
            f.write("{}")
    wheel = info["image"]
    if not os.path.isfile(wheel):
        note("SKIP no guest wheel on this box")
        return
    SANDBOX.SetString("PyodideWheel", wheel)
    use(broken)
    SANDBOX.SetBool("Evaluate", False)
    SANDBOX.SetBool("Evaluate", True)
    pump(0.2)
    check("before any formula it is shut", shows(button, "expression-sandbox-on.svg"))
    values = [FreeCAD.ExpressionSandbox.evaluate(obj, "%d + 1" % n) for n in range(3)]
    pump(0.5)
    check("the formulas have their results", values == [1, 2, 3], values)
    check("after them it is open", shows(button, "expression-sandbox-off.svg"))
    button.grab().save(os.path.join(OUT, "padlock.png"))
    QtWidgets.QApplication.sendEvent(
        button,
        QtGui.QHelpEvent(
            QtCore.QEvent.ToolTip, QtCore.QPoint(2, 2), button.mapToGlobal(QtCore.QPoint(2, 2))
        ),
    )
    check("its tooltip says so", "cannot be used" in button.toolTip(), button.toolTip()[:200])
    FreeCADGui.Selection.setPreselection(obj)
    pump(0.2)
    FreeCADGui.Selection.clearPreselection()
    button.setToolTip("of before")
    QtWidgets.QApplication.sendEvent(
        button,
        QtGui.QHelpEvent(
            QtCore.QEvent.ToolTip, QtCore.QPoint(2, 2), button.mapToGlobal(QtCore.QPoint(2, 2))
        ),
    )
    check("once the pointer was over the model it is brought up to date still",
          "cannot be used" in button.toolTip(), button.toolTip()[:200])
    said = reported().count("Formulas run without the sandbox")
    check("the Report view says it once", said == 1, said)

    use(os.path.join(OUT, "nothing"))
    FreeCAD.ExpressionSandbox.evaluate(obj, "1 + 1")
    seen = []

    def answer():
        box = QtWidgets.QApplication.activeModalWidget()
        if isinstance(box, QtWidgets.QMessageBox):
            seen.append(box.text())
            no = box.button(QtWidgets.QMessageBox.No)
            (no or box.buttons()[0]).click()

    QtCore.QTimer.singleShot(500, answer)
    button.click()
    pump(0.5)
    check("a click offers the install", bool(seen) and "Download it now" in seen[0], seen)
    check("No leaves it switched on", SANDBOX.GetBool("Evaluate", False))
    check("and said nothing more", reported().count("Formulas run without the sandbox") == 1)
    FreeCAD.closeDocument(doc.Name)


def main():
    try:
        run()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, main)
