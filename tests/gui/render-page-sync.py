"""The Render page's Synchronize applies a change to the views it names.

Preferences > Display > Render engine, General: "Synchronize" (RenderParams
Sync), the Draw Styles page's four choices -- 0 None, 1 the active view, 2
every view of the active document (the default), 3 every view of every open
document. A 3D view carries a Render_* property of its own for each setting
on the page, which outranks the setting from then on: before this, a change
on the page reached only the documents made afterwards.

Through the real Preferences dialog, with views A1 (active) and A2 of
document A and B1 of document B. Claims:
  - a fresh profile: Synchronize shows "Apply to active document", nothing
    stored;
  - for each Synchronize 0-3: "Ambient occlusion" (a bool), "Sample radius"
    (a number) and "AO method" (an enumeration), each changed on the page,
    change on exactly the views the setting names -- for 0, none;
  - OK with nothing changed changes no view (the dialog writes every
    setting on OK; only a change is applied);
  - Synchronize alone changed applies every setting to the new scope, and
    leaves the views' shading model alone (Physically based shading is the
    view's ShadingType: it is applied when it is the setting changed, never
    with the rest);
  - a document made afterwards starts from the page's settings;
  - a synced value is in the file once the document is saved, and the
    document says it has changed.
INFO lines: what a change of "Physically based shading" itself does to a
matcap view, and whether the Draw Styles page puts its own settings back on
the active view when OK is pressed with nothing changed.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
VP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
SCOPES = {0: set(), 1: {"A1"}, 2: {"A1", "A2"}, 3: {"A1", "A2", "B1"}}
NAMES = {0: "None", 1: "active view", 2: "active document", 3: "all open documents"}
PROPS = ("Render_AO", "Render_AORadius", "Render_AOMethod")
METHODS = ("SSAO", "GTAO")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def wait(s):
    QTest.qWait(int(s * 1000))


def until(cond, bound=20.0):
    t = 0.0
    while not cond() and t < bound:
        wait(0.1)
        t += 0.1
    return cond()


def mdi():
    return FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)


def views_of(name):
    return FreeCADGui.getDocument(name).mdiViewsOfType("Gui::View3DInventor")


def all_views():
    out = {}
    for name in ("A", "B"):
        if name in FreeCAD.listDocuments():
            for v in views_of(name):
                out[v.TestTag] = v
    return out


def tag(view, t):
    if not hasattr(view, "TestTag"):
        view.addProperty("App::PropertyString", "TestTag")
    view.TestTag = t


def activate(t):
    """Make the view tagged t the active one. The main window first: after
    the dialog it may not have the focus back, and an MDI area in an
    inactive window does not tell FreeCAD a subwindow was activated."""
    mw = FreeCADGui.getMainWindow()
    for _ in range(3):
        mw.activateWindow()
        QtWidgets.QApplication.setActiveWindow(mw)
        wait(0.3)
        for w in mdi().subWindowList():
            mdi().setActiveSubWindow(w)
            wait(0.3)
            if getattr(FreeCADGui.activeView(), "TestTag", None) == t:
                return
    raise RuntimeError("cannot make %s the active view" % t)


def make(name):
    doc = FreeCAD.newDocument(name)
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    wait(1.5)
    return doc


def dialog():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.metaObject().className() == "Gui::Dialog::DlgPreferencesImp" and w.isVisible():
            return w
    return None


def pref(dlg, kind, entry):
    for w in dlg.findChildren(kind):
        if bytes(w.property("prefEntry") or b"") == entry.encode():
            return w
    raise RuntimeError("no %s on the preference pages" % entry)


def set_sync(dlg, mode):
    """Set the page's Synchronize; without one (the program before it) the
    claims go on, and show what the page did then."""
    try:
        pref(dlg, QtWidgets.QComboBox, "Sync").setCurrentIndex(mode)
    except RuntimeError:
        pass


def open_dialog():
    FreeCADGui.runCommand("Std_DlgPreferences")
    if not until(lambda: dialog() is not None):
        raise RuntimeError("the preferences dialog did not open")
    return dialog()


def close_dialog(dlg, button=QtWidgets.QDialogButtonBox.Ok):
    dlg.findChild(QtWidgets.QDialogButtonBox).button(button).click()
    if not until(lambda: dialog() is None):
        raise RuntimeError("the preferences dialog did not close")
    wait(1.0)


def prefs():
    return (RP.GetBool("AO", False), round(RP.GetFloat("AORadius", 0.0), 6),
            METHODS[RP.GetInt("AOMethod", 0)])


def read(views):
    return {t: (v.Render_AO, round(v.Render_AORadius, 6), v.Render_AOMethod)
            for t, v in views.items()}


def set_view(v, values):
    v.Render_AO, v.Render_AORadius, v.Render_AOMethod = values


def baseline():
    """Every view holds the page's values before a round."""
    for v in all_views().values():
        set_view(v, prefs())


