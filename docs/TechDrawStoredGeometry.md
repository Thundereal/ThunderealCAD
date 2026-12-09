# TechDraw stores what it projected

Status: built, 2026-09-07, on `LinkVibe`.

Until now a TechDraw view kept nothing of what it drew.  The projected
edges, vertices and faces -- and a section's cut faces -- lived in
`GeometryObject`, a transient member, and the only way to get them back
was to make them again.  So every time a drawing was reopened,
`DrawPage::onDocumentRestored()` called `updateAllViews()`, which called
`recomputeFeature()` on every `DrawViewPart` on the page, which ran the
boolean cut (for a section), HLR, and face finding, to arrive at exactly
the picture that had been on the screen when the file was written.

This document is the change that stops that: **the projection is written
into the document, and a restored page draws it instead of rebuilding
it.**

## 1. What was there before, and what was not

- `DrawViewPart::m_geometryObject` -- transient.  Edges, vertices,
  faces, all rebuilt on every recompute.
- `DrawViewSection::m_cutShape`, `m_cutShapeRaw`, `m_cutPieces`,
  `m_preparedShape`, `m_sectionTopoDSFaces`, `m_tdSectionFaces` -- all
  transient, all rebuilt (`docs/TechDrawPortAndSection.md` sec 31.1 says
  so outright: "Transient, like the shapes: they rebuild on
  recompute/restore").
- `DrawViewDimension::SavedGeometry` (`Part::PropertyTopoShapeList`) --
  the one thing a view already stored, and it stores a *dimension's*
  reference geometry, not the projection.
- `DrawViewPart::UnderlayImage` -- the shaded raster underlay is
  persisted (sec 26 of the port doc), which means the *picture* survived
  a reload but the geometry under it did not.

So: no, TechDraw did not store its section geometry, or any other
projected geometry.  It stored a raster of it.

## 2. What is stored now

One property on `DrawViewPart`, inherited by every view that projects --
section, detail, projection-group item, broken view:

    ProjectedGeometry   TechDraw::PropertyProjectedGeometry
                        Prop_Output | Prop_Hidden

`Prop_Output` for the reason `UnderlayImage` has it: the value is
derived state written back by the thing that produced it, and writing it
must not touch the view, or every projection would schedule the next
one.

The property holds

- the **projected edges**, in the order the view numbers them, each as
  the `TopoDS_Edge` it carries plus the attributes `BaseGeom` keeps
  beside it: geometry type, class of edge, HLR visibility, reversed,
  `ref3D`, the source element name and the projected edge's own name
  (`docs/TopoNamingEnhance.md` sec 8.5), cosmetic flag, source and
  source index, cosmetic tag;
- the **projected vertices**, in order: point, visibility, centre-mark
  and reference flags, cosmetic tag, the source names and the vertex's
  own name (sec 8.6.1);
- the **projected faces**, in order: the edges of each bounding wire,
  flattened, with the count per wire, plus the face's source names and
  its own name;
- the **centroid** the projection was made against
  (`DrawViewPart::getOriginalCentroid`), which nothing else stores;
- the **cut faces** of a section (`m_sectionTopoDSFaces`), which is what
  the cut surface is drawn and hatched from.  Empty for every other kind
  of view.

The curves travel as a BRep file of the property's own -- one compound
of three: the edges, the face-wire edges, the cut faces -- because that
is the only form that round trips a projection exactly.
`BaseGeom::baseFactory()` reads an edge back into the same subclass with
the same derived values HLR gave it, which is the same call the
projection itself makes.  Everything an edge does not carry is an XML
record beside it, one per element **in the view's own order**: that is
what keeps `Edge3` the same `Edge3` after a reload, which the whole of
the naming work (T3) depends on.

### 2.1 Where it is captured

Where the geometry is complete, and nowhere else:

- `DrawViewPart::onFacesFinished`, after `postFaceExtractionTasks()` --
  so the capture includes the cosmetic vertexes, cosmetic edges and
  format names `postHlrTasks` added, and the centre lines that had to
  wait for faces;
- `DrawViewPart::onHlrFinished`, in the branch where no face finding
  will run at all (`CoarseView`, or faces switched off).

`DrawViewSection` overrides `captureGeometry()` to put
`m_sectionTopoDSFaces` in beside the projection.

### 2.2 Where it is put back

`DrawViewPart::onDocumentRestored()` builds a `GeometryObject` from the
property and installs it, restores the centroid and the bounding box.
`DrawViewSection` additionally rebuilds `m_tdSectionFaces` from the
stored cut faces with `makeTDSectionFaces` -- a face walk instead of a
boolean.

The restore refuses rather than guesses.  If the stored edge count does
not match the record count, or an edge does not read back through
`baseFactory`, nothing is installed and the view projects the way it
always did.  A stored format newer than this build reads is skipped the
same way.

## 3. Losing the rebuild on restore

`DrawPage::onDocumentRestored()` called `updateAllViews()`
unconditionally (under `canUpdate()`).  It now calls
`updateAllViews(true)`, and the first loop -- the one that recomputes
every `DrawViewPart` -- skips a view when `canReuseStoredGeometry()`:

    m_geometryFromStore && !m_restoredOutOfDate && !isTouched()

The second loop is unchanged: dimensions, balloons, hatches, leader
lines and the rest are still recomputed, because what they derive
(measurement points, hatch line sets) is transient and cheap, and it is
read off the restored geometry.

**`m_restoredOutOfDate` is read in the view's own `onDocumentRestored`,
not in the page's.**  `Document::afterRestore` walks objects in
dependency order and purges the touched flag as it goes, so by the time
the page is reached its views have already lost the "I was written out
of date" mark that the file carried (`Touched="1"`,
`Document.cpp:1918`).  The view reads it first, because the page depends
on its views and is therefore restored after them.

