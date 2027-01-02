"""A number and a formula typed into a sheet in a browser page go by the
program's number setting (register 1730): the browser half of
tests/gui/serve-formulas-by-the-number-setting.py, which types through a
socket. What no socket client can check is the page (web/src/sheet.tsx).

A sheet whose A1 is 7, served to alice; the program is in German, a comma its
decimal sign. Chrome drives her page through scripts/sheet-typed-drive.js:

  - 1.5 typed into A1 is refused: the text stays in the cell's editor, the page
    says what to write, and A1 is 7 still; Esc gives it up, and nothing is said;
  - 1,5 is taken, shown as 1,50 and stored as 1.5;
  - =min(A1 * 2; 2,75) is taken, its value shown as 2,75, stored with points;
    opened again it is shown as it was typed, and Enter leaves it as it is.

refused.png and taken.png in the test's directory are the page then. Needs the
built viewer (build/wasm/fcviewer.html), node, PUPPETEER_PATH and CHROME;
skips rather than fails when any is missing.
"""
import functools
import http.server
import json
import os
import runpy
import subprocess
from freecad import hiddenprocess
import tempfile
import threading
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

import wsclient
from wsclient import free_port

# The platform's backend, as a user gets it: Direct3D 11 on Windows, Metal
# on macOS, OpenGL elsewhere (RenderParams::engineType, docs/Testing.md).
ENGINE = "Default"

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WASM = os.path.join(REPO, "build", "wasm")
DRIVER = os.path.join(REPO, "scripts", "sheet-typed-drive.js")
DOC = "SheetTyped"
TOKEN = "sheet-browser-alice"
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
DOCP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")

state = {"done": False}


_MADE_TEMP = []


def viewer_stale():
    """The one FAIL line when the viewer in build/wasm was built from other
    sources than the tree's (scripts/wasm-viewer-source.py), else None"""
    path = os.path.join(REPO, "scripts", "wasm-viewer-source.py")
    return runpy.run_path(path)["stale"](WASM)


def made_temp(*args, **kwargs):
    """tempfile.mkdtemp(), the folder removed as the script finishes
    (remove_made_temp()): left in the run's temporary folder otherwise, by
    every run that drives the browser (the mini's browser run, 2026-11-30)"""
    path = tempfile.mkdtemp(*args, **kwargs)
    _MADE_TEMP.append(path)
    return path


def remove_made_temp():
    import shutil

    for path in _MADE_TEMP:
        shutil.rmtree(path, ignore_errors=True)
    del _MADE_TEMP[:]


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def skip(why):
    note("SKIP " + why)
    finish()


def contents(cell):
    return FreeCAD.getDocument(DOC).getObject("Sheet").getContents(cell)


class Run(threading.Thread):
    """The browser, driven from off the GUI thread"""

    def __init__(self, url):
        super().__init__(daemon=True)
        self.url = url
        self.code = None
        self.log_path = os.path.join(OUT, "drive.log")

    def run(self):
        env = dict(os.environ)
        env["LD_LIBRARY_PATH"] = (os.path.join(REPO, ".conda", "freecad", "lib")
                                  + os.pathsep + env.get("LD_LIBRARY_PATH", ""))
        with open(self.log_path, "w", encoding="utf-8") as log:
            proc = hiddenprocess.Popen(["node", DRIVER, self.url, OUT, "90000"],
                                       stdout=log, stderr=subprocess.STDOUT, env=env)
            proc.wait()
        self.code = proc.returncode

    def report(self):
        try:
            with open(self.log_path, encoding="utf-8") as f:
                for line in f:
                    if line.startswith("REPORT "):
                        return json.loads(line[len("REPORT "):])
        except Exception:
            pass
        return {}

    def tail(self, lines=25):
        try:
            with open(self.log_path, encoding="utf-8") as f:
                return "".join(f.readlines()[-lines:])
        except OSError:
            return "(no driver log)"


def serve_viewer():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=WASM)
    handler.log_message = lambda *a, **k: None
    port = free_port()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state["httpd"] = server
    return port


