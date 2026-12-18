"""A dimension whose reference is missing is not guessed at a recompute; its edit guesses, draws it
measured from the guess in red, and OK accepts the guess (register 449; the reporter on stage
12c: "Why after reattach to Edge13 by selecting in the page no longer corrects the dimension
now"; ruled: "without guess, recompute shall mark reference missing if name and geometry search
both fail. the error should say so. guess/fallback only happen on edit. Cancel just revert back
to before editing state").

The model of tests/gui/td-dimension-kept-by-number.py: a box with a hole, a section across the
hole, a Distance on an outer edge (Outer) and one on an edge of the hole (Inner); the file saved
with the plane outside the box and the saved names taken out, opened, and the plane put
elsewhere along the hole -- no edge has Inner's saved geometry or name. The page drawn by Qt.
Claims, with each change of an edit an undo step of its own (View/EditStepEachChange on, the
default) and with the panel holding one transaction to OK (off):
  - recomputed: Inner in error, marked missing (MissingReferences), its message saying the
    element it was made on is missing, neither its name nor its shape found, in the words the
    user approved on 2026-12-13: the section's Label ("Section003  - ", as stage 12e had it)
    quoted trimmed, the view and the element said once, no "Not measured"; its reference left
    as it was;
  - its edit opened: the page draws it measured from the guess, Edge-number the same -- its
    lines where the guessed edge is, not where its last good drawing was -- in the error
    colour; in error still, marked, its reference unchanged; the panel's warning names the
    guess and asks for a check, in the approved words, the guessed row's tool tip the same, and
    the report says it once in its approved words;
  - another object changed and recomputed during the edit: the guess drawn still, red; a copy
    saved during the edit opens as before the edit, missing, its reference as it was;
  - Cancel: exactly as before the edit -- in error, marked, the same message, drawn as before
    -- and no undo step;
  - edited again, OK: valid, the mark gone, drawn where the edit drew it, not in the error
    colour; one undo step; one undo puts it back missing;
  - a recompute outside an edit guesses nothing: still missing;
  - its edit, Reattach, the guessed edge picked: accepted at once, valid; OK, one undo step;
  - Outer, found and valid: Reattach picking its own edge changes nothing, the status bar says
    so, no undo step;
  - a file with the mark saved under its older name, KeptByNumber, opens marked missing and in
    error, touching nothing the same file saved now does not;
  - the panel says no copy of the recompute error (the user, 2026-12-13): with a guess, "Reference
    guessed" and the guess (above); with nothing to guess (the plane past the hole, Inner's
    number on no edge: the recompute says the view has no such edge), "Reference missing" and
    what to do; with an error not about a reference
    (Outer made a radius), "Recompute failed" and the error, as before.
"""
import html
import os
import re
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
OUTSIDE = V(-5, 5, 5)
MADE = V(5, 5, 5)
ELSEWHERE = V(4, 5, 5)
PAST_HOLE = V(2, 5, 5)  # the hole is 3 to 7 along X: the cut a plain square
REZ = 10.0
MISSING = "is missing"
# the section's Label as the section panel left it on stage 12e: the messages quote it trimmed
SECTION_LABEL = "Section003  - "
# the texts the user approved for 449's messages (2026-12-13)
MISSING_SAID = ('Distance dimension on %s of "Section003": the element it was made on is missing '
                "(neither its name nor its shape is found). Edit the dimension to check a guessed "
                "element or pick the right one, or put the section plane back.")
GUESS_SAID = ("Guessed when this edit opened: %s, the element that has the old number now. It is "
              "drawn in red until you accept it. Check carefully that it is the element to "
              "measure: OK accepts it, Reattach picks another, Cancel leaves the dimension as it "
              "was.")
REPORT_SAID = ("Inner: %s guessed for this edit (it has the old number now). Check it: OK accepts "
               "it, Cancel leaves the dimension as it was.")
# the panel's words (the user, 2026-12-13: "when editing the error dimension, i don't think it
# make sense to repeat the same error message in the edit panel")
# an element the view no longer has (notes, 2026-12-13: in the form of the others, with a
# remedy at the end)
GONE_SAID = ('Distance dimension on %s of "Section": the view has no %s now. Edit the dimension to '
             "pick the element, or put the section plane back.")
