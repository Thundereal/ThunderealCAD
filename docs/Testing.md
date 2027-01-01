# Test suites and their status

Status as of **2026-09-02**, measured on `build/conda-relwithdebinfo-801`
(OCCT 8.0.1). Both suites are green.

*** **The suites run on the RelWithDebInfo tree.** `conda-relwithdebinfo-801`
-> `build/conda-relwithdebinfo-801` is the standard build and the one every
test run uses, and a debugger session too: the debug stack
(`conda-debug-local` -> `build/conda-debug-occt801`) was retired on
2026-10-03, its OCCT prefix deleted. An earlier revision of this page named the debug tree
as "the primary tree"; that was wrong.

| Suite | Result |
|---|---|
| Python (`FreeCADCmd -t 0`) | **3807 tests, OK** -- 0 failures, 0 errors, 52 skipped, 6 expected failures (2026-10-19, Transaction with a copy linking into a document never saved as a snapshot, `docs/LibraryPaths.md` sec 12, +1; 54 skipped with `ImmutableShapeValues` off). Before it the same day, **3806 tests, OK** -- 0 failures, 0 errors, 52 skipped, 6 expected failures (2026-10-19, Transaction with library paths, `docs/LibraryPaths.md`, and a copy with external links into a document never saved, sec 11; 54 skipped with `ImmutableShapeValues` off). Before it, **3681 tests, OK** -- 0 failures, 0 errors, 52 skipped, 6 expected failures (2026-10-13, with a colour picked ending a binder's mapping by the object's name, `docs/TransactionLogJournal.md` sec 33.16, +1; 54 skipped with `ImmutableShapeValues` off). Before it, **3680 tests, OK** -- 0 failures, 0 errors, 52 skipped, 6 expected failures (2026-10-12, with what a merge would make, `docs/TransactionLogJournal.md` sec 32.17, +6; 54 skipped with `ImmutableShapeValues` off). Before it the same day, **3674 tests, OK** -- 0 failures, 0 errors, 52 skipped, 6 expected failures (2026-10-12, LinkVibe with Transaction `db6432934c` and OcctFix `493032cbaf` merged, the OCCT fork at `b9a309b7fb`, 180 s; the same with `ImmutableShapeValues` off, 54 skipped. The first run of that tree on Linux -- the merges before it were made and gated on the Windows box -- was 1 failure and 2 errors, two fillet corner tests of OcctFix meeting what Transaction changed, `docs/TransactionLogJournal.md` sec 33.14). Before it, **3379 tests, OK** -- 0 failures, 0 errors, 50 skipped, 6 expected failures (2026-10-09, SketcherPort at `164bd7b71e`, a slice of a load not charged for the frame drawn inside it and a frame taking in a bounded number of edge sets -- `docs/DocumentLoad.md` sec 18.16 and 18.17 -- 119 s, unchanged in count; and before it the same day at `224d452194`, a load holding back by document and the visual drain serving the documents in order -- `docs/DocumentLoad.md` sec 18.15 -- 117 s, unchanged in count; and before it the same day at `789831d57e`, a shape drawn as a box getting its mesh while it is out of view -- `docs/DocumentLoad.md` sec 18.13 -- 118 s, unchanged in count; and before it the same day at `7a0e26be94`, a turn of the level-of-detail landing pump growing with what a frame costs -- `docs/DocumentLoad.md` sec 18.12 -- 119 s, unchanged in count; and before it the same day at `fc74256a24`, a load giving every object its first picture before it refines any -- `docs/DocumentLoad.md` sec 18.11 -- 119 s, unchanged in count; and before it on 2026-10-08 at `e8c60bacfc`, the progressive drains keeping their budget and every interval on the steady clock -- `docs/DocumentLoad.md` sec 18.10 -- 122 s, unchanged in count; and before it the same day at `8549ea72e2`, the pre-mesh and the level-of-detail refine meshing private twins on the compute pool -- `docs/DocumentLoad.md` sec 18.9 -- 120 s, unchanged in count, and the same at `21fe15aad6`, the pre-mesh alone, 124 s; and before it the same day at `f07e17dc68`, the view following a selection does not mesh the object selected -- `docs/DocumentLoad.md` sec 18.8 -- 132 s, unchanged in count; and before it at `052fea82aa`, a pre-mesh claim over its shape's faces, the pre-mesh stopped at the quit, a document closed from inside a drain slice and the exit with a document open -- `docs/DocumentLoad.md` sec 18.8 -- 126 s, unchanged in count; and before it the same day at `fbd65293ac`, the pre-mesh claims that survive a clear -- `docs/DocumentLoad.md` sec 18.7 -- 121 s, unchanged in count; and before it the same day at `865c94a0b2`, a spreadsheet's view named for its object and a view removed from a cell hidden at once -- `docs/SplitViews.md` sec 22 -- 123 s, unchanged in count. **Run without `FCX_PYODIDE` in the scratch user home the same suite says 79 skipped and OK**: the 29 more are the sandbox cases, each saying "no sandbox guest in this build"; the first run of this row was that. And before it the same day at `0a95038b3d`, a task panel clear of the overlaid docks and its place kept for a view that is no 3D view -- `docs/TaskPanelPerView.md` sec 15.12, 15.13 -- 123 s, unchanged in count; and before it the same day at `7a45fa84b4`, a task panel over its view as an overlaid dock -- `docs/TaskPanelPerView.md` sec 15.11 -- 125 s, unchanged in count; and before it the same day at `50560fcf27`, a task panel beside its view -- `docs/TaskPanelPerView.md` sec 15.10 -- 121 s, unchanged in count; and before it the same day at `c969119033`, where a task panel goes as a state of its view -- `docs/TaskPanelPerView.md` sec 15.9 -- 119 s, unchanged in count; and before it the same day at `0c5cb84070`, the task panel in its view -- `docs/TaskPanelPerView.md` sec 14 -- with `f86654a5b7` under it, a view made the active window being the active cell; Gui code only. Run with `FREECAD_USER_HOME=/tmp/fchome` and nothing else it reads **79 skipped**, not 50: that home has no guest runtime and 29 sandbox cases skip ("no sandbox guest in this build") -- pass `FCX_PYODIDE` as the GUI gate's header does. The same on 2026-10-06 at `03c509ac9a`, the Tasks tab following the active view -- `docs/TaskPanelPerView.md` sec 13 -- which changes what `Gui.Control.showDialog()` returns and three Draft lines with it; the same at `e81747aafd`, a selection per view, at `68f95d11fd`, milestone 1 of task panels per view, and at `0259b90df5`, the merge of PartDesignPort `84c14e12d5` it stands on -- both change Gui code only; before them 2026-10-05, SketcherPort at `40f1b386e3`, OCCT fork at `58875af0f5`; unchanged the same day at `80a4173769`, the merge of PartDesignPort `63670cdd20`, whose new tests are all GUI or C++, and again at `28e600293c`, the merge of LinkVibe `16fead93ff`, whose one Python case runs in the GUI gate). The two 5829 thickness failures below are gone with OCCT `1425366d62`: the corner plate's crease is now decided by the miss RELATIVE to the smallest radius at the corner (`ChFi3d_Builder::SetPlateG0FallbackRatio`, 1% by default; the absolute distance is off by default), the case's four plates miss by 0.45 to 0.49% of their radius of 8 and stay tangent, and the thickness goes through. No FreeCAD change was needed for it. Before that, **3379 tests, 2 failures** (2026-10-05, SketcherPort at `6a37b5a2cc` with origin's `15c9f647bf` merged, OCCT fork at `1e64700c94`). The two were `TestThickness.testCase5829ThicknessOnRotatedFillet` and `testCase5829RectoVersoThicknessOnRotatedFillet` ("Failed to make thick solid"), and what is left of them is the fillet, not the thickness: since OCCT `fb9200b0fd` / `2b6b625bcb` a corner plate that misses its boundary by more than 1e-3 while held tangent is built again with a crease (`ChFi3d_Builder::SetPlateG0Fallback`), the case's four corners are (the fillet's volume goes from 367717.777 to 367725.151, up to 30 degrees across the plates' edges where the tangent ones had 10, tolerances 0.004 / 0.011 where they had 0.033 / 0.058), and no version of the offset, before the chase or after, thickens the creased solid. With the fallback distance at 0.1 or more -- 1e-2 is not enough -- the old fillet comes back and both tests pass. Awaiting a ruling: teach the offset the crease, move the fallback, or mark the two expected. The merge of PartDesignPort `5f451c0028` had left four, all its own tests, verified on Windows only; chased 2026-10-05, three causes fixed: (1) `TestHole.testProfileCylindricalFace` -- `Hole::guessNormalDirection` bound a `const gp_Dir&` to `sf.Cylinder().Axis().Direction()`, a reference into a `gp_Cylinder` returned by value and dead one statement later; MSVC leaves the slot alone, gcc reuses it, the axis read back as zero and `computePerpendicular` threw "gp_Vec::Normalize() - vector has zero norm" (`1e85aacd1a`). (2) `TestHelix.testGiantHelixAdditive` at its smallest size (2678.21999 against 2678.20774) -- the sweep's error does not go with the helix's size (1.3e-5, 1.1e-5, 7.4e-6, 2.5e-5 at radius 1, 10, 100, 10000) and the tolerance stamped on the sweep does; at radius 1 the side stood 3.7 tolerances off the cylinder and the fuse kept two slivers of it, 18 faces for 16. The tolerance is now no less than `BRepOffsetAPI_MakePipe::ErrorOnSurface()` (`6a37b5a2cc`); upstream has the same line. Windows passed by which side of the tolerance the fuse fell on. (3) the skin half of the thickness pair -- OCCT `d964dc081b` (half a dome): `BRepAlgo_Loop` gives two edges a vertex where they cross inside both unless one is there already, and looked for that one where the vertex stands; two walls not yet cut back meet 0.38 from the vertex they share at a fillet's end, got a second vertex at the parameter of the first, and the offset came back with no face. Fixed in the fork, `1e64700c94` (the vertex is also looked for where it sits on the edge); the fork's thickness suite is 377 PASS before and after, line for line, plus the new `case5829_fillet_in`. How the two kernel causes were told apart, since the first reading was wrong twice: the merge base `dc3a7b85d1` passes on Linux; a 2 x 2 of the fillet as made before and after against the kernel before and after, the solid at the identity location (PartDesign works in the base's own frame; under its rotated placement the solid fails on every kernel, which hid everything), passes in one cell only; then a `git bisect run` per cause over the fork's build tree, not installed, the touched toolkits preloaded into `FreeCADCmd`. Before the merge: 2919 OK on 2026-10-04, SketcherPort alone; 2886 OK, 0 failures, on 2026-09-19, SketcherPort after datum external geometry: +3 in `SketcherTests/TestSketchExternalGeometry.py`; 2883 on 2026-09-17, SketcherPort after the groups and Text family: +6 in the new `SketcherTests/TestSketcherText.py`, +22 from the sessions before it; 2855 on 2026-09-16, +1 for the WireJoiner tight bound regression test in `parttests/regression_tests.py`; 2854 on 2026-09-15, SketcherPort after the fillet pick: 3 markers off, +2 fork tests; 2852 and 9 after the internal faces fix in WireJoiner: 3 markers off, +1 fork test; 12 expected failures after phase 2's standalone App fixes: +72 from upstream's App-level Sketcher tests, 6 of them still marked expected failures until their upstream picks land, +1 document-label test; 22 expected failures after the signed-orientation pick; before that 2778, 6 expected failures, 2026-09-14, after the SecurePython merge, unchanged after merging 7.17 D4; SecurePython alone 2778, RemoteEdit alone 2688; LinkVibe alone 2794 on 2026-09-23, on `bbb926c9f2`, its merge of RemoteEdit). Pass `FCX_PYODIDE` here too: in a fresh `FREECAD_USER_HOME` without it the 28 `SandboxProgram` / `FeaturePythonChain` cases skip ("no sandbox guest in this build") and the run still says OK -- 78 skipped is the tell |
| C++ (`ctest`, `ENABLE_DEVELOPER_TESTS=ON`) | **1284 of 1284** (2026-10-19, Transaction with the log store versioned again and migrated, `docs/TransactionLogJournal.md` sec 27.55: +4, `TransactionLogTest.aStoreOfTheSettledLayoutIsMigrated`, `aStoreOfScannersLayoutIsMigrated`, `aReadOnlyOlderStoreIsReadAsItIs`, `aStoreNotOfThisBuildIsRefused`; 991 of 991 not driven (990 in the full run, the scanner case added after it and run with the not-driven part again), frozen and not, and 293 of 293 driven, once; the 24 GUI checks pass). Before it the same day, **1280 of 1280** (2026-10-19, Transaction with a pasted snapshot a document never saved and the save asking for those, `docs/LibraryPaths.md` sec 13: +2, `XLinkSnapshotTest.aDocumentNeverSavedIsADependency` and the driven `GuiXLinkSnapshotSave`; 987 of 987 not driven, frozen and not, and 293 of 293 driven, once; the 24 GUI checks pass). Before it the same day, **1278 of 1278** (2026-10-19, Transaction with a copy linking into a document never saved as a snapshot, `docs/LibraryPaths.md` sec 12: +5, `XLinkSnapshotTest`; 986 of 986 not driven, frozen and not, and 292 of 292 driven, once; the 24 GUI checks pass). Before it the same day, **1273 of 1273** (2026-10-19, Transaction with library paths and a copy into a document never saved, `docs/LibraryPaths.md` sec 7 to 11: 981 of 981 not driven, frozen and not, and 292 of 292 driven, once; the 24 GUI checks of the transaction log pass. The golden raster pictures are re-blessed, and `GuiTechDrawPageBeforeItsViewProviders` closes the page's own view, the table of fixed tests below). Before it, **1231 of 1233, the two the golden raster pictures** (2026-10-15, Transaction with a file larger than one message sent in pieces, `docs/TransactionLogJournal.md` sec 32.36: one entry more, `GuiServeRequestBrowser` 7 -- the GUI check `transaction-log-request-check.py` 49, `share-panel-check.py` 57, Python 3685, the web gate 281 -- 281 of 283 driven and 950 of 950 not driven, frozen and not). Before it the same day, the same (1230 of 1232, Transaction with a merge's result made again in place and what it removes drawn, and the page's rows as a graph and a shape said in a line, `docs/TransactionLogJournal.md` sec 32.34 and 32.35: no entry more -- the GUI check `transaction-log-mergeresult-check.py` 14, new, `transaction-log-shapediff-check.py` 133, Python 3685, `GuiServeLog` asserts 27, `GuiServeLogBrowser` 15, the web gate 281 -- 280 of 282 driven and 950 of 950 not driven, frozen and not). Before it the same day, the same (Transaction with a shape the log let go read from its row's state, `docs/TransactionLogJournal.md` sec 32.33: no entry more -- the GUI check `transaction-log-letgo-check.py` 17, new, and Python 3684 -- 280 of 282 driven and 950 of 950 not driven, frozen and not). Before it the same day, the same (Transaction with a branch there is served as it is and groups of users, `docs/TransactionLogJournal.md` sec 32.31 and 32.32: no entry more -- `GuiServeLogActs` asserts 111, `GuiServeLogActsBrowser` 45, the GUI checks `share-panel-check.py` 57 and `transaction-log-access-check.py` 38, Python 3683 -- 280 of 282 driven and 950 of 950 not driven, frozen and not). Before it the same day, the same (Transaction with what the browser's panel left closed, `docs/TransactionLogJournal.md` sec 32.30: no entry more -- `GuiServeLogActs` asserts 105, `GuiServeLogKept` 46, `GuiServeLogActsBrowser` 44, and the GUI check `transaction-log-hidden-check.py` 8, new -- 280 of 282 driven and 950 of 950 not driven, frozen and not). Before it, the same (2026-10-14, Transaction with who keeps and a branch made where two join ruled, `docs/TransactionLogJournal.md` sec 32.29: no entry more -- `GuiServeLogKept` asserts 45, `GuiServeLogActs` 95, `GuiServeLogActsBrowser` 42 -- 280 of 282 driven and 950 of 950 not driven, frozen and not). Before it, the same, with what the four stages left, `docs/TransactionLogJournal.md` sec 32.28: no entry more -- `GuiServeLogKept` asserts 37, `GuiServeLogActsBrowser` 42, and the GUI check `transaction-log-shapediff-check.py` 133 -- 280 of 282 driven and 950 of 950 not driven, frozen and not; the OCCT fork at `3eb5a7ff9b`). Before it the same day, 1230 of 1232 (Transaction with what is kept in the file from the browser, `docs/TransactionLogJournal.md` sec 32.27: one driven test more, `GuiServeLogKept` (33 checks), and `GuiServeLogActsBrowser` asserts 39 where it had 35 -- 280 of 282 driven and 950 of 950 not driven, frozen and not). Before it the same day, 1229 of 1231 (Transaction with the merge's own panel in the browser, `docs/TransactionLogJournal.md` sec 32.26: no entry more -- `GuiServeLogActs` asserts 94 checks, the preview, a side picked for each conflict and a merge rolled back -- 279 of 281 driven and 950 of 950 not driven, frozen and not). Before it the same day, 1229 of 1231 (Transaction with what a served client may of the log said by branch, `docs/TransactionLogJournal.md` sec 32.25: no entry more -- `GuiServeLogActs` asserts 89 checks where it had 64, and the desktop's side is a GUI check of its own, `scripts/transaction-log-access-check.py`, see "Who may what of a branch" -- 279 of 281 driven and 950 of 950 not driven, frozen and not, one more than the run before from `84b223c600`; the OCCT fork at `256171494a`. This run also stands for the driven part of that OCCT's round, whose own driven run was voided by a build started in the tree under it). Before it, 1228 of 1230 (2026-10-13, Transaction with a served client acting on the log, `docs/TransactionLogJournal.md` sec 32.22: two driven tests more, `GuiServeLogActs` and `GuiServeLogActsBrowser`, the second skipping where there is no browser, 279 of 281 driven; and 949 of 949 not driven, frozen and not, two more than the run before -- `OcctCacheQuery` and `TestReaderStepStream`, which came with OcctFix `89063c7101` and `34abfa2dae` merged the same day, Part and Import asking the OCCT fork for its own functions by name at run time, the fork at `e79f700798`). Before it the same day, 1224 of 1226 (Transaction with the log read by a served client, `docs/TransactionLogJournal.md` sec 32.21: two driven tests more, `GuiServeLog` and `GuiServeLogBrowser`, the second skipping where there is no browser, 277 of 279 driven and 947 of 947 not driven, frozen and not; with it an overlay drawn with the scene's camera is lit, sec 32.20, which changed no driven picture). Before it the same day, 1222 of 1224 (Transaction with an object's last change as an editing task, `docs/TransactionLogJournal.md` sec 32.19: three driven tests more, `GuiShapeDiffEdit`, `GuiServeShapeDiffEdit` and `GuiServeShapeDiffBrowser`, the last skipping where there is no browser, 275 of 277 driven and 947 of 947 not driven, frozen and not. Before it the same day, 1219 of 1221 with a shape diff taken away published to a served document's clients, sec 32.18: one driven test more, `GuiServeShapeDiff_tests_run`, 272 of 274 driven. The browser's viewer in `build/wasm` did not compile from 2026-10-06 until that day, sec 32.18, and the browser tests skip without one). Before it, **1218 of 1220, the two the golden raster pictures** (2026-10-12, LinkVibe with Transaction `db6432934c` and OcctFix `493032cbaf` merged, the OCCT fork at `b9a309b7fb`; 1231 entries, 11 disabled. Run in two parts, see the fourth trap below: the 947 that are not driven, `-E '^(Gui|Render)'`, 947 of 947 with `ImmutableShapeValues` on, `-j6`, 69 s, and off, serial, 290 s; the 273 driven ones, `-R '^(Gui|Render)'`, once, `-j4`, 1864 s, from wiped profiles. `RenderGoldenRaster_tests_run` and `RenderGoldenRasterFlat_tests_run` fail on the beauty picture alone, 0.13% of its pixels over the tolerance where 0.1% is allowed, all on creases: the cavity shader was changed on purpose on 2026-10-09 (`66ccd277b9`, `dfdfc04c5c`) and the references in `tests/render/refs` are older -- they are to be made again, which is not done. This was the first run on Linux of the driven tests with the Transaction branch in the tree, and of a week of work from the Windows box, where they do not run: 26 of them failed on their merits at first, see "The first run with Transaction merged" below and `docs/TransactionLogJournal.md` sec 33.14. A full run counted 270 of 273 with `GuiSketchDimensionLabelOffset_tests_run` the third, which read the view while it was still moving on a box running four tests at once; it waits for the view to stand still, and passed in the full run after. That one, on the tree with a sketch's AutoColor drawing in the theme's colours and writing no property (`docs/TransactionLogJournal.md` sec 33.15), counted 270 of 273 again, the third `GuiSketchEditHide_tests_run`: it coloured its sketches red through their properties with AutoColor on, which is no longer what is drawn; it turns AutoColor off first and passes alone, 25 checks, with no full run since). Before it, **990 of 990** (2026-10-09, SketcherPort at `164bd7b71e`, the two drains of a progressive load no longer charged for the frame drawn inside a slice and taking turns that grow with what the event loop costs, and a frame taking in a bounded number of edge and point sets, `docs/DocumentLoad.md` sec 18.16 and 18.17 -- 999 entries, 4324 s serial, nothing running beside it: +3, `TurnBudget_tests_run` (18 cases, the landing pump's six moved out of `PreMesh_tests_run` with them), `GuiDrainTurnGrows_tests_run`, 12 checks, 10 on the tree before in three runs, and `GuiElementTakeIn_tests_run`, 6 checks, 3 with the bound not set, which is the way it was by construction and not a run of the tree before; `GuiHoldPerDocument_tests_run`'s last check restated, sec 18.16. The browser viewer, which compiles the same renderer sources, builds. Before it, 987 of 987 (2026-10-09, SketcherPort at `224d452194`, a load holding back by document and the visual drain serving the documents in order -- the active view's document refining while another loads, the later opened document filled in ahead of an earlier load, `docs/DocumentLoad.md` sec 18.15 -- 996 entries, 4183 s serial, nothing running beside it: +1, `GuiHoldPerDocument_tests_run`, 9 checks over four sequences, 6 on the tree before in four runs, the same three failing each time. Before it, 986 of 986 (2026-10-09, SketcherPort at `789831d57e`, a shape a load drew as a bounding box getting its coarse mesh while the camera does not see it -- asked for by the level plan at leisure, behind everything asked for in view, moved to the front when the camera turns to it, `docs/DocumentLoad.md` sec 18.13 -- 995 entries, 4029 s serial, nothing running beside it: +3, all GUI tests. `GuiBoxesOutOfView_tests_run`, 9 checks, was 7 on the tree before in three runs of three, none of its 5 boxed shapes out of view ever meshed; `GuiBoxesOutOfViewOff_tests_run` is the same script with `Render/CoarseDeferAtLeisure` off, asserting they stay boxes; `GuiBoxesOutOfViewTurn_tests_run`, 10 checks, was written after the change and checked by taking the move to the front out, 9 in two runs of two. `SceneLadder_tests_run` has four cases more, the selection's three and the registry's ask. Before it, 983 of 983 (2026-10-09, SketcherPort at `7a0e26be94`, a turn of the level-of-detail landing pump growing with what a frame costs -- `docs/DocumentLoad.md` sec 18.12, which is also the measurement of the changes of sec 18.10 and 18.11 on the 17058-solid reference assembly, on software GL, the integrated Radeon and the NVIDIA card -- 992 entries, 3904 s serial, nothing running beside it: no new entry, `PreMesh_tests_run` has the rule's six `LandingTurn` cases beside its seven. NOT RUN on that change: `scripts/interactivity_gate.py`, which is no ctest entry and whose model is not on this box as a document. Before it, 983 of 983 (2026-10-09, SketcherPort at `fc74256a24`, a load giving every object its first picture before it refines any -- the landing of an exact mesh held while visuals are still being built, the coarse mesh of a shape drawn as a box ahead of every refinement and never held, `docs/DocumentLoad.md` sec 18.11 -- 992 entries, 3907 s serial, nothing running beside it: +1, `GuiFirstPictureFirst_tests_run`, 6 checks, 5 on the tree before in three runs of three, 31 to 44 refinements having landed before the drain's closing line. The GUI tests draw with software GL (`llvmpipe`) unless `GALLIUM_DRIVER=d3d12` is set, and a measurement of WHEN something is on the screen differs between the two -- that section has both. Before it, 982 of 982 (2026-10-08 into 2026-10-09, SketcherPort at `e8c60bacfc`, the progressive drains keeping their budget -- a slice timed by the steady clock, the visual drain waiting for a pre-mesh in flight instead of turning, the replay of the records restored inside the open in slices, and every timing macro and build timer on the steady clock, `docs/DocumentLoad.md` sec 18.10 -- 991 entries, 3882 s serial, nothing running beside it: +2, both GUI tests and both scored on the tree before their fix. `GuiDrainClockStep_tests_run`, 17 checks, was 7 of its first 15 with the time of day stepping, the drains running in 2 to 14 slices where they take 27 and 88 and saying they had spent -3.4 to -10.4 s; its check of the longest slice and its count of the reads of the time of day came with the two commits after. `GuiDrainWaitsForPreMesh_tests_run`, 14 checks, was 8: 11400 to 13300 slices for 22 visuals. `Base/Console.h` changed, so this is a run on a full rebuild. Before it, 980 of 980 (2026-10-08, SketcherPort at `8549ea72e2`, a worker meshes a private twin and the threads are a pool's, the pre-mesh and the level-of-detail refine both -- `docs/DocumentLoad.md` sec 18.9 -- 989 entries, 3856 s serial, nothing running beside it: +7, the six `ThreadPool` cases of `Tests_run` and `MeshTwin_tests_run`, 13 cases; `PreMesh_tests_run` has seven cases where it had five, the two new ones failing on the tree before. The run before it the same day, on the pre-mesh change without its last fix, was 979 of 980 in 3941 s: `GuiReopenVisualBuilds_tests_run` said 201 builds for 200 boxes, a build that parks on a pre-mesh claim being counted as a visual built -- the boxes hold one solid and are claims since that change -- fixed in `21fe15aad6`. The wall clock stepped through that run and stood still through this one; what the steps were is "What the wall clock's steps were" below. Before it, 973 of 973 (2026-10-08, SketcherPort at `f07e17dc68`, the view following a selection does not mesh the object selected -- `docs/DocumentLoad.md` sec 18.8 -- 982 entries, 3998 s serial, nothing running beside it: +1, `GuiSyncViewDoesNotMesh_tests_run`, 5 checks, the one that matters failing in three runs of three on the tree before. Before it, 972 of 972 (2026-10-07, SketcherPort at `052fea82aa`, a pre-mesh claim over its shape's faces, the pre-mesh stopped at the quit, a document closed from inside a drain slice and the exit with a document open -- `docs/DocumentLoad.md` sec 18.8 -- 981 entries, 3931 s serial, nothing running beside it: +2, `GuiCloseDuringVisualDrain_tests_run`, four checks over nine closes in nine loads, three runs of three dead or hung before the first of them on the tree before, and `GuiExitWithOpenDocument_tests_run`, whose verdict is the status its process leaves with, 1 in three runs of three before; `PreMesh_tests_run` has five cases where it had three. **A GUI test may now end by `QCoreApplication.exit` with its documents open**; it was a segmentation fault on the way out, which the driver reports as "wrote DONE but exited with status". Before it, 970 of 970 (2026-10-07, SketcherPort at `fbd65293ac`, the pre-mesh claims that survive a clear and a drain that pre-meshes only what is still to be built -- `docs/DocumentLoad.md` sec 18.7 -- 979 entries, 3831 s serial, nothing running beside it: +1, `PreMesh_tests_run`, three cases, 1 of 3 on the tree before. **`GuiLiveImportNestedLoop` is no longer expected to fail one full run in twenty**: that was the pre-mesh writing into claims it had freed, on every run, and it is fixed -- under glibc's malloc checker the test died 3 runs of 3 before and is clean 5 of 5 after, and alone and plain it passed 20 of 20. The sentences further down this row that say to expect it are history. Before it, 969 of 969 (2026-10-07, SketcherPort at `865c94a0b2`, a spreadsheet's view named for its object and a view removed from a cell hidden at once -- `docs/SplitViews.md` sec 22 -- 978 entries, 3850 s serial, nothing running beside it: +2, `GuiSheetViewReopen_tests_run`, 27 checks, 11 of its first 21 and then a segmentation fault on the tree before, and `GuiTaskPanelKeptSheetView_tests_run`, the kept-place script on a spreadsheet's view, 15 checks and 9 before. `GuiLiveImportNestedLoop` passed. Before it, 967 of 967 (2026-10-07, SketcherPort at `0a95038b3d`, a task panel clear of the overlaid docks and its place kept for a view that is no 3D view -- `docs/TaskPanelPerView.md` sec 15.12, 15.13 -- 976 entries, 3797 s serial, nothing running beside it: +2, `GuiTaskPanelClearOfDocks_tests_run`, 16 checks, and `GuiTaskPanelKeptAnyView_tests_run`, 15. The wall clock stepped through the whole of this run, 118 times by 0.90 to 1.07 s, 32 s apart -- the size that used to cost the sandbox its guest -- and `ExpressionImageBudgetTest.runawayBytecodeLoopIsStopped` passed, its loop stopped after 301 ms: no step fell in its 300 ms, so the run is not the change seen holding against one either. `GuiLiveImportNestedLoop` passed (one run in twenty it does not, `docs/DocumentLoad.md` sec 18.7, OPEN). Before it, 965 of 965 (2026-10-07, SketcherPort at `7a45fa84b4`, a task panel over its view as an overlaid dock -- `docs/TaskPanelPerView.md` sec 15.11 -- 974 entries, 3734 s serial, nothing running beside it: +1, `GuiTaskPanelOverlay_tests_run`, 47 checks, whose wheel is the real pointer's. `GuiLiveImportNestedLoop`, which crashed in the run below, passed in this one: it is one run in twenty (`docs/DocumentLoad.md` sec 18.7, OPEN). Before it, 963 of 964, the one a crash that is not the change's (2026-10-07, SketcherPort at `50560fcf27`, a task panel beside its view in a cell of its own -- `docs/TaskPanelPerView.md` sec 15.10 -- 973 entries, 3693 s serial, nothing running beside it: +1, `GuiTaskPanelSide_tests_run`, 61 checks. The one is `GuiLiveImportNestedLoop_tests_run`, which passed its eight checks, wrote DONE and then died of a segmentation fault in Qt's paint code. It opens no task panel. Chased the same day: the heap is corrupted by the parallel pre-mesh while a live import runs, on every run, and about one run in twenty something dies of it -- `docs/DocumentLoad.md` sec 18.7, OPEN. **Expect this entry to fail about one full run in twenty until that is fixed**, with a different stack each time. The wall clock stepped by about half a second every 32 s through the second half of the run, and nothing failed for it. Before it, 963 of 963 (2026-10-07, SketcherPort at `c969119033`, where a task panel goes as a state of its view -- `docs/TaskPanelPerView.md` sec 15.9 -- 972 entries, 3656 s serial, nothing running beside it: +1, `GuiTaskPanelPlace_tests_run`, 49 checks, 29 of its first 44 on the tree before; `GuiTaskPanelInView` runs with the option `View/TaskPanelInViewAll` on and keeps its 89. No wall clock step in the hour. Before it, 962 of 962 (2026-10-07, SketcherPort at `62bb812249`, the sandbox watchdog's grace counted from its soft stage -- `docs/Sandbox.md`, "The grace runs from the soft stage" -- 971 entries, 3601 s serial, nothing running beside it: +3, `ExpressionImageWatchdogTest`. `ExpressionImageBudgetTest.runawayBytecodeLoopIsStopped`, the one failure of the run below and of 2026-10-05, passed and printed "the runaway loop was stopped after 301 ms"; it is chased now, see section "A fourth family" below. A logger of wall clock steps ran beside the suite and saw NONE in the hour, so this run shows that nothing broke and does not itself show the change holding against a step -- a preloaded `pthread_cond_timedwait` did that. Before it, 958 of 959, the one failure passing alone (2026-10-07, SketcherPort at `0c5cb84070`, the task panel in its view -- `docs/TaskPanelPerView.md` sec 14 -- 968 entries, 3878 s serial, nothing running beside it: +2 entries, both GUI tests. `GuiTaskPanelInView` is the milestone's own, 88 checks in that run and 89 since `58968bd13b` (the hosted panel's title, given the nine GUI entries nearest it, 9 of 9, and no full run), 14 of its first 36 on the tree before. `GuiActiveViewActiveCell` (`f86654a5b7`) is for what that one found: a view made the active window was not its view area's active cell and did not get the keyboard, so after "create new view" the first view could not be clicked back into -- 4 of its 8 checks on the tree before (`docs/SplitViews.md` sec 21). The one failure is `ExpressionImageBudgetTest.runawayBytecodeLoopIsStopped` again, as on 2026-10-05 below and in the same words ("pyodide dropped its instance on a soft interrupt: AttributeError: module 'sys' has no attribute 'fcx_budget_mark'"), 10.3 s where it takes 2.9; alone it passed 3 runs of 3. No build ran beside the suite this time -- it was started seconds after an earlier run of it had been stopped, which may or may not have left the box busy -- so load is no longer a sure account of it, and it is still not chased. **`FREECAD_USER_HOME=/tmp/fchome` on this line fails all 60 sandbox cases**, that home having no guest runtime: the first run of the day was thrown away for it. Before it, **957 of 957** on 2026-10-06 at `03c509ac9a`, the Tasks tab following the active view -- `docs/TaskPanelPerView.md` sec 13 -- 966 entries, 3806 s serial, nothing running beside it: +2 entries, both GUI tests. `GuiTaskPanelCombo` is that milestone's own, 66 checks. `GuiEditViewClosed` guards a crash the first one found on the tree before, `c108db0c04`: closing the view a sketch is being edited in was a segmentation fault (`9469facb2d`), so the before column of the first test is 17 of its first 31 checks and then SIGSEGV. Before it, **955 of 955** the same day at `e81747aafd`, a selection per view -- `docs/TaskPanelPerView.md` sec 12 -- 964 entries, 3782 s serial, nothing running beside it: +2 entries, `GuiDraftPanelOwner` and `GuiSelectionPerView`, and `SelectionStack_tests_run` from 10 cases to 17. **Read this count as 954 in the full run plus one rebuilt**: the full run had one failure, `SelectionStackTest.anObserverBuiltInsideAScopeStillHearsTheRoom`, which pinned the rule the change replaces (an observer attaches to the room whatever scope is open); it was restated, built with seven new cases, and passes with them, 17 of 17, as do the 11 entries nearest the change re-run on that build. Before it, **953 of 953** the same day at `68f95d11fd`, 962 entries, 3819 s serial, nothing running beside it: +3, all GUI tests -- `GuiEditAfterReactivation` and `GuiPdOriginInEdit` from the merge of PartDesignPort `84c14e12d5` (`0259b90df5`: the origin a panel shows is shown in the edit's views only, the active view is never the split-view container), and `GuiTaskPanelOwner`, milestone 1 of `docs/TaskPanelPerView.md`, a task dialog that belongs to a view. The merge alone was not given a full run: the Python suite, and the first 25 of the 168 GUI entries, its own two among them, all passing, before that run was stopped to free the build. `GuiDraftPanelOwner` (`323de4dbb3`, Draft's queued panel shows) was registered after the run and passes alone: 963 entries now. The task view as a stack of pages (`c503f2a1a0`) was given the GUI and widget entries only, 172 of 172 (`-R '^Gui|FormWidgets|QuantitySpinBox'`, 3267 s), and the GUI gate, 70 OK: no full run on it. Before it, 950 of 950 on 2026-10-05 at `28e600293c`, the merge of LinkVibe `16fead93ff` -- RemoteEdit's W4 and W5: the desktop's dialogs as a modal layer in the browser, the browser's own file chooser, the mirrored panel's pictures -- unchanged, 959 entries, 3830 s serial, nothing running beside it: what that merge adds is counted elsewhere, a check inside the one-entry QtTest `FormWidgets_Tests_run`, a case in the `SandboxPanelMirror` GUI gate (9 of 9 alone; the whole gate 70 of 70, see "Python that needs the GUI") and the web viewer's own gate (`npm run gate` in `src/Gui/Renderer/web`: 175 checks, ALL GREEN, `npm run typecheck` clean). Before it, 950 of 950 the same day at `80a4173769`, the merge of PartDesignPort `63670cdd20` -- an edit that runs in the one view it is started in, with the PartDesign preview and TempoVis following it -- which brings +7, all GUI tests: `GuiEditPerView`, `GuiServePerViewEdit`, `GuiPdPreviewPerView`, `GuiServePdPreview`, `GuiPdEditShownPerView`, `GuiTempoVisPerView` and `GuiServeTempoVis`; 959 entries, 4048 s serial, nothing running beside it, OCCT fork at `58875af0f5`. Before it, 943 of 943 the same day at `75b78c6806` -- the Zebra default of 6 stripes and the merge of PartDesignPort `082fda758f`, which brings +5, `ImportErrorsTest` -- with the OCCT fork at `58875af0f5`; 952 entries, 4208 s serial, nothing running beside it. The run before, **937 of 938, the one failure passing alone** (SketcherPort at `0d923f8ac9`, after the Zebra matcap preset: +1, `GuiMatcapZebra_tests_run`; 947 entries, 4495 s serial. The one failure, `ExpressionImageBudgetTest.runawayBytecodeLoopIsStopped`, is none of the change's: it took 10.4 s where it takes 2.9, with an OCCT and a WASM build running beside the suite, and said "pyodide dropped its instance on a soft interrupt: AttributeError: module 'sys' has no attribute 'fcx_budget_mark'"; alone it passed 3 runs of 3. Not chased -- a soft interrupt that arrives before the guest has its budget mark is worth a look by whoever next works on the sandbox; it passed in the run above). 937 of 937 at `6a37b5a2cc` with origin's `15c9f647bf` merged, OCCT fork at `1e64700c94`; 946 entries, +6 for `ExportMarksTest` in `Import_tests_run`, which the merge brought and which had not been built on Linux. 931 of 931 at `40ad2d0e40`, after merging PartDesignPort `5f451c0028`; 940 entries. The merge's first run was 924 of 930, none of it the merge's own doing -- the GUI tests do not register on the Windows box PartDesignPort was verified on: four sketch tests that serve a document holding an empty sketch got no snapshot for their hello (a served document with nothing to draw was never published, `724e4ae48d`, +1 `GuiServeEmptyDocument_tests_run`); `GuiSketchOnViewLabelsMode3`'s guard looked for the labels where they no longer hang (`776130d1ef`); `GuiPartDesignPortCandidates` pressed Shift with a Win32 call (`40ad2d0e40`, XTEST on X11). 912 of 912 on 2026-10-04, SketcherPort alone; 821 on 2026-09-28, SketcherPort after the colour-dialog hide fix: +1, `GuiElementColorHide_tests_run`; 820 after the served edit overlay; 819 on 2026-09-27 after the per-view edit hide: +2, `GuiEditHide_tests_run` and `GuiSketchEditHide_tests_run`; 817 on 2026-09-26 after per-client visibility on the host: +1, `GuiServeClientVisibility_tests_run`; 816 after released per-view-shown eviction: +1, `GuiPerViewShownEviction_tests_run`; 815 after the per-view visibility pick-cull fix: +1, `GuiPerViewVisibilityPickCull_tests_run`, which times a pick in one view while another has a visibility table; 814 after the portrait projection fix: +1, `GuiPortraitPickVsDraw_tests_run`, which checks that a portrait view draws, projects and picks with one projection; 813 on 2026-09-26 after per-view visibility; 781 on 2026-09-23, SketcherPort after the sketch support-visibility fix: +1, `GuiSketchSupportVisibility_tests_run`, which watches that entering a sketch does not show the datum it is attached to; 780 on 2026-09-23 after the pick cull fix: +1, `PickCull_tests_run`, which counts the ray picks that reach the geometry; 779 on 2026-09-21 after the constraint-tool hints: +1, `GuiSketchConstraintHints_tests_run`, which reads the rendered hint bar; 778 on 2026-09-21 after session 84's drag auto-constraint and two crash guards; 773 on 2026-09-20, SketcherPort after the GeoList facade ownership fix: +4 `GeoListTest` cases, two of them `static_assert`s pinning which form owns the facade; 769 on 2026-09-19, SketcherPort after group C: +1, `GuiSketchLineExtensionAutoConstraint_tests_run`; 768 on 2026-09-18 after the handler resync, +6 for construction mode and the tool-mode command; 762 on 2026-09-17, SketcherPort after the groups and Text family: +3 `SketchObjectTest` cases for the group queries, the multi-element move and the group-aware active test; 748 on 2026-09-15, SketcherPort after porting upstream's Sketcher C++ tests: +81, and 8 more of upstream's are disabled until their picks land; 667 on 2026-09-14, after merging SecurePython sandbox 7.17 D4, which adds 10; 657 with GuiServeClaimChildren; 656 after the first SecurePython merge; SecurePython alone 625, RemoteEdit alone 634; LinkVibe alone 661 of 661 on 2026-09-23, on `bbb926c9f2`, its merge of RemoteEdit), 0 failures, 16 ctest entries disabled, 1 skipped -- 60 of them need the sandbox guest runtime: in a FRESH `FREECAD_USER_HOME` pass `FCX_PYODIDE=$HOME/.local/share/FreeCAD/Pyodide/314.0.6` or they fail with "expression sandbox image is not available". **A merge that brings guest image changes (`src/App/ExpressionImage/`) needs `cmake --build build/pyodide-guest` and `--target fcx_image_wheel` first**: the host build keeps the old wheel, and the first run of this merge failed 16 sandbox cases (`module '_fcx' has no attribute 'surface'`) for that reason alone |
| C++ on Windows (`build/win-relwithdebinfo-801`) | **790 of 790** (2026-10-09 12:11, PartDesignPort at `c820c3aea1`, after the hands-on entries 46, 49 to 51 and 53, `-j 4`; 799 entries, 9 disabled, 1 skipped; +1 `Page2DImage_tests_run`). Before that, the same day, **789 of 789** (PartDesignPort at `9c9549d368`, after the hands-on entries up to 45, the tree pushed and staged that day, `-j 4`; 798 entries, 9 disabled, 1 skipped; +1 `Page2DDash_tests_run`). Before that, **788 of 788** (2026-10-08, PartDesignPort at `6a2216d0f0`, after the hands-on entries up to 44, `-j 4`; 797 entries, 9 disabled, 1 skipped; 787 at `ff12279ee6` the same day, +1 `ImportErrorsTest.writeDXFShapeTakesTheOptionsOfTheDxfPage`). Before that, **764 of 764** (2026-10-04, PartDesignPort after merging SketcherPort `e6a4f89a93`; the one red of the first run, `OnViewParameterTest.aClientIndexCountsOnlyTheBoxesOnScreen`, tested the index scheme the merge replaced and was restated). Before that, **750 of 750** (2026-10-01, PartDesignPort at `3dcd78cc7d` + the OCCT fork at `4024d6d31c`, `-j 6`). Before that, **749 of 750** (2026-09-30, PartDesignPort at `1ed00a1122`, `-j 8`): the one red was `SceneDump.aReparsedMeshBridgesFromTheLastLiveCopy`, an access violation (SEH 0xc0000005) 73 ms into a single-threaded test, with the binary at 4.4 s instead of its usual 1.6 s. It did not come back: 10 ctest re-runs alone, then ~136 runs of the binary with 8 copies in parallel, all clean. Nothing in the tested path spawns a thread, so if it recurs, suspect an uninitialized or freed read that load-dependent heap layout exposes, and run it under page heap. Before that, **648 of 648 passing** (2026-09-21, re-measured after merging the Windows portability fixes and the G1a corpus fix; unchanged because the tests those commits added are all Python. 2026-09-20, fully green: the sandbox is live here now -- `v8-embed` installed, the published `fcx_image` 0.1.0 wheel, and a bootstrapped 314.0.6 runtime -- which brings in the `ExpressionImage*` suites, and `PublishOnly_tests_run` builds on Windows for the first time. 549 on 2026-09-19 after merging RemoteEdit, which added 52; `BUILD_FEM=ON` adds none, FEM's tests are all Python. 497 on 2026-09-12, including the two new `FileWriterTest` cases; 487 on 2026-09-10, 477 on 2026-09-06/08), 1 disabled -- see "C++ on Windows" |
| C++ on macOS (`build/mac-relwithdebinfo-801`) | **490 of 490 passing** (2026-09-10), 1 disabled -- see "C++ on macOS" |
| Python on macOS | **2680 tests** (2026-09-10, the first full run there), 2 failures + 1 error, 49 skipped, 6 expected failures -- all three are this box's missing meshers, see "Python on macOS" |
| Python on Windows | **6194 tests** (2026-12-10, a box brought up fresh on `main`; a box with Microsoft MPI installed fails two Fluid tests that assume it absent, see "Python on Windows"). Before that, **3411 tests, 2 failures** (2026-10-09 12:22, PartDesignPort at `c820c3aea1`, 608 s; the same that morning at `9c9549d368`, the tree pushed and staged at 08:40, 613 s; the same on 2026-10-08 at `6a2216d0f0` and at `ff12279ee6` before it, 50 skipped, 6 expected failures, 643 s. The two are `TestThickness.testCase5829ThicknessOnRotatedFillet` and `testCase5829RectoVersoThicknessOnRotatedFillet`, which have failed here since the OCCT merge of 2026-10-05 as they do on Linux, see the Python row above; nothing else is red. +26 since 3385 on the same day at `427ffc8d28`, all of them the settings tests of hands-on entry 41). Before that, **3356 tests, OK** (2026-10-04, PartDesignPort after merging SketcherPort `e6a4f89a93`, 50 skipped, 6 expected failures). Before that, **3190 tests, OK** (2026-10-01, PartDesignPort at `3dcd78cc7d` + the OCCT fork at `4024d6d31c`) -- 50 skipped, 6 expected failures, 540 s; `TestLoft.testTwoFacesAdditiveLoftCase`, which had failed 4-6 runs in 10 on an OCCT shared-face boolean bug (occ-issues `local02`), passes 10 of 10 on the fixed fork. Before that, **3179 tests, OK** (2026-09-30, PartDesignPort at `1ed00a1122`) -- 50 skipped, 6 expected failures, 597 s, and CAM ran through without the `accept()` hang (see "One run in two hung" below). Before that, **2794 tests, OK** (2026-09-21) -- 0 failures, 0 errors, 50 skipped, 6 expected failures. Green again after the token-wise BRep comparison landed; the four new tests are that fallback's own guard plus the Draft fixes. The history is worth keeping because it is why the tolerance exists: the skips fell 80 -> 50 when the sandbox became functional here, so ~30 `SandboxProgram` / `FeaturePythonChain` cases stopped idling and started running, and that surfaced a failure which had been invisible rather than new -- `SandboxProgramFixtureCases.testProgramsRoutedMatchNative [ProgramFlangeSheet.FCStd]`, "Flange2: the BRep differs". Measured: the BReps differed in exactly one token, `30*sin(45deg)`, by exactly **1.0000 ULP** -- MSVC's CRT gives `21.213203435596427`, the wasm guest `...423`. **The direction is the opposite of `docs/Sandbox.md` 7.17 D3's pentagon, so do not read that section as covering this one.** The divergence is in the HOST libm, not the guest: MSVC's `sin` at that argument returns `3fe6a09e667f3bcd`, one ULP above the correctly rounded `3fe6a09e667f3bcc` that glibc returns, and glibc agrees with the guest to the bit -- which is why Linux still passes byte-exact and this box does not. Note MSVC's *product* is nonetheless the one nearer the ideal `21.2132034355964257...` (7.8e-16 against 2.8e-15), but that is not accuracy: a one-ULP-high sine happens to cancel the double rounding of the multiply, so the less correct libm wins on the product by luck. Byte-exactness on this fixture was never "guest matches host"; it was glibc and musl happening to agree, and a third libm that rounds *better* breaks the tie. Note also the vertices are bit-identical, so `assertSameGeometry` passes here without ever inspecting the differing value -- a pass from that assertion is not evidence of ULP-bounded drift. 2790 OK on 2026-09-19 before the sandbox ran; 2600 on 2026-09-15; 2590 on 2026-09-12, the ten new are `FileBlobs.BlobArchiveStoreCases`. **FEM needs `ply` in the env** (`femtools/tokrules.py` imports `ply.lex`) or `test_pyimport_all_FEM_modules` errors. The nine Windows-only failures it carried from 2026-09-07 are fixed; see "Python on Windows" |

One `ctest` row has come since the C++ result above was taken:
`TranslationTools_tests_run` (2026-12-30), the script
`tests/scripts/translation_tools_test.py` on the translation tools of
`src/Tools` (`docs/TranslationRefresh.md`). It needs no program: plain
`python3` runs it, and the rows that want Qt's `lupdate` and `lrelease` say so
when those are not on PATH. The totals above are renewed from the last round
before the release.

Two traps when running the suites (2026-09-09): give the Python suite and
`Tests_run` **separate `FREECAD_USER_HOME`s** if they run at the same time
-- the expression routing suites in `Tests_run` flip
`Expression/Sandbox:Evaluate` in the shared `user.cfg` while they run, and
the Python suite then restores every Proxy through the sandbox guest (46
failures that vanish alone, on 2026-09-09; **since 2026-09-18 this half
is history**: docs/Sandbox.md 7.31 removed Proxy routing, so a saved
Proxy always restores natively and no suite needs an import grant.
What follows is the record of what routed runs used to need.  A Proxy
whose module the guest could not serve was HELD until the document's
`host.import:<module>` was answered, docs/Sandbox.md 7.28, so a ROUTED
module run needed its grants -- `TestFemApp` routed with none held 81
Proxies and fails 2, and with `--grant host.import:femobjects --grant
host.import:femsolver` (the TOP-LEVEL packages, the COARSE form: the
dotted-ancestor chain covers every submodule under them, which is what
suits a suite run; the GUI modal instead grants the EXACT submodule a
file named, 14 distinct ones in a routed CAM run) is 90 OK, 0 held, 0
refusals, and
`TestCAMApp` holds 411 and fails 10 with 17 errors on none but is 1343 OK
with `--grant host.import:Path` alone -- and
what remains under routing beyond that is `TestArch`'s 11 guest-behaviour
cases); and the home directory must **exist** before
the run, or FreeCAD falls back to the real one.

A third trap, found 2026-09-18 by running the full `ctest` for the
first time in a while: `FormWidgets_Tests_run`'s three panel-mirror
cases passed alone and failed in company (21 passed, 2 failed), which
reads as a mirror bug and is not one.  The mirror's watch is
PAINT-driven (`QEvent::Paint` -> `markDirty` -> `_dirty`, and
`flush()` returns early when that set is empty), and `QWidget::show()`
makes a window visible but not necessarily EXPOSED: after any earlier
case has put a window up, the next one is mapped late, no paint
arrives, and the store emits nothing.  Every other state variable is
identical between a passing and a failing run -- same ids, same store
count, same running mirror -- so only the emitted-message count tells
them apart.  The fix is `QVERIFY(QTest::qWaitForWindowExposed(&host))`
after the `show()`; no amount of `processEvents()` or `qWait()` helps,
because waiting cannot map a window that was never mapped.  `Tests_run` gained
`ProxyImport.*` (7) and four `TypeImport.*` cases on 2026-09-09 (the
Proxy import rule, docs/Sandbox.md sec 11 item 1); the per-binary counts
below predate that.

A fourth trap, found 2026-10-12 on the first run of `LinkVibe` with the
`Transaction` branch merged: **do not hand the driven GUI tests a
`FREECAD_USER_HOME`.** `scripts/gui-test.sh` gives each test a profile of
its own (`--user-cfg`, private XDG cache and config) but not a home, so a
`FREECAD_USER_HOME` exported around `ctest` -- which is how a run is given
a `user.cfg` with `ImmutableShapeValues` off -- is one home for all of
them: a test that crashed or was killed leaves its recovery data there,
and the next ones start under a `DocumentRecovery` dialog (18 failures of
45 that day were that and nothing else). And the profile under
`Testing/gui/<name>/.iso` was **kept between runs**: what such a run left in it -- a theme
chosen, a language stored -- failed the next clean run too (7 more), until
`rm -rf Testing/gui/*/.iso`. Any second run did the same, home or not (the
same 7 on 2026-10-20). Since then `scripts/gui-test.sh` removes the
profile (`user.cfg` and the private config dir) at the start of each run
and keeps only the cache. Since 2026-12-24 it empties the row's whole
folder, as `gui-test.cmd` does, but for Qt's shader cache: a file an earlier
run left failed a row or passed it. Only a folder right under `Testing/gui`
of the build, or one the caller names as the run's own (`GT_OWN_OUT=1`);
a folder named by hand keeps what is in it. So a run with the freeze off is the gtest
binaries' alone (`ctest -E '^(Gui|Render)'` with the home), and the
driven tests run once, with no home, the freeze as it defaults.

**On Ubuntu 26.04.1, gcc 16.2, `main` (2026-11-01): Python 3998 OK, 19 skipped, 6
expected failures, with a real gmsh and CalculiX; `ctest` 1054 of 1054 not driven, and
driven 345 of 346, the one `GuiServeRequestBrowser`, whose driver's race is fixed since
(4 of 4 alone, two of them with the box saturated; no full driven run after that fix).**

A fifth trap, found 2026-11-01 on the first run on Ubuntu 26.04: **the box's
default font decided four driven tests.** `GuiPdPanelWidthsStickyColumn`,
`GuiExpressionEditor`, `GuiSheetViewOnRequest` and `GuiCaptureWaitsForExactEdges`
failed with Noto Sans, Ubuntu's default (9 pt: 17 px high, 7 average) and passed
with DejaVu Sans (14 and 6), nothing else changed. It reaches further than widths:
a spin box's narrow minimum is ten average characters and a line, so it stays at
80 px with the taller font; the docks grow, and a 1280 px window then has no room
for the split a spreadsheet's view asks for; a sketch's label is the application
font's height. `scripts/gui-test.sh` now states the font, DejaVu Sans from the conda
env, through `FONTCONFIG_FILE`, and `scripts/gui-test-profile.py` takes the variable
out again once Qt has read it: `GuiServeRequestBrowser` clicks a menu row by where
it stands, and a browser started by a test keeps the box's own fonts. A box with its
own `FONTCONFIG_FILE` exported keeps that one. **What a user of Ubuntu sees is the
Noto case, and nothing here tests it.**

A sixth, the same day: **a browser test's `phases.txt` was appended to and never
cleared**, so a SECOND run in the same work directory read the first's phases,
sampled the host at the wrong moments and failed 14 of 45 checks of
`GuiServeLogActsBrowser` with no defect behind them. `scripts/gui-test.sh` clears it
with the result file. A browser test SKIPS with no `PUPPETEER_PATH`, `CHROME` or
`build/wasm`, in a few seconds, and is counted as skipped, not passed (below).

**A GUI test's skip (2026-11-29).** A test that cannot run where it is -- no
browser, a screen too short for its gestures -- writes `SKIP <the reason>` to its
result file and claims nothing. `scripts/gui-test.sh` and `scripts/gui-test.cmd`
then end with exit code 77 ("GUI TEST SKIPPED: <the reason>"), which ctest counts
as skipped (`SKIP_RETURN_CODE 77`, set by `fc_add_gui_test`), and
`scripts/gui-test-suite.py` counts apart, neither a pass nor a failure. Only SKIP
lines and nothing else is a skip: a result with a SKIP beside PASS lines (one leg
of a test skipped, the rest run) is a pass, and one with a FAIL or an ABORT a
failure, as before. The SKIP line has to say why: a skip without its reason is a
test nobody can act on.

Until this, the 8 registered browser tests reported Passed on a box without the
browser tooling, having run nothing; now a full ctest there counts them skipped,
8 fewer passes and 8 more skips. The rule stands that a box installs what a test
needs rather than skipping it, so a skip is a box's stated gap, not a habit.
Which boxes run them, as of 2026-11-30 -- all eight pass on dell, on the Mac
mini and on Windows, with the same counts (serve-sketch3d 21, serve-shape-diff
13, serve-log 15, serve-log-acts 45, serve-request 9, serve-panel-two-users 15,
serve-undo 8, split-view 44):
- dell (Linux): Chrome for Testing 156, `puppeteer-core`, emsdk's node 24.19.
  **Not under `.conda/limited.sh`:** Chrome's renderer reserves about 1450 GB of
  address space at start and each of its other processes about 53 GB, while
  using under 200 MB of memory each, so no `ulimit -v` can hold it -- under the
  24 GB cap it dies at launch with a trace trap. The eight run under a limit on
  REAL memory instead (the user's word, 2026-11-30):

      systemd-run --user --scope -p MemoryMax=20G -- .conda/run.sh \
          ctest --test-dir build/conda-relwithdebinfo-801 -j1 -R 'Browser_tests_run$'

  with `PUPPETEER_PATH`, `CHROME` and node on `PATH` set, and `build/wasm`
  rebuilt first (docs/DevEnvironment.md). A ctest run without `PUPPETEER_PATH`
  skips them, saying so.
- the Mac mini (macOS 13.4): node from emsdk, `puppeteer-core` 24.10 and the
  regular Google Chrome, set by an environment file of its own; run by hand
  through `gui-test.sh`, since its ctest registers no GUI test (no xvfb).
- the Windows boxes: emsdk's node, `puppeteer-core` and the installed Google
  Chrome, set by their test environment script; through `gui-test.cmd`. The
  eight counts above with no FAIL, on one of them (2026-11-30, from Git Bash).
  Two of the eight failed in a full set an hour before, neither by a defect
  that is known in the program: serve-log-acts (43 of 45) by what is now read
  as the test's own sampling race -- the host samples "page undid" on its
  50 ms poll before the undo message is processed; a test-only fix is written
  and waits on a host-side dump to confirm it -- and serve-log by its driver
  clicking an element that was not there, seen once in 26 runs on the
  viewer-idb-probe stack, cause not found.
Each driver launches the browser headless with no profile folder named, so it
gets a throwaway one.

**Setting up the browser rows on Windows (2026-12-10).** No admin is needed,
and nothing goes into the repository or the user's own browser. Node comes
with emsdk (`<emsdk>\node\<version>_64bit`, put on `PATH`). In a tools folder
of your choice, outside the repository:

    cd <tools>\puppeteer
    npm init -y
    npm i puppeteer-core @puppeteer/browsers
    npx @puppeteer/browsers install chrome@stable --path <tools>\puppeteer\browsers

The last line downloads Chrome for Testing from Google's own storage into
`browsers\chrome\win64-<version>\chrome-win64\chrome.exe` (about 310 MB;
puppeteer-core is about 16 MB). The runner then needs two variables:

    set PUPPETEER_PATH=<tools>\puppeteer\node_modules\puppeteer-core
    set CHROME=<tools>\puppeteer\browsers\chrome\win64-<version>\chrome-win64\chrome.exe

The installed Edge or Google Chrome works as `CHROME` too (headless, with a
throwaway profile). Chrome for Testing keeps the test off the browser the
user browses with. **The plain `scripts/gui-test-suite.py` sets neither
variable**, so under it the browser rows SKIP ("PUPPETEER_PATH is unset").
Set them in the shell that runs the suite, or in a wrapper script. The
suite's summary counts the rows skipped for an unset variable on a line of
its own and names the variables. Keep `--out` short (above).

**DONE with no claim fails (2026-12-12, register 409).** A result file that
ends in DONE but holds neither a PASS nor a SKIP line judged nothing: a test
that threw before its first claim, outside its per-case catch, and still wrote
DONE from a `finally`. `scripts/gui-test.sh` and `scripts/gui-test.cmd` reported
that "GUI TEST OK"; they now fail it ("DONE with no claim", exit 1).
NOTE and INFO lines are not claims: a test that can judge nothing where it runs
says SKIP (`titlebar-switch-maximized.py` wrote NOTE and was counted a pass).
`GuiTestVerdict` (`tests/scripts/gui_test_verdict_test.sh`) runs the launcher
whole on a stand-in for FreeCAD that only writes the result file, nine results
and their verdicts (`gui_test_verdict_cmd_test.py` the same of
`scripts/gui-test.cmd`). Before landing, the newest result of each of the 691
registered tests on this box was read: 657 had one, and the only ones with no
PASS or SKIP line were that title-bar test and the two user-shader rows, which
write no DONE at all.

**A browser test under a deep work directory (Windows, 2026-11-29).** puppeteer
makes the browser's profile in the temporary folder, and `scripts/gui-test.cmd`
points TEMP at `<outdir>\tmp`. Under a deep `<outdir>` the profile's IndexedDB
files passed 260 characters; the store then failed to open (Edge) or never
answered (Chrome for Testing), and the browser viewer drew nothing for 30 s --
read first as a SwiftShader fault, which it was not: the two browsers report the
same renderer. Node now gets a short temporary folder of the box's own
(`scripts/gui-test-node-tmp.js`, through NODE_OPTIONS; removed when node exits),
everything else keeps `<outdir>\tmp`, and the launcher warns when `<outdir>` is
over 119 characters, since a test writes up to about 140 below it. The viewer no
longer waits on a broken store either: it opens it once at start and goes to the
network on an error or after 3 s (`startStoreProbe`, `src/Gui/Renderer/wasm/main.cpp`).

**Read the python total as a checksum on the build, not just on the code.**
A short count means a module is missing rather than a test failing, and the
run still says OK, so nothing draws attention to it. Two seen so far:
**2538** is a tree with `BUILD_FEM=OFF` (all of `TestFemApp`, 90 tests), and
**1197** is a tree with a stale pre-rename `Mod/Path` shadowing `Mod/CAM`
(`TestCAMApp`, 1343). Both were build trees whose caches predated the
setting that was supposed to fix them -- see the preset-vs-cache trap in
`CLAUDE.md` and the stale-module sweep in `docs/DevEnvironment.md`.

The C++ side had never been fully green before this date: four of its
targets did not link at all. What was actually wrong with each is recorded
in section 6.

## 1. Running them

### Python

    cd build/conda-relwithdebinfo-801
    mkdir -p /tmp/fchome
    QT_QPA_PLATFORM=offscreen FREECAD_USER_HOME=/tmp/fchome \
      script -qec "~/works/sw/fcad/.conda/run.sh ./bin/FreeCADCmd -t 0" /dev/null > pytest.log

**Every part of that line is load-bearing** (verified 2026-08-30 by leaving
each out):

- `script -qec ... /dev/null`: `FreeCADCmd -t 0` needs a pty; without one a
  CAM sanity test dies on `[Errno 9] Bad file descriptor` and takes the rest
  of the run down with it.
- ifcopenshell, which `TestArch` imports at module level: without it the whole
  ~280-test module collapses into one loader error and the run shrinks to
  ~2349 tests. **No `PYTHONPATH` is needed any more**, which is why the line
  above no longer carries one (verified 2026-09-23: a 2794-test run with zero
  import errors). It is installed into `.conda/freecad` itself --
  `ifcopenshell 0.9.0alpha0 py312h42c36f5_8`, staged as a local package file
  in `~/works/sw/dl`, not pulled from conda-forge. The older recipe staged the
  fork's own 0.9 source build in `~/works/sw/pyifc`, RPATH-linked into
  `~/works/sw/ifcopenshell-build-801`, and passed
  `PYTHONPATH=$HOME/works/sw/pyifc`; **that directory is gone.** The warning
  that came with it still holds for the conda-forge build: installing
  `ifcopenshell` from conda-forge drags in a conda `occt`, which must never
  enter the dev prefix (see the smesh discussion in
  `docs/DevEnvironment.md`).
- `FREECAD_USER_HOME=/tmp/fchome` (any scratch dir): keeps user-installed
  addons out of the headless run. `~/.FreeCAD/Mod/FreeCAD_SketchArch` calls
  `FreeCADGui.addCommand` at import time, which errors ~117 Arch tests
  under `FreeCADCmd`.
- The env also needs `pyyaml` and `ply` (CAM and FEM import them at module
  level); they are pip-installed into `.conda/freecad` (2026-08-30) --
  pip, not conda, so nothing else in the env is re-solved.

**That form is GNU `script`, and it fails on macOS.** BSD `script` has no `-c`
and rejects it outright (`script: illegal option -- e`), so on the mac box the
same run is:

    cd build/mac-relwithdebinfo-801
    mkdir -p /tmp/fchome
    FREECAD_USER_HOME=/tmp/fchome \
      script -q /dev/null ~/works/sw/fcad/.conda/run.sh ./bin/FreeCADCmd -t 0 > pytest.log

Note the shape differs as well as the flags: BSD takes the output file first and
then the command as plain arguments, not as one quoted string.

A single module instead of everything: `FreeCADCmd -t TestPartApp`, or from
the Python console `import Test; Test.runTestApp()`.

Give a run its home, as both lines above do. A `-t` run given none makes
one of its own and says where (register 320, see "The account's own
profile" below), so leaving it out no longer touches your settings. But the
home a run makes is removed at its end, and with it whatever a failed test
left there to look at.

#### Python, split by module

    scripts/pytest-split.sh

runs every module of `FreeCAD.__unit_test__` in a `FreeCADCmd` of its own,
six at a time, each with its own profile and temporary directory, and
prints a line per module and the totals (`--help` has the options; module
names as arguments run only those). Measured 2026-11-13 on this box (20
cores): 150 s for the 358 s of `-t 0`, and the same 4388 tests, 53 skipped,
6 expected failures. The longest modules set the time: `TestPartDesignApp`
137 s, `Document` 68 s, `TestPartApp` 59 s.

Measured again 2026-12-24 (register 1045; 6 cores, 12 threads, 31 GB, with
OpenFOAM and every sample set there), at `--jobs 4`:

| | wall | tests |
|---|---|---|
| `-t 0`, one process | 4914 s | 6656 |
| by module, in the order of the list | 2721 s | 6688 |
| the long ones first, the fluid module in two | 2563 s | 6685 |

The same suite by name: the difference in number is that of the three trees.
The long modules start first (`FIRST` in the script), and one is run in two
(`PARTS`): `TestFluidWorkbench_part` has the tests of `FluidTests.TestOpenFoam`,
`TestFluidWorkbench_rest` every other one, so nothing added is left out. It
gained little, as OpenFOAM's 56 tests are the whole wall time: 1787 s alone on
the box, 2562 s beside three others. The five longest of them are 1001 s. Then
`TestAssemblyWorkbench` 1491 s, the rest of Fluid 1481 s, `TestPMIApp` 820 s,
`TestPartDesignApp` 664 s, `TestWorkerPool` 579 s. All of it is 8450 s of work,
so four at a time cannot be under 35 minutes on that box, however it is cut.

What it needs of memory is about 2 GB, 2.5 at most but for one peak of
10 GB: `AssemblyTests.TestConflictingSolve` left 26 documents open, each with
workers of its own (the same peak in the GUI rows that run the assembly tests
at the program). It closes each now.

**Why it exists: `-t 0` under an address-space limit dies, and not on a
test.** One process running everything reserves 16.8 GB of address space
and uses 1.1 to 1.6 GB of it. What is reserved, at 15.2 GB:

| | reserved | why |
|---|---|---|
| glibc malloc arenas | 5.6 GB | 90 arenas of 64 MB, one per thread; about 110 threads, from pools sized to the cores (OpenBLAS 19 on `import numpy`, OCCT 15, Qt 19, libgomp 19, V8 15, Python 21) |
| V8 | 4.8 GB | the expression sandbox (Pyodide on V8): a 4 GB wasm memory reservation and a 512 MB code range |
| OpenBLAS | 2.5 GB | 20 buffers of 128 MB |
| thread stacks | 0.9 GB | |
| libraries | 0.6 GB | |

Under `ulimit -v 16000000` the run gets to its last modules and then a
thread cannot be created: "terminate called without an active exception"
out of `App::Document::saveToFile`, which reads like a crash in the test
that happened to be saving. It is the limit. Three ways round it, any one
of which is enough:

- no limit, or one of 32 GB;
- `MALLOC_ARENA_MAX=8 OPENBLAS_NUM_THREADS=1` in the environment, with
  which the same single process peaks at 7.65 GB in the same time;
- the split, which sets those two and gives each process 8 GB
  (`--cap`).

Two things the split has to get right, both of which cost a wrong answer
when they were missed: each process needs its own `FREECAD_USER_HOME`
*and* its own `TMPDIR`, because tests save documents under fixed names;
and the expression sandbox's guest lives in the profile, so a scratch
profile without it skips 29 sandbox tests ("no sandbox guest in this
build") -- the script links the user's `Pyodide` directory into each
profile.

#### Audit the Python environment first, on a new box

A green `ctest` says nothing about the Python side: `FreeCADCmd` links no
Coin and imports no workbench, and every gtest suite is C++. A box can be
478 of 478 with Draft, Arch and importDXF unable to import at all -- which
is what the macOS box was for three days, missing `typing_extensions` and
`pivy` (`DevEnvironment.md`, "The Python packages the create line does not
install"). Run this before the suite, as `FreeCADCmd audit.py`; it writes
to a file because a script's stdout does not reach the console there:

```python
import FreeCAD
out = open("/tmp/deps.txt", "w")
for m in ("pivy", "typing_extensions", "ply", "yaml", "requests",
          "defusedxml", "git", "shapefile", "pysolar", "ladybug",
          "opencamlib", "debugpy", "six", "lark", "numpy", "matplotlib",
          "Draft", "Arch", "BIM", "TechDraw", "Material", "importDXF"):
    try:
        __import__(m)
        out.write("ok      %s\n" % m)
    except Exception as e:
        out.write("MISSING %-20s (%s)\n" % (m, e))
out.close()
```

### Python that needs the GUI

`FreeCADCmd -t 0` above is headless, and the Gui binary has no `-t` mode, so
a unittest module that needs a real view provider or a real widget cannot run
in either. Those modules run from `scripts/sandbox-gui-gate.py`, which the GUI
executes at startup; `$SANDBOX_GUI_GATE_MODULES` selects them and the verdict
is the last line of `$SANDBOX_GUI_GATE_RESULT`, not the exit code.

    cd build/conda-relwithdebinfo-801
    QT_QPA_PLATFORM=offscreen FREECAD_USER_HOME=/tmp/fchome2 \
      SANDBOX_GUI_GATE_MODULES=ViewProviderHooks,ViewProviderChain \
      SANDBOX_GUI_GATE_RESULT=/tmp/gate.txt \
      timeout -k 5 300 ~/works/sw/fcad/.conda/run.sh \
      ./bin/FreeCAD ~/works/sw/fcad/scripts/sandbox-gui-gate.py

Most of the default module list is the sandbox gates of `docs/Sandbox.md` 7.9,
which need `xcb` under Xvfb and a guest runtime. `ViewProviderHooks` and
`ViewProviderChain` are the exceptions and run on `offscreen` with neither:
between them they are the only cover the tree has for
`ViewProviderFeaturePythonImp`, every hook of which is invisible to both
suites above. `ViewProviderHooks` (10 cases) pins which hook each view query
reaches and what arguments the Proxy is handed, per the table in
`docs/ProxyChain.md` sec 3, and what a Gui document observer is handed while
a view provider is made (docs/TransactionLogJournal.md sec 27.19); `ViewProviderChain` (17) is the view half of the
proxy chain -- `ViewProxyExp`, the walk, the deferred attach and a
spreadsheet as an extension (`docs/ProxyChain.md` sec 4.4). Its App-side twin,
`FeaturePythonChain`, is headless and rides the Python suite. `PartGroupView`
(3) is a third that needs no guest: where a plain group inside an `App::Part`
is selected, and that a Part which was only opened is not a modified document.
`TreeEntries` (4) is a fourth: the tree view keeps no entry of an object that
has no row, counted by `FreeCADGui.treeTableStats()`, so a closed document
leaves nothing for the next one's objects to be mistaken for; and it lists no
change of an object that is gone (`changedGone`), taken away or closed with
its document before the tree's next pass.
`PartDesignTests.TestFilletPanel` (5) also runs on `offscreen`: it opens the
fillet task panel and drives its setback corners (`docs/CornerBlending.md`
9.6). On macOS no edit panel could open on `offscreen` before 2026-10-07 --
`QuarterWidget::paintEvent` made a GL call before checking it had a context,
which Linux's GL dispatch ignores and macOS's libGL crashes on.

The whole default list, run the way the script's header says (`xcb` under
Xvfb, `FCX_PYODIDE` set), is **70 cases in 13 modules, OK, none skipped**
(2026-10-05, SketcherPort at `28e600293c`, 73 s; 70 tests, OK again on 2026-10-09 at `164bd7b71e`, 52 s, the drains' turn and the take-in of edge sets, at `224d452194`, 52 s, the hold by document, at `789831d57e`, 52 s, a boxed shape meshed out of view, at `7a0e26be94`, 52 s, the landing pump's turn, at `fc74256a24`, 52 s, first pictures before refinements, on 2026-10-08 at `e8c60bacfc`, 52 s, the progressive drains keeping their budget, at `8549ea72e2`, 53 s, the pre-mesh and the level-of-detail refine on private twins, at `f07e17dc68`, 56 s, the view following a selection, on 2026-10-07 at `052fea82aa`, 55 s, a pre-mesh claim over its shape's faces and the exit with a document open, at `fbd65293ac`, 53 s, the pre-mesh claims that survive a clear, at `865c94a0b2`, 54 s, a spreadsheet's view named for its object, at `0a95038b3d`, 54 s, clear of the overlaid docks and kept for a view that is no 3D view, at `7a45fa84b4`, a task panel over its view as an overlaid dock, at `50560fcf27`, a task panel beside its view, and at `c969119033`, 53 s, where a task panel goes as a state of its view -- run with the panels in the combo view, as every run of it so far; on 2026-10-06 at `68f95d11fd`, 73 s, where the panel mirror's listener to `Control().signalShowDialog` takes the dialog's owner, and at `e81747aafd`, 58 s, a selection per view; and at `03c509ac9a`, 55 s, where a dialog's page is shown only while its view is active and `Control` keeps a record per dialog; and on 2026-10-07 at `0c5cb84070`, 55 s, where a page can stand in its view -- run with the panels in the combo view, the default: the panel mirror with a panel IN its view was not run). **Run it with the `FREECAD_USER_HOME` the header names, an existing one.** With a fresh home the document-recovery dialog comes up at start -- the gate does not isolate the cache, and whatever recoverable document an earlier crash left there is offered -- and the panel mirror takes it for a top-level dialog: two `SandboxPanelMirror` cases fail on seven widgets left over and a third waits for ever. A gate killed by its timeout leaves a lock and a document directory in the real cache for the next run to find. Neither suite above runs
any of it, so a merge that touches the panel or tool bar mirror is not
verified until this has run.

**What another FreeCAD wrote, read here.** `scripts/appearance-files-check.py`
(96 checks, `$FILESCHECK_OUT`) is a GUI run of its own, like the
`transaction-log-*-check.py` scripts: it reads
`data/tests/LooksByUpstream114.FCStd` and `data/tests/LooksByFork2025.FCStd`
-- written by upstream's 1.1.4 release image and by this fork's of
2025-10-15, each running `scripts/appearance-files-make.py` -- against what
each of those builds showed of its own file, saves each at schema 4 and at 5
and reads it again, and writes to a body's and a link's view provider as a
script written for any FreeCAD does (docs/ShapeAppearanceDesign.md sec
14.6.10, step E). The two files are data, not fixtures to make again: a new
one needs the image it is named for. A document read at schema 5 has its
view providers when the event loop has got to them, so the script waits for
them; `obj.ViewObject` asked for before that makes them.

**A shape at two states.** `scripts/transaction-log-shapediff-check.py` (132
checks, `$SHAPEDIFFCHECK_OUT`; the last 18 are what a merge would make and
a conflict asked, from the merge dialog, sec 32.17) is a GUI run of its own: a shape property's
two values of the transaction log shown over the object -- asked of the view
provider, from an op of a row in the log panel, and from a change in the
merge dialog -- with what became of each face, the overlay's nodes, and that
showing writes no row and no undo step (docs/TransactionLogJournal.md sec 32.9);
and of the whole of a row, of a version against now and of a merge, the
objects chosen in the bar as an attachment's references are (sec 32.10,
32.13); and a shape kept in the file from the
panel (sec 32.11), with the panel's list of the kept (sec 32.12); and the
merge's preview open beside the document, not modal (sec 32.15); and the two
shown by their material, with its volumes, and of two heavy solids not
waited for (sec 32.16).
The offscreen platform draws nothing: for the look, run
`~/.cache/txnlog-sd/pic/pic.py` under `xvfb-run` and read the pictures.

**Who may what of a branch.** `scripts/transaction-log-access-check.py` (38
checks, `$ACCESSCHECK_OUT`) is a GUI run of its own: the log panel's
"Access..." dialog worked through its widgets -- the users the log knows, a
read set, a write from a version, said again, removed, a user put in a
group (sec 32.32) -- "Serve branch..." pressed for a document that is served
and its name answered, asked again for the branch it serves (sec 32.31), the merges
asked for in the panel's request list, merged from the preview and rejected
from the menu, and two things of the log a client's ops lean on: a write is
not said from a version of another branch, and an apply refused for a
conflict leaves a merge that was undone to be redone
(docs/TransactionLogJournal.md sec 32.25). The ops themselves are
`tests/gui/serve-log-acts.py`, a driven test.

**A document with no window.** `scripts/transaction-log-hidden-check.py`
(8 checks, `$HIDDENCHECK_OUT`) is a GUI run of its own: a branch served in
a document of its own, which has no window, saved -- the warning says first
that it is not the branch the file is checked out on -- and the last window
closed with it open, the question answered Cancel, "Leave Hidden" and "Show
Them" in turn, and a window closed while another has one asking nothing
(docs/TransactionLogJournal.md sec 32.30). A box it answers is answered by the
step that raised it alone: a timer of a step that has ended answering the
next step's box was why its first runs failed.

**A shape the log let go.** `scripts/transaction-log-letgo-check.py` (17
checks, `$LETGOCHECK_OUT`) is a GUI run of its own: a file saved, closed
and opened again, whose log -- the file's copy -- has none of its rows'
shapes, and the log panel's bar and the merge dialog showing them all the
same from each state's own document, closed when nothing shows them
(docs/TransactionLogJournal.md sec 32.33). Its volumes are those of a ten by ten
box with a hole of radius 2, so they are exact.

**A merge's result made again.** `scripts/transaction-log-mergeresult-check.py`
(14 checks, `$MERGERESULTCHECK_OUT`) is a GUI run of its own: the merge
dialog drawing an object theirs removes as gone, against theirs and against
the result, and the result made again in the one document as the sides
change, kept under another pair and closed with the dialog
(docs/TransactionLogJournal.md sec 32.34). Hold a Python reference to an object
across a branch switch and it is of an object deleted: the switch makes the
objects again, so the check and its Python twin read them by name or id.

**A file sent in pieces.** `scripts/transaction-log-request-check.py` (rq,
57) sends 60 MB in fifteen pieces through the control ops from the host's
own Python, and takes one up again on another connection; and
`tests/gui/serve-request-browser.py` (ctest `GuiServeRequestBrowser`, 9)
has Chrome send the same size through the page's menu, through a TCP relay
of the test's that cuts the connection a third of the way
(docs/TransactionLogJournal.md sec 32.36, 32.37). Both raise the upload limit
and what may wait for the run and put them back: these checks run on the
user's own `user.cfg` -- `FREECAD_USER_HOME` does not move it -- so a check
that leaves a share setting changed leaves it changed for the desktop too.

**A child view provider.** `scripts/appearance-child-check.py` (28 checks,
`$CHILDCHECK_OUT`) is a GUI run of its own too: a `Part::FeaturePython`
that is a link, made with its proxy as FreeCAD_assembly3 makes its part
group, and a child view provider on it mapped from its parts; and a child on
a plain `App::Link`, which has no object to keep its looks and keeps them
itself -- names, an edge, the faces of what the link shows, a list by number
-- each read back at schema 5 and at 4 (docs/ShapeAppearanceDesign.md sec
14.6.11). What it expects is what this fork's release image of 2025-10-15
showed of the same steps, where that was one thing. Assembly3 itself is not
in the gates: it is cloned beside this tree (`~/works/sw/FreeCAD_assembly3`)
and run with `~/.cache/txnlog-e/tools/probe_asm3.py`. Do not let the event
loop run with it loaded and no solver installed -- `Gui.updateGui()` opens
its "install a solver" prompt, modal, and the run waits for an answer.

**Editing a test module means copying it into the build tree.** The modules
are installed, not read from `src/`, so an edit to `src/Mod/Test/<M>.py` does
nothing until `cmake --build` copies it, or you copy it yourself into
`build/<tree>/Mod/Test/`.

### C++

The suites are built only when `ENABLE_DEVELOPER_TESTS` is on:

    cmake -S . -B build/conda-relwithdebinfo-801 -DENABLE_DEVELOPER_TESTS=ON
    ~/works/sw/fcad/.conda/run.sh cmake --build build/conda-relwithdebinfo-801
    cd build/conda-relwithdebinfo-801 && ~/works/sw/fcad/.conda/run.sh ctest

**The flag is safe to leave on.** It used to break a plain `ninja` and there
was a standing rule to keep it off; that rule is retired, every target
builds. It costs build time and nothing else.

`ctest -j` is safe too, and is exercised -- see section 5.

**Set `QT_QPA_PLATFORM=offscreen` for a headless run.** One suite,
`QuantitySpinBox_Tests_run`, is a QtTest that constructs widgets, so with no
`DISPLAY` it aborts on "could not connect to display" and ctest reports
452/453. `offscreen` is enough -- it needs a platform plugin, not a GPU:

    QT_QPA_PLATFORM=offscreen ~/works/sw/fcad/.conda/run.sh ctest -j6

One binary directly, which is the fastest loop while working on a suite:

    ./tests/src/Mod/Part/TopoShapeEx_tests_run --gtest_filter='*makEBoolean*'

### C++ on macOS

Green: **490 of 490** on 2026-09-10, 112 s with `-j 4`, one entry
disabled -- the same `FeaturePartCommonTest.testHistory` as everywhere
else -- on macOS 12.7.6 Intel with conda clang 23.1.0. That is measured
on the tree merged with the Windows box's work, so the three platforms
are green on the same source. It was 478 of 478 on 2026-09-07; of the
twelve added since, three arrived with the merges and nine are
`TestLibraryPaths`.

It took eleven fixes to build at all and four more to pass;
`SceneServerPort.md` 7.7 has the whole bring-up. In short: two
tests leaning on a fast box and a real `/tmp`, and the two vg smokes,
which aborted inside `bgfx::init()` because bgfx builds its screenshot
blit pipeline against a swap chain that a headless Metal context does not
have. That last one is an engine bug, fixed in the fork, and both smokes
now pass on Metal.

The two SceneServerPort stage 5 targets, which were all that had been
built before the tree was:

- `SceneServerWire_tests_run` -- **17 of 17 passing**, `listensOnIPv6Too`
  running rather than skipping.
- `PublishOnly_tests_run` -- **5 of 5 passing** since the dyld port
  (2026-09-06). It was 4 passing and 1 skipped: `noGraphicsDeviceIsCreated`
  read `/proc/self/maps`, which macOS does not have, and the case guarded
  itself. It now enumerates the loaded images through `<mach-o/dyld.h>`,
  and refuses the macOS renderer plugins rather than the frameworks dyld
  maps at launch anyway -- `SceneServerPort.md` 7.6 has the image list.

The stack, and the four source fixes the two stage 5 targets needed, are in
`DevEnvironment.md`, "macOS stack"; the eleven the rest of the tree needed
are in `SceneServerPort.md` 7.7. The GUI tests do not register there for
the same reason as on Windows: their guard looks for `xvfb-run`. Run by
hand, `GuiServeSelectionEcho_tests_run` passes -- eight PASS lines and
`DONE`, 2026-09-07; see "The GUI tests" below for the command.

### The Python sandbox on macOS

Set up on mini 2026-11-14, so that its tests run there rather than fail
or skip (docs/PyodideHost.md has the design):

- **V8**: `v8-embed` from the user's channel (it is in the recipe), into
  the dev env: `~/miniforge3/bin/conda install -p .conda/freecad
  -c realthunder -c conda-forge v8-embed` -- a dry run first; it added
  that package alone. Its dylib says macOS 13.5 and mini runs 13.4: the
  linker warns, and it loads and runs.
- **The build**: a tree configured before it was installed keeps
  `BUILD_EXPR_PYODIDE_HOST` and `BUILD_EXPR_IMAGE_HOST` OFF in its cache;
  reconfigure with both ON, `-Dv8-embed_DIR=.conda/freecad/lib/cmake/
  v8-embed`, `FREECAD_FCX_IMAGE_WHEEL` (the wheel from PyPI, PyodideHost.md
  sec 12.3, renamed to its `pyodide_2026_0_wasm32` tag, in
  `build/pyodide-guest/dist`) and `FREECAD_BUNDLED_WHEELS` (ipywidgets
  8.1.9 and traitlets 5.14.3, `pip download` into `build/sandbox-wheels`),
  as the conda presets name them.
- **The runtime**: `freecad.pyodide.install_runtime()` run once by
  ThunderealCmd with `FREECAD_USER_HOME=~/works/sw/pyodide-home`, which
  puts pyodide 314.0.6 in `~/works/sw/pyodide-home/Pyodide/314.0.6`.
  Then `freecad.pyodide.install_package("numpy")` the same way: the
  on-demand install a user gets, from pyodide's CDN against the lock's
  sha256, into `~/works/sw/pyodide-home/Pyodide/packages`.
  ExpressionPyodideOfferTest runs offline and takes the numpy wheel from
  there (or from beside a full distribution's runtime). ctest is run with
  `FREECAD_USER_HOME=~/works/sw/pyodide-home`; the GUI tests run on a
  profile of their own, thrown away, so they are handed the runtime as
  `FCX_PYODIDE`.

With those, `ctest -R 'ExpressionImage|Pyodide|Sandbox'`: 76 pass and
the eight `ExpressionImageBenchTest` benchmarks stay disabled, as they
are everywhere; sandbox-console-serve 30 of 30 and
sandbox-console-browser 11 of 11.

### Python on macOS

**Run in full for the first time on 2026-09-10**, on
`build/mac-relwithdebinfo-801`: **2680 tests in 126 s**, 2 failures and 1
error, 49 skipped, 6 expected failures. Only `TestFemApp` had ever been run
on this box before.

The three that do not pass are the box, not the code, and all three are the
same gap -- there is no mesher installed:

- `test_GMSHTransfiniteAutomation` and `test_GMSHTransfiniteManual` fail with
  "0 != 91" and "0 != 31" nodes. `/usr/local/bin/gmsh` is a **171-byte stub
  from January 2022** whose shebang names a `FreeCAD.app` that no longer
  exists, so FreeCAD finds a gmsh on PATH, runs it, and gets nothing back.
  There is no real gmsh and no python `gmsh` module here.
- `test_GMSHAdaptiv` errors with `FileNotFoundError: CalculiX binary not
  found`. Not installed either.

Installing either means adding to `.conda/freecad`, which is where the vtk
pin lives -- ask before doing it.

**The first run also found a real defect, and it is worth how it looked.**
It came back with 18 errors, 17 of them `LookupError: Material not found`
out of `TestMaterialCanonical`, `TestMaterialClipboard` and
`TestShaderGraph` -- which reads exactly like a missing or unwritable user
material library, an environment gap of the kind the other three are. It was
not. A library strips a leading "/<its own name>" off any path it is given,
with a plain `startsWith()`, so the library named **User** took the "/User"
off the front of every absolute path under a macOS home and keyed each card
at "s/someone/...". A card saved into the User library could not be read
back at all: the file was on disk in the right place and the lookup said
Material not found. Fixed in `af6f58a0d0` with `TestLibraryPaths` beside it;
"/home/someone" and "C:/Users/someone" do not start with "/User", which is
why only this platform ever saw it.

Read that as the general lesson for this page: a failure in a suite that has
never run on a platform is not evidence of an environment gap, however much
it looks like one. Two of the three above are; the seventeen were not.

### C++ on Windows

Green there too as of **2026-09-04**: **472 of 472 passing** on
`build/win-relwithdebinfo-801`, 473 registered, the same one entry disabled.
22s with `-j 6`, 89s serial.

That is 473 against the 453 above, and the difference is the date rather than
the platform: 444 expanded cases and 29 whole-binary entries here, against 427
and 26 on 2026-08-28, from suites added since (`MaterialXGen_tests_run` alone
is 48 cases). Section 2 explains why the two kinds of entry count differently.

**2026-09-06: 477 of 477**, 478 registered, 27s with `-j 6`. The scene
server's own new suite is among them and passes -- `SceneServerWire_tests_run`,
17 cases over real sockets, the Windows half of stage 5 of
`SceneServerPort.md` (section 7.5 there). Two vg smokes arrived with the same
pull and both failed on this platform the first time they ran, for reasons
that were about bgfx on Windows rather than about the code under test. Both
are fixed, and both are worth reading before trusting a Windows render
result: below.

    D:\works\sw\tools\ctest-fcad.cmd -j 6

which is only `cd` plus `run.cmd`; a plain `.conda\run.cmd ctest` from the
build directory is the same thing. `QT_QPA_PLATFORM` is a Linux concern --
there is a desktop here and the QtTest suite uses it.

**`ENABLE_DEVELOPER_TESTS` is OFF in the Windows preset and has to be forced
into a tree that already exists**, because `cacheVariables` only seed a fresh
configure (the trap `CLAUDE.md` describes). `CMakeUserPresets.json` is a local
file, so flipping it there is per-box:

    .conda\run.cmd cmake --preset win-relwithdebinfo-local -DENABLE_DEVELOPER_TESTS=ON

Five things were in the way, none of them a stale test, and all five are
fixed. Four were MSVC being stricter or Windows exporting less:

- `Toponaming_tests_run` -- `return {}` for a `Base::BoundBox3d`. Its
  six-bound constructor is `explicit` (with defaults for every argument), and
  MSVC will not use an explicit constructor for an empty braced return.
- `TopoShapeEx_tests_run` -- `std::numbers::pi` with no `<numbers>`, which
  libstdc++ hands over through another header.
- `Material_tests_run` -- `MaterialLoader::getMaterialFromFile` unresolved:
  `MaterialLoader` is not an exported class, so nothing carried that member
  out of the DLL. It has `MaterialsExport` of its own now.
- `RenderCacheMapBench_tests_run` -- `SoFCRenderCache::_Material::init`
  unresolved. `SoFCRenderCache` is `GuiExport`, but **a nested class is not
  exported with its enclosing one**, so the member needs its own.

The fifth was the suites finding nothing to run:

- `MaterialXGen_tests_run` failed all 48 cases with "the MaterialX data
  library is missing from this install". The build handed it
  `${CMAKE_BINARY_DIR}/share/Renderer/`, and `CMAKE_INSTALL_DATADIR` -- what
  actually stages that library -- is **`data`** on Windows. The test's guard
  does not catch this: `dataLibraryPath()` returns a path whether or not
  anything is there, so a wrong root fails loudly rather than skipping, which
  is the right way round.

**And `ctest` itself could not run a single case.** Windows has no rpath, so a
test exe finds `FreeCADApp.dll` in the build's `bin`, and `Part.pyd` under
`Mod\Part`, only through `PATH`; without them it dies at load with
`0xc0000135`, which ctest reports as an abnormal exit with no output -- it
reads as the test crashing rather than as the loader never getting there. And
`PRE_TEST` discovery hits it first, so one failed discovery aborted the run
before anything else was tried.

`tests/CMakeLists.txt` now carries the path per target, from
`TARGET_RUNTIME_DLL_DIRS` -- every directory that target's own dependencies
live in, so there is no list to maintain. It goes in two ways, and they are
not interchangeable:

- The `add_test()` suites take it as the test property
  `ENVIRONMENT_MODIFICATION`, one `PATH=path_list_prepend:` entry per
  directory, separated with `$<SEMICOLON>`. Not an escaped `\;`: the property
  is written into `CTestTestfile.cmake` as a bracket argument, where a
  backslash is literal, and ctest then reads the whole thing as **one**
  modification -- prepending `PATH=path_list_prepend:` to `PATH` as if it
  were a directory.
- The six `gtest_discover_tests()` suites need the path one step earlier, for
  the discovery run, and only `TEST_LAUNCHER` (CMake 3.29) prefixes that
  command. It gets one `--modify` per directory, because GoogleTest carries
  the launcher as a CMake list through a `-D` round trip that splits on `;`.
  Set it **before** `gtest_discover_tests()`: the module reads the property
  when it is called, not when the build is generated.

Do not merge the two. A launcher on an `add_test()` target arrives as one
argument, semicolons and all, which prepends `--modify` and the rest to `PATH`
as though they were directories and leaves the real ones out -- and the tests
that happen to need only their first directory still pass, so it looks like it
works.

**Reproduced on a second Windows box, 2026-09-07: 477 of 477 in 127 s with
`-j 8`** -- but only after redirecting `TMP`. First run there, one entry timed
out:

    453 - DeferredLoad_tests_run (Timeout)

Nothing was wrong with it. Every case *passed*; each merely took **85 to 106
seconds** instead of milliseconds, and fifteen of those overrun ctest's 1500 s
default. The cost is in the fixture's teardown, not in the code under test:
`removeArchiveAndBackups()` has to find whatever a save left beside the
archive, so it walks `getDirectoryContent()` of the archive's directory and
stats every entry. The archive is a `getTempFileName()` path, so that
directory is `%TEMP%` -- and that profile's `%TEMP%` held **63,167 files**. The
suite is O(files in the temp directory), once per test.

Pointing `TMP`/`TEMP` at an empty directory takes the same binary from a
1500 s timeout to **3.11 s**. `ctest-fcad-cleantmp.cmd` is `ctest-fcad.cmd`
with those two variables set; a temp sweep does just as well. Worth knowing
generally: any suite that saves into `%TEMP%` and then looks for its backups
inherits this, and it degrades gradually rather than failing, so it presents
as "that test got slow".

**It came back, on the FIRST Windows box, 2026-09-10.** `%TEMP%` there held
**68,282** entries -- 66,885 loose `.tmp` files spanning 2024-03 to that day,
accumulating about 2,400 a day -- and `DeferredLoad_tests_run` hit the 1500 s
timeout again after 35 minutes. So this is periodic maintenance, not a
one-time fix on one machine. Sweeping the loose files out of the top level
(68,118 deleted, 206 MB; the 127 subdirectories left alone, and anything
touched in the last hour or held open skipped) took the suite to **12.29 s**
against the real `%TEMP%`.

**And again, 2026-09-26**, on the same box: 41,626 entries (40,478 loose
`.tmp`, so about 2,500 a day since the sweep), a 25-minute timeout under
`ctest`, and **14.8 s** through `ctest-fcad-cleantmp.cmd`. Swept (40,506
loose `.tmp` older than an hour, 57 MB; `claude\` and the ssh-agent socket
untouched), it passes against the real `%TEMP%` again. A timeout on this
suite is the temp directory until shown otherwise.

**Two things a sweep must not take with it, one of them learned the hard
way.** `%TEMP%\claude` holds a live agent session's scratchpad and its
background-task output files. And **`/tmp` in Git Bash IS `%TEMP%`**, so
`/tmp/ssh-agent-<user>.sock` -- the fixed socket `D:\works\sw\ssh-load.sh`
puts the unlocked key's agent on, which `~/.profile` attaches every shell to
-- is a loose file in the top level and gets swept with the rest. The agent
process survives and is then unreachable: the port and cookie it listens with
existed only inside that file. Every `git push` over SSH fails with
"Permission denied (publickey)" until someone re-runs `source ssh-load.sh`
and re-enters the passphrase. Exclude `ssh-agent-*.sock`, or sweep only
`*.tmp`, which is where all the growth actually is.

**2026-09-20: `PublishOnly_tests_run` compiles and passes here, the first
time that target has been built on any Windows box.** It had been wrapped
in `if(UNIX)` since it was written; the gate blamed two things, BSD
sockets and image enumeration, and only the second was ever real
(`1bbb558119` -- `SceneServerWire_tests_run` ten lines below had been
testing the same server over Boost.Beast on every platform all along).
5 of 5 pass in 1.17 s, `putsARealSceneOnTheWire` among them: a real Beast
HTTP exchange against the live scene server, in 6 ms.

The case worth the words is `noGraphicsDeviceIsCreated`, which reports
**OK rather than SKIPPED**. That matters because `mappedImages()` returning
an empty list is a skip, not a pass -- so an OK here is evidence the
`EnumProcessModules`/`GetModuleFileNameExA` port actually ran and the
forbidden-name scan really happened. **And the scan discriminates on this
box rather than matching nothing.** Baselined first against an innocent
process: Explorer maps 381 modules and hits two of the forbidden names --
`nvwgf2umx.dll` under `DriverStore\FileRepository\nvbl.inf_amd64_...` and
`C:\Windows\SYSTEM32\D3D10Warp.dll` -- while the publish-only process
mapped neither. The names are present and reachable on this machine, and
the test told a publishing process apart from a drawing one. `nvwgf2um`
matched the longer real `nvwgf2umx.dll`, so the substring is doing work.

Two limits, recorded rather than smoothed over. `icd` and `atig` matched
nothing here: no false positive, but one machine's evidence, and it says
nothing about an AMD or Intel box. And the buffer-resize path in
`mappedImages()` -- the retry when a process maps more than 256 modules --
is UNRUN, and that is now measured rather than assumed: instrumented on
that box, the process maps **180** modules against the 256 the buffer
starts at, so the resize never happened. The code is correct by
inspection -- `written` bounds the walk to the slots
`EnumProcessModules` actually filled, so `GetModuleFileNameEx` is never
handed a null module -- but inspection is all it has, and a green result
says nothing about a branch that did not execute. The same run reported
a self-path count of 1, which is healthy but only on the path that was
never at risk. That failure mode would be benign for the verdict in any
case: the phantom entries would be copies of the test executable's own
path, which matches no forbidden name. Forcing 180 past 256 would take
something contrived; the cheaper cure is to shrink the initial buffer so
the resize runs everywhere on every run.

**The binary cannot be run standalone on Windows.** Invoking
`PublishOnly_tests_run.exe` directly dies with `0xC0000135`
(`STATUS_DLL_NOT_FOUND`); it has to go through `ctest`, which is what
supplies the per-test `PATH`. Same root cause as the rpath story above,
and the same answer -- run it under `ctest`, not by hand.

Same box, same run: `draftgeoutilsOnHandles` passes, 116 of 116 agreeing
by the per-call text comparison, and `ctest -R ExpressionImage` is 63 of
63. That case was this box's only failure before `4accc24224` -- see
`Sandbox.md` 7.6 for why a corpus point sitting exactly on the l/l3
bisector made the two runtimes disagree about floating point rather than
about geometry.

### Python on Windows

**6194 tests on 2026-12-10**, on a box brought up fresh on `main` -- the
count to expect now; the figures below are the history. **A box with
Microsoft MPI installed fails two Fluid tests** that assume it absent.

**The test data the Windows scripts name** (2026-12-10). `pytest-fcad-pty.cmd`
points two variables into the sibling `dl` directory (`..\dl` from the repo);
a test whose data is absent says so and skips, so fetch both on a new box:

| Download | From | Size, sha256 | Unpacked to, variable |
|---|---|---|---|
| `essais_asm3.zip` | the `misc/` folder of `realthunder/files` | 7738936 bytes, `4455055da7aa492ca49a1d79d777fcebcdac07d9559d8cfdfa769025ad76ffa4` | `..\dl\essais_asm3\x\essais_asm3`, `ASM3_SAMPLE_DIR` |
| `NIST-PMI-STEP-Files.zip` | `Release/` of `usnistgov/SFA` | 12889852 bytes, `1fb91bb8ff0fe02032b948fda0775bc74591cd0bebc0988347d32574e5884f90` (the hash `PMITests/TestStep.py` pins) | `..\dl\nist-pmi-sfa\x\NIST-PMI-STEP-Files`, `FC_PMI_NIST` |

Check size and sha256 before unpacking. Each zip unpacks into the `x` folder
beside it (`..\dl\essais_asm3\x`, `..\dl\nist-pmi-sfa\x`), which gives the
folder the variable names. Git Bash has no `unzip`; unpack with the env's
Python:

    .conda\freecad\python.exe -m zipfile -e <zip> <its x folder>

Green: **2600 tests, OK** on 2026-09-15 (342 s), ten more than before because
`FileBlobs` gained `BlobArchiveStoreCases` (`docs/FileBlobsManager.md` sec 14).
Before that: **2590 tests, OK** on 2026-09-12, on `build/win-relwithdebinfo-801`
with `BUILD_FEM=OFF`; 49 skipped, 6 expected failures, 402 s. That is the
same 2590 the first run counted on 2026-09-07 and the re-run on 2026-09-08,
so the count still works as the checksum the top of this page describes --
what changed is that the nine failures it used to carry are fixed. Three
things had to be true before the suite would run at all, and they still do.

**One run in two hung and never finished**, in
`CAMTests.TestUpdateDocumentTools.test_both_presets_and_geometry_differing_is_one_row`
-- 38 threads all in `Wait`, cumulative CPU flat, no output for nine
minutes. It is *not* the endpoint-security stall of `DevEnvironment.md`
(that is one thread and a process that never started; this one had been
running for minutes and had 38). The module passes alone in 10.8 s
(`FreeCADCmd -t CAMTests.TestUpdateDocumentTools`, 17 tests OK) and the
immediate re-run of the whole suite completed, so it is an ordering
interaction or a flake and not a defect in that test. `AssetManager.add`
goes through `asyncio.run` on a ProactorEventLoop, which is where to look
if it recurs. Recorded so the next person sees a known flake rather than a
new hang; if it becomes reproducible it deserves its own entry.

It recurred 2026-09-27, on the module's last case
(`test_replace_returns_false_when_no_library_match`): no output for 30
minutes, CPU flat. A cdb stack dump (`~*kc`) put the main thread in
`MSWSOCK!WSPAccept` under `dgapi64!DGAPI_SelectTab` -- an `accept()` the
endpoint-security hook DLL sits in, and that never returns. On Windows
asyncio's event loop makes its self-pipe with the emulated
`socket.socketpair()` (listen on localhost, connect, accept), so every
`asyncio.run` does a loopback accept, and on this managed box one of them
occasionally hangs inside the hook. The environment, not FreeCAD: kill the
run and re-run. The re-run completed. It came back the same night in
another CAM case (`TestPathToolBitSerializer.test_deserialize`), the main
thread in the same `WSPAccept` under `dgapi64` -- twice in four suite runs,
so expect it.

**Mitigated 2026-09-30 (`1ed00a1122`) by not doing the accepts.** The
exposure was never one `asyncio.run` but one per `AssetManager` call:
`TestUpdateDocumentTools`, `TestPathToolAssetManager` and
`TestPathToolBitSerializer` together made **4056** socketpairs. The
manager's sync API now runs its coroutines through `_run_sync()`, one
long-lived loop per thread, and the same three modules make **3** (and
take 12 s instead of 28 s). The hook can still stall the few that are
left -- the test modules' own `asyncio.run` calls, first use on a thread
-- so a hang there is still the environment, but it should now be rare.
The same fix covers the GUI, where the tool library went through the
same per-call loop.

**A pseudo-console, which is what `script -qec` provides on Linux.** The same
`CAMTests.TestCAMSanity` case named in section 1 leaves stdout closed here
too; with a file or a pipe on the far end, the unittest runner's next
`stream.flush()` raises `[Errno 9] Bad file descriptor` and the process dies
with `0xC0000409` partway through. The Windows counterpart is a ConPTY:
`tools\pty_run.py` spawns the command under one via `pywinpty` and tees it to
a file, and `pytest-fcad-pty.cmd` is that wrapper around `FreeCADCmd -t 0`.
Without it the run ends at 969 tests and still says `FAILED` rather than
saying it stopped.

**`pyyaml` and `ifcopenshell` in the env**, or `TestCAMApp` (1343 tests) and
`TestArch` do not import at all -- see the two notes in
`docs/DevEnvironment.md`. This is the checksum the top of this page describes,
in its Windows form.

**`TMP` redirected**, for the reason the C++ section above gives.

#### The nine that were red, and what each of them actually was

Fixed 2026-09-12. They were the only red left in either suite on any
platform, they were Windows-only, and none of them was a setup problem --
all three were about text and paths rather than about geometry. Worth
reading as a set, because two were in the fixtures and one was in the tree,
and the failure they each produced did not say which:

| Cases | Diagnosis on 2026-09-07 | What it was |
|---|---|---|
| `materialtests.TestMaterialClipboard`, `TestShaderGraph`, 6 | "a `.mtlx` payload comes back with CRLF where it went in with LF. The stored bytes carry it, so it is the write side" | right, and the write side was the fixture's own. `TestShaderGraph.pickedFiles()` wrote the graph through a Python **text-mode** handle, so the file an author supposedly picked had CRLF in it before the store ever saw it. The store kept the bytes it was handed, which is what it is for. `newline=""` on that one `open()` |
| `FileBlobs.BlobNamingCases` long names, 2 | "a 250-character blob name under a temp path exceeds `MAX_PATH`; either the path needs the `\\?\` prefix or the box needs long paths enabled" | neither, on its own: this box already had `LongPathsEnabled` set, and a process **also** has to declare `longPathAware` in its manifest. `python.exe` carries one and wrote a 281-character path happily; `FreeCADCmd.exe` had none and could not. `src/Main/res/FreeCAD.manifest` now supplies it to both executables, and `Base::FileInfo` reaches an over-long path through the `\\?\` form as well, so the tree no longer depends on the registry key being set |
| `FileBlobs.BlobNamingCases.testANonAsciiNameIsKeptAsItIs`, 1 | "written as UTF-8 bytes and read through a narrow/ANSI path" | the write side again, and this one *was* a tree defect: `Base::FileWriter::FileStream` was a plain `std::ofstream`, the last narrow-path stream in `src/Base`, and MSVC converts a `const char*` path with the ANSI code page. A directory project's entry named in katakana landed on disk as mojibake. It is a `Base::ofstream` now, opened through `Base::FileInfo` |

Fixing the manifest then unmasked a second fixture bug that the `MAX_PATH`
error had been hiding: `FileBlobs.fileObject()` named the external source
file after the object, so the case that deliberately passes a name the file
system refuses had the *fixture* trying to write `CON.src` -- the console,
not a file. The source is numbered now. Nothing the blob layer derives comes
from that file's name, so nothing else moved.

Two traps are worth carrying forward for anyone adding to the manifest. An
XML comment may not contain two hyphens in a row, which this tree's prose
style otherwise puts everywhere, and mt.exe rejects the whole file with
`c1010070` when it does. And `/MANIFEST:EMBED` with `/MANIFESTINPUT:` is the
wrong mechanism under CMake: CMake links MSVC targets in two passes and runs
mt.exe between them, so the linker's own embed collides with CMake's and the
link dies on `CVT1100: duplicate resource`. Listing the `.manifest` as a
**source file** is what hands it to that step.

The Linux run had none of these, which was the point: they were the first
thing this suite had ever said about the Windows file layer.

### What a run leaves in the temporary folders (the temp guard)

A test that makes a temporary file or folder removes it; a run that does not
is found by the temp guard, in report mode for now (2026-11-28; it fails a
run only once the three platforms have run it with an empty list).

- Python (`TestApp.TestText`, so `FreeCADCmd -t ...`): `FC_TEST_TEMP_GUARD=report`
  lists every entry new in FreeCAD's temporary path and the system's after
  the run (`TEMP GUARD left: <path>`); `=fail` also fails the run naming them.
  A transient folder of a document still open at the end is not counted --
  the document removes it when it closes, the shutdown at the latest -- but
  the number is printed apart (`TEMP GUARD: N more, ...`).
- C++ (every gtest executable -- all that link gtest_main -- `tests/src/TempGuard.cpp`): the same variable
  gives each test process a folder of its own, `fc-guard-<pid>-<4 hex digits>` in the
  temporary folder it was given, with TMPDIR (TEMP and TMP on Windows) and
  FREECAD_USER_TEMP pointed there before any test runs; what is left in it is
  listed with the tests that ran, and an empty one is removed. A folder per
  process because ctest runs each test as a process of its own, several at
  once. Made new by each process, never found: Windows reuses a pid
  inside one run, and a folder named by the pid alone put an earlier
  process's leftovers on a later one's account.
- GUI (`scripts/gui-test.sh`, `scripts/gui-test.cmd`): always. Each run has
  its own system temporary folder -- a short `fcgt.XXXXXX` in the caller's
  TMPDIR (never another file system than the one the caller named; `/tmp`
  only when that base is itself too long for a socket), linked as
  `<out>/.iso/tmp` (a local socket's path holds 104 bytes on macOS, 108 on
  Linux, and under ctest `<out>` is deep: every worker's and service's listen
  failed there, and the launcher now fails a run whose folder would not
  leave room); `<out>\tmp` on Windows, whose named pipes have no such
  limit -- beside FreeCAD's own under its user home, and the launcher
  prints `gui-test: temp guard: N left ...` and the entries after the run.
  The verdict does not change. On Windows the PowerShell that starts the
  run (`run-on-hidden-desktop.ps1`) has a temporary folder of its own,
  `<out>\pstmp`, which the guard does not count: PowerShell 5.1's own files
  there (csc's Add-Type log, the `__PSScriptPolicyTest_*` probe) sometimes
  survive their deletion, and were counted as the test's; `launch.cmd` sets
  the test's `<out>\tmp` itself. Where `<out>` has letters outside ASCII
  that folder is beside the caller's own temporary folder, as csc writes
  nothing into such a one; the tests themselves run there as anywhere.

Run it against temporary folders of the run's own -- TMPDIR (TEMP on
Windows) and FREECAD_USER_TEMP pointed at an empty folder -- since what the
system or another process writes in a shared one is counted too:

    R=$(mktemp -d ~/fc-guard-run.XXXX)
    TMPDIR=$R/ FREECAD_USER_TEMP=$R FC_TEST_TEMP_GUARD=report ./bin/FreeCADCmd -t 0

On Windows keep that root SHORT (a few folders from the drive): the
transaction log's paths under a deep one pass MAX_PATH, and ten
TransactionLogTest cases then miscount -- with a 142-character root to the
guard folder they failed, with a short one they pass (g1pro, 2026-11-29;
the product side open). The guard's own folder name is kept short for it.

**The account's own profile is not the C++ tests' (2026-11-30).** Every gtest
executable that started the Application read and wrote the default
user.cfg and system.cfg (g1pro: `ctest -R ^Document` moved
`%APPDATA%\Thundereal\user.cfg`), and put the sandbox's audit log and a
Material folder in the default user data. Now `tests/src/TempGuard.cpp`,
in every executable and whatever `FC_TEST_TEMP_GUARD` says:
- with no FREECAD_USER_HOME given, gives the process a home of its own,
  `fc-home-<pid>-<4 hex digits>` in the temporary folder it was given,
  removed at the end; `FC_TEST_OWN_HOME=1` says so. A home a wrapper gives
  is used as it is. The sandbox runtime is the build's, never the account's:
  see "The sandbox runtime" below;
- reads the default user.cfg and system.cfg -- as the program finds them
  with no variable set: `~/Library/Preferences/<App>` on macOS (the
  account's home, not HOME), `$XDG_CONFIG_HOME` or `~/.config/<App>`,
  `%APPDATA%\<App>` by the shell's folder, not the variable -- at the start
  and at the end, and fails the executable aloud on any difference
  (`PROFILE GUARD: the tests wrote the account's own ...`). A FreeCAD of the
  user's saving its preferences while a test runs would trip it too; the
  message names the file. `ProfileGuardSelfTest_writes` / `_leaves` test
  the check on a folder of the build tree (`FC_TEST_PROFILE_DIR`), the first
  with WILL_FAIL.

On the mini a full ctest with no FREECAD_USER_HOME left the real
preferences and data folder unchanged (195 entries hashed before and
after), no `fc-home-*` behind, and the sandbox suites' counts as with a
home given.

**Nor the Python suites' (register 320, 2026-12-10).** `FreeCADCmd -t ...`
is no ctest row, and TempGuard never wrapped it. Started with no
FREECAD_USER_HOME, it read and wrote the account's own user.cfg and
system.cfg (the mini, a bare `-t TestTechDrawApp`). Now the `-t` start
itself, in `App/Application.cpp` (initConfig), gives the run a home of its
own unless FREECAD_USER_HOME is given, or both `-u` and `-s` are. It makes
the home before the first parameter is read, as TempGuard does: a folder
`fc-home-XXXXXX` in the temporary folder, FREECAD_USER_HOME and
`FC_TEST_OWN_HOME=1` set in the environment. So what the run starts gets
the home too: its workers, and a console program a test spawns. It says so
in one line ("no FREECAD_USER_HOME: this test run uses its own profile at
...") and removes the home at the end. A run that crashes leaves it behind.
A FREECAD_USER_DATA given is kept. The Test workbench run from a user's own
session (`import Test; Test.runTestApp()`) is not changed: that is a user
in their own profile. The two places must stay alike; each says so.
`UserPaths.TestRunCases` claims it. It starts a `-t` child on a one-test
module with the default profile pointed into a scratch "account"
(`XDG_CONFIG_HOME` on Linux; `CFFIXED_USER_HOME` on macOS, which moves Qt's
standard locations). It is SKIPPED on Windows: `%APPDATA%` comes from the
shell's folder, which no variable moves, and a regressed fix would write
the real profile there.

**The sandbox runtime (2026-12-04).** The suites that evaluate in the
expression sandbox's guest -- ExpressionImageHostTest and the six fixtures
built on it, ExpressionPyodideOfferTest -- boot a pyodide runtime, and
`tests::initApplication()` (`tests/src/App/InitApplication.h`) picks it in
this order: a runtime the caller names is used -- `FCX_PYODIDE_USER` is
kept as it is, and an `FCX_PYODIDE` with no `FCX_PYODIDE_USER` gets its user
folder in the test's own home (dwin's runner names `FCX_PYODIDE` for every
run, so that is the case Windows chains use); else the runtime the build
staged, `<build>/<datadir>/Pyodide` (`share` on macOS and Linux, `data` on
Windows), boots as `FCX_PYODIDE`, its user folder -- packages, the
`current` marker -- in the test's own home; else there is none. It never names the account's own data folder: a test that installed a
package wrote into the user's profile (`ExpressionPyodideTest.
theUserFolderIsNotTheAccounts` checks it).

With none, those suites SKIP and say how to stage one
(`tests/src/App/SandboxGuest.h`), and the configure warns with the count. A
standard build on our boxes is expected to stage it: configure once with
`-DFREECAD_PYODIDE_DIR=<a pyodide distribution>` (a folder with
`pyodide.js`, `pyodide.asm.wasm`, `python_stdlib.zip`, `pyodide-lock.json`),
and the build mirrors it into the tree.

**What the build stages beside it (2026-12-17).** Two things the tests need
used to be copied in by hand, and a box that forgot either skipped or failed
without saying why:

- **The packages the tests install** -- `FREECAD_PYODIDE_PACKAGES`, `numpy` by
  default, with what each depends on. The mirror step carries the wheel the
  distribution's `pyodide-lock.json` names, checked against the lock's sha256
  (`src/App/PyodideHost/stage_package.cmake`). An npm pyodide has none, and
  `SandboxPyodide`'s install case skipped with "no numpy wheel in the
  mirror"; `ExpressionPyodideOfferTest` skipped with "no local numpy wheel".
  The wheel is taken from `FREECAD_PYODIDE_DIR` if it is there, else from
  `FREECAD_PYODIDE_DOWNLOADS` (default `<build>/pyodide-downloads`), else
  downloaded once at build time from the pyodide CDN of the runtime's
  version (`FREECAD_PYODIDE_PACKAGE_URL` overrides it). A box that fetches
  through a relay places the file in `FREECAD_PYODIDE_DOWNLOADS` instead. A
  wrong hash fails the build and the file is never used; an empty
  `FREECAD_PYODIDE_PACKAGES` carries nothing.
- **The guest wheel** -- `FREECAD_PYODIDE_GUEST_BUILD`, found by default at
  `build/pyodide-guest`, or the guest tree a `FREECAD_FCX_IMAGE_WHEEL` in its
  `dist/` points into. The build builds that cross tree on every build, which
  does nothing until the sandbox surface changes, and copies its wheel into
  `<datadir>/Pyodide/wheels` when it differs. A guest left stale failed
  `ExpressionImageEvalTest.programsSurfaceStampMatchesHost`; a tree with none
  staged skipped every guest suite and failed `SandboxPyodide` with "no
  fcx_image wheel". `FREECAD_PYODIDE_GUEST_JOBS` (4) caps its compilers. The presets do not carry it: no one
path is right on every box. Staged as of 2026-12-04: the mini, dell, and
dwin. The mini's tree was copied in by hand on 2026-11-30; since 2026-12-17 its
cache names `FREECAD_PYODIDE_DIR=~/works/sw/pyodide/314.0.6-core` (the six
pinned files and `package.json`, as npm ships them), and the build stages the
rest. Before the guard, a tree with nothing staged still had a
`<datadir>/Pyodide` folder and the guest wheel -- the build writes both --
and dwin's unstaged run failed 69 cases with "ImageUnavailable: expression
sandbox image is not available" instead of skipping.

## 2. Why ctest says 522 and the binaries add up to 1389

Both numbers are right; they count different things.

`gtest_discover_tests` is applied to the six executables in the
`TestExecutables` list, so each of *their* cases becomes its own ctest entry
and its own process. Every other suite is registered with a plain
`add_test(NAME X COMMAND X)`, so the whole binary is one entry.

    496 expanded cases (Tests_run 393, Material 39, Part 38, Sketcher 18,
                        Mesh 7, Points 1)
    +  7 disabled entries (Tests_run's six ExpressionImageBenchTest benches,
                           Part_tests_run's DISABLED_testHistory)
    + 26 whole-binary entries
    = 529 registered, 522 run

Counting individual test cases instead, across all 32 binaries, gives
**1389 passing** (1336 gtest cases plus the 53 QtTest cases of
`InventorBuilder_Tests_run` and `QuantitySpinBox_Tests_run`).

## 3. The C++ suites

| Binary | Cases | Notes |
|---|---|---|
| `Tests_run` | 457 | The legacy suite: Base and App (incl. the ExpressionSecurity contract cases and the ExpressionImageHost suite; +6 disabled benches, section 4); +5 `ParamRegistry*` since 2026-09-11 (docs/OmniSearch.md) |
| `src/App/Toponaming_tests_run` | 256 | Element map, MappedName, IndexedName |
| `src/App/PropertyMaterialList_tests_run` | 103 | |
| `src/Mod/Part/TopoShapeEx_tests_run` | 86 | +3 disabled, section 4 |
| `src/Gui/SceneLadder_tests_run` | 64 | |
| `src/Base/InventorBuilder_Tests_run` | 48 | QtTest |
| `src/Gui/MaskedOcclusion_tests_run` | 41 | |
| `src/Gui/SceneDump_tests_run` | 46 | |
| `Part_tests_run` | 38 | +1 disabled, section 4 |
| `Material_tests_run` | 39 | |
| `src/Gui/MeshSimplify_tests_run` | 33 | |
| `src/Gui/ProxyHierarchy_tests_run` | 26 | |
| `src/Base/COWData_tests_run` | 22 | |
| `src/Gui/OcclusionCull_tests_run` | 22 | |
| `src/Gui/OccluderMesh_tests_run` | 19 | |
| `Sketcher_tests_run` | 18 | |
| `src/App/DeferredLoad_tests_run` | 15 | |
| `src/Gui/DrainCursor_tests_run` | 14 | |
| `src/Base/Sequencer_tests_run` | 13 | |
| `src/Gui/RenderCacheMaterial_tests_run` | 13 | |
| `src/Mod/Part/ShapeRefSet_tests_run` | 13 | |
| `src/Gui/CullBenefit_tests_run` | 11 | |
| `src/Gui/ProxyStore_tests_run` | 11 | |
| `src/Base/ProgramVersion_tests_run` | 11 | |
| `Mesh_tests_run` | 7 | |
| `src/App/RestoreDrain_tests_run` | 7 | |
| `src/Base/Stream_tests_run` | 6 | |
| `src/Gui/RenderProperties_tests_run` | 6 | A card's Render_* properties, stated on a document object: a view provider needs the whole GUI |
| `src/Base/PyObjectTracking_tests_run` | 5 | |
| `src/Gui/PublishOnly_tests_run` | 5 | |
| `src/Gui/QuantitySpinBox_Tests_run` | 5 | QtTest, +3 skipped, section 4 |
| `src/Gui/OmniSearch_Tests_run` | 6 | QtTest: the omni search layer without its box (docs/OmniSearch.md) |
| `Points_tests_run` | 1 | |

**Default timeout.** Since register 630, the C++ rows have a TIMEOUT of 600 s
unless a row sets one of its own: `FC_GTEST_TIMEOUT` in `tests/CMakeLists.txt`. It
covers every `add_test()` row under `tests/` (a walker at the end of
`tests/CMakeLists.txt`, CMake 3.28 and later) and every case
`gtest_discover_tests()` expands; no row is left without a limit. Before it, a
test hung in process exit held the run: `SceneDump_tests_run` sat there for
7.5 h with every case passed.
Discovery itself runs when ctest starts, and only for an executable newer than
its cached list. It has the GoogleTest module's own limit, 5 s per executable.

### The render tests (`tests/render/`)

Not gtest binaries and not in the table above: these are driven scripts,
and they are the only tests in the tree that put pixels on a surface.
Everything else called "render" here tests the cache, the view properties
or the generated shader source with no GL context at all -- and
`PublishOnly_tests_run` asserts outright that no driver is mapped.

Four run in a default `ctest`:

| Test | What | Cost |
|---|---|---|
| `RenderSmokeVg_tests_run` | `fcvgsmoke`, bgfx headless offscreen, ink checked per primitive | 0.3 s |
| `RenderSmokePage2D_tests_run` | the retained `Page2D` scenario in the same binary | 0.3 s |
| `RenderGoldenRaster_tests_run` | a staged scene under xvfb vs blessed reference images, per pipeline stage | 28 s (macOS 20 s) |
| `RenderGoldenRasterFlat_tests_run` | the same scene and stages with the environment lighting the model but not drawn | 28 s (macOS 19 s) |

A golden belongs to one backend, so the macOS leg runs against the
`-metal` sets (`RenderDebug.md` 5.2b) and registers nothing where one
has not been blessed.

The path-traced and real-document ones are opt-in, because they are
slower and because a label alone cannot hold them back:

    cmake -DFC_RENDER_HEAVY_TESTS=ON <build> && ctest -L render-heavy

The chess pair no longer needs Cycles: it registers with the traced leg
where `BUILD_CYCLES` is on and without it where the golden set holds no
traced frame, which is what makes the raster chess leg -- the only test
that exercises MaterialX, map binding and the texture path -- gate on a
box that cannot path trace. Verified on macOS 12 / Metal 2026-09-07:
`RenderGoldenChess_tests_run` 37.5 s, `RenderGoldenChessFlat_tests_run`
35.4 s, both against the freshly blessed `chess-metal` sets.

The reference images live in a separate repository
(`realthunder/fcad-render-refs`), the submodule at `tests/render/refs`
(`git submodule update --init tests/render/refs`); when it is not
checked out the golden tests are **skipped, not failed**. Full design, the reblessing procedure and the
traps: `docs/RenderDebug.md` section 5.2 -- 5.2a for the defect the
chess set found on its first day (a capture taken while a material was
still compiling), which is why a frame dump now waits for a complete
frame, and 5.2c for the three portability faults its first Metal run
found, one of which put a scene with no environment in it through the
harness without a word.

#### The vg smokes on Windows

Both failed here when they first ran (2026-09-06), for two unrelated
reasons, neither a defect in what they test. Both are fixed the same
day; what they were is worth keeping, because each is a way for a
Windows build to be quietly wrong rather than loudly broken.

- `RenderSmokeVg_tests_run` lost **one band of five**: `gradient-fill`
  read 0 ink where Linux reads 21600. The cause is the backend bgfx
  picks. On Windows it auto-selects **Direct3D 11**, and vg-renderer's
  embedded shaders have no Direct3D profile at all: they are baked by
  `src/3rdParty/vg-renderer/src/shaders/rebake.sh` on a Linux host into
  glsl, essl, spirv, wgsl and metal, and `src/3rdParty/CMakeLists.txt`
  then forces `BGFX_PLATFORM_SUPPORTS_DXBC=0` and `_DXIL=0` on the
  target with the comment that "the bgfx backend never runs on Direct3D
  anyway". On Windows it does, by default. So
  `bgfx::createEmbeddedShader` finds no entry for `Direct3D11`, all four
  of vg's programs come back invalid -- and **bgfx does not refuse the
  draw**: `submit()` substitutes program handle 0 for an invalid one
  (`bgfx.cpp:1558`), so the frame is drawn by an unrelated program and
  comes out looking almost right. The gradient band is where the
  substitution shows. Run the same binary with `--renderer vk` and it
  passes 5 of 5 on the same box, which was the proof.

  **Fixed 2026-09-06** where it was wrong, in the shader pack: the
  eight `.bin.h` files are rebaked with `dxbc` (s_5_0) and `dxil`
  (s_6_0) added, by the same in-tree `shaderc` -- run on Windows, which
  is where it can produce them -- and the two `SUPPORTS` overrides are
  gone from `src/3rdParty/CMakeLists.txt`. The five existing arrays come
  out byte for byte identical, so the change is purely additive; the
  vg-renderer fork carries it (`134c460`). The Direct3D 11 frame is now
  identical to the Vulkan one, band for band, 51118 ink pixels against
  the 31277 the substituted program was drawing.

  Two things worth taking from it. `submit()`'s substitution means an
  invalid program is not a visible failure but a *different picture*, so
  "it drew something" is not evidence that the shaders loaded. And a
  shader pack is only as portable as the host that baked it: a Linux
  rebake silently drops both Direct3D profiles again.
- `RenderSmokePage2D_tests_run` **crashed**, on Direct3D 11 and on
  Vulkan alike: an access violation in `bx::alloc` inlined into
  `bgfx::makeRef`, inside `FreeCADRenderer.dll`, with the allocator
  pointer null. That is bgfx's global allocator in a copy of bgfx that
  was never initialised. Windows is the platform where
  `src/3rdParty/CMakeLists.txt` builds bgfx **STATIC** (a bgfx DLL
  exports only the C API, so a C++ consumer cannot link one), and
  `fcvgsmoke` linked `FreeCADRenderer` *and* `bgfx` -- so the exe and
  the DLL each held their own copy of bgfx's globals. `bgfx::init` ran
  in the exe's copy; `Page2D` and `Vg2D` live in the DLL and used the
  DLL's, where `g_allocator` was still null. The raw-vg scenario did
  not hit it because vg-renderer is linked into the exe too. On Linux
  bgfx is SHARED and there is one copy, which is why the same source
  never failed there.

  **Fixed 2026-09-06** by making the tool self-contained: `Page2D.cpp`
  and `Vg2D.cpp` are compiled into `fcvgsmoke` and `${Library}` is off
  its link line, which is what the target's own comment always claimed.
  Both files depend on nothing but bgfx, bx, vg and the STL, and
  `FreeCADRenderer_STATIC` is the headers' switch for being compiled
  outside the DLL; the three `RendererFactory` device hooks `Page2D`
  calls live in a Qt translation unit, so the tool defines them as the
  answers an empty `RendererLib` registry gives. The test passes on
  Direct3D 11.

  The general fix -- one copy of bgfx for everybody, as on Linux --
  would be a bgfx DLL, and it needs `WINDOWS_EXPORT_ALL_SYMBOLS` on
  that target because bgfx's own export macro reaches only its C99 API.
  Worth doing when a second Windows executable wants bgfx; today
  exactly one does, and it does not need to share.


#### Which backends the Windows smokes can actually use

Re-verified 2026-09-08 on the second Windows box (NVIDIA RTX 2000 Ada,
driver 566.24, Intel RaptorLake-S iGPU). Both smokes pass on **Vulkan**
and on **Direct3D 11**, band for band, at 51119 ink pixels -- one more
than the 51118 recorded above, and the same on both backends, so it is
a change in the scene and not a backend divergence.

**`--renderer gl` is not usable headless on Windows.** It does not fail
with a clean message: bgfx emits one `Failed to create OpenGL context.
wglGetProcAddress(...)` fatal *per entry point* and keeps going, so the
tool floods the console and looks like a hang. It is not one -- the
process burns a full core throughout, which is how to tell it apart
from this box's endpoint-security stall, where CPU stays at zero (see
`DevEnvironment.md`). WGL needs a window and a pixel format, and there
is no offscreen path to one the way Linux has with EGL. Use `vk`, or
leave it on auto and get Direct3D 11. This is only about the *headless*
tool: the interactive compositor takes its GL context from Qt, and that
is a real window.

Cycles on this box enumerates all three devices and renders on each --
`CUDA` and `OPTIX` on the RTX 2000 Ada, `CPU` on the i7-13850HX -- via
`Gui.cyclesDevices()` and `Gui.cyclesRenderTest(path, w, h, samples,
device)`. Both need the **real** `FreeCADGui`: under `FreeCADCmd` the
imported `FreeCADGui` is the console stub and carries neither method,
and `setupWithoutGUI()` does not add them -- `Gui.showMainWindow()`
does. Run it through `..\tools\run-cycles.cmd`, or `CUDA_BIN_PATH` is
unset and the CUDA device silently does not appear at all.

### The GUI tests (`tests/gui/`)

Driven scripts as well, but with no pixels under test: each is a Python
file handed to the FreeCAD binary under xvfb by `scripts/gui-test.sh`
(isolated `user.cfg` and XDG directories, `WAYLAND_DISPLAY` unset so the
window cannot land on the desktop, `timeout` around the whole process
group), which judges it by the result file the script writes -- PASS and
FAIL lines ending in `DONE` -- and by how the process ends: one that wrote
`DONE` and then exited with another status than 0, or left a crash log in its
home that says FATAL, fails, and the launcher says which and where (an entry
that says CAUGHT, of a worker that crashed, does not). `scripts/gui-test.cmd`
passed such a run until 2027-01-01, and a crash at closing went by in a whole
round of 1411 rows (register 1633). They are for the class of defect a gtest binary cannot reach: the
event loop, the tree widget, a command's guard scope and a document
being filled, all live at once.

**The pointer (2026-12-31).** Before each test the harness puts the real
pointer on the menu bar, where it lies over nothing
(`scripts/gui-test-profile.py`): a test left it where the next one started.
Under xvfb and on Windows' hidden desktop it is nobody's. On macOS the tests
run on the screen of whoever is at the computer, and it is left where it is;
`GT_PARK_POINTER=1` puts it on the menu bar there too, for a computer nobody
is at. A test that is red by where the pointer lies is to be mended itself:
it sends its mouse to the window's handle, and does not ask where the pointer
is. `QTest.mouseMove()` on a widget is the one call of QTest that sets the real
pointer; on macOS the profile script sends it to the widget's window instead.

**What a made profile does not move (2026-12-04).** The program itself
keeps nothing in Qt's native settings any more -- the registry, a plist
under `~/Library/Preferences`, `~/.config/<vendor>/<name>.conf`: the cache
check's date, the download manager's list and the window layout are
parameters in `user.cfg`, a made profile does not open the native store,
and a normal start only reads it once to take old values over
(`GuiNoNativeQtSettings`, `GuiQtSettingsImportedOnce`). That is not "a test
run writes nothing outside its profile". Qt and the platform still write
on their own account, and a made `user.cfg` does not move any of it:

- Qt's file dialog, where the program uses Qt's and not the system's: its
  history and sidebar, `~/.config/QtProject.conf` on Linux, the QtProject
  registry key or plist elsewhere;
- on macOS, AppKit's defaults for the bundle (window and panel frames, the
  open panel's state) and the saved application state;
- caches by `QStandardPaths`: the download manager's network disk cache
  (`Gui/DownloadItem.cpp`), the file dialog's thumbnails
  (`Gui/FileDialog.cpp`), Qt's own shader cache (`qtshadercache-*`), and
  Qt WebEngine's profile where the Web workbench is built. The renderer's
  compiled user shaders do follow a made home (`Config "UserCacheMade"`).

On Linux all of these follow `XDG_CONFIG_HOME`, `XDG_CACHE_HOME` and
`XDG_DATA_HOME`, which `gui-test.sh` makes for every run -- so a start by
hand needs the three made as well as `FREECAD_USER_HOME`. On Windows and
macOS only the launchers' own measures cover them. The list is from
reading Qt and from what the runs' made folders held on Linux; it is not
traced item by item on Windows or macOS.

**The part of the take-over no test reaches (2026-12-04).** The one-time
take-over of an account's old Qt settings (`Gui/QtSettingsImport.cpp`) is
tested in two ways: `QtSettingsImport_Tests_run`, on every platform, feeds it
QSettings on ini files of its own and covers the keys, the conversions, the
marker, "only once" and "never on a made profile"; `GuiQtSettingsImportedOnce`,
on Linux only, makes a whole normal start in folders of its own. What neither
reaches on Windows and macOS is two lines of `Gui/Application.cpp`
(`importQtSettingsOnce`): the constructions of the native stores,
`QSettings(NativeFormat, UserScope, vendor, name)` and the nameless
`QSettings()` -- the registry key and the plist are the account's own, and
no test opens them, read-only or not. So how Qt's registry and plist
backends hand back a date, a size or a byte array written years ago is
unproven there by the suite.

To check it by hand, once, on an account that may be thrown away (a fresh
OS user or a virtual machine), never on a working one:

1. start a release from before 2026-12-04 once and close it (it writes
   `LastCacheCheck`; use the download manager for a list);
2. look at what it left: `reg query HKCU\Software\<vendor>\<name> /s` on
   Windows, `defaults read <bundle id>` on macOS;
3. start the build under test once, normally (no `FREECAD_USER_HOME`, no
   `-u`), and close it;
4. `user.cfg` now holds `CacheDirectory/LastCacheCheck`, the
   `DownloadManager` group and `General/QtSettingsImported`;
5. step 2 again: the native store is byte for byte what it was;
6. start once more: nothing is taken a second time.

Two options of the driver are for measurements and no ctest entry uses
them (2026-10-09, `docs/DocumentLoad.md` sec 18.14). `--gl
nvidia|radeon|sw` picks the GL driver, under Xvfb as well: `sw` is the
`llvmpipe` every plain run gets, the other two are Mesa's D3D12 driver
on WSL. `--window` puts the test in a window on the desktop's X server
in place of Xvfb, with the same isolated configuration and time limit;
it is the one way a test of this tree shows on the screen, and only on
request. `scripts/load-timing.py` is the measurement that goes with
them: one load of one document a process, when each phase ends, how long
the GUI thread stays away from its loop, and what a settled frame costs.
On this box Xvfb and a window agree within 6 per cent on a settled
frame, on both drivers; a LOAD on the D3D12 driver takes longer the
larger the window is.

**A window manager, for the test that asks** (2026-12-01). Xvfb has none, and
a window does not maximize without one. A script with a line
`# gui-test: window-manager` gets one on its run's display, Linux under Xvfb
only: the command in `GT_WM`, or `openbox` on PATH, started by
`scripts/gui-test-wm.sh` and gone with the run. With none found the launcher
says so in one line and the test runs as before. Only
`titlebar-switch-maximized.py` is marked -- 6 claims with one, a note and no
claim without. openbox needs no sudo: `apt-get download openbox
libobrender32v5 libobt2v5 libstartup-notification0 libxcb-util1 libimlib2t64`,
`dpkg -x` each into one folder, and a `GT_WM` script that sets
`LD_LIBRARY_PATH` to its `usr/lib/x86_64-linux-gnu`, `XDG_DATA_DIRS` and
`XDG_CONFIG_DIRS` to its `usr/share` and `etc/xdg`, and execs its
`usr/bin/openbox`.

Ahead of the test's own script the harness hands FreeCAD
`scripts/gui-test-profile.py`, which states what a test starts from where
a default would otherwise decide it. One thing so far: no multisampling
(`View/AntiAliasing` = 0, unless the profile already has the key). The
default is MSAA 4x since 2026-10-09; the tests that read pixels were
written against pictures without it, and a multisampled view answers
`geometryPixels` -1. A test about multisampling sets the value itself.
The golden render scenes (`scripts/render-test-scene.py`,
`render-test-chess.py`) say the same for themselves.

**No animated camera (2026-11-29).** The profile also pins
`View/UseNavigationAnimations` = false, unless the test's profile has the
key. A camera move -- `viewIsometric()`, `fitAll()`, `ViewFit` -- is
animated by default, and a test that pumped a fixed number of turns after
one sometimes read the view before it landed: pd-primitive-labels-at-handle
framed off its place in 2 runs of 10 on a loaded Windows box (dwin). 169
scripts moved the camera with the animation on, 125 of them reading pixels
or positions after. THE COST: the GUI suite no longer exercises an animated
camera move anywhere but where a script turns it on itself (clock-step). A
run on a copy of the reporter's own profile -- gui-test.cmd's `GT_CLONE`;
gui-test.sh has no clone mode -- does not run this profile at all
(`GT_NO_PROFILE`), so it keeps the animation as the user has it, in line with
`docs/SmokeTesting.md`'s point that a normalised profile is one of the
reasons a test misses what the user sees; the pin also stands down under
`GT_CLONE`, in case the profile is ever run there by another route. Each run says which in
run.log: `gui-test-profile: camera animation off` (or "as the cloned
profile has it", or "as the test's profile has it").

The pin's claim -- no test passes without it and fails with it -- was
proven on macOS (102 exposed scripts, both ways) and Linux (all 441, both
ways), and BROKE on the third platform (dwin, Windows, 2026-11-30):
live-import-nested-loop's nested loop IS the import's animated fit, and its
docstring said the animation was "left ON" while the script set nothing --
under the pin the fit was instant, no loop ran, and it failed 2 of 2; on
Linux and macOS it passed both ways by the timing of the tree's tick. Two
platforms passing is not the proof; a script that RELIES on the animation
says so in its text and must set the key itself (the pin leaves a key a
test sets alone: the profile runs first, the test's write comes after and
wins, and View3DSettings applies it to the views open and to every view
made after). To find the next one by reading: grep tests/gui for
"animat" near "fit", "navigation animation", startAnimation, and for a
wait described as the fit's; on 2026-11-30 that gave live-import-nested-loop
(fixed: it sets the key and asserts the view animates), view-selection-point
(sets it both ways itself), sketch-dimension-label-offset (waits the
animation OUT, which the pin only helps) and clock-step and
view-animation-background-timer (set it on themselves). drag-keeps-the-view
failed 3 of 6 on Windows with the pin and passed 3 of 3 without; nothing in
its stop-sign path reads the animation, and it now records what decided the
missing cursor (the left button as Qt has it, the Pad's error) for the
reruns to say.

**Mesa's shader cache is shared by every run (2026-10-25).** The rest of
the isolated configuration is per work directory, and the Mesa cache used
to be too -- so a directory's first run had llvmpipe compile every bgfx
program from nothing. An empty test (a script that writes DONE and quits)
took 11.5-13.6 s in a new directory and 5.1-5.3 s in a used one; with
the cache shared, 9.6 s for the very first run on the box and 5.1-5.4 s
in every new directory after it. Of the 5 s that is left, FreeCAD's own
start is most; bgfx adds about 0.8 s over `Render/Type` "Legacy" (4.4 s).
The cache is `MESA_SHADER_CACHE_DIR` =
`${XDG_CACHE_HOME:-~/.cache}/thundereal-gui-test`; `GT_MESA_CACHE`
points it elsewhere, and `GT_MESA_CACHE=` (empty) gives back the
per-directory cache, for a measurement of a cold start. Nothing a test
checks depends on it: what llvmpipe compiles depends on the driver and the
shader, not on the test.

The NVIDIA driver's own disk cache (`__GL_SHADER_DISK_CACHE_PATH`) is kept
the same way, in `nvidia/` under that folder, and `GT_MESA_CACHE=` turns it
off with Mesa's. A run's isolated home started it empty, so every GPU run
(`--vdesk`, `--window`) compiled each Vulkan pipeline from nothing: the
first see-through draw of a session held one frame 0.43-0.47 s on dell's
RTX in every run, and 0.11 s with the cache kept (register 740). A user's
own session keeps that cache in their home and pays it once per driver or
shader change. On Windows nothing is needed: `gui-test.cmd` does not move
`%LOCALAPPDATA%`, where the drivers keep theirs.

| Test | What | Cost |
|---|---|---|
| `GuiLiveImportNestedLoop_tests_run` | the live-import nested-loop crash (`docs/DocumentLoad.md` sec 15.2): a command pumps a nested event loop while the chess set is still importing, so the tree populates inside the user-edit guard | 25 s |
| `GuiServeSelectionEcho_tests_run` | a remote pick on a headless serve source (`Gui.serveDocument`) comes back as a scene push (`docs/ThinClient.md` sec 8.9 step 0): a raw-socket client in a thread sends `'P'` rays and times the frame back; also that a no-change pick pushes nothing and a `'B'` batch pushes one frame | 10 s |

The table is the two oldest; `tests/gui/CMakeLists.txt` is the list that is
current.

**A test's client is someone (2026-10-04).** Only a user who is known may act on a
served document -- a pick, an input event, a mutating op (docs/ShareAccess.md sec 2.3,
docs/TransactionLogJournal.md sec 30.11) -- so a client nobody vouched for is view-only and a
test written against one fails on its first pick. `tests/gui/wsclient.py` makes its `WS`
someone by default: it sends the header a front door would
(`X-Forwarded-Email: tester@example.com`) and sets `FC_SERVE_TRUST_PROXY` on import, which
the server reads when it is first made; pass `headers=""` for a client that is nobody. A
browser page cannot send that header, so the browser tests issue an invitation to the
page's name instead, `wsclient.invitation(token, name)`, and put `&token=...&client=...`
on the viewer's URL. The C++ wire tests use `known()`.

**The browser scripts are registered, like the rest (2026-12-05).** Seven
more joined the eight that were: `serve-edit-browser.py`,
`serve-peer-selection-browser.py` and `serve-client-visibility-browser.py`
drive a real Chrome through the built WASM viewer, `sandbox-console-browser.py`
boots the sandbox guest in a page served by FreeCAD (docs/Sandbox.md 7.20, C1;
its endpoints without a browser are `GuiSandboxConsoleServe`),
`sandbox-bridge-browser.py` has that guest read and write the served document
over the socket (C2; the same wire without a browser is
`GuiSandboxBridgeServe`, which also carries C3's client principal),
`sandbox-console-panel-browser.py` uses the console panel on top of it the way
a person does -- lines, a block, Tab, the history, a paste, Interrupt, a
document switch -- from a gate page with no WASM viewer (C4), and
`sandbox-console-viewer-browser.py` opens the real viewer page with `?console`
to show the console rides the viewer's own connection (one client, its
view-only mode, its document switch). They need what this repository does not
carry -- `build/wasm` (for the console page only the web bundle, `npm run
build` in `src/Gui/Renderer/web`), a `puppeteer-core` install, and a Chrome
binary -- and they SKIP rather than fail when any is missing, which ctest
counts as skipped (exit 77), not passed. This paragraph used to keep them out
on the ground that a test saying SKIP on every box but one is a worse lie than
an unregistered one; that was never applied to the eight registered already,
and it left 121 scripts unregistered with nothing written down for most
(sec 4, "The GUI scripts not registered"). `camera-uplink-browser.py`, `sandbox-latency-browser.py`
(C5, a measurement) and `sandbox-console-safari.py` (C6, Safari) stay out, for
the reasons that table gives. Run one by hand:

    PUPPETEER_PATH=~/works/sw/fcad-probes/node_modules/puppeteer-core \
    CHROME=~/.cache/puppeteer/chrome/*/chrome-linux64/chrome \
    scripts/gui-test.sh tests/gui/serve-edit-browser.py /tmp/edit-web \
        --timeout 600

Setting the browser tooling up again (done 2026-09-14, when none of it was
left on the box): node comes with emsdk
(`~/works/sw/emsdk-5.0.3/node/24.19.0_64bit/bin`, pass it as `NODE` or put it
on PATH); `npm i puppeteer-core @puppeteer/browsers` in
`~/works/sw/fcad-probes`, then `npx @puppeteer/browsers install chrome@stable
--path ~/.cache/puppeteer`. Chrome for Testing links `libasound.so.2`, which
the system does not have and there is no sudo to install: symlink the conda
env's copy into `~/.cache/puppeteer/lib` and pass that directory as
`CHROME_LIBS` (`scripts/console-drive.js` prepends it to the browser's
`LD_LIBRARY_PATH`; the older drivers need it in `LD_LIBRARY_PATH` itself).

    PUPPETEER_PATH=~/works/sw/fcad-probes/node_modules/puppeteer-core \
    CHROME=$(ls ~/.cache/puppeteer/chrome/linux-*/chrome-linux64/chrome) \
    CHROME_LIBS=~/.cache/puppeteer/lib \
    NODE=~/works/sw/emsdk-5.0.3/node/24.19.0_64bit/bin/node \
    scripts/gui-test.sh tests/gui/sandbox-console-browser.py /tmp/console-web \
        --timeout 600

`sandbox-bridge-browser.py`, `sandbox-console-panel-browser.py`,
`sandbox-console-viewer-browser.py` and `sandbox-latency-browser.py` take the
same four variables (the latency one also `SANDBOX_LATENCY_RTTS` and
`SANDBOX_LATENCY_MODES`, and about seven minutes for the prefetch on and off).

`serve-matcap-browser.py` (docs/Surface.md sec 7, U4) takes the same variables and checks that the surface analysis matcaps -- curvature, draft and zebra, set from the page on the served view as its property editor sets them -- are drawn by the browser's viewer. It first waits up to `MATCAP_SETTLE` ms (60000) for the whole scene, the sphere's mesh after its bounding box, and says so apart when it never comes. It did not come in 3 of 8 runs on 2026-10-28 and 5 of 6 on 2026-10-29: both objects stayed the browser's bounding-box stand-ins for good. The serve was not at fault -- it published all six draws -- but the viewer was: the arrival that landed the root's last manifests released a delta held behind them before the root's groups were applied, and the staged delta dropped them (fixed in `wasm/main.cpp`, where a delta is staged; `?stream&decisions` on the page URL is what showed it).

`build/wasm` on this box (configured 2026-09-15; the CMakeLists' own
instructions name `~/works/sw/emsdk`, which is not here): the emsdk of the
guest wheel, the cmake and ninja of the conda env, node from emsdk, and the
host shaderc the relwithdebinfo tree builds --

    source src/App/PyodideHost/guest/emsdk-env.sh
    export PATH=$PATH:$PWD/.conda/freecad/bin:~/works/sw/emsdk-5.0.3/node/24.19.0_64bit/bin
    emcmake cmake -S src/Gui/Renderer/wasm -B build/wasm -G Ninja -DCMAKE_BUILD_TYPE=Release \
        -DFCVIEWER_SHADERC=$PWD/build/conda-relwithdebinfo-801/src/3rdParty/bgfx/cmake/bgfx/shaderc
    cmake --build build/wasm

It builds the web bundle into `build/wasm/web` as well, emptying it first.

**A stale viewer fails, in one line (2026-11-30).** Three boxes in three days
investigated a browser test's failure that was only an old `build/wasm`: the
desktop build never rebuilds it. Now its build writes
`build/wasm/fcviewer.source` -- the digest of what it was built from and the
commit -- and every browser test compares that with the tree at its start
(`scripts/wasm-viewer-source.py`, loaded in-process). The digest is of
CONTENT over what the viewer compiles: `src/Gui/Renderer` (its sources, the
web shell, the shaders) and the `bgfx` and `vg-renderer` trees, an edit not
yet committed included, untracked files not. A viewer built from anything
else ends the test on one line, the same on every box:

    FAIL the WASM viewer in build/wasm is stale: built from <digest> at <commit>, the tree is at <digest>; rebuild it (cmake --build build/wasm)

-- a FAIL, not a SKIP: the box has the tooling, and an old build is a reason
to rebuild, not to skip. A viewer built before the record existed says it
records no source. "No built viewer" is still a SKIP. `scripts/gui-test-suite.py`
counts these apart: "N failed for a stale WASM viewer". So any renderer commit
turns every browser test into that line until `build/wasm` is rebuilt, which
is why a box whose browser tests run rebuilds it before such a run, after
the desktop build (whose `shaderc` it uses): `docs/DevEnvironment.md`, "The
WASM viewer is part of the build". The rule itself is tested on a git tree of
its own, building nothing: `WasmViewerSource_tests_run`
(`tests/scripts/wasm_viewer_source_test.py`).

`EDIT_REAL=1` (`CAMUP_REAL=1` for the other) moves it off headless
swiftshader onto the WSLg desktop's real GPU; neither is judged by pixels, so
either tier answers. `serve-edit-browser.py` is worth the trouble: it found
three crashes on its first run that the synthetic socket client next to it
could not reach, because a browser sends a *stream* of pointer moves and the
paths that break are the ones a single event never gets to
(`docs/ThinClient.md` sec 8.9 step 4).

`serve-peer-selection-browser.py` (`PEERSEL_REAL=1`) is the one of the three
that is judged by PIXELS, so what drew it matters: it runs TWO browsers --
one per viewer, never two tabs of one, because a background tab composites
no frames and a canvas that has stopped repainting reads as a scene that
has stopped changing. One picks, the other must paint it as somebody
else's (`docs/ThinClient.md` sec 8.11a), and every reading is taken against
a measured noise floor of two shots of a scene nobody touched. The result
line records the GL backend, since headless swiftshader answers this test
too and has masked GPU bugs before. Scored against the viewer WITHOUT the
paint, five of its sixteen checks fail and the control checks still pass.

`serve-client-visibility-browser.py` (2026-09-26, `scripts/clientvis-drive.js`)
is judged by pixels too, counted by COLOUR: two browsers over a red, a green
and a hidden yellow box; client A hides the green one and shows the yellow
one for itself with the `view.visibility` op (`docs/CoinRetirement.md`
5.18), B sets nothing. 17 checks: A's canvas loses the green and gains the
yellow, B's canvas does not change at all -- not even its framing, which is
what caught the viewer fitting to an object only another client shows. Its
first runs found two more on the way: a client's show raised no publish on
the host, and the snapshot never carried a per-view-shown draw at all.

`serve-animation.py` and `serve-animation-browser.py` (2026-11-13,
`scripts/animation-drive.js`) are a served document's Animation as its
viewers play it by themselves (`docs/Animation.md` sec 9.1). The first reads
the wire with a synthetic client, 26 checks: the clip's track is the box's
own move, the clock says what the player does, every publish is named with
the Time of its pose, and while it plays NOTHING is published though the
box moves on the host. The second is the half only a canvas shows, 16
checks by colour: a red box drawn somewhere else at each of eight readings
on one publish, a green one that stays, the paused pose held at the host's
Time, the rest pose back after Stop. It takes `NODE` as well as
`PUPPETEER_PATH` and `CHROME`. The browser one is registered
(`GuiServeAnimationBrowser`, 2026-12-05); the first is not, because it
plays by the wall clock. On mini
(macOS, no `gui-test.sh` display): `tests/gui` on `PYTHONPATH`, the manual's
`tools/run-gui-script.sh`, node from `~/works/sw/emsdk/node`, puppeteer-core
in `~/works/sw/fcad-probes`, the system Chrome.

2026-11-14: the clip carries visibility and sequences of per-frame blobs
(`docs/Animation.md` sec 9.1). `serve-animation.py` is 34 checks now (a box
rebuilt and one hidden from 0.5 s to 1.5 s: a sequence and a shown mask,
every blob served under its SHA-1, nothing published; with
`StreamBlobMB` 0 the publishes flow). `serve-animation-sequence-browser.py`
is the browser half, 18 checks on the same driver: a red box whose Height
the Animation shrinks drawn smaller as the Time goes on, a green one hidden
in the publish the viewer holds drawn between 1 s and 2 s and nowhere
else, a blue one standing still so the camera the viewer fits does not
move. It plays at Speed 0.25 and the driver reads the viewer's state after
each screenshot as well as before: under swiftshader a screenshot can take
seconds, and a reading whose two Times are far apart cannot say which frame
it caught. The navigation cube's Y axis is some 60 green pixels in every
shot.

`animation-export-clock.py` (2026-11-13) is the renderer's clock pinned by
an export (`docs/Animation.md` sec 9): a flame (`Render_Fire`) drawn by the
renderer, 12 checks. Two images at one pinned time are the same to the
pixel and one at another time differs; the same export made twice gives
the same frames one by one. It needs a view with the renderer behind it
(`RenderCache` 3) and the scene light and volumetrics on, which it sets,
and says SKIP when no flame is drawn. Not registered: it wants a real GL
or Metal device.

`animation-cache.py` (2026-11-13) is the Animation's frame cache and the
detail a frame is kept and saved in (`docs/Animation.md` sec 4.1): a plate
whose thickness is animated, 36 holes cut through it, 25 checks. A second
pass recomputes nothing and takes a fraction of the first (38 ms a frame
against 1.3 on mini); a frame put back is the same picture to the pixel,
and the picture of the frame recomputed; exact detail is held while the
Animation is active with its cache on and while an export saves; the
timeline marks the frames kept; playing goes frame by frame out of the
cache; an edit drops the frames. Not registered, like the others here. It
asks for the `Default` backend, the platform's (RenderParams::engineType:
Direct3D 11 on Windows, Metal on macOS, OpenGL elsewhere) -- on macOS not
OpenGL, because a Qt widget's GL context there is 2.1
(the compatibility profile Coin needs; macOS has nothing between that and
core 3.2), below the 3.1 the bgfx OpenGL backend takes, so a view asked
for `bgfx - OpenGL` is drawn by the render cache's own GL renderer and
the backend counts no frame. So does every script here that used to name
a backend outright (`ENGINE` at the top of 63 of them), most of them
`bgfx - OpenGL`, which ran them without the backend on a Mac and on
OpenGL rather than Direct3D 11 on Windows; switched 2026-11-13 and run on
mini, Metal against OpenGL: the same results. The four that failed on
both were chased the same day and pass now: camera-uplink-bench waited
for a binary push where a click is answered by the "selection" text push
(since 26d8bb2a35); serve-handle-touch-browser looked for the arrow and
the label by one hit test, and the label has stood beside the active
handle since 6465589eb0 -- the page hook fcviewerEditHandleKind tells a
handle (1) from a label (2) now; serve-panel-two-users-browser selected a
field's text with Control+A, which macOS Chrome does not run as select
all for a synthesized key (nor Command+A), and typed after the old value;
serve-animation-browser read the phase file of a run before into the same
folder, which the manual's run-gui-script.sh did not clear as
gui-test.sh does. sandbox-console-browser failed for want of the
pyodide sandbox host in the build; with it ("The Python sandbox on
macOS" above) it passes, 11 of 11. The
browser scripts there want `node` on PATH as well as `NODE`,
`PUPPETEER_PATH` and `CHROME` (most launch a bare `node`). That used to
cost 5 s a picture -- `waitFrameComplete` and the frame dump each waited
their quiet timeout out for a frame that would never be counted -- and a
segfault at quit, the declined view swept through a bgfx that was not
up; `Renderer::unavailable()` now sends both waiters the way of a view
with no backend (0.01 s a picture on mini), and the sweep leaves bgfx
alone.

**On Windows they do not register**, and cannot: `tests/gui/CMakeLists.txt`
wants `xvfb-run` and `.conda/run.sh`, and the box has neither. Run one with
`scripts/gui-test.cmd`, the Windows driver (2026-10-29):

    set FC_RUNNER=<a .cmd that puts the conda env, OCCT and Coin on PATH and runs its arguments>
    scripts\gui-test.cmd tests\gui\sketch-constraint-highlight-view.py <outdir> [timeout]

It gives the test a configuration of its own under `<outdir>\home`
(`FREECAD_USER_HOME`), runs it through `scripts/gui-test-guard.py` (which
ends the session if the script fails to start or hangs) after
`scripts/gui-test-profile.py`, and judges the result file as `gui-test.sh`
does: `DONE` and no `FAIL` or `ABORT` line, exit 0; anything else, exit 1.
`FC_BUILD` or `FC_EXE` names another build, `GT_ADDONS` a Mod directory of
addons linked in as the test's own.

Two variables are read by both launchers. `GT_SEED_CFG` names a `user.cfg`
the run's profile starts from, for a preference the main window takes as it
is built (`gui-test.sh` since 2026-11-30). `GT_ADDONS` names a Mod folder,
linked as the Mod folder of the run's own home (`gui-test.sh` since
2026-12-06): only ever the made home, under the output folder -- the
launcher refuses one in the user's `~/.local/share`, `~/.config`,
`~/.FreeCAD` or `~/Library` -- and the addons run in place. Named and
missing, either fails the run at once. `GuiTestAddonsLinked` loads the
fixture addon in `tests/gui/addons-fixture` through it.

`GT_NEUTRAL_HOME=1`, read by both, is for runs whose pictures get published
(the manual's, the guides'): the run's FreeCAD home and temporary folder (and
on Linux and macOS its XDG folders) go into a fresh folder that names
nobody -- `/tmp/fc-shot.XXXXXX`, on Windows `%PUBLIC%\fc-shot.<n>` -- and
are removed after the run. Under the output folder, which is often in the
account's own folders, what FreeCAD shows of its paths -- the transaction
panel's log, a file dialog -- put `/home/<account>/...` into published
pictures (2026-12-18). The help site's and the manual's `tools/run-gui-script`
set it. Before the neutral home goes, what the end checks are about -- a
`crash*` log or dump FreeCAD wrote in it, the leftovers in its temporary
folder -- is moved into the output folder's home, where the temp guard
counts it, `gui-test-checks.py` finds it and it stays for a look; both
launchers say `gui-test: crash file left: <path>` for each crash file, in
either mode (dwin, 2026-12-19: a crash in a neutral run reported clean and
its stack went with the folder). `GuiTestNeutralHomeLeftovers` runs the
launcher on a run that leaves both and judges what it reports and keeps.

**GuiAddonGuiByWorker's OpticsWorkbench.** Its Optics part runs where the
build's cache names a Mod folder holding the addon, `FC_TEST_OPTICS_MOD`
(empty: the part skips, "OpticsWorkbench not installed"). The addon is the
user's own fork, `https://github.com/realthunder/OpticsWorkbench`, branch
`dev` -- where the user's patches are; its default branch `main` has none,
and needs `scipy`, which the env does not have -- at
`f26ca22585f28fbbdcefd35e262195e7c08ba8a9` (2026-12-06). Make the folder as
a REAL folder, not a symlink inside it: the rule on a document's Proxy
module (`Base::Type::moduleAllowed`, `docs/Sandbox.md` sec 11) compares
resolved paths, and a symlinked addon resolves outside the Mod folder, so a
worker refuses its Proxy ("not under a Mod directory"):

    git clone https://github.com/realthunder/OpticsWorkbench.git <clone>
    mkdir -p <mod>/OpticsWorkbench
    git -C <clone> archive f26ca22585f28fbbdcefd35e262195e7c08ba8a9 | tar -x -C <mod>/OpticsWorkbench
    git -C <clone> rev-parse f26ca22585f28fbbdcefd35e262195e7c08ba8a9 > <mod>/OpticsWorkbench/COMMIT
    cmake -DFC_TEST_OPTICS_MOD=<mod> <build>

The test's INFO line names the commit from that `COMMIT` file.

**Windows runs go on a hidden desktop by default** (`GT_DESKTOP=hidden`,
the user, 2026-10-29). `scripts/run-on-hidden-desktop.ps1` creates a desktop
of its own (`WinSta0\fcad-gui-test`) and starts the test there: the windows
are real, so OpenGL, the bgfx Direct3D backend and `saveRenderDump` work,
and nothing appears on the user's screen. `QT_QPA_PLATFORM=offscreen` --
the Linux habit -- is not the same thing on Windows: that platform has no
OpenGL at all ("QOpenGLWidget is not supported on this platform"), the 3D
view never draws, every render dump times out, and code that asks whether
a view can draw falls back; `sketch-constraint-highlight-view.py` failed 2
claims there and passes 12/12 on the hidden desktop. Nothing on the
hidden desktop takes real input: QTest events reach the widgets, the system
pointer and `SetCursorPos` do not, and a modal box nobody sweeps waits for
the guard's timeout. `GT_DESKTOP=screen` puts the window on the user's
screen; `GT_DESKTOP=offscreen` is for a test that needs no pixels.
Nor can the screen be read there (2026-11-24): nothing is composed for a
window on a desktop not on display, and `QScreen::grabWindow()`, `BitBlt`
from its DC and `PrintWindow` all hand out the pixels of the desktop that
is -- the user's own screen, title bar aside. A widget's `grab()` and a
view's `saveRenderDump` are unaffected. A test that reads the screen has
to check that the screen shows its window, as
`view-cell-close-keeps-the-picture.py` does with the menu bar, and say
SKIP where it does not; that one had passed and failed on what the user
had open. On the user's screen (`GT_DESKTOP=screen`) the guard makes the
main window topmost, as Windows will not let it come to the front. And
the display has to be awake: with the monitor asleep a screen read sees a
window that holds a `QOpenGLWidget` -- all of it, Qt draws such a window
with GL -- as a flat grey (8d8d8d), a bare PySide window as much as
FreeCAD, while a window without one still reads as drawn. A 1 px
`SendInput` mouse nudge wakes it; awake, `view-cell-close-keeps-the-picture.py`
passes on the screen.

**A Windows 10 box can show Windows 11's look** (2026-12-26). Classic has no
style sheet, and its controls are drawn by the Qt style of the Windows that
runs it: `windowsvista` on 10, `windows11` on 11. The second draws a selected
row near-white and a button that is off all but see-through, and two faults
were seen on a Windows 11 box alone (registers 1167, 1168). Qt has both
styles on both: `QT_STYLE_OVERRIDE=windows11` before the program or
`gui-test.cmd` starts it in the other, and a script changes it while it runs
by the setting `QtStyle` of `Preferences/MainWindow`, as `looks()` and `look()`
in `tests/gui/overlay-text-follows-view.py` do. A claim on a colour in Classic
is made in both. It is the controls' drawing alone: Windows' own fonts, icons
and window frames stay those of the box.

**A sleeping monitor slows the frames on the hidden desktop too**
(2026-12-10). Asleep, a spinning 3D view there got 6 to 14 frames a
second; awake, 60 to 64, the screen's refresh -- so anything paced by
frames runs about 6 times slower while the display sleeps, which on a
box whose monitor is kept off is most of a night run. The logic is the
same either way: `readback-frame-mode.py` failed 10 runs of 10 alone,
every mode's waits right, because it counted a report line as the spin's
only at 20 frames or more (319). So a test claims no number of frames per
line or per second, and no milliseconds a GPU's speed sets: it judges by
relation -- one mode against another, a line by its share of the busiest
line. To see whether a failure is the display's, run the test once with
the display woken (a 1 px `SendInput` mouse nudge there and back, the
pointer left where it was) and put it back to sleep after
(`PostMessage(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, 2)`).

**A Windows run is shaped like the xvfb one** (2026-11-24): the tests count
pixels, pick and measure widgets against `gui-test.sh`'s screen, and a
wide high-DPI monitor is not that screen. `gui-test.cmd` sets
`QT_ENABLE_HIGHDPI_SCALING=0` (device pixel ratio 1) and `QT_FONT_DPI=96`
(a point is the pixels it is on xvfb, not 1.25 of them at 125% scaling: a
spin box's fitted minimum came out at 87 px where the test wants below
80), and `gui-test-guard.py` gives the main window a maximum size of
1280x1024 (`GT_SCREEN=WxH` another size, `GT_SCREEN=full` the monitor):
maximized on a 5120x1440 monitor a 3D view is 4700x930, and a sketch
marker measured 12x17 where it is 7. A maximum size and not a restored
window, because Windows keeps a maximized window within it: a test that
maximizes has a maximized window, with its own restore rect. A test that
sizes the window past the bound itself gets that size, as X gives it
past the screen; a maximize after that is not bounded again. Changing
the window state from the guard behind a test's back was tried and broke
three tests (a restore rect, a dialog, a layout). Together these took a
5120x1440, 125% box from 13 failures a 1080p box does not have to 2,
counting the 3D-view `grab()` fix (`Gui: a 3D view's grab() draws the
frame it reads back`) for the ones that failed only on NVIDIA. The last
two were the Windows 11 style, not the screen: its header sections are
filled with a translucent white, which showed a section the sticky
element title was drawn over (`PD: the sticky element title is not
drawn over the section under it`), and its frames are 2 px, which moved
the backend hatch test's strip onto an outline (`tests: the backend
hatch test reads its strip where the view draws it`). A test that maps
scene or widget points into a `grab()` of a scroll area takes the
viewport's offset in it, which is the style's frame width.

**The text and width rows once at 125 %** (2026-12-26, registers 1186 and
1200). Because of the above no row ever stood at a fractional scale, and the
user's monitor has one. A text that just fits, a width taken in whole pixels
and a centred text's first pixel come out otherwise there. So in each batch's
round on Windows these rows run once more so:

```
set QT_ENABLE_HIGHDPI_SCALING=1
set QT_SCALE_FACTOR=1.25
```

before `gui-test.cmd` or `gui-test-suite.py`, which keep both; the first is
needed, as `gui-test.cmd` sets it to 0 where it is not given. The fonts stay
at 96 dpi, and so the monitor's own scale does not come on top: the window's
`devicePixelRatioF()` read 1.25 so, and 1.5 with 1.5. The rows are the
`GuiPanelTexts*`, `GuiPanelNumbersWhole*`, `GuiTaskPanelWidth*`, `GuiTaskBox*`,
`GuiTaskDock*`, `GuiTaskFormLeastWidth`, `GuiPdPanelWidthsStickyColumn`,
`GuiTdTaskPanelWidth`, `GuiPMIPanelWidth`, `GuiTxnPanelNarrow`,
`GuiDocksFitTheScreen`, `GuiEditToolbarPlainWidth` and
`GuiTdProjGroupPrimaryFieldFits`. Run what is red again by itself: with six at
a time three of twenty were red that passed alone. A test that compares
pictures of a text must know the text at each fraction of a pixel it can begin
at (`panel-texts-whole-or-dotted-by-ink.py`).

**A TechDraw page on its GL viewport cannot be read by `grab()`**
(2026-12-19, register 666). With the page renderer's composite on and a
device that shares Qt's GL (Linux), the page's viewport is a
`QOpenGLWidget`, and its own `grab()` and `grabFramebuffer()` came back all
white on dell -- llvmpipe and the RTX 3060 alike, at any zoom, with the page
plainly drawn on the screen. A row that judges pixels of that route reads
the screen over the viewport instead (`QScreen::grabWindow()` of the window
at the viewport's offset), the same way for both routes, as
`td-page-concave-fill-past-gl-limit.py` and the probe
`tests/gui/probes/td-page-gl/zero-copy-gate.py` do; its old pixel claim was
blind to the route it was about. Timing that route has traps of its own:
`repaint()` from Python returned in 0.00 ms on both routes having painted
nothing; an update's time to its paint is paced by the window's compositing
once the window holds any GL widget (50 / 137 ms flat on the GPU whatever
was drawn); and under VirtualGL `glFinish` is where the faker reads the
frame back, so a GL paint timed to its finish measures VirtualGL. The probe
times the paint inside the paint event (an event filter handing it to the
view's `viewportEvent()`); a frame-time number for the GL route still wants
a real X server on the GPU, not VirtualGL.

**Pictures in GUI tests: never the screen where it cannot be read**
(2026-12-19, registers 666 and 687). Reading the screen is right only where
the screen holds what the test drew. On Windows' hidden desktop it does not:
the read comes back all black, or as the user's own screen. Nor on rootless
Xwayland -- a GNOME Wayland desktop, its `:0` included, and a headless
gnome-shell alike: an X read of the screen (`QScreen::grabWindow()`, `xwd`)
comes back all black, both for a raster window and for a GL one. So a row reads
the window's own `grab()` there, and where that is blind too (the GL page
above), its picture claim is a SKIP that names the reason; the row's other
claims still run. Xvfb's screen reads fine, which is why the Linux column
can read the screen at all. `td-page-concave-fill-past-gl-limit.py` does this
on win32. The shared helper `tests/gui/window_picture.py`, which makes the
choice once for every row, arrives with batch M; rows move onto it then.

**Under an endpoint scanner, re-run every failure alone before reporting it**
(2026-12-10). The whole column through `scripts/gui-test-suite.py` at 3 jobs,
on a box with an endpoint scanner: about 3 of 655 tests never started within
the 240 s guard -- exit 124, no output, no `user.cfg` written. They were not
defects: re-run alone (`--filter <name>`, 1 job), all three passed. Load- and
timing-sensitive rows fail the same way, so the rule is general: a failure in
a full run is reported only after it fails again alone.
`docs/DevEnvironment.md`, "When processes start and then never run", has the
scanner's side of it.

Before the driver, a test was run by hand under cdb, which is still the
way to catch a crash's stack:

    powershell -File D:\works\sw\tools\run_cdb.ps1 -UserHome <dir> -StartupScript <wrap.py>

where `wrap.py` is three lines that set `GT_OUT` and `GT_RESULT` in
`os.environ` and `exec` the test file in its own globals.
`GuiServeSelectionEcho_tests_run` was run this way for stage 5 of
`SceneServerPort.md` (section 7.5 there).

**A known load-sensitive assertion in that test, seen 2026-09-22.** Under
`ctest -j8` on a busy box, `a batch of two ctrl-picks pushed one frame`
failed with `frames: 2, first after 32.3 ms`. One failure in three full
runs that day; it failed when ctest scheduled it 32nd, among many
parallel jobs, and passed when it was scheduled last. Alone it passes
3/3 in about 10 s.

It was a defect in the test's subject, **fixed 2026-09-30**.
`SceneServer.cpp`'s `'B'` handler dispatched each ray on its own, and
each became its own queued call on the GUI thread. Marking dirty and
publishing on the next zero-interval tick is what the source already
did; what it could not do was see the second pick in time. Under load the
socket thread was preempted between the two posts, the GUI thread ran
the first pick, the tick published it, and the second pick published
again. The two failures on 2026-09-30 (2 runs in 13 alone) had their
first frame 2.4 and 2.9 ms after the send: one pick (1.2 ms) plus a fast
publish (1.5 ms), where a whole batch comes back in 7 to 8 ms (the 32.3
ms above is presumably the same, slowed by eight parallel jobs). A traced
run showed no publish that a pick had not asked for. The pick handler
now takes every ray of a message in one call
(`SceneStreamServer::setPickHandler`), and both installers apply them in
one queued call, so a batch has one publish by construction. Wire test:
`SceneServerWire.aBatchIsDeliveredInOneCall`.

**On macOS they do not register either** -- the same `xvfb-run` guard -- but
there the box has `.conda/run.sh` and a window server, so a hand run is the
driver minus xvfb and `timeout`:

    OUT=/tmp/gt-echo; mkdir -p "$OUT/.iso/cache" "$OUT/.iso/config"
    XDG_CACHE_HOME=$OUT/.iso/cache XDG_CONFIG_HOME=$OUT/.iso/config \
    GT_OUT=$OUT GT_RESULT=$OUT/result.txt \
    .conda/run.sh build/mac-relwithdebinfo-801/bin/FreeCAD \
        --user-cfg "$OUT/.iso/user.cfg" tests/gui/serve-selection-echo.py

**The whole set where ctest has none of it -- macOS, or a Linux box without
xvfb-run** (2026-12-02): `scripts/gui-test-registered.py --out <dir>
[--build build/mac-relwithdebinfo-801] [--filter <regex>] [--again]
[--list]`. It reads the registrations with `scripts/gui-test-suite.py`'s own
`registered()` and `registered_env()` (a second reader of
`tests/gui/CMakeLists.txt` beside cmake, which follows no `foreach()`: a row is
written out, one `fc_add_gui_test()` each; `TestsGuiSuiteReadsRows_tests_run`
holds what it reads to what cmake registers, register 1058) and runs each test
as ctest would --
`gui-test.sh <script> <dir>/<name> --timeout N`, FC_BUILD and the test's
registered ENVIRONMENT (QT_SCALE_FACTOR=2, GT_KIND=sheet, a seed profile and
the rest) -- strictly one at a time, in a home of its own, with the keys that
point a run at another profile cleared. Its header names every registered
variable it gives, and the tests inside an `if()` it does not evaluate, which
it runs all the same (the chess import, which says SKIP without the MaterialX
submodule). A test registered with an entry it cannot give -- a generator
expression, an unknown variable, a profile key, `LD_PRELOAD` -- is NOT RUN,
one line naming the entry, counted apart and not a failure: the clock pair,
whose shim it cannot preload, on every platform. Before the first test it
checks what `gui-test.sh` needs and it can see (the launcher, `.conda/run.sh`,
the build's FreeCAD binary, the scripts, any seed profile); a missing one is
one SETUP line and exit 2, not a row of failures. A test with a verdict in
`--out` is not run again, so a run of hours can be stopped and picked up. On
macOS the tests draw on the logged-in screen (`gui-test.sh`), so it is a run
to start on purpose, not a step of a plain `ctest`.

**The GUI lock and holds** (2026-12-14). A whole-tree `ctest` runs every
registered GUI row too, which once ran six rounds at a time beside another
session's gate that had agreed to have the box to itself, because only a
private script honoured the agreement. Now `scripts/gui-test.sh` takes the
account's GUI lock (`GT_LOCK_FILE`, default
`/var/tmp/gui-test-registered.<uid>.lock`) SHARED for each run, so ctest's
rows still run side by side, while a gate holds it EXCLUSIVE --
`scripts/gui-test-registered.py` does for its whole column and tells its
runs (`GT_LOCK_HELD=1`); a script of one's own that holds it must say the
same, or its run waits for it. A run waits for the lock at most
`GT_LOCK_WAIT` seconds (3600; a ctest row 1800, added to its TIMEOUT) and
then exits 3 having started nothing. `GT_LOCK_EXCLUSIVE=1` makes one run
take it exclusive. For longer than a run, a session reserves the GUI with a
hold: a file (`GT_HOLD_FILE`, default `/var/tmp/gui-test-registered.<uid>.hold`)
whose first line is the owner's token. While it exists, a run whose
`GT_HOLD_TOKEN` is not that token starts nothing and exits 4 -- 77 for a
ctest row (`GT_HELD_EXIT`), a skip that says "held" -- and the registered
runner exits 4 before its first test. The hold is read again once the lock
is had. No `flock(1)` (macOS by default): no lock, said in one line, as
before. `scripts/gui-test.cmd` (Windows) has neither.

A hold is taken only where there is none, and let go only by its owner:
`set -C` makes the `>` fail when the file exists, so two sessions never both
believe they hold the box, and the release reads the first line before it
removes anything.

    H=/var/tmp/gui-test-registered.$(id -u).hold
    (set -C; printf 'occt-batch-e\npid %s host %s start %s\n' \
        $$ "$(hostname)" "$(date +%FT%T)" > "$H") || cat "$H"   # reserve, or who has it
    GT_HOLD_TOKEN=occt-batch-e scripts/gui-test.sh t.py out      # owner runs
    [ "$(head -1 "$H")" = occt-batch-e ] && rm "$H"               # release, if still ours

A hold whose owner's process is gone (the pid on its second line) is stale:
it is removed by its owner, or by whoever coordinates the sessions -- never
by a session that merely finds it in its way. A ctest run under a hold
reports its skip count with its pass and fail counts: a held GUI row is a
skip, and "100% passed" with 300 skips is not a GUI run.

The lock alone does not keep a long gate's box to itself. `flock(2)` is not
fair: while ctest at `-j N` keeps starting GUI rows, each taking the lock
SHARED, there is nearly always one holding it, and a gate waiting for it
EXCLUSIVE can wait indefinitely. A gate that needs the box for hours sets a
hold first, and takes the lock once the rows already running have ended.

A row that adds keys of its own to its ENVIRONMENT appends them --
`set_property(TEST ... APPEND PROPERTY ENVIRONMENT "KEY=value")`; a plain
`set_tests_properties(... PROPERTIES ENVIRONMENT ...)` replaces the lock's
keys `fc_add_gui_test()` gave it, and the row then fails under a hold
(exit 4) instead of skipping. `TestsGuiRowsKeepLockKeys_tests_run` reads
every GUI row's properties (`ctest --show-only=json-v1`) and fails for one
without them.

`scripts/gui-test-lock-check.sh` proves the lock and the holds with rows of
its own lock file and hold file, but holds the account's REAL lock
exclusive for its whole length (it runs FreeCAD several times): it is run
by hand, when the box is free, and is no ctest row.

**The Safari leg of the browser console** is macOS-only and takes no browser
tooling at all -- no puppeteer, no Chrome, no WebDriver. `open -a Safari`
opens the same gate page the C4 driver does, the page drives the panel itself
(`?drive=1`) and POSTs its verdict to a collector the test runs (`?report=`),
and `?guest=worker` forces the transport. It needs only the web bundle
(`npm run build` in `src/Gui/Renderer/web`, into `build/wasm/web`) and a
FreeCAD with the sandbox host:

    OUT=/tmp/gt-safari; mkdir -p "$OUT/.iso/cache" "$OUT/.iso/config"
    XDG_CACHE_HOME=$OUT/.iso/cache XDG_CONFIG_HOME=$OUT/.iso/config \
    GT_OUT=$OUT GT_RESULT=$OUT/result.txt \
    .conda/run.sh build/mac-relwithdebinfo-801/bin/FreeCAD \
        --user-cfg "$OUT/.iso/user.cfg" tests/gui/sandbox-console-safari.py

It opens a tab and closes it again at the end (`SAFARI_KEEP=1` leaves it);
`SAFARI_BROWSER` names another browser for `open -a`, which is how the same
drive gates the worker path in a browser that has JSPI.

`sandbox-console-viewer-browser.py` takes `SAFARI=1` for the same treatment
of the REAL viewer page: it needs `build/wasm` built, and the page loads its
own drive from `?drive=console` rather than having one injected.

**Chrome for Testing on macOS 12: pin 137.** The current build (153) does not
start on Monterey -- `dlopen ... Symbol not found:
_kVTCompressionPropertyKey_ReferenceBufferCount ... Expected in
VideoToolbox.framework`, which is a macOS 13 symbol. `npx @puppeteer/browsers
install chrome@137` is the newest that runs here, and it is new enough for
every browser leg: JSPI shipped in Chrome 137. The binary is inside an app
bundle, so `CHROME` is the executable within it:

    CHROME="$HOME/.cache/puppeteer/chrome/mac-137.0.7151.119/chrome-mac-x64/\
    Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"

No `CHROME_LIBS` here -- that is the Linux box's libasound workaround.

`GuiServeSelectionEcho_tests_run` passes that way, 2026-09-07: eight PASS
lines and `DONE`. Its run log used to be unreadable for a reason that had
nothing to do with the test -- see "Toolbar paints threw on macOS 12" below,
now fixed; the log is 16 lines.

That one exists because the render goldens found the crash by accident
under load and then had to stop finding it: a golden must not animate,
and the ten-frame animated fit was the window. The test opens the same
window on purpose -- a command registered by the script pumps a
`QEventLoop` for three seconds, invoked from a timer that waits for the
document to carry `LiveImport` -- and it checks that the window was
actually reached rather than merely that nothing crashed: the tree
created items inside the loop and rewrote `TreeRank` doing so, which is
the write the guard judges. That last one is not free: the tree only
renumbers once it has connected the document's change signal, at the end
of its first tick over that document, so the script seeds the document
with one object and waits for the tree to show it before importing. The
first version did not, populated and connected in the same tick inside
the loop, wrote no rank, and passed with the exemption reverted -- which
is why the rewrite is asserted. The second version wrote the rank and
still passed reverted: the load's own claim on `LiveImport` ends with
its visual drain, and an idle box drains the chess set before the tick,
so the document was no longer live at the write -- the reason the crash
needed three heavy tests in parallel to show. So the script holds the
document live through `Gui.setLiveImport` around the import, the way a
Python progressive importer does, and asserts the document was still
live when the loop ended. Proven by reverting the `TreeRank` exemption
in `App::Document::checkUserEdit`: the run then reports the refusal at
`Face.TreeRank` and dies in `DocumentObjectItem::getParentItem` on the
next tick, the original crash frame for frame. The same run found a
second refusal the fix had not covered, the origin group's resize timer
reaching the guard as `Origin.ViewObject` (`docs/DocumentLoad.md` sec
15.2), which is now the third identity exemption.

Registration needs `FreeCADMain`, `FreeCADGui`, `xvfb-run` and
`.conda/run.sh`; the tree says so at configure time when one is missing.
The chess asset comes from the MaterialX submodule, so without that
checkout the test is not registered.

#### Running the GUI suite natively on Wayland

`GT_FORCE_WAYLAND=1` makes every test that would run on xcb under Xvfb run as
a native Wayland client of the private headless GNOME Shell that a
`# gui-test: wayland` test gets (`scripts/gui-test-wayland.sh`). Tests marked
`offscreen-only` or `wayland-session` keep their own platform, and the switch
does nothing with `--window` or off Linux. The default path, xcb under Xvfb,
is unchanged.

    env -u FREECAD_USER_HOME GT_FORCE_WAYLAND=1 TMPDIR=/var/tmp/<dir>/ \
      .conda/limited.sh .conda/run.sh ctest --test-dir build/conda-relwithdebinfo-801 \
      -R '^Gui.*_tests_run$' -E 'Browser_tests_run$' -j2

**A red test in this run is not a defect by itself.** Measured on dell
(2026-12-04, main ad9714b3e5, NVIDIA RTX 3060, 2h21 at -j2): 434 of 462
passed against 462 of 462 under Xvfb. The counts are from that commit; the
suite has grown since (main ced413a4a7 registers four GUI tests more), and
those have not been run natively. Every one of the 28 is the harness or a
test assumption:

- **No window had the focus -- fixed in the helper.** The headless shell
  starts in the Overview, as a session does at login, so the test's window
  never got the keyboard focus: `activateWindow()` does nothing on Wayland,
  and the compositor takes the clipboard only from the focused client. With
  the Overview open, an earlier run (main 04af8fb001) failed 3 more tests
  (OverlayTitleButtonsTheme, ImportClash, PasteAssignLook) and ended 3
  clipboard tests in a SKIP (PasteFollowsTheClipboard,
  SketchCopyClipboardLeak, XLinkSnapshotSave). The helper now closes the
  Overview at start, and all six pass.
- **4: the window is smaller.** mutter gives the main window 1138x853,
  where Xvfb, with no window manager, leaves it at 1280x1024. Four tests
  assume the larger window and fail natively exactly as they fail under
  Xvfb at 1138x853 (checked claim by claim): DatumPickedThroughAFace (one
  perspective pick), ExpressionEditor (the editor's split), TaskPanelPlace
  (13 claims on where a panel goes), NaviCubeClearOfPanels (the cube meets
  the bottom dock).
- **18: real input is needed, and a test sends none.** A test drives the
  program with `QApplication.sendEvent`, which carries no input serial. On
  Wayland a grabbing popup (a QMenu, a completer's list) needs the serial of
  a real press: Qt logs `Failed to create grabbing popup ... parent window
  has received input` and shows nothing. QDrag and unplugging a toolbar need
  a real press held. A tool tip window with no parent needs a window that
  has had real input, which Qt takes as its transient parent. The 18:
  SurfaceEdgeMarkers, DragKeepsTheView, FilletGroupsAndPreviewMenu,
  ToolBarTitleBarMenusAndDrags, SketchElementsIcon, SketchVisualLayers,
  SketchBoxSelection, SketcherPreferences, ToolTipIconAndImages,
  OmniSearchFirstBringUp, OmniSearchHighlightedRow, OmniSearchRecentItems,
  PreferencesResetAll, PreferencesCloseDoesNotWait, AnimationTimeline (its
  abort follows from its menu), TooltipWidgetGone,
  WorkbenchSwitchNoWidgetLeak, SheetViewOnRequest. Input injected through
  the shell's own `org.gnome.Mutter.RemoteDesktop` on the private bus was
  tried: the session starts and the window takes the focus, but no key or
  button reached Qt. **Whether these work for a person is a manual check on
  a real desktop.**
- **6: the test assumes X11.** Four send input through XTest ("no X
  display to click on"): TaskPanelOverlay, ActiveViewActiveCell,
  PartDesignPortCandidates, and one claim of TaskPanelInView.
  DocksFitTheScreen resizes a floating dock to 1631 px on a 1280 px screen:
  Xvfb has no window manager to stop it, while mutter clamps it to 1274, as
  any X11 window manager would. SketchDimensionLabelOffset misses its
  tolerance by about 0.03 at the window size mutter gives (1138x853), and
  fails the same way under Xvfb at that size.

One more test passes with a SKIP natively: ViewCellCloseKeepsThePicture reads
the screen, and Wayland gives a client no screen grab.

The native run also showed, outside any test: the compositor places
windows (`move()` is ignored, while Qt reports the geometry asked for);
`QCursor::setPos` is refused (the only live caller on Linux is "Reset cursor
position on rotation", off by default); without the custom title bar the
window gets Qt's own `bradient` frame, since GNOME draws no server-side
decorations and the env's Qt has no other decoration plugin. On the Intel
GPU (NVIDIA hidden), a sample of 31 tests gave the same results as NVIDIA.

#### The first run with Transaction merged (2026-10-12)

The driven tests do not run on the Windows box, and LinkVibe had a week
of work from it, and the `Transaction` branch merged there, when they
were next run here: 26 failed on their merits. What was the Transaction
work's doing -- six faults fixed, nine of these tests re-aimed -- is
`docs/TransactionLogJournal.md` sec 33.14. The rest was this:

| Test | What it was | Changed |
|---|---|---|
| `GuiSelectionOnTopHiddenEdges` (the Legacy legs) | the depth-only pass of the legacy renderer (`SoFCRendererP::applyMaterial`) set no polygon offset of its own and drew its faces under the one the draw before left on -- a highlight's, switched on for polygons drawn as points. GL says that leaves a filled face where it is; Mesa's llvmpipe moves it toward the eye, and every visible line lying on a face then failed its depth test. Found by a `glDisable` from gdb at that draw | the product: the pass drops the offset that is not for filled faces |
| `GuiThemeSwitchContrast` | looked for the kit's `WindowDecorationButton`s, which the Linux title bar backend hides for `LinuxWindowButton`s of its own -- as many as the desktop asks for, one on a stock GNOME -- so its glyph claims ran over nothing. Behind it: that button fills itself with its palette's window colour, which no sheet set, a light square under a light glyph on the dark title bar | the test, and `FreeCAD.qss` gives the button the theme's ground. The eight other sheets were not looked at |
| `GuiTaskPanelSide` | `c9bc1e22c5` made the minimum view cell 300 px; the test splits a view 554 px across, was refused, and the refusal brought up the report view it had hidden | the test sets the minimum it needs |
| `GuiSheetViewReopen` | since `f8ceaf20c3` a view leaves its cell with a deferred delete of its own, which Qt does not run inside the nested loop the test waits in | the claim is checked a step later |
| `GuiSketchLineAngleLabelsGL`, `GuiSketchDistanceLabelExtensionGL` | since `4cb1ee6ad1` the render type decides the engine and `RenderCache` does not; the second passed, on bgfx, covering nothing of the GL path | both state `Type` = `Legacy` |
| `GuiSketchLineStyles` | `5ba1afc503` made the construction colour's default the preference's, 220 where the old constant packed to 219 | the test |
| `GuiViewCellDragFrames` | wanted a cell 500 px high to start from; under xvfb it is 484, and the scenarios need 403 | the test |
| `GuiStatusDimensionText` | wanted a view wide enough for 7 m of height to be over 10 m across, which is an aspect of 1.43; xvfb's is 1.41 | the height is taken from the aspect |
| `GuiTechDrawColourWithoutOpacity` | counted full red pixels; on a 1280 x 1024 screen the dimension's line is half a pixel over the hatch and never full red | counted by hue, as the hatch is |
| `GuiTechDrawPageBackendLineWidths` | probed 300 px left of the middle of a page pane 427 px wide: outside the picture | probes the top edge, and a probe outside the picture now raises |
| `GuiLineWeightIsItsWidth` | margins of 0.12 and 0.16 px taken from one view size on Direct3D; over six view sizes here the spread is 0.088 to 0.162 | 0.16 and 0.20 |
| `GuiOmniSearchRecentItems` | brought the box up again within microseconds of hiding it; with no window manager Qt has not yet let the focus go, no focus-in comes, and the slash that waits for one replaces what is typed later | waits half a second after a dismissal |
| `RenderGoldenRaster`, `RenderGoldenRasterFlat` | the cavity shader changed on purpose (`66ccd277b9`, `dfdfc04c5c`); depth, normal, AO and shadow are identical to the byte | re-blessed 2026-10-19 (`tests/render/refs` `18ae7a1`), restaged from the old sets: beauty only, and a second capture against the new sets is byte-exact |
| `GuiTechDrawPageBeforeItsViewProviders` | a document's views now share one sub-window, a `Gui::ViewArea`; the test closed the sub-window that held the page, which held the 3D view too, so the document closed and asked to save | closes the page's own view, and saves again a step later |

Two things seen on the way and not chased: the harness isolates the
cache and config directories but not the data one, so a stylesheet in
the user's own `~/.local/share/FreeCAD/Gui/Stylesheets` reaches the
tests; and the Linux title bar backend reads the desktop's button
layout and colour scheme through `gsettings`, so a test that turns
`CustomTitleBar` on depends on the box unless
`CUSTOMTITLEBARKIT_LINUX_DESKTOP` is set.

#### Testing on the GPU with no monitor (`--vdesk`)

`scripts/gui-test.sh <test.py> <outdir> --vdesk` runs a test on the real
GPU with the monitor off, or with none plugged in, and without the desktop
session. It is opt-in, Linux only and off by default; no ctest entry uses
it. Xvfb is llvmpipe, and `--window` on a desktop whose monitor is off
paints no frames at all, so a frame time or a picture that needs the GPU
had no rig until this one (2026-12-19, register 666).

What it starts: `scripts/gui-test-wayland.sh --vdesk`, a private headless
GNOME Shell (`gnome-shell --headless --virtual-monitor 1920x1080`) with its
Xwayland kept. It has its own session bus (`dbus-run-session`), HOME,
XDG_CONFIG/DATA/CACHE/STATE_HOME and XDG_RUNTIME_DIR under the run's
temporary folder. The test is an X client of that Xwayland (`DISPLAY`,
`XAUTHORITY`, `QT_QPA_PLATFORM=xcb`), and its session bus is the private one.
The shell composites on the GPU's render node, and its Xwayland gives X
clients the GPU's GL: the test should read `GL_RENDERER` back and say it.
The shell, its Xwayland and every service its bus started end with the run,
however the run ends. Nothing reaches the desktop session, its bus or its
settings. `GT_VDESK_SIZE` sets the monitor's size. With no gnome-shell, or
one that does not come up, the run is a SKIP with the reason. It is refused
with `--window`, and for a `# gui-test: wayland` test, which has its own
shell. The test gets `GT_VDESK=1`, `GT_VDESK_BUS` and `GT_PRIVATE_DISPLAY=1`.

**Pictures go through the shell, never an X read.** The Xwayland is
rootless, so `QScreen::grabWindow()` of the screen comes back all black, for
a raster window and a GL one alike, as on a GNOME Wayland desktop's own `:0`.
`tests/gui/vdesk_screen.py` asks the shell instead:
`widget_image(widget)` or `area_image(x, y, w, h)` call
`org.gnome.Shell.Screenshot` on the private bus and give a QImage, or None
with the reason in `WHY`. The shell answers only callers that own a name on
its allowlist (`js/ui/screenshot.js`), so the helper's connection owns
`org.gnome.SettingsDaemon.MediaKeys`. That is safe because the bus is the
run's own: no settings daemon runs on it, and nothing is displaced.

Traps met on the way:

- **The shell starts in the Overview, which scales every window down.** A
  picture is then not pixel-true, and no window has the focus. The launcher
  closes the Overview on the private bus (`OverviewActive`), as it does for
  the Wayland tests, and says so in the run's log.
- **The shell must not inherit the conda environment.** Started from inside
  `.conda/run.sh`, it found conda's `dbus-run-session` and `dbus-daemon`
  first on PATH, and conda's `GSETTINGS_SCHEMA_DIR`. Its services then timed
  out one by one, the Overview stayed open, and the test's FreeCAD waited on
  the X server until the deadline, writing nothing. The shell now starts
  from an empty environment (`env -i`, the system's PATH), for `--vdesk` and
  the Wayland tests alike. It keeps GT_OUT, so the launcher's sweep still
  finds what is left, and the GL driver's variables (`MESA_*`, `LIBGL_*`,
  `GALLIUM_*`, `__GLX_*`, `__EGL_*`, `__GL_*`), which `--gl` sets. Only the
  test's own command gets the caller's environment.
- **A killed Xwayland leaves `/tmp/.X<n>-lock` and its socket behind.** The
  launcher removes the two displays it noted, the public one and the one for
  managed services, but only when the lock names the shell's own process and
  that process is gone.
- **The 24 GB address-space cap of `limited.sh` is not a problem.** The
  shell sits at about 6 GB of virtual memory with the NVIDIA driver.
- **Timing:** time a paint inside the paint event, with the GL finished.
  Under this rig that measures the GPU, which VirtualGL cannot: its
  `glFinish` is where it reads the frame back. On an RTX 3060 the
  666 gate probe measured a page paint at 3.6-4.4 ms on the zero-copy route
  against 5.5-6.0 ms on the copy route. Its pictures through the shell
  matched the earlier comparison to within 0.04%.

#### TechDraw's tests: the App list in the console, the Gui list in the GUI

The two module lists run in two places, and neither runs in the other's.

- **`FreeCADCmd -t TestTechDrawApp`, in the console.** Its suites
  (`DimensionReferenceTest`, `ReferenceCentreTest` and the `Draw*` cases
  among them) read a view's geometry straight after a recompute, which
  holds only in console mode, where the projection is synchronous. Loaded
  into a running GUI, where the projection goes to the HLR threads, 21 of
  them failed with "No geometry" or "Bnd_Box is void" (2026-12-06, Windows)
  while every one passed in the console.
- **`TestTechDrawGui`, in a running application.** The suites that project
  and wait -- `DrawViewPartTest`, `DrawViewSectionTest`,
  `DrawViewDetailTest`, `DrawViewDimensionTest`, `DrawStoredGeometryTest`
  and the others it imports -- wait for the HLR threads on a `QEventLoop`
  driven by a `QTimer`.  Console mode dispatches neither, so
  `FreeCADCmd -t TestTechDrawGui` **hangs** instead of failing: no output,
  and it has to be killed.

The Gui list needs a running application, not a display of its own, so on
Windows it runs the same way as the two registered GUI tests above: a
startup script under `run_cdb.ps1 -UserHome <dir> -StartupScript <file>`
(or a `scripts/gui-test.cmd` script) that loads the `TestTechDrawGui`
module list -- that list only -- into one `unittest` suite from a
`QTimer.singleShot(0, ...)`, writes PASS/FAIL and `DONE` to a result
file, and quits.  The two together are the gate every TechDraw change in
`docs/TopoNamingEnhance.md` section 8 is measured against.

**Three things learnt the hard way (2026-10-02), each from a failure that
showed only in a full run.**

- *A GUI test that runs into its time limit with every check so far passed
  is a modal dialog until shown otherwise.* `GuiSketchUndoDuringDrag` hung
  for its 300 s in one full run: `gdb -p` on the FreeCAD process (the pid
  whose `/proc/PID/comm` is `FreeCAD`; `timeout` and `xvfb-run` carry the
  same command line) showed `QDialog::exec` under
  `ViewProviderSketch::editDoubleClicked`. The sketch told a double click by
  the wall clock, which WSL2 steps back by about a second every half minute,
  so the test's second press on a label, seconds after its first, opened the
  datum dialog. Fixed in the product (`15ef4145c4`, the steady clock, as
  `e35e9990b4` had done for the view's own clicks). To catch a rare one:
  loop the test in a directory of its own beside `ctest -j6` and attach on a
  stall -- it stalled twice in about 25 runs that way, and not in 45 after.
- *A test keeps its configuration between runs.* `gui-test.sh` isolates a
  test in `<outdir>/.iso`, and ctest reuses the directory, so a preference a
  test leaves set is there at its next start. `sketch-constraint-panel.py`
  left the constraint filter at "Named" and failed its first check the
  second time. A test that changes a preference clears it before it begins
  and when it ends.
- *A synthetic click needs a mouse move with nothing between it and the
  press.* A redraw forgets what is under a pointer that does not move; with
  a wait between the last move and the press, a redraw that came due under
  load left the click with nothing to pick (2 in 45 runs of
  `sketch-constraint-external-pick.py` beside the whole suite, none in 21
  since its helper sends a move right before the press and the release).
- *A test that asks the main window for ALL its widgets poisons its own
  later readings* (2026-10-07). `mainWindow.findChildren(QWidget)` makes
  the binding adopt every widget it returns as a child of the main
  window's wrapper, and that wrapper lives for the session: the widget
  inside each 3D view is among them. Close the view, open another whose
  inner widget is allocated where the old one stood, and
  `view.graphicsView()` is handed the dead one's wrapper -- "Internal C++
  object (PySide6.QtWidgets.QGraphicsView) already deleted", about one
  run in three of `task-panel-side.py` as first written. `gc.collect()`
  does not clear it: the main window's wrapper holds it. Scan with
  `QApplication.allWidgets()` instead, which adopts nothing (eight runs
  of eight after); ask the main window only for what is few and stays --
  its dock widgets, a named child.
- *A dock that comes up by itself in a test is a message.* The report
  view raises itself on a warning. `task-panel-side.py` had its cells 208
  pixels shorter than it had laid them out, and no check of its own
  failing for any other reason: Qt had warned about a stacked widget, on
  the report view and nowhere in the run's log. Read the report view's
  text (`Gui::DockWnd::ReportOutput`, `toPlainText()`) before taking a
  geometry that moved for a layout problem.

**The clock step can be made on demand.** Waiting for WSL2 to step the
wall clock is how the first two of these were caught, in tens of runs.
`tests/gui/clock-step-shim.c` is a preloaded `gettimeofday()` -- what
Coin's `SbTime::getTimeOfDay` reads, so every event stamp and sensor --
with a function that moves it; `clock-step.py` (`GuiClockStep_tests_run`,
Linux) calls it through ctypes at the moment a case names, back 0.97 s.
It found a third family the reading had missed, a press stamp against a
release stamp (`centerTime`, nine navigation styles): a middle button held
for a second and released across a step recentred the view. Fixed with
the spin and the hover pick's delay in `dbc440f64c`. To put any other
interval to the test: `LD_PRELOAD` and `FC_CLOCK_SHIM` set to the built
`tests/gui/FCClockStepShim.so`, and `ctypes.CDLL(path).fc_clock_step(-0.97)`
where the step should fall. What is left on the time of day in `src/Gui`
is stamps (Quarter, the touch events) and Coin's own sensors, no interval.

**A fourth family: a timed wait (2026-10-07).** No code of ours reads the
time of day here, so the shim above does not reach it. A
`std::condition_variable::wait_until` on a steady deadline is, in every
Linux build of ours, a `pthread_cond_timedwait` against the WALL clock
(libstdc++ without `pthread_cond_clockwait`: the conda toolchain's old
glibc sysroot), and a wall clock stepped back returns it late by the step.
Late is harmless until a second deadline stands behind the first: the
sandbox's `Watchdog` fired its soft stage a second late and its hard stage
11 us after, and `ExpressionImageBudgetTest.runawayBytecodeLoopIsStopped`
failed in two of the eight full runs of 2026-10-05 to 2026-10-07 and
never alone (`docs/Sandbox.md`, "The grace runs from the soft stage").
Two lessons. A slow guest was the wrong suspect and cost nothing to rule
out -- two busy loops per core, six runs of six passing three times
slower; what load may do is step the clock, which is where the steps
were measured. And the step can be made on demand
here too: a preloaded `pthread_cond_timedwait` that adds a second to the
one deadline 250 to 320 ms away (twenty lines, `dlsym(RTLD_NEXT)`) failed
the unchanged test in its recorded words at the first run. NOT SHOWN is
that this is all of it: a 300 ms wait against a step every 32 s is one
run in a hundred, not two in eight, and both failing runs took 10.3 s
where a step at the box's usual speed makes 6 -- two boots on a box twice
as slow would make 10, and one of the two had builds beside it. So the
test prints how long its loop ran before it was stopped (300 ms on time,
1300 after a step), and says which stage stopped it: a recurrence names
its cause. The other
timed waits in `src` -- `PreMesh.cpp`, `CyclesStream.cpp`, two in
`SceneServer.cpp` -- have no second deadline behind them (read, not run):
a step makes each late and nothing more.

**A fifth family: a budget (2026-10-08).** A loop that works until its
time is spent, timed by the time of day, works on through a step until
it has made the step good. The two drains of a progressive load were
such loops (`docs/DocumentLoad.md` sec 18.10): `std::chrono::
high_resolution_clock` is the system clock in libstdc++, so the name
says nothing about which clock a build gets. The shim reaches this one:
it steps `clock_gettime(CLOCK_REALTIME)` too now, which is what the
standard library's system clock reads, and it has a SCHEDULE --
`fc_clock_schedule(seconds, delay, every, count)`, ended and taken back
by `fc_clock_unschedule()` -- because the step has to fall inside a slice
on the very thread the test runs on, where the test cannot make it by
hand. The schedule's steps are a function of the steady clock alone, so
they are made whether or not anybody reads. `drain-clock-step.py`
(`GuiDrainClockStep_tests_run`, Linux) loads a document with the time of
day going back 0.97 s every 100 ms and reads the drains' closing lines.
Two things to know when using it. A step made this way exists in the
process only: a timed wait still ends by the kernel's clock, so a wait
on a deadline computed from the stepped time of day returns at once (the
fourth family's waits spin instead of running late). And who reads the
time of day is countable -- `fc_clock_reads()`, `fc_clock_calls()` -- which
is how the reporters were found: 417000 reads in one load of 2400
objects, 174 an object, from the `FC_TIME_*` macros and the build
timers. All of those are on the steady clock since.

**What the wall clock's steps were (2026-10-08).** Two time services of
the guest correcting each other. WSL holds the guest on the WINDOWS
clock by itself (WSL 3.0.1.0, kernel 6.18.40.1: something adjusts the
kernel's frequency every few seconds), and `systemd-timesyncd` was
separately setting it by `ntp.ubuntu.com`. This box's Windows clock stood
0.51 s ahead of that server -- more than the 0.4 s timesyncd will slew --
so each of its polls, 32 s apart, was a step back, and the other loop
answered by running the clock fast: `adjtimex` gave a tick of 10251 to
10278 us where 10000 is normal, set again every few seconds, and
`CLOCK_MONOTONIC` gained 23000 ppm on `CLOCK_MONOTONIC_RAW`. So between
steps EVERY clock of a process ran 2.5 % fast, the monotonic one too.
Episodic because it only starts while Windows and the server differ by
more than 0.4 s. With `systemctl stop systemd-timesyncd` the tick was
10000 at once, the frequency within 1.5 ppm, no step in 100 s and the
guest 21 ms from its host; `systemctl disable --now systemd-timesyncd`
is the lasting form. The clock SOURCE is not it: `tsc` to
`hyperv_clocksource_tsc_page` changed nothing. To see it in half a
minute, without root: the tick `adjtimex` reports (ten lines of Python
through ctypes, `modes` 0), `timedatectl timesync-status` for the
offset, and on Windows `w32tm /stripchart /computer:ntp.ubuntu.com
/samples:3 /dataonly`. What it did to a measurement, and to one
comparison that had to be taken again, is `docs/DocumentLoad.md` sec
18.9.

### Toolbar paints threw on macOS 12

**Found 2026-09-07 by the echo test's log, fixed the same day** --
`src/Gui/MacSymbolIconCompat.mm`, which carries the full explanation.
Kept here because the symptom is what a test run shows you.

Every GUI run on the macOS box used to log a burst of this over the
first second, around thirty times:

    +[NSImageSymbolConfiguration configurationPreferringMonochrome]:
        unrecognized selector sent to class 0x...
    ===== CAUGHT ... unknown exception =====
      event type 12, receiver QToolBarExtension 'qt_toolbar_ext_button'
    QBackingStore::endPaint() called with active painter
    QPaintDevice: Cannot destroy paint device that is being painted

and write a `crash-*.log` under `~/Library/Application Support/FreeCAD/`
holding nothing but those catches. It was not the test's, and not this
tree's: a bare GUI start with a script that only closes the main window
produced the same 28 of them. Event type 12 is `QEvent::Paint`, so what
threw was the *paint* of a toolbar's overflow button and of a tool
button's menu arrow -- Qt 6.7 and later resolve `QStyle::standardIcon()`
on a Mac to an SF Symbol (`SP_ToolBarHorizontalExtensionButton` is
`chevron.forward.2`) and render it at paint through `QAppleIconEngine`,
whose `configuredImage()` calls a macOS 13 class method with no
availability guard. The Objective-C exception unwound out of
`QWidget::event`, `GUIApplication::notify` caught it as an unknown
exception, and the painter it left open is what the two Qt warnings were
about. The `>>` overflow chevrons never drew.

The fix supplies the missing class method, at image load and only when
the running system lacks it, as an empty symbol configuration -- which is
a verified no-op on the merge and says what macOS 12 does anyway. After
it: no exceptions, no crash log, the chevrons draw, and the echo test's
run log is 16 lines instead of 263.

Whether Qt itself has been fixed is a separate question, and this asks
it -- bare PySide6 loads no FreeCAD library, so our fix is not in it:

    .conda/run.sh python -c 'import sys; from PySide6 import QtWidgets; \
        a=QtWidgets.QApplication(sys.argv); \
        a.style().standardIcon(QtWidgets.QStyle.StandardPixmap. \
        SP_ToolBarHorizontalExtensionButton).pixmap(16,16)'

Today it aborts with the uncaught `NSInvalidArgumentException`. A Qt that
guards the call would return silently instead, and the compat file would
then be dead weight rather than wrong -- it keys off the OS, not off Qt,
so it already adds nothing on macOS 13 and later.

## 4. What is deliberately not run, and why

Seven cases. **None of them is a known defect**; each is a place where this
fork decided something different from upstream, or a case whose subject the
fork has retired.

### Ten disabled

- `Tests_run` carries six `ExpressionImageBenchTest.DISABLED_Bench*` cases
  (`tests/src/App/ExpressionImageHost.cpp`). They are timing benches for the
  expression sandbox -- native engine, image round trip, bridge hop,
  instantiation, breakdown, transport floor -- not correctness tests; they
  print microseconds and assert nothing a pass/fail run cares about. Run
  them on purpose with `--gtest_also_run_disabled_tests
  --gtest_filter='ExpressionImageBenchTest.*'`; the numbers they produced
  are recorded in `docs/Sandbox.md` sec 8.1.
- `TopoShapeEx_tests_run` carries three, each ruled an accepted difference
  by phase 4 of the topological-naming harvest rather than a bug. The reason
  is written above each case; in short:
  - `DISABLED_makERevolve` -- our `makERevolve` ends with `fix()`, added
    because `BRepPrimAPI_MakeRevol` can produce a surface with reversed
    parameters (realthunder/FreeCAD#559). Upstream has no such call, and
    that `fix()` is what stamps the extra `;:M;MAK` step on one face name.
    Adapt the expectation if the case is ever wanted; do not remove the fix.
  - `DISABLED_makEBSplineFace` -- the two implementations genuinely differ.
    Ours matches edges geometrically and carries names through `makESHAPE`
    with a tagged face; upstream maps by index and ends in
    `setElementComboName` with an untagged one, which is why its expectation
    has no tag postfixes despite tagged inputs. Upstream's own source marks
    that path "TODO: Is this correct?".
  - `DISABLED_makEOffset2D` -- the input wire is a rectangle, so it has four
    edges. Our map names all four and their four vertices; upstream's
    expectation names two of each and carries a doubled `;OFF` step. Ours is
    the more complete map.

  Background: `docs/UpstreamNameMap.md`.
- `Part_tests_run`'s `FeaturePartCommonTest.DISABLED_testHistory` asks for a
  `ShapeHistory` this fork never writes. `PropertyShapeHistory` is retiring
  in favour of topological naming: every site that builds one sits under
  `FC_NO_ELEMENT_MAP`, a macro nothing in the build defines, so `History` is
  declared and always empty. The Gui side was brought in line too -- the
  colour-inheritance blocks in `ViewProviderBoolean`, `ViewProviderMirror`,
  `ViewProviderCompound` and `ViewProviderRuledSurface` are under the same
  macro. The equivalent assertions now live on the element map, in
  `TopoShapeEx_tests_run`.

### Three skipped

`QuantitySpinBox_Tests_run`'s `test_SimpleBaseUnit`, `test_UnitInNumerator`
and `test_UnitInDenominator` assert upstream's contract, not a gap here.

Upstream rewrote `QuantitySpinBoxPrivate::validateAndInterpret` into a regex
pre-processing pass that reverses the input string, matches units against a
second unit table spelled backwards, textually rewrites forms like `1/10mm`,
and then accepts whatever parses within range -- **dropping the dimension
check**, so an upstream Length field will take `5 kg`.

This fork parses instead of rewriting: `Base::Quantity::parse` first, then
`App::ExpressionParser::parse` plus `isSimpleExpression`, and it checks the
parsed dimension against the field's own unit. The box in those three cases
is default constructed, so it has no unit and nothing dimensional is
acceptable to it. Set a unit and this fork takes the same arithmetic --
which is what `test_ArithmeticInTheFieldsOwnUnit` and
`test_WrongDimensionIsRejected` were added to state. **Do not port
upstream's rewrite.**

### Python skips

49 skipped and 6 expected failures, none of them ours to fix:

| Reason | Count |
|---|---|
| `OpenCamLib not available` | 33 |
| `GUI tests require FreeCAD GUI mode` | 3 |
| assorted upstream `FIXME` / "not yet implemented" / "unstable on some platforms" | the rest |

The expected failures are all in `CAMTests.TestOpenSBPPost` and the
post-processor sanity checks.

**One skip is ours, and it hides a suite.** `PMITests.TestStep.TestNistSet` -- 18 of the PMI
module's STEP tests, the only coverage of reading and writing depths, composite frames, fits,
datum targets, tolerances per unit, supplemental geometry and placeholder graphics -- is one
skipped class unless `FC_PMI_NIST` names a folder holding NIST's PMI test files (the
`NIST-PMI-STEP-Files` folder of the MBE PMI Validation and Conformance Testing download, 17
files). A green run without it has tested none of that. The suites use NIST's February 2026
update, the one SFA ships (`Release/NIST-PMI-STEP-Files.zip` of github.com/usnistgov/SFA;
CTC-01, CTC-04, FTC-08's -e4-tg, FTC-11 and STC-09 newer than the 2021 download's); the tests
find a file of either edition:

```
FC_PMI_NIST=$HOME/works/sw/pmi-data/sfa-2026-02/NIST-PMI-STEP-Files ./bin/FreeCADCmd -t TestPMIApp
```

### The GUI scripts not registered

`tests/gui` held 121 scripts that ctest never ran, 89 of them with no reason
written anywhere. Each was run once on dell (Linux, Xvfb, 2026-12-05):
100 are registered now -- 94 passed as they were, and five were test faults
fixed in the same change (`view-cell-menu.py` had no room for three cells,
`serve-toolbar-browser.py` read the icons before they came,
`serve-animation-sequence-browser.py` lost its early readings to slow shots,
`serve-peer-selection-browser.py` took its baseline before the canvas was
still, and `techdraw-view-click-through.py` still assumed frames on); and
`line-pattern-dot.py` runs from the seed it asks for,
`tests/gui/line-pattern-dot.user.cfg` (2026-12-06) -- and this table is where
a script left out says why. They add about 16% to the GUI column on dell,
2131 s run one after another. `shape-string-table-after-gui-open.py` came in
on 2026-12-07: it read the run's `FreeCAD.log`, which `scripts/gui-test.sh`
does not write, and hears the console itself now. That showed its case gone,
not merely unread: with a string's id taken from its content
(`docs/StringTableContentIds.md`) a file written now never disagrees with the
table the GUI began, so the test claims the join, and the kept-apart branch
of `Document::Restore` is reached by no test -- it needs a file saved with
counter ids and hashed strings, and no tracked `.FCStd` is one. These 20 stay
out:

| Script | Why it is not registered |
|---|---|
| `overlay-text-ground.py` | Needs a bottom overlay with room for its two panels: under Xvfb's 1280x1024 the report view is a 42 px strip and the text reaches the panel's bottom, so "below its last line" has nothing to read (6 FAIL). A seed of the overlay's stored members and sizes (`MainWindow/DockWindows/OverlayBottom` Widgets, Sizes, Height; tried 2026-12-06) is not enough: the panels are in the overlay from the start, so the test's own setup (every dock overlaid) does not run, and 10 claims fail. It needs its setup changed, not only a seed. |
| `overlay-panel-bar-hover-pointer.py` | Wants the real screen and the system pointer (`QCursor.setPos`, its header); under Xvfb it ended on a deleted scroll bar's wrapper. |
| `techdraw-blender-pan-no-menu.py` | Platform: Windows shows the context menu on the right button's release, which the claims are about; on X11 the menu comes with the press. |
| `serve-handle-touch-browser.py` | Opens a headful Chrome, which Ubuntu 26.04's AppArmor leaves no sandbox ("No usable sandbox!"); needs an AppArmor profile for Chrome for Testing or `--no-sandbox` in its drive. |
| `camera-uplink-browser.py` | Passes, but its comparison of the uplink policies needs a page drawing faster than the 10 Hz throttle; on SwiftShader (1.1 frames/s) it skips that claim. A real GPU display. |
| `animation-export-clock.py` | Wants a real GL or Metal device (a flame drawn by the renderer). |
| `sandbox-console-safari.py` | macOS only (Safari, the guest in a worker, C6). |
| `techdraw-print-native-vector.py` | Windows only, with "Microsoft Print to PDF" installed. |
| `animation-cache.py` | By hand: the frame cache's timings and pictures, run per backend (above, 2026-11-13). |
| `navicube-per-view.py` | By hand, in a live FreeCAD (its header: through `scripts/mcp_run.py`). |
| `pattern-markers-follow-recompute.py` | By hand, as `FreeCAD <this script>` with `GT_OUT` set (its header). |
| `serve-animation.py` | Plays by the wall clock (above). |
| `camera-uplink-bench.py` | A measurement, not a pass/fail test (its header). |
| `pan-timing.py` | A diagnostic, not a pass/fail test (its header). |
| `visibility-context-bench.py` | A measurement, run once per render mode (`BENCH_MODE`, its header). |
| `visibility-resolve-bench.py` | A measurement of keeping per-view visibility resolved (`--timeout 1800`, its header). |
| `sandbox-latency-browser.py` | A measurement, not a gate (C5; two minutes on dell 2026-12-07, give it `--timeout 1800`). Its runs at RTT 2, 10 and 30 ms failed until 2026-12-07 ("the page reported: exit 2", `net::ERR_CONTENT_LENGTH_MISMATCH` on `pyodide.asm.wasm`): `scripts/delay-proxy.js` destroyed a connection's far side half the RTT + 50 ms after the near side closed, cutting a body its reader was still taking -- any reader slower than the server, at any RTT (`curl --limit-rate 5M` got 7 of 9.6 MB). It ends that side now and lets it flush; all ten runs report, 147 PASS. |
| `wsclient.py` | A helper: the serving-tier tests' RFC 6455 client. |
| `qt_settings_child.py` | A helper of `no-native-qt-settings.py` and `qt-settings-imported-once.py`. |
| `serve_pd_multi_user.py` | A helper of the `serve-pd-multi-user-*` scripts. |

**The two runners differ in one variable.** Both honour `GT_SEED_CFG` (a
`user.cfg` the test's profile starts from; `scripts/gui-test.sh` since
2026-11-30). Only `scripts/gui-test.cmd` (Windows) honours `GT_ADDONS` (a Mod
folder linked in as the test's own); `scripts/gui-test.sh` does not read it,
so on Linux `GuiAddonGuiByWorker`'s OpticsWorkbench part always skips.

### On another OCCT than the fork (2026-10-15)

FreeCAD runs on upstream's OCCT too (`FCAD_DEV_OCCT_BIN`, see
`docs/DevEnvironment.md`; on Windows `abi-upstream\tools\run-upstream.cmd`).
There a test of what the realthunder OCCT fork fixes or adds fails, or hangs,
for want of the fork -- not for a fault of FreeCAD's -- so it skips instead,
and says what it needs. On the fork nothing skips this way.

The probe is the one FreeCAD itself uses to find the fork at run time: a C
function of the fork's toolkits, looked up by name (`lookUpOCCT()` in C++,
`src/Mod/Part/App/OCCTFork.h`; `Part.hasOCCTFunction(toolkit, name)` in
Python).

- A test of one of the fork's functions asks for that function:
  `TopoDS_LockedShape_Raised` for the frozen shapes (`Document.py`'s two
  refusal cases; `SKIP_WITHOUT_OCCT_IMMUTABLE()` in
  `tests/src/Mod/Part/App/ImmutableShape.cpp`, 19 cases),
  `BinTools_ShapeSet_SetStableBytes` for `ShapeStorage.py`'s stable bytes.
  The fillet's setback corners keep their own skip, on the "OCCT fork" error
  that asking for one raises elsewhere (`FilletCornerTest`, `TestFillet`,
  `TestFilletPanel`).
- A test of one of its fixes to an algorithm, which has no function of its
  own, asks for the fork (TKBRep's `SetFuncShowTopoShape`) through
  `parttests.occt_fork.needsOCCTFork(fix)`: 24 in `regression_tests.py` (the
  thickness fixes in TKOffset, and the BREP reader's long reals, which hangs
  upstream's reader), 9 in PartDesign (the draft in TKOffset, and
  `BRepFeat_Form`'s empty result up to a face in TKFeat).
- The fork's own suites (`occt/tests/fork/{thickness,draft,fillet}`) run
  nothing there: "SKIP: not the OCCT fork", `summary: SKIP=1`, exit 0.

Which toolkit a failing test needs was measured, not read off its name: the
test run on the fork's DLLs with that one toolkit replaced by upstream's
(the fork keeps upstream's ABI, so they mix). A new test that fails on
upstream's OCCT gets the same treatment: find the toolkit, then the skip.

## 5. Two traps worth knowing before adding a test

**Give a test that touches the filesystem its own directory.**
`gtest_discover_tests` runs every case of the expanded suites as a separate
process, so under `ctest -j` several cases of the same fixture are live at
once. `ReaderTest` used a fixed `unit_test_Reader.xml` under
`temp_directory_path()` and raced itself: one process writing or removing
the file while another read it. It passed serially every time, which is what
made it look like noise. Use `tests::TempDirectory` (`tests/src/TempDirectory.h`),
which creates a unique directory and removes it on destruction. The full
suite now runs clean over five consecutive `-j8` runs.

**Initialise the Application if you touch a Property.** This fork's
`Property::touch()` asks `GetApplication().isClosingAll()` before doing
anything, and `GetApplication()` hands back a null reference until the
Application exists. `tests/src/App/Property.cpp` did not, and segfaulted.
Call `tests::initApplication()` from a fixture's `SetUpTestSuite`, the way
the other App suites do.

### Python objects freed without Python's lock (2026-12-26)

A C++ object that keeps a Python one -- the object a script asked it for, a
selection gate -- lets go of it as it goes, and it may go from the event queue,
with no Python call around it. Without the lock that crashes now and then and
lives most often, so a test that waits for the crash passes by luck
(registers 1176, 1177).

`tests/gui/unlocked-frees-shim.c` tells of every such free with its type and
callers. It is built with the GUI tests on Linux, as
`<build>/tests/gui/FCUnlockedFreesShim.so`, and `closed-by-its-tab.py`
(`GuiClosedByItsTab_tests_run`) uses it. To look at any other row with it, put a
folder in place of the build whose `bin/FreeCAD` starts the real one with the
library in front, and name it to the driver:

```bash
B=$PWD/build/conda-relwithdebinfo-801; mkdir -p /somewhere/fc/bin
for f in $B/*; do [ $(basename $f) = bin ] || ln -sfn $f /somewhere/fc/; done
for f in $B/bin/*; do [ $(basename $f) = FreeCAD ] || ln -sfn $f /somewhere/fc/bin/; done
printf '#!/bin/bash\nLD_PRELOAD=%s/tests/gui/FCUnlockedFreesShim.so exec %s/bin/FreeCAD "$@"\n' $B $B > /somewhere/fc/bin/FreeCAD
chmod +x /somewhere/fc/bin/FreeCAD
GT_FC_BUILD=/somewhere/fc ctest -R '^GuiEditGroupUndo_tests_run$'    # in the build folder
grep -a -A15 'FREED WITHOUT LOCK' Testing/gui/GuiEditGroupUndo_tests_run/run.log
```

A row stays green: read its `run.log`. What it does not see: a reference let go
of without the lock that is not the last one, and what `libpython` frees within
itself.

The same way of putting something in front finds reads of freed memory cheaply
where a whole AddressSanitizer build is too much: `MALLOC_PERTURB_=165` in the
environment overwrites what is freed (glibc), and a copy of one library with a few
of its files compiled with `-fsanitize=address`, preloaded behind `libasan.so`,
reports with both stacks (used for registers 1170 and 1171).

## 6. What the four blocked targets actually were

Recorded because every diagnosis previously written down was wrong, and the
pattern repeats: **a link error under `tests/` usually means the target did
not inherit a directory-scoped setting, not that the code is stale.**

- **`Tests_run`** -- two compile errors, both fork divergence.
  `getUniqueName("Body", {})` is ambiguous because this fork added a second
  overload taking a generator. And `tests/src/App/Expression.cpp` built
  expression trees by hand, which cannot work here: every expression
  constructor is protected behind a static `create()`, and the operator enum
  lives in `Expression.cpp` rather than the header, so
  `OperatorExpression::UNIT` does not exist to name. Both go through
  `Expression::parse` now.
- **`QuantitySpinBox_Tests_run`** -- the units-schema port replaced
  `Base::Quantity`'s QString constructor with a `std::string` one.
- **`Part_tests_run`** -- `TopoShape::getElementTypeAndIndex` was declared in
  `TopoShape.h` and defined nowhere; and `tests/.../TopoShapeCache.cpp` tests
  upstream's `Part::TopoShapeCache`, whose sources are commented out of
  `src/Mod/Part/App/CMakeLists.txt` because this fork keeps its own cache
  file-local inside `TopoShapeEx.cpp`.
- **`Sketcher_tests_run`** -- **not the Sketcher port**, which is what it had
  been deferred for. All 23 OCCT libraries came back `cannot find -lTKFillet`:
  the target links `Sketcher.so`, whose interface names them, but `Sketcher`
  gets its library path from a `link_directories()` in
  `src/Mod/Sketcher/App`, which does not reach a target declared under
  `tests/`. One `target_link_directories` call, the same fix
  `tests/src/Mod/Part/CMakeLists.txt` already carried.

Two live bugs surfaced the moment those suites first ran, both since fixed:
a pointer-to-member laundered through a `void *` in `MaterialListPyImp`
(a two-word member pointer through a one-word slot, so `this` came back
corrupted -- it hit every colour and float setter on a `MaterialList` from
Python), and the missing `initApplication` described in section 5.
