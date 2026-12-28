"""A hatch's face and a centre line's face found again by name alone are guessed on their edit, said, accepted by OK, and can be reattached.

The reporter, 2026-11-26, on dimensions first and then: "yes, cover hatches
and centre lines too" -- in a recompute a reference moves only where the
geometry agrees; one found by its name alone is taken in the edit's panel,
with the amber warning, Cancel restoring it, and the panel can reattach.

Two boxes seen from above: two faces, of 100 and of 200. A hatch and a face
centre line on Face0; each moved to Face1 with Face0's name and a saved
geometry that is nothing in the view. Register 449 ruled: "guess/fallback
only happen on edit. Cancel just revert back to before editing state", the
guess shown as its result while the edit is open. Claims, for each:
  - the recompute leaves it on Face1, in error: the hatch is drawn not on Face1 but
    as its last good region, Face0 where it was made, in the error colour (681);
  - its edit's panel guesses Face0 by its name, changing nothing -- the
    reference on Face1 -- and says so in red under "Reference guessed", not
    repeating the recompute's error (the user), the row showing the guess;
    the hatch is drawn on Face0 while the edit is open;
  - Cancel: on Face1, what was saved of it as it was, the hatch drawn as its last
    good region again;
  - edited again, OK accepts the guess: on Face0 (the hatch drawn there);
  - edited again, Reattach with the row selected and Face1 picked in the view
    puts it on Face1, and OK keeps it.
The centre line is not drawn on its guess yet (register 453): only the
reference, the panel and OK are claimed for it.

Runs on the hidden desktop (scripts/gui-test.cmd).
"""
import glob
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import per_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "HatchClReattach"
NOWHERE = "F 1 0 0 999"

state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def panel(cls):
    for w in mw().findChildren(QtWidgets.QWidget):
        if w.isVisible() and w.metaObject().className() == cls:
            return w
    return None


def press(role):
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if not box.isVisible():
            continue
        button = box.button(role)
        if button is not None and button.isVisible():
            button.click()
            settle(2)
            return True
    return False


def again(doc, view):
    view.touch()
    doc.recompute()
    settle(3)


def setup():
    doc = FreeCAD.newDocument(DOC)
    doc.UndoMode = 1
    src = doc.addObject("Part::Feature", "Shape")
    src.Shape = Part.Compound([Part.makeBox(10, 10, 10),
                               Part.makeBox(20, 10, 10, FreeCAD.Vector(30, 0, 0))])
    templates = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                       "Templates", "**", "*A4*Landscape*.svg"), recursive=True)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    if templates:
        tmpl.Template = templates[0]
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [src]
    view.Direction = (0.0, 0.0, 1.0)
    view.X, view.Y = 120, 120
    doc.recompute()
    settle(4)
    page.ViewObject.doubleClicked()
    settle(3)
    return doc, page, view


def reattach(p, doc, view, sub, how):
    lw = p.findChild(QtWidgets.QListWidget, "lwReferences")
    button = p.findChild(QtWidgets.QPushButton, "pbReattach")
    if not check("%s: the reference list and Reattach there" % how,
                 lw is not None and button is not None):
        return False
    lw.setCurrentRow(0)
    button.click()
    settle(0.5)
    check("%s: Reattach down" % how, button.isChecked())
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, sub)
    settle(2)
    check("%s: Reattach up again" % how, not button.isChecked())
    return True


def said(p, how):
    label = p.findChild(QtWidgets.QLabel, "lMessage")
    text = label.text() if label is not None else ""
    check("%s: the panel says it, in red, under \"Reference guessed\", and does not repeat the "
          "recompute's error" % how,
          label is not None and label.isVisible() and "Reference guessed" in text
          and "Guessed when this edit opened: Face0, the element that has the old name now"
          in text and "color='red'" in text and "Recompute failed" not in text, text)
    lw = p.findChild(QtWidgets.QListWidget, "lwReferences")
    row = lw.item(0) if lw is not None and lw.count() else None
    check("%s: the row shows the guess" % how,
          row is not None and row.text() == "Face0"
          and row.foreground().color().name() == "#e01b1b",
          (row.text(), row.foreground().color().name()) if row is not None else None)


