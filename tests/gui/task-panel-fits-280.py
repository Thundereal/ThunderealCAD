"""Every workbench's task panel can be made 280 px wide, not PartDesign's alone (register 1116).

A panel's width is that of its form; the dock around it is 64 px wider. Of 289
kinds of panel 57 % fitted in 280 px. What held the others, and is claimed here
on a panel made for it, and on panels of six workbenches:
  - a page of a tab widget that is not shown was counted, the widest of them:
    only the one shown counts, the wide one once it is shown;
  - a number field took 180 px whatever its value: now its value whole;
  - a long text was a least width: it may end in "...", its tool tip has it all;
  - a long text with tags in it cannot end so: it is wrapped;
  - the solver's message asked for 320 px by itself: it goes on in a second line;
  - the title of a box of other widgets: it may end in "..." as a long text;
  - a long line by itself goes on in a second one, none of it lost;
  - a look with wide margins for a button's text put them round an icon alone;
  - a widget whose code says it needs less than its layout had its parts one
    over the other.
Found while that was built, and claimed too:
  - a form's field goes below its name where a row has no room for both, and at
    no width does a field run past the edge;
  - a line edit's text is whole while there is room for it, as a number is;
  - a panel asks for its own width from the first moment: one it asked for a
    moment only took the dock past the window's edge, and it stayed there;
  - the box of a panel that is being folded does not hold it;
  - a form that asks for nothing (Surface's Filling) or has its parts at fixed
    places (FEM's results) is not cut.
  - a number is never cut inside its field, nor a choice left without a letter:
    a field's own least width of 50 px was, and a look's wide frame.
And what must stay: opened, a panel shows its texts whole; a button held narrow
by its maximum keeps that; what a panel's own code places keeps its place.

The dock is made as narrow as it goes, as a drag of its edge makes it.
Run through scripts/gui-test.cmd (Windows) or scripts/gui-test.sh (xvfb).
"""
import os
import sys
import re
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
# task-panel-fits-280-light.py is this one in the other look, beside it
LOOK = os.environ.get("FITS280_LOOK", "Classic")
# the panels with each of their tabs and choices used, in place of all the others
CHOICES = "FITS280_CHOICES" in os.environ
MOST = 280  # the form
AROUND = 64  # the box, the page and the dock around it
# The panels that macOS's own controls, wider than elsewhere, or its texts keep over that, and
# how wide the dock is with them (register 1469): so a panel that grows is still seen
ON_MAC = {
    "Classic": {
        "CAM_MillFacing": 366,
        "CAM_Deburr": 360,
        "TechDraw_SectionView": 351,
        "Std_RenderSettings": 372,
        "CAM_Profile, Heights": 355,
        "CAM_Adaptive, Heights": 355,
        "CAM_Adaptive, Operation": 359,
        "Draft_SetStyle, Annotation": 359,
        "FEM_ConstraintElectromagnetic, Electromagnetic potential": 346,
        "Part_Fillet, ('filletType', 'Variable Radius')": 363,
        "Part_Chamfer, ('filletType', 'Two distances')": 365,
        "MeshPart_Mesher, Mefisto": 357,
        "MeshPart_Mesher, Netgen": 351,
    },
    "Light": {
        "Surface_GeomFillSurface": 360,
        "CAM_Profile, Heights": 351,
        "CAM_Adaptive, Heights": 351,
        "Part_Fillet, ('filletType', 'Variable Radius')": 348,
        "Part_Chamfer, ('filletType', 'Two distances')": 350,
    },
} if sys.platform == "darwin" else {}
# Windows' own look puts the two arrows of a number side by side, 56 px beside it: a panel of
# two columns of numbers with their units could go to 344 px by a cut number only (1116)
ON_WINDOWS = {
    "Classic": {"FEM_ConstraintElectromagnetic, Electromagnetic potential": 383},
} if sys.platform == "win32" else {}
# and what a native control's rectangle, or a line of text, goes past an edge there
PAST = 3 if ON_MAC else 1
# squeezed by 3 px there: the lowest of its letters are cut
SQUEEZED_ON_MAC = ("accuracyPerformanceLabel",) if ON_MAC else ()
V = App.Vector
LINE = "Select any number of 5- and 6-faced solids of the part"
TITLE = "Attachment Offset (inactive - not attached):"
LONG = "Respect only triangles with normals facing the screen"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def first_moment():
    """The first 50 ms, and ten turns of the program at least: on a busy box
    50 ms were one turn, and the window was not laid out for the panel yet"""
    settle(0.05)
    for _ in range(10):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def cls(w):
    return w.metaObject().className()


def dock():
    for d in Gui.getMainWindow().findChildren(QtWidgets.QDockWidget):
        if d.widget() is not None and d.widget().objectName() == "Combo View":
            return d
    return None


def narrow(to=100):
    """The dock as narrow as the panel lets it, or `to`: its width"""
    Gui.getMainWindow().resizeDocks([dock()], [to], QtCore.Qt.Horizontal)
    settle(0.8)
    return dock().width()


