"""The Draw Styles page's Shadow "Synchronize" reaches the views it names.

Preferences > Display > Draw Styles, Shadow section: "Synchronize" (the
ShadowSync preference) applies a changed Shadow setting to the open views
-- 0 None, 1 the active view (the default), 2 every view of the active
document, 3 every view of every open document. It wrote Shadow_* view
properties, and since the Shadow draw style was retired (1175430921) the
views have none: the ground and the shadow map's settings are
RenderShadow_* properties now. The sync reached nothing, whatever it said.
The Hidden Lines section's sync (HiddenLine_* properties, still there) is
the control: the same mechanism, working.

Through the real Preferences dialog, with views A1 (active) and A2 of
document A and B1 of document B, for each Synchronize setting 0-3, set in
both sections: the Shadow section's "Show ground" (a bool, ->
RenderShadow_ShowGround) and "Ground scale" (a number, ->
RenderShadow_GroundSizeScale, a name the rename changed) are flipped or
given a new value, and the Hidden Lines section's "Shaded" flipped; OK.
Claims, per setting: each of the three changed on exactly the views the
setting names, and on no other. Every view starts the round holding the
preference's value, so a change is the sync's.

Then, a view's own values against an OK that changes none of them: the
dialog's OK writes every setting of every page, and the sections applied
the whole of themselves to the views in scope on any OK. Claims: A1's own
Show ground, Ground scale and Shaded stay through an OK with nothing
changed, and through one that changes only the Render engine page's
Exposure; both sections' Synchronize changed alone put their settings, as
the page has them, on exactly the new scope.

The Shadow section has no enumeration left (DisplayMode went with the draw
style). An INFO line says whether a synced value marks the document
modified, and whether it is in the file once the document is saved.

First, the dead light controls: "Use spot light", "Light color" and "Light
intensity" (ShadowSpotLight, ShadowLightColor, ShadowLightIntensity) set
nothing since the rename -- the light is the Render page's -- and are gone.
Claim: no control in the dialog carries one of the three, while the Shadow
ground colour is there twice (this page and View Colors), so both pages
were looked at.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
SCOPES = {0: set(), 1: {"A1"}, 2: {"A1", "A2"}, 3: {"A1", "A2", "B1"}}
NAMES = {0: "None", 1: "active view", 2: "active document", 3: "all open documents"}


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


def all_views():
    out = {}
    for name in ("A", "B"):
        if name in FreeCAD.listDocuments():
            for v in FreeCADGui.getDocument(name).mdiViewsOfType("Gui::View3DInventor"):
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
                return True
    note("NOTE cannot activate %s: active view %s, subwindows %s" % (
        t, getattr(FreeCADGui.activeView(), "TestTag", None),
        [w.windowTitle() for w in mdi().subWindowList()]))
    return False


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
    raise RuntimeError("no %s on the Draw Styles page" % entry)


def read(views):
    return {t: (v.RenderShadow_ShowGround, round(v.RenderShadow_GroundSizeScale, 6),
                v.HiddenLine_Shaded) for t, v in views.items()}


def preferences(mode, scale, control=True):
    """Open Preferences, set both Synchronize combos to mode, flip Show ground
    (and Shaded, with control), give Ground scale a new value, OK."""
    FreeCADGui.runCommand("Std_DlgPreferences")
    if not until(lambda: dialog() is not None):
        raise RuntimeError("the preferences dialog did not open")
    dlg = dialog()
    pref(dlg, QtWidgets.QComboBox, "ShadowSync").setCurrentIndex(mode)
    pref(dlg, QtWidgets.QComboBox, "HiddenLineSync").setCurrentIndex(mode)
    ground = pref(dlg, QtWidgets.QCheckBox, "ShadowShowGround")
    ground.setChecked(not ground.isChecked())
    pref(dlg, QtWidgets.QDoubleSpinBox, "ShadowGroundScale").setValue(scale)
    if control:
        shaded = pref(dlg, QtWidgets.QCheckBox, "HiddenLineShaded")
        shaded.setChecked(not shaded.isChecked())
    dlg.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok).click()
    if not until(lambda: dialog() is None):
        raise RuntimeError("the preferences dialog did not close")
    wait(1.0)


def no_dead_light():
    FreeCADGui.runCommand("Std_DlgPreferences")
    if not until(lambda: dialog() is not None):
        raise RuntimeError("the preferences dialog did not open")
    dlg = dialog()
    entries = [bytes(w.property("prefEntry") or b"").decode()
               for w in dlg.findChildren(QtWidgets.QWidget)]
    dead = dict((name, entries.count(name))
                for name in ("ShadowSpotLight", "ShadowLightColor", "ShadowLightIntensity"))
    check("the dead light controls are gone from Draw Styles and View Colors",
          not any(dead.values()) and entries.count("ShadowGroundColor") == 2,
          "%s; ShadowGroundColor x%d" % (dead, entries.count("ShadowGroundColor")))
    dlg.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Cancel).click()
    if not until(lambda: dialog() is None):
        raise RuntimeError("the preferences dialog did not close")


def baseline(views):
    """Every view holds the preference's value before a round."""
    for v in views.values():
        v.RenderShadow_ShowGround = VP.GetBool("ShadowShowGround", True)
        v.RenderShadow_GroundSizeScale = VP.GetFloat("ShadowGroundScale", 2.0)
        v.HiddenLine_Shaded = VP.GetBool("HiddenLineShaded", False)


