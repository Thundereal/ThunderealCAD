# SPDX-License-Identifier: LGPL-2.1-or-later
"""Twelve 3D views open at once each draw their own model (register 709).

A user with several documents and split views can have many 3D views open,
and every one holds render targets from bgfx's pools: a view that cannot
get them falls back to Coin, and a pool that is too small shows as views
that look wrong. Three documents, six boxes each in a colour of its own
(red, green, blue); each document's tab plus three panes split from it
(Std_ViewCreate): twelve views. Claims:

  1. twelve 3D views are open;
  2. each view's frame (saveRenderDump) shows its own document's colour and
     none of the other two -- a colour counts where its channel is bright
     and the other two at most half of it, so the background gradient's
     navy is not read as the blue document -- and the renderer drew it: a
     view that fell back to Coin has no capture;
  3. bgfx's frame buffers in use stay under its limit, which is printed
     with the textures and views for the record.

The run follows the main loop (a step chain), never a nested
processEvents loop, so what Qt deletes later is deleted.
"""
import ctypes, json, os, re, traceback
import FreeCAD, FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = "User parameter:BaseApp/Preferences/View"
RENDER = VIEW + "/Render"
FreeCAD.ParamGet(VIEW).SetInt("RenderCache", 3)
for off in ("ShowAxisCross", "ShowNaviCube", "CornerCoordSystem", "ShowFPS"):
    FreeCAD.ParamGet(VIEW).SetBool(off, False)
COLOURS = {"DocRed": (1.0, 0.0, 0.0), "DocGreen": (0.0, 1.0, 0.0), "DocBlue": (0.0, 0.0, 1.0)}


def note(m):
    with open(RESULT, "a") as f:
        f.write(str(m) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def mdi():
    return FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)


def stats(v):
    """bgfx's pools, process-wide; empty where the view is not drawn by the
    renderer (its capture times out: a view that fell back to Coin)"""
    try:
        d = v.getRenderStats(wait=True)
    except Exception as e:
        return {"error": str(e)}
    return {k: d.get(k) for k in ("frameBuffers", "maxFrameBuffers", "textures", "maxTextures",
                                  "views", "maxViews")}


def share(img, rgb):
    """percent of sampled pixels in the given pure colour: its channel at
    least 140 and the other two at most half of it"""
    n = hit = 0
    want = rgb.index(1.0)
    for y in range(0, img.height(), 3):
        for x in range(0, img.width(), 3):
            c = QtGui.QColor(img.pixel(x, y))
            ch = (c.red(), c.green(), c.blue())
            n += 1
            if ch[want] >= 140 and all(ch[i] * 2 <= ch[want] for i in range(3) if i != want):
                hit += 1
    return 100.0 * hit / max(1, n)


def run():
    for name, rgb in COLOURS.items():
        doc = FreeCAD.newDocument(name)
        for i in range(6):
            b = doc.addObject("Part::Box", "Box")
            b.Placement.Base = FreeCAD.Vector((i % 3) * 15, (i // 3) * 15, 0)
        doc.recompute()
        for o in doc.Objects:
            o.ViewObject.ShapeColor = rgb
            o.ViewObject.LineColor = rgb
        yield 0.5
        for _ in range(3):
            FreeCADGui.runCommand("Std_ViewCreate")
            yield 0.6
    yield 1.0
    views = []
    for name in COLOURS:
        gdoc = FreeCADGui.getDocument(name)
        vs = gdoc.mdiViewsOfType("Gui::View3DInventor")
        views += [(name, v) for v in vs]
    check("1. twelve 3D views are open", len(views) == 12, len(views))
    first = views[0][1]
    note("INFO bgfx pools with 12 views, before the dumps: %s" % stats(first))
    blank = []
    for k, (name, v) in enumerate(views):
        # bring the view's tab forward so it is on screen, then dump it
        FreeCAD.setActiveDocument(name)
        FreeCADGui.setActiveDocument(name)
        yield 0.4
        v.fitAll()
        v.viewIsometric()
        yield 0.3
        path = os.path.join(OUT, "view%02d-%s.png" % (k, name))
        dumped = True
        try:
            v.saveRenderDump(path)
        except Exception as e:
            dumped = False
            note("INFO view %d %s: saveRenderDump raised %s" % (k, name, e))
        img = QtGui.QImage(path)
        side = {}
        try:
            with open(path + ".json") as f:
                side = json.load(f)
        except (OSError, ValueError):
            pass
        pct = share(img, COLOURS[name]) if not img.isNull() else -1
        others = max((share(img, c) for n2, c in COLOURS.items() if n2 != name), default=0) \
            if not img.isNull() else -1
        note("INFO view %d %s: %dx%d, own colour %.1f%%, other colours %.1f%%, device %r"
             % (k, name, img.width(), img.height(), pct, others, side.get("device", "")[:24]))
        if not dumped or img.isNull() or pct < 5.0 or others > 0.2:
            blank.append((k, name, pct, others))
    check("2. every view's frame shows its own document's model and no other",
          not blank, blank)
    st = stats(first)
    note("INFO bgfx pools with 12 views, after the dumps: %s" % st)
    check("3. the frame buffers in use are under bgfx's limit",
          st.get("frameBuffers") is not None and st["frameBuffers"] < st["maxFrameBuffers"], st)
    try:
        ctypes.CDLL(None).fflush(None)
    except Exception:
        pass
    try:
        log = open(os.path.join(OUT, "run.log"), errors="replace").read()
    except OSError:
        log = ""
    said = sorted(set(l.strip()[:160] for l in log.splitlines()
                      if re.search(r"(?i)frame ?buffer|too many|exhaust|view budget|does not fit|"
                                   r"handle alloc|BX_ASSERT|createFrameBuffer", l)))
    note("INFO log lines about frame buffers / budgets: %s" % said[:10])
    for name in COLOURS:
        FreeCAD.closeDocument(name)


def main():
    gen = run()

    def step():
        try:
            d = next(gen)
        except StopIteration:
            finish()
            return
        except Exception:
            note("FAIL exception: " + traceback.format_exc().replace("\n", " | "))
            finish()
            return
        QtCore.QTimer.singleShot(int(max(0.0, d) * 1000), step)
    step()


def finish():
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