def widest(name):
    """How wide the dock may be with this panel at its least width"""
    return max(MOST + AROUND, (ON_MAC or ON_WINDOWS).get(LOOK, {}).get(name, 0) + 4)


def laid(w):
    """The rectangle a layout goes by for a widget, in its parent: the widget's own, but for a
    native control of macOS, which is drawn in less and may lie some pixels on its neighbour"""
    return QtWidgets.QWidgetItem(w).geometry()


def beyond():
    """What the panel shows past the edge of what holds it, which cuts it: a number, a text"""
    out = []
    kinds = (QtWidgets.QAbstractButton, QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox,
             QtWidgets.QLabel)
    for w in dock().findChildren(QtWidgets.QWidget):
        if not isinstance(w, kinds) or not w.isVisible() or cls(w.window()) != "Gui::MainWindow":
            continue
        p, scrolls = w.parentWidget(), False
        corner = laid(w).bottomRight() + QtCore.QPoint(1, 1) - w.pos()
        while p is not None and not isinstance(p, (QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox,
                                                   QtWidgets.QLineEdit, QtWidgets.QAbstractItemView,
                                                   QtWidgets.QDockWidget)):
            end = w.mapTo(p, corner)
            # down a page may be scrolled, across it is not to be
            scrolls = scrolls or isinstance(p.parentWidget(), QtWidgets.QAbstractScrollArea)
            if end.x() > p.width() + PAST or (end.y() > p.height() + 1 and not scrolls):
                out.append("%s %s ends at %d, %d of %s %s %d, %d" % (
                    cls(w), w.objectName(), end.x(), end.y(), cls(p), p.objectName(), p.width(),
                    p.height()))
                break
            p = p.parentWidget()
    return out


def unread():
    """The numbers cut inside their field, and the choices that show no letter: none
    of them runs past an edge, and none can be read"""
    out = []
    for w in dock().findChildren(QtWidgets.QWidget):
        if not w.isVisible() or cls(w.window()) != "Gui::MainWindow":
            continue
        fm = w.fontMetrics()
        if isinstance(w, QtWidgets.QComboBox):
            text = w.currentText()
            if not text or w.isEditable():
                continue
            option = QtWidgets.QStyleOptionComboBox()
            w.initStyleOption(option)
            has = w.style().subControlRect(QtWidgets.QStyle.CC_ComboBox, option,
                                           QtWidgets.QStyle.SC_ComboBoxEditField, w).width()
            if not option.currentIcon.isNull():
                has -= w.iconSize().width() + 4
            takes = min(fm.horizontalAdvance(text), fm.horizontalAdvance(text[:2] + "..."))
        elif isinstance(w, QtWidgets.QLineEdit):
            spin = isinstance(w.parentWidget(), QtWidgets.QAbstractSpinBox)
            if not w.text() or not (spin or cls(w) == "Gui::InputField"
                                    or w.objectName() == "leVectorDisplay"):
                continue
            text, has = w.text(), w.width()
            if not spin:
                option = QtWidgets.QStyleOptionFrame()
                w.initStyleOption(option)
                has = w.style().subElementRect(QtWidgets.QStyle.SE_LineEditContents, option,
                                               w).width()
            has -= w.textMargins().left() + w.textMargins().right() + 4
            takes = fm.horizontalAdvance(text)
        elif cls(w) == "Gui::UrlLabel" and re.match(r"\d+ \w+$", w.text()):
            # the sketch's "16 DoF", which read "1..."
            text, has = w.text(), w.width() - 2 * w.margin()
            takes = fm.horizontalAdvance(text)
        else:
            continue
        if takes > has + 1:
            out.append((w.objectName() or cls(w.parentWidget()), text, takes, has))
    return out


def alike():
    """The names side by side that show the same letters now: "Displacement X" and
    "Displacement Y" were both "Dis..." """
    shown = {}
    for w in dock().findChildren(QtWidgets.QWidget):
        if not isinstance(w, (QtWidgets.QLabel, QtWidgets.QAbstractButton)) or not w.isVisible():
            continue
        text = w.text().replace("&", "")
        if len(text) < 4 or "<" in text or (isinstance(w, QtWidgets.QLabel) and w.wordWrap()):
            continue
        fm = w.fontMetrics()
        if isinstance(w, (QtWidgets.QCheckBox, QtWidgets.QRadioButton)):
            option = QtWidgets.QStyleOptionButton()
            w.initStyleOption(option)
            style = QtWidgets.QStyle
            room = w.style().subElementRect(
                style.SE_CheckBoxContents if isinstance(w, QtWidgets.QCheckBox)
                else style.SE_RadioButtonContents, option, w).width()
        else:
            # a pixel or two of the style's own air
            room = w.width() - (w.sizeHint().width() - fm.horizontalAdvance(text)) + 2
            if isinstance(w, QtWidgets.QPushButton):
                # which may ask for much more air than it needs to show its text
                option = QtWidgets.QStyleOptionButton()
                w.initStyleOption(option)
                room = max(room, w.style().subElementRect(
                    QtWidgets.QStyle.SE_PushButtonContents, option, w).width())
        cut = text if room >= fm.horizontalAdvance(text) else fm.elidedText(
            text, QtCore.Qt.ElideRight, room)
        shown.setdefault((w.parentWidget(), cut), set()).add(text)
    return [(cut, sorted(names)) for (_, cut), names in shown.items() if len(names) > 1]