def round_(mode, scale):
    views = all_views()
    baseline(views)
    if not activate("A1"):
        raise RuntimeError("cannot make A1 the active view")
    before = read(views)
    preferences(mode, scale)
    after = read(all_views())
    scope = SCOPES[mode]
    label = "Synchronize %d (%s)" % (mode, NAMES[mode])
    for i, what in enumerate(("RenderShadow_ShowGround", "RenderShadow_GroundSizeScale",
                              "HiddenLine_Shaded (the control)")):
        changed = {t for t in after if after[t][i] != before[t][i]}
        check("%s: %s changed on exactly %s" % (label, what, sorted(scope) or "no view"),
              changed == scope,
              "changed on %s; %s" % (sorted(changed),
                                     ", ".join("%s %s->%s" % (t, before[t][i], after[t][i])
                                               for t in sorted(after))))
    return after


def ok_with(change=None):
    """Open Preferences, make the change (a function of the dialog) if any,
    OK."""
    FreeCADGui.runCommand("Std_DlgPreferences")
    if not until(lambda: dialog() is not None):
        raise RuntimeError("the preferences dialog did not open")
    dlg = dialog()
    if change:
        change(dlg)
    dlg.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok).click()
    if not until(lambda: dialog() is None):
        raise RuntimeError("the preferences dialog did not close")
    wait(1.0)


