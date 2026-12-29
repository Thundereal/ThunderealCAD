// SPDX-License-Identifier: LGPL-2.1-or-later

#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include <Mod/Fluid/FluidGlobal.h>

// The solver-neutral model of a fluid study (docs/FluidSimulation.md sec
// 11.1): plain data, SI units (m, kg, s, Pa), in the document's global
// coordinates, and nothing that points back into the document. It says what
// is to be simulated, never how: nothing here names particles or cells.
namespace Fluid::Solver
{

using Vec3 = std::array<double, 3>;

// A closed triangulation, its triangles wound outwards.
struct Surface
{
    std::vector<Vec3> points;
    std::vector<std::array<int, 3>> triangles;
    // One per triangle: which face group of its part it lies on. Empty when
    // nobody asks.
    std::vector<int> patches;
};

enum class WallMotion
{
    Fixed,  // where it is, for the whole run
    Given,  // moved as a kept run has it (not yet)
    Free,   // moved by the fluid and by gravity, held by nothing
    Driven,  // moved from outside as the run goes -- a mechanism's part --
             // and told what the fluid pushes it with
};

// What a wall the fluid moves weighs, and how.
struct MassProps
{
    double mass = 0.0;  // kg
    Vec3 centre {0.0, 0.0, 0.0};
    // about the centre, along the model's axes, kg m^2: xx, yy, zz, xy, xz,
    // yz, the products as the tensor's entries (minus the integrals)
    std::array<double, 6> inertia {};
};

// A rigid motion from where a wall stood at the start: a point p of it is
// at rotation * p + translation.
struct Motion
{
    Vec3 translation {0.0, 0.0, 0.0};
    std::array<double, 4> rotation {0.0, 0.0, 0.0, 1.0};  // a unit quaternion: x, y, z, w
};

// A part the fluid cannot pass.
struct Wall
{
    std::string source;  // the document object, by name; "Document#Object" in
                         // another document than the study's
    Surface surface;
    WallMotion motion = WallMotion::Fixed;
    MassProps mass;  // of a Free one
};

struct Material
{
    double density = 1000.0;    // kg/m^3
    double viscosity = 1.0e-3;  // dynamic, Pa s
    // Of a model that follows the fluid's heat (Model::heat): how well it
    // conducts, W/(m K), and what a kilogram of it takes to warm by a
    // kelvin, J/(kg K). Water's at 20 C.
    double conductivity = 0.598;
    double specificHeat = 4182.0;
    // Of a model whose fluid's warmth changes its weight (Model::buoyancy):
    // the share of its volume a kelvin swells it by, 1/K. Water's at 20 C.
    double expansion = 2.07e-4;
};

// A closed volume full of fluid when the run starts.
struct FluidVolume
{
    std::string source;
    Surface surface;
    Material material;
};

// What an inlet is given by (docs/FluidSimulation.md sec 14.18).
enum class InletBy
{
    Speed,     // the speed, the same all over the face
    FlowRate,  // what comes in, m^3/s: its speed is that over the face's area
    Pressure,  // the total pressure at the face, of a fluid that fills its
               // space: what comes in is what the flow lets in
};

// A flat face the fluid comes in through, at one speed all over it.
struct Inlet
{
    std::string source;
    Surface surface;  // the face, open: its triangles
    Vec3 direction {0.0, 0.0, 1.0};  // the way the fluid goes, a unit vector
                                     // square to the face
    double speed = 0.0;  // m/s
    Material material;
    double start = 0.0;  // s
    double end = 0.0;    // s; not after start: to the run's end
    InletBy by = InletBy::Speed;
    double flowRate = 0.0;  // m^3/s, of one by its flow rate
    // Pa over the surroundings', of one by its pressure; its speed is then
    // the most that pressure could make, sqrt(2 p / density), for what
    // needs one before the run -- the solver's step, the layers at the walls
    double pressure = 0.0;
    // m: when given, what the inlet is as wide as for its Reynolds number
    // and its eddies -- a free stream's, the size of the parts in it (sec
    // 14.20); else the face's
    double length = 0.0;
    // K: what the fluid comes in at, of a model that follows its heat
    double temperature = 293.15;
};

// A flat face the fluid leaves through, held at one pressure.
struct Outlet
{
    std::string source;
    Surface surface;        // the face, open: its triangles
    double pressure = 0.0;  // Pa, over the surroundings'
};

// A face of a wall that moves along itself, as a belt or a cavity's lid
// does (docs/FluidSimulation.md sec 14.16): the fluid at it goes with it.
// The wall stays where it is; only its face moves. Or a face that turns in
// itself about an axis, as a shaft's or a disc's does (sec 14.34).
struct MovingWall
{
    std::string source;
    Surface surface;                   // the face: its triangles
    Vec3 velocity {0.0, 0.0, 0.0};     // m/s, along the face
    Material material;                 // the fluid's, when no inlet says it
    // One that turns: about the line through centre (m) along axis (a unit
    // vector), so many radians a second, right-handed about the axis. Its
    // velocity is then nothing, and rim the fastest any of it moves, m/s.
    // The wall its face is of, as its place in the model's walls (-1: not
    // said): a force or a torque asked of that wall takes this face in
    int wall = -1;
    // The heated wall its face is one of too, as its place in the model's
    // heated walls (-1: none): the face is this wall's patch, which then
    // has that wall's temperature or heat, and that wall's heat takes it in
    int heated = -1;
    bool turns = false;
    Vec3 axis {0.0, 0.0, 1.0};
    Vec3 centre {0.0, 0.0, 0.0};
    double turning = 0.0;
    double rim = 0.0;
};

// A round region of a filled space that turns about its own axis, as the
// space a fan's or a stirrer's blades sweep does (docs/FluidSimulation.md
// sec 14.36): the fluid in it is followed as one turning with it sees it,
// and the walls in it turn with it. Nothing of the mesh moves: the blades
// stay where they are drawn, as if the flow were seen at one moment of the
// turn. A cylinder from 'from' to 'to' (m, the middles of its ends) of
// 'radius' (m), turning so many radians a second right-handed about the
// line from 'from' to 'to'.
struct TurningRegion
{
    std::string source;
    Vec3 from {0.0, 0.0, 0.0};
    Vec3 to {0.0, 0.0, 1.0};
    double radius = 0.0;
    double turning = 0.0;
    Material material;  // the fluid's, when no inlet says it
};

// Whether a point is in a turning region.
FluidExport bool inRegion(const TurningRegion& region, const Vec3& point);

// What kind of flow the model is of.
// What a heated wall's face is given by.
enum class HeatBy
{
    Temperature,  // held at one, K
    Flux,         // given so much heat an area, W/m^2, into the fluid
};

// Faces of a filled space's walls held at a temperature or giving heat
// (docs/FluidSimulation.md sec 14.27). The other walls let no heat through.
struct HeatedWall
{
    std::string source;
    Surface surface;  // the faces: their triangles
    HeatBy by = HeatBy::Temperature;
    double temperature = 293.15;  // K
    double flux = 0.0;            // W/m^2, into the fluid
    // The wall its faces are of, as its place in the model's walls (-1: not
    // said): a force or a torque asked of that wall takes these faces in
    int wall = -1;
    // The solid part its faces are of, as its place in the model's solids
    // (-1: none): faces the fluid does not touch, the heat going into the
    // part (sec 14.55)
    int solid = -1;
};

// A solid part that conducts heat (docs/FluidSimulation.md sec 14.55): the
// heat goes through it and to the fluid at the faces the fluid touches,
// which are the domain's triangles of its patch (solidPatch).
struct Solid
{
    std::string source;
    // Its faces, closed, wound outwards. Their patches: -1 the fluid
    // touches it there (the domain has those faces too, as its own), 0
    // lets no heat through, 1 + k is the model's heated wall k
    Surface surface;
    double conductivity = 0.0;  // W/(m K)
};

enum class Analysis
{
    FreeSurface,  // a liquid under the air, from how it stands at the start,
                  // through time
    Steady,       // one fluid filling the closed space inside the walls, in
                  // at its inlets and out at its outlets, as it settles to
    Unsteady,     // that fluid in that space, from rest, through time
};

// How a steady flow's eddies are had.
enum class Turbulence
{
    Laminar,    // there are none: the flow is in layers
    KOmegaSST,  // by their mean effect, Menter's k-omega SST model, the
                // walls by wall functions
};

// The box nothing leaves. A side that is open lets the fluid out, and it is
// gone; the order is -x, +x, -y, +y, -z, +z.
struct Space
{
    Vec3 min {0.0, 0.0, 0.0};
    Vec3 max {0.0, 0.0, 0.0};
    std::array<bool, 6> open {};
};

enum class MonitorKind
{
    Height,    // of the fluid's surface on the line through point along
               // -gravity, measured from point, m
    Pressure,  // at point, Pa, over the surroundings'
    Force,     // the fluid's on a wall, along direction, N
    Temperature,  // at point, K, of a model that follows the fluid's heat
    Torque,    // the fluid's on a wall, about the line through point along
               // direction, right-handed, N m (sec 14.35)
};

// Whether a monitor of that kind is of a wall: the fluid's force on it, or
// its torque.
inline bool ofAWall(MonitorKind kind)
{
    return kind == MonitorKind::Force || kind == MonitorKind::Torque;
}

struct Monitor
{
    std::string source;
    MonitorKind kind = MonitorKind::Height;
    Vec3 point {0.0, 0.0, 0.0};
    // Force: the wall, as its place in the model's walls, and the unit
    // vector the force is taken along
    int wall = -1;
    Vec3 direction {0.0, 0.0, 0.0};
    // Force, in a free stream: the force its coefficient is 1 at, N -- half
    // the stream's density by its speed squared by the wall's area as the
    // stream sees it (or the area given). 0: no coefficient.
    double reference = 0.0;
};

struct Model
{
    int version = 1;
    std::vector<Wall> walls;
    std::vector<FluidVolume> fluids;
    std::vector<Inlet> inlets;
    Analysis analysis = Analysis::FreeSurface;
    // Of a steady flow only, what follows to the space.
    std::vector<Outlet> outlets;
    // Of a fluid that fills its space: the faces of its walls that move
    // along themselves.
    std::vector<MovingWall> movingWalls;
    // Of a fluid that fills its space: the round regions of it that turn.
    std::vector<TurningRegion> turningRegions;
    // Of a fluid that fills its space: whether its heat is followed -- its
    // temperature carried by the flow and conducted, the flow itself not
    // changed by it (sec 14.27) -- the temperature it has at the start, K,
    // and the faces of its walls that are heated. Their triangles are the
    // domain's patches after the moving walls' (heatedPatch).
    bool heat = false;
    double temperature = 293.15;
    std::vector<HeatedWall> heatedWalls;
    // and the solid parts the heat goes through
    std::vector<Solid> solids;
    // Of a model that follows the fluid's heat: whether its warmth changes
    // its weight -- warmer than 'temperature' it is lighter by its
    // expansion a kelvin and rises against gravity, cooler it sinks; its
    // density is the same in all else (Boussinesq's, sec 14.30). And the
    // fluid itself, of a model with neither an inlet nor a moving wall to
    // say it: one moved by its warmth alone.
    bool buoyancy = false;
    Material filling;
    // The space the fluid fills, closed, its triangles wound outwards. Its
    // patches say what each triangle is: 0 a wall, 1 + i the model's inlet
    // i, 1 + the count of inlets + j its outlet j, and one more than the
    // last outlet's a face the fluid slides along, held by nothing but
    // kept from passing; then the walls a force is asked of (forcedPatch),
    // then the moving walls (movingPatch).
    Surface domain;
    // How many steps the flow is given to settle in, at most.
    int iterations = 2000;
    Turbulence turbulence = Turbulence::Laminar;
    // Of a turbulent steady flow: layers of thin cells at the walls, the
    // wall's own layer resolved down to it rather than taken by a wall
    // function (docs/FluidSimulation.md sec 14.15).
    bool wallLayers = false;
    Space space;
    Vec3 gravity {0.0, 0.0, -9.80665};  // m/s^2
    double timeEnd = 1.0;               // s
    // Of a flow through time with monitors: past timeEnd the run goes on
    // while a monitor still changes (cycleChanges), to this time at most,
    // s. Not over timeEnd: the run ends at timeEnd
    // (docs/FluidSimulation.md sec 14.26).
    double timeMost = 0.0;
    double outputInterval = 0.01;       // s
    // The size of what is to be resolved, m. A particle backend takes it as
    // its spacing, a mesh backend as its base cell.
    double resolution = 0.01;
    // Of a fluid that fills its space: the size of its cells far from the
    // walls, m, a mesh backend's base cell, the walls' cut down to
    // resolution (docs/FluidSimulation.md sec 14.20). Not over resolution:
    // all of that size.
    double farResolution = 0.0;
    // Boxes the cells are finer in than far from the walls, m: a free
    // stream's wake (docs/FluidSimulation.md sec 14.23). Of no account
    // where the cells are all of one size.
    struct Finer
    {
        Vec3 min;
        Vec3 max;
        double resolution = 0.0;
    };
    std::vector<Finer> finer;
    std::vector<Monitor> monitors;
};

// A number that changes when anything in the model does: what a kept result
// is compared by, to tell whether it is still of this model. Points and
// directions count to a nanometre: a shape read back from its file can have
// its zeros a rounding apart. exact: to the last bit, as results kept before
// that were numbered.
FluidExport std::uint64_t signature(const Model& model, bool exact = false);

// Whether the point is inside the closed surface.
FluidExport bool inside(const Surface& surface, const Vec3& point);

// The points of a grid of that spacing inside the closed surface, each the
// centre of a cube of the spacing's side; the grid starts half a spacing in
// from the surface's box, so a box of whole spacings is filled exactly.
FluidExport std::vector<Vec3> sampled(const Surface& surface, double spacing);

// Whether the model's fluid fills the closed space inside its walls, steady
// or through time: not a liquid under the air.
FluidExport bool fillsItsSpace(const Model& model);

// The patch of the domain's triangles the fluid slides along.
FluidExport int slidePatch(const Model& model);

// Whether the domain has any.
FluidExport bool anySlide(const Model& model);

// The walls a force is asked of, each once, in the order its monitors
// first ask, as their places in the model's walls.
FluidExport std::vector<int> forcedWalls(const Model& model);

// The patch of the domain's triangles that are of one of them, by its
// place in forcedWalls: they follow the patch the fluid slides along. A
// wall no force is asked of stays in patch 0 with the rest.
FluidExport int forcedPatch(const Model& model, std::size_t which);

// The patch of the domain's triangles of the model's moving wall 'which':
// they follow the walls a force is asked of.
FluidExport int movingPatch(const Model& model, std::size_t which);

// The patch of the domain's triangles of the model's heated wall 'which':
// they follow the moving walls'.
FluidExport int heatedPatch(const Model& model, std::size_t which);

// The patch of the domain's triangles that are faces of the model's solid
// part 'which': they follow the heated walls'.
FluidExport int solidPatch(const Model& model, std::size_t which);

// How fast heat spreads in the fluid, m^2/s: its conductivity over its
// density and its specific heat. 0 of a fluid with none of either.
FluidExport double diffusivityOf(const Material& material);

// The walls that move in a run, the fluid's own and the driven ones, as
// their places in the model's walls.
FluidExport std::vector<std::size_t> freeWalls(const Model& model);

// Whether any of them is moved from outside.
FluidExport bool anyDriven(const Model& model);

// What all the fluid of the model is made of: the first volume's, or with
// none the first inlet's. false when the model has neither.
FluidExport bool liquidOf(const Model& model, Material& liquid);

// The area of a surface's shadow along a direction, m^2: what a stream
// that way sees of it, a part behind another counted once. Of points on a
// grid 2048 across the shadow's longer side.
FluidExport double shadowArea(const Surface& surface, const Vec3& along);

// An inlet's face: its area (m^2), its middle, and how far its triangles
// are from one plane square to the inlet's direction -- the sine of the
// widest angle between a triangle and that plane. false for a face of no
// area.
FluidExport bool faceOf(const Inlet& inlet, double& area, Vec3& middle, double& slant);

// How wide the model's inlet of that place is, m: across a round face of
// its area. Of a steady flow the area is of the part of the fluid's space
// that is the inlet's -- the face picked may be wider than the opening the
// fluid comes through; else the face's. 0 with no area.
FluidExport double widthOf(const Model& model, std::size_t inlet);

// That inlet's Reynolds number: its fluid's density, its speed and its
// width over the viscosity. A pipe's flow is in layers under some 2300 and
// turbulent over some 4000. 0 with no area or a fluid of no viscosity.
FluidExport double reynolds(const Model& model, std::size_t inlet);

// How far a monitor's values through time are from their cycle, or from
// rest, at their end, as a share of scale: what the highest and the lowest
// of the last eighth moved by from those of the eighth before, the larger
// of the two. Under cycleSamples values, or with no scale: -1, nothing can
// be said (docs/FluidSimulation.md sec 14.24).
constexpr double cycleWithin = 0.02;
constexpr std::size_t cycleSamples = 40;
// What a run going on past its end stops under: a quarter of what is said
// of a run as a doubt. At cycleWithin a cylinder's force across was still
// 5% under its swing, on the scale of its drag (sec 14.26).
constexpr double cycleReached = 0.005;
FluidExport double cycleChange(const std::vector<double>& values, double scale);

// That of each of several monitors, each on the scale of its kind: the
// largest value the monitors of the kind reach in their second half, so
// that a force that is nothing is not judged by its own noise.
FluidExport std::vector<double> cycleChanges(const std::vector<std::vector<double>>& series,
                                             const std::vector<int>& kinds);

// What a closed surface wound outwards holds, m^3.
FluidExport double volumeOf(const Surface& surface);

// The area of each patch of a surface, m^2: count of them, a triangle whose
// patch is none of them left out. A surface without patches is all patch 0.
FluidExport std::vector<double> patchAreas(const Surface& surface, std::size_t count);

// The box of a surface's points: false when it has none.
FluidExport bool boxOf(const Surface& surface, Vec3& min, Vec3& max);

}  // namespace Fluid::Solver
