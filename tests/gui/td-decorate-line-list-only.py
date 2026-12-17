# SPDX-License-Identifier: LGPL-2.1-or-later
"""Change Appearance of Lines is its list: each cell of a row is its own
editor, an edit on a selected row is made on every selected row.

Register 594, the user's design, agreed with opwin over the panel's picture:
"suggest a way to make the list view not so crowded", then "Make the edge
list view to take the width of the panel. I think we can remove the above
editors for a single edge and use the list view to edit each field of any
edge", and no checkboxes either. So: the list fills the panel; no Style,
Color, Weight, Visible or View fields above it, the panel's title naming
the view; the columns an eye, the line (a grey tag only for a hidden edge, a
cosmetic or a center line), a drawn style sample, the weight (mm once, in
the header), a colour swatch (its hex in the tip); one click on a cell opens
its editor; rows selected as any list's, Ctrl and Shift for several; a
filter All / Hidden / Cosmetic / Changed, a changed row in bold; hovering a
row lights its edge; Restore Invisible Lines is the eyes and one Show all;
one undo step on OK.

A view of a block with a hole, its hidden lines drawn; a cosmetic
line and a center line on it; one of its edges hidden before the panel
opens. Claims, by clicks on the list:
  - the panel: the list and nothing for a single edge above it, no Restore
    box; its title names the view; the columns eye, Line, Style, Weight
    (mm), Color; the tags; a weight as 0.70; a colour's hex in its tip; the
    hint under the list;
  - a click on one row's Style cell opens a dropdown of the styles; the one
    chosen is that row's, on the page too, the other rows as they were;
  - three rows selected with Ctrl, a click on the Weight cell of one: the
    weight set is all three's, a row not selected keeps its own;
  - a click on the eye of a row not selected hides that row alone, greyed
    and still listed; on the eye of a selected row, every selected row; the
    header's eye shows the selected rows again;
  - the filter: Hidden lists the hidden edges only, Cosmetic the cosmetic
    and center lines, Changed the rows changed (in bold), All every row;
  - hovering a row draws its edge on the page; leaving the list clears it;
  - Show all shows the edge hidden before, with no undo step of its own;
  - Cancel: every line as before, no step;
  - OK after edits (a colour through its picker on two rows): one undo step,
    and undone every line as before;
  - the panel at its least width: every column whole, nothing behind a
    sideways scroll.
"""
import os
import re
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

Qt = QtCore.Qt
OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "TdLineListOnly"
V = FreeCAD.Vector
UT = 65536
T_HOVER = UT + 179       # the dialog's own hover path
STEP = "Change Appearance of Lines"
COL_EYE, COL_LINE, COL_STYLE, COL_WEIGHT, COL_COLOR = range(5)
VALUE_ROLE = Qt.UserRole + 1
SHOWN_ROLE = Qt.UserRole + 2
TAG_ROLE = Qt.UserRole + 3
counts = {"pass": 0, "fail": 0}
state = {"boxes": []}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    cond = bool(cond)
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def close_boxes():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            state["boxes"].append(w.text())
            w.reject()


def doc():
    return FreeCAD.getDocument(DOC)


def recompute():
    doc().recompute()
    end = time.time() + 90
    settle(0.3)
    while time.time() < end:
        if not [o for o in doc().Objects
                if hasattr(o, "waitingForResult") and o.waitingForResult()]:
            settle(1.0)
            return
        settle(0.05)


# ---- the model

def ends(view):
    """each projected edge's ends, by its number"""
    out = []
    while True:
        try:
            edge = view.getEdgeByIndex(len(out))
        except Exception:
            break
        if edge is None:
            break
        out.append(tuple(sorted(tuple(round(c, 2) + 0.0 for c in (v.Point.x, v.Point.y))
                                for v in edge.Vertexes)))
    return out


