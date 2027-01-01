# SPDX-License-Identifier: LGPL-2.1-or-later
"""A PartDesign reference guessed when its panel opens keeps the feature in
error until OK; a recompute never guesses.

The user, 2026-12-13: the guess (a reference found again by its name's
history) happens only on edit; the guess re-measures all the same, and the
error stays, telling the user to check carefully; OK recomputes as usual,
which clears it; Cancel goes back to the state before the edit. A recompute
marks the reference missing, and says so, where the name and the geometry
search both fail.

Each case its own body: a box 40 x 20 x 10 and a pocket taking its corner at
x 0, y 0, which trims the top face and the top front edge. The pocket
suppressed, the face and the edge are the box's whole ones, under new names.

Claims:
  - a recompute takes no guess: a fillet on the top front edge keeps it
    missing, in error, and the error names the edge (so do a pad's and a
    mirror's below);
  - the fillet's panel guesses the whole edge; while it is open the fillet
    is in error, its error opening "Guessed when this edit opened:" and
    naming the old edge and the new, ending with what OK and Cancel do; the
    panel's line says what was found; its error header is "References
    guessed", not "Recompute failed";
  - a change in the panel (the radius) recomputes and the error stays;
  - a recompute by the workers while the panel is open: the error stays;
  - saved while the panel is open, the copy reopened says the same: the
    guess is not recorded as accepted; OK on the reopened fillet clears it;
  - OK: the fillet is made, the guessed edge kept, no error;
  - Cancel (a second fillet): the edge missing again, in error, the error
    naming the edge and not the guess;
  - a pad up to the top face: the same mark while open, said once; OK clears it;
  - a mirror of the pocket's solid by its top face (the originals' element
    references): the same mark while open; OK clears it;
  - one guess is said as one ("Check it carefully", the header "Reference
    guessed"); a fillet on two edges, both guessed, as two ("Check them
    carefully", "References guessed").
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "PdGuessOnEdit"
V = FreeCAD.Vector
GUESSED = "Guessed when this edit opened:"
ONE = "Check it carefully: OK accepts it and recomputes, Cancel puts the reference back as it was."
TWO = (
    "Check them carefully: OK accepts them and recomputes, Cancel puts the references back as "
    "they were."
)
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")

state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def said():
    """What the panel's line says was found again"""
    for w in mw().findChildren(QtWidgets.QLabel):
        if w.isVisible() and "Found again by name" in w.text():
            return w.text()
    return ""


def message():
    """The dress-up panel's message line"""
    for w in mw().findChildren(QtWidgets.QLabel):
        if w.objectName() == "message" and w.isVisible():
            return w.text()
    return ""


def error_line():
    """The line a feature's dialog puts over its first panel for an error (register 1656)"""
    for w in mw().findChildren(QtWidgets.QLabel):
        if w.objectName() == "labelError" and w.isVisible():
            return w.text()
    return ""


def press(which):
    for w in mw().findChildren(QtWidgets.QDialogButtonBox):
        b = w.button(which)
        if b is not None and b.isVisible():
            b.click()
            pump(60)
            return True
    return False


def type_into(name, text):
    """Type into the panel's visible spin box `name`, then Enter"""
    dlg = FreeCADGui.Control.activeTaskDialog()
    if dlg is None:
        return False
    box = None
    for w in dlg.getDialogContent():
        for b in w.findChildren(QtWidgets.QAbstractSpinBox):
            if b.objectName() == name and b.isVisible():
                box = b
    if box is None:
        return False
    line = box.findChild(QtWidgets.QLineEdit)
    line.selectAll()
    QtTest.QTest.keyClicks(line, text)
    QtTest.QTest.keyClick(line, QtCore.Qt.Key_Return)
    pump(30)
    # the panel's recompute waits a moment after the last change
    wait = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Part").GetInt(
        "EditRecomputeWait", 300
    )
    end = time.time() + wait / 1000.0 + 2.0
    while time.time() < end:
        pump(5)
    return True


def rect(body, name, x0, y0, x1, y1, z):
    sketch = body.newObject("Sketcher::SketchObject", name)
    sketch.MapMode = "Deactivated"
    sketch.Placement = FreeCAD.Placement(V(0, 0, z), FreeCAD.Rotation())
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        sketch.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    return sketch


