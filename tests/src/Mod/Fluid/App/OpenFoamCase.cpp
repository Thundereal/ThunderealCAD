// SPDX-License-Identifier: LGPL-2.1-or-later

// A fluid model written as an OpenFOAM case, and what OpenFOAM writes read
// back (docs/FluidSimulation.md sec 12, S2). Text only: no OpenFOAM is run.

#include <algorithm>
#include <array>
#include <cstdio>
#include <numbers>
#include <gtest/gtest.h>

#include <cmath>

#include <Mod/Fluid/App/Solver/OpenFoamCase.h>

using namespace Fluid::Solver;
using namespace Fluid::Solver::OpenFoam;

namespace
{

Surface boxSurface(const Vec3& min, const Vec3& max)
{
    Surface s;
    for (int i = 0; i < 8; ++i) {
        s.points.push_back({(i & 1) ? max[0] : min[0],
                            (i & 2) ? max[1] : min[1],
                            (i & 4) ? max[2] : min[2]});
    }
    s.triangles = {{0, 2, 3}, {0, 3, 1}, {4, 5, 7}, {4, 7, 6}, {0, 1, 5}, {0, 5, 4},
                   {2, 6, 7}, {2, 7, 3}, {0, 4, 6}, {0, 6, 2}, {1, 3, 7}, {1, 7, 5}};
    return s;
}

// A floor slab under a space 0.4 x 0.1 x 0.21, a block of water on it.
Model damModel()
{
    Model model;
    model.walls.push_back({"Floor", boxSurface({0.0, 0.0, -0.01}, {0.4, 0.1, 0.0}), {}, {}});
    model.fluids.push_back({"Water", boxSurface({0.0, 0.0, 0.0}, {0.1, 0.1, 0.1}), {998.2, 1.002e-3}});
    model.space.min = {0.0, 0.0, -0.01};
    model.space.max = {0.4, 0.1, 0.2};
    model.space.open[5] = true;
    model.resolution = 0.01;
    model.timeEnd = 0.3;
    model.outputInterval = 0.02;
    model.monitors.push_back({"Height", MonitorKind::Height, {0.05, 0.05, 0.0}});
    model.monitors.push_back({"P1", MonitorKind::Pressure, {0.399, 0.05, 0.003}});
    model.monitors.push_back({"P2", MonitorKind::Pressure, {0.399, 0.05, 0.015}});
    return model;
}

// A duct along x, 0.1 x 0.01 x 0.01: in at its -x end at 0.1 m/s, out at
// its +x end at 500 Pa, a liquid of 1000 kg/m^3 and 0.1 Pa s.
Model ductModel()
{
    Model model;
    model.analysis = Analysis::Steady;
    model.iterations = 300;
    model.domain = boxSurface({0.0, 0.0, 0.0}, {0.1, 0.01, 0.01});
    model.domain.patches.assign(model.domain.triangles.size(), 0);
    model.domain.patches[8] = model.domain.patches[9] = 1;
    model.domain.patches[10] = model.domain.patches[11] = 2;
    Inlet inlet;
    inlet.source = "Inlet";
    inlet.direction = {1.0, 0.0, 0.0};
    inlet.speed = 0.1;
    inlet.material = {1000.0, 0.1};
    model.inlets.push_back(inlet);
    model.outlets.push_back({"Outlet", {}, 500.0});
    model.space.min = {0.0, 0.0, 0.0};
    model.space.max = {0.1, 0.01, 0.01};
    model.resolution = 0.001;
    model.monitors.push_back({"P1", MonitorKind::Pressure, {0.04, 0.005, 0.005}});
    model.monitors.push_back({"P2", MonitorKind::Pressure, {0.09, 0.005, 0.005}});
    return model;
}

bool has(const std::string& text, const std::string& part)
{
    return text.find(part) != std::string::npos;
}

}  // namespace

TEST(OpenFoamCase, filesOfADamBreak)
{
    Case made;
    std::string why;
    ASSERT_TRUE(makeCase(damModel(), {}, made, why)) << why;
    EXPECT_EQ(made.cells, (std::array<long, 3> {40, 10, 21}));
    for (const char* name : {"system/blockMeshDict",
                             "system/snappyHexMeshDict",
                             "system/controlDict",
                             "system/fvSchemes",
                             "system/fvSolution",
                             "system/setFieldsDict",
                             "system/decomposeParDict",
                             "constant/transportProperties",
                             "constant/turbulenceProperties",
                             "constant/g",
                             "constant/triSurface/wall0.stl",
                             "constant/triSurface/fluid0.stl",
                             "0/alpha.water",
                             "0/U",
                             "0/p_rgh"}) {
        EXPECT_TRUE(made.files.contains(name)) << name;
    }
    const std::string& block = made.files["system/blockMeshDict"];
    EXPECT_TRUE(has(block, "(40 10 21)"));
    EXPECT_TRUE(has(block, "(0.4 0.1 0.2)"));
    // the top open, the five others closed
    EXPECT_TRUE(has(block, "open { type patch; faces ( (4 5 6 7) ); }"));
    EXPECT_TRUE(has(block, "space { type wall; faces ( (0 4 7 3) (1 2 6 5) (0 1 5 4) (3 7 6 2) (0 3 2 1) ); }"));

    const std::string& control = made.files["system/controlDict"];
    EXPECT_TRUE(has(control, "application interFoam;"));
    EXPECT_TRUE(has(control, "endTime 0.3;"));
    EXPECT_TRUE(has(control, "writeInterval 0.02;"));
    EXPECT_TRUE(has(control, "isoField alpha.water; isoValue 0.5;"));
    // the monitors by kind, in the model's order, at every step
    EXPECT_TRUE(has(control, "probeLocations ( (0.399 0.05 0.003) (0.399 0.05 0.015) );"));
    EXPECT_TRUE(has(control, "locations ( (0.05 0.05 0) );"));
    EXPECT_TRUE(has(control, "writeControl timeStep;"));

    const std::string& transport = made.files["constant/transportProperties"];
    EXPECT_TRUE(has(transport, "rho 998.2;"));
    // the kinematic viscosity, 1.002e-3 / 998.2
    EXPECT_TRUE(has(transport, "nu 1.0038068523342e-06;")) << transport;
    EXPECT_TRUE(has(made.files["constant/g"], "value (0 0 -9.80665);"));
    EXPECT_TRUE(has(made.files["system/setFieldsDict"], "surfaceName fluid0.stl;"));
    EXPECT_TRUE(has(made.files["system/snappyHexMeshDict"], "file \"wall0.stl\";"));
    EXPECT_TRUE(has(made.files["0/p_rgh"], "open { type totalPressure; p0 uniform 0; }"));
    EXPECT_TRUE(has(made.files["0/U"], "\".*\" { type noSlip; }"));

    // where the mesh is: in the water, on no cell's face
    EXPECT_TRUE(inside(damModel().fluids[0].surface, made.inside));
    for (std::size_t i = 0; i < 3; ++i) {
        const double cell = (made.inside[i] - damModel().space.min[i]) / 0.01;
        EXPECT_GT(std::abs(cell - std::round(cell)), 0.05);
    }

    ASSERT_EQ(made.steps.size(), 4U);
    EXPECT_EQ(made.steps[0].command, "blockMesh");
    EXPECT_EQ(made.steps[1].command, "snappyHexMesh -overwrite");
    EXPECT_EQ(made.steps[2].command, "setFields");
    EXPECT_EQ(made.steps[3].command, "interFoam");
    EXPECT_TRUE(made.steps[3].solver);
    EXPECT_FALSE(made.steps[0].solver);
}

TEST(OpenFoamCase, closedSpaceNoWallsAndProcesses)
{
    Model model = damModel();
    model.walls.clear();
    model.space.open = {};
    model.monitors.clear();
    Case made;
    std::string why;
    CaseOptions options;
    options.processes = 4;
    ASSERT_TRUE(makeCase(model, options, made, why)) << why;
    EXPECT_FALSE(made.files.contains("system/snappyHexMeshDict"));
    EXPECT_FALSE(has(made.files["system/blockMeshDict"], "open"));
    EXPECT_FALSE(has(made.files["0/p_rgh"], "totalPressure"));
    EXPECT_FALSE(has(made.files["system/controlDict"], "probes"));
    EXPECT_FALSE(has(made.files["system/controlDict"], "interfaceHeight"));
    EXPECT_TRUE(has(made.files["system/decomposeParDict"], "numberOfSubdomains 4;"));
    ASSERT_EQ(made.steps.size(), 4U);
    EXPECT_EQ(made.steps[2].command, "decomposePar");
    EXPECT_EQ(made.steps[3].command, "mpirun -np 4 interFoam -parallel");
    EXPECT_TRUE(made.steps[3].solver);
}

TEST(OpenFoamCase, whatCannotBeACase)
{
    Case made;
    std::string why;
    Model model = damModel();
    model.fluids.clear();
    EXPECT_FALSE(makeCase(model, {}, made, why));
    EXPECT_TRUE(has(why, "no fluid"));
    model = damModel();
    model.resolution = 0.0;
    EXPECT_FALSE(makeCase(model, {}, made, why));
    model = damModel();
    model.space.max[1] = model.space.min[1];
    EXPECT_FALSE(makeCase(model, {}, made, why));
    EXPECT_TRUE(has(why, "no space"));
    model = damModel();
    model.resolution = 1.0;  // coarser than the water
    EXPECT_FALSE(makeCase(model, {}, made, why));
}

TEST(OpenFoamCase, theDuctAnInstallIsPutTo)
{
    const Case alongX = ductCase(0);
    for (const char* name : {"system/blockMeshDict", "system/controlDict", "system/fvSchemes",
                             "system/fvSolution", "constant/transportProperties",
                             "constant/turbulenceProperties", "0/U", "0/p"}) {
        EXPECT_TRUE(alongX.files.count(name)) << name;
    }
    ASSERT_EQ(alongX.steps.size(), 2U);
    EXPECT_EQ(alongX.steps[0].command, "blockMesh");
    EXPECT_EQ(alongX.steps[1].command, "simpleFoam");
    EXPECT_NE(alongX.files.at("0/U").find("value uniform (0.1 0 0);"), std::string::npos);
    EXPECT_NE(alongX.files.at("system/controlDict").find("probeLocations ((0.04 0 0) (0.09 0 0));"),
              std::string::npos);
    EXPECT_NE(alongX.files.at("system/blockMeshDict").find("(0.1 0.005 0.005)"), std::string::npos);
    // the same duct turned: what was along x is along y, or z
    const Case alongY = ductCase(1);
    EXPECT_NE(alongY.files.at("0/U").find("value uniform (0 0.1 0);"), std::string::npos);
    EXPECT_NE(alongY.files.at("system/controlDict").find("probeLocations ((0 0.04 0) (0 0.09 0));"),
              std::string::npos);
    EXPECT_NE(alongY.files.at("system/blockMeshDict").find("(0.005 0.1 0.005)"), std::string::npos);
    const Case alongZ = ductCase(2);
    EXPECT_NE(alongZ.files.at("0/U").find("value uniform (0 0 0.1);"), std::string::npos);
    // the stress term the check is of is the one a solver is told to use
    EXPECT_NE(alongX.files.at("system/fvSchemes").find("div((nuEff*dev2(T(grad(U)))))"),
              std::string::npos);

    EXPECT_NEAR(ductLoss("# Probe 0 (0.04 0 0)\n# Time 0 1\n1 0.9 0.1\n2 0.24 0.04\n"), 0.2, 1e-15);
    EXPECT_TRUE(std::isnan(ductLoss("# nothing yet\n")));
    EXPECT_TRUE(std::isnan(ductLoss("1 0.5\n")));
    EXPECT_TRUE(sameLoss(0.13707, 0.13712));
    EXPECT_FALSE(sameLoss(0.1695, 0.1371));
    EXPECT_FALSE(sameLoss(0.1371, 0.1695));
    EXPECT_FALSE(sameLoss(0.0, 0.0));
    EXPECT_FALSE(sameLoss(std::nan(""), 0.1371));
}

TEST(OpenFoamCase, stlOfASurface)
{
    Surface s;
    s.points = {{0.0, 0.0, 0.0}, {1.0, 0.0, 0.0}, {0.0, 2.0, 0.0}};
    s.triangles = {{0, 1, 2}};
    EXPECT_EQ(stlOf(s, "part"),
              "solid part\n facet normal 0 0 1\n  outer loop\n   vertex 0 0 0\n"
              "   vertex 1 0 0\n   vertex 0 2 0\n  endloop\n endfacet\nendsolid part\n");
}

TEST(OpenFoamCase, surfaceReadBack)
{
    const std::string vtk = "# vtk DataFile Version 2.0\ntime='0.1'\nASCII\nDATASET POLYDATA\n"
                            "FIELD FieldData 1\nTimeValue 1 1 float\n0.1\n\n"
                            "POINTS 5 float\n0 0 0 1 0 0 1 1 0\n0 1 0 0.5 0.5 1\n\n"
                            "POLYGONS 2 9\n3 0 1 4\n4 0 1 2 3\n";
    Frame frame;
    ASSERT_TRUE(readSurfaceVtk(vtk, frame));
    ASSERT_EQ(frame.points.size(), 5U);
    EXPECT_EQ(frame.points[4], (Vec3 {0.5, 0.5, 1.0}));
    // the quadrilateral fanned into two
    ASSERT_EQ(frame.triangles.size(), 3U);
    EXPECT_EQ(frame.triangles[0], (std::array<int, 3> {0, 1, 4}));
    EXPECT_EQ(frame.triangles[1], (std::array<int, 3> {0, 1, 2}));
    EXPECT_EQ(frame.triangles[2], (std::array<int, 3> {0, 2, 3}));
    // a file still being written
    EXPECT_FALSE(readSurfaceVtk(vtk.substr(0, vtk.size() - 8), frame));
    EXPECT_FALSE(readSurfaceVtk(vtk.substr(0, 140), frame));
    EXPECT_FALSE(readSurfaceVtk("", frame));
    // a corner that is no point
    EXPECT_FALSE(readSurfaceVtk("DATASET POLYDATA\nPOINTS 1 float\n0 0 0\nPOLYGONS 1 4\n3 0 0 7\n", frame));
}

TEST(OpenFoamCase, tablesReadBack)
{
    const std::string probes = "# Probe 0 (1.6 0.07 0.003)\n# Probe 1 (1.6 0.07 0.015)\n"
                               "#   Time     0     1\n"
                               "0.001   12.5   -3\n0.002   13   4e2\n\n0.0035 (1 2 3) 7\n";
    const auto table = readTable(probes);
    ASSERT_EQ(table.size(), 3U);
    EXPECT_EQ(table[1], (std::vector<double> {0.002, 13.0, 400.0}));
    EXPECT_EQ(table[2].size(), 5U);
    ASSERT_NE(rowAt(table, 0.002, 1e-4), nullptr);
    EXPECT_EQ(rowAt(table, 0.00204, 1e-4)->at(1), 13.0);
    // the nearest row within the tolerance, none beyond it
    EXPECT_EQ(rowAt(table, 0.0016, 1e-3)->at(1), 13.0);
    EXPECT_EQ(rowAt(table, 0.01, 1e-3), nullptr);
    EXPECT_TRUE(readTable("# nothing yet\n").empty());

    EXPECT_NEAR(lastTimeOf("Create time\n\nTime = 0.001\n\nCourant\nTime = 0.0125\nPIMPLE"), 0.0125, 1e-12);
    EXPECT_LT(lastTimeOf("Create mesh for time = 0\n"), 0.0);
}