def tabs_cut():
    """The tabs of a page in it that are not whole in their row"""
    out = []
    for bar in dock().findChildren(QtWidgets.QTabBar):
        if not bar.isVisible() or bar.usesScrollButtons():
            continue
        for i in range(bar.count()):
            rect = bar.tabRect(i)
            if rect.left() < 0 or rect.right() > bar.width():
                out.append((bar.tabToolTip(i) or bar.tabText(i), rect.left(), rect.right(),
                            bar.width()))
    return out


def past_window():
    """How far the dock goes past the window's right edge"""
    return dock().x() + dock().width() - Gui.getMainWindow().width()


def at_every_width(name, least):
    """The dock from its least width on, 10 px at a time: what is cut, and at which width"""
    bad = []
    for width in range(least, least + 181, 10):
        Gui.getMainWindow().resizeDocks([dock()], [width], QtCore.Qt.Horizontal)
        settle(0.15)
        cut = beyond()
        if cut:
            bad.append((dock().width(), cut[0]))
    check("%s: wider, nothing runs past the edge at any width" % name, not bad,
          "%d widths, %s" % (len(bad), bad[:3]) if bad else "")
    return narrow()


def short_pages():
    """The pages of tabs with less room than they ask for: the row of tabs and the frame
    around the page were not all counted"""
    out = []
    for tabs in dock().findChildren(QtWidgets.QTabWidget):
        page = tabs.currentWidget()
        if page is None or not page.isVisible() or cls(tabs.window()) != "Gui::MainWindow":
            continue
        asks = page.minimumSizeHint()
        if page.width() < asks.width() or page.height() < asks.height():
            out.append("%s: %d, %d of %d, %d" % (
                tabs.tabToolTip(tabs.currentIndex()) or tabs.tabText(tabs.currentIndex()),
                page.width(), page.height(), asks.width(), asks.height()))
    return out


def picture(name):
    dock().grab().save(os.path.join(OUT, name + ".png"))


class Cut:
    """Two buttons whose names begin alike"""

    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Cut")
        row = QtWidgets.QHBoxLayout(self.form)
        self.names = ["Remove all of the edges", "Remove all of the faces"]
        self.buttons = [QtWidgets.QPushButton(name) for name in self.names]
        for button in self.buttons:
            row.addWidget(button)


def cut_panel():
    """That alike() still finds a button that is really cut"""
    panel = Cut()
    Gui.Control.showDialog(panel)
    settle(1)
    # now, and not as a width to keep: a look's own least width would win over that
    for button in panel.buttons:
        button.setMinimumWidth(0)
        button.resize(70, button.height())
    found = [names for _, names in alike()]
    check("two buttons cut to the same letters are found", panel.names in found, found)
    Gui.Control.closeDialog()
    settle(0.5)


class SaysLess(QtWidgets.QWidget):
    """A field of several widgets whose code says it needs less than they do"""

    def __init__(self):
        super().__init__()
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.name = QtWidgets.QLabel("Current View Direction")
        self.value = QtWidgets.QLineEdit("(1.00, 0.00, 0.00)")
        row.addWidget(self.name)
        row.addWidget(self.value)
        row.addWidget(QtWidgets.QPushButton("..."))

    def minimumSizeHint(self):
        return QtCore.QSize(50, 24)


class Made:
    """A panel with one of each"""

    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Made")
        rows = QtWidgets.QVBoxLayout(self.form)
        self.tabs = QtWidgets.QTabWidget()
        rows.addWidget(self.tabs)
        first = QtWidgets.QWidget()
        lines = QtWidgets.QFormLayout(first)
        self.number = Gui.UiLoader().createWidget("Gui::QuantitySpinBox")
        self.number.setProperty("rawValue", 12.5)
        self.number.setProperty("unit", "mm")
        lines.addRow("Length", self.number)
        self.check = QtWidgets.QCheckBox(LONG)
        lines.addRow(self.check)
        self.tabs.addTab(first, "One")
        self.wide = QtWidgets.QWidget()
        self.wide.setMinimumWidth(500)
        QtWidgets.QVBoxLayout(self.wide)
        self.tabs.addTab(self.wide, "Two")
        self.rich = QtWidgets.QLabel("Select main geometry of type: <b>Edge, Face, or a whole body</b>")
        rows.addWidget(self.rich)
        self.plain = QtWidgets.QLabel(LINE)
        rows.addWidget(self.plain)
        self.less = SaysLess()
        rows.addWidget(self.less)
        icons = QtWidgets.QHBoxLayout()
        rows.addLayout(icons)
        self.icons = []
        for _ in range(4):
            button = QtWidgets.QPushButton()
            button.setIcon(button.style().standardIcon(QtWidgets.QStyle.SP_ArrowUp))
            button.setIconSize(QtCore.QSize(32, 32))
            button.setStyleSheet("min-width: 80px;")
            icons.addWidget(button)
            self.icons.append(button)
        row = QtWidgets.QHBoxLayout()
        rows.addLayout(row)
        self.small = QtWidgets.QPushButton("Remove all")
        self.small.setMaximumWidth(24)
        row.addWidget(self.small)
        row.addWidget(QtWidgets.QLabel("Items"))
        self.box = QtWidgets.QGroupBox(TITLE)
        self.edit = QtWidgets.QLineEdit("Written by hand")
        QtWidgets.QVBoxLayout(self.box).addWidget(self.edit)
        rows.addWidget(self.box)
        placed = QtWidgets.QWidget()
        placed.setMinimumHeight(30)
        self.placed = QtWidgets.QPushButton("Placed by hand", placed)
        self.placed.setGeometry(0, 0, 20, 24)
        rows.addWidget(placed)

    def reject(self):
        return True


