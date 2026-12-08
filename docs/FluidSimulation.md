# Fluid simulation (CFD): a native workbench on OpenFOAM

Status (2026-11-03): a design only. No code stands behind it. Work starts
after the assembly simulation work (`docs/AssemblyDynamics.md`) is done;
until then this document is the plan to start from.

Status (2026-11-21): the assembly simulation work is done (D4b closed,
16cead244a) and this starts. Still a design, revised on the user's
direction the same day: **several solver backends behind one interface**
(sec 10 surveys them, sec 11 is the design for it), and **the first
result a dam break in CAD parts** (sec 12), which moves the free surface
from F5 to the front. Secs 1 to 9 stand as written except where secs 10
to 13 say otherwise; sec 13 lists what the user has to rule on before
anything is installed or built.

## 1. What this is

Fluid flow and heat transfer through and around the parts of a model, set
up on the model's own faces, solved, and shown in the 3D view -- the job
SOLIDWORKS Flow Simulation, Simcenter FloEFD, Autodesk CFD and Creo Flow
Analysis do inside their CAD.

"Native" means built the way Assembly simulation is: C++ document objects,
a neutral model of plain data, a backend interface whose sessions can be
served by another process, results kept in the document and drawn by the
fork's renderer. It does not mean a solver of our own. The solver is
OpenFOAM, run as a separate program.

It does not extend the CfdOF addon. CfdOF is a Python workbench that writes
OpenFOAM cases and shows results in ParaView; what this fork needs from CFD
-- faces referenced through the element map, results in the view and the
browser, the solver out of process, motion from Assembly -- sits in the
parts CfdOF does not have, and in an architecture it would have to be
rewritten to fit. Its knowledge is reused instead (sec 3.2).

## 2. What exists today

On this box (checked 2026-11-03):
- VTK 9.6.2 in `.conda/freecad` (pinned), with `vtkOpenFOAMReader` and
  `vtkStreamTracer`: the env can read an OpenFOAM case and trace
  streamlines in process.
- The FEM workbench is built, with Netgen (LGPL) linked in; no gmsh,
  CalculiX or Elmer executables in the env.
- No OpenFOAM anywhere: not on Windows, not in the WSL distros (`Nobel`,
  Ubuntu 24.04, 8 cores; `Ubuntu`, stopped). Windows has 16 cores.
- CfdOF is not installed. A read of its source (master a90f60c, v1.37.3)
  is summarised in sec 3.

In the fork, the pieces this builds on:
- Assembly's solver interface (`Mod/Assembly/App/Solver/Backend.h`): "Every
  argument and result is plain data, so a session can be served by another
  process." The fluid backend is that pattern with the process boundary
  real from the start.
- Assembly's Simulation object, its kept results (a run played back after
  reopening), its sensors, plots, video and glTF export.
- The bgfx renderer and the scene streaming tier (`docs/RenderEngine.md`,
  `docs/SceneStreaming.md`): what draws results on desktop and in the
  browser.
- The element map (TNP): face references that survive a recompute.
- Content-addressed blobs in the document (`docs/FileBlobsManager.md`):
  where large result fields can live.
- The headless server and process boundaries planned in
  `docs/ComputeBoundaries.md` and `docs/RoadMap.md` workstream 2: a solve
  is a long-running job the server owns, the GUI a client of its progress
  and results.

## 3. Ground rules

### 3.1 Licences

- OpenFOAM (both the Foundation's and OpenCFD/ESI's) is GPL-3.0-or-later.
  Linking its libraries into FreeCAD (LGPL-2.1+) would make the combined
  program GPL. So OpenFOAM is only ever run as separate executables: the
  case is written as files, its utilities and solvers run as processes,
  their output read back as files. Writing OpenFOAM's file formats
  (dictionaries, `polyMesh`) ourselves is not linking. Shipping OpenFOAM's
  binaries beside the application is allowed with their source offered;
  decide that when packaging (sec 9).
- CfdOF is LGPL-3: its templates and its mapping of boundary conditions to
  dictionaries may be reused, with attribution.
- VTK is BSD: linked in process, as FEM already does.
- HiSA (CfdOF's compressible solver) is GPL too: the same rule as OpenFOAM.
- Not legal advice; check before the first release that bundles anything.

### 3.2 What to take from CfdOF

Read, not run: its case templates per OpenFOAM version (`Data/Templates`),
how each boundary type becomes `U`, `p`, `T`, `k`, `omega`, `nut` entries,
its solver choice by physics (`getSolverName()`), its meshing settings for
cfMesh and snappyHexMesh (characteristic length, refinement, layers, the
point inside), and its dependency checker (which OpenFOAM, ParaView, MPI it
finds and where). Its gaps are this plan's targets (sec 4).

### 3.3 The repo's rules

As for Assembly simulation: every feature validated against a closed form
or a published benchmark, in a test; a video of each new simulation
feature in the manual repo (`assembly/simulation/...` has the pattern; this
gets `fluid/...`); ASCII; GUI tests through `scripts/gui-test.cmd`.

## 4. The target: what the CAD-embedded tools do

| | CfdOF today | FloEFD / SOLIDWORKS Flow | This plan |
|---|---|---|---|
| Incompressible flow, laminar and RANS | yes | yes | F1 |
| Heat in the fluid, buoyancy | yes | yes | F3 |
| Heat through solid parts (conjugate) | no | yes, with contact resistance | F3 |
| Radiation, solar load | no | yes | later |
| Fans, heat sinks, PCBs, compact models | no | yes (add-on modules) | later |
| Rotating parts | constant-speed rotating mesh only | yes | F4 |
| Motion from the assembly | no | no (FloEFD: rotation only) | F4 |
| Free surface (VOF) | isothermal | yes | F5 |
| Compressible, high Mach | yes (HiSA) | yes | F5 |
| Meshing from CAD without tuning | no: lengths, a point inside, layers | yes: immersed boundary Cartesian | F1 aim |
| Results in the CAD view | no: ParaView only | yes | F1 |
| Parametric studies, design points | no | yes | F5 |
| Faces kept through a recompute | no: `Face12` | yes | F1 |
| Assemblies built of Links | no: `Part::Feature` only | yes | F1 |

## 5. Architecture

### 5.1 The module

A new module, `Mod/Fluid` (App and Gui), not a part of FEM: FEM's objects
are built around a structural analysis container and its solvers, and the
FEM port is still being evaluated (`docs/FemPortEvaluation.md`). Shared
pieces (Netgen, VTK readers, result colour maps) are used from where they
are, not copied.

### 5.2 Document objects (C++, as Assembly's Physics items)

- `Fluid::Study` -- the container and the run, as `Assembly::Simulation`:
  analysis type (steady, transient), physics (incompressible,
  heat transfer, buoyancy, turbulence model), end time or iterations, output
  interval, the backend, and the run's status. Group extension holding the
  rest.
- `Fluid::Domain` -- what is fluid: internal (the cavity inside the
  selected solids, closed at the openings by lids the user picks or the
  study finds) or external (a box or cylinder around them, its size
  defaulted from the parts). The fluid volume is computed, not drawn: a
  Boolean of the enclosure against the parts, kept as the domain's shape.
- `Fluid::Boundary` -- one per condition: inlet (velocity, flow rate, mass
  flow, total pressure), outlet (pressure, outflow), wall (no slip, slip,
  moving, rough; thermal: temperature, heat flux, adiabatic, coefficient),
  opening, symmetry, periodic. Its faces by `PropertyLinkSubList` through
  the element map, so they survive a recompute; faces left unassigned are
  walls.
- `Fluid::Region` -- a volume with a role: porous, rotating, a heat source,
  an initial value.
- `Fluid::FluidMaterial` -- from the Materials system (density, viscosity,
  conductivity, specific heat; temperature tables where they exist); solids
  take their own material for conjugate heat.
- `Fluid::MeshControl` -- the base cell size (defaulted from the domain),
  refinement on faces and in regions, boundary layers.
- `Fluid::Monitor` -- what the run reports while it goes and keeps: force
  and moment on faces, pressure drop between faces, a point's value, a flow
  rate -- Assembly's sensors' counterpart, plotted live, able to stop a run
  at convergence.
- `Fluid::Result` -- the kept result: each boundary's fields on its faces,
  monitors' series, and the case reference to read the volume from on
  demand (slices, streamlines). Large arrays as content-addressed blobs;
  the volume field optionally kept too (it can be gigabytes).

### 5.3 The neutral model and the backend

As Assembly's `Solver::Model`: a plain-data description the study builds
from the document, in SI -- the fluid volume as a closed triangulation with
a patch id per triangle (one patch per boundary object, one per wall face
group), the regions likewise, the materials, the physics, the mesh
controls, the monitors -- and nothing that points back into the document.

`Fluid::Solver::Backend` opens sessions on a model: `mesh()`,
`run()`, progress (time or iteration, residuals, monitors' values),
`cancel()`, `results()` -- each call plain data, each long one
asynchronous. The OpenFOAM backend is the first; the interface leaves room
for a second (sec 8).

### 5.4 From the model to a mesh

Two routes, both written by us, both measured before one is the default:
- OpenFOAM's own meshers -- snappyHexMesh (hex-dominant, layers) or cfMesh
  (cut-cell, layers), run as processes: the model's surfaces written as
  one STL per patch, their dictionaries from the mesh controls. What the
  CAD-embedded tools' "no tuning" asks for is defaults derived from the
  geometry: the base size from the domain and the smallest gap, refinement
  at faces by their curvature and closeness, the point inside from the
  domain's own solid.
- Netgen in process (LGPL, already linked): a tetrahedral mesh, its dual
  for polyhedra, written as OpenFOAM's `polyMesh` by our writer. No extra
  executable, and the mesh is the model's own.

### 5.5 Running OpenFOAM

A launcher abstraction, one per place OpenFOAM can live:
- WSL: `wsl.exe -d <distro>` with the case's path translated; OpenFOAM
  from the Foundation's or ESI's apt repository on Ubuntu.
- Native Windows: blueCFD-Core (MSYS2), or ESI's MinGW build.
- A container: Docker or Podman, the case directory mounted.
- Linux natively, and later a remote machine or the headless server's own
  workers.

The backend runs the steps as processes (mesh, check, decompose, solve,
reconstruct), parses each solver's log as it is written -- residuals,
Courant number, time, the monitors' function object output -- and reports
them as progress. Cancel stops the process tree; a run can resume from its
last written time. Parallel runs by MPI decomposition (MS-MPI on Windows,
Open MPI elsewhere).

### 5.6 Results in the view

The case read with `vtkOpenFOAMReader` in process. What is drawn:
- each boundary's fields on its faces, coloured (pressure, velocity
  magnitude, temperature, wall shear, heat flux), on the parts themselves;
- cut planes through the volume, coloured, with vectors;
- streamlines from a seed line or face (`vtkStreamTracer`), coloured,
  animated for a transient run;
- iso-surfaces; probes and monitors as plots, like Assembly's.

Drawn by the bgfx renderer from the render cache, so they stream to the
browser viewer with the model. FEM's VTK post-processing pipeline (Coin)
is the fallback while the renderer path is built, not the destination.

### 5.7 Coupling with Assembly

- One way, motion into the flow: a rotating part's speed from its joint's
  motion (a rotating region, AMI); a part's whole motion from a kept
  Assembly run, written as tabulated rigid-body motion for a moving mesh.
- One way, forces out of the flow: the force and moment on each part,
  from its faces, as a load on the Assembly body (a time series for a
  transient run).
- Two way: OpenFOAM's rigid-body motion solver with Chrono stepping the
  mechanism, exchanging motion and forces each step -- through preCICE or
  our own exchange. Last, and only with a test that needs it.

### 5.8 Out of process and headless

The solver is already another process; the backend's session can be too.
A study's run is a job the headless server owns (ComputeBoundaries.md
boundary B): the GUI, the browser or a script starts it, watches its
progress and reads its results through the same plain-data calls. The case
directory lives with the server; results come to clients as the fields on
faces and slices the view asks for, not the volume.

## 6. Phases

Each phase ends with its tests green, its validation numbers in this
document ("Built:" and "Measured:" entries, as AssemblyDynamics.md keeps
them) and its video in the manual.

- **F0. The toolchain.** OpenFOAM running here: Foundation or ESI, WSL or
  native Windows, measured on one tutorial (the lid-driven cavity, then
  `pitzDaily`): install, run, time, parallel. The launcher for the chosen
  places; the VTK reader reading the result in FreeCAD's process; a
  decision record of which OpenFOAM the backend targets first.
- **F1. Steady incompressible internal flow.** Study, Domain (internal,
  with lids), Boundary (inlet, outlet, wall), FluidMaterial, MeshControl;
  the neutral model; the case writer for `simpleFoam` (laminar and k-omega
  SST); meshing by both routes (sec 5.4), compared; the runner with live
  residuals; the result on faces and on a cut plane in the view; Links and
  sub-assemblies taken as their shapes. Validation: laminar pipe pressure
  drop against Hagen-Poiseuille, dp = 8 mu L Q / (pi R^4), to 1% and its
  parabolic profile; turbulent pipe friction factor against Haaland's
  formula to 5%; the lid-driven cavity at Re 100 and 1000 against Ghia,
  Ghia and Shin (1982); a backward-facing step's reattachment against
  Armaly et al. (1983).
- **F2. External flow and forces.** An external domain; Monitor (force,
  moment, drag and lift coefficients, convergence stop); streamlines.
  Validation: a sphere's and a cylinder's drag coefficient at low Reynolds
  numbers against the published curves.
- **F3. Heat.** Heat transfer in the fluid and buoyancy
  (`buoyantSimpleFoam`, or the Foundation's `foamRun` solver modules);
  then heat through solid parts, conjugate, from their materials
  (multi-region). Validation: laminar pipe Nusselt numbers 3.66 (wall
  temperature) and 4.36 (wall heat flux) when fully developed; natural
  convection in a square cavity against de Vahl Davis (1983) at Ra 1e3 to
  1e6; a composite wall's conduction against its closed form.
- **F4. Transient and motion.** Transient runs (`pimpleFoam`), rotating
  regions from a joint's speed, motion from a kept Assembly run, forces
  back to Assembly as loads. Validation: vortex shedding behind a cylinder
  (Strouhal number about 0.165 at Re 100, Williamson 1996); a rotating region's torque
  against a closed-form Couette flow between turning cylinders.
- **F5. Further.** Free surface (VOF), compressible flow, radiation,
  compact models (fans, heat sinks), parametric studies as variants of
  the document, a second backend. Each only with a test case that needs
  it.

## 7. Testing

- Unit tests (C++, gtest) for the model builder, the case writer (its
  dictionaries against files kept in the test tree), the log parser and the
  `polyMesh` writer -- none need OpenFOAM.
- Validation tests (Python, `TestFluid*`) run the solver on small meshes
  and compare against the closed forms of sec 6. They skip, saying so, when
  no OpenFOAM is found -- as Assembly's GUI tests skip without a display --
  and a separate long suite holds the cases too slow for every run.
- Each case's mesh fine enough for its tolerance and no finer: the
  tolerance and the measured error both written in the test's docstring,
  as Assembly's tests do.

## 8. Second backends, later

Superseded 2026-11-21 by secs 10 and 11: several backends are designed
for from the start. As written on 2026-11-03:

Not planned, noted so the interface does not close them off:
- SU2 (LGPL-2.1): a finite volume solver that could be linked in process.
- A GPU lattice Boltzmann preview: seconds, not hours, for a first look
  while editing -- what Ansys Discovery offers. Research, not product.
- Chrono's FSI module (SPH; in the vendored source, not built; it needs
  CUDA as far as known -- unchecked): free surface sloshing coupled to
  Chrono bodies directly.

## 9. Open questions

- Which OpenFOAM first: the Foundation's (versions 11 to 13 reshaped its
  solvers into `foamRun` modules) or ESI's (`v2xxx`, the Windows builds).
  F0 decides on what runs here and what users can install.
- Packaging: bundle an OpenFOAM build (GPL: its source offered) or require
  an install and find it, as CfdOF does. The WSL route has no Windows
  installer to bundle.
- The fluid volume from dirty CAD: small gaps, touching faces, parts that
  overlap -- the Boolean that makes the domain has to report what it
  could not close.
- Result size: a volume field of millions of cells per time step. Keep
  faces and slices in the document, the volume in the case directory,
  referenced.
- Units and materials: fluid properties in the Materials system (density,
  dynamic viscosity, temperature tables) -- which cards exist, which to
  add.
- Whether the FEM workbench's VTK pipeline objects are worth sharing for
  results, or the renderer path makes them redundant.

## 10. The solvers surveyed (2026-11-21)

Read from the projects' own pages that day, and from the vendored Chrono's
source. "Checked" is read on the page or in the source; "summary" is seen
in a search result only; "unchecked" is said so. Nothing here is measured
on this box yet.

### 10.1 What each is

- **OpenFOAM, interFoam** (finite volume, volume of fluid). The free
  surface as a field on a mesh; pressures and forces on walls are what it
  is validated for (Kleefsman's case among them, summary). CPU, MPI. A
  separate program, GPL-3 (sec 3.1). ESI v2606 (2026-06) and the
  Foundation's 14 (2026-07), summary. Linux natively; Windows by WSL,
  Docker or ESI's MinGW build; macOS only in a VM or Docker (summary). On
  conda-forge for linux-64 only, OpenFOAM 2412 (summary). Needs a volume
  mesh of the fluid's space (sec 5.4). Bodies moved by the fluid: its own
  rigid-body mesh motion (small motions, no contact), or coupled to
  another program through preCICE.
- **Chrono FSI-SPH** (weakly compressible SPH, particles). In the vendored
  Chrono 10, not built. **CUDA only**: checked in
  `chrono_fsi/sph/CMakeLists.txt` ("requires CUDA") and on its install
  page (CUDA 12.8 or newer, an NVIDIA card, "cannot be built for MacOS").
  An AMD route (HIP) is in Chrono's development branch, not in 10.0. BSD-3,
  in process. Coupled to Chrono's bodies and finite elements as it comes:
  boundary markers from each body's collision shape, forces back each
  step. Periodic and inlet/outlet sides (summary). Validated on dam break
  and sloshing in its authors' papers (summary), none found against
  Lobovsky or Kleefsman.
- **Chrono FSI-TDPF** (potential flow, Cummins' equation). Floating bodies
  in waves from coefficients computed beforehand by a boundary element
  program. No free surface is resolved: no dam break, sloshing, jet or
  filling. CPU; needs HDF5 (checked in its CMakeLists). Out of this plan.
- **SPlisHSPlasH** (SPH: DFSPH, IISPH, PBF, WCSPH and others). MIT; a C++
  library with a Python package; CPU with OpenMP and AVX (its GPU part is
  the neighbour search alone, CUDA); Windows and Linux tested, macOS
  wheels seen (summary). Static and moving rigid boundaries, emitters,
  viscosity, surface tension. Its moving bodies are its authors' own
  library's; feeding it another solver's bodies is glue to write. Made
  for computer graphics: fast and robust, no engineering validation of
  its pressures found.
- **DualSPHysics** (weakly compressible SPH). LGPL-2.1; CPU (OpenMP) and
  CUDA builds; Windows and Linux, no macOS; v5.4 (2025-03). The best
  validated particle code found: dam break on an obstacle, sloshing,
  wave makers, open boundaries. A pipeline of programs over case files
  (GenCase, the solver, post tools). Its coupling with Chrono is to a
  patched Chrono 9 of its own, not ours.
- **preCICE** (a coupling library, LGPL-3). Official adapter for OpenFOAM;
  none for Chrono in its list, but Chrono's development branch has a
  `Chrono::PRECICE` module with an OpenFOAM demo -- after 10.0, not in a
  release (checked in Chrono's changelog).
- **Lattice Boltzmann**: FluidX3D's licence forbids commercial use --
  out. Palabos (AGPL or GPL, reports differ) and waLBerla (GPL-3) are
  frameworks cases are compiled against: separate programs, heavy to
  package; not pursued.
- **PySPH, Taichi, Warp**: research and demonstration frameworks; none a
  backend to ship.

### 10.2 Side by side

| | method | runs on | macOS | licence | how it is run | bodies moved by the fluid |
|---|---|---|---|---|---|---|
| OpenFOAM interFoam | VOF on a mesh | CPU, MPI | VM only | GPL-3 | separate program, case files | its own mesh motion, or preCICE |
| Chrono FSI-SPH | SPH | NVIDIA GPU only | no | BSD-3 | in process | Chrono's, as it comes |
| SPlisHSPlasH | SPH (DFSPH...) | CPU | likely | MIT | in process (library) | glue to write |
| DualSPHysics | SPH | CPU or NVIDIA GPU | no | LGPL-2.1 | separate programs, case files | its own Chrono 9 |

What follows from it:
- No one solver runs everywhere, is validated for pressure, and moves our
  Chrono bodies. The interface has to take both kinds: a library stepped
  in process and a program run over files.
- The only solver that runs on every machine we ship to is SPlisHSPlasH,
  and it is the one without engineering validation -- so it has to be
  validated here, against the same cases as the others.
- OpenFOAM is the reference for pressures and forces, and what secs 1 to
  7 already plan for the rest of CFD.
- Chrono FSI-SPH is the shortest way to parts and fluid pushing each
  other, for those with the card.

### 10.3 What to test a dam break against

- **Martin and Moyce (1952)**: the front's position against time, both
  scaled by the column's base. The table's numbers were not readable from
  the scan found; they are to be taken from the paper before a test is
  written, not from memory.
- **Lobovsky et al. (2014)** (arXiv 1308.0115, checked): tank 1610 x 600 x
  150 mm, gate 600 mm from the end wall, water 300 or 600 mm deep, 100
  runs each. The front's speed over sqrt(g H): 1.56 at 300 mm (others'
  experiments 1.3 to 1.7; Ritter's ideal 2). Pressures on the far wall at
  3, 15, 30 and 80 mm up: at 300 mm the median peaks 91.4, 57.5, 43.8 and
  30.2 mbar, with their 2.5% and 97.5% bands (the lowest sensor's 75 to
  131). The peak scatters run to run: a test holds the band and the
  impulse, not one peak.
- **Kleefsman et al. (2005), SPHERIC test 2**: tank 3.22 x 1 x 1 m, column
  1.228 m long and 0.55 high, a box 0.161 x 0.403 x 0.161 in its way;
  water heights at four probes and pressures at eight sensors on the box,
  the data published with the benchmark. A dam break on a part, which is
  the user's case.

## 11. Several backends behind one interface

Sec 5.3 has one interface with OpenFOAM first. This is what it takes for
the solvers of sec 10 to sit behind it.

### 11.1 The neutral model says what, never how

The study builds one plain-data model, SI, for every backend:
- the **walls**: each part as a closed triangulation with a patch id per
  triangle, and whether it is fixed, moved as given (a kept Assembly run)
  or moved by the fluid;
- the **fluid at the start**: closed volumes filled with it (a block of
  water is a solid the user picks or draws), and its material;
- the **space**: the box nothing leaves, or its open sides;
- **inlets and outlets** on faces (later; not for the dam break);
- gravity, the end time, the output interval;
- a **resolution**: one length, the size of what is to be resolved. A
  particle backend takes it as its spacing, a mesh backend as its base
  cell; nothing in the model names particles or cells;
- the **monitors** (sec 5.2): force on faces, a height at a line, a
  pressure at a point.

A backend that needs a volume mesh makes it from the walls itself (sec
5.4); one that needs boundary particles samples them itself.

### 11.2 Capabilities, asked not assumed

As Assembly's `Capabilities`: each backend says what it can do --
free surface, inlets, moving walls, bodies moved by the fluid, heat,
steady runs, bitwise repeatable -- and what it needs to run (a program
found on this machine and its version, a GPU of a kind). The panel lists
the backends that can run the study as set up and says why the others
cannot. A study keeps the backend and version its results came from.

### 11.3 Two ways to run, one session

- **In process**: a library stepped by us (Chrono FSI-SPH, SPlisHSPlasH).
- **A program**: a case written, processes run, logs and files read (sec
  5.5: OpenFOAM, DualSPHysics).

Both behind the same session calls -- `prepare()`, `run()` with progress,
`cancel()`, `results()` -- every argument and result plain data, so the
session itself can be served from another process (sec 5.8). A GPL
program is only ever on the far side of files and a process (sec 3.1).

### 11.4 Results: three kinds, each drawn one way

A backend returns what it has; the view draws by kind, not by backend:
- **particles** per frame (positions, optionally velocity and pressure):
  drawn as instanced spheres, or as a surface made from them;
- **a surface** per frame (the free surface as triangles; a VOF backend's
  half-full iso-surface, or a particle backend's own surface
  reconstruction);
- **fields on a mesh** (secs 5.6): faces, cut planes, streamlines.

And for every backend alike, the **monitors' series** -- which is what
the tests compare, so one validation test runs against every backend
that can run its case. Frames are kept as content-addressed blobs, read
lazily, as Assembly's results are; the renderer plays them back, and the
browser tier reads the same frames (Simulator.md stages 4 and 5).

### 11.5 Bodies moved by the fluid

The seam is already in the vendored Chrono and builds without CUDA: the
generic `Chrono_fsi` library (`ChFsiSystem`, `ChFsiInterfaceGeneric`,
depending on Chrono's core alone, checked in its CMakeLists). A fluid
solver is anything that implements `ChFsiFluidSystem`: it is handed the
bodies' states (`LoadSolidStates`), steps, and hands back the force and
torque on each (`StoreSolidForces`). So:
- Chrono FSI-SPH is one such, as it comes;
- an in-process backend of ours (SPlisHSPlasH) becomes one by a wrapper:
  poses in, forces out;
- a program (OpenFOAM) becomes one by a wrapper that exchanges the same
  two things each step over preCICE or files -- last, as sec 5.7 says.

The Assembly's Chrono backend owns the bodies in every case; a fluid
backend never owns a mechanism. One-way cases (walls fixed, or moved as a
kept run has them) need none of this, and come first.

## 12. The free-surface track, first

Ruled 2026-11-21: the first working result is a dam break in CAD parts.
These phases go ahead of F1 to F4; F0's toolchain work is shared.

- **S0. The toolchain, measured.** Each candidate backend run on its own
  dam break example on this box, outside FreeCAD: does it install here,
  how long a run takes at what resolution, what comes out. Decides the
  order of S2. No FreeCAD code.
- **S1. The frame of it.** `Mod/Fluid`: Study, the fluid at the start,
  the walls from the assembly's parts (Links and sub-assemblies as their
  shapes), a height and a pressure monitor; the neutral model (sec 11.1);
  the backend interface (secs 11.2 to 11.4); kept results; playback of
  particles or a surface in the 3D view on the Simulation panel's
  timeline. Tested with a backend of test data.
- **S2. The first backend, and the dam break.** A tank and a block of
  water made of parts; released; played back. Validation: the front's
  speed against Lobovsky's 1.56 sqrt(g H) and the others' range; the wall
  pressures' impulse and peaks within Lobovsky's bands; then Kleefsman's
  box (heights and pressures against the published data).
- **S3. The second backend**, on the same tests unchanged -- the proof
  that the interface is one.
- **S4. Parts moved by the fluid** (sec 11.5): a floating block at rest
  at its draught (Archimedes), then one dropped in; first on the backend
  where it is cheapest.
- **S5. Inlets**: a jet from a face onto a part, the force against the
  momentum's closed form, rho Q v.

### 12.1 S0 measured (2026-11-21)

All three candidates installed and ran a dam break of their own on this
box (i7-12700, 20 threads, RTX A2000 12 GB, WSL2), none needing sudo.
Everything is under `~/.cache/fluid`; no FreeCAD code. The cases differ
(each solver's own example), so the times say what a run costs, not which
solver is faster. Other sessions were running; these are not benchmarks.

| Backend | Install | Case | Size | Flow time | Wall time |
|---|---|---|---|---|---|
| OpenFOAM v2412, interFoam | conda-forge, own env, 1.1 GB | 2D damBreak tutorial | 2268 cells | 1 s | 2.9 s, 1 core |
| | | 3D, box in the flow, fixed mesh | 258048 cells | 1 s | 246 s, 8 processes |
| SPlisHSPlasH 2.19.1, DFSPH | PyPI wheel, 5.5 MB | DamBreakModel | 6859 particles | 2 s | about 3 s, 8 threads |
| | | the same, radius halved | 59319 particles | 2 s | 42 s, 8 threads |
| Chrono FSI-SPH (10.0.0) | conda CUDA 12.6 toolkit, 2.4 GB, then built from our submodule | demo_FSI-SPH_DamBreak | 16731 fluid + 13596 wall particles | 2 s | 70 s, GPU |

What went wrong on the way, each of which the workbench has to handle:

- **OpenFOAM's conda package runs serial only as installed.** Its
  libraries carry an RPATH of `sys-mpich`, the package ships the MPI
  layer in `lib/mpich-3.3`, so the dummy one loads and a parallel run
  stops with "The dummy Pstream library cannot be used in parallel
  mode". An RPATH beats `LD_LIBRARY_PATH`; a link `lib/sys-mpich ->
  mpich-3.3` fixes it. The download we offer must make that link (or
  preload the library), and the search must test a parallel run, not
  only find `interFoam`.
- **OpenFOAM writes a lot**: 2.1 GB for 50 frames of that 3D run with
  every field from 8 processes. The session must ask for the fields the
  study's results need and no more.
- **The 3D tutorial refines its mesh as it runs** (to about 180000
  cells from 32768) and took over 16 minutes of one core for 0.4 s of
  flow before it was stopped. Refinement stays off until asked for.
- **SPlisHSPlasH's wheel crashes on import here**: it bundles its own
  libGLX, libGLdispatch and libOpenGL beside the system's libGL, and the
  two dispatch libraries in one process jump through a null pointer.
  Pointing the bundled three at the system's made it run. In FreeCAD's
  process we would meet the same clash, so we build the library from
  source without its GUI rather than load the wheel.
- **SPlisHSPlasH on every thread is far slower than on a few**: the
  6859-particle run took 164 s on 20 threads with the box busy, and
  about 3 s on 8. The session sets the thread count; it never takes the
  default.
- **A resolution set after the scene is read gives nonsense** in
  SPlisHSPlasH (`--param particleRadius`: particles inside the walls, no
  end). The scene is written whole at the resolution wanted.
- **Chrono FSI-SPH built and ran first try**, CUDA found from the conda
  env by `-DCUDAToolkit_ROOT`; its demo steps at a fixed 1e-4 s, which is
  the 70 s.

The order of sec 13 stands. PyPI has SPlisHSPlasH wheels for Linux,
Windows and macOS arm64, which bears out "every machine".

### 12.2 S1 as built, step 1: the App side (2026-11-21)

`src/Mod/Fluid` (`BUILD_FLUID`, on by default), no Gui yet.

- **The model** (`App/Solver/Model.h`): sec 11.1 as plain structs in SI --
  walls and fluid volumes as triangulations, the space's box and its open
  sides, gravity, the times, one resolution, the monitors. `signature()`
  is a hash of all of it; `sampled()` gives the grid points inside a
  closed surface (crossings counted along z, so a cavity is left out) for
  the particle backends to start from.
- **The backend interface** (`Backend.h`, `Registry.h`): `Capabilities`
  (what the frames are -- particles, surface, fields -- and what it can
  do), `Availability` (can it run on this machine, why not, which
  version), a `Session` with `prepare()` and `run()` into a `FrameSink`
  that takes each frame as it is made and is asked whether to stop.
  `Registry::select()` gives the backend a study names, or for no name
  the first that is no test data and can run here -- never another in
  the place of one that is missing.
- **The backend of test data**, `FreeFall`: the fluid sampled at the
  resolution, every particle in free fall to the space's floor. Each
  frame has a closed form. Never chosen unless named.
- **The objects** (`Study.h`): `Fluid::Study` (a group: `Walls`,
  `TimeEnd`, `OutputInterval`, `Gravity`, `Resolution` -- 0 is a
  twentieth of the fluid's smallest side --, `Backend`, `Results`,
  `Status`), `Fluid::InitialFluid` (`Volume`, `Density`, `Viscosity`;
  water at 20 degrees by default) and `Fluid::Monitor` (`Kind`: Height or
  Pressure, `Point`). A wall or a volume is taken as the shape it shows
  where it stands, so a Link is a wall as its copy.
- **The run** is in a thread of its own: `start()`, `getProgress()`,
  `cancel()`, `finish()`; `run()` is the first and the last. A run that
  fails or is cancelled keeps nothing and leaves the results before.
- **Kept results** (`ResultsArchive.h`): a zip in the study's `Results`
  (a blob of the document), `index.json`, `times.npy`, `monitors.npy` and
  one `frames/NNNNNN.points.npy` per frame (float32, mm; a surface's
  frames also `.triangles.npy`), which numpy reads as they are. Unlike
  the Assembly's, a frame is written as the run makes it and read only
  when asked for (`getFrame(i)`): a run's frames do not fit in memory
  together. `isStale()` compares the kept signature with the study's
  model now. Objects are named without the document, so a file saved
  under another name finds its monitors.
- **Tests**: `Fluid_tests_run` (9) and `TestFluidWorkbench` (15), all
  against closed forms on `FreeFall`.

### 12.3 S1 as built, step 2: the workbench (2026-11-21)

In Python, with no Gui library of its own yet.

- **The workbench** (`InitGui.py`, `FluidCommands.py`): Create Study (the
  solids selected are its walls), Fluid at the Start (the solids selected
  are full of fluid; shown seen through), Height Monitor and Pressure
  Monitor (at the point picked), Run and Play Back (the study's panel).
  The study worked on is the one selected, a selected child's, or the
  document's only one -- never a guess between two.
- **The panel** (`TaskFluidStudy`): the solver -- every registered
  backend, one that cannot run here marked and its reason as the tool
  tip, and "the first that can run here" --, the resolution (0 shown as
  Automatic), the end time and the frame interval; Run, which becomes
  Cancel, with the frames and the time made so far; then the kept
  results: how many frames, from which backend, whether they are of the
  study as it was before a change; Play and the timeline; each monitor's
  value at the frame shown.
- **A frame in the view** (`FluidPlayback.py`): `Frames` reads a kept
  frame when it is shown; `FrameView` draws it by its kind -- particles
  as points of a size on the screen, a surface as triangles seen from
  both sides -- in one Coin node under the view's scene graph, replaced
  frame by frame. While frames show, the solids the fluid started in are
  hidden; closing the panel brings them back.
- **Tests**: `TestFluidWorkbench` 23 (was 15): the frames by time, the
  monitors' rows, the study chosen, and the drawn node's points and
  triangles; the workbench driven in the GUI by a script (commands,
  panel, run, play) under `~/.cache/fluid/gui`.

Not yet: particles drawn as spheres or as a surface made from them, a
plot of the monitors, saving the playback as a video, and drawing by the
renderer rather than Coin (so the frames reach the browser viewer). The
manual's page waits for S2: on the test data the water falls through the
tank's floor, which is nothing to show a user.

### 12.4 S2 as built: OpenFOAM, and the dam break (2026-11-21)

- **The case** (`App/Solver/OpenFoamCase.h`): `makeCase()` writes a model
  as interFoam's case, text only -- a background mesh of the space's box
  at the resolution (blockMesh), the walls' STL files and snappyHexMesh's
  dictionary cutting the mesh around them (no refinement, no layers yet),
  the fluid's volumes as STL and setFields filling the cells whose
  centres are inside them, water's properties from the first volume and
  air at 20 degrees, laminar, the space's open sides a total-pressure
  patch and the rest walls. The time step is the solver's, held to a
  Courant number of 0.5.
- **What is asked of the solver, and no more**: the free surface (the
  half-full iso-surface) at each output time, and the monitors at every
  step -- pressure by `probes`, height by `interfaceHeight`. The fields
  are kept for the last time only. The prototype's 1 s of Lobovsky's tank
  (144900 cells, 100 frames) left 73 MB in its case, where S0's tutorial
  left 2.1 GB.
- **The monitors have a time base of their own** (`FrameSink::sample()`,
  `samples.npy`, `MonitorTimes`): a solver reports them as often as it
  steps. Measured first: sampling at the frames (10 ms) or at every step
  (about 1 ms) gave the same peaks on Lobovsky's wall here, 39.4 against
  40.6 mbar, so the low peak below is not a sampling matter; the finer
  base is kept because sensors are compared at that rate.
- **The backend** (`OpenFoamBackend.h`): each step a process of its own
  under bash, in a process group that Cancel ends whole (mpirun and the
  solvers under it), in an environment without this program's library
  paths. While interFoam runs, the frames it has finished writing and the
  monitors' new rows are handed on, so the panel's progress moves and a
  cancelled run stops within the poll. A step that fails keeps its case
  and says where, with the solver's own error. Above some twenty thousand
  cells a process, up to 8 and half the cores, the case is decomposed and
  run under MPI (the preference `Mod/Fluid/Processes` sets it).
- **Found, never shipped** (ruling 4): the preference
  `Mod/Fluid/OpenFoamPath` (a folder or an `etc/bashrc`), the
  environment's `FLUID_OPENFOAM_PATH`, the environment's own PATH, the
  workbench's download folder, then `/usr/lib/openfoam`, `/opt` and
  `~/OpenFOAM`. A conda prefix is activated without conda. Only the ESI
  line (v2012 on) is taken: the Foundation's dictionaries differ. An
  install whose programs load the serial MPI stand-in is run on one
  process. Not found, the backend says where it looked, the panel shows
  it under the solver, and offers **Download OpenFOAM** (`FluidOpenFoam.py`,
  Linux): conda-forge's package into the workbench's own folder by a
  conda tool found here, or by micromamba fetched and checked against its
  published sum; then the package's parallel layer is mended (S0's
  finding) and the backends looked for again. Run for real here into a
  fresh profile: found at once, and the dam break test passed on it.
  Windows (WSL) and macOS (a container) are not driven yet.
- **`OpenTop`** on the study: the space's side against gravity is open to
  the air, by default.

Measured through the workbench, the tank a CAD part:

| | here | Lobovsky 2014 |
|---|---|---|
| front speed, 10 mm cells, 144900 cells | 1.66 sqrt(g H) | 1.56; others' 1.3 to 1.7 |
| peak at 3 mm | 40.5 mbar | 91.4 median, 75 to 131 |
| peak at 15 mm | 42.2 | 57.5 |
| peak at 30 mm | 41.4 | 43.8 |
| peak at 80 mm | 18.7 | 30.2 |

1 s of flow in 201 s on 7 processes. On a slice of the tank 20 mm wide
with 5 mm cells (the prototype's case, sides slipping) the peaks were
44.6, 58.9 and 45.2 mbar: the sensors at 15 and 30 mm at the experiment's
medians, the lowest still at half. The same slice at 2.5 mm, one cell
wide (154560 cells, 0.6 s in 4017 s on 4 processes):

| slice's cells | 3 mm | 15 mm | 30 mm | front |
|---|---|---|---|---|
| 5 mm | 44.6 mbar | 58.9 | 45.2 | 1.72 sqrt(g H) |
| 2.5 mm | 54.4 | 64.1 | 45.9 | 1.73 |
| experiment's median | 91.4 | 57.5 | 43.8 | 1.56 |

The peak at 3 mm rises with the mesh and has not settled: +22% for cells
half the size, where the sensor at 30 mm moved 2%. It is a matter of
resolution at the floor's corner, at least in part; at 2.5 mm it is at
60% of the median and below the experiment's band. Not chased finer: a
user's case is a part in the flow, which the next test is. **Open**:
what is left at the corner once the mesh is fine enough (the air is
incompressible here, and nothing refines the mesh at a wall). The
water's volume in the mesh is within 1% of the solid's when the solid's
faces fall on cell faces (cells are in or out by their centres).

**Kleefsman's box** (SPHERIC test 2, the benchmark's own data,
`test_case_2_exp_data.xls`), through the workbench: the tank and its box
one CAD part, 20 mm cells (431520), 6 s of flow in 4164 s on 7
processes. Pressures on the box's face towards the water (P1 to P4,
lowest first) and on its top (P5 to P8), over the 6 s:

| | arrives (s) | peak (Pa) | impulse (Pa s) | rms (Pa) |
|---|---|---|---|---|
| P1 | 0.405 (exp 0.395) | 10644 (exp 11225) | 12701 (exp 13392, -5%) | 512 |
| P2 | 0.420 (0.415) | 8447 (7886) | 10478 (10958, -4%) | 384 |
| P3 | 0.440 (0.425) | 4613 (6492) | 8523 (9496, -10%) | 484 |
| P4 | 0.475 (0.435) | 2940 (7198) | 5199 (7092, -27%) | 779 |
| P5 | 0.995 (1.095) | 2826 (1984) | 2807 (2804, 0%) | 470 |
| P6 | 0.995 (1.065) | 2578 (1860) | 2820 (3027, -7%) | 390 |
| P7 | 1.115 (1.070) | 2497 (2024) | 2696 (3338, -19%) | 438 |
| P8 | 1.105 (1.065) | 3196 (2082) | 2696 (2933, -8%) | 503 |

Water heights, the rms difference over the 6 s as a share of the
experiment's peak: 10% behind the box (0.496 m), 8% (0.992 m), 10%
(1.488 m), 3% in the reservoir (2.638 m). The second wave, back from the
far wall, reaches the box at 4.8 s here and 4.7 s there.

- The lower half of the face is close in peak and impulse. P4, a cell
  from the box's top edge (20 mm cells, the sensor 20 mm down), misses
  the first peak: 2940 Pa for 7198. The top's sensors get the impulse
  within 19% but arrive early and spike where the experiment rises
  slowly. Both are what 8 cells across a box would give; not run finer
  yet.
- **The data's H1 and H3 columns are the figure's probes the other way
  round**: its H1 rises at 0.2 s and its H3 at 1 s, and water cannot be
  behind the box (0.496 m) before it is half a metre from the gate
  (1.488 m). They are compared that way.
- **The water started 10 mm high**: 0.55 m is 27.5 cells of 20 mm, and a
  cell is in or out by its centre, so the column was 0.56 m (2% more
  water). A fluid whose faces do not fall on cell faces is set to the
  nearest cell; partly filled cells at the start are not written yet.
- Heights come back in the document's length unit (mm), pressures in Pa.

Scripts and data: `~/.cache/fluid/kleefsman` (kleefsman.py, compare.py),
`~/.cache/fluid/proto` for the slices.

Known limits: a wall thinner than a cell is not resolved; a background
cell's centre exactly on a wall's face (walls half a cell thick, aligned
with the space's box) leaves the mesher an even choice; turbulence is
off; one liquid; no refinement at the walls; the water at the start is
whole cells.

- **Tests**: `Fluid_tests_run` 15 (the case's files, the surface and the
  tables read back); `TestFluidWorkbench` 30, two of them a dam break and
  a cancel run on OpenFOAM where there is one (`FLUID_OPENFOAM_PATH` in
  the gate here), skipped elsewhere.
- **The manual**: `fluid/study/dam-break`.

### 12.5 S3 as built: SPlisHSPlasH, the second backend (2026-11-21)

The same study on particles, and the same tests asked of it.

- **A program of ours runs it, not this process.** Sec 11.3 had
  SPlisHSPlasH stepped in process. It is built as C++11 against its own
  bundled Eigen 3.4, with its own definitions and vector instructions;
  FreeCAD's Eigen here is 5 and needs C++14, the solver's parts do not
  compile as C++17, and its simulation is one object a process. So
  `FluidSplish` (`src/Mod/Fluid/Runner/SplishRunner.cpp`) is compiled as
  the solver is and linked with it, and the backend runs it over a
  folder: `case.txt`, the particles as raw points, lines on its output
  for frames, monitors and errors (`SplishCase.h`). A run that dies takes
  no document with it, and nothing of the solver's is in FreeCAD's
  process. It needs no shell: Windows is not shut out by how it is run.
- **Driven with no scene file**: the fluid's particles, the walls'
  particles, DFSPH, the standard viscosity at the liquid's own value,
  gravity; the solver's step limit from the speeds, and a longest step
  of our own (below).
- **The walls are particles the workbench lays** (`Splish::boundaryOf`),
  one sheet behind every face the fluid can reach, of the parts and of
  the space's closed sides: a grid of 1.5 radii in each face's plane, a
  row along each crease. Two rules decide what stays: a particle is deep
  enough (no fluid at it nor within the distance of it in its plane),
  and fluid can rest against the wall in front of it or within the
  distance of there. So a sheet stops short of an edge the fluid goes
  round, and runs on past an edge where the face ends against another
  part.
- **The distance behind the face is 1.2 radii, measured**: with the
  sheet there the layer of still water against the wall has the rest
  density at the start (999.0 for 998.2); at 1.0 it is 12% over, and the
  first step throws the water off the wall at 2.6 m/s.
- **Parts that only touch**: a tank of five plates lost two thirds of a
  dam break's water in 1.5 s along its corners, where no part has a
  corner for a sheet to turn. With the second rule the plates' sheets
  meet behind the corner the parts make together, and it loses none.
- **The longest step follows the resolution**: no longer than gravity
  takes to move a particle a hundredth of the spacing. At the solver's
  own 5 ms a tank of still water at 5 mm flew apart (16000 particles,
  201 left): the solver's limit from the speeds says nothing of water at
  rest.
- **A frame is the first step at or past its time**, and says its time.
  Cutting a step short to meet the time exactly made pressure spikes of
  1e6 Pa: the solver's pressure is what undoes a step's compression,
  over the step's square.
- **Monitors.** A height is the particles in a column over the point, as
  a depth, the column without an edge (with one, the depth was 4% out by
  where the line stood among the particles). A pressure on a wall is the
  fluid's push on the wall's particles around the point, along the
  wall's normal, over their area -- the workbench finds the nearest face
  within the resolution and hands its normal over. The solver's own
  pressure at the particles against a wall read half as much again as
  the water's weight at a floor; the push reads the weight. A pressure
  in the open fluid is the solver's own, weighted by the kernel.
- **A particle that leaves the space is gone**: parked far off and held,
  since the solver cannot take one out.
- **Found, or said missing**: the preference `Mod/Fluid/SplishPath`, the
  environment's `FLUID_SPLISH_PATH`, then `bin/FluidSplish` beside
  FreeCAD. `Mod/Fluid/Threads` sets the threads (8 at most by default,
  S0's finding).
- **Built behind `BUILD_FLUID_SPLISHSPLASH`** (off by default), the
  solver found one of two ways. The package of `splishsplash-feedstock`,
  in the environment or named by `SPlisHSPlasH_DIR`: its CMake package
  carries the solver's definitions, its bundled Eigen and the vector
  instructions it was compiled with. Or a tree it was built in by hand:
  `FLUID_SPLISHSPLASH_SOURCE`, `FLUID_SPLISHSPLASH_BUILD`
  (`-DSPH_LIBS_ONLY=ON -DUSE_PYTHON_BINDINGS=OFF
  -DEIGEN3_INCLUDE_DIR=<source>/extern/eigen`, then `ninja SPlisHSPlasH`).
- **The feedstock** (ruled 2026-11-21: one of our own; none exists, on
  conda-forge or elsewhere) answers the two things that stood between
  the solver and a package. Its build fetches Discregrid, CompactNSearch
  and GenericParameters from GitHub as it builds: the recipe pins the
  three as sources and builds them first. It compiles with
  `-march=native`: the recipe sets `CI_BUILD` and asks for x86-64 with
  AVX2 and FMA. The recipe's build script was run by hand into a prefix
  of its own, the runner built against that package, and the workbench's
  35 tests pass with it. Not yet done: a run through `rattler-build`,
  Windows and macOS, a repository and a channel upload.

Still water, a tank 200 x 100 with 100 mm of it, through the workbench;
the mean over 0.2 to 0.5 s as a share of the water's weight above:

| spacing | depth | floor | wall, 80 mm down | in the water, 50 mm down |
|---|---|---|---|---|
| 10 mm (2000 particles) | 100% | 99% | 100% | 100% |
| 5 mm (16000) | 101% | 100% | 99% | 100% |
| 2.5 mm (128000, 179 s) | 101% | 100% | 100% | 100% |

Lobovsky's tank (sec 12.4's set-up), 1 s of flow:

| | SPlisHSPlasH 10 mm | OpenFOAM 10 mm | experiment |
|---|---|---|---|
| time taken | 28 s, 8 threads | 201 s, 7 processes | |
| front speed | 1.76 sqrt(g H) | 1.66 | 1.56; others' 1.3 to 1.7 |
| peak at 3 mm | 47.0 mbar | 40.5 | 91.4 median |
| peak at 15 mm | 56.5 | 42.2 | 57.5 |
| peak at 30 mm | 47.5 | 41.4 | 43.8 |
| peak at 80 mm | 15.8 | 18.7 | 30.2 |

At 5 mm (216000 particles; 832 s with two other runs on the box): front
1.76, peaks 74.8, 77.0, 45.6 and 16.5 mbar. The peak at 3 mm rises with
the resolution as OpenFOAM's does and is nearer the experiment at 5 mm
than OpenFOAM's slice at 2.5 (54.4); the one at 15 mm goes over the
median (the experiment's band was not looked up for it). The front is
fast on both solvers. The peaks are of one run each: a second run of a
smaller case moved its peak by 4%.

Kleefsman's box (sec 12.4's set-up), 20 mm, 6 s of flow in 591 s on 8
threads with two other runs on the box (OpenFOAM: 4164 s):

| | arrives (s) | peak (Pa) | impulse (Pa s) |
|---|---|---|---|
| P1 | 0.415 (exp 0.395) | 11274 (exp 11225) | 11476 (exp 13392, -14%) |
| P2 | 0.435 (0.415) | 7813 (7886) | 9900 (10958, -10%) |
| P3 | 0.455 (0.425) | 3943 (6492) | 7510 (9496, -21%) |
| P4 | 0.500 (0.435) | 1637 (7198) | 3114 (7092, -56%) |
| P5 | 1.480 (1.095) | 1351 (1984) | 1167 (2804, -58%) |
| P6 | 1.460 (1.065) | 2046 (1860) | 2286 (3027, -24%) |
| P7 | 1.480 (1.070) | 2571 (2024) | 2256 (3338, -32%) |
| P8 | 1.480 (1.065) | 2474 (2082) | 1801 (2933, -39%) |

Water heights, rms over the 6 s as a share of the experiment's peak: 9%,
7%, 8% and 5% (OpenFOAM: 10%, 8%, 10%, 3%). The face's lower half is as
good as OpenFOAM's in its peaks and lower in its impulse; the top of the
face and the box's top are worse: the water is on the top 0.4 s late and
a third to a half short in impulse. The box is 8 particles high.

Known limits, measured:

- **A wall is soft by about half the spacing.** A particle pressed on a
  wall rests with its middle near the wall's face (a quarter radius from
  it in still water, up to 0.12 of the spacing past it in a strike), not
  a radius from it.
- **Still water takes a quarter second to settle** at 10 mm, its surface
  moving 4 mm meanwhile (one particle 8.5).
- A wall thinner than 1.2 radii gets no particles; the walls' particles
  are found by asking, for each, whether places near it are inside a
  part -- every part's every triangle: slow for parts of many triangles.
- One liquid; no air; no moving walls yet; the pressure's peaks are of
  one run (the solver is not repeatable bit for bit across threads).
- The solver's own boundaries from a distance field (its default) are
  not used; they may hold a wall's place better and are untried.

- **Tests**: `Fluid_tests_run` 23 (was 15): the walls' particles of a
  closed space and of plates that touch with no hole anywhere, the
  fluid's particles, the case's files, the runner's lines.
  `TestFluidWorkbench` 35 (was 30). The dam break and the still water
  are one test each for every backend (`FluidTests/DamBreak.py`,
  `StillWater.py`): the backend's name and what its frames are is all a
  test class says. Plus the plates on SPlisHSPlasH.
- **The manual**: `fluid/study/particles`.

### 12.6 Particles drawn as water (2026-11-21)

A frame of particles was drawn as points. It is now drawn, by default, as
the closed surface around them, and that surface is a body of water to the
bgfx renderer.

- **The surface** (`App/ParticleSurface`, `Study.getSurface(index)`): each
  particle adds a weight `(1 - q^2)^3` to a grid of half the spacing, the
  sum scaled to 1 deep inside particles a spacing apart; the surface is
  where it is a half, which against a flat face of particles is half a
  spacing past their middles, the fluid's edge, whatever the reach. Cut by
  marching tetrahedra (six a cell about one diagonal, so neighbours agree
  and the surface is closed), a point for every grid line it crosses, a
  normal a point from its triangles by their area.
- **A long reach, and drops.** A reach of 1.4 spacings showed every
  particle of a moving fluid: on a block of them each a third of a
  spacing off its place the surface was 7% more than the block's and its
  top faced up by 0.90 of its area. With 2 spacings it is under 5% more
  and over 0.97. But a particle alone rises only to 0.2 with it, and a
  strand of three to 0.36: thrown water would be gone. So every particle
  the surface does not hold (the long field at its own place is under a
  half) is a drop, and adds a second, short field (reach 1.2 spacings),
  scaled so that a particle alone is a ball 0.45 of a spacing in radius:
  two a spacing apart run together, two 2.5 apart do not. Only such
  particles add it -- added wherever the long field was weak it swelled
  the body's own face. The crossing on a grid line is found on the cubic
  through the two nodes' values and slopes, not the straight line (a drop
  is a node or two wide, and came out a quarter too small), and a point's
  normal is the field's slope there, not its triangles': a drop of a few
  triangles is lit as a ball. Tried before this and dropped: a ball of 20
  or 80 triangles a particle, as water (thousands of bodies of water a
  few pixels each were a haze over the whole tank) and then as pale lit
  balls (the user: "doesn't even look like liquid").
- **Spray** (2026-11-22). With every particle in the surface the height
  of a splash was still a cloud of separate specks: at 5 mm the thrown
  water is one particle wide, further apart than drops run together,
  and no surface over single particles is a sheet. What other renderers
  do (Blender, Houdini; Ihmsen et al. 2012 triangulate "neglecting
  isolated particles") is treat such particles as a layer of their own.
  So `surfaceOf` takes `sprayBelow`: a particle whose long field at its
  own place is under that many times what a particle alone has (itself)
  is left out of the surface and handed back as spray. `SprayBelow` is
  2.5: one alone (1), a pair a spacing apart (1.42), three in a row are
  spray; a clump of four and more is a drop. In the dam break at 5 mm
  that is 14% of the particles at the height of the splash (13333 of
  96000 at 0.60 s) and next to none before and after. The view draws
  them as mist: unlit pale points one pixel in size, three quarters seen
  through. Left out and not drawn at all the body is as clean but the
  thrown water simply vanishes.
- **Cohesion in the solver, tried for the same end** (2026-11-22): the
  pull between particles of Akinci et al. 2013, `cohesion <k>` in the
  runner's case, from the preference `Mod/Fluid/Cohesion` (0, off). At
  the solver's own 0.05 the splash is as without; at 0.25 it gathers in
  clumps and strands, and 8% are spray where 14% were. But the peak
  pressure on the block moves from 3305 Pa to 3665 (0.05) and 3684
  (0.25), the level at the end from 33.9 mm to 33.0 and 30.4, the run
  from 225 s to 232 and 256: it is not the validated run, and the look
  did not need it once the spray was a layer. Kept as it is, off; a
  setting of the study when there is a use for it. The solver's own
  method is not used: it works out the wall's kernel even with the pull
  to the walls at nothing, a fourth root that is of a number a rounding
  below zero when a particle is at the kernel's edge, and one run in
  four at 10 mm was not-a-number from some step on (and ran its hour to
  the end and said Done). The runner has the force itself, less the wall
  part (twelve runs of twelve whole), and now stops with an error at the
  first step whose particles are not numbers.
- **The walls** (2026-11-25). The user, of the mechanism's video: "Water
  near surface looks discontinuously poping." Measured on the hinged
  bar's frames 10 ms apart, as height maps of the top on a 2.5 mm raster:
  2.5% of the cells within 5 mm of the tank's walls changed by more than
  2 mm from one frame to the next, 2% along the bar (up to 22 mm), 0.01%
  in the open water; and 21 to 28 particles of the still water were spray,
  all at the waterline against a wall or the bar. Beside a wall half of
  what is about a particle is the wall's, so the field read low there and
  hovered about the level: the surface dipped to the particles, and the
  ones at the top flipped between body, drop and spray as they jiggled.
  Now `surfaceOf` is given the walls, as points half a spacing apart with
  the normal out of the solid (`wallPointsOf`), and a particle within
  reach of a wall whose foot is on it has its mirror image across it in
  the field -- across two or three at once in a corner -- on the water's
  side of those walls alone, so nothing grows inside a solid or leaks
  through a thin one. `Study::wallPointsAt` takes them from the model
  once per results and spacing, a moved part's where the frame has it
  (`Study.getWallPoints(index)`). Against the tank's walls the cells
  changing by more than 2 mm went to 0.01%, the spray of still water from
  about 26 particles to 1; in a test tank the top along the walls came
  from 1.2 mm below the open top to 0.09, and the volume's worst change
  between frames of jiggled still water from 3.77 of a spacing's cube to
  1.23. Along the bar what is left is real at this spacing: near its tip
  its top face is within a millimetre of the water's level at 17 deg, so
  a film one particle thick comes and goes on it, and the line where the
  two meet moves three times as far as the water does. A foot "on" a
  wall was first one within three quarters of a spacing of a wall point,
  which takes in feet past the wall's edge: a particle out past the
  bar's end, bobbing a millimetre about the plane of its top, was
  mirrored down across the top whenever above it, and heaped water up
  to 4 mm high over the end -- there one frame, gone the next, with a
  glint on its side. The points are half a spacing apart on triangles
  of at most that side, so a foot on the wall is within 0.29 of a
  spacing of one: now the nearest point of each wall is taken, the
  mirror image is whole to 0.3 of a spacing and fades out by 0.45, and
  the water keeps half a spacing off a wall. In a test of that particle
  stepping a fifth of a spacing up across the plane, the volume's change
  went from 0.43 of a spacing's cube to 0.053. What is left at the tip
  is the water's own: the particles past the end sit 1 to 1.5 mm above
  the open water's top layer and bob a millimetre. 47 ms a frame
  for the bar's tank.
- **The spacing** is kept with the results (`spacing` in index.json, mm);
  results kept before it take the study's resolution as it is now.
- **Cost**, the dam break of sec 12.5 at 5 mm: 0.4 to 0.6 s a frame, 450000
  to 580000 points (0.75 s and a million points with every particle in
  the surface).
- **In the view** (`FluidPlayback.FrameView`): the surface with its
  normals under an `SoFCRenderMaterial` node saying `water TRUE`, found
  by name, so the workbench needs nothing of the renderer. Coin draws it
  as a smooth lit body. The bgfx renderer draws it as water when its
  water surface is on -- checked on screen, no renderer change needed.
  The spray is points of its own under the same root.
  The panel's "Particles as a surface" (preference
  `Mod/Fluid/ParticlesAsSurface`, on) switches back to points.
- **What the look needs of the renderer's settings**, found by trying:
  `View/RenderCache` 3 and `View/Render/Type` "bgfx - OpenGL";
  `WaterSurface`; `Volumetric` AND the view's `Render_Light`, without
  which the water has no depth tint at all (the tint by depth runs only
  with the volumetric pass, and that only with the scene light);
  `VolumetricDensity` small (1e-6: at 0, automatic, the air itself is
  hazy at this size); `WaterAbsorption` about 0.02 (the default 0.2 is
  for a pool seen in metres and makes 100 mm of water opaque blue);
  `WaterPlanarReflection` off (a splash has no plane to mirror about);
  `WaterWaveStrength` 0 (the ripples are a pool's, the surface here has
  its own shape). The workbench sets none of these: they are the user's.
  Tried further and kept for the manual's pictures: the shadow soft and
  light (the view's `RenderShadow_SmoothBorder` 60,
  `RenderShadow_Transparency` 0.75) with the light from nearly overhead
  (`Render_LightDirection` (-0.25, 0.35, -1)) -- the tank is drawn four
  fifths clear and still casts a whole shadow, which was the heaviest
  thing in the picture; the water (0.10, 0.45, 0.80) at absorption 0.012
  -- (0.40, 0.70, 0.90) at 0.008 and in-scatter 0.8 since 2026-11-25, below.
- **The colour by depth** (2026-11-25). The user: "tune down the water
  color and if possible, make color follow absorption law so that thuinner
  file is nearly transparent". The renderer's water shader did follow
  Beer-Lambert, over the column from the surface to the water's back face,
  but a film over a part was tinted as much as the open water: it laid a
  fifth of the water's colour on whatever the depth, and its back face is
  the FARTHEST of the water along the ray -- behind a part standing in
  the water, the pool's floor. The column now ends at the first opaque
  surface behind the water (the prepass depth, which holds opaque fills
  only), and the fixed tint is left to where the depth is not known
  (tests/gui/water-film-is-clear.py: a plate 2 under the surface of 56 of
  water moved a channel 0.411 of the 0.506 the open water did; now
  0.041). Tried at the hinged bar's frames, the same settings first, then
  less absorption at the old colour (the water went grey: less of it
  absorbed lets the dark floor and the shadow through, and the in-scatter
  fell with it), then paler colours: (0.40, 0.70, 0.90) at absorption
  0.008 and in-scatter 0.8 kept for the manual, light blue and the parts
  in it seen; (0.55, 0.80, 0.95) at 0.010 and 0.6 drifted grey-green.
  `FluidPlayback.WATER` is the new colour; the absorption and in-scatter
  stay the user's settings, which the manual's scripts set.
  Tried and dropped: the water as a glass body of index 1.33 (grey, no
  colour by depth), the tank as glass (the block behind it is displaced
  out of recognition), bloom and the sun's disc (no visible change).
- **Cycles** (tried 2026-11-21; `BUILD_CYCLES` was off in this box's
  tree and its three libraries not in the environment: installed as
  docs/DevEnvironment.md says, at the versions it names, nothing else
  moved). The path tracer leaves a body of water out, by design
  (docs/CyclesIntegration.md, "Skipped"), so the surface goes to it as
  glass: the same node saying `water FALSE glass TRUE glassIOR 1.33
  glassDensity 0.01`. With the colour and the tank of the renderer's
  picture the water came out dark and looked solid; a paler colour
  (0.55, 0.80, 0.95) and the tank nine tenths clear gave clear blue
  water. CPU only here (no nvcc): 1280 x 720, 64 samples, denoised, about
  22 s a frame of 700000 triangles; 256 samples 46 s. No shadow on the
  ground, and the water's floor is lit by the environment alone. The
  workbench does not switch the node itself: the manual's script does.
  It draws no points, so no mist: the water alone, which with the
  spray out of the surface is a clean body (11.6 s a frame at 64
  samples, a million triangles).
- **Open**: OpenFOAM's frames are an open sheet (the surface between water and
  air, not closed against the walls) and stay drawn as they were; the
  settings above could be offered as one switch.

### 12.7 S4 as built, step 1: a free part in the fluid (2026-11-23)

Decided here, not ruled: S4 comes in two steps. Step 1 is a part with no
joint -- it floats, sinks, is pushed -- and the particle backend moves it
itself, inside its runner. Step 2 is a part of a mechanism, where Chrono
owns the bodies and the fluid backend exchanges poses and forces with it
(sec 11.5). Step 1 needs none of the exchange and gives the tests their
closed form (Archimedes), so it is first; nothing in it stands in the way
of step 2, which replaces the runner's own integration by Chrono's.

- **The object**: `Fluid::FreeBody`, a child of the study: `Part` (a
  link) and `Density`. A part is a wall or a free body, not both; no
  part, no density, or a part also in `Walls` is an error of the model.
  Command `Fluid_AddBody`: the density from the part's material if it has
  one, else asked for; the part is taken out of `Walls`.
- **The model**: `WallMotion::Free`, with `MassProps` (mass, centre,
  inertia about the centre, from the shape by `BRepGProp`), and
  `freeWalls(model)`. The signature takes the mass properties to nine
  digits: a shape read back from a file gives values that differ in the
  last places, and the kept results were stale after every reload.
- **The capability** (sec 11.2): `freeBodies`. A study with a free body on
  a backend without it does not start: "<backend> cannot move a part by
  the fluid". OpenFOAM has it off (a moving mesh is its own piece of
  work); SPlisHSPlasH on; the test backend on (a free wall falls
  g t^2 / 2 down to the floor of the space).
- **Results**: each frame carries a `Motion` for each free body
  (translation and rotation from where the part stood at the start), kept
  as `bodies.npy` (frames x bodies x 7, mm and a quaternion) beside the
  particles. Python: `getResults()["Bodies"]`, `getFrame(i)["Bodies"]`
  (placements), `getBodies(i)`. Playback sets the parts' own `Placement`
  for the frame shown and puts them back on leaving, before a new run and
  before other results are loaded.
- **SPlisHSPlasH**: the body is sampled as the walls are (a sheet behind
  every face, a particle at each corner) and written to the case as
  `body` lines with its mass properties. In the runner it is a dynamic
  rigid body of ours: after each step of the solver the force and torque
  on its particles are read (Akinci's boundary handling gives them), the
  body is stepped (semi-implicit Euler) and its particles moved.
- **Against the walls**: SPlisHSPlasH has no contact between bodies, so
  the runner has a stand-in until Chrono does it: a spring and damper
  where the body's particles come within reach of a fixed wall's, and a
  drag of the water film in a band beyond that. It holds the body ONE
  PARTICLE'S WIDTH off the wall, the layer of water staying between them.
  Letting the faces touch was tried first and dropped: one landing in
  five flipped the block and threw 118 to 213 particles out of the tank;
  with the gap, twelve landings in twelve were calm and lost none.

Measured (SPlisHSPlasH, a block 60 x 60 x 40 in a tank 120 x 120, water
60 deep, 5 mm):

| case | expected | measured |
|---|---|---|
| half the water's density, put at its draught | underside at 39.96 | 39.24 in the mean after 0.5 s (0.7 deep, 3.6% of the draught) |
| the same let go 10 above the water | 44.97 (the water rises by what it pushes aside) | 44.78 in the mean after 1 s, still moving 2 each way |
| twice the water's density | on the floor | 4.8 to 4.95 above it (the gap), leaning up to 2.6 deg |

At 10 mm the floating block was 6 to 10 off its draught: a body needs
some eight particles across its least side, and the study does not check
that yet.

Tests: `FluidTests/Floating.py`, written for every backend that has the
capability, as the dam break is; the C++ tests cover the model, the
archive, the case writer and the test backend's fall. Scores: C++ 28 ->
31, Python 37 -> 50.

**Limits, all of step 1**: a body rests a particle's width off a wall; no
friction against the walls; two free bodies do not meet each other; no
joints. All four go with step 2, Chrono's contact and mechanism.

### 12.8 S5 as built: inlets, and the force on a part (2026-11-23)

The fluid comes in through a flat face, and a monitor reports what the
fluid presses a part with. On the particle backend and the test backend;
OpenFOAM has neither yet, and says so in place of running.

- **The object**: `Fluid::Inlet`, a child of the study: `Face` (one flat
  face of a part, a link with its sub-element), `Velocity` (the same all
  over the face, square to it, out of the solid the face is of),
  `Reversed`, `Density` and `Viscosity` (water's), `StartTime` and
  `EndTime` (an end not after the start is the run's). No face, an edge,
  no speed and a face that is not flat are errors of the model. Command
  `Fluid_AddInlet`: on the faces picked, the speed asked for.
- **The force**: a third kind of `Fluid::Monitor`, `Force`, with `Part`
  (one of the study's walls) and `Direction`: the fluid's force on the
  part along the direction, N. Command `Fluid_AddForceMonitor`, on the
  walls selected; the direction is the way the study's first inlet sends
  its fluid, or against gravity.
- **The space**: `OpenSides` on the study, beside `OpenTop`: the space's
  other sides are open too, the one gravity points to with them, and
  what leaves is gone -- what a jet in the open needs. Without gravity no
  side is the top and `OpenSides` is all six.
- **The model**: `Inlet` (the face as triangles, direction, speed,
  material, start, end) in `Model::inlets`; `MonitorKind::Force` with the
  wall's place and a direction. A study needs fluid at the start or an
  inlet, and may have both. The liquid is the first volume's, or with none the
  first inlet's (`liquidOf`). The signature takes the inlets only when
  there are any, so the kept results of every study without one stay
  theirs.
- **The capabilities** (sec 11.2): `inlets` and `forces`. The test
  backend sends a layer of points from the face each time the last has
  gone the resolution, each in free flight, and reports as the force the
  momentum the inlets bring a second.
- **SPlisHSPlasH**:
  - The face is sampled as one layer of particles, a grid of the
    resolution in the face's plane along its longest edge and centred on
    it (`inletOf`), the places whose middles are on the face; a face of
    less than half a particle's is too small. The case has an `inlet`
    line and `inlet.<k>.points`.
  - The runner puts a layer on the face each time the last has gone a
    particle's width, placed as far on as it is late, and carries the
    fluid within a kernel's width before the face at the inlet's speed
    whatever presses on it, so that what is past that has fluid behind it
    and not a void. Particles come from the ones that left the space
    first, then from ones kept for the inlets when the fluid was made
    (as many as the inlets can send in the run).
  - The solver's own emitters were not used: they are rectangles and
    circles only, and they have a fault that was found by doing the same
    -- a particle is left where it is for the step in which it comes out
    of the carried stretch, the layer behind runs into it, and the jet
    comes apart from there on (measured: its front a half faster than it
    was sent, the jet half as wide again before the plate, the force on
    the plate 30% over). Moved in that step too, the jet stays the grid it
    was sent as, at the speed it was sent.
  - A wall a force is asked of is a body to the solver, one that is
    never moved: the solver adds up the fluid's push on a body's
    particles and not on a fixed wall's. Its particles go in
    `forced.<k>.points`, out of `boundary.points` (`boundaryOf` says
    whose each particle is). This is the accounting the floating block
    was checked by (sec 12.7). A pressure monitor finds such a wall as
    any other.

Measured (a jet 20 x 20 mm out of a nozzle onto a plate 120 x 120 mm
square to it, 100 mm on, no gravity, the space open; the force's mean
over time from 0.15 to 0.3 s against density x area x speed^2):

| spacing | speed | expected | measured | over |
|---|---|---|---|---|
| 5 mm | 2 m/s | 1.597 N | 1.720 N | 7.7% |
| 2.5 mm | 2 m/s | 1.597 N | 1.733 N | 8.5% |
| 1.25 mm | 2 m/s | 1.597 N | 1.688 N | 5.7% |
| 2.5 mm | 4 m/s | 6.388 N | 6.923 N | 8.4% |
| 2.5 mm | 1 m/s | 0.399 N | 0.431 N | 8% (the runner alone) |

It goes with the speed's square, starts when the jet arrives (0.049 s
for 100 mm at 2 m/s), and reads 6 to 9% over. The closed form is of a jet
that leaves along the plate; some 200 of 4900 particles were found
behind the plate's face plane and off the jet's axis, so some of the
water comes back off the plate, which presses more. Not traced further.
The pressure where the jet's axis meets the plate read 1340 Pa, two
thirds of density x speed^2 / 2 (1996 Pa): a monitor's patch is three
spacings across, of a jet eight across.

A tap (40 x 40 mm, 1 m/s for 1.2 s) over a tank 200 x 200 mm at 5 mm:
15424 particles sent, 111 of them out over the rim in the first splash;
the level 0.8 s after the tap is shut 46.5 mm, where what is in the tank
makes 47.9 (still moving a millimetre each way).

Tests: `FluidTests/Jet.py` for every backend that has the capabilities;
`TestInlets` and the C++ tests on the model, the layer, the case's files
and the test backend. Scores: C++ 31 -> 35, Python 50 -> 60.

**Open**:
- OpenFOAM: an inlet is a patch of the mesh with a fixed velocity, and
  the force a function object over a part's patch. Neither is built.
- The flow through a face that is not whole spacings is that of the
  particles on it, not of its area: a round face 20 mm across at 5 mm is
  12 particles, 300 mm^2 for 314. The study does not say so yet.
- The force is on a wall held still. On a part the fluid moves the
  solver has it too, and it is not reported.
- A sheet thinner than a particle, as a jet makes on a plate, is spray
  to the surface drawn around the particles: such a run is looked at as
  particles.
- One speed over the face: no profile, no flow rate given in its place,
  no pressure inlet, no outlet other than the space's open sides.

### 12.9 S4 step 2, planned: parts of a mechanism in the fluid (2026-11-24)

Ruled 2026-11-24, to be built before F1 goes on. Step 1's part is free:
the runner moves it itself. A part held by joints -- a flap on a hinge, a
float on an arm, a wheel on its axle -- is the Assembly's, moved by its
Chrono backend with the joints, contacts, motors and springs it has
there; the fluid adds its push and takes the part's motion (sec 11.5: a
fluid backend never owns a mechanism). What is there to build on, and
what follows from it:

- The fluid is another process (FluidSplish, sec 12.5), the mechanism a
  thread of ours. They exchange, each step, the parts' poses and
  velocities one way and a force and torque on each the other, over the
  runner's pipes.
- The Assembly's run is one call, `Session::simulate()`, and inside it
  Chrono's steps are taken in substeps that are taken back -- a contact
  found late, a sensor's trip located by bisection. A fluid cannot be
  taken back. So the exchange is by pieces of the run, not by Chrono's
  substeps: over a piece the fluid's force on each part is held as it
  was found for that piece, and whatever Chrono does inside the piece it
  does under that force. The fluid is asked for a piece once; a piece
  taken again gets the same answer.
- The piece is the fluid's own step (tenths of a millisecond at 5 mm):
  that is the coupling step 1 has, the part integrated on the fluid's
  step from the fluid's force of that step, and it held for a block half
  the water's density. Longer pieces are not tried until that works.

The steps, each with its tests:

1. **The Assembly takes forces from outside.** `SimulationSpec` gains a
   source of outside loads: the bodies it pushes, the longest piece it
   allows, and a call that is given those bodies' poses and velocities at
   a time and a piece's length, and answers with a force and a torque on
   each for that piece. The Chrono backend cuts its run into such pieces
   and holds the answer on the bodies through each. Nothing of the fluid
   in it: tested with a source that is a formula (a constant force on a
   free body, its closed form; a spring's law on a hinged one).
2. **The runner moved from outside.** FluidSplish, told so by its case,
   moves no part itself: for each piece it reads the parts' states from
   its input, steps the fluid through the piece with the parts moving as
   told, and writes the mean force and torque on each. `SplishBackend`
   gets the session's other end. Tested with motions that are scripted:
   a block held under water (its buoyancy), a block pushed through it.
3. **The study and the mechanism together.** A study names an Assembly
   simulation; its free parts that are that assembly's are the
   mechanism's. The study's run starts the runner and the Assembly's run
   with the runner as its source of loads; both results are kept, on the
   same frames. Validation: a flap on a hinge under still water against
   the hydrostatic moment's closed form; a float on a hinged arm at rest
   at the angle where its buoyancy's moment is its weight's; then one let
   go, as S4's block was. A command, the manual's page and its video.

Open before it is built: whether a light part (a float a tenth of the
water's density) stays stable when its motion and the fluid's force are
a step apart -- step 1 was not tried below a half; the Assembly's
results and the fluid's being two kept things for one run.

**As built (2026-11-24), the three steps but for what is listed last.**

- **The Assembly** (`Solver/Backend.h`): `OutsideLoads` and
  `SimulationSpec::outside`; a body's state is its frame's pose, that
  frame's origin's velocity and the angular velocity, the answer a force
  at that origin and a torque, in the model's units. The Chrono backend
  asks at the start of each stretch of its run not asked for yet, from
  the bodies' states then, and holds the answer on the bodies (an
  accumulator each) until the next: a substep taken back and stepped
  again is within what was asked. `AssemblyObject::startSimulation(sim,
  PartLoads*)` is the same by parts, which it finds among the run's
  bodies.
- **The model** (`Model.h`): a wall's motion `Driven`, moved from outside
  as the run goes; `anyDriven()`. A study's moved parts are all driven or
  all the fluid's own.
- **The runner** (`driven 1` in its case): it prints `ask 0 <longest>`
  and waits; told `move <until>` and each wall's centre, turn, velocity
  and angular velocity, it puts the walls there, steps the fluid past
  `until` with the walls going on as told between its steps, and prints
  `pushed <time>` with the mean force and torque (about the centre) on
  each over the steps it took; then waits again, until `end`. A step is
  the solver's own to choose, so the fluid is up to a step ahead of what
  it was asked; asked for a stretch it has passed, it says the same
  again. The stand-in contact of step 1 is not used: a mechanism's
  contacts are the Assembly's.
- **Between them**: `WallDriver`, what a session asks of whoever moves
  its driven walls; `WallExchange`, the two threads' meeting, either
  side's end letting the other go; in `Study.cpp` the bridge that is a
  `PartLoads` to the Assembly and the mover to the fluid, turning body
  frames in mm and mN into walls' centres in SI and back, the torque
  taken from the centre to the frame's origin.
- **The study**: `Mechanism`, a link to an Assembly's simulation. With it
  the study's `FreeBody` parts are that mechanism's; its run starts the
  runner and the Assembly's simulation together, ends when the
  mechanism's does, and keeps both results -- the fluid's in the study,
  the Assembly's in its simulation, as each does alone. The piece is the
  runner's longest step: no longer than gravity takes to move a particle
  a hundredth of the spacing from rest, 2.3 ms at 5 mm and 1.6 ms at 2.5
  (an earlier draft of this said 0.3 ms, which was wrong).

Measured (`FluidTests/Mechanism.py`, S4's tank and block, the block on a
vertical slider of an assembly, 5 mm):

| Case | Result | Closed form |
|---|---|---|
| Half the water's density, put at its draught | bobs 2.1 mm down and 0.3 up, half that by 1 s; 0.7 mm deep in the mean | 39.96 mm |
| A tenth of the water's density | within 1.1 mm for 1 s | 55.99 mm |
| Nine tenths | within 1.3 mm | 23.94 mm |
| Half, let go 10 mm above the water | under its draught and back, the mean after 1 s within 3 mm | 44.97 mm |

The fluid's frames and the Assembly's are of one motion to 0.1 mm; the
run of 1 s takes 8 s. The light float answers the first open question
for this case: no growth seen. The spring test of step 1 says what the
lag costs where there is nothing to damp it, 2% a period at a tenth of
a millisecond for a period of 0.1 s.

A turning part, tried (`~/.cache/fluid/s4/arm.py`, not yet a test): a
bar 100 x 20 x 20 at half the water's density, hinged at one end 20 mm
above the water and let go level. Where its buoyancy's moment about the
hinge is its weight's, the water's level risen by what it pushes aside:
16.45 deg below level. At 5 mm it settles at 17.5 to 18.0 deg, 1 to 1.5
deg low, the same put there at the start; at 2.5 mm it does not settle --
the swing grows, about a tenth each swing, as step 1's spring test says
a force a piece behind the motion does. Shorter pieces at 2.5 mm were
being tried when the host hung (sec 12.10) and are not measured.

**The turning part as a test (2026-11-24).** `FluidTests/Mechanism.py`
has the bar of the trial above, on a revolute of an assembly, against the
closed form (`barAtRest`: the section clipped at the water's level, the
level risen by what the section pushes aside, bisected for the angle where
the moments meet). What it showed first: the bar rests low for every
density, by more than the block on its slider is deep, and by more again
when heavier -- not the lag, and not a share of the buoyancy lost (3.4%
less moves the half-density bar 0.3 deg, not 1). One cause fits all of it:
the fluid sees a part a skin thinner than it is. A skin of 0.3 mm is the
block's 0.7 mm; the bar, 20 thick, feels the same skin more:

| Density (of the water's) | Closed form | Measured, 5 mm, 4 threads | Skin that fits |
|---|---|---|---|
| 0.3, let go level | 13.08 deg | 13.61, swinging 0.67 | 0.33 mm |
| 0.5, let go level | 16.45 | 17.42, swinging 0.25 | 0.43 |
| 0.5, put at rest | 17.14 (less water) | 18.13, swinging 0.15 | 0.43 |
| 0.7, let go level (3 s) | 21.07 | 23.80 | 0.38 |

The heavier bar is turned the furthest by the same skin: it is mostly
under, where a little less buoyancy takes a lot more turn to make up. Put at rest, the bar
starts in the water, where the fluid is not seeded: 96 particles fewer,
the level 0.83 mm lower, a rest 0.7 deg deeper -- the closed form takes
the water the fluid has, from its count. The tests hold each case between
the closed form for a skin of 0.25 mm and one of 0.6 (a twentieth and
an eighth of the spacing). A torque taken to the wrong point would put it
degrees out: the shift from the bar's centre to its frame's origin is the
buoyancy times some 50 mm, as large as the moment about the hinge. The fluid's frame is its first step at or past the frame's
time, so for a turning part the two runs agree to what the bar turns in
3 ms more than 0.1 deg (0.23 deg at 0.05 s, the bar falling at near 200
deg/s). The four cases take 100 s.

The skin is not the coupling's: S4's block let go alone, no mechanism,
is as deep (sec 12.7). Most likely it is how SPlisHSPlasH's boundary
meets the fluid at 5 mm; whether it shrinks with the spacing waits for
runs finer than 5 mm (sec 12.10).

**The command and the panel (2026-11-24).** `Fluid_Mechanism`, "Run with
a Mechanism": the simulation selected, or the one of the assembly
selected, or the document's only one, else picked from a list; one that
is not Dynamic is offered to be made so, since a Kinematic run moves the
parts by the joints' motions alone. The panel has a Mechanism row when
the document has an Assembly simulation. Both go through
`FluidPlayback.linkMechanism`, which also sets the simulation's end and
output step to the study's: the run ends with the earlier of the two, so
they are one. `Study::start` refuses, saying why, a mechanism whose
simulation is not Dynamic (it ran before, and moved nothing), a part the
fluid moves that is not the assembly's (the run did not start, and said
only that), and one grounded in it. The manual's page is
fluid/study/mechanism.

The study's links -- its walls, its mechanism, each part's, volume's and
face's -- are global now: an assembly is an App::Part, and a plain link
into one warned at every recompute that it left its scope. A file saved
with the plain links keeps them: `PropertyContainer`'s default
`handleChangedPropertyType`, which dropped any value whose type had
changed, now reads a link saved as another scope variant of its kind
(Child, Global, Hidden of PropertyLink, -List, -Sub, -SubList; not
PropertyXLink, which writes another format). Without it all seven of a
test file's links came back empty, without a word.

**The two results as one (2026-11-25).** The panel played the fluid's
frames and moved the parts the fluid pushes by them; a part of the
mechanism the fluid does not touch (an arm, a counterweight, a link
fixed to a float) stood still. With a mechanism, `FluidPlayback.
MovedParts` now loads the simulation's kept run (`loadSimulationResults`)
and puts the whole assembly where that run has it at each frame's time
(`updateForTime`), the Assembly's own parts' placements saved and put
back as its panel does -- when the run ends where the fluid's does, to a
frame; otherwise, or with no mechanism, the fluid's frames as before.
From the file too: the simulation keeps its run (KeepResults Motion, the
default). The Assembly's own panel still does not draw the water.

**The lag, at 5 mm (2026-11-25).** A partitioned coupling like this one
-- the force of a stretch from the fluid moved along the parts' motion at
its start, held through it -- is unstable in theory where the water that
moves with a part outweighs the part. Not seen at 5 mm, on 4 threads:
the hinged bar at 0.3, 0.2 and 0.15 of the water's density settles, the
lighter the sooner (swinging 0.55, 0.33 and 0.24 deg at the end, 0.5 to
0.7 deg low as the skin above says); a paddle 45 x 60 x 10 at 1.5 times
the water's density swinging broadside under water, some four times its
mass of water moving with it, creeps to hanging, overdamped. The water at
5 mm damps far more than the lag feeds. The growth seen at 2.5 mm is for
the attended run of sec 12.10 to settle: first whether it follows the
stretch (the runner's longest step divided, a diagnostic knob kept out of
the tree), then, if it does, the remedies by cost -- the walls on a
parabola over a stretch (the accelerations in the move line), an
added-mass correction, shorter stretches.

**The 2.5 mm runs, and a quarter of the step (2026-11-26).** The
manual's hinged bar (the pointer on it adds 0.08 deg: 16.52 by the closed
form) run 2 s at 2.5 mm, 55296 particles, on 4 threads, the last 30% of
its angle:

| The run | Longest step | Last 30% | Wall time |
|---|---|---|---|
| as it was | 1.6 ms | 14.37 to 21.93 deg, growing | 448 s |
| the pressure solver's cap 500, not 100 | 1.6 ms | 12.66 to 22.44 | 1004 s |
| the longest step halved | 0.8 ms | 16.75 to 17.21 | 616 s |
| quartered | 0.4 ms | 16.74 to 17.18 | 437 s |
| 5 mm, as it was | 2.3 ms | 17.30 to 17.68 | 25 s |
| 5 mm, quartered | 0.6 ms | 17.22 to 17.63 | 29 s |

The runner's trace had DFSPH at its default cap of 100 iterations on 93%
of the lines, the water not brought back to its density; let it go to
500 and it converged (median 175, at 500 on 0.1%) and swung no less --
not the cause. The longest step is the stretch the mechanism holds its
push over and the fluid's own longest step at once, and halving it was
enough: the growth is the lag, fed faster than the finer water damps.
Which of the two halves matters was separated after (the slice of the
test below, 2 s): the fluid's step a quarter and the stretch whole swung
12.45 to 18.48 deg, as wide as before -- it is the stretch, the lag, and
not the fluid's step. Shorter costs nothing
here: the pressure solver needs fewer iterations on a shorter step (at
its cap 93%, 43%, 0% of the lines), so a quarter ran as fast as the whole.

Built: a run with a mechanism moving a part takes a quarter of the
longest step (`SplishRunner.cpp`), which leaves the 5 mm results where
they were (17.38 deg for the half-density bar, 0.19 either way; 13.62,
0.40 at three tenths; 23.80, 0.36 at seven tenths). The test that would
have caught it, `test_a_bar_on_a_hinge_at_half_the_spacing`, runs the bar
at 2.5 mm in a slice of the tank 40 across (18432 particles, 2.5 min);
on the whole step it swung 3.68 deg about its mean, now 0.53 (0.25
either way from 1.8 s on). It rests at 15.35 deg against 14.92 by the
closed form: a skin of 0.22 mm, half the 5 mm runs' 0.42 -- the whole
tank's 16.95 against 16.45 is 0.24. So the skin shrinks with the
spacing, and the rest converges on the closed form: 1.0, then 0.43 deg
over. The scratch is `~/.cache/fluid/s4/` (narrow.py, run25*, the
analytic check `~/.cache/fluid/analytic/hinged_bar.py`).

### 12.10 The host's hard hangs, and what the runs are held to (2026-11-24)

The Windows host hung hard twice, 2026-11-22 about 18:32 and 2026-11-24
about 06:22, the first since July 2025: no crash code, no dump, nothing
in its logs of why. Ruled out: the RTX A2000's PCIe advisory error
(logged at every boot since April 2025), standby (the box has only S3,
sleep is off; the screen had been off), the network's drops, memory,
heat, the disks. Common to both: they came 1.5 to 4 minutes after a
rebuild of FluidSplish and its runs began -- SPlisHSPlasH built with
AVX (FMA throughout), on 8 threads, unattended. Not proved.

Ruled by the user, for now: the runner on 4 threads, 5 mm the finest.
`FLUID_SPLISH_THREADS` before the preference `Mod/Fluid/Threads` sets
the runner's thread count for every run started under it, the tests'
too; the jet test (`FluidTests/Jet.py`) is at 5 mm, its bounds from
measurements there -- the force 7.5 to 8% over, single steps 0.60 to
1.84 times the mean's, the plate's centre 0.39 to 0.40 of the stagnation
pressure. An attended run to look for the cause is to come.

2026-11-25 the user asked for 2.5 mm. Four such runs (7 to 17 min, 4
threads) were watched by a logger whose lines survive a hang -- Windows'
own counters from typeperf, which runs outside the VM; the VM's load,
memory and pressure stalls; its kernel messages; the runner's own trace
(`FLUID_RUNNER_LOG`): none hung. Package power 31 to 91 W, the thermal
zone 69 to 88, no throttle reason, the passive limit 100% throughout, no
memory or IO pressure. 8 threads is still to be tried, attended.

2026-11-26 a third, about 12:46, a few minutes into a 2.5 mm run on 4
threads: so the thread count does not prevent it, and what the three
have in common is the 2.5 mm run, not 8 threads. The same test then ran
8 times in a row without one, the package at a steady 65 W, the
processor at full performance, no throttling. Looked into and found
harmless: the WHEA 17 PCI Express events, one at every boot since 2025,
a configuration read of a function the NVIDIA card does not have. Not
known: the temperatures (no counter is readable without elevation; the
HP BIOS sensors need it, HWiNFO does not start on this box, the BIOS is
locked) and the power supply. The cause is not known.

Agreed with the user, 2026-11-26: 2.5 mm runs and the gate go on
unattended, with two logs kept for every fluid run and read first after
a stop -- a one-second log of Windows' power counters, each line synced
to both sides (`~/.cache/fluid/hang/powerlog.py`), and the runner's
trace named by `FLUID_RUNNER_LOG`. The trace is not in the tree; it is
kept as a patch beside the logger. A scheduled task on the host brings
the VM up at boot without a login.

### 12.11 A run's account of its energy (2026-11-26)

The 2.5 mm bar that swung ever wider ended its run well, and its frames
looked like water. Nothing said not to believe it. Now the run keeps an
account of its energy, the results hold it, and the panel says when it
does not hold.

**What is kept.** With each frame the runner says (`energy`, J) the
fluid's kinetic energy; its potential energy, heights taken from under
the space so that a particle that leaves takes energy with it; the work
the fluid has done so far on the walls it moves, each step's force and
torque along the wall's motion; and of a mechanism's parts two sums made
at each hand-over. A part goes through a stretch by the fluid's mean push
of the stretch before, and the fluid meanwhile gives another: the
difference, along the way the part went, is work the one side did and
the other never felt. *Created* is that with its sign, *exchanged* the
stretch's work without one. The results keep it as `energy.npy`, and
`getResults()["Energy"]` gives the columns and what is made of them
(`Fluid::judge`).

**What is made of it**, past the first quarter of the run's time:

- *The fluid's budget.* Kinetic and potential energy and the work
  together cannot rise in a run nothing feeds; the solver only loses.
  The most it rose above its lowest before, as a share of the fluid's
  greatest kinetic energy: over 0.1, the run was coming apart. Not judged
  of a run with inlets, which bring energy the account does not have
  (the jet that stops would be over the limit, at 0.12, with nothing wrong).
- *The hand-over.* What was created as a share of what was exchanged,
  when more went over than a hundredth of the fluid's greatest kinetic
  energy: over 0.2, the lag is feeding the motion. Energy the lag takes
  out is damping, and nothing to warn of.

The first quarter is left out because a run's start is not its fault:
fluid seeded against a part is pressed apart in the first steps (the bar
put where it rests: the budget up by as much as the fluid's kinetic
energy ever was, in the first 50 ms, and never again), and a part's
first stretch goes by a push of none.

**Measured** (4 threads; the share created past the first quarter):

| The run | Created of exchanged | The budget rose |
|---|---|---|
| the bar at 2.5 mm on the whole step (swinging 12.5 to 18.5 deg) | 0.30, and growing to the end | never |
| the bar at 5 mm on the whole step (15.3 to 16.6) | 0.08 | never |
| the bar at 2.5 mm on a quarter | 0.005 | never |
| the bar at 5 mm on a quarter; lighter; heavier; put where it rests | 0.003 to 0.006 | never |
| a float let go above the water, on a slider | 0.014 | never |
| a float a tenth of the water's density on a slider | 0.10 | never |
| the dam break, the plates, still water, the floating blocks | no mechanism | never |

The fluid's own budget never rose in the run that swung wider: the lag
is no part of the fluid, and the budget cannot see it. Only the
hand-over does. The light float at 0.10 is the nearest to the limit of
the runs that settle, as the theory has it (the water that moves with it
outweighs it).

**What it does not say.** A run on particles too coarse for the question
keeps its account in order: the 5 mm bar rests a degree off the closed
form with nothing found. And there is no remedy in it: the step is not
made shorter by what it finds, which the user ruled out for now (the
energy budget alone, of the guards offered).

The test: `test_the_lag_is_seen_in_the_runs_energy` runs the slice at
2.5 mm on the whole step again (`FLUID_SPLISH_STRETCH=4`, the runner's
switch for it) and has the hand-over over its limit and the budget not;
every other run of the Splish tests is held to both (`energyHolds`).

## 13. For the user to rule (2026-11-21)

1. **The first backend (S2).** OpenFOAM: validated, CPU, already this
   document's plan, but a separate GPL program users install, no native
   macOS, and a mesh to make. SPlisHSPlasH: MIT, in process, every
   machine, but to be validated by us. Chrono FSI-SPH: nearest to the
   Assembly's dynamics, NVIDIA only. Proposed: S0 measures all three
   here, then OpenFOAM first (the reference the others are held to) and
   SPlisHSPlasH second (what every user can run).
2. **Installs S0 needs on this box**, none made yet: OpenFOAM (the
   conda-forge package into a separate env through the tunnel, or apt in
   WSL with sudo); the CUDA toolkit for Chrono FSI-SPH (several GB);
   SPlisHSPlasH from PyPI into a scratch env.
3. **A module of its own, `Mod/Fluid`** (sec 5.1), or the free-surface
   study as another kind of Assembly simulation, sharing its panel,
   timeline and results store. Proposed: `Mod/Fluid`, using Assembly's
   playback and results code where it can be shared.
4. **What users without OpenFOAM see**: the backend listed as not found,
   with how to install it (as CfdOF does), or OpenFOAM bundled (GPL:
   source offered). Sec 9 has this open already.


**Ruled 2026-11-21.** 1, 2 and 3 as proposed: S0 measures all three,
then OpenFOAM first and SPlisHSPlasH second, Chrono FSI-SPH after; the
three installs are allowed; the module is `Mod/Fluid`. 4: OpenFOAM is
never bundled -- the workbench searches for an install and, finding
none, offers to download one.

## 14. The steady-flow track

Secs 5 and 6 as written on 2026-11-03, built after the free-surface
track on what that track left: the module, the neutral model, the
backend interface, the OpenFOAM launcher and its download, kept results.

### 14.1 F0 measured (2026-11-23)

Most of F0 was settled by S0 and S2 (secs 12.1, 12.4). What was left,
measured on this box with the install S2 uses (scratch
`~/.cache/fluid/f0`, `run.sh` and `read.py`; other sessions running, so
no benchmark):

| Case | Cells | Solver | Ran to | Wall time | Memory | On disk |
|---|---|---|---|---|---|---|
| Lid-driven cavity (tutorial) | 400 | icoFoam, 1 core | 0.5 s, 100 steps | 0.08 s | 47 MB | 0.5 MB |
| pitzDaily (tutorial, k-epsilon) | 12225 | simpleFoam, 1 core | converged, 281 iterations | 3.7 s | 132 MB | 7.5 MB |
| the same | 12225 | simpleFoam, 4 processes (scotch) | converged, 288 iterations | 2.2 s | 153 MB | 13 MB |

- **Which OpenFOAM** (sec 9's first question): ESI's, v2412, the
  conda-forge package -- what S2 runs and what the workbench's download
  installs. Its solvers keep their names (`simpleFoam`, `pimpleFoam`,
  `buoyantSimpleFoam`, all present), so the case writers of F1 to F4 are
  written for those; the Foundation's `foamRun` modules are not a target.
- **Parallel** works after sec 12.1's link, serial and 4 processes giving
  the same flow (the pressure's range on the lower wall -8.21 to 12.16
  against -8.14 to 12.27, each stopped by its own residuals). A case this
  small gains little; the study decides the process count from the cell
  count, as S2 does.
- **The launcher**: the one S2 built (the install's `etc/bashrc` in a
  shell, the steps as processes). Linux only still; Windows through WSL
  and macOS through a container remain as sec 12.4 left them, since
  neither can be tried from this box's Linux side.
- **VTK's reader in FreeCAD's process**: `vtkOpenFOAMReader` (VTK 9.6.2,
  through the Python modules FreeCADCmd already loads) read all three
  cases as they stand, the reconstructed parallel one too: the internal
  mesh and every patch as blocks, each with its fields (`U`, `p`, and
  `k`, `epsilon`, `nut`), 0.01 s for the cavity and 0.06 s for pitzDaily.
- **How F1 reads results, decided here**: not through that reader.
  `Mod/Fluid`'s C++ links no VTK, and S2 already has OpenFOAM write what
  the view draws (the free surface, by a `surfaces` function object) as
  legacy VTK files our own small parser reads. F1 asks the same function
  object for each patch's fields and for the cut planes, and reads them
  the same way: no new dependency, nothing of the volume read into our
  process, and the files are the "faces and slices" sec 9 wants kept.
  The reader stays the way to look at a whole volume later (streamlines,
  iso-surfaces), from Python, where it is known to work.

### 14.2 The downloaded OpenFOAM computes viscous flow wrongly (2026-11-23)

Found while trying F1's first validation outside FreeCAD (a laminar pipe,
scratch `~/.cache/fluid/f1/proto/pipe.py`): **conda-forge's
`openfoam-2412-h946d6a9_1`, the package S2 runs on and the workbench's
download installs, has a miscompiled viscous stress term.** Every solver
that takes its stress from the turbulence library is affected --
`simpleFoam`, `pimpleFoam`, and `interFoam` with them; `icoFoam`, which
writes its own Laplacian, is not.

Measured, the same fluid (1000 kg/m^3, 0.1 Pa s) at 0.1 m/s, Re 10, the
pressure drop over 50 mm of developed flow:

| Case | Solver | Result | Closed form | Off by |
|---|---|---|---|---|
| Pipe, 10 mm, along x, snappyHexMesh, 20 cells across | simpleFoam | 200.0 Pa | 160.0 | +25.0% |
| the same with 3 wall layers | simpleFoam | 200.2 | 160.0 | +25.1% |
| Square duct, 10 mm, along x, blockMesh 20 x 20 | simpleFoam | 175.1 | 142.3 | +23.1% |
| the same | pimpleFoam to a steady state | 175.1 | 142.3 | +23.1% |
| the same | icoFoam to a steady state | 140.9 | 142.3 | -1.0% |
| the same duct turned along y, and along z | simpleFoam | 140.9 | 142.3 | -1.0% |
| the duct along x, **the stress term rebuilt and preloaded** | simpleFoam | 140.9 | 142.3 | -1.0% |
| the pipe along x, 20 across, no layers, term rebuilt | simpleFoam | 160.3 | 160.0 | +0.2% |
| the pipe, 10 across, no layers, term rebuilt | simpleFoam | 161.8 | 160.0 | +1.1% |

What is known:

- The excess does not move with the mesh, the mesher, wall layers, the
  solver's settings, the convection scheme, the speed or the viscosity
  (it is linear in both): it is not an error of resolution.
- It depends on the direction of the flow in the model's axes: wrong
  along x, right along y and z. The velocity carries a cell-to-cell
  checkerboard along x, and the duct's profile differs between its two
  cross directions in a problem that is symmetric.
- Asked directly (`repro/h2.C`, a program calling the shipped library's
  `divDevReff` on a case's velocity): the explicit part of the viscous
  term, `- div(nuEff dev2(T(grad U)))`, has a wrong x component in 42000
  of the duct's 80000 cells -- every even cell and 2000 odd ones -- and
  right y and z components everywhere.
- **The cause** (chased 2026-11-23 on the user's word, `repro/g.C` and
  `k.C`): OpenFOAM's own source, brought out by conda-forge's flags.
  `T()` of a temporary tensor field reuses the temporary's storage
  (`UNARY_FUNCTION(tensor, tensor, T, transform)` in
  `GeometricTensorField.C`, through `reuseTmpGeometricField`) and
  transposes it in place, the result and the argument one field. Every
  list's data pointer is declared `__restrict__` (`UList<T>::v_`, in
  `UList.H`), and the loops' own pointers again (`List_ACCESS`,
  `List_CONST_ACCESS` in `ListLoopM.H`): a promise that what one points
  at is reached through no other, which here it is. gcc may then do
  anything, and its SLP vectoriser does: in every other cell the
  transposed zx keeps its old value in place of xz's.
  The stress term is `dev2(T(fvc::grad(U)))`, a temporary.
- It shows with `-O2 -ftree-vectorize`, which is what the package was
  built with: the recipe appends conda's flags after OpenFOAM's own
  `-O3`, and the last `-O` wins. With those two flags it is wrong by
  conda-forge's gcc 13.3.0-2 and by Ubuntu's 13.3.0 alike (40000 of
  80000 cells for `T()` alone, 42000 for the whole term -- the shipped
  library's count exactly). It is right with `-O2` alone, with
  OpenFOAM's `-O3` alone, with `-fno-tree-slp-vectorize`, and with
  `__restrict__` taken off the list's pointer -- off the loops' alone it
  stays wrong. So a build by OpenFOAM's own rules hides
  it, and the first note of this section had the rebuild right for the
  wrong reason: it put `-O3` last.
- Every in-place operation on a reused temporary whose result's
  components depend on other components of the input stands on the same
  promise -- `dev`, `dev2`, `symm`, `inv` and the rest -- whether or not
  this compiler happens to break them. The mend that covers them all is
  to take `__restrict__` off the list's pointer and the loops';
  `-fno-tree-slp-vectorize` only stops this compiler finding it.
- ESI has not mended it: `UList.H`, `ListLoopM.H`, `tensorField.C` and
  `GeometricTensorField.C` are the same in v2506 and v2512 (their
  tarballs, from dl.openfoam.com).
- **Our package** (ruled 2026-11-23): `Thundereal/openfoam-feedstock`,
  conda-forge's recipe for v2412 with that patch
  (`0001-no-restrict-on-list-data.patch`), the parallel link of sec 12.1
  made in the build, the libraries pinned to those conda-forge's own
  build was made against, ESI's tarball as the source (the archive
  address of conda-forge's recipe now asks for a login), and
  `test/viscous.sh` as the recipe's test: the same duct along x, y and
  z, serial and under MPI, the three within 1% -- 3 s, and on
  conda-forge's package it says 23.7%.
- conda-forge has only this version, in two builds of the same day.

What it means for what is built:

- S2's dam break ran with the faulty term. Water's viscosity is a
  hundred thousandth of the fluid's here and the flow is driven by its
  weight, so the term should matter little there, and the validation
  against Lobovsky and Kleefsman stands as measured -- but that is
  reasoning: it was not run again with the term rebuilt.
- F1 cannot be validated, or trusted, on this install as it comes: a
  pipe along x is a quarter out. Wherever viscosity matters the fault
  does.
- With the term right, snappyHexMesh without layers meets F1's 1% on the
  pipe at 20 cells across the diameter.

Ruled 2026-11-23: a package of our own (above), after the cause was
chased; and the backend tests an install for the fault as it tests for
a parallel run, and refuses one that has it, saying why. Reporting it
upstream was not ruled on.

**The check, as built.** `OpenFoam::ductCase(axis)` is the recipe's test
as a case of ours: a square duct 10 mm across and 100 long, 50 x 10 x 10
cells, laminar, `simpleFoam`, the pressure probed at two points of its
axis. `OpenFoamBackend::viscousFault()` runs it along x and along y on
every OpenFOAM the search finds (about 2 s), and one whose two losses
differ by more than a hundredth is not used: the search goes on to the
next place, and with no other the backend is not available and its
reason says which install was refused and why. What could not be run is
not refused. The verdict is kept in the user's cache folder
(`Fluid/openfoam-viscous.txt`) by the stress library's path, size and
date, so an install is put to it once. `FluidApp.checkOpenFoam(folder)`
asks it of a folder. Download OpenFOAM now takes `openfoam=2412=*_100`
from our channel (what it runs on from conda-forge), which is our build
and no other.

**Our package, built and tried (2026-11-23).** The feedstock's first CI
run took 3 h 40 on GitHub's runner and passed the recipe's tests, the
ducts along x, y and z losing 0.137072 each, serial and under MPI;
`openfoam-2412-h7ecdde7_100` is on the realthunder channel. Installed
here as the download does it (`~/.cache/fluid/env-openfoam2`): the duct
test the same, the backend's check passes, the pipe of the table above
at +0.21% of Hagen-Poiseuille at 20 cells across and +1.14% at 10, and
the workbench's tests that run OpenFOAM pass on it as they did.

One thing the trial found: under strict channel priority, mamba 2.5.0
can refuse our build -- the package's name is in both channels. The
download's command says `--channel-priority flexible` to mamba and
micromamba. What exactly does it, and what a hand install gets instead,
was found later: sec 14.60.

### 14.3 F1 as built, step 1: the fluid's space (2026-11-23)

What a steady flow is to the model, on the App side; no backend runs one
yet (each says so: "cannot run a steady flow"), and there is no command
for it. Built on S5's inlet rather than on sec 5.2's `Domain` and
`Boundary` objects: the study already has walls and an inlet that is a
face of one of them, and a lid is a wall like any other.

- **The study**: `Analysis`, "Free surface" (as every study was) or
  "Steady flow", and `Iterations` (2000), the steps a steady flow is
  given to settle in.
- **`Fluid::Outlet`**, a child of the study: `Face` (one flat face of a
  part) and `Pressure` (over the surroundings', 0). The inlet is S5's;
  its times mean nothing to a steady flow. Fluid at the start and parts
  the fluid moves are errors in a steady study, an outlet in a free
  surface's.
- **The space the fluid fills is found, not drawn** (sec 5.2): a box
  around the walls, the walls cut out of it, and of the solids left the
  ones that do not reach the box are the closed spaces inside. The one
  the inlets' and outlets' faces lie on is the fluid's. The openings are
  closed by parts the user makes -- lids, walls of the study -- and an
  inlet or an outlet is the lid's face on the fluid's side: the fluid
  goes out of the solid the face is of, as in S5. An opening without a
  lid leaves no closed space, and the error says so; faces on two spaces
  are an error too.
- **The model** (`Model.h`): `analysis`, `outlets`, `iterations`, and
  `domain`, the space's closed triangulation with a patch per triangle
  -- 0 a wall, then each inlet, then each outlet -- by which of the
  crossed faces a point of the space's face lies on. The model's space
  is the fluid's box; the resolution left to the study is a twentieth of
  its smallest side. `volumeOf()` and `patchAreas()` for whoever checks
  it. The signature takes all of it in a steady model only, so kept
  results of the studies before stay theirs.
- **Round faces are cut finer here than a wall's**: flat pieces a
  hundredth of the resolution off the face (a wall's are a quarter),
  since a mesh is drawn onto these triangles and a pipe's pressure drop
  goes with the fourth power of the radius they make. The space is
  meshed whole and each face's triangles taken from it, so neighbours
  share their edges' points.

Tests: `TestSteady` (a tube with two lids: the bore's volume and the
three patches' areas to 0.3%, the resolution, the errors, kept with the
document), `FluidModel.aSteadyFlowsParts`.

Open: the lids the study could find itself (sec 5.2); an inlet by flow
rate or pressure; the rest of F1 -- the case for `simpleFoam`, the run,
the result on faces -- which waited on sec 14.2 and is sec 14.4.

### 14.4 F1 as built, step 2: the flow run, and its pressure on the faces (2026-11-27)

A steady flow runs on OpenFOAM, from the workbench, and its results are
kept and drawn. Laminar only.

- **The case** (`OpenFoamCase.cpp`, `steadyCase`): `simpleFoam`. The
  model's domain goes out as a surface per patch -- `wall`, `inlet<i>`,
  `outlet<j>` -- and `snappyHexMesh` meshes the inside of them from a
  background box a cell and a half wider than the fluid's, cells of the
  model's resolution, no layers. An inlet is a fixed velocity, an outlet
  a fixed pressure (over the density, as the solver has it), a wall no
  slip. Schemes and solvers are the ones the pipe of sec 14.2 was
  measured with; the run stops when the residuals are under 1e-7 (p) and
  1e-8 (U), or at the study's `Iterations`. Above one process it is
  decomposed and run under MPI as a free surface's is.
- **What is written back**: the pressure on every patch (the `surfaces`
  function object, VTK) each fortieth of the steps and when it stops;
  each opening's mean pressure and what goes through it
  (`surfaceFieldValue`), and the pressure monitors (`probes`), each step.
- **Frames of fields** (`ResultKind::Fields`, till now a name only): a
  frame is the faces the fluid touches as triangles with the pressure at
  each point (`Frame::values`, Pa) and each opening's mean pressure and
  flow (`Frame::openings`, the inlets then the outlets; m^3/s, in through
  an inlet, out through an outlet). A frame's time is the step. The first
  frame is the model's domain with no pressure on it. The archive keeps
  `frames/N.values.npy` and `openings.npy`; its index says `steady`,
  `settled` (it stopped short of its steps) and the openings.
  `getResults()` has `Steady`, `Settled` and `Openings`; `getFrame()` has
  `Values`.
- **Who runs it**: OpenFOAM says `steady`. A study with no solver named
  takes the first that runs its kind of flow (`Registry::select`), so a
  steady study is not handed to the particle solver registered before
  it. A height monitor in a steady study is refused by the case, a force
  monitor too (not built).
- **The workbench**: `Fluid_AddOutlet` (the faces picked; it makes the
  study one of a steady flow); the panel has "Study of" (free surface or
  steady flow) and, for a steady flow, "Steps at most" in place of the
  times. A field is drawn on its faces in the colours of the pressure
  (`FrameView.showField`, a Turbo ramp), the scale under the slider from
  the last frame's least to its most, the walls hidden while it is
  shown -- it is drawn on their faces from the inside. The table lists
  each opening's mean pressure and flow under the monitors. A flow that
  ran out of steps is said so in orange, as the energy's doubts are.

Measured, the tube of `TestSteady` (10 mm inside, 100 long), 0.1 m/s in,
1000 kg/m^3 and 0.1 Pa s (Reynolds number 10), the pressure lost between
two monitors on the axis at 40 and 90 mm against Hagen-Poiseuille's at
the flow there was:

| Resolution | Cells across | Lost, Pa | Closed form | Off | Flow off the speed x face | Steps | Time |
|---|---|---|---|---|---|---|---|
| 1 mm | 10 | 160.879 | 160.840 | +0.02% | +0.53% | 109 | 1.6 s |
| 0.5 mm (the study's own) | 20 | 160.320 | 160.127 | +0.12% | +0.08% | 103 | 7.6 s |
| 0.25 mm | 40 | 160.196 | 160.013 | +0.11% | +0.01% | 2000, not settled | 435 s |

Sec 6 asks 1%. The flow is off the speed times the face because the
mesh's inlet is of flat cells' faces snapped to the round. At 0.25 mm the
residuals never got under the limits and the run went its 2000 steps; the
answer had long stopped moving, and the panel says the flow had not
settled. A looser stop for a fine mesh is open.

A block with a bore 10 mm across that parts into branches 8 and 5 mm
across, each 28 long (the manual's): of 7.86 ml/s in, 85.7% leaves by the
wide one and 14.3% by the narrow, 269 Pa lost, settled in 113 steps, 7 s.
Two pipes of one length under one pressure would share as their
diameters' fourth powers, 86.8% to 13.2%; the branches here do not start
from one pressure -- the narrow one is further along the bore.

Tests: `OpenFoamCase.filesOfASteadyFlow`, `whatCannotBeASteadyFlow`,
`aFacesPressureReadBack`; `FluidArchive.aFieldOnFacesAndTheOpenings`;
`FluidRegistry` (the unnamed choice); `FluidTests/Pipe.py` run as
`TestOpenFoamPipe` (the pipe to 1%, what comes in goes out, the faces'
pressure against the monitors, kept with the document, the unnamed
solver); `TestColors`, `TestSteadyDoubts`,
`TestFrameView.test_a_field_is_coloured_by_its_values`.

Open, the rest of F1: turbulence (k-omega SST) and its pipe against
Haaland (built since, sec 14.6); the velocity (built since, sec 14.5); the lid-driven cavity (built since, sec 14.16) and the
backward-facing step; meshing by the second route (sec 5.4); residuals
shown as the run goes; an inlet by flow rate or pressure; the force on a
part; lids the study finds itself; a warning when the Reynolds number
says the flow is not laminar (built since, sec 14.6).

### 14.5 F1 as built, step 3: the flow inside, and a cut through it (2026-11-27)

The velocity is kept and shown: the fluid inside at every cell of the
solver's, and a flat cut through it drawn in the colours of its speed or
its pressure, with arrows.

- **What is written back**: a `sets` function object of type
  `cellCentre`, once, when the solver ends (`writeControl onEnd`): a row a
  cell, its centre, p and U, each cell's own value. It is one file under
  MPI too. `OpenFoam::readInside` reads it; the backend hands it over
  with the run's last frame only (`Frame::centres`, `velocities`,
  `pressures`). Of every frame it would be 16 bytes a cell a frame, 320
  MB for a tube at 40 cells across that runs its 2000 steps; and a
  steady flow's frames on the way are no flow that ever was.
- **Kept** as `frames/N.inside.npy`, (cells, 7) float32: the centre in
  mm, the velocity in m/s, the pressure in Pa. The index lists the frames
  that have it (`inside`). `getResults()["Inside"]`, `getInside(i)`.
- **The cut** (`App/Section.cpp`, `Fluid::cut`; `getSection(i, base,
  normal, step)`): where the plane passes through the frame's own faces
  is the cut's outline, a piece a triangle; a grid on the plane, half a
  cell apart, is inside the fluid between an odd crossing of the outline
  along its row and the next. The value at a grid point is of the cells
  whose centres are within a cell of it, the nearer the more (Shepard's
  weights, ((R - d) / (R d))^2); with none so near, the nearest about.
  The squares with four corners inside are the cut's triangles. It works
  on nothing of OpenFOAM's: the centres, and faces that close the fluid
  in.
- **Drawn** (`FluidPlayback.CutView`): the triangles unlit in the ramp's
  colours, the outline, and arrows (`arrowsOf`) at every few grid points,
  the fastest as long as the arrows are apart, some thirty along the
  cut's longer side. The faces on the viewer's side of the plane are left
  out (`behind`, whole triangles, in numpy: no clip plane, which not every
  renderer has) and the rest drawn plain. The panel has "Cut through the
  fluid": across X, Y or Z, how far along the fluid's box, speed or
  pressure, arrows or not; the scale is of all the fluid inside, so it
  stays as the cut moves. At a frame without the inside it says so and
  draws the faces' pressure as before.

Measured, the tube of sec 14.4 at the study's own 0.5 mm (61000 cells,
104 steps): between 40 and 90 mm along, the velocity along the pipe at
every cell against the parabola 2 U (1 - r^2 / R^2), U the mean speed of
the flow there was: furthest off by 0.46% of the speed on the axis, 0.19%
in the mean; on the axis 0.19993 m/s against 0.20016. A cut across at 60
mm, 1245 points: within 4 mm of the axis furthest off by 5.3%, 2.2% in
the mean. That is the blending between cells, not the solver: the cells
have it to half a percent. A value fitted to the cells about a point,
not blended from them, would do better and is open.

Tests: `OpenFoamCase.theFluidInsideReadBack` and the `inside` lines in
`filesOfASteadyFlow`; `FluidArchive.aFieldOnFacesAndTheOpenings` (the
inside of the last frame only); `FluidSection.aCutAcrossABox`,
`aSlantedCutAndOnesThatFindNothing`;
`Pipe.test_the_flow_inside_is_poiseuilles` (the cells to 3%, the cut to
6%, its area, its outline) and the inside kept with the document;
`TestCuts`, `TestFrameView.test_a_cut_is_drawn_with_its_outline_and_arrows`.
The panel's controls have no test of their own: the manual's script
drives them (`fluid/study/flow-inside/video.py`).

Open: the cut's edge is a stair of half cells inside the outline; a
fitted value at a point (built since, sec 14.7); lines of the flow
(tracers, sec 14.7); the speed at an
opening's face; a cut of any slant from the panel (the script takes any
plane); the inside of the frames on the way.

### 14.6 F1 as built, step 4: turbulent flow, and what says whether to believe it (2026-11-27)

A steady flow is run in layers, as before, or turbulent; and the results
say when the choice, or the mesh at the walls, is against them.

- **The choice**: the study's `Turbulence`, `Laminar` (as files made
  before have it) or `k-omega SST`; the panel's "Flow" for a steady
  study. The model's `turbulence`; a laminar model's signature is what it
  was.
- **The case**: `simulationType RAS`, `kOmegaSST`; `k` and `omega`
  carried upwind; the walls by wall functions (`kqRWallFunction`,
  `omegaWallFunction`, `nutkWallFunction`) -- the mesh has no layers at
  its walls, so the wall's own layer is not resolved and cannot be. What
  comes in at an inlet is taken as stirred a twentieth of its speed, in
  eddies 7% of the inlet's width across; the fluid starts as the first
  inlet's, and what flows back in at an outlet is that too. It stops
  when the residuals are under 1e-5 (p) and 1e-6 (U, k, omega): the
  pipes below had not moved by a hundredth of a percent in their last
  hundred steps.
- **An inlet's width and Reynolds number** (`Solver::widthOf`,
  `reynolds`): the width across a round face of the inlet's area, the
  area of a steady flow that of the inlet's part of the fluid's space --
  the face picked is often wider than the opening (a lid's whole face
  over a bore). `buildModel()` has each inlet's `Reynolds`; the results
  keep the greatest (`Reynolds`).
- **The wall's units**: the `yPlus` function object says, at the end, how
  far the first cell at the wall is from it in the wall's own units, the
  least, the most and the mean. Kept with the results (`WallUnits`).
- **What the panel says** (`FluidPlayback.flowDoubts`, with the other
  doubts in orange): a laminar study whose Reynolds number is over 2300;
  a turbulent one under it; a turbulent one whose wall cells are under 30
  wall units in the mean, or over 1000, with the resolution that would
  put it right.

Measured, the pipe of sec 14.4 made 300 mm long, water (1000 kg/m^3,
0.001 Pa s), the pressure lost between monitors on the axis at 150 and
270 mm as a friction factor at the flow there was, against Haaland's for
a smooth pipe, 1 / sqrt(f) = -1.8 log10(6.9 / Re):

| Reynolds | Resolution | f | Haaland | Off | Wall units, least..most, mean | Steps | Time | The panel |
|---|---|---|---|---|---|---|---|---|
| 10000 | 1 mm | 0.02726 | 0.03084 | -11.6% | 6..29, 20 | 189 | 12 s | too fine |
| 10000 | 0.5 mm | 0.02823 | 0.03088 | -8.6% | 4..16, 11 | 179 | 40 s | too fine |
| 30000 | 1 mm | 0.02269 | 0.02329 | -2.6% | 11..81, 56 | 192 | 13 s | - |
| 30000 | 0.5 mm | 0.02106 | 0.02331 | -9.7% | 6..40, 28 | 185 | 40 s | too fine |
| 100000 | 1 mm | 0.01809 | 0.01781 | +1.6% | 28..238, 166 | 195 | 11 s | - |
| 100000 | 0.5 mm | 0.01716 | 0.01782 | -3.7% | 12..119, 85 | 188 | 36 s | - |
| 1000000 | 1 mm | 0.01224 | 0.01158 | +5.8% | 272..1915, 1370 | 198 | 11 s | too coarse |

Sec 6 asks 5%. It is met where the wall cells are in the wall model's
range, and missed by up to 12% where they are not -- and every case that
misses is one the panel speaks against. A finer mesh is not a better one
here: at 30000 half the cell takes the answer from 2.6% off to 9.7%.
The wall units spread wide about their mean because the cells at a round
wall are of a square mesh snapped to it. The pipe at 10000 has no good
resolution with this mesh: coarse enough for the wall model is 3 cells
across the bore. Layers of cells at the walls, their thickness chosen
for the flow, are what mend it, and are open (tried since, sec 14.8:
not so simply, and part of this row's error is the pipe's length). Outside FreeCAD the same
cases with `nutUSpaldingWallFunction` were no better (+10.5% at 10000,
+4.8% at 100000 on 1 mm).

Tests: `OpenFoamCase.filesOfATurbulentFlow`, `theWallUnitsReadBack`;
`FluidModel.inletsAndForces` (the width, the Reynolds number, of a
steady flow by the fluid's space), `aSteadyFlowsParts` (the signature);
`FluidArchive.aFieldOnFacesAndTheOpenings` (the model's name, the
Reynolds number and the wall units kept); `TestFlowDoubts`;
`Pipe.test_a_turbulent_pipe_loses_what_haaland_says` (Reynolds 30000 on
1 mm, to 5%, nothing against it). The panel's "Flow" has no test of its
own: the manual's script drives it (`fluid/study/turbulent-flow/video.py`).

Corrected the same day: the two sentences on the Reynolds number said
which way the pressure was off (a laminar run over 2300 "loses more
pressure than is shown"). That is a pipe's case, where the loss is the
wall's friction. A block with a bore that parts in two, water at 6 m/s,
showed 50 kPa lost run in layers and 38 kPa run turbulent, neither
settled. The sentences now say the pressures are not the flow's own, and
no direction.

Open: layers of cells at the walls (built since, sec 14.15); a rough wall; the eddies that come
in at an inlet as the user gives them; other models; the Reynolds number
of a flow that is not a pipe's -- 2300 is a pipe's, and an opening's
width is not always what the flow is as wide as.

### 14.7 F1 as built, step 5: tracers in the flow, and a truer value at a point (2026-11-27)

On the branch `FluidDynamics`. A steady flow is one state and nothing in
it moves; tracers are what is put in it to be seen moving.

- **`Fluid::trace`** (`App/Tracers.cpp`): a tracer from each seed,
  followed through the frame's fluid inside by the flow half a step on
  (the midpoint rule), a point each interval -- even times, so that
  playing them is a point a tick and the fast parts of the flow are seen
  fast. With no interval given, one that takes the fastest of the fluid
  half a cell a point. A path ends where no cell is near (the tracer has
  left by an outlet) or the fluid stands still, or at the most points
  asked.
- **A value at a point** (`App/InsideCells.h`, shared with the cut): a
  plane fitted by least squares through the cells within a cell and a
  half, the nearer the more, held within what those cells have; with too
  few for a fit, their mean by nearness as before. Sec 14.5's "a fitted
  value at a point" is this.
- **Python**: `study.getPaths(i, seeds, interval, most)`;
  `FluidPlayback.Frames.paths` -> `Paths` (`at(tick, every)`: the
  tracers there are at a tick, one let go at each seed each so many
  ticks; `lines()`); `seedsAt` (the first cells inside an inlet's plane,
  thinned); `facingAway` (the faces on the other side of the fluid);
  `TracerView` (points in the colours of the speed, the paths as faint
  lines).
- **The panel**: "Tracers in the flow", for results that keep the fluid
  inside: 80 seeds over the inlets, one tracer let go at each every 40
  ticks, 25 ticks a second; the faces towards the viewer left out, the
  scale the speed's. With a cut, the cut under them.

Measured, the pipe of sec 14.5 (0.5 mm, 61000 cells):

| | Before the fit | With it |
|---|---|---|
| A cut across at 60 mm, within 4 mm of the axis, against the parabola: furthest, mean | 5.3%, 2.2% | 0.68%, 0.51% |
| The same within 4.75 mm | - | 0.71%, 0.52% |

A tracer let go half a mm off the axis reaches the outlet, 100 mm on, in
0.518 s; at twice the mean speed all the way it would be 0.500 s, and the
flow takes some 6 mm to get its shape. The block of sec 14.4: of 80
tracers 66 leave by the wide branch and 11 by the narrow (82.5% and
13.8%; the flow parts 85.7% and 14.3%), 3 are still inside at 6000
points, in the slow fluid at the walls.

Tests: `FluidTracers.carriedAlongAStraightFlow`,
`roundATurnAndBackToTheStart` (a turn of 200 points keeps its radius to
2%), `whatIsNotFollowed`; `TestTracers`,
`TestFrameView.test_tracers_are_drawn_with_their_paths`; in
`Pipe.test_the_flow_inside_is_poiseuilles` the tracers from the inlet (to
the outlet, in time, none back or through the wall). The panel's box has
no test of its own: the manual's script drives it.

Open: the tracers are let go at the inlets only; a place picked in the
view; a backward-facing step, in layers and turbulent, as the case to
show them on and to check against Armaly et al.

### 14.8 Layers of cells at the walls: tried, not built (2026-11-27)

Sec 14.6 named layers as what would mend a turbulent flow whose wall
cells are out of the wall model's range. Tried outside FreeCAD on the
pipe, `snappyHexMesh`'s `addLayers`, 30 runs; the friction factor
against Haaland's, the wall units in the mean:

| Reynolds | Cells | Layers (count, growth, last as a share of the cell) | Wall units | Off |
|---|---|---|---|---|
| 10000 | 1 mm | 1, -, 0.3 | 9 | -1.0% (short pipe) |
| 10000 | 0.5 mm | 1, -, 0.3 | 5 | +6.1% (short pipe) |
| 30000 | 0.5 mm | 1, -, 0.5 | 18 | -16.0% |
| 10000 | 0.5 mm | 8, 1.3, 0.6 | 1 | -10.6% (short pipe) |
| 10000 | 1 mm, 800 long | 8, 1.3, 0.6 | 1 | -1.4% |
| 10000 | 1 mm, 800 long | 10, 1.4, 0.5 | 0.4 | +3.1% |
| 10000 | 1 mm, 800 long | 14, 1.25, 0.5 | 0.4 | +4.3% |
| 30000 | 0.5 mm | 8, 1.3, 0.6 | 4 | -1.3% |
| 30000 | 0.5 mm | 10, 1.4, 0.5 | 1 | -9.3% |
| 30000 | 1 mm | 5 or 8, 1.2 or 1.3, 0.4 or 0.6 (8 runs) | 3..12 | -8.4% to +13.1% |
| 100000 | 1 mm | the same 8 | 9..35 | -4.4% to +10.0% |
| 1000000 | 1 mm | 10, 1.4, 0.5 | 28 | +6.6%, not settled in 3000 steps |

What they say:

- **The pipe at 10000 was too short.** Its flow has not its shape 15 to
  27 widths in: with no layers the 800 mm pipe, measured 40 to 72 widths
  in, is 6.7% under where the 300 mm one is 11.6% under. Some 5% of sec
  14.6's worst row was the test's pipe, not the solver.
- **Between 5 and 30 wall units is worse than either side**, whichever
  wall function: 5% to 16% off. A thin layer or two puts the first cell
  there. Under some 2, or over 30, it is within some 4%.
- **No setting held across the cases.** Two reasonable ones at 30000
  differ by 8 points. On 1 mm cells the layers went on over half the
  wall only, whatever was asked, and 18 thin ones not at all. Eight
  layers cost 5 to 8 times the run.

So an automatic mode cannot be built on this yet, and it is not built.
The warning of sec 14.6 stands: it speaks against the cases that are
off. What would be worth trying next is a mesh made for its walls
(sec 5.4's second route) rather than layers pushed into a snapped one.
(Tried, sec 14.15: that route lost more; the snapped mesh's own layers
held once sized in metres, the first at a third of a wall unit.)

### 14.9 A step down in a channel's floor, against Armaly (2026-11-27)

A second measured flow beside the pipe, and the first with fluid that
turns back. Armaly, Durst, Pereira and Schoenung (J. Fluid Mech. 127,
1983) measured a channel 5.2 mm high that a step of 4.9 mm in its floor
makes 10.1: behind the step the fluid at the floor runs backwards, and
how far along it turns forwards again grows with the Reynolds number
while the flow is in layers. Their Reynolds number is on the mean speed
in and twice the height before the step. Nothing was built for it: it
is the steady flow of secs 14.4 to 14.7 on another shape, and a test.

The channel in a block, 100 mm of it before the step and 150 after,
water, 0.5 mm cells. Where the flow at the floor turns forwards, in step
heights, in the channel's middle:

| Reynolds | Channel 20 wide | Channel 40 wide | Time, 20 and 40 wide |
|---|---|---|---|
| 100 | 2.78 | 2.98 | 31 s, 589 s |
| 200 | 4.74 (4.79 with 100 mm before the step where that had 60) | 5.06 | 33 s, 136 s |
| 400 | - | 8.66 | -, 179 s |
| 800 | 14.37 | 14.38 | 81 s, 727 s |
| 8000, k-omega SST | 5.41 to 5.54 | 6.98 | 395 s, 1071 s |
| 40000, k-omega SST, 1 mm cells | 4.09 | 4.79 | 98 s, 112 s |

- **In layers it is as measured.** The one number found in print is 7.94
  at a Reynolds number of 389 (cited from the paper by later work); the
  figure's others, some 3 at 100, 5 at 200 and 14 at 800, are from
  memory of it and to be checked against the paper. Later work puts the
  flow as no longer flat across the channel above some 400, and a
  two-dimensional computation falls short of the measurement there; a
  channel with side walls, as here, does not.
- **The side walls are in it.** Across the channel the place moves: at
  800, 12.7 step heights a quarter in from a side wall and 13.8 a tenth
  in, where the middle has 14.4. The measured channel was far wider than
  ours.
- **1 mm cells give 4.59 at 200** in the channel 20 wide, in 7 s: five
  cells to the step, and 3% short of the 0.5 mm cells. That is the
  suite's test (FluidTests/Step.py), which takes 4.2 to 5.4.
- **Turbulent it is rough.** Measured turbulent steps turn forwards 6 to
  8 step heights behind. Ours do at 4 to 7 by the cells and the
  channel's width, are not the same on the channel's two sides, and at
  8000 the run does not settle in its 2000 steps and the cells at the
  walls are 7 wall units out, which the panel says. With cells in the
  wall model's range (40000 on 1 mm) the panel is silent and the place
  is 4.1 to 4.8: the wall model has no law for fluid that turns back,
  so its silence is not a pass here. Sec 14.6's warning is about the
  friction of a flow along a wall; this is a limit of it.
- **Tracers let go in the turned-back fluid** are carried towards the
  step, round, and in the end out: the flow is not flat across the
  channel, so its rings are not closed. The panel lets tracers go at the
  inlets only, and none of those enters; the manual's pictures let them
  go there from a script (Frames.paths).
- **The Reynolds number the panel goes by** is on the inlet's width as
  sec 14.6 has it (221 where Armaly's is 200).

### 14.10 Tracers let go where the user clicks (2026-11-27)

Sec 14.9's step showed what sec 14.7's tracers lack: let go at the
inlets, they go where most of the fluid goes, and fluid that turns back
gets few. The panel now lets more go at a click.

- **Let go at a click** (a button that stays down, under the tracers'
  box) takes the left clicks in the 3D view while it is down, by an
  event callback on the view that is taken off again when the button
  comes up, the box is unticked or the panel closes. A click is a line
  of sight: from the camera through the pointer in perspective, along
  the view's direction otherwise.
- **With no cut shown** the tracers are let go along the line through
  the fluid: `FluidPlayback.seedsAlong` takes the cells whose centres
  the line passes within half a side of (or, the line running between
  cells, within their half diagonal), one place at each cell's depth,
  thinned evenly to 12.
- **With a cut shown** they are let go where the line meets the cut's
  plane (`sightOnPlane`): `seedsAbout` gives the place and one a cell
  from it each way in the plane, those of the five that are in the
  fluid.
- **At the inlets only** takes the picked ones away. They are the
  panel's, not the document's: new results start without them.
- The paths are followed again for all the seeds at each click (some
  100 paths of up to 6000 points: not felt).
- **No more than 15 tracers on a path at once** (`Paths.at`'s `most`):
  a tracer let go each 40 ticks on a path of 6000 points -- one round
  and round behind the step -- made a solid line of 150. On a path
  longer than 15 times 40 points they are now let go less often. This
  changes the inlets' tracers too, where they crawl along a wall.

Tests: `TestTracers.test_seeds_along_a_line_of_sight`,
`test_seeds_at_a_place_on_a_plane`, and the cap in
`test_the_tracers_at_a_tick`. The panel's part has no test in the suite;
the manual's script (fluid/study/tracers/pick.py) sends the view real
clicks of the mouse and reads what the panel did: three clicks behind
the step each let go at 12 places, a click off the fluid at none and
says so, a click on the cut at 5.

Not done: a click picks no depth without a cut; the places are not kept;
no way to take away one click's tracers and keep another's.

### 14.11 A flow through time, and the eddies behind a cylinder (2026-11-28)

The start of F4. A third kind of study, **Flow in time**
(`Analysis::Unsteady`): the one fluid of a steady flow in the same closed
space, from rest, followed through time -- for what does not settle. And
faces the fluid slides along, which the case it is tested on needs.

- **The case** (`steadyCase`, the same writer): `pimpleFoam`, second
  order in time (`backward`), the convection `linearUpwind` and not held
  bounded, two pressure corrections a step. The step is the solver's own,
  no longer than the fluid crosses a cell in (`maxCo 1`) nor than the
  frames are apart; the first a fifth of a cell at the fastest inlet's
  speed. It runs to the study's `TimeEnd` and writes each
  `OutputInterval`. An outlet lets fluid back in at rest (`inletOutlet`):
  an eddy that reaches it draws some. With the eddies modelled
  (`Turbulence`) it is refused, not run yet. A height or force monitor is
  refused as of a steady flow.
- **Frames**: `ResultKind::Fields` as a steady flow's, but a frame's time
  is seconds and the archive's `steady` is not set. The fluid inside
  (sec 14.5) is written with every frame, not once at the end, and every
  frame after the start's keeps it: 28 bytes a cell a frame before the
  archive packs them. Measured 1.3 MB a frame at 59000 cells, 311 MB for
  240 frames in the document. The cells' centres are the same in every
  frame and are kept in every one: open.
- **Faces the fluid slides along** (`Study.Slides`, faces of the walls;
  `Fluid_AddSlide` puts the picked faces among them or takes them out):
  held by nothing, not passed. A plane the flow is the same on both sides
  of, or a wall too far off to slow it. They are the domain's patch after
  the last outlet's (`slidePatch`), one patch `slide` in the case. A
  steady flow takes them too. The patch is a plain one with `slip` on the
  velocity: as one of the mesher's `symmetry` type it was not drawn onto
  its surface -- a channel 3 cells deep came out 2 deep, and two thirds
  of the flow came in. `buildModel()` has the area as `Domain.Slides`.
- **The panel**: "Study of" has the third kind, with the end time and
  the frames' interval in place of the steps. The frames play from the
  start, ten a second where the run's own time would be slower. A cut
  (sec 14.5) is of the frame shown.
- **Tracers through time** (`FluidPlayback.Streaks`): one let go at each
  seed at every frame, each carried from a frame to the next by the flow
  of the frame it leaves, in steps of half a cell at the fastest
  (`getPaths` of that frame, sec 14.7) -- what smoke let out at the seeds
  would draw. Found frame by frame when first asked for and kept. The
  panel's tracers are these for a flow through time: they move as the
  frames do, with no paths drawn; a quarter of the seeds at the inlets
  (20), or the lines fill the view; clicks add seeds as in sec 14.10. A
  frame's flow is held still for the time to the next: frames far apart
  against the flow's changes carry the tracers wrong.
- **Fixed on the way**: the model's triangles were the shape's own, which
  the 3D view keeps as fine as it last drew them. With a round wall the
  model was another after the view had drawn it, and results just kept
  read "of the study as it was before a change" in the panel. The model
  now meshes a copy of each shape (`meshOf`, `spacesInside`).

Measured: a cylinder 10 mm across in water at 10 mm/s (a Reynolds number
of 100), its axis across a channel the fluid slides along on all four
faces, cells of 1 mm (10 across the cylinder). The eddies leave its two
sides in turn; how often is the Strouhal number, the cylinder's width
over the speed and the time between two eddies of one side. In a stream
without walls it is measured at 0.164 to 0.165 (Williamson; from memory,
not checked against the paper); a channel's faces speed the fluid past
the cylinder and raise it.

| Channel (long x high), cylinder's share of the height | Cells | Strouhal number | Run |
|---|---|---|---|
| 250 x 120 mm, 8.3% | 59000 | 0.171 (by hand, from the lift, 16 periods) | 208 s for 200 s of flow, 4 processes |
| 200 x 100 mm, 10% (the manual's) | 40000 | 0.177 | 400 s for 110 s, beside the panel |
| 150 x 80 mm, 12.5% (the test's) | 23000 | 0.178 | 155 s for 64 s, 1 process |

By hand the drag coefficient was 1.46 and the lift swung by 0.41 of the
stream's pressure on the cylinder's front; no monitor of the study
reports a force of a flow that fills its space yet. From rest the wake
is two still eddies for some 20 s, wavers, and sheds fully by 45 s.

Not measured: finer cells, and a channel wide enough to compare with the
open stream's number -- both were started and stopped. In the channel 240
high the grid fell on the cylinder so that one cell came out 14 times
longer than thick, and the step followed that cell: 0.005 s against
0.058, twelve times the steps. How the grid falls on a round body sets
the cost of the run, and nothing tells the user. Open.

Tests: `OpenFoamCase.filesOfAFlowThroughTime`,
`facesTheFluidSlidesAlong`; `FluidTests/Shedding.py` run as
`TestOpenFoamShedding` (the slid area, a frame each half second each with
the fluid inside, in equal to the speed times the face and to out, no
swing at first and one of 0.4 of the stream late, a Strouhal number of
0.16 to 0.20, tracers swept to both sides of the wake, kept with the
document); `TestTracers.test_tracers_carried_through_time`;
`TestSteady.test_the_signature_is_not_of_how_finely_a_wall_was_drawn`.
The panel's part has no test of its own: the manual's script drives it
(`fluid/study/vortex-street/video.py`).

Open: the force on a part (lift and drag are what this flow is measured
by); the cells' centres kept once; what the step is, shown as it runs;
going on from a kept run; turbulence through time; the tracers' lines
drawn; the fluid's spin as a colour for the cut; rotating parts (the
rest of F4).

### 14.12 A flow through time: the file, and the solver's step (2026-11-28)

Two of sec 14.11's open items.

**What a frame keeps.** The mesh does not move through a run, and the
file had its cells' centres with every frame, and the points and
triangles of the faces the pressure is drawn on. Now `ArchiveWriter`
writes each when it changes and not again while it is the same:

- the fluid inside is `inside` (seven numbers a cell: centre, velocity,
  pressure) in the first frame that has a mesh, and `flow` (four:
  velocity, pressure) in the frames after it whose centres are the same;
- a frame whose points and triangles are those last written has neither,
  and is listed in the index's `sameFaces`.

`ArchiveReader::frame` gives every frame whole as before: nothing above
the archive changed, and a file written before reads as it did. A file
written now is not read by a build before this one (its later frames
would come out empty); the schema's number was not raised, the format
being unreleased.

Measured on the test's case (23404 cells, 16 frames and the start's):

| In the file | Before | Now |
|---|---|---|
| the fluid inside, a frame | 0.40 MB | 0.29 MB |
| points and triangles, a frame | 0.22 MB | none after the first |
| pressure on the faces, a frame | 0.09 MB | 0.09 MB |
| the file | 11.6 MB | 6.5 MB |

44% less, not the 43% of the plain numbers alone: the centres of a
regular mesh deflate well and were a quarter of the fluid inside, and the
faces were more than expected -- a thin slice has as many faces drawn as
cells. What is left barely deflates: 16 bytes a cell and frame. A million
cells are 12 MB a frame still; fewer frames, or a part of the space, is
what would cut that. Open.

**The solver's step.** The solver chooses its step so that no cell is
crossed in less than one, and the smallest cell sets it for all. The
backend now reads the steps from the solver's log as it grows
(`OpenFoam::readSteps`, `stepAt`) and each frame carries two numbers
(`Frame::step`, `stepOfEvenCells`; the index's `steps`, `Steps` in
`getResults()`): the step taken at the frame, and the step cells all of
the study's resolution would allow -- the resolution over the fastest
fluid of the frame, and no more than the frames are apart.

- The panel shows the step beside the time of the frame played.
- `FluidPlayback.stepDoubts` (with the panel's other warnings, and on the
  console) says when the step, the middle one of the run's later half,
  is under a quarter of the other: "some cell of the mesh is far smaller
  or thinner than the rest, and the run took some N times as long for
  it". The results are not worse for it. It gives no advice: the one
  remedy tried, another resolution, did not help (below).

The quarter is a choice, between the two cases there are: the test's
run takes 0.057 s where 0.067 would do (0.85), and sec 14.11's channel
240 high took 0.0053 where 0.058 would do (0.09). The warning comes with
the results, after the run: nothing stops or warns a run while it is
slow. Open, with what would end the cause -- the mesher leaving such a
cell where its grid falls badly on a round wall.

Tests: `FluidArchive.theCellsCentresAreKeptOnceForTheFramesThatShareThem`
(frames read out of order, a mesh and faces that change mid-run, the
file's size); `OpenFoamCase.theStepsOfASolverThatChoosesItsOwn`;
`TestFlowDoubts.test_steps_held_by_one_cell_are_said`; the shedding test
checks the steps kept, that nothing is said of them, and the file under
20 bytes a cell and frame (26 before).

**Found by the runs below, and fixed**: a channel 1.5 mm deep at cells of
0.5 mm, and one 3.15 deep at 1.05, failed in the solver with no pressure
to refer to -- the mesh was one cell. The background mesh starts a cell
and a half before the fluid's box, so its cells have their centres on the
box's faces; the point the mesher is told is the fluid's was the middle
one of the fluid's own lattice pushed a little, and when that was the
last across the depth it lay in a cell the wall cuts through the middle,
from which the mesher reaches nothing. The 1 mm cases had the point
elsewhere by chance. `makeCase` now takes the point in a background cell
that is the fluid's 0.45 of a cell all round its centre
(`OpenFoamCase.theMeshersPointIsInACellClearOfTheWalls`, which fails
without it). That cells were centred on the box's faces at all is sec
14.13's.

**What the Strouhal number follows** (sec 14.11's question; Reynolds
100, the cylinder 10 mm, the fluid slid along on all four faces, frames
0.25 s apart, the number from the swing across the stream two widths
behind the cylinder over the run's later half):

| Channel high | Before, behind the cylinder | Cells | Count | Strouhal number (periods, their spread) | Run | Step taken, even cells' | File |
|---|---|---|---|---|---|---|---|
| 80 mm | 40, 110 mm | 1 mm | 23404 | 0.179 (8, 0.001) | 139 s for 100 s | 0.05, 0.068 s | 156 MB |
| 160 | 40, 110 | 1 | 47244 | 0.174 (8, 0.003) | 146 s | 0.05, 0.069 | 289 MB |
| 320 | 40, 110 | 1 | 94924 | 0.174 (8, 0.003) | 246 s | 0.05, 0.069 | 527 MB |
| 160 | 80, 150 | 1 | 73002 | 0.169 (8, 0.007) | 1166 s | 0.0051, 0.073: warned | 388 MB |
| 160 | 80, 150 | 1.05 | 67182 | 0.170 (7, 0.004) | 529 s | 0.011, 0.077: warned | 362 MB |
| 80 | 40, 110 | 0.5 | 94472 | 0.182 (13, 0.002) | 651 s for 160 s | 0.028, 0.034 | 773 MB |
| 160 | 40, 110 | 0.5 | 190152 | 0.178 (13, 0.004) | 1520 s for 160 s | 0.028, 0.035 | 1702 MB |

- The channel's faces: 0.005 between 80 and 160 high, nothing more at
  320.
- The inlet's distance: 0.005 less with it 8 widths before the cylinder
  than with it 4.
- The cells: finer ones do not bring the number down. At 0.5 mm it is
  0.003 to 0.004 more than at 1 mm, in both channels. So the coarse
  cells are not why it stands over the open stream's 0.164 to 0.167
  (still not checked against the papers); what is left of the gap, some
  0.005 to 0.01 with a far inlet and far faces, is not accounted for.
  Not tried: an inlet and an outlet farther still, cells finer than
  0.5 mm, more than one pressure correction a step, a shorter step.
- A run of fine cells from rest sheds later: at 100 s the wide fine
  run's periods still differed by a quarter (0.160 over 6); it was run
  to 160 s.
- The step's warning came for the long channel alone, at 1 mm and again
  at 1.05 mm: another resolution did not rid it of its small cells. Why
  it had them is sec 14.13.
- The file is 16 bytes a cell and frame as measured above: 1.7 GB for
  640 frames of 190000 cells.

### 14.13 Why a mesh had cells far thinner than the rest (2026-11-28)

The long channel of sec 14.12 kept as a case (the preference `KeepCase`)
and its cells' volumes written out: the small cells were not at the
cylinder. They were a whole layer before the outlet, 318 cells a sixth as
thick as the rest (0.15 mm of 1), across the full height. The same
channel 40 mm shorter at each end had none.

The background mesh started a cell and a half before the fluid's box, so
the cells the box's flat faces cut had their centres on the faces.
Whether the mesher takes such a cell as the fluid's then falls to the
last digit of where its centre is. Nearly always it did not: the cell was
left out and the next one drawn to the face, half as thick again as the
rest (this is why a channel 3 cells deep has 2 across). At that outlet
it did, and the cell was pressed onto the face it was centred on. The
mesh of one cell (sec 14.12) and, most likely, sec 14.11's cell 14 times
longer than thick were of the same cause; the last was not looked at
again.

Two ways out were tried.

- **The box's faces between cells**: whole cells across the box and two
  more about it. Every cell whole, a channel 3 deep 3 across. Four tests
  failed on it at their 1 mm: the pipe's flow inside 2.4% off the
  parabola (the test asks 2%), the turbulent pipe's loss 8.7% under
  Haaland (5%), the step's turn forwards at 3.77 step heights (4.59
  before; Armaly 5), the cylinder's swing in the first 5 s 5.4% of the
  stream (5%). Whether it comes to the same numbers on finer cells was
  not run. Not taken: every measured case of secs 14.4 to 14.12 would
  be to measure again. Kept as
  `~/.cache/fluid/f4/cell/OpenFoamCase.planes-on-faces.cpp`. What it
  shows is how much 1 mm results follow where the grid falls: the step's
  length by a sixth.
- **The centres just outside the faces**, taken: whole cells across the
  box as near the resolution as fit it, and 1.6 of them about it, in
  three more cells than across. The cells the faces cut have their
  centres 2 to 10% of a cell outside, at every face, whatever the box's
  size against the resolution; the mesher leaves them out, as it nearly
  always did. The meshes are those of before to within a tenth of a
  cell.

After: the Fluid workbench's 121 tests pass, frozen and not, none
changed. The long channel: 72674 cells, the step 0.0625 s where even
cells allow 0.072, no warning, 202 s for 100 s of flow where it took
1166; its Strouhal number 0.166 (7 periods, spread 0.006), where the
mesh with the thin layer gave 0.169.

So with the inlet 8 widths before the cylinder and the faces 8 each side
the number is in the open stream's 0.164 to 0.167 (not checked against
the papers), on 1 mm cells. Sec 14.12's finer cells giving more is of the
short channel and stands as measured; the long one was not run finer.

A space one cell across has no cell: both its faces leave the one out.
The study says "the fluid's space holds no cell at this resolution".

Tests: `OpenFoamCase.theCellsTheBoxsFacesCutHaveTheirCentresOutside`
(six sizes of box against the resolution);
`theMeshersPointIsInACellClearOfTheWalls` now on this layout.

Open: the wall's cells are half as thick again as the rest, and a round
wall is cut wherever the grid falls on it; the faces between cells, with
every case measured again, would be the cleaner mesh. The step's warning
stays for meshes this does not reach: a small cell at a slanted or round
wall.

### 14.14 The fluid's force on a part of a filled space (2026-11-28)

A Force Monitor (sec 12.8) was the particle solver's alone; a steady
flow's case refused it. Now a fluid filling its space, steady or through
time, reports it on OpenFOAM.

How:

- **The part's wall is a patch of its own.** The solver sums a force
  over a patch, and all the walls were one. `Study::buildModel` marks
  the space's faces that lie on a part a force is asked of -- neither an
  opening's nor slid along -- and gives them the patch
  `Solver::forcedPatch(model, j)`, after the slid faces', for the j-th
  of `Solver::forcedWalls(model)` (each wall once, as first asked). A
  face is told to be the part's by a point of its largest flat piece
  being on the part: on a round wall that point is off it by what the
  pieces are, so the test allows one and a half of that.
- **The case** (`OpenFoamCase.cpp`) writes each as `forced<j>.stl`, a
  wall for the mesher and the fields (their walls are every patch not
  named), and a `forces` function object `force<j>` at every step, told
  the density: the solver's pressure is over it, and the table
  (`postProcessing/force<j>/0/force.dat`) is then in newtons.
  `Case::forces` names them.
- **The backend** takes a row a step from each table with the pressure
  probes' and gives a monitor the force along its direction
  (`OpenFoam::forceAlong`). A steady flow's values are a step each; the
  last is the settled one.
- **The wall units** of a turbulent flow (sec 14.6) are now of a wall in
  pieces: the least, the most, and the mean by each piece's area
  (`Case::wallAreas`, `readWallUnits` with them).
- `Capabilities::forces` is the backend's, not an analysis's: under a
  free surface the case says "the force on a part is not reported of a
  fluid under a free surface". A part the fluid touches nothing of is
  refused too.
- `buildModel()["Domain"]["Forced"]` has what the fluid touches of each
  such wall, m^2; `["Areas"][0]` is the rest of the walls.

Measured:

- **The pipe of sec 14.4** (Reynolds 10): the fluid drags it by the
  pressure it loses over its face, less a third of rho U^2 over the face
  that its motion takes going from one speed all over to a parabola:
  0.02633 N. The monitor on the tube: 0.02648 N, 0.5% over. Across the
  pipe 3e-10 N.
- **The turbulent pipe of sec 14.6** (Reynolds 30000): 0.2415 N, 0.94 of
  the pressure lost over the face (0.2562 N); the rest is what a
  turbulent profile's momentum takes, some 2% of rho U^2 over the face
  (0.014 N). Its friction factor is 0.984 of Haaland's and its wall
  units (25 to 80, mean 53) as before the wall was in pieces.
- **The cylinder of sec 14.11** (Reynolds 100, 1 mm cells), over 1/2 rho
  U^2 and the cylinder's face:

| Channel | Drag, mean | Its waver | Lift, each way | Strouhal number, lift | from the fluid behind |
|---|---|---|---|---|---|
| 80 high, 40 before, 100 s | 1.56 | 0.04 | 0.44 | 0.179 (6 periods) | 0.179 |
| 160 high, 80 before, 160 s | 1.42 | 0.03 | 0.41 | 0.168 (10 periods) | 0.168 |

  The lift's period is the eddies'; the drag wavers at half that period
  (2.85 s against 5.60) once settled -- at 64 s, where the test ends, it
  does not yet, and the test does not ask it. The long channel's 0.168
  is of 160 s; sec 14.13's 0.166 was of 100 s and 7 periods.
- **Against others' computations** of an open stream at this Reynolds
  number -- Braza 1.364 and 0.25 each way, Liu 1.35 and 0.339, Ding
  1.325 and 0.28, Strouhal 0.16 to 0.165, as tabled in arXiv 2010.01702
  by a search's account, none of them read -- the long channel is 4 to
  7% over in drag and a fifth to two thirds over in lift. Not run: finer
  cells, to see whether the lift comes down; the cylinder is 10 cells
  across and cut by a square grid.

Tests: `OpenFoamCase.theForceOnAPartOfAFilledSpace`,
`theForcesReadBack`, `theWallUnitsOfAWallInPieces`;
`TestOpenFoamPipe.test_the_fluid_drags_the_pipe_by_the_pressure_it_loses`
(to 1.5%); the turbulent pipe's test asks 0.90 to 1.0 of the pressure
lost; `TestOpenFoamShedding` asks a drag coefficient of 1.4 to 1.65, a
lift over 0.3 each way about nothing, and the lift's period within 5% of
the eddies'; `TestInlets.test_a_backend_that_has_none_says_so` now has
OpenFOAM refuse the force under a free surface by its case.

Open: the torque, and the pressure's and the friction's shares (the
solver writes both); a chart of a monitor in the panel; the force under
a free surface; a coefficient worked out by the study.

### 14.15 Layers of cells at the walls, sized by the flow (2026-11-29)

Sec 14.8 tried layers and built none: no setting held across the cases.
Taken up again by the route it named, a mesh made for its walls, and
then back to the snapped one; the pipe of sec 14.6 throughout (10 mm
across, water), the friction factor against Haaland's.

**What k-omega SST says on a perfect mesh.** The pipe as an
axisymmetric wedge from blockMesh, 800 mm long, 80 cells across the
radius graded to 5 um at the wall (0.4 wall units): at Reynolds 30000,
60 to 80 widths in, 0.02328 against Haaland's 0.02332, 0.1% under. The
model is right; whatever is off is the mesh. The same wedge says how far
a short pipe is from its own flow: 0.0225 at 10 to 20 widths in, 0.0230
at 20 to 40 -- the 300 mm pipe of the tests costs some 2%.

**The first cell is what matters.** The wedge with 12 to 30 layers and
a core of 1, 0.5 or 0.33 mm, every other choice held:

| Reynolds | First layer | Wall units, its centre | Growth, layers | Off |
|---|---|---|---|---|
| 30000 | 10 um | ~1 | 1.1 to 1.3, 12 to 30; core 0.17 to 1 mm (6 runs) | -3.7% to -6.9% |
| 30000 | 2 um | ~0.2 | 1.3, 18 | +0.2% |
| 30000 | 50 um | ~4 | 1.15, 12 | +4.0% |
| 10000 | 4.8 um | ~0.15 | 1.3, 15 | +2.7% |
| 10000 | 12 um | ~0.4 | 1.3, 12 | -0.1% |
| 100000 | 0.64 um | ~0.15 | 1.3, 22 | -0.9% |
| 100000 | 1.6 um | ~0.4 | 1.3, 19 | -3.4% |

The core's size moved it by 1.5 points, growth and the stack's depth by
less. A first layer of a third of a wall unit, by its thickness, is
within 3% from 10000 to 100000; at one wall unit it is 3% to 5% under.
Sec 14.8's runs had their first cells at 1 to 30 wall units, the range
this says is worst, and its thinnest was still about one.

**A mesh made for its walls: Netgen, tried and not taken.** Netgen is in
the environment (6.2.2602, already FEM's), meshes the solid itself, and
lays prism layers on a tetrahedral mesh (`BoundaryLayerParameters`).
Its own OpenFOAM export crashes on prisms and its Gmsh export writes to
a micron, so the meshes went through a polyMesh writer of my own (faces
turned by the geometry). The pipe 300 mm, Reynolds 30000:

| Netgen mesh | Cells | Off (by the wall's shear) | Run |
|---|---|---|---|
| 1 mm tets, 6 layers from 50 um | 207 k | -8.5% | 134 s |
| 1 mm tets, 12 layers from 10 um | 340 k | -16% | 239 s |
| the same, as its dual (`polyDualMesh`) | 150 k | -20% | 85 s |
| 0.5 mm tets, 12 layers from 10 um | 1.7 M | -14% | 2219 s |
| 1 mm tets, 18 layers from 2 um | 470 k | -11% | 3998 s, not settled |
| 12 layers from 10 um, least-squares gradients | 340 k | -12%, pressure not settled | 3656 s |

Hexes with the same layers were 7 to 10 points nearer and ran 15 to 60
times faster. Not taken. `refineWallLayer`, which halves the cells at a
wall again and again, left four cells inside out at the pipe's ends of
the snapped mesh: not taken either.

**Built: snappyHexMesh's own layers, sized in metres by the flow.** The
snapped mesh as before, its layers asked for by thickness rather than
as shares of the cell, which is what sec 14.8 did not try. On 1 mm cells
at Reynolds 30000 17 layers from 2 um went on over the wall (15.9 on
average, 95.5% of the wall faces under 3 wall units; the rest are at
the pipe's ends). At 100000 they did not until the twist check was held
looser (4.8 of 21 layers at `minTwist 0.02`, 19.1 at 0.001: a layer a
thousandth of its cell thick makes a twisted face of a snapped cell).

| Reynolds | 1 mm, no layers (sec 14.6) | Layers by the rule | Steps, run |
|---|---|---|---|
| 10000 | -11.6% | -0.5% | settled by 200; residuals stall, 3000 in 1142 s |
| 30000 | -2.6% | -1.5% | 191, 153 s (13 s without) |
| 100000 | +1.6% | -0.5% | 217, 234 s |

The pressure's loss; by the wall's shear stress each is 1 to 3 points
lower, nearer the wedge's short pipe. On 0.5 mm cells at 30000: -4.9%,
783 s.

- **The study**: `WallLayers`, for a turbulent steady flow, off by
  default -- older files and the validations run as they did. The
  panel's "Layers of cells at the walls", under "Flow", for a turbulent
  one. The model's `wallLayers`; a turbulent model's signature changes
  with it, a laminar one's does not.
- **Sizing** (`OpenFoam::wallLayers`): from the inlet of the greatest
  Reynolds number, the friction velocity u sqrt(f / 8) with Haaland's f,
  the first layer 0.3 nu / that; each 1.3 times the one before, as many
  as reach half a cell, at most 30. On every wall patch, the one a force
  is asked of too. With layers, and only then, the mesher's checks are
  held looser: `minTwist 0.001`, `minVol 1e-18`, `minDeterminant 1e-6`.
- **The results** keep how many layers and the first's thickness
  (`WallLayers`, `FirstLayer`; `buildModel()` has them too). The panel's
  doubts: with layers the wall model's range is not asked; their first
  cells over one wall unit in the mean are said (a faster flow inside
  than at the inlet needs them thinner).

Tests: `OpenFoamCase.layersOfCellsAtTheWalls`;
`FluidModel.signatureFollowsTheModel`, `aFieldOnFacesAndTheOpenings`
(kept and read back); `TestFlowDoubts.test_wall_layers_are_held_to_their_own_range`;
`TestOpenFoamPipe.test_layers_at_the_walls_mend_a_pipe_too_fine_for_the_wall_model`
(Reynolds 10000 on 1 mm, to 5%, 400 steps).

Open: the run at 10000 whose omega residual stalls at 1.6e-4 while the
pressures stand still from step 200 -- the panel says it did not settle;
the faces at an opening's rim that get no layers; a flow whose fastest
part is not its inlet's (the layers are sized by the inlet); layers for
a flow through time; the backward-facing step of sec 14.9 turbulent
with layers, against Armaly; a wedge-made reference in the suite.

### 14.16 A cavity stirred by its lid, against Ghia (2026-11-29)

The most often computed of all flows: a square cavity full of fluid,
its lid sliding along itself, the fluid inside turning in one great
eddy (and, at Reynolds 1000, small ones in the bottom corners). The
reference is Ghia, Ghia and Shin 1982, Table I -- the speed along the
lid's way down the vertical line through the middle, over the lid's, at
17 heights, Reynolds 100 and 1000, from a 129 x 129 grid. **The table
is taken from one copy of its data** (a gist of `ghiau.txt`), not
checked against the paper; Table II (the other line) was not found.

The case (`FluidTests/Cavity.py`): 50 mm square, the walls 2 mm thick,
the lid a part of its own whose bottom face moves along x; three cells
deep, the front and back faces ones the fluid slides along (sec 14.11),
so the flow is the same in every slice. Water-like, nu 1e-6; the lid
at 2 mm/s for Reynolds 100, 20 mm/s for 1000. Laminar SIMPLE as the
pipe's (sec 14.2), its residual marks `p 1e-7; U 1e-8`.

| Reynolds | Cells | Worst off Ghia (of the lid's speed) | Mean off | Steps, run |
|---|---|---|---|---|
| 100 | 1 mm (49 x 49 x 2) | 0.005 | 0.002 | settled, 8 s |
| 100 | 0.5 mm (99 x 99 x 2) | 0.005 | 0.002 | 3445, 171 s |
| 1000 | 1 mm | 0.033 | 0.012 | settled, 8 s |
| 1000 | 0.5 mm | 0.009 | 0.004 | 2621, 96 s (not settled in 2000, 114 s) |

The worst at 1000 is near the bottom, where the return flow is fastest
under the eddy's core (y 0.05 to 0.10 of the side), and finer cells
take it from a thirtieth to a hundredth. At Reynolds 100 finer cells
moved nothing: the 0.005 left, ours a little faster near the lid, was
not chased. On 0.5 mm the residuals fall tenfold in some 500
steps, steadily -- the panel's "not settled" is right, and more steps
settle it (3445 at Reynolds 100, 2621 at 1000); the profile was already
within 0.005 at step 2000.

The mesher's cells are fitted to the walls' box (sec 14.13), not to the
cavity: 49 across the 50 mm, and two across the three cells' depth.
The test samples the two columns nearest the middle wherever they fall,
meant across the depth, and takes the middle between them.

What was built:

- **A moving wall** (`Fluid::MovingWall`, the command "Moving Wall",
  `FluidPlayback.addMovingWall`): a flat face of one of the walls that
  moves along itself at a speed, as a belt or a lid does; the wall
  stays where it is. `Direction` (along the face's longest straight edge
  when added) has its part across the face left out; one square to the
  face is refused. A study of a free surface it is added to becomes one
  of a steady flow. `Density` and `Viscosity` are the fluid's when the
  study has no inlet to say them.
- **The model**: `movingWalls` (source, face, velocity, material); each
  a patch of the domain of its own after the walls a force is asked of
  (`movingPatch`); in the signature (a model with none is numbered as
  before). Study marks the domain's triangles on a moving face as it
  marks the slid ones.
- **A space with no opening**: a steady flow or one through time needs
  an inlet or a moving wall, and an outlet only with an inlet. With no
  outlet nothing holds the pressure, so it is held at 0 at the point the
  mesher starts from (`pRefPoint`). The moving patch's velocity is a
  `fixedValue`; the solver's step through time counts its speed.
- **Found on the way: the faces of a patch of their own were not drawn.**
  The backend read back the pressure on the faces of `wall`, the
  openings and `slide` only: the lid had none, and a cut across the
  cavity found no fluid (each row of its grid crossed the outline once).
  The walls a force is asked of (sec 14.14) were missing the same way --
  the cylinder in its channel was drawn without its pressure. The pipe
  of sec 14.14 hid it: all its wall is the forced tube, the plain walls'
  patch had no faces, and OpenFOAM takes `patches (wall)` with no patch
  of that name for the group of every wall-type patch. Now
  `OpenFoam::skinPatches` says which patches are written and read, in
  one place, and leaves out the plain walls' when it has no faces.
- **Refused**: a turbulent space with no inlet (k-omega SST's eddies
  are sized from one); a moving face the fluid does not touch, one not
  flat, one of another space than the fluid's; a moving wall of a free
  surface.

Tests: `OpenFoamCase.aSpaceStirredByAMovingWall` (the case's files and
the refusals); `FluidModel.aSteadyFlowsParts` (the signature);
`OpenFoamCase.theForceOnAPartOfAFilledSpace` (the patches drawn, the
plain walls' left out with no faces);
`TestOpenFoamCavity.test_the_model_of_a_cavity` (the face, its velocity
along it, its area) and `test_the_eddy_in_a_cavity_is_ghias` (Reynolds
100 on 1 mm, within 0.01 of the lid's speed at every height, settled,
nothing the panel says against it, the faces drawn all the space's, a
cut through the middle); `TestOpenFoamPipe.test_the_fluid_drags_the_pipe_by_the_pressure_it_loses`
(the faces drawn the tube's and the openings').

Open: Ghia's paper itself and Table II; Reynolds 1000 in the suite
(0.033 on 1 mm cells); a moving wall in a flow with inlets (it is
allowed, not measured); a face that turns, as a shaft's (a rotating
wall); a turbulent space stirred by a wall alone.

### 14.17 The residuals, as the run goes (2026-11-29)

A steady flow's run stops when its solver has settled: when at one step
the first initial residual of every field it solves is under a mark --
how far the step's equations were from holding when it began them. Till
now the panel said only that the run had or had not settled, and of one
that had not, "give it more steps". The marks are the ones the laminar
pipe (sec 14.2) and the turbulent pipes (sec 14.6) were measured with:
U 1e-8 and p 1e-7 in layers; U 1e-6, p 1e-5, k and omega 1e-6 turbulent.

Built:

- **The marks in one place** (`OpenFoam::residualMarks`): the case's
  `residualControl` is written from them, and the reader takes the same
  fields. None for a flow through time, which runs to its end.
- **The log read as the solver writes it** (`OpenFoam::readResiduals`):
  each step's first initial residual of each field -- a vector's the
  largest of its three parts', as OpenFOAM's own check takes it -- a step
  taken whole when the next begins or at "End", the rest read again at
  the next look. Through the sink (`FrameSink::residualFields`,
  `residuals`) into the results (`residuals.npy`, the fields and marks in
  the index) and, as the run goes, into the study's own copy:
  `Study.getResiduals(start)` gives the rows from 'start' on, of the run
  going on or else of the kept results; `getResults()["Residuals"]` the
  kept ones.
- **The panel's chart**: under the run's line, each field's residual on a
  scale of tenfolds against the steps, its mark dashed in its colour (the
  four in the categorical palette's fixed order); it grows as the run
  goes and is drawn again from the results.
- **What the panel says of a flow that had not settled**
  (`FluidPlayback.settling`): of each field over its mark at the last
  step, a straight line through the log of its last quarter of steps --
  how many steps it took to fall tenfold, and how many more would take it
  to its mark at that rate. Falling: "some N more steps should settle it:
  give it M in all" (M rounded up to a 500). Too slow to get there in ten
  times the steps it had, or not falling: it "stopped falling", and more
  steps will not settle it -- the monitors say whether the pressures and
  forces stand still regardless. Results kept before, without residuals,
  get the old sentence.

Measured, on the manual's runs:

| Case | Steps given | What the panel said | What happened |
|---|---|---|---|
| Cavity, Reynolds 1000, 0.5 mm (sec 14.16) | 2000 | U at 8.5e-8 and p at 1.2e-7, tenfold in some 670 and 680 steps: some 600 more, give it 3000 | given 3000, settled at 2621 |
| Pipe with layers, Reynolds 10000, 1 mm (sec 14.15) | 800 | all four stopped falling (omega at 1.7e-4, U at 8.5e-5): more steps will not settle it | both pressures moved under 0.0003 of their value over the last 400 steps |

The pipe's residuals stand still from some step 200 on, and so do its
pressures; why the residuals stop where they do was not looked into.

Tests: `OpenFoamCase.theResidualsASteadyFlowSettlesBy` (the marks and the
case's `residualControl`, the log in two stretches, a field not solved,
a vector's parts); `FluidArchive.aFieldOnFacesAndTheOpenings` (kept and
read back); `TestSteadyDoubts` (falling: how many more; stalled; none
over its mark); `TestOpenFoamCavity.test_the_eddy_in_a_cavity_is_ghias`
(a row a step, each field under its mark at the last, `getResiduals`
from a row on); `TestOpenFoamPipe.test_a_turbulent_pipe_loses_what_haaland_says`
(the four fields, each solved every step).

Open: a flow through time's residuals (each step's, which say how well
the step converged rather than whether the flow has settled); the panel
stopping a run that has stalled, or one whose monitors stand still,
without waiting for its last step; other backends' residuals.

### 14.18 An inlet given by its flow rate or its pressure (2026-11-29)

An inlet was given by its speed alone. Now `Inlet.Given` says what it is
given by: **Speed** (as before; files keep it), **Flow rate**
(`FlowRate`, what comes in), or **Pressure** (`Pressure`, the total
pressure at the face over the surroundings', of a fluid that fills its
space).

- **Flow rate.** The model's `InletBy::FlowRate` and `flowRate` (m^3/s);
  the study works its speed out over the area of the fluid's own part of
  the face (the domain's patch, as `widthOf` takes it; the face of a free
  surface's inlet whole), so all that needs a speed -- the Reynolds
  number, the eddies that come in, the layers at the walls, the solver's
  step, the particle backends -- has one. OpenFOAM is given
  `flowRateInletVelocity` with the volume itself: what comes in is held
  whatever area the mesh gives the face.
- **Pressure.** `InletBy::Pressure` and `pressure` (Pa): `totalPressure`
  over the density for p, `pressureInletVelocity` for U (the fluid comes
  in square to the face). Before the run the inlet's speed is the most
  the pressure could make, sqrt(2 p / density): the solver's step and
  the layers at the walls take that (thinner layers than the flow needs,
  not thicker). The eddies that come in are a twentieth of the speed the
  solver finds there and 7% of the width (`turbulentIntensityKinetic
  EnergyInlet`, `turbulentMixingLengthFrequencyInlet`). After the run
  the Reynolds number kept is of what came in at the last frame. A free
  surface's inlet given by pressure is refused.
- **Its U settles by a looser mark.** On the laminar pipe the U residual
  of a run pushed by a pressure swings between 3e-7 and 3e-6 from step
  300 on, with `pressureInletOutletVelocity` and `pressureInletVelocity`
  alike, while what comes in stands still to 1e-8 of itself from step
  200: held to 1e-8 it never settles (sec 14.17's panel said U "stopped
  falling"). A model with such an inlet holds U to 1e-6, the turbulent
  flows' mark: the pipe met it at step 153, what came in then 8e-6 off
  its last.
- **The signature** takes what an inlet is given by and its values only
  when not its speed: kept results of speed inlets stay theirs.
- **The panel's Inlet command** asks what the fluid comes in by (Speed,
  Flow rate in l/min, and for a filled space Pressure in Pa), then the
  value. `FluidPlayback.addInlet(study, part, face, speed=, flowRate=,
  pressure=)`, one of the three.

Measured, the laminar pipe of sec 14.4 (Reynolds 10):

| Given | What came in | Steps |
|---|---|---|
| 7.854 ml/s (SPEED over the round face) | 7.854 ml/s in and out, to 1e-3; the loss between the monitors Hagen-Poiseuille's to 1% | settled at 104 |
| 320 Pa | 7.596 ml/s, 0.967 of Hagen-Poiseuille's through the whole length for 320 Pa; the inlet face's mean pressure 314.4, 0.997 of the total less half the density times the mean speed squared | settled at 153 |

Of the 3% short of Hagen-Poiseuille, the speed's share of the pressure is
1.5% (4.6 Pa); the rest was not looked into -- the flow taking its shape
near the inlet would be the first place to look.

Tests: `OpenFoamCase.anInletByItsFlowRateOrItsPressure` (U, p, k, omega
of each, the looser mark); `FluidModel.aSteadyFlowsParts` (the
signature); `TestSteady.test_an_inlet_by_its_flow_rate_or_its_pressure`
(what each needs, refused of a free surface, addInlet's one of three);
`TestOpenFoamPipe.test_an_inlet_by_its_flow_rate_lets_in_just_that` and
`test_an_inlet_by_its_pressure_lets_in_what_the_pipe_takes`.

Open: an outlet given by its flow rate; a pressure inlet on a particle
backend; a profile across the face (a pipe's, or a measured one); an
inlet's values changing through time.

### 14.19 Openings picked by their rims, closed by lids the study makes (2026-11-29)

Sec 5.2 had the openings "closed at the openings by lids the user picks
or the study finds"; sec 14.3 built only the first: an opening without a
lid drawn left no closed space. Now an Inlet's or an Outlet's `Face` may
name the edges of the opening's rim instead of a face.

- **The lid** (`lidOf` in `Study.cpp`): the edges joined into wires
  (`ShapeAnalysis_FreeBounds`); one, closed and flat
  (`BRepBuilderAPI_FindPlane`), or the error says the edges "make no one
  closed flat loop". A flat face on it; the fluid's side is the one the
  part's faces meeting the rim lie on, weighed by their areas, faces in
  the loop's plane left out -- a pipe's bore meets its end's rim on the
  pipe's side, the end's ring lies in the plane. The face turned to the
  fluid is the opening's face; a prism a tenth of the loop's size thick
  outward of it is a wall of the model, named by the opening. With no
  face of the part beside the rim off its plane, the side cannot be told
  and the rim is refused.
- **Only of a fluid that fills its space.** A free surface's inlet stays
  a face of a part: an edge there is "not a face", as before.
- **The commands** take the edges picked on one part as one opening
  (`openingsPicked`); `addInlet`/`addOutlet` take a list of edge names
  for the face, and the label names the rim.
- A rim picked is the bore's own: the outlet's area is the bore's, where
  a drawn lid's whole face (sec 14.3's test) was the lid's.

Measured: the tube of `TestSteady` with no lids drawn, opened by the
bore's round edges at either end -- the space's volume and its three
patches' areas within 1e-3 of the drawn lids', the space's box the same,
the inlet's way in +x. On OpenFOAM the pipe of sec 14.4 opened so: 7.858
ml/s in and out at 0.1 m/s, settled at step 103, the loss between the
monitors Hagen-Poiseuille's to 1%.

Tests: `TestSteady.test_an_opening_picked_by_its_rim_is_closed_by_a_lid_the_study_makes`,
`test_a_rim_that_is_no_closed_flat_loop_is_refused` (a straight seam;
both round edges of an end; a free surface); `test_what_a_steady_flow_needs`
now names a vertex for "not a face"; `TestOpenFoamPipe.test_openings_picked_by_their_rims_are_closed_by_the_study`.

Open: an opening found with nothing picked (every open rim of the walls
closed, the user saying which is the inlet); a rim of several parts'
edges; a lid drawn in the 3D view.

### 14.20 F2 step 1: a free stream past the parts (2026-11-29)

F2's external domain (sec 6): the fluid streaming past parts from far
off rather than filling the space inside them.

- **`Fluid::FreeStream`**, a child of a study of a fluid that fills its
  space: `Direction` (one of the axes, either way: the box's faces are
  square to the stream), `Speed`, `Density`, `Viscosity`, and how far the
  box reaches from the walls in their size -- `Upstream` 5, `Downstream`
  15, `Across` 5 -- and `FarCell`, the cells far off (0: eight times the
  resolution). The command "Free Stream"; `FluidPlayback.addFreeStream`.
- **The box is a wall like any other** (`Study::buildModel`): a shell a
  tenth of the walls' size thick about the box, added to the walls, so
  that the space finder of sec 14.3 finds the box less the parts as the
  closed space inside. The shell's inner face upstream is an inlet at the
  stream's speed, the one downstream an outlet at the surroundings'
  pressure, the four others faces the fluid slides along (sec 14.11).
  Refused: another inlet or outlet in the study, a direction off the
  axes, no speed, no walls, a free surface.
- **Its size**: the walls' -- the inlet's `length` (new in the model) is
  the walls' greatest size, so the Reynolds number and the eddies that
  come in are of the parts, not of the box's face; the resolution left to
  the study and the pieces the round faces are cut into are of the walls'
  smallest side, not the box's.
- **Cells coarse far off** (`Model::farResolution`): the background mesh
  of those, a power of two of the resolution, and the walls -- all the
  patches the fluid holds to -- cut down to the resolution that many
  levels on (`level (n n)`), the openings and the slid faces left at the
  background's; `nCellsBetweenLevels 3`. In the signature when used.
- **The far cells in what is drawn**: a cut's and a tracer's value is of
  the cell centres about a point within the walls' cell; far off there
  are none that near, and the cut came out as squares about each far
  cell's centre, the tracers stopped where they were let go.
  `CellLookup` asks the walls' cells first and, where fewer than four are
  near, the far cells' (`ResultsIndex::farSpacing` keeps their size).

Measured: a ball 10 mm across, water-like (nu 1e-6), its drag
coefficient against Schiller and Naumann's 24/Re (1 + 0.15 Re^0.687)
(the form as in arXiv 1506.00478 and 1012.5205; the fuller Clift-Gauvin
correlation differs by 0.002 at Re 100 and is quoted within some 6% of
measurements, arXiv 2308.05272):

| Reynolds | At the ball / far | Cells | Cd | Over S-N | Steps, run |
|---|---|---|---|---|---|
| 100 | 0.5 / 4 mm | 47805 | 1.1185 | +2.5% | 223, 9 s |
| 100 | 0.25 / 2 mm | 333035 | 1.1064 | +1.3% | 209, 60 s |
| 20 | 0.5 / 4 mm | 47805 | 2.7401 | +5.0% | 175, 8 s |
| 20 | 0.25 / 2 mm | 333035 | 2.7530 | +5.5% | 170, 56 s |
| 20 | 0.5 / 4 mm, Across and Upstream 10 | 182821 | 2.7113 | +3.9% | 178, 28 s |

At 100 finer cells move it towards the fit; at 20 they do not, and a box
twice as wide takes 1% off -- a slow flow feels its sides further off.
The 4% left at 20 is inside the fit's own scatter; it was not chased.

Tests: `OpenFoamCase.cellsCoarseFarFromTheWalls`, `FluidModel.aSteadyFlowsParts`
(the signature), `FluidTracers.throughCellsCoarserThanTheReach`,
`FluidSection.throughCellsCoarserThanTheReach`; `TestFreeStream` (the box,
its faces' areas, the volume less the ball, the inlet's way and speed,
the resolutions, the Reynolds number; what cannot be);
`TestOpenFoamSphere.test_a_spheres_drag_is_schiller_and_naumanns` (Re 100,
5%, settled, the stream in and out over the box's whole face).

Open: a stream off the axes (the box's sides would be part inlet, part
outlet); a box sized from the Reynolds number; the faces of the box not
drawn in the view (only a cut shows inside).

### 14.21 F2 step 2: a force's coefficient, worked out by the study (2026-11-30)

A force in a free stream is read as its coefficient, the force over half
the stream's density by its speed squared by an area; sec 14.20's test
worked it out by hand.

- **The force it is 1 at** (`Solver::Monitor::reference`, N): set by
  `Study::buildModel` for each force monitor of a study with a free
  stream, 0 without one. Not in the signature: no run depends on it.
- **The area**: the monitor's new `Area`, or when 0 the part's as the
  stream sees it, `Solver::shadowArea` -- the part's triangles laid flat
  along the stream on a grid 2048 across the shadow's longer side, a
  square counted when its middle is under any triangle, so that a part
  behind another, or a hollow, is counted once. The triangles are made
  for it, 2e-4 of the part's size off its faces: those the cells are made
  from are a quarter of a cell off, and at 0.5 mm cells would leave some
  3% of a 10 mm ball's shadow out (by the geometry; not measured). The
  ball's shadow comes out within 1e-3 of pi r^2 (`TestFreeStream`).
- **A force across the stream** -- lift -- is over the same area, the one
  seen along the stream.
- **Kept and shown**: the file's index keeps `reference` with the monitor
  when there is one; `getResults` gives the monitor `Reference` and
  `Coefficients`, one a sample as `Values`; `buildModel` gives
  `References`; `Frames.monitorsAt` a row of kind `Coefficient` under the
  force's, and the panel's table shows it. Results kept before have none.

Tests: `FluidModel.theShadowOfASurface` (a cube face on, edge on, corner
on; one behind another; none); `TestFreeStream.test_a_forces_coefficient_in_a_stream`;
`TestOpenFoamSphere` (the study's coefficient is the one by hand to 2e-3,
and the panel's row).

### 14.22 F2 step 3: a stream in a plane, and a cylinder in it (2026-11-30)

A long cylinder across a stream is a flow in a plane; in sec 14.20's box
it would be a short rod with the fluid going round its ends.

- **`FreeStream.Flat`** (No, X, Y, Z): along that axis the box is only as
  thick as the walls, reaching no further, and the fluid slides along its
  two faces there as along the other sides. The walls' size -- for how
  far the box reaches, the Reynolds number, the resolution left to the
  study -- is then theirs in the plane. Refused: flat along the stream;
  walls of no thickness there. `addFreeStream(..., flat="Y")`.
- **Three far cells thick, at least.** Of the cells of the background
  mesh the box's faces cut, the mesher keeps those whose centres are
  inside (sec 14.13). A box one far cell thick has none (measured: "the
  fluid's space holds no cell"); two thick has one layer, every cell of
  which has all its corners on the box's faces, and snappyHexMesh cuts
  such cells off: the mesh came out as 1 cell, and simpleFoam stopped for
  want of a reference pressure (measured, 8 mm thick with 4 mm far
  cells). With `FarCell` left at 0 the study now takes the far cells as
  large as leave the box 2.5 of them thick or more (three, rounded), up
  to eight of the resolution; a `FarCell` given larger is refused by name.
- **The box reaches further in a plane.** `addFreeStream` with `flat`
  sets `Upstream` and `Across` to 20 rather than 5; the properties'
  defaults are as before. Measured, the cylinder 10 mm across and 6 mm
  long, water-like, cells 0.5 mm at it and 2 mm far off, steady, against
  Dennis and Chang's 2.045 at a Reynolds number of 20 and 1.522 at 40
  (J. Fluid Mech. 42, 1970 -- second-hand, as other papers' comparison
  tables quote them; the paper itself was not read):

| Reynolds | Upstream / Across / Downstream | At the cylinder | Cd | Over D-C | Steps, run |
|---|---|---|---|---|---|
| 20 | 5 / 5 / 15 | 0.5 mm | 2.3593 | +15.4% | 267, 6 s |
| 20 | 5 / 10 / 15 | 0.5 mm | 2.2707 | +11.0% | 323, 9 s |
| 20 | 5 / 20 / 15 | 0.5 mm | 2.2622 | +10.6% | 346, 17 s |
| 20 | 20 / 20 / 15 | 0.5 mm | 2.0583 | +0.7% | 381, 29 s |
| 20 | 20 / 20 / 15 | 0.25 mm | 2.0639 | +0.9% | 425, 37 s |
| 20 | 40 / 40 / 30 | 0.5 mm | 2.0198 | -1.2% | 557, 169 s |
| 40 | 5 / 10 / 15 | 0.5 mm | 1.6886 | +10.9% | 491, 12 s |
| 40 | 20 / 20 / 15 | 0.5 mm | 1.5374 | +1.0% | 387, 30 s |
| 40 | 40 / 40 / 30 | 0.25 mm | 1.5150 | -0.5% | 388, 145 s |

  It is the inlet 5 diameters upstream that costs 10%: the sides further
  off alone take off 4% and then nothing; the cells at the cylinder move
  it 0.3%.
- **Through time at a Reynolds number of 100** (the same box, 20 / 20 /
  15, from rest, 0.5 s a sample; the mean over whole eddies of the last
  40% of the run):

| At the cylinder | Run to | Mean Cd | Force across, half its swing | Strouhal | Run |
|---|---|---|---|---|---|
| 0.5 mm | 150 s | 1.341 | 0.349 | 0.1556 | 422 s |
| 0.25 mm | 110 s | 1.326 | 0.328 | 0.1553 | 565 s |

  Sec 14.14's second-hand ranges are 1.33 to 1.36 for the drag and 0.25
  to 0.34 for the force across; the Strouhal number is 5% under the
  0.164 of an open stream, and finer cells at the cylinder do not move
  it. The eddies travel through the 2 mm cells far off, five across the
  cylinder's width, where sec 14.13's channel had 1 mm cells all through
  and 0.166; whether that is the 5% was not measured (1 mm far cells in
  this box are some million cells).

Tests: `TestFreeStream.test_a_stream_in_a_plane` (the box, its volume
and faces, the shadow the cylinder's width by its length, the far cells
the study takes, what is refused);
`TestOpenFoamCylinder.test_a_cylinders_drag_is_dennis_and_changs` (Re 20
to 3%, no force across).

Open: a flat stream's box not three cells thick but one (a mesh extruded
from a face). The Strouhal number's 5% is the wake's cells: sec 14.23.

### 14.23 F2 step 4: cells kept fine along the wake (2026-11-30)

Sec 14.22's cylinder shed its eddies 5% slower than an open stream's
0.164, whatever the cells at the cylinder. It is the cells the eddies
are carried through: behind the cylinder they were the far cells, 2 mm,
five across its width.

- **`FreeStream.Wake`**: how far downstream of the walls the cells stay
  finer, in the walls' size; 0, the default, is as before. The box they
  are finer in is the walls' own, half their size wider to each side and
  upstream, that many sizes on downstream, and no further than the
  stream's box; of a flow in a plane all its thickness.
  **`FreeStream.WakeCell`** is their size, 0 twice the resolution. The
  mesher refines the background's cells in that box (a
  `refinementRegions` box, `mode inside`) by as many levels as bring the
  far cells down to it: a power of two of the resolution, like the far
  cells themselves, and never finer than the walls'.
- `Solver::Model::finer` holds such boxes, and is part of the model's
  number where the cells are not all of one size; `buildModel()` lists
  them as `Finer`.
- **Measured** (OpenFOAM v2412; the cylinder of sec 14.22 at a Reynolds
  number of 100, 0.5 mm cells at it, 2 mm far off, the box 20 / 20 / 15,
  `Wake` 15 -- to the outlet; the mean over whole eddies of the last 40%
  of the run):

| Cells of the wake | Run to | Mean Cd | Force across, half its swing | Strouhal | Run |
|---|---|---|---|---|---|
| 2 mm (no `Wake`) | 150 s | 1.341 | 0.349 | 0.1556 | 422 s |
| 1 mm | 110 s | 1.348 | 0.338 | 0.1633 | 875 s |
| 0.5 mm | 190 s | 1.359 | 0.362 | 0.1656 | 4010 s |

  With 1 mm cells the Strouhal number is 0.4% under 0.164, with 0.5 mm
  1% over; the drag stays in sec 14.14's second-hand 1.33 to 1.36, the
  force across with 0.5 mm cells is over its 0.25 to 0.34. The steady
  mesh grows from 77680 cells to 94702 with the 1 mm wake; the run is
  twice as long, the solver's steps being shorter.
- With 0.5 mm cells the eddies start late: the first run, to 110 s, was
  still growing at its end (the force across reached its full swing only
  about 130 s in, where it had by 70 s with 2 mm cells), and what it gave
  -- 0.1583, Cd 1.292 -- was of a flow not yet settled. Nothing in the
  results says a flow through time has reached its cycle: open.
- `Wake` stays 0 by default: a steady flow has no use for it (the drag
  at a Reynolds number of 20 is the same to 3% with it, by the test), and
  it doubles a run through time.

Tests: `TestFreeStream.test_a_streams_wake` (the box, in space and in a
plane, either way along the stream);
`TestOpenFoamCylinder.test_a_cylinders_wake_has_finer_cells` (the cells
counted between 2 and 5 diameters downstream, the drag kept).

Open: the wake's box following a stream not along an axis. Telling when
a flow through time has reached its cycle: sec 14.24.

### 14.24 A flow through time that has not come to its cycle (2026-11-30)

Sec 14.23's run with 0.5 mm cells in the wake ended at 110 s with its
eddies still growing, and nothing said so: its Strouhal number and drag
were read as results.

- **`FluidPlayback.cycleChange(values, scale)`**: what the highest and
  the lowest of a monitor's values in the run's last eighth moved by from
  those of the eighth before, the larger of the two, over `scale`. Swings
  that keep their height give nothing, whatever part of a swing the run
  ends in; a flow at rest gives nothing; a swing still growing, a mean
  still drifting, and a swing longer than an eighth of the run give some.
  No swings are counted and no period is looked for: the first attempt
  did, by where the values cross their mean, and a mean still climbing
  left it with too few crossings just where it was needed.
- **`cycleDoubts(results)`**, one of `doubts()`: of a flow through time
  on a mesh (not steady, steps kept), over 2% (`CYCLE_WITHIN`) is said,
  naming the monitor that moved most: "The flow was still changing when
  the run ended ...". The scale is the largest value the monitors of the
  same unit reach in the run's second half, so a force across the stream
  that is nothing is not judged by its own noise. Under 40 values nothing
  is said. The panel shows it with the other doubts.
- **On the kept runs of secs 14.22 and 14.23** (cut short at each time;
  the larger of the drag's and the force across's):

| Run | 50 s | 70 s | 90 s | 110 s | 120 s | 130 s | 150 s |
|---|---|---|---|---|---|---|---|
| no wake, 2 mm | 6.1% | 2.5% | 0.2% | 0.0% | 0.0% | 0.0% | 0.0% |
| wake 1 mm | 7.0% | 1.6% | 0.2% | 0.0% | | | |
| wake 0.5 mm | 0.4% | 4.9% | 11.0% | 4.1% | 1.8% | 0.7% | 0.1% |

  The run that misled, at 110 s: 4.1%, said. At 120 s, 1.8%, it would not
  be, with the force across 0.3% under its final swing.
- **What it does not catch**: the same run cut at 50 s gives 0.4% -- the
  flow is steady and even behind the cylinder, the eddies not yet begun,
  and nothing in the forces tells that from a flow that stays so. Nothing
  said is not a cycle proved.
- The vortex street's gate test (sec 14.11, 64 s) is one it catches: the
  force across still gains 4% over its last eighth. The test now expects
  that sentence and no other.

Tests: `TestFlowDoubts.test_a_flow_still_changing_at_its_end_is_said`
(swings kept, rest, a growing swing, a drift, which monitor is named, a
steady flow and too few values not asked);
`TestOpenFoamShedding`'s run with forces.

Open: a study without monitors is not judged (the fluid's speed at a
place would serve); the run going on by itself until its cycle is
reached.

### 14.25 F2 step 5: a stream that leans across its box (2026-12-01)

A free stream went along x, y or z and no other way: a plate at an angle
to the stream had to be turned in the model.

- **`FreeStream.Direction` is any way.** The box is as it was, reaching
  `Upstream` and `Downstream` along the axis the stream follows most.
  Where the stream leans across another axis it comes in by the box's
  face on that side too, and leaves by the one opposite: two inlets and
  two outlets of a stream leaning across one axis, three of each across
  two; the faces it does not cross it slides along, as before. At every
  inlet the fluid comes in at `Speed` the stream's way, not square to
  the face (`fixedValue` of the stream's velocity); the outlets are as
  any, held at the pressure far off.
- A flow in a plane leans in its plane: `Flat` along an axis the stream
  has a part along is refused, as it was along the stream's own.
- **The wake's cells follow the stream**: of a leaning stream `Wake` is
  boxes -- the walls' own box and half a size about it, a size further
  down the stream each time -- in place of the one.
- Nothing in the solver's model is new: an inlet's direction was already
  a vector, and only the study said it was square to its face.
- **Measured** (OpenFOAM v2412, steady, a Reynolds number of 20, a flow
  in a plane, the box 20 / 20 / 15):

| Case | Lean | Cd | Across the stream |
|---|---|---|---|
| cylinder, 0.5 mm cells | 0 | 2.0583 | -0.0020 |
| | 10 deg | 2.0476 | 0.0085 |
| | 30 deg | 2.0707 | 0.0046 |
| plate 10 mm by 1, 0.25 mm cells | 0 | 1.1139 | -0.0001 |
| | 10 deg | 1.1626 | 0.5258 |
| | -10 deg | 1.1626 | -0.5260 |
| | 20 deg | 1.2988 | 0.8881 |
| the plate turned 10 deg, the stream along x | 0 | 1.1693 | 0.5311 |
| the plate turned 20 deg, the stream along x | 0 | 1.2962 | 0.8914 |

  A round cylinder's drag is the same whatever way the stream comes: to
  0.6% here. The plate's coefficients are over its face, 10 mm by 6
  (`Monitor.Area`), and have no published number to stand against: the
  check is the plate turned in a stream along x, within 1% (0.6% and
  1.0% at 10 degrees, 0.2% and 0.4% at 20), and the two leans mirrored.
  The turned plate's box is not the leaning stream's -- the walls' size
  is their box's -- so the two are not the same mesh.

Tests: `TestFreeStream.test_a_stream_leaning_across_its_box` (the
inlets' faces, areas and way, the outlets, what is slid along, the
wake's boxes, a flat stream leaning out of its plane refused);
`TestOpenFoamCylinder.test_a_cylinders_drag_in_a_leaning_stream` (30
degrees: the drag to 3% of Dennis and Chang's, 0.02 across, what comes
in leaves). `test_what_a_free_stream_cannot_be` no longer has a stream
along (1, 1, 0) refused.

Open: at a steep lean the wake leaves by the box's side, `Across` sizes
off and not `Downstream`'s -- not measured past 30 degrees; a box turned
with the stream would keep it.

### 14.26 A run that goes on until its flow has its cycle (2026-12-01)

Sec 14.24 says of a run that it ended too soon; the user then ran it
again for longer, guessing by how much.

- **`Study.TimeMost`** (s; 0, as it was: the run ends at `TimeEnd`). Of a
  flow through time with a monitor, on OpenFOAM: past `TimeEnd` the run
  goes on while a monitor still changes, to `TimeMost` at most. The panel
  has it as "Going on to", and says while it does "... s, going on to
  ...". `TimeEnd` is the least the run has, never cut short.
- **How**: the case ends at `TimeMost` and has OpenFOAM's `abort`
  function object, which writes the fields and ends the solver when a
  file `stopNow` appears in the case's folder
  (`OpenFoam::goesOn`, `stopFile`). The backend has each monitor's values
  as the solver writes them; past `TimeEnd`, with 40 values or more, it
  works out `Solver::cycleChanges` -- sec 14.24's measure, moved to C++
  and now the one `FluidPlayback.cycleChange` and `cycleDoubts` call
  (`FluidApp.cycleChanges`) -- and puts the file there when no monitor
  moved by over `cycleReached`. The last frame is where the solver ended,
  not on the frames' interval.
- **The mark is 0.5% (`cycleReached`), a quarter of the 2% a doubt is
  said over.** At 2% the first build stopped the cylinder's run at 67 s
  with the force across 10% under its swing and a Strouhal number of
  0.151: the measure is over the largest force, the drag, some four times
  the swing of the force across. Sec 14.23's runs cut short, the change
  and how far the force across was under its final swing:

| Run | under 2% at | swing under by | under 0.5% at | swing under by |
|---|---|---|---|---|
| wake 1 mm | 65 s | 4.9% | 85 s | 0.3% |
| wake 0.5 mm | 120 s | 0.7% | 140 s | 0.1% |

- **Measured** (the cylinder of sec 14.22, cells 0.5 mm, 2 mm far off, no
  wake):

| Run | Ended at | Strouhal | Drag coefficient | Force across | Took |
|---|---|---|---|---|---|
| Re 100, 50 s, 150 at most | 85.9 s | 0.1549 | 1.332 | 0.346 | 236 s |
| Re 100 to 110 s (sec 14.23) | 110 s | 0.1556 | 1.341 | 0.349 | 422 s |
| Re 100, 50 s, 60 at most (at the 2% mark) | 60 s | 0.150 | 1.280 | 0.274 | 169 s |
| Re 20, 5 s, 200 at most | 99.5 s | none | 2.079 | 0.000 | 92 s |

  The third ran to its longest and the doubt of sec 14.24 was said of it
  (3%). The Re 20 flow goes to rest: its drag is 2.72 at 5 s, 2.32 at
  20 s, 2.12 at 60 s and 2.079 where it ended; the steady solver's is
  2.058 (sec 14.22), so 1% over -- a slow fall is under the mark before
  it is over.
- **What it does not do**: begin the eddies. The run with 0.5 mm cells in
  its wake is even behind the cylinder to some 60 s and moves 0.4% at
  50 s (sec 14.24): given 50 s it would end there. `TimeEnd` has to be
  past the flow's start. A study with no monitor ends at `TimeEnd`, as
  does one on a backend other than OpenFOAM, and a free surface's.

Tests: `OpenFoamCase.aFlowThroughTimeThatMayGoOn`,
`FluidModel.howFarValuesAreFromTheirCycle` and the signature's;
`TestStudy`'s model, `TestFlowDoubts`' module functions;
`TestOpenFoamCylinder.test_a_run_goes_on_until_its_flow_is_at_rest`
(118 s).

Open: a flow not yet begun to waver told from one at rest (a nudge to
the flow at its start would begin the eddies sooner); a study without
monitors; the other backends.

### 14.27 F3 step 1: the fluid's heat, carried by the flow (2026-12-01)

F3 begins: the temperature of a fluid that fills its space.

- **The heat is carried and conducted; the flow is not changed by it.**
  `Study.Heat` on, the solver is the one it was (simpleFoam, pimpleFoam)
  and the temperature is solved after each of its steps by OpenFOAM's
  `scalarTransport` function object, with the fluid's diffusivity,
  conductivity over density and specific heat (`Solver::diffusivityOf`).
  Warm fluid does not rise and the viscosity does not change with the
  temperature: forced convection of a fluid whose properties are held.
  Buoyancy is another solver (`buoyantBoussinesqSimpleFoam`) and the
  next step; taking it first would have changed the solver under every
  validation of secs 14.4 to 14.26.
- **The study**: `Heat`, `Temperature` (the fluid's at the start),
  `Conductivity` and `SpecificHeat` (water's at 20 C, 0.598 W/(m K) and
  4182 J/(kg K)) -- one fluid fills the space, so they are the study's,
  not each inlet's. `Inlet.Temperature` and `FreeStream.Temperature`:
  what comes in.
- **`Fluid::HeatedWall`** (`FluidPlayback.addHeatedWall`): faces of one
  wall, or all of it with no face named, held at a `Temperature` or
  giving a `HeatFlux` (W/m^2, into the fluid). Each is a patch of the
  mesh after the moving walls' (`Solver::heatedPatch`, "heated<k>"):
  `fixedValue`, or `fixedGradient` of the flux over the conductivity.
  Every other wall lets no heat through. At an outlet the fluid takes
  its own temperature out; through time what an eddy draws back in
  comes at the study's.
- **What a run reports**: a monitor of kind `Temperature` at a point
  (K; OpenFOAM's probes, the value of the cell the point is in), and of
  each opening the temperature of what crosses it, mixed -- each face's
  by its flow (`Openings[k]["Temperature"]`; the file's
  `openingTemperatures.npy`, only of a run that followed heat).
- **Solved whole at each step** (tolerance 1e-9, no relative one): the
  temperature at a step is the one that step's flow would settle to, so
  a steady run that stops by its flow's residuals has its temperature
  settled with it. Nothing of the temperature is in the stop.
- **Measured**: the pipe of sec 14.4, 200 mm long, cells 0.5 mm, a
  Reynolds number of 100 and a Prandtl number of 1, the fluid coming at
  300 K; four monitors on the axis from 120 to 180 mm, past where the
  temperature has its shape. 146 steps, 18 s each.

| Wall | What is compared | Closed form | Measured |
|---|---|---|---|
| held at 310 K | Nusselt number, by the fall of the wall's temperature over the axis's between two places | 3.657 | 3.665, 3.665, 3.665 |
| giving 50 W/m^2 | mixed temperature over the axis's, in 7/24 q R / k | 1 | 1.002, 1.007, 1.006, 1.006 |
| giving 50 W/m^2 | heat leaving with the fluid over the heat given | 1 | 0.9987 |

  The second row is the profile whose Nusselt number is 48/11 (4.364):
  the mixed temperature there is by the heat the wall gave up to the
  place, not read from the field. Both closed forms are the textbook's
  (Incropera and DeWitt's, Shah and London's), quoted from memory.
- **Refused, by name**: a heated wall or a temperature monitor in a
  study that does not follow heat; a heated wall's part that is no wall
  of the study; one held at 0 K; a force asked on a heated part (the
  part would need two patches); heat with the eddies modelled (their
  share of the mixing is not in the diffusivity); a fluid of no
  conductivity or specific heat.

Tests: `OpenFoamCase.theFluidsHeat`, `FluidModel`'s signature,
`FluidArchive.aFieldOnFacesAndTheOpenings` (the openings' temperatures);
`TestHeat` (the model, what is refused);
`TestOpenFoamHeatedPipe` (both walls, 38 s).

Open: the temperature drawn in the view and on a cut (the next step);
commands and the panel; the heat through a wall as a monitor (W); a
force on a heated part; a wall cooled by its surroundings (a
coefficient); a run going on (sec 14.26) judged by a temperature -- the
measure is over the largest value, and a kelvin of change is little of
300; buoyancy; eddies; heat through solid parts.

### 14.28 F3 step 2: the temperature kept with the frames, and shown (2026-12-01)

Sec 14.27's run reported the temperature at points and at the openings;
the field itself was not kept.

- **Kept**: of a run that followed heat (`Results["Heat"]`, the index's
  `heat`), each frame has the temperature at every point of the faces
  (`frames/N.temperatures.npy`, `getFrame()["Temperatures"]`,
  `Frames.temperatures`) and, where it has the fluid inside, at each
  cell's centre (`frames/N.heat.npy`, `getInside()["Temperature"]`,
  `Frames.insideTemperature`). They are entries of their own: the
  inside's rows stay seven wide and files made before read as they did.
  The solver writes T with p on the faces and with p and U of the cells
  (`cells_T_p_U.xy`, its fields in the names' order).
- **A cut has it** (`Section::temperatures`, `Cut.temperature`): by the
  same cells and the same fit as the pressure, in the one pass
  (`Cubes`' fifth value). The first build made a second lookup of the
  cells for it and a cut took 7.4 s for 3.7 (2.4 million points, the
  warm cylinder's whole box).
- **The panel**: "Follow the fluid's heat" and "Starts at" among the
  settings of a fluid that fills its space; of results with heat, "The
  faces show" (Pressure, Temperature) and Temperature among the cut's
  colours, one scale for all frames -- the least and the most of the
  last frame's faces and cells; each opening's row has its temperature.
  Commands `Fluid_AddHeatedWall` (the faces picked of a part are one
  heated wall; asks whether held at a temperature or giving heat, and
  the value) and `Fluid_AddTemperatureMonitor`; both turn the study's
  heat on.
- **The convection is limited** (`limitedLinear 1`; sec 14.27 was
  measured with `linearUpwind`, as the velocity has): with that the
  heated pipe's coldest cell was 0.24 K under the 300 K that comes in,
  of the 10 K to the wall; limited, 0.011 K. The Nusselt number is the
  same to four figures (3.665), the flux's profile too. (Since sec
  14.39 it is `linearUpwind` again, with the slope it leans on
  limited.)
- **A warm cylinder in a stream** (the cylinder of sec 14.22 held at
  310 K in a stream at 300 K, a Reynolds number of 100, a Prandtl
  number of 1, the wake's cells 1 mm for 10 diameters; 100 s from rest,
  337 s to run, 89368 cells): the eddies carry the warm fluid down the
  wake. On the stream's line 3 diameters behind the temperature swings
  between 300.44 and 303.05 K, 8 diameters behind between 300.02 and
  301.74 K; it swings every 3.08 s, twice in an eddy pair's 6.16 s --
  a Strouhal number of 0.162 by the temperature, where sec 14.23 had
  0.163 by the force. No number of the heat itself is compared here:
  the pipe's are sec 14.27's.
- A monitor of a temperature was named "Height" in the results' `Kind`
  (its unit was right): fixed.

Tests: `FluidArchive.aFieldOnFacesAndTheOpenings` (both entries, the
index), `FluidSection.aCutHasTheTemperature`,
`OpenFoamCase.theFluidInsideReadBack` and `theFluidsHeat` (what is
written); `TestOpenFoamHeatedPipe` (the faces' and the cells'
temperatures between what comes in and the wall, the cut's on the axis
what the monitors have).

Open: a cut of a large box is slow whatever it shows (since sec 14.41
its squares are as large as the cells; it was 3.7 s here: a
grid half a cell apart over all of it, where the far cells are 2 mm);
the commands and the panel's new rows have no test of their own; the
heat through a wall as a number (a Nusselt number of the cylinder
against Churchill and Bernstein's); the rest of sec 14.27's list.

### 14.29 F3 step 3: the heat a wall gives, as a number (2026-12-01)

Sec 14.28 left the heat through a wall to be worked out from the
openings' temperatures. Each heated wall now has it at every frame.

- **What is found**: the temperature's slope at the wall, summed over
  the wall's faces, by the fluid's conductivity: W, over 0 where the wall
  gives the fluid heat and under where it takes it. The solver's own
  `wallHeatFlux` does not serve a fluid of one density (it asks for a
  thermal model of the fluid), so the case keeps the temperature's
  gradient as a field (`warmthSlope`, a `grad` function object run after
  the heat is solved) and sums it over each heated wall's patch along
  the faces' normals (`heated<k>H`, `surfaceFieldValue` with
  `areaNormalIntegrate`). A gradient's value at a wall is the slope
  between the wall and the cell at it, which is the heat the solver's
  own equation has crossing there.
- **Kept**: `Frame::wallHeats`, `wallHeats.npy` (frames x walls), the
  index's `heatedWalls`; `Results["HeatedWalls"]`, each its `Object`,
  `Source` and `Heat` a frame; `Frames.wallsHeat(index)`; a row a
  heated wall in the panel's table. Files made before have none and
  read as they did. The frame at the start has 0 for each: the first
  build took the walls' count from that frame, which had none, and
  kept nothing.
- **Measured on the pipe of sec 14.27** (cells 0.5 mm): the wall told to
  give 50 W/m^2 is found giving 0.31387 W, where its area as meshed by
  the model's flat pieces makes 0.31411 W (0.08% under) and the fluid
  leaves with 0.31368 W. The wall held 10 K over what comes in gives
  307.4 W where the fluid leaves with 301.8 W more than it came with:
  1.9% over. That gap is not explained: the inlet's face is held at
  300 K right against a wall at 310 K, so some heat is conducted to that
  face and not carried out, and the slope at the first cells after it is
  the steepest there is; neither was measured apart.

Tests: `FluidArchive.aFieldOnFacesAndTheOpenings`,
`OpenFoamCase.theFluidsHeat`, `TestOpenFoamHeatedPipe` (both walls'
heat against the fluid's). They were written with the code and not run
against the code before it.

### 14.30 F3 step 4: warm fluid rises (2026-12-01)

Until here the fluid's heat rode on a flow it did not change (sec
14.27). With `Study.Buoyancy` (the panel's "Warm fluid rises", under
"Follow the fluid's heat") its warmth changes its weight: warmer than
the study's `Temperature` it is lighter by `Expansion` a kelvin and
rises against `Gravity`, cooler it sinks, and that moves the flow.

- **What it is**: Boussinesq's fluid -- the density the same everywhere
  but in its weight, which holds while Expansion times the kelvins
  between the warmest and the coolest is a small share of 1. Nothing
  checks that share. `Model::buoyancy`, `Material::expansion` (water's
  at 20 C, 2.07e-4 a kelvin, from memory).
- **The solver** is another: `buoyantBoussinesqSimpleFoam` steady and
  `buoyantBoussinesqPimpleFoam` through time (`OpenFoam::solverName`),
  which solve the temperature with the flow -- so no `scalarTransport`
  function object -- and work with the pressure less the weight of the
  fluid as warm as it is above the place, `p_rgh`
  (`OpenFoam::pressureName`). That is the pressure the faces, the cut,
  the openings and the pressure monitors of such a run have: with no
  warmth it is the pressure the other runs of a fluid filling its space
  have, the weight of the fluid at rest left out. A force asked of a
  wall is by it too (`p p_rgh` to the forces). The case has
  `constant/g`, `beta`, `TRef`, `Pr` (and `Prt`, not used: the flow is
  laminar) with the viscosity, `0/p_rgh` -- held at an outlet, and with
  the slope that holds the weight (`fixedFluxPressure`) at every face
  the pressure is left to the flow -- and the solver's own `0/p` and
  `0/alphat`. The steady solver has no consistent pressure step
  (SIMPLEC), so the plain one with its relaxation: p_rgh 0.7, U 0.3,
  T 0.7; it is held to U 1e-7, p_rgh 1e-6, T 1e-7.
- **A fluid moved by its warmth alone**: with `Buoyancy` a study needs
  neither an inlet nor a moving wall -- a heated wall will do, and is
  asked for. The fluid's space is then the one the first heated wall
  has a face of, and the fluid is the study's own: `Study.Density` and
  `Study.Viscosity` (new; water's), `Model::filling`. With an inlet or
  a moving wall the density and viscosity are theirs as before.
- **Refused**: buoyancy with no gravity; an inlet held at a pressure
  with it (the held pressure would have to be the whole one). Eddies
  modelled with heat stay refused (sec 14.27).
- **The first step through time** is sized as if the fluid had fallen
  the height of its space lighter by all the kelvins there are between
  the temperatures given, where no inlet or wall gives a speed.

Measured, **the heated square** (`FluidTests/HeatedSquare.py`): a
square 40 mm across full of air (Prandtl number 0.71), the wall at one
side held warm and the one across cool, floor and roof letting no heat
through, three cells deep with the fluid sliding along front and back;
the kelvins between the walls chosen for the Rayleigh number. Against
de Vahl Davis's 1983 benchmark, whose numbers are quoted here from
memory: the Nusselt number (what the warm wall gives, sec 14.29, over
what still air would conduct), and the greatest speed across the
upright middle line and up the level one, by the diffusivity over the
side.

| Rayleigh | cells across | Nusselt | his | across | his | upright | his | steps |
|---|---|---|---|---|---|---|---|---|
| 1e3 | 80 | 1.117 | 1.118 | 3.636 | 3.649 | 3.682 | 3.697 | 8000, not settled |
| 1e4 | 40 | 2.262 | 2.243 | 16.19 | 16.178 | 19.60 | 19.617 | 1709 |
| 1e4 | 80 | 2.249 | 2.243 | 16.18 | 16.178 | 19.60 | 19.617 | 5538 |
| 1e5 | 40 | 4.638 | 4.519 | 35.16 | 34.73 | 68.56 | 68.59 | 1164 |
| 1e5 | 80 | 4.553 | 4.519 | 34.84 | 34.73 | 68.50 | 68.59 | 3953 |
| 1e6 | 80 | 9.016 | 8.800 | 65.76 | 64.63 | 221.8 | 219.36 | 2822 |
| 1e6 | 160 | 8.876 | 8.800 | 65.07 | 64.63 | 220.8 | 219.36 | 9835 |

What the cool wall takes is what the warm one gives to seven figures.
A case of the same square made by hand with the solver's own block
mesh, 80 across, had 4.543 at 1e5. At 1e3 the residuals fall tenfold in
some 3000 steps and the 8000 given were not enough for the marks; the
numbers stood all the same. At 1e6 the layer at the walls is a few
cells thick with 80 across, and the heat is 2.5% over; with 160 across
(736 s to run) it is 0.9% over.

**A warm rod in a tank** (the manual's `fluid/study/buoyancy`): still
water at 20 C, 60 mm across and 120 high, a rod 10 mm thick held 10 K
warmer 30 mm over the floor; a Rayleigh number of 1.4e5 by the rod's
thickness, Prandtl 7.0; 40 s from rest, cells 0.5 mm, 56262 of them,
194 s to run. The water at the rod rises as a plume with a cap, meets
the roof, spreads and comes down the sides. 60 mm over the rod the
water is 0.5 K warmer from 15.2 s; at 40 s the rod gives 0.319 W and
the fastest water goes 13 mm/s. Nothing of it is compared with a
measurement.

Tests: `OpenFoamCase.aFluidMovedByItsWarmth` (the case, and what is
refused), `FluidModel` signature (buoyancy and the expansion a part of
the model only where heat is followed), `TestStudy.TestBuoyancy` (the
model of the square; what is asked for), `TestOpenFoamHeatedSquare`
(1e4, 40 across: the Nusselt number within 2%, the speeds within 1%,
the two walls' heat, warm air on top). Written with the code, not run
against the code before it.

Open: nothing says when the temperatures are too far apart for
Boussinesq's fluid (done, sec 14.31); a pressure inlet with buoyancy; the panel's switch
and the heated walls' rows have no test of their own; a cut made
before the view is turned is hidden behind the face in front of it
(seen making the square's picture); the wall-held pipe's 1.9% (sec
14.29); eddies with heat; heat through a solid wall into the fluid
beyond (conjugate); a Nusselt number of a cylinder in a stream.

### 14.31 F3 step 5: a warning when the warmth changes the weight too much (2026-12-01)

A fluid whose warmth changes its weight (sec 14.30) is reckoned with
one density, one viscosity and one expansion, its weight changing in a
straight line with its temperature. That is fair while the change is a
small part of the weight. Results now keep what is needed to judge it,
and the panel says so when it is not.

- `ResultsIndex::buoyancy`, `expansion` (1/K) and `warmth` -- the
  coolest and the warmest the fluid was at any frame, on the faces or
  inside, K -- in the index json as `buoyancy`, `expansion`, `warmth`.
  The writer gathers the two temperatures from the frames as it writes
  them. `getResults()` has `Buoyancy`, `Expansion` and `Warmth` (a pair,
  or None of results that kept no temperature or were made before).
- `FluidPlayback.warmthDoubts(results)`, one of `doubts()`: when the
  expansion times the kelvins between the two is over
  `WEIGHT_CHANGE_UNDER`, 0.1, a sentence with the kelvins and the part
  of the weight. Of a steady flow and of one through time alike.

The mark of a tenth is the one commonly given for air (Gray and
Giorgini 1976 have 28.6 K for air at 15 C, quoted from memory, which is
a tenth by 1/T). It is not a measurement of ours. What it does not see:
the fluid's other properties over the same kelvins. Water's expansion
is some 2.1e-4 /K at 20 C and some 3.0e-4 at 30 C (from memory): its
weight changes by a tenth only over hundreds of kelvins, and the one
expansion the run used is off long before. No warning is given for
that.

Measured: the square of sec 14.30 at a Rayleigh number of 3e5 has its
walls 45.4 K apart, 15% of the air's weight, and the panel says so (97
s to run, 80 across; a Nusselt number of 6.34, compared with nothing).
The square at 1e5 (15 K, 5%) and the test's at 1e4 say nothing. The
rows of the table in sec 14.30 at 1e6 are of walls 151 K apart on a
square 40 mm across and would be warned of today; they stand as a
check of the solver against a benchmark reckoned the same way, not as
air.

Tests: `FluidArchive.aFieldOnFacesAndTheOpenings` (the three kept and
read back, the fluid inside counted), `TestPlayback.TestWarmthDoubts`
(nothing under the mark, without buoyancy or without temperatures; the
sentence over it), `TestOpenFoamHeatedSquare` (the coolest and the
warmest are the two walls within a thousandth of their half). Written
with the code, not run against the code before it.

Open: a pressure inlet with buoyancy; the panel's switch and the heated
walls' rows have no test of their own; a cut made before the view is
turned is hidden behind the face in front of it; the wall-held pipe's
1.9% (sec 14.29); eddies with heat; heat through a solid wall into the
fluid beyond (conjugate); a Nusselt number of a cylinder in a stream;
properties that change with the temperature.

### 14.32 F3 step 6: the heat of a flow with its eddies modelled (2026-12-01)

A steady flow with `Turbulence` k-omega SST and `Heat` was refused
(sec 14.27). It runs now. The eddies carry heat, and at a wall the
cells are too coarse to show how: the heat has to have a wall's law of
its own, as the friction has.

**How.** The temperature is no longer a function run after simpleFoam's
step (`scalarTransport` has no wall's law for heat). The solver is
buoyantBoussinesqSimpleFoam with an expansion of 0 and a gravity of 0:
it solves the temperature itself with the eddies' share of the heat
(their viscosity over a turbulent Prandtl number of 0.85), and its
`alphatJayatillekeWallFunction` is the wall's law, which takes the
fluid's Prandtl number into account. `OpenFoam::solvesHeat(model)` says
when the solver is that one: buoyancy (sec 14.30), or heat with eddies.
Then the pressure field is `p_rgh` -- with no gravity the plain
pressure -- and the residuals' chart names it so.

- `0/alphat`: the wall's law at every wall, `calculated` at the
  openings and the faces slid along.
- A wall held at a temperature: `fixedValue`, as before. A wall giving
  heat: the temperature's slope is the flux over what conducts at the
  wall, which is the fluid's own diffusivity and the eddies' there, so
  it cannot be a number written once: `exprMixed` with
  `gradientExpr "q/(rho cp*(alpha+alphat))"`, evaluated by the solver
  at each face and step. Nothing is compiled for it.
- The heat a wall gives (sec 14.29): the slope by the conductivity, and
  the slope by the eddies' diffusivity at the wall. A `multiply`
  function object makes `eddySlope` = `alphat` x `warmthSlope`; each
  heated wall's table has both sums, and the backend adds the second by
  the density and the specific heat.
- The temperature is carried `bounded Gauss upwind`, as k and omega
  are. With `limitedLinear 1` (the laminar runs' scheme) its residual
  stood at 2e-5 to 4e-5 for ever on the pipe below while its numbers
  had stopped, so no mark for it could be trusted: at 1e-4 the run
  stopped with the heat leaving 1.3% off. Upwind met 1e-7 some 90 steps
  before the flow met its own marks, and the wall's heat was the same
  to 0.03% (1119.42 W against 1119.05 W after 2000 steps of the
  limited one). `linearUpwind` gave 3.4% less and an account that did
  not close; `vanLeer` did not settle.
- No consistent pressure step in this solver: `p_rgh` relaxed by 0.3,
  U by 0.7, T by 0.9, k and omega by 0.7. The pipe settles in 321
  steps and 18 s; the same flow without heat, on simpleFoam, in 186 and
  7 s. With the buoyant square's relaxation (0.7 and 0.3) it took 1150
  steps; with U at 0.9 it did not settle.
- Marks: U 1e-6, p_rgh 1e-5, k and omega 1e-6, T 1e-7.
- An inlet held at a pressure runs with it (it is refused only where
  the warmth changes the weight).

**Measured.** Water at 3 m/s in the pipe of sec 14.6, 10 mm inside and
300 long, cells 1 mm, the first cell 25 to 80 wall units from the wall
(53 in the mean), wall held 10 K over the inlet. Gnielinski's formula
with Petukhov's friction factor is written from memory, not looked up.

| | Reynolds | Prandtl | Nusselt, whole pipe | Gnielinski | wall's heat over heat leaving |
|---|---|---|---|---|---|
| wall functions | 29980 | 6.97 | 210.8 | 211.0 | 1.00003 |
| wall functions | 29980 | 0.71 | 73.4 | 70.8 | 1.00003 |
| wall layers, 1 m/s | 9993 | 6.97 | 84.6 | 79.3 | 1.00003 |
| wall layers, 1 m/s | 9993 | 0.71 | 30.2 | 30.0 | 1.00006 |

The Nusselt number is over the whole pipe, from how far the mixed
temperature at the outlet has come towards the wall's. The formula is
for a long pipe; a pipe's first widths give more. On a hand-made copy
of the case the number between 15 and 27 widths in was 211.5 at a
Prandtl number of 7 and 71.1 at 0.71. A wall told to give 20000 W/m^2
is found giving 187.768 W, which is that flux over the wall's faces as
the mesh has them (the model's faces are 0.35% larger: 188.434 W), and
the water leaves with 187.760 W.

**A flaw kept.** A ring of cells at the wall, 1848 of the pipe's 20631
and all 0.29 mm from it, comes out colder than the water that comes
in, by 0.41 K at the worst of the 10 K. No fluid there can be. It is
the conduction term's correction for cells that are not square to the
wall (`Gauss linear corrected`), where the temperature falls some
8 K across one cell. Limiting the correction (`limited corrected 0.5`)
removes it and takes 5.8% from the wall's heat (1054.8 W; 0.33: 1047.5;
none: 1032.5), away from the formula. The correction is kept whole;
the legend of a cut shows the 299.6 K. The laminar pipe of sec 14.27
is 0.011 K under at its least; whether by the same cause was not
looked at.

Not done: eddies with heat where the warmth changes the weight
(refused: nothing to check it against yet); through time (eddies are
not modelled through time at all).

Tests: `OpenFoamCase.theHeatOfATurbulentFlow` (the case's files; the
pressure inlet; the refusal), `TestOpenFoamTurbulentHeatedPipe` (held
wall: the Nusselt number within 3% of the formula, the wall's heat
within 0.5% of what leaves; flux wall: found giving what it was told
and the water leaving with it, each within 1%; 35 s the two). Written
with the code, not run against the code before it. Run after:
Fluid_tests_run 82, TestOpenFoamHeatedPipe 2, TestOpenFoamHeatedSquare
1, TestOpenFoamPipe 9, TestStudy 57 (1 skipped).

Open: as sec 14.31's, less eddies with heat; and the cold ring above.

### 14.33 F3 step 7: pressures held and read over the surroundings', where warmth changes the weight (2026-12-01)

**A fault of sec 14.30, mended.** The solver of a fluid whose warmth
changes its weight works with `p_rgh`, the pressure less the weight of
the fluid above the place *as warm as it is there*. Sec 14.30 held an
outlet's `p_rgh` at the outlet's pressure and gave `p_rgh` as the
pressure of the faces, the cut, the openings and the monitors. Both
are right only where the fluid is as warm as it began. Measured on a
pipe standing against gravity, 100 mm high, the fluid pushed up it at
20 mm/s: 6.919 Pa at its foot whether the fluid came in as warm as the
study began or 10 K warmer, where the warmer column is lighter than
the surroundings beside it by 6.374 Pa.

- **The surroundings** of a study with `Buoyancy` are still, and as
  warm as the study begins (`Study.Temperature`): their pressure grows
  downwards by that fluid's weight. An opening held at a pressure is
  held that much over the surroundings' at each of its heights.
- **In the case** the solver's `p_rgh` at such an opening is then the
  held pressure and `(1 - rhok) gh`, `rhok` being the fluid's weight
  over what it began with and `gh` gravity by the place, both the
  solver's own fields: `exprMixed` with `fractionExpr "1"`. (OpenFOAM
  v2412 says at the start of the run that `exprMixed` is to go in
  some later version, in favour of `uniformMixed`; that one takes no
  field of the run. Sec 14.32's flux wall uses it too.)
- **An inlet held at a pressure** is now run with `Buoyancy`: the same,
  less the pressure of the motion of what comes in
  (`- 0.5*neg(phi)*magSqr(U)`). Its pressure may be none over the
  surroundings': the fluid is then drawn in by its warmth alone
  (`Study::buildModel` refused 0 before, and still does without
  `Buoyancy`).
- **What is read** is `pOver`, the pressure over the surroundings' at
  the same height: `p_rgh + rhok gh - gh`, made at every step by three
  function objects (`multiply`, `add`, `subtract`: `weighed`, `whole`,
  `pOver`), first in the list (`OpenFoam::shownPressureName`). The
  faces, the cut, the openings, the pressure monitors and the force on
  a part are by it. One expression function object (`exprField`) was
  tried first and not taken: its faces took their cells' values, the
  outlet reading -3e-6 m^2/s^2 where it is held at 0.
- **Where the fluid ends all at one temperature** -- every inlet and
  heated wall that has one having the same, and no wall giving heat --
  the temperature's residual is of nothing (0.18 at the end of the
  pipe above, never falling) and is left out of what the run is held
  to (`residualMarks`): the flow's own marks hold it, the flow waiting
  on the temperature through its weight.

**Measured** on the pipe of `FluidTests/Pipe.py` (10 mm wide, 100 mm
high, gravity against its axis; 1000 kg/m^3, 0.01 Pa s, expansion
6.5e-4 /K, surroundings 300 K, the fluid coming in at 310 K; the draft
by the formula 6.37432 Pa):

| cells | at its foot, pushed at 20 mm/s, cool | the same, warm | less by | drawn by the draft alone | steps, seconds |
|---|---|---|---|---|---|
| 0.5 mm | 6.91875 Pa | 0.54442 Pa | 6.37434 Pa | 18.69 mm/s | 2834, 93 s |
| 1 mm | 6.80161 Pa | 0.42732 Pa | 6.37430 Pa | 18.72 mm/s | 901, 9 s |

The outlet reads 1e-14 Pa. The speed the draft alone makes, by the
pipe-flow formula -- friction 32 viscosity speed height / width^2 and
2.33 times the motion's pressure for the entry -- is 18.65 mm/s; the
2.33 is from memory (what is published has 2.24 to 2.33), not looked
up. The fluid at the foot reads -0.200 Pa: under the surroundings' by
its motion's pressure. The draft's run is slow to settle: the speed is
within 4% at step 1000 and 0.07% at 2000 on the finer cells.

Also measured, of sec 14.27's heat with no weight change: a warm
cylinder across a steady stream (the cylinder of sec 14.14 held 10 K
over the stream, Prandtl number 0.7). The Nusselt number is 2.444 at a
Reynolds number of 20 and 3.253 at 40 on 0.25 mm cells (2.448 and
3.265 on 0.5 mm), against 2.465 and 3.283 that I hold from memory as
Bharti, Chhabra and Eswaran's for an open stream -- not looked up.
Not made a test. (With sec 14.39's scheme: 2.439 and 3.239 on 0.25 mm
cells, 2.443 and 3.248 on 0.5 mm.)

Not done: two outlets at different heights were not run (the case
that sec 14.30's fault would have split wrongly). The force on a part
by `pOver` runs (a cylinder in a warm stream) and is checked against
nothing. A force on a heated part stays refused. Eddies with heat and
weight change stay refused.

Tests: `OpenFoamCase.aFluidMovedByItsWarmth` (the three function
objects, what is read, the outlet's and the pressure inlet's
conditions, the marks of a fluid ending even),
`OpenFoamCase` force test (`p pOver`), `TestOpenFoamChimney` (the warm
column takes less by the draft within 0.1%, the outlet reads 0; the
draft alone within 1% of the formula; 16 s the two). Before the
change: the warm and the cool pipe read the same 6.919 Pa and the
pressure inlet was refused (run by hand, not as these tests). After:
Fluid_tests_run 82, TestOpenFoamChimney 2, TestOpenFoamHeatedSquare 1,
TestOpenFoamHeatedPipe 2, TestOpenFoamTurbulentHeatedPipe 2,
TestOpenFoamPipe 9, TestStudy 57 (1 skipped).

Open: as sec 14.32's, less the pressure inlet with weight change.

### 14.34 F4: a wall that turns in itself (2026-12-01)

The first of the rotating parts: a face that turns about an axis while
its wall stays where it is, as a shaft's round face or a disc's flat
one does. The fluid at each place of it goes at that place's speed
about the axis. Nothing of the mesh moves, so it is right only for a
face that turns in itself: a round face about its own axis. A blade
or anything that sweeps through the fluid is not this; that is the
rotating region, not built.

- **In the study**: `Fluid::MovingWall` (sec 14.16) gains `Turns`,
  `Axis`, `Centre` (mm, a point of the axis) and `Revolutions` (a
  minute, right-handed about the axis; negative the other way). With
  `Turns` its `Speed` and `Direction` are not read.
  `FluidPlayback.addTurningWall(study, part, face, revolutions)` takes
  the face's own axis (`axisOfFace`: a round face's, or a flat one's
  through its middle and square to it). The Moving Wall command asks a
  round face selected for its revolutions a minute and makes it one
  that turns; a flat face still moves along itself, and turns by its
  `Turns` property.
- **In the model**: `Solver::MovingWall::turns`, `axis`, `centre` (m),
  `turning` (rad/s) and `rim`, the fastest any of the face moves, which
  sizes the first step of a run through time. A model with no wall
  that turns is numbered as before. `Study.buildModel()` gives
  `Turning`, `Axis`, `Centre` and `Rim` with such a wall.
- **In the case**: `rotatingWallVelocity` with `origin`, `axis`,
  `omega`.
- **Refused**: no revolutions; no axis; a face not round about its
  axis -- any triangle of it that the turning would carry towards the
  fluid or away, by more than a tenth of its speed (a round face's
  triangles are off it by a sixth of the angle each spans at most).
- The space a round moving face is of is found with the same margin a
  heated round wall's is (1.5 times what its flat pieces are off it).

**Measured**: a shaft 10 mm across at 60 revolutions a minute in a
still bore 20 mm across, the fluid sliding along the two ends (1000
kg/m^3, 0.01 Pa s; a Reynolds number of 16), against Couette's closed
form, the fluid going round at A r + B / r. What the cells' speed
round the axis is off by, over the shaft's rim speed of 31.4 mm/s:

| cells | cells in all | off in the mean | at the worst cell | most along the radius | steps, seconds |
|---|---|---|---|---|---|
| 1 mm | 472 | 2.0% | 5.7% | 4.7% | 82, under 1 s |
| 0.5 mm | 1864 | 0.64% | 2.2% | 2.2% | 238, 2 s |
| 0.25 mm | 7504 | 0.25% | 0.92% | 1.6% | 832, 10 s |

Not done: the torque on a part (no monitor of it yet; the force
function object writes the moments, which nothing reads); a flat disc
turning was not run; with eddies modelled and through time it is
allowed and not measured; a rotating region.

Tests: `OpenFoamCase.aSpaceStirredByAMovingWall` (the condition, the
first step through time), `FluidModel` signature test (numbered by
what it turns about and how fast), `TestOpenFoamCouette` (the profile
within 1.2% in the mean and 4% at the worst on 0.5 mm cells; what a
turning wall cannot be; 2 s). Before the change a round face was
refused as not flat. After: Fluid_tests_run 82, TestOpenFoamCouette 2,
TestOpenFoamCavity 2.

Open: the torque monitor (sec 14.35); then the rotating region.

### 14.35 F4: the torque on a part (2026-12-01)

A fifth kind of monitor, `Torque`: the fluid's torque on a wall of the
study about the line through `Point` along `Direction`, right-handed,
in N m. Of a fluid that fills its space; of a free surface it is
refused.

- **In the study**: `Fluid::Monitor.Kind` gains `Torque`, with `Part`,
  `Direction` (the axis) and `Point` (a point of it, mm).
  `FluidPlayback.addTorqueMonitor(study, part, axis, point=None)`. No
  command of its own: the Force Monitor command's monitor is made one
  by its `Kind`.
- **In the model**: `MonitorKind::Torque` (after the others, so the
  kinds kept in files stay what they were); `Solver::ofAWall(kind)` is
  true of a force and of a torque, and `forcedWalls` takes both. A
  torque has no coefficient.
- **Read** from the `moment.dat` the force function object writes
  beside `force.dat`, which is about the origin:
  `OpenFoam::torqueAbout(force, moment, point, direction)` takes
  point x force from it. Read only when a torque is asked.
- **A wall's moving faces are of its force now.** A moving face (sec
  14.16, 14.34) has a patch of its own, and a force asked of its wall
  was summed over the wall's other faces only -- the drag on the
  moving face left out, unsaid. `Solver::MovingWall::wall` says which
  wall the face is of, and the force function object sums over the
  wall's patch and those faces'. A wall the fluid touches by its
  moving faces alone (the shaft here) has no patch of its own, where
  before the study refused it as a part the fluid touches nothing of.

**Measured** on sec 14.34's shaft and bore, against the closed form
4 pi viscosity rate R1^2 R2^2 / (R2^2 - R1^2) a length -- 2.632e-5 N m
a metre here, the fluid three cells deep:

| cells | closed form | on the shaft | off | on the bore | off |
|---|---|---|---|---|---|
| 1 mm | 7.896e-8 N m | -7.858e-8 | 0.5% | 7.840e-8 | 0.7% |
| 0.5 mm | 3.948e-8 N m | -3.945e-8 | 0.08% | 3.927e-8 | 0.5% |
| 0.25 mm | 1.974e-8 N m | -1.975e-8 | 0.07% | 1.970e-8 | 0.2% |

The shaft's is against its turning and the bore's the way the shaft
turns. About a line 5 mm beside the axis the shaft's torque is the
same to 0.003%, the fluid pushing the shaft 3e-10 N in all.

Not done: the torque's chart is the monitors' own, with no power
(torque by rate) worked out; a torque through time and with eddies
modelled is allowed and not measured; the cavity's lid (a force on a
part with a face moving along itself) was not run again for what its
force now takes in.

Tests: `OpenFoamCase.theForcesReadBack` (`torqueAbout`),
`OpenFoamCase.theForceOnAPartOfAFilledSpace` (a torque's wall, the
patches summed, a wall with its moving face alone),
`FluidModel` signature test, `TestStudy.test_what_cannot_be_a_force_is_named`
(a free surface), `TestOpenFoamCouette.test_the_torque_on_the_shaft_and_on_the_bore`
(within 1% and 1.5%). Written with the code; before it a torque could
not be asked, and a force on the shaft was refused. After:
Fluid_tests_run 82, TestOpenFoamCouette 3, TestStudy 57 (1 skipped),
TestOpenFoamCylinder 4, TestOpenFoamCavity 2, TestOpenFoamPipe 9.

Open: the rotating region (blades that sweep through the fluid);
motion from a joint's speed; the force and torque back to Assembly as
loads.

### 14.36 F4: a region that turns (2026-12-01)

Blades sweep through the fluid, which a wall that turns in itself (sec
14.34) cannot do. A `TurningRegion` is a round region of a filled
space about the blades: the fluid in it is followed as one turning with
the region sees it, and the walls in it turn with it. Nothing of the
mesh moves -- the blades stay where they are drawn, and the flow is
the one seen at one moment of the turn (a "frozen rotor"). That is
exact where everything outside the region is round about its axis (a
paddle in a round tank), and an approximation where it is not (a
tank with baffles, a fan before a strut): what passes each blade as it
goes by is not followed.

- **In the study**: `Fluid::TurningRegion`, a child of the study, with
  `Region` (a part drawn as a cylinder; no wall of the study),
  `Revolutions` (a minute, right-handed about the cylinder's axis as
  the part has it), and the fluid's `Density` and `Viscosity` for a
  study with no inlet. The part's one round face says the axis and the
  radius, its corners the two ends; it is refused unless its volume is
  that cylinder's to a thousandth. The command **Turning Region**
  (`Fluid_AddTurningRegion`) makes one of each selected solid that is
  no wall; `FluidPlayback.addTurningRegion(study, part, revolutions)`.
  With neither an opening nor a moving wall, the fluid's space is the
  one the first region is in.
- **In the model**: `Solver::TurningRegion` -- `from`, `to` (the
  middles of the ends, m), `radius`, `turning` (rad/s), `material` --
  in `Model::turningRegions`; `Solver::inRegion(region, point)`. A
  model with none is numbered as before.
- **On OpenFOAM**: the region is a `searchableCylinder` among the
  mesher's surfaces with a `faceZone` and a `cellZone` (`turning<r>`),
  so the cells' faces are fitted to its round face as they are to a
  wall; `constant/MRFProperties` names the zone, its origin, axis and
  omega, with no patch named as standing still -- the walls' faces on
  the zone's cells turn, the others do not. simpleFoam and pimpleFoam
  read the file themselves. The region's surface is refined as the
  walls are.
- **The zone's edge has to be fitted.** Tried first: the cells whose
  middles are in the cylinder (`topoSet`, `cylinderToCell`), no surface
  for the mesher. The torque was right (0.09% off on the shaft), but
  the edge went in steps and the fluid at the steps was thrown about:

  | shaft in its bore, 0.5 mm, region to 7.5 mm | speed off, mean | worst cell | along the radius |
  |---|---|---|---|
  | cells by their middles | 5.4% | 27% | 17% |
  | faces fitted to the cylinder | 1.0% | 3.0% | 1.8% |

  (of the shaft's rim speed).
- **Refused**: no part; no revolutions; a part that is no cylinder; a
  region in no space of the fluid's; a free surface; a study that
  follows the fluid's heat ("not run yet": the buoyant solvers were
  not tried with it); a wall's moving face in the region that moves
  another way than the region turns. A face that turns about the
  region's own line at its rate is let be -- a shaft's that goes on out
  of the region, which outside it needs its turning wall to turn at
  all.

**Measured**, the shaft in its bore of sec 14.34 with the shaft a
plain wall and the fluid out to 7.5 mm a region, against Couette's
closed form:

| cells | speed off, mean | worst cell | torque on the shaft | on the bore |
|---|---|---|---|---|
| 1 mm | 2.5% | 6.4% | 3.5% under | 4.8% under |
| 0.5 mm | 1.0% | 3.0% | 0.4% under | 1.2% under |
| 0.25 mm | 0.47% | 6.0% | 0.4% over | 0.6% over |

(the turning wall's own: 2.0%, 0.64%, 0.25% in the mean, and the
torque within 0.5%, 0.08%, 0.07%). With the region out to 6 mm and to
9 mm on 0.5 mm cells the shaft's torque is 0.8% under and 1.5% over.
With the region wider than the bore the bore turns too and the fluid
goes round as one piece, as it should: the torque on the shaft is
0.9% of the closed form's.

A flat paddle 12 mm long and 1 mm thick in a round tank 20 mm across
(`FluidTests/Stirrer.py`), three cells deep, 60 revolutions a minute,
1000 kg/m^3 and 0.01 Pa s. There is no closed form; the tank must be
turned as hard as the paddle is held back, and where the region ends
should not matter:

| cells | region to | on the paddle, N m a metre | on the tank over that |
|---|---|---|---|
| 1 mm | 8 mm | -2.648e-5 | 1.0% more |
| 0.5 mm | 7 mm | -2.523e-5 | 0.9% more |
| 0.5 mm | 8 mm | -2.601e-5 | 1.3% more |
| 0.5 mm | 9 mm | -2.686e-5 | 2.8% more |
| 0.25 mm | 7 mm | -2.664e-5 | 0.7% less |
| 0.25 mm | 8 mm | -2.711e-5 | 1.8% more |
| 0.25 mm | 9 mm | -2.784e-5 | 3.9% more |

So the region's end moves the paddle's torque by 2 to 3% either way
of the middle one, on both cell sizes, and the two torques differ by
up to 4%: the turning frame's edge does not keep the fluid's turning as the
rest of the mesh does. The nearer the edge to the tank, the worse.

The same paddle on a shaft 3 mm across in a closed tank 12 mm high
(the manual's example; the region 6 mm high about the paddle, the
shaft's face a turning wall), in three dimensions:

| cells | count | steps | on the stirrer, N m | on the tank over that |
|---|---|---|---|---|
| 1 mm | 3277 | 143 | -8.958e-8 | 0.1% less |
| 0.5 mm | 28040 | 161 | -1.780e-7 | 0.3% more |
| 0.25 mm | 230564 | 498 | -1.879e-7 | 0.07% more |

All three settle. On 1 mm the paddle is one cell thick and its torque
is half the finer ones': too coarse. The two finer ones' torques are
5.3% apart, so 0.5 mm is not yet fine enough for better than that.

(Corrected 2026-12-03, sec 14.45. The table first put down here --
-4.48e-8 unsettled, -8.025e-8, -7.935e-8 not quite settled -- was not
of this fluid: the shaft's turning wall had been left at its own
water, 998.2 kg/m^3 and 1.002e-3 Pa s, and a case takes the first
fluid it is given, a moving wall's before a region's. Those were
water's numbers, at ten times the Reynolds number, which is why two of
the three would not settle.)

Not done: a region that is no cylinder (a cone, a ring about a hub);
the cells really moving (a sliding mesh), which a tank with baffles or
a fan and its struts need to be right in time; a region with the
fluid's heat; a region with eddies modelled in a closed tank (a
turbulent flow's eddies are sized by an inlet, sec 14.6) -- with an
inlet it is allowed and not measured; through time it is allowed and
not measured; a region an inlet or an outlet opens into is allowed and
not run; power (torque by rate) is not worked out.

Tests: `OpenFoamCase.aSpaceStirredByATurningRegion` (the mesher's
surface and zone, the frame's file, the first step through time, the
refusals, a shaft's face let be), `TestOpenFoamCouette.test_a_turning_region_turns_the_shaft`
(mean under 2%, worst under 6%, torques within 1.5% and 3%),
`test_what_a_turning_region_cannot_be`,
`TestOpenFoamStirrer.test_the_tank_is_turned_as_hard_as_the_paddle_is_held`
(within 3%) and `test_where_the_region_ends_changes_little` (7 mm
against 9 mm within 10%). Written with the code; before it there was
no such object. After: Fluid_tests_run 83, TestOpenFoamCouette 5,
TestOpenFoamStirrer 2, TestStudy 57 (1 skipped), TestOpenFoamCavity 2,
TestOpenFoamCylinder 4, TestOpenFoamPipe 9.

A torque monitor has a command of its own now, **Torque Monitor**
(`Fluid_AddTorqueMonitor`): about the first turning region's axis, or
the first turning wall's, or Z through the origin
(`FluidPlayback.torqueAxis(study)`).

### 14.37 F4: the speed from a joint, the load back to Assembly (2026-12-01)

The fluid and an assembly, one way at a time and by hand (the user's
choice of three: this, the two runs stepping together, or leaving it).
Nothing runs together. The two runs stepping together is the free
surface's `Mechanism` (sec 12.9); for a filled space it needs the flow
in time with cells that really turn, which is not built.

**The speed in.** `TurningRegion` and `MovingWall` (one that turns)
have a `Joint`: a Revolute joint of an assembly, or the motion giving
its speed. With it set `Revolutions` is not read; the speed and the
way round are worked out each time the study's model is built
(`turningOf()` in `App/Study.cpp`), so the model's signature follows
the motion and a run made before the motion changed shows as stale.

- The motion is an `Assembly::Motion` with `MotionType` Angular and
  `Control` Speed. Its `Formula` is parsed by Assembly's own
  `Solver::FormulaTree`, must not depend on time, and gives rad/s.
- Named by the joint, the motion is the one such motion of that joint
  in its document. With none, or more than one, the study is refused
  and says to name the motion.
- The joint's line is its first side's frame's z, through the frame's
  origin, in the document's coordinates. It has to be the region's
  cylinder's axis (or the wall's `Axis` through `Centre`): parallel
  within 1e-6 of the cosine, and within 1e-3 mm + 1e-4 of the radius
  of it. Else "turns about another line".
- The way round. A motion turns the joint's second part against its
  first, right-handed about that z. So that is the fluid's turning,
  unless it is the second part that is held to the ground
  (`AssemblyObject::isPartGrounded`) and the first is not: then the
  first part is the one that turns, the other way. Checked against
  Assembly's own Dynamic run of the same motion (Chrono), with the
  tank the joint's first part and with the paddle its first: the
  paddle's turn over 0.05 s about +y is the model's `Turning` in both,
  +6.2832 and -6.2832 rad/s.

Refused: a joint that is no Revolute one; a motion that is no Angular
speed; a formula that is not valid, changes in time, or gives 0; a
joint in no assembly; another line; a build with no Assembly module.
Only the C++ joint and motion (`Assembly::Joint`, `Assembly::Motion`)
are read, not upstream's Python ones.

**The load back.** `FluidPlayback.loadFromMonitor(monitor)` and the
command **Load to Assembly** (`Fluid_LoadToAssembly`, on the force and
torque monitors selected, or all of the study's whose part is in an
assembly) make an `Assembly::AppliedLoad` on the monitor's part's
component, in the assembly's Physics group, ticked in its Dynamic and
Static studies as any new load is (`CommandCreateLoad.newLoad`). Done
again for the same monitor it changes that load.

- The value is the monitor's last of a steady flow; of a flow through
  time the mean over the later half of the run.
- `Kind` is the monitor's, `DirectionAxes` Assembly, `Direction` the
  monitor's (turned over for a negative value), `Magnitude` the size
  in N m or N, `Profile` empty: a constant load that does not turn
  with the part.
- A torque is exact about the monitor's line. A force monitor keeps
  only the force along its direction, not where the fluid presses: the
  force is put through the middle of the part's volume. Where that
  matters, add a torque monitor about the line that matters.
- The load remembers the monitor (`FluidMonitor`) and the value
  (`FluidValue`), two properties added to it.
  `FluidPlayback.loadIsStale(load)` says whether the monitor is gone,
  the study changed since its run, or a later run gave another value.
  The study's panel says, with its other warnings, which loads are of
  an earlier run (`FluidPlayback.loadDoubts(study)`); the tree does
  not mark them.

Refused: a monitor that is no force or torque; a part in no assembly;
a study that has not run with the monitor.

Measured, the stirrer of sec 14.36 (0.5 mm cells, region to 8 mm) with
the tank grounded and the paddle hinged to it at the bore's rim, the
hinge turned at `2*pi` rad/s: the same torque on the paddle as with 60
revolutions given, -3.90e-8 N m (-2.60e-5 a metre of depth). As a load
on the paddle, Assembly's Dynamic run (no gravity) then needs 3.899e-8
N m of the motion to keep the speed, the load's size to 1e-6 of it;
before the load it needed -2.8e-12 mN mm, nothing.

A trap met in the test: hinged at the bore's round face, whose frame
is at the middle of the bore's depth, to the paddle's end face, the
assembly's solve moved the paddle half the depth along the axis and
the torque came out 10% off. The hinge is at the bore's rim now, where
the paddle already is.

Not done: a speed that changes (needs the two runs together); a
Cylindrical joint's turn; the force's line; power; a mark in the tree
of a load that is stale; the load following the part as
it turns (it is constant in the assembly's axes, right for a torque
about a fixed hinge).

Tests: `TestOpenFoamDriven` (6): `test_the_region_turns_as_the_joint_does`,
`test_the_motion_can_be_named_itself`, `test_what_a_joint_cannot_give`,
`test_a_face_that_turns_takes_a_joint_too`,
`test_the_torque_goes_back_as_a_load`, `test_what_cannot_go_back`.
Written before the code was built; they could not be run against the
old code, which has no `Joint` property and no `loadFromMonitor`.
After: TestOpenFoamDriven 6, TestOpenFoamStirrer 2, TestOpenFoamCouette
5, TestStudy 57 (1 skipped), Fluid_tests_run 83.

### 14.38 F4: heat in a turning region (2026-12-02)

A turning region in a flow whose heat is followed was refused (sec
14.36). It runs now where the heat is carried by the function object
beside `simpleFoam` or `pimpleFoam` (a laminar flow, the fluid's weight
left alone). It is still refused where `solvesHeat()` is true -- the
warmth changing the fluid's weight, or heat with the eddies modelled --
which go to the buoyant solvers and are not measured with a region.

Nothing had to be written for it but the refusal taken away. In a
solver with a turning zone `phi` is the flux as the zone sees it (the
pressure step makes it so), and the function object carries `T` with
`phi`. Measured before building, by hand on a kept case: shaft, bore
and all the fluid in one region (solid rotation), the bore's wall 310
K where x > 0 and 300 K where x < 0, D = 1e-6 m^2/s (a Peclet number
near 600): the temperature by eighths of the turn is that of D = 1
(conduction alone) within 0.3 K of 10. Carried by the flow one
standing still sees, it would have been stirred to 305 all round.

Measured through the study (shaft 5 mm, bore 10 mm, 60 revolutions a
minute, three cells deep; the heat capacity water's, k = 60 W/m/K, a
Peclet number of 44 by the bore's radius):

| case | cells | heat, W | against |
|---|---|---|---|
| shaft 310 K, bore 300 K, region to 7.5 mm | 0.5 mm | 8.2233 | closed form 8.1583: 0.8% over |
| the same | 0.25 mm | 4.0895 | 4.0791: 0.26% over |
| all in the region, bore's halves 310 and 300 K | 0.5 mm | 2.54703 | at 0.6 rev/min 2.54683: 0.008% apart |

(The closed form is 2 pi k L dT / ln(R2/R1); the depth L is three
cells, so the finer case is half as deep.)

**With water's own conduction it reads far over, and that is not the
region.** k = 0.6 W/m/K, a Peclet number of 4379: the shaft-to-bore
heat reads 61% over the closed form on 0.5 mm cells and 89% over on
0.25 mm; at 0.6 revolutions a minute (44) it is 0.8% over again. By
hand on the kept 0.5 mm case, the heat at the shaft against the same
case turned a hundred times slower:

| the temperature carried by | with the region | a plain turning wall, no region |
|---|---|---|
| `limitedLinear 1` (what the case writes) | 60% over | 74% over |
| `linearUpwind grad(T)` | 16% over | 18% over |
| `linear` | 16% over | not run |
| `upwind` | 3.8 times | not run |
| `linear` without `bounded` | 39% over | not run |

So the cells smear heat across a flow that goes round them, more the
cruder the scheme, with or without a region; the region is a little
the better of the two. `vanLeer` blew up at step 146. `leastSquares`
gradients and `linear` for the velocity changed it by under 2%. A
flow that only goes round is the worst case for this: the true heat
across is conduction alone, and any smearing shows whole. Where the
flow really carries the heat (a paddle) the share is unmeasured.

Open, from this:

- Carrying the temperature by `linearUpwind` everywhere. Tried on the
  validations on 2026-12-02 as a local build; the gradient-limited one
  was then taken as the default (sec 14.39; the user's ruling), so "what
  the case writes" in this section's tables is what it wrote before
  that. What was measured
  on a stirred tank (a 12 mm paddle at 60 revolutions a minute in a
  20 mm bore, tank 310 K, paddle 300 K, 0.5 mm cells, water):

  | carried by | run | residual of T at the end | heat over the last 50 steps |
  |---|---|---|---|
  | `limitedLinear 1` (what the case writes) | 239 s | 0.40 | 3.396 to 3.491 (2.8%) |
  | `linearUpwind grad(T)` | 41 s | 1.3e-8 | 3.0673, still |
  | the same, `grad(T) cellLimited Gauss linear 1` | 42 s | 1.6e-8 | 3.2515, still |
  | `upwind` | 41 s | 1.2e-8 | 3.6476, still |
  | `linear` | blew up at step 186 | | |

  (The heat is the function object's own sum, not yet by the density
  and the specific heat.) The flow is the same in each, 647 steps. So
  the limited scheme is why a heat run is slow: its limiter depends on
  the temperature, each step's solve starts from a matrix the last
  step's answer does not fit (residual 0.40 for ever), it takes 606
  iterations a step in the mean, some stopped at the 1000 allowed, and
  the heat read is whichever step the flow stopped at. The others
  settle and take 35 iterations.

  The validations with each (0.5 mm cells unless said):

  | | `limitedLinear 1` | `linearUpwind` | `linearUpwind`, gradient limited |
  |---|---|---|---|
  | heated pipe, coldest cell (300 K comes in) | passes (within 0.05 K) | 299.76 K, test fails | passes |
  | heated square, chimney, Couette classes | pass | pass | pass |
  | warm cylinder, Nusselt at Re 20 / 40 | 2.4480 / 3.2653 | not run | 2.4428 / 3.2476 |
  | the same, 0.25 mm | 2.4437 / 3.2530 | not run | 2.4394 / 3.2390 |
  | ring above, conducting fluid (Peclet 44) | 0.80% over | 1.00% over | 0.66% over |
  | the same, 0.25 mm | 0.26% over | 0.29% over | 0.11% over |
  | ring above, water (Peclet 4379) | 61% over | 17% over | 16% over |
  | the same, 0.25 mm | 89% over | 4.1% over | 3.9% over |
  | stirred tank's run | 238 s | 38 s | 40 s |

  The gradient-limited one passes every heat test as it stands, with
  the warm cylinder's Nusselt numbers 0.2% to 0.5% lower than recorded
  in sec 14.27.
- A heated face that also turns (a warm shaft as a turning wall): the
  turning face is a patch of its own and the heated wall then "touches
  nothing" of the fluid. Met while trying the comparison above through
  the study; it was made by hand instead. Built: sec 14.40.
- A kept heat case kept every step's folder (seen in the kept case:
  1 to 246): the function object that carries the temperature wrote it
  at every step, having no `writeControl`. It is now written with the
  flow's frames (`writeControl writeTime`); the stirred tank's kept
  case went from 249 entries to 8. It was not what made heat runs slow
  (the warm cylinder of sec 14.27: 34 s before, 33 s after).

Tests: `TestOpenFoamCouette.test_heat_crosses_a_turning_region_as_it_conducts`
(within 2% of the closed form), `test_warmth_turns_with_a_turning_region`
(60 against 0.6 revolutions a minute within 1%),
`test_what_a_turning_region_cannot_be` (heat built, buoyancy refused),
`OpenFoamCase.aSpaceStirredByATurningRegion` (the case with heat, the
two refusals). Before: both new tests are refused by the old code
("not run yet"), and the two changed ones assert that refusal. After:
TestOpenFoamCouette 7, Fluid_tests_run 83.

### 14.39 The temperature carried by `linearUpwind`, its slope limited (2026-12-02)

Ruled by the user on 2026-12-02 ("Yes"), on sec 14.38's measurements.

- **What is written.** For a flow in layers (with or without the
  fluid's weight changing, steady or in time) `div(phi,T)` is now
  `[bounded] Gauss linearUpwind grad(T)` and `gradSchemes` has
  `grad(T) cellLimited Gauss linear 1`. It was `limitedLinear 1`. With
  the eddies modelled it is `upwind` as before (sec 14.32).
- **Why.** `limitedLinear` limits by the temperature itself, and where
  the flow goes round (a stirred tank) the steady solve never settled:
  residual 0.40 at every step, 606 iterations a step, the heat read
  moving 2.8% from step to step, 238 s where the flow alone takes 24 s.
  `linearUpwind` settles (40 s), and with the slope held between the
  neighbours' values the heated pipe's coldest cell stays within the
  0.05 K its test allows (bare `linearUpwind`: 0.24 K under).
- **What moved** (all in sec 14.38's table): the warm cylinder's
  Nusselt numbers 0.2% to 0.4% lower (2.4428 / 3.2476 on 0.5 mm cells,
  2.4394 / 3.2390 on 0.25 mm); the ring of sec 14.38 with a conducting
  fluid 0.66% over the closed form (was 0.80%) and 0.11% on 0.25 mm
  (was 0.26%), with water 16% over (was 61%) and 3.9% on 0.25 mm (was
  89%); the turning halves 2.54593 W against 2.54576 W, 0.007% apart.
  The stirred tank reads 1.951 W where the last step of the unsettled
  run read 2.040 W.
- **A run in time** (the warm cylinder at a Reynolds number of 100,
  0.5 mm cells, 30 s from rest, 84 s to run): the temperature one
  diameter behind stays between 300.00001 and 303.07 K, three behind
  between 300.0 and 302.50 K, the stream coming at 300 K. Not compared
  with the old scheme's run.
- **Not measured again:** the heated pipe's Nusselt number (3.665, sec
  14.27), the heated square's and the chimney's numbers. Their tests
  pass with the marks they had.

Tests: `OpenFoamCase.theFluidsHeat` and `aFluidMovedByItsWarmth` (the
scheme and the slope's limit, steady and in time). Before: 2 of 83
fail on the old code. After: Fluid_tests_run 83; TestHeat 2,
TestBuoyancy 1, TestOpenFoamHeatedPipe 2, TestOpenFoamTurbulentHeatedPipe
2, TestOpenFoamHeatedSquare 1, TestOpenFoamChimney 2,
TestOpenFoamCouette 7, none changed.

### 14.40 A face that is heated and moves (2026-12-02)

A warm shaft that turns: the face is a moving (or turning) wall's and
one of a heated wall's. It was refused ("the fluid touches nothing of
the heated wall's faces"), the moving wall having taken the face.

- **The model.** `MovingWall::heated`: the heated wall the face is one
  of too, as its place in the model's (-1: none). The study finds it
  where it gives a boundary piece to a moving wall, by the same test a
  heated wall's faces are found by. The domain's patches are as they
  were: the face is the moving wall's. The model's number takes it in
  only when there is one.
- **The case.** The patch `moving<k>` has the heated wall's `T`
  (held, or the slope of its flux) beside its own `U`. The heated
  wall's heat is summed over `names (heated<h> moving<k> ...)`; one the
  fluid touches by moving faces alone has no patch or surface of its
  own, as a forced wall has none (sec 14.14). `Case::heatedOver` says
  which. A heated wall with only its own patch is written `name
  heated<h>` as before.
- `buildModel()`'s `HeatedWalls[..]["Area"]` counts the moving faces.
- **Measured** (the shaft of sec 14.35 at 60 revolutions a minute, 10 K
  warmer than the bore, against 2 pi k L dT / ln(R2/R1)): with k = 60
  W/m/K 8.18349 W against 8.15825 (0.31% over) on 0.5 mm cells,
  4.08585 against 4.07912 (0.16%) on 0.25 mm; with water's 0.6,
  0.089625 against 0.081583 (9.9% over) and 0.042045 against 0.040791
  (3.1%). The warm stirrer of sec 14.38, whose shaft is a turning wall
  of the heated stirrer, reads 2.419 W where it read 1.951 W with the
  shaft's face left unheated.

Not done: a moving face that is of two heated walls takes the first;
a force on a heated part is still not taken (sec 14.27).

Tests: `OpenFoamCase.aHeatedFaceThatAlsoMoves` (the patch's two
fields, the sum's patches, no patch of its own, the refusal kept),
`TestOpenFoamCouette.test_a_warm_shaft_that_turns` (within 2% of the
closed form, the area). Before: the Python test is refused by the old
code ("touches nothing of the heated wall's faces"); the C++ test
does not build against it (no `heated` member). After:
Fluid_tests_run 84, TestOpenFoamCouette 8, TestOpenFoamHeatedPipe 2.

### 14.41 A cut's squares as large as the cells under them (2026-12-02)

A cut was a grid half a wall cell apart over all of the plane the fluid
has. In a free stream that is most of it for nothing: the warm cylinder
of sec 14.28 has 0.5 mm cells at the cylinder, 1 mm in the wake and
2 mm in the rest of a 360 x 410 mm box, and its cut was 2,361,795
points for 89,368 cells -- 3.6 s to make, and the window some 11 s a
frame with it.

- **The squares.** Where the study has far cells coarser than the
  walls' (`farReach > reach`, a free stream), the plane is laid in
  squares of 2, 4, 8 or 16 steps a side -- the largest that keeps the
  grid half a far cell apart. One stays whole where its four corners
  are in the fluid with a cell near and the cells under it are twice
  its side or more; else its four quarters are asked the same, down to
  a step. So the grid is half a cell apart everywhere, as it was at the
  walls, and a step apart along the faces.
- **The cells' size** at a place is how far a cell's centre is from the
  nearest other's (`CellLookup::sizeAt`); a cell counts over the
  squares within its own size of its centre, if the plane passes within
  that of it. A large cell beside small ones counts as smaller (its
  nearest neighbour is a small one), so the squares grow a cell later
  than the cells do.
- **No triangle's side passes another's corner.** A square beside
  smaller ones is cut from its middle to each point on its sides; one
  among its like is two triangles as before.
- The values at a point are had as before (sec 14.20): a point of the
  new cut has what the same point of the old had.
- `Section::coarsest`, `getSection()["Coarsest"]`, `Cut.coarsest`: how
  many steps a side the largest squares have. Each of the grid's points
  that many steps apart is had wherever the fluid is, so the arrows are
  drawn a whole number of those apart (`FluidPlayback.arrowsEvery`).
- A study with cells of one size (no free stream) has every point of
  the grid, in the order it had: nothing of its cuts has changed.

Measured, the warm cylinder's cut along the stream: 167,797 points,
0.5 s (was 2,361,795 and 3.6 s). In the window, the video's 200 frames
shown and their pictures kept in 233 s, 1.2 s a frame, where the
recording before took some 11 s a frame; the stills are the same
pictures (a mean difference of 0.09 of 255 a channel).

Open: the 0.5 s is the same whatever the plane. (First put down here
to the cells being put in their cubes anew for each cut. Measured
2026-12-03, that is 0.01 s of it: reading the frame 0.014 s, the cubes
0.012 s, the cells' sizes over the squares 0.11 s, the squares and
their points' values 0.37 s, the triangles 0.02 s. Keeping the cubes
between cuts would save nothing worth having; the values at the points
are the cost, some 2 us each.)

Tests: `FluidSection.squaresAsLargeAsTheCellsUnderThem` (a box of 0.5
and 2 mm cells: every point over the small, every fourth over the
large, an even flow had exactly, the triangles covering the box once
with no side had by one triangle alone but on the rim),
`FluidSection.evenCellsKeepTheWholeGrid`,
`TestCutArrows.test_arrows_on_the_largest_squares_corners`. Before:
against the old cut (the new member alone added)
`squaresAsLargeAsTheCellsUnderThem` fails -- 2112 points, none
skipped; `evenCellsKeepTheWholeGrid` passes. After: Fluid_tests_run 86,
TestPlayback 48.

### 14.42 A space one layer of cells fits: refused at the mesh (2026-12-03)

Found re-recording the vortex street's video (the manual's script had
its channel two cells deep; the test's has three): the run failed at
the solver's first step with "Unable to set reference cell for field p
... Please supply either pRefCell or pRefPoint", which says nothing a
user can act on.

What happens: since sec 14.13 whole cells are laid across the box, so
a channel 2 mm deep with 1 mm cells has one layer of cells wholly in it
(their centres at 1.0 mm; the next at -0.04 and 2.04, outside). Every
cell of that layer has all its corners on the faces, the mesher counts
each as a problem cell and takes them out: of 60,780 cells first kept
it ended with 1. The pressure's outlet then has no face, and the solver
asks for a reference.

- `OpenFoam::meshLost(log, kept, left)`: of the mesher's log, the cells
  it first kept as the fluid's ("Selected for keeping : N cells.") and
  those of the mesh it ended with (the last "cells:N"); true under a
  tenth.
- The backend asks it after the mesher's step and stops there: "the
  mesher kept 1 of the fluid's 60780 cells: somewhere the fluid's space
  is too thin for cells of this size -- under three of them across. Use
  smaller cells. The case is kept in ...".

Not done: a space thin in one place only (a narrow gap in a large
room) loses its cells there and keeps the rest; that is not found by
this, the count being of the whole. Meshing a two-cell space as two
layers (as before sec 14.13) is not tried.

Tests: `OpenFoamCase.aMeshThatLostTheFluid`,
`TestOpenFoamShedding.test_a_channel_one_layer_of_cells_fits_is_refused_in_plain_words`.
Before: the C++ test does not link against the old code (no
`meshLost`); the Python test was not run against it -- the same
channel in the manual's script failed there with the solver's message
above. After: Fluid_tests_run 87, the Python test passes.


### 14.43 A force on a heated part (2026-12-03)

Asked together they were refused since sec 14.27 ("a force on a heated
part is not taken yet"): a wall a force is asked of had one patch, and
a heated wall another, and a face could be of one only.

Now the face stays the heated wall's, and the force is summed over it
too -- as it already was over a wall's moving faces (sec 14.35).

- `Solver::HeatedWall::wall`: the wall its faces are of, as its place
  in the model's walls. `Study` sets it from the heated wall's part.
- `OpenFoam::makeCase`: a force's `patches` are the wall's own patch,
  its moving faces' and now the patches of the heated walls that are of
  it. A part the fluid touches by its heated faces alone has no
  `forcedN` patch (`Domain["Forced"]` is 0 for it), as one touched by
  moving faces alone has none.
- The signature takes the heated wall's wall in only where a force is
  asked of that wall: every other heated model is numbered as before.

Measured: the cylinder of sec 14.22 at a Reynolds number of 40, cells
of 0.5 mm, steady, its weight left alone. Unheated the drag is
7.3808027e-07 N (coefficient 1.53742); held at 310 K in a stream at
300 K it is 7.3808027e-07 N, and the wall's heat is had as well
(2.893 W at a Prandtl number of 1). The same to eight digits, as it
must be: with the weight left alone the warmth does not act on the
flow.

Not measured: a fluid whose warmth changes its weight (the force is
then by the pressure of sec 14.33, written to the forces as before
this); a turbulent flow.

Tests: `OpenFoamCase.aForceOnAHeatedWall` (the force over the heated
patch alone, over both with a face of each, a heated wall of another
part left out, the refusal of a part the fluid does not touch kept),
`TestOpenFoamHeatedPipe.test_the_force_on_the_heated_wall` (the heated
tube's drag within 1.5% of the pressure lost less the momentum taken,
nothing across, the heat as without the force), `TestHeat` (the model
built, no area left to the force's own patch). Before: the C++ test
does not build against the old code (no `wall` member); the Python
tests were not run against it -- it refuses such a model with the
message above, which the old `TestHeat` asserted. After: Fluid_tests_run 88,
TestOpenFoamHeatedPipe 3, TestHeat 2.

### 14.44 F4: through time a turning region's cells turn (2026-12-03)

A steady flow with a turning region (sec 14.36) is the flow seen from a
frame turning with the blades, the blades held where they stand. That
is all there is to say of a paddle in a round tank; it is not what
happens in a tank with baffles, where the fluid meets a blade and a
baffle in turn. Through time (**Flow in time**) the region was until
now the same frame, "allowed and not measured". Now its cells turn.

What the case is, through time, where the model has turning regions
(`OpenFoam::makeCase`; a steady flow's case is as it was):

- The mesher makes the region's round face a face of the mesh on both
  its sides (`faceType boundary`), and `createPatch` (a step of its
  own, `system/createPatchDict`) makes the two sides the patches
  `turningNIn` and `turningNOut` of a `cyclicAMI` pair: the fluid
  passes from one to the other wherever they lie on each other, as
  they slide.
- `constant/dynamicMeshDict`: the zone's cells turn whole about the
  region's axis (`multiSolidBodyMotionSolver`, a `rotatingMotion` a
  region). There is no `MRFProperties`.
- Every field has the two patches as `cyclicAMI`. The walls carry the
  fluid as their cells move (`movingWallVelocity`: a wall on still
  cells at no speed, one on turning cells at its own).
- `fvSolution`: `correctPhi yes` and a solver for `pcorr` -- the
  fluxes are set right for the cells as moved before each step.
- A turning wall whose face is part in the region and part out of it
  (a shaft that goes on out, sec 14.36): its faces on the turning
  cells are made a patch of their own once the mesh is there,
  `movingKTurned` (`topoSet` by the zone's cells, then `createPatch
  -dict system/turnedPatchDict`), which goes as its cells do; the rest
  keeps `rotatingWallVelocity`. Left as one patch turned by the wall's
  rule the solver stopped at the first step of a closed tank
  ("Continuity error cannot be removed by adjusting the outflow"): the
  wall's speed at a face and what the moving cell sweeps differ by a
  little, and nothing in a closed space can take that up. What is
  summed over the face -- a force, a heated wall's heat, the pressure
  drawn -- is summed over both (`"movingK(Turned)?"`).

The frames have the walls where they have turned to, and the cells
inside where they are; the file keeps the cells' centres whole in each
frame that they differ in (sec 14.12), which is every frame here.

Measured, the paddle of sec 14.36 in its round tank (`Stirrer.py`),
where the steady flow is the whole answer; the torques a metre of
depth over the last quarter second of 3 s:

| cells | steady, on the paddle | through time | on the tank over the paddle's, through time |
|---|---|---|---|
| 0.5 mm | -2.601e-5 N m | -2.636e-5, 1.4% over | 4.6% less |
| 0.25 mm | -2.711e-5 N m | -2.769e-5, 2.2% over | 2.9% less |

The paddle's torque goes 3% either way of its mean on 0.5 mm cells and
2% on 0.25 mm as the turning cells pass the still ones. The tank is
turned less hard than the paddle is held, and finer cells close that
gap by a third: what the two patches pass on is not all of it (the
solver's own count of how much of each face lies on the other side
goes from 0.9988 to 1.0005 on the 0.5 mm cells; in three dimensions
from 0.94 to 1.07). The run of 3 s took 9 s on 0.5 mm cells (2428
cells) and 78 s on 0.25 mm.

The manual's stirred tank in three dimensions (a shaft out of the
region, 28,040 cells of 0.5 mm, 1000 kg/m^3 and 0.01 Pa s): 2 s of
flow in 113 s on one process, 415 steps; over the last quarter second
the torque on the stirrer is -1.885e-7 N m (between -1.895e-7 and
-1.874e-7), the tank's 1.865e-7, with no warning of a flow still
changing. The steady flow's is -1.780e-7 (sec 14.36): through time
5.9% over. In water (the warm example's fluid, ten times thinner) with
the fluid's heat followed: 2 s in 171 s, 671 steps, the stirrer's
-1.036e-7 and the tank's 6.34e-8, not settled at 2 s and so warned;
the tank gives 11.6 W and the stirrer -0.24 W. (Corrected 2026-12-03,
sec 14.45: the first numbers put down here, 167 s and -1.036e-7
without heat, were water's too, the shaft's wall having been left at
it. That run was also made for 1 s on three processes, in 43 s.)

A tank with four baffles (the manual's `turning-region/baffles.py`:
the same paddle, baffles 2 mm in from the wall at 45 degrees to the
paddle as drawn, the region out to 7 mm, 9456 cells of 0.25 mm, 4 s in
87 s): over the last turn the paddle is held by 3.193e-5 N m a metre
on the mean, between 2.939e-5 and 3.387e-5, and the tank turned by
3.072e-5, between 1.638e-5 and 3.904e-5. The steady flow of the same
tank, the paddle where it is drawn: 3.157e-5 on the paddle, 3.173e-5
on the tank.

(Sec 14.47: each step is since gone over twice, and the numbers above
are remeasured there.)

Not done: a
region with eddies modelled through time (through time no eddies are
modelled at all, sec 14.11); a fluid whose warmth changes its weight
(refused with a region, as before); the parts in the 3D view stand
still while the frames' faces turn -- a study's own pictures are
right, the document's shapes are not moved.

Tests: `OpenFoamCase.aSpaceStirredByATurningRegion` (through time: no
frame's file, the mesher's two-sided face, the two patches, the cells'
motion, the walls' rule, the fields' patches, the flux correction; a
shaft's face split; a steady flow's case as before),
`TestOpenFoamStirrer.test_through_time_the_cells_turn` (the paddle's
torque within 5% of the steady one, the tank's within 8% of the
paddle's, the swing under 10%, the paddle's faces and the cells moved
between two frames, the tank's not). Before: neither was run against the
old code; its own test asserted `MRFProperties` through time, which
the new one asserts is not there.

### 14.45 One fluid fills the space, or the study is refused (2026-12-03)

A fluid that fills its space is one fluid, and each inlet, free
stream, moving wall and turning region carries a density and a
viscosity of its own. The case takes the first it finds (`liquidOf`:
an inlet's, then a moving wall's, then a region's) and until now said
nothing of the rest. So a stirrer whose region was given 0.01 Pa s
and whose shaft's turning wall was left as it came ran in the wall's
water, and its torque was put down as the thicker fluid's.

Now `Study::buildModel` refuses a study that fills its space when two
of them differ (by more than 1e-9 of the larger) in density or
viscosity: "... is of a fluid of another density or viscosity than
...'s: one fluid fills the space". A free surface's study is left as
it was.

**What it had spoiled**, found by this and corrected:

- sec 14.36's table of the stirrer in three dimensions and the
  manual's `turning-region` page: rerun in the fluid they name. All
  three cell sizes now settle (143, 161 and 498 steps, where two had
  not in 2000); the 0.5 mm torque is -1.780e-7 N m, not -8.025e-8.
- the manual's `joint-speed` page, the same stirrer driven by a joint:
  rerun.
- sec 14.44's stirred tank through time: rerun (113 s, 5.9% over the
  steady torque).
- the warm stirrer (sec 14.38 on, the manual's `stirrer-warm.py`) was
  said to be in water and was: its script's region no longer says
  0.01 Pa s, and its numbers stand.

The two-dimensional paddle, the shaft in its bore and the baffled tank
have one source of the fluid each, or two that agree, and stand.

Not done: the study's own Density and Viscosity (taken only by a fluid
moved by its warmth alone) are not checked against an inlet's.

So that the refusal is not met by adding things in the usual way, an
inlet, free stream, moving or turning wall or turning region made in a
study that fills its space (`FluidPlayback.takeFluid`, from the
commands too) takes the density and viscosity of the first of those
already there. Changing one afterwards is still refused until the
others are changed with it. (The refusal alone had failed one of our
own tests in the full suite, `TestOpenFoamDriven`'s turning wall
beside a region of another fluid; with this it passes unchanged.)

Tests: `TestStudy.TestSteady.test_one_fluid_fills_the_space` (a
turning wall made in the study takes the inlet's fluid; of another
viscosity, then of another density, refused; set back, taken). Before, run against the
old code: 0 of 1 (no refusal). After: 1 of 1; TestStudy 58,
TestOpenFoamCouette 8, TestOpenFoamStirrer 3, TestOpenFoamCavity 2,
TestOpenFoamDriven 6, Fluid_tests_run 88.

### 14.46 A gap the cells close: refused at the mesh (2026-12-03)

Sec 14.42's "not done": a space thin in one place only. Tried on a
channel 40 mm long and 10 high with a plate 2 mm thick across it that
leaves a gap at the floor, a steady flow, cells asked at 0.5 mm.

**A gap one cell high** has no cell in it. The fluid's space is then
two, the mesher keeps the side its inside point is in (here the
outlet's: 1520 cells, and its count of cells "kept" is taken after
that, so sec 14.42's check sees nothing lost), and the solver fails
with "surfaceFieldValue inlet0P: No matching patches: (inlet0)".

- `OpenFoam::openingsLost(model, boundary)`: of the mesh's boundary
  file, the inlets and outlets whose patch is not there or has no
  face.
- The backend asks it after the mesher's step, of a fluid that fills
  its space, and stops there: "the mesh has no face of Inlet: cells of
  this size close the way between there and the rest of the fluid's
  space -- somewhere a gap is under two of them across. Use smaller
  cells. The case is kept in ...".

**A gap the cells leave open** runs, however few cells cross it, and
nothing is said. Measured, the 1 mm gap, the highest pressure in the
channel (what the gap costs the flow, upstream of the plate):

| cells asked | layers of cells in the gap | pressure, Pa | against the finest |
|---|---|---|---|
| 0.5 mm | 2 | 29.6 | 24% under |
| 0.25 mm | 4 | 36.8 | 6% under |
| 0.125 mm | 8 | 39.2 | -- |

So two cells across a gap give its loss a quarter short, four some 6%
short. (The cells are laid whole across the box, sec 14.13, and come
out somewhat larger than asked: two layers in 1 mm at 0.5, three in
1.5, four in 2, six in 3.)

Not done: a warning for a passage that few cells cross -- it needs the
mesh looked at for cells with walls on two opposite sides, which
nothing does yet. A gap closed between two parts of the space neither
of which has an opening (a dead pocket) is not found by this: the
pocket is dropped and the rest runs. (Since sec 14.50 a pocket of a
twentieth of the space or more is refused.)

Tests: `OpenFoamCase.aMeshThatLostAnOpening`,
`TestOpenFoamShedding.test_a_gap_the_cells_close_is_refused_in_plain_words`
(a gap one cell high refused in those words; six cells high, run).
Before: the C++ test does not link against the old code (no
`openingsLost`); the Python test, run against the old library, 0 of 1
-- the solver's message above. After: Fluid_tests_run 89, the Python
test passes.

### 14.47 A turning region through time: each step gone over twice (2026-12-03)

Sec 14.44's "not done". With the solver going over each step once
(`nOuterCorrectors 1`) the fluid turned the round tank 4.6% less hard
than it held the paddle back, which a flow come to its cycle cannot
do. Tried by hand on the kept case of the paddle in its round tank
(0.5 mm cells, 3 s, the last quarter second):

| each step | paddle, N m | top to bottom | tank, N m | tank against paddle | run |
|---|---|---|---|---|---|
| once, 2 pressure corrections | -3.9547e-8 | 6.0% | 3.7736e-8 | 4.6% less | 8 s |
| once, 3 pressure corrections | -3.9553e-8 | 5.9% | 3.7734e-8 | 4.6% less | 8 s |
| twice | -3.9665e-8 | 1.8% | 3.9919e-8 | 0.6% more | 12 s |
| three times | -3.9655e-8 | 1.8% | 3.9913e-8 | 0.6% more | 15 s |

More pressure corrections change nothing; a second going-over sets
the tank's torque right and takes two thirds of the wavering away; a
third adds nothing. So a flow through time with a turning region is
written `nOuterCorrectors 2` (others stay at 1: they were not tried).

Remeasured through the study:

| cells | steady, paddle, N m/m | through time | tank against paddle | top to bottom | 3 s in |
|---|---|---|---|---|---|
| 0.5 mm | -2.601e-5 | -2.644e-5, 1.7% over | 0.6% more | 1.8% | 12 s (was 9) |
| 0.25 mm | -2.711e-5 | -2.773e-5, 2.3% over | 0.004% more | 1.8% | 117 s (was 78) |

(The steady flow's own tank torque is 1.3% and 1.8% over its
paddle's.) The stirred tank in three dimensions, 2 s: 152 s (was
113), the stirrer -1.882e-7 N m (5.7% over the steady -1.780e-7), the
tank 1.873e-7, 0.5% less. In water with heat: 220 s (was 171), the
stirrer -1.026e-7, the tank 6.49e-8 and still changing, 11.7 W from
the tank and -0.25 W at the stirrer. The baffled tank, 4 s in 128 s
(was 87): over the last turn the paddle -3.191e-5 N m/m (-3.365e-5 to
-2.942e-5), the tank 3.198e-5 (1.795e-5 to 4.023e-5) -- 0.2% apart on
the mean, where once gone over they were 3.8% apart.

Not explained: the paddle's torque through time staying some 2% over
the steady one's on both cell sizes.

Tests: `OpenFoamCase.aSpaceStirredByATurningRegion` gains the line;
`TestOpenFoamStirrer.test_through_time_the_cells_turn` now holds the
tank's torque within 2% of the paddle's (was 8%) and the swing under
4% (was 10%). Before, against the old code: the C++ test fails there
(1 of 89); the Python test's new bounds were not run against it -- by
the table above the old code gives 4.6% and 6%, outside both. After:
Fluid_tests_run 89, TestOpenFoamStirrer 3.

### 14.48 The parts in a turning region turn in the view (2026-12-03)

Through time the frames had the blades where they had turned to, and
the parts in the document stood where they were drawn: a part shown
again over the frames stood across the flow it had made.

`FluidPlayback.MovedParts`, which already puts the parts the fluid
moved where a frame has them, now turns the walls that stand in a
turning region: by the region's speed times the frame's time about the
region's axis, each from where it stood, and back there when the panel
closes or the results are loaded again. The region's line, radius and
speed are the model's own (`buildModel()["TurningRegions"]`), so a
region turned by a joint turns at the joint's speed. A wall stands in
a region when no point of its tessellation (0.1 mm) is further from the
axis than the region's radius and some point is between the region's
ends: a stirrer whose shaft goes on out of the region's end turns
whole, a tank about the region does not. A steady flow is of one
moment of the turn and nothing turns there. A study run with a
mechanism is left to the assembly, as before.

The panel hid the walls for a field's frames whenever none of them was
on its list of hidden ones -- so with every frame, when no wall was
visible at the first: a wall shown again was hidden at the next frame.
It now hides them once for each set of results it loads.

Measured (manual, fluid/study/turning-region/turned-part.py): the
baffled tank of sec 14.44 for 1 s, the paddle shown again; at the frame
of 0.12 s its Placement is turned 43.2 degrees about y (60 revolutions
a minute: 360 x 0.12 = 43.2), it covers the hole the cut has for it in
every picture of the video, and after the panel closes its Placement is
the one it was drawn with.

Not done: a wall partly in a region (only some of its faces in it)
stands still; the region's own part does not turn (it has nothing to
show of a turn).

Tests: `TestPlayback.TestTurnedParts`, four -- the paddle of
Stirrer.py turned a quarter and a half and put back; a steady study,
nothing turned; a paddle longer than the region is wide, left standing;
a paddle with a shaft out of the region's end, turned. Before, against
the old code: the first fails of the three there were then (two ask
that nothing moves); the fourth was written after. After: TestPlayback
52 pass. The panel's hiding once
has no test of its own; the manual's script shows it.

### 14.49 A face heated twice is refused (2026-12-03)

Each piece of a wall's face went to the first heated wall it was found
on (a moving wall's face likewise took the first heated wall's heat),
so of two heated walls naming one face the second's temperature or
heat was left out of the case without a word -- the same kind of
silence as two fluids for one space (sec 14.45).

`Study::buildModel` now refuses it when the heated walls are gathered:
two of the same part that both name a face by the same name, or of
which either names no face (all of the part), with "A and B heat the
same face of P: a face is heated one way". Faces are compared by their
names on the part, so two parts whose faces lie on each other are not
seen; nor is a face named through a link and directly.

Tests: `TestStudy.TestHeat.test_a_face_heated_twice_is_refused` (the
same faces twice; all of the part and its faces; one shared face).
Before, against the old code: it fails (1 of TestHeat's 3). After:
TestHeat 3 pass.

### 14.50 A pocket the cells cut off: refused at the mesh (2026-12-03)

The gap of sec 14.46 closed with no opening behind it: a part of the
fluid's space joined to the rest by a slot under two cells wide has no
cell reachable from the rest, the mesher leaves it out, and the run
went on as if it were no part of the space -- no word of it, and no
flow, heat or pressure in it.

After snappyHexMesh a steady or through-time case now runs
`checkMesh -noTopology` (a step of its own, log.checkMesh), whose
"Total volume" is the volume the cells fill, and the backend holds it
against the volume of the model's own surface of the space
(`volumeOf(model.domain)`). Under 95% the run stops: "the cells fill
N% of the fluid's space: cells of this size close the way to a part of
it -- somewhere a gap is under two of them across -- and that part is
left out. Use smaller cells. The case is kept in ...".

Where 95% comes from. A whole mesh does not fill the space exactly:
round walls are met by cells' flat faces. Over the 40 meshes the
`FluidTests.TestOpenFoam` module makes, the cells fill between 98.72%
(the pipe) and 100.002% of the space. A twentieth is some four times
the most seen missing there; a much coarser round space than any of
those could come near it, which is why it is not tighter.

Measured: the channel of sec 14.46 with a pocket 10 mm by 5 walled off
under its roof, open by a slot in its floor, 0.5 mm cells. Slot 0.25 mm
wide: the cells fill 86.2% (the pocket is 13.8% of the space) -- before
this the run ended with code 0, now it is refused. Slot 2 mm wide: it
runs. checkMesh took 0.11 s on a mesh of 28040 cells.

Not done: a pocket under a twentieth of the space is not noticed; the
part left out is not named or shown; a free-surface study is not
checked.

Tests: `OpenFoamCase.theVolumeTheCellsFill` (the log's line read);
`TestOpenFoamShedding.test_a_pocket_the_cells_cut_off_is_refused_in_plain_words`;
three C++ tests of the cases' steps count one more. Before, against
the old code: the Python test fails (the run ends with code 0); the C++
test does not link there (no `meshVolume`). After: Fluid_tests_run 90,
the Python test passes.

### 14.51 A flow through time with its eddies modelled (2026-12-03)

Through time a study ran laminar whatever its `Turbulence` said, and
the case writer refused the model if it was asked otherwise. Now the
choice counts for a Flow in time as for a steady flow: `pimpleFoam`
with `RASModel kOmegaSST`, the walls by the same wall functions, k and
omega starting and coming in as the steady flow has them.

- `Study::buildModel`: the model's turbulence is the study's for both
  analyses of a fluid that fills its space. A document whose study was
  set turbulent and then to Flow in time ran laminar before and runs
  turbulent now (its signature changes: its kept results are stale).
- The case: the through-time schemes with `div(phi,k)` and
  `div(phi,omega)` upwind and `wallDist`; a solver for k and omega and
  their Final forms (smoothSolver, 1e-8, relTol 0); the yPlus function
  object at the run's end as in the steady case.
- The backend reads the wall units at the end of a run through time
  too; `FluidPlayback.flowDoubts` says of a turbulent run through time
  what it says of a steady one (a laminar run through time is still not
  asked: it has its own eddies as far as its cells show them).
- The panel shows Flow and Layers at the walls for a Flow in time.
- Refused still: with the fluid's heat followed, and with a turning
  region ("... is not run yet with the fluid's heat followed, nor with
  a turning region"); and, as before, with no inlet.

Measured.

The turbulent pipe of sec 14.6 (Reynolds 30000, 300 mm, 1 mm cells)
from rest: its friction over Haaland's is 0.9836 from 0.125 s on to
0.5 s (90 s of running); the steady flow's is 0.9837 (9 s). Wall units
24.8 to 80.2, mean 53.1, both.

The step of sec 14.9 with 60 mm before it and 150 behind, 20 wide,
Reynolds 30000 by Armaly's measure, 1 mm cells (31179), where the flow
at the floor turns forwards along the middle, in step heights:

| run | turns forwards at |
|---|---|
| steady (settled at step 1931) | 3.00 |
| steady, run on to step 8000 with no stop | 2.99 |
| through time, largest Courant number 1 | 2.55 from 0.65 s to 1 s |
| the same, Courant number 0.25, from 0.4 s on | 2.33 at 0.7 s |
| the same, three passes a step with k and omega in each | 2.55 |
| the same, `ddtCorr no` | 2.62, 2.77, 2.68 at 0.5, 0.6, 0.7 s |

So the flow through time settles 15% short of the steady one, more so
with a smaller step, and going over the step more often changes
nothing. The same step in layers at Reynolds 400:

| cells | steady | through time |
|---|---|---|
| 1 mm | 5.97 | 5.69 (from 12 s to 20 s) |
| 0.5 mm | 8.04 | 8.04 (at 12 s, 8.03 at 10.8 s) |

It is there with no eddies modelled, and gone on cells half the size:
what the flow through time settles to depends on the time step where
the cells are too coarse for the flow (five to the step's height
here), not on the eddies' model. The turbulent pair on 0.5 mm cells
was not run (its first cells would be some 25 wall units from the
wall, under the wall model's range). Nothing warns of this; the
manual's page says it.

Not done: heat or a turning region with it; a closed tank (no inlet to
size the eddies); the steps' size is not the user's to set.

Tests: `OpenFoamCase.filesOfAFlowThroughTime` (the case's files with
the eddies modelled, where it asked for a refusal before);
`TestOpenFoamPipe.test_through_time_a_turbulent_pipe_comes_to_the_steady_one`
(0.2 s, within 3% of Haaland's and still to a thousandth over its last
tenth; 43 s); `TestFlowDoubts.test_through_time_the_eddies_modelled_are_asked_the_same`.
Before: none of the three was run against the old code; by reading it
the first two fail there (the case is refused) and the third too
(nothing was said of a run through time). After: Fluid_tests_run 90,
TestPlayback 53, the pipe test passes.


### 14.52 Through time with the eddies modelled: heat, and a turning region (2026-12-04)

The two refusals of sec 14.51 are lifted; the case writer's line for
them is gone.

- **The fluid's heat.** With the eddies modelled the heat is the
  solver's own (sec 14.32), and through time that solver is
  `buoyantBoussinesqPimpleFoam` as for a fluid moved by its warmth
  (sec 14.30): its solution with the solver for k and omega and their
  Final forms, the temperature carried upwind, `alphat` by the wall's
  law. Nothing was added for it; the refusal alone stood in the way.
  Still refused, steady or through time: the eddies modelled in a
  fluid whose warmth changes its weight.
- **A turning region.** k, omega and nut pass between the region's two
  patches (`cyclicAMI`) as the speed and the pressure do. Still refused
  as before: a turning region with a heat the solver follows itself
  (the eddies modelled, or the warmth changing the weight), and the
  eddies modelled with no inlet -- so a closed stirred tank still runs
  laminar.

Measured.

The heated turbulent pipe of sec 14.32 (Reynolds 30000, Prandtl 6.97,
300 mm, 1 mm cells), the fluid at rest at 300 K at the start:

| | steady (18 s) | through time, 0.3 s (73 s) |
|---|---|---|
| wall held at 310 K: the wall gives | 1122.31 W | 1122.43 W (1122.43 from 0.15 s on) |
| the fluid leaves at | 301.1426 K | 301.1427 K |
| the fluid leaves with | 1122.28 W | 1122.40 W |
| pressure at the inlet | 3271.4 Pa | 3274.1 Pa |
| wall giving 20000 W/m^2 (187.77 W told) | -- | gives 187.768 W, the fluid leaves with 187.760 W |

A flat paddle, 6 mm square and 1 thick, on the axis of 100 mm of the
same pipe, turning 6000 times a minute about it in a region 8 mm
across and 10 long; water at 3 m/s; 0.5 mm cells (60563):

| | steady (13 s) | through time, 0.05 s (1514 s) |
|---|---|---|
| torque on the paddle about the axis | -1.031e-4 N m | -1.027e-4 in the mean from 0.012 s on, between -1.05e-4 and -0.997e-4 |
| torque on the tube | 3.90e-6 N m | 1.34e-6 at 0.05 s and rising (1.17e-6 at 0.025 s): not come to its end |
| pressure at the inlet | 1999 Pa | 2107 Pa in the mean from 0.01 s to 0.03 s; from one step to the next it goes about that by 730 Pa (standard deviation), between -126 and 4595 |
| wall units, least, most, mean | 4.9, 59.2, 28.3 | 5.4, 61.7, 28.7 |

So the paddle is held back the same to 0.4%, and the pressure at the
inlet is not to be read from one frame: it jumps from step to step as
the turning cells' faces pass the still ones (the two patches' weights
sum to between 0.94 and 1.20 a face, not 1). What was tried on one
more millisecond from 0.03 s, each against the same run unchanged
(mean 2136 Pa, deviation 688): the flux correction solved to 1e-8
instead of 1e-3, three pressure corrections a step instead of two, no
flux correction at all -- the same mean and deviation to the last
figure shown; the largest Courant number 4 instead of 1 -- mean 1979,
deviation 860. So it is the mesh at the region's rim and not how far
each step is solved. Not looked at: whether a laminar region with a
flow through it does the same (the stirrer of sec 14.44 has no
opening to read a pressure at); a mean over a turn offered in place of
the frame's value.

The run is slow for its cells: steps of 7.5e-6 s where even cells of
0.5 mm would let it take 8.7e-5 s -- the smallest cell is an
eighteenth of an even one's volume (6.8e-12 m^3) -- and the panel says
so (sec 14.12's warning). On 1 mm cells the same study is not to be
run: one cell lies between the region and the pipe's wall, the mesh
fails its check (10 faces skewed past the limit), the patches' weights
go down to 0.14 and the solver stops on a division by zero at its
fourth step. Nothing refuses it before; it is the passage few cells
cross of the open list.

Tests: `OpenFoamCase.filesOfAFlowThroughTime` (heat with the eddies
through time written, where it asked for a refusal; the eddies' fields
across a turning region);
`TestOpenFoamTurbulentHeatedPipe.test_through_time_the_wall_gives_what_it_gives_steady`
(0.2 s; the wall's heat is what the fluid leaves with to 0.5%, the
Nusselt number within 3% of Gnielinski's; about 50 s);
`TestOpenFoamStirrer.test_through_time_a_paddle_in_a_turbulent_pipe`
(the first 6 ms only, the torque from 4 ms on between -1.25e-4 and
-1.0e-4; 238 s). Before: neither Python test was run against the old
code; by reading it both fail there (the case is refused), and the C++
test's new lines too. After: Fluid_tests_run 90, the three turbulent
heated pipe tests and the paddle test pass.

### 14.53 A turning region's rim a cell from a wall: refused through time (2026-12-04)

Through time the cells in a turning region slide past the still ones
at its rim (sec 14.44). The paddle in a pipe of sec 14.52 showed what
happens when the still side has no room.

Measured, that study on 0.5 mm cells, the pipe's wall 5 mm from the
axis and the paddle's corners 3.04 mm:

| region's radius | between the rim and the wall | mesh check | the two patches' weights, least | the run |
|---|---|---|---|---|
| 4 mm | 2 cells | passes | 0.94 | runs (sec 14.52) |
| 4.5 mm | 1 cell | fails (skew faces) | 0.15 | the solver stops at step 18, a division by zero |
| 3.5 mm (a cell from the paddle's corners) | 3 cells | passes | 0.92 | runs |

and on 1 mm cells with the 4 mm region (1 cell either side): fails its
check, weights 0.14, stops at step 4. As a steady flow, whose cells
stand, the 4.5 mm region on 0.5 mm cells runs and settles.

So it is the room outside the rim that counts, not inside. The case
writer now refuses a study through time where a face of the fluid's
space lies outside a region's rim by less than 1.75 cells, between the
region's two ends: "less than two cells lie between a turning region's
rim and a wall about it (0.5 mm, the cells 0.5 mm): through time the
turning cells cannot slide past the still ones there. Use smaller
cells, or a region that ends further from the wall: <region>". Before
any mesh is made. The faces are looked at a cell apart; the eighth of
the two cells is slack for a round wall's flat pieces, which cut
inside its radius. Between 1 and 2 cells nothing was run.

Not looked at: a wall just past a region's flat end; a region's rim
near an opening.

Tests: `OpenFoamCase.aSpaceStirredByATurningRegion` (a rim one cell
from the duct's walls refused through time and taken steady; the
test's region is 3 mm now, where 4 mm was a cell from the walls);
`TestOpenFoamStirrer.test_through_time_a_rim_a_cell_from_the_tank_is_refused`.
Before: by the measurement above such a study ran into the solver's
stop; the two tests were not run against the old code.

### 14.54 Heat through solid parts: the solver tried by hand (2026-12-04)

F3's second half (sec 6): heat conducted through solid parts and
passed to the fluid at their faces. Before anything is built, OpenFOAM's
solver for it, `chtMultiRegionSimpleFoam`, was run by hand in the
build the backend uses (v2412, our own), on two cases with closed
forms. The cases are in `~/.cache/fluid/f31` (scratch, not kept in the
repo).

- **Two slabs, no fluid.** 10 mm of 10 W/(m K) against 20 mm of
  1 W/(m K), 400 K on one outer face and 300 K on the other; 30 cells
  across. The face between them: 395.2380952 K; the closed form (the
  two resistances in a row) 395.2380952 K.
- **A liquid flowing under a slab.** A channel 10 mm high and 200 mm
  long, its floor held at 320 K; on it a slab 10 mm thick of
  10 W/(m K), its top held at 300 K; the liquid of the heated pipe of
  sec 14.27 (1000 kg/m^3, 0.01 Pa s, 4000 J/(kg K), 40 W/(m K)) coming
  in at 300 K. Once the temperature has its shape the flow is along
  the lines of even temperature, so the heat goes straight across as
  through two slabs: the face between at 316 K, the slope 400 K/m in
  the liquid and 1600 K/m in the slab. Measured at 5 mm/s, 150 mm in:
  315.9907 K (315.9992 at the end), 400.9 and 1599.1 K/m. At 50 mm/s
  the temperature has not its shape by the channel's end (309.4 K
  there), which is the flow's doing and no fault.

What the solver asked for that the cases of the other solvers do not
have:

- the mesh split in regions, one for the fluid and one for each solid
  (`topoSet` cell zones here, then `splitMeshRegions -cellZones
  -overwrite`); files of each region in `constant/<region>`,
  `system/<region>` and `0/<region>`; `constant/regionProperties`;
- the fluid by a thermo of its own kind: `heRhoThermo`, `rhoConst`,
  `hConst`, transport `const` with the viscosity and the Prandtl
  number; its fields `U`, `p_rgh`, `p`, `T`; a `constant/g` even with
  no gravity;
- a solid by `heSolidThermo` with `constIso` (the conductivity),
  `hConst`, `rhoConst`; its fields `T` and, in this version, a `p`
  it does nothing with;
- at the faces between regions
  `compressible::turbulentTemperatureCoupledBaffleMixed`, with
  `kappaMethod fluidThermo` on the fluid's side and `solidThermo` on
  the solid's.

Both cases ran in seconds and settled to residuals under 1e-10.

- **The heated pipe of sec 14.27 with its tube as cells.** The case
  the backend writes for that pipe (0.5 mm cells, the liquid at
  0.1 m/s, a Reynolds number of 100) changed by hand: the background
  mesh out to the tube's outer face (7 mm), that face and the tube's
  two ends the mesher's walls, the tube's inner face (the heated
  wall's own surface file) a face zone with a cell zone found from a
  point in the tube (`cellZoneInside insidePoint`), the rest of the
  cells named a zone by `topoSet`, then split. 239799 cells, the mesh
  check passed, the volume 3.0737e-5 m^3 where the cylinder has
  3.0788e-5. The tube of 4000 W/(m K), so that its inner face is at
  its outer face's 310 K to 0.02 K; 1500 steps on 8 processes
  (`decomposePar -allRegions`), 126 s, residuals under 1e-10.

| | the backend's run, the inner face held at 310 K | by hand, the outer face held, the tube conducting |
|---|---|---|
| heat into the liquid | 307.368 W | 307.448 W (and 307.448 W in at the outer face) |
| the liquid leaves at | 309.597 K | 309.592 K |

  So the liquid's side is the same to 0.03% with this solver and its
  thermo as with the flow solver and the temperature carried after it
  (sec 14.27).

What the mesh asked for: every cell in a zone before the split (a
cell in none goes to a region with a made-up name; this version's
`splitMeshRegions` has no option to name it); the faces between come
out as `fluid_to_tube` and `tube_to_fluid`; the outer boundary has to
be the fluid's space and the solids together, not the fluid's space
as the model has it today.

Not tried yet: eddies modelled; through time (`chtMultiRegionFoam`);
warm fluid rising with it; a solid of a real metal's conductivity
against a closed form with a flow (the slab above is the only one);
two solids touching.

### 14.55 Heat through a solid part, step 1: a steady flow in layers (2026-12-04)

F3's second half begins: a wall of the study that conducts heat, the
fluid's temperature at the faces it touches found with the part's.

- **The study.** `Fluid::SolidPart` (`FluidPlayback.addSolidPart(study,
  part, conductivity)`, the command Solid Part): one of the study's
  walls, and its `Conductivity` (50 W/(m K) as made, about a steel's).
  A `HeatedWall` of the same part is then of the part's faces the fluid
  does not touch -- held at a temperature, or giving the part its heat
  flux -- and its `Heat` in the results is the heat into the part. The
  part's other faces let no heat through.
- **The model.** `Solver::Solid`: the part's faces, closed, cut where
  the fluid's space ends on them (`BRepAlgoAPI_Splitter`), each piece
  marked as the fluid's (-1), a heated wall's, or one that lets no heat
  through; its conductivity. The domain's triangles on the part are a
  patch of their own (`solidPatch`, after the heated walls'). Both are
  of the signature. `buildModel()` has `Solids` (the object, the
  conductivity, the area the fluid touches, the volume) and `Solid` on
  a heated wall that is of one.
- **The case** (`chtMultiRegionSimpleFoam`, as tried in sec 14.54). The
  background mesh covers the fluid's space and the parts. The faces
  the fluid touches a part by are a face zone of the mesher with a
  cell zone found from a point in the part (`cellZoneInside
  insidePoint`, the point found as the fluid's own is, in a background
  cell wholly in the part); the part's other faces are walls of the
  mesh, `solid<r>Out` and the heated walls' `heated<k>`. Then
  `topoSet` names the rest of the cells the zone `fluid`,
  `splitMeshRegions -cellZones -overwrite` makes a region of each, and
  on several processes `decomposePar -allRegions`. The case written
  for the fluid as before becomes the region `fluid`'s: its fields in
  `0/fluid`, its function objects given `region fluid`; each part has
  `constant/solid<r>/thermophysicalProperties`, its schemes and
  solvers, `0/solid<r>/T` and a `p` the solver reads and does nothing
  with. At the faces between, `fluid_to_solid<r>` and
  `solid<r>_to_fluid`, the coupled condition of sec 14.54.
- **The fluid of a density of 1.** The solver's fluid is given a
  density of 1, the kinematic viscosity as its viscosity and the heat a
  volume (density by specific heat) as its heat, with its own Prandtl
  number. The pressure it solves is then the one over the density that
  every other case of the backend has, measured from 0, and the heat
  across a face is in watts as it stands. Measured on the slab of sec
  14.54 against the fluid's true density: the same temperatures and
  the same pressure drop to every figure written.
- **The run is ended by the backend.** This solver does not stop by
  its residuals: with `residualControl` in both regions it ran all its
  1500 steps, the residuals under 1e-10 from long before (measured).
  So the stop file of sec 14.26 is in every such case, and the backend
  puts it there at the first step whose residuals -- the velocity's,
  the pressure's, and the fluid's heat's, which the solver calls h --
  are all under their marks (1e-7, 1e-6, 1e-7). The part's own
  residual is not looked at.
- **Where the tables are.** With regions the solver writes a function
  object's table in `postProcessing/fluid/<name>`, the values at points
  in `postProcessing/<name>/fluid`, the cells' own values in
  `postProcessing/inside/fluid`, and the faces' as before; a part's
  heated wall's in `postProcessing/solid<r>/heated<k>H`. The check of
  the volume the cells fill (sec 14.50) counts the parts'.
- **Refused, by name**: through time; with the eddies modelled or the
  warmth changing the fluid's weight; with a moving wall or a turning
  region; with a force or a torque asked; with no inlet, or cells of
  two sizes (a free stream); a part with no conductivity; the same
  part twice; a part that is no wall of the study; two solid parts
  that touch; a part the fluid touches nothing of; a study that does
  not follow heat.

Measured.

A liquid flowing under a slab (`FluidTests/SolidPart.py`): a channel
200 mm long, the liquid 10 mm high over a floor held at 320 K, a slab
10 mm thick of 10 W/(m K) on it with its top held at 300 K; the liquid
of sec 14.27 (40 W/(m K), a Prandtl number of 1) at 5 mm/s, sliding
along the sides; 0.5 mm cells. Where the temperature has its shape the
heat goes straight across, 400 K/m in the liquid. 36 s.

| 150 mm in, above the floor | closed form | measured |
|---|---|---|
| 2.5 mm | 319 K | 319.016 K |
| 5 mm | 318 K | 318.002 K (318.009 K at 190 mm) |
| 7.5 mm | 317 K | 316.990 K |

The liquid leaves at 318.0001 K. The floor gives 11.79 W and the
slab's top takes 4.24 W, where a slab with the temperature's shape all
along would take 4.8 W.

The heated pipe of sec 14.27 with its tube a solid part of
4000 W/(m K), the tube's outer face held at 310 K, against the same
pipe with the tube's inner face held (the solver of sec 14.27); the
run ended itself at step 768, 82 s:

| | inner face held | the tube conducting |
|---|---|---|
| heat | 307.368 W into the liquid | 307.456 W into the tube |
| the liquid leaves at | 309.597 K | 309.591 K |
| at the four places on the axis | 307.646, 308.244, 308.690, 309.022 K | 307.629, 308.229, 308.677, 309.012 K |

The heat into the tube over what the liquid leaves with, by its flow
and its warming, is 1.020 on this pipe; whether the 2% leaves through
the inlet by conduction (the liquid comes in at a held 300 K, the wall
beside it at 310 K) was not looked into, nor what the same ratio is
with the inner face held.

Not done in this step: the part's temperature read back and shown (the
view and the cut show the fluid only); the heat a part gives the fluid
as a number of the results (the solver's table is written,
`solid<r>H`, and not read); a part's density and specific heat, which
count through time only; a contact resistance; the panel says nothing
of solid parts; a part's conductivity from its material.

Tests: `OpenFoamCase.heatThroughASolidPart` (the case's files and
steps, what is refused); `TestStudy.TestHeat.test_a_solid_part_the_heat_goes_through`
(the model, what the study refuses); `TestOpenFoamSolidPart` (the slab
against its closed form to 0.03 K, the pipe against the held face to
0.3%, the refusals at the case; 120 s). All new: there was no such
study before. After: Fluid_tests_run 91, TestHeat 4, the three pass.

### 14.56 Save Video: the frames as a video from the panel (2026-12-04)

Until now every video of a study in the manual was put together by its
script (pictures saved frame by frame, joined and labelled by ffmpeg);
a user had no way to the same file. The panel now has a `Save Video...`
button under the Play row, enabled when the study has frames to show.
It saves by `freecad.videoexport`, the exporter the Animation's Export
and Assembly's Save Animation use, so the formats are the same: a
video, a GIF, or numbered pictures.

What is saved is the 3D view as the panel has set it up at that moment
-- the faces' colours, the cut, the tracers, the camera, the view's
size -- one picture a frame (`FluidPlayback.videoPlan`):

| the study | what is saved | pictures a second |
|---|---|---|
| a run through time | each frame | as Play shows them: one output interval a picture, between 1 and 60; a flow's fields no slower than 10 |
| a steady run | each kept frame (they are steps, not seconds) | 5 |
| a steady run with `Tracers in the flow` on | the frame shown stays, the tracers go on for six rounds (240 pictures) | 25 |

The button's menu, kept in the preferences (`Mod/Fluid`: `VideoTime`,
`VideoScale`, `VideoBackground`, `VideoScaleUp`, `VideoRate`): `With the time` draws the panel's
time (or step) at the top left of each picture; `With the colours'
scale` draws the scale's two ends and its ramp at the bottom left when
the panel shows a scale; `Background`: as in the view, white, or black;
`Size`: as the view, or twice the view each way (the same picture in
four times the pixels; the view's own picture export draws points
twice as large for it -- a tracer of 4 pixels measured 16 in a picture
twice the view when the panel doubled it too, so the panel does not); `Frames a second`: as Play shows them, or 25, 10 or
5 -- Play goes at the run's own time, so a run of thousandths of a
second is over at once, and a video of it wants fewer (the tracers of
a steady flow keep their 25).
The slider goes back to the frame it showed when the saving ends or is
cancelled.

A video has one speed throughout; nothing is repeated to slow a part.

Tried on the slab of sec 14.55 through `panel.exportVideo(path)`, which
is the button without its file dialog: 18 frames at 5 a second with the
faces' temperature (688 x 698, the view's size, steps 50 to 809 drawn
in, the first and the last picture differing as the run settles), 240
pictures of tracers at 25 a second over the cut, and the same as a GIF.

Not done: a size of another shape than the view's; a part of the frames only; the
panel's chart beside the view; several runs in one picture (the
manual's stacked comparisons); what a path-traced view takes (the
exporter is handed the view's renderer as the Animation's export hands
it, not tried here).

Found recording the manual's videos (2026-12-04), both left as they
are: tracers lying on a cut in the colours of the speed wear the cut's
own colours and do not show (the cavity and the free stream are filmed
with the cut unticked after the clicks); and of sixteen clicks in a
column before the free stream's ball four let tracers go, the others
none -- not looked into.

The label keeps its length through a video (`FluidPlayback.videoLabels`,
asked for by the user 2026-12-04): every time is written with the same
decimals, as many as tell the frames apart, every step of the solver in
one form (two figures of the smallest, or powers of ten under 1e-4),
and the box behind is as wide as the longest label with the text at its
left. The whole part of the time still grows a digit at 10 s and 100 s.

Tests: `TestPlayback.TestVideoPlan` (4: the table above; a rate
chosen, which failed before `rate` was taken, a TypeError; the labels'
length, which failed before `videoLabels` was there, an AttributeError). The button
itself and the pictures' labels have no test of their own: tried by
hand in the GUI run above. Before: no such names. After: TestPlayback
57 pass.

### 14.57 OpenFOAM on Windows: ESI's own build (2026-12-05)

Asked by the user (2026-12-05: "yes try esi build"), after the MSVC
route was looked at: OpenFOAM's build system does not take MSVC; the
one MSVC build found is an unofficial port of v2606
(github.com/WHUT666/OpenFOAM-v2606-Windows: the whole tree copied and
changed in place, CMake made from wmake's files, two stars, no release;
its README names simpleFoam, pimpleFoam and snappyHexMesh as run, none
of the buoyant or conjugate solvers). ESI ships a Windows build of its
own, cross-compiled with MinGW, which is what this backend now drives.

What the installer holds, read from it (OpenFOAM-v2606-windows-mingw.exe
of 2026-07-31, 203 MB, listed with 7-Zip, not run): an NSIS installer
of a 194 MB msys64.7z (1.13 GB, 30357 files), MS-MPI 10's own setup,
and the .bat files. Its README: the v2512 code with fixes, built on
openSUSE with the MinGW cross-compiler; no compiling of OpenFOAM or of
dynamic code (this backend writes no coded conditions, so none is
needed). Inside msys64: `usr/bin/bash.exe` with ldd, stat, awk and
cygpath, and `home/ofuser/OpenFOAM/OpenFOAM-v2606/` with `etc/bashrc`
(its `etc/prefs.sh` sets WM_COMPILER=Mingw, WM_MPLIB=msmpi-10.0) and in
`platforms/win64MingwDPInt32Opt/bin` every program the backend runs:
blockMesh, snappyHexMesh, checkMesh, topoSet, createPatch,
splitMeshRegions, setFields, decomposePar, simpleFoam, pimpleFoam,
interFoam, buoyantBoussinesqSimpleFoam, buoyantBoussinesqPimpleFoam,
chtMultiRegionSimpleFoam. Its shortcut script names a user's install
`%APPDATA%\Keysight-OpenCFD\OpenFOAM\v2606`, and its MSYS2 .bat runs
with HOME=/home/ofuser, USER=ofuser. (Corrected 2026-12-07: run for real,
through the workbench's own dialog on g1pro, the installer --
"Keysight-OpenFOAM-v2606 Setup", 1.2 GB installed, no elevation asked, no
MS-MPI page -- puts it by default in `%APPDATA%\Keysight\OpenFOAM\v2606`, with
uninstall.exe in that folder, no uninstall entry in the registry, and a
desktop shortcut OpenFOAM-v2606-MSYS2-Terminal.lnk. Its libPstream.dll is
libPstream.dll-msmpi, 178688 bytes; libPstream.dll-dummy is 37888 bytes.
The search looked only under Keysight-OpenCFD, so an install in the
default folder was "not found"; it now looks in both, below.)

So the backend keeps its way of running OpenFOAM -- bash commands that
source etc/bashrc -- and on Windows runs them by that MSYS2 bash:
- `OpenFoamInstall::shell`, the bash of an install: on Windows the
  `msys64\usr\bin\bash.exe` in the folder it was installed to, found
  above the place given (`shellOf()`); empty elsewhere, the bash on PATH.
- The commands' paths in MSYS2's form, C: as /c (`shellPath()`).
- The environment: Windows' own variables, MSYS2's tools, MS-MPI's
  folder (MSMPI_BIN) when there is one, HOME and USER as ESI's .bat sets
  them (`windowsEnvironment()`); a run stopped by `taskkill /T /F` on
  the bash, which ends what it started.
- Where it looks: the preference, FLUID_OPENFOAM_PATH, then
  `%APPDATA%\Keysight\OpenFOAM\v*` (the installer's default, measured)
  and `%APPDATA%\Keysight-OpenCFD\OpenFOAM\v*` (as its shortcut script
  names it), each the newest first, and the same two under Program Files
  (an administrator's install, there by guess, not seen)
  (`OpenFoamBackend::esiPlaces()`). A place
  may be that folder, the OpenFOAM inside its msys64, or its etc/bashrc.
  The environment's own PATH is not looked in: there is no bash in it.
- Parallel only when `mpiexec` is there (MS-MPI is installed apart and
  as administrator); run as `mpiexec -n N` (`CaseOptions::launcher`).
- The viscous check of sec 14.2 runs on it as on any install found.
- Download OpenFOAM, on Windows: one button, Download and Install. The
  user asked for it to be intuitive (2026-12-05: "g1pro then. but make
  sure the installation is intuitive for user"); notes set the bounds
  for a download that is then started (2026-12-05), and these are them:
  - Pinned: ESI's versioned link,
    dl.openfoam.com/source/v2606/OpenFOAM-v2606-windows-mingw.exe, never
    "latest". It sends on through sourceforge.net to a mirror (seen
    2026-12-05: dl.openfoam.com -> sourceforge.net/projects/... ->
    downloads.sourceforge.net -> twds.dl.sourceforge.net). Every
    redirect is checked (`hostAllowed()`): https, and dl.openfoam.com,
    sourceforge.net or a subdomain of either; any other stops the
    download and nothing is started.
  - Checked before it runs (`checkInstaller()`): 203083004 bytes and the
    sha256 the source carries; a file that is not it is removed.
  - Told first: the dialog names the file, its size, where it comes from,
    that it is ESI's installer and not ours, what it installs (OpenFOAM
    v2606 with its own MSYS2) and that with administrator rights it also
    installs MS-MPI; pressing the button is the agreement. The download
    shows its progress and can be cancelled, which leaves nothing.
  - Run as it is (`installerCommand()`): no switches, so its own pages
    show and the user steps through them; started detached, as the user,
    never elevated by us -- closing the dialog or the program leaves it
    open. A timer sees its process end (`processAlive()`), and the
    program then looks for OpenFOAM by itself. If Windows refuses to
    start it (an installer that asks for administrator rights would be
    refused this way), the dialog says where the file is, to open by
    hand, and offers Look Again.
  - Kept in `<user data>/Fluid/downloads/` while needed, a checked file
    there is used again rather than fetched again, and it is removed
    once OpenFOAM is found.
  macOS is still not offered.

Tests: `OpenFoamCase.filesOfASteadyFlow` (the launcher, mpiexec -n 4);
`TestDownload`: `test_windows_is_esi_installer` (the offer on Windows and
macOS, the platform faked; the dialog's words),
`test_installer_hosts`, `test_installer_checked_before_it_runs`,
`test_installer_runs_as_itself`, `test_installer_watched_until_it_closes`,
`test_installer_kept_until_found`, `test_download_agent_is_curl_style`.
None of them fetches or starts anything. Before: 4 of 11 pass (the seven
new error); after: 11 of 11.

The dialog itself was driven on Linux under Xvfb with Windows faked
(2026-12-05; a scratch profile, `sleep 3` in place of the installer):
- The first fetch stopped at sourceforge.net with HTTP 403: Qt 6 sends no
  User-Agent, and SourceForge refuses a request without one (curl, which
  names itself, was let through). The download now sends one fixed,
  generic curl-style agent, `WINDOWS_AGENT` = curl/8.5.0 -- curl's default
  here, the agent measured through the whole chain; the user's choice
  (2026-12-05) over the program's name and version, which the first
  version sent. No other agent string was tried.
- Then: five redirects, all to allowed hosts (sourceforge.net three
  times, downloads.sourceforge.net, twds.dl.sourceforge.net), 203083004
  bytes in 16 s, size and sum matched, the stand-in started, its end seen,
  the look made (not found, as on Linux it must be), the buttons Look
  Again and Start the Installer Again offered, no .part left.
- Pressed again with the file kept: "already here and checked", no
  fetch, started again.

`TestStudy.TestBackends.test_openfoam_is_listed_first`: on Windows the
not-found reason now names OpenFoamPath and Keysight-OpenCFD, where it
named WSL (and since 2026-12-07 Keysight\OpenFOAM as well; the C++ test
`OpenFoamBackend.esiPlacesFindsBothLayoutsNewestFirst` lays both out
under stand-in roots on any platform). On Linux, with this change built (2026-12-05):
Fluid_tests_run 91 of 91; the Fluid Python suite without TestSplish (40
of its 46 classes, no SPlisHSPlasH run beside another session's) Ran 184
OK, one skip by environment ("no OpenFOAM with the fault is named on this
machine") -- nothing moved on Linux.

NOT run on Windows: nothing of this has run there yet -- that the bashrc
sources in MSYS2 from another folder, that the solvers take the case's
folder, the stop, the check, the cases, the installer started and waited
for (if it hands itself on to another process and ends, the dialog looks
too early and says to start it again). The first runs of the Fluid
suite on a test box use the payload alone (msys64.7z unpacked into a
folder, nothing outside it), so their result does not hang on an
installer run; the button is tried by the user or on their say.
The Fluid test classes skip with "no OpenFOAM on this machine" until it
is installed; then they run against v2606, where Linux runs v2412.

### 14.58 No OpenFOAM on macOS in this release (2026-12-05)

Ruled by the user (2026-12-05): this release offers no OpenFOAM on macOS.
The one ready build read (gerlero's openfoam-app, from its source on
GitHub: a disk image whose etc/bashrc mounts it and sources OpenFOAM's
own, Open MPI inside, built with Clang) needs Apple silicon and macOS 15,
where this release's lowest are macOS 13.3 on Apple silicon and 12 on
Intel, and the Mac this work is tested on runs 13.4: it could be neither
tested here nor run on the lowest systems the release supports.

So, as Windows was before sec 14.57 with WSL, the backend looks for
nothing on macOS and says why in one sentence: "OpenFOAM is not
supported on macOS in this release, so the studies that need it run on
Linux and Windows only." (`search()` in OpenFoamBackend.cpp, under
`__APPLE__`; the download dialog's `supported()` in FluidOpenFoam.py says
the same.) `checkOpenFoam()`, the viscous check of a folder handed to it,
is left as it is; SPlisHSPlasH studies are not touched.

Tests: `TestDownload.test_windows_is_esi_installer` (macOS faked: the
sentence, and one sentence only) -- before 10 of 11, after 11 of 11;
`TestStudy.TestBackends.test_openfoam_is_listed_first` expects the
sentence as the reason on macOS. The `__APPLE__` branch is compiled on
macOS only: not built on this box; the Mac's build of this branch is its
test.

### 14.59 ESI's Windows build without Microsoft MPI: refused, and why said (2026-12-06)

Measured on Windows (g1pro, 2026-12-06, the unpacked v2606, no MS-MPI on
the box): the `libPstream.dll` ESI ships in
`platforms\win64MingwDPInt32Opt\bin` is byte for byte its
`libPstream.dll-msmpi` and imports `msmpi.dll`; `libPstream.dll-dummy`,
shipped beside it, imports no MPI. With it as shipped, the backend said
OpenFOAM v2606 was available, the viscous check could run nothing and so
passed it, and the first study failed at once in blockMesh with
"error while loading shared libraries: libwinpthread-1.dll" -- a DLL that is
there; MSYS2 names the wrong one. With the dummy copied over it, every
OpenFOAM test ran. Nothing in the installer's text files or ESI's scripts
does that copy (ESI's `bin/tools/createMingwRuntime` keeps both "for manual
replacement if needed"); the installer's own NSIS script could not be read
(7-Zip 26.06 lists none). MS-MPI needs administrator rights to install, so
a user who installs without them is in this case.

Now:
- `OpenFoamBackend::mpiMissing(bin, folders)`: the programs in bin cannot
  start when their `libPstream.dll` names `msmpi.dll` (its import, in
  ASCII in the file), is not the same bytes as the `libPstream.dll-dummy`
  beside it, and no `msmpi.dll` is in bin or in the folders given.
  `mpiMissingAt(place)` finds the OpenFOAM's `platforms/*/bin` from a
  folder, its etc/bashrc or the MSYS2 tree of ESI's build, and gives the
  folders Windows loads from besides the program's own:
  `%SystemRoot%\System32` and `%SystemRoot%` (where MS-MPI puts
  `msmpi.dll`). The user's PATH is not looked in: the programs run under
  MSYS2's PATH, not the user's. Files only; nothing is run.
- The search refuses such an install before running anything: "The
  OpenFOAM at <folder> is not used: it was built for Microsoft MPI, which
  is not installed on this computer, so none of its programs can start.
  Installing Microsoft MPI (it needs administrator rights) mends that; for
  runs on one processor, the stand-in library that OpenFOAM ships beside
  it does too: copy libPstream.dll-dummy over libPstream.dll in <bin>."
  The places looked in follow; with an install found and refused, the
  preference is offered for another one only: "If another OpenFOAM is
  installed elsewhere, set the preference Mod/Fluid/OpenFoamPath to ..."
  (where nothing was found it still reads "Set the preference ...").
  The backend changes no file in ESI's folder.
- The viscous check (`viscousFault()`): a step whose log says "error while
  loading shared libraries" is a refusal, "its programs do not start
  (<that line>)", and is not kept as a verdict; a program that is not there
  at all is still "could not be run", not refused. `checkOpenFoam()` (the
  check of a folder) says the Microsoft MPI reason first.
- The download dialog, looking again after the installer, shows that
  reason as it is, without "press Start the Installer Again", which would
  not mend it (`FluidOpenFoam.lookedText()`).

Tests (files only, no solver): `TestBackends.test_an_openfoam_built_for_ms_mpi_is_refused`
(a folder laid out as ESI's: refused by the check and by the search
through FLUID_OPENFOAM_PATH; not refused with msmpi.dll beside the
programs, with the dummy copied over, or with a library that does not ask
for msmpi.dll), `test_programs_that_do_not_load_are_refused` (a blockMesh
that prints the loader's words and exits 127; skipped on Windows, bash
stand-ins), `TestDownload.test_mpi_reason_shown_as_it_is`. Before: 15 of
18 in those two classes (the three new fail); after: 18 of 18, one skip
by environment. Whether the workbench should offer to do the copy itself
is the user's to decide; it is not built.

### 14.60 Installing our OpenFOAM by hand: mamba, strict priority and miniforge's own settings (2026-12-06)

The v2606 build of our feedstock would not install under
`--channel-priority strict` ("openfoam =2606 h7ecdde7_100 is not
installable because it conflicts with any installable versions previously
reported"). Chased by dry runs only (`create --dry-run`, mamba 2.5.0 and
conda 26.5.3 of this box's miniforge; the channels reached through an
ssh SOCKS proxy, as this box cannot reach anaconda.org directly):

- It is not v2606's doing. The published v2412 build fails the same way:
  `mamba create -c realthunder -c conda-forge --override-channels
  --strict-channel-priority 'openfoam=2412=*_100'`.
- It is not a dependency. Of the 77 packages the solve installs, the only
  name the realthunder channel also has is `openfoam`; a package only
  realthunder has (splishsplash) installs from it under the same settings.
- It is not strict priority as such. mamba with `--no-rc`, strict, takes
  ours (v2412 pinned or not, and v2606 from a local channel); so does
  conda under strict with the machine's settings.
- It is miniforge's own settings file in its root folder,
  `~/miniforge3/.condarc` (as miniforge installs it: `channels:
  conda-forge` and `mirrored_channels` for conda-forge). Read from there,
  alone (`--rc-file`), it makes the solve fail; a byte-identical copy
  read from another folder does not, nor does the user's `~/.condarc`.
  With it, mamba puts conda-forge ahead of a realthunder named first, and
  strict priority then leaves our `openfoam` out. Why the file's folder
  matters inside mamba is not traced.
- Unpinned it is worse: `mamba create -c realthunder -c conda-forge
  --strict-channel-priority openfoam=2412` solves -- with conda-forge's
  `openfoam-2412-h946d6a9_1`, the build that computes viscous flow
  wrongly (sec 14.2), though realthunder was named first.

What installs ours, on this box: `conda create ... -c realthunder -c
conda-forge --override-channels 'openfoam=2412=*_100'` (strict or not),
or mamba or micromamba with `--channel-priority flexible`, the build
always pinned to `*_100`. The workbench's Download OpenFOAM is not
affected: it pins the build and says flexible to mamba and micromamba
(`FluidOpenFoam.priorityFlag()`).

A machine that got conda-forge's build by such a hand command is not
given wrong results: the backend's check refuses it, and the workbench
says, before where it looked:

"The OpenFOAM at <folder> is not used: it computes viscous flow wrongly --
the same flow along a duct loses 23.7% more pressure laid along x than
along y, as conda-forge's build of v2412 does; a mended build is what
Download OpenFOAM installs."

(The sentence of `OpenFoamBackend::viscousFault()`; 23.7% is the figure
measured on `openfoam-2412-h946d6a9_1`, 0.169510023 along against
0.137072008 across.)

### 14.61 OpenFOAM v2606: our build measured against our v2412 (2026-12-06)

The build: `openfoam-2606-h7ecdde7_100` for linux-64, from our feedstock
(Thundereal/openfoam-feedstock; the recipe of v2412 moved to v2606, its
licence file now `LICENSE.md`), built by CI run 47552399398 with uploads
off -- by its log nothing was uploaded -- and kept as the file itself
(sha256 `2883908765f9b1af581c04f1e82933512acf401efdd8ebad775757977a6d5469`,
137334977 bytes). Installed into a folder of its own from a local
channel and conda-forge: 77 packages, the same builds as the v2412
install (`~/.cache/fluid/env-openfoam2`) for every one the solvers use --
mpich 4.3.2 `h79b1c89_101`, scotch and ptscotch 7.0.6, PETSc 3.23.5,
hypre 2.32.0, kahip, metis, parmetis, zoltan, fftw, MUMPS, ScaLAPACK,
UCX; newer builds only of curl, ssh, Kerberos, YAML, compression and
systemd libraries.

The workbench: the build of fluid-windows-2 at 86264a3407, whose fluid
code is main's at eb0d304a73 but for one test's macOS branch. Each run
in a profile of its own, serially, nothing else solving on the machine.

- **The tests.** The 16 TestOpenFoam classes on v2606: 56 of 56 pass,
  none skipped (1308 s).
- **The viscous check** (sec 14.2), measured anew on each: 0.137071999
  along and 0.137071999 across, on v2606 as on v2412. (conda-forge's
  v2412: 0.169510023 along, 0.137072008 across.)
- **Every figure the tests compare.** The same 16 classes run again on
  each version with the test case's comparisons -- `assertAlmostEqual`,
  `assertLess`, `assertGreater` and their equal forms -- wrapped to write
  both operands down before comparing; the checks themselves unchanged.
  Both runs pass, 56 of 56, and write 466 pairs in the same order:

| | Figures |
|---|---|
| Identical to the nine digits written | 445 |
| Moved by less than 0.002% | 18 |
| Moved by 0.443%: the force across a straight pipe, which must be under 1e-4 of its drag (2.65e-6 N) -- 2.768e-10 N on v2412, 2.781e-10 N on v2606, round-off on a zero | 1 |
| Moved by more than 1%: the dam break's cancel test's frames seen when it stopped waiting (3, 4; it asks 3 or more) and seconds to stop (0.162, 0.181; it asks under 20) -- the machine's timing, not the solver's | 2 |

  Among them the pipe against Hagen-Poiseuille (1.00221294, 1.00221293),
  Ghia's cavity, Armaly's step, Dennis and Chang's cylinder (1.0065 both),
  Schiller and Naumann's sphere, Couette, the heated pipe and square, the
  chimney, the stirrer's torques. The 16 classes took 1260 s on v2412
  and 1259 s on v2606.
- **A cylinder at Reynolds 100 in a wide channel**, 160 mm high, 80 mm of
  it before the cylinder and 110 mm behind, 1 mm cells, 160 s of flow
  (the script of sec 14.14's table, run on each version alike):

| | v2412 | v2606 |
|---|---|---|
| Drag coefficient, mean (its waver) | 1.417159 (0.03019) | 1.417161 (0.03020) |
| Lift coefficient, most each way | +0.405878, -0.410303 | +0.405768, -0.410316 |
| The lift's period, 10 periods | 5.951596 s | 5.951590 s |
| Strouhal number, lift / the fluid behind | 0.1680222 / 0.1680232 | 0.1680223 / 0.1680233 |
| Took | 306 s | 308 s |

  This is not quite sec 14.14's long channel, which has 150 mm behind
  the cylinder (sec 14.12; its fluid 1.1016e-4 m^3, this one's
  9.096e-5): one script, one channel, the two versions -- like for like,
  but not the figures of sec 14.14's table.
- **Sec 14.14's long channel itself** (150 mm behind, the rest as
  above), on each version, beside the run behind sec 14.14's table (v2412
  on the workbench of 2026-11-28):

| | v2412, sec 14.14's run | v2412, now | v2606 |
|---|---|---|---|
| Drag coefficient, mean (its waver) | 1.421565 (0.02962) | 1.421564 (0.02958) | 1.421561 (0.02954) |
| Lift coefficient, most each way | +0.409295, -0.412255 | +0.409273, -0.412210 | +0.409326, -0.412326 |
| The lift's period, 10 periods | 5.952779 s | 5.952787 s | 5.952802 s |
| Strouhal number, lift / the fluid behind | 0.1679888 / 0.1679866 | 0.1679885 / 0.1679862 | 0.1679881 / 0.1679859 |
| Took | 303 s | 353 s | 333 s |

  The workbench of today gives sec 14.14's figures again on v2412 -- the
  drag to 3e-7, the lift to 0.011%, the Strouhal number to 2e-6 -- not
  to the last digit: the workbench's changes since (not traced to one)
  move the run in its sixth figure, no more. v2606 differs from either
  by 0.03% at most (the lift). The times are the machine's: other
  sessions' builds ran beside these two runs.

So v2606, as we build it, computes what v2412 does: no figure of the
solver moves by 0.5%. Whether it is published to the realthunder channel,
and the download moved to it, is the user's to decide.

### 14.62 Download OpenFOAM installs v2606 (2026-12-06)

The user approved publishing our v2606 build to the realthunder channel
(sec 14.61 for what it was measured to do), and Download OpenFOAM on
Linux now takes it: `FluidOpenFoam.PACKAGE` is `openfoam=2606=*_100`,
still pinned to our build number, still from realthunder with what it
runs on from conda-forge. The dialog says so: "The download takes
OpenFOAM v2606, built by us from conda-forge's recipe with its viscous
flow put right, about 260 MB to fetch and 1.1 GB on disk". Those are the
figures of v2606 installed from the channel: its 77 packages are 259.6 MB
fetched and the folder 1.10 GB (the v2412 install's: 253.6 MB and 1.07
GB). An
install made by the download before keeps its v2412: the backend still
takes it, and nothing moves it.

Tests: `TestDownload.test_script_with_a_tool_already_here` (the install
command names `openfoam=2606=*_100`, with mamba and with conda) and
`test_folder_is_the_workbench_own` (the text names v2606 and the two
sizes). Before: 10 of 12 in TestDownload; after: 12 of 12.

### 14.63 ESI's Windows build without Microsoft MPI: the stand-in copied on the user's word (2026-12-06)

Sec 14.59 left it to the user whether the workbench should copy ESI's
stand-in library itself; the user ruled it should ("add the button"). So
for this one file, on the user's press, the workbench now changes a file
inside ESI's install; nothing else there is touched, and never without
the press.

- **When it is offered.** The Download OpenFOAM dialog on Windows, when
  the search's reason is the Microsoft MPI refusal and the stand-in is
  there: at once when the dialog opens (an install made before), or when
  the dialog looks again after the installer. The reason is shown whole,
  with a button **Use OpenFOAM on One Processor...**. The folder comes
  from the reason itself (`FluidOpenFoam.standInFolder()`: the text after
  "copy libPstream.dll-dummy over libPstream.dll in ", to the end of its
  sentence; a folder whose name holds ". " is found too, as each sentence
  end is tried until a folder with the stand-in is).
- **The question first.** "OpenFOAM's programs in <folder> cannot start:
  they are built for Microsoft MPI, which is not installed on this
  computer. ... This copies libPstream.dll-dummy over libPstream.dll in
  that folder. The libPstream.dll there now is kept beside it as <kept>.
  Studies then run on one processor. To undo it, copy <kept> over
  libPstream.dll in that folder, or install Microsoft MPI and do the
  same." No is the default; No changes nothing. <kept> is the file that
  will hold the library in use (below).
- **The copy** (`FluidOpenFoam.useStandIn()`, where to keep the library
  from `standInPlan()`): the libPstream.dll in use is kept first, and no
  kept file is ever overwritten. ESI ships libPstream.dll-msmpi identical
  to the library as installed (sec 14.59), so there it is the kept copy
  already and nothing new is written; with no -msmpi, one is made. An
  -msmpi that is NOT the library in use (changed by hand) is left alone,
  and the library is kept as libPstream.dll-before-one-processor; if
  that name is taken by yet another library, nothing is copied and the
  dialog says so before asking anything. A second press (the stand-in
  already in place) writes nothing new. Then the stand-in is copied over
  libPstream.dll. A folder that cannot be written (an install under
  Program Files without administrator rights) changes nothing and says
  so, with the way to do it by hand. Then the dialog looks again; the
  backend's check passes the stand-in (sec 14.59) and the install is
  found.

Tests (files only, no solver; Linux):
`TestDownload.test_stand_in_copied_on_the_users_word` -- the folder from
the check's reason and from the search's (in a folder named with ". "),
the question's words, the copy with ESI's library kept, the check passing
after, a second press keeping ESI's copy, ESI's own -msmpi kept as it is,
an -msmpi that differs (the library kept as
libPstream.dll-before-one-processor, which the undo names) and that name
taken too (nothing copied), no stand-in and a read-only folder each
changing nothing. Before: 12 of 13 in TestDownload; after: 13 of 13. The
case of an -msmpi that differs was found by g1pro's Windows leg (22 of
22 otherwise, on folders laid out as ESI's). The dialog itself was driven once
headless on Linux with Windows mocked (button at open, the question
asked first, No changing nothing, Yes copying, no button without the
refusal); on Windows it is for the Windows leg.

### 14.64 OpenFOAM on 64 bit ARM Linux (2026-12-06)

The user asked for it ("1, yes", publish OpenFOAM for linux-aarch64).
conda-forge builds OpenFOAM for x86_64 only; every dependency our recipe
pins exists for linux-aarch64 at the same versions (a dry run against
conda-forge: fftw, hypre, kahip, scotch and ptscotch, metis, parmetis,
mpich, PETSc, zoltan, mpfr).

- **The recipe** (Thundereal/openfoam-feedstock) named the x86_64
  architecture twice: build.sh appended conda's flags to
  wmake/rules/linux64Gcc, and the activation script set WM_ARCH=linux64
  and WM_OPTIONS=linux64GccDPInt32Opt. build.sh now uses the rules of
  ${WM_ARCH}${WM_COMPILER} as OpenFOAM's etc/bashrc sets them, and writes
  the activation with the build's own WM_ARCH; on x86_64 the installed
  activation is byte-identical to before. A linux_aarch64 leg builds on
  GitHub's own ARM runners (ubuntu-24.04-arm), natively.
- **The build** (a build-only run, nothing uploaded; CI run 47636357649):
  1 h 29 min on the ARM runner. The recipe's test ran there natively:
  the pitzDaily tutorial, and the viscous check of sec 14.2 serial and on
  2 processors -- "pressure lost over 50 mm, along x 0.137072, along y
  0.137072, along z 0.137072", the three the same, as on x86_64.
  `openfoam-2606-heb96e40_100` (linux-aarch64), its activation naming
  linuxARM64.
- **Published** (CI run 47652870133 on the feedstock's main, the user's
  word): `openfoam-2606-heb96e40_100` for linux-aarch64 on the realthunder
  channel, 142005051 bytes, its depends the build-only run's. The x86_64
  leg built again and was not uploaded -- "Distribution ...
  openfoam-2606-h7ecdde7_100.conda already exists for realthunder" -- so
  the x86_64 package on the channel is the one sec 14.62 measured. From
  the channel, an install on ARM is 91 packages and 310 MB to fetch (77 and
  260 MB on x86_64: conda-forge's kahip for ARM is a Python build, and
  brings Python). Its size on disk was not measured here at first, so the
  dialog said on ARM "about 310 MB to fetch" and no more; then measured on
  an NVIDIA Jetson (L4T R39, Ubuntu 24.04, glibc 2.39, 2026-12-07): the
  install from the channel, 90 packages, a 1.41 GB folder (counted in
  bytes as the x86_64 1.10 GB was), so the dialog says "about 310 MB to
  fetch and 1.4 GB on disk".
- **glibc.** The ARM package's own list of what it needs has no __glibc
  entry (the x86_64 one has __glibc >=2.17); what its programs and
  libraries ask of the C library, read from each of them, is GLIBC_2.17
  at most -- so it runs on NVIDIA's JetPack 5 (Ubuntu 20.04, glibc 2.31)
  and 6 (22.04, 2.35).
- **The workbench.** `FluidOpenFoam.supported()` takes a Linux machine
  that `condaSubdir()` names: linux-64 for x86_64 (or AMD64), and
  linux-aarch64 for aarch64 (or arm64); any other says "The OpenFOAM
  download is for 64 bit Intel, AMD and ARM processors only." When
  micromamba is fetched, it is the one for the machine
  (micromamba-linux-aarch64 and its published sum on ARM). The dialog's
  sizes are the machine's: "about 260 MB to fetch and 1.1 GB on disk" on
  x86_64, "about 310 MB to fetch and 1.4 GB on disk" on ARM.
- **Not run on ARM:** the workbench's own tests (this machine is
  x86_64; since run on an ARM machine, sec 14.66). The 53 OpenFOAM
  cases of the TestOpenFoam classes are packed
  to be replayed on an ARM machine with only conda and the solver
  (`replay.sh`, outside the repository), against x86_64's results and
  x86_64's own spread between two runs.

Tests: `TestDownload.test_linux_on_intel_amd_and_arm` (x86_64, AMD64,
aarch64 and arm64 supported, each with its micromamba and its sizes;
ppc64le, riscv64 and i686 not, with the sentence);
`test_script_fetches_and_checks_the_installer` and
`test_folder_is_the_workbench_own` pin the machine, so they hold when the
suite runs on ARM. Before: 13 of 14 in TestDownload; after: 14 of 14.

### 14.65 The download leaves nothing behind outside its folders (2026-12-07)

Measured on the Jetson (sec 14.64), an install made as the download makes
it is 1.41 GB in its folder and another 0.53 GB in micromamba's package
cache -- the packages fetched, and the files it copies rather than links.
The download set no place for that cache, so a micromamba it fetched kept
it where micromamba keeps it by default, in the user's home, and nothing
removed it; the dialog said "nothing outside that folder is changed.
Deleting the folder removes it.", which was not so.

Now a micromamba the download fetches gets `MAMBA_ROOT_PREFIX` in the
workbench's tools folder (`<tools>/mamba`), its package folders there too
(`CONDA_PKGS_DIRS`), and HOME there (`<tools>/home`): run with only the
root prefix set, micromamba still wrote `~/.mamba/pkgs/urls.txt` and
registered the install in `~/.conda/environments.txt`, a line naming a
folder the user may delete (seen on the Jetson). After the install
`micromamba clean -a -y` and the removal of `<tools>/mamba` and
`<tools>/home` take its packages and its records away again -- the
install's files are links to them or copies of them, and stay. What is
left outside the OpenFOAM folder is the tools folder with micromamba in
it. The script removes those two folders only when the tools folder is an
absolute path inside the workbench's own data folder; for any other it
is not written (a ValueError). A conda, mamba or micromamba already on the
machine (found on PATH) keeps what it fetches in its own package cache,
as it is set up to; the download does not touch that. The dialog says
both. A micromamba of ours reads no ~/.condarc of the user's (its HOME is
the tools folder's): proxies given by the environment still apply.

Checked on the Jetson (2026-12-07): the script the workbench generates,
for a scratch user-data folder and with the package xz in place of
OpenFOAM, run as written but for its fetch of micromamba (the one already
there, fetched and checked the same way, copied in): it ran to DONE; xz
runs from the install; `~/micromamba`, `~/.local/share/mamba`,
`~/.cache/mamba`, `~/.mamba` and `~/.conda` are not there afterwards;
the tools folder holds micromamba alone.

Tests: `TestDownload.test_fetched_micromamba_keeps_nothing_outside` (the
three folders set before the install, the clean and the removal after it,
the dialog's words, no script for a tools folder that is empty, relative
or not the workbench's) and `test_script_with_a_tool_already_here` (none
of it with the user's own tool). Before: 14 of 15; after: 15 of 15.

Every path in the script is quoted with `shlex.quote`, not by hand: a
user data folder whose name holds a single quote (`/home/o'brien`) broke
every line, the removal's among them. The published sum is read into a
variable on its own line and checked by a plain `printf ... | sha256sum
-c -`, so every line also parses back with `shlex.split`; checked in bash
in a folder named `quote test o'brien $x`: a right sum passes to the
`mv`, a wrong one stops the script before it. The test case: a user data
folder `/home/o'brien $x/data`, whose removal line parses back to exactly
`rm -rf <tools>/mamba <tools>/home` and whose install line names the
OpenFOAM folder as one argument. Before: 13 of 15; after: 15 of 15.

### 14.66 The workbench's OpenFOAM tests on 64 bit ARM Linux (2026-12-08)

The user's word ("route B"): build the application on the NVIDIA Jetson of
sec 14.64 and run the OpenFOAM tests there against the ARM package as
published: all 16 TestOpenFoam classes, no check failed.

- **The build.** main at f70bf08d2b, Release, in a conda environment of
  its own on the Jetson (6 cores, 7.4 GiB and 2 GiB of swap): Python
  3.13, OCCT 8.0.1 (realthunder, novtk), boost 1.90, Qt 6.11.2, cogapp
  from pip (conda-forge has none). Without the GUI and with only the
  modules the tests need: Part, Material, PartDesign, Sketcher,
  Spreadsheet, Draft, Assembly, Fluid and Test. 2923 s of building at
  three jobs; at most 6113 MB of memory in use and 159 MB of swap. The
  first try stopped half way: with Draft off, the module rules turned
  Spreadsheet off with a line of status, and Assembly, which links
  Spreadsheet and had no rule for it, failed to compile on a missing
  SheetPy.h. Draft was turned on; the rules are mended on their own
  branch.
- **The run.** The 16 classes through a harness that logs every
  compared figure (the one sec 14.61's table came from), against
  `openfoam-2606-heb96e40_100` as installed from the channel, three
  processes (the workbench's own count for six cores): 2924 s, at most
  2758 MB in use. `run 56 failures 0 errors 7`: no assertion failed. The
  seven errors are TestOpenFoamDriven's, and none is a result: Assembly's
  Python does not load in a build without the GUI (`JointObject.py`
  imports PySide and pivy at the top, `Preferences.py` FreeCADGui).
- **Against x86_64** (the same harness on x86_64, against the x86_64
  build as published, `openfoam-2606-h7ecdde7_100`, on 8 processors):
  453 checks logged on ARM, 466 on x86_64 -- the 13 missing are
  TestOpenFoamDriven's. 266 of the 453 log the same two values. In the
  other 187, 185 values above 1e-6 in size moved (those under it left
  aside as noise around zero): 149 by less than 0.01%, 18 by less than
  0.1%, 11 by less than 1%, and 7 by 1% or more -- each inside its
  test's bound:

  | Check | x86_64 | ARM | Bound |
  |---|---|---|---|
  | StillWater: monitor times after 0.25 s | 11 | 16 | > 10 |
  | DamBreak: seconds for a cancel to stop (wall clock) | 0.155 | 0.184 | < 20 |
  | Cylinder: the time the run stopped at rest, s (4 checks) | 100.67 | 99.5 | 40 .. 160 |
  | Shedding: lowest streak point behind the cylinder | -24.29 | -24.04 | < -5 |

  The largest physical moves after these: the dam break's particle
  counts (152 -> 153, 860 -> 864), and the Couette torque 0.03015 ->
  0.03005 (0.34%). Under 1e-6, the force across the pipe (Pipe.py:269)
  is 1.2e-7 on ARM against 2.8e-10 on x86_64, both under the bound of
  2.6e-6 -- the largest share of a bound among them, 1/22.
- **TestOpenFoamDriven**, then, on the same tree built again with the
  GUI (BGFX and the rest still off; the bgfx submodule all the same, for
  the stb headers the renderer library takes from it): 3453 s more at
  three jobs, at most 6574 MB in use and 307 MB of swap. Alone through
  the same harness, 11 s: `run 6 failures 0 errors 0 skipped 2`. Its
  torque, the one figure of the flow among its checks, is x86_64's to
  0.002% (-2.60097e-05 -> -2.60102e-05; the moments from it alike). The
  two skipped are the subtests of `test_the_region_turns_as_the_joint_does`
  that need Assembly's Chrono backend, not built here, as is the one
  check of `test_the_torque_goes_back_as_a_load` behind it: five
  compared values of x86_64's thirteen, all of Assembly's own run, none
  of OpenFOAM's.

The tools (the harness, the table, the scripts that built and ran it)
are outside the repository, as for sec 14.61.

### 14.67 OpenFOAM split in two: what runs, and what compiling needs (2026-12-08)

The user's word: publish the OpenFOAM v2606 package split in two, build
101, and the download takes it. Up to 100 the one package held
everything ESI's build installs, and most of it is for compiling against
OpenFOAM, never for running it. Now there are two:

- **openfoam**: the programs, the libraries and etc/ (the dictionaries
  every case reads, the activation). All the workbench uses. 973 files,
  527 MB installed on x86_64.
- **openfoam-dev**: the headers, wmake and the tutorials; it requires the
  openfoam of the same build exactly. 22508 files, 134 MB.

Between them they hold build 100's 23481 files and no other, with one
exception: Python byte code. conda-build compiles a package's few .py
files with whatever Python the build's dependencies brought in, and on
x86_64 that was 3.15, so x86_64 alone shipped
`etc/caseDicts/insitu/catalyst/__pycache__/writeAll.cpython-315.pyc`.
The recipe now compiles none (`skip_compile_pyc`), and the package's
own test, which already refuses any file of another package or of
openfoam-dev, refuses byte code too. Apart from the two programs under
platforms/tools/linux64Gcc (linuxARM64Gcc on ARM), the two platforms'
file lists are now the same.

The feedstock's main is f85435a. The earlier CI runs of the split ran
on throwaway branches and uploaded nothing: the packages of the last
were the ones checked below, and were then thrown away. The run that
published is a fresh build from that commit (CI run 47954065834, both
platforms passing). The packages as
published have the same file lists as the checked ones, less the x86_64
byte code.

- **x86_64.** All 16 TestOpenFoam classes on the published package's
  environment, through the harness of sec 14.61, against the same
  harness on build 100: `run 56 failures 0 errors 0`, 1061 s. 440 of
  the 466 compared values are identical; the rest moved by under 0.3%,
  except the time the cylinder's run stopped at rest (100.667 s ->
  100.167 s, bound 40 .. 160) and the wall-clock seconds a cancel takes
  (0.155 -> 0.178, bound < 20).
- **ARM**, on the Jetson of sec 14.64: the 35 serial cases of its replay
  run again on build 101. Each has the same verdict and the same largest
  move as on build 100, and the postProcessing files of the 32 cases
  that write any are the same byte for byte; the 3 others are the cases
  the workbench refuses before they run. 1277 s against 1289 s.
- **What the download takes.** The download's own command, run against
  the channel: x86_64 resolves to `openfoam-2606-h7ecdde7_101` and the
  same 77 packages as the environment the tests ran on, 209.5 MB
  fetched (259.6 MB for build 100) and 0.95 GB installed (1.10 GB). On
  ARM, 88 packages (90 for build 100: icu and libpsl are no longer
  pulled in), 247.7 MB fetched (310 MB) and 1.21 GB installed (1.41
  GB). The dialog says so:
  "about 210 MB to fetch and 0.95 GB on disk", on ARM "about 250 MB to
  fetch and 1.2 GB on disk". An install made before keeps build 100:
  the backend still takes it, and nothing moves it.
- **WM_DIR**, set by the activation, now names a folder only openfoam-dev
  installs. The backend never reads it, and the programs need it only
  to compile.

Tests: `TestDownload.test_script_with_a_tool_already_here` (the install
command names `openfoam=2606=*_101`, with mamba and with conda),
`test_folder_is_the_workbench_own` and `test_linux_on_intel_amd_and_arm`
(the two sizes, on x86_64 and on ARM). Before: 12 of 15 in TestDownload;
after: 15 of 15.
