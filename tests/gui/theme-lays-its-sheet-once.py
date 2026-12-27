"""A change of theme lays each style sheet once, whichever setting comes first.

Registers 983 and 985. A theme names a widget style and a style sheet. Qt
polishes every widget for either, and it is the theme's sheet that takes the
time: seconds, with each of its pictures read again. The two settings had a
handler and a timer each, and which one came first was chance. The style first
on the way to Classic polished every widget once more with the old theme's sheet
on, 4 to 5 s before it was taken off; the sheet first on the way to Dark laid
Dark's sheet twice.

The main window is told of each polish, and the row notes which style was in
effect then and whether a theme's sheet was on. No claim is about time. The
settings are written by hand too, in either order and 30 ms apart with no turn
between: the first written had its timer run out first.

Claims:
  - the two styles, and the two sheets, can be told apart here;
  - on the way to Dark, to Light and back to Classic nothing is polished with a
    theme's sheet and Classic's style, and to Dark or Light a theme's sheet is
    laid once: by the theme, the style written first, the sheet written first;
  - after each the style and the sheet are the theme's;
  - only the style changed: it is in effect and the sheet is the one there was;
    only the sheet changed: the same for the style;
  - a theme of the same style as the one before: its sheet is laid, its colours
    are there, and nothing is polished without a theme's sheet on the way;
  - a style by a name nobody knows leaves all as it is;
  - a style sheet that is not there: the one before does not stay on, the
    style does, and the Report view names the missing one, once;
  - two themes one right after the other end at the last one;
  - GT_START=dark (the profile says Dark): Dark's style and sheet are there from
    the start, and Classic's after it.

Run through scripts/gui-test.sh.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
START = os.environ.get("GT_START", "")
S = QtWidgets.QStyle
MAIN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow")
# the colours a sheet takes from elsewhere: the accents and the 3D view's ground
THEMES = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Themes")
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
COLOURS = [(THEMES, "ThemeAccentColor%d" % n) for n in (1, 2, 3)]
COLOURS += [(VIEW, "BackgroundColor" + n) for n in ("", "2", "3", "4")]
SHEET = "FreeCAD.qss"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return bool(cond)


def settle(quiet=1.5, limit=90):
    """Until no turn has held the program for `quiet` seconds"""
    stop = time.monotonic() + limit
    end = time.monotonic() + quiet
    while time.monotonic() < min(end, stop):
        t = time.monotonic()
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 20)
        if time.monotonic() - t > 0.05:
            end = time.monotonic() + quiet
        time.sleep(0.005)


def app_sheet():
    return QtWidgets.QApplication.instance().styleSheet()


def themed():
    """Whether a theme's own sheet is on: Classic has only what all share"""
    return "QMenuBar" in app_sheet() and len(app_sheet()) > 20000


def style():
    """What the style in effect gives, to know it by"""
    s = QtWidgets.QApplication.style()
    return tuple(s.pixelMetric(m, None, None) for m in (
        S.PM_DockWidgetSeparatorExtent, S.PM_IndicatorWidth, S.PM_ExclusiveIndicatorWidth,
        S.PM_ScrollBarExtent, S.PM_SplitterWidth, S.PM_DefaultFrameWidth))


def other_line(want, got):
    """The first line two sheets differ in"""
    for a, b in zip(want.split("\n"), got.split("\n")):
        if a != b:
            return "%r, not %r" % (b.strip()[:80], a.strip()[:80])
    return "%d and %d characters" % (len(got), len(want))


