"""A saved view has its choices from lists also after the file was opened again.

A file has the number of such a choice and not its names. Found while the rooms
of the realistic shading got new numbers (1720): a saved view of a file that was
opened again (1739) had neither the room nor the kind of ambient occlusion, a view it
was applied to lost them too, and the next save wrote that into the file.

Claims, for a .FCStd and a .TStd:
  - a file opened, saved and opened again: the saved view has what it was made
    with, by the same numbers, and the file holds numbers and no names;
  - applied, it gives a view that room and that kind, and the view can name them;
  - the view of the file has the earlier room it was saved with, too;
  - the picture of the view is the one it was before, too;
  - a file whose saved view had lost them leaves the view what it has, and says
    so once in the report view.
"""

import os
import re
import time
import traceback
import zipfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
# Numbers on purpose: 3 is the sunset of before the rooms were drawn anew
CHOICES = {"Render_PBREnvPreset": 3, "Render_AOMethod": 1}
OTHERS = {"Render_PBREnvPreset": 2, "Render_AOMethod": 0}


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return good


def turn(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def choose(view, choices):
    for name, number in choices.items():
        setattr(view, name, number)


def names(holder):
    return [getattr(holder, name, "missing") for name in CHOICES]


def view_of(doc):
    return Gui.getDocument(doc.Name).ActiveView


def reopened(doc, path):
    if doc:
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        turn(0.3)
    doc = App.openDocument(path)
    while Gui.isBuildingVisuals():
        QtWidgets.QApplication.processEvents()
    turn(0.5)
    return doc


def picture(view, name):
    """The levels of the view's picture, in the light of the room alone"""
    view.Render_TemporalAccum = False
    view.viewIsometric()
    view.fitAll()
    turn(0.5)
    view.waitFrameComplete()
    path = os.path.join(OUT, name + ".png")
    view.saveImage(path, 400, 300, "Current")
    image = QtGui.QImage(path)
    places = [(x, y) for x in range(5, 400, 15) for y in range(5, 300, 15)]
    return [image.pixelColor(x, y).getRgb()[:3] for x, y in places]


def apart(a, b):
    return max(abs(i - j) for p, q in zip(a, b) for i, j in zip(p, q))


def report():
    window = Gui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")
    return window.toPlainText() if window else ""


def written(path, part):
    """What the file has of each choice"""
    with zipfile.ZipFile(path) as z:
        text = z.read(part).decode("utf-8")
    found = {}
    for name in CHOICES:
        m = re.search(r'<Property name="%s".*?</Property>' % name, text, re.S)
        found[name] = re.sub(r"<Property .*?>", "", m.group(0), count=1, flags=re.S) if m else ""
    return found


def numbers(found):
    values = {k: re.findall(r'<Integer value="(-?\d+)"/>', v) for k, v in found.items()}
    return {k: int(v[0]) for k, v in values.items() if v}


def kind(suffix):
    doc = App.newDocument("Choices")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    turn(0.5)
    view = view_of(doc)
    view.ShadingType = "Realistic"
    view.Render_PBREnvBackground = True
    choose(view, CHOICES)
    wanted = names(view)
    before = picture(view, "before" + suffix)
    saved = doc.addObject("App::SavedView", "Saved")
    saved.ViewObject.capture("RenderSettings")
    check("%s: as made" % suffix, names(saved) == wanted, names(saved))
    for times in ("once", "twice"):
        path = os.path.join(OUT, times + suffix)
        doc = reopened(doc, path)
        view, saved = view_of(doc), doc.getObject("Saved")
        good = names(saved) == wanted
        check("%s: opened %s, the saved view has them" % (suffix, times), good, names(saved))
        check("%s: and so has the view" % suffix, names(view) == wanted, names(view))
        found = written(path, "Document.xml")
        check("%s: the file has the numbers" % suffix, numbers(found) == CHOICES, numbers(found))
        check("%s: and no names" % suffix, "Enum" not in "".join(found.values()), found)
    choose(view, OTHERS)
    other = apart(before, picture(view, "other" + suffix))
    check("%s: another room is another picture" % suffix, other > 20, other)
    saved.ViewObject.apply("RenderSettings")
    now = apart(before, picture(view, "after" + suffix))
    check("%s: applied, the picture is the same" % suffix, now <= 1, now)
    check("%s: applied, the view has them" % suffix, names(view) == wanted, names(view))
    App.closeDocument(doc.Name)
    return os.path.join(OUT, "twice" + suffix)


def lost(path):
    """As a file looks that was saved after the choices had been lost"""
    bad = os.path.join(OUT, "lost.FCStd")
    with zipfile.ZipFile(path) as z, zipfile.ZipFile(bad, "w", zipfile.ZIP_DEFLATED) as out:
        for item in z.infolist():
            data = z.read(item.filename)
            if item.filename == "Document.xml":
                text = data.decode("utf-8")
                for name in CHOICES:
                    number = re.compile(r'(<Property name="%s".*?<Integer value=")\d+' % name, re.S)
                    text, count = number.subn(r"\g<1>-1", text)
                    check("one number of %s taken away" % name, count == 1, count)
                data = text.encode("utf-8")
            out.writestr(item.filename, data)
    doc = reopened(None, bad)
    view = view_of(doc)
    choose(view, OTHERS)
    had = names(view)
    lines = [line for line in report().splitlines() if "does not say which" in line]
    wanted = ("Saved", "room", "kind of ambient occlusion")
    good = len(lines) == 1 and all(w in lines[0] for w in wanted)
    check("the report view says so once", good, lines)
    doc.getObject("Saved").ViewObject.apply("RenderSettings")
    check("a saved view that lost them leaves the view's own", names(view) == had, names(view))
    App.closeDocument(doc.Name)


def main():
    try:
        path = kind(".FCStd")
        kind(".TStd")
        lost(path)
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