def own_values():
    """A view's own Shadow and Hidden Line values survive an OK that does
    not change them. The dialog's OK writes every setting of every page,
    and the parameter observer hears each write: the sections applied the
    whole of themselves to the views in scope on any OK. And a section's
    Synchronize changed alone applies all its settings to the new scope."""
    ground, shaded = VP.GetBool("ShadowShowGround", True), VP.GetBool("HiddenLineShaded", False)
    page = (ground, round(VP.GetFloat("ShadowGroundScale", 2.0), 6), shaded)
    own = (not ground, 9.5, not shaded)

    def give_own(tags):
        for t in tags:
            v = all_views()[t]
            v.RenderShadow_ShowGround, v.RenderShadow_GroundSizeScale, v.HiddenLine_Shaded = own

    def exposure(dlg):
        spin = pref(dlg, QtWidgets.QDoubleSpinBox, "Exposure")
        spin.setValue(spin.value() + 0.25)

    mode = VP.GetInt("ShadowSync", 1)
    for how, change in (("an OK with nothing changed", None),
                        ("an OK that changes only the Render engine page's Exposure",
                         exposure)):
        baseline(all_views())
        give_own(["A1"])
        activate("A1")
        ok_with(change)
        got = read(all_views())["A1"]
        check("A1's own Show ground, Ground scale and Shaded stay through %s (Synchronize %d)"
              % (how, mode), got == own, "own %s, after %s, the page's %s" % (own, got, page))

    give_own(["A1", "A2", "B1"])
    activate("A1")
    target = 1 if mode != 1 else 2

    def scope(dlg):
        pref(dlg, QtWidgets.QComboBox, "ShadowSync").setCurrentIndex(target)
        pref(dlg, QtWidgets.QComboBox, "HiddenLineSync").setCurrentIndex(target)

    ok_with(scope)
    after = read(all_views())
    check("both sections' Synchronize alone changed (%d -> %d): their settings go to %s, as"
          " the page has them, and nowhere else" % (mode, target, sorted(SCOPES[target])),
          all(after[t] == page for t in SCOPES[target])
          and all(after[t] == own for t in after if t not in SCOPES[target]),
          "page %s, own %s; %s" % (page, own, ", ".join("%s %s" % (t, after[t])
                                                        for t in sorted(after))))


def saved_state(path):
    """Risk (c): does a synced value mark the document modified, and is it
    in the file once the document is saved?"""
    baseline(all_views())
    doc = FreeCAD.getDocument("A")
    doc.saveAs(path)
    gdoc = FreeCADGui.getDocument("A")
    # App's save() leaves the GUI document's flag alone; Std_Save is the
    # user's save, and clears it.
    if not activate("A1"):
        raise RuntimeError("cannot make A1 the active view")
    FreeCADGui.runCommand("Std_Save")
    wait(1.0)
    before = gdoc.Modified
    if not activate("A1"):
        raise RuntimeError("cannot make A1 the active view")
    preferences(2, 7.5, control=False)  # the Shadow settings alone
    modified = FreeCADGui.getDocument("A").Modified
    synced = read(all_views())["A1"][:2]
    if not activate("A1"):
        raise RuntimeError("cannot make A1 the active view")
    FreeCADGui.runCommand("Std_Save")
    wait(1.0)
    FreeCAD.closeDocument("A")
    wait(0.5)
    FreeCAD.openDocument(path)
    wait(2.0)
    v = FreeCADGui.getDocument("A").mdiViewsOfType("Gui::View3DInventor")[0]
    got = (v.RenderShadow_ShowGround, round(v.RenderShadow_GroundSizeScale, 6))
    note("INFO a synced value and the file: document A modified before the sync %s, after it"
         " %s; A1 synced to %s, and after save and reopen its view reads %s"
         % (before, modified, synced, got))


def run():
    try:
        no_dead_light()
        make("A")
        tag(FreeCADGui.activeView(), "A1")
        FreeCADGui.runCommand("Std_ViewCreate")
        wait(1.5)
        tag(FreeCADGui.activeView(), "A2")
        make("B")
        tag(FreeCADGui.activeView(), "B1")
        # HiddenLine_* exist on a view once it has drawn in Hidden Line
        for t in ("A1", "A2", "B1"):
            if not activate(t):
                raise RuntimeError("cannot activate %s" % t)
            FreeCADGui.runCommand("Std_DrawStyleHiddenLine")
            wait(0.8)
        views = all_views()
        missing = [t for t, v in views.items()
                   if not all(hasattr(v, p) for p in ("RenderShadow_ShowGround",
                                                      "RenderShadow_GroundSizeScale",
                                                      "HiddenLine_Shaded"))]
        if not check("set up: views A1, A2, B1 carry the three properties",
                     sorted(views) == ["A1", "A2", "B1"] and not missing,
                     "views %s, missing on %s" % (sorted(views), missing)):
            return
        for mode, scale in ((0, 2.5), (1, 3.5), (2, 4.5), (3, 5.5)):
            round_(mode, scale)
        own_values()
        saved_state(os.path.join(OUT, "A.FCStd"))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
