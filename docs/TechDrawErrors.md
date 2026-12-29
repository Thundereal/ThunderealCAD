# TechDraw recompute errors: what says why, and what does not (entry 178)

Asked by the reporter 2026-10-19 12:11, through the note-taker's queue:
"check my live session and console log find out what causes recompute error
of Dimension120, add modify techdraw code to output the error description in
execute(). audit TechDraw code for missing error description in execute()".

## 1. Dimension120 (done)

Read in the reporter's live session (read-only) and its console log: an
ANGLE dimension on SectionView004 between Edge5 and Edge9, both at 45 deg --
parallel. After the section changed, neither reference matched exactly
("no exact match for changed 2d reference: 0 / 1") and the geometry
comparison repointed them onto two parallel edges. The error read "Invalid
selection - Det = 0" (Generic::apparentInter), naming nothing.

Built: `DrawViewDimension::execute()` turns a failure of its measurement
into a recompute error that says the kind, the view, the elements and the
reason, and adds, when the references were matched again by geometry, that
they should be checked; the angle code says "the edges Edge5 and Edge9 are
parallel, so there is no angle between them" before apparentInter() can.
Also fixed: the "second 2d reference is a ..." message named the first
reference's type. Test: TDTest DrawViewDimensionTest
testAngleOnParallelEdgesSaysWhy.

## 2. The audit: one structural cause, then the messages

**The structural cause.** DrawViewPart, DrawViewSection, DrawViewDetail and
DrawComplexSection start their real work -- the hidden-line projection, the
face finding, the section cut, the detail cut -- on worker threads, and
`execute()` returns success before it is done (`DrawViewPart.cpp` 296-298:
`partExec()` then `return DrawView::execute()`). Whatever fails afterwards
cannot become the recompute error: it is a console line, and the view is
left empty or partial. Every view type rides this path, so most of what a
user meets as "the view is blank" or "the dimension broke" starts here.

Read and confirmed for two of them: `DrawViewPart::execute` logs "Source
shape is Null." and returns success (285-288); `DrawComplexSection` throws
"Profile is parallel to Section Normal" (332) and its own `catch (...)`
(392-395) replaces it with a console line.

**The rest, by class** (an Explore pass over `src/Mod/TechDraw/App`; file:line
as found, only the two above re-read by hand):

| Class | Silent (nothing reaches the error) | Weak (generic, no context) |
|---|---|---|
| DrawViewPart | source shape null (285); HLR failed in the worker (440-448); face finding failed (504-512, 727-730, 964-968); projection CS fallback (1537); hatch reference lost (643-650); fusion fallback (ShapeExtractor 202) | -- |
| DrawViewSection | base shape null (445); SectionOrigin outside the part (455, a Warning); the cut failed in the worker (555-568); a solid's cut failed (610); prism and input disjoint (672); prepareShape (733); naming failed (846); section face (1129); section CS fallback (1438); hatch file unreadable (1565) | "BaseView object not found" (440); "SectionNormal and XDirection are parallel" escapes a Qt slot (1453) |
| DrawComplexSection | "Profile is parallel to Section Normal" and "Can not make wire (2)" swallowed (332, 338 -> 392); worker failure (381); profile outside the shape (182) | "Can not make wire from cutting tool (1)" (168) |
| DrawViewDetail | no BaseView / not a part view / base shape null, all success (148-165); tool or detail failed, left empty (278-291, 338-359, 391-400) | -- |
| DrawViewDimension | view with no geometry keeps stale points (403, 545); an unknown reference type "succeeds" (481-494) | "invalid 2d references" names no reference (446); "Geometry for dimension reference is null." also for the wrong type; "(1)..(4)" codes |
| DrawViewDimExtent, LandmarkDimension | no source / references: success (72-80; 103) | raw exception text (89) |
| DrawHatch, DrawGeomHatch | a lost face reference never reported; pattern file unreadable (266) | -- |
| DrawBrokenView, DrawViewMulti, DrawViewSpreadsheet, DrawViewArch, DrawViewSymbol, DrawParametricTemplate | source null, a failed break ignored, bad cell range, not an ArchSection, invalid SVG, template unreadable | raw OCCT / Python text with no view named |

Nothing to fail: DrawViewBalloon (it does not check SourceView), DrawLeaderLine,
DrawRichAnno, DrawWeldSymbol, DrawTile(Weld), DrawViewImage,
DrawViewAnnotation, DrawViewClip, DrawViewCollection, DrawPage.

## 3. Proposal

1. **A late error for the threaded views.** `App::Document::setErrorDescription`
   exists. A small `DrawView::reportLateError(text)` -- called on the GUI
   thread from the worker's finished slot when the worker failed -- sets the
   object's error status and description and tells the views, so the tree
   shows the error icon and the tool tip says why; the next recompute
   clears it. The workers already catch their exceptions; they keep the
   text instead of only logging it. One mechanism, used by DrawViewPart
   (projection, faces), DrawViewSection (cut), DrawViewDetail (detail) and
   DrawComplexSection (aligned pieces).
2. **Synchronous failures return a description** instead of logging and
   returning success: a null source, no base view, the section origin
   outside the part, a lost hatch face, the complex section's swallowed
   messages -- each `return new DocumentObjectExecReturn("<kind> <name>:
   <reason>")`.
3. **Dimension messages**: name the reference and the view in "invalid 2d
   references"; replace the "(1)..(4)" codes and "Geometry ... is null"
   with what was expected and what was found; the extent and landmark
   dimensions through the same `described()` wrapper.
4. Tests: one per class touched, a case that fails on purpose and reads
   the message (as testAngleOnParallelEdgesSaysWhy does).

**Agreed 2026-10-19 13:12 ("agree all")**: a-c as proposed below. **3.1 BUILT
(`9746b8aba9`)**: `DrawView::reportLateError` / `reportLateWarning`, used by
the part view (projection: error; faces: warning), the section and detail
cuts and the complex section's aligned pieces (errors). An error reported
inside the object's own recompute is held and returned by it (a success
would reset it). Found on the way: the projection worker destroyed its own
watcher (`abortMakeGeometry()` on the worker thread), so its finished()
never came.

