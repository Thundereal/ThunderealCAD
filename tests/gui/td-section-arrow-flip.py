"""A click on a section line's arrow flips the section; the line's menu has it too
(register 658).

The user, verbatim: "user can already drag each end to rotate the section direction,
right? so the only thing missing is section direction, how about clicking the arrow to
flip. in general any extra operation can be available through context menu if no better
place to put it"; and "separate the preselection highlight for the arrow and the line.
when arrow is highlighted, show hint in status bar for the flip".

A box; a base view of it with a simple section (normal +Y), and a second base view with
a complex section (Offset, an open profile), each section on the page. The page zoomed
so an arrow is some pixels across. What is judged: the section's SectionNormal and its
undo names, the page as drawn (grabs of the page view, never the screen), the status
bar's hint, and the section panel's compass. Claims:
  1. the pointer on an arrow lights that arrow alone -- not the other arrow, not the
     line -- and the status bar says "flip the section direction"; on the line, the line
     is lit and the arrows are not, and no flip hint; away, the hint is gone;
  2. a click on an arrow flips the section: SectionNormal reversed, one undo step "Flip
     section direction"; Undo puts it back;
  2b. a double-click on an arrow flips it once and opens no edit panel (608, ruled
     under 658: the arrows are the flip's, the line's double-click and menu edit);
  3. a drag that starts on an arrow flips nothing and leaves no step;
  4. the line's context menu has "Flip section direction", and it flips;
  5. with the section's panel open, a click on an arrow turns its compass by 180
     degrees;
  6. the complex section's arrow flips it too, one step, and Undo puts it back;
  7. a section along one of the base view's directions (Left, as the panel makes it)
     flips to the opposite one (Right), as the panel makes that, and its view turns as
     the panel turns it (90 to -90 degrees);
  8. a view turned by hand keeps its turn when flipped.
"""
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
DOC = "SectionArrowFlip"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
SECTION_LINE = QtWidgets.QGraphicsItem.UserType + 172
ARROW = QtWidgets.QGraphicsItem.UserType + 109
EDGE = QtWidgets.QGraphicsItem.UserType + 103
FLIP = "Flip section direction"
BASE1 = (90.0, 140.0)
BASE2 = (200.0, 140.0)
state = {"done": False}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def mw():
    return FreeCADGui.getMainWindow()


def doc():
    return FreeCAD.getDocument(DOC)


def busy():
    return any(hasattr(o, "waitingForResult") and o.waitingForResult() for o in doc().Objects)


def settle(seconds=1.0):
    end = time.time() + 30
    pump(0.3)
    while time.time() < end and busy():
        pump(0.1)
    pump(seconds)


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage":
            return v
    return None


def line_near(base):
    """the section line drawn in the base view at page mm `base`: by its
    place, read afresh each time (the line is drawn anew on each recompute)"""
    v = page_view()
    target = QtCore.QPointF(base[0] * 10.0, -base[1] * 10.0)
    best = None
    for it in v.scene().items():
        if it.type() != SECTION_LINE:
            continue
        c = it.sceneBoundingRect().center()
        d = (c - target).manhattanLength()
        if best is None or d < best[0]:
            best = (d, it)
    return best[1] if best else None


def parts(base):
    """the viewport points of the line's two arrows and of its middle"""
    v = page_view()
    line = line_near(base)
    if line is None:
        return None
    kids = line.childItems()
    arrows = [c.sceneBoundingRect().center() for c in kids if c.type() == ARROW]
    arrows.sort(key=lambda p: (p.x(), p.y()))
    # the line itself: the longest of its edges (the other is the short
    # extension marks)
    edges = [c.sceneBoundingRect() for c in kids if c.type() == EDGE]
    if len(arrows) != 2 or not edges:
        return None
    r = max(edges, key=lambda r: max(r.width(), r.height()))
    mid = r.center()
    return {"arrow1": v.mapFromScene(arrows[0]), "arrow2": v.mapFromScene(arrows[1]),
            "middle": v.mapFromScene(mid)}


def look_at(base):
    """the base view at page mm `base` across the page view: 80 mm to its
    width"""
    v = page_view()
    s = v.viewport().width() / 800.0
    v.resetTransform()
    v.scale(s, s)
    v.centerOn(QtCore.QPointF(base[0] * 10.0, -base[1] * 10.0))
    pump(1.0)


def mouse(kind, pos, button=QtCore.Qt.NoButton, buttons=QtCore.Qt.NoButton):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def hover(pos):
    mouse(QtCore.QEvent.MouseMove, pos)
    pump(0.3)