TEST(OpenFoamCase, filesOfASteadyFlow)
{
    Case made;
    std::string why;
    ASSERT_TRUE(makeCase(ductModel(), {}, made, why)) << why;
    // the fluid's box and a cell and a half about it
    EXPECT_EQ(made.cells, (std::array<long, 3> {103, 13, 13}));
    for (const char* name : {"system/blockMeshDict",
                             "system/snappyHexMeshDict",
                             "system/controlDict",
                             "system/fvSchemes",
                             "system/fvSolution",
                             "system/decomposeParDict",
                             "constant/transportProperties",
                             "constant/turbulenceProperties",
                             "constant/triSurface/wall.stl",
                             "constant/triSurface/inlet0.stl",
                             "constant/triSurface/outlet0.stl",
                             "0/U",
                             "0/p"}) {
        EXPECT_TRUE(made.files.contains(name)) << name;
    }
    // nothing of a free surface's
    for (const char* name : {"0/alpha.water", "0/p_rgh", "system/setFieldsDict", "constant/g"}) {
        EXPECT_FALSE(made.files.contains(name)) << name;
    }
    const std::string& block = made.files["system/blockMeshDict"];
    EXPECT_TRUE(has(block, "(103 13 13)"));
    EXPECT_TRUE(has(block, "(-0.0016 -0.0016 -0.0016)"));
    // each patch its own surface: eight triangles of wall, two an opening
    const auto facets = [&](const char* name) {
        const std::string& stl = made.files[std::string("constant/triSurface/") + name];
        std::size_t count = 0;
        for (auto at = stl.find("facet normal"); at != std::string::npos;
             at = stl.find("facet normal", at + 1)) {
            ++count;
        }
        return count;
    };
    EXPECT_EQ(facets("wall.stl"), 8U);
    EXPECT_EQ(facets("inlet0.stl"), 2U);
    EXPECT_EQ(facets("outlet0.stl"), 2U);
    const std::string& snappy = made.files["system/snappyHexMeshDict"];
    EXPECT_TRUE(has(snappy, "wall { level (0 0); patchInfo { type wall; } }"));
    EXPECT_TRUE(has(snappy, "inlet0 { level (0 0); patchInfo { type patch; } }"));
    EXPECT_TRUE(has(snappy, "outlet0 { level (0 0); patchInfo { type patch; } }"));
    // the mesh is told a point of the fluid
    for (std::size_t i = 0; i < 3; ++i) {
        EXPECT_GT(made.inside[i], ductModel().space.min[i]);
        EXPECT_LT(made.inside[i], ductModel().space.max[i]);
    }
    const std::string& control = made.files["system/controlDict"];
    EXPECT_TRUE(has(control, "application simpleFoam;"));
    EXPECT_TRUE(has(control, "endTime 300;"));
    EXPECT_TRUE(has(control, "probeLocations ( (0.04 0.005 0.005) (0.09 0.005 0.005) );"));
    // each opening's mean pressure and what goes through it, and the
    // pressure on every face
    for (const char* name : {"inlet0P", "inlet0Q", "outlet0P", "outlet0Q", "skin"}) {
        EXPECT_TRUE(has(control, std::string("    ") + name + "\n")) << name;
    }
    EXPECT_TRUE(has(made.files["0/U"], "inlet0 { type fixedValue; value uniform (0.1 0 0); }"));
    EXPECT_TRUE(has(made.files["0/U"], "outlet0 { type zeroGradient; }"));
    // the pressure is the solver's own, over the density
    EXPECT_TRUE(has(made.files["0/p"], "outlet0 { type fixedValue; value uniform 0.5; }"));
    EXPECT_TRUE(has(made.files["0/p"], "inlet0 { type zeroGradient; }"));
    EXPECT_TRUE(has(made.files["constant/transportProperties"], "nu 0.0001;"));
    EXPECT_TRUE(has(made.files["system/fvSchemes"], "steadyState"));
    // the fluid inside is written once, at the end: each cell's own values
    EXPECT_TRUE(has(made.files["system/controlDict"], "inside\n"));
    EXPECT_TRUE(has(made.files["system/controlDict"], "writeControl onEnd;"));
    EXPECT_TRUE(has(made.files["system/controlDict"], "cells { type cellCentre; }"));
    ASSERT_EQ(made.steps.size(), 4U);
    EXPECT_EQ(made.steps[0].name, "blockMesh");
    EXPECT_EQ(made.steps[1].name, "snappyHexMesh");
    // for the volume the cells fill
    EXPECT_EQ(made.steps[2].command, "checkMesh -noTopology");
    EXPECT_EQ(made.steps[3].name, "simpleFoam");
    EXPECT_TRUE(made.steps[3].solver);

    CaseOptions four;
    four.processes = 4;
    ASSERT_TRUE(makeCase(ductModel(), four, made, why)) << why;
    ASSERT_EQ(made.steps.size(), 5U);
    EXPECT_EQ(made.steps[3].name, "decomposePar");
    EXPECT_EQ(made.steps[4].command, "mpirun -np 4 simpleFoam -parallel");
    EXPECT_TRUE(has(made.files["system/decomposeParDict"], "numberOfSubdomains 4;"));

    // MS-MPI's launcher, as the backend asks for on Windows
    four.launcher = "mpiexec -n";
    ASSERT_TRUE(makeCase(ductModel(), four, made, why)) << why;
    EXPECT_EQ(made.steps[4].command, "mpiexec -n 4 simpleFoam -parallel");
}

TEST(OpenFoamCase, filesOfAFlowThroughTime)
{
    Model model = ductModel();
    model.analysis = Analysis::Unsteady;
    model.timeEnd = 4.0;
    model.outputInterval = 0.25;
    Case made;
    std::string why;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    const std::string& control = made.files["system/controlDict"];
    EXPECT_TRUE(has(control, "application pimpleFoam;"));
    EXPECT_TRUE(has(control, "endTime 4;"));
    // the step is the solver's own, no longer than the frames are apart,
    // and the first a fifth of a cell at the inlet's speed
    EXPECT_TRUE(has(control, "adjustTimeStep yes;"));
    EXPECT_TRUE(has(control, "maxCo 1;"));
    EXPECT_TRUE(has(control, "maxDeltaT 0.25;"));
    EXPECT_TRUE(has(control, "deltaT 0.002;"));
    EXPECT_TRUE(has(control, "writeControl adjustable;\nwriteInterval 0.25;"));
    // the fluid inside with every frame, not once at the end
    EXPECT_TRUE(has(control, "inside\n"));
    EXPECT_TRUE(has(control, "writeControl writeTime;\n        setFormat raw;"));
    EXPECT_FALSE(has(control, "writeControl onEnd;"));
    for (const char* name : {"inlet0P", "inlet0Q", "outlet0P", "outlet0Q", "skin", "pressure"}) {
        EXPECT_TRUE(has(control, std::string("    ") + name + "\n")) << name;
    }
    EXPECT_TRUE(has(made.files["system/fvSchemes"], "ddtSchemes { default backward; }"));
    EXPECT_FALSE(has(made.files["system/fvSchemes"], "steadyState"));
    EXPECT_TRUE(has(made.files["system/fvSolution"], "PIMPLE"));
    EXPECT_FALSE(has(made.files["system/fvSolution"], "SIMPLE"));
    // what an eddy draws back in at the outlet comes at rest
    EXPECT_TRUE(has(made.files["0/U"], "outlet0 { type inletOutlet; inletValue uniform (0 0 0);"));
    EXPECT_TRUE(has(made.files["0/U"], "inlet0 { type fixedValue; value uniform (0.1 0 0); }"));
    ASSERT_EQ(made.steps.size(), 4U);
    EXPECT_EQ(made.steps[3].name, "pimpleFoam");
    EXPECT_TRUE(made.steps[3].solver);
    CaseOptions four;
    four.processes = 4;
    ASSERT_TRUE(makeCase(model, four, made, why)) << why;
    ASSERT_EQ(made.steps.size(), 5U);
    EXPECT_EQ(made.steps[4].command, "mpirun -np 4 pimpleFoam -parallel");

    // what it cannot be
    Model bad = model;
    bad.timeEnd = 0.0;
    EXPECT_FALSE(makeCase(bad, {}, made, why));
    EXPECT_TRUE(has(why, "end time"));
    bad = model;
    bad.outputInterval = 0.0;
    EXPECT_FALSE(makeCase(bad, {}, made, why));
    // sec 14.51: with its eddies modelled, k and omega go with it
    Model eddies = model;
    eddies.turbulence = Turbulence::KOmegaSST;
    ASSERT_TRUE(makeCase(eddies, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["constant/turbulenceProperties"], "RASModel kOmegaSST;"));
    EXPECT_TRUE(has(made.files["system/fvSchemes"], "ddtSchemes { default backward; }"));
    EXPECT_TRUE(has(made.files["system/fvSchemes"], "div(phi,k) Gauss upwind;"));
    EXPECT_TRUE(has(made.files["system/fvSchemes"], "div(phi,omega) Gauss upwind;"));
    EXPECT_TRUE(has(made.files["system/fvSchemes"], "wallDist { method meshWave; }"));
    EXPECT_TRUE(has(made.files["system/fvSolution"], "\"(k|omega|kFinal|omegaFinal)\""));
    EXPECT_TRUE(has(made.files["system/fvSolution"], "PIMPLE"));
    EXPECT_TRUE(made.files.contains("0/k"));
    EXPECT_TRUE(made.files.contains("0/omega"));
    EXPECT_TRUE(made.files.contains("0/nut"));
    EXPECT_TRUE(has(made.files["system/controlDict"], "type yPlus;"));
    EXPECT_TRUE(has(made.steps.back().command, "pimpleFoam"));
    // sec 14.52: and with the fluid's heat followed, by the solver that
    // carries the eddies' share of it
    eddies.heat = true;
    ASSERT_TRUE(makeCase(eddies, {}, made, why)) << why;
    EXPECT_EQ(made.steps.back().name, "buoyantBoussinesqPimpleFoam");
    EXPECT_TRUE(has(made.files["system/fvSchemes"], "div(phi,T) Gauss upwind;"));
    EXPECT_TRUE(has(made.files["system/fvSchemes"], "div(phi,k) Gauss upwind;"));
    EXPECT_TRUE(has(made.files["system/fvSolution"], "(k|omega|kFinal|omegaFinal)"));
    EXPECT_TRUE(has(made.files["0/alphat"], "alphatJayatillekeWallFunction"));
    EXPECT_TRUE(has(made.files["constant/transportProperties"], "Prt 0.85;"));
    // and with a turning region: the eddies' fields pass between its
    // two patches as every other does
    eddies.heat = false;
    TurningRegion region;
    region.source = "Swept";
    region.from = {0.05, 0.005, 0.0};
    region.to = {0.05, 0.005, 0.01};
    region.radius = 0.003;
    region.turning = -25.0;
    region.material = eddies.inlets.front().material;
    eddies.turningRegions.push_back(region);
    ASSERT_TRUE(makeCase(eddies, {}, made, why)) << why;
    EXPECT_TRUE(has(made.steps.back().command, "pimpleFoam"));
    for (const char* field : {"0/k", "0/omega", "0/nut"}) {
        EXPECT_TRUE(has(made.files[field], "turning0In { type cyclicAMI; value $internalField; }"))
            << field;
        EXPECT_TRUE(has(made.files[field], "turning0Out { type cyclicAMI; value $internalField; }"))
            << field;
    }
    // and the flow in layers has none of it
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_FALSE(has(made.files["system/fvSchemes"], "div(phi,k)"));
    EXPECT_FALSE(made.files.contains("0/k"));
}

TEST(OpenFoamCase, aFlowThroughTimeThatMayGoOn)
{
    // sec 14.26: with monitors and a longest time over its end, the case
    // ends at the longest, and sooner when the stop file appears
    Model model = ductModel();
    model.analysis = Analysis::Unsteady;
    model.timeEnd = 4.0;
    model.outputInterval = 0.25;
    ASSERT_FALSE(model.monitors.empty());
    Case made;
    std::string why;
    EXPECT_FALSE(goesOn(model));
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_FALSE(has(made.files["system/controlDict"], "type abort;"));

    model.timeMost = 12.0;
    EXPECT_TRUE(goesOn(model));
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    const std::string control = made.files["system/controlDict"];
    EXPECT_TRUE(has(control, "endTime 12;"));
    EXPECT_FALSE(has(control, "endTime 4;"));
    EXPECT_TRUE(has(control,
                    "    stopNow\n    {\n        type abort;\n"
                    "        libs (utilityFunctionObjects);\n        action writeNow;"));
    EXPECT_STREQ(stopFile, "stopNow");

    // not over the end, with nothing to judge by, or a steady flow: as it was
    Model plain = model;
    plain.timeMost = 4.0;
    EXPECT_FALSE(goesOn(plain));
    plain = model;
    plain.monitors.clear();
    EXPECT_FALSE(goesOn(plain));
    ASSERT_TRUE(makeCase(plain, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["system/controlDict"], "endTime 4;"));
    plain = model;
    plain.analysis = Analysis::Steady;
    EXPECT_FALSE(goesOn(plain));
    ASSERT_TRUE(makeCase(plain, {}, made, why)) << why;
    EXPECT_FALSE(has(made.files["system/controlDict"], "type abort;"));
}

// The duct with its floor held at 320 K and a slab 10 mm thick on its roof,
// the slab's top held at 300 K: a liquid of 40 W/(m K) under a part of 10.
Model slabModel()
{
    Model model = ductModel();
    model.heat = true;
    model.temperature = 300.0;
    model.inlets[0].speed = 0.005;
    model.inlets[0].temperature = 300.0;
    model.inlets[0].material = {1000.0, 0.01};
    model.inlets[0].material.conductivity = 40.0;
    model.inlets[0].material.specificHeat = 4000.0;
    model.monitors.clear();
    model.heatedWalls.push_back({"Floor", {}, HeatBy::Temperature, 320.0, 0.0});
    model.heatedWalls.push_back({"Top", {}, HeatBy::Temperature, 300.0, 0.0});
    model.heatedWalls[1].solid = 0;
    // the floor is z 0, the roof z 0.01: the slab's face
    model.domain.patches[0] = model.domain.patches[1] = heatedPatch(model, 0);
    Solid slab;
    slab.source = "Slab";
    slab.conductivity = 10.0;
    slab.surface = boxSurface({0.0, 0.0, 0.01}, {0.1, 0.01, 0.02});
    // its floor is the duct's roof; its top is heated wall 1
    slab.surface.patches.assign(slab.surface.triangles.size(), 0);
    slab.surface.patches[0] = slab.surface.patches[1] = -1;
    slab.surface.patches[2] = slab.surface.patches[3] = 2;
    model.solids.push_back(slab);
    model.domain.patches[2] = model.domain.patches[3] = solidPatch(model, 0);
    return model;
}

