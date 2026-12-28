# On-view value editing: dress-up handles and typed values in the 3D view

A design, not built; revised the same day with the reporter's answers
a to f and after (section 5) -- AGREED in full 2026-10-14 13:53. Asked by the reporter on 2026-10-14
(`docs/HandsOnQueue.md` entry 117): rework the dress-up features' editing
manipulator, keeping in mind that this fork's fillet has a default radius
and per-edge radii (one or two, or more along the edge); and, in general,
let a value be typed in the view, without the task panel, through the
editable datum label. A survey of other CAD programs first, then a design.

Written by the note-taking session from a read of the source (nothing run)
and a web search. Where a statement about another program comes from
general knowledge and not from a page found, it says so.

## 1. What is here today

### 1.1 The fillet's data (PartDesign::Fillet)

- `Radius` -- the DEFAULT radius (`FeatureFillet.h` 42; must be > 0).
- `Segments` (`Part::PropertyFilletSegments`, `PropertyDressUp.h` 32 to
  84) -- per edge, a list of `FilletSegment {param 0..1, radius, length}`
  (`TopoShape.h` 2168 to 2189); `length > 0` is an absolute distance from
  the edge's first vertex and overrides `param`. This is a variable-radius
  law: any number of (position, radius) points per edge.
  - An edge with no entry gets `(0, Radius)`: that is "uses the default".
  - A first point with `param > 0` gets `(0, Radius)` put before it; a last
    point with `param < 1` gets `(1, its own radius)` put after it
    (`TopoShapeEx.cpp` 5318 to 5365) -- the start falls back to the default,
    the end does not.
  - `(0, 0)` as the first point suppresses the fillet on that edge.
  - "Two radii" (start and end) are two points, at 0 and 1. There is no
    separate r1/r2 field in PartDesign; `Part::FilletElement` (r1, r2) is
    Part's own fillet, not this one.
  - Expression paths exist per point: `Segments.<Edge>[i].Radius`,
    `.Param`, `.Length` (`TaskFilletParameters.cpp` 553 to 557).
- `Corners` -- setback corners per vertex: a setback for all its fillets,
  per-edge setbacks, and per-face depths (`PropertyDressUp.h` 87 to 193).
- `UseAllEdges`.

### 1.2 The fillet's panel and handles

- One tree: edge rows with columns Radius / Parameter / Length / Setback;
  under an edge, its segment rows; corners as rows with their fillets and
  faces (`TaskFilletParameters.ui` 133 to 154).
- Handles (`setupGizmos`, `TaskFilletParameters.cpp` 215 to 282):
  - TWO radius arrows, both bound to the DEFAULT radius box, on the FIRST
    edge only, one lying in each face beside it (305 to 321). That is the
    "two arrows" the reporter asked about at 11:25. Neither drives a
    per-edge value.
  - Corner setback arrows (a pool of 6) and face depth arrows (a pool of
    4), shown for the corner current in the tree.
  - A value driven by an expression gets no handle.

### 1.3 The other dress-ups

- Chamfer: `Size`, `Size2`, `Angle`, `ChamferType`, `FlipDirection`, and
  per-edge `ChamferInfo {size, size2, angle, flip}` overriding the
  defaults (`FeatureChamfer.cpp` 140 to 160). Handles on the first edge
  only, driving the defaults.
- Draft: one `Angle` (no per-face values); one rotation handle on the
  first face.
- Thickness: one `Value`; one arrow on the first edge and face.

### 1.4 The machinery

- `Gui::Gizmo` (`src/Gui/Inventor/Draggers/Gizmo.h`): Linear, Rotation,
  DirectedRotation, Radial. A gizmo is bound to a QuantitySpinBox, never to
  a property: it moves when the box changes and writes the box when
  dragged. Hidden while the box has an expression. After a drag the box
  gets the focus with its text selected. `GizmoContainer` takes a FIXED
  list once -- hence the pools.
- `Gui::EditableDatumLabel` (`src/Gui/EditableDatumLabel.h`): a dimension
  label in the view (distance, angle, radius, diameter ...) that turns into
  a QuantitySpinBox over its own number on `startEdit`; signals for typed,
  Enter, Escape, emptied ("unset"), Ctrl+Enter, clicked, focus lost. Fork
  additions: a box anchored over another label's number, and streaming to
  the thin client (`OnViewEntry`).
- It is ALREADY used outside the sketcher in this fork: the pattern
  panels' clickable extent and spacing labels (`PatternWidgets.cpp` 700 to
  822: click to edit, Enter commits, emptied goes back to following, Escape
  or focus loss closes) -- the model for what follows. Also the image
  scale's measured distance (`TaskImage.cpp` 532).
- `Gui::DatumValueEditor` (`DatumValueEditor.h`): an on-view editor that
  takes a value or an `=expression`, a driving/reference toggle and a name;
  used only by the sketcher's constraint editing.
- Drawing under the render engine: gizmos hang under the editing root,
  which is already captured into the `OverlayEditing` overlay; labels hang
  under the on-view root, captured as `OverlayOnView`
  (`View3DInventorViewer.cpp` 684, 693, fed at 1427, 1472). So BY THE
  SOURCE both are fed to the Direct3D render engine with no new capture.
  NOT SEEN RUN: entry 118 (the light's arrow, also fed as an overlay
  capture and not seen) shows a capture can be fed and still not show --
  to be looked at on the screen before relying on it.
- Other features with handles: Pad/Pocket (length, offset, taper),
  Revolution (angles), Helix (height), Hole (depth), the primitives. Only
  the patterns let a value be typed in the view.

## 2. Survey: how other programs do it

| Program | Handle in the view | Value typed in the view | Per edge | Varying along an edge |
|---|---|---|---|---|
| SolidWorks | drag arrows (Instant3D) | a callout with the value beside the edges; click to edit (general knowledge) | FilletXpert "Change" resizes or removes single edges of one fillet feature [1]; "multiple radius fillet" gives each edge its own callout (general knowledge) | "variable size fillet": a radius at each VERTEX of the edges (Attached Radii), "Set All"/"Set Unassigned" [2] |
| Fusion 360 | a radius manipulator arrow to drag, for constant, chord-length and asymmetric fillets [3] | a value box with the manipulator (general knowledge) | edge sets in one fillet, each with its radius (general knowledge) | "Variable": radius points with Radius and Position along a single edge, start and end points, add or remove [3]; points not draggable along the edge in 2017 [4] |
| Inventor | in-canvas controls = manipulators + a value edit control, each with its panel twin [5] | yes, the value edit control [5] | -- | a radius manipulator and a POSITION manipulator per point [5] |
| Onshape | an orange arrow to drag, also for the start and end of a partial fillet [6] | sketch fillets: click the value to type [7]; feature values in the dialog | -- | "variable fillet": values at selected vertices [6] |
| NX | drag handles (general knowledge) | "screen input" boxes for a command's values (general knowledge) | -- | variable radius points, stored as a percent of the whole edge chain [8] |
| Creo | drag handles on the round [9] | double-click the dimension, type, Enter [9] | round SETS, each with its own radius (general knowledge); Creo Direct edits a group of rounds together [10] | -- |
| CATIA V5 | -- | the radius values shown ON the geometry, at the vertices; double-click one to edit [11][12] | -- | values at the vertices; more points added along the edge, each with its value shown [11] |
| SketchUp, Shapr3D | the drag itself | type while dragging: the digits go to the value with no click (general knowledge) | -- | -- |
| FreeCAD upstream | gizmos on dress-ups and pads (1.1) | the sketcher's on-view parameters, Tab from one to the next | -- | -- |

What they share:

