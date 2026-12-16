"""Hatches are black by default; a stored old green is made black once.
Register 564. Colors/Hatch and Colors/GeomHatch defaulted to pure green,
inherited from FreeCAD, whose Colors preference page shows black; since
2026-10-08 the page here showed the green and stored it on any OK. A stored
old green (0x00FF00FF, or FreeCAD's 0x00FF0000) becomes black once per
profile, as TechDraw loads; any other stored colour is kept.
Run with GT_SEED_CFG naming td-hatch-black.user.cfg: Hatch and GeomHatch
stored as the old greens, CutSurfaceColor stored red. Claims:
  - after TechDraw loads, both hatch colours read black, the red is kept;
  - a section of a view, cut with an SVG hatch, has a black hatch colour;
  - the Colors page of the preferences shows black for both hatch colours.
(That a green set afterwards is kept is told by the C++ test, HatchColors.)
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
BLACK = 0x000000FF
GREEN = 0x00FF00FF
COLORS = "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors"


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(sec):
    end = QtCore.QDeadlineTimer(int(sec * 1000))
    while not end.hasExpired():
        QtWidgets.QApplication.processEvents()


def finish():
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def rgb(c):
    return tuple(round(x, 3) for x in tuple(c)[:3])


def look_at_dialog():
    try:
        dlg = None
        for w in QtWidgets.QApplication.topLevelWidgets():
            if w.metaObject().className() == "Gui::Dialog::DlgPreferencesImp" and w.isVisible():
                dlg = w
        if check("the preferences are open", dlg is not None):
            shown = {}
            for name in ("pcb_Hatch", "pcb_GeomHatch"):
                b = dlg.findChild(QtWidgets.QWidget, name)
                shown[name] = b.property("color").name() if b is not None else None
            check("the Colors page shows black for both hatch colours",
                  shown == {"pcb_Hatch": "#000000", "pcb_GeomHatch": "#000000"}, shown)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for w in QtWidgets.QApplication.topLevelWidgets():
            if w.metaObject().className() == "Gui::Dialog::DlgPreferencesImp":
                w.close()
        QtCore.QTimer.singleShot(500, finish)


def run():
    try:
        grp = FreeCAD.ParamGet(COLORS)
        before = (grp.GetUnsigned("Hatch", 0), grp.GetUnsigned("GeomHatch", 0))
        note("INFO before TechDraw loads: %s" % [hex(v) for v in before])
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        settle(1.0)
        hatch, geom = grp.GetUnsigned("Hatch", 0), grp.GetUnsigned("GeomHatch", 0)
        check("the stored old greens read black once TechDraw is loaded",
              (hatch, geom) == (BLACK, BLACK), (hex(hatch), hex(geom)))
        red = grp.GetUnsigned("CutSurfaceColor", 0)
        check("a colour of the user's is kept", red == 0xFF0000FF, hex(red))

        doc = FreeCAD.newDocument("Hatch")
        box = doc.addObject("Part::Feature", "Block")
        box.Shape = Part.makeBox(40, 30, 20)
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        page.Template = tpl
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.Direction = FreeCAD.Vector(0, -1, 0)
        sec = doc.addObject("TechDraw::DrawViewSection", "Section")
        page.addView(sec)
        sec.BaseView = view
        sec.Source = [box]
        sec.SectionOrigin = FreeCAD.Vector(20, 15, 10)
        sec.SectionNormal = FreeCAD.Vector(1, 0, 0)
        sec.Direction = FreeCAD.Vector(1, 0, 0)
        sec.CutSurfaceDisplay = "SvgHatch"
        doc.recompute()
        settle(1.0)
        check("a new section's hatch is black", rgb(sec.ViewObject.HatchColor) == (0.0, 0.0, 0.0),
              rgb(sec.ViewObject.HatchColor))
        check("... and its geometric hatch colour too",
              rgb(sec.ViewObject.GeomHatchColor) == (0.0, 0.0, 0.0),
              rgb(sec.ViewObject.GeomHatchColor))
        FreeCAD.closeDocument(doc.Name)
        QtCore.QTimer.singleShot(2500, look_at_dialog)
        FreeCADGui.showPreferences("TechDraw", 4)  # Colors, the fifth page of the group
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
        finish()


QtCore.QTimer.singleShot(3000, run)