MISSING_PANEL = ("%s: the element it was made on is missing (neither its name nor its shape is "
                 "found). Pick the element with Reattach, or Cancel to leave the dimension as it "
                 "was.")
TDGEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
COLORS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Colors")
# QGraphicsItem types (TechDrawGui): the dimension, its label, the label's text, its lines
DIMENSION = QtWidgets.QGraphicsItem.UserType + 106
LABEL = QtWidgets.QGraphicsItem.UserType + 107
TEXT = QtWidgets.QGraphicsItem.UserType + 130
LINES = QtWidgets.QGraphicsItem.UserType + 175
LOOK_SCALE = 0.4  # the page view's scale while a dimension is looked at


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def waiting(doc):
    return [o.Name for o in doc.Objects
            if hasattr(o, "waitingForResult") and o.waitingForResult()]


def settle(doc, most=60):
    end = time.time() + most
    pump(0.3)
    while time.time() < end:
        if not waiting(doc):
            pump(1.0)
            if not waiting(doc):
                return True
        pump(0.05)
    return False


def ends(view):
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


def picks(drawn):
    """an outer edge and an edge of the hole: straight, 10 long, across the view"""
    def length(e):
        (x1, y1), (x2, y2) = e[0], e[-1]
        return ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
    long_ = [i for i, e in enumerate(drawn) if len(e) == 2 and abs(length(e) - 10.0) < 0.01]
    across = [i for i in long_ if drawn[i][0][0] == drawn[i][1][0]]
    if not across:
        across = [i for i in long_ if drawn[i][0][1] == drawn[i][1][1]]
        axis = 1
    else:
        axis = 0
    at = lambda i: drawn[i][0][axis]
    lo = min(at(i) for i in across)
    hi = max(at(i) for i in across)
    outer = [i for i in across if at(i) in (lo, hi)]
    inner = [i for i in across if at(i) not in (lo, hi)]
    return outer[0], inner[0]


def marked(dim):
    return list(getattr(dim, "MissingReferences", []) or [])


def state(dim):
    """(in error, marked missing, the status says missing)"""
    return ("Invalid" in dim.State, marked(dim), MISSING in dim.getStatusString())


def build(path, plane):
    doc = FreeCAD.newDocument("Kept")
    box = doc.addObject("Part::Box", "Box")
    hole = doc.addObject("Part::Cylinder", "Hole")
    hole.Radius = 2
    hole.Height = 30
    hole.Placement.Base = V(5, 5, -10)
    body = doc.addObject("Part::Cut", "Body")
    body.Base = box
    body.Tool = hole
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [body]
    view.Direction = V(0, 0, 1)
    doc.recompute()
    settle(doc)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = view
    section.Source = [body]
    section.SectionNormal = V(1, 0, 0)
    section.Direction = V(1, 0, 0)
    section.SectionOrigin = MADE
    section.Scale = 5.0
    doc.recompute()
    settle(doc)
    outer, inner = picks(ends(section))
    # their labels apart, each told by where it is (item_of())
    for name, index, at in (("Outer", outer, (-40.0, 0.0)), ("Inner", inner, (12.0, 0.0))):
        dim = doc.addObject("TechDraw::DrawViewDimension", name)
        dim.Type = "Distance"
        dim.References2D = [(section, "Edge%d" % index)]
        page.addView(dim)
        dim.X, dim.Y = at
    doc.recompute()
    settle(doc)
    section.SectionOrigin = plane
    doc.recompute()
    settle(doc)
    saved = os.path.join(OUT, "saved.FCStd")
    doc.BlobCompression = "Deflate"
    doc.saveAs(saved)
    FreeCAD.closeDocument(doc.Name)
    with zipfile.ZipFile(saved) as src, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "Document.xml":
                data = re.sub(r'(<Property name="SavedNames" type="App::PropertyStringList"'
                              r'[^>]*>\s*<StringList count=")\d+("\s*>).*?(</StringList>)',
                              r"\g<1>0\g<2>\g<3>", data.decode("utf-8"),
                              flags=re.S).encode("utf-8")
            dst.writestr(item, data)
    return {"Outer": "Edge%d" % outer, "Inner": "Edge%d" % inner}


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def panel(cls):
    for w in mw().findChildren(QtWidgets.QWidget):
        if w.isVisible() and w.metaObject().className() == cls:
            return w
    return None


