"""A command that waits in the program's own window is refused to a browser.

Register 926. TechDraw_Dimension's tool takes the picks, the placing click and
the Esc of the page's window on the serving machine. Started from a browser,
its owner's included, it ran there: the browser could neither give it a pick
nor end it. Such a command says so (Command::OwnWindowOnly), and a request
that runs it is answered with the reason, whichever way it takes. A page
command that would wait for a click on one of several pages is refused the
same way when it would start to wait, and only then.

Claims, on the wire, as a host -- an editor is held to the browser allowlist
already:
  - by the `command` op, by a group's member, by the palette's command.run
    and by a click on the tool bar's button: OwnWindowOnly each time, with a
    sentence that names the command, and no tool in the page's window;
  - the palette's row and the tool bar's button carry the mark, so that a
    page draws them disabled; a command without it does not;
  - from a 3D view with one of two pages on show beside it: a page command takes
    that page, and asks nothing;
  - two pages and neither on show: a page command is refused in the same way
    and does not wait; with one in front it runs;
  - the desktop's own call still starts the tool.
"""
import json
import math
import os
import threading
import time
import traceback

import FreeCAD
import FreeCADGui
import Part  # noqa: F401
from PySide import QtCore, QtWidgets

import wsclient
from wsclient import WS, free_port

clock = time.perf_counter
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ServeOwnWindow"
HOST = "host@example.com"
TOOL = "TechDraw_Dimension"
GROUP = "TechDraw_CompDimensionTools"
state = {"asks": {}}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return bool(cond)


def reply_of(raw):
    return json.loads(raw.decode("utf-8")) if raw else {}


class Client(threading.Thread):
    def __init__(self, port):
        super().__init__(daemon=True)
        self.port = port
        self.error = None
        self.r = {}
        self.ask = None
        self.told = threading.Event()

    def gui(self, what):
        """What the GUI thread says to `what`, or does for it"""
        self.told.clear()
        self.ask = what
        self.told.wait(30.0)
        return self.answer

    def run(self):
        try:
            self.talk()
        except Exception:
            self.error = traceback.format_exc()

    def talk(self):
        ws = WS(self.port, headers="%s: %s\r\n" % (wsclient.IDENTITY_HEADER, HOST))
        ws.hello("serve-own-window")
        ws.next_binary(20.0)
        ws.next_binary(0.5)
        ws.send(2, wsclient.camera_frame((5, 5, 200), (0, 0, 0, 1), math.radians(45.0),
                                         10.0, 400.0, 800, 600))
        ws.drain(0.3)
        n = [0]

        def op(kind, /, **fields):
            n[0] += 1
            return reply_of(ws.op(json.dumps(dict(fields, id=n[0], op=kind))))

        r = self.r
        op("widgets.subscribe", toolbars=True)
        ws.drain(0.5)
        ways = {
            "the command op": lambda: op("command", name=TOOL),
            "a group's member": lambda: op("command", name=GROUP, index=1),
            "the palette": lambda: op("command.run", name=TOOL),
            "the palette, a group's row": lambda: op("command.run", name=GROUP, child=0),
            "the tool bar's button": lambda: op("widgets.custom", target="cmd:%s#1" % GROUP,
                                                content={"event": "trigger"}),
        }
        for way, ask in ways.items():
            r[way] = (ask(), self.gui("tool"))
        rows = op("omni.catalog", list="commands")
        found = next((v for v in rows.values() if isinstance(v, list) and len(v) > 100), [])
        r["rows"] = {x["name"]: x for x in found
                     if x.get("name") in (TOOL, "TechDraw_LengthDimension")}
        r["children"] = op("command.children", name=GROUP).get("items")
        r["button"] = self.gui("button")
        # from a 3D view, the first page beside it
        self.gui("leave page")
        r["beside"] = (self.gui("on show"), op("command", name="TechDraw_ClipGroup"),
                       self.gui("waits"), self.gui("clips"))
        # the 3D view alone: a page on show would be taken without a wait
        self.gui("3D view alone")
        r["shown"] = self.gui("on show")
        r["wait"] = (op("command", name="TechDraw_ClipGroup"), self.gui("waits"))
        self.gui("page in front")
        r["picked"] = (op("command", name="TechDraw_ClipGroup"), self.gui("waits"),
                       self.gui("clips"))
        r["desktop"] = self.gui("desktop")
        ws.close()


def page_views():
    return [v for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView)
            if "QGVPage" in v.metaObject().className()]


def page_view():
    return max(page_views(), key=lambda v: v.width() * v.height())


def tool_active():
    """The dimension tool in the page's window: it has a pointer of its own"""
    return page_view().viewport().cursor().shape() == QtCore.Qt.BitmapCursor


def waits():
    return "click a drawing page" in FreeCADGui.getMainWindow().statusBar().currentMessage() \
        or any("click a drawing page" in w.text()
               for w in FreeCADGui.getMainWindow().statusBar().findChildren(QtWidgets.QLabel))


