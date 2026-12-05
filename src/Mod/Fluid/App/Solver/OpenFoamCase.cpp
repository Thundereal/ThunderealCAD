// SPDX-License-Identifier: LGPL-2.1-or-later

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <regex>
#include <sstream>

#include "OpenFoamCase.h"

using namespace Fluid::Solver;
using namespace Fluid::Solver::OpenFoam;

namespace
{
// Shortest text that reads back as the same double.
std::string num(double v)
{
    char text[40];
    std::snprintf(text, sizeof(text), "%.15g", v);
    return text;
}

std::string vec(const Vec3& v)
{
    return "(" + num(v[0]) + " " + num(v[1]) + " " + num(v[2]) + ")";
}

std::string header(const std::string& cls, const std::string& object)
{
    return "FoamFile\n{\n    version 2.0;\n    format ascii;\n    class " + cls + ";\n    object "
        + object + ";\n}\n\n";
}

std::string dictionary(const std::string& object, const std::string& body)
{
    return header("dictionary", object) + body;
}

// The side of the space most against gravity, 0 to 5 as Space::open.
bool anyOpen(const Space& space)
{
    return std::ranges::any_of(space.open, [](bool open) {
        return open;
    });
}

// The background box's faces as blockMesh numbers its corners, in the
// order of Space::open: -x, +x, -y, +y, -z, +z.
constexpr const char* sideFaces[6] =
    {"(0 4 7 3)", "(1 2 6 5)", "(0 1 5 4)", "(3 7 6 2)", "(0 3 2 1)", "(4 5 6 7)"};

std::string blockMeshDict(const Model& model, const std::array<long, 3>& cells)
{
    const Vec3& a = model.space.min;
    const Vec3& b = model.space.max;
    std::ostringstream out;
    out << "scale 1;\nvertices\n(\n";
    for (int i = 0; i < 8; ++i) {
        // 0 1 2 3 the bottom going round, 4 5 6 7 the top above them
        const bool x = i == 1 || i == 2 || i == 5 || i == 6;
        const bool y = i == 2 || i == 3 || i == 6 || i == 7;
        const bool z = i >= 4;
        out << "    " << vec({x ? b[0] : a[0], y ? b[1] : a[1], z ? b[2] : a[2]}) << "\n";
    }
    out << ");\nblocks\n(\n    hex (0 1 2 3 4 5 6 7) (" << cells[0] << " " << cells[1] << " "
        << cells[2] << ") simpleGrading (1 1 1)\n);\nedges ();\nboundary\n(\n";
    std::string open;
    std::string closed;
    for (std::size_t side = 0; side < 6; ++side) {
        (model.space.open[side] ? open : closed) += std::string(" ") + sideFaces[side];
    }
    if (!open.empty()) {
        out << "    open { type patch; faces (" << open << " ); }\n";
    }
    if (!closed.empty()) {
        out << "    space { type wall; faces (" << closed << " ); }\n";
    }
    out << ");\n";
    return dictionary("blockMeshDict", out.str());
}

std::string snappyHexMeshDict(const Model& model, const Vec3& inside)
{
    std::ostringstream out;
    out << "castellatedMesh true;\nsnap true;\naddLayers false;\ngeometry\n{\n";
    for (std::size_t i = 0; i < model.walls.size(); ++i) {
        out << "    wall" << i << " { type triSurfaceMesh; file \"wall" << i << ".stl\"; }\n";
    }
    out << "}\ncastellatedMeshControls\n{\n"
           "    maxLocalCells 4000000;\n    maxGlobalCells 16000000;\n"
           "    minRefinementCells 0;\n    nCellsBetweenLevels 2;\n    features ();\n"
           "    refinementSurfaces\n    {\n";
    for (std::size_t i = 0; i < model.walls.size(); ++i) {
        out << "        wall" << i << " { level (0 0); patchInfo { type wall; } }\n";
    }
    out << "    }\n    resolveFeatureAngle 30;\n    refinementRegions {}\n    locationInMesh "
        << vec(inside)
        << ";\n    allowFreeStandingZoneFaces false;\n}\n"
           "snapControls\n{\n    nSmoothPatch 3;\n    tolerance 2.0;\n    nSolveIter 30;\n"
           "    nRelaxIter 5;\n    nFeatureSnapIter 10;\n    implicitFeatureSnap true;\n"
           "    explicitFeatureSnap false;\n    multiRegionFeatureSnap false;\n}\n"
           "addLayersControls\n{\n    relativeSizes true;\n    layers {}\n"
           "    expansionRatio 1.0;\n    finalLayerThickness 0.3;\n    minThickness 0.1;\n"
           "    nGrow 0;\n    featureAngle 60;\n    nRelaxIter 3;\n"
           "    nSmoothSurfaceNormals 1;\n    nSmoothNormals 3;\n    nSmoothThickness 10;\n"
           "    maxFaceThicknessRatio 0.5;\n    maxThicknessToMedialRatio 0.3;\n"
           "    minMedialAxisAngle 90;\n    nBufferCellsNoExtrude 0;\n    nLayerIter 50;\n}\n"
           "meshQualityControls\n{\n    maxNonOrtho 65;\n    maxBoundarySkewness 20;\n"
           "    maxInternalSkewness 4;\n    maxConcave 80;\n    minVol 1e-13;\n"
           "    minTetQuality 1e-15;\n    minArea -1;\n    minTwist 0.02;\n"
           "    minDeterminant 0.001;\n    minFaceWeight 0.05;\n    minVolRatio 0.01;\n"
           "    minTriangleTwist -1;\n    nSmoothScale 4;\n    errorReduction 0.75;\n}\n"
           "mergeTolerance 1e-6;\n";
    return dictionary("snappyHexMeshDict", out.str());
}

std::string controlDict(const Model& model)
{
    const std::string every =
        "        writeControl adjustable;\n        writeInterval " + num(model.outputInterval)
        + ";\n";
    std::ostringstream out;
    // Only the last time's fields are kept, to start again from; what a
    // frame needs is written by the function objects below, and is small
    out << "application interFoam;\nstartFrom startTime;\nstartTime 0;\nstopAt endTime;\n"
        << "endTime " << num(model.timeEnd) << ";\ndeltaT "
        << num(std::min(1.0e-4, model.outputInterval))
        << ";\nwriteControl adjustable;\nwriteInterval " << num(model.outputInterval)
        << ";\npurgeWrite 1;\nwriteFormat binary;\nwritePrecision 8;\ntimeFormat general;\n"
        << "timePrecision 10;\nrunTimeModifiable no;\nadjustTimeStep yes;\n"
        << "maxCo 0.5;\nmaxAlphaCo 0.5;\nmaxDeltaT " << num(model.outputInterval)
        << ";\nfunctions\n{\n"
        << "    freeSurface\n    {\n        type surfaces;\n        libs (sampling);\n"
        << every
        << "        surfaceFormat vtk;\n"
           "        formatOptions { vtk { format ascii; legacy true; } }\n"
           "        fields ();\n        interpolationScheme cellPoint;\n"
           "        surfaces\n        {\n"
           "            water { type isoSurface; isoField alpha.water; isoValue 0.5; "
           "interpolate true; }\n        }\n    }\n";
    std::string pressures;
    std::string heights;
    for (const auto& monitor : model.monitors) {
        (monitor.kind == MonitorKind::Pressure ? pressures : heights) += " " + vec(monitor.point);
    }
    // The monitors at every step of the solver: an impact's peak is over
    // in milliseconds, between two frames
    const std::string each = "        writeControl timeStep;\n        writeInterval 1;\n";
    if (!pressures.empty()) {
        out << "    pressure\n    {\n        type probes;\n        libs (sampling);\n"
            << each << "        fields (p);\n        probeLocations (" << pressures
            << " );\n    }\n";
    }
    if (!heights.empty()) {
        out << "    height\n    {\n        type interfaceHeight;\n"
               "        libs (fieldFunctionObjects);\n"
            << each << "        alpha alpha.water;\n        locations (" << heights
            << " );\n    }\n";
    }
    out << "}\n";
    return dictionary("controlDict", out.str());
}

constexpr const char* fvSchemes =
    "ddtSchemes { default Euler; }\n"
    "gradSchemes { default Gauss linear; }\n"
    "divSchemes\n{\n"
    "    div(rhoPhi,U) Gauss linearUpwind grad(U);\n"
    "    div(phi,alpha) Gauss vanLeer;\n"
    "    div(phirb,alpha) Gauss linear;\n"
    "    div(((rho*nuEff)*dev2(T(grad(U))))) Gauss linear;\n}\n"
    "laplacianSchemes { default Gauss linear corrected; }\n"
    "interpolationSchemes { default linear; }\n"
    "snGradSchemes { default corrected; }\n";

constexpr const char* fvSolution =
    "solvers\n{\n"
    "    \"alpha.water.*\"\n    {\n        nAlphaCorr 2;\n        nAlphaSubCycles 1;\n"
    "        cAlpha 1;\n        MULESCorr yes;\n        nLimiterIter 5;\n"
    "        solver smoothSolver;\n        smoother symGaussSeidel;\n"
    "        tolerance 1e-8;\n        relTol 0;\n    }\n"
    "    \"pcorr.*\" { solver PCG; preconditioner DIC; tolerance 1e-5; relTol 0; }\n"
    "    p_rgh { solver PCG; preconditioner DIC; tolerance 1e-07; relTol 0.05; }\n"
    "    p_rghFinal { $p_rgh; relTol 0; }\n"
    "    U { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-06; relTol 0; }\n}\n"
    "PIMPLE\n{\n    momentumPredictor no;\n    nOuterCorrectors 1;\n    nCorrectors 3;\n"
    "    nNonOrthogonalCorrectors 1;\n    pRefCell 0;\n    pRefValue 0;\n}\n"
    "relaxationFactors { equations { \".*\" 1; } }\n";

std::string field(const std::string& name,
                  const std::string& cls,
                  const std::string& dimensions,
                  const std::string& internal,
                  const std::string& open,
                  const std::string& wall,
                  bool hasOpen)
{
    std::string out = header(cls, name) + "dimensions " + dimensions + ";\ninternalField uniform "
        + internal + ";\nboundaryField\n{\n";
    if (hasOpen) {
        out += "    open { " + open + " }\n";
    }
    out += "    \".*\" { " + wall + " }\n}\n";
    return out;
}

// The triangles of a surface that are of one patch, as a surface of its
// own; its points are the whole surface's.
Surface patchOf(const Surface& surface, int patch)
{
    Surface part;
    part.points = surface.points;
    for (std::size_t i = 0; i < surface.triangles.size(); ++i) {
        if ((i < surface.patches.size() ? surface.patches[i] : 0) == patch) {
            part.triangles.push_back(surface.triangles[i]);
        }
    }
    return part;
}

// A steady flow's schemes and solvers: what the pipe of sec 14.2 was
// measured with. The marks it stops at are residualMarks'.
constexpr const char* steadySchemes =
    "ddtSchemes { default steadyState; }\ngradSchemes { default Gauss linear; }\n"
    "divSchemes\n{\n    default none;\n"
    "    div(phi,U) bounded Gauss linearUpwind grad(U);\n"
    "    div((nuEff*dev2(T(grad(U))))) Gauss linear;\n}\n"
    "laplacianSchemes { default Gauss linear corrected; }\n"
    "interpolationSchemes { default linear; }\nsnGradSchemes { default corrected; }\n";

constexpr const char* steadySolution =
    "solvers\n{\n"
    "    p { solver GAMG; smoother GaussSeidel; tolerance 1e-8; relTol 0.05; }\n"
    "    U { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-9; relTol 0.1; }\n"
    "}\nSIMPLE\n{\n    nNonOrthogonalCorrectors 1;\n    consistent yes;\n"
    "}\n"
    "relaxationFactors { equations { U 0.9; } }\n";

// A fluid moved by its warmth (sec 14.30): the solver has no consistent
// pressure step, so the plain one with its relaxation; the temperature
// solved with the flow, each a part of the other's settling.
constexpr const char* buoyantSteadySolution =
    "solvers\n{\n"
    "    p_rgh { solver GAMG; smoother GaussSeidel; tolerance 1e-9; relTol 0.01; }\n"
    "    \"(U|T)\" { solver PBiCGStab; preconditioner DILU; tolerance 1e-10; relTol 0.1; }\n"
    "}\nSIMPLE\n{\n    nNonOrthogonalCorrectors 1;\n"
    "}\n"
    "relaxationFactors { fields { p_rgh 0.7; } equations { U 0.3; T 0.7; } }\n";

// The heat of a flow with its eddies modelled (sec 14.32): the same
// solver, so the plain pressure step; relaxed as such a step commonly is,
// which the heated pipe settled under in 321 steps -- with the buoyant
// square's it took 1150, and with less it did not settle.
constexpr const char* eddyHeatSolution =
    "solvers\n{\n"
    "    p_rgh { solver GAMG; smoother GaussSeidel; tolerance 1e-8; relTol 0.05; }\n"
    "    \"(U|k|omega|T)\" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-9; "
    "relTol 0.1; }\n"
    "}\nSIMPLE\n{\n    nNonOrthogonalCorrectors 1;\n"
    "}\n"
    "relaxationFactors { fields { p_rgh 0.3; } equations { U 0.7; T 0.9; \"(k|omega)\" 0.7; } }\n";

constexpr const char* buoyantTimeSolution =
    "solvers\n{\n"
    "    p_rgh { solver GAMG; smoother GaussSeidel; tolerance 1e-7; relTol 0.01; }\n"
    "    p_rghFinal { $p_rgh; relTol 0; }\n"
    "    \"(U|UFinal|T|TFinal)\" { solver PBiCGStab; preconditioner DILU; tolerance 1e-8; "
    "relTol 0; }\n"
    "}\nPIMPLE\n{\n    nOuterCorrectors 1;\n    nCorrectors 2;\n"
    "    nNonOrthogonalCorrectors 1;\n}\n";

// Through time (sec 14.11): second order in time, the convection not held
// bounded -- a street of eddies is what there is to see; two pressure
// corrections a step.
constexpr const char* timeSchemes =
    "ddtSchemes { default backward; }\ngradSchemes { default Gauss linear; }\n"
    "divSchemes\n{\n    default none;\n"
    "    div(phi,U) Gauss linearUpwind grad(U);\n"
    "    div((nuEff*dev2(T(grad(U))))) Gauss linear;\n}\n"
    "laplacianSchemes { default Gauss linear corrected; }\n"
    "interpolationSchemes { default linear; }\nsnGradSchemes { default corrected; }\n";

constexpr const char* timeSolution =
    "solvers\n{\n"
    "    p { solver GAMG; smoother GaussSeidel; tolerance 1e-7; relTol 0.01; }\n"
    "    pFinal { $p; relTol 0; }\n"
    "    \"(U|UFinal)\" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-8; "
    "relTol 0; }\n"
    "}\nPIMPLE\n{\n    nOuterCorrectors 1;\n    nCorrectors 2;\n"
    "    nNonOrthogonalCorrectors 1;\n}\n";

constexpr const char* slideName = "slide";

// The temperature at a face the fluid and a solid part share: each side's
// is found with the other's, the heat leaving one entering the other
// (sec 14.55).
std::string coupledHeat(const char* side, double start)
{
    return std::string(" { type compressible::turbulentTemperatureCoupledBaffleMixed; "
                       "Tnbr T; kappaMethod ")
        + side + "; value uniform " + num(start) + "; }\n";
}

// With the eddies modelled (sec 14.6): k and omega carried upwind, the
// distance to the wall their model asks for; the stop (residualMarks) is
// one the turbulent pipes had long settled by.
constexpr const char* eddySchemes =
    "ddtSchemes { default steadyState; }\ngradSchemes { default Gauss linear; }\n"
    "divSchemes\n{\n    default none;\n"
    "    div(phi,U) bounded Gauss linearUpwind grad(U);\n"
    "    div(phi,k) bounded Gauss upwind;\n    div(phi,omega) bounded Gauss upwind;\n"
    "    div((nuEff*dev2(T(grad(U))))) Gauss linear;\n}\n"
    "laplacianSchemes { default Gauss linear corrected; }\n"
    "interpolationSchemes { default linear; }\nsnGradSchemes { default corrected; }\n"
    "wallDist { method meshWave; }\n";

constexpr const char* eddySolution =
    "solvers\n{\n"
    "    p { solver GAMG; smoother GaussSeidel; tolerance 1e-8; relTol 0.05; }\n"
    "    \"(U|k|omega)\" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-9; "
    "relTol 0.1; }\n"
    "}\nSIMPLE\n{\n    nNonOrthogonalCorrectors 1;\n    consistent yes;\n"
    "}\n"
    "relaxationFactors { equations { \".*\" 0.9; } }\n";

// What comes in at an inlet is taken as stirred a twentieth of its speed,
// in eddies 7% of the inlet's width across: a pipe's flow, come from
// upstream.
double eddyEnergy(const Inlet& inlet)
{
    const double stirred = 0.05 * inlet.speed;
    return 1.5 * stirred * stirred;
}

double eddyRate(const Model& model, std::size_t inlet)
{
    const double width = Fluid::Solver::widthOf(model, inlet);
    return width > 0.0 ? std::sqrt(eddyEnergy(model.inlets[inlet]))
            / (std::sqrt(std::sqrt(0.09)) * 0.07 * width)
                       : 0.0;
}

bool steadyCase(const Model& model, const CaseOptions& options, Case& made, std::string& why)
{
    const bool unsteady = model.analysis == Analysis::Unsteady;
    if (model.resolution <= 0.0 || model.iterations <= 0) {
        why = "the resolution and the count of steps must be positive";
        return false;
    }
    if (unsteady && (model.timeEnd <= 0.0 || model.outputInterval <= 0.0)) {
        why = "the end time and the time between frames must be positive";
        return false;
    }
    // Heat through solid parts (sec 14.55): what is run with it so far
    const bool conjugate = !model.solids.empty();
    if (conjugate) {
        const std::string& first = model.solids.front().source;
        if (unsteady) {
            why = "heat through a solid part is run as a steady flow only so far: " + first;
        }
        else if (!model.heat) {
            why = "a solid part conducts heat only in a study that follows the fluid's heat: "
                + first;
        }
        else if (model.turbulence != Turbulence::Laminar || model.buoyancy) {
            why = "heat through a solid part is not run yet with the flow's eddies modelled, "
                  "nor with the fluid's warmth changing its weight: "
                + first;
        }
        else if (!model.movingWalls.empty() || !model.turningRegions.empty()) {
            why = "heat through a solid part is not run yet with a moving wall or a turning "
                  "region: "
                + first;
        }
        else if (!forcedWalls(model).empty()) {
            why = "heat through a solid part is not run yet with a force or a torque asked "
                  "on a part: "
                + first;
        }
        else if (model.inlets.empty() || model.farResolution > model.resolution) {
            why = "heat through a solid part is run with an inlet and cells of one size so "
                  "far: "
                + first;
        }
        for (const auto& solid : model.solids) {
            if (why.empty() && !(solid.conductivity > 0.0)) {
                why = "a solid part's conductivity must be positive: " + solid.source;
            }
        }
        if (!why.empty()) {
            return false;
        }
    }
    for (const auto& wall : model.heatedWalls) {
        if (wall.solid >= static_cast<int>(model.solids.size())) {
            why = "a heated wall is of a solid part the study has not: " + wall.source;
            return false;
        }
    }
    // What sets the fluid moving: an inlet, or a wall that moves along
    // itself; what comes in has to have a way out
    if (model.inlets.empty() && model.movingWalls.empty() && model.turningRegions.empty()) {
        if (!model.buoyancy) {
            why = "a steady flow needs an inlet or a moving wall";
            return false;
        }
        // or its warmth, which a wall has to give it
        if (model.heatedWalls.empty()) {
            why = "a fluid moved by its warmth alone needs a heated wall";
            return false;
        }
    }
    if (!model.inlets.empty() && model.outlets.empty()) {
        why = "a steady flow with an inlet needs an outlet";
        return false;
    }
    for (const auto& region : model.turningRegions) {
        const Vec3 along {region.to[0] - region.from[0],
                          region.to[1] - region.from[1],
                          region.to[2] - region.from[2]};
        if (!(region.radius > 0.0)
            || !(along[0] * along[0] + along[1] * along[1] + along[2] * along[2] > 0.0)) {
            why = "a turning region is a cylinder, and this one has no size";
            return false;
        }
        if (region.turning == 0.0) {
            why = "a turning region turns, one way or the other";
            return false;
        }
        if (solvesHeat(model)) {
            // carried by the function object the heat goes with the flow
            // as the region sees it; the solvers that take the fluid's
            // weight from its warmth are not measured with a region
            why = "a turning region is not run yet in a flow whose warmth changes the "
                  "fluid's weight, or whose heat is followed with its eddies modelled";
            return false;
        }
        // What is in the region turns with it: a wall's moving face in it
        // can only be one that turns as the region does, about the same
        // line -- a shaft's that goes on out of the region
        const double length =
            std::sqrt(along[0] * along[0] + along[1] * along[1] + along[2] * along[2]);
        for (const auto& wall : model.movingWalls) {
            if (wall.turns) {
                const Vec3 off {wall.centre[0] - region.from[0],
                                wall.centre[1] - region.from[1],
                                wall.centre[2] - region.from[2]};
                const double lined =
                    (wall.axis[0] * along[0] + wall.axis[1] * along[1] + wall.axis[2] * along[2])
                    / length;
                const double share =
                    (off[0] * along[0] + off[1] * along[1] + off[2] * along[2]) / (length * length);
                double beside = 0.0;
                for (int c = 0; c < 3; ++c) {
                    const double d = off[c] - share * along[c];
                    beside += d * d;
                }
                // (an axis the other way round with its turning the other
                // way is the same turning)
                if (std::fabs(std::fabs(lined) - 1.0) < 1.0e-9
                    && std::sqrt(beside) < 1.0e-9 * std::max(region.radius, 1.0e-6) + 1.0e-12
                    && std::fabs(wall.turning * lined - region.turning)
                        < 1.0e-9 * std::fabs(region.turning)) {
                    continue;
                }
            }
            for (const auto& t : wall.surface.triangles) {
                Vec3 middle {0.0, 0.0, 0.0};
                for (int i = 0; i < 3; ++i) {
                    const Vec3& corner = wall.surface.points[static_cast<std::size_t>(t[i])];
                    for (int c = 0; c < 3; ++c) {
                        middle[c] += corner[c] / 3.0;
                    }
                }
                if (inRegion(region, middle)) {
                    why = "a moving wall's face is in a turning region and moves another "
                          "way: the walls in the region turn with it";
                    return false;
                }
            }
        }
        if (unsteady) {
            // Through time the region's cells slide past the still ones at
            // its rim, and the still ones need room: with one cell between
            // the rim and a wall the two sides' faces no longer lie on each
            // other and the solver stops on a division by zero; with two it
            // runs (docs/FluidSimulation.md sec 14.53). Looked for at
            // places a cell apart over the faces of the fluid's space.
            // (a round wall's faces are flat pieces that cut inside its
            // radius: an eighth of the two cells is left for that)
            const double room = 1.75 * model.resolution;
            const auto& points = model.domain.points;
            for (const auto& t : model.domain.triangles) {
                const Vec3& a = points[static_cast<std::size_t>(t[0])];
                const Vec3& b = points[static_cast<std::size_t>(t[1])];
                const Vec3& c = points[static_cast<std::size_t>(t[2])];
                double longest = 0.0;
                for (const auto& [p, q] : {std::pair {&a, &b}, {&b, &c}, {&c, &a}}) {
                    longest = std::max(longest,
                                       std::sqrt(((*p)[0] - (*q)[0]) * ((*p)[0] - (*q)[0])
                                                 + ((*p)[1] - (*q)[1]) * ((*p)[1] - (*q)[1])
                                                 + ((*p)[2] - (*q)[2]) * ((*p)[2] - (*q)[2])));
                }
                const int n = std::clamp(static_cast<int>(std::ceil(longest / model.resolution)),
                                         1,
                                         64);
                for (int i = 0; i <= n; ++i) {
                    for (int j = 0; i + j <= n; ++j) {
                        const double u = static_cast<double>(i) / n;
                        const double v = static_cast<double>(j) / n;
                        double share = 0.0;
                        Vec3 off {};
                        for (int k = 0; k < 3; ++k) {
                            off[k] = (1.0 - u - v) * a[k] + u * b[k] + v * c[k] - region.from[k];
                            share += off[k] * along[k];
                        }
                        share /= length * length;
                        if (share < 1.0e-6 || share > 1.0 - 1.0e-6) {
                            continue;
                        }
                        double beside = 0.0;
                        for (int k = 0; k < 3; ++k) {
                            const double d = off[k] - share * along[k];
                            beside += d * d;
                        }
                        const double out = std::sqrt(beside) - region.radius;
                        if (out > 1.0e-9 * region.radius && out < room) {
                            why = "less than two cells lie between a turning region's rim and "
                                  "a wall about it ("
                                + num(std::round(out * 1.0e5) / 100.0) + " mm, the cells "
                                + num(model.resolution * 1000.0)
                                + " mm): through time the turning cells cannot slide past the "
                                  "still ones there. Use smaller cells, or a region that ends "
                                  "further from the wall: "
                                + region.source;
                            return false;
                        }
                    }
                }
            }
        }
    }
    Material liquid;
    liquidOf(model, liquid);
    if (!(liquid.density > 0.0) || !(liquid.viscosity > 0.0)) {
        why = "the fluid's density and viscosity must be positive";
        return false;
    }
    if (model.turbulence == Turbulence::KOmegaSST && model.inlets.empty()) {
        why = "a turbulent flow's eddies are sized by an inlet, and this one has none: "
              "a space stirred by a moving wall alone is run laminar";
        return false;
    }
    if (model.buoyancy) {
        if (!model.heat) {
            why = "the fluid's warmth changes its weight only where its heat is followed";
            return false;
        }
        const Vec3& g = model.gravity;
        if (!(g[0] * g[0] + g[1] * g[1] + g[2] * g[2] > 0.0)) {
            why = "without gravity the fluid's warmth does not change its weight";
            return false;
        }
    }
    if (model.heat) {
        // The heat is carried by the flow and conducted, the flow not
        // changed by it (sec 14.27)
        if (!(diffusivityOf(liquid) > 0.0)) {
            why = "the fluid's conductivity and specific heat must be positive";
            return false;
        }
        if (model.turbulence != Turbulence::Laminar && model.buoyancy) {
            why = "the heat of a flow with its eddies modelled whose warmth changes its "
                  "weight is not followed yet";
            return false;
        }
    }
    else {
        if (!model.heatedWalls.empty()) {
            why = "a heated wall is of a study that follows the fluid's heat: "
                + model.heatedWalls.front().source;
            return false;
        }
        for (const auto& monitor : model.monitors) {
            if (monitor.kind == MonitorKind::Temperature) {
                why = "a temperature is of a study that follows the fluid's heat: "
                    + monitor.source;
                return false;
            }
        }
    }
    if (model.turbulence == Turbulence::KOmegaSST) {
        for (std::size_t i = 0; i < model.inlets.size(); ++i) {
            if (!(widthOf(model, i) > 0.0)) {
                why = "the fluid's space has nothing of the inlet, to size the eddies that "
                      "come in by: "
                    + model.inlets[i].source;
                return false;
            }
        }
    }
    Vec3 low {};
    Vec3 high {};
    if (model.domain.triangles.empty() || !boxOf(model.domain, low, high)) {
        why = "the study has no space for the fluid: no closed space inside its walls";
        return false;
    }
    for (const auto& monitor : model.monitors) {
        if (monitor.kind == MonitorKind::Height) {
            why = "a steady flow has no surface to take the height of: " + monitor.source;
            return false;
        }
    }
    // the cells are the fluid's and the solid parts' together
    for (const auto& solid : model.solids) {
        for (const auto& point : solid.surface.points) {
            for (std::size_t i = 0; i < 3; ++i) {
                low[i] = std::min(low[i], point[i]);
                high[i] = std::max(high[i], point[i]);
            }
        }
    }
    // The background mesh: the fluid's box in whole cells, as near the
    // resolution as fit it, and a little over a cell and a half about it.
    // No face of the fluid lies on its side, and the cells the box's own
    // faces cut have their centres just outside them: the mesher leaves
    // those out and draws the next ones to the face, half as thick again
    // as the rest. At a cell and a half exactly the centres were on the
    // faces, and whether such a cell was the fluid's fell to the last
    // digit: an outlet came out with a layer of cells a sixth as thick as
    // the rest before it, and the solver's step followed them
    // (docs/FluidSimulation.md sec 14.13).
    const double cell = model.resolution;
    // Far from the walls the cells may be coarser: the background mesh is
    // of those, a power of two of the resolution, and the walls are cut
    // down to the resolution that many levels on (docs/FluidSimulation.md
    // sec 14.20); the openings and what the fluid slides along keep the
    // background's
    const int levels = model.farResolution > model.resolution
        ? static_cast<int>(std::lround(std::log2(model.farResolution / model.resolution)))
        : 0;
    const double base = cell * std::ldexp(1.0, levels);
    const double about = 1.6;
    Model around = model;
    for (std::size_t i = 0; i < 3; ++i) {
        if (!(high[i] > low[i])) {
            why = "the study has no space for the fluid: it has no size";
            return false;
        }
        const long across = std::max(std::lround((high[i] - low[i]) / base), 1L);
        const double fitted = (high[i] - low[i]) / static_cast<double>(across);
        around.space.min[i] = low[i] - about * fitted;
        around.space.max[i] = high[i] + about * fitted;
        made.cells[i] = across + 3;
    }
    around.space.open = {};
    // Where the mesh is: a point of the fluid off every cell's face and
    // centre, and still inside
    // (and so a point of each solid part, for its cells to be found from)
    const auto clearOf = [&](const Surface& closed, Vec3& at) {
        const auto points = sampled(closed, base);
        for (std::size_t k = 0; k < points.size(); ++k) {
            const Vec3& p = points[(points.size() / 2 + k) % points.size()];
            // in a cell of the background mesh that is the fluid's all
            // round its centre: the mesher keeps what it reaches from
            // here, and from a cell a wall cuts through it may reach
            // nothing
            Vec3 centre {};
            Vec3 size {};
            for (std::size_t i = 0; i < 3; ++i) {
                size[i] = (around.space.max[i] - around.space.min[i])
                    / static_cast<double>(made.cells[i]);
                centre[i] = around.space.min[i]
                    + (std::floor((p[i] - around.space.min[i]) / size[i]) + 0.5) * size[i];
            }
            bool clear = inside(closed, centre);
            for (std::size_t i = 0; i < 3 && clear; ++i) {
                for (double way : {-0.45, 0.45}) {
                    Vec3 beside = centre;
                    beside[i] += way * size[i];
                    clear = clear && inside(closed, beside);
                }
            }
            const Vec3 moved {centre[0] + 0.137 * size[0],
                              centre[1] + 0.151 * size[1],
                              centre[2] + 0.173 * size[2]};
            if (clear && inside(closed, moved)) {
                at = moved;
                return true;
            }
        }
        return false;
    };
    const bool found = clearOf(model.domain, made.inside);
    std::vector<Vec3> within(model.solids.size());
    for (std::size_t r = 0; r < model.solids.size(); ++r) {
        if (!clearOf(model.solids[r].surface, within[r])) {
            why = "the solid part holds no cell at this resolution: " + model.solids[r].source;
            return false;
        }
    }
    if (!found) {
        why = "the fluid's space holds no cell at this resolution";
        return false;
    }
    const std::size_t openings = model.inlets.size() + model.outlets.size();
    // Through time a turning region's cells turn (sec 14.44); a steady
    // flow is the one seen from a frame turning with them (sec 14.36)
    const bool sliding = unsteady && !model.turningRegions.empty();
    // A turning wall's face may then be part on cells that turn and part
    // on still ones (a shaft that goes on out of the region). Its faces on
    // the turning cells are made a patch of their own, "...Turned", once
    // the mesh is there: they go as their cells do, to the last digit --
    // the solver stops at a closed space whose walls let through what the
    // moving cells do not account for. What is summed over the face is
    // summed over both.
    const auto split = [&](std::size_t k) {
        return sliding && model.movingWalls[k].turns;
    };
    const auto movingOver = [&](std::size_t k) {
        const std::string name = "moving" + std::to_string(k);
        return split(k) ? "\"" + name + "(Turned)?\"" : name;
    };
    // Each patch of the mesh: its name, which of the domain's it is, and
    // whether the fluid holds to it
    struct Patch
    {
        std::string name;
        int of = 0;
        bool wall = false;
        const MovingWall* moving = nullptr;
        const HeatedWall* heated = nullptr;
        // the faces of a solid part the fluid touches: no patch of the
        // mesher's but a zone's faces, the part's cells behind them
        const Solid* solid = nullptr;
    };
    std::vector<Patch> patches {{"wall", 0, true}};
    for (std::size_t k = 0; k < openings; ++k) {
        patches.push_back({openingName(model, k), static_cast<int>(k) + 1, false});
    }
    // what the fluid slides along, after the openings as its patch is
    const bool slides = anySlide(model);
    if (slides) {
        patches.push_back({slideName, slidePatch(model), false});
    }
    // The walls a force is asked of, each a patch of its own: the solver
    // sums the fluid's push and drag over a patch
    const std::vector<int> forced = forcedWalls(model);
    made.forces.clear();
    made.wallAreas.clear();
    for (std::size_t j = 0; j < forced.size(); ++j) {
        patches.push_back({"forced" + std::to_string(j), forcedPatch(model, j), true});
        made.forces.push_back("force" + std::to_string(j));
    }
    // and each wall that moves along itself
    for (std::size_t k = 0; k < model.movingWalls.size(); ++k) {
        const int warm = model.movingWalls[k].heated;
        patches.push_back(
            {"moving" + std::to_string(k),
             movingPatch(model, k),
             true,
             &model.movingWalls[k],
             warm >= 0 && static_cast<std::size_t>(warm) < model.heatedWalls.size()
                 ? &model.heatedWalls[static_cast<std::size_t>(warm)]
                 : nullptr});
    }
    // and each heated one
    for (std::size_t k = 0; k < model.heatedWalls.size(); ++k) {
        if (model.heatedWalls[k].solid >= 0) {
            continue;  // a face of a solid part the fluid does not touch
        }
        patches.push_back({"heated" + std::to_string(k), heatedPatch(model, k), true, nullptr,
                           &model.heatedWalls[k]});
    }
    // and the faces of each solid part the fluid touches
    for (std::size_t r = 0; r < model.solids.size(); ++r) {
        patches.push_back({solidName(r), solidPatch(model, r), true, nullptr, nullptr,
                           &model.solids[r]});
    }
    auto& files = made.files;
    files["system/blockMeshDict"] = blockMeshDict(around, made.cells);
    std::ostringstream snappy;
    const WallLayers layers = wallLayers(model, cell);
    snappy << "castellatedMesh true;\nsnap true;\naddLayers "
           << (layers.count > 0 ? "true" : "false") << ";\ngeometry\n{\n";
    const std::vector<double> areas = patchAreas(
        model.domain, static_cast<std::size_t>(solidPatch(model, model.solids.size())));
    // What each force is summed over: the wall's own patch, and the moving
    // faces that are of the wall, which have patches of their own. A wall
    // the fluid touches by its moving faces alone has no patch of its own.
    std::vector<std::string> summed(forced.size());
    for (std::size_t j = 0; j < forced.size(); ++j) {
        for (std::size_t k = 0; k < model.movingWalls.size(); ++k) {
            if (model.movingWalls[k].wall == forced[j]) {
                summed[j] += " " + movingOver(k);
            }
        }
    }
    // and the wall's heated faces, the patches of the heated walls that
    // are of it (those the fluid touches: one had by moving faces alone
    // has no patch, and the moving faces are counted above)
    for (std::size_t j = 0; j < forced.size(); ++j) {
        for (std::size_t k = 0; k < model.heatedWalls.size(); ++k) {
            if (model.heatedWalls[k].wall == forced[j]
                && !patchOf(model.domain, heatedPatch(model, k)).triangles.empty()) {
                summed[j] += " heated" + std::to_string(k);
            }
        }
    }
    // Likewise what each heated wall's heat is summed over: its own patch,
    // and the moving faces that are its too (a warm shaft that turns). One
    // the fluid touches by such faces alone has no patch of its own.
    made.heatedOver.assign(model.heatedWalls.size(), {});
    for (std::size_t k = 0; k < model.movingWalls.size(); ++k) {
        const int warm = model.movingWalls[k].heated;
        if (warm >= 0 && static_cast<std::size_t>(warm) < model.heatedWalls.size()) {
            made.heatedOver[static_cast<std::size_t>(warm)].push_back(movingOver(k));
        }
    }
    std::vector<Patch> kept;
    for (const auto& patch : patches) {
        const std::string& name = patch.name;
        const Surface piece = patchOf(model.domain, patch.of);
        const bool ofForce =
            patch.wall && !patch.moving && !patch.heated && !patch.solid && patch.of != 0;
        if (patch.heated && !patch.moving) {
            auto& over = made.heatedOver[static_cast<std::size_t>(
                patch.of - heatedPatch(model, 0))];
            if (piece.triangles.empty() && !over.empty()) {
                continue;
            }
            over.insert(over.begin(), name);
        }
        if (ofForce) {
            const auto j = static_cast<std::size_t>(patch.of - forcedPatch(model, 0));
            if (piece.triangles.empty() && !summed[j].empty()) {
                summed[j].erase(0, 1);
                continue;
            }
            summed[j] = name + summed[j];
        }
        kept.push_back(patch);
        if (patch.wall) {
            if (piece.triangles.empty() && patch.moving) {
                why = "the fluid touches nothing of the moving wall's face: "
                    + patch.moving->source;
                return false;
            }
            if (piece.triangles.empty() && patch.heated && !patch.moving) {
                why = "the fluid touches nothing of the heated wall's faces: "
                    + patch.heated->source;
                return false;
            }
            if (piece.triangles.empty() && patch.solid) {
                why = "the fluid touches nothing of the solid part: " + patch.solid->source;
                return false;
            }
            if (piece.triangles.empty() && patch.of != 0) {
                for (const auto& monitor : model.monitors) {
                    if (ofAWall(monitor.kind)
                        && monitor.wall == forced[static_cast<std::size_t>(
                               patch.of - forcedPatch(model, 0))]) {
                        why = "the fluid touches nothing of the part a force is asked on: "
                            + monitor.source;
                    }
                }
                return false;
            }
            made.wallAreas[name] = areas[static_cast<std::size_t>(patch.of)];
        }
        files["constant/triSurface/" + name + ".stl"] = stlOf(piece, name);
        snappy << "    " << name << " { type triSurfaceMesh; file \"" << name << ".stl\"; }\n";
    }
    patches = kept;
    // A solid part's other faces are the mesh's own walls: those of a
    // heated wall a patch each, the rest one that lets no heat through
    struct Outside
    {
        std::string name;
        std::size_t solid = 0;
        const HeatedWall* heated = nullptr;
    };
    std::vector<Outside> outsides;
    for (std::size_t r = 0; r < model.solids.size(); ++r) {
        const Surface& faces = model.solids[r].surface;
        for (std::size_t k = 0; k <= model.heatedWalls.size(); ++k) {
            const Surface piece = patchOf(faces, static_cast<int>(k));
            if (k > 0 && model.heatedWalls[k - 1].solid == static_cast<int>(r)
                && piece.triangles.empty()) {
                why = "the solid part has nothing of the heated wall's faces: "
                    + model.heatedWalls[k - 1].source;
                return false;
            }
            if (piece.triangles.empty()) {
                continue;
            }
            const std::string name =
                k == 0 ? solidName(r) + "Out" : "heated" + std::to_string(k - 1);
            outsides.push_back({name, r, k == 0 ? nullptr : &model.heatedWalls[k - 1]});
            files["constant/triSurface/" + name + ".stl"] = stlOf(piece, name);
            snappy << "    " << name << " { type triSurfaceMesh; file \"" << name
                   << ".stl\"; }\n";
        }
    }
    // the boxes the cells are finer in: so many of the walls' levels as
    // bring the far cells down to theirs
    std::ostringstream regions;
    for (std::size_t k = 0; k < model.finer.size(); ++k) {
        const auto& box = model.finer[k];
        const int level = box.resolution > 0.0
            ? std::min(levels,
                       static_cast<int>(std::lround(std::log2(base / box.resolution))))
            : 0;
        if (level <= 0) {
            continue;
        }
        snappy << "    finer" << k << " { type searchableBox; min " << vec(box.min) << "; max "
               << vec(box.max) << "; }\n";
        regions << " finer" << k << " { mode inside; levels ((1e15 " << level << ")); }";
    }
    // A turning region's round face is a surface the cells' faces are
    // fitted to, as they are to a wall, and what is inside it a zone of
    // the mesh. (Left to the cells whose middles are in the region, its
    // edge goes in steps, and the fluid at the steps is thrown about: the
    // shaft in its bore was then off by 27% of the rim's speed at the
    // worst cell, 3% fitted -- sec 14.36.)
    for (std::size_t r = 0; r < model.turningRegions.size(); ++r) {
        const TurningRegion& region = model.turningRegions[r];
        snappy << "    turning" << r << " { type searchableCylinder; point1 " << vec(region.from)
               << "; point2 " << vec(region.to) << "; radius " << num(region.radius) << "; }\n";
    }
    snappy << "}\ncastellatedMeshControls\n{\n"
              "    maxLocalCells 4000000;\n    maxGlobalCells 16000000;\n"
              "    minRefinementCells 0;\n    nCellsBetweenLevels "
           << (levels > 0 ? 3 : 2) << ";\n    features ();\n"
              "    refinementSurfaces\n    {\n";
    for (const auto& patch : patches) {
        const int level = patch.wall ? levels : 0;
        if (patch.solid) {
            // the part's cells are those reached from a point in it
            // without crossing these faces or the mesh's walls
            snappy << "        " << patch.name << " { level (" << level << " " << level
                   << "); faceZone " << patch.name << "; cellZone " << patch.name
                   << "; cellZoneInside insidePoint; insidePoint "
                   << vec(within[static_cast<std::size_t>(patch.solid - model.solids.data())])
                   << "; }\n";
            continue;
        }
        snappy << "        " << patch.name << " { level (" << level << " " << level
               << "); patchInfo { type " << (patch.wall ? "wall" : "patch") << "; } }\n";
    }
    for (const auto& outside : outsides) {
        snappy << "        " << outside.name << " { level (" << levels << " " << levels
               << "); patchInfo { type wall; } }\n";
    }
    for (std::size_t r = 0; r < model.turningRegions.size(); ++r) {
        // (through time its round face is the two patches the turning
        // cells slide along the still ones by)
        snappy << "        turning" << r << " { level (" << levels << " " << levels << "); "
               << (sliding ? "faceType boundary; " : "") << "faceZone turning" << r
               << "; cellZone turning" << r << "; cellZoneInside inside; }\n";
    }
    snappy << "    }\n    resolveFeatureAngle 30;\n    refinementRegions {" << regions.str()
           << "}\n    locationInMesh " << vec(made.inside)
           << ";\n    allowFreeStandingZoneFaces false;\n}\n"
              "snapControls\n{\n    nSmoothPatch 3;\n    tolerance 2.0;\n    nSolveIter 30;\n"
              "    nRelaxIter 5;\n    nFeatureSnapIter 10;\n    implicitFeatureSnap true;\n"
              "    explicitFeatureSnap false;\n    multiRegionFeatureSnap true;\n}\n"
              "addLayersControls\n{\n";
    if (layers.count > 0) {
        // Sized in metres, not as shares of the cell: the first is far
        // thinner than any share the mesher takes well, and each wall's
        // patch gets them -- the one a force is asked of too
        snappy << "    relativeSizes false;\n    layers\n    {\n";
        for (const auto& patch : patches) {
            if (patch.wall) {
                snappy << "        " << patch.name << " { nSurfaceLayers " << layers.count
                       << "; }\n";
            }
        }
        snappy << "    }\n    expansionRatio 1.3;\n    firstLayerThickness " << num(layers.first)
               << ";\n    minThickness " << num(0.1 * layers.first) << ";\n";
    }
    else {
        snappy << "    relativeSizes true;\n    layers {}\n"
                  "    expansionRatio 1.0;\n    finalLayerThickness 0.3;\n    minThickness 0.1;\n";
    }
    // A layer a thousandth of its cell thick is a face the twist check of a
    // snapped cell refuses at 0.02, and a cell under the volume check's
    // floor: they are held looser only when layers are asked for
    const bool thin = layers.count > 0;
    snappy << "    nGrow 0;\n    featureAngle 60;\n    nRelaxIter 3;\n"
              "    nSmoothSurfaceNormals 1;\n    nSmoothNormals 3;\n    nSmoothThickness 10;\n"
              "    maxFaceThicknessRatio 0.5;\n    maxThicknessToMedialRatio 0.3;\n"
              "    minMedialAxisAngle 90;\n    nBufferCellsNoExtrude 0;\n    nLayerIter 50;\n}\n"
              "meshQualityControls\n{\n    maxNonOrtho 65;\n    maxBoundarySkewness 20;\n"
              "    maxInternalSkewness 4;\n    maxConcave 80;\n    minVol "
           << (thin ? "1e-18" : "1e-13")
           << ";\n    minTetQuality 1e-15;\n    minArea -1;\n    minTwist "
           << (thin ? "0.001" : "0.02") << ";\n    minDeterminant " << (thin ? "1e-06" : "0.001")
           << ";\n    minFaceWeight 0.05;\n    minVolRatio 0.01;\n"
              "    minTriangleTwist -1;\n    nSmoothScale 4;\n    errorReduction 0.75;\n}\n"
              "mergeTolerance 1e-6;\n";
    files["system/snappyHexMeshDict"] = dictionary("snappyHexMeshDict", snappy.str());

    // The fields are written each some steps, to go on from, and the faces'
    // pressure goes with them: a frame of the flow as it settles, and one
    // at its end -- the solver writes when it has settled
    const int every = std::max(model.iterations / 40, 1);
    const std::string each = "        writeControl timeStep;\n        writeInterval 1;\n";
    std::ostringstream control;
    if (unsteady) {
        // Through time: the step is the solver's own, as long as the fluid
        // crosses no more than a cell in it, and starts as if it came in
        // at the fastest inlet's speed
        double fastest = 0.0;
        for (const auto& inlet : model.inlets) {
            fastest = std::max(fastest, inlet.speed);
        }
        for (const auto& wall : model.movingWalls) {
            const Vec3& v = wall.velocity;
            fastest = std::max(fastest, std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]));
            fastest = std::max(fastest, wall.rim);
        }
        for (const auto& region : model.turningRegions) {
            fastest = std::max(fastest, std::fabs(region.turning) * region.radius);
        }
        if (model.buoyancy) {
            // and a fluid moved by its warmth as if it had fallen the
            // height of its space lighter by all the warmth there is
            double low = model.temperature;
            double high = model.temperature;
            for (const auto& inlet : model.inlets) {
                low = std::min(low, inlet.temperature);
                high = std::max(high, inlet.temperature);
            }
            for (const auto& wall : model.heatedWalls) {
                if (wall.by == HeatBy::Temperature) {
                    low = std::min(low, wall.temperature);
                    high = std::max(high, wall.temperature);
                }
            }
            const Vec3& g = model.gravity;
            const double pull = std::sqrt(g[0] * g[0] + g[1] * g[1] + g[2] * g[2]);
            double height = 0.0;
            for (std::size_t a = 0; a < 3; ++a) {
                height += std::abs(g[a]) / pull * (model.space.max[a] - model.space.min[a]);
            }
            fastest = std::max(
                fastest,
                std::sqrt(pull * std::abs(liquid.expansion) * (high - low) * height));
        }
        const double first =
            std::min(fastest > 0.0 ? 0.2 * cell / fastest : model.outputInterval,
                     model.outputInterval);
        control << "application " << solverName(model) << ";\nstartFrom startTime;\nstartTime 0;\n"
                << "stopAt endTime;\nendTime "
                << num(goesOn(model) ? model.timeMost : model.timeEnd) << ";\ndeltaT "
                << num(first) << ";\nadjustTimeStep yes;\nmaxCo 1;\nmaxDeltaT "
                << num(model.outputInterval)
                << ";\nwriteControl adjustable;\nwriteInterval " << num(model.outputInterval)
                << ";\n";
    }
    else {
        control << "application " << solverName(model) << ";\nstartFrom startTime;\nstartTime 0;\n"
                << "stopAt endTime;\nendTime " << model.iterations
                << ";\ndeltaT 1;\nwriteControl timeStep;\nwriteInterval " << every << ";\n";
    }
    // The fluid's heat: its temperature carried by the flow as it stands
    // at each step and conducted, solved after the flow's own step and
    // before anything is read of it
    // -- but where its warmth changes its weight the solver follows it
    // itself, the two being one settling
    const std::string held = pressureName(model);
    const std::string shown = shownPressureName(model);
    const bool own = solvesHeat(model);
    // What is read of a fluid whose warmth changes its weight is its
    // pressure over what the surroundings, still and as warm as the fluid
    // began, have at the same height (sec 14.33): the solver's p_rgh is
    // that less (rhok - 1) gh, which is nothing only where the fluid is as
    // warm as it began. Made of the solver's own fields in three steps, so
    // that the faces have their own values and not their cells'.
    const std::string shownFunction = model.buoyancy
        ? "    weighed { type multiply; libs (fieldFunctionObjects); fields (rhok gh); "
          "result weighed; writeControl none; }\n"
          "    whole { type add; libs (fieldFunctionObjects); fields (p_rgh weighed); "
          "result whole; writeControl none; }\n"
          "    " + shown + " { type subtract; libs (fieldFunctionObjects); fields (whole gh); "
          "result " + shown + "; writeControl none; }\n"
        : std::string();
    const std::string heatFunction = model.heat && !own
        ? "    heat\n    {\n        type scalarTransport;\n        libs (solverFunctionObjects);\n"
          "        field T;\n        D "
            + num(diffusivityOf(liquid)) + ";\n        nCorr 0;\n        schemesField T;\n        writeControl writeTime;\n    }\n"
        : std::string();
    control << "purgeWrite 1;\nwriteFormat binary;\nwritePrecision 8;\ntimeFormat general;\n"
            << "timePrecision 10;\nrunTimeModifiable no;\nfunctions\n{\n"
            << heatFunction << shownFunction
            << "    skin\n    {\n        type surfaces;\n        libs (sampling);\n"
               "        writeControl writeTime;\n        surfaceFormat vtk;\n"
               "        formatOptions { vtk { format ascii; legacy true; } }\n"
               "        fields ("
            << shown << (model.heat ? " T" : "") << ");\n        interpolationScheme cellPoint;\n"
               "        surfaces\n        {\n";
    for (const auto& name : skinPatches(model)) {
        std::string over = name;
        for (std::size_t k = 0; k < model.movingWalls.size(); ++k) {
            if (name == "moving" + std::to_string(k)) {
                over = movingOver(k);
            }
        }
        control << "            " << name << " { type patch; patches (" << over
                << "); interpolate true; }\n";
    }
    control << "        }\n    }\n";
    for (const auto& patch : patches) {
        if (patch.wall) {
            continue;
        }
        if (model.heat && patch.name != slideName) {
            // what crosses the opening mixed: each face's by its flow
            control << "    " << patch.name
                    << "T\n    {\n        type surfaceFieldValue;\n"
                       "        libs (fieldFunctionObjects);\n"
                    << each
                    << "        fields (T);\n        operation weightedAverage;\n"
                       "        weightField phi;\n        regionType patch;\n        name "
                    << patch.name << ";\n        writeFields no;\n    }\n";
        }
        for (const char* what : {"P", "Q"}) {
            control << "    " << patch.name << what
                    << "\n    {\n        type surfaceFieldValue;\n"
                       "        libs (fieldFunctionObjects);\n"
                    << each << "        fields (" << (*what == 'P' ? shown.c_str() : "phi")
                    << ");\n        operation " << (*what == 'P' ? "areaAverage" : "sum")
                    << ";\n        regionType patch;\n        name " << patch.name
                    << ";\n        writeFields no;\n    }\n";
        }
    }
    if (!model.heatedWalls.empty() || conjugate) {
        // What a heated wall gives the fluid: the temperature's slope at
        // it, summed over its faces -- by the conductivity, W. The slope a
        // field's gradient has at a wall is the one between the wall and
        // the cell at it.
        control << "    " << slopeName
                << "\n    {\n        type grad;\n        libs (fieldFunctionObjects);\n"
                   "        field T;\n        result "
                << slopeName << ";\n        writeControl none;\n    }\n";
        const bool stirred = model.turbulence != Turbulence::Laminar;
        if (stirred) {
            // and what the eddies carry at the wall, by the wall's law:
            // their diffusivity there times the same slope
            control << "    " << eddySlopeName
                    << "\n    {\n        type multiply;\n        libs (fieldFunctionObjects);\n"
                       "        fields (alphat "
                    << slopeName << ");\n        result " << eddySlopeName
                    << ";\n        writeControl none;\n    }\n";
        }
        // what each solid part gives the fluid, the same way
        for (std::size_t r = 0; r < model.solids.size(); ++r) {
            control << "    " << solidName(r)
                    << "H\n    {\n        type surfaceFieldValue;\n"
                       "        libs (fieldFunctionObjects);\n"
                    << each << "        fields (" << slopeName
                    << ");\n        operation areaNormalIntegrate;\n"
                       "        regionType patch;\n        name fluid_to_"
                    << solidName(r) << ";\n        writeFields no;\n    }\n";
        }
        for (std::size_t k = 0; k < model.heatedWalls.size(); ++k) {
            if (model.heatedWalls[k].solid >= 0) {
                continue;  // in its part's region, below
            }
            const std::string name = "heated" + std::to_string(k);
            // over its own patch -- named alone as it was before a moving
            // face could be heated -- or over those it has
            const auto& over = made.heatedOver[k];
            std::string where = "name " + name;
            if (over.size() != 1 || over.front() != name) {
                where = "names (";
                for (std::size_t i = 0; i < over.size(); ++i) {
                    where += (i ? " " : "") + over[i];
                }
                where += ")";
            }
            control << "    " << name
                    << "H\n    {\n        type surfaceFieldValue;\n"
                       "        libs (fieldFunctionObjects);\n"
                    << each << "        fields (" << slopeName
                    << (stirred ? std::string(" ") + eddySlopeName : std::string())
                    << ");\n        operation areaNormalIntegrate;\n"
                       "        regionType patch;\n        "
                    << where << ";\n        writeFields no;\n    }\n";
        }
    }
    std::string probes;
    for (const auto& monitor : model.monitors) {
        if (monitor.kind == MonitorKind::Pressure) {
            probes += " " + vec(monitor.point);
        }
    }
    if (!probes.empty()) {
        control << "    pressure\n    {\n        type probes;\n        libs (sampling);\n"
                << each << "        fields (" << shown << ");\n        probeLocations (" << probes
                << " );\n    }\n";
    }
    std::string warm;
    for (const auto& monitor : model.monitors) {
        if (monitor.kind == MonitorKind::Temperature) {
            warm += " " + vec(monitor.point);
        }
    }
    if (!warm.empty()) {
        control << "    temperature\n    {\n        type probes;\n        libs (sampling);\n"
                << each << "        fields (T);\n        probeLocations (" << warm
                << " );\n    }\n";
    }
    // The fluid's force on each wall one is asked of, at every step: its
    // push and its drag summed over the wall's patch. The solver's
    // pressure is over the density, so it is told the density to give
    // newtons.
    for (std::size_t j = 0; j < forced.size(); ++j) {
        control << "    " << made.forces[j]
                << "\n    {\n        type forces;\n        libs (forces);\n"
                << each << "        patches (" << summed[j]
                << ");\n        rho rhoInf;\n        rhoInf " << num(liquid.density)
                << ";\n        CofR (0 0 0);\n        log no;\n"
                // the fluid's weight at rest pushes no wall here: the
                // pressure is the one over the still surroundings'
                << (own ? "        p " + shown + ";\n" : std::string()) << "    }\n";
    }
    // The fluid inside, each cell's own value at its centre: once, of a
    // steady flow as it is left; with every frame of one through time
    control << "    inside\n    {\n        type sets;\n        libs (sampling);\n"
            << "        writeControl " << (unsteady ? "writeTime" : "onEnd")
            << ";\n        setFormat raw;\n"
               "        interpolationScheme cell;\n        fields ("
            << shown << (model.heat ? " T U" : " U") << ");\n"
               "        sets { cells { type cellCentre; } }\n    }\n";
    if (goesOn(model) || conjugate) {
        // (heat through solid parts: its solver does not stop by its
        // residuals, and the backend ends it by them)
        // The run ends when the file of this name is put in its folder, the
        // fields written at that step: the backend puts it there past the
        // model's end, when the monitors have come to their cycle
        control << "    " << stopFile
                << "\n    {\n        type abort;\n        libs (utilityFunctionObjects);\n"
                   "        action writeNow;\n    }\n";
    }
    const bool eddies = model.turbulence == Turbulence::KOmegaSST;
    if (eddies) {
        // how far the first cell at the wall is from it, in the wall's own
        // units: what says whether the wall functions were in their range
        control << "    yPlus\n    {\n        type yPlus;\n        libs (fieldFunctionObjects);\n"
                   "        writeControl onEnd;\n    }\n";
    }
    control << "}\n";
    files["system/controlDict"] = dictionary("controlDict", control.str());
    std::string schemes = unsteady ? timeSchemes : (eddies ? eddySchemes : steadySchemes);
    if (unsteady && eddies) {
        // through time with the eddies modelled (sec 14.51): k and omega
        // carried upwind as in the steady flow, and the distance to the
        // wall their model asks for
        const std::string none = "    default none;\n";
        schemes.insert(schemes.find(none) + none.size(),
                       "    div(phi,k) Gauss upwind;\n    div(phi,omega) Gauss upwind;\n");
        schemes += "wallDist { method meshWave; }\n";
    }
    if (model.heat) {
        const std::string none = "    default none;\n";
        // With the eddies modelled, upwind as their own fields are: the
        // limited scheme never met its mark on the turbulent pipe, and
        // the heat its wall gave was the same to 0.03% (sec 14.32)
        schemes.insert(schemes.find(none) + none.size(),
                       std::string("    div(phi,T) ") + (unsteady ? "" : "bounded ")
                           + (eddies ? "Gauss upwind;\n" : "Gauss linearUpwind grad(T);\n"));
        if (!eddies) {
            // The slope it leans on is held between the neighbours'
            // values, which keeps the temperature within what comes in
            // and what the walls hold. A scheme limited by the
            // temperature itself (limitedLinear) never settled where
            // the flow goes round: sec 14.39
            const std::string slopes = "gradSchemes { default Gauss linear;";
            schemes.insert(schemes.find(slopes) + slopes.size(),
                           " grad(T) cellLimited Gauss linear 1;");
        }
    }
    files["system/fvSchemes"] = dictionary("fvSchemes", schemes);
    // With no opening nothing holds the pressure at a value: it is held
    // at the point the mesher starts from, which is the fluid's
    std::string solution = own
        ? (unsteady ? buoyantTimeSolution : (eddies ? eddyHeatSolution : buoyantSteadySolution))
        : unsteady ? timeSolution : (eddies ? eddySolution : steadySolution);
    if (unsteady && eddies) {
        const std::string solvers = "solvers\n{\n";
        solution.insert(solution.find(solvers) + solvers.size(),
                        "    \"(k|omega|kFinal|omegaFinal)\" { solver smoothSolver; smoother "
                        "symGaussSeidel; tolerance 1e-8; relTol 0; }\n");
    }
    if (!unsteady) {
        const Residuals marks = residualMarks(model);
        std::string stop = "    residualControl {";
        for (std::size_t k = 0; k < marks.fields.size(); ++k) {
            stop += " " + marks.fields[k] + " " + num(marks.marks[k]) + ";";
        }
        const std::string loop = "SIMPLE\n{\n";
        solution.insert(solution.find(loop) + loop.size(), stop + " }\n");
    }
    if (model.heat && !own) {
        // solved whole at each step: the temperature is then the one the
        // flow of that step would settle to, and when the flow has settled
        // so has it
        const std::string solvers = "solvers\n{\n";
        solution.insert(solution.find(solvers) + solvers.size(),
                        "    T { solver PBiCGStab; preconditioner DILU; tolerance 1e-9; "
                        "relTol 0; }\n");
    }
    if (sliding) {
        // the cells having moved, the fluxes through their faces are set
        // right before each step: a pressure-like unknown's equation
        const std::string solvers = "solvers\n{\n";
        solution.insert(solution.find(solvers) + solvers.size(),
                        "    \"pcorr.*\" { solver GAMG; smoother GaussSeidel; tolerance 1e-3; "
                        "relTol 0; }\n");
        const std::string loop = "PIMPLE\n{\n";
        solution.insert(solution.find(loop) + loop.size(), "    correctPhi yes;\n");
        // and each step gone over twice. Once, the fluid turns the tank
        // 4.6% less hard than it holds the paddle back, which cannot be;
        // twice, 0.6% (docs/FluidSimulation.md sec 14.47)
        const std::string once = "nOuterCorrectors 1;";
        if (const auto at = solution.find(once, solution.find(loop)); at != std::string::npos) {
            solution.replace(at, once.size(), "nOuterCorrectors 2;");
        }
    }
    if (model.outlets.empty()) {
        const std::string loop = unsteady ? "PIMPLE\n{\n" : "SIMPLE\n{\n";
        const auto at = solution.find(loop);
        solution.insert(at + loop.size(),
                        "    pRefPoint " + vec(made.inside) + ";\n    pRefValue 0;\n");
    }
    files["system/fvSolution"] = dictionary("fvSolution", solution);
    files["system/decomposeParDict"] = dictionary(
        "decomposeParDict",
        "numberOfSubdomains " + std::to_string(std::max(options.processes, 1))
            + ";\nmethod scotch;\n");
    files["constant/transportProperties"] = dictionary(
        "transportProperties",
        "transportModel Newtonian;\nnu " + num(liquid.viscosity / liquid.density) + ";\n"
            // lighter by its expansion each kelvin over what it starts at
            // -- by nothing where its warmth does not change its weight;
            // the eddies' share of the heat by their viscosity over Prt
            + (own
                   ? "beta " + (model.buoyancy ? num(liquid.expansion) : std::string("0"))
                         + ";\nTRef " + num(model.temperature)
                         + ";\nPr " + num(liquid.viscosity / liquid.density / diffusivityOf(liquid))
                         + ";\nPrt 0.85;\n"
                   : std::string()));
    if (own) {
        files["constant/g"] = header("uniformDimensionedVectorField", "g")
            + "dimensions [0 1 -2 0 0 0 0];\nvalue "
            + (model.buoyancy ? vec(model.gravity) : std::string("(0 0 0)")) + ";\n";
    }
    files["constant/turbulenceProperties"] = dictionary(
        "turbulenceProperties",
        eddies ? "simulationType RAS;\nRAS { RASModel kOmegaSST; turbulence on; printCoeffs off; }\n"
               : "simulationType laminar;\n");

    std::string velocity = header("volVectorField", "U")
        + "dimensions [0 1 -1 0 0 0 0];\ninternalField uniform (0 0 0);\nboundaryField\n{\n";
    std::string pressure = header("volScalarField", held)
        + "dimensions [0 2 -2 0 0 0 0];\ninternalField uniform 0;\nboundaryField\n{\n";
    // Where the pressure is left to the flow: its slope across the face is
    // none -- but of a fluid whose warmth changes its weight the slope is
    // what holds that weight there
    const std::string left = own
        ? " { type fixedFluxPressure; rho rhok; value uniform 0; }\n"
        : " { type zeroGradient; }\n";
    // Where the pressure is held, it is held over the surroundings': those
    // are still and as warm as the fluid began, so their pressure grows
    // downwards by that fluid's weight. The solver's p_rgh there is then
    // the held one and (1 - rhok) gh -- the fluid at the opening being
    // lighter or heavier than the surroundings beside it (sec 14.33)
    const auto heldAt = [&](double pascals, bool total) {
        const std::string value = num(pascals / liquid.density);
        if (!model.buoyancy) {
            return total ? " { type totalPressure; p0 uniform " + value + "; value uniform "
                               + value + "; }\n"
                         : " { type fixedValue; value uniform " + value + "; }\n";
        }
        return " { type exprMixed; fractionExpr \"1\"; gradientExpr \"0\"; valueExpr \""
            + value + " + (1 - rhok)*gh" + (total ? " - 0.5*neg(phi)*magSqr(U)" : "")
            + "\"; value uniform " + value + "; }\n";
    };
    for (std::size_t i = 0; i < model.inlets.size(); ++i) {
        const Inlet& inlet = model.inlets[i];
        const std::string name = openingName(model, i);
        switch (inlet.by) {
            case InletBy::FlowRate:
                // what comes in held, over whatever area the mesh gives
                // the face; the speed the same all over it
                velocity += "    " + name
                    + " { type flowRateInletVelocity; volumetricFlowRate "
                    + num(inlet.flowRate)
                    + "; extrapolateProfile false; value uniform (0 0 0); }\n";
                pressure += "    " + name + left;
                break;
            case InletBy::Pressure: {
                // the total pressure held: what comes in is what the flow
                // lets in, square to the face
                velocity += "    " + name
                    + " { type pressureInletVelocity; value uniform (0 0 0); }\n";
                pressure += "    " + name + heldAt(inlet.pressure, true);
                break;
            }
            case InletBy::Speed:
                velocity += "    " + name + " { type fixedValue; value uniform "
                    + vec({inlet.direction[0] * inlet.speed,
                           inlet.direction[1] * inlet.speed,
                           inlet.direction[2] * inlet.speed})
                    + "; }\n";
                pressure += "    " + name + left;
                break;
        }
    }
    for (std::size_t j = 0; j < model.outlets.size(); ++j) {
        const std::string name = openingName(model, model.inlets.size() + j);
        // through time an eddy may reach the outlet and draw fluid back
        // in: that comes at rest
        velocity += "    " + name
            + (unsteady ? " { type inletOutlet; inletValue uniform (0 0 0); "
                          "value uniform (0 0 0); }\n"
                        : " { type zeroGradient; }\n");
        pressure += "    " + name + heldAt(model.outlets[j].pressure, false);
    }
    // What the fluid slides along is a plain patch with the sliding said in
    // the fields: a patch of the mesher's 'symmetry' type is not drawn
    // onto its surface -- measured, a channel 3 cells deep came out 2
    const auto slid = [&](const char* how) {
        return slides ? "    " + std::string(slideName) + " { type " + how + "; }\n"
                      : std::string();
    };
    // a wall that moves along itself carries the fluid at it with it; one
    // that turns, each place of it at its own speed about the axis
    for (const auto& patch : patches) {
        if (patch.moving && patch.moving->turns) {
            velocity += "    " + patch.name + " { type rotatingWallVelocity; origin "
                + vec(patch.moving->centre) + "; axis " + vec(patch.moving->axis) + "; omega "
                + num(patch.moving->turning) + "; value uniform (0 0 0); }\n";
            if (sliding) {
                velocity += "    " + patch.name
                    + "Turned { type movingWallVelocity; value uniform (0 0 0); }\n";
            }
        }
        else if (patch.moving) {
            velocity += "    " + patch.name + " { type fixedValue; value uniform "
                + vec(patch.moving->velocity) + "; }\n";
        }
    }
    if (model.heat) {
        // K. What comes in has the inlet's; what leaves takes its own, and
        // what an eddy draws back in at an outlet comes as the fluid began.
        // A heated wall is held at its temperature, or gives its heat: the
        // temperature then rises into the wall by the flux over the
        // conductivity. The other walls let none through.
        std::string heat = header("volScalarField", "T")
            + "dimensions [0 0 0 1 0 0 0];\ninternalField uniform " + num(model.temperature)
            + ";\nboundaryField\n{\n";
        for (std::size_t i = 0; i < model.inlets.size(); ++i) {
            heat += "    " + openingName(model, i) + " { type fixedValue; value uniform "
                + num(model.inlets[i].temperature) + "; }\n";
        }
        for (std::size_t j = 0; j < model.outlets.size(); ++j) {
            heat += "    " + openingName(model, model.inlets.size() + j)
                + (unsteady ? " { type inletOutlet; inletValue uniform " + num(model.temperature)
                               + "; value uniform " + num(model.temperature) + "; }\n"
                            : std::string(" { type zeroGradient; }\n"));
        }
        for (const auto& patch : patches) {
            if (!patch.heated) {
                continue;
            }
            if (patch.heated->by == HeatBy::Flux && eddies) {
                // the eddies conduct at the wall too, by the wall's law:
                // the slope is the flux over both, as the solver has them
                // at each face
                heat += "    " + patch.name + " { type exprMixed; valueExpr \""
                    + num(model.temperature) + "\"; gradientExpr \"" + num(patch.heated->flux)
                    + "/(" + num(liquid.density * liquid.specificHeat) + "*("
                    + num(diffusivityOf(liquid)) + "+alphat))\"; fractionExpr \"0\"; "
                      "value uniform "
                    + num(model.temperature) + "; }\n";
                continue;
            }
            const std::string given = patch.heated->by == HeatBy::Temperature
                ? " { type fixedValue; value uniform " + num(patch.heated->temperature) + "; }\n"
                : " { type fixedGradient; gradient uniform "
                      + num(patch.heated->flux / liquid.conductivity) + "; }\n";
            heat += "    " + patch.name + given;
            if (sliding && patch.moving && patch.moving->turns) {
                heat += "    " + patch.name + "Turned" + given;
            }
        }
        for (std::size_t r = 0; r < model.solids.size(); ++r) {
            heat += "    fluid_to_" + solidName(r) + coupledHeat("fluidThermo", model.temperature);
        }
        files["0/T"] = heat + slid("zeroGradient") + "    \".*\" { type zeroGradient; }\n}\n";
    }
    // what passes between a turning region's two patches: every field
    std::string passed;
    if (sliding) {
        for (std::size_t r = 0; r < model.turningRegions.size(); ++r) {
            for (const char* side : {"In", "Out"}) {
                passed += "    turning" + std::to_string(r) + side
                    + " { type cyclicAMI; value $internalField; }\n";
            }
        }
        if (model.heat) {
            std::string& heat = files["0/T"];
            const std::string at = "boundaryField\n{\n";
            heat.insert(heat.find(at) + at.size(), passed);
        }
    }
    // (a wall on cells that turn carries the fluid with it, each face at
    // the speed it moves with; one on still cells at none)
    files["0/U"] = velocity + passed + slid("slip")
        + (sliding ? "    \".*\" { type movingWallVelocity; value uniform (0 0 0); }\n}\n"
                   : "    \".*\" { type noSlip; }\n}\n");
    files["0/" + held] = pressure + passed
        + (slides ? "    " + std::string(slideName) + left : std::string()) + "    \".*\"" + left
        + "}\n";
    if (own) {
        // the solver's own: the whole pressure, and the heat the eddies
        // carry -- none where the flow is laminar; where they are
        // modelled, at a wall by the wall's law for heat (Jayatilleke's),
        // which holds whatever the fluid's Prandtl number
        const auto found = [](const char* name, const char* dimensions, const std::string& at) {
            return header("volScalarField", name) + "dimensions " + dimensions
                + ";\ninternalField uniform 0;\nboundaryField\n{\n" + at + "}\n";
        };
        const std::string none = " { type calculated; value uniform 0; }\n";
        files["0/p"] = found("p", "[0 2 -2 0 0 0 0]", "    \".*\"" + none);
        std::string at;
        if (eddies) {
            for (std::size_t k = 0; k < model.inlets.size() + model.outlets.size(); ++k) {
                at += "    " + openingName(model, k) + none;
            }
            if (slides) {
                at += "    " + std::string(slideName) + none;
            }
            at += "    \".*\" { type alphatJayatillekeWallFunction; Prt 0.85; value uniform 0; }\n";
        }
        else {
            at = "    \".*\"" + none;
        }
        files["0/alphat"] = found("alphat", "[0 2 -1 0 0 0 0]", at);
    }
    if (eddies) {
        // the fluid starts as the first inlet's comes; what flows back in
        // at an outlet is taken as that too
        const std::string energy = num(eddyEnergy(model.inlets.front()));
        const std::string rate = num(eddyRate(model, 0));
        const auto start = [](const char* name, const char* dimensions, const std::string& all) {
            return header("volScalarField", name) + "dimensions " + dimensions
                + ";\ninternalField uniform " + all + ";\nboundaryField\n{\n";
        };
        std::string k = start("k", "[0 2 -2 0 0 0 0]", energy);
        std::string omega = start("omega", "[0 0 -1 0 0 0 0]", rate);
        std::string nut = start("nut", "[0 2 -1 0 0 0 0]", "0");
        for (std::size_t i = 0; i < model.inlets.size(); ++i) {
            const std::string name = openingName(model, i);
            if (model.inlets[i].by == InletBy::Pressure) {
                // no speed is given: the same share of the one the solver
                // finds there, in eddies the same share of the width
                k += "    " + name
                    + " { type turbulentIntensityKineticEnergyInlet; intensity 0.05; value "
                      "uniform "
                    + num(eddyEnergy(model.inlets[i])) + "; }\n";
                omega += "    " + name + " { type turbulentMixingLengthFrequencyInlet; mixingLength "
                    + num(0.07 * widthOf(model, i)) + "; value uniform " + num(eddyRate(model, i))
                    + "; }\n";
                nut += "    " + name + " { type calculated; value uniform 0; }\n";
                continue;
            }
            k += "    " + name + " { type fixedValue; value uniform "
                + num(eddyEnergy(model.inlets[i])) + "; }\n";
            omega += "    " + name + " { type fixedValue; value uniform "
                + num(eddyRate(model, i)) + "; }\n";
            nut += "    " + name + " { type calculated; value uniform 0; }\n";
        }
        for (std::size_t j = 0; j < model.outlets.size(); ++j) {
            const std::string name = openingName(model, model.inlets.size() + j);
            k += "    " + name + " { type inletOutlet; inletValue uniform " + energy
                + "; value uniform " + energy + "; }\n";
            omega += "    " + name + " { type inletOutlet; inletValue uniform " + rate
                + "; value uniform " + rate + "; }\n";
            nut += "    " + name + " { type calculated; value uniform 0; }\n";
        }
        files["0/k"] = k + passed + slid("zeroGradient") + "    \".*\" { type kqRWallFunction; value uniform " + energy + "; }\n}\n";
        files["0/omega"] =
            omega + passed + slid("zeroGradient") + "    \".*\" { type omegaWallFunction; value uniform " + rate + "; }\n}\n";
        files["0/nut"] = nut + passed
            + (slides ? "    " + std::string(slideName) + " { type calculated; value uniform 0; }\n"
                      : std::string())
            + "    \".*\" { type nutkWallFunction; value uniform 0; }\n}\n";
    }

    made.steps.push_back({"blockMesh", "blockMesh"});
    made.steps.push_back({"snappyHexMesh", "snappyHexMesh -overwrite"});
    // for the volume the cells fill (meshShare)
    made.steps.push_back({"checkMesh", "checkMesh -noTopology"});
    if (sliding) {
        // The zone's cells turn about the region's axis, whole, and the
        // walls' faces on them with them. The region's round face is two
        // patches, one of the turning cells and one of the still, which
        // the fluid passes between wherever they lie on each other.
        std::ostringstream joined;
        std::ostringstream motion;
        for (std::size_t r = 0; r < model.turningRegions.size(); ++r) {
            const TurningRegion& region = model.turningRegions[r];
            const std::string name = "turning" + std::to_string(r);
            const Vec3 along {region.to[0] - region.from[0],
                              region.to[1] - region.from[1],
                              region.to[2] - region.from[2]};
            const double length =
                std::sqrt(along[0] * along[0] + along[1] * along[1] + along[2] * along[2]);
            const auto side = [&](const std::string& one,
                                  const std::string& other,
                                  const std::string& from) {
                joined << "    { name " << one
                       << "; patchInfo { type cyclicAMI; matchTolerance 0.0001; neighbourPatch "
                       << other << "; transform noOrdering; } constructFrom patches; patches ("
                       << from << "); }\n";
            };
            side(name + "In", name + "Out", name);
            side(name + "Out", name + "In", name + "_slave");
            motion << "    " << name
                   << " { solidBodyMotionFunction rotatingMotion; rotatingMotionCoeffs { origin "
                   << vec(region.from) << "; axis "
                   << vec({along[0] / length, along[1] / length, along[2] / length})
                   << "; omega " << num(region.turning) << "; } }\n";
        }
        files["system/createPatchDict"] = dictionary(
            "createPatchDict",
            "pointSync false;\npatches\n(\n" + joined.str() + ");\n");
        files["constant/dynamicMeshDict"] = dictionary(
            "dynamicMeshDict",
            "dynamicFvMesh dynamicMotionSolverFvMesh;\nmotionSolverLibs (fvMotionSolvers);\n"
            "solver multiSolidBodyMotionSolver;\nmultiSolidBodyMotionSolverCoeffs\n{\n"
                + motion.str() + "}\n");
        made.steps.push_back({"createPatch", "createPatch -overwrite"});
        // the turning walls' faces on the turning cells, patches of their own
        std::ostringstream sets;
        std::ostringstream turned;
        for (std::size_t r = 0; r < model.turningRegions.size(); ++r) {
            sets << "    { name turned; type cellSet; action " << (r ? "add" : "new")
                 << "; source zoneToCell; zone turning" << r << "; }\n";
        }
        bool any = false;
        for (std::size_t k = 0; k < model.movingWalls.size(); ++k) {
            if (!split(k)) {
                continue;
            }
            any = true;
            const std::string name = "moving" + std::to_string(k);
            sets << "    { name " << name << "Turned; type faceSet; action new; source "
                 << "patchToFace; patch " << name << "; }\n    { name " << name
                 << "Turned; type faceSet; action subset; source cellToFace; set turned; "
                    "option all; }\n";
            turned << "    { name " << name << "Turned; patchInfo { type wall; } constructFrom "
                   << "set; set " << name << "Turned; }\n";
        }
        if (any) {
            files["system/topoSetDict"] =
                dictionary("topoSetDict", "actions\n(\n" + sets.str() + ");\n");
            files["system/turnedPatchDict"] = dictionary(
                "createPatchDict",
                "pointSync false;\npatches\n(\n" + turned.str() + ");\n");
            made.steps.push_back({"topoSet", "topoSet"});
            made.steps.push_back(
                {"turnedPatch", "createPatch -overwrite -dict system/turnedPatchDict"});
        }
    }
    else if (!model.turningRegions.empty()) {
        // The solver follows the fluid in a region's zone as one turning
        // with it sees it. The walls' faces on the zone's cells turn with
        // it: none is named as standing still.
        std::ostringstream zones;
        for (std::size_t r = 0; r < model.turningRegions.size(); ++r) {
            const TurningRegion& region = model.turningRegions[r];
            const std::string name = "turning" + std::to_string(r);
            const Vec3 along {region.to[0] - region.from[0],
                              region.to[1] - region.from[1],
                              region.to[2] - region.from[2]};
            const double length =
                std::sqrt(along[0] * along[0] + along[1] * along[1] + along[2] * along[2]);
            zones << name << "\n{\n    cellZone " << name
                  << ";\n    active yes;\n    nonRotatingPatches ();\n    origin "
                  << vec(region.from) << ";\n    axis "
                  << vec({along[0] / length, along[1] / length, along[2] / length})
                  << ";\n    omega " << num(region.turning) << ";\n}\n";
        }
        files["constant/MRFProperties"] = dictionary("MRFProperties", zones.str());
    }
    const std::string solver = solverName(model);
    if (conjugate) {
        // Heat through solid parts (sec 14.55). The case as written above
        // is the fluid's; it becomes one region of several. Every cell is
        // in a zone -- the parts' from the mesher, the fluid's the rest --
        // and the mesh is split by them.
        std::string zones = "actions\n(\n    { name fluid; type cellSet; action new; source "
                            "boxToCell; box "
            + vec(around.space.min) + " " + vec(around.space.max) + "; }\n";
        std::string parts;
        for (std::size_t r = 0; r < model.solids.size(); ++r) {
            zones += "    { name fluid; type cellSet; action subtract; source zoneToCell; zone "
                + solidName(r) + "; }\n";
            parts += " " + solidName(r);
        }
        zones += "    { name fluid; type cellZoneSet; action new; source setToCellZone; set "
                 "fluid; }\n);\n";
        files["system/topoSetDict"] = dictionary("topoSetDict", zones);
        made.steps.push_back({"topoSet", "topoSet"});
        made.steps.push_back({"splitMeshRegions", "splitMeshRegions -cellZones -overwrite"});
        files["constant/regionProperties"] = dictionary(
            "regionProperties", "regions\n(\n    fluid (fluid)\n    solid (" + parts + " )\n);\n");
        // the fluid's fields, in its region's folder; its pressures are
        // the other solvers', over the density (below)
        std::map<std::string, std::string> fields;
        for (auto it = files.begin(); it != files.end();) {
            if (it->first.rfind("0/", 0) == 0) {
                fields["0/fluid/" + it->first.substr(2)] = std::move(it->second);
                it = files.erase(it);
            }
            else {
                ++it;
            }
        }
        fields.erase("0/fluid/alphat");
        for (const char* name : {"0/fluid/p", "0/fluid/p_rgh"}) {
            std::string& text = fields[name];
            const std::string over = "dimensions [0 2 -2 0 0 0 0]";
            if (const auto at = text.find(over); at != std::string::npos) {
                text.replace(at, over.size(), "dimensions [1 -1 -2 0 0 0 0]");
            }
        }
        files.merge(fields);
        // The fluid as this solver has one: of a density of 1, its
        // viscosity and its heat a volume then the kinematic ones, so the
        // pressure it solves is the one over the density that every other
        // case has, and the heat that crosses a face is in watts as it
        // stands (the conductivity is the viscosity by the heat over the
        // Prandtl number: the fluid's own). Measured the same to the last
        // figure as with the fluid's density (sec 14.55).
        files.erase("constant/transportProperties");
        files["constant/fluid/thermophysicalProperties"] = dictionary(
            "thermophysicalProperties",
            "thermoType { type heRhoThermo; mixture pureMixture; transport const; thermo hConst; "
            "equationOfState rhoConst; specie specie; energy sensibleEnthalpy; }\n"
            "mixture\n{\n    specie { molWeight 18; }\n    equationOfState { rho 1; }\n"
            "    thermodynamics { Cp "
                + num(liquid.density * liquid.specificHeat) + "; Hf 0; }\n    transport { mu "
                + num(liquid.viscosity / liquid.density) + "; Pr "
                + num(liquid.viscosity / liquid.density / diffusivityOf(liquid)) + "; }\n}\n");
        files["constant/fluid/turbulenceProperties"] =
            std::move(files["constant/turbulenceProperties"]);
        files.erase("constant/turbulenceProperties");
        files["system/fluid/decomposeParDict"] = files["system/decomposeParDict"];
        files["system/fluid/fvSchemes"] = dictionary(
            "fvSchemes",
            "ddtSchemes { default steadyState; }\n"
            "gradSchemes { default Gauss linear; grad(h) cellLimited Gauss linear 1; }\n"
            "divSchemes\n{\n    default none;\n"
            "    div(phi,U) bounded Gauss linearUpwind grad(U);\n"
            "    div(phi,h) bounded Gauss linearUpwind grad(h);\n"
            "    div(phi,K) bounded Gauss linear;\n"
            "    div(((rho*nuEff)*dev2(T(grad(U))))) Gauss linear;\n}\n"
            "laplacianSchemes { default Gauss linear corrected; }\n"
            "interpolationSchemes { default linear; }\nsnGradSchemes { default corrected; }\n");
        files["system/fluid/fvSolution"] = dictionary(
            "fvSolution",
            "solvers\n{\n"
            "    rho { solver PCG; preconditioner DIC; tolerance 1e-9; relTol 0; }\n"
            "    p_rgh { solver GAMG; smoother GaussSeidel; tolerance 1e-9; relTol 0.01; }\n"
            "    \"(U|h)\" { solver PBiCGStab; preconditioner DILU; tolerance 1e-10; relTol 0.1; }\n"
            "}\nSIMPLE\n{\n    momentumPredictor yes;\n    nNonOrthogonalCorrectors 1;\n}\n"
            "relaxationFactors { fields { rho 1; p_rgh 0.7; } equations { U 0.5; h 0.9; } }\n");
        // the case's own two are read and hold nothing
        files["system/fvSchemes"] = dictionary(
            "fvSchemes",
            "ddtSchemes {}\ngradSchemes {}\ndivSchemes {}\nlaplacianSchemes {}\n"
            "interpolationSchemes {}\nsnGradSchemes {}\n");
        files["system/fvSolution"] = dictionary("fvSolution", "PIMPLE { nOuterCorrectors 1; }\n");
        // every function object above is of the fluid's region
        std::string& control = files["system/controlDict"];
        control = std::regex_replace(control,
                                     std::regex("libs \\(([A-Za-z]+)\\);"),
                                     "libs ($1); region fluid;");
        std::string own;  // the parts' own
        for (std::size_t r = 0; r < model.solids.size(); ++r) {
            const Solid& solid = model.solids[r];
            const std::string name = solidName(r);
            // (a steady flow: how much heat the part holds does not count)
            files["constant/" + name + "/thermophysicalProperties"] = dictionary(
                "thermophysicalProperties",
                "thermoType { type heSolidThermo; mixture pureMixture; transport constIso; "
                "thermo hConst; equationOfState rhoConst; specie specie; energy "
                "sensibleEnthalpy; }\nmixture\n{\n    specie { molWeight 12; }\n"
                "    transport { kappa "
                    + num(solid.conductivity)
                    + "; }\n    thermodynamics { Hf 0; Cp 1000; }\n"
                      "    equationOfState { rho 1000; }\n}\n");
            files["system/" + name + "/decomposeParDict"] = files["system/decomposeParDict"];
            files["system/" + name + "/fvSchemes"] = dictionary(
                "fvSchemes",
                "ddtSchemes { default steadyState; }\ngradSchemes { default Gauss linear; }\n"
                "divSchemes { default none; }\n"
                "laplacianSchemes { default Gauss linear corrected; }\n"
                "interpolationSchemes { default linear; }\nsnGradSchemes { default corrected; }\n");
            files["system/" + name + "/fvSolution"] = dictionary(
                "fvSolution",
                "solvers\n{\n    h { solver PCG; preconditioner DIC; tolerance 1e-10; relTol "
                "0.01; }\n}\nSIMPLE\n{\n    nNonOrthogonalCorrectors 1;\n}\n"
                "relaxationFactors { equations { h 1; } }\n");
            // Its temperature: found with the fluid's where the fluid
            // touches it; a heated face held, or given its heat (into the
            // part: the temperature rises towards the face by the flux
            // over the part's conductivity); the rest lets none through
            std::string heat = header("volScalarField", "T")
                + "dimensions [0 0 0 1 0 0 0];\ninternalField uniform " + num(model.temperature)
                + ";\nboundaryField\n{\n    " + name + "_to_fluid"
                + coupledHeat("solidThermo", model.temperature);
            bool sloped = false;
            for (const auto& outside : outsides) {
                if (outside.solid != r || !outside.heated) {
                    continue;
                }
                heat += "    " + outside.name
                    + (outside.heated->by == HeatBy::Temperature
                           ? " { type fixedValue; value uniform "
                                 + num(outside.heated->temperature) + "; }\n"
                           : " { type fixedGradient; gradient uniform "
                                 + num(outside.heated->flux / solid.conductivity) + "; }\n");
                // what the face gives the part, as a heated wall's gives
                // the fluid: the temperature's slope summed over it
                if (!sloped) {
                    own += "    " + name + "Slope { type grad; libs (fieldFunctionObjects); "
                           "region " + name + "; field T; result " + slopeName
                        + "; writeControl none; }\n";
                    sloped = true;
                }
                own += "    " + outside.name
                    + "H\n    {\n        type surfaceFieldValue;\n"
                      "        libs (fieldFunctionObjects);\n        region " + name + ";\n" + each
                    + "        fields (" + slopeName
                    + ");\n        operation areaNormalIntegrate;\n"
                      "        regionType patch;\n        name " + outside.name
                    + ";\n        writeFields no;\n    }\n";
            }
            files["0/" + name + "/T"] = heat + "    \".*\" { type zeroGradient; }\n}\n";
            // (this version's solver reads a pressure of a solid, and does
            // nothing with it)
            files["0/" + name + "/p"] = header("volScalarField", "p")
                + "dimensions [1 -1 -2 0 0 0 0];\ninternalField uniform 0;\nboundaryField\n{\n"
                  "    \".*\" { type calculated; value uniform 0; }\n}\n";
        }
        control.insert(control.rfind('}'), own);
    }
    if (options.processes > 1) {
        made.steps.push_back(
            {"decomposePar", conjugate ? "decomposePar -allRegions" : "decomposePar"});
        made.steps.push_back({solver,
                              options.launcher + " " + std::to_string(options.processes) + " " + solver
                                  + " -parallel",
                              true});
    }
    else {
        made.steps.push_back({solver, solver, true});
    }
    return true;
}
}  // namespace