def click(pos):
    mouse(QtCore.QEvent.MouseMove, pos)
    mouse(QtCore.QEvent.MouseButtonPress, pos, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    mouse(QtCore.QEvent.MouseButtonRelease, pos, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)


def drag(pos, dx, dy):
    mouse(QtCore.QEvent.MouseMove, pos)
    mouse(QtCore.QEvent.MouseButtonPress, pos, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    for k in range(1, 6):
        p = QtCore.QPoint(pos.x() + dx * k // 5, pos.y() + dy * k // 5)
        mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.LeftButton)
        pump(0.05)
    end = QtCore.QPoint(pos.x() + dx, pos.y() + dy)
    mouse(QtCore.QEvent.MouseButtonRelease, end, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)


def hint_text():
    for label in mw().findChildren(QtWidgets.QLabel):
        if label.metaObject().className() == "Gui::InputHintWidget":
            return label.text() if label.isVisible() else ""
    return ""


def colour_at(img, pos, radius=1):
    """the colour farthest from white around `pos`: the arrow's fill, the
    line's ink"""
    best = None
    for dx in range(-radius, radius + 1):
        for dy in range(-radius, radius + 1):
            x, y = pos.x() + dx, pos.y() + dy
            if 0 <= x < img.width() and 0 <= y < img.height():
                c = QtGui.QColor(img.pixel(x, y))
                key = c.red() + c.green() + c.blue()
                if best is None or key < best[0]:
                    best = (key, c.name())
    return best[1] if best else None


def line_inks(img, mid, span=40):
    """the colours along the line about its middle, white left out"""
    inks = set()
    for dx in range(-span, span + 1):
        for dy in (-1, 0, 1):
            c = QtGui.QColor(img.pixel(mid.x() + dx, mid.y() + dy))
            if c.lightness() < 230:
                inks.add(c.name())
    return inks


def grab():
    return per_point(page_view().viewport().grab().toImage())


def normal(name):
    return doc().getObject(name).SectionNormal


def flips():
    return [n for n in doc().UndoNames if n == FLIP]


def make():
    GEN.SetBool("PageRendererVg", False)
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
        "TransactionLogCoalesceSeconds", 0)
    d = FreeCAD.newDocument(DOC)
    box = d.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 20, 20, 20
    page = d.addObject("TechDraw::DrawPage", "Page")
    tmpl = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                 "A4_Landscape_blank.svg")
    page.Template = tmpl
    views = []
    for name, (x, y) in (("View1", BASE1), ("View2", BASE2)):
        v = d.addObject("TechDraw::DrawViewPart", name)
        page.addView(v)
        v.Source = [box]
        v.Direction = FreeCAD.Vector(0, 0, 1)
        v.XDirection = FreeCAD.Vector(1, 0, 0)
        v.ScaleType = "Custom"
        v.Scale = 2.0
        v.X, v.Y = x, y
        views.append(v)
    d.recompute()
    sec = d.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(sec)
    sec.Source = [box]
    sec.BaseView = views[0]
    sec.ScaleType = "Custom"
    sec.Scale = 2.0
    sec.SectionDirection = "Aligned"
    sec.Direction = FreeCAD.Vector(0, 1, 0)
    sec.SectionNormal = FreeCAD.Vector(0, 1, 0)
    sec.XDirection = FreeCAD.Vector(1, 0, 0)
    sec.SectionOrigin = FreeCAD.Vector(10, 10, 10)
    sec.X, sec.Y = BASE1[0], 50
    profile = d.addObject("Part::Feature", "Profile")
    profile.Shape = Part.makePolygon([FreeCAD.Vector(-5, 6, 10), FreeCAD.Vector(8, 6, 10),
                                      FreeCAD.Vector(12, 14, 10), FreeCAD.Vector(25, 14, 10)])
    cpx = d.addObject("TechDraw::DrawComplexSection", "Complex")
    page.addView(cpx)
    cpx.Source = [box]
    cpx.BaseView = views[1]
    cpx.CuttingToolWireObject = profile
    cpx.ScaleType = "Custom"
    cpx.Scale = 2.0
    cpx.Direction = FreeCAD.Vector(0, 1, 0)
    cpx.SectionNormal = FreeCAD.Vector(0, 1, 0)
    cpx.SectionOrigin = FreeCAD.Vector(10, 10, 10)
    cpx.ProjectionStrategy = "Offset"
    cpx.X, cpx.Y = BASE2[0], 50
    d.recompute()
    d.UndoMode = 1
    FreeCADGui.getDocument(DOC).getObject("Page").show()


