"""Zooming a sketch edit publishes nothing to a served client (register 474,
ShaderGrid.md sec 1 and 9).

The sketch grid was Coin geometry rebuilt on every zoom -- and on a pan of
more than a tenth of the view -- by a camera sensor: new line sets, a new
capture of the edit's overlay, so a new scene for every client at each
camera step (session 93 read 13 publishes for one Fit All). A grid drawn
per view from camera-free parameters changes nothing in the scene when the
camera moves.

The document served (render cache 3), one client connected; a sketch with
one line, in edit, an orthographic view looking down on it. The client
counts the scenes pushed to it while the host's view takes 20 zoom steps
(each 15% closer, then back out) and two pans:

  1. the control: with the grid hidden, the zoom steps push nothing;
  2. with the grid shown, they push nothing either;
  3. the instrument: a line added to the sketch afterwards is pushed.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout); registered in ctest by tests/gui/CMakeLists.txt.
"""
import os
import threading
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

from wsclient import WS, free_port

ENGINE = "Default"
clock = time.perf_counter

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SketchGridNoRepublish"
CLIENT_WAIT_S = 180
QUIET_S = 1.5

state = {"done": False, "t0": clock(), "want": None, "out": {}, "talked": False}
done_step = threading.Event()


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def ask(what, timeout=60.0):
    """from the client's thread: the host does `what`; wait for it"""
    done_step.clear()
    state["want"] = what
    if not done_step.wait(timeout):
        raise RuntimeError("the host did not do %s" % what)


def count(ws, seconds):
    """scenes pushed to ws within `seconds`"""
    n = 0
    end = clock() + seconds
    while clock() < end:
        if ws.next_binary(0.1) is not None:
            n += 1
    return n


def conversation(port):
    out = state["out"]
    try:
        ws = WS(port)
        ws.hello("grid-zoom")
        out["hello"] = ws.next_binary(10.0) is not None
        ws.drain(1.0)
        ask("edit")
        ws.drain(3.0)
        ask("zoom")
        out["zoom_hidden"] = count(ws, QUIET_S)
        ask("show")
        ws.drain(3.0)
        ask("zoom")
        out["zoom_shown"] = count(ws, QUIET_S)
        ask("line")
        out["line"] = count(ws, 3.0)
        ws.close()
    except Exception:
        out["error"] = traceback.format_exc()
    state["talked"] = True


def settle(ms):
    end = clock() + ms / 1000.0
    while clock() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def zoom_steps():
    """20 zoom steps and two pans, each drawn, the way an event loop turn
    takes a wheel step"""
    view = FreeCADGui.getDocument(DOC).activeView()
    cam = view.getCameraNode()
    pushes = state["out"].setdefault("steps", 0)
    for i in range(20):
        h = cam.height.getValue()
        cam.height.setValue(h * (0.85 if i < 10 else 1 / 0.85))
        view.redraw()
        settle(60)
    for dx in (40.0, -40.0):
        p = cam.position.getValue()
        cam.position.setValue(p[0] + dx, p[1], p[2])
        view.redraw()
        settle(60)
    state["out"]["steps"] = pushes + 22


def build():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetInt("RenderCache", 3)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString(
            "Type", ENGINE)
        import Part

        doc = FreeCAD.newDocument(DOC)
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(10, 0, 0)))
        doc.recompute()
        state["doc"], state["sk"] = doc, sk
        view = FreeCADGui.getDocument(DOC).activeView()
        view.setCameraType("Orthographic")
        view.viewTop()
        FreeCAD.ParamGet(
            "User parameter:BaseApp/Preferences/Mod/Sketcher/General").SetBool("ShowGrid", False)
        FreeCAD.ParamGet(
            "User parameter:BaseApp/Preferences/Mod/Sketcher/General").SetBool("GridAuto", True)
        port = free_port()
        if not check("the document is served", FreeCADGui.serveDocument(doc, port), port):
            finish()
            return
        threading.Thread(target=conversation, args=(port,), daemon=True).start()
        QtCore.QTimer.singleShot(50, poll)
    except Exception:
        note("ABORT build: " + traceback.format_exc().replace("\n", " | "))
        finish()


def poll():
    try:
        want, state["want"] = state["want"], None
        doc, sk = state.get("doc"), state.get("sk")
        if want == "edit":
            FreeCADGui.getDocument(DOC).setEdit(sk.Name)
            settle(1500)
            view = FreeCADGui.getDocument(DOC).activeView()
            view.getCameraNode().height.setValue(100)
            view.redraw()
            settle(500)
        elif want == "show":
            FreeCAD.ParamGet(
                "User parameter:BaseApp/Preferences/Mod/Sketcher/General").SetBool("ShowGrid", True)
            settle(500)
        elif want == "zoom":
            zoom_steps()
        elif want == "line":
            import Part

            sk.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 5, 0), FreeCAD.Vector(10, 5, 0)))
            doc.recompute()
            settle(300)
        if want:
            done_step.set()
    except Exception:
        note("ABORT poll: " + traceback.format_exc().replace("\n", " | "))
        finish()
        return
    if not state["talked"]:
        if clock() - state["t0"] > CLIENT_WAIT_S:
            check("the conversation finished", False)
            finish()
            return
        QtCore.QTimer.singleShot(20, poll)
        return
    verify()


def verify():
    out = state["out"]
    check("the conversation ran without error", "error" not in out, out.get("error", ""))
    note("INFO %r" % {k: v for k, v in out.items() if k != "error"})
    check("the client was handed the scene", out.get("hello") is True, out.get("hello"))
    check("the control: with the grid hidden, 20 zoom steps and 2 pans push nothing",
          out.get("zoom_hidden") == 0, out.get("zoom_hidden"))
    check("with the grid shown, 20 zoom steps and 2 pans push nothing",
          out.get("zoom_shown") == 0, out.get("zoom_shown"))
    check("the instrument: a line added to the sketch is pushed",
          (out.get("line") or 0) >= 1, out.get("line"))
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        gdoc = FreeCADGui.getDocument(DOC)
        if gdoc and gdoc.getInEdit():
            gdoc.resetEdit()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, build)
