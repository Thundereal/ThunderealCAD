# SPDX-License-Identifier: LGPL-2.1-or-later
"""What an annotation is on is its own (docs/GDandT.md sec 4.2, register 975).

An annotation holds the faces, edges and points it is on in properties of its
own -- References and ReferenceKind, and for the other side of a distance or an
angle SecondReferences and SecondKind -- not in a Feature object beside it. What
is checked: one object for each annotation, through a save, a copy and an undo
(TestOwnReferences); the references through edits of the Body under them
(TestOwnRepair); and documents saved before, which have the Feature objects
(TestOldFiles): opened, each annotation says and shows what it did, and the
Feature objects are gone.
"""

import json
import os
import shutil
import tempfile
import unittest
import zipfile

import FreeCAD as App
import Part
import PMI

from PMITests.TestModel import (
    BACK,
    BOTTOM,
    FRONT,
    HOLE,
    LEFT,
    RIGHT,
    TOP,
    Base,
    V,
    face_at,
    needs_part_design,
)

DATA = os.path.join(os.path.dirname(__file__), "data")


def features(doc):
    return [o.Name for o in doc.Objects if o.TypeId == "PMI::TolerancedFeature"]


class TestOwnReferences(Base):
    def on(self, *points):
        return [(self.solid, tuple(face_at(self.solid.Shape, p) for p in points))]

    def each(self):
        """One of each kind, by the properties alone"""
        made = {
            "datum": self.add("Datum", "DatumA", Letter="A", References=self.on(BOTTOM)),
            "target": self.add("DatumTarget", "Target", TargetType="Area", Number=1,
                               References=self.on(LEFT)),
            "diameter": self.add("Dimension", "Diameter", Type="Diameter",
                                 References=self.on(HOLE), ReferenceKind="Axis"),
            "distance": self.add("Dimension", "Distance", Type="Distance",
                                 References=self.on(LEFT), SecondReferences=self.on(RIGHT)),
            "flat": self.add("GeometricTolerance", "Flat", Characteristic="Flatness",
                             Value=0.05, References=self.on(TOP)),
            "note": self.add("Note", "Note", Text=["BREAK EDGES"], References=self.on(RIGHT)),
            "hole": self.add("Hole", "Bore", Diameter=6, References=self.on(HOLE)),
        }
        made["datumC"] = self.add("Datum", "DatumC", Letter="C", Targets=[made["target"]])
        self.recompute()
        return made

    def said(self, made):
        out = {}
        for key, o in made.items():
            d = {"condition": (o.Condition, o.ConditionMessage),
                 "on": [(obj.Name, tuple(subs)) for obj, subs in o.References],
                 "kind": o.ReferenceKind, "found": o.ReferenceCondition,
                 "shape": None if o.ReferenceShape.isNull() else o.ReferenceShape.ShapeType}
            if o.TypeId == "PMI::Dimension":
                d["second"] = [(obj.Name, tuple(subs)) for obj, subs in o.SecondReferences]
                d["nominal"] = round(o.Nominal.Value, 9)
            if hasattr(o, "EquivalentText"):
                d["text"] = o.EquivalentText
            out[key] = d
        return out

    def test_one_object_for_each_annotation(self):
        made = self.each()
        self.assertEqual(features(self.doc), [])
        self.assertEqual(sorted(o.Name for o in self.set.Group),
                         sorted(o.Name for o in made.values()))
        for key, o in made.items():
            self.assertEqual(o.Condition, "Ok", (key, o.ConditionMessage))
            self.assertEqual(o.ReferenceCondition, "Ok", key)
        self.assertEqual(made["diameter"].ReferenceShape.ShapeType, "Edge")
        self.assertAlmostEqual(made["diameter"].Nominal.Value, 6, 6)
        self.assertAlmostEqual(made["distance"].Nominal.Value, 40, 6)
        self.assertEqual(made["distance"].SecondCondition, "Ok")
        self.assertEqual(made["flat"].ReferenceShape.ShapeType, "Face")
        # On nothing: nothing of it, and nothing wrong with it
        self.assertEqual(made["datumC"].References, [])
        self.assertTrue(made["datumC"].ReferenceShape.isNull())
        self.assertEqual(self.issues(), [])
        # What refers to the solid is the annotation itself
        for key in ("datum", "diameter", "distance", "flat", "note", "hole", "target"):
            self.assertIn(self.solid, made[key].OutList, key)

    def test_saved_and_opened(self):
        made = self.each()
        was = self.said(made)
        folder = tempfile.mkdtemp()
        try:
            path = os.path.join(folder, "own.FCStd")
            names = {key: o.Name for key, o in made.items()}
            self.doc.saveAs(path)
            App.closeDocument(self.doc.Name)
            self.doc = App.openDocument(path)
            made = {key: self.doc.getObject(name) for key, name in names.items()}
            # As it was, before anything is recomputed: the shapes are made
            # again of what was saved
            def now():
                # (a datum of targets alone has its letter as its text once
                # its document was opened, and none before: so before this
                # change too, and not looked at here)
                said = self.said(made)
                said["datumC"]["text"] = was["datumC"]["text"]
                return said

            self.assertEqual(now(), was)
            self.assertEqual([o.Name for o in self.doc.Objects if "Touched" in o.State], [])
            for o in self.doc.Objects:
                o.touch()
            self.doc.recompute()
            self.assertEqual(now(), was)
            self.assertEqual(features(self.doc), [])
        finally:
            App.closeDocument(self.doc.Name)
            self.doc = App.newDocument("PMITest")
            shutil.rmtree(folder, ignore_errors=True)

    def test_copied(self):
        made = self.each()
        copy = self.doc.copyObject(made["distance"])
        self.set.addObject(copy)
        self.recompute()
        self.assertEqual(copy.References, made["distance"].References)
        self.assertEqual(copy.SecondReferences, made["distance"].SecondReferences)
        self.assertAlmostEqual(copy.Nominal.Value, 40, 6)
        self.assertEqual(features(self.doc), [])

    def test_put_elsewhere_and_undone(self):
        made = self.each()
        dim = made["distance"]
        self.doc.UndoMode = 1
        self.doc.openTransaction("Reattach")
        dim.References, dim.SecondReferences = self.on(FRONT), self.on(BACK)
        self.doc.recompute()
        self.doc.commitTransaction()
        self.assertAlmostEqual(dim.Nominal.Value, 20, 6)
        there = dim.ReferenceShape.CenterOfMass
        self.assertAlmostEqual(there.y, 0, 6)
        self.doc.undo()
        self.assertEqual(dim.References, self.on(LEFT))
        self.assertAlmostEqual(dim.Nominal.Value, 40, 6)
        self.assertAlmostEqual(dim.ReferenceShape.CenterOfMass.x, 0, 6)
        self.doc.redo()
        self.assertEqual(dim.References, self.on(FRONT))
        self.assertAlmostEqual(dim.Nominal.Value, 20, 6)
        self.assertAlmostEqual(dim.ReferenceShape.CenterOfMass.y, 0, 6)

    def test_on_the_same_place_is_stacked(self):
        dia = self.add("Dimension", "Diameter", Type="Diameter", References=self.on(HOLE),
                       ReferenceKind="Axis")
        pos = self.add("GeometricTolerance", "Position", Characteristic="Position",
                       ZoneShape="Diameter", Value=0.1, References=self.on(HOLE),
                       ReferenceKind="Axis")
        flat = self.add("GeometricTolerance", "Flat", Characteristic="Flatness", Value=0.05,
                        References=self.on(TOP))
        # The same faces, the same taken of them: one place, two objects
        self.assertEqual(PMI.stackUnder(pos), dia)
        self.assertIsNone(PMI.stackUnder(flat))
        # The faces themselves are another place than their axis
        pos.ReferenceKind = "Integral"
        self.assertIsNone(PMI.stackUnder(pos))

    def test_the_old_way_fills_the_new(self):
        # PMI.feature() and the Feature link, until they go: what they say is
        # the annotation's own, and the file has no Feature object in it
        top = face_at(self.solid.Shape, TOP)
        feat = PMI.feature(self.set, self.solid, [top])
        flat = self.add("GeometricTolerance", "Flat", Characteristic="Flatness", Value=0.05,
                        Feature=feat)
        self.assertEqual(flat.References, [(self.solid, (top,))])
        axis = PMI.feature(self.set, self.solid, [face_at(self.solid.Shape, HOLE)], "Axis")
        left, right = (PMI.feature(self.set, self.solid, [face_at(self.solid.Shape, p)])
                       for p in (LEFT, RIGHT))
        dia = self.add("Dimension", "Diameter", Type="Diameter", Features=[axis])
        dist = self.add("Dimension", "Distance", Type="Distance", Features=[left, right])
        self.recompute()
        self.assertEqual(dia.ReferenceKind, "Axis")
        self.assertEqual(dist.SecondReferences, self.on(RIGHT))
        self.assertAlmostEqual(dist.Nominal.Value, 40, 6)
        # One side taken away
        dist.Features = [left]
        self.assertEqual(dist.SecondReferences, [])
        dist.Features = [left, right]
        self.recompute()
        folder = tempfile.mkdtemp()
        try:
            path = os.path.join(folder, "old-way.FCStd")
            solid = self.solid.Name
            self.doc.saveAs(path)
            App.closeDocument(self.doc.Name)
            self.doc = App.openDocument(path)
            self.assertEqual(features(self.doc), [])
            flat, dist = self.doc.getObject("Flat"), self.doc.getObject("Distance")
            self.solid = self.doc.getObject(solid)
            self.assertEqual(flat.References, [(self.solid, (top,))])
            self.assertIsNone(flat.Feature)
            self.assertEqual(dist.Features, [])
            for o in self.doc.Objects:
                o.touch()
            self.doc.recompute()
            self.assertEqual(flat.Condition, "Ok", flat.ConditionMessage)
            self.assertAlmostEqual(dist.Nominal.Value, 40, 6)
        finally:
            App.closeDocument(self.doc.Name)
            self.doc = App.newDocument("PMITest")
            shutil.rmtree(folder, ignore_errors=True)