def run():
    try:
        import TechDrawGui  # noqa: F401
        make()
        settle(2.0)
        v = page_view()
        if not check("the page is shown", v is not None):
            return
        mw().resize(1400, 900)
        pump(0.5)
        look_at(BASE1)
        doc().clearUndos()
        p = parts(BASE1)
        if not check("the simple section's line has its two arrows", p is not None):
            return
        away = QtCore.QPoint(10, 10)
        hover(away)
        img0 = grab()
        img0.save(os.path.join(OUT, "0-normal.png"))
        a1, a2 = colour_at(img0, p["arrow1"]), colour_at(img0, p["arrow2"])
        inks0 = line_inks(img0, p["middle"])
        note("INFO normal: arrow1 %s arrow2 %s; line inks %s" % (a1, a2, sorted(inks0)))

        # 1. hover
        hover(p["arrow1"])
        img = grab()
        img.save(os.path.join(OUT, "1-arrow-hovered.png"))
        h = hint_text()
        lit1, other, inks = colour_at(img, p["arrow1"]), colour_at(img, p["arrow2"]), \
            line_inks(img, p["middle"])
        note("INFO arrow1 hovered: arrow1 %s arrow2 %s; line inks %s; hint %r"
             % (lit1, other, sorted(inks), h))
        check("1. an arrow under the pointer is lit", lit1 != a1, (a1, lit1))
        check("1. ... alone: the other arrow and the line as they were",
              other == a2 and inks == inks0, (other, a2, sorted(inks), sorted(inks0)))
        check("1. the status bar says the flip", "flip the section direction" in h, h)
        hover(p["middle"])
        img = grab()
        img.save(os.path.join(OUT, "1-line-hovered.png"))
        h = hint_text()
        inks = line_inks(img, p["middle"])
        b1, b2 = colour_at(img, p["arrow1"]), colour_at(img, p["arrow2"])
        note("INFO line hovered: arrows %s %s; line inks %s; hint %r" % (b1, b2, sorted(inks), h))
        check("1. the line under the pointer is lit, its arrows are not",
              inks != inks0 and b1 == a1 and b2 == a2, (sorted(inks), b1, b2))
        check("1. ... and no flip hint", "flip the section" not in h, h)
        hover(p["arrow2"])
        hover(away)
        check("1. away: the hint gone", "flip the section" not in hint_text(), hint_text())

        # 2. a click flips
        before = normal("Section")
        click(p["arrow1"])
        settle()
        after = normal("Section")
        note("INFO the click: normal %s -> %s; undo %s" % (tuple(before), tuple(after),
                                                          doc().UndoNames[:3]))
        check("2. a click on an arrow flips the section", (after + before).Length < 1e-6,
              (tuple(before), tuple(after)))
        check("2. one step, '%s'" % FLIP, doc().UndoNames[:1] == [FLIP] and len(flips()) == 1,
              doc().UndoNames[:3])
        grab().save(os.path.join(OUT, "2-flipped.png"))
        doc().undo()
        settle()
        check("2. Undo puts it back", (normal("Section") - before).Length < 1e-6,
              tuple(normal("Section")))

        # 2b. a double-click on an arrow flips it once and opens nothing (608
        # ruled under 658): the second press neither flips again nor edits
        p = parts(BASE1)
        steps = len(doc().UndoNames)
        pos = p["arrow1"]
        mouse(QtCore.QEvent.MouseMove, pos)
        mouse(QtCore.QEvent.MouseButtonPress, pos, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
        mouse(QtCore.QEvent.MouseButtonRelease, pos, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
        mouse(QtCore.QEvent.MouseButtonDblClick, pos, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
        mouse(QtCore.QEvent.MouseButtonRelease, pos, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
        settle()
        check("2b. a double-click on an arrow flips the section once",
              (normal("Section") + before).Length < 1e-6, tuple(normal("Section")))
        check("2b. ... one step", len(doc().UndoNames) == steps + 1
              and doc().UndoNames[:1] == [FLIP], doc().UndoNames[:3])
        dlg = FreeCADGui.Control.activeDialog()
        check("2b. ... and opens no edit panel", not dlg, dlg)
        if dlg:
            FreeCADGui.Control.closeDialog()
            settle()
        doc().undo()
        settle()
        check("2b. Undo puts it back", (normal("Section") - before).Length < 1e-6,
              tuple(normal("Section")))

        # 3. a drag on an arrow
        p = parts(BASE1)
        steps = len(doc().UndoNames)
        drag(p["arrow2"], 40, 25)
        settle()
        check("3. a drag that starts on an arrow flips nothing",
              (normal("Section") - before).Length < 1e-6, tuple(normal("Section")))
        check("3. ... and leaves no step", len(doc().UndoNames) == steps,
              doc().UndoNames[:3])

        # 4. the context menu
        p = parts(BASE1)
        seen = {}

        def pick():
            menu = QtWidgets.QApplication.activePopupWidget()
            if menu is None:
                seen["texts"] = None
                return
            acts = [a for a in menu.actions() if not a.isSeparator()]
            seen["texts"] = [a.text() for a in acts]
            for a in acts:
                if a.text() == FLIP:
                    a.trigger()
                    break
            menu.close()

        QtCore.QTimer.singleShot(500, pick)
        vp = v.viewport()
        ev = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Reason.Mouse, p["middle"],
                                     vp.mapToGlobal(p["middle"]))
        QtWidgets.QApplication.sendEvent(vp, ev)
        settle()
        note("INFO the line's menu: %s" % seen.get("texts"))
        check("4. the line's menu has '%s'" % FLIP, FLIP in (seen.get("texts") or []),
              seen.get("texts"))
        check("4. ... and it flips", (normal("Section") + before).Length < 1e-6,
              tuple(normal("Section")))
        doc().undo()
        settle()

        # 5. the panel's compass
        FreeCADGui.getDocument(DOC).setEdit("Section")
        pump(1.5)
        compass = [w for w in mw().findChildren(QtWidgets.QWidget, "Compass")]
        spins = compass[0].findChildren(QtWidgets.QDoubleSpinBox) if compass else []
        if check("5. the section's panel shows its compass", bool(spins)):
            angle0 = spins[0].value()
            p = parts(BASE1)
            click(p["arrow1"])
            settle()
            angle1 = spins[0].value()
            turned = abs(((angle1 - angle0) % 360.0) - 180.0)
            note("INFO the compass: %.1f -> %.1f" % (angle0, angle1))
            check("5. a click on an arrow turns it by 180 degrees", turned < 0.5,
                  (angle0, angle1))
        FreeCADGui.Control.closeDialog()
        settle()

        # 6. the complex section
        look_at(BASE2)
        p = parts(BASE2)
        if check("6. the complex section's line has its two arrows", p is not None):
            cbefore = normal("Complex")
            steps = len(flips())
            click(p["arrow1"])
            settle()
            cafter = normal("Complex")
            note("INFO the complex section: %s -> %s" % (tuple(cbefore), tuple(cafter)))
            check("6. a click on its arrow flips it", (cafter + cbefore).Length < 1e-6,
                  (tuple(cbefore), tuple(cafter)))
            check("6. one step", len(flips()) == steps + 1, doc().UndoNames[:3])
            grab().save(os.path.join(OUT, "6-complex-flipped.png"))
            doc().undo()
            settle()
            check("6. Undo puts it back", (normal("Complex") - cbefore).Length < 1e-6,
                  tuple(normal("Complex")))
        # 7. a section along one of the base view's directions, as the panel
        # makes it: Left -- its normal the base view's X, its X direction the
        # base view's back, the view turned 90 degrees
        sec = doc().getObject("Section")
        sec.SectionDirection = "Left"
        sec.SectionNormal = FreeCAD.Vector(1, 0, 0)
        sec.XDirection = FreeCAD.Vector(0, 0, -1)
        sec.Rotation = 90.0
        doc().recompute()
        settle()
        sec.flipDirection()
        doc().recompute()
        settle()
        note("INFO Left flipped: %s, normal %s, X %s, Rotation %.1f"
             % (sec.SectionDirection, tuple(sec.SectionNormal), tuple(sec.XDirection),
                sec.Rotation.Value))
        check("7. a Left section flips to Right, as the panel makes it",
              sec.SectionDirection == "Right"
              and (sec.SectionNormal - FreeCAD.Vector(-1, 0, 0)).Length < 1e-6
              and (sec.XDirection - FreeCAD.Vector(0, 0, 1)).Length < 1e-6,
              (sec.SectionDirection, tuple(sec.SectionNormal), tuple(sec.XDirection)))
        check("7. ... its view turned with it, as the panel turns it",
              abs(sec.Rotation.Value + 90.0) < 1e-6, sec.Rotation.Value)
        # 8. a view turned by hand keeps its turn
        sec.Rotation = 33.0
        doc().recompute()
        sec.flipDirection()
        doc().recompute()
        settle()
        check("8. a Rotation set by hand is kept", abs(sec.Rotation.Value - 33.0) < 1e-6,
              sec.Rotation.Value)
        check("8. ... and the section flips back to Left", sec.SectionDirection == "Left",
              sec.SectionDirection)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
