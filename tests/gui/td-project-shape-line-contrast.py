# SPDX-License-Identifier: LGPL-2.1-or-later
"""Project Shape's result is drawn in lines that stand out against the 3D view's
background, in the Dark theme and the Light (register 598).

Found on the manual's pictures (opwin, Project Shape's picture in the dark look): the
projection, a shape of lines and no faces, drew them near black (DefaultShapeLineColor,
0x191919, which no theme sets) on the Dark theme's 0x3C3C3C background: nearly unseen.
A solid's edges lie on its faces; a projection's lie on the background.

The ruling: decided when Project Shape makes its result, the theme's DefaultShapeLineColor
where it contrasts with the background at least 3:1 (the gradient's middle colour if a
gradient is on), else a light counterpart -- a plain LineColor the user can change.

A box, the 3D view's background set as each theme sets it (Dark: plain 0x3C3C3C;
Light: plain 0xC3C3C3), Project Shape run with its panel's OK, the box hidden. Claims,
for each: the result's LineColor contrasts with the background at least 3:1, and so does
its ink in the 3D view (the most different pixel of an image the view saves). And a
colour the user sets on the result is kept through a recompute.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
KEYS_BOOL = ("Simple", "Gradient", "RadialGradient", "UseBackgroundColorMid")
KEYS_UINT = ("BackgroundColor", "DefaultShapeLineColor")
THEMES = (("Dark", 0x3C3C3CFF), ("Light", 0xC3C3C3FF))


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


def luminance(rgb):
    """WCAG relative luminance of (r, g, b), each 0..1"""
    def lin(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def unpack(packed):
    return ((packed >> 24) & 0xFF) / 255.0, ((packed >> 16) & 0xFF) / 255.0, \
        ((packed >> 8) & 0xFF) / 255.0


def press_ok():
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(QtWidgets.QDialogButtonBox.Ok):
            box.button(QtWidgets.QDialogButtonBox.Ok).click()
            settle(1.5)
            return True
    return False


def ink_contrast(path, background):
    """the most different pixel of the saved image against the background"""
    img = QtGui.QImage(path)
    best = 1.0
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            c = QtGui.QColor(img.pixel(x, y))
            best = max(best, contrast((c.redF(), c.greenF(), c.blueF()), background))
    return best


def run():
    had_b = {k: (k in VIEW.GetBools(), VIEW.GetBool(k)) for k in KEYS_BOOL}
    had_u = {k: (k in VIEW.GetUnsigneds(), VIEW.GetUnsigned(k)) for k in KEYS_UINT}
    try:
        import TechDrawGui  # noqa: F401
        for theme, bg in THEMES:
            VIEW.SetBool("Simple", True)
            VIEW.SetBool("Gradient", False)
            VIEW.SetBool("RadialGradient", False)
            VIEW.SetBool("UseBackgroundColorMid", False)
            VIEW.SetUnsigned("BackgroundColor", bg)
            VIEW.RemUnsigned("DefaultShapeLineColor")
            doc = FreeCAD.newDocument("Proj" + theme)
            box = doc.addObject("Part::Box", "Block")
            doc.recompute()
            FreeCADGui.activateWorkbench("TechDrawWorkbench")
            settle(1.0)
            view = FreeCADGui.ActiveDocument.ActiveView
            view.viewIsometric()
            settle(0.5)
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(doc.Name, box.Name)
            FreeCADGui.runCommand("TechDraw_ProjectShape", 0)
            settle(1.5)
            press_ok()
            made = [o for o in doc.Objects if o.TypeId == "TechDraw::FeatureProjection"]
            if not check("%s: Project Shape made its result" % theme, len(made) == 1,
                         [o.Name for o in made]):
                FreeCAD.closeDocument(doc.Name)
                continue
            proj = made[0]
            box.ViewObject.Visibility = False
            doc.recompute()
            settle(1.0)
            colour = tuple(proj.ViewObject.LineColor)[:3]
            back = unpack(bg)
            c = contrast(colour, back)
            check("%s: the result's line colour contrasts with the background at least 3:1"
                  % theme, c >= 3.0, "%s on %s: %.2f:1" % (
                      tuple(round(v, 3) for v in colour), tuple(round(v, 3) for v in back), c))
            view = FreeCADGui.ActiveDocument.ActiveView
            view.fitAll()
            settle(0.5)
            path = os.path.join(OUT, "proj-%s.png" % theme)
            view.saveImage(path, 400, 300, "Current")
            ink = ink_contrast(path, back)
            check("%s: and its ink in the 3D view, at least 3:1" % theme, ink >= 3.0,
                  "%.2f:1" % ink)
            if theme == "Dark":
                proj.ViewObject.LineColor = (1.0, 0.0, 0.0)
                proj.touch()
                doc.recompute()
                settle(0.5)
                kept = tuple(round(v, 3) for v in tuple(proj.ViewObject.LineColor)[:3])
                check("a colour set on the result is kept through a recompute",
                      kept == (1.0, 0.0, 0.0), kept)
            FreeCAD.closeDocument(doc.Name)
            settle(0.5)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for k, (present, value) in had_b.items():
            if present:
                VIEW.SetBool(k, value)
            else:
                VIEW.RemBool(k)
        for k, (present, value) in had_u.items():
            if present:
                VIEW.SetUnsigned(k, value)
            else:
                VIEW.RemUnsigned(k)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
