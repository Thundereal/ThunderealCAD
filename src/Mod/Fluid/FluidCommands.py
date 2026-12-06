# SPDX-License-Identifier: LGPL-2.1-or-later

"""The fluid workbench's commands and its study panel: set up, run, play
back (docs/FluidSimulation.md sec 12, S1)."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide.QtCore import QT_TRANSLATE_NOOP

import FluidApp
import FluidOpenFoam
import FluidPlayback

# what Save Video draws in, kept for the next study and the next session
VIDEO_PARAMS = "User parameter:BaseApp/Preferences/Mod/Fluid"

translate = App.Qt.translate


def selected():
    return Gui.Selection.getSelection()


class CommandCreateStudy:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_CreateStudy.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_CreateStudy", "Create Study"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_CreateStudy",
                "Creates a fluid study. The solids selected are its walls: the parts the "
                "fluid cannot pass.",
            ),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        doc = App.ActiveDocument
        doc.openTransaction(translate("Fluid", "Create fluid study"))
        study = FluidPlayback.makeStudy(doc, FluidPlayback.solidsOf(selected()))
        doc.commitTransaction()
        doc.recompute()
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(study)


class CommandAddFluid:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddFluid.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddFluid", "Fluid at the Start"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddFluid",
                "The solids selected are full of fluid when the study's run starts. "
                "Select the solids, and the study when the document has several.",
            ),
        }

    def IsActive(self):
        return (
            FluidPlayback.activeStudy(selected()) is not None
            and len(FluidPlayback.solidsOf(selected())) > 0
        )

    def Activated(self):
        study = FluidPlayback.activeStudy(selected())
        doc = study.Document
        doc.openTransaction(translate("Fluid", "Add fluid"))
        for volume in FluidPlayback.solidsOf(selected()):
            FluidPlayback.addFluid(study, volume)
            # the frames are drawn in its place; as a body of water it is
            # seen through
            if hasattr(volume.ViewObject, "Transparency"):
                volume.ViewObject.Transparency = 70
        doc.commitTransaction()
        doc.recompute()


def densityOf(part):
    """The density of the part's material, kg/m^3, or None when it has
    none: the card every shape has until one is chosen gives a density of
    1 that is no material's."""
    try:
        material = part.getLinkedObject(True).ShapeMaterial
        if material.Name in ("Default", ""):
            return None
        density = App.Units.Quantity(material.PhysicalProperties["Density"])
        value = density.getValueAs("kg/m^3").Value
        return value if value > 0.0 else None
    except Exception:
        return None


class CommandAddBody:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddBody.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddBody", "Part Moved by the Fluid"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddBody",
                "The solids selected are moved by the fluid: walls to it, held by "
                "nothing, each under the fluid's push and its own weight. A part's "
                "density is its material's, or is asked for. Select the solids, and "
                "the study when the document has several.",
            ),
        }

    def IsActive(self):
        return (
            FluidPlayback.activeStudy(selected()) is not None
            and len(FluidPlayback.solidsOf(selected())) > 0
        )

    def Activated(self):
        study = FluidPlayback.activeStudy(selected())
        doc = study.Document
        taken = [child.Part for child in study.Group if child.isDerivedFrom("Fluid::FreeBody")]
        asked = []
        for part in FluidPlayback.solidsOf(selected()):
            if part in taken:
                continue
            density = densityOf(part)
            if density is None:
                density, ok = QtWidgets.QInputDialog.getDouble(
                    Gui.getMainWindow(),
                    translate("Fluid", "Part Moved by the Fluid"),
                    translate(
                        "Fluid", "{} has no material that gives a density. Its density, kg/m^3:"
                    ).format(part.Label),
                    500.0,
                    1.0e-3,
                    1.0e6,
                    3,
                )
                if not ok:
                    continue
            asked.append((part, density))
        if not asked:
            return
        doc.openTransaction(translate("Fluid", "Add part moved by the fluid"))
        for part, density in asked:
            # held or moved, not both
            if part in study.Walls:
                study.Walls = [wall for wall in study.Walls if wall != part]
            FluidPlayback.addBody(study, part, density)
        doc.commitTransaction()
        doc.recompute()


def facesPicked():
    """The faces selected, each with the object it is of."""
    faces = []
    for picked in Gui.Selection.getSelectionEx():
        for name in picked.SubElementNames:
            if name.startswith("Face"):
                faces.append((picked.Object, name))
    return faces


def openingsPicked():
    """The openings selected, each with the object it is of: a face, or the
    edges picked of one object -- an opening's rim, closed by a lid the
    study makes (docs/FluidSimulation.md sec 14.19)."""
    openings = []
    for picked in Gui.Selection.getSelectionEx():
        names = picked.SubElementNames
        openings.extend((picked.Object, name) for name in names if name.startswith("Face"))
        rim = [name for name in names if name.startswith("Edge")]
        if rim:
            openings.append((picked.Object, rim))
    return openings


class CommandAddInlet:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddInlet.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddInlet", "Inlet"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddInlet",
                "The fluid comes in through the flat faces selected, square to each "
                "and out of its solid -- or through an opening whose rim's edges are "
                "selected, closed by a lid the study makes -- at a speed or a flow rate that is asked for -- "
                "or, of a fluid that fills its space, pushed in by a pressure. "
                "Reversed, StartTime and EndTime can be set afterwards.",
            ),
        }

    def IsActive(self):
        return FluidPlayback.activeStudy(selected()) is not None and len(openingsPicked()) > 0

    def Activated(self):
        study = FluidPlayback.activeStudy(selected())
        faces = openingsPicked()
        # what the fluid comes in by, each with how it is asked for and what
        # addInlet() takes it as
        kinds = [
            (
                translate("Fluid", "Speed"),
                translate("Fluid", "The fluid's speed through the face, m/s:"),
                1.0,
                "speed",
                1000.0,
            ),
            (
                translate("Fluid", "Flow rate"),
                translate("Fluid", "What comes in through the face, l/min:"),
                1.0,
                "flowRate",
                1.0e6 / 60.0,
            ),
        ]
        if study.Analysis != "Free surface":
            kinds.append(
                (
                    translate("Fluid", "Pressure"),
                    translate(
                        "Fluid", "The total pressure at the face over the surroundings', Pa:"
                    ),
                    100.0,
                    "pressure",
                    1.0,
                )
            )
        name, ok = QtWidgets.QInputDialog.getItem(
            Gui.getMainWindow(),
            translate("Fluid", "Inlet"),
            translate("Fluid", "The fluid comes in by its:"),
            [kind[0] for kind in kinds],
            0,
            False,
        )
        if not ok:
            return
        _name, ask, start, given, scale = next(kind for kind in kinds if kind[0] == name)
        value, ok = QtWidgets.QInputDialog.getDouble(
            Gui.getMainWindow(), translate("Fluid", "Inlet"), ask, start, 1.0e-6, 1.0e7, 4
        )
        if not ok:
            return
        doc = study.Document
        doc.openTransaction(translate("Fluid", "Add inlet"))
        for part, face in faces:
            FluidPlayback.addInlet(study, part, face, **{given: value * scale})
        doc.commitTransaction()
        doc.recompute()


class CommandAddOutlet:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddOutlet.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddOutlet", "Outlet"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddOutlet",
                "A fluid that fills its space leaves through the flat faces selected, "
                "each the face of a lid on the fluid's side -- or through an opening "
                "whose rim's edges are selected, closed by a lid the study makes -- held "
                "at the surroundings' pressure. Pressure can be set afterwards. A study of a free surface "
                "becomes one of a steady flow.",
            ),
        }

    def IsActive(self):
        return FluidPlayback.activeStudy(selected()) is not None and len(openingsPicked()) > 0

    def Activated(self):
        study = FluidPlayback.activeStudy(selected())
        doc = study.Document
        doc.openTransaction(translate("Fluid", "Add outlet"))
        if study.Analysis == "Free surface":
            study.Analysis = "Steady flow"
            App.Console.PrintMessage(
                translate("Fluid", "{} is now a study of a steady flow.").format(study.Label) + "\n"
            )
        for part, face in openingsPicked():
            FluidPlayback.addOutlet(study, part, face)
        doc.commitTransaction()
        doc.recompute()


class CommandAddFreeStream:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddFreeStream.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddFreeStream", "Free Stream"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddFreeStream",
                "The fluid streams past the study's walls from far off, along an axis at "
                "a speed that is asked for: the study makes a box around them, the stream "
                "in at its face upstream and out at its face downstream. How far the box "
                "reaches and how large its far cells are can be set afterwards. A study "
                "of a free surface becomes one of a steady flow.",
            ),
        }

    def IsActive(self):
        study = FluidPlayback.activeStudy(selected())
        return study is not None and not any(
            child.isDerivedFrom("Fluid::FreeStream") for child in study.Group
        )

    def Activated(self):
        study = FluidPlayback.activeStudy(selected())
        ways = [
            ("+X", App.Vector(1, 0, 0)),
            ("-X", App.Vector(-1, 0, 0)),
            ("+Y", App.Vector(0, 1, 0)),
            ("-Y", App.Vector(0, -1, 0)),
            ("+Z", App.Vector(0, 0, 1)),
            ("-Z", App.Vector(0, 0, -1)),
        ]
        name, ok = QtWidgets.QInputDialog.getItem(
            Gui.getMainWindow(),
            translate("Fluid", "Free Stream"),
            translate("Fluid", "The fluid streams along:"),
            [way[0] for way in ways],
            0,
            False,
        )
        if not ok:
            return
        speed, ok = QtWidgets.QInputDialog.getDouble(
            Gui.getMainWindow(),
            translate("Fluid", "Free Stream"),
            translate("Fluid", "How fast it streams, far from the walls, m/s:"),
            1.0,
            1.0e-6,
            1.0e4,
            4,
        )
        if not ok:
            return
        doc = study.Document
        doc.openTransaction(translate("Fluid", "Add free stream"))
        FluidPlayback.addFreeStream(study, speed * 1000.0, dict(ways)[name])
        doc.commitTransaction()
        doc.recompute()


class CommandAddMovingWall:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddMovingWall.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddMovingWall", "Moving Wall"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddMovingWall",
                "The flat faces selected move along themselves at a speed that is "
                "asked for, as a belt or a cavity's lid does, and the fluid at them "
                "goes with them. The way is along each face's longest straight edge; "
                "Direction can be set afterwards. A space with no inlet is stirred by "
                "these alone. A study of a free surface becomes one of a steady flow. "
                "Round faces selected turn in themselves instead, as a shaft's does, "
                "about their own axis at the revolutions a minute that are asked for; "
                "a flat face is made to turn by its Turns property.",
            ),
        }

    def IsActive(self):
        return FluidPlayback.activeStudy(selected()) is not None and len(facesPicked()) > 0

    def Activated(self):
        study = FluidPlayback.activeStudy(selected())
        faces = facesPicked()
        # a round face cannot move along itself: it turns in itself
        flat = [
            (part, face)
            for part, face in faces
            if part.getSubObject(face).Surface.TypeId == "Part::GeomPlane"
        ]
        round_ = [
            (part, face)
            for part, face in faces
            if (part, face) not in flat
            and FluidPlayback.axisOfFace(part.getSubObject(face))[0] is not None
        ]
        if not flat and not round_:
            return
        speed = revolutions = 0.0
        if flat:
            speed, ok = QtWidgets.QInputDialog.getDouble(
                Gui.getMainWindow(),
                translate("Fluid", "Moving Wall"),
                translate("Fluid", "How fast the face moves, m/s:"),
                1.0,
                1.0e-6,
                1.0e4,
                4,
            )
            if not ok:
                return
        if round_:
            revolutions, ok = QtWidgets.QInputDialog.getDouble(
                Gui.getMainWindow(),
                translate("Fluid", "Moving Wall"),
                translate(
                    "Fluid",
                    "Revolutions a minute of the round face, right-handed about its axis:",
                ),
                60.0,
                -1.0e6,
                1.0e6,
                3,
            )
            if not ok:
                return
        doc = study.Document
        doc.openTransaction(translate("Fluid", "Add moving wall"))
        if study.Analysis == "Free surface":
            study.Analysis = "Steady flow"
            App.Console.PrintMessage(
                translate("Fluid", "{} is now a study of a steady flow.").format(study.Label) + "\n"
            )
        for part, face in flat:
            FluidPlayback.addMovingWall(study, part, face, speed * 1000.0)
        for part, face in round_:
            FluidPlayback.addTurningWall(study, part, face, revolutions)
        doc.commitTransaction()
        doc.recompute()


