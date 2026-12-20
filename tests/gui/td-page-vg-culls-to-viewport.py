"""The page renderer draws only what a zoomed-in frame shows (register 761 (c)).

Page2D::render submitted every item of the page to vg on every frame, so a
frame zoomed in to a corner cost as much as the whole page: on dell's
Vulkan a page of 24 views took 19.8 ms a frame at zoom 2.0 against 11.3 ms
with the setting off. It now leaves out an item whose box misses the frame
-- neither recorded nor submitted.

What is done: a page of 16 views (four projection groups of a plate with
100 holes and a boss) on the A3 template, rendered by
TechDrawGui.renderPageVg at 800x560: at fit, zoomed 8 times into a corner
of views, 4 times on the middle (items cross the frame's edge) and 16
times on the title block; each with culling and again with
FC_PAGE2D_NO_CULL.

What is asserted:
  - at fit the two pictures are the same, pixel for pixel (what is left out
    there lies off the sheet: counted, not asserted);
  - zoomed in, the submitted command lists fall to under a third of the
    fit's and some are left out; the picture is the same, pixel for pixel,
    as the one drawn with everything submitted -- items crossing the edge
    and the template included.

Run through scripts/gui-test.sh. Before the change: the zoomed-in frames
submit every list (the same count as the fit), nothing is culled.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
W, H = 800, 560


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def part_shape():
    plate = Part.makeBox(120, 80, 8)
    holes = []
    for i in range(10):
        for j in range(10):
            holes.append(Part.makeCylinder(1.5, 20, FreeCAD.Vector(8 + i * 11.5, 6 + j * 7.5, -5)))
    plate = plate.cut(Part.makeCompound(holes))
    boss = Part.makeCylinder(15, 20, FreeCAD.Vector(60, 40, 8)).cut(
        Part.makeCylinder(9, 30, FreeCAD.Vector(60, 40, 0)))
    return plate.fuse(boss).removeSplitter()


def make_page():
    import TechDrawGui  # noqa: F401
    doc = FreeCAD.newDocument("Cull")
    src = doc.addObject("Part::Feature", "Plate")
    src.Shape = part_shape()
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A3_LandscapeTD.svg")
    page.Template = template
    doc.recompute()
    for k, (x, y) in enumerate([(90, 220), (300, 220), (90, 90), (300, 90)]):
        g = doc.addObject("TechDraw::DrawProjGroup", "Group%d" % k)
        page.addView(g)
        g.Source = [src]
        g.ScaleType = "Custom"
        g.Scale = 0.6
        for p in ("Front", "Top", "Right", "FrontTopRight"):
            g.addProjection(p)
        g.X = x
        g.Y = y
    doc.recompute()
    return doc, page


def render(page, tag, zoom=1.0, cx=-1.0, cy=-1.0, cull=True):
    import TechDrawGui
    path = os.path.join(OUT, "%s-%s.png" % (tag, "cull" if cull else "all"))
    if cull:
        os.environ.pop("FC_PAGE2D_NO_CULL", None)
    else:
        os.environ["FC_PAGE2D_NO_CULL"] = "1"
    try:
        if zoom == 1.0 and cx < 0:
            stats = TechDrawGui.renderPageVg(page, path, W, H)
        else:
            stats = TechDrawGui.renderPageVg(page, path, W, H, zoom, cx, cy)
    finally:
        os.environ.pop("FC_PAGE2D_NO_CULL", None)
    return stats, QtGui.QImage(path)


def same(a, b):
    """Pixels that differ between two pictures (-1 for a size mismatch)."""
    a = a.convertToFormat(QtGui.QImage.Format_RGBA8888)
    b = b.convertToFormat(QtGui.QImage.Format_RGBA8888)
    if a.size() != b.size():
        return -1
    pa, pb = bytes(a.constBits()), bytes(b.constBits())
    if pa == pb:
        return 0
    return sum(1 for i in range(0, len(pa), 4) if pa[i:i + 4] != pb[i:i + 4])


def run():
    doc, page = make_page()
    # the views' hidden-line removal runs on workers: wait for every view
    import TechDrawGui
    end = time.monotonic() + 120
    while time.monotonic() < end:
        st = TechDrawGui.renderPageVg(page, os.path.join(OUT, "warm.png"), 200, 140)
        if st.get("pendingViews", 0) == 0:
            break
        pump(0.5)
    fit, fit_img = render(page, "fit")
    _, fit_all = render(page, "fit", cull=False)
    note("INFO fit: %s" % fit)
    submits_fit = fit.get("listSubmits", 0)
    # at fit the frame is the sheet: what is left out lies off it (this
    # page's left-hand views reach past the sheet's edge), counted, not
    # asserted -- the picture says whether anything drawn went missing
    note("INFO at fit left out: %s" % fit.get("culledItems"))
    check("at fit the picture is the one drawn with everything submitted",
          same(fit_img, fit_all) == 0, same(fit_img, fit_all))
    cases = (("corner", 8.0, 0.12, 0.25), ("middle", 4.0, 0.5, 0.5),
             ("titleblock", 16.0, 0.86, 0.9))
    for tag, zoom, cx, cy in cases:
        st, img = render(page, tag, zoom, cx, cy)
        _, img_all = render(page, tag, zoom, cx, cy, cull=False)
        diff = same(img, img_all)
        note("INFO %s (zoom %.0f at %.2f, %.2f): %s; differing pixels %d"
             % (tag, zoom, cx, cy, st, diff))
        check("%s, zoom %.0f: the submitted command lists fall to under a third of the fit's"
              % (tag, zoom), st.get("listSubmits", submits_fit) * 3 < submits_fit,
              "%s of %s" % (st.get("listSubmits"), submits_fit))
        check("%s, zoom %.0f: some items are left out" % (tag, zoom),
              st.get("culledItems", 0) > 0, st.get("culledItems"))
        check("%s, zoom %.0f: the picture is the one drawn with everything submitted"
              % (tag, zoom), diff == 0, diff)
        dark = 0
        for y in range(0, img.height(), 4):
            for x in range(0, img.width(), 4):
                c = QtGui.QColor(img.pixel(x, y))
                if c.red() + c.green() + c.blue() < 300:
                    dark += 1
        check("%s, zoom %.0f: the frame shows line work" % (tag, zoom), dark > 20, dark)


def main():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
