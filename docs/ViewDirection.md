# The View Direction panel

View > View Direction sets where a 3D view looks from by angles (register 1497).
`Gui::ViewDirection` (`src/Gui/TaskViewDirection.*`) is the panel's content,
`Gui::TaskDlgViewDirection` the panel of one 3D view, `PMIGui::TaskDlgLook`
(`src/Mod/PMI/Gui/TaskLook.*`) the same for a PMI view.

**The angles** (`src/Gui/ViewAngles.h`). Azimuth around the vertical axis, 0 the
front and 90 the right; elevation above the level, 90 the top; roll the picture
turned on the screen. Straight from above or below azimuth and roll turn the same
way about, so a camera read there is all azimuth.

**Fields and camera.** The fields' angles are kept in double precision and the
camera is set from them. A sensor on the camera hears every other turn and reads
the angles back -- unless the camera is as the fields left it, so what was typed
stays as it was typed and an animated turn is not held up. A field typed into
stops a turn that goes on.

**The center.** Three kinds: the middle of the 3D view, as deep as the part is; the
middle of all that is visible; the middle of the selected
(`View3DInventorViewer::getSelectionCenter()`, which "Rotation center at selection"
takes too). `Data::ComplexGeoData::getTurningCenter()` says a geometry's own: an
arc's center and the middle of a round face's axis, the center of gravity of the
rest. The eye's place from the center is held in camera coordinates while the
fields turn, so the center stays where it is on the screen in either projection and
no turn adds the rounding of the ones before. It is taken anew when anything else
moves the camera, the selection, or an object. The mouse keeps its own center.

**The mark** is the rotation center's
(`View3DInventorViewer::holdRotationCenter()`): at the chosen center while the panel
is up, whatever the preference for the mouse says, and at the mouse's own while that
turns the view. It hangs with the on-view labels, over the scene: what is selected is
drawn on top of the rest and hid it, and the scene's box had a place for it. A saved
picture, a print and the thumbnail are without it (`NoRotationCenter`).

**For a PMI view** the panel makes it active, and OK writes the camera into it as
"Save current camera" does, one undo step. Let go of, deleted or its document
closed, it takes the panel along and nothing is written.

Tests: `tests/src/Gui/ViewAngles.cpp`, `TopoShape.turningCenter`,
`tests/gui/view-direction-panel.py`, `tests/gui/pmi-view-direction.py`.