// The first layer at a third of a wall unit: measured on a pipe meshed
// perfectly, k-omega SST came within 3% of Haaland's from Reynolds 10000 to
// 100000 with its first cell there, and 3% to 5% under with it at one wall
// unit; between 1 and 30 is the worst of all (docs/FluidSimulation.md sec
// 14.15). Growth 1.3 and the stack's depth moved it under a point.
Fluid::Solver::OpenFoam::WallLayers Fluid::Solver::OpenFoam::wallLayers(const Model& model,
                                                                        double cell)
{
    WallLayers layers;
    if (!model.wallLayers || model.turbulence == Turbulence::Laminar || !(cell > 0.0)) {
        return layers;
    }
    double most = 0.0;
    std::size_t which = model.inlets.size();
    for (std::size_t i = 0; i < model.inlets.size(); ++i) {
        const double number = reynolds(model, i);
        if (number > most) {
            most = number;
            which = i;
        }
    }
    // Haaland's needs a turbulent pipe's number to mean anything
    if (which == model.inlets.size() || most < 100.0) {
        return layers;
    }
    const Inlet& inlet = model.inlets[which];
    const double factor = std::pow(-1.8 * std::log10(6.9 / most), -2.0);
    const double friction = inlet.speed * std::sqrt(factor / 8.0);
    const double kinematic = inlet.material.viscosity / inlet.material.density;
    layers.first = 0.3 * kinematic / friction;
    double reach = 0.0;
    double thickness = layers.first;
    while (reach < 0.5 * cell && layers.count < 30) {
        reach += thickness;
        thickness *= 1.3;
        ++layers.count;
    }
    return layers;
}