1. ONE handle per value, at the place the value acts, and its NUMBER
   shown at the handle (Creo, Inventor, CATIA, Onshape's sketch).
2. The number is the way in for typing: click or double-click it, type,
   Enter. The panel has the same value, and both stay in step (Inventor
   says so outright [5]).
3. Per-edge values are shown at their edges; a varying radius is shown as
   points along the edge, each with a radius and, where it can move, a
   position handle (Inventor, Fusion, CATIA).
4. Values belong to edge GROUPS more often than to single edges
   (SolidWorks multiple radius, Fusion edge sets, Creo round sets) -- a
   value set once for several edges.
5. Fast programs let the keyboard take the value during the drag
   (SketchUp, Shapr3D) and move from value to value with Tab (FreeCAD's
   sketcher, NX).

## 3. The design

### 3.1 One building block: an on-view value

An `OnViewValue` binds ONE value of a feature to the view:

- what: a document object and a property path -- `Radius`,
  `Segments.Edge12[1].Radius`, `Corners.Vertex4.Edge12`, `Size`,
  `Length` -- read and written through the path, with its unit, its
  limits and its expression;
- where: a placement provider (an anchor point and a direction, computed
  from the current shape -- the GizmoHelper functions already compute
  these);
- how: an optional handle (a Gizmo) and a label (an EditableDatumLabel)
  showing the value, the label clickable to type;
- what else: a list of ACTIONS for the handle's root button (3.3) --
  each a title, a checked state where it is a choice, and what it does --
  given by the feature's panel (later by its view provider).

It replaces "a gizmo bound to a spin box". The panel's spin box, when the
panel shows that value, is bound to the same path, so the two stay in step
through the property, not through each other. A value with an expression
shows its label in the expression colour and opens the expression on click
(the sketcher's `DatumValueEditor` already takes `=expression`); no handle.

Because a binding is a path, ANY number of them can exist -- one per edge,
one per point along an edge -- and the fixed gizmo pools go: an
`OnViewValueSet` is rebuilt from the feature's properties after each
recompute (where today the fillet panel repositions its pools).

### 3.2 Typing

- A click on a label opens it for typing (the box over its number, as the
  patterns do). Enter commits, recomputes and closes the box, the value still
  the active one (the user, 2026-12-25, register 1110; from 2026-10-15 to then
  the box stayed open, as asked for at the time). It stays open only with what
  was not taken as typed: text that is no value, or a value out of its range,
  which the box then shows brought into it. Escape restores; emptying the box
  means "no value of its own" where that makes sense (3.3).
- THE WHEEL over the open box steps the value (1110): to the next multiple of
  the step a drag of its handle snaps to -- the one the step label says (8.9)
  -- and a tenth of it with the fine modifier held; kept in the value's range.
  The model follows while the box is open, one write for the notches that come
  while a recompute runs, and a track pad's small turns add up to a notch.
  Escape puts back the value the box opened with. Beside the box the wheel is
  the view's. The box goes with its handle as the value changes, so the wheel
  stays the box's, or the view's, until the pointer is moved. A value with no handle in the view steps as its box in the panel.
  The drag's settings hold for it: "Snap to the step" off, it goes on by a
  tenth of the step from where it is; "Disable recompute while dragging" on,
  the model waits for the box to close.
- Tab and Shift+Tab move to the next and previous label of the feature,
  in a stable order (default first, then edges in the panel's order, then
  corners); Ctrl+Enter commits and leaves the edit (the label's existing
  signal).
- THE ACTIVE HANDLE TAKES TYPING (decided 2026-10-14, d): a handle made
  active by Tab or a click is highlighted and shows its label beside it; a
  digit typed then goes into that label without a further click. No typing
  during a drag.
- KEYS WHILE A HANDLE IS ACTIVE (decided by the reporter 2026-10-14
  13:28): SPACE opens the handle's context menu, as if its root button
  were pressed; ENTER starts typing in the handle's dimension (its label
  opens with the current value selected). Only while a handle is active:
  otherwise Space keeps its own meaning -- today "Toggle visibility"
  (`StdCmdToggleVisibility`, `CommandView.cpp` 951) -- and Enter its own.
  Once the label is open, Enter commits and Escape restores (as above); both
  close it and leave the handle active.
- Each commit is one undo step.

### 3.3 The fillet

DECIDED by the reporter 2026-10-14 13:21 (a, b, c): one arrow; the default
radius's label always at the top middle of the view, the others only
beside their handle when it is active; a pressable at the root of each
arrow -- made at 13:25 a BUTTON opening a context menu (the mode, remove,
and each feature's own operations). This section is written to those
answers.

- THE DEFAULT RADIUS: its label is ALWAYS shown, at the TOP MIDDLE of the
  view (a fixed place on the screen, not on an edge), e.g. "Radius 2 mm";
  click or Tab to it and type.
- EVERY OTHER LABEL is shown only BESIDE ITS HANDLE, and only while that
  handle is ACTIVE -- made so by Tab or by a click on it; the active handle
  is drawn highlighted. No other labels, so a fillet of many edges shows
  its handles and one number at most beside them.
- ONE ARROW per radius (a). It lies in the face beside the edge that is
  turned more toward the camera, and moves to the other face when the
  camera turns past the edge. (Today's two arrows say the same thing
  twice.)
- THE ROOT BUTTON (c, made general by the reporter at 13:25 -- it
  replaces the cycling toggle first proposed): the ROOT of each handle is
  drawn as a BUTTON; a click on it opens a CONTEXT MENU of what can be done
  with that value. For the fillet's edge arrow:
  - the MODE, as three checkable entries, the current one checked:
    1. "Default radius" -- the edge takes the default (no entry of its
       own; its arrow, if dragged, drives the default);
    2. "One radius" -- one point `(0, r)`, `r` starting at the radius it
       had;
    3. "Two radii" -- two points, at the start and the end of the edge,
       both starting at the radius it had; a second arrow at the far end
       of the edge for the end radius, with its own root button;
  - "Group" -- a sub-menu: this feature's groups, one item each, and
    "New group" (section 6, the item labels in 6.1); shown for a
    customised edge;
  - "Remove" -- the edge is taken out of the fillet (the panel's remove).
  An edge with MORE than two points (possible in the file and in the
  panel) shows its points' arrows and a menu whose mode reads "Varying
  (set in the panel)", not one of the three.
  The handle's colour tells default from customised -- see VISUAL HINT
  below.
- VISUAL HINT: DEFAULT and CUSTOMISED edges told apart by the HANDLE'S
  COLOUR -- DECIDED by the reporter (2026-10-14 13:50: "visual hint,
  different handle color will do"). Default handles in one colour,
  customised handles in another; the ROOT BUTTON IS THE SAME COLOUR AS
  ITS HANDLE (the reporter, 13:51: "root button same color as handle");
  the active handle
  and its group highlighted over that (3.3, section 6). The note-taker's
  first proposal's other parts (the button's shape for the mode, a band
  along the edge) are NOT taken.
  EACH GROUP ITS OWN COLOUR (the reporter, 2026-10-14 13:54: "each group
  show its own color. choose color from a set of distinct ones (auto
  generated)"): every customised handle, and its root button, in its
  GROUP's colour; the colours generated automatically, distinct from one
  another, from the default handles' colour and from the highlight. The
  note-taker's way, for the build to settle: a hue per group id stepped by
  the golden ratio (hue = frac(h0 + id * 0.618)) at one saturation and
  value that read on both themes, a hue too near the default colour's or
  the highlight's skipped -- so the same id keeps the same colour from
  session to session without storing it. The group sub-menu shows each
  group's colour beside its label (6.1).
- OTHER FEATURES put their own operations in the same menu, on the same
  button (3.4 for the dress-ups). For instance -- the note-taker's
  examples, to be settled feature by feature: Pad/Pocket length --
  "Reversed", "Symmetric to plane", the length type ("Dimension",
  "Through all", "Up to face" ...); Revolution angle -- "Reversed",
  "Symmetric"; Hole depth -- "Reversed", "Through all"; Draft -- "Reverse
  pull direction"; Thickness -- "Reversed", the join type. Today several
  of these handles toggle "Reversed" on a plain click (the gizmos' click
  callback, `TaskExtrudeParameters.cpp` 242 to 244, Revolution, Hole); the
  menu takes that over, so a click on the arrow itself no longer flips
  anything by surprise.
- HOW OTHER PROGRAMS SWITCH this (asked by the reporter, c), from the
  survey: none found has a button on the handle. Fusion has a type per
  edge set (Constant / Variable ...) in the dialog [3]; SolidWorks a
  Constant size / Variable size choice and a "multiple radius" option
  (general knowledge, [2]); Onshape a "Variable fillet" check box [6];
  CATIA a variable option and points added on the edge [11]; Creo, by an
  old forum answer, a right-click on the radius handle and "Add radius"
  for a variable round [13]. So the switch on the handle itself is this
  fork's own -- closest to Creo's right-click on the handle.
- CORNERS: the setback and depth handles stay as they are; their labels
  show, like the others, when a handle is active.
- POINTS ALONG AN EDGE: the arrow of a point that is not at an end gets
  a POSITION handle as well, sliding along the edge (Inventor's position
  manipulator, [5]); its label, when active, takes the position as a
  fraction or, with a unit, as a length (`Length` wins over `Param`, as
  the property has it). Points are added and removed in the panel.

### 3.4 The other dress-ups

- Chamfer: the same as the fillet -- the default values' label at the top
  middle, per-edge values through `ChamferInfo` as the fillet's through
  `Segments`; the root button's menu: the mode ("Default size", "Own
  size", "Own two sizes" or "Own size and angle", by `ChamferType`),
  "Flip direction", "Remove".
- Draft: one angle handle, its menu "Reverse pull direction", "Remove"
  (the face); Thickness: one value handle, its menu "Reversed", the join
  type, "Remove" (the face); their label at the top middle.

### 3.5 Without the task panel

The reporter's "in general": a value entered in the view WITHOUT the task
panel.

1. IN AN EDIT, panel optional. All of 3.2 to 3.4 works with the panel
   collapsed or hidden (the overlay's auto-hide already hides it); the
   view alone is enough to change every value the panel has.
2. OUTSIDE AN EDIT -- DROPPED by the reporter (13:46, "yes, drop").
   The reporter had asked (e, 13:21):
   "double-click is entering edit right? so what's the point of modify
   without entering edit". Answered in the session: Creo's plain "Edit"
   and SolidWorks' double-click on a dimension change values without the
   feature's full edit, and it would work here as a property write and a
   recompute, as the property view already does; but in FreeCAD a double
   click already IS the edit, and with step 1 the edit itself takes typed
   values in the view with the panel hidden -- so the gain is small.

### 3.6 Settings

- The existing gizmo switch stays (handles on or off).
- New: "Values in the view while editing" -- on (default) / off.

### 3.7 Thin client and drawing

Labels are `OnViewEntry`s already, so a browser client gets them through the
existing stream; handles draw through the editing overlay. By the source
nothing new is needed for the Direct3D render engine -- a claim until it is
seen on the screen (1.4, and entry 118).

## 4. Order of work

1. `OnViewValue` and `OnViewValueSet` (3.1), the active handle and typing
   (3.2), with the fillet's DEFAULT radius as the first user -- one arrow,
   its label at the top middle.
2. The fillet's per-edge values: the root button and its menu (mode,
   remove), the second arrow at the far end, position handles (3.3).
3. Edge groups as the reporter decided them (section 6).
4. Chamfer, Draft, Thickness moved to it (3.4).
5. Panel optional (3.5.1).

Each step is shown on the real screen by a picture and by typed values, as
the hands-on queue asks.

## 5. Decided, and what is left

The reporter, 2026-10-14 about 13:21: "a, one. b, the default radius
always show in the top middle. others only show besides the handle when
Tab or clicked (show highlight for the active handle). c, How other CAD
does this? my thoughts are something pressable, maybe sit at the root of
the arrow handle. each press toggle a state between default, per edge one
radius, two radius. d, no need, active handle accepts typing is enought, I
think. e, double-click is entering edit right? so what's the point of
modify without entering edit. f, show me how would you implement it."

- a: ONE arrow -- 3.3.
- b: the default's label at the top middle, the others beside an ACTIVE
  handle only, highlighted -- 3.3.
- c: the root of each handle a BUTTON opening a context menu -- for the
  fillet the mode (default / one radius / two radii) and "Remove", other
  features their own operations (the reporter's second thought, 13:25:
  "or, maybe that's better and more general, make the root of the handle
  pressable, like show it as a button, when clicked show the context menu
  to selection various options. for fillet, that's the mode selection
  (default, per edge one radius, two radius), and a remove action. for
  other features put their own operations") -- 3.3, with the survey's
  answer to "how other CAD does this".
- d: no typing during a drag; the active handle takes typing -- 3.2.
- e: outside an edit DROPPED (13:46) -- 3.5.2.
- f: edge groups DECIDED by the reporter's own rule (13:46): an
  automatic group id per customised edge, joined by changing it from the
  menu, every value change mirrored to the group, the group highlighted
  when a handle is active -- section 6.

AGREED by the reporter 2026-10-14 13:53 ("agree with your proposal"):
the note-taker's smaller proposals in section 6 -- in an expression
conflict inside a group the newest write wins and the panel marks the
others; a "reversed in its group" flag per member for two radii (params
mirrored as 1 - param); Tab visits every handle, not once per group. Read
by the note-taker as covering also the other features' menu entries of
3.3 as a starting set, each settled when that feature is built. (One
colour for all customised handles, the note-taker's first reading, is
replaced by a colour per group at 13:54.)

NOTHING IS LEFT OPEN in the design. It is not an order of work: building
it waits for the reporter's word.

## 6. Edge groups: DECIDED by the reporter (2026-10-14 13:46)

The reporter's words: "about the group, my idea is for all customized edge
store a new group id auto assigned when first enter the customization
mode. user can change the group id to join. in the context menu add a
selection for group. when an edge's radius (one or two, or point ratio,
whatever), mirror the same change to all edge with the same group id. when
activate a handle (by click or tab), hight all in the same group.
enter/space act only on the actual activated handle, but the value change
will be mirrored just the same"

The two forms first written here (a group table inside `Segments`, or
shared expressions) are REPLACED by this one.

### 6.1 The rule

- Every CUSTOMISED edge -- one whose mode is not "Default radius" --
  carries a GROUP ID.
- When an edge FIRST leaves the default (its menu's "One radius" or "Two
  radii"), it gets a NEW group id of its own, assigned automatically (the
  lowest id not in use on this feature). So by default every customised
  edge is a group of one.
- The user may CHANGE an edge's group id to JOIN another group: the root
  button's menu has a "Group" entry, a sub-menu listing the groups of
  this feature and "New group". Joining a group takes that group's
  values.
- THE GROUP ITEM'S LABEL (decided by the reporter 2026-10-14 13:49):
  LEADS WITH THE GROUP ID, then a SHORT SUMMARY of the group's setting.
  The note-taker's forms, for the build to settle: one radius --
  "2   R 3 mm"; two radii -- "3   R 3 mm -> 5 mm"; varying -- "4   R 2
  to 6 mm, 4 points"; and, where it helps, the member count at the end --
  "2   R 3 mm  (3 edges)". The edge's own group is checked, and each
  item shows its group's colour beside it.
- A CHANGE to any value of an edge -- its radius, its two radii, a
  point's position (param or length), whatever the edge holds -- is
  MIRRORED to every edge with the same group id, the same change.
- ACTIVATING a handle (a click or Tab) HIGHLIGHTS every edge of its
  group; the active handle itself is drawn as the active one.
- Enter and Space act only on the ACTIVE handle (its label, its menu);
  the change they make is mirrored all the same.
- An edge going back to "Default radius" leaves its group (its id is
  dropped); a group whose last member goes is gone.

### 6.2 How it is stored

- Each edge keeps its OWN values as it does today, in `Segments`; the
  group id is one more thing stored per edge: `<Segments id="Edge12"
  group="2" count="1">...`. `Restore` reads `group` when it is there.
- So the FILE stays complete without the groups: every member carries
  its values. An older build reads the values, ignores the id, and makes
  the same fillet -- only the mirroring is lost there. Nothing is lost on
  a re-save by the new build.
- The group id rides on the per-edge entry, so it follows the edge when
  the edge is renamed upstream, with the entry itself
  (`connectLinkProperty` -- once the build session's fix of 13:45 is in,
  6.5).
- Python and expressions: `Segments.Edge12.Group` as a path, read and
  written like the per-point paths; a helper on the feature,
  `setEdgeGroup(edge, id)`.

### 6.3 Where the mirroring happens

- In the property, not in the GUI: `PropertyFilletSegments` gets a
  setter that writes an edge's points and copies them to every edge with
  the same group id, in one change (one recompute, one undo step). The
  panel, the on-view handles and Python all write through it, so a value
  set from any of them is mirrored the same way.
- An EXPRESSION on one member's value: mirrored by the same setter when
  the expression's value changes (the expression engine writes through
  the property's path setter). Expressions on two members of one group
  that disagree are a conflict; the note-taker's proposal: the newest
  write wins and the panel marks the group's other expressions.
- TWO RADII across edges: "start" and "end" follow each edge's own
  direction, which differs between edges, so a mirrored (r1, r2) can land
  reversed on some members. The note-taker's proposal: each member keeps
  a "reversed in its group" flag (saved as `rev="1"`), set by a "Reverse"
  entry in that member's menu, and the mirror swaps for it. Point
  positions (param) mirror as 1 - param on a reversed member.

### 6.4 In the view and the panel

- View: each member edge has its own handle(s) as before; the active
  handle's group is highlighted; the label shows beside the active handle
  only, as for any edge, with the group id, e.g. "2  R 3 mm".
- Panel: a "Group" column in the edge tree, an editable number; the same
  mirroring when a value is typed there.
- Tab: visits every handle as before (not once per group) -- the
  reporter's rule says Enter and Space act on the active handle; the
  note-taker took Tab as unchanged.

### 6.5 Tests

`TestFillet.py`: two edges customised get two ids; one joins the other's
group and takes its values; a radius changed on one is mirrored; two radii
with a reversed member; a point's param mirrored (1 - param when
reversed); back to default leaves the group; save and restore keep the
ids; an older file (no ids) restores with every customised edge on its
own; an edge renamed upstream keeps its id (after the build session's
rename fix). GUI: the group highlighted on activation; a value typed at
the active handle reaching every member.

Chamfer: the same, on `PropertyChamferEdges` (size, size2, angle, flip
mirrored; flip itself per member).

### 6.6 Seen in the source on the way, not part of this design

`PropertyFilletSegments::connectLinkProperty` (`PropertyDressUp.cpp` 184
to 197), as first read by the note-taker: both `p1` and `p2` built from
the OLD path, and the index stepped twice. CONFIRMED by the build session
(13:45) and WIDER: the whole rename map is backwards, new -> old, in
`Segments` and in `PropertyChamferEdges` alike, so an expression on a
per-edge value never follows a renamed edge. The build session fixes it
on its own judgement (a test `TestDressUpNamesFollow`).

## 7. The rest of PartDesign (entry 170, set B): A DESIGN, NOT BUILT

Written by the build session, 2026-10-18, from a read of the source.
For the reporter to decide (7.6) before any of it is built.

The reporter, 2026-10-18 10:42: "Implement the same active handle and on
view edit to the rest of partdesign feature. No need 3d view pick or mouse
hover for preview shape". Set A -- the features that already had handles
-- is built (7.1). For the rest, 12:07: "Add handle only if it makes
sense, yes design first. Yes pattern label the same." And 12:10, on the
click on an arrow: "Yes no longer flip, but support auto reverse on drag
beyond" (7.5).

### 7.1 What set A built

Draft, Thickness, Pad/Pocket, Revolution/Groove, Helix, Hole and the Box,
Cylinder and Sphere primitives (`313083cf4e`, `7ac52ec284`). Each panel's
values go to a `Gui::OnViewValueSet` bound to the panel's own spin boxes:

- the main value's label at the top middle, the others beside their
  handle while it is active (at the top middle too with handles off);
- Tab, a digit, Enter, Space, Escape as on the fillet (3.2);
- the handle's menu holds the feature's operations (Reversed, the sides,
  the type, the depth type, the mode, the join type, "Remove <face>");
  that of a sketch based feature's Tolerance the join type of its corners,
  and that of its Inner tolerance, on the largest hole of the profile, the
  inner join type;
- a value the feature does not use now has no label and Tab passes it
  over (`OnViewValueSet::setHidden`);
- Helix and Hole also show values without a handle (pitch, turns, cone
  angle, growth; diameter).

Not carried over: 169's preview pick and hover (as asked), the fillet's
one undo step per drag (entry 136, "fillet first"), and entry 159's
clearing click, which is not built anywhere yet.

### 7.2 Feature by feature

What each remaining feature's panel has, and what is proposed. "Typed"
means a value of the set with no handle: a label, Tab, typing.

| Feature | Values in the panel | Proposed |
|---|---|---|
| Linear pattern (PD, and App link arrays: same widget) | Extent or Spacing, Occurrences, per-gap spacings; a second direction | onto the set (7.3); an arrow at the last occurrence for Extent, at the second for Spacing |
| Polar pattern (PD, link arrays) | Angle (extent) or spacing, Occurrences, gaps | onto the set (7.3); a rotation handle at the last occurrence for the angle |
| Circular pattern | RadialDistance, TangentialDistance, NumberCircles, Symmetry | typed; an arrow from the axis along the first ring for RadialDistance |
| Path pattern | Count, Spacing, StartOffset, EndOffset, mode | typed; no handle (a slider along a path is a new kind of handle: later, if wanted) |
| Point pattern | none | nothing |
| Scaled | Factor, Occurrences | typed; no handle |
| Mirrored | none | nothing |
| MultiTransform | its steps' own panels | each step as its feature above |
| Cone | Radius1, Radius2, Height, Angle | arrows for the radii and the height; angle typed |
| Ellipsoid | Radius1 to 3, Angle1 to 3 | an arrow per radius, on its axis; angles typed |
| Torus | Radius1, Radius2, Angle1 to 3 | an arrow for Radius1 from the axis, one for Radius2 across the tube; angles typed |
| Prism | Polygon (a count), Circumradius, Height, the two skew angles | arrows for the circumradius and the height; polygon and angles typed |
| Wedge | Xmin..Xmax, Ymin..Ymax, Zmin..Zmax, X2min..X2max, Z2min..Z2max | arrows for the six extents; X2 and Z2 typed |
| Cylinder, Sphere (set A) | also Angle, Angle1 to 3 | angles typed |
| Datum plane, line, point, CS | the attachment offset: X, Y, Z, roll, pitch, yaw (Part's `TaskAttacher`) | typed; an arrow along a plane's normal for its offset Z (7.6, b) |
| Loft | Ruled, Closed, max degree | nothing (no value to show at a place) |
| Pipe | the modes, a binormal vector | nothing |
| Boolean, Wrap, Defeaturing | none | nothing |

"Makes sense", as read here: the value is a length or angle you can see
at a place on the shape -- a radius, a height, how far the copies go --
and dragging there is quicker than typing. A count, an angle of a
primitive's sweep, a skew, a vector are typed only.

### 7.3 The patterns' labels on the same machinery

Today (`PatternWidgets.cpp` 698 to 822) each direction draws its extent,
or each gap, as a DIMENSION -- a distance along the direction, or an arc
for a polar pattern -- and a click edits it in place; a gap emptied goes
back to following the spacing. The count is not shown. Moving onto
`OnViewValueSet` ("Yes pattern label the same") gives them what the set
has: an active value, Tab through extent, count and gaps, a digit to
type, Space for the menu, and handles. Two things the set does not have
yet (7.4, a and b): a label drawn as a dimension rather than as text,
and a count held by a `UIntSpinBox`.

- Extent mode: the extent's dimension along the direction, as now, and
  "Occurrences 5" at the top middle. Spacing mode: each gap's dimension,
  as now.
- The menu: "Reversed", the mode ("Extent", "Spacing"), and on a gap that
  has its own value "Follow the spacing" (an emptied gap still does that).
- One change for both PartDesign and the link arrays: the widget is
  shared (`TaskLinkArray.cpp` 275 to 314), so the link array panel gets
  the same.

### 7.4 What the machinery needs

a. A DIMENSION place: the label drawn as a distance between two points,
   or an angle about a centre, that the feature gives and moves --
   `setDimension(index, ...)` -- as the patterns draw theirs today.
b. COUNTS: a value held by a `UIntSpinBox` (and the plain spin boxes)
   as well as a `QuantitySpinBox`: the set reads, writes and types it
   through one small interface, with no unit and integer steps.
c. A TOP-MIDDLE-WHILE-ACTIVE place: a feature with many values (a wedge's
   ten, a sphere's radius and three angles) shows its main ones always
   and the rest only while Tab is on them, in the row below.
d. Handles from the feature's view provider rather than its panel, where
   a feature has no panel of its own (MultiTransform's steps).

### 7.5 Reverse by dragging past the start (asked 12:10)

A plain click on an arrow no longer flips anything (kept). Instead,
dragging an arrow back past its start flips the feature: Reversed is
toggled and the value grows again the other way, instead of stopping at
its minimum. For every handle whose feature has a Reversed: Pad/Pocket's
length, Revolution/Groove's angle, Hole's depth, Draft's angle, Thickness's
value, Helix's height. A handle with nothing to reverse (a primitive's
size) stops at its minimum, as now. Undo is as for any drag on these
panels: they have no undo step of their own per drag (only the fillet's
panel does, entry 136), so a drag and its reversal go into the edit's one
transaction. A drag cancelled with Escape or another button turns the
feature back and writes the value back. Only the first side's handle
reverses; a second side's (Length 2, Angle 2) stops at its minimum.
BUILT 2026-10-18 (`64766eb4ac`, `b8fdb0da09`) with set A's handles.

### 7.6 For the reporter

a. Patterns: an arrow for the extent (spacing) and a rotation handle for
   a polar angle -- yes or no? The count typed only?
b. Datums: the offset panel is Part's attacher, shared with a sketch's
   and a Part primitive's attachment. On-view values for every user of
   it, or PartDesign's datums only? A plane's normal offset as its only
   handle?
c. Primitives: the arrows in 7.2 -- all of them, the wedge's six too?
d. Values typed only (angles, counts): always at the top middle, or only
   while active (7.4 c)?
e. Scaled: typed only, or a handle for the factor?

### 7.7 Order of work, once decided

1. The machinery (7.4 a and b).
2. The patterns: Linear and Polar (PartDesign and link arrays at once),
   then Circular, Path and Scaled.
3. The primitives without handles.
4. The datums.

Each shown on the real screen with a test, as set A was.

## 8. The edit's menu: Settings sub-menu and a menu button (entries 171, 173): BUILT

**Changed by register 340 (2026-12-10): the coarse/fine model is gone.** A
drag snaps to a STEP shown and typed in the view's top row (8.9); the
Settings sub-menu lost "Default drag" and the two coarse multipliers, whose
preferences left the table (old values are not read), and its "Enable
coarse snapping while dragging" is now "Snap to the step". What follows is
the menu as built in October, kept as the record; 8.1, 8.2 and 8.5 are
updated where they list the settings.

**Built 2026-10-19 (`d59ba8850c`)**, after "173 all agree" (10:01). Where
the build differs from the design below: "Show handles" is one switch for
all the edit's handles in the view, and the same item (from the button or
Space) brings them all back -- underneath, it is applied to every handle
(`Gizmo::setHiddenInView`, beside the owner's `setVisibility`) rather than
through the container's `visible`, which the fillet and the chamfer drive
themselves; the coarse rows do NOT go grey with coarse snapping off, since
the preferences page does not either; Space opens the menu with no active
value too; the button's strips are as thick as the gaps between them (the
reporter 10:29, 10:34). Seen on the real screen by
`tests/gui/pd-edit-menu-in-view.py` (22 checks): the button and its place,
the menu's items, the six widgets writing their preferences at once with
the sub-menu staying open, "Show handles" off and on with Tab still
working, "Show preview" following the panel's box, Space, and the box's
new menu. NOT tested: keeping clear of an overlay (8.4) -- by the code
only.

Asked by the reporter 2026-10-18 21:48 - 22:09 (171) and 2026-10-19
08:32 - 08:48 (173), through the note-taker's queue. What was ruled:

- 171: the handle's context menu gets a "Settings" sub-menu holding the
  drag settings' widgets themselves -- a check box for an on/off, an edit for
  a number, a combo box for a choice -- "like the rest of the menus"; a
  change takes effect at once. Six of them; "Show interactive draggers" is
  left out. No right-button drag (dropped 22:04: the default fine/coarse is
  one of the settings).
- 173: an always visible MENU BUTTON at the top middle of the 3D view, or at
  the left of the top-middle label when there is one; like the view cell's
  menu button with its hover look, but as tall as a label; it keeps clear of
  overlay widgets as the cell button does, and so does the top-middle label.
  Its menu is the active handle's context menu, plus "Toggle handles" and
  "Show preview"; with no active handle, still the settings (and the two).
- 173, 08:48: "Toggle handles" and "Show preview" are for THIS VIEW ONLY.
  And a standing policy: keep several users editing in mind (browser
  clients of one served document, each in a view of their own); preferences
  are to become user aware later.

### 8.1 What exists (read in the source)

- The settings are live `MiscParams` with setters, under
  `BaseApp/Preferences/Gui/Gizmos`, read by `Gizmo.cpp` on every drag:
  `DelayedGizmoUpdate` ("Disable recompute while dragging"),
  `EnableCoarseSnap` ("Snap to the step" since 340), `FineSnapModifier`
  (Shift / Ctrl: "Hold for a tenth of the step"), and since 340 the steps
  themselves, `LinearDragStep` (mm, 0 = follow the zoom) and
  `AngularDragStep` (deg, 5) -- typed in the step label (8.9), not in the
  menu. Until 340 there were `DefaultCoarseDragBehavior` (Coarse / Fine),
  `CoarseLinearSnapMultiplier` and `CoarseRotationSnapMultiplier` (1 - 100)
  as well. Writing one through its setter is all "takes effect at once"
  needs; the preferences page shows the new value the next time it opens.
- A handle's menu is `OnViewValueSet::openMenu` filling a `QMenu` from the
  value's `MenuProvider` (`OnViewValue.cpp` 651); a value with no provider
  (the Box, Cylinder, Sphere) has no menu, and the right click does nothing.
- Widget menus exist: `PrefWidget::buildContextMenu` (`PrefWidgets.cpp`
  372-400), a `QWidgetAction` per entry. A widget in a `QWidgetAction` does
  not close the menu when changed, so several settings can be set in one
  opening.
- The cell's button: `ViewAreaMenuButton` (`ViewArea.cpp` 132-205), 16 px,
  three strokes, faint at rest, `paintChromeGround` when hovered; it slides
  clear of overlays in `ViewAreaCell::placeChrome` from
  `OverlayManager::covered()`, re-placed on `coverChanged`. The navigation
  cube does the same for a thing drawn in the view (`NaviCube.cpp` 1295).
- The labels are `EditableDatumLabel`s, Coin nodes placed by pixel:
  top-middle ones in a column from `TopMargin` down at the view's middle
  (`placeLabels`, `OnViewValue.cpp` 506).
- "Show preview" today (`MonitorProxy::onPreview`, `Utils.cpp` 1710) is
  NOT a view's display switch: it writes the global `PreviewOnEdit`
  preference AND pauses or resumes the feature's recompute
  (`setPauseRecompute`); off, the feature is recomputed into the document.
  The preview's display itself is per view already (shown in the edit's
  session, 2026-10-05).

### 8.2 The menu, one for all three ways in

One builder makes the menu, opened by the right click on a handle, by Space,
and by the new button -- so the three never differ:

1. The active value's own entries (its `MenuProvider`, as today), when there
   is an active handle or one was right-clicked.
2. A separator, then "Toggle handles" (check, this view) and "Show preview"
   (check, this view, only in an edit that has a preview).
3. "Settings" (sub-menu):

       [x] Disable recompute while dragging
       [x] Snap to the step
       Hold for a tenth of the step  [Shift v]
       Label background opacity      [  0 %]

   (since 340; until then "Enable coarse snapping while dragging", "Fine
   snap modifier", "Default drag [Coarse v]", "Coarse movement multiplier"
   and "Coarse rotation step (deg)" -- the step itself is the top row's
   now, 8.9)

   Each a `QWidgetAction` (check box; label + combo; label + spin box), the
   label text the preference page's. A change writes the preference through
   its `MiscParams` setter at once; the menu stays open. The coarse rows go
   grey while coarse snapping is off, as the page has them.

So the Box, Cylinder and Sphere handles get a menu: (2) and (3). The Space
key opens it with no active value too.

### 8.3 The button

- A `QWidget` child of the 3D view's widget, as tall as a label (the label
  font's height plus its padding, about 24 px at 100 %), square, the cell
  button's three strokes, faint at rest and on its chrome ground when
  hovered. Always shown while an edit has an `OnViewValueSet` attached to
  that view; gone when the set detaches.
- Opens the menu of 8.2 below itself on a left click (a tap).
- Placed: at the left of the first top-middle label, centred with it, a
  small gap between; with no top-middle label shown, at the top middle
  itself, `TopMargin` down.

### 8.4 Keeping clear of overlays (button and label together)

- The view's clear region is its rect minus
  `OverlayManager::covered(viewWidget)`, re-read on `coverChanged`.
- The top-middle column (labels and button) is centred on the clear
  region's middle rather than the view's; the button stays at the first
  label's left. Nothing moves when the clear part is narrower than the
  widest label plus the button (the cell button's "not worth going to").
- The column moves as one, so the button never parts from its label.

### 8.5 Per view, per user, per document (the 08:48 policy)

| Thing | Scope | Why |
|---|---|---|
| Handles shown / hidden | the view | ruled 08:48; the container is attached to the view's editing root already (per view edit) |
| Preview shown / hidden | the preference + the document | ruled 09:34, replacing 08:48: as the panel's check box (8.6) |
| Active handle, open label | the view | already: the set is attached to one view |
| The drag settings, and the two steps typed in the step label (8.9) | GLOBAL for now | they are preferences; a browser user changing one changes everyone's until preferences are user aware (later). Read and written through one accessor so that change is in one place |
| A length step that follows the zoom | the view | it is the power of ten the handle's size in that view is in: each view's label shows its own |
| The feature's recompute pause | the document | it is the document's object |

Hidden handles: the values stay -- Tab, typing, the menu and the top-middle
labels work as before; a value whose label goes beside its handle shows it
at the top middle while it is active, as there is no handle to stand by.

### 8.6 For the reporter

ANSWERED 2026-10-19 09:34 for a: "show preview should behave the same as
the task panel" -- the menu's "Show preview" is the panel's check box in
the menu: it writes `PreviewOnEdit` and, off, resumes the recompute
(`MonitorProxy::onPreview`); b falls away. "Toggle handles" stays this view
only. Under 174 `PreviewOnEdit` becomes a per user setting
(docs/UserSettings.md), but the recompute it resumes is the document's, so
a browser user switching it off changes what every viewer of the edit sees.

a. (as proposed before the answer) "Show preview" off in one view: the preview leaves that view, but the
   feature's recompute stays paused while the edit lasts (another view, or
   another user, may still be looking at the preview), so that view shows
   the base feature until the edit ends. Or should "off" also resume the
   recompute, as the panel's check box does today -- which is the document's
   state, every view's? Proposed: the menu's switch is the view's display
   only; the panel's check box keeps its present meaning.
b. Does the panel's "Show preview" check box follow the menu's switch in
   the edit's own view (one switch shown in two places), or stay the
   preference? Proposed: the panel keeps the preference (what a new edit
   starts with); the menu's switch is the view's, starting from it.
c. "Transparent preview": in the menu too? Proposed: no.
d. The button's look at rest: faint like the cell's, though always there?
   Proposed: yes.
e. Hidden handles and AtHandle labels as in 8.5? Proposed: yes.
f. Is "Toggle handles" also in the right-click menu of a handle (which
   then vanishes)? Proposed: yes, one menu everywhere; the button brings
   the handles back.

### 8.7 The browser (entry 172)

The button and the menu are Qt here; in the browser they are drawn by the
web client. The menu's content therefore wants to be data -- entries with a
kind (action, check, choice, number), a title, a value and a range -- built
once and turned into a `QMenu` on the desktop and into the client's menu in
the browser, each view (each user) its own. 172's sizing takes this up; the
desktop builder of 8.2 is written over that data from the start so it need
not be redone.

### 8.8 Tests (real screen, throwaway documents)

- The Settings sub-menu: each of the six widgets changes its preference at
  once, the menu stays open, and the next drag uses it (a fine-by-default
  drag moves by the base step).
- The button: shown in an edit with values, left of the top-middle label,
  opens the same menu as Space; with an overlaid panel over the top middle,
  button and label both clear of it, and back when it goes.
- Toggle handles in the edit's view: gone there, Tab and typing still work;
  any other view of the document unchanged.
- Show preview off in one view: the preview gone there, and still shown in
  any other view of the edit's session; the feature not recomputed.

### 8.9 The step label (register 340): BUILT

Asked through the note-taker (register 340, 2026-12-09/10): the step a
drag snaps to, shown and typed in the view, replacing the coarse/fine
model.

- **What a drag does.** A plain drag snaps to the step N; the fine snap
  modifier held (Shift, or Ctrl as set), to N/10. The dragger's own
  increment is N/10, so a drag never moves coarser than the fine snap.
  With "Snap to the step" off a drag moves freely by N/10 from where it
  began and the modifier changes nothing -- as it changed nothing with
  coarse snapping off before. `Gizmo::snapToDragStep`, `Gizmo::dragStep`.
- **The step.** A length handle's is `LinearDragStep`; 0 (the default)
  follows the zoom: the power of ten the handle's size in the view is in,
  per view -- what the old fine step was. An angle handle's is
  `AngularDragStep`, 5 deg by default (the old plain drag). Both are in
  base units, mm and deg, whatever unit they were typed in. A handle with a
  step of its own (`LinearGizmo::setValueStep`, a surface's weight 0.05)
  keeps it; no preference changes it.
- **The label.** An `EditableDatumLabel` the `OnViewValueSet` makes with
  the values' labels, in the view's editing root, so each view (each
  browser user) has its own. Shown while a value with a shown handle is
  active; it reads "Step 1 mm (zoom)", "Step 2 mm", "Step 5 deg" in the
  user's unit schema, and a handle's own step greyed ("Step 0.05"). It
  stands in the top row: right of the menu button, or right of the first
  top-middle label when there is one (the button stands at that label's
  left), in the band `clearMiddle()` keeps clear of overlays.
- **Typing.** A click opens it as a value's label opens: Enter or Tab
  writes the preference and closes it, Escape closes it as it was, the
  focus leaving writes what was typed. 0 and negative steps are refused --
  nothing written, the label stays open with the step it had, selected; an
  absurd one is accepted, it is the user's number. Emptied, a length step
  follows the zoom again. Its right click: "Type a step" and "Follow
  zoom". A handle's own step takes no typing.
- **Who it changes.** Someone who had "Default drag" set to Fine had the
  fine step as a plain drag and the coarse one with the modifier; now a
  plain drag is N and the modifier N/10. No mapping: old values are
  ignored, as ruled. The Part / Part Design preferences page has the two
  steps in place of the three removed rows.
- **Tests.** `tests/gui/on-view-step-label.py` (17 checks): hidden with no
  active value; the length's label, its place right of the button, 10x the
  step at 10x the zoom; "2", "1 in" (25.4 stored), "0" and "-3" refused,
  Escape, "Follow zoom", emptied; a plain drag at step 2 writes multiples
  of 2, with Shift multiples of 0.2; the Settings rows; the revolution's
  "Step 5" and its drag in multiples of 5; the surface's weight's own step,
  not typed. `pd-edit-menu-in-view.py` and `serve-handle-touch-browser.py`
  follow the new rows (the phone taps "Snap to the step" off where it chose
  "Default drag: Fine").
- **Not seen.** The step label in a browser: it is a scene node, so the
  page draws it, and a tap should reach it as a click on a value's label
  does -- neither is tested yet. Its right click there has no menu of its
  own (the right-press filter is the desktop view widget's).

## 9. In the browser (entry 172): SIZED, NOT BUILT

Asked 2026-10-18 22:13 - 22:18: "implement all the partdesign on view edit
in browser. test in real browser"; touch in scope, a long press on a handle
opens that handle's menu; hover exists in the browser; the task panel is
there already; after the ThunderealCAD merge, on its LinkVibe branch.

### 9.1 What the browser has already (read in the source, not yet seen)

- The handles reach the browser. A gizmo container sits in the edit
  viewer's editing root (`Gizmo.cpp` 1347-1364), which the serve source
  publishes as overlay 7 tagged with the edit's session
  (`SceneServeSource.cpp` 463-499, 857-904); the wasm draws the overlays of
  its own session (`wasm/main.cpp` 181-192).
- A drag can reach them. While a client edits, its left press, release and
  hover moves go up as raw `'E'` input frames (`main.cpp` 4777-4806,
  5424-5474, 5526-5535) and are replayed as SoEvents into that client's
  `MirrorViewer` (`SceneServeSource.cpp` 673-696, `MirrorViewer.cpp`
  606-702), where Coin's draggers take them as on the desktop. Gizmo hover
  is a server-side `SoLocation2Event` callback, so it rides the same moves.
- The labels reach it. An `EditableDatumLabel` is an `OnViewEntry`
  (`EditableDatumLabel.cpp` 101-104), announced to the client with its
  anchor (`SceneServeSource.cpp` 981-1034) and drawn by `web/src/onview.tsx`;
  a tap focuses it, keys go to the focused entry's box -- the sketcher's
  path, which the PartDesign labels share.
- The task panel is mirrored (`Fw/FwPanelMirror`, `web/src/widgets/panel.tsx`
  453-655): the spin boxes, check boxes, combo boxes and lists the PD panels
  use are all among its kinds.
- The scene's context menu is a server `QMenu` described to the client and
  triggered back (`SceneContextMenu.cpp` 139-160, 693-830); a right click
  asks for it (`main.cpp` 2097-2105).
- Each connection has its own `MirrorViewer` (`SceneServeSource.cpp`
  556-624). The edit session is SHARED by default (`PerViewEdit` off,
  `Document.cpp` 845): every client sees the edit's handles; with
  `PerViewEdit` on, only the one that began it.

### 9.2 What is missing

| # | Gap | Where | Size |
|---|---|---|---|
| 1 | Nothing of it seen in a browser: handles drawn, dragged, hovered | -- | a first test |
| 2 | Coarse / fine snapping reads the host's keyboard (`QApplication::queryKeyboardModifiers`), not the replayed event's | `Gizmo.cpp` 724, 1039 | small |
| 3 | The value set's keys (Tab, Enter, digits, Space, Escape cancelling a drag) and the right click on a handle come through a Qt event filter on the view's widget; a mirror has no widget, so none of them run | `OnViewValue.cpp` 413-418, 893-1030 | medium: take them from the viewer's SoEvents instead, one path for both |
| 4 | The handle's menu is `QMenu::exec` on the host | `OnViewValue.cpp` 651-679 | medium: the scene menu's ops carry it; the server's menu at a point returns the handle's menu when a handle is under it |
| 5 | 171's Settings widgets (check, choice, number) in a described menu: the description has actions and checks only | `SceneContextMenu.cpp` 139-160 | medium; the data of 8.7 |
| 6 | Tool tips are `QToolTip` on the host | `Gizmo.cpp` 261-318 | small: an on-view hint |
| 7 | Right button: the client keeps it (and the middle button, the wheel) for its camera | `main.cpp` 4684-4687 | small: a right CLICK goes to the menu of 4; a right DRAG stays the camera |
| 8 | Touch sends no input frames at all; the long press is off while editing | `main.cpp` 5919+, 5836 | large: see 9.3 |
| 9 | 173's button drawn by the web client, opening the menu of 4 | web | medium |
| 10 | The mirror maps its button code 2 to Coin's BUTTON2 but Qt's middle button; FreeCAD's BUTTON2 is the right one, which the handle menu waits for | `MirrorViewer.cpp` 635-654, `Gizmo.cpp` 389 | check when 7 is done |

### 9.3 Touch

The client must know, at the finger's first touch, whether it is on a handle
(then the finger drags the handle and its moves go up) or not (then it
orbits, as now). A round trip per touch is too slow for that decision, and
the client draws overlay 7 itself, so it has the handles' triangles: the
client's ray pick (`pickScene`, `main.cpp` 1337, scene draws only) is
extended to overlay 7. Then:

- a finger down on a handle: press, moves and release go up as for the
  mouse (no camera);
- a tap on a handle: the press and release, which make it active;
- a hold on a handle (the scene menu's hold, 350 + 500 ms): the handle's
  menu (9.2 #4), the loupe first as anywhere;
- the fine step: no Shift on a phone, so the Settings sub-menu's "Default
  drag" (171), as the reporter said at 22:04;
- typing: the label's own box, with the phone's keyboard, as the sketcher's.

### 9.4 Several users (the 08:48 policy)

Shared by default, an edit's handles and its active value are one for every
client of the document, as its task panel is (`ThinClient.md` 1695-1708):
one user making a value active makes it active for all. Per view state
(8.5) needs one value set per view: a larger change, and only where
`PerViewEdit` is on.

### 9.5 For the reporter

a. Several users in a shared edit: one active value and one set of handles
   for all, as the one task panel? Proposed: yes for now; per view value
   sets only with `PerViewEdit` on, later.
b. A right drag in the browser stays the camera's, a right click on a
   handle opens its menu? Proposed: yes.
c. "Test in real browser" on this Windows box: the browser tests drive
   Chrome through `node` + `puppeteer-core` (`tests/gui/*-browser.py`), set
   up on Linux only so far. It needs `puppeteer-core` installed beside a
   local Chrome here. Proposed: yes, in a tools directory, not in the repo.

a ANSWERED 10:01: "entry 172 shall be anwsered by 174" -- whose settings
apply among several users is docs/UserSettings.md (the edit's initiating
user in an edit, the view's user out of one). The active value and the
handles stay with the edit's session as 9.4 says: shared unless
`PerViewEdit` is on.

173 (8.6 c-f) ANSWERED 10:01: "all agree" -- sec 8 is decided as written.

c ANSWERED 09:34: yes -- and it was already there: `puppeteer-core` against
the installed Chrome has lived in `D:\works\sw\viewer-harness\ppenv` since
2026-09-12 (outside the repo). "Can windows do browser test off screen?":
yes, seen 2026-10-19 -- a headless Chrome (swiftshader, no window) on a
served pad + fillet, the fillet entered from the page
(`window.fcviewerEdit`, which needs an invitation grant or it is refused
"ViewOnly"), drew the top-middle label "Radius 2 mm", the preview and the
handles (`viewer-harness\probes-2026-10-19\pdedit3\2-edit.png`). So 9.2 #1's
drawing half is seen; dragging is not tried yet. Under swiftshader CDP
input can starve on a populated scene (the harness README), so a drag test
synthesizes its events or runs a headful Chrome when it must.

### 9.5a Seen in a real browser (entry 189, 2026-10-19 evening)

Entry 189 (the reporter, 18:04): "have you implemented all corresponding on
view edit on browser? if not, new request to sync that" -- 172 widened to
everything the desktop edit gained since. The user, 18:2x: "After that do
189 with real browser". Step 1 of 9.6, a HEADFUL Chrome (real GPU; CDP
input starves under swiftshader) driven by
`viewer-harness\drive-pdedit-drag.js` on the served pad + fillet, the edit
entered from the page, the server logging the fillet's radius as it
changes (`viewer-harness\probes-2026-10-19\drag3`):

- Seen working: the handles drawn (the radius arrows, the preview's
  outline), hover highlights the arrow, and a mouse drag of an arrow
  changes the radius live, 2 -> 7 mm in ten moves of 4 px.
- Found: the top-middle label ("Radius 2 mm", drawn as a datum label in the
  scene) is under the web client's tool bars at 884 x 549; at 480 x 380
  with the bars collapsed it showed. `clearMiddle()` knows the desktop's
  overlays only.
- Found: a drag of the arrow seen end-on (the top edge's, pointing at the
  camera) took the radius to 0, and the recompute failed "Fillet radius
  must be greater than zero". The drag clamps to the box's minimum, 0 for
  the radius; the desktop clamps the same way, so it is not the browser's.
- No on-view entry is announced to the client in a PD edit
  (`fcviewerOnView` empty): typing a value in the browser has no path yet.
- 9.2 #2 BUILT and seen (r143, `drag7`/`drag8`): the fine-snap modifier is
  read from the event the dragger is handling, which carries the client's
  keys, not from the host's keyboard. The same drag from the page: plain
  2 -> 2.5, 3.5, 4.5, 5.5, 6.5, 7 (the coarse step); with Shift held
  2 -> 2.6, 3.6, 4.5, 5.7, 6.7, 7.1.
- 9.2 #3 BUILT and seen in part (r143, `keys1`): a key frame no on-view
  entry has is offered to the value set shown in that mirror
  (`OnViewValueSet::takeViewerKey`): Tab and Shift+Tab move the active
  value, Escape cancels a drag or leaves no value active, and their
  releases are taken too. Seen: Tab made the radius active (the arrows
  green), Escape left none (red). Space (the menu), Enter and digits (the
  label's box) are NOT taken for a mirror: each opens a widget on the
  host's screen. They come with #4 and with the labels as entries.
- The desktop unchanged: the on-view set and the menu test green on r143.
- 9.2 #4 and #5 BUILT and seen (r144, `menu1`): a right click in the page
  on a handle under the pointer opens that handle's menu, built by the
  set (`OnViewValueSet::buildViewerMenu`) ahead of the edit's and the
  view's -- the fillet's "Default radius / One radius / Two radii /
  Remove", "Show handles", "Settings". Its entries are a new kind,
  `onView`, which an editing client may run. The Settings rows are
  described as their controls (`widget`: check, choice, number) and set
  to the value the client sends; the menu stays open as a desktop menu
  does for a widget. Seen: "Enable coarse snapping" unticked from the page
  wrote the preference (True -> False) and the menu stayed, the tick gone.
  "Show preview" is absent in a browser-started edit, as the panel's own
  preview box is. #7 and #10 needed nothing: the client's right click
  already asks for the scene menu, and the hover that names the handle
  rides the left-button moves.
- The top-middle label clear of the web tool bars, BUILT and seen (r145,
  `label1`): the page tells the host what its tool bars cover of the view
  (the `view.covered` op, `web/src/covered.ts`) while it edits, on
  entering the edit and on any resize; a mirror keeps it
  (`ViewerContext::coveredRects`), and in a view with no widget the
  column goes below what covers its middle. Seen: "Radius 2 mm" under the
  fourth bar at 884 x 549, where it was hidden. The desktop's placement
  unchanged.
- Typing in the browser BUILT and seen (r146, `type1`): Enter or a digit
  from the page opens the active value's label, as on the desktop. On a
  mirror the label's box is built unshown and streamed to the page as an
  on-view entry (EditableDatumLabel, the sketcher's path), which then has
  the keys; the set's filter on the box takes Enter, Tab and Escape as on
  the desktop. A closed label gives the keys back to the set. Seen: Tab,
  "5", Enter from the page -- the page's box read "5 mm", the radius 2 -> 5,
  the box open after Enter with the value selected, as the desktop's. (Since
  1110 Enter closes it, here as on the desktop.)
- 159 in the browser BUILT and seen (r147, `click1`): a mirror hands its
  left press and release to the sets shown in it ahead of the scene
  (`OnViewValueSet::viewerLeftButton`), which apply the desktop filter's
  rule: a click on no handle leaves no value active. Seen: Tab made the
  radius active (green), a click on nothing left none (red).

- 9.2 #9, 173's menu button in the browser, BUILT and seen (r151,
  `button1`): in a view with no widget the set works out where the
  desktop's button would stand -- at the first top-middle label's left,
  below what covers the view -- and the `view.covered` reply tells the page
  (`menuButton`: x, y, side); the page draws it (`web/src/onviewbutton.tsx`,
  three strips) and its click asks for the edit's menu with no handle
  (`contextMenu` {onViewButton}). Seen: the button at the label's left
  under the tool bars, its menu "Show handles", "Settings".
- 9.2 #6, the handle's hint in the browser, BUILT and seen (r154,
  `hint1`): Qt asks a desktop view's widget for a tool tip; a view with no
  widget has nobody to ask, so the handle keeps Qt's wait itself
  (`SH_ToolTip_WakeUpDelay`) and gives its hint to the view
  (`ViewerContext::setHint`). A mirror pushes it to its client
  (`{"op":"hint","text":...}`, an empty text when the pointer is off the
  handle again), and the page shows it at its own pointer
  (`web/src/hint.tsx`); a press or a right click hides it there, as a
  desktop tip goes at a click. Seen: resting on the radius arrow, the two
  lines "Drag to change the value; click to type it. / Right click for the
  menu." below and right of the pointer; none at once, none after moving
  off. tests/gui/serve-handle-hint.py; the desktop's tip unchanged
  (fillet-handle-click-in-view.py).

### 9.5b A failed drag goes back (the user, 2026-10-19)

Asked about the radius dragged to 0, the user first said "drag refuse if
it goes to zero" (built as such in r148), then: "how about instead of
zero refuse, just auto revert to the last working value. Do not go through
the normal undo stack, as the whole drag may continue multiple working
step, but the whole drag is one transaction" -- "if failed, I mean".

BUILT (r150), for every value with a handle, desktop and browser alike:
the set keeps, for the drag in progress, the last value of the dragged
box that recomputed (the value it starts from first). Each recompute of a
PartDesign panel reports whether it failed
(`TaskFeatureParameters::recomputeFeature` ->
`OnViewValueSet::featureRecomputed`); a failure writes the box back to
the last working value, which its owner writes as any change, inside the
drag's step -- the step stays open until the recompute a write schedules
has run (`closeStep`). A finished drag's last recompute, which comes after
the release, is watched too; with recompute off while dragging that is
the only one, and a failure goes back to where the drag began. The zero
refusal is gone. Seen in fillet-undo-steps-in-view.py: a drag 1 -> 0.5,
then one far past zero -- "0.00 mm failed, back to 0.5" in the log three
times, the radius 0.5, the fillet valid, the drag one undo step.

WITH ITS TURN (notes' call, 2026-11-29): what goes back is the last
working STATE, the value and the turn together. A drag past a value's
start turns the feature (entry 170, `Gizmo::reverseIfPast`), and a Pad's
arrow walked a pixel at a time over its start wrote 0.0 turned; the
failure gave back the last working length, 0.1, and left the turn on --
0.1 the other way, a shape that had never recomputed as working (valid
there by luck; on a feature whose two ways differ it need not be). The
set keeps the last working state signed as the drag goes, negative where
the drag had turned the feature, and the gizmo's value filter (the hold,
`heldDragValue`) is handed the signed value before the turn is taken from
it. A failed recompute puts the turn back (`Gizmo::toggleTurn`) with the
length. No gizmo writes more than its value and that turn per move
(checked: Pad/Pocket, Revolution/Groove, Hole, Helix, Draft, Thickness
have the turn; the dress-ups and the rest write their value only).

What the user sees at a failing zero: the pad held at 0.1 the way it was,
the stop-sign cursor (entry 143); the pointer on into the turned lengths
and the turn is taken where they work. A move over the start ends the
hold -- the value there is a new one, the other way, and is tried; if it
fails too it goes back again, turn and all. A drag that never turns is
held as before, while the pointer stays past the value that failed.
Tested: `drag-measures-the-pointer.py`, "a Pad walked a pixel at a time
over its start" (the coarse snap off for it: snapped to 0.5 a turned -0.0
is written 0, unturned).

### 9.6 Order of work

1. See it: a served fillet edit in Chrome on this box, dragged with the
   mouse; write down what works (9.2 #1). A trace on the first build if a
   drag does not take.
2. #2 and #3: the snapping modifiers and the value set's keys from the
   viewer's events -- desktop behaviour unchanged, tested by the existing
   set, then in the browser.
3. #4, #5, #7, #10: the handle's menu in the browser, with 171's widgets
   (after 171 is decided and built on the desktop).
4. #6 hints, #9 the button (after 173).
5. 9.3 touch, tried with Chrome's touch emulation and, if the reporter has
   one at hand, a phone.

## Sources

1. SolidWorks, FilletXpert Change PropertyManager:
   https://help.solidworks.com/2018/english/SolidWorks/sldworks/HIDD_FILLET_MGR_EDIT.htm
2. SolidWorks, Variable Size Fillet:
   https://help.solidworks.com/2016/English/SolidWorks/Sldworks/r_Variable_Size_Fillet.htm
3. Fusion, Create a fillet:
   https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-FILLET-SOLID.htm
4. Autodesk forum, variable radius fillet point via slider (2017):
   https://forums.autodesk.com/t5/fusion-360-ideastation-archived/variable-radius-fillet-move-point-via-slider/m-p/7033813
5. Inventor, About Direct Manipulation of Objects:
   https://help.autodesk.com/cloudhelp/2026/ENU/Inventor-Help/files/GUID-B77F3FAC-5837-4C06-823A-735DB508248B.htm
6. Onshape, Fillet: https://cad.onshape.com/help/Content/PartStudio/fillet.htm
7. Onshape, Sketch Fillet: https://cad.onshape.com/help/Content/sketch-tools-fillet.htm
8. Siemens, variable radius points by percent arc length:
   https://support.sw.siemens.com/en-US/okba/PL8015439/The-variable-radius-points-cannot-be-specified-by-percent-Arc-Length-of-each-edge/index.html
9. Creo, To Edit Round Geometry:
   https://support.ptc.com/help/creo/creo_pma/r13/usascii/part_modeling/flexible_modeling/to_edit_round_geometry.html
10. Creo Direct, To Edit a Round:
    https://support.ptc.com/help/creo/creo_dma/r7.0/usascii/dma/direct_modeling/to_edit_rounds.html
11. CATIA V5 tutorial, Variable Radius Fillet:
    https://www.staff.city.ac.uk/~ra600/ME2105/Catia%20course/CATIA%20Tutorials/prtug_C2/prtugbt0609.htm
12. IBM support, APAR HD54873 (double-click a variable fillet's radius
    value): https://www.ibm.com/support/pages/apar/HD54873
13. PTC Community, variable round (2008 forum answer, "add radius"):
    https://community.ptc.com/creo-modeling-questions-5/variable-round-chamfer-38079