TEST(OpenFoamCase, heatThroughASolidPart)
{
    // sec 14.55: the fluid and the part each a region of the mesh
    Model model = slabModel();
    EXPECT_NE(signature(model), signature(ductModel()));
    {
        Model other = model;
        other.solids[0].conductivity = 11.0;
        EXPECT_NE(signature(model), signature(other));
    }
    EXPECT_EQ(solidPatch(model, 0), heatedPatch(model, 2));
    EXPECT_EQ(solverName(model), "chtMultiRegionSimpleFoam");
    EXPECT_STREQ(pressureName(model), "p_rgh");
    Case made;
    std::string why;
    CaseOptions four;
    four.processes = 4;
    ASSERT_TRUE(makeCase(model, four, made, why)) << why;
    // the mesh: out to the slab's top, the roof a zone's faces with the
    // slab's cells behind them, the slab's other faces walls
    EXPECT_EQ(made.cells[2], 23);
    const std::string& mesher = made.files["system/snappyHexMeshDict"];
    EXPECT_TRUE(has(mesher,
                    "solid0 { level (0 0); faceZone solid0; cellZone solid0; cellZoneInside "
                    "insidePoint; insidePoint ("))
        << mesher;
    EXPECT_TRUE(has(mesher, "solid0Out { level (0 0); patchInfo { type wall; } }")) << mesher;
    EXPECT_TRUE(has(mesher, "heated1 { level (0 0); patchInfo { type wall; } }")) << mesher;
    EXPECT_TRUE(has(mesher, "heated0 { level (0 0); patchInfo { type wall; } }")) << mesher;
    for (const char* name : {"solid0", "solid0Out", "heated0", "heated1", "inlet0", "outlet0"}) {
        EXPECT_TRUE(made.files.contains(std::string("constant/triSurface/") + name + ".stl"))
            << name;
    }
    // split by zones, every cell in one
    std::vector<std::string> names;
    for (const auto& step : made.steps) {
        names.push_back(step.name);
    }
    EXPECT_EQ(names,
              (std::vector<std::string> {"blockMesh",
                                         "snappyHexMesh",
                                         "checkMesh",
                                         "topoSet",
                                         "splitMeshRegions",
                                         "decomposePar",
                                         "chtMultiRegionSimpleFoam"}));
    EXPECT_EQ(made.steps[4].command, "splitMeshRegions -cellZones -overwrite");
    EXPECT_EQ(made.steps[5].command, "decomposePar -allRegions");
    EXPECT_TRUE(has(made.files["system/topoSetDict"], "action subtract; source zoneToCell; zone solid0;"));
    EXPECT_TRUE(has(made.files["constant/regionProperties"], "fluid (fluid)"));
    EXPECT_TRUE(has(made.files["constant/regionProperties"], "solid ( solid0 )"));
    // the fluid's files are its region's
    for (const char* name : {"0/T", "0/U", "0/p", "0/p_rgh", "0/alphat", "0/fluid/alphat",
                             "constant/transportProperties", "constant/turbulenceProperties"}) {
        EXPECT_FALSE(made.files.contains(name)) << name;
    }
    const std::string& thermo = made.files["constant/fluid/thermophysicalProperties"];
    // of a density of 1: the heat a volume, the kinematic viscosity
    EXPECT_TRUE(has(thermo, "equationOfState { rho 1; }")) << thermo;
    EXPECT_TRUE(has(thermo, "thermodynamics { Cp 4000000; Hf 0; }")) << thermo;
    EXPECT_TRUE(has(thermo, "transport { mu 1e-05; Pr 1; }")) << thermo;
    EXPECT_TRUE(has(made.files["constant/fluid/turbulenceProperties"], "laminar"));
    EXPECT_TRUE(has(made.files["0/fluid/p_rgh"], "dimensions [1 -1 -2 0 0 0 0]"));
    EXPECT_TRUE(has(made.files["0/fluid/p"], "dimensions [1 -1 -2 0 0 0 0]"));
    const std::string& warmth = made.files["0/fluid/T"];
    EXPECT_TRUE(has(warmth, "heated0 { type fixedValue; value uniform 320; }")) << warmth;
    EXPECT_TRUE(has(warmth,
                    "fluid_to_solid0 { type compressible::turbulentTemperatureCoupledBaffleMixed; "
                    "Tnbr T; kappaMethod fluidThermo; value uniform 300; }"))
        << warmth;
    EXPECT_FALSE(has(warmth, "heated1"));
    EXPECT_TRUE(has(made.files["system/fluid/fvSchemes"], "div(phi,h) bounded Gauss linearUpwind grad(h);"));
    EXPECT_TRUE(has(made.files["system/fluid/fvSolution"], "relaxationFactors"));
    EXPECT_TRUE(made.files.contains("system/fluid/decomposeParDict"));
    EXPECT_TRUE(has(made.files["constant/g"], "value (0 0 0);"));
    // the part's
    EXPECT_TRUE(has(made.files["constant/solid0/thermophysicalProperties"], "transport { kappa 10; }"));
    const std::string& inPart = made.files["0/solid0/T"];
    EXPECT_TRUE(has(inPart, "heated1 { type fixedValue; value uniform 300; }")) << inPart;
    EXPECT_TRUE(has(inPart, "solid0_to_fluid { type compressible::turbulentTemperatureCoupledBaffleMixed; "
                            "Tnbr T; kappaMethod solidThermo; value uniform 300; }"))
        << inPart;
    EXPECT_TRUE(made.files.contains("0/solid0/p"));
    EXPECT_TRUE(made.files.contains("system/solid0/fvSolution"));
    EXPECT_TRUE(made.files.contains("system/solid0/fvSchemes"));
    EXPECT_TRUE(made.files.contains("system/solid0/decomposeParDict"));
    // what is read: of the fluid's region, and the part's heated face of its own
    const std::string& control = made.files["system/controlDict"];
    EXPECT_TRUE(has(control, "application chtMultiRegionSimpleFoam;"));
    EXPECT_FALSE(has(control, "libs (fieldFunctionObjects);\n        writeControl")) << control;
    EXPECT_TRUE(has(control, "libs (sampling); region fluid;")) << control;
    EXPECT_TRUE(has(control, "solid0H\n")) << control;
    EXPECT_TRUE(has(control, "name fluid_to_solid0;")) << control;
    EXPECT_TRUE(has(control, "solid0Slope { type grad; libs (fieldFunctionObjects); region solid0; "
                             "field T; result warmthSlope; writeControl none; }"))
        << control;
    EXPECT_TRUE(has(control, "heated1H\n")) << control;
    EXPECT_TRUE(has(control, "type abort;")) << control;
    EXPECT_EQ(skinPatches(model),
              (std::vector<std::string> {"wall", "inlet0", "outlet0", "heated0", "fluid_to_solid0"}));
    const Residuals marks = residualMarks(model);
    EXPECT_EQ(marks.fields, (std::vector<std::string> {"U", "p_rgh", "h"}));
    // a face held giving its heat instead: the slope by the part's conductivity
    model.heatedWalls[1].by = HeatBy::Flux;
    model.heatedWalls[1].flux = -500.0;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["0/solid0/T"], "heated1 { type fixedGradient; gradient uniform -50; }"))
        << made.files["0/solid0/T"];
    EXPECT_EQ(made.steps.back().command, "chtMultiRegionSimpleFoam");
    // what is not run with it yet
    const auto refused = [&](const Model& bad, const char* words) {
        Case none;
        std::string said;
        EXPECT_FALSE(makeCase(bad, {}, none, said));
        EXPECT_TRUE(has(said, words)) << said;
        EXPECT_TRUE(has(said, "Slab")) << said;
    };
    Model bad = model;
    bad.analysis = Analysis::Unsteady;
    bad.timeEnd = 1.0;
    bad.outputInterval = 0.1;
    refused(bad, "as a steady flow only so far");
    bad = model;
    bad.turbulence = Turbulence::KOmegaSST;
    refused(bad, "not run yet with the flow's eddies modelled");
    bad = model;
    bad.solids[0].conductivity = 0.0;
    refused(bad, "conductivity must be positive");
    bad = model;
    bad.domain.patches[2] = bad.domain.patches[3] = 0;
    refused(bad, "the fluid touches nothing of the solid part");
}

TEST(OpenFoamCase, theFluidsHeat)
{
    // sec 14.27: the temperature carried by the flow and conducted
    Model model = ductModel();
    Case made;
    std::string why;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    // not followed: nothing of it in the case
    EXPECT_TRUE(has(made.files["system/controlDict"], "fields (p);\n        interpolationScheme"));
    EXPECT_TRUE(has(made.files["system/controlDict"], "fields (p U);"));
    EXPECT_EQ(made.files.count("0/T"), 0U);
    EXPECT_FALSE(has(made.files["system/controlDict"], "scalarTransport"));
    EXPECT_FALSE(has(made.files["system/controlDict"], "warmthSlope"));
    EXPECT_FALSE(has(made.files["system/fvSchemes"], "div(phi,T)"));
    // and a heated wall or a temperature asked of it is refused
    Model bad = model;
    bad.heatedWalls.push_back({"Warm", {}, HeatBy::Temperature, 310.0, 0.0});
    EXPECT_FALSE(makeCase(bad, {}, made, why));
    EXPECT_TRUE(has(why, "follows the fluid's heat: Warm")) << why;
    bad = model;
    bad.monitors.push_back({"T1", MonitorKind::Temperature, {0.05, 0.005, 0.005}});
    EXPECT_FALSE(makeCase(bad, {}, made, why));
    EXPECT_TRUE(has(why, "follows the fluid's heat: T1")) << why;

    model.heat = true;
    model.temperature = 300.0;
    model.inlets[0].temperature = 305.0;
    model.inlets[0].material.conductivity = 0.5;
    model.inlets[0].material.specificHeat = 4000.0;
    EXPECT_NEAR(diffusivityOf(model.inlets[0].material), 1.25e-7, 1e-15);
    // two heated walls, after the moving walls' patches: one held at a
    // temperature, one giving heat
    model.heatedWalls.push_back({"Held", {}, HeatBy::Temperature, 310.0, 0.0});
    model.heatedWalls.push_back({"Giving", {}, HeatBy::Flux, 0.0, 50.0});
    EXPECT_EQ(heatedPatch(model, 0), movingPatch(model, 0));
    EXPECT_EQ(heatedPatch(model, 1), slidePatch(model) + 2);
    model.domain.patches[0] = model.domain.patches[1] = heatedPatch(model, 0);
    model.domain.patches[2] = model.domain.patches[3] = heatedPatch(model, 1);
    model.monitors.push_back({"T1", MonitorKind::Temperature, {0.05, 0.005, 0.005}});
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    const std::string& heat = made.files["0/T"];
    EXPECT_TRUE(has(heat, "dimensions [0 0 0 1 0 0 0];\ninternalField uniform 300;"));
    EXPECT_TRUE(has(heat, "inlet0 { type fixedValue; value uniform 305; }"));
    EXPECT_TRUE(has(heat, "outlet0 { type zeroGradient; }"));
    EXPECT_TRUE(has(heat, "heated0 { type fixedValue; value uniform 310; }"));
    // the flux over the conductivity: 50 / 0.5
    EXPECT_TRUE(has(heat, "heated1 { type fixedGradient; gradient uniform 100; }"));
    EXPECT_TRUE(has(heat, "\".*\" { type zeroGradient; }"));
    const std::string& control = made.files["system/controlDict"];
    EXPECT_TRUE(has(control,
                    "    heat\n    {\n        type scalarTransport;\n"
                    "        libs (solverFunctionObjects);\n        field T;\n"
                    "        D 1.25e-07;"));
    // solved before anything is read of it
    EXPECT_LT(control.find("    heat\n"), control.find("    skin\n"));
    // written with the flow's own frames, not a folder of its own each step
    EXPECT_TRUE(has(control, "schemesField T;\n        writeControl writeTime;\n    }"));
    EXPECT_TRUE(has(control, "    temperature\n    {\n        type probes;"));
    EXPECT_TRUE(has(control, "fields (T);\n        probeLocations ( (0.05 0.005 0.005) );"));
    for (const char* name : {"inlet0T", "outlet0T"}) {
        EXPECT_TRUE(has(control, std::string("    ") + name + "\n")) << name;
    }
    EXPECT_TRUE(has(control, "operation weightedAverage;\n        weightField phi;"));
    // what each heated wall gives: the temperature's slope, kept as a
    // field after the heat is solved, summed over the wall's faces
    EXPECT_TRUE(has(control,
                    "    warmthSlope\n    {\n        type grad;\n"
                    "        libs (fieldFunctionObjects);\n        field T;\n"
                    "        result warmthSlope;"));
    EXPECT_LT(control.find("    heat\n"), control.find("    warmthSlope\n"));
    for (const char* name : {"heated0H", "heated1H"}) {
        EXPECT_LT(control.find("    warmthSlope\n"), control.find(std::string("    ") + name + "\n"))
            << name;
    }
    EXPECT_TRUE(has(control,
                    "fields (warmthSlope);\n        operation areaNormalIntegrate;\n"
                    "        regionType patch;\n        name heated1;"));
    EXPECT_TRUE(has(made.files["system/fvSchemes"],
                    "div(phi,T) bounded Gauss linearUpwind grad(T);"));
    EXPECT_TRUE(has(made.files["system/fvSchemes"],
                    "gradSchemes { default Gauss linear; grad(T) cellLimited Gauss linear 1; }"));
    EXPECT_TRUE(has(made.files["system/fvSolution"],
                    "T { solver PBiCGStab; preconditioner DILU; tolerance 1e-9; relTol 0; }"));
    // each heated wall a patch, drawn fine as a wall is
    const std::string& snappy = made.files["system/snappyHexMeshDict"];
    EXPECT_TRUE(has(snappy, "heated0 { type triSurfaceMesh; file \"heated0.stl\"; }"));
    EXPECT_TRUE(has(snappy, "heated1 { type triSurfaceMesh;"));
    EXPECT_EQ(skinPatches(model),
              (std::vector<std::string> {"wall", "inlet0", "outlet0", "heated0", "heated1"}));
    // the temperature written with the pressure on the faces and inside
    EXPECT_TRUE(has(control, "fields (p T);\n        interpolationScheme cellPoint;"));
    EXPECT_TRUE(has(control, "interpolationScheme cell;\n        fields (p T U);"));

    // through time: what is drawn back in at an outlet comes as the fluid began
    Model timed = model;
    timed.analysis = Analysis::Unsteady;
    timed.timeEnd = 4.0;
    timed.outputInterval = 0.25;
    ASSERT_TRUE(makeCase(timed, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["0/T"],
                    "outlet0 { type inletOutlet; inletValue uniform 300; value uniform 300; }"));
    EXPECT_TRUE(has(made.files["system/fvSchemes"], "div(phi,T) Gauss linearUpwind grad(T);"));
    EXPECT_TRUE(has(made.files["system/fvSchemes"],
                    "gradSchemes { default Gauss linear; grad(T) cellLimited Gauss linear 1; }"));

    // what it cannot be
    bad = model;
    bad.inlets[0].material.conductivity = 0.0;
    EXPECT_FALSE(makeCase(bad, {}, made, why));
    EXPECT_TRUE(has(why, "conductivity")) << why;
    bad = model;
    bad.domain.patches[2] = bad.domain.patches[3] = 0;
    EXPECT_FALSE(makeCase(bad, {}, made, why));
    EXPECT_TRUE(has(why, "touches nothing of the heated wall's faces: Giving")) << why;
}

