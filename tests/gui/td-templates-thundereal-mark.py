"""The drawing templates carry Thundereal's mark, not FreeCAD's (register 528).

TechDraw's templates come from upstream with FreeCAD's logo in their title
block: an F beside a gear. The build writes each template the program ships
with the logo the identity picks (src/Mod/TechDraw/Branding/
BrandTemplates.cmake), but it knew only the ISO 7200 templates' freecad-logo
group. The 23 templates that draw the logo in a group of their own -- the
default page's A4_LandscapeTD.svg among them -- shipped FreeCAD's logo under
Thundereal, and the ISO 7200 templates the placeholder texts "FreeCAD DRAWING"
and "FreeCAD".

Claims, the program running as Thundereal:
  - no template it ships has the logo's paths: the F, the gear, or the ISO
    7200 copy of them;
  - no template it ships shows "FreeCAD" as a text on the sheet; the field
    names, which Update template fields reads, stay as they are;
  - every template that had the logo has Thundereal's in its place, and the
    placeholders read "Thundereal DRAWING" and "Thundereal";
  - a new default page shows the mark: the logo's box on the sheet, rendered
    from the page's own scene, has ink in it, and that ink overlaps the same
    box drawn from the upstream template by less than half.
"""
import glob
import os
import re
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))

# the logo's paths, by the start of their data, as upstream draws them
LOGO_PATHS = {
    "the F": 'd="m-216.14 7.2708v55.5',
    "the gear": 'd="m-161.05 23.812-7.1983',
    "the ISO 7200 F": 'd="m0.1524 0.15254v8.8549',
}
# a text on the sheet: what a tspan or a text holds
SHOWN = re.compile(r">([^<>]*free ?cad[^<>]*)<", re.I)
# the default template's logo box, in the sheet's millimetres from its top left
BOX = (253.0, 170.5, 266.0, 182.5)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    tail = (" | %s" % (detail,)) if detail != "" else ""
    note("%s %s%s" % ("PASS" if cond else "FAIL", name, tail))
    return cond


def settle(seconds=0.3):
    import time
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.005)


def source_dir():
    """the templates as upstream draws them, in the source tree"""
    here = os.path.dirname(os.path.realpath(__file__))
    return os.path.join(here, "..", "..", "src", "Mod", "TechDraw", "Templates")


def page_view():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if w.metaObject().className() == "TechDrawGui::QGVPage" and w.isVisible():
            return w
    return None


def ink(img):
    """how many pixels of the box are drawn: darker than the paper"""
    n = 0
    for y in range(img.height()):
        for x in range(img.width()):
            if QtGui.QColor(img.pixel(x, y)).lightness() < 160:
                n += 1
    return n


