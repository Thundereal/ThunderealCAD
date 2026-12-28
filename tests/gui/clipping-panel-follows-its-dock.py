# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Clipping panel is as wide as its dock, and nothing in it is cut (register 1307).

Its contents asked for 421 pixels, for three number fields side by side that were made for a
number of ten digits. A dock is narrower than that as a rule, and there nothing followed its width
but what was cut. In a wider one the offsets stayed as they were, beside an empty space that grew.
And a dock narrower than the panel's buttons cut the panel with no bar to reach the rest.
Claims, docked and floating, in the themes Classic, Light and Dark:
  1. wider, the offsets, the direction, the angles, the file of the hatch and the sliders are all
     wider than they were;
  2. at the least width the panel asks for, and that is one a dock has, no part of it is cut or
     covered, no text is cut, and there is no horizontal bar;
  3. narrower than that there is one, and it reaches what is not in sight;
  4. as an overlay the panel is as wide as the overlay, or has the bar.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
OFFSETS = ["clipX", "clipY", "clipZ", "clipView"]
GROW = OFFSETS + ["dirX", "dirY", "dirZ", "angleX", "angleY", "editHatchTexture",
                  "sliderIntensity", "spinBoxPlaneSize", "spinBoxHatchScale"]
A_DOCK_HAS = 360
PICTURES = {"narrow": (A_DOCK_HAS, 860), "wide": (700, 860)}  # one size for every theme


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.4):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.01)


class Panel:
    def __init__(self):
        areas = [w for w in QtWidgets.QApplication.allWidgets()
                 if w.objectName() == "ClippingScrollArea"]
        self.inner = areas[0]
        self.dialog = self.inner.parentWidget()
        self.outer = self.dialog.parentWidget().parentWidget()
        self.dock = self.outer
        while not isinstance(self.dock, QtWidgets.QDockWidget):
            self.dock = self.dock.parentWidget()

    def part(self, name):
        return self.dialog.findChild(QtWidgets.QWidget, name)

    def widths(self):
        return {n: self.part(n).width() for n in GROW}

    def least(self):
        return self.dialog.minimumSizeHint().width()

    def parts(self):
        kinds = (QtWidgets.QAbstractButton, QtWidgets.QLabel, QtWidgets.QAbstractSpinBox,
                 QtWidgets.QAbstractSlider)
        for w in self.dialog.findChildren(QtWidgets.QWidget):
            if isinstance(w, kinds) and w.isVisibleTo(self.dialog) \
                    and not isinstance(w, QtWidgets.QScrollBar) \
                    and not isinstance(w.parentWidget(), QtWidgets.QAbstractSpinBox):
                yield w

    def cut(self):
        """What ends past the sight of the area it is in"""
        found = []
        for w in self.parts():
            inside = self.inner.widget().isAncestorOf(w)
            for area in ([self.inner] if inside else []) + [self.outer]:
                port = area.viewport()
                right = w.mapTo(area, QtCore.QPoint(w.width(), 0)).x() - port.x()
                if right > port.width():
                    found.append("%s by %d" % (w.objectName() or w.text(), right - port.width()))
                    break
        return found

    def squeezed(self):
        """The buttons, boxes and labels with less room than their text"""
        return ["%s %d of %d" % (w.text(), w.width(), w.minimumSizeHint().width())
                for w in self.parts()
                if isinstance(w, (QtWidgets.QAbstractButton, QtWidgets.QLabel))
                and w.text().strip(".")  # not the one that opens a file dialog
                and w.width() < w.minimumSizeHint().width()]

    def hidden(self):
        """The areas with something out of sight across and no bar to it: their own, or
        the one an overlay lays over them, which shows with the pointer near"""
        def laid(area):
            return any(b.objectName() == "OverlayScrollBarH" and b.parentWidget() == area
                       and b.maximum() > 0 for b in area.findChildren(QtWidgets.QScrollBar))

        return [a.objectName() or "the page" for a in (self.inner, self.outer)
                if a.horizontalScrollBar().maximum() > 0
                and not a.horizontalScrollBar().isVisible() and not laid(a)]

    def bars(self):
        return [a.horizontalScrollBar().isVisible() for a in (self.inner, self.outer)]