std::string Fluid::Solver::OpenFoam::solidName(std::size_t which)
{
    return "solid" + std::to_string(which);
}

std::string Fluid::Solver::OpenFoam::solverName(const Model& model)
{
    const bool unsteady = model.analysis == Analysis::Unsteady;
    if (!model.solids.empty()) {
        return "chtMultiRegionSimpleFoam";
    }
    if (solvesHeat(model)) {
        return unsteady ? "buoyantBoussinesqPimpleFoam" : "buoyantBoussinesqSimpleFoam";
    }
    return unsteady ? "pimpleFoam" : "simpleFoam";
}

bool Fluid::Solver::OpenFoam::solvesHeat(const Model& model)
{
    // (and with solid parts: the solver of the fluid and the parts together)
    return model.buoyancy || (model.heat && model.turbulence != Turbulence::Laminar)
        || !model.solids.empty();
}

const char* Fluid::Solver::OpenFoam::pressureName(const Model& model)
{
    return solvesHeat(model) ? "p_rgh" : "p";
}

const char* Fluid::Solver::OpenFoam::shownPressureName(const Model& model)
{
    return model.buoyancy ? "pOver" : pressureName(model);
}

std::string Fluid::Solver::OpenFoam::openingName(const Model& model, std::size_t opening)
{
    return opening < model.inlets.size()
        ? "inlet" + std::to_string(opening)
        : "outlet" + std::to_string(opening - model.inlets.size());
}