def build():
    d = FreeCAD.newDocument(DOC)
    box = d.addObject("Part::Box", "Block")
    box.Length, box.Width, box.Height = 40, 20, 10
    hole = d.addObject("Part::Cylinder", "Hole")
    hole.Radius = 4
    hole.Height = 30
    hole.Placement.Base = V(20, 10, -10)
    body = d.addObject("Part::Cut", "Body")
    body.Base = box
    body.Tool = hole
    page = d.addObject("TechDraw::DrawPage", "Page")
    template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                     "A4_LandscapeTD.svg")
    page.Template = template
    front = d.addObject("TechDraw::DrawViewPart", "Front")
    page.addView(front)
    front.Source = [body]
    # askew: a dozen and more visible edges, and hidden ones behind them
    front.Direction = V(1, -1, 0.6)
    front.HardHidden = True
    front.X, front.Y = 150, 150
    recompute()
    front.makeCosmeticLine(V(-15.0, 8.0, 0.0), V(15.0, 8.0, 0.0))
    front.makeCenterLine(["Face0"], 0)
    recompute()
    # one edge hidden before the panel opens
    front.formatGeometricEdge(0, 1, 0.5, (0.0, 0.0, 0.0), False)
    recompute()
    page.ViewObject.doubleClicked()
    settle(2.0)
    page.ViewObject.ShowFrames = False
    settle(0.5)
    return d, front


def formats():
    """{(object, key): (colour, line number, weight, visible)} of every
    geometry format (key: its edge's ends) and cosmetic and centre line (key:
    its tag), from a copy saved now"""
    path = os.path.join(OUT, "formats.FCStd")
    if os.path.exists(path):
        os.remove(path)
    doc().saveCopy(path)
    with zipfile.ZipFile(path) as z:
        xml = z.read("Document.xml").decode("utf-8")
    out = {}
    for m in re.finditer(r'<Object name="([^"]+)"[^>]*>(.*?)</Object>', xml, re.S):
        name, body = m.group(1), m.group(2)
        obj = doc().getObject(name)
        drawn = ends(obj) if obj is not None and hasattr(obj, "getEdgeByIndex") else []
        for prop, record in (("GeomFormats", "GeomFormat"), ("CosmeticEdges", "CosmeticEdge"),
                             ("CenterLines", "CenterLine")):
            pm = re.search(r'<Property name="%s"[^>]*>(.*?)</Property>' % prop, body, re.S)
            if not pm:
                continue
            for block in re.findall(r"<%s\b(.*?)</%s>" % (record, record), pm.group(1), re.S):
                look = dict(re.findall(
                    r'<(GeomIndex|Tag|Color|LineNumber|Weight|Visible) value="([^"]*)"', block))
                if "GeomIndex" in look:
                    i = int(look["GeomIndex"])
                    key = drawn[i] if 0 <= i < len(drawn) else ("lost", i)
                else:
                    key = look.get("Tag")
                out[(name, key)] = (look.get("Color"), look.get("LineNumber"),
                                    look.get("Weight"), look.get("Visible"))
    return out


# ---- the panel

def tree():
    for t in mw().findChildren(QtWidgets.QTreeWidget, "tw_Lines"):
        if t.isVisible():
            return t
    return None


def visible_named(cls, name):
    return [w for w in mw().findChildren(cls, name) if w.isVisible()]


def rows():
    """{name: dict} of every row, read now"""
    t = tree()
    out = {}
    if t is None:
        return out
    for i in range(t.topLevelItemCount()):
        it = t.topLevelItem(i)
        out[it.text(COL_LINE)] = {
            "row": i,
            "tag": it.data(COL_LINE, TAG_ROLE) or "",
            "eye": bool(it.data(COL_EYE, VALUE_ROLE)),
            "shown": bool(it.data(COL_EYE, SHOWN_ROLE)),
            "style": it.text(COL_STYLE),
            "weight": it.text(COL_WEIGHT),
            "color": it.text(COL_COLOR),
            "color_tip": it.toolTip(COL_COLOR),
            "bold": it.font(COL_LINE).bold(),
            "listed": not it.isHidden(),
            "selected": it.isSelected(),
        }
    return out


def item(name):
    t = tree()
    for i in range(t.topLevelItemCount()):
        if t.topLevelItem(i).text(COL_LINE) == name:
            return t.topLevelItem(i)
    return None


