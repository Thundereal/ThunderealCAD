# SPDX-License-Identifier: LGPL-2.1-or-later
"""The weld symbol's chooser applies the symbol selected when OK is pressed (register 521).

The welding panel's Symbol button opens a chooser of symbols. A click on a symbol applied it
and closed the chooser; a symbol selected and OK pressed closed it and applied nothing: the
chooser's OK was the dialog's plain accept, and the weld was drawn with an empty tile.

A box drawn from the top, two leader lines from it. Claims, each panel's own widgets used:
  - a weld on the first leader, fillet selected in the chooser and Cancel pressed: the arrow
    tile keeps the blank symbol (the ink in its symbol measured as the blank one's);
  - a weld on the second leader, size 5, fillet selected and OK pressed: the arrow tile's
    symbol is filletUp.svg, its text 5, and its symbol is drawn: ink where the blank has none;
  - that weld edited, the chooser's Cancel: it keeps the fillet;
  - edited again, OK with no symbol selected: it keeps the fillet.

The ink is read off the page as drawn, by Qt or by the backend layer (PageRendererVg). With
the layer on a session whose device shares Qt's GL, the page composites into a GL viewport,
and no grab reads that: a widget grab paints it without the layer, grabFramebuffer() finds
it white -- the drawn symbol and the blank one both read 0. So the run reads the layer back
into a raster viewport (PageRendererVgComposite off, as the techdraw-page-backend rows do),
which the grab reads; the layer still draws the page.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
TEMPLATE = FreeCAD.getResourceDir() + "Mod/TechDraw/Templates/A4_LandscapeTD.svg"
WELD_ITEM = QtWidgets.QGraphicsItem.UserType + 340
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
COMPOSITE_HAD = ("PageRendererVgComposite" in GEN.GetBools(),
                 GEN.GetBool("PageRendererVgComposite", True))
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
        QtWidgets.QApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def shown(cls, name):
    """the panel's own widget: a panel closed before can leave its widgets behind"""
    for w in mw().findChildren(cls, name):
        if w.isVisible():
            return w
    return None


def press_panel(text):
    for b in mw().findChildren(QtWidgets.QPushButton):
        if b.isVisible() and b.text().replace("&", "") == text:
            b.click()
            settle(1.5)
            return True
    return False


def chooser(pick, button):
    """the Symbol button pressed; in the chooser `pick` selected (None: nothing), then
    `button` (OK or Cancel) of its button box pressed"""
    def answer():
        dlg = QtWidgets.QApplication.activeModalWidget()
        if dlg is None:
            QtCore.QTimer.singleShot(100, answer)
            return
        lw = dlg.findChild(QtWidgets.QListWidget)
        lw.clearSelection()
        lw.setCurrentRow(-1)
        if pick:
            lw.setCurrentItem(lw.findItems(pick, QtCore.Qt.MatchExactly)[0])
        dlg.findChild(QtWidgets.QDialogButtonBox).button(button).click()
    QtCore.QTimer.singleShot(200, answer)
    shown(QtWidgets.QPushButton, "pbArrowSymbol").click()
    settle(0.5)


def arrow_tile(weld):
    for t in weld.Document.Objects:
        if t.TypeId == "TechDraw::DrawTileWeld" and t.TileParent == weld and t.TileRow == 0:
            return t
    return None


TILE_ITEM = QtWidgets.QGraphicsItem.UserType + 325
SVG_ITEM = QtWidgets.QGraphicsItem.UserType + 131


def symbol_ink():
    """dark pixels in the symbol of each weld shown (the others are hidden): the largest
    symbol picture among its tiles, the arrow side's, grabbed as the page draws it (a raster
    viewport, run() sees to that)"""
    gv = [w for w in mw().findChildren(QtWidgets.QGraphicsView) if w.objectName() == "PageView"][0]
    found = []
    for it in gv.scene().items():
        if it.type() != WELD_ITEM or not it.isVisible():
            continue
        svgs = [g for t in it.childItems() if t.type() == TILE_ITEM
                for g in t.childItems() if g.type() == SVG_ITEM and g.isVisible()]
        if not svgs:
            found.append(None)
            continue
        svg = max(svgs, key=lambda g: g.sceneBoundingRect().width())
        rect = svg.sceneBoundingRect()
        gv.fitInView(rect.adjusted(-5, -5, 5, 5), QtCore.Qt.KeepAspectRatio)
        settle(0.5)
        img = gv.viewport().grab().toImage()
        tl, br = gv.mapFromScene(rect.topLeft()), gv.mapFromScene(rect.bottomRight())
        ratio = img.devicePixelRatio()
        n = 0
        for y in range(int(tl.y() * ratio), int(br.y() * ratio)):
            for x in range(int(tl.x() * ratio), int(br.x() * ratio)):
                if 0 <= x < img.width() and 0 <= y < img.height():
                    c = QtGui.QColor(img.pixel(x, y))
                    if c.red() + c.green() + c.blue() < 300:
                        n += 1
        found.append(n)
    return found


