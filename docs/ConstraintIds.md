# Constraint ids: what a sketch's constraint is, kept by the file

Register 337, step 1 (2026-12-10). The foundation for a sketch's per-step
diff: the transaction panel's 3D diff reads an object's Shape, and a sketch
operation with AutoRecompute off (the default) changes Geometry and
Constraints, not the Shape. Diffing the Constraints list itself needs an
identity for each constraint that survives a save. Geometry already has one
(the geometry id, `Document::nextGeoId`); constraints had only the runtime
`tag`, a uuid made anew on every restore (sec 31.14 of
docs/TransactionLogJournal.md works around that).

Not in this step: keying expression bindings by the id, which would retire
the 31.14 workaround. That is a later, separate change.

## 1. The id

`long Constraint::Id`, 0 for none. Written by `Constraint::Save` as the
attribute `Id="N"` right after `Type`, and only when it is not 0; read back
by `Constraint::Restore`, 0 when the attribute is absent. A reader older
than this change reads attributes by name and ignores it.

- `clone()` keeps it: the same constraint (undo copies, transactions, an
  edit of one field).
- `copy()` leaves it 0: a duplicate is another constraint (paste, carbon
  copy, the mirror and array tools).
- Python: `Constraint.Id`, read-only. A constraint not in a sketch has 0.

## 2. Where the numbers come from

`Document::nextObjectCount(sketch, 0, floor)`, the sketch's count 0, with
`floor` the largest id the list holds -- the twin of `nextGeoId`, which is
the sketch's count -1. Scoped to the sketch, file wide: with the file's
history (FileHistory) the count is above every id the sketch held in any
version or branch, whatever was deleted or undone since; a number given is
given to no other. Without a document: `floor + 1`. A `Sketch3DObject` is
an object of its own and counts its own.

## 3. One rule, in the list

`PropertyConstraintList` gives the ids, in `setValues`, `set1Value` and
`setValue`, to the incoming value BEFORE `aboutToSetValue()`: the change
recorded and signalled already carries them, and nothing is written to the
value afterwards (the list has no atomic_change, as Geometry has). Every
write goes through it -- the tools, Python, `Paste` (undo, redo), `Restore`.

The owner opts in: `SketchObject` and `Sketch3DObject` call
`Constraints.setIdKind(0)` in their constructors. A list with no owner -- a
detached copy made by `Copy()` for undo, a list of no object's -- keeps the
ids as they come.

The rule: a constraint with Id 0 gets the next number; so does one holding
an id a constraint before it in the list holds. A duplicate set in memory
is ordinary use (a script setting a list built from the sketch's own
constraints) and is logged at the Sketcher tag's log level only; read from
a file it means a damaged file and is a warning, once per list, naming the
sketch.

What a constraint added is: `SketchObject::addConstraint`,
`addConstraints` and `Sketch3DObject::addConstraint` clear the Id of what
they add -- a constraint added is a new one, whatever it was read off.

## 4. A file written before ids is numbered, not given

A list read with no Id on any entry gets 1..n in list order, and the
count is noted with `Document::noteGivenNumber(sketch, 0, n)`, which only
ever raises it. This is deterministic: every process reading the same bytes
comes to the same ids, and they are written at the next save. Giving them
from the count on read would break the worker case: a worker re-reading the
stored, never re-saved old file would give ids above the main process's,
and hand back a sketch whose every constraint changed id. A list with SOME
ids missing only arises from writes in memory, and those are given from the
count as in sec 3.

A list read WITH ids notes its largest the same way.

