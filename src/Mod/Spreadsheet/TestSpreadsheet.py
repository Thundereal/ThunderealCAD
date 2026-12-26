# ***************************************************************************
# *   Copyright (c) 2016 Werner Mayer <wmayer[at]users.sourceforge.net>     *
# *   Copyright (c) 2016 Eivind Kvedalen <eivind@kvedalen.name>             *
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU General Public License (GPL)            *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful,            *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
# *   GNU Library General Public License for more details.                  *
# *                                                                         *
# *   You should have received a copy of the GNU Library General Public     *
# *   License along with FreeCAD; if not, write to the Free Software        *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
# *   USA                                                                   *
# ***************************************************************************/

import os
import sys
import math
from math import sqrt
import unittest
import zipfile
from xml.etree import ElementTree
import FreeCAD
import Part
import Sketcher
import tempfile
from FreeCAD import Base
from FreeCAD import Units

from TempFolders import TempFolders

# What the tests save goes into folders of this module's own, removed after
# its tests (the temp census, 2026-11-28; Mod/Test/TempFolders.py)
_temp = TempFolders("fc-test-")
tearDownModule = _temp.remove

v = Base.Vector

# ----------------------------------------------------------------------------------
# define the functions to test the FreeCAD Spreadsheet module and expression engine
# ----------------------------------------------------------------------------------


