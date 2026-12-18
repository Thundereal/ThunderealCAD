"""The omni search box and its panels follow the theme (665).

A user report from stage 24, the Dark theme (FreeCAD.qss): the box showed a
thick white border round its dark line edit, and the panel Enter opens on a
found property or setting was all white, with white text. The box is a
top-level Qt::Tool frame. The theme's style sheet grounds QMainWindow,
QDockWidget and QDialog, and its `*` rule makes every text light; nothing
grounds the box, so it kept the application's light palette under that
light text.

Claims, in Dark, Light and Classic, each with the docks overlaid and not:
  - the box's rim (between its frame and the line edit) is the main
    window's ground;
  - the property panel ("/Crate.Length", Enter): its label, its f(x)
    button and the editor's text read on what is painted under them, 4.7:1
    by the colour pair;
  - the setting panel ("/param TransparencyOnTop", Tab): its label, its
    greyed "default:" line, the Reset button and the editor's text, 4.7:1.
    The line was a disabled label, and Classic's disabled grey on its
    ground is 1.6:1.
The text colour is the part's palette colour for its foreground role, which
is what the style sheet writes when it polishes it; the ground is the colour
most of the part's area has in a grab of the whole box.
"""
import collections
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
DOC = "OmniTheme"
TEXT = 4.7


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()
    for _ in range(5):
        QtCore.QCoreApplication.processEvents()


def mw():
    return FreeCADGui.getMainWindow()


def named(name):
    for w in QtWidgets.QApplication.allWidgets():
        try:
            if w.objectName() == name:
                return w
        except RuntimeError:
            pass
    return None


def key(widget, k):
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(widget, QtGui.QKeyEvent(kind, k, QtCore.Qt.NoModifier))


def typed(edit, text):
    edit.setText(text)
    edit.setCursorPosition(len(text))
    edit.textEdited.emit(text)
    settle(400)


def popup():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QAbstractItemView) and w.isVisible() and w.model() is not None:
            return w
    return None


def bring_up():
    FreeCADGui.runCommand("Std_OmniSearch")
    settle(500)
    edit = named("OmniSearchEdit")
    if edit is None or not edit.isVisible():
        raise RuntimeError("the box did not come up")
    return edit


def dismiss():
    box = named("OmniSearchBox")
    if box is not None and box.isVisible():
        box.hide()
    settle(400)


# ------------------------------------------------------------------ colour


def lum(c):
    def lin(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2])


def ratio(a, b):
    la, lb = lum(a), lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def rgb(color):
    return (color.red(), color.green(), color.blue())


def hexed(c):
    return "#%02x%02x%02x" % c


def most(image, rect):
    """The colour most of a rectangle of an image has"""
    rect = rect.intersected(image.rect())
    count = collections.Counter()
    for y in range(rect.top(), rect.bottom() + 1):
        for x in range(rect.left(), rect.right() + 1):
            p = image.pixel(x, y)
            count[((p >> 16) & 255, (p >> 8) & 255, p & 255)] += 1
    return count.most_common(1)[0][0] if count else None


def shot(box):
    return box.grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)


def in_box(box, w):
    return QtCore.QRect(w.mapTo(box, QtCore.QPoint(0, 0)), w.size())


def text_on_ground(tag, box, image, part, w, role=None, least=TEXT):
    """The text of a part against what is painted under it"""
    if w is None or not w.isVisible():
        check("%s: %s is shown" % (tag, part), False)
        return
    if role is None:
        role = w.foregroundRole()
    group = QtGui.QPalette.Disabled if not w.isEnabled() else QtGui.QPalette.Active
    ink = rgb(w.palette().color(group, role))
    rect = in_box(box, w)
    if isinstance(w, QtWidgets.QAbstractSpinBox) and w.lineEdit() is not None:
        rect = in_box(box, w.lineEdit())
    ground = most(image, rect)
    r = ratio(ink, ground)
    check("%s: %s reads on its ground, %.1f:1 at least" % (tag, part, least), r >= least,
          "text %s on %s: %.2f:1" % (hexed(ink), hexed(ground), r))


def editor_of(panel):
    """The editor a panel shows: a spin box or line edit, else a check box"""
    for kind in (QtWidgets.QAbstractSpinBox, QtWidgets.QLineEdit, QtWidgets.QCheckBox,
                 QtWidgets.QComboBox):
        for w in panel.findChildren(kind):
            if w.isVisible() and not isinstance(w.parentWidget(), QtWidgets.QAbstractSpinBox):
                return w
    return None


