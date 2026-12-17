# SPDX-License-Identifier: LGPL-2.1-or-later
"""Insert Active View with No Background gives a clear background.

Register 590 (opwin): the Active View task's "No Background", checked at
first, gave a black background: the saved picture's corners were opaque
black and so was the view drawn on the page, where the page under it should
show through. "Solid Background" fills it with the colour chosen.

Claims, through the task panel and its OK button, with a box in the 3D view:
  - No Background is checked when the panel opens;
  - with it, the saved picture has an alpha channel, its corners are clear
    (alpha 0) and the box in its middle is opaque;
  - the view drawn on the page draws nothing at its corners, so the page
    shows through, not black;
  - with Solid Background and a colour chosen, the saved picture's corners
    are that colour, opaque, and so are the drawn view's; the box's faces
    are the colours they were in the clear picture;
  - the 3D view's saveImage with a Transparent background (the screen shot
    command's choice; the same capture): the corners clear, the box opaque;
  - no message box at any point.

Run through scripts/gui-test.sh, or by hand as `FreeCAD <this script>` with
GT_OUT set.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
UT = QtWidgets.QGraphicsItem.UserType
IMAGE_VIEW = UT + 200  # QGIViewImage
SOLID = QtGui.QColor(200, 40, 160)
FILL = QtGui.QColor(0, 255, 0)
counts = {"pass": 0, "fail": 0}
STATE = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def close_boxes():
    """a message box shown is noted and closed, so the run goes on"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            STATE.setdefault("boxes", []).append(w.text())
            w.reject()


def boxes():
    close_boxes()
    found = STATE.get("boxes", [])
    STATE["boxes"] = []
    return found


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.scene() is not None and v.isVisible() and "QGVPage" in v.metaObject().className():
            return v
    return None


def panel_widget(cls, name):
    for w in mw().findChildren(cls, name):
        if w.isVisible():
            return w
    return None


def press_ok():
    for bb in mw().findChildren(QtWidgets.QDialogButtonBox):
        ok = bb.button(QtWidgets.QDialogButtonBox.Ok)
        if bb.isVisible() and ok is not None and ok.isEnabled():
            ok.click()
            return True
    return False


def rgba(c):
    return "(%d,%d,%d,%d)" % (c.red(), c.green(), c.blue(), c.alpha())


def corners(img, inset=3):
    w, h = img.width(), img.height()
    return [img.pixelColor(x, y) for x, y in ((inset, inset), (w - 1 - inset, inset),
                                              (inset, h - 1 - inset),
                                              (w - 1 - inset, h - 1 - inset))]


def descendants(item):
    found = []
    for c in item.childItems():
        found.append(c)
        found.extend(descendants(c))
    return found


def drawn_corners(view):
    """the page as it draws the corners of the image view's picture"""
    gv = page_view()
    item = None
    for it in gv.scene().items():
        if it.type() == IMAGE_VIEW and abs(it.scenePos().x() - view.X.Value * 10.0) < 1.0:
            item = it
    if item is None:
        return None, "no image view item"
    # the picture (QGCustomImage) sits in the view's clip area (QGCustomClip):
    # what the page draws of it is where the two overlap
    # (the view's lock icon is a QGCustomImage too, outside the clip area)
    clip = [c for c in descendants(item) if c.type() == UT + 132]
    pic = [c for c in descendants(clip[0]) if c.type() == UT + 201] if clip else []
    if not pic:
        return None, "no picture item in the image view's clip area"
    r = pic[0].sceneBoundingRect()
    if clip[0].flags() & QtWidgets.QGraphicsItem.ItemClipsChildrenToShape:
        r = r.intersected(clip[0].sceneBoundingRect())
    # the scene drawn over that rect into a picture filled green first: what
    # the page's items draw there. The paper is the page view's background,
    # not an item, so where the picture is clear the green stays. (A grab of
    # the viewport is the GL surface's, which a grab does not read here.)
    size = QtCore.QSize(240, max(1, int(240 * r.height() / max(r.width(), 1e-6))))
    shot = QtGui.QImage(size, QtGui.QImage.Format_ARGB32)
    shot.fill(FILL)
    painter = QtGui.QPainter(shot)
    gv.scene().render(painter, QtCore.QRectF(0, 0, size.width(), size.height()), r)
    painter.end()
    return corners(shot), "scene rect (%.1f, %.1f) %.1f x %.1f drawn at %dx%d" % (
        r.x(), r.y(), r.width(), r.height(), size.width(), size.height())


def make():
    doc = FreeCAD.newDocument("ActiveViewBg")
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 20, 20, 20
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                "A4_LandscapeTD.svg")
    page.Template = tpl
    doc.recompute()
    settle(1.0)
    v3d = FreeCADGui.ActiveDocument.ActiveView
    v3d.viewIsometric()
    v3d.fitAll()
    settle(1.0)
    page.ViewObject.doubleClicked()
    settle(2.0)
    page.ViewObject.ShowFrames = False
    return doc, page