def mouse(widget, kind, pos, button=Qt.NoButton, buttons=Qt.NoButton, mods=Qt.NoModifier):
    p = QtCore.QPointF(pos)
    ev = QtGui.QMouseEvent(kind, p, QtCore.QPointF(widget.mapToGlobal(p.toPoint())), button,
                           buttons, mods)
    QtWidgets.QApplication.sendEvent(widget, ev)


def cell_pos(name, column):
    t = tree()
    it = item(name)
    t.scrollToItem(it)
    settle(0.1)
    r = t.visualItemRect(it)
    x = t.header().sectionViewportPosition(column) + t.columnWidth(column) // 2
    return QtCore.QPoint(x, r.center().y())


def click_cell(name, column, mods=Qt.NoModifier):
    t = tree()
    pos = cell_pos(name, column)
    mouse(t.viewport(), QtCore.QEvent.MouseButtonPress, pos, Qt.LeftButton, Qt.LeftButton, mods)
    mouse(t.viewport(), QtCore.QEvent.MouseButtonRelease, pos, Qt.LeftButton, Qt.NoButton, mods)
    settle(0.4)


def select(names):
    """the rows selected as a hand does: the first clicked on its name, the
    others with Ctrl"""
    for i, name in enumerate(names):
        click_cell(name, COL_LINE, Qt.NoModifier if i == 0 else Qt.ControlModifier)


def selected():
    return sorted(n for n, r in rows().items() if r["selected"])


def editor(cls, name):
    t = tree()
    for w in t.viewport().findChildren(cls, name) if t else []:
        if w.isVisible():
            return w
    return None


def colour_dialog():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QColorDialog) and w.isVisible():
            return w
    return None


def close_popups():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.isVisible() and w.inherits("QComboBoxPrivateContainer"):
            w.hide()
    settle(0.2)


def header_eye():
    t = tree()
    hv = t.header()
    pos = QtCore.QPoint(hv.sectionViewportPosition(COL_EYE) + hv.sectionSize(COL_EYE) // 2,
                        hv.height() // 2)
    mouse(hv.viewport(), QtCore.QEvent.MouseButtonPress, pos, Qt.LeftButton, Qt.LeftButton)
    mouse(hv.viewport(), QtCore.QEvent.MouseButtonRelease, pos, Qt.LeftButton, Qt.NoButton)
    settle(0.4)


def filter_to(name):
    for b in visible_named(QtWidgets.QToolButton, "tb_Filter" + name):
        b.click()
        settle(0.3)
        return True
    return False


def press(role):
    want = (QtWidgets.QDialogButtonBox.AcceptRole if role == "ok"
            else QtWidgets.QDialogButtonBox.RejectRole)
    for bb in mw().findChildren(QtWidgets.QDialogButtonBox):
        if not bb.isVisible():
            continue
        for b in bb.buttons():
            if bb.buttonRole(b) == want:
                b.click()
                settle(0.8)
                return True
    return False


def panel_open():
    return bool(FreeCADGui.Control.activeDialog())


def start(front):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, front.Name)
    FreeCADGui.runCommand("TechDraw_DecorateLine", 0)
    settle(1.5)
    return tree() is not None


def finish(role="cancel"):
    if panel_open():
        press(role)
    if panel_open():
        FreeCADGui.Control.closeDialog()
    settle(0.5)


def task_dock():
    w = tree()
    while w is not None and not isinstance(w, QtWidgets.QDockWidget):
        w = w.parentWidget()
    return w


def panel_title():
    w = tree()
    while w is not None and "TaskBox" not in w.metaObject().className():
        w = w.parentWidget()
    if w is None:
        return None
    v = w.property("headerText")
    return v


# ---- the page

def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.scene() is not None and v.isVisible() and "QGVPage" in v.metaObject().className():
            return v
    return None


def view_item(view):
    want = QtCore.QPointF(view.X.Value * 10.0, -view.Y.Value * 10.0)
    for it in page_view().scene().items():
        d = it.scenePos() - want
        if it.type() == UT + 102 and abs(d.x()) + abs(d.y()) < 1.0:
            return it
    return None


