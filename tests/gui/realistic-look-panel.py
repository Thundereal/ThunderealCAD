"""The shading panel and the look of the realistic shading (1655).

The look sets what the panel shows, so the panel follows when the model is
chosen in it. It names what stands for a part without a material, by the
switch for it, has one for the edge lines, and the way back to the whole look.

Claims:
  - both switches and the button are there; in Classic the button and the
    material's switch are grey, the edge lines on;
  - Realistic chosen in the panel: what it shows is what the view has;
  - a switch writes the view and the preference, as the others there do;
  - the button brings the whole look back, whatever the preferences say, and
    leaves those alone;
  - Classic chosen again shows the ordinary settings.
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PREF = App.ParamGet("User parameter:BaseApp/Preferences/View/Render")


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return good


def turn(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def panel():
    """The menu as it is when shown"""
    menu = Gui.getMainWindow().findChild(QtWidgets.QMenu, "DisplayStyleMenu")
    menu.aboutToShow.emit()
    turn(0.2)
    return menu


def box(menu, name):
    found = menu.findChild(QtWidgets.QCheckBox, name)
    if found is None:
        found = [b for b in menu.findChildren(QtWidgets.QCheckBox) if b.text() == name][0]
    return found


def model_combo(menu):
    for combo in menu.findChildren(QtWidgets.QComboBox):
        if combo.findText("Realistic") >= 0 and combo.findText("Matcap") >= 0:
            return combo
    raise RuntimeError("no list of shading models")


SHOWN = (
    ("edgeLines", "Render_EdgeLines"),
    ("plainPartLook", "Render_PlainPartLook"),
    ("Ambient occlusion", "Render_AO"),
    ("Shadows", "Render_Light"),
)


def same(menu, view):
    return {p: (box(menu, n).isChecked(), getattr(view, p)) for n, p in SHOWN}


def agree(got):
    return all(a == b for a, b in got.values())


def run():
    doc = App.newDocument("Panel")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    view = Gui.ActiveDocument.ActiveView
    menu = panel()
    edges = menu.findChild(QtWidgets.QCheckBox, "edgeLines")
    plain = menu.findChild(QtWidgets.QCheckBox, "plainPartLook")
    button = menu.findChild(QtWidgets.QPushButton, "standardRealisticLook")
    if not check("the switches and the button are there", edges and plain and button):
        return
    check("the switch names the materials", "aluminium" in plain.text() and "plastic" in plain.text())
    check("Classic: edge lines on", edges.isChecked() and edges.isEnabled())
    check("Classic: the other two are grey", not plain.isEnabled() and not button.isEnabled())

    combo = model_combo(menu)
    combo.setCurrentIndex(combo.findText("Realistic"))
    turn(0.3)
    got = same(menu, view)
    check("Realistic chosen: the panel shows what the view has", agree(got), got)
    check("which is the look", not edges.isChecked() and plain.isChecked(), got)
    check("the other two are live", plain.isEnabled() and button.isEnabled())
    menu.grab().save(os.path.join(OUT, "realistic.png"))

    edges.setChecked(True)
    plain.setChecked(False)
    box(menu, "Ambient occlusion").setChecked(False)
    turn(0.2)
    got = same(menu, view)
    check(
        "the switches write the view",
        view.Render_EdgeLines and not view.Render_PlainPartLook and not view.Render_AO,
        got,
    )
    PREF.SetFloat("PBREnvIntensity", 0.9)
    before = sorted(PREF.GetContents() or [])
    button.click()
    turn(0.3)
    got = same(menu, view)
    check("the button brings the look back", not view.Render_EdgeLines and view.Render_AO
          and view.Render_PlainPartLook and abs(view.Render_PBREnvIntensity - 0.6) < 1e-6,
          (got, view.Render_PBREnvIntensity))
    check("and the panel shows it", agree(got), got)
    check("the preferences are as they were", sorted(PREF.GetContents() or []) == before)

    combo.setCurrentIndex(combo.findText("Classic"))
    turn(0.3)
    got = same(menu, view)
    check("Classic again: the panel shows what the view has", agree(got), got)
    check("with edge lines, without the look", edges.isChecked() and not view.Render_AO, got)
    menu.grab().save(os.path.join(OUT, "classic.png"))


def main():
    try:
        run()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