def made_panel():
    panel = Made()
    Gui.Control.showDialog(panel)
    settle(1.5)
    try:
        d = dock()
        opened = d.width()
        needs = panel.check.sizeHint().width()
        check("made: opened, the long check box has its text whole", panel.check.width() >= needs - 8,
              (panel.check.width(), needs, "dock", opened))
        title = panel.box.fontMetrics().horizontalAdvance(TITLE)
        check("made: opened, the box's title is whole", panel.box.width() >= title,
              (panel.box.width(), title))
        text = panel.edit.fontMetrics().horizontalAdvance(panel.edit.text())
        check("made: opened, the line edit's text is whole", panel.edit.width() >= text + 6,
              (panel.edit.width(), text))
        least = narrow()
        picture("made")
        check("made: the box gave way", panel.box.width() < title, (panel.box.width(), title))
        tip = QtWidgets.QToolTip
        QtWidgets.QApplication.sendEvent(panel.box, QtGui.QHelpEvent(
            QtCore.QEvent.ToolTip, QtCore.QPoint(20, 3),
            panel.box.mapToGlobal(QtCore.QPoint(20, 3))))
        check("made: its tool tip has the whole title", tip.text() == TITLE, tip.text())
        tip.hideText()
        check("made: it can be made narrow, the page not shown asks for nothing",
              least <= MOST + AROUND, "dock %d, asked %d" % (least, MOST + AROUND))
        check("made: the check box gave way", panel.check.width() < needs - 8, panel.check.width())
        shown = panel.number.findChild(QtWidgets.QLineEdit)
        text = shown.fontMetrics().horizontalAdvance(shown.text())
        check("made: the number is whole", shown.width() >= text, (shown.text(), shown.width(), text))
        check("made: the text with tags is wrapped, and all of it is in sight",
              panel.rich.wordWrap() and panel.rich.height() >= panel.rich.heightForWidth(panel.rich.width()),
              (panel.rich.wordWrap(), panel.rich.size()))
        check("made: a line by itself is wrapped, and all of it is in sight",
              panel.plain.wordWrap()
              and panel.plain.height() >= panel.plain.heightForWidth(panel.plain.width()),
              (panel.plain.wordWrap(), panel.plain.size()))
        name, value = panel.less.name.geometry(), panel.less.value.geometry()
        check("made: a field that says it needs less has its parts side by side",
              name.right() < value.left(), (name, value))
        check("made: buttons with an icon alone give way to the icon",
              all(32 <= b.width() < 80 for b in panel.icons), [b.width() for b in panel.icons])
        check("made: a button held at 24 px keeps them", panel.small.width() <= 24, panel.small.width())
        check("made: a button placed by hand keeps its width", panel.placed.width() == 20,
              panel.placed.width())
        panel.tabs.setCurrentIndex(1)
        settle(0.8)
        check("made: the wide page shown, the panel asks for it", panel.wide.width() >= 500
              or dock().width() > least, (panel.wide.width(), dock().width()))
        check("made: the page has its own least width back", panel.wide.minimumWidth() == 500,
              panel.wide.minimumWidth())
        panel.tabs.setCurrentIndex(0)
        settle(0.8)
        again = narrow()
        check("made: the first page again, as narrow as before", abs(again - least) <= 2,
              (least, again))
    finally:
        Gui.Control.closeDialog()
        settle(0.8)


class Rows:
    """A form whose names and fields are long by turns"""

    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Rows")
        self.lines = QtWidgets.QFormLayout(self.form)
        self.rows = []
        for name, choices in (("X", ("Beside the edge of the first one",)), ("Direction", ("One",)),
                              ("Radial stock to leave out", ("0",)), ("Occurrences", ("Two",))):
            self.add(name, choices)

    def add(self, name, choices):
        label, field = QtWidgets.QLabel(name), QtWidgets.QComboBox()
        field.addItems(choices)
        self.lines.addRow(label, field)
        self.rows.append((label, field))

    def reject(self):
        return True