bool Fluid::Solver::OpenFoam::goesOn(const Model& model)
{
    return model.analysis == Analysis::Unsteady && fillsItsSpace(model)
        && !model.monitors.empty() && model.timeMost > model.timeEnd;
}

std::vector<std::string> Fluid::Solver::OpenFoam::skinPatches(const Model& model)
{
    std::vector<std::string> names;
    if (!patchOf(model.domain, 0).triangles.empty()) {
        names.emplace_back("wall");
    }
    for (std::size_t k = 0; k < model.inlets.size() + model.outlets.size(); ++k) {
        names.push_back(openingName(model, k));
    }
    if (anySlide(model)) {
        names.emplace_back(slideName);
    }
    // (a wall the fluid touches by its moving faces alone has no patch of
    // its own)
    for (std::size_t j = 0; j < forcedWalls(model).size(); ++j) {
        if (!patchOf(model.domain, forcedPatch(model, j)).triangles.empty()) {
            names.push_back("forced" + std::to_string(j));
        }
    }
    for (std::size_t k = 0; k < model.movingWalls.size(); ++k) {
        names.push_back("moving" + std::to_string(k));
    }
    // (nor has a heated wall the fluid touches by moving faces alone)
    for (std::size_t k = 0; k < model.heatedWalls.size(); ++k) {
        if (model.heatedWalls[k].solid >= 0) {
            continue;
        }
        if (!patchOf(model.domain, heatedPatch(model, k)).triangles.empty()
            || std::ranges::none_of(model.movingWalls, [k](const MovingWall& wall) {
                   return wall.heated == static_cast<int>(k);
               })) {
            names.push_back("heated" + std::to_string(k));
        }
    }
    for (std::size_t r = 0; r < model.solids.size(); ++r) {
        names.push_back("fluid_to_" + solidName(r));
    }
    return names;
}

