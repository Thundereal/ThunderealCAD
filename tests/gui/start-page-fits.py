# The first start's page fits the window it is in (register 1693).
#
# Claims, in English, German and Russian, at windows of 640 and 1400 pixels, and in
# Classic at 1400 with the panels beside it:
#   - it does not scroll sideways: the boxes, the drawings and the themes are in sight
#     from side to side, and no text on it is cut;
#   - the themes stand in rows of four, two or one; the style's box is the last above the
#     band that shows what it does;
#   - at 1400 without panels all boxes stand in one row, and so do all themes, where they
#     stood before the window was made narrow.
# And the link under the themes can be read, 4.5 to 1 against its ground, after the
# theme is changed on this very page, from Light to Dark and back.

import os
import time
import traceback
from collections import Counter

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(ascii(msg)[1:-1] + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def page():
    return FreeCADGui.getMainWindow().findChild(QtWidgets.QGroupBox, "FirstStartWidget")


def area():
    for found in FreeCADGui.getMainWindow().findChildren(QtWidgets.QScrollArea):
        if found.isAncestorOf(page()):
            return found
    return None


def themes():
    found = page().findChild(QtWidgets.QWidget, "ThemeSelectorWidget")
    return [b for b in found.findChildren(QtWidgets.QToolButton)]


def boxes():
    """The three, and the one of the styles, whose items carry a style's type name"""
    found = page().findChildren(QtWidgets.QComboBox)
    style = []
    for box in found:
        data = box.itemData(0)
        if isinstance(data, QtCore.QByteArray) and b"NavigationStyle" in bytes(data):
            style.append(box)
    return found, style[0]


def drawings():
    return [page().findChild(QtWidgets.QWidget, "mouseDrawing" + n)
            for n in ("Turn", "Move", "Zoom")]


def place(widget):
    return QtCore.QRect(widget.mapTo(page(), QtCore.QPoint(0, 0)), widget.size())


def places():
    """From the first box on: the page is in the middle of a room that may be a few
    pixels higher, as the tool bars have it"""
    shown = [place(w) for w in boxes()[0] + drawings() + themes()]
    return [r.translated(0, -shown[0].top()).getRect() for r in shown]


def cut_texts():
    cut = []
    for label in page().findChildren(QtWidgets.QLabel):
        if not label.isVisible() or not label.text():
            continue
        need = label.heightForWidth(label.width()) if label.wordWrap() else (
            label.minimumSizeHint().height())
        wide = label.minimumSizeHint().width()
        if label.height() < need or label.width() < wide:
            cut.append((label.text()[:40], label.size().toTuple(), (wide, need)))
    return cut


def fits(where, width, room_is=None):
    view = area()
    bar = view.horizontalScrollBar()
    room = view.viewport().width()
    check(where + ": no scrolling sideways", bar.maximum() == 0,
          (room, view.widget().minimumSizeHint().width()))
    if room_is:
        check(where + ": the room it was made for", abs(room - room_is) < 40, room)
    found, style = boxes()
    shown = found + drawings() + themes()
    out = [w.objectName() or type(w).__name__ for w in shown
           if w.mapTo(view, QtCore.QPoint(0, 0)).x() < 0
           or w.mapTo(view, QtCore.QPoint(w.width(), 0)).x() > view.width()]
    check(where + ": all of it in sight from side to side", len(shown) >= 10 and not out, out)
    check(where + ": no text is cut", not cut_texts(), cut_texts())
    rows = Counter(place(b).top() for b in themes())
    check(where + ": the themes in even rows", sorted(rows.values()) in ([4], [2, 2], [1] * 4),
          sorted(rows.items()))
    band = page().findChild(QtWidgets.QWidget, "MouseStyleWidget")
    lowest = max(place(b).bottom() for b in found)
    check(where + ": the style's box is the last above the band",
          place(style).bottom() >= lowest and place(band).top() > lowest)
    widgets = found + themes()
    over = [(a, b) for i, a in enumerate(widgets) for b in widgets[i + 1:]
            if place(a).intersects(place(b))]
    check(where + ": nothing stands on another", not over, len(over))
    if width >= 1400 and not room_is:
        check(where + ": all in one row, as there is room",
              len(rows) == 1 and len({place(b).center().y() for b in found}) == 1,
              (rows, [place(b).center().y() for b in found]))


def press(theme):
    [b for b in themes() if theme in b.text()][0].click()
    pump(80)


def light(color):
    def part(value):
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    return 0.2126 * part(color[0]) + 0.7152 * part(color[1]) + 0.0722 * part(color[2])


def contrast(a, b):
    a, b = sorted((light(a), light(b)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def link(where):
    """The link is the one thing with a color of its own in the line"""
    label = [x for x in page().findChildren(QtWidgets.QLabel) if "Std_AddonMgr" in x.text()][0]
    picture = label.grab().toImage()
    colors = Counter()
    for y in range(picture.height()):
        for x in range(picture.width()):
            c = picture.pixelColor(x, y)
            colors[(c.red(), c.green(), c.blue())] += 1
    ground = colors.most_common(1)[0][0]
    tinted = [c for c in colors if max(c) - min(c) > 60]
    best = max(tinted, key=lambda c: (colors[c], max(c) - min(c))) if tinted else ground
    check(where + ": the link can be read", contrast(best, ground) >= 4.5,
          (best, ground, round(contrast(best, ground), 1)))


def picture(name):
    area().verticalScrollBar().setValue(0)
    pump(5)
    FreeCADGui.getMainWindow().grab().save(os.path.join(OUT, name + ".png"))


def run():
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    try:
        mw = FreeCADGui.getMainWindow()
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Start").SetBool(
            "FirstStart2024", True)
        FreeCADGui.runCommand("Start_Start")
        pump(40)

        def sized(width, height):
            mw.showNormal()
            mw.resize(width, height)
            pump(40)

        sized(1400, 950)
        press("Dark")
        at_first = places()
        sized(640, 480)
        sized(1400, 950)
        again = places()
        check("made narrow and wide again, all stands as it stood", again == at_first,
              [(a, b) for a, b in zip(at_first, again) if a != b][:3])
        for theme in ("Light", "Dark", "Light", "Dark"):
            press(theme)
            link("%s, pressed on the page" % theme)
        for language in ("English", "German", "Russian"):
            general.SetString("Language", language)
            FreeCADGui.setLocale(language)
            pump(40)
            for width, height in ((640, 480), (1400, 950), (1000, 700)):
                sized(width, height)
                fits("Dark, %s, %d" % (language, width), width)
                picture("dark-%s-%d" % (language, width))
        sized(1400, 950)
        press("Classic" if [b for b in themes() if "Classic" in b.text()] else themes()[0].text())
        for language in ("English", "German", "Russian"):
            general.SetString("Language", language)
            FreeCADGui.setLocale(language)
            pump(40)
            fits("Classic beside the panels, %s" % language, 1400, 830)
            picture("classic-%s-1400" % language)
        link("Classic")
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, run)
