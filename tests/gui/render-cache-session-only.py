"""The render cache setting holds for the session only, and no search lists it.

The user, 2026-12-16: "check if we have render cache off parameter exposed.
We can still keep the setting, but do not persist the settings so that end
user won't accidentally stuck with render cache off", and "the setting
should not be exposed to end user, but maybe accessible through api". The
modes 0-2 are deprecated.

Run with GT_SEED_CFG naming a user.cfg that stores View/RenderCache = 0
under View/Render/Type = Legacy (the one place the setting counts). Claims:
  - after the start nothing is stored, and the view draws by the render
    cache (3): the stored 0 was dropped;
  - set from Python (FreeCAD.ParamGet), the view follows at once, to 0 and
    back to 3;
  - a save of the user's parameters leaves it out while the session keeps
    it (the file has the render type, and no render cache);
  - an imported or merged .cfg carrying it (Tools > Edit parameters, Import
    and Merge on the View group) brings the rest and not it, and an export
    of the View group leaves it out;
  - the parameter search does not list it, while its neighbours are listed.

Which mode a view draws by is read off its selection root: render caching
OFF in mode 3, ON in 0-2 (View3DInventorViewer::setRenderCache).
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "RenderCacheSessionOnly"
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
STEPS = []


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def finish():
    # closed unsaved: the window's own close would ask whether to save it
    try:
        if DOC in FreeCAD.listDocuments():
            FreeCAD.closeDocument(DOC)
    except Exception:
        note("ABORT close: " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def selection_caching():
    """The renderCaching of the view's selection root, as 'ON'/'OFF'/'AUTO'"""
    from pivy import coin

    view = FreeCADGui.getDocument(DOC).mdiViewsOfType("Gui::View3DInventor")[0]
    viewer = view.getViewer()
    root = viewer.getSoRenderManager().getSceneGraph()
    search = coin.SoSearchAction()
    search.setType(coin.SoType.fromName("SoFCUnifiedSelection"))
    search.setInterest(coin.SoSearchAction.FIRST)
    search.apply(root)
    path = search.getPath()
    if path is None:
        return None
    field = path.getTail().getField("renderCaching")
    return field.get() if field is not None else None


def state():
    return "stored %d, view caching %s" % (VIEW.GetInt("RenderCache", -1), selection_caching())


def at_start():
    check("the renderer type is Legacy (seeded)",
          RENDER.GetString("Type", "") == "Legacy", RENDER.GetString("Type", ""))
    check("the stored 0 is dropped at the start: nothing stored",
          VIEW.GetInt("RenderCache", -1) == -1, state())
    check("the view draws by the render cache (3)", selection_caching() == "OFF", state())


def set_zero():
    VIEW.SetInt("RenderCache", 0)


def look_zero():
    check("set to 0 from Python: the session holds it", VIEW.GetInt("RenderCache", -1) == 0,
          state())
    check("set to 0 from Python: the view follows", selection_caching() == "ON", state())


def set_three():
    VIEW.SetInt("RenderCache", 3)


def look_three():
    check("set to 3 from Python: the view follows back", selection_caching() == "OFF", state())


def save_with_zero():
    VIEW.SetInt("RenderCache", 0)
    FreeCAD.saveParameter()


def look_saved():
    path = FreeCAD.ConfigGet("UserParameter")
    with open(path, "rb") as f:
        text = f.read().decode("utf-8", "replace")
    check("the saved file has the render type", "Legacy" in text, path)
    check("the saved file has no render cache", 'Name="RenderCache"' not in text,
          [l.strip() for l in text.splitlines() if "RenderCache" in l][:3])
    check("after the save the session still holds 0", VIEW.GetInt("RenderCache", -1) == 0,
          state())
    check("after the save the view still draws by 0", selection_caching() == "ON", state())


GROUP_FILE = """<?xml version="1.0" encoding="UTF-8" standalone="no" ?>
<FCParameters>
  <FCParamGroup Name="Root">
    <FCInt Name="RenderCache" Value="0"/>
    <FCInt Name="RenderCacheSessionOnlyMarker" Value="%d"/>
  </FCParamGroup>
</FCParameters>
"""


def import_and_merge():
    VIEW.SetInt("RenderCache", 3)
    # the run's View settings, put back after the import (restore_view)
    VIEW.Export(os.path.join(OUT, "view-before.cfg"))
    merged = os.path.join(OUT, "view-merge.cfg")
    with open(merged, "w") as f:
        f.write(GROUP_FILE % 1)
    VIEW.Insert(merged)
    check("a merged .cfg brings the rest", VIEW.GetInt("RenderCacheSessionOnlyMarker", -1) == 1)
    check("a merged .cfg does not bring it", VIEW.GetInt("RenderCache", -1) == 3, state())
    # an import replaces the group with the file: the rest of the run's View
    # settings go with it, and the render cache is not set by it. The
    # renderer type is taken out first: an import that clears a stored type
    # has the type's observers asking for the group being cleared, which
    # leaves the View group empty (seen 2026-12-16, apart from this change)
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").RemString("Type")
    imported = os.path.join(OUT, "view-import.cfg")
    with open(imported, "w") as f:
        f.write(GROUP_FILE % 2)
    VIEW.Import(imported)
    check("an imported .cfg brings the rest", VIEW.GetInt("RenderCacheSessionOnlyMarker", -1) == 2)
    check("an imported .cfg does not bring it", VIEW.GetInt("RenderCache", -1) == -1, state())
    # the import cleared the Render group too: Legacy again, so that the
    # view's mode is the setting's
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString(
        "Type", "Legacy")


def look_imported():
    check("after the import the view draws by the render cache (3)",
          selection_caching() == "OFF", state())
    VIEW.SetInt("RenderCache", 0)
    exported = os.path.join(OUT, "view-export.cfg")
    VIEW.Export(exported)
    with open(exported, "rb") as f:
        text = f.read().decode("utf-8", "replace")
    check("an export of the View group has the rest", "RenderCacheSessionOnlyMarker" in text)
    check("an export of the View group leaves it out", 'Name="RenderCache"' not in text,
          [l.strip() for l in text.splitlines() if "RenderCache" in l][:3])


def restore_view():
    # an import emptied the View group of everything else: the run's own
    # settings back for the rest of it
    VIEW.Import(os.path.join(OUT, "view-before.cfg"))


def search():
    rows = FreeCAD.listParams("RenderCache")
    names = [(r["path"], r["name"]) for r in rows]
    listed = [n for n in names if n[1] == "RenderCache"]
    check("the parameter search does not list it", not listed, listed)
    check("its neighbours are listed",
          any(n[1] == "RenderCacheMergeCount" for n in names), names[:6])
    # Back to the default for the rest of the run: the next start has
    # nothing of it anyway
    VIEW.SetInt("RenderCache", 3)


def start():
    doc = FreeCAD.newDocument(DOC)
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    FreeCADGui.SendMsgToActiveView("ViewFit")


def run_steps():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def go():
        try:
            fn()
        except Exception:
            note("ABORT %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
        run_steps()

    QtCore.QTimer.singleShot(delay, go)


def main():
    try:
        start()
        STEPS.extend([
            (1500, at_start),
            (300, set_zero), (1500, look_zero),
            (300, set_three), (1500, look_three),
            (300, save_with_zero), (1500, look_saved),
            (300, import_and_merge), (1500, look_imported), (300, restore_view),
            (300, search),
        ])
        run_steps()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
        finish()


QtCore.QTimer.singleShot(3000, main)