Case Fluid::Solver::OpenFoam::ductCase(int axis)
{
    // a point of the duct along x, turned to lie along the axis
    const auto turned = [axis](const Vec3& p) -> Vec3 {
        switch (axis) {
            case 1:
                return {p[2], p[0], p[1]};
            case 2:
                return {p[1], p[2], p[0]};
            default:
                return p;
        }
    };
    Case made;
    made.cells = {50, 10, 10};
    std::ostringstream mesh;
    mesh << "scale 1;\nvertices\n(\n";
    for (int i = 0; i < 8; ++i) {
        const bool x = i == 1 || i == 2 || i == 5 || i == 6;
        const bool y = i == 2 || i == 3 || i == 6 || i == 7;
        const bool z = i >= 4;
        mesh << "    " << vec(turned({x ? 0.1 : 0.0, y ? 0.005 : -0.005, z ? 0.005 : -0.005}))
             << "\n";
    }
    mesh << ");\nblocks\n(\n    hex (0 1 2 3 4 5 6 7) (50 10 10) simpleGrading (1 1 1)\n);\n"
            "edges ();\nboundary\n(\n"
            "    inlet { type patch; faces ((0 4 7 3)); }\n"
            "    outlet { type patch; faces ((1 2 6 5)); }\n"
            "    wall { type wall; faces ((0 1 5 4) (3 7 6 2) (0 3 2 1) (4 5 6 7)); }\n);\n";
    auto& files = made.files;
    files["system/blockMeshDict"] = dictionary("blockMeshDict", mesh.str());
    files["system/controlDict"] = dictionary(
        "controlDict",
        "application simpleFoam;\nstartFrom startTime;\nstartTime 0;\nstopAt endTime;\n"
        "endTime 500;\ndeltaT 1;\nwriteControl timeStep;\nwriteInterval 500;\npurgeWrite 1;\n"
        "writeFormat ascii;\nwritePrecision 8;\ntimeFormat general;\nrunTimeModifiable no;\n"
        "functions\n{\n    pressure\n    {\n        type probes;\n        libs (sampling);\n"
        "        writeControl timeStep;\n        writeInterval 1;\n        fields (p);\n"
        "        probeLocations ("
            + vec(turned({0.04, 0.0, 0.0})) + " " + vec(turned({0.09, 0.0, 0.0}))
            + ");\n    }\n}\n");
    files["system/fvSchemes"] = dictionary(
        "fvSchemes",
        "ddtSchemes { default steadyState; }\ngradSchemes { default Gauss linear; }\n"
        "divSchemes\n{\n    default none;\n"
        "    div(phi,U) bounded Gauss linearUpwind grad(U);\n"
        "    div((nuEff*dev2(T(grad(U))))) Gauss linear;\n}\n"
        "laplacianSchemes { default Gauss linear corrected; }\n"
        "interpolationSchemes { default linear; }\nsnGradSchemes { default corrected; }\n");
    files["system/fvSolution"] = dictionary(
        "fvSolution",
        "solvers\n{\n"
        "    p { solver PCG; preconditioner DIC; tolerance 1e-9; relTol 0.05; }\n"
        "    U { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-10; relTol 0.1; }\n"
        "}\nSIMPLE\n{\n    nNonOrthogonalCorrectors 0;\n    consistent yes;\n"
        "    residualControl { p 1e-7; U 1e-8; }\n}\n"
        "relaxationFactors { equations { U 0.9; } }\n");
    files["constant/transportProperties"] =
        dictionary("transportProperties", "transportModel Newtonian;\nnu 0.0001;\n");
    files["constant/turbulenceProperties"] =
        dictionary("turbulenceProperties", "simulationType laminar;\n");
    files["0/U"] = header("volVectorField", "U")
        + "dimensions [0 1 -1 0 0 0 0];\ninternalField uniform (0 0 0);\nboundaryField\n{\n"
          "    inlet { type fixedValue; value uniform "
        + vec(turned({0.1, 0.0, 0.0}))
        + "; }\n    outlet { type zeroGradient; }\n    wall { type noSlip; }\n}\n";
    files["0/p"] = header("volScalarField", "p")
        + "dimensions [0 2 -2 0 0 0 0];\ninternalField uniform 0;\nboundaryField\n{\n"
          "    inlet { type zeroGradient; }\n"
          "    outlet { type fixedValue; value uniform 0; }\n"
          "    wall { type zeroGradient; }\n}\n";
    made.steps.push_back({"blockMesh", "blockMesh"});
    made.steps.push_back({"simpleFoam", "simpleFoam", true});
    return made;
}