def setup():
    doc = FreeCAD.newDocument("Weld")
    doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = TEMPLATE
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [doc.Box]
    view.Direction = V(0, 0, 1)
    leaders = []
    for i, x in enumerate((20, 80)):
        ld = doc.addObject("TechDraw::DrawLeaderLine", "Leader%d" % i)
        page.addView(ld)
        ld.LeaderParent = view
        ld.WayPoints = [V(0, 0, 0), V(30, 20, 0)]
        ld.X, ld.Y = x, 20
        leaders.append(ld)
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(2)
    return doc, leaders


def new_weld(doc, leader, pick, button, size=""):
    before = {o.Name for o in doc.Objects if o.TypeId == "TechDraw::DrawWeldSymbol"}
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, leader.Name)
    FreeCADGui.runCommand("TechDraw_WeldSymbol")
    settle(1)
    chooser(pick, button)
    if size:
        shown(QtWidgets.QLineEdit, "leArrowTextL").setText(size)
    press_panel("OK")
    doc.recompute()
    settle(1)
    made = [o for o in doc.Objects
            if o.TypeId == "TechDraw::DrawWeldSymbol" and o.Name not in before]
    return made[0] if made else None


def edit_weld(weld, pick, button):
    weld.ViewObject.doubleClicked()
    settle(1)
    chooser(pick, button)
    press_panel("OK")
    weld.Document.recompute()
    settle(1)


def run():
    try:
        # read back into a raster viewport: no grab reads a GL one (the docstring)
        GEN.SetBool("PageRendererVgComposite", False)
        note("INFO page renderer %s" % GEN.GetBool("PageRendererVg", False))
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc, leaders = setup()
        Cancel, Ok = QtWidgets.QDialogButtonBox.Cancel, QtWidgets.QDialogButtonBox.Ok

        blank = new_weld(doc, leaders[0], "filletUp", Cancel)
        tile = arrow_tile(blank) if blank else None
        check("a weld, fillet selected, the chooser's Cancel: the arrow tile keeps the blank "
              "symbol", tile is not None and os.path.basename(tile.SymbolFile) == "blankTile.svg",
              tile.SymbolFile if tile else None)
        blank_ink = symbol_ink()
        for o in [o for o in doc.Objects if o.TypeId == "TechDraw::DrawWeldSymbol"]:
            o.ViewObject.Visibility = False
        settle(0.5)

        weld = new_weld(doc, leaders[1], "filletUp", Ok, size="5")
        tile = arrow_tile(weld) if weld else None
        check("a weld, size 5, fillet selected, the chooser's OK: the arrow tile's symbol is "
              "filletUp.svg, its text 5",
              tile is not None and os.path.basename(tile.SymbolFile) == "filletUp.svg"
              and tile.LeftText == "5",
              (tile.SymbolFile, tile.LeftText) if tile else None)
        drawn = symbol_ink()
        check("... and its symbol is drawn: ink in its symbol, where the blank one has none",
              len(drawn) == 1 and len(blank_ink) == 1
              and (drawn[0] or 0) > (blank_ink[0] or 0) + 50, (drawn, blank_ink))

        if weld is not None:
            edit_weld(weld, "filletDown", Cancel)
            tile = arrow_tile(weld)
            check("the weld edited, another symbol selected, the chooser's Cancel: it keeps the "
                  "fillet", os.path.basename(tile.SymbolFile) == "filletUp.svg", tile.SymbolFile)
            edit_weld(weld, None, Ok)
            tile = arrow_tile(weld)
            check("edited again, OK with no symbol selected: it keeps the fillet",
                  os.path.basename(tile.SymbolFile) == "filletUp.svg", tile.SymbolFile)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(n).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(n)
    if COMPOSITE_HAD[0]:
        GEN.SetBool("PageRendererVgComposite", COMPOSITE_HAD[1])
    else:
        GEN.RemBool("PageRendererVgComposite")
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