class SpreadsheetCases(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument()
        self.TempPath = _temp.folder()
        FreeCAD.Console.PrintLog("  Using temp path: " + self.TempPath + "\n")

    def testAggregates(self):
        """ Test all aggregate functions """
        sheet = self.doc.addObject('Spreadsheet::Sheet','Spreadsheet')
        sheet.set('B13',  '4')
        sheet.set('B14',  '5')
        sheet.set('B15',  '6')
        sheet.set('C13',  '4mm')
        sheet.set('C14',  '5mm')
        sheet.set('C15',  '6mm')

        #  Spreadsheet now support adding/subtracting dimensionless quantity.
        #  Just treat it with the same quantity.
        #
        #  sheet.set('C16',  '6')
        sheet.set('C16',  '6g')

        sheet.set("A1", "=sum(1)")
        sheet.set("A2", "=sum(1;2)")
        sheet.set("A3", "=sum(1;2;3)")
        sheet.set("A4", "=sum(1;2;3;B13)")
        sheet.set("A5", "=sum(1;2;3;B13:B15)")

        sheet.set("B1", "=min(1)")
        sheet.set("B2", "=min(1;2)")
        sheet.set("B3", "=min(1;2;3)")
        sheet.set("B4", "=min(1;2;3;B13)")
        sheet.set("B5", "=min(1;2;3;B13:B15)")

        sheet.set("C1", "=max(1)")
        sheet.set("C2", "=max(1;2)")
        sheet.set("C3", "=max(1;2;3)")
        sheet.set("C4", "=max(1;2;3;B13)")
        sheet.set("C5", "=max(1;2;3;B13:B15)")

        sheet.set("D1", "=stddev(1)")
        sheet.set("D2", "=stddev(1;2)")
        sheet.set("D3", "=stddev(1;2;3)")
        sheet.set("D4", "=stddev(1;2;3;B13)")
        sheet.set("D5", "=stddev(1;2;3;B13:B15)")

        sheet.set("E1", "=count(1)")
        sheet.set("E2", "=count(1;2)")
        sheet.set("E3", "=count(1;2;3)")
        sheet.set("E4", "=count(1;2;3;B13)")
        sheet.set("E5", "=count(1;2;3;B13:B15)")

        sheet.set("F1", "=average(1)")
        sheet.set("F2", "=average(1;2)")
        sheet.set("F3", "=average(1;2;3)")
        sheet.set("F4", "=average(1;2;3;B13)")
        sheet.set("F5", "=average(1;2;3;B13:B15)")

        sheet.set("G1", "=average(C13:C15)")
        sheet.set("G2", "=min(C13:C15)")
        sheet.set("G3", "=max(C13:C15)")
        sheet.set("G4", "=count(C13:C15)")
        sheet.set("G5", "=stddev(C13:C15)")
        sheet.set("G6", "=sum(C13:C15)")

        sheet.set("H1", "=average(C13:C16)")
        sheet.set("H2", "=min(C13:C16)")
        sheet.set("H3", "=max(C13:C16)")
        sheet.set("H4", "=count(C13:C16)")
        sheet.set("H5", "=stddev(C13:C16)")
        sheet.set("H6", "=sum(C13:C16)")

        self.doc.recompute()
        self.assertEqual(sheet.A1, 1)
        self.assertEqual(sheet.A2, 3)
        self.assertEqual(sheet.A3, 6)
        self.assertEqual(sheet.A4, 10)
        self.assertEqual(sheet.A5, 21)

        self.assertEqual(sheet.B1, 1)
        self.assertEqual(sheet.B2, 1)
        self.assertEqual(sheet.B3, 1)
        self.assertEqual(sheet.B4, 1)
        self.assertEqual(sheet.B5, 1)

        self.assertEqual(sheet.C1, 1)
        self.assertEqual(sheet.C2, 2)
        self.assertEqual(sheet.C3, 3)
        self.assertEqual(sheet.C4, 4)
        self.assertEqual(sheet.C5, 6)

        self.assertTrue(
            sheet.D1.startswith("ERR: Invalid number of entries: at least two required.")
        )
        self.assertEqual(sheet.D2, 0.7071067811865476)
        self.assertEqual(sheet.D3, 1.0)
        self.assertEqual(sheet.D4, 1.2909944487358056)
        self.assertEqual(sheet.D5, 1.8708286933869707)

        self.assertEqual(sheet.E1, 1)
        self.assertEqual(sheet.E2, 2)
        self.assertEqual(sheet.E3, 3)
        self.assertEqual(sheet.E4, 4)
        self.assertEqual(sheet.E5, 6)

        self.assertEqual(sheet.F1, 1)
        self.assertEqual(sheet.F2, (1.0 + 2.0) / 2.0)
        self.assertEqual(sheet.F3, (1.0 + 2 + 3) / 3)
        self.assertEqual(sheet.F4, (1.0 + 2 + 3 + 4) / 4)
        self.assertEqual(sheet.F5, (1.0 + 2 + 3 + 4 + 5 + 6) / 6)

        self.assertEqual(sheet.G1, Units.Quantity("5 mm"))
        self.assertEqual(sheet.G2, Units.Quantity("4 mm"))
        self.assertEqual(sheet.G3, Units.Quantity("6 mm"))
        self.assertEqual(sheet.G4, 3)
        self.assertEqual(sheet.G5, Units.Quantity("1 mm"))
        self.assertEqual(sheet.G6, Units.Quantity("15 mm"))

        self.assertTrue(
            sheet.H1.startswith("ERR: Quantity::operator +=(): Unit mismatch in plus operation")
        )
        self.assertTrue(
            sheet.H2.startswith(
                "ERR: Quantity::operator <(): quantities need to have same unit to compare"
            )
        )
        self.assertTrue(
            sheet.H3.startswith(
                "ERR: Quantity::operator >(): quantities need to have same unit to compare"
            )
        )
        self.assertEqual(sheet.H4, 4)
        self.assertTrue(
            sheet.H5.startswith("ERR: Quantity::operator -(): Unit mismatch in minus operation")
        )
        self.assertTrue(
            sheet.H6.startswith("ERR: Quantity::operator +=(): Unit mismatch in plus operation")
        )

    def assertMostlyEqual(self, a, b):
        if type(a) is Units.Quantity:
            self.assertTrue(math.fabs(a.Value - b.Value) < 1e-14)
            self.assertTrue(a.Unit == b.Unit)
        else:
            self.assertTrue(math.fabs(a - b) < 1e-14)

    def testFunctions(self):
        """Test all built-in simple functions"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A1", "=cos(60)")  # Cos
        sheet.set("B1", "=cos(60deg)")
        sheet.set("C1", "=cos(pi / 2 * 1rad)")
        sheet.set("A2", "=sin(30)")  # Sin
        sheet.set("B2", "=sin(30deg)")
        sheet.set("C2", "=sin(pi / 6 * 1rad)")
        sheet.set("A3", "=tan(45)")  # Tan
        sheet.set("B3", "=tan(45deg)")
        sheet.set("C3", "=tan(pi / 4 * 1rad)")
        sheet.set("A4", "=abs(3)")  # Abs
        sheet.set("B4", "=abs(-3)")
        sheet.set("C4", "=abs(-3mm)")
        sheet.set("A5", "=exp(3)")  # Exp
        sheet.set("B5", "=exp(-3)")
        sheet.set("C5", "=exp(-3mm)")
        sheet.set("A6", "=log(3)")  # Log
        sheet.set("B6", "=log(-3)")
        sheet.set("C6", "=log(-3mm)")
        sheet.set("A7", "=log10(10)")  # Log10
        sheet.set("B7", "=log10(-3)")
        sheet.set("C7", "=log10(-3mm)")
        sheet.set("A8", "=round(3.4)")  # Round
        sheet.set("B8", "=round(3.6)")
        sheet.set("C8", "=round(-3.4)")
        sheet.set("D8", "=round(-3.6)")
        sheet.set("E8", "=round(3.4mm)")
        sheet.set("F8", "=round(3.6mm)")
        sheet.set("G8", "=round(-3.4mm)")
        sheet.set("H8", "=round(-3.6mm)")
        sheet.set("A9", "=trunc(3.4)")  # Trunc
        sheet.set("B9", "=trunc(3.6)")
        sheet.set("C9", "=trunc(-3.4)")
        sheet.set("D9", "=trunc(-3.6)")
        sheet.set("E9", "=trunc(3.4mm)")
        sheet.set("F9", "=trunc(3.6mm)")
        sheet.set("G9", "=trunc(-3.4mm)")
        sheet.set("H9", "=trunc(-3.6mm)")
        sheet.set("A10", "=ceil(3.4)")  # Ceil
        sheet.set("B10", "=ceil(3.6)")
        sheet.set("C10", "=ceil(-3.4)")
        sheet.set("D10", "=ceil(-3.6)")
        sheet.set("E10", "=ceil(3.4mm)")
        sheet.set("F10", "=ceil(3.6mm)")
        sheet.set("G10", "=ceil(-3.4mm)")
        sheet.set("H10", "=ceil(-3.6mm)")
        sheet.set("A11", "=floor(3.4)")  # Floor
        sheet.set("B11", "=floor(3.6)")
        sheet.set("C11", "=floor(-3.4)")
        sheet.set("D11", "=floor(-3.6)")
        sheet.set("E11", "=floor(3.4mm)")
        sheet.set("F11", "=floor(3.6mm)")
        sheet.set("G11", "=floor(-3.4mm)")
        sheet.set("H11", "=floor(-3.6mm)")
        sheet.set("A12", "=asin(0.5)")  # Asin
        sheet.set("B12", "=asin(0.5mm)")
        sheet.set("A13", "=acos(0.5)")  # Acos
        sheet.set("B13", "=acos(0.5mm)")
        sheet.set("A14", "=atan(sqrt(3))")  # Atan
        sheet.set("B14", "=atan(0.5mm)")
        sheet.set("A15", "=sinh(0.5)")  # Sinh
        sheet.set("B15", "=sinh(0.5mm)")
        sheet.set("A16", "=cosh(0.5)")  # Cosh
        sheet.set("B16", "=cosh(0.5mm)")
        sheet.set("A17", "=tanh(0.5)")  # Tanh
        sheet.set("B17", "=tanh(0.5mm)")
        sheet.set("A18", "=sqrt(4)")  # Sqrt
        sheet.set("B18", "=sqrt(4mm^2)")
        sheet.set("A19", "=mod(7; 4)")  # Mod
        sheet.set("B19", "=mod(-7; 4)")
        sheet.set("C19", "=mod(7mm; 4)")
        sheet.set("D19", "=mod(7mm; 4mm)")
        sheet.set("A20", "=atan2(3; 3)")  # Atan2
        sheet.set("B20", "=atan2(-3; 3)")
        sheet.set("C20", "=atan2(3mm; 3)")
        sheet.set("D20", "=atan2(3mm; 3mm)")
        sheet.set("A21", "=pow(7; 4)")  # Pow
        sheet.set("B21", "=pow(-7; 4)")
        sheet.set("C21", "=pow(7mm; 4)")
        sheet.set("D21", "=pow(7mm; 4mm)")
        sheet.set("A23", "=hypot(3; 4)")  # Hypot
        sheet.set("B23", "=hypot(-3; 4)")
        sheet.set("C23", "=hypot(3mm; 4)")
        sheet.set("D23", "=hypot(3mm; 4mm)")
        sheet.set("A24", "=hypot(3; 4; 5)")  # Hypot
        sheet.set("B24", "=hypot(-3; 4; 5)")
        sheet.set("C24", "=hypot(3mm; 4; 5)")
        sheet.set("D24", "=hypot(3mm; 4mm; 5mm)")
        sheet.set("A26", "=cath(5; 3)")  # Cath
        sheet.set("B26", "=cath(-5; 3)")
        sheet.set("C26", "=cath(5mm; 3)")
        sheet.set("D26", "=cath(5mm; 3mm)")

        l = math.sqrt(5 * 5 + 4 * 4 + 3 * 3)
        sheet.set("A27", "=cath(%0.15f; 5; 4)" % l)  # Cath
        sheet.set("B27", "=cath(%0.15f; -5; 4)" % l)
        sheet.set("C27", "=cath(%0.15f mm; 5mm; 4)" % l)
        sheet.set("D27", "=cath(%0.15f mm; 5mm; 4mm)" % l)

        self.doc.recompute()
        self.assertMostlyEqual(sheet.A1, 0.5)  # Cos
        self.assertMostlyEqual(sheet.B1, 0.5)
        self.assertMostlyEqual(sheet.C1, 0)
        self.assertMostlyEqual(sheet.A2, 0.5)  # Sin
        self.assertMostlyEqual(sheet.B2, 0.5)
        self.assertMostlyEqual(sheet.C2, 0.5)
        self.assertMostlyEqual(sheet.A3, 1)  # Tan
        self.assertMostlyEqual(sheet.B3, 1)
        self.assertMostlyEqual(sheet.C3, 1)
        self.assertMostlyEqual(sheet.A4, 3)  # Abs
        self.assertMostlyEqual(sheet.B4, 3)
        self.assertMostlyEqual(sheet.C4, Units.Quantity("3 mm"))
        self.assertMostlyEqual(sheet.A5, math.exp(3))  # Exp
        self.assertMostlyEqual(sheet.B5, math.exp(-3))
        self.assertTrue(sheet.C5.startswith("ERR: Unit must be empty."))
        self.assertMostlyEqual(sheet.A6, math.log(3))  # Log
        self.assertTrue(math.isnan(sheet.B6))
        self.assertTrue(sheet.C6.startswith("ERR: Unit must be empty."))
        self.assertMostlyEqual(sheet.A7, math.log10(10))  # Log10
        self.assertTrue(math.isnan(sheet.B7))
        self.assertTrue(sheet.C7.startswith("ERR: Unit must be empty."))
        self.assertMostlyEqual(sheet.A8, 3)  # Round
        self.assertMostlyEqual(sheet.B8, 4)
        self.assertMostlyEqual(sheet.C8, -3)
        self.assertMostlyEqual(sheet.D8, -4)
        self.assertEqual(sheet.E8, Units.Quantity("3 mm"))
        self.assertEqual(sheet.F8, Units.Quantity("4 mm"))
        self.assertEqual(sheet.G8, Units.Quantity("-3 mm"))
        self.assertEqual(sheet.H8, Units.Quantity("-4 mm"))
        self.assertMostlyEqual(sheet.A9, 3)  # Trunc
        self.assertMostlyEqual(sheet.B9, 3)
        self.assertMostlyEqual(sheet.C9, -3)
        self.assertMostlyEqual(sheet.D9, -3)
        self.assertEqual(sheet.E9, Units.Quantity("3 mm"))
        self.assertEqual(sheet.F9, Units.Quantity("3 mm"))
        self.assertEqual(sheet.G9, Units.Quantity("-3 mm"))
        self.assertEqual(sheet.H9, Units.Quantity("-3 mm"))
        self.assertMostlyEqual(sheet.A10, 4)  # Ceil
        self.assertMostlyEqual(sheet.B10, 4)
        self.assertMostlyEqual(sheet.C10, -3)
        self.assertMostlyEqual(sheet.D10, -3)
        self.assertMostlyEqual(sheet.E10, Units.Quantity("4 mm"))
        self.assertMostlyEqual(sheet.F10, Units.Quantity("4 mm"))
        self.assertMostlyEqual(sheet.G10, Units.Quantity("-3 mm"))
        self.assertMostlyEqual(sheet.H10, Units.Quantity("-3 mm"))
        self.assertMostlyEqual(sheet.A11, 3)  # Floor
        self.assertMostlyEqual(sheet.B11, 3)
        self.assertMostlyEqual(sheet.C11, -4)
        self.assertMostlyEqual(sheet.D11, -4)
        self.assertMostlyEqual(sheet.E11, Units.Quantity("3 mm"))
        self.assertMostlyEqual(sheet.F11, Units.Quantity("3 mm"))
        self.assertMostlyEqual(sheet.G11, Units.Quantity("-4 mm"))
        self.assertMostlyEqual(sheet.H11, Units.Quantity("-4 mm"))
        self.assertMostlyEqual(sheet.A12, Units.Quantity("30 deg"))  # Asin
        self.assertTrue(sheet.B12.startswith("ERR: Unit must be empty."))
        self.assertMostlyEqual(sheet.A13, Units.Quantity("60 deg"))  # Acos
        self.assertTrue(sheet.B13.startswith("ERR: Unit must be empty."))
        self.assertMostlyEqual(sheet.A14, Units.Quantity("60 deg"))  # Atan
        self.assertTrue(sheet.B14.startswith("ERR: Unit must be empty."))
        self.assertMostlyEqual(sheet.A15, math.sinh(0.5))  # Sinh
        self.assertTrue(sheet.B15.startswith("ERR: Unit must be empty."))
        self.assertMostlyEqual(sheet.A16, math.cosh(0.5))  # Cosh
        self.assertTrue(sheet.B16.startswith("ERR: Unit must be empty."))
        self.assertMostlyEqual(sheet.A17, math.tanh(0.5))  # Tanh
        self.assertTrue(sheet.B17.startswith("ERR: Unit must be empty."))
        self.assertMostlyEqual(sheet.A18, 2)  # Sqrt
        self.assertMostlyEqual(sheet.B18, Units.Quantity("2 mm"))
        self.assertMostlyEqual(sheet.A19, 3)  # Mod
        self.assertMostlyEqual(sheet.B19, -3)
        self.assertMostlyEqual(sheet.C19, Units.Quantity("3 mm"))
        self.assertEqual(sheet.D19, 3)
        self.assertMostlyEqual(sheet.A20, Units.Quantity("45 deg"))  # Atan2
        self.assertMostlyEqual(sheet.B20, Units.Quantity("-45 deg"))
        self.assertTrue(sheet.C20.startswith("ERR: Units must be equal"))
        self.assertMostlyEqual(sheet.D20, Units.Quantity("45 deg"))
        self.assertMostlyEqual(sheet.A21, 2401)  # Pow
        self.assertMostlyEqual(sheet.B21, 2401)
        self.assertMostlyEqual(sheet.C21, Units.Quantity("2401mm^4"))
        self.assertTrue(sheet.D21.startswith("ERR: Exponent is not allowed to have a unit."))
        self.assertMostlyEqual(sheet.A23, 5)  # Hypot
        self.assertMostlyEqual(sheet.B23, 5)
        self.assertTrue(sheet.C23.startswith("ERR: Units must be equal"))
        self.assertMostlyEqual(sheet.D23, Units.Quantity("5mm"))

        l = math.sqrt(3 * 3 + 4 * 4 + 5 * 5)
        self.assertMostlyEqual(sheet.A24, l)  # Hypot
        self.assertMostlyEqual(sheet.B24, l)
        self.assertTrue(sheet.C24.startswith("ERR: Units must be equal"))
        self.assertMostlyEqual(sheet.D24, Units.Quantity("7.07106781186548 mm"))
        self.assertMostlyEqual(sheet.A26, 4)  # Cath
        self.assertMostlyEqual(sheet.B26, 4)
        self.assertTrue(sheet.C26.startswith("ERR: Units must be equal"))
        self.assertMostlyEqual(sheet.D26, Units.Quantity("4mm"))

        l = math.sqrt(5 * 5 + 4 * 4 + 3 * 3)
        l = math.sqrt(l * l - 5 * 5 - 4 * 4)
        self.assertMostlyEqual(sheet.A27, l)  # Cath
        self.assertMostlyEqual(sheet.B27, l)
        self.assertTrue(sheet.C27.startswith("ERR: Units must be equal"))
        self.assertMostlyEqual(sheet.D27, Units.Quantity("3 mm"))

    def testRelationalOperators(self):
        """Test relational operators"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        # All should be 1 as result
        sheet.set("A1", "=1 == 1     ? 1 : 0")
        sheet.set("A2", "=1 != 1     ? 0 : 1")
        sheet.set("A3", "=1e9 == 1e9 ? 1 : 0")
        sheet.set("A4", "=1e9 != 1e9 ? 0 : 1")
        sheet.set("A5", "=1 > 1      ? 0 : 1")
        sheet.set("A6", "=2 > 1      ? 1 : 0")
        sheet.set("A7", "=1 > 2      ? 0 : 1")
        sheet.set("A8", "=1 < 1      ? 0 : 1")
        sheet.set("A9", "=1 < 2      ? 1 : 0")
        sheet.set("A10", "=2 < 1      ? 0 : 1")
        sheet.set("A11", "=1 >= 1     ? 1 : 0")
        sheet.set("A12", "=2 >= 1     ? 1 : 0")
        sheet.set("A13", "=1 >= 2     ? 0 : 1")
        sheet.set("A14", "=1 <= 1     ? 1 : 1")
        sheet.set("A15", "=1 <= 2     ? 1 : 0")
        sheet.set("A16", "=2 <= 1     ? 0 : 1")
        sheet.set("A17", "=1 >= 1.000000000000001 ? 0 : 1")
        sheet.set("A18", "=1 >= 1.0000000000000001 ? 1 : 0")
        sheet.set("A19", "=1 <= 1.000000000000001 ? 1 : 0")
        sheet.set("A20", "=1 <= 1.0000000000000001 ? 1 : 0")
        sheet.set("A21", "=1 == 1.000000000000001 ? 0 : 1")
        sheet.set("A22", "=1 == 1.0000000000000001 ? 1 : 0")
        sheet.set("A23", "=1 != 1.000000000000001 ? 1 : 0")
        sheet.set("A24", "=1 != 1.0000000000000001 ? 0 : 1")

        self.doc.recompute()
        self.assertEqual(sheet.A1, 1)
        self.assertEqual(sheet.A2, 1)
        self.assertEqual(sheet.A3, 1)
        self.assertEqual(sheet.A4, 1)
        self.assertEqual(sheet.A5, 1)
        self.assertEqual(sheet.A6, 1)
        self.assertEqual(sheet.A7, 1)
        self.assertEqual(sheet.A8, 1)
        self.assertEqual(sheet.A9, 1)
        self.assertEqual(sheet.A10, 1)
        self.assertEqual(sheet.A11, 1)
        self.assertEqual(sheet.A12, 1)
        self.assertEqual(sheet.A13, 1)
        self.assertEqual(sheet.A14, 1)
        self.assertEqual(sheet.A15, 1)
        self.assertEqual(sheet.A16, 1)
        self.assertEqual(sheet.A17, 1)
        self.assertEqual(sheet.A18, 1)
        self.assertEqual(sheet.A19, 1)
        self.assertEqual(sheet.A20, 1)
        self.assertEqual(sheet.A21, 1)
        self.assertEqual(sheet.A22, 1)
        self.assertEqual(sheet.A23, 1)
        self.assertEqual(sheet.A24, 1)

    def testUnits(self):
        """Units -- test unit calculations."""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A1", "=2mm + 3mm")
        sheet.set("A2", "=2mm - 3mm")
        sheet.set("A3", "=2mm * 3mm")
        sheet.set("A4", "=4mm / 2mm")
        sheet.set("A5", "=(4mm)^2")
        sheet.set("A6", "=5(mm^2)")
        sheet.set("A7", "=5mm^2")  #  ^2 operates on whole number
        sheet.set("A8", "=5")
        sheet.set("A9", "=5*1/K")  # Currently fails
        sheet.set("A10", "=5 K^-1")  # Currently fails
        sheet.set("A11", "=9.8 m/s^2")  # Currently fails
        sheet.setDisplayUnit("A8", "1/K")
        self.doc.recompute()
        self.assertEqual(sheet.A1, Units.Quantity("5mm"))
        self.assertEqual(sheet.A2, Units.Quantity("-1 mm"))
        self.assertEqual(sheet.A3, Units.Quantity("6 mm^2"))
        self.assertEqual(sheet.A4, Units.Quantity("2"))
        self.assertEqual(sheet.A5, Units.Quantity("16 mm^2"))
        self.assertEqual(sheet.A6, Units.Quantity("5 mm^2"))
        self.assertEqual(sheet.A7, Units.Quantity("5 mm^2"))
        self.assertEqual(sheet.A8, Units.Quantity("5"))
        self.assertEqual(sheet.A9, Units.Quantity("5 K^-1"))
        self.assertEqual(sheet.A10, Units.Quantity("5 K^-1"))
        self.assertEqual(sheet.A11, Units.Quantity("9.8 m/s^2"))

    def testPrecedence(self):
        """Precedence -- test precedence for relational operators and conditional operator."""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A1", "=1 < 2 ? 3 : 4")
        sheet.set("A2", "=1 + 2 < 3 + 4 ? 5 + 6 : 7 + 8")
        sheet.set("A3", "=1 + 2 * 1 < 3 + 4 ? 5 * 2 + 6 * 3 + 2 ^ 4 : 7 * 2 + 8 * 3 + 2 ^ 3")
        sheet.set("A4", "=123")
        sheet.set("A5", "=123 + 321")
        sheet.set("A6", "=123 * 2 + 321")
        sheet.set("A7", "=123 * 2 + 333 / 3")
        sheet.set("A8", "=123 * (2 + 321)")
        sheet.set("A9", "=3 ^ 4")
        sheet.set("A10", "=3 ^ 4 * 2")
        sheet.set("A11", "=3 ^ (4 * 2)")
        sheet.set("A12", "=3 ^ 4 + 4")
        sheet.set("A13", "=1 + 4 / 2 + 5")
        sheet.set("A14", "=(3 + 6) / (1 + 2)")
        sheet.set("A15", "=1 * 2 / 3 * 4")
        sheet.set("A16", "=(1 * 2) / (3 * 4)")
        # Test associativity
        sheet.set(
            "A17", "=3 ^ 4 ^ 2"
        )  # exponentiation is left-associative; to follow excel, openoffice, matlab, octave
        sheet.set("A18", "=3 ^ (4 ^ 2)")  # exponentiation is left-associative
        sheet.set("A19", "=(3 ^ 4) ^ 2")  # exponentiation is left-associative
        sheet.set("A20", "=3 + 4 + 2")
        sheet.set("A21", "=3 + (4 + 2)")
        sheet.set("A22", "=(3 + 4) + 2")
        sheet.set("A23", "=3 - 4 - 2")
        sheet.set("A24", "=3 - (4 - 2)")
        sheet.set("A25", "=(3 - 4) - 2")
        sheet.set("A26", "=3 * 4 * 2")
        sheet.set("A27", "=3 * (4 * 2)")
        sheet.set("A28", "=(3 * 4) * 2")
        sheet.set("A29", "=3 / 4 / 2")
        sheet.set("A30", "=3 / (4 / 2)")
        sheet.set("A31", "=(3 / 4) / 2")
        sheet.set("A32", "=pi * 3")
        sheet.set("A33", "=A32 / 3")
        sheet.set("A34", "=1 < 2 ? <<A>> : <<B>>")
        sheet.set("A35", "=min(A32:A33)")
        sheet.set("A36", "=(1 < 2 ? 0 : 1) * 3")
        sheet.set("A37", "=8/(2^2*2)")
        sheet.set("A38", "=(2^2*2)/8")
        sheet.set("A39", "=2^(2*2)/8")
        sheet.set("A40", "=8/2^(2*2)")
        sheet.set("A41", "=-1")
        sheet.set("A42", "=-(1)")
        sheet.set("A43", "=-(1 + 1)")
        sheet.set("A44", "=-(1 - 1)")
        sheet.set("A45", "=-(-1 + 1)")
        sheet.set("A46", "=-(-1 + -1)")
        sheet.set("A47", "=+1")
        sheet.set("A48", "=+(1)")
        sheet.set("A49", "=+(1 + 1)")
        sheet.set("A50", "=+(1 - 1)")
        sheet.set("A51", "=+(-1 + 1)")
        sheet.set("A52", "=+(-1 + -1)")

        self.doc.addObject("Part::Cylinder", "Cylinder")
        # We cannot use Thickness, as this feature requires a source shape,
        # otherwise it will cause recomputation failure. The new logic of
        # App::Document will not continue recompute any dependent objects

        #  self.doc.addObject("Part::Thickness", "Pipe")
        self.doc.addObject("Part::Box", "Box")
        self.doc.Box.Length = 1

        sheet.set("B1", "101")
        sheet.set("A53", "=-(-(B1-1)/2)")
        sheet.set("A54", '=-(Cylinder.Radius + Box.Length - 1"/2)')

        self.doc.recompute()
        self.assertEqual(sheet.getContents("A1"), "=1 < 2 ? 3 : 4")
        self.assertEqual(sheet.getContents("A2"), "=1 + 2 < 3 + 4 ? 5 + 6 : 7 + 8")
        self.assertEqual(
            sheet.getContents("A3"),
            "=1 + 2 * 1 < 3 + 4 ? 5 * 2 + 6 * 3 + 2 ^ 4 : 7 * 2 + 8 * 3 + 2 ^ 3",
        )
        self.assertEqual(sheet.A1, 3)
        self.assertEqual(sheet.A2, 11)
        self.assertEqual(sheet.A3, 44)
        self.assertEqual(sheet.A4, 123)
        self.assertEqual(sheet.A5, 444)
        self.assertEqual(sheet.A6, 567)
        self.assertEqual(sheet.A7, 357)
        self.assertEqual(sheet.A8, 39729)
        self.assertEqual(sheet.A9, 81)
        self.assertEqual(sheet.A10, 162)
        self.assertEqual(sheet.A11, 6561)
        self.assertEqual(sheet.A12, 85)
        self.assertEqual(sheet.A13, 8)
        self.assertEqual(sheet.A14, 3)
        self.assertEqual(sheet.A15, 8.0 / 3)
        self.assertEqual(sheet.A16, 1.0 / 6)
        self.assertEqual(sheet.A17, 6561)
        self.assertEqual(sheet.A18, 43046721)
        self.assertEqual(sheet.A19, 6561)
        self.assertEqual(sheet.A20, 9)
        self.assertEqual(sheet.A21, 9)
        self.assertEqual(sheet.A22, 9)
        self.assertEqual(sheet.A23, -3)
        self.assertEqual(sheet.A24, 1)
        self.assertEqual(sheet.A25, -3)
        self.assertEqual(sheet.A26, 24)
        self.assertEqual(sheet.A27, 24)
        self.assertEqual(sheet.A28, 24)
        self.assertEqual(sheet.A29, 3.0 / 8)
        self.assertEqual(sheet.A30, 3.0 / 2)
        self.assertEqual(sheet.A31, 3.0 / 8)
        self.assertEqual(sheet.A37, 1)
        self.assertEqual(sheet.A38, 1)
        self.assertEqual(sheet.A39, 2)
        self.assertEqual(sheet.A40, 0.5)
        self.assertEqual(sheet.A41, -1)
        self.assertEqual(sheet.A42, -1)
        self.assertEqual(sheet.A43, -2)
        self.assertEqual(sheet.A44, 0)
        self.assertEqual(sheet.A45, 0)
        self.assertEqual(sheet.A46, 2)
        self.assertEqual(sheet.A47, 1)
        self.assertEqual(sheet.A48, 1)
        self.assertEqual(sheet.A49, 2)
        self.assertEqual(sheet.A50, 0)
        self.assertEqual(sheet.A51, 0)
        self.assertEqual(sheet.A52, -2)
        self.assertEqual(sheet.A53, 50)
        self.assertEqual(sheet.A54, Units.Quantity("9.7mm"))
        self.assertEqual(sheet.getContents("A1"), "=1 < 2 ? 3 : 4")
        self.assertEqual(sheet.getContents("A2"), "=1 + 2 < 3 + 4 ? 5 + 6 : 7 + 8")
        self.assertEqual(
            sheet.getContents("A3"),
            "=1 + 2 * 1 < 3 + 4 ? 5 * 2 + 6 * 3 + 2 ^ 4 : 7 * 2 + 8 * 3 + 2 ^ 3",
        )
        self.assertEqual(sheet.getContents("A4"), "123")
        self.assertEqual(sheet.getContents("A5"), "=123 + 321")
        self.assertEqual(sheet.getContents("A6"), "=123 * 2 + 321")
        self.assertEqual(sheet.getContents("A7"), "=123 * 2 + 333 / 3")
        self.assertEqual(sheet.getContents("A8"), "=123 * (2 + 321)")
        self.assertEqual(sheet.getContents("A9"), "=3 ^ 4")
        self.assertEqual(sheet.getContents("A10"), "=3 ^ 4 * 2")
        self.assertEqual(sheet.getContents("A11"), "=3 ^ (4 * 2)")
        self.assertEqual(sheet.getContents("A12"), "=3 ^ 4 + 4")
        self.assertEqual(sheet.getContents("A13"), "=1 + 4 / 2 + 5")
        self.assertEqual(sheet.getContents("A14"), "=(3 + 6) / (1 + 2)")
        self.assertEqual(sheet.getContents("A15"), "=1 * 2 / 3 * 4")
        self.assertEqual(sheet.getContents("A16"), "=1 * 2 / (3 * 4)")
        self.assertEqual(sheet.getContents("A17"), "=3 ^ 4 ^ 2")
        self.assertEqual(sheet.getContents("A18"), "=3 ^ (4 ^ 2)")
        self.assertEqual(sheet.getContents("A19"), "=3 ^ 4 ^ 2")
        self.assertEqual(sheet.getContents("A20"), "=3 + 4 + 2")
        self.assertEqual(sheet.getContents("A21"), "=3 + 4 + 2")
        self.assertEqual(sheet.getContents("A22"), "=3 + 4 + 2")
        self.assertEqual(sheet.getContents("A23"), "=3 - 4 - 2")
        self.assertEqual(sheet.getContents("A24"), "=3 - (4 - 2)")
        self.assertEqual(sheet.getContents("A25"), "=3 - 4 - 2")
        self.assertEqual(sheet.getContents("A26"), "=3 * 4 * 2")
        self.assertEqual(sheet.getContents("A27"), "=3 * 4 * 2")
        self.assertEqual(sheet.getContents("A28"), "=3 * 4 * 2")
        self.assertEqual(sheet.getContents("A29"), "=3 / 4 / 2")
        self.assertEqual(sheet.getContents("A30"), "=3 / (4 / 2)")
        self.assertEqual(sheet.getContents("A31"), "=3 / 4 / 2")
        self.assertEqual(sheet.getContents("A32"), "=pi * 3")
        self.assertEqual(sheet.getContents("A33"), "=A32 / 3")
        self.assertEqual(sheet.getContents("A34"), "=1 < 2 ? <<A>> : <<B>>")
        self.assertEqual(sheet.getContents("A35"), "=min(A32:A33)")
        self.assertEqual(sheet.getContents("A36"), "=(1 < 2 ? 0 : 1) * 3")
        self.assertEqual(sheet.getContents("A37"), "=8 / (2 ^ 2 * 2)")
        self.assertEqual(sheet.getContents("A38"), "=2 ^ 2 * 2 / 8")
        self.assertEqual(sheet.getContents("A39"), "=2 ^ (2 * 2) / 8")
        self.assertEqual(sheet.getContents("A40"), "=8 / 2 ^ (2 * 2)")
        self.assertEqual(sheet.getContents("A41"), "=-1")
        self.assertEqual(sheet.getContents("A42"), "=-1")
        self.assertEqual(sheet.getContents("A43"), "=-(1 + 1)")
        self.assertEqual(sheet.getContents("A44"), "=-(1 - 1)")
        self.assertEqual(sheet.getContents("A45"), "=-(-1 + 1)")
        self.assertEqual(sheet.getContents("A46"), "=-(-1 + -1)")
        self.assertEqual(sheet.getContents("A47"), "=+1")
        self.assertEqual(sheet.getContents("A48"), "=+1")
        self.assertEqual(sheet.getContents("A49"), "=+(1 + 1)")
        self.assertEqual(sheet.getContents("A50"), "=+(1 - 1)")
        self.assertEqual(sheet.getContents("A51"), "=+(-1 + 1)")
        self.assertEqual(sheet.getContents("A52"), "=+(-1 + -1)")

    def testNumbers(self):
        """Test different numbers"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A1", "1")
        sheet.set("A2", "1.5")
        sheet.set("A3", ".5")
        sheet.set("A4", "1e2")
        sheet.set("A5", "1E2")
        sheet.set("A6", "1e-2")
        sheet.set("A7", "1E-2")
        sheet.set("A8", "1.5e2")
        sheet.set("A9", "1.5E2")
        sheet.set("A10", "1.5e-2")
        sheet.set("A11", "1.5E-2")
        sheet.set("A12", ".5e2")
        sheet.set("A13", ".5E2")
        sheet.set("A14", ".5e-2")
        sheet.set("A15", ".5E-2")
        sheet.set("A16", "1/1")
        sheet.set("A17", "1/2")
        sheet.set("A18", "2/4")
        self.doc.recompute()
        self.assertEqual(sheet.A1, 1)
        self.assertEqual(sheet.A2, 1.5)
        self.assertEqual(sheet.A3, 0.5)
        self.assertEqual(sheet.A4, 1e2)
        self.assertEqual(sheet.A5, 1e2)
        self.assertEqual(sheet.A6, 1e-2)
        self.assertEqual(sheet.A7, 1e-2)
        self.assertEqual(sheet.A8, 1.5e2)
        self.assertEqual(sheet.A9, 1.5e2)
        self.assertEqual(sheet.A10, 1.5e-2)
        self.assertEqual(sheet.A11, 1.5e-2)
        self.assertEqual(sheet.A12, 0.5e2)
        self.assertEqual(sheet.A13, 0.5e2)
        self.assertEqual(sheet.A14, 0.5e-2)
        self.assertEqual(sheet.A15, 0.5e-2)
        self.assertEqual(sheet.A16, 1)
        self.assertEqual(sheet.A17, 0.5)
        self.assertEqual(sheet.A18, 0.5)

    def testQuantitiesAndFractionsAsNumbers(self):
        """Test quantities and simple fractions as numbers"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A1", "1mm")
        sheet.set("A2", "1/2")
        sheet.set("A3", "4mm/2")
        sheet.set("A4", "2/mm")
        sheet.set("A5", "4/2mm")
        sheet.set("A6", "6mm/3s")
        self.doc.recompute()
        self.assertEqual(sheet.A1, Units.Quantity("1 mm"))
        self.assertEqual(sheet.A2, 0.5)
        self.assertEqual(sheet.A3, Units.Quantity('2 mm'))
        # To avoid ambiguity of unit and identifier, the parser has been changed
        # to only recognize unit if it follows a number. So, 2/mm will no longer
        # be parsed as 2/1mm, but only consider mm as an identifier (i.e.
        # property reference). 
        #
        #  self.assertEqual(sheet.A4, Units.Quantity('2 1/mm'))
        self.assertEqual(sheet.A4, '2/mm')
        self.assertEqual(sheet.A5, Units.Quantity('2 1/mm'))
        self.assertEqual(sheet.A6, Units.Quantity('2 mm/s'))

    def testRemoveRows(self):
        """Removing rows -- check renaming of internal cells"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A3", "123")
        sheet.set("A1", "=A3")
        sheet.removeRows("2", 1)
        self.assertEqual(sheet.getContents("A1"), "=A2")

    def testInsertRows(self):
        """Inserting rows -- check renaming of internal cells"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("B1", "=B2")
        sheet.set("B2", "124")
        # Calling getContents() here activates ObjectIdentifier internal cache,
        # which needs to be tested as well.
        self.assertEqual(sheet.getContents("B1"), "=B2")
        sheet.insertRows("2", 1)
        self.assertEqual(sheet.getContents("B1"), "=B3")

    def testIssue3225(self):
        """Inserting rows -- check renaming of internal cells"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("B2", "25")
        sheet.set("B3", "=B2")
        sheet.insertRows("2", 1)
        self.assertEqual(sheet.getContents("B4"), "=B3")

    def testRenameAlias(self):
        """Test renaming of alias1 to alias2 in a spreadsheet"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("B1", "124")
        sheet.setAlias("B1", "alias1")
        sheet.set("B2", "=alias1")
        self.doc.recompute()
        self.assertEqual(sheet.get("alias1"), 124)
        self.assertEqual(sheet.get("B1"), 124)
        self.assertEqual(sheet.get("B2"), 124)
        sheet.setAlias("B1", "alias2")
        self.doc.recompute()
        self.assertEqual(sheet.get("alias2"), 124)
        self.assertEqual(sheet.getContents("B2"), "=alias2")

    def testRenameAlias2(self):
        """Test renaming of alias1 to alias2 in a spreadsheet, when referenced from another object"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("B1", "124")
        sheet.setAlias("B1", "alias1")
        box = self.doc.addObject("Part::Box", "Box")
        box.setExpression("Length", "Spreadsheet.alias1")
        sheet.setAlias("B1", "alias2")
        self.assertEqual(box.ExpressionEngine[0][1], "Spreadsheet.alias2")

    def testRenameAlias3(self):
        """Test renaming of document object referenced from another object"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("B1", "124")
        sheet.setAlias("B1", "alias1")
        box = self.doc.addObject("Part::Box", "Box")
        box.setExpression("Length", "Spreadsheet.alias1")
        box2 = self.doc.addObject("Part::Box", "Box")
        box2.setExpression("Length", "<<Spreadsheet>>.alias1")
        sheet.Label = "Params"
        self.assertEqual(box.ExpressionEngine[0][1], "Spreadsheet.alias1")
        self.assertEqual(box2.ExpressionEngine[0][1], "<<Params>>.alias1")

    def testAlias(self):
        """Playing with aliases"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Calc")
        sheet.setAlias("A1", "Test")
        self.assertEqual(sheet.getAlias("A1"), "Test")

        sheet.set("A1", "4711")
        self.doc.recompute()
        self.assertEqual(sheet.get("Test"), 4711)
        self.assertEqual(sheet.get("Test"), sheet.get("A1"))

    def testAmbiguousAlias(self):
        """Try to set the same alias twice (bug #2402)"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Calc")
        sheet.setAlias("A1", "Test")
        try:
            sheet.setAlias("A2", "Test")
            self.fail("An ambiguous alias was set which shouldn't be allowed")
        except Exception:
            self.assertEqual(sheet.getAlias("A2"), None)

    def testClearAlias(self):
        """This was causing a crash"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Calc")
        sheet.setAlias("A1", "Test")
        sheet.setAlias("A1", "")
        self.assertEqual(sheet.getAlias("A1"), None)

    def testSetInvalidAlias(self):
        """Try to use a cell address as alias name"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Calc")
        try:
            sheet.setAlias("A1", "B1")
        except Exception:
            self.assertEqual(sheet.getAlias("A1"), None)
        else:
            self.fail("A cell address was used as alias which shouldn't be allowed")

    def testSetInvalidAlias2(self):
        """Try to use a unit (reserved word) as alias name"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Calc")
        try:
            sheet.setAlias("A1", "mA")
        except Exception:
            self.fail("A unit (reserved word) was used as alias which should be allowed by now")
        else:
            self.assertEqual(sheet.getAlias("A1"), "mA")

    def testPlacementName(self):
        """Object name is equal to property name (bug #2389)"""
        if not FreeCAD.GuiUp:
            return

        import FreeCADGui

        o = self.doc.addObject("Part::FeaturePython", "Placement")
        FreeCADGui.Selection.addSelection(o)

    def testInvoluteGear(self):
        """Support of boolean or integer values"""
        try:
            import InvoluteGearFeature
        except ImportError:
            return
        InvoluteGearFeature.makeInvoluteGear("InvoluteGear")
        self.doc.recompute()
        sketch = self.doc.addObject("Sketcher::SketchObject", "Sketch")
        sketch.addGeometry(Part.LineSegment(v(0, 0, 0), v(10, 10, 0)), False)
        sketch.addConstraint(Sketcher.Constraint("Distance", 0, 65.285388))
        sketch.setExpression("Constraints[0]", "InvoluteGear.NumberOfTeeth")
        self.doc.recompute()
        self.assertIn("Up-to-date", sketch.State)

    def testSketcher(self):
        """Mixup of Label and Name (bug #2407)"""
        sketch = self.doc.addObject("Sketcher::SketchObject", "Sketch")
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.setAlias("A1", "Length")
        self.doc.recompute()
        sheet.set("A1", "47,11")
        self.doc.recompute()

        index = sketch.addGeometry(Part.LineSegment(v(0, 0, 0), v(10, 10, 0)), False)
        sketch.addConstraint(Sketcher.Constraint("Distance", index, 14.0))
        self.doc.recompute()
        sketch.setExpression("Constraints[0]", "<<Spreadsheet>>.Length")
        self.doc.recompute()
        sheet.Label = "Calc"
        self.doc.recompute()
        self.assertEqual(sketch.ExpressionEngine[0][1], "<<Calc>>.Length")
        self.assertIn("Up-to-date", sketch.State)

    def testCrossDocumentLinks(self):
        """Expressions across files are not saved (bug #2442)"""

        # Create a box
        box = self.doc.addObject("Part::Box", "Box")

        # Create a second document with a cylinder
        doc2 = FreeCAD.newDocument()
        cylinder = doc2.addObject("Part::Cylinder", "Cylinder")
        cylinder.setExpression("Radius", "cube#Cube.Height")

        # Save and close first document
        self.doc.saveAs(self.TempPath + os.sep + "cube.fcstd")
        FreeCAD.closeDocument(self.doc.Name)

        # Save and close second document
        doc2.saveAs(self.TempPath + os.sep + "cylinder.fcstd")
        FreeCAD.closeDocument(doc2.Name)

        # Open both documents again
        self.doc = FreeCAD.openDocument(self.TempPath + os.sep + "cube.fcstd")
        doc2 = FreeCAD.openDocument(self.TempPath + os.sep + "cylinder.fcstd")

        # Check reference between them
        self.assertEqual(doc2.getObject("Cylinder").ExpressionEngine[0][1], "cube#Cube.Height")

        # Close second document
        FreeCAD.closeDocument(doc2.Name)

    def testMatrix(self):
        """Test Matrix/Vector/Placement/Rotation operations"""

        def plm_equal(plm1, plm2):
            from math import sqrt

            qpair = zip(plm1.Rotation.Q, plm2.Rotation.Q)
            qdiff1 = sqrt(sum([(v1 - v2) ** 2 for v1, v2 in qpair]))
            qdiff2 = sqrt(sum([(v1 + v2) ** 2 for v1, v2 in qpair]))
            return (plm1.Base - plm2.Base).Length < 1e-7 and (qdiff1 < 1e-12 or dqiff2 < 1e-12)

        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")

        mat = FreeCAD.Matrix()
        mat.scale(2, 1, 2)
        imat = mat.inverse()

        vec = FreeCAD.Vector(2, 1, 2)

        rot = FreeCAD.Rotation(FreeCAD.Vector(0, 1, 0), 45)
        irot = rot.inverted()

        pla = FreeCAD.Placement(vec, rot)
        ipla = pla.inverse()

        sheet.set("A1", "=vector(2, 1, 2)")

        # different ways of calling mscale()
        sheet.set("B1", "=mscale(create(<<matrix>>), A1)")
        sheet.set("C1", "=mscale(create(<<matrix>>), tuple(2, 1, 2))")
        sheet.set("A2", "=mscale(create(<<matrix>>), 2, 1, 2)")

        # test matrix power operation
        sheet.set("B2", "=A2^-2")
        sheet.set("C2", "=A2^-1")
        sheet.set("D2", "=A2^0")
        sheet.set("E2", "=A2^1")
        sheet.set("F2", "=A2^2")
        sheet.set("G2", "=matrix(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)")
        sheet.set("H2", "=G2^-1")

        sheet.set("A3", "=rotation(vector(0, 1, 0), 45)")

        # test rotation power operation
        sheet.set("B3", "=A3^-2")
        sheet.set("C3", "=A3^-1")
        sheet.set("D3", "=A3^0")
        sheet.set("E3", "=A3^1")
        sheet.set("F3", "=A3^2")

        sheet.set("A4", "=placement(A1, A3)")

        # test placement power operation
        sheet.set("B4", "=A4^-2")
        sheet.set("C4", "=A4^-1")
        sheet.set("D4", "=A4^0")
        sheet.set("E4", "=A4^1")
        sheet.set("F4", "=A4^2")

        # vector transformation with mixing matrix and placement and rotation
        sheet.set("A5", "=A2*A3*A4*A1")
        sheet.set("B5", "=B2*B4*B3*A1")
        sheet.set("C5", "=C3*C2*C4*A1")
        sheet.set("D5", "=D3*D4*D2*A1")
        sheet.set("E5", "=E4*E2*E3*A1")
        sheet.set("F5", "=F3*F4*F2*A1")

        # inverse of the above transformation with power -1 and minvert()
        sheet.set("A6", "=A4^-1 * minvert(A3) * A2^-1 * A5")
        sheet.set("B6", "=minvert(B3) * B4^-1 * minvert(B2) * B5")
        sheet.set("C6", "=C4^-1 * C2^-1 * C3^-1 * C5")
        sheet.set("D6", "=minvert(D4*D2) * minvert(D3) * D5")
        sheet.set("E6", "=(E2 * E3)^-1 * E4^-1 * E5")
        sheet.set("F6", "=(F3*F4*F2)^-1 * F5")

        # Rotate and translate.
        sheet.set("A7", "=placement(vector(1; 2; 3), vector(1; 0; 0); 0)")
        sheet.set("B7", "=mrotate(A7; vector(1; 0; 0); 90)")
        sheet.set("C7", "=mrotatex(A7; 90)")
        sheet.set("D7", "=mrotatey(A7; 90)")
        sheet.set("E7", "=mrotatez(A7; 90)")
        sheet.set("F7", "=mtranslate(A7; vector(1; 2; 3))")
        sheet.set("G7", "=mtranslate(A7; 1; 2; 3)")

        # Compatibility with old syntax.
        sheet.set("A8", "=create(<<vector>>, 2, 1, 2)")
        sheet.set("B8", "=create(<<rotation>>, create(<<vector>>, 0, 1, 0), 45)")
        sheet.set("C8", "=create(<<placement>>, A8, B8)")

        self.doc.recompute()

        self.assertEqual(sheet.A1, vec)

        self.assertEqual(sheet.B1, mat)
        self.assertEqual(sheet.C1, mat)
        self.assertEqual(sheet.A2, mat)

        self.assertEqual(sheet.B2, imat * imat)
        self.assertEqual(sheet.B2, mat**-2)
        self.assertEqual(sheet.C2, imat)
        self.assertEqual(sheet.C2, mat**-1)
        self.assertEqual(sheet.D2, FreeCAD.Matrix())
        self.assertEqual(sheet.D2, mat**0)
        self.assertEqual(sheet.E2, mat)
        self.assertEqual(sheet.E2, mat**1)
        self.assertEqual(sheet.F2, mat * mat)
        self.assertEqual(sheet.F2, mat**2)

        self.assertTrue(sheet.H2.startswith("ERR: Cannot invert singular matrix"))

        self.assertEqual(sheet.A3, rot)

        rtol = 1e-12
        self.assertTrue(sheet.B3.isSame(irot * irot, rtol))
        self.assertTrue(sheet.B3.isSame(rot**-2, rtol))
        self.assertTrue(sheet.C3.isSame(irot, rtol))
        self.assertTrue(sheet.C3.isSame(rot**-1, rtol))
        self.assertTrue(sheet.D3.isSame(FreeCAD.Rotation(), rtol))
        self.assertTrue(sheet.D3.isSame(rot**0, rtol))
        self.assertTrue(sheet.E3.isSame(rot, rtol))
        self.assertTrue(sheet.E3.isSame(rot**1, rtol))
        self.assertTrue(sheet.F3.isSame(rot * rot, rtol))
        self.assertTrue(sheet.F3.isSame(rot**2, rtol))

        self.assertEqual(sheet.A4, pla)

        self.assertTrue(plm_equal(sheet.B4, ipla * ipla))
        self.assertTrue(plm_equal(sheet.B4, pla**-2))
        self.assertTrue(plm_equal(sheet.C4, ipla))
        self.assertTrue(plm_equal(sheet.C4, pla**-1))
        self.assertTrue(plm_equal(sheet.D4, FreeCAD.Placement()))
        self.assertTrue(plm_equal(sheet.D4, pla**0))
        self.assertTrue(plm_equal(sheet.E4, pla))
        self.assertTrue(plm_equal(sheet.E4, pla**1))
        self.assertTrue(plm_equal(sheet.F4, pla * pla))
        self.assertTrue(plm_equal(sheet.F4, pla**2))

        tol = 1e-10

        self.assertLess(
            sheet.A5.distanceToPoint(
                sheet.A2.multiply(sheet.A3.Matrix).multiply(sheet.A4.Matrix).multVec(vec)
            ),
            tol,
        )
        self.assertLess(
            sheet.B5.distanceToPoint(
                sheet.B2.multiply(sheet.B4.Matrix).multiply(sheet.B3.Matrix).multVec(vec)
            ),
            tol,
        )
        self.assertLess(
            sheet.C5.distanceToPoint(
                sheet.C3.Matrix.multiply(sheet.C2).multiply(sheet.C4.Matrix).multVec(vec)
            ),
            tol,
        )
        self.assertLess(
            sheet.D5.distanceToPoint(
                sheet.D3.Matrix.multiply(sheet.D4.Matrix).multiply(sheet.D2).multVec(vec)
            ),
            tol,
        )
        self.assertLess(
            sheet.E5.distanceToPoint(
                sheet.E4.Matrix.multiply(sheet.E2).multiply(sheet.E3.Matrix).multVec(vec)
            ),
            tol,
        )
        self.assertLess(
            sheet.F5.distanceToPoint(
                sheet.F3.Matrix.multiply(sheet.F4.Matrix).multiply(sheet.F2).multVec(vec)
            ),
            tol,
        )

        self.assertLess(sheet.A6.distanceToPoint(vec), tol)
        self.assertLess(sheet.B6.distanceToPoint(vec), tol)
        self.assertLess(sheet.C6.distanceToPoint(vec), tol)
        self.assertLess(sheet.D6.distanceToPoint(vec), tol)
        self.assertLess(sheet.E6.distanceToPoint(vec), tol)
        self.assertLess(sheet.F6.distanceToPoint(vec), tol)

        self.assertTrue(sheet.A7.Base.isEqual(FreeCAD.Vector(1, 2, 3), tol))
        self.assertTrue(sheet.B7.Base.isEqual(FreeCAD.Vector(1, -3, 2), tol))
        self.assertTrue(sheet.C7.Base.isEqual(FreeCAD.Vector(1, -3, 2), tol))
        self.assertTrue(sheet.D7.Base.isEqual(FreeCAD.Vector(3, 2.0, -1), tol))
        self.assertTrue(sheet.E7.Base.isEqual(FreeCAD.Vector(-2, 1, 3.0), tol))
        self.assertTrue(sheet.F7.Base.isEqual(FreeCAD.Vector(2, 4, 6), tol))
        self.assertTrue(sheet.G7.Base.isEqual(FreeCAD.Vector(2, 4, 6), tol))

        self.assertEqual(sheet.A8, vec)
        self.assertEqual(sheet.B8, rot)
        self.assertEqual(sheet.C8, pla)

    def testIssue3128(self):
        """Regression test for issue 3128; mod should work with arbitrary units for both arguments"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A1", "=mod(7mm;3mm)")
        sheet.set("A2", "=mod(7kg;3mm)")
        self.doc.recompute()
        self.assertEqual(sheet.A1, Units.Quantity("1"))
        self.assertEqual(sheet.A2, Units.Quantity("1 kg/mm"))

    def testIssue3363(self):
        """Regression test for issue 3363; Nested conditionals statement fails with additional conditional statement in false-branch"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A1", "1")
        sheet.set("B1", "=A1==1?11:(A1==2?12:13)")
        sheet.set("C1", "=A1==1?(A1==2?12:13) : 11")
        self.doc.recompute()

        # Save and close first document
        self.doc.saveAs(self.TempPath + os.sep + "conditionals.fcstd")
        FreeCAD.closeDocument(self.doc.Name)

        # Open documents again
        self.doc = FreeCAD.openDocument(self.TempPath + os.sep + "conditionals.fcstd")

        sheet = self.doc.getObject("Spreadsheet")
        self.assertEqual(sheet.getContents("B1"), "=A1 == 1 ? 11 : (A1 == 2 ? 12 : 13)")
        self.assertEqual(sheet.getContents("C1"), "=A1 == 1 ? (A1 == 2 ? 12 : 13) : 11")

    def testIssue3432(self):
        """Regression test for issue 3432; numbers with units are ignored from aggregates"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A1", "1mm")
        sheet.set("B1", "2mm")
        sheet.set("C1", "=max(A1:B1;3mm)")
        self.doc.recompute()
        self.assertEqual(sheet.get("C1"), Units.Quantity("3 mm"))

    def testIssue4156(self):
        """Regression test for issue 4156; necessarily use of leading '=' to enter an expression, creates inconsistent behavior depending on the spreadsheet state"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A3", "A1")
        sheet.set("A1", "1000")
        self.doc.recompute()
        sheet.set("A3", "")
        sheet.set("A3", "A1")
        # This fork prefixes the quote only where the text would not survive a
        # round trip without it (40d3459534). "A1" does, so it is stored and
        # read back verbatim; what issue 4156 asks is that the cell stays text
        # instead of turning into a reference once A1 holds a value.
        self.assertEqual(sheet.getContents("A3"), "A1")
        self.doc.recompute()
        self.assertEqual(sheet.get("A3"), "A1")

    def testInsertRowsAlias(self):
        """Regression test for issue 4429; insert rows to sheet with aliases"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A3", "1")
        sheet.setAlias("A3", "alias1")
        sheet.set("A4", "=alias1 + 1")
        sheet.setAlias("A4", "alias2")
        sheet.set("A5", "=alias2 + 1")
        self.doc.recompute()
        sheet.insertRows("1", 1)
        self.doc.recompute()
        self.assertEqual(sheet.A6, 3)

    def testInsertColumnsAlias(self):
        """Regression test for issue 4429; insert columns to sheet with aliases"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("C1", "1")
        sheet.setAlias("C1", "alias1")
        sheet.set("D1", "=alias1 + 1")
        sheet.setAlias("D1", "alias2")
        sheet.set("E1", "=alias2 + 1")
        self.doc.recompute()
        sheet.insertColumns("A", 1)
        self.doc.recompute()
        self.assertEqual(sheet.F1, 3)

    def testRemoveRowsAlias(self):
        """Regression test for issue 4429; remove rows from sheet with aliases"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A3", "1")
        sheet.setAlias("A3", "alias1")
        sheet.set("A5", "=alias1 + 1")
        sheet.setAlias("A5", "alias2")
        sheet.set("A4", "=alias2 + 1")
        self.doc.recompute()
        sheet.removeRows("1", 1)
        self.doc.recompute()
        self.assertEqual(sheet.A3, 3)

    def testRemoveRowsAliasReuseName(self):
        """Regression test for issue 4492; deleted aliases remains in database"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.setAlias("B2", "test")
        self.doc.recompute()
        sheet.removeRows("2", 1)
        sheet.setAlias("B3", "test")

    def testRemoveColumnsAlias(self):
        """Regression test for issue 4429; remove columns from sheet with aliases"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("C1", "1")
        sheet.setAlias("C1", "alias1")
        sheet.set("E1", "=alias1 + 1")
        sheet.setAlias("E1", "alias2")
        sheet.set("D1", "=alias2 + 1")
        self.doc.recompute()
        sheet.removeColumns("A", 1)
        self.doc.recompute()
        self.assertEqual(sheet.C1, 3)

    def testRemoveColumnsAliasReuseName(self):
        """Regression test for issue 4492; deleted aliases remains in database"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.setAlias("B2", "test")
        self.doc.recompute()
        sheet.removeColumns("B", 1)
        sheet.setAlias("C3", "test")

    def testUndoAliasCreationReuseName(self):
        """Test deleted aliases by undo remains in database"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")

        self.doc.UndoMode = 1
        self.doc.openTransaction("create alias")
        sheet.setAlias("B2", "test")
        self.doc.commitTransaction()
        self.doc.recompute()

        self.doc.undo()
        self.doc.recompute()
        sheet.setAlias("C3", "test")

    def testCrossLinkEmptyPropertyName(self):
        # https://forum.freecad.org/viewtopic.php?f=3&t=58603
        base = FreeCAD.newDocument("base")
        sheet = base.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.setAlias("A1", "x")
        sheet.set("x", "42mm")
        base.recompute()

        square = FreeCAD.newDocument("square")
        body = square.addObject("PartDesign::Body", "Body")
        box = square.addObject("PartDesign::AdditiveBox", "Box")
        body.addObject(box)
        box.Length = 10.00
        box.Width = 10.00
        box.Height = 10.00
        square.recompute()

        basePath = self.TempPath + os.sep + "base.FCStd"
        base.saveAs(basePath)
        squarePath = self.TempPath + os.sep + "square.FCStd"
        square.saveAs(squarePath)

        base.save()
        square.save()

        FreeCAD.closeDocument(square.Name)
        FreeCAD.closeDocument(base.Name)

        ##
        ## preparation done
        base = FreeCAD.openDocument(basePath)
        square = FreeCAD.openDocument(squarePath)

        square.Box.setExpression("Length", "base#Spreadsheet.x")
        square.recompute()

        square.save()
        base.save()
        FreeCAD.closeDocument(square.Name)
        FreeCAD.closeDocument(base.Name)

    def testExpressionWithAlias(self):
        # https://forum.freecad.org/viewtopic.php?p=564502#p564502
        ss1 = self.doc.addObject("Spreadsheet::Sheet", "Input")
        ss1.setAlias("A1", "one")
        ss1.setAlias("A2", "two")
        ss1.set("A1", "1")
        ss1.set("A2", "2")
        self.doc.recompute()

        ss2 = self.doc.addObject("Spreadsheet::Sheet", "Output")
        ss2.set("A1", "=Input.A1 + Input.A2")
        ss2.set("A2", "=Input.one + Input.two")
        ss2.set("A3", "=<<Input>>.A1 + <<Input>>.A2")
        ss2.set("A4", "=<<Input>>.one + <<Input>>.two")
        self.doc.recompute()

        self.assertEqual(ss2.get("A1"), 3)
        self.assertEqual(ss2.get("A2"), 3)
        self.assertEqual(ss2.get("A3"), 3)
        self.assertEqual(ss2.get("A4"), 3)

        project_path = self.TempPath + os.sep + "alias.FCStd"
        self.doc.saveAs(project_path)
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(project_path)
        ss1 = self.doc.Input
        ss2 = self.doc.Output

        self.assertEqual(ss2.get("A1"), 3)
        self.assertEqual(ss2.get("A2"), 3)
        self.assertEqual(ss2.get("A3"), 3)
        self.assertEqual(ss2.get("A4"), 3)

        ss1.set("A1", "2")
        self.doc.recompute()

        self.assertEqual(ss1.get("A1"), 2)
        self.assertEqual(ss1.get("one"), 2)

        self.assertEqual(ss2.get("A1"), 4)
        self.assertEqual(ss2.get("A2"), 4)
        self.assertEqual(ss2.get("A3"), 4)
        self.assertEqual(ss2.get("A4"), 4)

    def testIssue6844(self):
        body = self.doc.addObject("App::FeaturePython", "Body")
        body.addProperty("App::PropertyEnumeration", "Configuration")
        body.Configuration = ["Item1", "Item2", "Item3"]

        sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.addProperty("App::PropertyString", "A2")
        sheet.A2 = "Item2"
        sheet.addProperty("App::PropertyEnumeration", "body")
        sheet.body = ["Item1", "Item2", "Item3"]

        sheet.setExpression(".body.Enum", "cells[<<A2:|>>]")
        sheet.setExpression(
            ".cells.Bind.B1.ZZ1",
            "tuple(.cells; <<B>> + str(hiddenref(Body.Configuration) + 2); <<ZZ>> + str(hiddenref(Body.Configuration) + 2))",
        )

        self.doc.recompute()
        self.doc.UndoMode = 0
        self.doc.removeObject("Body")
        sheet.clearAll()

    def testIssue6840(self):
        body = self.doc.addObject("App::FeaturePython", "Body")
        body.addProperty("App::PropertyEnumeration", "Configuration")
        body.Configuration = ["Item1", "Item2", "Item3"]

        sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.addProperty("App::PropertyString", "A2")
        sheet.A2 = "Item2"
        sheet.addProperty("App::PropertyEnumeration", "body")
        sheet.body = ["Item1", "Item2", "Item3"]

        sheet.setExpression(".body.Enum", "cells[<<A2:|>>]")
        sheet.setExpression(
            ".cells.Bind.B1.ZZ1",
            "tuple(.cells; <<B>> + str(hiddenref(Body.Configuration) + 2); <<ZZ>> + str(hiddenref(Body.Configuration) + 2))",
        )

        self.doc.recompute()
        self.doc.clearDocument()

    def testFixPR6843(self):
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A5", "a")
        sheet.set("A6", "b")
        self.doc.recompute()
        sheet.insertRows("6", 1)
        self.doc.recompute()
        self.assertEqual(sheet.A5, "a")
        self.assertEqual(sheet.A7, "b")
        with self.assertRaises(AttributeError):
            self.assertEqual(sheet.A6, "")

    def testBindAcrossSheets(self):
        ss1 = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet1")
        ss2 = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet2")
        ss2.set("B1", "B1")
        ss2.set("B2", "B2")
        ss2.set("C1", "C1")
        ss2.set("C2", "C2")
        ss2.set("D1", "D1")
        ss2.set("D2", "D2")

        ss1.setExpression(".cells.Bind.A3.C4", "tuple(Spreadsheet2.cells, <<B1>>, <<D2>>)")
        self.doc.recompute()

        self.assertEqual(ss1.A3, ss2.B1)
        self.assertEqual(ss1.A4, ss2.B2)
        self.assertEqual(ss1.B3, ss2.C1)
        self.assertEqual(ss1.B4, ss2.C2)
        self.assertEqual(ss1.C3, ss2.D1)
        self.assertEqual(ss1.C4, ss2.D2)

        self.assertEqual(len(ss1.ExpressionEngine), 1)
        ss1.setExpression(".cells.Bind.A3.C4", None)
        self.doc.recompute()

    def testBindHiddenRefAcrossSheets(self):
        ss1 = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet1")
        ss2 = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet2")
        ss2.set("B1", "B1")
        ss2.set("B2", "B2")
        ss2.set("C1", "C1")
        ss2.set("C2", "C2")
        ss2.set("D1", "D1")
        ss2.set("D2", "D2")

        self.doc.recompute()
        ss1.setExpression(".cells.Bind.A3.C4", None)
        ss1.setExpression(
            ".cells.BindHiddenRef.A3.C4", "hiddenref(tuple(Spreadsheet2.cells, <<B1>>, <<D2>>))"
        )
        self.doc.recompute()

        ss1.recompute()  # True
        self.assertEqual(ss1.A3, ss2.B1)

        ss1.setExpression(".cells.Bind.A3.C4", None)
        ss1.setExpression(".cells.BindHiddenRef.A3.C4", None)
        self.doc.recompute()
        self.assertEqual(len(ss1.ExpressionEngine), 0)

    def testMergeCells(self):
        ss1 = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet1")
        ss1.mergeCells("A1:B4")
        ss1.mergeCells("C1:D4")
        self.doc.recompute()
        ss1.set("B1", "fail")
        self.doc.recompute()
        with self.assertRaises(AttributeError):
            self.assertEqual(ss1.B1, "fail")

    def testMergeCellsAndBind(self):
        ss1 = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet1")
        ss1.mergeCells("A1:B1")
        ss1.setExpression(".cells.Bind.A1.A1", "tuple(.cells, <<A2>>, <<A2>>)")
        ss1.set("A2", "test")
        self.doc.recompute()
        self.assertEqual(ss1.A1, ss1.A2)
        ss1.set("B1", "fail")
        self.doc.recompute()
        with self.assertRaises(AttributeError):
            self.assertEqual(ss1.B1, "fail")

    def testGetUsedCells(self):
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        test_cells = ["B13", "C14", "D15"]
        for i, cell in enumerate(test_cells):
            sheet.set(cell, str(i))

        used_cells = sheet.getUsedCells()
        self.assertEqual(len(used_cells), len(test_cells))
        for cell in test_cells:
            self.assertTrue(cell in used_cells)

        for cell in test_cells:
            sheet.set(cell, "")
            sheet.setAlignment(cell, "center")
        non_empty_cells = sheet.getUsedCells()
        self.assertEqual(len(non_empty_cells), len(test_cells))  # Alignment counts as "used"

    def testGetUsedRange(self):
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        test_cells = ["C5", "Z3", "D10", "E20"]
        for i, cell in enumerate(test_cells):
            sheet.set(cell, str(i))
        used_range = sheet.getUsedRange()
        self.assertEqual(used_range, ("C3", "Z20"))

        for i, cell in enumerate(test_cells):
            sheet.set(cell, "")
            sheet.setAlignment(cell, "center")
        used_range = sheet.getUsedRange()
        self.assertEqual(used_range, ("C3", "Z20"))

    def testGetNonEmptyCells(self):
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        test_cells = ["B13", "C14", "D15"]
        for i, cell in enumerate(test_cells):
            sheet.set(cell, str(i))

        non_empty_cells = sheet.getNonEmptyCells()
        self.assertEqual(len(non_empty_cells), len(test_cells))
        for cell in test_cells:
            self.assertTrue(cell in non_empty_cells)

        for cell in test_cells:
            sheet.set(cell, "")
            sheet.setAlignment(cell, "center")
        non_empty_cells = sheet.getNonEmptyCells()
        self.assertEqual(len(non_empty_cells), 0)  # Alignment does not count as "non-empty"

    def testGetNonEmptyRange(self):
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        test_cells = ["C5", "Z3", "D10", "E20"]
        for i, cell in enumerate(test_cells):
            sheet.set(cell, str(i))
        non_empty_range = sheet.getNonEmptyRange()
        self.assertEqual(non_empty_range, ("C3", "Z20"))

        for i, cell in enumerate(test_cells):
            sheet.set(cell, "")
            sheet.setAlignment(cell, "center")
        more_cells = ["D10", "X5", "E10", "K15"]
        for i, cell in enumerate(more_cells):
            sheet.set(cell, str(i))
        non_empty_range = sheet.getNonEmptyRange()
        self.assertEqual(non_empty_range, ("D5", "X15"))

    def testAliasEmptyCell(self):
        # https://github.com/FreeCAD/FreeCAD/issues/7841
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.setAlias("A1", "aliasOfEmptyCell")
        self.assertEqual(sheet.getCellFromAlias("aliasOfEmptyCell"), "A1")

    def testParensAroundCondition(self):
        """Parens around a condition should be accepted"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")

        sheet.set("A1", "=(1 == 1) ? 1 : 0")
        self.doc.recompute()
        self.assertEqual(sheet.getContents("A1"), "=1 == 1 ? 1 : 0")
        self.assertEqual(sheet.A1, 1)

    def testIssue6395(self):
        """Testing strings are correctly saved and restored"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A1", "'36C")  # Use a string that may be parsed as a quantity
        self.doc.recompute()

        self.doc.saveAs(self.TempPath + os.sep + "string.fcstd")
        FreeCAD.closeDocument(self.doc.Name)

        self.doc = FreeCAD.openDocument(self.TempPath + os.sep + "string.fcstd")

        sheet = self.doc.getObject("Spreadsheet")
        self.assertEqual(sheet.getContents("A1"), "'36C")
        self.assertEqual(sheet.get("A1"), "36C")

    def testIssue6395Markup(self):
        """Testing strings whose first character is cell markup are saved and restored"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("A1", "'=1+1")  # a leading '=' would be read back as an expression
        sheet.set("A2", "''hello")  # a leading quote is the string marker itself
        self.doc.recompute()

        self.doc.saveAs(self.TempPath + os.sep + "stringmarkup.fcstd")
        FreeCAD.closeDocument(self.doc.Name)

        self.doc = FreeCAD.openDocument(self.TempPath + os.sep + "stringmarkup.fcstd")

        sheet = self.doc.getObject("Spreadsheet")
        self.assertEqual(sheet.get("A1"), "=1+1")
        self.assertEqual(sheet.get("A2"), "'hello")

    def testVectorFunctions(self):
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")

        sheet.set("A1", "=vcross(vector(1; 2; 3); vector(1; 5; 7))")

        sheet.set("B1", "=vdot(vector(1; 2; 3); vector(4; -5; 6))")

        sheet.set("C1", "=vangle(vector(1; 0; 0); vector(0; 1; 0))")

        sheet.set("D1", "=vnormalize(vector(1; 0; 0))")
        sheet.set("D2", "=vnormalize(vector(1; 1; 1))")

        sheet.set("E1", "=vscale(vector(1; 2; 3); 2; 3; 4)")
        sheet.set("E2", "=vscalex(vector(1; 2; 3); -2)")
        sheet.set("E3", "=vscaley(vector(1; 2; 3); -2)")
        sheet.set("E4", "=vscalez(vector(1; 2; 3); -2)")

        sheet.set("F1", "=vlinedist(vector(1; 2; 3); vector(2; 3; 4); vector(3; 4; 5))")
        sheet.set("F2", "=vlinesegdist(vector(1; 2; 3); vector(2; 3; 4); vector(3; 4; 5))")
        sheet.set("F3", "=vlineproj(vector(1; 2; 3); vector(2; 3; 4); vector(3; 4; 5))")
        sheet.set("F4", "=vplanedist(vector(1; 2; 3); vector(2; 3; 4); vector(3; 4; 5))")
        sheet.set("F5", "=vplaneproj(vector(1; 2; 3); vector(2; 3; 4); vector(3; 4; 5))")

        self.doc.recompute()

        tolerance = 1e-10

        self.assertEqual(sheet.A1, FreeCAD.Vector(-1, -4, 3))

        self.assertEqual(sheet.B1, 12)

        self.assertEqual(sheet.C1, 90)

        self.assertEqual(sheet.D1, FreeCAD.Vector(1, 0, 0))
        self.assertLess(
            sheet.D2.distanceToPoint(FreeCAD.Vector(1 / sqrt(3), 1 / sqrt(3), 1 / sqrt(3))),
            tolerance,
        )

        self.assertEqual(sheet.E1, FreeCAD.Vector(2, 6, 12))
        self.assertEqual(sheet.E2, FreeCAD.Vector(-2, 2, 3))
        self.assertEqual(sheet.E3, FreeCAD.Vector(1, -4, 3))
        self.assertEqual(sheet.E4, FreeCAD.Vector(1, 2, -6))

        self.assertLess(abs(sheet.F1.Value - 0.3464), 0.0001)
        self.assertEqual(sheet.F2, FreeCAD.Vector(1, 1, 1))
        self.assertLess(sheet.F3.distanceToPoint(FreeCAD.Vector(0.28, 0.04, -0.2)), tolerance)
        self.assertLess(abs(sheet.F4.Value - -1.6971), 0.0001)
        self.assertEqual(sheet.F5, FreeCAD.Vector(1.72, 2.96, 4.2))

    def tearDown(self):
        # closing doc
        FreeCAD.closeDocument(self.doc.Name)