double Fluid::Solver::OpenFoam::ductLoss(const std::string& table)
{
    const auto rows = readTable(table);
    if (rows.empty() || rows.back().size() < 3) {
        return std::numeric_limits<double>::quiet_NaN();
    }
    return rows.back()[1] - rows.back()[2];
}

bool Fluid::Solver::OpenFoam::sameLoss(double first, double second)
{
    if (!(first > 0.0) || !(second > 0.0) || !std::isfinite(first) || !std::isfinite(second)) {
        return false;
    }
    return std::abs(first / second - 1.0) <= 0.01;
}

std::string Fluid::Solver::OpenFoam::stlOf(const Surface& surface, const std::string& name)
{
    std::ostringstream out;
    out << "solid " << name << "\n";
    for (const auto& t : surface.triangles) {
        const Vec3& a = surface.points[static_cast<std::size_t>(t[0])];
        const Vec3& b = surface.points[static_cast<std::size_t>(t[1])];
        const Vec3& c = surface.points[static_cast<std::size_t>(t[2])];
        const Vec3 u {b[0] - a[0], b[1] - a[1], b[2] - a[2]};
        const Vec3 v {c[0] - a[0], c[1] - a[1], c[2] - a[2]};
        Vec3 n {u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]};
        const double length = std::sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2]);
        if (length > 0.0) {
            n = {n[0] / length, n[1] / length, n[2] / length};
        }
        out << " facet normal " << num(n[0]) << " " << num(n[1]) << " " << num(n[2])
            << "\n  outer loop\n";
        for (const Vec3* p : {&a, &b, &c}) {
            out << "   vertex " << num((*p)[0]) << " " << num((*p)[1]) << " " << num((*p)[2])
                << "\n";
        }
        out << "  endloop\n endfacet\n";
    }
    out << "endsolid " << name << "\n";
    return out.str();
}