def face_at(shape, p, n):
    for i, f in enumerate(shape.Faces):
        if (
            f.Surface.TypeId == "Part::GeomPlane"
            and f.distToShape(Part.Vertex(V(*p)))[0] < 1e-7
            and f.normalAt(0, 0).isEqual(V(*n), 1e-7)
        ):
            return "Face%d" % (i + 1)
    return None


def edge_on(shape, a, b):
    best, length = None, 0
    pa, pb = V(*a), V(*b)
    for i, e in enumerate(shape.Edges):
        if len(e.Vertexes) != 2:
            continue
        on = all((v.Point - pa).cross(pb - pa).Length < 1e-7 for v in e.Vertexes)
        if on and e.Length > length:
            best, length = "Edge%d" % (i + 1), e.Length
    return best


def stock(doc, name):
    """A body: the box, and the pocket taking its corner"""
    body = doc.addObject("PartDesign::Body", name)
    box = body.newObject("PartDesign::AdditiveBox", name + "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    doc.recompute()
    pocket = body.newObject("PartDesign::Pocket", name + "Pocket")
    pocket.Profile = rect(body, name + "Corner", -5, -5, 5, 5, 10)
    pocket.Length = 3
    doc.recompute()
    return body, pocket


def missing(feature, prop):
    value = getattr(feature, prop)
    if value and isinstance(value[0], tuple):
        return [s for _, subs in value for s in subs if s.startswith("?")]
    return [s for s in value[1] if s.startswith("?")]


def status(feature):
    return feature.getStatusString() if "Invalid" in feature.State else ""


def guessed(feature, was, now):
    """In error, by the guess: what it opens with, names, and ends with"""
    text = status(feature)
    return (
        text.startswith(GUESSED)
        and was in text
        and now in text
        and "OK accepts" in text
        and "Cancel puts" in text
    )


def open_panel(gdoc, feature):
    FreeCADGui.Selection.clearSelection()
    gdoc.setEdit(feature.Name)
    pump(150)


def fillet_on_edge(doc, name):
    body, pocket = stock(doc, name)
    edge = edge_on(pocket.Shape, (5, 0, 10), (40, 0, 10))
    fillet = body.newObject("PartDesign::Fillet", name + "Fillet")
    fillet.Base = (pocket, [edge])
    fillet.Radius = 1
    doc.recompute()
    made = "Invalid" not in fillet.State
    pocket.Suppress = True
    doc.recompute()
    pump(20)
    whole = edge_on(pocket.Shape, (0, 0, 10), (40, 0, 10))
    return body, pocket, fillet, edge, whole, made


def wait_workers(pool, limit=60):
    end = time.time() + limit
    while pool.recomputing() and time.time() < end:
        pump(5)
    pump(30)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0
        )
        WORKERS.RemBool("RecomputeCommand")
        mw().showNormal()
        mw().setGeometry(QtGui.QGuiApplication.primaryScreen().availableGeometry())
        pump(30)
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        gdoc = FreeCADGui.getDocument(DOC)

        # -- a fillet on the top front edge: OK ---------------------------
        body, pocket, fillet, edge, whole, made = fillet_on_edge(doc, "A")
        if not check(
            "a recompute takes no guess: the fillet's edge, trimmed by the suppressed pocket, "
            "stays missing and the fillet is in error",
            made and missing(fillet, "Base") == ["?" + edge] and "Invalid" in fillet.State,
            (made, fillet.State, fillet.Base),
        ):
            raise RuntimeError("no model")
        check(
            "the recompute's error names the missing edge",
            edge in status(fillet),
            status(fillet),
        )
        open_panel(gdoc, fillet)
        check(
            "the fillet's panel guesses the whole edge",
            fillet.Base[1] == [whole],
            (fillet.Base, whole),
        )
        check(
            "while the panel is open the fillet is in error: guessed, the old edge and the new "
            "named, what OK and Cancel do, said as one guess",
            guessed(fillet, edge, whole) and status(fillet).endswith(ONE),
            (fillet.State, status(fillet)),
        )
        check(
            "the panel's line says what was found",
            edge in said() and whole in said(),
            said(),
        )
        check(
            "the panel's error header says the reference was guessed, not that the recompute "
            "failed",
            "Reference guessed" in message() and "Recompute failed" not in message(),
            message(),
        )
        typed = type_into("filletRadius", "1.5")
        check(
            "a change in the panel recomputes, and the error stays",
            typed and abs(fillet.Radius.Value - 1.5) < 1e-9 and guessed(fillet, edge, whole),
            (typed, fillet.Radius, fillet.State, status(fillet)),
        )

        # the workers: what the panel's feature holds touched, then the
        # document's recompute command
        pool = FreeCAD.workerPool(doc)
        fillet.touch()
        FreeCAD.setActiveDocument(doc.Name)
        FreeCADGui.setActiveDocument(doc.Name)
        FreeCADGui.runCommand("Std_Refresh")
        handed = pool.recomputing()
        info = pool.recomputeInfo()
        wait_workers(pool)
        note("INFO workers: handed %s, %s" % (handed, info.get("Reason")))
        check(
            "a recompute by the workers while the panel is open: the error stays",
            handed and guessed(fillet, edge, whole),
            (handed, info.get("Reason"), fillet.State, status(fillet)),
        )

        copy = os.path.join(OUT, "guess-copy.FCStd")
        doc.saveCopy(copy)
        press(QtWidgets.QDialogButtonBox.Ok)
        pump(60)
        check(
            "OK: the fillet is made, the guessed edge kept, no error",
            fillet.Base[1] == [whole] and "Invalid" not in fillet.State,
            (fillet.Base, fillet.State, status(fillet)),
        )

        reopened = FreeCAD.openDocument(copy)
        pump(60)
        again = reopened.getObject(fillet.Name)
        check(
            "saved while the panel was open, the copy reopened says it was guessed: the guess "
            "is not recorded as accepted",
            again is not None and again.Base[1] == [whole] and guessed(again, edge, whole),
            again and (again.Base, again.State, status(again)),
        )
        if again is not None:
            open_panel(FreeCADGui.getDocument(reopened.Name), again)
            press(QtWidgets.QDialogButtonBox.Ok)
            pump(60)
            check(
                "OK on the reopened fillet clears it",
                "Invalid" not in again.State,
                (again.State, status(again)),
            )
        FreeCAD.closeDocument(reopened.Name)
        pump(30)
        FreeCAD.setActiveDocument(doc.Name)
        FreeCADGui.setActiveDocument(doc.Name)

        # -- a second fillet: Cancel ---------------------------------------
        body, pocket, fillet, edge, whole, made = fillet_on_edge(doc, "B")
        if check(
            "a second fillet, its edge missing",
            made and missing(fillet, "Base") == ["?" + edge],
            (made, fillet.State, fillet.Base),
        ):
            before = status(fillet)
            open_panel(gdoc, fillet)
            opened = guessed(fillet, edge, whole)
            press(QtWidgets.QDialogButtonBox.Cancel)
            pump(60)
            check(
                "Cancel: the edge missing again, in error, the error naming the edge and not "
                "the guess",
                opened
                and missing(fillet, "Base") == ["?" + edge]
                and "Invalid" in fillet.State
                and edge in status(fillet)
                and GUESSED not in status(fillet),
                (opened, fillet.Base, fillet.State, status(fillet)),
            )
            check(
                "Cancel: the error is the very text it had before the edit opened",
                before != "" and status(fillet) == before,
                (before, status(fillet)),
            )

        # -- a fillet on two edges, both guessed: said as two ----------------
        body, pocket = stock(doc, "E")
        front = edge_on(pocket.Shape, (5, 0, 10), (40, 0, 10))
        left = edge_on(pocket.Shape, (0, 5, 10), (0, 20, 10))
        fillet = body.newObject("PartDesign::Fillet", "EFillet")
        fillet.Base = (pocket, [front, left])
        fillet.Radius = 1
        doc.recompute()
        made = "Invalid" not in fillet.State
        pocket.Suppress = True
        doc.recompute()
        pump(20)
        wholes = (
            edge_on(pocket.Shape, (0, 0, 10), (40, 0, 10)),
            edge_on(pocket.Shape, (0, 0, 10), (0, 20, 10)),
        )
        if check(
            "a fillet on two edges the suppressed pocket trimmed has lost both",
            made and sorted(missing(fillet, "Base")) == sorted(["?" + front, "?" + left]),
            (made, fillet.State, fillet.Base),
        ):
            open_panel(gdoc, fillet)
            text = status(fillet)
            check(
                "both guessed: the error names both and is said as two, the header says "
                "References guessed",
                sorted(fillet.Base[1]) == sorted(wholes)
                and text.startswith(GUESSED)
                and all(e in text for e in (front, left) + wholes)
                and text.endswith(TWO)
                and "References guessed" in message(),
                (fillet.Base, wholes, text, message()),
            )
            press(QtWidgets.QDialogButtonBox.Cancel)
            pump(60)

        # -- a pad up to the top face ----------------------------------------
        body, pocket = stock(doc, "C")
        top = face_at(pocket.Shape, (20, 10, 10), (0, 0, 1))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = rect(body, "Above", 20, 8, 30, 14, 20)
        pad.Type = "UpToFace"
        pad.UpToFace = (pocket, [top])
        pad.Reversed = True
        doc.recompute()
        made = "Invalid" not in pad.State
        pocket.Suppress = True
        doc.recompute()
        pump(20)
        whole = face_at(pocket.Shape, (20, 10, 10), (0, 0, 1))
        if check(
            "a pad up to the face the suppressed pocket trimmed has lost the face",
            made and missing(pad, "UpToFace") == ["?" + top],
            (made, pad.State, pad.UpToFace),
        ):
            check(
                "the pad's recompute error names the missing face",
                top in status(pad),
                status(pad),
            )
            open_panel(gdoc, pad)
            check(
                "the pad's panel guesses the face; while it is open the pad is in error, "
                "guessed",
                pad.UpToFace[1] == [whole] and guessed(pad, top, whole),
                (pad.UpToFace, pad.State, status(pad)),
            )
            check(
                "the pad's panel says the guess where the face is listed, and not a second "
                "time in the line for an error",
                whole in said() and not error_line(),
                (said(), error_line()),
            )
            press(QtWidgets.QDialogButtonBox.Ok)
            pump(60)
            check(
                "OK: the pad is made, no error",
                pad.UpToFace[1] == [whole] and "Invalid" not in pad.State,
                (pad.UpToFace, pad.State, status(pad)),
            )

        # -- a mirror of the pocket's solid, by its top face -----------------
        body, pocket = stock(doc, "D")
        top = face_at(pocket.Shape, (20, 10, 10), (0, 0, 1))
        plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
        mirror = body.newObject("PartDesign::Mirrored", "Mirror")
        mirror.SubTransform = False
        mirror.OriginalSubs = [(pocket, [top])]
        mirror.MirrorPlane = (plane, [""])
        doc.recompute()
        made = "Invalid" not in mirror.State
        pocket.Suppress = True
        doc.recompute()
        pump(20)
        whole = face_at(pocket.Shape, (20, 10, 10), (0, 0, 1))
        note("INFO mirror: made %s, %s, %s" % (made, mirror.OriginalSubs, status(mirror)))
        if check(
            "a mirror by a face the suppressed pocket trimmed has lost the face",
            made and missing(mirror, "OriginalSubs") == ["?" + top],
            (made, mirror.State, mirror.OriginalSubs),
        ):
            check(
                "the mirror's recompute error names the missing face",
                top in status(mirror),
                status(mirror),
            )
            open_panel(gdoc, mirror)
            subs = [s for _, ss in mirror.OriginalSubs for s in ss]
            check(
                "the mirror's panel guesses the face; while it is open the mirror is in error, "
                "guessed",
                subs == [whole] and guessed(mirror, top, whole),
                (mirror.OriginalSubs, mirror.State, status(mirror)),
            )
            press(QtWidgets.QDialogButtonBox.Ok)
            pump(60)
            subs = [s for _, ss in mirror.OriginalSubs for s in ss]
            check(
                "OK: the mirror is made, no error",
                subs == [whole] and "Invalid" not in mirror.State,
                (mirror.OriginalSubs, mirror.State, status(mirror)),
            )
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
            pump()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