class TestSpreadsheetLoneQuote(unittest.TestCase):
    """A cell set to a lone quote is an empty cell. Cell::setContent took the
    quote branch, set the text to null and then read through it: an access
    violation, from Python, from a typed ' and Enter, and from a bend table's
    empty field (2026-11-30). The crash is tried in a child process, so that
    on a build that has it the suite goes on."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("TestSpreadsheetLoneQuote")

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    @staticmethod
    def consoleExe():
        ext = ".exe" if sys.platform == "win32" else ""
        base = os.path.splitext(os.path.basename(sys.executable))[0]
        for name in (base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd"):
            exe = os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
            if os.path.isfile(exe):
                return exe
        return None

    def testALoneQuoteIsAnEmptyCell(self):
        import subprocess

        exe = self.consoleExe()
        if not exe:
            self.skipTest("no console program beside this build")
        root = _temp.mkdtemp()
        script = os.path.join(root, "lonequote.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(
                "import FreeCAD\n"
                "doc = FreeCAD.newDocument('LoneQuote')\n"
                "sheet = doc.addObject('Spreadsheet::Sheet', 'Sheet')\n"
                "sheet.set('A1', \"'\")\n"
                "doc.recompute()\n"
                "print('CONTENTS[%s]' % sheet.getContents('A1'), flush=True)\n"
            )
        env = dict(os.environ)
        env["FREECAD_USER_HOME"] = os.path.join(root, "home")
        os.makedirs(env["FREECAD_USER_HOME"])
        env.pop("FREECAD_USER_DATA", None)
        env.pop("FREECAD_USER_TEMP", None)
        args = [exe, "-u", os.path.join(root, "user.cfg"), "-s", os.path.join(root, "system.cfg"),
                script]
        done = subprocess.run(args, env=env, capture_output=True, timeout=120,
                              stdin=subprocess.DEVNULL)
        out = (done.stdout + done.stderr).decode(errors="replace")
        self.assertNotIn("Illegal storage access", out, out[-1500:])
        self.assertEqual(done.returncode, 0, "exit %#x\n%s" % (done.returncode & 0xFFFFFFFF,
                                                               out[-1500:]))
        self.assertIn("CONTENTS[]", out, out[-1500:])

    def testAQuoteAndTextIsTheText(self):
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "'12")
        sheet.set("A2", "'=1+1")
        self.doc.recompute()
        self.assertEqual(sheet.get("A1"), "12")
        self.assertEqual(sheet.get("A2"), "=1+1")
        self.assertEqual(sheet.getContents("A1"), "'12")


class TestSpreadsheetRemoveRangeStart(unittest.TestCase):
    """Register 779: removing rows or columns must keep the ranges formulas
    use in step with the cells. Removing a range's first row moved its start
    one row too far (A1:A3 became A0:A2), the remove threw half-way, left the
    sheet half-changed, and every later insert or remove failed. A range is
    shrunk the way removing its last row already did, a remove that would
    take a whole range or the alias a range starts or ends at is refused
    before anything changes, and a remove that fails half-way puts the sheet
    back as it was."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("TestSpreadsheetRemoveRangeStart")

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def makeSheet(self, cells):
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        for address, content in cells.items():
            sheet.set(address, content)
        self.doc.recompute()
        return sheet

    @staticmethod
    def contents(sheet):
        return {a: sheet.getContents(a) for a in sheet.getNonEmptyCells()}

    def assertStillEditable(self, sheet):
        """The sheet takes an insert and a remove after the operation."""
        sheet.insertRows("20", 1)
        sheet.removeRows("20", 1)
        sheet.insertColumns("Z", 1)
        sheet.removeColumns("Z", 1)

    def testRemovingARangesFirstRowShrinksIt(self):
        sheet = self.makeSheet({"A1": "1", "A2": "2", "A3": "3", "C5": "=sum(A1:A3)"})
        sheet.removeRows("1", 1)
        self.doc.recompute()
        self.assertEqual(sheet.getContents("C4"), "=sum(A1:A2)")
        self.assertEqual(sheet.get("C4"), 5)
        self.assertEqual(sheet.get("A1"), 2)
        self.assertEqual(sheet.get("A2"), 3)
        self.assertEqual(sheet.getContents("A3"), "")
        self.assertStillEditable(sheet)

    def testRemovingTheRowOfTheFormulaAndTheRangesStart(self):
        """The hands-on case: the formula sits in the row removed."""
        sheet = self.makeSheet({"A1": "1", "A2": "2", "A3": "3", "C1": "=sum(A1:A3)"})
        sheet.removeRows("1", 1)
        self.doc.recompute()
        self.assertEqual(self.contents(sheet), {"A1": "2", "A2": "3"})
        self.assertStillEditable(sheet)

    def testRemovingRowsAcrossARangesStart(self):
        sheet = self.makeSheet({"A1": "100", "A2": "2", "A3": "3", "A4": "4", "A5": "5",
                                "C9": "=sum(A3:A5)"})
        sheet.removeRows("2", 2)
        self.doc.recompute()
        self.assertEqual(sheet.getContents("C7"), "=sum(A2:A3)")
        self.assertEqual(sheet.get("C7"), 9)

    def testRemovingRowsAcrossARangesEnd(self):
        sheet = self.makeSheet({"A1": "1", "A2": "2", "A3": "3", "A4": "4", "A5": "5",
                                "A6": "100", "C9": "=sum(A1:A3)"})
        sheet.removeRows("3", 3)
        self.doc.recompute()
        self.assertEqual(sheet.getContents("C6"), "=sum(A1:A2)")
        self.assertEqual(sheet.get("C6"), 3)

    def testRemovingARangesLastRowStillShrinksIt(self):
        sheet = self.makeSheet({"A1": "1", "A2": "2", "A3": "3", "C5": "=sum(A1:A3)"})
        sheet.removeRows("3", 1)
        self.doc.recompute()
        self.assertEqual(sheet.getContents("C4"), "=sum(A1:A2)")
        self.assertEqual(sheet.get("C4"), 3)

    def testRemovingRowsInsideARangeShrinksIt(self):
        sheet = self.makeSheet({"A1": "1", "A2": "2", "A3": "3", "A4": "4", "C9": "=sum(A1:A4)"})
        sheet.removeRows("2", 2)
        self.doc.recompute()
        self.assertEqual(sheet.getContents("C7"), "=sum(A1:A2)")
        self.assertEqual(sheet.get("C7"), 5)

    def testRemovingAWholeRangeIsRefused(self):
        sheet = self.makeSheet({"A3": "3", "A4": "4", "A5": "5", "C9": "=sum(A3:A5)"})
        before = self.contents(sheet)
        with self.assertRaises(ValueError) as caught:
            sheet.removeRows("3", 3)
        self.assertIn("C9", str(caught.exception))
        self.assertIn("A3:A5", str(caught.exception))
        self.assertEqual(self.contents(sheet), before)
        self.doc.recompute()
        self.assertEqual(sheet.get("C9"), 12)
        self.assertStillEditable(sheet)

    def testRemovingARangesAliasEndIsRefused(self):
        sheet = self.makeSheet({"A1": "1", "A2": "2", "A3": "3", "C9": "=sum(first:A3)"})
        sheet.setAlias("A1", "first")
        sheet.set("C9", "=sum(first:A3)")
        self.doc.recompute()
        before = self.contents(sheet)
        with self.assertRaises(ValueError) as caught:
            sheet.removeRows("1", 1)
        self.assertIn("first", str(caught.exception))
        self.assertEqual(self.contents(sheet), before)
        self.assertEqual(sheet.getAlias("A1"), "first")
        self.doc.recompute()
        self.assertEqual(sheet.get("C9"), 6)
        self.assertEqual(sheet.first, 1)
        self.assertStillEditable(sheet)

    def testRemovingARangesFirstColumnShrinksIt(self):
        sheet = self.makeSheet({"A1": "1", "B1": "2", "C1": "3", "E5": "=sum(A1:C1)"})
        sheet.removeColumns("A", 1)
        self.doc.recompute()
        self.assertEqual(sheet.getContents("D5"), "=sum(A1:B1)")
        self.assertEqual(sheet.get("D5"), 5)
        self.assertStillEditable(sheet)

    def testRemovingTheColumnOfTheFormulaAndTheRangesStart(self):
        sheet = self.makeSheet({"A1": "1", "B1": "2", "C1": "3", "A3": "=sum(A1:C1)"})
        sheet.removeColumns("A", 1)
        self.doc.recompute()
        self.assertEqual(self.contents(sheet), {"A1": "2", "B1": "3"})
        self.assertStillEditable(sheet)

    def testRemovingColumnsAcrossARangesStart(self):
        sheet = self.makeSheet({"A1": "100", "B1": "2", "C1": "3", "D1": "4", "E1": "5",
                                "A9": "=sum(C1:E1)"})
        sheet.removeColumns("B", 2)
        self.doc.recompute()
        self.assertEqual(sheet.getContents("A9"), "=sum(B1:C1)")
        self.assertEqual(sheet.get("A9"), 9)

    def testRemovingAWholeColumnRangeIsRefused(self):
        sheet = self.makeSheet({"C1": "3", "D1": "4", "A9": "=sum(C1:D1)"})
        before = self.contents(sheet)
        with self.assertRaises(ValueError) as caught:
            sheet.removeColumns("C", 2)
        self.assertIn("A9", str(caught.exception))
        self.assertIn("C1:D1", str(caught.exception))
        self.assertEqual(self.contents(sheet), before)
        self.assertStillEditable(sheet)

    def testARangeBrokenBeforeDoesNotStopARemove(self):
        """A range whose alias was cleared earlier no longer resolves; a remove
        that moves its other end used to throw half way and leave the sheet
        half changed. The remove goes through and the formula keeps its error."""
        sheet = self.makeSheet({"A1": "1", "A2": "2", "A3": "3", "A5": "5"})
        sheet.setAlias("A1", "first")
        sheet.set("C9", "=sum(first:A3)")
        self.doc.recompute()
        sheet.setAlias("A1", "")
        self.doc.recompute()
        sheet.removeRows("2", 1)
        self.assertEqual(self.contents(sheet),
                         {"A1": "1", "A2": "3", "A4": "5", "C8": "=sum(first:A2)"})
        self.doc.recompute()
        self.assertIn("first", str(sheet.get("C8")))
        self.assertStillEditable(sheet)