REZ = 10.0


def page_view():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def face_rect(view, index):
    """the middle of face `index` on the page, in scene units: its edges kept out"""
    bb = view.getFaceByIndex(index).BoundBox
    k = float(view.Scale)
    x0, x1 = REZ * (view.X + bb.XMin * k), REZ * (view.X + bb.XMax * k)
    y0, y1 = -REZ * (view.Y + bb.YMax * k), -REZ * (view.Y + bb.YMin * k)
    w, h = x1 - x0, y1 - y0
    return QtCore.QRectF(x0 + 0.25 * w, y0 + 0.25 * h, 0.5 * w, 0.5 * h)


def ink(view, shot):
    """(pixels drawn in the middle of Face0, of Face1): a hatched face has many"""
    gv = page_view()
    rects = [face_rect(view, 0), face_rect(view, 1)]
    whole = rects[0].united(rects[1]).adjusted(-60, -60, 60, 60)
    gv.fitInView(whole, QtCore.Qt.KeepAspectRatio)
    settle(0.8)
    port = gv.viewport()
    port.repaint()
    settle(0.3)
    img = per_point(port.grab().toImage())
    img.save(os.path.join(OUT, shot + ".png"))
    out = []
    for r in rects:
        tl, br = gv.mapFromScene(r.topLeft()), gv.mapFromScene(r.bottomRight())
        n = 0
        for y in range(min(tl.y(), br.y()), max(tl.y(), br.y()) + 1):
            for x in range(min(tl.x(), br.x()), max(tl.x(), br.x()) + 1):
                if 0 <= x < img.width() and 0 <= y < img.height():
                    c = QtGui.QColor(img.pixel(x, y))
                    if min(c.red(), c.green(), c.blue()) < 200:
                        n += 1
        out.append(n)
    return tuple(out)


def on(counts, index):
    """drawn on face `index`, not on the other"""
    mine, other = counts[index], counts[1 - index]
    return mine > 50 and mine > 5 * other


def hatch_round(doc, view):
    hatch = doc.addObject("TechDraw::DrawHatch", "Hatch")
    hatch.Source = (view, ["Face0"])
    doc.recompute()
    settle(3)
    names = list(hatch.SavedNames)
    check("hatch: Face0 named", names and names[0], names)
    doc.openTransaction("misplace")
    hatch.Source = (view, ["Face1"])
    hatch.SavedNames = names
    hatch.SavedGeometry = [NOWHERE]
    doc.commitTransaction()
    again(doc, view)
    drawn = ink(view, "hatch-before")
    # In error, it fills not the face its reference has a number for: its last
    # good region, Face0 where it was made, in the error colour (681's ruling)
    check("hatch: the recompute leaves it on Face1, in error; drawn not on Face1 but as its "
          "last good region, Face0",
          list(hatch.Source[1]) == ["Face1"] and "Invalid" in hatch.State and on(drawn, 0),
          (hatch.Source[1], hatch.State, drawn))

    hatch.ViewObject.doubleClicked()
    settle(2)
    p = panel("TechDrawGui::TaskHatch")
    if not check("hatch: its panel open", p is not None):
        return
    check("hatch: the edit guesses Face0 by its name, changing nothing: on Face1",
          list(hatch.Source[1]) == ["Face1"], hatch.Source[1])
    said(p, "hatch")
    drawn = ink(view, "hatch-in-edit")
    check("hatch: drawn on the guess, Face0, while the edit is open", on(drawn, 0), drawn)
    check("hatch: Cancel pressed", press(QtWidgets.QDialogButtonBox.Cancel))
    drawn = ink(view, "hatch-cancelled")
    check("hatch: Cancel leaves it on Face1, in error, drawn as its last good region, Face0",
          list(hatch.Source[1]) == ["Face1"] and on(drawn, 0), (hatch.Source[1], drawn))
    check("hatch: and what was saved of it", list(hatch.SavedGeometry) == [NOWHERE],
          list(hatch.SavedGeometry))

    hatch.ViewObject.doubleClicked()
    settle(2)
    p = panel("TechDrawGui::TaskHatch")
    if not check("hatch: its panel open again", p is not None):
        return
    check("hatch: OK pressed", press(QtWidgets.QDialogButtonBox.Ok))
    doc.recompute()
    settle(2)
    drawn = ink(view, "hatch-accepted")
    check("hatch: OK accepts the guess: on Face0, drawn there",
          list(hatch.Source[1]) == ["Face0"] and on(drawn, 0), (hatch.Source[1], drawn))

    hatch.ViewObject.doubleClicked()
    settle(2)
    p = panel("TechDrawGui::TaskHatch")
    if not check("hatch: its panel open for Reattach", p is not None):
        return
    if reattach(p, doc, view, "Face1", "hatch"):
        check("hatch: Reattach puts it on the face picked", list(hatch.Source[1]) == ["Face1"],
              hatch.Source[1])
    check("hatch: OK pressed", press(QtWidgets.QDialogButtonBox.Ok))
    check("hatch: OK keeps it", list(hatch.Source[1]) == ["Face1"], hatch.Source[1])
    check("hatch: nothing left to take by name", hatch.findByName() == [], hatch.findByName())


