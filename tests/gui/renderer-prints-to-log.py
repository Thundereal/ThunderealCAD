"""The bgfx renderer prints nothing to the terminal on a plain start; its
narration is a log the "Renderer" level lets through.

The user's console (2026-12-10, register 345): each 3D view the renderer
set up wrote

    bgfx: view init 1164x778 msaa 4
    bgfx: blit cache create msaa 4 color 61 (isTex 1) depth 6 (isTex 1)

to the terminal FreeCAD was started from: raw printf()s, past the console,
the log file and the log levels alike. They now go through the console
under the "Renderer" log tag (src/Gui/Renderer/RenderLog.h): narration at
Log, silent by default; a lost effect or a fallback a warning.

A 3D view on bgfx - OpenGL (Metal on macOS), the report view logging on:
  - a plain start: nothing from the renderer on the process's stdout or
    stderr (the test's run.log, read after a flush), and no renderer
    line in the report view -- no Renderer warning on a plain start;
  - FreeCAD.setLogLevel('Renderer', 'Log') and a new view: its
    "bgfx: view init" in the report view, and still nothing on stdout.
"""
import ctypes
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = "User parameter:BaseApp/Preferences/View"
OUTPUT = "User parameter:BaseApp/Preferences/OutputWindow"
# macOS has OpenGL 2.1 alone, below what the renderer needs, and says so with a
# warning: right there, and not what this test asks about
BACKEND = {"darwin": "bgfx - Metal"}.get(sys.platform, "bgfx - OpenGL")
state = {"done": False, "saved": None}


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
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def c_runtime():
    """The C runtime whose streams the program's printf()s write to.

    Elsewhere, the process's own symbols. On Windows there is no such
    handle (ctypes.CDLL(None) raises): a module built with MSVC reaches
    stdio through the universal CRT's api set, which resolves to the one
    ucrtbase.dll of the process -- the renderer imports its printf and
    fflush from it, so its fflush(NULL) flushes the renderer's stdout."""
    if os.name == "nt":
        return ctypes.CDLL("api-ms-win-crt-stdio-l1-1-0")
    return ctypes.CDLL(None)


def same_runtime():
    """On Windows, that the fflush called is ucrtbase's, the renderer's"""
    address = lambda f: ctypes.cast(f, ctypes.c_void_p).value
    return address(c_runtime().fflush) == address(ctypes.CDLL("ucrtbase").fflush)


def terminal():
    """What the process wrote to its stdout and stderr so far: run.log,
    after C's buffers are flushed"""
    c_runtime().fflush(None)
    try:
        with open(os.path.join(OUT, "run.log"), encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def report():
    view = FreeCADGui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")
    return view.toPlainText() if view else ""


def renderer_lines(text):
    return [line.strip()[:120] for line in text.splitlines() if "bgfx" in line]


def a_view(tag):
    """A new document's 3D view of a box, drawn by the renderer"""
    doc = FreeCAD.newDocument("Log" + tag)
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    settle(1.0)
    view = FreeCADGui.ActiveDocument.ActiveView
    view.viewIsometric()
    view.fitAll()
    settle(3.0)
    return doc


def run():
    prefs = FreeCAD.ParamGet(VIEW)
    out = FreeCAD.ParamGet(OUTPUT)
    state["level"] = FreeCAD.getLogLevel("Renderer")
    state["saved"] = (prefs.GetInt("RenderCache", 0),
                      prefs.GetGroup("Render").GetString("Type", ""),
                      out.GetBool("checkLogging", False))
    try:
        prefs.SetInt("RenderCache", 3)
        prefs.GetGroup("Render").SetString("Type", BACKEND)
        out.SetBool("checkLogging", True)
        if os.name == "nt":
            check("the flush reaches the C runtime the renderer prints through",
                  same_runtime())
        before = len(terminal())
        doc = a_view("Plain")
        view = FreeCADGui.ActiveDocument.ActiveView
        kind = view.getRendererType() if hasattr(view, "getRendererType") else "?"
        note("INFO the view's renderer: %s; Renderer log level %s"
             % (kind, FreeCAD.getLogLevel("Renderer")))
        said = renderer_lines(terminal()[before:])
        check("a plain start: nothing from the renderer on the terminal", said == [], said[:4])
        shown = renderer_lines(report())
        check("a plain start: no Renderer warning in the report view", shown == [], shown[:4])
        FreeCAD.closeDocument(doc.Name)
        settle(0.5)

        FreeCAD.setLogLevel("Renderer", "Log")
        before = len(terminal())
        doc = a_view("Logged")
        shown = renderer_lines(report())
        check("the Renderer level at Log: the view's init in the report view",
              any("bgfx: view init" in line for line in shown), shown[:4])
        said = renderer_lines(terminal()[before:])
        check("the Renderer level at Log: still nothing on the terminal", said == [], said[:4])
        FreeCAD.closeDocument(doc.Name)
        settle(0.5)
    except Exception:
        note("ABORT " + traceback.format_exc().replace(chr(10), " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    if "level" in state:
        FreeCAD.setLogLevel("Renderer", state["level"])
    if state["saved"]:
        prefs = FreeCAD.ParamGet(VIEW)
        prefs.SetInt("RenderCache", state["saved"][0])
        prefs.GetGroup("Render").SetString("Type", state["saved"][1])
        FreeCAD.ParamGet(OUTPUT).SetBool("checkLogging", state["saved"][2])
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