def press(doc, role):
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if not box.isVisible():
            continue
        button = box.button(role)
        if button is not None and button.isVisible():
            button.click()
            settle(doc)
            return True
    return False


def action_label():
    return next((w for w in mw().statusBar().findChildren(QtWidgets.QLabel)
                 if w.objectName() in ("actionLabel", "SB_ActionLabel")), None)


def is_red(p):
    return p.red() > 120 and p.red() - max(p.green(), p.blue()) > 60


def plain_text(item):
    obj = item.toGraphicsObject()
    if obj is not None and hasattr(obj, "toPlainText"):
        return obj.toPlainText()
    obj = shiboken6.wrapInstance(shiboken6.getCppPointer(obj)[0], QtWidgets.QGraphicsTextItem)
    return obj.toPlainText()


def item_of(doc, name):
    """the page's item of dimension `name`: the one whose label is at its X and Y from its
    view (children read by type; never parentItem())"""
    gv = page_view()
    dim = doc.getObject(name)
    view = dim.References2D[0][0]
    at = QtCore.QPointF(REZ * (float(view.X) + float(dim.X)),
                        -REZ * (float(view.Y) + float(dim.Y)))
    found, best = None, None
    for it in gv.scene().items():
        if it.type() != DIMENSION:
            continue
        for c in it.childItems():
            if c.type() == LABEL:
                d = c.sceneBoundingRect().center() - at
                far = abs(d.x()) + abs(d.y())
                if best is None or far < best:
                    found, best = it, far
    return found if best is not None and best < 20 * REZ else None


def look(doc, name, shot):
    """how the page draws dimension `name`: its text, its lines' scene rectangle (rounded), the
    error-coloured pixels over its lines"""
    gv = page_view()
    it = item_of(doc, name)
    if it is None:
        return None
    got = {"text": "", "lines": None, "red": None}

    def lines_rect():
        for child in it.childItems():
            if child.type() == LINES and child.isVisible():
                return child.sceneBoundingRect()
        return None

    for child in it.childItems():
        if child.type() == LABEL:
            got["text"] = " ".join(plain_text(t) for t in child.childItems()
                                   if t.type() == TEXT and t.isVisible() and plain_text(t))
    rect = lines_rect()
    if rect is not None:
        # The lines at one fixed scale, centred: the pixels counted depend on
        # the drawing alone, not on the view's size, which the task panel can
        # change and not give back (stage 18 on Windows: 372 px wide before
        # an edit, 342 after its Cancel). Scrolling is by whole pixels, so the
        # lines' sub-pixel place is the same at any size. At this scale the
        # lines (about 520 x 190 scene units) fit a viewport of 240 x 100.
        gv.resetTransform()
        gv.scale(LOOK_SCALE, LOOK_SCALE)
        gv.centerOn(rect.center())
        pump(0.8)
        # Their rectangle read at that scale too: it holds the lines' pick
        # band, a few screen pixels wide at the zoom the page last settled at
        # (602), and the page's own zoom follows the view's size -- read at
        # that zoom, the same lines measured 2 units wider after Cancel than
        # before the edit (register 679). The band follows this scale once
        # the page has painted at it (QGVPage::syncPickScale, 150 ms).
        rect = lines_rect()
        if rect is None:
            return got
        got["lines"] = tuple(round(v, 1) for v in (rect.left(), rect.top(),
                                                   rect.right(), rect.bottom()))
        port = gv.viewport()
        port.repaint()
        pump(0.3)
        img = port.grab().toImage()
        img.save(os.path.join(OUT, shot + ".png"))
        tl = gv.mapFromScene(rect.topLeft())
        br = gv.mapFromScene(rect.bottomRight())
        ratio = img.devicePixelRatio()
        n = 0
        for y in range(int(min(tl.y(), br.y()) * ratio), int(max(tl.y(), br.y()) * ratio) + 1):
            for x in range(int(min(tl.x(), br.x()) * ratio),
                           int(max(tl.x(), br.x()) * ratio) + 1):
                if 0 <= x < img.width() and 0 <= y < img.height():
                    if is_red(QtGui.QColor(img.pixel(x, y))):
                        n += 1
        got["red"] = n
    return got