def centreline_edge(view, tag):
    n = 0
    while n < 200:
        try:
            cl = view.getCenterLineBySelection("Edge%d" % n)
            if cl is not None and cl.Tag == tag:
                return "Edge%d" % n
        except Exception:
            pass
        n += 1
    return None


def centreline_round(doc, view):
    tag = view.makeCenterLine(["Face0"], 0)
    again(doc, view)
    cl = view.getCenterLine(tag)
    names = list(cl.FaceNames)
    check("centre line: Face0 named", names and names[0], names)
    cl.Faces = ["Face1"]
    cl.FaceGeometry = [NOWHERE]
    again(doc, view)
    cl = view.getCenterLine(tag)
    check("centre line: the recompute leaves it on Face1", list(cl.Faces) == ["Face1"],
          list(cl.Faces))

    def edit():
        edge = centreline_edge(view, tag)
        if not check("centre line: its edge in the view", edge is not None):
            return None
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, view.Name, edge)
        FreeCADGui.runCommand("TechDraw_FaceCenterLine")
        settle(2)
        return panel("TechDrawGui::TaskCenterLine")

    p = edit()
    if not check("centre line: its panel open", p is not None):
        return
    cl = view.getCenterLine(tag)
    check("centre line: the edit guesses Face0 by its name, changing nothing: on Face1",
          list(cl.Faces) == ["Face1"], list(cl.Faces))
    said(p, "centre line")
    check("centre line: Cancel pressed", press(QtWidgets.QDialogButtonBox.Cancel))
    cl = view.getCenterLine(tag)
    check("centre line: Cancel leaves it on Face1", list(cl.Faces) == ["Face1"],
          list(cl.Faces))

    p = edit()
    if not check("centre line: its panel open again", p is not None):
        return
    check("centre line: OK pressed", press(QtWidgets.QDialogButtonBox.Ok))
    cl = view.getCenterLine(tag)
    check("centre line: OK accepts the guess: on Face0", list(cl.Faces) == ["Face0"],
          list(cl.Faces))

    p = edit()
    if not check("centre line: its panel open for Reattach", p is not None):
        return
    if reattach(p, doc, view, "Face1", "centre line"):
        cl = view.getCenterLine(tag)
        check("centre line: Reattach puts it on the face picked", list(cl.Faces) == ["Face1"],
              list(cl.Faces))
    check("centre line: OK pressed", press(QtWidgets.QDialogButtonBox.Ok))
    cl = view.getCenterLine(tag)
    check("centre line: OK keeps it", list(cl.Faces) == ["Face1"], list(cl.Faces))
    check("centre line: nothing left to take by name", cl.findByName(view) == [],
          cl.findByName(view))


def run():
    # the page drawn by Qt, whose picture a grab reads (ink())
    vg = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    state["vg"] = vg.GetBool("PageRendererVg", False)
    vg.SetBool("PageRendererVg", False)
    try:
        doc, page, view = setup()
        check("two faces in the view", len(view.getFaceNames()) == 2, len(view.getFaceNames()))
        hatch_round(doc, view)
        centreline_round(doc, view)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General").SetBool(
        "PageRendererVg", state.get("vg", False))
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