def at(view, x, y):
    s = view.Scale * 10.0
    return view_item(view).mapToScene(QtCore.QPointF(x * s, -y * s))


def hover_paths():
    gv = page_view()
    if gv is None:
        return []
    return [QtCore.QRectF(it.sceneBoundingRect()) for it in gv.scene().items()
            if it.type() == T_HOVER and it.isVisible()]


def covers(rects, view, key):
    pts = [at(view, x, y) for x, y in key]
    return any(all(r.adjusted(-3, -3, 3, 3).contains(p) for p in pts) for r in rects)


# ---- the rows

def rows_panel(d, front):
    r = rows()
    t = tree()
    note("INFO rows: %d, visible edges %d, tags %s" % (
        len(r), len([x for x in r.values() if not x["tag"]]),
        sorted(set(x["tag"] for x in r.values()))))
    singles = [n for cls, n in ((QtWidgets.QComboBox, "cb_Visible"),
                                (QtWidgets.QComboBox, "cb_Style"),
                                (QtWidgets.QPushButton, "cc_Color"),
                                (QtWidgets.QLineEdit, "le_View"),
                                (QtWidgets.QPushButton, "pb_All"))
               if visible_named(cls, n)]
    check("the panel: the list, no fields for a single edge above it, no Restore box",
          t is not None and not singles, "shown: %s" % singles)
    check("... its title names the view", panel_title() == "Lines of %s" % front.Label,
          panel_title())
    heads = [t.headerItem().text(c) for c in range(t.columnCount())]
    check("... the columns: eye, Line, Style, Weight (mm), Color",
          heads == ["", "Line", "Style", "Weight (mm)", "Color"], heads)
    dock = task_dock()
    check("... the list as wide as the panel",
          dock is not None and t.width() >= t.parentWidget().width() - 40,
          "list %d, panel %d" % (t.width(), t.parentWidget().width()))
    tags = sorted(set(x["tag"] for x in r.values()))
    check("... the tags: hidden, cosmetic, center line, and nothing for a visible edge",
          tags == ["", "center line", "cosmetic", "hidden"], tags)
    weights = [x["weight"] for x in r.values()]
    check("... a weight as a number with two decimals, no unit",
          weights and all(re.match(r"^\d+\.\d\d$", w) for w in weights), weights[:4])
    colours = [(x["color"], x["color_tip"]) for x in r.values()]
    check("... a colour's hex in its tip",
          colours and all(re.match(r"^#[0-9a-f]{6}$", tip) for _, tip in colours),
          colours[:3])
    hint = visible_named(QtWidgets.QLabel, "l_LinesHint")
    check("... the hint under the list",
          hint and hint[0].text() == ("Click a cell to change it; select several rows to "
                                      "change them together."),
          hint[0].text() if hint else None)
    return r


def visible_rows(r):
    return [n for n, x in sorted(r.items(), key=lambda kv: kv[1]["row"]) if not x["tag"]]


def rows_edit(d, front, r):
    plain = visible_rows(r)
    one, others = plain[1], plain[2:]
    before = rows()
    click_cell(one, COL_STYLE)
    combo = editor(QtWidgets.QComboBox, "cb_Style")
    if not check("a click on a row's Style cell opens a dropdown of the styles",
                 combo is not None and combo.count() > 2,
                 combo.count() if combo else None):
        return
    want = combo.itemText(1)
    combo.setCurrentIndex(1)
    combo.activated.emit(1)
    settle(0.6)
    close_popups()
    after = rows()
    check("... the style chosen is that row's", after[one]["style"] == want,
          "%s -> %s" % (before[one]["style"], after[one]["style"]))
    check("... the other rows as they were",
          all(after[n]["style"] == before[n]["style"] for n in plain if n != one),
          [n for n in plain if n != one and after[n]["style"] != before[n]["style"]])
    i = int(one[4:])
    key = ends(front)[i]
    look = formats().get(("Front", key))
    check("... and on the page: the edge's format has it", look is not None and look[1] == "2",
          look)
    check("... it is marked changed (bold)", after[one]["bold"], after[one]["bold"])

    three = others[:3]
    rest = others[3]
    select(three)
    check("three rows selected with Ctrl", selected() == sorted(three), selected())
    click_cell(three[1], COL_WEIGHT)
    spin = editor(QtWidgets.QDoubleSpinBox, "dsb_Weight")
    if not check("a click on the Weight cell of one opens a spin box", spin is not None):
        return
    spin.setValue(0.5)
    settle(0.4)
    QtWidgets.QApplication.sendEvent(spin, QtGui.QKeyEvent(QtCore.QEvent.KeyPress,
                                                           Qt.Key_Return, Qt.NoModifier))
    settle(0.4)
    after = rows()
    check("... the weight set is all three's",
          all(after[n]["weight"] == "0.50" for n in three), [after[n]["weight"] for n in three])
    check("... a row not selected keeps its own", after[rest]["weight"] == before[rest]["weight"],
          after[rest]["weight"])
    check("... the selection kept", selected() == sorted(three), selected())