class TestSpreadsheetUnreadableFormula(unittest.TestCase):
    """Register 821: a formula that does not parse ("=1 +") was marked as an
    error and the mark was lost at the first recompute: the cell was read back
    with a quote in front ("'=1 +"), an ordinary text, and saved as one. The
    text stays as typed, in the file too; the sheet stays valid, and what
    depends on its other cells follows them."""

    BAD = "=1 +"

    def setUp(self):
        self.doc = FreeCAD.newDocument("Unreadable")
        self.sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        self.folder = _temp.folder()

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def saved(self, name):
        """the document saved, the A1 and A2 contents in the file, reopened"""
        path = os.path.join(self.folder, name)
        self.doc.saveAs(path)
        with zipfile.ZipFile(path) as z:
            root = ElementTree.fromstring(z.read("Document.xml"))
        cells = {c.get("address"): c.get("content") for c in root.iter("Cell")}
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        self.sheet = self.doc.getObject("Sheet")
        return cells

    def testTheTextStaysAsTyped(self):
        for text in (self.BAD, "=", "=(1 + 2", "=1 2", "=foo bar"):
            self.sheet.set("A1", text)
            self.assertEqual(self.sheet.getContents("A1"), text)
            self.doc.recompute()
            self.assertEqual(self.sheet.getContents("A1"), text)
            self.assertEqual(self.sheet.get("A1"), text)

    def testTwoSavesKeepTheText(self):
        self.sheet.set("A1", self.BAD)
        self.sheet.set("A2", "'" + self.BAD)
        self.doc.recompute()
        for name in ("one.FCStd", "two.FCStd"):
            cells = self.saved(name)
            self.assertEqual(cells["A1"], self.BAD, name)
            self.assertEqual(cells["A2"], "'" + self.BAD, name)
            self.assertEqual(self.sheet.getContents("A1"), self.BAD, name)
            self.assertEqual(self.sheet.getContents("A2"), "'" + self.BAD, name)
            self.sheet.touch()
            self.doc.recompute()
            self.assertEqual(self.sheet.getContents("A1"), self.BAD, name)

    def testATextTypedWithAQuoteStaysText(self):
        """a text on purpose, and an older file's unreadable formula"""
        self.sheet.set("A1", "'" + self.BAD)
        self.doc.recompute()
        self.assertEqual(self.sheet.getContents("A1"), "'" + self.BAD)
        self.assertEqual(self.sheet.get("A1"), self.BAD)

    def testTheSheetStaysValidAndTheModelFollows(self):
        box = self.doc.addObject("Part::Box", "Box")
        self.sheet.set("A1", "10 mm")
        self.sheet.setAlias("A1", "len")
        self.doc.recompute()
        box.setExpression("Length", "Sheet.len")
        self.sheet.set("D1", self.BAD)
        self.doc.recompute()
        self.sheet.set("A1", "20 mm")
        self.doc.recompute()
        self.assertEqual(self.sheet.getContents("D1"), self.BAD)
        self.assertTrue(self.sheet.isValid())
        self.assertEqual(self.sheet.State, ["Up-to-date"])
        self.assertEqual(box.Length.Value, 20)

    def testUndoAndRedo(self):
        self.doc.UndoMode = 1
        self.sheet.set("A1", "5")
        self.doc.recompute()
        self.doc.openTransaction("edit")
        self.sheet.set("A1", self.BAD)
        self.doc.recompute()
        self.doc.commitTransaction()
        self.doc.undo()
        self.doc.recompute()
        self.assertEqual(self.sheet.getContents("A1"), "5")
        self.doc.redo()
        self.assertEqual(self.sheet.getContents("A1"), self.BAD)
        self.doc.recompute()
        self.assertEqual(self.sheet.getContents("A1"), self.BAD)

    def testCorrectingAndClearing(self):
        self.sheet.set("A1", self.BAD)
        self.sheet.set("A2", self.BAD)
        self.doc.recompute()
        self.assertEqual(self.sheet.getContents("A1"), self.BAD)
        self.sheet.set("A1", "=1 + 2")
        self.sheet.clear("A2")
        self.doc.recompute()
        self.assertEqual(self.sheet.get("A1"), 3)
        self.assertEqual(self.sheet.getContents("A2"), "")
        self.sheet.set("A1", "'" + self.BAD)
        self.doc.recompute()
        self.assertEqual(self.sheet.getContents("A1"), "'" + self.BAD)

    def testAMergedCell(self):
        self.sheet.mergeCells("A1:B2")
        self.sheet.set("A1", self.BAD)
        self.doc.recompute()
        self.assertEqual(self.sheet.getContents("A1"), self.BAD)
        self.assertEqual(self.saved("merged.FCStd")["A1"], self.BAD)
        self.doc.recompute()
        self.assertEqual(self.sheet.getContents("A1"), self.BAD)

    def testACopiedSheet(self):
        self.sheet.set("A1", self.BAD)
        self.doc.recompute()
        copy = self.doc.copyObject(self.sheet)
        self.doc.recompute()
        self.assertEqual(copy.getContents("A1"), self.BAD)

    def testTheReasonIsReportedOnceAnEdit(self):
        said = []

        def observe(notifier, msg, level):
            if "syntax error" in msg:
                said.append(msg)

        FreeCAD.Console.AttachObserver(observe)
        self.addCleanup(FreeCAD.Console.DetachObserver, observe)
        self.sheet.set("A1", self.BAD)
        for _ in range(3):
            self.sheet.touch()
            self.sheet.set("B1", "1")
            self.doc.recompute()
        self.assertEqual(len(said), 1, said)
        self.sheet.set("A1", "=2 *")
        self.doc.recompute()
        self.doc.recompute()
        self.assertEqual(len(said), 2, said)