### 3.1 The other view that projected on restore

`DrawProjGroupItem::onDocumentRestored()` did not go through the page at
all: it called `DrawView::onDocumentRestored()` -- skipping
`DrawViewPart`'s -- and then ran its own `execute()` outright, so every
item of every projection group re-projected on restore whatever the page
decided.  It now calls `DrawViewPart::onDocumentRestored()` and returns
when the projection came back with the document; the `execute()` is the
fallback for when it did not.

### 3.2 The switch

`TechDraw/General/StoreProjectedGeometry` (default **on**),
`Preferences::storeProjectedGeometry()`.  Off, a view stores nothing and
a restored page rebuilds exactly as it always did -- which is also how
the before-and-after in section 4 is measured in one build.  A document
written with it on and opened with it off simply reprojects and then
overwrites what it stored.

### 3.3 The dimensions still have to be told

`updateAllViews()` has always had two loops: the part views, which
project, and then everything derived from them -- dimensions, balloons,
hatches, leader lines -- which is recomputed with `overrideKeepUpdated`.
The second loop is now `updateDerivedViews()`, and the restore runs it
even when the page may **not** update, provided some view brought a
projection back.  What those views hold is transient and cheap, and it
is read off the projected geometry, not off the model -- so this is not
the page following the model, it is the restore finishing.  Without it,
a page with `KeepUpdated` off comes back drawn (which is new) with every
dimension reading zero (which would be new and wrong).

## 4. Measured (2026-09-07)

Two probes, both under the GUI harness (`run_cdb.ps1 -StartupScript`,
`docs/TopoNamingEnhance.md` sec 8.0), scratchpad scripts in keeping with
the probe convention.

**It comes back element for element.**  A 40x30x20 box with a 12mm hole
through it, a base view, a section through the hole, and a dimension on
`Edge0`:

    built   view (5 edges, 7 vertices, 2 faces), section (10, 8, 4)
    saved   31754 bytes, closed, reopened
    at the instant open() returned, before any thread could run:
            the view already had its (5, 7, 2)
    reload  the same counts, the same six element names, the same
            vertex and face names, the dimension still 30.000, the
            section still 2 cut faces
    verdict identical = True, for the view and for the section

**And it comes back where nothing is allowed to project.**  The same
document with `KeepUpdated` off, which is the page saying it may not
follow the model: the restore recomputes nothing, so geometry that is
there can only have come out of the file.  Identical again, cut faces
included.  (This is also the case that made
`updateDerivedViews()` necessary -- see 3.3.)

**What it costs, and what it saves.**  A 200x120x20 plate with 84 holes,
a base view (88 edges, 256 vertices, 85 faces) and a section (40, 28,
14), measured twice in one build by flipping the preference of 3.2 --
which makes the second run exactly the old behaviour:

                          stored          not stored
    file                  94736 bytes     76338 bytes   (+18398, +24%)
    open() returns        0.282 s         0.249 s
    page fully drawn      0.001 s         0.542 s

The last row is the point: with the projection stored, the page is drawn
when `openDocument` returns.  Without it, the cut, HLR and face finding
run again after the open and the page fills in half a second later --
for a model that takes 4.7 s to build from scratch.  The file cost is
about 35 compressed bytes per stored element.

