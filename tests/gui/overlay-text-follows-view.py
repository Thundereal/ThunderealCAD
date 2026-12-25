"""The texts of an overlaid panel read on any 3D background, without an outline (register 923, 944).

A theme names the overlay's style sheet for its own 3D background. Over another
one a tree's names, a label, a tab had the colour of what is behind them, 1.1
to 1, and an outline that was drawn around a label's box, not its letters.
Classic, light with a dark sheet, had near-white on its light buttons.

The looks Dark, Light and Classic, the panels overlaid and see-through, over
the look's own 3D background, black, white and a middle grey. Each widget is
drawn by itself on that background, so that no outline is read for its text.
Read are the tree's names, the property view's, the headers, and in a panel as
an addon makes one a label, a check box, a radio button, a group box's title,
buttons, a list, a table, tabs. Claims:
  - each is 4.3 to 1 or more against its ground; 2.9 over the grey, on which
    the user chose the Dark theme's look as it is, and there not asked of a tab
    that is not the chosen one;
  - a button, a check box, a radio button, a label or a tool button that is off
    is told from one that is on: its text stands out from its ground by 7 tenths
    of the other's or less; and it is still there to be seen, 1.4 to 1 or more
    (macOS's own docked one is 1.6). On Windows in each of its styles: the one of
    Windows 11 draws a button that is off see-through (register 1168);
  - with a sheet of the user's own the texts keep its colour over white;
  - a grey near the bound does not turn the Dark theme's panels over and back:
    turned at #909090 they stay so at #8c8c8c and #808080, till #7c7c7c.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import time
import traceback
from collections import Counter

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
WINDOW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow")
READS, GREY, OFF = 4.3, 2.9, 1.4


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds, limit=60):
    """So long with nothing of weight done: a sheet laid on the panels holds the
    program for seconds on a busy computer, and what it leads to comes after"""
    begun = time.monotonic()
    end = begun + seconds
    while time.monotonic() < end:
        turn = time.monotonic()
        QtWidgets.QApplication.processEvents()
        now = time.monotonic()
        if now - turn > 0.2 and now - begun < limit:
            end = now + seconds
        time.sleep(0.01)


def wait(done, limit=30):
    """Until it is so, or the limit"""
    end = time.monotonic() + limit
    while not done() and time.monotonic() < end:
        settle(0.1)


def looks(*themes):
    """(name, theme, style) of each look: Classic, the platform's own controls, in
    every Windows style that Qt has, for the one of Windows 11 looks another way
    than Windows 10's; elsewhere, and any other theme, as it is"""
    windows = [k for k in QtWidgets.QStyleFactory.keys()
               if k.lower().startswith("windows") and k.lower() != "windows"]
    for theme in themes:
        for style in (windows if theme == "Classic" else []) or [""]:
            yield theme + (" (%s)" % style if style else ""), theme, style


def look(name, theme, style):
    """The look applied"""
    done = check("%s: the look is applied" % name, FreeCADGui.applyTheme(theme))
    if style:
        settle(1)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow").SetString(
            "QtStyle", style)
    settle(2)
    return done


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    import shiboken6
    return w.metaObject().className() if shiboken6.isValid(w) else ""


def overlay_of(w):
    while w is not None:
        if cls(w) == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return None


def of_class(name):
    return next((w for w in mw().findChildren(QtWidgets.QWidget)
                 if cls(w) == name and w.isVisible()), None)