class CommandAddTurningRegion:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddTurningRegion.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddTurningRegion", "Turning Region"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddTurningRegion",
                "The parts selected, each drawn as a cylinder, are regions of the "
                "fluid's space that turn about the cylinder's axis at the revolutions "
                "a minute that are asked for. The walls inside a region -- a "
                "stirrer's or a fan's blades -- turn with it; the walls outside "
                "stand still. Nothing moves in the picture: the flow is the one "
                "seen at one moment of the turn. The cylinder is no wall: leave it "
                "out of the study's walls, and end it between the blades and the "
                "walls that stand still. A study of a free surface becomes one of a "
                "steady flow.",
            ),
        }

    def picked(self):
        study = FluidPlayback.activeStudy(selected())
        if study is None:
            return None, []
        return study, [
            obj
            for obj in FluidPlayback.solidsOf(selected())
            if obj not in study.Walls and FluidPlayback.studyOf(obj) is None
        ]

    def IsActive(self):
        return len(self.picked()[1]) > 0

    def Activated(self):
        study, parts = self.picked()
        if not parts:
            return
        revolutions, ok = QtWidgets.QInputDialog.getDouble(
            Gui.getMainWindow(),
            translate("Fluid", "Turning Region"),
            translate("Fluid", "Revolutions a minute, right-handed about the cylinder's axis:"),
            60.0,
            -1.0e6,
            1.0e6,
            3,
        )
        if not ok or revolutions == 0.0:
            return
        doc = study.Document
        doc.openTransaction(translate("Fluid", "Add turning region"))
        if study.Analysis == "Free surface":
            study.Analysis = "Steady flow"
            App.Console.PrintMessage(
                translate("Fluid", "{} is now a study of a steady flow.").format(study.Label) + "\n"
            )
        for part in parts:
            FluidPlayback.addTurningRegion(study, part, revolutions)
            # seen through, the blades in it showing
            if hasattr(part, "ViewObject") and hasattr(part.ViewObject, "Transparency"):
                part.ViewObject.Transparency = 80
        doc.commitTransaction()
        doc.recompute()


class CommandAddSlide:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddSlide.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddSlide", "Slide Along"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddSlide",
                "A fluid that fills its space slides along the faces selected, held "
                "by nothing, and does not pass them: a plane the flow is the same on "
                "both sides of, or a wall too far off to slow it. They are the "
                "study's Slides; a face already among them is taken out again.",
            ),
        }

    def IsActive(self):
        return FluidPlayback.activeStudy(selected()) is not None and len(facesPicked()) > 0

    def Activated(self):
        study = FluidPlayback.activeStudy(selected())
        doc = study.Document
        doc.openTransaction(translate("Fluid", "Slide along faces"))
        FluidPlayback.toggleSlides(study, facesPicked())
        doc.commitTransaction()
        doc.recompute()


class CommandAddForceMonitor:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddForceMonitor.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddForceMonitor", "Force Monitor"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddForceMonitor",
                "Reports at each frame the fluid's force on the walls selected, along "
                "a direction: the way the study's first inlet sends its fluid, or "
                "against gravity. Its Direction can be set afterwards.",
            ),
        }

    def walls(self):
        study = FluidPlayback.activeStudy(selected())
        if study is None:
            return None, []
        return study, [part for part in selected() if part in study.Walls]

    def IsActive(self):
        return len(self.walls()[1]) > 0

    def Activated(self):
        study, walls = self.walls()
        doc = study.Document
        doc.openTransaction(translate("Fluid", "Add force monitor"))
        along = FluidPlayback.forceDirection(study)
        for part in walls:
            FluidPlayback.addForceMonitor(study, part, along)
        doc.commitTransaction()
        doc.recompute()


class CommandAddTorqueMonitor(CommandAddForceMonitor):
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddTorqueMonitor.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddTorqueMonitor", "Torque Monitor"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddTorqueMonitor",
                "Reports at each step the fluid's torque on the walls selected, about "
                "a line, right-handed: the axis of the study's first turning region, "
                "or of its first turning wall, or Z through the origin. Its Direction "
                "and Point can be set afterwards. For a fluid that fills its space.",
            ),
        }

    def Activated(self):
        study, walls = self.walls()
        doc = study.Document
        doc.openTransaction(translate("Fluid", "Add torque monitor"))
        axis, point = FluidPlayback.torqueAxis(study)
        for part in walls:
            FluidPlayback.addTorqueMonitor(study, part, axis, point)
        doc.commitTransaction()
        doc.recompute()


class CommandLoadToAssembly:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_LoadToAssembly.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_LoadToAssembly", "Load to Assembly"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_LoadToAssembly",
                "Makes of the force and torque monitors selected, or of all of the "
                "study's, applied loads on their parts in the assembly the parts are "
                "in, with what the monitors said at the end of the last run; done "
                "again, it changes those loads. Nothing runs together: after another "
                "run of the fluid the loads are the old run's until this is done again.",
            ),
        }

    def monitors(self):
        chosen = selected()
        study = FluidPlayback.activeStudy(chosen)
        if study is None:
            return []
        found = [
            child
            for child in study.Group
            if child.isDerivedFrom("Fluid::Monitor")
            and child.Kind in ("Force", "Torque")
            and child.Part is not None
            and FluidPlayback.componentOf(child.Part)[0] is not None
        ]
        picked = [child for child in found if child in chosen]
        return picked or found

    def IsActive(self):
        return len(self.monitors()) > 0

    def Activated(self):
        refused = []
        for monitor in self.monitors():
            try:
                FluidPlayback.loadFromMonitor(monitor)
            except ValueError as error:
                refused.append(str(error))
        App.ActiveDocument.recompute()
        if refused:
            QtWidgets.QMessageBox.warning(
                Gui.getMainWindow(), translate("Fluid", "Load to Assembly"), "\n".join(refused)
            )


class CommandAddMonitor:
    kind = "Height"

    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddMonitor.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddMonitor", "Height Monitor"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddMonitor",
                "Reports at each frame how high the fluid stands above a point, against "
                "gravity. The point is where a face, an edge or a vertex was picked; its "
                "Point can be set afterwards.",
            ),
        }

    def IsActive(self):
        return FluidPlayback.activeStudy(selected()) is not None

    def Activated(self):
        study = FluidPlayback.activeStudy(selected())
        point = App.Vector()
        for picked in Gui.Selection.getSelectionEx():
            if picked.PickedPoints:
                point = picked.PickedPoints[0]
                break
        doc = study.Document
        doc.openTransaction(translate("Fluid", "Add monitor"))
        FluidPlayback.addMonitor(study, self.kind, point)
        if self.kind == "Temperature" and not study.Heat:
            study.Heat = True
        doc.commitTransaction()
        doc.recompute()


class CommandAddPressureMonitor(CommandAddMonitor):
    kind = "Pressure"

    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddPressureMonitor.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddPressureMonitor", "Pressure Monitor"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddPressureMonitor",
                "Reports at each frame the fluid's pressure at a point. The point is "
                "where a face, an edge or a vertex was picked; its Point can be set "
                "afterwards.",
            ),
        }


class CommandAddTemperatureMonitor(CommandAddMonitor):
    kind = "Temperature"

    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddTemperatureMonitor.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddTemperatureMonitor", "Temperature Monitor"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddTemperatureMonitor",
                "Reports at each frame the fluid's temperature at a point, of a fluid "
                "that fills its space; the study then follows the fluid's heat. The "
                "point is where a face, an edge or a vertex was picked; its Point can "
                "be set afterwards.",
            ),
        }


class CommandAddHeatedWall:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddHeatedWall.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddHeatedWall", "Heated Wall"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddHeatedWall",
                "The faces selected, of the study's walls, are held at a temperature "
                "or give the fluid so much heat an area, as is asked; the study then "
                "follows the fluid's heat. The study's other walls let no heat "
                "through. A study of a free surface becomes one of a steady flow.",
            ),
        }

    def IsActive(self):
        return FluidPlayback.activeStudy(selected()) is not None and len(facesPicked()) > 0

    def Activated(self):
        study = FluidPlayback.activeStudy(selected())
        faces = facesPicked()
        held = translate("Fluid", "Held at a temperature")
        giving = translate("Fluid", "Giving heat")
        how, ok = QtWidgets.QInputDialog.getItem(
            Gui.getMainWindow(),
            translate("Fluid", "Heated Wall"),
            translate("Fluid", "The faces are:"),
            [held, giving],
            0,
            False,
        )
        if not ok:
            return
        if how == giving:
            value, ok = QtWidgets.QInputDialog.getDouble(
                Gui.getMainWindow(),
                translate("Fluid", "Heated Wall"),
                translate("Fluid", "The heat the faces give the fluid, W/m^2:"),
                1000.0,
                -1.0e9,
                1.0e9,
                3,
            )
        else:
            value, ok = QtWidgets.QInputDialog.getDouble(
                Gui.getMainWindow(),
                translate("Fluid", "Heated Wall"),
                translate("Fluid", "The temperature the faces are held at, K:"),
                study.Temperature.Value + 20.0,
                1.0,
                1.0e5,
                2,
            )
        if not ok:
            return
        doc = study.Document
        doc.openTransaction(translate("Fluid", "Add heated wall"))
        if study.Analysis == "Free surface":
            study.Analysis = "Steady flow"
            App.Console.PrintMessage(
                translate("Fluid", "{} is now a study of a steady flow.").format(study.Label) + "\n"
            )
        # the faces picked of one part are one heated wall
        parts = []
        for part, _face in faces:
            if part not in parts:
                parts.append(part)
        for part in parts:
            names = [face for owner, face in faces if owner == part]
            if how == giving:
                FluidPlayback.addHeatedWall(study, part, names, heatFlux=value)
            else:
                FluidPlayback.addHeatedWall(study, part, names, temperature=value)
        doc.commitTransaction()
        doc.recompute()


class CommandAddSolidPart:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_AddSolidPart.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_AddSolidPart", "Solid Part"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_AddSolidPart",
                "The walls selected are solid parts the heat goes through, of the "
                "conductivity that is asked for: the fluid's temperature at the faces "
                "it touches is found with the part's. A heated wall of such a part is "
                "of its other faces. The study then follows the fluid's heat. Run as "
                "a steady flow in layers so far.",
            ),
        }

    def picked(self):
        study = FluidPlayback.activeStudy(selected())
        if study is None:
            return None, []
        taken = [obj.Part for obj in study.Group if obj.isDerivedFrom("Fluid::SolidPart")]
        return study, [obj for obj in selected() if obj in study.Walls and obj not in taken]

    def IsActive(self):
        return len(self.picked()[1]) > 0

    def Activated(self):
        study, parts = self.picked()
        if not parts:
            return
        value, ok = QtWidgets.QInputDialog.getDouble(
            Gui.getMainWindow(),
            translate("Fluid", "Solid Part"),
            translate("Fluid", "The conductivity of the part, W/(m K):"),
            50.0,
            1.0e-6,
            1.0e6,
            3,
        )
        if not ok:
            return
        doc = study.Document
        doc.openTransaction(translate("Fluid", "Add solid part"))
        for part in parts:
            FluidPlayback.addSolidPart(study, part, value)
        doc.commitTransaction()
        doc.recompute()


class CommandMechanism:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_Mechanism.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_Mechanism", "Run with a Mechanism"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_Mechanism",
                "Runs the study together with an Assembly's dynamic simulation: the "
                "parts the fluid moves are then the assembly's, moved with its joints "
                "under the fluid's push. Select the simulation, or its assembly, when "
                "the document has several. The simulation ends with the study.",
            ),
        }

    def IsActive(self):
        study = FluidPlayback.activeStudy(selected())
        return study is not None and len(FluidPlayback.mechanismsOf(study.Document)) > 0

    def chosen(self, study):
        """The simulation selected, or the one of the assembly selected, or
        the document's only one; else the user picks one."""
        mechanisms = FluidPlayback.mechanismsOf(study.Document)
        for obj in selected():
            if obj in mechanisms:
                return obj
        for obj in selected():
            if obj.isDerivedFrom("Assembly::AssemblyObject"):
                own = [sim for sim in mechanisms if obj in sim.InListRecursive]
                dynamic = [sim for sim in own if sim.AnalysisType == "Dynamic"]
                if len(dynamic or own) == 1:
                    return (dynamic or own)[0]
                if own:
                    mechanisms = own
                break
        if len(mechanisms) == 1:
            return mechanisms[0]
        labels = [sim.Label for sim in mechanisms]
        label, ok = QtWidgets.QInputDialog.getItem(
            Gui.getMainWindow(),
            translate("Fluid", "Run with a Mechanism"),
            translate("Fluid", "The Assembly simulation to run with:"),
            labels,
            0,
            False,
        )
        return mechanisms[labels.index(label)] if ok else None

    def Activated(self):
        study = FluidPlayback.activeStudy(selected())
        simulation = self.chosen(study)
        if simulation is None:
            return
        doc = study.Document
        doc.openTransaction(translate("Fluid", "Run with a mechanism"))
        if simulation.AnalysisType != "Dynamic":
            asked = QtWidgets.QMessageBox.question(
                Gui.getMainWindow(),
                translate("Fluid", "Run with a Mechanism"),
                translate(
                    "Fluid",
                    "{} is a {} simulation: its parts move by the joints' motions "
                    "alone, and the fluid's push would move nothing. Make it dynamic?",
                ).format(simulation.Label, simulation.AnalysisType),
            )
            if asked != QtWidgets.QMessageBox.Yes:
                doc.abortTransaction()
                return
            simulation.AnalysisType = "Dynamic"
        FluidPlayback.linkMechanism(study, simulation)
        doc.commitTransaction()
        doc.recompute()


