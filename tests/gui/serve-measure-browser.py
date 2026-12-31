# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Part measurement in a real browser's view: its lines, and its numbers once (register 1486).

The desktop's view sends what it shows to the browser, a measurement among it, as an overlay of its
own. On the desktop its lines were once left out by the engine and its number drawn twice; this
reads the page's own picture for the same.

What is a line's and what a number's is told by taking it out of the desktop's scene: the pixels of
the page that change with it are its own.

Claims, for a distance (four numbers) and an angle (one), each as first made, made again after a
part has moved, and after the page's view has been turned:
  1. its lines are there;
  2. each of its numbers is there, once: it has the pieces its letters have, and no more;
  3. turned, the page shows another picture, still with both;
  4. cleared, the page is as it was before.
And of the instrument: a number that is in the scene twice, the second a little beside, is told.

This is the stream of a desktop's view (FC_BGFX_SERVE_SCENE). A document served by
Gui.serveDocument() has no measurement to show: that stream is the document's, and a measurement is
in one view, of no document (docs/HeadlessServe.md).

Needs the built viewer (build/wasm/fcviewer.html; `ninja -C build/wasm`), node, a puppeteer-core
install named by PUPPETEER_PATH, and a Chrome named by CHROME. Skips rather than fails without.
"""

import functools
import http.server
import os
import queue
import runpy
import subprocess
import threading
import time
import traceback

from wsclient import free_port

# Read once, when the first view draws
PORT = free_port()
os.environ["FC_BGFX_SERVE_SCENE"] = str(PORT)

import FreeCAD
import FreeCADGui
from freecad import hiddenprocess
from pivy import coin
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WASM = os.path.join(REPO, "build", "wasm")
DRIVER = os.path.join(REPO, "scripts", "measure-drive.js")
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def view():
    return FreeCADGui.ActiveDocument.ActiveView


class Page:
    """The browser, told by lines what to do"""

    def __init__(self, url):
        self.log = open(os.path.join(OUT, "drive.log"), "w", encoding="utf-8")
        self.proc = hiddenprocess.Popen(
            [os.environ.get("NODE", "node"), DRIVER, url],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.log,
            text=True,
        )
        self.lines = queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.proc.stdout:
            self.lines.put(line.strip())
        self.lines.put("error the browser's driver has ended")

    def answer(self, seconds):
        """The next answer, with the desktop's window at work meanwhile"""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            settle(0.05)
            if not self.lines.empty():
                return self.lines.get()
        return "error no answer in %ds" % seconds

    def tell(self, line, seconds=40):
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()
        said = self.answer(seconds)
        if said != "ok":
            raise RuntimeError("%s: %s" % (line, said))

    def picture(self, name, fresh=True):
        path = os.path.join(OUT, name.replace(" ", "-") + ".png")
        self.tell("shot %s %d" % (path, fresh))
        return QtGui.QImage(path).convertToFormat(QtGui.QImage.Format_RGB32)

    def close(self):
        if self.proc.poll() is None:
            try:
                self.proc.stdin.write("quit\n")
                self.proc.stdin.flush()
                self.proc.wait(10)
            except Exception:
                self.proc.kill()
        self.log.close()


def changed(a, b):
    """The pixels that differ by more than a shade"""
    wide, out = a.width(), set()
    for y in range(a.height()):
        p, q = bytes(a.constScanLine(y)), bytes(b.constScanLine(y))
        if p == q:
            continue
        for x in range(wide):
            i = 4 * x
            if (
                p[i : i + 3] != q[i : i + 3]
                and sum(abs(p[i + k] - q[i + k]) for k in range(3)) > 90
            ):
                out.add((x, y))
    return out


