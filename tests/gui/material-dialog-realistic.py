"""The Material properties dialog in a Realistic view (1665).

A Realistic view draws a part with a metalness and a roughness, whatever model
its appearance is kept in. So the dialog shows those there, and the part is
changed over to them with the first value that is changed, not before.

Claims:
  - in a Classic view the dialog shows the Phong fields, as it always did;
  - in a Realistic one it shows the PBR fields, with what the part is drawn
    with: the stand-in look of a part without a material, a metal for Steel,
    the plastic that Steel is where the view does not read metal out of it,
    and what the object itself states;
  - opened and closed, the appearance is the same, and no step to undo;
  - the first value that is changed changes the part over, and the rest stays
    what it was drawn with;
  - that is one step: one Undo brings the appearance back; Cancel does too and
    leaves no step;
  - faces with looks of their own keep them, and the dialog says so in a line;
    with one look it does not. What it shows and changes is the part's look,
    so the faces that wear it follow, whichever face comes first;
  - a face given Steel, and held by its name, stays a metal, in a file too, and
    links to the part, one of them in an assembly, keep the colours they have;
  - for a face's look in Element colors the fields go by the view as well, and
    a change there changes the whole part over.
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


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


def dialogs(name):
    return [w for w in QtWidgets.QApplication.topLevelWidgets()
            if w.objectName() == name and w.isVisible()]


def in_dialog(press, what, accept=True):
    """press() opens the dialog, which runs its own loop: what(dialog) in it, then
    OK or Cancel. What what() gave, or the error it ended in."""
    answer = {}
    started = time.monotonic()

    def look():
        found = dialogs("Gui__Dialog__DlgMaterialProperties")
        if not found:
            if time.monotonic() - started < 15:
                QtCore.QTimer.singleShot(50, look)
                return
            other = QtWidgets.QApplication.activeModalWidget()
            answer["error"] = "another window instead: %s" % other
            if other is not None:
                other.close()
            return
        try:
            answer["is"] = what(found[0])
        except Exception:
            answer["error"] = traceback.format_exc()
        finally:
            (found[0].accept if accept else found[0].reject)()

    QtCore.QTimer.singleShot(50, look)
    press()
    turn(0.3)
    if "is" not in answer:
        raise RuntimeError(answer.get("error", "the dialog did not open"))
    return answer["is"]


def appearance_button():
    """The button of the Display properties panel, the panel opened if need be"""
    def find():
        return [b for b in Gui.getMainWindow().findChildren(QtWidgets.QPushButton)
                if b.objectName() == "buttonCustomAppearance" and b.isVisible()]
    if not find():
        Gui.runCommand("Std_SetAppearance")
        turn(0.5)
    return find()[0]


def edit(part, what, accept=True):
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(part)
    turn(0.2)
    return in_dialog(appearance_button().click, what, accept)


def shown(dialog):
    """Which fields there are, and the numbers in them"""
    def spin(name):
        box = dialog.findChild(QtWidgets.QSpinBox, name)
        return box.value() / 100 if box.isVisible() else None
    line = dialog.findChild(QtWidgets.QLabel, "differentLooks")
    return {"metallic": spin("metallic"), "roughness": spin("roughness"),
            "shininess": spin("shininess"),
            "model": dialog.findChild(QtWidgets.QComboBox, "shadingModel").currentIndex(),
            "color": tuple(dialog.findChild(QtWidgets.QPushButton, "diffuseColor")
                           .property("color").getRgb()[:3]),
            "line": line.text() if line is not None and line.isVisible() else ""}


def set_roughness(dialog):
    before = shown(dialog)
    dialog.findChild(QtWidgets.QSpinBox, "roughness").setValue(77)
    return before


def look(part, face=0):
    m = part.ViewObject.ShapeAppearance[face]
    return (m.PBR, round(m.Metallic, 2), round(m.Roughness, 2),
            tuple(round(c, 2) for c in m.DiffuseColor[:3]))


def content(part):
    return [(m.PBR, m.DiffuseColor, m.SpecularColor, m.AmbientColor, m.EmissiveColor, m.Shininess)
            for m in part.ViewObject.ShapeAppearance]


def near(value, wanted, off=0.011):
    return value is not None and abs(value - wanted) <= off


def drawn_roughness(shiny):
    """A shininess as the view reads it, over the full range (Shininess mapping)"""
    return (2 / (128 * shiny / (1 - shiny) + 2)) ** 0.25


def copies(part, count=6):
    """A list to change and assign: an entry read from the appearance writes back to it"""
    made = []
    for _ in range(count):
        m, its = App.Material(), part.ViewObject.ShapeAppearance[0]
        for name in ("AmbientColor", "DiffuseColor", "SpecularColor", "EmissiveColor",
                     "Shininess", "Transparency"):
            setattr(m, name, getattr(its, name))
        made.append(m)
    return made


def box(doc, name, x, color=None, material=None):
    part = doc.addObject("Part::Box", name)
    part.Placement.Base = App.Vector(x, 0, 0)
    doc.recompute()
    if material:
        m = App.Material()
        m.set(material)
        part.ViewObject.ShapeAppearance = (m,)
    if color:
        part.ViewObject.ShapeColor = color
    return part


def run():
    doc = App.newDocument("Dialog")
    doc.UndoMode = 1
    view = Gui.ActiveDocument.ActiveView
    grey = box(doc, "Grey", 0, (0.8, 0.8, 0.8))
    red = box(doc, "Red", 20, (0.8, 0.1, 0.1))
    steel = box(doc, "Steel", 40, None, "Steel")
    stated = box(doc, "Stated", 60, (0.8, 0.8, 0.8))
    for name, value in (("Render_Metallic", 0.3), ("Render_Roughness", 0.6)):
        stated.ViewObject.addProperty("App::PropertyFloat", name, "Render")
        setattr(stated.ViewObject, name, value)
    faces = box(doc, "Faces", 80, (0.8, 0.8, 0.8))
    looks = copies(faces)
    looks[2].DiffuseColor = (0.1, 0.1, 0.9)
    looks[3].Shininess = 0.9
    faces.ViewObject.ShapeAppearance = looks
    # the first face painted: what it wears is not the part's look
    first = box(doc, "First", 100, (0.8, 0.8, 0.8))
    plain = first.ViewObject.ShapeAppearance[0].Shininess
    looks = copies(first)
    looks[0].DiffuseColor = (0.1, 0.6, 0.1)
    looks[0].Shininess = 0.9
    first.ViewObject.ShapeAppearance = looks
    # a face with a name, given Steel in Element colors: held by the name
    block, tool = box(doc, "Block", 120), box(doc, "Tool", 125)
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base, cut.Tool = block, tool
    doc.recompute()
    metal = App.Material()
    metal.set("Steel")
    cut.ViewObject.ShapeColor = (0.8, 0.8, 0.8)
    cut.ViewObject.setElementAppearances({"Face": copies(red, 1)[0], "Face2": metal})
    check("a face held by its name", tuple(cut.ElementAppearance.Names) == ("Face2",),
          cut.ElementAppearance.Names)
    parts = (grey, red, steel, stated, faces, first, cut)
    view.viewIsometric()
    view.fitAll()
    turn(0.5)
    doc.clearUndos()

    view.ShadingType = "Classic"
    turn(0.3)
    had = edit(grey, shown)
    check("Classic: the Phong fields", had["shininess"] is not None and had["metallic"] is None
          and had["model"] == 0, had)
    check("one look: no line about others", not had["line"])
    had = edit(faces, shown)
    check("Classic: faces with looks of their own, and a line says they keep them",
          had["line"] == "Some faces have looks of their own and keep them.", had)
    had = edit(first, shown)
    check("Classic, the first face painted: the part's look, and the line",
          near(had["shininess"], plain) and had["color"] == (204, 204, 204)
          and had["line"] != "", had)

    view.ShadingType = "Realistic"
    turn(0.5)
    doc.clearUndos()
    before = {p.Name: content(p) for p in parts}
    had = edit(grey, shown)
    check("Realistic, a grey part without a material: the stand-in metal",
          had["model"] == 1 and had["shininess"] is None and near(had["metallic"], 0.7)
          and near(had["roughness"], 0.38), had)
    had = edit(red, shown)
    check("a coloured one: the stand-in plastic",
          near(had["metallic"], 0.0) and near(had["roughness"], 0.42), had)
    had = edit(steel, shown)
    check("Steel: a metal", (had["metallic"] or 0) > 0.85, had)
    view.Render_PBRFromSpecular = False
    turn(0.2)
    had = edit(steel, shown)
    check("where no metal is read out of it: plastic, as it is drawn",
          near(had["metallic"], 0.0), had)
    view.Render_PBRFromSpecular = True
    view.Render_PlainPartLook = False
    turn(0.2)
    had = edit(red, shown)
    drawn = drawn_roughness(red.ViewObject.ShapeAppearance[0].Shininess)
    check("where nothing stands in: the part's own shininess as a roughness",
          near(had["metallic"], 0.0) and near(had["roughness"], drawn), (had, drawn))
    view.Render_PlainPartLook = True
    turn(0.2)
    had = edit(stated, shown)
    check("what the object states itself", near(had["metallic"], 0.3)
          and near(had["roughness"], 0.6), had)
    had = edit(faces, shown)
    check("faces with looks: the line here too", had["line"] != "" and had["model"] == 1, had)
    had = edit(first, shown)
    check("the first face painted: the part's look as it is drawn, and the line",
          had["model"] == 1 and near(had["roughness"], drawn_roughness(plain))
          and had["color"] == (204, 204, 204) and had["line"] != "", had)
    check("looked at and closed: every appearance as before",
          all(content(p) == before[p.Name] for p in parts))
    check("and no step to undo", doc.UndoCount == 0, doc.UndoNames)

    edit(steel, set_roughness)
    now = look(steel)
    check("Steel's roughness changed: a PBR appearance, still a metal",
          now[0] and now[1] > 0.85 and near(now[2], 0.77), now)
    check("one step for it", doc.UndoCount == 1, doc.UndoNames)
    doc.undo()
    turn(0.2)
    check("one Undo: Steel as it was", content(steel) == before["Steel"], look(steel))
    doc.redo()
    turn(0.2)
    check("and Redo", look(steel) == now, look(steel))
    doc.undo()
    turn(0.2)
    doc.clearUndos()

    edit(grey, set_roughness)
    now = look(grey)
    check("the grey part keeps the metal that stood in for it",
          now[0] and near(now[1], 0.7) and near(now[2], 0.77) and now[3] == (0.8, 0.8, 0.8), now)
    doc.undo()
    turn(0.2)
    doc.clearUndos()

    edit(red, set_roughness, accept=False)
    check("Cancel: as it was, and no step",
          content(red) == before["Red"] and doc.UndoCount == 0, (look(red), doc.UndoNames))

    def over(dialog):
        combo = dialog.findChild(QtWidgets.QComboBox, "shadingModel")
        combo.setCurrentIndex(0)
        combo.activated.emit(0)
        turn(0.1)
        phong = shown(dialog)
        combo.setCurrentIndex(1)
        combo.activated.emit(1)
        turn(0.1)
        return phong, shown(dialog)
    phong, pbr = edit(grey, over, accept=False)
    check("Phong chosen in the list: its fields; PBR again: what is drawn",
          phong["shininess"] is not None and phong["metallic"] is None
          and near(pbr["metallic"], 0.7) and near(pbr["roughness"], 0.38), (phong, pbr))
    check("Cancel after that: as it was", content(grey) == before["Grey"])

    edit(faces, set_roughness)
    all_faces = [look(faces, i) for i in range(6)]
    check("faces with looks: all changed over, each in its colour",
          all(f[0] for f in all_faces)
          and all_faces[2][3] == (0.1, 0.1, 0.9) and all_faces[0][3] == (0.8, 0.8, 0.8), all_faces)
    check("the roughness on those that wear the part's look, not on the shiny one",
          all(near(all_faces[i][2], 0.77) for i in (0, 1, 4, 5))
          and all_faces[3][2] < 0.3, all_faces)
    doc.undo()
    turn(0.2)
    check("one Undo: all as they were", content(faces) == before["Faces"])
    doc.clearUndos()

    edit(first, set_roughness, accept=False)
    check("the first face painted, Cancel: as it was, and no step",
          content(first) == before["First"] and doc.UndoCount == 0, doc.UndoNames)
    edit(first, set_roughness)
    now = [look(first, i) for i in range(6)]
    check("a roughness: on the other faces, each in its colour",
          all(f[0] and near(f[2], 0.77) and f[3] == (0.8, 0.8, 0.8) for f in now[1:]), now)
    check("and the painted one keeps its own",
          now[0][2] < 0.3 and now[0][3] == (0.1, 0.6, 0.1), now[0])
    had = edit(first, shown)
    check("opened again: the part's new look", near(had["roughness"], 0.77)
          and had["color"] == (204, 204, 204) and had["line"] != "", had)
    check("one step for it all", doc.UndoCount == 1, doc.UndoNames)
    doc.undo()
    turn(0.2)
    check("one Undo: the painted face and the rest as they were",
          content(first) == before["First"])
    edit(cut, set_roughness)
    now = [look(cut, i) for i in range(len(cut.Shape.Faces))]
    check("a face given Steel by its name stays a metal, the others are changed",
          now[1][0] and now[1][1] > 0.85 and not near(now[1][2], 0.77)
          and all(f[0] and near(f[2], 0.77) for i, f in enumerate(now) if i != 1), now)
    doc.undo()
    turn(0.2)
    check("one Undo: that one too", content(cut) == before["Cut"])
    doc.clearUndos()
    Gui.Control.closeDialog()
    turn(0.3)
    doc.clearUndos()

    # a face's look, in Element colors: the red part with one blue face
    blue = copies(red)
    blue[2].DiffuseColor = (0.1, 0.1, 0.9)
    red.ViewObject.ShapeAppearance = blue
    turn(0.3)
    doc.clearUndos()
    two = content(red)
    Gui.Selection.clearSelection()
    Gui.ActiveDocument.setEdit(red.ViewObject, 3)
    turn(0.5)
    rows = Gui.getMainWindow().findChild(QtWidgets.QListWidget, "elementList")
    button = Gui.getMainWindow().findChild(QtWidgets.QPushButton, "editMaterial")

    def pick_face():
        rows.clearSelection()
        for i in range(rows.count()):
            if rows.item(i).text() == "Face3":
                rows.item(i).setSelected(True)
        turn(0.2)
    note("INFO rows: %s" % [rows.item(i).text() for i in range(rows.count())])
    pick_face()
    had = in_dialog(button.click, shown)
    check("a face in Element colors: the fields by the view",
          near(had["metallic"], 0.0) and had["shininess"] is None, had)
    check("closed: nothing changed over", not any(look(red, i)[0] for i in range(6)))
    pick_face()
    in_dialog(button.click, set_roughness)
    now = [look(red, i) for i in range(6)]
    check("a change there: the whole part changed over, the roughness on that face alone",
          all(f[0] for f in now) and near(now[2][2], 0.77) and not near(now[1][2], 0.77), now)
    check("and the colours kept", now[2][3] == (0.1, 0.1, 0.9) and now[1][3] == (0.8, 0.1, 0.1))
    pick_face()
    Gui.Control.activeDialog() and Gui.ActiveDocument.resetEdit()
    turn(0.5)
    check("one step for the panel", doc.UndoCount == 1, doc.UndoNames)
    doc.undo()
    turn(0.3)
    check("one Undo: the part as it was", content(red) == two)
    App.closeDocument(doc.Name)
    turn(0.3)


def stated(holder):
    """What an object states of its elements, by their names"""
    # colours as a file keeps them, a byte a component
    return sorted((name, m.PBR, tuple(round(c * 255) for c in m.DiffuseColor),
                   round(m.Shininess, 3), tuple(round(c * 255) for c in m.SpecularColor))
                  for name, m in holder.ElementAppearance.items())


def run_held_elsewhere():
    """Links with colours of their own to the part, one of them in an assembly; and a file"""
    doc = App.newDocument("Held")
    doc.UndoMode = 1
    block, tool = box(doc, "Block", 0, (0.8, 0.8, 0.8)), box(doc, "Tool", 5)
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base, cut.Tool = block, tool
    doc.recompute()
    metal = App.Material()
    metal.set("Steel")
    cut.ViewObject.ShapeColor = (0.8, 0.8, 0.8)
    cut.ViewObject.setElementAppearances({"Face": copies(block, 1)[0], "Face2": metal})
    link = doc.addObject("App::Link", "Link")
    link.LinkedObject = cut
    link.Placement.Base = App.Vector(0, 20, 0)
    link.ViewObject.setElementColors({"Face1": (0.2, 0.2, 0.8, 1.0)})
    assembly = doc.addObject("Assembly::AssemblyObject", "Assembly")
    inner = assembly.newObject("App::Link", "Inner")
    inner.LinkedObject = cut
    inner.Placement.Base = App.Vector(0, 40, 0)
    inner.ViewObject.setElementColors({"Face3": (0.8, 0.4, 0.2, 1.0)})
    doc.recompute()
    view = Gui.ActiveDocument.ActiveView
    view.ShadingType = "Realistic"
    view.viewIsometric()
    view.fitAll()
    turn(0.5)
    doc.clearUndos()
    its, content_before = stated(cut), content(cut)
    others = (stated(link), stated(inner))
    check("the links state a face each", all(len(o) == 1 for o in others), others)
    edit(cut, set_roughness)
    now = [look(cut, i) for i in range(len(cut.Shape.Faces))]
    check("the part: Steel stays a metal", now[1][1] > 0.85 and near(now[0][2], 0.77), now)
    check("what the links state is what it was", (stated(link), stated(inner)) == others,
          (stated(link), stated(inner)))
    doc.undo()
    turn(0.2)
    check("one Undo: what the part states, by name and for itself",
          stated(cut) == its and content(cut) == content_before, (stated(cut), its))
    check("and it was one step", doc.UndoCount == 0, doc.UndoNames)
    doc.redo()
    turn(0.2)
    path = os.path.join(OUT, "held.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    turn(0.3)
    doc = App.openDocument(path)
    while Gui.isBuildingVisuals():
        turn(0.05)
    turn(0.3)
    cut = doc.Cut
    check("saved and opened: the same looks",
          [look(cut, i) for i in range(len(cut.Shape.Faces))] == now,
          [look(cut, i) for i in range(len(cut.Shape.Faces))])
    check("and the links'", (stated(doc.Link), stated(doc.Inner)) == others)
    App.closeDocument(doc.Name)
    turn(0.3)


def go():
    try:
        run()
        run_held_elsewhere()
    except Exception:
        note("FAIL the script ended in an error | " + traceback.format_exc())
    note("DONE")
    Gui.getMainWindow().close()


QtCore.QTimer.singleShot(1500, go)