TEST(OpenFoamCase, theHeatOfATurbulentFlow)
{
    // sec 14.32: with the eddies modelled the solver follows the heat
    // itself, the eddies' share of it and the wall's law for it its own
    Model model = ductModel();
    model.heat = true;
    model.temperature = 300.0;
    model.inlets[0].temperature = 305.0;
    model.inlets[0].material.conductivity = 0.5;
    model.inlets[0].material.specificHeat = 4000.0;
    model.heatedWalls.push_back({"Held", {}, HeatBy::Temperature, 310.0, 0.0});
    model.heatedWalls.push_back({"Giving", {}, HeatBy::Flux, 0.0, 50.0});
    model.domain.patches[0] = model.domain.patches[1] = heatedPatch(model, 0);
    model.domain.patches[2] = model.domain.patches[3] = heatedPatch(model, 1);
    EXPECT_FALSE(solvesHeat(model));
    model.turbulence = Turbulence::KOmegaSST;
    EXPECT_TRUE(solvesHeat(model));
    Case made;
    std::string why;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_EQ(solverName(model), "buoyantBoussinesqSimpleFoam");
    EXPECT_STREQ(pressureName(model), "p_rgh");
    const std::string& control = made.files["system/controlDict"];
    EXPECT_TRUE(has(control, "application buoyantBoussinesqSimpleFoam;"));
    EXPECT_FALSE(has(control, "scalarTransport"));
    EXPECT_TRUE(has(control, "    yPlus\n"));
    // its warmth does not change its weight: no expansion, no gravity
    const std::string& fluid = made.files["constant/transportProperties"];
    EXPECT_TRUE(has(fluid, "beta 0;\nTRef 300;\nPr 800;\nPrt 0.85;")) << fluid;
    EXPECT_TRUE(has(made.files["constant/g"], "value (0 0 0);"));
    // the eddies' share of the heat, with the wall's law for it at every wall
    const std::string& eddies = made.files["0/alphat"];
    EXPECT_TRUE(has(eddies, "inlet0 { type calculated; value uniform 0; }")) << eddies;
    EXPECT_TRUE(has(eddies, "outlet0 { type calculated; value uniform 0; }"));
    EXPECT_TRUE(has(eddies,
                    "\".*\" { type alphatJayatillekeWallFunction; Prt 0.85; value uniform 0; }"));
    // a wall held at a temperature as it was; one giving heat gives it
    // through the fluid's own conduction and the eddies' at the wall: the
    // flux over the heat a cubic metre takes a kelvin, 1000 x 4000, over
    // the two diffusivities
    const std::string& heat = made.files["0/T"];
    EXPECT_TRUE(has(heat, "heated0 { type fixedValue; value uniform 310; }"));
    EXPECT_TRUE(has(heat,
                    "heated1 { type exprMixed; valueExpr \"300\"; gradientExpr "
                    "\"50/(4000000*(1.25e-07+alphat))\"; fractionExpr \"0\"; "
                    "value uniform 300; }"))
        << heat;
    // what a wall gives: the slope by the fluid's conduction, and the
    // slope by the eddies' share at the wall
    EXPECT_TRUE(has(control,
                    "    eddySlope\n    {\n        type multiply;\n"
                    "        libs (fieldFunctionObjects);\n        fields (alphat warmthSlope);\n"
                    "        result eddySlope;"));
    EXPECT_LT(control.find("    warmthSlope\n"), control.find("    eddySlope\n"));
    EXPECT_LT(control.find("    eddySlope\n"), control.find("    heated0H\n"));
    EXPECT_TRUE(has(control,
                    "fields (warmthSlope eddySlope);\n        operation areaNormalIntegrate;\n"
                    "        regionType patch;\n        name heated1;"));
    // carried upwind as the eddies' own fields are; the plain pressure
    // step with its relaxation, and the temperature one of the marks
    const std::string& schemes = made.files["system/fvSchemes"];
    EXPECT_TRUE(has(schemes, "div(phi,T) bounded Gauss upwind;")) << schemes;
    EXPECT_TRUE(has(schemes, "div(phi,omega) bounded Gauss upwind;"));
    const std::string& solution = made.files["system/fvSolution"];
    EXPECT_TRUE(has(solution,
                    "residualControl { U 1e-06; p_rgh 1e-05; k 1e-06; omega 1e-06; T 1e-07; }"))
        << solution;
    EXPECT_TRUE(has(solution,
                    "fields { p_rgh 0.3; } equations { U 0.7; T 0.9; \"(k|omega)\" 0.7; }"));
    EXPECT_FALSE(has(solution, "consistent"));
    EXPECT_EQ(residualMarks(model).fields,
              (std::vector<std::string> {"U", "p_rgh", "k", "omega", "T"}));
    EXPECT_TRUE(has(made.files["0/p_rgh"], "outlet0 { type fixedValue; value uniform "));
    EXPECT_TRUE(has(made.files["0/p"], "\".*\" { type calculated; value uniform 0; }"));
    EXPECT_EQ(made.files.count("0/k"), 1U);

    // an inlet held at a pressure is one of it
    Model pressed = model;
    pressed.inlets[0].by = InletBy::Pressure;
    pressed.inlets[0].pressure = 100.0;
    ASSERT_TRUE(makeCase(pressed, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["0/p_rgh"], "inlet0 { type totalPressure; p0 uniform 0.1;"));

    // what it cannot be yet
    Model bad = model;
    bad.buoyancy = true;
    EXPECT_FALSE(makeCase(bad, {}, made, why));
    EXPECT_TRUE(has(why, "eddies modelled whose warmth changes its weight")) << why;
}

TEST(OpenFoamCase, aFluidMovedByItsWarmth)
{
    // sec 14.30: warmer than it starts the fluid is lighter and rises
    Model model = ductModel();
    model.heat = true;
    model.temperature = 300.0;
    model.inlets[0].temperature = 305.0;
    model.inlets[0].material.conductivity = 0.5;
    model.inlets[0].material.specificHeat = 4000.0;
    model.inlets[0].material.expansion = 2.5e-4;
    model.heatedWalls.push_back({"Held", {}, HeatBy::Temperature, 310.0, 0.0});
    model.domain.patches[0] = model.domain.patches[1] = heatedPatch(model, 0);
    Case made;
    std::string why;
    // its weight left alone: the solver and the pressure as they were
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_EQ(solverName(model), "simpleFoam");
    EXPECT_STREQ(pressureName(model), "p");
    EXPECT_EQ(made.files.count("constant/g"), 0U);
    EXPECT_FALSE(has(made.files["constant/transportProperties"], "beta"));

    model.buoyancy = true;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_EQ(solverName(model), "buoyantBoussinesqSimpleFoam");
    EXPECT_STREQ(pressureName(model), "p_rgh");
    EXPECT_EQ(made.steps.back().name, "buoyantBoussinesqSimpleFoam");
    const std::string& control = made.files["system/controlDict"];
    EXPECT_TRUE(has(control, "application buoyantBoussinesqSimpleFoam;"));
    // the solver follows the heat itself; what is kept is the pressure
    // over the still surroundings' at the same height (sec 14.33), made
    // of the solver's own fields before anything is read
    EXPECT_FALSE(has(control, "scalarTransport"));
    EXPECT_STREQ(shownPressureName(model), "pOver");
    EXPECT_TRUE(has(control,
                    "functions\n{\n    weighed { type multiply; libs (fieldFunctionObjects); "
                    "fields (rhok gh); result weighed; writeControl none; }\n"
                    "    whole { type add; libs (fieldFunctionObjects); fields (p_rgh weighed); "
                    "result whole; writeControl none; }\n"
                    "    pOver { type subtract; libs (fieldFunctionObjects); fields (whole gh); "
                    "result pOver; writeControl none; }\n"))
        << control;
    EXPECT_TRUE(has(control, "fields (pOver T);\n        interpolationScheme cellPoint;"));
    EXPECT_TRUE(has(control, "interpolationScheme cell;\n        fields (pOver T U);"));
    EXPECT_TRUE(has(control, "fields (pOver);\n        operation areaAverage;"));
    EXPECT_FALSE(has(control, "fields (p_rgh)"));
    EXPECT_FALSE(has(control, "fields (p_rgh T"));
    EXPECT_TRUE(has(control, "    warmthSlope\n"));
    // lighter by its expansion a kelvin over what it starts at; the
    // Prandtl number here 0.1 / 0.5 * 4000
    const std::string& fluid = made.files["constant/transportProperties"];
    EXPECT_TRUE(has(fluid, "beta 0.00025;\nTRef 300;\nPr 800;\nPrt 0.85;")) << fluid;
    EXPECT_TRUE(has(made.files["constant/g"], "value (0 0 -9.80665);"));
    // the pressure's slope at a face left to the flow holds the weight there
    const std::string& pressure = made.files["0/p_rgh"];
    EXPECT_TRUE(has(pressure, "inlet0 { type fixedFluxPressure; rho rhok; value uniform 0; }"));
    // an outlet is held over the surroundings', whose pressure grows
    // downwards by the weight of the fluid as it began
    EXPECT_TRUE(has(pressure,
                    "outlet0 { type exprMixed; fractionExpr \"1\"; gradientExpr \"0\"; "
                    "valueExpr \"0.5 + (1 - rhok)*gh\"; value uniform 0.5; }"))
        << pressure;
    EXPECT_TRUE(has(pressure, "\".*\" { type fixedFluxPressure; rho rhok; value uniform 0; }"));
    EXPECT_TRUE(has(made.files["0/p"], "\".*\" { type calculated; value uniform 0; }"));
    EXPECT_TRUE(has(made.files["0/alphat"], "dimensions [0 2 -1 0 0 0 0];"));
    EXPECT_TRUE(has(made.files["0/T"], "heated0 { type fixedValue; value uniform 310; }"));
    const std::string& solution = made.files["system/fvSolution"];
    EXPECT_TRUE(has(solution, "p_rgh { solver GAMG;"));
    EXPECT_TRUE(has(solution, "residualControl { U 1e-07; p_rgh 1e-06; T 1e-07; }")) << solution;
    EXPECT_TRUE(has(solution, "fields { p_rgh 0.7; } equations { U 0.3; T 0.7; }"));
    EXPECT_FALSE(has(solution, "consistent"));
    EXPECT_TRUE(has(made.files["system/fvSchemes"], "div(phi,T) bounded Gauss linearUpwind grad(T);"));
    EXPECT_TRUE(has(made.files["system/fvSchemes"],
                    "gradSchemes { default Gauss linear; grad(T) cellLimited Gauss linear 1; }"));
    EXPECT_EQ(residualMarks(model).fields, (std::vector<std::string> {"U", "p_rgh", "T"}));

    // with neither an inlet nor a moving wall the heated wall moves the
    // fluid, which is the model's own; the pressure held at a point
    Model closed = model;
    closed.inlets.clear();
    closed.outlets.clear();
    for (auto& patch : closed.domain.patches) {
        patch = patch == heatedPatch(model, 0) ? heatedPatch(closed, 0) : 0;
    }
    closed.filling = {1.2, 1.8e-5, 0.0255, 1005.0, 3.3e-3};
    ASSERT_TRUE(makeCase(closed, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["constant/transportProperties"], "nu 1.5e-05;\nbeta 0.0033;"));
    EXPECT_TRUE(has(made.files["system/fvSolution"], "pRefPoint"));
    Model bad = closed;
    bad.heatedWalls.clear();
    for (auto& patch : bad.domain.patches) {
        patch = 0;
    }
    EXPECT_FALSE(makeCase(bad, {}, made, why));
    EXPECT_TRUE(has(why, "moved by its warmth alone needs a heated wall")) << why;
    bad = closed;
    bad.buoyancy = false;
    EXPECT_FALSE(makeCase(bad, {}, made, why));
    EXPECT_TRUE(has(why, "needs an inlet or a moving wall")) << why;

    // through time
    Model timed = closed;
    timed.analysis = Analysis::Unsteady;
    timed.timeEnd = 4.0;
    timed.outputInterval = 0.25;
    ASSERT_TRUE(makeCase(timed, {}, made, why)) << why;
    EXPECT_EQ(made.steps.back().name, "buoyantBoussinesqPimpleFoam");
    EXPECT_TRUE(has(made.files["system/fvSolution"], "p_rghFinal { $p_rgh; relTol 0; }"));
    EXPECT_TRUE(has(made.files["system/fvSolution"], "\"(U|UFinal|T|TFinal)\""));

    // what it cannot be
    bad = model;
    bad.heat = false;
    bad.heatedWalls.clear();
    bad.domain.patches[0] = bad.domain.patches[1] = 0;
    EXPECT_FALSE(makeCase(bad, {}, made, why));
    EXPECT_TRUE(has(why, "only where its heat is followed")) << why;
    bad = model;
    bad.gravity = {0.0, 0.0, 0.0};
    EXPECT_FALSE(makeCase(bad, {}, made, why));
    EXPECT_TRUE(has(why, "without gravity")) << why;

    // an inlet held at a pressure: the whole pressure of what comes in,
    // over the surroundings' there -- and at none over, drawn in by the
    // fluid's warmth alone
    Model drawn = model;
    drawn.inlets[0].by = InletBy::Pressure;
    drawn.inlets[0].pressure = 100.0;
    ASSERT_TRUE(makeCase(drawn, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["0/p_rgh"],
                    "inlet0 { type exprMixed; fractionExpr \"1\"; gradientExpr \"0\"; "
                    "valueExpr \"0.1 + (1 - rhok)*gh - 0.5*neg(phi)*magSqr(U)\"; "
                    "value uniform 0.1; }"))
        << made.files["0/p_rgh"];
    EXPECT_TRUE(has(made.files["0/U"], "inlet0 { type pressureInletVelocity;"));

    // where all that has a temperature has the same one the fluid ends
    // even, and the temperature's residual is of nothing
    Model even = model;
    even.heatedWalls[0].temperature = even.inlets[0].temperature;
    EXPECT_EQ(residualMarks(even).fields, (std::vector<std::string> {"U", "p_rgh"}));
    even.heatedWalls[0].by = HeatBy::Flux;
    EXPECT_EQ(residualMarks(even).fields, (std::vector<std::string> {"U", "p_rgh", "T"}));
}

TEST(OpenFoamCase, facesTheFluidSlidesAlong)
{
    Model model = ductModel();
    // none: no patch of them, and no line in the fields
    EXPECT_FALSE(anySlide(model));
    EXPECT_EQ(slidePatch(model), 3);
    Case made;
    std::string why;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_FALSE(made.files.contains("constant/triSurface/slide.stl"));
    EXPECT_FALSE(has(made.files["0/U"], "slide"));

    // two triangles of the wall's eight
    model.domain.patches[0] = model.domain.patches[1] = slidePatch(model);
    EXPECT_TRUE(anySlide(model));
    EXPECT_NE(signature(model), signature(ductModel()));
    for (Analysis analysis : {Analysis::Steady, Analysis::Unsteady}) {
        model.analysis = analysis;
        ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
        ASSERT_TRUE(made.files.contains("constant/triSurface/slide.stl"));
        const std::string& snappy = made.files["system/snappyHexMeshDict"];
        EXPECT_TRUE(has(snappy, "slide { type triSurfaceMesh; file \"slide.stl\"; }"));
        // a plain patch: one of the mesher's symmetry type is not drawn
        // onto its surface
        EXPECT_TRUE(has(snappy, "slide { level (0 0); patchInfo { type patch; } }"));
        EXPECT_TRUE(has(snappy, "wall { level (0 0); patchInfo { type wall; } }"));
        EXPECT_TRUE(has(made.files["0/U"], "slide { type slip; }"));
        EXPECT_TRUE(has(made.files["0/p"], "slide { type zeroGradient; }"));
        // its pressure is drawn with the rest
        EXPECT_TRUE(has(made.files["system/controlDict"], "slide { type patch; patches (slide);"));
    }
    // the patch's line comes before the walls' catch-all
    const std::string& velocity = made.files["0/U"];
    EXPECT_LT(velocity.find("slide { type slip; }"), velocity.find("\".*\" { type noSlip; }"));
    model.analysis = Analysis::Steady;
    model.turbulence = Turbulence::KOmegaSST;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["0/k"], "slide { type zeroGradient; }"));
    EXPECT_TRUE(has(made.files["0/omega"], "slide { type zeroGradient; }"));
    EXPECT_TRUE(has(made.files["0/nut"], "slide { type calculated; value uniform 0; }"));
}

TEST(OpenFoamCase, cellsCoarseFarFromTheWalls)
{
    // the duct, its far cells four times its resolution: the background
    // mesh of those, the walls cut down to the resolution two levels on,
    // the openings and what the fluid slides along left coarse
    Model model = ductModel();
    Case made;
    std::string why;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    const std::array<long, 3> fine = made.cells;
    EXPECT_TRUE(has(made.files["system/snappyHexMeshDict"],
                    "wall { level (0 0); patchInfo { type wall; } }"));
    model.farResolution = 4.0 * model.resolution;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    // 100 x 10 x 10 mm at 4 mm: whole cells across the box, and three more
    EXPECT_EQ(made.cells, (std::array<long, 3> {25 + 3, 3 + 3, 3 + 3}));
    EXPECT_LT(made.cells[0], fine[0]);
    const std::string& snappy = made.files["system/snappyHexMeshDict"];
    EXPECT_TRUE(has(snappy, "wall { level (2 2); patchInfo { type wall; } }")) << snappy;
    EXPECT_TRUE(has(snappy, "inlet0 { level (0 0); patchInfo { type patch; } }"));
    // each level a few cells thick before the next
    EXPECT_TRUE(has(snappy, "nCellsBetweenLevels 3;"));
    // as fine as the walls is no refinement at all
    model.farResolution = model.resolution;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_EQ(made.cells, fine);
}