The same holds for what runs while a file is read: `migrateSketch()` (an
old parabola's focus coincident becomes an internal alignment) puts the new
constraint in the coincident's place with the coincident's id, never one
from the count.

A stored value written before this change -- a transaction-log value, a
version in the file's store -- has no ids either; read back
(`TransactionLog::readValue`, `restoreValue`) it is numbered the same way,
the same on every read, and the live count is not lowered by it.

An older build round trip: a file written here, opened and saved again by a
build older than this change, loses every Id (that build does not know the
attribute); read here again it is numbered 1..n afresh. Accepted -- but the
ids may then differ from what the file's transaction log and version store
recorded before, and a diff across that boundary may show a constraint as
removed and added where it was the same.

## 5. Workers

Every id given in memory goes through `nextObjectCount`, which notes it
(`RecomputeHook::noteMinted`). By docs/WorkerProcess.md sec 36, the job
carries `givenNumbers(obj)` -- every kind, so the constraint count too; the
worker raises its own counts to them before it recomputes and reports what
it gave, [name, kind, from, to]; this process takes the result only if it
gave none of that kind since the job was sent, else the result is refused
and the recompute made here. So a worker's ids never collide with this
process's.

A sketch's recompute can rewrite its constraints: `rebuildExternalGeometry`
drops those on a reference that is gone and renumbers the rest
(`delExternalPrivate`), by `clone()` -- ids kept, none given. An old file a
worker reads is numbered as here (sec 4).

## 6. Copies of the whole object

`Document::copyObject`, a paste of the sketch, a Link's copy on change: the
property is saved and restored, so the copy keeps the ids, in a new owner
whose count starts at zero. The floor -- the largest id the list holds --
puts the copy's next id above them; the original is untouched.

## 7. Cost

The rule runs on every set, and a drag or a solve sets the list many times
a second. The common case -- every id given, rising in list order -- is one
pass with nothing allocated. A list not in order (after `moveDatumsToEnd`,
say) is checked with one sorted copy of its ids. Only a list with an id
missing or held twice builds a set. The figures for a 2000-constraint
sketch are in the commit that added the rule (ConstraintId.cpp,
`setValuesOnALargeSketch`).

## 8. Every site that copies, clones, moves or rebuilds a constraint

What happens to the id there, and why. KEEP: the constraint is logically
the same one. NEW: it is another one, or a re-derived one -- when in doubt,
NEW; the cost of a wrong NEW is a diff showing "removed + added" where
"changed" was meant. File names are under src/Mod/Sketcher.

| Site | How | Id | Why |
|---|---|---|---|
| `Constraint::clone()` (App/Constraint.cpp) | copy constructor | KEEP | the same constraint |
| `Constraint::copy()` | new object, fields copied | NEW | a duplicate is another constraint |
| `Constraint::Save` / `Restore` | `Id` attribute | as written | absent: 0, numbered by the list (sec 4) |
| `PropertyConstraintList::setValues`, `set1Value`, `setValue` (App/PropertyConstraintList.cpp) | the rule (sec 3) | KEEP; 0 or held twice: NEW | the one place ids are given |
| `PropertyConstraintList::Restore` | read, then the rule | as read; none: 1..n | sec 4 |
| `PropertyConstraintList::Copy`, `Paste`, `copyBeforeChange` (undo, redo, transactions) | `clone()` | KEEP | the value as it was |
| `PropertyConstraintList::setPyObject` (`sketch.Constraints = [...]`) | the rule | KEEP; 0 or held twice: NEW | a script's list |
| `SketchObject::setDatum`, `setDriving`, `setActive`, `toggleActive`, `setLabelPosition`, `setLabelDistance`, `setVirtualSpace`, `toggleVirtualSpace`, `setVisibility`, `setDatumsDriving`, `changeConstraintsLocking`, `renameConstraint` (App/SketchObjectConstraints.cpp) | `clone()` of the one edited | KEEP | one field of the same constraint |
| `SketchObject::setTextAndFont` (App/SketchObject.cpp) | `clone()`; a new text constraint when there was none | KEEP; the new one NEW | |
| `SketchObject::addConstraint`, `addConstraints` (C++ and Python) | Id cleared | NEW | a constraint added is a new one, whatever it was read off |
| `SketchObject::addCopyOfConstraints` | `copy()` | NEW | another sketch's constraints, copied |
| `SketchObject::delConstraint`, `delConstraints`, `delConstraintOnPoint` | the rest kept by pointer | KEEP | |
| `SketchObject::moveDatumsToEnd` | reordered | KEEP | the same constraints, another order |
| `SketchObject::transferConstraints` (join, trim and split ends, fillet corners) | `clone()`, element substituted | KEEP | the constraint follows its point to the geometry that now holds it |
| `SketchObject::getConstraintAfterDeletingGeo` (`delGeometry`, `delGeometriesExclusiveList`) | `clone()`, GeoIds renumbered | KEEP | the geometry it names moved down in the list |
| `SketchObject::deriveConstraintsForPieces` (trim, split) | `copy()` per piece, through `addConstraints` | NEW | re-derived for each piece, often of another type (point-on-object becomes coincident); the old one is deleted. The plan said KEEP for the piece on the old GeoId; changed: that would need an add that keeps ids, for a constraint that now holds other geometry |
| `seekTrimPoints` (trim) | `copy()`, retyped | NEW | re-derived |
| `SketchObject::reorientConstraintsOnReversedGeometry`, `port_reversedExternalArcs` | `clone()` | KEEP | the same constraint, its orientation flipped |
| `SketchObject::migrateConstraintOrientations` (on read) | `clone()` | KEEP | |
| `SketchObject::migrateSketch` (on read, old parabolas) | a new constraint in a coincident's place | KEEP (the coincident's id) | sec 4: what runs on read must not give from the count |
| `SketchObject::removeAxesAlignment` | `new Constraint()` for the alignment replaced; `clone()` for the rest | the replaced NEW, the rest KEEP | |
| `SketchObject::calculateConstraintError` | `clone()`, never written back | -- | |
| `SketchObject::deleteAllGeometry` (App/SketchObjectGeometry.cpp) | the constraints on external geometry kept | KEEP | |
| `SketchObject::deleteUnusedInternalGeometryWhenTwoFoci` | `copy()` onto the sibling focus, through `addConstraints` | NEW | re-derived onto other geometry |
| `SketchObject::fillet` (App/SketchObjectOperations.cpp), the corner swap | `clone()` in place, elements swapped | KEEP | |
| `SketchObject::fillet`, the tangents, joint and coincidences | `addConstraint` | NEW | made by the tool |
| `SketchObject::trim`, `split`, the joints | `new Constraint()` | NEW | made by the tool |
| `SketchObject::join` | `transferConstraints` | KEEP | |
| `SketchObject::addSymmetric` | `copy()`, `new Constraint()` | NEW | the mirror's constraints are the mirror's |
| `SketchObject::addCopy` (array, clone, copy tools) | `copy()`, `new Constraint()` | NEW | the copies' constraints |
| `SketchObject::convertToNURBS` | the rest kept by pointer, some erased | KEEP | |
| `SketchObject::modifyBSplineKnotMultiplicity`, `insertBSplineKnot` | `clone()`, adjusted | KEEP | the same constraint on the same curve |
| `SketchObject::carbonCopy` (App/SketchObjectExternal.cpp) | `copy()` | NEW | another sketch's constraints |
| `SketchObject::delExternalPrivate`, `delAllExternal`, `delConstraintsToExternal`, and `rebuildExternalGeometry` through them | `clone()`, renumbered; those on a reference gone are dropped | KEEP | runs in a worker's recompute too: nothing given (sec 5) |
| Sketch merge, `mergeUnit`, `nameMergePlaces` (App/SketchMerge.cpp) | `clone()` | KEEP | ids are file wide: two branches' adds have different ids, and a merge holds both |
| `Sketch3DObject::addConstraint` (App/Sketch3DObject.cpp) | `clone()`, Id cleared | NEW | as `SketchObject::addConstraint` |
| `Sketch3DObject::delGeometry`, `delExternal` | `clone()`, renumbered | KEEP | |
| `Sketch3DObject::delConstraint` | the rest | KEEP | |
| `Sketch3DObject::setDatum`, `setDriving`, `renameConstraint`, `updateDrivenValues` | `clone()` | KEEP | |
| `Sketch3DObject::fillet` | `clone()` for those kept; `new Constraint()` for the tangent | KEEP; the tangent NEW | |
| Label drag, `ViewProviderSketch` (Gui/ViewProviderSketch.cpp) | `clone()`, `set1Value` | KEEP | |
| Constraint moved by the user, `ViewProviderSketch::moveConstraint` | `clone()`, `set1Value` | KEEP | |
| Copy and paste of geometry with its constraints (Gui/CommandSketcherTools.cpp) | `copy()` | NEW | |
| The rotate, scale and translate tools (Gui/DrawSketchHandlerRotate.h, ...Scale.h, ...Translate.h) | `copy()` | NEW | constraints for the copies made; with the originals deleted, still NEW (when in doubt) |
| Auto constraints of the drawing tools (Gui/DrawSketchHandler.cpp, DrawSketchDefaultHandler.h) | `make_unique<Constraint>()` | NEW | made by the tool |
| The solver facades (App/Sketch.cpp, App/Sketch3DSolver.cpp) | their own copies, never written back | -- | |
| `Document::copyObject`, a sketch pasted, a Link's copy on change | saved and restored | KEEP, in the new owner | sec 6 |

