# SPDX-License-Identifier: LGPL-2.1-or-later

from FluidTests.TestStudy import (
    TestBackends,
    TestBodies,
    TestInlets,
    TestSteady,
    TestHeat,
    TestBuoyancy,
    TestFreeStream,
    TestStudy,
    TestResults,
)
from FluidTests.TestDownload import TestDownload
from FluidTests.TestOpenFoam import (
    TestOpenFoamCavity,
    TestOpenFoamCylinder,
    TestOpenFoamSphere,
    TestOpenFoamDamBreak,
    TestOpenFoamHeatedPipe,
    TestOpenFoamChimney,
    TestOpenFoamCouette,
    TestOpenFoamStirrer,
    TestOpenFoamDriven,
    TestOpenFoamHeatedSquare,
    TestOpenFoamTurbulentHeatedPipe,
    TestOpenFoamPipe,
    TestOpenFoamShedding,
    TestOpenFoamSolidPart,
    TestOpenFoamStep,
    TestOpenFoamStillWater,
)
from FluidTests.TestSplish import (
    TestSplishDamBreak,
    TestSplishFloating,
    TestSplishJet,
    TestSplishMechanism,
    TestSplishPlates,
    TestSplishStillWater,
)
from FluidTests.TestPlayback import (
    TestColors,
    TestDoubts,
    TestSteadyDoubts,
    TestFlowDoubts,
    TestVideoPlan,
    TestWarmthDoubts,
    TestTracers,
    TestCuts,
    TestCutArrows,
    TestFrames,
    TestMovedParts,
    TestTurnedParts,
    TestSetUp,
    TestFrameView,
)

# Use the modules so that code checkers don't complain (flake8)
True if TestBackends else False
True if TestStudy else False
True if TestResults else False
True if TestFrames else False
True if TestDoubts else False
True if TestFlowDoubts else False
True if TestWarmthDoubts else False
True if TestTracers else False
True if TestCuts else False
True if TestCutArrows else False
True if TestSetUp else False
True if TestFrameView else False
True if TestOpenFoamDamBreak else False
True if TestDownload else False
True if TestSplishDamBreak else False
True if TestOpenFoamStillWater else False
True if TestSplishStillWater else False
True if TestSplishPlates else False
True if TestBodies else False
True if TestMovedParts else False
True if TestSplishFloating else False
True if TestInlets else False
True if TestSplishJet else False
True if TestSteady else False
True if TestHeat else False
True if TestBuoyancy else False
True if TestFreeStream else False
True if TestSplishMechanism else False
True if TestOpenFoamPipe else False
True if TestOpenFoamHeatedPipe else False
True if TestOpenFoamChimney else False
True if TestOpenFoamCouette else False
True if TestOpenFoamStirrer else False
True if TestOpenFoamDriven else False
True if TestOpenFoamHeatedSquare else False
True if TestOpenFoamTurbulentHeatedPipe else False
True if TestOpenFoamStep else False
True if TestOpenFoamShedding else False
True if TestOpenFoamCavity else False
True if TestOpenFoamCylinder else False
True if TestOpenFoamSphere else False
True if TestColors else False
True if TestSteadyDoubts else False
True if TestTurnedParts else False
