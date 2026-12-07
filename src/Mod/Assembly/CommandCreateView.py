# SPDX-License-Identifier: LGPL-2.1-or-later
# /**************************************************************************
#                                                                           *
#    Copyright (c) 2023 Ondsel <development@ondsel.com>                     *
#                                                                           *
#    This file is part of FreeCAD.                                          *
#                                                                           *
#    FreeCAD is free software: you can redistribute it and/or modify it     *
#    under the terms of the GNU Lesser General Public License as            *
#    published by the Free Software Foundation, either version 2.1 of the   *
#    License, or (at your option) any later version.                        *
#                                                                           *
#    FreeCAD is distributed in the hope that it will be useful, but         *
#    WITHOUT ANY WARRANTY; without even the implied warranty of             *
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU       *
#    Lesser General Public License for more details.                        *
#                                                                           *
#    You should have received a copy of the GNU Lesser General Public       *
#    License along with FreeCAD. If not, see                                *
#    <https://www.gnu.org/licenses/>.                                       *
#                                                                           *
# **************************************************************************/

import math
import re
import os
import FreeCAD as App

from pivy import coin
from Part import LineSegment, Compound, Precision

from PySide.QtCore import QT_TRANSLATE_NOOP

# Not upstream: the task panel's base class is QtCore.QObject, so the module
# imports without a GUI too (an upstream file's proxies restore from it)
from PySide import QtCore

if App.GuiUp:
    import FreeCADGui as Gui
    from PySide import QtCore, QtGui, QtWidgets
    from PySide.QtWidgets import QPushButton, QMenu

import UtilsAssembly
import Preferences

__title__ = "Assembly Command Create Exploded View"
__author__ = "Ondsel"
__url__ = "https://www.freecad.org"


class CommandCreateView:
    def __init__(self):
        pass

    def GetResources(self):
        return {
            "Pixmap": "Assembly_ExplodedView",
            "MenuText": QT_TRANSLATE_NOOP("Assembly_CreateView", "Exploded View"),
            "Accel": "E",
            "ToolTip": QT_TRANSLATE_NOOP(
                "Assembly_CreateView",
                "Creates an exploded view of the current assembly",
            ),
            "CmdType": "ForEdit",
        }

    def IsActive(self):
        return (
            UtilsAssembly.isAssemblyCommandActive()
            and UtilsAssembly.assembly_has_at_least_n_parts(2)
        )

    def Activated(self):
        assembly = UtilsAssembly.activeAssembly()
        if not assembly:
            return

        Gui.addModule("CommandCreateView")  # NOLINT
        Gui.doCommand("panel = CommandCreateView.TaskAssemblyCreateView()")
        self.panel = Gui.doCommandEval("panel")
        Gui.doCommandGui("dialog = Gui.Control.showDialog(panel)")
        dialog = Gui.doCommandEval("dialog")
        if dialog is not None:
            dialog.setAutoCloseOnDeletedDocument(True)
            dialog.setDocumentName(App.ActiveDocument.Name)


######### Exploded View Object ###########
class ExplodedView:
    def __init__(self, expView):
        expView.Proxy = self
        # Not upstream: the C++ exploded view (Assembly::ExplodedViewPython)
        # has its group
        if not expView.isDerivedFrom("Assembly::ExplodedView"):
            expView.addExtension("App::GroupExtensionPython")

        self.stepsChangedCallback = None

    def onDocumentRestored(self, expView):
        self.migrationScript(expView)

    def migrationScript(self, expView):
        if hasattr(expView, "Moves"):
            expView.addExtension("App::GroupExtensionPython")
            expView.Group = expView.Moves
            expView.removeProperty("Moves")

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def onChanged(self, viewObj, prop):
        if prop == "Group" and hasattr(self, "stepsChangedCallback"):
            if self.stepsChangedCallback is not None:
                self.stepsChangedCallback()

    def setMovesChangedCallback(self, callback):
        self.stepsChangedCallback = callback

    def gltfLines(self, expView):
        """Not upstream: the steps' trails as they are on show, for the glTF
        export of an Animation (freecad.animationgltf): a step's Trail is
        its segments' ends in pairs, in the document's frame, in the steps'
        line colour (docs/AssemblyExplode.md sec 4)"""
        packed = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly").GetUnsigned(
            "StepLineColor", 0xCC333300
        )
        color = tuple(((packed >> shift) & 0xFF) / 255.0 for shift in (24, 16, 8))
        out = []
        for step in expView.Group:
            points = list(getattr(step, "Trail", []))
            segments = [(points[i], points[i + 1]) for i in range(0, len(points) - 1, 2)]
            out.append((step.Label, color, segments))
        return out

    def execute(self, fp):
        """Do something when doing a recomputation, this method is mandatory"""
        # App.Console.PrintMessage("Recompute Python Box feature\n")
        pass

    def applyMoves(self, viewObj, com=None, size=None):
        # Not upstream: the C++ view calculates (Assembly::ExplodedView), from
        # where the parts are now, with the assembly's center and size of its
        # own; the panel's com and size are for the Python steps below
        if viewObj.isDerivedFrom("Assembly::ExplodedView"):
            moves, trails = viewObj.explodedAt(None, True)
            return _writeExplosion(viewObj.getSteps(), moves, trails)

        positions = []  # [[p1start, p1end], [p2start, p2end], ...]
        if com is None:
            com, size = UtilsAssembly.getComAndSize(self.getAssembly(viewObj))
        for move in viewObj.Group:
            positions = positions + move.Proxy.applyStep(move, com, size)

        return positions

    def explodeTemporarily(self, viewObj):
        # Not upstream: shown as an Animation plays, not an edit
        if viewObj.isDerivedFrom("Assembly::ExplodedView"):
            viewObj.pose()
            return
        self.initialPlcs = UtilsAssembly.saveAssemblyPartsPlacements(self.getAssembly(viewObj))
        self.applyMoves(viewObj)
        for move in viewObj.Group:
            move.Visibility = True

    def getAssembly(self, viewObj):
        for obj in viewObj.InList:
            if obj.isDerivedFrom("Assembly::AssemblyObject"):
                return obj
        return None

    def _createSafeLine(self, start, end):
        """Creates a LineSegment shape only if points are not coincident."""
        from Part import Precision

        if (start - end).Length > Precision.confusion():
            return LineSegment(start, end).toShape()
        return None

    def saveAssemblyAndExplode(self, viewObj):
        self.initialPlcs = UtilsAssembly.saveAssemblyPartsPlacements(self.getAssembly(viewObj))

        self.positions = self.applyMoves(viewObj)

        lines = []

        for startPos, endPos in self.positions:
            line = self._createSafeLine(startPos, endPos)
            if line:
                lines.append(line)
        if lines:
            return Compound(lines)

        return None

    def restoreAssembly(self, viewObj):
        if viewObj.isDerivedFrom("Assembly::ExplodedView"):
            viewObj.unpose()
            return
        if self.initialPlcs is None:
            return

        UtilsAssembly.restoreAssemblyPartsPlacements(self.getAssembly(viewObj), self.initialPlcs)

        for move in viewObj.Group:
            move.Visibility = False

    def _calculateExplodedPlacements(self, viewObj):
        """
        Internal helper to calculate final placements for an exploded view without
        applying them.
        Returns:
            - A dictionary mapping {part_object: final_placement}.
            - A list of [start_pos, end_pos] for explosion lines.
        """
        # Not upstream: the C++ view calculates
        if viewObj.isDerivedFrom("Assembly::ExplodedView"):
            moves, trails = viewObj.explodedAt()
            return dict(moves), [[a, b] for _step, a, b in trails]

        final_placements = {}
        line_positions = []
        factor = 1

        assembly = self.getAssembly(viewObj)
        # Get a snapshot of the assembly's current, un-exploded state
        calculated_placements = UtilsAssembly.saveAssemblyPartsPlacements(assembly)

        com, size = UtilsAssembly.getComAndSize(assembly)

        for move in viewObj.Group:
            if not UtilsAssembly.isRefValid(move.References, 1):
                continue

            if move.MoveType == "Radial":
                distance = move.MovementTransform.Base.Length
                factor = 4 * distance / size

            subs = move.References[1]
            for sub in subs:
                ref = [move.References[0], [sub]]
                obj = UtilsAssembly.getObject(ref)
                if not obj or not hasattr(obj, "Placement"):
                    continue

                # Use the placement from our calculation dictionary, which tracks
                # changes from previous steps.
                current_placement = calculated_placements.get(obj.Name, obj.Placement)

                # The part's shape is already placed, so its BBox.Center is the
                # correct global starting position for the explosion line.
                start_pos = obj.Shape.BoundBox.Center

                if move.MoveType == "Radial":
                    obj_com, obj_size = UtilsAssembly.getComAndSize(obj)
                    init_vec = obj_com - com
                    new_base = current_placement.Base + init_vec * factor
                    new_placement = App.Placement(new_base, current_placement.Rotation)
                else:
                    new_placement = move.MovementTransform * current_placement

                # Store the newly calculated placement for this part
                calculated_placements[obj.Name] = new_placement
                final_placements[obj] = new_placement

                # To find the end_pos, calculate the transformation that takes the part
                # from its current_placement to its new_placement...
                delta_transform = new_placement * current_placement.inverse()
                # ...and apply that same transformation to the start_pos.
                end_pos = delta_transform.multVec(start_pos)
                line_positions.append([start_pos, end_pos])

        return final_placements, line_positions

    def getExplodedShape(self, viewObj):
        """
        Generates a compound shape of the exploded assembly in memory
        without modifying the document. Returns a single Part.Compound.
        """
        # Not upstream: the C++ view makes it, its trails named
        if viewObj.isDerivedFrom("Assembly::ExplodedView"):
            shape = viewObj.getExplodedShape()
            return None if shape.isNull() else shape
        final_placements, line_positions = self._calculateExplodedPlacements(viewObj)

        exploded_shapes = []

        # We need to include ALL parts of the assembly, not just the moved ones.
        assembly = self.getAssembly(viewObj)
        all_parts = UtilsAssembly.getMovablePartsWithin(assembly, True)
        visible_parts = [
            part for part in all_parts if hasattr(part, "Visibility") and part.Visibility
        ]

        for part in visible_parts:
            # Get the shape. It's crucial to use .copy()
            shape_copy = part.Shape.copy()

            # If the part was moved, use its calculated final placement.
            # Otherwise, use its current placement from the document.
            final_plc = final_placements.get(part, part.Placement)

            shape_copy.Placement = final_plc
            exploded_shapes.append(shape_copy)

        # Add shapes for the explosion lines
        for start_pos, end_pos in line_positions:
            line = self._createSafeLine(start_pos, end_pos)
            if line:
                exploded_shapes.append(line)

        if exploded_shapes:
            return Compound(exploded_shapes)

        return None