def change_ao(dlg, radius):
    """Flip Ambient occlusion and AO method, give Sample radius a new value."""
    ao = pref(dlg, QtWidgets.QCheckBox, "AO")
    ao.setChecked(not ao.isChecked())
    pref(dlg, QtWidgets.QDoubleSpinBox, "AORadius").setValue(radius)
    method = pref(dlg, QtWidgets.QComboBox, "AOMethod")
    method.setCurrentIndex(1 - method.currentIndex())


def changed_on(before, after, i):
    return {t for t in after if after[t][i] != before[t][i]}


def detail(before, after, i):
    return ", ".join("%s %s->%s" % (t, before[t][i], after[t][i]) for t in sorted(after))


def round_(mode, radius):
    baseline()
    activate("A1")
    before = read(all_views())
    dlg = open_dialog()
    set_sync(dlg, mode)
    change_ao(dlg, radius)
    close_dialog(dlg)
    after = read(all_views())
    scope = SCOPES[mode]
    label = "Synchronize %d (%s)" % (mode, NAMES[mode])
    for i, what in enumerate(PROPS):
        changed = changed_on(before, after, i)
        check("%s: %s changed on exactly %s" % (label, what, sorted(scope) or "no view"),
              changed == scope, "changed on %s; %s" % (sorted(changed), detail(before, after, i)))


def plain_ok():
    """OK with nothing changed: the dialog writes every setting, and none of
    them may reach a view. A1 carries its own values, different from the
    page's, for the Render page and for the Draw Styles page."""
    baseline()
    own = (not prefs()[0], 9.5, METHODS[1 - METHODS.index(prefs()[2])])
    v = all_views()["A1"]
    set_view(v, own)
    ground = VP.GetBool("ShadowShowGround", True)
    v.RenderShadow_ShowGround = not ground
    activate("A1")
    before = read(all_views())
    close_dialog(open_dialog())
    after = read(all_views())
    check("OK with nothing changed on the page changes no view (Synchronize %d)"
          % RP.GetInt("Sync", 2), after == before,
          "; ".join(detail(before, after, i) for i in range(3)))
    v = all_views()["A1"]
    note("INFO Draw Styles: OK with nothing changed, Shadow Synchronize %d: A1's "
         "RenderShadow_ShowGround %s -> %s (the page's setting is %s)"
         % (VP.GetInt("ShadowSync", 1), not ground, v.RenderShadow_ShowGround, ground))


def scope_change():
    """Synchronize alone changed, to 1: every setting goes to A1, nothing
    else; A1's shading model stays what it is."""
    own = (not prefs()[0], 9.5, METHODS[1 - METHODS.index(prefs()[2])])
    for v in all_views().values():
        set_view(v, own)
    a1 = all_views()["A1"]
    a1.ShadingType = "Matcap"
    RP.SetBool("PBR", True)  # the page says Realistic; the view is matcap
    activate("A1")
    before = read(all_views())
    dlg = open_dialog()
    try:
        sync = pref(dlg, QtWidgets.QComboBox, "Sync")
    except RuntimeError:
        close_dialog(dlg)
        check("Synchronize alone changed: every setting goes to the new scope", False,
              "the page has no Synchronize")
        return 1
    start = sync.currentIndex()
    sync.setCurrentIndex(1 if start != 1 else 2)
    target = sync.currentIndex()
    close_dialog(dlg)
    after = read(all_views())
    page = prefs()
    scope = SCOPES[target]
    check("Synchronize alone changed (%d -> %d): every setting goes to %s, as the page has it"
          % (start, target, sorted(scope)),
          all(after[t] == page for t in scope)
          and all(after[t] == before[t] for t in after if t not in scope),
          "page %s; %s" % (page, "; ".join("%s %s->%s" % (t, before[t], after[t])
                                           for t in sorted(after))))
    a1 = all_views()["A1"]
    check("Synchronize alone changed leaves the active view's shading model alone",
          a1.ShadingType == "Matcap", "ShadingType %s, Physically based shading on the page"
          " %s" % (a1.ShadingType, RP.GetBool("PBR", False)))
    return target


