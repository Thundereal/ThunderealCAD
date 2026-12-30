"""A Part object re-meshes when only its angular deflection changes.

Found 2026-10-04 while checking a probe that read a fresh cylinder's
triangle count. OCCT records a triangulation's linear deflection, not its
angle, and its mesher keeps a resident mesh whose deflection still fits
the ask. ViewProviderPartExt never cleared the mesh before re-meshing
(upstream FreeCAD calls BRepTools::Clean before every mesh call), so an
AngularDeflection edit -- by property, by its preference, or with
OverrideTessellation -- changed nothing on screen while the Deviation
stayed. The build now clears a shape's mesh when the angle it asks differs
from the one its last build of the same shape asked.

Coarse-first tessellation is switched off (CoarseTessellation -1): with it
on, the view first shows a ladder rung and refines once its camera
settles, and what is measured here is the build's own mesh.

Claims, each against a fresh object built at the same values:
  - an angle-only edit on a displayed object meshes as the fresh one does;
  - editing back meshes as the original again;
  - an edit made while the object is hidden is applied when it is shown;
  - a change of the MeshAngularDeflection preference reaches the mesh;
  - a shape that comes back after the angle was changed is drawn at the new
    angle, with coarse-first tessellation off and on: it brings a mesh of its
    own, made at the old one (register 1501). By an undo where the preference
    OverrideTessellation gives the angle -- an undo takes a change of the
    object's own back as well -- and by a script that puts the old shape back.

Scored against the tree before the fix: the first, third and fourth fail
(the edited object keeps its 28.65 deg mesh), the second passes.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
PART = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Part")
VIEW.SetInt("RenderCache", 3)
RENDER.SetInt("CoarseTessellation", -1)
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool(
    "AutoSaveEnabled", False)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name
         + (" | " + str(detail) if detail else ""))
    return cond


def wait(seconds):
    t = time.perf_counter()
    while time.perf_counter() - t < seconds:
        QtCore.QCoreApplication.processEvents()


def tris(obj):
    return sum(f.countTriangles() for f in obj.Shape.Faces)


def cylinder(doc, name, angle=None):
    obj = doc.addObject("Part::Cylinder", name)
    obj.Radius = 10
    obj.Height = 1
    if angle is not None:
        obj.ViewObject.AngularDeflection = angle
    doc.recompute()
    wait(0.5)
    return obj


def back(doc, name, by_undo, fine, coarse):
    """An object given another shape, the angle changed while that shows, and the
    first shape back: its triangles as first drawn, at rest and then, and how
    wide it is"""
    obj = doc.addObject("Part::Feature", name)
    first = Part.makeCylinder(10, 1)
    obj.Shape = first
    at_once = tris(obj)
    until(lambda: tris(obj) == coarse)
    before = tris(obj)
    kept = obj.Shape
    doc.openTransaction("another shape")
    obj.Shape = Part.makeCylinder(12, 1)
    doc.commitTransaction()
    wait(0.5)
    if by_undo:
        PART.SetFloat("MeshAngularDeflection", 5.0)
        wait(1)
        doc.undo()
    else:
        obj.ViewObject.AngularDeflection = 5.0
        wait(1)
        obj.Shape = kept
    until(lambda: tris(obj) == fine)
    return at_once, before, tris(obj), obj.Shape.BoundBox.XLength


def until(done, longest=10):
    """Wait for \a done, a moment longer, and no more than \a longest seconds"""
    end = time.perf_counter() + longest
    while time.perf_counter() < end and not done():
        wait(0.1)
    wait(1)


def run():
    doc = FreeCAD.newDocument("AngleOnly")
    default = PART.GetFloat("MeshAngularDeflection", 28.65)
    fine = cylinder(doc, "Fine", 5.0)
    coarse = cylinder(doc, "Coarse")
    # Kept: a change of the preference reaches the references as well
    n_fine, n_coarse = tris(fine), tris(coarse)
    check("the two references differ", tris(fine) > tris(coarse),
          "5 deg %d, %s deg %d" % (tris(fine), default, tris(coarse)))

    edited = cylinder(doc, "Edited")
    edited.ViewObject.AngularDeflection = 5.0
    wait(0.5)
    check("an angle-only edit meshes as a fresh object does",
          tris(edited) == tris(fine), "%d, fresh %d" % (tris(edited), tris(fine)))
    edited.ViewObject.AngularDeflection = default
    wait(0.5)
    check("editing back meshes as the original again",
          tris(edited) == tris(coarse), "%d, fresh %d" % (tris(edited), tris(coarse)))

    hidden = cylinder(doc, "Hidden")
    hidden.ViewObject.Visibility = False
    hidden.ViewObject.AngularDeflection = 5.0
    hidden.ViewObject.Visibility = True
    wait(0.5)
    check("an edit made while hidden is applied when shown",
          tris(hidden) == tris(fine), "%d, fresh %d" % (tris(hidden), tris(fine)))

    pref = cylinder(doc, "Pref")
    try:
        PART.SetFloat("MeshAngularDeflection", 5.0)
        wait(1)
        check("a MeshAngularDeflection preference change reaches the mesh",
              tris(pref) == tris(fine),
              "%d (AngularDeflection %s), fresh %d"
              % (tris(pref), pref.ViewObject.AngularDeflection, tris(fine)))
    finally:
        PART.SetFloat("MeshAngularDeflection", default)
        wait(1)

    FreeCAD.closeDocument(doc.Name)
    try:
        for level, told in ((-1, "off"), (2, "on")):
            # A view keeps the level it was made with: a document for each
            RENDER.SetInt("CoarseTessellation", level)
            doc = FreeCAD.newDocument("Back")
            doc.UndoMode = 1
            wait(1)
            for by_undo in (True, False):
                how = "%s, coarse-first %s" % ("by an undo" if by_undo else "by a script", told)
                PART.SetBool("OverrideTessellation", by_undo)
                wait(0.5)
                at_once, before, after, wide = back(doc, "Back%d" % by_undo, by_undo,
                                                    n_fine, n_coarse)
                PART.SetFloat("MeshAngularDeflection", default)
                wait(0.5)
                check("the first shape is back, meshed at rest as asked then: " + how,
                      abs(wide - 20) < 0.1 and before == n_coarse,
                      "%.1f wide, %d at rest, fresh %d" % (wide, before, n_coarse))
                check("it was drawn coarse first, or not: " + how,
                      (at_once < before) == (level >= 0), "%d, then %d" % (at_once, before))
                check("it is drawn at the angle asked now: " + how, after == n_fine,
                      "%d, fresh %d" % (after, n_fine))
            FreeCAD.closeDocument(doc.Name)
    finally:
        PART.SetFloat("MeshAngularDeflection", default)
        PART.RemBool("OverrideTessellation")
        RENDER.SetInt("CoarseTessellation", -1)
    wait(0.5)


def main():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        RENDER.RemInt("CoarseTessellation")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1000, main)
