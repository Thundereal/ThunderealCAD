"""The text of an overlaid task panel reads on what is painted behind it (register 899).

In the Classic look the overlaid Pad and Welding Symbol panels had near-white
text on the light blue box and on the light buttons: 1.0 to 1.2 to 1 (opwin,
2026-12-22, seen in the pictures of another row). Classic is a light theme
that names a dark overlay sheet, Dark-Outline.qss, for its dark 3D view (the
user, 2026-10-10); an overlaid task panel's ground is the theme's own panel
colour (the user, docs/HandsOnQueue.md entry 69, point c). So the sheet's
text stood on a ground it was not made for. Where that is so -- measured by
contrast, whatever the theme is called -- the panel's text, fields and lists
are the theme's now, as docked. A list's rows stand on the 3D view's colour there; where the
panel's text does not read on that, on the theme's ground for a list (also in
the Light look over a dark background: 1.9 to 1 before).

A plain Python panel with one of each: a label, a check box, a radio button, a
button, a text field, a spin box, a combo box, a table, and a label in a group
box. Every dock overlaid. The looks: Classic, Light, Dark, and Light with
Dark-Outline.qss chosen by hand; and Classic again after Dark, which kept
Dark's colours (register 1535); each with the theme's own 3D background and a
plain dark one, the overlay opaque and see-through (its eye).

Claims, for each kind in each of the twenty:
  - the text's colour against the commonest colour the main window shows
    around it is 4.4 to 1 or more. 4.5 is WCAG's; Dark-Outline.qss has its
    fields at 4.47 (#f0f0f0 on #6e6e6e) since before this row, and that is
    left as it was chosen;
  - pixels of about that colour are there: the text is drawn in it;
  - a button, a label, a check box or a radio button that is off is told from
    one that is on: its text stands out from its ground by 7 tenths of the
    other's or less; and it is still there to be seen, 1.4 to 1 or more;
and for each look: the window and the panel are as large as in the others, the
panel whole; and the overlay sheet the settings name is the one they named
before -- nothing stored is changed.

Pictures of the main window, <look>-<ground>-<mode>.png, go to notes.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FLOOR = 4.4
OFF = 1.4
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
WINDOW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow")
# the look's name, its theme, an overlay sheet chosen by hand
SIZES = []
LOOKS = (("Classic", "Classic", None), ("Light", "Light", None), ("Dark", "Dark", None),
         ("Classic-after-Dark", "Classic", None),
         ("Light-with-Dark-Outline", "Light", "Dark-Outline.qss"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    import shiboken6
    return w.metaObject().className() if shiboken6.isValid(w) else ""


class Panel:
    """One of each kind of widget with a text; self.parts names them"""

    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("One of each")
        lay = QtWidgets.QVBoxLayout(self.form)
        label = QtWidgets.QLabel("A label")
        check_box = QtWidgets.QCheckBox("A check box")
        radio = QtWidgets.QRadioButton("A radio button")
        button = QtWidgets.QPushButton("A button")
        edit = QtWidgets.QLineEdit("A text field")
        spin = QtWidgets.QSpinBox()
        spin.setMaximum(99999)
        spin.setValue(12345)
        combo = QtWidgets.QComboBox()
        combo.addItems(["A choice", "Another"])
        table = QtWidgets.QTableWidget(2, 1)
        table.horizontalHeader().hide()
        table.verticalHeader().hide()
        table.horizontalHeader().setStretchLastSection(True)
        table.setItem(0, 0, QtWidgets.QTableWidgetItem("First row"))
        table.setItem(1, 0, QtWidgets.QTableWidgetItem("Second row"))
        table.setMaximumHeight(70)
        table.setFocusPolicy(QtCore.Qt.NoFocus)
        group = QtWidgets.QGroupBox("A group")
        inner = QtWidgets.QLabel("A label in the group")
        QtWidgets.QVBoxLayout(group).addWidget(inner)
        # one that is off beside each of the first four, for the panel's height;
        # its text short, for its width
        self.off = []
        for kind, w in (("label", label), ("check box", check_box), ("radio button", radio),
                        ("button", button)):
            off = type(w)("Off")
            off.setEnabled(False)
            row = QtWidgets.QHBoxLayout()
            row.addWidget(w)
            row.addWidget(off)
            lay.addLayout(row)
            self.off.append((kind, w, off))
        for w in (edit, spin, combo, table, group):
            lay.addWidget(w)
        self.table = table
        self.parts = (("label", label), ("check box", check_box), ("radio button", radio),
                      ("button", button), ("text field", edit), ("spin box", spin.lineEdit()),
                      ("combo box", combo), ("label in a group box", inner))

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def reject(self):
        FreeCADGui.Control.closeDialog()
        return True


def luminance(c):
    parts = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
             for v in (c.redF(), c.greenF(), c.blueF())]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def text_colour(w):
    """The colour the widget writes in: its palette's, where a style sheet's
    colour is put too"""
    if isinstance(w, (QtWidgets.QPushButton, QtWidgets.QComboBox)):
        return w.palette().color(QtGui.QPalette.ButtonText)
    if isinstance(w, (QtWidgets.QLineEdit, QtWidgets.QTableWidget)):
        return w.palette().color(QtGui.QPalette.Text)
    return w.palette().color(QtGui.QPalette.WindowText)


def reads(where, kind, img, rect, ink):
    """rect: in the main window's coordinates"""
    scale = img.width() / mw().width()
    seen = {}
    for y in range(int((rect.top() + 3) * scale), int((rect.bottom() - 2) * scale)):
        for x in range(int((rect.left() + 3) * scale), int((rect.right() - 2) * scale)):
            if 0 <= x < img.width() and 0 <= y < img.height():
                rgb = img.pixel(x, y)
                seen[rgb] = seen.get(rgb, 0) + 1
    if not seen:
        return check("%s: the %s is shown" % (where, kind), False, rect.getRect())
    body = QtGui.QColor.fromRgb(max(seen, key=seen.get))
    ratio = contrast(ink, body)
    ok = check("%s: the %s reads on its ground" % (where, kind), ratio >= FLOOR,
               "%.2f to 1, %s on %s" % (ratio, ink.name(), body.name()))
    # an antialiased stroke may miss the full colour by a little
    drawn = sum(n for rgb, n in seen.items()
                if abs(QtGui.qRed(rgb) - ink.red()) + abs(QtGui.qGreen(rgb) - ink.green())
                + abs(QtGui.qBlue(rgb) - ink.blue()) <= 120)
    if ok:
        check("%s: the %s is drawn in that colour" % (where, kind), drawn >= 5,
              "%d pixels" % drawn)
    return ok


