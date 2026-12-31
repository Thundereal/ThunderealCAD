# SPDX-License-Identifier: LGPL-2.1-or-later

# The fluid simulation workbench (docs/FluidSimulation.md).


class FluidWorkbench(Workbench):
    "Fluid workbench"

    def __init__(self):
        import FluidPlayback

        self.__class__.Icon = FluidPlayback.iconPath("FluidWorkbench.svg")
        self.__class__.MenuText = "Fluid"
        self.__class__.ToolTip = "Fluid simulation workbench"

    def Initialize(self):
        from PySide.QtCore import QT_TRANSLATE_NOOP

        import os

        import FluidApp
        import FluidCommands
        import FluidPlayback

        icons = os.path.dirname(FluidPlayback.iconPath("FluidWorkbench.svg"))
        Gui.addLanguagePath(os.path.join(os.path.dirname(icons), "translations"))

        commands = [
            "Fluid_CreateStudy",
            "Fluid_AddFluid",
            "Fluid_AddBody",
            "Fluid_AddInlet",
            "Fluid_AddOutlet",
            "Fluid_AddMovingWall",
            "Fluid_AddTurningRegion",
            "Fluid_AddFreeStream",
            "Fluid_AddSlide",
            "Fluid_AddHeatedWall",
            "Fluid_AddSolidPart",
            "Fluid_AddMonitor",
            "Fluid_AddPressureMonitor",
            "Fluid_AddTemperatureMonitor",
            "Fluid_AddForceMonitor",
            "Fluid_AddTorqueMonitor",
            "Fluid_LoadToAssembly",
            "Fluid_Mechanism",
            "Fluid_RunStudy",
        ]
        self.appendToolbar(QT_TRANSLATE_NOOP("Workbench", "Fluid"), commands)
        self.appendMenu([QT_TRANSLATE_NOOP("Workbench", "&Fluid")], commands)

    def GetClassName(self):
        return "Gui::PythonWorkbench"


Gui.addWorkbench(FluidWorkbench())
