# SPDX-License-Identifier: LGPL-2.1-or-later

"""A fluid study's kept frames, and one of them drawn in the 3D view
(docs/FluidSimulation.md sec 11.4, 12.6): particles as points or as the
closed surface around them, a surface as triangles -- by what the frames
are, not by the backend they came from."""

import bisect
import math
import os

import FreeCAD as App

import FluidApp  # noqa: F401 -- the study's object types are its

translate = App.Qt.translate

# The water's colour: what it lets through, and what it scatters back, by
# depth (the renderer's Beer-Lambert absorption). Pale, so that a film is
# next to clear and 100 mm a light blue; (0.10, 0.45, 0.80) before, toned
# down at the user's word (2026-11-25).
WATER = (0.40, 0.70, 0.90)


def iconPath(name):
    return os.path.join(os.path.dirname(__file__), "Resources", "icons", name)


class Frames:
    """The results a study keeps, a frame read when it is asked for."""

    def __init__(self, study):
        self.study = study
        results = study.getResults()
        self.valid = bool(results) and results["Frames"] > 0
        self.times = list(results["Times"]) if self.valid else []
        self.kind = results["Kind"] if self.valid else ""
        self.backend = results["Backend"] if self.valid else ""
        self.monitors = results["Monitors"] if self.valid else []
        # the monitors' own times, far more than the frames
        self.monitorTimes = list(results["MonitorTimes"]) if self.valid else []
        # of a steady flow: the frames' times are the steps it had settled
        # for; and its openings
        self.steady = bool(results.get("Steady")) if self.valid else False
        self.openings = results.get("Openings", []) if self.valid else []
        self.heatedWalls = results.get("HeatedWalls", []) if self.valid else []
        # of a run that followed the fluid's heat: the frames have the
        # temperature too
        self.heat = bool(results.get("Heat")) if self.valid else False
        # the frames that have the fluid inside kept, to cut through
        self.inside = list(results.get("Inside", [])) if self.valid else []
        # the parts the fluid moved; None for one that is gone
        self.bodies = [body["Object"] for body in results["Bodies"]] if self.valid else []

    def __len__(self):
        return len(self.times)

    def indexAt(self, time):
        """The last frame at or before a time; the first one before them all."""
        if not self.times:
            return -1
        return max(bisect.bisect_right(self.times, time + 1e-12) - 1, 0)

    def points(self, index):
        """The frame's points, (n, 3) float32, mm."""
        import numpy

        frame = self.study.getFrame(index)
        return numpy.frombuffer(frame["Points"], dtype=numpy.float32).reshape(-1, 3)

    def triangles(self, index):
        """A surface frame's triangles, (m, 3) int32; None for particles."""
        import numpy

        frame = self.study.getFrame(index)
        if "Triangles" not in frame:
            return None
        return numpy.frombuffer(frame["Triangles"], dtype=numpy.int32).reshape(-1, 3)

    def frame(self, index):
        """Its points and triangles, read once."""
        import numpy

        frame = self.study.getFrame(index)
        points = numpy.frombuffer(frame["Points"], dtype=numpy.float32).reshape(-1, 3)
        triangles = None
        if "Triangles" in frame:
            triangles = numpy.frombuffer(frame["Triangles"], dtype=numpy.int32).reshape(-1, 3)
        return points, triangles

    def field(self, index):
        """A frame of fields: its points, its triangles and the pressure at
        each point, (n,) float32, Pa."""
        import numpy

        frame = self.study.getFrame(index)
        points = numpy.frombuffer(frame["Points"], dtype=numpy.float32).reshape(-1, 3)
        triangles = numpy.frombuffer(frame["Triangles"], dtype=numpy.int32).reshape(-1, 3)
        values = numpy.frombuffer(frame.get("Values", b""), dtype=numpy.float32)
        return points, triangles, values

    def temperatures(self, index):
        """The temperature at each point of a frame of fields, (n,) float32,
        K: of a run that followed the fluid's heat; else none."""
        import numpy

        frame = self.study.getFrame(index)
        return numpy.frombuffer(frame.get("Temperatures", b""), dtype=numpy.float32)

    def insideTemperature(self, index):
        """The temperature of each cell of the fluid inside at a frame that
        has it kept, (n,) float32, K, as insideOf() has the cells; none of a
        run that did not follow the fluid's heat."""
        import numpy

        inside = self.study.getInside(index)
        return numpy.frombuffer(inside.get("Temperature", b""), dtype=numpy.float32)

    def insideOf(self, index):
        """The fluid inside at a frame that has it kept: each cell's centre,
        (n, 3) float32, mm, its velocity there, (n, 3), m/s, and its
        pressure, (n,), Pa. Of a frame without, none of each."""
        import numpy

        inside = self.study.getInside(index)
        points = numpy.frombuffer(inside["Points"], dtype=numpy.float32).reshape(-1, 3)
        velocity = numpy.frombuffer(inside["Velocity"], dtype=numpy.float32).reshape(-1, 3)
        pressure = numpy.frombuffer(inside["Pressure"], dtype=numpy.float32)
        return points, velocity, pressure

    def section(self, index, base, normal, step=0.0):
        """A flat cut through the fluid inside at a frame, by the plane
        through 'base' (mm) across 'normal': a Cut, with no points where
        the plane misses the fluid or the frame has none kept."""
        import numpy

        cut = self.study.getSection(index, base, normal, step)

        def floats(name, width):
            return numpy.frombuffer(cut[name], dtype=numpy.float32).reshape(-1, width)

        return Cut(
            floats("Points", 3),
            numpy.frombuffer(cut["Triangles"], dtype=numpy.int32).reshape(-1, 3),
            floats("Velocity", 3),
            numpy.frombuffer(cut["Pressure"], dtype=numpy.float32),
            floats("Outline", 3),
            numpy.frombuffer(cut["Grid"], dtype=numpy.int32).reshape(-1, 2),
            cut["Step"],
            tuple(base),
            tuple(normal),
            numpy.frombuffer(cut["Temperature"], dtype=numpy.float32)
            if "Temperature" in cut
            else None,
            cut.get("Coarsest", 1),
        )

    def paths(self, index, seeds, interval=0.0, most=2000):
        """Tracers let go at the seeds (n, 3), mm, in the fluid inside at a
        frame and followed through it: a Paths, with none of a frame that
        has no fluid inside kept."""
        import numpy

        seeds = numpy.ascontiguousarray(seeds, dtype=numpy.float32).reshape(-1, 3)
        found = self.study.getPaths(index, seeds.tobytes(), interval, most)
        return Paths(
            numpy.frombuffer(found["Points"], dtype=numpy.float32).reshape(-1, 3),
            numpy.frombuffer(found["Speeds"], dtype=numpy.float32),
            numpy.frombuffer(found["Starts"], dtype=numpy.int32),
            found["Interval"],
        )

    def surface(self, index):
        """The frame as a closed surface to draw: its points, triangles,
        the points' normals and the spray. A frame of particles is wrapped,
        and the particles with next to none about them are no part of the
        surface: they are the spray, points (n, 3). A frame that is a
        surface already comes as it is, its normals and spray None."""
        import numpy

        frame = self.study.getSurface(index)
        points = numpy.frombuffer(frame["Points"], dtype=numpy.float32).reshape(-1, 3)
        triangles = numpy.frombuffer(frame["Triangles"], dtype=numpy.int32).reshape(-1, 3)
        normals = None
        spray = None
        if "Normals" in frame:
            normals = numpy.frombuffer(frame["Normals"], dtype=numpy.float32).reshape(-1, 3)
            spray = numpy.frombuffer(frame["Spray"], dtype=numpy.float32).reshape(-1, 3)
        return points, triangles, normals, spray

    def motions(self, index):
        """Where the moved parts are at a frame, as the bodies are listed:
        each the motion from where the part stood at the start."""
        return self.study.getBodies(index) if self.valid else []

    def sampleAt(self, time):
        """The monitors' last sample at or before a time; -1 without one."""
        if not self.monitorTimes:
            return -1
        return max(bisect.bisect_right(self.monitorTimes, time + 1e-12) - 1, 0)

    def openingsWarmth(self, index):
        """Each opening's temperature at a frame, K -- what crosses it,
        mixed -- as openingsAt() has them; None of a run that did not
        follow the fluid's heat."""
        return [
            opening["Temperature"][index] if "Temperature" in opening else None
            for opening in self.openings
        ]

    def wallsHeat(self, index):
        """Each heated wall at a frame: (label, what it gives the fluid, W --
        under 0 where it takes heat from it)."""
        rows = []
        for wall in self.heatedWalls:
            obj = wall["Object"]
            rows.append((obj.Label if obj is not None else wall["Source"], wall["Heat"][index]))
        return rows

    def openingsAt(self, index):
        """Each opening at a frame: (label, kind, its mean pressure Pa, what
        goes through it m^3/s)."""
        rows = []
        for opening in self.openings:
            obj = opening["Object"]
            label = obj.Label if obj is not None else opening["Source"]
            rows.append(
                (label, opening["Kind"], opening["Pressure"][index], opening["Flow"][index])
            )
        return rows

    def monitorsAt(self, index):
        """Each monitor at a frame's time: (label, kind, value, unit)."""
        sample = self.sampleAt(self.times[index])
        rows = []
        for monitor in self.monitors:
            obj = monitor["Object"]
            label = obj.Label if obj is not None else monitor["Source"]
            value = monitor["Values"][sample] if sample >= 0 else float("nan")
            rows.append((label, monitor["Kind"], value, monitor["Unit"]))
            if "Coefficients" in monitor:
                # a force in a free stream: its coefficient under it
                rows.append(
                    (
                        translate("Fluid", "{}, its coefficient").format(label),
                        "Coefficient",
                        monitor["Coefficients"][sample] if sample >= 0 else float("nan"),
                        "",
                    )
                )
        return rows