def sub(dim):
    return dim.References2D[0][1][0]


def open_edit(doc, dim):
    dim.ViewObject.doubleClicked()
    settle(doc)
    return panel("TechDrawGui::TaskDimension")


def reattach_pick(doc, p, edge):
    lw = p.findChild(QtWidgets.QListWidget, "lwReferences")
    button = p.findChild(QtWidgets.QPushButton, "pbReattach")
    lw.setCurrentRow(0)
    pump(0.3)
    button.click()
    pump(0.5)
    label = action_label()
    if label is not None:
        label.setText("")
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Section", edge)
    settle(doc)
    return button, label.text() if label is not None else ""


def report():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTextEdit):
        if w.metaObject().className() == "Gui::DockWnd::ReportOutput":
            return w.toPlainText()
    return ""


def row_tip(p, element):
    lw = p.findChild(QtWidgets.QListWidget, "lwReferences")
    for row in range(lw.count() if lw is not None else 0):
        if lw.item(row).text() == element:
            return lw.item(row).toolTip()
    return None


def panel_message(p):
    label = p.findChild(QtWidgets.QLabel, "lMessage")
    return label.text() if label is not None and label.isVisible() else ""


def panel_plain(p):
    """the panel's message as read: a line break for each <br/>, no tags"""
    text = re.sub(r"<br\s*/?>", "\n", panel_message(p))
    return html.unescape(re.sub(r"<[^>]*>", "", text))


