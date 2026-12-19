"""On Linux the render engine runs on Vulkan by default, and steps down to
OpenGL by itself where Vulkan would be worse or cannot run.

Vulkan is the Linux default because its frame reaches the 3D view by
direct sharing (docs/DeviceAdoption.md section 16): the view's GL samples
the texture bgfx drew, with no copy and no wait. Without the sharing the
frame has to be copied, which costs a wait or two frames of latency, and
a Vulkan the user did not choose is then not worth having. So:

  - a Vulkan chosen by DEFAULT becomes OpenGL at startup where the view's
    GL cannot import its frames (no GL_EXT_memory_object_fd /
    GL_EXT_semaphore_fd, another GPU, an export or import that fails),
    or where Vulkan does not come up at all;
  - a Vulkan the user NAMED in the preferences stays Vulkan, on the copy
    route where it cannot share, and becomes OpenGL only if it does not
    come up;
  - a step down is said in one console line and nothing else: no dialog.

The case comes from GT_VK_CASE, set by the row:

  default    nothing named. With the extensions: Vulkan on the shared
             route and no line -- unless the one line says GL runs on
             another GPU. Without them: OpenGL and one line naming them.
  novulkan   nothing named, and no Vulkan driver (the row points the
             loader at a file that does not exist): OpenGL and one line
             saying Vulkan did not come up -- or, where the view's GL has
             no sharing extensions, the line saying that, which is
             checked first and spares the attempt.
  named      "bgfx - Vulkan" named, sharing switched off
             (FC_BGFX_READBACK_SHARE=0): Vulkan on the copy route, no
             line.
  named-gl   "bgfx - OpenGL" named: OpenGL, no line.

The named cases start from a profile that names the backend (the row's
GT_SEED_CFG), as a user's saved choice reaches the start.

Which backend drew is read from the device the capture sidecar records
(saveRenderDump), which names the backend that runs, not the one asked
for; the route from the readback composite's own report.
"""
import json
import ctypes
import os
import re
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
CASE = os.environ.get("GT_VK_CASE", "default")
NAMED = {"named": "bgfx - Vulkan", "named-gl": "bgfx - OpenGL"}.get(CASE)

if not NAMED:
    FreeCAD.ParamGet(RENDER).RemString("Type")
FreeCAD.ParamGet(VIEW).SetInt("RenderCache", 3)
FreeCAD.ParamGet(RENDER).SetBool("DebugTiming", True)
for off in ("ShowAxisCross", "ShowNaviCube", "CornerCoordSystem", "ShowFPS"):
    FreeCAD.ParamGet(VIEW).SetBool(off, False)


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def gl_widget():
    best = None
    for w in FreeCADGui.getMainWindow().findChildren(QtOpenGLWidgets.QOpenGLWidget):
        if w.isVisible() and (best is None or w.width() * w.height() > best.width() * best.height()):
            best = w
    return best


def log_text():
    try:
        ctypes.CDLL(None).fflush(None)
    except Exception:
        pass
    try:
        with open(os.path.join(OUT, "run.log"), errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def device(view):
    path = os.path.join(OUT, "frame.png")
    view.saveRenderDump(path)
    try:
        with open(path + ".json") as f:
            return json.load(f).get("device", "")
    except (OSError, ValueError) as e:
        return "unreadable sidecar: %s" % e


def dialogs():
    app = QtWidgets.QApplication.instance()
    shown = [w for w in app.topLevelWidgets()
             if w.isVisible() and isinstance(w, (QtWidgets.QMessageBox, QtWidgets.QDialog))]
    if app.activeModalWidget() is not None and app.activeModalWidget() not in shown:
        shown.append(app.activeModalWidget())
    return [type(w).__name__ + ":" + (w.windowTitle() or "") for w in shown]


def run():
    if sys.platform != "linux":
        note("SKIP Vulkan is the default on Linux only")
        return
    typ = FreeCAD.ParamGet(RENDER).GetString("Type")
    note("INFO case %s, Type %r" % (CASE, typ))
    if NAMED and not check("0. the profile names the backend", typ == NAMED, typ):
        return
    doc = FreeCAD.newDocument("VulkanDefault")
    for i in range(20):
        b = doc.addObject("Part::Box", "Box")
        b.Placement.Base = FreeCAD.Vector((i % 5) * 15, (i // 5) * 15, 0)
    doc.recompute()
    view = FreeCADGui.ActiveDocument.ActiveView
    view.viewIsometric()
    view.fitAll()
    for _ in range(20):
        view.redraw()
        settle(0.05)
    settle(1.5)

    dev = device(view)
    text = log_text()
    lines = re.findall(r"render backend: Vulkan .*", text)
    routes = set(re.findall(r"render readback composite \(ms/frame\):.*\| route (\w+)", text))
    ctx = gl_widget().context()
    exts = all(ctx.hasExtension(e.encode())
               for e in ("GL_EXT_memory_object_fd", "GL_EXT_semaphore_fd"))
    note("INFO device %r; widget GL has the sharing extensions: %s" % (dev, exts))
    note("INFO console lines: %r; composite routes: %r" % (lines, sorted(routes)))
    on_vk = dev.startswith("Vulkan")
    on_gl = dev.startswith("OpenGL")

    if CASE == "default":
        if exts and not any("another GPU" in ln for ln in lines):
            check("1. nothing named, the view's GL can import: Vulkan draws", on_vk, dev)
            check("2. and its frame is shared, not copied", routes == {"shared"}, sorted(routes))
            check("3. and nothing is said", not lines, lines)
        else:
            check("1. nothing named, the view's GL cannot import: OpenGL draws", on_gl, dev)
            check("2. one console line says why", len(lines) == 1
                  and ("GL_EXT_semaphore_fd" in lines[0] or "another GPU" in lines[0]), lines)
    elif CASE == "novulkan":
        check("1. nothing named, no Vulkan driver: OpenGL draws", on_gl, dev)
        said = "did not come up" if exts else "GL_EXT_semaphore_fd"
        check("2. one console line says why (%s)" % said,
              len(lines) == 1 and said in lines[0], lines)
    elif CASE == "named":
        check("1. Vulkan named, sharing off: Vulkan still draws", on_vk, dev)
        check("2. its frame takes the copy route", routes == {"copy"}, sorted(routes))
        check("3. and nothing is said", not lines, lines)
    elif CASE == "named-gl":
        check("1. OpenGL named: OpenGL draws", on_gl, dev)
        check("2. and nothing is said", not lines, lines)
    else:
        check("0. a known case", False, CASE)
    check("9. no dialog on screen", not dialogs(), dialogs())
    FreeCAD.closeDocument(doc.Name)


def main():
    try:
        run()
    except Exception:
        note("FAIL exception: " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