# ------------------------------------------------------------------ the run


def judge(tag):
    window = rgb(mw().palette().color(mw().backgroundRole()))

    edit = bring_up()
    typed(edit, "/Crate.Length")
    view = popup()
    if view is not None:
        view.hide()
    key(edit, QtCore.Qt.Key_Return)
    settle(600)
    box = named("OmniSearchBox")
    panel = named("OmniPropertyPanel")
    image = shot(box)
    rim = most(image, QtCore.QRect(2, 2, box.width() - 4, max(1, edit.y() - 3)))
    gap = max(abs(a - b) for a, b in zip(rim, window))
    check("%s: the box's rim is the main window's ground" % tag, gap <= 24,
          "rim %s, window %s" % (hexed(rim), hexed(window)))
    if check("%s: Enter on /Crate.Length opens the property panel" % tag,
             panel is not None and panel.isVisible()):
        label = next((l for l in panel.findChildren(QtWidgets.QLabel)
                      if l.isVisible() and l.text()), None)
        text_on_ground(tag + ", property panel", box, image, "its label", label)
        button = next((b for b in panel.findChildren(QtWidgets.QToolButton)
                       if b.isVisible() and b.text() == "f(x)"), None)
        text_on_ground(tag + ", property panel", box, image, "the f(x) button", button)
        ed = editor_of(panel)
        text_on_ground(tag + ", property panel", box, image, "the editor's text", ed,
                       QtGui.QPalette.Text)
    dismiss()

    edit = bring_up()
    typed(edit, "/param TransparencyOnTop")
    view = popup()
    if view is not None:
        key(view, QtCore.Qt.Key_Tab)
        settle(600)
    box = named("OmniSearchBox")
    panel = named("OmniParamPanel")
    if check("%s: Tab on the setting opens the setting panel" % tag,
             panel is not None and panel.isVisible()):
        image = shot(box)
        labels = [l for l in panel.findChildren(QtWidgets.QLabel) if l.isVisible() and l.text()
                  and l.parentWidget() is panel]
        # the "default:" line is the second of the panel's own labels
        text_on_ground(tag + ", setting panel", box, image, "its label",
                       labels[0] if labels else None)
        text_on_ground(tag + ", setting panel", box, image, "the greyed default line",
                       labels[1] if len(labels) > 1 else None)
        reset = next((b for b in panel.findChildren(QtWidgets.QPushButton) if b.isVisible()),
                     None)
        text_on_ground(tag + ", setting panel", box, image, "the Reset button", reset,
                       QtGui.QPalette.ButtonText)
        ed = editor_of(panel)
        text_on_ground(tag + ", setting panel", box, image, "the editor's text", ed,
                       QtGui.QPalette.Text)
        image.save(os.path.join(OUT, "%s-setting.png" % tag.replace(" ", "-").replace(",", "")))
    dismiss()
    # the property panel, shot again for the pictures
    edit = bring_up()
    typed(edit, "/Crate.Length")
    view = popup()
    if view is not None:
        view.hide()
    key(edit, QtCore.Qt.Key_Return)
    settle(600)
    shot(named("OmniSearchBox")).save(
        os.path.join(OUT, "%s-property.png" % tag.replace(" ", "-").replace(",", "")))
    dismiss()


def overlaid():
    return any(w.metaObject().className() == "Gui::OverlayTabWidget" and w.isVisible()
               and w.count() > 0 for w in QtWidgets.QApplication.allWidgets()
               if isinstance(w, QtWidgets.QTabWidget))


def run():
    try:
        mw().showMaximized()
        doc = FreeCAD.newDocument(DOC)
        doc.addObject("Part::Box", "Crate")
        doc.recompute()
        settle(800)
        for theme in ("Dark", "Light", "Classic"):
            if not check("%s applies" % theme, FreeCADGui.applyTheme(theme)):
                continue
            settle(1500)
            for docks in ("docked", "overlaid"):
                if (docks == "overlaid") != overlaid():
                    FreeCADGui.runCommand("Std_DockOverlayAll")
                    settle(1000)
                check("%s: the docks are %s" % (theme, docks),
                      overlaid() == (docks == "overlaid"))
                judge("%s, %s" % (theme, docks))
            if overlaid():
                FreeCADGui.runCommand("Std_DockOverlayAll")
                settle(800)
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    finally:
        # unsaved, the document would hold the window's close at its question
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