class TestOwnRepair(Base):
    def on(self, *points):
        return [(self.solid, tuple(face_at(self.solid.Shape, p) for p in points))]

    def test_a_lost_reference_stays_and_says_so(self):
        dia = self.add("Dimension", "Diameter", Type="Diameter", References=self.on(HOLE),
                       ReferenceKind="Axis")
        self.recompute()
        name = dia.References[0][1][0]
        area = dia.SavedGeometry.Area
        self.body.removeObject(self.hole)
        self.doc.removeObject(self.hole.Name)
        self.doc.recompute()
        self.assertEqual(dia.ReferenceCondition, "Broken", dia.ReferenceMessage)
        self.assertEqual(dia.Condition, "Broken", dia.ConditionMessage)
        self.assertIn(name, dia.ReferenceMessage)
        # Where it was, and what it was: nothing nearer is taken
        self.assertEqual(dia.References[0][1][0].lstrip("?"), name)
        self.assertAlmostEqual(dia.SavedGeometry.Area, area, 6)
        self.assertAlmostEqual(dia.Nominal.Value, 6, 6)
        errors = self.issues(dia, "Error")
        self.assertTrue(any(m.startswith("broken: ") for m in errors), errors)

    def test_found_again_is_remapped_until_said_right(self):
        flat = self.add("GeometricTolerance", "Flat", Characteristic="Flatness", Value=0.05,
                        References=self.on(TOP))
        self.recompute()
        fillet = self.doc.addObject("PartDesign::Fillet", "Fillet")
        self.body.addObject(fillet)
        fillet.Base = (self.hole, [face_at(self.hole.Shape, TOP)])
        fillet.Radius = 1
        self.recompute()
        self.assertEqual(flat.ReferenceCondition, "Remapped", flat.ReferenceMessage)
        self.assertIn("history", flat.ReferenceMessage)
        # The annotation says so itself, and the check lists it
        self.assertEqual(flat.Condition, "Remapped", flat.ConditionMessage)
        warned = self.issues(flat, "Warning")
        self.assertTrue(any(m.startswith("remapped: ") for m in warned), warned)
        self.body.touch()
        self.recompute()
        self.assertEqual(flat.Condition, "Remapped")
        # Said to be right
        flat.Condition = "Ok"
        self.assertEqual(flat.ReferenceCondition, "Ok")
        self.body.touch()
        self.recompute()
        self.assertEqual(flat.Condition, "Ok", flat.ConditionMessage)
        self.assertEqual(self.issues(flat), [])

    def test_a_split_face_is_missing_and_whole_again_found(self):
        # Several answers are a guess a recompute does not take (the user,
        # 2026-12-13): a face cut in two is missing, kept where it was
        datum = self.add("Datum", "DatumA", Letter="A", References=self.on(TOP))
        self.recompute()
        name = datum.References[0][1][0]
        area = datum.ReferenceShape.Area
        slot = self.doc.addObject("PartDesign::SubtractiveBox", "Slot")
        self.body.addObject(slot)
        slot.Length, slot.Width, slot.Height = 2, 22, 5
        slot.Placement = App.Placement(V(30, -1, 8), App.Rotation())
        self.doc.recompute()
        self.assertEqual(datum.ReferenceCondition, "Broken", datum.ReferenceMessage)
        self.assertIn("missing", datum.ReferenceMessage)
        self.assertIn("pick it again", datum.ReferenceMessage)
        self.assertNotIn("history", datum.ReferenceMessage)
        self.assertEqual(datum.Condition, "Broken", datum.ConditionMessage)
        self.assertAlmostEqual(datum.ReferenceShape.Area, area, 6)
        self.assertEqual(len(datum.References[0][1]), 1)
        # The slot taken away: the face is whole again, under its name
        self.body.removeObject(slot)
        self.doc.removeObject(slot.Name)
        self.doc.recompute()
        self.assertEqual(datum.ReferenceCondition, "Ok", datum.ReferenceMessage)
        self.assertEqual(datum.Condition, "Ok", datum.ConditionMessage)
        self.assertEqual(datum.References[0][1][0], name)
        self.assertAlmostEqual(datum.ReferenceShape.Area, area, 6)

    def test_a_face_numbered_anew_is_followed(self):
        # A hole more: the faces after it are numbered anew, and each
        # annotation stays on its own
        note = self.add("Note", "Note", Text=["BREAK EDGES"], References=self.on(RIGHT))
        dia = self.add("Dimension", "Diameter", Type="Diameter", References=self.on(HOLE),
                       ReferenceKind="Axis")
        self.recompute()
        second = self.doc.addObject("PartDesign::SubtractiveCylinder", "Second")
        self.body.addObject(second)
        second.Radius, second.Height = 2, 10
        second.Placement = App.Placement(V(8, 10, 0), App.Rotation())
        self.recompute()
        self.assertEqual(note.Condition, "Ok", note.ConditionMessage)
        self.assertAlmostEqual(note.ReferenceShape.CenterOfMass.x, 40, 6)
        # The first hole's wall has another number now. The dimension is on
        # it still; where the names did not lead to it, it says so and is
        # to be looked at, and nothing is an error
        self.assertIn(dia.Condition, ("Ok", "Remapped"), dia.ConditionMessage)
        self.assertEqual(dia.References, self.on(HOLE))
        self.assertAlmostEqual(dia.ReferenceShape.CenterOfMass.x, 20, 6)
        self.assertAlmostEqual(dia.Nominal.Value, 6, 6)
        self.assertEqual(self.issues(severity="Error"), [])

    def test_a_kind_its_faces_cannot_give(self):
        flat = self.add("GeometricTolerance", "Flat", Characteristic="Flatness", Value=0.05,
                        References=self.on(TOP), ReferenceKind="Axis")
        self.doc.recompute()
        self.assertEqual(flat.ReferenceCondition, "Invalid")
        self.assertIn("axis", flat.ReferenceMessage)
        flat.ReferenceKind = "Integral"
        self.recompute()
        self.assertEqual(flat.Condition, "Ok", flat.ConditionMessage)