def rows_eye(d, front, r):
    plain = visible_rows(r)
    a, b, c = plain[-1], plain[-2], plain[-3]
    select([c])
    click_cell(a, COL_EYE)
    after = rows()
    check("the eye of a row not selected: that row alone hides, greyed, still listed",
          not after[a]["eye"] and not after[a]["shown"] and after[a]["listed"]
          and after[b]["eye"] and after[c]["eye"],
          {n: (after[n]["eye"], after[n]["shown"]) for n in (a, b, c)})
    select([b, c])
    click_cell(b, COL_EYE)
    after = rows()
    check("the eye of a selected row: every selected row hides",
          not after[b]["eye"] and not after[c]["eye"],
          {n: after[n]["eye"] for n in (b, c)})
    header_eye()
    after = rows()
    check("the header's eye: the selected rows show again",
          after[b]["eye"] and after[c]["eye"] and not after[a]["eye"],
          {n: after[n]["eye"] for n in (a, b, c)})


def rows_filter(d, front):
    r = rows()
    filter_to("Hidden")
    now = rows()
    listed = sorted(n for n, x in now.items() if x["listed"])
    check("filter Hidden: the hidden edges only",
          listed and listed == sorted(n for n, x in r.items() if x["tag"] == "hidden"), listed)
    filter_to("Cosmetic")
    now = rows()
    listed = sorted(n for n, x in now.items() if x["listed"])
    check("filter Cosmetic: the cosmetic and center lines only",
          listed == sorted(n for n, x in r.items() if x["tag"] in ("cosmetic", "center line"))
          and len(listed) == 2, listed)
    filter_to("Changed")
    now = rows()
    listed = sorted(n for n, x in now.items() if x["listed"])
    bold = sorted(n for n, x in now.items() if x["bold"])
    check("filter Changed: the rows changed, each in bold", listed and listed == bold,
          "listed %s, bold %s" % (listed, bold))
    filter_to("All")
    now = rows()
    check("filter All: every row", all(x["listed"] for x in now.values()), len(now))


def rows_hover(d, front, r):
    plain = visible_rows(r)
    name = plain[2]
    t = tree()
    mouse(t.viewport(), QtCore.QEvent.MouseMove, cell_pos(name, COL_LINE))
    settle(0.4)
    paths = hover_paths()
    key = ends(front)[int(name[4:])]
    check("hovering a row draws its edge on the page", len(paths) == 1 and covers(paths, front, key),
          "%d paths" % len(paths))
    QtWidgets.QApplication.sendEvent(t.viewport(), QtCore.QEvent(QtCore.QEvent.Leave))
    settle(0.3)
    check("... leaving the list clears it", hover_paths() == [], len(hover_paths()))


def rows_show_all(d, front):
    steps = d.UndoCount
    hidden_before = [n for n, x in rows().items() if not x["eye"]]
    note("INFO lines hidden before Show all: %s" % hidden_before)
    buttons = visible_named(QtWidgets.QPushButton, "pb_ShowAll")
    if not check("Show all is there", buttons):
        return
    buttons[0].click()
    settle(0.6)
    now = rows()
    check("Show all: every line shown, the edge hidden before too",
          "Edge0" in hidden_before and all(x["eye"] for x in now.values()),
          [n for n, x in now.items() if not x["eye"]])
    check("... no undo step of its own", d.UndoCount == steps, "%d -> %d" % (steps, d.UndoCount))


