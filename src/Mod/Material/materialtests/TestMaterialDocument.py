# SPDX-License-Identifier: LGPL-2.1-or-later

# ***************************************************************************
# *                                                                         *
# *   Copyright (c) 2024 FreeCAD Project Association                        *
# *                                                                         *
# *   This file is part of FreeCAD.                                         *
# *                                                                         *
# *   FreeCAD is free software: you can redistribute it and/or modify it    *
# *   under the terms of the GNU Lesser General Public License as           *
# *   published by the Free Software Foundation, either version 2.1 of the  *
# *   License, or (at your option) any later version.                       *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful, but        *
# *   WITHOUT ANY WARRANTY; without even the implied warranty of            *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU      *
# *   Lesser General Public License for more details.                       *
# *                                                                         *
# *   You should have received a copy of the GNU Lesser General Public      *
# *   License along with FreeCAD. If not, see                               *
# *   <https://www.gnu.org/licenses/>.                                      *
# *                                                                         *
# ***************************************************************************

import os
import re
import unittest
import zipfile
import FreeCAD
import Materials

from TempFolders import TempFolders

# What the tests save goes into folders of this module's own, removed after
# its tests (Mod/Test/TempFolders.py)
_temp = TempFolders("fc-mattest-")
tearDownModule = _temp.remove

AIR = "94370b96-c97e-4a3f-83b2-11d7461f7da7"
WOOD = "b588224e-e8d6-47ad-ba1f-a058333fd1c6"


