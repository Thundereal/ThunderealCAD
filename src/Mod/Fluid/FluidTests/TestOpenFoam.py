# SPDX-License-Identifier: LGPL-2.1-or-later

# The dam break run on OpenFOAM (docs/FluidSimulation.md sec 12, S2), where
# there is one on this machine: found by the preference Mod/Fluid/
# OpenFoamPath, the environment's FLUID_OPENFOAM_PATH or PATH, or in the
# usual places. Skipped where there is none.

import unittest

from FluidTests.Cavity import Cavity
from FluidTests.Chimney import Chimney
from FluidTests.Couette import Couette
from FluidTests.Stirrer import Stirrer
from FluidTests.Driven import Driven
from FluidTests.Cylinder import Cylinder
from FluidTests.Sphere import Sphere
from FluidTests.DamBreak import DamBreak, G
from FluidTests.HeatedPipe import HeatedPipe, TurbulentHeatedPipe
from FluidTests.HeatedSquare import HeatedSquare
from FluidTests.Pipe import Pipe
from FluidTests.Shedding import Shedding
from FluidTests.SolidPart import SolidPart
from FluidTests.Step import Step
from FluidTests.StillWater import StillWater


class TestOpenFoamDamBreak(DamBreak, unittest.TestCase):
    BACKEND = "OpenFOAM"
    KIND = "Surface"

    def checkPressure(self, times, heights, pressures):
        super().checkPressure(times, heights, pressures)
        # at the start it is below the column's weight -- the water is
        # already falling
        weight = 998.2 * G * 0.098
        self.assertLess(pressures[0], 1.05 * weight)
        self.assertGreater(pressures[0], 0.3 * weight)


class TestOpenFoamStillWater(StillWater, unittest.TestCase):
    BACKEND = "OpenFOAM"
    KIND = "Surface"


class TestOpenFoamPipe(Pipe, unittest.TestCase):
    BACKEND = "OpenFOAM"


class TestOpenFoamHeatedPipe(HeatedPipe, unittest.TestCase):
    BACKEND = "OpenFOAM"


class TestOpenFoamTurbulentHeatedPipe(TurbulentHeatedPipe, unittest.TestCase):
    BACKEND = "OpenFOAM"


class TestOpenFoamHeatedSquare(HeatedSquare, unittest.TestCase):
    BACKEND = "OpenFOAM"


class TestOpenFoamSolidPart(SolidPart, unittest.TestCase):
    BACKEND = "OpenFOAM"


class TestOpenFoamChimney(Chimney, unittest.TestCase):
    BACKEND = "OpenFOAM"


class TestOpenFoamCouette(Couette, unittest.TestCase):
    BACKEND = "OpenFOAM"


class TestOpenFoamStirrer(Stirrer, unittest.TestCase):
    BACKEND = "OpenFOAM"


class TestOpenFoamDriven(Driven, unittest.TestCase):
    BACKEND = "OpenFOAM"


class TestOpenFoamStep(Step, unittest.TestCase):
    BACKEND = "OpenFOAM"


class TestOpenFoamShedding(Shedding, unittest.TestCase):
    BACKEND = "OpenFOAM"


class TestOpenFoamCavity(Cavity, unittest.TestCase):
    BACKEND = "OpenFOAM"


class TestOpenFoamCylinder(Cylinder, unittest.TestCase):
    BACKEND = "OpenFOAM"


class TestOpenFoamSphere(Sphere, unittest.TestCase):
    BACKEND = "OpenFOAM"