class Cut:
    """A flat cut through the fluid: a grid of points on the plane, those
    inside the fluid, (n, 3) mm; the triangles between them, (m, 3); the
    velocity, (n, 3) m/s, and the pressure, (n,) Pa, at each; the outline,
    (2k, 3) mm, two ends a piece of where the plane cuts the faces; where
    on the grid each point is, (n, 2); the grid's step, mm; and the plane,
    a point of it and what it lies across."""

    def __init__(
        self,
        points,
        triangles,
        velocity,
        pressure,
        outline,
        grid,
        step,
        base,
        across,
        temperature=None,
        coarsest=1,
    ):
        # K at each point, (n,): of a run that followed the fluid's heat
        self.temperature = temperature
        # how many steps a side the largest squares have: where the cells
        # are coarse only every so many of the grid's points is had
        self.coarsest = max(int(coarsest), 1)
        self.base = base
        self.across = across
        self.points = points
        self.triangles = triangles
        self.velocity = velocity
        self.pressure = pressure
        self.outline = outline
        self.grid = grid
        self.step = step

    def __len__(self):
        return len(self.points)

    def speed(self):
        """How fast the fluid goes at each point, (n,) m/s."""
        return speedOf(self.velocity)

    def normal(self):
        """What the plane lies across, of length one."""
        import numpy

        across = numpy.array(self.across, dtype=numpy.float64)
        return across / numpy.sqrt((across**2).sum())

    def axis(self):
        """A direction in the plane, of length one."""
        import numpy

        normal = self.normal()
        other = numpy.zeros(3)
        other[int(numpy.argmin(abs(normal)))] = 1.0
        axis = numpy.cross(normal, other)
        return axis / numpy.sqrt((axis**2).sum())