class Polishes(QtCore.QObject):
    """The style and whether a theme's sheet was on, each time the main window
    was polished.

    Where Qt takes the scheme from the palette, the sheet's link colour going into
    it makes the scheme dark: the main window is told of a ThemeChange then and of a
    StyleChange in the same turn, with the style and the sheet there were, and
    nothing is polished (register 1229). That one is not counted."""

    def __init__(self):
        super().__init__()
        self.seen = []
        self.scheme = False
        FreeCADGui.getMainWindow().installEventFilter(self)

    def eventFilter(self, _obj, event):
        if event.type() == QtCore.QEvent.ThemeChange:
            self.scheme = True
            QtCore.QTimer.singleShot(0, self.scheme_told)
        elif event.type() == QtCore.QEvent.StyleChange:
            now = (style(), themed())
            if self.scheme and self.seen and self.seen[-1] == now:
                self.scheme = False  # one for each, a sheet laid in this turn counts
            else:
                self.seen.append(now)
        return False

    def scheme_told(self):
        self.scheme = False


def polishes(watch, change):
    """What the main window was polished with, from the change till all is still"""
    watch.seen = []
    change()
    settle()
    return watch.seen


def by_theme(name):
    def change():
        if not FreeCADGui.applyTheme(name):
            raise RuntimeError("no theme " + name)
    return change


def by_hand(values, style_first):
    """The theme's settings one after the other, no turn of the loop between"""
    def write_style():
        MAIN.SetString("QtStyle", values["QtStyle"])

    def write_sheet():
        for group, key in COLOURS:
            group.SetUnsigned(key, values[key])
        MAIN.SetString("Theme", values["Theme"])
        MAIN.SetString("ColorScheme", values["ColorScheme"])
        MAIN.SetString("StyleSheet", values["StyleSheet"])

    def change():
        first, second = (write_style, write_sheet) if style_first else (write_sheet, write_style)
        first()
        time.sleep(0.03)
        second()
    return change


def settings():
    values = {k: MAIN.GetString(k) for k in ("QtStyle", "Theme", "ColorScheme", "StyleSheet")}
    values.update({key: group.GetUnsigned(key) for group, key in COLOURS})
    return values


def main_window_dark():
    return FreeCADGui.getMainWindow().palette().color(QtGui.QPalette.Window).lightness() < 128


def from_dark():
    """The start with Dark in the profile"""
    check("the profile's Dark: its sheet is on from the start", themed(), len(app_sheet()))
    at_start = style()
    sheet = app_sheet()
    by_theme("Classic")()
    settle()
    plain = style()
    check("Classic after it: another style, and no theme's sheet",
          plain != at_start and not themed(), (at_start, plain, len(app_sheet())))
    by_theme("Dark")()
    settle()
    check("the style of the start is Dark's", style() == at_start, (at_start, style()))
    check("the sheet of the start is Dark's", app_sheet() == sheet,
          other_line(app_sheet(), sheet))