def pieces(pixels):
    """How many separate marks they make, a lone pixel being none"""
    left, count = set(pixels), 0
    while left:
        todo, size = [left.pop()], 0
        while todo:
            x, y = todo.pop()
            size += 1
            for near in ((x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
                if near in left:
                    left.remove(near)
                    todo.append(near)
        count += size > 1
    return count


def kits():
    """The measurement's nodes, each with the name of the part that is its line"""
    found = []
    for kind, line in (("DimensionLinear", "line"), ("DimensionAngular", "arcSep")):
        search = coin.SoSearchAction()
        search.setType(coin.SoType.fromName(kind))
        search.setInterest(coin.SoSearchAction.ALL)
        search.setSearchingAll(True)
        search.apply(view().getAuxSceneGraph())
        paths = search.getPaths()
        found += [(paths[i].getTail(), line) for i in range(paths.getLength())]
    return found


def text_of(kit):
    """What the number hangs under, and Coin's text of it; the next is its picture, which the engine
    draws"""
    under = kit.getPart("textSep", False)
    return under, next(
        under.getChild(k)
        for k in range(under.getNumChildren())
        if under.getChild(k).isOfType(coin.SoText2.getClassTypeId())
    )


def clear():
    FreeCADGui.runCommand("Part_Measure_Clear_All")
    FreeCADGui.Selection.clearSelection()
    settle(0.3)


def measure(command, picks):
    clear()
    for obj, sub in picks:
        at = obj.Shape.getElement(sub).CenterOfMass if "Face" in sub else V()
        FreeCADGui.Selection.addSelection(obj, sub, at.x, at.y, at.z)
    settle(0.3)
    FreeCADGui.runCommand(command)
    settle(0.3)
    FreeCADGui.Selection.clearSelection()


def judge(page, name, wanted, twice=False):
    """Take the measurement apart in the scene and read the page after each step"""
    full = page.picture(name, False)
    found = kits()
    check("%s: it is in the scene" % name, len(found) == wanted, len(found))
    for kit, line in found:
        kit.setPart(line, None)
    lines = changed(full, page.picture(name + " no lines"))
    check("1. %s: its lines are there" % name, len(lines) > 100, "%d pixels" % len(lines))
    # An arrow that lies over a number would make two pieces of a letter
    for kit, line in found:
        for arrow in ("leftArrow", "rightArrow") if line == "line" else ("arrow1", "arrow2"):
            kit.setPart(arrow, None)
    before = page.picture(name + " no arrows")
    for index, (kit, _line) in enumerate(found):
        under, text = text_of(kit)
        words = str(text.string.getValues()[0])
        letters = len(words.replace(" ", ""))
        if twice:
            shift = coin.SoTranslation()
            # More than a letter's height: letters that touch would count as one
            shift.translation = (0, 0, 6)
            under.addChild(shift)
            under.addChild(under.getChild(under.findChild(text) + 1))
            before = page.picture(name + " twice")
        under.removeAllChildren()
        after = page.picture("%s no number %d" % (name, index + 1))
        marks = changed(before, after)
        count = pieces(marks)
        detail = "%r: %d pieces of %d pixels" % (words, count, len(marks))
        if twice:
            check("the instrument: %s twice is told" % name, count > letters, detail)
        else:
            check(
                "2. %s: its number %d is there once" % (name, index + 1), count == letters, detail
            )
        before = after


def run():
    page = None
    try:
        import PartGui  # noqa: F401 -- the commands

        if not os.path.exists(os.path.join(WASM, "fcviewer.html")):
            note("SKIP no built viewer at %s (ninja -C build/wasm)" % WASM)
            return
        stale = runpy.run_path(os.path.join(REPO, "scripts", "wasm-viewer-source.py"))["stale"](
            WASM
        )
        if stale:
            note(stale)
            return
        for name in ("PUPPETEER_PATH", "CHROME"):
            if not os.environ.get(name):
                note("SKIP %s is unset" % name)
                return
        VIEW.SetBool("ShowNaviCube", False)
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=WASM)
        handler.log_message = lambda *a, **k: None
        web = http.server.ThreadingHTTPServer(("127.0.0.1", free_port()), handler)
        threading.Thread(target=web.serve_forever, daemon=True).start()

        FreeCADGui.activateWorkbench("PartWorkbench")
        doc = FreeCAD.newDocument("MeasureInBrowser")
        a, b = doc.addObject("Part::Box", "A"), doc.addObject("Part::Box", "B")
        first, second = V(40, 25, 15), V(55, 10, 25)
        b.Placement = FreeCAD.Placement(first, FreeCAD.Rotation(V(0, 0, 1), 30))
        doc.recompute()
        view().viewIsometric()
        view().fitAll()
        settle(2)
        page = Page(
            "http://127.0.0.1:%d/fcviewer.html?scene=http://127.0.0.1:%d"
            "&cam=-0.8,0.5,110,25,15,12,0,0" % (web.server_address[1], PORT)
        )
        said = page.answer(120)
        if not check("the browser shows the view's scene", said == "ready", said):
            return
        empty = page.picture("nothing measured", False)

        for name, command, sub, wanted in (
            ("a distance", "Part_Measure_Linear", "Vertex1", 4),
            ("an angle", "Part_Measure_Angular", "Face1", 1),
        ):
            picks = [(a, sub), (b, sub)]
            measure(command, picks)
            page.picture(name)
            clear()
            gone = changed(empty, page.picture(name + " cleared"))
            check("4. %s: cleared, the page is as before" % name, not gone, len(gone))
            measure(command, picks)
            page.picture(name)
            judge(page, name, wanted)
            b.Placement.Base = second
            doc.recompute()
            measure(command, picks)
            page.picture(name + " after a move")
            judge(page, name + " after a move", wanted)
            measure(command, picks)
            still = page.picture(name + " not turned")
            page.tell("drag 550 450 600 420")
            turned = page.picture(name + " turned", False)
            check("3. %s: the page is turned" % name, len(changed(still, turned)) > 1000)
            judge(page, name + " turned", wanted)
            if wanted == 1:
                measure(command, picks)
                page.picture(name)
                judge(page, name, wanted, True)
            page.tell("drag 600 420 550 450")
            clear()
            b.Placement.Base = first
            doc.recompute()
            page.picture(name + " put back")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if page:
            page.close()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
