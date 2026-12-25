# SPDX-License-Identifier: LGPL-2.1-or-later

"""A dimension that measures the 3D model (References3D) on a drawing of a part in
a container that is moved, turned or tilted: the view draws the part where it
stands in its container, and the dimension is of what is drawn (register 1140)"""

import math
import os
import shutil
import tempfile
import unittest

import FreeCAD as App
import Part  # noqa: F401 -- the shapes' types

V = App.Vector
KINDS = ("DistanceX", "DistanceY", "Distance")


class DimensionInContainerTest(unittest.TestCase):
    PLACES = (
        ("moved", App.Placement(V(100, 30, 7), App.Rotation())),
        ("turned 30", App.Placement(V(100, 30, 7), App.Rotation(V(0, 0, 1), 30))),
        ("turned 90", App.Placement(V(), App.Rotation(V(0, 0, 1), 90))),
        ("tilted", App.Placement(V(5, 6, 7), App.Rotation(V(0, 1, 0), 60))),
        ("askew", App.Placement(V(5, 6, 7), App.Rotation(V(1, 2, 3), 70))),
    )

    def setUp(self):
        self.doc = App.newDocument("TDInContainer")
        self.addCleanup(self.close)
        self.page = self.doc.addObject("TechDraw::DrawPage", "Page")
        template = self.doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = (App.getResourceDir()
                             + "Mod/TechDraw/Templates/A4_Landscape_blank.svg")
        self.page.Template = template
        self.body, self.holder = self.part("Body", "Holder")

    def close(self):
        if self.doc.Name in App.listDocuments():
            App.closeDocument(self.doc.Name)

    def part(self, name, holder):
        """A box 40 x 20 x 10 with a hole of radius 3, in a Body in an App::Part"""
        body = self.doc.addObject("PartDesign::Body", name)
        box = body.newObject("PartDesign::AdditiveBox", name + "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        hole = body.newObject("PartDesign::SubtractiveCylinder", name + "Hole")
        hole.Radius, hole.Height = 3, 30
        hole.Placement = App.Placement(V(28, 10, -5), App.Rotation())
        body.Placement = App.Placement(V(3, 4, 5), App.Rotation())
        container = self.doc.addObject("App::Part", holder)
        container.addObject(body)
        self.doc.recompute()
        return body, container

    def view(self, source, x=100):
        view = self.doc.addObject("TechDraw::DrawViewPart", "View")
        self.page.addView(view)
        view.Source = [source]
        view.Direction = V(0, 0, 1)
        view.XDirection = V(1, 0, 0)
        view.X = x
        self.doc.recompute()
        self.assertTrue(view.getEdgeNames())
        return view

    def element(self, obj, kind, size, at):
        """The \\a kind of \\a obj's shape of that size next to \\a at"""
        shape = obj.Shape
        found = [(i, e) for i, e in enumerate(getattr(shape, kind + ("es" if kind == "Vertex"
                                                                     else "s")))
                 if size is None or abs(e.Length - size) < 1e-6]
        at = obj.Placement.multVec(at)
        return "%s%d" % (kind, min((e.distToShape(Part.Vertex(at))[0], i)
                                   for i, e in found)[1] + 1)

    def dimensions(self, view, obj, body):
        """Those of the 3D elements of \\a body, referenced on \\a obj"""
        long = self.element(body, "Edge", 40, V(20, 0, 10))
        wide = self.element(body, "Edge", 20, V(0, 10, 10))
        rim = self.element(body, "Edge", 6 * math.pi, V(28, 10, 10))
        one = self.element(body, "Vertex", None, V(0, 0, 10))
        other = self.element(body, "Vertex", None, V(40, 20, 10))
        out = {}
        for kind, subs in ((("DistanceX", (long,))), ("DistanceY", (wide,)), ("Distance", (long,)),
                           ("DistanceX", (one, other)), ("DistanceY", (one, other)),
                           ("Distance", (one, other)), ("Angle", (long, wide)),
                           ("Radius", (rim,)), ("DistanceY", (long, rim))):
            for measured in ("Projected", "True"):
                dim = self.doc.addObject("TechDraw::DrawViewDimension", "Dimension")
                dim.Type = kind
                dim.References2D = [(view, "")]
                dim.References3D = [(obj, sub) for sub in subs]
                dim.MeasureType = measured
                self.page.addView(dim)
                name = "%s of %d %s" % (kind, len(subs), measured)
                while name in out:
                    name += "'"
                out[name] = dim
        self.doc.recompute()
        return out

    def said(self, dims):
        """Each one's number, where its points are in the view, and whether it is valid"""
        out = {}
        for name, dim in dims.items():
            at = []
            if dim.Type in KINDS:
                at = [tuple(round(x, 4) + 0.0 for x in p) for p in dim.getLinearPoints()]
            elif dim.Type == "Radius":
                at = [tuple(round(x, 4) + 0.0 for x in dim.getArcPoints()[0])]
            else:
                at = [tuple(round(x, 4) + 0.0 for x in p) for p in dim.getAnglePoints()]
            out[name] = (round(dim.getRawValue(), 4), at, "Invalid" in dim.State)
        return out

    def test_wherever_its_container_stands(self):
        """All but the page's place is that of the container unmoved, undone and
        redone, and saved and opened: the number, projected and true, and the
        points it is drawn from"""
        dims = self.dimensions(self.view(self.body), self.body, self.body)
        was = self.said(dims)
        self.assertEqual({n: v[0] for n, v in was.items() if n.endswith("Projected")},
                         {"DistanceX of 1 Projected": 40, "DistanceY of 1 Projected": 20,
                          "Distance of 1 Projected": 40, "DistanceX of 2 Projected": 40,
                          "DistanceY of 2 Projected": 20,
                          "Distance of 2 Projected": round(math.hypot(40, 20), 4),
                          "Angle of 2 Projected": 90, "Radius of 1 Projected": 3})
        # The edge to the hole's rim
        self.assertEqual(was["DistanceY of 2 Projected'"][0], 7)
        for name, place in self.PLACES:
            with self.subTest(place=name):
                self.holder.Placement = place
                self.doc.recompute()
                self.assertEqual(self.said(dims), was)
        # A container in a container
        outer = self.doc.addObject("App::Part", "Outer")
        outer.addObject(self.holder)
        for name, place in self.PLACES:
            with self.subTest(outer=name):
                outer.Placement = place
                self.doc.recompute()
                self.assertEqual(self.said(dims), was)

    def test_the_container_itself_drawn(self):
        """Drawn as it stands turned: 34.64 is right there"""
        self.holder.Placement = App.Placement(V(9, 8, 7), App.Rotation(V(0, 0, 1), 30))
        self.doc.recompute()
        view = self.view(self.holder)
        dims = self.dimensions(view, self.body, self.body)
        said = self.said(dims)
        self.assertEqual(said["DistanceX of 1 Projected"][0], round(40 * math.cos(math.pi / 6), 4))
        self.assertEqual(said["Distance of 1 Projected"][0], 40)
        # And in a container of its own it is the same
        outer = self.doc.addObject("App::Part", "Outer")
        outer.addObject(self.holder)
        outer.Placement = self.PLACES[1][1]
        self.doc.recompute()
        self.assertEqual(self.said(dims), said)

    def test_by_a_link_placed_elsewhere(self):
        """A Link drawn: its Body is where the Link has it"""
        was = self.said(self.dimensions(self.view(self.body), self.body, self.body))
        self.holder.Placement = self.PLACES[1][1]
        link = self.doc.addObject("App::Link", "Link")
        link.LinkedObject = self.body
        for transform in (False, True):
            for name, place in (("as made", App.Placement()), ("moved", self.PLACES[0][1])):
                with self.subTest(transform=transform, place=name):
                    link.LinkTransform = transform
                    link.Placement = place
                    self.doc.recompute()
                    view = self.view(link)
                    dims = self.dimensions(view, self.body, self.body)
                    self.assertEqual(self.said(dims), was)
                    for dim in dims.values():
                        self.doc.removeObject(dim.Name)
        link.LinkTransform = False
        link.Placement = App.Placement(V(), App.Rotation(V(0, 0, 1), 30))
        self.doc.recompute()
        said = self.said(self.dimensions(self.view(link), self.body, self.body))
        self.assertEqual(said["DistanceX of 1 Projected"][0], round(40 * math.cos(math.pi / 6), 4))

    def test_two_parts_in_containers_of_their_own(self):
        was = self.said(self.dimensions(self.view(self.body), self.body, self.body))
        other, holder = self.part("Other", "Second")
        self.holder.Placement = self.PLACES[1][1]
        holder.Placement = self.PLACES[3][1]
        self.doc.recompute()
        for body, x in ((self.body, 60), (other, 200)):
            self.assertEqual(self.said(self.dimensions(self.view(body, x), body, body)), was)

    def test_a_file_saved_so(self):
        """Saved with its container turned and opened: right as it is opened, and
        after a recompute, and no error is left"""
        dims = self.dimensions(self.view(self.body), self.body, self.body)
        was = self.said(dims)
        self.holder.Placement = self.PLACES[2][1]
        self.doc.recompute()
        names = {n: d.Name for n, d in dims.items()}
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "saved.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        for step in ("opened", "recomputed"):
            with self.subTest(step=step):
                self.assertEqual(self.said({n: self.doc.getObject(o) for n, o in names.items()}),
                                 was)
            for obj in self.doc.Objects:
                obj.touch()
            self.doc.recompute()