class TestOwnUndone(unittest.TestCase):
    """A change of the part undone, and redone: an annotation has the geometry
    the part has, each side, for whatever is edited next (TestUndone, on the
    annotation's own references)"""

    def test_a_distance_edited_after(self):
        for back, value in ((("undo",), 40.0), (("undo", "redo"), 55.0)):
            with self.subTest(back):
                doc = App.newDocument("PMIOwnUndone")
                self.addCleanup(App.closeDocument, doc.Name)
                doc.UndoMode = 1
                box = doc.addObject("Part::Feature", "Box")
                box.Shape = Part.makeBox(40, 20, 10)
                pset = doc.addObject("PMI::AnnotationSet", "PMI")
                pset.Part = box
                dim = doc.addObject("PMI::Dimension", "Long")
                pset.addObject(dim)
                dim.Type = "Distance"
                dim.References = [(box, [face_at(box.Shape, V(0, 10, 5))])]
                dim.SecondReferences = [(box, [face_at(box.Shape, V(40, 10, 5))])]
                doc.recompute()
                self.assertAlmostEqual(dim.Nominal.Value, 40.0)
                doc.openTransaction("Wider")
                box.Shape = Part.makeBox(55, 20, 10)
                doc.recompute()
                doc.commitTransaction()
                self.assertAlmostEqual(dim.Nominal.Value, 55.0)
                self.assertAlmostEqual(dim.SecondShape.CenterOfMass.x, 55.0)
                for step in back:
                    getattr(doc, step)()
                self.assertNotIn("Touched", dim.State)
                self.assertAlmostEqual(box.Shape.BoundBox.XLength, value)
                # Both sides are where the part is, with nothing recomputed
                self.assertAlmostEqual(dim.ReferenceShape.CenterOfMass.x, 0.0)
                self.assertAlmostEqual(dim.SecondShape.CenterOfMass.x, value)
                self.assertAlmostEqual(dim.SecondSavedGeometry.CenterOfMass.x, value)
                dim.Upper = 0.1
                doc.recompute()
                self.assertAlmostEqual(dim.Nominal.Value, value)