class CommandRunStudy:
    def GetResources(self):
        return {
            "Pixmap": FluidPlayback.iconPath("Fluid_RunStudy.svg"),
            "MenuText": QT_TRANSLATE_NOOP("Fluid_RunStudy", "Run and Play Back"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "Fluid_RunStudy",
                "Opens the study's panel: choose the solver, run the study, and play "
                "its kept frames back in the 3D view.",
            ),
        }

    def IsActive(self):
        return FluidPlayback.activeStudy(selected()) is not None and not Gui.Control.activeDialog()

    def Activated(self):
        Gui.Control.showDialog(TaskFluidStudy(FluidPlayback.activeStudy(selected())))


def rampStyle():
    """The colours a field is drawn in, from the least at the left to the
    most at the right, as a widget's background."""
    ramp = FluidPlayback.RAMP
    stops = ", ".join(
        "stop:{:.3f} rgb({:.0f}, {:.0f}, {:.0f})".format(
            k / (len(ramp) - 1), 255 * r, 255 * g, 255 * b
        )
        for k, (r, g, b) in enumerate(ramp)
    )
    return (
        "QFrame#FluidLegend {{ border: 1px solid #555; background: "
        "qlineargradient(x1:0, y1:0, x2:1, y2:0, {}); }}".format(stops)
    )


def backendLabel(backend):
    """A backend as the panel lists it."""
    label = backend["Label"]
    if not backend["Available"]:
        label += translate("Fluid", " -- not found")
    return label


class ResidualChart(QtWidgets.QWidget):
    """A steady flow's residuals as its solver takes its steps
    (docs/FluidSimulation.md sec 14.17): each field's on a scale of tenfolds,
    the mark it is held to dashed in its colour. The run has settled when
    every line is under its mark."""

    # the categorical slots in their fixed order, for a light panel and a
    # dark one: U, p, k, omega
    LIGHT = ("#257de0", "#f47230", "#00b894", "#f2a600")
    DARK = ("#338ced", "#e76624", "#00a888", "#d28e05")

    def __init__(self, parent=None):
        import numpy

        super().__init__(parent)
        self.setMinimumHeight(150)
        self.setToolTip(
            translate(
                "Fluid",
                "How far from settled the solver is at each step: a field's residual "
                "falls as the flow settles, and the run stops when every one is under "
                "its dashed mark.",
            )
        )
        self.fields = []
        self.marks = []
        self.rows = numpy.zeros((0, 1))
        self.most = 0.0

    def clear(self, most=0.0):
        import numpy

        self.fields = []
        self.marks = []
        self.rows = numpy.zeros((0, 1))
        self.most = float(most)
        self.update()

    def count(self):
        return len(self.rows) if self.fields else 0

    def extend(self, found):
        """getResiduals()'s rows from count() on, added."""
        import numpy

        fields, marks, rows = FluidPlayback.residualsOf(found)
        if not fields:
            return
        if not self.fields:
            self.fields, self.marks = fields, marks
            self.rows = numpy.zeros((0, len(fields) + 1))
        if len(rows):
            self.rows = numpy.concatenate([self.rows, rows])
            self.update()

    def colours(self):
        dark = self.palette().color(QtGui.QPalette.Window).lightness() < 128
        return self.DARK if dark else self.LIGHT

    def paintEvent(self, _event):
        import math

        import numpy

        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        ink = self.palette().color(QtGui.QPalette.WindowText)
        muted = QtGui.QColor(ink)
        muted.setAlpha(150)
        grid = QtGui.QColor(ink)
        grid.setAlpha(40)
        metrics = painter.fontMetrics()
        left = metrics.horizontalAdvance("1e-10") + 8
        bottom = metrics.height() + 4
        area = QtCore.QRectF(left, 6, self.width() - left - 8, self.height() - 6 - bottom)
        if not self.count() or area.width() < 20 or area.height() < 20:
            painter.setPen(muted)
            painter.drawText(area, QtCore.Qt.AlignCenter, translate("Fluid", "No residuals yet"))
            return
        values = self.rows[:, 1:]
        shown = values[~numpy.isnan(values) & (values > 0.0)]
        marks = [m for m in self.marks if m]
        least = min(list(shown) + marks) if len(shown) or marks else 1e-6
        high = 0
        # room under the lowest, so that a mark is never the chart's edge
        low = max(min(int(math.floor(math.log10(least) - 0.3)), high - 1), -15)
        steps = self.rows[:, 0]
        most = max(self.most, float(steps[-1]), 1.0)

        def x(step):
            return area.left() + area.width() * step / most

        def y(value):
            return area.top() + area.height() * (high - math.log10(value)) / (high - low)

        every = 1 if high - low <= 8 else 2
        painter.setFont(self.font())
        for decade in range(low, high + 1):
            at = area.top() + area.height() * (high - decade) / (high - low)
            if decade % every == 0:
                painter.setPen(QtGui.QPen(grid, 1))
                painter.drawLine(QtCore.QPointF(area.left(), at), QtCore.QPointF(area.right(), at))
                painter.setPen(muted)
                painter.drawText(
                    QtCore.QRectF(0, at - metrics.height() / 2, left - 4, metrics.height()),
                    QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter,
                    "1" if decade == 0 else "1e%d" % decade,
                )
        painter.setPen(muted)
        under = QtCore.QRectF(area.left(), area.bottom() + 2, area.width(), metrics.height())
        painter.drawText(under, QtCore.Qt.AlignLeft, "0")
        painter.drawText(under, QtCore.Qt.AlignHCenter, translate("Fluid", "step"))
        painter.drawText(under, QtCore.Qt.AlignRight, "%.0f" % most)
        colours = self.colours()
        # no more points than the chart is wide, twice over
        stride = max(1, int(len(steps) / max(area.width() * 2.0, 1.0)))
        for k, name in enumerate(self.fields):
            colour = QtGui.QColor(colours[k % len(colours)])
            mark = self.marks[k] if k < len(self.marks) else None
            if mark:
                pen = QtGui.QPen(colour, 1, QtCore.Qt.DashLine)
                painter.setPen(pen)
                at = y(max(mark, 10.0**low))
                painter.drawLine(QtCore.QPointF(area.left(), at), QtCore.QPointF(area.right(), at))
            path = QtGui.QPainterPath()
            begun = False
            for row in self.rows[::stride]:
                value = row[k + 1]
                if not (value > 0.0):
                    begun = False
                    continue
                point = QtCore.QPointF(x(row[0]), y(min(max(value, 10.0**low), 1.0)))
                if begun:
                    path.lineTo(point)
                else:
                    path.moveTo(point)
                    begun = True
            painter.setPen(QtGui.QPen(colour, 2))
            painter.drawPath(path)
        # the legend, top right: a swatch and the field's name
        swatch = metrics.height() * 0.8
        at = area.right() - 4
        for k in reversed(range(len(self.fields))):
            name = self.fields[k]
            width = metrics.horizontalAdvance(name)
            painter.setPen(ink)
            painter.drawText(
                QtCore.QRectF(at - width, area.top() + 2, width, metrics.height()),
                QtCore.Qt.AlignLeft,
                name,
            )
            at -= width + 4
            painter.fillRect(
                QtCore.QRectF(
                    at - swatch, area.top() + 2 + (metrics.height() - swatch) / 2, swatch, swatch
                ),
                QtGui.QColor(colours[k % len(colours)]),
            )
            at -= swatch + 10


