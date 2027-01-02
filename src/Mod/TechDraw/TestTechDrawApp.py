# **************************************************************************
#   Copyright (c) 2015 WandererFan <wandererfan@gmail.com>                *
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
# **************************************************************************

#tests that do not require Gui

import os

# A parameter read on a projection's worker throws in these tests, rather than
# being only logged (Base ParameterWorkerScope): such a read crashed in Xerces,
# and the suite keeps the property once it holds. The two launchers JOIN the
# list, whoever set it first: under -t 0 one process imports every module's
# tests, and another module's (Fluid's "FluidRun") may have named its own
# before this one. Left alone: "1" (every launcher strict already) and a
# variable set empty (strictness turned off by hand).
_strict = os.environ.get("FC_PARAM_WORKER_STRICT")
if _strict is None or _strict not in ("", "1"):
    _names = [n for n in (_strict or "").split(",") if n]
    os.environ["FC_PARAM_WORKER_STRICT"] = ",".join(
        _names + [n for n in ("TechDraw", "ThreadPool") if n not in _names]
    )
from TDTest.DrawHatchTest import DrawHatchTest  # noqa: F401
from TDTest.HatchErrorKeptTest import HatchErrorKeptTest  # noqa: F401
from TDTest.ReferenceCentreTest import ReferenceCentreTest  # noqa: F401
from TDTest.AreaDimensionTest import AreaDimensionTest  # noqa: F401
from TDTest.CosmeticWrapperTest import CosmeticWrapperTest  # noqa: F401
from TDTest.CosmeticEraseUndoTest import CosmeticEraseUndoTest  # noqa: F401
from TDTest.CosmeticReopenTest import CosmeticReopenTest  # noqa: F401
from TDTest.FolderDrawingTest import FolderDrawingTest  # noqa: F401
from TDTest.TemplateFileGoneTest import TemplateFileGoneTest  # noqa: F401
from TDTest.LandmarkDimensionTest import LandmarkDimensionTest  # noqa: F401
from TDTest.DrawViewAnnotationTest import DrawViewAnnotationTest  # noqa: F401
from TDTest.DrawViewBalloonTest import DrawViewBalloonTest  # noqa: F401
from TDTest.DrawViewImageTest import DrawViewImageTest  # noqa: F401
from TDTest.DrawViewSymbolTest import DrawViewSymbolTest  # noqa: F401
from TDTest.DrawProjectionGroupTest import DrawProjectionGroupTest  # noqa: F401
from TDTest.RestoredEnumerationTest import RestoredEnumerationTest  # noqa: F401
from TDTest.DimensionReferenceTest import DimensionReferenceTest  # noqa: F401
from TDTest.DimensionInContainerTest import DimensionInContainerTest  # noqa: F401
from TDTest.DrawPageRemoveTest import DrawPageRemoveTest  # noqa: F401
from TDTest.DrawViewUndoTest import DrawViewUndoTest  # noqa: F401
from TDTest.DrawViewUndoTest import DrawViewUndoLogOffTest  # noqa: F401
from TDTest.RecomputeOnceTest import RecomputeOnceTest  # noqa: F401
from TDTest.WireJoinerFacesTest import WireJoinerFacesTest  # noqa: F401
from TDTest.UpstreamSpreadsheetAndSvgTest import UpstreamSpreadsheetAndSvgTest  # noqa: F401
from TDTest.ScaleTypePageTest import ScaleTypePageTest  # noqa: F401
from TDTest.UpstreamNullGuardsTest import UpstreamNullGuardsTest  # noqa: F401
from TDTest.UpstreamScaleAndPlacementTest import UpstreamScaleAndPlacementTest  # noqa: F401
from TDTest.MakingWasteTest import MakingWasteTest  # noqa: F401