class ViewProviderExplodedView:
    def __init__(self, vobj):
        """Set this object to the proxy object of the actual view provider"""
        vobj.Proxy = self

    def attach(self, vobj):
        """Setup the scene sub-graph of the view provider, this method is mandatory"""
        self.app_obj = vobj.Object

        self.display_mode = coin.SoType.fromName("SoFCSelection").createInstance()

        vobj.addDisplayMode(self.display_mode, "Wireframe")

    def updateData(self, joint, prop):
        """If a property of the handled feature has changed we have the chance to handle this here"""
        # joint is the handled feature, prop is the name of the property that has changed
        pass

    def getDisplayModes(self, obj):
        """Return a list of display modes."""
        return ["Wireframe"]

    def getDefaultDisplayMode(self):
        """Return the name of the default display mode. It must be defined in getDisplayModes."""
        return "Wireframe"

    def onChanged(self, vp, prop):
        """Here we can do something when a single property got changed"""
        # App.Console.PrintMessage("Change property: " + str(prop) + "\n")
        pass

    def getIcon(self):
        return ":/icons/Assembly_ExplodedView.svg"

    def dumps(self):
        """When saving the document this object gets stored using Python's json module.\
                Since we have some un-serializable parts here -- the Coin stuff -- we must define this method\
                to return a tuple of all serializable objects or None."""
        return None

    def loads(self, state):
        """When restoring the serialized object from document we have the chance to set some internals here.\
                Since no data were serialized nothing needs to be done here."""
        return None

    def claimChildren(self):
        return self.app_obj.Group

    def doubleClicked(self, vobj):
        task = Gui.Control.activeTaskDialog()
        if task:
            task.reject()

        assembly = vobj.Object.Proxy.getAssembly(vobj.Object)

        if assembly is None:
            return False

        if UtilsAssembly.activeAssembly() != assembly:
            Gui.ActiveDocument.setEdit(assembly)

        panel = TaskAssemblyCreateView(vobj.Object)
        dialog = Gui.Control.showDialog(panel)
        if dialog is not None:
            dialog.setAutoCloseOnDeletedDocument(True)
            dialog.setDocumentName(App.ActiveDocument.Name)

        return True

    def setupContextMenu(self, vobj, menu):
        # Not upstream: play the explode in an Animation
        explodedView = vobj.Object
        if not explodedView.isDerivedFrom("Assembly::ExplodedView"):
            return
        action = menu.addAction(App.Qt.translate("Assembly", "Animate"))
        action.setToolTip(
            App.Qt.translate(
                "Assembly",
                "Make an animation playing this exploded view, a second a step;\n"
                "a strip of it in reverse assembles",
            )
        )
        action.triggered.connect(lambda: self._animate(explodedView))
        action = menu.addAction(App.Qt.translate("Assembly", "Drawing of each step"))
        action.setToolTip(
            App.Qt.translate(
                "Assembly",
                "Make a TechDraw page with a view of each step of this exploded view,\n"
                "its trails dashed",
            )
        )
        action.triggered.connect(lambda: self._stepDrawings(explodedView))
        if drawingsOf(explodedView):
            action = menu.addAction(App.Qt.translate("Assembly", "Number parts in drawings"))
            action.setToolTip(
                App.Qt.translate(
                    "Assembly",
                    "A balloon on each part in the drawings of this exploded view,\n"
                    "its number in the bill of materials; again, brings them up to date",
                )
            )
            action.triggered.connect(lambda: self._balloons(explodedView))

    def _animate(self, explodedView):
        Gui.addModule("CommandCreateView")
        Gui.ActiveDocument.openCommand("Animate Exploded View")
        Gui.doCommand(
            f'anim = CommandCreateView.makeExplodeAnimation(App.ActiveDocument.getObject("{explodedView.Name}"))'
        )
        Gui.ActiveDocument.commitCommand()
        anim = Gui.doCommandEval("anim")
        # Active, with the timeline raised
        Gui.ActiveDocument.setEdit(anim)

    def _balloons(self, explodedView):
        Gui.addModule("CommandCreateView")
        for drawing in drawingsOf(explodedView):
            Gui.doCommand(
                "CommandCreateView.addBomBalloons("
                f'App.ActiveDocument.getObject("{drawing.Name}"))'
            )

    def _stepDrawings(self, explodedView):
        Gui.addModule("CommandCreateView")
        Gui.ActiveDocument.openCommand("Drawing of Each Step")
        Gui.doCommand(
            "page = CommandCreateView.makeStepDrawings("
            f'App.ActiveDocument.getObject("{explodedView.Name}"))'
        )
        Gui.ActiveDocument.commitCommand()
        page = Gui.doCommandEval("page")
        page.ViewObject.show()

    def onDelete(self, vobj, subelements):
        for obj in self.claimChildren():
            obj.Document.removeObject(obj.Name)
        return True


######### Exploded View Move #########
ExplodedViewStepTypes = [
    "Normal",
    "Radial",
]

# SoTransformDragger stores its position in an SbVec3f.
SINGLE_PRECISION_EPSILON = 2**-23


def setMovementDistance(move, distance, direction=None):
    """Set a move's translation length while preserving its direction and rotation."""
    transform = App.Placement(move.MovementTransform)
    base = transform.Base

    if base.Length > 0:
        direction = App.Vector(base)
    elif direction is not None and direction.Length > 0:
        direction = App.Vector(direction)
    elif move.MoveType == "Radial":
        # Radial moves only use the vector length, not its direction.
        direction = App.Vector(1, 0, 0)
    else:
        return None

    direction.normalize()
    transform.Base = direction * max(0.0, distance)
    move.MovementTransform = transform
    return direction


def movementEditMode(move):
    if move.MoveType == "Radial":
        return "Distance"
    if isPureRotationMovement(move.MovementTransform):
        return "Angle"
    return "Distance"


def movementLabel(move):
    """Return a translated label describing a newly created move."""
    if move.MoveType == "Radial":
        return QtWidgets.QApplication.translate("Assembly", "Radial Translation")

    transform = move.MovementTransform
    if isPureRotationMovement(transform):
        movement = QtWidgets.QApplication.translate("Assembly", "Rotation")
        vector = App.Vector(transform.Rotation.Axis)
    else:
        movement = QtWidgets.QApplication.translate("Assembly", "Translation")
        vector = App.Vector(transform.Base)

    tolerance = max(
        Precision.confusion(),
        4 * SINGLE_PRECISION_EPSILON * vector.Length,
    )
    axes = "".join(
        axis
        for axis, component in zip("XYZ", (vector.x, vector.y, vector.z))
        if abs(component) > tolerance
    )
    return movement + axes


def isPureRotationMovement(transform):
    """Return True when a placement is a rotation without translation along its axis."""
    rotation = transform.Rotation
    if rotation.Angle <= Precision.angular():
        return False

    axis = App.Vector(rotation.Axis)
    if axis.Length <= Precision.confusion():
        return False
    axis.normalize()

    # A pure rotation around an arbitrary center usually has a non-zero Base
    # term (center - R * center). The meaningful test is whether the transform
    # also translates along the rotation axis. If it does, it is a screw/mixed
    # movement, so the distance editor is more appropriate.
    translation = App.Vector(transform.Base)
    return abs(translation.dot(axis)) <= Precision.confusion()


def draggerTranslationTolerance(initialPlacement, currentPlacement):
    """Tolerance for translation noise from the dragger's single-precision position."""
    coordinateScale = max(
        abs(initialPlacement.Base.x),
        abs(initialPlacement.Base.y),
        abs(initialPlacement.Base.z),
        abs(currentPlacement.Base.x),
        abs(currentPlacement.Base.y),
        abs(currentPlacement.Base.z),
        1.0,
    )
    return max(
        Precision.confusion(),
        4 * SINGLE_PRECISION_EPSILON * coordinateScale,
    )