def scenario(leg, each):
    # EditStepEachChange decides alone: PerViewEdit, on in some profiles, makes every change a
    # step whatever it says (Gui::EditSteps::wanted())
    view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
    view.SetBool("EditStepEachChange", each)
    view.SetBool("PerViewEdit", False)
    path = os.path.join(OUT, leg.replace(" ", "-") + "-outside.FCStd")
    subs = build(path, OUTSIDE)
    doc = FreeCAD.openDocument(path)
    doc.UndoMode = 1
    settle(doc)
    doc.Section.Label = SECTION_LABEL
    doc.Section.SectionOrigin = ELSEWHERE
    doc.recompute()
    settle(doc)
    FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
    settle(doc)
    edge = subs["Inner"]
    said = doc.Inner.getStatusString()
    note("INFO %s: Inner on %s, Outer on %s; Inner's status: %s" % (leg, edge, subs["Outer"],
                                                                    said))
    check("%s: recomputed: Inner in error, marked missing, said, its reference as it was"
          % leg, state(doc.Inner) == (True, [edge], True) and sub(doc.Inner) == edge,
          (state(doc.Inner), sub(doc.Inner)))
    check("%s: ... the words approved: the view's Label quoted and trimmed, the view and the "
          "element said once, no 'Not measured'" % leg, said == MISSING_SAID % edge,
          (said, MISSING_SAID % edge))
    before = look(doc, "Inner", leg + "-before")
    note("INFO %s: drawn before the edit %s" % (leg, before))
    status_before = said

    # the edit guesses, draws from the guess in red; Cancel puts all back
    undo = doc.UndoCount
    logged = len(report())
    p = open_edit(doc, doc.Inner)
    if not check("%s: Inner's panel open" % leg, p is not None):
        return
    guessed = look(doc, "Inner", leg + "-in-edit")
    message = panel_message(p)
    # each line read without the time the report puts in front of it
    reported = [re.sub(r"^\d+:\d+:\d+\s+", "", ln) for ln in report()[logged:].splitlines()
                if "guessed" in ln]
    check("%s: ... the panel's words approved: the guess, the old number, drawn red, check it"
          % leg, (GUESS_SAID % edge) in message, (message, GUESS_SAID % edge))
    check("%s: ... the panel says 'Reference guessed' and the guess only, in red: no copy of "
          "the recompute error, no 'Recompute failed'" % leg,
          panel_plain(p) == "Reference guessed\n" + GUESS_SAID % edge
          and "color='red'" in message, (panel_plain(p), message))
    check("%s: ... the guessed row's tool tip the same words" % leg,
          row_tip(p, edge) == GUESS_SAID % edge, row_tip(p, edge))
    check("%s: ... the report's words approved, said once" % leg,
          reported == [REPORT_SAID % edge], (reported, REPORT_SAID % edge))
    note("INFO %s: drawn in the edit %s; the panel says: %s" % (leg, guessed, message))
    check("%s: in the edit, drawn from the guess: its lines moved off the last good drawing, "
          "in the error colour" % leg,
          guessed is not None and before is not None and guessed["lines"] != before["lines"]
          and (guessed["red"] or 0) > 20, (before, guessed))
    check("%s: ... in error still, marked, its reference unchanged" % leg,
          state(doc.Inner) == (True, [edge], True) and sub(doc.Inner) == edge,
          (state(doc.Inner), sub(doc.Inner)))
    check("%s: ... the panel's warning names the guess and asks for a check" % leg,
          "Guessed" in message and edge in message and "heck" in message, message)
    # another object changed and recomputed during the edit: the guess stays drawn, red. In
    # the per-step leg only: with one transaction held, what is done here outside the panel
    # goes into the edit's transaction, and the copy opened commits it (main e93cd1569a as
    # well) -- not this register's, and it would spoil the Cancel claim below
    if each:
        doc.Outer.X = float(doc.Outer.X) + 1.0
        doc.recompute()
        settle(doc)
        still = look(doc, "Inner", leg + "-in-edit-recomputed")
        check("%s: a recompute during the edit: the guess drawn still, in the error colour, "
              "in error still" % leg,
              still is not None and still["lines"] == guessed["lines"] and (still["red"] or 0) > 20
              and state(doc.Inner) == (True, [edge], True), (still, guessed, state(doc.Inner)))
        # a save during the edit writes the dimension as it was before the edit
        copy = os.path.join(OUT, leg.replace(" ", "-") + "-saved-in-edit.FCStd")
        doc.saveCopy(copy)
        other = FreeCAD.openDocument(copy)
        settle(other)
        check("%s: a copy saved during the edit opens as before the edit: missing, its reference "
              "as it was" % leg,
              state(other.Inner) == (True, [edge], True) and sub(other.Inner) == edge,
              (state(other.Inner), sub(other.Inner)))
        FreeCAD.closeDocument(other.Name)
        FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
        settle(doc)
    check("%s: Cancel pressed" % leg, press(doc, QtWidgets.QDialogButtonBox.Cancel))
    after = look(doc, "Inner", leg + "-cancelled")
    check("%s: after Cancel exactly as before: in error, marked, the same message, drawn as "
          "before, no undo step" % leg,
          state(doc.Inner) == (True, [edge], True) and sub(doc.Inner) == edge
          and doc.Inner.getStatusString() == status_before and after == before
          and doc.UndoCount == undo,
          (state(doc.Inner), after, before, undo, doc.UndoCount))

    # OK accepts the guess
    undo = doc.UndoCount
    p = open_edit(doc, doc.Inner)
    if not check("%s: Inner's panel open again" % leg, p is not None):
        return
    check("%s: OK pressed" % leg, press(doc, QtWidgets.QDialogButtonBox.Ok))
    accepted = look(doc, "Inner", leg + "-accepted")
    names = list(doc.UndoNames)[:3]
    note("INFO %s: drawn after OK %s; undo %d -> %d %s" % (leg, accepted, undo, doc.UndoCount,
                                                           names))
    check("%s: after OK valid, the mark gone, on %s" % (leg, edge),
          state(doc.Inner) == (False, [], False) and sub(doc.Inner) == edge,
          (state(doc.Inner), sub(doc.Inner), doc.Inner.getStatusString()))
    check("%s: ... drawn where the edit drew it, not in the error colour" % leg,
          accepted is not None and guessed is not None
          and accepted["lines"] == guessed["lines"]
          and (accepted["red"] or 0) < 0.05 * (guessed["red"] or 0),
          (accepted, guessed))
    check("%s: ... one undo step" % leg, doc.UndoCount == undo + 1, (undo, doc.UndoCount, names))
    # the step named for what was done: OK's own with each change a step, the edit's with one
    # transaction (not the panel's class name)
    named = "Accept guessed reference" if each else "Edit dimension"
    check("%s: ... named %r in the undo list" % (leg, named), names[:1] == [named], names)
    doc.undo()
    doc.recompute()
    settle(doc)
    check("%s: one undo: missing again" % leg, state(doc.Inner) == (True, [edge], True),
          state(doc.Inner))

    # a recompute outside an edit guesses nothing
    doc.Inner.touch()
    doc.Section.touch()
    doc.recompute()
    settle(doc)
    check("%s: a recompute outside an edit: still missing, nothing guessed" % leg,
          state(doc.Inner) == (True, [edge], True) and sub(doc.Inner) == edge,
          (state(doc.Inner), sub(doc.Inner)))

    # Reattach picking the guessed edge accepts it
    undo = doc.UndoCount
    p = open_edit(doc, doc.Inner)
    if not check("%s: Inner's panel open for Reattach" % leg, p is not None):
        return
    button, said = reattach_pick(doc, p, edge)
    # one edge is a whole distance, at once; Reattach stays down for a second element (the
    # user, 2026-12-13: picks gathered into a set)
    check("%s: Reattach, the guessed edge picked: accepted at once, valid, Reattach still down"
          % leg, state(doc.Inner) == (False, [], False) and sub(doc.Inner) == edge
          and button.isChecked(), (state(doc.Inner), sub(doc.Inner), said))
    check("%s: OK pressed" % leg, press(doc, QtWidgets.QDialogButtonBox.Ok))
    check("%s: ... valid, one undo step" % leg,
          state(doc.Inner) == (False, [], False) and doc.UndoCount == undo + 1,
          (state(doc.Inner), undo, doc.UndoCount, list(doc.UndoNames)[:3]))

    # a dimension found and valid: its own edge picked changes nothing
    undo = doc.UndoCount
    was = (sub(doc.Outer), state(doc.Outer))
    p = open_edit(doc, doc.Outer)
    if not check("%s: Outer's panel open" % leg, p is not None):
        return
    button, said = reattach_pick(doc, p, subs["Outer"])
    check("%s: Outer, its own edge picked: nothing changes, the status bar says so, Reattach "
          "still down" % leg,
          (sub(doc.Outer), state(doc.Outer)) == was and subs["Outer"] in said
          and "nothing" in said and button.isChecked(),
          ((sub(doc.Outer), state(doc.Outer)), was, said))
    check("%s: OK pressed" % leg, press(doc, QtWidgets.QDialogButtonBox.Ok))
    check("%s: ... no undo step" % leg, doc.UndoCount == undo,
          (undo, doc.UndoCount, list(doc.UndoNames)[:3]))
    FreeCAD.closeDocument(doc.Name)