class TestSpreadsheetCsvFiles(unittest.TestCase):
    """Register 782: a sheet written to or read from a .csv file is CSV. Before,
    every file used the import/export preferences (tab, '"', backslash
    escape), so a .csv export was tab separated and a comma file imported as
    one cell per line. Now a .csv file is comma separated (semicolon when the
    preference says so, as European Excel writes), quoted the RFC 4180 way
    (a field holding a delimiter, a quote or a line break is quoted, quotes
    are doubled), and an import finds the delimiter from the first record.
    A .tsv file is the same with tabs. Every other file keeps the preference
    characters. Export also keeps each column in its column and writes each
    number in the shortest form that reads back exactly."""

    PARAMS = "User parameter:BaseApp/Preferences/Mod/Spreadsheet"

    def setUp(self):
        self.doc = FreeCAD.newDocument("TestSpreadsheetCsvFiles")
        self.folder = _temp.folder()
        self.params = FreeCAD.ParamGet(self.PARAMS)
        self.delimiter = self.params.GetString("ImportExportDelimiter", "")

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)
        if self.delimiter:
            self.params.SetString("ImportExportDelimiter", self.delimiter)
        else:
            self.params.RemString("ImportExportDelimiter")

    def makeSheet(self, cells, name="Sheet"):
        sheet = self.doc.addObject("Spreadsheet::Sheet", name)
        for address, content in cells.items():
            sheet.set(address, content)
        self.doc.recompute()
        return sheet

    @staticmethod
    def contents(sheet):
        return {a: sheet.getContents(a) for a in sheet.getNonEmptyCells()}

    def path(self, name):
        return os.path.join(self.folder, name)

    @staticmethod
    def read(path):
        with open(path, newline="") as f:
            return f.read()

    @staticmethod
    def write(path, text):
        with open(path, "w", newline="", encoding="utf-8") as f:
            f.write(text)

    def roundTrip(self, cells, name):
        sheet = self.makeSheet(cells)
        path = self.path(name)
        self.assertTrue(sheet.exportFile(path))
        back = self.doc.addObject("Spreadsheet::Sheet", "Back")
        self.assertTrue(back.importFile(path))
        self.doc.recompute()
        self.assertEqual(self.contents(back), self.contents(sheet))
        return self.read(path)

    def testCommaRoundTrip(self):
        text = self.roundTrip({"A1": "a,b", "B1": 'say "hi"', "C1": "two\nlines",
                               "A2": "1.5", "B2": "plain"}, "comma.csv")
        self.assertEqual(text, '"a,b","say ""hi""","two\nlines"\n1.5,plain\n')

    def testSemicolonPreferenceRoundTrip(self):
        self.params.SetString("ImportExportDelimiter", ";")
        text = self.roundTrip({"A1": "a;b", "B1": "c,d", "C1": 'q"x', "A2": "2.5"},
                              "semicolon.csv")
        self.assertEqual(text, '"a;b";"c,d";"q""x"\n2.5\n')

    def testAnExcelSemicolonFileImports(self):
        path = self.path("excel.csv")
        self.write(path, '\ufeffName;Value\r\nBolt;"1,5"\r\n"Nut ""M6""";3\r\n'
                         '"two\r\nlines";\r\n')
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        self.assertTrue(sheet.importFile(path))
        self.doc.recompute()
        # "1,5" is a decimal comma, read as a typed 1,5 is: 1.5
        self.assertEqual(self.contents(sheet),
                         {"A1": "Name", "B1": "Value", "A2": "Bolt", "B2": "1.5",
                          "A3": 'Nut "M6"', "B3": "3", "A4": "two\r\nlines"})
        self.assertEqual(sheet.get("B2"), 1.5)
        self.assertEqual(sheet.get("B3"), 3)

    def testACsvImportFindsTabs(self):
        path = self.path("tabs.csv")
        self.write(path, "a\tb\tc\n1\t2\t3\n")
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        self.assertTrue(sheet.importFile(path))
        self.doc.recompute()
        self.assertEqual(sheet.getContents("C1"), "c")
        self.assertEqual(sheet.get("B2"), 2)

    def testExportKeepsEachColumnInItsColumn(self):
        sheet = self.makeSheet({"B1": "x", "C1": "y", "A2": "left", "B3": "z", "B5": "w"})
        path = self.path("columns.csv")
        self.assertTrue(sheet.exportFile(path))
        self.assertEqual(self.read(path), ",x,y\nleft\n,z\n\n,w\n")
        other = self.makeSheet({"B1": "x", "C2": "y"}, "Other")
        self.assertTrue(other.exportFile(path))
        self.assertEqual(self.read(path), "x\n,y\n")

    def testExportWritesNumbersExactly(self):
        sheet = self.makeSheet({"A1": "0.1", "A2": "1234567.89", "A3": "1e-7",
                                "A4": "123456789012.5", "A5": "42", "A6": "-2.5",
                                "A7": "25 mm", "A8": "=1/3"})
        path = self.path("numbers.csv")
        self.assertTrue(sheet.exportFile(path))
        self.assertEqual(self.read(path).split("\n"),
                         ["0.1", "1234567.89", "1e-07", "123456789012.5", "42", "-2.5",
                          "25", "0.3333333333333333", ""])

    def testTsvRoundTrip(self):
        text = self.roundTrip({"A1": "a\tb", "B1": 'q"x', "C1": "c,d", "A2": "3"},
                              "table.tsv")
        self.assertEqual(text, '"a\tb"\t"q""x"\tc,d\n3\n')

    def testOtherFilesAndExplicitCharactersAreAsBefore(self):
        sheet = self.makeSheet({"A1": "a", "B1": "b", "A2": "1", "B2": 'say "hi"'})
        before = 'a\tb\n1\t"say \\"hi\\""\n'
        path = self.path("sheet.txt")
        self.assertTrue(sheet.exportFile(path))
        self.assertEqual(self.read(path), before)
        path = self.path("explicit.csv")
        self.assertTrue(sheet.exportFile(path, "\t", '"', "\\"))
        self.assertEqual(self.read(path), before)


