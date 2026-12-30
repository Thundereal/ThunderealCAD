# SPDX-License-Identifier: LGPL-2.1-or-later
"""Names and texts in a DXF, of any letters (register 1468).

A DXF before R2007 is in the code page its header names, with \\U+XXXX for a letter that has none
there; from R2007 on it is UTF-8. Claims:
  - a layer, a block and a text of such a file are read by its code page, of an older DXF of ours by
    UTF-8, and the escapes in all three; the objects of the layer are in it;
  - a code page we do not know costs letters, not the drawing;
  - a name that is no text by any of these costs neither its layer nor the text after it;
  - what we write is ASCII, with the escapes, the same in the table of the layers and in the
    objects, and is read back as it was.
"""
import os
import shutil
import sys
import tempfile
import unittest

import FreeCAD

OPTIONS = "User parameter:BaseApp/Preferences/Mod/Test/DxfNames"

LATIN = "K\u00fcche"
CYRILLIC = "\u041a\u0443\u0445\u043d\u044f"
WIDE = "K\u00fcche \u0394 \u94a2 \U0001f600"


def escaped(text):
    units = text.encode("utf-16-be")
    units = [int.from_bytes(units[i : i + 2], "big") for i in range(0, len(units), 2)]
    return "".join(chr(unit) if unit < 128 else "\\U+%04X" % unit for unit in units).encode()


def drawing(name, version=b"AC1014", page=b"ANSI_1252"):
    """A DXF of a layer, a block and a text of that name, as bytes; the layer is red"""
    records = [
        (0, b"SECTION"), (2, b"HEADER"),
        (9, b"$ACADVER"), (1, version), (9, b"$DWGCODEPAGE"), (3, page),
        (0, b"ENDSEC"),
        (0, b"SECTION"), (2, b"TABLES"), (0, b"TABLE"), (2, b"LAYER"), (70, b"1"),
        (0, b"LAYER"), (2, name), (70, b"0"), (62, b"1"), (6, b"CONTINUOUS"),
        (0, b"ENDTAB"), (0, b"ENDSEC"),
        (0, b"SECTION"), (2, b"BLOCKS"),
        (0, b"BLOCK"), (8, name), (2, name), (70, b"0"), (10, b"0"), (20, b"0"), (30, b"0"),
        (3, name),
        (0, b"LINE"), (8, name),
        (10, b"0"), (20, b"0"), (30, b"0"), (11, b"5"), (21, b"5"), (31, b"0"),
        (0, b"ENDBLK"), (8, name), (0, b"ENDSEC"),
        (0, b"SECTION"), (2, b"ENTITIES"),
        (0, b"LINE"), (8, name),
        (10, b"0"), (20, b"0"), (30, b"0"), (11, b"9"), (21, b"0"), (31, b"0"),
        (0, b"TEXT"), (8, name), (10, b"0"), (20, b"3"), (30, b"0"), (40, b"2"), (1, name),
        (0, b"INSERT"), (8, name), (2, name), (10, b"20"), (20, b"0"), (30, b"0"),
        (0, b"ENDSEC"), (0, b"EOF"),
    ]  # fmt: skip
    return b"".join(b"%3d\r\n%s\r\n" % record for record in records)