bool Fluid::Solver::OpenFoam::makeCase(const Model& model,
                                       const CaseOptions& options,
                                       Case& made,
                                       std::string& why)
{
    made = Case {};
    if (fillsItsSpace(model)) {
        return steadyCase(model, options, made, why);
    }
    for (const auto& monitor : model.monitors) {
        if (monitor.kind == MonitorKind::Force) {
            why = "the force on a part is not reported of a fluid under a free surface: "
                + monitor.source;
            return false;
        }
    }
    if (model.resolution <= 0.0 || model.outputInterval <= 0.0 || model.timeEnd <= 0.0) {
        why = "the resolution, the output interval and the end time must be positive";
        return false;
    }
    if (model.fluids.empty()) {
        why = "the study has no fluid";
        return false;
    }
    for (std::size_t i = 0; i < 3; ++i) {
        const double side = model.space.max[i] - model.space.min[i];
        if (!(side > 0.0)) {
            why = "the study has no space: its walls and fluid have no size";
            return false;
        }
        made.cells[i] = std::max(std::lround(side / model.resolution), 1L);
    }
    // Where the mesh is: a point of the fluid, off every cell's face and
    // centre by odd fractions of a cell
    bool found = false;
    for (const auto& fluid : model.fluids) {
        const auto points = sampled(fluid.surface, model.resolution);
        if (!points.empty()) {
            const Vec3& p = points[points.size() / 2];
            made.inside = {p[0] + 0.137 * model.resolution,
                           p[1] + 0.151 * model.resolution,
                           p[2] + 0.173 * model.resolution};
            found = true;
            break;
        }
    }
    if (!found) {
        why = "there is no fluid: no volume holds a point at this resolution";
        return false;
    }
    const bool hasOpen = anyOpen(model.space);
    auto& files = made.files;
    files["system/blockMeshDict"] = blockMeshDict(model, made.cells);
    files["system/controlDict"] = controlDict(model);
    files["system/fvSchemes"] = dictionary("fvSchemes", fvSchemes);
    files["system/fvSolution"] = dictionary("fvSolution", fvSolution);
    files["system/decomposeParDict"] = dictionary(
        "decomposeParDict",
        "numberOfSubdomains " + std::to_string(std::max(options.processes, 1))
            + ";\nmethod scotch;\n");

    for (std::size_t i = 0; i < model.walls.size(); ++i) {
        const std::string name = "wall" + std::to_string(i);
        files["constant/triSurface/" + name + ".stl"] = stlOf(model.walls[i].surface, name);
    }
    if (!model.walls.empty()) {
        files["system/snappyHexMeshDict"] = snappyHexMeshDict(model, made.inside);
    }
    // The fluid at the start: the cells whose centres are inside a volume
    std::string regions;
    for (std::size_t i = 0; i < model.fluids.size(); ++i) {
        const std::string name = "fluid" + std::to_string(i);
        files["constant/triSurface/" + name + ".stl"] = stlOf(model.fluids[i].surface, name);
        regions += "    searchableSurfaceToCell\n    {\n        surfaceType triSurfaceMesh;\n"
                   "        surfaceName "
            + name + ".stl;\n        fieldValues ( volScalarFieldValue alpha.water 1 );\n    }\n";
    }
    files["system/setFieldsDict"] = dictionary(
        "setFieldsDict",
        "defaultFieldValues ( volScalarFieldValue alpha.water 0 );\nregions\n(\n" + regions
            + ");\n");

    // The first volume's material is the liquid's; the gas is air at 20
    // degrees
    const Material& liquid = model.fluids.front().material;
    files["constant/transportProperties"] = dictionary(
        "transportProperties",
        "phases (water air);\nwater { transportModel Newtonian; nu "
            + num(liquid.viscosity / liquid.density) + "; rho " + num(liquid.density)
            + "; }\nair { transportModel Newtonian; nu 1.516e-05; rho 1.204; }\nsigma 0.0728;\n");
    files["constant/turbulenceProperties"] =
        dictionary("turbulenceProperties", "simulationType laminar;\n");
    files["constant/g"] = header("uniformDimensionedVectorField", "g")
        + "dimensions [0 1 -2 0 0 0 0];\nvalue " + vec(model.gravity) + ";\n";

    files["0/alpha.water"] = field("alpha.water",
                                   "volScalarField",
                                   "[0 0 0 0 0 0 0]",
                                   "0",
                                   "type inletOutlet; inletValue uniform 0; value uniform 0;",
                                   "type zeroGradient;",
                                   hasOpen);
    files["0/U"] = field("U",
                         "volVectorField",
                         "[0 1 -1 0 0 0 0]",
                         "(0 0 0)",
                         "type pressureInletOutletVelocity; value uniform (0 0 0);",
                         "type noSlip;",
                         hasOpen);
    files["0/p_rgh"] = field("p_rgh",
                             "volScalarField",
                             "[1 -1 -2 0 0 0 0]",
                             "0",
                             "type totalPressure; p0 uniform 0;",
                             "type fixedFluxPressure; value uniform 0;",
                             hasOpen);

    made.steps.push_back({"blockMesh", "blockMesh"});
    if (!model.walls.empty()) {
        made.steps.push_back({"snappyHexMesh", "snappyHexMesh -overwrite"});
    }
    made.steps.push_back({"setFields", "setFields"});
    if (options.processes > 1) {
        made.steps.push_back({"decomposePar", "decomposePar"});
        made.steps.push_back({"interFoam",
                              options.launcher + " " + std::to_string(options.processes)
                                  + " interFoam -parallel",
                              true});
    }
    else {
        made.steps.push_back({"interFoam", "interFoam", true});
    }
    return true;
}

bool Fluid::Solver::OpenFoam::readSurfaceVtk(const std::string& text, Frame& frame)
{
    frame.points.clear();
    frame.triangles.clear();
    std::istringstream in(text);
    std::string word;
    while (in >> word) {
        if (word == "POINTS") {
            std::size_t count = 0;
            std::string type;
            if (!(in >> count >> type)) {
                return false;
            }
            frame.points.resize(count);
            for (auto& p : frame.points) {
                if (!(in >> p[0] >> p[1] >> p[2])) {
                    return false;
                }
            }
        }
        else if (word == "POLYGONS") {
            std::size_t count = 0;
            std::size_t size = 0;
            if (!(in >> count >> size)) {
                return false;
            }
            for (std::size_t i = 0; i < count; ++i) {
                int corners = 0;
                if (!(in >> corners) || corners < 3) {
                    return false;
                }
                std::vector<int> at(static_cast<std::size_t>(corners));
                for (int& corner : at) {
                    if (!(in >> corner) || corner < 0
                        || static_cast<std::size_t>(corner) >= frame.points.size()) {
                        return false;
                    }
                }
                for (std::size_t k = 1; k + 1 < at.size(); ++k) {
                    frame.triangles.push_back({at[0], at[k], at[k + 1]});
                }
            }
            return true;
        }
    }
    // A surface with no polygons is a frame with no fluid's surface in it,
    // when the file says so itself
    return text.find("POLYDATA") != std::string::npos
        && text.find("POINTS 0 ") != std::string::npos;
}

