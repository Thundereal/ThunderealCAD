"""The Render engine page says what draws the 3D views, and so does Python.

"Renderer type" on Default does not say which backend it stands for, and a
backend that did not start is silently replaced by another (register 838).
The page's "In use: ..." and getRenderInfo() are one answer: read here from
both, and held against each other.

Claims:
  - with no document open getRenderInfo() is None, and the page says that a
    3D view has to be open;
  - with a 3D view drawn: the dict has the keys type, backend, adapter,
    device and fellBack; on Default the backend is one the page lists, on a
    named device; the program's getRenderInfo() is the view's; the page names
    the same backend, adapter and reason, in one line for two views alike;
  - the adapter is the graphics card's name as people know it: no vendor
    numbers, bus or driver version. Those are in the device line, which the
    page has in the text's tool tip;
  - with a spreadsheet as the active view it is None, and no view is
    activated by asking;
  - every other backend this build has, picked and applied: the dict and the
    page have it within a moment, the dialog still open, and all of them name
    their adapter; and Default picked after it has its own backend back;
  - Legacy applied: no backend, no fallback; the page says the engine is off;
  - a stored name this build has not: the backend is as on Default, and
    fellBack and the page name what is missing; the report view says it once;
  - macOS (register 951): the page offers no OpenGL, which cannot run the
    engine there; one that is stored is such a name, with Default for the
    page's choice, not an empty one. (OpenGL picked there turned the engine
    off, for Default and Metal too, until the program was restarted.)

Windows has Direct3D 12 and Vulkan too with FC_BGFX_D3D12=1 and
FC_BGFX_VULKAN=1; FC_BGFX_D3D11=0 with the latter makes Vulkan the default,
which falls back to OpenGL there, for a real reason.

A picture of the page is kept (page-*.png), for the eye.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
KEYS = ["adapter", "backend", "device", "fellBack", "type"]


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


def dialog():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.metaObject().className() == "Gui::Dialog::DlgPreferencesImp" and w.isVisible():
            return w
    return None


class Page:
    """The Render engine page, shown in the preferences dialog"""

    def __init__(self):
        FreeCADGui.runCommand("Std_DlgPreferences")
        if not until(lambda: dialog() is not None):
            raise RuntimeError("the preferences dialog did not open")
        self.dlg = dialog()
        self.type = None
        for w in self.dlg.findChildren(QtWidgets.QComboBox):
            if (bytes(w.property("prefEntry") or b"") == b"Type"
                    and bytes(w.property("prefPath") or b"") == b"View/Render"):
                self.type = w
        if self.type is None:
            raise RuntimeError("no Renderer type on the preference pages")
        self.label = self.dlg.findChild(QtWidgets.QLabel, "labelInUse")
        # the page on top, in whatever holds it
        w = self.type
        while w is not self.dlg and w.parentWidget() is not None:
            up = w.parentWidget()
            if isinstance(up, QtWidgets.QStackedWidget):
                up.setCurrentWidget(w)
            w = up
        until(self.type.isVisible, 5)

    def text(self):
        return self.label.text() if self.label is not None else ""

    def tip(self):
        doc = QtGui.QTextDocument()
        doc.setHtml(self.label.toolTip() if self.label is not None else "")
        return doc.toPlainText()

    def types(self):
        """The names the setting takes, which the items carry as bytes"""
        data = [self.type.itemData(i) for i in range(self.type.count())]
        return [d if isinstance(d, str) else bytes(d).decode() for d in data]

    def apply(self, name):
        self.type.setCurrentIndex(self.types().index(name))
        self.dlg.findChild(QtWidgets.QDialogButtonBox).button(
            QtWidgets.QDialogButtonBox.Apply).click()

    def picture(self, name):
        wait(0.3)
        self.dlg.grab().save(os.path.join(OUT, "page-%s.png" % name))

    def close(self):
        # not Cancel: that asks first when a page wrote a setting of its own
        # accord meanwhile (the Addon Manager's git), and waits
        self.dlg.close()
        until(lambda: dialog() is None)
        wait(0.5)


def view():
    return FreeCADGui.getDocument("RenderInfo").mdiViewsOfType("Gui::View3DInventor")[0]


def agrees(page, info):
    """The page's text has what the dict has, and its tool tip the device"""
    text = page.text()
    return (info["backend"] is not None and info["backend"] in text
            and bool(info.get("adapter")) and info["adapter"] in text
            and info["device"] in page.tip()
            and (info["fellBack"] is False
                 or (info["fellBack"].split(" (")[0] in text
                     and info["fellBack"] in page.tip())))


def short(name):
    """An adapter's name and nothing of its bus, numbers or driver"""
    return bool(name) and not any(
        s in name for s in ("vendor 0x", "/PCIe", "/SSE2", " / ", "LLVM", "DRM"))


def no_view():
    check("no document open: getRenderInfo() is None", FreeCADGui.getRenderInfo() is None,
          FreeCADGui.getRenderInfo())
    page = Page()
    check("no document open: the page asks for a 3D view",
          "once a 3D view is open" in page.text(), page.text())
    check("and still none is open", not FreeCAD.listDocuments())
    page.picture("no-view")
    page.close()


