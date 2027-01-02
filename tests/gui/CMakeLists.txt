# GUI tests: FreeCAD-driven scripts that need the whole application on a
# display. Not gtest binaries: each is a Python file handed to the FreeCAD
# binary under xvfb by scripts/gui-test.sh, and it is judged by the
# result file it writes, not by the exit code (docs/Testing.md).
#
# Same readiness as the golden render tests next door (tests/render):
# the FreeCAD binaries, xvfb-run and the harness' conda wrapper. Anything
# missing means the box is not set up for them, which is reported once at
# configure time rather than failing a build that never asked.
find_program(FC_XVFB_RUN xvfb-run)
set(_fc_gui_ready TRUE)
foreach(_req FreeCADMain FreeCADGui)
    if(NOT TARGET ${_req})
        set(_fc_gui_ready FALSE)
    endif()
endforeach()
if(NOT FC_XVFB_RUN OR NOT EXISTS "${CMAKE_SOURCE_DIR}/.conda/run.sh")
    set(_fc_gui_ready FALSE)
endif()
if(NOT _fc_gui_ready)
    message(STATUS "GUI tests not registered: need FreeCADMain, FreeCADGui, "
                   "xvfb-run and .conda/run.sh")
    return()
endif()
# Read by TestsGuiRowsKeepLockKeys (tests/CMakeLists.txt): this tree has GUI rows
set_property(GLOBAL PROPERTY FC_GUI_ROWS_REGISTERED TRUE)

set(_fc_gui_run "${CMAKE_SOURCE_DIR}/scripts/gui-test.sh")
set(_fc_gui_work "${CMAKE_BINARY_DIR}/Testing/gui")

# One test = one script; its work directory (result.txt, run.log, the
# isolated configuration) is named after it under Testing/gui.
#
# ctest's own limit is the driver's (--timeout, 300 without) and a minute,
# and no less than 600: the driver's ends the test with its result read and
# its processes gone, ctest's only kills it. At 600 for every test, one that
# asks its driver for 1200 was killed at 600 -- the Assembly's suite, once
# its dynamic cases run (BUILD_ASSEMBLY_CHRONO), under a loaded ctest -j.
function(fc_add_gui_test name script)
    add_test(NAME ${name}
             COMMAND "${_fc_gui_run}" "${CMAKE_CURRENT_SOURCE_DIR}/${script}"
                     "${_fc_gui_work}/${name}" ${ARGN})
    set(_limit 600)
    list(FIND ARGN "--timeout" _at)
    if(_at GREATER -1)
        math(EXPR _at "${_at} + 1")
        list(GET ARGN ${_at} _asked)
        math(EXPR _asked "${_asked} + 60")
        if(_asked GREATER _limit)
            set(_limit ${_asked})
        endif()
    endif()
    # A test that ends with SKIP lines and nothing else -- it said why it
    # could not run -- is counted as skipped, not passed (gui-test.sh exits 77)
    # -- and so is one a hold stopped (GT_HELD_EXIT). The time a row may queue
    # behind another session's gate for the GUI lock (GT_LOCK_WAIT, see
    # scripts/gui-test.sh) is added to its limit: the run's own --timeout
    # still bounds FreeCAD.
    set(_queue 1800)
    math(EXPR _limit "${_limit} + ${_queue}")
    set_tests_properties(${name} PROPERTIES
        ENVIRONMENT "FC_BUILD=${CMAKE_BINARY_DIR};GT_LOCK_WAIT=${_queue};GT_HELD_EXIT=77"
        TIMEOUT ${_limit}
        SKIP_RETURN_CODE 77)
endfunction()

# The live-import nested-loop crash (docs/DocumentLoad.md sec 15.2): a
# command's nested event loop lets the tree populate a document that a
# progressive import is still filling. Imports the chess set from the
# MaterialX submodule; without the submodule there is nothing to import.
set(_fc_chess_glb
    "${CMAKE_SOURCE_DIR}/src/3rdParty/MaterialX/resources/Geometry/chess_set.glb")
if(EXISTS "${_fc_chess_glb}")
    fc_add_gui_test(GuiLiveImportNestedLoop_tests_run live-import-nested-loop.py
                    --timeout 420)
endif()

# A refused edit leaves nothing written (register 308, docs/DocumentLoad.md
# sec 15.2): the edit guard asks before the change, the outermost guard
# rolls back what the edit wrote before the refusal, the editors that are
# no command raise the guard, and Std_Delete shows no box. A document held
# loading by Gui.setLiveImport; the scores are in the commit messages.
fc_add_gui_test(GuiEditRefusedBeforeChange_tests_run edit-refused-before-change.py
                --timeout 300)

# A remote pick on a headless serve source comes back as a scene push
# (docs/ThinClient.md sec 8.9 step 0): the selection root fed nothing
# without a viewer, and the source was no selection observer.
fc_add_gui_test(GuiServeSelectionEcho_tests_run serve-selection-echo.py
                --timeout 180)

# The sandbox guest's files served next to the scene, for a guest booted in
# the viewer's page (docs/Sandbox.md 7.20, C1): boot.json behind the door,
# the runtime and the wheels ahead of it and byte for byte, nothing else.
# The browser leg (sandbox-console-browser.py) is not registered: it needs
# node, puppeteer-core and a Chrome (docs/Testing.md).
fc_add_gui_test(GuiSandboxConsoleServe_tests_run sandbox-console-serve.py
                --timeout 180)

# A real browser boots the sandbox guest from the FreeCAD serving it.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiSandboxConsoleBrowser_tests_run
                sandbox-console-browser.py
                --timeout 600)

# The Python console panel, used in a real browser page against the served
# document.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiSandboxConsolePanelBrowser_tests_run
                sandbox-console-panel-browser.py
                --timeout 600)

# The Python console in the real viewer page rides the viewer's own connection.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiSandboxConsoleViewerBrowser_tests_run
                sandbox-console-viewer-browser.py
                --timeout 600)

# A guest in a viewer's page reaches the served document over the socket
# (docs/Sandbox.md 7.20, C2): bridge frames through the per-connection
# endpoint, under the document's principal, with no browser -- the browser
# leg (sandbox-bridge-browser.py) is not registered, for the reason above.
fc_add_gui_test(GuiSandboxBridgeServe_tests_run sandbox-bridge-serve.py
                --timeout 180)

# A guest in a real browser page reads and writes the served document.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiSandboxBridgeBrowser_tests_run
                sandbox-bridge-browser.py
                --timeout 600)

# A desktop selection still reaches the panels that observe it
# (docs/ThinClient.md sec 8.4). Gui::Selection() resolves to the current
# instance now, and observers were pinned to the room; on the desktop no
# scope is ever opened, so this must read exactly as it did before.
fc_add_gui_test(GuiSelectionRoomPanels_tests_run selection-room-panels.py
                --timeout 180)

# A served click is resolved through the mirror of the client that sent
# it (docs/ThinClient.md sec 8.9 step 3): Coin ignores setRadius() on an
# explicitly set ray, so an edge was unpickable from a browser until the
# ray went back to the viewport point it came from.
fc_add_gui_test(GuiServeMirrorPick_tests_run serve-mirror-pick.py
                --timeout 180)

# A desktop sketch enters and leaves edit with its scene graph intact
# (docs/ThinClient.md sec 8.9 step 4). The editing root belongs to
# Gui::ViewerContext now rather than to the desktop viewer, and the rule
# that an edit mode's geometry is moved out of the view provider's root
# and put back is what this reads, through the provider's child count.
fc_add_gui_test(GuiSketchEditRoot_tests_run sketch-edit-root.py
                --timeout 180)

# The 3D sketch's edit mode (docs/Sketch3D.md section 7, phase S2a): the
# workbench and toolbars of a sketch edit, the edit scene, leaving, and
# Create 3D Sketch into the active Body.
fc_add_gui_test(GuiSketch3DEdit_tests_run sketch3d-edit.py
                --timeout 180)
# Its manipulator (S2b): where a click lands on the active plane, along an
# axis and with the height locked; the plane handles; the switching commands.
fc_add_gui_test(GuiSketch3DManipulator_tests_run sketch3d-manipulator.py
                --timeout 180)
# Its drawing tools (S2c): the Sketcher's commands in a 3D sketch's edit,
# snapping with the constraints it implies, splines, construction, undo.
fc_add_gui_test(GuiSketch3DTools_tests_run sketch3d-tools.py
                --timeout 180)
# Its constraints from the selection (S2d): the Sketcher's constraint
# commands, the dimension labels and their in-view values, Delete.
fc_add_gui_test(GuiSketch3DConstraints_tests_run sketch3d-constraints.py
                --timeout 180)
# The Surface workbench's Sew command (docs/Surface.md, U0): on the tool bar,
# from selected faces or whole shapes, its gap readout, one undo step.
fc_add_gui_test(GuiSurfaceSew_tests_run surface-sew.py
                --timeout 180)
# Its Blend Curve task panel (U0, upstream's): both edges shown, a value set
# in it recomputed, an edge picked, Cancel and OK.
fc_add_gui_test(GuiSurfaceBlendCurve_tests_run surface-blend-curve.py
                --timeout 180)
# Its Network command and task panel (U1): a whole 3D sketch sorted, the
# families separated and corrected, curves and supports picked, edge
# conditions set and read out, Cancel and OK.
fc_add_gui_test(GuiSurfaceNetwork_tests_run surface-network.py
                --timeout 180)
# And from a browser's connection (sec 8): the command op runs it, the
# panel is mirrored and worked -- separate, a continuity, a tolerance, OK
# refused and taken, Cancel -- with no dialog at any point.
fc_add_gui_test(GuiServeSurfaceNetwork_tests_run serve-surface-network.py
                --timeout 240)
# Its cutting commands and the Trim panel (U2): Extend edges, Split, Trim,
# Untrim from the selection; the sides kept picked in the view and toggled,
# OK and Cancel; a selection they cannot use said without a dialog.
fc_add_gui_test(GuiSurfaceTrim_tests_run surface-trim.py
                --timeout 180)
# Extend edges on an edge inside its face's surface (a Filling's): refused
# before anything is made, the reason on the status bar and in the report
# view; a surface's own boundary still extended (register 743).
fc_add_gui_test(GuiSurfaceExtendEdgesTrimmed_tests_run surface-extend-edges-trimmed.py
                --timeout 120)
# And from a browser's connection: the four on the allowlist, the three
# without a panel saying an unusable selection without a dialog, Trim's
# panel mirrored and cancelled.
fc_add_gui_test(GuiServeSurfaceTrim_tests_run serve-surface-trim.py
                --timeout 180)
# A number typed into a panel in a browser is read by the program's own field
# (register 1736)
fc_add_gui_test(GuiServeFieldsTyped_tests_run serve-fields-typed.py
                --timeout 240)
# The same in a page of Chrome: what the field says is shown there; skips without
# a built viewer, PUPPETEER_PATH and CHROME
fc_add_gui_test(GuiServeFieldsTypedBrowser_tests_run serve-fields-typed-browser.py
                --timeout 400)
# And a sheet's cells there, by the number setting (register 1730); skips as that
fc_add_gui_test(GuiServeSheetTypedBrowser_tests_run serve-sheet-typed-browser.py
                --timeout 400)
# And the older panels, Sections, Filling and GeomFillSurface: made from a
# browser's connection, OK refused without a dialog, Cancel.
fc_add_gui_test(GuiServeSurfacePanels_tests_run serve-surface-panels.py
                --timeout 240)
# Its U3 commands: Blend surface, Two-rail sweep and Pipeshell from the
# selection, as one undo step each; a selection they cannot use said without
# a dialog.
fc_add_gui_test(GuiSurfaceSweeps_tests_run surface-sweeps.py
                --timeout 180)
# And their task panels: a blend's conditions, a sweep's sections and
# stations, a pipe's mode, OK and Cancel, no dialog.
fc_add_gui_test(GuiSurfaceToolPanels_tests_run surface-tool-panels.py
                --timeout 180)
# Its Edge continuity command (U4): a crease, a fillet's tangent edge, two
# faces picked; a selection it cannot use said without a dialog.
fc_add_gui_test(GuiSurfaceContinuity_tests_run surface-continuity.py
                --timeout 180)
# Its curve tools (U5): isocurves, a curve on a surface, an intersection,
# curves joined and an edge extended from the selection, one undo step each;
# a selection they cannot use said without a dialog.
fc_add_gui_test(GuiSurfaceCurves_tests_run surface-curves.py
                --timeout 180)
# Its edge conditions in the view (sec 8): an arrow on each outer boundary of
# a network or a blend, a click stepping the continuity, a drag or a typed
# value the weight, the menu the continuity.
fc_add_gui_test(GuiSurfaceEdgeMarkers_tests_run surface-edge-markers.py
                --timeout 180)
# The same for Sections and GeomFillSurface, whose own panels do not show
# their conditions: a box of them in each dialog, and their arrows.
fc_add_gui_test(GuiSurfaceFillMarkers_tests_run surface-fill-markers.py
                --timeout 180)
# Its features in a PartDesign Body, as a sketch is: the commands put what
# they make into the active body, and nowhere else.
fc_add_gui_test(GuiSurfaceInBody_tests_run surface-in-body.py
                --timeout 180)
# A surface group in a body: an aux group holding Surface features that,
# while active, brings the Surface tool bar into PartDesign; editing a
# Surface feature brings it too, until the edit ends.
fc_add_gui_test(GuiSurfaceGroup_tests_run surface-group.py
                --timeout 180)
# Sheet metal's rule as the first child of the solid body holding the sheet
# (docs/SheetMetal.md sec 4.6), and the lone sheet solid given one.
fc_add_gui_test(GuiSheetMetalTree_tests_run sheet-metal-tree.py
                --timeout 120)
# Sheet metal's commands, its Part Design submenu and its tool bar
# (docs/SheetMetal.md sec 8.1).
fc_add_gui_test(GuiSheetMetalCommands_tests_run sheet-metal-commands.py
                --timeout 240)
# Flatten only toggles visibility: no undo step, and Undo after it undoes the
# last real step (docs/SheetMetal.md sec 12; register 738).
fc_add_gui_test(GuiSheetMetalFlattenUndo_tests_run sheet-metal-flatten-undo.py
                --timeout 120)
# Sheet metal's commands from a browser's connection: on the allowlist, and
# no dialog for what they cannot use (docs/SheetMetal.md sec 8.2).
fc_add_gui_test(GuiServeSheetMetal_tests_run serve-sheet-metal.py
                --timeout 180)
# Sheet metal's task panels: their values, the edge picks, OK and Cancel
# (docs/SheetMetal.md sec 5.1, 8.1).
fc_add_gui_test(GuiSheetMetalPanels_tests_run sheet-metal-panels.py
                --timeout 120)
# A flange whose edge is gone and only the other half of the edge it came
# of is left: its panel takes that one, marked as related and not the same
# element, and takes none where two are related (register 1048).
fc_add_gui_test(GuiSheetMetalRelatedEdge_tests_run sheet-metal-related-edge.py
                --timeout 200)
# Sheet metal's rule panel: its card, the values the card gives and the ones
# set by hand, reset, OK and Cancel (docs/SheetMetal.md sec 4.6, 8.1).
fc_add_gui_test(GuiSheetMetalRulePanel_tests_run sheet-metal-rule-panel.py
                --timeout 120)
# Sheet metal's Convert: its command on a part in no body, its panel's three
# lists, Side, and the flat (docs/SheetMetal.md sec 5.3).
fc_add_gui_test(GuiSheetMetalConvert_tests_run sheet-metal-convert.py
                --timeout 180)
# Geometry picked for a Surface feature is taken as a sketch takes external
# geometry: through SubShapeBinder::import, outside the feature's body by a
# binder in it -- by its commands and every panel.
fc_add_gui_test(GuiSurfaceImport_tests_run surface-import.py
                --timeout 180)
# PartDesign Thicken's command and panel: the selected face made a solid,
# the panel's fields the feature's, a face outside the body bound in, Remove,
# OK and Cancel.
fc_add_gui_test(GuiPDThicken_tests_run pd-thicken.py
                --timeout 180)
# A client that drops with a task panel open, whose Cancel throws: the panel
# is closed with the client's view, and the server lives on.
fc_add_gui_test(GuiServeDropInPanel_tests_run serve-drop-in-panel.py
                --timeout 120)
# Its drag and kept planes (S2e): a point and a curve dragged with the
# constraints kept, Keep Plane, Ctrl+press on a kept plane and on a face.
fc_add_gui_test(GuiSketch3DDragPlane_tests_run sketch3d-drag-plane.py
                --timeout 180)
# Its icons: its own, and the Sketcher's tools drawn in its teal while it is in
# edit, back to red on leaving.
fc_add_gui_test(GuiSketch3DIcons_tests_run sketch3d-icons.py
                --timeout 180)
# Its circles and arcs (S3a): from the centre in the working plane, from three
# points in their own plane, on a kept plane; coaxial, a line along an axis.
fc_add_gui_test(GuiSketch3DArcs_tests_run sketch3d-arcs.py
                --timeout 180)
# Its workplanes solved for (S3b): Keep Plane blocked, Horizontal and Vertical
# on a plane, Block freeing a plane, a free plane carrying its geometry,
# symmetric about a plane, the angle of two planes.
fc_add_gui_test(GuiSketch3DWorkplanes_tests_run sketch3d-workplanes.py
                --timeout 180)
# Its curves each in its own colour in the edit, a curve after an arc too.
fc_add_gui_test(GuiSketch3DCurveColours_tests_run sketch3d-curve-colours.py
                --timeout 180)
# Its dimension labels facing the eye from either side, a radius's and an
# angle's too.
fc_add_gui_test(GuiSketch3DLabelFacing_tests_run sketch3d-label-facing.py
                --timeout 180)
# Its corner fillet (S3c): the Sketcher's Fillet on two lines, on their corner
# point and as a tool, its radius typed next, one undo step.
fc_add_gui_test(GuiSketch3DFillet_tests_run sketch3d-fillet.py
                --timeout 180)
# Its spline on a face (S3d): points clicked on a model face, the spline in the
# face's (u, v) through them, following the face.
fc_add_gui_test(GuiSketch3DFaceSpline_tests_run sketch3d-face-spline.py
                --timeout 180)
# Its continuity to model edges (S3e): Tangent of an end and a model edge,
# Smooth (G2) of two ends.
fc_add_gui_test(GuiSketch3DContinuity_tests_run sketch3d-continuity.py
                --timeout 180)
# Its constraints without a value (S2 leftover): icons in the view, a press
# selecting them, Delete; the panel's constraint list; placed again on a turn.
fc_add_gui_test(GuiSketch3DConstraintIcons_tests_run sketch3d-constraint-icons.py
                --timeout 180)
# Its typed values (S2 leftovers): a length or offsets while placing, a
# dimension's kind in its entry, the manipulator's angle after a ring turn.
fc_add_gui_test(GuiSketch3DTypedValues_tests_run sketch3d-typed-values.py
                --timeout 180)
# ... and with a locale that has a decimal comma, which a script can set (1558)
fc_add_gui_test(GuiSketch3DTypedValuesDecimalComma_tests_run
                sketch3d-typed-values-decimal-comma.py
                --timeout 180)
# Its edit from a browser (S4), over a real socket: the edit op, a tool by
# the command op, clicks, a typed length, a drag, its own commands on the
# browser allowlist, resetEdit -- and no 3D view made for any of it.
fc_add_gui_test(GuiServeSketch3DEdit_tests_run serve-sketch3d-edit.py
                --timeout 240)
# And from a real browser: the edit drawn in the page, its constraint icon in
# its two colours (a BLEND texture), a line and a typed length through the
# page's value editor, End edit's shortcut.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiServeSketch3DBrowser_tests_run serve-sketch3d-browser.py
                --timeout 420)

# An edit mode entered from a browser runs in that client's own view
# (docs/ThinClient.md sec 8.9 step 4), end to end over a real socket:
# the `edit` op refused until a camera is stated, the sketch's graph
# moved under the editing root and back, an 'E' input event replayed,
# and a client that drops mid-edit leaving no dangling binding behind.
fc_add_gui_test(GuiServeMirrorEdit_tests_run serve-mirror-edit.py
                --timeout 200)
fc_add_gui_test(GuiServeSharedEdit_tests_run serve-shared-edit.py
                --timeout 240)

# Undo and redo are two control ops on the served document
# (docs/ThinClient.md 8.11 item 2): one session, one undo stack, so a
# client's undo is the desktop's Ctrl+Z -- the room cleared as there,
# every client's own instance cleared too and told, the stacks answered
# by transaction name, and the refusals that keep a modal off a serving
# process's GUI thread.
fc_add_gui_test(GuiServeUndoRedo_tests_run serve-undo-redo.py
                --timeout 180)

# The External and CarbonCopy pick from a browser (docs/ThinClient.md
# 8.11 item 3): the served root's hover and click logic runs in the
# client's own view, ahead of its edit callback, and selects into the
# session's instance where the tool's observer listens -- so a click on
# a box's edge from a browser adds external geometry to the sketch the
# desktop is editing, and a click on another sketch's line carbon-copies
# it into the one the browser is editing.
fc_add_gui_test(GuiServeExternalPick_tests_run serve-external-pick.py
                --timeout 240)

# A sketch tool's on-view parameters reach a client and are typed into
# (docs/ThinClient.md sec 8.7, stage 5): the allowlisted `command` op
# that starts a tool at all, the entry boxes stated with a world anchor,
# and a key frame off the wire typed into the box that has the keys --
# which is the claim the design rests on, the box being the same
# QuantitySpinBox the desktop uses with nothing to paint it on.
fc_add_gui_test(GuiServeOnViewParams_tests_run serve-onview-params.py
                --timeout 200)

# A real browser draws a sketch tool's on-view parameters and types in one.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiServeOnviewBrowser_tests_run
                serve-onview-browser.py
                --timeout 600)

# A pattern's on-view spacing labels over the wire (upstream 6fa9125919 on
# the fork's label): a click replayed through the scene opens the label's
# box, key frames type into it, and Enter sets the pattern.
fc_add_gui_test(GuiServePatternLabels_tests_run serve-pattern-labels.py
                --timeout 200)

# A pattern's instance toggles over the wire (upstream e22e537c4b on the
# fork's marker node): a click replayed through the scene, picked over the
# instance the marker sits in, leaves the instance out and brings it back.
fc_add_gui_test(GuiServePatternMarkers_tests_run serve-pattern-markers.py
                --timeout 200)

# Entry 189: a dress-up's preview, which the edit session hangs beside the
# scene and draws unpickable, is picked by a replayed click through the
# client's mirror -- a missing edge's kept face selects its row, and a base
# edge then replaces the reference.
fc_add_gui_test(GuiServeDressUpPreviewPick_tests_run serve-dressup-preview-pick.py
                --timeout 200)
# docs/OnViewValueEditing.md 9.2 #6: a handle's hint in a client's view is
# pushed to the client after the tool tip's wait, and taken back off it.
fc_add_gui_test(GuiServeHandleHint_tests_run serve-handle-hint.py
                --timeout 240)
# docs/HandsOnQueue.md entry 196, points 2 and 3: an on-view label over the
# model is lit on hover, and a click on it is the label's.
fc_add_gui_test(GuiOnViewLabelOverGeometry_tests_run onview-label-over-geometry.py
                --timeout 200)
# Entry 196, the hands-on of 2026-10-20: a drag of a working edge's handle
# keeps its value beside a missing edge; a selected handle lights on hover.
fc_add_gui_test(GuiFilletDragBesideMissingEdge_tests_run fillet-drag-beside-missing-edge.py
                --timeout 200)
# A handle's drag is measured on its line (or about its axis) as it stood at
# the drag's start: a recompute failing under it, the value written back
# (entry 191) and the turn past the start (entry 170) no longer move what
# the pointer is measured from. A Pad at two recompute speeds, a Revolution.
fc_add_gui_test(GuiDragMeasuresThePointer_tests_run drag-measures-the-pointer.py
                --timeout 500)
# Entry 191: a drag into a radius that fails holds at the last that worked,
# quick or slow -- not back to the drag's start, one failure -- and follows
# the pointer again when it comes back.
fc_add_gui_test(GuiFilletDragHoldsLastWorking_tests_run fillet-drag-holds-last-working.py
                --timeout 300)
# Entry 143 (the stop-sign cursor is a failing drag's signal): a recompute
# failing under a handle's drag writes to the Report view but does not pop it
# -- the pop took room from the 3D view and moved the model under the
# pointer; it comes after the release if the error stands.
fc_add_gui_test(GuiDragKeepsTheView_tests_run drag-keeps-the-view.py
                --timeout 500)

# Entry 202, the hands-on of 2026-10-21: the Group column second, the modes'
# tool tips, group colours (automatic, picked, kept in GroupColors), a double
# click editing a group, a right click on an edge or its preview face opening
# its handle's menu; and a click on a filleted corner's vertex making it a
# setback corner (202 (a), not reproduced on a box corner).
fc_add_gui_test(GuiFilletGroupsAndPreviewMenu_tests_run fillet-groups-and-preview-menu.py
                --timeout 200)

# Fillet edges in groups: joined from the arrow's menu, mirrored, lit together.
fc_add_gui_test(GuiFilletGroupsInView_tests_run
                fillet-groups-in-view.py
                --timeout 180)

fc_add_gui_test(GuiFilletCornerVertexPick_tests_run fillet-corner-vertex-pick.py
                --timeout 200)

# A vertex is picked where a datum's line starts at it or passes in front of
# it within the pick radius: an LCS on a box's vertex in a short view, an
# origin's axes on a box's corner, a datum line in front; the line keeps the
# pick in front of a face or of nothing.
fc_add_gui_test(GuiPickVertexOverDatum_tests_run pick-vertex-over-datum.py
                --timeout 300)

# A datum point on a box's corner: the vertex is picked whichever of the two
# the scene holds first -- the datum made before the box and after it -- in
# both pick modes, and the same with a datum line through the corner. A datum's
# mark ended the pick before the vertex was reached where the datum came first,
# and a datum line ended the choice among the hits. Elsewhere a datum line
# keeps what it had: the edge it crosses behind, the line in front of a face,
# and in front of the edge near the corner.
fc_add_gui_test(GuiPickDatumPointOnCorner_tests_run pick-datum-point-on-corner.py
                --timeout 300)

# Every 3D view of a document holds its objects in the document's order: a
# second view, a split (a clone), a view made after an undo brings an object
# back, and the views a file restores, eagerly and progressively -- three
# documents made interleaved, with objects deleted and made again so that
# the allocator's order cannot match by luck.
fc_add_gui_test(GuiViewsInDocumentOrder_tests_run views-hold-objects-in-document-order.py
                --timeout 300)

# An origin's axis is picked where it is seen dashed through a solid, with
# the origin's planes shown: the pick through a face takes the line nearest
# to the pointer, where it took the first along the view -- the border of
# the plane the axis lies in, which runs beside it and in front of it.
fc_add_gui_test(GuiDatumPickedThroughAFace_tests_run
                datum-picked-through-a-face.py
                --timeout 180)

# The user, 2026-12-03: "Yes support datume point picking too". An origin's
# point and a datum point of Part are picked where they are seen through a
# solid, on their mark -- the pixels they are picked on with the solid
# hidden; a datum point before a datum line, the solid's own vertex before
# both.
fc_add_gui_test(GuiDatumPointPickedThroughAFace_tests_run
                datum-point-picked-through-a-face.py
                --timeout 900)

# Found 2026-12-04: once an object had left a body (deleted, the undo of its
# creation, moved to another body) no datum of that body was picked through a
# face any more -- the render cache took a kept pick path cut short for dead.
fc_add_gui_test(GuiPickThroughFaceAfterRemoval_tests_run
                pick-through-face-after-removal.py
                --timeout 400)

# Found 2026-12-04: an object made after a child had left a body could stay
# out of the 3D view for good -- its view provider at a deleted one's
# address was taken for claimed (Gui::Document's map of claimed view
# providers, keyed by address). And a child brought back by an undo was
# counted twice.
fc_add_gui_test(GuiNewObjectInSceneAfterRemoval_tests_run
                new-object-in-scene-after-removal.py
                --timeout 600)

# Found 2026-12-04: with the picked list on, deleting an object that is in
# it left the list broken and the next read of it crashed -- an erase while
# stepping, on what has been a vector since 2022.
fc_add_gui_test(GuiPickedListAfterDelete_tests_run
                picked-list-after-delete.py
                --timeout 300)

# Found 2027-01-01: with a sketch in edit in two documents, one closed and then the other's
# edit ended or document closed, the program crashed
fc_add_gui_test(GuiCloseBesideAnotherEdit_tests_run close-beside-another-edit.py --timeout 90)

# Found 2026-12-04: a view opened after a PartDesign datum was made did not
# pick it through a face until something changed the datum -- each view kept
# its own paths for that pick, noted only where its own capture walked.
fc_add_gui_test(GuiPickThroughSecondView_tests_run
                pick-through-second-view.py
                --timeout 500)

# Found 2026-12-05: every open and close of a document kept about 16 MiB --
# a closed view's scene root was never destroyed, held by its own render
# cache manager (the pick-through scene root and the paths it keeps).
fc_add_gui_test(GuiClosedViewLetsGoOfItsRoot_tests_run
                close-frees-view-root.py
                --timeout 400)

# Found 2026-12-05: on D3D11 (NVIDIA 610.88) every open and close of a
# document kept about 6 MiB of dedicated GPU memory -- the driver keeps what
# a never-presenting device frees until IDXGIDevice3::Trim(). Windows and
# D3D11 only; SKIP where the driver keeps nothing (the control phase says).
fc_add_gui_test(GuiD3D11TrimAfterViewRelease_tests_run
                d3d11-trim-after-view-release.py
                --timeout 400)
# The copy, always: the row measures the targets the driver keeps, which
# has nothing to do with how the frame reaches the widget, and the counter
# it reads miscounts a sharing session (docs/DeviceAdoption.md sec 17).
set_property(TEST GuiD3D11TrimAfterViewRelease_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0")

# 715, found 2026-12-20: on the Direct3D 11 copy route, a view closed while
# it spun crashed the next frame -- the trim's, or another view's -- which
# landed the spin's last copy in the closed view's freed buffer. Runs on
# every backend that composites through the readback copy (Direct3D 11,
# Metal, Vulkan named; SKIP on plain GL); on macOS only guard malloc proves
# it (the script's docstring). The copy, always: the shared route has no
# CPU buffer to land in.
fc_add_gui_test(GuiCloseViewWithReadbackInFlight_tests_run
                close-view-with-readback-in-flight.py
                --timeout 300)
set_property(TEST GuiCloseViewWithReadbackInFlight_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0")
# And with every copy still on its way when the view closes, each made to take
# 300 ms: a copy left to land outside the paint has its buffer kept until it
# lands, not freed under it, and nothing waits for it (register 800).
fc_add_gui_test(GuiCloseViewWithReadbackInFlight_slow_tests_run
                close-view-with-readback-in-flight.py
                --timeout 400)
set_property(TEST GuiCloseViewWithReadbackInFlight_slow_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0;FC_BGFX_READBACK_LATENCY_MS=300")

# 718, found 2026-12-20: a view closed with a cull-audit readback in flight
# (Render/DebugCullAudit) crashed the next view's frame, which landed the
# audit's image in the closed renderer's freed buffer. Hidden wherever a
# frame lands it first -- the copy route's ring, the Direct3D 11 trim -- so
# the row runs with no composite and no trim, the shared route's case on
# any box (the script's docstring).
fc_add_gui_test(GuiCloseViewWithCullAuditInFlight_tests_run
                close-view-with-cull-audit-in-flight.py
                --timeout 300)
set_property(TEST GuiCloseViewWithCullAuditInFlight_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK=0;FC_BGFX_D3D11_TRIM=0")
# Two views drawn at each tick with the cull audit on each report it once a
# second: one cadence for the process let the first starve the second
# (register 728). No composite, whose trailing frames hide it.
fc_add_gui_test(GuiCullAuditReportsEveryView_tests_run
                cull-audit-reports-every-view.py
                --timeout 180)
set_property(TEST GuiCullAuditReportsEveryView_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK=0")

# The user, 2026-12-03: "Yes datum point through solid". A datum point of
# PartDesign inside its body's solid is seen through it and picked through
# its face, hidden or in a hidden body it is neither; a datum line, plane or
# coordinate system of PartDesign is not (INFO).
fc_add_gui_test(GuiPDDatumPointThroughASolid_tests_run
                pd-datum-point-through-a-solid.py
                --timeout 400)

# The user, 2026-12-04: PartDesign's datum lines, planes and coordinate
# systems follow the point through solids, "gate that with a setting", "the
# same origin feature visual style ... dashed outline for obscured parts",
# "default on". The four kinds, the view parameter DatumShowThrough on and
# off and switched in the open document.
fc_add_gui_test(GuiPDDatumsThroughASolid_tests_run
                pd-datums-through-a-solid.py
                --timeout 700)

# Entry 207, the hands-on of 2026-10-21: an object in error is revealed in
# the tree along its object path, not under a row that only groups it.
fc_add_gui_test(GuiTreeRevealObjectPath_tests_run tree-reveal-object-path.py
                --timeout 200)

# An object the tree shows at several places, none nearer to the root: an edit
# and a selection by its name take the first from the top (1336).
fc_add_gui_test(GuiTreeFirstOfEquals_tests_run tree-first-of-equals.py
                --timeout 300)

# Entries 209 and 210, the hands-on of 2026-10-21: automatic colours stand
# apart -- a fillet's edge groups, PartDesign's tag colours, the shapes'.
fc_add_gui_test(GuiFilletGroupColorsApart_tests_run fillet-group-colors-apart.py
                --timeout 200)

# A fillet's edges each have an arrow in the view, with a menu for the edge's
# mode.
fc_add_gui_test(GuiFilletEdgeHandlesInView_tests_run
                fillet-edge-handles-in-view.py
                --timeout 180)

# A red cross where a failed fillet edge's handle would be (entry 180).
fc_add_gui_test(GuiFilletFailedEdgeCross_tests_run
                fillet-failed-edge-cross.py
                --timeout 180)

# A fillet's handles under the mouse: a click and a right click on an arrow.
fc_add_gui_test(GuiFilletHandleClickInView_tests_run
                fillet-handle-click-in-view.py
                --timeout 180)

# Hovering an edge item of a fillet's task panel outlines that edge's fillet
# face.
fc_add_gui_test(GuiFilletHoverOutlinesFace_tests_run
                fillet-hover-outlines-face.py
                --timeout 180)

# A fillet keeps the fillets it can make; a failed edge's faces stay, red.
fc_add_gui_test(GuiFilletPartialInView_tests_run
                fillet-partial-in-view.py
                --timeout 180)

# A point inside a fillet edge has a knob along the edge, and its place is
# typed in the view.
fc_add_gui_test(GuiFilletPointPositionInView_tests_run
                fillet-point-position-in-view.py
                --timeout 180)

# A click on a fillet's edit preview selects the row of the edge it was made
# on.
fc_add_gui_test(GuiFilletPreviewPickSyncsList_tests_run
                fillet-preview-pick-syncs-list.py
                --timeout 180)

# A fillet's default radius is shown beside its active arrow and typed there.
fc_add_gui_test(GuiFilletRadiusTypedInView_tests_run
                fillet-radius-typed-in-view.py
                --timeout 180)

# Every operation in the fillet's edit an undo step of its own.
fc_add_gui_test(GuiFilletUndoStepsInView_tests_run
                fillet-undo-steps-in-view.py
                --timeout 180)

fc_add_gui_test(GuiAutoColorsSpread_tests_run auto-colors-spread.py
                --timeout 200)

# Entries 209 and 211, the hands-on of 2026-10-21: an edit recomputes the
# feature and what it needs only while that waits for the migration
# recompute of an old file's restore.
fc_add_gui_test(GuiEditMigrationRecompute_tests_run edit-migration-recompute.py
                --timeout 200)

# Entry 208, the hands-on of 2026-10-21: a task panel laid over its view
# bands its lists as an overlaid dock does (193's painter).
fc_add_gui_test(GuiOverlayListRowBandsInView_tests_run overlay-list-row-bands-in-view.py
                --timeout 200)

# The reporter, 2026-10-23: a dress-up's edge list sorts by the column whose
# title is clicked; the feature's own order stays what it writes back.
fc_add_gui_test(GuiDressUpListSort_tests_run dressup-list-sort.py
                --timeout 200)

# Ruled 2026-11-11 (docs/SheetMetal.md sec 12): a dress-up's reference found
# again by name when its panel opens is taken where one element answers,
# and shown -- the row marked, the element selected, a line in the panel --
# not taken silently; OK keeps it, Cancel leaves it missing.
fc_add_gui_test(GuiDressUpRefoundEdge_tests_run dressup-refound-edge.py
                --timeout 200)
# Where nothing came of the lost element (register 1048): the one element
# that is only related to it -- the other half of an edge that was split --
# is taken in the panel and marked "related, not the same element"; of
# several such none is taken, the row stays missing and says there are
# several.
fc_add_gui_test(GuiDressUpRelatedEdge_tests_run dressup-related-edge.py
                --timeout 200)
# Two references answered by one element -- both halves of an edge that is
# whole again -- list it once: the second is not left missing over an
# element the panel has (register 1048). A fillet's panel, a flange's.
fc_add_gui_test(GuiPanelWholeTakenOnce_tests_run panel-whole-taken-once.py
                --timeout 200)
# The sketcher's Fix external geometry writes a reference without showing
# which element it took: so only the one that came of the lost geometry;
# of several, or of what is only related, nothing is changed, and it says
# how many references it left (register 1048).
fc_add_gui_test(GuiSketchFixExternalCertain_tests_run sketch-fix-external-certain.py
                --timeout 200)
# And one that was not missing: a reference whose name has become another
# element's in a recompute, the element it was on still there (the guard of
# docs/TopoNamingEnhance.md sec 9.12). The panel takes that element, shown
# the same way.
fc_add_gui_test(GuiDressUpMovedReference_tests_run dressup-moved-reference.py
                --timeout 200)
# And the other PartDesign panels that look a lost reference up by name: a
# pad's face, a draft's plane, a pipe's spine. A list takes every element
# that answers, one that holds a single element only where one does.
fc_add_gui_test(GuiPdRefoundReferences_tests_run pd-refound-references.py
                --timeout 300)
# What a panel guessed when it opened keeps the feature in error until OK,
# through a change in the panel, a recompute by the workers and a save; OK
# clears it, Cancel puts the reference back; a recompute never guesses.
fc_add_gui_test(GuiPdGuessOnEdit_tests_run pd-guess-on-edit.py
                --timeout 300)

# Entry 214, a crash on stage28: a group typed into a fillet's Group cell
# filled the list anew inside Qt's commit of it, the row deleted under the
# commit (heap corruption). The edge's row is changed in place now.
fc_add_gui_test(GuiDressUpTypedGroupKeepsRow_tests_run dressup-typed-group-keeps-row.py
                --timeout 200)

# The reporter, 2026-10-23: PartDesign task panels narrow with their dock
# (buttons, check boxes, spin and combo boxes at a few letters' minimum), and
# a dress-up's element column stays put while the others scroll sideways.
fc_add_gui_test(GuiPdPanelWidthsStickyColumn_tests_run pd-panel-widths-sticky-column.py
                --timeout 200)
# Register 936: a pattern's direction fields were squeezed to nothing on a
# 1080 screen and nothing scrolled; every PartDesign panel in low windows.
fc_add_gui_test(GuiPdPanelLowWindow_tests_run pd-panel-low-window.py
                --timeout 900)

# Entry 213, the reporter 2026-10-23: a dress-up handle made active (a click
# on it) selects its edge, as a click on the edge's row does.
fc_add_gui_test(GuiDressUpHandleSelectsEdge_tests_run dressup-handle-selects-edge.py
                --timeout 200)

# Entry 220, the reporter 2026-10-23: a group box (a bare frame) in an
# overlaid task panel is as see-through as the panel, not the theme's ground.
fc_add_gui_test(GuiOverlayPanelGroupBoxSeeThrough_tests_run overlay-panel-groupbox-see-through.py
                --timeout 200)

# register 1493: a view deleted while a thread makes its drawing, a section's cut above all, and the
# other ways one leaves its document meanwhile; it ended the program. Undone it is drawn again
fc_add_gui_test(GuiTdViewDeletedWhileMade_tests_run td-view-deleted-while-made.py --timeout 420)

# Entry 216: a projection group with Auto Distribution lays its views out,
# and follows its X/Y spacing, without a toggle (its views project in
# threads: the GUI's event loop).
fc_add_gui_test(GuiTechDrawProjGroupAutoDistribute_tests_run techdraw-projgroup-auto-distribute.py
                --timeout 200)

# Entry 217: a tree pick of a TechDraw object (sync on) brings its page view
# to the front, opening it if closed; a double click does so whatever the
# sync.
fc_add_gui_test(GuiTechDrawTreePickSwitchesPage_tests_run techdraw-tree-pick-switches-page.py
                --timeout 200)

# Entry 218: a tree hover (preselect) lights a dimension's label and a
# balloon's, not only their lines.
fc_add_gui_test(GuiTechDrawTreeHoverLightsLabel_tests_run techdraw-tree-hover-lights-label.py
                --timeout 200)

# Register 1477: the workbench goes with the active view, TechDraw's with a
# drawing page; the 3D view beside a page has its tools in a small tool bar.
fc_add_gui_test(GuiTechDrawWorkbenchWithItsPage_tests_run techdraw-workbench-with-its-page.py
                --timeout 540)

# Draft View does not take the page it goes on for an object to draw.
fc_add_gui_test(GuiTechDrawDraftViewNotOfThePage_tests_run techdraw-draft-view-not-of-the-page.py
                --timeout 200)

# A tool of the page that needs a pick in the model asks for it there, in place of a
# message box.
fc_add_gui_test(GuiTechDrawPickInTheModel_tests_run techdraw-pick-in-the-model.py
                --timeout 280)

# Broken View finds the sketch that marks the break, selected by an edge or in a part.
fc_add_gui_test(GuiTechDrawBrokenViewFindsTheBreak_tests_run techdraw-broken-view-finds-the-break.py
                --timeout 200)

# Entry 219: a double click on a dimension while a projection group is in
# edit ends the group's edit, its change kept, and edits the dimension.
fc_add_gui_test(GuiTechDrawDimensionEditEndsGroupEdit_tests_run techdraw-dimension-edit-ends-group-edit.py
                --timeout 200)

# 2026-11-26: a reference found again by its name alone is not taken in a
# recompute; the edit's panel takes it, says so, Cancel restores it, and
# Reattach puts it on another element -- dimensions, hatches, centre lines.
fc_add_gui_test(GuiTechDrawDimensionReattach_tests_run techdraw-dimension-reattach.py
                --timeout 200)
fc_add_gui_test(GuiTechDrawHatchCenterLineReattach_tests_run techdraw-hatch-centerline-reattach.py
                --timeout 200)
# The hatch panels make the undo steps the other TechDraw edits make (each
# change a step, or one with EditStepEachChange off; a creation one), and
# Cancel leaves nothing of them (register 396).
fc_add_gui_test(GuiTdHatchPanelStepsAndCancel_tests_run td-hatch-panel-steps-and-cancel.py
                --timeout 400)
# A hatch replaced and then cancelled leaves the old hatch on its face, and
# replaced and kept is one step named as any hatch made (registers 476, 478).
fc_add_gui_test(GuiTdHatchReplaceCancelKeepsOld_tests_run td-hatch-replace-cancel-keeps-old.py
                --timeout 300)
# The Geometric Hatch command makes a geometric hatch (register 401), and its
# creation is one step that Cancel leaves nothing of (396).
fc_add_gui_test(GuiTdGeometricHatchCommand_tests_run td-geometric-hatch-command.py
                --timeout 300)
# Reattach with one reference and none selected takes that one, no box;
# with several the box asks which (register 305)
fc_add_gui_test(GuiTdDimensionReattachOneRow_tests_run td-dimension-reattach-one-row.py
                --timeout 200)
# Move view to top / bottom of stack read only the page's views, not its
# template (register 609)
fc_add_gui_test(GuiTdStackOrderTemplate_tests_run td-stack-order-template.py
                --timeout 200)

# Reattach shows that it waits -- blinking, the page's cross, the element
# marked, the hints -- walks the rows selected or all, and Esc ends it
# (register 369).
fc_add_gui_test(GuiTdReattachArmedFeedback_tests_run td-reattach-armed-feedback.py
                --timeout 400)
# Reattach on a dimension gathers its picks into a new set, put on the
# references once it makes the dimension; armed, the view's vertex dots show
# with the frames off (the user, 2026-12-13)
fc_add_gui_test(GuiTdDimensionReattachGatherSet_tests_run td-dimension-reattach-gather-set.py
                --timeout 500)
# A double click on a TechDraw object while another is in edit ends that
# edit and starts its own; a command's task is asked about (register 315)
fc_add_gui_test(GuiTdDoubleClickSwitchesEdit_tests_run td-double-click-switches-edit.py
                --timeout 300)
# A double click on a dimension's lines, arrows and extension lines starts
# its edit, not its label alone (register 322)
fc_add_gui_test(GuiTdDimensionDoubleClickAnywhere_tests_run td-dimension-double-click-anywhere.py
                --timeout 300)

# 2026-12-11, register 358: Cancel of a dimension's edit takes back the
# edit's own drag, and no other's -- another dimension dragged on the page
# meanwhile keeps its place and its undo step
fc_add_gui_test(GuiTdEditCancelKeepsOtherDrag_tests_run td-edit-cancel-keeps-other-drag.py
                --timeout 300)

# 2026-11-26: TechDraw hover sets the preselection (the status bar names what
# is under the mouse), and a dimension's arrow heads have no holes for the
# face under them to take the mouse through.
fc_add_gui_test(GuiTechDrawHoverPreselect_tests_run techdraw-hover-preselect.py
                --timeout 200)

# 2026-11-26: the Part Design Extensions tool bar -- a toggle per tool
# context (Sheet Metal, Surface, PMI) kept across sessions, the design
# generators, 3D sketch beside Create Sketch -- and a PMI annotation on a Body
# with no solid body making the solid body, not a message.
fc_add_gui_test(GuiPartDesignExtensionsToolbar_tests_run pd-extensions-toolbar.py
                --timeout 200)
fc_add_gui_test(GuiPMIBodyWithoutSolidBody_tests_run pmi-body-without-solid-body.py
                --timeout 200)

# A click on a checked toggle takes the tool bars away whatever asks for them, until
# something new asks; an edit asks in its own document only (register 1118).
fc_add_gui_test(GuiToolContextToggleHides_tests_run tool-context-toggle-hides.py
                --timeout 240)

# 2026-12-23: a body's PMI group beside Misc in the tree, not under it, and none of its members
# listed there a second time (973)
fc_add_gui_test(GuiPMIBesideMisc_tests_run pmi-beside-misc.py --timeout 200)

# 2026-11-26: a right click on a toolbar in the custom title bar brings the
# toolbar's own menu (the workbench selector's, or the window's toolbar menu),
# not the area's list; title bar grips and docked toolbars still drag after
# the title bar has been used.
fc_add_gui_test(GuiToolBarTitleBarMenusAndDrags_tests_run toolbar-title-bar-menus-and-drags.py
                --timeout 300)

# Register 384, 2026-12-11: a doc's tooltip -- the property editor's, a
# preference page's -- is wrapped some 70 characters wide, the doc's own line
# breaks read as spaces, in the Dark and the Classic theme.
fc_add_gui_test(GuiTooltipDocsWrapped_tests_run tooltip-docs-wrapped.py
                --timeout 300)

# Register 353, 2026-12-10: the custom title bar holds File, Edit and the
# workbench toolbar, in that order; Classic puts them back where a toolbar
# starts out, on the first row; an older profile gets File and Edit once, and
# a toolbar dragged out stays out across a start.
fc_add_gui_test(GuiTitleBarHoldsFileEditWorkbench_tests_run titlebar-holds-file-edit-workbench.py
                --timeout 400)

# A tool bar's menu buttons have their mark in a strip beside the icon, each of
# them.
fc_add_gui_test(GuiToolbarMenuButtons_tests_run
                toolbar-menu-buttons.py
                --timeout 180)

# A button of the Edit tool bar that has no menu (Refresh, Share document) is
# as wide as any plain button; Undo and Redo keep the width of a menu button.
fc_add_gui_test(GuiEditToolbarPlainWidth_tests_run
                edit-toolbar-plain-width.py
                --timeout 180)

# Entry 215: every change in a chamfer's panel an undo step of its own, as
# the fillet's (entry 136); Cancel takes the edit back.
fc_add_gui_test(GuiChamferUndoSteps_tests_run chamfer-undo-steps.py
                --timeout 200)

# A chamfer whose first face on record is lost is cured by the user's OK, and
# by nothing less.
fc_add_gui_test(GuiChamferLostFirstFaceRetaken_tests_run
                chamfer-lost-first-face-retaken.py
                --timeout 180)

# A chamfer's values shown and typed in the view, its edges' modes from the
# menu.
fc_add_gui_test(GuiChamferValuesInView_tests_run
                chamfer-values-in-view.py
                --timeout 180)

# Entries 221, 224: a TechDraw page view shows the spreadsheet's thin
# overlaid scroll bars (General/HidePageScrollBars, off by default, hides
# them, applied at once) and pans either way.
fc_add_gui_test(GuiTechDrawPageOverlayScrollBars_tests_run techdraw-page-overlay-scroll-bars.py
                --timeout 200)

# Entry 222: a spreadsheet's scroll bars laid over the cells, out of the
# overlaid docks' way, thin and fading.
fc_add_gui_test(GuiSpreadsheetScrollBarsBesideOverlay_tests_run spreadsheet-scroll-bars-beside-overlay.py
                --timeout 200)

# Entry 225: every list in an overlaid panel takes the thin overlaid scroll
# bars, a task panel's made later too, and gives them back when the panel
# leaves overlay mode; the tree's hide option, on, keeps them off it.
fc_add_gui_test(GuiOverlayDockAutoScrollBars_tests_run overlay-dock-auto-scroll-bars.py
                --timeout 200)

# The element colours' panel lets go of what it put on top as it closes, not as it is
# deleted: the line that printed ended the program where the console is overlaid
# (register 1212)
fc_add_gui_test(GuiElementColoursPanelGoes_tests_run element-colours-panel-goes.py
                --timeout 120)
# A closed task panel is out of the main window before anything in it is deleted: what
# goes through the window's widgets then never meets one half gone (register 1236)
fc_add_gui_test(GuiClosedPanelOutOfTheWindow_tests_run closed-panel-out-of-the-window.py
                --timeout 200)
# And has ended its work by then: put back, recomputed and shown again as it closes,
# not as it is deleted (register 1236 b)
fc_add_gui_test(GuiClosedPanelWorkDone_tests_run closed-panel-work-done.py --timeout 200)
# A closed task panel takes away no selection gate set after it was closed (registers 1213,
# 1236 c)
fc_add_gui_test(GuiClosedPanelLeavesTheGate_tests_run closed-panel-leaves-the-gate.py
                --timeout 200)

# A dock's row of controls never leaves a control out of reach: what does not
# fit goes under an overflow button, docked or as an overlay (363).
fc_add_gui_test(GuiControlRowOverflow_tests_run control-row-overflow.py
                --timeout 300)
# ... and what is under that button can be read in every theme: Dark drew its
# white texts on the system's light ground.
fc_add_gui_test(GuiControlRowPopupInEachTheme_tests_run control-row-popup-in-each-theme.py
                --timeout 240)
# ... and so can the popups of the material picker and the sheet's colour picker.
fc_add_gui_test(GuiPickerPopupsInEachTheme_tests_run picker-popups-in-each-theme.py
                --timeout 240)
# A popup of a panel laid over the view stays open, and keeps its look, when the
# keyboard comes to the panel and the panel changes its own (register 1129)
fc_add_gui_test(GuiOverlayKeepsPopups_tests_run overlay-keeps-popups.py
                --timeout 240)

# Entry 226: a dress-up group's automatic colour by its id alone; an edge
# typed into an existing group takes that group's colour.
fc_add_gui_test(GuiDressUpGroupColorsKept_tests_run dressup-group-colors-kept.py
                --timeout 200)

# With a missing reference's row selected, a pick of an unused base edge takes
# its place.
fc_add_gui_test(GuiDressupReplaceMissingEdge_tests_run
                dressup-replace-missing-edge.py
                --timeout 180)

# Entry 228: each fine undo step of a fillet's or chamfer's panel is named
# for what it did.
fc_add_gui_test(GuiPdUndoStepNames_tests_run pd-undo-step-names.py
                --timeout 200)

# OK of a PartDesign panel is a step of its own holding the recompute it
# makes, not left empty by the edit's end before it; with nothing to make
# again it is no step.
fc_add_gui_test(GuiPdOkStep_tests_run pd-ok-step.py
                --timeout 200)

# Leaving a PartDesign feature's edit by a bare resetEdit (Esc in a view, a
# served client leaving it) keeps the change and shows it: preview-on-edit
# paused the feature's recompute, and only the panel's OK made it again.
fc_add_gui_test(GuiPdLeaveEditRecompute_tests_run pd-leave-edit-recompute.py
                --timeout 200)

# A PartDesign feature's edit preview is the edit session's: the tinted
# tool hangs in the session's editing root and each session view swaps
# the feature for its base in its own visibility table. No Visibility is
# written, and a Link's occurrence of the feature keeps it, with no tool.
fc_add_gui_test(GuiPdPreviewPerView_tests_run pd-preview-per-view.py
                --timeout 300)

# The same on a served document: a client with a view is told the swap,
# one without is told nothing, the tool is published with the session's
# overlay and not in the shared scene -- with a desktop window in the
# session, and for a document that has none.
fc_add_gui_test(GuiServePdPreview_tests_run serve-pd-preview.py
                --timeout 240)

# A shape diff shown on a served document is in the scene its clients are
# sent, and so is its being taken away -- which changes no property and
# was not published: a client went on drawing it.
fc_add_gui_test(GuiServeShapeDiff_tests_run serve-shape-diff.py
                --timeout 240)

# An object's last change is an editing task: the mode ViewProvider::
# ValueDiff, the two states a node of the edit session and not of the
# document's scene, the task's panel with the slider -- on the desktop,
# for a served client by its `edit` op and the mirrored panel, and in a
# real browser, which skips where there is no viewer or no browser.
fc_add_gui_test(GuiShapeDiffEdit_tests_run shape-diff-edit.py
                --timeout 240)
fc_add_gui_test(GuiServeShapeDiffEdit_tests_run serve-shape-diff-edit.py
                --timeout 240)
fc_add_gui_test(GuiServeShapeDiffBrowser_tests_run serve-shape-diff-browser.py
                --timeout 600)

# A datum behind a solid's face is picked through it from a browser, as on
# the desktop: the host's selection and the browser's own, each click
# claimed for both -- through the face, the solid hidden, the pick radius,
# a solid's vertex before a datum point, DatumShowThrough off, a linked
# copy, a feature taken out of the body. Skips where there is no viewer,
# no node or no browser.
fc_add_gui_test(GuiServeDatumPickThroughBrowser_tests_run
                serve-datum-pick-through-browser.py --timeout 900)

# The transaction log read by a served client (Gui/SceneLog.cpp): the rows
# a page at a time, the ops of one, a value, the cue that there are more;
# refused to a client that may only look; a row's change shown as the edit
# it is, by the `edit` op with the row named. And the page's own panel of
# it in a real browser, which skips where there is no viewer or no browser.
fc_add_gui_test(GuiServeLog_tests_run serve-log.py
                --timeout 240)
fc_add_gui_test(GuiServeLogBrowser_tests_run serve-log-browser.py
                --timeout 600)
# What the panel does with what it lists (docs/TransactionLogJournal.md sec 32.22):
# rows taken back, versions, branches, each asked of the host by an editor,
# a viewer and the host; and the same from the page in a real browser.
fc_add_gui_test(GuiServeLogActs_tests_run serve-log-acts.py
                --timeout 300)
fc_add_gui_test(GuiServeLogActsBrowser_tests_run serve-log-acts-browser.py
                --timeout 600)
# A copy larger than one message of the socket carries, sent from the page
# in pieces (docs/TransactionLogJournal.md sec 32.36): the progress it says, and
# the host's copy byte for byte.
fc_add_gui_test(GuiServeRequestBrowser_tests_run serve-request-browser.py
                --timeout 600)
# The folder the pieces are written to does not outlive the upload, and one
# another process left a day ago is removed (Gui/SceneRequests.cpp,
# piecesDir()): through the control ops from the host's Python, no browser.
fc_add_gui_test(GuiServeUploadPiecesFolder_tests_run serve-upload-pieces-folder.py
                --timeout 240)
# A file a browser uploads for a panel is kept where it lasts, by content, the
# folder under a cap that refuses aloud (Gui/SceneWidgets.cpp, keepUpload):
# through the control ops, no browser.
fc_add_gui_test(GuiServeUploadKept_tests_run serve-upload-kept.py
                --timeout 240)
# A request sent to a document that keeps no log goes with the document and at
# the quit, its file too, and is never listed under another document of the
# same name (Gui/SceneRequests.cpp): through the control ops, no browser.
fc_add_gui_test(GuiServeRequestClosedDocument_tests_run serve-request-closed-document.py
                --timeout 240)
# What is kept in the file (sec 32.27): values a recompute wrote kept, and
# let go, by an editor, the host and one who writes the branch.
fc_add_gui_test(GuiServeLogKept_tests_run serve-log-kept.py
                --timeout 240)

# The preference PerViewEdit: an edit runs in the one view it is started
# in. The other 3D windows of the document do not join -- they keep the
# document as it is, and answer "not in edit" -- and with it off every
# window joins, as before.
fc_add_gui_test(GuiEditPerView_tests_run edit-per-view.py
                --timeout 300)

# An edit goes on when its object is claimed by a parent: a sketch in a Body
# taken into edit while the file loads, which the load claims at its end; a
# sketch in edit put in a Part, in two views, PerViewEdit on and off; and the
# object in edit removed, which is queued while the edit goes on (573)
fc_add_gui_test(GuiEditSurvivesAClaim_tests_run edit-survives-a-claim.py
                --timeout 300)

# Two documents in edit at once (docs/HandsOnQueue.md entry 232): each
# has its panel, each edit's step is its document's own, and Cancel in one
# takes back nothing of the other's.
fc_add_gui_test(GuiEditTwoDocuments_tests_run edit-two-documents.py
                --timeout 180)

# Two PartDesign edits in one document, one per view, with PerViewEdit
# (entry 232): each change a step of its own, Cancel takes back the edit's
# own steps and asks about a change another view made over them since.
fc_add_gui_test(GuiPdEditTwoViews_tests_run pd-edit-two-views.py
                --timeout 240)

# Each change in an edit's panel an undo step of its own with
# View/EditStepEachChange, PerViewEdit off: a pad, a pattern, a TechDraw
# dimension; undone one at a time with the dialog open.
fc_add_gui_test(GuiEditStepEachChange_tests_run edit-step-each-change.py
                --timeout 240)

# Each view's undo (entry 227, docs/MultiViewEdit.md sec 12.9): a 3D view in
# edit lists the edit's steps, another 3D view all but those, a TechDraw
# page its own and those made in no view; a page or sheet opened again its
# steps from before.
fc_add_gui_test(GuiPerViewUndo_tests_run per-view-undo.py --timeout 300)

# A drawing and the model it draws, each in edit in a view of its own, their
# changes interleaved with recomputes, undo and redo from either view.
fc_add_gui_test(GuiTdModelInterleave_tests_run td-model-interleave.py
                --timeout 300)

# An undo puts a drawing back as it was: a part view, a dimension on it, a
# section and a detail of the section, all right after undo and redo with
# nothing left to recompute, and after an undo made while they project.
fc_add_gui_test(GuiTdUndoStoredProjection_tests_run td-undo-stored-projection.py
                --timeout 200)
fc_add_gui_test(GuiTdStoredHatch_tests_run td-stored-hatch.py
                --timeout 200)
# Hatches are black by default; a stored old green is made black once per
# profile as TechDraw loads (register 564). The run starts from a user.cfg
# storing the old greens (GT_SEED_CFG).
fc_add_gui_test(GuiTdHatchBlack_tests_run td-hatch-black.py
                --timeout 180)
set_property(TEST GuiTdHatchBlack_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/td-hatch-black.user.cfg")
fc_add_gui_test(GuiEditGroupUndo_tests_run edit-group-undo.py
                --timeout 200)
fc_add_gui_test(GuiUndoInTheWay_tests_run undo-in-the-way.py
                --timeout 200)
fc_add_gui_test(GuiServeUndoConsent_tests_run serve-undo-consent.py
                --timeout 300)
# The desktop's half: its undo refused for a served user's step asks him
# from the dialog, and is told how it went
fc_add_gui_test(GuiServeUndoDesktopAsk_tests_run serve-undo-desktop-ask.py
                --timeout 300)
# Two PartDesign edits at once, one per view, with the edit preview on and
# off: each edit's end makes its own feature and leaves the other's
fc_add_gui_test(GuiPdTwoEditsPreview_tests_run pd-two-edits-preview.py
                --timeout 300)
# Two served users editing one PartDesign body through their own panels
# (docs/TaskPanelPerView.md M5), with the edit preview on and off: both
# ways are to work (serve_pd_multi_user.py)
fc_add_gui_test(GuiServePdMultiUserPreview_tests_run serve-pd-multi-user-preview.py
                --timeout 400)
fc_add_gui_test(GuiServePdMultiUserNoPreview_tests_run serve-pd-multi-user-no-preview.py
                --timeout 400)
# A served user's own panel shows its pictures, though its page is one the
# desktop does not show (docs/TaskPanelPerView.md sec 13.5)
fc_add_gui_test(GuiServePanelPicture_tests_run serve-panel-picture.py --timeout 300)
# The browser half of the two users' own panels: two Chrome pages, each
# taking Edit from the host's menu and working in its own panel; skips
# without a built viewer, PUPPETEER_PATH and CHROME
fc_add_gui_test(GuiServePanelTwoUsersBrowser_tests_run serve-panel-two-users-browser.py
                --timeout 500)
# A command that waits for a pick or a key in the program's own window is
# refused to a browser, whichever way it asks (register 926)
fc_add_gui_test(GuiServeOwnWindowCommands_tests_run serve-own-window-commands.py
                --timeout 300)
# A web page shown by the program loses the keyboard to a dialog, or is closed
# with it (register 1719); skips without Qt WebEngine
fc_add_gui_test(GuiWebPageLosesFocus_tests_run web-page-loses-focus.py
                --timeout 300)
# What the About window says of the kernel the program runs on (register 1713)
fc_add_gui_test(GuiAboutSaysTheKernel_tests_run about-says-the-kernel.py
                --timeout 120)
# The browser half: the undo list's page (web/src/undolist.tsx); skips
# without a built viewer, PUPPETEER_PATH and CHROME
fc_add_gui_test(GuiServeUndoBrowser_tests_run serve-undo-browser.py
                --timeout 600)

# The host's half of a served Animation, by a synthetic client: the clip, its
# tracks, looks and sequences, and the clock.
fc_add_gui_test(GuiServeAnimation_tests_run serve-animation.py
                --timeout 600)

# A browser plays a served document's Animation by itself.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiServeAnimationBrowser_tests_run
                serve-animation-browser.py
                --timeout 600)

# A browser plays by itself an Animation that rebuilds a shape and hides one.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiServeAnimationSequenceBrowser_tests_run
                serve-animation-sequence-browser.py
                --timeout 600)

# A real browser enters a server-side edit mode, works in it, and leaves.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiServeEditBrowser_tests_run
                serve-edit-browser.py
                --timeout 600)

# The surface analysis matcaps in a browser (docs/Surface.md sec 7, U4).
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiServeMatcapBrowser_tests_run
                serve-matcap-browser.py
                --timeout 600)

# No lamp at the eye in a browser's Realistic, as on the desktop, and one in Classic
# (register 1729). Needs the same and skips without.
fc_add_gui_test(GuiServeEyeLampBrowser_tests_run
                serve-eye-lamp-browser.py
                --timeout 600)

# One real browser paints another's selection, and stops when it leaves.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiServePeerSelectionBrowser_tests_run
                serve-peer-selection-browser.py
                --timeout 600)

# A real browser draws the desktop's tool bars and runs a sketch tool from one.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiServeToolbarBrowser_tests_run
                serve-toolbar-browser.py
                --timeout 600)

# register 948: a tool bar's icon that comes late, or whose answer was lost, is
# on its button all the same. The same needs, and skips without.
fc_add_gui_test(GuiServeToolbarSlowIconsBrowser_tests_run
                serve-toolbar-slow-icons-browser.py
                --timeout 320)

# A view in a tab closed of itself, not through its tab: the tab goes with
# it, and nothing reads the view that is gone (a segmentation fault).
fc_add_gui_test(GuiViewCloseDirect_tests_run view-close-direct.py --timeout 180)

# A closed view does not stay the active view with no document.
fc_add_gui_test(GuiViewCloseActiveDetached_tests_run
                view-close-active-detached.py
                --timeout 180)

# Two sketches in edit in one document, one per view (entry 232, the
# Sketcher round): Cancel of one takes back its own steps only.
fc_add_gui_test(GuiSketchEditTwoViews_tests_run sketch-edit-two-views.py
                --timeout 240)

# A Cancel refused for writes outside any step names each by what it
# changed, the property as the property editor shows it (register 445).
fc_add_gui_test(GuiUndoInTheWayNamesAWrite_tests_run undo-in-the-way-names-a-write.py
                --timeout 180)

# TechDraw edits one per page, beside a 3D view's (entry 232, the TechDraw
# round): Cancel of one takes back its own steps only.
fc_add_gui_test(GuiTdEditTwoPages_tests_run td-edit-two-pages.py
                --timeout 300)

# A TechDraw view in a recompute made by a worker (docs/WorkerProcess.md sec
# 39).
fc_add_gui_test(GuiTdRecomputeByWorker_tests_run
                td-recompute-by-worker.py
                --timeout 180)

# A section line as long after a stored projection is put back -- by a
# worker, an undo, an open -- as after its base view is projected
# (docs/TechDrawStoredGeometry.md sec 9).
fc_add_gui_test(GuiTdSectionLineAfterPutIn_tests_run
                td-section-line-after-put-in.py
                --timeout 300)

# A message shown right after a recompute stays on the status bar: the
# progress bar's teardown, a grace period after the sequence, takes away only
# its own message (register 747).
fc_add_gui_test(GuiProgressBarKeepsOthersMessage_tests_run
                progress-bar-keeps-others-message.py
                --timeout 120)

# A drawing made inline on the GUI thread lets its progress bar pump paints
# and timers; what they read is the GUI thread's, not the making's worker
# scope (ParameterWorkerScope::Paused, docs/WorkerProcess.md sec 102): no paint is
# refused under the rig's FC_PARAM_WORKER_STRICT, the threaded route alike.
fc_add_gui_test(GuiTdInlineMakingPumpsNoScope_tests_run
                td-inline-making-pumps-no-scope.py
                --timeout 600)
# A view whose making fails on its thread ends as one whose recompute
# failed: touched and in error, what is made from it due -- the same
# threaded, inline, opened from a file and put in from a worker
# (docs/TechDrawErrors.md 3.5).
fc_add_gui_test(GuiTdFailedViewEndsFailed_tests_run
                td-failed-view-ends-failed.py
                --timeout 300)
# ... and what is above the view ends as an inline failure leaves it: the
# same touched set, however the thread and the recompute ran
# (docs/TechDrawErrors.md 3.5, "What is above the view").
fc_add_gui_test(GuiTdLateFailureEndsAsInline_tests_run
                td-late-failure-ends-as-inline.py
                --timeout 600)
# ... and the migration prompt's recompute says it in one error box, as
# inline, once the makings it left running are in ("The error box").
fc_add_gui_test(GuiTdLateFailureOneErrorBox_tests_run
                td-late-failure-one-error-box.py
                --timeout 600)

# A line format on a projected edge follows the edge, found again by its
# geometry; one whose edge is gone is inactive and said, never applied to
# the edge that has its number now (docs/TechDrawErrors.md 4).
fc_add_gui_test(GuiTdEdgeFormatsFollowTheirEdges_tests_run
                td-edge-formats-follow-their-edges.py
                --timeout 400)
# An older file's format that never had an edge of the drawing (its number
# past the view's edges, or a cosmetic edge's) is stale: inactive, in the
# log, not on the view; one a model change takes the edge from still warns,
# with its reason (docs/TechDrawErrors.md 4, "Stale and lost").
fc_add_gui_test(GuiTdStaleFormatsAreNotLost_tests_run
                td-stale-formats-are-not-lost.py
                --timeout 300)
# An older file's formats on a view that had nothing drawn when it was
# opened are placed by their numbers at its first drawing, marked, and said
# once (docs/TechDrawErrors.md 4, "Placed by number").
fc_add_gui_test(GuiTdFormatsPlacedByNumber_tests_run
                td-formats-placed-by-number.py
                --timeout 400)
# A dimension kept on its edge by the number alone on such a view, its
# saved geometry on no edge, is in error and marked (KeptByNumber)
# (docs/TechDrawErrors.md 4, "Kept by number").
fc_add_gui_test(GuiTdDimensionKeptByNumber_tests_run
                td-dimension-kept-by-number.py
                --timeout 400)
# Where the edge at that number is not the one it was made on, the dimension
# is in error and not measured, drawn without a number, until the plane is
# put back or the edge re-picked; a save does not cure it, and it holds up
# nothing else (docs/TechDrawErrors.md 4, "Kept by number").
fc_add_gui_test(GuiTdDimensionKeptByNumberMismatch_tests_run
                td-dimension-kept-by-number-mismatch.py
                --timeout 600)
# A dimension whose reference is missing is not guessed at a recompute; its edit
# guesses, draws it measured from the guess in red, OK accepts it, Cancel puts
# back the state before the edit (register 449).
fc_add_gui_test(GuiTdFallbackMeasuredInEdit_tests_run
                td-dimension-fallback-measured-in-edit.py
                --timeout 600)
# A dimension in error keeps its last good drawing, in the error colour, and
# stays selectable, draggable and editable; with nothing to draw it from, a
# "?"; saved and opened the same; repointed, valid and drawn as ever in one
# recompute (docs/TechDrawErrors.md 4, 304).
fc_add_gui_test(GuiTdDimensionErrorDrawnRed_tests_run
                td-dimension-error-drawn-red.py
                --timeout 300)
# An edit of a template's text by its click handle is an undo step of its
# own, "Edit template text"; none for a cancel or an unchanged text; an
# open step takes the write and stays open (331).
fc_add_gui_test(GuiTdTemplateTextEditUndoStep_tests_run
                td-template-text-edit-undo-step.py
                --timeout 300)

# A page's title fields are those of its template and no more, when it is given
# another file or the page another template (register 1303).
fc_add_gui_test(GuiTdTitleFieldsOfTheTemplate_tests_run
                td-title-fields-of-the-template.py
                --timeout 200)

# The texts of the title block take a click with the frames on or off; only
# the underline goes with the frames, and nothing of it is in what is
# printed or exported (register 1303).
fc_add_gui_test(GuiTdTitleTextAlwaysClickable_tests_run
                td-title-text-always-clickable.py
                --timeout 300)

# A section's dimensions in an older file keep their elements through the
# migration recompute when the section's first making ends inside it: the
# recompute measures them against that drawing (register 297).
fc_add_gui_test(GuiTdMigrationSectionDimsMeasuredFirst_tests_run
                td-migration-section-dims-measured-first.py
                --timeout 900)

# The page draws what the data says on every route: each valid dimension's
# label its value, the balloon drawn; a worker's result put in, not dropped;
# References2D set from Python redraws; an undo and a redo leave one step;
# nothing saved for the repaint (312)
fc_add_gui_test(GuiTDDrawingFollowsTheData_tests_run
                td-drawing-follows-the-data.py
                --timeout 900)

# A reference kept by a positional name is never left on another element:
# where a change renumbered the view (measured, also for a file opened and
# recomputed at once), only the geometry or a name that follows its element
# says which is its own (docs/TechDrawErrors.md 5).
fc_add_gui_test(GuiTdPositionalNamesRenumbering_tests_run
                td-positional-names-renumbering.py
                --timeout 900)

# A linked pair changed in one step undoes together however the step was
# opened, and a step is listed in the document of the view its input went
# to, not in the active one (docs/MultiViewEdit.md sec 12.2 rules 2, 4).
fc_add_gui_test(GuiXdocUndoPair_tests_run xdoc-undo-pair.py
                --timeout 180)

# A step an input's handling left open is closed at the end of its group
# unless held: persist, a task dialog, a mouse button down; a console
# line's is a script's (docs/MultiViewEdit.md sec 12.2 rules 1, 5).
fc_add_gui_test(GuiUndoGroupByInput_tests_run undo-group-by-input.py
                --timeout 180)

# An edit started after the main window is activated again, or with
# another document's view the active one, is bound to the 3D view: the
# split-view container (Gui::ViewArea) was handed out as the active view
# in both cases, and setEdit found no viewer in it.
fc_add_gui_test(GuiEditAfterReactivation_tests_run edit-after-reactivation.py
                --timeout 180)

# The same on a served document: a session that is one view's is told to
# that view's client only, the desktop window stays out of a client's, and
# no other connection can end it or replace it.
fc_add_gui_test(GuiServePerViewEdit_tests_run serve-per-view-edit.py
                --timeout 300)

# TempoVis inside an edit hides and shows in the views of that edit, by
# entries of their visibility tables, and writes no Visibility: a sketch
# on a pad, its dependents hidden and its support shown in the window of
# the edit only.
fc_add_gui_test(GuiTempoVisPerView_tests_run tempovis-per-view.py
                --timeout 300)

# The same on a served document: a client in the session is told the
# table, a client with no view nothing.
fc_add_gui_test(GuiServeTempoVis_tests_run serve-tempovis.py
                --timeout 240)

# Editing a PartDesign feature that is not the tip shows it in the tip's
# place in the views of the edit only: no Visibility is written, and a
# Link to the body keeps the tip.
fc_add_gui_test(GuiPdEditShownPerView_tests_run pd-edit-shown-per-view.py
                --timeout 300)

# The edit's menu and its button (entries 171 and 173).
fc_add_gui_test(GuiPdEditMenuInView_tests_run
                pd-edit-menu-in-view.py
                --timeout 180)

# A handle in the view for a sketch based feature's Tolerance (1260)
fc_add_gui_test(GuiPdToleranceHandle_tests_run pd-tolerance-handle.py --timeout 300)
# ... and its menu's join type (1318)
fc_add_gui_test(GuiPdToleranceJoinType_tests_run pd-tolerance-join-type.py --timeout 300)
# ... and the handle of the holes' Inner tolerance
fc_add_gui_test(GuiPdInnerToleranceHandle_tests_run pd-inner-tolerance-handle.py --timeout 300)

# An older file's Inner tolerance set again in the panel, to the number it has (1325)
fc_add_gui_test(GuiPdInnerToleranceOlderFile_tests_run pd-inner-tolerance-older-file.py --timeout 180)

# A drag that fails below zero of a value that never turns its feature is held (1260)
fc_add_gui_test(GuiFailedDragHeldBelowZero_tests_run
                failed-drag-held-below-zero.py
                --timeout 180)

# Register 340: the step label in the view's top row -- a plain drag snaps to
# the step, the fine snap modifier to a tenth; typed, pinned, followed zoom;
# a handle's own step greyed; the coarse settings gone from the edit's menu.
fc_add_gui_test(GuiOnViewStepLabel_tests_run
                on-view-step-label.py
                --timeout 400)

# Enter closes a value's box in the view, the wheel over it steps the value as a
# drag of its handle does, in one undo step (1110).
fc_add_gui_test(GuiOnViewBoxClosesAndWheels_tests_run
                on-view-box-closes-and-wheels.py
                --timeout 300)

# The origin a PartDesign box's edit shows is highlighted under the pointer
# whether or not the Origin group is visible (docs/HandsOnQueue.md entry 239,
# the reporter 2026-10-28:
fc_add_gui_test(GuiPdEditOriginHighlight_tests_run
                pd-edit-origin-highlight.py
                --timeout 180)

# The origin a PartDesign panel shows for picking (Revolution's axes, a
# primitive's planes) is an entry of the edit's views, on the body being
# edited: no Visibility is written, and a Link to the body shows none.
fc_add_gui_test(GuiPdOriginInEdit_tests_run pd-origin-in-edit.py
                --timeout 240)

# A TechDraw view gets its view provider with the line standard preference
# out of range: the preference page stored -1 in it, and every view of a
# part then threw out of its view provider's constructor.
fc_add_gui_test(GuiTechDrawLineStandardOutOfRange_tests_run
                techdraw-line-standard-out-of-range.py --timeout 180)

# The TechDraw annotation preference page and its line style boxes.
fc_add_gui_test(GuiTechdrawLineStylePrefs_tests_run
                techdraw-line-style-prefs.py
                --timeout 180)

# A TechDraw page switched to the backend's page layer and back while it is
# open: on a session whose backend is not OpenGL the switch crashed in the
# page's paint, and switching off left the view on a GL viewport.
fc_add_gui_test(GuiTechDrawPageBackendSwitch_tests_run
                techdraw-page-backend-switch.py --timeout 180)

# A TechDraw page drawn by the backend is drawn once: the Qt items of what
# the backend's layer holds are not painted over it, and the layer shows
# what only they used to -- frames, labels, what is selected.
fc_add_gui_test(GuiTechDrawPageBackendSingleDraw_tests_run
                techdraw-page-backend-single-draw.py --timeout 240)
# The same from a profile with an overlay at the bottom and the tree and
# property views enabled as docks (register 403): with that combination no
# whole-scene update comes with a selection to hide a change the page's
# layer missed. The main window lays its docks out when it is built, so the
# run starts from a user.cfg that has them (GT_SEED_CFG, both launchers).
fc_add_gui_test(GuiTechDrawPageBackendSingleDrawDocksAndBottomOverlay_tests_run
                techdraw-page-backend-single-draw.py --timeout 240)
set_property(TEST GuiTechDrawPageBackendSingleDrawDocksAndBottomOverlay_tests_run APPEND
             PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/techdraw-page-docks-and-bottom-overlay.user.cfg")

# register 431: Change Line Attributes and Extend/Shorten Line on a centre
# line and a cosmetic line each make one undo step, and one undo restores
fc_add_gui_test(GuiTdLineCommandsMakeAnUndoStep_tests_run td-line-commands-make-an-undo-step.py
                --timeout 240)

# register 461: Shorten Line shortens and Extend Line extends, on a centre
# line and on a cosmetic line
fc_add_gui_test(GuiTdShortenShortensACentreLine_tests_run td-shorten-shortens-a-centre-line.py
                --timeout 240)

# register 462: Restore Invisible Lines makes one undo step per button, and
# one undo hides the lines again
fc_add_gui_test(GuiTdRestoreLinesMakesAnUndoStep_tests_run td-restore-lines-makes-an-undo-step.py
                --timeout 240)

# register 466: Shorten Line stops before a centre line or a cosmetic line
# would have no length, and says so
fc_add_gui_test(GuiTdShortenStopsBeforeZeroLength_tests_run td-shorten-stops-before-zero-length.py
                --timeout 300)

# register 467: Extend Line and Shorten Line on a centre line through two
# points work the same with Flip set
fc_add_gui_test(GuiTdFlippedCentreLineExtends_tests_run td-flipped-centre-line-extends.py
                --timeout 240)

# register 511: a new spreadsheet view shows the sheet's cells as far as they
# are used
fc_add_gui_test(GuiTdSpreadsheetViewTakesUsedRange_tests_run
                td-spreadsheet-view-takes-used-range.py --timeout 180)

# register 512: a new projection group is one undo step, and an unchanged OK
# makes none
fc_add_gui_test(GuiTdProjectionGroupUndoSteps_tests_run td-projection-group-undo-steps.py
                --timeout 240)

# register 516: a face's svg hatch leaves its holes empty
fc_add_gui_test(GuiTdHatchLeavesHolesEmpty_tests_run td-hatch-leaves-holes-empty.py
                --timeout 180)

# The page renderer shows every change of selection: a second element of a
# view already selected, one of two taken away, cleared, moved to another
# view (only those two fed again), from the tree and by a click; by default
# and from the docks-and-bottom-overlay profile above (register 403).
fc_add_gui_test(GuiTdVgSelectionRefeeds_tests_run td-vg-selection-refeeds.py
                --timeout 300)
# register 416: a selected vertex stays lit when its view recomputes, Qt and the page renderer
fc_add_gui_test(GuiTdSelectedVertexKeepsHighlight_tests_run td-selected-vertex-keeps-highlight.py
                --timeout 240)
fc_add_gui_test(GuiTdVgSelectionRefeedsDocksAndBottomOverlay_tests_run
                td-vg-selection-refeeds.py --timeout 300)
set_property(TEST GuiTdVgSelectionRefeedsDocksAndBottomOverlay_tests_run APPEND PROPERTY
             ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/techdraw-page-docks-and-bottom-overlay.user.cfg")
# register 761 (b): with the page renderer on, Qt does not go through the
# items of the views the renderer draws (the page's vgItemsListed), at fit,
# after a pan and a zoom; with PageRendererVgVerify it goes through them all.
fc_add_gui_test(GuiTdVgQtSkipsCovered_tests_run td-vg-qt-skips-covered.py
                --timeout 300)

# A click on a TechDraw section line is not a move, and a move is by what
# the line moved: every release recomputed the section, and at any scale
# but 1:1 each time took it further from the centroid.
fc_add_gui_test(GuiTechDrawSectionLineClick_tests_run
                techdraw-section-line-click.py --timeout 180)

# A TechDraw colour a document stored with no opacity -- every colour of an
# older document -- is drawn: dimensions, balloons and hatches restored
# from one were on the page fully transparent.
fc_add_gui_test(GuiTechDrawColourWithoutOpacity_tests_run
                techdraw-colour-without-opacity.py --timeout 180)

# A TechDraw colour written after a page's view is gone does not end the
# session.
fc_add_gui_test(GuiTechdrawColourAfterPageViewClosed_tests_run
                techdraw-colour-after-page-view-closed.py
                --timeout 180)

# A TechDraw page makes its items when it is first shown, printed or
# exported, not at the load: the load of a document made every page's
# dimensions and hatches for pages nobody had asked for.
fc_add_gui_test(GuiTechDrawPageItemsWhenNeeded_tests_run
                techdraw-page-items-when-needed.py --timeout 180)

# The other side of the same change: an export of a page nothing has shown
# writes the whole drawing, not the template alone. Python's exports bring the
# view up first; TechDraw_Print's printing, which does not, is not driven here
# (its PDF export is, by GuiTechdrawPrintPages, techdraw-print-pages.py).
fc_add_gui_test(GuiTechDrawNeverShownPageExports_tests_run
                techdraw-never-shown-page-exports.py --timeout 180)

# A browser's right click (docs/ThinClient.md sec 8.11b): the desktop's 3D
# view context menu built for what the ray hits, its entries judged for the
# connection, an edit entry entered in the client's view with no 3D view
# opened -- a PartDesign Body's menu included, whose building asks for one.
fc_add_gui_test(GuiServeContextMenu_tests_run serve-context-menu.py
                --timeout 200)

# The expression editor on a live desktop (docs/ExpressionEditor.md): its
# tool bar shown only while an editor is the active view, the split that
# does not evict the spreadsheet being edited, folding from the margin,
# Apply/Diff/Revert/Refresh/Unbind driven as commands, and the one
# question for deleted blocks.
fc_add_gui_test(GuiExpressionEditor_tests_run expression-editor.py
                --timeout 180)

# A served document's scene follows claims made while it is served
# (Gui::Document::signalToggleInSceneGraph): a box put into an offset
# App::Part is picked through the part and not also at the top level, and
# taken back out it is picked at the top level and not in the part.
fc_add_gui_test(GuiServeClaimChildren_tests_run serve-claim-children.py
                --timeout 180)

# The line mid-point auto-constraint (upstream 64054d13c4, 280452bcc8):
# a point dropped within 5% of a line's length from its middle is
# constrained Symmetric about the line's two ends rather than merely
# PointOnObject. Driven over the wire because the suggestion is only
# made for PRESELECTED geometry, and synthetic Qt mouse events
# preselect nothing.
fc_add_gui_test(GuiSketchMidpointAutoConstraint_tests_run
                sketch-midpoint-autoconstraint.py
                --timeout 200)

# A sketch tool's click lands where the client pointed (ThinClient 8.3):
# a click in empty space is placed by projecting the pixel onto the
# sketch plane, and that projection used to apply the aspect ratio twice
# in a mirror, putting every off-centre x aspect times too far out. Exact
# at the middle of the canvas, which is where every other probe clicks.
fc_add_gui_test(GuiServeSketchClickPlacement_tests_run
                serve-sketch-click-placement.py
                --timeout 180)

# The tangent auto-constraint search (upstream ed45e20768, b71a54d9cc):
# tangency is sought before alignment and suppresses it, and the search
# speaks GeoIds rather than indices into getCompleteGeometry(), which
# appends external geometry in reverse.
fc_add_gui_test(GuiSketchTangentAutoConstraint_tests_run
                sketch-tangent-autoconstraint.py
                --timeout 200)

# The line-extension auto-constraint hint and its snap (group C). A click
# past a segment's END, where nothing is drawn, picks up a PointOnObject
# to that segment and is placed exactly on its prolongation; nothing else
# in the search can speak out there. Over the wire because the fork's
# visibility gate asks the edit session's viewer for its viewport region
# rather than the active window's GL widget (ThinClient 8.3), so only a
# mirror exercises the code that had to be rewritten.
fc_add_gui_test(GuiSketchLineExtensionAutoConstraint_tests_run
                sketch-line-extension-autoconstraint.py
                --timeout 240)

# Hovering an axis locks one coordinate and leaves the other to the grid
# (upstream 72d021108f, 9f2b0f910b). The object step used to treat an axis
# as a full snap and return before the grid ever ran, so the free
# coordinate stayed wherever the pointer was.
fc_add_gui_test(GuiSketchAxisGridSnap_tests_run
                sketch-axis-grid-snap.py
                --timeout 180)

# Construction mode belongs to the sketch (upstream 9a1020929e): it was
# one global, so turning it on in one sketch made the next line drawn in
# any other sketch construction geometry too.
fc_add_gui_test(GuiSketchConstructionMode_tests_run
                sketch-construction-mode.py
                --timeout 240)

# The sketch tool's mode is a command, not a hardcoded key: M was the raw
# Coin constant SoKeyboardEvent::M inside each handler's registerPressedKey,
# so it could not be rebound, put on a tool bar, or sent by a client.
fc_add_gui_test(GuiSketchNextToolMode_tests_run
                sketch-next-tool-mode.py
                --timeout 240)

# The origin is drawn as an outline while a drawing tool is active
# (upstream 16908241f0). Upstream flips a scene node of its own; here the
# origin is point 0 of the marker set every vertex shares, so the marker
# set has to speak per point for as long as the tool is up.
fc_add_gui_test(GuiSketchOriginMarker_tests_run
                sketch-origin-marker.py
                --timeout 240)

# Entering a sketch must not SHOW the datum it is attached to
# (upstream dc2aec50d4, 4b50d72769). The TempoVis snippet in
# ViewProviderSketch::setEdit excludes the support by class name, and
# after the datums port an origin plane is an App::Plane -- so a test
# naming only PartDesign::Plane stopped catching it and the origin came
# up with every sketch. A class rename silently disabling a type test
# leaves nothing behind to notice, which is what this watches.
fc_add_gui_test(GuiSketchSupportVisibility_tests_run
                sketch-support-visibility.py
                --timeout 240)

# A view's own object visibility (View3DInventor ObjectVisibilities,
# PerViewVisibilities): picks, the scene bounding box and the backend
# frame of one view follow its map, the other view never sees it. Bare
# entries are gated by the switch, path entries are not.
fc_add_gui_test(GuiPerViewVisibility_tests_run
                per-view-visibility.py
                --timeout 240)

# A child a Link also shows is still drawn and picked after a reopen: the
# load created its view provider after its Part claimed it: the Part went
# missing from its claimers, so only the Link judged it and switched it
# off (ViewProviderDocumentObject::updateChildren), and the Part built its
# 3D children without it (Document::slotFinishImportObjects).
fc_add_gui_test(GuiReopenClaimedChildPick_tests_run
                reopen-claimed-child-pick.py
                --timeout 240)

# A colour-dialog hide (element colours with the hidden marker) of a
# grandchild: an App::Part's is its content, so a Link to the Part hides it
# too; a Link's own stays in that Link -- picked, bounded AND drawn. The
# capture shares one cache per node between occurrences, so it keeps what
# a hide takes out and the flatten drops the draw per its key. A force show
# ("!show") of a grandchild whose Visibility is off mirrors it. Both
# LinkChildrenDirect modes.
fc_add_gui_test(GuiElementColorHide_tests_run
                element-color-hide.py
                --timeout 240)

# An edit session hides the occurrence it edits (ViewerContext::
# hideEditedObject) in every view of the session, a view opened during
# the edit included, as a transient path entry: picks and the backend
# frame lose it, another occurrence through a Link keeps it, no view's
# map or saved file holds it, and leaving the edit brings it back.
fc_add_gui_test(GuiEditHide_tests_run
                edit-hide.py
                --timeout 240)

# A sketch in edit (mode 3) no longer turns its Visibility off nor moves
# its view provider's children: it hands the editing root its own edit
# node and each view of the session hides the occurrence being edited.
# Red shapes tell the sketch's own drawing from the edit geometry: gone
# in edit, back after; another occurrence through a Link stays, both
# ways round.
fc_add_gui_test(GuiSketchEditHide_tests_run
                sketch-edit-hide.py
                --timeout 240)

# A portrait view draws (backend frame), projects (getPointOnViewport)
# and picks (Coin ray) with ONE projection: Coin's ADJUST_CAMERA widens
# the volume by 1/aspect below unit aspect, and the backend feed skipped
# that. Off-centre cubes in both axes; a landscape view is the control.
fc_add_gui_test(GuiPortraitPickVsDraw_tests_run
                portrait-pick-vs-draw.py
                --timeout 240)

# One view's own visibility table costs no other view its pick culling:
# the per-object bounding box caches are shared by the views, and only
# the switch of an object some view has an entry for may read the
# table. Times a pick through a gap in the other view, before and after.
fc_add_gui_test(GuiPerViewVisibilityPickCull_tests_run
                per-view-visibility-pick-cull.py
                --timeout 240)

# The auto clipping's bounding box pass, which every view runs on every
# render, answers for no view (docs/CoinRetirement.md 5.25): it holds what
# any view shows, and views with DIFFERENT maps share its caches after a
# change instead of each rebuilding the last one's. The exact scene box
# stays per view right after it, picks answer per view and still cull.
fc_add_gui_test(GuiPerViewClipCache_tests_run
                per-view-clip-cache.py
                --timeout 240)

# A structure change resolves again only the visibility entries whose
# resolution went through the object it names (docs/CoinRetirement.md
# 5.26): an unrelated change resolves none; a box moved out of its Part, a
# Link's target losing a child, a relink, a new object an entry waited for
# and a deleted one each resolve theirs, and picks follow.
fc_add_gui_test(GuiPerViewResolveSelective_tests_run
                per-view-resolve-selective.py
                --timeout 240)

# A view's own visibility of an object that others draw (Gui::SeenThrough,
# docs/CoinRetirement.md 5.30): a plain group hidden by a view hides what it
# holds there, a PartDesign solid body the solid whichever feature shows it,
# and a shader bound to the solid body dresses it through that feature.
fc_add_gui_test(GuiPerViewSeenThrough_tests_run
                per-view-seen-through.py
                --timeout 240)

# A user fragment stage names the varyings it reads and no more: Direct3D
# pairs the stages by position, so the renderer hands the compile the stock
# vertex stage's whole list (BGFXRenderer.cpp, completeInputs()). On OpenGL
# this passed before as well; it is a Direct3D regression test.
fc_add_gui_test(GuiUserShaderInputs_tests_run
                user-shader-inputs.py
                --timeout 240)

# A user shader the OpenGL driver refuses ends nothing: FreeCAD's bgfx
# callback lets a USER shader's InvalidShader pass (told by its hash), the
# renderer drops the program, reports "user shader compile failed" with the
# driver's text, and the stock surface stands in. g1pro's MaterialX
# hextiledimage case, which ended the session on every GL (2026-12-05).
fc_add_gui_test(GuiUserShaderRefusedByGlNotFatal_tests_run
                user-shader-refused-by-gl-not-fatal.py
                --timeout 180)

# The same guard with a program that stays refused: textureGradOffset on an
# array sampler, which Mesa does not define under glsl-optimizer's name (on
# llvmpipe, every Linux run under Xvfb). NVIDIA takes it; there only the
# session and the box are claimed.
fc_add_gui_test(GuiUserShaderRefusedNotFatal_tests_run
                user-shader-refused-not-fatal.py
                --timeout 180)

# Released per-view-shown objects (hidden objects no view shows any more,
# kept in the capture for a quick show again) are evicted first when
# memory stands over PerViewShownEvictWatermark, never one a view still
# shows, and come back when shown again. A simulated 1 MB GPU budget.
fc_add_gui_test(GuiPerViewShownEviction_tests_run
                per-view-shown-eviction.py
                --timeout 240)

# A served client's own visibility map (the view.visibility op) steers the
# host's picks for that client alone: hide, show, a path entry, a clear,
# with a second client untouched throughout.
fc_add_gui_test(GuiServeClientVisibility_tests_run
                serve-client-visibility.py
                --timeout 240)

# One browser client hides and shows objects for itself; the other does not.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiServeClientVisibilityBrowser_tests_run
                serve-client-visibility-browser.py
                --timeout 600)

# register 916: a request for a part of the model that breaks on the way is made
# again; given up, the page says so. The same needs, and skips without.
fc_add_gui_test(GuiServeBrokenRequestBrowser_tests_run
                serve-broken-request-browser.py
                --timeout 420)

# Ctrl+A in a focused spreadsheet selects its cells (upstream 4f4e9244e6):
# Ctrl+A is Std_SelectAll's window shortcut, and the table keeps it only by
# claiming it in ShortcutOverride.
fc_add_gui_test(GuiSpreadsheetSelectAll_tests_run
                spreadsheet-select-all.py
                --timeout 180)

# A lone quote typed into a spreadsheet cell and Enter: an empty cell, not a
# crash.
fc_add_gui_test(GuiSpreadsheetLoneQuote_tests_run
                spreadsheet-lone-quote.py
                --timeout 180)

# A text the document holds goes into a command whole, whatever is in it: from
# the features' panels and the tree, then from the other tools (1354)
fc_add_gui_test(GuiTextsWholeInCommands_tests_run texts-whole-in-commands.py --timeout 300)
fc_add_gui_test(GuiTextsWholeInTools_tests_run texts-whole-in-tools.py --timeout 200)

# Merging cells asks first when covered cells hold content (register 781):
# Cancel keeps them, Merge clears them, one Undo brings them back.
fc_add_gui_test(GuiSpreadsheetMergeWarns_tests_run
                spreadsheet-merge-warns.py
                --timeout 180)

# A formula that cannot be read ("=1 +") stays as typed, red, and its tooltip
# says why in plain words -- after a recompute, a redo and a reopening too
# (register 821).
fc_add_gui_test(GuiSpreadsheetUnreadableFormula_tests_run
                spreadsheet-unreadable-formula.py
                --timeout 240)

# Cut and Paste in a sheet moves the cells: references to them follow, a
# stale cut pastes as a copy and clears nothing (register 780).
fc_add_gui_test(GuiSpreadsheetCutPasteMoves_tests_run
                spreadsheet-cut-paste-moves.py
                --timeout 180)

# Removing rows or columns a reference points into is refused, and the box
# names what blocks it; neighbouring rows go in one call (register 787).
fc_add_gui_test(GuiSpreadsheetRemoveReferenced_tests_run
                spreadsheet-remove-referenced.py
                --timeout 180)

# A cell's number keeps every digit through editing and copy/paste
# (register 824).
fc_add_gui_test(GuiSpreadsheetNumbersExact_tests_run
                spreadsheet-numbers-exact.py
                --timeout 180)

# A cell's display unit applies only to a value of that unit, and the
# Properties dialog refuses one of another kind (register 809).
fc_add_gui_test(GuiSpreadsheetDisplayUnitMatches_tests_run
                spreadsheet-display-unit-matches.py
                --timeout 180)
# What cannot be used in a cell's Properties is red in every theme (1225)
fc_add_gui_test(GuiCellDialogReadableInEachTheme_tests_run
                cell-dialog-readable-in-each-theme.py --timeout 180)

# A configuration table set up from the whole table reads its orientation
# from the names, and a refusal says plainly why (register 813).
fc_add_gui_test(GuiSpreadsheetConfWholeTable_tests_run
                spreadsheet-conf-whole-table.py
                --timeout 180)

# Typing into a bound cell says why it is not taken, at the cell and in the
# status bar, without a dialog (register 811).
fc_add_gui_test(GuiSpreadsheetBoundCellSays_tests_run
                spreadsheet-bound-cell-says.py
                --timeout 180)

# Unbind replaces the bound cells with their current values, in one undo
# step (register 812, the user's ruling).
fc_add_gui_test(GuiSpreadsheetUnbindKeepsValues_tests_run
                spreadsheet-unbind-keeps-values.py
                --timeout 180)

# A configuration table's Unsetup keeps the bound row's values, in one undo
# step (register 812).
fc_add_gui_test(GuiSpreadsheetConfUnsetupKeepsValues_tests_run
                spreadsheet-conf-unsetup-keeps-values.py
                --timeout 180)

# An element row's single icon is a button: it drops down the element's
# parts and picks one; the icon follows the part selected last. Replaces the
# retired Type combo.
fc_add_gui_test(GuiSketchElementsIcon_tests_run
                sketch-elements-icon.py
                --timeout 180)

# The elements list's Mode filter: element kinds and geometry types, ticked
# in combination (upstream's list and ElementFilterState parameter).
fc_add_gui_test(GuiSketchElementsFilter_tests_run
                sketch-elements-filter.py
                --timeout 180)

# A sketch element on the hidden visual layer is not drawn, picked, boxed or
# taken by Select All from the view. The fork's draw() ignored layers.
fc_add_gui_test(GuiSketchVisualLayers_tests_run
                sketch-visual-layers.py
                --timeout 180)

# Select All (Ctrl+A) in a sketch edit selects the sketch's elements, or
# what a focused task panel list shows (upstream 3b76d77ed8 and follow-ups);
# it selected the document's objects.
fc_add_gui_test(GuiSketchSelectAll_tests_run
                sketch-select-all.py
                --timeout 180)

# Selecting in a sketch re-edited within one event-loop turn: the first
# edit's elements panel still observes the selection until it is deleted,
# and kept itemMap pointing at the tree items sketchClosed() deleted.
fc_add_gui_test(GuiSketchReEditSelect_tests_run
                sketch-reedit-select.py
                --timeout 120)

# A bulk selection reaches the sketch being edited. Past
# MaxSelectionNotification a paused batch (addSelections) arrives as one
# SetSelection, which the sketch's view provider and both task panels
# ignored: more than a hundred elements selected and none shown as such.
fc_add_gui_test(GuiSketchBulkSelection_tests_run
                sketch-bulk-selection.py
                --timeout 180)

# Gui.Selection.addSelection(obj, [subnames]) adds the list as one batch: an
# observer is told once all are in (one SetSelection from
# MaxSelectionNotification names on), where it was told per name -- 3000
# edges of a sketch in edit took 41 s, against 0.68 s for addSelections().
# The gate's message and the
# selection stack stay as adding them one at a time leaves them.
fc_add_gui_test(GuiSelectionListBatch_tests_run
                selection-list-batch.py
                --timeout 300)

# A batch of selection changes -- a box selection, a click in the tree,
# addSelections() -- leaves the selection history as one change at a time
# does: its end overwrote the newest entry whatever RecordSelection said, so
# Std_SelBack after a box or a second tree click found nothing to go back to.
fc_add_gui_test(GuiSelectionStackAfterBatch_tests_run
                selection-stack-after-batch.py
                --timeout 240)

# The Sketcher's grid display preferences reach the grid. The grid
# extension reads no preference itself and takes its look from setters,
# which upstream calls from ViewProviderSketch's ParameterObserver; this
# fork has none, and the 2023 merge that brought the extension in dropped
# the calls, so the Grid display page wrote values nothing read.
fc_add_gui_test(GuiSketchGridPreferences_tests_run
                sketch-grid-preferences.py
                --timeout 180)
# The grid and its automatic spacing are one switch for every sketch: the setting, the tool
# bar's button and its menu are the same (register 1636)
fc_add_gui_test(GuiSketchGridOneSwitch_tests_run sketch-grid-one-switch.py --timeout 90)

# The grid's default look on a dark and a light background, and what becomes
# of settings stored before it (register 1504, GT_SEED_CFG)
fc_add_gui_test(GuiSketchGridDefaultLook_tests_run sketch-grid-default-look.py --timeout 90)
# Each written out: scripts/gui-test-suite.py reads the rows and their environment here
fc_add_gui_test(GuiSketchGridDefaultLook_own_tests_run sketch-grid-default-look.py --timeout 90)
set_property(TEST GuiSketchGridDefaultLook_own_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_GRID_LOOK=own"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/sketch-grid-look-own.user.cfg")
fc_add_gui_test(GuiSketchGridDefaultLook_old_tests_run sketch-grid-default-look.py --timeout 90)
set_property(TEST GuiSketchGridDefaultLook_old_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_GRID_LOOK=old"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/sketch-grid-look-old.user.cfg")
fc_add_gui_test(GuiSketchGridDefaultLook_pattern_tests_run sketch-grid-default-look.py --timeout 90)
set_property(TEST GuiSketchGridDefaultLook_pattern_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_GRID_LOOK=pattern"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/sketch-grid-look-pattern.user.cfg")
fc_add_gui_test(GuiSketchGridDefaultLook_colour_tests_run sketch-grid-default-look.py --timeout 90)
set_property(TEST GuiSketchGridDefaultLook_colour_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_GRID_LOOK=colour"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/sketch-grid-look-colour.user.cfg")
fc_add_gui_test(GuiSketchGridDefaultLook_again_tests_run sketch-grid-default-look.py --timeout 90)
set_property(TEST GuiSketchGridDefaultLook_again_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_GRID_LOOK=again"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/sketch-grid-look-again.user.cfg")

# Sketch edit mode is sized in device pixels on a scaled screen (upstream
# 418c09899b, 37b4560893): it scaled by logical DPI / 96, which Qt 6 keeps
# near 96 on a 200% screen, so lines, points, markers and labels came out
# half size. QT_SCALE_FACTOR=2 gives the xvfb viewer a ratio of 2.
fc_add_gui_test(GuiSketchHiDpiSizes_tests_run
                sketch-hidpi-sizes.py
                --timeout 180)
set_property(TEST GuiSketchHiDpiSizes_tests_run APPEND PROPERTY
             ENVIRONMENT "QT_SCALE_FACTOR=2")

# A Sketcher dimension's number is drawn at its own size under the bgfx
# renderer (mode 3, the default). The backend scales the glyph quad through
# an autozoom factor the label computes as k / viewport height; k = 7.5 was
# fitted while the capture saw Coin's 100 px default viewport, and once it
# got the real one the number came out nearly seven times too small.
fc_add_gui_test(GuiSketchDatumTextMode3_tests_run
                sketch-datum-text-mode3.py
                --timeout 180)

# ...and its arrowheads are drawn, at a pixel size that holds when the view
# zooms. GL sizes them (and the gap for the number) in pixels every frame;
# the capture baked them at Coin's default view volume, about a hundred
# times too small. The leader vertices now carry screen-space offsets the
# backend resolves against its own camera.
fc_add_gui_test(GuiSketchDatumLeadersMode3_tests_run
                sketch-datum-leaders-mode3.py
                --timeout 180)

# The edit graph is drawn once in mode 3. The backend draws it from the
# editing overlay feed, and Coin's GL pass drew it again over the backend's
# frame -- grid, edges and markers on top of the datums. Measured as the
# viewport against the backend's own pre-composite framebuffer.
fc_add_gui_test(GuiSketchEditSingleDrawMode3_tests_run
                sketch-edit-single-draw-mode3.py
                --timeout 180)

# A sketch's vertices are drawn as their markers in mode 3 -- the 7x7 disk
# GL's glBitmap draws -- not as squares of the draw style's point size.
# The backend was handed SoMarkerSet points as plain points; the markers
# now reach it as bitmaps (Render::MeshData::markers).
fc_add_gui_test(GuiSketchPointMarkersMode3_tests_run
                sketch-point-markers-mode3.py
                --timeout 180)

# A sketch's highlight edits reach the nodes' notification: the point
# coordinates' startEditing() was never finished, and the SelectedCurveSet
# was silenced for good by an enableNotify(false) meant for its sibling.
# Mode 3 reuses a vertex cache while the node id stands; both were hidden
# only by the shared material's own notification in the same pass.
fc_add_gui_test(GuiSketchHighlightNotify_tests_run
                sketch-highlight-notify.py
                --timeout 180)

# A sketch's (pre)selection is drawn by overlays of its own: a hover leaves
# the geometry's materials, coordinates and line set alone, writes only the
# constraint whose highlight changed, and the backend draws the hovered
# edge in the preselection colour.
fc_add_gui_test(GuiSketchHighlightOverlay_tests_run
                sketch-highlight-overlay.py
                --timeout 180)

# In mode 3 the sketch preselection is the view's own highlight overlay,
# drawn over the whole edit graph: a hover writes no edit graph node, and
# the hovered edge wins where a datum label crosses it.
fc_add_gui_test(GuiSketchHighlightView_tests_run
                sketch-highlight-view.py
                --timeout 180)

# A preselected constraint is the view's own highlight in mode 3 too: its
# label or icon shown on top, its coincident points as elements.
fc_add_gui_test(GuiSketchConstraintHighlightView_tests_run
                sketch-constraint-highlight-view.py
                --timeout 180)

# A constraint hovered in a sketch inside a Body: the Body takes the
# sketch's "no path" for the constraint, and its shape keeps its colour.
fc_add_gui_test(GuiSketchConstraintInBodyHighlight_tests_run
                sketch-constraint-in-body-highlight.py
                --timeout 180)

# The number of a dimension picks over the whole of its text: no bowtie
# hole in its pick box, no bounding box that culls it to the line.
fc_add_gui_test(GuiSketchDatumLabelPick_tests_run
                sketch-datum-label-pick.py
                --timeout 240)

# A new sketch's vertex size is the shape point size preference.
fc_add_gui_test(GuiSketchNewPointSize_tests_run
                sketch-new-point-size.py
                --timeout 120)

# A sketch holding only external geometry is not reported empty.
fc_add_gui_test(GuiSketchEmptyMessage_tests_run
                sketch-empty-message.py
                --timeout 120)

# The context menu offers to change a value for one dimension alone.
fc_add_gui_test(GuiSketchContextMenuValue_tests_run
                sketch-context-menu-value.py
                --timeout 150)

# Hovering a constraint driven by an expression shows the expression.
fc_add_gui_test(GuiSketchExpressionToolTip_tests_run
                sketch-expression-tooltip.py
                --timeout 120)

# Sketcher tools stay off, and do not crash, while a sketch is in Transform edit.
fc_add_gui_test(GuiSketchTransformEditTools_tests_run
                sketch-transform-edit-tools.py
                --timeout 120)

# A curve being drawn takes the edge or the construction colour, and a toggle recolours it.
fc_add_gui_test(GuiSketchPreviewConstructionColor_tests_run
                sketch-preview-construction-color.py
                --timeout 120)

# A distance made in edit, however it was made, puts its label at a view-scaled distance.
fc_add_gui_test(GuiSketchDistanceLabelScale_tests_run
                sketch-distance-label-scale.py
                --timeout 120)

# The Dimension tool's preview label is pulled back from the pointer, not put under it.
fc_add_gui_test(GuiSketchDimensionLabelOffset_tests_run
                sketch-dimension-label-offset.py
                --timeout 120)

# The sketch's solver panel is Core's TaskSolverMessages, with its settings menu.
fc_add_gui_test(GuiSketchSolverPanelSettings_tests_run
                sketch-solver-panel-settings.py
                --timeout 120)

# The solver's message has its state's colour in Classic, Light and Dark.
fc_add_gui_test(GuiSolverMessageColours_tests_run
                solver-message-colours.py
                --timeout 240)

# View Selection fits a sketch's edit element; FitSketchOnEdit fits the sketch on entering edit.
fc_add_gui_test(GuiSketchViewFitEdit_tests_run
                sketch-view-fit-edit.py
                --timeout 150)

# View Selection on a single point recentres the view and keeps its zoom.
fc_add_gui_test(GuiViewSelectionPoint_tests_run
                view-selection-point.py
                --timeout 120)

# A sketch's face colour follows the preference under AutoColor, with the fork's default.
fc_add_gui_test(GuiSketchAutoFaceColor_tests_run
                sketch-auto-face-color.py
                --timeout 200)

# A sketch's automatic colours are not mapped onto shapes made from it.
fc_add_gui_test(GuiSketchColorMapAutomatic_tests_run
                sketch-color-map-automatic.py
                --timeout 150)

# A merged constraint icon wider than 32767 pixels wrapped Coin's image size
# negative; the exception left draw() before it enabled the constraints, so
# none showed on entering edit until a hover.
fc_add_gui_test(GuiSketchMergedIconOverflow_tests_run
                sketch-merged-icon-overflow.py
                --timeout 300)

# Icons on one spot pick one constraint each, and a "+N" picks the rest.
fc_add_gui_test(GuiSketchMergedIconLabels_tests_run
                sketch-merged-icon-labels.py
                --timeout 300)

# Constraint icons on one spot are laid out side by side, a "+N" past the
# slots the settings give them.
fc_add_gui_test(GuiSketchIconLayout_tests_run
                sketch-icon-layout.py
                --timeout 300)

# An SoImage is drawn pixel for pixel in mode 3, as glDrawPixels does. The
# backend's textured quad sat wherever the anchor projected, and half a
# pixel off the filter spread each texel over two pixels: a Sketcher
# constraint icon's 2-pixel stroke came out as three pale rows.
fc_add_gui_test(GuiImagePixelsMode3_tests_run
                image-pixels-mode3.py
                --timeout 180)

# A sketch tool's on-view parameters are drawn in mode 3. Their labels are
# SoDatumLabels, whose GLRender stands down while the backend draws the
# edit graph; they reach the backend only through the getImageNode()
# companion, which Gui::EditableDatumLabel never added -- nobody drew them.
fc_add_gui_test(GuiSketchOnViewLabelsMode3_tests_run
                sketch-onview-labels-mode3.py
                --timeout 180)

# Auto-constraints for a DRAG, not only for a drawing tool (upstream
# ec298e9e9a and its follow-ups): hold a dragged point still on top of
# another point and the Coincident that pins it there is written when
# the button comes up. The dwell timer is the discrimination -- sweeping
# through on the way somewhere else proposes nothing.
fc_add_gui_test(GuiSketchDragAutoConstraint_tests_run
                sketch-drag-autoconstraint.py
                --timeout 300)

# An undo with the mouse button still held takes away what the drag holds
# by index; the drag has to be dropped, not carried on (upstream
# 16aff10544). A label drag carried on crashed in moveConstraint().
fc_add_gui_test(GuiSketchUndoDuringDrag_tests_run
                sketch-undo-during-drag.py
                --timeout 300)
# Leaving a sketch's edit, a preselection standing and a toolbar the leaving
# shows taking the pointer's Enter: the overlay drops the preselection into
# an edit whose view had already gone (getEditZDir), a SIGSEGV. A second view
# joined to the edit and closed leaves the first one listening.
fc_add_gui_test(GuiSketchLeaveEditToolbarEnter_tests_run
                sketch-leave-edit-toolbar-enter.py
                --timeout 300)

# What a box selection in a sketch edit leaves behind: construction lines
# still drawn as such (upstream 9bff63e38d), and no context menu from the
# right press that cancels one (39329e547f, e469eb5ccb), and the box drawn
# in the colour of the kind of selection it makes (7b85239093).
fc_add_gui_test(GuiSketchBoxSelection_tests_run
                sketch-box-selection.py
                --timeout 300)
# ... and with each copy of a frame late: the box it reads out of the window is the one
# it waited for (register 1638).
fc_add_gui_test(GuiSketchBoxSelection_copyslow_tests_run
                sketch-box-selection.py
                --timeout 300)
set_property(TEST GuiSketchBoxSelection_copyslow_tests_run APPEND PROPERTY ENVIRONMENT
             "FC_BGFX_READBACK_SHARE=0;FC_BGFX_READBACK_LATENCY_MS=500")

# A box selection under a selection gate takes what the gate allows and
# leaves the rest out quietly, not one refusal message and beep per face or
# edge it turned away (upstream a5bf17b144).
fc_add_gui_test(GuiBoxSelectionGate_tests_run
                box-selection-gate.py
                --timeout 300)

# The status bar's messageChanged announces the main window's action
# messages too, and announcing one leaves the console pane's colour alone.
fc_add_gui_test(GuiStatusMessageSignal_tests_run
                status-message-signal.py
                --timeout 300)

# A sketch edited with the "Editing workbench" preference cleared never
# builds the Sketcher toolbars, so its commands have no action -- and
# Sketcher_Snap's icon swap dereferenced that null from isActive().
fc_add_gui_test(GuiSketchToolbarCommandNoAction_tests_run
                sketch-toolbar-command-no-action.py
                --timeout 200)

# The B-spline knot commands read the selection straight into
# isBsplineKnotOrEndPoint, which dereferenced the null getGeometry()
# answers for the GeoUndef a non-geometry sub-element name leaves behind.
fc_add_gui_test(GuiSketchKnotCommandNonGeometry_tests_run
                sketch-knot-command-nongeometry.py
                --timeout 200)

# The constraint tools tell the hint bar what to pick next, and the
# dimension tool names the constraint its next mode would make -- in the
# order makeAppropriateConstraint walks, and silently when the selection
# leaves it no other mode.
fc_add_gui_test(GuiSketchConstraintHints_tests_run
                sketch-constraint-hints.py
                --timeout 240)

# The PartDesign Gui defects of docs/PartDesignPort.md sec 7, as the user
# meets them: a tree move that reversed the features, the crash closing
# the document after it, a deleted Loft or Pipe leaving its sketches
# hidden, a double click ignoring the user edit mode, a body Transparency
# switching its Tip's colour mapping off, a nearly planar face refused for
# a sketch.
fc_add_gui_test(GuiPartDesignDefects_tests_run
                pd-gui-defects.py
                --timeout 300)

# The small PartDesign fixes of docs/PartDesignPort.md sec 8 only the Gui
# shows: a MultiTransform's new transformation in its own body, a feature
# kept in a body when dragged, a body's own datum lines as references, the
# Sprocket panel under a translation, the shaft wizard's constraint combo.
fc_add_gui_test(GuiPartDesignPortFixes_tests_run
                pd-port-fixes.py
                --timeout 300)

# The PartDesign candidates of docs/PartDesignPort.md sec 8 taken
# 2026-10-01: Placement in the context menu, the checked active body, the
# binder watcher and outline, the Tip of a body shown with nothing
# visible, several table references deleted at once, New Sketch's
# attacher, the Pad direction rows, no legacy workflow prompt.
fc_add_gui_test(GuiPartDesignPortCandidates_tests_run
                pd-port-candidates.py
                --timeout 300)

# A PartDesign box's handles follow the box when it is attached in its own edit
# (docs/HandsOnQueue.md entry 236, the reporter 2026-10-28:
fc_add_gui_test(GuiPdBoxHandlesFollowAttachment_tests_run
                pd-box-handles-follow-attachment.py
                --timeout 180)

# A PartDesign value's label stands at its active handle's foot (entry 241).
fc_add_gui_test(GuiPdLabelAtHandleFoot_tests_run
                pd-label-at-handle-foot.py
                --timeout 180)

# A PartDesign primitive's values show beside their handles, one at a time, on
# a see-through ground (docs/HandsOnQueue.md entry 240, the reporter
# 2026-10-28:
fc_add_gui_test(GuiPdPrimitiveLabelsAtHandle_tests_run
                pd-primitive-labels-at-handle.py
                --timeout 180)

# The other PartDesign features' values shown and typed in the view (entry
# 170).
fc_add_gui_test(GuiPdValuesInView_tests_run
                pd-values-in-view.py
                --timeout 300)

# A PartDesign pick button blinks "Selecting" while it waits, and a second
# press ends it: the guard for its blinking moved into Gui::WidgetBlinker
# (register 369, TechDraw's Reattach blinking the same).
fc_add_gui_test(GuiPdPickButtonBlinks_tests_run
                pd-pick-button-blinks.py
                --timeout 180)

# Esc ends a PartDesign pick button's selecting, the panel and the edit
# going on; a second Esc is a plain one (register 369).
fc_add_gui_test(GuiPdPickEscEndsSelecting_tests_run
                pd-pick-esc-ends-selecting.py
                --timeout 300)

# A right or middle click in a view ends a pick's waiting, as Esc does; a
# drag with either keeps it: TechDraw's Reattach on the page, a PartDesign
# dress-up's Add in the 3D view; a right click in the tree as ever (468)
fc_add_gui_test(GuiPickClickEndsSelecting_tests_run
                pick-click-ends-selecting.py
                --timeout 300)

# The other PartDesign pick buttons -- the dress-up "Toggle mode" checkbox,
# the Draft's plane and pull direction, the ShapeBinder's -- blink while
# they wait and Esc ends them (register 369).
fc_add_gui_test(GuiPdPickBlinkMore_tests_run
                pd-pick-blink-more.py
                --timeout 400)

# A pattern's or a Mirrored's "Select reference..." blinks while it waits,
# and Esc ends it, the list's own Esc first (register 369).
fc_add_gui_test(GuiPdPickComboReference_tests_run
                pd-pick-combo-reference.py
                --timeout 400)

# A dimension's drawing follows its constraint under the bgfx renderer: the
# label's companion shapes feed the capture, and nothing told it they had
# changed, so a changed value kept its old number at the old place.
fc_add_gui_test(GuiSketchDatumFollowsMode3_tests_run
                sketch-datum-follows-mode3.py
                --timeout 200)

# A sketch arc's length has a label (upstream 646b4381f9), and an arc's
# length and angle labels drag to the cursor, past the arc's centre too
# (f3e1e6cec0, 7bcaa766de), the angle's end lines reaching back to the arc
# (df867a25b2).
fc_add_gui_test(GuiSketchArcLabels_tests_run
                sketch-arc-labels.py
                --timeout 240)

# A line angle's end lines reach the lines it measures: a single line's
# horizontal reference through its middle, and a line pair continued out
# to, or joined to, the label's arc (upstream 827781ab3f, dca00ec80e).
fc_add_gui_test(GuiSketchLineAngleLabels_tests_run
                sketch-line-angle-labels.py
                --timeout 200)

# Upstream's Sketcher preselection tests (SketcherTests/TestConstraintPreselectionGui.py)
# on the fork's own hover pick. Under the default renderer the number of a
# dimension could not be picked: its pick box was never sized for the view.
fc_add_gui_test(GuiSketchPreselectionUpstream_tests_run
                sketch-preselection-upstream.py
                --timeout 400)

# A double click on an edge selects its wire, external edges included
# (upstream 6db820a580, a9bff78974, 0b1187b2cd); one on the sketch in edit
# aligns the view instead of leaving and re-entering (321a782eff).
fc_add_gui_test(GuiSketchDoubleClick_tests_run
                sketch-double-click.py
                --timeout 200)

# A press soon after a click but elsewhere starts its drag: a double click is
# near the first press too, not only soon after it (QStyleHints'
# mouseDoubleClickDistance). Under a 1400 ms interval every drag begun within
# it of the last click did nothing (an Intel Mac's session).
fc_add_gui_test(GuiNavigationDoubleClickDistance_tests_run
                navigation-double-click-distance.py
                --timeout 200)

# A pick reaches as far under the hand on every screen: View/PickRadius is in
# points, and a view multiplies it by its screen's ratio (register 1339).
fc_add_gui_test(GuiPickReachInPoints_tests_run pick-reach-in-points.py
                --timeout 300)
fc_add_gui_test(GuiPickReachInPoints_2x_tests_run pick-reach-in-points.py
                --timeout 300)
set_property(TEST GuiPickReachInPoints_2x_tests_run APPEND PROPERTY
             ENVIRONMENT "QT_SCALE_FACTOR=2")
# A 3D sketch's points no farther than its lines, from a client whose canvas
# has two pixels to the CSS pixel
fc_add_gui_test(GuiServeSketch3DReach_tests_run serve-sketch3d-reach.py
                --timeout 240)
# How far a press may move and be a click, in the two gesture styles
fc_add_gui_test(GuiNavigationPressOrMove_tests_run navigation-press-or-move.py
                --timeout 200)
fc_add_gui_test(GuiNavigationPressOrMove_2x_tests_run navigation-press-or-move.py
                --timeout 200)
set_property(TEST GuiNavigationPressOrMove_2x_tests_run APPEND PROPERTY
             ENVIRONMENT "QT_SCALE_FACTOR=2")
# Draft's edit, which has a pick radius of its own
fc_add_gui_test(GuiDraftEditReach_tests_run draft-edit-reach.py
                --timeout 200)
fc_add_gui_test(GuiDraftEditReach_2x_tests_run draft-edit-reach.py
                --timeout 200)
set_property(TEST GuiDraftEditReach_2x_tests_run APPEND PROPERTY
             ENVIRONMENT "QT_SCALE_FACTOR=2")

# Cancelling a sketch edit reverts it, by undo while the history reaches
# back, else from a copy taken on entry; Esc keeps the edit (upstream
# 189d86ee53, facca5c426).
fc_add_gui_test(GuiSketchCancelEdit_tests_run
                sketch-cancel-edit.py
                --timeout 240)

# A sketch drag cancelled with Escape: the view shows the point or curve
# back where it is (the drag had drawn its temporary solve), it preselects
# there, and the next drag moves it (ViewProviderSketch::cancelDragMove).
fc_add_gui_test(GuiSketchEscDragRedraws_tests_run
                sketch-esc-drag-redraws.py
                --timeout 240)

# Under the navigation cube, the highlight agrees with the click: on a face
# or button nothing in the scene is preselected, since a press there goes to
# the cube (register 693).
fc_add_gui_test(GuiNaviCubePreselectAgrees_tests_run
                navicube-preselect-agrees.py
                --timeout 240)

# A drag that began in the scene keeps its release over the navigation cube:
# a box selection or an orbit let go on a face does not turn the view
# (register 693).
fc_add_gui_test(GuiNaviCubeReleaseFromScene_tests_run
                navicube-release-from-scene.py
                --timeout 240)

# After a drag aborted in the 3D view (a sketch constraint label's), every
# navigation style works as before: its next pan, rotate, selection and menu
# are as from a clean state (docs/DragAbort.md sec 3,
# NavigationStyle::letGoOfUnheldButtons).
fc_add_gui_test(GuiDragAbortNavigation_tests_run
                drag-abort-navigation.py --timeout 900)

# A TechDraw page in the Blender style decides its menu at the right button's
# release: a chord begun with the right button pans, where xcb, which asks for
# the menu at the press, opened it (register 323).
fc_add_gui_test(GuiTdPageBlenderMenuAtRelease_tests_run
                td-page-blender-menu-at-release.py --timeout 300)

# An edit entered from the tree takes the keyboard, so Escape right away
# leaves it (upstream 22a98d81f0); a click with a tool active keeps the
# tool's cursor (a1487106ab).
fc_add_gui_test(GuiSketchFocusCursor_tests_run
                sketch-focus-cursor.py
                --timeout 200)

# A sketch's edge and vertex colours follow the preferences and stay out
# of the file; a file from before keeps colours set by hand (upstream
# 8def94e6f8, e260cf5c8a, 97e7b9d1f2).
fc_add_gui_test(GuiSketchAutoColor_tests_run
                sketch-auto-color.py
                --timeout 200)

# A selected arc grabbed by its centre drags by its centre, not its rim, and
# a conic grabbed by its edge moves by the cursor's move instead of jumping
# its centre to the cursor (upstream 2cd45b07f7).
fc_add_gui_test(GuiSketchDragArcConic_tests_run
                sketch-drag-arc-conic.py
                --timeout 240)

# A reopen builds each shape's visual once, and resolving the per-view
# entries it brings back builds none: a path entry's getDetailPath faulted
# the blob-held shape in (and rebuilt its visual) inside the pass, and the
# load's drain built every blob-held shape twice (docs/CoinRetirement.md
# 5.27).
fc_add_gui_test(GuiReopenVisualBuilds_tests_run
                reopen-visual-builds.py
                --timeout 240)

# A document opened hidden by code -- CAM's tool-bit shapes, from a
# temporary copy -- is not asked about its migration; one opened with a
# view still is (SandboxPanelMirror.test_cam_op_panel sat in the question).
fc_add_gui_test(GuiMigrationPromptHidden_tests_run
                migration-prompt-hidden.py
                --timeout 120)

# What a user has by the names commands and workbenches had in an older version:
# toolbars, shortcuts, macros, the workbench to start in (register 1227) ...
fc_add_gui_test(GuiOldCommandNames_tests_run old-command-names.py --timeout 240)
set_property(TEST GuiOldCommandNames_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/old-command-names.user.cfg")
# ... and a workbench to start in that is away today is not forgotten
fc_add_gui_test(GuiStartWorkbenchAway_tests_run old-command-names.py --timeout 120)
set_property(TEST GuiStartWorkbenchAway_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_AWAY=1" "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/start-workbench-away.user.cfg")
# ... and a shortcut stored for a command that is not here loads no workbench for
# it: a saved theme, applied, brought in BIM and CAM (register 1594). Scored against
# the tree before: 2 checks, 63 and 226 commands more
fc_add_gui_test(GuiShortcutLoadsNoWorkbench_tests_run shortcut-loads-no-workbench.py
                --timeout 240)
set_property(TEST GuiShortcutLoadsNoWorkbench_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/shortcuts-not-here.user.cfg")

# An old file spells digests once its user accepts the migration recompute.
fc_add_gui_test(GuiMigrationSpellsDigests_tests_run
                migration-spells-digests.py
                --timeout 180)

# A progressive load (ProgressiveLoad, view providers built after the App
# load) builds the Gui state an eager load does: per view provider, per
# scene path to every selection root, a pick grid and the backend's frame,
# over a generated corpus of containers, links, a Body, a sketch, an image
# and a cross-document pair, each opened eagerly, progressively twice and
# eagerly again (the noise floor); then edits, deletes, moves, undo, hides,
# a recompute and a revert made while the drain still runs, against the
# same after an eager open, and closes during the drain
# (docs/DocumentLoad.md sec 19).
fc_add_gui_test(GuiProgressiveLoadDiff_tests_run
                progressive-load-diff.py
                --timeout 1500)

# A reference image keeps the size its user gave it when it is opened, merged
# or copied from a standard file, whose picture is read after the objects
# (register 1265)
fc_add_gui_test(GuiReferenceImageKeepsItsSize_tests_run
                reference-image-keeps-its-size.py
                --timeout 200)

# An automatic datum plane comes back from a file at its saved size in
# either open mode, and the origin sized over it with it: it sized itself
# only during the load, before the features after it had a visual
# (docs/DocumentLoad.md sec 19). It opens 24 files of up to 900 objects and
# waits 68 s in all: 293 s on Windows beside other tests, 166 of them the opens.
fc_add_gui_test(GuiDatumSizeAfterOpen_tests_run
                datum-size-after-open.py
                --timeout 500)

# A worker's copy of a file opened in the GUI holds the file's strings.
fc_add_gui_test(GuiWorkerTableAfterOpen_tests_run
                worker-table-after-open.py
                --timeout 180)

# The migration prompt's recompute made by a worker ends as the one made in
# process: what one object's own recompute writes under the job does not
# drop it, a drop that is no edit's is handed over again, and an object left
# in error is said in the same box (docs/WorkerProcess.md sec 92).
# An older file's looks, adopted as its read ends, do not drop the worker's
# migration recompute answered Yes during the read; a user's write while the
# job is out still does (register 302, WriteCause::Adoption)
fc_add_gui_test(GuiAdoptedLooksSettle_tests_run
                adopted-looks-settle.py --timeout 600)
fc_add_gui_test(GuiBinderKeepsFaceColoursOnOlderRead_tests_run
                binder-keeps-face-colours-on-older-read.py --timeout 600)
# A recompute the user asked for, dropped by an edit, is taken up again by a
# worker, and made here after the third drop (register 1268)
fc_add_gui_test(GuiDroppedRecomputeIsTakenUpAgain_tests_run
                dropped-recompute-is-taken-up-again.py
                --timeout 600)

fc_add_gui_test(GuiMigrationRecomputeByWorkerEnds_tests_run
                migration-recompute-by-worker-ends.py
                --timeout 600)

# A migrating document holding an object whose class is missing here (its
# module removed) is recomputed by a worker all the same, with every object
# as made in this process, the missing class said once, and the class kept
# through the put-in (docs/WorkerProcess.md sec 93, report 294).
fc_add_gui_test(GuiUnmadeObjectWorkersGoOn_tests_run
                unmade-object-workers-go-on.py
                --timeout 600)

# A revert asks the migration question as an open does, and the Refresh it
# leaves grey while the document loads says why and is lit again by itself
# (docs/WorkerProcess.md sec 103.1; reports 287, 289).
fc_add_gui_test(GuiRevertAsksMigration_tests_run
                revert-asks-migration.py
                --timeout 300)

# A Part object keeps the tessellation it was saved with when a view's
# renderer attaches or goes away: the instancing gate re-ran reload(),
# which wrote the preferences over every object's Deviation and
# AngularDeflection; the gate still rebuilds the representation, and the
# minimum preferences still bound a file's values (docs/DocumentLoad.md
# sec 16).
fc_add_gui_test(GuiPartTessellationReload_tests_run
                part-tessellation-reload.py
                --timeout 240)

# A Part object re-meshes when only its AngularDeflection changes: OCCT
# keeps a resident mesh whose linear deflection still fits and does not
# record the angle, so an angle-only edit (property or preference) drew
# the old mesh until the build learned to clear it.
fc_add_gui_test(GuiPartAngleOnlyRemesh_tests_run
                part-angle-only-remesh.py
                --timeout 240)

# A SubShapeBinder keeps its saved Map*Color settings when opened: reading
# ShapeColor from the file after MapFaceColor switched the mapping off, as
# a colour picked by the user does (docs/DocumentLoad.md sec 19).
fc_add_gui_test(GuiBinderMapColorRestore_tests_run
                binder-map-color-restore.py
                --timeout 240)

# An older file whose looks are taken from its view providers opens in
# about the time the same file saved now does: taking them gathered and
# sorted each object's whole in-list, quadratic in the objects (smoke
# corpus 2026-11-27, finding B2: MiSTer_binary did not open in 18 min).
fc_add_gui_test(GuiOlderLooksOpenTime_tests_run
                older-looks-open-time.py
                --timeout 300)

# Nested links read from an older file open without searching every path
# through them for each link's Selectable: an Assembly3 assembly of 187 KB
# spun twenty minutes in its open (smoke corpus 2026-11-27, finding B1).
fc_add_gui_test(GuiLinkSelectableRestore_tests_run
                link-selectable-restore.py
                --timeout 240)

# Selectable on a link, or on what it links: the original keeps its picks
# under a link set false, a link follows its target's false (and is picked
# with OverrideSelectability), and a link's setSelectable no longer writes
# the linked object's own SoFCSelection nodes (notes, 2026-11-28, beside B1).
fc_add_gui_test(GuiLinkSelectableShared_tests_run
                link-selectable-shared.py
                --timeout 400)

# The colour dialogs of Draft's and BIM's layer managers and of a BIM
# material's task panel take Dialog/DontUseNativeColorDialog: Qt's own
# dialog, seen and answered, when it is true; the platform's asked for
# when it is false (recorded, never opened). Before, a plain getColor
# showed macOS's native panel, which no test can answer.
fc_add_gui_test(GuiColourDialogPreference_tests_run
                colour-dialog-preference.py
                --timeout 300)

# A non-convex face through the render cache: the triangles Coin's
# tesselator cuts it into are numbered from their own first vertex, so a
# vertex's number can lie outside its face; the vertex cache read the
# point detail there anyway (an access violation by chance, Assembly
# TestGuiCommands 2026-11-28). Counted, and taken as no point detail.
fc_add_gui_test(GuiRenderCacheTessellatedFace_tests_run
                render-cache-tessellated-face.py
                --timeout 300)

# An instanced Part object draws a uniform face colour list at the
# transparency the list says: the uniform branch took the colour's alpha,
# an opacity, for the transparency, so an opaque list drew invisible
# (docs/DocumentLoad.md sec 19).
fc_add_gui_test(GuiInstancedFaceTransparency_tests_run
                instanced-face-transparency.py
                --timeout 240)

# A shape tessellates the same whatever mesh it already carries: every
# tessellation parameter came from a bounding box that read the resident
# mesh, so a coarse rung changed the exact mesh built after it
# (docs/DocumentLoad.md sec 19).
fc_add_gui_test(GuiMeshingBoundsHistory_tests_run
                meshing-bounds-history.py
                --timeout 240)

# ViewObject.getBoundingBox takes each of its five arguments: the parse
# passed one pointer too many, so `mat` was checked against something
# that is no type and `depth` was written into the matrix pointer.
fc_add_gui_test(GuiViewProviderBoundingBox_tests_run
                view-provider-bounding-box.py
                --timeout 120)

# A coincidence that would fold an element onto a point is refused on
# both ways into the command -- the two ends of one line, or an end and
# a point already on the other end -- and a B-spline's ends still join
# (upstream e38154474a, 084379651a).
fc_add_gui_test(GuiSketchCoincidentSameElement_tests_run
                sketch-coincident-same-element.py
                --timeout 150)

# A curve is not made tangent to itself: an arc selected with its own end
# point added Tangent(arc, start, arc) (the subject of upstream
# 1050996387, on the path the fork can reach).
fc_add_gui_test(GuiSketchTangentSelf_tests_run
                sketch-tangent-self.py
                --timeout 120)

# The symmetric constraint takes an element by its two ends -- a line, an
# arc, an open B-spline -- with a symmetry line, an axis or a point, on
# both ways into the command; an element without ends is refused
# (upstream bc3c0dc19a).
fc_add_gui_test(GuiSketchSymmetricElement_tests_run
                sketch-symmetric-element.py
                --timeout 150)

# The Dimension tool: a level line keeps the distance along its own axis
# wherever the pointer goes (upstream 76a84f63ab), and a corner's
# coincident vertices count as one point (upstream 36dd4b983c).
fc_add_gui_test(GuiSketchDimensionToolPoints_tests_run
                sketch-dimension-tool-points.py
                --timeout 150)

# A dimension made from the geometry states the geometry's value to
# fifteen significant digits, not six decimals (the subject of upstream
# b9155035fe); two perpendicular lines are a right angle.
fc_add_gui_test(GuiSketchConstraintValuePrecision_tests_run
                sketch-constraint-value-precision.py
                --timeout 120)

# A sketch whose external reference broke says so in the tree: an extra
# icon beside the item, with a tooltip, gone again once the reference is
# mended (upstream 07b2d9973d, by the fork's extra-icon mechanism).
fc_add_gui_test(GuiSketchMissingExternalTree_tests_run
                sketch-missing-external-tree.py
                --timeout 120)

# A new distance's label goes on a fixed side, clear of both points:
# below for a horizontal distance, beside for a vertical one, upper left
# of an aligned one (upstream 3d87975faf).
fc_add_gui_test(GuiSketchDistanceLabelSide_tests_run
                sketch-distance-label-side.py
                --timeout 150)

# A new angle's arc is drawn where the lines are -- past the nearer end
# when they do not reach their crossing -- and an arc's own angle outside
# the arc (upstream 9663cf8dd4).
fc_add_gui_test(GuiSketchAngleLabelPlace_tests_run
                sketch-angle-label-place.py
                --timeout 150)

# The angle tool takes an arc's own angle by one pick; a line still waits
# for the second, and other tools see an arc as an edge (upstream
# 129c7d4d03).
fc_add_gui_test(GuiSketchAngleToolArc_tests_run
                sketch-angle-tool-arc.py
                --timeout 120)

# The sketch's axes reach across any view: decade-stepped polylines out to
# ten kilometres, shared by every view, still outside the bounding box
# (upstream 5969df37f4, without a per-camera update).
fc_add_gui_test(GuiSketchAxesReach_tests_run
                sketch-axes-reach.py
                --timeout 150)

# The sketch grid drawn per view (474, docs/ShaderGrid.md): each view of an
# edit draws the grid for its own camera and a point snaps to the grid of
# the view it is placed in; zooming publishes nothing to a served client;
# the grid counts in no bounding box.
fc_add_gui_test(GuiSketchGridPerView_tests_run
                sketch-grid-per-view.py
                --timeout 180)
# A sketch's lines and points in edit have an outline, dark round a light one and
# light round a dark one: read on a light face and on a dark background (register 1635)
fc_add_gui_test(GuiSketchLineOutline_tests_run
                sketch-line-outline.py
                --timeout 90)
# A point snaps to the grid's lines only while the grid is shown (register 1631)
fc_add_gui_test(GuiSketchSnapShownGrid_tests_run
                sketch-snap-shown-grid.py
                --timeout 180)
# "Snap to grid" as a button of its own: it and the two checkboxes agree, it is
# greyed where it has no say, and a key given to it works within a tool (1631)
fc_add_gui_test(GuiSketchSnapToGridButton_tests_run
                sketch-snap-to-grid-button.py
                --timeout 180)
fc_add_gui_test(GuiSketchGridNoRepublish_tests_run
                sketch-grid-no-republish.py
                --timeout 240)
fc_add_gui_test(GuiSketchGridOutOfBox_tests_run
                sketch-grid-out-of-box.py
                --timeout 150)
# SoFCGrid drawn by Coin (Legacy render type, cache 0) is each view's own
# grid: two views zoomed a level apart draw their own steps from one node;
# it has no bounding box and picks nothing.
fc_add_gui_test(GuiSoFCGridCoinPerView_tests_run
                sofcgrid-coin-per-view.py
                --timeout 150)
# The same under the render engine (cache 3): the node's capture companion
# carries its spec and the backend writes each view's lattice per frame.
fc_add_gui_test(GuiSoFCGridRendererPerView_tests_run
                sofcgrid-coin-per-view.py
                --timeout 150)
set_property(TEST GuiSoFCGridRendererPerView_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_KIND=renderer")
# And in a browser: the grid crosses the wire as a spec (SceneDump 94) and
# the page draws the step its own camera asks for, at two zooms of its own;
# an old snapshot (93) loads with no grid drawn for the page.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiSketchGridBrowser_tests_run sketch-grid-browser.py
                --timeout 480)

# A sketch in edit keeps the view's near and far planes to what it shows:
# the axes count only as far as the view can see them, in orthographic and
# perspective, zoomed out and near the horizon (register 472).
fc_add_gui_test(GuiSketchEditDepthRange_tests_run
                sketch-edit-depth-range.py
                --timeout 240)

# register 532: a sketch edit entered while a view animation is still running ends
# looking at the sketch, fit on edit and turn on edit alike
fc_add_gui_test(GuiSketchEditDuringViewAnimation_tests_run sketch-edit-during-view-animation.py
                --timeout 240)

# A sketch's face lying on a solid's face is the one drawn and the one
# picked: its view is a coplanar overlay, with a polygon offset in front
# of an ordinary face and the win of a depth tie in the pick (upstream
# a2468774d3, by the fork's means). Three poses, the top one square on.
fc_add_gui_test(GuiSketchFaceOnSolidPick_tests_run
                sketch-face-on-solid-pick.py
                --timeout 150)

# A new sketch made with a group or an App::Part selected goes into it
# (upstream 17c3286e52); the command made no sketch at all.
fc_add_gui_test(GuiSketchNewInGroup_tests_run
                sketch-new-in-group.py
                --timeout 120)

# Attach Sketch does not offer the selected sketch as the one to attach
# (upstream 93173ba797): it could be attached to itself.
fc_add_gui_test(GuiSketchAttachNotItself_tests_run
                sketch-attach-not-itself.py
                --timeout 120)

# Merge Sketches carries external geometry over and remaps the constraints
# onto it (upstream d34081b9fe): the merged sketch had none, and an
# external id was moved as if it were the sketch's own geometry.
fc_add_gui_test(GuiSketchMergeExternal_tests_run
                sketch-merge-external.py
                --timeout 120)

# An edge or a vertex lying in a face is picked within the pick radius
# from either side and at any pose: what lies in the plane of the face
# hit first is not behind it. Both ways the single pick is decided.
fc_add_gui_test(GuiPickEdgeInFace_tests_run
                pick-edge-in-face.py
                --timeout 120)

# Outside picking stacked on the constraint tools: an external geometry
# command pressed while the Dimension tool or a constraint command runs
# switches outside picking on that tool instead of replacing it, one
# persistent setting for all of them (the fork's form of upstream
# 999fed9c4e). Real clicks: the reference and the constraint are one undo
# step, and a tool left before the constraint leaves nothing.
fc_add_gui_test(GuiSketchConstraintExternalPick_tests_run
                sketch-constraint-external-pick.py
                --timeout 180)

# The same from a browser, in a session the desktop began and in one the
# client began: a constraint command is not on the browser's command list,
# so the desktop starts it; the client's Sketcher_External switches outside
# picking on the running tool, and its clicks, picked in its own mirror,
# make the reference and the constraint in one undo step.
fc_add_gui_test(GuiServeConstraintExternalPick_tests_run
                serve-constraint-external-pick.py
                --timeout 240)

# Upstream 0c34c93fe4 is not applicable here, and this is the evidence:
# a constraint tool selects by the bare sketch, the sketch and its panels
# through the edited occurrence's path, and the fork's selection puts both
# on the top parent's path, so one element is one entry and what one way
# selected the other unselects. A sketch edited inside an App::Part.
fc_add_gui_test(GuiSketchConstraintToolSelectPath_tests_run
                sketch-constraint-tool-select-path.py
                --timeout 180)

# The constraints panel: "Named" alone in the filter lists the named
# constraints (it listed none), and a double click on a geometric
# constraint's row opens its name for editing (upstream 67f8852697,
# 2d5d8ab86c).
fc_add_gui_test(GuiSketchConstraintPanel_tests_run
                sketch-constraint-panel.py
                --timeout 120)

# A step of the wall clock changes nothing the pointer does: no spin after
# a rest, no click out of a held button, no hover pick put off. The step
# is made on demand by a preloaded gettimeofday(), so the test needs a
# loader that takes LD_PRELOAD.
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    add_library(FCClockStepShim MODULE clock-step-shim.c)
    target_link_libraries(FCClockStepShim PRIVATE ${CMAKE_DL_LIBS})
    set_target_properties(FCClockStepShim PROPERTIES
        PREFIX "" C_VISIBILITY_PRESET default
        LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/tests/gui")
    # The shim itself: a wait by the time of day keeps its length under a
    # stepping clock, and does not turn into a poll (clock-step-shim-waits.cpp)
    find_package(Threads REQUIRED)
    add_executable(FCClockStepShimWaits clock-step-shim-waits.cpp)
    target_link_libraries(FCClockStepShimWaits PRIVATE ${CMAKE_DL_LIBS} Threads::Threads)
    set_target_properties(FCClockStepShimWaits PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/tests/gui")
    add_test(NAME ClockStepShimWaits_tests_run COMMAND FCClockStepShimWaits)
    set_property(TEST ClockStepShimWaits_tests_run PROPERTY ENVIRONMENT
        "LD_PRELOAD=$<TARGET_FILE:FCClockStepShim>")
    set_property(TEST ClockStepShimWaits_tests_run PROPERTY FAIL_REGULAR_EXPRESSION "^FAIL")

    fc_add_gui_test(GuiClockStep_tests_run clock-step.py --timeout 180)
    set_property(TEST GuiClockStep_tests_run APPEND PROPERTY ENVIRONMENT
        "FC_CLOCK_SHIM=$<TARGET_FILE:FCClockStepShim>"
        "LD_PRELOAD=$<TARGET_FILE:FCClockStepShim>")

    # Nor does it stretch a slice of a progressive load: the two drains
    # that fill a document in after its open timed their slices by the time
    # of day, and a slice with a step back in it worked on until it had
    # made the step good -- a second and more for a budget of a tenth, the
    # drain saying of itself that it had spent less than nothing. The same
    # shim steps clock_gettime(CLOCK_REALTIME), which is what the standard
    # library's system clock reads, on a schedule that follows the steady
    # clock. Scored against the tree before, three runs: 7 checks of 15 each
    # time, the view provider drain in 2 to 10 slices against 27 or 28 and
    # saying -3.4 to -5.3 s, the visual drain in 4 to 14 against 88 and
    # saying -8.6 to -10.4 s. Its last check is of the view provider drain
    # with the clock standing still: the replay of the records restored
    # inside the open was one loop over every one of them, a slice of 0.16
    # to 0.32 s under the test's budget of 0.01 s, and is 0.012 to 0.046 s
    # in slices. And it counts the reads of the time of day a load makes:
    # 417000 while the timing macros and the build timers read it, 3 since.
    fc_add_gui_test(GuiDrainClockStep_tests_run drain-clock-step.py --timeout 240)
    set_property(TEST GuiDrainClockStep_tests_run APPEND PROPERTY ENVIRONMENT
        "FC_CLOCK_SHIM=$<TARGET_FILE:FCClockStepShim>"
        "LD_PRELOAD=$<TARGET_FILE:FCClockStepShim>")
endif()

# A view closed by its tab, and a document with its last one, let go of the
# Python objects a script asked them for under Python's lock (register 1177).
# Without it that crashes now and then and lives most often, so a preloaded
# library tells of every Python object freed without the lock.
fc_add_gui_test(GuiClosedByItsTab_tests_run closed-by-its-tab.py --timeout 240)
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    add_library(FCUnlockedFreesShim MODULE unlocked-frees-shim.c)
    target_include_directories(FCUnlockedFreesShim PRIVATE ${Python3_INCLUDE_DIRS})
    target_link_libraries(FCUnlockedFreesShim PRIVATE ${CMAKE_DL_LIBS})
    set_target_properties(FCUnlockedFreesShim PROPERTIES
        PREFIX "" C_VISIBILITY_PRESET default
        LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/tests/gui")
    set_property(TEST GuiClosedByItsTab_tests_run APPEND PROPERTY ENVIRONMENT
        "FC_UNLOCKED_FREES_SHIM=$<TARGET_FILE:FCUnlockedFreesShim>"
        "LD_PRELOAD=$<TARGET_FILE:FCUnlockedFreesShim>")
endif()

# The Sketcher's General preference page: the options that decide which
# commands its tool bars carry are shown as the workbench reads them, reach
# the bars when the page is saved, each button in its place, and "Reset
# page" takes back the values the page keeps outside its own widgets
# (upstream 4f429e3288, 8ae1d9bbde, 255949134f, 09209436d2).
fc_add_gui_test(GuiSketcherPreferences_tests_run
                sketcher-preferences.py
                --timeout 120)

# The two "B-spline from knots" commands run the unified B-spline tool in
# its knots method, as upstream's do: the tool widget is there, and four
# clicks and a right click make the interpolating curve, periodic or not.
fc_add_gui_test(GuiSketchBSplineFromKnots_tests_run
                sketch-bspline-from-knots.py
                --timeout 120)

# A drawing tool puts its point where the pointer is, not on whatever the
# pick radius reaches -- its own preview first: the B-spline tool's poles
# landed three pixels short of the click.
fc_add_gui_test(GuiSketchToolClickPosition_tests_run
                sketch-tool-click-position.py
                --timeout 120)

# A sketch's curves are drawn with a line width and a pattern by what they
# are -- normal, construction, internal, external, defining external --
# from the preferences (upstream b140feabaf, 1155182ac3); a visual layer's
# own pattern wins; the mode 3 backend draws the gaps.
fc_add_gui_test(GuiSketchLineStyles_tests_run
                sketch-line-styles.py
                --timeout 180)

# Constraint symbol size, the label's font and the axes' transparency are
# preferences (upstream eef738b312, b9a89bada1, cda241dbd0), and an OK on
# the untouched Display page stores no font.
fc_add_gui_test(GuiSketchDisplaySettings_tests_run
                sketch-display-settings.py
                --timeout 180)

# A dimension's value is typed in the view, at the constraint's label
# (ruled 2026-10-02): Enter applies, Escape takes a new constraint back, a
# click elsewhere applies; the dialog stays for what a box cannot edit.
fc_add_gui_test(GuiSketchDatumInPlace_tests_run
                sketch-datum-in-place.py
                --timeout 180)

# A dimension's value box opens on the number its label shows, at the label
# and in the dialog; applied untyped it changes nothing (register 475).
fc_add_gui_test(GuiSketchDatumBoxShowsLabelDigits_tests_run
                sketch-datum-box-shows-label-digits.py
                --timeout 240)
fc_add_gui_test(GuiSketchDatumDialogReferenceBox_tests_run
                sketch-datum-dialog-reference-box.py --timeout 60)
fc_add_gui_test(GuiSketchConstraintListFollows_tests_run
                sketch-constraint-list-follows.py --timeout 90)

# The same from a served client: a dimensional command is on the browser's
# list, its value box travels in the "onview" push and is typed into with
# key frames, and the host shows no modal dialog.
fc_add_gui_test(GuiServeDatumInPlace_tests_run
                serve-datum-in-place.py
                --timeout 240)

# An undo while a dimension's value is typed in place (ruled 2026-10-03):
# Std_Undo/Std_Redo end the typing as Escape does and undo nothing older;
# an undo from Python is followed by tag, or closes the box.
fc_add_gui_test(GuiSketchDatumUndo_tests_run
                sketch-datum-undo.py
                --timeout 240)

# One editor for a constraint's value (ruled 2026-10-03): Tab applies and
# moves it, the entry is one undo step, an expression, the reference
# toggle, the name, and the rows kept off what the dimension measures.
fc_add_gui_test(GuiSketchDatumEditor_tests_run
                sketch-datum-editor.py
                --timeout 240)

# A B-spline tool that is cancelled leaves nothing, and one that finishes is
# one undo step: the tool's command, opened as it starts, outlives the
# command that started it. With continuous mode off, finishing crashed.
fc_add_gui_test(GuiSketchBSplineCancel_tests_run
                sketch-bspline-cancel.py
                --timeout 240)

# Toggle Construction passes over what the sketch refuses to toggle -- an
# ellipse's axes -- and goes on to the rest of the selection.
fc_add_gui_test(GuiSketchToggleConstructionInternal_tests_run
                sketch-toggle-construction-internal.py
                --timeout 120)

# A named reference dimension is read-only in the property editor, as the
# unnamed ones are.
fc_add_gui_test(GuiSketchConstraintPropertyReadOnly_tests_run
                sketch-constraint-property-readonly.py
                --timeout 120)

# Select Associated Constraints answers for a point and an axis, not only
# for an edge (upstream 732501d89d).
fc_add_gui_test(GuiSketchSelectConstraintsParts_tests_run
                sketch-select-constraints-parts.py
                --timeout 120)

# Copying sketch elements to the clipboard frees the copies it makes
# (upstream 5268aa43db, fe8d2845ea): measured as the process's growth.
fc_add_gui_test(GuiSketchCopyClipboardLeak_tests_run
                sketch-copy-clipboard-leak.py
                --timeout 240)

# Hovering the Elements list does not take the keyboard out of a text
# being typed (upstream 1d4a09366c).
fc_add_gui_test(GuiSketchElementsHoverFocus_tests_run
                sketch-elements-hover-focus.py
                --timeout 120)

# A press in the Elements list acts on the row under it, not on the row
# the pointer last entered; on no row, it clears the selection (upstream
# 98d64f9939).
fc_add_gui_test(GuiSketchElementsEmptyClick_tests_run
                sketch-elements-empty-click.py
                --timeout 120)

# The "B-spline by knots" commands and the line group follow the
# construction mode with their icons (upstream 581dee4d48).
fc_add_gui_test(GuiSketchConstructionIcons_tests_run
                sketch-construction-icons.py
                --timeout 120)

# The External geometry tool shows a hint, in each of its flavours
# (upstream 94d39087d3).
fc_add_gui_test(GuiSketchExternalToolHint_tests_run
                sketch-external-tool-hint.py
                --timeout 120)

# The Validate Sketch panel's fixes are Python commands on the sketch
# (upstream 37f0ad43f9, 5696ee821c).
fc_add_gui_test(GuiSketchValidationPanel_tests_run
                sketch-validation-panel.py
                --timeout 120)

# A circle's size said as its radius or as its diameter, switched in the
# value editor (upstream's dialog has it as radio buttons, c9041132f9).
fc_add_gui_test(GuiSketchDatumMeasure_tests_run
                sketch-datum-measure.py
                --timeout 180)

# The same switch from a served client: stated in the "onview" push,
# flipped by an onViewAction.
fc_add_gui_test(GuiServeDatumMeasure_tests_run
                serve-datum-measure.py
                --timeout 240)

# A real browser draws a dimension's value editor and works it.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiServeDatumBrowser_tests_run
                serve-datum-browser.py
                --timeout 600)

# A real browser draws the radius/diameter switch and works it.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiServeDatumMeasureBrowser_tests_run
                serve-datum-measure-browser.py
                --timeout 600)

# A clipboard copy costs in proportion to what is copied, and what is
# pasted is what was copied.
fc_add_gui_test(GuiSketchCopyClipboardCost_tests_run
                sketch-copy-clipboard-cost.py
                --timeout 240)

# The Elements list selects what its own selection says: arrow keys,
# Shift+arrow, a press on one of several selected rows. It toggled a
# remembered row instead.
fc_add_gui_test(GuiSketchElementsKeys_tests_run
                sketch-elements-keys.py
                --timeout 120)

# An element the sketch already refers to, picked the other way -- projected,
# then by intersection -- is one reference of both kinds
# (SketchObject.ExternalTypes, upstream 0e5e071d72).
fc_add_gui_test(GuiSketchExternalBothWays_tests_run
                sketch-external-both-ways.py
                --timeout 120)

# Input is held while a blocking sequence runs and no longer: the progress
# bar keeps its wait cursor through a 200 ms grace period after a sequence
# stops, and that cursor swallowed every key and click in it.
fc_add_gui_test(GuiSequencerInputAfterStop_tests_run
                sequencer-input-after-stop.py
                --timeout 120)

# The progress bar is on screen only while something runs: the status bar's
# item registry shows every widget that does not carry a userEnabled
# property, and the bar did not, so each registration showed it idle.
fc_add_gui_test(GuiStatusBarProgressIdle_tests_run
                statusbar-progress-idle.py
                --timeout 120)

# A number typed into a tool's on-view box is the number the tool uses: the
# box commits on Enter and Tab ahead of reading its own text, and committed
# what it held before the typing.
fc_add_gui_test(GuiSketchOnViewTypedValues_tests_run
                sketch-onview-typed-values.py
                --timeout 200)

# Gui.Control.activeTaskDialog().accept() and .reject() press the dialog's
# buttons; the dialog was never given its button box, so they did nothing.
fc_add_gui_test(GuiTaskDialogPythonAccept_tests_run
                task-dialog-python-accept.py
                --timeout 120)

# A vertical distance on a vertex of blocked geometry is a reference, as
# the horizontal one is.
fc_add_gui_test(GuiSketchDistanceFixedVertex_tests_run
                sketch-distance-fixed-vertex.py
                --timeout 120)

# A distance to a line whose foot falls past an end of the segment has a
# helper line from that end to the foot (upstream cb5a28acd7), set by the
# sketch and drawn by the label.
fc_add_gui_test(GuiSketchDistanceLabelExtension_tests_run
                sketch-distance-label-extension.py
                --timeout 200)

# The two label tests above again, on the classic GL path (render cache
# mode 0), where a dimension draws itself in SoDatumLabel::GLRender
# rather than through the capture. The axes' transparent material stayed
# in the state past the axes, and a label under it drew its pick box and
# nothing else: no leaders, no number.
fc_add_gui_test(GuiSketchLineAngleLabelsGL_tests_run
                sketch-line-angle-labels.py
                --timeout 200)
fc_add_gui_test(GuiSketchDistanceLabelExtensionGL_tests_run
                sketch-distance-label-extension.py
                --timeout 200)
# APPEND: fc_add_gui_test's FC_BUILD, GT_LOCK_WAIT and GT_HELD_EXIT stay (a
# plain ENVIRONMENT replaces them, and a held row then fails with 4)
set_property(TEST GuiSketchLineAngleLabelsGL_tests_run
             GuiSketchDistanceLabelExtensionGL_tests_run
             APPEND PROPERTY ENVIRONMENT "GT_RENDER_CACHE=0")

# Fit All in a sketch. An empty sketch gives it nothing to frame: the fit
# went to the origin point, a hundred and fifty times closer than a new
# document's view. And what a tool left behind -- the position its cursor
# text last had -- is not part of what a fit frames.
fc_add_gui_test(GuiSketchFitAll_tests_run
                sketch-fit-all.py
                --timeout 200)

# The view in sight keeps its camera animation: the timer that stops a
# view's animation once it is in the background was left armed on the
# view just switched to, and cut a turn of its camera short three
# seconds after it opened.
fc_add_gui_test(GuiViewAnimationBackgroundTimer_tests_run
                view-animation-background-timer.py
                --timeout 120)

# A hidden child of an App::Part exports to STEP, hidden and in its own
# colour: OCCT's writer faulted on an invisible component without a colour
# of its own (occ-issues local05), which ExportOCAF2's workaround missed.
fc_add_gui_test(GuiExportHiddenComponent_tests_run
                export-hidden-component.py
                --timeout 180)

# A served document with nothing to draw still answers its clients: a
# hello to an empty document went unanswered, and deleting a document's
# last object was never published -- the serve source alone publishes a
# served document now, and a publish was refused for want of a draw or an
# overlay.
fc_add_gui_test(GuiServeEmptyDocument_tests_run
                serve-empty-document.py
                --timeout 180)

# The Zebra matcap preset: the stripe count follows Render_MatcapStripes,
# the stripes cross a tangent seam unbroken and break at a creased one.
fc_add_gui_test(GuiMatcapZebra_tests_run
                matcap-zebra.py
                --timeout 180)
# The surface analysis matcaps (docs/Surface.md sec 7, U4): draft colours a
# frustum's released, steep and undercut faces; the zebra fixed to the model
# keeps its stripes on a sphere as the view turns, and the camera's does not.
fc_add_gui_test(GuiMatcapAnalysis_tests_run
                matcap-analysis.py
                --timeout 180)
# And the curvature map (U4): a sphere's mean curvature bracketed, a
# cylinder's Gaussian curvature zero, a saddle's negative.
fc_add_gui_test(GuiCurvatureMap_tests_run
                curvature-map.py
                --timeout 180)
# The curvature comb, an overlay of any Part object's view (U4): even teeth
# on a circle, none on a line, the longest at an ellipse's ends, the scale,
# a rebuild on a change, a cylinder's isocurves, off.
fc_add_gui_test(GuiCurvatureComb_tests_run
                curvature-comb.py
                --timeout 180)

# A body's ShowInTree is not handed to its Tip (1647).
fc_add_gui_test(GuiBodyShowInTree_tests_run
                body-show-in-tree.py
                --timeout 180)

# A task dialog belongs to the view it was opened for
# (docs/TaskPanelPerView.md, milestone 1): what a dialog reports as its
# view -- shown bare, for a named view, for a document, across a deferral,
# by a command, by an edit in another document's view, by a served
# client's edit -- and what the keyed Control answers for another view.
fc_add_gui_test(GuiTaskPanelOwner_tests_run task-panel-owner.py
                --timeout 240)

# A Draft command's panel is shown from Draft's todo queue, after the
# command returned: it belongs to the view the command was run in, not to
# whichever view is active when the queue runs.
fc_add_gui_test(GuiDraftPanelOwner_tests_run draft-panel-owner.py
                --timeout 180)

# Between its boxes a task panel shows the look's ground, in Dark too.
fc_add_gui_test(GuiTaskPanelGround_tests_run task-panel-ground.py
                --timeout 120)
# ... and over the 3D view none, in a style that fills frames too (1520)
fc_add_gui_test(GuiTaskPanelClearUnderAFilledFrame_tests_run
                task-panel-clear-under-a-filled-frame.py --timeout 180)
# ... and so are the console, the Report view and the lists of the docks (1533).
fc_add_gui_test(GuiOverlayListsClearUnderAFilledFrame_tests_run
                overlay-lists-clear-under-a-filled-frame.py --timeout 240)
# BIM's column, beam and window tools open their panel, with its picture.
fc_add_gui_test(GuiBimToolsOpenTheirPanel_tests_run bim-tools-open-their-panel.py
                --timeout 120)
# The panels of a space and of an equipment, which hold a text of the object (1530)
fc_add_gui_test(GuiBimPanelsWithATextOpen_tests_run bim-panels-with-a-text-open.py
                --timeout 180)
# A Draft command ends when the document it works in closes.
fc_add_gui_test(GuiDraftCommandEndsWithDocument_tests_run draft-command-ends-with-document.py
                --timeout 180)

# A view that is editing, or that owns a task dialog, selects into an
# instance of its own (docs/TaskPanelPerView.md sec 12): what is picked
# or gated there stays out of the other views, the tree and a global
# observer follow the active view, the highlight is drawn in the one
# view, and what the edit leaves selected is handed back at its end.
fc_add_gui_test(GuiSelectionPerView_tests_run selection-per-view.py
                --timeout 240)

# Closing the view an edit runs in leaves the edit -- what was done in it
# is kept -- instead of leaving the document's session bound to a viewer
# that is gone (docs/TaskPanelPerView.md sec 13.4): a sketch and an edit
# with no task dialog, with PerViewEdit on and off, and a view that is not
# the edit's closed beside it. On the tree before, the first close was a
# segmentation fault.
fc_add_gui_test(GuiEditViewClosed_tests_run edit-view-closed.py
                --timeout 300)

# The recompute at the end of an edit -- a PartDesign dialog's OK, a sketch's
# edit left -- makes the edited object here and, when what uses it is long to
# make, hands that to a worker.
fc_add_gui_test(GuiEditEndRecomputeByWorker_tests_run
                edit-end-recompute-by-worker.py
                --timeout 180)

# What the view of an edit shows on top: by the preview, and by whether the
# path of the edit is shown.
fc_add_gui_test(GuiEditOnTopByPreviewAndPath_tests_run
                edit-on-top-by-preview-and-path.py
                --timeout 300)

# An edit in the property editor whose recompute is long goes to a worker; a
# short one is made here at once, as before.
fc_add_gui_test(GuiEditRecomputeByWorker_tests_run
                edit-recompute-by-worker.py
                --timeout 180)

# The status bar's padlock opens when the sandbox is switched on and does not
# start, the Report view says once that formulas run without it, and a click
# offers the install where there is no runtime (register 932).
fc_add_gui_test(GuiSandboxIndicatorNotConfined_tests_run
                sandbox-indicator-not-confined.py)

# The status bar's worker button flips the workers' master switch
# (Preferences/Workers: Enabled): off, Refresh recomputes here and the pool
# lets its workers and copy go; a running job finishes first.
fc_add_gui_test(GuiWorkerToggleStatusBar_tests_run
                worker-toggle-status-bar.py
                --timeout 300)

# The combo view's Tasks tab shows the panel of the ACTIVE view
# (docs/TaskPanelPerView.md sec 5.1, milestone 2): a dialog's page while
# its view is active, the watchers and a line saying where the panel is
# otherwise, the same page on return; the tab is raised once and not
# taken on every activation. Closing a view leaves the edit that runs in
# it and closes the dialog it owns -- on the tree before, closing the view
# a sketch was edited in was a segmentation fault. The auto-close
# switches, a contextual panel shown with its own document's views, and,
# with the test-only TaskPanelAllowConcurrent, a dialog per view.
fc_add_gui_test(GuiTaskPanelCombo_tests_run task-panel-combo.py
                --timeout 400)

# A task panel sits inside the view it belongs to (docs/TaskPanelPerView.md
# sec 5.2, milestone 3): with the preference TaskPanelInView on, a dialog's
# page is a child of its owner view's cell and stays there whichever view
# is active, while the Tasks tab keeps the watchers. A click into it makes
# its view the active one; used without one, it still acts for its own
# view. Enter and Escape act on the panel they are pressed in. The host's
# button and the combo view's title bar button both flip the preference
# and move the page without closing the dialog. A sketch and a pad edited
# with their panel in the view, a view outside any view area, a maximized
# neighbour, and a view and a document closed under a hosted panel.
fc_add_gui_test(GuiTaskPanelInView_tests_run task-panel-in-view.py
                --timeout 400)

# A view docked back from full screen leaves the document windows as they
# were: maximized ones maximized, the other document's too, tiled ones
# tiled; undocked and back as the guard (register 635).
fc_add_gui_test(GuiViewFullScreenKeepsMaximized_tests_run
                view-full-screen-and-back-keeps-maximized.py --timeout 240)
# The view area fits a small screen: the main window at 1280 x 720, a split
# view's two cells inside the MDI area, no scroll bar, also after growing and
# shrinking again; a tiled sub-window still keeps a least size (492)
fc_add_gui_test(GuiViewAreaFitsASmallScreen_tests_run view-area-fits-a-small-screen.py
                --timeout 240)

# A press inside a view's task panel keeps that view the active one: a1 made
# active without a click into it, the focus last in a2, then a press on what
# in a1's panel takes no focus (its button, its title bar, a tool button, a
# label) -- before, the area's window gave the focus back to a2's view and
# a2 became active, the dialog deactivated behind the watchers' page.
fc_add_gui_test(GuiTaskPanelHostPress_tests_run task-panel-host-press.py
                --timeout 300)

# Where a panel goes is a state of its view (docs/TaskPanelPerView.md sec
# 15, milestone 1): the preference is for the panels opened afterwards, a
# panel's own button and the combo view's act on that panel and its view,
# which keeps the place and the side as properties saved with it; the
# option beside the preference moves every open panel. Scored against the
# tree before, where the preference moved them all.
fc_add_gui_test(GuiTaskPanelPlace_tests_run task-panel-place.py
                --timeout 300)

# A task panel beside its view, in a cell of its own
# (docs/TaskPanelPerView.md sec 15.4, milestone 2): on any of the four
# sides, the two filling the slot the view had and the other cells where
# they were, the handle between them resizing the panel, mode, side and
# size kept in the view. The panel cell is no cell of the view area: a
# split puts the new cell outside the two, a maximized view keeps its
# panel, the saved layout knows nothing of it, and a view in a tab of its
# own is put into a view area for it. Scored against the tree before,
# where a panel in its view is over the picture.
fc_add_gui_test(GuiTaskPanelSide_tests_run task-panel-side.py
                --timeout 300)

# A task panel over its view looks and behaves as an overlaid dock does
# (docs/TaskPanelPerView.md sec 15.5, milestone 3): the overlay's style
# sheet, title bar and buttons, no ground of its own, the whole length of
# any of the four sides, a grip that resizes it and a title bar that
# drags it to another side. What is clear of its boxes is the view's:
# nothing drawn, the view under the pointer, the wheel zooming (a real
# wheel, XTEST). A plain panel again beside its view and in the combo
# view. Scored against the tree before, where it is an opaque box.
fc_add_gui_test(GuiTaskPanelOverlay_tests_run task-panel-overlay.py
                --timeout 300)

# A task panel over its view stands clear of the overlaid docks
# (docs/TaskPanelPerView.md sec 5.3): with the tree, the combo view and
# the Python console laid over the window, the panel begins where a dock
# ends on whichever side it is put, and has its room back when the docks
# are docks again. Scored against the tree before, where it is laid out
# as if no dock were over it.
fc_add_gui_test(GuiTaskPanelClearOfDocks_tests_run task-panel-clear-of-docks.py
                --timeout 300)

# Where a task panel goes is kept for every kind of view
# (docs/TaskPanelPerView.md sec 15.6): a spreadsheet's view saves nothing
# and is made again from its object, so the document keeps the place for
# it, by the object, in an entry of GuiDocument.xml older readers pass
# over. Saved and reopened twice. Scored against the tree before, where
# the view's properties die with the view.
fc_add_gui_test(GuiTaskPanelKeptAnyView_tests_run task-panel-kept-any-view.py
                --timeout 300)
# The same on a spreadsheet's view, which has the name it takes since
# GuiSheetViewReopen below.
fc_add_gui_test(GuiTaskPanelKeptSheetView_tests_run task-panel-kept-any-view.py
                --timeout 300)
set_property(TEST GuiTaskPanelKeptSheetView_tests_run APPEND PROPERTY
             ENVIRONMENT "GT_KIND=sheet")

# A spreadsheet's view names its object as a drawing page's does, so the
# saved layouts write it (O:<object>) and a document is reopened with it
# in its cell (docs/SplitViews.md sec 5.6): no cell or tab more than were
# saved, the document not modified by being opened, no edit left on; a
# view that was closed stays away, and so does the view of a sheet that is
# gone. Its last case is a crash the script found on the tree before: a
# sheet deleted and its document closed with no turn of the event loop
# between left the view in its cell, reading the sheet. Scored against
# the tree before.
fc_add_gui_test(GuiSheetViewReopen_tests_run sheet-view-reopen.py
                --timeout 300)

# A document closed while its load is still building visuals
# (docs/DocumentLoad.md sec 18.8): the drain's progress bar runs events
# from inside a slice, and a document closed by one of them -- a script's
# timer -- had the slice's own queue erased under it: a segmentation fault
# in the slice, or the GUI thread walking a dead map node for good. Nine
# closes at different moments of nine loads in one process, one of them
# with the file reopened in the same breath, then a load left to finish.
# Scored against the tree before: three runs of three dead or hung before
# the first check.
# A large standard file that was only opened is not changed, and its close asks
# nothing (register 1274)
fc_add_gui_test(GuiOpenedFileIsNotChanged_tests_run opened-file-is-not-changed.py
                --timeout 400)

fc_add_gui_test(GuiCloseDuringVisualDrain_tests_run close-during-visual-drain.py
                --timeout 240)

# The application left with documents open: QCoreApplication.exit ends the
# event loop without the main window being asked to close, and the main
# window then went with the documents' views in it, the last view of each
# closing its document through a main window half destroyed -- a
# segmentation fault on the way out. The verdict is the status the process
# leaves with, which the driver holds a test that wrote DONE to. Scored
# against the tree before: three runs of three exited with status 1.
fc_add_gui_test(GuiExitWithOpenDocument_tests_run exit-with-open-document.py
                --timeout 120)

fc_add_gui_test(GuiEnsureCoreApplication_tests_run ensure-core-application.py
                --timeout 120)

# The view following a selection does not mesh the object selected
# (docs/DocumentLoad.md sec 18.8): the tree's sync view has the 3D view make
# sure a selected object is on the screen, which went from its bounding box
# on to the triangles of its faces, and a shape without a display mesh --
# every shape of a load still building its visuals -- was meshed on the GUI
# thread to answer, under a pre-mesh worker's hands if one had it. Seen by
# the sphere's bounding box, which is its diameter until it carries a
# mesh. Scored against the tree before: the question meshes the sphere,
# three runs of three.
fc_add_gui_test(GuiSyncViewDoesNotMesh_tests_run sync-view-does-not-mesh.py
                --timeout 200)

# The visual drain waits for a pre-mesh in flight (docs/DocumentLoad.md sec
# 18.10): a visual whose shape a worker still has is put back on the queue,
# and with nothing else left to build the drain went round -- one pop, one
# ask and one turn of the event loop at a time, for as long as the workers
# took. Two plates that take a second to mesh, and twenty spheres. Scored
# against the tree before, three runs: 8 checks of 14 each time, 11400 to
# 13300 slices for 22 visuals ("22 built of 11617 popped"), the GUI thread
# busy for 1.7 s of 1.8 s.
fc_add_gui_test(GuiDrainWaitsForPreMesh_tests_run drain-waits-for-premesh.py
                --timeout 200)

# The visual drain of an open meshes nothing itself (register 298,
# docs/DocumentLoad.md sec 18.20): the pre-mesh left every compound to the
# instanced build, which takes only compounds whose parts repeat, so a
# compound of distinct parts was meshed whole by the drain on the GUI
# thread. Files made by FreeCADCmd, four plates of 486 faces, a 972-face
# compound of two more, ten spheres. Before: 4 of 7, one drain mesh per load.
# Since sec 18.21 a drain build that would mesh claims and parks: the
# drain meshed Nest itself once per load, and the GUI thread's longest gap
# was 0.35-0.75 s; 6 of 15 -> 15 of 15, gaps 0.12-0.20 s.
fc_add_gui_test(GuiDrainMeshesNothingItself_tests_run drain-meshes-nothing-itself.py
                --timeout 300)
# The same with Nest as two sub-compounds, [[A, B], [A moved, C]], which the
# instanced build takes since register 300 (GT_NEST=nested).
fc_add_gui_test(GuiDrainMeshesNothingItselfNested_tests_run drain-meshes-nothing-itself.py
                --timeout 300)
set_property(TEST GuiDrainMeshesNothingItselfNested_tests_run APPEND PROPERTY
             ENVIRONMENT "GT_NEST=nested")
# A compound of compounds is built instanced, its element names on the right
# leaf (register 300): the leaves were collected last sub-compound first, so
# any compound with a sub-compound that was not its last child failed the
# contiguity check and was built flat. Seven cases against the flat build:
# the numbering by leaf, instanced, bounding box and camera, picks inside
# every face not seen edge-on, pictures plain / per-face colours, where the
# highlight is. 59 of 64 (the five 'built instanced') -> 64 of 64.
fc_add_gui_test(GuiShapeInstancingNested_tests_run shape-instancing-nested.py
                --timeout 600)
# A drain claim's ends (docs/DocumentLoad.md sec 18.21): the document
# closed, the object deleted, recomputed to a new shape, Deviation changed,
# the helper killed, each 50 ms after the claim went out. 3 of 8 -> 14 of 14.
fc_add_gui_test(GuiDrainClaimStaleness_tests_run drain-claim-staleness.py
                --timeout 400)
# A shape that killed its mesh helper is not meshed here by the mesh levels
# nor kills another helper: one death, no mesh made here (register 425)
fc_add_gui_test(GuiKilledShapeLevelTwins_tests_run killed-shape-level-twins.py
                --timeout 400)
# A finer mesh that could not be made leaves the picture as it is: the bare
# copy landed as the exact mesh (register 1201)
fc_add_gui_test(GuiLevelMeshNotMade_tests_run level-mesh-not-made.py
                --timeout 400)
# Meshes finer than the memory allows: the helpers keep to it and the picture
# stays (register 1201). What a helper holds is read from /proc, or asked of
# Windows; not on macOS
if(CMAKE_SYSTEM_NAME STREQUAL "Linux" OR WIN32)
    fc_add_gui_test(GuiMeshesKeepToTheMemory_tests_run meshes-keep-to-the-memory.py
                    --timeout 600)
endif()
# The same ends with an instanced compound's leaves claimed (register 298
# step 3): Nest is [[A, B], [A moved]] (GT_NEST=nested)
fc_add_gui_test(GuiDrainClaimStalenessNested_tests_run drain-claim-staleness.py
                --timeout 400)
set_property(TEST GuiDrainClaimStalenessNested_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_NEST=nested")
# The drain claims an instanced compound's distinct leaves and meshes none of
# them itself; a leaf two objects share is claimed once; the claims go on
# screen first, judged against every visible 3D view (register 298 step 3)
fc_add_gui_test(GuiDrainClaimsInstancedLeaves_tests_run drain-claims-instanced-leaves.py
                --timeout 400)
# A GUI-thread wait on the mesh workers lets the GIL go (WorkerProcess.md
# sec 110): an open from Python with ProgressiveLoad off, a Python console
# observer, the claim's helper killed. The open took 121.11 s (the wait's
# cap) -> 0.65 s; 3 of 4 -> 4 of 4.
fc_add_gui_test(GuiPreMeshWaitReleasesGil_tests_run premesh-wait-releases-gil.py
                --timeout 300)
# A helper's owner thread that warns while a recompute held by the GIL
# waits on it, a Python console observer attached: the observer took the
# GIL on the owner thread and the application hung (register 839). The
# hook has the owner warn through the console and through Qt.
fc_add_gui_test(GuiServiceOwnerWarningNoHang_tests_run service-owner-warning-no-hang.py
                --timeout 120)
set_property(TEST GuiServiceOwnerWarningNoHang_tests_run APPEND PROPERTY ENVIRONMENT
             "FC_SERVICE_TEST_OWNER_WARNING=1")
# Leaving with a claim out (drain-claim-quit.py, one way per test): the
# script's exit hung, the GUI thread and a worker each waiting for the
# other -> 5.14 s, no helper left.
fc_add_gui_test(GuiDrainClaimQuitExit_tests_run drain-claim-quit.py --timeout 300)
set_property(TEST GuiDrainClaimQuitExit_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_QUIT_HOW=exit")
# Keys reach their widgets during a load's drain (DocumentLoad.md sec
# 15.1): the progress bar's filter acts only while a blocking sequence
# runs. Typed text '' -> 'abc'; keys and the window's close still
# swallowed during a blocking sequence.
fc_add_gui_test(GuiDrainInputReaches_tests_run drain-input-reaches.py --timeout 300)
# The main window's X during the drain: refused silently -> closed in 5.25 s.
fc_add_gui_test(GuiDrainClaimQuitClose_tests_run drain-claim-quit.py --timeout 300)
set_property(TEST GuiDrainClaimQuitClose_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_QUIT_HOW=close")
# Std_Quit is refused only while objects are still arriving (DocumentLoad.md
# sec 15.2's table): refused during the drain -> quit in 5.24 s (Std_Quit),
# 5.21 s (Ctrl+Q), 0.06 s (no claim out).
fc_add_gui_test(GuiDrainClaimQuitStdQuit_tests_run drain-claim-quit.py --timeout 300)
set_property(TEST GuiDrainClaimQuitStdQuit_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_QUIT_HOW=quit")
# An edit's slow rebuild keeps the old picture until its mesh lands: faded
# after the cue delay, unpickable (click, preselection, box), the tree still
# selecting; quick edits as before; superseded, saved and deleted while
# pending (register 298 step 2)
fc_add_gui_test(GuiEditRebuildPending_tests_run edit-rebuild-pending.py
                --timeout 600)
# A picture taken while an edit's rebuild is pending -- saveImage, a render
# dump, waitFrameComplete(settle=True) -- waits for it to land and shows the
# new shape; with exact detail held (an export) nothing goes pending
# (register 740; 727 was an export's frames of the step before). A
# mid-sized object (1506 faces) lands on the pool too (800 (A))
fc_add_gui_test(GuiCaptureWaitsForPendingRebuild_tests_run
                capture-waits-for-pending-rebuild.py
                --timeout 400)
# Register 1588: a picture saved right after a run of paints that each had a changed scene --
# an animation played, then paused -- is of the scene as it is, not of the last
# one painted: scored against the tree before, 7 checks of 13, each picture the
# last one painted
fc_add_gui_test(GuiPictureAfterARun_tests_run picture-after-a-run.py
                --timeout 200)
# A pending rebuild's landing builds its new picture on the pooled fill, the
# view pending until it applies: the landing's turn and the GUI thread's
# build under 60 ms on a 2306-face plate; a document closed mid-fill leaves
# nothing pending (register 740 (a))
fc_add_gui_test(GuiPendingLandingFillsOnPool_tests_run
                pending-landing-fills-on-pool.py
                --timeout 500)
# ... and does not wait for a worker to come free of the level builds: with the
# only one kept in a finer mesh, an edit's new picture is there within seconds
# of its mesh (register 1179)
fc_add_gui_test(GuiLandingFillNeedsNoFreeRunner_tests_run
                landing-fill-needs-no-free-runner.py
                --timeout 400)
# a pending rebuild's polls -- its tick, a picture's wait -- take its shape's
# faces and edges once, not once a poll (register 740 (c))
fc_add_gui_test(GuiPendingPollsWalkOnce_tests_run pending-polls-walk-once.py --timeout 300)
# the frames drawn while a picture waits for a pending rebuild are pipelined,
# not each waiting for its readback copy (register 740 (b)); the copy named,
# as the other readback rows have it; SKIP on plain GL
fc_add_gui_test(GuiPictureWaitFramesPipelined_tests_run picture-wait-frames-pipelined.py
                --timeout 300)
set_property(TEST GuiPictureWaitFramesPipelined_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0")
# a pending rebuild's landing does not capture the old picture again before
# its pooled fill applies; a face selected meanwhile is kept (register 740 (a))
fc_add_gui_test(GuiPendingLandingAdoptsFill_tests_run pending-landing-adopts-fill.py
                --timeout 300)
# Std_Quit with an instanced compound's leaves claimed (register 298 step 3)
fc_add_gui_test(GuiDrainClaimQuitStdQuitNested_tests_run drain-claim-quit.py --timeout 300)
set_property(TEST GuiDrainClaimQuitStdQuitNested_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_QUIT_HOW=quit" "GT_NEST=nested")
fc_add_gui_test(GuiDrainClaimQuitCtrlQ_tests_run drain-claim-quit.py --timeout 300)
set_property(TEST GuiDrainClaimQuitCtrlQ_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_QUIT_HOW=ctrlq")
fc_add_gui_test(GuiDrainClaimQuitNone_tests_run drain-claim-quit.py --timeout 300)
set_property(TEST GuiDrainClaimQuitNone_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_QUIT_HOW=none")
# ...and is still refused, by name, while they are: Std_Quit and the window's
# close from inside the restore. Passes before and after.
fc_add_gui_test(GuiQuitRefusedWhileRestoring_tests_run quit-refused-while-restoring.py
                --timeout 200)

# A load gives every object its first picture before it refines any
# (docs/DocumentLoad.md sec 18.11, the user's ruling of 2026-10-09: show
# every object, coarse or not, as soon as possible). The landing of an
# exact mesh rebuilds a visual that is already drawn, and ran between the
# builds of visuals that were not: it waits now while visuals are still
# being built, and the coarse mesh of a shape drawn as a box, which is a
# first picture, does not. 4 boxed solids, 60 of 992 faces and 60 spheres,
# everything asking for its exact mesh. Scored against the tree before,
# three runs: 5 checks of 6, 31 to 44 refinements landed before the
# drain's closing line, which came 7.8 to 8.5 s after the open began and
# comes after 5.8 to 5.9 s.
fc_add_gui_test(GuiFirstPictureFirst_tests_run first-picture-first.py
                --timeout 280)

# A shape drawn as a box gets its mesh in the background when it is out of
# view (docs/DocumentLoad.md sec 18.13). The level plan asked only for
# what the camera sees, so a shape a load had drawn as a bounding box
# stayed one until the camera turned to it. The plan asks for those too
# now, at leisure: behind everything asked for in view, their landings
# held while visuals are still being built. 3 boxed solids in view, 5 far
# to the right of what the saved camera shows, 40 of 992 faces and 20
# spheres; nothing moves the camera. Scored against the tree before, three
# runs: 7 checks of 9 each time, none of the 5 ever meshed.
fc_add_gui_test(GuiBoxesOutOfView_tests_run boxes-out-of-view.py
                --timeout 280)
# The same load with Render/CoarseDeferAtLeisure off: the 5 stay boxes.
fc_add_gui_test(GuiBoxesOutOfViewOff_tests_run boxes-out-of-view.py
                --timeout 280)
set_property(TEST GuiBoxesOutOfViewOff_tests_run APPEND PROPERTY
             ENVIRONMENT "GT_LEISURE=0")

# ...and one asked for at leisure moves to the front when the camera turns
# to it (docs/DocumentLoad.md sec 18.13): the plan that sees it turns its
# ask into one for the view, and the job it already has goes ahead of the
# ones still at leisure. One sphere in view, 8 plates of 1100 holes out of
# it (1.2 s each to mesh), one worker; the camera is fitted to the last
# plate as soon as a plan has asked for them. Its mesh is in second, 2.9 s
# after the open began, one plate being in the worker's hands already.
# Checked by taking the move out, two runs: 9 checks of 10, the plate's
# mesh in seventh and eighth of 8, after 8.9 and 10.3 s.
fc_add_gui_test(GuiBoxesOutOfViewTurn_tests_run boxes-out-of-view-turn.py
                --timeout 280)

# While one document loads, the active view's document goes on refining,
# and of two documents filling in at once the one in front is filled in
# first (docs/DocumentLoad.md sec 18.15, the user's ruling: priority to
# the active view and to the later opened document). Any document's load
# held every document's refinements, and the visual drain split its slice
# evenly. Four sequences over documents of 40, 80 and 20 solids of 992
# faces. Scored against the tree before, three runs: 6 checks of 9 where
# it counts -- none of the active document's refinements landed while the
# other filled in, the earlier load built 24 to 33 visuals while the later
# opened built its 20, and with the earlier one's view active it was
# still through last.
# Alone it takes four minutes on one computer, and ten and a half on another.
fc_add_gui_test(GuiHoldPerDocument_tests_run hold-per-document.py
                --timeout 1200)

# An addon's module that calls FreeCADGui at import loads in a worker, and
# what a worker cannot make faithfully is made here, said in the Report view
# (docs/WorkerProcess.md sec 72). scanner.FCStd's OpticsWorkbench objects
# failed to restore in the worker's copy (Gui.addCommand at import), and the
# worker recomputed them without their code. Mod/Test/WorkerGuiProbe.py does
# what OpticalObject.py and Ray.py do; with OpticsWorkbench under GT_ADDONS,
# a ray on a mirror too.
fc_add_gui_test(GuiAddonGuiByWorker_tests_run addon-gui-by-worker.py
                --timeout 300)
# The Refresh button grey exactly when Std_Refresh cannot recompute, kept in
# step with each change of that (docs/WorkerProcess.md sec 103)
fc_add_gui_test(GuiRefreshGreyWhenBlocked_tests_run refresh-grey-when-blocked.py
                --timeout 400)
# Its OpticsWorkbench part runs where a box has the addon: FC_TEST_OPTICS_MOD
# names a Mod folder holding it as a real folder (a symlink inside it is
# refused by the Proxy rule, Base::Type::moduleAllowed), made as
# docs/Testing.md says. Empty, that part skips with its reason.
set(FC_TEST_OPTICS_MOD "" CACHE PATH
    "A Mod folder holding OpticsWorkbench (the user's fork, branch dev) for GuiAddonGuiByWorker")
if(FC_TEST_OPTICS_MOD)
    set_property(TEST GuiAddonGuiByWorker_tests_run APPEND PROPERTY ENVIRONMENT
                 "GT_ADDONS=${FC_TEST_OPTICS_MOD}")
endif()

# Every built-in object of the install's documents is recomputed by a worker
# (docs/WorkerProcess.md sec 73): Mod/Test/TestWorkerBuiltIns.py's sweep in
# the GUI, every FCStd under the home opened, touched and recomputed by a
# worker with Workers/NoteGuiUp on; no built-in object made here or taken
# back. About 90 s.
fc_add_gui_test(GuiBuiltinsByWorker_tests_run builtins-by-worker.py
                --timeout 1200)

# A document with a Draft BSpline opens again in the GUI: RotationPy's
# inverted() and isSame() were not const, so obj.Placement.Rotation.inverted()
# in the wire view's updateData of Shape wrote the placement back, which
# moved the shape, which called updateData of Shape again -- a stack
# overflow opening draft_test_objects.FCStd or EngineBlock.FCStd.
fc_add_gui_test(GuiDraftBSplineReopen_tests_run draft-bspline-reopen.py
                --timeout 300)

# Draft_Offset follows the pointer (769): Shape.Edges is a Part.ShapeList,
# and findPerpendicular told a list of edges from a shape with
# isinstance(edges, list), so the command never had a direction.
fc_add_gui_test(GuiDraftOffsetPointer_tests_run draft-offset-pointer.py
                --timeout 180)

# Draft's Snapper took the objects it remembers by name from the active
# document and in their own group's coordinates: in a part that is moved, or
# for an object of another file, the point was somewhere else (1746).
fc_add_gui_test(GuiSnapPlacesInAssembly_tests_run snap-places-in-assembly.py
                --timeout 240)

# A line drawn with Draft is one undo step, and one that was cancelled is
# none (770): the commands' preview object was a step of its own, which stood
# under the line's and ended what could be redone.
fc_add_gui_test(GuiDraftOneUndoStep_tests_run draft-one-undo-step.py
                --timeout 300)

# What a tool of Draft, BIM or CAM shows while it runs is in no file saved
# then, in no undo step, and does not modify the document (1232).
fc_add_gui_test(GuiToolPreviewsNotSaved_tests_run tool-previews-not-saved.py
                --timeout 300)

# Trimex cancelled leaves no object and no step, and done it is one step, which
# one Undo takes back whole (1292): it made a "Face" as soon as it began.
fc_add_gui_test(GuiDraftTrimexOneStep_tests_run draft-trimex-one-step.py
                --timeout 240)

# What built-in code does to views in its execute() is the same made by a
# worker as made here (docs/WorkerProcess.md sec 73): Mod/Test/
# WorkerViewProbe.py shows and hides a base, takes its size from a view
# property, redraws its view and calls its view proxy. The census -- App
# and view Visibility, the mode switch, display mode, per-view entries --
# compared after the same recompute here and by a worker, with a per-view
# hide and a TempoVis hide in each.
fc_add_gui_test(GuiViewsByWorker_tests_run views-by-worker.py
                --timeout 300)

# A session without worker processes says so once, in the status bar
# (docs/WorkerProcess.md sec 89): Std_Refresh with Workers/Command a program
# that is not there is done here, as before, and now said, with the reason.
fc_add_gui_test(GuiWorkersUnavailableSaid_tests_run workers-unavailable-said.py
                --timeout 300)

# Std_Export writes a STEP file in a worker by default, the design as it was
# asked for, and here when ExportCommand is off, its colours the worker's
# (docs/WorkerProcess.md sec 24). Written with the export, never registered
# until sec 89's run found it.
fc_add_gui_test(GuiExportByWorker_tests_run export-by-worker.py
                --timeout 300)
# Std_Export of a mesh there is not the memory for: a box that names the object,
# by a worker and here, and the file that was there kept (register 1203)
fc_add_gui_test(GuiExportTooFine_tests_run export-too-fine.py
                --timeout 400)
# A mesh export is of the part alone, not of what the view had meshed (register 1218)
fc_add_gui_test(GuiExportAfterTheView_tests_run export-after-the-view.py
                --timeout 300)
# A file of the document's folder that another program changed (register 1097)
fc_add_gui_test(GuiFolderFileChangedOutside_tests_run folder-file-changed-outside.py
                --timeout 180)
# Save pressed while the document is computed cannot take that in, and says so
fc_add_gui_test(GuiSaveInARecomputeIsRefused_tests_run save-in-a-recompute-is-refused.py
                --timeout 180)
# Files of the folder that cannot be read any more: asked whether to save without (1451)
fc_add_gui_test(GuiSaveWithoutUnreadableFiles_tests_run save-without-unreadable-files.py
                --timeout 180)

# Part_CheckGeometry checks in a worker, by default, and here when the setting
# says no; the panel lists the same either way.
fc_add_gui_test(GuiCheckByWorker_tests_run
                check-by-worker.py
                --timeout 180)

# An object whose recompute crashes a worker process costs the worker, not the
# application (docs/WorkerProcess.md sec 34).
fc_add_gui_test(GuiCrashIsolatedByWorker_tests_run
                crash-isolated-by-worker.py
                --timeout 180)

# What a worker says through its Console is said here, in the Report view, the
# worker named.
fc_add_gui_test(GuiMessagesByWorker_tests_run
                messages-by-worker.py
                --timeout 180)

# A worker's recompute whose put-in the user stops (docs/WorkerProcess.md sec
# 77, sec 78).
fc_add_gui_test(GuiPutinStoppedByWorker_tests_run
                putin-stopped-by-worker.py
                --timeout 180)

# Std_Refresh hands the recompute to a worker, by default, and not when the
# setting says no.
fc_add_gui_test(GuiRefreshByWorker_tests_run
                refresh-by-worker.py
                --timeout 180)

# A field refuses the decimal sign that is not the one set, and what it cannot
# read, on Enter and on leaving, with a sentence under it (register 1727)
fc_add_gui_test(GuiFieldsRefuseTheOtherSign_tests_run
                fields-refuse-the-other-sign.py
                --timeout 300)

# A field without a unit of its own takes the unit of the property it is bound to:
# the panels are opened and each such field typed into (register 1743)
fc_add_gui_test(GuiBoundFieldsTakeThePropertyUnit_tests_run
                bound-fields-take-the-property-unit.py
                --timeout 300)
# ... and those bound to none have one of their own: TechDraw's line, circle, centre
# line, hatch and text panels, a simulation's times (register 1743)
fc_add_gui_test(GuiUnboundFieldsHaveTheirUnit_tests_run
                unbound-fields-have-their-unit.py
                --timeout 300)

# The older field leaves a formula as it is, shown, gone through and left, with
# German numbers too (register 1733)
fc_add_gui_test(GuiFormulaInAnOlderField_tests_run
                formula-in-an-older-field.py
                --timeout 200)

# A formula is typed and shown by the number setting, and stored with points
# (register 1730)
fc_add_gui_test(GuiFormulasByTheNumberSetting_tests_run
                formulas-by-the-number-setting.py
                --timeout 200)

# A sheet's cells by the number setting, and what is refused in them (register 1730)
fc_add_gui_test(GuiSheetsByTheNumberSetting_tests_run
                sheets-by-the-number-setting.py
                --timeout 200)

# The same from a browser: a field's formula and a sheet's cells (register 1730)
fc_add_gui_test(GuiServeFormulasByTheNumberSetting_tests_run
                serve-formulas-by-the-number-setting.py
                --timeout 200)

# ... and a value a field's menu keeps is the same one in another language
fc_add_gui_test(GuiSavedValuesInAnotherLanguage_tests_run
                saved-values-in-another-language.py
                --timeout 200)

# A field nobody typed in gives back the value it was given, not the digits it
# shows (register 1732)
fc_add_gui_test(GuiFieldsGiveBackTheirValue_tests_run
                fields-give-back-their-value.py
                --timeout 300)

# A length a worker writes into a label has the program's decimal sign
# (register 1726)
fc_add_gui_test(GuiNumbersByWorker_tests_run numbers-by-worker.py
                --timeout 240)

# What a worker makes of an App::Part has every solid the window's has, a Draft
# dimension on one or not (register 1286).
fc_add_gui_test(GuiPartListByWorker_tests_run
                part-list-by-worker.py
                --timeout 240)

# A PartDesign::Split's solid, named through the Body (Body.Split_i1.), is
# found under its Split in the tree: the case the Split's dependency
# direction was turned for (8ce366738c). The tree also looks at who claims
# the solid, not only at the solid's in-list.
fc_add_gui_test(GuiSplitSolidTreeItem_tests_run split-solid-tree-item.py
                --timeout 300)

# A Split's solids in the GUI by events, with the solids depending on the
# Split: a drag onto another Body refused, the active solid switched, one
# solid deleted (made again, and no "might break" question) and the Split
# deleted with its solids.
fc_add_gui_test(GuiSplitSolidEvents_tests_run split-solid-events.py
                --timeout 300)

# The tree syncs a selection of many objects in one step (DocumentItem::
# selectInOne()): exactly their items selected, one itemSelectionChanged
# rather than one per item, the current item and the round trip as before.
fc_add_gui_test(GuiTreeSelectInOne_tests_run tree-select-in-one.py
                --timeout 300)

# An object shown in several places (a group, and two links to it) is found
# under the parent its selection names, now that findItem() looks it up
# among its own items (childItemsOf()) rather than walking the children.
fc_add_gui_test(GuiTreeFindUnderParent_tests_run tree-find-under-parent.py
                --timeout 300)

# A slice of a progressive load is not charged for the frame drawn inside
# it, and grows with what the event loop costs (docs/DocumentLoad.md sec
# 18.16). Both drains worked a fixed budget and then gave the thread back
# for a frame -- which is drawn when the next slice steps its progress
# bar, inside the slice. The slice paid for it out of its budget and gave
# up after one object, and a frame that is dear left the load a small
# share of the thread. A slice leaves out what it yields now, and may run
# as long as the event loop took, up to five budgets. 2400 solids, a
# budget of 10 ms, loaded as they are and with a frame of 120 ms that the
# script draws where a frame is drawn. Scored against the tree before,
# three runs: 10 checks of 12, the two drains through after 10.1 to
# 10.6 s and 25.4 to 26.3 s in 62 to 65 and 103 to 105 slices, saying
# they had spent 3.0 and 7.7 to 8.0 s on 0.5 and 0.9 s of work; after,
# 3.3 to 3.5 s and 6.7 to 7.0 s in 12 to 13 and 16 to 17.
fc_add_gui_test(GuiDrainTurnGrows_tests_run drain-turn-grows.py
                --timeout 400)

# A frame takes in a bounded number of the edge and point sets that are
# not on the GPU yet, and the rest in the frames after
# (docs/DocumentLoad.md sec 18.17). The frame after a load took in every
# set the load had held back whose faces were exact by then -- 14613 on
# the flattened reference assembly, one call of 8.7 s into the driver.
# 1200 boxes opened whole with every mesh exact, a frame allowed 100
# sets: the edges come in a hundred a frame over 12 frames, a frame that
# holds some back says it is not a finished picture, and the view comes
# to one. With the bound not set (GT_SET=0), which is the way it was: 3
# checks of 6, all 1200 in the first frame.
fc_add_gui_test(GuiElementTakeIn_tests_run element-take-in.py
                --timeout 300)

# Making a view the active window makes its cell the view area's active
# cell and brings the keyboard with it (docs/SplitViews.md sec 21): right
# after "create new view" the first view can be clicked back into; with
# one cell clicked into and the other then made the active window,
# "maximize view cell" maximizes that other cell, a click back into the
# first makes it the active view, and the main window activated again
# keeps the active view. The clicks are the real pointer's (XTEST). On the
# tree before, 4 of the 8 checks.
fc_add_gui_test(GuiActiveViewActiveCell_tests_run active-view-active-cell.py
                --timeout 200)
# ... and a view opened or made active while another window has the keyboard
# still is the active one when the main window has it back (register 1210)
fc_add_gui_test(GuiOpenedViewStaysActive_tests_run opened-view-stays-active.py --timeout 120)

# A file opened through a command arrives whole: File > Open and the recent
# list run the load under the command's own UserEditGuard, the load marks
# its document as filling, and every object of the file was refused.
fc_add_gui_test(GuiOpenThroughCommand_tests_run
                open-through-command.py
                --timeout 180)

# The status bar's view dimension says a shared unit once, "100 x 80 mm",
# and keeps both where the sides differ.
fc_add_gui_test(GuiStatusDimensionText_tests_run
                status-dimension-text.py
                --timeout 120)

# A tip shows its whole icon and keeps its own pictures: a tip of two lines
# cut its icon's last rows off, and the first picture of the navigation
# styles' table was taken for the tip's icon.
fc_add_gui_test(GuiToolTipIconAndImages_tests_run
                tooltip-icon-and-images.py
                --timeout 180)

# Switching the custom title bar on a maximized window leaves it in one
# place: on Windows the frame change left Qt 8 px away from where the
# system had the client area, and the normal placement crept off the screen.
fc_add_gui_test(GuiTitleBarSwitchMaximized_tests_run
                titlebar-switch-maximized.py
                --timeout 180)

# A view on a read-back backend shows the frame that was drawn
# (Render/ReadbackFrameMode): a highlight, a wheel zoom and a new size
# came with the next redraw. The waiting itself is only claimed where the
# backend reads its frame back, which OpenGL -- the default here wherever
# Vulkan cannot share its frame, xvfb among them -- does not; the pictures
# are claimed everywhere.
# The frame an instant turn (navigation animation off) draws is lit for the
# camera it turned to, not the one before: the picture it is left with is the
# same view redrawn (register 845)
fc_add_gui_test(GuiInstantTurnLight_tests_run instant-turn-light.py --timeout 240)
# A second start does not compile the shaders the first one did: the render
# engine's shader cache carries them over, the drivers' own caches off; the
# first selection's paint 0.4-0.6 s cold on an RTX 3060 (register 847). On a
# renderer that compiles fast there is nothing to carry: SKIP; and on a
# backend that never calls the cache, Direct3D 11 and Metal (register 866)
fc_add_gui_test(GuiShaderCacheWarmStart_tests_run shader-cache-warm-start.py --timeout 600)
# The link commands' test does not make the tree catch up when nothing is
# selected: with 3000 objects pending the ask runs no tree update and takes
# under 20 ms, and the commands still apply to a selection in a group
# (register 840; 0.46 s for 18,000 objects after a load before)
fc_add_gui_test(GuiLinkCommandsNoTreeFlush_tests_run link-commands-no-tree-flush.py --timeout 300)
# A frame of a big scene does not pay for the element-dependency gate's sets
# when nothing changed: during an orbit of 6000 Part features the gate's walk
# costs under 0.5 ms a frame (5.9 ms before), and a fresh publish draws the
# same picture (register 851)
fc_add_gui_test(GuiElementGateFrameCost_tests_run element-gate-frame-cost.py --timeout 900)
# The tree makes the items of many new objects in slices: 8000 objects made
# at once and no tree update pass of 100 ms or more (0.2 s in one pass before),
# children made before their group still under it, and a synchronous flush
# (getSelection) still complete (register 840)
fc_add_gui_test(GuiTreeItemsInSlices_tests_run tree-items-in-slices.py --timeout 600)
fc_add_gui_test(GuiReadbackFrameMode_tests_run
                readback-frame-mode.py
                --timeout 300)
# The same on Vulkan, whose frame is copied back: OpenGL's, the default under Xvfb, is not, and
# half of the claims are not asked there. Without Vulkan it is the row above once more
if(UNIX AND NOT APPLE)
    fc_add_gui_test(GuiReadbackFrameModeVulkan_tests_run readback-frame-mode.py --timeout 300)
    set_property(TEST GuiReadbackFrameModeVulkan_tests_run APPEND PROPERTY
                 ENVIRONMENT "GT_RENDER_TYPE=bgfx - Vulkan" "FC_BGFX_READBACK_SHARE=0")
endif()
# And on the copy route with a GPU as slow as an Intel iGPU's can be
# (FC_BGFX_READBACK_LATENCY_MS): the frame that settles after an animation or
# a resize lands its picture (register 800).
fc_add_gui_test(GuiReadbackFrameMode_copyslow_tests_run
                readback-frame-mode.py
                --timeout 400)
set_property(TEST GuiReadbackFrameMode_copyslow_tests_run APPEND PROPERTY ENVIRONMENT
             "FC_BGFX_READBACK_SHARE=0;FC_BGFX_READBACK_LATENCY_MS=200")
# And with the polled reads off, where a copy under way at a size the view has
# left is waited out and dropped, and the renderer says so (register 1506).
fc_add_gui_test(GuiReadbackFrameMode_copypoll0_tests_run
                readback-frame-mode.py
                --timeout 400)
set_property(TEST GuiReadbackFrameMode_copypoll0_tests_run APPEND PROPERTY ENVIRONMENT
             "FC_BGFX_READBACK_SHARE=0;FC_BGFX_READBACK_POLL=0")
# On the copy route a paint waits for its frame's copy 10 ms at most; then it shows
# the newest that is back, and a paint that only presents the copy catches the view up
# when it lands (register 800). With each copy made to take 500 ms, well over what a
# paint of an edit costs by itself (up to 270 ms here); as fast as they are; and with
# the polled reads off, where the paint waits as long as the copy takes.
fc_add_gui_test(GuiReadbackCopyNoWait_tests_run
                readback-copy-no-wait.py --timeout 240)
set_property(TEST GuiReadbackCopyNoWait_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0;FC_BGFX_READBACK_LATENCY_MS=500")
fc_add_gui_test(GuiReadbackCopyNoWait_noknob_tests_run
                readback-copy-no-wait.py --timeout 240)
set_property(TEST GuiReadbackCopyNoWait_noknob_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0")
fc_add_gui_test(GuiReadbackCopyNoWait_poll0_tests_run
                readback-copy-no-wait.py --timeout 240)
set_property(TEST GuiReadbackCopyNoWait_poll0_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0;FC_BGFX_READBACK_LATENCY_MS=500;FC_BGFX_READBACK_POLL=0;GT_EXPECT_WAIT=1")
# And who waits for a complete frame (waitFrameComplete) has it in the window after: with
# copies that take 500 ms, and as fast as they are (register 1638).
fc_add_gui_test(GuiWaitFrameShown_tests_run
                wait-frame-shown.py --timeout 240)
set_property(TEST GuiWaitFrameShown_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0;FC_BGFX_READBACK_LATENCY_MS=500")
fc_add_gui_test(GuiWaitFrameShown_noknob_tests_run
                wait-frame-shown.py --timeout 240)
set_property(TEST GuiWaitFrameShown_noknob_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0")
# And a picture Qt takes of the view itself (grab(), grabFramebuffer(), a parent's) is of the
# scene as it is, with copies that take 500 ms and as fast as they are (register 1668).
fc_add_gui_test(GuiGrabShowsItsFrame_tests_run
                grab-shows-its-frame.py --timeout 240)
set_property(TEST GuiGrabShowsItsFrame_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0;FC_BGFX_READBACK_LATENCY_MS=500")
fc_add_gui_test(GuiGrabShowsItsFrame_noknob_tests_run
                grab-shows-its-frame.py --timeout 240)
set_property(TEST GuiGrabShowsItsFrame_noknob_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0")
# And once a picture is saved the view has its navigation cube and its background back,
# with copies that take 200 ms and as fast as they are (register 1630).
fc_add_gui_test(GuiReadbackChromeAfterPicture_tests_run
                readback-chrome-after-picture.py --timeout 240)
set_property(TEST GuiReadbackChromeAfterPicture_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0;FC_BGFX_READBACK_LATENCY_MS=200")
fc_add_gui_test(GuiReadbackChromeAfterPicture_noknob_tests_run
                readback-chrome-after-picture.py --timeout 240)
set_property(TEST GuiReadbackChromeAfterPicture_noknob_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0")
# A view left alone after one change refines its picture by itself and then is quiet, with
# frames shared with the window and with copies (register 1682).
fc_add_gui_test(GuiStillViewIsRefined_tests_run
                still-view-is-refined.py --timeout 240)
fc_add_gui_test(GuiStillViewIsRefined_copies_tests_run
                still-view-is-refined.py --timeout 240)
set_property(TEST GuiStillViewIsRefined_copies_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0")
# A picture taken in the line after a render setting changed has the change, by each way to
# take one (register 1678).
fc_add_gui_test(GuiPictureHasTheSettings_tests_run
                picture-has-the-settings.py --timeout 300)
fc_add_gui_test(GuiPictureHasTheSettings_copies_tests_run
                picture-has-the-settings.py --timeout 300)
set_property(TEST GuiPictureHasTheSettings_copies_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0")
# A view closed by an event handled while something waits for its picture: the wait ends in
# an error that says so, with a render backend and without (register 1640).
fc_add_gui_test(GuiViewClosedWhileWaited_tests_run
                view-closed-while-waited.py --timeout 300)
fc_add_gui_test(GuiViewClosedWhileWaited_nobackend_tests_run
                view-closed-while-waited.py --timeout 240)
set_property(TEST GuiViewClosedWhileWaited_nobackend_tests_run APPEND PROPERTY
             ENVIRONMENT "GT_BACKEND=none")
# ... and what must not come of it, a view one picture behind: after a stream of
# pointer moves the last picture is there within a second, 200 times. The copies as
# fast as they are, about as slow as the wait is long, and much slower.
fc_add_gui_test(GuiReadbackHoverLastPicture_tests_run
                readback-hover-last-picture.py --timeout 400)
set_property(TEST GuiReadbackHoverLastPicture_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0")
fc_add_gui_test(GuiReadbackHoverLastPicture_bound_tests_run
                readback-hover-last-picture.py --timeout 400)
set_property(TEST GuiReadbackHoverLastPicture_bound_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0;FC_BGFX_READBACK_LATENCY_MS=11")
fc_add_gui_test(GuiReadbackHoverLastPicture_slow_tests_run
                readback-hover-last-picture.py --timeout 400)
set_property(TEST GuiReadbackHoverLastPicture_slow_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0;FC_BGFX_READBACK_LATENCY_MS=200")
# A split view's canvas does not catch up, so its paint waits for its copy.
fc_add_gui_test(GuiReadbackSplitLastPicture_tests_run
                readback-split-last-picture.py --timeout 240)
set_property(TEST GuiReadbackSplitLastPicture_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0;FC_BGFX_READBACK_LATENCY_MS=200")
# A Vulkan view whose widget GL can import its textures shares them instead
# of copying (docs/DeviceAdoption.md section 16): the report says so, and a
# still view, a new size and a stopped spin each hold the backend's picture.
# SKIP where the widget's GL lacks GL_EXT_memory_object_fd/_semaphore_fd.
# On Windows the same claims on Direct3D 11 (section 17).
fc_add_gui_test(GuiReadbackShare_tests_run readback-share.py --timeout 300)
# Each Direct3D 11 route named in turn (section 17), and the fall-back to
# the copy when FC_BGFX_ADAPTER puts Direct3D 11 on the integrated GPU
# (Intel, 0x8086) of a hybrid laptop whose GL is on the other one, a route
# named; that row says SKIP where both end up on one adapter. All three say
# SKIP off Windows. Spelled out, not a foreach: the Windows suite
# (scripts/gui-test-suite.py) reads names as written.
fc_add_gui_test(GuiReadbackShare_nvdx_tests_run readback-share.py --timeout 300)
set_property(TEST GuiReadbackShare_nvdx_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=nvdx")
fc_add_gui_test(GuiReadbackShare_memobj_tests_run readback-share.py --timeout 300)
set_property(TEST GuiReadbackShare_memobj_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=memobj")
fc_add_gui_test(GuiReadbackShare_otheradapter_tests_run readback-share.py --timeout 300)
set_property(TEST GuiReadbackShare_otheradapter_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_ADAPTER=0x8086;GT_SHARE_EXPECT=copy;FC_BGFX_READBACK_SHARE=nvdx")
# A picture taken on a direct-sharing route lands in the paint that draws
# it, as on the copy: no more paints a still picture or an exported frame
# than the copy takes (799). A row per route, the copy's included; the
# default row is Vulkan's on Linux and Metal's on macOS. Spelled out for
# the Windows suite, as above.
fc_add_gui_test(GuiReadbackShareCapturePaints_copy_tests_run
                readback-share-capture-paints.py --timeout 180)
set_property(TEST GuiReadbackShareCapturePaints_copy_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=0")
fc_add_gui_test(GuiReadbackShareCapturePaints_default_tests_run
                readback-share-capture-paints.py --timeout 180)
fc_add_gui_test(GuiReadbackShareCapturePaints_nvdx_tests_run
                readback-share-capture-paints.py --timeout 180)
set_property(TEST GuiReadbackShareCapturePaints_nvdx_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=nvdx")
fc_add_gui_test(GuiReadbackShareCapturePaints_memobj_tests_run
                readback-share-capture-paints.py --timeout 180)
set_property(TEST GuiReadbackShareCapturePaints_memobj_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_READBACK_SHARE=memobj")
# Vulkan is the Linux default and steps down to OpenGL where it cannot
# share its frame or does not come up; a backend named in the
# preferences is obeyed. One row per case (the script's docstring), each
# written out: scripts/gui-test-suite.py reads this file by itself and follows
# no loop (register 1058).
fc_add_gui_test(GuiVulkanDefault_default_tests_run vulkan-default.py --timeout 300)
set_property(TEST GuiVulkanDefault_default_tests_run APPEND PROPERTY
             ENVIRONMENT "GT_VK_CASE=default")
fc_add_gui_test(GuiVulkanDefault_novulkan_tests_run vulkan-default.py --timeout 300)
set_property(TEST GuiVulkanDefault_novulkan_tests_run APPEND PROPERTY
             ENVIRONMENT "GT_VK_CASE=novulkan")
fc_add_gui_test(GuiVulkanDefault_named_tests_run vulkan-default.py --timeout 300)
set_property(TEST GuiVulkanDefault_named_tests_run APPEND PROPERTY
             ENVIRONMENT "GT_VK_CASE=named")
fc_add_gui_test(GuiVulkanDefault_namedgl_tests_run vulkan-default.py --timeout 300)
set_property(TEST GuiVulkanDefault_namedgl_tests_run APPEND PROPERTY
             ENVIRONMENT "GT_VK_CASE=named-gl")
# The named cases start from a profile that names the backend, as a user's
# saved choice reaches the start (GT_SEED_CFG).
set_property(TEST GuiVulkanDefault_named_tests_run APPEND PROPERTY ENVIRONMENT
             "FC_BGFX_READBACK_SHARE=0"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/vulkan-default-named-vulkan.user.cfg")
set_property(TEST GuiVulkanDefault_namedgl_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/vulkan-default-named-gl.user.cfg")
# No Vulkan driver: the loader is pointed at a manifest that does not
# exist (VK_DRIVER_FILES, and VK_ICD_FILENAMES for older loaders).
set_property(TEST GuiVulkanDefault_novulkan_tests_run APPEND PROPERTY ENVIRONMENT
             "VK_DRIVER_FILES=/nonexistent/no-vulkan-driver.json"
             "VK_ICD_FILENAMES=/nonexistent/no-vulkan-driver.json")

# What a theme leaves dark on dark: the custom title bar's buttons, a check
# box's edge, the navigation icon, a spreadsheet's text, the report view's
# older lines -- in Dark, in Light after it and in Dark again.
fc_add_gui_test(GuiThemeSwitchContrast_tests_run
                theme-switch-contrast.py
                --timeout 240)

# A report view line that stands in for repeats has its mark in the margin:
# no underline, the text in line with the others, and the mark -- not the
# line -- is what a click unfolds.
fc_add_gui_test(GuiReportFoldMark_tests_run
                report-fold-mark.py
                --timeout 120)

# OK in the preferences on a profile that never changed anything stores, for
# every setting with a definition, the definition's default and its type:
# a page showing another default, or clamping one to a spin box's range,
# changed the setting behind the user's back.
fc_add_gui_test(GuiPreferencesOkKeepsDefaults_tests_run
                preferences-ok-keeps-defaults.py
                --timeout 180)

# BIM's IFC export page shows "Export FreeCAD groups" (a
# Gui::PrefCheckableGroupBox) and the check box in it, as stored, and OK
# stores what they are set to: the fork had no such widget, and the box and
# its check box were not made at all.
fc_add_gui_test(GuiBimIfcExportGroupsPreference_tests_run
                bim-ifc-export-groups-preference.py
                --timeout 180)

# The report view follows its newest line unless told not to: "Go to end"
# is on for a profile that never stored it, and still a choice.
fc_add_gui_test(GuiReportGoToEnd_tests_run
                report-go-to-end.py
                --timeout 120)

# OK in the preferences with nothing changed sets no stylesheet again,
# activates no language again, and a key stored with the value it had
# while unset is no change of the thing it names; a real change still
# arrives.
fc_add_gui_test(GuiPreferencesOkReappliesNothing_tests_run
                preferences-ok-reapplies-nothing.py
                --timeout 240)

# Every theme sets TechDraw's preselection colour: Classic stored one and
# Dark and Light did not mention the key, so after Classic a switch left
# TechDraw yellow under a blue 3D view.
fc_add_gui_test(GuiThemeOwnsTechDrawPreselect_tests_run
                theme-owns-techdraw-preselect.py
                --timeout 180)

# A menu is see-through only when a menu sheet was chosen: the menus that
# pop up over the 3D view are shared with the main menu, and Tools >
# Command history came up see-through whenever a theme had a stylesheet.
fc_add_gui_test(GuiMenuSeeThroughIsAChoice_tests_run
                menu-see-through-is-a-choice.py
                --timeout 180)

# Bringing the omni search up for the first time makes no command's icon:
# the completers' lists are laid out with the box's own delegate, not the
# stock one that reads every row's icon to size it.
fc_add_gui_test(GuiOmniSearchFirstBringUp_tests_run
                omni-search-first-bring-up.py
                --timeout 120)

# Switching anti-aliasing on gives the view multisampled targets: a
# multisampled depth cannot be read as a texture, and built that way every
# MSAA view lost its framebuffer and fell back to none for the session.
fc_add_gui_test(GuiMsaaReachesTheView_tests_run
                msaa-reaches-the-view.py
                --timeout 180)

# A line weighs the width it was asked for, fractions included, at every
# angle, multisampled or not: what the coverage of fs_fc_line is for.
fc_add_gui_test(GuiLineWeightIsItsWidth_tests_run
                line-weight-is-its-width.py
                --timeout 180)

# The report view's settings are behind ReportViewParams: listed by the
# omni search, one default each, followed at once -- and "Record critical
# messages" no longer switches normal messages off.
fc_add_gui_test(GuiReportViewSettings_tests_run
                report-view-settings.py
                --timeout 180)

# register 1499: the translations of App and Base were built into nothing
fc_add_gui_test(GuiTranslationsAreInTheProgram_tests_run translations-are-in-the-program.py)

# register 1486: the number of a Part measurement was drawn by the render engine and by Coin on top
fc_add_gui_test(GuiPartMeasureDrawnOnce_tests_run part-measure-drawn-once.py)

# Part's measurements follow their settings at once: the colours and the
# font of the 3D dimensions are behind PartGui's PartParams, and a change
# rebuilds the measurements on screen.
fc_add_gui_test(GuiPartMeasureSettings_tests_run
                part-measure-settings.py
                --timeout 180)

# The settings of Preferences/General are behind GeneralParams: listed by
# the omni search, the page's tool tip icon size stored where it is read,
# and "apply preferences at once" applying itself at once.
fc_add_gui_test(GuiGeneralSettings_tests_run
                general-settings.py
                --timeout 180)

# The preferences opened and cancelled with nothing touched write no
# setting and ask nothing: a page that sets a widget after its restore
# stores the key when preferences are applied at once, and the dialog took
# the dock windows' own layout being saved for a change to revert. With
# every workbench loaded, every page visited asks nothing either -- Cancel
# asks about a change the user made, not about a default a page stored --
# and a change of each kind of widget still asks.
fc_add_gui_test(GuiPreferencesCancelAsksNothing_tests_run
                preferences-cancel-asks-nothing.py
                --timeout 420)

# The main window's and the theme's settings are behind MainWindowParams
# and ThemeParams: listed by the omni search, the accent colours with one
# default each wherever one is needed, and the global tool bar area
# followed when it alone changes.
fc_add_gui_test(GuiMainWindowSettings_tests_run
                mainwindow-settings.py
                --timeout 180)

# The notification area's settings are behind NotificationAreaParams:
# listed by the omni search, and the area still follows its switch at once.
fc_add_gui_test(GuiNotificationAreaSettings_tests_run
                notification-area-settings.py
                --timeout 180)

# register 648: a TechDraw command with no page to put its result on waits for one -- a click
# in a page's window or a page picked in the tree -- in place of the page dialog
fc_add_gui_test(GuiTdWaitForPage_tests_run td-wait-for-page.py
                --timeout 300)
# Import Edge Labels draws every label it makes at its place at once: the last one
# stood at the page's corner, off the sheet
fc_add_gui_test(GuiTdImportEdgeLabelsDrawn_tests_run td-import-edge-labels-drawn.py --timeout 200)
# register 641: a message the notification area folds into an earlier one gets a real
# bubble, and none while the bubbles are off; no bubble comes up empty
fc_add_gui_test(GuiNotificationFoldedRepeatBubbles_tests_run notification-folded-repeat-bubbles.py
                --timeout 120)
# register 907: a notification deleted while its bubble is up is not written to when the
# bubble's time is over, and the list's Delete takes what is selected then
fc_add_gui_test(GuiNotificationDeletedWhileShown_tests_run notification-deleted-while-shown.py
                --timeout 120)
# register 640: the Report view does not pop up for a warning or an error the notification
# area shows a bubble for; anything with no bubble still pops it
fc_add_gui_test(GuiReportViewQuietWhenBubbled_tests_run report-view-quiet-when-bubbled.py
                --timeout 120)
# register 1313: a notice is wholly on one screen with the main window hanging over the
# screen's edge, the bell off it or a sliver left on it
fc_add_gui_test(GuiNotificationOnTheScreen_tests_run notification-on-the-screen.py
                --timeout 120)

# A Qt warning or critical in a logging category of its own (qt.qpa.wayland,
# qt.text.font.db, ...) goes to the Report view and the log as a developer
# message, not to the notification area; a plain qWarning() still notifies.
fc_add_gui_test(GuiQtCategoryWarningsNotNotified_tests_run
                qt-category-warnings-not-notified.py
                --timeout 180)

# The Python console's, the macros' and the dialogs' settings are behind
# PythonConsoleParams, MacroParams and DialogParams: listed by the omni
# search and followed at once; a macro path stored empty means the user's
# macro directory, and Draft's ShapeString panel leaves the file dialog
# switch as it found it.
fc_add_gui_test(GuiConsoleMacroSettings_tests_run
                console-macro-settings.py
                --timeout 180)

# The unit settings are behind App::UnitsParams: listed by the omni
# search, and a change of the unit system, the number of decimals or the
# inch fraction is in force when it is made, not at the next start, the
# next document or the next OK in the preferences.
fc_add_gui_test(GuiUnitsSettings_tests_run
                units-settings.py
                --timeout 180)

# The editors' settings are behind EditorParams: listed by the omni search
# (the colours too, whose keys contain spaces), Tab and Enter agree on
# spaces, and the report view's line limit is the view's own key.
fc_add_gui_test(GuiEditorSettings_tests_run
                editor-settings.py
                --timeout 180)

# The rest of the document settings are behind App::DocumentParams: listed
# by the omni search, and the Document page stores no key nothing reads.
fc_add_gui_test(GuiDocumentSettings_tests_run
                document-settings.py
                --timeout 180)

# Sixty-one more settings of the View group are behind ViewParams, and a
# setting that is not stored is its default to every reader: zooming still
# works after a zoom step was stored and removed, and Home is the view a
# new document opens in.
fc_add_gui_test(GuiViewSettings_tests_run
                view-settings.py
                --timeout 180)

# The navigation cube's settings are behind NaviCubeParams: listed by the
# omni search, and the views still follow the cube's switch at once.
fc_add_gui_test(GuiNaviCubeSettings_tests_run
                navicube-settings.py
                --timeout 180)

# PartDesign's settings are behind PartDesign::PartDesignParams: listed by
# the omni search, and new features and datums still take them.
fc_add_gui_test(GuiPartDesignSettings_tests_run
                partdesign-settings.py
                --timeout 180)

# The button that clears a reference row of a PartDesign panel is as high as
# its row, and as wide as its glyph makes it at that height.
fc_add_gui_test(GuiPartdesignReferenceClearButton_tests_run
                partdesign-reference-clear-button.py
                --timeout 180)

# PartDesign's task watchers show only while the active view is a 3D view.
fc_add_gui_test(GuiPartdesignWatchersNeed3dView_tests_run
                partdesign-watchers-need-3d-view.py
                --timeout 180)

# Part's Boolean and geometry check options are behind the two PartParams
# classes, in their sub-groups: listed by the omni search, and a new Boolean
# still takes its refine switch.
fc_add_gui_test(GuiPartOptionsSettings_tests_run
                part-options-settings.py
                --timeout 180)

# Fourteen settings of small parameter groups (recent macros, gizmos, cache
# directory, shortcut timeout, workbench tab bar, the start-up switches,
# the dependency graph) are behind MiscParams, each under its own group.
fc_add_gui_test(GuiMiscSettings_tests_run
                misc-settings.py
                --timeout 180)

# Found 2026-12-04 on three platforms: what the program kept in QSettings
# (the cache size check's LastCacheCheck, the download manager's list, an old
# window layout) was Qt's native store, which no made user home moves -- test
# runs wrote the account's own, and every exit removed a group there. It is
# all in the parameters now, and a made profile does not open the store.
fc_add_gui_test(GuiNoNativeQtSettings_tests_run
                no-native-qt-settings.py
                --timeout 400)

# ...and what an account still has there is taken over once, read only, on
# a normal start: made here in folders of the test's own (Linux, where the
# launcher makes the XDG homes; a SKIP elsewhere).
fc_add_gui_test(GuiQtSettingsImportedOnce_tests_run
                qt-settings-imported-once.py
                --timeout 500)

# The settings of the Sketcher's own group are behind
# Sketcher::SketcherParams: listed by the omni search, and a new sketch
# still takes what it starts with from them.
fc_add_gui_test(GuiSketcherSettings_tests_run
                sketcher-settings.py
                --timeout 180)

# The Sketcher's solver settings are behind Sketcher::SketcherParams, and
# the solver box of the task panel stores a parameter of the redundant
# solver under that solver's key.
fc_add_gui_test(GuiSketcherSolverSettings_tests_run
                sketcher-solver-settings.py
                --timeout 180)

# The settings of TechDraw's General group are behind
# TechDraw::TechDrawParams: listed by the omni search, and a new page
# still takes its scale and its update switch from them.
fc_add_gui_test(GuiTechDrawSettings_tests_run
                techdraw-settings.py
                --timeout 180)

# The settings C++ reads in Assembly, Points, Fem, Mesh and Spreadsheet are
# listed (entry 24, the small modules).
fc_add_gui_test(GuiModuleSettings_tests_run
                module-settings.py
                --timeout 180)

# What the reporter decided about entry 24's defaults and findings: the
# editors' font, the Asymptote size, the settings listed since, one datum
# colour, the Sketcher's remembered radius or diameter.
fc_add_gui_test(GuiEntry24Decisions_tests_run
                entry24-decisions.py
                --timeout 180)

# The settings a module's Python code reads are listed: the way into the
# settings registry from Python, and Assembly as the first module through it.
fc_add_gui_test(GuiPythonSettingsDoor_tests_run
                python-settings-door.py
                --timeout 180)

# Apply in a task panel written in Python does what the panel says: its
# clicked() was given a number no PySide button is equal to (register 886).
fc_add_gui_test(GuiPythonPanelApplyButton_tests_run
                python-panel-apply-button.py
                --timeout 300)

# Cancel in the involute gear's and the sprocket's panel takes the whole edit
# back, or the object just made, and leaves no step to undo (register 890).
fc_add_gui_test(GuiGearCancelTakesTheEditBack_tests_run
                gear-cancel-takes-the-edit-back.py
                --timeout 400)

# A spreadsheet's view is opened when it is asked for, not when a caller
# only asks whether there is one: a click on the sheet in the tree opened it.
fc_add_gui_test(GuiSheetViewOnRequest_tests_run
                sheet-view-on-request.py
                --timeout 180)

# The state the program keeps and the settings entry 24 had not reached are
# behind generated classes too, group by group: the 3D mouse first.
fc_add_gui_test(GuiStateAndMissedSettings_tests_run
                state-and-missed-settings.py
                --timeout 180)
# The numbers set to follow the language do as another is chosen (register 1724)
fc_add_gui_test(GuiNumbersFollowTheLanguage_tests_run
                numbers-follow-the-language.py
                --timeout 180)
# What a length field shows, typed again, is the same length, whatever format
# the numbers follow and the operating system has (register 1726)
fc_add_gui_test(GuiLengthsReadAsShown_tests_run lengths-read-as-shown.py
                --timeout 240)
if(UNIX AND NOT APPLE)
    # the system's language: the environment's; elsewhere it is the one it is
    fc_add_gui_test(GuiLengthsReadAsShown_de_DE_tests_run
                    lengths-read-as-shown.py --timeout 240)
    set_property(TEST GuiLengthsReadAsShown_de_DE_tests_run
                 APPEND PROPERTY ENVIRONMENT "LC_ALL=de_DE.UTF-8")
    fc_add_gui_test(GuiLengthsReadAsShown_fr_FR_tests_run
                    lengths-read-as-shown.py --timeout 240)
    set_property(TEST GuiLengthsReadAsShown_fr_FR_tests_run
                 APPEND PROPERTY ENVIRONMENT "LC_ALL=fr_FR.UTF-8")
    fc_add_gui_test(GuiLengthsReadAsShown_de_CH_tests_run
                    lengths-read-as-shown.py --timeout 240)
    set_property(TEST GuiLengthsReadAsShown_de_CH_tests_run
                 APPEND PROPERTY ENVIRONMENT "LC_ALL=de_CH.UTF-8")
    fc_add_gui_test(GuiLengthsReadAsShown_sv_SE_tests_run
                    lengths-read-as-shown.py --timeout 240)
    set_property(TEST GuiLengthsReadAsShown_sv_SE_tests_run
                 APPEND PROPERTY ENVIRONMENT "LC_ALL=sv_SE.UTF-8")
    # a system in English with German numbers
    fc_add_gui_test(GuiLengthsReadAsShown_mixed_tests_run
                    lengths-read-as-shown.py --timeout 240)
    set_property(TEST GuiLengthsReadAsShown_mixed_tests_run
                 APPEND PROPERTY ENVIRONMENT
                 "LC_ALL=;LANG=en_US.UTF-8;LC_NUMERIC=de_DE.UTF-8")
endif()

# A view kept in a split view cell goes when what it shows is hidden,
# deleted or closed with its document: a TechDraw page left its view in the
# cell, and its closing document a write into freed memory (a crash on exit).
fc_add_gui_test(GuiViewInCellGoesWithItsObject_tests_run
                view-in-cell-goes-with-its-object.py
                --timeout 180)

# The last line of a line standard -- ASME's "Chain" -- is drawn dashed like
# its sample in the style combo box, not continuous.
fc_add_gui_test(GuiTechDrawLastLineStyle_tests_run
                techdraw-last-line-style.py
                --timeout 180)

# Selecting a TechDraw dimension, by a click or from the tree, is not a drag
# of its label: it recomputed the document and dropped the selection.
fc_add_gui_test(GuiTechDrawDimensionClickNoRecompute_tests_run
                techdraw-dimension-click-no-recompute.py
                --timeout 180)

# The omni search's highlighted row is written in a colour that reads on
# what the style paints behind it: white on the native style's pale blue.
fc_add_gui_test(GuiOmniSearchHighlightedRow_tests_run
                omni-search-highlighted-row.py
                --timeout 180)

# The one overlay preset is the layout alone and its colours are the
# theme's, whichever is applied before or after it; and no theme leaves a
# key of another behind -- the editor's current line, the console's
# background the old overlay presets used to leave.
fc_add_gui_test(GuiOverlayPresetFollowsTheTheme_tests_run
                overlay-preset-follows-the-theme.py
                --timeout 300)

# Every list, tree and table of an overlaid panel has the property view's
# alternating rows at the overlays' opacity, painted by the overlay: a task
# panel's list, the property view as before; none docked.
fc_add_gui_test(GuiOverlayListRowBands_tests_run
                overlay-list-row-bands.py
                --timeout 180)

# The Python editor and console take a theme's colours when it is applied --
# the band on the current line, the text already in the console -- and each
# theme's syntax colours can be read on its page.
fc_add_gui_test(GuiEditorColoursFollowTheTheme_tests_run
                editor-colours-follow-the-theme.py
                --timeout 180)

# A pattern keeps the count its file holds over MaximumPatternOccurrences,
# which is a limit on what is typed in: through the load, and through its
# panel, where OK stored the limit for it.
fc_add_gui_test(GuiPatternCountOverTheLimit_tests_run
                pattern-count-over-the-limit.py
                --timeout 180)

# A drag in a split view -- a corner zone or a border -- is shown as frames
# over the cells it changes and carried out at the release; a split that
# would leave a cell under the minimum cell size is refused.
fc_add_gui_test(GuiViewCellDragFrames_tests_run
                view-cell-drag-frames.py
                --timeout 180)

# A corner drag puts the new view on the side of the corner it started from:
# top right dragged left or down, right or on top; bottom left dragged right
# or up, left or at the bottom (register 404).
fc_add_gui_test(GuiViewSplitNewViewFromItsCorner_tests_run
                view-split-new-view-from-its-corner.py
                --timeout 240)

# A TechDraw page drawn by the backend has the Qt page's dashes at any zoom:
# zoomed out they closed up, a cosmetic frame's grew with the zoom. Both count
# a pattern in the width asked for since 701; rounded, in whole tenths.
# Again with two pixels to the point (register 1347): the same picture.
fc_add_gui_test(GuiTechDrawPageBackendDashes_tests_run
                techdraw-page-backend-dashes.py
                --timeout 180)
fc_add_gui_test(GuiTechDrawPageBackendDashes_2x_tests_run
                techdraw-page-backend-dashes.py
                --timeout 180)
set_property(TEST GuiTechDrawPageBackendDashes_2x_tests_run APPEND PROPERTY
             ENVIRONMENT "QT_SCALE_FACTOR=2")
# The same of a page served to a browser: one canvas in device pixels, at one
# and at two of them to the CSS pixel. Needs the built viewer, node,
# PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiServePageLinesBrowser_tests_run
                serve-page-lines-browser.py
                --timeout 240)

# A TechDraw page drawn by the backend has its lines at the widths asked for,
# as the Qt page has them since 701 (before it Qt cut 0.35 mm to 0.3); the
# highlight laid over a line, read off the Qt item, was thinner than it.
# Rounded, the widths are whole tenths.
fc_add_gui_test(GuiTechDrawPageBackendLineWidths_tests_run
                techdraw-page-backend-line-widths.py
                --timeout 180)

# A line break or a tab in a page's text is not drawn as a box by the 3D
# renderer: each line as Qt draws it (register 884).
fc_add_gui_test(GuiTdPageTextBreaks_tests_run td-page-text-breaks.py --timeout 240)

# Small text on a page drawn by the backend is as crisp and as dark as Qt
# draws it, and does not shimmer as it moves: glyphs rasterised at their size
# on the device, the text's origin on a whole device pixel (register 310).
# Alone it takes 454-462 s on Linux and 512 s on a Windows box (2026-12-12),
# 461-466 s and 509 s at the ratio of 2: each limit about 2.5 times the
# slower box's time.
fc_add_gui_test(GuiTdPageTextSnapped_tests_run td-page-text-snapped.py --timeout 1300)
# the same at a device pixel ratio of 2
fc_add_gui_test(GuiTdPageTextSnappedDpr2_tests_run td-page-text-snapped.py --timeout 1300)
set_property(TEST GuiTdPageTextSnappedDpr2_tests_run APPEND PROPERTY
             ENVIRONMENT "QT_SCALE_FACTOR=2")

# register 659: a TechDraw page opened again in the same turn of the event
# loop as its view was replaced in the view area -- a macro opening two pages
# one after the other -- gets its drawing; it got none, the released view it
# found deleted as the loop ran.
fc_add_gui_test(GuiTdPageReopenedSameTurn_tests_run
                td-page-reopened-same-turn.py
                --timeout 120)

# A TechDraw page drawn by the backend has the Qt page's hatch on a cut face:
# zoomed out most of its lines were dropped and the rest drawn at full
# strength, zoomed in it went soft.
fc_add_gui_test(GuiTechDrawPageBackendHatch_tests_run
                techdraw-page-backend-hatch.py
                --timeout 180)

# A TechDraw page drawn by the backend fills a view's faces where they hang
# past the sheet as Qt does: a face whose wire starts with an edge running
# backwards lost a wedge, bounded by a chord across it.
fc_add_gui_test(GuiTechDrawPageBackendPastTheSheet_tests_run
                techdraw-page-backend-past-the-sheet.py
                --timeout 300)

# A TechDraw page drawn by the backend cuts a clip group's content where Qt
# cuts it (read back onto the raster viewport).
fc_add_gui_test(GuiTechDrawPageBackendClipGroup_tests_run
                techdraw-page-backend-clip-group.py
                --timeout 300)

# A TechDraw page drawn by the backend is drawn whole by the first paint after
# its window shows again, also at a new size: hidden, it gives back the
# layer's read-back target and pixels.
fc_add_gui_test(GuiTechDrawPageBackendHideShow_tests_run
                techdraw-page-backend-hide-show.py
                --timeout 300)

# A TechDraw page drawn by the backend shows its template as Qt does: Qt
# paints it, under the layer. Rasterized into the layer per zoom band, its
# lines were grey and up to 2 px off.
fc_add_gui_test(GuiTechDrawPageBackendTemplate_tests_run
                techdraw-page-backend-template.py
                --timeout 400)

# "Reset all" in the preferences, on a maximized window under a theme: the
# workbench toolbar stays shown (the toolbar manager hid it taking it out of
# the title bar) and the 3D view keeps its render backend.
fc_add_gui_test(GuiPreferencesResetAll_tests_run
                preferences-reset-all.py
                --timeout 180)

# Closing the preferences does not freeze the program: each file chooser
# had a file system model of its own, with a thread, and the dialog's
# destruction waited for every one of them.
fc_add_gui_test(GuiPreferencesCloseDoesNotWait_tests_run
                preferences-close-does-not-wait.py
                --timeout 180)

# The preferences dialog acts on its Reset menu's entry after the menu's
# exec() returns: "Reset all" closes the dialog, which deletes itself, and
# from inside the menu's loop that deletion could land under the stack menu
# (SIGABRT on the Mac mini). Cancel keeps the dialog and the settings.
fc_add_gui_test(GuiPreferencesResetAfterItsMenu_tests_run
                preferences-reset-after-its-menu.py
                --timeout 180)

# The omni search lists the items last confirmed in it when it comes up: a
# command run, a parameter or a property opened, the newest first, gone as
# soon as more is typed, carried out again when picked.
fc_add_gui_test(GuiOmniSearchRecentItems_tests_run
                omni-search-recent-items.py
                --timeout 180)

# The omni search asked from Python and by an agent (1249): what it finds, and
# that asking changes nothing
fc_add_gui_test(GuiOmniSearchApi_tests_run
                omni-search-api.py
                --timeout 180)

# A drawing's panel open as the page drops its item, or the object goes (register 1465)
fc_add_gui_test(GuiTdPanelOutlivesItsItem_tests_run td-panel-outlives-its-item.py
                --timeout 180)
fc_add_gui_test(GuiTdLeaderLineDrawnInItsPanel_tests_run td-leader-line-drawn-in-its-panel.py
                --timeout 120)

# A panel's object deleted while it is open: it closes by itself (register 1473)
fc_add_gui_test(GuiPanelClosesWithItsObjects_tests_run panel-closes-with-its-objects.py
                --timeout 180)
fc_add_gui_test(GuiTdPanelsCloseWithTheirObjects_tests_run
                td-panels-close-with-their-objects.py --timeout 600)
fc_add_gui_test(GuiTdLinePanelOutlivesItsLine_tests_run
                td-line-panel-outlives-its-line.py --timeout 300)
fc_add_gui_test(GuiPanelsCloseWithTheirObjects_tests_run panels-close-with-their-objects.py
                --timeout 180)

# A panel that picks in the 3D view goes on when that view is closed (register 1442)
fc_add_gui_test(GuiPickPanelOutlivesItsView_tests_run pick-panel-outlives-its-view.py
                --timeout 240)

# A tool or panel goes on when an object it works with is deleted (register 1521)
fc_add_gui_test(GuiToolOutlivesItsObject_tests_run tool-outlives-its-object.py
                --timeout 300)

# A drawing page without a template is A3 landscape (register 1470)
fc_add_gui_test(GuiTdPageWithoutTemplate_tests_run td-page-without-template.py --timeout 120)

# Render settings' OK is an undo step of its own (register 1513)
fc_add_gui_test(GuiRenderSettingsUndoStep_tests_run render-settings-undo-step.py --timeout 90)

# A command's shortcut is set from the omni search (1234): a click on
# it, on any row of a command, by the rules of Customize > Keyboard, whose
# page shares the code and is held to what it did. "/key " finds by it. A field that takes a shortcut takes the keys, whatever command
# has them.
fc_add_gui_test(GuiOmniSearchSetShortcut_tests_run
                omni-search-set-shortcut.py
                --timeout 300)
fc_add_gui_test(GuiCustomizeKeyboardPage_tests_run
                customize-keyboard-page.py
                --timeout 180)
fc_add_gui_test(GuiShortcutFieldTakesItsKeys_tests_run
                shortcut-field-takes-its-keys.py
                --timeout 180)
# A command of the program's own that no menu or toolbar shows answers the key
# the user gave it (1247); a workbench's is silent where it is not shown
fc_add_gui_test(GuiShortcutOfACommandNothingShows_tests_run
                shortcut-of-a-command-nothing-shows.py
                --timeout 180)
set_property(TEST GuiShortcutOfACommandNothingShows_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/shortcut-of-a-command-nothing-shows.user.cfg")
# So does a macro, whose keys are all the user's, as it is added, replaced and removed
fc_add_gui_test(GuiShortcutOfAMacroNothingShows_tests_run
                shortcut-of-a-macro-nothing-shows.py
                --timeout 180)
set_property(TEST GuiShortcutOfAMacroNothingShows_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/shortcut-of-a-macro-nothing-shows.user.cfg")

# The Display style menu: the styles as one combo box, the anti-aliasing,
# and the lights of the active view (stored in the view, or in every open
# view; saved as the default by a button; the headlight turned with the
# pointer). The Light Sources preference page is gone.
fc_add_gui_test(GuiDisplayStyleMenu_tests_run
                display-style-menu.py
                --timeout 240)

# The render type alone says whether the render engine draws: "Default" is
# the engine on the platform's backend with the render cache always 3,
# "Legacy" the old Coin rendering with the render cache the user's own.
fc_add_gui_test(GuiRenderTypeDefaultAndLegacy_tests_run
                render-type-default-and-legacy.py
                --timeout 180)

# The Render engine page's "In use: ..." and getRenderInfo() say the same:
# the backend and the device that draw the 3D views, or why none does.
fc_add_gui_test(GuiRenderInfo_tests_run
                render-info.py
                --timeout 240)

# Vulkan picked by name after the default fell back from it is tried again,
# once a pick; a try that fails ends with OpenGL drawing every view.
fc_add_gui_test(GuiVulkanPickedAfterFallback_tests_run
                vulkan-picked-after-fallback.py
                --timeout 700)

# A TechDraw page that paints between two backends has a device of its own,
# which gives way to the one picked; the page is whole after every switch.
fc_add_gui_test(GuiPagePaintsWhileBackendChanges_tests_run
                page-paints-while-backend-changes.py
                --timeout 500)

# A change of the anti-aliasing setting leaves a split view as it is: a 3D
# view that Coin draws is replaced by a copy, which took a tab of its own
# and left its cell to collapse.
fc_add_gui_test(GuiAntiAliasingChangeKeepsTheCells_tests_run
                antialiasing-change-keeps-the-cells.py
                --timeout 180)

# A TechDraw page that comes back with the window layout is drawn before a
# progressive load has built the view providers of its views; it is drawn
# again when they exist, not only at the next recompute.
fc_add_gui_test(GuiTechDrawPageBeforeItsViewProviders_tests_run
                techdraw-page-before-its-view-providers.py
                --timeout 240)

# TechDraw's two 3D captures write no file with an image extension that is
# later deleted (docs/HandsOnQueue.md entry 206, follow-up).
fc_add_gui_test(GuiTechdrawCapturesNeutral_tests_run
                techdraw-captures-neutral.py
                --timeout 180)

# The icons of TechDraw's Extend Dimensions tool bar draw something.
fc_add_gui_test(GuiTechdrawExtensionIconsDrawn_tests_run
                techdraw-extension-icons-drawn.py
                --timeout 180)

# A new TechDraw page has its frames off, ShowFrames is in the property editor,
# and a saved page keeps what it saved (docs/HandsOnQueue.md entry 230, the
# reporter 2026-10-28:
fc_add_gui_test(GuiTechdrawFramesDefaultOff_tests_run
                techdraw-frames-default-off.py
                --timeout 180)

# register 538: Turn View Frames On/Off is checked while the page's frames are shown,
# on every page it is shown for
fc_add_gui_test(GuiTdToggleFrameCheck_tests_run td-toggle-frame-check.py --timeout 180)
# register 527: Update template fields skips a page with no view, says so, and goes on to
# the pages after it
fc_add_gui_test(GuiTdFillTemplateFieldsSkipsAPage_tests_run td-fill-template-fields-skips-a-page.py
                --timeout 180)
# register 499: a template's editable text is editable whether its value sits in a <tspan>
# or straight in the <text>
fc_add_gui_test(GuiTdTemplateEditableWithoutTspan_tests_run td-template-editable-without-tspan.py
                --timeout 180)

# The ground of a TechDraw page view, around the sheet, is the 3D view's
# background.
fc_add_gui_test(GuiTechdrawPageGroundAs3dView_tests_run
                techdraw-page-ground-as-3d-view.py
                --timeout 180)

# TechDraw's colour page has a check box for the page view's ground following
# the 3D view's.
fc_add_gui_test(GuiTechdrawPageGroundPreference_tests_run
                techdraw-page-ground-preference.py
                --timeout 180)

# A TechDraw page keeps its view state as a spreadsheet does, with no eye.
fc_add_gui_test(GuiTechdrawPageViewState_tests_run
                techdraw-page-view-state.py
                --timeout 180)

# TechDraw_Print: the pages to print or export, chosen in a dialog.
fc_add_gui_test(GuiTechdrawPrintPages_tests_run
                techdraw-print-pages.py
                --timeout 180)

# A click on a TechDraw view's empty inside goes through; its frame and its
# label still pick it.
fc_add_gui_test(GuiTechdrawViewClickThrough_tests_run
                techdraw-view-click-through.py
                --timeout 180)

# TechDraw's Annotation page: the detail highlight style chosen there is
# stored in Decorations/HighlightStyle, which a new view draws with, and a
# visit to the page stores nothing. It stored LineStyleHighlight, which
# nothing that draws reads, and stored it on every visit.
fc_add_gui_test(GuiTechDrawDetailHighlightStylePreference_tests_run
                techdraw-detail-highlight-style-preference.py
                --timeout 180)

# The outline of a highlighted face has no staircase on its inner edge: the
# stencil cut of the face is one sample a pixel, the lines fade in from it.
fc_add_gui_test(GuiFaceOutlineInnerEdge_tests_run
                face-outline-inner-edge.py
                --timeout 180)

# A selected object shown on top dims the edges its own faces hide, as the
# object under the pointer does; by the render engine and by Coin.
fc_add_gui_test(GuiSelectionOnTopHiddenEdges_tests_run
                selection-on-top-hidden-edges.py
                --timeout 180)

# The status bar's progress bar keeps its place while a message is up: a
# left item is hidden with the message, and the bar then sat at the left end.
fc_add_gui_test(GuiStatusBarProgressPlace_tests_run
                statusbar-progress-place.py
                --timeout 180)

# A view cell drag is given up by Escape or another mouse button; the look
# of its frames and handles; a border pushed past a cell's minimum closes
# it; a cell whose view there is only one of is split with a 3D view.
fc_add_gui_test(GuiViewCellDragCancelAndLook_tests_run
                view-cell-drag-cancel-and-look.py
                --timeout 240)

# The browser viewer's split view follows the desktop's view cells: a drag
# shown as frames and carried out at the release, given up by Escape or
# another button, a border that closes a cell pushed under the minimum.
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiSplitViewBrowser_tests_run
                split-view-browser.py
                --timeout 420)

# A 3D view that takes a closed cell's room is still on the screen: the
# cell tree was un-nested with QSplitter::replaceWidget, which takes the
# surviving cell out of the window on the way, and a QOpenGLWidget that
# leaves its window is composed from nothing until its next resize.
fc_add_gui_test(GuiViewCellCloseKeepsThePicture_tests_run
                view-cell-close-keeps-the-picture.py
                --timeout 240)

# A view at rest paints nothing in any draw style, with a render backend and without
# (register 1685).
fc_add_gui_test(GuiDrawStylesComeToRest_tests_run
                draw-styles-come-to-rest.py --timeout 240)
fc_add_gui_test(GuiDrawStylesComeToRest_nobackend_tests_run
                draw-styles-come-to-rest.py --timeout 240)
set_property(TEST GuiDrawStylesComeToRest_nobackend_tests_run APPEND PROPERTY
             ENVIRONMENT "GT_BACKEND=none")

# A change of the 3D view's background pattern asks the view to draw again.
fc_add_gui_test(GuiViewBackgroundPatternRedraw_tests_run
                view-background-pattern-redraw.py
                --timeout 180)

# A view cell's menu button and its two corner handles move out from under a
# panel laid over the cell.
fc_add_gui_test(GuiViewCellHandlesClearOfPanels_tests_run
                view-cell-handles-clear-of-panels.py
                --timeout 180)

# The view cell menu: what it lists, what opening it does, where a pick lands.
fc_add_gui_test(GuiViewCellMenu_tests_run
                view-cell-menu.py
                --timeout 180)

# The cell's menu button says what the cell shows while the cursor is on it (962).
fc_add_gui_test(GuiViewButtonNamesTheView_tests_run
                view-button-names-the-view.py
                --timeout 180)

# The corner handles and the borders of the cells have tool tips (963).
fc_add_gui_test(GuiViewHandlesSayWhatTheyDo_tests_run
                view-handles-say-what-they-do.py
                --timeout 180)

# A recovered document has the tabs it had, not more (register 1202).
fc_add_gui_test(GuiRecoveredTabs_tests_run
                recovered-tabs.py
                --timeout 180)

# A recovered document looks as it did: what is shown, colours, line widths,
# with the views built after the opening and during it (register 1613).
fc_add_gui_test(GuiRecoveryKeepsTheView_tests_run
                recovery-keeps-the-view.py
                --timeout 420)

# Undo and redo give a body and its features the look each had (1613).
fc_add_gui_test(GuiUndoKeepsTheLookOfABody_tests_run
                undo-keeps-the-look-of-a-body.py
                --timeout 180)

# Splitting, closing and maximizing a view by the keyboard (964).
fc_add_gui_test(GuiViewSplitKeys_tests_run
                view-split-keys.py
                --timeout 300)

# The 3D view is drawn while a recompute runs (entry 247 (a)).
fc_add_gui_test(GuiViewDrawnDuringRecompute_tests_run
                view-drawn-during-recompute.py
                --timeout 180)

# The live Cycles view is the same way up as the view: its frame is an
# uploaded image drawn with a render target's texture coordinate, which is
# upside down on every backend but OpenGL. Skips without Cycles.
fc_add_gui_test(GuiCyclesViewRightWayUp_tests_run
                cycles-view-right-way-up.py
                --timeout 300)

# A library of a graphics card maker with no card here is no warning at each
# start: Cycles looks for all of them as the devices are listed (entry 1332).
fc_add_gui_test(GuiCyclesMissingLibraryIsNoWarning_tests_run
                cycles-missing-library-is-no-warning.py
                --timeout 120)

# The environment drawn as the background has no bands in its slow changes.
fc_add_gui_test(GuiEnvironmentBackgroundNoBands_tests_run
                environment-background-no-bands.py
                --timeout 180)

# It is blurred beside the frames: a picture that is kept has the blur asked for.
fc_add_gui_test(GuiEnvironmentBackgroundInTime_tests_run
                environment-background-in-time.py
                --timeout 180)

# A view closed, and the program ended, in the middle of that; and the same where the
# blurred cube cannot be made.
fc_add_gui_test(GuiEnvironmentBackgroundClosedEarly_tests_run
                environment-background-closed-early.py
                --timeout 180)
fc_add_gui_test(GuiEnvironmentBackgroundNoCube_tests_run
                environment-background-closed-early.py
                --timeout 180)
set_property(TEST GuiEnvironmentBackgroundNoCube_tests_run APPEND PROPERTY
             ENVIRONMENT "FC_BGFX_NO_ENV_BACKDROP=1")

# A face with nothing over it is not darkened by the ambient occlusion, where a
# picture's first row is its top one (Vulkan, Direct3D, Metal) as with OpenGL (1655).
fc_add_gui_test(GuiAOOpenFace_tests_run ao-open-face.py --timeout 120)
if(UNIX AND NOT APPLE)
  fc_add_gui_test(GuiAOOpenFace_vulkan_tests_run ao-open-face.py --timeout 120)
  set_property(TEST GuiAOOpenFace_vulkan_tests_run APPEND PROPERTY ENVIRONMENT
               "GT_AO_BACKEND=Vulkan"
               "FC_BGFX_READBACK_SHARE=0"
               "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/vulkan-default-named-vulkan.user.cfg")
endif()

# What is seen through a leaning pane of glass is shifted as the law of refraction
# says, up and down as left and right, with OpenGL and with Vulkan (1663).
fc_add_gui_test(GuiGlassRefracts_tests_run glass-refracts-the-right-way.py --timeout 120)
if(UNIX AND NOT APPLE)
  fc_add_gui_test(GuiGlassRefracts_vulkan_tests_run glass-refracts-the-right-way.py --timeout 120)
  set_property(TEST GuiGlassRefracts_vulkan_tests_run APPEND PROPERTY ENVIRONMENT
               "GT_GLASS_BACKEND=Vulkan"
               "FC_BGFX_READBACK_SHARE=0"
               "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/vulkan-default-named-vulkan.user.cfg")
endif()

# The background's brightness is a value of its own, the light on the model
# does not change with it; in the engine's picture, the panel and Cycles (1655).
fc_add_gui_test(GuiEnvironmentBackgroundBrightness_tests_run
                environment-background-brightness.py
                --timeout 180)

# Choosing the realistic shading gives a view its standard look, but for what
# the user has set; an older file keeps its picture (1655).
fc_add_gui_test(GuiRealisticLookSettings_tests_run
                realistic-look-settings.py
                --timeout 120)

# Each room of the realistic shading brings its own lamp, an earlier one is
# offered only where a view has it, and a file stays in its room (1720).
fc_add_gui_test(GuiRealisticRooms_tests_run
                realistic-rooms.py
                --timeout 120)

# A saved view has its choices from lists also after the file was opened again,
# which has their numbers and not the names (1739).
fc_add_gui_test(GuiSavedViewKeepsItsChoices_tests_run
                saved-view-keeps-its-choices.py
                --timeout 120)

# A served page that sets Render_PBR gets the look of the realistic shading, and
# keeps what it had set (1655).
fc_add_gui_test(GuiServeRealisticLook_tests_run
                serve-realistic-look.py
                --timeout 120)

# The shading panel shows the look of the realistic shading, has the switches
# of its own two parts and the way back to it (1655).
fc_add_gui_test(GuiRealisticLookPanel_tests_run
                realistic-look-panel.py
                --timeout 120)

# The Material properties dialog shows what a realistic view draws a part with,
# changes the part over with the first edit, and is one undo step (1665).
fc_add_gui_test(GuiMaterialDialogRealistic_tests_run
                material-dialog-realistic.py
                --timeout 180)

# A PBR look comes back from a file of each format, a crash, the clipboard and
# the log (1665).
fc_add_gui_test(GuiPBRLooksEveryWay_tests_run
                pbr-looks-every-way.py
                --timeout 180)

# A part without a material is drawn with a look that stands for one, and
# nothing of it is written to the part (1655).
fc_add_gui_test(GuiPlainPartLook_tests_run
                plain-part-look.py
                --timeout 180)

# Steel standing in a Realistic view has light and shade on it from every side,
# and the background behind it none of the panels they come from (1714).
fc_add_gui_test(GuiSteelHasLightAndShade_tests_run
                steel-has-light-and-shade.py
                --timeout 180)

# Grey, steel and white stay apart in Realistic where they mirror a lamp, and
# nothing outside the look is changed by it (1721).
fc_add_gui_test(GuiRealisticSoftHighlights_tests_run
                realistic-soft-highlights.py
                --timeout 150)

# A face turned away from the eye does not show past the face that hides it, and
# sheets and parts that are cut open stay as they were (1722).
fc_add_gui_test(GuiHiddenFaceStaysHidden_tests_run
                hidden-face-stays-hidden.py
                --timeout 150)

# The edges of parts with faces can be left out; lines without faces, wireframe
# parts, hover and selection stay (1655).
fc_add_gui_test(GuiEdgeLinesOff_tests_run
                edge-lines-off.py
                --timeout 120)

# The ground reflection is drawn without a light that casts shadows (1657).
fc_add_gui_test(GuiGroundReflectionWithoutLight_tests_run
                ground-reflection-without-light.py
                --timeout 180)

# The crease that cavity shading draws has no staircase: the pass reads one
# normal a pixel after the scene is resolved, and smooths its creases itself
# by weighing in the face next to a pixel by the part of it that face covers.
fc_add_gui_test(GuiCavityCreaseIsSmooth_tests_run
                cavity-crease-is-smooth.py
                --timeout 300)

# What a view hides of its own accord leaves no creases behind: the cavity pass
# does not shade an object that is not in the view.
fc_add_gui_test(GuiCavityNotForViewHidden_tests_run
                cavity-not-for-view-hidden.py
                --timeout 180)

# Thin water over a part is next to clear and deep water coloured: the
# water shader's Beer-Lambert column ends at the first opaque surface behind
# the water, not the farthest back face of it, and the tint laid on
# whatever the depth is left to where the depth is not known.
fc_add_gui_test(GuiWaterFilmIsClear_tests_run
                water-film-is-clear.py
                --timeout 300)

# A translucent part casts a translucent shadow, tinted by its colour: it
# went into the shadow map as a solid. It casts through the tint map now,
# against the opaque casters' depth, and a receiver takes that tint only
# behind the nearest translucent caster along the light.
fc_add_gui_test(GuiTranslucentShadows_tests_run
                translucent-shadows.py
                --timeout 300)

# Std_Paste and Material_Paste asked the clipboard on every pass over the
# commands, a call into another process each time; they read the formats
# as remembered since the clipboard last changed. That the list follows
# the clipboard -- a copy, a clear, a URL and a text put there from outside
# the commands -- is what this holds; it holds on the tree before too.
fc_add_gui_test(GuiPasteFollowsTheClipboard_tests_run
                paste-follows-the-clipboard.py
                --timeout 120)

# register 1003: a paste makes what it pasted, inside its own step -- pasted
# objects were left marked for a recompute, with no names of their elements,
# and a document saved so asked at its next open to be recomputed "for
# migration purpose". Std_Paste, duplicate, between two documents; what
# waited before waits after; one undo step.
fc_add_gui_test(GuiPasteMakesWhatItPasted_tests_run
                paste-makes-what-it-pasted.py
                --timeout 400)

# register 1003: what a paste brought goes to a worker when it is long, or a
# copy of one that crashed a worker, as an edit's recompute does: the window
# does not wait for it and does not die of it. One undo step; an undo
# meanwhile drops the job.
fc_add_gui_test(GuiPasteByWorker_tests_run
                paste-by-worker.py
                --timeout 600)

# A document closed from inside a slice of its own view provider drain: the
# slice's progress sequence runs events, a timer among them closes the
# document, and the close deleted the Gui document the slice is a member
# function of. The close goes ahead now and the two documents are deleted
# when the slice has unwound. The timer closes only when it finds the
# document restoring -- a slice on the stack -- five times over, once with
# the file reopened in the same breath, then a load left to finish. Scored
# against the tree before: dead at the first close, no check reached.
fc_add_gui_test(GuiCloseDuringViewProviderDrain_tests_run
                close-during-view-provider-drain.py
                --timeout 300)

# Return in an edit box of the preferences commits that setting, when
# settings are applied at once, and never closes the dialog: a line edit and
# a spin box leave the key unaccepted and the dialog pressed OK for it
# (docs/HandsOnQueue.md entry 71). Return on the OK button still closes.
fc_add_gui_test(GuiPreferencesEnterInAnEditBox_tests_run
                preferences-enter-in-an-edit-box.py
                --timeout 180)

# 'Item background follows the theme' stands beside the tree's item background
# colour, and greys it out while it is on.
fc_add_gui_test(GuiPreferencesTreeItemBackground_tests_run
                preferences-tree-item-background.py
                --timeout 180)

# The buttons on a dock's title bar are glyphs drawn in the button's own text
# colour, so they are seen under a dark theme as under a light one, docked,
# overlaid and on the header of a task panel in its view; and the "show this
# panel in its view" button is there only while the Tasks tab shows a panel
# that has a view (docs/HandsOnQueue.md entry 73).
fc_add_gui_test(GuiOverlayTitleButtonsTheme_tests_run
                overlay-title-buttons-theme.py
                --timeout 240)

# A dock folded inside an overlay -- its toggle action or its View > Panels
# entry, which fold an overlaid dock rather than close it -- is moved wholly
# out of the overlay's splitter: its minimum size had left part of it inside,
# painted over its neighbours. It comes back whole when unfolded.
fc_add_gui_test(GuiOverlayFoldedDockContentHidden_tests_run
                overlay-folded-dock-content-hidden.py
                --timeout 180)
# The program exits cleanly with text in the overlaid views (register 500):
# an overlay deleted at exit deletes its docks, and their scroll bars, placed
# again as their documents went, asked the half-deleted overlays for their
# rectangles -- SIGSEGV. Dark, where it was seen, and Light; every dock
# overlaid by one Std_DockOverlayAll, as dell's runs had them.
fc_add_gui_test(GuiOverlayExitDark_tests_run overlay-exit-scroll-bars.py --timeout 180)
set_property(TEST GuiOverlayExitDark_tests_run APPEND PROPERTY ENVIRONMENT "GT_KIND=Dark")
fc_add_gui_test(GuiOverlayExitLight_tests_run overlay-exit-scroll-bars.py --timeout 180)
set_property(TEST GuiOverlayExitLight_tests_run APPEND PROPERTY ENVIRONMENT "GT_KIND=Light")
# A theme laid out again (Light, Classic, Light) destroys no overlay: the
# laid-over scroll bars are placed clear of the overlays after it
fc_add_gui_test(GuiOverlayExitRelay_tests_run overlay-exit-scroll-bars.py --timeout 240)
set_property(TEST GuiOverlayExitRelay_tests_run APPEND PROPERTY ENVIRONMENT "GT_KIND=Relay")
# A drag of an overlaid panel out past the window, ended by a lost release,
# Escape, F4 or a drop, leaves no dock window without content behind, shown
# or kept (register 654: a bare "Transaction log" stood beside the panel).
fc_add_gui_test(GuiOverlayDragPreviewGone_tests_run overlay-drag-preview-gone.py
                --timeout 180)
# Text in a see-through overlay reads over a TechDraw page (register 479): a
# label, a check box's text, a group box title and a tab have the ground the
# report view's lines have; with none, light ink stood on the page's white
# sheet in Dark (1.14 on Windows). The Transaction log's panel and a
# dimension's task panel, Dark and Light.
fc_add_gui_test(GuiOverlayTextOverAPageDark_tests_run overlay-text-over-a-page.py --timeout 240)
set_property(TEST GuiOverlayTextOverAPageDark_tests_run APPEND PROPERTY ENVIRONMENT "GT_KIND=Dark")
fc_add_gui_test(GuiOverlayTextOverAPageLight_tests_run overlay-text-over-a-page.py --timeout 240)
set_property(TEST GuiOverlayTextOverAPageLight_tests_run APPEND PROPERTY ENVIRONMENT "GT_KIND=Light")
fc_add_gui_test(GuiOverlayTextOver3DDark_tests_run overlay-text-over-a-page.py --timeout 240)
set_property(TEST GuiOverlayTextOver3DDark_tests_run APPEND PROPERTY ENVIRONMENT "GT_KIND=Dark3D")
fc_add_gui_test(GuiOverlayTextOver3DLight_tests_run overlay-text-over-a-page.py --timeout 240)
set_property(TEST GuiOverlayTextOver3DLight_tests_run APPEND PROPERTY ENVIRONMENT "GT_KIND=Light3D")
# A task panel is as wide as its content needs, docked or overlaid, while it
# needs it (registers 480, 501): the task view's least width was a fixed 200
# and the Combo View's 150, so labels, buttons and OK/Cancel were cut. No more
# than half the window, never saved, back to the user's width after.
fc_add_gui_test(GuiTaskPanelWidthOverlay_tests_run task-panel-content-width.py --timeout 240)
set_property(TEST GuiTaskPanelWidthOverlay_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_KIND=overlay"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/task-panel-width-overlay.user.cfg")
# F4 overlays and docks every panel in turn from a new user's first profile
# (register 633): the Combo View alone overlaid, as register 480's seed.
fc_add_gui_test(GuiOverlayToggleAllFirstProfile_tests_run overlay-toggle-all-first-profile.py
                --timeout 180)
set_property(TEST GuiOverlayToggleAllFirstProfile_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/task-panel-width-overlay.user.cfg")
# ... and after a theme that docks what the theme before it overlaid (931)
fc_add_gui_test(GuiOverlayF4AfterTheme_tests_run overlay-f4-after-theme.py --timeout 240)
# The panels a theme moves out of the overlays stay open, whenever that is saved (991)
fc_add_gui_test(GuiThemeKeepsPanelsOpen_tests_run theme-keeps-panels-open.py --timeout 420)
# A theme leaves none of Qt's grab strips for the separators behind (984)
fc_add_gui_test(GuiThemeLeavesNoDeadStrips_tests_run theme-leaves-no-dead-strips.py --timeout 180)
# ... and Classic after Dark is what Classic is after a start (985)
fc_add_gui_test(GuiClassicAfterDarkIsClassic_tests_run classic-after-dark-is-classic.py --timeout 180)
# A cell name that cannot be used is in a red to be read in every theme (1066)
fc_add_gui_test(GuiSheetAliasRedByTheme_tests_run sheet-alias-red-by-theme.py --timeout 180)
# The button that chooses a file shows its three dots in every theme (1338)
fc_add_gui_test(GuiFileChooserDotsInEachTheme_tests_run file-chooser-dots-in-each-theme.py
                --timeout 300)
# ... on a scaled screen and with a large font too, by one sheet of each kind
fc_add_gui_test(GuiFileChooserDots_1_25x_tests_run file-chooser-dots-in-each-theme.py
                --timeout 240)
set_property(TEST GuiFileChooserDots_1_25x_tests_run APPEND PROPERTY ENVIRONMENT
             "QT_SCALE_FACTOR=1.25" "GT_RATIO=1.25" "GT_SHEETS=ProDark Dark-modern")
fc_add_gui_test(GuiFileChooserDots_1_5x_tests_run file-chooser-dots-in-each-theme.py
                --timeout 240)
set_property(TEST GuiFileChooserDots_1_5x_tests_run APPEND PROPERTY ENVIRONMENT
             "QT_SCALE_FACTOR=1.5" "GT_RATIO=1.5" "GT_SHEETS=ProDark Dark-modern")
fc_add_gui_test(GuiFileChooserDotsLargeFont_tests_run file-chooser-dots-in-each-theme.py
                --timeout 240)
set_property(TEST GuiFileChooserDotsLargeFont_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_POINTS=20" "GT_SHEETS=ProDark Dark-modern")
# ... and Alt underlines the shortcuts in it as before, which only Windows' styles do (1067)
if(WIN32)
    fc_add_gui_test(GuiThemeKeepsAltUnderlines_tests_run theme-keeps-alt-underlines.py --timeout 180)
endif()
# ... and the style and the sheet of a theme go on together, each once (983, 985)
fc_add_gui_test(GuiThemeLaysItsSheetOnce_tests_run theme-lays-its-sheet-once.py --timeout 600)
fc_add_gui_test(GuiThemeLaysItsSheetOnceFromDark_tests_run theme-lays-its-sheet-once.py --timeout 240)
set_property(TEST GuiThemeLaysItsSheetOnceFromDark_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_START=dark" "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/theme-starts-in-dark.user.cfg")
if(UNIX AND NOT APPLE)
    # Under xvfb the platform's style is Fusion, which the themes' style is made of:
    # the row could not tell Classic's from theirs. Another one stands in for it
    set_property(TEST GuiThemeLaysItsSheetOnce_tests_run GuiThemeLaysItsSheetOnceFromDark_tests_run
                 APPEND PROPERTY ENVIRONMENT "QT_STYLE_OVERRIDE=Windows")
endif()
fc_add_gui_test(GuiTaskPanelWidthDocked_tests_run task-panel-content-width.py --timeout 240)
set_property(TEST GuiTaskPanelWidthDocked_tests_run APPEND PROPERTY ENVIRONMENT "GT_KIND=docked")
fc_add_gui_test(GuiTaskPanelWidthCombo_tests_run task-panel-content-width.py --timeout 240)
set_property(TEST GuiTaskPanelWidthCombo_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_KIND=combo"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/task-panel-width-combo.user.cfg")
# The idle task panel fits the Combo View at its fresh width (register 771):
# no horizontal scroll bar; a dock the user never dragged as wide as the idle
# command boxes need (a quarter of the window at most), kept for the session;
# dragged narrower, the user's width kept and the titles elided with "...";
# 501's widen and restore unchanged.
fc_add_gui_test(GuiTaskBoxFitsFreshWidth_tests_run task-box-fits-fresh-width.py --timeout 240)
# The width the idle need gives that dock is never kept as the user's: not by an
# overlay it goes into, nor over a restart; one the user dragged is, both ways.
# Seven sessions, one after another
fc_add_gui_test(GuiTaskDockWidthKept_tests_run task-dock-width-kept.py --timeout 900)
# A panel a few pixels wider than the dock gives those pixels back when it is
# closed (register 945)
fc_add_gui_test(GuiTaskDockSmallWidening_tests_run task-dock-small-widening.py --timeout 300)
# A dock opened for the first time is as high as it asks to be, in a new profile
# and in one with a saved layout; a height the user dragged stays (register 942).
# Ten sessions, one after another
fc_add_gui_test(GuiDockOpensAtItsOwnHeight_tests_run dock-opens-at-its-own-height.py
                --timeout 900)
# A panel that was a window of its own once, given back to the main window by a
# look, leaves the 3D view its room (register 1122)
fc_add_gui_test(GuiDockOnceAWindow_tests_run dock-once-a-window.py --timeout 240)

# The main window of a new profile fills the screen, with a file too, and one
# that was given a size or maximized has it at the next start (register 1160).
# Eight sessions, one after another, without the rows' profile
fc_add_gui_test(GuiFirstWindow_tests_run first-window.py
                --timeout 900)
# The look is changed after a sketch was edited, and while one is: its solver's
# line kept the style of before, which is deleted then (register 1439)
fc_add_gui_test(GuiLookAfterASketch_tests_run look-after-a-sketch.py
                --timeout 240)
# Every workbench's task panel can be made 280 px wide: a page not shown is not
# counted, a number field takes its value, a long text ends in "..." or is
# wrapped (register 1116)
fc_add_gui_test(GuiTaskPanelFits280_tests_run task-panel-fits-280.py
                --timeout 600)
fc_add_gui_test(GuiTaskPanelFits280Light_tests_run task-panel-fits-280-light.py
                --timeout 600)
# and with each of its tabs and choices used, not only as it opens
fc_add_gui_test(GuiTaskPanelChoices280_tests_run task-panel-choices-280.py
                --timeout 480)
fc_add_gui_test(GuiTaskPanelChoices280Light_tests_run task-panel-choices-280-light.py
                --timeout 480)
# The panel of an assembly joint has its command's name for a title, where it had
# none (register 1432)
fc_add_gui_test(GuiJointPanelHasItsTitle_tests_run joint-panel-has-its-title.py
                --timeout 240)
# A dialog's form is never squeezed below what its layout needs, whatever
# minimum width its .ui gives it: the Welding Symbol form in the Classic look,
# docked, docked wider by a drag, and in an overlay (register 854)
fc_add_gui_test(GuiTaskFormLeastWidth_tests_run task-form-least-width-honoured.py
                --timeout 240)
# A PartDesign panel shows its texts whole while there is room, asks for that
# much while nobody has dragged its width, and ends a cut text in "..." with
# the whole of it in the hint: five panels, docked, in an overlay, dragged
fc_add_gui_test(GuiPanelTextsWhole_tests_run panel-texts-whole-while-room.py
                --timeout 600)
# ... and below that width only those that have no room: four panels docked, at
# their least width and up to 60 px above it (register 1155)
fc_add_gui_test(GuiPanelTextsCutOnlyWhereTheyMust_tests_run
                panel-texts-cut-only-where-they-must.py --timeout 400)
fc_add_gui_test(GuiPanelTextsCutOnlyWhereTheyMustLight_tests_run
                panel-texts-cut-only-where-they-must.py --timeout 400)
set_property(TEST GuiPanelTextsCutOnlyWhereTheyMustLight_tests_run
             APPEND PROPERTY ENVIRONMENT "GT_KIND=Light")
fc_add_gui_test(GuiPanelTextsCutOnlyWhereTheyMustDark_tests_run
                panel-texts-cut-only-where-they-must.py --timeout 400)
set_property(TEST GuiPanelTextsCutOnlyWhereTheyMustDark_tests_run
             APPEND PROPERTY ENVIRONMENT "GT_KIND=Dark")
# ... and it comes to rest at each width, its page's height at the scroll bar's
# edge and its axis button beginning to blink (register 1178)
fc_add_gui_test(GuiPanelTextsSettle_tests_run panel-texts-settle-at-each-width.py --timeout 480)
# ... and a button's text is whole or ends in "...", by what is drawn and not by a
# reckoning (register 1186)
fc_add_gui_test(GuiPanelTextsByInk_tests_run panel-texts-whole-or-dotted-by-ink.py)
# ... and a number in it is never cut, docked, in an overlay, dragged narrow, in
# Classic and Dark: the names give way (register 953)
fc_add_gui_test(GuiPanelNumbersWholeClassic_tests_run panel-numbers-whole.py --timeout 600)
fc_add_gui_test(GuiPanelNumbersWholeDark_tests_run panel-numbers-whole.py --timeout 600)
set_property(TEST GuiPanelNumbersWholeDark_tests_run APPEND PROPERTY ENVIRONMENT "GT_KIND=Dark")
# The Light and Dark packs switch the window to the custom title bar, and this
# test runs through that switch: it is what guards the window being Qt's
# active window again after it. On X11 it was not -- no overlaid panel had the
# focus and none showed its title, 30 PASS 2 FAIL in every run under Xvfb and
# under a window manager alike (2026-12-01; not a race lost under load, as
# this comment said while the test was registered with
# CUSTOMTITLEBARKIT_MODE=native to stay clear of it). Fixed in
# CustomTitleBarWindow::setMode, and the test is registered without the
# variable since.

# The navigation cube slides along its edge, out from under an overlaid dock
# or a task panel shown over its view, and back when the panel goes; the
# docks leave it no room any more (docs/HandsOnQueue.md entry 76).
fc_add_gui_test(GuiNaviCubeClearOfPanels_tests_run
                navicube-clear-of-panels.py
                --timeout 240)

# A pre-selection macro's tip stands in its corner of the view, and of what
# the overlay panels leave of it (docs/HandsOnQueue.md entry 245).
fc_add_gui_test(GuiPreselTipClearOfPanels_tests_run
                presel-tip-clear-of-panels.py
                --timeout 240)

# Where lines are highlighted over one another -- the same edge, coinciding
# edges, crossing lines, a hidden line solid and dashed, a point -- the
# render engine draws what "Legacy" draws, also with an on-top order in the
# scene (docs/HandsOnQueue.md entry 250). Once per renderer, MSAA 4x (the
# test profile turns it off; entry 250 hid behind that too).
fc_add_gui_test(GuiHighlightLineMatrixEngine_tests_run
                highlight-line-matrix.py
                --timeout 300)
set_property(TEST GuiHighlightLineMatrixEngine_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_RENDER_TYPE=bgfx - OpenGL;GT_AA=3")
# And on the backend the platform draws with by default -- Metal on macOS,
# Direct3D 11 on Windows -- which the leg above, OpenGL by name, never
# measures there. On Linux the default is OpenGL: this leg runs the one
# above again, kept rather than left out by platform.
fc_add_gui_test(GuiHighlightLineMatrixDefault_tests_run
                highlight-line-matrix.py
                --timeout 300)
set_property(TEST GuiHighlightLineMatrixDefault_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_RENDER_TYPE=Default;GT_AA=3")
fc_add_gui_test(GuiHighlightLineMatrixLegacy_tests_run
                highlight-line-matrix.py
                --timeout 300)
set_property(TEST GuiHighlightLineMatrixLegacy_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_RENDER_TYPE=Legacy;GT_AA=3")

# The navigation cube's axes are drawn over the cube's faces, where they ran
# behind them from most directions, and the corner coordinate system is off
# unless asked for (docs/HandsOnQueue.md entry 75).
fc_add_gui_test(GuiNaviCubeAxesOverTheCube_tests_run
                navicube-axes-over-the-cube.py
                --timeout 180)

# The navigation cube's axis labels take their colour from the theme; one set
# by hand wins.
fc_add_gui_test(GuiNavicubeAxisLabelTheme_tests_run
                navicube-axis-label-theme.py
                --timeout 180)

# Library paths in the Gui (docs/LibraryPaths.md 3.9): the report of a
# document's open with "Use the settings' folder" (Q2), and the question on
# a changed setting (Q8).
fc_add_gui_test(GuiLibraryPaths_tests_run
                library-paths.py
                --timeout 180)

# A copy linking into a document never saved (docs/LibraryPaths.md sec 12):
# pasted after it is gone, the snapshot opens as a document never saved, and
# the save of what it was pasted into asks for its file first.
fc_add_gui_test(GuiXLinkSnapshotSave_tests_run
                xlink-snapshot-save.py
                --timeout 180)

# A capture of a shape that just appeared has its edges. A coarse-first
# shape's edges wait for its exact faces, and the refine that brings them
# is asked by the level plan ~300 ms after the camera settles; the plan's
# "owes" was cleared by the next frame, so View.saveImage() right after a
# shape appeared captured faces without edges (the mac's OCCT fillet
# pictures, 2026-10-19). A frame with a waiting capture now asks the plan's
# question itself. A box, a filleted box and a cylinder, new and edited.
fc_add_gui_test(GuiCaptureWaitsForExactEdges_tests_run
                capture-waits-for-exact-edges.py
                --timeout 180)

# File > Export with Linked Files (docs/TransactionLogJournal.md sec 35 L7): the
# dialog lists the set, writes it into a new folder, and asks before
# writing into one that is not empty.
fc_add_gui_test(GuiExportLinkedSet_tests_run
                export-linked-set.py
                --timeout 180)

# File > Import a Linked Set (docs/TransactionLogJournal.md sec 35 L6): the dialog
# pairs another copy of the set with ours, imports it as branches and
# merges it as one undo step.
fc_add_gui_test(GuiImportLinkedSet_tests_run
                import-linked-set.py
                --timeout 180)
fc_add_gui_test(GuiImportClash_tests_run
                import-clash.py
                --timeout 120)

# A drag out of an Auto Delete link group (docs/TransactionLogJournal.md sec
# 37.12): a move, not the removal the mode makes of an element taken out.
fc_add_gui_test(GuiLinkGroupDragOut_tests_run
                link-group-drag-out.py
                --timeout 120)

# A link in a part that links to that part is refused, and a file with one opens.
fc_add_gui_test(GuiLinkInItself_tests_run
                link-in-itself.py
                --timeout 120)

# A hidden object a link does not show is not meshed at an open.
fc_add_gui_test(GuiLinkHiddenChildUnbuilt_tests_run
                link-hidden-child-unbuilt.py
                --timeout 180)

# A set's merge says first what will not resolve after it
# (docs/TransactionLogJournal.md sec 35.6 Q4, 35.16 G5), and offers to merge
# the file kept ours that it needs.
fc_add_gui_test(GuiImportLinkedSetReferences_tests_run
                import-linked-set-references.py
                --timeout 180)

# A linked set's import leaves its files to be saved (docs/TransactionLogJournal.md
# sec 35.18): each file given a branch is marked modified.
fc_add_gui_test(GuiSetImportMarksModified_tests_run
                set-import-marks-modified.py
                --timeout 180)

# A paste assigned onto an object here takes the look brought too, unless
# unchecked (docs/TransactionLogJournal.md sec 35.18).
fc_add_gui_test(GuiPasteAssignLook_tests_run
                paste-assign-look.py
                --timeout 120)

# A save merges what another process saved into the file, says it while
# idle, and puts a conflict to the merge (docs/TransactionLogJournal.md sec 29.8).
fc_add_gui_test(GuiSaveMergesAnotherProcess_tests_run
                save-merges-another-process.py
                --timeout 180)

# Whichever way the window saves, a command's too: what another process saved is
# merged, or the save stops and writes nothing (register 1379)
fc_add_gui_test(GuiSaveTakesInAnothersSave_tests_run
                save-takes-in-anothers-save.py
                --timeout 480)

# A wholly different document in the place of an open one's file: Save and Revert are
# refused with that reason, nothing is merged, and the panel says so (register 1059)
fc_add_gui_test(GuiAnotherDocumentInTheFilesPlace_tests_run
                another-document-in-the-files-place.py
                --timeout 180)

# In an annotation's panel the Pick button gives way before the name of what it is on
# (register 1238)
fc_add_gui_test(GuiPMIPickGivesWay_tests_run
                pmi-pick-gives-way.py
                --timeout 240)

# The list of what an annotation is on shows its lines whole, and never scrolls sideways
# (register 1245)
fc_add_gui_test(GuiPMIElementsListWhole_tests_run
                pmi-elements-list-whole.py
                --timeout 240)

# An overlay panel dragged narrower than its task panel stops there and does not jump
# (register 1239)
fc_add_gui_test(GuiOverlayStopsAtItsLeastWidth_tests_run
                overlay-stops-at-its-least-width.py
                --timeout 240)

# A standard save asks about lost content only where there is some: a card of
# the program's own library is none (register 1263)
fc_add_gui_test(GuiStandardSaveAsksOnlyForOwnContent_tests_run
                standard-save-asks-only-for-own-content.py
                --timeout 240)

# The name a script gives decides the format of its file, and the window's Save writes a file
# of the right name beside one that has the other's (register 1220)
fc_add_gui_test(GuiNamedFormatSaves_tests_run
                named-format-saves.py
                --timeout 240)

# The Clipping panel is as wide as its dock: its fields grow with it, and
# nothing in it is cut (register 1307)
fc_add_gui_test(GuiClippingPanelFollowsItsDock_tests_run
                clipping-panel-follows-its-dock.py
                --timeout 300)

# Every save names who asked for it (docs/HandsOnQueue.md entry 167).
fc_add_gui_test(GuiSaveTrigger_tests_run
                save-trigger.py
                --timeout 180)

# A Save that puts a document beside its old file asks before it replaces one (register 1261)
fc_add_gui_test(GuiAskBeforeReplacing_tests_run
                ask-before-replacing.py
                --timeout 240)

# The Assembly workbench's tests in the GUI (TestAssemblyWorkbench.py): the
# panels, the tree and the 3D view the headless run skips. 751 of them, 1132
# s alone on 2026-11-17 at a load of 8 -- 1200 s in ctest beside the others
# cut it off after 581, all passing. 777 by 2026-12-07: 1666 s alone on a
# Windows box, 134 s under the one test's 1800 s, and it ran out in a column.
# So three tests, one per part of the module list in name order
# (assembly-workbench-suite.py's PART_STARTS; every module in exactly one):
# A..E 473 s alone, TestFlexible* 589 s, TestFreeze.. 569 s -- each part's
# limit about twice its time alone. On a Windows box on 2026-12-12 parts 2
# and 3 took 675 s and 761 s alone, all passing, where Linux takes about
# 420 s and 252 s: 1.6 and 3.0 times. Their limits are about twice the
# slower box's time; part 1 stays at 1200.
fc_add_gui_test(GuiAssemblyWorkbenchPart1_tests_run
                assembly-workbench-suite.py
                --timeout 1200)
set_property(TEST GuiAssemblyWorkbenchPart1_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_ASSEMBLY_PART=1/3")
fc_add_gui_test(GuiAssemblyWorkbenchPart2_tests_run
                assembly-workbench-suite.py
                --timeout 1400)
set_property(TEST GuiAssemblyWorkbenchPart2_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_ASSEMBLY_PART=2/3")
fc_add_gui_test(GuiAssemblyWorkbenchPart3_tests_run
                assembly-workbench-suite.py
                --timeout 1600)
set_property(TEST GuiAssemblyWorkbenchPart3_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_ASSEMBLY_PART=3/3")

# An exploded view played by an Animation in a served document: the clip
# carries the parts' moves as tracks and the steps' trails as sequences
# (docs/AssemblyExplode.md sec 4).
fc_add_gui_test(GuiServeExplode_tests_run serve-explode.py --timeout 300)

# The FEM workbench's GUI tests (TestFemGui.py): view providers and their
# scene graphs, e.g. a mesh's colours by node and by element.
fc_add_gui_test(GuiFemWorkbench_tests_run
                fem-workbench-suite.py
                --timeout 600)

# A post-processing object's empty data saves with no error (register 767:
# std::cerr, a red line in the report view on every edit's undo step), and a
# new Warp filter shows the field its input shows (register 766).
fc_add_gui_test(GuiFemPostQuietAndWarpField_tests_run
                fem-post-quiet-and-warp-field.py
                --timeout 180)
# A filter function for a result without data is made with its own defaults (1532).
fc_add_gui_test(GuiFemFunctionWithoutData_tests_run fem-function-without-data.py
                --timeout 180)

# The GUI-only unit test modules (FreeCAD.__unit_test__ in a GUI start; the
# console run, FreeCADCmd -t, never sees them), one test per module through
# unit-module-suite.py: GT_UT_WB the workbench it activates (empty: none),
# GT_UT_MOD the module it loads. Written out one by one, not through a
# function: the Windows runner reads these calls from this file. The
# modules left out, and why, are in the script's docstring.
fc_add_gui_test(GuiUnitPart_tests_run unit-module-suite.py --timeout 300)
set_property(TEST GuiUnitPart_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=PartWorkbench" "GT_UT_MOD=TestPartGui")
fc_add_gui_test(GuiUnitPartDesign_tests_run unit-module-suite.py --timeout 600)
set_property(TEST GuiUnitPartDesign_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=PartDesignWorkbench" "GT_UT_MOD=TestPartDesignGui")
fc_add_gui_test(GuiUnitDraft_tests_run unit-module-suite.py --timeout 300)
set_property(TEST GuiUnitDraft_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=DraftWorkbench" "GT_UT_MOD=TestDraftGui")
fc_add_gui_test(GuiUnitTechDraw_tests_run unit-module-suite.py --timeout 600)
set_property(TEST GuiUnitTechDraw_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=TechDrawWorkbench" "GT_UT_MOD=TestTechDrawGui")
fc_add_gui_test(GuiUnitArch_tests_run unit-module-suite.py --timeout 600)
set_property(TEST GuiUnitArch_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=BIMWorkbench" "GT_UT_MOD=TestArchGui")
fc_add_gui_test(GuiUnitCAM_tests_run unit-module-suite.py --timeout 300)
set_property(TEST GuiUnitCAM_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=CAMWorkbench" "GT_UT_MOD=TestCAMGui")
fc_add_gui_test(GuiUnitOpenSCAD_tests_run unit-module-suite.py --timeout 300)
set_property(TEST GuiUnitOpenSCAD_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=OpenSCADWorkbench" "GT_UT_MOD=TestOpenSCADGui")
fc_add_gui_test(GuiUnitWeb_tests_run unit-module-suite.py --timeout 300)
set_property(TEST GuiUnitWeb_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=WebWorkbench" "GT_UT_MOD=TestWebGui")
fc_add_gui_test(GuiUnitSandbox_tests_run unit-module-suite.py --timeout 300)
set_property(TEST GuiUnitSandbox_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=" "GT_UT_MOD=SandboxGui")
# The sandbox's GUI modules that FreeCAD.__unit_test__ does not list: they
# ran only when somebody named them (docs/Sandbox.md's gates).
fc_add_gui_test(GuiUnitSandboxForms_tests_run unit-module-suite.py --timeout 300)
set_property(TEST GuiUnitSandboxForms_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=" "GT_UT_MOD=SandboxForms")
fc_add_gui_test(GuiUnitSandboxWidgets_tests_run unit-module-suite.py --timeout 300)
set_property(TEST GuiUnitSandboxWidgets_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=" "GT_UT_MOD=SandboxWidgets")
fc_add_gui_test(GuiUnitSandboxPanels_tests_run unit-module-suite.py --timeout 300)
set_property(TEST GuiUnitSandboxPanels_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=" "GT_UT_MOD=SandboxPanels")
fc_add_gui_test(GuiUnitSandboxSelection_tests_run unit-module-suite.py --timeout 300)
set_property(TEST GuiUnitSandboxSelection_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=" "GT_UT_MOD=SandboxSelection")
fc_add_gui_test(GuiUnitSandboxSessionDoc_tests_run unit-module-suite.py --timeout 300)
set_property(TEST GuiUnitSandboxSessionDoc_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=" "GT_UT_MOD=SandboxSessionDoc")
fc_add_gui_test(GuiUnitSandboxHostFiles_tests_run unit-module-suite.py --timeout 300)
set_property(TEST GuiUnitSandboxHostFiles_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=" "GT_UT_MOD=SandboxHostFiles")
fc_add_gui_test(GuiUnitMenu_tests_run unit-module-suite.py --timeout 300)
set_property(TEST GuiUnitMenu_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=TestWorkbench" "GT_UT_MOD=Menu")
fc_add_gui_test(GuiUnitMaterial_tests_run unit-module-suite.py --timeout 300)
set_property(TEST GuiUnitMaterial_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=MaterialWorkbench" "GT_UT_MOD=TestMaterialsGui")
# An object whose own file in a folder cannot be read: three of these claims are of the
# window's files, and are skipped where the console runs them (register 1607, 1612).
fc_add_gui_test(GuiUnitUnreadObject_tests_run unit-module-suite.py --timeout 600)
set_property(TEST GuiUnitUnreadObject_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=" "GT_UT_MOD=parttests.UnreadObjectTest")
fc_add_gui_test(GuiUnitUnreadFileKept_tests_run unit-module-suite.py --timeout 600)
set_property(TEST GuiUnitUnreadFileKept_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_UT_WB=" "GT_UT_MOD=parttests.UnreadFileKeptTest")

# The animation timeline driven as a user drives it (docs/Animation.md 3.9,
# 6): scrub, drag and delete keys, the key menu, Play / Pause / Stop, the
# property editor's marks and I key, Record of a property and of a view's,
# none of it marking the document modified.
fc_add_gui_test(GuiAnimationTimeline_tests_run animation-timeline.py --timeout 240)

# The timeline costs nothing per change in a large document: a change in
# 20000 objects at most twice one in 50 (it scanned the document for its
# Animation on every change of every object, dell 2026-11-27).
fc_add_gui_test(GuiAnimationTimelineLargeDocument_tests_run
                animation-timeline-large-document.py --timeout 600)

# The PMI workbench driven as a user drives it (docs/GDandT.md sec 3, 5-8):
# picks on the Body's tip become solid references, the commands make a
# tolerance, datums and dimensions, the callouts are drawn, PartDesign
# offers the PMI tool bar while the set is active, undo takes one away.
fc_add_gui_test(GuiPMIWorkbench_tests_run pmi-workbench.py --timeout 300)
# One edge, several equal holes, picks that are no dimension: PMI_Dimension (972)
fc_add_gui_test(GuiPMIDimensionPicks_tests_run pmi-dimension-picks.py --timeout 200)
# An annotation is one object, on its own references; a document of before opens so,
# unmarked; an axis is drawn while its annotation is selected (975)
fc_add_gui_test(GuiPMIOwnReferences_tests_run pmi-own-references.py --timeout 200)
# A double click on an annotation, in the tree or in the 3D view, opens its panel: the
# deviations, decimals, a note's text, the text height; OK one undo step, Cancel and Esc
# put back (974)
fc_add_gui_test(GuiPMIEditPanel_tests_run pmi-edit-panel.py --timeout 200)
# What an annotation is on, a list in its panel: Pick replaces, Ctrl and the plus
# add, the minus and Ctrl take out; the kinds the elements have (1143)
fc_add_gui_test(GuiPMIReferenceList_tests_run pmi-reference-list.py --timeout 300)
# A line of that list lights its element while the pointer is on it, and never after;
# Delete takes the line out and not the annotation (1143)
fc_add_gui_test(GuiPMIListLights_tests_run pmi-list-lights.py --timeout 200)
# A document closed, or its view undocked, whose view has shown a task panel
fc_add_gui_test(GuiViewGoneAfterItsPanel_tests_run view-gone-after-its-panel.py --timeout 120)
# Another document's tab, or the Start page, does not come to the front by itself, where a
# panel changes its tab or a dock is closed that has the keyboard (register 1543). The tree and
# the task panel are tabs of one dock, as the main window is built: from a user.cfg
fc_add_gui_test(GuiDocumentTabsStay_tests_run document-tabs-stay.py --timeout 540)
set_property(TEST GuiDocumentTabsStay_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/document-tabs-stay.user.cfg")
# The key the system deletes with, Backspace on macOS, takes a line out of the list that
# has the keyboard and not the object selected (1536)
fc_add_gui_test(GuiDeleteKeyOfTheSystem_tests_run delete-key-of-the-system.py --timeout 300)
# The panel goes on to the next annotation double clicked: it stays up, each one an
# undo step, Cancel takes back everything since it opened, the one shown is the one
# that is dragged (1150, first part)
fc_add_gui_test(GuiPMIPanelNext_tests_run pmi-panel-next.py --timeout 300)
# The panel follows the selection, in the tree and in the view; another one pressed on is
# taken and dragged, past the platform's drag distance only (1150, second part)
fc_add_gui_test(GuiPMIPanelFollows_tests_run pmi-panel-follows.py --timeout 300)
# On a part in something moved, in an assembly, behind a link: the target where it was
# picked, the panel's pick, what applies, the drag; one part in two places refused (1275)
fc_add_gui_test(GuiPMIInAMovedContainer_tests_run pmi-in-a-moved-container.py --timeout 300)
# In edit an annotation is lit and selected as any other, not the face behind it; a click
# moves nothing, a drag selects nothing, a waiting Pick goes through to the face (1240)
fc_add_gui_test(GuiPMISelectInEdit_tests_run pmi-select-in-edit.py --timeout 500)
# Delete on the annotation in edit: the panel goes on to the next one of the PMI view, else
# of the group, else closes; a step of its own, Cancel brings back all (1241)
fc_add_gui_test(GuiPMIDeleteInEdit_tests_run pmi-delete-in-edit.py --timeout 400)
# Reattach: an annotation's panel says what it is on and has a Pick button for each
# side; a face picked is taken at once, the annotations on the same place along; one
# that does not suit is refused; one undo step; from the menu on a missing one (975)
fc_add_gui_test(GuiPMIReattach_tests_run pmi-reattach.py --timeout 200)
# Picked onto an edge that goes another way a dimension turns with it: placed by
# the program, moved by hand, and under one moved by hand (register 1142).
fc_add_gui_test(GuiPMIRepickTurns_tests_run pmi-repick-turns.py --timeout 200)
# A dimension just made is read from where the user looks, the PMI view's or the 3D
# view's: the plane that faces them, never from behind; turned to elsewhere it stays (1273).
fc_add_gui_test(GuiPMIPlaneByTheReader_tests_run pmi-plane-by-the-reader.py --timeout 200)
# Dragged with its panel up: the pointer's shape says where to press; a dimension's
# value goes along its line under the pointer, past an arrow too; in the Gesture
# style a left drag on its strokes moves it and the view stays; an annotation of a
# STEP file dragged comes under the pointer in its own drawing (974)
fc_add_gui_test(GuiPMIDrag_tests_run pmi-drag.py --timeout 300)
# The same where a link shows the part: at every place it is shown, and not where the hidden
# part itself would have it (1315)
fc_add_gui_test(GuiPMIDragThroughALink_tests_run pmi-drag-through-a-link.py --timeout 300)
# What is lit under the pointer and changes there, a dragged dimension, a box whose length
# a script sets, is lit in every picture, not from the second on (1253)
fc_add_gui_test(GuiHighlightInTheSamePicture_tests_run highlight-in-the-same-picture.py
                --timeout 200)
# Lit: under the pointer and selected an annotation and the outline of its faces
# are drawn in the two colours of the preferences, in another where a highlight is
# the annotation's own colour; lit by its face the same; and under the pointer with
# its panel up. By the render engine and by Coin, read from the view's frame (1112)
fc_add_gui_test(GuiPMILight_tests_run pmi-light.py --timeout 400)
# What is lit from the tree stays lit when something of it changes, by the
# render engine and by Coin: a dimension, whose outline is such a change, and
# an ordinary box; cleared, hidden or deleted, nothing is left (register 1133).
fc_add_gui_test(GuiLitFromTreeStaysLit_tests_run
                lit-from-tree-stays-lit.py --timeout 300)
# Narrow: each kind's panel can be 240 px wide in Classic and Dark, nothing that
# cannot cut its text asks for more, the short texts have their full words in the
# tooltips, and a long word, name or combo entry does not widen it (1115)
fc_add_gui_test(GuiPMIPanelWidth_tests_run pmi-panel-width.py --timeout 300)
# The plane chosen in the panel: automatic, along the face, the part's three, the
# present view's; seen at once, the drag then in it; a width only those that hold
# its line, a diameter none (1114)
fc_add_gui_test(GuiPMIPlane_tests_run pmi-plane.py --timeout 300)
# A datum's letter in its panel: the tolerances citing the datum read the new one at
# once, one undo step; one in use or no letter is refused with the reason (1161)
fc_add_gui_test(GuiPMIDatumLetter_tests_run pmi-datum-letter.py --timeout 200)

# The 3D model's PMI on a TechDraw page (docs/GDandT.md sec 9, P4): Import
# Model Annotations makes linked callouts, drawn on the page, in its SVG and
# by the vg renderer; the 3D value changed, the drawing follows.
fc_add_gui_test(GuiPMITechDrawCallouts_tests_run pmi-techdraw-callouts.py --timeout 240)

# register 1481: a PMI view whose cut is tilted against it is drawn whole on a page, and one
# notice says which and what helps, not again while nothing changed
fc_add_gui_test(GuiPMITechDrawTiltedCut_tests_run pmi-techdraw-tilted-cut.py --timeout 300)

# A TechDraw page from PMI views (docs/GDandT.md sec 9 item 6): the command
# makes a view per PMI view, a section for a clipped one; once projected,
# each gets what its PMI view shows.
fc_add_gui_test(GuiPMITechDrawPageFromViews_tests_run pmi-techdraw-page-from-views.py --timeout 240)
# A PMI view's camera saved again, and Sync PMI Views with nothing, a PMI view or a page
fc_add_gui_test(GuiPMISavedCameraToThePage_tests_run pmi-saved-camera-to-the-page.py --timeout 180)
# PMI views drawn on a page that is there: chosen when asked, or selected with them
fc_add_gui_test(GuiPMIViewsOntoAPage_tests_run pmi-views-onto-a-page.py --timeout 180)

# A composite frame's lower row after a STEP export and import: in its upper's PMI
# view, drawn there, and on a drawing page made of it, which lost it (1294)
fc_add_gui_test(GuiPMICompositeRowView_tests_run pmi-composite-row-view.py --timeout 600)

# The coordinate systems of a STEP file's supplemental geometry, by the three
# ways in of the window: whole and not faulty, with no recompute after (1311)
fc_add_gui_test(GuiPMIStepCoordinateSystems_tests_run pmi-step-coordinate-systems.py --timeout 200)

# A PMI view of a part seen only through a turned link: what faces the reader, its
# plane, a page and a file of it, by where the part is seen (1276)
fc_add_gui_test(GuiPMIViewThroughALink_tests_run pmi-view-through-a-link.py --timeout 240)

# Page From PMI Views and Sync PMI Views are one undo step each (872); what an
# import does not bring over is told in a notice, with the reasons (873).
fc_add_gui_test(GuiPMITechDrawOneStepAndTold_tests_run pmi-techdraw-one-step-and-told.py --timeout 240)

# Import Model Annotations on a view in a projection group or a clip group, on a
# section, a detail, and a view on no page: what is made is drawn, or told (881).
fc_add_gui_test(GuiPMITechDrawOnGroups_tests_run pmi-techdraw-on-groups.py --timeout 240)

# An angle between two flat faces of the 3D model becomes TechDraw's angle
# dimension, showing the 3D one's number, the frames off its arc (882).
fc_add_gui_test(GuiPMITechDrawAngle_tests_run pmi-techdraw-angle.py --timeout 240)

# The line of an imported diameter or radius is level, in every dimension style (990).
fc_add_gui_test(GuiPMITechDrawSizesLevel_tests_run pmi-techdraw-sizes-level.py --timeout 240)

# Imported marks make way for the dimensions, balloons and notes the user has
# on the page already, which never move (877).
fc_add_gui_test(GuiPMITechDrawRoomForOwnItems_tests_run pmi-techdraw-room-for-own-items.py --timeout 240)

# PMI views (docs/GDandT.md sec 6.3): activated, a view sets the camera, shows
# only its members and clips; an annotation made in it joins it, in its plane;
# let go, the camera and clipping come back; the command makes one.
fc_add_gui_test(GuiPMIViews_tests_run pmi-views.py --timeout 300)
# A PMI view's cut is filled, on OpenGL and on Vulkan, and an edit of its clip or its
# objects leaves the camera alone (1305). A row per backend, named in the profile
fc_add_gui_test(GuiPMIViewClip_gl_tests_run pmi-view-clip.py --timeout 180)
set_property(TEST GuiPMIViewClip_gl_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_CLIP_BACKEND=OpenGL"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/vulkan-default-named-gl.user.cfg")
if(UNIX AND NOT APPLE)
  fc_add_gui_test(GuiPMIViewClip_vulkan_tests_run pmi-view-clip.py --timeout 180)
  set_property(TEST GuiPMIViewClip_vulkan_tests_run APPEND PROPERTY ENVIRONMENT
               "GT_CLIP_BACKEND=Vulkan"
               "FC_BGFX_READBACK_SHARE=0"
               "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/vulkan-default-named-vulkan.user.cfg")
endif()
# Save current camera on a PMI view that is active in the 3D view
fc_add_gui_test(GuiPMISaveCameraWhileActive_tests_run pmi-save-camera-while-active.py --timeout 120)
# A PMI view comes with the annotations that face the reader, or those selected; an
# annotation's menu puts it into one or takes it out; the page command asks about an
# empty one and says the true reason; both page commands on TechDraw's tool bar (1124)
fc_add_gui_test(GuiPMIViewsFilled_tests_run pmi-views-filled.py --timeout 300)
# The annotations under their PMI views in the tree, put in and taken out by drag, by
# menu; a PMI view's eye and Space, the document's or, with one active, that 3D view's
# alone; its two camera entries; what a deletion leaves (1127)
fc_add_gui_test(GuiPMIViewsTree_tests_run pmi-views-tree.py --timeout 400)

# The PMI tools while an annotation is in edit, and a new one open in edit (1254)
fc_add_gui_test(GuiPMIToolsWhileInEdit_tests_run pmi-tools-while-in-edit.py --timeout 300)

# An annotation made while an assembly is in edit gives that its edit back (1254)
fc_add_gui_test(GuiPMIToolsBesideAssembly_tests_run
                pmi-tools-beside-assembly.py
                --timeout 180)

# "Toggle selecting group" in the tree's menus says what it does, and does so (1257)
fc_add_gui_test(GuiSelectingGroupSays_tests_run selecting-group-says.py --timeout 120)

# A PMI view made active in a browser's own view, from a callout's menu: its
# hides in that client's visibility, the client asked to take its camera and
# to restore it, on a view-only connection, no 3D view opened on the host.
# The browser leg (serve-pmi-view-browser.py: the page's camera turned and
# put back) is not registered: it needs node, puppeteer-core and a Chrome.
fc_add_gui_test(GuiServePMIView_tests_run serve-pmi-view.py --timeout 200)

# A part cut open is filled and hatched where it is cut in a real browser's view, by
# its pixels (1305). Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiServeCutBrowser_tests_run
                serve-cut-browser.py
                --timeout 300)

# A Part measurement in a real browser's view: its lines, and its numbers once, also after it is
# made again and after the view is turned (register 1486). Needs what the row above needs.
if(BUILD_PART)
    fc_add_gui_test(GuiServeMeasureBrowser_tests_run
                    serve-measure-browser.py
                    --timeout 300)
endif()

# register 1475: while the handle of View > Clipping Plane shows nothing else is picked in its
# 3D view, as a PMI view's clipping has it by the same means
fc_add_gui_test(GuiClipPlaneHandlePicking_tests_run clip-plane-handle-picking.py --timeout 120)

# Set Up Clipping: where a PMI view cuts the part open, set with a handle in the 3D
# view and by number beside it (1306)
fc_add_gui_test(GuiPMIClipOnScreen_tests_run pmi-clip-on-screen.py --timeout 240)

# Many selected elements of one shape share its vertices: the geometry handed to the
# graphics side grows with their number, not with their number times the shape (1551)
fc_add_gui_test(GuiSelectedElementsShareTheShape_tests_run
                selected-elements-share-the-shape.py --timeout 400)

# View Direction: where a 3D view looks from, set by angles and about a chosen point, and
# saved into a PMI view (1497)
fc_add_gui_test(GuiViewDirectionPanel_tests_run view-direction-panel.py --timeout 240)
fc_add_gui_test(GuiPMIViewDirection_tests_run pmi-view-direction.py --timeout 180)

# A PMI view made active in a real browser's view (docs/GDandT.md sec 10.16).
# Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without.
fc_add_gui_test(GuiServePmiViewBrowser_tests_run
                serve-pmi-view-browser.py
                --timeout 600)

# What applies to a face (sec 6.5): a callout selected outlines its faces, a face
# lights no callout (register 1156); the query panel lists what applies to it.
fc_add_gui_test(GuiPMIQuery_tests_run pmi-query.py --timeout 300)
# An annotation is lit in one colour, wherever the pointer comes from: a face it is
# on, the tree, its panel; and a command selects the annotations attached to picked
# geometry, and the geometry of picked annotations (register 1156)
fc_add_gui_test(GuiPMILitInOneColour_tests_run pmi-lit-in-one-colour.py --timeout 300)
# So too with an annotation's panel up, opened on it or gone on to it from another one:
# either the view lights it or it lights itself, never both (register 1211)
fc_add_gui_test(GuiPMILitOnce_tests_run pmi-lit-once.py --timeout 600)
fc_add_gui_test(GuiPMISelectAttached_tests_run pmi-select-attached.py --timeout 200)

# A feature whose name is one letter is edited as any other: its path lost its
# body, and the program ended
fc_add_gui_test(GuiPdEditOfAOneLetterName_tests_run pd-edit-of-a-one-letter-name.py
                --timeout 200)

# OK on a feature that cannot be made says where to find it, as its panel goes
# (register 1165)
fc_add_gui_test(GuiPdInputErrorSaysWhere_tests_run pd-input-error-says-where.py --timeout 120)

# A drawing value reads in the Property View and its panel as the drawing
# gives it (register 724): 0.254 read "0.25 mm" at the user's 2 decimals.
fc_add_gui_test(GuiPMIValuesShownExact_tests_run pmi-values-shown-exact.py --timeout 240)

# The GD&T of a STEP file (sec 5.1): NIST CTC-01 through ImportGui, at once and
# progressively, gives what the headless import gives, none invalid, drawn.
fc_add_gui_test(GuiPMIStep_tests_run pmi-step.py --timeout 300)

# Datum targets (sec 10.11): PMI_DatumTarget on a datum and a face, its symbol
# and its mark on the part.
fc_add_gui_test(GuiPMITargets_tests_run pmi-targets.py --timeout 300)
# register 1386: the datum of a target just made is active, and the next spots are its own
fc_add_gui_test(GuiPMIActiveDatum_tests_run pmi-active-datum.py --timeout 300)
# register 1387: targets stand under their datum in the tree, are dragged from one datum to
# another and go with it into PMI views
fc_add_gui_test(GuiPMITargetsUnderTheirDatum_tests_run pmi-targets-under-their-datum.py
                --timeout 300)
# register 1393: the first annotation of a part decides the text height of all, by its size
fc_add_gui_test(GuiPMITextHeightByThePart_tests_run pmi-text-height-by-the-part.py --timeout 300)

# Frames of an Animation made by worker processes (docs/Animation.md 4.2):
# taken in through the event loop, marked on the timeline, the pictures of
# the frames made here, an export handing its frames to them, an edit
# stopping them.
fc_add_gui_test(GuiAnimationWorkers_tests_run animation-workers.py --timeout 600)

# An Animation exported (docs/Animation.md sec 9), by the exporter the Assembly
# simulation shares (freecad.videoexport).
fc_add_gui_test(GuiAnimationExport_tests_run
                animation-export.py
                --timeout 180)

# A frame shown for a picture holds back the geometry no view draws.
fc_add_gui_test(GuiAnimationShownHoldsBack_tests_run
                animation-shown-holds-back.py
                --timeout 180)

# A tool tip asked for by a widget destroyed in the 80 ms the tip waits: no
# crash from the show timer, and no tip for what is gone (SmokeTesting step 1).
fc_add_gui_test(GuiTooltipWidgetGone_tests_run tooltip-widget-gone.py --timeout 300)
# A workbench whose Initialize() asks for its own command, with the
# Preferences/Commands record naming it: Initialize() runs once and the
# records stay (PartDesign lost the Sprocket from Design Generators, and the
# record at every start; SmokeTesting step 1).
fc_add_gui_test(GuiWorkbenchInitCommandRecord_tests_run workbench-init-command-record.py
                --timeout 300)
# getMainWindow().menuBar() is the bar the user sees, in the custom title bar
# too: not an empty hidden one Qt makes (SmokeTesting step 1).
fc_add_gui_test(GuiMenuBarInTitleBar_tests_run menubar-in-title-bar.py --timeout 300)
# The Animation timeline and the Transaction log, docked side by side, leave
# the main window narrow enough for a 1920 screen (SmokeTesting step 1).
fc_add_gui_test(GuiDocksFitTheScreen_tests_run docks-fit-the-screen.py --timeout 300)
# bgfx on OpenGL at MSAA 4x shows the view, PBR and volumetrics on too; a
# refused depth framebuffer no longer drops the colour blit (SmokeTesting step 1).
fc_add_gui_test(GuiBgfxGlMsaaViewDrawn_tests_run bgfx-gl-msaa-view-drawn.py --timeout 300)
fc_add_gui_test(GuiRendererPrintsToLog_tests_run renderer-prints-to-log.py --timeout 300)
# FreeCAD as a native Wayland client, on a private headless GNOME Shell
# (gui-test.sh, `# gui-test: wayland`): the session's GL is desktop OpenGL,
# the renderer's warm-up no longer crashes in Vulkan, and the 3D view's own
# context is desktop GL too -- the widget shows the box in bgfx and Legacy;
# the second leg asks for OpenGL ES: the warm-up declines it and a Legacy view
# draws nothing without a crash, each with a line in the log. SKIP where
# gnome-shell is missing or does not come up.
fc_add_gui_test(GuiWaylandDesktopGL_tests_run wayland-desktop-gl.py --timeout 180)
fc_add_gui_test(GuiWaylandAskedES_tests_run wayland-desktop-gl.py --timeout 180)
set_property(TEST GuiWaylandAskedES_tests_run APPEND PROPERTY ENVIRONMENT "QT_OPENGL=es2")
# On a Wayland session with an X server beside it (`# gui-test: wayland-session`,
# Xvfb standing in for Xwayland) the program takes xcb by itself; an explicit
# QT_QPA_PLATFORM=wayland keeps it native. Each row sets the platform it is
# about itself: the first clears what the caller exported (a whole ctest run
# under QT_QPA_PLATFORM=offscreen failed it), the second sets wayland.
fc_add_gui_test(GuiWaylandSessionTakesXcb_tests_run wayland-session-takes-xcb.py --timeout 180)
set_property(TEST GuiWaylandSessionTakesXcb_tests_run APPEND PROPERTY ENVIRONMENT_MODIFICATION
             "QT_QPA_PLATFORM=unset:")
fc_add_gui_test(GuiWaylandSessionAskedWayland_tests_run wayland-session-takes-xcb.py
                --timeout 180)
set_property(TEST GuiWaylandSessionAskedWayland_tests_run APPEND PROPERTY ENVIRONMENT
             "QT_QPA_PLATFORM=wayland")
# FreeCAD's parentless tool tip windows -- NotificationBox's label and
# Gui::TipLabel -- show natively, each with the window that asked (a second
# top-level, a floating dock, else the main window) as transient parent; a
# parent window closed under a showing tip leaves no dead parent. Wayland
# refused them all before, with no real input to guess a parent from.
fc_add_gui_test(GuiWaylandPopupTransientParent_tests_run wayland-popup-transient-parent.py
                --timeout 180)
# Entering and leaving a sketch does not restyle the whole task view: the
# panels set their style sheet only when it changes (SmokeTesting step 1).
fc_add_gui_test(GuiTaskViewNoRestyle_tests_run task-view-no-restyle.py --timeout 300)
# A workbench switch, and so a sketch's edit, leaves no widgets behind: the
# menus of the last switch are deleted, not only taken out (SmokeTesting step 1).
fc_add_gui_test(GuiWorkbenchSwitchNoWidgetLeak_tests_run workbench-switch-no-widget-leak.py
                --timeout 300)
# The Start page reads a recent file's thumbnail into memory: it used to
# extract it to a temporary file and leave it there, one per recent file each
# time the list was loaded (253,820 of them in one /tmp).
fc_add_gui_test(GuiStartThumbnailsLeaveNoTemp_tests_run start-thumbnails-leave-no-temp.py
                --timeout 300)

# register 987: the preview picture in a saved document, and a picture of the
# view, say no folder of this computer
fc_add_gui_test(GuiSavedPictureSaysNoFolder_tests_run saved-picture-says-no-folder.py
                --timeout 240)

# register 1009: nor by the other ways a picture is saved
fc_add_gui_test(GuiPictureNamesNoFolder_tests_run picture-names-no-folder.py
                --timeout 200)

# register 473: the Start page shows a .TStd document's details and thumbnail
# as it shows an .FCStd's
fc_add_gui_test(GuiStartPageShowsTStdThumbnails_tests_run start-page-shows-tstd-thumbnails.py
                --timeout 240)

# register 1693: the welcome page shows what the mouse does in each navigation
# style, and a 3D view in that style does it
fc_add_gui_test(GuiStartPageMouseStyles_tests_run start-page-mouse-styles.py
                --timeout 300)
# and the page fits a window of 640 pixels, its link can be read in each theme
fc_add_gui_test(GuiStartPageFits_tests_run start-page-fits.py
                --timeout 300)

# register 1749: the language changed with windows of each kind open
fc_add_gui_test(GuiLanguageChangeWithASheetOpen_tests_run
                language-change-with-a-sheet-open.py --timeout 180)

# register 473: a BIM reference to a document this build wrote, .TStd and
# .FCStd alike, shows its parts and colours, read through FreeCAD's own loader
fc_add_gui_test(GuiBimReferenceReadsOwnFiles_tests_run bim-reference-reads-own-files.py
                --timeout 300)
# Link in BIM's Objects Library links the library's document chosen, and says
# what is the matter where it can not (register 1228)
fc_add_gui_test(GuiBimLibraryLink_tests_run bim-library-link.py --timeout 240)

# A saved document with an IFC project opens, and the looks of its objects are
# no data of the IFC file (register 1370)
fc_add_gui_test(GuiBimIfcDocumentOpens_tests_run bim-ifc-document-opens.py --timeout 300)

# An IFC file opened and imported with the settings as they come is drawn, and so is
# a document from when its objects had triangles and no shape (register 1455)
fc_add_gui_test(GuiBimIfcFileIsDrawn_tests_run bim-ifc-file-is-drawn.py --timeout 300)

# A save that writes a model's IFC file too says which file, one elsewhere than
# the document even with the question switched off (register 1351)
fc_add_gui_test(GuiBimIfcSaveNamesTheFile_tests_run bim-ifc-save-names-the-file.py --timeout 240)

# Seven scripts that ran only when someone remembered them, registered so the
# suite runs them (2026-11-30). The first six hold only on the offscreen
# platform -- they move the pointer or ask who has the focus -- and say SKIP
# anywhere else; each has a line `# gui-test: offscreen-only`, read by
# gui-test.sh (Linux, macOS) and gui-test.cmd (Windows) alike.
fc_add_gui_test(GuiOmniSearchLabelOneRow_tests_run omni-search-label-one-row.py
                --timeout 180)
fc_add_gui_test(GuiOmniSearchObjectTyping_tests_run omni-search-object-typing.py
                --timeout 180)

# The omni search writes a float without the zeros its decimals would end it
# with, a unit kept.
fc_add_gui_test(GuiOmniSearchFloatText_tests_run
                omni-search-float-text.py
                --timeout 180)

# The omni search box and its panels follow the theme: Dark, Light and
# Classic, docks overlaid and not, every text 4.7:1 on its ground (665).
fc_add_gui_test(GuiOmniSearchFollowsTheme_tests_run
                omni-search-follows-theme.py
                --timeout 400)

# Ctrl+F in the tree view and in the property view opens the omni search.
fc_add_gui_test(GuiOmniSearchFromTreeAndPropertyView_tests_run
                omni-search-from-tree-and-property-view.py
                --timeout 180)

# The omni search box: '/word' with no space is an object query.
fc_add_gui_test(GuiOmniSearchSlashWord_tests_run
                omni-search-slash-word.py
                --timeout 180)

fc_add_gui_test(GuiOverlayItemOutlineAndHover_tests_run overlay-item-outline-and-hover.py
                --timeout 180)
fc_add_gui_test(GuiOverlayPassThrough_tests_run overlay-pass-through.py
                --timeout 180)
# register 588: over a see-through panel's clear part the pointer shows the
# cursor of the view the mouse passes through to -- a tool's, set before or
# while the pointer rests there; a panel's text area and splitter handle
# keep their own
fc_add_gui_test(GuiOverlayPassThroughCursor_tests_run overlay-pass-through-cursor.py
                --timeout 240)
fc_add_gui_test(GuiOverlayScrollBarsHover_tests_run overlay-scroll-bars-hover.py
                --timeout 180)
# register 712: an overlaid area's scroll bar keeps its edge while its own
# panel slides in -- the panel the area sits in is no cover of it
fc_add_gui_test(GuiOverlayBarNotCoveredByOwnPanel_tests_run
                overlay-bar-not-covered-by-own-panel.py
                --timeout 180)

# The close icon of an overlaid panel is a cross in a square frame.
fc_add_gui_test(GuiOverlayCloseIconFrame_tests_run
                overlay-close-icon-frame.py
                --timeout 180)

# The selection view's column header backed as the property editor's, overlaid.
fc_add_gui_test(GuiOverlayHeaderGrounds_tests_run
                overlay-header-grounds.py
                --timeout 180)

# Three things of the overlaid panels asked 2026-10-14 (docs/HandsOnQueue.md):
# their grounds, as the header lists them.
fc_add_gui_test(GuiOverlayPanelsGrounds_tests_run
                overlay-panels-grounds.py
                --timeout 180)

# A mouse release over a see-through overlay goes to the widget that took the
# press, unless the press itself was passed on through the overlay.
fc_add_gui_test(GuiOverlayReleaseGoesWithItsPress_tests_run
                overlay-release-goes-with-its-press.py
                --timeout 180)

# register 949: a finger's tap and a click sent by a program go where they are, not where
# the mouse pointer rests, over a clear part of an overlaid panel or elsewhere
fc_add_gui_test(GuiOverlayTapWithThePointerParked_tests_run
                overlay-tap-with-the-pointer-parked.py
                --timeout 180)

# An overlaid panel is see-through but for what backs its items, and its
# transparent mode keeps it so while it has the focus.
fc_add_gui_test(GuiOverlaySeeThrough_tests_run
                overlay-see-through.py
                --timeout 600)

# The selection view's ground in an overlay that is not see-through.
fc_add_gui_test(GuiOverlaySelectionGround_tests_run
                overlay-selection-ground.py
                --timeout 180)

# The overlay the Tasks are in has the "show this task panel in its view"
# button on its title bar.
fc_add_gui_test(GuiOverlayTaskTitleButton_tests_run
                overlay-task-title-button.py
                --timeout 180)

# A hover that shows or hides an overlay's title bar leaves the task
# panel's buttons where they are (306).
fc_add_gui_test(GuiOverlayHoverButtonsStill_tests_run
                overlay-hover-buttons-still.py
                --timeout 180)

# The text of an overlaid task panel reads on what is painted behind it, in
# Classic, Light, Dark and Light with a dark overlay sheet chosen: Classic had
# near-white text on its light boxes (register 899). The floor is 4.4, not
# WCAG's 4.5: Dark-Outline.qss has its fields at 4.47, chosen before
fc_add_gui_test(GuiOverlayPanelTextReads_tests_run
                overlay-panel-text-reads.py
                --timeout 420)

# The name of a tree row with a colour of its own -- the object in edit, the
# active body -- reads on that colour, docked and overlaid: near-white on
# yellow in an overlay in Classic, 1.1 to 1 (register 904)
fc_add_gui_test(GuiTreeColouredRowTextReads_tests_run
                tree-coloured-row-text-reads.py
                --timeout 300)

# In edit, active and selected are three colours in the tree, and a row that is
# more than one of them shows it; the blue an earlier version stored for the row
# in edit goes at the first start, one chosen since stays (register 1117).
fc_add_gui_test(GuiTreeEditRowToldApart_tests_run
                tree-edit-row-told-apart.py
                --timeout 420)
set_property(TEST GuiTreeEditRowToldApart_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/tree-edit-row-unchecked.user.cfg")
fc_add_gui_test(GuiTreeEditRowToldApart_kept_tests_run
                tree-edit-row-told-apart.py
                --timeout 180)
set_property(TEST GuiTreeEditRowToldApart_kept_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_CHECKED=1"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/tree-edit-row-checked.user.cfg")

# The Light themes' active object is not magenta, and a magenta an earlier
# version stored goes at the first start; one chosen since stays (register
# 917). The runs start from a user.cfg with it (GT_SEED_CFG).
fc_add_gui_test(GuiLightActiveRowColour_tests_run
                light-active-row-colour.py
                --timeout 180)
set_property(TEST GuiLightActiveRowColour_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/light-active-row-unchecked.user.cfg")
fc_add_gui_test(GuiLightActiveRowColour_kept_tests_run
                light-active-row-colour.py
                --timeout 180)
set_property(TEST GuiLightActiveRowColour_kept_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_CHECKED=1"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/light-active-row-checked.user.cfg")

# A list's second rows show in the Dark theme, docked and overlaid, and the
# names of an overlaid property view's groups read, over any 3D background, in
# Dark, Light and Classic (register 918)
fc_add_gui_test(GuiListSecondRowsAndGroups_tests_run
                list-second-rows-and-groups.py
                --timeout 420)

# The texts of an overlaid panel read over any 3D background with no outline
# around them, in Dark, Light and Classic, an addon's plain widgets too
# (register 923, 944)
fc_add_gui_test(GuiOverlayTextFollowsView_tests_run
                overlay-text-follows-view.py
                --timeout 420)

# The outline around the texts of overlaid panels: as the overlay's style sheet
# says, always or never, on its preferences page (register 923)
fc_add_gui_test(GuiOverlayTextOutlineSetting_tests_run
                overlay-text-outline-setting.py
                --timeout 240)

# The console's and the report view's colours stand out on their grounds.
fc_add_gui_test(GuiOverlayTextColours_tests_run
                overlay-text-colours.py
                --timeout 180)

fc_add_gui_test(GuiTreeTooltipOnlyOverItsItem_tests_run tree-tooltip-only-over-its-item.py
                --timeout 180)
# A tree item's tooltip has no line wider than some 70 characters of the
# tooltip's font: an object's error came as one line of some 250, and was a
# tip as wide (the user, 2026-12-08). Long lines are broken between words,
# a path after a slash; the lines a text came with stay; nothing is cut.
# The DAG view's state tip too: the run starts with it on (GT_SEED_CFG).
fc_add_gui_test(GuiTreeErrorTooltipWraps_tests_run tree-error-tooltip-wraps.py
                --timeout 180)
set_property(TEST GuiTreeErrorTooltipWraps_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/tree-error-tooltip-wraps.user.cfg")

# A feature in error: its panel says so as it opens, not only once something happens in it
# (register 1656)
fc_add_gui_test(GuiPanelSaysErrorAtOpen_tests_run panel-says-error-at-open.py --timeout 180)

# An object's error is shown in the user's language -- the tree's tip, the DAG view's, the
# list of errors, a panel, the message of a refused OK -- and kept in English (register 1651)
fc_add_gui_test(GuiErrorInTheUsersLanguage_tests_run error-in-the-users-language.py
                --timeout 180)
set_property(TEST GuiErrorInTheUsersLanguage_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/tree-error-tooltip-wraps.user.cfg")

# The DAG view is told of an object before it was announced, twice, or after it went,
# and the program lives: a new sketch ended it with the view on (register 1653)
fc_add_gui_test(GuiDagViewObjectsComeAndGo_tests_run dag-view-objects-come-and-go.py
                --timeout 180)
set_property(TEST GuiDagViewObjectsComeAndGo_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/tree-error-tooltip-wraps.user.cfg")
# An offset of several outlines a file has from before, where some grew as
# others shrank, says so in its tip and is made anew by its panel's OK; one
# undo has it back (register 1326).
fc_add_gui_test(GuiOffset2DOlderRule_tests_run offset-2d-older-rule.py
                --timeout 180)
# And as well once the pointer was on something in the 3D view, from where on
# the program's own label shows every tip; in the three themes (register 1138).
fc_add_gui_test(GuiTooltipWrapsAfterViewHover_tests_run
                tooltip-wraps-after-view-hover.py --timeout 200)
# Every plain-text tooltip is wrapped some 70 characters wide, whatever
# shows it: the save dialog's, a tool bar action's, a tree item's; rich
# text is laid out by Qt as before (register 471).
fc_add_gui_test(GuiTooltipWrapEverywhere_tests_run tooltip-wrap-everywhere.py
                --timeout 180)
# The custom title bar keeps its room: it needs the bar from the start, which
# the main window takes when it is built -- so the run starts from a user.cfg
# that has it on (GT_SEED_CFG, both launchers). Where the platform gives no
# custom title bar it says SKIP.
fc_add_gui_test(GuiTitleBarKeepsItsRoom_tests_run title-bar-keeps-its-room.py
                --timeout 180)
set_property(TEST GuiTitleBarKeepsItsRoom_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/title-bar-custom.user.cfg")

# The window program in a folder with an umlaut, a Greek and a Chinese letter:
# a document opened as a double click does it, a crash's log, a font (1460)
fc_add_gui_test(GuiAnyLettersFolder_tests_run any-letters-folder.py
                --timeout 420)

# An import is an undo step that takes away what it brought and gives it back,
# and a crash after it, or after a glTF or an IGES opened, loses nothing (1485)
fc_add_gui_test(GuiImportIsAStep_tests_run import-is-a-step.py
                --timeout 600)

# A file of another program comes in whole by File > Open, File > Import, a
# recent file, a drop and a workbench's command, as it does by Python; a click
# meanwhile takes nothing along (1483). File > Open and Import of a DXF, with
# its dialog and without (1480)
fc_add_gui_test(GuiOpenAndImportWhole_tests_run open-and-import-whole.py
                --timeout 600)
fc_add_gui_test(GuiDxfInTheWindow_tests_run dxf-in-the-window.py
                --timeout 300)

# GT_ADDONS, both launchers: the folder is linked as the Mod folder of the
# run's own home, and the addon in it (tests/gui/addons-fixture) loads.
fc_add_gui_test(GuiTestAddonsLinked_tests_run gui-test-addons-linked.py
                --timeout 120)
set_property(TEST GuiTestAddonsLinked_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_ADDONS=${CMAKE_CURRENT_SOURCE_DIR}/addons-fixture")
# GT_NEUTRAL_HOME=1 puts the run's home where no path names the account or
# the output folder: for pictures that get published (docs/Testing.md).
fc_add_gui_test(GuiTestNeutralHome_tests_run gui-test-neutral-home.py
                --timeout 120)
set_property(TEST GuiTestNeutralHome_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_NEUTRAL_HOME=1")
# What such a run leaves in its home -- a crash log, a file in FreeCAD's
# temporary folder -- is reported by the launcher and kept in the output
# folder when the neutral home goes (dwin, 2026-12-19: it went with it).
# The checker runs the launcher itself and judges what it says.
add_test(NAME GuiTestNeutralHomeLeftovers_tests_run
         COMMAND ${Python3_EXECUTABLE}
                 "${CMAKE_CURRENT_SOURCE_DIR}/gui-test-neutral-home-leftovers.py"
                 "${_fc_gui_run}" "${CMAKE_CURRENT_SOURCE_DIR}/gui-test-neutral-home.py"
                 "${_fc_gui_work}/GuiTestNeutralHomeLeftovers_tests_run")
set_tests_properties(GuiTestNeutralHomeLeftovers_tests_run PROPERTIES
    ENVIRONMENT "FC_BUILD=${CMAKE_BINARY_DIR};GT_LOCK_WAIT=1800;GT_HELD_EXIT=77"
    TIMEOUT 2040
    SKIP_RETURN_CODE 77)

# The Dot line pattern is two pixels on, two off, and a stored old Dot
# (0xaaaa) is read as it: the run starts from a user.cfg that stores the old
# one (GT_SEED_CFG, both launchers), which the start reads before the test.
fc_add_gui_test(GuiLinePatternDot_tests_run line-pattern-dot.py
                --timeout 180)
set_property(TEST GuiLinePatternDot_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/line-pattern-dot.user.cfg")

# The Draw Styles page's Shadow "Synchronize" reaches the views it names:
# it wrote Shadow_* view properties, which the views have not had since
# the Shadow draw style was retired; they are RenderShadow_* now.
fc_add_gui_test(GuiDrawStylesShadowSync_tests_run
                draw-styles-shadow-sync.py
                --timeout 300)

# The Render page's Synchronize applies a change to the open views it names
# (default: the active document's); OK with nothing changed applies nothing.
fc_add_gui_test(GuiRenderPageSync_tests_run
                render-page-sync.py
                --timeout 400)

# An object's OnTopWhenSelected (Disabled, Enabled, Object, Element) counts
# in the default render mode too: the render manager (render cache 3) read
# only the view's "show selection on top", from the day it came.
fc_add_gui_test(GuiOnTopWhenSelected_tests_run
                ontop-when-selected.py
                --timeout 400)

# A selection in a document after the document that linked to it was closed:
# the tree, asked for the selection by Std_LinkMake's state, read an in list
# that still named the closed document's link, and the program died. The
# cause is App's (tests/src/App/XLinkOwnerClosed.cpp); these are the user's
# steps.
fc_add_gui_test(GuiSelectAfterLinkingDocumentClosed_tests_run
                select-after-linking-document-closed.py
                --timeout 120)

# A tool button keeps one connection to its action, however often the action
# changes: Qt 6.11.2 connected QAction::changed to the button once more on
# every change (QTBUG-147826), so a long session piled them up and every
# later change fanned out to all of them. GUIApplication drops the connection
# before Qt makes it again; on a Qt with the upstream fix the count is flat
# either way.
fc_add_gui_test(GuiToolButtonKeepsOneConnection_tests_run
                tool-button-keeps-one-connection.py
                --timeout 120)

# A MaterialX surface fed by an image draws its faces in the default
# renderer: from 2026-11-25 to 12-05 the bulbs' near map sat on the unit a
# MaterialX material's images are bound to (tests/render/
# shader_sampler_units.py keeps the units apart), and only the edges drew.
fc_add_gui_test(GuiMaterialXImageMapDraws_tests_run
                mtlx-image-map-draws.py
                --timeout 240)

# A made home keeps what is cached at Qt's cache locations inside itself:
# runs on one wrote the account's %LOCALAPPDATA% -- the Addon Manager's and
# the download manager's network caches, Qt Quick's pipeline cache and Qt
# Gui's program binaries -- found 2026-12-05. A normal start keeps them
# where they always were (the control: on a stand-in for the profile).
fc_add_gui_test(GuiQtCachesStayInMadeHome_tests_run
                qt-caches-stay-in-made-home.py
                --timeout 600)

# An edit started by name right after its object is made is started in the
# object's body, whether or not the tree shows the object yet: the pad's
# panel takes a pick through its solid, and a fillet's preview is drawn
# (Gui::Document::setEdit asks the document for the one containing path when
# the selection and the tree give none).
fc_add_gui_test(GuiSetEditParentWithoutTheTree_tests_run
                setedit-parent-without-the-tree.py
                --timeout 180)

# The Transaction log panel's minimum width does not follow what it says: its
# status line is cut short in the room it has and the pair's combo is as wide
# as some 14 characters, each with its full text as a tooltip -- a minimum
# that moved with them made every overlay's fit a moving target.
fc_add_gui_test(GuiTransactionLogSteadyMinimum_tests_run
                transaction-log-steady-minimum.py
                --timeout 180)
# Again with the made temporary folder named 141 characters without a place to
# break a line: the log's path has such a stretch on any platform, as a deep
# profile path gives it on Windows (the path set the panel's minimum there).
fc_add_gui_test(GuiTransactionLogLongPath_tests_run
                transaction-log-steady-minimum.py
                --timeout 180)
set_property(TEST GuiTransactionLogLongPath_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_TEMP_LEAF=a_temporary_folder_whose_name_runs_on_without_a_single_place_where_a_line_could_break_as_the_head_of_a_deep_made_home_does_on_windows_so_long")
# The panel's least height holds one of its panes, not all three (register
# 484): its panes fold, and their sum was 278 of a 444 least height docked,
# more than a 210 high bottom overlay.
fc_add_gui_test(GuiTransactionLogLeastHeight_tests_run
                transaction-log-least-height.py
                --timeout 180)

# The Elements task panel lets the selection go however it closes: the
# command run again with a panel open, or a macro's Gui.Control.closeDialog(),
# left its observer on a deleted form, a traceback per selection change.
fc_add_gui_test(GuiPartElementsPanelLetsGo_tests_run part-elements-panel-lets-go.py
                --timeout 240)

# A CAM Job's view provider attaches whole, made and reopened: its origin's
# axis display was built from upstream's SoFCPlacementIndicatorKit, which this
# fork does not have, and attach raised on every Job (the fork's SoAxisCrossKit
# stands in where the kit is not registered).
fc_add_gui_test(GuiCamJobAttachCompletes_tests_run
                cam-job-attach-completes.py
                --timeout 180)

# A Python view provider is restored once and its hooks reach the attached
# proxy, with ProgressiveLoad on as off: the drain's phase three replayed a
# kept record whole, Proxy and all -- a second instance, never attached, got
# onChanged/updateData (CAM's Job and operations, Draft's working plane
# proxy). The kept record carries no Python proxy now.
fc_add_gui_test(GuiDeferredReplaySkipsPythonProxies_tests_run
                deferred-replay-skips-python-proxies.py
                --timeout 300)

# A Python task panel's getStandardButtons gives the buttons it names: five
# returned int() of a QDialogButtonBox enum, which PySide6 refuses, and the
# dialog fell back to OK and Cancel (the attachment editor lost Apply,
# OpenSCAD's panels their Close).
fc_add_gui_test(GuiTaskPanelStandardButtons_tests_run task-panel-standard-buttons.py
                --timeout 180)

# The Python attachment editor (PartGui.AttachmentEditor.editAttachment) gives
# back its selection observer and its TempoVis however it closes: a macro's
# Gui.Control.closeDialog(), or a command replacing the dialog, left both.
fc_add_gui_test(GuiAttachmentEditorLetsGo_tests_run attachment-editor-lets-go.py
                --timeout 240)

# Scripts that sat in this folder unregistered, with no reason written
# down, until 2026-12-05; each passed as it was on Linux, and has no
# closer neighbour above (docs/Testing.md, "The GUI scripts not
# registered", has the ones still left out and why).

# The application icon on light and dark grounds (entry 175).
fc_add_gui_test(GuiAppIconOnBothGrounds_tests_run
                app-icon-on-both-grounds.py
                --timeout 180)

# End edit, Std_ResetEdit, and what Escape does now (docs/HandsOnQueue.md entry
# 203).
fc_add_gui_test(GuiEndEditCommand_tests_run
                end-edit-command.py
                --timeout 180)

# FreeCADGui.open opens a FreeCAD document.
fc_add_gui_test(GuiGuiOpenADocument_tests_run
                gui-open-a-document.py
                --timeout 180)

# A handle draws over a dress-up's on-top preview (entry 185).
fc_add_gui_test(GuiHandleOverPreview_tests_run
                handle-over-preview.py
                --timeout 180)

# The mesh helpers' parameters, read on the GUI thread (docs/WorkerProcess.md
# sec 77).
fc_add_gui_test(GuiHelpersParameters_tests_run
                helpers-parameters.py
                --timeout 180)

# A selected edge's part hidden behind a face, where a plain line lies in front
# of it:
fc_add_gui_test(GuiHiddenSelectedEdgeOverLine_tests_run
                hidden-selected-edge-over-line.py
                --timeout 180)

# A modal box up during a progressive load holds the load (entry 242).
fc_add_gui_test(GuiModalBoxHoldsTheLoad_tests_run
                modal-box-holds-the-load.py
                --timeout 180)

# What a view shows on top lies between its near and far planes, shown in the
# document or not.
fc_add_gui_test(GuiOnTopInsideTheClipPlanes_tests_run
                on-top-inside-the-clip-planes.py
                --timeout 180)

# An origin plane, highlighted, keeps its size, keeps the pointer across its
# whole face, and is highlighted as a face is (docs/HandsOnQueue.md entry 235,
# the reporter 2026-10-28:
fc_add_gui_test(GuiOriginPlaneHighlight_tests_run
                origin-plane-highlight.py
                --timeout 180)

# A pad's length arrow dragged back past its start reverses the pad (entry
# 170).
fc_add_gui_test(GuiPadDragReverse_tests_run
                pad-drag-reverse.py
                --timeout 180)

# The property view shows the groups by rank, then by name; the rank is an
# ending of a group's name and is not shown.
fc_add_gui_test(GuiPropertyGroupRank_tests_run
                property-group-rank.py
                --timeout 180)

# A group's name in the property view has the whole row, and the group is open.
fc_add_gui_test(GuiPropertyGroupSpansTheRow_tests_run
                property-group-spans-the-row.py
                --timeout 180)

# The Document Recovery dialog has a check box for all its rows.
fc_add_gui_test(GuiRecoveryDialogCheckAll_tests_run
                recovery-dialog-check-all.py
                --timeout 180)

# The recovery file keeps the name of a value's file that is lost, and has no
# file of that name (register 1304)
fc_add_gui_test(GuiRecoveryFileKeepsALostName_tests_run
                recovery-file-keeps-a-lost-name.py
                --timeout 480)

# A recovery that fails says in a box that nothing was lost and where it is,
# and the crashed session's folder is whole, to recover from again (857).
fc_add_gui_test(GuiRecoveryDialogTells_tests_run
                recovery-dialog-tells.py
                --timeout 180)
# One without parts that could not be read asks once before a save leaves them out (1492).
fc_add_gui_test(GuiRecoveryWithoutAPart_tests_run
                recovery-without-a-part.py
                --timeout 180)

# A drawing page stays where it is as its view gets another size, with the pointer over it
fc_add_gui_test(GuiTdPageStaysInItsView_tests_run td-page-stays-in-its-view.py --timeout 120)

# A drawing page exported where the file cannot be written -- read-only, held by
# another program, no such folder -- says so and leaves what was there; as PDF
# it was drawn on a painter that had not started (registers 902, 910)
fc_add_gui_test(GuiTDExportRefusedSaysSo_tests_run
                td-export-refused-says-so.py
                --timeout 240)

# All pages to one PDF ask no printer: a QPrinter made for the file asked the
# print system for its printers, a minute with the window frozen where the
# print server gives no answer. Print and Print preview, which need one, show
# the wait cursor while they ask (register 988)
fc_add_gui_test(GuiTdPdfExportAsksNoPrinter_tests_run
                td-pdf-export-asks-no-printer.py
                --timeout 300)

# Nor does any other view saved as a PDF, nor Gui.export() of one (register 1554)
fc_add_gui_test(GuiViewPdfAsksNoPrinter_tests_run
                view-pdf-asks-no-printer.py
                --timeout 300)

# A view's printPdf() in Python opened the print preview (register 1510)
fc_add_gui_test(GuiPrintPdfFromPython_tests_run print-pdf-from-python.py --timeout 120)

# File > Revert reads the document in again, and the program is still there.
fc_add_gui_test(GuiRevertDocument_tests_run
                revert-document.py
                --timeout 180)

# The ball that shows the spin centre while the view is rotated is shaded, not
# flat (docs/HandsOnQueue.md entry 234, the reporter 2026-10-28:
fc_add_gui_test(GuiRotationCenterBallShaded_tests_run
                rotation-center-ball-shaded.py
                --timeout 180)

# Two selected edges of one solid, drawn on top as a selection is by default:
fc_add_gui_test(GuiSelectedEdgesOnTopAlike_tests_run
                selected-edges-on-top-alike.py
                --timeout 180)

# No file in a document's transient directory carries an image or document
# extension (docs/HandsOnQueue.md entry 206).
fc_add_gui_test(GuiTransientNeutralNames_tests_run
                transient-neutral-names.py
                --timeout 180)

# A VRML object keeps its textures: they are found, saved, restored under a
# neutral name in the transient directory, and drawn from there
# (docs/HandsOnQueue.md entry 212).
fc_add_gui_test(GuiVrmlResourcesNeutral_tests_run
                vrml-resources-neutral.py
                --timeout 180)

# A class or a function a file names is found in the program and its addons
# (register 1353).
fc_add_gui_test(GuiNamesInAFile_tests_run
                names-in-a-file.py
                --timeout 300)

# A tool brought in from a file is kept in the user's tools (register 1361).
fc_add_gui_test(GuiCamToolFromAFile_tests_run
                cam-tool-from-a-file.py
                --timeout 180)
# An operation's panel opens with the job selected; one that fails leaves nothing (1531).
fc_add_gui_test(GuiCamPanelThatFails_tests_run cam-panel-that-fails.py
                --timeout 300)

# The report of a CAM job has its pictures, and leaves the view as it was (1512).
fc_add_gui_test(GuiCamReportPictures_tests_run
                cam-report-pictures.py
                --timeout 180)

# A label goes whole into the commands that make an object of it (register
# 1354).
fc_add_gui_test(GuiLabelsWholeInCommands_tests_run
                labels-whole-in-commands.py
                --timeout 180)

# What a VRML object's scene names is taken into the document it is added
# to, and not into one it is read from (register 1359).
fc_add_gui_test(GuiVrmlNamesInAFile_tests_run
                vrml-names-in-a-file.py
                --timeout 180)

# An object made by copying another's properties keeps its own view object:
# ViewObject is not in Python's PropertiesList and Python cannot assign it,
# so BIM's covering panel, BIM_Unclone and CAM's tool controller copy no
# longer hand the new object the source's view provider (a covering's was
# its deleted template's: "Cannot access attribute 'RootNode' of deleted
# object", and no texture).
fc_add_gui_test(GuiViewObjectOwn_tests_run
                view-object-own.py
                --timeout 240)

# An expression reading another object's view property follows it on the
# next recompute, and the object read from is not executed for it; a view
# change nobody reads touches nothing; hiddenref() still follows at once.
fc_add_gui_test(GuiViewObjectExpressionFollows_tests_run
                viewobject-expression-follows.py
                --timeout 180)

# A Part::CustomFeature made and dropped in one transaction does not crash
# the commit: the transaction drops a view's entry with its destroyed owner,
# and ViewProviderCustom's children are its own drawing, in no transaction.
fc_add_gui_test(GuiCustomFeatureClose_tests_run
                custom-feature-close.py
                --timeout 180)

# A Python feature whose view provider has no Python proxy keeps Proxy None
# through a restore (an integer 1 was written there to run the deferred
# attach, and code took it for the proxy object); a file saved with an
# integer Proxy reads back None; an AssemblyLink's joint copies too.
fc_add_gui_test(GuiViewProxyNotOne_tests_run
                view-proxy-not-one.py
                --timeout 300)

# The Assembly task panels (contact set, flexible body, load, spring,
# exploded view, joint) give back their selection observer, gate and
# transaction however their dialog closes: a macro's closeDialog() or a
# replacing dialog left the observer on the dead panel.
fc_add_gui_test(GuiAssemblyPanelsLetGo_tests_run assembly-panels-let-go.py
                --timeout 600)

# The parts of an active assembly picked by the mouse in the view: hovered,
# clicked, dragged, and given to a joint's panel (register 1021)
fc_add_gui_test(GuiAssemblyPartsPicked_tests_run assembly-parts-picked.py
                --timeout 240)

# A joint's panel gets the part under a click, not the padlock of a grounded
# part or the axes of a joint that lie on it (register 1029)
fc_add_gui_test(GuiJointPanelClicksPassSymbols_tests_run joint-panel-clicks-pass-symbols.py
                --timeout 240)

# Reverse in a joint's panel: the part stays on that side through solves,
# edits, undo and the file opened again -- a Fixed joint's too (register 1694)
fc_add_gui_test(GuiFixedJointKeepsItsSide_tests_run fixed-joint-keeps-its-side.py
                --timeout 600)

# What is selected stays the only thing on top, drawn and picked, when the
# children of its container change (register 1047). Freed memory is
# overwritten for the run (glibc's MALLOC_PERTURB_): a node read after it was
# destroyed fails the row, where it could pass on what the memory still holds.
fc_add_gui_test(GuiOnTopSelectionAfterRegroup_tests_run on-top-selection-after-regroup.py
                --timeout 300)
set_property(TEST GuiOnTopSelectionAfterRegroup_tests_run APPEND PROPERTY ENVIRONMENT
             "MALLOC_PERTURB_=165")

# The axes of a joint and the padlock stay on their parts when an undo, a redo
# or Cancel puts back the parts a joint's panel moved (register 1033)
fc_add_gui_test(GuiJointAxesFollowUndo_tests_run joint-axes-follow-undo.py
                --timeout 300)

# "Insert Component" in a document with groups, FEM's flow velocity panel: names
# their scripts asked for and the program has not (register 1511)
fc_add_gui_test(GuiPanelsKnowTheirNames_tests_run panels-know-their-names.py
                --timeout 180)

# Wall, Draft Edit, the arrays, CAM's points: picked with the mouse, whichever
# way the pivy gives the pointer's place (register 1514)
fc_add_gui_test(GuiPointsArePickedWithTheMouse_tests_run points-are-picked-with-the-mouse.py
                --timeout 180)

# The Addon Manager opens, lists an addon and shows its page (register 1527)
fc_add_gui_test(GuiAddonManagerOpens_tests_run addon-manager-opens.py --timeout 120)

# BIM's Wall, Window, Column and others, waiting for a point, end when Line or
# another workbench is started (register 1519)
fc_add_gui_test(GuiBimToolsGiveWay_tests_run bim-tools-give-way.py --timeout 300)

# A group lists its new member, though it was asked while the recompute ran
# (register 1511)
fc_add_gui_test(GuiGroupListsItsMembersAfterRecompute_tests_run
                group-lists-its-members-after-recompute.py --timeout 180)
# ... and where the recompute is broken off or has a failed object in it (1517)
fc_add_gui_test(GuiPartUnderItsAssemblyBrokenOff_tests_run
                part-under-its-assembly-broken-off.py --timeout 180)
# FEM's initial flow velocity and Show.TempoVis asked for wrong names (register 1511)
fc_add_gui_test(GuiAskedByTheRightName_tests_run asked-by-the-right-name.py
                --timeout 180)

# The exploded view's "Align to...": the dragger goes to the element's point
# under the pointer; each move raised a TypeError (register 1017)
fc_add_gui_test(GuiAssemblyExplodedAlign_tests_run assembly-exploded-align.py
                --timeout 180)

# An undo or a redo in an assembly's edit shows the solve status it put
# back: the solver messages panel is told once (register 314).
fc_add_gui_test(GuiAssemblyUndoTellsSolverPanel_tests_run assembly-undo-tells-solver-panel.py
                --timeout 300)

# An assembly's solve -- its edit's start, a drag's -- books no step to its
# edit beside a sketch's in another view, and leaves the document and its
# file as they were (register 314).
fc_add_gui_test(GuiAssemblyEditSolveBooksNothing_tests_run assembly-edit-solve-books-nothing.py
                --timeout 300)

# The Elements panel's Cancel -- and a closeDialog() or replacing dialog --
# takes back its whole "Edit elements" step, even with nothing done: the
# step no longer stays the active one for the next change to go into.
fc_add_gui_test(GuiPartElementsCancelAborts_tests_run part-elements-cancel-aborts.py
                --timeout 300)

# An element whose target is missing is found again by its naming history
# only when the Elements panel opens: red until OK (with the workers on, and
# in a copy saved meanwhile), OK one step that clears it, Cancel back to
# missing (the user, 2026-12-13: a recompute never guesses).
fc_add_gui_test(GuiPartElementsRefound_tests_run part-elements-refound.py
                --timeout 300)

# A file written headless, opened in the GUI: its string table joins the
# one the GUI began, each shape's table is the document's, and the cut's
# faces walk back through their history (docs/Testing.md sec 4 says what
# of the reported case is no longer reached).
fc_add_gui_test(GuiShapeStringTableAfterGuiOpen_tests_run
                shape-string-table-after-gui-open.py --timeout 300)

# A parameter call that fails inside a Qt slot ends as a Python exception in
# the slot -- its except and the line after it run -- and one the slot does
# not catch is a traceback, the program running on; before, the C++
# exception went through the interpreter, the slot's except skipped
# (docs/PythonBindings.md).
fc_add_gui_test(GuiParamSlotRaisesInPython_tests_run
                param-slot-raises-in-python.py --timeout 300)

# A recompute made by workers shows on the status bar's progress bar, and
# each worker in its hover display: busy with the stage named while nothing
# is counted, the job's own count while it is made, gone at the end; two
# documents, one dropped by an edit (docs/WorkerProcess.md sec 104).
fc_add_gui_test(GuiWorkerProgressBar_tests_run
                worker-progress-bar.py --timeout 600)
# A recompute with the workers: Edit > Stop cancels it asking nothing, Esc
# does not stop it, a sketch in edit keeps its Esc, Stop cancels two
# documents' at once (docs/WorkerProcess.md sec 104; 567).
fc_add_gui_test(GuiWorkerProgressEsc_tests_run
                worker-progress-esc.py --timeout 600)

# One key ends every edit: Shift+Esc (End edit) in a sketch, an assembly
# and a Part edit, with a sketch tool active and from the task panel; plain
# Esc only with View/EscapeEndsEdit, whatever the old Sketcher and Assembly
# keys left stored; F8, not Esc, toggles navigation and edit
# (docs/HandsOnQueue.md entry 203).
fc_add_gui_test(GuiEscOneEndEdit_tests_run
                esc-one-end-edit.py --timeout 300)

# Shift+Esc ends an edit as OK does and Cancel edit's key as Cancel does, what
# was cancelled is there for Redo, and the status bar says the keys (registers
# 1190 and 1233).
fc_add_gui_test(GuiOkAndCancelKeys_tests_run
                ok-and-cancel-keys.py --timeout 300)
set_property(TEST GuiOkAndCancelKeys_tests_run APPEND PROPERTY
             ENVIRONMENT "MALLOC_PERTURB_=165")

# A sketch edit cancelled takes back its own changes and none of the edit
# before it (register 1235).
fc_add_gui_test(GuiSketchCancelKeepsTheEditBefore_tests_run
                sketch-cancel-keeps-the-edit-before.py --timeout 420)
set_property(TEST GuiSketchCancelKeepsTheEditBefore_tests_run APPEND PROPERTY
             ENVIRONMENT "MALLOC_PERTURB_=165")

# What a panel's Cancel takes back, Redo brings again, in every workbench
# (register 1191).
fc_add_gui_test(GuiCancelledEditsCanBeRedone_tests_run
                cancelled-edits-can-be-redone.py --timeout 300)
set_property(TEST GuiCancelledEditsCanBeRedone_tests_run APPEND PROPERTY
             ENVIRONMENT "MALLOC_PERTURB_=165")

# An edit in each of two documents: the end of one leaves the other its
# panel (register 1123).
fc_add_gui_test(GuiTwoDocumentsTwoEdits_tests_run
                two-documents-two-edits.py --timeout 300)

# One edit per view: an assembly's edit ends that of another 3D view, whose
# panel goes, its change kept and one undo (register 1123).
fc_add_gui_test(GuiEditEndedByAnotherView_tests_run
                edit-ended-by-another-view.py --timeout 200)

# An edit whose task panel is closed some other way ends, keeps its changes
# and says so; one that opened none goes on (register 1123).
fc_add_gui_test(GuiEditWithoutItsPanel_tests_run
                edit-without-its-panel.py --timeout 200)

# What an edit in one document keeps from being done in another: Delete and
# undo there go, but for what the edit stands on (register 1123).
fc_add_gui_test(GuiEditBlocksItsOwnDocument_tests_run
                edit-blocks-its-own-document.py --timeout 200)

# An edit in another document: marked on its tab and in the tree, and what it
# refuses offers the way to it (register 1123).
fc_add_gui_test(GuiEditMarkedAndWayToIt_tests_run
                edit-marked-and-way-to-it.py --timeout 200)

# A Body a command made by the way -- a primitive's, a sketch's -- is active,
# and marked so in the tree as one made by Create body.
fc_add_gui_test(GuiPdBodyMadeByTheWayIsMarked_tests_run
                pd-body-made-by-the-way-is-marked.py --timeout 200)

# Delete while an edit is open, in whichever window it runs (register 405).
fc_add_gui_test(GuiDeleteWhileEditing_tests_run
                delete-while-editing.py --timeout 300)

# What a plain Escape in an edit says when it cancels nothing: a status bar
# message each time, naming End edit's key and the preference by their real
# names; silent when Escape quit a tool, a drag, a selection, a popup or an
# inline editor; never outside an edit or with the preference ticked (338).
fc_add_gui_test(GuiEscEndEditNotice_tests_run
                esc-end-edit-notice.py --timeout 300)

# A box or lasso selection made inside an edit gives the view back as the
# edit had it: Measure distance stays disabled and a Gesture drag stays in
# the sketch's plane after Std_BoxSelection, Std_BoxElementSelection and
# Std_LassoElementSelection end by Escape or a finished box; nothing given
# back to an edit left meanwhile; a sketch tool keeps its cursor (366).
fc_add_gui_test(GuiBoxSelectionKeepsEdit_tests_run
                box-selection-keeps-edit.py --timeout 400)

# Preferences > Display > Navigation, "Escape ends the edit": the one
# control for View/EscapeEndsEdit (the Sketcher page has none any more);
# ticked, a plain Escape ends a sketch
# edit; unticked it keeps it and the status bar says so; ticked through
# its parameter, the page follows; End edit's tooltip names the page.
fc_add_gui_test(GuiEscapeEndsEditCheckbox_tests_run
                escape-ends-edit-checkbox.py --timeout 300)

# Mesh > Add triangle (Mesh_AddFacet) on a mesh: the program goes on (its
# helper view provider's property writes reached the command's undo step
# under an unregistered type and crashed it); the helper's markers and
# triangle drawn; Add triangle in one step; Esc and Finish in none.
fc_add_gui_test(GuiMeshAddFacet_tests_run mesh-add-facet.py --timeout 300)
# Mesh > Export writes the format the typed name names: "a.obj" with the
# default Binary STL type is an OBJ; a name the chosen type covers, or an
# unknown extension, keeps the type's format (register 773)
fc_add_gui_test(GuiMeshExportTypedExtension_tests_run mesh-export-typed-extension.py
                --timeout 300)

# A C++ exception from a PyCXX method that catches nothing (Fem's
# setMaxArea, SMESH's SALOME_Exception) inside a Qt slot ends as a Python
# exception in the slot -- its except and the line after it run -- and one
# the slot does not catch is a traceback, the program running on; before,
# it went through the interpreter (the PyCXX hook, docs/PythonBindings.md).
fc_add_gui_test(GuiPyCxxSlotRaisesInPython_tests_run
                pycxx-slot-raises-in-python.py --timeout 300)

# Escape in an edit with a mouse button held warns ("Please release all
# mouse buttons") only where it would end the edit: with the default
# settings a plain Escape ends nothing, so no warning and no Report view
# resizing the 3D view mid-drag; with View/EscapeEndsEdit on, and for
# Shift+Esc (End edit), the warning comes and the edit stays.
fc_add_gui_test(GuiEscHeldButtonNoWarning_tests_run
                esc-held-button-no-warning.py --timeout 300)

# Esc, or another mouse button, aborts a drag of a TechDraw section line, of
# one of its change point marks and of a detail's highlight: put back, data
# and picture, as at the press; the rest of the gesture does nothing; a
# release commits (docs/DragAbort.md, rows 7, 8, 10)
fc_add_gui_test(GuiTechDrawDragAbortDecorations_tests_run
                techdraw-drag-abort-decorations.py --timeout 300)
# Every drag on a TechDraw page leaves exactly one named step to undo, and a
# click that moves nothing leaves none (the user, 2026-12-10: "dragging view
# does not have explicit undo entry"; register 329 and the TechDraw undo
# audit). Red where main still lacks the step: a section line's symbol and a
# detail's reference letter (330, one step per move); the view rows (329)
# pass from 30d8ef955f.
fc_add_gui_test(GuiTdDragLeavesOneUndoStep_tests_run
                td-drag-leaves-one-undo-step.py --timeout 600)

# A drag of a TechDraw view is one named undo step, "Drag view", whatever
# moved with it; a click is none (register 329)
fc_add_gui_test(GuiTdViewDragNamedStep_tests_run td-view-drag-named-step.py --timeout 300)

# A dragged TechDraw view snaps into line with another view; Alt, the
# preference off, symbols, projection group views and typed X/Y do not;
# one "Drag view" step, also with a recompute pending (540)
fc_add_gui_test(GuiTdSnapViews_tests_run td-snap-views.py --timeout 300)

# A dragged section view snaps onto the line from its base view, on the
# arrows' side; Alt and the back side do not; Esc and a right press put
# it back at the press (540)
fc_add_gui_test(GuiTdSnapSections_tests_run td-snap-sections.py --timeout 300)

# A dragged dimension text snaps to its line's middle and into line with a
# parallel dimension; Alt, Allow Snap off and typed X/Y do not; Esc and a
# right press put it back at the press (540)
fc_add_gui_test(GuiTdSnapDims_tests_run td-snap-dims.py --timeout 300)

# A projection group dragged by its front view follows the pointer at each
# move and lands at the drop with Snap View Alignment on: it does not snap
# to its own views, which move with it; it still snaps onto another view's
# line (703)
fc_add_gui_test(GuiTdProjGroupDragNoSelfSnap_tests_run td-projgroup-drag-no-self-snap.py
                --timeout 300)

# Esc, or another mouse button, aborts a drag of a TechDraw view -- a part
# view, a selection, a projection group's view, a leader: X/Y, the drawn
# place, the undo list as at the press (docs/DragAbort.md rows 1-3,
# register 328)
fc_add_gui_test(GuiTdViewDragAbort_tests_run td-view-drag-abort.py --timeout 400)

# A drag of a section line's symbol or of a detail's reference letter is
# one named undo step, a click none, and Esc or another mouse button aborts
# it (register 330, docs/DragAbort.md)
fc_add_gui_test(GuiTdDecorationDragOneStep_tests_run td-decoration-drag-one-step.py
                --timeout 300)

# The step a section symbol's or a detail letter's drag leaves carries the
# drag's own name in another object's edit too, as a dimension's and a
# balloon's do (register 362)
fc_add_gui_test(GuiTdDecorationDragStepName_tests_run td-decoration-drag-step-name.py
                --timeout 300)

# A constraint label drag is aborted by Escape, the right or the middle
# button: the labels, the undo list and the picture as at the press
# (docs/DragAbort.md; ViewProviderSketch::abortConstraintDrag).
fc_add_gui_test(GuiSketchLabelDragAbort_tests_run
                sketch-label-drag-abort.py
                --timeout 300)

# OK in a section's panel does not abort on a section named otherwise
# (register 316)
fc_add_gui_test(GuiTdSectionOkOtherName_tests_run td-section-ok-other-name.py
                --timeout 200)

# A complex section on a closed profile is made, Offset and Aligned, and a
# page whose section fails still opens (register 584)
fc_add_gui_test(GuiTdComplexSectionClosedProfile_tests_run
                td-complex-section-closed-profile.py --timeout 200)

# Every TechDraw task panel fits the task view's usual width: under the
# larger of 300 px and PartDesign's Pad panel
fc_add_gui_test(GuiTdTaskPanelWidth_tests_run td-task-panel-width.py
                --timeout 200)

# A section is labelled from its identifier, the panel offering the first
# letter no section or detail uses; no empty dash, and a label the user gave
# kept when the identifier changes
fc_add_gui_test(GuiTdSectionAutoLabel_tests_run td-section-auto-label.py
                --timeout 200)

# The transaction panel's graph pane repaints a row's band past its lanes
# with the row when the selection changes, not only its column (333).
fc_add_gui_test(GuiTxnGraphStripFollowsSelection_tests_run
                txn-graph-strip-follows-selection.py
                --timeout 300)

# A PartDesign handle's tip waiting to show is cancelled by any press: it
# does not come up behind the handle's menu (339).
fc_add_gui_test(GuiHandleTipCancelledByPress_tests_run
                handle-tip-cancelled-by-press.py
                --timeout 300)

# With the page renderer the vertex dots and centre marks follow Show
# Frames, a geometry feed while frames were off included (register 373).
fc_add_gui_test(GuiTdVgFramesFollowToggle_tests_run
                td-vg-frames-follow-toggle.py
                --timeout 300)

# A migration recompute ends the same in process, with MakeInline and by a
# worker: every dimension's references, value and error (docs/WorkerProcess.md
# sec 111, 313)
fc_add_gui_test(GuiTDMigrationRoutesAgree_tests_run
                td-migration-routes-agree.py
                --timeout 840)

# A drawing's objects are made once in one recompute: the views' callbacks
# (postHlrTasks, postFaceExtractionTasks, reportReady) no longer make again
# what the recompute makes, inside it -- pumped in by the progress bar while a
# slow object runs -- or after it.
fc_add_gui_test(GuiTechDrawRecomputeOnce_tests_run
                techdraw-recompute-once.py
                --timeout 300)

# A cosmetic edge and a centre line keep their format on every route that puts
# a stored projection back: found by selection, drawn at their width, hidden by
# the line-decor dialog, an edge saved hidden kept hidden; ids of their own (371)
fc_add_gui_test(GuiTdCosmeticFormatFoundOnEveryRoute_tests_run
                td-cosmetic-format-found-on-every-route.py
                --timeout 600)

# A cosmetic edge erased with the eraser, undone and redone: no crash, and gone,
# back, gone -- the undo's copy of the list holds records of its own (389)
fc_add_gui_test(GuiTdCosmeticEraseUndoRedo_tests_run
                td-cosmetic-erase-undo-redo.py
                --timeout 300)

# Delete with only a cosmetic vertex or line of a projection group's anchor view
# selected deletes it, where the anchor view itself is refused (394)
fc_add_gui_test(GuiTdDeleteCosmeticOnAnchorView_tests_run
                td-delete-cosmetic-on-anchor-view.py
                --timeout 300)

# The cosmetic eraser erases: a cosmetic edge, a centre line and a cosmetic vertex
# erased after a worker's recompute stay gone after another, a reopen, an undo and
# a redo; an element with no record is said, not erased silently (389)
fc_add_gui_test(GuiTdCosmeticEraserErases_tests_run
                td-cosmetic-eraser-erases.py
                --timeout 900)

# A hatch of a face its view does not have is in error, named, after a
# recompute here with the hatch alone changed and after a worker's; in error
# it is selectable, editable and deletable, and Up-to-date again re-pointed
# (530)
fc_add_gui_test(GuiTdHatchErrorOperable_tests_run
                td-hatch-error-operable.py
                --timeout 300)
# A view undone out of its error (its Source emptied) is touched, recomputed
# and drawn again, and a redo puts it back in error (636)
fc_add_gui_test(GuiTdViewUndoOutOfError_tests_run
                td-view-undo-out-of-error.py
                --timeout 300)
# TechDraw's default line group is FC 0.50mm: a profile with none stored
# draws a new view's lines 0.50 / 0.25 / 0.35 and a dimension's 0.25; a
# stored line group is kept (642)
fc_add_gui_test(GuiTdLineGroupDefault_tests_run td-line-group-default.py --timeout 240)
# A step opened on a mouse move is the view's under the pointer, not the
# active view's nor no view's; a stream of moves NOTEs its cost (646)
# A TechDraw insert run from a 3D view books its step to the page it goes on:
# Create Projection Group from the 3D view's toolbar is booked to the page's
# view and undone there, a page named by the selection too; then the user's
# own steps on the page and the 3D view's undo of the group, unrefused (643, 644)
fc_add_gui_test(GuiTdInsertBooksToItsPage_tests_run td-insert-books-to-its-page.py
                --timeout 300)

fc_add_gui_test(GuiMouseMoveBooksItsView_tests_run mouse-move-books-its-view.py
                --timeout 240)

# A view that closes keeps its steps: a page's view closed, the page deleted,
# another page still does not list its step, a 3D view does (647)
fc_add_gui_test(GuiClosedViewKeepsItsSteps_tests_run closed-view-keeps-its-steps.py
                --timeout 240)

# A view's frame flipping with its selection (frames hidden) frees none of
# its vertex dots: shown or hidden, never made again -- a dot freed by its
# view's deselect inside the scene's clearSelection() was the next one it
# deselected (register 415)
fc_add_gui_test(GuiTdFrameFlipFreesNoDots_tests_run
                td-frame-flip-frees-no-dots.py
                --timeout 600)

# The page renderer's composite switched off while a page is shown on a GL
# viewport: drawn again on a raster one, no crash; SKIP where the page never
# gets a GL viewport (register 417)
fc_add_gui_test(GuiTdPageCompositeOffRedraws_tests_run
                td-page-composite-off-redraws.py
                --timeout 300)

# A worker's put-in of a shape equal to the one there is told once, and the
# view still draws it (register 412)
fc_add_gui_test(GuiPutInSameShapeDrawn_tests_run
                put-in-same-shape-drawn.py
                --timeout 300)

# A sketch's solver state in its edit is the same whether its recompute was
# made here or by a worker: the panel after a failed solve, and the
# conflicting and redundant constraints (docs/WorkerProcess.md sec 114, 314)
fc_add_gui_test(GuiSketchSolverStateByWorker_tests_run
                sketch-solver-state-by-worker.py
                --timeout 600)

# A sketch in its edit is coloured, and "select elements with DoFs" selects,
# the same after a worker's recompute as after one here: a line with four
# distances, an arc (docs/WorkerProcess.md sec 114, 314)
fc_add_gui_test(GuiSketchDofColoursByWorker_tests_run
                sketch-dof-colours-by-worker.py
                --timeout 600)

# A sketch's edit counts no step of its own start as its own, so its Cancel
# takes back what was made in it and asks nothing; a 3D sketch's too
# (docs/WorkerProcess.md sec 114, 314)
fc_add_gui_test(GuiSketchEditOwnsNoStepOfItsStart_tests_run
                sketch-edit-owns-no-step-of-its-start.py
                --timeout 300)

# A change the log takes no op of -- a property never saved -- books no
# step to the edit of its object; one the log holds does (314)
fc_add_gui_test(GuiEditUnloggedChangeBooksNothing_tests_run
                edit-unlogged-change-books-nothing.py
                --timeout 300)

# The transaction panel's three panes stand side by side when it is wide,
# one above the other when it is tall, past a margin, with the sizes kept
# for each (334; docs/TransactionLogGuide.md section 3).
fc_add_gui_test(GuiTxnPanelPanesFollowShape_tests_run
                txn-panel-panes-follow-shape.py
                --timeout 400)

# The transaction panel's diff bar is turned on and off by a box, kept, and
# says why what is chosen cannot be compared: no faces, not a Part shape, a
# shape the log let go (336; docs/TransactionLogGuide.md section 6).
fc_add_gui_test(GuiTxnDiffBarEnableAndSaysWhy_tests_run
                txn-diff-bar-enable-and-says-why.py
                --timeout 300)

# register 649: the transaction panel says which objects each step touched (view providers
# marked) and in which view it was made; its filter finds a row by any object it names; an
# op's container reads "Label (Name)"; a box shows only the rows touching the selection
fc_add_gui_test(GuiTxnLogObjectsAndViews_tests_run txn-log-objects-and-views.py --timeout 240)

# register 1302: the operations tree draws each row once, whatever is opened and closed,
# and has groups only under an object
fc_add_gui_test(GuiTxnLogOpsTreeAsDrawn_tests_run txn-log-ops-tree-as-drawn.py --timeout 300)

# register 1301: the list's columns, their widths and order are the user's, kept in the
# settings by name; the Name's tooltip has every field; a row's menu goes to the row it
# undid, the one that undid it and the one it merged
fc_add_gui_test(GuiTxnPanelColumns_tests_run txn-panel-columns.py --timeout 300)
fc_add_gui_test(GuiTxnPanelGoesToRows_tests_run txn-panel-goes-to-rows.py --timeout 300)

# The panel's tabs stand left of its lists, so that a list's header is level with that of
# the detail beside it, in the Classic, Light and Dark themes
fc_add_gui_test(GuiTxnPanelHeadersLevel_tests_run txn-panel-headers-level.py --timeout 400)

# register 1471: its compare row asks for the lines it has at its width, one docked wide, two
# narrow, from one to the other in a session and floating
fc_add_gui_test(GuiTxnPanelCompareRow_tests_run txn-panel-compare-row.py --timeout 420)

# register 1426: docked beside another panel it is made as low as its lists allow, whatever the
# length of its tabs, on a screen at 100 % and at 200 %
fc_add_gui_test(GuiTxnPanelLow_tests_run txn-panel-low.py --timeout 300)
fc_add_gui_test(GuiTxnPanelLowHiDpi_tests_run txn-panel-low.py --timeout 300)
set_property(TEST GuiTxnPanelLowHiDpi_tests_run APPEND PROPERTY
             ENVIRONMENT "QT_SCALE_FACTOR=2;GT_RATIO=2")

# register 1373: the graph's rows stay level with the list's when the theme, its sheet or the
# font changes while the program runs
fc_add_gui_test(GuiTxnGraphRowsFollowTheme_tests_run txn-graph-rows-follow-theme.py --timeout 300)

# register 1385: a step in the lists of Undo and Redo has the tooltip its row has in the
# transaction panel, the panel there or not
fc_add_gui_test(GuiUndoListTooltips_tests_run undo-list-tooltips.py --timeout 300)

# register 649 item 11: the operations tree is a model over the store -- a row deleting
# 2000 objects shows its owners only, in under 0.2 s, no op read; an owner's ops read
# when it is opened, 200 a page, "+N more" reading the next
fc_add_gui_test(GuiTxnLogOpsScale_tests_run txn-log-ops-scale.py --timeout 600)

# register 649 item 13: the panel's 3D-view comparison is one line docked at the bottom,
# two at a side; one pair is said after "Compare in the 3D view:", not a combo of one;
# the objects are "Of:", the status ends their line
fc_add_gui_test(GuiTxnDiffBarLayout_tests_run txn-diff-bar-layout.py --timeout 240)

# register 957: docked at a side the panel can be made narrow and grows no line for it:
# what has no room is under a ">>" button, and a comparison that is on is seen to be on
fc_add_gui_test(GuiTxnPanelNarrow_tests_run txn-panel-narrow.py --timeout 240)

# register 958: what a file writes as it is opened is made in no view, whatever tab was
# in front; a step made with the Start page in front says so, not "another view"
fc_add_gui_test(GuiTxnViewOfOpenedFile_tests_run txn-view-of-opened-file.py --timeout 240)

# register 966: a save shows in the transaction panel's lists at once, not with the next step
fc_add_gui_test(GuiTxnListsTellOfSave_tests_run txn-lists-tell-of-save.py --timeout 180)

# register 960: a grey row of the transaction panel says what it is, on its Name and its
# Kind and, selected, in the value pane; the box reads "Hide records (grey rows)"
fc_add_gui_test(GuiTxnGreyRowsExplained_tests_run txn-grey-rows-explained.py --timeout 300)

# register 649 item 9: a transaction row is one row across the graph pane and the list --
# a click anywhere in the pane selects it, its highlight one colour across the two
fc_add_gui_test(GuiTxnLogGraphRowWhole_tests_run txn-log-graph-row-whole.py --timeout 180)

# Registers 342 and 344: the versions the cadence took marked "*" with
# "Auto saved" first in one tooltip a row; a comment on a version, from
# "Edit comment...", in its column and the tooltip, clipped when long.
fc_add_gui_test(GuiTxnVersionsAutoMarkAndComments_tests_run
                txn-versions-auto-mark-and-comments.py
                --timeout 300)

# Under the Light theme a list's second rows are told apart: the property
# editor's and the transaction panel's, the selection and the pointer's row
# apart from both, greyed text still read (335).
fc_add_gui_test(GuiLightThemeRowsStripe_tests_run
                light-theme-rows-stripe.py
                --timeout 300)

# A hidden line's dashes and gaps are as long as its line standard asks, at
# the hidden width (registers 360, 368): one run per standard, the page
# renderer reading a standard's elements once.
fc_add_gui_test(GuiTdHiddenDashLengthsAnsi_tests_run td-hidden-dash-lengths.py --timeout 180)
set_property(TEST GuiTdHiddenDashLengthsAnsi_tests_run APPEND PROPERTY
             ENVIRONMENT "TD_DASH_STANDARD=0")
fc_add_gui_test(GuiTdHiddenDashLengthsAsme_tests_run td-hidden-dash-lengths.py --timeout 180)
set_property(TEST GuiTdHiddenDashLengthsAsme_tests_run APPEND PROPERTY
             ENVIRONMENT "TD_DASH_STANDARD=1")
fc_add_gui_test(GuiTdHiddenDashLengthsIso_tests_run td-hidden-dash-lengths.py --timeout 180)
set_property(TEST GuiTdHiddenDashLengthsIso_tests_run APPEND PROPERTY
             ENVIRONMENT "TD_DASH_STANDARD=2")

# A split refused for the minimum view cell size says why, each time, in
# the status bar and the report view, by command, menu or corner drag; a
# view opened into a tab says nothing (register 413)
fc_add_gui_test(GuiViewSplitRefusalSaysWhy_tests_run
                view-split-refusal-says-why.py
                --timeout 300)

# Twelve 3D views open at once -- three documents, each its tab plus three
# panes -- each draw their own document's model, and bgfx's frame buffers in
# use stay under its limit (register 709)
fc_add_gui_test(GuiTwelveViewsDraw_tests_run
                twelve-views-draw.py
                --timeout 300)

# A corner handle dragged past where its view keeps the minimum cell size
# closes that view, as a border dragged into it does (register 419)
fc_add_gui_test(GuiViewCornerDragClosesPastMinimum_tests_run
                view-corner-drag-closes-past-minimum.py
                --timeout 400)

# A corner handle dragged out into the view beside it adds a new view there,
# carved from that neighbour; past the neighbour's minimum, its close
# (register 429)
fc_add_gui_test(GuiViewCornerDragOutwardAddsAView_tests_run
                view-corner-drag-outward-adds-a-view.py
                --timeout 400)

# A view closed by a corner drag gives its room to one view only: the view
# dragged from, or the view beside the handle (register 434)
fc_add_gui_test(GuiViewCornerDragCloseGivesRoomBeside_tests_run
                view-corner-drag-close-gives-room-beside.py
                --timeout 400)

# While a corner handle is dragged the status bar says what letting go will
# do, and the cursor shows it (register 433)
fc_add_gui_test(GuiViewCornerDragSaysWhatReleaseDoes_tests_run
                view-corner-drag-says-what-release-does.py
                --timeout 400)

# A TechDraw page zooms as the navigation style says and follows the zoom
# settings changed while it is open: Zoom step, Invert zoom and Zoom at cursor
# on the next notch, PageUp/PageDown in every style, Touchpad about the cursor,
# OpenCascade's Ctrl+LMB drag zoom across as in the 3D view (421)
fc_add_gui_test(GuiTdPageNavigationSettings_tests_run
                td-page-navigation-settings.py
                --timeout 300)

# Every input the status bar's hints can show draws a picture: the mouse
# inputs' SVGs exist in Gui's resources, and a hint with one draws it; the
# key caps still draw (register 438)
fc_add_gui_test(GuiHintIcons_tests_run
                gui-hint-icons.py
                --timeout 200)

# A document is not read again in place while it is being read, still
# loading, or snapshotted: a restore a snapshot's view-provider drain let a
# queued call run crashed in the drain's next object (report 293).
fc_add_gui_test(GuiRestoreRefusedMidRead_tests_run
                restore-refused-mid-read.py
                --timeout 900)

# A dimension's panel holding its transaction to OK (each change not a step)
# keeps it past another document closed during the edit -- a copy saved,
# opened and closed, a document opened before -- and Cancel takes the edit
# back; with PerViewEdit on, Cancel is as it is with no copy (register 451)
fc_add_gui_test(GuiTdEditHeldStepKeptPastACopy_tests_run
                td-edit-held-step-kept-past-a-copy.py
                --timeout 300)

# A process ended while widgets wait to be deleted ends with its own code: an
# os._exit right after a TechDraw page's document is closed, with and without
# a Python wrapper of its view held, and a normal close that still runs the
# deletes (register 455)
fc_add_gui_test(GuiExitWithQueuedDeletes_tests_run
                exit-with-queued-deletes.py
                --timeout 600)

# The same for a served document's own scene root (SceneServeSource), let go
# by the same commit (2f00d6fe04): with a datum shown, its render cache
# manager keeps a path from the served root to the datum's pick-through node,
# which held the root. Seen on the datum's root, which that path holds.
fc_add_gui_test(GuiServeCloseFreesServedRoot_tests_run
                serve-close-frees-served-root.py
                --timeout 300)

# A Part::CustomFeature given a look is drawn in it: red through ShapeColor or
# ShapeAppearance, before the shape or after, read back red, through undo and
# redo and a save; a plain Part::Feature the same (register 418)
fc_add_gui_test(GuiCustomFeatureAppearance_tests_run
                custom-feature-appearance.py
                --timeout 400)

# Update template fields opens its dialog: each row ticked as the file means,
# the document's data offered, OK writing the ticked rows into the template's
# fields; it raised a TypeError on PySide6 6.11 before (register 486)
fc_add_gui_test(GuiTdFillTemplateFieldsOpens_tests_run
                td-fill-template-fields-opens.py
                --timeout 300)

# register 482: Keep Updated switched back on, and Redraw Page, draw the
# model as it is now -- here, by the Recompute command in a worker, and with
# the view's own recompute in a worker (docs/WorkerProcess.md sec 115);
# register 483: Insert Default Page's undo step has the command's name
fc_add_gui_test(GuiTdKeepUpdatedBackOnRedraws_tests_run td-keep-updated-back-on-redraws.py
                --timeout 240)
fc_add_gui_test(GuiTdKeepUpdatedBackOnRedrawsWorker_tests_run td-keep-updated-back-on-redraws.py
                --timeout 300)
set_property(TEST GuiTdKeepUpdatedBackOnRedrawsWorker_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_MODE=worker")
fc_add_gui_test(GuiTdKeepUpdatedBackOnRedrawsByWorker_tests_run td-keep-updated-back-on-redraws.py
                --timeout 300)
set_property(TEST GuiTdKeepUpdatedBackOnRedrawsByWorker_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_MODE=redraw-worker")

# A page's making undone while its view has a frame refresh waiting: the
# refresh no longer reads the page's freed view provider (493). Freed
# memory is scribbled over, so a read of it crashes every time.
fc_add_gui_test(GuiTdPageUndoWithFrameRefresh_tests_run
                td-page-undo-with-frame-refresh.py
                --timeout 240)
set_property(TEST GuiTdPageUndoWithFrameRefresh_tests_run APPEND PROPERTY ENVIRONMENT
             "MallocScribble=1" "MALLOC_PERTURB_=85")

# register 495: opening a document whose Document.xml is cut short says so
# in a box, and the application goes on
fc_add_gui_test(GuiOpenDamagedDocumentSaysSo_tests_run open-damaged-document-says-so.py
                --timeout 180)

# register 1587: a view's value that could not be read is saved as it was found
fc_add_gui_test(GuiViewValueNotReadIsKept_tests_run view-value-not-read-is-kept.py
                --timeout 300)

# register 1342: a damaged entry costs what is in it, the view's entries too
fc_add_gui_test(GuiDamagedEntryCostsItsValue_tests_run damaged-entry-costs-its-value.py
                --timeout 240)
fc_add_gui_test(GuiStartPageWithDamagedFiles_tests_run start-page-with-damaged-files.py
                --timeout 180)

# register 1341: colors that cannot be read are told, and kept
fc_add_gui_test(GuiDamagedColorsAreKept_tests_run damaged-colors-are-kept.py
                --timeout 240)

# register 1363: a document of which only a part could be read is not its file
fc_add_gui_test(GuiHalfReadIsNotItsFile_tests_run half-read-document-is-not-its-file.py
                --timeout 180)

# register 1412: STEPZ is unpacked and packed in a folder of its own, and leaves
# what the common temporary folder has under its name
fc_add_gui_test(GuiStepzOwnFolder_tests_run stepz-own-folder.py --timeout 180)

# register 1377: opening a file again does not take the edits of its document away
fc_add_gui_test(GuiOpenAgainKeepsWhatIsOpen_tests_run open-again-keeps-what-is-open.py
                --timeout 180)

# registers 1420, 1421: a command that opens a file by its path leaves the open document as it is
fc_add_gui_test(GuiCommandsKeepTheOpenDocument_tests_run commands-keep-the-open-document.py
                --timeout 180)

# register 1553: a branch or an older version opened by itself is not closed with its changes unasked
fc_add_gui_test(GuiBranchClosedWithChanges_tests_run branch-closed-with-changes.py --timeout 500)

# register 1548: a change made while a file's view providers are being built counts as one
fc_add_gui_test(GuiChangeWhileViewsAreBuilt_tests_run change-while-views-are-built.py --timeout 700)

# register 1395: a document open in part cannot be saved, and whoever tries is told
fc_add_gui_test(GuiOpenInPartIsNotSaved_tests_run open-in-part-is-not-saved.py --timeout 180)

# register 1400: the views made after an open are no change of what links to them
fc_add_gui_test(GuiLateViewsAreNoChange_tests_run late-views-are-no-change.py --timeout 180)

# register 1304, 1343: an open says in one box what is missing in the file or damaged
fc_add_gui_test(GuiOpenSaysWhatIsMissing_tests_run open-says-what-is-missing.py --timeout 240)
# register 1620: and so do the tree's reload, and a file handed to a running program
fc_add_gui_test(GuiOpenedAgainOrHandedOver_tests_run
                opened-again-or-handed-over.py --timeout 180)

# register 506: Insert Landmark Dimension's refusal says plainly what to
# select, under the title the other dimension commands use
fc_add_gui_test(GuiTdLandmarkRefusalSaysWhatToSelect_tests_run
                td-landmark-refusal-says-what-to-select.py --timeout 180)

# registers 508, 509: Link Dimension to 3D Geometry is one undo step, Cancel
# none, and its panel names the edge plainly
fc_add_gui_test(GuiTdLinkDimensionUndoAndNames_tests_run td-link-dimension-undo-and-names.py
                --timeout 240)

# Printing or exporting TechDraw pages changes nothing in the document (no
# undo step, not modified, frames and template marks as they were, also when
# the file cannot be written); the PDF's contents page names each page's
# document; an SVG's template group is named after the template (496-498)
fc_add_gui_test(GuiTdPrintExportTouchNothing_tests_run
                td-print-export-touch-nothing.py
                --timeout 400)

# Arc Length and Axonometric length dimensions measure the model (an edge
# along its curve, projected or True), and the extension dimension commands
# say what to select (502-507)
fc_add_gui_test(GuiTdDimsMeasureAlongEdge_tests_run
                td-dims-measure-along-edge.py
                --timeout 400)

# registers 514, 515: a new section view is one named undo step; its Cancel
# takes it away and nothing else; an unchanged re-edit OK makes none
fc_add_gui_test(GuiTdSectionPanelCancelAndNames_tests_run td-section-panel-cancel-and-names.py
                --timeout 240)

# A broken view whose break is a straight edge draws its break lines with
# each Break Line Type, and setting the type raises nothing; projectEdge cast
# the projection's compound to an edge before (register 529)
fc_add_gui_test(GuiTdBrokenViewEdgeBreak_tests_run
                td-broken-view-edge-break.py
                --timeout 300)

# The drawing templates the program ships carry Thundereal's mark, not
# FreeCAD's: no logo paths and no "FreeCAD" text on the sheet, the mark in
# each template that had the logo, and a new default page showing it in the
# logo's box (register 528)
fc_add_gui_test(GuiTdTemplatesThunderealMark_tests_run
                td-templates-thundereal-mark.py
                --timeout 300)

# A drag in the tree aborts on Esc or another mouse button, as every drag
# does (docs/DragAbort.md; register 545)
fc_add_gui_test(GuiTreeDragAbort_tests_run
                tree-drag-abort.py
                --timeout 300)

# Insert Clip Group puts the clip on the page, Add View to Clip Group puts a
# view in it and Remove takes it out; the clip never reached the page before,
# its addView line having a parenthesis too many (register 534)
fc_add_gui_test(GuiTdClipGroupOnPage_tests_run
                td-clip-group-on-page.py
                --timeout 300)

# Share View and Move View are each one named undo step and Cancel opens
# none; both ran their move with no transaction open, so the next Undo took
# back the step before it (register 536)
fc_add_gui_test(GuiTdShareMoveViewUndo_tests_run
                td-share-move-view-undo.py
                --timeout 300)

# Dragging a view onto a clip in the tree puts it in the clip, dragging it
# out takes it out; the clip's view provider had neither (register 539)
fc_add_gui_test(GuiTdClipTreeDragDrop_tests_run
                td-clip-tree-drag-drop.py
                --timeout 300)

# A save while the level ladder meshes in helpers goes through: a child
# started during the save no longer takes a handle to its temporary file,
# whose rename onto the project file it refused on Windows (register 547)
fc_add_gui_test(GuiSaveWhileHelpersStart_tests_run
                save-while-helpers-start.py
                --timeout 400)

# Std_Restart closes the program and starts it again, through the detached
# start that gives a child its own pipes and nothing else (register 547)
fc_add_gui_test(GuiRestartRelaunches_tests_run
                restart-relaunches.py
                --timeout 300)

# Every frame's near and far planes hold what that frame's camera sees: an
# animated quarter turn, the start of a sketch edit's turn, and a large object
# out of view to the side not widening the depth range (register 472). With
# the platform's own backend, and with Coin alone as the control.
fc_add_gui_test(GuiViewClipPlanesCurrentCamera_tests_run
                view-clip-planes-current-camera.py
                --timeout 300)
fc_add_gui_test(GuiViewClipPlanesCurrentCameraLegacy_tests_run
                view-clip-planes-current-camera.py
                --timeout 300)
set_property(TEST GuiViewClipPlanesCurrentCameraLegacy_tests_run APPEND PROPERTY
             ENVIRONMENT "GT_RENDER_TYPE=Legacy")

# An on-view value's label stays where it belongs on the first frame of a
# camera move: the top row's and a handle's, after a zoom and a pan. With the
# platform's own backend, and with Coin alone as the control (register 470)
fc_add_gui_test(GuiOnViewLabelsFollowTheCamera_tests_run
                on-view-labels-follow-the-camera.py
                --timeout 400)
fc_add_gui_test(GuiOnViewLabelsFollowTheCameraLegacy_tests_run
                on-view-labels-follow-the-camera.py
                --timeout 400)
set_property(TEST GuiOnViewLabelsFollowTheCameraLegacy_tests_run APPEND PROPERTY
             ENVIRONMENT "GT_RENDER_TYPE=Legacy")

# An on-view edit's handles are their size on the first frame of a camera
# move: after a zoom in, a zoom out and a pan, with the platform's own backend
# (register 470, phase 2). No Coin-alone row: Coin alone draws no handles in
# this edit to measure.
fc_add_gui_test(GuiOnViewHandlesSizedPerFrame_tests_run
                on-view-handles-sized-per-frame.py
                --timeout 400)

# What has a constant size on the screen has it on every frame of a zoom, in
# each cell of a split view by its own camera (register 1474)
fc_add_gui_test(GuiAutoZoomSizedPerFrame_tests_run
                autozoom-sized-per-frame.py
                --timeout 400)
fc_add_gui_test(GuiAutoZoomSizedPerFrameCanvas_tests_run
                autozoom-sized-per-frame.py
                --timeout 400)
set_property(TEST GuiAutoZoomSizedPerFrameCanvas_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_CANVAS=1")

# An on-view edit's gizmo handles are drawn when Coin draws them: a Pad's, a
# Fillet's, a Revolution's, with Coin alone (Legacy) and with the platform's
# backend, which drew them all along (register 550)
fc_add_gui_test(GuiGizmoHandlesDrawnByCoinLegacy_tests_run
                gizmo-handles-drawn-by-coin.py
                --timeout 300)
set_property(TEST GuiGizmoHandlesDrawnByCoinLegacy_tests_run APPEND PROPERTY
             ENVIRONMENT "GT_RENDER_TYPE=Legacy")
fc_add_gui_test(GuiGizmoHandlesDrawnByCoin_tests_run
                gizmo-handles-drawn-by-coin.py
                --timeout 300)

# 543, ports of upstream's no-parent-page series: a TechDraw panel opened for a view
# on no page fails cleanly
fc_add_gui_test(GuiTdPortNoParentPage_tests_run td-port-no-parent-page.py --timeout 180)

# 543, ports of upstream's scale and placement fixes: an axonometric length dimension
# and bolt circle centre lines on a view drawn at 1:2
fc_add_gui_test(GuiTdPortScaleAndPlacement_tests_run td-port-scale-and-placement.py --timeout 180)

# The render cache setting holds for the session only and no search lists it:
# a stored 0 is dropped at the start, Python still switches it and the view
# follows, a save leaves it out (the user, 2026-12-16). The run starts from a
# user.cfg that stores 0 under the renderer type Legacy (GT_SEED_CFG).
fc_add_gui_test(GuiRenderCacheSessionOnly_tests_run
                render-cache-session-only.py
                --timeout 180)
set_property(TEST GuiRenderCacheSessionOnly_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/render-cache-session-only.user.cfg")

# A recompute with the workers: Edit > Stop cancels it asking nothing, Esc
# does not stop it, a sketch in edit keeps its Esc, Stop cancels two
# documents' at once (docs/WorkerProcess.md sec 104; 567).

# Edit > Stop (Std_Stop, Ctrl+Shift+R) and the stop button stop a recompute
# with the workers or here, asking nothing; not with stopping a recompute
# disallowed (567)
fc_add_gui_test(GuiStopCommand_tests_run stop-command.py --timeout 400)

# No Esc stops a recompute, with the workers or here, nor asks anything (567)
fc_add_gui_test(GuiEscCancelsNothing_tests_run esc-cancels-nothing.py --timeout 300)

# Ctrl+Z while a recompute runs stops it and undoes the change, once (567)
fc_add_gui_test(GuiUndoStopsRecompute_tests_run undo-stops-recompute.py --timeout 300)

# Undo and redo beside a binder whose copy is in a hidden document: that one records none of
# the user's steps, and Undo does not go into it (register 1074). Freed memory overwritten
fc_add_gui_test(GuiUndoWithACopyingBinder_tests_run undo-with-a-copying-binder.py --timeout 240)
set_property(TEST GuiUndoWithACopyingBinder_tests_run APPEND PROPERTY ENVIRONMENT
             "MALLOC_PERTURB_=165")

# No Esc cancels a TechDraw view's making; Edit > Stop does, and the view
# keeps its drawing from before, says so and is touched (563, 567)
fc_add_gui_test(GuiTdMakingCancelRepaints_tests_run
                td-making-cancel-repaints.py
                --timeout 240)

# A sketch edited while its document still loads does not loop on its own
# view property: setEdit right after the open, then the load finishing
# (register 562)
fc_add_gui_test(GuiEditWhileLoadingWritesNoLoop_tests_run
                edit-while-loading-writes-no-loop.py
                --timeout 300)

# An import of a .cfg into the View group keeps every key the file has, with
# the renderer type Legacy stored: the import's writes no longer go to
# children the group released (558). The run starts from a user.cfg with
# Legacy and two View keys of its own (GT_SEED_CFG).
fc_add_gui_test(GuiParamImportKeepsKeys_tests_run
                param-import-keeps-keys.py
                --timeout 180)
set_property(TEST GuiParamImportKeepsKeys_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/param-import-keeps-keys.user.cfg")

# A float that is set while Tools > Edit parameters is open has one line there, a
# float with its decimals, and a value typed there is that float's (1560)
fc_add_gui_test(GuiEditParametersNewFloat_tests_run edit-parameters-new-float.py
                --timeout 120)
# ... and a float there keeps its digits: shown, asked for, OK without a change, typed,
# new and renamed (1562). Its floats are in the user.cfg the run starts from.
fc_add_gui_test(GuiEditParametersFloatDigits_tests_run edit-parameters-float-digits.py
                --timeout 180)
set_property(TEST GuiEditParametersFloatDigits_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/edit-parameters-float-digits.user.cfg")
# ... and a key renamed there keeps its line, with Monitor on too, which deleted it
# while it was being renamed (1563)
fc_add_gui_test(GuiEditParametersRenameKey_tests_run edit-parameters-rename-key.py
                --timeout 180)

# The Section View panel's direction dial reads in every look: its ink stands
# 4.5 to 1 against its face in Classic, Light and Dark, and with a palette
# whose Window is light under white text (the Dark look on Linux, 576)
fc_add_gui_test(GuiTdCompassDialLooks_tests_run td-compass-dial-looks.py --timeout 240)

# A theme saved from Dark or Light is drawn as that is, at the start, as it is saved
# and applied after another (register 1595). Scored against the tree before: 3 checks
# with the first settings, the one check with the second
fc_add_gui_test(GuiSavedThemeKeepsItsColours_tests_run saved-theme-keeps-its-colours.py
                --timeout 420)
set_property(TEST GuiSavedThemeKeepsItsColours_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/saved-from-dark.user.cfg")
fc_add_gui_test(GuiSavedLightThemeKeepsItsColours_tests_run saved-theme-keeps-its-colours.py
                --timeout 180)
set_property(TEST GuiSavedLightThemeKeepsItsColours_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SAVED=Light" "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/saved-from-light.user.cfg")

# The panels laid over the 3D view, with no sheet named for them, have the one of the
# theme's own colour scheme at once (register 1595)
fc_add_gui_test(GuiOverlaySheetFollowsTheScheme_tests_run overlay-sheet-follows-the-scheme.py
                --timeout 120)

# register 477: the light and dark themes come with the overlay on and Classic
# with it off, laid out at once; a pack saved with the main window layout
# carries the overlay; the Auto theme following the desktop leaves the user's
# layout as it is
fc_add_gui_test(GuiThemePacksCarryOverlayLayout_tests_run theme-packs-carry-overlay-layout.py
                --timeout 240)
fc_add_gui_test(GuiThemePacksCarryOverlayLayoutAuto_tests_run theme-packs-carry-overlay-layout.py
                --timeout 180)
set_property(TEST GuiThemePacksCarryOverlayLayoutAuto_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_MODE=auto"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/theme-packs-carry-overlay-layout-auto.user.cfg")

# An overlay panel's stored Sizes (register 484): all 0 is read as tabs, one
# dock shown, and the panel stores no Sizes while it has no room laid out; a
# split that names a size -- the Overlay preset's 652,652,0 and 220,220, the
# user's own -- is kept. Each from a seeded profile (GT_SEED_CFG).
fc_add_gui_test(GuiOverlaySizesAllZero_tests_run overlay-stored-sizes.py --timeout 180)
set_property(TEST GuiOverlaySizesAllZero_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_KIND=zero"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/overlay-sizes-all-zero.user.cfg")
fc_add_gui_test(GuiOverlaySizesPreset_tests_run overlay-stored-sizes.py --timeout 180)
set_property(TEST GuiOverlaySizesPreset_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_KIND=preset"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/overlay-sizes-preset.user.cfg")
fc_add_gui_test(GuiOverlaySizesOrder_tests_run overlay-stored-sizes.py --timeout 180)
set_property(TEST GuiOverlaySizesOrder_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_KIND=order"
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/overlay-sizes-order.user.cfg")
fc_add_gui_test(GuiOverlaySizesAtRunTime_tests_run overlay-stored-sizes.py --timeout 180)
set_property(TEST GuiOverlaySizesAtRunTime_tests_run APPEND PROPERTY ENVIRONMENT "GT_KIND=runtime")

# A task box's body follows the theme: a label in it reads in Light, in Dark
# with the panel open when the theme changed and opened after, and in Classic
# on a dark desktop (595)
fc_add_gui_test(GuiTaskBoxFollowsTheme_tests_run
                task-box-follows-theme.py
                --timeout 240)

# A panel held in an overlay is saved shown: a save with no document open, the
# overlays hidden, wrote every panel closed, and the next preference pack hid
# them all (register 733). A panel closed by hand in an overlay stays closed.
fc_add_gui_test(GuiDockStateKeepsOverlaidDocks_tests_run
                dock-state-keeps-overlaid-docks.py
                --timeout 180)
# A theme applied keeps the document's view the active one: an overlay
# reloaded with the focus in one of its panels gave the focus to the next
# widget in the window's chain, the Start page, which the MDI area made the
# active view, and over it the overlays hid themselves (register 754).
fc_add_gui_test(GuiOverlayThemeKeepsActiveView_tests_run
                overlay-theme-keeps-active-view.py
                --timeout 240)

# A theme never opens a panel the user closed: its overlay layout says where a
# panel goes, not that it opens. Closed by hand in Classic, the Report view and
# the Selection view stay closed and saved closed through Dark and Classic;
# opened after Dark, the Report view goes to its overlay (register 755).
fc_add_gui_test(GuiClosedPanelsStayClosed_tests_run
                closed-panels-stay-closed.py
                --timeout 180)

# 430: two quick clicks of one command are two undo steps -- TechDraw's
# cosmetic commands, Lock/Unlock, Align, Extend/Shorten; Spreadsheet's styles,
# alignments, merge and split; Sketcher's Extend -- and one property typed twice
# still folds into one
fc_add_gui_test(GuiUndoDiscreteSteps_tests_run undo-discrete-steps.py --timeout 600)

# register 928: Extend edge constrains no edge to itself; another line's
# extension and end are still found
fc_add_gui_test(GuiSketcherExtendOwnEdge_tests_run
                sketcher-extend-own-edge.py
                --timeout 180)

# Insert Active View with No Background, checked at first: the picture saved
# and the view drawn clear around the model, not black; Solid Background its
# colour; the 3D view's saveImage with a Transparent background clear too (590)
fc_add_gui_test(GuiTdActiveViewClearBackground_tests_run
                td-active-view-clear-background.py
                --timeout 300)

# The Projection Group panel's Primary direction field holds its text at the
# panel's least width, on the Light theme's profile that clipped it (register
# 583)
fc_add_gui_test(GuiTdProjGroupPrimaryFieldFits_tests_run
                td-projgroup-primary-field-fits.py --timeout 200)
set_property(TEST GuiTdProjGroupPrimaryFieldFits_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/td-projgroup-primary-field-fits.user.cfg")

# Project Shape's result is drawn in lines that stand out against the 3D
# view's background, Dark and Light; a colour the user sets is kept
# (register 598)
fc_add_gui_test(GuiTdProjectShapeLineContrast_tests_run
                td-project-shape-line-contrast.py --timeout 300)

# 548: Hole/Shaft Fit writes the fit after the size with a space ("16 c11"), as
# upstream 26.3; a document stored before keeps its text
fc_add_gui_test(GuiTdHoleShaftFitSpacing_tests_run td-hole-shaft-fit-spacing.py --timeout 180)

# 524: Hole/Shaft Fit's OK is one undo step named for the command; Cancel none
fc_add_gui_test(GuiTdHoleShaftFitUndoStep_tests_run td-hole-shaft-fit-undo-step.py --timeout 180)

# 597: a weld symbol made with the welding panel is named WeldSymbol, as upstream;
# a document's weld named before (SectionView) keeps its name
fc_add_gui_test(GuiTdWeldSymbolName_tests_run td-weld-symbol-name.py --timeout 180)

# 521: the weld symbol's chooser applies the symbol selected when OK is pressed;
# Cancel, or OK with nothing selected, keeps the symbol there was
fc_add_gui_test(GuiTdWeldSymbolChooserOk_tests_run td-weld-symbol-chooser-ok.py --timeout 240)

# A stack order set through the property changes what is drawn on top, the
# page renderer on and off (register 613)
fc_add_gui_test(GuiTdStackOrderDrawn_tests_run td-stack-order-drawn.py
                --timeout 200)

# Every TechDraw group's entries read as the commands' own menu texts, tool
# tips and status tips (registers 610, 615)
fc_add_gui_test(GuiTdStackGroupMenuTexts_tests_run td-stack-group-menu-texts.py
                --timeout 120)
# 565: a preference pack whose post.FCMacro fails leaves the settings as they
# were, through held and new groups, and what is written after is saved
fc_add_gui_test(GuiPrefPackPostMacroReverts_tests_run pref-pack-post-macro-reverts.py --timeout 180)
# Customize Format's preview is the dimension's text as the page draws it:
# the default spec's number (%w), a prefix, a long text read whole, %s and
# %n shown as typed (register 620)
fc_add_gui_test(GuiTdCustomizeFormatPreview_tests_run
                td-customize-format-preview.py
                --timeout 300)

# getDrawnText(): a dimension's text as the page draws it, after Increase
# Decimal and with a spec passed in; getText() stays upstream's (register 626)
fc_add_gui_test(GuiTdDimensionDrawnText_tests_run
                td-dimension-drawn-text.py
                --timeout 300)
# Cosmetic points where the picks say, on a view where y matters: the
# intersection vertex of the top and left edges at their corner, not mirrored
# in y; the midpoint and bolt circle commands as controls (register 623)
fc_add_gui_test(GuiTdCosmeticPointsWherePicked_tests_run
                td-cosmetic-points-where-picked.py
                --timeout 300)
# Add Offset Vertex is one named undo step: OK makes "Add offset vertex",
# Undo takes the vertex back, Cancel makes nothing (register 624)
fc_add_gui_test(GuiTdOffsetVertexUndo_tests_run
                td-offset-vertex-undo.py
                --timeout 300)
# CosmeticEdge.Start and .End in Python are the drawn edge's ends: lines
# made by Python and by Cosmetic Line Parallel / Perpendicular, an arc's and a
# circle's on the curve (they read the centre); on a turned view, before its
# Rotation (register 625)
fc_add_gui_test(GuiTdCosmeticEdgeStartEnd_tests_run
                td-cosmetic-edge-start-end.py
                --timeout 300)
# Align Vertices Horizontally and Vertically take two hole centres' marks:
# the view turns so they are level, then one above the other, no box; two
# corners the control (register 628)
fc_add_gui_test(GuiTdAlignCentreMarks_tests_run
                td-align-centre-marks.py
                --timeout 300)
# The page renderer's box on TechDraw > Advanced, next to Round Line Widths:
# ticked, PageRendererVg is on and the open page is drawn by the renderer at
# once; unticked, Qt draws it again; Composite and Verify have none (629)
fc_add_gui_test(GuiTdPageRendererPref_tests_run
                td-page-renderer-pref.py
                --timeout 300)
# The page renderer draws only what a zoomed-in frame shows: an item whose
# box misses the frame is neither recorded nor submitted, the picture the
# same pixel for pixel as with everything submitted -- at fit, zoomed into
# a corner, across the middle and on the title block (register 761 (c))
fc_add_gui_test(GuiTdPageVgCullsToViewport_tests_run
                td-page-vg-culls-to-viewport.py
                --timeout 400)
# A spreadsheet view is drawn by its own QGIViewSpreadsheet, not by the
# symbol item its base class's branch gave it first (register 611)
fc_add_gui_test(GuiTdSpreadsheetViewItem_tests_run
                td-spreadsheet-view-item.py
                --timeout 180)
# A detail's letter stands clear of its circle, all round: a gap of a third
# of its height in every direction it is turned to; a dragged letter keeps
# its place (register 621)
fc_add_gui_test(GuiTdDetailLetterGap_tests_run
                td-detail-letter-gap.py
                --timeout 300)
# A TechDraw extension command refusing its selection: "Incorrect Selection"
# and a line naming it and what to select; no step left open, the next
# change undoes under its own name (register 627)
fc_add_gui_test(GuiTdExtensionRefusalLeavesNoStep_tests_run
                td-extension-refusal-leaves-no-step.py
                --timeout 300)

# A TechDraw extension command given the wrong selection says so -- Extend,
# Shorten and Change Line Attributes on a part's own edge, the thread and
# centre line commands on the wrong lines -- where it did nothing and said
# nothing (register 619)
fc_add_gui_test(GuiTdExtensionWrongSelectionSaysSo_tests_run
                td-extension-wrong-selection-says-so.py
                --timeout 300)
# register 617: an undo or a redo of Extend Line or Shorten Line draws the line it puts back --
# in the view's geometry and on the page -- a recompute after it too
fc_add_gui_test(GuiTdCosmeticEditUndoRedraws_tests_run td-cosmetic-edit-undo-redraws.py --timeout 300)
# register 618: Circle Centerlines are drawn in the centre line style, a new cosmetic line
# starts dashed, Select Line Attributes opens on that line, and the stale
# Decorations/CenterLineStyle a user.cfg stores is dropped (GT_SEED_CFG)
fc_add_gui_test(GuiTdCentreLineStyleDefault_tests_run
                td-centre-line-style-default.py
                --timeout 180)
set_property(TEST GuiTdCentreLineStyleDefault_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SEED_CFG=${CMAKE_CURRENT_SOURCE_DIR}/td-centre-line-style-default.user.cfg")
# register 946: a centre line's dashes laid out from its middle, by Qt and by the renderer --
# a small hole's cross plain and whole, a mark through each hole on the bolt circle -- and the
# centre line style, or the one chosen, for new bolt circles and a script's centre lines
fc_add_gui_test(GuiTdCentreLinesFromTheMiddle_tests_run td-centre-lines-from-the-middle.py
                --timeout 300)
# register 618: every tool that adds a line starts with a dashed one, threads too, and takes
# the style chosen in Select Line Attributes; lines already in a drawing keep theirs
fc_add_gui_test(GuiTdToolLinesStartDashed_tests_run td-tool-lines-start-dashed.py
                --timeout 300)
# register 859: a line a script asks for in a style is drawn in it -- the six cosmetic makers,
# a Format set on a cosmetic edge or a centre line, formatGeometricEdge again -- or by a line
# number given; older files' lines look as before
fc_add_gui_test(GuiTdCosmeticStyleDrawn_tests_run td-cosmetic-style-drawn.py --timeout 300)
# the Panels menu lists every panel, two with the same title included -- a second, empty
# "Transaction log" dock had taken the real one's entry
fc_add_gui_test(GuiPanelsMenuSameTitle_tests_run panels-menu-same-title.py --timeout 120)
# The transaction panel's list scales with the history: a model over the
# store, 1,000 and 20,000 transactions -- memory, reload time, rows read,
# commits under a filter, the scan's hold on the GUI, a branch switched
# (register 343).
fc_add_gui_test(GuiTxnListScales_tests_run txn-list-scales.py
                --timeout 600)
# A hidden panel reads nothing of a document's history as it is opened, and all
# of it as it is shown (register 840).
fc_add_gui_test(GuiTxnPanelHiddenReadsNothing_tests_run txn-panel-hidden-reads-nothing.py
                --timeout 180)

# A save of the document's own file through App clears the modified mark;
# saveCopy, a log snapshot and an auto-save leave it (520)
fc_add_gui_test(GuiAppSaveClearsModified_tests_run
                app-save-clears-modified.py
                --timeout 300)

# register 1291: File > Save a Copy leaves the document's mark, undo list and
# history as they were, and closing it asks nothing
fc_add_gui_test(GuiSaveCopyLeavesDocument_tests_run
                save-copy-leaves-document.py
                --timeout 200)

# register 1100: a file opened by another path to it is the document that has
# it, with no question then or at a save; a second document of it, made by a
# script, does not save over the first
fc_add_gui_test(GuiOneFileOneDocument_tests_run one-file-one-document.py --timeout 180)

# register 933: a save the disk has no room for says so in a dialog, leaves the
# file as it was and the document open and modified
fc_add_gui_test(GuiSaveThatFailsSaysSo_tests_run
                save-that-fails-says-so.py
                --timeout 200)

# register 1345: a .TStd or .FCStd typed in Save As, or a file picked in its
# list, switches the format chosen there; a format clicked renames
fc_add_gui_test(GuiSaveAsTypedEnding_tests_run save-as-typed-ending.py --timeout 180)

# register 1345: a copy is written in the format its name says, asks what Save
# As asks where that format cannot hold the document, and changes nothing of it
fc_add_gui_test(GuiSaveCopyTypedEnding_tests_run save-copy-typed-ending.py --timeout 240)

# register 959: a document opened with no room for temporary files says what it
# could not read whole, by its object's label, and keeps it
if(BUILD_FEM)
    fc_add_gui_test(GuiOpenWithoutRoomSaysSo_tests_run
                    open-without-room-says-so.py
                    --timeout 200)
endif()

# register 658: a click on a section line's arrow flips the section (one step), a drag on
# it does not; the line's menu has the flip; the arrow is lit alone with a hint in the
# status bar; the panel's compass follows; simple and complex sections
fc_add_gui_test(GuiTdSectionArrowFlip_tests_run td-section-arrow-flip.py --timeout 300)

# A tool bar's drop-down says each entry's shortcut, on macOS too; a context menu with the
# same entry keeps the platform's way (register 650)
fc_add_gui_test(GuiToolbarDropdownShortcuts_tests_run toolbar-dropdown-shortcuts.py
                --timeout 120)

# A macro's focusChanged slot asking Gui.activeView() while a document closes
# makes no 3D view of the closing document, and the window then closes with
# the slot still connected without a crash (register 662)
fc_add_gui_test(GuiActiveViewFromFocusSlotAtClose_tests_run
                active-view-from-focus-slot-at-close.py --timeout 120)

# 578: a page's template text is drawn at the size the template asks for (not about 76%),
# on screen and in PDF; zooming in never overflows FreeType; the editable fields still open
fc_add_gui_test(GuiTdTemplateTextTrueSize_tests_run td-template-text-true-size.py --timeout 240)

# Add Cosmetic Vertex is a point mode on the page: no task panel, no view to
# select first; a click adds a point to the view under it, snapped to the
# highlighted vertex, centre mark or edge, Alt for exactly at the click; the
# view under the pointer shows its dots meanwhile, the same items; Esc, a
# right click, the command again or another command ends it (427)
fc_add_gui_test(GuiTdCosmeticPointMode_tests_run
                td-cosmetic-point-mode.py
                --timeout 300)

# Add Cosmetic Vertex with the 3D view active and one page shown in a cell of
# the split view, another in a tab behind: that page's view made the active
# one, the point mode on, no page asked; two shown or none, the page chooser
# as before (463)
fc_add_gui_test(GuiTdCosmeticVertexOnePageShown_tests_run
                td-cosmetic-vertex-one-page-shown.py
                --timeout 300)

# On a TechDraw page the pointer highlights and picks a point, then an edge,
# a leader line or arrow, a label, a face; the nearest of a kind. Off (the
# preference PickByKind), the item drawn on top, as before; a label over an
# edge is grabbed beside it; a drag keeps its item (442)
fc_add_gui_test(GuiTdPickByKind_tests_run
                td-pick-by-kind.py
                --timeout 300)

# register 683: a view's frame line takes a click on it at any zoom, and an
# edge's pick band decides only the near misses: at a forced small scale, the
# frame line inside the edge's band selects and drags the view
fc_add_gui_test(GuiTdFrameLineOverEdgeBand_tests_run td-frame-line-over-edge-band.py
                --timeout 180)

# register 1279: a detail's reference letter under the pointer is what the hover
# and the press take, not a dimension's line that only passes within its band;
# on that line's own ink, and on the circle's, all stays as it was
fc_add_gui_test(GuiTdDetailLetterUnderBand_tests_run td-detail-letter-under-band.py
                --timeout 180)

# register 1410: a view's label under the pointer lights the view and takes the
# press for it at any zoom, not its own bottom edge or a dimension's line that
# only passes within its band; an edge's own ink under the label stays the edge's
fc_add_gui_test(GuiTdViewLabelUnderBand_tests_run td-view-label-under-band.py
                --timeout 300)

# register 677: a vertex wins where its pick band overlaps the edge the pointer
# is on, at any zoom -- at a forced small scale, 3 px from a corner along its
# edge, the vertex is preselected and picked; the edge's middle is the edge
fc_add_gui_test(GuiTdVertexBandOverEdge_tests_run td-vertex-band-over-edge.py
                --timeout 180)

# register 694: a press on a dimension's text lying across an edge, at a forced
# small zoom, along the tutorial's path (the view dragged by its frame line,
# the dimensions made by their commands) -- decided where it is, however the
# pointer came there (from an empty corner, or in one move from another
# dimension's text just dragged), and the text where it and the edge are both
# under the pointer; the edge clear of the text is the edge
fc_add_gui_test(GuiTdLabelOverEdgePress_tests_run td-label-over-edge-press.py
                --timeout 180)

# A section line dragged, the page's frames hidden: its base view shows its
# dots meanwhile, the same items; the drag snaps the line across onto the
# highlighted vertex or edge, Alt for a free move; Esc puts it back (428)
fc_add_gui_test(GuiTdSectionLineDragSnaps_tests_run
                td-section-line-drag-snaps.py
                --timeout 300)

# TechDraw's panels take Escape as PartDesign's do: the dimension's edit and
# the 2-point Cosmetic Line panel, in the panel and on the page -- a plain
# Escape keeps the panel and the status bar says what ends it, Shift+Esc ends
# it keeping the change; "Escape ends the edit" ticked, Escape cancels in the
# panel and ends keeping the change on the page (465)
fc_add_gui_test(GuiTdPanelsEscLikePd_tests_run
                td-panels-esc-like-pd.py
                --timeout 400)

# The page's frames hidden, a view shows its vertex dots and centre marks
# while the pointer is in its region -- not its frame or label -- on Qt's
# page and the page renderer's; a selected view keeps them (469)
fc_add_gui_test(GuiTdViewDotsUnderPointer_tests_run
                td-view-dots-under-pointer.py
                --timeout 300)

# register 602: on a TechDraw page an edge, a vertex or a centre mark is picked within a
# radius in screen pixels at any zoom, Qt and the page renderer
fc_add_gui_test(GuiTdPickRadiusPixels_tests_run td-pick-radius-pixels.py --timeout 300)

# register 961: a picture, a symbol and a text on a TechDraw page are picked where they are
# drawn at any zoom, with the frames hidden; and the same on a high resolution screen
fc_add_gui_test(GuiTdPickContentAnyZoom_tests_run td-pick-content-any-zoom.py --timeout 420)
fc_add_gui_test(GuiTdPickContentAnyZoomHiDpi_tests_run td-pick-content-any-zoom.py --timeout 420)
set_property(TEST GuiTdPickContentAnyZoomHiDpi_tests_run APPEND PROPERTY
             ENVIRONMENT "QT_SCALE_FACTOR=2;GT_RATIO=2")

# register 602, the follow-up: every line item on a TechDraw page -- a leader's line, an arrow
# head, dimension, balloon and section lines, a detail's circle -- is picked within the same
# radius in screen pixels as an edge, at any zoom
fc_add_gui_test(GuiTdPickRadiusLineItems_tests_run td-pick-radius-line-items.py --timeout 300)

# A double-click on a page item opens its edit panel, and hover names what
# the double-click edits: one row per changed line of the register 608 audit
# table (GT_608_ROW)
fc_add_gui_test(GuiTdDblClickProjGroup_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickProjGroup_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=02")
fc_add_gui_test(GuiTdDblClickSectionView_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickSectionView_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=03")
fc_add_gui_test(GuiTdDblClickComplexSection_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickComplexSection_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=04")
fc_add_gui_test(GuiTdDblClickDetailView_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickDetailView_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=05")
fc_add_gui_test(GuiTdDblClickSectionLine_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickSectionLine_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=07")
fc_add_gui_test(GuiTdDblClickSectionArrows_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickSectionArrows_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=08")
fc_add_gui_test(GuiTdDblClickSectionLetters_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickSectionLetters_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=09")
fc_add_gui_test(GuiTdDblClickChangeMarks_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickChangeMarks_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=10")
fc_add_gui_test(GuiTdDblClickHighlight_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickHighlight_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=11")
fc_add_gui_test(GuiTdDblClickHighlightLetter_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickHighlightLetter_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=12")
fc_add_gui_test(GuiTdDblClickBalloonLine_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickBalloonLine_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=14")
fc_add_gui_test(GuiTdDblClickLeaderLine_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickLeaderLine_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=15")
fc_add_gui_test(GuiTdDblClickWeldTile_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickWeldTile_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=16")
fc_add_gui_test(GuiTdDblClickHatchedFace_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickHatchedFace_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=24")
fc_add_gui_test(GuiTdDblClickTemplateField_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickTemplateField_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=27")
fc_add_gui_test(GuiTdDblClickEdgePanelMakesWay_tests_run
                td-page-double-click-edits.py
                --timeout 300)
set_property(TEST GuiTdDblClickEdgePanelMakesWay_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_608_ROW=b")

# The Area dimension in the page: the command on a face, one step, undone and
# redone; two faces take the first; an edge makes none; the label's drag and
# the leader end's drag aborted by Esc or another button, released as one
# step, undone; the end kept on the face (register 542)
fc_add_gui_test(GuiTdAreaDimension_tests_run
                td-area-dimension.py
                --timeout 300)

# A moved section line undone and redone: the section's shapes, its drawing and the
# dimension's missing mark come back with the line, nothing is cut again, and the step
# after it can be redone; the dimension takes no guess by itself (register 927)
fc_add_gui_test(GuiTdSectionUndoRedo_tests_run
                td-section-undo-redo.py
                --timeout 400)
# and with its recomputes made by a worker process
fc_add_gui_test(GuiTdSectionUndoRedoWorker_tests_run
                td-section-undo-redo.py
                --timeout 600)
set_property(TEST GuiTdSectionUndoRedoWorker_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_TD_WORKER=1")

# A dimension whose edge a moved section line takes away is marked missing, whether this
# program, a worker or a program that has just opened the file makes the section (971)
fc_add_gui_test(GuiTdDimensionMovedSection_tests_run
                td-dimension-moved-section.py
                --timeout 300)
# An undo back to a section that had nothing drawn, its plane beside the part, shows
# nothing at once, not the drawing of the state it left (register 927)
fc_add_gui_test(GuiTdSectionNothingDrawn_tests_run
                td-section-nothing-drawn.py
                --timeout 240)
# A recompute inside a step of the user's -- a command's set, recompute, commit; the tree's
# "Recompute object" -- is undone to waiting where the file's recompute was put off, and
# the redo goes (register 1027)
fc_add_gui_test(GuiUndoRecomputeInAStepWaits_tests_run
                undo-recompute-in-a-step-waits.py
                --timeout 600)

# The smart Dimension tool: picks by click, the preview following the mouse
# and switching X / Y / aligned, a click on paper placing it as one step,
# M cycling, Esc and its menu's Exit ending it with nothing left open, a
# face giving an area, a preselection taken (register 541)
fc_add_gui_test(GuiTdSmartDimension_tests_run
                td-smart-dimension.py
                --timeout 300)

# The smart Dimension tool belongs to the page in front: another page
# brought forward ends it, and that page's tool takes its picks; a document
# closed under it leaves nothing that drops a new document's picks or
# crashes (register 577)
fc_add_gui_test(GuiTdDimensionToolPageSwitch_tests_run
                td-dimension-tool-page-switch.py
                --timeout 300)

# A dimension lit under the pointer when Insert Dimension starts is unlit,
# and stays unlit after the pointer leaves and the tool ends (register 587)
fc_add_gui_test(GuiTdDimensionUnlitWhenToolStarts_tests_run
                td-dimension-unlit-when-tool-starts.py
                --timeout 300)

# A page's window, widget and scene destroyed with its document, in a tab
# and in a split view's cell; nothing of it reacts after (register 579)
fc_add_gui_test(GuiTdPageClosedWithDocument_tests_run
                td-page-closed-with-document.py
                --timeout 300)

# TechDraw's Dimensions preferences: the Dimension tool's toolbar choice and
# its circle choice shown from their settings, Both and Auto by default, and
# written back on OK (register 541)
fc_add_gui_test(GuiTdDimensioningToolsPrefs_tests_run
                td-dimensioning-tools-prefs.py
                --timeout 300)

# The dimension tools in one toolbar button by default, Insert Dimension its
# face until another is picked from its list; the preferences give separate
# buttons (register 596)
fc_add_gui_test(GuiTdDimensionToolsGroup_tests_run
                td-dimension-tools-group.py
                --timeout 300)

# What the smart Dimension tool makes of each pick, one row per line of the
# register 604 audit table (GT_SMART_ROW): every combination the separate
# dimension tools take, M giving the others, a status message where the
# picks make nothing
fc_add_gui_test(GuiTdSmartDimPickLine_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickLine_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=05")
fc_add_gui_test(GuiTdSmartDimPickParallelLines_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickParallelLines_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=06")
fc_add_gui_test(GuiTdSmartDimPickVertexLine_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickVertexLine_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=08")
fc_add_gui_test(GuiTdSmartDimPickVertexCircle_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickVertexCircle_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=09")
fc_add_gui_test(GuiTdSmartDimPickLineCircle_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickLineCircle_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=10")
fc_add_gui_test(GuiTdSmartDimPickTwoCurves_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickTwoCurves_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=11")
fc_add_gui_test(GuiTdSmartDimPickCircleEllipse_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickCircleEllipse_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=12")
fc_add_gui_test(GuiTdSmartDimPickCircle_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickCircle_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=13")
fc_add_gui_test(GuiTdSmartDimPickSplineCircle_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickSplineCircle_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=14")
fc_add_gui_test(GuiTdSmartDimPickSpline_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickSpline_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=15")
fc_add_gui_test(GuiTdSmartDimPickEdgeSpline_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickEdgeSpline_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=16")
fc_add_gui_test(GuiTdSmartDimPickVertexSpline_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickVertexSpline_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=17")
fc_add_gui_test(GuiTdSmartDimPickThreeEdges_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickThreeEdges_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=18")
fc_add_gui_test(GuiTdSmartDimPickVertexTwoEdges_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickVertexTwoEdges_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=19")
fc_add_gui_test(GuiTdSmartDimPickFaceAndMore_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickFaceAndMore_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=21")
fc_add_gui_test(GuiTdSmartDimPickRefused_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickRefused_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=g")
fc_add_gui_test(GuiTdSmartDimPickModelGeometry_tests_run
                td-smart-dimension-picks.py
                --timeout 300)
set_property(TEST GuiTdSmartDimPickModelGeometry_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_SMART_ROW=22")

# A drag with mouse buttons held navigates the page while a page tool runs:
# the tool stays with its picks; a plain right click opens its menu (603, 924)
fc_add_gui_test(GuiTdPageToolDragNavigates_tests_run
                td-page-tool-drag-navigates.py
                --timeout 300)

# An area dimension's text keeps the gap from its leader the other
# dimensions keep, whichever way its label turns (register 589)
fc_add_gui_test(GuiTdAreaTextOffItsLeader_tests_run
                td-area-text-off-its-leader.py
                --timeout 300)

# A welding symbol is drawn at the end of its leader, made by Add Welding Information
# or by a script that sets its Leader after adding it to the page; and the Symbol
# Chooser lists each symbol once (registers 841, 842). Drawn by Qt, and with the 3D
# renderer.
fc_add_gui_test(GuiTdWeldSymbolAtLeader_tests_run
                td-weld-symbol-at-leader.py
                --timeout 240)
fc_add_gui_test(GuiTdWeldSymbolAtLeaderRenderer_tests_run
                td-weld-symbol-at-leader.py
                --timeout 240)
set_property(TEST GuiTdWeldSymbolAtLeaderRenderer_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_PAGE_RENDERER=1")
# The Welding Symbol panel reads in every look: its buttons show their whole
# text, and the weld symbols are drawn in the widget's text colour -- black
# lines on the dark look's dark grey before (registers 848, 849)
fc_add_gui_test(GuiTdWeldPanelLookClassic_tests_run td-weld-panel-look.py --timeout 240)
set_property(TEST GuiTdWeldPanelLookClassic_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_THEME=Classic")
fc_add_gui_test(GuiTdWeldPanelLookLight_tests_run td-weld-panel-look.py --timeout 240)
set_property(TEST GuiTdWeldPanelLookLight_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_THEME=Light")
fc_add_gui_test(GuiTdWeldPanelLookDark_tests_run td-weld-panel-look.py --timeout 240)
set_property(TEST GuiTdWeldPanelLookDark_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_THEME=Dark")

# An area dimension's leader, with no point chosen, ends a little inside the
# face on the label's side: round a hole at the face's middle it no longer
# runs across the hole (register 591)
fc_add_gui_test(GuiTdAreaLeaderLabelSide_tests_run
                td-area-leader-label-side.py
                --timeout 300)

# An item the pick order switches off under the pointer is told the pointer
# left it, however it came to be hovered -- a dimension hovered by Qt's replay
# after a redraw stayed lit with nothing under the pointer (stage 12f)
fc_add_gui_test(GuiTdSteerLeavesWhatItSwitchesOff_tests_run
                td-steer-leaves-what-it-switches-off.py
                --timeout 300)

# Change Appearance of Lines: a list of all the view's edges, hover shows,
# a page click checks, one undo step, kept across a recompute (485, 393)
fc_add_gui_test(GuiTdDecorateLineList_tests_run
                td-decorate-line-list.py
                --timeout 600)

# Change Appearance of Lines: the list stretches with the panel, and a hidden
# edge's Style is the hidden line style it is drawn in (568)
fc_add_gui_test(GuiTdDecorateLineListColumns_tests_run td-decorate-line-list-columns.py
                --timeout 240)

# Change Appearance of Lines is its list: each cell of a row its own editor,
# an edit on a selected row made on every selected row; the filter, the
# eyes and Show all, one undo step on OK, every column whole at the panel's
# least width (594, the user's design)
fc_add_gui_test(GuiTdDecorateLineListOnly_tests_run
                td-decorate-line-list-only.py
                --timeout 300)

# A line style that draws nothing (ASME's "Other plane", "noline") is offered in no list of
# styles, whose rows stay the lines' numbers; what has it keeps it and shows it (869)
fc_add_gui_test(GuiTdNoUndrawnLineStyles_tests_run td-no-undrawn-line-styles.py --timeout 300)

# A right click on an item of a page opens its menu: decimals, arrows, lock, line style,
# hide and unhide, delete, each one step; the menu key, a finger held, a page whose window
# is not the active one (375). With Qt's page and with the 3D renderer's
fc_add_gui_test(GuiTdPageItemMenu_tests_run td-page-item-menu.py --timeout 400)
fc_add_gui_test(GuiTdPageItemMenuRenderer_tests_run td-page-item-menu.py --timeout 400)
set_property(TEST GuiTdPageItemMenuRenderer_tests_run APPEND PROPERTY ENVIRONMENT "GT_RENDERER=1")
# ... which begins with Insert Dimension where edges or vertices are picked, and
# keeps the picks (956)
fc_add_gui_test(GuiTdItemMenuDimension_tests_run td-page-item-menu-dimension.py --timeout 420)
fc_add_gui_test(GuiTdItemMenuDimensionRenderer_tests_run td-page-item-menu-dimension.py --timeout 420)
set_property(TEST GuiTdItemMenuDimensionRenderer_tests_run APPEND PROPERTY ENVIRONMENT "GT_RENDERER=1")
# A finger held on something selected keeps the whole selection for the menu; a tap selects (969).
fc_add_gui_test(GuiTdFingerHeldKeepsSelection_tests_run td-finger-held-keeps-selection.py --timeout 180)

# A page tool's right-click menu: all the smart Dimension tool can do without a keyboard --
# each dimension by name, next, place, take back a pick, clear, exit; the menu key, a finger
# held, a page whose window is not the active one (924). With Qt's page and the 3D renderer's
fc_add_gui_test(GuiTdToolMenu_tests_run td-tool-menu.py --timeout 300)
fc_add_gui_test(GuiTdToolMenuRenderer_tests_run td-tool-menu.py --timeout 300)
set_property(TEST GuiTdToolMenuRenderer_tests_run APPEND PROPERTY ENVIRONMENT "GT_RENDERER=1")

# Change Appearance of Lines: a selected line's style sample, and a hidden line's name, read
# in every look -- white on Windows 11's nearly white selection before (863)
fc_add_gui_test(GuiTdLineListSelectedReadsClassic_tests_run td-line-list-selected-reads.py
                --timeout 240)
set_property(TEST GuiTdLineListSelectedReadsClassic_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_THEME=Classic")
fc_add_gui_test(GuiTdLineListSelectedReadsLight_tests_run td-line-list-selected-reads.py
                --timeout 240)
set_property(TEST GuiTdLineListSelectedReadsLight_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_THEME=Light")
fc_add_gui_test(GuiTdLineListSelectedReadsDark_tests_run td-line-list-selected-reads.py
                --timeout 240)
set_property(TEST GuiTdLineListSelectedReadsDark_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_THEME=Dark")

# A task panel's title whole in every look, its g, p and y too (976)
fc_add_gui_test(GuiTaskTitleDescendersClassic_tests_run task-title-descenders.py --timeout 200)
set_property(TEST GuiTaskTitleDescendersClassic_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_THEME=Classic")
fc_add_gui_test(GuiTaskTitleDescendersLight_tests_run task-title-descenders.py --timeout 200)
set_property(TEST GuiTaskTitleDescendersLight_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_THEME=Light")
fc_add_gui_test(GuiTaskTitleDescendersDark_tests_run task-title-descenders.py --timeout 200)
set_property(TEST GuiTaskTitleDescendersDark_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_THEME=Dark")

# A corner handle or a border closes a whole row or column: a neighbour's
# past its minimum, a view's own dragged across it, and from the border's
# menu (register 439)
fc_add_gui_test(GuiViewCloseWholeRowOrColumn_tests_run
                view-close-whole-row-or-column.py
                --timeout 400)

# A corner handle's outward drag acts on the neighbour across its border only:
# past a neighbouring column it closes that column, and never carves a new view
# from the view after it (443)
fc_add_gui_test(GuiViewDragStaysWithNeighbour_tests_run
                view-drag-stays-with-neighbour.py
                --timeout 400)

# register 655: every version the user did not ask for is marked, and each says what took it
# -- "Saved by you", or "Auto saved:" and why
fc_add_gui_test(GuiTxnVersionCauses_tests_run txn-version-causes.py --timeout 240)

# register 1280: a file a view's own property holds is in an older version of a reopened
# file, whatever else in the log has its bytes
fc_add_gui_test(GuiTxnVersionViewFile_tests_run txn-version-view-file.py --timeout 240)

# register 1282: a restore that could not take everything back names what kept what it had
fc_add_gui_test(GuiTxnRestoreNamesWhatStayed_tests_run txn-restore-names-what-stayed.py
                --timeout 300)

# A weight typed into Change Appearance of Lines' Weight cell is the weight: the
# live update no longer writes the open editor's text anew after each key, and
# the editor stays open on its row (register 670)
fc_add_gui_test(GuiTdLineListWeightTyped_tests_run td-line-list-weight-typed.py
                --timeout 150)

# A section line dragged after Insert Section View's OK is one undo step, and
# Undo puts it back (register 668)
fc_add_gui_test(GuiTdSectionLineDragUndo_tests_run td-section-line-drag-undo.py
                --timeout 150)
# A section line's end mark dragged aside turns the cut by the angle dragged,
# after a cancelled drag and with the line selected (register 669)
fc_add_gui_test(GuiTdSectionMarkTurnsCut_tests_run td-section-mark-turns-cut.py
                --timeout 150)

# A view dragged after another view's drag was aborted with Esc moves as far
# as it is dragged, not from the scene's origin (register 674)
fc_add_gui_test(GuiTdViewDragAfterAbort_tests_run td-view-drag-after-abort.py
                --timeout 150)

# register 656: Update Template Fields and Insert Dimension take the page as every page command
# does -- the one picked, the only one, the one in front, else they wait for one
fc_add_gui_test(GuiTdFillTemplateFieldsOnePage_tests_run td-fill-template-fields-one-page.py
                --timeout 240)

# After OK in the Detail View panel no step of its stays open: a drag of the
# new detail is a step of its own, and Undo takes only that (register 676)
fc_add_gui_test(GuiTdDetailOkClosesStep_tests_run td-detail-ok-closes-step.py
                --timeout 150)

# A section line dragged while another panel's edit is open makes its own
# "Move section line" step, which that panel's Cancel leaves and Undo takes
# back (register 675)
fc_add_gui_test(GuiTdSectionLineDragInEdit_tests_run td-section-line-drag-in-edit.py
                --timeout 150)

# An animated effect starts animating by itself once its shader has compiled,
# and stops when it is taken away (register 673)
fc_add_gui_test(GuiEffectAnimatesOnceCompiled_tests_run effect-animates-once-compiled.py
                --timeout 150)

# A stateful particle emitter keeps its view drawing while it runs, with nothing
# else animating; frozen, it goes quiet at its warm-up (register 664)
fc_add_gui_test(GuiParticleEmitterKeepsAnimating_tests_run particle-emitter-keeps-animating.py
                --timeout 180)

# A hatch whose face reference is in error never fills the face that has its
# old number now: its last good region in the error colour, its reason a tool
# tip; Reattach repairs it (register 681)
fc_add_gui_test(GuiTdHatchErrorLastRegion_tests_run td-hatch-error-last-region.py
                --timeout 180)

# A TechDraw page draws and prints a line at the width asked for, not cut to
# a whole tenth of a millimetre (register 701)
fc_add_gui_test(GuiTdExactLineWidths_tests_run td-exact-line-widths.py
                --timeout 150)
# register 672: a plain object bound to a particle effect (rendereffects.activate) is drawn
# once and emits once -- its emitter seed sat ahead of the display-mode switch, so the
# target's hidden root occurrence emitted beside the binding's instance -- and a link to
# it emits at the link's own placement
fc_add_gui_test(GuiShaderBindingEmitsOnce_tests_run shader-binding-emits-once.py --timeout 150)

# Align Vertices/Edge turns a view the least way, whatever the pick order:
# two vertices and an edge, level and upright, from turns of +-20 and +-70
# deg (register 699)
fc_add_gui_test(GuiTdAlignTurnsLeast_tests_run td-align-turns-least.py
                --timeout 300)

# A concave fill past +/-32767 device pixels is drawn with no "Painter path
# exceeds" warning at zoom 20, on the default page route and with
# PageRendererVgComposite on (register 666: the zero-copy route's QOpenGLWidget
# had no stencil buffer). Only a Linux GL session takes the zero-copy route.
fc_add_gui_test(GuiTdPageConcaveFillPastGlLimit_tests_run
                td-page-concave-fill-past-gl-limit.py --timeout 150)

# FEM's material panels open, and a material picked in one is the one made:
# the Python wrapper of the material list kept the widget's address where a
# Base::BaseClass one is read, and the panels crashed (register 763)
fc_add_gui_test(GuiFemMaterialPanelsOpen_tests_run fem-material-panels-open.py
                --timeout 240)

# A FEM constraint whose face is gone from the model is in error, and its panel
# opens and closes as ever: a transform on a hole that was moved out of the part
# crashed FreeCAD (register 1375)
fc_add_gui_test(GuiFemConstraintFaceGone_tests_run fem-constraint-face-gone.py
                --timeout 400)

# A FEM warp filter moves the model by its factor times the displacement,
# whichever solver made the result: the CalculiX solver's pipeline is in mm,
# a result object's was written in metres, and the filter assumed metres
# (register 764)
fc_add_gui_test(GuiFemWarpTrueScale_tests_run fem-warp-true-scale.py
                --timeout 300)

# A CalculiX result shown after Run solver is not drawn under the FEM mesh:
# the analysis's meshes are hidden as the result comes in (register 765)
fc_add_gui_test(GuiFemResultHidesMesh_tests_run fem-result-hides-mesh.py
                --timeout 300)

# FEM's Run Solver with a program that is not there, that ends badly or that
# is still running as the document closes: no wait cursor is left, and the
# user is told which program and where to set its path (register 878). Needs
# no solver installed: small scripts stand in for one.
fc_add_gui_test(GuiFemRunSolverNotStarted_tests_run fem-run-solver-not-started.py
                --timeout 300)

# A colour bar stays in sight beside a panel laid over its view: slid left of
# the FEM result's panel in the overlay on the right, back at the edge when it
# closes (register 768). It is laid out at the view's right edge under the
# renderer too, follows a resize, and ends above a panel along the view's
# bottom (register 827): once under the platform's renderer, once with Coin
# alone, which lays it out as it draws.
fc_add_gui_test(GuiColorBarClearOfOverlays_tests_run colorbar-clear-of-overlays.py
                --timeout 240)
fc_add_gui_test(GuiColorBarClearOfOverlaysLegacy_tests_run colorbar-clear-of-overlays.py
                --timeout 240)
# APPEND: fc_add_gui_test's FC_BUILD, GT_LOCK_WAIT and GT_HELD_EXIT stay
set_property(TEST GuiColorBarClearOfOverlaysLegacy_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_RENDER_TYPE=Legacy")
# A colour bar is drawn in front of the model it lies over, a FEM result zoomed
# in to fill the view: with Coin alone the foreground was tested against the
# scene's depth, and the result covered the bar (register 768). Under the
# platform's renderer, and with Coin alone.
fc_add_gui_test(GuiColorBarInFrontOfModel_tests_run colorbar-in-front-of-model.py
                --timeout 240)
fc_add_gui_test(GuiColorBarInFrontOfModelLegacy_tests_run colorbar-in-front-of-model.py
                --timeout 240)
set_property(TEST GuiColorBarInFrontOfModelLegacy_tests_run APPEND PROPERTY ENVIRONMENT
             "GT_RENDER_TYPE=Legacy")

# The Selection preferences page opens with no layout warning, the tool tip's
# X and Y offsets side by side on a row of their own: the generated page added
# that row's layout once for each setting in it (register 758)
fc_add_gui_test(GuiPrefsSelectionPageRows_tests_run prefs-selection-page-rows.py
                --timeout 180)

# Clearing the cache keeps the sessions a crash left to recover, and says how
# many (register 860): it deleted the only place their unsaved work is.
fc_add_gui_test(GuiClearCacheKeepsCrashed_tests_run
                clear-cache-keeps-crashed.py
                --timeout 180)

# 798: a saved picture waits only for the exact mesh that can come and says
# when it could not; a new shape's exact rung is built once
fc_add_gui_test(GuiSavePictureExactMesh_tests_run save-picture-exact-mesh.py --timeout 400)

# The dependency graph finds Graphviz with its setting unset (register 795):
# unset was "/dot" on Windows and macOS, found nowhere. Now the application's
# own folder, then the PATH; a folder set is still the one used.
fc_add_gui_test(GuiGraphvizFoundWithTheSettingUnset_tests_run
                graphviz-found-with-the-setting-unset.py
                --timeout 150)
# The Dimension tool's preview label, switched off for the pointer, over an
# edge: the edge is preselected, not the view -- the order passes over an item
# that takes neither hover nor a button (register 837)
fc_add_gui_test(GuiTdPickSkipsSwitchedOffLabel_tests_run td-pick-skips-switched-off-label.py
                --timeout 180)

# A climb takes the resident mesh exactly when that mesh answers its exact
# ask (register 840). meshLevelFinerResident -- two or more triangulations
# on a face -- sent a pre-meshed box, whose one mesh already is its exact
# mesh, to a worker: some 4200 of one document's 18000 objects.
fc_add_gui_test(GuiClimbReusesResidentMesh_tests_run climb-reuses-resident-mesh.py
                --timeout 300)

# Each CAM post processor a job can choose writes the job's moves into its
# file, posted by the program's own command, and nothing beside it: four left
# the user without a file (register 1020)
fc_add_gui_test(GuiCamPostsWriteTheirFile_tests_run cam-posts-write-their-file.py
                --timeout 300)

# A reference picked by the mouse in a dress-up's panel, past its preview and
# with the preview off (register 1042); all of it again with the legacy render
# type, 466 s together here
fc_add_gui_test(GuiDressUpPicksBesidePreview_tests_run dressup-picks-beside-preview.py
                --timeout 1600)

# An object deleted as its own edit ends -- a CAM operation just made, ended by
# Shift+Esc -- is let go of by the edit that is ending (register 1157)
fc_add_gui_test(GuiEditDeletedAsItEnds_tests_run edit-deleted-as-it-ends.py
                --timeout 300)

# An object a script removes while it is edited goes as the edit ends, by an
# undo step of its own, not at some later recompute (register 1383)
fc_add_gui_test(GuiRemovedWhileEdited_tests_run removed-while-edited.py
                --timeout 200)

# A deleted widget's Python wrapper is not given to the next one made at its
# address, and an edit whose start raises leaves no panel (register 1252)
fc_add_gui_test(GuiPythonWrapperLetGo_tests_run python-wrapper-let-go.py --timeout 180)
fc_add_gui_test(GuiEditStartThatRaises_tests_run edit-start-that-raises.py --timeout 120)

# An edit that ends while it still starts -- its edit mode ends it, or starts
# another -- and one whose end closes a document (register 1171). Freed memory
# is overwritten for the run (glibc's MALLOC_PERTURB_), as what was read there
# mostly still held
fc_add_gui_test(GuiEditEndedAsItStarts_tests_run edit-ended-as-it-starts.py
                --timeout 300)
set_property(TEST GuiEditEndedAsItStarts_tests_run APPEND PROPERTY ENVIRONMENT
             "MALLOC_PERTURB_=165")

# A Python selection gate still set as its edit ends from the event queue goes
# with the edit's own selection, under Python's lock (register 1176)
fc_add_gui_test(GuiGateGoesWithItsEdit_tests_run gate-goes-with-its-edit.py
                --timeout 120)

# Assembly's mass properties and Insert Component, BIM's structure and CAM's
# dogbone panel give their observers back however they go (register 1159)
fc_add_gui_test(GuiOtherPanelsLetGo_tests_run other-panels-let-go.py
                --timeout 300)

# FEM's panels that pick geometry give back what they hold however they go, and
# open on a mesh without a shape (registers 1159, 1158)
fc_add_gui_test(GuiFemPanelsLetGo_tests_run fem-panels-let-go.py
                --timeout 600)
# A closed FEM constraint panel hears no selection any more, however it was closed
# (register 1193)
fc_add_gui_test(GuiFemClosedPanelsHearNothing_tests_run fem-closed-panels-hear-nothing.py
                --timeout 200)
# What a FEM constraint's panel changes is one step of Undo: OK can be undone, Cancel
# takes it back, Redo brings it again (register 1192)
fc_add_gui_test(GuiFemPanelsMakeUndoSteps_tests_run fem-panels-make-undo-steps.py
                --timeout 200)
# Restore in the panel of a FEM element set takes away the set of its own document,
# never one of the same name in another (register 1237)
fc_add_gui_test(GuiFemElementSetOfItsDocument_tests_run fem-element-set-of-its-document.py
                --timeout 200)

# New PartDesign features cancelled one after the other: each Cancel takes its
# feature away and leaves the body as it was
fc_add_gui_test(GuiPdNewFeaturesCancelled_tests_run pd-new-features-cancelled.py
                --timeout 300)

# A new feature hides the one before it in its solid, in its panel and after OK; Undo
# and Cancel bring that back (1259)
fc_add_gui_test(GuiPdNewFeatureHidesTheOneBefore_tests_run
                pd-new-feature-hides-the-one-before.py --timeout 120)

# A body a macro or the console program made is seen through its last step,
# and not through all of them, one in the other (1698).
fc_add_gui_test(GuiScriptMadeBodyShowsItsLastStep_tests_run
                script-made-body-shows-its-last-step.py
                --timeout 150)

# The range of a property (a path's Start Index, a FEM filter's clip value) dies
# with its object, and the undo's copy of the property outlives that (register
# 1172). Freed memory is written over, for a read of it to be seen on Linux too
fc_add_gui_test(GuiUndoOutlivesARange_tests_run undo-outlives-a-range.py --timeout 180)
foreach(_row IN ITEMS GuiUndoOutlivesARange_tests_run GuiEditDeletedAsItEnds_tests_run
                      GuiPdNewFeaturesCancelled_tests_run)
    set_property(TEST ${_row} APPEND PROPERTY ENVIRONMENT "MALLOC_PERTURB_=165")
endforeach()

# exit() called inside the event loop, as the X library does when the display
# goes away, ends the program with its code, no crash and no wait (register 1182)
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    fc_add_gui_test(GuiExitInsideTheEventLoop_tests_run exit-inside-the-event-loop.py
                    --timeout 600)
endif()

# A tick at one of the user's toolbars in Customize leaves the others in the
# settings (register 1246)
fc_add_gui_test(GuiToolbarsKeptByATick_tests_run toolbars-kept-by-a-tick.py --timeout 600)

# An object deleted together with the part it refers to, in one step (register 1399)
if(BUILD_FEM AND BUILD_DRAFT AND BUILD_BIM)
    fc_add_gui_test(GuiDeleteWithWhatItLinksTo_tests_run delete-with-what-it-links-to.py
                    --timeout 300)
endif()

# A document saved at once after a change stays as saved when the big shape's picture comes, and a
# colour set still marks it (register 1546)
if(BUILD_PART)
    fc_add_gui_test(GuiSavedStaysSaved_tests_run saved-stays-saved.py --timeout 200)
endif()

# A shape a view draws in less detail for want of memory gets the rest once there is memory, the
# view untouched, one shape after another (register 1541). Its machine is a made one.
if(BUILD_PART)
    fc_add_gui_test(GuiDetailComesWithTheMemory_tests_run detail-comes-with-the-memory.py
                    --timeout 600)
endif()

# The rows that claim a time, or read frames as they go by: on a box that other
# work keeps busy they go red by themselves. A round runs them apart from the
# rest: "ctest -LE timed" first, "ctest -L timed -j2" with nothing beside it.
# GuiServeAnimationSequenceBrowser went red twice beside the Python suite, with
# no frame read in a whole second of the animation, and passed when it ran
# alone (2026-12-25). So did GuiEditEndRecomputeByWorker once: the Pad's OK 2.9
# times as long as leaving the sketch, against 2.5, and 1.7 to 2.2 alone. And
# GuiEditRebuildPending on three boxes in a night, 0.27 s beside a build
# against 0.20, and 0.07 against 0.13 alone (2026-12-26).
foreach(_row IN ITEMS
        GuiAnimationWorkers_tests_run
        GuiDrainMeshesNothingItself_tests_run
        GuiEditEndRecomputeByWorker_tests_run
        GuiEditRebuildPending_tests_run
        GuiEditorColoursFollowTheTheme_tests_run
        GuiPendingLandingFillsOnPool_tests_run
        GuiServeAnimationSequenceBrowser_tests_run
        GuiServeOnViewParams_tests_run
        GuiTxnListScales_tests_run)
    if(TEST ${_row})
        set_property(TEST ${_row} APPEND PROPERTY LABELS timed)
    endif()
endforeach()
