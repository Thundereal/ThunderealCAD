# SPDX-License-Identifier: LGPL-2.1-or-later
"""A page's template text is drawn at the size the template asks for, and zooming in on it
never overflows FreeType (register 578).

Qt's SVG text rounds a fractional font size down to whole units and draws the glyph through
the rest of the scale: the stock templates' 2.5 to 3.95 mm text was drawn at 3 mm or less
(about 76% of its size, on screen and in print and PDF), and from about 5x the fit zoom
FreeType could not rasterize glyphs that small at such a scale ("render glyph failed
err=62", Linux; a crash in some Qt versions). The template's SVG is drawn with its text at
ten times its size inside a one-tenth scale: the same text, at its size, and no overflow.
The template file and the document are not changed.

A default page (A4_LandscapeTD). Claims:
  - the title block's "Sheet" is drawn as high as the same word drawn by Qt at the designed
    size (3.9511 mm), within 5%;
  - zoomed to a view scale of 100 on the title block, no "render glyph failed";
  - a click on the "Sheet" editable field opens its dialog, at fit and at a deep zoom;
  - the page's PDF writes the property notice (2.5 mm) at its size, within 5%.
The page is drawn by Qt (PageRendererVg off, restored after) as its siblings pin it: the
measure is a grab of the view's viewport, which does not hold the renderer's page layer
(register 730: with the renderer on, 4 of 5 runs read 0 px against 122).
"""
import os
import re
import time
import traceback
import zlib

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
# the "Sheet" field's baseline: template (248.32477, 191.45177) mm on an A4 landscape sheet
SHEET = QtCore.QPointF(248.32477 * 10, 191.45177 * 10 - 2100)
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
counts = {"pass": 0, "fail": 0}
glyphs = {"failed": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtWidgets.QApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def on_message(mode, context, message):
    if "render glyph failed" in message:
        glyphs["failed"] += 1


def dark_height(img, x0, y0, x1, y1):
    """from the first to the last row holding a dark pixel inside the box"""
    rows = []
    for y in range(max(0, y0), min(img.height(), y1)):
        for x in range(max(0, x0), min(img.width(), x1)):
            c = QtGui.QColor(img.pixel(x, y))
            if c.red() + c.green() + c.blue() < 300:
                rows.append(y)
                break
    return (max(rows) - min(rows) + 1) if rows else 0


def sheet_size(gv, scale=4.0):
    """the drawn height of "Sheet", and the height of the same word drawn by Qt at the
    designed size, both at `scale`"""
    gv.resetTransform()
    gv.scale(scale, scale)
    gv.centerOn(SHEET + QtCore.QPointF(60, -15))
    gv.viewport().repaint()
    settle(0.5)
    img = gv.viewport().grab().toImage()
    img.save(os.path.join(OUT, "sheet.png"))
    ratio = img.devicePixelRatio()
    a = gv.mapFromScene(SHEET + QtCore.QPointF(-5, -60))
    b = gv.mapFromScene(SHEET + QtCore.QPointF(130, 3))
    drawn = dark_height(img, int(a.x() * ratio), int(a.y() * ratio),
                        int(b.x() * ratio), int(b.y() * ratio))
    px = 3.9511 * 10 * scale * ratio
    ref = QtGui.QImage(int(px * 6), int(px * 2), QtGui.QImage.Format_RGB32)
    ref.fill(QtCore.Qt.white)
    painter = QtGui.QPainter(ref)
    font = QtGui.QFont("Arial")
    font.setPixelSize(int(round(px)))
    painter.setFont(font)
    painter.setPen(QtCore.Qt.black)
    painter.drawText(QtCore.QPointF(px * 0.2, px * 1.5), "Sheet")
    painter.end()
    return drawn, dark_height(ref, 0, 0, ref.width(), ref.height())


def field_opens(gv):
    """a click on the "Sheet" field: does its dialog open (then closed)"""
    seen = {}

    def close():
        dlg = QtWidgets.QApplication.activeModalWidget()
        if dlg is None:
            if not seen.get("gave_up"):
                QtCore.QTimer.singleShot(100, close)
            return
        seen["title"] = dlg.windowTitle()
        dlg.reject()

    at = gv.mapFromScene(SHEET + QtCore.QPointF(15, -10))
    QtCore.QTimer.singleShot(100, close)
    for kind in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonRelease):
        buttons = QtCore.Qt.LeftButton if kind == QtCore.QEvent.MouseButtonPress else QtCore.Qt.NoButton
        QtWidgets.QApplication.sendEvent(
            gv.viewport(), QtGui.QMouseEvent(kind, QtCore.QPointF(at), gv.viewport().mapToGlobal(at),
                                             QtCore.Qt.LeftButton, buttons, QtCore.Qt.NoModifier))
    settle(1)
    seen["gave_up"] = True
    return seen.get("title")