def rows_panel():
    narrow(292)
    panel = Rows()
    Gui.Control.showDialog(panel)
    first_moment()
    first = past_window()
    settle(1.5)
    try:
        check("rows: the dock stays in the window as the panel opens", first <= 0 and
              past_window() <= 0, (first, past_window()))
        check("rows: opened, every name has its field beside it",
              all(field.y() < label.y() + label.height() for label, field in panel.rows),
              [(label.geometry().getRect(), field.geometry().getRect())
               for label, field in panel.rows])
        least = narrow()
        picture("rows")
        check("rows: it fits in %d px" % MOST, least <= MOST + AROUND, least)
        wrong = []
        for i, (label, field) in enumerate(panel.rows):
            below = field.y() >= label.y() + label.height()
            after = panel.rows[i + 1][0].y() if i + 1 < len(panel.rows) else 1 << 20
            if (below and field.y() - label.y() - label.height() > 12) or after < field.y():
                wrong.append(label.text())
        check("rows: a field in a line of its own is right below its name", not wrong, wrong)
        at_every_width("rows", least)
        panel.add("Added", ("Later",))
        settle(1)
        label, field = panel.rows[-1]
        text = label.fontMetrics().horizontalAdvance("Added")
        check("rows: a row added later has a gap between its name and its field",
              field.y() > label.y() + label.height() or laid(field).x() - label.x() - text >= (1 if ON_MAC else 4),
              (label.geometry().getRect(), text, field.geometry().getRect()))
        # folded, the box is held by nothing
        Gui.getMainWindow().resizeDocks([dock()], [500], QtCore.Qt.Horizontal)
        settle(0.5)
        heads = [w for w in dock().findChildren(QtWidgets.QWidget)
                 if cls(w) == "QSint::TaskHeader" and w.isVisible()]
        for kind in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonRelease):
            at = QtCore.QPointF(20, 8)
            QtWidgets.QApplication.sendEvent(heads[0], QtGui.QMouseEvent(
                kind, at, heads[0].mapToGlobal(at), QtCore.Qt.LeftButton,
                QtCore.Qt.LeftButton if kind == QtCore.QEvent.MouseButtonPress
                else QtCore.Qt.NoButton, QtCore.Qt.NoModifier))
        settle(1.5)
        check("rows: the box is folded", not panel.form.isVisible())
        folded = narrow()
        check("rows: folded, it is as narrow as before", folded <= least + 2, (least, folded))
    finally:
        Gui.Control.closeDialog()
        settle(0.8)


def results_panel():
    """The FEM results' own form, without a result"""
    try:
        import FemGui  # noqa: F401, its forms

        form = Gui.PySideUic.loadUi(":/ui/ResultShow.ui")
    except Exception as e:
        note("INFO FEM is not built: %r" % e)
        return

    class Panel:
        def reject(self):
            return True

    def dotted():
        """The kinds of a result, which are chosen by their names: none has dots"""
        box = form.findChild(QtWidgets.QGroupBox, "gb_result_type")
        out = []
        for b in box.findChildren(QtWidgets.QRadioButton):
            option = QtWidgets.QStyleOptionButton()
            b.initStyleOption(option)
            has = b.style().subElementRect(QtWidgets.QStyle.SE_RadioButtonContents, option,
                                           b).width()
            takes = b.fontMetrics().horizontalAdvance(b.text())
            if takes > has + 1:
                out.append((b.text(), takes, has))
        return out

    panel = Panel()
    panel.form = form
    narrow(292)
    Gui.Control.showDialog(panel)
    settle(1.5)
    try:
        check("FEM results: every kind is whole as it opens", not dotted(), dotted())
        check("FEM results: nothing runs past the edge as it opens", not beyond(), beyond()[:3])
        least = narrow()
        picture("results")
        check("FEM results: it fits in %d px" % MOST, least <= MOST + AROUND, least)
        check("FEM results: and at that width", not dotted(), dotted())
        at_every_width("FEM results", least)
    finally:
        Gui.Control.closeDialog()
        settle(0.8)


class ValuesPanel:
    """Numbers and choices beside names, in fields with least widths of their own"""

    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Values")
        grid = QtWidgets.QGridLayout(self.form)
        ui = Gui.UiLoader()
        self.numbers = []
        for row, kind in enumerate(("Gui::QuantitySpinBox", "Gui::InputField", "QDoubleSpinBox")):
            grid.addWidget(QtWidgets.QLabel("Along %s" % "xyz"[row]), row, 0)
            for column in (1, 2):
                field = ui.createWidget(kind)
                if kind == "QDoubleSpinBox":
                    field.setRange(-1e6, 1e6)
                else:
                    field.setProperty("unit", "mm")
                # as forms made in the designer have it
                field.setMinimumWidth(50)
                grid.addWidget(field, row, column)
                self.numbers.append(field)
        self.choices = []
        for column, texts in enumerate((["G0", "G1", "G2"], ["Transparent", "Other"])):
            choice = QtWidgets.QComboBox()
            choice.addItems(texts)
            grid.addWidget(choice, 3, column + 1)
            self.choices.append(choice)

    def write(self, value):
        for field in self.numbers:
            if isinstance(field, QtWidgets.QDoubleSpinBox):
                field.setValue(value)
            elif isinstance(field, QtWidgets.QAbstractSpinBox):
                field.setProperty("rawValue", value)
            else:
                field.setProperty("quantity", App.Units.Quantity("%f mm" % value))

    def reject(self):
        return True


