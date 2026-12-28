"""A 3D sketch's points are picked as far as its lines from a dense screen (1339).

The browser states its pick radius in the pixels of its own canvas, five CSS
pixels being ten of them on a screen of 2x. A 3D sketch multiplied that by the
client's ratio once more for its points -- and for its points only, whose reach
is reckoned on the screen, the lines being picked by a ray -- so that from such
a screen a point was taken ten CSS pixels off, before what lies nearer.

A client with a canvas of 2 pixels to the CSS pixel clicks, over a real socket,
beside a line of a 3D sketch in edit. Claims, in CSS pixels:
  - 4 off the line's middle the line is selected, 7 off nothing is;
  - 4 off its end, out along it, the end point is selected, 7 off nothing is.
"""
import json
import math
import os
import queue
import threading
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore

import wsclient
from wsclient import WS, free_port

clock = time.perf_counter
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ServeSketch3DReach"
OBJ = "Sketch3D"
EYE = (0.0, 0.0, 60.0)
QUAT = (0.0, 0.0, 0.0, 1.0)
HEIGHT_ANGLE = math.radians(45.0)
NEAR, FAR = 10.0, 200.0
RATIO = 2
VW, VH = 800 * RATIO, 600 * RATIO
# a line along X, clear of the origin and the axes
START, END = (-18.0, -9.0), (14.0, -9.0)
NOTHING = (5.0, 15.0)

state = {"doc": None, "client": None, "t0": clock(), "seen": {}}
requests = queue.Queue()


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pixel_of(x, y):
    """The client's pixel (top-left origin) showing world (x, y, 0)"""
    scale = (VH / 2.0) / (EYE[2] * math.tan(HEIGHT_ANGLE / 2.0))
    return (int(round(VW / 2.0 + (x - EYE[0]) * scale)),
            int(round(VH / 2.0 - 1.0 - (y - EYE[1]) * scale)))


class Client(threading.Thread):
    def __init__(self, port):
        super().__init__(daemon=True)
        self.port = port
        self.error = None
        self.reply = {}
        self.t = 1000

    def run(self):
        try:
            self.talk()
        except Exception:
            self.error = traceback.format_exc()

    def reading(self, tag):
        done = threading.Event()
        requests.put((tag, done))
        done.wait(10.0)

    def click(self, ws, px, py):
        for kind, wait in ((wsclient.MOVE, 0.2), (wsclient.PRESS, 0.1), (wsclient.RELEASE, 0.4)):
            self.t += 20
            ws.send(2, wsclient.input_frame(kind, px, py, time_ms=self.t))
            ws.drain(wait)

    def talk(self):
        ws = WS(self.port)
        ws.hello("serve-sketch3d-reach")
        ws.next_binary(20.0)
        ws.next_binary(0.5)
        ws.send(2, wsclient.camera_frame(EYE, QUAT, HEIGHT_ANGLE, NEAR, FAR, VW, VH,
                                         dpr=float(RATIO), pick_radius=5.0 * RATIO))
        ws.drain(0.5)
        raw = ws.op('{"id":1,"op":"edit","obj":"%s","mode":0}' % OBJ)
        self.reply = json.loads(raw.decode("utf-8")) if raw else {}
        ws.drain(1.0)
        middle = pixel_of((START[0] + END[0]) / 2.0, START[1])
        end = pixel_of(*END)
        for tag, at, way in (("line", middle, (0, -1)), ("end", end, (1, 0))):
            for off in (4, 7):
                self.click(ws, *pixel_of(*NOTHING))
                self.reading("before %s %d" % (tag, off))
                self.click(ws, at[0] + way[0] * off * RATIO, at[1] + way[1] * off * RATIO)
                self.reading("%s %d" % (tag, off))
        self.click(ws, *pixel_of(*NOTHING))
        ws.op('{"id":9,"op":"resetEdit"}')
        ws.drain(0.5)
        ws.close()


def build():
    try:
        view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        view.SetInt("RenderCache", 3)
        view.SetBool("ShowNaviCube", False)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString(
            "Type", "Default")
        doc = FreeCAD.newDocument(DOC, hidden=True)
        state["doc"] = doc
        sketch = doc.addObject("Sketcher::Sketch3DObject", OBJ)
        sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(START[0], START[1], 0),
                                            FreeCAD.Vector(END[0], END[1], 0)))
        doc.recompute()
        port = free_port()
        if not check("the document is served", FreeCADGui.serveDocument(doc, port)):
            finish()
            return
        state["client"] = Client(port)
        state["client"].start()
        QtCore.QTimer.singleShot(50, poll)
    except Exception:
        note("FAIL build | " + traceback.format_exc().replace("\n", " | "))
        finish()


def poll():
    try:
        while True:
            tag, done = requests.get_nowait()
            try:
                shown = state["doc"].getObject(OBJ).ViewObject
                state["seen"][tag] = [tuple(g) for g in shown.getSelection()[0]]
            finally:
                done.set()
    except queue.Empty:
        pass
    except Exception:
        note("FAIL reading | " + traceback.format_exc().replace("\n", " | "))
    if state["client"].is_alive() and clock() - state["t0"] < 120:
        QtCore.QTimer.singleShot(20, poll)
        return
    QtCore.QTimer.singleShot(300, verify)


def verify():
    client, seen = state["client"], state["seen"]
    check("the client ran without error, to its end", client.error is None and
          not client.is_alive(), client.error or "")
    check("the edit is entered", client.reply.get("ok") is True, client.reply)
    check("a click on nothing leaves nothing selected",
          all(seen.get("before %s %d" % (t, o)) == [] for t in ("line", "end") for o in (4, 7)),
          seen)
    check("4 off the line's middle the line is selected", seen.get("line 4") == [(0, 0)],
          seen.get("line 4"))
    check("7 off the line's middle nothing is", seen.get("line 7") == [], seen.get("line 7"))
    check("4 off its end the end point is selected", seen.get("end 4") == [(0, 2)],
          seen.get("end 4"))
    check("7 off its end nothing is", seen.get("end 7") == [], seen.get("end 7"))
    finish()


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, build)