def told(doc):
    """What each annotation says, is on and looks like, as the documents' .json
    have it (PMITests/data/before-975.py), read from the annotation itself"""

    def refs(o, second):
        on = o.SecondReferences if second else o.References
        return {"kind": o.SecondKind if second else o.ReferenceKind,
                "on": [[obj.Name, [s for s in subs]] for obj, subs in on],
                "condition": o.SecondCondition if second else o.ReferenceCondition,
                "message": o.SecondMessage if second else o.ReferenceMessage}

    out = {}
    for o in doc.Objects:
        if not o.TypeId.startswith("PMI::") or o.TypeId in ("PMI::TolerancedFeature",
                                                           "PMI::AnnotationSet"):
            continue
        d = {"type": o.TypeId, "label": o.Label, "references": []}
        if "References" in o.PropertiesList and o.References:
            d["references"].append(refs(o, False))
        if "SecondReferences" in o.PropertiesList and o.SecondReferences:
            d["references"].append(refs(o, True))
        for p in ("Condition", "ConditionMessage", "EquivalentText", "Type", "Characteristic",
                  "Letter", "TargetType", "Number", "AngleSide", "AutoPlace"):
            if p in o.PropertiesList:
                d[p] = getattr(o, p)
        for p in ("Nominal", "Upper", "Lower", "Value"):
            if p in o.PropertiesList:
                d[p] = round(float(getattr(getattr(o, p), "Value", getattr(o, p))), 9)
        if "Plane" in o.PropertiesList:
            d["Plane"] = [round(v, 7) for v in tuple(o.Plane.Base) + tuple(o.Plane.Rotation.Q)]
            b = o.Presentation.BoundBox if not o.Presentation.isNull() else None
            d["drawn"] = None if b is None else [
                round(v, 6) for v in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)]
        for p in ("AttachedTo", "DatumSystem", "Composite"):
            if getattr(o, p, None):
                d[p] = getattr(o, p).Name
        if "Targets" in o.PropertiesList:
            d["Targets"] = [t.Name for t in o.Targets]
        if "Views" in o.PropertiesList:
            d["Views"] = [v.Name for v in o.Views]
        if o.TypeId in ("PMI::Datum", "PMI::DatumTarget") and not o.Shape.isNull():
            d["shape"] = o.Shape.ShapeType
        out[o.Name] = d
    checks = sorted([o.Name, sev, msg] for o, sev, msg in PMI.check(doc.PMI))
    return {"annotations": out, "check": checks}