def rotationCenterFromTransform(transform):
    """Return a point on the axis of a rotation transform."""
    angle = transform.Rotation.Angle
    if angle <= Precision.angular():
        return App.Vector()

    axis = App.Vector(transform.Rotation.Axis)
    axis.normalize()
    translation = App.Vector(transform.Base)
    perpendicular = translation - axis * translation.dot(axis)
    cotangent = 1.0 / math.tan(angle / 2.0)
    return (perpendicular + axis.cross(perpendicular) * cotangent) * 0.5


def placementIsIdentity(transform):
    return (
        transform.Base.Length <= Precision.confusion()
        and transform.Rotation.Angle <= Precision.angular()
    )


def moveObjectsAndReferences(move):
    if not hasattr(move, "References"):
        return [], []
    if not UtilsAssembly.isRefValid(move.References, 1):
        return [], []

    objs = []
    refs = []
    for sub in move.References[1]:
        ref = [move.References[0], [sub]]
        obj = UtilsAssembly.getObject(ref)
        if obj is None or not hasattr(obj, "Placement"):
            continue
        objs.append(obj)
        refs.append(ref)
    return objs, refs


def setMovementAngle(move, angle):
    """Set a move's rotation angle while preserving its axis and center."""
    transform = App.Placement(move.MovementTransform)
    if not isPureRotationMovement(transform):
        return False

    axis = App.Vector(transform.Rotation.Axis)
    if axis.Length <= Precision.confusion():
        return False
    axis.normalize()

    center = rotationCenterFromTransform(transform)
    rotation = App.Rotation(axis, angle)
    pivot = App.Placement(center, App.Rotation())
    move.MovementTransform = App.Placement(center, rotation) * pivot.inverse()
    return True


class ExplodedViewStep:
    def __init__(self, evStep, type_index=0):
        evStep.Proxy = self

        self.createProperties(evStep)

        # Not upstream: the C++ step (Assembly::ExplodedViewStepPython) has
        # the list
        if not evStep.isDerivedFrom("Assembly::ExplodedViewStep"):
            evStep.MoveType = ExplodedViewStepTypes  # sets the list
        evStep.MoveType = ExplodedViewStepTypes[type_index]  # set the initial value

    def onDocumentRestored(self, evStep):
        self.createProperties(evStep)

    def createProperties(self, evStep):
        self.migrationScript(evStep)

        if not hasattr(evStep, "References"):
            evStep.addProperty(
                "App::PropertyXLinkSubHidden",
                "References",
                "Exploded Move",
                QT_TRANSLATE_NOOP("App::Property", "The objects moved by the move"),
                locked=True,
            )

        if not hasattr(evStep, "MovementTransform"):
            evStep.addProperty(
                "App::PropertyPlacement",
                "MovementTransform",
                "Exploded Move",
                QT_TRANSLATE_NOOP(
                    "App::Property",
                    "This is the movement of the move. The end placement is the result of the start placement * this placement.",
                ),
                locked=True,
            )

        if not hasattr(evStep, "MoveType"):
            evStep.addProperty(
                "App::PropertyEnumeration",
                "MoveType",
                "Exploded Move",
                QT_TRANSLATE_NOOP("App::Property", "The type of the move"),
                locked=True,
            )

    def migrationScript(self, evStep):
        if hasattr(evStep, "Parts"):
            objNames = evStep.ObjNames
            parts = evStep.Parts

            evStep.removeProperty("ObjNames")
            evStep.removeProperty("Parts")

            evStep.addProperty(
                "App::PropertyXLinkSubHidden",
                "References",
                "Exploded Move",
                QT_TRANSLATE_NOOP("App::Property", "The objects moved by the move"),
                locked=True,
            )

            rootObj = None
            paths = []

            for objName, part in zip(objNames, parts):
                # now we need to get the 'selection-root-obj' and the global path
                obj = UtilsAssembly.getObjectInPart(objName, part)
                rootObj, path = UtilsAssembly.getRootPath(obj, part)
                if rootObj is None:
                    continue
                paths.append(path)
                # Note: all the parts should have the same rootObj.

            evStep.References = [rootObj, paths]

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def onChanged(self, evStep, prop):
        """Do something when a property has changed"""
        pass

    def execute(self, fp):
        """Do something when doing a recomputation, this method is mandatory"""
        # App.Console.PrintMessage("Recompute Python Box feature\n")
        pass

    def applyStep(self, move, com=App.Vector(), size=100):
        if not UtilsAssembly.isRefValid(move.References, 1):
            return

        # Not upstream: the C++ step calculates (Assembly::ExplodedViewStep)
        if move.isDerivedFrom("Assembly::ExplodedViewStep"):
            moves, trails = move.explodeFrom(com, size, 1.0, True)
            return _writeExplosion([move], moves, [(0, a, b, path) for a, b, path in trails])

        positions = []
        if move.MoveType == "Radial":
            distance = move.MovementTransform.Base.Length
            factor = 4 * distance / size

        subs = move.References[1]
        for sub in subs:
            ref = [move.References[0], [sub]]
            obj = UtilsAssembly.getObject(ref)
            if not obj:
                continue

            if move.ViewObject:
                startPos = UtilsAssembly.getCenterOfBoundingBox([obj], [ref])

            if move.MoveType == "Radial":
                objCom, objSize = UtilsAssembly.getComAndSize(obj)
                init_vec = objCom - com
                obj.Placement.Base = obj.Placement.Base + init_vec * factor
            else:
                obj.Placement = move.MovementTransform * obj.Placement

            if move.ViewObject:
                endPos = UtilsAssembly.getCenterOfBoundingBox([obj], [ref])
                positions.append([startPos, endPos])
            obj.purgeTouched()

        if move.ViewObject:
            move.ViewObject.Proxy.redrawLines(move, positions)

        return positions


def makeExplodeAnimation(explodedView, secondsPerStep=1.0):
    """Not upstream: an Animation playing `explodedView`'s explode -- an Explode
    track from 0 to the count of its steps, a step each `secondsPerStep`,
    linear (docs/AssemblyExplode.md sec 4). A strip of it in Reverse
    assembles."""
    doc = explodedView.Document
    steps = len(explodedView.getSteps())
    anim = doc.addObject("App::Animation", "ExplodeAnimation")
    anim.Label = explodedView.Label + " animation"
    path = "Explode:" + explodedView.Name
    anim.addKey(path, 0.0, 0.0, interp="Linear")
    anim.addKey(path, max(steps, 1) * secondsPerStep, float(steps), interp="Linear")
    return anim


def trailPolylines(segments):
    """Not upstream: segments [(a, b), ...] joined where one ends at the next's
    start, as point lists"""
    polylines = []
    for a, b in segments:
        if polylines and polylines[-1][-1].isEqual(a, 1e-9):
            polylines[-1].append(b)
        else:
            polylines.append([a, b])
    return polylines


