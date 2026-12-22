"""The second rows of a list show in the Dark theme, and an overlaid property view's group names read (register 918).

The user, 2026-12-22: "the alternate item background does not really show up in
dark theme". Docked, #232323 on #191919; overlaid, 50 on the 3D view's 60. And
in the pictures taken for it: a group's name ("Base", "Attachment"), 50 on a
grey of 108, 2.4 to 1.

A Pad selected, its properties shown; the looks Dark, Light and Classic, docked
and overlaid, overlaid over the look's own 3D background, a middle grey, black
and white. The overlay's outline effect is off, by a copy of the look's own
sheet: it would be read for the text. Claims, a row's ground being the colour most of it has:
  - Dark, docked and over its own background: a second row is 1.3 to 1 or more
    against a first, and lighter;
  - every look: a second row is not the colour of a first one;
  - Classic, over its own blue and over black: a second row is 1.3 to 1 or
    more against a group's, which the Dark theme's grey is not;
  - docked: every group's name is 4.3 to 1 or more against its ground;
  - overlaid: every group's name is 4.3 to 1 or more against its ground, and
    the groups have one ground, to a shade, and one colour;
  - Dark: the names of the properties are 4.3 to 1 or more on both rows; over
    the middle grey 2.9: a first row has the grey itself behind it, 2.95 to 1
    before and after, and the user chose the second rows' colour as it looks
    there;
  - Dark over white, with the sheet as it is, outline and all: the names are
    the light sheet's dark, whose outline is light (register 923).

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import time
import traceback
from collections import Counter

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
# the program asks for 4.5 to 1 against one colour for the whole panel, and
# Classic's view is a gradient: a row's own ground is a shade off it
APART, READS, SHADE = 1.3, 4.3, 4


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    import shiboken6
    return w.metaObject().className() if shiboken6.isValid(w) else ""


def overlay_of(w):
    while w is not None:
        if cls(w) == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return None


def editor():
    return next((v for v in mw().findChildren(QtWidgets.QTreeView)
                 if cls(v) == "Gui::PropertyEditor::PropertyEditor" and v.isVisible()), None)


def overlaid(want):
    """The property view overlaid, or docked. Out of sight it is neither: its
    panel is on its way, and one more turn of the command would send it back"""
    for _ in range(3):
        for _ in range(10):
            e = editor()
            if e is not None:
                break
            settle(0.5)
        if e is not None and bool(overlay_of(e)) == want:
            return True
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(2)
    e = editor()
    return e is not None and bool(overlay_of(e)) == want


def luminance(rgb):
    def lin(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (0.2126 * lin((rgb >> 16) & 255) + 0.7152 * lin((rgb >> 8) & 255)
            + 0.0722 * lin(rgb & 255))


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def rows():
    """The rows shown whole, from the top: (their name, a group's, the row's
    ground, the colour of its text), read in the first column"""
    e = editor()
    model, port = e.model(), e.viewport()
    image = mw().grab(QtCore.QRect(port.mapTo(mw(), QtCore.QPoint(0, 0)), port.size())).toImage()
    image.setDevicePixelRatio(1)
    scale = image.width() / max(1, port.width())
    found = []
    index = model.index(0, 0)
    while index.isValid():
        r = e.visualRect(index)
        if r.top() >= 0 and r.bottom() < port.height() and r.height() > 6:
            left = int(r.left() * scale) + 2
            right = int(e.columnWidth(0) * scale) - 3
            seen = Counter()
            for y in range(int(r.top() * scale) + 2, int(r.bottom() * scale) - 2):
                for x in range(left, right):
                    seen[image.pixel(x, y) & 0xffffff] += 1
            if seen:
                ground = seen.most_common(1)[0][0]
                ink = max(seen, key=lambda c: contrast(c, ground))
                found.append((str(index.data()), not index.parent().isValid(), ground, ink))
        index = e.indexBelow(index)
    return found, image


def six(rgb):
    return "#%06x" % rgb


def outline(on):
    """The look's own overlay sheet, or a copy of it with the outline off"""
    window = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow")
    own = window.GetString("OverlayActiveStyleSheet")
    if on:
        window.SetString("OverlayActiveStyleSheet", outline.own)
    else:
        outline.own = own
        path = own
        if not os.path.isabs(path):
            path = os.path.join(FreeCAD.getResourceDir(), "Gui", "Stylesheets", "overlay", own)
        with open(path, encoding="utf-8") as f:
            sheet = f.read()
        plain = sheet.replace("qproperty-enableEffect: 1", "qproperty-enableEffect: 0")
        copy = os.path.join(OUT, os.path.basename(own))
        with open(copy, "w", encoding="utf-8") as f:
            f.write(plain)
        check("%s: a copy without the outline" % own, plain != sheet)
        window.SetString("OverlayActiveStyleSheet", copy)
    settle(1)
    # an overlay takes its sheet in a turn of its own: later than that second
    # on a slow machine
    panel = overlay_of(editor())
    end = time.monotonic() + 20
    while panel and panel.property("enableEffect") != on and time.monotonic() < end:
        settle(0.2)
    if panel:
        check("the overlay's outline is %s" % ("on" if on else "off"),
              panel.property("enableEffect") == on)
        settle(0.5)