class Paths:
    """Tracers followed through a steady flow: where each is at even times,
    points (n, 3) float32 in mm, one path after another; how fast the fluid
    goes there, speeds (n,), m/s; where each path starts in them and after
    the last where they end, starts (paths + 1,); and the time from a point
    to the next, interval, s. Played, a tracer is let go at each seed every
    so many points, and each goes a point a tick: fast where the flow is."""

    def __init__(self, points, speeds, starts, interval):
        import numpy

        self.points = points
        self.speeds = speeds
        self.starts = starts
        self.interval = interval
        # how far along its own path each point is
        self.along = numpy.zeros(len(speeds), dtype=numpy.int64)
        # and how many points the path it is of has
        self.length = numpy.ones(len(speeds), dtype=numpy.int64)
        for path in range(len(self)):
            first, after = int(starts[path]), int(starts[path + 1])
            self.along[first:after] = numpy.arange(after - first)
            self.length[first:after] = after - first

    def __len__(self):
        return max(len(self.starts) - 1, 0)

    def longest(self):
        """The most points a path has."""
        return int(self.along.max()) + 1 if len(self.along) else 0

    def at(self, tick, every, most=0):
        """The tracers there are at a tick, one let go at each seed each
        'every' ticks since ever: their places (m, 3) and the fluid's speed
        at each (m,). With 'most', no more than so many on a path at once:
        on a path longer than 'most' times 'every' points -- one through
        slow fluid, or round and round -- they are let go less often, so
        that they do not run into a line."""
        import numpy

        every = max(int(every), 1)
        if most > 0:
            every = numpy.maximum(every, -(-self.length // int(most)))
        there = (self.along - tick) % every == 0
        return self.points[there], self.speeds[there]

    def lines(self):
        """The paths as lines to draw: the points, and how many each line
        has -- the paths of one point left out."""
        import numpy

        counts = numpy.diff(self.starts) if len(self) else numpy.zeros(0, dtype=numpy.int32)
        keep = numpy.repeat(counts > 1, counts)
        return self.points[keep], counts[counts > 1].astype(numpy.int32)


class Streaks:
    """Tracers carried by a flow through time: one let go at each seed at
    every frame that has the fluid inside kept, and each carried from a
    frame to the next by the flow of the frame it leaves -- what smoke let
    out at the seeds would draw. 'frames' is a Frames (its inside, times,
    insideOf and paths are what is asked of it), the seeds (n, 3) in mm,
    'cell' the solver's cell, mm. A frame's tracers are found when first
    asked for, from the nearest frame before that has them."""

    def __init__(self, frames, seeds, cell):
        import numpy

        self.frames = frames
        self.seeds = numpy.ascontiguousarray(seeds, dtype=numpy.float32).reshape(-1, 3)
        self.cell = float(cell)
        self.order = sorted(frames.inside)
        self.held = {}

    def _placed(self, index, points):
        """The points that are in the fluid at a frame, and its speed at
        each."""
        found = self.frames.paths(index, points, 1.0, 1)
        return found.points, found.speeds

    def _carried(self, index, points, time):
        """Where the frame's flow has the points after a time, s: those
        that left the fluid, or stand still, are gone."""
        import numpy

        if len(points) == 0 or not time > 0.0:
            return points
        _cells, velocity, _pressure = self.frames.insideOf(index)
        fastest = float(speedOf(velocity).max()) if len(velocity) else 0.0
        # half a cell a step at the fastest
        steps = int(numpy.ceil(time * fastest * 1000.0 / (0.5 * self.cell))) if fastest else 1
        steps = min(max(steps, 1), 400)
        found = self.frames.paths(index, points, time / steps, steps + 1)
        ends = found.starts[1:]
        whole = numpy.diff(found.starts) == steps + 1
        return found.points[ends[whole] - 1]

    def at(self, index):
        """The tracers there are at a frame: their places (m, 3), mm, and
        the fluid's speed at each (m,), m/s. None of a frame without the
        fluid inside."""
        import numpy

        none = numpy.zeros((0, 3), numpy.float32), numpy.zeros(0, numpy.float32)
        if index not in self.order or len(self.seeds) == 0:
            return none
        place = self.order.index(index)
        start = place
        while start > 0 and self.order[start] not in self.held:
            start -= 1
        if self.order[start] not in self.held:
            self.held[self.order[start]] = self._placed(self.order[start], self.seeds)
        for k in range(start, place):
            here, there = self.order[k], self.order[k + 1]
            moved = self._carried(
                here, self.held[here][0], self.frames.times[there] - self.frames.times[here]
            )
            self.held[there] = self._placed(there, numpy.concatenate([moved, self.seeds]))
        return self.held[index]


class MovedParts:
    """The parts the fluid moved, put where a frame has them: by their own
    Placement, as an assembly's simulation shows its parts, and put back
    where they stood when the frames are done with. A run takes the parts
    where they are: put them back before one starts. The walls in a turning
    region turn with a run through time the same way.

    A study run with a mechanism (its Mechanism, an Assembly's simulation)
    moves more than the parts the fluid pushes: the whole assembly is put
    where the Assembly's run has it at each frame's time -- the parts the
    fluid does not touch with the ones it does -- when the simulation keeps
    the run that ends where the fluid's does."""

    def __init__(self, frames):
        self.frames = frames
        self.parts = []
        self.assembly = None
        self.placed = {}
        for index, part in enumerate(frames.bodies):
            if part is None or not hasattr(part, "Placement"):
                continue
            own = App.Placement(part.Placement)
            try:
                whole = App.Placement(part.getGlobalPlacement())
            except Exception:
                whole = App.Placement(own)
            # what is above it: the placement its own is in
            above = whole.multiply(own.inverse())
            self.parts.append((index, part, own, whole, above.inverse()))
        self._mechanism()
        self.turned = []
        self._turning()
        self.moved = False

    def _turning(self):
        """The walls that stand in a turning region of a run through time:
        each with the line it turns about (mm) and how fast (rad/s). A wall
        stands in a region when none of it is further from the axis than
        the region is wide and some of it is between the region's ends; a
        settled flow is of one moment of the turn, and nothing turns."""
        study = self.frames.study
        if not self.frames.valid or self.frames.steady:
            return
        if not any(obj.isDerivedFrom("Fluid::TurningRegion") for obj in study.Group):
            return
        try:
            regions = study.buildModel().get("TurningRegions", [])
        except Exception:
            return
        held = {part for _at, part, _own, _whole, _down in self.parts}
        for part in study.Walls:
            if part is None or part in held or not hasattr(part, "Placement"):
                continue
            try:
                import Part

                own = App.Placement(part.Placement)
                whole = App.Placement(part.getGlobalPlacement())
                above = whole.multiply(own.inverse())
                points = [above.multVec(point) for point in Part.getShape(part).tessellate(0.1)[0]]
            except Exception:
                continue
            if not points:
                continue
            for region in regions:
                start = App.Vector(*region["From"]) * 1000.0
                axis = App.Vector(*region["To"]) * 1000.0 - start
                length = axis.Length
                if not length > 0.0:
                    continue
                axis = axis / length
                heights = [(point - start).dot(axis) for point in points]
                widest = max(
                    (point - start - axis * height).Length
                    for point, height in zip(points, heights)
                )
                slack = 1e-6 * length
                if widest <= region["Radius"] * 1000.0 + slack and any(
                    -slack <= height <= length + slack for height in heights
                ):
                    self.turned.append(
                        (part, own, whole, above.inverse(), start, axis, region["Turning"])
                    )
                    break

    def _mechanism(self):
        """The assembly whose run this is, its parts' placements kept."""
        simulation = getattr(self.frames.study, "Mechanism", None)
        if simulation is None or not self.frames.valid:
            return
        assembly = None
        for obj in simulation.InListRecursive:
            if obj.isDerivedFrom("Assembly::AssemblyObject"):
                assembly = obj
                break
        if assembly is None:
            return
        try:
            import UtilsAssembly

            if not assembly.loadSimulationResults(simulation):
                return
            times = list(assembly.getSimulationResults().get("Times", []))
        except Exception:
            return
        # the same run: it ends where the fluid's does, to a frame
        step = self.frames.times[1] - self.frames.times[0] if len(self.frames) > 1 else 0.0
        if not times or abs(times[-1] - self.frames.times[-1]) > max(step, 1e-9):
            return
        self.assembly = assembly
        self.placed = UtilsAssembly.saveAssemblyPartsPlacements(assembly)

    def show(self, index):
        """The parts where the frame has them."""
        if self.assembly is not None:
            self.assembly.updateForTime(self.frames.times[index])
            self.moved = True
            return
        if not self.parts and not self.turned:
            return
        import math

        for part, _own, whole, down, start, axis, turning in self.turned:
            turn = App.Placement(
                App.Vector(),
                App.Rotation(axis, math.degrees(turning * self.frames.times[index])),
                start,
            )
            part.Placement = down.multiply(turn.multiply(whole))
        motions = self.frames.motions(index) if self.parts else []
        for at, part, _own, whole, down in self.parts:
            if at < len(motions):
                part.Placement = down.multiply(motions[at].multiply(whole))
        self.moved = True

    def restore(self):
        """The parts where they stood."""
        if not self.moved:
            return
        if self.assembly is not None:
            import UtilsAssembly

            try:
                UtilsAssembly.restoreAssemblyPartsPlacements(self.assembly, self.placed)
            except Exception:
                pass
            self.moved = False
            return
        for _at, part, own, _whole, _down in self.parts:
            try:
                part.Placement = own
            except Exception:
                pass
        for entry in self.turned:
            try:
                entry[0].Placement = entry[1]
            except Exception:
                pass
        self.moved = False


class FrameView:
    """One frame in the scene: under the node given, or the active 3D view's
    scene graph. Particles are points of a size on the screen; a surface is
    lit triangles; a closed surface with its normals is a smooth body, and
    a body of water to a renderer that draws one (the bgfx renderer with
    its water surface on: refraction, reflection, the light in its depth).
    The spray of a body is fine pale points, half seen through: thrown
    water at a particle's size is mist to the eye, not so many balls."""

    MIST = (0.85, 0.92, 1.0)
    MIST_SIZE = 1.0
    MIST_TRANSPARENCY = 0.75

    PARTICLES = 0
    SURFACE = 1
    BODY = 2
    FIELD = 3

    def __init__(self, parent=None, color=WATER, pointSize=4.0, water=True):
        self.parent = parent
        self.color = color
        self.pointSize = pointSize
        self.water = water
        self.normals = None
        self.body = None
        self.root = None
        self.coords = None
        self.points = None
        self.faces = None
        self.switch = None
        self.mistCoords = None
        self.mist = None
        self.colors = None
        self.field = None

    def _parent(self):
        if self.parent is not None:
            return self.parent
        import FreeCADGui as Gui

        view = Gui.ActiveDocument.ActiveView if Gui.ActiveDocument else None
        if view is None or not hasattr(view, "getSceneGraph"):
            return None
        self.parent = view.getSceneGraph()
        return self.parent

    def _build(self):
        from pivy import coin

        parent = self._parent()
        if parent is None:
            return False
        self.root = coin.SoSeparator()
        material = coin.SoMaterial()
        material.diffuseColor = self.color
        material.ambientColor = tuple(0.4 * c for c in self.color)
        material.specularColor = (0.3, 0.3, 0.3)
        material.shininess = 0.6
        self.coords = coin.SoCoordinate3()
        # particles: unlit points
        particles = coin.SoSeparator()
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        style = coin.SoDrawStyle()
        style.pointSize = self.pointSize
        self.points = coin.SoPointSet()
        for node in (light, style, self.points):
            particles.addChild(node)
        # a surface: seen from both sides
        surface = coin.SoSeparator()
        hints = coin.SoShapeHints()
        # an open sheet, lit on both its sides: Coin lights both only when
        # it is told an ordering and that the shape is no solid
        hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
        hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE
        hints.creaseAngle = 0.8
        self.faces = coin.SoIndexedFaceSet()
        for node in (hints, self.faces):
            surface.addChild(node)
        # a closed surface with a normal a point: a smooth body, one side
        body = coin.SoSeparator()
        hints = coin.SoShapeHints()
        hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
        hints.shapeType = coin.SoShapeHints.SOLID
        self.normals = coin.SoNormal()
        binding = coin.SoNormalBinding()
        binding.value = coin.SoNormalBinding.PER_VERTEX_INDEXED
        self.body = coin.SoIndexedFaceSet()
        for node in (hints, self.waterNode(), self.normals, binding, self.body):
            if node is not None:
                body.addChild(node)
        # a field: the faces in the colours of the values at their corners
        field = coin.SoSeparator()
        hints = coin.SoShapeHints()
        hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
        hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE
        hints.creaseAngle = 0.8
        self.colors = coin.SoMaterial()
        self.colors.specularColor = (0.1, 0.1, 0.1)
        binding = coin.SoMaterialBinding()
        binding.value = coin.SoMaterialBinding.PER_VERTEX_INDEXED
        self.field = coin.SoIndexedFaceSet()
        for node in (hints, self.colors, binding, self.field):
            field.addChild(node)
        self.switch = coin.SoSwitch()
        self.switch.addChild(particles)
        self.switch.addChild(surface)
        self.switch.addChild(body)
        self.switch.addChild(field)
        for node in (material, self.coords, self.switch):
            self.root.addChild(node)
        # the spray: unlit points of their own colour
        spray = coin.SoSeparator()
        pale = coin.SoMaterial()
        pale.diffuseColor = self.MIST
        pale.emissiveColor = tuple(0.3 * c for c in self.MIST)
        pale.transparency = self.MIST_TRANSPARENCY
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        style = coin.SoDrawStyle()
        style.pointSize = self.MIST_SIZE
        self.mistCoords = coin.SoCoordinate3()
        self.mist = coin.SoPointSet()
        self.mist.numPoints = 0
        for node in (pale, light, style, self.mistCoords, self.mist):
            spray.addChild(node)
        self.root.addChild(spray)
        parent.addChild(self.root)
        return True

    def waterNode(self):
        """The node that says the shape after it is a body of water, to the
        renderer that knows of one; None where there is no such node (no
        GUI) or water was not asked for."""
        from pivy import coin

        if not self.water:
            return None
        kind = coin.SoType.fromName("SoFCRenderMaterial")
        if kind.isBad() or not kind.canCreateInstance():
            return None
        node = kind.createInstance()
        # by name: the node is the GUI's own and pivy knows only its base
        node.set("water TRUE waterDensity 0")
        return node

    def show(self, points, triangles=None, normals=None, spray=None):
        """Draws the points (n, 3): as a surface when there are triangles
        (m, 3), as a closed body when there are the points' normals (n, 3)
        too, and the body's spray (k, 3) as mist; what was drawn before is
        replaced. False without a view."""
        import numpy

        if self.root is None and not self._build():
            return False
        count = 0
        if spray is not None and len(spray):
            spray = numpy.ascontiguousarray(spray, dtype=numpy.float32).reshape(-1, 3)
            count = len(spray)
            self.mistCoords.point.setNum(count)
            self.mistCoords.point.setValues(0, count, spray)
        self.mist.numPoints = count
        points = numpy.ascontiguousarray(points, dtype=numpy.float32).reshape(-1, 3)
        count = len(points)
        self.coords.point.setNum(count)
        if count:
            self.coords.point.setValues(0, count, points)
        if triangles is None:
            self.points.numPoints = count
            self.switch.whichChild = self.PARTICLES
            return True
        triangles = numpy.asarray(triangles, dtype=numpy.int32).reshape(-1, 3)
        index = numpy.full((len(triangles), 4), -1, dtype=numpy.int32)
        index[:, :3] = triangles
        index = index.reshape(-1)
        faces = self.faces if normals is None else self.body
        # the other sets keep nothing of an earlier frame
        other = self.body if normals is None else self.faces
        other.coordIndex.setNum(0)
        self.field.coordIndex.setNum(0)
        faces.coordIndex.setNum(len(index))
        if len(index):
            faces.coordIndex.setValues(0, len(index), index)
        if normals is None:
            self.switch.whichChild = self.SURFACE
            return True
        normals = numpy.ascontiguousarray(normals, dtype=numpy.float32).reshape(-1, 3)
        self.normals.vector.setNum(len(normals))
        if len(normals):
            self.normals.vector.setValues(0, len(normals), normals)
        self.switch.whichChild = self.BODY
        return True

    def showField(self, points, triangles, values, low, high):
        """Draws the triangles (m, 3) of the points (n, 3) in the colours of
        the values at the points (n,), 'low' the ramp's first colour and
        'high' its last; what was drawn before is replaced. False without a
        view."""
        import numpy

        if self.root is None and not self._build():
            return False
        self.mist.numPoints = 0
        points = numpy.ascontiguousarray(points, dtype=numpy.float32).reshape(-1, 3)
        count = len(points)
        self.coords.point.setNum(count)
        colors = colorsOf(values, low, high)
        self.colors.diffuseColor.setNum(len(colors))
        if count:
            self.coords.point.setValues(0, count, points)
            self.colors.diffuseColor.setValues(0, len(colors), colors)
        triangles = numpy.asarray(triangles, dtype=numpy.int32).reshape(-1, 3)
        index = numpy.full((len(triangles), 4), -1, dtype=numpy.int32)
        index[:, :3] = triangles
        index = index.reshape(-1)
        for other in (self.faces, self.body):
            other.coordIndex.setNum(0)
        self.field.coordIndex.setNum(len(index))
        if len(index):
            self.field.coordIndex.setValues(0, len(index), index)
        self.switch.whichChild = self.FIELD
        return True

    def count(self):
        return self.coords.point.getNum() if self.coords is not None else 0

    def remove(self):
        if self.root is not None and self.parent is not None:
            self.parent.removeChild(self.root)
        self.root = None
        self.coords = None


class CutView:
    """A cut through the fluid in the scene: its triangles in the colours
    of a value at their corners, its outline, and arrows of the flow. Under
    the node given, or the active 3D view's scene graph."""

    INK = (0.05, 0.05, 0.05)

    def __init__(self, parent=None):
        self.parent = parent
        self.root = None
        self.coords = None
        self.colors = None
        self.faces = None
        self.edgeCoords = None
        self.edges = None
        self.arrowCoords = None
        self.arrows = None

    def _build(self):
        from pivy import coin

        if self.parent is None:
            import FreeCADGui as Gui

            view = Gui.ActiveDocument.ActiveView if Gui.ActiveDocument else None
            if view is None or not hasattr(view, "getSceneGraph"):
                return False
            self.parent = view.getSceneGraph()
        self.root = coin.SoSeparator()
        # the values are read off the colours: no light changes them, and
        # the lines over the faces are not to fight them for the depth
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        faces = coin.SoSeparator()
        offset = coin.SoPolygonOffset()
        hints = coin.SoShapeHints()
        hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
        hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE
        self.coords = coin.SoCoordinate3()
        self.colors = coin.SoMaterial()
        binding = coin.SoMaterialBinding()
        binding.value = coin.SoMaterialBinding.PER_VERTEX_INDEXED
        self.faces = coin.SoIndexedFaceSet()
        for node in (offset, hints, self.coords, self.colors, binding, self.faces):
            faces.addChild(node)
        lines = coin.SoSeparator()
        ink = coin.SoMaterial()
        ink.diffuseColor = self.INK
        style = coin.SoDrawStyle()
        style.lineWidth = 1.5
        self.edgeCoords = coin.SoCoordinate3()
        self.edges = coin.SoLineSet()
        self.arrowCoords = coin.SoCoordinate3()
        self.arrows = coin.SoIndexedLineSet()
        for node in (ink, style, self.edgeCoords, self.edges, self.arrowCoords, self.arrows):
            lines.addChild(node)
        for node in (light, faces, lines):
            self.root.addChild(node)
        self.parent.addChild(self.root)
        return True

    def show(self, cut, values, low, high, arrows=None):
        """Draws the cut in the colours of the values at its points (n,),
        'low' the ramp's first colour and 'high' its last, and the arrows
        given as arrowsOf() makes them; what was drawn before is replaced.
        False without a view."""
        import numpy

        if self.root is None and not self._build():
            return False
        points = numpy.ascontiguousarray(cut.points, dtype=numpy.float32).reshape(-1, 3)
        colors = colorsOf(values, low, high)
        self.coords.point.setNum(len(points))
        self.colors.diffuseColor.setNum(len(colors))
        if len(points):
            self.coords.point.setValues(0, len(points), points)
            self.colors.diffuseColor.setValues(0, len(colors), colors)
        index = numpy.full((len(cut.triangles), 4), -1, dtype=numpy.int32)
        index[:, :3] = cut.triangles
        index = index.reshape(-1)
        self.faces.coordIndex.setNum(len(index))
        if len(index):
            self.faces.coordIndex.setValues(0, len(index), index)
        outline = numpy.ascontiguousarray(cut.outline, dtype=numpy.float32).reshape(-1, 3)
        self.edgeCoords.point.setNum(len(outline))
        self.edges.numVertices.setNum(len(outline) // 2)
        if len(outline):
            self.edgeCoords.point.setValues(0, len(outline), outline)
            self.edges.numVertices.setValues(
                0, len(outline) // 2, numpy.full(len(outline) // 2, 2, dtype=numpy.int32)
            )
        tips, strokes = arrows if arrows is not None else arrowsOf(cut, 1, 0.0)
        self.arrowCoords.point.setNum(len(tips))
        self.arrows.coordIndex.setNum(len(strokes))
        if len(strokes):
            self.arrowCoords.point.setValues(0, len(tips), tips)
            self.arrows.coordIndex.setValues(0, len(strokes), strokes)
        return True

    def count(self):
        return self.coords.point.getNum() if self.coords is not None else 0

    def arrowCount(self):
        """How many arrows are drawn: each is seven places of its lines."""
        return self.arrows.coordIndex.getNum() // 7 if self.arrows is not None else 0

    def remove(self):
        if self.root is not None and self.parent is not None:
            self.parent.removeChild(self.root)
        self.root = None
        self.coords = None
        self.arrows = None


class TracerView:
    """Tracers in the scene: points in the colours of how fast the fluid
    carries them, and the paths they go by as faint lines. Under the node
    given, or the active 3D view's scene graph."""

    FAINT = (0.45, 0.45, 0.45)

    def __init__(self, parent=None, pointSize=4.0):
        self.parent = parent
        self.pointSize = pointSize
        self.root = None
        self.coords = None
        self.colors = None
        self.points = None
        self.lineCoords = None
        self.lines = None

    def _build(self):
        from pivy import coin

        if self.parent is None:
            import FreeCADGui as Gui

            view = Gui.ActiveDocument.ActiveView if Gui.ActiveDocument else None
            if view is None or not hasattr(view, "getSceneGraph"):
                return False
            self.parent = view.getSceneGraph()
        self.root = coin.SoSeparator()
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        lines = coin.SoSeparator()
        faint = coin.SoMaterial()
        faint.diffuseColor = self.FAINT
        faint.transparency = 0.6
        self.lineCoords = coin.SoCoordinate3()
        self.lines = coin.SoLineSet()
        for node in (faint, self.lineCoords, self.lines):
            lines.addChild(node)
        dots = coin.SoSeparator()
        style = coin.SoDrawStyle()
        style.pointSize = self.pointSize
        self.coords = coin.SoCoordinate3()
        self.colors = coin.SoMaterial()
        binding = coin.SoMaterialBinding()
        binding.value = coin.SoMaterialBinding.PER_VERTEX
        self.points = coin.SoPointSet()
        for node in (style, self.coords, self.colors, binding, self.points):
            dots.addChild(node)
        for node in (light, lines, dots):
            self.root.addChild(node)
        self.parent.addChild(self.root)
        return True

    def showPaths(self, paths):
        """Draws the lines the tracers go by; None or no paths: none. False
        without a view."""
        import numpy

        if self.root is None and not self._build():
            return False
        points, counts = paths.lines() if paths is not None else ((), ())
        points = numpy.ascontiguousarray(points, dtype=numpy.float32).reshape(-1, 3)
        self.lineCoords.point.setNum(len(points))
        self.lines.numVertices.setNum(len(counts))
        if len(points):
            self.lineCoords.point.setValues(0, len(points), points)
            self.lines.numVertices.setValues(0, len(counts), counts)
        return True

    def show(self, points, speeds, low, high):
        """Draws the tracers at the points (n, 3) in the colours of the
        speeds (n,), 'low' the ramp's first colour and 'high' its last;
        those drawn before are replaced. False without a view."""
        import numpy

        if self.root is None and not self._build():
            return False
        points = numpy.ascontiguousarray(points, dtype=numpy.float32).reshape(-1, 3)
        colors = colorsOf(speeds, low, high)
        self.coords.point.setNum(len(points))
        self.colors.diffuseColor.setNum(max(len(colors), 1))
        if len(points):
            self.coords.point.setValues(0, len(points), points)
            self.colors.diffuseColor.setValues(0, len(colors), colors)
        self.points.numPoints = len(points)
        return True

    def count(self):
        return self.points.numPoints.getValue() if self.points is not None else 0

    def lineCount(self):
        return self.lines.numVertices.getNum() if self.lines is not None else 0

    def remove(self):
        if self.root is not None and self.parent is not None:
            self.parent.removeChild(self.root)
        self.root = None
        self.points = None
        self.lines = None


# From the least to the most: Google's Turbo, a rainbow whose brightness
# goes evenly, at eleven places of it.
RAMP = (
    (0.190, 0.072, 0.232),
    (0.271, 0.345, 0.796),
    (0.259, 0.596, 0.997),
    (0.118, 0.812, 0.839),
    (0.165, 0.949, 0.624),
    (0.467, 0.996, 0.341),
    (0.741, 0.957, 0.204),
    (0.953, 0.796, 0.200),
    (0.992, 0.561, 0.141),
    (0.906, 0.290, 0.051),
    (0.647, 0.086, 0.004),
)


def colorsOf(values, low, high):
    """A colour for each value, (n, 3) float32: the ramp's first at 'low'
    and under, its last at 'high' and over."""
    import numpy

    values = numpy.asarray(values, dtype=numpy.float64)
    span = high - low
    share = (values - low) / span if span > 0.0 else numpy.zeros(len(values))
    share = numpy.clip(numpy.nan_to_num(share), 0.0, 1.0)
    ramp = numpy.array(RAMP)
    at = numpy.linspace(0.0, 1.0, len(ramp))
    colors = numpy.stack([numpy.interp(share, at, ramp[:, k]) for k in range(3)], axis=1)
    return numpy.ascontiguousarray(colors, dtype=numpy.float32)


def rangeOf(values):
    """The least and the most of a field's values; (0, 0) of none."""
    if len(values) == 0:
        return 0.0, 0.0
    return float(values.min()), float(values.max())


def speedOf(velocity):
    """The lengths of the velocities (n, 3): (n,)."""
    import numpy

    velocity = numpy.asarray(velocity, dtype=numpy.float64).reshape(-1, 3)
    return numpy.sqrt((velocity**2).sum(axis=1))


def behind(points, triangles, base, normal):
    """The triangles (m, 3) with no corner of the points (n, 3) past the
    plane through 'base' on the side its 'normal' points to: what is left
    of the faces when the fluid is cut open there."""
    import numpy

    points = numpy.asarray(points, dtype=numpy.float64).reshape(-1, 3)
    triangles = numpy.asarray(triangles, dtype=numpy.int32).reshape(-1, 3)
    off = (points - numpy.array(tuple(base))) @ numpy.array(tuple(normal))
    return triangles[(off[triangles] <= 1e-6).all(axis=1)]


def seedsAt(points, velocity, middle, direction, cell, count):
    """Where to let tracers go at an inlet: of the cells' centres, points
    (n, 3) in mm with the velocity there (n, 3), those within a cell of the
    plane through 'middle' (mm) across 'direction' where the fluid goes the
    inlet's way -- the first cells inside the opening -- thinned evenly to
    some 'count' of them. (m, 3) float32; none when no cell is there."""
    import numpy

    points = numpy.asarray(points, dtype=numpy.float32).reshape(-1, 3)
    way = numpy.asarray(direction, dtype=numpy.float64)
    way = way / max(float(numpy.linalg.norm(way)), 1.0e-30)
    past = (points - numpy.asarray(middle, dtype=numpy.float64)) @ way
    going = numpy.asarray(velocity, dtype=numpy.float64).reshape(-1, 3) @ way
    first = points[(past > 0.0) & (past < cell) & (going > 0.0)]
    if len(first) <= count or count <= 0:
        return numpy.ascontiguousarray(first)
    return numpy.ascontiguousarray(
        first[numpy.linspace(0, len(first) - 1, count).round().astype(int)]
    )


def seedsAlong(points, origin, direction, cell, count):
    """Where to let tracers go along a line of sight, from 'origin' (mm)
    along 'direction', through the fluid whose cells' centres are points
    (n, 3) in mm, 'cell' their side: places on the line at the depths of
    the cells it passes through, thinned evenly to 'count' of them, the
    first met first. (m, 3) float32; none where the line misses the fluid."""
    import numpy

    none = numpy.zeros((0, 3), dtype=numpy.float32)
    points = numpy.asarray(points, dtype=numpy.float64).reshape(-1, 3)
    start = numpy.asarray(tuple(origin), dtype=numpy.float64)
    way = numpy.asarray(tuple(direction), dtype=numpy.float64)
    length = float(numpy.linalg.norm(way))
    if not len(points) or not length > 0.0 or not cell > 0.0:
        return none
    way = way / length
    off = points - start
    depth = off @ way
    aside = numpy.sqrt(numpy.maximum((off * off).sum(axis=1) - depth * depth, 0.0))
    # the cells whose centres the line passes within half a side of, or
    # with none so near the nearest within the cell's half diagonal
    passed = aside <= 0.5 * cell
    if not passed.any():
        passed = aside <= 0.87 * cell
    if not passed.any():
        return none
    layer = numpy.floor(depth[passed] / cell).astype(numpy.int64)
    exact = numpy.array([depth[passed][layer == d].mean() for d in numpy.unique(layer)])
    if 0 < count < len(exact):
        exact = exact[numpy.linspace(0, len(exact) - 1, count).round().astype(int)]
    return numpy.ascontiguousarray((start + exact[:, None] * way).astype(numpy.float32))


def sightOnPlane(origin, direction, base, normal):
    """Where a line of sight from 'origin' along 'direction' meets the
    plane through 'base' across 'normal', an App.Vector; None when it goes
    along the plane or the plane is behind."""
    origin, direction = App.Vector(*tuple(origin)), App.Vector(*tuple(direction))
    base, normal = App.Vector(*tuple(base)), App.Vector(*tuple(normal))
    closing = direction.dot(normal)
    if abs(closing) < 1.0e-12 * max(direction.Length * normal.Length, 1.0e-30):
        return None
    along = (base - origin).dot(normal) / closing
    if along < 0.0:
        return None
    return origin + direction * along


def seedsAbout(points, place, normal, cell):
    """Where to let tracers go at a place (mm) on a plane across 'normal':
    the place and one a cell's side from it each way in the plane, those
    of them in the fluid -- within a cell's half diagonal of one of the
    cells' centres, points (n, 3). (m, 3) float32, the place first."""
    import numpy

    none = numpy.zeros((0, 3), dtype=numpy.float32)
    points = numpy.asarray(points, dtype=numpy.float64).reshape(-1, 3)
    across = numpy.asarray(tuple(normal), dtype=numpy.float64)
    length = float(numpy.linalg.norm(across))
    if not len(points) or not length > 0.0:
        return none
    across = across / length
    other = numpy.eye(3)[int(numpy.abs(across).argmin())]
    one = numpy.cross(across, other)
    one = one / numpy.linalg.norm(one)
    two = numpy.cross(across, one)
    middle = numpy.asarray(tuple(place), dtype=numpy.float64)
    asked = [middle] + [middle + cell * step for step in (one, -one, two, -two)]
    kept = [
        at for at in asked if float(((points - at) ** 2).sum(axis=1).min()) <= (0.87 * cell) ** 2
    ]
    if not kept:
        return none
    return numpy.ascontiguousarray(numpy.array(kept, dtype=numpy.float32))


def facingAway(points, triangles, looking):
    """Of the triangles (m, 3) of a closed surface wound outwards, those
    that face away from one who looks along 'looking': the walls on the
    other side of the fluid, with what is inside it seen before them."""
    import numpy

    points = numpy.asarray(points, dtype=numpy.float64).reshape(-1, 3)
    triangles = numpy.asarray(triangles, dtype=numpy.int32).reshape(-1, 3)
    if not len(triangles):
        return triangles
    a, b, c = (points[triangles[:, k]] for k in range(3))
    out = numpy.cross(b - a, c - a)
    return triangles[out @ numpy.asarray(tuple(looking), dtype=numpy.float64) > 0.0]


def arrowsEvery(cut, across=30):
    """Every how many points of the cut's grid an arrow is drawn for some
    'across' arrows along its longer side: a whole number of its largest
    squares, whose corners are the points had everywhere."""
    if len(cut) == 0:
        return cut.coarsest
    span = int((cut.grid.max(axis=0) - cut.grid.min(axis=0)).max()) + 1
    every = max(int(round(span / float(across))), 1)
    return -(-every // cut.coarsest) * cut.coarsest


def arrowsOf(cut, every, fastest):
    """Arrows of the cut's velocities at every 'every'th point of its grid
    each way, the fastest 'fastest' long, mm: their points (k, 3) float32
    and, for a set of lines, the places of each line's points with -1
    after it. An arrow is its shaft and a head of two strokes; where the
    fluid stands still there is none."""
    import numpy

    none = numpy.zeros((0, 3), dtype=numpy.float32), numpy.zeros(0, dtype=numpy.int32)
    if len(cut) == 0:
        return none
    speed = cut.speed()
    most = float(speed.max())
    every = max(int(every), 1)
    taken = ((cut.grid % every) == 0).all(axis=1) & (speed > 1e-3 * most)
    if most <= 0.0 or not fastest > 0.0 or not taken.any():
        return none
    start = cut.points[taken].astype(numpy.float64)
    shaft = cut.velocity[taken].astype(numpy.float64) * (fastest / most)
    tip = start + shaft
    # the head's strokes lie across the shaft: in the plane where the flow
    # is in it, and for a flow straight through the plane, along the grid
    lengths = numpy.sqrt((shaft**2).sum(axis=1))[:, None]
    along = shaft / lengths
    side = numpy.cross(along, cut.normal())
    flat = numpy.sqrt((side**2).sum(axis=1)) < 0.2
    side[flat] = numpy.cross(along[flat], cut.axis())
    side /= numpy.sqrt((side**2).sum(axis=1))[:, None]
    back = tip - 0.3 * shaft
    left = back + 0.12 * lengths * side
    right = back - 0.12 * lengths * side
    count = len(start)
    points = numpy.concatenate([start, tip, left, right]).astype(numpy.float32)
    at = numpy.arange(count, dtype=numpy.int32)
    lines = numpy.stack(
        [
            at,
            at + count,
            numpy.full(count, -1, dtype=numpy.int32),
            at + 2 * count,
            at + count,
            at + 3 * count,
            numpy.full(count, -1, dtype=numpy.int32),
        ],
        axis=1,
    ).reshape(-1)
    return points, lines


def cutPlane(low, high, axis, share):
    """The plane across an axis (0 x, 1 y, 2 z) of the box from 'low' to
    'high', a 'share' of the way along it from 0 to 1: its base and what it
    lies across. Kept off the box's very ends, where it would cut nothing."""
    share = min(max(share, 0.002), 0.998)
    base = [(low[k] + high[k]) / 2.0 for k in range(3)]
    base[axis] = low[axis] + share * (high[axis] - low[axis])
    normal = [0.0, 0.0, 0.0]
    normal[axis] = 1.0
    return App.Vector(*base), App.Vector(*normal)


def flowText(flow):
    """What goes through an opening, m^3/s, in a unit that reads."""
    litres = flow * 1000.0
    if abs(litres) >= 1.0:
        return "{:.4g} l/s".format(litres)
    return "{:.4g} ml/s".format(litres * 1000.0)


# A pipe's flow stays in layers under a Reynolds number of some 2300.
LAYERED_UNDER = 2300.0
# The wall model of a turbulent flow is in its range when the first cell at
# a wall is some 30 wall units from it or more; under that, in the pipes
# measured (docs/FluidSimulation.md sec 14.6), the friction was 10% off.
WALL_UNITS_FROM = 30.0
# and no more than some 1000: at 1370 the one pipe measured was 6% off.
WALL_UNITS_TO = 1000.0
# With layers at the walls the first cell is meant at a third of a wall
# unit; at one, on a pipe meshed perfectly, the friction was 3% to 5% under
# (sec 14.15).
LAYERS_UNDER = 1.0


# A fluid whose warmth changes its weight is reckoned with one density, one
# viscosity and one expansion, its weight changing in a straight line with
# its temperature (Boussinesq's way): fair while the change is a small part
# of the weight. A tenth is the mark commonly given; what the fluid's other
# properties do over the same kelvins the results do not know.
WEIGHT_CHANGE_UNDER = 0.1


def warmthDoubts(results):
    """What the kelvins between a run's coolest and warmest fluid have
    against the way its warmth changed its weight, a sentence for the
    user; none of a run whose warmth did not, or that kept no
    temperatures."""
    warmth = results.get("Warmth")
    if not results.get("Buoyancy") or not warmth:
        return []
    apart = warmth[1] - warmth[0]
    change = (results.get("Expansion") or 0.0) * apart
    if change <= WEIGHT_CHANGE_UNDER:
        return []
    return [
        translate(
            "Fluid",
            "The fluid's warmest and coolest were {:.3g} K apart, which changes its "
            "weight by {:.0%}: the run took the change as small, with one density, "
            "viscosity and expansion for all of it (over {:.0%} is not to be trusted). "
            "Bring the temperatures closer together.",
        ).format(apart, change, WEIGHT_CHANGE_UNDER)
    ]


def flowDoubts(results):
    """What a steady flow's Reynolds number and its cells at the walls have
    against the way its eddies were had, each a sentence for the user."""
    found = []
    reynolds = results.get("Reynolds") or 0.0
    turbulent = results.get("Turbulence", "Laminar") != "Laminar"
    # through time a flow with no eddies modelled has its own, as far as
    # the cells show them: nothing is said of that one
    if not results.get("Steady") and not turbulent:
        return found
    if not turbulent and reynolds > LAYERED_UNDER:
        found.append(
            translate(
                "Fluid",
                "The study took the flow as in layers, and its Reynolds number is "
                "{:.0f}: over some {:.0f} a flow does not stay in layers, and the "
                "pressures shown here are not its own. Set the study's flow to turbulent.",
            ).format(reynolds, LAYERED_UNDER)
        )
    if turbulent and 0.0 < reynolds < LAYERED_UNDER:
        found.append(
            translate(
                "Fluid",
                "The study took the flow as turbulent, and its Reynolds number is "
                "{:.0f}: under some {:.0f} a flow stays in layers, and the pressures "
                "shown here are not its own. Set the study's flow to laminar.",
            ).format(reynolds, LAYERED_UNDER)
        )
    units = results.get("WallUnits")
    if turbulent and units and results.get("WallLayers"):
        if units[2] > LAYERS_UNDER:
            found.append(
                translate(
                    "Fluid",
                    "The layers of cells at the walls are too thick for the flow there "
                    "was: their first cells are {:.1f} wall units from the wall in the "
                    "mean, and over {:.0f} the friction can be a twentieth off. They were "
                    "sized by the inlet's flow; a faster flow inside needs them thinner.",
                ).format(units[2], LAYERS_UNDER)
            )
        return found
    if turbulent and units and units[2] < WALL_UNITS_FROM:
        found.append(
            translate(
                "Fluid",
                "The cells at the walls are too fine for the wall model of a "
                "turbulent flow: they are {:.0f} wall units from the wall in the "
                "mean ({:.0f} to {:.0f}), and under {:.0f} the friction can be a "
                "tenth off. A resolution some {:.1f} times coarser is in its range.",
            ).format(
                units[2],
                units[0],
                units[1],
                WALL_UNITS_FROM,
                max(2.0 * WALL_UNITS_FROM / max(units[2], 1.0e-9), 1.1),
            )
        )
    if turbulent and units and units[2] > WALL_UNITS_TO:
        found.append(
            translate(
                "Fluid",
                "The cells at the walls are too coarse for the wall model of a "
                "turbulent flow: they are {:.0f} wall units from the wall in the "
                "mean ({:.0f} to {:.0f}), and over {:.0f} the friction can be more "
                "than a twentieth off. A resolution some {:.1f} times finer is in "
                "its range.",
            ).format(units[2], units[0], units[1], WALL_UNITS_TO, units[2] / (0.5 * WALL_UNITS_TO))
        )
    return found


# A flow through time is slowed by its smallest cell: said when the solver's
# steps are under a quarter of what cells all of the study's resolution would
# let it take. In the one case measured (docs/FluidSimulation.md sec 14.12)
# a cell 14 times longer than thick left the steps a tenth as long.
STEP_HELD_UNDER = 0.25


def stepHeld(results):
    """Of a flow through time: the step the solver took and the step cells
    all of the study's resolution would have let it take, s, each the
    middle one of the run's later half. None when the solver did not say."""
    steps = [pair for pair in (results.get("Steps") or []) if pair[0] > 0.0 and pair[1] > 0.0]
    steps = steps[len(steps) // 2 :]
    if not steps:
        return None
    taken = sorted(pair[0] for pair in steps)[len(steps) // 2]
    even = sorted(pair[1] for pair in steps)[len(steps) // 2]
    return taken, even


def stepDoubts(results):
    """What the steps of a flow through time say of its mesh: a sentence
    for the user when some cell held them far under the rest's."""
    held = stepHeld(results)
    if held is None or held[0] >= STEP_HELD_UNDER * held[1]:
        return []
    return [
        translate(
            "Fluid",
            "The solver took steps of {:.2g} s, where cells all of the study's "
            "resolution would let it take {:.2g} s: some cell of the mesh is far "
            "smaller or thinner than the rest, and the run took some {:.0f} times "
            "as long for it. The results are not worse for it.",
        ).format(held[0], held[1], held[1] / held[0])
    ]


# A flow through time has come to its cycle, or to rest, when what a
# monitor reaches in the run's last eighth is what it reached in the eighth
# before: to this share of the largest value the monitors of its unit still
# reach (docs/FluidSimulation.md sec 14.24)
CYCLE_WITHIN = FluidApp.CycleWithin
CYCLE_SAMPLES = FluidApp.CycleSamples


def cycleChange(values, scale):
    """How far a monitor's values through time were from their cycle, or
    from rest, when the run ended, as a share of 'scale': what the highest
    and the lowest of the run's last eighth moved by from those of the
    eighth before, the larger of the two. Swings that keep their height
    give none whatever part of one the run ends in; a swing longer than an
    eighth of the run gives some, and the run is too short to say it has
    its cycle. None with too few samples to say, or no scale. The module's
    cycleChanges() is what works it out, as it does for a run going on."""
    values = [float(v) for v in values]
    if len(values) < CYCLE_SAMPLES or not scale or not scale > 0.0:
        return None
    # the module's is over the largest of the second half: put over 'scale'
    late = max(abs(v) for v in values[len(values) // 2 :])
    (change,) = FluidApp.cycleChanges([values], [0])
    return 0.0 if change is None else change * late / scale


def cycleDoubts(results):
    """Of a flow through time: the monitors that were still changing when
    the run ended, a sentence for the user."""
    if results.get("Steady") or not results.get("Steps"):
        return []
    monitors = results.get("Monitors") or []
    units = sorted({monitor.get("Unit", "") for monitor in monitors})
    changes = FluidApp.cycleChanges(
        [[float(v) for v in monitor.get("Values") or []] for monitor in monitors],
        [units.index(monitor.get("Unit", "")) for monitor in monitors],
    )
    worst = None
    for monitor, change in zip(monitors, changes):
        if change is not None and change > CYCLE_WITHIN and (worst is None or change > worst[0]):
            obj = monitor.get("Object")
            worst = (change, obj.Label if obj is not None else monitor.get("Source", ""))
    if worst is None:
        return []
    return [
        translate(
            "Fluid",
            "The flow was still changing when the run ended: {} moved by {:.0%} over "
            "its last eighth (over {:.0%} is not a flow come to its cycle, or to "
            "rest). What it shows at its end is not what it would settle to. Run it "
            "for longer.",
        ).format(worst[1], worst[0], CYCLE_WITHIN)
    ]


class Settling:
    """How far one field of a steady flow's solver was from settling at its
    last step: its name, its residual then and the mark it is held to; and
    from the last quarter of the steps how many it took to fall tenfold and
    how many more would take it to its mark at that rate -- None for both
    when there were too few steps to say. stalled: it fell too slowly to
    reach its mark in ten times the steps it had, or not at all."""

    def __init__(self, name, value, mark, tenfold=None, more=None, stalled=False):
        self.name = name
        self.value = value
        self.mark = mark
        self.tenfold = tenfold
        self.more = more
        self.stalled = stalled


# Fewer steps than these say nothing of a trend.
SETTLING_STEPS = 20


def residualsOf(found):
    """getResiduals()'s, or the results' Residuals, as (fields, marks, rows):
    rows (n, 1 + fields) float64, the step and then each field's."""
    import numpy

    if not found or not found.get("Fields"):
        return [], [], numpy.zeros((0, 1))
    fields = list(found["Fields"])
    rows = numpy.frombuffer(found["Rows"], dtype=numpy.float64).reshape(-1, len(fields) + 1)
    return fields, list(found["Marks"]), rows


def settling(found):
    """Each field of the residuals (residualsOf()) that was over its mark at
    the last step, as a Settling, in the fields' order."""
    import math

    import numpy

    fields, marks, rows = residualsOf(found)
    if not len(rows):
        return []
    run = float(rows[-1, 0])
    out = []
    for k, (name, mark) in enumerate(zip(fields, marks)):
        values = rows[:, k + 1]
        kept = ~numpy.isnan(values) & (values > 0.0)
        if mark is None or not kept.any():
            continue
        steps, values = rows[kept, 0], values[kept]
        value = float(values[-1])
        if value <= mark:
            continue
        field = Settling(name, value, mark)
        if len(steps) >= SETTLING_STEPS:
            last = steps >= steps[-1] - 0.25 * (steps[-1] - steps[0])
            if last.sum() < SETTLING_STEPS // 2:
                last[-(SETTLING_STEPS // 2) :] = True
            # decades a step, by the least squares through log10 of them
            slope = float(numpy.polyfit(steps[last], numpy.log10(values[last]), 1)[0])
            if slope < 0.0:
                field.tenfold = -1.0 / slope
                field.more = math.log10(value / mark) * field.tenfold
            if field.more is None or field.more > 10.0 * run:
                field.more = None
                field.stalled = True
        out.append(field)
    return out


def settlingDoubt(results):
    """What the panel says of a steady flow that had not settled."""
    import math

    times = results.get("Times") or [0.0]
    said = translate("Fluid", "The flow had not settled in the {:.0f} steps it was given.").format(
        times[-1]
    )
    fields = settling(results.get("Residuals"))
    if not fields:
        return (
            said
            + " "
            + translate(
                "Fluid",
                "The pressures and what goes through the openings may still be on their way. "
                "Give it more steps; a flow that never settles may be one that does not stay "
                "steady.",
            )
        )
    parts = [said]
    for field in fields:
        if field.stalled:
            parts.append(
                translate(
                    "Fluid", "{} stopped falling at {:.2g}, short of the {:.0e} it is held to."
                ).format(field.name, field.value, field.mark)
            )
        elif field.tenfold is not None:
            parts.append(
                translate(
                    "Fluid",
                    "{} is at {:.2g}, held to {:.0e}, and falls tenfold in some {:.0f} steps.",
                ).format(field.name, field.value, field.mark, round(field.tenfold, -1))
            )
        else:
            parts.append(
                translate("Fluid", "{} is at {:.2g}, held to {:.0e}.").format(
                    field.name, field.value, field.mark
                )
            )
    if any(field.stalled for field in fields):
        parts.append(
            translate(
                "Fluid",
                "More steps will not settle it. If the pressures and forces had stopped "
                "moving (the monitors), the flow is as steady as it gets on these cells; if "
                "they swing, it may be one that does not stay steady.",
            )
        )
    elif all(field.more is not None for field in fields):
        more = max(field.more for field in fields)
        total = int(math.ceil((times[-1] + more) / 500.0) * 500)
        parts.append(
            translate(
                "Fluid", "Some {:.0f} more steps should settle it: give it {} in all."
            ).format(max(round(more, -2), 100.0), total)
        )
    else:
        parts.append(translate("Fluid", "Give it more steps."))
    return " ".join(parts)


def videoLabels(
    times, steps, steady, stepText=", the solver's step {} s", steadyText="step {}"
):
    """A saved video's label for each frame, written so its length does
    not jump from picture to picture: every time with the same decimals
    (as many as tell the frames apart), every step of the solver in one
    form. steps are the solver's own at each frame (0 where none is
    known); a steady run counts steps."""
    if steady:
        return [steadyText.format("%.0f" % time) for time in times]
    span = max((abs(time) for time in times), default=0.0) or 1.0
    decimals = 0
    while decimals < 9 and any(
        abs(round(time, decimals) - time) > 1.0e-6 * span for time in times
    ):
        decimals += 1
    known = [step for step in steps if step > 0.0]
    form = None
    if known:
        power = int(math.floor(math.log10(min(known))))
        # two figures of the smallest; a very small one in powers of ten
        if power >= 1:
            form = "%.0f"
        elif power >= -4:
            form = "%%.%df" % (1 - power)
        else:
            form = "%.1e"
    labels = []
    for index, time in enumerate(times):
        text = "%.*f s" % (decimals, time)
        if form and index < len(steps) and steps[index] > 0.0:
            text += stepText.format(form % steps[index])
        labels.append(text)
    return labels


def videoPlan(times, steady, kind, tracing, every=40, rate=0):
    """What a saved video of a study's frames is made of
    (docs/FluidSimulation.md sec 14.56): {"Mode", "Count", "Rate"}.

    "Frames": a picture of each frame, at the rate Play shows them -- a
    frame each output interval as the run had it, held to between 1 and 60
    a second, a flow's fields no slower than ten a second; a steady run's
    frames, which are steps and not seconds, five a second.

    "Tracers": of a steady flow with its tracers shown, the frame stays
    and the tracers go on: six rounds of them (one is let go at each seed
    every `every` ticks), 25 ticks a second as the panel plays them.

    `rate`, when not 0, is the frames' pictures a second in place of
    Play's: a run of thousandths of a second is over at once as Play has
    it."""
    if steady and tracing:
        return {"Mode": "Tracers", "Count": 6 * int(every), "Rate": 25}
    count = len(times)
    if rate:
        return {"Mode": "Frames", "Count": count, "Rate": max(1, min(int(rate), 60))}
    if steady:
        return {"Mode": "Frames", "Count": count, "Rate": 5}
    step = float(times[1] - times[0]) if count > 1 else 0.0
    if kind == "Fields":
        step = min(step, 0.1) if step > 0.0 else 0.1
    rate = int(round(1.0 / step)) if step > 0.0 else 25
    return {"Mode": "Frames", "Count": count, "Rate": max(1, min(rate, 60))}


def doubts(results):
    """What a run's own account of its energy has against its results, each
    a sentence for the user; none when it has nothing, or kept no account.
    Nothing found is not the results proved: a run on particles too coarse
    for the question keeps its account in order."""
    results = results or {}
    found = []
    if results.get("Steady") and not results.get("Settled"):
        found.append(settlingDoubt(results))
    found.extend(flowDoubts(results))
    found.extend(warmthDoubts(results))
    found.extend(stepDoubts(results))
    found.extend(cycleDoubts(results))
    energy = results.get("Energy")
    if not energy or not energy["Judged"]:
        return found
    if energy["Lagged"]:
        found.append(
            translate(
                "Fluid",
                "The mechanism's parts and the fluid did not keep step: {:.0%} of the "
                "energy that passed between them came from the coupling itself (over "
                "{:.0%} is not to be trusted). The parts may swing wider than they "
                "should, or never come to rest. Heavier parts or a coarser resolution "
                "keep step more easily.",
            ).format(energy["Made"], energy["MadeLimit"])
        )
    if energy["Rose"]:
        found.append(
            translate(
                "Fluid",
                "The fluid gained energy from nowhere: by {:.0%} of the most it ever "
                "moved with (over {:.0%} is not to be trusted). The run was coming "
                "apart. Try a finer resolution, or a shorter time between frames.",
            ).format(energy["Rise"], energy["RiseLimit"])
        )
    return found


def studyOf(obj):
    """The study an object is, or is a child of; None otherwise."""
    if obj is None:
        return None
    if obj.isDerivedFrom("Fluid::Study"):
        return obj
    for parent in obj.InList:
        if parent.isDerivedFrom("Fluid::Study") and obj in parent.Group:
            return parent
    return None


def activeStudy(selection=None):
    """The study to work on: the one selected, or a selected child's, else
    the document's only one."""
    doc = App.ActiveDocument
    if doc is None:
        return None
    for obj in selection or []:
        study = studyOf(obj)
        if study is not None:
            return study
    studies = [o for o in doc.Objects if o.isDerivedFrom("Fluid::Study")]
    return studies[0] if len(studies) == 1 else None


def solidsOf(objects):
    """Those of the objects that show a solid, in order."""
    import Part

    solids = []
    for obj in objects:
        if obj.isDerivedFrom("Fluid::Study") or studyOf(obj) is not None:
            continue
        try:
            shape = Part.getShape(obj)
        except Exception:
            continue
        if not shape.isNull() and shape.Solids:
            solids.append(obj)
    return solids


def makeStudy(doc, walls=()):
    """A new study with those parts as its walls."""
    study = doc.addObject("Fluid::Study", "FluidStudy")
    study.Label = translate("Fluid", "Fluid Study")
    study.Walls = list(walls)
    return study


def addFluid(study, volume):
    """The solid full of fluid when the study's run starts."""
    fluid = study.Document.addObject("Fluid::InitialFluid", "Fluid")
    fluid.Label = translate("Fluid", "Fluid in {}").format(volume.Label)
    fluid.Volume = volume
    study.Group = study.Group + [fluid]
    return fluid


def addBody(study, part, density):
    """The part as one the fluid moves, of that density (kg/m^3)."""
    body = study.Document.addObject("Fluid::FreeBody", "Body")
    body.Label = translate("Fluid", "{} moved by the fluid").format(part.Label)
    body.Part = part
    body.Density = App.Units.Quantity(density, "kg/m^3")
    study.Group = study.Group + [body]
    return body


def mechanismsOf(doc):
    """The document's Assembly simulations, which a study can run together
    with, in the document's order."""
    return [obj for obj in doc.Objects if obj.isDerivedFrom("Assembly::Simulation")]


def linkMechanism(study, simulation):
    """The study run together with that Assembly simulation, or with none:
    the parts the fluid moves are then the mechanism's. Linked, the
    simulation ends when the study does and keeps its frames on the same
    times, the two runs being one."""
    study.Mechanism = simulation
    if simulation is not None:
        simulation.TimeEnd = study.TimeEnd
        simulation.TimeStepOutput = study.OutputInterval


def openingName(face):
    """What an opening is called in a label: its face, or its rim's edges."""
    if isinstance(face, (list, tuple)):
        return translate("Fluid", "the rim {}").format("+".join(face))
    return face


def takeFluid(study, made):
    """Of a study whose fluid fills its space: the density and viscosity
    of what already says them there (an inlet, a free stream, a moving
    wall, a turning region) given to the one just made, since one fluid
    fills the space and a study naming two is refused
    (docs/FluidSimulation.md sec 14.45)."""
    if study.Analysis == "Free surface":
        return
    for other in study.Group:
        if other.TypeId in (
            "Fluid::Inlet",
            "Fluid::FreeStream",
            "Fluid::MovingWall",
            "Fluid::TurningRegion",
        ):
            made.Density = other.Density
            made.Viscosity = other.Viscosity
            return


def addInlet(study, part, face, speed=None, flowRate=None, pressure=None):
    """The face (by its name, 'Face2') of the part as one the fluid comes
    in through, out of the part's solid -- or, of a fluid that fills its
    space, the edges of an opening's rim (['Edge5']), closed by a lid the
    study makes (docs/FluidSimulation.md sec 14.19): at that speed (mm/s); or that flow
    rate (mm^3/s), the same speed all over the face; or, of a fluid that
    fills its space, pushed in by that total pressure (Pa over the
    surroundings'), what comes in being what the flow lets in. One of the
    three."""
    if sum(given is not None for given in (speed, flowRate, pressure)) != 1:
        raise ValueError("an inlet is given by one of its speed, its flow rate or its pressure")
    inlet = study.Document.addObject("Fluid::Inlet", "Inlet")
    inlet.Label = translate("Fluid", "Inlet at {} of {}").format(openingName(face), part.Label)
    inlet.Face = (part, face if isinstance(face, (list, tuple)) else [face])
    if flowRate is not None:
        inlet.Given = "Flow rate"
        inlet.FlowRate = App.Units.Quantity(flowRate, "mm^3/s")
    elif pressure is not None:
        inlet.Given = "Pressure"
        inlet.Pressure = App.Units.Quantity(pressure, "Pa")
    else:
        inlet.Velocity = App.Units.Quantity(speed, "mm/s")
    takeFluid(study, inlet)
    study.Group = study.Group + [inlet]
    return inlet


def addOutlet(study, part, face):
    """The face (by its name, 'Face2') of the part as one a steady flow
    leaves through, at the surroundings' pressure; or the edges of an
    opening's rim (['Edge5']), closed by a lid the study makes."""
    outlet = study.Document.addObject("Fluid::Outlet", "Outlet")
    outlet.Label = translate("Fluid", "Outlet at {} of {}").format(openingName(face), part.Label)
    outlet.Face = (part, face if isinstance(face, (list, tuple)) else [face])
    study.Group = study.Group + [outlet]
    return outlet


def addFreeStream(study, speed, direction=None, flat="No"):
    """The fluid streaming past the study's walls from far off, at that
    speed (mm/s) along direction (x by default; it may lean across the axes,
    sec 14.25): the study makes the box around them
    (docs/FluidSimulation.md sec 14.20). 'flat',
    'X', 'Y' or 'Z': a flow in a plane, the box as thick as the walls along
    that axis, and reaching 20 of their sizes upstream and to the sides
    rather than 5: a flow in a plane feels its box from further (sec
    14.22). A study of a free surface becomes one of a steady flow."""
    stream = study.Document.addObject("Fluid::FreeStream", "FreeStream")
    stream.Label = translate("Fluid", "Free stream")
    stream.Speed = App.Units.Quantity(speed, "mm/s")
    stream.Direction = direction if direction is not None else App.Vector(1, 0, 0)
    stream.Flat = flat
    if flat != "No":
        stream.Upstream = 20.0
        stream.Across = 20.0
    if study.Analysis == "Free surface":
        study.Analysis = "Steady flow"
    takeFluid(study, stream)
    study.Group = study.Group + [stream]
    return stream


def addMovingWall(study, part, face, speed, direction=None):
    """The face (by its name, 'Face2') of the part as one that moves along
    itself at that speed (mm/s), as a belt or a cavity's lid does: the fluid
    at it goes with it. The direction is along the face; with none given,
    along its longest straight edge."""
    wall = study.Document.addObject("Fluid::MovingWall", "MovingWall")
    wall.Label = translate("Fluid", "Moving wall at {} of {}").format(face, part.Label)
    wall.Face = (part, [face])
    wall.Speed = App.Units.Quantity(speed, "mm/s")
    if direction is None:
        direction = alongFace(part.getSubObject(face))
    wall.Direction = direction
    takeFluid(study, wall)
    study.Group = study.Group + [wall]
    return wall


def addTurningWall(study, part, face, revolutions, axis=None, centre=None):
    """The face (by its name, 'Face2') of the part as one that turns in
    itself, as a shaft's or a disc's does: so many revolutions a minute,
    right-handed about the axis, the fluid at it going with it
    (docs/FluidSimulation.md sec 14.34). With no axis given the face's own:
    a round face's, or a flat one's through its middle and square to it."""
    wall = study.Document.addObject("Fluid::MovingWall", "TurningWall")
    wall.Label = translate("Fluid", "Turning wall at {} of {}").format(face, part.Label)
    wall.Face = (part, [face])
    wall.Turns = True
    wall.Revolutions = revolutions
    if axis is None or centre is None:
        ownAxis, ownCentre = axisOfFace(part.getSubObject(face))
        axis = ownAxis if axis is None else axis
        centre = ownCentre if centre is None else centre
    wall.Axis = axis
    wall.Centre = centre
    takeFluid(study, wall)
    study.Group = study.Group + [wall]
    return wall


def addTurningRegion(study, part, revolutions):
    """The part, drawn as a cylinder, as a region of the fluid's space that
    turns about the cylinder's axis: so many revolutions a minute,
    right-handed about the axis as the part has it. The walls in it -- a
    stirrer's or a fan's blades -- turn with it. In a steady flow nothing
    moves in the picture, the flow being the one seen at one moment of the
    turn (docs/FluidSimulation.md sec 14.36); through time the cells turn
    (sec 14.44) and the parts with them (sec 14.48). The part is no wall
    of the study."""
    region = study.Document.addObject("Fluid::TurningRegion", "TurningRegion")
    region.Label = translate("Fluid", "Turning region {}").format(part.Label)
    region.Region = part
    region.Revolutions = revolutions
    takeFluid(study, region)
    study.Group = study.Group + [region]
    return region


def axisOfFace(face):
    """The axis a face would turn about in itself and a point of it: a
    round face's own, or a flat one's through its middle and square to it.
    None and None of a face with neither."""
    surface = face.Surface
    if surface.TypeId == "Part::GeomPlane":
        return surface.Axis, face.CenterOfMass
    try:
        return surface.Axis, surface.Center
    except AttributeError:
        pass
    try:
        return surface.Axis, surface.Location
    except AttributeError:
        return None, None


def alongFace(face):
    """The way along a face's longest straight edge, or x when it has none."""
    best = None
    for edge in face.Edges:
        if edge.Curve.TypeId == "Part::GeomLine" and (best is None or edge.Length > best.Length):
            best = edge
    if best is None:
        return App.Vector(1, 0, 0)
    way = best.Vertexes[-1].Point - best.Vertexes[0].Point
    # pointing the way of the axis it is nearest to
    biggest = max(range(3), key=lambda i: abs(way[i]))
    if way[biggest] < 0:
        way = -way
    return way.normalize()


def toggleSlides(study, faces):
    """Each face, (part, 'Face2'), among those the study's fluid slides
    along (its Slides) when it was not, and out of them when it was."""
    held = []
    for part, names in study.Slides:
        held += [(part, name) for name in names]
    for face in faces:
        if face in held:
            held.remove(face)
        else:
            held.append(face)
    parts = []
    for part, _name in held:
        if part not in parts:
            parts.append(part)
    study.Slides = [(part, tuple(n for p, n in held if p is part)) for part in parts]


def addHeatedWall(study, part, faces=None, temperature=None, heatFlux=None):
    """Faces (by their names, ['Face2']; none: all) of a wall of the study
    as heated (docs/FluidSimulation.md sec 14.27): held at a temperature
    (K), or giving the fluid a heat flux (W/m^2). The study then follows the
    fluid's heat."""
    wall = study.Document.addObject("Fluid::HeatedWall", "HeatedWall")
    wall.Label = translate("Fluid", "Heated wall of {}").format(part.Label)
    wall.Faces = (part, list(faces or []))
    if heatFlux is not None:
        wall.Given = "Heat flux"
        wall.HeatFlux = App.Units.Quantity(heatFlux, "W/m^2")
    else:
        wall.Given = "Temperature"
        if temperature is not None:
            wall.Temperature = App.Units.Quantity(temperature, "K")
    study.Heat = True
    study.Group = study.Group + [wall]
    return wall


def addSolidPart(study, part, conductivity=None):
    """A wall of the study as a solid part the heat goes through
    (docs/FluidSimulation.md sec 14.55), of that conductivity, W/(m K) --
    left out, a steel's 50. The fluid's temperature at the faces it touches
    is then found with the part's; a heated wall of the same part is of the
    part's other faces. The study then follows the fluid's heat."""
    solid = study.Document.addObject("Fluid::SolidPart", "SolidPart")
    solid.Label = translate("Fluid", "Solid part {}").format(part.Label)
    solid.Part = part
    if conductivity is not None:
        solid.Conductivity = App.Units.Quantity(conductivity, "W/m/K")
    study.Heat = True
    study.Group = study.Group + [solid]
    return solid


def addMonitor(study, kind, point):
    """A monitor of that kind ('Height', 'Pressure', 'Temperature') at a
    point."""
    monitor = study.Document.addObject("Fluid::Monitor", kind)
    monitor.Kind = kind
    monitor.Point = point
    study.Group = study.Group + [monitor]
    return monitor


def addForceMonitor(study, part, direction):
    """A monitor of the fluid's force on a wall of the study, along a
    direction."""
    monitor = study.Document.addObject("Fluid::Monitor", "Force")
    monitor.Label = translate("Fluid", "Force on {}").format(part.Label)
    monitor.Kind = "Force"
    monitor.Part = part
    monitor.Direction = direction
    study.Group = study.Group + [monitor]
    return monitor


def addTorqueMonitor(study, part, axis, point=None):
    """A monitor of the fluid's torque on a wall of the study, about the
    line through a point (mm; the origin with none given) along an axis,
    right-handed (docs/FluidSimulation.md sec 14.35)."""
    monitor = study.Document.addObject("Fluid::Monitor", "Torque")
    monitor.Label = translate("Fluid", "Torque on {}").format(part.Label)
    monitor.Kind = "Torque"
    monitor.Part = part
    monitor.Direction = axis
    monitor.Point = point if point is not None else App.Vector(0, 0, 0)
    study.Group = study.Group + [monitor]
    return monitor


def torqueAxis(study):
    """The line a new torque monitor is about, its direction and a point
    of it (mm): the study's first turning region's axis, or with none its
    first turning wall's, or with neither +Z through the origin."""
    for child in study.Group:
        if child.isDerivedFrom("Fluid::TurningRegion") and child.Region is not None:
            for face in child.Region.Shape.Faces:
                if face.Surface.TypeId == "Part::GeomCylinder":
                    return App.Vector(face.Surface.Axis), App.Vector(face.Surface.Center)
    for child in study.Group:
        if child.isDerivedFrom("Fluid::MovingWall") and child.Turns and child.Axis.Length > 0:
            return App.Vector(child.Axis).normalize(), App.Vector(child.Centre)
    return App.Vector(0, 0, 1), App.Vector(0, 0, 0)


def componentOf(part):
    """The assembly a part is in and the component of it the part is or is
    in, a child of the assembly; None and None of a part in none."""
    for parent in part.InListRecursive:
        if not parent.isDerivedFrom("Assembly::AssemblyObject"):
            continue
        for child in parent.Group:
            if child == part or part in child.OutListRecursive:
                return parent, child
    return None, None


def monitorLoad(monitor):
    """The applied load made of a monitor (loadFromMonitor), or None."""
    for obj in monitor.Document.Objects:
        if obj.isDerivedFrom("Assembly::AppliedLoad") and (
            getattr(obj, "FluidMonitor", "") == monitor.Name
        ):
            return obj
    return None


def monitorSettled(study, monitor):
    """What a monitor of a run says the fluid does to its part in the end:
    of a steady flow its last value, of a flow through time the mean over
    the later half of the run. None of a study with no results, or with
    none of this monitor's."""
    results = study.getResults()
    if not results or not results.get("Frames"):
        return None
    for entry in results.get("Monitors") or []:
        if entry.get("Object") == monitor and entry.get("Values"):
            values = [float(v) for v in entry["Values"]]
            if results.get("Steady"):
                return values[-1]
            later = values[len(values) // 2 :]
            return sum(later) / len(later)
    return None


def loadFromMonitor(monitor):
    """The fluid's force or torque on a part, as a force or torque monitor
    of a study that has run reports it, as an applied load on that part in
    its assembly (docs/FluidSimulation.md sec 14.37): made the first time,
    changed after. A torque is about the monitor's line; a force is put
    through the middle of the part's volume, where the fluid presses not
    being kept. The load is in the assembly's axes and turns with nothing;
    it remembers the monitor and the value (loadIsStale). Returns the load."""
    study = studyOf(monitor)
    if study is None or monitor.Kind not in ("Force", "Torque"):
        raise ValueError(
            translate("Fluid", "{} reports no force or a torque on a part").format(monitor.Label)
        )
    part = monitor.Part
    assembly, component = componentOf(part) if part is not None else (None, None)
    if assembly is None:
        raise ValueError(
            translate("Fluid", "{}'s part is in no assembly").format(monitor.Label)
        )
    value = monitorSettled(study, monitor)
    if value is None:
        raise ValueError(
            translate("Fluid", "{}'s study has not run with it").format(monitor.Label)
        )
    import CommandCreateLoad

    along = App.Vector(monitor.Direction)
    if along.Length < 1e-9:
        raise ValueError(translate("Fluid", "{} has no direction").format(monitor.Label))
    along.normalize()
    torque = monitor.Kind == "Torque"
    at = App.Vector(monitor.Point) if torque else part.Shape.CenterOfMass
    # the document's coordinates to the assembly's, and to the component's
    inAssembly = assembly.getGlobalPlacement().inverse()
    along = inAssembly.Rotation.multVec(along)
    at = component.Placement.inverse().multVec(inAssembly.multVec(at))
    doc = monitor.Document
    doc.openTransaction(translate("Fluid", "Load to Assembly"))
    try:
        load = monitorLoad(monitor)
        if load is None:
            load = CommandCreateLoad.newLoad(assembly, monitor.Kind)
            load.Label = translate("Fluid", "Fluid's {} on {}").format(
                translate("Fluid", "torque") if torque else translate("Fluid", "force"),
                part.Label,
            )
            load.addProperty(
                "App::PropertyString",
                "FluidMonitor",
                "Fluid",
                "The fluid study's monitor this load was made of",
            )
            load.addProperty(
                "App::PropertyFloat",
                "FluidValue",
                "Fluid",
                "What the monitor said when the load was made, N or N m along its direction",
            )
            load.FluidMonitor = monitor.Name
        load.Kind = monitor.Kind
        if load.Binding is not None:
            load.clearEnd()
        load.Component = component
        load.Frame = App.Placement(at, App.Rotation())
        load.DirectionAxes = "Assembly"
        load.Direction = along if value >= 0.0 else -along
        load.Magnitude = App.Units.Quantity(abs(value), "N*m" if torque else "N")
        load.Profile = ""
        load.FluidValue = value
        CommandCreateLoad.recomputeFramed(load)
    finally:
        doc.commitTransaction()
    return load


def loadIsStale(load):
    """Whether a load made of a monitor is no longer what the fluid study
    says: the monitor is gone, the study changed since its run, or a later
    run gave another value."""
    name = getattr(load, "FluidMonitor", "")
    monitor = load.Document.getObject(name) if name else None
    study = studyOf(monitor)
    if study is None:
        return True
    try:
        if study.isStale():
            return True
    except Exception:
        return True
    return monitorSettled(study, monitor) != load.FluidValue


def loadDoubts(study):
    """Of a study with results: the loads made of its monitors
    (loadFromMonitor) that are not what the last run says any more, a
    sentence for the user. A study changed since its run is said
    elsewhere."""
    behind = []
    for child in study.Group:
        if not child.isDerivedFrom("Fluid::Monitor"):
            continue
        load = monitorLoad(child)
        if load is None:
            continue
        value = monitorSettled(study, child)
        if value is not None and value != load.FluidValue:
            behind.append(load.Label)
    if not behind:
        return []
    return [
        translate(
            "Fluid",
            "In the assembly, {} is of an earlier run: Load to Assembly makes it this run's.",
        ).format(", ".join(behind))
    ]


def forceDirection(study):
    """The way a new force monitor looks: the way the study's first inlet
    sends its fluid, or with none against gravity, or with neither +Z."""
    try:
        inlets = study.buildModel()["Inlets"]
    except Exception:
        inlets = []
    if inlets:
        return App.Vector(*inlets[0]["Direction"])
    up = -study.Gravity
    if up.Length > 0:
        up.normalize()
        return up
    return App.Vector(0, 0, 1)
