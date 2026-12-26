"""An annotation is lit in one colour, whatever was lit before it (register 1156).

The user, 2026-12-25: "pmi dimension preselection highlight color is unstable,
sometimes it is blue, sometimes red". A face lit the annotations on it in the
highlight's colour; the pointer going on to one of them, the view lit it too, and
as its colour was the highlight's already drew it in another, made to be told
apart from that: red for the user's blue.

A box with a length on it, the highlight the default one and the user's blue. The
annotation is lit after each of these, and the view is looked at at every turn of
the event loop from the first one on:
  - nothing; a face it is on, preselected; that face, selected; the box's edge;
  - a PMI view it is in, under the pointer in the tree and selected there, which
    lights what is in it (register 1127);
  - with its panel up and the pointer on its strokes, where it lights itself: the
    view left, and then lit from the tree.
Claims: never a pixel of that other colour, and in the end the picture is the one
of an annotation lit after nothing.
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import numpy
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = App.Vector
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def face_at(shape, point):
    for i, face in enumerate(shape.Faces):
        if face.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


def rgb(packed):
    return QtGui.QColor((packed >> 24) & 255, (packed >> 16) & 255, (packed >> 8) & 255)


def other(colour):
    """The colour a highlight becomes on something of its own (makeDistinctColor)"""
    h, s = colour.hsvHueF() + 0.3, colour.hsvSaturationF()
    if h > 1:
        h = 1 - h
    return QtGui.QColor.fromHsvF(abs(h), 1 - s if s < 0.2 else s, 1)


def viewport():
    # the widget the 3D view draws in
    return max((w for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget)
                if w.isVisible() and w.inherits("QOpenGLWidget")), key=lambda w: w.width())


def picture():
    return viewport().grab().toImage()


def pixels(image):
    """Every other pixel of every other row, its blue, green and red. Read as
    one: pixel by pixel this test took longer than its 300 s on a large view"""
    image = image.convertToFormat(QtGui.QImage.Format_RGB32)
    rows = numpy.frombuffer(image.constBits(), dtype=numpy.uint8)
    rows = rows.reshape(image.height(), image.bytesPerLine())
    return rows[::2, :image.width() * 4].reshape(-1, image.width(), 4)[:, ::2, :3].astype(int)


def near(image, colour):
    want = (colour.blue(), colour.green(), colour.red())
    return int((abs(pixels(image) - want).sum(axis=2) < 60).sum())


def differ(a, b):
    return int((pixels(a) != pixels(b)).any(axis=2).sum())


def run():
    prefs = App.ParamGet("User parameter:BaseApp/Preferences/View")
    try:
        prefs.SetBool("ShowNaviCube", False)
        for name, packed in (("the default", 0xE1E114FF), ("blue", 0x0004FFFF)):
            prefs.SetUnsigned("HighlightColor", packed)
            colours(name, rgb(packed), "Lit%d" % (packed & 0xFFFF))
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def colours(name, colour, docname):
    wrong = other(colour)
    note("INFO %s: %s, on its own %s" % (name, colour.name(), wrong.name()))
    doc = App.newDocument(docname)
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    doc.recompute()
    Gui.activateWorkbench("PMIWorkbench")
    pump(30)
    view = Gui.ActiveDocument.ActiveView
    view.viewIsometric()
    Gui.Selection.clearSelection()
    front = "Box." + face_at(box.Shape, V(5, 0, 5))
    left = "Box." + face_at(box.Shape, V(0, 5, 5))
    right = "Box." + face_at(box.Shape, V(40, 5, 5))
    for sub in (left, right):
        Gui.Selection.addSelection(doc.Name, body.Name, sub)
    Gui.runCommand("PMI_Dimension")
    pump(40)
    for b in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        ok = b.button(QtWidgets.QDialogButtonBox.Ok)
        if ok is not None and ok.isVisible():
            ok.click()
    pump(20)
    Gui.Selection.clearSelection()
    dims = doc.findObjects("PMI::Dimension")
    if not check("%s: precondition, a width on the box" % name, len(dims) == 1, len(dims)):
        return
    dim = dims[0]
    Gui.SendMsgToActiveView("ViewFit")
    pump(60)
    way = dim.Name + "."

    def light():
        """The annotation lit: the most of the wrong colour at any turn, and the last look"""
        Gui.Selection.setPreselection(body, way)
        most, last = 0, None
        for _ in range(12):
            last = picture()
            most = max(most, near(last, wrong))
            pump(1)
        pump(20)
        return most, picture()

    def dark():
        Gui.Selection.clearPreselection()
        Gui.Selection.clearSelection()
        pump(20)

    dark()
    rest = picture()
    most, plain = light()
    check("%s: precondition, the annotation is lit in it" % name,
          near(plain, colour) > near(rest, colour) + 100, (near(rest, colour), near(plain, colour)))
    note("INFO %s: of the other colour at rest %d, lit after nothing %d"
         % (name, near(rest, wrong), most))
    check("%s: lit after nothing, in no other colour" % name, most == 0, most)

    def claim(what, first):
        dark()
        first()
        pump(15)
        Gui.Selection.clearPreselection()
        most, last = light()
        last.save(os.path.join(OUT, "%s-%s.png" % (docname, what.replace(" ", "-"))))
        check("%s: lit after %s, in no other colour" % (name, what), most == 0, most)
        return last

    def straight(what, sub):
        # the pointer from one straight to the other: no turn between
        dark()
        Gui.Selection.setPreselection(body, sub)
        pump(15)
        most, last = light()
        check("%s: lit straight after %s, in no other colour" % (name, what), most == 0, most)
        check("%s: and in the end as after nothing" % name, differ(last, plain) < 20,
              differ(last, plain))

    straight("a face it is on", right)
    straight("the other face it is on", left)
    straight("a face it is not on", front)
    claim("a face it is on selected",
          lambda: Gui.Selection.addSelection(doc.Name, body.Name, right))
    look = doc.addObject("PMI::View", "Look")
    dim.getParentGroup().addObject(look)
    dim.Views = [look]
    doc.recompute()
    pump(20)

    def members(how):
        dark()
        how(look)
        pump(15)
        lone = near(picture(), colour)
        return lone

    n = members(Gui.Selection.setPreselection)
    check("%s: a PMI view under the pointer lights the annotation in it" % name, n > 100, n)
    most, last = light()
    check("%s: lit straight after its PMI view, in no other colour" % name, most == 0, most)
    check("%s: and in the end as after nothing" % name, differ(last, plain) < 20,
          differ(last, plain))
    claim("its PMI view selected", lambda: Gui.Selection.addSelection(look))
    dark()

    # its panel up, the pointer on its strokes, and then in the tree
    Gui.getDocument(doc.Name).setEdit(dim)
    pump(40)
    port = viewport()
    spot = None
    # both pictures again: the panel can take some of the view's width, and then
    # the annotation stands elsewhere in it
    dark()
    rest = picture()
    _most, plain = light()
    dark()
    # its strokes are where the picture of it lit has the colour and the one at
    # rest has not: a hundred places among those, not the whole view searched
    lit = [(abs(pixels(image) - (colour.blue(), colour.green(), colour.red())).sum(axis=2) < 60)
           for image in (plain, rest)]
    ys, xs = numpy.nonzero(lit[0] & ~lit[1])
    ratio = plain.width() / float(port.width())
    for k in range(0, len(xs), max(1, len(xs) // 100)):
        q = (int(2 * xs[k] / ratio), int(2 * ys[k] / ratio))
        # sent to the window: on Windows none that is sent to the viewport arrives
        main = Gui.getMainWindow()
        QtTest.QTest.mouseMove(main.windowHandle(), port.mapTo(main, QtCore.QPoint(*q)))
        pump(3)
        if near(picture(), colour) > near(rest, colour) + 300:
            spot = q
            break
    if check("%s: precondition, its strokes light under the pointer" % name, spot, spot):
        for w in (port, port.parentWidget(), port.parentWidget().parentWidget()):
            QtWidgets.QApplication.sendEvent(w, QtCore.QEvent(QtCore.QEvent.Leave))
        most, _ = light()
        check("%s: its panel up, lit from the tree after its strokes, in no other colour" % name,
              most == 0, most)
    Gui.getDocument(doc.Name).resetEdit()
    pump(20)
    dark()
    App.closeDocument(doc.Name)
    pump(20)


def finish():
    if state["done"]:
        return
    state["done"] = True
    Gui.Selection.clearSelection()
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def close_modals():
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        text = getattr(w, "text", lambda: "")()
        note("FAIL a modal dialog came up | " + str(text))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(1500, run)