**And it draws the same drawing.**  The counts and the names are one
thing; what reaches the paper is another.  The same page, exported with
`TechDrawGui.exportPageAsSvg` straight off the stored projection and
again after being forced to project the whole page: **the same 290313
bytes, the same 705 path elements, the same path data**.  The two files
are not byte-identical -- the vertex dots come out in a different order
within the scene, because a rebuild recreates those items -- and that
raised the obvious question, which was then asked of the geometry
instead of the paper:

    from the store           256 verts, 88 visible edges
    projected again          256 verts, 88 visible edges
    view    same vertex order = True, same edge order = True
    section same vertex order = True
    projection vs projection: same order = True

So the numbering a stored projection comes back with is the numbering a
fresh projection of the same shape produces, element for element; the
SVG difference is the exporter's scene order and nothing else.

## 5. What this does not do

- **The 3D shapes are still transient.**  A section's `m_cutShape`,
  `m_cutPieces` and `m_preparedShape`, and a detail's `m_detailShape`,
  are not stored.  Nothing that *draws* needs them; the first real
  recompute rebuilds them as before.  A detail view on a section draws
  from its own stored projection, so it does not need its parent's cut
  either.
- **Nothing is deduplicated across views.**  Two identical views store
  two copies.
- **The stored projection is never consulted by a recompute.**  It is
  read when the document is opened and, since sec 6, when an undo or a
  redo puts it back; any recompute overwrites it.

## 6. An undo puts the projection back (user, 2026-10-31)

Found by `tests/gui/td-model-interleave.py` and `docs/MultiViewEdit.md`
sec 12.10: after an undo of a change to the model, the drawing showed the
model from before the undo. The user's ruling: an object must not keep
what it shows outside its properties -- that is a design error, and it is
corrected here, not worked around.

### 6.1 What was kept where

Measured on a box drawn by a part view, its length changed from 15 to 20,
recomputed, undone, redone; after each step a copy of the document was
reopened with the page not updating, which draws from `ProjectedGeometry`
alone:

    after              model   view draws   ProjectedGeometry holds
    build              15      15           15
    edit + recompute   20      20           20
    undo               15      20           15
    redo               20      20           20

Log on and log off alike. The projection was in a property all along, and
the undo put it back; the view read it at a file's open and never again.
What TechDraw kept outside its properties came in four kinds:

- **What a view draws** -- the projection, in `m_geometryObject`. Stored
  (sec 2); not read back after an undo.
- **What is measured off it** -- a dimension's points (`m_linearPoints`,
  `m_arcPoints`, `m_anglePoints`), which its value is read from. Made by
  `execute()` and nothing else. (Hatch line sets look like this and are
  not: `m_lineSets` holds the pattern read from its file, a function of the
  hatch's own properties, and the lines are trimmed to the face each time
  they are read.)
- **The 3D shapes a view keeps for the views made from it** -- a section's
  cut (`m_cutShape`, `m_cutShapeRaw`, `m_preparedShape`, the frames), a
  detail's piece (`m_detailShape`), a complex section's aligned shape.
  Never drawn; empty after an open, and after an undo still the shapes of
  the state the undo left.
- **Machinery** -- watchers, progress, waiting flags, held errors. Not
  state, and left alone.

### 6.2 What the log pays for the store

The plate of sec 4 (200x120x20, 84 holes), a base view and a section,
precise HLR under the GUI harness, the height changed three times with a
recompute after each, measured with the store on and with it off
(scratchpad `logcost_probe.py`):

    per step                    store on          store off
    values added                8-9               5
    their raw size              440-522 KB        172 KB
    the log's growth            5.6-20 KB         1.5-1.8 KB
    recompute, cut and project  0.46-0.73 s       0.48-0.56 s

The two `ProjectedGeometry` values of a step are 91 KB and 42 KB raw, 4.0
and 3.0 KB in the log, and the BRep beside them -- the curves, an
attachment of the value -- 133 KB raw and 8 KB in the log; the values of
the step before are rewritten as reverse deltas against them, 31 to 360
bytes each (`docs/TransactionLogJournal.md` sec 23.2). Net, on this page,
**the store costs the log 4 to 8.5 KB a recompute, 19 KB on the first**,
three to six times what the step costs without it.

They were logged as input, not derived (the op's `derived` 0, the tier
`durable`): the projection is written when its thread is done, after the
recompute has returned, in an implicit step of its own -- one that rides
with the user step before it, which is what makes an undo take it back --
and the log's rule reads a value as derived only while its owner's
`execute()` runs. So it stayed as long as the log.