def stands_out(img, kind, w):
    """How far the pixel farthest from the commonest colour is from it, where the
    widget has its text: within a button's frame, past a box to check"""
    left, up = {"label": (0, 1), "button": (10, 6)}.get(kind, (24, 1))
    rect = shown_rect(w, w.rect().adjusted(left, up, -left if kind == "button" else 0, -up))
    scale = img.width() / mw().width()
    seen = {}
    for y in range(int(rect.top() * scale), int(rect.bottom() * scale)):
        for x in range(int(rect.left() * scale), int(rect.right() * scale)):
            rgb = img.pixel(x, y)
            seen[rgb] = seen.get(rgb, 0) + 1
    body = QtGui.QColor.fromRgb(max(seen, key=seen.get))
    return max(contrast(QtGui.QColor.fromRgb(rgb), body) for rgb in seen)


def shown_rect(w, inner=None):
    r = inner if inner is not None else w.rect()
    return QtCore.QRect(w.mapTo(mw(), r.topLeft()), r.size())


def overlays():
    return [w for w in mw().findChildren(QtWidgets.QTabWidget)
            if cls(w) == "Gui::OverlayTabWidget" and w.count()]


def in_overlay(w):
    while w is not None:
        if cls(w) == "Gui::OverlayTabWidget":
            return True
        w = w.parentWidget()
    return False


def task_area(w):
    while w is not None and not isinstance(w, QtWidgets.QScrollArea):
        w = w.parentWidget()
    return w


def see_through(on):
    for tab in overlays():
        for b in tab.findChildren(QtWidgets.QAbstractButton):
            if b.objectName() == "OBTN Transparent" and b.isChecked() != on:
                b.click()
                settle(0.3)
    settle(0.8)


def only_the_panel_and_the_tree():
    """The other docks closed: a theme leaves them in other places than the one
    before it, and the panel with less room"""
    for d in mw().findChildren(QtWidgets.QDockWidget):
        title = d.windowTitle()
        if d.isVisible() and title not in ("Tree view", "Task View", "Combo View", "Model"):
            d.close()
    settle(1)