## 9. Tests

tests/src/Mod/Sketcher/App/ConstraintId.cpp: unique ids; kept through a
value edit, a deletion that renumbers the geometry, undo and redo, save and
reload, a captured value read back; a copy NEW and a clone KEEP; a
constraint read off the sketch and added is NEW; a list set with an id
twice gets the second renumbered; a pasted sketch's constraints are NEW; an
old file is numbered 1..4 and keeps it on the next save; a stored old value
reads the same twice and lowers no count; a copied sketch keeps its ids and
gives new ones above them; the cost on a 2000-constraint sketch.
src/Mod/Sketcher/SketcherTests/TestSketchConstraintId.py: the same from
Python, read-only `Id`, and a 3D sketch's ids.

## 10. Comparing two states

Step 2 of register 337 (2026-12-11): what the ids are for. `Sketcher::SketchDiff`
(`src/Mod/Sketcher/App/SketchDiff.h`) takes two states of one sketch -- each its
`Geometry`, `ExternalGeo` and `Constraints` lists -- and says of every thing in
them whether it was added, removed, changed or is the same. It belongs to no
document and writes nothing; `Sketcher.diffSketch(before, after)` gives the same
answer to a script, from a sketch as it is now or a tuple of its lists.

- Geometry is matched by its id (`GeometryFacade::getId`), external geometry by
  its own; the two axes, the same in every sketch, are not listed. A list
  where a geometry has no id, or one id is held twice, is matched by order,
  both lists alike, and `geometryByOrder` says so.
