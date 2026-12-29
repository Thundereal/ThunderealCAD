# SPDX-License-Identifier: LGPL-2.1-or-later
"""An E57 file of a scanner's points is imported with all of them (register 1412)

The file is made here, as the format describes it (ASTM E2807): a header, the points
in packets and an XML section that says where they are, all in pages of 1024 bytes
with a checksum each.
"""

import os
import shutil
import struct
import tempfile
import unittest

import FreeCAD

PAGE = 1020  # and a checksum of 4 bytes


def crc32c(data):
    crc = 0xFFFFFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82F63B78 if crc & 1 else 0)
    return crc ^ 0xFFFFFFFF


def inFile(at):
    """Where in the file the byte `at` of the content is"""
    return at + at // PAGE * 4


def packet(columns):
    """One data packet: the numbers of each column after another"""
    streams = [struct.pack("<%dd" % len(column), *column) for column in columns]
    body = struct.pack("<%dH" % len(streams), *(len(s) for s in streams)) + b"".join(streams)
    size = 6 + len(body)
    size += -size % 4
    return (struct.pack("<BBHH", 1, 0, size - 1, len(streams)) + body).ljust(size, b"\0")


def scan(points, xml=lambda text: text):
    """The bytes of a file with one scan of these points"""
    packets = b""
    for i in range(0, len(points), 500):
        packets += packet(list(zip(*points[i : i + 500])))
    header = 48
    section = struct.pack("<B7xQQQ", 1, 32 + len(packets), inFile(header + 32), 0) + packets
    text = xml(
        '<?xml version="1.0" encoding="UTF-8"?>\n<e57Root type="Structure" '
        'xmlns="http://www.astm.org/COMMIT/E57/2010-e57-v1.0">\n'
        '<formatName type="String"><![CDATA[ASTM E57 3D Imaging Data File]]></formatName>\n'
        '<guid type="String"><![CDATA[{0D3A8A57-0000-0000-0000-000000001412}]]></guid>\n'
        '<versionMajor type="Integer">1</versionMajor>\n'
        '<versionMinor type="Integer"/>\n'
        '<data3D type="Vector" allowHeterogeneousChildren="1">\n<vectorChild type="Structure">\n'
        '<guid type="String"><![CDATA[{0D3A8A57-0000-0000-0000-000000001413}]]></guid>\n'
        '<name type="String">a &amp; b &lt;c&gt;</name>\n'
        '<points type="CompressedVector" fileOffset="%d" recordCount="%d">\n'
        '<prototype type="Structure"><cartesianX type="Float"/><cartesianY type="Float"/>'
        '<cartesianZ type="Float"/></prototype>\n'
        '<codecs type="Vector" allowHeterogeneousChildren="1"/>\n</points>\n</vectorChild>\n'
        "</data3D>\n</e57Root>\n" % (inFile(header), len(points))
    ).encode("utf-8")
    at = header + len(section)
    pages = (at + len(text) + PAGE - 1) // PAGE
    head = struct.pack("<8sIIQQQQ", b"ASTM-E57", 1, 0, pages * 1024, inFile(at), len(text), 1024)
    whole = (head + section + text).ljust(pages * PAGE, b"\0")
    return b"".join(
        whole[i : i + PAGE] + struct.pack(">I", crc32c(whole[i : i + PAGE]))
        for i in range(0, len(whole), PAGE)
    )


class E57Files(unittest.TestCase):
    def setUp(self):
        try:
            import Points  # noqa: F401
        except ImportError:
            self.skipTest("built without Points")
        self.dir = tempfile.mkdtemp(prefix="fc-e57-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(self.closeAll, set(FreeCAD.listDocuments()))

    @staticmethod
    def closeAll(before):
        for name in set(FreeCAD.listDocuments()) - before:
            FreeCAD.closeDocument(name)

    def imported(self, points):
        import Points

        path = os.path.join(self.dir, "scan.e57")
        with open(path, "wb") as file:
            file.write(scan(points))
        before = set(FreeCAD.listDocuments())
        Points.open(path)
        (name,) = set(FreeCAD.listDocuments()) - before
        (obj,) = FreeCAD.getDocument(name).Objects
        return obj.Points

    def testEveryPointIsRead(self):
        points = [(i / 8, i % 7 - 3, -i / 4) for i in range(1234)]
        read = self.imported(points)
        self.assertEqual(read.CountPoints, 1234)
        box = read.BoundBox
        self.assertEqual((box.XMin, box.XMax), (0, 1233 / 8))
        self.assertEqual((box.YMin, box.YMax), (-3, 3))
        self.assertEqual((box.ZMin, box.ZMax), (-1233 / 4, 0))