**3.2 BUILT (`c24089f3a5`)**: a view with nothing to show is in error and
says why, one usable but partial keeps its result with a warning -- the part
view with no source shape; the section with no base view, nothing to cut, a
cut that leaves nothing (error) or fails on some solids (warning), the origin
outside the part (warning); the complex section's wire messages naming the
profile; the detail with no usable base; a hatch whose faces are gone, or
whose pattern file cannot be read. A base still cutting waits quietly and
recomputes its dependants when done.

**3.3 BUILT (`e74f1a5b29`, `dde6537cae`)**: every dimension failure goes
through `described()` and names the element at fault and what was needed
("the view has no Edge99 now", "Edge5 is a circle, not a straight line",
"the 3D reference Box.Edge3 is a face, not an edge"); a distance on an
unsupported mix of references fails instead of succeeding; a dimension on
a view that drew nothing is in error rather than keeping stale points; the
extent and landmark dimensions report a missing view or references.

3.4, the tests: TDTest DrawViewPartTest, DrawViewSectionTest,
DrawViewDetailTest and DrawViewDimensionTest each gained a case that fails
on purpose and reads the message; TestTechDrawApp 9 OK. The TechDraw GUI
gate on Windows: 21 run, 20 pass; the miss, DrawStoredGeometryTest
testASilhouetteIsNamedFromItsFaceAndSurvivesAReload, fails the same with
these changes taken out.

**The audit's last row, BUILT** (the reporter, 2026-10-20 15:18, "Yes, cover
them"), under 3.2's rule: the broken view with no source shape is in error
as the part view is (one `DrawViewPart::nothingToDraw()`), and a break that
could not be applied a warning naming it; the spreadsheet view's range
errors (were console lines and an empty view) name the cell -- not a cell
address, a row or a column out of range, a reversed range; the Arch view
with no source, a source that is not a section plane, or a getSVG() that
failed names the plane; a symbol whose SVG does not parse says the line and
column; the parametric template whose script cannot be read (was success)
or fails names the script (since 2026-12-29 template
scripts are no longer supported: the object is in error and says so, register 1356). DrawViewMulti left as it is: it is no longer
registered (AppTechDraw.cpp), so no document can hold one. Tests: TDTest
DrawViewPartTest testABrokenViewWithNoSourceSaysWhy; DrawViewSymbolTest
testASymbolWithBrokenSvgSaysWhere, testASpreadsheetViewWithABadRangeSaysWhich,
testAnArchViewOfNoSectionPlaneSaysWhy,
testAParametricTemplateWithNoScriptSaysWhich
(testAParametricTemplateSaysWhatToUse since 2026-12-29). The GUI gate: 32 run, 31
pass, the miss the silhouette test as above; TestTechDrawApp 13 OK.

**3.5, a late failure ends as a failed recompute does** (the reporter,
2026-12-08: "Dimension005 is wrong but not marked as such"). 3.1 put the
error on the view and stopped there. A threaded making ends after the
view's recompute returned success, and that success had already purged the
view's touched mark and gone on to its dimensions and its page. So in the
GUI the failed view was in error but NOT touched: no recompute made it
again, and what is made from it stood as up to date. In a console process
or a worker, where the making is inline (`DrawView::makesInline`), the same
document ended by the document's ordinary rule: the view touched and in
error, what depends on it due.