def render_box(scene, rect, size):
    img = QtGui.QImage(size, size, QtGui.QImage.Format_RGB32)
    img.fill(QtGui.QColor(255, 255, 255))
    p = QtGui.QPainter(img)
    scene.render(p, QtCore.QRectF(0, 0, size, size), rect, QtCore.Qt.IgnoreAspectRatio)
    p.end()
    return img


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1500, 950)
        name = FreeCAD.ConfigGet("ExeName")
        if not check("the program runs as Thundereal (this claim is about its identity)",
                     name == "Thundereal", name):
            note("DONE")
            return
        shipped = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates")
        files = sorted(glob.glob(os.path.join(shipped, "**", "*.svg"), recursive=True))
        check("the templates it ships are found", len(files) > 100,
              "%d under %s" % (len(files), shipped))
        upstream = sorted(glob.glob(os.path.join(source_dir(), "*.svg")))
        if not check("the source tree's templates are found", len(upstream) > 50,
                     "%d under %s" % (len(upstream), os.path.realpath(source_dir()))):
            note("DONE")
            return

        logo, shown = {}, {}
        for f in files:
            text = open(f, encoding="utf-8", errors="replace").read()
            rel = os.path.relpath(f, shipped).replace(os.sep, "/")
            hits = [k for k, d in LOGO_PATHS.items() if d in text]
            if hits:
                logo[rel] = hits
            words = sorted(set(m.group(1).strip() for m in SHOWN.finditer(text)))
            if words:
                shown[rel] = words
        check("no shipped template has FreeCAD's logo paths", not logo,
              "%d: %s" % (len(logo), sorted(logo.items())[:6]))
        check("no shipped template shows FreeCAD as a text on the sheet", not shown,
              "%d: %s" % (len(shown), sorted(shown.items())[:6]))

        had, missing, fields = [], [], []
        for f in upstream:
            src = open(f, encoding="utf-8", errors="replace").read()
            if not any(d in src for d in LOGO_PATHS.values()):
                continue
            base = os.path.basename(f)
            had.append(base)
            out = os.path.join(shipped, base)
            text = open(out, encoding="utf-8", errors="replace").read() \
                if os.path.exists(out) else ""
            if 'id="thundereal-logo-strike"' not in text:
                missing.append(base)
            keys = sorted(set(re.findall(r'freecad:editable="([^"]*)"', src)))
            if keys != sorted(set(re.findall(r'freecad:editable="([^"]*)"', text))):
                fields.append(base)
        check("35 templates had the logo upstream (23 with the gear, 12 ISO 7200)",
              len(had) == 35, len(had))
        check("each of them ships with Thundereal's mark in its place", not missing,
              "%d without: %s" % (len(missing), missing[:6]))
        check("their editable field names are kept", not fields, fields[:6])
        iso = open(os.path.join(shipped, "A4_Landscape_ISO7200TD.svg"), encoding="utf-8").read()
        pep = open(os.path.join(shipped, "A4_Landscape_ISO7200_Pep.svg"), encoding="utf-8").read()
        check("the ISO 7200 placeholder reads Thundereal DRAWING",
              ">Thundereal DRAWING<" in iso, re.findall(r'"FreeCAD_DRAWING"[^>]*><tspan[^>]*>([^<]*)', iso))
        check("the Pep title line reads Thundereal", ">Thundereal<" in pep,
              re.findall(r'"TITLELINE-1"[^>]*><tspan[^>]*>([^<]*)', pep))

        # a new default page, and the logo's box on its sheet
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("Mark")
        FreeCADGui.runCommand("TechDraw_PageDefault")
        settle(2.0)
        page = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"][0]
        tpl = page.Template
        check("the default page is on A4_LandscapeTD.svg",
              os.path.basename(tpl.Template) == "A4_LandscapeTD.svg", tpl.Template)
        gv = page_view()
        if not check("its page view is open", gv is not None):
            note("DONE")
            return
        settle(1.0)
        scene = gv.scene()
        sheet = scene.itemsBoundingRect()
        k = sheet.width() / tpl.Width.Value
        x0, y0, x1, y1 = BOX
        rect = QtCore.QRectF(sheet.left() + x0 * k, sheet.top() + y0 * k,
                             (x1 - x0) * k, (y1 - y0) * k)
        got = render_box(scene, rect, 130)
        got.save(os.path.join(OUT, "logo-box.png"))
        # the same box from the upstream template, drawn the same way
        ref = QtWidgets.QGraphicsScene()
        item = QtSvgWidgets_item(os.path.join(source_dir(), "A4_LandscapeTD.svg"))
        ref.addItem(item)
        kr = item.boundingRect().width() / 297.0
        old = render_box(ref, QtCore.QRectF(x0 * kr, y0 * kr, (x1 - x0) * kr, (y1 - y0) * kr),
                         130)
        old.save(os.path.join(OUT, "logo-box-upstream.png"))
        n_got, n_old = ink(got), ink(old)
        check("the logo box on the page has ink in it", n_got > 200, n_got)
        both = sum(1 for y in range(130) for x in range(130)
                   if QtGui.QColor(got.pixel(x, y)).lightness() < 160
                   and QtGui.QColor(old.pixel(x, y)).lightness() < 160)
        overlap = both / float(max(1, n_got + n_old - both))
        # the same logo drawn twice overlaps by about three quarters (0.74 measured:
        # the page and the plain renderer differ in line weight); another by far less
        check("and it is not FreeCAD's logo: its ink overlaps the upstream logo's by "
              "less than half", overlap < 0.5,
              "overlap %.2f (ink %d, upstream %d)" % (overlap, n_got, n_old))
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


def QtSvgWidgets_item(path):
    from PySide6.QtSvgWidgets import QGraphicsSvgItem
    return QGraphicsSvgItem(path)


QtCore.QTimer.singleShot(2000, run)