def run():
    by_theme("Classic")()
    settle()
    classic, plain, classic_set = style(), app_sheet(), settings()
    watch = Polishes()
    check("precondition: no theme's sheet in Classic", not themed(), len(plain))

    def tell(seen):
        """Each polish as the row prints it: sheet and style, + for a theme's"""
        return " ".join(("+" if on else "-") + ("classic" if s == classic else "theme")
                        for s, on in seen)

    def judge(how, name, seen):
        wrong = (classic, True)
        check("to %s, %s: nothing is polished with a theme's sheet and Classic's style"
              % (name, how), seen and wrong not in seen, tell(seen))
        if name != "Classic":
            check("to %s, %s: its sheet is laid once" % (name, how),
                  sum(1 for s, on in seen if on) == 1, tell(seen))

    looks, sets = {}, {}
    for name in ("Dark", "Light"):
        seen = polishes(watch, by_theme(name))
        looks[name], sets[name] = app_sheet(), settings()
        check("precondition: %s has a sheet and a style that can be told from Classic's" % name,
              themed() and style() != classic, (len(app_sheet()), style(), classic))
        judge("by the theme", name, seen)
        if name == "Dark":
            other = style()
            judge("by the theme", "Classic", polishes(watch, by_theme("Classic")))
            check("Classic after Dark: its style and its sheet",
                  style() == classic and app_sheet() == plain, (style(), len(app_sheet())))
    check("precondition: Dark and Light have the same style and other sheets",
          style() == other and looks["Dark"] != looks["Light"])

    # the count itself: Dark's sheet laid a second time is two
    by_theme("Classic")()
    settle()

    def lay_twice():
        by_theme("Dark")()
        settle()  # Dark's own is on by then, however long it takes
        QtWidgets.QApplication.instance().setStyleSheet(looks["Dark"] + "\n")

    seen = polishes(watch, lay_twice)
    check("precondition: Dark's sheet laid once more is counted twice",
          sum(1 for s, on in seen if on) == 2, tell(seen))

    for first in (True, False):
        how = "the %s written first" % ("style" if first else "sheet")
        by_theme("Classic")()
        settle()
        for name, values, want in (("Dark", sets["Dark"], (other, looks["Dark"])),
                                   ("Classic", classic_set, (classic, plain))):
            judge(how, name, polishes(watch, by_hand(values, first)))
            check("to %s, %s: its style and its sheet" % (name, how),
                  (style(), app_sheet()) == want, (style(), other_line(want[1], app_sheet())))

    # one of the two alone
    by_theme("Dark")()
    settle()
    polishes(watch, lambda: MAIN.SetString("QtStyle", classic_set["QtStyle"]))
    check("only the style, in Dark: it changes and the sheet stays Dark's",
          style() == classic and app_sheet() == looks["Dark"], (style(), len(app_sheet())))
    polishes(watch, lambda: MAIN.SetString("QtStyle", sets["Dark"]["QtStyle"]))
    check("... and back", style() == other and app_sheet() == looks["Dark"],
          (style(), len(app_sheet())))
    polishes(watch, lambda: MAIN.SetString("StyleSheet", ""))
    check("only the sheet, in Dark: it goes and the style stays Dark's",
          style() == other and not themed(), (style(), len(app_sheet())))
    seen = polishes(watch, lambda: MAIN.SetString("StyleSheet", SHEET))
    check("... and back, laid once",
          style() == other and app_sheet() == looks["Dark"]
          and sum(1 for s, on in seen if on) == 1, tell(seen))

    # a theme of the same style
    seen = polishes(watch, by_theme("Light"))
    check("Dark to Light, one style: Light's sheet is laid, none taken off before",
          app_sheet() == looks["Light"] and seen and all(on for s, on in seen), tell(seen))
    check("... with its style and its colours", style() == other and not main_window_dark(),
          (style(), main_window_dark()))

    polishes(watch, lambda: MAIN.SetString("QtStyle", "a style nobody knows"))
    check("a style nobody knows: the style and the sheet stay",
          style() == other and app_sheet() == looks["Light"], (style(), len(app_sheet())))
    seen = polishes(watch, lambda: MAIN.SetString("QtStyle", "a style nobody knows"))
    check("... and is not tried again", not seen, tell(seen))

    seen = polishes(watch, lambda: MAIN.SetString("StyleSheet", "not-there.qss"))
    check("a sheet that is not there: the one before is taken off, the style stays",
          style() == other and app_sheet() == plain, (style(), len(app_sheet()), tell(seen)))
    seen = polishes(watch, lambda: MAIN.SetString("StyleSheet", "not-there.qss"))
    said = FreeCADGui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view").toPlainText()
    check("... the Report view names it once", said.count("not-there.qss") == 1,
          [line for line in said.split("\n") if "not-there" in line])
    check("... and it is not tried again", not seen, tell(seen))

    # two right after one another, the second before the first is through
    for name, last in (("Classic", "Dark"), ("Dark", "Classic"), ("Classic", "Light")):
        by_theme(name)()
        end = time.monotonic() + 0.03
        while time.monotonic() < end:
            QtWidgets.QApplication.processEvents()
        by_theme(last)()
        settle()
        want = (classic, plain) if last == "Classic" else (other, looks[last])
        check("%s and %s right after it: %s's style and sheet" % (name, last, last),
              (style(), app_sheet()) == want, (style(), len(app_sheet())))
    FreeCADGui.getMainWindow().removeEventFilter(watch)


def main():
    try:
        settle()
        if START == "dark":
            from_dark()
        else:
            run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(2500, main)