def leg(tag, doc, page, solid, x):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(page)
    before = set(o.Name for o in doc.Objects)
    FreeCADGui.runCommand("TechDraw_ActiveView", 0)
    settle(1.5)
    nobg = panel_widget(QtWidgets.QCheckBox, "cbNoBG")
    solidbox = panel_widget(QtWidgets.QCheckBox, "cbbg")
    use3d = panel_widget(QtWidgets.QCheckBox, "cbUse3d")
    if nobg is None or solidbox is None:
        note("ABORT %s: the Active View panel was not found" % tag)
        return
    if tag == "no background":
        check("%s: No Background is checked when the panel opens" % tag,
              nobg.isChecked() and not solidbox.isChecked()
              and not (use3d is not None and use3d.isChecked()),
              "no bg %s, solid %s, 3d %s" % (nobg.isChecked(), solidbox.isChecked(),
                                             use3d.isChecked() if use3d else None))
    if solid:
        solidbox.setChecked(True)
        colour = panel_widget(QtWidgets.QPushButton, "ccBgColor")
        colour.setProperty("color", SOLID)
        settle(0.2)
        note("INFO %s: solid %s no bg %s colour %s" % (tag, solidbox.isChecked(),
                                                        nobg.isChecked(),
                                                        rgba(colour.property("color"))))
    if not press_ok():
        note("ABORT %s: no OK button" % tag)
        return
    settle(3.0)
    made = [o for o in doc.Objects if o.Name not in before and o.isDerivedFrom(
        "TechDraw::DrawViewImage")]
    if not made:
        note("ABORT %s: no image view made" % tag)
        return
    view = made[0]
    view.X, view.Y = x, 120
    doc.recompute()
    settle(2.0)
    path = view.ImageIncluded
    reader = QtGui.QImageReader(path, b"PNG")
    img = reader.read()
    note("INFO %s: ImageIncluded %r, exists %s, %s bytes, read error %r" % (
        tag, path, os.path.exists(path), os.path.getsize(path) if os.path.exists(path) else None,
        reader.errorString() if img.isNull() else ""))
    if not img.isNull():
        img.save(os.path.join(OUT, tag.replace(" ", "-") + ".png"))
    cs = corners(img)
    mid = img.pixelColor(img.width() // 2, img.height() // 2)
    note("INFO %s: saved %dx%d format %s alpha channel %s; corners %s; middle %s" % (
        tag, img.width(), img.height(), img.format(), img.hasAlphaChannel(),
        " ".join(rgba(c) for c in cs), rgba(mid)))
    drawn, how = drawn_corners(view)
    note("INFO %s: drawn %s corners %s" % (tag, how, " ".join(rgba(c) for c in drawn or [])))
    faces = [(img.width() // 2, img.height() * 3 // 10),
             (img.width() * 7 // 20, img.height() * 6 // 10),
             (img.width() * 13 // 20, img.height() * 6 // 10)]
    if not solid:
        STATE["clear faces"] = [img.pixelColor(x, y) for x, y in faces]
        check("%s: the saved picture's corners are clear, the box in its middle opaque" % tag,
              not img.isNull() and img.hasAlphaChannel() and all(c.alpha() == 0 for c in cs)
              and mid.alpha() == 255,
              "alpha channel %s, corners %s, middle %s" % (
                  img.hasAlphaChannel(), " ".join(rgba(c) for c in cs), rgba(mid)))
        check("%s: the view drawn on the page draws nothing at its corners: the page "
              "shows through, not black" % tag,
              drawn and all(c == FILL for c in drawn),
              "%s: %s" % (how, " ".join(rgba(c) for c in drawn or [])))
    else:
        def near(c):
            return (abs(c.red() - SOLID.red()) + abs(c.green() - SOLID.green())
                    + abs(c.blue() - SOLID.blue()) <= 6)
        check("%s: the saved picture's corners are the colour chosen, opaque" % tag,
              not img.isNull() and all(near(c) and c.alpha() == 255 for c in cs),
              " ".join(rgba(c) for c in cs))
        clear = STATE.get("clear faces")
        solid_faces = [img.pixelColor(x, y) for x, y in faces]
        check("%s: the box's three faces are the colours they are with no background" % tag,
              clear is not None and all(
                  c.alpha() == 255 and abs(c.red() - d.red()) <= 3
                  and abs(c.green() - d.green()) <= 3 and abs(c.blue() - d.blue()) <= 3
                  for c, d in zip(clear, solid_faces)),
              "no background %s, solid %s" % (
                  " ".join(rgba(c) for c in clear or []), " ".join(rgba(c) for c in solid_faces)))
        check("%s: the view drawn on the page is the colour chosen at its corners" % tag,
              drawn and all(near(c) for c in drawn),
              "%s: %s" % (how, " ".join(rgba(c) for c in drawn or [])))
    said = boxes()
    check("%s: no message box" % tag, not said, said)


def screenshot(doc):
    """the 3D view's saveImage with a transparent background, as the screen
    shot command's Transparent choice runs it: the same capture"""
    v3d = None
    for v in FreeCADGui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor"):
        v3d = v
    if v3d is None:
        note("ABORT screen shot: no 3D view")
        return
    path = os.path.join(OUT, "screenshot-transparent.png")
    v3d.saveImage(path, 400, 300, "Transparent")
    img = QtGui.QImage(path)
    cs = corners(img)
    mid = img.pixelColor(img.width() // 2, img.height() // 2)
    check("screen shot: saveImage with a Transparent background, the corners clear and "
          "the box opaque",
          not img.isNull() and img.hasAlphaChannel() and all(c.alpha() == 0 for c in cs)
          and mid.alpha() == 255,
          "%dx%d alpha channel %s, corners %s, middle %s" % (
              img.width(), img.height(), img.hasAlphaChannel(),
              " ".join(rgba(c) for c in cs), rgba(mid)))


def run():
    watchdog = QtCore.QTimer()
    watchdog.timeout.connect(close_boxes)
    watchdog.start(300)
    STATE["watchdog"] = watchdog
    try:
        doc, page = make()
        leg("no background", doc, page, False, 90)
        leg("solid background", doc, page, True, 210)
        screenshot(doc)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for b in boxes():
        note("INFO a message box was closed: %r" % b)
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
