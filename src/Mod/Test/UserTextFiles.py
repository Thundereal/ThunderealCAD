# SPDX-License-Identifier: LGPL-2.1-or-later
"""Text files that a user brings, in UTF-8 or in an old code page (register 1460).

Claims:
  - freecad.usertext reads UTF-8, drops a byte order mark, reads the system's old code page, and
    stops at nothing;
  - a schedule's CSV as Excel writes it is read, and the one we write has the mark by which Excel
    shows its letters right, and no empty lines;
  - a G-code file with a comment in the old code page runs in a Custom operation;
  - a page exported by the DXF writer in Python, whose format is older than UTF-8 in DXF, is in the
    code page on Windows, and a letter that has none there is written as the format escapes it.
"""
import os
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

NAME = "K\u00fcche"


class UserTextFilesCases(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="user-text-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def file(self, name, data):
        path = os.path.join(self.root, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def testTheFourKinds(self):
        from freecad import usertext

        def read(data, page="cp1252"):
            with mock.patch.object(usertext, "code_page", return_value=page):
                with usertext.reader(self.file("some.txt", data)) as f:
                    return f.readlines()

        greek = "\u0394\u94a2"
        lines = [NAME + "\n", greek + "\n"]
        self.assertEqual(read((NAME + "\r\n" + greek + "\n").encode()), lines)
        self.assertEqual(read(("\ufeff" + NAME).encode()), [NAME])
        self.assertEqual(read(NAME.encode("cp1252")), [NAME])
        cyrillic = "\u041a\u0443\u0445"
        self.assertEqual(read(cyrillic.encode("cp1251"), "cp1251"), [cyrillic])
        # 0x81 is no letter of cp1252
        self.assertEqual(read(b"K\xfcche \x81"), [NAME + " \ufffd"])

    def testTheOldCodePageIsNotOurs(self):
        from freecad import usertext

        page = usertext.code_page()
        self.assertNotEqual("\u00fc".encode(page, "replace"), "\u00fc".encode(), page)

    def importSchedule(self, path):
        import ArchSchedule

        cells = {}
        table = SimpleNamespace(
            clearContents=cells.clear,
            insertRow=lambda row: None,
            setItem=lambda row, column, text: cells.__setitem__((row, column), text),
        )
        gui = mock.Mock()
        gui.QFileDialog.getOpenFileName.return_value = (path, "")
        gui.QTableWidgetItem = str
        panel = SimpleNamespace(form=SimpleNamespace(list=table))
        with mock.patch.object(ArchSchedule, "QtGui", gui, create=True):
            ArchSchedule.ArchScheduleTaskPanel.importCSV(panel)
        return cells

    def testAScheduleFromACodePage(self):
        path = self.file("excel.csv", ("Name,Value\r\n%s,1\r\n" % NAME).encode("cp1252"))
        self.assertEqual(
            self.importSchedule(path),
            {(0, 0): "Name", (0, 1): "Value", (1, 0): NAME, (1, 1): "1"},
        )

    def testAScheduleForExcel(self):
        import ArchSchedule

        path = os.path.join(self.root, "ours.csv")
        proxy = SimpleNamespace(data={"A2": NAME, "B2": "1"})
        panel = SimpleNamespace(
            obj=SimpleNamespace(DetailedResults=False, Proxy=proxy), getRows=lambda: ["2"]
        )
        ArchSchedule.ArchScheduleTaskPanel.exportCSV(panel, path, ",")
        with open(path, "rb") as f:
            data = f.read()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"), data)
        self.assertEqual(data.decode("utf-8-sig").split("\r\n")[1:], [NAME + ",1,", ""])
        self.assertEqual(self.importSchedule(path)[1, 0], NAME)

    def testGcodeFromACodePage(self):
        import Path.Op.Custom as Custom

        path = self.file("part.nc", ("(%s)\nG1 X1 F1\n" % NAME).encode("cp1252"))
        op = SimpleNamespace(
            commandlist=[],
            findGcodeFile=lambda name: name,
            parseExpressions=lambda obj, line, i: line,
        )
        Custom.ObjectCustom.opExecute(op, SimpleNamespace(Source="File", GcodeFile=path))
        names = [command.Name for command in op.commandlist]
        self.assertIn("(%s)" % NAME, names)
        self.assertIn("G1", names)

    def testAPageAsDxf(self):
        import importDXF
        from freecad import usertext

        path = os.path.join(self.root, "page.dxf")
        page = SimpleNamespace(Template=SimpleNamespace(Template=""), Views=[None])
        text = "0\nTEXT\n1\n%s \u94a2 \U0001f600\n" % NAME
        with mock.patch.object(importDXF, "getViewDXF", return_value=("", text)):
            with mock.patch.object(usertext, "code_page", return_value="cp1252"):
                importDXF.exportPage(page, path)
        with open(path, "rb") as f:
            data = f.read()
        self.assertIn(b"AC1009", data)
        if sys.platform == "win32":
            self.assertIn(b"K\xfcche \\U+94A2 \\U+D83D\\U+DE00", data)
        else:
            self.assertIn(text.splitlines()[-1].encode(), data)