- Changed geometry says what changed: `type`, `shape` (`Part::Geometry::isSame`
  at 1e-7, the bound a merge uses for "the same place"), `construction`,
  `blocked`, `role` (its internal-alignment type), and of external geometry
  `source` (what it is taken from, and its flags).
- Constraints are matched by `Constraint::Id`. Changed says `type`, `value`,
  `name`, `driving`, `active` or `references`. What a constraint refers to is
  compared by the ids of the geometry it names (`g4.1`, `e7.0`), so deleting a
  line renumbers the GeoIds of every constraint after it and changes none of
  them. A reference dimension's value is the solver's measure of its geometry:
  not compared, since the geometry already says that change.
- A state saved before constraints had ids reads 0 for each of them (a list
  on no sketch keeps what it read; sec 4 numbers only a sketch's own). Its
  constraints are numbered 1..n in list order, as the sketch numbers them on
  reading such a file, so against a later state that took those numbers the
  match is exact; `constraintsByOrder` says it was by order, for the user to
  be told in their own words.
- Not compared: what is only a view of the constraint (the label's place,
  virtual space, visibility), and the expressions bound to it, which are the
  sketch's expression engine's and not the list's.
- Cost: one hash lookup per item; the gtest holds the cost per element of a
  500-element sketch to at most twice that of a 50-element one.

Tests: `tests/src/Mod/Sketcher/App/SketchDiff.cpp` and
`src/Mod/Sketcher/SketcherTests/TestSketchDiff.py`. Drawing the answer in the
transaction panel's compare bar is the next step, once the panel stack is on
main.