def widthOf(panel, width, floating):
    """The panel given `width` pixels, whatever is around it"""
    if floating:
        extra = panel.dock.width() - panel.outer.width()
        panel.dock.resize(width + extra, 800)
    else:
        FreeCADGui.getMainWindow().resizeDocks([panel.dock], [width], QtCore.Qt.Horizontal)
    settle()
    return panel.outer.width()


def pictures(panel, tag, floating):
    """The panel alone, at the sizes every theme's pictures have, every row in sight"""
    for name, (width, height) in PICTURES.items():
        if not floating:
            FreeCADGui.getMainWindow().resizeDocks([panel.dock], [height + 40],
                                                   QtCore.Qt.Vertical)
        widthOf(panel, width, floating)
        if floating:
            panel.dock.resize(panel.dock.width(),
                              height + panel.dock.height() - panel.outer.height())
            settle()
        picture = panel.outer.grab()
        picture.save(os.path.join(OUT, "%s-%s.png" % (tag.replace(" ", "-"), name)))
        note("INFO %s %s: %d x %d, rows out of sight below: %d and %d"
             % (tag, name, panel.outer.width(), panel.outer.height(),
                panel.inner.verticalScrollBar().maximum(),
                panel.outer.verticalScrollBar().maximum()))


def follows(tag, floating):
    panel = Panel()
    least = panel.least()
    check("2 %s: the least width is one a dock has" % tag, least <= A_DOCK_HAS, least)
    got = []
    seen = []
    for width in (least, least + 100, least + 350):
        got.append(widthOf(panel, width, floating))
        seen.append(panel.widths())
    check("1 %s: the instrument: three widths" % tag, got[0] < got[1] < got[2], got)
    for a, b in ((0, 1), (1, 2)):
        stay = [n for n in GROW if seen[b][n] <= seen[a][n]]
        check("1 %s: from %d to %d all the fields grow" % (tag, got[a], got[b]), not stay, stay)
    at = widthOf(panel, least, floating)
    check("2 %s: at its least width no part is cut" % tag, not panel.cut(), (at, panel.cut()[:6]))
    check("2 %s: nor a text" % tag, not panel.squeezed(), panel.squeezed()[:6])
    check("2 %s: nor is there a bar" % tag, not any(panel.bars()), panel.bars())
    pictures(panel, tag, floating)
    if not floating:
        return
    at = widthOf(panel, least - 60, floating)
    check("3 %s: the instrument: narrower than that" % tag, at < least, (at, least))
    check("3 %s: narrower there is one bar" % tag,
          panel.bars().count(True) == 1 and not panel.hidden(), (panel.bars(), panel.hidden()))
    for area in (panel.inner, panel.outer):
        bar = area.horizontalScrollBar()
        bar.setValue(bar.maximum())
    settle(0.2)
    check("3 %s: which reaches the rest" % tag, not panel.cut(), panel.cut()[:6])


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.resize(1500, 1200)
        for theme in ("Classic", "Light", "Dark"):
            check("%s: the theme applies" % theme, FreeCADGui.applyTheme(theme))
            settle(1.0)
            doc = FreeCAD.newDocument("Clip")
            doc.addObject("Part::Box", "Box")
            doc.recompute()
            FreeCADGui.runCommand("Std_ToggleClipPlane")
            settle(1.0)
            panel = Panel()
            follows(theme + " docked", False)
            panel.dock.setFloating(True)
            settle()
            follows(theme + " floating", True)
            panel.dock.setFloating(False)
            settle()
            panel.dock.activateWindow()
            panel.dock.setFocus()
            settle()
            FreeCADGui.runCommand("Std_DockOverlayToggle")
            settle(1.0)
            over = panel.dock.parentWidget().metaObject().className()
            if check("4 %s: the instrument: it is an overlay" % theme, "Overlay" in over, over):
                check("4 %s: as wide as the overlay, or a bar" % theme,
                      not panel.hidden(), (panel.outer.width(), panel.least(), panel.hidden()))
                panel.dock.grab().save(os.path.join(OUT, theme + "-overlay.png"))
                FreeCADGui.runCommand("Std_DockOverlayToggle")
                settle()
            FreeCAD.closeDocument(doc.Name)
            settle(1.0)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
