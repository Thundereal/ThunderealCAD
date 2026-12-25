"""The tree tells the object in edit, the active one and a selected one apart (register 1117).

The user, 2026-12-25, in the Dark theme: "the editing object item background
collide with the selected item background". The row in edit had the theme's
accent colour, a selected row 60% of the same blue; and a row that was both
showed the selection alone.

The run starts from a user.cfg with Dark's old blue stored for the row in edit.
Claims:
  - the start replaces it by Dark's green, and the profile says that it has been
    looked at; GT_CHECKED=1, looked at before: the blue is one the user chose
    since, and stays (that run ends there);
  - in Classic, Light and Dark, the tree docked and overlaid, Classic in each of
    the Windows styles on Windows (register 1167: they lay a selection over the
    row's own colour as a film, near-white in Windows 11's):
      - the grounds of a row in edit, a selected one and the active one are three
        colours, no two alike;
      - the name reads on the edit's, 4.5 to 1;
      - selected and in edit: the selection's ground, and a bar at the row's left
        edge that a selected row has not, in the hue of the edit's colour;
      - selected and active: a bar of the active colour's hue;
      - all three at once: both bars, the edit's above the active object's;
      - in edit and active, not selected: the edit's ground, the active one's bar.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb), GT_SEED_CFG a tree-edit-row-*.user.cfg.
"""
import os

_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "tree-coloured-row-text-reads.py"), encoding="utf-8").read()
# the helpers of the test of the coloured rows' text: the tree, a row's pixels, contrast
exec(compile(_src[: _src.index("def reads(")], "tree-coloured-row-text-reads.py", "exec"))

OLD, NEW = 0x557BB6FF, 0x3B7647FF


def looks(*themes):
    """(name, theme, style) of each look: Classic, the platform's own controls, in
    every Windows style that Qt has, for the one of Windows 11 looks another way
    than Windows 10's; elsewhere, and any other theme, as it is"""
    windows = [k for k in QtWidgets.QStyleFactory.keys()
               if k.lower().startswith("windows") and k.lower() != "windows"]
    for theme in themes:
        for style in (windows if theme == "Classic" else []) or [""]:
            yield theme + (" (%s)" % style if style else ""), theme, style


def look(name, theme, style):
    """The look applied"""
    done = check("%s: the look is applied" % name, FreeCADGui.applyTheme(theme))
    if style:
        settle(1)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow").SetString(
            "QtStyle", style)
    settle(2)
    return done


def colour(key):
    return QtGui.QColor("#%06x" % (TREE.GetUnsigned(key, 0) >> 8))