def drag_to_size():
    """Every overlay at one size in every look, dragged by its size grip: the
    looks compare one to one, and the panel is whole"""
    sizes = {"OverlayLeft": 260, "OverlayRight": 320, "OverlayBottom": 170}
    for _ in range(2):
        for tab in overlays():
            want = sizes.get(tab.objectName())
            grip = next((g for g in tab.findChildren(QtWidgets.QWidget)
                         if cls(g) == "Gui::OverlaySizeGrip"), None)
            if want is None or grip is None:
                continue
            by = {"OverlayLeft": QtCore.QPoint(want - tab.width(), 0),
                  "OverlayRight": QtCore.QPoint(tab.width() - want, 0),
                  "OverlayBottom": QtCore.QPoint(0, tab.height() - want)}[tab.objectName()]
            edge = QtCore.QPoint(tab.width() if tab.objectName() == "OverlayLeft" else 0, 0)
            QtCore.QMetaObject.invokeMethod(
                grip, "dragMove", QtCore.Qt.DirectConnection,
                QtCore.Q_ARG(QtCore.QPoint, tab.mapToGlobal(edge + by)))
        settle(0.5)
    return sorted((t.objectName(), t.width() if t.objectName() != "OverlayBottom" else t.height())
                  for t in overlays())


def ground(dark):
    if dark:
        VIEW.SetBool("Simple", True)
        VIEW.SetBool("Gradient", False)
        VIEW.SetBool("RadialGradient", False)
        VIEW.SetUnsigned("BackgroundColor", 0x202020ff)
    settle(0.5)


def look(name, theme, sheet):
    check("%s: the look is applied" % name, FreeCADGui.applyTheme(theme))
    settle(2)
    if sheet:
        WINDOW.SetString("OverlayActiveStyleSheet", sheet)
        settle(1)
    named = WINDOW.GetString("OverlayActiveStyleSheet")
    panel = Panel()
    FreeCADGui.Control.showDialog(panel)
    settle(1.5)
    for _ in range(2):
        if in_overlay(panel.form):
            break
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(2)
    if not check("%s: the panel is in an overlay" % name, in_overlay(panel.form)):
        FreeCADGui.Control.closeDialog()
        return
    only_the_panel_and_the_tree()
    sizes = drag_to_size()
    area = task_area(panel.form)
    SIZES.append((mw().width(), mw().height(), dict(sizes).get("OverlayRight")))
    check("%s: the window and the panel are as large as in the first look" % name,
          SIZES[-1] == SIZES[0], (SIZES[-1], SIZES[0], sizes))
    whole = area is not None and area.verticalScrollBar().maximum() == 0
    check("%s: the whole panel is shown, not scrolled" % name, whole,
          area.verticalScrollBar().maximum() if area is not None else "no scroll area")
    ok = next((b for b in mw().findChildren(QtWidgets.QDialogButtonBox)
               if b.isVisible() and in_overlay(b)), None)
    for dark in (False, True):
        ground(dark)
        for clear in (False, True):
            see_through(clear)
            # an overlay that has the focus is solid, unless its eye is on
            if clear:
                mw().centralWidget().setFocus()
            else:
                panel.parts[4][1].setFocus()
            settle(0.8)
            where = "%s, %s ground, %s" % (name, "dark" if dark else "own",
                                           "see-through" if clear else "opaque")
            img = mw().grab().toImage()
            img.save(os.path.join(OUT, "%s-%s-%s.png" % (
                name, "dark" if dark else "own", "seethrough" if clear else "opaque")))
            for kind, w in panel.parts:
                reads(where, kind, img, shown_rect(w), text_colour(w))
            for kind, on, off in panel.off:
                dim, full = (stands_out(img, kind, w) for w in (off, on))
                check("%s: a %s that is off looks it" % (where, kind),
                      OFF <= dim <= 0.7 * full, "%.2f to 1, one that is on %.2f" % (dim, full))
            for row, kind in enumerate(("table's first row", "table's second row")):
                cell = panel.table.visualItemRect(panel.table.item(row, 0))
                reads(where, kind, img, shown_rect(panel.table.viewport(), cell),
                      text_colour(panel.table))
            if ok is not None:
                cancel = ok.button(QtWidgets.QDialogButtonBox.Cancel)
                reads(where, "Cancel button", img, shown_rect(cancel), text_colour(cancel))
    check("%s: the overlay sheet the settings name is as it was" % name,
          WINDOW.GetString("OverlayActiveStyleSheet") == named, named)
    FreeCADGui.Control.closeDialog()
    settle(1)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        mw().resize(1400, 960)
        doc = FreeCAD.newDocument("PanelText")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle(1)
        for one in LOOKS:
            look(*one)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