def panel_cases():
    """the panel with nothing to guess, and with an error that is not about a reference"""
    view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
    view.SetBool("EditStepEachChange", True)
    view.SetBool("PerViewEdit", False)
    path = os.path.join(OUT, "panel-cases-outside.FCStd")
    subs = build(path, OUTSIDE)
    doc = FreeCAD.openDocument(path)
    settle(doc)
    doc.Section.SectionOrigin = PAST_HOLE
    doc.recompute()
    settle(doc)
    FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
    settle(doc)
    edge = subs["Inner"]
    count = len(ends(doc.Section))
    note("INFO nothing to guess: Inner on %s, the section has %d edges; Inner's status: %s"
         % (edge, count, doc.Inner.getStatusString()))
    # its number on no edge: the recompute says the view has no such edge; nothing is there for
    # the edit to guess from, its name and its shape found nowhere
    check("nothing to guess: the plane past the hole, Inner's number on no edge, Inner in error",
          int(edge[4:]) >= count and "Invalid" in doc.Inner.State,
          (edge, count, doc.Inner.State))
    check("... its error in the form of the others: the element and the quoted Label in the head, "
          "a remedy at the end", doc.Inner.getStatusString() == GONE_SAID % (edge, edge),
          (doc.Inner.getStatusString(), GONE_SAID % (edge, edge)))
    p = open_edit(doc, doc.Inner)
    if check("nothing to guess: Inner's panel open", p is not None):
        message = panel_message(p)
        check("... the panel says 'Reference missing', the element and what to do, in red; no "
              "copy of the recompute error",
              panel_plain(p) == "Reference missing\n" + MISSING_PANEL % edge
              and "color='red'" in message, (panel_plain(p), message))
        check("... Cancel pressed", press(doc, QtWidgets.QDialogButtonBox.Cancel))

    # an error not about a reference: the panel says it as before
    doc.Outer.Type = "Radius"
    doc.recompute()
    settle(doc)
    said = doc.Outer.getStatusString()
    note("INFO not a reference's: Outer as a radius; its status: %s" % said)
    check("not a reference's: Outer as a radius on a line, in error, not marked",
          "Invalid" in doc.Outer.State and not marked(doc.Outer), (doc.Outer.State, said))
    p = open_edit(doc, doc.Outer)
    if check("not a reference's: Outer's panel open", p is not None):
        check("... the panel says 'Recompute failed' and the recompute error, as before",
              panel_plain(p) == "Recompute failed\n" + said, (panel_plain(p), said))
        check("... Cancel pressed", press(doc, QtWidgets.QDialogButtonBox.Cancel))
    FreeCAD.closeDocument(doc.Name)


