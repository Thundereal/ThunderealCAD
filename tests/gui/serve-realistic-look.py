"""A served page takes the look of the realistic shading too (1655).

A page has no shading type: it sets Render_PBR, and what it shows are the
settings of the served view, which no 3D view holds.

Claims, by a client that sets and reads them over the wire:
  - Render_PBR switched on brings the look, every value of it but the one the
    client had set before;
  - switched off, the settings are those of before, and so is the client's;
  - the host's own 3D view is not touched.
"""

import json
import os
import threading
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

import wsclient
from wsclient import WS, free_port

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))

LOOK = {
    "Render_PBREnvIntensity": 1.11,
    "Render_PBREnvBackgroundBrightness": 1.0,
    "Render_PBREnvBlur": 0.6,
    "Render_Light": True,
    "Render_LightIntensity": 0.9,
    "Render_AO": True,
    "Render_TemporalAccum": True,
    "Render_EdgeLines": False,
    "Render_PlainPartLook": True,
}
OWN = "Render_PBREnvBlur"
state = {"client": None, "end": 0.0, "view": None, "was": None}


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return good


def same(a, b):
    return abs(a - b) < 1e-5 if isinstance(b, float) else a == b


class Client(threading.Thread):
    def __init__(self, port):
        super().__init__(daemon=True)
        self.port = port
        self.error = None
        self.r = {}

    def run(self):
        try:
            self.talk()
        except Exception:
            self.error = traceback.format_exc()

    def ask(self, **req):
        self.count = getattr(self, "count", 0) + 1
        raw = self.ws.op(json.dumps(dict(req, id=self.count)))
        return json.loads(raw.decode("utf-8")) if raw else {}

    def put(self, name, value):
        reply = self.ask(op="setProperty", target="view3d", name=name, value=value)
        self.ws.drain(0.3)
        return reply

    def values(self):
        reply = self.ask(op="getProperties", subject="view3d")
        return {p["name"]: p.get("value") for p in reply.get("props", [])}

    def talk(self):
        self.ws = WS(self.port)
        self.ws.hello("serve-realistic-look")
        self.r["snapshot"] = self.ws.next_binary(20.0) is not None
        self.ws.drain(0.5)
        self.r["start"] = self.values()
        self.r["own"] = self.put(OWN, 0.1)
        self.r["on"] = self.put("Render_PBR", True)
        self.r["look"] = self.values()
        self.put("Render_PBR", False)
        self.r["after"] = self.values()


def report(client):
    r = client.r
    if client.error:
        note("FAIL the client ran\n" + client.error)
    check("the client was let in and may write", r.get("own", {}).get("ok"), r.get("own"))
    start, look, after = (r.get(k) or {} for k in ("start", "look", "after"))
    missing = [n for n in LOOK if n not in start]
    if not check("the page has the settings", not missing, missing):
        return
    for name, value in LOOK.items():
        if name != OWN:
            check("the look's %s" % name, same(look[name], value), look[name])
    check("the page's own value stays", same(look[OWN], 0.1), look[OWN])
    changed = {n: (start[n], after[n]) for n in LOOK if n != OWN and after[n] != start[n]}
    check("switched off, the settings are those of before", not changed, changed)
    check("and the page's own value", same(after[OWN], 0.1), after[OWN])
    now = {n: getattr(state["view"], n) for n in LOOK}
    check("the host's view is as it was", now == state["was"], now)


def finish():
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


def wait():
    client = state["client"]
    if client.is_alive() and time.monotonic() < state["end"]:
        QtCore.QTimer.singleShot(200, wait)
        return
    try:
        check("the client ended", not client.is_alive())
        report(client)
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    finish()


def start():
    try:
        doc = App.newDocument("ServeLook")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        view = state["view"] = Gui.ActiveDocument.ActiveView
        state["was"] = {n: getattr(view, n) for n in LOOK}
        port = free_port()
        Gui.serveDocument(doc, port)
        state["client"] = Client(port)
        state["end"] = time.monotonic() + 60
        state["client"].start()
        QtCore.QTimer.singleShot(200, wait)
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
        finish()


QtCore.QTimer.singleShot(1500, start)