def pbr_itself(mode):
    """What a change of Physically based shading itself does to a matcap
    view in scope: written off, the inactive model's bool, nothing; written
    on, it selects Realistic."""
    activate("A1")
    seen = []
    for on in (False, True):
        a1 = all_views()["A1"]
        a1.ShadingType = "Matcap"
        dlg = open_dialog()
        pref(dlg, QtWidgets.QCheckBox, "PBR").setChecked(on)
        close_dialog(dlg)
        seen.append("%s: Matcap -> %s" % ("on" if on else "off",
                                          all_views()["A1"].ShadingType))
    note("INFO Physically based shading changed on the page, Synchronize %d, A1 a matcap"
         " view: %s" % (mode, "; ".join(seen)))
    all_views()["A1"].ShadingType = "Classic"
    RP.SetBool("PBR", False)


def new_document():
    page = prefs()
    make("New")
    v = views_of("New")[0]
    got = (v.Render_AO, round(v.Render_AORadius, 6), v.Render_AOMethod)
    check("a document made afterwards starts from the page's settings", got == page,
          "page %s, new view %s" % (page, got))
    FreeCAD.closeDocument("New")
    wait(0.5)


def saved(path):
    baseline()
    doc = FreeCAD.getDocument("A")
    doc.saveAs(path)
    gdoc = FreeCADGui.getDocument("A")
    activate("A1")
    FreeCADGui.runCommand("Std_Save")  # the user's save: it clears Modified
    wait(1.0)
    clean = gdoc.Modified
    activate("A1")
    dlg = open_dialog()
    set_sync(dlg, 2)
    change_ao(dlg, 6.5)
    close_dialog(dlg)
    modified = FreeCADGui.getDocument("A").Modified
    synced = read(all_views())["A1"]
    check("a synced value marks the document changed", not clean and modified,
          "Modified after Std_Save %s, after the sync %s" % (clean, modified))
    activate("A1")
    FreeCADGui.runCommand("Std_Save")
    wait(1.0)
    FreeCAD.closeDocument("A")
    wait(0.5)
    FreeCAD.openDocument(path)
    wait(2.0)
    v = views_of("A")[0]
    got = (v.Render_AO, round(v.Render_AORadius, 6), v.Render_AOMethod)
    check("a synced value is in the file: saved, closed and reopened, the view reads it",
          got == synced, "synced %s, reopened %s" % (synced, got))


def run():
    try:
        stored = "Sync" in RP.GetInts()
        make("A")
        tag(FreeCADGui.activeView(), "A1")
        FreeCADGui.runCommand("Std_ViewCreate")
        wait(1.5)
        tag(FreeCADGui.activeView(), "A2")
        make("B")
        tag(FreeCADGui.activeView(), "B1")
        views = all_views()
        missing = [t for t, v in views.items() if not all(hasattr(v, p) for p in PROPS)]
        if not check("set up: views A1, A2, B1 carry the page's view properties",
                     sorted(views) == ["A1", "A2", "B1"] and not missing,
                     "views %s, missing on %s" % (sorted(views), missing)):
            return
        dlg = open_dialog()
        try:
            sync = pref(dlg, QtWidgets.QComboBox, "Sync")
            check("a fresh profile: Synchronize is 'Apply to active document', nothing stored",
                  sync.currentIndex() == 2 and not stored,
                  "index %d (%s), stored before %s" % (sync.currentIndex(),
                                                       sync.currentText(), stored))
        except RuntimeError:
            check("a fresh profile: Synchronize is 'Apply to active document', nothing stored",
                  False, "the page has no Synchronize")
        close_dialog(dlg, QtWidgets.QDialogButtonBox.Cancel)
        for mode, radius in ((0, 1.5), (1, 2.5), (2, 3.5), (3, 4.5)):
            round_(mode, radius)
        plain_ok()
        mode = scope_change()
        pbr_itself(mode)
        new_document()
        saved(os.path.join(OUT, "A.FCStd"))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
