#**************************************************************************
#   Copyright (c) 2011 Juergen Riegel <FreeCAD@juergen-riegel.net>        *
#                                                                         *
#   This file is part of the FreeCAD CAx development system.              *
#                                                                         *
#   This program is free software; you can redistribute it and/or modify  *
#   it under the terms of the GNU Lesser General Public License (LGPL)    *
#   as published by the Free Software Foundation; either version 2 of     *
#   the License, or (at your option) any later version.                   *
#   for detail see the LICENCE text file.                                 *
#                                                                         *
#   FreeCAD is distributed in the hope that it will be useful,            *
#   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
#   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
#   GNU Library General Public License for more details.                  *
#                                                                         *
#   You should have received a copy of the GNU Library General Public     *
#   License along with FreeCAD; if not, write to the Free Software        *
#   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
#   USA                                                                   *
#**************************************************************************

#---------------------------------------------------------------------------
# define the test cases to test the FreeCAD PartDesign module
#---------------------------------------------------------------------------

# datum tools
from PartDesignTests.TestDatum import TestDatumPoint, TestDatumLine, TestDatumPlane
from PartDesignTests.TestDatum import TestCoordinateSystemInBody
from PartDesignTests.TestShapeBinder import TestShapeBinder
from PartDesignTests.TestShapeBinder import TestSubShapeBinder
from PartDesignTests.TestVarSet import TestVarSet
from PartDesignTests.TestBaseFeature import TestBaseFeature
from PartDesignTests.TestBodyMaterial import TestBodyMaterial
from PartDesignTests.TestSolidBody import TestSolidBody
from PartDesignTests.TestSplit import TestSplit
from PartDesignTests.TestAuxGroup import TestAuxGroup
from PartDesignTests.TestBodyElement import TestBodyElement, TestSolidBodyElements
from PartDesignTests.TestSketchWireProfile import TestSketchWireProfile

# additive/subtractive features & primitives
from PartDesignTests.TestPad import TestPad
from PartDesignTests.TestExtrudeSides import TestExtrudeSides
from PartDesignTests.TestPocket import TestPocket
from PartDesignTests.TestHole import TestHole
from PartDesignTests.TestRevolve import TestRevolve
from PartDesignTests.TestPipe import TestPipe
from PartDesignTests.TestLoft import TestLoft
from PartDesignTests.TestHelix import TestHelix
from PartDesignTests.TestPrimitive import TestPrimitive

# transformations and boolean
from PartDesignTests.TestMirrored import TestMirrored
from PartDesignTests.TestLinearPattern import TestLinearPattern
from PartDesignTests.TestPolarPattern import TestPolarPattern
from PartDesignTests.TestCircularPattern import TestCircularPattern
from PartDesignTests.TestPathPattern import TestPathPattern
from PartDesignTests.TestPointPattern import TestPointPattern
from PartDesignTests.TestPatternKind import TestPatternKind
from PartDesignTests.TestMultiTransform import TestMultiTransform
from PartDesignTests.TestBoolean import TestBoolean

# dressup features
from PartDesignTests.TestFillet import (
    TestFillet,
    TestFilletCorners,
    TestDressUpNamesFollow,
    TestFilletGroups,
    TestFilletSlivers,
    TestFilletPastFeatures,
    TestFilletFullRound,
)
from PartDesignTests.TestChamfer import TestChamfer, TestChamferGroups, TestChamferRenamedFirstFace
from PartDesignTests.TestDraft import TestDraft
from PartDesignTests.TestThickness import TestThickness
from PartDesignTests.TestThicken import TestThicken
from PartDesignTests.TestSheetMetalRule import TestSheetMetalRule
from PartDesignTests.TestSheetMetalBaseWall import TestSheetMetalBaseWall
from PartDesignTests.TestSheetMetalFlange import TestSheetMetalFlange
from PartDesignTests.TestSheetMetalExtendWall import TestSheetMetalExtendWall
from PartDesignTests.TestSheetMetalHem import TestSheetMetalHem
from PartDesignTests.TestSheetMetalCornerClosure import TestSheetMetalCornerClosure
from PartDesignTests.TestSheetMetalCutout import TestSheetMetalCutout
from PartDesignTests.TestSheetMetalFold import TestSheetMetalFold
from PartDesignTests.TestSheetMetalJog import TestSheetMetalJog
from PartDesignTests.TestSheetMetalTab import TestSheetMetalTab
from PartDesignTests.TestSheetMetalContourFlange import TestSheetMetalContourFlange
from PartDesignTests.TestSheetMetalJoin import TestSheetMetalJoin
from PartDesignTests.TestSheetMetalBendCuts import TestSheetMetalBendCuts
from PartDesignTests.TestSheetMetalFlat import TestSheetMetalFlat
from PartDesignTests.TestSheetMetalFlatLayout import TestSheetMetalFlatLayout
from PartDesignTests.TestSheetMetalCheck import TestSheetMetalCheck
from PartDesignTests.TestSheetMetalBendOverride import TestSheetMetalBendOverride
from PartDesignTests.TestSheetMetalRip import TestSheetMetalRip
from PartDesignTests.TestSheetMetalBendTable import TestSheetMetalBendTable
from PartDesignTests.TestSheetMetalFlatMarkings import TestSheetMetalFlatMarkings
from PartDesignTests.TestSheetMetalFlatNotches import TestSheetMetalFlatNotches
from PartDesignTests.TestSheetMetalCrossBreak import TestSheetMetalCrossBreak
from PartDesignTests.TestSheetMetalStarter import TestSheetMetalStarter
from PartDesignTests.TestSheetMetalForm import TestSheetMetalForm
from PartDesignTests.TestSheetMetalTabSlot import TestSheetMetalTabSlot
from PartDesignTests.TestSheetMetalLoftedFlange import TestSheetMetalLoftedFlange
from PartDesignTests.TestSheetMetalConvert import TestSheetMetalConvert
from PartDesignTests.TestSheetMetalPart import TestSheetMetalPart
from PartDesignTests.TestSheetMetalFlatInBend import TestSheetMetalFlatInBend
from PartDesignTests.TestSheetMetalFlatExport import TestSheetMetalFlatExport
from PartDesignTests.TestSheetMetalNames import TestSheetMetalNames
from PartDesignTests.TestChainLocations import TestChainLocations
from PartDesignTests.TestDefeaturing import TestDefeaturing
from PartDesignTests.TestSuppressed import TestSuppressed
from PartDesignTests.TestRetryOnCopy import TestRetryOnCopy

# extras
from PartDesignTests.TestInvoluteGear import TestInvoluteGear

# element names (upstream's, 83ea7e4355 and after)
from PartDesignTests.TestTopologicalNamingProblem import TestTopologicalNamingProblem
from PartDesignTests.TestNameEncoding import (
    TestNameEncoding,
    TestNameEncodingAcrossDocuments,
    TestNameIndexReadBack,
)
from PartDesignTests.TestNameStability import TestNameStability
from PartDesignTests.TestReferenceGuard import TestReferenceGuard
from PartDesignTests.TestReferenceSearch import TestReferenceSearch
from PartDesignTests.TestEarlierPlacement import TestEarlierPlacement
from PartDesignTests.TestIntersectionProfile import TestIntersectionProfile
from PartDesignTests.TestTwinReferences import TestTwinReferences