def luminance(rgb):
    def lin(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (0.2126 * lin((rgb >> 16) & 255) + 0.7152 * lin((rgb >> 8) & 255)
            + 0.0722 * lin(rgb & 255))


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def behind(widget):
    """The 3D view's colour where the panel of the widget is"""
    if VIEW.GetBool("Gradient", True):
        bottom = overlay_of(widget).objectName() == "OverlayBottom"
        packed = VIEW.GetUnsigned("BackgroundColor3" if bottom else "BackgroundColor2", 0)
    else:
        packed = VIEW.GetUnsigned("BackgroundColor", 0)
    return QtGui.QColor((packed >> 24) & 255, (packed >> 16) & 255, (packed >> 8) & 255)


def read(widget, rect):
    """The contrast of what is written in rect, the widget drawn by itself"""
    image = QtGui.QImage(widget.size(), QtGui.QImage.Format_RGB32)
    image.fill(behind(widget))
    widget.render(image, QtCore.QPoint(), QtGui.QRegion(),
                  QtWidgets.QWidget.RenderFlag.DrawChildren)
    rect = rect & image.rect()
    seen = Counter()
    for y in range(rect.top(), rect.bottom() + 1):
        for x in range(rect.left(), rect.right() + 1):
            seen[image.pixel(x, y) & 0xffffff] += 1
    if not seen:
        return 0.0, 0, 0
    ground = seen.most_common(1)[0][0]
    ink = max(seen, key=lambda c: contrast(c, ground))
    return contrast(ground, ink), ground, ink


def item(view, index):
    """The place of an item's text in the viewport"""
    return view.visualRect(index).adjusted(1, 2, -1, -2)


SINGLE = ("label", "check box", "radio button", "button", "tool button")


def written(what, widget):
    """The place of the text of one of those, past a box to check"""
    return widget.rect().adjusted(24 if "box" in what or "radio" in what else 5, 4, -5, -4)


def panel():
    """A panel as an addon makes one: plain widgets, no style of its own"""
    dock = QtWidgets.QDockWidget("Plain", mw())
    dock.setObjectName("PlainPanel923")
    page = QtWidgets.QWidget()
    layout = QtWidgets.QVBoxLayout(page)
    box = QtWidgets.QGroupBox("Group box")
    QtWidgets.QVBoxLayout(box).addWidget(QtWidgets.QLabel("Label in it"))
    names = QtWidgets.QListWidget()
    names.addItems(["A row", "Another row"])
    table = QtWidgets.QTableWidget(2, 1)
    table.setHorizontalHeaderLabels(["One"])
    table.setItem(0, 0, QtWidgets.QTableWidgetItem("cell"))
    tabs = QtWidgets.QTabWidget()
    tabs.addTab(QtWidgets.QWidget(), "Chosen")
    tabs.addTab(QtWidgets.QWidget(), "Other")
    parts = {
        "label": QtWidgets.QLabel("Label"),
        "check box": QtWidgets.QCheckBox("Check box"),
        "radio button": QtWidgets.QRadioButton("Radio button"),
        "button": QtWidgets.QPushButton("Button"),
        "tool button": QtWidgets.QToolButton(),
        "group box": box,
        "list": names,
        "table": table,
        "tabs": tabs,
    }
    parts["tool button"].setText("Tool")
    for part in parts.values():
        layout.addWidget(part)
    for what in SINGLE:
        off = type(parts[what])()
        off.setText(parts[what].text())
        off.setEnabled(False)
        layout.addWidget(off)
        parts[what + " that is off"] = off
    dock.setWidget(page)
    mw().addDockWidget(QtCore.Qt.RightDockWidgetArea, dock)
    dock.show()
    return parts


def texts(parts):
    """(what, contrast, ground, ink) of every text read"""
    found = []

    def add(what, widget, rect):
        found.append((what,) + read(widget, rect))

    for what in SINGLE:
        add(what, parts[what], written(what, parts[what]))
    box = parts["group box"]
    option = QtWidgets.QStyleOptionGroupBox()
    option.initFrom(box)
    option.text = box.title()
    option.subControls = QtWidgets.QStyle.SC_GroupBoxLabel | QtWidgets.QStyle.SC_GroupBoxFrame
    add("group box title", box, box.style().subControlRect(
        QtWidgets.QStyle.CC_GroupBox, option, QtWidgets.QStyle.SC_GroupBoxLabel, box))
    inner = box.findChild(QtWidgets.QLabel)
    add("label in a group box", inner, inner.rect())
    names, table = parts["list"], parts["table"]
    for row in range(names.count()):
        add("list row %d" % (row + 1), names.viewport(), item(names, names.model().index(row, 0)))
    add("table cell", table.viewport(), item(table, table.model().index(0, 0)))
    head = table.horizontalHeader()
    add("table header", head.viewport(), QtCore.QRect(4, 4, head.sectionSize(0) - 8,
                                                      head.height() - 8))
    bar = parts["tabs"].tabBar()
    for i in range(bar.count()):
        add("tab '%s'" % bar.tabText(i), bar, bar.tabRect(i).adjusted(5, 4, -5, -4))
    for kind, name in (("tree", "Gui::TreeWidget"),
                       ("property", "Gui::PropertyEditor::PropertyEditor")):
        view = of_class(name)
        if view is None:
            check("the %s view is shown" % kind, False)
            continue
        index, rows = view.model().index(0, 0), 0
        while index.isValid() and rows < 6:
            r = view.visualRect(index)
            if r.top() >= 0 and r.bottom() < view.viewport().height() and index.data():
                what = "%s '%s'" % (kind, index.data())
                add(what, view.viewport(), item(view, index))
                if kind == "tree":
                    # its icons are there too, black and white among them: the
                    # colour the names are drawn in
                    _, _, ground, _ = found.pop()
                    ink = view.palette().color(QtGui.QPalette.Text).rgb() & 0xffffff
                    found.append((what, contrast(ground, ink), ground, ink))
                rows += 1
            index = view.indexBelow(index)
    return found


def off_and_on(parts, what):
    """The contrast of the text of the one that is off, and of the one that is on"""
    return [read(w, written(what, w))[0] for w in (parts[what + " that is off"], parts[what])]


def over(ground, kept={}):
    keys = ("Gradient", "RadialGradient", "Simple")
    if not kept or ground is None:
        kept.update({k: VIEW.GetBool(k) for k in keys}, colour=VIEW.GetUnsigned("BackgroundColor"))
        if ground is None:
            return
    plain = ground != "own"
    for k in keys:
        VIEW.SetBool(k, k == "Simple" if plain else kept[k])
    VIEW.SetUnsigned("BackgroundColor", int(ground + "ff", 16) if plain else kept["colour"])
    settle(1.2)


def overlaid():
    """Every panel overlaid and see-through. A theme overlays some and leaves
    the rest docked, and the command turns all of them over together"""
    for _ in range(5):
        docks = mw().findChildren(QtWidgets.QDockWidget)
        if all(overlay_of(d.widget()) for d in docks):
            return True
        for d in docks:
            d.show()
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(2)
    return False


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        mw().resize(1500, 1100)
        FreeCADGui.activateWorkbench("PartWorkbench")
        settle(1.5)
        parts = panel()
        doc = FreeCAD.newDocument("Texts")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        box.ViewObject.Visibility = False
        for shown, theme, style in looks("Classic", "Dark", "Light"):
            look(shown, theme, style)
            if not check("%s: the panels are overlaid" % shown, overlaid()):
                continue
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(doc.Name, "Box")
            settle(1)
            of_class("Gui::TreeWidget").expandAll()
            of_class("Gui::PropertyEditor::PropertyEditor").clearSelection()
            over(None)
            for ground in ("own", "000000", "ffffff", "8c8c8c"):
                over(ground)
                floor = GREY if ground == "8c8c8c" else READS
                mw().grab().save(os.path.join(OUT, "%s-%s.png" % (shown, ground)))
                for what, ratio, below, ink in texts(parts):
                    if what == "tree 'Box'":
                        continue  # selected, on the selection's colour
                    if what == "tab 'Other'" and ground == "8c8c8c":
                        continue  # dimmer than the chosen one, on purpose
                    check("%s over %s: %s reads" % (shown, ground, what), ratio >= floor,
                          "%.2f to 1, #%06x on #%06x" % (ratio, ink, below))
                for what in SINGLE:
                    off, on = off_and_on(parts, what)
                    check("%s over %s: a %s that is off looks it" % (shown, ground, what),
                          OFF <= off <= 0.7 * on, "%.2f to 1, one that is on %.2f" % (off, on))
            if theme == "Dark":
                seen = []
                for grey in ("7c", "8c", "90", "8c", "90", "80", "7c", "8c"):
                    over(grey * 3)
                    ink = parts["label"].palette().color(QtGui.QPalette.WindowText)
                    seen.append(grey + (" light" if ink.lightness() > 127 else " dark"))
                check("Dark: the text turns once at a bound, with a margin before it is back",
                      seen == ["7c light", "8c light", "90 dark", "8c dark", "90 dark",
                               "80 dark", "7c light", "8c light"], seen)
                named = WINDOW.GetString("OverlayActiveStyleSheet")
                with open(os.path.join(FreeCAD.getResourceDir(), "Gui", "Stylesheets", "overlay",
                                       named), encoding="utf-8") as f:
                    sheet = f.read()
                own = os.path.join(OUT, "mine.qss")
                with open(own, "w", encoding="utf-8") as f:
                    f.write(sheet)
                over("ffffff")
                WINDOW.SetString("OverlayActiveStyleSheet", own)
                def label_ink():
                    return parts["label"].palette().color(QtGui.QPalette.WindowText).name()

                wait(lambda: label_ink() == "#f0f0f0")
                settle(1.5)
                check("Dark over white: a sheet of the user's own keeps its text colour",
                      label_ink() == "#f0f0f0", label_ink())
                WINDOW.SetString("OverlayActiveStyleSheet", named)
                settle(1)
            over("own")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