def ground(img):
    """The most frequent colour of the left half of the row: its ground. Overlaid
    it ends with the name, and the 3D view is right of it"""
    seen = {}
    for x in range(0, img.width() // 2):
        for y in range(1, img.height() - 1):
            c = img.pixelColor(x, y).rgb()
            seen[c] = seen.get(c, 0) + 1
    return QtGui.QColor(max(seen, key=seen.get))


def apart(a, b):
    """How far two colours are apart, 0 to 441"""
    return sum((p - q) ** 2 for p, q in zip((a.red(), a.green(), a.blue()),
                                            (b.red(), b.green(), b.blue()))) ** 0.5


def bar(img, share):
    """The colour of the bar at the row's left edge at a share of its height"""
    return img.pixelColor(1, int(img.height() * share))


def hue_like(c, want):
    """In the hue of a colour; one with next to none, Classic's pale active one, as pale"""
    if want.saturation() <= 40:
        return c.saturation() <= 40
    d = abs(c.hue() - want.hue())
    return c.saturation() > 40 and min(d, 360 - d) <= 12


def shot(where, obj):
    img = row(obj, "88888888")
    if img is None:
        check("%s: the row is found" % where, False)
        return QtGui.QImage(4, 4, QtGui.QImage.Format_RGB32)
    img.save(os.path.join(OUT, where.replace(", ", "-").replace(" ", "_") + ".png"))
    return img


def select(*objects):
    FreeCADGui.Selection.clearSelection()
    t = tree()
    t.clearSelection()
    for o in objects:
        FreeCADGui.Selection.addSelection(o.Document.Name, o.Name)
    settle(0.8)


def claims(name, gui, body, pad, other):
    edit, active = colour("TreeEditColor"), colour("TreeActiveColor")
    view = gui.activeView()
    view.setActiveObject("pdbody", None)
    view.setActiveObject("pdbody", body)
    gui.setEdit(pad)
    settle(1.5)
    select()
    in_edit = shot("%s, in edit" % name, pad)
    is_active = shot("%s, active" % name, body)
    select(other)
    selected = shot("%s, selected" % name, other)
    g = [ground(i) for i in (in_edit, selected, is_active)]
    least = min(apart(g[0], g[1]), apart(g[0], g[2]), apart(g[1], g[2]))
    check("%s: in edit, selected, active are three grounds" % name, least >= 45,
          "%s, %d" % ([c.name() for c in g], least))
    check("%s: ... the edit's its colour" % name, apart(g[0], edit) < 3, (g[0].name(), edit.name()))
    ink = [in_edit.pixelColor(x, y) for x in name_columns(in_edit, g[0])
           for y in range(1, in_edit.height() - 1)]
    best = max((contrast(c, g[0]) for c in ink), default=0)
    check("%s: ... the name reads on it" % name, best >= 4.5, "%.2f to 1" % best)
    select(pad)
    img = shot("%s, in edit and selected" % name, pad)
    c = bar(img, 0.5)
    # overlaid, the 3D view shows through the selection, another part of it on each row
    check("%s: in edit and selected: the selection's ground" % name,
          apart(ground(img), g[1]) < (60 if "overlaid" in name else 12)
          and apart(ground(img), edit) >= 45, (ground(img).name(), g[1].name()))
    check("%s: ... and a bar in the edit's hue" % name,
          hue_like(c, edit) and apart(c, bar(selected, 0.5)) >= 45,
          (c.name(), edit.name(), bar(selected, 0.5).name()))
    select(body)
    img = shot("%s, active and selected" % name, body)
    c = bar(img, 0.5)
    check("%s: active and selected: a bar in the active colour's hue" % name,
          hue_like(c, active) and apart(c, bar(selected, 0.5)) >= 45, (c.name(), active.name()))
    gui.resetEdit()
    settle(1)
    # the active body itself in edit: its placement
    gui.setEdit(body, 1)
    settle(1.5)
    select(body)
    img = shot("%s, all three" % name, body)
    up, low = bar(img, 0.25), bar(img, 0.75)
    check("%s: all three at once: the edit's bar above the active object's" % name,
          hue_like(up, edit) and hue_like(low, active), (up.name(), low.name()))
    select()
    img = shot("%s, in edit and active" % name, body)
    check("%s: in edit and active: the edit's ground, the other's bar" % name,
          apart(ground(img), edit) < 3 and hue_like(bar(img, 0.5), active),
          (ground(img).name(), bar(img, 0.5).name()))
    gui.resetEdit()
    settle(1)


def run():
    try:
        kept = os.environ.get("GT_CHECKED") == "1"
        stored = TREE.GetUnsigned("TreeEditColor", 0)
        check("after the start the edit's colour is %s" % (
            "still the blue chosen since" if kept else "Dark's green"),
            stored == (OLD if kept else NEW), "#%08x" % stored)
        check("the profile says that it has been looked at",
              TREE.GetBool("TreeEditColorChecked", False))
        if kept:
            return
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(1.5)
        doc = FreeCAD.newDocument("Apart")
        body = doc.addObject("PartDesign::Body", "Body")
        sk = body.newObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.Circle(FreeCAD.Vector(), FreeCAD.Vector(0, 0, 1), 5))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sk
        other = doc.addObject("Part::Box", "Other")
        doc.recompute()
        gui = FreeCADGui.getDocument(doc.Name)
        for shown, theme, style in looks("Classic", "Light", "Dark"):
            look(shown, theme, style)
            for over in (False, True):
                name = "%s, %s" % (shown, "overlaid" if over else "docked")
                if check("%s: the tree is so" % name, overlaid(over)):
                    tree().expandAll()
                    claims(name, gui, body, pad, other)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