def look(name, theme, over, own, reads=READS):
    e = editor()
    # the first group shut, so that a second one and its properties are in view
    # however low the panel is
    e.expandAll()
    e.setExpanded(e.model().index(0, 0), False)
    e.scrollToTop()
    e.clearSelection()
    e.setCurrentIndex(QtCore.QModelIndex())
    settle(0.6)
    found, image = rows()
    image.save(os.path.join(OUT, name.replace(", ", "-").replace(" ", "_") + ".png"))
    groups = [f for f in found if f[1]]
    plain = [f for f in found if not f[1]]
    if not check("%s: groups and properties are shown" % name, len(groups) > 1 and len(plain) > 3,
                 (len(groups), len(plain))):
        return
    grounds = Counter(f[2] for f in plain)
    two = [c for c, n in grounds.most_common(2)]
    note("INFO %s: rows %s, groups %s" % (
        name, ["%s x%d" % (six(c), n) for c, n in grounds.most_common(3)],
        ["%s: %s on %s" % (f[0], six(f[3]), six(f[2])) for f in groups]))
    # a second row is the one after a first, wherever the counting began
    apart = contrast(two[0], two[1]) if len(two) == 2 else 1.0
    check("%s: the second rows are not the first ones' colour" % name, len(two) == 2)
    if theme == "Dark" and own:
        check("%s: the second rows stand out" % name, apart >= APART,
              "%.2f to 1, %s" % (apart, [six(c) for c in two]))
    if theme == "Classic" and over and (own or reads == READS and name.endswith("000000")):
        # the group's ground is a grey, a second row's too, a first one's not
        second = min(two, key=lambda c: max(c >> 16, c >> 8 & 255, c & 255)
                     - min(c >> 16, c >> 8 & 255, c & 255)) if own else max(two)
        told = min(contrast(second, f[2]) for f in groups)
        check("%s: a second row is told from a group's" % name, told >= APART,
              "%.2f to 1, %s on %s" % (told, six(second), six(groups[0][2])))
    if theme == "Dark":
        worst = min(plain, key=lambda f: contrast(f[2], f[3]))
        told = "%s, %.2f to 1" % (worst[0], contrast(*worst[2:]))
        check("%s: the names of the properties read" % name, contrast(*worst[2:]) >= reads, told)
    worst = min(groups, key=lambda f: contrast(f[2], f[3]))
    check("%s: the names of the groups read" % name, contrast(*worst[2:]) >= READS,
          "%s, %.2f to 1, %s on %s" % (worst[0], contrast(*worst[2:]), six(worst[3]),
                                       six(worst[2])))
    if over:
        spread = max(max((f[2] >> s) & 255 for f in groups)
                     - min((f[2] >> s) & 255 for f in groups) for s in (16, 8, 0))
        check("%s: the groups are alike" % name, spread <= SHADE,
              sorted({six(f[2]) for f in groups}))


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        mw().resize(1400, 1000)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(1.5)
        doc = FreeCAD.newDocument("Rows")
        body = doc.addObject("PartDesign::Body", "Body")
        sk = body.newObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.Circle(FreeCAD.Vector(), FreeCAD.Vector(0, 0, 1), 5))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sk
        doc.recompute()
        # nothing of the model under the panel: hidden is not enough, what is
        # selected is drawn on top
        body.ViewObject.Visibility = False
        camera = FreeCADGui.ActiveDocument.ActiveView.getCameraNode()
        camera.position.setValue(1e5, 1e5, 1)
        for theme in ("Classic", "Dark", "Light"):
            check("%s: the look is applied" % theme, FreeCADGui.applyTheme(theme))
            settle(2)
            outline(False)
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(doc.Name, "Body", "Pad.")
            settle(1)
            if check("%s: the property view docked" % theme, overlaid(False)):
                look("%s, docked" % theme, theme, False, True)
            if not check("%s: the property view overlaid" % theme, overlaid(True)):
                continue
            look("%s, over its own background" % theme, theme, True, True)
            kept = [(k, VIEW.GetBool(k)) for k in ("Gradient", "RadialGradient", "Simple")]
            for ground in ("8c8c8c", "000000", "ffffff"):
                VIEW.SetBool("Gradient", False)
                VIEW.SetBool("RadialGradient", False)
                VIEW.SetBool("Simple", True)
                VIEW.SetUnsigned("BackgroundColor", int(ground + "ff", 16))
                settle(1)
                look("%s, over #%s" % (theme, ground), theme, True, False,
                     2.9 if ground == "8c8c8c" else READS)
            outline(True)
            if theme == "Dark":
                image = rows()[1]
                image.save(os.path.join(OUT, "Dark-over_white-outlined.png"))
                sheets = sum((image.pixel(x, y) & 0xffffff) == 0x202020
                             for y in range(image.height()) for x in range(image.width()))
                check("Dark, over white, outlined: the names are the light sheet's",
                      sheets > 100, sheets)
            for k, v in kept:
                VIEW.SetBool(k, v)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
