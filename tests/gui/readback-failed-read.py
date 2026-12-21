"""A picture whose read-back from the graphics card failed is an error, not a picture
(register 800).

A picture of the 3D view (saveImage) is read back from the graphics card. When
that copy fails -- the device lost, a command buffer in error -- the read used
to count as done with its buffer never written, and the picture was made of
whatever the buffer held: zeros, a black picture, saved as if it were the view.
Now bgfx says the read landed unwritten (bgfx::readbackLanded's written), the
picture's request ends with no picture, and saveImage raises an error that says
so; nothing falls back to the plain GL capture, which under the backend has no
model in it.

No test can lose the device: FC_BGFX_READBACK_FAIL_EVERY=1 has every polled
read answer as one whose copy failed. The route the platform picks, where the
screen is not read back and only the picture's own reads are polled.

Claims:
  - saveImage raises, its message the user's: "The picture could not be read back
    from the graphics card.";
  - no file is written;
  - a second picture says the same, and the view still draws (a redraw paints).
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6 import QtOpenGLWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RENDER = "User parameter:BaseApp/Preferences/View/Render"
VIEW = "User parameter:BaseApp/Preferences/View"
BACKEND = {"win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal"}.get(sys.platform,
                                                                    "bgfx - Vulkan")
MESSAGE = "The picture could not be read back from the graphics card."

FreeCAD.ParamGet(RENDER).SetString("Type", BACKEND)
FreeCAD.ParamGet(VIEW).SetInt("RenderCache", 3)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 5)


class Paints(QtCore.QObject):
    def __init__(self):
        super().__init__()
        self.count = 0

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Paint:
            self.count += 1
        return False


def picture(view, path):
    """saveImage, and what it raised (None when nothing)"""
    try:
        view.saveImage(path, 640, 480, "Current")
    except Exception as e:
        return str(e)
    return None


def run():
    try:
        if not check("every polled read is made to fail (FC_BGFX_READBACK_FAIL_EVERY=1)",
                     os.environ.get("FC_BGFX_READBACK_FAIL_EVERY") == "1"):
            return
        if FreeCAD.ParamGet(RENDER).GetString("Type") != BACKEND:
            note("FAIL the %s backend is not the view's" % BACKEND)
            return
        doc = FreeCAD.newDocument("FailedRead")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        view = FreeCADGui.getDocument(doc.Name).activeView()
        view.viewIsometric()
        view.fitAll()
        view.waitFrameComplete(20000)
        settle(1.0)
        widget = max((w for w in FreeCADGui.getMainWindow().findChildren(
            QtOpenGLWidgets.QOpenGLWidget) if w.isVisible()),
            key=lambda w: w.width() * w.height())
        paints = Paints()
        widget.installEventFilter(paints)
        for k in range(2):
            path = os.path.join(OUT, "failed%d.png" % k)
            said = picture(view, path)
            check("picture %d: saveImage raises an error" % k, said is not None, said)
            check("... its message the user's", said is not None and MESSAGE in said, said)
            check("... and no file is written", not os.path.exists(path),
                  path if os.path.exists(path) else "")
        before = paints.count
        view.redraw()
        settle(1.0)
        check("the view still draws: a redraw paints", paints.count > before,
              "%d paints" % (paints.count - before))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