class TestSpreadsheetRemoveReferencedCells(unittest.TestCase):
    """Register 787: removing a row or column that a single cell reference
    points into re-aimed the reference without a word -- "=A2" with row 2
    removed became "=A1", and another object's Sheet.A2 kept its address and
    read the cell that moved up into it. Such a remove is refused before
    anything changes, and the message names what blocks it. A reference from
    inside the removed rows goes with them and does not block."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("RemoveReferencedCells")
        self.doc.UndoMode = 1
        self.sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        for cell, value in (("A1", "10"), ("A2", "20"), ("A3", "30"), ("B1", "1"), ("B2", "2")):
            self.sheet.set(cell, value)
        self.doc.recompute()

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def contents(self):
        return {c: self.sheet.getContents(c) for c in self.sheet.getNonEmptyCells()}

    def assertRefused(self, remove, *names):
        """remove() is refused, names each of names, and changes nothing"""
        before = self.contents()
        with self.assertRaises(ValueError) as caught:
            remove()
        message = str(caught.exception)
        for name in names:
            self.assertIn(name, message)
        self.assertTrue(message.endswith("first."), message)
        self.assertEqual(self.contents(), before)
        return message

    def testASingleReferenceBlocks(self):
        self.sheet.set("C1", "=A2")
        self.doc.recompute()
        message = self.assertRefused(lambda: self.sheet.removeRows("2", 1), "cell C1 uses A2")
        self.assertTrue(message.startswith("Cannot remove row 2:"), message)
        self.doc.recompute()
        self.assertEqual(self.sheet.C1, 20)

    def testAPartOfAFormulaBlocks(self):
        self.sheet.set("C5", "=A1 + A2 * 2")
        self.doc.recompute()
        self.assertRefused(lambda: self.sheet.removeRows("2", 1), "cell C5 uses A2")

    def testAReferenceToAnEmptyCellBlocks(self):
        self.sheet.set("C5", "=D2")
        self.assertRefused(lambda: self.sheet.removeRows("2", 1), "cell C5 uses D2")

    def testAnotherObjectBlocks(self):
        box = self.doc.addObject("Part::Box", "Box")
        box.setExpression("Length", "Sheet.A2")
        self.doc.recompute()
        self.assertRefused(lambda: self.sheet.removeRows("2", 1), "Box", "Length", "Sheet.A2")
        self.assertEqual(dict(box.ExpressionEngine)["Length"], "Sheet.A2")
        self.doc.recompute()
        self.assertAlmostEqual(box.Length.Value, 20)

    def testAnotherSheetBlocks(self):
        other = self.doc.addObject("Spreadsheet::Sheet", "Other")
        other.set("A1", "=Sheet.A2")
        self.doc.recompute()
        self.assertRefused(lambda: self.sheet.removeRows("2", 1), "Other", "Sheet.A2")

    def testAnAliasOnARemovedCellBlocks(self):
        self.sheet.setAlias("A3", "third")
        self.sheet.set("C1", "=third")
        box = self.doc.addObject("Part::Box", "Box")
        box.setExpression("Width", "Sheet.third")
        self.doc.recompute()
        self.assertRefused(
            lambda: self.sheet.removeRows("3", 1), "cell C1 uses third", "Box", "Sheet.third"
        )
        self.assertEqual(self.sheet.getAlias("A3"), "third")

    def testAnUnusedAliasDoesNotBlock(self):
        self.sheet.setAlias("A3", "third")
        self.sheet.removeRows("3", 1)
        self.assertEqual(self.sheet.getContents("A3"), "")

    def testAColumnRemoveBlocks(self):
        self.sheet.set("E1", "=B2 * 3")
        box = self.doc.addObject("Part::Box", "Box")
        box.setExpression("Height", "Sheet.B1")
        self.doc.recompute()
        message = self.assertRefused(
            lambda: self.sheet.removeColumns("B", 1), "cell E1 uses B2", "Box", "Sheet.B1"
        )
        self.assertTrue(message.startswith("Cannot remove column B:"), message)

    def testAReferenceFromInsideTheRemovedRowsDoesNotBlock(self):
        self.sheet.set("C2", "=A2 + A3")
        self.sheet.set("C3", "=A2")
        self.sheet.set("C5", "=A4")
        self.doc.recompute()
        self.sheet.removeRows("2", 2)
        self.doc.recompute()
        self.assertEqual(self.sheet.getContents("A2"), "")
        self.assertEqual(self.sheet.getContents("C3"), "=A2")

    def testARemoveWithNoReferencesIntoItWorks(self):
        self.sheet.set("C1", "=A1")
        self.sheet.set("C5", "=A3 + B1")
        self.doc.recompute()
        self.sheet.removeRows("2", 1)
        self.doc.recompute()
        self.assertEqual(self.sheet.getContents("C1"), "=A1")
        self.assertEqual(self.sheet.getContents("C4"), "=A2 + B1")
        self.assertEqual(self.sheet.C4, 31)

    def testEveryBlockerIsNamedUpToFive(self):
        for row in range(1, 8):
            self.sheet.set("D%d" % (row + 4), "=A2 + %d" % row)
        self.doc.recompute()
        message = self.assertRefused(lambda: self.sheet.removeRows("2", 1), "and 2 more")
        named = [
            c for c in ("D5", "D6", "D7", "D8", "D9", "D10", "D11") if "cell %s " % c in message
        ]
        self.assertEqual(len(named), 5, message)
        self.assertTrue(message.endswith("Change them first."), message)

    def testUndoAfterARefusedRemoveChangesNothing(self):
        self.sheet.set("C1", "=A2")
        self.doc.recompute()
        self.doc.clearUndos()
        before = self.contents()
        self.doc.openTransaction("remove")
        with self.assertRaises(ValueError):
            self.sheet.removeRows("2", 1)
        self.doc.commitTransaction()
        self.doc.undo()
        self.doc.recompute()
        self.assertEqual(self.contents(), before)
        self.assertEqual(self.sheet.C1, 20)


class TestSpreadsheetNumbersSaveExact(unittest.TestCase):
    """Register 824: an expression's number was printed at 15 digits for its
    content line and for saving, so 0.1 + 0.2 (0.30000000000000004) came back
    from a save as 0.3 -- in a cell, and in an object's expression once it
    recomputed. Numbers print in the shortest text that reads back exactly."""

    X = 0.1 + 0.2

    def setUp(self):
        self.doc = FreeCAD.newDocument("NumbersExact")
        self.sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        self.dir = tempfile.mkdtemp(prefix="fc_exact_")

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            if name.startswith("NumbersExact") or name == "exact":
                FreeCAD.closeDocument(name)
        import shutil

        shutil.rmtree(self.dir, ignore_errors=True)

    def reopened(self):
        path = os.path.join(self.dir, "exact.FCStd")
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        for obj in self.doc.Objects:
            obj.touch()
        self.doc.recompute()
        return self.doc

    @staticmethod
    def number(value):
        return value.Value if hasattr(value, "Value") else value

    def testTheContentLineKeepsEveryDigit(self):
        for formula, content in (
            ("=0.30000000000000004", "0.30000000000000004"),
            ("0.30000000000000004", "0.30000000000000004"),
            ("=0.30000000000000004 mm", "=0.30000000000000004 mm"),
        ):
            self.sheet.set("A1", formula)
            self.assertEqual(self.sheet.getContents("A1"), content, formula)

    def testShortNumbersStayShort(self):
        for formula, content in (
            ("=0.1", "0.1"),
            ("25", "25"),
            ("=2.5 mm", "=2.5 mm"),
            # round numbers are not written with an exponent
            ("20", "20"),
            ("=60", "60"),
            ("1500", "1500"),
            ("=100 mm", "=100 mm"),
        ):
            self.sheet.set("A1", formula)
            self.assertEqual(self.sheet.getContents("A1"), content, formula)

    def testSettingTheContentLineAgainKeepsTheValue(self):
        """what edit-and-Enter does: the content text set back"""
        self.sheet.set("A1", "=0.30000000000000004 mm")
        self.sheet.set("A1", self.sheet.getContents("A1"))
        self.doc.recompute()
        self.assertEqual(self.sheet.A1.Value, self.X)

    def testCellsSurviveASave(self):
        for cell, formula in (
            ("A1", "=0.30000000000000004"),
            ("A2", "0.30000000000000004"),
            ("A3", "=0.30000000000000004 mm"),
        ):
            self.sheet.set(cell, formula)
        self.doc.recompute()
        sheet = self.reopened().getObject("Sheet")
        for cell in ("A1", "A2", "A3"):
            self.assertEqual(self.number(getattr(sheet, cell)), self.X, cell)

    def testAnObjectsExpressionSurvivesASave(self):
        box = self.doc.addObject("Part::Box", "Box")
        box.setExpression("Length", "0.30000000000000004 mm")
        self.doc.recompute()
        self.assertEqual(box.Length.Value, self.X)
        box = self.reopened().getObject("Box")
        self.assertEqual(box.Length.Value, self.X)

    def testTheForumCases(self):
        """forum t=44057: 0.1 prints 0.1, and 1.000000000000001 survives a save"""
        self.sheet.set("A1", "=0.1")
        self.sheet.set("A2", "=1.000000000000001")
        self.doc.recompute()
        self.assertEqual(self.sheet.getContents("A1"), "0.1")
        self.assertEqual(self.sheet.getContents("A2"), "1.000000000000001")
        sheet = self.reopened().getObject("Sheet")
        self.assertEqual(sheet.A1, 0.1)
        self.assertEqual(sheet.A2, 1.000000000000001)


class TestSpreadsheetTypedCompoundUnits(unittest.TestCase):
    """Register 806: a typed value with a compound unit ("2 m^2", "1 kg/m^3")
    became text, while "5 N" or "25mm" became a quantity."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("TypedUnits")
        self.sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def typed(self, text):
        self.sheet.set("A1", text)
        self.doc.recompute()
        return self.sheet.getContents("A1"), self.sheet.A1

    def testCompoundUnitsAreQuantities(self):
        for text, mm in (
            ("2 m^2", 2e6),
            ("3 mm^2", 3.0),
            ("1 kg/m^3", 1e-9),
            ("5 N*m", 5e6),
            ("2 m^2/s", 2e6),
            ("1 m/s", 1e3),
            ("1 kg*m^-3", 1e-9),
        ):
            contents, value = self.typed(text)
            self.assertTrue(contents.startswith("="), (text, contents))
            self.assertAlmostEqual(value.Value, mm, msg=text, delta=abs(mm) * 1e-9)

    def testArithmeticTypedWithoutEqualsStaysText(self):
        for text in ("2 * 3 mm", "2 m^2 + 1", "m^2"):
            contents, value = self.typed(text)
            self.assertEqual(value, text, text)

    def testAnAliasNamedLikeAUnitIsTheAlias(self):
        """a name the sheet resolves (an alias) is not taken as the unit"""
        self.sheet.set("B1", "2")
        self.sheet.setAlias("B1", "s")
        self.doc.recompute()
        contents, value = self.typed("1 m/s")
        self.assertEqual(value, "1 m/s")

    def testSimpleOnesAsBefore(self):
        self.assertEqual(str(self.typed("25mm")[1]), "25.0 mm")
        self.assertEqual(str(self.typed("5 N")[1]), "5000.0 mm*kg/s^2")