def pdf_notice_size(path):
    """the property notice's font size in the PDF, over its designed 2.5: its text object is
    the one whose first glyph is placed at the template's x (301.2355), times the factor its
    coordinates are written at"""
    data = open(path, "rb").read()
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        try:
            content = zlib.decompressobj().decompress(m.group(1))
        except zlib.error:
            continue
        for bt in re.finditer(rb"BT\s*/\S+\s+([0-9.]+)\s+Tf\s+[-0-9. ]+Tm\s+([-0-9.]+)\s+[-0-9.]+\s+Td",
                              content):
            size, x = float(bt.group(1)), float(bt.group(2))
            for k in (1.0, 10.0):
                if abs(x - 301.2355 * k) < 0.05 * k:
                    return size / (2.5 * k)
    return None


def run():
    previous = QtCore.qInstallMessageHandler(on_message)
    try:
        import TechDrawGui
        # before the page is made: its view is drawn by Qt then
        GEN.SetBool("PageRendererVg", False)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("TemplateText")
        FreeCADGui.runCommand("TechDraw_PageDefault")
        settle(3)
        page = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"][0]
        gv = [w for w in mw().findChildren(QtWidgets.QGraphicsView)
              if w.metaObject().className() == "TechDrawGui::QGVPage"][0]
        note("INFO template %s" % os.path.basename(page.Template.Template))

        drawn, expected = sheet_size(gv)
        check("'Sheet' drawn at its designed size: as high as the word drawn at 3.9511 mm, "
              "within 5%", expected > 0 and abs(drawn / expected - 1.0) < 0.05,
              "%d px against %d: %.3f" % (drawn, expected, drawn / expected if expected else 0))

        glyphs["failed"] = 0
        gv.resetTransform()
        gv.fitInView(gv.scene().itemsBoundingRect(), QtCore.Qt.KeepAspectRatio)
        while gv.transform().m11() < 100:
            gv.centerOn(SHEET)
            gv.viewport().repaint()
            settle(0.2)
            gv.scale(1.5, 1.5)
        gv.centerOn(SHEET)
        gv.viewport().repaint()
        settle(0.3)
        check("zoomed to a view scale of 100 on the title block: no 'render glyph failed'",
              glyphs["failed"] == 0, "%d at view scale %.0f" % (glyphs["failed"], gv.transform().m11()))

        # the fields are marked, and take a click, with the frames shown (a new page has
        # them off)
        page.ViewObject.ShowFrames = True
        settle(0.5)
        gv.resetTransform()
        gv.fitInView(gv.scene().itemsBoundingRect(), QtCore.Qt.KeepAspectRatio)
        settle(0.5)
        gv.centerOn(SHEET)
        settle(0.3)
        title = field_opens(gv)
        check("a click on the Sheet field at fit opens its dialog", bool(title), title)
        gv.resetTransform()
        gv.scale(20, 20)
        gv.centerOn(SHEET + QtCore.QPointF(15, -10))
        settle(0.5)
        title = field_opens(gv)
        check("... and at a deep zoom (view scale 20)", bool(title), title)

        pdf = os.path.join(OUT, "page.pdf")
        TechDrawGui.exportPageAsPdf(page, pdf)
        settle(1)
        size = pdf_notice_size(pdf)
        check("the page's PDF writes the property notice at its size (2.5 mm), within 5%",
              size is not None and abs(size - 1.0) < 0.05, size)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        QtCore.qInstallMessageHandler(previous)
        GEN.SetBool("PageRendererVg", HAD)
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
