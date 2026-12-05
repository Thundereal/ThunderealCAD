// SPDX-License-Identifier: LGPL-2.1-or-later

#pragma once

#include <array>
#include <map>
#include <string>
#include <vector>

#include <Mod/Fluid/FluidGlobal.h>

#include "Backend.h"

// A free-surface study as an OpenFOAM case (docs/FluidSimulation.md secs
// 5.5, 12 S2): the files interFoam and its meshers read, written from the
// model, and what they write back read into frames. Text in, text out: no
// OpenFOAM is needed to make a case or to test one, and none of its code is
// in this process (sec 3.1).
namespace Fluid::Solver::OpenFoam
{

struct CaseOptions
{
    int processes = 1;  // above 1: decomposed, run under MPI
    // What runs the solver on that many processes, the count after it:
    // MS-MPI's is mpiexec -n, on Windows
    std::string launcher = "mpirun -np";
};

// What the case's steps are called on, in order.
struct Step
{
    std::string name;     // the log is log.<name>
    std::string command;  // run in the case's folder
    bool solver = false;  // the step that makes the frames
};

struct Case
{
    // Each file by its path in the case's folder, and its text.
    std::map<std::string, std::string> files;
    std::vector<Step> steps;
    // The background mesh's cells along x, y and z.
    std::array<long, 3> cells {0, 0, 0};
    // A point of the fluid that is in no cell's face: where the mesher is
    // told the mesh is.
    Vec3 inside {0.0, 0.0, 0.0};
    // Of a fluid filling its space: the tables of the fluid's force on the
    // walls one is asked of, one a wall as forcedWalls has them
    // (postProcessing/<name>/0/force.dat), and the area of each piece of
    // the wall by its patch's name, m^2.
    std::vector<std::string> forces;
    std::map<std::string, double> wallAreas;
    // The patches each heated wall's heat is summed over, by the wall's
    // place in the model's: its own, and the moving faces that are its too.
    std::vector<std::vector<std::string>> heatedOver;
};

// The case of a model. why says what is wrong when it returns false: no
// fluid, no space, a resolution that is not positive.
//
// A steady flow's (sec 14.4) is simpleFoam's, laminar: the model's domain
// meshed inside by snappyHexMesh, a surface per patch -- "wall", then
// "inlet<i>" and "outlet<j>" as the model has them -- and written back
// each some steps and at the end: the pressure on every patch ("skin"),
// each opening's mean pressure ("<patch>P") and what goes through it
// ("<patch>Q"), the pressure monitors ("pressure"). Its times are steps;
// its pressures are over the density, as the solver has them.
FluidExport bool makeCase(const Model& model, const CaseOptions& options, Case& made, std::string& why);

// The layers of cells a turbulent steady flow's mesh has at its walls when
// the model asks for them (docs/FluidSimulation.md sec 14.15), on a
// background cell that wide, m: the first a third of a wall unit thick, the
// wall unit from the friction Haaland's factor gives the inlet of the
// greatest Reynolds number, each 1.3 times the one before, as many as reach
// half a cell, at most 30. A count of 0 when there are none: not asked,
// laminar, or no inlet a flow comes in at.
struct WallLayers
{
    double first = 0.0;  // m
    int count = 0;
};
FluidExport WallLayers wallLayers(const Model& model, double cell);

// The check an install is put to (docs/FluidSimulation.md sec 14.2): a
// laminar flow along a square duct 10 mm across and 100 long, laid along
// one of the model's axes -- 0 x, 1 y, 2 z -- with the pressure probed at
// two points of its axis 50 mm apart. The flow loses the same pressure
// whichever axis it is along; conda-forge's build of v2412 loses a quarter
// more along x.
FluidExport Case ductCase(int axis);

// What a duct's flow lost between its two probes, from the probes' table
// (m^2/s^2): its last row. NaN when the table has none.
FluidExport double ductLoss(const std::string& table);

// Whether two ducts' losses are one flow's: both real and above nothing,
// and within a hundredth of each other.
FluidExport bool sameLoss(double first, double second);

// A surface as an ASCII STL, one solid of that name.
FluidExport std::string stlOf(const Surface& surface, const std::string& name);

// The free surface OpenFOAM wrote as a legacy ASCII VTK POLYDATA: its
// points and triangles (a polygon of more corners is fanned). False when
// the text is not one, or is cut short -- a file still being written.
FluidExport bool readSurfaceVtk(const std::string& text, Frame& frame);

// A patch as the surfaces function object wrote it, a legacy ASCII VTK
// POLYDATA with values at its points: the points, the triangles and that
// field's values, as the file has them. False when the text is not one, has
// no such field of one number a point, or is cut short.
FluidExport bool readFieldVtk(const std::string& text, const std::string& field, Frame& frame);

// The fluid inside as a steady case's 'inside' function object wrote it
// (postProcessing/inside/<step>/cells_p_U.xy): a row a cell, its centre,
// its pressure as the solver has it and its velocity. They fill the
// frame's centres, pressures and velocities. False when a row is not seven
// numbers, there is none, or the text is cut short. Of a run that follows
// the fluid's heat (cells_T_p_U.xy) a row has the temperature before the
// pressure, eight numbers, and the frame's heats are filled too.
FluidExport bool readInside(const std::string& text, Frame& frame, bool heat = false);

// What the yPlus function object's table has of the patch wall at its last
// step: the least, the most and the mean over the wall's faces of how far
// the first cell's centre is from the wall, in the wall's own units (y+).
// false when the table has no such row.
FluidExport bool readWallUnits(const std::string& text, std::array<double, 3>& units);

// The same of a wall in pieces, each a patch of that name and area: the
// least, the most, and the mean by area, of the pieces the table has.
FluidExport bool readWallUnits(const std::string& text,
                               const std::map<std::string, double>& areas,
                               std::array<double, 3>& units);

// A row of a force table -- the time, then the force's three parts, N --
// taken along a unit vector. NaN of a row cut short.
FluidExport double forceAlong(const std::vector<double>& row, const Vec3& direction);
// The same step's rows of a wall's force table and of its moment table --
// the time, then the moment about the origin, N m -- as the torque about
// the line through a point (m) along a unit vector, right-handed, N m.
FluidExport double torqueAbout(const std::vector<double>& force,
                               const std::vector<double>& moment,
                               const Vec3& point,
                               const Vec3& direction);

// The name of a steady case's patch for an opening: the model's inlets
// first, then its outlets.
FluidExport std::string openingName(const Model& model, std::size_t opening);
// The name of the model's solid part 'which' in a case: of its cells'
// zone and region, and of the mesher's surface of the faces the fluid
// touches it by. In the fluid's region those faces are the patch
// fluid_to_<name>, in the part's <name>_to_fluid.
FluidExport std::string solidName(std::size_t which);

// Whether the run of a flow through time goes on past the model's end
// while its monitors still change: it has monitors, and timeMost is over
// timeEnd. Its case then ends at timeMost, and sooner when a file named
// stopFile appears in its folder: the fields are written at that step and
// the solver ends (sec 14.26).
FluidExport bool goesOn(const Model& model);
inline constexpr const char* stopFile = "stopNow";

// The field a case that follows heat with heated walls keeps the
// temperature's slope in, K/m; what heated wall k gives the fluid is
// written under postProcessing/heated<k>H as that slope summed over the
// wall's faces, K m: by the fluid's conductivity, W.
inline constexpr const char* slopeName = "warmthSlope";

// The solver a flow of a fluid that fills its space is run by, which is
// its log's name too (log.<name>), and the field it has the pressure in:
// of a fluid whose warmth changes its weight, the pressure less the
// weight of the fluid as warm as it is above the place.
// Whether the solver follows the fluid's heat itself (not a function
// after its step, sec 14.27): where its warmth changes its weight, and
// where its eddies are modelled -- they carry heat, and the wall's law
// for it is the solver's (sec 14.32). Its pressure is then p_rgh, which
// with no weight changed is the plain one.
FluidExport bool solvesHeat(const Model& model);
// The field heated wall k's second sum is of where the eddies are
// modelled: the slope by the eddies' diffusivity at the wall, K m^2/s;
// by the heat a cubic metre of the fluid takes a kelvin, W.
inline constexpr const char* eddySlopeName = "eddySlope";
FluidExport std::string solverName(const Model& model);
FluidExport const char* pressureName(const Model& model);
// The field read of the run: the solver's own; or, of a fluid whose warmth
// changes its weight, its pressure over the still surroundings' at the
// same height, which the case makes at every step (sec 14.33).
FluidExport const char* shownPressureName(const Model& model);

// The patches of a filled space's case whose pressure is written on the
// faces, in the case's order: the walls no force is asked of when the
// fluid touches any of them, the openings, what the fluid slides along,
// the walls a force is asked of, the moving walls. The plain walls' patch
// is left out when it has no faces: OpenFOAM takes "wall" with no patch of
// that name for the group of every wall, and would draw the others twice.
FluidExport std::vector<std::string> skinPatches(const Model& model);

// The rows of a function object's .dat file -- probes' or
// interfaceHeight's: each row the time and the values after it; lines
// starting with # are left out.
FluidExport std::vector<std::vector<double>> readTable(const std::string& text);

// The row of a table at a time, to within tolerance; nullptr when there is
// none.
FluidExport const std::vector<double>* rowAt(const std::vector<std::vector<double>>& table,
                                             double time,
                                             double tolerance);

// The times of the solver's log so far ("Time = ..."): the last one.
// Negative when there is none.
FluidExport double lastTimeOf(const std::string& log);

// Whether the mesher lost the fluid: of its log, how many cells it first
// kept as the fluid's ("Selected for keeping : N cells.") and how many the
// mesh it ended with has (the last "cells:N"). true when it ended with
// under a tenth of them -- a space so thin that one layer of cells fits
// has every cell of it thrown away, and the solver then fails saying
// nothing of why. false when the log has not both counts.
FluidExport bool meshLost(const std::string& log, long& kept, long& left);

// The volume checkMesh's log says the cells fill, m^3; 0 when it says none.
FluidExport double meshVolume(const std::string& log);

// The openings the mesh has no face of: of the mesh's boundary file
// (constant/polyMesh/boundary), the sources of the model's inlets and
// outlets whose patch is not there or has no face. A gap that cells of
// this size close cuts the fluid's space in two, the mesher keeps the side
// its inside point is in, and the solver then fails naming a patch
// (docs/FluidSimulation.md sec 14.46). None when the file is empty.
FluidExport std::vector<std::string> openingsLost(const Model& model, const std::string& boundary);

// The fields a steady flow's solver settles by, and the mark each is held
// to: it stops at the first step whose first initial residual of every
// field is under its mark (docs/FluidSimulation.md sec 14.17). None of a
// flow through time, which runs to its end.
struct Residuals
{
    std::vector<std::string> fields;
    std::vector<double> marks;
};
FluidExport Residuals residualMarks(const Model& model);

// The residuals of a stretch of a steady solver's log: a row a step, the
// step and then each of 'fields' -- its first initial residual of the step,
// a vector's the largest of its parts', NaN for one the step did not solve
// -- added to 'rows'. A step is taken whole: when the next starts, or at
// "End". What is returned is how much of the text was taken, for the next
// stretch to start from.
FluidExport std::size_t readResiduals(const std::string& text,
                                      const std::vector<std::string>& fields,
                                      std::vector<std::vector<double>>& rows);

// The steps of a solver that chooses its own, from a stretch of its log
// ("deltaT = ..." and then "Time = ..."): each time and the step that led
// to it, added to 'steps'. Only whole lines are taken; what is returned is
// how much of the text they were, for the next stretch to start from.
// 'step' carries the last step read from one stretch to the next.
FluidExport std::size_t readSteps(const std::string& text,
                                  double& step,
                                  std::vector<std::pair<double, double>>& steps);

// The step that led to the time nearest 'time'; 0 when there are none.
FluidExport double stepAt(const std::vector<std::pair<double, double>>& steps, double time);

}  // namespace Fluid::Solver::OpenFoam