class TaskFluidStudy:
    """The study's panel: the solver and the run's settings, the run with
    its progress, and the kept frames played back."""

    def __init__(self, study):
        self.study = study
        self.frames = None
        self.view = FluidPlayback.FrameView()
        self.moved = None
        self.hidden = []
        self.gaveWay = False
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(translate("Fluid", "Fluid Study"))
        layout = QtWidgets.QVBoxLayout(self.form)

        settings = QtWidgets.QFormLayout()
        self.settings = settings
        self.analysis = QtWidgets.QComboBox()
        self.analysis.setToolTip(
            translate(
                "Fluid",
                "A free surface: a liquid under the air, from how it stands at the "
                "start, through time. A steady flow: one fluid filling the closed "
                "space inside the walls, in at its inlets and out at its outlets, as "
                "it settles to. A flow in time: that fluid in that space from rest, "
                "through time -- what does not settle, as the eddies shed behind a "
                "body.",
            )
        )
        self.analysis.addItem(translate("Fluid", "Free surface"), "Free surface")
        self.analysis.addItem(translate("Fluid", "Steady flow"), "Steady flow")
        self.analysis.addItem(translate("Fluid", "Flow in time"), "Flow in time")
        self.analysis.setCurrentIndex(max(self.analysis.findData(study.Analysis), 0))
        self.analysis.currentIndexChanged.connect(self.showKind)
        settings.addRow(translate("Fluid", "Study of"), self.analysis)
        self.backend = QtWidgets.QComboBox()
        self.fillBackends(study.Backend)
        settings.addRow(translate("Fluid", "Solver"), self.backend)
        self.missing = QtWidgets.QLabel("")
        self.missing.setWordWrap(True)
        # a folder's path has nowhere to break: the label keeps to the
        # panel's width and the path is cut, the whole of it selectable
        self.missing.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self.missing.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.download = QtWidgets.QPushButton(translate("Fluid", "Download OpenFOAM..."))
        self.download.clicked.connect(self.onDownload)
        settings.addRow(self.missing)
        settings.addRow(self.download)
        self.backend.currentIndexChanged.connect(self.showMissing)
        self.resolution = QtWidgets.QDoubleSpinBox()
        self.resolution.setRange(0.0, 1.0e6)
        self.resolution.setDecimals(3)
        self.resolution.setSuffix(" mm")
        self.resolution.setSpecialValueText(translate("Fluid", "Automatic"))
        self.resolution.setToolTip(
            translate(
                "Fluid",
                "The size of what is to be resolved: the spacing of particles, or the "
                "base size of cells. Automatic: a twentieth of the fluid's smallest side.",
            )
        )
        self.resolution.setValue(study.Resolution.Value)
        settings.addRow(translate("Fluid", "Resolution"), self.resolution)
        self.timeEnd = QtWidgets.QDoubleSpinBox()
        self.timeEnd.setRange(1.0e-6, 1.0e6)
        self.timeEnd.setDecimals(4)
        self.timeEnd.setSuffix(" s")
        self.timeEnd.setValue(study.TimeEnd.Value)
        settings.addRow(translate("Fluid", "End time"), self.timeEnd)
        self.timeMost = QtWidgets.QDoubleSpinBox()
        self.timeMost.setRange(0.0, 1.0e6)
        self.timeMost.setDecimals(4)
        self.timeMost.setSuffix(" s")
        self.timeMost.setSpecialValueText(translate("Fluid", "Ends at the end time"))
        self.timeMost.setToolTip(
            translate(
                "Fluid",
                "Past the end time the run goes on while a monitor still changes -- "
                "the flow not yet come to its cycle, or to rest -- to this time at "
                "most. It needs a monitor to judge by.",
            )
        )
        self.timeMost.setValue(study.TimeMost.Value)
        settings.addRow(translate("Fluid", "Going on to"), self.timeMost)
        self.interval = QtWidgets.QDoubleSpinBox()
        self.interval.setRange(1.0e-6, 1.0e6)
        self.interval.setDecimals(4)
        self.interval.setSuffix(" s")
        self.interval.setValue(study.OutputInterval.Value)
        settings.addRow(translate("Fluid", "Frame every"), self.interval)
        self.heat = QtWidgets.QCheckBox(translate("Fluid", "Follow the fluid's heat"))
        self.heat.setToolTip(
            translate(
                "Fluid",
                "The fluid's temperature is carried by the flow and conducted, from "
                "what comes in at the inlets and from the heated walls. The flow is "
                "not changed by it: warm fluid does not rise. The fluid's "
                "conductivity and specific heat are the study's properties.",
            )
        )
        self.heat.setChecked(study.Heat)
        settings.addRow(self.heat)
        self.startsAt = QtWidgets.QDoubleSpinBox()
        self.startsAt.setRange(1.0, 1.0e5)
        self.startsAt.setDecimals(2)
        self.startsAt.setSuffix(" K")
        self.startsAt.setToolTip(translate("Fluid", "The temperature the fluid has at the start."))
        self.startsAt.setValue(study.Temperature.Value)
        settings.addRow(translate("Fluid", "Starts at"), self.startsAt)
        self.buoyancy = QtWidgets.QCheckBox(translate("Fluid", "Warm fluid rises"))
        self.buoyancy.setObjectName("FluidBuoyancy")
        self.buoyancy.setToolTip(
            translate(
                "Fluid",
                "The fluid's warmth changes its weight: warmer than it starts it is "
                "lighter and rises against gravity, cooler it sinks, and the flow "
                "is moved by that. Its density is taken the same in all else, which "
                "holds while the temperatures are a small share of what would "
                "swell it by its own volume. How much a kelvin swells it is the "
                "study's Expansion; with neither an inlet nor a moving wall its "
                "density and viscosity are the study's too.",
            )
        )
        self.buoyancy.setChecked(study.Buoyancy)
        settings.addRow(self.buoyancy)
        self.heat.toggled.connect(self.showKind)
        self.iterations = QtWidgets.QSpinBox()
        self.iterations.setRange(1, 1000000)
        self.iterations.setSingleStep(500)
        self.iterations.setToolTip(
            translate(
                "Fluid",
                "How many steps a steady flow is given to settle in, at most. It "
                "stops sooner when it has settled.",
            )
        )
        self.iterations.setValue(study.Iterations)
        settings.addRow(translate("Fluid", "Steps at most"), self.iterations)
        self.turbulence = QtWidgets.QComboBox()
        self.turbulence.setToolTip(
            translate(
                "Fluid",
                "How the flow's eddies are had, steady or through time. In layers: "
                "none are modelled, as "
                "in a slow or a thick flow (a Reynolds number under some 2300). "
                "Turbulent: by their mean effect, the k-omega SST model with the "
                "walls by wall functions. The panel says when the run's Reynolds "
                "number does not go with the choice.",
            )
        )
        self.turbulence.addItem(translate("Fluid", "In layers (laminar)"), "Laminar")
        self.turbulence.addItem(translate("Fluid", "Turbulent (k-omega SST)"), "k-omega SST")
        self.turbulence.setCurrentIndex(max(self.turbulence.findData(study.Turbulence), 0))
        settings.addRow(translate("Fluid", "Flow"), self.turbulence)
        self.wallLayers = QtWidgets.QCheckBox(translate("Fluid", "Layers of cells at the walls"))
        self.wallLayers.setToolTip(
            translate(
                "Fluid",
                "Of a turbulent flow: thin cells at the walls, the first a third of a "
                "wall unit thick, sized by the inlet's flow, so the flow at the wall is "
                "resolved rather than taken by wall functions. For walls whose cells "
                "the panel says are too fine for those. The run takes some ten times "
                "longer.",
            )
        )
        self.wallLayers.setChecked(bool(study.WallLayers))
        settings.addRow("", self.wallLayers)
        self.turbulence.currentIndexChanged.connect(self.showKind)
        self.mechanism = QtWidgets.QComboBox()
        self.mechanism.setToolTip(
            translate(
                "Fluid",
                "An Assembly's dynamic simulation the study runs together with: the "
                "parts the fluid moves are then that mechanism's, moved with its joints. "
                "It ends with the study and keeps its frames on the same times.",
            )
        )
        self.mechanism.addItem(translate("Fluid", "None"), None)
        for simulation in FluidPlayback.mechanismsOf(study.Document):
            self.mechanism.addItem(simulation.Label, simulation.Name)
        self.mechanism.setCurrentIndex(
            max(self.mechanism.findData(study.Mechanism.Name if study.Mechanism else None), 0)
        )
        settings.addRow(translate("Fluid", "Mechanism"), self.mechanism)
        layout.addLayout(settings)

        row = QtWidgets.QHBoxLayout()
        self.runButton = QtWidgets.QPushButton(translate("Fluid", "Run"))
        self.runButton.clicked.connect(self.onRun)
        row.addWidget(self.runButton)
        self.progress = QtWidgets.QLabel("")
        row.addWidget(self.progress, 1)
        layout.addLayout(row)
        # a steady flow's residuals, as it settles and as it was kept
        self.residualChart = ResidualChart()
        self.residualChart.setVisible(False)
        layout.addWidget(self.residualChart)

        self.summary = QtWidgets.QLabel("")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        # what the run's own account has against its results
        self.doubt = QtWidgets.QLabel("")
        self.doubt.setObjectName("FluidDoubt")
        self.doubt.setWordWrap(True)
        self.doubt.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.doubt.setStyleSheet("color: #c05000;")
        # wrapped to the panel as it is, never widening it
        self.doubt.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self.doubt.setVisible(False)
        layout.addWidget(self.doubt)
        row = QtWidgets.QHBoxLayout()
        self.playButton = QtWidgets.QPushButton(translate("Fluid", "Play"))
        self.playButton.clicked.connect(self.onPlay)
        row.addWidget(self.playButton)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider.valueChanged.connect(self.onFrame)
        row.addWidget(self.slider, 1)
        self.time = QtWidgets.QLabel("")
        self.time.setMinimumWidth(70)
        row.addWidget(self.time)
        layout.addLayout(row)
        # the frames as a video, a GIF or numbered pictures: the 3D view as
        # the panel has set it up -- the faces, a cut, the tracers
        self.saveVideo = QtWidgets.QToolButton()
        self.saveVideo.setText(translate("Fluid", "Save Video..."))
        self.saveVideo.setToolTip(
            translate(
                "Fluid",
                "Saves the frames as a video, a GIF or numbered pictures: the 3D view "
                "as it shows them now -- the faces' colours, the cut, the tracers -- a "
                "picture a frame, at the rate Play shows them. Of a steady flow with "
                "its tracers shown, the tracers going on over the frame shown. Its "
                "menu: the time (or the step) and the colours' scale drawn in, the "
                "view's background, the view's size or twice it, and the frames a "
                "second where Play's are too many.",
            )
        )
        self.saveVideo.clicked.connect(self.onSaveVideo)
        videoParams = App.ParamGet(VIDEO_PARAMS)
        videoMenu = QtWidgets.QMenu(self.saveVideo)
        self.videoTime = videoMenu.addAction(translate("Fluid", "With the time"))
        self.videoTime.setCheckable(True)
        self.videoTime.setChecked(videoParams.GetBool("VideoTime", True))
        self.videoTime.toggled.connect(lambda on: videoParams.SetBool("VideoTime", on))
        self.videoScale = videoMenu.addAction(translate("Fluid", "With the colours' scale"))
        self.videoScale.setCheckable(True)
        self.videoScale.setChecked(videoParams.GetBool("VideoScale", True))
        self.videoScale.toggled.connect(lambda on: videoParams.SetBool("VideoScale", on))
        backMenu = videoMenu.addMenu(translate("Fluid", "Background"))
        self.videoBackgrounds = QtGui.QActionGroup(backMenu)
        chosen = videoParams.GetString("VideoBackground", "Current")
        for key, text in (
            ("Current", translate("Fluid", "As in the view")),
            ("White", translate("Fluid", "White")),
            ("Black", translate("Fluid", "Black")),
        ):
            action = backMenu.addAction(text)
            action.setCheckable(True)
            action.setData(key)
            action.setChecked(key == chosen)
            self.videoBackgrounds.addAction(action)
        if self.videoBackgrounds.checkedAction() is None:
            self.videoBackgrounds.actions()[0].setChecked(True)
        self.videoBackgrounds.triggered.connect(
            lambda action: videoParams.SetString("VideoBackground", action.data())
        )
        # the view's own pixels, or twice as many each way: the same picture
        # (the view's own export draws points and lines as large for it)
        sizeMenu = videoMenu.addMenu(translate("Fluid", "Size"))
        self.videoSizes = QtGui.QActionGroup(sizeMenu)
        scale = videoParams.GetInt("VideoScaleUp", 1)
        for times, text in (
            (1, translate("Fluid", "As the view")),
            (2, translate("Fluid", "Twice the view")),
        ):
            action = sizeMenu.addAction(text)
            action.setCheckable(True)
            action.setData(times)
            action.setChecked(times == scale)
            self.videoSizes.addAction(action)
        if self.videoSizes.checkedAction() is None:
            self.videoSizes.actions()[0].setChecked(True)
        self.videoSizes.triggered.connect(
            lambda action: videoParams.SetInt("VideoScaleUp", action.data())
        )
        # the frames' pictures a second: Play's, or fewer for a run that
        # is over in thousandths of a second
        rateMenu = videoMenu.addMenu(translate("Fluid", "Frames a second"))
        self.videoRates = QtGui.QActionGroup(rateMenu)
        rate = videoParams.GetInt("VideoRate", 0)
        for each, text in (
            (0, translate("Fluid", "As Play shows them")),
            (25, "25"),
            (10, "10"),
            (5, "5"),
        ):
            action = rateMenu.addAction(text)
            action.setCheckable(True)
            action.setData(each)
            action.setChecked(each == rate)
            self.videoRates.addAction(action)
        if self.videoRates.checkedAction() is None:
            self.videoRates.actions()[0].setChecked(True)
        self.videoRates.triggered.connect(
            lambda action: videoParams.SetInt("VideoRate", action.data())
        )
        self.saveVideo.setMenu(videoMenu)
        self.saveVideo.setPopupMode(QtWidgets.QToolButton.MenuButtonPopup)
        self.saveVideo.setEnabled(False)
        videoRow = QtWidgets.QHBoxLayout()
        videoRow.addWidget(self.saveVideo)
        videoRow.addStretch(1)
        layout.addLayout(videoRow)
        # a field's scale: the ramp, and the values at its ends
        self.legend = QtWidgets.QWidget()
        scale = QtWidgets.QHBoxLayout(self.legend)
        scale.setContentsMargins(0, 0, 0, 0)
        self.legendLow = QtWidgets.QLabel("")
        self.legendBar = QtWidgets.QFrame()
        self.legendBar.setObjectName("FluidLegend")
        self.legendBar.setFixedHeight(14)
        self.legendBar.setStyleSheet(rampStyle())
        self.legendHigh = QtWidgets.QLabel("")
        scale.addWidget(self.legendLow)
        scale.addWidget(self.legendBar, 1)
        scale.addWidget(self.legendHigh)
        self.legend.setVisible(False)
        layout.addWidget(self.legend)
        self.range = (0.0, 0.0)
        # of a run that followed the fluid's heat: what the faces show
        self.faceShowsRow = QtWidgets.QWidget()
        shows = QtWidgets.QFormLayout(self.faceShowsRow)
        shows.setContentsMargins(0, 0, 0, 0)
        self.faceShows = QtWidgets.QComboBox()
        self.faceShows.setObjectName("FluidFaceShows")
        self.faceShows.addItem(translate("Fluid", "Pressure"), "Pressure")
        self.faceShows.addItem(translate("Fluid", "Temperature"), "Temperature")
        shows.addRow(translate("Fluid", "The faces show"), self.faceShows)
        self.faceShows.currentIndexChanged.connect(self.onCut)
        self.faceShowsRow.setVisible(False)
        layout.addWidget(self.faceShowsRow)
        self.heatRange = (0.0, 0.0)
        # a cut through the fluid inside, of a frame that has it kept
        self.cutBox = QtWidgets.QGroupBox(translate("Fluid", "Cut through the fluid"))
        self.cutBox.setObjectName("FluidCut")
        self.cutBox.setCheckable(True)
        self.cutBox.setChecked(False)
        self.cutBox.setToolTip(
            translate(
                "Fluid",
                "Opens the fluid along a plane and shows the flow on it: how fast it "
                "goes, or its pressure, and arrows of where it goes. The faces on the "
                "viewer's side of the plane are left out. Of a steady flow the inside "
                "is kept of its last frame only.",
            )
        )
        cut = QtWidgets.QFormLayout(self.cutBox)
        self.cutAxis = QtWidgets.QComboBox()
        for label in ("X", "Y", "Z"):
            self.cutAxis.addItem(label)
        cut.addRow(translate("Fluid", "Across"), self.cutAxis)
        self.cutAt = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.cutAt.setRange(0, 200)
        self.cutAt.setValue(100)
        cut.addRow(translate("Fluid", "At"), self.cutAt)
        self.cutShows = QtWidgets.QComboBox()
        self.cutShows.addItem(translate("Fluid", "Speed"), "Speed")
        self.cutShows.addItem(translate("Fluid", "Pressure"), "Pressure")
        cut.addRow(translate("Fluid", "Colours"), self.cutShows)
        self.cutArrows = QtWidgets.QCheckBox(translate("Fluid", "Arrows of the flow"))
        self.cutArrows.setChecked(True)
        cut.addRow(self.cutArrows)
        self.cutNote = QtWidgets.QLabel("")
        self.cutNote.setWordWrap(True)
        cut.addRow(self.cutNote)
        self.cutBox.toggled.connect(self.onCut)
        self.cutAxis.currentIndexChanged.connect(self.onCut)
        self.cutAt.valueChanged.connect(self.onCut)
        self.cutShows.currentIndexChanged.connect(self.onCut)
        self.cutArrows.toggled.connect(self.onCut)
        self.cutBox.setVisible(False)
        layout.addWidget(self.cutBox)
        self.cutView = FluidPlayback.CutView()
        self.cutRanges = {}
        # tracers carried by a steady flow, let go at its inlets
        self.tracerBox = QtWidgets.QCheckBox(translate("Fluid", "Tracers in the flow"))
        self.tracerBox.setObjectName("FluidTracers")
        self.tracerBox.setToolTip(
            translate(
                "Fluid",
                "Lets points go at the inlets and plays them carried through the "
                "flow, in the colours of how fast they go: fast where the flow is "
                "fast, turning where it turns back on itself. The faces on the "
                "viewer's side are left out. Of a steady flow, as it settled.",
            )
        )
        self.tracerBox.toggled.connect(self.onTracers)
        self.tracerBox.setVisible(False)
        layout.addWidget(self.tracerBox)
        # more of them let go where the user clicks in the view
        self.tracerRow = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(self.tracerRow)
        row.setContentsMargins(0, 0, 0, 0)
        self.tracerPick = QtWidgets.QPushButton(translate("Fluid", "Let go at a click"))
        self.tracerPick.setObjectName("FluidTracerPick")
        self.tracerPick.setCheckable(True)
        self.tracerPick.setToolTip(
            translate(
                "Fluid",
                "While this is down, a click in the 3D view lets tracers go there as "
                "well: with a cut shown, at the place clicked on the cut; with none, "
                "all the way through the fluid under the pointer.",
            )
        )
        self.tracerPick.toggled.connect(self.onPick)
        row.addWidget(self.tracerPick)
        self.tracerClear = QtWidgets.QPushButton(translate("Fluid", "At the inlets only"))
        self.tracerClear.setObjectName("FluidTracerClear")
        self.tracerClear.setToolTip(translate("Fluid", "Takes away the tracers let go at a click."))
        self.tracerClear.setEnabled(False)
        self.tracerClear.clicked.connect(self.onClearPicked)
        row.addWidget(self.tracerClear)
        self.tracerRow.setVisible(False)
        layout.addWidget(self.tracerRow)
        self.tracerNote = QtWidgets.QLabel()
        self.tracerNote.setWordWrap(True)
        self.tracerNote.setVisible(False)
        layout.addWidget(self.tracerNote)
        self.tracerPicked = []
        self.pickView = None
        self.pickCallback = None
        self.tracerView = FluidPlayback.TracerView()
        self.tracerPaths = None
        self.tracerStreaks = None
        self.tracerShown = None
        self.tracerTick = 0
        self.tracerTimer = QtCore.QTimer(self.form)
        self.tracerTimer.setInterval(40)
        self.tracerTimer.timeout.connect(self.tracerStep)
        self.asSurface = QtWidgets.QCheckBox(translate("Fluid", "Particles as a surface"))
        self.asSurface.setToolTip(
            translate(
                "Fluid",
                "Draws a frame of particles as the closed surface around them, a body "
                "of water to a renderer that draws one. Off: the particles as points.",
            )
        )
        self.asSurface.setChecked(
            App.ParamGet("User parameter:BaseApp/Preferences/Mod/Fluid").GetBool(
                "ParticlesAsSurface", True
            )
        )
        self.asSurface.toggled.connect(self.onAsSurface)
        layout.addWidget(self.asSurface)
        self.table = QtWidgets.QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(
            [translate("Fluid", "Monitor"), translate("Fluid", "At this frame")]
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.table)

        self.runPoll = QtCore.QTimer(self.form)
        self.runPoll.setInterval(100)
        self.runPoll.timeout.connect(self.pollRun)
        self.playTimer = QtCore.QTimer(self.form)
        self.playTimer.timeout.connect(self.playStep)
        self.showMissing()
        self.showKind()
        self.loadResults()

    # ----------------------------- the solver -----------------------------

    def steady(self):
        return self.analysis.currentData() == "Steady flow"

    def showKind(self, *_args):
        """The settings of the kind of study chosen, and no others."""
        steady = self.steady()
        free = self.analysis.currentData() == "Free surface"
        self.settings.setRowVisible(self.timeEnd, not steady)
        self.settings.setRowVisible(self.interval, not steady)
        self.settings.setRowVisible(self.timeMost, not steady and not free)
        self.settings.setRowVisible(self.heat, not free)
        self.settings.setRowVisible(self.startsAt, not free and self.heat.isChecked())
        self.settings.setRowVisible(self.buoyancy, not free and self.heat.isChecked())
        self.settings.setRowVisible(self.mechanism, free and self.mechanism.count() > 1)
        self.settings.setRowVisible(self.iterations, steady)
        self.settings.setRowVisible(self.turbulence, not free)
        self.settings.setRowVisible(
            self.wallLayers,
            not free and self.turbulence.currentData() != "Laminar",
        )

    def fillBackends(self, chosen):
        """The solvers as they are on this machine now, that one chosen."""
        self.backends = FluidApp.getBackends()
        self.backend.blockSignals(True)
        self.backend.clear()
        self.backend.addItem(translate("Fluid", "The first that can run here"), "")
        for backend in self.backends:
            self.backend.addItem(backendLabel(backend), backend["Name"])
            if not backend["Available"]:
                self.backend.setItemData(
                    self.backend.count() - 1, backend["Reason"], QtCore.Qt.ToolTipRole
                )
        self.backend.setCurrentIndex(max(self.backend.findData(chosen), 0))
        self.backend.blockSignals(False)

    def missingBackend(self):
        """The backend chosen that cannot run here -- or, with none chosen,
        the first real one when no real one can; None when the choice runs."""
        name = self.backend.currentData() or ""
        real = [b for b in self.backends if not b["TestData"]]
        if name:
            for backend in self.backends:
                if backend["Name"] == name and not backend["Available"]:
                    return backend
            return None
        if real and not any(b["Available"] for b in real):
            return real[0]
        return None

    def showMissing(self, *_args):
        missing = self.missingBackend()
        self.missing.setVisible(missing is not None)
        self.missing.setText(missing["Reason"] if missing else "")
        offered = missing is not None and missing["Name"] == "OpenFOAM"
        self.download.setVisible(offered)

    def onDownload(self):
        dialog = DownloadOpenFoam(self.form)
        dialog.exec_()
        FluidApp.refreshBackends()
        self.fillBackends(self.backend.currentData() or "")
        self.showMissing()

    # ------------------------------ the run ------------------------------

    def applySettings(self):
        study = self.study
        study.Document.openTransaction(translate("Fluid", "Fluid study settings"))
        if study.Analysis != self.analysis.currentData():
            study.Analysis = self.analysis.currentData()
        study.Iterations = self.iterations.value()
        if study.Turbulence != self.turbulence.currentData():
            study.Turbulence = self.turbulence.currentData()
        if study.WallLayers != self.wallLayers.isChecked():
            study.WallLayers = self.wallLayers.isChecked()
        study.Backend = self.backend.currentData() or ""
        study.Resolution = self.resolution.value()
        study.TimeEnd = self.timeEnd.value()
        if study.TimeMost.Value != self.timeMost.value():
            study.TimeMost = self.timeMost.value()
        study.OutputInterval = self.interval.value()
        if study.Heat != self.heat.isChecked():
            study.Heat = self.heat.isChecked()
        if abs(study.Temperature.Value - self.startsAt.value()) > 1e-9:
            study.Temperature = self.startsAt.value()
        if study.Buoyancy != self.buoyancy.isChecked():
            study.Buoyancy = self.buoyancy.isChecked()
        name = self.mechanism.currentData()
        chosen = study.Document.getObject(name) if name else None
        if chosen is not None or study.Mechanism is not None:
            FluidPlayback.linkMechanism(study, chosen)
        study.Document.commitTransaction()

    def running(self):
        return self.study.getProgress()["Running"]

    def onRun(self):
        if self.running():
            self.study.cancel()
            self.progress.setText(translate("Fluid", "Stopping..."))
            return
        self.stopPlaying()
        self.putBack()
        self.applySettings()
        try:
            started = self.study.start()
        except Exception as error:
            self.progress.setText(str(error))
            return
        if started != 0:
            self.progress.setText(self.study.Status)
            return
        self.runButton.setText(translate("Fluid", "Cancel"))
        self.progress.setText(translate("Fluid", "Starting..."))
        self.residualChart.clear(self.study.Iterations if self.steady() else 0)
        self.residualChart.setVisible(False)
        self.runPoll.start()

    def pollRun(self):
        progress = self.study.getProgress()
        if self.steady():
            self.residualChart.extend(self.study.getResiduals(self.residualChart.count()))
            self.residualChart.setVisible(self.residualChart.count() > 0)
        if progress["Frames"] and self.steady():
            self.progress.setText(
                translate("Fluid", "{} frames, step {:.0f} of {} at most").format(
                    progress["Frames"], progress["Time"], self.study.Iterations
                )
            )
        elif progress["Frames"] and progress["Time"] > self.study.TimeEnd.Value:
            self.progress.setText(
                translate("Fluid", "{} frames, {:.4g} s, going on to {:.4g}").format(
                    progress["Frames"], progress["Time"], self.study.TimeMost.Value
                )
            )
        elif progress["Frames"]:
            self.progress.setText(
                translate("Fluid", "{} frames, {:.4g} s of {:.4g}").format(
                    progress["Frames"], progress["Time"], self.study.TimeEnd.Value
                )
            )
        if progress["Done"]:
            self.finishRun()

    def finishRun(self):
        """The run is through: its results kept, and shown from the start."""
        self.runPoll.stop()
        self.study.finish()
        self.runButton.setText(translate("Fluid", "Run"))
        self.progress.setText(self.study.Status)
        self.loadResults()

    # ----------------------------- playback ------------------------------

    def putBack(self):
        """The parts the frames moved, where they stood: a run and the
        question whether the results are still the study's take the parts
        where they are."""
        if self.moved is not None:
            self.moved.restore()
            self.moved = None

    def loadResults(self):
        self.putBack()
        self.gaveWay = False
        try:
            self.frames = FluidPlayback.Frames(self.study)
            stale = self.frames.valid and self.study.isStale()
        except Exception as error:
            self.frames = None
            self.summary.setText(str(error))
            self.doubt.setVisible(False)
            return
        valid = self.frames.valid
        results = self.study.getResults() if valid else {}
        found = FluidPlayback.doubts(results) if valid else []
        if valid:
            found = found + FluidPlayback.loadDoubts(self.study)
        # of a flow through time: the solver's step at each frame
        self.steps = results.get("Steps") or []
        # of a steady flow: how it settled, the steps it took
        self.residualChart.clear()
        self.residualChart.extend(results.get("Residuals"))
        self.residualChart.setVisible(self.residualChart.count() > 0)
        self.doubt.setText("\n\n".join(found))
        self.doubt.setVisible(bool(found))
        for sentence in found:
            App.Console.PrintWarning("{}: {}\n".format(self.study.Label, sentence))
        self.playButton.setEnabled(valid)
        self.saveVideo.setEnabled(valid)
        self.slider.setEnabled(valid)
        self.asSurface.setVisible(valid and self.frames.kind == "Particles")
        self.legend.setVisible(valid and self.frames.kind == "Fields")
        if not valid:
            self.summary.setText(translate("Fluid", "No results kept. Run the study."))
            self.table.setRowCount(0)
            self.time.setText("")
            return
        text = translate("Fluid", "{} frames to {:.4g} s, from {}").format(
            len(self.frames), self.frames.times[-1], self.frames.backend
        )
        if self.frames.steady:
            text = translate("Fluid", "{} frames to step {:.0f}, from {}").format(
                len(self.frames), self.frames.times[-1], self.frames.backend
            )
        self.cutRanges = {}
        warm = self.frames.kind == "Fields" and self.frames.heat
        self.faceShowsRow.setVisible(warm)
        at = self.cutShows.findData("Temperature")
        if warm and at < 0:
            self.cutShows.addItem(translate("Fluid", "Temperature"), "Temperature")
        elif not warm and at >= 0:
            self.cutShows.removeItem(at)
        if self.frames.kind == "Fields":
            # one scale for every frame: the last one's, the flow as it settled
            self.range = FluidPlayback.rangeOf(self.frames.field(len(self.frames) - 1)[2])
            if warm:
                self.heatRange = FluidPlayback.rangeOf(
                    self.frames.temperatures(len(self.frames) - 1)
                )
            if self.frames.inside:
                # and one for a cut wherever it is: of all the fluid inside
                _points, velocity, pressure = self.frames.insideOf(self.frames.inside[-1])
                self.cutRanges = {
                    "Speed": (0.0, float(FluidPlayback.speedOf(velocity).max())),
                    "Pressure": FluidPlayback.rangeOf(pressure),
                }
                if warm:
                    # the faces' too: a wall held warmer than any cell's middle
                    low, high = FluidPlayback.rangeOf(
                        self.frames.insideTemperature(self.frames.inside[-1])
                    )
                    self.heatRange = (min(low, self.heatRange[0]), max(high, self.heatRange[1]))
                    self.cutRanges["Temperature"] = self.heatRange
        self.cutBox.setVisible(bool(self.cutRanges))
        # the tracers are of these results: let go again when asked
        self.tracerPaths = None
        self.tracerStreaks = None
        self.tracerShown = None
        self.tracerPicked = []
        self.tracerClear.setEnabled(False)
        self.tracerNote.setVisible(False)
        self.tracerBox.setVisible(bool(self.cutRanges))
        self.tracerRow.setVisible(bool(self.cutRanges) and self.tracerBox.isChecked())
        if not self.cutRanges and self.tracerBox.isChecked():
            self.tracerBox.setChecked(False)
        if stale:
            text += translate("Fluid", " -- of the study as it was before a change")
        self.summary.setText(text)
        self.slider.blockSignals(True)
        self.slider.setRange(0, len(self.frames) - 1)
        # a steady flow is shown as it settled, a run through time from
        # its start
        first = len(self.frames) - 1 if self.frames.steady else 0
        self.slider.setValue(first)
        self.slider.blockSignals(False)
        self.onFrame(first)

    def hideVolumes(self):
        """The solids the fluid starts in give way to the frames; and to a
        field the walls, which is drawn on their faces from the inside."""
        if self.gaveWay:
            # once for the results loaded: what is shown again after stays
            return
        self.gaveWay = True
        given = [getattr(child, "Volume", None) for child in self.study.Group]
        if self.frames is not None and self.frames.kind == "Fields":
            given += list(self.study.Walls)
        for volume in given:
            if volume is not None and volume.ViewObject and volume.ViewObject.Visibility:
                volume.ViewObject.Visibility = False
                self.hidden.append(volume)

    def onFrame(self, index):
        if self.frames is None or not self.frames.valid:
            return
        if self.frames.kind == "Fields":
            drawn = self.showFields(index)
        elif self.frames.kind == "Particles" and self.asSurface.isChecked():
            drawn = self.view.show(*self.frames.surface(index))
        else:
            drawn = self.view.show(*self.frames.frame(index))
        if drawn:
            self.hideVolumes()
        if self.moved is None:
            self.moved = FluidPlayback.MovedParts(self.frames)
        self.moved.show(index)
        if self.frames.steady:
            self.time.setText(translate("Fluid", "step {:.0f}").format(self.frames.times[index]))
        else:
            text = "{:.4g} s".format(self.frames.times[index])
            if index < len(self.steps) and self.steps[index][0] > 0.0:
                text += translate("Fluid", ", the solver's step {:.2g} s").format(
                    self.steps[index][0]
                )
            self.time.setText(text)
        rows = [
            (label, "{:.6g} {}".format(value, unit).strip())
            for label, _kind, value, unit in self.frames.monitorsAt(index)
        ]
        # an opening: its mean pressure, and what goes through it
        rows += [
            (
                label,
                "{:.6g} Pa, {}".format(pressure, FluidPlayback.flowText(flow))
                + ("" if warmth is None else ", {:.6g} K".format(warmth)),
            )
            for (label, _kind, pressure, flow), warmth in zip(
                self.frames.openingsAt(index), self.frames.openingsWarmth(index)
            )
        ]
        # a heated wall: what it gives the fluid
        rows += [(label, "{:.6g} W".format(heat)) for label, heat in self.frames.wallsHeat(index)]
        self.table.setRowCount(len(rows))
        for row, (label, text) in enumerate(rows):
            self.table.setItem(row, 0, QtWidgets.QTableWidgetItem(label))
            self.table.setItem(row, 1, QtWidgets.QTableWidgetItem(text))

    def cutting(self):
        """Whether a cut is asked for and there is fluid inside to cut."""
        return bool(self.cutRanges) and self.cutBox.isChecked()

    def cutPlane(self, points):
        """The plane the panel has: across its axis, as far along the
        fluid's box -- that of the points -- as its slider is; and what it
        lies across turned to the viewer, so that what is behind it stays."""
        low = [float(v) for v in points.min(axis=0)]
        high = [float(v) for v in points.max(axis=0)]
        base, normal = FluidPlayback.cutPlane(
            low, high, self.cutAxis.currentIndex(), self.cutAt.value() / self.cutAt.maximum()
        )
        try:
            looking = Gui.ActiveDocument.ActiveView.getViewDirection()
        except Exception:
            looking = App.Vector(0, 0, -1)
        if looking.dot(normal) > 0.0:
            normal = -normal
        return base, normal

    # A tracer is let go at each seed each so many ticks, and some so many
    # seeds in all.
    TRACER_EVERY = 40
    TRACER_SEEDS = 80
    # no more than so many on one path at once
    TRACER_MOST = 15
    # and at a click with no cut shown, at so many depths through the fluid
    TRACER_ALONG = 12

    def tracing(self, index):
        """Whether tracers are asked for and this frame has the fluid
        inside they are carried by."""
        return (
            bool(self.cutRanges)
            and self.tracerBox.isChecked()
            and self.frames is not None
            and index in self.frames.inside
        )

    def tracers(self):
        """The paths of the tracers of the results shown, followed when
        first asked for: from the first cells inside each inlet."""
        import numpy

        if self.tracerPaths is None and self.tracerStreaks is None:
            last = self.frames.inside[-1]
            points, velocity, _pressure = self.frames.insideOf(last)
            model = self.study.buildModel()
            cell = model["Resolution"] * 1000.0
            inlets = model["Inlets"]
            # through time one is let go at each seed at every frame: fewer
            # seeds, or the lines of them fill the view
            count = self.TRACER_SEEDS if self.frames.steady else self.TRACER_SEEDS // 4
            seeds = [
                FluidPlayback.seedsAt(
                    points,
                    velocity,
                    [1000.0 * v for v in inlet["Middle"]],
                    inlet["Direction"],
                    cell,
                    count // max(len(inlets), 1),
                )
                for inlet in inlets
            ]
            seeds = seeds + list(self.tracerPicked)
            seeds = numpy.concatenate(seeds) if seeds else numpy.zeros((0, 3), numpy.float32)
            if not self.frames.steady:
                # through time: carried from frame to frame, no paths to draw
                self.tracerStreaks = FluidPlayback.Streaks(self.frames, seeds, cell)
                return self.tracerStreaks
            self.tracerPaths = self.frames.paths(last, seeds, 0.0, 6000)
            self.tracerView.showPaths(self.tracerPaths)
        return self.tracerPaths if self.tracerStreaks is None else self.tracerStreaks

    def onTracers(self, on):
        self.tracerRow.setVisible(bool(on) and bool(self.cutRanges))
        if not on:
            self.tracerPick.setChecked(False)
            self.tracerNote.setVisible(False)
        if on and self.frames is not None and self.frames.valid and self.cutRanges:
            self.tracerTick = 0
            self.tracerTimer.start()
        else:
            self.tracerTimer.stop()
            self.tracerView.remove()
        self.tracerShown = None
        if self.frames is not None and self.frames.valid:
            self.onFrame(self.slider.value())

    def tracerStep(self):
        """The tracers a tick on. A script calls it to play them itself."""
        index = self.slider.value()
        if not self.tracing(index):
            self.tracerView.show((), (), 0.0, 1.0)
            self.tracerShown = None
            return
        paths = self.tracers()
        self.tracerTick += 1
        low, high = self.cutRanges["Speed"]
        if self.tracerStreaks is not None:
            # of a flow through time: the frame's own, and they go on as
            # the frames do
            if self.tracerShown != (index, id(paths)):
                self.tracerView.show(*paths.at(index), low, high)
                self.tracerShown = (index, id(paths))
            return
        self.tracerView.show(
            *paths.at(self.tracerTick, self.TRACER_EVERY, self.TRACER_MOST), low, high
        )

    def stopPicking(self):
        if self.pickView is not None and self.pickCallback is not None:
            try:
                from pivy import coin

                self.pickView.removeEventCallbackPivy(
                    coin.SoMouseButtonEvent.getClassTypeId(), self.pickCallback
                )
            except Exception:
                pass
        self.pickView = None
        self.pickCallback = None

    def onPick(self, on):
        self.stopPicking()
        if not on:
            return
        try:
            from pivy import coin

            view = Gui.ActiveDocument.ActiveView
            self.pickCallback = view.addEventCallbackPivy(
                coin.SoMouseButtonEvent.getClassTypeId(), self.onPicked
            )
            self.pickView = view
        except Exception:
            self.tracerPick.setChecked(False)

    def onPicked(self, callback):
        from pivy import coin

        event = callback.getEvent()
        if (
            event.getButton() != coin.SoMouseButtonEvent.BUTTON1
            or event.getState() != coin.SoButtonEvent.DOWN
        ):
            return
        at = event.getPosition()
        self.letGoAtPixel(int(at[0]), int(at[1]))
        callback.setHandled()

    def letGoAtPixel(self, x, y):
        """Tracers let go under that place of the view, in its pixels from
        its lower left corner; how many places they are let go at."""
        view = self.pickView or Gui.ActiveDocument.ActiveView
        point = view.getPoint(x, y)
        looking = view.getViewDirection()
        if view.getCameraType() == "Perspective":
            origin = App.Vector(*view.getCameraNode().position.getValue())
            looking = point - origin
        else:
            # from well before anything, so that no plane is behind
            origin = point - looking * 1.0e5
        return self.letGo(origin, looking)

    def letGo(self, origin, direction):
        """Tracers let go on the line of sight from 'origin' (mm) along
        'direction': with a cut shown where the line meets it, the place
        and one a cell from it each way; with none at up to TRACER_ALONG
        depths through the fluid. How many places; 0 where there is no
        fluid, and says so in the panel."""
        index = self.slider.value()
        if not self.tracing(index):
            return 0
        cells, _velocity, _pressure = self.frames.insideOf(self.frames.inside[-1])
        cell = self.study.buildModel()["Resolution"] * 1000.0
        seeds = ()
        if self.cutting():
            base, normal = self.cutPlane(self.frames.field(index)[0])
            place = FluidPlayback.sightOnPlane(origin, direction, base, normal)
            if place is not None:
                seeds = FluidPlayback.seedsAbout(cells, place, normal, cell)
        else:
            seeds = FluidPlayback.seedsAlong(cells, origin, direction, cell, self.TRACER_ALONG)
        if not len(seeds):
            self.tracerNote.setText(translate("Fluid", "No fluid where that click was."))
            self.tracerNote.setVisible(True)
            return 0
        self.tracerNote.setVisible(False)
        self.tracerPicked.append(seeds)
        self.tracerClear.setEnabled(True)
        self.tracerPaths = None
        self.tracerStreaks = None
        self.tracerShown = None
        self.tracerStep()
        return len(seeds)

    def onClearPicked(self):
        self.tracerPicked = []
        self.tracerClear.setEnabled(False)
        self.tracerNote.setVisible(False)
        self.tracerPaths = None
        self.tracerStreaks = None
        self.tracerShown = None
        self.tracerStep()

    def showFields(self, index):
        """A frame of fields: the pressure on the faces the fluid touches;
        or with a cut, the flow on the cut and the faces behind it plain;
        or with tracers, the faces on the other side of the fluid plain."""
        points, triangles, values = self.frames.field(index)
        low, high = self.range
        unit = "Pa"
        if self.frames.heat and self.faceShows.currentData() == "Temperature":
            values = self.frames.temperatures(index)
            low, high = self.heatRange
            unit = "K"
        note = ""
        cut = None
        if self.cutting():
            if index in self.frames.inside and len(points):
                base, normal = self.cutPlane(points)
                cut = self.frames.section(index, base, normal)
                if len(cut) == 0:
                    cut = None
                    note = translate("Fluid", "The plane cuts no fluid here.")
            elif self.frames.steady:
                note = translate(
                    "Fluid", "The fluid inside is kept of the last frame only: no cut of this one."
                )
            else:
                note = translate("Fluid", "The fluid inside is not kept of this frame: no cut.")
        self.cutNote.setText(note)
        self.cutNote.setVisible(bool(note))
        if cut is None and self.tracing(index):
            # the tracers are inside the faces: those towards the viewer go
            self.cutView.remove()
            try:
                looking = Gui.ActiveDocument.ActiveView.getViewDirection()
            except Exception:
                looking = App.Vector(0, 0, -1)
            drawn = self.view.show(points, FluidPlayback.facingAway(points, triangles, looking))
            low, high = self.cutRanges["Speed"]
            unit = "m/s"
        elif cut is None:
            self.cutView.remove()
            drawn = self.view.showField(points, triangles, values, low, high)
        else:
            shows = self.cutShows.currentData()
            low, high = self.cutRanges[shows]
            unit = {"Speed": "m/s", "Temperature": "K"}.get(shows, "Pa")
            arrows = None
            if self.cutArrows.isChecked():
                # some thirty arrows along the cut's longer side, the
                # fastest as long as they are apart
                every = FluidPlayback.arrowsEvery(cut)
                arrows = FluidPlayback.arrowsOf(cut, every, 0.9 * every * cut.step)
            shown = {"Speed": cut.speed, "Temperature": lambda: cut.temperature}.get(
                shows, lambda: cut.pressure
            )()
            self.cutView.show(cut, shown, low, high, arrows)
            drawn = self.view.show(
                points, FluidPlayback.behind(points, triangles, cut.base, cut.across)
            )
        self.legendLow.setText("{:.4g} {}".format(low, unit))
        self.legendHigh.setText("{:.4g} {}".format(high, unit))
        return drawn

    def onCut(self, *_args):
        if self.frames is not None and self.frames.valid:
            self.onFrame(self.slider.value())

    def onAsSurface(self, on):
        App.ParamGet("User parameter:BaseApp/Preferences/Mod/Fluid").SetBool(
            "ParticlesAsSurface", on
        )
        if self.frames is not None and self.frames.valid:
            self.onFrame(self.slider.value())

    def onPlay(self):
        if self.playTimer.isActive():
            self.stopPlaying()
            return
        if self.slider.value() >= self.slider.maximum():
            self.slider.setValue(0)
        # a frame each output interval, as slow as the run was
        step = self.frames.times[1] - self.frames.times[0] if len(self.frames) > 1 else 0.0
        if self.frames.steady:
            # steps, not seconds: five frames a second
            step = 0.2
        elif self.frames.kind == "Fields":
            # a flow through time may be minutes long: ten frames a second
            # where the run's own time would be slower
            step = min(step, 0.1)
        self.playTimer.setInterval(max(int(step * 1000.0), 15))
        self.playTimer.start()
        self.playButton.setText(translate("Fluid", "Pause"))

    def playStep(self):
        if self.slider.value() >= self.slider.maximum():
            self.stopPlaying()
            return
        self.slider.setValue(self.slider.value() + 1)

    def stopPlaying(self):
        self.playTimer.stop()
        self.playButton.setText(translate("Fluid", "Play"))

    # ------------------------------ a video -------------------------------

    def videoFrame(self, path, text, widest=""):
        """A saved video's picture, the 3D view's at path, with the time
        (or the step) at its top left and the colours' scale at its bottom
        left as the menu says; written over path. widest is the longest
        text of the video's pictures: the box behind is as wide as it
        needs in every one, and the text starts at its left."""
        image = QtGui.QImage(path)
        if image.isNull():
            return
        size = max(image.height() // 36, 12)
        painter = QtGui.QPainter(image)
        try:
            painter.setRenderHint(QtGui.QPainter.TextAntialiasing)
            font = QtWidgets.QApplication.font()
            font.setPixelSize(size)
            painter.setFont(font)
            metrics = QtGui.QFontMetrics(font)
            pad = size // 3
            ink = QtGui.QColor(30, 30, 30)
            backing = QtGui.QColor(255, 255, 255, 200)
            if self.videoTime.isChecked() and text:
                wide = max(metrics.horizontalAdvance(text), metrics.horizontalAdvance(widest))
                back = QtCore.QRect(pad, pad, wide + 2 * pad, metrics.height() + pad)
                painter.fillRect(back, backing)
                painter.setPen(ink)
                painter.drawText(
                    back.adjusted(pad, 0, -pad, 0),
                    QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter,
                    text,
                )
            if self.videoScale.isChecked() and self.legend.isVisible():
                # the least, the ramp, the most: as the panel's scale has them
                low, high = self.legendLow.text(), self.legendHigh.text()
                bar = max(image.width() // 4, 80)
                wide = (
                    metrics.horizontalAdvance(low) + bar + metrics.horizontalAdvance(high) + 4 * pad
                )
                back = QtCore.QRect(
                    pad, image.height() - metrics.height() - 2 * pad, wide, metrics.height() + pad
                )
                painter.fillRect(back, backing)
                painter.setPen(ink)
                at = back.left() + pad
                painter.drawText(
                    QtCore.QRect(at, back.top(), metrics.horizontalAdvance(low), back.height()),
                    QtCore.Qt.AlignCenter,
                    low,
                )
                at += metrics.horizontalAdvance(low) + pad
                ramp = QtGui.QLinearGradient(at, 0, at + bar, 0)
                colours = FluidPlayback.RAMP
                for k, (r, g, b) in enumerate(colours):
                    ramp.setColorAt(
                        k / (len(colours) - 1), QtGui.QColor.fromRgbF(float(r), float(g), float(b))
                    )
                painter.fillRect(
                    QtCore.QRect(at, back.top() + pad, bar, back.height() - 2 * pad), ramp
                )
                at += bar + pad
                painter.drawText(
                    QtCore.QRect(at, back.top(), metrics.horizontalAdvance(high), back.height()),
                    QtCore.Qt.AlignCenter,
                    high,
                )
        finally:
            painter.end()
        image.save(path)

    def onSaveVideo(self):
        """The frames as a video, a GIF or numbered pictures, by the
        exporter the Animation and Assembly's simulation save theirs with
        (freecad.videoexport): the 3D view as it is set up now."""
        if self.frames is None or not self.frames.valid or len(self.frames) == 0:
            return
        from freecad import videoexport

        formats = dict(videoexport.formats())
        path, chosen = QtWidgets.QFileDialog.getSaveFileName(
            self.form,
            translate("Fluid", "Save Video"),
            "",
            ";;".join("{} (*{})".format(k, v) for k, v in formats.items()),
        )
        if not path:
            return
        if not os.path.splitext(path)[1]:
            path += [v for k, v in formats.items() if chosen.startswith(k)][0]
        self.exportVideo(path)

    def exportVideo(self, path):
        """Saves the frames to path as onSaveVideo does, with no dialog to
        ask where. Returns what the exporter says of it, None if it was
        cancelled or failed."""
        from freecad import videoexport

        shown = self.slider.value()
        plan = FluidPlayback.videoPlan(
            self.frames.times,
            self.frames.steady,
            self.frames.kind,
            self.tracing(shown),
            self.TRACER_EVERY,
            self.videoRates.checkedAction().data() if self.videoRates.checkedAction() else 0,
        )
        tracers = plan["Mode"] == "Tracers"
        wasPlaying = self.playTimer.isActive()
        wasTracing = self.tracerTimer.isActive()
        self.stopPlaying()
        self.tracerTimer.stop()
        progress = QtWidgets.QProgressDialog(
            translate("Fluid", "Saving the frames..."),
            translate("Fluid", "Cancel"),
            0,
            plan["Count"],
            self.form,
        )
        progress.setWindowModality(QtCore.Qt.WindowModal)
        progress.show()

        def show(index, _time):
            if tracers:
                self.tracerStep()
            else:
                self.slider.setValue(index)
                # (the tracers of a flow through time are the frame's own)
                if self.tracing(index):
                    self.tracerStep()
            QtWidgets.QApplication.processEvents()

        # the labels written so that their length does not jump from
        # picture to picture, and one box behind them all
        labels = FluidPlayback.videoLabels(
            self.frames.times,
            [step[0] for step in self.steps],
            self.frames.steady,
            translate("Fluid", ", the solver's step {} s"),
            translate("Fluid", "step {}"),
        )
        widest = max(labels, key=len) if labels else ""

        def compose(name, _index, time):
            at = int(time)
            if tracers or at >= len(labels):
                self.videoFrame(name, self.time.text())
            else:
                self.videoFrame(name, labels[at], widest)

        def step(index, count):
            if index >= count:
                progress.setLabelText(translate("Fluid", "Putting the video together..."))
                progress.setMaximum(0)
            else:
                progress.setValue(index)
            return not progress.wasCanceled()

        action = self.videoBackgrounds.checkedAction()
        view = Gui.ActiveDocument.ActiveView
        times = self.videoSizes.checkedAction()
        times = times.data() if times is not None else 1
        # (a video's sides are even numbers of pixels)
        size = tuple(int(side) * times // 2 * 2 for side in view.getSize())
        done = None
        try:
            done = videoexport.export(
                path,
                list(range(plan["Count"])),
                show,
                view=view,
                size=size,
                fps=plan["Rate"],
                background=action.data() if action is not None else "Current",
                compose=compose,
                progress=step,
                renderClock=False,
                # path traced where the view is, as the Animation's export
                renderer=videoexport.viewRenderer(view),
            )
            App.Console.PrintMessage(
                translate("Fluid", "{} frames saved to {}").format(done["Frames"], done["Path"])
                + "\n"
            )
        except videoexport.Cancelled:
            pass
        except Exception as error:  # the encoder's own words
            QtWidgets.QMessageBox.critical(
                self.form,
                translate("Fluid", "Save Video"),
                translate("Fluid", "The video was not saved: {}").format(error),
            )
        finally:
            progress.close()
            self.slider.setValue(shown)
            self.onFrame(shown)
            if wasTracing:
                self.tracerTimer.start()
            if wasPlaying:
                self.onPlay()
        return done

    # ------------------------------ the task ------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Close

    def close(self):
        self.stopPlaying()
        self.runPoll.stop()
        if self.running():
            self.study.cancel()
            self.study.finish()
        self.view.remove()
        self.cutView.remove()
        self.tracerTimer.stop()
        self.stopPicking()
        self.tracerView.remove()
        self.putBack()
        for volume in self.hidden:
            try:
                volume.ViewObject.Visibility = True
            except Exception:
                pass
        self.hidden = []
        Gui.Control.closeDialog()

    def accept(self):
        self.close()
        return True

    def reject(self):
        self.close()
        return True


class DownloadOpenFoam(QtWidgets.QDialog):
    """Says what the download is and makes it when the user starts it,
    showing what the installer prints (FluidOpenFoam.py). On Windows it
    fetches ESI's installer, checks it, starts it, and looks for OpenFOAM
    when it closes (docs/FluidSimulation.md sec 14.57)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(translate("Fluid", "Download OpenFOAM"))
        self.resize(640, 460)
        layout = QtWidgets.QVBoxLayout(self)
        text = QtWidgets.QLabel(FluidOpenFoam.explanation())
        text.setWordWrap(True)
        text.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        layout.addWidget(text)
        self.log = QtWidgets.QPlainTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(self.log, 1)
        if FluidOpenFoam.windows():
            # nothing to show until the download starts
            self.log.hide()
            layout.addStretch(1)
        self.bar = QtWidgets.QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.hide()
        layout.addWidget(self.bar)
        self.state = QtWidgets.QLabel("")
        self.state.setWordWrap(True)
        self.state.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        layout.addWidget(self.state)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        self.lookButton = QtWidgets.QPushButton(translate("Fluid", "Look Again"))
        self.lookButton.clicked.connect(self.lookAgain)
        self.lookButton.hide()
        row.addWidget(self.lookButton)
        # ESI's build refused for want of Microsoft MPI: its stand-in library
        # copied in, on the user's word (sec 14.63)
        self.standInButton = QtWidgets.QPushButton(
            translate("Fluid", "Use OpenFOAM on One Processor...")
        )
        self.standInButton.clicked.connect(self.onStandIn)
        self.standInButton.hide()
        row.addWidget(self.standInButton)
        self.standIn = ""
        self.startButton = QtWidgets.QPushButton(
            translate("Fluid", "Download and Install")
            if FluidOpenFoam.windows()
            else translate("Fluid", "Download")
        )
        self.startButton.clicked.connect(self.start)
        row.addWidget(self.startButton)
        self.closeButton = QtWidgets.QPushButton(translate("Fluid", "Close"))
        self.closeButton.clicked.connect(self.reject)
        row.addWidget(self.closeButton)
        layout.addLayout(row)
        self.process = None
        self.reply = None
        self.part = None
        self.refused = ""
        self.installer = None
        self.succeeded = False
        can, why = FluidOpenFoam.supported()
        if not can:
            self.startButton.setEnabled(False)
            self.state.setText(why)
        elif FluidOpenFoam.windows():
            # installed before and refused for want of Microsoft MPI: said
            # at once, with the way out
            found = [b for b in FluidApp.getBackends() if b["Name"] == "OpenFOAM"]
            if found and not found[0]["Available"]:
                self.offerStandIn(found[0].get("Reason", ""))

    def start(self):
        if FluidOpenFoam.windows():
            self.startWindows()
            return
        self.startButton.setEnabled(False)
        self.closeButton.setText(translate("Fluid", "Cancel"))
        self.state.setText(translate("Fluid", "Downloading..."))
        self.process = QtCore.QProcess(self)
        self.process.setProcessChannelMode(QtCore.QProcess.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.onOutput)
        self.process.finished.connect(self.onFinished)
        script = FluidOpenFoam.installScript(tool=FluidOpenFoam.condaTool())
        self.process.start("bash", ["-c", script])

    # Windows: ESI's installer, pinned by version, size and sum

    def startWindows(self):
        path = FluidOpenFoam.installerFile()
        if os.path.isfile(path) and not FluidOpenFoam.checkInstaller(path):
            self.log.appendPlainText(
                translate("Fluid", "The installer is already here and checked: {}").format(path)
            )
            self.runInstaller(path)
            return
        from PySide import QtNetwork

        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.part = QtCore.QFile(path + ".part")
        if not self.part.open(QtCore.QIODevice.WriteOnly):
            self.state.setText(
                translate("Fluid", "Cannot write the download to {}").format(path + ".part")
            )
            self.part = None
            return
        self.refused = ""
        self.log.show()
        self.startButton.setEnabled(False)
        self.lookButton.hide()
        self.closeButton.setText(translate("Fluid", "Cancel"))
        self.bar.setValue(0)
        self.bar.show()
        self.log.appendPlainText(
            translate("Fluid", "Fetching {}").format(FluidOpenFoam.WINDOWS_INSTALLER)
        )
        self.state.setText(translate("Fluid", "Downloading..."))
        Request = QtNetwork.QNetworkRequest
        request = Request(QtCore.QUrl(FluidOpenFoam.WINDOWS_INSTALLER))
        # Qt names no client of its own; SourceForge refuses a request without one
        request.setHeader(Request.KnownHeaders.UserAgentHeader, FluidOpenFoam.WINDOWS_AGENT)
        request.setAttribute(
            Request.Attribute.RedirectPolicyAttribute,
            Request.RedirectPolicy.UserVerifiedRedirectPolicy,
        )
        self.network = QtNetwork.QNetworkAccessManager(self)
        self.reply = self.network.get(request)
        self.reply.redirected.connect(self.onRedirected)
        self.reply.readyRead.connect(self.onData)
        self.reply.downloadProgress.connect(self.onProgress)
        self.reply.finished.connect(self.onDownloaded)

    def onRedirected(self, url):
        if FluidOpenFoam.hostAllowed(url.toString()):
            self.log.appendPlainText(translate("Fluid", "Sent on to {}").format(url.host()))
            self.reply.redirectAllowed.emit()
            return
        self.refused = translate(
            "Fluid",
            "The download was sent on to {}, which is neither OpenCFD's site nor "
            "SourceForge's: it was stopped, and nothing was started.",
        ).format(url.toString())
        self.reply.abort()

    def onData(self):
        if self.reply is not None and self.part is not None:
            self.part.write(self.reply.readAll())

    def onProgress(self, got, _total):
        size = FluidOpenFoam.WINDOWS_INSTALLER_SIZE
        self.bar.setValue(min(1000, int(1000 * got / size)))
        self.state.setText(
            translate("Fluid", "Downloading: {} of {} MB").format(
                round(got / 1e6), round(size / 1e6)
            )
        )

    def onDownloaded(self):
        from PySide import QtNetwork

        self.onData()
        reply, self.reply = self.reply, None
        self.part.close()
        self.part = None
        reply.deleteLater()
        self.bar.hide()
        self.closeButton.setText(translate("Fluid", "Close"))
        path = FluidOpenFoam.installerFile()
        failed = self.refused
        if not failed and reply.error() != QtNetwork.QNetworkReply.NetworkError.NoError:
            failed = translate("Fluid", "The download stopped: {}").format(reply.errorString())
        if failed:
            if os.path.exists(path + ".part"):
                os.remove(path + ".part")
            self.state.setText(failed)
            self.startButton.setEnabled(True)
            return
        os.replace(path + ".part", path)
        self.state.setText(translate("Fluid", "Checking the download..."))
        QtWidgets.QApplication.processEvents()
        why = FluidOpenFoam.checkInstaller(path)
        if why:
            self.state.setText(why)
            self.startButton.setEnabled(True)
            return
        self.log.appendPlainText(translate("Fluid", "Size and sha256 sum match: {}").format(path))
        self.runInstaller(path)

    def runInstaller(self, path):
        self.log.show()
        # detached: the installer is the user's, and closing this dialog or
        # the program leaves it open; a timer sees when it closes
        program, args = FluidOpenFoam.installerCommand(path)
        self.log.appendPlainText(translate("Fluid", "Starting OpenCFD's installer."))
        started, pid = QtCore.QProcess.startDetached(program, args)
        if not started:
            self.state.setText(
                translate(
                    "Fluid",
                    "Windows did not let this program start the installer. It is kept "
                    "in\n{}\nOpen it from there, step through it, then press Look Again.",
                ).format(path)
            )
            self.lookButton.show()
            self.startButton.setText(translate("Fluid", "Start the Installer Again"))
            self.startButton.setEnabled(True)
            return
        self.startButton.setEnabled(False)
        self.lookButton.hide()
        self.state.setText(
            translate(
                "Fluid",
                "OpenCFD's installer is open in a window of its own: step through its "
                "pages there. When it closes, this program looks for OpenFOAM.",
            )
        )
        self.installer = QtCore.QTimer(self)
        self.installer.timeout.connect(lambda: self.watchInstaller(pid))
        self.installer.start(1000)

    def watchInstaller(self, pid):
        if FluidOpenFoam.processAlive(pid):
            return
        self.installer.stop()
        self.installer = None
        self.log.appendPlainText(translate("Fluid", "The installer closed."))
        self.lookAgain()

    def lookAgain(self):
        FluidApp.refreshBackends()
        found = [b for b in FluidApp.getBackends() if b["Name"] == "OpenFOAM"]
        if found and found[0]["Available"]:
            self.succeeded = True
            FluidOpenFoam.dropInstaller()
            self.lookButton.hide()
            self.startButton.setEnabled(False)
            self.state.setText(
                translate("Fluid", "OpenFOAM {} is installed and found.").format(
                    found[0]["Version"]
                )
            )
            return
        reason = found[0].get("Reason", "") if found else ""
        self.state.setText(FluidOpenFoam.lookedText(reason))
        self.offerStandIn(reason)
        self.lookButton.show()
        self.startButton.setText(translate("Fluid", "Start the Installer Again"))
        self.startButton.setEnabled(True)

    def offerStandIn(self, reason):
        self.standIn = FluidOpenFoam.standInFolder(reason)
        if self.standIn:
            self.state.setText(reason)
        self.standInButton.setVisible(bool(self.standIn))

    def onStandIn(self):
        kept, _write, why = FluidOpenFoam.standInPlan(self.standIn)
        if why:
            self.state.setText(why)
            return
        asked = QtWidgets.QMessageBox.question(
            self,
            translate("Fluid", "Use OpenFOAM on One Processor"),
            FluidOpenFoam.standInQuestion(self.standIn),
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No,
        )
        if asked != QtWidgets.QMessageBox.Yes:
            return
        failed = FluidOpenFoam.useStandIn(self.standIn)
        if failed:
            self.state.setText(failed)
            return
        self.log.show()
        self.log.appendPlainText(
            translate(
                "Fluid",
                "Copied libPstream.dll-dummy over libPstream.dll in {}; "
                "the library it replaced is kept as {}.",
            ).format(self.standIn, kept)
        )
        self.standInButton.hide()
        self.lookAgain()

    # Linux: the conda installer's output

    def onOutput(self):
        text = bytes(self.process.readAllStandardOutput()).decode("utf-8", "replace")
        if "DONE" in text.splitlines():
            self.succeeded = True
        # the installer redraws its progress with carriage returns
        for line in text.replace("\r", "\n").splitlines():
            if line.strip():
                self.log.appendPlainText(line.rstrip())

    def onFinished(self, *_args):
        self.onOutput()
        self.closeButton.setText(translate("Fluid", "Close"))
        if self.succeeded:
            if FluidOpenFoam.fixParallel():
                self.log.appendPlainText(
                    translate("Fluid", "Mended the package's parallel layer (lib/sys-mpich).")
                )
            FluidApp.refreshBackends()
            found = [b for b in FluidApp.getBackends() if b["Name"] == "OpenFOAM"]
            if found and found[0]["Available"]:
                self.state.setText(
                    translate("Fluid", "OpenFOAM {} is installed and found.").format(
                        found[0]["Version"]
                    )
                )
            else:
                self.state.setText(
                    translate("Fluid", "Installed, but not found: {}").format(
                        found[0]["Reason"] if found else ""
                    )
                )
        else:
            self.state.setText(
                translate("Fluid", "The download did not finish. What it printed is above.")
            )
            self.startButton.setEnabled(True)
        self.process = None

    def reject(self):
        if self.process is not None:
            self.process.finished.disconnect(self.onFinished)
            self.process.kill()
            self.process.waitForFinished(3000)
            self.process = None
        if self.reply is not None:
            # a cancelled download leaves nothing behind
            reply, self.reply = self.reply, None
            reply.finished.disconnect(self.onDownloaded)
            reply.abort()
            reply.deleteLater()
            self.part.close()
            self.part.remove()
            self.part = None
        if self.installer is not None:
            # the installer runs on: only the watch on it stops
            self.installer.stop()
            self.installer = None
        super().reject()


Gui.addCommand("Fluid_CreateStudy", CommandCreateStudy())
Gui.addCommand("Fluid_AddFluid", CommandAddFluid())
Gui.addCommand("Fluid_AddBody", CommandAddBody())
Gui.addCommand("Fluid_AddInlet", CommandAddInlet())
Gui.addCommand("Fluid_AddOutlet", CommandAddOutlet())
Gui.addCommand("Fluid_AddMovingWall", CommandAddMovingWall())
Gui.addCommand("Fluid_AddTurningRegion", CommandAddTurningRegion())
Gui.addCommand("Fluid_AddFreeStream", CommandAddFreeStream())
Gui.addCommand("Fluid_AddSlide", CommandAddSlide())
Gui.addCommand("Fluid_AddForceMonitor", CommandAddForceMonitor())
Gui.addCommand("Fluid_AddTorqueMonitor", CommandAddTorqueMonitor())
Gui.addCommand("Fluid_LoadToAssembly", CommandLoadToAssembly())
Gui.addCommand("Fluid_AddMonitor", CommandAddMonitor())
Gui.addCommand("Fluid_AddPressureMonitor", CommandAddPressureMonitor())
Gui.addCommand("Fluid_AddTemperatureMonitor", CommandAddTemperatureMonitor())
Gui.addCommand("Fluid_AddHeatedWall", CommandAddHeatedWall())
Gui.addCommand("Fluid_AddSolidPart", CommandAddSolidPart())
Gui.addCommand("Fluid_Mechanism", CommandMechanism())
Gui.addCommand("Fluid_RunStudy", CommandRunStudy())