Ruled derived (user, 2026-11-01; journal sec 10.2): `captureGeometry()`
writes under `App::TransactionDerived`, and the op is `derived` 1 in the
`cache` tier, evictable under its budget. The same three steps measured
again: the durable tier ends at 17 KB where it ended at 48 KB, the cache
tier holding the rest (46 KB). An undo within the steps kept in memory is
as before; one from the log restores the projection while the cache holds
it, and touches the view to recompute once it does not.

### 6.3 An undo draws what it put back

- **`DrawViewPart::onChanged`** -- `ProjectedGeometry` written while the
  document performs an undo or a redo sets `PendingTransactionUpdate`.
  (`DrawViewSection::onChanged` passed its changes to `DrawView`, past
  the part view, and so never got here; it goes through `DrawViewPart`
  now.)
- **`DrawViewPart::onUndoRedoFinished`** -- once the transaction is done:
  every thread still making the view's result is stopped
  (`abortMaking()`: the projection, a section's cut, a detail's piece, a
  complex section's alignment -- each of them was of the state the undo
  left), the stored projection is installed as at a file's open, and the
  view and what is drawn on it are repainted. Nothing stored to install
  leaves the view to recompute.
- **`DrawViewPart::resultInProperties()`** -- true while the preference
  stores the projection (`d88b86df28` made it false) and no thread is
  making one. A view caught projecting is one whose stored projection may
  be older than its inputs, and `addResultsNotKept` now also sets
  `PendingTransactionUpdate` on what it picks, so a view the undo did not
  write, but whose inputs it did, has its threads stopped too, rather than
  finishing after the undo and drawing -- and storing -- the state taken
  back.

So an undo of a step whose projection had finished leaves the view drawn
right and clean, and so does an undo made while the step's projection is
still running: what is stored is then the projection of before the step,
which is the state the undo leaves.

### 6.4 The shapes kept for the views made from a view

A section keeps its cut (`m_cutShape`, `m_cutShapeRaw`, `m_cutPieces`,
`m_preparedShape` and their frames), a detail its piece, a complex section
its aligned pieces. They were not stored, and after an open the detail
said its base had no shape, and after an undo it used the cut of the state
the undo took back. As first corrected (`211e5a97f3`) a view that
installed a stored projection dropped them, and a section or detail that
found them missing had its base recompute. That is replaced by storing
them (sec 8).

The detail tells the sections made from it when its piece is made, as a
section tells the views made from it when its cut is (`postSectionCutTasks`).

### 6.5 What is measured off a view

A dimension's points are worked out when they are read, and kept until
the view's geometry or a property of the dimension changes:
`GeometryObject::stamp()` changes with every change of the edges, vertices
or faces and differs between any two geometry objects. `execute()` keeps
what writes -- repairing references by name and by geometry, which writes
`References2D`, `SavedNames` and `SavedGeometry` -- and measures last;
`measure()` is the measuring alone, which the extent and landmark
dimensions have their own of. The landmark keeps writing its reference
vertices and tags in `execute()`. `DrawViewDimension::resultInProperties()`
is gone: what it shows is read off properties and the view's stored
projection.

### 6.6 A view that waited for a cut was not recomputed

Found on the way, on the base build as on this one: a detail of a section
was empty after the recompute that made it. The detail recomputes while
the section is still cutting, finds no cut, and waits;
`postSectionCutTasks` then calls its `recomputeFeature()` -- which skips
it, as nothing of it is touched (`OptimizeRecompute`,
`Document::_recomputeFeature`). It drew at its next recompute of its own,
from the cut before. The section now has it recomputed the way a view has
its balloons recomputed (`enforceRecompute()` under `NoTouch`), and so
does a detail for the sections made from it.

### 6.7 What this does not do

- **A projection running from an earlier recompute** when a later step,
  never recomputed, that changed the view's inputs is undone: the thread
  is stopped and the stored projection drawn, which is of before that
  earlier recompute, and nothing marks the view. Each step of an undo run
  is taken under a guard of its own, and the step that finds the view no
  longer projecting puts back the touched state the rows give it. It
  takes an undo within a projection's time of a recompute.
- **A dimension's references written back by an undo** run
  `updateSavedGeometry()` in `onChanged`, which reads the view's geometry
  before the view has installed the projection the undo put back. A write
  inside an undo, of a value from the state the undo left (journal sec
  23.6); left as it was found.
- **The switch off** (`StoreProjectedGeometry` false): nothing is stored
  and nothing is installed; `resultInProperties()` is false and an undo
  marks the view to recompute, as `d88b86df28` made it.