The rule, in the one place every late failure passes
(`DrawView::reportLateError`, outside the view's own recompute): the view is
left touched as well as in error. That is the whole of what a failed
`execute()` leaves (`Document::recompute`: the failed object keeps its
mark, and everything above it is taken out of that recompute's queue, not
marked). With the view touched, its dimensions, balloons, page and groups
answer that they are due, as after an inline failure, and the next
recompute makes the view again.

The dimensions are NOT put in error with "nothing drawn to measure". That
message is for a view that drew nothing; a view whose making failed keeps
what it drew last (the section in the test keeps its four edges), so the
dimension still measures that, and it is what an inline failure leaves
too. Marking it in error on the threaded path alone would make the two
paths differ the other way round.

**A making that fails with nothing drawn** is the reported case: the
section's first making after the open failed, so there was no last drawing,
and the dimension on it stood valid with the value it was saved with.
Inline, the same file opened with the dimension in error, "The view ... has
nothing drawn to measure" (3.3). The dimension says that itself, once it is
asked -- and on the threaded path nothing asked it after the failure: it
had been recomputed before, against a view still making, which is no error.
`DrawViewPart::makingFailed()`, called where a making's error is reported
(late, and held inside the view's recompute alike), asks the view's
dimensions once when the view has nothing drawn, as `postHlrTasks()` asks
them when a making succeeds. It cannot loop: a dimension's recompute makes
nothing of its view. Balloons have no such rule (their execute cannot
fail) and are not asked.

**What is above the view** (the reporter's model, 2026-12-08: the same
in-process recompute ended with {the failed view} touched in one run and
{view, page, group} in the next). Inline, a view's failure is its
execute()'s, and `Document::recompute` takes everything above it out of the
queue: the dimensions, the page, the groups -- and anything between, made
or not -- end exactly as the recompute found them, touched where they were
touched. Threaded, the recompute went on as if the view had succeeded: what
was above it was made and purged unless a dimension failed in its own turn,
and whether it did ("nothing drawn to measure") depended on whether the
thread had ended by then. Measured with an object that takes its time
between the section and the page: under 0.1 s the end was {section}, from
0.3 s it was {section, dimension, page, group}, ten runs out of ten each.
The rule, that the inline end is the end on every route:
- a view whose recompute returns with its making still on a thread, in the
  document's recompute, keeps what above it is touched at that moment
  (`DrawView::m_dueAbove`) -- what that recompute would leave touched had
  the view failed there. Made on its own (its page's restore, a refresh)
  it keeps nothing: no queue is above it;
- a late failure that comes while the document is recomputing -- the
  thread's end let through by another object's turn -- is applied when
  that recompute is done; touched in the middle of it, the view and what
  is above it would be made again in its second pass or taken out of its
  queue, depending on the turn;
- applied: the view in error and touched, its dimensions asked once
  (above), and what it kept touched again where the recompute purged it;
- a making that ends well, or is given up for another, drops what it kept.
A dimension untouched when the recompute began and asked after the failure
ends in error and NOT touched, both ways (the reporter's Dimension005); one
that was touched -- a migration touches everything -- ends touched.

One difference is left, on the view itself: its `MustExecute` reads the
property marks (`SectionOrigin.isTouched()`), which the thread's successful
recompute purged and an inline failure did not. `State` and what the
document recomputes (`mustRecompute`, through the enforce mark `touch()`
sets) are the same.

Test: `tests/gui/td-failed-view-ends-failed.py`
(GuiTdFailedViewEndsFailed) -- a section whose plane is put behind its box,
threaded and with the MakeInline preference: after the edit, after a second
recompute, with the plane put back, saved and opened, and made by a worker
and put in; the same state, touched mark and error text of the view, the
section, the dimension and the page each time. And the reported case: the
document saved without stored projections and with the plane behind the
box, opened threaded and inline -- the section touched and in error with
nothing drawn, the dimension in error with "nothing drawn to measure",
at the open, after a recompute and after a second.
`tests/gui/td-late-failure-ends-as-inline.py`
(GuiTdLateFailureEndsAsInline) -- a page in a group; everything touched and
recomputed with the section failing, threaded three times against inline:
the file opened (and with the dimension left untouched: in error, not
touched), in session with an object of 0, 0.3 and 1 s between the section
and the page, and with the plane in the box, where nothing ends touched.

**The error box** (the reporter's model on the mini, 2026-12-08: the
migration prompt's Yes put up "Recompute error" threaded on main, and not
with the rule above). `Document::recompute` says it failed when its error
log grew while it ran. On main a late failure that came while the
recompute still ran -- a long recompute lets the thread's end through --
grew it, and the document's second pass made the section again, which
failed again (the report said the section's failure twice); one that came
after the return grew nothing, and no box came. Held to the recompute's
end by the rule above, it never came. The box now waits:
- a view whose making the document's recompute leaves running registers it
  with the document (`Document::addLateWork`), and ends it
  (`endLateWork`, `signalLateWorkEnded`) when the late failure is applied,
  when the making ends well or is aborted; a view removed from the
  document ends its own;
- the prompt's Yes, after its recompute, waits for exactly the makings
  registered then -- the window free -- and puts up one box if the
  recompute failed or an error was logged since it began
  (`getRecomputeLogAdded`). A document closed is no longer waited for;
  after 120 s the wait ends and says so in the report view.
Std_Recompute puts up no box, inline or threaded, and still does not. A
recompute handed to a worker (`recomputeByWorkers`) decides its own box
when it is put in.

Test: `tests/gui/td-late-failure-one-error-box.py`
(GuiTdLateFailureOneErrorBox) -- the file opened, the prompt answered Yes:
with an object of 0, 0.3 and 1 s between the section and the page, one box
inline and threaded, three runs of three, the same objects in error when
it came and at the end; the plane in the box, no box; with another object
failing in the recompute, the section deleted while it is made, the box
within 3 s.

### For the reporter

a. How far: all of 3.1-3.3, or 3.1 and the dimensions first? Proposed:
   3.1 first (it is what makes a blank view say why), then 3.2 and 3.3.
b. A failure that leaves a view usable but partial -- one solid's cut
   failed, a break ignored, a fusion fallen back -- an error, or a warning
   in the tool tip while the object stays valid? Proposed: a warning; only
   a view with nothing to show is an error.
c. The messages' wording is translatable text (QT_TRANSLATE_NOOP) -- yes?
   Proposed: yes, as the rest of TechDraw's user-facing strings.

## 4. A line format follows its edge, found by geometry (2026-12-08)

The reporter, hands-on after a migration recompute: Section004 "looks
disconnected", outline edges missing. Measured on their file: the drawn
edges were the same set before and after, renumbered (the solid's face
partition had changed); of 16 per-edge line formats 3 followed their edges
and 13 stayed on their old numbers -- outline edges 25, 22 and 17.5 long got
the "invisible" the user had put on edges 0.8 to 3.0 long. Nothing said so.

**Cause.** A `GeomFormat` was applied by its number alone
(`getGeomFormatBySelection`). `CosmeticExtension::syncGeomFormatNames()`
moved it only where the edge carrying its saved name was found at another
number, and then recorded, as its name, the name of whatever edge its
number pointed at. Where the name was gone, the format stayed on the
stranger and took the stranger's name -- the last trace of its own edge
recorded over in the same step, and from then on "correctly" bound to the
wrong edge.

**Names that are not identities.** A projected edge's name follows the edge
only for some kinds of name (`DrawViewPart::nameFollowsItsElement`). Measured
on a box with a hole and a step, fused with a second box, its Refine toggled
(the drawn edges unchanged, the faces 13 -> 15):
- a section's cut edge, "SectionPlane;:G<n>;CUT;...": <n> is an ordinal
  dealt again. "SectionPlane;:G3;CUT" was the 3 long edge (-5,2)-(-5,5)
  before and is the 3 long edge (5,-5)-(5,-2) after -- the other side of
  the section;
- an edge with no mapped source name, "Edge23;:H,E;HLR...": the source
  element's number ("Edge23", then "Edge9", then "Edge10" after a height
  edit);
- a hashed mapped name follows: "#34b6b402;:H1b1,E;..." was Edge1 before
  and is Edge4 after, the same 10 long edge.

**The rule** (the reporter's ruling of 2026-11-26 for dimensions, here for
formats). A format keeps the geometry signature of its edge
(`DrawViewPart::geometrySignature()`, the hatches' and centre lines'), saved
as an optional `geometry` attribute of `<GeomIndex>`; at each making:
1. the edge that carries its name, if it has its geometry: taken;
2. else the edge at its number, if it has its geometry: kept;
3. else the one projected edge with its geometry: taken;
4. else, where its name names the edge at its number and is a name that
   follows its element: the model changed that edge; kept;
5. else inactive: `GeomIndex` -1 (applied to no edge, also by an older
   build), its name and geometry kept, its last number in `was`; the view
   says so in its tool tip and the report view, and it is searched for
   again at each making, coming back with its edge.
The name and the geometry are recorded only from an edge a rung took the
format to. A format made by hand records its edge's geometry when it is
made.

**Old files** hold no geometry for a format. The first making after a
restore is the saved drawing in the saved order -- measured in eight paths:
the stored projection on and off, threaded and inline, a file saved up to
date and one saved with a change pending -- so there a format without
geometry records the geometry of the edge at its number, where its saved
name is that edge's (or it has none). Where the name names another edge the
drawing is not the saved one, and the format is inactive rather than
recorded from a stranger. A stored projection put back at a restore or an
undo runs the same step.

Test: `tests/gui/td-edge-formats-follow-their-edges.py`
(GuiTdEdgeFormatsFollowTheirEdges): three formats on a section and three on
the top view, threaded and with MakeInline, through the Refine toggle, a
second recompute, a save and open, the step moved off the box and back (two
formats inactive, said, and back), a model edit of an edge with a mapped
name, and a file with the geometry stripped from it.

**Stale and lost (2026-12-08).** The reporter's own file (686 objects, ten
pages) opened with 8 of its 45 formats inactive before any recompute, and
four views saying so. None had ever been drawn with: the file keeps each
format by number only, and at the first making
- SectionView's four (Edge48, 49, 59, 60) and SectionView002's one (Edge76)
  pointed past the view's 38 and 76 edges;
- ProjItem010's Edge45 and Edge50 were cosmetic edges (projected 0-43,
  cosmetic 44-50), Edge51 past its 51 edges.
The drawing applies a format to a projected edge only (`QGIViewPart`, the
cosmetic edge and the centre line take their own), so in the program that
wrote the file these styled nothing -- left over, most likely, from before
the model lost edges. The view was not wrong, and saying it was is noise.
So an inactive format is one of two kinds (`GeomFormat::m_stale`, not
saved; Python `GeomFormat.Stale`):
- **stale**: no geometry kept -- it was never recorded from an edge here --
  and no projected edge at its number (or, without a name, none at its
  first making). Never on an edge of this drawing.
  One log line per view, the first making a session finds it ("N line
  format(s) never had an edge in this drawing, and are applied to none:
  Edge59 is past the view's 38 edges; Edge45 is a cosmetic edge"); no tool
  tip, no warning. It stays inactive, so it lands on no edge that later
  comes to have its number.
- **lost**: an edge it was on went. Said on the view as before, now with
  where its number is: "... not in the drawing now (Edge12 is another edge
  now; Edge59 is past the view's 38 edges)".
Each inactive format carries that reason (`GeomFormat.WhyInactive`).

Test: `tests/gui/td-stale-formats-are-not-lost.py`
(GuiTdStaleFormatsAreNotLost): an older-style file with one format past the
section's edges and one on its cosmetic edge opens with both inactive and
stale, with their reasons, and no warning, through a recompute; the step's
top edge taken away by the model is lost and said with its reason, and only
it; put back, it is on its edge and the stale two are still on none.
Threaded and with MakeInline.

**Placed by number (2026-12-08).** The reporter's SectionView003 is in
error at the open on purpose -- its plane is outside the part -- with
nothing drawn and four formats kept by number only. With nothing drawn the
formats are left as saved (active, nothing to find them on). The reporter's
step is to move the plane into the part, and at that first making that
draws the four are taken at their numbers with nothing to check: measured
on a holed box's section, the plane put back where they were made puts each
on its own edge; put elsewhere, two of four landed on other edges, recorded
that edge's geometry, and followed it from then on. Nothing said so.
Refusing them would lose the common case (the plane put back), so they are
placed, marked and said:
- a view whose making ended with nothing drawn before any drew since the
  file was opened (`DrawViewPart::drewNothingSinceOpen`) places a format
  without geometry at its number at its first making that draws, as an
  older file's first making does, and marks it (`GeomFormat::
  m_placedByNumber`, saved as `byNumber`, Python `PlacedByNumber`);
- the view says it once, as a warning in its tool tip: "N line format(s)
  of this view were placed by their numbers alone: the view had nothing
  drawn when the file was opened, so nothing could tell which edges they
  were made on. Check them";
- the mark goes when the format is edited (the line decoration panel,
  `formatGeometricEdge`) or its `GeomIndex` is set: whoever did that has
  seen its edge. A script lists the rest.
A view that draws at the open is the saved drawing, and its formats are
taken at their numbers unmarked, as before.

Test: `tests/gui/td-formats-placed-by-number.py`
(GuiTdFormatsPlacedByNumber), threaded and with MakeInline: opened with
nothing drawn and recomputed, nothing placed or said; the plane put back,
each on its own edge, marked and said once, still marked after a save and
an open, the marks taken off by an edit and a set index; the plane put
elsewhere, the ones with an edge placed and marked (some on other edges)
and the one past the edges stale; a file whose view draws at the open,
none marked.

**Kept by number (2026-12-09).** The same step in the reporter's file
brought SectionView003's Dimension005 back silently: valid, on Edge13 of a
section cut at another plane, its saved geometry matching no edge ("no
exact match for changed 2d reference"). The reporter: "Section003 broken,
moved the section line, then one Dimension got problem, that's it" -- in
their own program that dimension does not come back silently. What kept it
was rule D (sec 5): a positional name vouches where the view did not
renumber, and `DrawViewPart::nameVouches` read "not seen to renumber" as
"the numbers stayed". On the view's first drawing since an open that drew
nothing there was no table before it, and no reference's saved geometry
was on any edge, so nothing was measured: no evidence, read as evidence.
`whyNotVouched()` then recorded Edge13's geometry as the dimension's own.
Refusing it would lose the common case (the plane put back, where it finds
its edge by its geometry anyway, and a dimension in error would hold up
its page), so it is kept, marked and said:
- `DrawViewPart::drawingUnchecked()`: the view's drawing is its first since
  it had nothing drawn when the file was opened (`noteDrawing`); the next
  drawing is measured against it and clears it;
- `DrawViewPart::vouchesByNumberAlone()`: where `nameVouches()` holds, it
  holds on such a drawing by the number alone -- no saved name that follows
  its element names that element;
- a reference vouched for that way is kept and measured as before (its
  element's geometry recorded), listed in the dimension's `KeptByNumber`
  (an output property, saved, not written from Python: changing it touches
  nothing), and said as the dimension's late warning: "kept on Edge13 by
  its number alone: the view had nothing drawn when the file was opened
  and no edge matches the saved geometry. Check it". Said once in the
  report; in the tool tip for as long as the drawing it was kept on stands
  (`noteKeptByNumber`): inline, the view recomputes its dimensions in its
  making and the document recomputes the dimension again after, which
  finds it by the geometry just recorded and would otherwise clear it. The
  view's next drawing ends it; the mark stays;
- the mark goes when `References2D` is set again -- the user re-picking the
  element, or the ladder finding it by its geometry -- and not on an undo
  or a worker's put-in (the mark comes with the references there).
A reference whose saved geometry is on an edge follows that edge, silently,
as before; a view that drew at the open is measured against its table, and
nothing is marked. Made by a worker, the mark comes back with the put-in;
the warning is the worker's (its late warnings are not carried yet).

Test: `tests/gui/td-dimension-kept-by-number.py`
(GuiTdDimensionKeptByNumber), threaded and with MakeInline, the file's
saved names taken out: opened with nothing drawn, both dimensions in error,
neither marked; the plane put back, both found by their geometry, neither
marked; the plane moved along the hole, the outer edge's dimension follows
its edge silently and the hole edge's is kept on its number, valid, marked
and said, still said at its own next recompute and not after the view's
next drawing, still marked after a save and an open, the mark not written
from Python and gone once its references are set again; a file whose view
draws at the open, the same move, nothing marked.

**In error, not kept (2026-12-09, 288).** Kept and measured, the reporter's
Dimension005 read "0.00" on a horizontal edge -- a DistanceY on what its
number now names -- valid, with a warning only the report and the tool tip
carried; and `whyNotVouched()` recorded that edge's geometry as its own, so
the view's next drawing, or a save and an open, took the wrong edge for its
own for good: putting the plane back no longer found the right one. The
reporter: in error. So a reference that only its number vouches for
(`vouchesByNumberAlone()`), on an element without its saved geometry:
- makes the dimension fail, with what and why and what to do: "kept on
  Edge5 by its number alone, and that is not the element it was made on:
  no element has its saved geometry, and the view had nothing drawn when
  the file was opened to check the number by. Not measured: re-pick the
  element, or put the section plane back" ("put the view back as it was"
  on a view that is no section). The tree shows the error;
- is not measured, and what is saved of it stays as it was made;
- is marked in `KeptByNumber`, and the mark is what holds it in error from
  then on: the view's next drawing is measured against the one it was left
  on, which renumbered nothing, and a file saved and opened is drawn with
  no table before it -- either would read the number as checked. The mark
  is the references on their numbers alone NOW: one that finds its saved
  geometry again (the plane put back) is no longer marked and the
  dimension is valid at that recompute; set again (re-picked), the mark
  goes as before. Nothing is said as a late warning any more
  (`noteKeptByNumber` is gone);
- holds up nothing else: the document's recompute goes on, a worker's
  result is put in, the page's other views and dimensions are drawn.
A reference whose saved geometry is on an edge follows it as before; one
whose number a measured drawing vouches for (rule D, sec 5) is kept and its
geometry recorded as before.

The page never draws a dimension in error from what it is on: any number
read there would be a measurement of what it is on, not of what it is to
measure. This holds for every dimension in error, not this one alone --
one whose reference is "not the element it was made on" was drawn with the
lazy measurement of the wrong element before. It was drawn with the
reference error flag, no number and no lines; since 304 it is drawn with
its last good drawing in the error colour ("Drawn red", below). Its error is a status, set after
its `execute()` has painted, so `ViewProviderDimension` draws it again on
the document's recompute signals where it is in error or its error changed.

Said once. With MakeInline the dimension was executed twice in one
Recompute -- by the section at its making's end, inside the section's own
`execute()`, and by the document right after, as it depends on the view --
and its error was in the report twice. A making that ends inside its view's
`execute()` now leaves a dimension still in that recompute's queue
(`PendingRecompute`) to the document (`DrawViewPart::leftToTheRecompute`).
Threaded, the making ends after the view's recompute and the dimension is
asked once. By workers, the worker makes the view inline and so leaves the
dimension to its own recompute too: it comes back as an entry of its own,
not as one the view's `execute()` ran (`Inner`, WorkerProcess.md sec 46),
and is put in here from it, not executed here -- renamed, with the view's
value (`TestWorkerPool` `testAViewsDimensionsComeBackWithIt`, which
counted `Inner` before). The Recompute command shows no box for an error --
the report and the tree say it; the one "Recompute error" box is the
migration prompt's (sec 3.5).

Test: `tests/gui/td-dimension-kept-by-number-mismatch.py`
(GuiTdDimensionKeptByNumberMismatch), a fixture from scratch: a block of
three steps, a section through all three with a DistanceY on the top step's
4 mm riser, a DistanceX on the 40 mm side and one in the top view; the
plane moved out of the block, saved, opened, and put in again past the top
step by the Recompute command -- here threaded, with MakeInline, and by
workers. The riser's dimension is in error, marked, its status says why
and what to do, the page draws its last good drawing (304: the riser's
number, its lines, no flag; it was the flag and no number); the others
valid and drawn with their numbers, the views valid, the worker's result
put in, the error once in the report and no box; still in error at its own
next recompute, at the view's next drawing, and saved and opened with its
saved geometry the 4 mm riser's; the plane put back, valid at 4 mm and not
marked; opened again and the edge re-picked, valid at 6 mm and not marked.
On main before it: valid at 6.00, its saved geometry the 6 mm edge's after
the view's next drawing, and with the plane put back still 6.00.
`GuiTdDimensionKeptByNumber` is restated: the hole edge's dimension in
error, marked and said in its status, through the same steps.

**No extent on its axis (2026-12-09, 288).** The "0.00" itself said what
was wrong: a DistanceY of one edge measures that edge's extent in Y, and a
horizontal edge has none. The tools never make one (the validators take
only a vertical edge for a DistanceY), so a dimension found that way was
left there by something else. A single-edge DistanceX or DistanceY whose
edge has no extent along its axis now fails, "Edge13 has no extent in Y"
(`DrawViewDimension::noExtentOnAxis`, from `measure()`), and is drawn as
in error, not as "0.00". "None" is within `DrawUtil::fpCompare`'s default
tolerance, `FLT_EPSILON` in the view's units -- the one the dimension
tools tell a horizontal or a vertical edge by (`DimensionValidators.cpp`).
Two vertices, or two edges, level on the axis are a distance of 0 and
stay one. Test: `TDTest.DimensionReferenceTest`, in the console list
(`TestTechDrawApp`): a DistanceY of a horizontal edge and a DistanceX of a
vertical one in error with those words, a DistanceX of the horizontal edge
10, the DistanceY turned into a DistanceX valid again; a DistanceY of two
vertices at one height, and of two vertical edges, valid at 0.

**Drawn red (2026-12-10, 304).** The reporter, of the flag: "Visual cue is
good, but not like this. the old wrong dimension label and arrow should be
kept and selectable, so the user can operate on it. make it shown red to
indicate error". A dimension in error is now drawn as it was last good --
its number, tolerance, dimension and extension lines and arrows -- in the
error colour, with its status as the label's tooltip and no flag. The
label is the dimension's ordinary label: selected, dragged, double-clicked
into the task panel, repaired or deleted as any other.

Where the last good drawing comes from. The points are not kept: they are
a cache of what the references are on now (sec 3.3), and in error that is
the wrong element or none. What is kept, and saved in the file, is
`SavedGeometry`: each reference's element as it was when the reference was
last set or vouched for, with the view's scale and rotation taken off
(`ReferenceEntry::asCanonicalTopoShape`). On every error path of 288 it is
the element the dimension was last good on -- kept by number: kept as
made; a name moved or a reference lost: not written; no extent on the
axis: the edge the "0.00" was drawn on. `DrawViewDimension::lastGoodDrawing()`
puts the view's rotation and scale back on `savedGeometryHere()` -- the
saved entries moved into the view's frame of now -- and measures it as
`execute()` would (the measuring functions read an element through
`refEdge()`/`refVertex()`, which give the saved entry while it runs). The
value is the projected value of those points, formatted with the
dimension's own format and tolerance. Nothing that reads a measurement
gets it: `getDimValue()` and the points stay what the references give, and
the caches are put back. A distance with no extent on its axis is drawn as
it was made, a distance of 0.

Nothing to draw it from -- references in 3D, a reference with no saved
entry (a file older than saved geometry), a view that has never drawn --
and it is a "?" at its label in the error colour, its status as the
tooltip, with the same handles. A view whose own recompute failed keeps
its last drawing (a section whose cut leaves nothing is drawn as it was),
so its dimensions are drawn from their saved geometry as above.

The colour. `DimensionErrorColor` (TechDraw `Colors`, default `#E01B1B`)
stands in for the dimension's normal colour alone: selected and
preselected read in their own colours. Lightened on a dark page as any
colour is (`Preferences::lightenColor`), but not made the monochrome text
colour, which would leave nothing to tell an error by. The drawing is
the Qt items' (pen, brush, text colour), so the page's backend layer
(`PageRendererVg`) draws it the same, and SVG export, PDF and print, which
render the scene as shown, carry it red.

Test: `tests/gui/td-dimension-error-drawn-red.py`
(GuiTdDimensionErrorDrawnRed): a DistanceX on a view rotated 30 deg and
scaled 1.5 after it was made, whose source then becomes a cylinder about
the same centre (its edge gone); a DistanceY on a horizontal edge (no
extent); a dimension whose saved geometry was emptied, on the same gone
edge. In error and said; drawn with the last good number (34.64, as drawn
before), its lines where the valid drawing had them, the label and lines
in the error colour, no flag, the status as the tooltip; the emptied one a
"?"; selected, the error colour gives way; the label dragged by the mouse,
Y follows; a double click opens the task panel; saved, opened and
recomputed, the same; the DistanceY repointed onto a vertical edge, valid
at 20 in that recompute and drawn dark with its number; exported as SVG,
the page carries the error colour. On main before it the three in error
were the flag over an empty label, no lines, no tooltip: 23 of its 32 claims
failed, those of the drawing. `GuiTdDimensionKeptByNumberMismatch`'s
"error style" claim is restated to the last good drawing (the riser's
number, lines, no flag); on main it fails in all three legs, the flag and
no number.

The test is run with the page drawn by Qt and by the backend layer
(`PageRendererVg`, the family seeded on). With the layer its picture is
read back into a raster viewport (`PageRendererVgComposite` off, as the
techdraw-page-backend tests do) and the widget's grab reads it; it never
reads the screen. A claim says the layer drew the page's items. It finds a
dimension's item by where its label is, not by selecting it. The dark of a
normal dimension's text is judged with Qt only: the layer draws a small
label's glyphs thinner, blended into the background.

**Missing, guessed only in the edit (2026-12-13, 449).** The reporter on
stage 12c: "Why after reattach to Edge13 by selecting in the page no longer
corrects the dimension now" -- the panel's Reattach returned on a pick of the
element the reference was already on, so a dimension kept on Edge13 by its
number could not be confirmed on Edge13. The ruling: "without guess,
recompute shall mark reference missing if name and geometry search both
fail. the error should say so. guess/fallback only happen on edit. Cancel
just revert back to before editing state". So:
- a recompute guesses nothing. A reference whose element neither its saved
  name nor its saved geometry finds -- kept by number above, and the one
  "not repointed" on a renumbered view -- is MISSING: left on the element it
  names, in error, not measured, its saved geometry kept, marked in
  `MissingReferences` (was `KeptByNumber`; a file that has that name reads
  it into the new one, `handleChangedPropertyName`), and said (the words
  below): "DistanceY dimension on Edge13 of "Section003": the element it was
  made on is missing (neither its name nor its shape is found). Edit the
  dimension to check a guessed element or pick the right one, or put the
  section plane back." Rule D
  (a name that follows its element, a view that kept its numbers) still
  finds a reference: that is not a guess;
- the dimension's edit guesses (`DrawViewDimension::guessesForEdit()`): the
  element carrying its saved name, else for one missing the element at its
  number. The guess is handed to the dimension for the edit only
  (`setEditGuess()`: a member, in this process -- no property, so never
  saved, undone, or carried by a worker), and the page draws the dimension
  measured from it (`guessedDrawing()`), in the error colour; the panel
  says "Reference guessed" and "Guessed when this edit opened: Edge13, the
  element that has the old number now. It is drawn in red until you accept
  it. Check carefully ..." in red, and the row shows the guess. Until OK,
  nothing of the document changes;
- OK writes the guesses into the references (their geometry saved, the mark
  gone) and the dimension is recomputed as usual: valid, one undo step
  ("Accept guessed reference" when each change is a step of its own);
  Cancel drops the guess: the dimension is as before the edit, no step;
- Reattach picking the guessed element accepts it; picking the element a
  reference already is on, with no guess for it, changes nothing and the
  status bar says so ("Reattach: already on Edge0, nothing changed", the
  words of the hatch panel's).
The name guess the panel took on opening before (`repointByName()`, the
reference changed at once, valid and black during the edit, an amber note)
is the same guess now, shown and drawn red until OK.

**The words (2026-12-13).** The user on stage 12e, of Dimension005: its
messages read badly -- "DistanceY dimension on Section003  -  (Edge13): the
element the reference on Edge13 was made on is missing: neither its name nor
its geometry is found in Section003  - . Not measured: edit the dimension to
..." pasted the section's Label bare (an empty identifier leaves "Section003
 - "), said the view and the edge twice, and "Not measured" meant nothing to
the user. The panel's "the reference on Edge13 is taken to be Edge13, found
by its number" read as nonsense, and the panel repeated the recompute's error
("when editing the error dimension, i don't think it make sense to repeat the
same error message in the edit panel"). Now, in the words approved:
- every dimension error starts "<kind> dimension on <elements> of "<view>":"
  -- the view's Label quoted, without the spaces round it and a trailing
  " -" (`DrawViewDimension::viewLabelSaid()`; the extent dimension's errors
  and "The view "<view>" has nothing drawn to measure" the same). The reason
  after it does not say them again;
- missing, one reference: "the element it was made on is missing (neither
  its name nor its shape is found). Edit the dimension to check a guessed
  element or pick the right one", ", or put the section plane back" on a
  section. Several: "the elements they were made on are missing (neither
  their names nor their shapes are found). Edit the dimension to check the
  guessed elements or pick the right ones". Where only some of a dimension's
  references are missing, the missing ones are named: "the element Edge8 was
  made on is missing ...". "Its references were matched again by geometry"
  is not added to it: the shape was not found;
- the panel says what the edit guessed, under "Reference guessed"
  ("References guessed" for several), or, with nothing to guess, under
  "Reference missing": "Edge13: the element it was made on is missing
  (neither its name nor its shape is found). Pick the element with
  Reattach, or Cancel to leave the dimension as it was." Missing there is
  marked missing, or an element the view no longer has (its recompute
  error: 'Distance dimension on Edge8 of "Section": the view has no Edge8
  now. Edit the dimension to pick the element, or put the section plane
  back.'; not where the view drew nothing). It does not repeat
  the recompute's error: the tree, its tool tip and the status bar say that.
  Any other error it shows as before, under "Recompute failed". A guessed
  row's tool tip is the guess's words; several guesses: "Guessed when this
  edit opened: Edge3, the element that has the old number now; Edge8, the
  element that has the old name now. They are drawn in red until you accept
  them. ...";
- a reference whose saved name another element carries now, neither having
  its shape (before: "the reference on Edge16 has a name that is Edge21's
  now, and neither has the geometry it was made on. Not repointed: edit the
  dimension to take the element by its name, or reattach the reference"):
  'DistanceY dimension on Edge16 of "Section004": its name now points to
  Edge21, and neither Edge16 nor Edge21 has the shape it was made on. Edit
  the dimension to check Edge21 or pick the right one, or put the section
  plane back.' With several references each moved one is named: "the name
  of Edge16 now points to ...". Its panel is as for a guess: Edge21 is the
  edit's guess by name;
- the report, once per guess: "Dimension005: Edge13 guessed for this edit
  (it has the old number now). Check it: OK accepts it, Cancel leaves the
  dimension as it was." ("the old name" for a guess by name).
Tests: GuiTdFallbackMeasuredInEdit (the three panel cases),
GuiTdDimensionKeptByNumber(Mismatch), GuiTechDrawDimensionReattach,
GuiTdPositionalNamesRenumbering and TDTest DrawViewDimensionTest claim the
words.

Test: `tests/gui/td-dimension-fallback-measured-in-edit.py`
(GuiTdFallbackMeasuredInEdit), with each change a step and with one
transaction to OK.

**Hatches and centre lines, the same (2026-12-13, 449).** A hatch's, a
geometric hatch's or a centre line's reference found by its name alone was
taken when its panel opened (`repointByName()`), the reference changed at
once and said in amber. Now the panel guesses it (`findByName()`) and
changes nothing: the shared reference list (`TaskReferenceList`) shows the
guessed element in the row, in red, and says "Guessed when this edit opened:
Face0, the element that has the old name now. It is drawn on it until you
accept it. Check carefully ..." (the wording the user approved on stage
12e), under the header "Reference guessed". The panel does not repeat the
recompute's error (the user): a reference nothing finds, by name or by
shape (`findMissing()`, worked out in this process), is said under
"Reference missing" in one line, the dimension panel's sentence: "Face1:
the element it was made on is missing (neither its name nor its shape is
found). Pick the element with Reattach, or Cancel to leave it as it was.";
any other error as the recompute gave it.
A hatch is drawn on
the guessed face while the edit is open -- `DrawHatch::setEditGuess()` /
`DrawGeomHatch::setEditGuess()`, a member in this process as the
dimension's, and the page draws a hatch on `drawnSubNames()`. OK writes the
guesses through the list's own Reattach route (`acceptGuesses()`), the
edit's step ("Accept guessed reference" with each change a step) or in its
transaction; Cancel drops them; Reattach on the element it is already on,
with no guess for it, changes nothing and says so ("Reattach: already on Face1,
nothing changed").
KNOWN GAP (register 453): a centre line is not drawn on its guess. Its
geometry is made in the view's recompute (`addCenterLinesToGeom()`, in the
worker when the worker recomputes), so drawing the guess needs the guessed
line computed in this process; until then the note says "It is drawn as it
was until you accept it".
Test: `tests/gui/techdraw-hatch-centerline-reattach.py`
(GuiTechDrawHatchCenterLineReattach): the hatch drawn on the guessed face
in the edit, on its own after Cancel, on the guess after OK.

**Reattach on a dimension gathers a set (2026-12-13).** The user: Reattach
replaced a dimension's references one for one, so a horizontal distance on
one edge could not become one between two vertices -- each vertex pick
replaced the edge and left a single vertex ("yes, do it that way" to picks
gathered into a set; "so the multiple reference selection is still not in
yet? also, when selection mode is one, show the vertex for the owner view if
toggle frame is off"). Now the dimension panel's Reattach gathers the picks
into a new set (`ReattachPicker::gatherSets()`), checked as the command that
makes that type checks a selection (DimensionValidators, the lists of
CommandCreateDims.cpp): a distance takes an edge, two edges, two vertices,
or an edge and a vertex, a horizontal or vertical one only with extent that
way; a radius or diameter a circle or an arc; an angle two edges, not
parallel; a three-point angle three vertices, the corner second.
- A pick that leaves a valid set puts it on the references at once: picking
  Edge13 corrects the dimension as before, and accepts a guess.
- A valid set that can grow (one edge on a distance) keeps Reattach down:
  "Reattach: Edge13 is enough for a distance: pick one more to measure
  between two, or press Reattach or Esc to finish". A full set ends it.
- A pick that leaves a set not valid yet changes nothing: "Reattach: Vertex2
  picked: pick an edge or a vertex to measure from it". A pick that can be
  in no valid set is dropped: "Reattach: Vertex3 with Vertex2 makes no
  horizontal distance; pick another".
- The set the dimension is on changes nothing, said ("Reattach: already on
  Edge0, nothing changed"). Esc or a second press ends, the last set put on
  kept; Cancel takes the whole edit back. One press is one undo step ("Reattach
  dimension" with each change a step): a larger set takes the place of a
  smaller one's step (`Gui::Document::undoOwnSteps()` of that step, then a new
  one).
- OK with picks that make no set yet says what they need, in the status bar,
  and keeps the panel open.
The rows selected in the list no longer narrow it: the whole set is picked.
The hatch and centre line panels keep the one-for-one walk.
Armed, where the kinds picked include vertices (the dimension's and the
centre line's panels, not the hatch's), the view the references are on is
drawn as if the page's frames were on (`QGIView::holdFrame()`, which
`frameStateOf()` asks, so the Qt dots and the page renderer's agree): its
vertex dots show with the frames off, so a vertex can be picked -- and with
them its frame and label, as a selection already shows them with frames off.
Other views and the page's Show Frames setting are left; every end -- a full
set, Esc, a second press, OK, Cancel, the panel closed, the document closed
-- lets go of it.
Test: `tests/gui/td-dimension-reattach-gather-set.py`
(GuiTdDimensionReattachGatherSet); GuiTdReattachArmedFeedback,
GuiTdDimensionReattachOneRow, GuiTechDrawDimensionReattach and
GuiTdFallbackMeasuredInEdit claim the set where they claimed the walk.

## 5. A positional name is not an identity where the view was renumbered (2026-12-08)

Section 4 found that some names of a view's elements are dealt by position
(`DrawViewPart::nameFollowsItsElement`): a section's "SectionPlane;:G<n>"
cut edges and an edge with no mapped source name, "Edge<n>;...". The
reference ladders took such a name, still on the element at the
reference's number, as "the same element, changed by the model", and a
reference whose name was gone as "nothing to tell otherwise by" -- and left
the reference where it was. Where the change also renumbered the view,
that is another element: a dimension measured it, a hatch filled it, a
centre line was drawn from it, and nothing was said.

**The rule** (the reporter's ruling, D, 2026-12-08): a positional name, or
none, at the reference's own number vouches for its element exactly when
the making did NOT renumber the view; whether it did is measured.

- **The measurement.** At each making the view compares the table of
  elements it drew before with the new one (`DrawViewPart::onHlrFinished`;
  faces when they are found). Each element has a key with no centring in it
  (`geometryKey`: an edge's ends and middle, a point, a face's area and
  centre, in the frame references are kept in, the centre put back). An
  element found again at another number: renumbered. Every reference kept
  with its geometry is asked too -- a dimension's saved geometry, a hatch's
  and a centre line's signatures, a line format's -- before any of them
  moves: one found again at another number is the same evidence. Keys two
  elements share are left out. Nothing found again at another number: not
  renumbered. Kept per view and kind until the next making; a drawing put
  back (an undo, a restore) is not renumbered. `getRenumbering()` gives it
  to Python, with what it was measured against.
- **Where the table before comes from.** In a session, the last making.
  Opened with the projection stored: the stored one, installed at the
  restore. Opened without it, the page's own making at the restore, from
  the shapes as saved -- inline, it ends inside the restore. Threaded, a
  recompute started at once (a migration's, a script's) aborts it, and the
  view has no table: then the references are the only evidence ("Measured":
  "references"). So is a page that does not follow the model, followed
  later.
- **Renumbered**: a reference whose saved geometry is found is repointed,
  as before. One not found, whose name does not follow its element, is in
  error, and says so: "the reference on Edge1 is not the element it was
  made on: this change gave the view's elements other numbers, and no
  element has the geometry it was made on". A hatch says it the same way
  and is in error; a centre line says it in the view's tip (where a centre
  line left by name alone is now said too).
- **Not renumbered**: as before, the reference stays on its element,
  changed by the model -- and its saved geometry is recorded again from
  it, so a making that renumbers later still finds it.
- **Mapped names** follow their elements and vouch in both cases.

Measured on the repro (every section edge dimensioned, 14): the Refine
toggle 14 found by geometry; the box made taller, not renumbered, 14 on
their changed edges, still so through a Refine toggle after; both at once,
5 found and 9 in error; the step taken off, the edges it made in error (one
named "Edge23;..." -- before this, measured silently on whatever edge had
its number); a file saved without a stored projection with the Refine
toggle and a step move pending, opened and recomputed at once: threaded
(measured by the references), inline (by the table) and with a worker
making the model, each 10 found and 4 in error, as in a session; none on
another edge anywhere.

The limit: with no table and no reference on an edge the change left as
it was, there is no evidence, and a positional name vouches as before. On
the repro (only the four edges the change moves dimensioned, opened and
recomputed at once): 1 on its edge, 3 in error with the 11-26 text, none
on another edge.

Test: `tests/gui/td-positional-names-renumbering.py`
(GuiTdPositionalNamesRenumbering).