class DocumentTestCases(unittest.TestCase):
    """
    Test class for FreeCAD material tests that need a document
    """

    def setUp(self):
        self.doc = FreeCAD.newDocument()

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def testApplyDiffuseColorCheckShapeAppearance(self):
        """ Test that applying a DiffuseColor with transparency results in a correct ShapeAppearance """
        if "BUILD_PART" in FreeCAD.__cmake__ and FreeCAD.GuiUp:
            dif_col_1 = (1.0, 1.0, 0.0, 1.0)  # yellow 0% transparent
            dif_col_2 = (1.0, 0.0, 0.0, 0.5)  # red 50% transparent
            dif_col = [dif_col_1] + [dif_col_2] + 4 * [dif_col_1]

            obj = self.doc.addObject("Part::Box")
            vobj = obj.ViewObject
            vobj.DiffuseColor = dif_col

            self.assertEqual(
                [m.DiffuseColor[:3] + (1.0 - m.Transparency, ) for m in vobj.ShapeAppearance],
                vobj.DiffuseColor
            )

    def testApplyShapeAppearanceCheckDiffuseColor(self):
        """ Test that applying a ShapeAppearance with transparency results in a correct DiffuseColor """
        if "BUILD_PART" in FreeCAD.__cmake__ and FreeCAD.GuiUp:
            sapp_1 = FreeCAD.Material()
            sapp_1.DiffuseColor = (0.0, 1.0, 1.0, 0.0)  # cyan
            sapp_1.Transparency = 0.0                   # 0% transparent
            sapp_2 = FreeCAD.Material()
            sapp_2.DiffuseColor = (0.0, 1.0, 0.0, 0.0)  # green
            sapp_2.Transparency = 0.3                   # 30% transparent
            sapp = [sapp_1] + [sapp_2] + 4 * [sapp_1]

            obj = self.doc.addObject("Part::Box")
            vobj = obj.ViewObject
            vobj.ShapeAppearance = sapp

            self.assertEqual(
                [m.DiffuseColor[:3] + (1.0 - m.Transparency, ) for m in vobj.ShapeAppearance],
                vobj.DiffuseColor
            )

    def testApplyNoAppearanceThenAppearanceMaterial(self):
        """Applying a material with no appearance then one with appearance must update ShapeAppearance.

        Regression test for https://github.com/FreeCAD/FreeCAD/issues/25793 — applying Air
        (no appearance properties) followed by Wood-Generic must still apply Wood's colors.
        """
        if "BUILD_PART" not in FreeCAD.__cmake__ or not FreeCAD.GuiUp:
            return

        manager = Materials.MaterialManager()

        # Air: physical-only material, no appearance properties
        air_uuid = "94370b96-c97e-4a3f-83b2-11d7461f7da7"
        # Wood-Generic inherits Wood appearance: DiffuseColor ~ (0.898, 0.730, 0.391)
        wood_uuid = "b588224e-e8d6-47ad-ba1f-a058333fd1c6"

        obj = self.doc.addObject("Part::Box")
        self.doc.recompute()
        vobj = obj.ViewObject

        default_color = vobj.ShapeAppearance[0].DiffuseColor

        obj.ShapeMaterial = manager.getMaterial(air_uuid)
        self.assertEqual(
            vobj.ShapeAppearance[0].DiffuseColor,
            default_color,
            "Applying Air (no appearance) must not change ShapeAppearance",
        )

        obj.ShapeMaterial = manager.getMaterial(wood_uuid)
        wood_color = vobj.ShapeAppearance[0].DiffuseColor
        self.assertNotEqual(
            wood_color,
            default_color,
            "Applying Wood after Air must update ShapeAppearance to Wood's color",
        )

    def flaglessReopened(self, look, color):
        """A box carrying Air, as a document from before the follow flag
        (2026-08-30) holds it: the look in the view provider's
        ShapeAppearance with no follow attribute, ShapeColor beside it, and
        no ElementAppearance -- the object's own store came later
        (2026-10-07), so there is nothing else to state the follow. `look`
        is the MaterialList's body, `color` the packed ShapeColor. Made from
        a document saved here, the way tests/gui/older-looks-open-time.py
        makes its older file. Reopened; the box and the colour Wood gives a
        fresh box there.

        A RECONSTRUCTION, not a file of that time: a strip of today's save
        would be a file that never existed, its looks being in
        ElementAppearance. The list bodies the tests pass were read off a
        file saved by e08b748d30's code (a box given Air, saved), and are
        spelled as today's reader reads them, which a real file of that
        time may not be. What the tests check is the look and the missing
        flag."""
        obj = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        obj.ShapeMaterial = Materials.MaterialManager().getMaterial(AIR)
        name = self.id().split(".")[-1]
        new = os.path.join(_temp.folder(), "saved-%s.FCStd" % name)
        path = os.path.join(_temp.folder(), "flagless-%s.FCStd" % name)
        # deflated, which the zipfile module reads (zstd it does not); and
        # each object's properties its own (5 puts the defaults in one block)
        self.doc.BlobCompression = "Deflate"
        self.doc.SaveSchemaVersion = 4
        self.doc.saveAs(new)
        FreeCAD.closeDocument(self.doc.Name)

        def count(block, by):
            m = re.search(r'<Properties Count="(\d+)"', block)
            return block.replace(m.group(0), '<Properties Count="%d"' % (int(m.group(1)) + by), 1)

        def within(text, opening, closing, change):
            start = text.index(opening)
            end = text.index(closing, start)
            return text[:start] + change(text[start:end]) + text[end:]

        def older_object(block):
            block, n = re.subn(r'<Property name="ElementAppearance".*?</Property>\s*', "", block,
                               flags=re.S)
            self.assertEqual(n, 1)
            return count(block, -1)

        def older_view(block):
            # what the view provider writes of its looks now, out
            n = 0
            for prop in ("ShapeAppearance", "ShapeColor", "ShapeMaterial", "DiffuseColor"):
                block, k = re.subn(r'<Property name="%s".*?</Property>\s*' % prop, "", block,
                                   flags=re.S)
                n += k
            block = count(block, -n)
            at = block.rindex("</Properties>")
            block = (block[:at]
                     + '<Property name="ShapeAppearance" type="App::PropertyMaterialList">\n'
                     + '<MaterialList count="1" fields="1">\n%s</MaterialList>\n</Property>\n'
                     % look
                     + '<Property name="ShapeColor" type="App::PropertyColor">\n'
                     + '<PropertyColor value="%d"/>\n</Property>\n' % color
                     + block[at:])
            return count(block, 2)

        with zipfile.ZipFile(new) as src, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as dst:
            for item in src.infolist():
                data = src.read(item.filename)
                if item.filename == "Document.xml":
                    text = data.decode("utf-8")
                    data = within(text, '<Object name="Box"', "</Object>",
                                  older_object).encode("utf-8")
                elif item.filename == "GuiDocument.xml":
                    text = data.decode("utf-8")
                    data = within(text, '<ViewProvider name="Box"', "</ViewProvider>",
                                  older_view).encode("utf-8")
                self.assertNotIn(b' follow="1"', data if item.filename.endswith(".xml") else b"")
                dst.writestr(item, data)
        self.doc = FreeCAD.openDocument(path)
        ref = self.doc.addObject("Part::Box", "Reference")
        self.doc.recompute()
        ref.ShapeMaterial = Materials.MaterialManager().getMaterial(WOOD)
        return self.doc.getObject("Box"), ref.ViewObject.ShapeAppearance[0].DiffuseColor

    def testFlaglessPartFollowingAirStillFollows(self):
        """A part that followed Air in a document from before the follow flag
        holds the look the code then applied for a card with no appearance,
        the Default preset; it restores as following, and Wood repaints it.
        Air now says nothing about the look, and asked of the object the
        part would have read as not following (2026-12-06)."""
        if "BUILD_PART" not in FreeCAD.__cmake__ or not FreeCAD.GuiUp:
            return
        # What the code of then wrote for such a part, read off a file it saved
        default = "a 1 55555500\nd 1 cccce600\ns 1 38383800\nh 1 0.372900009\ny 1 21\n"
        obj, wood = self.flaglessReopened(default, 0xCCCCE600)
        self.assertTrue(obj.ShapeAppearance.FollowMaterial)
        obj.ShapeMaterial = Materials.MaterialManager().getMaterial(WOOD)
        self.assertEqual(obj.ViewObject.ShapeAppearance[0].DiffuseColor, wood)

    def testFlaglessPartWithItsOwnLookKeepsIt(self):
        """The same document, the part with a look somebody chose: it restores
        not following, and Wood leaves its look alone"""
        if "BUILD_PART" not in FreeCAD.__cmake__ or not FreeCAD.GuiUp:
            return
        red = "a 1 55555500\nd 1 ff000000\ns 1 38383800\nh 1 0.372900009\ny 1 22\n"
        obj, wood = self.flaglessReopened(red, 0xFF000000)
        self.assertFalse(obj.ShapeAppearance.FollowMaterial)
        before = obj.ViewObject.ShapeAppearance[0].DiffuseColor
        obj.ShapeMaterial = Materials.MaterialManager().getMaterial(WOOD)
        self.assertEqual(obj.ViewObject.ShapeAppearance[0].DiffuseColor, before)
        self.assertNotEqual(before, wood)