def touched(doc):
    return sorted(o.Name for o in doc.Objects if "Touched" in o.State)


def older_file():
    """a file saved with the mark under its older name, KeptByNumber, opens marked missing and
    in error, and touches nothing the same file saved now does not"""
    path = os.path.join(OUT, "older-outside.FCStd")
    subs = build(path, OUTSIDE)
    doc = FreeCAD.openDocument(path)
    settle(doc)
    doc.Section.SectionOrigin = ELSEWHERE
    doc.recompute()
    settle(doc)
    now = os.path.join(OUT, "older-now.FCStd")
    doc.BlobCompression = "Deflate"
    doc.saveAs(now)
    FreeCAD.closeDocument(doc.Name)
    older = os.path.join(OUT, "older-kept.FCStd")
    with zipfile.ZipFile(now) as src, zipfile.ZipFile(older, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "Document.xml":
                data = data.replace(b'name="MissingReferences"', b'name="KeptByNumber"')
            dst.writestr(item, data)
    doc = FreeCAD.openDocument(now)
    settle(doc)
    control = (state(doc.Inner), touched(doc))
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(older)
    settle(doc)
    got = (state(doc.Inner), touched(doc))
    check("an older file, the mark saved as KeptByNumber: opens marked missing, in error, "
          "touching nothing the same file saved now does not",
          got == control and got[0] == (True, [subs["Inner"]], True), (got, control))
    FreeCAD.closeDocument(doc.Name)


def run():
    view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
    had_vg = TDGEN.GetBool("PageRendererVg", False)
    had_pve = view.GetBool("PerViewEdit") if "PerViewEdit" in view.GetBools() else None
    try:
        import Part  # noqa: F401
        import TechDraw  # noqa: F401

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        TDGEN.SetBool("StoreProjectedGeometry", False)
        TDGEN.SetBool("PageRendererVg", False)
        mw().showMaximized()
        scenario("each change a step", True)
        scenario("one transaction to OK", False)
        view.RemBool("EditStepEachChange")
        view.RemBool("PerViewEdit")
        older_file()
        panel_cases()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        view.RemBool("EditStepEachChange")
        if had_pve is None:
            view.RemBool("PerViewEdit")
        else:
            view.SetBool("PerViewEdit", had_pve)
        TDGEN.RemBool("StoreProjectedGeometry")
        TDGEN.SetBool("PageRendererVg", had_vg)
        for name in list(FreeCAD.listDocuments().keys()):
            try:
                FreeCADGui.getDocument(name).resetEdit()
            except Exception:
                pass
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
