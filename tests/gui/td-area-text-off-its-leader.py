"""An area dimension's text keeps the gap from its leader that the other dimensions keep
(register 589).

Found on the 541 page's pictures: the area's text sat on its own leader, touching it, where a
diameter's text beside it kept a gap. The leader is placed a line spacing off the label's
middle, as a radius's is; the label is then turned along the leader -- and an area turned it
about its top-left corner, where every other dimension turns it about its middle, so the text
swung onto the line.

A box seen from above, an area dimension of its face, its label placed three ways from the
face: up and to the right (a slanted leader), nearly level to the right, and up to the left
(the text turned the other way round). For each, the page's scene rendered, the text's ink
told from the leader's (the label hidden, then the whole dimension), and the gap between
them measured. Claims: for each, the text's ink is 0.3 to 1.6 mm from the leader's (the
ISO line spacing, twice the line width, with the text's own margin); and the three gaps are
the same within 0.2 mm -- one gap, whichever way the label turns. Turned about its corner
the text lay 2.24, 1.17 and 0.12 mm off; about its middle, 1.2 mm each.
"""
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
TDGEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
REZ = 10.0
PPM = 12.0
LABEL = 65536 + 107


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
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def render(crop):
    """the page's scene in crop (x, y, w, h mm from the sheet's bottom left), on white"""
    x, y, w, h = crop
    src = QtCore.QRectF(x * REZ, -(y + h) * REZ, w * REZ, h * REZ)
    img = QtGui.QImage(int(w * PPM), int(h * PPM), QtGui.QImage.Format_ARGB32)
    img.fill(QtGui.QColor("white"))
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setRenderHint(QtGui.QPainter.TextAntialiasing)
    page_view().scene().render(p, QtCore.QRectF(0, 0, img.width(), img.height()), src,
                               QtCore.Qt.KeepAspectRatio)
    p.end()
    return img


def dark(img):
    out = set()
    for yy in range(img.height()):
        for xx in range(img.width()):
            if QtGui.QColor(img.pixel(xx, yy)).green() < 150:
                out.add((xx, yy))
    return out


def label_item():
    labels = [it for it in page_view().scene().items() if it.type() == LABEL]
    return labels[0] if len(labels) == 1 else None


def gap(dim, crop):
    """the text's ink and the leader's, in crop: (gap mm, text px, leader px)"""
    full = dark(render(crop))
    lab = label_item()
    lab.setVisible(False)
    settle(0.3)
    no_text = dark(render(crop))
    lab.setVisible(True)
    dim.ViewObject.Visibility = False
    settle(0.6)
    nothing = dark(render(crop))
    dim.ViewObject.Visibility = True
    settle(0.6)
    text = full - no_text
    leader = no_text - nothing
    if not text or not leader:
        return (None, len(text), len(leader))
    best = min((tx - lx) ** 2 + (ty - ly) ** 2 for tx, ty in text for lx, ly in leader)
    return (math.sqrt(best) / PPM, len(text), len(leader))


def run():
    had_vg = TDGEN.GetBool("PageRendererVg", False)
    try:
        TDGEN.SetBool("PageRendererVg", False)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("AreaGap")
        src = doc.addObject("Part::Feature", "Shape")
        src.Shape = Part.makeBox(40, 20, 10)
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
        page.Template = tmpl
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [src]
        view.Direction = (0.0, 0.0, 1.0)
        view.X, view.Y = 120, 120
        doc.recompute()
        settle(3)
        # the faces come after the lines, from the projection's worker
        end = time.time() + 30
        face = None
        while face is None and time.time() < end:
            try:
                face = view.getFaceByIndex(0)
            except Exception:
                settle(0.5)
        if face is None:
            raise RuntimeError("the view has no Face0 after 30 s")
        faces = ["Face0"]
        dim = doc.addObject("TechDraw::DrawViewDimension", "Area")
        dim.Type = "Area"
        dim.References2D = [(view, faces[0])]
        page.addView(dim)
        doc.recompute()
        settle(2)
        page.ViewObject.doubleClicked()
        settle(3)
        note("INFO the area reads %r" % dim.getText())
        gaps = []
        for name, (dx, dy) in (("up and to the right", (35.0, 18.0)),
                               ("nearly level to the right", (38.0, 3.0)),
                               ("up and to the left", (-35.0, 14.0))):
            dim.X, dim.Y = dx, dy
            doc.recompute()
            settle(1.5)
            crop = (view.X.Value - 60.0, view.Y.Value - 25.0, 120.0, 60.0)
            g, nt, nl = gap(dim, crop)
            gaps.append(g)
            check("the label %s: the text 0.3 to 1.6 mm off its leader" % name,
                  g is not None and 0.3 <= g <= 1.6,
                  "gap %s mm, %d text px, %d leader px"
                  % (None if g is None else round(g, 2), nt, nl))
        check("one gap whichever way the label turns: the three within 0.2 mm",
              None not in gaps and max(gaps) - min(gaps) <= 0.2,
              [None if g is None else round(g, 2) for g in gaps])
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        TDGEN.SetBool("PageRendererVg", had_vg)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