TEST(OpenFoamCase, anInletByItsFlowRateOrItsPressure)
{
    // by its flow rate: the solver holds what comes in, whatever area the
    // mesh gives the face
    Model model = ductModel();
    model.inlets[0].by = InletBy::FlowRate;
    model.inlets[0].flowRate = 1.0e-5;
    Case made;
    std::string why;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["0/U"],
                    "inlet0 { type flowRateInletVelocity; volumetricFlowRate 1e-05; "
                    "extrapolateProfile false; value uniform (0 0 0); }"))
        << made.files["0/U"];
    EXPECT_TRUE(has(made.files["0/p"], "inlet0 { type zeroGradient; }"));

    // by its pressure: the total pressure there over the density, the speed
    // what the flow lets in
    model.inlets[0].by = InletBy::Pressure;
    model.inlets[0].pressure = 500.0;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["0/p"], "inlet0 { type totalPressure; p0 uniform 0.5; value "
                                       "uniform 0.5; }"))
        << made.files["0/p"];
    EXPECT_TRUE(has(made.files["0/U"],
                    "inlet0 { type pressureInletVelocity; value uniform (0 0 0); }"));
    // its U swings where a given speed's falls: held to a looser mark
    EXPECT_EQ(residualMarks(model).marks, (std::vector<double> {1.0e-6, 1.0e-7}));
    EXPECT_TRUE(has(made.files["system/fvSolution"], "residualControl { U 1e-06; p 1e-07; }"));
    // its eddies from the speed the solver finds there, not one given
    model.turbulence = Turbulence::KOmegaSST;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["0/k"], "inlet0 { type turbulentIntensityKineticEnergyInlet; "
                                       "intensity 0.05; value uniform "))
        << made.files["0/k"];
    // 7% of the width: the duct's inlet is 0.01 square, as wide as a round
    // face of its area
    const double width = 2.0 * std::sqrt(1.0e-4 / std::numbers::pi);
    char mixing[64];
    std::snprintf(mixing, sizeof(mixing), "mixingLength %.15g;", 0.07 * width);
    EXPECT_TRUE(has(made.files["0/omega"],
                    std::string("inlet0 { type turbulentMixingLengthFrequencyInlet; ") + mixing))
        << made.files["0/omega"];
}

TEST(OpenFoamCase, theResidualsASteadyFlowSettlesBy)
{
    // a laminar flow's: the fields and the marks the solver stops at, the
    // same its own dictionary holds
    Model model = ductModel();
    Residuals marks = residualMarks(model);
    EXPECT_EQ(marks.fields, (std::vector<std::string> {"U", "p"}));
    EXPECT_EQ(marks.marks, (std::vector<double> {1.0e-8, 1.0e-7}));
    Case made;
    std::string why;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["system/fvSolution"], "residualControl { U 1e-08; p 1e-07; }"));
    model.turbulence = Turbulence::KOmegaSST;
    marks = residualMarks(model);
    EXPECT_EQ(marks.fields, (std::vector<std::string> {"U", "p", "k", "omega"}));
    EXPECT_EQ(marks.marks, (std::vector<double> {1.0e-6, 1.0e-5, 1.0e-6, 1.0e-6}));
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["system/fvSolution"],
                    "residualControl { U 1e-06; p 1e-05; k 1e-06; omega 1e-06; }"));
    // a flow through time stops at its end, not by these
    model.analysis = Analysis::Unsteady;
    EXPECT_TRUE(residualMarks(model).fields.empty());

    // the log, a step at a time: each field's first initial residual of the
    // step, a vector's the largest of its parts
    const std::string log =
        "Starting time loop\n\n"
        "Time = 1\n\n"
        "smoothSolver:  Solving for Ux, Initial residual = 1, Final residual = 0.03, No "
        "Iterations 2\n"
        "smoothSolver:  Solving for Uy, Initial residual = 0.5, Final residual = 0.01, No "
        "Iterations 2\n"
        "smoothSolver:  Solving for Uz, Initial residual = 0.25, Final residual = 0.01, No "
        "Iterations 2\n"
        "GAMG:  Solving for p, Initial residual = 0.75, Final residual = 0.03, No Iterations 4\n"
        "GAMG:  Solving for p, Initial residual = 0.125, Final residual = 0.006, No Iterations "
        "3\n"
        "time step continuity errors : sum local = 1e-05, global = 1e-20, cumulative = 1e-20\n"
        "ExecutionTime = 0.1 s  ClockTime = 0 s\n\n"
        "Time = 2\n\n"
        "smoothSolver:  Solving for Ux, Initial residual = 0.0625, Final residual = 0.003, No "
        "Iterations 2\n"
        "smoothSolver:  Solving for Uy, Initial residual = 0.125, Final residual = 0.003, No "
        "Iterations 2\n"
        "GAMG:  Solving for p, Initial residual = 3.5e-05, Final residual = 1e-06, No Iterations "
        "4\n"
        "ExecutionTime = 0.2 s  ClockTime = 0 s\n\n"
        "Time = 3\n\n"
        "smoothSolver:  Solving for Ux, Initial residual = 0.01, Final res";
    const std::vector<std::string> fields {"U", "p"};
    std::vector<std::vector<double>> rows;
    // a step is taken when the next starts: the third is not whole yet
    const std::size_t used = readResiduals(log, fields, rows);
    ASSERT_EQ(rows.size(), 2U);
    EXPECT_EQ(rows[0], (std::vector<double> {1.0, 1.0, 0.75}));
    EXPECT_EQ(rows[1], (std::vector<double> {2.0, 0.125, 3.5e-05}));
    EXPECT_EQ(log.substr(used, 8), "Time = 3");
    // the rest, when the solver has written it, from where the last stopped
    const std::string rest = log.substr(used)
        + "idual = 0.0005, No Iterations 2\n"
          "GAMG:  Solving for p, Initial residual = 2e-05, Final residual = 1e-06, No "
          "Iterations 4\n\n"
          "SIMPLE solution converged in 3 iterations\n\n"
          "End\n";
    rows.clear();
    EXPECT_EQ(readResiduals(rest, fields, rows), rest.size());
    ASSERT_EQ(rows.size(), 1U);
    EXPECT_EQ(rows[0], (std::vector<double> {3.0, 0.01, 2e-05}));
    // a field the step does not solve is NaN; one not asked for is left out
    rows.clear();
    readResiduals("Time = 4\n\nDILUPBiCGStab:  Solving for k, Initial residual = 0.5, Final "
                  "residual = 0.01, No Iterations 1\nEnd\n",
                  {"U", "p", "k"},
                  rows);
    ASSERT_EQ(rows.size(), 1U);
    EXPECT_TRUE(std::isnan(rows[0][1]));
    EXPECT_EQ(rows[0][3], 0.5);
}

TEST(OpenFoamCase, filesOfATurbulentFlow)
{
    Model model = ductModel();
    Case made;
    std::string why;
    // a laminar flow has none of it
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_FALSE(made.files.contains("0/k"));
    EXPECT_FALSE(has(made.files["system/controlDict"], "yPlus"));
    EXPECT_TRUE(has(made.files["constant/turbulenceProperties"], "simulationType laminar;"));

    model.turbulence = Turbulence::KOmegaSST;
    // the eddies that come in are sized by the inlet's part of the fluid's
    // space, 0.01 x 0.01: as wide as a round face of that area
    Model none = model;
    none.domain.patches.assign(none.domain.triangles.size(), 0);
    none.domain.patches[10] = none.domain.patches[11] = 2;
    EXPECT_FALSE(makeCase(none, {}, made, why));
    EXPECT_TRUE(has(why, "Inlet"));
    model.inlets[0].speed = 2.0;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    for (const char* name : {"0/U", "0/p", "0/k", "0/omega", "0/nut"}) {
        EXPECT_TRUE(made.files.contains(name)) << name;
    }
    EXPECT_TRUE(has(made.files["constant/turbulenceProperties"], "RASModel kOmegaSST;"));
    // stirred a twentieth of its speed: k = 1.5 (0.05 x 2)^2
    EXPECT_TRUE(has(made.files["0/k"], "inlet0 { type fixedValue; value uniform 0.015; }"));
    EXPECT_TRUE(has(made.files["0/k"], "internalField uniform 0.015;"));
    EXPECT_TRUE(has(made.files["0/k"], "outlet0 { type inletOutlet; inletValue uniform 0.015;"));
    EXPECT_TRUE(has(made.files["0/k"], "kqRWallFunction"));
    // in eddies 7% of the width across: omega = sqrt(k) / (0.09^0.25 0.07 w)
    const double width = std::sqrt(4.0 * 1.0e-4 / std::numbers::pi);
    const double rate = std::sqrt(0.015) / (std::pow(0.09, 0.25) * 0.07 * width);
    const auto at = made.files["0/omega"].find("inlet0 { type fixedValue; value uniform ");
    ASSERT_NE(at, std::string::npos);
    EXPECT_NEAR(std::stod(made.files["0/omega"].substr(at + 40)), rate, 1e-4 * rate);
    EXPECT_TRUE(has(made.files["0/omega"], "omegaWallFunction"));
    EXPECT_TRUE(has(made.files["0/nut"], "nutkWallFunction"));
    EXPECT_TRUE(has(made.files["system/fvSchemes"], "div(phi,omega)"));
    EXPECT_TRUE(has(made.files["system/fvSchemes"], "wallDist"));
    EXPECT_TRUE(has(made.files["system/fvSolution"], "\"(U|k|omega)\""));
    EXPECT_TRUE(has(made.files["system/controlDict"], "type yPlus;"));
}

TEST(OpenFoamCase, layersOfCellsAtTheWalls)
{
    Model model = ductModel();
    model.turbulence = Turbulence::KOmegaSST;
    model.inlets[0].speed = 3.0;
    model.inlets[0].material = {1000.0, 1.0e-3};
    Case made;
    std::string why;
    // not asked for: the mesher lays none, and holds the cells it makes to
    // what it always did
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    const std::string plain = made.files["system/snappyHexMeshDict"];
    EXPECT_TRUE(has(plain, "addLayers false;"));
    EXPECT_TRUE(has(plain, "minTwist 0.02;"));
    EXPECT_EQ(wallLayers(model, 0.001).count, 0);

    // asked for: the first a third of a wall unit thick, the wall unit
    // from the friction Haaland's factor gives the inlet's Reynolds number,
    // each 1.3 times the one before, as many as reach half a cell
    model.wallLayers = true;
    const double width = std::sqrt(4.0 * 1.0e-4 / std::numbers::pi);
    const double reynolds = 1000.0 * 3.0 * width / 1.0e-3;
    const double factor = std::pow(-1.8 * std::log10(6.9 / reynolds), -2.0);
    const double friction = 3.0 * std::sqrt(factor / 8.0);
    const double first = 0.3 * 1.0e-6 / friction;
    const WallLayers layers = wallLayers(model, 0.001);
    EXPECT_NEAR(layers.first, first, 1e-6 * first);
    const auto reach = [&](int count) { return first * (std::pow(1.3, count) - 1.0) / 0.3; };
    EXPECT_GE(reach(layers.count), 0.5e-3);
    EXPECT_LT(reach(layers.count - 1), 0.5e-3);
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    const std::string snappy = made.files["system/snappyHexMeshDict"];
    EXPECT_TRUE(has(snappy, "addLayers true;"));
    EXPECT_TRUE(has(snappy, "relativeSizes false;"));
    EXPECT_TRUE(has(snappy, "wall { nSurfaceLayers " + std::to_string(layers.count) + "; }"));
    EXPECT_TRUE(has(snappy, "expansionRatio 1.3;"));
    const auto at = snappy.find("firstLayerThickness ");
    ASSERT_NE(at, std::string::npos);
    EXPECT_NEAR(std::stod(snappy.substr(at + 20)), first, 1e-6 * first);
    // a layer that thin under a cell is a face a twisted cell's quality
    // check refuses: measured, a pipe at Reynolds 100000 took a fifth of
    // the layers asked under 0.02
    EXPECT_TRUE(has(snappy, "minTwist 0.001;"));
    // the wall a force is asked of is a wall too
    model.walls.push_back({"Floor", boxSurface({0.0, 0.0, -0.001}, {0.1, 0.01, 0.0}), {}, {}});
    Monitor drag {"Drag", MonitorKind::Force, {}};
    drag.wall = 0;
    drag.direction = {1.0, 0.0, 0.0};
    model.monitors.push_back(drag);
    model.domain.patches[0] = model.domain.patches[1] = forcedPatch(model, 0);
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["system/snappyHexMeshDict"],
                    "forced0 { nSurfaceLayers " + std::to_string(layers.count) + "; }"));

    // a laminar flow's wall is resolved as it is; a flow that comes in at
    // no speed has no wall unit to size them by
    model.turbulence = Turbulence::Laminar;
    EXPECT_EQ(wallLayers(model, 0.001).count, 0);
    model.turbulence = Turbulence::KOmegaSST;
    model.inlets[0].speed = 0.0;
    EXPECT_EQ(wallLayers(model, 0.001).count, 0);
}

TEST(OpenFoamCase, theWallUnitsReadBack)
{
    const std::string text = "# y+ ()\n# Time \tpatch \tmin \tmax \taverage\n"
                             "184 \tinlet0\t1 \t2 \t1.5\n"
                             "184 \twall\t1.45822689e+01\t1.23885348e+02\t8.43915792e+01\n";
    std::array<double, 3> units {};
    ASSERT_TRUE(readWallUnits(text, units));
    EXPECT_NEAR(units[0], 14.5822689, 1e-9);
    EXPECT_NEAR(units[1], 123.885348, 1e-9);
    EXPECT_NEAR(units[2], 84.3915792, 1e-9);
    // nothing of the wall, a row cut short, and no file
    std::array<double, 3> kept {1.0, 2.0, 3.0};
    EXPECT_FALSE(readWallUnits("184 \tinlet0\t1 \t2 \t1.5\n", kept));
    EXPECT_FALSE(readWallUnits("184 \twall\t14.5 \t123.8\n", kept));
    EXPECT_FALSE(readWallUnits("", kept));
    EXPECT_EQ(kept, (std::array<double, 3> {1.0, 2.0, 3.0}));
}

TEST(OpenFoamCase, theWallUnitsOfAWallInPieces)
{
    // a wall a force is asked of is a patch of its own: the wall units are
    // of all the wall, each piece counted by its area
    const std::string text = "# y+ ()\n# Time \tpatch \tmin \tmax \taverage\n"
                             "90 \twall\t1 \t2 \t1.5\n90 \tforced0\t1 \t2 \t1.5\n"
                             "184 \tinlet0\t1 \t2 \t1.5\n"
                             "184 \twall\t10 \t100 \t40\n"
                             "184 \tforced0\t5 \t60 \t20\n";
    std::array<double, 3> units {};
    ASSERT_TRUE(readWallUnits(text, {{"wall", 3.0}, {"forced0", 1.0}}, units));
    EXPECT_NEAR(units[0], 5.0, 1e-12);
    EXPECT_NEAR(units[1], 100.0, 1e-12);
    EXPECT_NEAR(units[2], 35.0, 1e-12);
    // a piece the table has nothing of is left out
    ASSERT_TRUE(readWallUnits(text, {{"wall", 3.0}, {"forced1", 1.0}}, units));
    EXPECT_NEAR(units[2], 40.0, 1e-12);
    std::array<double, 3> kept {1.0, 2.0, 3.0};
    EXPECT_FALSE(readWallUnits(text, {{"forced1", 1.0}}, kept));
    EXPECT_EQ(kept, (std::array<double, 3> {1.0, 2.0, 3.0}));
}