class DxfNamesCases(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="dxf-names-")
        self.addCleanup(shutil.rmtree, self.root, True)
        options = FreeCAD.ParamGet(OPTIONS)
        options.SetBool("dxftext", True)
        options.SetBool("dxfUseDraftVisGroups", True)
        self.addCleanup(FreeCAD.ParamGet(os.path.dirname(OPTIONS)).RemGroup, "DxfNames")

    def read(self, data):
        import Import

        path = os.path.join(self.root, "names.dxf")
        with open(path, "wb") as f:
            f.write(data)
        doc = FreeCAD.newDocument("DxfNames")
        self.addCleanup(FreeCAD.closeDocument, doc.Name)
        Import.readDXF(path, doc.Name, True, OPTIONS)
        return doc

    def check(self, data, name):
        doc = self.read(data)
        layers = [o for o in doc.Objects if o.Label == name and hasattr(o, "Group")]
        found = [(o.Name, o.Label, o.TypeId) for o in doc.Objects]
        self.assertTrue(layers, ascii((name, found)))
        texts = [o for o in doc.Objects if hasattr(o, "Text")]
        self.assertEqual([o.Text for o in texts], [[name]])
        # the line, the text and the block's
        shapes = [o for o in doc.Objects if o.isDerivedFrom("Part::Feature") or o in texts]
        inside = [o for layer in layers for o in layer.Group]
        self.assertTrue(set(texts) < set(inside), found)
        self.assertTrue([o for o in shapes if o in inside and o not in texts], found)
        # the block is there and placed: a name read two ways finds none
        self.assertIn(20.0, [o.Placement.Base.x for o in doc.Objects if hasattr(o, "Placement")])
        for o in shapes:
            if hasattr(o, "OriginalLayer"):
                self.assertEqual(o.OriginalLayer, name)
        return doc

    def testACodePage(self):
        self.check(drawing(LATIN.encode("cp1252")), LATIN)

    def testAnotherCodePage(self):
        self.check(drawing(CYRILLIC.encode("cp1251"), page=b"ANSI_1251"), CYRILLIC)

    def testADosCodePage(self):
        self.check(drawing(LATIN.encode("cp850"), b"AC1009", b"dos850"), LATIN)

    def testUtf8AsWeWroteIt(self):
        self.check(drawing(WIDE.encode()), WIDE)

    def testUtf8(self):
        self.check(drawing(WIDE.encode(), b"AC1021"), WIDE)

    def testTheEscapes(self):
        self.check(drawing(escaped(WIDE)), WIDE)

    def testAnUnknownCodePage(self):
        self.check(drawing(LATIN.encode("cp1252"), page=b"no_such_page"), LATIN)

    def testNoTextAtAll(self):
        # 0x81 is no letter of cp1252, and this no UTF-8
        self.check(drawing(b"K\xfcche \x81"), LATIN + " \ufffd")
        self.check(drawing(b"K\xfcche", b"AC1021"), "K\ufffdche")
        self.assertIsNone(sys.exc_info()[0])

    def written(self, name):
        """(the document, the records) of an exported line of that name"""
        import Import
        import Part

        doc = FreeCAD.newDocument("DxfOut")
        self.addCleanup(FreeCAD.closeDocument, doc.Name)
        line = doc.addObject("Part::Feature", "Line")
        line.Shape = Part.makeLine((0, 0, 0), (9, 0, 0))
        line.Label = name
        path = os.path.join(self.root, "out.dxf")
        Import.writeDXFObject([line], path)
        with open(path, "rb") as f:
            data = f.read()
        lines = data.replace(b"\r\n", b"\n").split(b"\n")
        return data, [(int(code), text) for code, text in zip(lines[::2], lines[1::2])]

    def testTheRoundTrip(self):
        for name in (LATIN, CYRILLIC, WIDE):
            with self.subTest(name=ascii(name)):
                data, records = self.written(name)
                self.assertTrue(data.isascii())
                at = [i for i, record in enumerate(records) if record == (0, b"LAYER")]
                table = {next(text for code, text in records[i:] if code == 2) for i in at}
                used = {text for code, text in records if code == 8}
                self.assertIn(escaped(name), table)
                self.assertIn(escaped(name), used)
                self.assertLessEqual(used, table | {b"0"})
                labels = [o.Label for o in self.read(data).Objects if hasattr(o, "Group")]
                self.assertIn(name, labels)

    def testATextOnAPage(self):
        try:
            import TechDraw
        except ImportError:
            self.skipTest("built without TechDraw")
        doc = FreeCAD.newDocument("DxfPage")
        self.addCleanup(FreeCAD.closeDocument, doc.Name)
        page = doc.addObject("TechDraw::DrawPage", "Page")
        page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        note = doc.addObject("TechDraw::DrawViewAnnotation", "Note")
        page.addView(note)
        note.Text = [WIDE]
        note.Label = LATIN
        path = os.path.join(self.root, "page.dxf")
        TechDraw.writeDXFPage(page, path)
        with open(path, "rb") as f:
            data = f.read()
        self.assertTrue(data.isascii())
        self.assertIn(escaped(WIDE), data.splitlines())
