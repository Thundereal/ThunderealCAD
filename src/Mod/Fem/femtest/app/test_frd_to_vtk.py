# SPDX-License-Identifier: LGPL-2.1-or-later

"""CalculiX' result file is read whole, whatever its line ends, or refused in words
(register 1199).

A file with CRLF line ends, as the solver writes it on Windows, and one that stops
in the middle of a line, as a stopped solver or a full disk leaves it, were read
past the end of the line, into whatever memory comes after it.
"""

__title__ = "Reading CalculiX' result file FEM unit tests"

import os
import re
import shutil
import tempfile
import unittest

import FreeCAD

import Fem

from . import support_utils as testtools


@unittest.skipUnless(hasattr(Fem, "frdToVTK"), "no VTK in this build")
class TestFrdToVTK(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc-frd-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.runs = 0

    def data(self, name):
        path = os.path.join(testtools.get_fem_test_home_dir(), "calculix", name + ".frd")
        with open(path, "rb") as f:
            # whatever the checkout made of it
            return f.read().replace(b"\r\n", b"\n")

    def read(self, data):
        """What is made of a file holding `data`: {name: content}"""
        self.runs += 1
        folder = os.path.join(self.dir, str(self.runs))
        os.makedirs(folder)
        with open(os.path.join(folder, "Mesh.frd"), "wb") as f:
            f.write(data)
        try:
            Fem.frdToVTK(os.path.join(folder, "Mesh.frd"), False)
            made = {}
            for root, _dirs, files in os.walk(folder):
                for name in files:
                    if not name.endswith(".frd"):
                        path = os.path.join(root, name)
                        with open(path, "rb") as f:
                            made[os.path.relpath(path, folder)] = f.read()
            return made
        finally:
            shutil.rmtree(folder)

    def refused(self, data, what):
        with self.assertRaises(RuntimeError, msg=what) as told:
            self.read(data)
        self.assertRegex(str(told.exception), "not whole.*Mesh.frd", what)

    def testLineEnds(self):
        """The same is made of a file with CRLF line ends"""
        for name in ("box_static", "box_frequency"):
            data = self.data(name)
            made = self.read(data)
            grids = b"".join(made[n] for n in sorted(made))
            self.assertEqual(set(re.findall(rb'NumberOfPoints="(\d+)"', grids)), {b"280"}, name)
            self.assertEqual(set(re.findall(rb'NumberOfCells="(\d+)"', grids)), {b"129"}, name)
            self.assertEqual(self.read(data.replace(b"\n", b"\r\n")), made, name)

    def testCutInALine(self):
        """A file that stops in the middle of a line is refused"""
        data = self.data("box_static")
        stress = data.index(b" -4  STRESS")
        cuts = {
            "the nodes' header": data.index(b"    2C") + 20,
            "a node's number": data.index(b"\n -1", data.index(b"    2C")) + 9,
            "a node's coordinate": data.index(b"\n -1", data.index(b"    2C")) + 33,
            "between two coordinates": data.index(b"\n -1", data.index(b"    2C")) + 1 + 13 + 24,
            "the elements' header": data.index(b"    3C") + 40,
            "an element's type": data.index(b"\n -1", data.index(b"    3C")) + 17,
            "an element's nodes": data.index(b"\n -2", data.index(b"    3C")) + 48,
            "a result's header": data.index(b"  100C") + 30,
            "a result's name": stress + 8,
            "a component": data.index(b" -5", stress) + 21,
            "a result's node": data.index(b"\n -1", stress) + 9,
            "a result's value": data.index(b"\n -1", stress) + 50,
            "between two values": data.index(b"\n -1", stress) + 1 + 13 + 36,
        }
        for what, cut in cuts.items():
            for end in (b"\n", b"\r\n"):
                self.refused(data[:cut].replace(b"\n", end), what)

    def testCutBetweenLines(self):
        """A file that stops inside a block is refused; one that stops after a
        result is what it has, and that the rest may be missing is told"""
        data = self.data("box_static")
        for what, start in (("nodes", b"    2C"), ("elements", b"    3C"), ("result", b"  100C")):
            at = data.index(b"\n", data.index(b"\n -1", data.index(start)) + 600) + 1
            self.refused(data[:at], what)
            self.refused(
                data[: data.index(b"\n", data.index(start)) + 1], what + ", the header alone"
            )
        self.refused(b"", "an empty file")
        self.refused(b"    1C\n", "no nodes")
        second = data.index(b"  100C", data.index(b"  100C") + 1)
        told = []

        def observer(_who, text, level):
            if level == "Warning":
                told.append(text)

        FreeCAD.Console.AttachObserver(observer)
        try:
            self.read(data)
            self.assertEqual(told, [])
            made = b"".join(self.read(data[:second]).values())
        finally:
            FreeCAD.Console.DetachObserver(observer)
        self.assertIn(b'Name="DISP"', made)
        self.assertNotIn(b'Name="STRESS"', made)
        self.assertEqual(len(told), 1, told)
        self.assertRegex(told[0], "last results may be missing.*Mesh.frd")

    def testTwoLinesANode(self):
        """A result of more than six components has two lines a node: the last
        node has its second one too, and a component that stands alone is told
        from the others there"""
        data = self.data("box_static")
        header = data.index(b"  100C")
        lines = [data[header : data.index(b"\n", header)].decode(), " -4  MANY        8    1"]
        for i in range(8):
            # type, row and column: a tensor's, but the last one a scalar
            what = (1, 0, 0) if i == 7 else (4, i % 3 + 1, i // 3 + 1)
            lines.append(" -5  %-8s    1%5d%5d%5d    0" % (("M%d" % i,) + what))
        nodes = data[data.index(b"    2C") : data.index(b"    3C")].decode().splitlines()
        numbers = [int(line[3:13]) for line in nodes if line.startswith(" -1")]
        for number in numbers:
            last = number == numbers[-1]
            values = ["%12.5E" % (i + (0.75 if last else 0.25)) for i in range(8)]
            lines.append(" -1%10d%s" % (number, "".join(values[:6])))
            lines.append(" -2%10s%s" % ("", "".join(values[6:])))
        lines += [" -3", " 9999", ""]
        made = self.read(data[:header] + "\n".join(lines).encode())
        grid = next(made[n] for n in made if n.endswith(".vtu")).decode()
        arrays = {
            name: [float(v) for v in values.split()]
            for name, values in re.findall(r'<DataArray[^>]* Name="(MANY|M7)"[^>]*>([^<]*)<', grid)
        }
        count = len(numbers)
        self.assertEqual(len(arrays["MANY"]), 7 * count)
        self.assertEqual(arrays["MANY"][-7:], [i + 0.75 for i in range(7)])
        self.assertEqual(arrays["M7"], [7.25] * (count - 1) + [7.75])

    def testCutAnywhere(self):
        """Wherever the file stops, it is read or refused"""
        data = self.data("box_static")
        read = 0
        for cut in range(1, len(data), 211):
            try:
                self.read(data[:cut])
                read += 1
            except RuntimeError as err:
                self.assertIn("not whole", str(err), cut)
        self.assertLess(read, 10)