- **A complex section whose cut lands before its alignment** says it is no
  longer waiting while the alignment still runs; a detail of it may be
  made from nothing. Found by reading, not changed.

Tests: `TDTest/DrawViewUndoTest.py` (App, CoarseView, log on and off) and
`tests/gui/td-undo-stored-projection.py` (real HLR, a dimension, a section
and a detail, and an undo made while they project).

### 6.8 An undo from the log (2026-11-01)

Past the 20 steps an undo keeps in memory, or out of order, an undo reads
its step from the transaction log. It put `ProjectedGeometry` back, and
the view never heard: no object was told an undo from the log was done
(journal sec 24.14), so the page went on drawing the box the undo took
back, marked clean. Now it draws what was put back, as after an undo in
memory.

The projection is derived in the log (sec 6.2), and the cache may have let
the old one go. Then the undo touches the view to recompute; that touch
was cleared by the steps under it in the same undo, which set the touched
state their rows recorded (journal sec 24.15). Now the view, the section
and the detail come back marked.

Test: `tests/gui/td-undo-stored-projection.py`, the two undos from the log.

## 7. The hatch lines are stored (user, 2026-11-01)

Ruled: what a view shows is in its properties, so that an undo in memory
-- and an open -- costs no construction, only drawing. Measured first, to
pick what is worth storing beside the projection:

    plate 200x120, 84 holes, top face, the default PAT pattern
    trimming the pattern to the face (a boolean)   5.0 s at scale 1, 9.8 s at 0.5
    the same pattern on a plain rectangle           26 ms, 62 ms
    a dimension measuring its edge on read          7 us (12 to 13 us read
                                                    afresh, 5 us read cached)

A dimension stays measured on read (sec 6.5): storing its reading would
save microseconds once per change of its view, and cost a value in the
log on every recompute. The hatch lines are the opposite: nothing kept
them, and every redraw of the view (`QGIViewPart::drawViewPart`) and every
page sent to a renderer (`PageFeed`) trimmed them again.