bool Fluid::Solver::OpenFoam::readFieldVtk(const std::string& text,
                                           const std::string& field,
                                           Frame& frame)
{
    frame.values.clear();
    if (!readSurfaceVtk(text, frame)) {
        return false;
    }
    const auto data = text.find("POINT_DATA");
    if (data == std::string::npos) {
        return false;
    }
    const auto at = text.find("\n" + field + " 1 ", data);
    if (at == std::string::npos) {
        return false;
    }
    std::istringstream in(text.substr(at + 1));
    std::string name;
    std::string type;
    int width = 0;
    std::size_t count = 0;
    if (!(in >> name >> width >> count >> type) || count != frame.points.size()) {
        return false;
    }
    frame.values.resize(count);
    for (double& value : frame.values) {
        if (!(in >> value)) {
            frame.values.clear();
            return false;
        }
    }
    // a number cut short reads as a shorter number: the file is whole only
    // when its last line is
    return !text.empty() && text.back() == '\n';
}

double Fluid::Solver::OpenFoam::forceAlong(const std::vector<double>& row, const Vec3& direction)
{
    if (row.size() < 4) {
        return std::numeric_limits<double>::quiet_NaN();
    }
    return row[1] * direction[0] + row[2] * direction[1] + row[3] * direction[2];
}

double Fluid::Solver::OpenFoam::torqueAbout(const std::vector<double>& force,
                                            const std::vector<double>& moment,
                                            const Vec3& point,
                                            const Vec3& direction)
{
    if (force.size() < 4 || moment.size() < 4) {
        return std::numeric_limits<double>::quiet_NaN();
    }
    // about the point: the moment about the origin less point x force
    const Vec3 arm {point[1] * force[3] - point[2] * force[2],
                    point[2] * force[1] - point[0] * force[3],
                    point[0] * force[2] - point[1] * force[1]};
    return (moment[1] - arm[0]) * direction[0] + (moment[2] - arm[1]) * direction[1]
        + (moment[3] - arm[2]) * direction[2];
}

bool Fluid::Solver::OpenFoam::readWallUnits(const std::string& text,
                                            const std::map<std::string, double>& areas,
                                            std::array<double, 3>& units)
{
    // each piece's last row
    std::map<std::string, std::array<double, 3>> last;
    std::istringstream in(text);
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream row(line);
        double step = 0.0;
        std::string patch;
        std::array<double, 3> read {};
        if ((row >> step >> patch >> read[0] >> read[1] >> read[2]) && areas.contains(patch)
            && std::isfinite(read[0]) && std::isfinite(read[1]) && std::isfinite(read[2])) {
            last[patch] = read;
        }
    }
    double area = 0.0;
    std::array<double, 3> all {std::numeric_limits<double>::infinity(), 0.0, 0.0};
    for (const auto& [patch, read] : last) {
        const double share = areas.at(patch);
        if (!(share > 0.0)) {
            continue;
        }
        all[0] = std::min(all[0], read[0]);
        all[1] = std::max(all[1], read[1]);
        all[2] += share * read[2];
        area += share;
    }
    if (!(area > 0.0)) {
        return false;
    }
    all[2] /= area;
    units = all;
    return true;
}

bool Fluid::Solver::OpenFoam::readWallUnits(const std::string& text, std::array<double, 3>& units)
{
    bool found = false;
    std::istringstream in(text);
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream row(line);
        double step = 0.0;
        std::string patch;
        std::array<double, 3> read {};
        if ((row >> step >> patch >> read[0] >> read[1] >> read[2]) && patch == "wall"
            && std::isfinite(read[0]) && std::isfinite(read[1]) && std::isfinite(read[2])) {
            units = read;
            found = true;
        }
    }
    return found;
}

bool Fluid::Solver::OpenFoam::readInside(const std::string& text, Frame& frame, bool heat)
{
    const auto none = [&frame] {
        frame.centres.clear();
        frame.velocities.clear();
        frame.pressures.clear();
        frame.heats.clear();
        return false;
    };
    none();
    if (text.empty() || text.back() != '\n') {
        return false;
    }
    // the fields in the solver's order, the names' own: T, p, U
    const std::size_t first = heat ? 4 : 3;
    for (const auto& row : readTable(text)) {
        if (row.size() != first + 4) {
            return none();
        }
        frame.centres.push_back({row[0], row[1], row[2]});
        if (heat) {
            frame.heats.push_back(row[3]);
        }
        frame.pressures.push_back(row[first]);
        frame.velocities.push_back({row[first + 1], row[first + 2], row[first + 3]});
    }
    return !frame.centres.empty();
}

std::vector<std::vector<double>> Fluid::Solver::OpenFoam::readTable(const std::string& text)
{
    std::vector<std::vector<double>> rows;
    std::istringstream in(text);
    for (std::string line; std::getline(in, line);) {
        const auto first = line.find_first_not_of(" \t");
        if (first == std::string::npos || line[first] == '#') {
            continue;
        }
        // a probe of a vector writes (x y z): the brackets are not numbers
        std::ranges::replace(line, '(', ' ');
        std::ranges::replace(line, ')', ' ');
        std::istringstream cells(line);
        std::vector<double> row;
        for (double v = 0.0; cells >> v;) {
            row.push_back(v);
        }
        if (!row.empty()) {
            rows.push_back(std::move(row));
        }
    }
    return rows;
}

const std::vector<double>*
Fluid::Solver::OpenFoam::rowAt(const std::vector<std::vector<double>>& table,
                               double time,
                               double tolerance)
{
    const std::vector<double>* best = nullptr;
    double gap = tolerance;
    for (const auto& row : table) {
        const double d = std::abs(row.front() - time);
        if (d <= gap) {
            gap = d;
            best = &row;
        }
    }
    return best;
}

bool Fluid::Solver::OpenFoam::meshLost(const std::string& log, long& kept, long& left)
{
    kept = 0;
    left = 0;
    const std::string keeping = "Selected for keeping : ";
    const auto first = log.find(keeping);
    const std::string cells = "cells:";
    const auto last = log.rfind(cells);
    if (first == std::string::npos || last == std::string::npos) {
        return false;
    }
    kept = std::strtol(log.c_str() + first + keeping.size(), nullptr, 10);
    left = std::strtol(log.c_str() + last + cells.size(), nullptr, 10);
    return kept > 0 && left * 10 < kept;
}

double Fluid::Solver::OpenFoam::meshVolume(const std::string& log)
{
    const std::string key = "Total volume = ";
    const auto at = log.find(key);
    if (at == std::string::npos) {
        return 0.0;
    }
    return std::strtod(log.c_str() + at + key.size(), nullptr);
}

std::vector<std::string> Fluid::Solver::OpenFoam::openingsLost(const Model& model,
                                                              const std::string& boundary)
{
    std::vector<std::string> lost;
    if (boundary.empty()) {
        return lost;
    }
    const auto facesOf = [&](const std::string& name) {
        // the patch's name alone on its line, its block after it
        for (auto at = boundary.find(name); at != std::string::npos;
             at = boundary.find(name, at + 1)) {
            const bool starts = at == 0 || std::isspace(static_cast<unsigned char>(boundary[at - 1]));
            auto after = at + name.size();
            while (after < boundary.size()
                   && std::isspace(static_cast<unsigned char>(boundary[after]))) {
                ++after;
            }
            if (!starts || after == at + name.size() || after >= boundary.size()
                || boundary[after] != '{') {
                continue;
            }
            const auto end = boundary.find('}', after);
            const std::string key = "nFaces";
            const auto faces = boundary.find(key, after);
            if (faces == std::string::npos || faces > end) {
                return 0L;
            }
            return std::strtol(boundary.c_str() + faces + key.size(), nullptr, 10);
        }
        return 0L;
    };
    for (std::size_t i = 0; i < model.inlets.size() + model.outlets.size(); ++i) {
        if (facesOf(openingName(model, i)) <= 0) {
            lost.push_back(i < model.inlets.size() ? model.inlets[i].source
                                                   : model.outlets[i - model.inlets.size()].source);
        }
    }
    return lost;
}

double Fluid::Solver::OpenFoam::lastTimeOf(const std::string& log)
{
    const auto at = log.rfind("\nTime = ");
    if (at == std::string::npos) {
        return -1.0;
    }
    try {
        return std::stod(log.substr(at + 8, 40));
    }
    catch (const std::exception&) {
        return -1.0;
    }
}

Fluid::Solver::OpenFoam::Residuals Fluid::Solver::OpenFoam::residualMarks(const Model& model)
{
    if (model.analysis == Analysis::Unsteady) {
        return {};
    }
    if (model.buoyancy) {
        // Where every wall and inlet that has a temperature has the same
        // one, the fluid ends all at it, and the temperature's residual --
        // which is over how far the field is from even -- is then of
        // nothing: it stood at 0.18 on the warm pipe (sec 14.33). The flow
        // there waits on the temperature through its weight, so its own
        // marks hold the run
        bool even = true;
        const double* first = nullptr;
        const auto same = [&](const double& warmth) {
            first = first ? first : &warmth;
            even = even && warmth == *first;
        };
        for (const auto& inlet : model.inlets) {
            same(inlet.temperature);
        }
        for (const auto& wall : model.heatedWalls) {
            even = even && wall.by == HeatBy::Temperature;
            same(wall.temperature);
        }
        if (even) {
            return {{"U", "p_rgh"}, {1.0e-7, 1.0e-6}};
        }
        // the heated square's: the heat its walls gave stood still to five
        // figures there (sec 14.30)
        return {{"U", "p_rgh", "T"}, {1.0e-7, 1.0e-6, 1.0e-7}};
    }
    if (!model.solids.empty()) {
        // the solver names the heat it solves h; the fluid's is the first
        // of a step's (sec 14.55)
        return {{"U", "p_rgh", "h"}, {1.0e-7, 1.0e-6, 1.0e-7}};
    }
    if (solvesHeat(model)) {
        // the turbulent flows' own, and the temperature's: the heated
        // pipe's met it some 90 steps before the flow met its own, the
        // heat its wall gave within 0.03% of where it stood (sec 14.32)
        return {{"U", "p_rgh", "k", "omega", "T"}, {1.0e-6, 1.0e-5, 1.0e-6, 1.0e-6, 1.0e-7}};
    }
    if (model.turbulence == Turbulence::KOmegaSST) {
        return {{"U", "p", "k", "omega"}, {1.0e-6, 1.0e-5, 1.0e-6, 1.0e-6}};
    }
    // An inlet held at a pressure keeps its U residual swinging, 3e-7 to
    // 3e-6 on the laminar pipe, while what comes in stood still to 1e-8 of
    // itself from step 200 (docs/FluidSimulation.md sec 14.18): its U is
    // held to the turbulent flows' mark, which the pipe met at step 153
    for (const auto& inlet : model.inlets) {
        if (inlet.by == InletBy::Pressure) {
            return {{"U", "p"}, {1.0e-6, 1.0e-7}};
        }
    }
    // the laminar pipe's: far past where its pressure stopped moving
    return {{"U", "p"}, {1.0e-8, 1.0e-7}};
}

std::size_t Fluid::Solver::OpenFoam::readResiduals(const std::string& text,
                                                  const std::vector<std::string>& fields,
                                                  std::vector<std::vector<double>>& rows)
{
    const double nan = std::numeric_limits<double>::quiet_NaN();
    std::vector<double> row;
    std::vector<std::string> seen;  // what the step has solved, by the log's name
    std::size_t used = 0;
    std::size_t at = 0;
    const auto field = [&](const std::string& name) -> std::size_t {
        for (std::size_t k = 0; k < fields.size(); ++k) {
            if (fields[k] == name) {
                return k;
            }
        }
        // a vector's part: Ux of U
        if (name.size() > 1 && std::string("xyz").find(name.back()) != std::string::npos) {
            const std::string whole = name.substr(0, name.size() - 1);
            for (std::size_t k = 0; k < fields.size(); ++k) {
                if (fields[k] == whole) {
                    return k;
                }
            }
        }
        return fields.size();
    };
    while (true) {
        const std::size_t end = text.find('\n', at);
        if (end == std::string::npos) {
            break;  // a line not written whole yet
        }
        std::string line = text.substr(at, end - at);
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }
        const std::size_t start = at;
        at = end + 1;
        if (line.starts_with("Time = ")) {
            if (!row.empty()) {
                rows.push_back(row);
            }
            row.assign(fields.size() + 1, nan);
            seen.clear();
            try {
                row[0] = std::stod(line.substr(7));
            }
            catch (const std::exception&) {
                row.clear();
            }
            used = start;
            continue;
        }
        if (line == "End") {
            if (!row.empty()) {
                rows.push_back(row);
                row.clear();
            }
            used = at;
            continue;
        }
        if (row.empty()) {
            used = at;
            continue;
        }
        const std::size_t solving = line.find("Solving for ");
        const std::size_t initial = line.find("Initial residual = ");
        if (solving == std::string::npos || initial == std::string::npos) {
            continue;
        }
        const std::size_t from = solving + 12;
        const std::string name = line.substr(from, line.find(',', from) - from);
        const std::size_t k = field(name);
        if (k == fields.size() || std::ranges::find(seen, name) != seen.end()) {
            continue;  // not asked for, or solved again within the step
        }
        seen.push_back(name);
        double value = nan;
        try {
            value = std::stod(line.substr(initial + 19));
        }
        catch (const std::exception&) {
            continue;
        }
        row[k + 1] = std::isnan(row[k + 1]) ? value : std::max(row[k + 1], value);
    }
    return used;
}

std::size_t Fluid::Solver::OpenFoam::readSteps(const std::string& text,
                                               double& step,
                                               std::vector<std::pair<double, double>>& steps)
{
    std::size_t from = 0;
    while (true) {
        const std::size_t end = text.find('\n', from);
        if (end == std::string::npos) {
            return from;
        }
        const std::string line = text.substr(from, end - from);
        from = end + 1;
        try {
            if (line.starts_with("deltaT = ")) {
                step = std::stod(line.substr(9));
            }
            else if (line.starts_with("Time = ") && step > 0.0) {
                steps.emplace_back(std::stod(line.substr(7)), step);
            }
        }
        catch (const std::exception&) {
        }
    }
}

double Fluid::Solver::OpenFoam::stepAt(const std::vector<std::pair<double, double>>& steps,
                                       double time)
{
    // in the order they were taken
    const auto after = std::ranges::lower_bound(steps, time, {}, [](const auto& taken) {
        return taken.first;
    });
    if (after == steps.end()) {
        return steps.empty() ? 0.0 : steps.back().second;
    }
    if (after != steps.begin() && time - (after - 1)->first < after->first - time) {
        return (after - 1)->second;
    }
    return after->second;
}
