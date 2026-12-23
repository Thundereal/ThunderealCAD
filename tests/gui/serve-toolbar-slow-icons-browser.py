# SPDX-License-Identifier: LGPL-2.1-or-later
"""A tool bar button in a browser gets its icon however late it comes.

Register 948. The page gave an icon ten seconds. One that took longer, from a
desktop busy with a load or over a slow line, was dropped when it came, and
the button showed its text until its bar was built anew: 17 to 48 of 66
buttons on a loaded box.

Claims, the answers held back in the page (scripts/toolbar-icons-drive.js):
  - every answer 20 s late: the buttons show their texts meanwhile and their
    icons once those come, each asked for once;
  - the first answer for each icon lost: it is asked for again, and the
    buttons get their icons.

Needs the built viewer (build/wasm/fcviewer.html; `cmake --build
build/wasm`), node, a puppeteer-core install named by PUPPETEER_PATH, and
a Chrome named by CHROME. Skips rather than fails when any is missing.
"""
import functools
import http.server
import json as jsonlib
import os
import runpy
import subprocess
from freecad import hiddenprocess
import threading
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

import wsclient
from wsclient import free_port

# Who the browser is: the holder of an invitation issued to its name
# (docs/TransactionLogJournal.md sec 30.6 U4, U6)
TOKEN = "toolbar-icons-invite"
CLIENT = "toolbar-icons"

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WASM = os.path.join(REPO, "build", "wasm")
DRIVER = os.path.join(REPO, "scripts", "toolbar-icons-drive.js")
READINGS = os.path.join(OUT, "drive-result.json")
LOG = os.path.join(OUT, "drive.log")
RUN_WAIT_S = 260

state = {"done": False, "error": None, "thread": None, "t0": 0.0, "httpd": None}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def drive(url):
    """The browsers, off the GUI thread; the log is a file, as node buffers
    its output to a pipe"""
    try:
        # Chrome's libraries where the system has not all of them, as in the
        # other browser rows
        env = dict(os.environ)
        env["LD_LIBRARY_PATH"] = (os.path.join(REPO, ".conda", "freecad", "lib")
                                  + os.pathsep + env.get("LD_LIBRARY_PATH", ""))
        with open(LOG, "w", encoding="utf-8") as log:
            proc = hiddenprocess.Popen(["node", DRIVER, url, READINGS], stdout=log,
                                       stderr=subprocess.STDOUT, env=env)
            proc.wait()
        if proc.returncode != 0:
            state["error"] = "node exited %d" % proc.returncode
    except Exception:
        state["error"] = traceback.format_exc()


def missing():
    """Why the row cannot run here, or None"""
    if not os.path.exists(os.path.join(WASM, "fcviewer.html")):
        return "no built viewer at %s (cmake --build build/wasm)" % WASM
    if not os.path.exists(os.path.join(WASM, "web", "inspector.js")):
        return "no DOM bundle at %s/web (the bars are drawn by it)" % WASM
    for name in ("PUPPETEER_PATH", "CHROME"):
        if not os.environ.get(name):
            return name + " is unset"
    return None


def build():
    try:
        why = missing()
        if why:
            note("SKIP " + why)
            finish()
            return
        source = os.path.join(REPO, "scripts", "wasm-viewer-source.py")
        stale = runpy.run_path(source)["stale"](WASM)
        if stale:
            note(stale)
            finish()
            return
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetInt("RenderCache", 3)
        FreeCADGui.activateWorkbench("PartWorkbench")
        doc = FreeCAD.newDocument("SlowIcons", hidden=True)
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        port = free_port()
        if not check("the document is served headless", FreeCADGui.serveDocument(doc, port)):
            finish()
            return
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=WASM)
        page_port = free_port()
        state["httpd"] = http.server.ThreadingHTTPServer(("127.0.0.1", page_port), handler)
        threading.Thread(target=state["httpd"].serve_forever, daemon=True).start()
        FreeCADGui.serveSetGrants(wsclient.invitation(TOKEN, CLIENT))
        url = ("http://127.0.0.1:%d/fcviewer.html?scene=http://127.0.0.1:%d&token=%s&client=%s"
               % (page_port, port, TOKEN, CLIENT))
        state["thread"] = threading.Thread(target=drive, args=(url,), daemon=True)
        state["t0"] = time.monotonic()
        state["thread"].start()
        QtCore.QTimer.singleShot(100, poll)
    except Exception:
        note("ABORT build:\n" + traceback.format_exc())
        finish()


def poll():
    if state["thread"].is_alive():
        if time.monotonic() - state["t0"] < RUN_WAIT_S:
            QtCore.QTimer.singleShot(100, poll)
            return
        state["error"] = "still running after %d s" % RUN_WAIT_S
    try:
        verdict()
    except Exception:
        note("ABORT verdict:\n" + traceback.format_exc())
    finish()


def verdict():
    out = {}
    if os.path.exists(READINGS):
        with open(READINGS, encoding="utf-8") as f:
            out = jsonlib.load(f)
    error = state["error"] or out.get("error")
    if not check("the browsers ran without error", not error, error or ""):
        return
    late, silent = out["late"], out["silent"]
    note("INFO late: %s" % jsonlib.dumps(late))
    note("INFO silent: %s" % jsonlib.dumps(silent))
    buttons = late["end"]["buttons"]
    check("the bars are drawn before their icons are there",
          buttons > 10 and late["first"]["icons"] == 0, late["first"])
    check("after ten seconds without them the buttons show their texts",
          late["end"]["mostTexts"] == buttons and late["end"]["textsMs"] > 8000,
          "%d of %d, %s ms after the bars" % (late["end"]["mostTexts"], buttons,
                                              late["end"]["textsMs"]))
    check("and their icons once those come",
          late["end"]["icons"] >= 0.8 * late["end"]["buttons"], late["end"])
    check("each asked for once", late["end"]["asks"] == 1, late["end"]["asks"])
    check("an icon whose answer was lost is asked for again", silent["end"]["asks"] == 2,
          silent["end"]["asks"])
    check("and the buttons get their icons",
          silent["end"]["icons"] >= 0.8 * silent["end"]["buttons"], silent["end"])


def finish():
    if state["done"]:
        return
    state["done"] = True
    if state["httpd"]:
        state["httpd"].shutdown()
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


# Deferred: a script handed to FreeCAD runs before the event loop is up.
QtCore.QTimer.singleShot(1500, build)
