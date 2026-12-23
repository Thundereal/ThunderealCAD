"""The Classic theme applied after Dark looks as it does from the start.

Register 985. Dark and Light choose FreeCAD's own widget style, Classic the
platform's ("System"). The program kept the platform style's name to go back to
it, but asked for the name after it had wrapped that style in one of its own,
which has none: Classic after Dark found no style by that name and left
FreeCAD's until the program was started again -- other buttons, boxes and tabs
than the same theme shows after a start, and separators of six pixels between
the docks where macOS has one.

Claims, with a sheet of ordinary controls drawn under each theme:
  - Classic applied at the start changes nothing: that is what Classic is;
  - Dark's controls are not Classic's: the row can tell them apart;
  - Classic after Dark: the sizes the style gives are Classic's, and so is the
    picture of the controls, to the pixel; the menu bar's items are as high;
  - the same after Light, and after Dark a second time.

Run through scripts/gui-test.sh.
"""
import os
import time
import traceback

import FreeCAD  # noqa: F401
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
S = QtWidgets.QStyle
METRICS = {
    "separator between docks": S.PM_DockWidgetSeparatorExtent,
    "button margin": S.PM_ButtonMargin,
    "check box": S.PM_IndicatorWidth,
    "radio button": S.PM_ExclusiveIndicatorWidth,
    "scroll bar": S.PM_ScrollBarExtent,
    "slider": S.PM_SliderThickness,
    "tab's space": S.PM_TabBarTabHSpace,
    "splitter": S.PM_SplitterWidth,
    "margin of a layout": S.PM_LayoutLeftMargin,
    "frame": S.PM_DefaultFrameWidth,
}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return bool(cond)


def settle(ms):
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 20)
        time.sleep(0.005)


def controls():
    """A sheet of controls, never shown: no pointer, no focus, nothing that moves"""
    w = QtWidgets.QWidget()
    form = QtWidgets.QVBoxLayout(w)
    form.addWidget(QtWidgets.QPushButton("Button"))
    for kind in (QtWidgets.QCheckBox, QtWidgets.QRadioButton):
        for on in (False, True):
            box = kind("Choice")
            box.setAutoExclusive(False)
            box.setChecked(on)
            form.addWidget(box)
    combo = QtWidgets.QComboBox()
    combo.addItems(["One", "Two"])
    form.addWidget(combo)
    form.addWidget(QtWidgets.QSpinBox())
    form.addWidget(QtWidgets.QLineEdit("Text"))
    slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
    slider.setValue(40)
    form.addWidget(slider)
    tabs = QtWidgets.QTabWidget()
    tabs.addTab(QtWidgets.QLabel("Page"), "First")
    tabs.addTab(QtWidgets.QLabel("Page"), "Second")
    form.addWidget(tabs)
    group = QtWidgets.QGroupBox("Group")
    QtWidgets.QVBoxLayout(group).addWidget(QtWidgets.QLabel("Inside"))
    form.addWidget(group)
    w.resize(320, 480)
    return w


def look(tag):
    settle(300)
    style = FreeCADGui.getMainWindow().style()
    sizes = {k: style.pixelMetric(m, None, FreeCADGui.getMainWindow()) for k, m in METRICS.items()}
    bar = FreeCADGui.getMainWindow().menuBar()
    sizes["menu bar item"] = max([bar.actionGeometry(a).height() for a in bar.actions()] or [0])
    w = controls()
    w.ensurePolished()
    picture = w.grab().toImage().convertToFormat(QtGui.QImage.Format_ARGB32)
    w.deleteLater()
    picture.save(os.path.join(OUT, tag.replace(" ", "-") + ".png"))
    note("INFO %s: %s" % (tag, sizes))
    return sizes, picture


def differing(a, b):
    """How many pixels of the two pictures are not the same"""
    if a.size() != b.size():
        return "sizes %s and %s" % (a.size().toTuple(), b.size().toTuple())
    return sum(1 for y in range(a.height()) for x in range(a.width())
               if a.pixel(x, y) != b.pixel(x, y))


def apply(theme):
    if not check("%s applies" % theme, FreeCADGui.applyTheme(theme)):
        raise RuntimeError("no theme " + theme)
    settle(2500)


def run():
    start = look("at the start")
    apply("Classic")
    classic = look("Classic at the start")
    check("Classic at the start changes no size of the controls", classic[0] == start[0],
          {k: (start[0][k], v) for k, v in classic[0].items() if v != start[0][k]})
    for n, theme in enumerate(("Dark", "Light", "Dark")):
        apply(theme)
        other = look("%d %s" % (n + 1, theme))
        check("%s: the row can tell its controls from Classic's" % theme,
              differing(classic[1], other[1]) != 0)
        apply("Classic")
        back = look("%d Classic after %s" % (n + 1, theme))
        check("Classic after %s: the style's sizes are Classic's" % theme, back[0] == classic[0],
              {k: (classic[0][k], v) for k, v in back[0].items() if v != classic[0][k]})
        d = differing(classic[1], back[1])
        check("Classic after %s: the controls are drawn as Classic's" % theme, d == 0,
              "%s pixels differ" % d)


def main():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(2500, main)