def build():
    try:
        if not os.path.exists(os.path.join(WASM, "fcviewer.html")):
            return skip("no built viewer at %s (ninja -C build/wasm)" % WASM)
        stale = viewer_stale()
        if stale:
            note(stale)
            finish()
            return
        if not os.environ.get("PUPPETEER_PATH"):
            return skip("PUPPETEER_PATH is unset (a puppeteer-core install)")
        if not os.environ.get("CHROME"):
            return skip("CHROME is unset (a Chrome executable)")
        state["log"] = DOCP.GetInt("TransactionLog", 2)
        DOCP.SetInt("TransactionLog", 2)
        DOCP.SetInt("AutoSaveTimeout", 0)
        general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
        general.SetString("Language", "German")
        general.SetInt("UseLocaleFormatting", 1)
        VIEW.SetBool("PerViewEdit", True)
        VIEW.SetInt("RenderCache", 3)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString(
            "Type", ENGINE)
        doc = FreeCAD.newDocument(DOC)
        doc.addObject("Part::Box", "Box")
        doc.addObject("Spreadsheet::Sheet", "Sheet").set("A1", "7")
        doc.recompute()
        doc.UndoMode = 1
        doc.saveAs(os.path.join(made_temp(prefix="fc-sheet-browser-"), "p.TStd"))
        doc.clearUndos()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        port = free_port()
        if not check("the document is served", FreeCADGui.serveDocument(doc, port)):
            return finish()
        FreeCADGui.serveSetGrants(wsclient.invitation(TOKEN, "alice"))
        state["port"] = port
        state["http"] = serve_viewer()
        url = ("http://127.0.0.1:%d/fcviewer.html?scene=http://127.0.0.1:%d&doc=%s"
               "&token=%s&client=alice&sheet" % (state["http"], port, DOC, TOKEN))
        run = Run(url)
        state["run"] = run
        state["t0"] = time.time()
        run.start()
        QtCore.QTimer.singleShot(100, poll)
    except Exception:
        note("FAIL build:\n" + traceback.format_exc())
        finish()


def poll():
    run = state["run"]
    if run.is_alive():
        if time.time() - state["t0"] > 400:
            check("the browser run finished", False)
            note(run.tail())
            return finish()
        QtCore.QTimer.singleShot(100, poll)
        return
    QtCore.QTimer.singleShot(1000, verify)


def verify():
    run = state["run"]
    r = run.report()
    note("  report %s" % json.dumps(r))
    check("her page shows the sheet", (r.get("before") or {}).get("text") == "7", r.get("before"))
    refused = r.get("refused") or {}
    check("1.5 stays in the cell's editor", refused.get("typed") == "1.5", refused)
    check("the page says what to write, and how it stays a text",
          "1,5" in refused.get("says", "") and len(refused["says"]) > 30, refused.get("says"))
    given_up = r.get("givenUp") or {}
    check("Esc gives it up: the cell is as it was, and nothing is said",
          given_up.get("text") == "7" and not given_up.get("says"), given_up)
    check("1,5 is taken", (r.get("taken") or {}).get("text") == "1,50", r.get("taken"))
    check("and nothing is said", not (r.get("taken") or {}).get("says"), r.get("taken"))
    check("it is stored with a point", contents("A1") == "1.5", contents("A1"))
    typing = r.get("typing") or {}
    check("while a formula is typed its value is shown by the setting, or none is",
          typing.get("preview") in ("", "= 2,75"), typing)
    check("the formula's value is shown by the setting",
          (r.get("formula") or {}).get("text") == "2,75", r.get("formula"))
    again = r.get("again") or {}
    check("opened again it is as it was typed", again.get("typed") == "=min(A1 * 2; 2,75)", again)
    check("it is stored with points", contents("A2") == "=min(A1 * 2, 2.75)", contents("A2"))
    check("the driver ran every step", run.code == 0, run.code)
    if run.code != 0:
        note("---- driver log")
        note(run.tail())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    # Stop serving before the documents close: the listener and every
    # client's connection go now, not at the exit (FreeCADGui.serveStop; a
    # stopServing() named here before was no function, and its
    # AttributeError was swallowed, 2026-11-30).
    FreeCADGui.serveStop()
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    if "log" in state:
        DOCP.SetInt("TransactionLog", state["log"])
    VIEW.RemBool("PerViewEdit")
    remove_made_temp()
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, build)
