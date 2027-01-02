# The text the About window copies names the geometry kernel the program runs
# on and says whether all functions of our own are in it (register 1713), in
# one line, the same as Part.kernelReport() and the log.
# gui-test: offscreen
# (the text goes through the system clipboard, and nothing here reads pixels)

import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide6 import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def copied():
    """The text the About window puts on the clipboard"""
    clipboard = QtWidgets.QApplication.clipboard()
    clipboard.setText("nothing yet")
    seen = []

    def press():
        about = QtWidgets.QApplication.activeModalWidget()
        button = about.findChild(QtWidgets.QPushButton, "copyButton") if about else None
        seen.append(button is not None)
        if button:
            button.click()
        if about:
            about.reject()

    QtCore.QTimer.singleShot(1000, press)
    FreeCADGui.runCommand("Std_About")
    check("the About window has its copy button", seen == [True], seen)
    return clipboard.text()


def main():
    try:
        text = copied()
        lines = [line for line in text.splitlines() if line.startswith("Kernel loaded: ")]
        check("one line says the kernel", len(lines) == 1, lines or text[:200])
        check(
            "it is what the kernel says of itself",
            lines == ["Kernel loaded: " + Part.kernelReport()["text"]],
            Part.kernelReport()["text"],
        )
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