def _defaultTemplate():
    """TechDraw's default template: the user's, else A4 landscape"""
    import os

    pref = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Files")
    path = pref.GetString("TemplateFile", "")
    if path and os.path.isfile(path):
        return path
    return os.path.join(App.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_LandscapeTD.svg")


def makeStepDrawings(explodedView, page=None, direction=None, xdirection=None):
    """Not upstream: a TechDraw page with a view of each step of
    `explodedView` (docs/AssemblyExplode.md sec 8): step k drawn at the end of
    step k, through an Assembly::ExplodedViewAt, its trails dashed, captioned
    with the step's label; laid out in a grid above the title block, all at
    one scale. A new page on TechDraw's default template unless `page` is
    given. Returns the page."""
    import math

    import TechDraw  # noqa: F401 -- the page's types

    doc = explodedView.Document
    steps = explodedView.getSteps()
    if not steps:
        raise ValueError("the exploded view has no steps")
    if direction is None:
        direction = App.Vector(1, -1, 1)
        xdirection = App.Vector(1, 1, 0)
    if xdirection is None:
        xdirection = App.Vector(1, 0, 0)
    if page is None:
        page = doc.addObject("TechDraw::DrawPage", "ExplodedSteps")
        page.Label = explodedView.Label + " steps"
        template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = _defaultTemplate()
        page.Template = template
    width, height = page.PageWidth, page.PageHeight
    # The area above the title block and inside the frame
    left, right, top, bottom = 20.0, width - 20.0, height - 20.0, 70.0
    # Each step's outline as the view projects it, the largest of them: a
    # step's shape is not the end's (a turn half open stands taller)
    xd = App.Vector(xdirection)
    zd = App.Vector(direction)
    zd.normalize()
    xd = xd - zd * xd.dot(zd)
    xd.normalize()
    yd = zd.cross(xd)
    outlineW = outlineH = 1e-6
    for k in range(len(steps)):
        points = [
            p for e in explodedView.getExplodedShape(k + 1).Edges for p in e.discretize(12)
        ]
        if points:
            xs = [p.dot(xd) for p in points]
            ys = [p.dot(yd) for p in points]
            outlineW = max(outlineW, max(xs) - min(xs))
            outlineH = max(outlineH, max(ys) - min(ys))
    # Room round a view for its balloons (a ring a balloon out,
    # docs/AssemblyExplode.md sec 9), and under it for its caption
    margin, captionH = 18.0, 10.0
    best = None
    for cols in range(1, len(steps) + 1):
        rows = int(math.ceil(len(steps) / cols))
        cellW, cellH = (right - left) / cols, (top - bottom) / rows
        fit = min(
            (cellW - 2 * margin) / outlineW, (cellH - 2 * margin - captionH) / outlineH
        )
        if best is None or fit > best[0]:
            best = (fit, cols, cellW, cellH)
    fit, cols, cellW, cellH = best
    # The fit to two figures, down: a scale to write, without the half a
    # standard scale (1, 2, 5 times a power of ten) can throw away
    scale = fit
    if fit > 0:
        power = 10.0 ** (math.floor(math.log10(fit)) - 1)
        scale = math.floor(fit / power * (1 + 1e-9)) * power
    group = doc.addObject("App::DocumentObjectGroup", "ExplodedStepViews")
    group.Label = explodedView.Label + " at each step"
    for k, step in enumerate(steps):
        row, col = divmod(k, cols)
        x = left + (col + 0.5) * cellW
        y = top - (row + 0.5) * cellH + captionH / 2
        at = doc.addObject("Assembly::ExplodedViewAt", "ExplodedViewAt")
        at.View = explodedView
        at.Progress = k + 1
        at.Label = "%s at %d" % (explodedView.Label, k + 1)
        group.addObject(at)
        view = doc.addObject("TechDraw::DrawViewPart", "StepView")
        view.Label = "Step %d" % (k + 1)
        page.addView(view)
        view.Source = [at]
        view.Direction = direction
        view.XDirection = xdirection
        view.ScaleType = "Custom"
        view.Scale = scale
        view.X, view.Y = x, y
        caption = doc.addObject("TechDraw::DrawViewAnnotation", "StepCaption")
        page.addView(caption)
        caption.Text = ["%d. %s" % (k + 1, step.Label)]
        # Under the ring of balloons
        caption.X, caption.Y = x, y - outlineH * scale / 2 - margin - captionH / 2
    doc.recompute()
    return page


def explodedViewOf(drawing):
    """Not upstream: the exploded view a TechDraw view draws, through an
    Assembly::ExplodedViewAt or directly; None if it draws none"""
    for source in getattr(drawing, "Source", []):
        if source.isDerivedFrom("Assembly::ExplodedView"):
            return source
        if source.isDerivedFrom("Assembly::ExplodedViewAt") and source.View:
            return source.View
    return None


def drawingsOf(explodedView):
    """Not upstream: the TechDraw views that draw `explodedView`"""
    return [
        o
        for o in explodedView.Document.Objects
        if o.isDerivedFrom("TechDraw::DrawViewPart") and explodedViewOf(o) == explodedView
    ]


def assemblyBom(assembly):
    """Not upstream: the assembly's bill of materials, made if it has none"""
    group = UtilsAssembly.getBomGroup(assembly)
    for obj in group.Group:
        if obj.isDerivedFrom("Assembly::BomObject"):
            return obj
    # Made as the Bill of Materials command makes it: its columns
    # (CommandCreateBom.ColumnNames, a module that needs the GUI), so a link
    # is counted in its part's row, and its preferences
    pref = Preferences.preferences()
    bom = group.newObject("Assembly::BomObject", "Bill of Materials")
    bom.columnsNames = ["Index", "Name", "Description", "File Name", "Quantity"]
    bom.onlyParts = pref.GetBool("BOMOnlyParts", False)
    bom.detailParts = pref.GetBool("BOMDetailParts", True)
    bom.detailSubAssemblies = pref.GetBool("BOMDetailSubAssemblies", True)
    return bom


def addBomBalloons(drawing, bom=None):
    """Not upstream: a balloon on each part a TechDraw view of an exploded view
    shows, its number in `bom` (the view's Bom, else the assembly's, made if
    none), on the longest piece of the part the drawing shows
    (docs/AssemblyExplode.md sec 9). TechDraw's Import Edge Labels makes them:
    run again, they move with their parts, keep a number you wrote, and go
    with a part gone. Needs the GUI. Returns the balloons."""
    import FreeCADGui as Gui

    explodedView = explodedViewOf(drawing)
    if explodedView is None:
        raise ValueError("%s draws no exploded view" % drawing.Label)
    if bom is None:
        bom = explodedView.Bom or assemblyBom(explodedView.getAssembly())
    if explodedView.Bom != bom:
        explodedView.Bom = bom
    bom.recompute()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(drawing)
    Gui.runCommand("TechDraw_ImportEdgeLabels")
    Gui.Selection.clearSelection()
    return [
        o
        for o in drawing.Document.Objects
        if o.isDerivedFrom("TechDraw::DrawEdgeLabel") and o.SourceView == drawing
    ]


def _subnameIn(assembly, obj):
    """The subname of `obj` from `assembly`, through the groups between;
    None if it is not in it"""
    path = []
    o = obj
    while o is not None and o != assembly:
        path.insert(0, o.Name)
        # A plain group's, else the Part's -- the assembly is one
        o = o.getParentGroup() or o.getParentGeoFeatureGroup()
    return ".".join(path) + "." if o is not None else None


def _extentAlong(box, way):
    """The length of a bounding box along the unit vector `way`"""
    return abs(way.x) * box.XLength + abs(way.y) * box.YLength + abs(way.z) * box.ZLength


def _overlap(a, b, tol):
    """Whether two bounding boxes share more than a touch"""
    return (
        min(a.XMax, b.XMax) - max(a.XMin, b.XMin) > tol
        and min(a.YMax, b.YMax) - max(a.YMin, b.YMin) > tol
        and min(a.ZMax, b.ZMax) - max(a.ZMin, b.ZMin) > tol
    )


def autoExplodeSteps(assembly, factor=1.5):
    """Not upstream: the steps auto explode makes of `assembly`'s joints
    (docs/AssemblyExplode.md sec 10), in the order to play them, as
    [(parts, move, label)], each move an App.Vector in the assembly's frame.

    The parts are the assembly's, an App::Part one part. From the grounded
    ones -- the largest part when none is grounded -- the joints are walked
    outwards. A part moves along its joint's axis (the Z of the joint's
    frame on the side of the part it is joined to), the way out of that
    part, by
    `factor` times its own size that way; the parts furthest out move
    first, and a part takes with it the parts outside it, moved already.
    Parts at one depth moving the same way move in one step. A part no joint
    reaches -- loose: nothing holds it, it holds nothing -- moves before
    them all, away from the middle of the parts the joints reach, by
    `factor` times its own size that way; up, at that middle. Where that way
    runs into another part's box, the clear axis of the assembly nearest it
    (up first); a part it starts in does not count, it comes out of that.
    With no joint at all the largest part stays and the others are loose."""
    import JointObject
    import Part

    # Not the element bindings the joints hold, kept in the assembly
    parts = [
        p
        for p in UtilsAssembly.getMovablePartsWithin(assembly, True)
        if not p.isDerivedFrom("Part::ElementBinding")
    ]
    if not parts:
        return []
    index = {p.Name: i for i, p in enumerate(parts)}
    boxes = {}
    for p in parts:
        try:
            box = Part.getShape(p).BoundBox
        except Exception:
            box = None
        # A shape not made yet has no box, not an endless one
        boxes[p.Name] = box if box is not None and box.isValid() else None
    inverse = assembly.getGlobalPlacement().inverse()
    joints = []  # (part1, part2, joint)
    grounded = []
    for joint in UtilsAssembly.getJointGroup(assembly).Group:
        if getattr(joint, "Suppressed", False):
            continue
        ground = getattr(joint, "ObjectToGround", None)
        if ground is not None:
            if ground.Name in index:
                grounded.append(ground)
            continue
        if not hasattr(joint, "JointType"):
            continue
        try:
            p1 = JointObject.sideMovingPart(joint, 1)
            p2 = JointObject.sideMovingPart(joint, 2)
        except Exception:
            continue
        if p1 is None or p2 is None or p1 == p2:
            continue
        if p1.Name in index and p2.Name in index:
            joints.append((p1, p2, joint))

    def volume(p):
        box = boxes[p.Name]
        return box.XLength * box.YLength * box.ZLength if box is not None else 0.0

    if not grounded:
        joined = [p for p in parts if any(p in (a, b) for a, b, _j in joints)]
        grounded = [max(joined or parts, key=lambda p: (volume(p), -index[p.Name]))]
    # Outwards from the ground: each part's depth and the joint it is reached by
    depth = {p.Name: 0 for p in grounded}
    reached = {}  # name: (inner part, joint, side of the part)
    front = sorted(grounded, key=lambda p: index[p.Name])
    while front:
        nextFront = []
        for inner in front:
            for a, b, joint in joints:
                for outer, side in ((b, 2), (a, 1)):
                    other = a if side == 2 else b
                    if other != inner or outer.Name in depth:
                        continue
                    depth[outer.Name] = depth[inner.Name] + 1
                    reached[outer.Name] = (inner, joint, side)
                    nextFront.append(outer)
        front = sorted(nextFront, key=lambda p: index[p.Name])

    def way(p):
        """The way `p` leaves the part it is joined to: the axis of the
        joint's frame on that part's side, pointing out of that part --
        from its middle to where the joint sits on it. A bolt through a lid
        has its middle below the lid's: the middles alone would send it in."""
        inner, joint, side = reached[p.Name]
        frame = inverse * JointObject.sideJcsGlobal(joint, 3 - side)
        axis = frame.Rotation.multVec(App.Vector(0, 0, 1))
        box, innerBox = boxes[p.Name], boxes[inner.Name]
        if innerBox is None:
            return axis
        tol = 1e-6 * max(innerBox.DiagonalLength, 1.0)
        out = axis.dot(frame.Base - innerBox.Center)
        if abs(out) <= tol and box is not None:
            # On the inner part's middle (a pin in a hole): the middles say
            out = axis.dot(box.Center - innerBox.Center)
        return -axis if out < -tol else axis

    def outside(p):
        """The parts reached through `p`, all the way out"""
        found = []
        for name, (inner, _j, _s) in reached.items():
            if inner == p:
                o = parts[index[name]]
                found.append(o)
                found.extend(outside(o))
        return found

    steps = []
    # Loose: away from the middle of what the joints hold together, first
    held = App.BoundBox()
    for name in depth:
        if boxes[name] is not None:
            held.add(boxes[name])
    toGlobal = inverse.Rotation.inverted()
    tol = 1e-6 * max(held.DiagonalLength, 1.0) if held.isValid() else 1e-6

    def clear(p, box, w):
        """Whether `box` goes `w` (the assembly's frame) without running into
        another part's box -- one it starts in aside"""
        shift = toGlobal.multVec(w * (factor * _extentAlong(box, w)))
        end = App.BoundBox(box)
        end.move(shift)
        swept = App.BoundBox(box)
        swept.add(end)
        for o in parts:
            other = boxes[o.Name]
            if o == p or other is None or _overlap(box, other, tol):
                continue
            if _overlap(swept, other, tol):
                return False
        return True

    axes = [App.Vector(0, 0, 1), App.Vector(0, 0, -1)] + [
        App.Vector(*v) for v in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))
    ]
    loose = []  # [way, [parts]]
    for p in parts:
        box = boxes[p.Name]
        if p.Name in depth or box is None or not held.isValid():
            continue
        w = inverse.Rotation.multVec(box.Center - held.Center)
        if w.Length <= tol:
            w = App.Vector(0, 0, 1)
        w.normalize()
        if not clear(p, box, w):
            # The clear axis nearest the way out, up first among equals
            order = sorted(range(len(axes)), key=lambda i: (-axes[i].dot(w), i))
            for i in order:
                if clear(p, box, axes[i]):
                    w = axes[i]
                    break
        for g in loose:
            if g[0].dot(w) > 1 - 1e-9:
                g[1].append(p)
                break
        else:
            loose.append([w, [p]])
    for w, group in loose:
        distance = factor * max(_extentAlong(boxes[p.Name], w) for p in group)
        labels = [p.Label for p in group]
        label = "Move " + ", ".join(labels[:3]) + (", ..." if len(labels) > 3 else "")
        steps.append((group, w * distance, label))
    moving = sorted(reached, key=lambda n: (-depth[n], index[n]))
    groups = []  # [depth, way, [parts]]
    for name in moving:
        p = parts[index[name]]
        w = way(p)
        for g in groups:
            if g[0] == depth[name] and g[1].dot(w) > 1 - 1e-9:
                g[2].append(p)
                break
        else:
            groups.append([depth[name], w, [p]])
    for _d, w, group in groups:
        distance = factor * max(
            (_extentAlong(boxes[p.Name], w) for p in group if boxes[p.Name] is not None),
            default=0.0,
        )
        if distance <= 0:
            continue
        taken = list(group)
        for p in group:
            for o in outside(p):
                if o not in taken:
                    taken.append(o)
        labels = [p.Label for p in group]
        label = "Move " + ", ".join(labels[:3]) + (", ..." if len(labels) > 3 else "")
        steps.append((taken, w * distance, label))
    return steps