def drawn():
    doc = FreeCAD.newDocument("RenderInfo")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    wait(1.5)
    view().waitFrameComplete()
    info = view().getRenderInfo()
    note("INFO on Default: %s" % info)
    check("the dict's keys", sorted(info) == KEYS, sorted(info))
    check("the program's getRenderInfo() is the active view's",
          FreeCADGui.getRenderInfo() == info, FreeCADGui.getRenderInfo())
    FreeCADGui.runCommand("Std_ViewCreate")
    wait(1.5)
    page = Page()
    names = page.types()
    check("on Default: a backend the page lists, on a named device",
          info["type"] == "Default" and info["backend"] in names and info["device"],
          "%s of %s" % (info["backend"], names))
    check("on Default: a reason only if there is one",
          info["fellBack"] is False or (isinstance(info["fellBack"], str) and info["fellBack"]),
          info["fellBack"])
    check("on Default: the adapter by its short name", short(info.get("adapter")),
          info.get("adapter"))
    until(lambda: agrees(page, info), 5)
    check("the page says the same, the full device in its tool tip", agrees(page, info),
          (page.text(), page.tip()))
    check("the page's text has no vendor numbers, and no engine's talk of frames and GL",
          "vendor 0x" not in page.text() and "frame" not in page.text(), page.text())
    check("two views alike are one line",
          len(view_list()) == 2 and page.text().count("In use") == 1, page.text())
    page.picture("default")
    return page, info


def view_list():
    return FreeCADGui.getDocument("RenderInfo").mdiViewsOfType("Gui::View3DInventor")


def picked(page, default):
    names = page.types()
    others = [n for n in names[2:] if n != default["backend"]]
    if not others:
        note("INFO this build has one backend: no other to pick")
        return
    for other in others:
        page.apply(other)
        until(lambda: view().getRenderInfo()["backend"] is not None
              and agrees(page, view().getRenderInfo()), 20)
        info = view().getRenderInfo()
        note("INFO on %s: %s" % (other, info))
        check("%s applied: the dict has it" % other,
              info["type"] == other and info["backend"]
              and (info["backend"] == other) == (info["fellBack"] is False), info)
        check("%s applied: the adapter by its short name" % other, short(info.get("adapter")),
              info.get("adapter"))
        check("%s applied: the page has it, the dialog still open" % other,
              dialog() is not None and agrees(page, info), page.text())
        page.picture("picked-" + other.split(" - ")[-1].replace(" ", ""))
        page.apply("Default")
        until(lambda: view().getRenderInfo()["backend"] == default["backend"], 20)
        info = view().getRenderInfo()
        check("Default again after %s: its own backend is back" % other, info == default, info)


def legacy(page):
    page.apply("Legacy")
    until(lambda: "engine is off" in page.text(), 10)
    info = view().getRenderInfo()
    check("Legacy: no backend, no device, no fallback",
          info == {"type": "Legacy", "backend": None, "adapter": "", "device": "",
                   "fellBack": False}, info)
    check("Legacy: the page says the render engine is off", "engine is off" in page.text(),
          page.text())
    page.picture("legacy")


said = []


def heard(_notifier, msg, _level):
    if "is not available here" in msg:
        said.append(msg.strip())


def unknown(page, default):
    FreeCAD.Console.AttachObserver(heard)
    RP.SetString("Type", "no such backend")
    until(lambda: view().getRenderInfo()["backend"] is not None
          and agrees(page, view().getRenderInfo()), 20)
    info = view().getRenderInfo()
    check("a name this build has not: the backend of Default, and the reason",
          info["type"] == "no such backend" and info["backend"] == default["backend"]
          and "no such backend" in str(info["fellBack"]), info)
    check("a name this build has not: the page says so", agrees(page, info), page.text())
    check("a name this build has not: the report view says so once, with two views open",
          len(said) == 1 and "no such backend" in said[0], said)
    page.picture("unknown")
    RP.RemString("Type")


def mac_opengl(page, default):
    """The page `page` closed, one of its own with OpenGL stored"""
    if sys.platform != "darwin":
        page.close()
        return
    check("macOS: the page offers no OpenGL", "bgfx - OpenGL" not in page.types(), page.types())
    page.close()
    del said[:]
    RP.SetString("Type", "bgfx - OpenGL")
    until(lambda: view().getRenderInfo()["backend"] is not None, 20)
    info = view().getRenderInfo()
    check("macOS, OpenGL stored: the backend of Default, and the reason",
          info["backend"] == default["backend"] and "bgfx - OpenGL" in str(info["fellBack"]), info)
    check("macOS, OpenGL stored: said once", len(said) == 1 and "bgfx - OpenGL" in said[0], said)
    page = Page()
    until(lambda: agrees(page, info), 5)
    check("macOS, OpenGL stored: the page has Default for its choice, not an empty one",
          page.type.currentIndex() == 0 and page.type.currentText(), page.type.currentText())
    check("macOS, OpenGL stored: the page says why", agrees(page, info), page.text())
    page.picture("opengl-stored")
    page.close()
    RP.RemString("Type")


def spreadsheet():
    doc = FreeCAD.ActiveDocument
    sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
    doc.recompute()
    sheet.ViewObject.showSheetMdi()
    area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)

    def on_top():
        # in the container every view is in (Gui::ViewArea)
        top = area.activeSubWindow()
        return top is not None and any(
            w.metaObject().className() == "SpreadsheetGui::SheetView" and w.isVisible()
            for w in top.findChildren(QtWidgets.QWidget))

    until(on_top, 10)
    top = area.activeSubWindow()
    count = len(area.subWindowList())
    if not check("set up: the spreadsheet is the active view", on_top()):
        return
    check("a spreadsheet active: getRenderInfo() is None", FreeCADGui.getRenderInfo() is None,
          FreeCADGui.getRenderInfo())
    wait(0.3)
    check("and it is still the active view, no view was opened",
          area.activeSubWindow() is top and len(area.subWindowList()) == count)


def run():
    try:
        no_view()
        page, default = drawn()
        picked(page, default)
        legacy(page)
        unknown(page, default)
        mac_opengl(page, default)
        spreadsheet()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        RP.RemString("Type")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
