"""A number typed into a task panel in a browser page is read by the
program's own field (register 1736): the browser half of
tests/gui/serve-fields-typed.py, which types through a socket. What no
socket client can check is the page (web/src/widgets/field.tsx): that it
sends the text as typed, and shows what the field says of it.

A pad of length 15, served to alice. Chrome drives her page through
scripts/fields-typed-drive.js: she right-clicks the pad, takes "Edit",
and types into its length, the point being the decimal sign. Asserted:

  - 1,5 stays in the field, in red, with the sentence under it, and the
    pad is 15 still;
  - OK does not close the panel then;
  - 2 in is taken, stays as typed, as on the desktop, and the sentence is gone;
  - OK closes the panel, and the pad is 50.8 long.

refused.png in the test's directory is the page while 1,5 is refused. Needs
the built viewer (build/wasm/fcviewer.html), node, PUPPETEER_PATH and
CHROME; skips rather than fails when any is missing.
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
import Part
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
DRIVER = os.path.join(REPO, "scripts", "fields-typed-drive.js")
DOC = "FieldsTyped"
TOKEN = "fields-browser-alice"
V = FreeCAD.Vector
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


def pad(body, name, x0, length):
    """A 10 x 10 square at x0 on the body's XY plane, padded `length`"""
    sk = body.newObject("Sketcher::SketchObject", "Sketch" + name)
    sk.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
    sk.MapMode = "FlatFace"
    p = [V(x0, 0, 0), V(x0 + 10, 0, 0), V(x0 + 10, 10, 0), V(x0, 10, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]))
    feature = body.newObject("PartDesign::Pad", name)
    feature.Profile = sk
    feature.Length = length
    return feature


def length(name):
    return round(FreeCAD.getDocument(DOC).getObject(name).Length.Value, 3)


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
        general.SetString("Language", "English")
        general.SetInt("UseLocaleFormatting", 1)
        VIEW.SetBool("PerViewEdit", True)
        VIEW.SetInt("RenderCache", 3)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString(
            "Type", ENGINE)
        doc = FreeCAD.newDocument(DOC)
        pad(doc.addObject("PartDesign::Body", "BodyA"), "PadA", 0, 15)
        doc.recompute()
        doc.UndoMode = 1
        doc.saveAs(os.path.join(made_temp(prefix="fc-fields-browser-"), "p.TStd"))
        doc.clearUndos()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        port = free_port()
        if not check("the document is served", FreeCADGui.serveDocument(doc, port)):
            return finish()
        FreeCADGui.serveSetGrants(wsclient.invitation(TOKEN, "alice"))
        state["port"] = port
        state["http"] = serve_viewer()
        url = ("http://127.0.0.1:%d/fcviewer.html?scene=http://127.0.0.1:%d&doc=%s"
               "&token=%s&client=alice&panel" % (state["http"], port, DOC, TOKEN))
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
    refused = r.get("refused") or {}
    check("her page shows the pad's length", (r.get("before") or {}).get("text"), r.get("before"))
    check("1,5 stays as typed, in red", refused.get("text") == "1,5" and refused.get("red"),
          refused)
    check("the page says what to write", "1.5" in refused.get("says", ""), refused)
    check("the sentence is no wider than its field's place", refused.get("over", 99) < 0.5,
          refused.get("over"))
    after = r.get("afterOk") or {}
    check("OK leaves the panel open, the text and the sentence in it",
          r.get("okPressed") and after.get("text") == "1,5" and after.get("says"), after)
    inches = r.get("inches") or {}
    check("2 in is taken, and nothing is said any more",
          inches.get("text") == "2 in" and not inches.get("says")
          and not inches.get("red"), inches)
    check("OK closes the panel now", r.get("closed") is True, r.get("closed"))
    check("the pad is 2 in long", length("PadA") == 50.8, length("PadA"))
    check("nobody is left in edit", FreeCADGui.getDocument(DOC).getInEdit() is None)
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