def makeAutoExplode(assembly, explodedView=None, factor=1.5):
    """Not upstream: an exploded view of `assembly` made from its joints
    (autoExplodeSteps(), docs/AssemblyExplode.md sec 10): its steps added
    after those of `explodedView`, or of a new view. Returns the view."""
    if explodedView is None:
        group = UtilsAssembly.getViewGroup(assembly)
        explodedView = group.newObject("Assembly::ExplodedViewPython", "Exploded View")
        ExplodedView(explodedView)
        if App.GuiUp:
            ViewProviderExplodedView(explodedView.ViewObject)
    steps = list(explodedView.Group)
    for parts, move, label in autoExplodeSteps(assembly, factor):
        subs = [s for s in (_subnameIn(assembly, p) for p in parts) if s]
        if not subs:
            continue
        step = assembly.newObject("Assembly::ExplodedViewStepPython", "Move")
        ExplodedViewStep(step, 0)
        if App.GuiUp:
            ViewProviderExplodedViewStep(step.ViewObject)
        step.MovementTransform = App.Placement(move, App.Rotation())
        step.References = [assembly, subs]
        step.Label = label
        step.Visibility = False
        steps.append(step)
    explodedView.Group = steps
    return explodedView


def _unposeViews(assembly):
    group = UtilsAssembly.getViewGroup(assembly) if assembly else None
    for explodedView in group.Group if group else []:
        if explodedView.isDerivedFrom("Assembly::ExplodedView"):
            explodedView.unpose()


def _writeExplosion(steps, moves, trails):
    """Put the parts where `moves` say, as the panel's edit does, and give
    each of `steps` the trails it made (step, start, end, path), as
    segments for its view provider to draw.
    Returns the trails as upstream's applyMoves did: [[start, end], ...]"""
    for obj, placement in moves:
        obj.Placement = placement
        obj.purgeTouched()
    perStep = [[] for _ in steps]
    for step, _start, _end, path in trails:
        if 0 <= step < len(steps):
            # As segments: a turn's arc is several
            for a, b in zip(path, path[1:]):
                perStep[step] += [a, b]
    for step, points in zip(steps, perStep):
        if hasattr(step, "Trail"):
            step.Trail = points
    return [[start, end] for _step, start, end, _path in trails]


class ViewProviderExplodedViewStep:
    def __init__(self, vobj):
        """Set this object to the proxy object of the actual view provider"""
        vobj.Proxy = self

    def attach(self, vobj):
        """Setup the scene sub-graph of the view provider, this method is mandatory"""
        self.app_obj = vobj.Object

        pref = Preferences.preferences()

        self.line_thickness = pref.GetInt("StepLineThickness", 3)

        param_step_line_color = pref.GetUnsigned("StepLineColor", 0xCC333300)
        self.so_color = coin.SoBaseColor()
        self.so_color.rgb.setValue(UtilsAssembly.color_from_unsigned(param_step_line_color))

        self.draw_style = coin.SoDrawStyle()
        self.draw_style.style = coin.SoDrawStyle.LINES
        self.draw_style.lineWidth = self.line_thickness
        self.draw_style.linePattern = 0xF0F0  # Dashed line pattern

        # Create a separator to hold all dashed lines
        self.lineSetGroup = coin.SoSeparator()

        self.display_mode = coin.SoType.fromName("SoFCSelection").createInstance()
        self.display_mode.addChild(self.lineSetGroup)  # Add the group to the display mode
        vobj.addDisplayMode(self.display_mode, "Wireframe")

    def updateData(self, stepObj, prop):
        """If a property of the handled feature has changed we have the chance to handle this here"""
        # stepObj is the handled feature, prop is the name of the property that has changed
        # Not upstream: the C++ step keeps the trails it made
        if prop == "Trail" and hasattr(self, "lineSetGroup"):
            points = list(stepObj.Trail)
            self.drawPolylines(trailPolylines(list(zip(points[0::2], points[1::2]))))

    def drawPolylines(self, polylines):
        """Not upstream: each run of joined segments one line set, so a turn's
        arc is dashed end to end (the pattern starts again on each line set)"""
        self.lineSetGroup.removeAllChildren()
        for points in polylines:
            line = coin.SoLineSet()
            line.numVertices.setValue(len(points))
            coords = coin.SoCoordinate3()
            coords.point.setValues(0, points)
            sep = coin.SoSeparator()
            sep.addChild(self.draw_style)
            sep.addChild(self.so_color)
            sep.addChild(coords)
            sep.addChild(line)
            self.lineSetGroup.addChild(sep)

    def redrawLines(self, stepObj, positions):
        # Clear existing lines
        self.lineSetGroup.removeAllChildren()

        for startPos, endPos in positions:
            # Create the line
            line = coin.SoLineSet()
            line.numVertices.setValue(2)
            coords = coin.SoCoordinate3()
            coords.point.setValues(0, [startPos, endPos])

            # Create separator for this line to apply the style
            line_sep = coin.SoSeparator()
            line_sep.addChild(self.draw_style)
            line_sep.addChild(self.so_color)
            line_sep.addChild(coords)
            line_sep.addChild(line)

            # Add to the group
            self.lineSetGroup.addChild(line_sep)

    def getDisplayModes(self, obj):
        """Return a list of display modes."""
        modes = []
        modes.append("Wireframe")
        return modes

    def getDefaultDisplayMode(self):
        """Return the name of the default display mode. It must be defined in getDisplayModes."""
        return "Wireframe"

    def onChanged(self, vp, prop):
        """Here we can do something when a single property got changed"""
        # App.Console.PrintMessage("Change property: " + str(prop) + "\n")
        pass

    def getIcon(self):
        return ":/icons/button_add_all.svg"

    def dumps(self):
        """When saving the document this object gets stored using Python's json module.\
                Since we have some un-serializable parts here -- the Coin stuff -- we must define this method\
                to return a tuple of all serializable objects or None."""
        return None

    def loads(self, state):
        """When restoring the serialized object from document we have the chance to set some internals here.\
                Since no data were serialized nothing needs to be done here."""
        return None