def values_panel(look):
    panel = ValuesPanel()
    panel.write(1)
    Gui.Control.showDialog(panel)
    try:
        settle(1.5)
        for value in (1, 1234.56, -1234.56):
            panel.write(value)
            settle(0.8)
            least = narrow()
            picture("values-%s-%s" % (look, value))
            texts = [f.text() for f in panel.numbers]
            check("%s, %s: every field has the value" % (look, value),
                  all(str(value) in t.replace(",", "") for t in texts), texts)
            check("%s, %s: made narrow, each is seen whole, and what is chosen" % (look, value),
                  not unread(), (least, unread()[:4]))
        names = [w for w in panel.form.findChildren(QtWidgets.QLabel) if w.text().startswith("Along")]
        check("%s: short names that end differently are whole" % look,
              all(w.width() >= w.sizeHint().width() for w in names), [w.width() for w in names])
    finally:
        Gui.Control.closeDialog()
        settle(0.8)
        narrow(292)


def docked_in(look):
    """A look, with the panels docked: some bring a layout that lays them over the view"""
    check("the %s look is applied" % look, Gui.applyTheme(look))
    settle(2)
    for _ in range(4):
        if Gui.getMainWindow().dockWidgetArea(dock()) != QtCore.Qt.NoDockWidgetArea:
            break
        Gui.runCommand("Std_DockOverlayAll")
        settle(1.5)
    check("the panels are docked", Gui.getMainWindow().dockWidgetArea(dock())
          != QtCore.Qt.NoDockWidgetArea)


def box_sketch(sk):
    pts = [V(0, 0), V(40, 0), V(40, 30), V(0, 30)]
    sk.addGeometry([Part.LineSegment(a, b) for a, b in zip(pts, pts[1:] + pts[:1])], False)


def covered():
    """Fields and names of one parent of which one lies on the other"""
    kinds = (QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox, QtWidgets.QLineEdit,
             QtWidgets.QAbstractButton, QtWidgets.QLabel)
    beside = {}
    for w in dock().findChildren(QtWidgets.QWidget):
        parent = w.parentWidget()
        if isinstance(w, kinds) and w.isVisible() and parent.layout() is not None \
                and not isinstance(parent, kinds):
            beside.setdefault(parent, []).append(w)
    out = []
    for some in beside.values():
        for i, a in enumerate(some):
            for b in some[i + 1:]:
                both = laid(a).intersected(laid(b))
                if both.width() > 1 and both.height() > 1:
                    out.append(tuple("%s %s" % (cls(w), w.objectName()) for w in (a, b)))
    return out


def squeezed():
    """Fields and names with less height than their text takes"""
    kinds = (QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox, QtWidgets.QAbstractButton,
             QtWidgets.QLabel, QtWidgets.QLineEdit)
    return [(cls(w), w.objectName(), w.height()) for w in dock().findChildren(QtWidgets.QWidget)
            if isinstance(w, kinds) and w.isVisible() and w.height() < w.fontMetrics().ascent()
            and w.objectName() not in SQUEEZED_ON_MAC
            and (w.text() if hasattr(w, "text") else w.currentText())]