TEST(OpenFoamCase, theForceOnAPartOfAFilledSpace)
{
    Model model = ductModel();
    model.walls.push_back({"Duct", boxSurface({0.0, 0.0, -0.001}, {0.1, 0.01, 0.0}), {}, {}});
    model.walls.push_back({"Lid", boxSurface({0.0, 0.0, 0.01}, {0.1, 0.01, 0.011}), {}, {}});
    EXPECT_TRUE(forcedWalls(model).empty());
    Monitor drag {"Drag", MonitorKind::Force, {}};
    drag.wall = 1;
    drag.direction = {1.0, 0.0, 0.0};
    Monitor lift = drag;
    lift.source = "Lift";
    lift.direction = {0.0, 0.0, 1.0};
    Monitor other = drag;
    other.source = "Other";
    other.wall = 0;
    // between the pressures: the monitors keep their order
    model.monitors.insert(model.monitors.begin() + 1, drag);
    model.monitors.push_back(lift);
    model.monitors.push_back(other);
    // the walls a force is asked of, each once, as first asked
    EXPECT_EQ(forcedWalls(model), (std::vector<int> {1, 0}));
    // their patches follow the one the fluid slides along
    EXPECT_EQ(forcedPatch(model, 0), slidePatch(model) + 1);
    EXPECT_EQ(forcedPatch(model, 1), slidePatch(model) + 2);
    // the space's floor (z 0) is the duct's, its roof the lid's
    model.domain.patches[0] = model.domain.patches[1] = forcedPatch(model, 1);
    model.domain.patches[2] = model.domain.patches[3] = forcedPatch(model, 0);
    Case made;
    std::string why;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_EQ(made.forces, (std::vector<std::string> {"force0", "force1"}));
    for (const char* name : {"wall", "forced0", "forced1", "inlet0", "outlet0"}) {
        EXPECT_TRUE(made.files.contains(std::string("constant/triSurface/") + name + ".stl"))
            << name;
    }
    // each a wall the mesher draws onto, and the fluid holds to
    const std::string& snappy = made.files["system/snappyHexMeshDict"];
    EXPECT_TRUE(has(snappy, "forced0 { level (0 0); patchInfo { type wall; } }"));
    EXPECT_TRUE(has(snappy, "forced1 { level (0 0); patchInfo { type wall; } }"));
    EXPECT_TRUE(has(snappy, "inlet0 { level (0 0); patchInfo { type patch; } }"));
    EXPECT_TRUE(has(made.files["0/U"], "\".*\" { type noSlip; }"));
    const std::string& control = made.files["system/controlDict"];
    // the force at every step, in newtons: the solver's pressure is over
    // the density
    EXPECT_TRUE(has(control,
                    "    force0\n    {\n        type forces;\n        libs (forces);\n"
                    "        writeControl timeStep;\n        writeInterval 1;\n"
                    "        patches (forced0);\n        rho rhoInf;\n        rhoInf 1000;\n"
                    "        CofR (0 0 0);\n        log no;\n    }\n"));
    EXPECT_TRUE(has(control, "        patches (forced1);\n"));
    EXPECT_FALSE(has(control, "force2"));
    // A torque is asked of a wall as a force is (sec 14.35), and a moving
    // face that is of the wall is summed with the wall's own patch
    Model turned = model;
    turned.monitors.back().kind = MonitorKind::Torque;
    EXPECT_EQ(forcedWalls(turned), (std::vector<int> {1, 0}));
    MovingWall face;
    face.source = "Face";
    face.velocity = {0.1, 0.0, 0.0};
    face.wall = 0;
    turned.movingWalls.push_back(face);
    // the duct's sides (y 0, y 0.01) the moving face's
    turned.domain.patches[4] = turned.domain.patches[5] = movingPatch(turned, 0);
    Case summed;
    ASSERT_TRUE(makeCase(turned, {}, summed, why)) << why;
    EXPECT_TRUE(has(summed.files["system/controlDict"], "        patches (forced0);\n"));
    EXPECT_TRUE(has(summed.files["system/controlDict"], "        patches (forced1 moving0);\n"))
        << summed.files["system/controlDict"];
    // a wall the fluid touches by its moving face alone has no patch of
    // its own, and its force is over that face
    turned.domain.patches[0] = turned.domain.patches[1] = movingPatch(turned, 0);
    ASSERT_TRUE(makeCase(turned, {}, summed, why)) << why;
    EXPECT_TRUE(has(summed.files["system/controlDict"], "        patches (moving0);\n"))
        << summed.files["system/controlDict"];
    EXPECT_EQ(summed.files.count("constant/triSurface/forced1.stl"), 0U);
    EXPECT_FALSE(has(summed.files["system/snappyHexMeshDict"], "forced1"));
    EXPECT_EQ(skinPatches(turned),
              (std::vector<std::string> {"wall", "inlet0", "outlet0", "forced0", "moving0"}));
    EXPECT_EQ(summed.forces, (std::vector<std::string> {"force0", "force1"}));
    // with no moving face of it, a wall the fluid touches nothing of is refused
    turned.movingWalls[0].wall = -1;
    EXPECT_FALSE(makeCase(turned, {}, summed, why));
    EXPECT_TRUE(has(why, "touches nothing of the part a force is asked on")) << why;

    // of a fluid whose warmth changes its weight, by its pressure over
    // the still surroundings' (sec 14.33)
    Model warm = model;
    warm.heat = warm.buoyancy = true;
    warm.inlets[0].material.conductivity = 0.5;
    warm.inlets[0].material.specificHeat = 4000.0;
    warm.inlets[0].material.expansion = 2.5e-4;
    Case warmed;
    ASSERT_TRUE(makeCase(warm, {}, warmed, why)) << why;
    EXPECT_TRUE(has(warmed.files["system/controlDict"],
                    "        CofR (0 0 0);\n        log no;\n        p pOver;\n    }\n"));
    // its pressure drawn with the rest, and no opening's tables of it
    EXPECT_TRUE(has(control, "forced0 { type patch; patches (forced0); interpolate true; }"));
    EXPECT_FALSE(has(control, "forced0P"));
    EXPECT_FALSE(has(control, "forced0Q"));
    // the pressure's points are the pressure monitors' alone
    EXPECT_TRUE(has(control, "probeLocations ( (0.04 0.005 0.005) (0.09 0.005 0.005) );"));
    // what each piece of the wall is of it
    ASSERT_EQ(made.wallAreas.size(), 3U);
    EXPECT_NEAR(made.wallAreas["wall"], 0.002, 1e-12);
    EXPECT_NEAR(made.wallAreas["forced0"], 0.001, 1e-12);
    EXPECT_NEAR(made.wallAreas["forced1"], 0.001, 1e-12);
    // the faces the pressure is drawn on, in the case's order: the backend
    // reads back the same
    EXPECT_EQ(skinPatches(model),
              (std::vector<std::string> {"wall", "inlet0", "outlet0", "forced0", "forced1"}));
    // with every wall one a force is asked of there is no plain wall to
    // draw: OpenFOAM would take its name for the group of all the walls,
    // and draw those twice
    {
        Model forcedOnly = model;
        for (auto& patch : forcedOnly.domain.patches) {
            if (patch == 0) {
                patch = forcedPatch(forcedOnly, 0);
            }
        }
        EXPECT_EQ(skinPatches(forcedOnly),
                  (std::vector<std::string> {"inlet0", "outlet0", "forced0", "forced1"}));
        Case alone;
        ASSERT_TRUE(makeCase(forcedOnly, {}, alone, why)) << why;
        EXPECT_FALSE(has(alone.files["system/controlDict"], "patches (wall)"));
        EXPECT_TRUE(has(alone.files["system/controlDict"],
                        "forced0 { type patch; patches (forced0); interpolate true; }"));
    }

    // a part the fluid touches nothing of
    model.domain.patches[0] = model.domain.patches[1] = 0;
    EXPECT_FALSE(makeCase(model, {}, made, why));
    EXPECT_TRUE(has(why, "touches nothing of"));
    EXPECT_TRUE(has(why, "Other"));

    // with none asked, the case is as it was
    ASSERT_TRUE(makeCase(ductModel(), {}, made, why)) << why;
    EXPECT_TRUE(made.forces.empty());
    EXPECT_FALSE(has(made.files["system/controlDict"], "type forces;"));
    EXPECT_EQ(made.wallAreas.size(), 1U);

    // under a free surface it is not reported yet
    Model dam = damModel();
    Monitor push {"Push", MonitorKind::Force, {}};
    push.wall = 0;
    push.direction = {0.0, 0.0, -1.0};
    dam.monitors.push_back(push);
    EXPECT_FALSE(makeCase(dam, {}, made, why));
    EXPECT_TRUE(has(why, "force"));
}

TEST(OpenFoamCase, theForcesReadBack)
{
    // as the solver writes them: the time, the force, and what of it is
    // the pressure's and the friction's
    const std::string text =
        "# Force\n# CofR                : (0 0 0)\n#\n"
        "# Time            \ttotal_x         \ttotal_y         \ttotal_z         "
        "\tpressure_x      \tpressure_y      \tpressure_z      "
        "\tviscous_x       \tviscous_y       \tviscous_z       \n"
        "1               \t3.0e-01\t-4.0e-01\t1.2e+00\t1e-01\t0\t1\t2e-01\t-4e-01\t2e-01\n"
        "2               \t6.0e-01\t-8.0e-01\t2.4e+00\t1e-01\t0\t1\t2e-01\t-4e-01\t2e-01\n";
    const auto rows = readTable(text);
    ASSERT_EQ(rows.size(), 2U);
    EXPECT_NEAR(forceAlong(rows[0], {1.0, 0.0, 0.0}), 0.3, 1e-12);
    EXPECT_NEAR(forceAlong(rows[1], {0.0, 0.6, 0.8}), -0.48 + 1.92, 1e-12);
    // a row cut short
    EXPECT_TRUE(std::isnan(forceAlong({1.0, 0.3, -0.4}, {1.0, 0.0, 0.0})));

    // The torque about a line (sec 14.35): the moment table's row is about
    // the origin. A force of 2 N along y at (3, 0, 0) m: 6 N m about z
    // through the origin, and none about z through where it pushes
    const std::vector<double> force {1.0, 0.0, 2.0, 0.0};
    const std::vector<double> moment {1.0, 0.0, 0.0, 6.0};
    EXPECT_NEAR(torqueAbout(force, moment, {0.0, 0.0, 0.0}, {0.0, 0.0, 1.0}), 6.0, 1e-12);
    EXPECT_NEAR(torqueAbout(force, moment, {3.0, 0.0, 0.0}, {0.0, 0.0, 1.0}), 0.0, 1e-12);
    EXPECT_NEAR(torqueAbout(force, moment, {1.0, 5.0, 7.0}, {0.0, 0.0, 1.0}), 4.0, 1e-12);
    EXPECT_NEAR(torqueAbout(force, moment, {1.0, 5.0, 7.0}, {0.0, 0.0, -1.0}), -4.0, 1e-12);
    // about x through (0, 0, 7): the force along y, 7 m under it, turns
    // about x by -7 x 2 less than about the origin
    EXPECT_NEAR(torqueAbout(force, moment, {0.0, 0.0, 7.0}, {1.0, 0.0, 0.0}), 14.0, 1e-12);
    EXPECT_TRUE(std::isnan(torqueAbout({1.0, 0.0}, moment, {0.0, 0.0, 0.0}, {0.0, 0.0, 1.0})));
}

TEST(OpenFoamCase, whatCannotBeASteadyFlow)
{
    Case made;
    std::string why;
    Model model = ductModel();
    model.domain = {};
    EXPECT_FALSE(makeCase(model, {}, made, why));
    EXPECT_TRUE(has(why, "space"));
    model = ductModel();
    model.inlets.clear();
    EXPECT_FALSE(makeCase(model, {}, made, why));
    EXPECT_TRUE(has(why, "inlet"));
    model = ductModel();
    model.outlets.clear();
    EXPECT_FALSE(makeCase(model, {}, made, why));
    EXPECT_TRUE(has(why, "outlet"));
    model = ductModel();
    model.monitors.push_back({"Height", MonitorKind::Height, {0.05, 0.005, 0.0}});
    EXPECT_FALSE(makeCase(model, {}, made, why));
    EXPECT_TRUE(has(why, "height"));
    model = ductModel();
    model.iterations = 0;
    EXPECT_FALSE(makeCase(model, {}, made, why));
}