`TechDraw::PropertyHatchLines` keeps the trimmed lines -- straight
segments, two end points each, per face and per line of the pattern, with
the box of their extent -- in `DrawGeomHatch::TrimmedLines` and, for a
section's cut faces hatched with a PAT pattern,
`DrawViewSection::CutHatchLines`. The coordinates are a binary file of
their own beside the XML. They are trimmed when the view's faces are found
(`postFaceExtractionTasks`, the section's `postHlrTasks`) and when the
hatch recomputes, under `App::TransactionDerived` (journal sec 10.2), and
only with `StoreProjectedGeometry` on.

Read back only when they are the face's: each face keeps the box of the
outline it was trimmed to, and the whole the pattern, scale, rotation and
offset it was trimmed with. A hatch edited and not yet recomputed, a face
whose outline moved, lines the log's cache let go before an undo from it,
an older file: the drawing trims as it always did.

On a plate of 28 holes (`tests/gui/td-stored-hatch.py`): a redraw 6 ms
from the stored lines against 265 ms trimming, a section's cut face 3 ms
against 162 ms; undo and redo put back the lines of the state they leave
with nothing to recompute; a reopened document draws from them.

## 8. The shapes the views made from a view read are stored (user, 2026-11-01)

Ruled with sec 7: an undo in memory, or an open, constructs nothing. What
a view keeps for the views made from it -- and for the shaded underlay --
is stored beside its projection, captured with it (`captureGeometry()`,
derived in the log) and put back with it (`restoreStoredGeometry()`):

- **A section:** `CutShape` (the cut, uncentred; the centred one read by a
  detail is a location away, moved on restore), `PreparedShape` (centred,
  scaled, rotated: what was projected, what a complex section's detail and
  the underlay read), `CutFrame`, `PreparedFrame` and `FramesKnown`.
- **A detail:** `DetailShape`, `ScaledShape`, their frames, and `ViewAxis`,
  the axis the piece was projected through, which the underlay reads.
- **A complex section:** nothing more. Its aligned pieces only make its
  prepared shape, which the section stores.
- **A broken view:** `CompressedCentroid`, the one thing read off its
  compressed shape (the break positions); set by `execute()`.

The drop-and-remake of `211e5a97f3` is gone; a detail of a section
recomputed alone after an undo, or after an open, cuts the stored cut and
the section is not recomputed. A view stored before these were -- a
section or detail with a projection and no shape -- does not take the
projection from the store, and is made as before anything was stored.

On the 84-hole plate a section's cut is 48 KB of BRep, 7 KB compressed in
the file: less than the plate's own shape, which the file holds already.
In the log the shapes are derived (journal sec 10.2), in the cache tier.

The underlay of a section or detail reads those shapes and draws nothing
when they are missing, as they were after an open and after an undo
(found by reading `ShadedUnderlay`, not seen); it now has them.

Tests: `tests/gui/td-undo-stored-projection.py` -- the detail recomputed
alone after an undo and after a reopen, the section not recomputed.

## 9. The compounds put back with the edges (user, 2026-12-09)

"After recompute, Section003's section line length is shrinked. In fact,
all section line length is reduced." A section line is as long as the
base view is wide along it: `DrawViewSection::sectionLineEnds()` takes half
of `DrawViewPart::getSizeAlongVector()` either side of the origin, and that
measures `getEdgeCompound()` -- the projection's visible hard, outline,
seam and smooth compounds (`GeometryObject::getVisHard()` ...), 1.0 when
there are none. Only a projection made them. A stored projection put back
(`PropertyProjectedGeometry::restoreInto`) brought the edge table and not
the compounds the table was extracted from, and the line was drawn 1 mm
long plus its two end extensions, on every route that puts one back:

- a recompute a worker made (`DrawViewPart::recompute()` installs the
  worker's projection, WorkerProcess.md sec 39) -- how the user met it: the
  Recompute command, and the open's migration recompute, go to a worker;
- an undo or a redo (`onUndoRedoFinished`, sec 6.3);
- an open that reuses the stored projection (sec 2.2).

Since 20cdc5e642 (2026-09-07) on the second and third, since 0be72bd77a
(2026-11-21) on the first.

The other readers of the compounds were as wrong after a put-in:
`TechDraw.viewPartAsSvg` and `viewPartAsDxf`, and `writeDXFView` /
`writeDXFPage` (the page's DXF export, `write1ViewDxf`), wrote the view
without its edges -- 0 SVG paths for 4. Nothing else reads them: the
page draws, dimensions, centre lines, hatches, detail and broken views
read the edge table; a complex section's line is made from its profile
(`DrawComplexSection::sectionLineEnds`).

`restoreInto` now ends with `GeometryObject::compoundsFromEdgeGeometry()`:
each restored edge of the view's own (not cosmetic, not a centre line) goes
back into the compound of its class and visibility. The edges came out of
those compounds, in the frame the projection leaves them in (Y inverted,
scaled, rotated), so what is measured off them is what was measured off a
projection, less what extraction leaves out of the table:

- a class the view does not show (smooth, seam or iso lines turned off;
  hidden lines not shown). The extent reads the visible hard, outline,
  seam and smooth lines; a smooth or seam line lies on the faces the
  outline bounds, so leaving one out does not change it. An SVG or DXF
  asked for hidden lines of a view that does not show them has none after
  a put-in;
- zero length and "crazy" edges, which have no extent worth keeping;
- overlaps scrubbed away (`ScrubCount`, 0 by default): the same lines,
  without the doubles.

Cosmetic edges were never in the compounds, and are not now. Nothing in the
stored format changes; a file stored before this restores the same way and
gets its compounds the same way.

Measured on the mini (RelWithDebInfo, main 37a0fd2267), the drawn section
lines' long side, page mm:

| route | main | with this |
|---|---|---|
| projected here (holed plate, lines across X and Y) | 132.5, 212.5 | 132.5, 212.5 |
| Std_Refresh put in from a worker | 13.5, 13.5 | 132.5, 212.5 |
| undo of that change | 13.5, 13.5 | 132.5, 212.5 |
| saved, opened from the store (page not updating) | 13.5, 13.5 | 132.5, 212.5 |
| a private model: the open's recompute by a worker | 14.5 | 48.5 |
| the same, Std_Refresh inline / by a worker | 48.5 / 14.5 | 48.5 / 48.5 |

The making again costs nothing that shows: on the private model's open,
53 put-backs of 1890 edges in all took 0.066 ms together, 0.006 ms the
most.

An open from the store took this route only on a page that does not keep
its views updated until sec 10: before it, every open projected every
view again. The test opens such a page.

Tests: `tests/gui/td-section-line-after-put-in.py` -- the two lines after
a worker's put-in, an undo, and an open from the store against their
lengths projected here; the view's SVG after the put-in.

## 10. An open uses the store (2026-12-09)

Found with sec 9: no open used a stored projection on a page that keeps its
views updated -- every view was projected again at every open, and a
projection group item in its own `onDocumentRestored`.
`DrawViewPart::onDocumentRestored` took `isTouched()` for "written out of
date" (sec 2.2, sec 3), but `Document::afterRestore` purges the touches
the restore's own property reads made only after it has called
`onDocumentRestored`, so every view was touched there. The page's
`updateAllViews(true)` and `DrawProjGroupItem::onDocumentRestored` both ask
`canReuseStoredGeometry()`, the only reader of `m_restoredOutOfDate`, and
both projected.

What the file says is now asked of the document:
`App::Document::wasSavedTouched(obj)`, the object entry's `Touched`
attribute, which the restore already kept (`savedTouched`, read until now
only by a version read, TransactionLogJournal.md sec 27.60). A view the
restore itself leaves touched -- an expression that changed on restore, a
link it had to fix -- stays touched after the purge, and the page, which
asks after its views are purged, projects it.

So an open projects a view when the file has nothing stored for it, when it
was saved touched, or when the restore touched it; and nothing else. A
worker's copy of a document is opened the same way (`openDocument`, or a
version read through `Document::restore`).

A file whose open asks for the migration recompute still has every view
made, by that recompute rather than by the open.

Measured on the private scanner model (35 part views, macOS mini). The
file as handed over stores no projections (an older build wrote it) and
asks for the migration recompute; it was opened, answered Yes, saved -- an
older-format file is saved to a `.TStd` sibling, not in place -- and the
saved file opened again. It stores all 35 projections, one view saved
touched, and still asks for the migration recompute:

| open of the saved file | before | after |
|---|---|---|
| workers off: views projected during the open call | 43 (35 distinct) | 9 (7 distinct) |
| of them before the Yes | 36 (35 distinct) | 2 (1 distinct: the view saved touched) |
| workers off: open call | 3.5 s | 2.8 s |
| workers on: views projected in the main program during the open | 36 | 2 |
| workers on: open call / settled | 4.4 s / 15.8 s | 2.8 s / 14.4 s |

The first open of the file as handed over is the same before and after:
nothing is stored, so the page projects every view at the open and the
migration recompute projects every view again -- 71 projections of 35
views, 23-25 s, with workers off.

Tests: `TDTest/DrawStoredGeometryTest.py` (TestTechDrawGui) -- a view saved
up to date is not projected by the open, a view saved touched is and the
other is not, a view with nothing stored is.

## 11. The cosmetics name their records by ids that last (371, 2026-12-11)

The stored projection names each cosmetic -- vertex, edge, centre line --
by its record's id (BaseGeom::cosmeticTag). Until 371 a cosmetic edge's and
a centre line's id was a random tag made again at every restore, and each
class seeded its generator with the clock at its first use, so two classes
first used in the same second (an open uses them so) handed out the same
tags. An open that reused the store, or a worker's result put in, drew
cosmetics whose records it could not find: no format (no width, drawn
faintly; edges saved hidden drawn again), not found by selection, nothing
for the line-decor dialog to change.

- An id is a string: a number the view gives, or a tag an older file
  saved. A record is made with none; the view gives the next of ONE count
  for all its cosmetic kinds (Document::nextObjectCount, kind
  CosmeticExtension::CosmeticIdKind), so ids are unique in the view across
  kinds and a worker gives the numbers this process would.
  CosmeticExtension::assignIds keeps an id that is well formed and no
  other record of the view has; else gives a new one, said once per view.
- A cosmetic edge and a centre line save `<Tag>`, last; an older file's
  record takes the tag its geometry saved (`<CosmeticTag>`).
- Every install of a stored projection matches its cosmetics to the
  records kind by kind (DrawViewPart::refreshStoredCosmetics): where they
  are not one for one, that kind's cosmetics are added again from the
  records. The projection is not made again.

Other readers, measured: the build before 371 (stage e1e9f45e49) opens a
file written after it with every cosmetic and its format, reading past
`<Tag>`; it gives the records new tags, their geometry keeping the ids,
and a file it saves comes back into this build with every id as it was.
Upstream, by reading, not measured: its CosmeticEdge::Restore reads one
optional trailing element expecting LineNumber and takes our `<Tag>` as "no
LineNumber" (harmless); its CenterLine::Restore reads LineNumber and leaves
`<Tag>` to the list's readEndElement -- that list property's code not
checked against upstream.

Tests: `tests/gui/td-cosmetic-format-found-on-every-route.py`
(GuiTdCosmeticFormatFoundOnEveryRoute), TestWorkerPool's
testCosmeticIdsAWorkerGivesAreNotGivenAgain.

## 12. Where an open's makings run, and a superseded one (2026-12-09)

Found measuring the first open of a file with nothing stored, which asks for
the migration recompute (sec 10's last case). Reproduced from scratch: a
plate with 144 holes, a page of 40 part views and a projection group of 3,
the box's shape without element names (the open wants the migration), saved
with nothing stored and the `ProjectedGeometry` elements taken out of
`Document.xml` as an older build wrote it. 20 cores, Linux.

**Where they run.** A view's projection and its face finding run on
`QtConcurrent::run`, the global `QThreadPool` (as many threads as cores),
through `startMaking` (`StartMaking.h`); the view's recompute returns once
the work is queued, and `onHlrFinished` / `onFacesFinished` run on the GUI
thread when the event loop delivers them. Inline (`MakeInline`, a console
process, a worker's copy) all of it runs in the recompute, on its thread.

**What an open with the migration costs.** Every part view is made at the
open (nothing is stored) and again by the migration recompute:

| answered at once | at the open | after Yes | in all |
|---|---|---|---|
| threaded, workers off, Yes | 43 + 43 faces | 43 + 43 faces | 86 |
| threaded, workers on, Yes | 43 + 43 faces | 0 in this process | 43 here |
| threaded, No | 43 + 43 faces | - | 43 |
| inline, workers off, Yes | 46 + 46 faces (sec 12) | 43 + 43 faces | 89 |

The open's makings keep the GUI thread busy before the question is asked
(each one's end, the faces' start and end, the page drawing them): the
question came 4.0-6.8 s into the open threaded and 12.5-21.1 s inline,
against 0.5 s for the same file with its page not following the model.
Answered half a second after it appears nothing overlapped: the open's
makings had ended. Answered at once, 16 of the open's face makings were
still running when the migration recompute superseded them.

**A superseded making ran to its end.** `abortMakeGeometry()` sets the
running making's cancel flag and drops its watcher, so its result is not
drawn -- but nothing read the flag: the work checked only that the
application was not going, and the hidden line projection
(`Part::HLRProjector::build`) has no point to stop at. A making a later one
superseded ran to its end, whether it had begun or still waited in the
pool, and its result was thrown away.

Now the work asks the flag before it begins: a making superseded while it
waited in the pool is dropped there, never begun. One already running still
runs to its end. No view is left without a drawing by it: what superseded
the making is a later making of the same view, which follows. Counted for
the tests by `TechDraw._makingCounts()`: the projections begun, the
superseded makings that ran (`supersededRan`) and those dropped
(`supersededDropped`).

Measured (`TDTest/MakingWasteTest.py`, testAMakingSupersededInThePoolIsNotBegun:
eight views on a pool of two threads, recomputed and at once recomputed
again; Linux, three runs each):

| | superseded that ran | superseded dropped | projections |
|---|---|---|---|
| before | 7 | 0 | 16 |
| after | 3-4 | 2-3 | 16 |

Those that still ran had begun before the second recompute reached their
view: it supersedes the views one after the other, and the pool takes the
next waiting making as one ends.

**What remains.** On the migration case above the check drops nothing: 43
views on 20 threads, the 16 superseded face makings had all begun. Those
need a point to stop inside the work: the face finding (`extractFaces`) is
this program's own loop and could ask the flag per wire; the projection is
OCCT's and takes no progress indicator. Not done.

Not done either, decided against for now (2026-12-09): leaving the open's
projection to the migration recompute it is followed by. With workers on --
the default -- the page would stay empty some 30 s longer for a main window
free some 5 s sooner; with workers off it saves about 5 s once per older
file; and a view whose references were written by number alone, with no
drawing before the migration's to measure its numbering against, could be
left on another edge without a word (docs/TechDrawErrors.md 5).

## 12. An open makes a projection group item once (2026-12-09)

`DrawProjGroupItem::onDocumentRestored` made the item itself where no
projection came back, and the page's `onDocumentRestored` made it again with
its other views (`DrawPage::updateAllViews(true)`): the item's `execute()`
makes only where its page keeps its views updated, which is where the page
makes them all. In threads the page's making returned at once (the item was
still waiting for its projection); inline -- `MakeInline`, a console
process, a worker's copy -- the item was projected twice.

The item no longer makes itself at its restore; the page does. Its restore
keeps what `DrawViewPart::onDocumentRestored` does: the projection that
came back put in place, and whether it was saved out of date.

Measured (`TDTest/MakingWasteTest.py`, testAnOpenMakesAGroupItemOnce: a view
and a group of three items, nothing stored, opened inline): 7 projections
before, 4 after, in FreeCADCmd and in the GUI.