def scene_pattern(doc):
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = (body.Origin.OriginFeatures[3], "")
    sketch.MapMode = "FlatFace"
    at = [App.Vector(0, 0), App.Vector(20, 0), App.Vector(20, 20), App.Vector(0, 20)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(at[i], at[(i + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 5
    doc.recompute()
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)


def scene_box(doc):
    doc.addObject("Part::Box", "Box")
    box_sketch(doc.addObject("Sketcher::SketchObject", "Sketch"))


def scene_assembly(doc):
    asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
    for name in ("A", "B"):
        asm.addObject(doc.addObject("Part::Box", name))
    doc.recompute()
    Gui.ActiveDocument.setEdit(asm)


def scene_fem(doc):
    import FemGui
    import ObjectsFem

    doc.addObject("Part::Box", "Box")
    FemGui.setActiveAnalysis(ObjectsFem.makeAnalysis(doc, "Analysis"))


def scene_gmsh(doc):
    import ObjectsFem

    scene_fem(doc)
    mesh = ObjectsFem.makeMeshGmsh(doc, "Mesh")
    mesh.Shape = doc.getObject("Box")
    doc.getObject("Analysis").addObject(mesh)
    doc.recompute()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(mesh)


def scene_page(doc):
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    doc.recompute()
    settle(1)


def scene_cam(doc):
    import Path.Main.Gui.Job as JobGui
    import Path.Main.Job as Job

    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    job = Job.Create("Job", [box], None)
    job.ViewObject.Proxy = JobGui.ViewProvider(job.ViewObject)


# workbench, what is made, what is selected, the command; what each asked before
PANELS = [
    ("Sketcher", scene_box, "Sketch", "Sketcher_EditSketch"),  # 320, the solver's message
    ("Assembly", scene_assembly, "", "Assembly_CreateJointFixed"),  # 320, the same
    ("Draft", scene_box, "Box", "Draft_CircularArray"),  # 380, number fields
    ("Part", scene_box, "", "Part_Primitives"),  # 365, a page not shown
    ("Fem", scene_fem, "", "FEM_ConstraintContact"),  # 420, a text with tags
    ("CAM", scene_cam, "", "CAM_Profile"),  # 363, number fields
    ("CAM", scene_cam, "", "CAM_MillFacing"),  # its row of tabs began within an icon
    ("BIM", scene_box, "", "BIM_Report"),  # nothing left of the description
    ("CAM", scene_cam, "", "CAM_Helix"),  # a wide field, a long name in another row
    ("Surface", scene_box, "", "Surface_Filling"),  # 148 asked, its form cut at that
    ("CAM", scene_cam, "", "CAM_Deburr"),  # its two numbers cut by a picture
    ("Draft", scene_box, "", "Draft_Rectangle"),  # "0.00 mm" cut to "0.00"
    ("TechDraw", scene_page, "View", "TechDraw_SectionView"),  # "(1.00, 0.0"
    ("PartDesign", scene_pattern, "Pad", "PartDesign_LinearPattern"),  # its rows squeezed
    ("Fem", scene_fem, "", "FEM_ConstraintElectricChargeDensity"),  # the same, in a stack
    ("Part", scene_box, "Box", "Std_RenderSettings"),  # fields lay on one another
]
# and in a look with wide frames round a choice
LIGHT = [
    ("Surface", scene_box, "", "Surface_GeomFillSurface"),  # "G0" without a letter
    ("CAM", scene_cam, "", "CAM_Deburr"),
    ("CAM", scene_cam, "", "CAM_Profile"),
]


def workbench(name):
    for each in Gui.listWorkbenches():
        if each.lower() in (name.lower() + "workbench", name.lower()):
            Gui.activateWorkbench(each)
            settle(1)
            return True
    return False


def real_panel(name, scene, selected, command):
    if not workbench(name):
        note("INFO %s is not built" % name)
        return
    doc = App.newDocument("Fits280")
    try:
        scene(doc)
        doc.recompute()
        settle(0.5)
        Gui.Selection.clearSelection()
        if selected:
            Gui.Selection.addSelection(doc.getObject(selected))
        settle(0.3)
        Gui.runCommand(command)
        first_moment()
        first = past_window()
        settle(2)
        if not check("%s: its panel is open" % command, Gui.Control.activeDialog()):
            return
        check("%s: the dock stays in the window as it opens" % command,
              first <= 0 and past_window() <= 0, (first, past_window()))
        opened = dock().width()
        check("%s: as it opens every tab is whole" % command, not tabs_cut(), tabs_cut())
        least = narrow()
        picture(command)
        check("%s: at its least width no two names read the same" % command, not alike(), alike())
        check("%s: and every tab is whole" % command, not tabs_cut(), tabs_cut())
        check("%s: it fits in %d px" % (command, MOST), least <= widest(command),
              "dock %d, opened at %d" % (least, opened))
        check("%s: nothing in it runs past the edge at that width" % command, not beyond(),
              beyond()[:6])
        check("%s: nor is a number cut there, or a choice without a letter" % command,
              not unread(), unread()[:6])
        at_every_width(command, least)
        check("%s: no field lies on another" % command, not covered(), covered())
        check("%s: nor is one squeezed" % command, not squeezed(), squeezed()[:6])
        if command == "BIM_Report":
            wide = [t.columnWidth(0) for t in dock().findChildren(QtWidgets.QTableWidget)
                    if t.isVisible() and t.columnCount() == 5]
            check("the report's description has 100 px at that width", wide and wide[0] >= 100, wide)
        if command == "Sketcher_EditSketch":
            said = [w for w in dock().findChildren(QtWidgets.QLabel, "labelStatus") if w.isVisible()]
            check("the solver's message is whole at that width", said and all(
                w.height() >= w.heightForWidth(w.width()) for w in said),
                [(w.text(), w.size()) for w in said])
    finally:
        # a Draft command goes on without its panel, and has an error box if its view is gone
        running = getattr(App, "activeDraftCommand", None)
        if running:
            running.finish()
        if Gui.Control.activeDialog():
            Gui.Control.closeDialog()
        Gui.ActiveDocument.resetEdit()
        settle(0.8)
        App.closeDocument(doc.Name)
        narrow(292)


# A panel, and what in it asked for more than it does as it opens: a tab of it, or the
# value of a choice (its object name, the value)
TURNED = [
    ("CAM", scene_cam, "CAM_Profile", ["Base Geometry", "Heights", "Tool Controller", "Operation"]),
    ("CAM", scene_cam, "CAM_Adaptive", ["Base Geometry", "Heights", "Tool Controller", "Operation"]),
    ("Draft", scene_box, "Draft_SetStyle", ["Annotation"]),
    ("Fem", scene_fem, "FEM_ConstraintElectromagnetic", ["Electromagnetic potential"]),
    ("Fem", scene_gmsh, "FEM_MeshManipulate", [("Type", "Threshold"), ("Type", "Mean")]),
    ("Part", scene_box, "Part_Fillet", [("filletType", "Variable Radius")]),
    ("Part", scene_box, "Part_Chamfer", [("filletType", "Two distances")]),
    ("Mesh", scene_box, "MeshPart_Mesher", ["Mefisto", "Netgen"]),
]


def turn(what):
    """The tab, choice or check box is used; False if the panel has none such"""
    if isinstance(what, tuple):
        for box in dock().findChildren(QtWidgets.QComboBox, what[0]):
            if box.isVisible() and box.findText(what[1]) >= 0:
                box.setCurrentIndex(box.findText(what[1]))
                box.activated.emit(box.currentIndex())
                return True
        return False
    for tabs in dock().findChildren(QtWidgets.QTabWidget):
        for index in range(tabs.count()) if tabs.isVisible() else ():
            if what in (tabs.tabText(index), tabs.tabToolTip(index)):
                tabs.setCurrentIndex(index)
                return True
    for box in dock().findChildren(QtWidgets.QCheckBox):
        if box.isVisible() and box.text() == what:
            box.click()
            return True
    return False


def turned_panel(name, scene, command, uses):
    """Not only as it opens: with each of its tabs and choices the panel fits as well"""
    if not workbench(name):
        note("INFO %s is not built" % name)
        return
    doc = App.newDocument("Turned280")
    try:
        scene(doc)
        doc.recompute()
        settle(0.5)
        chosen = doc.getObject("Mesh")
        Gui.Selection.clearSelection()
        if chosen:
            Gui.Selection.addSelection(chosen)
        Gui.runCommand(command)
        settle(2)
        if not check("%s: its panel is open" % command, Gui.Control.activeDialog()):
            return
        for use in uses:
            if not turn(use):
                # a program built without Netgen has no such tab
                note("INFO %s: no %s here" % (command, use))
                continue
            settle(0.6)
            least = narrow()
            settle(0.4)
            picture("%s-%s" % (command, use if isinstance(use, str) else use[1]))
            told = "%s, %s: " % (command, use)
            check(told + "it fits in %d px" % MOST, least <= widest("%s, %s" % (command, use)), least)
            check(told + "every tab is whole, no number cut", not tabs_cut() and not unread(),
                  (tabs_cut(), unread()[:4]))
            check(told + "nothing past the edge, squeezed or on another",
                  not beyond() and not squeezed() and not covered(),
                  (beyond()[:4], squeezed()[:4], covered()[:4]))
            check(told + "the page has the room it asks for", not short_pages(), short_pages())
    finally:
        if Gui.Control.activeDialog():
            Gui.Control.closeDialog()
        Gui.ActiveDocument.resetEdit()
        settle(0.5)
        App.closeDocument(doc.Name)
        narrow(292)


def pattern_kinds():
    """The fields of another kind of pattern are made while the panel is open: they
    give way as the first ones do, and the height the narrow form took is given back"""
    if not workbench("PartDesign"):
        note("INFO PartDesign is not built")
        return
    doc = App.newDocument("Kinds280")
    try:
        scene_pattern(doc)
        settle(0.5)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.getObject("Pad"))
        Gui.runCommand("PartDesign_LinearPattern")
        settle(2)

        def form():
            return dock().findChild(QtWidgets.QWidget, "PartDesignGui__TaskPatternParameters")

        opened, high = dock().width(), form().height()
        for kind in ("Linear", "Circular", "Polar", "Linear"):
            choice = [c for c in dock().findChildren(QtWidgets.QComboBox)
                      if c.isVisible() and c.findText("Circular") >= 0][0]
            choice.setCurrentIndex(choice.findText(kind))
            choice.activated.emit(choice.currentIndex())
            settle(1.2)
            least = narrow()
            settle(0.5)
            check("%s pattern: it fits in %d px" % (kind, MOST), least <= MOST + AROUND, least)
            check("%s pattern: no row is squeezed, nothing lies on another" % kind,
                  not squeezed() and not covered(), (squeezed()[:4], covered()[:4]))
        narrow(opened)
        settle(1)
        check("wide again it has the height it opened with", abs(form().height() - high) <= 2,
              (high, form().height(), opened, dock().width()))
    finally:
        Gui.Control.closeDialog()
        Gui.ActiveDocument.resetEdit()
        settle(0.3)
        App.closeDocument(doc.Name)
        settle(0.3)


def run():
    try:
        App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
        if LOOK == "Classic":
            check("the Classic look is applied", Gui.applyTheme("Classic"))
            settle(2)
            if CHOICES:
                pattern_kinds()
                for each in TURNED:
                    turned_panel(*each)
                return
            cut_panel()
            made_panel()
            rows_panel()
            results_panel()
        else:
            docked_in(LOOK)
            if CHOICES:
                pattern_kinds()
                for each in TURNED:
                    turned_panel(*each)
                return
            cut_panel()
        values_panel(LOOK)
        for each in PANELS if LOOK == "Classic" else LIGHT:
            real_panel(*each)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