TEST(OpenFoamCase, aSpaceStirredByATurningRegion)
{
    // the duct closed, and a round region across it turning about z (sec
    // 14.36): what sets the fluid moving, and whose the fluid is
    Model model = ductModel();
    model.inlets.clear();
    model.outlets.clear();
    model.domain.patches.assign(model.domain.triangles.size(), 0);
    Case plain;
    std::string why;
    EXPECT_FALSE(makeCase(model, {}, plain, why));
    TurningRegion region;
    region.source = "Swept";
    region.from = {0.05, 0.005, 0.0};
    region.to = {0.05, 0.005, 0.01};
    region.radius = 0.003;
    region.turning = -25.0;
    region.material = {1000.0, 1.0e-3};
    EXPECT_TRUE(inRegion(region, {0.052, 0.005, 0.005}));
    EXPECT_FALSE(inRegion(region, {0.055, 0.005, 0.005}));
    EXPECT_FALSE(inRegion(region, {0.052, 0.005, 0.011}));
    const auto before = signature(model);
    model.turningRegions.push_back(region);
    EXPECT_NE(signature(model), before);
    Material liquid;
    ASSERT_TRUE(liquidOf(model, liquid));
    EXPECT_EQ(liquid.viscosity, 1.0e-3);
    Case made;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    // the cells' faces fitted to its round face, what is inside a zone
    const std::string& mesher = made.files["system/snappyHexMeshDict"];
    EXPECT_TRUE(has(mesher,
                    "turning0 { type searchableCylinder; point1 (0.05 0.005 0); point2 "
                    "(0.05 0.005 0.01); radius 0.003; }"))
        << mesher;
    EXPECT_TRUE(has(mesher,
                    "turning0 { level (0 0); faceZone turning0; cellZone turning0; "
                    "cellZoneInside inside; }"))
        << mesher;
    // the zone followed as one turning with it sees it; the walls in it
    // turn with it, none named as standing still
    const std::string& frame = made.files["constant/MRFProperties"];
    EXPECT_TRUE(has(frame, "cellZone turning0;")) << frame;
    EXPECT_TRUE(has(frame, "nonRotatingPatches ();"));
    EXPECT_TRUE(has(frame, "origin (0.05 0.005 0);"));
    EXPECT_TRUE(has(frame, "axis (0 0 1);"));
    EXPECT_TRUE(has(frame, "omega -25;"));
    EXPECT_TRUE(has(made.files["0/U"], "\".*\" { type noSlip; }"));
    EXPECT_TRUE(has(made.files["system/fvSolution"], "pRefValue 0;"));
    // a model with none has no such file
    EXPECT_FALSE(plain.files.contains("constant/MRFProperties"));
    // through time the first step is by its rim's speed, 0.075 m/s
    model.analysis = Analysis::Unsteady;
    model.timeEnd = 1.0;
    model.outputInterval = 0.1;
    {
        // with one cell between the region's rim and the duct's walls the
        // turning cells cannot slide past the still ones (sec 14.53); a
        // steady flow, whose cells stand, takes it
        Model tight = model;
        tight.turningRegions.front().radius = 0.004;
        EXPECT_FALSE(makeCase(tight, {}, made, why));
        EXPECT_TRUE(has(why, "less than two cells lie between a turning region's rim")) << why;
        EXPECT_TRUE(has(why, "the cells 1 mm")) << why;
        EXPECT_TRUE(has(why, "Swept")) << why;
        tight.analysis = Analysis::Steady;
        EXPECT_TRUE(makeCase(tight, {}, made, why)) << why;
    }
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["system/controlDict"], "deltaT 0.00266666666666667;"))
        << made.files["system/controlDict"];
    // and the zone's cells turn (sec 14.44): no frame to see them from,
    // the round face two patches the fluid passes between as they slide
    EXPECT_FALSE(made.files.contains("constant/MRFProperties"));
    EXPECT_TRUE(has(made.files["system/snappyHexMeshDict"],
                    "turning0 { level (0 0); faceType boundary; faceZone turning0; "
                    "cellZone turning0; cellZoneInside inside; }"))
        << made.files["system/snappyHexMeshDict"];
    const std::string& joined = made.files["system/createPatchDict"];
    EXPECT_TRUE(has(joined,
                    "{ name turning0In; patchInfo { type cyclicAMI; matchTolerance 0.0001; "
                    "neighbourPatch turning0Out; transform noOrdering; } constructFrom "
                    "patches; patches (turning0); }"))
        << joined;
    EXPECT_TRUE(has(joined, "neighbourPatch turning0In; transform noOrdering; } constructFrom "
                            "patches; patches (turning0_slave); }"))
        << joined;
    ASSERT_GE(made.steps.size(), 5U);
    EXPECT_EQ(made.steps[1].name, "snappyHexMesh");
    EXPECT_EQ(made.steps[3].command, "createPatch -overwrite");
    EXPECT_TRUE(has(made.steps.back().command, "pimpleFoam"));
    const std::string& motion = made.files["constant/dynamicMeshDict"];
    EXPECT_TRUE(has(motion, "dynamicFvMesh dynamicMotionSolverFvMesh;")) << motion;
    EXPECT_TRUE(has(motion, "solver multiSolidBodyMotionSolver;")) << motion;
    EXPECT_TRUE(has(motion,
                    "turning0 { solidBodyMotionFunction rotatingMotion; rotatingMotionCoeffs "
                    "{ origin (0.05 0.005 0); axis (0 0 1); omega -25; } }"))
        << motion;
    // the walls carry the fluid as their cells move, the still ones not
    // at all; the two patches pass every field on
    EXPECT_TRUE(has(made.files["0/U"],
                    "\".*\" { type movingWallVelocity; value uniform (0 0 0); }"));
    for (const char* field : {"0/U", "0/p"}) {
        EXPECT_TRUE(has(made.files[field], "turning0In { type cyclicAMI; value $internalField; }"))
            << field;
        EXPECT_TRUE(has(made.files[field], "turning0Out { type cyclicAMI; value $internalField; }"))
            << field;
    }
    // the fluxes are set right for the cells as moved, at each step
    EXPECT_TRUE(has(made.files["system/fvSolution"], "correctPhi yes;"));
    // each step gone over twice: the flow's and the pressure's part agree
    // across the turning cells' rim only then (sec 14.47)
    EXPECT_TRUE(has(made.files["system/fvSolution"], "nOuterCorrectors 2;"));
    EXPECT_TRUE(has(made.files["system/fvSolution"], "\"pcorr.*\" {"));
    // neither patch is one the fluid touches a wall by
    EXPECT_FALSE(has(made.files["system/controlDict"], "patches (turning0"));
    EXPECT_FALSE(made.files.contains("system/topoSetDict"));
    // A shaft's face that turns with the region and goes on out of it:
    // its faces on the turning cells a patch of their own, going as their
    // cells do; those on the still cells turned as before
    {
        Model shafted = model;
        MovingWall shaft;
        shaft.source = "Shaft";
        shaft.turns = true;
        shaft.axis = {0.0, 0.0, 1.0};
        shaft.centre = {0.05, 0.005, 0.0};
        shaft.turning = -25.0;
        shaft.material = {1000.0, 1.0e-3};
        shaft.wall = 0;
        shafted.movingWalls.push_back(shaft);
        shafted.walls.push_back(
            {"Duct", boxSurface({0.0, 0.0, -0.001}, {0.1, 0.01, 0.0}), {}, {}});
        Monitor twist {"Twist", MonitorKind::Force, {}};
        twist.wall = 0;
        twist.direction = {1.0, 0.0, 0.0};
        shafted.monitors.push_back(twist);
        shafted.domain.patches[0] = shafted.domain.patches[1] = movingPatch(shafted, 0);
        Case split;
        ASSERT_TRUE(makeCase(shafted, {}, split, why)) << why;
        const std::string& sets = split.files["system/topoSetDict"];
        EXPECT_TRUE(has(sets, "{ name turned; type cellSet; action new; source zoneToCell; "
                              "zone turning0; }"))
            << sets;
        EXPECT_TRUE(has(sets, "{ name moving0Turned; type faceSet; action new; source "
                              "patchToFace; patch moving0; }"));
        EXPECT_TRUE(has(sets, "{ name moving0Turned; type faceSet; action subset; source "
                              "cellToFace; set turned; option all; }"));
        EXPECT_TRUE(has(split.files["system/turnedPatchDict"],
                        "{ name moving0Turned; patchInfo { type wall; } constructFrom set; "
                        "set moving0Turned; }"));
        ASSERT_GE(split.steps.size(), 7U);
        EXPECT_EQ(split.steps[4].command, "topoSet");
        EXPECT_EQ(split.steps[5].command, "createPatch -overwrite -dict system/turnedPatchDict");
        EXPECT_TRUE(has(split.files["0/U"], "moving0 { type rotatingWallVelocity;"));
        EXPECT_TRUE(has(split.files["0/U"],
                        "moving0Turned { type movingWallVelocity; value uniform (0 0 0); }"));
        const std::string& control = split.files["system/controlDict"];
        EXPECT_TRUE(has(control, "moving0 { type patch; patches (\"moving0(Turned)?\"); "
                                 "interpolate true; }"))
            << control;
        EXPECT_TRUE(has(control, "\"moving0(Turned)?\");\n        rho rhoInf;")) << control;
        // a steady flow's is one patch
        shafted.analysis = Analysis::Steady;
        ASSERT_TRUE(makeCase(shafted, {}, split, why)) << why;
        EXPECT_FALSE(split.files.contains("system/topoSetDict"));
        EXPECT_FALSE(has(split.files["0/U"], "Turned"));
        EXPECT_TRUE(has(split.files["system/controlDict"], "patches (moving0);"));
    }
    // with the fluid's heat the temperature passes too
    model.heat = true;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["0/T"], "turning0In { type cyclicAMI; value $internalField; }"));
    model.heat = false;
    model.analysis = Analysis::Steady;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_FALSE(made.files.contains("constant/dynamicMeshDict"));
    EXPECT_FALSE(made.files.contains("system/createPatchDict"));

    // what it cannot be
    Model still = model;
    still.turningRegions[0].turning = 0.0;
    EXPECT_FALSE(makeCase(still, {}, made, why));
    EXPECT_TRUE(has(why, "turns, one way or the other")) << why;
    Model flat = model;
    flat.turningRegions[0].to = flat.turningRegions[0].from;
    EXPECT_FALSE(makeCase(flat, {}, made, why));
    EXPECT_TRUE(has(why, "has no size")) << why;
    // the fluid's heat is carried in it, by the flow as the region sees
    // it; not where the warmth changes the fluid's weight, nor with eddies
    Model warm = model;
    warm.heat = true;
    ASSERT_TRUE(makeCase(warm, {}, made, why)) << why;
    EXPECT_TRUE(made.files.contains("constant/MRFProperties"));
    EXPECT_TRUE(has(made.files["system/controlDict"], "type scalarTransport;"));
    EXPECT_TRUE(has(made.steps.back().command, "simpleFoam"));
    EXPECT_FALSE(has(made.steps.back().command, "buoyant"));
    warm.buoyancy = true;
    EXPECT_FALSE(makeCase(warm, {}, made, why));
    EXPECT_TRUE(has(why, "a turning region is not run yet")) << why;
    warm.buoyancy = false;
    warm.turbulence = Turbulence::KOmegaSST;
    EXPECT_FALSE(makeCase(warm, {}, made, why));
    EXPECT_TRUE(has(why, "a turning region is not run yet")) << why;
    // a wall's moving face in it: the walls in the region turn with it
    Model both = model;
    MovingWall lid;
    lid.source = "Lid";
    lid.velocity = {0.1, 0.0, 0.0};
    lid.material = {1000.0, 1.0e-3};
    lid.surface.points = {{0.049, 0.004, 0.01}, {0.051, 0.004, 0.01}, {0.05, 0.006, 0.01}};
    lid.surface.triangles = {{0, 1, 2}};
    both.movingWalls.push_back(lid);
    both.domain.patches[2] = both.domain.patches[3] = movingPatch(both, 0);
    EXPECT_FALSE(makeCase(both, {}, made, why));
    EXPECT_TRUE(has(why, "in a turning region")) << why;
    // but for one that turns as the region does about the same line: a
    // shaft's face that goes on out of the region
    Model shaft = both;
    shaft.movingWalls[0].velocity = {0.0, 0.0, 0.0};
    shaft.movingWalls[0].turns = true;
    shaft.movingWalls[0].axis = {0.0, 0.0, -1.0};
    shaft.movingWalls[0].centre = {0.05, 0.005, 0.02};
    shaft.movingWalls[0].turning = 25.0;
    shaft.movingWalls[0].rim = 0.025;
    EXPECT_TRUE(makeCase(shaft, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["0/U"], "moving0 { type rotatingWallVelocity;"));
    shaft.movingWalls[0].turning = -25.0;
    EXPECT_FALSE(makeCase(shaft, {}, made, why));
    EXPECT_TRUE(has(why, "moves another way")) << why;
    shaft.movingWalls[0].turning = 25.0;
    shaft.movingWalls[0].centre = {0.051, 0.005, 0.02};
    EXPECT_FALSE(makeCase(shaft, {}, made, why));
    shaft.movingWalls[0].centre = {0.05, 0.005, 0.02};
    shaft.movingWalls[0].axis = {1.0, 0.0, 0.0};
    EXPECT_FALSE(makeCase(shaft, {}, made, why));
    both.turningRegions.clear();
    EXPECT_TRUE(makeCase(both, {}, made, why)) << why;
}

TEST(OpenFoamCase, aSpaceStirredByAMovingWall)
{
    // the duct closed: no way in or out, its roof (z 0.01) sliding along x
    // at 0.1 m/s, the fluid's own as the wall says
    Model model = ductModel();
    model.inlets.clear();
    model.outlets.clear();
    model.domain.patches.assign(model.domain.triangles.size(), 0);
    Case made;
    std::string why;
    // a space nothing moves has no flow
    EXPECT_FALSE(makeCase(model, {}, made, why));
    EXPECT_TRUE(has(why, "needs an inlet or a moving wall")) << why;
    MovingWall lid;
    lid.source = "Lid";
    lid.velocity = {0.1, 0.0, 0.0};
    lid.material = {1000.0, 1.0e-3};
    model.movingWalls.push_back(lid);
    // after the faces the fluid slides along, and the walls a force is
    // asked of
    EXPECT_EQ(movingPatch(model, 0), slidePatch(model) + 1);
    model.domain.patches[2] = model.domain.patches[3] = movingPatch(model, 0);
    Material liquid;
    ASSERT_TRUE(liquidOf(model, liquid));
    EXPECT_EQ(liquid.viscosity, 1.0e-3);
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    // the wall carries the fluid at it along
    EXPECT_TRUE(has(made.files["0/U"], "moving0 { type fixedValue; value uniform (0.1 0 0); }"));
    EXPECT_TRUE(has(made.files["system/snappyHexMeshDict"],
                    "moving0 { level (0 0); patchInfo { type wall; } }"));
    EXPECT_TRUE(has(made.files["constant/triSurface/moving0.stl"], "solid moving0"));
    EXPECT_TRUE(has(made.files["constant/transportProperties"], "nu 1e-06;"));
    // with no opening the pressure is held at one point: the mesher's
    EXPECT_TRUE(has(made.files["system/fvSolution"], "pRefPoint " ));
    EXPECT_TRUE(has(made.files["system/fvSolution"], "pRefValue 0;"));
    EXPECT_FALSE(has(made.files["0/p"], "fixedValue"));
    EXPECT_FALSE(has(made.files["system/controlDict"], "inlet0P"));
    EXPECT_TRUE(made.wallAreas.contains("moving0"));
    // its pressure drawn with the rest's
    EXPECT_EQ(skinPatches(model), (std::vector<std::string> {"wall", "moving0"}));
    EXPECT_TRUE(has(made.files["system/controlDict"],
                    "moving0 { type patch; patches (moving0); interpolate true; }"));
    // and so through time
    model.analysis = Analysis::Unsteady;
    model.timeEnd = 1.0;
    model.outputInterval = 0.1;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["0/U"], "moving0 { type fixedValue; value uniform (0.1 0 0); }"));
    EXPECT_TRUE(has(made.files["system/fvSolution"], "pRefValue 0;"));
    // the first step is the wall's: a fifth of a cell at its speed
    EXPECT_TRUE(has(made.files["system/controlDict"], "deltaT 0.002;"))
        << made.files["system/controlDict"];
    model.analysis = Analysis::Steady;

    // a wall that turns in itself (sec 14.34): each place of it at its own
    // speed about the axis; through time the first step by its rim's
    Model turned = model;
    turned.movingWalls[0].velocity = {0.0, 0.0, 0.0};
    turned.movingWalls[0].turns = true;
    turned.movingWalls[0].axis = {0.0, 0.0, 1.0};
    turned.movingWalls[0].centre = {0.05, 0.005, 0.0};
    turned.movingWalls[0].turning = -2.5;
    turned.movingWalls[0].rim = 0.1;
    ASSERT_TRUE(makeCase(turned, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["0/U"],
                    "moving0 { type rotatingWallVelocity; origin (0.05 0.005 0); "
                    "axis (0 0 1); omega -2.5; value uniform (0 0 0); }"))
        << made.files["0/U"];
    turned.analysis = Analysis::Unsteady;
    turned.timeEnd = 1.0;
    turned.outputInterval = 0.1;
    ASSERT_TRUE(makeCase(turned, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["system/controlDict"], "deltaT 0.002;"))
        << made.files["system/controlDict"];

    // an opening as well: the pressure is the outlet's
    model = ductModel();
    model.movingWalls.push_back(lid);
    model.domain.patches[2] = model.domain.patches[3] = movingPatch(model, 0);
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_FALSE(has(made.files["system/fvSolution"], "pRefPoint"));
    EXPECT_TRUE(has(made.files["0/U"], "moving0 { type fixedValue;"));
    // in at an inlet with no way out is refused
    model.outlets.clear();
    model.domain.patches[10] = model.domain.patches[11] = 0;
    EXPECT_FALSE(makeCase(model, {}, made, why));
    EXPECT_TRUE(has(why, "needs an outlet")) << why;

    // a wall whose face the fluid touches nothing of
    model = ductModel();
    model.movingWalls.push_back(lid);
    EXPECT_FALSE(makeCase(model, {}, made, why));
    EXPECT_TRUE(has(why, "Lid")) << why;

    // turbulent eddies are sized by an inlet: a closed space has none
    model = ductModel();
    model.inlets.clear();
    model.outlets.clear();
    model.domain.patches.assign(model.domain.triangles.size(), 0);
    model.movingWalls.push_back(lid);
    model.domain.patches[2] = model.domain.patches[3] = movingPatch(model, 0);
    model.turbulence = Turbulence::KOmegaSST;
    EXPECT_FALSE(makeCase(model, {}, made, why));
    EXPECT_TRUE(has(why, "turbulent")) << why;
}

TEST(OpenFoamCase, aHeatedFaceThatAlsoMoves)
{
    // the duct, its roof sliding along x and held at 310 K: the one face
    // is the moving wall's patch, which then has the temperature too
    Model model = ductModel();
    model.heat = true;
    model.temperature = 300.0;
    model.inlets[0].temperature = 300.0;
    model.inlets[0].material.conductivity = 0.5;
    model.inlets[0].material.specificHeat = 4000.0;
    MovingWall lid;
    lid.source = "Lid";
    lid.velocity = {0.1, 0.0, 0.0};
    lid.material = {1000.0, 1.0e-3};
    lid.heated = 0;
    model.movingWalls.push_back(lid);
    model.heatedWalls.push_back({"Held", {}, HeatBy::Temperature, 310.0, 0.0});
    model.domain.patches[2] = model.domain.patches[3] = movingPatch(model, 0);
    Case made;
    std::string why;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["0/U"], "moving0 { type fixedValue; value uniform (0.1 0 0); }"));
    EXPECT_TRUE(has(made.files["0/T"], "moving0 { type fixedValue; value uniform 310; }"));
    EXPECT_FALSE(has(made.files["0/T"], "heated0"));
    // the heated wall has no faces but the moving one: no patch of its
    // own, and its heat is summed over the moving wall's
    EXPECT_EQ(made.files.count("constant/triSurface/heated0.stl"), 0U);
    const std::string& control = made.files["system/controlDict"];
    EXPECT_TRUE(has(control, "    heated0H\n    {\n        type surfaceFieldValue;"));
    EXPECT_TRUE(has(control, "regionType patch;\n        names (moving0);")) << control;
    const std::vector<std::string> skin = skinPatches(model);
    EXPECT_EQ(std::ranges::count(skin, "heated0"), 0);
    EXPECT_EQ(std::ranges::count(skin, "moving0"), 1);

    // with a face of its own as well, over both
    model.domain.patches[0] = model.domain.patches[1] = heatedPatch(model, 0);
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["0/T"], "heated0 { type fixedValue; value uniform 310; }"));
    EXPECT_TRUE(has(made.files["0/T"], "moving0 { type fixedValue; value uniform 310; }"));
    EXPECT_TRUE(has(made.files["system/controlDict"],
                    "regionType patch;\n        names (heated0 moving0);"));
    EXPECT_EQ(std::ranges::count(skinPatches(model), "heated0"), 1);

    // a heated wall the fluid touches nothing of is still refused
    model.movingWalls[0].heated = -1;
    model.domain.patches[0] = model.domain.patches[1] = 0;
    EXPECT_FALSE(makeCase(model, {}, made, why));
    EXPECT_TRUE(has(why, "touches nothing of the heated wall's faces: Held")) << why;
}

