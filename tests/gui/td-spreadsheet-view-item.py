"""A spreadsheet view on the page is drawn by its own item, QGIViewSpreadsheet (register 611).

QGSPage::attachView tests the view kinds in order, and DrawViewSpreadsheet
derives from DrawViewSymbol, whose branch came first. A spreadsheet view was
therefore given a plain QGIViewSymbol, and the spreadsheet branch with its
QGIViewSpreadsheet could never run.

Claims, one page holding a symbol view and a spreadsheet view:
  - the spreadsheet view's item is a QGIViewSpreadsheet (UserType + 124);
  - the symbol view's item is still a QGIViewSymbol (UserType + 121);
  - the spreadsheet view still draws: its item's drawing is wider than the
    20 x 10 symbol's.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
UT = QtWidgets.QGraphicsItem.UserType
SYMBOL, SHEET = UT + 121, UT + 124
SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="20" height="10">'
       '<rect x="0" y="0" width="20" height="10" fill="none" stroke="black"/></svg>')


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    tail = (" | %s" % (detail,)) if detail != "" else ""
    note("%s %s%s" % ("PASS" if cond else "FAIL", name, tail))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.005)


def page_view():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1500, 950)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("Sheet")
        sheet = doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A1", "Length")
        sheet.set("B1", "42")
        doc.recompute()
        FreeCADGui.runCommand("TechDraw_PageDefault")
        settle(1.5)
        page = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"][0]
        sym = doc.addObject("TechDraw::DrawViewSymbol", "Symbol")
        sym.Symbol = SVG
        page.addView(sym)
        sym.X, sym.Y = 60, 60
        sv = doc.addObject("TechDraw::DrawViewSpreadsheet", "Sheet")
        sv.Source = sheet
        page.addView(sv)
        sv.X, sv.Y = 200, 150
        doc.recompute()
        page.ViewObject.doubleClicked()
        settle(2.0)

        gv = page_view()
        if not check("the page is open", gv is not None):
            note("DONE")
            return
        tops = [it for it in gv.scene().items() if it.type() in (SYMBOL, SHEET)]
        kinds = sorted(it.type() - UT for it in tops)
        check("two view items, one symbol and one spreadsheet", kinds == [121, 124], kinds)
        for it in tops:
            r = it.mapRectToScene(it.childrenBoundingRect())
            note("INFO item %d: %.1f x %.1f" % (it.type() - UT, r.width(), r.height()))
        note("INFO the spreadsheet view's Symbol: %d characters" % len(sv.Symbol))
        sheets = [it for it in tops if it.type() == SHEET]
        syms = [it for it in tops if it.type() == SYMBOL]
        if sheets and syms:
            r = sheets[0].mapRectToScene(sheets[0].childrenBoundingRect())
            q = syms[0].mapRectToScene(syms[0].childrenBoundingRect())
            check("the spreadsheet item draws its table, wider than the small symbol",
                  r.width() > q.width() and r.height() > 1,
                  ((r.width(), r.height()), (q.width(), q.height())))
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