def differ(a, b, where=""):
    """Where what was said and what is said differ"""
    out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            out += differ(a.get(k, "-"), b.get(k, "-"), where + "/" + str(k))
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            out += differ(x, y, where + "[%d]" % i)
    elif isinstance(a, float) and isinstance(b, (int, float)):
        if abs(a - b) > 1e-6:
            out.append("%s: %r -> %r" % (where, a, b))
    elif a != b:
        out.append("%s: %r -> %r" % (where, a, b))
    return out


@needs_part_design
class TestOldFiles(unittest.TestCase):
    """Documents saved before the annotations held what they are on, with a
    Feature object for each place (PMI::TolerancedFeature)"""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.doc = None

    def tearDown(self):
        if self.doc:
            App.closeDocument(self.doc.Name)
        shutil.rmtree(self.folder, ignore_errors=True)

    def open(self, name):
        path = os.path.join(self.folder, name)
        if not os.path.exists(path):
            shutil.copy(os.path.join(DATA, name), path)
        self.doc = App.openDocument(path)
        return self.doc

    def test_the_documents_hold_no_history(self):
        # A document's history holds the folder it was saved in and what
        # saved it: nothing for a file everyone reads (data/before-975.py)
        names = [n for n in sorted(os.listdir(DATA)) if n.endswith(".FCStd")]
        self.assertIn("before-975-kinds.FCStd", names)
        self.assertIn("pmi-stage-29.FCStd", names)
        for name in names:
            with zipfile.ZipFile(os.path.join(DATA, name)) as z:
                held = [n for n in z.namelist() if "History" in n]
            self.assertEqual(held, [], name)

    def was(self, name, when):
        """What the build that saved it had when it opened the document
        again ("opened") and computed it all again ("recomputed"), each
        Feature's 'size' aside: no property any more"""
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            was = json.load(f)[when]
        for d in was["annotations"].values():
            for r in d["references"]:
                r.pop("size", None)
        return was

    def now(self, doc):
        return json.loads(json.dumps(told(doc)))

    def follow(self, was, now):
        """What is expected to read otherwise, by design, taken out of both: a
        reference found again otherwise or missing is said by its annotation
        too, and listed by the check under the annotation, not a Feature"""
        for name, d in was["annotations"].items():
            n = now["annotations"].get(name)
            states = [r["condition"] for r in d["references"]]
            if n and d.get("Condition") == "Ok" and "Remapped" in states \
                    and n.get("Condition") == "Remapped":
                n["Condition"], n["ConditionMessage"] = "Ok", d.get("ConditionMessage", "")
            # A datum of its targets alone has no symbol of its own. The build
            # before drew it one when the document was opened, at the origin,
            # and took it away at the next recompute (999): not drawn now
            if n and d["type"] == "PMI::Datum" and d.get("Targets") and not d["references"] \
                    and d.get("drawn") is not None and n.get("drawn") is None:
                d["drawn"] = None
        own = [c for c in now["check"]
               if not (c[2].startswith("remapped: ") or c[2].startswith("broken: "))]
        now["check"] = own
        return was, now

    def opens_as_saved(self, name):
        doc = self.open(name + ".FCStd")
        # One object for each annotation
        self.assertEqual(features(doc), [])
        self.assertEqual([o.Name for o in doc.Objects if "Touched" in o.State], [])
        # As the build before had it opened: a lost reference still lost
        was = self.was(name + ".json", "opened")
        self.assertEqual(differ(*self.follow(was, self.now(doc))), [], "as opened")
        # and as it had it computed again
        for o in doc.Objects:
            o.touch()
        doc.recompute()
        was = self.was(name + ".json", "recomputed")
        self.assertEqual(differ(*self.follow(was, self.now(doc))), [], "recomputed")
        # Saved, it is a document of today, and opens as that one did
        path = os.path.join(self.folder, name + "-saved.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        self.doc = doc = App.openDocument(path)
        self.assertEqual(features(doc), [])
        was = self.was(name + ".json", "opened")
        self.assertEqual(differ(*self.follow(was, self.now(doc))), [], "saved and opened")

    def test_saved_as_it_was_opened_nothing_waits(self):
        # Saved with nothing computed again, it is a document of today all
        # the same: the next open asks for no recompute. (It did: what an
        # annotation took over of its saved geometry kept the version of the
        # Feature object's, which that geometry no longer had.)
        for name in ("before-975-kinds", "before-975-beside", "before-975-edited",
                     "pmi-stage-29"):
            doc = self.open(name + ".FCStd")
            was = self.now(doc)
            path = os.path.join(self.folder, name + "-as-opened.FCStd")
            doc.saveAs(path)
            App.closeDocument(doc.Name)
            self.doc = doc = App.openDocument(path)
            self.assertEqual(features(doc), [], name)
            self.assertEqual([(o.Name, o.State) for o in doc.Objects
                              if "Touched" in o.State or "MigrationPending" in o.State],
                             [], name)
            self.assertEqual(differ(was, self.now(doc)), [], name)
            App.closeDocument(doc.Name)
            self.doc = None

    def test_every_kind(self):
        self.opens_as_saved("before-975-kinds")

    def test_no_body_and_curves_beside(self):
        self.opens_as_saved("before-975-beside")

    def test_found_again_and_lost(self):
        self.opens_as_saved("before-975-edited")

    def test_a_document_of_stage_29(self):
        # Saved by the installed program of 2026-12-23 (62b9320cf0), its four
        # dimensions made by the command on picks (thundereal-manual
        # coordination/old-files)
        doc = self.open("pmi-stage-29.FCStd")
        self.assertEqual(features(doc), [])
        solid = doc.getObject("Solid")
        want = {
            "Straight": ("CurveLength", 80.0, "80.00", [(solid, ("Edge7",))], [], "Integral"),
            "Curved": ("CurveLength", 25.527, "25.53", [(solid, ("Edge9",))], [], "Integral"),
            "FourHoles": ("Diameter", 6.0, "6.00",
                          [(solid, ("Face8", "Face9", "Face10", "Face11"))], [], "Integral"),
            "Between": ("Distance", 50.0, "50.00", [(solid, ("Face8",))],
                        [(solid, ("Face9",))], "Axis"),
        }
        dims = {o.Label: o for o in doc.Objects if o.TypeId == "PMI::Dimension"}
        self.assertEqual(sorted(dims), sorted(want))
        for when in ("opened", "recomputed"):
            for label, (kind, value, text, first, second, taken) in want.items():
                d = dims[label]
                self.assertEqual(d.Type, kind, (when, label))
                self.assertAlmostEqual(d.Nominal.Value, value, 3, (when, label))
                self.assertIn(text, d.EquivalentText, (when, label))
                self.assertEqual(d.Condition, "Ok", (when, label, d.ConditionMessage))
                self.assertEqual(d.References, first, (when, label))
                self.assertEqual(d.SecondReferences, second, (when, label))
                self.assertEqual(d.ReferenceKind, taken, (when, label))
            self.assertTrue(dims["FourHoles"].EquivalentText.startswith("4X"), when)
            for o in doc.Objects:
                o.touch()
            doc.recompute()