class TestSpreadsheetUndoUnresolvedRange(unittest.TestCase):
    """Register 788: a sheet holding a formula whose range no longer resolves --
    the alias it starts at cleared -- could not undo or redo ANY edit. Undo
    restores the sheet by copying each cell back, and the copy of the broken
    cell threw ("Invalid cell address 'first'") and stopped the restore, so the
    edit stayed. Undo and redo restore every cell, and the broken one keeps its
    formula and shows its error."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("UndoUnresolvedRange")
        self.doc.UndoMode = 1
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        for cell, value in (("A1", "1"), ("A2", "2"), ("A3", "3")):
            sheet.set(cell, value)
        sheet.setAlias("A1", "first")
        sheet.set("C9", "=sum(first:A3)")
        self.doc.recompute()
        self.assertEqual(sheet.C9, 6)
        sheet.setAlias("A1", "")
        self.doc.recompute()
        self.doc.clearUndos()
        self.sheet = sheet

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def edit(self, name, change):
        self.doc.openTransaction(name)
        change()
        self.doc.commitTransaction()
        self.doc.recompute()

    def assertBroken(self):
        """C9 keeps its formula as written and shows the error"""
        self.assertEqual(self.sheet.getContents("C9"), "=sum(first:A3)")
        self.doc.recompute()
        self.assertTrue(str(self.sheet.C9).startswith("ERR:"), self.sheet.C9)
        self.assertIn("first", str(self.sheet.C9))

    def testTheBrokenCellShowsItsError(self):
        self.assertBroken()

    def testTheOtherCellsStillCompute(self):
        """the broken cell does not stop the sheet's recompute"""
        self.doc.recompute()
        self.sheet.set("B1", "7")
        self.sheet.set("B2", "=B1*2")
        self.doc.recompute()
        self.assertEqual((self.sheet.B1, self.sheet.B2), (7, 14))
        self.assertBroken()

    def testRecomputesKeepTheFormula(self):
        """the formula is not turned into text by the recomputes after its error"""
        for _ in range(3):
            self.doc.recompute()
        self.assertBroken()

    def testATypedRangeWithAMissingAliasIsAFormula(self):
        """as a single cell reference to a missing alias is: kept, with its
        error, and mended by the alias -- it was turned into text for good"""
        self.sheet.set("D1", "=sum(nosuch:A3)")
        self.sheet.set("D2", "=nosuch")
        self.doc.recompute()
        self.assertEqual(self.sheet.getContents("D1"), "=sum(nosuch:A3)")
        self.assertTrue(str(self.sheet.D1).startswith("ERR:"), self.sheet.D1)
        self.assertTrue(str(self.sheet.D2).startswith("ERR:"), self.sheet.D2)
        self.sheet.setAlias("A2", "nosuch")
        self.doc.recompute()
        self.assertEqual((self.sheet.D1, self.sheet.D2), (5, 2))

    def testTheAliasBackMendsIt(self):
        self.doc.recompute()
        self.doc.recompute()
        self.sheet.setAlias("A1", "first")
        self.doc.recompute()
        self.assertEqual(self.sheet.getContents("C9"), "=sum(first:A3)")
        self.assertEqual(self.sheet.C9, 6)

    def testUndoAnEditElsewhere(self):
        self.edit("edit", lambda: self.sheet.set("B1", "7"))
        self.assertEqual(self.sheet.getContents("B1"), "7")
        self.doc.undo()
        self.assertEqual(self.sheet.getContents("B1"), "")
        self.assertBroken()

    def testRedoTheEditElsewhere(self):
        self.edit("edit", lambda: self.sheet.set("B1", "7"))
        self.doc.undo()
        self.doc.redo()
        self.assertEqual(self.sheet.getContents("B1"), "7")
        self.doc.recompute()
        self.assertEqual(self.sheet.B1, 7)
        self.assertBroken()

    def testUndoAFixOfTheBrokenCell(self):
        self.edit("fix", lambda: self.sheet.set("C9", "=sum(A1:A3)"))
        self.assertEqual(self.sheet.C9, 6)
        self.doc.undo()
        self.assertBroken()

    def testUndoRestoresTheBrokenCellsLook(self):
        """the rest of the cell -- style, alignment, colour -- comes back too"""
        self.sheet.setStyle("C9", "bold")
        self.sheet.setAlignment("C9", "right")
        self.sheet.setBackground("C9", (1.0, 0.0, 0.0))
        self.doc.recompute()
        self.doc.clearUndos()
        look = (
            self.sheet.getStyle("C9"),
            self.sheet.getAlignment("C9"),
            self.sheet.getBackground("C9"),
        )

        def restyle():
            self.sheet.setStyle("C9", "italic")
            self.sheet.setAlignment("C9", "left")
            self.sheet.setBackground("C9", (0.0, 0.0, 1.0))

        self.edit("look", restyle)
        self.doc.undo()
        self.assertEqual(
            (
                self.sheet.getStyle("C9"),
                self.sheet.getAlignment("C9"),
                self.sheet.getBackground("C9"),
            ),
            look,
        )
        self.assertBroken()

    def testUndoTheAliasClearMendsTheRange(self):
        sheet = self.sheet
        sheet.setAlias("A1", "first")
        self.doc.recompute()
        self.assertEqual(sheet.C9, 6)
        self.doc.clearUndos()
        self.edit("unalias", lambda: sheet.setAlias("A1", ""))
        self.doc.undo()
        self.assertEqual(sheet.getAlias("A1"), "first")
        self.doc.recompute()
        self.assertEqual(sheet.C9, 6)
        self.doc.redo()
        self.assertIsNone(sheet.getAlias("A1"))
        self.assertBroken()

    def testTheSheetStaysEditableAfterTheUndo(self):
        self.edit("edit", lambda: self.sheet.set("B1", "7"))
        self.doc.undo()
        self.edit("again", lambda: self.sheet.set("B2", "=A2*10"))
        self.assertEqual(self.sheet.B2, 20)
        self.doc.undo()
        self.assertEqual(self.sheet.getContents("B2"), "")
        self.assertEqual(self.sheet.getContents("B1"), "")