TEST(OpenFoamCase, aForceOnAHeatedWall)
{
    // the duct, its floor the duct's and its roof the lid's; the lid is
    // held at 310 K and a force is asked of it: the roof stays the heated
    // wall's patch, and the force is summed over that
    Model model = ductModel();
    model.heat = true;
    model.temperature = 300.0;
    model.inlets[0].temperature = 300.0;
    model.inlets[0].material.conductivity = 0.5;
    model.inlets[0].material.specificHeat = 4000.0;
    model.walls.push_back({"Duct", boxSurface({0.0, 0.0, -0.001}, {0.1, 0.01, 0.0}), {}, {}});
    model.walls.push_back({"Lid", boxSurface({0.0, 0.0, 0.01}, {0.1, 0.01, 0.011}), {}, {}});
    Monitor drag {"Drag", MonitorKind::Force, {}};
    drag.wall = 1;
    drag.direction = {1.0, 0.0, 0.0};
    model.monitors.push_back(drag);
    HeatedWall held {"Held", {}, HeatBy::Temperature, 310.0, 0.0};
    held.wall = 1;
    model.heatedWalls.push_back(held);
    model.domain.patches[2] = model.domain.patches[3] = heatedPatch(model, 0);
    Case made;
    std::string why;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_EQ(made.forces, (std::vector<std::string> {"force0"}));
    // the fluid touches the lid by its heated face alone: no patch of the
    // force's own
    EXPECT_EQ(made.files.count("constant/triSurface/forced0.stl"), 0U);
    EXPECT_EQ(made.files.count("constant/triSurface/heated0.stl"), 1U);
    EXPECT_TRUE(has(made.files["0/T"], "heated0 { type fixedValue; value uniform 310; }"));
    EXPECT_FALSE(has(made.files["0/T"], "forced0"));
    const std::string& control = made.files["system/controlDict"];
    EXPECT_TRUE(has(control, "type forces;\n        libs (forces);")) << control;
    EXPECT_TRUE(has(control, "        patches (heated0);")) << control;
    const std::vector<std::string> skin = skinPatches(model);
    EXPECT_EQ(std::ranges::count(skin, "forced0"), 0);
    EXPECT_EQ(std::ranges::count(skin, "heated0"), 1);

    // half of the roof heated, the other half not: the force over both
    model.domain.patches[3] = forcedPatch(model, 0);
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_EQ(made.files.count("constant/triSurface/forced0.stl"), 1U);
    EXPECT_TRUE(has(made.files["system/controlDict"], "        patches (forced0 heated0);"))
        << made.files["system/controlDict"];
    EXPECT_FALSE(has(made.files["0/T"], "forced0 { type fixedValue"));

    // a heated wall of another part is none of the force's
    model.heatedWalls[0].wall = 0;
    ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
    EXPECT_TRUE(has(made.files["system/controlDict"], "        patches (forced0);"));

    // and the part the fluid touches nothing of is still refused
    model.domain.patches[3] = heatedPatch(model, 0);
    EXPECT_FALSE(makeCase(model, {}, made, why));
    EXPECT_TRUE(has(why, "touches nothing of the part a force is asked on: Drag")) << why;
}

TEST(OpenFoamCase, aFacesPressureReadBack)
{
    const std::string text = "# vtk DataFile Version 2.0\ntime='110'\nASCII\nDATASET POLYDATA\n"
                             "FIELD FieldData 1\nTimeValue 1 1 float\n110\n\n"
                             "POINTS 4 float\n0 0 0\n1 0 0\n1 1 0\n0 1 0\n\n"
                             "POLYGONS 1 5\n4 0 1 2 3\n\n"
                             "POINT_DATA 4\nFIELD FieldData 2\n"
                             "U 3 4 float\n1 0 0 1 0 0\n1 0 0 1 0 0\n"
                             "p 1 4 float\n0.5 0.25\n0.125 0\n";
    Frame frame;
    ASSERT_TRUE(readFieldVtk(text, "p", frame));
    EXPECT_EQ(frame.points.size(), 4U);
    EXPECT_EQ(frame.triangles.size(), 2U);
    EXPECT_EQ(frame.values, (std::vector<double> {0.5, 0.25, 0.125, 0.0}));
    // a field that is not there, and a file cut short
    EXPECT_FALSE(readFieldVtk(text, "T", frame));
    EXPECT_FALSE(readFieldVtk(text.substr(0, text.size() - 8), "p", frame));
}

TEST(OpenFoamCase, theFluidInsideReadBack)
{
    const std::string text = "0.001 \t-0.002 \t0.003 \t0.5 \t0.1 \t0 \t-0.02\n"
                             "0.002 \t-0.002 \t0.003 \t0.25 \t0.2 \t0.01 \t0\n";
    Frame frame;
    ASSERT_TRUE(readInside(text, frame));
    ASSERT_EQ(frame.centres.size(), 2U);
    EXPECT_EQ(frame.centres[1], (Vec3 {0.002, -0.002, 0.003}));
    EXPECT_EQ(frame.pressures, (std::vector<double> {0.5, 0.25}));
    EXPECT_EQ(frame.velocities[0], (Vec3 {0.1, 0.0, -0.02}));
    EXPECT_EQ(frame.velocities[1], (Vec3 {0.2, 0.01, 0.0}));
    // a file cut short, a row that is not a cell's, and none
    EXPECT_FALSE(readInside(text.substr(0, text.size() - 3), frame));
    EXPECT_TRUE(frame.centres.empty());
    EXPECT_FALSE(readInside("0.001 0.002 0.003 0.5\n", frame));
    EXPECT_FALSE(readInside("", frame));
    // of a run that follows the fluid's heat: the temperature before the
    // pressure, eight numbers a cell
    const std::string warm = "0.001 \t-0.002 \t0.003 \t301.5 \t0.5 \t0.1 \t0 \t-0.02\n"
                             "0.002 \t-0.002 \t0.003 \t302.5 \t0.25 \t0.2 \t0.01 \t0\n";
    ASSERT_TRUE(readInside(warm, frame, true));
    EXPECT_EQ(frame.heats, (std::vector<double> {301.5, 302.5}));
    EXPECT_EQ(frame.pressures, (std::vector<double> {0.5, 0.25}));
    EXPECT_EQ(frame.velocities[1], (Vec3 {0.2, 0.01, 0.0}));
    // each read as the other is not
    EXPECT_FALSE(readInside(warm, frame));
    EXPECT_TRUE(frame.heats.empty());
    EXPECT_FALSE(readInside(text, frame, true));
}

TEST(OpenFoamCase, theStepsOfASolverThatChoosesItsOwn)
{
    const std::string log = "Courant Number mean: 0.09 max: 0.37\n"
                            "deltaT = 0.012\n"
                            "Time = 0.012\n"
                            "\n"
                            "PIMPLE: iteration 1\n"
                            "deltaT = 0.0144\n"
                            "Time = 0.0264\n"
                            "ExecutionTime = 1 s\n"
                            "deltaT = 0.0173\n"
                            "Time = 0.04";  // a line not yet whole
    double step = 0.0;
    std::vector<std::pair<double, double>> steps;
    // read in two stretches, the first cut inside a line
    const std::size_t cut = log.find("Time = 0.0264") + 6;
    std::size_t read = readSteps(log.substr(0, cut), step, steps);
    EXPECT_EQ(read, log.find("Time = 0.0264"));
    ASSERT_EQ(steps.size(), 1U);
    EXPECT_EQ(step, 0.0144);
    read += readSteps(log.substr(read), step, steps);
    EXPECT_EQ(read, log.find("Time = 0.04"));
    ASSERT_EQ(steps.size(), 2U);
    EXPECT_EQ(steps[0], (std::pair<double, double> {0.012, 0.012}));
    EXPECT_EQ(steps[1], (std::pair<double, double> {0.0264, 0.0144}));
    EXPECT_EQ(step, 0.0173);

    // the step that led to the time nearest a frame's
    EXPECT_EQ(stepAt(steps, 0.0), 0.012);
    EXPECT_EQ(stepAt(steps, 0.013), 0.012);
    EXPECT_EQ(stepAt(steps, 0.025), 0.0144);
    EXPECT_EQ(stepAt(steps, 5.0), 0.0144);
    EXPECT_EQ(stepAt({}, 1.0), 0.0);
}

TEST(OpenFoamCase, theMeshersPointIsInACellClearOfTheWalls)
{
    // From a cell a wall cuts through the middle the mesher reaches
    // nothing: a channel 1.5 cells deep, its point taken in such a cell,
    // came out a mesh of one cell.
    // The point was the middle one of the fluid's own lattice: the fault
    // showed when that was the last across the depth, as with an odd count
    // along the length and two across.
    for (double deep : {0.0015, 0.002, 0.003, 0.00315, 0.01}) {
        for (double cell : {0.0005, 0.001, 0.00105}) {
            for (double length : {0.1, 0.1 + cell}) {
            if (std::lround(deep / cell) < 2) {
                continue;  // one cell across: its centre is not clear of both faces
            }
            Model model = ductModel();
            model.domain = boxSurface({0.0, 0.0, 0.0}, {length, deep, 0.01});
            model.domain.patches.assign(model.domain.triangles.size(), 0);
            model.domain.patches[8] = model.domain.patches[9] = 1;
            model.domain.patches[10] = model.domain.patches[11] = 2;
            model.space.max = {length, deep, 0.01};
            model.resolution = cell;
            model.monitors.clear();
            Case made;
            std::string why;
            ASSERT_TRUE(makeCase(model, {}, made, why)) << why << deep << " " << cell;
            const Vec3 box {length, deep, 0.01};
            for (std::size_t i = 0; i < 3; ++i) {
                // the background's cells: whole ones across the box, 1.6
                // of them about it, in three more than across
                const long across = made.cells[i] - 3;
                const double fitted = box[i] / static_cast<double>(across);
                const double start = -1.6 * fitted;
                const double size = (box[i] + 3.2 * fitted) / static_cast<double>(made.cells[i]);
                const double centre =
                    start + (std::floor((made.inside[i] - start) / size) + 0.5) * size;
                EXPECT_GT(centre - 0.4 * size, 0.0) << deep << " " << cell << i;
                EXPECT_LT(centre + 0.4 * size, box[i]) << deep << " " << cell << i;
                // and off the cell's faces and its centre
                EXPECT_GT(std::abs(made.inside[i] - centre), 0.1 * size);
                EXPECT_LT(std::abs(made.inside[i] - centre), 0.4 * size);
            }
            }
        }
    }
}

TEST(OpenFoamCase, theCellsTheBoxsFacesCutHaveTheirCentresOutside)
{
    // not on the faces, where whether a cell is the fluid's falls to the
    // last digit: by 2 to 10 percent of a cell, at every face, whatever
    // the box's size against the resolution
    for (double high : {0.01, 0.0104, 0.0106, 0.1606, 0.0021}) {
        Model model = ductModel();
        model.domain = boxSurface({-0.08, 0.0, -0.3 * high}, {0.15, 0.003, 0.7 * high});
        model.domain.patches.assign(model.domain.triangles.size(), 0);
        model.domain.patches[8] = model.domain.patches[9] = 1;
        model.domain.patches[10] = model.domain.patches[11] = 2;
        model.space.min = {-0.08, 0.0, -0.3 * high};
        model.space.max = {0.15, 0.003, 0.7 * high};
        model.monitors.clear();
        Case made;
        std::string why;
        ASSERT_TRUE(makeCase(model, {}, made, why)) << why;
        EXPECT_EQ(made.cells[0], 233);
        EXPECT_EQ(made.cells[1], 6);
        EXPECT_EQ(made.cells[2], std::lround(high / 0.001) + 3);
        for (std::size_t i = 0; i < 3; ++i) {
            const double length = model.space.max[i] - model.space.min[i];
            const double fitted = length / static_cast<double>(made.cells[i] - 3);
            const double size = (length + 3.2 * fitted) / static_cast<double>(made.cells[i]);
            // the second cell's centre from each end, against the face
            const double outside = 1.6 * fitted - 1.5 * size;
            EXPECT_GT(outside, 0.02 * size) << high << " " << i;
            EXPECT_LT(outside, 0.1001 * size) << high << " " << i;
        }
    }
}

TEST(OpenFoamCase, aMeshThatLostAnOpening)
{
    Fluid::Solver::Model model;
    model.inlets.resize(2);
    model.inlets[0].source = "Inlet";
    model.inlets[1].source = "Second inlet";
    model.outlets.resize(1);
    model.outlets[0].source = "Outlet";
    const auto patch = [](const std::string& name, int faces) {
        return "    " + name + "\n    {\n        type            patch;\n        nFaces          "
            + std::to_string(faces) + ";\n        startFace       3682;\n    }\n";
    };
    // every opening has its faces
    const std::string whole = "4\n(\n" + patch("wall", 194) + patch("inlet0", 40)
        + patch("inlet1", 12) + patch("outlet0", 40) + ")\n";
    EXPECT_TRUE(openingsLost(model, whole).empty());
    // a gap the cells close: the mesh is the outlet's side alone
    const std::string shut = "2\n(\n" + patch("wall", 194) + patch("outlet0", 40) + ")\n";
    EXPECT_EQ(openingsLost(model, shut), (std::vector<std::string> {"Inlet", "Second inlet"}));
    // a patch left with no face is lost as well, and inlet1 is not inlet10
    const std::string empty = "4\n(\n" + patch("wall", 194) + patch("inlet0", 40)
        + patch("inlet10", 12) + patch("outlet0", 0) + ")\n";
    EXPECT_EQ(openingsLost(model, empty), (std::vector<std::string> {"Second inlet", "Outlet"}));
    // no file read: nothing is said
    EXPECT_TRUE(openingsLost(model, "").empty());
}

TEST(OpenFoamCase, theVolumeTheCellsFill)
{
    const std::string log =
        "Checking geometry...\n    Min volume = 6.7695517e-12. Max volume = 4.3027376e-10.  "
        "Total volume = 3.6834452e-06.  Cell volumes OK.\n";
    EXPECT_DOUBLE_EQ(meshVolume(log), 3.6834452e-06);
    // a log that says none: nothing is known
    EXPECT_EQ(meshVolume("Checking geometry...\n"), 0.0);
    EXPECT_EQ(meshVolume(""), 0.0);
}

TEST(OpenFoamCase, aMeshThatLostTheFluid)
{
    long kept = 0;
    long left = 0;
    // a channel two cells deep: one layer of cells is in it, and they go
    const std::string thin =
        "Keeping all cells containing inside points\nSelected for keeping : 60780 cells.\n"
        "After introducing baffles : cells:60780  faces:243436  points:82304\n"
        "Selected for keeping : 1 cells.\nAfter subsetting : cells:1  faces:6  points:8\n"
        "Snapped mesh : cells:1  faces:6  points:8\nFinished meshing without any errors\n";
    EXPECT_TRUE(meshLost(thin, kept, left));
    EXPECT_EQ(kept, 60780);
    EXPECT_EQ(left, 1);
    // one that kept them, refined at the walls
    const std::string whole =
        "Selected for keeping : 60780 cells.\nRefined mesh : cells:182340  faces:9  points:8\n"
        "Snapped mesh : cells:182340  faces:9  points:8\n";
    EXPECT_FALSE(meshLost(whole, kept, left));
    EXPECT_EQ(left, 182340);
    // and one that lost the cells cut by the faces, no more
    EXPECT_FALSE(meshLost("Selected for keeping : 3000 cells.\nSnapped mesh : cells:1100  faces:1\n",
                          kept,
                          left));
    // no counts: nothing to say
    EXPECT_FALSE(meshLost("Create time\n", kept, left));
    EXPECT_FALSE(meshLost("Selected for keeping : 60780 cells.\n", kept, left));
}
