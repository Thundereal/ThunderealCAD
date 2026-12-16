"""A Python view provider is restored once, and its hooks reach the proxy that
is attached -- with ProgressiveLoad on as off.

With ProgressiveLoad on (the default), a view provider whose record names an
archive entry is restored at once (Gui::Document::restoreCapturedViewProvider)
and its record kept, to be replayed in the drain's phase three. The replay
read the whole record again: the Proxy too -- loads() a second time, a new
instance -- and every property read after it called onChanged() and
updateData() on that instance, which attach() never saw; the attached one was
put back after. CAM's Job and operations and Draft's working plane proxy
raised in those hooks on every open (occt's trace). The kept record carries
no Python proxy now.

A document with a CAM Job, a Custom operation and a Draft working plane
proxy, saved; every Python view provider class in it is wrapped -- its
loads()/__setstate__, attach, onChanged and updateData counted per instance --
and the document reopened with ProgressiveLoad off (the control, the eager
path upstream has), then on. Claims, for each class:
  - on, as many loads as off (a class can restore more instances than the
    objects it was found on: two for the clone's and the property bag's
    icon view providers, both ways);
  - each way, no hook reaches an instance attach() never ran on;
  - each way, after the drain each view object's Proxy is an attached
    instance.
"""
import os
import tempfile
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
DOC = "DeferredProxies"
STATS = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(s):
    end = time.monotonic() + s
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def class_name(cls):
    return "%s.%s" % (cls.__module__, cls.__name__)


def shim(cls):
    """Count, per instance, the restore hook, attach and the two others"""
    if cls.__dict__.get("_gt_shimmed"):
        return
    cls._gt_shimmed = True
    st = STATS.setdefault(class_name(cls), {})

    def wrap(meth):
        orig = getattr(cls, meth, None)
        if orig is None:
            return False

        def w(self, *a, **k):
            s = STATS[class_name(cls)]
            if meth in ("loads", "__setstate__"):
                s["loads"] = s.get("loads", 0) + 1
            elif meth == "attach":
                s.setdefault("attached", set()).add(id(self))
            else:
                if id(self) not in s.setdefault("attached", set()):
                    hooked = s.setdefault("hooked", {})
                    hooked[id(self)] = hooked.get(id(self), 0) + 1
            return orig(self, *a, **k)

        setattr(cls, meth, w)
        return True

    cls._gt_restore_hook = ("loads" if wrap("loads")
                            else "__setstate__" if wrap("__setstate__") else None)
    for meth in ("attach", "onChanged", "updateData"):
        wrap(meth)


def make():
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    FreeCADGui.activateWorkbench("CAMWorkbench")
    pump(0.5)
    from Path.Main.Gui import Job as PathJobGui
    import Path.Op.Custom as PathCustom
    import Path.Op.Gui.Base as PathOpGui
    import Path.Op.Gui.Custom as CustomGui
    job = PathJobGui.Create([box], openTaskPanel=False)
    op = PathCustom.Create("Custom", obj=None, parentJob=job)
    op.ViewObject.Proxy = PathOpGui.ViewProvider(op.ViewObject, CustomGui.Command.res)
    FreeCADGui.activateWorkbench("DraftWorkbench")
    pump(0.5)
    from draftmake.make_wpproxy import make_workingplaneproxy
    make_workingplaneproxy(FreeCAD.Placement())
    doc.recompute()
    pump(1.0)
    classes = {}
    for o in doc.Objects:
        proxy = getattr(o.ViewObject, "Proxy", None) if o.ViewObject else None
        if proxy is not None and hasattr(proxy, "__class__") and not isinstance(proxy, int):
            classes.setdefault(type(proxy), []).append(o.Name)
    note("INFO Python view provider classes: %s" % {class_name(c): n for c, n in classes.items()})
    path = os.path.join(tempfile.mkdtemp(prefix="fc-deferproxy-"), DOC + ".FCStd")
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)
    return path, classes


CONTROL = {}


def reopen(path, classes, progressive):
    how = "ProgressiveLoad %s" % ("on" if progressive else "off")
    RENDER.SetBool("ProgressiveLoad", progressive)
    STATS.clear()
    for cls in classes:
        STATS[class_name(cls)] = {}
        cls.__dict__.get("_gt_shimmed") or shim(cls)
    doc = FreeCAD.openDocument(path)
    while FreeCADGui.isBuildingVisuals():
        QtCore.QCoreApplication.processEvents()
    pump(2.0)
    for cls, names in classes.items():
        st = STATS.get(class_name(cls), {})
        attached = st.get("attached", set())
        hooked = st.get("hooked", {})
        never = {k: v for k, v in hooked.items() if k not in attached}
        live = [doc.getObject(n).ViewObject.Proxy for n in names]
        hook = getattr(cls, "_gt_restore_hook", None)
        note("INFO %s, %s: %d object(s); restore hook %s; loads %s; attached %d; "
             "hooks on instances never attached %s" % (
                 how, class_name(cls), len(names), hook,
                 st.get("loads", 0), len(attached), sum(never.values())))
        if not progressive:
            CONTROL[class_name(cls)] = st.get("loads", 0)
        elif hook:
            check("%s, %s: restored as often as with ProgressiveLoad off" % (how, class_name(cls)),
                  st.get("loads", 0) == CONTROL.get(class_name(cls)),
                  (st.get("loads", 0), CONTROL.get(class_name(cls))))
        check("%s, %s: no hook on an instance attach() never ran on" % (how, class_name(cls)),
              not never, sum(never.values()))
        check("%s, %s: each view object's Proxy is an attached instance" % (how, class_name(cls)),
              all(id(p) in attached for p in live), [id(p) in attached for p in live])
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)


def run():
    try:
        assert FreeCAD.getUserConfigDir().startswith(os.environ["FREECAD_USER_HOME"])
        path, classes = make()
        reopen(path, classes, False)
        reopen(path, classes, True)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    RENDER.RemBool("ProgressiveLoad")
    for n in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