class TestSpreadsheetInchIn(unittest.TestCase):
    """Register 804: "=1 in" in a cell became text without a word ('in' is the
    membership operator). The cell now says to write 'inch'."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("InchIn")
        self.sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def testACellWithInSaysInch(self):
        """the reason is reported where a formula that does not parse is"""
        heard = []

        def observer(notifier, message, level):
            heard.append(message)

        FreeCAD.Console.AttachObserver(observer)
        try:
            self.sheet.set("A1", "=1 in + 1 mm")
            self.doc.recompute()
        finally:
            FreeCAD.Console.DetachObserver(observer)
        self.assertTrue(any("inch" in m and "A1" in m for m in heard), heard)

    def testInchWorks(self):
        self.sheet.set("A1", "=1 inch + 1 mm")
        self.doc.recompute()
        self.assertAlmostEqual(self.sheet.A1.Value, 26.4)

    def testAnExpressionWithInSaysInch(self):
        box = self.doc.addObject("Part::Box", "Box")
        with self.assertRaises(Exception) as caught:
            box.setExpression("Width", "2 in + 1 mm")
        self.assertIn("inch", str(caught.exception))
        self.assertNotIn("Width", dict(box.ExpressionEngine))


class TestSpreadsheetPercentUnits(unittest.TestCase):
    """Register 822: % took the dividend's unit whatever the divider's was, so
    7 mm % 2 kg was a silent 1 mm. A divider of another unit is an error; the
    same unit or a plain number works as before (the divider's sign, unlike
    mod(), which upstream keeps as #3128 ruled)."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("PercentUnits")
        self.sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def value(self, formula):
        self.sheet.set("A1", formula)
        self.doc.recompute()
        return self.sheet.A1

    def testADividerOfAnotherUnitIsAnError(self):
        for formula in ("=7 mm % 2 kg", "=7 mm % 2 s"):
            self.assertTrue(str(self.value(formula)).startswith("ERR:"), formula)

    def testTheSameUnitOrAPlainNumberAsBefore(self):
        for formula, want in (
            ("=7 mm % 2 mm", "1.0 mm"),
            ("=1 m % 30 cm", "100.0 mm"),
            ("=7 mm % 2", "1.0 mm"),
            ("=-7 mm % 2 mm", "1.0 mm"),
        ):
            self.assertEqual(str(self.value(formula)), want, formula)
        self.assertEqual(self.value("=-7 % 2"), 1)


class TestSpreadsheetBoundCellRefusesSet(unittest.TestCase):
    """Register 811: set() on a bound cell was silently dropped -- the binding
    kept its value and nothing said why. It raises, naming the cell."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("BoundCellSet")
        self.src = self.doc.addObject("Spreadsheet::Sheet", "Src")
        for i, v in enumerate(("10 mm", "20 mm", "30 mm"), 1):
            self.src.set("A%d" % i, v)
        self.dst = self.doc.addObject("Spreadsheet::Sheet", "Dst")
        self.dst.setExpression(".cells.Bind.B1.B3", "tuple(Src.cells, <<A1>>, <<A3>>)")
        self.doc.recompute()

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def testSetOnABoundCellRaises(self):
        with self.assertRaises(ValueError) as caught:
            self.dst.set("B2", "99")
        self.assertIn("B2", str(caught.exception))
        self.assertIn("bound", str(caught.exception))
        self.doc.recompute()
        self.assertEqual(str(self.dst.B2), "20.0 mm")

    def testTheBindingStillFollows(self):
        self.src.set("A2", "25 mm")
        self.doc.recompute()
        self.assertEqual(str(self.dst.B2), "25.0 mm")

    def testAnUnboundCellNextToItIsSet(self):
        self.dst.set("C2", "99")
        self.doc.recompute()
        self.assertEqual(self.dst.C2, 99)

    def testUnboundItIsSetAgain(self):
        self.dst.setExpression(".cells.Bind.B1.B3", None)
        self.doc.recompute()
        self.dst.set("B2", "99")
        self.doc.recompute()
        self.assertEqual(self.dst.B2, 99)


def _write_xlsx(path, sheets, defined_names=(), strings=()):
    """Writes an Excel-layout workbook (registers 814-820). sheets: (name, sheetId,
    file name, cells xml, merges); the r:ids go in reverse order of the files, so
    a reader must follow them. strings: each a list of runs (rich text if more
    than one)."""
    import zipfile

    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pns = "http://schemas.openxmlformats.org/package/2006/relationships"
    head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    book_sheets = "".join(
        '<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (name, sid, 10 + len(sheets) - i)
        for i, (name, sid, _, _, _) in enumerate(sheets)
    )
    names = "".join('<definedName name="%s">%s</definedName>' % n for n in defined_names)
    rels = "".join(
        '<Relationship Id="rId%d" Type="%s/worksheet" Target="worksheets/%s"/>'
        % (10 + len(sheets) - i, rns, f)
        for i, (_, _, f, _, _) in enumerate(sheets)
    )
    rels += '<Relationship Id="rId1" Type="%s/sharedStrings" Target="sharedStrings.xml"/>' % rns

    def si(runs):
        if len(runs) == 1:
            return "<si><t>%s</t></si>" % runs[0]
        return "<si>%s</si>" % "".join(
            '<r><rPr><b/></rPr><t xml:space="preserve">%s</t></r>' % r for r in runs
        )

    parts = {
        "[Content_Types].xml": head
        + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/></Types>',
        "_rels/.rels": head
        + '<Relationships xmlns="%s"><Relationship Id="rId1" Type="%s/officeDocument" '
        'Target="xl/workbook.xml"/></Relationships>' % (pns, rns),
        "xl/workbook.xml": head
        + '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets><definedNames>%s</definedNames>'
        "</workbook>" % (ns, rns, book_sheets, names),
        "xl/_rels/workbook.xml.rels": head
        + '<Relationships xmlns="%s">%s</Relationships>' % (pns, rels),
        "xl/sharedStrings.xml": head
        + '<sst xmlns="%s">%s</sst>' % (ns, "".join(si(s) for s in strings)),
    }
    for _, _, f, cells, merges in sheets:
        m = ""
        if merges:
            m = "<mergeCells>%s</mergeCells>" % "".join('<mergeCell ref="%s"/>' % x for x in merges)
        parts["xl/worksheets/" + f] = (
            head
            + '<worksheet xmlns="%s"><sheetData>%s</sheetData>%s</worksheet>'
            % (
                ns,
                cells,
                m,
            )
        )
    with zipfile.ZipFile(path, "w") as z:
        for name, text in parts.items():
            z.writestr(name, text)


class TestSpreadsheetXlsxImport(unittest.TestCase):
    """Registers 814-820: importing an Excel workbook (importXLSX)."""

    STRINGS = [["Length"], ["Bold ", "and plain"], ["after the rich one"], ["big"]]
    MAIN = (
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1"><v>25</v></c>'
        '<c r="C1" t="s"><v>3</v></c></row>'
        '<row r="2"><c r="A2" t="s"><v>1</v></c><c r="B2"><v>12.5</v></c>'
        '<c r="C2" t="s"><v>2</v></c></row>'
        '<row r="3"><c r="B3"><f>B1*B2</f><v>312.5</v></c>'
        '<c r="C3" t="str"><f>IF(B1&gt;20,"big","small")</f><v>big</v></c></row>'
        '<row r="4"><c r="B4"><f>ROUND(B2,0)</f><v>13</v></c>'
        "<c r=\"C4\"><f>'Data Sheet'!A1*2</f><v>14</v></c></row>"
        '<row r="5"><c r="B5" t="b"><v>1</v></c><c r="C5" t="b"><v>0</v></c></row>'
        '<row r="6"><c r="B6" t="str"><v>plain text</v></c><c r="C6" t="e"><v>#N/A</v></c></row>'
        '<row r="7"><c r="B7"><f>len*2</f><v>50</v></c><c r="C7"><f>dat+1</f><v>8</v></c></row>'
        '<row r="8"><c r="B8"><f>Other!A1+1</f><v>4</v></c></row>'
        '<row r="9"><c r="B9" t="str"><f>IF(B1&gt;20,"=B1+1","small")</f><v>=B1+1</v></c></row>'
    )

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc_xlsx_")
        self.path = os.path.join(self.dir, "Plant parts.xlsx")
        _write_xlsx(
            self.path,
            [
                ("Main", 3, "sheetB.xml", self.MAIN, ["D1:E2"]),
                ("Data Sheet", 7, "sheetA.xml", '<row r="1"><c r="A1"><v>7</v></c></row>', []),
                ("Other", 9, "sheet1.xml", '<row r="1"><c r="A1"><v>3</v></c></row>', []),
            ],
            defined_names=[
                ("len", "Main!$B$1"),
                ("dat", "'Data Sheet'!$A$1"),
                ("_xlnm.Print_Area", "Main!$A$1:$C$8"),
                ("span", "Main!$B$1:$B$2"),
            ],
            strings=self.STRINGS,
        )
        self.heard = []
        self.doc = None
        FreeCAD.Console.AttachObserver(self.observer)
        try:
            import importXLSX

            self.doc = importXLSX.open(self.path)
        finally:
            FreeCAD.Console.DetachObserver(self.observer)
        self.doc.recompute()

    def observer(self, notifier, message, level):
        self.heard.append(message)

    def tearDown(self):
        if getattr(self, "doc", None):
            FreeCAD.closeDocument(self.doc.Name)
        import shutil

        shutil.rmtree(self.dir, ignore_errors=True)

    def sheet(self, label):
        found = self.doc.getObjectsByLabel(label)
        self.assertEqual(len(found), 1, [o.Label for o in self.doc.Objects])
        return found[0]

    def testSheetsFollowTheirRelationships(self):
        """814: a sheet's file is found through its r:id, not its sheetId"""
        self.assertEqual(self.sheet("Main").getContents("B1"), "25")
        self.assertEqual(self.sheet("Data Sheet").A1, 7)
        self.assertEqual(self.sheet("Other").A1, 3)

    def testAQuotedSheetInADefinedName(self):
        """815: 'Data Sheet'!$A$1 names a cell of Data Sheet"""
        self.assertEqual(self.sheet("Data Sheet").getAlias("A1"), "dat")
        self.assertEqual(self.sheet("Main").C7, 8)

    def testOtherDefinedNamesAreSkippedAndSaid(self):
        """815: a print area or a range name is not a cell alias -- skipped, said"""
        main = self.sheet("Main")
        self.assertEqual(main.getAlias("B1"), "len")
        self.assertEqual(main.B7, 50)
        self.assertTrue(any("span" in m for m in self.heard), self.heard)

    def testASpacedSheetKeepsItsNameAndIsReferenced(self):
        """816: the Label keeps the space, and 'Data Sheet'!A1 is translated"""
        main = self.sheet("Main")
        self.assertFalse(main.getContents("C4").startswith("'"), main.getContents("C4"))
        self.assertEqual(main.C4, 14)
        self.assertEqual(main.B8, 4)

    def testStringLiteralsAreTranslated(self):
        """817: IF(B1>20,"big","small") computes "big" """
        main = self.sheet("Main")
        self.assertFalse(main.getContents("C3").startswith("'"), main.getContents("C3"))
        self.assertEqual(main.C3, "big")

    def testAnUntranslatedFormulaKeepsExcelsValueAndSaysSo(self):
        """817: ROUND(B2,0) has no translation: Excel's value, and a warning naming the cell"""
        main = self.sheet("Main")
        self.assertEqual(main.B4, 13)
        self.assertTrue(any("B4" in m and "ROUND" in m for m in self.heard), self.heard)

    def testAFormulaGivingATextLikeAFormulaStays(self):
        """817 with 821: a value that begins with '=' is no sign of an unreadable formula"""
        main = self.sheet("Main")
        self.assertEqual(main.B9, "=B1+1")
        self.assertIn("B1", main.getContents("B9"))
        self.assertIn("small", main.getContents("B9"))
        self.assertFalse(any("B9" in m for m in self.heard), self.heard)

    def testBooleanTextAndErrorCells(self):
        """818: t="b", t="str" and t="e" cells are imported"""
        main = self.sheet("Main")
        self.assertEqual((main.B5, main.C5), (True, False))
        self.assertEqual(main.B6, "plain text")
        self.assertEqual(main.getContents("C6"), "#N/A")

    def testMergedRanges(self):
        """819: merged ranges come in merged"""
        import re

        saved = bytes(self.sheet("Main").dumpPropertyContent("cells", Compression=0)).decode(
            "latin-1"
        )
        cell = re.search(r'<Cell [^>]*address="D1"[^>]*>', saved)
        self.assertTrue(cell, saved[:400])
        self.assertIn('rowSpan="2"', cell.group(0))
        self.assertIn('colSpan="2"', cell.group(0))

    def testTheDocumentIsNamedAfterTheFile(self):
        """820"""
        self.assertEqual(self.doc.Label, "Plant parts")

    def testRichTextStringsKeepEveryLaterString(self):
        """a shared string of several runs is one string; the ones after it keep their index"""
        main = self.sheet("Main")
        self.assertEqual(main.A2, "Bold and plain")
        self.assertEqual(main.C2, "after the rich one")
        self.assertEqual(main.C1, "big")

    def testNumbersTextAndFormulasStillImport(self):
        main = self.sheet("Main")
        self.assertEqual((main.A1, main.B1, main.B2, main.B3), ("Length", 25, 12.5, 312.5))
        self.assertEqual(main.getContents("B3"), "=B1 * B2")


class TestSpreadsheetValuesKeptByAScript(unittest.TestCase):
    """What a script keeps of a sheet -- its cells, column widths, row heights --
    after the sheet is gone (register 1177). The kept object was not told: the
    next look at a cell read freed memory.
    """

    KEPT = ("cells", "columnWidths", "rowHeights")

    def setUp(self):
        self.doc = FreeCAD.newDocument("SheetKept")
        self.addCleanup(self.close)

    def close(self):
        if "SheetKept" in FreeCAD.listDocuments():
            FreeCAD.closeDocument("SheetKept")

    def sheet(self, undo):
        self.doc.UndoMode = 1 if undo else 0
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "42")
        self.doc.recompute()
        kept = {name: getattr(sheet, name) for name in self.KEPT}
        self.assertEqual(kept["cells"]["A1"], 42)
        return kept

    def checkGone(self, kept):
        # over what was given back, for whoever still reads it
        junk = [b"\xee" * n for n in range(64, 8192, 16) for _ in range(4)]
        with self.assertRaises(ReferenceError):
            kept["cells"]["A1"]
        for name in self.KEPT:
            with self.subTest(name=name), self.assertRaises(ReferenceError):
                repr(kept[name])
        del junk

    def testSheetDeleted(self):
        kept = self.sheet(False)
        self.doc.removeObject("Sheet")
        # which gives the sheet back
        self.doc.recompute()
        self.checkGone(kept)

    def testDocumentClosed(self):
        kept = self.sheet(True)
        FreeCAD.closeDocument("SheetKept")
        self.checkGone(kept)

    def testDeletedInAStep(self):
        """The undo step keeps the sheet, and what was kept of it goes on; it
        goes when the step does"""
        kept = self.sheet(True)
        self.doc.openTransaction("Delete")
        self.doc.removeObject("Sheet")
        self.doc.commitTransaction()
        self.assertEqual(kept["cells"]["A1"], 42)
        self.doc.undo()
        self.assertEqual(kept["cells"]["A1"], 42)
        self.assertIs(self.doc.Sheet.cells, kept["cells"])
        self.doc.redo()
        self.doc.clearUndos()
        self.checkGone(kept)