class ExplodedViewSelGate:
    def __init__(self, assembly, viewObj):
        self.assembly = assembly
        self.viewObj = viewObj

    def allow(self, doc, obj, sub):
        comp, new_sub = UtilsAssembly.getComponentReference(self.assembly, obj, sub)
        if comp:
            # Objects within the assembly.
            return True

        if obj in self.viewObj.Group:
            # Enable selection of steps object
            return True

        return False


######### Create Exploded View Task ###########
class TaskAssemblyCreateView(QtCore.QObject, UtilsAssembly.TaskPanelLetGo):
    def __init__(self, viewObj=None):
        super().__init__()

        self.form = Gui.PySideUic.loadUi(":/panels/TaskAssemblyCreateView.ui")
        self.form.stepList.installEventFilter(self)
        self.form.stepList.itemClicked.connect(self.onItemClicked)
        self.form.stepList.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.form.stepList.customContextMenuRequested.connect(self.onStepContextMenu)

        # Kept: what is given back is given back to this view, also when the
        # dialog goes while another document's view is the active one
        view = self.view = Gui.activeDocument().activeView()

        self.assembly = UtilsAssembly.activeAssembly()
        self.assembly.ViewObject.EnableMovement = False
        self.com, self.size = UtilsAssembly.getComAndSize(self.assembly)
        self.asmDragger = self.assembly.ViewObject.getDragger()
        self.cbFin = view.addDraggerCallback(
            self.asmDragger, "addFinishCallback", self.draggerFinished
        )
        self.cbMov = view.addDraggerCallback(
            self.asmDragger, "addMotionCallback", self.draggerMoved
        )

        Gui.Selection.clearSelection()

        self.form.btnAlignDragger.setMenu(QMenu(self.form.btnAlignDragger))
        actionAlignTo = self.form.btnAlignDragger.menu().addAction("Align to...")
        actionAlignToCenter = self.form.btnAlignDragger.menu().addAction("Align to part center")
        actionAlignToOrigin = self.form.btnAlignDragger.menu().addAction("Align to part origin")

        # Connect actions to the respective functions
        actionAlignTo.triggered.connect(self.onAlignTo)
        actionAlignToCenter.triggered.connect(self.onAlignToCenter)
        actionAlignToOrigin.triggered.connect(self.onAlignToPartOrigin)

        self.form.btnAlignDragger.setEnabled(False)
        self.form.btnAlignDragger.setText("Select a part")
        self.form.btnRadialExplosion.clicked.connect(self.onRadialClicked)
        self.form.btnAutoExplosion.clicked.connect(self.onAutoClicked)

        pref = Preferences.preferences()
        self.form.CheckBox_PartsAsSingleSolid.setChecked(pref.GetBool("PartsAsSingleSolid", True))

        # Not upstream: a view shown from the tree is put back first, so the
        # panel starts from, and goes back to, the design
        _unposeViews(self.assembly)
        self.initialPlcs = UtilsAssembly.saveAssemblyPartsPlacements(self.assembly)
        self.moveSpinboxes = {}
        self.moveDirections = {}
        self.selectedRefs = []
        self.selectedObjs = []
        self.selectedObjsInitPlc = []

        if viewObj:
            Gui.ActiveDocument.openCommand("Edit Exploded View")

            self.viewObj = viewObj
            for move in self.viewObj.Group:
                move.Visibility = True
            self.onMovesChanged()

        else:
            Gui.ActiveDocument.openCommand("Create Exploded View")
            self.createExplodedViewObject()

        Gui.Selection.addSelectionGate(
            ExplodedViewSelGate(self.assembly, self.viewObj), Gui.Selection.ResolveMode.NoResolve
        )
        Gui.Selection.addObserver(self, Gui.Selection.ResolveMode.NoResolve)

        self.viewObj.Proxy.setMovesChangedCallback(self.onMovesChanged)
        self.callbackMove = view.addEventCallback("SoLocation2Event", self.moveMouse)
        self.callbackClick = view.addEventCallback("SoMouseButtonEvent", self.clickMouse)
        self.callbackKey = view.addEventCallback("SoKeyboardEvent", self.KeyboardEvent)

        self.selectingFeature = False
        self.form.LabelAlignDragger.setVisible(False)
        self.presel_ref = None

        self.blockSetDragger = False
        self.blockDraggerMove = True
        self.currentStep = None
        self.radialExplosion = False

        self.viewObj.purgeTouched()
        self.holdTransaction(self.assembly.Document)

    def accept(self):
        self.deactivate()
        UtilsAssembly.restoreAssemblyPartsPlacements(self.assembly, self.initialPlcs)
        for move in self.viewObj.Group:
            move.Visibility = False
        commands = ""
        for move in self.viewObj.Group:
            more = UtilsAssembly.generatePropertySettings(move)
            commands = commands + more
        Gui.doCommand(commands[:-1])  # Don't use the last \n
        Gui.ActiveDocument.commitCommand()

        self.viewObj.purgeTouched()

        return True

    def reject(self):
        self.deactivate()
        Gui.ActiveDocument.abortCommand()
        App.activeDocument().recompute()
        return True

    def deactivate(self):
        """OK or Cancel: given back, the transaction left to them."""
        self.finish()
        if Gui.Control.activeDialog():
            Gui.Control.closeDialog()

    def afterAbort(self):
        self.assembly.Document.recompute()

    def release(self):
        pref = Preferences.preferences()
        pref.SetBool("PartsAsSingleSolid", self.form.CheckBox_PartsAsSingleSolid.isChecked())

        view = self.view
        view.removeDraggerCallback(self.asmDragger, "addFinishCallback", self.cbFin)
        view.removeDraggerCallback(self.asmDragger, "addMotionCallback", self.cbMov)

        self.assembly.ViewObject.DraggerVisibility = False
        self.assembly.ViewObject.EnableMovement = True

        Gui.Selection.removeSelectionGate()
        Gui.Selection.removeObserver(self)
        Gui.Selection.clearSelection()

        self.viewObj.Proxy.setMovesChangedCallback(None)
        view.removeEventCallback("SoLocation2Event", self.callbackMove)
        view.removeEventCallback("SoMouseButtonEvent", self.callbackClick)
        view.removeEventCallback("SoKeyboardEvent", self.callbackKey)

    def setDragger(self):
        if self.blockSetDragger:
            return

        self.dismissCurrentStep()
        self.selectedRefs = []
        self.selectedObjs = []
        self.selectedObjsInitPlc = []
        selection = Gui.Selection.getSelectionEx("*", 0)
        if not selection:
            self.enableDragger(False)
            return
        for sel in selection:
            # If you select 2 solids (bodies for example) within an assembly.
            # There'll be a single sel but 2 SubElementNames.

            if not sel.SubElementNames:
                # no subnames, so its a root assembly itself that is selected.
                Gui.Selection.removeSelection(sel.Object)
                continue

            for sub_name in sel.SubElementNames:
                moving_part, new_sub = UtilsAssembly.getComponentReference(
                    self.assembly, sel.Object, sub_name
                )
                if not moving_part:
                    continue

                ref = [moving_part, [new_sub]]
                obj = UtilsAssembly.getObject(ref)
                element_name = UtilsAssembly.getElementName(sub_name)

                # Only objects within the assembly, not the assembly and not elements.
                if obj is None or moving_part is None or obj == self.assembly or element_name != "":
                    Gui.Selection.removeSelection(sel.Object, sub_name)
                    continue

                partAsSolid = self.form.CheckBox_PartsAsSingleSolid.isChecked()
                if partAsSolid:
                    obj = moving_part

                # truncate the sub name at obj.Name
                if partAsSolid:
                    # We handle both cases separately because with external files there
                    # can be several times the same name. For containing part we are sure it's
                    # the first instance, for the object we are sure it's the last.
                    ref[1][0] = UtilsAssembly.truncateSubAtLast(ref[1][0], obj.Name)
                else:
                    ref[1][0] = UtilsAssembly.truncateSubAtFirst(ref[1][0], obj.Name)

                if not obj in self.selectedObjs and hasattr(obj, "Placement"):
                    ref = [sel.Object, [sub_name]]
                    self.selectedRefs.append(ref)
                    self.selectedObjs.append(obj)
                    self.selectedObjsInitPlc.append(App.Placement(obj.Placement))

        if len(self.selectedObjs) != 0:
            self.enableDragger(True)
            self.onAlignToCenter()

        else:
            self.enableDragger(False)

    def enableDragger(self, val):
        self.assembly.ViewObject.DraggerVisibility = val
        self.form.btnAlignDragger.setEnabled(val)
        if val:
            self.form.btnAlignDragger.setText("Align dragger to...")
        else:
            self.form.btnAlignDragger.setText("Select a part")

    def onMovesChanged(self):
        # First reset positions
        UtilsAssembly.restoreAssemblyPartsPlacements(self.assembly, self.initialPlcs)

        self.viewObj.Proxy.applyMoves(self.viewObj, self.com, self.size)

        self.rebuildStepList()

    def rebuildStepList(self):
        self.form.stepList.clear()
        self.moveSpinboxes.clear()
        for move in self.viewObj.Group:
            item = QtWidgets.QListWidgetItem()
            item.setData(QtCore.Qt.UserRole, move.Name)
            self.form.stepList.addItem(item)

            row = QtWidgets.QWidget(self.form.stepList)
            layout = QtWidgets.QHBoxLayout(row)
            layout.setContentsMargins(4, 0, 4, 0)
            row.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
            row.customContextMenuRequested.connect(
                lambda position, currentItem=item, widget=row: self.showStepContextMenu(
                    currentItem, widget.mapToGlobal(position)
                )
            )

            label = QtWidgets.QLabel(move.Label, row)
            layout.addWidget(label)
            layout.addStretch()

            mode = movementEditMode(move)
            if mode in ("Distance", "Angle"):
                spinbox = Gui.UiLoader().createWidget("Gui::QuantitySpinBox")
                spinbox.setParent(row)
                spinbox.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
                spinbox.customContextMenuRequested.connect(
                    lambda position, currentItem=item, widget=spinbox: self.showStepContextMenu(
                        currentItem, widget.mapToGlobal(position)
                    )
                )
                if mode == "Angle":
                    spinbox.setProperty("unit", "deg")
                    spinbox.setProperty("minimum", -360.0)
                    spinbox.setProperty("maximum", 360.0)
                    spinbox.setProperty(
                        "rawValue",
                        math.degrees(move.MovementTransform.Rotation.Angle),
                    )
                    spinbox.setToolTip(
                        QtWidgets.QApplication.translate(
                            "Assembly", "Angle of this exploded-view move"
                        )
                    )
                else:
                    spinbox.setProperty("unit", "mm")
                    spinbox.setProperty("minimum", 0.0)
                    spinbox.setProperty("maximum", 1.0e9)
                    spinbox.setProperty("rawValue", move.MovementTransform.Base.Length)
                    spinbox.setToolTip(
                        QtWidgets.QApplication.translate(
                            "Assembly", "Distance of this exploded-view move"
                        )
                    )
                spinbox.valueChanged.connect(
                    lambda _value, currentMove=move: self.onMoveValueChanged(currentMove)
                )
                layout.addWidget(spinbox)
                self.moveSpinboxes[move.Name] = spinbox

            item.setSizeHint(row.sizeHint())
            self.form.stepList.setItemWidget(item, row)

            if mode == "Distance" and move.MovementTransform.Base.Length > 0:
                direction = App.Vector(move.MovementTransform.Base)
                direction.normalize()
                self.moveDirections[move.Name] = direction

    def onItemClicked(self, item):
        Gui.Selection.clearSelection()
        moveName = item.data(QtCore.Qt.UserRole)
        Gui.Selection.addSelection(self.viewObj.Document.Name, moveName, "")
        # we give back the focus to the item as addSelection gave the focus to the 3dview
        self.form.stepList.setCurrentItem(item)

    def onStepContextMenu(self, position):
        item = self.form.stepList.itemAt(position)
        if item is None:
            return
        self.showStepContextMenu(
            item,
            self.form.stepList.viewport().mapToGlobal(position),
        )

    def showStepContextMenu(self, item, globalPosition):
        self.form.stepList.setCurrentItem(item)
        move = self.viewObj.Document.getObject(item.data(QtCore.Qt.UserRole))
        if move is None:
            return

        menu = QMenu(self.form.stepList)
        editPlacement = menu.addAction(
            QtWidgets.QApplication.translate("Assembly", "Edit placement")
        )
        selectedAction = menu.exec_(globalPosition)
        if selectedAction == editPlacement:
            previousTransform = [App.Placement(move.MovementTransform)]

            def onPlacementChanged():
                self.onMovePlacementChanged(move, previousTransform[0])
                previousTransform[0] = App.Placement(move.MovementTransform)

            UtilsAssembly.openEditingPlacementDialog(
                move,
                "MovementTransform",
                onPlacementChanged,
            )

    def onMovePlacementChanged(self, move, oldTransform=None):
        if oldTransform is not None:
            self.adjustDependentMoves(move, oldTransform)
        self.onMovesChanged()
        self.updateDraggerFromMoveObjects(move)
        self.syncDraggerBaseline()

    def onMoveValueChanged(self, move):
        spinbox = self.moveSpinboxes.get(move.Name)
        if spinbox is None:
            return

        value = spinbox.property("rawValue")
        oldTransform = App.Placement(move.MovementTransform)
        if movementEditMode(move) == "Angle":
            if not setMovementAngle(move, value):
                self.updateMoveSpinbox(move)
                return
        else:
            direction = setMovementDistance(move, value, self.moveDirections.get(move.Name))
            if direction is None:
                self.updateMoveSpinbox(move)
                return
            self.moveDirections[move.Name] = direction

        self.adjustDependentMoves(move, oldTransform)
        UtilsAssembly.restoreAssemblyPartsPlacements(self.assembly, self.initialPlcs)
        self.viewObj.Proxy.applyMoves(self.viewObj, self.com, self.size)
        self.updateDraggerFromMoveObjects(move)
        self.syncDraggerBaseline()

    def adjustDependentMoves(self, changedMove, oldChangedTransform):
        moves = list(self.viewObj.Group)
        try:
            changedIndex = moves.index(changedMove)
        except ValueError:
            return

        oldPlacements = {
            name: App.Placement(placement) for name, placement in self.initialPlcs.items()
        }
        newPlacements = oldPlacements.copy()

        for i, move in enumerate(moves):
            objs, _refs = moveObjectsAndReferences(move)
            objNames = [obj.Name for obj in objs]
            transformBeforeAdjustment = App.Placement(move.MovementTransform)

            if i > changedIndex and move.MoveType == "Normal":
                for objName in objNames:
                    oldPlacement = oldPlacements.get(objName)
                    newPlacement = newPlacements.get(objName)
                    if oldPlacement is None or newPlacement is None:
                        continue

                    delta = newPlacement * oldPlacement.inverse()
                    if placementIsIdentity(delta):
                        continue

                    move.MovementTransform = delta * move.MovementTransform * delta.inverse()
                    break

            oldTransform = oldChangedTransform if move == changedMove else transformBeforeAdjustment
            newTransform = move.MovementTransform
            for objName in objNames:
                if objName in oldPlacements:
                    oldPlacements[objName] = oldTransform * oldPlacements[objName]
                if objName in newPlacements:
                    newPlacements[objName] = newTransform * newPlacements[objName]

    def updateDraggerFromMoveObjects(self, move):
        objs, refs = moveObjectsAndReferences(move)
        if not objs:
            return

        draggerPlacement = UtilsAssembly.getGlobalPlacement(refs[0], objs[0])
        draggerPlacement = App.Placement(draggerPlacement)
        draggerPlacement.Base = UtilsAssembly.getCenterOfBoundingBox(objs, refs)

        self.blockDraggerMove = True
        self.assembly.ViewObject.DraggerPlacement = draggerPlacement
        self.blockDraggerMove = False

    def syncDraggerBaseline(self):
        self.initialDraggerPlc = App.Placement(self.assembly.ViewObject.DraggerPlacement)
        for i, obj in enumerate(getattr(self, "selectedObjs", [])):
            self.selectedObjsInitPlc[i] = App.Placement(obj.Placement)

    def updateMoveSpinbox(self, move):
        spinbox = self.moveSpinboxes.get(move.Name)
        if spinbox is None:
            return

        if movementEditMode(move) == "Angle":
            value = math.degrees(move.MovementTransform.Rotation.Angle)
        else:
            base = move.MovementTransform.Base
            value = base.Length
            if base.Length > 0:
                direction = App.Vector(base)
                direction.normalize()
                self.moveDirections[move.Name] = direction

        spinbox.blockSignals(True)
        spinbox.setProperty("rawValue", value)
        spinbox.blockSignals(False)

    def onRadialClicked(self):
        self.dismissCurrentStep()

        # Add to selection all the movable parts
        partsAsSolid = self.form.CheckBox_PartsAsSingleSolid.isChecked()
        assemblyParts = UtilsAssembly.getMovablePartsWithin(self.assembly, partsAsSolid)
        self.blockSetDragger = True
        for part in assemblyParts:
            Gui.Selection.addSelection(part, "")
        self.blockSetDragger = False
        self.setDragger()

        self.radialExplosion = True

    def onAutoClicked(self):
        """Not upstream: steps made from the joints, after the view's own
        (docs/AssemblyExplode.md sec 10), worked out from the design"""
        self.dismissCurrentStep()
        UtilsAssembly.restoreAssemblyPartsPlacements(self.assembly, self.initialPlcs)
        Gui.doCommand(
            "CommandCreateView.makeAutoExplode("
            f'App.ActiveDocument.getObject("{self.assembly.Name}"), '
            f'App.ActiveDocument.getObject("{self.viewObj.Name}"))'
        )
        for move in self.viewObj.Group:  # shown while the panel is open
            move.Visibility = True
        self.onMovesChanged()

    def onAlignTo(self):
        self.alignMode = "Custom"
        self.selectingFeature = True
        # We use greedy selection to prevent that clicking again on the solid
        # clears selection before trying to select the whole assembly
        Gui.Selection.setSelectionStyle(Gui.Selection.SelectionStyle.GreedySelection)
        self.enableDragger(False)
        self.form.LabelAlignDragger.setVisible(True)

    def endSelectionMode(self):
        self.selectingFeature = False
        self.enableDragger(True)
        Gui.Selection.setSelectionStyle(Gui.Selection.SelectionStyle.NormalSelection)
        self.form.LabelAlignDragger.setVisible(False)

    def onAlignToCenter(self):
        self.alignMode = "Center"
        self.setDraggerObjectPlc()

    def onAlignToPartOrigin(self):
        self.alignMode = "PartOrigin"
        self.setDraggerObjectPlc()

    def findDraggerInitialPlc(self):
        if len(self.selectedObjs) == 0:
            return

        if self.alignMode == "Custom":
            self.initialDraggerPlc = App.Placement(self.assembly.ViewObject.DraggerPlacement)
        else:
            plc = UtilsAssembly.getGlobalPlacement(self.selectedRefs[0], self.selectedObjs[0])
            self.initialDraggerPlc = App.Placement(plc)
            if self.alignMode == "Center":
                self.initialDraggerPlc.Base = UtilsAssembly.getCenterOfBoundingBox(
                    self.selectedObjs, self.selectedRefs
                )

    def setDraggerObjectPlc(self):
        self.findDraggerInitialPlc()

        self.blockDraggerMove = True
        self.assembly.ViewObject.DraggerPlacement = self.initialDraggerPlc
        self.blockDraggerMove = False

    def createExplodedViewObject(self):

        Gui.addModule("UtilsAssembly")
        commands = (
            f'assembly = App.ActiveDocument.getObject("{self.assembly.Name}")\n'
            "view_group = UtilsAssembly.getViewGroup(assembly)\n"
            'viewObj = view_group.newObject("Assembly::ExplodedViewPython", "Exploded View")\n'
            "CommandCreateView.ExplodedView(viewObj)"
        )
        Gui.doCommand(commands)
        self.viewObj = Gui.doCommandEval("viewObj")
        Gui.doCommandGui("CommandCreateView.ViewProviderExplodedView(viewObj.ViewObject)")

    def createExplodedStepObject(self):
        moveType_index = 0
        if self.radialExplosion:
            self.radialExplosion = False
            moveType_index = 1  # 1 = type_index of "Radial"

        commands = (
            f'assembly = App.ActiveDocument.getObject("{self.assembly.Name}")\n'
            'currentStep = assembly.newObject("Assembly::ExplodedViewStepPython", "Move")\n'
            f"CommandCreateView.ExplodedViewStep(currentStep, {moveType_index})"
        )
        Gui.doCommand(commands)
        self.currentStep = Gui.doCommandEval("currentStep")
        Gui.doCommandGui("CommandCreateView.ViewProviderExplodedViewStep(currentStep.ViewObject)")

        self.currentStep.MovementTransform = App.Placement()

        # Note: the rootObj of all our refs must be the same since all the
        # objects are within assembly. So we put all the sub in a single ref.
        listOfSubs = []
        for ref in self.selectedRefs:
            listOfSubs.append(ref[1][0])
        self.currentStep.References = [self.selectedRefs[0][0], listOfSubs]

        # Note: self.viewObj.Group.append(self.currentStep) does not work
        listOfMoves = self.viewObj.Group
        listOfMoves.append(self.currentStep)
        self.viewObj.Group = listOfMoves

    def dismissCurrentStep(self):
        if self.currentStep is None:
            return

        for obj, init_plc in zip(self.selectedObjs, self.selectedObjsInitPlc):
            obj.Placement = init_plc

        Gui.doCommand(f'App.ActiveDocument.removeObject("{self.currentStep.Name}")')
        self.currentStep = None

        Gui.Selection.clearSelection()

    def draggerMoved(self, event):
        if self.blockDraggerMove:
            return

        if self.currentStep is None:
            self.createExplodedStepObject()

        # reset the objects position to their position before the current move.
        for obj, init_plc in zip(self.selectedObjs, self.selectedObjsInitPlc):
            obj.Placement = init_plc

        # we update the move Placement.
        draggerPlc = self.assembly.ViewObject.DraggerPlacement
        previousEditorMode = movementEditMode(self.currentStep)
        self.currentStep.MovementTransform = draggerPlc * self.initialDraggerPlc.inverse()
        translation = (draggerPlc.Base - self.initialDraggerPlc.Base).Length
        rotation = self.currentStep.MovementTransform.Rotation.Angle
        translationTolerance = draggerTranslationTolerance(
            self.initialDraggerPlc,
            draggerPlc,
        )
        if (
            self.currentStep.MoveType != "Radial"
            and rotation > Precision.angular()
            and translation <= translationTolerance
        ):
            self.currentStep.MovementTransform.Base = (
                self.initialDraggerPlc.Base
                - self.currentStep.MovementTransform.Rotation.multVec(self.initialDraggerPlc.Base)
            )
        elif translation > translationTolerance:
            self.currentStep.MovementTransform = App.Placement(
                draggerPlc.Base - self.initialDraggerPlc.Base,
                App.Rotation(),
            )

        self.currentStep.Label = movementLabel(self.currentStep)
        if movementEditMode(self.currentStep) != previousEditorMode:
            self.rebuildStepList()
        self.updateMoveSpinbox(self.currentStep)

        # Apply the move
        self.currentStep.Proxy.applyStep(self.currentStep, self.com, self.size)

    def draggerFinished(self, event):
        isRadial = self.currentStep.MoveType == "Radial"
        self.currentStep = None
        self.onMovesChanged()

        if isRadial:
            Gui.Selection.clearSelection()
            return

        # Reset the initial placements
        self.findDraggerInitialPlc()

        for i, obj in enumerate(self.selectedObjs):
            self.selectedObjsInitPlc[i] = App.Placement(obj.Placement)

    def moveMouse(self, info):
        if not self.selectingFeature:
            return

        view = Gui.activeDocument().activeView()
        cursor_info = view.getObjectInfo(view.getCursorPos())

        if not cursor_info or not self.presel_ref:
            self.assembly.ViewObject.DraggerVisibility = False
            return

        ref = self.presel_ref
        element_name = UtilsAssembly.getElementName(ref[1][0])

        if element_name == "":
            vertex_name = ""
        else:
            newPos = App.Vector(cursor_info["x"], cursor_info["y"], cursor_info["z"])
            vertex_name = UtilsAssembly.findElementClosestVertex(self.assembly, ref, newPos)

        ref = UtilsAssembly.addVertexToReference(ref, vertex_name)

        plc = UtilsAssembly.findPlacement(ref)
        global_plc = UtilsAssembly.getGlobalPlacement(ref)
        plc = global_plc * plc

        self.blockDraggerMove = True
        self.assembly.ViewObject.DraggerPlacement = plc
        self.blockDraggerMove = False
        self.assembly.ViewObject.DraggerVisibility = True

    def clickMouse(self, info):
        if info["Button"] == "BUTTON2" and info["State"] == "DOWN":
            if self.selectingFeature:
                self.endSelectionMode()

    # 3D view keyboard handler
    def KeyboardEvent(self, info):
        if info["State"] == "UP" and info["Key"] == "ESCAPE":
            if self.currentStep is None:
                self.reject()
            else:
                if self.selectingFeature:
                    self.endSelectionMode()
                else:
                    self.dismissCurrentStep()

    # Taskbox keyboard event handler
    def eventFilter(self, watched, event):
        if self.form is not None and watched == self.form.stepList:
            if event.type() == QtCore.QEvent.ShortcutOverride:
                if event.key() == QtCore.Qt.Key_Delete:
                    event.accept()
                    return True  # Indicate that the event has been handled
                return False

            elif event.type() == QtCore.QEvent.KeyPress:
                if event.key() == QtCore.Qt.Key_Delete:
                    selected_indexes = self.form.stepList.selectedIndexes()
                    sorted_indexes = sorted(selected_indexes, key=lambda x: x.row(), reverse=True)
                    for index in sorted_indexes:
                        row = index.row()
                        if row < len(self.viewObj.Group):
                            move = self.viewObj.Group[row]
                            # First remove the link from the viewObj
                            self.viewObj.Group.remove(move)
                            # Delete the object
                            move.Document.removeObject(move.Name)

                    return True  # Consume the event

        return super().eventFilter(watched, event)

    # selectionObserver stuff
    def addSelection(self, doc_name, obj_name, sub_name, mousePos):
        if self.selectingFeature:
            Gui.Selection.removeSelection(doc_name, obj_name, sub_name)
            return

        else:
            rootObj = App.getDocument(doc_name).getObject(obj_name)
            moving_part, new_sub = UtilsAssembly.getComponentReference(
                self.assembly, rootObj, sub_name
            )
            ref = [moving_part, [new_sub]]
            obj = UtilsAssembly.getObject(ref)

            if obj is None or moving_part is None:
                return

            if self.form.CheckBox_PartsAsSingleSolid.isChecked():
                part = moving_part
            else:
                part = obj

            element_name = UtilsAssembly.getElementName(sub_name)

            if element_name != "":
                # When selecting, we do not want to select an element, but only the containing part.
                Gui.Selection.removeSelection(doc_name, obj_name, sub_name)
                if Gui.Selection.isSelected(part, ""):
                    Gui.Selection.removeSelection(part, "")
                else:
                    Gui.Selection.addSelection(part, "")
            else:
                self.setDragger()
                pass

    def removeSelection(self, doc_name, obj_name, sub_name, mousePos=None):
        if self.selectingFeature:
            self.endSelectionMode()
            self.findDraggerInitialPlc()
            return

        element_name = UtilsAssembly.getElementName(sub_name)
        if element_name == "":
            self.setDragger()
            pass

    def setPreselection(self, doc_name, obj_name, sub_name):
        if not self.selectingFeature or not sub_name:
            self.presel_ref = None
            return

        self.presel_ref = [App.getDocument(doc_name).getObject(obj_name), [sub_name]]

    def clearSelection(self, doc_name):
        self.form.stepList.clearSelection()
        self.setDragger()


if App.GuiUp:
    Gui.addCommand("Assembly_CreateView", CommandCreateView())
