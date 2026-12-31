# SPDX-License-Identifier: LGPL-2.1-or-later

# The fluid simulation workbench (docs/FluidSimulation.md).
add_subdirectory(App)
if(BUILD_FLUID_SPLISHSPLASH)
    add_subdirectory(Runner)
endif()

set(Fluid_Scripts
    Init.py
    FluidOpenFoam.py
    FluidPlayback.py
    TestFluidWorkbench.py
)

# The workbench: its commands, its panel and its icons, which the scripts
# find beside themselves (FluidPlayback.iconPath()).
if(BUILD_GUI)
    list(APPEND Fluid_Scripts InitGui.py FluidCommands.py)
endif(BUILD_GUI)

SET(FluidIcons_SRCS
    Resources/icons/FluidWorkbench.svg
    Resources/icons/Fluid_CreateStudy.svg
    Resources/icons/Fluid_AddFluid.svg
    Resources/icons/Fluid_AddBody.svg
    Resources/icons/Fluid_AddInlet.svg
    Resources/icons/Fluid_AddOutlet.svg
    Resources/icons/Fluid_AddSlide.svg
    Resources/icons/Fluid_AddMovingWall.svg
    Resources/icons/Fluid_AddTurningRegion.svg
    Resources/icons/Fluid_AddFreeStream.svg
    Resources/icons/Fluid_AddForceMonitor.svg
    Resources/icons/Fluid_AddTorqueMonitor.svg
    Resources/icons/Fluid_LoadToAssembly.svg
    Resources/icons/Fluid_AddMonitor.svg
    Resources/icons/Fluid_AddPressureMonitor.svg
    Resources/icons/Fluid_AddHeatedWall.svg
    Resources/icons/Fluid_AddSolidPart.svg
    Resources/icons/Fluid_AddTemperatureMonitor.svg
    Resources/icons/Fluid_Mechanism.svg
    Resources/icons/Fluid_RunStudy.svg
)

# The package a type Fluid::... loads by its prefix when a file is opened
SET(FluidPackage_SRCS
    Fluid/__init__.py
)

SET(FluidTests_SRCS
    FluidTests/__init__.py
    FluidTests/TestStudy.py
    FluidTests/TestPlayback.py
    FluidTests/DamBreak.py
    FluidTests/StillWater.py
    FluidTests/Floating.py
    FluidTests/Jet.py
    FluidTests/Pipe.py
    FluidTests/Step.py
    FluidTests/Shedding.py
    FluidTests/Cavity.py
    FluidTests/Cylinder.py
    FluidTests/HeatedPipe.py
    FluidTests/SolidPart.py
    FluidTests/Chimney.py
    FluidTests/Couette.py
    FluidTests/Stirrer.py
    FluidTests/Driven.py
    FluidTests/HeatedSquare.py
    FluidTests/Sphere.py
    FluidTests/Mechanism.py
    FluidTests/TestOpenFoam.py
    FluidTests/TestSplish.py
    FluidTests/TestDownload.py
)

SET(all_files
    ${Fluid_Scripts}
    ${FluidPackage_SRCS}
    ${FluidTests_SRCS}
    ${FluidIcons_SRCS}
)

ADD_CUSTOM_TARGET(FluidScripts ALL
    SOURCES ${all_files}
)

fc_copy_sources(FluidScripts "${CMAKE_BINARY_DIR}/Mod/Fluid" ${all_files})

# Its translations lie beside the scripts, for InitGui.py to name the folder
if(BUILD_GUI)
    qt_find_and_add_translation(Fluid_QM_SRCS "Resources/translations/Fluid_*.ts"
        ${CMAKE_BINARY_DIR}/Mod/Fluid/Resources/translations)
    if(Fluid_QM_SRCS)
        add_custom_target(FluidTranslations ALL DEPENDS ${Fluid_QM_SRCS})
        INSTALL(FILES ${Fluid_QM_SRCS} DESTINATION Mod/Fluid/Resources/translations)
    endif()
endif()

INSTALL(
    FILES
    ${Fluid_Scripts}
    DESTINATION
    Mod/Fluid
)

INSTALL(
    FILES
    ${FluidTests_SRCS}
    DESTINATION
    Mod/Fluid/FluidTests
)

INSTALL(
    FILES
    ${FluidPackage_SRCS}
    DESTINATION
    Mod/Fluid/Fluid
)

INSTALL(
    FILES
    ${FluidIcons_SRCS}
    DESTINATION
    Mod/Fluid/Resources/icons
)
