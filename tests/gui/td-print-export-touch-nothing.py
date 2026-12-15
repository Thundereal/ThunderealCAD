# SPDX-License-Identifier: LGPL-2.1-or-later
"""Printing or exporting TechDraw pages changes nothing in the document, and
what it writes names each page's document and its template.

Register 496: the print and the exports hid the views' frames by setting
the page's ShowFrames and setting it back -- inside the command's
transaction an undo step ("Print pages") and a modified document -- and put
the template's text marks back by the frame state, not by their own.
Register 497: the PDF's contents page named only the first page's document
("Document Name: ...") and each page as "name / label", so pages of two
documents read "Page / Page". Register 498: an exported SVG named the
template's group after the document's copy of the template file
("<uuid>.svg"), not after the template.

Two saved documents, Alpha and Beta, each a page with a view of a box on
the A4_LandscapeTD template. Claims, the page's frames shown and then
hidden, for the page exported as PDF (its view's Export PDF), as SVG, and
printed with Beta's page to a PDF file (Print pages), each inside an open
transaction as the commands run:
  - no undo step, the document not modified;
  - the page's frames and the template's text marks as they were;
  - the same when the file cannot be written (a folder that is not there);
and of what is written:
  - the PDF's contents page names both documents, and its two lines for
    the two pages labelled "Page" differ;
  - the SVG's template group is named after the template (A4_LandscapeTD).
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
UT = 65536
TEXT_FIELD = UT + 160
TEMPLATE = "A4_LandscapeTD"
counts = {"pass": 0, "fail": 0}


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
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def make(name):
    doc = FreeCAD.newDocument(name)
    doc.Label = name
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                TEMPLATE + ".svg")
    page.Template = tpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    doc.recompute()
    end = time.time() + 30
    while time.time() < end and view.waitingForResult():
        settle(0.2)
    page.ViewObject.doubleClicked()
    settle(1.5)
    doc.saveAs(os.path.join(OUT, name + ".FCStd"))
    settle(0.3)
    return doc, page


def marks(page):
    """the template's text marks shown now, out of all of them"""
    import TechDrawGui
    scene = TechDrawGui.getSceneForPage(page)
    fields = [it for it in scene.items() if it.type() == TEXT_FIELD] if scene else []
    return (sum(1 for f in fields if f.isVisible()), len(fields))


def state(doc, page):
    return (doc.UndoCount, FreeCADGui.getDocument(doc.Name).Modified,
            page.ViewObject.ShowFrames, marks(page))


def rows(doc, page, frames, other):
    import TechDrawGui
    page.ViewObject.ShowFrames = frames
    settle(0.5)
    doc.save()
    settle(1.0)
    doc.save()
    settle(0.5)
    note("INFO %s: after the save the document reads modified %s"
         % ("frames shown" if frames else "frames hidden",
            FreeCADGui.getDocument(doc.Name).Modified))
    tag = "frames %s" % ("shown" if frames else "hidden")
    pdf = os.path.join(OUT, "%s-%s.pdf" % (doc.Name, tag.replace(" ", "-")))
    svg = os.path.join(OUT, "%s-%s.svg" % (doc.Name, tag.replace(" ", "-")))
    printed = os.path.join(OUT, "printed-%s.pdf" % tag.replace(" ", "-"))
    for what, run in (
            ("Export PDF", lambda: TechDrawGui.exportPageAsPdf(page, pdf)),
            ("Export SVG", lambda: TechDrawGui.exportPageAsSvg(page, svg)),
            ("Print pages to a PDF file", lambda: TechDrawGui.printPages([page, other], "", printed)),
            # a file that cannot be written: whatever fails, all is put back
            ("Export PDF to a folder that is not there",
             lambda: TechDrawGui.exportPageAsPdf(page, os.path.join(OUT, "no-such-folder", "x.pdf"))),
            ("Export SVG to a folder that is not there",
             lambda: TechDrawGui.exportPageAsSvg(page, os.path.join(OUT, "no-such-folder", "x.svg")))):
        before = state(doc, page)
        doc.openTransaction("Print pages")
        try:
            run()
        except Exception as e:
            note("INFO %s, %s raised %s" % (tag, what, str(e)[:120]))
        doc.commitTransaction()
        settle(0.8)
        after = state(doc, page)
        check("%s, %s: no undo step, the document not modified" % (tag, what),
              after[0] == before[0] and after[1] == before[1],
              "undo %d -> %d, modified %s -> %s" % (before[0], after[0], before[1], after[1]))
        check("%s, %s: the frames and the template's text marks as they were" % (tag, what),
              after[2] == before[2] and after[3] == before[3],
              "frames %s -> %s, marks %s -> %s" % (before[2], after[2], before[3], after[3]))
    return printed, svg


def pdf_text(path):
    from PySide6 import QtPdf
    d = QtPdf.QPdfDocument()
    d.load(path)
    out = []
    for i in range(d.pageCount()):
        out.append(d.getAllText(i).text())
    return out


def run():
    try:
        import TechDrawGui  # noqa: F401
        alpha, page_a = make("Alpha")
        beta, page_b = make("Beta")
        printed = svg = None
        for frames in (True, False):
            printed, svg = rows(alpha, page_a, frames, page_b)
        # what is written
        texts = pdf_text(printed) if printed and os.path.exists(printed) else []
        contents = texts[0] if texts else ""
        note("INFO the contents page reads %r" % contents[:300])
        check("the printed PDF's contents page names both documents",
              "Alpha" in contents and "Beta" in contents, contents[:200])
        # the page's text comes back as one run: each page's line is found
        # by its document's label before its own
        check("... and its lines for the two pages labelled Page differ, each naming "
              "its document", "Alpha: Page" in contents and "Beta: Page" in contents,
              contents[:200])
        ids = []
        if svg and os.path.exists(svg):
            with open(svg, encoding="utf-8") as f:
                ids = re.findall(r'<g[^>]*\bid="([^"]*)"', f.read())
        check("the SVG's template group is named after the template",
              TEMPLATE in ids, [i for i in ids if "svg" in i or i == TEMPLATE][:5])
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