def rows_cancel(d, front, before):
    steps = d.UndoCount
    press("cancel")
    settle(1.0)
    check("Cancel: every line as before", formats() == before,
          sorted(set(formats().items()) ^ set(before.items()))[:4])
    check("... no step", d.UndoCount == steps, "%d -> %d" % (steps, d.UndoCount))


def rows_ok(d, front):
    before = formats()
    steps = d.UndoCount
    if not start(front):
        check("the panel opens again", False)
        return
    plain = visible_rows(rows())
    two = plain[1:3]
    select(two)
    click_cell(two[0], COL_COLOR)
    dlg = colour_dialog()
    if not check("a click on the Color cell opens the picker", dlg is not None):
        finish()
        return
    dlg.setCurrentColor(QtGui.QColor(255, 0, 0))
    dlg.accept()
    settle(0.6)
    now = rows()
    check("... the colour picked is both selected rows'",
          all(now[n]["color"] == "#ff0000" for n in two), [now[n]["color"] for n in two])
    press("ok")
    settle(1.0)
    after = formats()
    names = [n for n in d.UndoNames]
    check("OK: one undo step, named", d.UndoCount == steps + 1 and names and names[0] == STEP,
          "%d -> %d, %s" % (steps, d.UndoCount, names[:2]))
    keys = [("Front", ends(front)[int(n[4:])]) for n in two]
    check("... the two edges are red",
          all(after.get(k) and (after[k][0] or "").lower().startswith("#ff0000") for k in keys),
          [after.get(k) for k in keys])
    d.undo()
    settle(1.0)
    check("... undone: every line as before", formats() == before,
          sorted(set(formats().items()) ^ set(before.items()))[:4])


def rows_least_width(d, front):
    if not start(front):
        check("the panel opens for the width rows", False)
        return
    t = tree()
    dock = task_dock()
    mw().resize(1400, 900)
    settle(0.5)
    mw().resizeDocks([dock], [40], Qt.Horizontal)
    settle(1.0)
    hv = t.header()
    widths = [hv.sectionSize(c) for c in range(t.columnCount())]
    total = sum(widths)
    bold = QtGui.QFont(t.font())
    bold.setBold(True)
    fm = QtGui.QFontMetrics(bold)
    longest = max(fm.horizontalAdvance(n + ("" if not x["tag"] else " \u00b7 " + x["tag"]))
                  for n, x in rows().items())
    need = {
        COL_EYE: 16,
        COL_LINE: longest,
        COL_STYLE: 40,
        COL_WEIGHT: QtGui.QFontMetrics(hv.font()).horizontalAdvance("Weight (mm)"),
        COL_COLOR: 24,
    }
    short = {c: (widths[c], need[c]) for c in need if widths[c] < need[c]}
    note("INFO least width: dock %d, list viewport %d, sections %s, longest line %d"
         % (dock.width(), t.viewport().width(), widths, longest))
    check("the panel at its least width: every column whole", not short, short)
    check("... nothing behind a sideways scroll", total <= t.viewport().width() + 1,
          "sections %d, viewport %d" % (total, t.viewport().width()))
    finish()


def run():
    watchdog = QtCore.QTimer()
    watchdog.timeout.connect(close_boxes)
    watchdog.start(300)
    state["watchdog"] = watchdog
    try:
        import TechDrawGui  # noqa: F401
        d, front = build()
        before = formats()
        if not check("the panel opens on the view", start(front)):
            return
        r = rows_panel(d, front)
        rows_hover(d, front, r)
        rows_edit(d, front, r)
        rows_eye(d, front, r)
        rows_filter(d, front)
        rows_show_all(d, front)
        rows_cancel(d, front, before)
        rows_ok(d, front)
        rows_least_width(d, front)
        check("no message box at any point", not state["boxes"], state["boxes"])
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            finish()
        except Exception:
            pass
        for n in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