def answer(what):
    doc = FreeCAD.getDocument(DOC)
    if what == "tool":
        on = tool_active()
        if on:
            end_tool()
        return on
    if what == "button":
        # the group's members in its order: the tool, a separator, Length
        fw = FreeCADGui.FormWidgets
        return [((fw.snapshot("cmd:%s#%d" % (GROUP, n)) or {}).get("state")
                 or {}).get("q_ownWindowOnly") for n in (1, 3)]
    if what == "waits":
        on = waits()
        press_escape()
        return on
    if what == "leave page":
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.runCommand("Std_ViewCreate")
        state["three"] = FreeCADGui.getMainWindow().getActiveWindow()
        return True
    if what == "3D view alone":
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.getMainWindow().setActiveWindow(state["three"])
        FreeCADGui.runCommand("Std_ViewSplitMaximize")
        return True
    if what == "on show":
        return sum(v.isVisible() for v in page_views())
    if what == "clips":
        return [len([o for o in doc.getObject(p).Views
                     if o.isDerivedFrom("TechDraw::DrawViewClip")]) for p in ("Page", "Second")]
    if what == "page in front":
        FreeCADGui.runCommand("Std_ViewSplitMaximize")  # the page is on show again
        FreeCADGui.getMainWindow().setActiveWindow(state["page"])
        return True
    if what == "desktop":
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.getMainWindow().setActiveWindow(state["page"])
        FreeCADGui.runCommand(TOOL)
        on = tool_active()
        end_tool()
        return on
    return None


def press_escape():
    from PySide import QtGui
    w = QtWidgets.QApplication.focusWidget() or FreeCADGui.getMainWindow()
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(w, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape,
                                                            QtCore.Qt.NoModifier))


def end_tool():
    FreeCADGui.getMainWindow().setActiveWindow(state["page"])
    press_escape()


def build():
    try:
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument(DOC)
        box = doc.addObject("Part::Box", "Box")
        for name in ("Page", "Second"):
            page = doc.addObject("TechDraw::DrawPage", name)
            page.Template = doc.addObject("TechDraw::DrawSVGTemplate", name + "Template")
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        doc.Page.addView(view)
        view.Source = [box]
        doc.recompute()
        doc.Page.ViewObject.doubleClicked()
        state["t0"] = clock()
        QtCore.QTimer.singleShot(1500, serve)
    except Exception:
        note("ABORT build: " + traceback.format_exc().replace("\n", " | "))
        finish()


def serve():
    try:
        mw = FreeCADGui.getMainWindow()
        state["page"] = mw.getActiveWindow()
        FreeCADGui.serveSetGrants([{"identity": HOST, "access": 3}, {"access": 0}])
        port = free_port()
        if not check("the document is served", FreeCADGui.serveDocument(
                FreeCAD.getDocument(DOC), port), port):
            finish()
            return
        FreeCADGui.getMainWindow().setActiveWindow(state["page"])
        state["client"] = Client(port)
        state["client"].start()
        poll()
    except Exception:
        note("ABORT serve: " + traceback.format_exc().replace("\n", " | "))
        finish()


def poll():
    client = state["client"]
    if client.ask:
        what, client.ask = client.ask, None
        try:
            client.answer = answer(what)
        except Exception:
            client.answer = traceback.format_exc()
        client.told.set()
    if client.is_alive() and clock() - state["t0"] < 150:
        QtCore.QTimer.singleShot(20, poll)
        return
    try:
        verify(client.r, client.error)
    except Exception:
        note("ABORT verify: " + traceback.format_exc().replace("\n", " | "))
    finish()


def verify(r, error):
    check("the client ran to its end", error is None and "desktop" in r, error or sorted(r))
    for way in ("the command op", "a group's member", "the palette", "the palette, a group's row",
                "the tool bar's button"):
        said, on = r.get(way) or ({}, None)
        check("%s: refused, with a sentence that names the command" % way,
              said.get("ok") is False and said.get("code") == "OwnWindowOnly"
              and "Insert Dimension" in said.get("message", "")
              and "own window" in said.get("message", ""), said)
        check("%s: no tool in the program's window" % way, on is False, on)
    rows = r.get("rows") or {}
    check("the palette's row is marked, another tool's is not",
          (rows.get(TOOL) or {}).get("ownWindow") is True
          and rows.get("TechDraw_LengthDimension")
          and not rows["TechDraw_LengthDimension"].get("ownWindow"), rows)
    items = [i for i in r.get("children") or [] if i.get("command")]
    check("the group's row is marked, the others are not",
          [i["command"] for i in items if i.get("ownWindow")] == [TOOL], items[:3])
    check("the tool bar's button is marked, another is not",
          r.get("button") == [True, False], r.get("button"))
    shown, said, on, clips = r.get("beside") or (None, {}, None, None)
    check("one of two pages on show beside the 3D view: a page command takes it, asking nothing",
          shown == 1 and said.get("ok") is True and on is False and clips == [1, 0],
          (shown, said, on, clips))
    said, on = r.get("wait") or ({}, None)
    check("two pages, neither on show: a page command is refused and does not wait",
          r.get("shown") == 0 and said.get("code") == "OwnWindowOnly"
          and "pages" in said.get("message", "") and on is False, (r.get("shown"), said, on))
    said, on, clips = r.get("picked") or ({}, None, None)
    check("with a page in front it runs: nothing is refused for a wait",
          said.get("ok") is True and on is False and clips == [2, 0], (said, on, clips))
    check("the desktop's own call starts the tool", r.get("desktop") is True, r.get("desktop"))


def finish():
    if state.get("done"):
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, build)
