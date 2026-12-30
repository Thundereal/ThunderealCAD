# Worker processes -- a general facility, the Animation its first use

Status: design accepted 2026-11-16, every decision as recommended (sec
9). Built on branch `Worker`: phase 0 (`docs/Animation.md` sec 4.2),
phase 1 (sec 10), phase 2 (sec 11, 12), phase 4 (sec 13), phase 5a (sec
14); the order of what is left, as ruled 2026-11-16: phase 4, phase 5,
then a reduced phase 3. Since: string ids leased (sec 15), phase 5b (sec
16), phase 6, a recompute made by a worker (sec 19); results no longer
depending on what was shown, and a worker's names spelled as its
client's (sec 20); an export made by a worker, pinned to the design as it
was asked for (sec 24); a geometry check made by a worker (sec 25); the
worker of a long job that was dropped ended (sec 26); what a worker says
through its Console said here (sec 27); an edit's long recompute made by a
worker (sec 28); a worker keeping what it made as it moves across it (sec
29); what a recompute took read from the log after an open (sec 30); the
recompute at the end of a task panel's or a sketch's edit (sec 31).

Companion to `docs/ComputeBoundaries.md` (Boundary B, whole-document
workers first) and `docs/TransactionLogJournal.md` (the log this builds
on; cited as "log sec").

## 0. What phase 0 taught

The Animation-only build (`App/AnimationWorkers.*`) works and halves a
filleted plate's first pass (18.5 s -> 9.5 s, 60 frames, mini). It also
shows where a general facility has to be different:

| Phase 0 | Cost or flaw | Here |
|---|---|---|
| The document by `saveCopy()` | goes through the save path: the design put back and recomputed, the frame on show remade, the cache's own disk frames dropped (~0.3 s, and lost work) | a log snapshot, read by the workers from the GUI's own store (sec 3) |
| A worker per job, killed at any edit | every edit pays a restart and loses the workers' warm state | workers that move along the log to the next version (sec 4) |
| Answers as lines on stdout | a progress count printed by OCCT/FreeCAD glued onto an answer and lost it | a socket of its own (sec 2) |
| A file per frame, its string table beside it | the strings read back by content, a frame's file parsed into the document before it can be shown | results by content hash in a shared arena; string ids from reserved blocks (sec 5) |
| Shown only after the shape is parsed and the view rebuilt | the floor of a pass: ~150 ms a frame read back, whatever the workers do | a prepared display form drawn without materialising the document (sec 6) |
| Animation code | none of it reusable | a pool, jobs and results that any client uses (sec 1, 7) |

## 1. Layers

```
  client          Animation (frames), later: recompute, mesh, export, check
  ----------------------------------------------------------------------
  jobs            App::WorkerJob: kind, version, inputs, priority; result
  ----------------------------------------------------------------------
  results         values (the log's CapturedValue), blobs by SHA-1 in a
                  shared arena, prepared display chunks
  ----------------------------------------------------------------------
  document        a log version of the live document; workers read the
                  GUI's store; move along it on edits
  ----------------------------------------------------------------------
  processes       App::WorkerPool: spawn, socket, health, size, kill
```

Each layer is usable without the ones above it, and each phase below
lands one of them under the Animation, which keeps working throughout.

## 2. Processes: `App::WorkerPool`

- A worker is `ThunderealCmd -c "from freecad import worker; worker.serve()"`
  with its own copy of the settings (as phase 0). Python features run in
  it, so it has the GUI's trust: the same expression-security grants and
  policy file, passed on the command line.
- **Control on a local socket** (`QLocalServer`/`QLocalSocket`: a Unix
  domain socket, a named pipe on Windows), the name passed in the
  environment. Messages are length-prefixed: a small JSON header and an
  optional binary body. stdout and stderr go to the worker's log file,
  never parsed. This removes the whole class of bug phase 0 hit.
- **Lifetime:** a pool per document (not per job), started on first
  demand, idle workers ended after `WorkerIdleSeconds` (30). A worker that
  dies fails its job; the job goes back to the queue once, then to the
  client as failed. A job past its deadline (`claim` waited 30 s, or
  twenty times the kind's mean) gets its worker killed.
- **Size:** start one; add one only when a client is waiting on a job a
  worker holds while others are queued (the consumer is starved), and
  the memory available leaves a seventh of the machine after the
  largest worker and a quarter. Phase 0 grew on memory alone and started
  seven where two were enough. Cap `Workers` (-1: cores less one, up to
  8; 0: off).
- **Without processes** (the wasm tier, `Workers` 0): the pool says so
  and every client keeps its in-process path. No client may depend on
  workers for correctness.

## 3. The document a worker holds: a log version, read from the GUI's store

- **Taking it.** `Document::snapshotToLog()` (log sec 16, 23): the live
  document serialised to the log with no save signals, no archive, no
  string compaction, no deactivation of an Animation's pose -- the
  objects' `beforeSave` and the writing of what the log does not hold
  yet. Measured 85-114 ms on the main thread for 200-600 objects (log
  sec 38.17), against phase 0's save. It refuses while a transaction is
  open; a pool waits for the commit (and an Animation's writes are not
  transactions).
  - An Animation's pose: the log already records a posed property as its
    rest value (`TransactionLog.cpp:4188`, `:4327`,
    `Animation::heldRestValue`), so the keyed inputs of the version are
    the design. What is derived from the pose -- a shape recomputed for
    the frame on show -- is not a rest value and goes in as it is; a
    worker recomputes every such value for its frames anyway, since its
    first evaluation touches what the tracks write. To be proved by a test
    in phase 2 (a version taken mid-play, a frame from it equal to the
    frame made in process), not assumed.
- **Reading it from another process: multiple readers.** Not built today
  (log sec 29.7: each process has its own store; shape (b), one live
  store, is designed and not built). This needs the read-only half of
  (b), the GUI the only writer:
  - `FileHistory::attachReader(store dir)` in the worker: opens the GUI's
    `log.db` read-only through WAL (not `immutable=1`, which assumes no
    writer), and its `blobs/` in place, as a folder document reads saved
    blobs (log sec 38.9).
  - `Document::openFileVersion(history, num, frozen=false)` there, with
    the blobs taken from the store by hash (log sec 27.32: no disk round
    trip).
  - A **reader lease** in the store: a row per worker naming the oldest
    version it holds. While one stands the GUI does not prune a blob or
    entity that version reaches and does not reuse a blob name for other
    content (the folder rule of log sec 38.9, extended to the store).
    WAL checkpoints are safe with readers; a truncating checkpoint is
    deferred while a lease stands.
  - The worker never writes the store.
- **Fallback** where the store cannot be shared (a read-only medium, a
  remote worker later): `materialiseVersion` into a job directory with
  the blobs copied, the worker restoring that. Slower, same contract.

## 4. Staying in step: moving along the log

- An edit commits a transaction; the GUI takes a version at the pool's
  next use (not at every commit), and tells the workers its number.
- A worker moves its document to it with the log's in-process machinery
  (`_moveAlongLog`, log sec 27.34: rows applied by fold), reading the new
  rows through its reader connection. It recomputes nothing on the move:
  values the rows carry are restored, owners of what changed are
  touched, as a checkout does.
- A job names the version it is for. A job queued for an older version
  is dropped when its inputs changed (the client says which objects a job
  reads; the Animation: the frame's scope), and kept when they did not.
- Phase 0 killed every worker at every edit; this keeps them warm and
  keeps the frames an edit does not reach, as the in-process cache does.

## 5. Results: by hash, in a shared arena; strings from reserved blocks

- **Values** are the log's `CapturedValue`: the property's fragment, its
  attachments, the blobs it names. Geometry (a shape's binary BRep, its
  element map) goes out as blobs named by SHA-1.
- **The arena** is a set of files in the pool's directory, mapped by both
  sides (`mmap`, `MapViewOfFile`; a file, so it is portable, outlives a
  crash for diagnosis, and the OS pages it): a blob is written once under
  its hash and never changed. The GUI adopts a result's blobs into its
  `FileBlobManager` by hash -- a link or rename, no copy -- so a frame on
  disk is the store's own blob, deduplicated across frames (an object a
  frame did not change is the same blob) and across workers.
  - What the arena saves: the copies and the file I/O. What it does not:
    parsing a BRep (38 ms of a filleted frame) -- OCCT has no form that
    is read in place. That is sec 6.
- **Strings.** A worker's hasher starts as the version's table (read from
  the store, log sec 27.50). Each worker mints new ids from a block the
  GUI reserves for it (`StringHasher::reserveBlock(n)`; the allocator
  reservation log sec 29.7(b) proposes), so an id is the same string in
  both processes. A result carries the strings its values added; the GUI
  takes them in under the same ids (`StringHasher::merge`, which exists:
  "each id it has that this one has not, under the same id"). This
  replaces phase 0's import by content (`RestoreStrings`), which rewrites
  every element name of every value read back.
  - Built 2026-11-16 as sec 15: the ranges leased by the GUI's table
    (not fixed blocks), the strings taken in with `takeRows` (all or
    none; a string held under another id refuses), the import by content
    kept as the fallback.
  - Object ids are the version's; a job may not create objects. Minted
    numbers (`RestoreMinted`, log sec 31.14) are the same rule: a job that
    would mint is refused, or falls back to the import scopes.

## 6. A prepared form for display

The floor of a phase 0 pass is the GUI parsing each frame's shape and
rebuilding its view: ~150 ms of the filleted frame's 307. More workers do
not move it. Only not doing it does.

- **The form exists:** the scene stream's content-addressed object
  manifests and mesh chunks (`docs/SceneStreaming.md` sec 2-4), which the
  browser viewer draws with no document at all, and which the browser's
  bake already sequences per frame (`MotionClip`).
- **The producer is the problem:** today chunks come from the Coin
  traversal of a 3D view (SceneStreaming sec 2.1: "a headless source ...
  not built"). A console worker has neither. Two ways:
  - (a) **an App-side mesh writer** for Part shapes: faces and edges
    tessellated at the deflection the view uses (`Part::meshShape` with the
    view provider's `Deviation`/`AngularDeflection` passed in the job),
    written in the mesh chunk layout, keyed by content. Appearance stays
    the GUI's (it does not change per frame; a frame that changes a look
    says so and is drawn the slow way).
  - (b) **a headless Gui worker**: the GUI binary without a window,
    producing chunks through the real traversal. Exact, but a much larger
    process and the "headless source" work besides.
  Recommended: (a), for Part features only; anything else falls back.
- **Use:** while the Animation plays or exports, a frame a worker made is
  drawn from its chunks -- the renderer substitutes the object's draws,
  as the browser viewer does -- and the document is materialised to the
  frame only when it has to be: on pause and stop, on a pick or a
  selection, before anything reads a property (a Python call, an
  expression, the property editor), and for an export path that needs
  shapes (Cycles reads the scene; checked at that phase). The values are
  in the arena already; materialising is the restore phase 0 does at
  every frame.
- The browser's bake takes the same chunks, so preparing a served
  animation stops running the GUI's capture per frame.
- This is the one change of behaviour: during playback the document
  lags the picture. It needs your ruling (sec 9, D5).
- As built (sec 16): not chunks drawn by the renderer. Measured, the time
  of a frame shown was in the document taking in the geometry no view
  draws -- a chain's hidden features -- not in drawing the one shown; the
  view draws from the shape as before, and only what it does not draw is
  held back.

## 7. Jobs

```cpp
struct WorkerJob {
    std::string kind;            // "animation.frame", later "recompute", "mesh" ...
    long version;                // the log version it is for
    nlohmann::json inputs;       // the kind's own
    std::set<std::string> reads; // objects whose change makes it stale
    int priority;                // claimed > visible > queued
};
struct WorkerResult {
    bool ok; std::string error;
    std::vector<Value> values;   // object, property, CapturedValue
    std::vector<std::string> blobs, chunks;  // hashes in the arena
    std::vector<StringEntry> strings;        // added, by id
    double seconds; std::size_t resident;
};
```

- Kinds are registered on both sides: a C++ handler or a Python one
  (`freecad.worker.register("animation.frame", fn)`), so a workbench can
  add its own.
- `pool.submit(job)`, `pool.claim(job)` (wanted now: a queued job is
  handed back for the client to do itself, a running one is waited for),
  `pool.cancel(predicate)`, `signalResult`. Exactly-once is the pool's
  rule, as phase 0 proved it for frames.
- A worker answers `unfit` for a job it cannot do faithfully (a Python
  class it cannot import); the client does it in process.
- Kinds after the Animation, in the order they pay: `recompute` (an object
  set at a version: ComputeBoundaries' process-per-document rung, a long
  recompute without freezing the GUI), `mesh` (tessellation of large
  shapes for the view), `export` (STEP and mesh export), `check`.

## 8. The Animation on it

- `prepareFrames()` submits `animation.frame` jobs for the frames not
  kept, `reads` each frame's scope; `evaluateAt` claims the frame it
  shows.
- A result is a frame on disk whose values name arena blobs; with sec 6,
  a frame also has display chunks and is drawn from them while playing.
- An edit drops the frames it reaches (as now) and only the jobs whose
  `reads` it reaches; the workers move to the new version.

## 9. Phases and decisions

| Phase | Lands | Removes from phase 0 |
|---|---|---|
| 1 | `WorkerPool`, socket protocol, job registry, `freecad.worker`; the Animation ported, same behaviour | stdout parsing; Animation-only code |
| 2 | snapshot + read-only reader of the GUI's store, leases; `openFileVersion` in the worker | `saveCopy`: the save path, the remade frame, the dropped disk frames |
| 3 | arena, blobs adopted by hash, string blocks + merge (strings built: sec 15) | per-frame files, import by content |
| 4 | move along the log on edits; jobs dropped by `reads` | restart at every edit |
| 5 | App-side mesh chunks; frames drawn from them; lazy materialise; the bake takes them (as built: sec 14, 16) | the read-back floor |
| 6 | `recompute` as the second client | -- |

Each phase is measured on the plates of `docs/Animation.md` 4.1/4.2 and
gated by `TestAnimation`, `tests/gui/animation-workers.py`, and a new
`TestWorkerPool` (the pool alone: lifecycle, exactly-once, a worker
killed, a version moved, a lease holding back a prune).

Decisions (taken 2026-11-16: each as recommended):

- **D1 Control channel**: local socket (recommended) or keep stdout lines.
- **D2 Multiple readers**: build the read-only half of log sec 29.7(b) --
  workers reading the GUI's live store, leases holding back pruning --
  as the way a worker gets the document (recommended); or materialise
  each version to a directory (simpler, slower, no shared store).
- **D3 String ids**: reserved blocks and `merge` (recommended), or keep
  import by content.
- **D4 Arena**: file-backed mapped files in the pool's directory
  (recommended), or anonymous shared memory (`shm_open`/`memfd`, Windows
  named mappings): a little faster to set up, gone with a crash, and the
  blobs then have to be copied into the store to outlive the pool.
- **D5 Display without materialising** (sec 6): the document lags the
  picture during playback and export, caught up on pause, pick or read.
  And its producer: App-side mesh chunks for Part shapes (recommended),
  or a headless Gui worker.
- **D6 The second client** after the Animation: `recompute`
  (recommended), or another.

## 10. Phase 1, as built

(2026-11-16, branch `Worker`: `App/WorkerPool.{h,cpp}`,
`Ext/freecad/worker.py`, `App/AnimationWorkers.*` ported onto it;
`Mod/Test/TestWorkerPool.py`.)

- **The pool.** `WorkerPool::of(doc)`, one per document, gone with it
  (`signalDeleteDocument`: its workers killed, its directory removed, no
  client told). `start()` takes the copy if none stands -- still phase 0's
  `saveCopy()`, into `<temp>/Workers-<pid>-<n>`, with the settings and the
  list of objects with a Python class -- and starts one worker.
  `submit(Job)` -> id; `claim(id)` -> `Yours` (it was queued: the client
  does it), `Done` (it was running and its result has been handed over),
  `Failed` (its worker died, or ran past 30 s or twenty times the kind's
  mean: the client does it); `state(id)`; `cancel(tag predicate)`;
  `stop(why)`; `poll(ms)`; `wait(seconds)`; `info()`;
  `signalChanged`. A job's `done(Result&)` is called once, unless the
  client claimed it while queued or cancelled it; the result's `file`,
  written by the handler in the pool's `out/`, is the client's to move,
  else deleted.
- **The socket.** `QLocalServer` with `UserAccessOption`, its name and a
  random token in the worker's environment; a worker's first message,
  `hello`, carries the token and its pid, and a connection without both
  is closed. Messages are a u32 header length, a u32 body length, a JSON
  header and a body (none yet). The pool says `setup`, `job`, `quit`; a
  worker `hello`, `ready` or `unfit`, `result`. A worker's standard output
  and error go to `worker<n>.log` in the pool's directory and are never
  read. `App` now links QtNetwork.
- **The worker's loop** is C++ (`WorkerPool::serve()`, reached as
  `freecad.worker.serve()` -> `FreeCAD._serveWorker()`): blocking reads on
  its socket, the copy opened with undo off, a job run by a C++ handler
  (`WorkerPool::registerKind`) or a Python one (`freecad.worker.register`,
  the job naming the module that registers it), its answer with the
  seconds and the bytes the process holds. A Python handler raises
  `freecad.worker.Unfit` for a job it cannot do faithfully; a kind no one
  registered is unfit too. The pool going ends the loop.
- **Lifetime.** A worker that dies has its job queued once more, first in
  line; twice, the job fails. Three deaths or failures in a row stop the
  pool. An idle worker is told to quit after `IdleSeconds` (30; 0: at
  once); the copy stands, and the next job starts a worker on it.
- **Staleness, until phase 4.** The pool watches the document: a write
  that changes its file (`WriteEffect::Dirty`), not inside a recompute,
  not an Animation's (`WriteCause::Animation`), and not of an Animation
  object (whose frames it says itself, `Animation::designChanged()`), stops
  the pool: every job handed back `Cancelled`, the copy dropped.
- **Growth** as sec 2: one at a time once every worker has done a job,
  memory allowing; with a client claiming (a claim in the last two
  seconds) only when it had to wait or take a queued job back; with none,
  while more is queued than there are workers.
- **Python**: `App.workerPool(doc)` -> `start()`, `submit(kind, inputs,
  module, tag)`, `claim`, `state`, `result(id)` (once: `Status`, `Error`,
  `Output`, `File`, `Seconds`, `Resident`), `cancel(tag)`, `stop`, `poll`,
  `wait`, `info()` (`Started`, `Workers`, `Limit`, `Spawned`, `Busy`,
  `Queued`, `Resident`, `Done`, `Failed`, `Reason`, `Directory`, `Pids`).
- **Preferences/Workers**: `Workers` (-1 auto, 0 off), `Command`,
  `KeepJob`, `IdleSeconds`. The Animation's `Workers` moved here;
  `WorkerMinSeconds` stays the Animation's.
- **The Animation** submits a job per frame, tagged as its own, the
  pool's `tables/` for the string tables (phase 3 replaces them); its
  `claim` before a frame is made here, its callback moving the frame into
  the cache directory and adopting it when safe. Cache or Active off,
  `clearCache()` and `stopWorkers()` cancel its jobs only.

Traps met building it, each with the event loop in the GUI:

- `waitForReadyRead()` on a socket emits `readyRead` inside the wait, so
  the slot ran first and handed the new connection over; reading it again
  after the wait read a moved-from socket (a crash in the first run).
- Accepting a connection by hand (`waitForNewConnection`) while an event
  loop runs leaves the server's own notifier to call a blocking
  `accept()` for a connection already taken: the GUI hung in it. The pool
  accepts by hand only where no loop runs (`loopLevel() == 0`, a console).
- A client waiting inside a result's callback reads the same worker
  again: a read is safe to nest, a message being taken off the buffer
  whole, and a guard against nesting made that wait spin to its deadline.

Measured 2026-11-16 on mini, the manual's plate (36 holes filleted, 134
faces, 41 frames, `core/animation/workers.py`): made here 5.6 s; by the
pool 2.3 s for the 40 not kept, five workers at the peak holding 72 MB
each, none made here, none failed (phase 0: 2.5 s). Tests: TestWorkerPool
12, TestAnimation 70, `tests/gui/animation-workers.py` 19, and
animation-cache 27, animation-timeline 50, serve-animation 62,
animation-export-clock 12 unchanged; ctest 1268/1268 (FormWidgets failed
once under `-j 4`, passed alone).

Not done in phase 1: the expression-security grants passed to a worker
(sec 2; done 2026-11-19, sec 23); jobs dropped by `reads` (phase 4).

## 11. Phase 2a, as built: the copy is a version of the log

(2026-11-16.) Phase 2 is in two steps. 2a takes the document the workers
hold from the log; 2b (sec 12) has them read it from the GUI's store
themselves, and 2a's folder is its fallback.

- **The copy.** `WorkerPool` takes a version of the log
  (`Document::_snapshotToLog("workers")`: a row of kind `workers`, an
  unnamed version that retention lets go like any other), waits for the
  log's worker to have written it, and writes it out as an unpacked
  project in the pool's `version/` (`Document::materialiseVersion`, the
  blobs as files) with the file's string table, which a version does not
  carry (log sec 27.50). A worker opens that folder. `WorkerPool` is a
  friend of `Document` for the two. `Preferences/Workers/FromLog` false
  goes back to the saved copy, for A/B.
- **When not.** The log refuses a snapshot while a transaction is open
  (or with the log off): the copy is then saved, as in phase 1.
- **The pose.** Proved, not assumed: `testWorkersFromAVersionTakenMidPose`
  takes the version with the Animation showing its middle frame, and
  every frame the workers make from it has the shape, faces and element
  names of the frame made here. The log records a posed property as its
  rest value (`Animation::heldRestValue`), and what derives from the
  pose is recomputed by the first frame a worker makes.
- **What it saves.** On the main thread, the 64-hole filleted plate:
  `prepareFrames()` with the Animation posed 39 ms, against 420 for the
  saved copy, which puts the design back, recomputes it and makes the
  frame on show again. With no Animation, the version and its folder cost
  47-52 ms against the save's 34: the snapshot is 26 ms of it, the
  folder the rest, which is what 2b moves off this process.
- **And the frame on show** is no longer made again: a pass started at
  the rest frame now has every frame made by the workers.

Tests: TestWorkerPool 14 (the copy a version, a saved copy with a
transaction open), TestAnimation 71 (the version taken mid-pose),
`tests/gui/animation-workers.py` 19.

## 12. Phase 2b, as built: the workers read the GUI's store

(2026-11-16.) The read-only half of log sec 29.7(b), with the GUI the
only writer.

- **The store, shared.** `TransactionStore::openSQLiteReader(path)`: the
  GUI's `log.db` opened read-only through its WAL -- not `immutable=1`,
  which assumes no writer -- of this build's layout only, never migrated.
- **A reader core.** `TransactionLogCore(history, store, blobs)`: the
  counters, names and strings read from the store; no session, no
  environment row, no worker thread; a post is refused, since no worker
  would take it and the next flush would wait for ever. A blob whose
  bytes the GUI keeps in its own blob store (`enc` file: a file, or a
  member of one of its segments, which its worker repacks) is read from
  `blobs/<hash>` instead.
- **A reader history.** `FileHistory::openReader(store, blobs)`: in a
  directory of its own, registered under no file, its hasher filled from
  the store's strings -- under the GUI's ids.
- **The GUI's part.** The version is taken as in 2a; then the blobs it
  reaches (through deltas' bases and attachments too) whose bytes are
  files of this process's store are put out in the pool's `blobs/`,
  named by hash -- a hard link where the blob is a file of its own, its
  bytes where it is in a segment -- and once only: the directory lasts as
  long as the pool, so after an edit only what the edit changed goes out.
  If anything is missing, 2a's folder is written instead.
- **The worker's part.** Its setup names the store, the version and the
  blobs; it opens the reader history, writes the version out as an
  unpacked project in its own folder (`materialiseVersion`, as 2a did in
  the GUI) with the reader's string table, and opens that.
- **A lease.** `TransactionLogCore::holdVersion(num, hold)`: while the
  pool's copy stands, retention does not evict its version, so a worker
  started later -- grown, or after the idle ones quit -- still reads it.
  Released when the copy is dropped. Explicit evictions (a squash, a
  compaction) are the user's and are not held back; a worker that then
  finds the version gone answers `unfit`, and the frames are made here.
- **Settings**: `ReadStore` of Preferences/Workers (true); false writes
  2a's folder.

- **A version's claimed values, in a folder** (found by this work, fixed
  in `Document::materialiseVersion`, which every checkout shares): a
  snapshot lets the log claim a property whose value it holds (log sec
  23.3), and the files that value's Save wrote -- a fillet's edge list,
  `<FilletEdges file="Property.txt"/>` -- are attachments of the value in
  the log, not entries of the version. A folder written from a version
  had no such file: a worker's fillet restored with no edges ("Edge link
  size mismatch"). Two values captured apart may also give the same name
  -- two fillets, each "Property.txt". A composite entry is now composed
  for the folder with each part's attachments beside it, a name already
  taken made the value's own (its stem, the attachment's hash, its
  extension) in that part's fragment. In-process versions read the
  values another way and were right before.

Measured on the 64-hole filleted plate, posed: `prepareFrames()` 26 to
28 ms on the main thread -- the snapshot and the blobs put out -- against
39 for 2a and 418 for the saved copy.

What phase 3 has to gain, measured before it is built (console, the
same plate, 20 frames on disk each way, read back in turn): a frame this
process wrote 14.8 ms, a worker's -- the same format, its strings taken
in by content -- 16.7 ms. Import by content is about 2 ms of a frame's
read-back here; in the GUI the floor is the view rebuilt for the shape
(~150 ms, sec 6), which only phase 5 removes.

Tests: TestWorkerPool 17 (two fillets' edge lists, both ways; the store
read, only the edited shape's blob put out again, the version held past
retention while the pool holds it and let go after), TestAnimation 71,
`tests/gui/animation-workers.py` 19.
## 13. Phase 4, as built: the workers move along the log

(2026-11-16.) An edit no longer kills the workers. It drops the jobs it
reaches; the workers stay, and the next copy reaches them as the rows
between the two versions.

- **The edit.** The pool watches the document as before (a write with
  `WriteEffect::Dirty`, not inside a recompute, not an Animation's), and
  now an object made or deleted and a dynamic property added or removed,
  which change no value. Any of them makes the copy **stale**, and hands
  back `Cancelled` ("the design changed") the jobs the edit reaches:
  - `Job::reads` (Python `submit(..., reads=[...])`, objects or names):
    the objects the job's result is made from. A job is reached when the
    edited object, or an object that depends on it
    (`getInListEx(true)`, an expression's hidden links included), is
    among them -- the rule an Animation drops its frames by. A job that
    names nothing is reached by every edit.
  - A running job that is reached runs on; its result is thrown away.
  - What is not reached runs on, on the copy it was queued for: nothing it
    reads changed, so the copy it runs on does not matter.
  - `WorkerPool::designChanged(obj)` for a change the pool does not see:
    an Animation's tracks, start, rate (the Animation passes itself, so
    what reads its Time is reached).
- **The next copy** is taken at the pool's next use, `start()` or
  `submit()`, not at every commit. An implicit transaction (what a script,
  or a GUI event that is no command, wrote) is committed first, as a save
  commits it, so that its row is there to move along; an explicit
  transaction still open means a saved copy, as before. The version is
  taken and held, the one before let go (a worker moving from it reads
  the rows after it and the values of the new one), and only the blobs
  that are new go out (sec 12).
- **Each worker** is sent `setup` again, with `from`, `fromSeq` and
  `toSeq` when it is on a version of the same store. It reads it after
  the job it is on; a job sent after it is made on the new copy, since a
  socket keeps order. It answers `ready` with `moved` and the seconds it
  took. The old copy's directory goes once no worker is on it.
- **In the worker**, the move is the log's own checkout fold (log sec
  27.34): the reader brought up to date (`TransactionLogCore::
  refreshReader()`: the counters, the names, the strings the GUI minted
  since), a `TransactionLog` cursor at `from` over the reader, and
  `Document::_moveAlongLog(fromSeq, toSeq)`: objects made and removed,
  dynamic properties, every value that differs restored, nothing
  recomputed, the touched state as the rows end. Where the rows cannot be
  folded (a value the store no longer has), where the worker is on a
  saved copy or a folder, or where a write no transaction recorded came
  in between (undo and log both off), it opens the version whole.
  - The worker's document is now a version document of the reader's
    history (`_restoreAsVersion`, as `openFileVersion` reads one): its
    strings and blobs are the reader's, found in the store by hash, so a
    move goes on reading the same. The folder it was read from goes with
    the document.
  - A reader never writes the store: `putBlob` only holds the blob, and a
    cursor's constructor sets no meta.
- **String ids.** A worker gives new strings ids from a block the pool
  names, `2^30 + n * 2^24` for worker `n` (a string of its own marks the
  block's start; the pool names none if its own ids reach there). The
  GUI's strings read in at a move, under the GUI's ids, then never meet
  one the worker gave. This is the first half of phase 3's blocks; the
  results still come back by content.
- **Directories.** `Info::directory` is now the pool's: the settings, the
  logs, the results' files (`out/`), the Animation's string tables, the
  blobs put out, the copies -- gone with the pool. `Info::copy` is the
  copy standing (`copy-<k>`), gone at `stop()`. `Stale`, `Moves`,
  `Reopens` say what happened.
- **The Animation** gives each job its reads: what its tracks write
  (through strips, in the Animations they play), what reads its Time,
  what is touched already, and every object depending on those; none
  with `Recompute` full, which recomputes everything. An edit drops the
  frames it reaches as before; its jobs, and the frames made and not
  taken in yet, go only if the edit reaches them.

Found by this work, fixed in `TransactionLogCore::putComposite`: a save
stores each property's value as a part of its version, and the log holds
it from then on, so the next snapshot claims it and skips its save. A
list property's file -- a fillet's `Fillet.Edges.bin`, written by the
save as an entry of its own -- was not attached to the part. Every
version taken after a save, until the fillet was edited again, named a
file it did not carry: a worker's fillet, or one read from such a
version in process, restored with no edges ("Edge link size mismatch").
A part stored unclaimed now takes the files its fragment names among
the save's other entries as its attachments, as a commit's capture has
them.

Measured 2026-11-16 on mini, the 64-hole filleted plate, one worker
warm, from `submit()` to the result after an edit and a recompute (the
snapshot, the blobs, the worker's part and the job): moved along the log
91-93 ms; opened whole from a folder (`ReadStore` off) 105-119 ms; a
worker started cold for it, as phase 1 had to, 312 ms. Each answer was
the volume of the fillet here. Most of what an edit saves is the process
kept warm; the fold saves the rest of the open, and more on a larger
document, where an edit changes less of it.

Tests: TestWorkerPool 23 (an edit dropping the jobs that name nothing and
moving the worker, same process; a job an edit does not reach running
on; three edits with shapes changed, an object added and one removed,
each a move; an object added or removed alone; undo off, still a move;
from a saved copy, a reopen, the fillet's edges there; the file a save
wrote with its value), TestAnimation 72 (an edit dropping the frames,
the workers staying, moving, and their frames those made here; an edit
beside the frames leaving them), `tests/gui/animation-workers.py` 23 (an
edit dropping the frames, the workers staying, the next pass made by
them moved, its frames the edited design; the frame on show now made by
the workers too, the first copy a version).

Not done: a job does not name the version it was queued for; with
`reads` it does not need to. The results still come back as files with
string tables, imported by content (phase 3).

## 14. Phase 5a, as built: a frame meshed where it is made

(2026-11-16.) Phase 5 is in two steps. 5a takes the mesh off the frame's
read-back with no change of behaviour; 5b (sec 16) draws a frame without
materialising what no view draws.

- **Measured first.** `sample` of the GUI's main thread stepping through
  a worker's frames read from disk (the 64-hole filleted plate, 40
  frames, 1 ms samples): of a frame's replay, the view meshing the
  frame's shape (`BRepMesh_IncrementalMesh` in `updateVisual`) about 60%,
  the link element references updated for the new shape 13%, parsing
  the shape 1%. What `docs/Animation.md` sec 4 had said, that the mesh
  made again is not where the time goes, was wrong: a triangulation read
  back keeps its measured deflection, not the one it was built at, and
  with quality decrease allowed the view (and OCCT) accept a resident
  mesh only within a tenth of the ask -- so a frame written with its mesh
  was meshed again all the same.
- **The view says how it meshes.** `Animation::displayHint`, set by
  PartGui: for an object with a `ViewProviderPartExt`, "mesh <deviation>
  <angle>", as `updateVisual` takes them (the `OverrideTessellation`
  preference and the minimums applied). A hidden object too: its visual
  is built all the same when the view asks the scene for its bounds,
  which it does for every frame (a plate's hidden `Cut`, meshed so each
  frame, was a third of what was left after the first cut of this). The
  Animation's jobs carry the hints of every object (`display` in the
  job's inputs); `FrameMeshes` of Preferences/Workers (true) off leaves
  them out, for A/B.
- **The worker meshes so.** `Animation::captureForDisplay`, set by Part's
  App side: a frame's shape is meshed at the view's deflection -- of the
  posed shape's box, the view's formula -- each face's triangulation
  given the deflection it was built at, and captured with its triangles
  and normals (a thread-local switch of `TopoShape::exportBinary`, set
  for that capture only). `Animation.writeFrame(index, file, tables,
  display)` takes the hints from Python too.
- **The view finds it made**: `tessellationIsRedundant` accepts it, and
  `BRepMesh` is not entered.
- **Also fixed**: `waitWorkers()` called from a script in the GUI never
  took a worker's connection -- the server's notifier runs only in the
  event loop, which a poll did not let run. A poll that waits now
  processes the events that are no input; a poll of none (a claim inside
  an evaluation) still does not.

Measured 2026-11-16 on mini, the same plate, a frame read from disk and
the view waited for, three runs each way: the replay (Time set) 76 ms
without the mesh, 34 ms with it; the whole frame 135 ms, 74-77 ms (one
run, the first after a build, 94). A frame from memory is unchanged (56
ms, of it 18 ms replay). The frame's file is larger, 2.6 MB against 0.36
MB. Of the main thread's time on such a frame, the mesh is now 0.2%.

What is left of a frame read from disk: the replay's 34 ms (the view's
fill of its nodes, the restore, the element references, each about a
third) and the drawing after it -- of the main thread's busy time the
bgfx renderer 10%, the render cache 8%, Coin 3%, the GL surface's flush
(the frame presented) 11%, the other widgets 6%. The ruling of
2026-11-16 takes the drawing next: the meshes of the frames to come
prepared before they are shown.

Tests: TestAnimation 73 (a frame written meshed, near three times the
size, a hint it does not know written plain), `tests/gui/animation-
workers.py` 24 (a worker's frame holds the view's mesh; the pictures of
its frames those of the frames made here, as before).

## 15. String ids leased: a result's strings taken in under their ids

(2026-11-16.) The base of phase 6 (a `recompute` job), built with the
Animation's frames as its first user. It replaces the fixed blocks of
phase 4 (sec 13: `2^30 + (n % 63) * 2^24`), which only kept a worker's
own table apart from what it read in, and leaves the import by content
(`RestoreStrings`) as the fallback.

- **Why, measured first.** The import by content rewrites every element
  name of every value read back. On the 64-hole plate (sec 14) that was
  ~2 ms a frame. On a recompute-sized result it is not small and grows
  faster than the names do (`~/works/sw/fcad-probes/worker/p6probe.py`:
  a chain of successive cuts under a fillet, the plate keyed, so a frame
  is a recompute of the whole chain; 8 frames by 1 worker, read back from
  disk, against the same frames made here):

  | chain | objects | element names | worker frame | own frame | by content |
  |---|---|---|---|---|---|
  | 20 cuts | 42 | 2352 | 20.4 ms | 12.0 ms | ~8 ms (3.6 us a name) |
  | 60 cuts | 122 | 13992 | 272.8 ms | 116.7 ms | ~156 ms (11 us a name) |

  A recompute result is in the document at once and stays, so merging
  by id is also what keeps the GUI's table and the worker's the same
  table -- with the fixed blocks it could not be done safely: `insertRows`
  and `merge` set the next id past the highest held, so the GUI's next id
  would land in a worker's block, a save would write that, and a worker
  restarted on the same block would give the same ids again.
- **The GUI's table hands the ids out.** `StringHasher::reserveBlock(n)`:
  the n ids after `lastID()`, which moves past them -- never given there,
  nor after a save (the `lastid` a save writes includes them). The pool
  leases each worker a range in its first setup (`ids {first, count}`),
  16384 to start (`IdBlock` of Preferences/Workers, at least 16), doubling
  at each further ask up to 2^20: what goes unused is never given, and an
  id is 32 bits on Windows, so the ranges stay small.
- **The worker gives ids from its lease.** `StringIDLease`, shared by
  every table of the worker's copy and kept when the copy is reopened;
  `StringHasher::setLease()` makes the three places a new id is minted
  take the lease's next one (`nextID()`), whatever the highest held -- a
  move reads the GUI's newer ids in above the lease. Run out in a job,
  the worker asks (`ids`), and waits for the answer, setting aside any
  other message meanwhile (a setup can come while a job runs, sec 13);
  the GUI answers from `handle()`, which a claim's wait also reaches. No
  range to give (the counter at its end): the mint throws, the job fails
  and the client does it.
- **A result carries the strings its values name.** `captureValue`
  already lists the ids a value refers to (`CapturedValue::stringIds`);
  `StringHasher::rowsOf(ids)` gives them and everything they refer to,
  transitively -- the version's strings as well as the worker's own, so
  a string the GUI dropped since (compaction at a save) comes back under
  its id. `writeRows` / `readRows` carry them in a file (a frame's: after
  its scope, magic `FCAWFR02`; a count plus one, 0 for none sent).
- **The GUI takes them in whole or not at all.**
  `StringHasher::takeRows(rows)`: refused, nothing changed, when an id is
  held with another string; when a string is held under another id (one
  element name would be spelled two ways, and names compare as text --
  this is a string the GUI made itself after the worker's version, or
  another worker did); when a row refers to what is neither held nor
  sent. A row held as it is is skipped. Refused, the frame is read by
  content from the worker's whole table, as before. A disk frame takes
  its rows in at every read, so the save's compaction cannot strand it.
- **The log looks back.** `TransactionLogCore::syncStrings` writes the
  rows past the highest id it stored; rows taken in under a lease are
  below what the GUI gave since. `takeRows` notes the lowest such id
  (`takeLowTaken()`), and the next sync goes back to it -- a version, and
  a worker reading it, would otherwise miss them.
- **Where it falls back, by design.** Two workers that make the same new
  string give it two ids; the first frame read in brings its id, and every
  frame of the other worker naming that string is then read by content.
  For the Animation that is the frames whose topology the version never
  had (a hole gone blind, a face split), made by more than one worker: the
  frames of one pass are the same object at other poses, so their new
  strings are the same strings. A recompute job is less exposed -- an
  object is recomputed by one job, and its names carry its own tag -- but
  two jobs over objects that share an input (a link, a common tool) can
  still meet. Not built: taking in what does not alias and rewriting only
  the names that name an aliased id, which `RestoreStrings` could do with
  a map of those ids alone.
- **Counted**: `cacheInfo()` `StringsById` / `StringsByContent` (reads of
  a worker's frame each way); the pool's `info()` `Leases` and
  `LeasesAsked`.

Measured 2026-11-16 on mini, the probe as above, after: a worker's frame
reads back in the time a frame made here does -- every frame by id.

| chain | worker frame, by content | worker frame, by id | own frame |
|---|---|---|---|
| 20 cuts | 20.4 ms | 11.3 ms | 12.3 ms |
| 60 cuts | 272.8 ms | 106.6 ms | 115.7 ms |

These frames change no topology, so a worker makes no new strings: the
rows it sends are all held already, and taking them in is the check
alone. Frames that do make new strings are the test below.

Tests: Toponaming_tests_run `StringHasherTest` 57 (+5: a reserved block
never given here nor after a save; a lease handing out its ids and asking
for more, a throw when there is none; a worker's strings back under their
ids; all or none on a clash, an orphan, the wrong order, an alias;
rows round trip as bytes), `TransactionLogTest` 107 (+1: rows taken in
below what the store holds reach it at the next commit -- fails with the
look-back taken out), TestAnimation 74 (+1: one worker, the plate grown
past the tools so the holes go blind, leases of 16 so it asks mid-frame;
every frame read by id, the same names when made here, and after a save
and a reopen), TestWorkerPool 23, Document 361, FileBlobs 97, TestPartApp
444, ctest 1268; GUI animation-workers 24, animation-cache 27,
animation-timeline 50, serve-animation 62, animation-export-clock 12,
serve-log 27.

## 16. Phase 5b, as built: what no view draws is held back

(2026-11-17.) Measured first, on the chain of sec 15 (60 cuts of a plate,
each hidden but the last, a fillet left out; 40 frames by 2 workers, read
back in the GUI, the main thread sampled): a frame read from disk took
2024 ms to show, 1875 of them in `evaluateAt`, and most of that a
recompute here -- the cache had dropped the frames.

- **The view built what it did not show.** Part's `SoFCCoordinate3`
  stands before the display mode switch and builds the visual when a
  bounding box traversal passes it, whatever the switch shows; the view
  asks the scene's box at every redraw. So every hidden object whose
  shape changed was meshed and filled at the next redraw: each hidden
  feature of a chain at every recompute, here or not (sec 14 had seen it
  as "a hidden object's visual is built all the same", and given the
  workers the meshes to match). Now `hiddenHere()`: not built when the
  traversal came through the object's own root and its switch shows
  nothing -- not for a link (a root of its own, and `forceUpdate()`), a
  switch override above, a view showing the object on its own. Built when
  shown, as `onChanged(Visibility)` already did.
- **So the workers mesh what is shown only.** The display hint is empty
  for an object no view builds. A frame of the chain was 150 MB with the
  meshes of 60 hidden cuts and 4.1 MB without any; it is 6.2 MB. At 150 MB
  forty frames passed the cache's disk bound (`CacheDiskLimitMB`, 4096):
  the first frame shown dropped twelve, and they were recomputed here.
- **What no view draws is held back.** `Animation::showAt(t)` is Time set
  for a picture: the player's tick, the timeline's scrub, an export of
  pictures (`videoexport`). A kept frame then puts back, of the geometry
  it holds (`PropertyComplexGeoData`), only that of objects a view draws
  (`Animation::drawnHere`, set by PartGui by the rule above; unset, as
  with no GUI, all are drawn). The rest is held back (`Owed`): a copy of
  the frame's value, or the bytes read from its file, unparsed -- a frame
  with any held back stays on disk only. Numbers, placements, anything
  else are put back as before.
- **Put in when something may read it** (`settle()`): Pause, the end of
  a scrub, a selection while playing (the player watches it), Time set
  (the frame put back whole), a recompute (`signalBeforeRecompute`, and
  before a frame made here), an edit or an undo (`signalBeforeChangeObject`,
  any write not the Animation's own), a save. Stop and a deactivation
  touch what is held back instead, so the recompute from the rest values
  makes it, rather than putting it in to be replaced. An object shown
  since is put back at the next frame. A read from Python while playing
  sees the shape of the last frame put in -- the lag D5 ruled.
- **Counted**: `cacheInfo()` `Deferred` (values held back, ever),
  `Settled` (put in since, ever), `Owed` (held back now).
- **Found on the way**: a change of an object's Visibility dropped the
  frames reaching it, as any change of it does, though no recompute of a
  chain reads it. Put right in sec 17.

Measured 2026-11-17 on mini, per frame shown, the view waited for
(`~/works/sw/fcad-probes/worker/profile-chain.py`, `profile-frames.py`;
`PROF_SHOW=1` steps with `showAt`):

| scene | frame | before | hidden not built | and held back |
|---|---|---|---|---|
| chain, 60 cuts | from disk | 2024 ms | 241-366 ms | 75.7 ms |
| chain, 60 cuts | from memory | 1170 ms | 167 ms | 68.1 ms |
| plate, 64 holes, filleted | from disk | 74-77 ms (sec 14) | 64.7 ms | 55.4 ms |
| plate, 64 holes, filleted | from memory | 56 ms | 52.4 ms | 52.9 ms |

The plate has one hidden object, so there is little to hold back; what is
left of its frame is the drawing (sec 14). Of the chain's 75.7 ms, the
replay is 38 ms: the shown cut's shape read and put in.

Opening a document paid the same (measured 2026-11-17 on mini, a plate
cut by a chain of 40 holes, the last cut shown, saved and opened again in
the GUI, the guard taken out by a temporary switch for the before). The
load paths leave a hidden object alone (`preMeshUndeferredLoad`,
`finishRestoring`; the progressive drain only where the object was hidden
when it was parked -- not always so, sec 18), and the first redraw's bounds
built all 80 hidden visuals anyway: 80 on-demand builds, 35 shapes meshed
from nothing. With the guard none is built, and the CPU from the open to
the view settled is 305 ms against 1071 (progressive load on; 338 against
1092 off). The open itself is the same, 170-240 ms. A hidden cut shown
later is built then, 80-110 ms here. (A hidden object's coordinate node
holds Coin's one default point, not a visual: what to look for to tell.)

Tests: TestAnimation 75 (+1: with no GUI, showAt() holds nothing back),
`tests/gui/animation-shown-holds-back.py` 24 (new: a hidden cut not built
when the chain changes, built when shown; a frame shown holds back the
plate and the hidden cuts, its picture the frame's; settle(), Time set, a
recompute, a selection, Pause, an edit, Stop each put them in, each the
frame's; a frame from disk read no further and staying there; a cut shown
since put back), TestWorkerPool 23; GUI animation-workers 24,
animation-cache 27, animation-timeline 50, animation-export 43,
animation-export-clock 12, serve-animation 62, serve-log 27, and 43 tests
of hidden objects, links, views of their own, loading and bounds: all
pass but five that fail the same with the guard taken out
(edit-on-top-by-preview-and-path, pd-edit-shown-per-view,
pd-preview-per-view, per-view-undo, selection-on-top-hidden-edges) and
drain-clock-step, which needs its clock shim.

## 17. A show or a hide is not an edit of the design

(2026-11-17.) Found in sec 16: an Animation dropped every kept frame
reaching an object whose Visibility changed, and the worker pool every job
reaching it, as for any change of the object. Showing the hidden cut of a
chain dropped the frames of every cut after it. The same went for any
property of a view provider -- a line width, a display mode: each touches
the object's `ViewObject` mirror (`ViewProviderDocumentObject::onChanged`),
which is a change of the object as far as `signalChangedObject` goes.

A colour is not one of them, and still drops: it is the object's own look
(`ShapeColor` over `ElementAppearance`, ShapeAppearanceDesign.md sec
14.6), which what is made from it takes when its shape is set (sec 14.6.2,
`MapFaceColor`). A kept frame holds the later cuts' looks as made from the
old colour; putting it back would put those back. Measured in the GUI test
below: a colour of the third cut dropped the kept frame holding the cuts
after it, through the write to `ElementAppearance`.

What a recompute reads of what the view shows is little, and known:

- **A group gathering its shown children.** Part's shape of an object that
  keeps none of its own -- an `App::Part`, a plain group, a link to one --
  is the compound of its children, the hidden ones left out
  (`Part::Feature::getTopoShape`). A child's Visibility reaches its group
  as a touch of the group's `_GroupTouched` (and `HiddenChildren`), a
  nested group's relayed upward (`GroupExtension::slotChildChanged`). A
  group with a shape of its own, a Body (its tip's), does not read it.
- **An expression naming it**: `Second.Visibility ? 1 : 2`, or a view
  property bound through `Obj.ViewObject.X`.
- **A Python feature**, whose code may read anything: for Visibility, the
  object itself or one linking to it is taken to read it.

`App::writeReaches(obj, prop)` (`WriteScope.h`) is the answer both now
ask. For a property of the design it is what it was: `obj` and every
object depending on it, `getInListEx(true)`. For Visibility, TreeRank, the
`ViewObject` mirror and the two relays it is the readers above and what
depends on them -- empty for a step of a chain or a feature of a Body.
The Animation drops the frames whose recompute met that
(`dropFramesReaching(obj, prop)`) and stops nothing when it is empty; the
pool still marks its copy stale -- the file it is a version of did
change -- but drops no job when nothing reads the change.

Not covered: a C++ feature that reads another object's Visibility in its
`execute()` and is none of the above; its frames would be kept past a show
or a hide. None found (2026-11-17, every `Visibility.getValue()` and
`isElementVisible` under `src/App` and `src/Mod/*/App`): the rest keep the
view in step (PartDesign's one-shown-feature rule, a solid's shown
target), run on demand (Assembly's interference check and frozen shape, a
random colour), or gather through a group, which the relay covers (an
Assembly's parts group; Body's visibility-gated shape is compiled out).

Tests: TestAnimation 78 (+3: a step of a chain shown and hidden keeps
every frame, put back and not made again; an expression reading a
Visibility drops the frames it reaches, made again with the value it reads
now; a child of an `App::Part` hidden drops the cut taking the group, made
again with a hole fewer; a Body's feature shown or hidden keeps every
frame; a step hidden while workers make frames drops no job and no
frame), TestWorkerPool 23, C++ WriteScope/Animation/Worker 5;
`tests/gui/animation-shown-holds-back.py` 26 (+2: a show and a line width
keep every frame; a colour drops the frame holding what follows), GUI
animation-cache 27, animation-workers 24, animation-timeline 50,
animation-export 43, animation-export-clock 12, serve-animation 62,
serve-log 27.

## 18. A hidden object a link does not show is not meshed at an open

(2026-11-17.) The guard of sec 16 changed nothing on the reporter's
`scanner.FCStd` (686 objects, 53 Links, 143 hidden Part features, saved by
a 2025 build at schema 4): opened in the GUI, 138 of the hidden features
had a visual built, with the guard and without it, and the open took the
same time both ways. No bounds walk built any of them. Two other paths did.

- **A Link forced every child.** A Link to an `App::Part` makes a
  `LinkInfo` for each object it shows, down the tree: the Part, its Body,
  every feature the Body claims (`LinkInfo::updateChildren`). Each one
  called `forceUpdate(true)` on its view provider as it was made, and a
  forced view provider is built whatever its Visibility says (`drawn()`,
  sec 16). A child is shown in the link through its child snapshot, whose
  switch follows the child's own Visibility (`LinkInfo::updateSwitch`): a
  hidden one was meshed for a snapshot that draws nothing. 125 of the 138.
  Now a `LinkInfo` forces its object only while it has a snapshot that
  shows the object hidden or not -- the transform and visible snapshots,
  i.e. as the object a link points at (`LinkInfo::updateForced`, from
  `getSnapshot`). A visible child is built anyway; a hidden one shown later
  is built then, as any hidden object is. The force is let go where it
  was, and before a delete too (`extensionBeforeDelete`), undo's reattach
  forcing again what still needs it.
- **The progressive drain built what was hidden by its turn.** A view
  provider whose record names a file of the archive -- a colour list, in
  a file written at schema 4 -- is restored at once rather than in the
  deferred view-provider drain (`restoreCapturedViewProvider`). Making it
  (`slotNewObject` -> `updateView`) asks for its visual before its own
  properties are read: its Visibility is still the default, shown, the
  shape's fault-in lands, and the visual is parked for the drain. The
  record then hides it; the drain built it anyway. With the Link fixed
  alone, that path still built 133 of scanner's hidden features. The drain
  and its pre-mesh submission now leave one no view draws touched and
  unbuilt (`runDeferredVisualSlice`), which is what an eager load leaves.

Measured on mini, `scanner.FCStd` opened in the GUI, CPU from the open
call to the view settled (two 1 s windows under 30 ms), 2 runs each:

| | progressive load (default) | eager load | migration recompute after the open |
|---|---|---|---|
| before | 13.0-13.3 s, 7.3 s wall, 138 hidden built | 9.8 s, 6.2 s wall, 125 built | 36.5-37.1 s, 15.8-16.0 s wall |
| Link fix alone | 13.2-13.7 s, 138 built | -- | 36.1-36.2 s |
| both | 11.5-11.8 s, 7.3-7.4 s wall, 5 built | 8.6 s, 5.9 s wall, 5 built | 34.5-34.9 s, 15.5 s wall |

The five still built are the ones Links point at directly, hidden in
their own place and shown through the link. The open call itself is 5.0 s
CPU (3.1 s wall) in every case with the progressive load. Pictures of the
settled view, before against after: the same objects, the differences a
sub-pixel shift of the fit that two runs of the same build show as much
of. The migration recompute (468 objects) is 2 s CPU cheaper; its wall
time is the recompute's.

Tests: `tests/gui/link-hidden-child-unbuilt.py` 33 (new: a Link to a
Part holding a Body with a hidden feature, a hidden plain child, and a
Link to a hidden object; saved at the current schema and at schema 4,
each reopened progressive and eager: the hidden children neither forced
nor meshed, the link's direct target forced and meshed, the link drawing
the Part, a hidden feature shown later built then. The tree before fails
16, with the Link fix alone 2). GUI tests of links, loading, drains,
hidden objects and views of their own, 36: all pass but
pd-edit-shown-per-view and pd-preview-per-view, which abort as they did
before (sec 16).

## 19. Phase 6, as built: a recompute made by a worker

(2026-11-17.) The second client of the pool (D6): `App::WorkerRecompute`
hands a document's recompute to a worker and puts the result in when it
comes, while this process carries on.

- **Measured first** (console, the reporter's `scanner.FCStd`, 686
  objects): its migration recompute executes 468 objects in 10.3 s, and
  the objects it reaches (527) are one group by their dependencies -- the
  largest group is the whole recompute. Splitting a recompute over
  workers would gain nothing on it; a job is one recompute. What it gains
  is the window: the GUI recompute takes 15.5 s, frozen.
- **One hook, both sides** (`App/RecomputeHook.h`). While a hook is
  installed for a document on this thread, `Document::recompute()` asks it
  before each object it would execute, and tells it after each one it did
  -- in the recompute loop and in `recomputeFeature()`, where an execute()
  recomputes another object itself (a split its pieces). Everything else is
  the recompute's own: the order, the signals, the touched state, the
  error log, the log's record.
  - In the worker (kind `recompute`), a recorder notes, for each object
    executed, what its execute() wrote (`signalChangedObject`, each value
    once, with the first writer; nested executes are entries of their
    own), whether it came out and its error, and how it left the other
    objects it wrote: touched or clean. The values are captured as the
    recompute leaves them, meshed as the view of the asking process meshes
    them (sec 14), with the strings they name under the leased ids (sec
    15) and the worker's table beside them for a read by content.
  - Here, a supplier makes each object from those values instead of
    executing it: it puts them in (`restoreValue`, a batch per object),
    sets its error or clears it, and leaves the other objects it wrote as
    the worker's execute left them -- a value put in touches its owner
    where the write there may not have (a split writing its pieces'
    `Parent`), and an object touched so would be executed again in the
    loop's second pass: 58 of scanner's were, before this.
- **What a worker cannot hand over** -- answered unfit, the document left
  touched for a recompute here: an execute that makes or removes an
  object or removes a property; one that gives things new numbers (a
  sketch's geometry ids, `Document::nextGeoId`, counted by the hook --
  handed over since, sec 36, when they are the numbers this process would
  give). A
  property an execute adds is handed over: its type, group, doc and
  attributes go with the result, and it is added here as the execute did
  (`Helix._BaseShape1`). What no save writes is each process's own and
  is left out: a shape's cache (`Prop_NoPersist`), the document's
  bookkeeping under an upstream name (`_ObjectUUID`, `Property::Legacy`).
- **What is made here by its type** (`RecomputeHereTypes` of
  Preferences/Workers, prefixes, `TechDraw::` by default): an object
  whose result is not all in its properties. A TechDraw view keeps its
  geometry in members and finds its hidden lines in threads that end
  after its execute(); a worker's values would put in a view with nothing
  to draw. The worker skips them; the recompute here executes them.
- **A value put in is not checked again**: `PropertyPartShape::
  validateShape` skips under `RecomputeHook::PuttingIn`, as it does for an
  undo. The worker checked it, fixed it where FixShape says, and its
  `InvalidShape` comes with it. On scanner that check was 91% of putting
  the result in (4.1 s of 4.4).
- **The job and its edits.** `reads` is what the recompute reaches, so an
  edit of any of it, or of anything it depends on, drops the job (sec 13);
  an edit between the result's coming and its being put in drops the
  result the same way. A recompute run here meanwhile takes the result if
  it came (`Borrowed`), waits for the worker if it is making it, and takes
  a queued job back and does it itself. Nothing depends on it: a recompute
  the workers did not make leaves the document touched, as it was.
- **Python**: `App.workerPool(doc).recompute(objs=None)`, `recomputing()`,
  `waitRecompute(seconds=-1)`, `cancelRecompute(reason)`,
  `recomputeInfo()` (`Applied`, `Borrowed`, `Cancelled`, `Failed`,
  `Unfit`, `Supplied`, `ExecutedHere` with `ExecutedHereNames`,
  `MadeHere`, `Unused`, `ById` and `ByContentWhy`, `WorkerSeconds`,
  `ApplySeconds`, `Bytes`, `Reason`).
- **The GUI** (`Gui/WorkerRecomputeGui.*`): Std_Refresh and the migration
  prompt's Yes (one document) hand the recompute over when
  `RecomputeCommand` of Preferences/Workers is on -- **on by default**
  since 2026-11-18 (sec 20, the worker's results matching the GUI's),
  "Recompute in a worker process" in the Document preferences; it was
  off at first because the result comes later than the command returns,
  which no caller of a recompute expects yet. The status bar says when it is made and how
  long each side took; one the worker failed or could not make is run
  here.

Measured 2026-11-17 on mini, `scanner.FCStd`, its migration recompute
after the open, 2 runs each (GUI: the view settled first; a 20 ms timer
says how free the window is):

| | made here | made by a worker |
|---|---|---|
| console: put in / its time on this thread | 10.3 s / 10.3 s | 13.2 s / 0.6 s start + 0.28 s put in |
| GUI: longest stall of the window | 7.5 s | 1.5 s (start) |
| GUI: lost in stalls over 100 ms | 12.6-12.7 s | 4.6 s |
| GUI: CPU of this process to the result | 28.3-28.5 s | 6.8 s |
| GUI: result in / view settled | 12.8 s / 13.8-14.8 s | 16.5 s / 17.5 s |
| GUI: peak memory of this process | 2.2-2.3 GB | 1.8-1.9 GB, the worker 0.2 GB more |

The worker's recompute is 10.2-10.9 s; its result 14 MB with the view's
meshes. In the GUI, putting it in is 3.0 s, of which the 218 TechDraw
objects executed here are part. The 1.5 s of start() is the log's
snapshot (`Document::_snapshotToLog`): a schema 4 file's shapes are not in
the store yet, and each is written out as a blob there
(`PropertyPartShape::makeBlob`, BRep text). That is the log's (oplab's)
part, not changed here.

What came out, compared object by object (volume, area, faces, element
map size, state):

- Console, worker against here: the same, all 405 shapes and every
  state, but Binder032 (below) and two infinite planes whose volume is
  noise either way.
- GUI, worker against here: 15 differ. They are one cause, and it is not
  the worker's: **refine depends on the meshes the faces carry**. The
  same unrefined Mirrored gives 17 faces bare, 19 with the meshes it
  carries in the GUI, 23 meshed at 0.1 mm (`removeSplitter`, either
  process). `ModelRefine::FaceUniter::process` checks a merged face's box
  against its faces' with `BRepBndLib::AddOptimal`, whose
  `useTriangulation` is on: a face with a mesh is boxed by the mesh, the
  merged face exactly, the two differ by more than the tolerance, and the
  merge is skipped. A console process -- every worker -- recomputes
  scanner's Mirrored to 17, the GUI to 19, and everything after it
  follows. Fixed the next day (sec 20): refine, and every App-side box
  whose answer a mesh could move, read the geometry now, and a worker's
  refine is the GUI's.
- The App::Part and link groups, gathered from shown children, come out
  as the GUI's -- the version carries what is shown.
- Binder032 (a sub-shape binder of a plain feature) keeps one mapped name
  more from a worker (`Wire1`, 50 against 49), in some runs; its geometry
  is the same, and its inputs in the worker were checked equal to this
  process's before the recompute. Not seen since (2026-11-20, sec 31):
  three runs, every one of the 405 shapes the same from a worker as made
  here.
- In the GUI, the strings of the result went by content: `takeRows`
  refused, "string 131105 is held here as 772" -- the worker gave a new id
  to a string this process holds under an old one. In the console they
  go by id. Correct either way; the cause is the strings' (oplab's) part.
  Not seen since (2026-11-20, sec 31): in the GUI too they go by id.

Tests: TestWorkerPool 30 (+7 `TestWorkerRecompute`: a Part chain and a
Python feature made by a worker, nothing executed here, its element
names those made here; an error put in with its message, what follows it
left as a recompute here leaves it; an edit dropping the job; a
recompute here taking the worker's result; an execute that makes an
object unfit; a property an execute adds added here; nothing to
recompute), TestAnimation 78, Document 361, TestPartApp 444,
TestPartDesignApp 1073.

## 20. What a recompute made depended on what had been shown

Sec 19 found the GUI and a worker making scanner's Mirrored differently,
17 faces against 19, and nine features after it with it. The cause was
not the worker's: it was that a result depended on which shapes carried a
display mesh -- what had been shown -- and a worker, as any console
process, has none.

**Refine.** `ModelRefine::FaceUniter::process` (modelRefine.cpp) checks a
merged face's box against the boxes of the faces it replaces, to the face
tolerance (1e-7; a fix is tried up to 10 times that). Both came from
`BRepBndLib::AddOptimal` with `useTriangulation` on: a face carrying a
mesh was boxed by the mesh's nodes grown by its deflection plus its
tolerance (BRepBndLib.cxx, the face branch), the merged face, new and
unmeshed, by its geometry. The refused groups of Mirrored were off by
1e-4 to 4e-3 against a 1e-6 window. So a group with one meshed face was
not merged, whatever the mesh's fineness:

| Mirrored, unrefined 24 faces, `removeSplitter` | before | after |
|---|---|---|
| bare | 17 | 17 |
| meshed at 1, 0.1, 0.01 | 23 | 17 |
| every other face meshed | 22 | 17 |

Both boxes, and the wire sort's, now come from the geometry (`false`). A
console recompute gave this already: the fix makes the GUI give what the
console does, and changes nothing in the console.

Measured over 23 files (the tree's PartDesign, Sketcher, CAM and example
files, and scanner.FCStd), every Part and PartDesign object recomputed
with no shape meshed, every other one, and all, each meshed as a view
meshes it, right after its recompute: before, 11 of scanner's objects
came out otherwise with meshes (Mirrored, PolarPattern, two helices,
Pocket021/026/029/034, Boolean001, Chamfer, Fillet007, each 1 to 3
faces more); after, none of the 501 objects differs between the three.
The saved file holds yet another of the old outcomes (Mirrored 19 saved,
18 with everything meshed, 17 now): there was no one old result to keep,
so there is no switch back to it.

What it costs: a recompute of a document saved where a mesh refused a
merge now merges, and a reference to one of the faces merged is lost. A
Thickness on either side face of two stacked pads, made where the sides
stayed apart, says "Invalid face reference" once they merge -- the merged
face is named anew, as when Refine is switched on.

**The same elsewhere.** Every App-side box that reads a mesh by default
was classified by what it decides. Those whose answer can move with a
mesh now read the geometry:

- `TopoShape::getBoundBox` -- Python's `Shape.BoundBox`, which
  expressions and Python features read in a recompute (CAM's stock from
  the model, BIM, Draft).
- `Shape.optimalBoundingBox()`: `useTriangulation` defaults to False now;
  asked for, the mesh still counts.
- Surface Extend up to a face (the natural extension's length, so its
  surface), `makELoft`'s check that two profiles differ (equal boxes to
  `Precision::Confusion()`), a helix's profile centre where the profile
  is a solid's face, TechDraw's view centre (`ShapeUtils::findCentroid*`,
  which asked for the mesh), a boolean's automatic fuzzy value,
  FaceMakerCheese's outer-wire sort, a sketch-based feature's through-all
  length and a hole's thread clip length (a hole writes a depth from it).

Left as they are: boxes used only as a pre-filter before an exact answer,
tools sized "big enough" (sheet metal, splitting tools), boxes of shapes
made in the execute itself or of copies (which carry no mesh), the task
panel's proposals, and FEM's glyph scale.

Tests: `test_refine_does_not_depend_on_display_meshes` (failed before: 4
faces against 3) and `test_bound_boxes_do_not_depend_on_display_meshes`
in parttests/regression_tests.py.

**The GUI against a worker again** (sec 19's probe, one run each): 3 of
686 objects differ, from 15 -- the two infinite planes, by volume noise,
and Binder032 (below). Mirrored is 17 faces in both.

**A worker's names spelled as this table spells them.** A string table
spells a mapped name's index either apart from its text (`#19:3`,
upstream's) or whole; a table restored from a file infers the mode its
entries were written in (`inferIndexedNames`). A worker's copy, opened
from the log, took the new-document mode instead -- on -- where
scanner's table is off. Every name the worker made was then spelled
otherwise than a recompute here spells it, and each reference here to
what the worker made missed its mapped name and was searched for by
geometry when the result was put in: 74 references more than a
recompute here renames. The setup a worker is sent now carries the
mode (`indexed`), and the copy's tables take it. After: the references
renamed are a recompute here's, the result 9.09 MB from 9.24. Test:
`testTheCopySpellsNamesAsThisTable`.

**The setting** (2026-11-18, the user: "make it default gated by a
setting"): `RecomputeCommand` is on by default, "Recompute in a worker
process" in the Document preferences. GUI test refresh-by-worker.

**The values stand in for the execute alone.** The hook made an object in
place of its whole recompute, from `Document::recompute()`, so what a class
does around its execute() was skipped at a put-in: a Part feature holds
its references while it executes and then updates them and reconciles the
shape generations kept for its referrers -- what a later recovery of a
reference searches. `DocumentObject::recompute()` now asks the hook in
place of `execute()` alone; the rest is the recompute's own. A class that
retries its execute within one recompute (a Part feature on copies of its
inputs) gets the same answer; a worker's entry for an object made here by
its type is not sent; an entry that carries nothing is not counted unused
(a link's element: its recompute in the worker came to no execute, here
it does, and there is nothing to put in either way).

**A feature's references in an order of their own.**
`PropertyLinkBase::updateElementReferences()` took them from an unordered
set of pointers. Binder032 is referred to by `Pad050.Profile` (its wire)
and `Pocket039.Profile` (its edges); which went first decided whether the
wire's name, derived from its edges', still matched -- one worker run in
three named the wire. Ordered by owner object id, then property name:
every run is now the same.

Open:

- Binder032: **fixed 2026-11-19** (docs/StringTableContentIds.md sec 14):
  the put-in emptied the document's string table -- a value captured after
  a Mutated binder's copy carried a table that its restore read into the
  document's -- and the geometry search then named the wire. 49 both ways
  now, and every object's names the same as a recompute here. What was
  seen before:
- Binder032: every run the same now, but a worker's 50 against this
  process's 49. Traced (`_updateElementReference` for `Pad050.Profile`):
  here the old name `#1efaa;Wire#1efa8;...` still resolves to Wire1; after
  the put-in it reads as missing, and the geometry search names the wire.
  The decoded names of the binder are the same in both: the worker spells
  the wire's derived name with a new id for the edge name
  `Edge989;:Hb42,E`, which this process holds as `#1efaa` -- its copy of
  that string does not match it by content. The table's and the log's
  copy of it (oplab's). Geometry the same; the reference resolves either
  way.
- In the GUI the result's strings still go by content: "string 131105 is
  held here as 772", 772 being `;SKT;:H4f6,E`, the postfix of one
  sketch's edge names. **Fixed 2026-11-18** (docs/StringTableContentIds.md
  sec 13): the worker's copy held 151 strings of the 41,048 here, because
  the 3D view had put its render properties' documentation in the
  document's table before the open read the file, and the open then kept
  the document's table apart from the file's, which the log stores. The
  marks (`Count` 0) were not it. In by id now, the put-in 2.34 s against
  3.01 s.
- **Worked on 2026-11-19** (sec 21): the open's version is the copy when
  nothing changed since, and the GUI now has one. What was seen before:
- Each snapshot of an unchanged document costs 0.35-0.5 s in the console
  (0.84 s in the GUI at start()), right after the open took one: every
  shape's sharing analysis (`ShapeRefSet::build`, 175 ms in the GUI
  sample) and congruence search (291 ms) run again whether the shape
  changed or not. The pool cannot use the open's version instead: after
  the open of scanner.FCStd the log holds version 1 at row 0 and its head
  is row 1 -- one row written after the open's version. A worker that
  opened version 1 and moved along that row would do; what the row is,
  and whether the open could take its version after it, is the log's.

## 21. The workers' copy without a snapshot (2026-11-19)

`start()` took a snapshot of the document for the workers' copy every
time: 0.43 s on the console for scanner.FCStd, 1.49 s on the main thread
in the GUI, where it was most of what a Std_Refresh by workers cost before
the window was free again.

- **A version nothing changed since is the copy.** `takeCopy()` first
  looks for the newest version of the document's branch with only records
  after it on the branch (`unchangedVersion()`, by `unchangedSince()`; a
  version at the root, seq 0, by its rows having no ops). After an open,
  that is the open's version; after a save, the save's. Preferences/Workers
  `ReuseVersion` (true) turns it off. Console, scanner.FCStd: `start()`
  0.07 s against 0.43 s, touched or not (a touch writes no row).
- **The GUI had no version of the open.** An older file's open takes its
  version in `afterRestore()` (sec 27.62 of the log); in the GUI, the view
  providers' and the views' first writes of the open (a page's `X`/`Y`, a
  view's `Size`, a removed `OnTopObjects`) had opened an implicit
  transaction by then, and a snapshot is refused while one is open. So the
  log held no value current, and every snapshot after serialised every
  shape. The version is now put off until that transaction is committed
  (`_commitTransaction()`), and taken then: the document as the open left
  it, the undo floor after it.
- **In the GUI the version is still not the copy** -- the GUI goes on
  writing after the open (sketches' `SavedNames` and `ProjectedGeometry`,
  views' properties), rows that change the document -- but the snapshot
  `start()` takes now finds every unchanged value current and writes only
  the rest: `start()` 0.55 s against 1.49 s on scanner.FCStd, the longest
  stall of a recompute by workers 720 ms against 1,488 ms. The results the
  same: 686 objects, only the infinite ones' volumes and the tree's
  expanded state differing, as before.
- **Not for a file of the current schema**: its open records the file as
  it is (`onRestore`: Document.xml as read and the blobs), not a value per
  property, and the snapshot at `start()` still writes every shape -- 1.35 s
  for the copy of scanner.FCStd that spells digests, saved by this build.
  Making that version one of values is the log's design (sec 23.3); left.
  Not wanted (the user, 2026-11-19: "No need to snapshot on open"): the
  write is once per open, at the first snapshot after an edit; sec 22 is
  what each snapshot after it costs.

Test: `TestWorkerPool.testTheCopyIsAVersionNothingChangedSince` -- after a
save, `start()` adds no version and the worker reads the document; after
an edit it adds one, and the worker reads the edit.

## 22. A snapshot costs what changed, not the document (2026-11-19)

Measured on the console, scanner.FCStd's copy of the current schema:
after the one write of every shape (sec 21), each `start()` after moving
one object still took 0.66 s. A sample of a loop of one-move snapshots put
72% of it in the congruence search of the shapes' files
(`CongruenceIndex::find`, `docs/SharedShapeStorage.md` sec 12.12): the
area and the volume of shapes, integrated again at every snapshot.

- **The shapes compared against.** A property keeps its own shape's
  invariants from one save to the next (`docs/TransactionLogJournal.md`
  sec 38.11), but the save's index held its stored shapes with invariants
  of their own, new at each save. So every candidate a later shape was
  compared against -- the same key, so the same vertices, but no match --
  was integrated again. On scanner most shapes are such candidates. The
  index's entry now shares the property's kept invariants
  (`CongruenceIndex::add(shape, slot, kept)`), and what a later shape's
  find computes of it is kept for the next save. A shape that changes
  takes new ones, never a reset: the index of a save in progress may still
  hold the old.
- **The key.** `shapeCongruenceKey()` walked every vertex of every shape
  twice per save, in `find()` and in `add()`. No rigid motion changes it
  either, so it is kept with the invariants.

| `start()` after moving one object, scanner.FCStd (schema 5 copy) | before | after |
|---|---|---|
| console | 0.65 s | 0.215 s |
| GUI | 0.72 s | 0.31 s |

The files written are the same: a save after warm snapshots and one from a
cold open give the same objects and the same blobs.

What is left, about 55% of the 0.215 s, is `ShapeRefSet::build` -- each
shape's sharing plan made again. Most of it is our OCCT fork's
`GeomTools_Curve2dSet::Add`, which prints every 2D curve to text to merge
equal ones. Not changed.

Test: `ShapeStorage.ShapeCongruenceCases.testASaveOfSavedShapesComputesNoInvariants`
(Python `Part.congruenceWork()`, the counts of keys and invariants
computed in the process): a second save of unchanged shapes computes none
(before: 3 keys, 1 length, 1 area, 1 volume), an edit one key.

## 23. A worker decides expression permissions as this process does (2026-11-19)

Sec 2 said a worker has the GUI's trust: the same expression-security
grants and policy. Phase 1 left it out. A worker read its own
`grants.json` (the same user directory, so the same file) once, at its
first check, and decided by that. What it did not have:

- the `--grant` overrides and the `--policy` file of this process;
- the session answers of the Document Permissions panel, which no file
  holds;
- a grant given or taken back after its first check. A grant taken back
  here still let the worker evaluate what this process now refuses.

And a check refused in a worker went nowhere: the expression failed, the
object's error was put in here as a recompute's result, and the user was
never asked -- the pending request was the worker's.

**The state goes with the work.** `Runtime::exportState()` is what decides
here: whether enforcement is on, the overrides, the session answers and the
store (`GrantStore::toText()`). The setup a worker is sent carries it, and
a job carries it again whenever it has changed since the worker was last
told -- a grant or a revocation reaches a worker before the next job it
runs. The worker adopts it (`Runtime::adoptState()`) and decides by it
alone: it never reads or writes `grants.json` from then on. Once answers
are not carried: they are for the re-run here they were given for.

**A refusal is answered here.** A check that refuses in a worker -- a deny
or a prompt -- counts (`Runtime::refusals()`), and a job during which one
did answers unfit: a recompute leaves the object to be made here, a frame
is made here. Here the check is made again, recorded in the audit log and,
where it may be granted, asked for. The worker writes no audit line and no
pending request for it.

Test: `TestWorkerRecompute.testAWorkerDecidesPermissionsAsHere`: an
expression reading `_app` (app.query, which a document must be granted)
under a session grant here is made by the worker; with the grant taken
back, the worker's job is unfit, the object is made here, refused, and the
request is pending here. Without the state sent, the first part fails: the
worker refuses what this process granted.

## 24. An export made by a worker (2026-11-19)

The user, 2026-11-19: "work on export", the looks being the objects' now
(docs/ShapeAppearanceDesign.md sec 14.6.7: the exporters read what an
object draws through the object, with no view provider). Std_Export of a
STEP or an IGES file -- ImportGui's in the GUI -- is written by a worker
from its copy of the design, and the window is free meanwhile.

**The kind.** `export`, in `freecad/worker.py`: `Module.export(objs, file
[, options], **keywords)` on the worker's copy, the call an export here
makes. Its inputs name the module, the objects (in order), the file, the
options and keywords, and a file of this process's Preferences as they
were when it was asked for: a worker's own settings are from when it was
started, and the exporters read theirs there -- the STEP header's author
and company, the scheme, the units. The STEP and IGES writers' settings are
OCCT's process globals, which Part sets from the preferences once, when it
loads: `Part.applyExchangeSettings()` sets them again
(`OCAF::ImportExportSettings::initialize()`). An object the copy has not
is unfit.

**Pinned to the design as asked for.** An export is of the design when the
user asked, not when a worker gets to it. `Job::pinned`: the job is made on
the copy standing when it was submitted. No change of the design drops it
(`reads` is not looked at); when a newer copy is taken, a pinned job of the
old one is handed, before the word to move, to a worker on that copy with
nothing to do (a socket keeps order), its copy's directory and log version
held until it is done (`heldCopies`, released by `pruneCopies()`). A pinned
job no worker on its copy can take then -- every one busy, or none
connected yet -- comes back Cancelled ("the design changed before a worker
could make it"). A worker that dies over a pinned job tries it again only
while its copy is the one standing.

**The client** (`Gui/WorkerExportGui`, from `Gui::Application::exportTo`):

- Only a module in `ExportModules` of Preferences/Workers
  ("Import;ImportGui;Part;Mesh"), and of ImportGui only STEP and IGES: they
  are Import's (`ExportOCAF2::objectColors()`/`objectAppearance()`, the
  looks through the object). ImportGui's glTF reads render settings only
  view providers have (`Render_*`), and stays here; so does a module that
  chooses its own objects (`exportSelection`). `ExportCommand` of
  Preferences/Workers, on unless set off: "Export in a worker process" in
  the Document preferences.
- The options are asked for here, where the module's dialog is (ImportGui's
  STEP dialog), and go with the job as Import's keyword arguments
  (`exportHidden`, `keepPlacement`). The legacy exporter, an option Import
  has no keyword for, or options that are not JSON: exported here, with
  the options asked for, and not asked again.
- The macro records the export as if it had run here.
- Done: the status bar says so, with the worker's seconds, and the file is
  added to the recent ones as an export here adds it. The exporter failed:
  "Export failed" with its message, as here. The worker died over it: told,
  and not tried here, where whatever ended the worker would end the
  session. Unfit or cancelled: exported here if the document did not change
  since it was asked for; otherwise told, to export again.

**The worker's copy is named as the document.** A STEP file's root is named
by the document's name (`ExportOCAF2`, several objects), and a worker named
its copy `Copy`. The setup now carries the document's name and label; the
copy takes them, and a copy saved for the workers is saved under the name.

**What a worker writes is what the document reopened writes.** Compared
with an export of the live document here, a worker's file differs where an
export of the same document saved and opened again here differs too, and
nowhere else:

- a colour that is not on a 1/255 step -- the default material's diffuse
  0.9 -- is written from the float here and from the 8 bits a document file
  keeps of it after an open (0.90196104 against 0.90196080);
- the shapes read back share their equal geometry, and the writer meets it
  in another order: two directions trade a zero's sign.

And two files written by two processes differ anyway: OCCT numbers the
assembly usages by a count of its process, and writes the colours' groups
(`STEPCAFControl_Writer`, `myMapCompMDGPR`, one per shape) in the order of
a map hashed by the shapes' addresses -- the same saved file, exported in
six processes here, came out in two orders. Neither is changed: the first
is the document's precision, the second OCCT's (our fork; not touched).

| scanner.FCStd (schema 5 copy), its 76 shown shapes to STEP (19.6 MB), console | this process held | file written after |
|---|---|---|
| here | 3.11 s | 3.11 s |
| by a worker, none running | 0.07 s | 4.79 s (the worker's start, then 3.10 s) |

Tests: `TestWorkerPool.testAPinnedJobIsMadeOnItsCopy` (an edit and a newer
copy while it runs: it is made on its copy, which stays until it is done),
`testAPinnedJobNoWorkerTookIsCancelledByANewerCopy`;
`TestWorkerExport`: a box with a painted face, a cylinder and a link
overriding its colour -- the worker's file has the geometry of the
reopened document's export byte for byte and the same colours read back;
an edit, a recompute and a newer copy after it was asked for leave the
file the design as asked; a preference set since the worker started (the
STEP company) is in its file; an object the copy has not is unfit. GUI test
`tests/gui/export-by-worker.py` (12 claims): Std_Export of a STEP file
returns with the export with a worker; the file comes, the box edited and
recomputed right after the command written at its old size, its faces'
colours right; set off, it is written here at once, with the colours the
worker wrote.

## 25. A geometry check made by a worker (2026-11-19)

Part_CheckGeometry ran BRepCheck_Analyzer and, when asked, OCCT's
BOPAlgo_ArgumentAnalyzer on the GUI thread, a progress dialog the only
thing left to the user. Measured on the console, scanner.FCStd's 76 shown
shapes: BRepCheck alone 3.4 s, with the BOP check 43.2 s, one shape
(`AxisBottom`, 35 faces) 14.2 s of it. The BOP analyzer is also where OCCT
fails hardest on bad geometry. The check now runs in a worker by default,
and the panel fills when it comes.

**One check, two places.** The panel's walk moved to Part App, unchanged in
what it finds: `Part::GeometryCheck::check(shape, options)`
(`Mod/Part/App/GeometryCheck.*`), Python `Part.checkGeometry(shape,
options)`. A finding names its shape by position -- its type and its index
among the checked shape's shapes of that type (`TopExp::MapShapes`), the
index the panel names an entry by (`ResultEntry::buildEntryName`) -- and
the finding it is under. The panel makes its entries from findings
(`putFindings`), on the shape it holds, whether they were made here or by
a worker; the options are the panel's settings, read here and sent. Two
things moved with it: the BOP check's entries are put on the checked
shape, not on the copy the analyzer is given (`BRepBuilderAPI_Copy` keeps
the order, so the names are the same), and each such entry refs the
separator it draws its box in (it ref'd its parent's).

**The kind.** `part.check` (`freecad/worker.py`): for each item -- an object
and a subname, `Part.getShape(obj, sub, needSubElement=True)` as the panel
takes it -- `Part.checkGeometry` with the options. Its `reads` are the
objects: an edit of one, or of what it is made from, drops it, and the
panel says to check again.

**The panel.** CheckCommand of Preferences/Workers ("Check geometry in a
worker process" in the Document preferences), on unless set off. The
shape content (`BasicShapes.ShapeContent`) is still made here. A worker
that failed or is unfit: checked here. One that died over it: told, and
not tried here. Closing the panel drops the job, and a worker that has
checked for long is ended (sec 26).

Tests: `TestWorkerPool.TestWorkerCheck`: a bow tie face (invalid, its wire
self-intersecting), two overlapping boxes in a compound (valid to BRepCheck,
faulty to the BOP check) and a box's face: the worker's findings are the
ones made here, with and without the BOP check; an edit of what it checks
drops it. GUI test `tests/gui/check-by-worker.py` (8 claims): the panel
opens with the check with a worker and says so; the results come, both
shapes invalid, the wire self-intersecting, the boxes faulty to the BOP
check; set off, the same rows, made here at once.

## 26. The worker of a long job that was dropped is ended (2026-11-19)

A job is dropped while a worker makes it when its client cancels it
(`cancel()`: the Check Geometry panel closed, a recompute cancelled) or an
edit reaches what it reads (sec 4). Until now its worker made it to the end
and the result was thrown away: a dropped BOP check of the scanner model
kept a worker for up to 43 s, and kept a later job waiting for it the whole
time when the pool has one worker.

**The rule.** A dropped job that has run longer than `EndAfter` has its
worker ended (killed: a worker in OCCT cannot be interrupted). A job that
has run less is left to finish. How long a job has run says little about
how long it has left, and a new worker costs a start, a copy opened whole
rather than moved along the log, and the imports its jobs need. Edits drop
short jobs all the time, and ending a worker for each would replace
workers over and over while someone types. `EndAfter` is the larger of
what a worker took from its start to its copy open, averaged over the
pool's workers (`StartSeconds`, which grows with the design), and
EndDroppedAfter of Preferences/Workers, default 2 s. The worker on the
Mac mini reaches ready in 0.14 s on a small design and 0.26 s in the GUI,
so on a small design the 2 s floor is the threshold.

An ended worker is not a failure: it does not count towards the three in a
row that stop the pool, a dropped job is not tried again, and the queue
goes on, on a new worker if none is left (`Private::endDropped`).
EndDropped (default true) set false leaves every worker to finish.
`info()` says `Ended` (workers ended so), `StartSeconds` and `EndAfter`.

The Check Geometry panel cancels its check in `closed()`, the moment it
closes: it used to do so in its destructor, which runs only when the
deleted panel is collected later.

Tests: `TestWorkerPool`: a minute's job cancelled after `EndAfter` ends
its worker, and the next job is made by a new one well within the minute;
a job cancelled as soon as it runs is finished by its worker, which makes
the next; an edit dropping a long job that reads what was edited hands it
back Cancelled, not Died, and ends its worker; EndDropped off leaves the
worker running. GUI test `tests/gui/check-by-worker.py` (10 claims now): a
check of 625 overlapping spheres, the panel closed after `EndAfter`, and
its worker is gone at once.

## 27. What a worker says is said here (2026-11-19)

A worker's warnings and errors went only to its log, in the pool's
directory, which is deleted with the pool: a Pad's "face is not planar"
made by a worker, or a STEP writer's complaint, was never seen.

**The relay.** A worker attaches a Console observer (`Relay`,
`WorkerPool.cpp`) once it has said hello: everything said through the
Console -- `FC_WARN`, `Base::Console().error`, `App.Console.PrintWarning`
-- goes to the pool as a `log` message, with its level, recipient, content type and notifier.
What the process prints to stdout still goes to the log as before. A log
line (`LogStyle::Log`) goes only when RelayLog of Preferences/Workers is
true (default false), sent with each setup; the rest always goes. Said on
another thread, a message waits under a lock for the next one said on the
worker's main thread, which owns the socket, or for the job's result or
ready, which flush it first: it arrives before the result it belongs to.

**Said with the result.** The pool keeps what came while a worker made a
job with the job (at most 500, then one line saying how many more are in
the log) and hands them over in `Result::messages`. After `done`, those of
a result Done or Failed -- including Failed because the worker died, when
what it said last may say why -- are said here through this process's
Console (`WorkerPool::show`), the notifier "worker N", or "Pad (worker
N)" for one that named one. A client may take them inside `done`: say
them itself, or clear the ones it says another way. Those of an Unfit
result are not said, since the job is done here and says its own, and a
dropped job's are thrown away with it. What comes while a worker has no
job -- opening a copy, moving along the log -- is said at once. Python
results carry them as `Messages`: dicts of Level, Notifier, Text, Worker.

**A recompute's failure, once.** A recompute made by a worker (sec 19)
failing at an object has the worker's Document say "Failed to recompute
X", and the put-in here says it again as it puts in that failure, as a
recompute here does. `WorkerRecompute`'s `done` drops the worker's.
What the object's `execute()` said there stays: it is not run here.

Tests: `TestWorkerPool`: a job's warning, message, error and a warning
said from another thread come with its result in order and are said here
as "worker N", a log line not unless asked for; with RelayLog on, it is,
with what the worker logged opening its copy; an Unfit job's are in its
result and not said; a dropped job's are not said;
`TestWorkerRecompute.testAFailureTheWorkerSawIsSaidOnce`. GUI test
`tests/gui/messages-by-worker.py` (5 claims): nothing in the Report view
while the job runs; after it, "worker 0: careful there" and "worker 0:
that went wrong"; an Unfit job's words not shown.

## 28. An edit's long recompute made by a worker (2026-11-19)

The property editor recomputes as it commits an edit
(`PropertyEditor::closeTransaction`), inside the edit's transaction. That
is the recompute users wait on most: the window is held for as long as
whatever the edit reaches takes to execute. Nothing in the editor uses the
result once it is made.

**What a recompute will take.** `WorkerRecompute::trackTimes()`, started
with the GUI's Application, notes what each object's last recompute took,
by its id. In a recompute here, that is the gap between one object's
`signalRecomputedObject` and the one before it, or the recompute's start.
The gaps add up to the recompute's time, and an object an execute()
recomputes itself is counted on its own. When a worker's result is put in,
the time is the worker's execute()'s (`Supplier::executed`); an object
executed here meanwhile gets this process's time.
`WorkerRecompute::expectedSeconds(doc)` sums those times over what the
recompute would reach: what is touched, and everything depending on it
(`reachOf`, the same set `start()` hands over). An object not made since
the tracking began counts for nothing, and is counted in `unknown`.
Python: `pool.expectedRecompute()` -> (seconds, unknown).

**The editor.** When the edit's recompute is expected to take at least
RecomputeEditSeconds of Preferences/Workers (0.5 s by default) and
RecomputeEdits is on (by default; "Recompute long edits in a worker
process" in the Document preferences), the editor commits the edit first
and then hands the recompute over (`Gui::editRecomputeIsLong`,
`recomputeEditByWorkers`). A transaction left open would have the pool
take a saved copy of the document. If it cannot be handed over, it is
recomputed here, after the commit. A shorter one is made here at once,
inside the transaction, as before: a worker's would come later than that.
Undo is not changed by this. The result put in later goes into the
edit's step: one undo takes back the edit and its result together, and
one redo brings both back (both checked in the console; the GUI test
checks the undo).

Measured on mini, `scanner.FCStd`, an edit of Pad039's Length (22 objects
reached, 6.5 s expected), in the console:

| | made here | made by a worker |
|---|---|---|
| this thread held | 6.6 s | 1.7-2.0 s the first time (the pool starts), 0.45 s after |
| the result in | 6.6 s | 10.5-11 s |
| the worker's recompute / put in here | | 6.5-6.7 s / 0.15 s |

The worker's result came about 4 s after one made here would have. Most
of that was the move along the log: the job ran 2.1 s after it was handed
over to a worker already started. Sec 29 takes it out: 7.3 s now.

After an open, no object had a time, so an edit's first recompute was made
here, and that recompute gave the objects their times. Sec 30 reads them
from the file's recompute records instead.

Tests: `TestWorkerRecompute.testARecomputeIsExpectedToTakeWhatItsObjectsTookLast`
(objects never made are unknown; a 0.3 s execute and what depends on it,
expected 0.3-0.6 s; a quick one under 0.1 s; made by a worker with a 0.8 s
execute, expected 0.8-1.2 s). GUI test `tests/gui/edit-recompute-by-worker.py`
(10 claims), which types into the property editor:
- an Input for an object whose execute() took 1 s: the editor is back in
  0.04 s, the recompute is with a worker, and the result comes, made by
  the worker's process;
- one undo step for the edit, which takes back the edit and its result;
- an object that took no time is made here at once;
- with RecomputeEdits off, the slow one is made here, 1.02 s.

## 29. A worker keeps what it made as it moves across it (2026-11-19)

The move along the log that brings a worker to the next copy (sec 4)
crosses the rows its own last result was put in as. On scanner, after an
edit of Pad039's Length, the step held 7 values: the Length, and the
Shape and AddSubShape of the three objects the worker had just made. The
move restored all 7, and the three shapes took 3.5 s of it.

**Why each was restored.** A move puts in only a value that differs from
the document's: it writes the document's value again (`captureValue`)
and compares the bytes. A worker's own result never compares equal:
- the log's copy was written by the other process, after the worker's
  bytes were read there, under that process's naming: `HasherIndex="0"`,
  and the attachment named `Property.brp` rather than `Pad039.Shape.brp`,
  the shape's bytes themselves equal;
- one value (PolarPattern003's shape) differs in the last digits of a
  location's matrix (`-0.41084317105790380` against `...374`): a
  location read back is normalised, so what was read and written again
  is not what was made.
Bytes cannot show that it is the same value, and comparing shapes by
geometry would cost what restoring them does.

**What the pool tells the worker.** The process that puts a result in
knows which of its rows that was. `WorkerRecompute::apply` notes the log's
`lastSeq()` before and after the put-in, and the objects made from the
worker's values (`Supplier::fromWorker`; one executed here is not), and
tells the pool (`WorkerPool::putIn(job, from, to, objects)`). The pool
holds it for the worker that made the job (`Proc::own`), as long as that
worker has had no job and no setup since, and sends it with that
worker's next move (`own` in the setup).

**What the worker keeps.** The worker checks it too: its last job must be
that one, with no setup since. It moves with a `LogMoveKeep` installed
(`App/LogMoveKeep.h`, a hook for the scope of the move, like
`RecomputeHook`). `_moveAlongLog` notes, for each value a recompute wrote
going forward, the row that wrote it (`LogFold::writer`; any later op on
the same property clears it). It asks the hook of each such value before
it compares, and leaves the value as it is when the hook agrees. The
hook agrees for a value that is:
- written in the put-in's rows;
- of an object made from the worker's values;
- one the worker's last recompute sent (`WorkerRecompute::sent`).
An edit after the put-in is a later write of its own, not a recompute's,
and is put in as before: the Length was. What the worker holds of a shape
is what it sent, meshes included: the mesh for the view is made on the
worker's own shape (`captureMeshed`), not a copy. `ready` says how many
were kept; `info()["Kept"]` sums them.

Measured on mini, scanner, three edits of Pad039's Length in turn, each
recomputed by the worker:

| | before | after |
|---|---|---|
| the move: values restored / kept | 7 / 0, 3.6 s | 1 / 6, 0.2 ms |
| the result in, from the hand-over | 10.8-10.9 s | 7.3-7.4 s (6.6 s made here) |

After the three, the 405 shapes made so were compared with a recompute
here of the same state (volume, faces, element map size, state): none
differs.

Tests: `TestWorkerRecompute.testAWorkerKeepsWhatItMadeAsItMovesAcrossIt`:
a box cut by a rotated cylinder, and a counted feature reading the box.
The box's Length is edited and recomputed by the worker; then its Height
twice, each recomputed by the worker. Each result is right, at least two
moves keep values (`Kept` > 0), and the last one equals a recompute here,
element map included.

## 30. What a recompute took, read from the log after an open (2026-11-19)

A recompute here leaves a record in the transaction log: a row of kind
`recompute` whose script is JSON, with each object's id and the seconds
its execute() took (`TransactionLog::onRecompute`). A file with its
history carries those rows. `WorkerRecompute::expectedSeconds` reads them
once per document, at its first ask (`readRecorded`). It reads the newest
2000 rows of the chain to the head, and keeps for each object the most it
took in any of them: the record of a worker's result put in here holds its
putting in, a fraction of its making. A time measured since the tracking
began comes first. An object with neither is unknown, as before. So the
first edit after an open whose recompute was long when last made goes to
a worker too. A file without history -- schema 4, as scanner is -- has no
records; its first recompute here gives the times.

Test: `TestWorkerRecompute.testAnOpenKnowsWhatARecomputeTookFromTheLog`.
A 0.4 s execute and what depends on it are recomputed, saved and opened
again. An edit with nothing recomputed since is expected to take
0.4-0.8 s, nothing unknown.

**Read without waiting for the log (2026-12-10, register 301).** The
records were read through the log's `store()`, which first waits for every
write still queued (`flush()`): at the first worker recompute's start of a
document, on the GUI's thread, about 1 s on a large document. Now the rows
this session made come from the log's memory (`TransactionLog::recentRows`,
the rows kept for sec 27.63), and the older ones through a reader of their
own (`TransactionStore::openSQLiteReader(path, 0)`, as the log reads another
process's store): no flush, and no wait for a lock -- busy, what is read
stands and the in-process times are what there is. A log with no file has
nothing older to read. Test `testTheRecordsAreReadWithoutWaitingForTheLog`
(the log's writer held, a change queued: the estimate is the same, and no
flush waited for the writer).

## 31. The recompute at the end of an edit, and the open items checked (2026-11-20)

**A PartDesign dialog's OK, a sketch's edit left.** Both end in a
recompute of the document: `TaskDlgFeatureParameters::accept` checks the
feature it made and keeps the dialog open if it failed, and
`ViewProviderSketch::unsetEdit` recomputes what the sketch changed. What
follows the edited object -- the rest of the body, what reads it -- is
the part that can be long. The edited object itself is not a worker's to
make. The dialog has to know at once whether it came out. A sketch's
execute may give geometry new ids, which made a worker's job unfit (sec
19; taken in since, sec 36).

`Gui::makeEditedFirst(edited)` sums what uses the object
(`expectedSeconds` over its InList, sec 28). Below RecomputeEditSeconds
it does nothing, and the caller recomputes as before. At or above it, it
makes the object here (`Document::recomputeFeature`), clears its touch
once it comes out valid, marks what uses it to be recomputed, and says
so. The caller checks the object as it always did, closes its step, and
hands the rest over (`recomputeEditByWorkers`), or recomputes here if
that does not take it. The dialog's OK leaves the feature as made when
its preview made it (upstream c1c9cb63e0), so then only the rest is
made.

**What is marked here goes with the job.** An object marked to be
recomputed (`enforceRecompute`) has nothing in the log that says so: the
worker's copy holds it untouched and its recompute passed it over. The
sketch's Pad was not made again. `WorkerRecompute::start` sends, with
the objects, those of them that must be recomputed here (`touched`), and
the worker marks them before it recomputes.
*Restated in sec 111:* the worker marked every one of them forced, and
so made objects the asking process's skip rule passes over. The job now
says which are forced and which are only marked, with their touched
properties.

What the estimate counts is everything that depends on the edited
object. A recompute skips one whose inputs did not change (a feature
reading `Pad.Length` after a sketch edit), so the estimate can be more
than what runs, and a recompute that turns out short is handed over
anyway.

**The open items of sec 19, checked again on scanner:**
- Binder032's extra mapped name is not seen. In three console runs, a
  worker's recompute and one made here at the same point give the same
  volume, faces, element map size and state for every one of the 405
  shapes, but the infinite datums, whose volume is noise.
- The strings of a worker's result go by id in the GUI too (`ById` True,
  nothing read by content), as they do in the console.
- Found on the way, not the workers': two recomputes here in turn of
  scanner just opened do not give the same element maps. Sketch046 has 18
  mapped names after the first and 16 after the second, Sketch047 16 and
  15, Hole004 301 and 300. A worker gives what a recompute here gives at
  the same point. Scanner is a schema 4 file, and the first recompute
  probably still carries names from the old element-map version.
  **Explained 2026-11-20, not a fault:** each name that goes is a wire's
  that another object refers to -- Sketch046's Wire1 and Wire2 (the
  profiles of Pad039 and Pad040), Sketch047's Wire2 (Pocket023), Hole004's
  Wire3 (Binder033), Binder032's Wire1. A wire is not named when its shape
  is made: `Part::Feature::getExportElementName()` makes its name from its
  edges' the first time something asks for it, and keeps it in the map.
  The first recompute after the open changes the element-map version, so
  every reference is looked up again (`GeoFeature::updateElementReference`
  with `reset`), which asks; the next recompute makes the shape again and
  nothing asks. Asked after it, each wire gives the very name the first
  pass kept, the objects using them are valid after both, and every
  "auto change element reference" is the first pass's (95), none the
  second's. A third recompute is the second. The same on the copy that
  spells digests, where it is these four objects on its first recompute.
- Refine and the display mesh: done in sec 20.

Tests: `TestWorkerRecompute.testWhatIsMarkedHereIsMadeThere`. GUI test
`tests/gui/edit-end-recompute-by-worker.py` (10 claims): a body with a
sketch and a Pad, and a Python feature reading the Pad's volume whose
execute() takes 1 s.
- A length typed into the Pad's dialog, then OK: the dialog closes in
  0.08 s, the Pad is made here, and what reads it comes from the worker.
- A sketch's distance changed, then its edit left: back in 0.1 s, the
  sketch made here, and the Pad and the feature by the worker.
- With nothing long after it, OK makes everything here at once.

## 32. A worker's ids stay above what it has read (2026-11-20)

Found while measuring sec 15 of docs/StringTableContentIds.md, and wrong
since sec 15 here: a file saved after a worker's second job could come
back with "Invalid string id reference" and its table cut short.

- **Why.** A worker is leased a range of ids once (sec 15), 16,384 of
  them, and uses it over all its jobs. This process goes on giving ids
  above that range. At its next job the worker reads those strings (a
  move), and a string it then builds on one of them gets the next id of
  its old range: below the id it refers to. A table is saved in id order
  and read row by row, each reference looked up as it is read
  (`restoreStreamNew`); `insertRows` and `merge` did the same. A fillet
  recomputed by a worker, a second filleted box made here, their cut made
  by the worker: 7 strings of the cut's names referred to a higher id, and
  the file reopened with the error, 61 of 103 strings read.
- **The range is let go.** `StringHasher::nextID()`: when the next id of
  the lease is not above every id the table holds, what is left of the
  range is dropped (`StringIDLease::drop()`, `stale`) and another asked
  for. The pool answers a request that says `stale` with a small range
  (1,024, or `IdBlock` when that is less; the doubling of sec 15 is for a
  job that ran out), cut from above everything it has given. So a new
  string's id is above every string it can be built on, in a worker as
  here. A worker whose table took in nothing higher keeps its range.
- **What holds a reference forward is still read and written.** For the
  files and stores written before this:
  - `restoreStreamNew` takes a row whose reference is not there yet once
    it is; "Invalid string id reference" is for one that never comes.
  - `insertRows`, `takeRows` and `merge` likewise: a row waits for the one
    it refers to when both come together.
  - `saveStream` writes what a string refers to ahead of it when that id is
    higher, and such rows with their id and references in full: the table
    is then one every build reads, older ones too.

The same three objects now: no string referring to a higher id, 2 leases
(the second the small one), the file reopened whole.

Tests: `StringHasherTest.aLeaseBelowAnIdTakenInSinceIsLetGo`,
`rowsReferringToOneFurtherOnComeIn`,
`aStringBuiltOnOneOfAHigherIdIsSavedAndReadBack`,
`aTableSavedInIdOrderWithAReferenceForwardIsRead` (a table as it was
written before, read); `TestWorkerRecompute.
testAWorkersLaterStringsAreSavedAndReadBack` (the fillet, the box made
here and the cut, saved and reopened: every id the cut's names spell is
in the table).

## 33. A script that ends with work on the thread pool (2026-11-20)

Seen while measuring sec 32, not the workers': `ThunderealCmd` died at
exit (signal 11 or 6) when a script ended while TechDraw was still
finding a drawing's hidden lines or faces. 8 of 10 runs of scanner
reopened by a script that then ended.

- **Why.** A view's projection, its faces, a section's cut and a detail
  run on Qt's shared thread pool, and the projection reads the parameters
  when it is done (`DrawUtil::isCrazy`). `Application::destruct()` let go
  of the parameters, the console and the interpreter, and the statics'
  destructors then freed OpenCASCADE's types, with that work still
  running: the crash was in `ParameterGrp::GetGroup()` on a pool thread,
  or in `Standard_Type`'s destructor. The GUI was not hit: Qt waits for
  the pool and deletes it as the `QCoreApplication` goes, which is before
  `destruct()`. The console has no `QCoreApplication`.
- **Fix.** `destruct()` first waits for what the pool runs (at most
  120 s, then a warning), when there is a pool left: in the GUI there is
  none, and asking for it gave null -- the first version called it and
  crashed every GUI exit. `App::isShuttingDown()` (App/ShuttingDown.h)
  is set first: TechDraw's tasks that are queued and not yet begun end at
  once instead of doing their work for no one. What runs cannot be
  stopped.
- **Measured**: the same 10 runs, all exit 0. The GUI tests of TechDraw
  and the workers exit cleanly. `td-stored-hatch` fails one or two of its
  claims with and without this, so that is not this change.

Test: `Document.UndoRedoCases.testAScriptEndingWithThreadPoolWorkWaitsForIt`,
a script that queues a task on the pool which ends after the script does;
the task finishes and the process exits 0. Without the wait the process
ended in 0.37 s and the task never finished. A TechDraw script did not make
the crash happen reliably enough to test with: a console recompute waits
for a view's hidden lines, and only its faces are left running after it.

## 34. An object that crashes a worker costs the worker (2026-11-20)

The user, 2026-11-20: "do 6 first" -- crash isolation as a feature.
Before, a worker that died in a recompute was tried once more, the job
then failed, and nothing said in which object: the objects stayed
touched, the next recompute here -- or every one, once three deaths had
stopped the pool -- ran the object that crashed in the application itself.

- **The worker says where it is.** `WorkerPool::Request::at`: the handler
  tells the pool what it is on, as it changes (a message `at`, written out
  before the next object begins). A recompute's recorder says each object
  as its execute() begins, and the one it is back in when an inner one is
  done. The pool keeps it with the job.
- **A death is put down to its place.** When the worker goes, the pool
  notes where the job was and how the process ended (`endedHow()`:
  "crashed (signal 11: Segmentation fault)", "exited with code 3", "ended
  by the pool"; the socket closing is given a second for the process to
  be reaped first, so a crash is not read as the pool's kill). A failed
  result carries both (`Result::diedAt`, `how`; Python `DiedAt`, `How`),
  and the error says them: "its worker died over it (crashed (signal 11:
  Segmentation fault)), at Crash". A death in an object's execute() is
  the object's: it no longer counts towards the three in a row that stop
  the pool.
- **The object is quarantined.** A recompute job whose workers each died
  in the same object's execute() (`quarantine()`): the object is left in
  an error -- "its recompute crashed a worker process twice (signal 11:
  Segmentation fault). It is not recomputed in this process, which it
  would crash too: change it, or what it uses, to have it tried again" --
  on the object and in the Report view. `Document::_recomputeFeature()`
  asks `RecomputeHook::refuses()` before an execute, and a quarantined
  object is left in that error, not executed: in a recompute here, in its
  own recompute, in a task panel's. What depends on it is not made from
  it. A job given to a worker afterwards says which objects are refused
  (`refused`), and the worker leaves them in the same error: no worker
  dies again over it. Deaths in different places, or with nothing said,
  are put down to nothing -- a worker ended for want of memory, say --
  and the job made the second time quarantines nothing.
- **A change lifts it.** A change to the object or to what it reads
  (`writeReaches`, as a job is dropped; by hand, an undo, not a recompute
  or the Animation) takes it out of the quarantine and its error off. It
  stays *risky* (`WorkerRecompute::risky()`): an edit's recompute that
  reaches it goes to a worker whatever it is expected to take
  (`editRecomputeIsLong`, `makeEditedFirst`, which then makes nothing
  here), so a second crash again costs only a worker. The Recompute
  command gives a recompute to a worker already. In the console nothing
  handed it over: a lifted object ran here (handed over since, sec 37).
- `WorkerRecompute::Info::crashed` (Python `recomputeInfo()["Crashed"]`),
  `WorkerRecompute::crashed(obj)`.

Not built: a sketch's execute gives geometry new ids, which no worker may
(sec 19), so a crashing sketch handed over comes back unfit and is made
here. The macOS crash reporter writes a report for each worker that dies.
Both done since: sec 36 and sec 35.

Tests: `TestWorkerRecompute.testACrashInAWorkerIsPutDownToItsObject` (a
chain Before -> Crash -> After, Crash a Python feature that sends itself
SIGSEGV in any process but the test's: quarantined, refused here, and
given to a worker again no worker dies), `
testAChangeToWhatItReadsHasItTriedAgainByAWorker`,
`testACrashAgainAfterAChangeIsRefusedAgain`,
`testADeathThatDoesNotComeAgainRefusesNothing` (the worker killed from
outside once: made by the next). GUI test
`tests/gui/crash-isolated-by-worker.py` (9 claims): the same chain through
the Recompute command -- the application goes on, the error shown in the
Report view and on the object, Recompute again kills no worker, the crash
fixed and Recompute made by a worker.

## 35. A worker's crash says what was on its stack (2026-11-21)

The user, 2026-11-21: "can we capture crash call stack for diagnostics for
both developer and end user". Before, the pool knew where in a job a worker
died (sec 34) and by which signal, and nothing of what the process was
doing; on macOS no crash handler was installed at all, in the worker or the
application, and the system's crash reporter wrote a report for every
worker that died.

- **The worker writes it, as it goes.** `WorkerCrash::install()`, first
  thing in `WorkerPool::serve()`: a handler of SIGSEGV, SIGBUS, SIGILL,
  SIGFPE, SIGABRT and SIGTRAP, run on a stack of its own (a crash for want
  of stack has none left). With nothing that allocates -- `write()`,
  `dladdr()`, Python's own traceback dump (`_Py_DumpTracebackThreads`, what
  faulthandler calls; `PyUnstable_DumpTracebackThreads` from 3.14) -- it
  writes to the worker's stderr, which is its log in the pool's directory:
  the signal, its code, the address, the sender for one sent; where in the
  job it was (`WorkerCrash::setAt()`, from `Request::at`); every Python
  thread's traceback; the frames of the thread that crashed, each with its
  image, the image's base and the nearest symbol. On macOS the frames are
  walked from the crash context (pc, lr, then the frame records, each
  checked to lie in the thread's stack): `backtrace()` run on the
  handler's stack, which is not the thread's, stops at once and gave no
  frame at all. Elsewhere `backtrace()`, primed at install. On x86_64
  macOS a return into libffi's `ffi_call_unix64` (every ctypes call) is
  followed at libffi's own offsets -- its frame is a block of flags,
  return-value address, saved rbp and return address, not a record --
  where before the walk ended, three frames and none of ours (2026-12-04). The
  application's own crash log (`segmentation_fault_handler`) still lists
  `backtrace()`'s frames, a frame-pointer walk too: on an Intel Mac it
  ends at a libffi frame, and the system's crash report, unwound from the
  images' unwind info, is the one with the rest.
- **It ends the process rather than die of the signal.** `_exit(128 +
  signal)`: a process killed by the signal is what makes macOS's
  ReportCrash write a report, eight of them for one test run before.
  `Workers/SystemCrashReport` (false) dies of the signal instead, for the
  system's report and a core where they are on.
- **The pool reads it back.** When a worker goes in the middle of a job
  (`crashOf()`), the last report in its log: how it ended is said from it
  ("crashed (signal 11: Segmentation fault)", where the exit code alone
  would say 139), the names demangled, the handler's own frames left out,
  and the text goes into the application's crash log (`Base::CrashLog`,
  `<UserAppData>/crash-<time>.log`, an entry "<doc>: worker N (pid P)
  crashed making job J (kind)"), into the result (`Result::stack`,
  `crashLog`; Python `Stack`, `CrashLog`) and, at log level, the Report
  view. The error says where: "its worker died over it (crashed (signal
  11: Segmentation fault)), at Crash; what was on its stack is in
  .../crash-2026_11_21-09_53_57_073.log", and so does a quarantined
  object's (sec 34): "... What was on the worker's stack is in ...". An end
  user has a file to send; a developer has the frames.
- **What it said last is read first.** A worker its handler ends is
  reaped at once, and the pool heard of the process's end before it had
  read the socket: its last `at` was still with the system, and the GUI
  test lost "at Crash" (8 claims of 10 failed). `finished()` now reads
  what is left on the socket before anything else.
- **The frames' lines, away from the main thread.** On the global thread
  pool (waited for at the exit, sec 33): `atos -o <image> -l <base>` for
  each image on macOS -- only where the developer tools are, since
  `/usr/bin/atos` without them asks the user to install them -- and
  `addr2line -e <image>` elsewhere; a return address one back, for the
  call's line. A second entry, "..., the frames with their lines": 0.3 s
  for an image here, `WorkerRecompute.cpp:576`, `Document.cpp:19620`.
  `Workers/CrashLines` (true).
- **The application's own crash, on macOS too.** `Application::init`
  installs `segmentation_fault_handler` on macOS as on Linux (SIGBUS
  added on both): the raw frames to stderr, then the crash log, then death
  by the signal -- the system's report and the dialog a user knows, as
  before. A worker replaces it with its own.

A report as the crash log has it, its lines found (the test's job
`test.fault`, `ctypes.string_at(0)` in a worker; cut):

    ===== 2026-11-21 10:20:46.015  CAUGHT  pid 32350  ...  WorkerRecompute:
      worker 0 (pid 32457) crashed making job 1 (test.fault), the frames
      with their lines =====
    signal 11: Segmentation fault, at address 0x0
    the thread that crashed:
    #0  _platform_strlen + 0x4  (libsystem_platform.dylib +0xe64)
    #1  string_at + 0x70  (_ctypes.cpython-312-darwin.so +0x98b0)
    ...
    #6  _PyEval_EvalFrameDefault + 0x31fe0  (libpython3.12.dylib +0x1e2590)
    #7  App::WorkerPool::serve() + 0x1ad8  (libFreeCADApp.dylib +0x4cc9d8)  WorkerPool.cpp:3162
    #8  (anonymous namespace)::serveWorkerPy(_object*, _object*) + 0x2c  (libFreeCADApp.dylib +0x63fb5c)  ApplicationPy.cpp:661
    ...
    #17  main + 0x498  (ThunderealCmd +0x3598)  MainCmd.cpp:134
    Python:
    Current thread 0x00000001ebb21e00 (most recent call first):
      File ".../python3.12/ctypes/__init__.py", line 525 in string_at
      File ".../Mod/Test/TestWorkerPool.py", line 54 in _fault
      File ".../Ext/freecad/worker.py", line 69 in _run
      File ".../Ext/freecad/worker.py", line 151 in serve

The walk follows the frame records: a function that keeps none, or was
reached by a tail call, is not there (#6 to #7 above skips the calls
between the job's Python and the worker's loop; not chased). A recompute's crash, in a Python feature's execute(), has
them all: `App::FeaturePythonImp::execute()` `FeaturePython.cpp:65`,
`App::DocumentObject::recompute()`, `App::Document::_recomputeFeature()`
`Document.cpp:19620`, `makeRecompute()` `WorkerRecompute.cpp:576`.

Not built then: Windows, where a worker had the CRT's handler, which wrote
its own crash log in the worker's user directory and threw. Built since:
sec 41.

Tests: `TestWorkerRecompute.testACrashSaysWhatWasOnItsStack` (a job reading
memory at 0: the result's How and Stack -- the address, Python's
`_fault`, the native frames down to `App::WorkerPool::serve()` -- the
crash log named in the error and holding the entry, then its lines entry
with `WorkerPool.cpp:` where a tool is, and no new system report).
`testACrashInAWorkerIsPutDownToItsObject` also checks the quarantine names
the file. By hand: `ThunderealCmd -c "os.kill(os.getpid(), SIGSEGV)"`
writes the crash log, exits 139, and macOS's report is made.

## 36. A worker's recompute that gives new geometry ids is taken in (2026-11-21)

The user, 2026-11-21: "Sketcher rebuild external geometry is a separate
step from constraint solving. check if it is possible to split the task or
find a way to sync geo id from worker, because their id counter is local
scope only".

What gives the numbers. A sketch's execute() is `rebuildExternalGeometry()`
then the solve. The solve gives none: geometry keeps its ids. The rebuild
gives a new id only to a piece of a projection no old piece stands for --
a projected face come out in more edges than before, a reference added; a
piece takes the id of the old one named after the same element, then of
the unnamed ones in order. The counter (`Document::nextGeoId`) is the
object's own and file wide (`FileHistory::_lastGeoIds`, kept above every id
the object held in any version or branch), as is `nextObjectCount`, a
body's sheet metal walls and bends. A worker's copy reads them from the
store as of the last save: past them in memory here -- ids given to pieces
since undone -- it would give an id this process gave. Before, any number
given made the job unfit ("the recompute gave things new numbers"), and the
whole recompute was made here.

Splitting the task -- the rebuild here, the solve there -- would make every
sketch two steps in two processes, with the solve waiting on what the
projection reads, and keep the problem for anything else that numbers. The
counters are synced instead:

- **The worker counts on from what this process gave.** The job's inputs
  carry, for each object the recompute reaches, what it gave so far
  (`Document::givenNumbers()`: kind -1 the last geometry id, 0, 1, ... its
  counts). The worker raises its own to them (`noteGivenNumber()`, which
  never lowers one) before it recomputes.
- **It says what it gave.** `RecomputeHook::noteMinted(obj, kind, before,
  after)`, from `nextGeoId` and `nextObjectCount`; a
  `RecomputeHook::Minting` living on the thread notes, per object and
  kind, the count it went from first and to last. The result's output says
  them: `numbers`, [name, kind, from, to]. An object made here that gave
  numbers there (`madeHere`, TechDraw) still makes the job unfit: it gives
  its own here.
- **This process takes them if it gave none since.** Before the result is
  put in (`takeNumbers()`, beside the strings): each object's count here
  must be at most `from` -- else it gave numbers since the job was sent,
  which may be the same numbers for other things, and the result is not
  put in ("Sketch gave numbers here since"). Then each count is raised to
  `to`: what this process gives next comes after the worker's.

Tests: `TestWorkerRecompute.testASketchsNewGeometryIdsAreTakenFromAWorker`
(a sketch projecting a Python feature's face, 4 sides, then 6: a worker
makes it, nothing unfit or made here; 6 distinct ids, the 4 kept, the 2
new above them; a line added here then gets an id above the worker's),
`testAWorkerCountsOnFromIdsGivenHereAndUndone` (6 sides made here and
undone: the worker's new ids are above the undone ones). The second, with
the counts not sent, fails: the worker gives the undone ids again, the
result is refused, and the recompute is made here.

## 37. A script's recompute of what crashed is a worker's first (2026-11-21)

The other limit of sec 34: an object taken out of its quarantine by a
change is risky, and the GUI hands an edit's recompute that reaches it to a
worker; a `doc.recompute()` -- the console, a script, a macro, a command
that recomputes at once -- ran it here, where a crash again is the
application's.

`Document::recompute()` offers the recompute first
(`RecomputeHook::handOver()`, before it marks the document recomputing;
not while a hook is installed, so not a result being put in nor a worker's
own). `WorkerRecompute`'s `handOverRisky()`: when what it reaches holds an
object that crashed a worker before and is not refused now, the recompute
is started with a worker and waited for (`WorkerRecompute::start`, `wait`,
the pool polled); the result is put in; what is left is made here, as
ever. A crash again quarantines the object again, and the recompute here
leaves it in its error. One still refused needs no worker -- it is not
executed anywhere -- and a recompute that cannot be started (no workers,
the pool stopped) is made here. `Info::handedOver`, Python
`recomputeInfo()["HandedOver"]`; `Workers/HandOverRisky` (true).

Test: `TestWorkerRecompute.testAScriptsRecomputeOfWhatCrashedIsAWorkersFirst`
(quarantined, a `doc.recompute()` is not handed over; changed but still
crashing, it is, the worker dies twice and the object is refused again,
nothing ran it here; fixed, the script's recompute is a worker's, and what
reads it is made; with the option off, made here).

The recompute of one object, later the same day: `Document::recomputeFeature(obj)`
-- what a task dialog's preview calls on each change of a parameter, and
a script's `obj.recompute()` -- executed it here. It is offered too, unless
the document is recomputing (asked from another object's execute(), whose
recompute was offered already). `handOver()` now says whether a worker made
it: a result put in, or a death again (the object refused here). Made and
up to date, the call returns; otherwise it goes on as before, and a
refused object is left in its error, not executed. A worker's recompute
of one object also makes what it reads that is touched, as any
recompute of the document asked for that object does. Test
`testOneObjectsRecomputeOfWhatCrashedIsAWorkersFirst` (quarantined, not
handed over; changed but still crashing, handed over, the worker dies, it
is refused again; fixed, made by a worker; option off, made here). A
control build without the `Document.cpp` change fails it: nothing is
handed over and the object runs here.

**The wait bounded (2026-12-10, register 301).** `handOverRisky()` waits on
this process's thread -- the GUI's, for a command that recomputes at once --
and waited without end. A worker's death did not end the wait at once: the
pool puts a job its worker died over back in line once ("the death may not
be the job's"), so the wait took a second worker's start, its copy's open
and a second death. And a job that does not end -- a re-run that hangs
rather than crashes -- held it for ever, since a worker in a job is never
judged stalled (`checkStalled`, sec 75: "the job's time is its own").
Now:

- The handover's jobs are not tried again (`WorkerPool::Job::once`): the
  object crashed a worker before, so its first death is the job's. It
  **dies once**, is delivered Failed and quarantined at once (the error
  says "crashed a worker process", no longer "twice").
- The wait is bounded: `ReadySeconds` (a worker's time to be ready, 300 s)
  plus the job's time, four times what it reaches took when last made
  (`expectedSeconds`: the time each object took when last made here or by
  a worker, else the most of its records in the log; an object never timed
  counts nothing), and at least 60 s. A slow object that once crashed a
  worker is given its own time four times over. Past the bound the job is
  cancelled (its worker ended) and the object the worker was executing
  then -- not said, what it reaches that crashed one -- is left as a death
  leaves it: refused here, in an error that says its recompute "took longer
  than expected" in a worker, not done after so many seconds, and ended.
  It is said once for each object in a session (`FC_WARN`); the error stays
  on the object.
- What next for the user: as after a crash, the object is refused until it
  or what it uses changes; a recompute again does not hand it over, nor
  run it here. A change hands it over again, with the same bound. There is
  no way to have it recomputed in this process on purpose while it is
  refused, short of `Workers/HandOverRisky` false before the change (then
  a change makes it here, where a hang holds the application).

The wait still takes no input: `poll()` runs the events with user input
excluded, so there is no Cancel while it waits; the bound is what ends it.

Tests: `testAHandedOverRecomputeThatHangsEndsInItsBound` (a changed object
that sleeps 200 s in a worker, ReadySeconds 20: the recompute returns in
the bound, 75-120 s; refused, the error, said once; not run here; a
recompute again is not handed over); the two tests above, restated: the
worker dies once, the error does not say "twice".

## 38. Splitting one recompute over workers: measured, not built (2026-11-21)

The question: one recompute made by several workers at once, each taking a
part of what it reaches. Measured on scanner.FCStd (686 objects, the one
large real model here) before building anything, by a console probe
(`critical.py`): a recompute here, each object timed by the gap between
recomputed signals, then over the dependency graph of what was recomputed
the critical path -- the longest chain by cost, which no split beats --
and a list schedule over k workers (ready objects by longest path left),
with 0.3 s charged where an object reads one made on another worker.

| recompute            | objects | here    | critical path      | bound | 2/3/4/8 workers |
|----------------------|---------|---------|--------------------|-------|-----------------|
| as opened            | 466     | 10.30 s | 6.48 s, 9 objects  | 1.59x | 6.48 s each     |
| every object touched | 625     | 10.49 s | 6.58 s, 10 objects | 1.59x | 6.88 s with hops |

One feature is the path: `PolarPattern003`, 1024 copies of a pad around an
axis (5129 faces), 6.46 s of the 10.30. Everything else -- 3.8 s, 37% --
could run beside it, and two workers already reach the bound; more add
nothing. The earlier grouping by connected parts (2026-11-17) found 1.0x,
which was too strict: 520 of the 527 reached objects are connected, but
not in one chain.

What the 1.59x would cost, measured the same day:

- Memory: a worker recomputing scanner peaks at 963 MB resident, this
  process at 425 MB. Resident is not what the worker costs: it counts
  shared library pages and memory malloc has freed but kept
  (reclaimable). Its footprint (`footprint -p`, dirty and compressed
  memory it owns -- what macOS charges it), probe `wfoot.py`: sampled
  every half second or so during the recompute, at most 459 MB (resident
  694 MB then; resident peaked at 910 MB in that run); idle after, kept
  for the next job, 257 MB against 878 MB resident, of which 507 MB was
  reclaimable malloc memory. This process: 207 MB after the open, 239 MB
  after the put-in. A second worker is then a quarter to a half gigabyte,
  not one; the sampling may miss the top of the peak.
- Cores: the pattern alone is 6.58 s wall and 13.66 s CPU -- OCCT's
  parallel boolean already uses two cores on average of the 8. The rest
  would run on the cores left, so the bound is not taken from the pattern.
- The result: two workers' results are one recompute here. Each put-in is
  today one file into one recompute (sec 19), its numbers checked against
  one worker's (sec 36), its ids from one lease (sec 32); a split puts in
  two, or waits for both.
- Its use: a recompute by a worker does not hold the application already
  (sec 19, 28); a split brings only the result closer -- here 10.3 s to
  about 6.5 s plus the second put-in.

Not built. The gain is bounded by the costliest single object, on the one
model measured by one feature, and a split cannot cut an object. For that
feature the other way was measured too: with `ParallelTransform` off its
1024 copies are fused one at a time -- 394 s wall, 565 s CPU -- so the
model already takes the fast way; what is left in it is OCCT's fuse of
1024 solids.

Seconds saved, not the ratio (the user, the same day): a split is worth
what it takes off a recompute someone waits for, and that is mostly an
edit's. The probe again, every object touched (10.47 s here over 625
objects), then each of the 625 taken as an edit: what it reaches (it and
what uses it) made here, against that reach's critical path. No cost for a
second worker's job or put-in is counted.

| saved by a split | edits |
|------------------|-------|
| >= 0.25 s        | 22 (4%) |
| >= 0.5 s         | 13 (2%) |
| >= 1 s           | 4 (1%)  |
| >= 2 s           | 3       |
| >= 3 s           | 2       |

Of the 27 edits whose recompute takes 1 s or more here, the median saves
0.33 s. The most:

| edited             | reach | here   | split  | saved  |
|--------------------|-------|--------|--------|--------|
| XY_Plane007        | 294   | 9.63 s | 6.57 s | 3.06 s |
| Spreadsheet        | 284   | 9.61 s | 6.57 s | 3.03 s |
| Z_Axis007          | 138   | 8.95 s | 6.56 s | 2.39 s |
| Sketch033          | 130   | 8.24 s | 6.57 s | 1.67 s |
| Pad018             | 92    | 7.22 s | 6.57 s | 0.65 s |
| Sketch039          | 119   | 1.34 s | 0.81 s | 0.53 s |

The edits that save seconds are the ones above everything: the
spreadsheet of parameters, an origin plane, the body's first sketches --
and each is a recompute of 8 to 10 s, of which the pattern is 6.5. An
edit inside one branch saves what runs beside it in that branch, a few
tenths at most here.

## 39. TechDraw made inline, and by a worker (2026-11-21)

The user: TechDraw makes most of its recompute in threads; a switch to make
it inline, and a worker to make it where the time says so.

What was there. A view's execute() starts its projection (hidden lines),
then its faces, a section's cut, a detail's piece, a complex section's
aligned pieces, each on Qt's global thread pool, and returns; the rest of
the view is made in the watcher's `finished()`, which the event loop
delivers. The result ends in `ProjectedGeometry`
(docs/TechDrawStoredGeometry.md), written as the last thread ends. Which is
why workers left TechDraw alone (`RecomputeHereTypes`, sec 19): a worker
is a console process, and a console process runs no event loop -- the pool
makes a `QCoreApplication` for its sockets, and nothing dispatches its
events -- so `finished()` never came.

Measured before the change, scanner.FCStd (35 views that project):

- Console, every view touched, `doc.recompute()`: the recompute returned
  after 10.35 s, and no view was ever made -- 0 of 35, Qt events pumped
  for 300 s after. A script or a console that recomputes a drawing gets
  none.
- GUI, the same: the recompute returned after 14.53 s, the threads of 34
  views ended by 14.87 s -- each within about a second of its execute(),
  overlapping the recompute. (`SectionView003` never ends there; the
  three views not recomputed wrote their stored projection once, early,
  at 1.6 s.)

Built. `TechDraw::startMaking(watcher, work, finished)` (`StartMaking.h`)
is the one place the five sites start a thread: `work` on the pool and
`finished` from the watcher as before, or -- where
`DrawView::makesInline()` -- both at once, on the recomputing thread, so
the view is made when its execute() returns. `makesInline()` is always
true without a `QGuiApplication` (a console, a worker), and in the GUI it
is `Preferences::makeInline()`, `Mod/TechDraw/General/MakeInline`
(default false). A failure is told as from a thread, by the progress the
work cancels; one reported while the view is in its own recompute is its
return (`DrawView::m_heldError`, already there).

Measured after, console: the recompute returns after 12.78 s with 31 of
the 35 views made (the four left: `SectionView003`, and the three not
recomputed). The 2.4 s is what the drawings cost made inline, one after
another, where the GUI's threads overlap them with the rest. Tests: the
TechDraw GUI tests td-edit-two-pages 30, td-model-interleave 40,
td-stored-hatch 9, td-undo-stored-projection 13 pass every claim both
with the preference off and on; TestTechDrawApp 25 OK.

A worker makes the views, the same day. What is made here is no longer
every `TechDraw::` type but what `DocumentObject::resultInProperties()`
says is not all in its properties -- the rule an undo already goes by
(docs/MultiViewEdit.md sec 12.10): a TechDraw view whose projection is not
stored (`StoreProjectedGeometry` off), or one still being made.
`RecomputeHereTypes` stays, now empty by default (`TechDraw::` for as
before). In the worker the view is made inline (above) and its projection
stored; here its values are put in, and the view installs them as after an
undo: `DrawViewPart::onChanged` notes `ProjectedGeometry` written under
`RecomputeHook::puttingIn()`, and its `recompute()` override, once the
put-in is over, runs `installStored()` -- the threads of another state
dropped, the stored projection restored (a section's cut, a detail's piece
beside it, docs/TechDrawStoredGeometry.md sec 8), the view and its
dimensions and balloons repainted. Nothing is projected here.

And the time. Here, in the GUI, a view's recompute returns after it starts
its threads, so the gaps between recomputed signals counted only that
start. `WorkerRecompute::noteSeconds(obj, seconds)` sets an object's time
where its making runs on after its recompute; the view notes the time
from its recompute's start to its last thread's end (`noteMade()`, at the
two places its geometry is complete). An edit that reaches a slow drawing
is then expected to take what it does, and goes to a worker by the same
threshold as the rest (sec 28).

Tests: `testATechDrawViewIsMadeByAWorker` (a box's view made by a worker:
Applied, nothing made here, the edges this process makes; with the store
off, made here); a control run with `RecomputeHereTypes` = `TechDraw::`
fails it (the page and the view made here). GUI
`tests/gui/td-recompute-by-worker.py`, 6 claims, three runs: a plate with
144 holes, its view's threads 0.163 s after its recompute returned and the
expected time 0.168 s; the Recompute command after an edit goes to a
worker, nothing is made here, the projection is written only at the
put-in (three writes in one moment: the property reads back in parts,
`Restore` and `RestoreDocFile`), 441 edges, the same as this process
makes. A control build without the noted time fails the first claim: the
view is expected to take 0.004 s.

What all of scanner's TechDraw costs, measured again when the user asked
"for all the pages?": the numbers above timed only the 35 views that
project, to their projection's write. The file has 10 pages and 229
TechDraw objects -- 147 dimensions, 23 projection-group items in 9 groups,
10 sections, 10 images, 7 balloons, a detail, a part view. GUI probe
(`tdpages_gui.py`): every TechDraw object touched, the time until no
projection is written and the main thread (a 10 ms heartbeat) has been
free for 3 s:

| | recompute returned | quiet | main thread blocked |
|---|---|---|---|
| pages closed (the model's own pending recompute in it) | 12.68 s | 13.19 s | 12.80 s |
| the 10 pages opened | -- | 1.93 s | 0.62 s |
| pages open, TechDraw only | 0.95 s | 1.20 s | 1.09 s |
| pages open, every object | 13.04 s | 13.29 s | 13.06 s |

With the pages open, the TechDraw recompute is 0.95 s on the main thread
-- 242 dimension recomputes 0.31 s, 20 projection-group items 0.46 s (the
start of their projections), 15 group recomputes 0.12 s -- and its threads
and the pages' drawing end 0.25 s later. 31 projections are written; not
the three on Page009, whose source `Fillet011` stays touched with its
schema migration pending, so they are never recomputed and draw what they
stored, nor `SectionView003`, whose cut fails. So on this model all of
its drawings cost about a second, eight cores sharing the threads; one
model, of mid-sized bodies -- a drawing of a large assembly is another
matter, not measured here.

On scanner.FCStd, every object touched, a worker's recompute (console,
14.86 s): Applied, nothing made here, 622 objects supplied; of the 35
views, 34 have edges, and visible and hidden edge counts are those this
process makes of each, all 35 (`SectionView003` none, as here).

## 40. The Windows run (2026-11-21)

Worker at 85eb204c7a built and run on Windows 10 (MSVC 14.44, conda
RelWithDebInfo) by the remote session on that box. Two compile errors came
first: `SIGBUS` in `WorkerCrash::what()`, which Windows does not have
(eb7800cda0), and the timeline's lambda named `near`, a macro of the
Windows headers -- main's fix ba6567b985, which Worker lacked, picked
(85eb204c7a). Then: ctest 1267/1267; Document 363, TestSketcherApp 182,
TestAnimation 78 OK; TestPartDesignApp 1072/1073, the one
`TestSheetMetalConvert.testSolidOutside`, failing on main there since
2026-11-16; TestWorkerPool 63/66; the worker GUI tests all pass but two
claims. Every failure was the tests' own, made on POSIX:

- `os.kill(pid, 0)` probes nothing on Windows -- signal 0 is
  `CTRL_C_EVENT`, sent to the console -- so a gone worker never looked
  gone. Tests now ask `_alive(pid)`: `OpenProcess` and
  `GetExitCodeProcess` there.
- `os.kill(os.getpid(), signal.SIGSEGV)` is `TerminateProcess` there: an
  exit with code 11, not a crash. And `ctypes.string_at(0)` does not crash
  either: ctypes runs a foreign call under its own exception handler and
  raises `OSError`. `_crash()` reads at 0 through `faulthandler._read_null()`
  on Windows, which is unguarded.
- A real crash in a Windows worker is told as `crashed (0xc0000005)` with
  no stack and no crash log: the worker has no handler there yet (sec 35).
  The tests say that is so, rather than leaving it out.
- animation-workers counted the ruler labels' ClearType fringes as the
  amber "being made" mark. Colours now count only in runs of three or
  more pixels along a row, which the cache line's frame-wide pieces are
  and a fringe is not.
- The permission test failed in the user's own profile (and passed in a
  clean one): it now revokes what the profile keeps for its principal --
  the same for every new empty document -- before it grants.

Found beside, and fixed: `Base::FileInfo::renameFile()` used `_wrename`,
which on Windows refuses a target that exists where POSIX `rename`
replaces it ("Permission denied (13)"), and `GrantStore::save` used
`std::rename`, the same: on Windows a `grants.json` that existed was never
updated. `renameFile()` is `MoveFileExW(MOVEFILE_REPLACE_EXISTING)` there
now, and the store renames through it.

The permission test failed again in the user's own profile with the
revoke in, and the remote session bisected it to the profile's Pyodide
install: with a runtime there, expressions are evaluated in the sandbox's
image, whose `FreeCAD` facade has `listDocuments`, `getDocument` and the
rest of its app.query calls but no `Version()` -- "No attribute named
'Version'". Reproduced here with `FREECAD_USER_HOME` the Pyodide home. The
test now reads `_app.getDocument(<<name>>).Name`, gated by app.query in
both engines, and passes in both homes, refused after the revoke by each
engine where it should be. The image's missing `Version()` is a gap
between the two engines, not the worker's; left for the sandbox work.

A Windows Error Reporting dialog would hold a crashed worker's end until
someone answered it. None was seen, but no worker had really crashed
there (above), and `faulthandler._read_null()` turns the dialog off
itself, so the tests cannot tell. A worker turns it off at
`WorkerCrash::install()` (`SetErrorMode(SEM_NOGPFAULTERRORBOX)`, MSVC's
abort report too), unless `Workers/SystemCrashReport`: the counterpart of
the macOS report a worker no longer makes.

## 41. A Windows worker's crash says what was on its stack (2026-11-21)

Sec 35 on Windows: a worker that crashes there writes the same report to
its log, the pool reads it back with the same `WorkerCrash::read()`, and
the crash log, the result's `Stack`/`CrashLog` and the error and
quarantine messages name it as on macOS. Built and measured on the
Windows 10 box (MSVC 14.44, conda RelWithDebInfo).

- **First, a worker did not crash at all.** `Application::init` on MSVC
  sets `std::signal(SIGSEGV, segmentation_fault_handler)`, which the C
  runtime's frame around `main()` calls for an access violation, and the
  handler throws `Base::AccessViolation`; this build (`HAVE_SEH`, not
  `_DEBUG`) also sets an SE translator on the main thread, the one a
  worker serves its jobs on. A worker's fault came back as a job that
  failed -- "Illegal storage access! Please save your work under a new
  file name and restart the application!", Died false -- and a crash in a
  feature's execute() as a recompute that went on (the GUI test's object
  even ended Up-to-date). `WorkerCrash::install()` hands the worker back
  to the system: SIGSEGV, SIGILL and SIGFPE at `SIG_DFL`, SIGABRT to the
  worker's own handler, `_set_se_translator(nullptr)`. The main process
  keeps both, for the GUI's sake.
- **The handler is the unhandled exception filter**
  (`SetUnhandledExceptionFilter`), not a vectored one: that one hears
  first-chance exceptions something may yet catch, as ctypes does around
  every foreign call. `SetThreadStackGuarantee(64 KB)` on the serving
  thread leaves room for a report of a stack overflow. It writes, with
  `WriteFile` to the worker's stderr and nothing that allocates, the lines
  of sec 35: `signal` the one a POSIX worker would have died of (an access
  violation, a page not read in, a stack overflow 11; an illegal or
  privileged instruction SIGILL; the divide and float codes SIGFPE),
  `code` the exception's in hex, `address` the address denied (the
  exception's second word) for an access violation and the faulting
  instruction's otherwise; `at`; Python's dump (`_Py_DumpTracebackThreads`
  from the DLL that holds `Py_Initialize`, to fd 2); then the frames,
  unwound from the exception's context by the images' own unwind data
  (`RtlLookupFunctionEntry`, `RtlVirtualUnwind`; a frame with none, a
  leaf or a call through a null pointer, takes its return address from
  the top of the stack). Each frame has its image's base and path and the
  nearest export below it -- none past 64 KB, since FreeCADApp.dll
  exports few of its functions and the nearest named one was megabytes
  away ("PropertyLinkSubList::Save + 0x9c2f9a").
- **It ends the process with the exception's code**
  (`TerminateProcess(code)`): QProcess has that as a crash, and no
  report is made. `Workers/SystemCrashReport` hands the exception on to
  Windows Error Reporting after the report is written. `abort()` (and
  `std::terminate()` through it) is reported the same way, from
  `RtlCaptureContext`, signal 22, code 0.
- **The pool tells it by its code.** `what()` says "exception
  0xc0000005 (access violation), at address 0x0"; How is "crashed
  (0xc0000005)", as `endedHow()` said without a report; the quarantine
  "crashed a worker process twice (0xc0000005)". POSIX output is as it
  was, byte for byte. `read()` takes a code in decimal or hex, and lines
  ending in "\r\n" (Python's dump goes through the C runtime's text mode).
- **The frames' names and lines from the PDBs**, on the thread pool as
  atos and addr2line are (sec 35): dbghelp in the main process, on a
  session of its own, each image loaded at the base it had in the worker
  (`SymLoadModuleExW`), then `SymFromAddrW` and `SymGetLineFromAddrW64`
  -- the function's real name, its offset, "File.cpp:line". An image with
  no PDB keeps what the worker said, so an end user's build without PDBs
  gives no error. 1 s for a report here, FreeCADApp.pdb loaded. dbghelp
  is not thread safe: its calls here (and MSVC name demangling) are under
  one lock.

A report as the crash log has it (the test's job `test.fault`,
`faulthandler._read_null()` in a worker; the worker's entry, cut):

    ===== 2026-11-21 23:11:04.832  CAUGHT  pid 60944  ...  WorkerRecompute:
      worker 0 (pid 57472) crashed making job 1 (test.fault) =====
    exception 0xc0000005 (access violation), at address 0x0
    the thread that crashed:
    #0  0x7ffdae200a79  (python312.dll +0x80a79)
    #1  PyCFunction_GetFlags + 0xc29  (python312.dll +0x161389)
    ...
    #9  0x7ffd9885cd60  (FreeCADApp.dll +0xa2cd60)
    #10  0x7ffd98862b2f  (FreeCADApp.dll +0xa32b2f)
    ...
    Python:
    Current thread 0x0000f300 (most recent call first):
      File ".../Mod/Test/TestWorkerPool.py", line 57 in _crash
      File ".../Mod/Test/TestWorkerPool.py", line 89 in _fault
      File ".../Ext/freecad/worker.py", line 69 in _run
      File ".../Ext/freecad/worker.py", line 151 in serve

and a second later, "..., the frames with their lines":

    #0  faulthandler_read_null + 0x29  (python312.dll +0x80a79)  faulthandler.c:1004
    #1  cfunction_vectorcall_NOARGS + 0x109  (python312.dll +0x161389)  methodobject.c:481
    ...
    #8  Py::Callable::apply + 0x1b  (FreeCADBase.dll +0x7bbab)  Objects.hxx:3257
    #9  `anonymous namespace'::runPython + 0x2e0  (FreeCADApp.dll +0xa2cd60)  WorkerPool.cpp:2756
    #10  App::WorkerPool::serve + 0x277f  (FreeCADApp.dll +0xa32b2f)  WorkerPool.cpp:3177
    #11  `anonymous namespace'::serveWorkerPy + 0x1f  (FreeCADApp.dll +0xc53c4f)  ApplicationPy.cpp:661
    ...
    #23  main + 0x743  (ThunderealCmd.exe +0x29663)  MainCmd.cpp:134

The unwind has every frame down to `RtlUserThreadStart`, the calls
between the job's Python and the worker's loop included (macOS's walk
skips them, sec 35). The worker's own names are rough even where an image
exports much: python312.dll's "#1 PyCFunction_GetFlags + 0xc29" is
`cfunction_vectorcall_NOARGS`. The lines' entry is the one to read.

Windows Error Reporting, measured with a job reading memory at 16 through
`ctypes.c_int.from_address(16).value` -- ctypes' own code, outside the
guard it puts around foreign calls (`kernel32.RaiseException` through
ctypes is caught: "exception: access violation writing ...", the worker
goes on) and not `faulthandler`, which turns the reporting dialog off
itself:

- `Workers/SystemCrashReport` false (the default): the report as above,
  "crashed (0xc0000005)"; no WerFault.exe ran, no report in
  ReportArchive or ReportQueue, no dump, no Application event. The job
  failed in 1.6 s.
- true: the report as above, then WerFault.exe (three of them for the
  two workers the job crashed -- a crashed job is given a second worker),
  two APPCRASH reports in `%ProgramData%\Microsoft\Windows\WER\ReportArchive`,
  Application events 1000 and 1001 ("Faulting module name: _ctypes.pyd
  ... Exception code: 0xc0000005"). No dialog was shown, and no dump
  (LocalDumps is not set on that box). The job took 11.5 s: WER held
  each dying worker for some seconds.

Not done: a crash in the handler is passed on to the system (the flag
`entered`); `__fastfail` (the C runtime's invalid-parameter and purecall
ends) reaches no handler at all; x64 only (a 32-bit or ARM64 worker
writes the report without frames).

Tests: `testACrashSaysWhatWasOnItsStack` on Windows: How "crashed
(0xc0000005)", the address, `_fault`, a FreeCADApp.dll frame, the crash
log named and holding the entry, then, where FreeCADApp.pdb is beside the
DLL, the lines' entry with `App::WorkerPool::serve` and `WorkerPool.cpp:`;
no new Windows Error Reporting report or dump (`systemCrashReports()`
looks there now). `testACrashInAWorkerIsPutDownToItsObject`: the
quarantine names the crash log, "(0xc0000005" for "(signal 11".
crash-isolated-by-worker's claim of the crash log is the same on Windows.
Run there: TestWorkerPool 67/67, Document 363, TestTechDrawApp 25, ctest
1267/1267, crash-isolated-by-worker 10/10, animation-workers,
td-recompute-by-worker, td-stored-hatch, td-undo-stored-projection.

## 42. A recompute split over two workers (2026-11-22)

The user, after sec 38: "Two way split. Go".

**Which halves.** At `WorkerRecompute::start()`, `splitOf()` takes what
the recompute reaches, each object's time as `expectedSeconds()` knows it
(the last here or by a worker, else the log's records, else 0), and the
dependency edges among them. It finds the longest chain by those times
and tries a cut at each of its objects: the first half is the cut, the
chain after it, everything that depends on them, and what they read in
the recompute; the second half is all the rest and what it reads. What
both read -- the chain before the cut among it, a spreadsheet, the
origins -- is in both, made twice. The cut that saves most wins: the
whole's time less the larger half's. A cut at the chain's start would
take everything (all reads the spreadsheet), which is why the cut is
looked for along the chain and not only at it.

It is split when that saving is at least `Workers/SplitSeconds` (1.0 s
then, 5.0 s since 2026-11-22 at the user's word, 2.0 s since 2026-11-23,
sec 59; 0 never splits) and the pool may have two workers. Then two jobs, each
`objects` its half, the same `touched`, `display`, `numbers` and
`refused` cut to it; a worker recomputes exactly what it is sent
(`doc->recompute(objs)`), so the two make their halves of the same
state at once.

**The pool.** It grew by one worker only when more was queued than there
were workers: one half running and one queued is not, and the second half
waited for the first. It now counts the jobs running too
(`WorkerPool::Private::grow`). The other rules stay -- one at a time, once
each worker has made a job, and the memory left must hold one more like
the biggest.

**Putting in.** `State::second` holds the second half's job and result.
`done()` keeps each half's result; the put-in waits until neither half is
running (`making()`), then `supplierFor()` reads the first half's file and
adds the second's (`Supplier::addsOf`, `merge`): only the objects the first
did not make -- what both made is the first's -- their numbers checked
and taken for those only (sec 36; what both made counted the same numbers
from the same start, and the second's would be refused), their strings
taken by id (by content only for one table: a second half that sent none
by id is not taken, and its objects are executed here, as any a worker did
not make). One recompute puts all in. Each worker is told what of it is
its own (`putIn`, sec 29). Either half failing leaves the other put in.
Found by its test and fixed: a put-in did not ask the quarantine (sec 34
asks it only outside a hook), and with one half's worker dead in an object
that object, having no value from the other half, was executed here -- in
this process, which it crashes. The supplier now refuses what is
quarantined. A recompute run here meanwhile claims both jobs.

Info `split`, `splitSaving`, `splitFirst`/`splitSecond` (objects of each
half), `suppliedSecond`; Python `Split`, `SplitSaving`, `SplitObjects`,
`SuppliedSecond`.

**Measured, scanner.FCStd, console** (`fcad-probes/worker/splitprobe.py`),
every object touched, 686 reached, 625 made:

| | from start to put in | worker | supplied (second half) |
|---|---|---|---|
| here | 12.84 s | -- | -- |
| one worker, cold | 16.27 s | 12.78 s | 625 |
| one worker, warm | 13.44 s | 12.85 s | 625 |
| split, second worker cold | 11.64 s | 10.93 s | 625 (270) |
| split, warm | 11.64 s | 10.94 s | 625 (270) |

The halves were 382 and 661 objects, 418 of them in both. Expected to
save 2.79 s, it saved 1.80 s (13.44 to 11.64): the larger half took 10.93
s where the times said 10.06 -- presumably two workers and the pattern's
own threads sharing the eight cores; not chased. A cold second worker cost
nothing seen: the time is the same cold or warm, its start under the
first half's.
What both made, compared object by object (volume, area, faces, edges;
views' visible and hidden edges): the split's results are the one
worker's, all 440; both differ from here in the same six, the `Local_CS`
coordinate systems, whose volume is noise on an infinite plane (1e167).

A `touch()` of the spreadsheet alone reached 6 objects made, not the 284
of sec 38's table: a touch that changes no value changes nothing that
reads it. The edits sec 38 counted are real changes of a value; not
measured here.

Tests: `testARecomputeIsSplitOverTwoWorkers` (two slow branches under
what both read: split, each made by a worker of its own, at once, put in
as one, what both read from the first half; three runs),
`testACrashInOneHalfIsPutDownToItsObject` (the second half's worker dies
in Right twice: the first half put in, Right quarantined and not run here,
what reads it not made from it), `testARecomputeThatSavesLittleIsNotSplit`.

Not done: more than two halves; a half's objects made in the other's
worker when that one is gone; a split of an edit's recompute measured in
the GUI on a real change.

## 43. Page009's views: two references lost in the migration (2026-11-22)

Sec 39 left the three views on scanner's Page009 unmeasured: their source
`Fillet011` stayed touched with its migration pending, so they were never
made. Nothing in TechDraw or the worker kept them back. `Fillet011` needs
`Pocket041`, and `Pocket041` failed ("Part::FaceMaker: result shape is
null"), so nothing after it was made; nor anything after `Helix001`
("Sub shape not found: scanner#Helix.?Face24"). Both are references
followed by geometry, wrong in two ways.

The file was written by OCCT 7.7.2, and its element map version (1.15
.70200.4) is not this build's (1.17.80001.4). The migration recompute
makes every name again, and each reference is found again by the
geometry its element had (`PropertyLinkBase::_updateElementReference`,
`TopoShape::searchSubShape` with `CheckGeometry`). The geometry was the
same; the search was what failed:

- **Two halves of one circle were one edge to it.** `Pocket041`'s
  profile is four edges of `Pocket040`, two pairs of half circles. Each
  half has the other's two vertices, and its trimmed curve, 0 to pi on a
  circle turned half a turn, compares the same as the other's. The
  search returned both, and the reference took the first:
  `Edge78 -> Edge76`, `Edge59 -> Edge58`. The profile became two edges
  twice, and no face. The same holds for the two halves of a cylinder.
  Now a matched edge must also hold the middle of the one searched for,
  and so must each edge of a matched face's outline. A face is matched
  by its outline, and that stays: a point inside the face, tried first,
  fell in the hole a cut had made in the top of a box, and the top was
  no longer found (`ShapeDiffPlainTest.aHoleMoreInAShapeWithNoNames`,
  three `ElementAppearance` tests and three `TransactionBranchCases`).
- **A circle written as a B-spline was another edge.** `Helix001` is on
  `Face24` of `Helix`, a plane face with a circular edge, which OCCT
  8.0 makes as a B-spline of degree 6. `isSame` compares the two ways of
  writing the curve and says no, so the face was not found. Now an edge
  whose curve is written otherwise is the same edge when its vertices
  match and points a quarter, half and three quarters along each lie on
  the other. That holds for an edge searched for itself and for the
  edges of a face.

On scanner, every object recomputed in the console: 524 made, where 25
had stayed touched before and 4 now are: `SectionView003` and
`Dimension012`, which fail, `Page004`, which holds them, and `Group`.
Three are invalid, all three failures of the model's own:
`SectionView003`, whose cut fails; `Dimension005`, on the section that
draws nothing; and `Dimension012`, a distance on an edge that is now a
B-spline. Every shape's volume and area are the file's, to four places
(`LinkGroup001` to 4e-8 relative). 24 objects have fewer or more faces
than the file: OCCT 8 splits faces otherwise. A reference that took the
wrong edge would show in the volume of a fillet or a pocket, and none
does. Of 99 references changed in the migration, 30 moved to another
element number. All are right by that measure.

Tests (`tests/src/Mod/Part/App/TopoShapeSearch.cpp`):
`halvesAreToldApart` (the halves of a circle and of a cylinder, each
finds itself alone) and `anArcWrittenAsABSplineIsFound` (the arc and a
face bounded by it found as their B-spline form; an arc of another
circle between the same two points is not). Both fail without the
change.

Page009's three views are now made, here and by a worker alike (93, 45
and 43 visible edges, none hidden, both ways). Its 25 dimensions are not
alike, and that is two more problems, open:

- **Here, some dimensions now measure something else.** When a view is
  made again, TechDraw finds its dimensions' references again in the new
  projection ("no exact match for changed 2d reference" in the log) and
  rewrites their `References2D`. With the model's geometry unchanged, a
  dimension should keep its value. `Dimension246` (3.5978) and
  `Dimension259` (3.6) do; `Dimension264` goes from 15.9821 to 4.4245
  and `Dimension265` from 18.3095 to 24.2612. Their references were
  found again wrong.
- **A worker's result is not here's.** After the worker's put-in, the
  dimensions keep their old `References2D`. With every object touched,
  five of the 25 come back invalid (`Dimension264` to `267`, `274`), and
  most others with other values. With only what the file left touched,
  `Dimension264` comes back valid but reading 0.0, and `Dimension259`
  17.5. The dimension's own `execute()` rewrites its references
  (`fixByName`, `fixExactMatch`, `handleNoExactMatch`); whether the
  worker's put-in leaves that write out, or the worker finds them again
  otherwise, is not yet known.

## 44. A split into more parts; a spreadsheet's edit made one behind (2026-11-22)

**More than two parts.** `splitParts()` begins with one part, everything
the recompute reaches, and splits the costliest part in two (`splitOf`,
sec 42) while that brings the costliest of all the parts down by at least
`Workers/SplitSeconds`, and while there are fewer parts than the pool may
have workers. Only the costliest part decides when the result comes, so
splitting any other gains nothing. Splitting the part that holds the
longest chain gives nothing either: a chain cut in two still makes all of
it in one part, since that part reads what comes before the cut. So in
practice it is the rest that splits further. Each part is a job of its own (`State::parts`);
all are put in as one recompute when all are over: the first part with a
result is the base, each other one added as the second was (`addsOf`,
`merge`, its numbers only for what it adds, its strings by id). Each
part's worker is told what is its own (`putIn`). `SplitObjects` in
`recomputeInfo()` gives each part's size; `SuppliedSecond` counts the
objects made from any part but the first.

**`Workers/SplitSeconds` defaults to 5 s** (the user, 2026-11-22; it was
1 s): a split costs a second worker's memory and a second put-in, and is
worth it where it takes seconds off a wait. The tests set 1 s for what
they split.

Test `testARecomputeIsSplitOverThreeWorkers`: three branches of 2 s each
under what all read, three workers allowed. The first such recompute
grows the pool, and the second, timed, is split in three, expected to
save 4 s. Each branch is made by a worker of its own, in under two
branches' time. `testARecomputeThatSavesLittleIsNotSplit` now checks
three settings: the 5 s default, 2 s and 0.

**A spreadsheet's edit, made by a worker, was one edit behind.** Found by
the GUI measurement below, which edited a cell of scanner's spreadsheet
and compared every result with a recompute here: each worker's result was
the previous value's, 43 objects off. A sheet's values, one per cell, are
dynamic properties marked `Prop_NoPersist`, and a worker's recorder
leaves out what is not saved. The put-in carried the sheet's `cells`, its
contents, but not its values. Here the values stayed as they were, so
nothing reading them was touched, and the worker's results for those
objects went unused (`Unused` in the info). The next recompute here then
made the sheet, and the next worker job read that value. Fixed two ways:

- `Spreadsheet::Sheet::resultInProperties()` is false: its result is not
  all in saved properties. A put-in makes it here (`madeHere`), and an
  undo of its cells leaves it touched.
- A worker no longer skips an object made here when another object in the
  document reads it (`Recorder::make`). It makes the object for its
  readers and does not send its values. Before, the worker left the sheet
  as it was, and everything reading it was made from the old value.

Test `testAnEditOfASpreadsheetIsMadeFromByAWorker`: an aliased cell read
by an expression, edited twice and recomputed by a worker, then once more
after a recompute here. It fails without the change (`5.5 != 5.6`).
Seen in the code on the way, not run: `PropertySheet::Restore` marks no
cell dirty, and `Sheet::execute()` evaluates only dirty cells and those
in error. So a sheet whose cells are read back live, as an undo past the
hot window reads them, would keep the values of its old contents until
a cell is set. A worker no longer depends on it (the change above).
Whether an undo shows it is not checked.

**A link group kept the shape of the edit before.** The same GUI
measurement, once the sheet was fixed, still found `LinkGroup` and
`LinkGroup001` a value behind after a worker's result. A link group's
shape is made of its members' and kept in its shape cache
(`PropertyShapeCache`). The cache is cleared when the group's own
`_LinkTouched` changes, which its `execute()` touches. A put-in executes
nothing here, and `_LinkTouched` is not a saved value, so the cache stood.
Now Part clears an object's shape cache whenever the object is recomputed
(`signalRecomputedObject`, AppPart.cpp); a put-in reports each object so.
Test `testALinkGroupsShapeFollowsAWorkersResult` (a box in a link group,
edited twice) fails without it, `999.99 != 2000.0`.

`pool.expectedRecompute([objects])` now takes the objects whose recompute
is asked about; with none, what is touched, as before. Without it, each
reading was of the whole touched set, which misled this section's first
look at the times.

**The split on a real edit (item 1 of the user's list).** Scanner in the
GUI (`~/works/sw/fcad-probes/worker/editsplit_gui.py`): the cell behind
`hole_radius`, the alias whose reach includes `PolarPattern003`, edited
from 5.5 to 5.511 mm and back. It reaches 179 objects, and 398 are
recomputed. Each run from the Recompute command to the result in, the
main thread's blocked time by a 10 ms heartbeat; two workers allowed,
warm:

| | result | main thread blocked |
|---|---|---|
| here | 10.1 s | 10.2 s |
| one worker | 13.25 s | 2.1 s (1.4 s of it the put-in) |

It is not split, not even with the threshold at 1 s. The worker's time is 9.15 s and the
expected 9.3 s, so the times are right. What stops it, as I read the
code and the model, not measured cut by cut, is the model's shape. The part holding the longest chain, the pattern's, takes
everything that uses the cut and everything those read. In scanner the
assemblies (`LinkGroup001`, the `App::Part`s above the bodies) use the
pattern's body and read every other part as well, so that part is the
whole reach, and no cut saves anything. An edit above the bodies always
reaches the assembly, so this is likely the usual case, not scanner's
accident. Why sec 42's recompute of every object did split is not
checked. A way through: leave
an object that reads from both parts, when it is cheap (an assembly
gathering shapes), to be made here as the result is put in, and split
what it gathers. Not built; it puts that object's time on the main
thread.

Of the 4.1 s between the worker's 9.15 s and the 13.25 s result, 1.4 s
is the put-in; the rest (the copy's new version, the job's start, the
worker moving to it) is not broken down here.

Again in the GUI with the fixes (0a2435110b): no link group differs any
more. Each run of a worker, split or not, differs from here in
`SectionView007` (19 visible edges here, 20 from a worker) and
`Dimension014` (48.5 here, 90.0 from a worker), the TechDraw kind of sec
43, open. And in one object's last place of four, not the same object
each run (`Part012`'s area 24940.2409 against .2408, `Helix`'s volume),
4e-9 relative.

## 45. A first save while workers read the store (Windows) (2026-11-22)

On Windows (session dwin), three TestWorkerPool tests failed to rename a
file: `testMeshAndPartFilesAreTheOnesMadeHere` (the ExportModules setup),
`testTheFileIsTheOneMadeHere` and
`testAWorkersLaterStringsAreSavedAndReadBack`. dwin's trace in
`FileInfo::renameFile` found the same thing in each. The rename that
fails is the document's transient directory, renamed by a first save
from `Thundereal_Doc_<uid>_da39a3_<pid>` (da39a3, the hash of no file
name) to its file's hash (Document.cpp, the `Uid` branch of
`onChanged`). `MoveFileExW` gives error 5. The Restart Manager names one
holder of `history/log.db` with its `-shm` and `-wal`, and of
`blobs/seg-1.2`: a worker, the one that read the version from this
process's store (sec 3, `ReadStore`). The parent holds nothing there, and
nothing is read-only. Retried every 10 ms, it still failed after 2 s:
the worker keeps them open while it holds its copy. Windows renames no
directory a file under which is open; macOS and Linux do, which is why
only Windows failed.

Now the pool lets go first. `WorkerPool::releaseDirectory(dir)`, called
before the rename, ends each worker whose copy is read from a store
under `dir`: told to quit, and one with no job waited for, up to 5 s
(since sec 90 one with no job is killed at once). A
worker making a job is told too and ends after it; it is not waited for
inside the document's change, so a save in the middle of a job still
fails to rename on Windows, as before. The copy is marked stale, so the
next job's copy is read from where the store went. Ending the workers
costs a start on the next job, but the copy would have been opened whole
anyway at the new path, and the rename happens only on a document's
first save or a save under another name.

Test `testAFirstSaveEndsTheWorkersReadingTheStore`: a job read from the
store, `saveAs`, then the worker that read it is gone, the copy is stale,
and the next job reads the value edited after the save. Without the call
it fails on macOS too: the worker is still there.

dwin saw a second kind, with no worker: five PartDesign sheet-metal save
tests failed the same rename in one run, one of them in the next, and nothing held
a file by the time the trace looked. With retries, the one that hit it
succeeded on the first retry, after 31 ms: an opener from outside, most
likely the laptop's file monitoring. On Windows the rename is now
retried, up to 20 times, 50 ms apart (first 10 times 25 ms apart; widened
after dwin's retest, where TechDraw's `testOutOfRangeEnumerationIsPutBack`
got through on the fourth retry, about 100 ms in). Each failure still
prints its `Error in renameFile` line. dwin's retest of d3cb4101ca:
TestWorkerPool 74 OK with no rename failure, TestTechDrawApp 25 OK, and
no rename failure in the sheet-metal suites (TestSheetMetalConvert's
`testSolidOutside` fails there on its own account).

The fourth case, TechDraw's `testOutOfRangeEnumerationIsPutBack`, did
not fail in dwin's run.

## 46. TechDraw's dimensions after the migration, here and from a worker (2026-11-22)

Sec 43 left two problems with scanner's dimensions: made here, some
measured another element after the migration; made by a worker, most
came back with other values. Both are fixed. Probes are
`~/works/sw/fcad-probes/td/alldims.py` (every dimension, as opened against
a recompute, here or with `WORKER=1` by a worker) and `views.py` (every
view and every dimension, all objects touched, here against a worker).

**Here.** When a view is made again, a dimension finds its references
again, in rungs: by the name each projected element carries
(`fixByName`), then by the geometry saved with the dimension
(`compareSavedGeometry`, `fixExactMatch`). Three faults:

- **A reference found by name saved the other references' stale
  geometry.** Repointing one reference changes `References2D`, and that
  change saves every reference's geometry and name as it then stands
  (`onChanged`, `updateSavedGeometry`). Dimension264 measures a vertex and
  an edge. Its edge was found by name and moved from `Edge4` to `Edge5`.
  The vertex's `Vertex5` now named another point, which was saved as
  what the vertex meant, so the next comparison passed and the dimension
  measured 4.4245, not 15.9821. Now `repointReferences` repoints all
  found references in one change, then puts back the saved geometry and
  name of each reference it did not repoint, so the geometry rung still
  looks for them. Dimensions 264 to 267 and 274.
- **A reversed edge was another edge.** `GeometryMatcher` compared a
  line, and an arc's ends, in order. OCCT 8's projection runs some edges
  the other way round from 7.7's (Dimension198). Now either way matches.
  An arc must also have the same middle point, since the two halves of a
  circle have each other's ends, reversed.
- **A line written as a B-spline was another edge.** OCCT 8 writes as a
  B-spline some edges 7.7 wrote as lines (Dimension197's edge). TechDraw's
  `isLine` measures the B-spline's whole pole polygon, and a projected
  edge is often a trimmed piece of a longer B-spline, so it said no. Now a
  B-spline against a line, a circle or an ellipse, and a B-spline against
  a B-spline, match when the ends match either way and points a quarter,
  half and three quarters along each lie on the other.

Every scanner dimension recomputed here now keeps the value it had in the
file (145 of 147). The two that do not:

- `Dimension012`: invalid, a distance on an edge that is a B-spline now
  (sec 43).
- `Dimension075`: its saved geometry was stale in the file itself. The
  file's value, 7.2427, is the distance between the vertices the view has
  now, (17.5, 5.757) and (11.049, 13.0). Its saved points are (17.5,
  7.307) and (11.049, 13.75), which are not in the view, and its saved
  names carry ids from before the migration. Nothing in the file finds
  those two vertices again.

**From a worker.** Three faults stopped what the worker made from coming
back:

- **Saved geometry restored null.** A version of the document, which a
  worker reads, names each file of a property by its content as well:
  `Dimension264.SavedGeometry.0.4ae0069a9881.brp`.
  `PropertyTopoShapeList::RestoreDocFile` read the entry's index from the
  last part before `.brp`, so `atoi("4ae0069a9881")` gave 4, out of
  range, and the entry stayed null. Most scanner dimensions came into the
  worker with nothing saved to find their references by. Now each file is
  the entry `Restore` registered it for, looked up by its base name (a
  directory project hands the reader the folder too).
- **A null entry threw.** A transaction copies the list before a change,
  and `PropertyTopoShapeList::Copy` ran `BRepBuilderAPI_Copy` on a null
  shape, which throws `Standard_NullObject`. A worker has a transaction
  open, so its dimensions failed there with an exception whose message
  was empty: `exception in scanner#Dimension264 thrown:`. A null entry
  is now copied as null. The dimension's ladder also catches OCCT
  failures now and reports them with their type
  (`... (Vertex5, Edge5): Standard_NullObject`), instead of letting them
  out of `execute()`.
- **What a view's execute recomputed itself never came back.** A
  projection group's execute recomputes its views, and a view's execute
  recomputes its dimensions (`postFaceExtractionTasks`). The worker
  records each of those as an entry of its own (sec 19). Here the group
  and the views are put in, not executed, and scanner's dimensions are
  not touched, so this process's recompute never reached them ("Skip
  recomputing"): `Unused: 104` entries in the put-in report. Now the
  worker writes, for each entry, the entry whose execute ran it (format
  `FCWRCP02`). When that outer object is put in, each inner one is
  recomputed in turn, with `enforceRecompute()` as the view asks for it,
  and is filled from its own entry. `recomputeInfo()` counts them in
  `Inner`. Entries for objects this process makes itself are dropped
  before the file is written (a spreadsheet the model reads, sec 44), and
  the outer places are renumbered for what is left. Without that the
  file did not read: "its objects do not read".

With the three, a worker's recompute of scanner (16 s) matches a
recompute here: the same dimensions differ from the file, 012 and 075.
With every object touched, every view (35) and every dimension (147) is
the same from a worker as made here, with 835 objects supplied, none
executed here and none unused, in the console. Sec 44's two differences
(SectionView007, Dimension014) were seen in the GUI, which was not run
again for this; in the console neither differs any more.

Tests:

- `TDTest.DimensionReferenceTest` (TestTechDrawApp), each case built by
  hand on a box's view. Each fails without its fix:
  - `testAReversedEdgeIsFoundAgain` and `testALineSavedAsABSplineIsFoundAgain`
    fail without the matcher.
  - `testAReferenceFoundByNameKeepsTheOthersSaved` fails without
    `repointReferences` keeping the others.
  - `testTheHalvesOfACircleAreToldApart` fails without the middle-point
    check.
  - `testSavedGeometryWithANullEntryIsCopied` fails without the null copy.
  - `testSavedGeometryInFilesNamedByContentIsRead` fails without the
    restore by file. It renames a saved project's files to
    `<index>.<hash>` names that parse wrong.
- `TestWorkerRecompute.testAViewsDimensionsComeBackWithIt`: a projection
  group's view swaps its two sources, so the projection numbers the same
  outline otherwise, and the dimension comes back from the worker on its
  elements' new numbers. It fails without renumbering the outer places
  (its spreadsheet's entry is dropped). It **passes without the replay of
  inner objects**: in this small document the dimension is touched and
  recomputed in the normal order. What leaves scanner's dimensions
  untouched was not found, so scanner (`Unused` 104 before, 0 after, and
  the values above) is the evidence for the replay.

Also fixed on the way: `DrawStoredGeometryTest.testASilhouetteIsNamedFromItsFaceAndSurvivesAReload`
(TestTechDrawGui) looked for a source named `Face1`. A cylinder's side has
been named `Lateral` since a022ec951f (2026-10-09), and the test had
failed since then.

Open:

- A dimension made in the same recompute as its view saves its references
  before the view has drawn anything, so it saves null geometry. Nothing
  fills those entries in later, so its geometry rung can never find them;
  each recompute says "no exact match". In the GUI a dimension is made
  after its view is drawn.
- `handleNoExactMatch` accepts a reference that was not found as it stands,
  so a dimension like Dimension075 measures another element with no error.

## 47. A rename or a delete waits out a hold for a moment (2026-11-22)

Sec 45's second kind, a rename refused while nothing named held the file,
is not Windows' own. dwin runs on a company laptop under IT monitoring,
whose file-system filter opens a file a moment after it is written. An
antivirus, an indexer or a slow network share does the same anywhere.
How long such a hold lasts depends on the box, 31 ms and 100 ms on
dwin's. So a fixed retry around one call site was the wrong shape. Now
`Base::FileInfo` waits such holds out for every rename and delete
(`renameFile`, `deleteFile`, `deleteDirectory`, and so
`deleteDirectoryRecursive`), and learns how long to wait:

- **Momentary refusals only.** On Windows these are a sharing or lock
  violation, a mapped file, access denied unless the file is read-only,
  and a directory not empty (a file deleted while something held it
  still lists). Elsewhere they are `EBUSY` and `ETXTBSY`. A directory not
  empty there stays so: POSIX has no delete pending. Any other refusal
  fails at once, as before.
- **Waits** double from 2 ms to 100 ms between attempts.
- **The budget is learned.** It is 1 s until a hold has been seen, then
  four times the longest hold that cleared in this process, never more
  than `FileRetrySeconds` (User parameter:BaseApp/Preferences/General,
  10 s by default; 0 tries once). A slow box widens its own budget after
  its first slow hold; a fast one keeps the second.
- **Logging.** An operation that went through after retries is logged
  once ("rename of '...' went through after 4 tries, 104 ms"). One still
  refused is reported once, with its tries and time. The `Error in
  renameFile` line for every attempt is gone.
- `FileInfo::retryStats()` counts them: retried, recovered, failed, the
  longest hold, the current budget.

Document's own retry around the transient directory's rename (sec 45) is
gone with it. Ending the workers that read the store stays: that hold is
ours, and lasts as long as they do.

Not told apart: a lasting hold by another program (an editor with the
file open) waits the whole budget before it fails. On Windows the Restart
Manager could name such a holder, but it does not see a filter driver,
and a named holder is the rarer case.

**dwin's retest (947618049e).** It builds on Windows. FileRetryTest passes
6/6, TestWorkerPool 75 OK, TestTechDrawApp 31 OK, sheet metal as before.
One rename went through after 7 tries, 185 ms. But in 7 worker tests a
blob segment's delete was still refused after the full 1 s (error 32, a
sharing violation). dwin's trace at the give-up:
- one holder each time, a worker (a child ThunderealCmd of this process);
- the file not delete-pending, a few kB, gone 2 s later;
- this process holding only `history/log.db` and its `-wal`/`-shm`.

So it was a lasting hold of ours, not a monitor's. The store's
maintenance rewrites a segment as a newer generation and deletes the old
one, which a worker reading the version still has open. `BlobArchive` read
through a C++ stream, and MSVC's opens without `FILE_SHARE_DELETE`, so
the delete waited until the worker let go. POSIX lets the delete through,
and the worker reads on from the unlinked file. A segment is now read
through `SharedReadFile`. On Windows it is `CreateFileW` with read, write
and delete sharing, read at offsets with `ReadFile`. On POSIX it is
`open` and `pread`. A delete or a rename of a segment no longer waits on
its readers. Not run on Windows yet.

Tests (`tests/src/Base/FileRetry.cpp`): the test hook
`FileInfo::setRetryFault` refuses attempts as each case needs.
`aMomentaryHoldIsWaitedOut`, `anotherRefusalFailsAtOnce` (under 50 ms),
`aLastingHoldFailsAtTheLimit` (0.2 s), `aZeroLimitTriesOnce`,
`theWaitGrowsWithTheLongestHold` (1 s, then four times a 0.3 s hold,
then capped by the limit), `aDeleteIsWaitedOutToo`. They run on macOS;
the Windows branch is not compiled here.

**dwin's retest (070e9a8a96).** It builds on Windows. FileRetryTest 6/6;
TestWorkerPool 75 OK with Log on and no "still refused" (r5 and r6 had 7);
FileBlobs 97 OK, Document 363 OK. One rename went through after 7 tries,
197 ms: the first save in `testAViewsDimensionsComeBackWithIt`, as in r6.

## 48. A killed worker's folders are removed (2026-11-22)

dwin's test homes kept 96 `Thundereal_Doc_*` and 90 `Thundereal_Reader_*`
folders over three runs, never deleted. This box's cache had 8089 and
4770, 2.4 GB, of which 2799 and 1411 were not empty. A worker's copy of
the document and its reader of this process's store (sec 3) each have a
transient folder in the user cache, named after the worker's pid. A
worker that quits removes them as it closes. The pool kills its workers
when it stops or its document closes, so they were left.

Now the pool removes `<exe>_Doc_*_<pid>` and `<exe>_Reader_*_<pid>` of
each worker once its process has ended: in `finished()`, in `stop()` and
in the destructor, each after the process is reaped. Test
`testAKilledWorkerLeavesNothingInTheCache` (stopped, and by a close)
fails without it. A whole TestWorkerPool run now leaves one empty
document folder in the cache, not of a worker.

Not done: the folders already left, and those other processes leave when
killed or crashed. Which of this box's 2.4 GB were workers' is not known:
a pid no longer says what it was. A document's folder may hold the transaction log a
recovery reads (`Application::recoverDocument`), so removing those is a
decision about recovery, not a cleanup. Asked of the user; sec 49 is the
answer.

## 49. The start removes what ended processes left that holds nothing (2026-11-23)

The user's ruling on sec 48: at start, remove the folders of processes
that no longer run that cannot hold anything to recover. Those are a
store's reader folders, and document folders that are empty. A document
folder with anything in it stays, whatever is in it.

`App::CacheSweep::start()`, at the end of `Application::initApplication()`,
sweeps the user cache on the shared thread pool. It runs for the console
and the GUI alike, but not in a worker (its env has
`THUNDEREAL_WORKER_SERVER`): sec 48 removes a worker's folders, and a pool
starts many workers. `run()` looks at `<exe>_Reader_*` and `<exe>_Doc_*`, and
takes the pid from the end of the name. It leaves a folder alone if any of
these holds:
- the name ends in no pid, or in this process's;
- the folder was changed after the sweep began, so one a process makes
  meanwhile is never touched;
- the process may still run.

A process may run when it is there and its start time is not known: Linux,
and a Windows process this user may not ask. Pids are reused. Where the
start time is known (macOS through sysctl, Windows through
`GetProcessTimes`), a process that started more than a second after the
folder last changed did not make it. Then a reader folder is removed whole,
and an empty document folder is removed. The sweep stops at the next
folder once the application shuts down (`isShuttingDown()`, or Qt's
`closingDown()`), and logs one line of what it did.

The GUI's start already had a scan of its own (`DocumentRecoveryFinder`,
in `Gui/DocumentRecovery.cpp`). It offers the recoverable document folders
of dead sessions and removes the others. It never ran for the console,
which is what the tests and the workers start, and it does not look at
reader folders. It is left as it was.

On this box, the first console start after the change took the cache
from 8091 document and 4771 reader folders, 2.4 GB, to 2800 and 1, 1.9 GB.
That is 5291 empty document folders and 4770 reader folders removed. The
two it kept were pid 39432's, a pid a system process had reused (started
Nov 23, the folders last changed Nov 21). That was before the start-time
check, which went in for them; the next start removed both ("Removed 1
reader and 1 empty document folders of ended processes from the cache, 0
would not go"). Of the 2799 document folders that remain, 2798 hold a
`history/log.db`, which the GUI's recovery offers. The other holds only a
`blobs` folder, and the GUI's scan would remove it as not recoverable.
There are also 13 lock files, which the GUI's scan removes once none of
their pid's folders are left.

Test `tests/src/App/CacheSweep.cpp` (7 cases) runs `run()` on a folder of
its own. It covers an ended process's reader and empty document, a
document with something in it, a running process's folders and this
process's, a folder changed since the start, other programs' and other
names, a stopped sweep, and a reused pid. The last case expects the folder
gone on macOS and kept elsewhere.

## 50. Why the folders the sweep keeps were left (2026-11-23)

The user asked, of the 2799 document folders sec 49 kept: are they known
leftovers? Find out why they were left first, then clear them. Each of
them holds a `history/log.db`, so the GUI's recovery would offer every one.

On this box, the suites run one after another left six folders in the
cache. Document left five, from three processes, and TestWorkerPool one
(both 2026-11-23). Run class by class, and then test by test, the folders
came from three causes.

1. **`sys.exit()` from the console skipped the documents' close.**
   `FreeCADTest.py`, what `-t` runs, ends with `sys.exit(...)`.
   `MainCmd.cpp` answered `SystemExitException` with `exit(code)`, which
   skips the destruction phase: `closeAllDocuments()` and
   `Application::destruct()`. Each document a test left open kept its
   folder, with its log. A script that ends without `sys.exit()` closed
   them; one that calls it did not. Shown with a one-test module that
   leaves one document open: under `-t` its folder stayed, and no longer
   does. Of Document's tests, `XLinkIntoUnsavedCases.testACopyIntoADocumentNeverSaved`
   reopens `dst.FCStd`, and the link opens `bolt.FCStd` with it, both named
   after their files. The tearDown closed `XUnsaved*` only, so two folders
   were left per run.
   Now a `sys.exit()` falls through to the destruction phase, and `main`
   returns its code. A run with a test that fails still exits 1, and
   `sys.exit(7)` exits 7. The tearDown also closes what was opened from
   the test's folder. The GUI's `main` (`MainGui.cpp`) answers the same
   way and is left: its documents close with its window, and closing them
   after the window has gone is what the GUI probes must not do.

2. **A pinned version an undo opened again never named its folder.** In
   `TransactionBranchCases.testReleasedPinnedVersionClosesHeadless`, an
   unpin closes the version (`ClosePinnedVersion` 1), and the undo of the
   unpin opens it again, as the link resolves. While an undo is applied,
   the property changes are held (`Transaction::isApplying`) and replayed
   after it. So the new document's `Uid` reached `onChanged` only once
   `_openVersionDocument` had made it a `FrozenVersion`. The Uid branch
   made the folder, and its `TransientDir.setValue` went through
   `onBeforeChange` to `checkNotFrozen`, which threw. The held changes'
   replay swallowed the throw, so nothing said so. The document lived with
   `TransientDir` empty, and its close removed nothing. Traced with prints
   in the Uid branch: the folder was made, and the write after it never
   returned. On the first open the same branch ran inside the restore,
   which `checkNotFrozen` allows.
   Now `Document::setTransientDir()` writes it as bookkeeping
   (`d->bookkeeping`, the flag `_openVersionDocument` names the version's
   label under), for both the made and the renamed folder. The test now
   asserts that no folder named for the part's Uid is left at its end. It
   fails without the fix ("Lists differ: ['Thundereal_Doc_d57e48ba-..._17747']
   != []") and passes with it.

3. **Two tests end a child with `os._exit()`, and left its folder.**
   `UndoRedoCases.testProcessEndedFromAScriptEnds` must end its child with
   a document open: that is the case it tests. Its child now prints the
   folder, and the test removes it. In
   `TransactionTwoProcessCases.testAFolderSavedToItsHistoryElsewhereIsCopiedWhole`,
   `os._exit()` only skips the helper's save, so the child now closes its
   document first.

A wrong turn, for the record: a bisect of the class from a script named
`grp.py` found nothing, twice. A `.py` on the command line is loaded as
a module by its name, and `grp` is a module of Python's own, so none of
those runs ran a test.

After the three: Document (363), TestWorkerPool (76), FileBlobs (97),
TestTechDrawApp (31) and TestPartApp (446) each pass with exit 0 and leave
nothing in the cache, measured by listing it before and after each. ctest
passes all 1295 that ran, none failed.

The old folders. By day: 273 on Nov 12 from 21 processes, about 13 a
process, which looks like what cause 1 leaves; 1597 on Nov 16 from 1006
processes, one or two each, which looks like killed workers (sec 48). That
is a reading of the counts, not a trace: their reader folders were swept
already, and a pid says nothing now. Every one of them is of a process no
longer running.

`-t 0` was run too, and it aborts in
`CAMTests.TestPathToolShapeIcon.TestToolBitShapeSvgIcon.test_get_qpixmap`
(Qt's font database without a QGuiApplication; known since sec 29, not
chased). That aborted run left 14 folders itself, which is a crash's
leftover as designed.


## 51. A GUI test run ended in an abort, and its lock stayed (2026-11-23)

After sec 50 the cache held 13 lock files, `Thundereal_<pid>.lock`, all
of dead processes, the oldest from Nov 14. The GUI writes one per session
and removes the dead ones only from `checkForPreviousCrashes`, at the end
of `MainWindow::delayedStartup`. A test run returns before that, and so
does a script on the command line that ends the program. No session on
the mini got that far after Nov 14, so nothing removed them.

The three newest (pids 87808, 87952, 629, Nov 22) each have a crash log
from the same second:
`libc++abi: terminating due to uncaught exception of type
Base::SystemExitException`, then SIGABRT. The stack runs through the
`delayedStartup` lambda that runs a `-t` test. That run ends with
`sys.exit(0 if result else 1)`. The lambda caught the exception and threw
it on, through Qt's timer frames, where it ends the program, though
`GUIApplication::notify` is further out and catches it. `build/td-gui.log`
from then shows `Ran 22 tests ... OK` followed by the abort. So every
`Thundereal -t` run here ended with SIGABRT, whatever its result. The
other 38 crash logs are the CAUGHT reports of the worker-crash tests,
which is expected.

Two fixes:

1. `GUIApplication::exitWith()` does what `notify` does with a caught
   `sys.exit()`: it keeps the exception for `runApplication`, which throws
   it once the loop has ended, and it ends the loop with its code. The
   test-run lambda and the command-line files of `delayedStartup` call it
   and no longer throw on. The latter returns, as the program is ending.
2. `runApplication` threw the kept exception before it removed the lock,
   so a GUI session that ended through `sys.exit()` left its lock behind,
   even without a crash. The lock now goes first.

Measured after the build: `Thundereal -t TestTechDrawGui` offscreen ran 22
tests OK, exit 0. `Thundereal -t NoSuchTestModule51` failed its import,
exit 1. Neither wrote a crash log, and the cache was empty after each.
The 13 locks were removed by hand beforehand. Each had a dead pid and no
folder of its own.

## 52. A full `-t 0` runs to its end (2026-11-23)

Sec 50 left `-t 0` aborting in
`CAMTests.TestPathToolShapeIcon.TestToolBitShapeSvgIcon.test_get_qpixmap`,
with "QFontDatabase: Must construct a QGuiApplication before accessing
QFontDatabase". That module, run alone, passes with 32 run and 6 skipped.
Its guard is `QtGui.QApplication.instance()`, which is None in a console,
so the painting tests skip. But the worker pool's `ensureCore()`
(`App/WorkerPool.cpp`) makes a `QCoreApplication` for its sockets, so
after the first worker test of a `-t 0` the guard is not None. The test
then paints without a `QGuiApplication`, and Qt aborts.

To reproduce, a script makes `QtCore.QCoreApplication([])` and then runs
the module: exit 134, the same message. The guard now asks for an
instance that is a `QGuiApplication`. After the fix the same script runs
32 tests, 0 failures, 6 skipped, exit 0.

Two other places ask `QApplication.instance()` outside a GUI module:
CAM's `AssetManager.get` (a thread warning) and the AddonManager's quit
hook. Both are right with a `QCoreApplication`, so neither was changed.

The whole of `-t 0` after it: 5557 tests in 785 s, OK (skipped=178,
expected failures=6), exit 0. It wrote one crash log, the CAUGHT report
of the worker-crash test, and the cache was empty after it.

## 53. Where a worker's recompute spends its time; the previews nobody draws (2026-11-23)

Sec 44 left 4.1 s between the worker's 9.15 s and the 13.25 s at which
scanner's `hole_radius` edit came back in the GUI: 1.4 s for the put-in,
the rest "not broken down". It is broken down now. Each recompute put in
records where its time went, on this process's clock, in
`recomputeInfo()["Times"]`:

- `Start`: inside `WorkerRecompute::start()`, mostly the copy's new
  version (`WorkerPool::start()`, a snapshot to the log).
- `Queued`: from the job's submit until it is handed to its worker.
  `Setup` is the part of that the worker spent opening or moving its copy.
- `Job`: the worker's handler, as it says itself.
- `Returned`: from the hand-over until the result is read here.
- `Held`: from the result read until its put-in starts.
- `Read`: reading the result's file and tables.
- `Apply`: the put-in (`ApplySeconds`).
- `Total`: from `start()` until the put-in is over.

The pool's `Result` carries `queued`, `returned` and `setup`, for any kind
of job. A split recompute reports the part that came last.
`TestWorkerPool.testAPartChainMadeByAWorker` checks that the parts add up
to `Total`.

Scanner in the GUI (`~/works/sw/fcad-probes/worker/times_gui.py`, sec
44's probe with one worker, no split, the timeline printed; one warm-up,
two recomputes here, then three by the worker):

| run | Start | Queued (Setup) | Job | Returned - Job | Read | Apply | Total |
|---|---|---|---|---|---|---|---|
| after two here | 0.58 | 1.36 (1.17) | 9.87 | 0.004 | 0.07 | 1.35 | 13.24 |
| warm | 0.64 | 0.06 (0.03) | 9.81 | 0.002 | 0.09 | 1.13 | 11.73 |
| warm | 0.61 | 0.04 (0.03) | 9.88 | 0.004 | 0.09 | 1.09 | 11.70 |

The parts add up to `Total` to the millisecond, and `Total` to the
probe's own measure within 13 ms. So:

- **Most of sec 44's unexplained time was a new worker opening the copy:
  1.17 s.** I first read it as the worker moving across the rows the two
  recomputes made here wrote. Sec 57 found it was not: the worker had
  quit during those recomputes (`IdleSeconds`, 30 s), and the job started
  a new one, which opens the version whole (`Spawned` 2, `Moves` and
  `Reopens` 0). After its own result a worker moves in 0.03 s, because it
  keeps what it sent (sec 29).
- **Handing the result over takes nothing**: `Returned` is `Job` plus a
  few milliseconds.
- **Outside its recompute** the worker spends about 0.65 s (`Job` 9.8 s
  against `WorkerSeconds` 9.15 s).
- **On the main thread**: `Start` about 0.6 s and `Apply` 1.1 to 1.35 s.

**The put-in meshed every PartDesign preview.** A `sample` of the main
thread during a warm run (14 s at 1 ms) put 674 of the put-in's 982
samples in view updates. 341 of those were
`ViewProviderAddSub::updateAddSubShapeIndicator`, which rebuilds the
feature's AddSubShape preview at every change of that shape:
`BRepMesh_IncrementalMesh` on the main thread, for a preview that is down.
The helix alone was 263 samples, its preview shape a long sweep. The
preview's view is made with `forceUpdate()` and shown, so the hidden-object
rule of sec 16 never applied to it. A recompute made here paid this too.

Now `updateAddSubShapeIndicator` builds only while the preview is up
(`previewShown()`: `previewActive`, the display mode, or a session's
preview). Otherwise it leaves the visual touched
(`ViewProviderPartExt::touchVisual()`). `setPreviewDisplayMode(true)` and
a detail path into the preview build it first (`ensureVisual()`). The
bounding-box build of sec 16 covers any other traversal that reaches it.
Colours live in the material node, not the mesh, so a preview built later
shows the colours set while it waited. The overrides that build
differently are left as they are: Wrap shows another object's view, and
DressUp and Defeaturing compute their preview shape.

After it, the same probe:

| | before | after |
|---|---|---|
| here | 10.2 s | 9.73 s |
| one worker, warm | 11.7 s | 11.2 s |
| `Apply` | 1.09 to 1.35 s | 0.63 to 0.88 s |
| main thread blocked | 1.8 to 2.1 s | 1.35 to 1.72 s |

GUI tests of the preview: pd-two-edits-preview 22, handle-over-preview 5,
fillet-preview-pick-syncs-list 23, serve-pd-preview 32,
serve-pd-multi-user-preview 15, serve-dressup-preview-pick 11 and
serve-pd-multi-user-no-preview 14 pass every claim.
`fillet-groups-and-preview-menu` passes 12 and then hangs at its colour
dialog until the runner's deadline. It does the same with the old
`ViewProviderAddSub.cpp`, so that is not this change. pd-preview-per-view,
pd-edit-shown-per-view and edit-on-top-by-preview-and-path fail as they
did before on the mini (see the handoff's list). TestWorkerPool 76 OK.

`Start` is left as it is. The snapshot costs 0.30 s with no shape changed
(console, an unread cell set). Every shape's `makeBlob` runs the sharing
analysis (`ShapeRefSet::build`), and that is what tells later objects in
the same save what they may borrow. Skipping it for an unchanged shape is
a change to the shared storage's design, which sec 22 already declined.
The 179 shapes the edit changes add about 0.5 s more, and those are new
shapes that have to be written.

**The worker's time outside its recompute is the view's meshes.** In the
console a warm run's `Job` is 0.07 to 0.08 s longer than `WorkerSeconds`
(`~/works/sw/fcad-probes/worker/workersample.py`). In the GUI it is
0.65 s longer, and the GUI's job carries display hints (sec 14). The same
GUI probe with `Workers/RecomputeMeshes` off: `Job` 9.26 to 9.29 s against
`WorkerSeconds` 9.19 to 9.21 s, and `Apply` 1.26 to 1.30 s against 0.63
to 0.69 s with meshes. So the 0.6 s is meshing the worker takes off the
main thread, and it stays. Meshing each object as the recompute goes, on
another thread, would overlap it with the recompute. But it writes
triangulations into shapes the later features are still reading, which
sec 20 showed a result can depend on, so it is not done.

What is left of the gap is a new worker's open of the copy (1.15 s, in
the worker, when the last one quit while the user worked here; sec 57
corrects this from "the move") and `Start`'s snapshot (0.6 s, on the main
thread).

## 54. A dimension made with its view saves what it measures (2026-11-23)

Sec 46 left this open: a dimension made in the same recompute as its view
saves its references' geometry before the view has drawn anything.
`updateSavedGeometry()` runs when the references are set, and a reference
whose element is not there yet gets a null entry. Nothing filled those
entries later. At every recompute `compareSavedGeometry()` found the null
entry's type unlike the element's, `fixExactMatch()` found nothing like a
null shape ("Dim - no exact match for changed 2d reference: 0", one line
per reference), and `handleNoExactMatch()` accepted the reference as it
stood. The value was right, but the reference had no geometry to be found
again by when its view numbered the elements otherwise. A script makes
dimensions this way, and so does a worker's copy.

Now `execute()` fills a null entry from what its reference names, once
the reference has geometry (`fillNullSavedGeometry()`), before the
comparison. That is the geometry it was made against: there was nothing
else. The entries stand for the references that have a subname, the same
correspondence `updateSavedGeometry()` makes. A restore fills nothing.

`DimensionReferenceTest.testADimensionMadeWithItsViewSavesWhatItMeasures`:
a box, its view and a dimension added and recomputed once. Before the
recompute both entries are null, which checks the case is the one meant.
After it, neither is, and they hold the same points, and give the same
value, as a dimension made after its view. Without the fix it fails ("True
is not false"), with the two "no exact match" lines. With it,
DimensionReferenceTest 7 OK, TestTechDrawApp 32 OK and TestWorkerPool 76
OK. TestTechDrawApp still prints "no exact match" twice per run of
`testDimensionMeasuresWhatTheUndoPutBack`, which changes the model under
its dimension: that is the message working.

`handleNoExactMatch()` still accepts what it does not find, unchanged. It
is also what keeps a dimension on an edge the user lengthened, which
matches no saved geometry exactly, so an error there would break the
ordinary edit. Dimension075 (sec 46) is the other side of it: saved
geometry that is stale in the file.

## 55. A save keeps the analysis of a shape that has not changed (2026-11-23)

Sec 53 left `Start`'s floor alone: 0.30 s of each snapshot of scanner
with no shape changed, nearly all of it `ShapeRefSet::build()`, which
every shape's `makeBlob()` runs in every save. I had called caching it a
change to the shared storage's design. The user did not see why, and on a
closer look it is not one: a cache, with a check that it still holds.

What the analysis is for, and why "skip it if the shape is unchanged"
alone would be wrong:

- It decides what the file borrows from files written before it in the
  same save (its plan, by their content hashes), and
- it publishes what the file holds into this save's owner table
  (`ShapeRefSet::publish()`), which is what lets later files borrow from
  it. The table is made afresh for each save and numbers its files in save
  order.

Skipped outright, later files would borrow nothing from it. And a kept
plan could name a file this save no longer writes.

So each `PropertyPartShape` keeps the last save's `ShapeRefSet`
(`_analysis`), with the shape it was made of, its options (pcurve dedup,
stable bytes, geometry sharing, below-face level), and the hashes of the
files it borrowed from. A save takes it instead of walking when all of
these hold:

- the shape is the same (location stripped, so a moved object keeps it,
  as it keeps its file);
- the options are the same;
- the property's file is still held, and the plan comes out as the plan
  that file was written with, so `write()` never runs on a kept set;
- every file it borrowed from has been written again in this save.
  `ShapeRefSet::rebind()` finds each one by its hash
  (`ShapeOwnerTable::fileOf()`) and renumbers `_borrowed`, the only place
  a set holds owner-table numbers. Everything else names a slot in it, and
  what `build()` plans with and does not keep (`_prefer`) is not needed
  afterwards.

Then `publish()` offers the kept set's shapes and geometry to the files
after it, as a walk would. It is dropped with the shape (`dropBlob`), like
the congruence invariants of sec 22, so it pins nothing the property does
not hold. `Mod/Part/KeepSaveAnalysis` (default true) turns it off, and
`Part.saveAnalysisWork()` counts shapes walked and kept.

A kept set keeps what it borrowed. If an object before it changed and now
holds what it holds, a walk would borrow that too. That case only shares
less, and the file is the same either way. On scanner it does not arise:
see below.

Measured, console (`~/works/sw/fcad-probes/worker/analysiscache.py`):

| snapshot | walked | kept |
|---|---|---|
| no shape changed (an unread cell) | 0.30-0.32 s | 0.10-0.11 s |
| the `hole_radius` edit, 179 shapes changed | 0.76-0.81 s | 0.64-0.78 s |

The first save with it on walks everything (0.30 s), and every later one
is 0.10 s. After the edit and back, a save with the analyses kept and one
that walked every shape were compared member by member: all 622 shape
files are byte-identical. `blobs/History.db` differs (the save history)
and `blobs/Content.xml` only in that file's hash. The save with kept
analyses reopens with every one of 405 shapes as the live one, except two
infinite planes whose "volume" is noise (-5e167 against 0.0). The walked
save reopens with the same noise.

`ShapeStorage.ShapeRefCases.testAKeptAnalysisWritesWhatAWalkWrites`: a
borrower beside its source, both unchanged while a third object changes.
The second save keeps 2 and walks 1 (counted), and its three shape files
are those of a save that walks all. It reopens with the borrower's solid
still the source's. `testABorrowerIsRewrittenWhenWhatItBorrowedIsGone`
covers the other side: the source replaced, the borrower unchanged, so its
kept set cannot be rebound and it is walked and rewritten. ShapeStorage
67, FileBlobs 97, Document 363, TestPartApp 446, TestWorkerPool 76 and
TestTechDrawApp 32 are OK. ctest passes all 1285 that run (11 disabled).

## 56. What crashed a worker is trusted again after clean runs (2026-11-23)

Sec 38 left it open that *risky* never expires. An object that once crashed
a worker, and was changed so it is tried again (sec 34), had every later
recompute reaching it handed to a worker (sec 37), for as long as the
document was open, however often a worker made it without a crash since.
The user agreed it should expire.

Now `apply()` counts, for each risky object a worker supplied in a result
that was put in, the recomputes since its last crash. At
`Workers/RiskyClearAfter` (default 3; 0 keeps it risky for good) it is
risky no more, and a recompute reaching it is made where any other would
be. A crash again starts over: `quarantine()` drops the count with the
refusal it puts back. A deleted object drops it too.
`recomputeInfo()["Risky"]` lists the risky objects.

`TestWorkerRecompute.testWhatCrashedIsTrustedAgainAfterCleanRuns`: a
crash, the crash fixed, then three recomputes, each handed to a worker
with `Risky` still `["Crash"]`. After the third, `Risky` is `[]`, and the
fourth is made here (`MadeBy` this process, `HandedOver` unchanged).
Run with `RiskyClearAfter` 0, it fails where it should (`Risky` still
`["Crash"]`).

## 57. A quiet document's workers move before the next job (2026-11-23)

The user's item 1. A recompute made here leaves the workers' copy behind
(`Stale`). The next job then pays the copy's new version (`Start`, on the
main thread) and the worker's catching up (`Setup`), one after the other,
before its recompute starts.

Now a change that makes the copy stale, while a worker is up, starts a
timer of `Workers/MoveWhenIdleSeconds` (default 2 s; 0 is off), and each
further change starts it again. When it fires on a quiet document, the
newer copy is made and every worker is told to move to it at once
(`takeCopy()`, as for a job). Quiet means:

- no recompute, restore or undo running, and no transaction open once an
  implicit one is committed, as `takeCopy()` commits it;
- no job queued or running;
- a worker still up.

Otherwise it waits another delay, or gives up when no worker is left. A
job that comes later finds the version unchanged (`ReuseVersion`) and its
worker there or on its way. It needs an event loop, so a console script
does not see it. `pool.info()["IdleCopies"]` counts the copies made so.

`TestWorkerRecompute.testAQuietDocumentsWorkersMoveBeforeTheNextJob`
(0.3 s, events pumped by the test): nothing is made while a transaction
is open. Once it is committed, one copy is made and the worker moves
(`Moves` +1). Nothing more is made while the copy is current, and the next
job is made on it, with the right result.

**What it buys, scanner in the GUI** (`times_gui.py`, `PROBE_ONEHERE=1
PROBE_QUIET=3`: a worker job, then three rounds of one `hole_radius`
recompute here, 3 s quiet, and a worker job):

| | `Start` | `Setup` | main thread blocked | total |
|---|---|---|---|---|
| off (`PROBE_NOIDLE`) | 0.44-0.47 s | 1.14-1.15 s | 1.51-1.55 s | 12.55-12.71 s |
| on, rounds 2 and 3 | 0.14-0.16 s | 3.93-3.95 s | 0.98 s | 11.97-11.98 s |

The gain is the snapshot made while the user is quiet: 0.3 s less
`Start`, 0.55 s less of the main thread blocked, and 0.6 s sooner in all.
The move itself is no gain.

- **Off, the worker never moved: it had gone.** The probe's 3 s quiet
  follows a 9.7 s recompute and the probe's own reading of every shape,
  and the worker quits after `IdleSeconds` (30 s). So every job started a
  new worker, which opened the version whole in 1.14 s. That is also what
  sec 53's 1.17 s was (corrected there).
- **On, the worker moved, and moving across one recompute made here took
  it 3.9 s**: slower than a new worker's open of the whole version
  (1.15 s). The move started in the quiet time, and the job still waited
  about 1.2 s for the rest of it (`Queued`).

Why a move across those rows costs more than an open is not chased here.
Until it is, a large change is caught up with faster by opening whole than
by moving. That is the next item.

Amended 2026-12-09 (sec 105): the copy made when the timer fires is made
in the background -- the waits for the log's thread and the blobs put out
off the GUI thread, only the commit and the snapshot on it. A job that
comes while it is made does not wait for it: the copy is let go of and
made for the job, as before.

## 58. A worker's move along the log checks no shape again (2026-11-23)

Sec 57 found a live worker moving across one recompute made here took
3.9 s, against 1.15 s for a new worker opening the whole version.
Reproduced in the console (`~/works/sw/fcad-probes/worker/movecost.py`:
`IdleSeconds` 600 so the worker stays, a job, a recompute here, a job):
`Setup` 4.15 s and 3.92 s, against 1.04 s for the first open. A `sample`
of the worker caught part of the move: of 335 samples under
`_moveAlongLog`, 235 were `PropertyPartShape::validateShape()`, a full
`BRepCheck_Analyzer` of each shape restored.

`validateShape()` skips a value an undo or a redo puts back
(`isPerformingTransaction()`): it was checked when it was made, and its
`InvalidShape` comes back with it. Document's own moves along the log, a
branch switch or a recovery, set `replaying`, which
`isPerformingTransaction()` includes (sec 27.68 of
docs/TransactionLogJournal.md: object code must not react to rows put
back). The worker's `moveAlong` called `_moveAlongLog()` directly, with
nothing set. So every shape the recompute here had made was checked again
in the worker. A `FixShape` would also have fixed it there, into something
other than the value the row has.

Not `replaying` for the worker: under it a value the log lacks touches its
object instead of refusing the move. A refused move has the worker open
the version whole, which is right, and a touched object in its copy would
feed stale input to the next job. So the move has its own state:
`Document::moveAlongLogQuietly()` runs `_moveAlongLog()` with
`isMovingAlongLog()` true, and `validateShape()` skips while it is.

Measured, the same probe:

| move across one recompute made here | before | after |
|---|---|---|
| `Setup` | 4.15 s, 3.92 s | 0.44 s, 0.41 s |
| the job, in all | 14.76 s, 14.02 s | 11.03 s, 10.43 s |

So a move is cheaper than an open again (1.04 s), and the pool needs no
rule for opening whole instead. In the GUI, sec 57's probe (one recompute
here, 3 s quiet, a job; rounds 2 and 3, the worker still up):

| | `Start` | `Queued` (`Setup`) | main thread blocked | total |
|---|---|---|---|---|
| quiet move off (sec 57) | 0.44-0.47 s | 1.34-1.40 s (1.14 s) | 1.51-1.55 s | 12.55-12.71 s |
| on, before this | 0.14-0.16 s | 1.2 s (3.9 s) | 0.98 s | 11.97-11.98 s |
| on, after this | 0.20-0.22 s | 0.03 s (0.017 s) | 0.99-1.02 s | 10.83-10.95 s |

The move is over within the quiet, and the job waits for nothing before
its recompute. Against 9.7 s for the recompute made here, what is left is
the worker's view meshes (0.6 s, sec 53), the put-in (0.65 s) and `Start`
(0.2 s). In exchange, the main thread is blocked 1.0 s instead of 9.8 s.

No test of its own: nothing a test can see changes. The shape restored
and its `InvalidShape` are the same either way, and only the time is not.
TestWorkerPool 78, Document 363, ShapeStorage 67, FileBlobs 97,
TestPartApp 446 and TestTechDrawApp 32 are OK, and ctest passes all 1285
that run.

## 59. A split leaves its cheap joins to be made here (2026-11-23)

The user, on sec 44's way through ("elaborate on 4", then "yes"). An
edit above the bodies reaches the assemblies, and an assembly reads every
body: the part holding the longest chain holds the assembly, so it holds
all the assembly reads, and no cut saves anything. Sec 44's `hole_radius`
edit of scanner was never split for that.

**Measured first** (`fcad-probes/worker/joinsplit.py`, console): each
object of a recompute here timed as `trackTimes()` times it, then sec 44's
split run in Python, once as it is and once with the joins left out.

| scanner | reached, time | as now: costliest part | with joins: costliest part + joins here |
|---|---|---|---|
| the `hole_radius` edit | 345, 8.47 s | 8.44 s | 6.54 + 0.06 s |
| every object touched | 686, 10.77 s | 10.55 s | 6.55 + 0.11 s |

The 6.5 s left is one chain, `PolarPattern003`'s body, which no split
cuts.

**The joins.** In `splitParts()`, an object is a join when its time is
known and at most `Workers/JoinSeconds` (0.05 s; 0 turns this off), it is
not risky (sec 56: a join is executed in this process), and every object
of the recompute that reads it is a join too. So nothing a part makes
reads a join. The recompute less its joins is split as before, and that
split is taken when its costliest part plus the joins' time here beats
the split without joins by `Workers/SplitSeconds`. An object no part
makes is already executed in the put-in (sec 42); the supplier now counts
a join apart (`JoinedHere`) and not as `ExecutedHere`, which stays the
count of what a worker should have made and did not. `SplitJoins` is the
joins of the last split. A recompute that is not split leaves nothing
out: one worker makes all of it, the joins too.

Test `testACheapJoinIsMadeHereSoWhatItGathersSplits`: sec 42's two slow
branches, each with its tail, and `Join` reading both tails. Without
joins it is one part (`JoinSeconds` 0 in the same test: one worker made
both branches). With them, `Join` and both tails are made here, each
branch by a worker of its own, at once.

**Measured, GUI** (`editsplit_gui.py`, scanner, the `hole_radius` cell
edited by 0.2 % and back, `SplitSeconds` 1 s for the split rows, two
workers allowed, warm):

| | result | main thread blocked | worker |
|---|---|---|---|
| here | 9.60-9.65 s | 9.77-9.81 s | -- |
| one worker | 12.60-12.64 s | 1.53-1.56 s | 9.11-9.17 s |
| split, joins here | 8.95-9.04 s | 1.55-1.60 s | 7.01-7.14 s |

The parts were 9 and 46 objects, with 298 joins, of which 172 were
executed (the rest, link elements and groups, come to no execute()). It
was expected to save 2.3 s and saved 3.6 s against one worker. The
second worker is faster than its estimate, and only 46 objects are put in
from workers where one worker puts in 165. The joins cost the main thread
nothing seen: it is blocked as long as with one worker. The split result
is the first worker result to come sooner than the recompute made here.
Compared object by object with here, it differs as the one worker does:
`SectionView007` (19 visible edges here, 20 from a worker), the TechDraw
kind of sec 43, open, and the last of four places in `Part012`'s area or
`Helix`'s volume. `Dimension014` is listed too, and in a recompute here
against another, but it reads nan every way: nan is not equal to itself.

At the default `SplitSeconds` then (5 s) this edit was not split: 2.3 s
expected. **The default is 2 s since** (the user, 2026-11-23, on these
numbers), and this edit now splits as it is.

TestWorkerPool 79 and Document 363 are OK.

## 60. SectionView007; a re-saved file asks for no recompute it had (2026-11-24)

**SectionView007** (sec 59: 19 visible edges here, 20 from a worker) is
not the worker's. This process gives 20 too after a save and a reopen,
and a full recompute after the reopen gives 19 again. Bisected, making
`Binder008` again alone (a `SubShapeBinder` of `Body004`, upstream of
`Fillet004`) gives 19. Made and restored, the binder differs in one line's
direction, by one ulp a component:

| Binder008, one line | direction | norm^2 - 1 |
|---|---|---|
| made | (-0.70710678118654735, 0.70710678118654757) | -1.1e-16 |
| restored | (-0.70710678118654746, 0.70710678118654768) | 0 |

Any read of a BRep moves it, a plain text one too: OCCT's reader makes a
`gp_Dir` of what it reads, and `gp_Dir` normalizes. A worker opens a saved
version, so it makes `Pocket022` and `Fillet004` from the restored
binder. The fillet differs about 1e-15, and the section's projection makes
of that one more edge, a B-spline 0.0133 long. Ruled out, each by a run
with it changed: the store's options (`DedupShapePCurves`,
`StableShapeBytes`, `DedupCongruentShapes`, `ShareStoredSubShapes`),
location chains, the pcurves, the XML's number precision (an exact writer:
still 20), `validateShape`, and the edges the fillet names (the same
subs).

**Mended in our OCCT** (the user: "do 3 then 1"). The readers, text and
binary, keep a direction as written when its square norm is 1 within 4
epsilon. They keep a conic's or an elementary surface's frame as written
when the frame `gp_Ax2`/`gp_Ax3`/`gp_Ax22d` would make of it is that frame
to rounding. occt `tests/fork/exchange/README.md`, "A direction read back
as it was written", has the driver, the suites run with each read, and the
fillet volumes that move: 31 of the fillet suite's 921 lines at 17 digits,
1.7e-7 relative at most, no verdict, no vertex. After it, the binder made
and the binder restored are the same but for the Checked flag, and
SectionView007 has 19 visible edges from a worker as here (`sv7.py`,
console: both values of the cell, by a worker and here).

The XML's numbers: `Base::Writer` writes a double fixed with 16 decimals,
so a value below about 1e-16 is written 0 and one below 1 loses digits.
Not the cause here. The writer went fixed at 12 decimals in 2011
(a65d4fdda6, no reason given) and to 16 in 2018 (714604e58f, forum
t=32212); bd89326d06 (2019) only spelled 16 `digits10 + 1`. The 17 digits
taken up in 2016 and dropped in 2019 (a3af2902ef, 183cd16263, forum
t=34392) were an expression's number text, which a user reads: at 17 digits
it shows its binary noise, 0.1 as 0.10000000000000001. The writer now saves
the shortest text that reads back exactly, sec 61.

**A re-saved file asked for its recompute again.** Scanner opened,
recomputed in full and saved, reopened with 18 objects `MigrationPending`,
each touched, and so did every open after, and every version a worker
opens. Two causes.

*A shape the recompute keeps.* 13 are shapes of naming 15 and OCCT 7.7.2
(`1.15.70200.4`) whose recompute does not set them: plain `Part::Feature`s
(`ShapeCopy`, `ShapeCopy001`, `ShapeCopy002`, `Solid004`, `Solid009`,
`Compound007`), detached binders (`Binder019`, `Binder031`), and Python
features whose class is not here (`Ray`, `Beam` to `Beam003`, of the
Optics workbench). `PropertyPartShape` writes the version it read until
its shape is set, so the save wrote 15 again. Now `Part::Feature::
recompute()`, ending without error for an object marked `MigrationPending`,
calls `keepMigratedNames()`. Each shape property whose read version
differs from this build's in the naming and the kernel alone takes this
build's (the table and the map format must be the same), and so does
`_ElementMapVersion` for the geometry, as a reopen would read it. Nothing
here makes those names again, and they read as they were written. Not
taken: a retained generation (`_BaseShape<N>`, which keeps its day's map
by design), and a Python feature whose `Proxy` is None. Its class, where
it is installed, may make the names again, so the five Optics objects
still ask.

*Held ids.* 5 (`Mirrored`, `Pocket021`, `Fillet003`, `Pocket022`,
`Fillet004`) were found to have names that crossed a document as text
(TransactionLogJournal sec 27.76 item 4). None of their names spells a
string with the old marker (`;:X;`, as `Binder008` wrote it before its
marker named its document). Each spells a string found again by its text,
and such a string keeps the related ids its first asking held
(`StringHasher::getID` matches data and postfix alone). String `0x14294`
spells `#14270;:M;CUT;:H75b:7,F`, and holds `0x8e5b`, which spells
`0x1694`, which carries the marker. `legacyStrings()` tainted a string
through every related id. Now only through the ids it is made of: the
encoded postfix, and the prefix of an indexed or prefix-id string. Those
it spells too, so this is a guard only. A held id is history, which the
string's text does not read, and no recompute could change it. On the
original file `Mirrored`, `Pocket021` and `Fillet003` are no longer found
crossed: they ask for their recompute for the version all the same.

Not mended: a plain feature whose name does carry the marker asks at every
open (test `testAShapeThatCrossedAsTextAsksForARecompute`): only making
the shape again could change the name, and that is the user's to do.

| scanner, recomputed, saved, reopened | before | after |
|---|---|---|
| `MigrationPending` | 18 | 5 (the Optics objects) |

Tests:
- `ComplexGeoDataTest.legacyCrossingIsReadInTheTextOnly` (C++): a
  name spelling a string that holds a marked one has not crossed; one
  spelling the marked one has.
- `testAShapeTheMigrationKeepsAsksOnce` (Document): a plain feature's
  shape rewritten to naming 15 asks at the open. Recomputed and saved, it
  asks no more and keeps its names.

**Measured, GUI, on that OCCT** (`editsplit_gui.py`, as in sec 59), each
run's 587 objects against the first recompute made here:

| | objects that differ |
|---|---|
| here, here back, here again | 0 |
| one worker | 0 |
| one worker again | 1: `Part012`'s area in the fourth place |
| split, split again | 1 each: `Part012`'s area, `Helix`'s volume, the fourth place |

`SectionView007` is gone from every row. The fourth-place differences of
sec 59 stay, and are not this.

## 61. A number saved as the shortest text that reads back as itself (2026-11-24)

`Base::Writer` wrote every double fixed with `digits10 + 1` = 16 decimals:
0.1 as `0.1000000000000000`, 1e-20 as `0.0000000000000000`, 12345.678 as
`12345.6779999999998836`. Below 1 that is short of the 17 significant
digits a double can need, so a value came back another double: of 100000
random values in (-1, 1), 31426 did; in (-1e-3, 1e-3), 99915 (Python,
`%.16f` read back). The history is in sec 60: fixed at 12 decimals in 2011
with no reason given, 16 in 2018; the 17-digit noise upstream backed away
from in 2019 was an expression's number text, which is not this writer.

**The change.** `Base::setSaveNumberFormat()` (`Writer.h`) sets a stream to
the save format, and every writer uses it: `ZipWriter`, `StringWriter`,
`FileWriter`, `NullWriter`, the char stream, and the transaction log's
`CaptureWriter`, which must write the bytes a save does (TransactionLogJournal
23.3). It imbues the classic locale with a `num_put` whose double is
`%.15g`, `%.16g` or `%.17g`, the first that `strtod` reads back as the
value (from 1 digit for a subnormal). The stream stays fixed at 16
decimals, which the shortest form stands for; a writer that sets another
precision for its own values (the texture and finish floats at 9) gets that
as before. No caller changed. A reader needs nothing: `atof` reads an
exponent, as every FreeCAD's does.

| value | before | after |
|---|---|---|
| 0.1 | 0.1000000000000000 | 0.1 |
| 1e-20 | 0.0000000000000000 | 1e-20 |
| 12345.678 | 12345.6779999999998836 | 12345.678 |
| 2 | 2.0000000000000000 | 2 |
| 5e-324 | 0.0000000000000000 | 5e-324 |

`sh1.py` saves 14 such floats, a float list, a vector list and a placement,
and reopens them: every one is the same double, bit for bit. Scanner
re-saved: the 9836 decimal tokens of its `Document.xml` are 118849 bytes,
182058 as `%.16f` would have written them (integral doubles, now written
without a point, are not counted). A small value costs more digits than
before, since it now has them: random values in (-1e-3, 1e-3) average 21.7
characters, 18.5 before.

**A crash on the way.** The first version kept the locale in a
function-local static. Two Part tests (`OffsetFixLevelTest`,
`FilletFixLevelTest.recomputePutsTheLevelBack`) end with their document
open and the transaction log's thread still capturing values; the static
was destroyed at exit, a `CaptureWriter` made after it imbued a dead
locale, and the thread crashed writing a string (`PropertyString::Save`,
`PropertyMaterial::Save`). The locale is now never destroyed; the two
passed 8 runs in a row.

Tests: `WriterTest.doubleIsShortestRoundTrip` (the table above, and 10000
values from 1e-20 to 1e20 read back exactly) and `doubleAtAnotherPrecision`.
Document 364, ShapeStorage 67, FileBlobs 97, TestWorkerPool 79, TestPartApp
446, TestPartDesignApp 1073, TestSketcherApp 182, TestTechDrawApp 32,
TestAnimation 78 OK; ctest 1287 with one failure, `FormWidgets_Tests_run`
under `-j 4`, which passed the 4 times it was run alone.

**Not the fourth-place differences.** The GUI comparison of sec 60
(`editsplit_gui.py`, scanner, `hole_radius` edited) on this writer, the
OCCT the same: one worker 0 of 587 differ; split and one worker again
`Part012`'s area 24940.2409 -> 24940.2408; split again `Helix`'s volume
978.5405 -> 978.5404. The same rows and values as sec 60, so a value the
old writer read back as another double does not make them.

## 62. The fourth-place differences are the sketch solver's history (2026-11-25)

The GUI comparison's last differences (sec 59, 60, 61: `Part012`'s area,
`Helix`'s volume in the fourth place) are not a worker's. The probe
alternates `hole_radius` between 5.5 and 5.511 mm and compares each run
with the run here at the same value, but not from the same history: the
reference and the worker each came to the value from a different previous
solution. Probes in `fcad-probes/worker/`.

**Here differs from here.** `fourth.py`, at 5.5 mm, shapes compared at 1e-9
relative: the file's own full recompute (A0) against a recompute here after
a trip to 5.511 and back (A1), against a worker after the same trip (A2),
against here after a second trip (A3). Each of A1, A2, A3 differs from A0,
and from each other, in `Helix` and `Helix001` only, by about 3e-8:

| | Helix volume |
|---|---|
| A0, full recompute | 978.1430212651425 |
| A1, here after a trip | 978.1430561870327 |
| A2, worker after a trip | 978.1430335472254 |
| A3, here after a second trip | 978.1430264757187 |

`Part012` is not among them at 1e-9; its area's fourth-place step in the GUI
is about 1e-5 absolute, `Helix`'s own (`Part012`, an `App::Part`,
reaches `Helix` and `Helix001` through its links). Touching
the whole chain and recomputing three times changes nothing
(`helixrepeat.py`), and one shape measures the same twice: the result
depends on where the solve starts, not on chance.

**Sketch034.** The first object of the chain to differ after a trip
(`helixtrip.py`), and in it one point (`sk034.py`): the start of arc 8 and
the end of line 10 on it move 1.87e-6 mm, where everything else moves about
1e-12. The sketch is fully constrained, but c21 puts that point on line 6,
to which the arc is (all but) tangent: the point is a circle meeting a line
that touches it, a double root. DogLeg stops when every residual is below
1e-10 (`DL_tolf`); along a double root the residual grows with the square
of the displacement, so the point is fixed only to about sqrt(1e-10), and
where it stops is where it came from -- the previous solution.

**From the same start a worker gives what here gives.** `samestart.py`: two
copies of the file, each recomputed in full and taken to 5.511 here (the
two then the same, every BRep); then back to 5.5, one here and one by a
worker. No vertex of any shape moves (Sketch034's at most 1.45e-15);
volume or area differ in the last digit for 2 of 269 (`Helix`
978.1430561870327 against ...329). The BRep text differs for 55, in form
only: a worker's shape has come through a BRep file, which keeps one
location where here a sketch holds a chain of 12, and one copy of a pcurve
that here is there twice (`ss_*.brep`).

Nothing to mend in the worker. A comparison of a worker with here holds only
from the same history; the GUI probe's does not, and its fourth-place rows
are this. Making the solver history-free here would need the point fixed
past the double root's square-root precision, which a tighter tolerance
narrows (1e-16 residual: about 1e-8) but does not close; the sketch itself
would be exact with c21 a tangency.

## 63. A put-in makes each hole's cosmetic threads once (2026-11-25)

The put-in (`Apply`) was 0.73 to 0.88 s of the main thread's 1.3 to 1.9 s
in sec 53's GUI probe (`times_gui.py`, scanner, `hole_radius` by one
worker). A `sample` of a warm run (`PROBE_SAMPLE="one worker 2"`, the tree
by `fcad-probes/worker/sampletree.py`) put 578 samples under the put-in,
316 of them in the views the new shapes update, and 125 of those in one
place: `PartDesignGui::ViewProvider::refreshImpliedFinishes()`.

Every PartDesign feature whose shape changes asks for the cosmetic threads
that reach it (`threadsReaching()`): it walks its body up to itself and
asks each hole before it, and each pattern's originals, for their bores --
twice, once to know whether there are any and once to place them.
`Hole::getCosmeticThreads()` made them afresh each time: the profile, its
normal from the profile's face (`getProfileNormal()`, whose
`BRepTools::UVBounds` was most of it), the start offset, the depth. A put-in
of 165 shapes in a body of holes paid that for every hole times every
feature after it.

**The threads made once.** `Hole::getCosmeticThreads()` keeps what
`makeCosmeticThreads()` made until a property of the hole changes
(`onChanged`, `onDocumentRestored`); a put-in sets the hole's `Shape`, so
its threads are made again once. A profile edited and not yet recomputed
shows the threads of the hole as it was made, which is the hole shown.

**The faces matched without their bounds.** What was left, 63 samples, was
`cosmeticThreadFinishes()` matching the bores against the feature's faces:
a `BRepAdaptor_Surface` of each face, restricted, which makes the face's UV
bounds from every pcurve. Only its type and axis are used, and those are
the surface's (`GeomAdaptor_Surface::load` takes the type from the
surface's class; the bounds are only kept): it is unrestricted now.

| warm run | Apply before | threads once | and unrestricted | blocked before | after |
|---|---|---|---|---|---|
| warm-up | 0.88 s | 0.75 s | 0.46 s | 1.87 s | 1.49 s |
| one worker 1 | 0.88 s | 0.77 s | 0.47 s | 1.49 s | 1.15 s |
| one worker 2 | 0.75 s | 0.56 s | 0.46 s | 1.46 s | 1.11 s |
| one worker 3 | 0.73 s | 0.49 s | 0.41 s | 1.34 s | 1.06 s |

A recompute here pays it too: 9.66 s before, 9.53 to 9.57 s after.

The same finishes, A/B on two builds: `threadfinish_gui.py` dumps every
PartDesign view's render material (finish palette, extents, threaded
faces) in scanner after the file's recompute and after a worker's put-in
of 5.511 and back -- 21 views with finishes, the same in both builds; and
`scripts/demo-thread.py` with `THREAD_DUMP=1` the same palette, extents and
faces. Its four pictures: the overview the same byte for byte, the three
close ones 2 to 4 pixels apart by at most 5 of 255.

Test: `HoleThreadsTest.madeOnceKeptUntilTheHoleChanges` (PartDesign
C++, its first test of a document): two threads, asked twice the same,
Depth and CosmeticThread changed without a recompute followed, one circle
of the profile taken away and recomputed, one thread.
TestPartDesignApp 1073, TestWorkerPool 79, Document 364, TestPartApp 446
OK; ctest 1288 of 1288.

What is left of the put-in, 407 samples: the views' meshes of the shapes
shown (`buildVisualNodes`, 108), reading the result's string table (56),
and the links' element references made again (44).

## 64. A put-in's view build without the faces' bounds; the meshing in it (2026-11-25)

Sec 63 left 108 of the put-in's 407 samples in the views' build
(`ViewProviderPartExt::buildVisualNodes`). Of them (`sampletree.py`):

| | samples |
|---|---|
| `faceProjectionFrame`: a restricted `BRepAdaptor_Surface` per face, its UV bounds | 35 |
| `BRepMesh_IncrementalMesh` (`captureVisualFill`) | 18 |
| the fill's maps, edge polygons, point normals and the rest | 55 |

`faceProjectionFrame` states each face's frame for a surface finish, for
every face of every shape built, a finish or not. It used the adaptor for
the type and the frame, which are the surface's, and a cone's V range, for
the radius at the middle of the face. The adaptor is unrestricted now, and
the cone takes its face's bounds itself (`BRepTools::UVBounds`, what the
restricted adaptor loaded).

A/B on two builds: `framedump_gui.py` dumps every view's frame palette and
frame indices in scanner after the file's recompute and after a worker's
put-in of 5.511 and back, compared as floats unrounded: 15 views with
frames, the same in both. Those views hold 192 cone faces.

| warm run | Apply before | after | blocked after |
|---|---|---|---|
| warm-up | 0.46 s | 0.43 s | 1.43 s |
| one worker 1 | 0.47 s | 0.44 s | 1.02 s |
| one worker 2 | 0.46 s | 0.41 s | 1.14 s |
| one worker 3 | 0.41 s | 0.36 s | 0.97 s |

The view build is 73 samples of 367 now. The meshing itself is 14 of them,
about 16 ms: `BRepMesh_IncrementalMesh` on shapes the worker sent meshed.
Whether those calls rebuild or only validate is what the mesh-call probe
(`MeshCallProbe`, the level debug flag) would say; not chased, for 16 ms.
The rest of the fill is about 0.5 ms per shape over some 165 small shapes.
The pooled fill (`Render/VisualFillOnPool`) takes a shape of 2000 faces or
more and only in a landing; a put-in's shapes are small, so moving their
fill to the pool is not done.

Tests: ctest 1288 with `FormWidgets_Tests_run` and `TurnBudget_tests_run`
failing under `-j 4`, both passing alone. `TestPartGui` (2 failures, 1
error: `ColorPerFaceTest.testBox`, `testBoxAndLink`,
`SectionCutTestCases.testOpenDialog`) and `TestPartDesignGui` (1 failure,
`testPadPanelTakesAPickOnTheSolidBody`) fail the same, in the same words, on
a build of the sources before sec 63 and this.

## 65. The views' meshes made by a helper process, for crash isolation (2026-11-25)

OCCT's mesher runs in this process for every shape a view shows: the
pre-mesh of an open (`PreMesh.cpp`, on threads), the view's own build
(`ViewProviderPartExt::captureVisualFill`) at an open, at every recompute
and at a change of detail, and the level builds of a served scene
(`MeshLevelBuild.cpp`). A crash in it is this process's. With
**`Workers/MeshInWorker`** on (the default; it was off until the user's
ruling below) the three call it through
`Part::meshShape()` (`Mod/Part/App/MeshService.h`), which sends the shape to
a helper process and writes what comes back onto the shape. On by default
since the same day (below).

UPDATE 2026-12-10 (register 298): a load's drain no longer calls it on the
GUI thread. A drain build that would mesh hands its shape to the pre-mesh as
a claim and parks until the claim lands (DocumentLoad.md sec 18.21). The
quit's waits on the helpers are bounded, and every GUI-thread wait on them
lets the GIL go (sec 110).

**The helpers** (`App::ServiceWorkers`, `App/ServiceWorkers.h`) are not a
document's pool. A WorkerPool's worker holds a copy of a document and moves
along its log; a mesh needs nothing of a document, and the copy goes stale
at every edit here, so a call to the pool would take a new one (0.3 to 0.6
s) each time. These hold no document: `ThunderealCmd -c "import FreeCAD;
FreeCAD._serveService()"` on copies of the configuration, connected by a
local socket, a kind registered by the module the call names (`part.mesh`,
`Part`). `call()` blocks the thread it is made on, any thread; up to
`Workers/ServiceWorkers` (2) helpers serve several threads at once, each
owned by a QThread here. A helper that dies making a call, or runs past the
call's time (`Workers/MeshTimeout`, 120 s) and is ended, is told to the
caller with how it ended and its crash's first frames (`WorkerCrash`), and
another is started for the next call. They end at `aboutToQuit` in the GUI,
at `Application::destruct` in the console; their directory goes with them,
unless one died there, whose log the error names.

**What goes across.** The shape in `BinTools_ShapeSet`'s form, with the mesh
it holds, so the helper's mesher decides as it would here; then:

- *Each location's transformation as it is.* BinTools writes a location's
  matrix and reads it through `gp_Trsf::SetValues`, which takes the scale
  out of the determinant and orthogonalizes the rest: a placement's rotation
  came back an ulp or so away, and a face under it was meshed with other
  nodes (`fcad-probes/worker/meshroundtrip.py`: a shape written and read
  back here meshes as the
  helper meshed it, not as the shape itself meshes). The gp_Trsf of each
  elementary location goes along as its bytes, and the helper rebuilds every
  location of what it read from them -- the placements of the sub-shapes, a
  face's surface location, the locations of the edges' and vertices'
  records -- checking each chain datum for datum.
- *What each resident mesh was made for* (`Poly_TriangulationParameters`),
  which BinTools does not keep. The mesher judges a resident mesh by it
  (`BRepMesh_ModelPreProcessor`), and so does a view
  (`tessellationIsRedundant`): without it the views met every mesh a helper
  made as unmade, and called again -- 244 calls at an open of scanner where
  there are 110.

The helper meshes and sends back what changed: each face's new
triangulation (its parameters with it), the polygons of the edges on it --
each said by where it was put, the face met at k and its edge met at j in
it, whose locations here give the polygon's as `BRep_Builder::UpdateEdge`
gives the mesher's -- and the polygon of an edge on no face. They are
written onto the shape as the mesher writes them (`UpdateFace`,
`UpdateEdge`), the polygons on the triangulations replaced taken off under
the fork's representation lock; so a twin's landing, a view's fill and a
level build read what the mesher here would have left.

**A shape that kills its helper** is left unmeshed and remembered, under the
shape a twin or a copy stands for (`standsFor`): it is not sent again and
not meshed here either, which is what the helper is for. A helper that
cannot be had at all -- no program, no start -- meshes it here, said once.

**The same meshes.** `Part.meshDigest(shape)` digests every triangulation
(nodes, UVs, normals, triangles, deflection, parameters) and edge polygon a
shape holds. Every shape of scanner after its recompute, copied, meshed
here and by a helper, bare and over a coarser resident mesh: 0 of 660
differ (`fcad-probes/worker/meshsame.py`; 88 did before the locations went
along exactly). The GUI,
`fcad-probes/worker/meshcost_gui.py`, the same session with the setting off
and on: the digests of all 405 shapes the same, and the same calls (150 at
the open, 106 for the full recompute, 24 an edit here, 20 a worker's
put-in).

**The cost** on scanner, the same probe, 2 helpers:

| | off | on |
|---|---|---|
| open (`openDocument`) | 4.74 s | 4.78 s |
| main thread blocked, open and 5 s after | 6.02 s | 6.34 s |
| meshing at the open | 1.63 s, here | 4.18 s end to end: helpers 1.42, started 0.30, written 0.09, put on 0.03, the rest waiting for a helper |
| full recompute here | 12.57 s (meshing 0.57) | 12.71 s (0.76) |
| an edit here | 9.51, 9.48 s (0.49, 0.52) | 9.63, 9.45 s (0.64, 0.62) |
| a worker's edit, its put-in | 0.413, 0.374 s | 0.423, 0.395 s |
| bytes, open | -- | 9.9 MB out, 14.4 MB back |
| helpers' resident memory | -- | 80 MB each quiet, 540 to 630 MB at their peak |

The open's meshing is longer end to end -- its 40 pre-mesh twins queue for
two helpers -- but runs beside the views' build, and the open is not longer.
A call costs about 2 ms over its meshing (written, sent, read, put on). With
4 helpers (before the parameters went along) the open's meshing was 4.18 s
against 4.61 with 2, the open no shorter, and each helper as large at its
peak.

Tests: `parttests.MeshServiceTest` (TestPartApp): a helper's mesh the mesh
made here for a box, a cylinder, a sphere, a torus, a fused solid, a solid
met at two places, an edge on no face and a cylinder placed by a rotation
(which a plain BinTools round trip meshes otherwise); finer, then coarser
over a resident mesh, and a helper's over one made here; the setting sending
it to a helper; a helper killed by a fault (the test's `crash`) costing the
shape its mesh and nothing else -- not sent again, not meshed here, the next
shape meshed by a new helper. TestPartApp 450, TestPartDesignApp 1073,
TestWorkerPool 79, Document 364 OK; ctest 1288 of 1288 (`PreMesh_tests_run`
crashed on the first try: its binary makes no application, and the setting
was read through one -- no application now means no setting). TestPartGui
and TestPartDesignGui with the setting on, every view's mesh a helper's (174
calls): the four of sec 64 fail as without it, and nothing else.

**On by default** (the user, 2026-11-25): a crash of the mesher costs a
helper and the shape's mesh rather than the session, for about 0.1 to 0.2 s
on a recompute here, nothing seen on an open or a put-in, and two processes
of 80 MB that reach 540 to 630 MB each at an open of scanner. Off in a build
that runs no processes (`__EMSCRIPTEN__`) and where there is no application
(a test binary's). `MeshServiceTest.testItIsOnByDefault`; ctest 1288 of 1288
with it on, the GUI tests' views meshed by helpers.

## 66. A worker's first routed expression boots its guest (2026-11-25)

Reported from the Windows box after merging Worker into main: three tests
of `TestWorkerRecompute` (`testARecomputeIsSplitOverTwoWorkers`,
`...OverThreeWorkers`, `testACheapJoinIsMadeHereSoWhatItGathersSplits`)
ran past their timings by 0.3 to 0.8 s, each part of a split its branch's
sleep and about 1.8 s more. Traced there (a print in `_Counted.execute`):
the 1.8 s fell, once in each process, between the first object executed
and the first that reads an expression -- the first expression that process
evaluated.

With a Pyodide runtime installed, expressions are routed to the sandbox
(`Expression/Sandbox:Evaluate`, on; sec 3.5 of `docs/Sandbox.md`), and the
first routed evaluation in a process boots its guest. A worker is a new
process: its first expression pays the boot. The mini's default profile has
no runtime, so these tests had run native here; with one
(`FREECAD_USER_HOME=~/works/sw/pyodide-home`) two of them fail the same way
here, 1.7 s a part.

The tests are about splitting: `TestWorkerRecompute.setUp` turns routing
off for its pool's workers too (they take the setting with the copy of the
configuration the pool writes). With the runtime: the class 35 OK in 76 s,
where it was 2 failures in 129 s; without: TestWorkerPool 79 OK.

What this costs a user with a runtime installed, and what sec 67 took off
it: A worker's
first job that evaluates an expression -- any recompute of a document with
a spreadsheet -- is 1.7 s longer on the mini, once per worker; a worker
lives until it has been idle `IdleSeconds` (30 s). Sec 67 boots it while a
worker waits for work, which takes it off the first job of a worker started
ahead of need, not of one started for that job.

## 67. A worker boots its guest while it waits for work (2026-11-25)

The user's ruling on sec 66: the guest started in the background. A worker
now starts a thread as it connects (`WorkerPool::serve()`) that asks
`ExpressionSandbox::evaluationRouted()` -- the preference, then the host's
`available()`, which boots the guest -- where `Workers/BootSandbox` (on)
says so; with no runtime, or routing off, it returns at once.

Two things had to change for that thread to get anywhere:

- **The worker lets Python's lock go while it waits for a message**
  (`serve()`'s `receive`, around `waitForReadyRead`). It runs inside a call
  from Python and held the GIL throughout; the boot takes it for what it
  asks of the host (the bridge's ops, `tellGuiUp`), and got it never.
- **The host's lock is not waited for holding Python's**
  (`ExpressionImageHost.cpp`, `HostLock`, at all 26 of its entries). The
  boot holds the host's lock and takes the GIL; an evaluation meanwhile on a
  thread that holds the GIL would wait for the host's lock with it. A thread
  that finds the lock taken lets the GIL go while it waits.

What it does not do: boot beside the copy's open or a job. The worker holds
the GIL while it opens its copy and while it makes a job, and the boot waits
for it there. So a worker started for a job that comes at once still pays
the boot in that job; one the pool started ahead of need -- it grows by one
after a job (sec 44) -- or one that waited between jobs has its guest up.
Measured on the mini with a runtime installed, a worker's first job asking
for the guest:

| | started and sent the job at once | waited 3 s first |
|---|---|---|
| `BootSandbox` on | 1.50 s | 0.000 s |
| `BootSandbox` off | 1.50 s | 1.52 s |

`TestWorkerPool.testAWorkerWaitingForWorkHasItsGuestUp` (skipped where no
guest boots, as the sandbox's own tests are; run with
`FREECAD_USER_HOME=~/works/sw/pyodide-home`): under 0.3 s with it on, over
0.3 s with it off. The split tests of sec 66 still pin evaluation native:
their second worker is started for the timed job. TestWorkerPool 80 OK with
the runtime (one skipped without it), TestPartApp 451, TestPartDesignApp
1073, Document 364; ctest 1288 of 1288.

## 68. A first picture at leisure lands behind every one in view (2026-11-25)

From the Windows box after the Worker merge: `tests/gui/boxes-out-of-view.py`
failed 3 runs in 4, "none of those [the out-of-view boxes' meshes] before
the last of the ones in view". Since c5ba1fda2e the load's drain skips the
visuals no view draws, so its closing line comes sooner (1.7 to 3.3 s
after the open there, against 4.16 s), and the drain's end is all that held
a first picture asked for at leisure (`docs/DocumentLoad.md` sec 18.13 item
4): one landed while a first picture of the view was still on a runner,
which the hand-out to the runners is free to allow.

Sec 18.13 puts them "behind everything asked for in view", so the landing
of one now waits for those too (`MeshLevelSource.cpp`): `LandingItem::held`
holds an at-leisure item while `inViewFirstsOutstanding()` is not 0 -- the
first pictures the camera sees still queued or in the ready line, and those
a runner took, counted by a token (`RefineJob::inView`) taken under the
lock the line is read with as the job leaves it, and let go with the job or
the end of its landing's closure, so a job that fails or is dropped lets go
too. A held item is looked at again by the pump's poll, as before.

On the mini, where the test passed before: `boxes-out-of-view` 9 of 9 in
three runs of three; `boxes-out-of-view-turn` 10, `first-picture-first` 6,
`link-hidden-child-unbuilt` 33, `drain-waits-for-premesh` 14,
`drain-turn-grows` 12; the SceneLadder, PreMesh, TurnBudget and MeshTwin
unit tests. The Windows run is the one that showed the race, and is to be
run there.

Beside it, from the same report, two tests made to read what they mean:
`sheet-metal-commands` compares a bend line's z with the solid's exact box
(`optimalBoundingBox()`; its BoundBox is loose since a13782b00f), and
`portrait-pick-vs-draw` waits for the camera to stand still after
`viewFront()`, which animates (5 unchanged reads), before its pick sweep.

## 69. A worker standing for the next one a pool needs (2026-11-25)

Sec 67's boot helps only a worker that waits before its first job. The
one that does not is the common one: the GUI's Recompute goes to a pool
(`Workers/RecomputeCommand`), which starts its first worker for that job,
and a worker quits after `Workers/IdleSeconds` (30) without work, so the
next recompute after a pause starts one again. Measured on the mini with a
runtime installed (`fcad-probes/worker/coldstart.py`, a pool stopped and
started, one `test.guest` job at once): 1.68 s from submit to result, of
which the guest's boot is 1.50 s and the start and copy open 0.18 s. The
boot cannot overlap the open or the job (sec 67), and there is little of
them to overlap with.

So one worker is started ahead of need, for the whole process
(`WorkerPool.cpp`, `Standby`): no document's yet, its guest booting while
it waits on a socket of its own. A pool that needs a worker
(`Private::spawn()`) takes it (`adopt()`): the process and its socket
become one of the pool's, and the setup it is sent opens the copy as for
any other. Once a pool's worker says it is ready, another is started to
stand for the next -- after the start rather than beside it, which would
share the cores with the boot the job may be waiting for.

What a taken worker has that a started one would not:

- **Settings from earlier.** It was started with its own copy of them. The
  setup names the pool's copy (`settings`), and the worker brings its own
  to it one value at a time (`syncParameters`), so an observer is told of
  what changed and nothing else. What a worker reads as it starts cannot be
  brought along that way -- `Workers/BootSandbox`, the sandbox's settings
  under `Preferences/Expression` -- so a change under either retires the one
  standing, and it is not taken.
- **Its log elsewhere,** in the standby's own directory
  (`Workers-<pid>-standby`), not the pool's. A crash's report is read from
  where it is (`Proc::log`).

`Workers/Standby` (on) turns it off. The one standing ends when the last
pool goes (its document closed) and at exit.

Measured as above, a pool stopped and started each round:

| | submit to result | guest waited |
|---|---|---|
| no standby (round 0, or `Standby` off) | 1.68-1.86 s | 1.50-1.66 s |
| standby up for 5 s | 0.062-0.063 s | 0.000 s |
| standby started 0.2 s before (rounds back to back) | 1.64 s | 1.61 s |

The last row is the limit: a worker taken as soon as the one before it was
ready has just begun its boot, and the job waits for it as before. One that
stood for 1.8 s (the round before took that long) waited 0.15 s.

In the GUI, where the event loop takes the standby's connection
(`fcad-probes/worker/standby_gui.py`: a document with an expression,
Std_Refresh, the pool's workers ended, Std_Refresh again): with a runtime
1.86 s for the first recompute and 0.155 s for the one on the worker taken
standing; without one 0.34 s and 0.16 s -- the start of the process and its
imports, which the standby saves too.

The cost is the process standing, for as long as a document has a pool --
where the workers themselves are gone after 30 s. What it costs is its
physical footprint (`vmmap -summary`, the figure Activity Monitor shows as
Memory: dirty pages, compressed or not), not its resident size, most of which
is clean pages of the libraries and the runtime's files that every worker
and the host share (`fcad-probes/worker/standbyfoot.py`, two documents, so
two pool workers and the standby, on the mini):

| process | resident | footprint |
|---|---|---|
| host, no pool yet | 68 MB | 31 MB |
| worker or standby, with a runtime | 378-427 MB | 140-182 MB |
| worker or standby, no runtime | 68-73 MB | 30-31 MB |

The peak footprint is within 0.1 MB of the standing one, so the guest's boot
does not leave a higher high-water mark behind; the spread with a runtime is
from run to run and between processes of the same run, the standby among
them. About half of a worker's footprint with a runtime is one region kind
(`footprint`: "app-specific tag 16", 72-82 MB dirty), the rest malloc.
(That region is V8's own, and 18 MB of a worker's footprint was garbage
the boot left: sec 78.)

Two things the tests found on the way:

- **A text setting's value is not where `GetAttributeMap()` looks.** It
  reads the `Value` attribute, which bools, numbers and unsigned have; a
  text's value is its element's text. The first sync took every text
  setting of a taken worker to an empty string. Texts go through
  `GetASCIIMap()`.
- **A worker could be ended twice, the second time counted as a failure.**
  `finished()` waits on the socket for what the worker said last, and that
  wait delivers the socket's `disconnected`, whose handler ends the worker
  (`kill()`, then `finished()` again). The inner call did it all -- the job
  tried again, the next worker taken -- and the outer one went on with the
  job cleared, so counted a worker gone with no job: three of those and the
  pool stops ("the workers exited"). Older than the standby; taking one
  only moved the timing onto it (the crash tests of sec 37, after the other
  classes of `TestWorkerPool`). `Proc::ending` keeps the inner `finished()`
  and `kill()` out -- `kill()` would also have marked the worker killed by
  the pool, and its crash report gone unread.

Tests (`TestWorkerPool`): `testAStandingWorkerIsTakenForTheNextJob` (the
job's worker is the one standing; with a runtime its guest is up, under
0.3 s), `testATakenWorkerHasThePoolsSettings` (a setting made since is
there, one removed since is not),
`testAStandingWorkerIsRetiredByWhatAWorkerReadsAsItStarts`,
`testNoWorkerStandsWithStandbyOff`.

**What is left once a document's workers have gone, scanner in the GUI**
(`times_gui.py`, `PROBE_ONEHERE=1 PROBE_GONE=3`: `IdleSeconds` 3, and each
job waits until the pool has no worker; the `hole_radius` edit of sec 53,
recomputed here and then by one worker, three rounds; the mini's default
profile, no runtime):

| `Workers/Standby` | `Start` | `Queued` (the open of the copy in it) | job's recompute | read + apply | total |
|---|---|---|---|---|---|
| on | 0.42-0.46 s | 1.16-1.17 s (1.16-1.17 s) | 9.79-9.85 s | 0.51-0.53 s | 11.95-11.99 s |
| off | 0.44 s | 1.32-1.35 s (1.14-1.15 s) | 9.83-9.99 s | 0.50-0.51 s | 12.11-12.30 s |

Without a runtime the standby saves the process's start and imports,
0.16 s. What waits after it is the worker's open of the copy, 1.16 s, and
`Start`'s snapshot, 0.44 s on the main thread. Both are small beside the
recompute the job is for. A worker that kept the copy open would save the
1.16 s, at the memory of holding it (`fcad-probes/worker/docfoot.py`,
scanner opened, one job, in the console): a worker holding the document
has a footprint of 158 MB without a runtime and 250 MB with one, against
the standby's 30 MB and 146 MB -- before any recompute adds its shapes.

## 70. A document's last worker keeps its copy open while memory allows (2026-11-26)

Sec 69 left the open of the copy as the largest wait once a document's
workers had gone: 1.16 s on scanner, against the standby's 0.16 s. The
user's ruling: keep the document open, gated by the system's memory, and
automatically; the judging made settings.

Now the pool's last worker, idle past `IdleSeconds`, is not told to quit.
It stays, its copy open (`keptOpen`), and the next job is made on it: moved
along the log to the newer copy (sec 57 moves it while the document is
quiet), or opening the copy whole when the rows do not fold. A second
worker of the same pool goes as before. `IdleSeconds` 0 still asks for no
worker idle, and keeps none.

Whether one may be kept is judged as it would go, and again every
`KeepOpenCheckSeconds` (2) while any is kept, by Preferences/Workers:

| setting | default | kept while |
|---|---|---|
| `KeepOpen` | on | on |
| `KeepOpenMemoryUse` | 85 | the machine's memory in use, 100 * (1 - available / total), is below this percent |
| `KeepOpenPressure` | 1 | the system's own word on its memory is below this level: 1 low, 2 critical; 0 does not ask |

Available memory is what `grow()` already reads before it starts a second worker: free, inactive
and purgeable pages on macOS, `MemAvailable` on Linux, `ullAvailPhys` on
Windows. The system's word: the kernel's `memorystatus_vm_pressure_level`
on macOS (warn 1, critical 2); on Linux the pressure stall information, 10 %
of the last 10 s stalled on memory by some task (1) or all (2); on Windows
the low-memory resource notification (2), which has no warning before it.
When the judging fails, the worker kept longest across all pools is let go
of, one each look, so that what the first gives back is seen before the
next goes. Without an event loop the look is made by `poll()`.
`pool.memory()` says how it judges now (`Use`, `Pressure`, `KeepOpen`,
`Why`); `pool.info()` counts `KeptOpen` (now), `KeptOpenTimes` and `LetGo`.

**What it buys, scanner in the GUI** (`times_gui.py`, `PROBE_ONEHERE=1
PROBE_GONE=3`, as at the end of sec 69: `IdleSeconds` 3, each job waiting
until the pool's worker has gone or is kept; memory in use 63-69 % all
through, pressure 0):

| `KeepOpen` | round | `Start` | `Queued` | `Setup` | total |
|---|---|---|---|---|---|
| on | 1 | 0.45 s | 0.60 s | 0.60 s (opened whole) | 11.23 s |
| on | 2, 3 | 0.14-0.19 s | 0.15-0.21 s | 0.42-0.43 s (moved, in the quiet) | 10.62-11.07 s |
| off | 1-3 | 0.43-0.46 s | 1.15 s | 1.14-1.15 s (a new worker) | 11.94-11.96 s |

0.7 to 1.3 s less of a 12 s job: the open is gone, and with the worker
still there the quiet time's snapshot and move (sec 57) are made before the
job asks, which is what takes `Start` down too. In round 1 the kept worker
opened the version whole -- no move since its open had been made -- at 0.6 s,
half of what a new worker took. The cost is the kept worker's memory:
158 MB of footprint for scanner without a runtime, 250 MB with one (end of
sec 69), more once a recompute's shapes are in it.

Tests (`TestWorkerPool`): `testTheLastIdleWorkerIsKeptWithItsCopyOpen` (the
next job, after a change, is made on the same pid, nothing spawned),
`testAKeptWorkerIsLetGoOfWhenMemoryIsShort` (`KeepOpenMemoryUse` 0: let go
of, and none kept after the next job), `testOnlyTheLastIdleWorkerIsKept`
(two workers, one stays), `testTheMemoryAsJudged`; `testIdleWorkersGo`
turns `KeepOpen` off. TestWorkerPool 88 OK plain (1 skipped) and 88 OK with
the runtime; TestAnimation 78 OK.

## 71. As many helpers as the machine runs threads (2026-11-26)

Reported from the Windows box after `Workers/MeshInWorker` went on by
default (sec 65): `tests/gui/hold-per-document.py` failed its sequences 3
and 4 every time, and passed with the setting off. A load's pre-mesh
(`PartGui/PreMesh.cpp`) posts each shape to the compute pool's threads, and
each of those, with the setting on, blocks in `ServiceWorkers::call()` for a
helper -- of which there were two at most. A document's meshes were made two
at a time where they had been made on every thread.

On the mini (8 threads), the test's sequence 4 (`New`, 80 solids of 992
faces, with `Small`, 20, opened right after it; New's view active):

| meshes made | New filled in by | Small filled in by |
|---|---|---|
| here, on the threads (`MeshInWorker` off) | 3.08-3.14 s | 1.90-1.92 s |
| by 2 helpers (the limit before) | 10.28 s | 3.13 s |
| by 8 helpers (`ServiceWorkers` 8) | 4.39 s | 1.41 s |
| by the helpers as now (one a thread: 8 here) | 4.44-4.50 s | 1.40-1.42 s |

Now `Workers/ServiceWorkers` is 0 by default: one helper for each thread the
machine runs at once (`QThread::idealThreadCount()`), 2 at least; a number
set is the limit as before. `ServiceWorkersKept` (2) of them stay however
long they are idle. The process of each one past them ends once idle for
`ServiceIdleSeconds` (30), and its thread starts one again when a call finds
the others busy. A helper holds 32 MB of footprint idle; eight at a load are
about 260 MB, back to 64 MB half a minute after it. `Part.meshServiceInfo()`
gives `Limit` and `IdleEnded`.

The rest of the gap to the threads here is the helpers' own cost: the shape
written and read back, and its mesh, each way.

**Sequences 3 and 4 fail on the mini whichever way the meshes are made**,
in this process's threads too: there Small is through before New with New's
view active (3.14 s against 1.90 s), and in sequence 3 New builds 8 to 10
visuals while Small fills in, where the test allows 5. Every document's
meshes come so fast here that what the test measures is the drain's
leftovers ("what it leaves is the next one's", docs/DocumentLoad.md sec
18.15): the document in front waits for its first pre-meshes, and the one
behind, whose meshes are already made, builds in that time. Not what this
section changes, which is the Windows failure's cause. Whether it passes
there now is for the Windows box to say.

Tried and taken out: handing the pre-mesh's claims out in the drain's order
of documents, the active view's first, rather than in the order they came.
Sequences 3 and 4 came out the same (Small through by 1.37 s with it, 1.34 s
without, helpers on; 1.14 s and 1.04 s here), because the window
(`windowFloor()`, two claims a compute thread, or 50000 faces and edges)
lets about 16 of New's solids out before Small's claims arrive.

Tests (`parttests.MeshServiceTest`): `testTheHelpersAreOneAThreadByDefault`,
`testAHelperPastThoseKeptEndsOnceIdle` (`ServiceWorkersKept` 0,
`ServiceIdleSeconds` 0.3: its process ends, and the next call meshes in a
new one). TestPartApp 453 OK.

## 72. An addon's FreeCADGui in a worker (2026-11-26)

The report (the reporter's staged be01cc13ab, scanner.FCStd): sixteen times
at the worker's open of its copy, OpticsWorkbench's `OpticalObject.py` line
483, `Gui.addCommand('Emitter', OpticalEmitter())` -- `AttributeError:
module 'FreeCADGui' has no attribute 'addCommand'` -- each followed by
`PropertyPythonObject::Restore: unsupported serialisation`. The copy's
optical objects had no class, and the worker went on to recompute the
document. The reporter's ruling, in order: a partial FreeCADGui in the
worker, real where it needs no event loop and faked where it does; or the
cost of a real event loop measured; and, as the last resort, the user
warned and the recompute taken back here.

**A real FreeCADGui in a worker: measured, not taken.**
`FreeCADGui.setupWithoutGUI()` runs in a worker (7 ms) and gives nothing:
`Gui::Application(false)` registers its Python functions only when the GUI
is enabled (`Gui/Application.cpp`, the block under `if (GUIenabled)`), so
addCommand, Selection and Control are still missing after it. The real API
is `Gui::Application(true)` over a QApplication, and that makes a
Gui::Document and a view provider for every object of the copy
(`slotNewDocument`), its Coin nodes and its tessellation, in every worker at
every open. `Thundereal.exe` under `QT_QPA_PLATFORM=offscreen` stood at
605 MB before its script had run, and then hung (offscreen on Windows has no
GL); `ThunderealCmd` peaked at 405 MB with the same document open and
recomputed (`hole_puzzle`, 65 objects, 3.5 s). So at least 200 MB a worker
before any view provider, in a program that does not start headless.

**`freecad.worker_gui`**, pure Python, is `sys.modules["FreeCADGui"]` in a
worker: `freecad.worker.serve()` installs it before the copy opens, and no
GUI library is loaded. A FreeCADGui imported before (an Init.py) is given
the same names.

- *Real, needing no event loop:* the command registry (`addCommand`,
  `listCommands`, `isCommandActive` false, `runCommand` running nothing),
  `addIcon`, `addIconPath`, `addLanguagePath`, `addPreferencePage`,
  `updateLocale`, `updateGui`, `translate`, `Workbench` and
  `addWorkbench`/`listWorkbenches`/`getWorkbench`/`removeWorkbench`,
  workbench manipulators, `doCommand` (run in `__main__`), `addModule`, a
  `Selection` with nothing selected whose observers are kept, a `Control`
  with no dialog, `getDocument`/`activeDocument`/`ActiveDocument` giving
  the App document with no view.
- *Faked:* `getMainWindow()`, a name the module does not know, and every
  attribute of a view object, answer an inert object that takes any call,
  attribute or item and never raises; it is false and empty. Each use is a
  fake, told to the recompute (`FreeCAD._workerFaked`).
- *A view object for each object of the copy*
  (`WorkerPool.cpp`, `attachViewStandIns`, at each setup): `ViewObject` is
  never saved and does not touch its object, and a worker's was None, on
  which `Ray.execute` failed -- it writes `fp.ViewObject.LineColor` after it
  sets its shape. The stand-in is true, so that `if obj.ViewObject:` takes
  the GUI's path. What a view provider has of its object's is real (the
  reporter: "most of the view object appearance property is actually a
  stand in for app namespace property"). Where the looks are the object's
  -- a `Part::Feature` -- `ViewProviderPartExt::onChanged` gives a write of
  these to the object, through the functions the object's own names call
  (ShapeAppearanceDesign.md sec 14.6.1), and so does the stand-in:
  - the same name on the object, read and written there: `LineColor`,
    `PointColor` (`Feature::writeColors`), `ShapeColor` (`writeOwnColor`),
    `Transparency`, `ShapeAppearance`, the five `Map*` flags; `Visibility`
    on any object, with `hide()`, `show()`, `isVisible()`; `Object`;
  - no name on the object, written as the view provider writes the store
    (`Part._writeViewLook`, the value read by the view property's own App
    type): `LineMaterial`, `PointMaterial` (`ElementAppearance.setBase`),
    `LineColorArray`, `PointColorArray` (`writeColors`); a read is a fake;
  - `MappedColors`, which does nothing to the object where its looks are
    the object's: kept by the stand-in.
  So `Ray.execute`'s colour is the object's look, made by the worker and
  sent back with the rest. Everything else -- the view's own (`LineWidth`,
  `DisplayMode`, `Deviation`, the `Render_*` properties), the view
  provider's Proxy, `ShapeMaterial` and `DiffuseColor` (written through
  accessors of the GUI's own types) -- is a fake.

The two addons here call, at import: `addCommand` (22 times),
`addWorkbench`, `addLanguagePath`, `updateLocale`, `getMainWindow`.

**What used a fake is made here.** The Recorder notes each fake against the
object being executed. After the recompute, such an object's entry is made
the other process's (`here`): its values are not sent, and the recompute
here executes it, with the view it has. The Report view says so, once a
session for each class of a document: "AddonByWorker#Wide (Wide), of
WorkerGuiProbe.Wide is recomputed in this process, not by a worker: its
execute() uses ViewObject.LineWidth, which a worker process has not got".
Its value
there was made without what it asked for, so the whole job is unfit instead
when another object of the job reads it, when it ran inside another's
execute(), or when it recomputed another itself. A job of a Python kind
(`freecad.worker._run`: an export) that used a fake is answered unfit: an
exporter reading a view object's colour is not making the file the GUI
would.

**The copy whose restore failed is not worked on.** The pool's list of
objects with a class (sec 2) is the pool's view of its own document. Now
the copy's restore reports each Python object it could not make
(`PropertyPythonObject::setRestoreFailed`, the class tried and what its
import raised), and the setup answers unfit with it: "...#OnlyHere
(TestWorkerPool._OnlyHere) cannot be restored in a worker: ...".

**And an unfit setup is the client's to do.** `pool.stop()` handed every
job back Cancelled; the GUI reads Cancelled as "the design changed under
it" and leaves the document touched (`WorkerRecomputeGui.cpp`). The test
below, on the tree before: Std_Refresh found "Plain has no Python class
here", and nothing was recomputed anywhere. Now an unfit setup stops the
pool with its jobs Unfit (`WorkerPool::stop(why, true)`), the GUI
recomputes here, and the Report view says why ("...: done in this
process").

**Not reproduced: why the guard did not fire on the reporter's box.**
Here, in the console and in the GUI, an object whose class the worker
cannot import is in the pool's list, and the setup answers unfit. The
reporter's log has no unfit and no reason, and the worker recomputed the
whole document after the failed restores (the migration recompute after
the open, `Application.cpp`). With the restore's own report the copy is
refused whatever the list says, and with the stand-in the import does not
fail.

**A missing file is a delete done.** `Base::FileInfo`'s retry
(`attempt`): a delete refused for a moment, which then does not find its
file on the next try, was reported "still refused after 2 tries ... No
such file or directory (2)" and failed. The file went while it waited (a
file pending deletion refuses the next open): it is a delete that went
through.

Not done:

- The view's own properties, which only GuiDocument.xml has: the
  reporter asked for a general way (2026-11-26, "dig deep to see what are
  and aren't possible to expose without FreeCADGui module"); the findings
  are with the reporter -- the copy's GuiDocument.xml is current by both
  copy paths, every saved type but Sketcher's layer list is an App type or
  one, its `<Defaults>` block gives what a save elides, a view provider's
  Python proxy imports; an enumeration is saved as its index alone; 71 ms
  to parse 1.84 MB of 2400 view providers.
- An addon that guards its view writes with `FreeCAD.GuiUp`, which is
  false in a worker, skips them there, and the worker's value is sent
  without them. Not seen in the two addons.
- A class that used a fake is not remembered: each recompute executes it
  in the worker first.

Tests: `tests/gui/addon-gui-by-worker.py` (`Mod/Test/WorkerGuiProbe.py`, an
addon module calling `addCommand` and `addIconPath` at import, with a
feature writing its view's `LineColor` and one writing its `LineWidth` in
their execute(); and, with OpticsWorkbench under `GT_ADDONS`, a ray on a
mirror, its length and wavelength edited). On the tree before: 5 of 6 of
the probe's claims failed. Now 13 of 13: the ray made by the worker, its
colour that of the new wavelength; the line width's feature alone made
here. TestWorkerPool: `testAnAddonsGuiCallsAreThereInAWorker`,
`testAJobThatUsedAStandInIsUnfit`,
`testAClassAWorkerCannotRestoreMakesTheRecomputeUnfit`, and
`TestWorkerViewObject` (the looks and Visibility through the stand-in, the
view's own a fake).

## 73. Every built-in object made by a worker (2026-11-26)

The reporter: "fix the code to make any built-in objects to recompute in
worker, the fallback is only for external addon code"; and, of the view
object, "let's find a more general way to expose those property as well
... simple property read write should able to pass through"; and "be
careful about view vs app space visibility discrepency problem".

**Whose code.** A fake (sec 72) is told with the class of the object that
used it and whether it is built-in (`freecad.worker_gui.origin`): the
proxy's module under the install's home (`App.getHomePath()`: its Mod,
Ext, lib) and not under the user's data or macro directory; an object
with no proxy is its C++ type's, built-in. A module may say it stands for
an addon's (`__freecad_addon__ = True`, `Mod/Test/WorkerGuiProbe.py`).
`recomputeInfo()["Faked"]` lists each made-here or taken-back object --
`Object`, `Class`, `Used` (with the file and line that used it),
`BuiltIn` -- and the Report view calls a built-in one a fault. A built-in
fake still falls back to made-here, so that nothing is made wrong, and
the tests fail on it.

**The view provider's saved properties.** A worker reads its copy's
GuiDocument.xml: the version's entry in the store at each setup (a move
along the log reads it anew), or the copy's file. Both are current: a
probe set a view's LineWidth after the save, and both copy paths had the
new value. An object's view properties are its class's `<Defaults>`
(`App::SharedDefaults`, which a save elides against) with its own over
them, by its stored view provider type, made when first asked.

- A read is the saved value (`FreeCAD._propertyValue(type, xml)`, the
  value read by a property of its type; the GUI's colour and appearance
  types are App's underneath and read as those). A name the view provider
  has not is an AttributeError, as on the real one, so `hasattr(obj.
  ViewObject, "DisplayLength")` is right.
- A write is kept for what reads it later in the job, and done again to
  the real view provider where the result is put in, after the put-in's
  recompute, in the worker's order (`freecad.worker_gui.replay`), as are
  `update()`, `signalChangeIcon()`, `hide()`, `show()` and a call of the
  view provider proxy's methods (its plain state read from the instance
  the saved views restore; a method called returns None there).
- Sec 72's looks (A) and their store writes (B) stay as they were: the
  object's own look written there, which another object of the job may
  read, and sent as the object's data.
- What stays a fake: the scene (RootNode and the rest), an enumeration's
  names (a save writes the index alone), a value held in an archive file
  of its own, Sketcher's layer list, a view property no save writes.

**Visibility.** `ViewProviderDocumentObject::onChanged` of Visibility
calls show() or hide() and writes the object's Visibility -- under
NoModify unless TouchDocument, not for a secondary view, not under the
User1 guard. A restore reads each from its own file under that guard, so
an object's and its view provider's can differ after an open; updateData
runs under it too. `vp.isVisible()` is the mode switch, which follows
Visibility outside updateData. So a worker reads the view provider's
saved Visibility, not the object's (the object's where the copy has no
saved views), and a write of it -- `obj.Base.ViewObject.show()` -- is
the object's too, as onChanged makes it, and done again to the view
provider, even where the object's does not change. Per-view visibility
(`ObjectVisibilities`, CoinRetirement.md sec 5.18) changes neither
Visibility nor the mode switch: an execute reading the view object sees
the same in both processes, a view asked directly is a fake, and the
entries stay the views'. A TempoVis hide in an edit with per-view tables
is such an entry; outside one it writes Visibility, which the copy has.
`tests/gui/views-by-worker.py` holds the census.

**The camera.** Draft's `get_normal` turns a plane's normal toward the
active 3D view's camera, and ArchComponent extrudes a structure's base by
it: in the GUI a structure's direction depends on where the camera looks
when it is recomputed. The GUI says its active view's direction with each
recompute job (`WorkerRecompute::setViewState`), and a worker's
`gui_utils.get_3d_view()` answers a view of that direction
(`FreeCADGui.worker_active_view`), its other methods fakes.

**The sweep.** `Mod/Test/TestWorkerBuiltIns.py` opens every FCStd under
the install's home, touches every object, and has a worker recompute it
with `Workers/NoteGuiUp` on, a diagnostic: `FreeCAD.GuiUp` read inside an
execute is a fake, as an execute that skips work without a GUI sends a
result without it. `tests/gui/builtins-by-worker.py` runs it in the GUI,
where the copies carry the views as the GUI saves them; the console's
own copies have none (a console session writes no GuiDocument.xml), so
there view reads are fakes the GUI does not have.

What it found, and what was done (built-in code fixed, none faked):

| | found | done |
|---|---|---|
| Draft Dimension, `App.GuiUp and obj.ViewObject: update()` | skipped in a worker | `if obj.ViewObject:`, the update replayed |
| Draft WorkingPlaneProxy, ArchSectionPlane, Shape2DView: a size from a view property | a fake | the saved value |
| BIM Site, `if GuiUp:` its view proxy's terrain switches | skipped | `if vobj and vobj.Proxy`, the call replayed |
| BIM components, `hideSubobjects` read GuiUp at every onChanged | skipped | by the property first, `o.ViewObject.hide()` replayed |
| ArchStructure through Draft `get_normal`, the camera | the normal unturned | the asking process's camera |
| CAM `waiting_effects`, GuiUp for a wait cursor | a fake, nothing different | asks Qt for a widget application |
| CAM LeadInOut, `ViewObject.signalChangeIcon()` | a fake | replayed |
| Sketcher sketches of CAM's tool bits (console only) | a view read with no saved views | none in the GUI |

**And a crash the sweep met.** Opening `draft_test_objects.FCStd` or
`EngineBlock.FCStd` -- any document with a Draft BSpline -- ended the GUI
in a stack overflow, worker or none: `RotationPy.xml` did not mark
`inverted()` and `isSame()` const, so `obj.Placement.Rotation.inverted()`
in the wire view's updateData of Shape wrote the placement back, which
moved the shape, which called updateData of Shape again. Both const now
(`tests/gui/draft-bspline-reopen.py`).

Left out of the sweep: four Addon Manager fixtures that are not
documents, and one that links to another (refused, sec 2).

**The sweep's flakes at `ctest -j 4` (2026-11-26).** Twenty faults in
parallel, none alone, all "used FreeCAD.GuiUp" with no file:line -- a
C++ Sketch among them. Not the objects' code: the guest's boot (sec 67,
`Workers/BootSandbox`) runs on a thread of its own while the worker
waits for work, and ends with `tellGuiUp()` reading `FreeCAD.GuiUp` to
tell the guest. Under `NoteGuiUp` that read was charged to whatever
object the worker's recompute was executing when the boot got there --
on a loaded box a first job's. The recorder is now the recompute
thread's (`thread_local`), and the host reads `GuiUp` only when it is
an int, as the App and the Gui set it, so a stand-in is never asked
even by a boot on the recompute's thread (a guest dropped by its budget
and booted again inside a job). `TestWorkerPool`'s
`testTheGuestsBootIsNotTheObjectsUseOfGuiUp` sleeps a first job through
the boot; `testAGuestsBootDoesNotAskAStandInForGuiUp` boots one under a
stand-in. Both need a pyodide runtime in the profile, which a box's
isolated test profile may not have -- where it has none, the race cannot
happen and the GUI sweep cannot show it.

Two of the test's own: in a build tree the home holds `Testing/`, the
other GUI tests' documents, which the sweep opened as they were being
written (now left out); and a document is swept, and the views test's
documents edited, only once their progressive load is over --
`Std_Refresh` is refused while one fills (`Command::invoke`), which is
what the views test's "made here" half met under load. The views test
also waits for its animated `viewBottom()` to arrive before the
recompute that reads the camera, rather than a fixed pump.

**A console's copy has no view object (2026-11-28).** The console's
sweep found one fault left on main once the guest's boot no longer
counted: Draft's WorkingPlaneProxy, `if obj.ViewObject:` and then
`ViewObject.DisplaySize`, the size of its plane. A console session
writes no GuiDocument.xml and has no `obj.ViewObject` -- None, and the
plane 1 -- while the worker gave every object of the copy a stand-in,
true, whose DisplaySize was a fake: the object taken back to be made
here. A copy that was read with no saved views at all now gives its
objects no view object (`freecad.worker_gui.load_views` notes it,
`view_object()` answers None), so an execute takes the asking
console's path; a copy with saved views is as before.
`TestWorkerPool`'s `testAConsolesCopyHasNoViewObjectInAWorker`; the
sweep 52 swept, 0 faults, with a Pyodide runtime in the profile and
without.

A limit kept, not fixed: the recorder is the recompute thread's, so an
addon's execute that starts a `threading.Thread` of its own and uses the
FreeCADGui stand-in from it is not recorded -- the old process-wide
recorder charged such a use to the object executing. No addon known to
do it.

## 74. What reading the worker code over found (2026-11-26)

The worker code read whole, for faults rather than for a feature: the pool,
the recompute client, the helpers, the crash reports. What was fixed:

**A worker's death could take this process with it.** `claim()` walked
`procs` itself while it looked in on the other workers, and
`releaseDirectory()` while it told them to quit. Both reach `finished()`,
which takes a worker out of the list, and `claim()` reaches `grow()`, which
adds one: a second worker dying, or its result starting a third, while a
client waited in `claim()` left the loop on a list that had changed under
it. Both walk a copy now, as `poll()`, `checkIdle()` and `submit()` always
did; `gone` keeps the ended ones for as long as the call runs.

**Std_Refresh did nothing on a document that skips recomputes.** The
command forces its recompute (`recompute(None, True, True)`); handed to a
worker, the result was put in by a recompute that was not forced, which
`Document::recompute()` turns away at once on such a document
(`Document::SkipRecompute`). The result's files were read and deleted, the
status bar said "recomputed by a worker", and the document stayed touched.
`WorkerRecompute::start()` takes `force` now (`pool.recompute(objs,
force)`, `Gui::recomputeByWorkers(doc, force)`): not forced, such a
document is not handed over ("the document skips recomputes") and its
caller does what it did before; forced, the put-in is forced too, and so is
the recompute run here when the workers fail. A recompute handed over for
reaching what crashed a worker (sec 37) is forced where the document skips,
as it is reached only from a recompute that is being made.

**What had just crashed a worker was executed here.** A recompute run here
while one is with a worker claims it and waits (sec 19). When the worker
died in an object's `execute()` during that wait, the pool queued the job
again and `claim()` said `Failed`, with nothing of where it died: the
recompute went on and executed that object in this process. `claim()` tells
its caller of the death now (`Result* death`: `diedAt`, `how`, `stack`,
`crashLog`), the recompute puts it down to the object as after any crash
(sec 34) before it runs, and the job is not queued again for another worker
to start on (`Private::claiming`). One death is enough here, where the
other way is to execute it in this process next.

**Quitting inside a mesh ended the application badly.** `Service::stop()`
waited 10 s for each helper's thread and deleted it whether it had ended or
not; a thread in a call (to its timeout, 120 s) or starting a helper (60 s)
had not, and Qt ends the process for a running thread deleted. `stopping`
is read by the thread now where it waits -- in the call, and for the helper
to connect -- which ends the helper and the call ("the helpers were
stopped") within a moment, and `stop()` waits for the thread to its end. A
call made while `stop()` waits is answered the same way at once: it used to
start a thread that ended at once and stood in the list as an idle one,
for the next call to wait on with no end.

Smaller ones:

- A helper's crash report was never found: `howEnded()` gave
  `WorkerCrash::read()` the log's path, which takes what the log says.
- A helper's end before it connected is asked of the process
  (`waitForFinished(0)`): its thread turns no event loop, and `state()`
  alone did not come to say it. A helper that could not be started is not
  tried again for 30 s, so that not every call of a load waits for it.
- A job queued again after its worker's death is offered at once to a
  worker standing idle, not when the idle timer next looks (`IdleSeconds`
  later).
- `finished()` reads what the worker said last before it marks it over,
  and a result among that had the next job sent to the dying worker and
  counted as one it died over. `dispatch()` leaves one that is ending
  alone.
- `IdleSeconds` set to 0 lets go of a worker kept before (sec 70):
  `keepOpenAllowed()` says "IdleSeconds is 0".
- A result borrowed by a recompute that threw (the user's abort) stood as
  the document's hook until the next whole recompute, and gave an object
  recomputed by itself meanwhile the values made from what it read
  before. `Supplier::make()` gives values only inside a recompute of the
  document.

Tests: `TestWorkerPool` 91 OK (new:
`testADocumentThatSkipsRecomputesIsHandedOverOnlyForced`,
`testAWorkersDeathUnderARecomputeHereIsPutDownToItsObject`,
`testAKeptWorkerIsLetGoOfWhenNoneIdleIsAskedFor`),
`parttests.MeshServiceTest` 7 OK, `tests/gui/refresh-by-worker.py` with the
skipping document (8 claims), and the other ten worker GUI tests.

Found and left as it is, by what it would cost (the first, the third and
the fourth taken up in sec 75):

- No stage of a worker's life but a claimed job has a deadline: one that
  never says it is ready, or does not end when told to quit, stands in the
  list and the queue waits behind it.
- `send()` gives a write 2 s: a worker in a long job that is sent a large
  setup, or this process busy as a worker sends a large result, ends the
  worker.
- A console line that is not UTF-8 makes the header's `dump()` throw, in
  the worker's relay or in its result.
- A recompute of part of the document run here takes the whole of a
  worker's result and drops what it did not reach, which stays touched; a
  split recompute's part dropped for an edit is made here as the other is
  put in; a put-in that threw is counted as applied.
- The directories in the system's temp have names that can be told
  beforehand, and one found there is used; the helpers' sweep goes by the
  directory's age alone.
- A header of the wrong shape throws in a Qt slot; sizes past 4 GiB are
  narrowed; `IdleSeconds` past 2.1e6 overflows the timer's interval.
- The crash handler's other stack is the installing thread's only, and
  the helpers read the parameters from their threads with no lock.

## 75. A result not put in leaves its worker's copy ahead (2026-11-26)

Taking up what sec 74 left found a fault older than any of it.

**A worker's recompute changes its copy.** That is the design: its result
brings the document here to where the copy is, and the worker then moves
along the log from there (sec 29). A result that is not put in breaks it
with nothing said: the copy is ahead, and the next recompute there makes
the same values again, of which nothing came back: here the object was
supplied with no value put in (no property of it changed in the put-in)
and left up to date on what it held before. Why a value made the same is
not recorded there was not traced; the measurement is what follows. Measured, console, one worker:
`Slow.Input` 3 made by a worker (`Result` 6); `Input` set to 7, handed
over, the result cancelled once made; handed over again, with no change:
`Supplied` 1, nothing touched, `Slow.Result` still 6. A result dropped
for an edit leaves its worker's copy ahead in the same way, for every
object it had made that the edit does not reach; that case was not
measured.

A job says now that it writes its copy (`WorkerPool::Job::writes`, set for
a recompute), and the worker that made one whose result is not put in is
let go (`Private::retire()`, counted as `Spoiled` in `info()`): the next
job is made by another, on a copy of the document as it is. Where:

- the pool throws a result away, its job cancelled or dropped while it ran;
- the recompute client drops a result that came -- the design changed, or
  `cancel()` -- or cannot read it, or a recompute here used only part of
  it (below): `WorkerPool::spoiled(job)`.

What it costs is that worker's copy opened again by the next (1.2 s of the
scanner, sec 69), in the cases where a result was thrown away already.

**A recompute of part of the document took the whole result.** One run here
while the document's is with a worker claims it (sec 19), and
`signalBeforeRecompute` does not say what it is of: `doc.recompute([A])`
took the result, used what it reached of it, and the rest was gone with the
objects it was made for still touched and "recomputed by a worker" said.
What the result was made for and that recompute did not reach is handed
over again once the document is free (`State::again`, `startAgain()`);
`recomputing()` stays true across it, so nothing is said or run here in
between, and `waitRecompute()` waits for it.

**A worker that does not answer is ended.** One started, or told to open or
move, that is not ready after `Workers/ReadySeconds` (300), and one told to
quit that has not gone after `Workers/QuitSeconds` (30), is ended
(`checkStalled()`, each second while one is awaited, and in `poll()`; 0 for
no end; `Stalled` in `info()`). Counted from when it was told or last said
anything; not while it is in a job, whose time is the job's. Before, no
other worker was started while one was not ready or was going (`grow()`),
and the queue stood behind it with no end. One not ready counts as a
worker that failed: three in a row stop the pool, and its jobs are told.

**Text that is not UTF-8** in a header -- a console line with a path in the
system's encoding, relayed -- is sent with the bytes replaced; `dump()`
threw over it, out of whatever code had written the line.

Tests (`TestWorkerPool`, 94 OK): `testAResultNotPutInIsNotBuiltOn`,
`testARecomputeOfPartHereHandsTheRestOverAgain`,
`testAWorkerNotReadyInTimeIsEnded` (`ReadySeconds` 0.001: every worker
ended, the pool stopped, the job told Cancelled).

Left of sec 74's list: `send()`'s 2 s, the temp directories' names, a
header of the wrong shape in a slot, sizes past 4 GiB, a split part
dropped for an edit made here, a put-in that threw counted as applied, the
crash handler's stack and the helpers' unlocked parameter reads.

## 76. The rest of what the reading found (2026-11-26)

What sec 75 left of sec 74's list, by what each could cost:

**A write that stood for 2 s ended the worker.** `send()` waited 2 s for
the bytes to go and took a write still standing for the other end gone. A
worker in a long job does not read: sent a setup larger than what the
socket holds (`takeCopy()` tells every worker of a new copy, one in a
job too), it was ended in the middle of the job, and this process stood
2 s for each. The other way round, a worker sending a result while this
process is busy gave up on it and left. Now `send()` waits a quarter of a
second, and what has not gone stays with the socket, which writes it in
its next wait and with the event loop; only a socket that is no longer
connected is a failed send. A worker writes out what is left before it
closes (`flush()`, 30 s at most). No test: the sizes that stand are the
system's, and were not measured.

**The directories in the system's temporary files** were
`Workers-<pid>-<serial>` and `ThunderealService-<pid>`, and one found
there was used: on a machine whose temporary files are shared, another
user who made it first held the copies of the design and the
configuration the workers are started with. They are made by
`WorkerPool::privateDirectory()` now: `<kind>-<pid>-<what>-<8 random hex
digits>`, made new (one that exists is not used), for the user alone. Its
first call in a process removes those whose process no longer runs
(`CacheSweep::processGone()`): what a crash of this process left, a
document's whole copy among it, was never removed before, and the helpers'
own sweep went by the directory's age alone, which could take a running
session's after a day. Seen on the mini: two `Workers-*` directories of
earlier runs that were killed, gone after the first run with this.

**What a connection says before it is told apart** is read with nothing
taken for granted (`saidText()`, `saidLong()`): `value()` of a key of
another type throws, in the socket's slot, and anything of this user can
connect. One that announces more than 64 KiB is closed, not gathered. A
worker's own message that does not read as what it is taken for lets the
worker go rather than leave through the slot.

**Timer intervals** from `IdleSeconds`, `MoveWhenIdleSeconds` and
`KeepOpenCheckSeconds` are held to what an int of milliseconds takes
(`timerMs()`): 1e9 set for "never" overflowed.

The helpers connect to the application's `aboutToQuit` once, not once
more each time they are prepared again after a stop.

Tests: `TestWorkerPool` 95 OK (new: `testThePoolsDirectoryIsItsOwn`),
`parttests.MeshServiceTest` 7 OK, `TestAnimation` 78 OK, the eleven worker
GUI tests.

Still as it was: sizes past 4 GiB narrowed in a message; a split
recompute's part dropped for an edit made here as the other is put in; a
put-in that threw counted as applied; the crash handler's other stack on
the installing thread only; the helpers reading the parameters from their
threads with no lock.

## 77. The last of what the reading found (2026-11-26)

What sec 76 left of sec 74's list.

**A size past 4 GiB was narrowed.** A message gives its header's length
and its body's in four bytes each; one past that went with the length cut
short, and the other end read the rest of it as messages. `message()`
gives nothing for such a message now and `send()` fails on nothing, in the
pool and in the helpers. A helper's call is answered at once, "the request
is N bytes, more than a message carries", with no helper given it; a
helper whose reply is that large answers so instead. The helpers' copy of
a message also took its lengths as an `int`, which a body past 2 GiB
turned negative. No test: 4 GiB is half of the mini's memory.

**A split recompute's part dropped for an edit was made here.** An edit
that reaches one part's objects drops that part's job and not the other's
(sec 42); the other's result was put in as a recompute of everything the
recompute was made for, and that executed the dropped part's objects here,
in the put-in, with no worker's values for them. Each part keeps what it
was handed and why it was dropped (`State::Part::names`, `dropped`), and
the put-in leaves out what only a dropped part was handed, with the joins
over the parts (sec 59): they are left to the next recompute, as an edit
leaves what it drops when the recompute is not split (what the edit
changed touched, what reads it out of date). `recomputeInfo()["LeftOut"]` counts
them; the reason says "part of it was dropped", and the GUI's line says
how many were left to recompute. A part that failed is put
in as before, its objects executed here: a failure is what the client
recomputes here.

**A put-in that threw was counted as put in.** `Document::recompute()`
lets one exception out, the user's abort (the progress bar's), and it
stops the recompute where it is. The put-in counted it as applied, told
the workers the rows it had written as theirs, and counted what it had
made of a quarantined object as a clean run. Now an abort counts as a
drop (`Cancelled`; the GUI then says so and runs nothing here) and
anything else that comes out as a failure (`Failed`, which the GUI
recomputes here); in both the workers' copies are let go (sec 75), as the
document is not where they are. No test: an abort comes from the progress
bar only, and `execute()` of a Python feature cannot make one (its error
is a `Base::PyException`, which `_recomputeFeature()` takes for the
object's failure).

**The crash handler's stack was one thread's.** `sigaltstack()` sets the
stack of the thread that calls it, and `install()` is the worker's main
thread's: a thread of OCCT's pool, Qt's or Python's that ran out of stack
faulted again in the handler, and the worker went with nothing said. On
macOS every thread started once `install()` has run is given its own
(256 KiB, mapped, so a page costs nothing until a crash writes it), by
`pthread_create()` interposed (dyld's `__interpose`, which takes the place
of the call in every image loaded at launch but the one interposing). A
process that is not a worker never runs `install()` and is given none.
Linux and Windows are as they were: Linux would need its own way in, and
Windows has no such stack.

**The helpers read the parameters on their own threads.** A call comes on
a thread of the compute pool and an owner's loop runs on its own, and both
read `Preferences/Workers` there; `prepare()`, on a call's thread, saved
the whole user and system parameters for the helpers' copies. A parameter
group has no lock: a read beside the application's write of the same
group walks a tree being changed. `ServiceWorkers::init()`, called as the
application starts, reads the four values on its thread and again there
as `Preferences/Workers` changes, and makes the two copies there as text
(as the QApplication is made, in the GUI, which is after `init()`; and
again on that thread after any change of a parameter, once the event loop
turns). `prepare()` writes the text it is given. The helpers start with
the parameters as they were at the last copy, as before they started with
those at the first call.

**Why a worker did not send back a value made the same** (sec 75): with
`Document/OptimizeRecompute` on, its default, `Property::aboutToSetValue()`
keeps the old value and `hasSetValue()` returns before `touch()` when the
new one is the same, so no `signalChangedObject` is sent and the worker's
`Recorder`, which notes what an `execute()` writes from that signal, has
nothing to note. In a copy ahead of the document the value is already
there. Letting the worker go (sec 75) is then the fix, not a way round.
Seen, console, an `App::FeatureTest` holding `Integer` 5 and an observer of
`slotChangedObject`: `Integer = 5` is signalled 0 times with
`OptimizeRecompute` on and once with it off; `Integer = 6` once with
either.

Tests: `TestWorkerPool` 97 OK, 1 skipped (new:
`testAHalfAnEditDropsIsNotMadeHere`, whose put-in leaves 2 out and
executes none here, the tail as it was; and
`testAThreadAWorkerStartsHasTheCrashHandlersStack`, a thread started in a
worker with a 256 KiB stack and one started in the test's process with
none, macOS only), `parttests.MeshServiceTest` 7 OK, `TestAnimation` 78 OK,
the eleven worker GUI tests and a new one, `tests/gui/helpers-parameters.py`:
a parameter set on the GUI thread, the event loop let turn, the helpers'
first call made from another thread -- by a helper, and their copy holds
it. That checks the copy is made where it now is; a race is not a thing a
test shows. Not tested: a message past 4 GiB, a put-in that threw.

Nothing is left of sec 74's list.

## 78. What sec 77 left open (2026-11-26)

**A put-in the user stops, tested.** Sec 77 counted a put-in that threw
an abort as a drop, untested: a Python feature's `execute()` cannot throw
one (its `FreeCADAbort` is reported and rethrown as a `Base::PyException`
by the hook's error policy, `ReportThrow`, so `_recomputeFeature()` takes
it for the object's failure), and the abort comes from the progress bar.
So the test presses the progress bar's key: `tests/gui/putin-stopped-by-worker.py`
hands a cut's recompute to a worker with Std_Refresh, and a document
observer, as the first `Shape` of the put-in goes in, sends Escape to the
main window -- through the progress bar's event filter, which asks to
cancel -- and answers the question that follows ("Do you really want to
abort the operation?") Yes. The recompute's next step throws the abort.
Seen: the question asked once, the put-in counted `Cancelled` 1, `Applied`
0, its reason "putting it in was stopped"; the pool's `Spoiled` 1; the GUI
ran nothing here after it (`Started` still 1, what was left touched still
touched); the next Std_Refresh made by a new worker (pid 59764 before,
59765 after), put in, nothing touched, the cut's volume that of the edited
box, nothing executed here. A failure other than an abort (`Failed`) is
still untested: what `Document::recompute()` lets out is an abort, and
anything else in it is caught there.

**Windows threads have the handler's room too.** Sec 77 gave each thread
a worker starts on macOS a stack of its own for the crash handler. On
Windows the handler, the unhandled-exception filter, runs on the faulting
thread, and what it has left after a stack overflow is what
`SetThreadStackGuarantee()` kept back; `install()` kept 64 KiB on its own
thread only, so a thread of OCCT's pool, Qt's or Python's that overflowed
had the guard page's few KiB to write the report in. Now `install()` sets
a flag, and a TLS callback in FreeCADApp (`.CRT$XLF`, called by the loader
on each thread as it starts, on that thread) keeps the same 64 KiB on
every thread started after it. A process that is no worker keeps nothing
more. The test, `testAThreadAWorkerStartsHasTheCrashHandlersStack`, now
runs on Windows too: a thread started in a worker reports a guarantee of
64 KiB (`SetThreadStackGuarantee` given 0 says what it is), one in the
test's process less. Written on the mini, not built here: MSVC x64 only
(`_WIN64`), for the Windows box to build and run. Linux is still as it
was: it would take interposing `pthread_create()` in an ELF library, and
there is no Linux box here to prove that on.

**What "app-specific tag 16" is** (sec 69). The application-specific VM
tags are 240 to 255, which `footprint` numbers 1 to 16
(`VM_MEMORY_APPLICATION_SPECIFIC_1` is 240 and `_16` 255 in the SDK's
`mach/vm_statistics.h`): tag 16 is 255. The runtime is V8
(`libv8.14.6.202.34.dylib`), and V8's `mmap()` calls pass `0xff000000`
(`VM_MAKE_TAG(255)`) as the descriptor of an anonymous map (`otool -tV`:
`mov w4, #-0x1000000` before three of its thirteen calls; eight pass -1). A worker whose
guest has not booted has none of that tag; one whose guest has, 250
regions, 72.4 MB dirty -- a 4 GiB reservation in 128 MiB pieces (the size of
V8's pointer-compression cage) and many 256 KiB pieces at scattered addresses.
The runtime's own count (`ExpressionSandbox.memoryInfo()`, in a worker
job): the guest's linear memory 36.0 MiB, V8's heap 26.3 MiB used, and
30.4 MiB of array buffers, which come from the host's allocator and so
count as malloc (`fcad-probes/worker/tag16.py`, `tag16mod.py`).

**And 18 MB of it was garbage.** What the boot makes and lets go stays
until V8 collects it, and a worker waiting for work runs nothing that
would make it. `isolate->LowMemoryNotification()` after the boot, before
the runtime is live, collects it. Measured on the mini, a pool worker with
its guest booted, twice each way: footprint 145 MB -> 127 MB, the tag's
dirty 72.4 -> 54.3 MB, V8's heap 26.3 -> 17.7 MiB, the buffers 30.4 ->
24.9 MiB, the linear memory 36.0 either way. Its cost, the guest booted in
the console process three times each way (`fcad-probes/worker/bootgc.py`):
the boot 1.494-1.501 s without, 1.501-1.513 s with; the first four
expressions after it 7.4-8.0, 3.0-3.2, 2.4, 0.05 ms either way. A worker
boots while it waits for work (sec 67), so that is mostly not waited for.
The standby and every worker with a runtime stand that much lighter; the
GUI's own guest boots through the same code.

Tests, on the mini: `TestWorkerPool` 97 OK with the runtime
(`FREECAD_USER_HOME=~/works/sw/pyodide-home`, nothing skipped) and 97 OK,
1 skipped, without; `TestPartApp` 453 OK with it; `SandboxProgram` 47 OK,
`SandboxModelDump` 6 OK and the ten `ExpressionPyodide*` ctest entries
pass with it; the new GUI test 9 of 9. The worker with the final build:
footprint 124 MB, V8's heap 17.7 MiB. Not run here: the Windows code
(the TLS callback and the test's Windows half).

## 79. A split takes the workers that can run now (2026-11-28)

The coordinator, choosing between three ways (A below; the reporter may
overrule it): "a split must never be slower than the unsplit recompute,
and grow()'s memory rule stays whole".

**What went wrong.** `WorkerRecompute::start()` asked `splitParts()` for
as many parts as the pool's LIMIT allowed (`info().limit`, 2 by
default). Whether a second worker would really run the second part was
another rule: `WorkerPool::Private::grow()` starts one only once every
worker has made a job, so what one holds is known, and only while the
memory left holds one more like the biggest (sec 42). When grow() would
not start one -- no worker standing, so the one submit() starts has made
nothing; another worker busy with another job; too little memory, as on
an 8 GB box -- the first part went to the one worker, the second waited
in the queue, and dispatch() handed it to the same worker when the first
was done. The halves ran one after the other, slower than the recompute
whole (two hand-overs and a merge), and `Split` still counted 1. It is
what dwin's Windows run of `testARecomputeIsSplitOverTwoWorkers` saw
(both halves `MadeBy` one pid), and the mini showed it with the standing
worker stopped: one pid throughout, the second job queued 2 s, no grow.

**Now.** `WorkerPool::sideBySide()` says how many jobs submitted now
would run side by side, and the split is asked at that moment, not from
a cached count. It counts:
- the workers not busy and not leaving, less the jobs already queued for
  them;
- one more where grow() would start it. That test is grow()'s own: the
  rule is now `Private::roomForAnother()` (limit, each worker has made a
  job, the memory test), which grow() calls too. For a client taking
  results as they come (`consuming()`), grow() waits until a client had
  to wait, so in that state the extra worker is not counted.
With no worker at all it is 1, the one submit() starts. `splitParts()` is
handed that count in place of the limit, so with one worker that can run,
the recompute is not split; it runs whole on that worker, as it would
unsplit. `recomputeInfo()["SplitWorkers"]` is the count the last split
was given, and `info()["SideBySide"]` is the live answer.

**Split counts what ran side by side.** Counting only the workers that
can run makes that true by construction, with one gap: a worker grow()
starts for a part may come up later than the first part's worker is
free. So `apply()` looks at the parts that came in, each one's time from
being handed to a worker to its result being read (`Result::queued`,
`returned`). If none overlaps another, the parts ran one after another:
`Split` is taken back down and the log says so. A part that was dropped
or failed has no times, and then nothing is taken back.

**Tests** (TestWorkerPool):
- `testASplitWithNoWorkerStandingIsNotSplit`: the pool stopped, then an
  edit that would split. `SplitWorkers` 1, `Split` unchanged, one job,
  both halves `MadeBy` one worker. Before the change it split by the
  limit: both halves made by the one new worker, one after the other,
  and `Split` counted 1.
- `testASplitTakesOnlyTheWorkersFreeNow`: two workers split as before
  (`SplitWorkers` 2, two pids). Then one of them is busy with a 6 s
  `test.sleep`, `SideBySide` is 1, and the next edit runs whole on the
  free one while the other is still busy. Before the change it split,
  the second half waiting for the first half's worker.
- `testARecomputeIsSplitOverThreeWorkers` now reads as the pool grows:
  with one worker standing the first split has two parts (the pool grows
  to two), the next three (it grows to three), and the third is the one
  timed. Before, the first had three parts with two workers, one part
  waiting.

**Not done: growing the pool for a split before any footprint is known**
(B). It would split the first recompute too, starting a worker on an
estimate -- the document's own process, or a setting -- with its boot
seconds counted against the split's saving. grow()'s rule exists so that
a worker that does not fit is not started on a small box, and the
coordinator kept it. It is a measured follow-up, only if parallelism in
the first recompute after the pool starts is asked for.

## 80. A message too big to go, tested (2026-11-28)

Sec 77 made `message()` give nothing for a message past four bytes'
worth of length, and `send()` fail on nothing. It left this untested,
since 4 GiB is half the mini's memory. Testing it showed the
refusal was right but what came after was not.

**A job too big to send killed workers.** `sendJob()` sent the header
and, when `send()` failed, `kill()`ed the worker. The job went back to
the queue ("the death may not be the job's", sec 34), the next worker
was killed for it too, and it failed as "its worker died over it
(ended by the pool)", with `Died` set. It looked like a crash that never
happened, and cost two workers. Now `sendJob()` builds the message
before it marks anything sent. When it cannot, the job fails with
"the job is H + B bytes, more than a message carries; not sent to a
worker", `Died` false. The worker was never told it and is handed the
next job (`dispatch()`). A security state that went with the refused
header is not counted as told.

**A result too big to send ended the worker.** The worker's loop left on
a failed `send()`, so the worker exited and the pool read a death, with
the same two deaths and the same "died over it". Now a result that will
not fit is answered as a failure saying so ("its result is H + B bytes,
more than a message carries"), with no output, and the worker goes on.
The helpers already did this (sec 77, "the reply is ...").

**The seam.** `WorkerPool::messageMost()` is the limit everywhere:
`message()` in the pool and in the workers, and the helpers' `tooBig()`
and `message()` (ServiceWorkers.cpp). The environment variable
`FC_WORKER_MESSAGE_MOST` lowers it and can never raise it. It is read on
each call, since a test sets it after the start, and the workers and
helpers it starts inherit it. A worker or helper started before it was
set keeps the old limit, so the tests turn off the standing worker
(`Workers/Standby`) and end the pool's workers, or let the helpers end
idle, before they measure. `WorkerPool::tooBig()` gives the reason.

**Tests:**
- TestWorkerPool `testAJobTooBigToSendFailsAndKeepsItsWorker`: limit
  64 KiB, a 128 KiB `test.echo`. It fails with the reason, not
  `Died`, and the next job is made by the same pid with nothing
  spawned.
- TestWorkerPool `testAResultTooBigToSendFailsAndKeepsItsWorker`: the
  same for a `test.big` answering 128 KiB. A 1 KiB one after it is Done,
  by the same pid.
- MeshServiceTest `testAMessageTooBigForAHelperIsMeshedHere`. A box's
  4.5 KB request past a 2000 byte limit is not given to a helper. A fine
  sphere's 220 KB reply past 64 KiB, its request 1 KB, is said instead
  of sent. Each is meshed here (`FellBack` + 1) to the digest a mesh
  made here has, with `Died` unchanged, and the helper that refused the
  reply meshes the next shape.
With the seam but without the two fixes, both TestWorkerPool cases fail
as "its worker died over it (ended by the pool)". The helpers' code was
not changed beyond the seam: by its reading, sec 77 already ended such a
call with why. Their case is new coverage, not a fix, and was not run
without the seam, which the code before did not have.

## 81. A put-in that throws, not stopped by the user, tested (2026-11-28)

Sec 78 tested the user's abort of a put-in and left the other failure
untested: "what `Document::recompute()` lets out is an abort, and
anything else in it is caught there". That is true of a feature's
`execute()`: `_recomputeFeature()` catches every exception per object.
It is not true of the recompute's own code between two objects.
`Document::recompute()` catches only `Base::AbortException` and
`Base::Exception`, so a `std::exception` thrown there gets out:
a `bad_alloc`, or a JSON error in the hook's bookkeeping. The recompute
hook's `executed()` runs there, after `_recomputeFeature()` and outside
its catch, and during a put-in that hook is the `Supplier`.

**The fault hook.** `Workers/PutInFault`, a string the application never
sets, names an object. The `Supplier` reads it once when it is made, and
once that object has been put in, its `executed()` throws a
`std::runtime_error` saying so. That is the path a real fault would take.

**Tested** (TestWorkerPool `testAPutInThatThrowsIsAFailure`): First,
Second and Third in a chain, with the fault after Second. These
behaviours are sec 77's code, unchanged:
- The recompute counts as `Failed`, not `Cancelled`. Its reason starts
  "putting it in threw:" and names the fault.
- `Applied` is unchanged and nothing is executed here.
- The pool's `Spoiled` is 1: the worker's copy is ahead of the document,
  so it is let go.
- Second, where it stopped, is left touched. Third was not come to and
  keeps its old value. It is not touched, as an edit leaves what reads
  the object edited, and the next recompute makes it through Second.
- The client's recompute here gives 6, 12, 24, with nothing touched.
- The next edit is put in by a worker that is not the one let go.
The code before has no hook, so there the test fails only because
nothing throws. This is coverage of sec 77, not a fix.

## 82. Linux threads have the handler's stack too (2026-11-28)

Sec 77 gave each thread a worker starts its own alternate signal stack on
macOS, by interposing `pthread_create()` through dyld's `__interpose`
section. Sec 78 did the same for Windows with a TLS callback that keeps
stack back. Linux was left out, and
`testAThreadAWorkerStartsHasTheCrashHandlersStack` skipped there.

**How.** ELF has no interpose section, but it does not need one. A call
binds to the first definition in the process's global search order. That
order is the executable, then what it links breadth-first, and libc comes
after FreeCADApp, which `ThunderealCmd` and `Thundereal` link. So
WorkerCrash.cpp defines `pthread_create` itself on Linux, exported, and
every library's call reaches it: OCCT's thread pool, Qt's, Python's. It
finds the system's with `dlsym(RTLD_NEXT, "pthread_create")`, once.
Outside a worker, where `install()` never ran, it passes the call
straight on. In a worker it starts the thread through the same `started()`
as macOS: a 256 KiB stack is `mmap`ed, made the thread's with
`sigaltstack()`, and dropped by a cleanup handler however the thread ends.

The test reads the stack a new thread has through ctypes. Linux's
`stack_t` has `ss_flags` before `ss_size` and `SS_DISABLE` 2, where macOS
has them the other way round and 4, so `_threadAltStack()` lays the
struct out for each.

**On Linux** (dell's box, the side branch at 058f76f136, OCCT
9a93f1b0fb). The build is clean: gcc takes the `noexcept` against glibc's
declaration, and `--no-undefined` is fine. `nm -D` shows libFreeCADApp
exporting `T pthread_create`. TestWorkerPool ran 110 with nothing skipped:
the thread test runs there now, and passes. ExpressionSecurity* 29/29.

**Who binds to it** (`LD_DEBUG=bindings`). In `ThunderealCmd`, these
libraries' `pthread_create` binds to libFreeCADApp's: libpython,
libQt6Core, glib, libgomp, libv8, sqlite, zstd, IlmThread, openjp2, webp,
lzma, crypto and libFreeCADBase. libFreeCADApp's own lookup (`RTLD_NEXT`)
goes to libc. OCCT's TKernel made no call to it in that run, so its
binding was not seen; it resolves in the same global scope.

**Where it does nothing.** In a FreeCAD imported into a Python of its own
(`import FreeCAD` from a plain interpreter), every library binds to libc.
FreeCADApp arrives there by `dlopen`, local to the import, so it is not
in the global scope ahead of libc. That costs nothing, since a worker is
always `ThunderealCmd`. But a FreeCAD imported that way has no handler's
stack on its threads.

## 83. A split weighs the start of a worker it would wait for (2026-11-28)

The coordinator, on dwin's Windows run of sec 79: two split tests missed
their wall-clock bound of 3.5 s by 1 and 10 ms. Asked: does the decision
weigh a worker that is not yet standing against what the split saves?
It did not. `sideBySide()` counted the worker grow() would start as one
more that could run, at no cost. That worker runs nothing before it is
up, so a part handed to it waits for its start. Where the start
is long, a split saving 1.5 s could save nothing, and the rule of sec 79
was that a split is never slower than the recompute whole.

**Not what dwin's 1.4 s was.** The `Times.Start` in those runs is not a
worker's start. It is the recompute's own setup in
`WorkerRecompute::start()`: `pool->start()`, which takes the copy or moves
the workers along the log, then the split's planning and the submits. It
is paid unsplit as well. The tests' bound counted it, and that bound was
measured from before the recompute was asked for.

**Now.**
- `WorkerPool::standingFree()` counts the workers free now. A free worker
  is one that has opened a copy once (`copyDir` set) and is idle. A
  worker still starting is not counted, since what is left of its start
  is not known. A worker moving to a newer copy is counted: an edit sends
  that move as the recompute is asked for, which is why `ready` was the
  wrong test.
- `startsAnother()` is grow()'s rule (sec 79): one more would be started.
- `sideBySide()` is the two together, as before.
- The split first asks `splitParts()` for parts over both. If that needs
  the worker yet to start (more parts than are standing), the split is
  kept only when its saving, less `Info::startSeconds`, still clears
  `Workers/SplitSeconds`. `startSeconds` is the pool's measured average
  from a worker's start to its copy open. Otherwise the split is asked
  again over the standing workers alone, and the log says why.
- An unmeasured start (no worker of the pool has started) is not
  counted.
- `recomputeInfo()["SplitStartWeighed"]` is the start weighed, 0 when
  none was.

**Tests.** The split tests claim the split's speed, so their workers now
stand first. `splitChains()` ends with `standing(2)`. The three-worker
test calls `standing(3)`, which goes round with 1.5 s `test.sleep` jobs
until that many distinct pids have made one. The new
`testASplitThatWouldWaitForAWorkersStartIsWeighed` runs in three steps:
- Two standing: the split's `SplitSaving` is read, with
  `SplitStartWeighed` 0.
- The pool is stopped and one worker made to stand again, so its
  `StartSeconds` is known. With `SplitSeconds` set between saving less
  start and saving, the recompute is not split: `SplitWorkers` 1,
  `SplitStartWeighed` > 0, one job.
- With it set below saving less start, it splits and the pool grows for
  it, on two pids.

## 84. A removed property goes with the values (2026-11-28)

The smoke corpus, 2026-11-27: worker recomputes of several documents
(servant, pipe, and others) were taken back as unfit, each with
"`<obj>._BaseShape1` was removed by the recompute". Part keeps a replaced
shape, as a dynamic `_BaseShape<N>`, for as long as a reference is
missing from the new one. Its reconcile, on `signalRecomputed`, lets it
go once the recompute has found the element again. Any removed dynamic
property that is saved marked the result spoiled: this process cannot be
given a removal by values, and the job was made here instead.

**Now.** The removal goes with the values:
- One removed while an object executes belongs to that object's entry.
  Where the entry is put in, the property is removed before its values.
  One removed and added again by the same execute() (a type changed) is
  then added as the worker added it, from the added list.
- One removed once no object was executing (the reconcile) goes in a
  list after the entries. It is removed here once the put-in's recompute
  is over, only if everything was put in. If this process executed an
  object itself, what refers to what here is its own, and its reconcile
  decides.
- One already gone here is the same as removed. This process's own
  reconcile may have let it go first.
- One that names a property this process has as static, or an object it
  does not have, is a warning. For an entry's removal, that object is
  executed here.
- A value written before the removal is not sent. The property is gone,
  and its address may be the next property's.
- One removed by an object made here (`entry.here`) is not sent. That
  object's execute() runs here and removes it itself.

The result's format is `FCWRCP03`: each entry ends with its removals
(object, name), and the after-recompute list follows the entries.

Objects made or removed by a recompute still spoil the result. Those are
a separate change to the protocol.

**What it lets through, on the corpus (2026-11-28).** Four documents
whose worker recompute was unfit now apply: the dollhouse (kukolnyj_dom) and pipe with
0 twin differences, and the sideboard (servant_1) and the shelf
(etazherka_2) with differences that exist without this change.

The put-in is faithful. Asked after its job, the worker's own copy holds
what this process holds after the put-in. The differences are the
worker's recompute against this process's (the corpus loop's twin, from
a fresh open, `docs/SmokeTesting.md` sec 2.2):
- The shelf: Pocket006 and Binder end with `_BaseShape1` and
  `_BaseShape2`, the references on 2, where this process alone makes
  only `_BaseShape1`. The worker replaces their shape twice while a
  referrer is missing, and the orphaned generation is dropped at the
  next save. The saved file then names the generation 2 instead of 1,
  with its references consistent. It is not an automatic rename: no
  "rename dynamic property" in either log. Why the worker replaces it
  twice is still open. The sideboard's Import011/014 and Pocket042 are
  the same. Two ExternalGeo differences are a signed zero in an arc's
  axis, `(0, -0, -1)` against `(-0, 0, -1)`.
- The sideboard is not idempotent: a second recompute of everything,
  with or without a worker, makes Sketch015 Invalid ("redundant
  constraint 75"), leaves five Imports Touched and moves sketch geometry.
  Headless, one worker recompute equals one of this process's. In the
  GUI the open's migration makes each side two passes: two by the worker
  leave Sketch015 clean, two here leave it Invalid. A user who
  recomputes the migrated file was shown the Invalid when the job was
  unfit, and is not now. Which side is right is not known, since the
  Invalid on a second pass is itself the defect.
- The Invalid is the Sketcher's, not a worker's. A solved sketch re-solved
  from its own solution moves about 1e-5: Sketch001's Edge59, an arc at
  (-16, 1536.84) of radius 6.84211, is Sketch015's external geometry
  entry 16. Moved that much, Sketch015's constraint 75, Tangent(32:1,
  29:0), is redundant. The same Invalid follows a save and reopen of the
  first pass's result, so it is in the file, not in memory.
- Headless, a worker's two passes execute what this process's two do
  (341 objects, then 335, Sketch001 in each), from the same Sketch001,
  and end in the same Invalid. The GUI's clean two worker passes are
  still open: what differs is the GUI's two passes, the open's migration
  and the forced one, not how a worker computes.

**Tests.** `testWhatAnExecuteRemovedIsRemovedWhereItIsPutIn`: a Python
feature (`_Dropping`) removes Scratch and makes Retyped again as a
string. It is put in, not made here, and a second edit is put in too.
`testARetainedShapeLetGoIsLetGoWhereItIsPutIn`: a cut whose notch's
floor is referred to, the notch moved off and back. Both were unfit on
the build before the change. The second was unfit on the 2026-11-26
stage as well.

## 85. A worker spells names as the document does (2026-11-28)

An old file counts its string ids until its user accepts the migration
recompute. Accepting switches its table to spelling digests
(`Document::spellNamesByContent()`, docs/StringTableContentIds.md sec
12), in `Gui/Application.cpp` just before `recomputeByWorkers()`. The
worker's copy may have been taken before that, and nothing in the log
says the table switched, so it went on counting. The element maps it
made, and that were put in, were spelt with counted ids where this
process spells digests.

Not what scanner.FCStd's 93 counted-looking names of 2026-11-27 were.
Those are its dimensions' SavedNames, and they are old element names
written by this process during the put-in, not the worker's spelling
(sec 86). On scanner-migrate.FCStd, with this change, the worker's copy
spelt digests after its job.

**Now.** The job's inputs carry `contentIds`, whether this process's
table spells digests. A worker whose copy counts is switched the same
way, `spellNamesByContent()` on the copy, before its recompute. That
marks for a recompute the same objects this process marked, which are
in the job already.

**Test.** `testAWorkerSpellsNamesAsTheDocumentDoes`: a cut saved
counting, reopened, and the worker's copy made to stand by a first job.
Then `spellNamesByContent()`, and a second job put in. The cut's element
map is what this process makes of it itself. Before, the worker's map
had `;:G#7;` where this process's had `;:G#7fd5ff7b;`. It failed on the
2026-11-26 stage too.

## 86. A dimension's saved names are the worker's where it is put in (2026-11-28)

scanner-migrate.FCStd (scanner.FCStd without its addon objects), with
the migration made by a worker: 19 of its dimensions' SavedNames after
the put-in differed from this process's own recompute. Dimension063
held `#184e1;:H8bd,E;:H8be,E;HLR:VH:0`, where the worker's copy and this
process's recompute held `#87bb4e2e;...`. Both tables give `0x184e1` to
the same string, `#184c3;:M;CHF;:H877:7,E`, an element of the old
projection. The worker's `#87bb4e2e` is another string (`0x1ff18`).

A document observer showed the order of writes. The worker's SavedNames
went in, then References2D. Putting in References2D ran
`DrawViewDimension::onChanged()` here, which made SavedGeometry and
SavedNames again from the view (`updateSavedGeometry()`,
`updateSavedNames()`). The view here was still the projection before the
change, since its own result is put in after its dimensions
(`DrawViewPart`, `RecomputeHook::puttingIn()`, installed once the put-in
is over). So the dimension recorded the old element its new reference
number fell on.

**Now.** The handler makes nothing again while a worker's result is put
in, as it already did for an undo (`RecomputeHook::puttingIn()`). What
the worker's execute() saved comes with the references, and what it did
not change is kept.

**Same shape, not changed:** `DrawHatch` and `DrawGeomHatch` make their
SavedNames/SavedGeometry from their view in `onChanged(Source)`, with
the undo exemption only. A put-in of a hatch's Source before its view's
result would record the old projection's faces. What a user would see,
if it bit: a hatch whose face the worker found again under a new number
is saved with the name and geometry of whatever face that number was
before. The next recompute's search by name (`fixByName()`) would move
it to that face, or warn that its name moved. Only a hatch whose Source
the worker re-points is reached: an unchanged Source is not put in. `CenterLine` names are
made in the view's own geometry build, which `DrawViewPart` defers to
after the put-in. Sketcher's `onChanged(Geometry/Constraints)` reacts to
a put-in too, but reads no other object.

**Tests.** `testADimensionsNamesAreTheWorkersWherePutIn`: a dimension on
a projection group's view, saved with its names blank, the sources
swapped so the projection numbers its elements otherwise, and recomputed
by a worker. Its SavedNames are the worker's, which an edit of its
references outside a put-in records from the view as it is now.
`testADimensionsNamesTheWorkerKeptAreKeptWherePutIn`: the same with the
names the file recorded. Before, both had names of another source
(`:H491` against `:H492`), and both failed on the 2026-11-26 stage too.


## 87. The shape generations a worker kept are the only ones where put in (2026-11-28)

The shelf file of the smoke corpus (etazherka_2): after a worker's
migration recompute, Pocket006 held `_BaseShape1` and `_BaseShape2`, the
references on 2, where this process alone makes only `_BaseShape1`.
Traced in both processes from their start (an observer loaded as a user
Mod): the worker writes Pocket006's shape once in its execute() and keeps
one generation, `_BaseShape1`. This process, putting that in, wrote the
shape twice and made `_BaseShape1` and then `_BaseShape2` of its own.
After the job the worker's copy held both as well. Its own pass ended with
one, so the second came by this process's rows, which a worker takes
after a put-in. That is inferred, not traced.

A Part feature holds the references into it over its recompute. The
shape put in is only noted (`_heldShapeChange`), and
`releaseHeldReferences()`, once the recompute is over, re-resolves them
and reconciles the generations, materializing what a missing reference
needs. That runs after the values are in, when `puttingIn()` is false,
and it made generations that also came as values.

**Now.** `RecomputeHook::isPutIn(obj)` says whether the recompute of
`obj` now under way was put in from another process's values (the
supplier's answer for it). `releaseHeldReferences()` and
`onChanged(Shape)` do not reconcile then. The generations and
`_BaseShapeRefs` are the worker's, as values. The references are still
re-resolved here (`updateElementReference()`).

**Test.** `testAGenerationAWorkerKeptIsTheOnlyOneWherePutIn`: a PartDesign
pocket with a sketch attached to its floor, made through-all by a worker.
Pocket006 holds `_BaseShape1` and `_BaseShapeRefs`, the references on 1,
and a recompute here that brings the floor back lets it go as before.
Before, `_BaseShape1` and `_BaseShape2`; the same on the 2026-11-26 stage.

## 88. What else derives while a result is put in, measured (2026-11-28)

The dimension (sec 86) and the shape generations (sec 87) were each a
class's own derivation run by a value being put in, and writing over, or
beside, what the worker had sent. A grep over src/App, src/Mod/Part/App
and TechDraw for handlers of that shape gave four that write outputs or
other objects. Each was measured with a test that makes one change by a
worker, and the same change to a copy of the document recomputed by this
process alone, and compares the values named:
- `GeoFeature::onChanged(Shape)` -> `updateElementReference()`, the
  referrers' links re-resolved: a cut whose notch moves, a link to every
  face (four renumbered, two gone). Equal.
- `SubShapeBinder::onChanged(Support)` -> `update()`: a binder on the
  cut's Face6, which becomes Face11. Support and Shape are equal.
- `FilletBase::onChanged(Edges/Base)` -> `syncEdgeLink()`: a fillet on
  the cut, one edge gone (`?Edge1`). Edges, EdgeLinks and Shape are
  equal.
- `DrawHatch::onChanged(Source)`: not reached. In the scene of the
  dimension test (sec 86) the hatch is re-pointed by neither process: its
  Source stays Face0, with the same SavedNames, also when this process
  recomputes alone. So the put-in case cannot show there.

Why the first three are equal is a reading, not measured: they derive
from the referenced object's own shape, which is already put in when its
referrers are re-resolved. The dimension read another object, a view
whose result was put in after it.

**The rule, for any handler that derives a value while values are set**
(no general put-in flag; the coordinator's decision of 2026-11-28 on
this evidence):
- One that derives from its own object's values is safe while a result is
  put in. It reads what was just put in.
- One that reads ANOTHER object, which may be put in after it, is the
  dimension's case. It derives nothing while `RecomputeHook::puttingIn()`.
- One that makes again what also arrives as a value is the generations'
  case. It skips that while `RecomputeHook::isPutIn(obj)`, and the value
  put in stands.

A new handler is judged by these three. The hatch (`DrawHatch`,
`DrawGeomHatch`) is of the second kind by reading, and untested for the
put-in.

**Tests.** `testAReferenceReResolvedIsTheWorkersWherePutIn`,
`testABindersShapeIsTheWorkersWherePutIn`,
`testAFilletsEdgeLinksAreTheWorkersWherePutIn` and
`testAHatchsFaceIsTheWorkersWherePutIn`, through
`byWorkerAndAlone()`. The first two also claim that the change
re-resolved something, so the comparison is not of two unchanged values.

**The scanner section views (2026-11-29), closed by their cause.** A
worker-made `SectionView004` of `scanner-migrate.FCStd` found 19 faces
where this process found 21. The cause was PartDesign's, not the
worker's: a `PartDesign::Split` writes its solids' shapes in its own
execute(), while the dependency graph ran the other way -- the Split
depended on its solids (its `Solids` link), the solids not on it (their
`Parent` hidden), and execute() purged the solids it had written. Nothing
ordered the Split before what reads its solids, and after an edit that
moved the split nothing read them again, in this process as much as in a
worker. On this file the worker's order put the binder `Reference` before
the `Split`, so it bound `Split_i1` as the worker had restored it. A second
defect was the worker's own: a result put in in place of execute() left
`Split::afterRecompute()` the count of new solids of an earlier execute,
and it purged the solids the put-in had just touched, so that the binder
was not put in (4 of 8 objects supplied). Two things made it visible
rather than merely stale. The restored solid was the same geometry, but
the store's location canonicalization had factored its locations
otherwise (20 entries against 32), and the binder's makETransform over
that chain gave edges 6.26e-13 apart. And the chamfer on the result
amplified that into a BSpline of degree (1,5) for (1,2), a surface 0.81 mm
apart beyond its trim, which the section's face finding sees. Fixed on main
(f6b46a7a0b, from `thundereal/split-dependency`). The solids depend on their Split again
(the direction 8ce366738c had turned for the tree; the tree now finds a
solid through who claims it), the Split touches the solids it writes, and
afterRecompute() clears its count once used. With it the worker's
`SectionView004` is 21 faces, and the chain from `Boolean` to `Fillet007`
is bit-identical between the two processes. Tests: `TestSplit`,
`testABinderOnASplitsSolidIsMadeFromTheSolidTheSplitMade`,
`GuiSplitSolidTreeItem`, `GuiSplitSolidEvents`. Two traps of the hunt:
`distToShape` of a shape against itself gives up to 1e-13, so round-off
is compared by exact curve values; and a Mod's `Init.py` runs in a
namespace that is cleared after it, so an observer installed there keeps
everything on its instance.

## 89. The sockets are made in a folder of their own (2026-11-29)

The pool (sec 2), its standing worker (sec 69) and the service helpers
each listen on a `QLocalServer`, and the names they gave it were bare. On
Unix Qt makes a bare name's socket file in `QDir::tempPath()` -- `$TMPDIR`
-- and a socket's path is held to `sun_path`: 108 bytes on Linux, 104 on
macOS, less one for the end. The longest name, `thundereal-service-<pid>-
<n>-<token>`, is 37 characters with a seven-digit pid, so a temporary
folder past about 69 characters lost all three: every listen failed with
"QLocalServer::listen: Name error". The session went on without workers.
Recomputes, exports and animation frames were done in the process, the
standing worker never came, the mesh service meshed in the process -- and
nothing said so but one warning of the mesh service's, naming neither the
path nor its length. Met under ctest, whose GUI tests ran with a temporary
folder of their own in the build tree (110 characters and more); a user
with a long `TMPDIR` would meet it the same way.

What it is now (`App::LocalSockets`):
- **One folder for the sockets**, chosen once a process and independent of
  `TMPDIR` and of FreeCAD's temporary path, so that neither moving the
  temporary path nor a deep `TMPDIR` lengthens a socket's path:
  - Linux and the BSDs, where `XDG_RUNTIME_DIR` is set: a `thundereal`
    folder in Qt's `RuntimeLocation` (`/run/user/<uid>/thundereal`), which
    is the user's own, in memory, and cleared at logout, so a stale socket
    does not outlive the session;
  - otherwise, on macOS (whose `RuntimeLocation` is a folder under
    `~/Library`, growing with the user's name), and as the fallback when
    the first cannot be had or is too long: `/tmp/thundereal-<uid>`.
  - Either is made 0700 and then **refused unless `lstat()` finds a
    directory, not a symbolic link, owned by this user (the effective
    uid), with no permission for the group or others**. The fallback is a
    name anyone can tell beforehand in a folder anyone can write to, so
    this check is a security property, not tidiness: a folder another user
    made there, a link to one, or one opened to others is not taken, and
    the sockets go nowhere rather than there. Nothing is changed in a
    folder that fails it -- not its mode, not its owner.
  - A folder too long for the longest name (`longestName()`: a ten-digit
    pid, a five-digit helper number) is passed over for the next.
  - Windows: the servers are named pipes, no file and no limit; the names
    stay bare and none of this applies.
- **The names are absolute paths** in that folder. A worker and a helper
  are handed `fullServerName()` in their environment, so nothing on their
  side changed. The names are made, and read back for the sweep, by one
  function each (`fileName()`, `parse()`), so the two cannot drift apart.
- **The sweep moved with them**: at the first call, sockets named as ours
  whose process is gone -- not alive, not this one, a socket and not a
  link, at most 200 names looked at -- are removed from the folder, and for
  a release also from the temporary folder, where builds from before left
  them. It now takes the pool's and the standing worker's sockets too: each
  of those was removed by its own name before a listen, and a crashed
  pool's pid and token never come again, so nothing ever removed one.
- **A listen that fails says so**, once a process for each kind, as a
  warning: the path, its length against the limit, Qt's error. The pool's
  `info()` has `Available`, False when the last start failed for want of
  workers to be had at all -- off in the preferences, no socket, no process
  started -- with the reason in `Reason`; a document's own refusal leaves
  it True. `WorkerPool::signalUnavailable(reason)` is sent then -- and by
  a recompute, an export or an animation's frames that find workers off
  before they make a pool -- and the GUI says it once a session in the
  status bar, one sentence for every reason:
  "Worker processes are not available, so their work is done in this
  process: <reason>". A session silently without workers was the defect;
  the length of a path is only its commonest cause.

**Known and separate:** the GUI's single-instance server
(`GuiApplication.cpp`, "is one already running") still has a bare name,
the executable's, and so lives in `$TMPDIR`. It is short and never too
long; but two instances started with different `TMPDIR`s do not find each
other, and a GUI killed leaves its file. Moving it would change what two
instances do, which nobody asked for; it stays where it is.

Tests: `LocalSocketsTest.*` (C++; the former `ServiceSockets` cases on the
shared names, the pool's and the standing worker's sockets swept, the
folder refused when open to others, a link or another user's, the runtime
folder preferred and the fallback taking over when it is not ours or too
long, a server name an absolute path that fits);
`TestWorkerPool.testWorkersComeUpUnderATemporaryFolderTooLongForASocket`
(a process with a 120-character `TMPDIR`: the pool's worker, the standing
worker and a mesh helper all come up, and none of their sockets is in
it); `testAPoolThatCannotHaveWorkersSaysSoAndWhy`; and
`MeshServiceTest.testAHelpersMeetingSocketGoesOnceItIsMet`, which looks
for the helper's socket in `FreeCAD._socketDirectory()` now.

## 90. A first save does not wait for a reader's guest (2026-12-04)

Found on an Intel Mac (macOS 12, 8 GB), where
`testAFirstSaveEndsTheWorkersReadingTheStore` failed every run: after
`saveAs` the worker that had read the store was still in `info()["Pids"]`.
It was ended, but late. `releaseDirectory()` (sec 45) told the reader to
quit and waited up to 5 s. A worker boots its sandbox guest on a thread of
its own as it starts (secs 66, 67), and one told to quit leaves `serve()`
by joining that thread: it ends when the boot does. The cold boot there is
5.5 to 5.9 s, the read job was done 0.6 s after the start, and the 5 s ran
out. Measured on a made home:

    BootSandbox off: saveAs 0.06 s, the reader gone when it returned
    BootSandbox on:  saveAs 5.04 s, the reader gone 0.11 s after it

The pid itself was harmless -- a quitting worker is given no job, and the
copy was stale -- but the save was not. A first save froze the GUI for
whatever was left of a worker's boot, capped only by the 5 s wait, and
every spawn starts a boot: the pool's first worker, the standing one
started as soon as another is up. Make a feature and save it at once and
the save waits -- up to 1.7 s on the mini, 5 s on the Intel Mac.

Now a reader with no job is killed at once: marked quitting, then
`kill()`, as `stop()` and a document's close end their workers. It holds
nothing to lose -- its store is open for reading only -- and `finished()`
removes its copy and reader from the cache as for any killed worker (sec
48). Quitting keeps it out of every failure count. The kill is SIGKILL on
macOS and Linux and `TerminateProcess` on Windows: no handler runs, so the
worker's crash handler (sec 35) writes nothing and macOS's ReportCrash
reports nothing; the guest's boot thread goes with the process. No job
can reach it between the look and the kill: jobs are given on the pool's
own thread, which is the one in `releaseDirectory()`. A reader making a
job keeps the old path: told to quit, it ends after its job, not waited
for.

Rejected: the worker not joining its boot thread on quit. To leave with
the boot running it would have to skip static destructors and Python's
finalization (`_exit`), or risk a crash at the exit inside the guest's
runtime -- one the crash handler would report for a clean quit -- and the
save would still wait for a quit's round trip.

The other ends of a worker do not wait on a boot: `stop()`, a document's
close and the application's exit kill (each reaped within 2 s); an idle
worker let go of (`IdleSeconds`, `retire()`, the kept one let go) is told
to quit and not waited for, its end seen by `poll()` or the process's
signal, and `QuitSeconds` (30 s) kills one that does not end.

Test: `testAFirstSaveDoesNotWaitForAReadersGuest` (BootSandbox on, with a
sandbox guest installed): `saveAs` right after a read job returns in under
2 s; the reader is gone from `Pids` and, off Windows, from the system; its
cache directories are gone; no crash log was written; Failed, Stalled,
Spoiled and Ended are as before. `testAFirstSaveEndsTheWorkersReadingTheStore`
passes as written. For a Windows box: the same two tests -- the rename
right after `TerminateProcess` of a reader holding `history/log.db` and
`blobs/seg-*` open must succeed, and a trace of `FileInfo::renameFile`
(as dwin's, sec 45) should show it did on the first try, not by the
retries added for outside openers.

## 91. A helper's receive buffer lets a large message's room go (2026-12-06)

Found with macOS allocation stacks, over 20 opens of a big model: under
`receive()` in `Service::run()` one block per helper kept the room of its
largest reply -- 16.0 MB in 7 blocks at the first open, 33.2 MB in 8 at the
twentieth. A message is appended to a `std::string` as it comes and taken
off it by `erase()`, which keeps the capacity, so each buffer held its
largest message's room (and up to twice that, as appends grow it) for as
long as its helper lived. Bounded by message size times helpers, not by
opens, but held idle. The helper's own buffer, which requests come in,
does the same in its process.

Measured on Linux, scanner2.FCStd (686 objects): every one of its 330
shapes with faces meshed by a helper at the view's default deflection
(Deviation 0.5, AngularDeflection 28.5; a temporary size log, not kept):

    replies:  median 52.5 KB, 90th 394 KB, 99th 4.28 MB, largest 11.7 MB
    requests: median 25.8 KB, 90th 532 KB, 99th 7.39 MB, largest 16.5 MB
    held after:  19.4 MB here, 32.7 MB in the helper

Seven of the eight largest replies came from containers meshed as one
compound -- App::Part, App::Link to one, App::LinkGroup -- which a view
does not do; the eighth, a Part::Feature, sent 2.24 MB and got 2.87 MB.

Now `take()` empties a buffer whose room is past `ServiceWorkers::HeldMost`
(1 MiB, above nine replies in ten) once the message is taken and nothing of
a next one is in it, on both sides. A message past it grows the buffer
again as it comes, as the first did; one under it reuses the room. The
330 shapes take 18.3 s either way (two runs each). A sphere meshed at
0.0005 (a 6.45 MB reply) left 7.0 MB held here before, 15 bytes after.

`ServiceWorkers::held()` (and `Held`, `HeldMost` in
`Part.meshServiceInfo()`) is the room the helpers' buffers here hold:
`MeshServiceTest.testALargeReplysRoomIsNotKept` claims it is under
`HeldMost` after a reply of twice that. The helper's side has no door; it
runs the same `take()`.

## 92. A recompute the user asked for ends recomputed (2026-12-08)

Hands-on, the scanner model (686 objects, 224 waiting for a migration
recompute, one section view that cannot be made): the open question
answered Yes handed the recompute to a worker, the job was dropped after
20 s with "the design changed", and 224 objects stayed touched with one
8 s status line as the only sign. With workers off the same answer
recomputed everything in 42 s and showed "Recompute error". The next
edit's recompute, made in this process, then carried the whole leftover
set.

**What wrote.** Not the user. A drawing view's projection ends on its
thread and is taken in here: `DrawViewPart::onHlrFinished` ->
`onFacesFinished`, which (a) recomputes the view's dimensions one by one
with `Document::recomputeFeature` -- `SavedNames`, `SavedGeometryCentres`
-- and (b) writes the view's own derived values directly
(`ProjectedGeometry`, `CutShape`, `DetailShape`, ...), no recompute on the
stack. Neither runs under the document's `Recomputing` status, which was
the pool's only test. Later a PartDesign datum's view fitted its `Length`
and `Width` to the model, with no cause said at all.

**A recompute's own output is no change of the design.** The pool's drop
check, and the check for a result not yet put in, now pass a write whose
object is recomputing (`DocumentObject::isRecomputing()`, which covers
`recomputeFeature`) or that is made under `WriteCause::Recompute`. Route
(b) says so at its source: `TechDraw::startMaking()` runs what takes a
finished making in under that cause. The copy is marked behind, the jobs
stand. Chosen over a mark set by `recomputeFeature` alone, which route (b)
never passes, and over reading the property's Output status, which a
datum's size also carries and which is no claim about who writes; the
write cause is the document's own word for "derived by a recompute" and
no property is named.

When the job's result comes back for such an object it is put in as for
any other: made from the worker's values, which were derived from the
whole recompute's inputs and so are the later result in substance, though
the one made here is later by the clock (made on inputs not yet
recomputed). A view takes its stored result in with the threads of the
other state dropped (sec 39). The put-in is a recompute, so the object is
not left touched.

**A drop that is no edit is handed over again.** A write that does reach
a job is an edit when it is made in an undo or redo, or makes an undo step
and is neither fitted by a view (`ViewFit`) nor bookkeeping. An edit drops
the job with "the design changed", as before: the edit's own recompute
takes what is left, and the status line now says how many objects that is,
for 15 s. Anything else drops it with `WorkerPool::NotAnEdit` ("the
document changed under it, by no edit"), and the recompute is handed over
again once, by itself, the client still seeing it running. Dropped so a
second time it counts as Failed (reason "..., twice"), which the GUI's
clients already answer by recomputing in this process. The datum view
providers now say `ViewFit` for the size they fit, which is how the
scanner's second drop is known for what it is.

**The error box.** The open question's Yes showed "Recompute error" only
on the path in this process. `Gui::recomputeByWorkers(doc, force,
warnErrors)` shows the same box when the result is put in, or when the
recompute falls back to this process, and an object is left in error.

**Two faults of the pool this showed.**

- A write in no row of the log (NoModify, a fitted size) made the copy
  stale, but the next copy reused the last version when the log had no row
  since (`unchangedVersion()`): the worker recomputed without the write. A
  copy taken after such a write is now a new version.
- A worker told to move on while it still opened its first copy had that
  copy deleted under it (only the copy it holds and the last it was told
  of were kept): it answered that it cannot open the document, and the
  pool stopped for the document. A copy now stays until every worker told
  to open it has answered.

**The worker opening its copy again after each drop** is the move of an
idle worker to the newer version (sec 57, 75), and the recompute lines it
logs then are the drawing views made as the copy is restored, not a job:
wanted work, and less of it with fewer drops. Not changed.

Measured on dwin (IT-monitored: a lead only), the scanner copy, open and
Yes: with workers off 47 s to the end, 4 objects in error (SectionView003,
Dimension008, Dimension012, Dimension120), the box shown. By a worker,
before: dropped, 224 touched, 1 in error, no box. After: dropped once by
the datum's fitted size, handed over again, put in; the same 4 in error,
the box shown, touched only those 4 and what depends on them (Page004,
Page005, Group); 160 s from the answer -- setup of the worker's copy 25 s,
waiting 24 s, the job 58 s, the put-in 44 s. The time is the worker
path's on this model, not this section's subject.

Tests: `TestWorkerPool.TestWorkerRecompute` --
`testAnObjectsOwnRecomputeOutputDoesNotDropTheJob`,
`testADropThatIsNoEditIsHandedOverAgain`, `testADropThatIsNoEditTwiceFails`,
`testAnEditDropsItForTheEditsOwnRecompute`; and
`tests/gui/migration-recompute-by-worker-ends.py`, a small migrating
document with a failing object opened four times with the question
answered Yes (in process, by a worker, with an object recomputed alone
under the job, with a kept value written under it), each ending as the
first does, error box included.

## 93. A class this process could not make is not handed to a worker (2026-12-08)

The scanner copy opened without its addons, the migration answered Yes:
47.9 s with workers off, 179.5 s with them on, of which the worker's part
ended unfit -- "Lens001 (OpticalObject.LensWorker) cannot be restored in a
worker: No module named 'OpticalObject'" (sec 72) -- and the recompute was
then made here from the start. This process had failed the same import when
it opened the document; the worker's copy, saved from this process, tries
it again and cannot do otherwise.

**The rule.** `WorkerRecompute::start()` looks, before a worker is started
or a copy saved, for a Python object of the document whose class this
process could not make because its import failed
(`PropertyPythonObject::restoreError()`, the error kept with what the file
said of it). With one, the recompute is refused -- so made here by whoever
asked, as any refusal is -- with the reason said as a worker says it,
"Unmade#Gone (module.Kept) cannot be made in this process, nor in a worker:
No module named 'module'". The reason goes to the report view once per
document and reason, not at each recompute; `recomputeInfo()["Reason"]`
has it each time.

**Not counted:** a class the module rule refused (`Base::Type::moduleAllowed`,
a module outside every Mod root): nothing was tried here, and a worker,
whose module search is its own, refuses or fails it by its own path; that
stays the worker's to answer (sec 72). A class made here and failed only in
a worker (an addon whose import needs the GUI) is the worker's to answer as
before.

**Amended 2026-12-10 (report 294): handed over all the same.** The refusal
sent every recompute of such a document here, where the object is made no
better: here and in a worker alike it is made by its base class, its own
code gone. The scanner without its addons made all of its migration
recompute in this process for one lens. Now:

- the pool lists, with the setup it sends a worker for a copy, the
  objects this process could not make (`"unmadeHere"`, beside `"proxies"`);
- a worker whose copy's restore fails for one of those carries on: the
  same failure as here, the same result. The copy is unfit (sec 72) only
  for a class that fails in the worker alone -- an addon whose import
  needs the GUI;
- `WorkerRecompute::start()` no longer refuses. It says once per document
  and set of classes, as a warning, "<doc>: <obj> (<module.Class>): its
  class is missing (<error>); it is made by its base class";
- and, apart from that, any recompute made in this process although
  workers are on is said once per document and reason (a warning) by the
  GUI's hand-over, and the last of them is on the tooltip of the status
  bar's worker button (sec 106). Passing reasons -- nothing to recompute,
  the document busy, a recompute with the workers already -- are not said.

No setting was added.

Tests: `TestWorkerPool.TestWorkerRecompute.testAClassThisProcessCannotMakeIsHandedOverAllTheSame`
(a document saved with a Python object, reopened with its module gone: the
recompute goes to a worker and is put in, not unfit, and gives the state
the same edit gives made here), `testAClassAWorkerCannotRestoreMakesTheRecomputeUnfit`
(sec 72 unchanged) and `testAClassMadeHereIsHandedOver`.

## 94. A group's mirror of its children's visibility is not an edit (2026-12-08)

The scanner copy opened with its addons, workers on: the first hand-over of
the migration recompute was dropped, and the pool's log named a writer it
took for an edit -- "Group.HiddenChildren written, an edit (effects 31,
causes 0)". `HiddenChildren` is the group's own record of which children
are hidden (`GroupExtension`, a dynamic property under
Group/KeepHiddenChildren). The group rebuilds it whenever a child's
`Visibility` is written, and wrote it every time, changed or not. It came
straight after "Page009.Visibility written, no edit (effects 22, causes
0)": the GUI showing a page as it opened. A `Visibility` write opens no
undo step; the map written from it did, as any plain property, and that
made it an edit.

**Now** the map is written only where it differs, and that one write is
made with the property's `NoModify` status held: no undo step, no modified
document, as quiet as the `Visibility` it mirrors. On the scanner the line
reads "Group.HiddenChildren written, no edit (effects 22, causes 0)".

**Not changed here:** that a `Visibility` write which is no edit still
reaches the jobs (the pool hands a job dropped so over again, sec 92), and
the datum plane's fitted size, which dropped the first hand-over before
this write came ("DatumPlane.Length written, no edit (effects 31, causes
1)"): both are what a no-edit write may reach, worked on separately.

Test: `Document.DocumentGroupCases.testHiddenChildrenFollowsVisibilityQuietly`
-- a child set to the visibility it has writes nothing; hidden and shown
again, the map follows, written once each time, in no undo step.

## 95. A datum fitted by its view is no change of a worker's job (2026-12-08)

The scanner copy with both addons, workers on, the migration answered Yes:
the first job was dropped about 2 s after the hand-over -- "scanner:
DatumPlane.Length written, no edit (effects 31, causes 1)", then
`DatumPlane.Width` -- and handed over again, a whole Setup (about 7 s on
dell, 16 on dwin) paid twice. `DatumPlane` is a `PartDesign::Plane` in
Automatic resize mode: its view fits `Length` and `Width` to the model
(`ViewProviderDatumPlane::setExtents`, under `WriteCause::ViewFit`).

Those are outputs (`Prop_Output`) of the document object, not view state,
so the effects table counts the write as an edit (`writeEffectsOf`, pinned
by `WriteEffects.aViewFittedToTheModelIsNoEdit`: "what the fit writes on an
object is an edit like any other") -- and that stays. What was wrong is
what the write was taken to reach: `writeReaches()` gave the plane and
every object depending on it, so a job recomputing anything attached to it
was dropped. No shape depends on them: the plane's shape is an infinite
face placed by `Placement` (`Plane::makeShape`), its execute the
attacher's, and a sketch on it reads its placement.

**The rule.** An output property written under `WriteCause::ViewFit`
reaches only what reads it, as a change of what the view shows does
(sec 17): an object with an expression naming it, a Python feature
depending on the object (or the object itself, if it is one -- its code may
read anything), and whatever depends on those. Nothing reads it: the job
stands, the copy is behind and moves later. A property that is no output
-- one the object's own execute may read -- reaches as before. The put-in
writes only what the worker's recompute changed, so the fitted value is the
one left.

Tests: `TestWorkerPool.TestWorkerRecompute.testAViewFitOfAnOutputNothingReadsKeepsTheJob`
(an output of an `App::FeatureTest` fitted under the job: not dropped, put
in, the fitted value kept; fails without the rule, `Cancelled` 1),
`testAViewFitOfAnOutputAnExpressionReadsDropsTheJob` (an expression names
it: dropped as no edit, handed over again, the reader's value the fitted
one) and `testAFitOfAPropertyThatIsNoOutputStillReaches`.
`FreeCAD._writeFitted(obj, name, value)` writes as a fitting view does,
for such tests.

## 96. A page shown in a group of pages is no change of a worker's job (2026-12-08)

The same open on dwin, after the datum's two writes (sec 95): `Page009.Visibility` and
`Group.HiddenChildren` written while the job ran. The page's own write
reaches nothing -- a C++ `DrawPage` in a plain group, no reader (sec 17).
The group's is the relay: a group keeping no shape of its own was taken to
read every child's showing, since the shape gather
(`Part::Feature::getTopoShape`) leaves its hidden children out, and from
the group everything depending on it was reached -- the job among them.

But the gather takes nothing from a child that gives no shape. **The
rule:** the relay makes the group a reader only where a child could give
the gather a shape -- one with a geometry of its own
(`GeoFeature::getPropertyOfGeometry`), a link or a Python feature (either
may give one), or a group holding such, nested groups walked. A group of
drawing pages, spreadsheets or plain objects reads none of their showing;
a group holding a shape reads as before. It is decided on what the group
holds, not on the child whose showing changed, which the relay does not
name: a group holding pages and a part still reads a page's showing --
wider than needed, never narrower.

`HiddenChildren` being written at all when its map does not change is
sec 94's, in `GroupExtension`.

Tests: `TestWorkerPool.TestWorkerRecompute.testAChildThatGivesNoShapeShownInAGroupKeepsTheJob`
(an `App::FeatureTest` in a plain group read by a link, hidden under the
job: not dropped) and `testAChildWithAShapeHiddenInAGroupDropsTheJob` (a
`Part::Box` there: dropped, as before -- as no edit, handed over again, the
group's mirror being written quietly since sec 94).

## 98. Only a module that is not there is refused before the hand-over (2026-12-08)

Sec 93 refused a recompute for any Python object whose class this process
could not make, on the ground that the worker's copy fails the same import.
That holds for a module that is not there at all, and not for an import
that fails for want of what the process is: a console program driving the
worker route on the scanner copy, with the user's addons linked in, was
refused with "scanner#Lens001 (OpticalObject.LensWorker) cannot be made in
this process, nor in a worker: module 'FreeCADGui' has no attribute
'addCommand'". OpticalObject calls FreeCADGui at import. A console has no
GUI; a worker has `freecad.worker_gui`, the stand-in made for this addon
(sec 72), and makes the class. The GUI was never hit (the import succeeds
there), but a console or serving process with such an addon was made to
recompute everything itself.

**Now** the restore keeps the error only where the import raised
`ModuleNotFoundError` -- the class's module, or one it imports, is not
there, and a worker with the same modules fails it alike -- and not where
the missing module is one a worker stands in for (`FreeCADGui` and below
it). Every other failure is handed over, and the worker answers for itself
(sec 72: put in, or unfit and made here). The console run above is handed
over and put in.

Tests: `TestWorkerPool.TestWorkerRecompute` --
`testAClassThisProcessCannotMakeIsNotHandedOver` (a module not there:
refused, as before), `testAClassWhoseImportRaisesHereIsHandedOver` (the
module is there and its import raises), and
`testAClassMissingOnlyWhatAWorkerStandsInForIsHandedOver` (the import
misses FreeCADGui alone). The modules of the last two lie under the user's
Mod folder, so that the module rule lets their import be tried.

## 99. A put-in asks a view's dimensions as the view does (2026-12-08)

The scanner copy with its addons, the migration recompute: in process,
made inline, it ends with SectionView003, Page004 and Group touched, and
SectionView003 and Dimension005 in error. By a worker, put in here, it
ended with Dimension005 touched as well. The section fails its making;
its dimension, asked by the view after the failure, is in error and not
marked -- the view asks its dimensions under the NoTouch status on every
path (`makingFailed`, `postHlrTasks`). In the worker it was asked so. The
put-in, re-making what a supplied object's execute() recomputed there
(sec 46), asked it "as the view asks it" with `enforceRecompute()` and
`recomputeFeature()`, but without that status: the dimension, clean
before, was marked, its recompute failed, and the mark stayed. A trace of
every touch named it: "Dimension005 touch, no NoTouch, in SectionView003's
turn of the put-in".

**Now** the put-in holds NoTouch on each such object around the two calls,
as the view does. An object touched before keeps its mark; none is added.
The scanner's worker route ends as the inline one: touched SectionView003,
Page004, Group; in error SectionView003, Dimension005.

Test: `tests/gui/migration-recompute-by-worker-ends.py` gains a drawing:
a migrating document whose section fails its first making after the open,
a dimension on it, the page in a group. Opened in process with the views
made inline (TechDraw's MakeInline, the reference) and by a worker with
the GUI's own making: the touched set and the objects in error are the
same.
And the same drawing opened with no question asked, its dimension in error
and not marked, then only the box changed: the section fails again in the
recompute and asks its dimension. Without the status held, the worker
route ended with the dimension touched (Dim, Page, Section against the
inline Page, Section), and so did the first case; with it, both are the
inline ones.

## 100. A free running helper takes a call before a stopped one starts (2026-12-08)

The scanner copy with its addons, by a worker: the put-in took 40.4 s, all
of it in the views' meshing, one shape at a time on the GUI thread. The
mesh helpers' own counts (`Part.meshServiceInfo()`) said where: 114 calls,
40.1 s, of which 37.3 s starting helpers and 2.5 s meshing. While the
worker had the job, the GUI sat idle and 27 helpers past those kept
(`ServiceWorkersKept`, 2) ended idle (`ServiceIdleSeconds`, 30); the put-in
then started 22 new ones, about 1.7 s each on that box.

Two helpers were still running and free through all of it. Every call was
put on one queue and woke every helper thread, and the first awake took it
-- most often one whose helper had ended, which started a new one. So any
burst of calls one at a time after an idle spell longer than 30 s paid a
start for most calls: a worker's put-in, or the user's first edit after a
pause.

**Now** a thread whose helper is not running takes a call only when no
running helper is free. A free one takes it with no start; with all of
them busy, a stopped one starts at once, as before, so a burst side by side
starts helpers as it did. When a thread takes a call and calls are left,
the others look again. A helper ending idle is counted out of the running
ones -- and as ended idle -- before its process is ended, so no call waits
for one that is going. And a helper that died while idle (killed, or
crashed between calls) is started again for the call its thread takes,
rather than sent it: its socket could still read as connected, and the
call would have been taken for one that killed it and left unmeshed.

`Part.meshShape` gives up Python's lock while it meshes or waits, so calls
from threads of their own run side by side, as a load's do.

Measured, the scanner by a worker, both addons, dwin: the put-in's Apply
40.4 s -> 2.5 s, helpers started during it 22 -> 0, Yes to the end 133.9 s
-> 98.3 s. The open's pre-mesh burst in process: 28 helpers started before
and after, its calls 160 s against 150 s summed over parallel calls (the
same within noise).

Tests: `MeshServiceTest` -- `testCallsOneAtATimeAfterAnIdleSpellStartNoHelper`,
`testCallsSideBySideStillStartHelpers`, `testACallIsMetWhenTheFreeHelperDiedIdle`,
`testCallsAsHelpersEndIdleAreAllMet`; and `testAHelperPastThoseKeptEndsOnceIdle`
still holds (a helper past those kept ends once idle).

## 101. A view's late warnings come back with a worker's values (2026-12-09)

On the reporter's file, opened and answered Yes with workers on, the
section in error (its plane outside the part) showed its error and nothing
beside it; made in this process it also shows "The section origin is
outside the part, so the section may cut nothing or not where it is meant
to" in its tool tip. The worker said it -- the report has it, relayed and
tagged with the view -- but a TechDraw view's late warnings
(`DrawView::m_lateWarnings`) are a member, not a property, and the result
carried only the values its execute() wrote and its error.

`DocumentObject::resultNotes()` is what a recompute said of an object's
result beside its properties and its error, empty by default;
`putInResultNotes()` takes them back where its values are put in. The
worker's recorder notes them when the object's recompute is over
(`executed()`), the result sends them after the error (`FCWRCP04`), and
`DocumentObject::recompute()` gives them to the object after `make()` put
its values in, before the class's own work after the put-in. A TechDraw
view answers its late warnings, and takes each line back through
`DrawView::noteLateWarning`, which `reportLateWarning` goes through too:
one line for a warning said twice -- the view's install here may say the
same (the formats placed by number, sec 4 of docs/TechDrawErrors.md).
They are not said again here: the report has the worker's. A dimension's are carried the same way, its view
recomputing it in the worker (sec 46).

**Said once (2026-12-10).** Noted once, but said twice: the install went
through `reportLateWarning`, which prints before it notes, so the report
had the worker's line ("worker 0: Section: 4 line format(s) ... placed by
their numbers alone") and then this process's. Seen on the scanner copy
when the plane moved after a first recompute by a worker: the worker
keeps the document open, its section had failed there too, so its first
drawing was unchecked as well, and both sides said it. The view now keeps
the lines put in (`m_notesPutIn`, cleared at each recompute and once
`DrawViewPart::recompute()` has installed the projection), and
`reportLateWarning` notes such a line without printing it. Test:
`tests/gui/td-formats-placed-by-number.py`, its worker step -- recomputed
by a worker as opened, then the plane put back -- had two lines in the
report, now one.

The format is a worker's of the same build only. A result whose magic is
of the family but another version -- a worker of another build, an older
one left running or a mixed install -- is refused before anything of it is
read, never misread as this one: the recompute counts it Failed with
"a worker's recompute not put in: made by a worker of another build: its
result is FCWRCP03, this build reads FCWRCP04", nothing is put in, the
worker's copy is let go (sec 77), and what was edited stays touched for
the client to recompute here, as after any result not put in. Anything
else is "not a worker's recompute", as before.

Tests: `testAViewsLateWarningsComeBackWithIt` -- a section whose plane cuts
the box but whose origin is outside it: valid, warned, and the same
warning after a worker made it as after this process does; the plane put
behind the box, in error with the warning beside it, the same status and
warning as made here; the origin put in the part, nothing said.
`testAResultOfAnotherBuildIsRefused` -- a result read as the format before
(Workers/PutInFault "<older format>", a test's): Failed with that line,
nothing put in, the edited object touched, then made here.

## 102. A making run inline pumps no worker scope (2026-12-09)

What was there. `TechDraw::startMaking` (sec 39) runs a view's `work`
under a `ParameterWorkerScope("TechDraw")`: a parameter read there is a
read from a worker thread, said once per key and, where
`FC_PARAM_WORKER_STRICT` names the scope (the GUI test rig names
TechDraw), refused. With `MakeInline` the work runs on the GUI thread, and
the scope is a thread-local -- so it stayed in force through whatever the
work let the event loop run. The work does: its progress bar
(`Gui::SequencerBar`) pumps events in `pumpEvents()` and in
`checkAbort()`, and the paints and timers dispatched there read
preferences (`/BaseApp/Preferences/MainWindow`, among others) as the GUI
thread. Each read was charged to the making; under the rig each was
refused -- "CAUGHT ... parameter read on a worker thread ... (TechDraw)" --
and the paint it was in abandoned with its painter open, which Qt said
after as "QBackingStore::endPaint() called with active painter". The
threaded route never had it: there the scope is on a pool thread, and the
loop runs elsewhere.

Built. `ParameterWorkerScope::Paused` (`Base/Parameter.h`): no scope on
this thread while it lives, the one before put back when it ends, by a
throw as well. `SequencerBar` holds one around each of its two
`processEvents()` calls. What the loop runs is not the scope's work; the
work's own reads, before and after the pump, are charged and refused as
before.

Tests. `tests/src/Base/ParameterWorkerScope.cpp` (4, through
`ParameterWorkerScope::seen()`): a read while paused is charged to no
scope; a pause inside nested scopes gives back the inner one; a throw
inside the pause gives back the scope; a pause with no scope leaves none.
`td-inline-making-pumps-no-scope.py` (GUI, 6 claims): a plate with four
hundred holes, two views and a section on a page shown, a timer asking
every window to repaint every 20 ms; the drawing remade inline, then
threaded. Its first claim is its precondition: paints ran while a view
was in its recompute -- counted by an application event filter -- so the
progress bar did pump; on a box where the making ends before the first
pump (the macOS leg's first version of the test passed on main there)
it fails as "nothing proven". The test reads no parameter itself: a read
refused in a Python slot unwinds a C++ exception through the interpreter
(`ParameterGrpPy` does not convert it) and crashed main instead of
failing it. On main (dell) the inline remake ran 519 and 693 paints
inside the making and left 95 and 128 such report lines, the threaded
remake after it 4 and 5 (the abandoned paints' endPaint); with the change
about 657 paints inside the making and no line in either route, the same
edges (1279, 1301, 124) inline and threaded.

## 103. The Refresh button is grey when it cannot recompute (2026-12-09)

Std_Refresh was refused while its document was still loading -- by name,
in `Command::invoke`, on the App active document's `LiveImport` -- yet its
button stayed lit: `isActive()` asked only "an active document, something
in it touched". A press right after an open, or one a script made 0.2 s
after `openDocument` (GuiTdPositionalNamesRenumbering, 2 runs of 4), did
nothing but say "still loading". And the button's state followed only the
main window's 150 ms timer, which runs when something asks for it and
skips its pass while a document restores: grey after the load ended until
something unrelated asked, lit for a moment after a load began.

Now one question decides both, `Gui::refreshBlock(doc)`
(`Gui/RefreshState.{h,cpp}`), of the document the command recomputes --
the Gui active one's, as `activated()` and `isActive()` always took; the
name-list gate read the App active document, which can be another (below).
`isActive()` is `refreshAble()`: nothing blocks and `mustExecute()`.
`Command::invoke` asks the command's new `refusedNow()`, which for
Std_Refresh is the same `refreshBlock()`, so the button is grey exactly
when a press would be refused; the status bar line and the report view's
"Std_Refresh was not run: ..." stay, the backstop for `runCommand()`.
Std_Refresh is out of the name list; the other commands there are not
changed. What blocks it:

- no active document;
- loading: `Restoring`, `LiveImport` for a load (`LiveLoad`), the
  view-provider drain -- the claim of `Application::refreshLiveLoad`,
  which covers the visual drain too;
- importing: `LiveImport` set by `Gui.setLiveImport`;
- recomputing: the `Recomputing` bit, a recompute here that pumps events
  (a second is "Recursive calling of recompute" and does nothing);
- an undo, a redo or a replay running (`isPerformingTransaction()`):
  `Document::recompute()` returns at once;
- a partial document (`PartialDoc`): recompute asks for a reload;
- a pinned version (`FrozenVersion`): kept as it was saved.

Not a block: nothing touched (grey, a press silent, as before), and a
recompute running in a worker -- a press here waits for it and takes its
result (sec 19), so it can recompute.

The state follows the transitions, not the timer: `Gui::syncRefresh()`
tests the action again at once, on the GUI thread, on each of them --
`refreshLiveLoad()` (every start and end of a load, the drains' too, and
`setBuildingVisuals()` through it); `Gui.setLiveImport` on and off;
`signalBeforeRecomputeDocument`; the new `App::Document::
signalRecomputeEnded`, said on every way out of `recompute()` after the
`Recomputing` bit is off and a held commit made (`signalRecomputed` still
finds the bit set); `signalUndo`, `signalRedo`, `signalAbortTransaction`,
asked again from the event loop when still inside an applying transaction;
a Gui active document set, by `setActiveDocument()` (a view activated,
which says no `signalActiveDocument`) and by `signalActiveDocument`; a
document deleted; an object changed or touched (lit when grey only for
want of a touch and that object must be recomputed -- asked of the object,
not of the document; grey when lit and a block is now seen, the first
change of an undo; an object of another document too, where the active
one links there by `PropertyXLink`, since its recompute reaches it) and
untouched outside a recompute. Signals of another
document than the active one are left. Menu, toolbar and shortcut are the
one action, so all three follow it.

A worker process emits `signalRecomputeEnded` as any recompute does and
nothing there listens: `watchRefresh()` is connected only where the GUI
is up (`Gui::Application`, `GUIenabled`).

The App and Gui active documents are kept in step both ways: every App
document has a Gui one (`slotNewDocument`), `App.setActiveDocument()`
moves the Gui one (`slotActiveDocument`), and a view activated moves the
App one (`setActiveDocument()` runs `App.setActiveDocument`). They differ
only inside that function, between the two assignments, and where its
`App.setActiveDocument` call fails (a warning, the App one left). No case
a user reaches by clicking was found. Where they would differ, the gate
judged Std_Refresh by the App one's load while the command recomputed the
Gui one -- a ready document's press refused because another was loading,
or a loading one's let through to be stopped by `UserEditGuard`; now both
are of the Gui active document.

Tests: GuiRefreshGreyWhenBlocked (`tests/gui/refresh-grey-when-blocked.py`).

### 103.1 After a revert: the question asked, the grey Refresh says why (2026-12-09)

Reports 287 and 289, the user on the staged copy: after File > Revert of an
old file the migration question did not come though many objects were
marked; Refresh then did nothing -- objects still touched, a drawing's view
not drawn.

Measured on scanner.FCStd (the staged binary, a made home, one program run
per variant):

| what | rounds | result |
|---|---|---|
| close (Discard) + open again | 22 | question 22/22, put back 22/22 |
| revert (Std_Revert) | 22 | question 1/22 -- only the open; never after a revert |
| revert, then Std_Refresh 3 s later | 19 | nothing made 19/19: 225 touched, 224 marked |

Two causes. **289**: `Document::restore()` reads the file in place and
never emitted `signalFinishOpenDocument`, the only place the question is
asked (`Gui/Application.cpp`). **287**: after a restore the view providers
are restored again by the drain, which sets `Restoring` on the document
while it runs; Std_Refresh is grey for it (`RefreshBlock::Loading`, sec
103) -- 14 s after an open, 22 s after a revert on dwin, longer on a slower
box -- and a grey action takes no click and no shortcut: nothing at all was
said. It is lit again at the drain's end (`refreshLiveLoad()` ->
`syncRefresh()`); a press after that is made. The pool plays no part: a
restore emits `signalDeleteDocument` and `signalNewDocument` for the same
document, which ends its pool and `WorkerRecompute`'s state.

Now:
- `App::Application::restoreDocument(Document&)` brackets an in-place read
  as `openDocuments()` brackets a file: `signalStartOpenDocument`,
  `isRestoring()` while it reads, `signalFinishOpenDocument` at its end,
  also when it throws. `Document.restore()` (Std_Revert) and
  `Document.load()` go through it. Inside an open it only reads; the open's
  end is said once. The three receivers of the end of an open reach a
  reverted document as an opened one: the migration question (289); the
  library paths report (`LibraryPathsGui`, which queued the name on
  `signalFinishRestoreDocument` and reported it at the next, unrelated,
  open); the assembly migration (`AssemblyMigrate.convertDocument`, same:
  a reverted file's old assemblies were converted only at a later open).
  The question comes when the restore ends, as for an open: the drain waits
  for its answer (`isLoadHeld()`), and its Yes goes to the workers without
  the Refresh gate.
- Grey, Std_Refresh's tool tip and status tip say why
  (`showRefreshBlock()`, from its `isActive()`, which every pass that greys
  or lights it calls): "The document is still loading, please wait..."
  and the other blocks' texts above its own tip; its own tip back when lit.
- `View/TestDrainHoldMS` (a test's): the drain after a load starts that
  much later (at most 30 s), so a test sees the document loading on any
  box.

Not done (an option put to the user): a press during a load remembered and
made when the load ends -- the button would have to stay lit, which undoes
sec 103's grey for loads.

Tests: GuiRevertAsksMigration (`tests/gui/revert-asks-migration.py`): a
file wanting the migration, made there; open -> asked, Yes, nothing left
marked; Std_Revert -> asked again, Yes, nothing marked; Std_Revert, No ->
marked, Refresh grey with "loading" in its tool tip while the drain is held,
lit again with only the event loop running, its own tip back, then made.
`DocumentTest.aDocumentReadAgainInPlaceEndsAsAnOpen`: a read in place starts
and ends an open once; nested inside an open, the open's end only.

## 104. A recompute made by workers shows its progress (2026-12-09)

What was there. A recompute run here has a progress bar: `Document::recompute`
starts a `SequencerLauncher("Recompute...")`, the status bar's bar counts its
objects and its hover display (`ProgressDetailPopup`) shows a row for each
sequence running, nested ones indented under theirs. One handed to workers
had nothing: no sequence runs here until the put-in, and the only sign was
"X: recomputing in a worker process" in the status bar, gone at the next
message. On the reporter's model on a monitored laptop the wait before
anything moved was half a minute (a worker started, its copy opened: 32 s,
25 of them the open), the job a minute more, the GUI responsive all the
while -- and nothing said what it was doing (the user, 2026-12-09: "the high
latency and yet responsiveness of the GUI confuses user about what state the
program is in").

How it is fed. No sequencer is started for the workers, and nothing runs the
event loop for them: a launcher at the top on the GUI thread goes through
`SequencerBar::setValue`, which pumps events, and landings 61-66 made the
pumps that exist safe, not more of them. Instead the bar has progress sources
(`Gui::ProgressSources`): a function, read at each tick of the bar's own 200
ms poll (`ProgressBar::aggregatePoll`) and when its hover display opens, that
gives rows like a snapshot's -- roots and their rows under them. They are
merged into `SequencerManager::snapshot()` by its own rule: while a blocking
sequence runs (the put-in's recompute, one redone here after a worker could
not make it), only blocking roots count on the bar; the sources' rows stay in
the hover display beneath. The bar shows for a source by the poll's rule (2 s
after it started), and goes the moment the last source is removed when no
sequence engaged it.

What is read. `WorkerPool::progress()` says where each worker is -- starting,
opening its copy, making a job (its tag, the object in hand from `at`, its
count), idle -- and each job still waiting for one, with the seconds in that
stage. `WorkerRecompute::progress(doc)` takes the document's jobs from it,
and while one waits the workers starting or opening (what it waits on), with
whether its results came and whether they are being put in. The count is the
worker's own: a worker reports to a `ProgressRelay`, the console sequencer it
had before with one thing added -- what its outermost sequence on its main
thread counts is sent to the pool as `progress {job, done, of}`. For a job
that is the worker's "Recompute..." over its topologically sorted objects:
the same count the bar shows for a recompute here. For the open (job 0 in
the message, shown as "a worker opening its copy") it is the copy's restore,
then the reading of its shapes (the reporter's open is 25 of the 32 s before
a job runs). The outermost, not the top: a shape read starts an indicator of
its own (Part's `ProgressIndicator`, 100 steps) that takes the top beside a
sequence that keeps the input, and the first build said those -- "0 of 100"
for the whole of the reporter's open. The top's steps are what call the
relay; the count it sends is the outer one's as `SequencerManager` has it,
when it changed, at most once every 200 ms -- and only the document's own:
"Restoring document...", "Importing project files...", "Loading
shapes...", "Recompute...". Another left the outermost is no count of what
the user waits on -- an OCCT indicator of a shape read, 100 steps, named by
its scope, sat at 0 of 100 for the last 8 s of the reporter's open -- and is
said as nothing counted: busy, with the seconds. Measured there (dev build,
the user's addons): the open counted 0, 933, 1016 of 1372 (686 objects, the
restore's two passes), then 30 of 269 files, then the shapes' reading. It is sent from the worker's main
thread only (a sequence on another thread that comes to the top is not said:
the socket is that thread's), and only while a job is made or the copy
opened. `at` is unchanged -- what a worker's death is put down to (sec
34) -- and a pool that gets no `progress` shows the stage busy with its
seconds, never a number it does not have. An older pool drops the message
kind (`handle()` passes over a type it does not know); the result's format
(`FCWRCP04`) is untouched.

What it shows (`Gui/WorkerRecomputeGui.cpp`). A row for each document, named
by its label: "waiting for a worker", "starting a worker" -- busy, with the
seconds -- "a worker opening its copy", counting its open, then
"recomputing in N worker(s)",
counting the sum of the workers' counts; "reading the result", "putting the
result in", and after a put-in, "drawing views, N left" while a drawing's
views are still being made on their threads (`Document::getLateWork`).
Under it a row for each worker -- "worker 2: Pad003 -- 31 s" with its own
count, its object by label -- at most eight; past that one row sums the rest.
A worker's row goes when its job is over. A document is shown from its
hand-over until it is not running and its late work is over, and then
removed before what the end says is said: the status message of the end
(recomputed by a worker, dropped, recomputing here) comes after the bar has
gone. A document closed is removed at once.

Esc (the user, 2026-12-09: "esc will prompt a dialog asking user to confirm
abort. so yes, it shall cancel the recompute regardless where it is done").
While a document is shown, an application event filter takes Esc and asks
the progress bar's own question -- "Aborting", "Do you really want to abort
the operation?" (`ProgressBar::canAbort`'s words), No the default. It is
opened, not executed: the question runs no event loop of its own, the
workers and the bar go on while it is asked, and a result that comes
meanwhile is put in. Yes cancels what is still with the workers
(`WorkerRecompute::cancel`, "stopped by the user"), every document shown; one
being put in is left to its put-in, whose own Esc stops it as before (sec 77,
`putin-stopped-by-worker`). The end is a cancelled recompute's as an edit
leaves it: what was touched stays touched, Cancelled counted, "dropped
(stopped by the user)" said, no error box. No, or Esc in the question, leaves
everything as if the key had not been pressed. A question still open when
the recompute is over closes itself: nothing is left to abort.

The key is taken only when nothing else wants it: no mouse button held (a
drag's Esc is the drag's -- `Gui::DragAbort`, coming, takes Esc while a drag
is registered and goes first; with a button held this filter never acts,
whoever has the drag), no modal or popup window, no document in edit (a
sketch's Esc leaves the sketch), no task dialog, no field being typed in (a
line edit, a spin box, a text edit -- the Python console --, a combo box),
no blocking sequence running (the put-in's own Esc), and something there to
cancel.

Cost. Nothing per object on the wire that was not there (`at` is sent per
object already); a `progress` message only when the count changed, five a
second at most; no file written; the GUI reads in-memory state at the poll's rate.

Tests: `tests/gui/worker-progress-bar.py` -- forty chained Python features of
0.25 s each (`TestWorkerPool._Counted`) recomputed by Std_Refresh, the
worker's first ready delayed 3 s; the script drives itself from timers and
never runs the event loop. The bar shows within 3 s of the hand-over, busy
with "starting a worker -- 2 s" while nothing is counted; it counts the
worker's open, 80 of 80 (forty objects, the restore's two passes), while the
first ready is held back; it counts 40 while the job runs, never going back,
to 39 or 40 of 40 at the last sample; its hover
display has the document's row and "worker 0: Step003", then "Step011" two
seconds later; no gap over 0.5 s between a 50 ms timer's ticks (0.08 s); the
bar gone 0.2 s after the end, the result put in. The bar is set at its
200 ms poll and the script samples every 100 ms: each sample is judged by
the poll that set the bar, which the status text names. Two documents at once: a
row each, the bar's range 52, their sum. One dropped by an edit: the bar
goes with it. `tests/gui/worker-progress-esc.py` -- the same chain: Esc
asks "Do you really want to abort the operation?" titled "Aborting", No the
default; Yes cancels it (cancelled, "stopped by the user", the chain left
touched, no error box, the bar gone); No, and Esc in the question, let it go
on and be put in; unanswered, it is put in and the question closes itself;
a sketch in edit in another document keeps its Esc (no question, not
cancelled); two documents with the workers, Yes cancels both and the bar
goes for both. On the build before the filter no question is asked and its
claims fail. For the bar's test, on the staged build of 39812cf099, which has no source, the
five claims of what the bar shows fail and the rest pass. TestWorkerPool
144 OK.

**Superseded, 2026-12-16 (register 567).** The user: "agree ctrl+shift+r is
good, ctrl+z cancel and undo, esc no longer cancels". Esc stops nothing now
and asks nothing; the application event filter above is gone. The command
Std_Stop (Edit > Stop, Ctrl+Shift+R; `Gui::BackgroundStop`) and a stop button
beside the progress bar stop a recompute with the workers
(`Gui::stopWorkerRecomputes`, "stopped by the user"), a sequence holding the
GUI thread (the put-in of sec 77 among them, `SequencerBar::requestStop`,
without the question), and the background jobs, TechDraw's view updates
(`Base::SequencerManager::stopBackgroundJobs`), asking nothing. Ctrl+Z in a
recompute here stops it and undoes the change once it has returned; with
the workers the undo already drops the job. `tests/gui/worker-progress-esc.py`
and `putin-stopped-by-worker.py` were turned to the new rule;
`stop-command.py`, `esc-cancels-nothing.py`, `undo-stops-recompute.py` and
`td-making-cancel-repaints.py` hold it.

## 105. The quiet copy is made off the GUI thread (2026-12-09)

What was there. After a put-in the pool's quiet move (sec 57) took the
newer copy on the GUI thread, in `takeCopy()`: on the reporter's laptop
the window froze 13-25 s about two seconds after the result was put in,
the GUI-thread sampler finding it in the log's flush, the snapshot, file
creates and renames under the monitoring hooks, and `pruneCopies()`.
Turning the quiet move off (`MoveWhenIdleSeconds` 0) only moved the
freeze to the next Refresh (sec 57's trade, measured again: its `Start`
10.85 s).

Where the time went, measured part by part (`pool.info()["CopyPhases"]`,
the last eight copies; scanner by a worker, then a second hand-over, two
runs, a Windows laptop):

| part | quiet copy after the put-in | the first hand-over's copy |
|---|---|---|
| wait for the log's thread before | 5.2 / 6.1 s | 0.33 / 0.32 s |
| snapshot (`_snapshotToLog`) | 1.67 / 1.95 s | 0.36 / 0.33 s |
| wait for the log's thread after | 11.8 / 1.2 s | 0.24 / 0.23 s |
| blobs put out | 3.9 / 5.1 s (329 written) | 5.2 / 4.8 s (359 written) |
| `user.cfg` + `system.cfg` | 0.024 / 0.037 s | 0.017 s |
| proxies, workers told, pruning | 0.00x s | 0.00x s |
| total | 22.6 / 14.4 s | 6.2 / 5.7 s |

The waits are for what the log's own thread still has to write: before,
the put-in's rows; after, the snapshot's version. Only the commit and the
snapshot have to be on the GUI thread: they read the document.

What it does now (`Workers/CopyInBackground`, hidden, on by default; off
is the old path, whole, on the GUI thread). The quiet move's copy goes in
six steps, each where what it touches lives:

| step | thread | what |
|---|---|---|
| 1 | GUI | the copy's directory; the head and branch of the log; whether a version unchanged since may be taken (`ReuseVersion`, nothing unrecorded) |
| 2 | the log's own (`TransactionLogCore::postReader`) | after what it still has to write: the version unchanged since, if any (`unchangedVersion()` without its flush), held there and then |
| 3 | GUI | not busy (no recompute, restore, transaction): else let go of and tried again when quiet. The version: the one found if the design did not move since, else -- the reused one given back -- committed and snapshot here (`_snapshotToLog`) and held in the log (`holdVersion`) |
| 4 | the log's own | after the snapshot's version is written: its row, and the blob files it reaches (`exportBlobs()`'s walk) -- the store and the log's held blobs are that thread's, read there without `store()`, whose every call waits for the queue |
| 5 | the copy thread | the blobs put out: kept if put out before, linked if a file of its own, else read and written (its own part-file names) |
| 6 | GUI | put in place, as `takeCopy()` puts its copy (`installCopy()`): the settings, the proxies, the workers told to move, the old copies pruned |

The copy thread is one named thread of its own ("FC workers copy"),
never the global `QThreadPool`, which a drawing's projections fill. The
steps hand the copy on by a queued call to the pool's context object;
the copy is never shared between threads, each moves it to the next, and
the last moves it back to the GUI thread, where it is let go of -- the
blob handles it carries are never released elsewhere.

**The rules between the threads.**

| rule | why |
|---|---|
| The log's thread and the copy thread look at `alive` under the copy's token mutex before they touch the document's blob manager or the pool (by a queued call), and hold it for a link and a rename into the pool's directory -- never while a blob is read or written | the GUI thread clears `alive` under it when it lets the copy go, and from then on they touch nothing of the pool's; a let go of waits for a look at most |
| The copy thread holds the token's `writing` mutex for each blob it puts out; `~WorkerPool`, after letting the copy go (`dropCopy()`), waits for it on every copy it let go of before it deletes the pool's directory | a blob at most: the next one sees the copy let go of; the directory goes whole, no part file being written in it. A pool goes before its document (`signalDeleteDocument`) |
| A GUI-thread wait on either mutex releases the GIL (`lockedFreeOfGil()`), and the copy thread says nothing through the Console -- what goes wrong is the copy's `failure`, said on the GUI thread | the thread waited for never waits for the GIL its waiter holds |
| A copy let go of is never put in place | `installPending()` puts in place only the copy still `pending` |
| The version is held from the moment it is known: a reused one by the log's thread as it finds it, under the token (a let go of reads it there and gives it back); a new one by the GUI thread as it snapshots it | the log's thread evicts only versions not held, and only in a later job of its own; a reused one is taken only if the design did not move since, else given back |
| The copy thread is ended at the process's end, as the log's own (`std::atexit`): the job running is told (`ending()`) and waited for 5 s at most, the GIL released; what is queued is not run; on Windows a thread the system ended already is not waited for | a quit mid-copy ends at once; the pools are gone by then (`closeAllDocuments()`), their directories with them, and one left by a crash is named after its process and swept by the next start (`sweepPrivateDirectories()`) |
| What changed after the version was taken is not in it | `staleMarks` (each time the copy goes stale) and `unrecordedMarks` (each write no row recorded) are compared at the put-in: moved, the copy is put in place stale and moved again when quiet, and the rows since stay unrecorded |
| A job never waits for a copy made in the background | `takeCopy()` -- `start()`, `submit()` on a stale copy -- lets it go and makes the copy there, as before; so does `dropCopy()`, and a store that moves (`releaseDirectory()`) |
| Switched off (sec 106), a copy being made in the background is let go of whatever runs, and its folder pruned | put in place, it would tell the workers to move, switched off; `dropCopy()` runs only with no job running, so `switchedOff()` lets it go itself |
| The copy thread's part files are its own (`<hash>.part-<serial>`), and a target written meanwhile counts as written | never one the GUI thread's `exportBlobs()` writes |

Measured with it (2026-12-10, the Windows box, console, a copy of
scanner.FCStd: every object touched, recomputed by a worker -- 670 of 686
made from its values, 27 s -- then the quiet move after the put-in; two
runs each, the second figure the other run's):

| | in the background | on the GUI thread (`CopyInBackground` off) |
|---|---|---|
| wait for the log's thread before | 1.10 / 1.20 s, off the GUI thread | 1.13 s |
| snapshot (`_snapshotToLog`) | 1.39 / 1.43 s | 1.40 s |
| wait for the log's thread after | -- (the walk's job runs after it) | 0.32 s |
| blobs walked and put out (330 written, 46 kept) | 0.64 / 0.62 s, off the GUI thread | 0.28 s |
| the GUI thread's part (`here`) | 1.39 / 1.43 s | 3.14 / 3.17 s |
| the whole copy (`total`) | 3.14 / 3.25 s | 3.14 / 3.17 s |
| the event loop's longest stall meanwhile | 1.41 / 1.44 s | 3.15 / 3.18 s |

What is left on the GUI thread is the snapshot, which reads the document.
This box waits far less for the log's thread than the reporter's laptop
(1.1 s against 5-6 s before, nothing against 1.2-11.8 s after), so its
gain is smaller: on the laptop those waits were most of the freeze.

Not changed: a hand-over's own copy (the first Refresh's 5-6 s, all but
0.7 s of it the blobs put out) is still made on the GUI thread; a job
cannot yet queue on a copy still being made. That is the next step, sized
apart. Nor the cost of moving a worker along the rows (sec 57).

`pool.info()`: `BackgroundCopies` (put in place), `AbandonedCopies` (let
go of: a job needed the copy at once, another edit made the document
busy, the document closed, a failure), `CopyPending`; `IdleCopies` counts
the background ones too. `Workers/CopyDelaySeconds` (a test's) holds the
copy thread that long mid-copy, after its first blob is put out -- a part
file standing when it is one written -- or before it is done when it has
none; a let go of or the process's end ends the hold.

Tests: `TestWorkerRecompute.testACopyMadeInTheBackgroundStandsBeingCutShort`
-- a chain of two, a worker up, `MoveWhenIdleSeconds` 0.05, round after
round (40, or `FC_STRESS_LOOPS`) an edit and a recompute here, then one of
five at random: the copy left to be made and put in place (not stale
after); a job while it is made (let go of, the job made right); another
edit while it is made (put in place stale, then made again); a
transaction opened as its version would be taken; a job at once -- the
copy thread slowed at random (0 to 0.2 s); every third round a job whose
result is checked; each job adds one to `Started` and `Applied`, which
count the document's (the WIP's failure, "Applied 3 != 2", was the test's
own: it asserted the count as absolute).
`testACopyMadeInTheBackgroundIsLetGoOfAsItsDocumentCloses` -- the copy
thread held 10 s mid-copy, the document closed: the close takes under half
the hold, and the pool's directory is gone and stays gone.
`testAQuitMidCopyEndsAtOnceAndLeavesNoCopyBehind` -- a program of its own
(its own home and temporary folder) quit as its script ends, its copy
thread held 30 s mid-copy: it ends in under half the hold, exit code 0, the
pool's directory gone, no part file and no `Workers-` folder left in its
temporary folder.
`testSwitchedOffWithAJobRunningLetsACopyBeingMadeGo` -- with
`Workers/MoveBesideJobs` (test only: the quiet move does not wait for a
running job; without it the case cannot arise), a job held 6 s and a copy
held mid-copy, the workers switched off: the copy is let go of at once and
its folder gone; after the job is put in, no copy was put in place and no
worker moved.
`testAQuietDocumentsWorkersMoveBeforeTheNextJob` (sec 57) runs the
background path now.

## 106. One switch for all of it, in the status bar (2026-12-09)

The user: "one small feature needed, considering worker is still not as
reliable as we hoped. add a small button beside the expression sandbox
button in status bar to toggle worker".

There was no one switch to show. Each kind of work had its own --
`RecomputeCommand`, `RecomputeEdits`, `ExportCommand`, `CheckCommand`,
`RecomputeMeshes`, `HandOverRisky` -- and none of them reached what the
pool does when nothing is asked of it: the standby worker (sec 69), the
last worker kept with its copy open (sec 70) and that copy moved along
the log while the document is quiet (sec 57). Off has to mean no worker
process at all, so there is a master switch above them.

- **`Workers/Enabled`** (bool, default true). Off, `WorkerPool::supported()`
  says no, with "workers are switched off (Enabled of
  Preferences/Workers)". Every hand-over already asks `supported()` before
  it makes a pool -- the Refresh command and the recompute after a legacy
  load (`Gui::recomputeByWorkers` -> `WorkerRecompute::start`), long edits
  (`Gui::editRecomputeIsLong`), export (`WorkerExportGui`), Check Geometry
  (`TaskCheckGeometry`), animation workers, the meshes a recompute hands
  over, and Python's `workerPool(doc).start()` -- so each asks "Enabled
  and its own switch" through that one function. The service workers
  (`ServiceWorkers`, the mesh service) read their count as 0 while it is
  off. The per-kind switches keep their values: on again restores exactly
  what was set.
- **Switched off**, each pool (`Private::switchedOff()`, on the parameter's
  change): every worker not in a job is told to quit now, a kept one too,
  and the pool drops its copy unless a job still runs; the standby worker
  is retired at once. A job running then finishes and is put in (Esc
  cancels it, with its question); its worker goes as it ends -- an idle
  worker's time is 0 while off (`idleSeconds()`) -- and the copy with it.
  Nothing is kept (`keepOpenAllowed()` says no) and nothing is moved
  along the log (`moveWhenIdle()` returns). No worker starts until it is on.
- **On again** starts nothing by itself: the first hand-over starts a
  worker, and the standby follows it as before.
- **The status bar's worker button** (`Gui::WorkerIndicator`, item
  `SB_WorkerIndicator`, beside the sandbox indicator, listed in the status
  bar's menu as "Worker Processes"): checkable, lit while on; a click flips
  the parameter, no question asked. It follows the parameter whoever sets
  it (a `ParameterGrp` observer). Its tooltip says what is true, what a
  click does, and that the same switch is "Use worker processes" on
  Preferences > General > Document -- the first of the Workers rows there,
  the kinds below it greyed while it is off, and the page's checkbox
  follows the button while the page is open. It is this program's setting,
  not a view's: a served view shows nothing of it.

Tests: `TestWorkerPool.testSwitchedOffNoneAvailable`,
`testSwitchedOffLetsWorkersAndCopyGo`; GuiWorkerToggleStatusBar
(`tests/gui/worker-toggle-status-bar.py`: the button beside the sandbox
indicator; off -> the pool empty, Refresh made here with no worker started
and no copy; on -> a worker again; Python sets it, the button follows;
off during a job -> put in, then empty; off read back by a second program
from the same user.cfg).

## 107. A shape the migration recompute kept is checked once (2026-12-09)

Sec 60 left a plain feature asking for its migration recompute at every
open unless its version differed from this build's in the naming and the
kernel alone; `keepMigratedNames()` then takes this build's. Any other
difference kept asking. The common one is a file older than content ids
(docs/StringTableContentIds.md sec 12): its versions have no `.C`. The
Yes to the question first spells the table by content, and the recompute
remakes every shape it can. A shape the recompute keeps -- a plain
`Part::Feature`, a Python feature whose execute leaves `Shape` alone --
keeps `1.15.80001.4` against this build's `1.17.80001.4.C`, and is saved
with it. Answered Yes and saved, a file from scratch (a box, a plain
feature, a Python feature, a binder) asked again at the next open for
the plain and the Python feature, inline and by a worker (the binder sets
its shape, and does not).

**Now.** Where an object marked `MigrationPending` leaves the mark through
a recompute that ran and succeeded, `Document::_recomputeFeature` tells
each of its `PropertyComplexGeoData` (`checkedByMigration()`). A worker's
result is put in by the same call, so this covers both routes. Part's
shape, still of an older version, records this build's version beside
its own. Save writes it as the attribute `ElementMapChecked`; Restore
reads it, and a shape whose checked version is this build's is not
marked and does not ask. `_Ver` is not changed: the version stays the one
the names were made with. An older build ignores the attribute and asks
as before. A later build, whose version differs again, asks once more.

Recorded nothing:
- a recompute that failed, threw an abort, or was cancelled before a
  worker's result was put in (nothing ran here);
- an object the open did not mark, whatever its version;
- a mark cleared otherwise (`purgeTouched()`);
- a "?" shape, which Save already settles (commit `0358a4ac79`), and a
  retained generation (`_BaseShape<N>`), which never asks;
- a partial document; an export, which writes no version either.

The check is taken as a change of the value without the change being
announced (`aboutToSetValue()` only): an undo step open around the
migration recompute -- an edit's `recomputeMigration()`, a script's
transaction -- holds the value before it. Undoing the step brings the
question back at the next open, and redoing it removes the question
again. The shape itself is the same and is not drawn again. The
transaction log's capture writes the attribute with the value; `Copy`
and `Paste` carry it.

| file from scratch, Yes, saved, opened again | asked before | after |
|---|---|---|
| inline | Kept, Plain | none |
| one worker | Plain | none |

Tests (Document, `TransactionBranchCases`):
`testAShapeTheMigrationKeptIsCheckedOnce` (two shapes checked in the
file, none asked, names the same, still so after a second save),
`testADeclinedMigrationIsNotChecked`,
`testAFailedMigrationRecomputeChecksNothing`,
`testAnUndoneMigrationAsksAgain` (log on and off). TestWorkerPool
(`TestWorkerRecompute`): `testAMigrationAWorkerMadeIsCheckedOnce`,
`testACancelledMigrationChecksNothing`.

## 108. A switch-off no longer deletes the copy beside the workers still in it (2026-12-10)

The macOS rig aborted once in 11 runs of GuiWorkerToggleStatusBar:
"FileInfo::deleteDirectoryRecursive(): Unknown object Type in directory!"
thrown out of `dropCopy()` <- `switchedOff()` <- `dispatch()` <- a socket's
read, where an exception ends the program.

**What the entry was.** A live worker's part of the pool's copy is only its
own folder, `<copy>/worker<N>` (`setupFor()`): the unpacked project it
writes when it reads the pool's store -- `Document.xml` and `blobs/`,
regular files and directories, no socket, no FIFO (the sockets have their
own folder, sec 89). Switched off, `switchedOff()` told each idle worker to
quit and called `dropCopy()` at once, which deleted the whole copy while the
worker was still running (measured: the copy gone, the worker's pid still
in `Pids`). The quitting worker clears that same folder as it closes its
document (`closeDoc()`). Two recursive deletes on one tree: an entry the
worker removed between the pool's `exists()` and its `stat()` was neither
a file nor a directory to `deleteDirectoryRecursive()`, which threw. The
stack's depth (the call recursing twice) puts it under `worker<N>/blobs`.

The same run's earlier FAIL, "no standby left" (`Retired` 0, the standing
worker still connected), is the same race one click before: the idle
switch-off's `dropCopy()` threw inside the parameter signal, which ended the
signal's call of the listeners after the pool's -- the standby's retire among
them -- and `ParameterGrp::Notify` caught it ("Unhandled Base::Exception
caught when notifying observer"). The second throw, from a socket's read
after the job, had no such catch. The pool's switch listener now catches
too, so a throw there can never keep another listener from running.

**The order.** `dropCopy()` now deletes nothing itself: it hands its copies
to `pruneCopies()`, which leaves one a worker is still on -- `copyDir`,
`nextCopyDir`, an `opening` of a worker not yet `over` -- in `oldCopies`. The
`pruneCopies()` in the ended handler removes it once that worker has ended
and been reaped. `stop()` and the pool's end kill and wait for their workers
first, as before.

**Deletes that cannot end the program.** `Base::FileInfo::
deleteDirectoryRecursive()` takes each entry as itself (`lstat`; Windows:
the attributes, a junction or a directory symlink removed as a link): a
directory is emptied and removed; a link to a directory named as the
directory to delete is removed as the link (followed, its target was
emptied -- a hazard of the call itself: no caller names a link today, and a
save onto a link to a folder is saved as a folder through it, never
deleted); anything else -- a file, a link, a
socket, a FIFO -- is removed as an entry, never chmod-ed (on a link that
changed what it pointed at); an entry gone meanwhile is gone. A link to a
directory was followed before, and what it pointed at emptied. It never
throws; false when something stayed. The pool's and the worker's deletes go
through `removeTree()`, which also catches: what stays is said once a
session as a warning, then logged, and left to the pool's end or the next
session's `sweepPrivateDirectories()`.

Tests: `tests/src/Base/DeleteDirectory.cpp` (a tree holding a socket, a
FIFO, a read-only file, links to a directory and a file outside and to
nothing: removed, what the links pointed at kept, no throw; a link named
removed as the link; two threads clearing one tree, ten rounds); `TestWorkerPool.
testSwitchedOffKeepsTheCopyUntilItsWorkersEnded` (six switch-offs with the
worker idle and six with it in a job, in one process: the copy stands
right after the switch, no worker is left the moment it goes -- the old
order dropped it beside the worker whose result had just come in -- and no
standby is left). `testAFailingSwitchListenerLeavesTheStandbyRetired`: with
`Workers/SwitchOffFault` (test only) the pool's switch listener throws once
it has let its workers go, and the standing worker is retired all the same.
It shows the catch only where the standby's listener comes after the pool's
-- the standby made after the pool, as in a run of that test alone; the
listeners run in the order they were connected.

## 109. A dropped job or recompute names what changed (2026-12-10)

The user's report (302): after the migration prompt's Yes the recompute
went to a worker and no "Recompute error" box came. A read-only look in the
user's session found the recompute dropped -- `recomputeInfo()`: Started 1,
Applied 0, Cancelled 1, Reason "the design changed" -- and the drop's
branch in `WorkerRecomputeGui.cpp` says a 15 s status line and nothing
else. What wrote the document while the worker made it could not be told:
the reason named no writer, and the pool's log line for a property written
is an FC_LOG, off by default.

So the reason itself names it, where it is already shown -- the status
line, `recomputeInfo()["Reason"]`, a job's `Error`:

| Drop | Reason |
|---|---|
| a saved property written, an edit (pool, a running job; recompute, a result held) | `the design changed: Box.Length written` |
| an object added / deleted (both) | `the design changed: Box added` / `... deleted`; a job reading anything is dropped first by the new object's Label, which `addObject()` writes before it says the object is added: `the design changed: Box.Label written` |
| a dynamic property added / removed (pool) | `the design changed: Box.Extra added` / `... removed` |

`WorkerPool::designChangedBy()` spells it. A write judged no edit keeps
`WorkerPool::NotAnEdit` unchanged: `WorkerRecompute` compares a job's
error with it to hand the recompute over again. Each drop also says one
FC_LOG with the write scope's causes and the write's effect bits (the pool's
property line had them; the others now do too), for the judgement behind
it.

What the drop should lead to -- said where the user will see it, redone
when no edit caused it, the box at the end of whatever recompute completes
the migration -- is the next section's.

Tests: `TestWorkerPool.testADroppedJobNamesAnObjectAdded`,
`testADroppedJobNamesAnObjectDeleted`,
`testADroppedJobNamesAPropertyAddedAndRemoved`, and the existing
`testAnEditDropsTheJobsAndMovesTheWorkers` now asserting the named text
(the pool's sites); `TestWorkerRecompute.testAHeldResultDroppedNamesTheWrite`,
`testAHeldResultDroppedNamesAnObjectAddedOrDeleted` (the recompute's, a
result held: polled in, its put-in a timer no event loop runs).
`testAnEditDropsItForTheEditsOwnRecompute` matches the reason's prefix.

## 110. Where the GUI thread waits on a worker (register 298, 2026-12-10)

A survey of every place the GUI thread waits on a worker, a mesh helper, a
copy or a flush, made for the asynchronous mesh (register 298). The verdict
says whether waiting asynchronously helps there, whether the wait is
already asynchronous, or whether it has to stay blocking. Line numbers are
at main 7bda795814. Each row is the GUI thread unless it says otherwise.

What came of it in this branch: the load's drain no longer meshes on the
GUI thread (docs/DocumentLoad.md sec 18.20: a compound of distinct parts
pre-meshed; sec 18.21: a drain build that would mesh claims instead), and
the two waits at the quit that had no bound have one (B2, B3 below):

- After 5 s, `stopPreMesh` and `shutdownMeshLevelWorkers` stop the mesh
  helpers (`App::ServiceWorkers::stop`).
- A call the stop ends comes back with `Reply::stopped`. `Part::meshShape`
  then leaves its shape unmeshed and does not mesh it in this process
  instead. A thread meshing in this process at the quit is the crash these
  waits exist for.
- A twin meshed here, with MeshInWorker off, is still waited for to its
  end: nothing interrupts OCCT.
- Every one of these GUI-thread waits lets the GIL go while it waits
  (`GilReleased` in PreMesh.cpp, the same in `shutdownMeshLevelWorkers`). A
  worker that has something to say -- its helper died, its call was
  stopped -- says it through the console, which hands each message to the
  Python observers (`FreeCAD.Console.AttachObserver`) and takes the GIL to
  do it. Reached from Python with the GIL held -- an `openDocument` with
  ProgressiveLoad off (B1), a script's exit (B2) -- the GUI thread waited
  for a worker that waited for it. Found as a quit that never ended: the
  GUI thread in `stopPreMesh`, the worker in `PyGILState_Ensure` under
  `Part::meshShape`'s log line. Without a quit, B1 held the open for its
  whole 120 s cap. Tests: `drain-claim-quit.py` (exit),
  `premesh-wait-releases-gil.py`.
- A user's quit is no longer refused for the whole load, only while its
  objects are still arriving; once they are in it closes the documents,
  their claims are dropped, and the helpers are stopped within the bound
  above (DocumentLoad.md sec 15.2's table).

The rest are the user's to rule on; none is started.

| # | where | waits for | bound | verdict |
|---|---|---|---|---|
| A1/A2 | ServiceWorkers.cpp:453 via MeshService.cpp:980 <- ViewProviderExt.cpp:8224 captureVisualFill | a helper's mesh; queued FIFO behind pool-thread calls | MeshTimeout 120 s + queue + helper start (10/60/10 s) | async: in the drain since sec 110 (DocumentLoad.md sec 18.20, 18.21); outside it, step 2 |
| A3 | ServiceWorkers.cpp:477 Service::stop (aboutToQuit, destruct) | owner threads, helpers' exit | ~10 s worst | stays blocking (exit) |
| B1 | PreMesh.cpp:641 waitPreMesh <- ViewProviderExt.cpp:7572 | claims covering the shape | 120 s | stays: only for ProgressiveLoad off, whose contract is a synchronous open |
| B2 | PreMesh.cpp:723 stopPreMesh (aboutToQuit) | out twins back | NONE | bounded since this section: 5 s, then the helpers are stopped (sec 110) |
| B3 | MeshLevelSource.cpp:1111 shutdownMeshLevelWorkers (aboutToQuit) | level runners | NONE | bounded the same way (sec 110) |
| B4-B6 | PreMesh meshTwin, MeshLevelBuild (pool and SceneServer threads) | helper | A1 | not the GUI thread; already async |
| C | WorkerPool.cpp:1589-1871 takeCopy: (1) commit :1652; (2) log flush :1564 + each store read; (3) _snapshotToLog :1663 (1.3-1.5 s); (4) flush :1667; (5) exportBlobs :1673; (6) fallback saveCopy :1720; (8) setups sent :1852; (9) pruneCopies deletes :1858 | the copy written on the GUI thread | document size; flushes have no timeout | On a large user model: ~5 s at the start and ~10 s of file writing. Reached from: the hand-over (WorkerRecompute::start :3285 -> WorkerPool::start :3627 -> :3644), exportByWorkers, checkInWorkers, Animation prepareFrames, moveWhenIdle. Register 284's background copy is the answer; not redesigned here (see below) |
| D1 | WorkerRecompute.cpp:3371 splitParts -> readRecorded :1160 -> TransactionLog.cpp:1204 | the log writer's queue drained, then the last 2000 rows read | the queued writes; once per document | ~1 s at the start on a large user model. Can be made async simply: read the costs without the flush (they are history; the last unflushed rows change no split), or keep the last read and refresh it off the GUI thread. Small |
| D2 | WorkerRecompute.cpp:3175 expectedSeconds (edit is long? make edited first) | as D1 | as D1 | as D1 |
| E1 | WorkerPool.cpp:2051-2095 moveWhenIdle (timer, 2 s idle) | all of C | as C | register 284. The trigger is async; the work blocks |
| F1 | WorkerRecompute.cpp:2103-2333 apply: doc.recompute(objs) :2208, view replay :2240, putIn :2295 | the put-in's recompute here, with its views' meshing | result size + meshing (2.6 s; 4.8 s when the GUI meshes) | the recompute must stay on the GUI thread (document writes). Its views' meshing becomes async in step 2: the 4.8 - 2.6 = 2.2 s part |
| G1 | WorkerPool.cpp:3774-3880 claim (no processEvents) <- (a) Document::recompute while a worker recompute runs (WorkerRecompute.cpp:2645); (b) AnimationPlayer::tick -> Animation::evaluateAt :2518 | a running job's result | max(30 s, 20 x mean) then kill | (a) stays: a recompute needs that result. (b) can be async: a tick whose frame is not back shows the last one and takes the result when it lands. Small, Animation's |
| G2 | WorkerRecompute.cpp:3470-3500 wait (processEvents, no user input) <- handOverRisky | the recompute after a worker crash | UNBOUNDED by default | stays blocking (recompute semantics); deserves a bound or a cancel |
| G3/G4 | WorkerPool::wait/poll, Animation::waitWorkers | Python only | caller's | stay (script API) |
| H1-H10 | WorkerPool.cpp spawn/standby/kill/finished/send/stop/~WorkerPool | process start 10 s; kill/reap 2 s each; bytes 250 ms; deletes | short, bounded | H5/H9/H10 (2 s per killed worker + deletes) can reap off the GUI thread; the rest stay |
| I | Application::destruct :2249/:2258/:2263 | flushLiveLogs 60 s, helpers, thread pool 120 s | bounded | stays (exit) |
| TD | TechDraw startMaking (QtConcurrent + QFutureWatcher) | -- | -- | already async; inline only with makeInline or no GUI. Its late finish arms E1 |
| Asm | AssemblyObject.cpp:1259-1265 finishSimulation joins the simulation thread | thread end | on Done/cancel | stays (joins a finished thread) |

Register 307, parked (found 2026-12-10 while making the GIL test's file,
not fixed): with ProgressiveLoad off, the eager pre-mesh
(`preMeshUndeferredLoad`, DocumentLoad.md sec 18.6) claims nothing for a
file written headless.
- The batch takes only views that are shown.
- `ViewProviderDocumentObject::startRestoring()` hides every view, and a
  view stays hidden until its own `finishRestoring()` reads the shown flag.
- A file saved from the GUI carries that flag in GuiDocument.xml, which is
  restored ahead of the batch. A file written by FreeCADCmd has no
  GuiDocument.xml: the flag is the object's own (Document.xml), read only at
  that view's `finishRestoring()`.
- Measured on one file, a box then a 1500-hole plate (gdb on
  `submitPreMesh`):
  - written headless: 0 items submitted, and the plate was meshed by its
    own build;
  - the same file saved from the GUI: 1 item, and the plate was waited
    for (`premesh-wait-releases-gil.py` reopens a GUI-saved copy for that
    reason).

How this relates to register 284 (the background copy):
- The same shape of solution. The GUI thread takes what it must (commit, an
  immutable snapshot), a thread does the slow part, and the result comes
  back queued to the GUI thread.
- The mesh claims are the narrow case (a shape twin, one pool task).
- 284 is the document case (a log version, file writes, flushes).
- They share nothing in code. Both rely on the same rule: the GUI thread
  owns the document and its shapes; workers see only private copies.
- The drain's claims need nothing of 284, and 284 nothing of them.
- C, D and E are all 284's ground except D1/D2's flush, which is cheaper to
  remove at the reader.

## 111. A worker recomputes what the asking process would, and what it made is put in (2026-12-10)

The principle: **a worker recomputes exactly what the asking process
would have recomputed, no more and no less, and everything it made is
put in.** Two asymmetries broke it, found on a migrated TechDraw page
(313): after a worker's recompute the page's 24 dimensions kept the
references they had, never judged against their views' new projections,
where the recompute here followed eight by their saved names and found
sixteen in error.

**The worker made more than the asking process would.** A job sent the
objects that must be recomputed here (`touched`, sec 31) and the worker
forced each (`enforceRecompute()`). But an object can be marked only
because what it depends on changed (`ObjectStatus::Enforce`, set on an
object's InList after its recompute), with no property of its own
touched; the recompute's skip rule (`OptimizeRecompute`) passes over it
here. Forced in the copy, the worker made it. And the copy restores an
object written touched with *all* its properties touched, so marking
alone was not enough there. The job now says, per object of `touched`:

- `forced`: forced here -- `enforceRecompute()`, `touch()`, or in error
  (the recompute here makes an object in error whatever the skip rule
  says). The copy forces it.
- `touchedProperties`: for one only marked, the properties touched here.
  The copy purges the touch of the others and sets the `Enforce` mark
  alone, so its skip rule decides as this process's would.

A job without these fields is forced throughout, as before. Workers are
the asking process's children and end with it: a newer asking process
never meets an older worker; an older one starting a worker from a
rebuilt binary sends no `forced`, and gets the old behaviour.

**Both ways (register 444, 2026-12-13).** `touchedProperties` is honoured
both ways: a property it names that the copy holds clean is marked touched
there too. A write that no row of the log and no file carries leaves its
touch here only -- on a transient property, or a quiet one. A child of a
plain group hidden while a job ran touches the group's `_GroupTouched`
(`GroupExtension::slotChildChanged`, beside the quiet mirror of sec 94);
the job handed over again named it, but the copy held it clean and passed
the group over, and the put-in cleared it here: it ran nowhere. The mark
is the Touched status bit alone (`Property::setStatus` with the bits;
`setStatus(Touched)` is `touch()`): nothing is changed again in the copy,
no `onChanged()`, no signal, and the result carries no write of it. The
copy's own make is the one reason a property named may be held clean, and
only within one recompute: the parts of a split run one after the other on
one worker (the late start, sec 83) find what the first part made held as
made, and it is not made again. The worker keeps what its copy made in a
recompute's jobs -- each job names its recompute (`run`, a number given
once for each `WorkerRecompute::start()`) -- and passes the mark over those
objects only for the next job of the same recompute with nothing between:
a job of another recompute (a dropped job's, one handed over again), any
open of the copy or move along the log's rows, even one naming some other
object, or a job of another kind clears it whole (`Request::copyEvent`).
Making again is cheap; holding a stale make is the bug. Tests:
`TestWorkerRecompute.testAGroupHiddenUnderADroppedJobRunsWhereHereWould`,
`testAGroupMadeByADroppedJobRunsWhenTheRecomputeIsHandedOverAgain`,
`testASplitWhoseWorkerComesUpLateIsNotCounted` (Base made once there),
`testARowBeforeTheSecondPartOnOneWorkerMakesItAgain`.

**The put-in dropped what the worker made.** An `execute()` there can
force another object -- a TechDraw view whose making ends inside its own
recompute leaves its dimensions to the document and marks them (below).
A put-in does not execute, so here nothing forced them, and the skip rule
passed over them *before* `DocumentObject::recompute` asked the hook: the
worker's entries were never taken. `RecomputeHook::hasResult(obj)` now
answers whether a result waits for the object (as `supply()` would: not
what is made here, a join of the parts, or a crash's refusal, which
answers), and `Document::_recomputeFeature` recomputes -- puts in -- one
that has. Without the first half this put in work the asking process
never asked for: a follower reading its source through a link the
recompute does not follow came out 11 by a worker and 3 here.

What bounds it: an entry is put in only inside the recompute it was made
for, from a held result that a write or an add/delete since the job
drops (secs 92, 110); the put-in itself is synchronous. `hasResult` only
says an entry is waiting; it adds no way around those.

**TechDraw: what a view leaves to the recompute it marks.** A making that
ends inside the view's own recompute -- inline, or in a worker's copy --
leaves its dimensions to the document, which comes to them next
(`DrawViewPart::leftToTheRecompute`, 288). The skip rule passed over
them: none of their own properties changed. `postHlrTasks` and
`postFaceExtractionTasks` now mark them (`enforceRecompute()`), as the
late making's re-ask does by hand. In the worker's copy they are then
made, against the projection just made, and put in here by `hasResult`.

The made page first carried a fixture fault: the boxes' shapes, put back
without element names, were put without their placements, so the
migration's recompute moved the cutout to the origin and sixteen
dimensions lost the corners they were made on -- rightly in error, no
fault of the recovery ladder. On that broken fixture two dimensions, in
error, had both their references put on one vertex (`Vertex5, Vertex5`):
seen only there. Seen on a sound model, that is a ladder defect. The test's
fixture keeps the placements, and takes the cutout away on purpose, so
that the routes agree on errors as well as on the references followed.

What is left of 313's page is the drawing (312): three dimensions followed
by name, their labels not redrawn after the put-in. That is TechDraw's
updates being side effects of `execute()`, to be made property-driven
(the user's ruling of 2026-12-10).

Tests: `TestWorkerRecompute.testWhatTheSkipRuleWouldPassOverHereIsNotMadeByTheWorker`
(the follower stays 3 and is not made by the worker; 11 with the put-in
alone), `testWhatTheWorkersExecuteForcedIsPutIn` (an `_Enforcer` forcing
what reads it: made by the worker and put in; lost without `hasResult`).

## 112. A drawing's objects are made once in one recompute (2026-12-11)

Register 297. A TechDraw view's making ends in callbacks
(`DrawViewPart::postHlrTasks`, `postFaceExtractionTasks`,
`DrawProjGroup::reportReady`) that make the view's balloons, dimensions
and, distributed automatically, its group. The document's recompute made
them too: a balloon twice in one recompute on a console, where the making
ends inside the view's `execute()`; in the GUI, where it ends on a thread,
once by the recompute against a view with nothing drawn yet, and again by
the callback -- inside the recompute where its progress bar let the
callback through, or after it.

**Inline and console: the callback leaves it to the recompute.** An object
the running recompute has in its queue and has not come to yet
(`ObjectStatus::RecomputePassed`, bit 24, never saved, never sent to a
worker) is marked and left to it (`DrawView::leftToTheRecompute`).

**In the GUI: the recompute leaves it to the callback.** The engine asks
each object `DocumentObject::waitsForInputs()`, false by default: whether
what it is made from is still being made outside the recompute by work
that makes it when it ends. One that waits is passed over -- not executed,
not announced, left touched -- and is not one "still touched after
recompute" (no second pass, no error). What it depends on and what depends
on it are made as before. `mustExecute()` could not say it: the engine
announces and purges a touched object it does not execute. TechDraw
answers: a dimension while a view it measures is projecting
(`waitingForResult()`), a balloon while its view's edges are (not its
faces: it is made once the edges are there), a group with `AutoDistribute`
while an item projects. The callback makes it with
`DrawView::makeAtMakingsEnd()`: made, its touch is purged; failed, it stays
touched as a recompute leaves one. Every ending makes it:

- success: the callbacks;
- the faces failed or cancelled: the edges are drawn, the making is done,
  the dimensions made with them (`facesEndedWithout`);
- the projection cancelled (its progress bar): made with what is drawn
  (`makingCancelled`); not when the application is going;
- superseded by a new making: the old one's end never comes, the new one's
  makes them;
- failed: as the inline failure ends (TechDrawErrors 3.5). What waited
  (`DrawView::madeAtItsEnd()`) was touched by the recompute as above a view
  made well, then passed over; above a failed view it is only due, so its
  touch is taken back (`applyLateError`), and put on again where it was
  touched when the recompute began (`m_dueAbove`). The dimensions are asked
  once (`makingFailed`) -- made there, not left to the recompute, which
  does not make what is above a failed view. Leaving them to it (part one
  of 297 did) left an inline failure's dimension touched and unmade;
- the view deleted: its dimensions and balloons go with it
  (`unsetupObject`); `makeAtMakingsEnd` makes nothing detached;
- the document closed: the making is dropped with the view.

Inline, console and worker recomputes are unchanged: a view made inline
has no making running when the engine comes to what is above it, so
nothing waits. A recompute handed to a worker puts the view in from
there (sec 39): nothing projects here, nothing waits.

A dimension's dependents are no worse off. Its measured value is not a
property, so no expression reads it; what depends on it is its page. While
its view projects, the dimension's `execute()` has nothing to measure and
returns with nothing written (`okToProceed`), so passing over it changes
nothing its page sees; and the callback's recompute of one object never
recomputed what depends on it, before or now.

**An older file's dimension is measured against the drawing it has
first.** Found on a large migrated page: eleven dimensions on four
sections ended in error -- renumbered, and no element with the geometry
they were made on. Traced: the open starts each section's first making;
the migration recompute's progress bar lets its end through inside the
recompute, before the engine comes to the section, with the dimensions
queued. The making's end leaves them to the recompute
(`leftToTheRecompute`); the recompute makes the section again and passes
over them while that making runs (`waitsForInputs`). Two rules, each right
alone, handed the dimension back and forth, and it was first measured
against the renumbered projection -- where an older file's saved geometry,
without the centre each entry was written under and without element
names, matches nothing. Measured against the first drawing, its entries
are given their centres, and the renumbered drawing finds it by its
geometry. So `DrawViewDimension::waitsForInputs()` does not wait while an
entry of its `SavedGeometry` has no centre (`hasUncentredEntry()`), its
view still has a drawing, and it has not been measured since the open: at
most once per open, as an entry whose element is gone keeps no centre.
A current file's entries have their centres: it waits. Test:
`tests/gui/td-migration-section-dims-measured-first.py`, the progress
bar's pumping replayed at one fixed point by a document observer.

**Not done: an open's derived views left to the migration recompute.** On
an open, the page's `updateDerivedViews` makes the balloons and dimensions
that the migration recompute would make again. Leaving them to it would
make them once -- but the migration recompute is a question, and a user
who answers No would be left with dimensions never made.

Tests: `WaitsForInputs_tests_run` (the engine's rule on a plain object, no
workbench), `TDTest.RecomputeOnceTest` (console: one recompute, a plain
open), `tests/gui/techdraw-recompute-once.py` (each ending above, and a
recompute by a worker).
## 113. The Qt application is made on the main thread, or not at all (2026-12-11)

Register 318. A console process (ThunderealCmd, or FreeCAD imported into a
plain Python) has no Qt application until something needs one, and the
workers' and the helpers' sockets do. Both used to make it themselves, each
with its own `ensureCore()`, on whatever thread first used them -- and a
QCoreApplication made on a thread is that thread's: when the thread ended,
the application's event dispatcher went with it. Every timer after that
warned "QObject::startTimer: current thread's event dispatcher has already
been destroyed" and never fired.

Measured in fresh console processes: a first `Part.meshShape(..., 'worker')`
or a first worker pool start on the main thread made it on the main thread;
the same on a Python thread made it on that thread. In a `-t 0` run that
was `MeshServiceTest.testACallIsMetWhenTheFreeHelperDiedIdle` (calls from
threads): after it the run logged millions of those lines, and three tests
that wait on a timer failed (TestWorkerPool's
`testAKeptWorkerIsLetGoOfWhenMemoryIsShort` and
`testAKeptWorkerIsLetGoOfWhenNoneIdleIsAskedFor`, TestWorkerRecompute's
`testAQuietDocumentsWorkersMoveBeforeTheNextJob`); alone they pass.

Now one function makes it, `Application::ensureCoreApplication()`
(`FreeCAD.ensureCoreApplication()` from Python), and only on the main
thread. On another thread with none yet it says once what to do -- make the
first helper or worker call on the main thread, or call that function there
first -- and the caller goes on without: a helper call is meshed here
(counted as a fallback), a worker pool start fails with that Reason and the
work is made here. The pool is not marked unavailable by it: a start from
the main thread later has workers.

A test run (`-t`) makes it at the start, on the main thread, so no test's
call from a thread decides where it is for the tests after it.

Not made at the start of every console process: `FreeCADGui` imported from
one makes the GUI's QApplication only when there is no application yet
(src/Main/FreeCADGuiPy.cpp), and a plain QCoreApplication made first stops
it -- `showMainWindow()` then raises "Cannot create widget when no GUI is
being used" (measured). That route is not one to use (it paints a window
that never answers, DevEnvironment.md), but it worked, and still does. The
GUI is untouched: its QApplication is there before anything asks.

Tests: `MeshServiceTest.testAConsolesFirstCallFromAThreadMakesNoApplicationThere`,
`testAConsoleThatEnsuresItsApplicationFirstHasHelpersOnAThread`,
`testASuiteRunsWithTheApplicationOnTheMainThread`;
`TestWorkerPool.testAConsolesFirstPoolStartFromAThreadMakesNoApplicationThere`;
`GuiEnsureCoreApplication` (the GUI's application is the GUI's own).

## 114. What execute() leaves beside the design comes back too, and no file holds it (2026-12-12)

A worker's put-in brings the values execute() wrote: the properties
(sec 19). Some of what an execute() leaves is not of the design: a
sketch's solver state (its degrees of freedom, whether the solve failed,
its conflicting and redundant constraints), an assembly's solve status.
That was kept in members beside the properties, filled by the solve and
told to the view by a signal. Made by a worker, it stayed here as the
last solve here had left it: an edit's solver panel said "Under-constrained"
after a worker's solve had failed (register 314).

The user's ruling (2026-12-10): a change outside properties is not
supported; such state becomes properties the view reacts to, and nothing
is saved that was not saved before. No hook in the put-in, no extra call
from the Gui.

`Prop_WorkerResult` (`App/PropertyContainer.h`) marks such a property:

- never in a file: it implies `Prop_NoPersist` (no element, not even its
  name), and an element by its name in a file -- an older build's, another
  program's -- is passed over without a word;
- brought back with a worker's recompute like any value execute() wrote
  (`notSaved()` in `WorkerRecompute.cpp` lets it through);
- output, as its owner declares it (`Prop_Output`): a put-in setting it makes
  no undo step of its own.

Which flag, then:

| flag | in a file | in a worker's put-in | for |
|---|---|---|---|
| `Prop_Transient` | its name, type and status; no value | what execute() wrote (since sec 124) | a value not worth its place in a file |
| `Prop_NoPersist` | nothing | no | a value of this process only |
| `Prop_Output` | yes | yes | a result of the design, kept |
| `Prop_WorkerResult` | nothing | yes | what execute() leaves beside the design |

A static property's flag: the copy a worker opens is made of what a save
writes (sec 11), so a dynamic property with it is not in that copy and
cannot come back. A
Python object that keeps such state in its proxy is warned of in the
worker (to come with 314's last part).

Tests: `TestWorkerRecompute.testAWorkerResultComesBackWithTheRecompute`,
`testAWorkerResultComesBackFromARetriedJob` (the worker ended from outside,
the job made again), `testAWorkerResultIsNeverInAFile`,
`testAWorkerResultInAFileIsNotRead`, `testAWorkerResultMakesNoUndoStep`, on
`App::FeatureTestWorkerResult`.

### The sketches

A 2D sketch's state is `SolverDoF`, `SolverConflicting`, `SolverRedundant`,
`SolverPartiallyRedundant`, `SolverMalformed`, `SolverDependent` and
`SolverStatus`; a 3D sketch's the same but `SolverDependent`. Each solve
writes them all, `SolverStatus` last, and the members the getters read
follow them when they are written from elsewhere.

`SolverDependent` is the per-element diagnosis the fully-constrained colour
and "select elements with degrees of freedom" read off each element: a
triple (geoId, slot, index) per parameter the solve left dependent
(`SketchObject.h` has the encoding). It is made again on the elements from
the triples, the elements themselves unchanged.

Two things the first try missed:

- A write that changes nothing is not carried. A worker's copy holds none
  of these (they are in no file), so a value equal to the default -- 0 DoF,
  an empty list -- was not written there, and this process's old value
  stood. Each solve touches all of them, changed or not.
- A recompute that ends in error never reaches `afterRecompute()`
  (`Document::_recompute` calls it on success only). A failed, conflicting
  or redundant sketch is an error, so a put-in of one told nothing. The
  sketch takes its state, makes the diagnosis again and signals in its own
  `recompute()`, after the inherited one has put the values in, when
  `RecomputeHook::isPutIn()` says so -- where `execute()` would have been,
  whatever the result. Not a base fix in `Document`: in process an error
  never reaches `afterRecompute()` either, and every class would see the two
  routes differ.

What shows the state is told once on each route: a solve here by its
signal; a worker's put-in by `recompute()`; an undo or redo by the solve
the sketch's `onUndoRedoFinished()` makes; a script's write of
`SolverStatus` by `onChanged()`, which stands down inside a recompute, a
transaction, a put-in or the sketch's own solve.

Tests: `GuiSketchSolverStateByWorker` (the panel after a failed solve, the
conflicting and redundant lists, one update per recompute here, per put-in,
per undo and per redo), `GuiSketchDofColoursByWorker` (the colours and the
selection of elements with degrees of freedom: a line with four distances,
an arc), `SketcherTests.TestSolverDiagnosisCarried` (each kind of element
by a worker, index for index; a script's write), and
`TestSketch3D.TestSketch3DStatusByWorker`.

### The assembly

An assembly's solve status is `SolverDoF`, `SolverConflicting`,
`SolverRedundant`, `SolverPartiallyRedundant`, `SolverMalformed` and
`SolverStatus`: hidden output properties with `Prop_WorkerResult`, written
by each solve (a recompute's, a drag's, a joint task's), `SolverStatus`
last, and taken into the members `getSolveStatus()` reads when they come
back with a worker's recompute (`AssemblyObject::recompute()` on a put-in)
or are written from elsewhere. Being in no file and no log op, they book no
step to an edit and leave a saved document unmodified. An undo or a redo
puts back the values its step's recompute wrote, and tells the solver
messages panel once, from `onUndoRedoFinished()`; a drag's writes come
before its step opens, so its undo puts the placements back and keeps the
status the joints give. Tests: `AssemblyTests.TestSolveStatusByWorker`,
`GuiAssemblyEditSolveBooksNothing`, `GuiAssemblyUndoTellsSolverPanel`.

## 115. A request that lives one job: the hint hooks (2026-12-14)

What a worker's recompute knows of an object is its values: the copy is
the document as saved, and what comes back is what execute() wrote (sec
114). Some requests made of an object are neither. TechDraw's Redraw Page
draws the page's views even while the page holds (KeepUpdated off): the
page says so to its views with a flag of its own, `forceRedraw`, and a view
made again after its part view is told so by `overrideKeepUpdated`. Neither
is a property. A view whose recompute is handed to a worker -- one whose
recompute reaches an object that once crashed a worker (sec 37) -- was
recomputed on a copy whose page holds, drew nothing, and Redraw Page did
nothing (register 482).

`WorkerRecompute::setJobHints(hint, take)` carries such a request with the
job, for that job only:

- `hint(obj)` is asked of each object as a job is made. A non-empty string
  goes with the job, in its inputs as `"hints": {name: string}`.
- In the worker, `take(obj, string)` is given each object's string before
  the recompute and an empty string after it, so nothing of the request is
  left on the copy for the next job.

It is not a property: nothing of it is saved, it makes no undo step, and a
value written for it would be sent like any other and outlive the job.
The hooks are a module's own, set when it loads, for its own objects; the
worker loads the module as its copy is restored. TechDraw's: `"redraw"`
for a view whose page has `forceRedraw` set or that has
`overrideKeepUpdated` set, taken in the worker as `overrideKeepUpdated`,
which `DrawView::keepUpdated()` reads first and the view's execute()
clears. A job from a process without the hooks has no `"hints"`, and a
worker without them ignores it: the view draws as its copy's page says,
as before.

Checked by `GuiTdKeepUpdatedBackOnRedrawsByWorker` (tests/gui/
td-keep-updated-back-on-redraws.py, GT_MODE=redraw-worker): an object
that reads the view crashed a worker once and was mended, so the view's
recompute is handed to a worker; with the page held, Redraw Page draws
the model as it is, and the drawing is the worker's.

## 116. A link the worker brought up to date is not updated again (register 459, 2026-12-14)

A link to an element is updated when its target's shape changes
(`PropertyLinkBase::updateElementReferences()`): renamed, renumbered,
searched for, and -- the guard of `doubtElementReference()`
(TopoNamingEnhance.md sec 9.12) -- checked that the element it was on has
not been left for another. The guard reads the number the link held as the
number before the change, and looks that element up in the shape before.

In a worker, the update is made while the target recomputes, and the
link's new value is recorded with the target, the first object that wrote
it (sec 20). Put in here, that value goes in with the target's shape; then
the target's held updates are released (`Part::Feature::
releaseHeldReferences()`) and updated the link again. The guard then met
the link already in the new numbering, took its new number for the number
before, found that element of the old shape elsewhere, and warned "the
reference goes by the name; check it" -- keeping the reference as moved
(`ShadowSub::elsewhere`, `getReferencesElsewhere()`), though it was not. A
PartDesign body's top face, Face6, is Face4 once a bottom edge is
chamfered; the box's old Face4 is the new Face6: kept as
`('Face4', 'Face6')`. Recomputed here, the guard runs on the number before,
and nothing is kept.

The put-in knows what it put in. `Supplier::supply()` notes each link it
restores in the recompute (`linksPutIn`, by its object's id and the
property's name: not the object's name, which an object added in its
place could carry), `RecomputeHook::linkPutIn()` /
`isLinkPutIn()` answer it, and `updateElementReferences()` passes such a
link by: what the worker made of it, for this change of its target, is
what it is. Nothing in the guard guesses; a recompute here, with no put-in,
is as before.

Only inside the recompute that put them in, as `make()`. A recompute that
borrowed a worker's result and threw after the put-in (the user's abort)
never says it is over, and its `Supplier` stays installed until the next
recompute of the document; a shape changed outside a recompute meanwhile
(one object recomputed by itself, a task panel's preview) updates those
links as any other (opwin's review: they were left in the old numbering).

Tests: `TestWorkerRecompute.
testALinkRenumberedThereKeepsNoReferenceAsMovedWherePutIn` (the general
case, a PropertyLinkSub of an App::FeaturePython: by a worker and alone,
the same value and none kept), and `AssemblyTests.TestBrokenReference`'s
worker rows (a joint's Reference2), `TestWorkerRecompute.
testALinkPutInByARecomputeThatThrewIsUpdatedByOneObjectsRecompute` (the
put-in thrown out of, then one object's recompute). In process:
`PartDesignTests.TestReferenceGuard` unchanged.

## 117. A Python console observer is called on the main thread only (register 839, 2026-12-21)

A recompute meshes its views through a helper (sec 65): the GUI thread
waits in `Service::call` for the helper's owner thread, holding the GIL
when the recompute came from Python. With a Python console observer
attached (`FreeCAD.Console.AttachObserver`), whatever the owner said while
starting its helper was handed to the observer on the owner thread, which
took the GIL to do it. The owner waited for the GUI thread and the GUI
thread for the owner, for good. On Linux an `XDG_RUNTIME_DIR` Qt cannot
make was enough: Qt warns when the owner names its socket
(`LocalSockets::directory`, sec 89), and the GUI's message handler hands
Qt's warnings to the console. 26 GUI rows hung so on a box whose runtime
folder was gone (oplab); with a private one all 26 passed.

Who is exposed: the GUI's own console observers never wait for the main
thread (the Report view and the status bar post an event, the notification
area queues a call, the log file and std observers take a mutex), and the
message handler only forwards to the console. Only a Python observer took
the GIL. The application attaches one only with the MCP server running
(`freecad.mcp_console`, Tools -> MCP Server or `MCPServerAutoStart`, off by
default); an addon or a macro can attach one, and 40 GUI test scripts do.
Register 298 met the same class once already (the pre-mesh waits, which
now let the GIL go); this closes it where it starts.

**(b) The observer.** `PyConsoleObserver` (Base/Console.cpp) calls its
callable on the main thread only -- the thread the console was made on --
under the GIL. A line sent there is handed over at once. A line sent on
any other thread is queued and handed over on the main thread a moment
later; the sending thread never takes the GIL, even where nothing seems to
wait, since the main thread may be waiting for it. The queue is drained:

1. by a Python pending call (`Py_AddPendingCall`, no GIL needed to add
   one): the main thread's next bytecode -- right after the C++ call that
   waited returns, and in a console process, which runs no event loop;
2. by a queued call on the Qt application: a GUI idle in its event loop,
   running no Python;
3. before every line handed over at once, so one observer hears lines in
   the order they were sent: each thread's own in order, and no line of the
   main thread's ahead of one queued before it.

One pending call and one queued call are on their way at most. A pending
call met while the callable itself runs leaves the lines queued and drains
again when it returns (the callable's own output is dropped, as before).
Past 100000 waiting lines an observer is told how many it missed.
`DetachObserver` on the main thread hands over what is queued first; from
another Python thread it drops it. `AttachObserver`'s doc says all this.

**(a) The waits.** `ServiceWorkers::call` lets the GIL go around the whole
call when the caller holds it, and the transaction log's `stopWorker` lets
it go around the stop and the join. Both release outside their mutex:
taken back inside, the GIL would come back with the mutex held, which a GIL
holder entering the same function waits for. Every blocking wait in App,
Part/App and Base was read for one reached with the GIL held that waits on
a thread able to take it for anything but the console:

| wait | verdict | why |
|---|---|---|
| ServiceWorkers `Service::call`, `done.wait` | changed | the owner runs no Python today; released anyway, around the call (outside the mutex) |
| TransactionLog `stopWorker`, `_worker.join` | changed | the worker runs what was queued after `flush()` took the GIL back, and a value's Save may take it |
| ServiceWorkers `Service::stop`, owner `wait()` | left | the owners run no Python; the PartGui callers already release |
| ServiceWorkers `start`, `howEnded`, `end`, `run` | left | on the owner thread, which never holds the GIL; or a child process; or a 0 ms poll |
| WorkerCrash `runTool` | left | a child process (atos, addr2line), 20 s cap |
| FileBlobManager `workerLoop`, `stopWorker` | left | the maintenance thread's own wait; `maintain()` runs no Python |
| TransactionLog `run` | left | the log worker's own idle wait |
| TransactionLog `flush`, `flushUntil` | left | already release, before their mutex |
| WorkerPool copy thread `run` / `stop` | left | its own wait; `stop` already releases |
| WorkerPool `retire`, `attach`, `kill`, `finished`, `~WorkerPool`, job wait, `stop`, `poll`, `wait` | left | child processes, each with its own interpreter; replies read on the waiting thread |
| WorkerPool `Boot` joins, `lockedFreeOfGil` | left | already release |

About 55 more matches of the search are not waits (`unique_ptr::get`,
OCCT handles, `COWValue::get`, `istream::get`). The Gui's waits were not
read one by one: with (b) a console line no longer takes the GIL, which was
every deadlock of this class met so far.

The tests (fail-first, 06fcdd3e94; (b) 90ca7fdfdb):

- `GuiServiceOwnerWarningNoHang` (`service-owner-warning-no-hang.py`):
  `FC_SERVICE_TEST_OWNER_WARNING=1` (read once, test only) has the first
  owner say two console warnings and one Qt warning before it names its
  socket, and the first call's caller one once its call is met. A Box is
  recomputed with an observer attached. Before: no DONE within 120 s.
  After: 6/6, the recompute in 0.73 s.
- `MeshServiceTest.testAnOwnersLinesAreHeardOnTheMainThreadInOrder`: the
  same in a console process (`Part.meshShape`, which lets the GIL go while
  it waits, so it never hung): the observer hears each line once, on the
  main thread, in order. Before: the owner's on the owner thread. After:
  passes.
- Linux only, by hand: `XDG_RUNTIME_DIR=/nonexistent/run`, the real
  trigger (oplab).

With (a) and (b), on the Mac: TestPartApp 490, BaseTests 63, FileBlobs 97,
ProxyKeptAsRead 5, TestWorkerPool 182 and the six Assembly modules that
attach observers pass; of the 46 GUI rows whose scripts attach one, plus
GuiSaveTrigger, all pass but `GuiDrainClockStep` (not run: it needs a
preloaded shim) and `GuiDrainClaimStaleness`, whose "killed" case races
a helper told to die at once: it failed 4 of 6 runs on the tests alone,
2 of 9 with (b), 4 of 10 with (a) and (b) -- the test's, not this.

## 118. An object only moved is passed there as here (register 1075, 2026-12-25)

A write to an object's `Placement` touches it and does not ask for it to be
recomputed (`Prop_NoRecompute`). A recompute here takes such an object up
all the same: it is not executed, but it is passed, and what reads it is
marked and looked at by the skip rule (sec 111), whose links find its
revision moved.

What a worker is handed (`reachOf()`: the seeds, and all that depends on
them) went by `mustRecompute()` alone, from sec 19 on. An object moved was
no seed. So what reads it was handed over only if it asked for itself, its
own `mustExecute()` looking at its link: a Boolean, an Offset, a Fillet, a
sheet, a TechDraw view do; an element, a binder, an attached sketch, a
link that takes its link's transform, a Python feature, an expression on
the placement and an assembly pulled out of its joints do not. Three ends:

- none asking: "nothing to recompute". A client then recomputes here, so
  the window waited for it;
- one asking: its job was made and put in, and the put-in, a recompute
  here of what was handed over, passed the moved object on its way. The
  others were left as they were, touched, the moved one clean, until the
  next recompute, and nothing said so;
- `expectedSeconds()`, `risky()` and the hand-over of sec 37 ask
  `reachOf()` too. The recompute of a move was expected to take no time,
  so it was made here; and one reaching an object that had crashed a
  worker was not seen to, and that object was executed in this process.

The rule is one function now, `DocumentObject::isDueForRecompute()`:
touched, or to be recomputed, and not frozen. `Document::recompute()` takes
an object up by it, and `reachOf()` has its seeds by it.

A job says which of its objects are only passed (`passed`, beside `touched`
and `forced`). A copy opened from the file restores an object saved touched
as one to be recomputed, every property touched, and would make it for
nothing: its properties are marked as they are here, and it is not marked
to be made.

**What waits.** A document opened with its recompute put off holds objects
to be recomputed. The recompute at the end of an edit is one of the whole
document, here and by a worker, and takes them along as it did; an undo's
names its objects (register 980) and is not one of these. A worker makes
the same set as a recompute here, tested.

**When it is asked.** At the end of an edit (the property editor's, a
PartDesign panel's, a sketch's), at Refresh, and for the recompute offered
at an opening. Not as a placement is written: fifty writes start no job.
On a real document of 686 objects, each of the 255 that can be moved alone
moved in turn, the edit was long enough for a worker (0.5 s expected, the
default) for 203 before and 204 after: in it nearly every move reaches
something that asked for itself.

Tests: `TestWorkerRecompute.testWhatReadsAMovedObjectIsMadeByTheWorker`,
`testAMovedObjectsReadersAreMadeWithThoseThatAsk`,
`testWhatMovesNothingIsNothingToRecompute`,
`testAMovesRecomputeTakesWhatWaitsAsHereAndNoMore`,
`testWhatReadsAMovedObjectIsCountedInTheTimeExpected`,
`testAMoveReachingWhatCrashedIsAWorkersFirst`;
`AssemblyTests.TestWorkerCatchUp.testAPartPulledAwayComesBackByAWorkerAsHere`;
`GuiEditRecomputeByWorker`.

## 119. A worker opens no file the document links to (register 1083, 2026-12-25)

A document that links to another open one has no workers: `copyDirectory()`
refuses ("the document links to others, which a worker would not find"),
and the client recomputes here. The rule counts open documents. A link
whose file is not open -- closed by the user, or gone -- is broken here,
and such a document does get a copy. What the worker made of the link hung
on how the copy came to it:

- the version read from this process's store, or from the project written
  of it (sec 3, 21): the document made for it had no file, so a link could
  not say its file from it, was left empty, and its error had no name in
  it ("Link broken!"). One that names its file by the full path needs no
  file of its document's: it did find it, and opened it, with the log on;
- a copy saved, which is taken where the log is off or a transaction is
  open: its links were written by the way from the copy's folder (register
  1069), so they did find the file, and `openDocument()` opened it. What
  reads the link was made of a file not open here, and put in with no
  error, while the link said it links to nothing. With the file gone, the
  error named it by a way from the worker's folder.

Now:

- in a worker, `Application::addPendingDocument()`, through which a link
  asks for its file, opens nothing (`WorkerPool::serving()`). A script that
  opens a document itself is not touched by it;
- a copy saved for the workers keeps the links' ways as the document has
  them (`CopyWaysKept`);
- a copy read as a version has a file name of its own, in the worker's
  folder, where no file is: its links keep object and file.

So by a worker as here: the link in error, with object and file as the
document names them; what reads it left on its shape, touched. With the
file open again the document has no workers, and the recompute here makes
all of it right.

Test: `TestWorkerRecompute.testAWorkerOpensNoFileTheDocumentLinksTo`, the
file beside the document and in a folder below, closed and gone, with the
log on, off, and with a step open, twelve cases; and a link by full path,
its file closed, in each of the three. Each by a worker and here.

That a document with links to open files has no workers at all is left as
it is (register 1084).

## 120. A paste ends as an edit does (register 1003, 2026-12-25)

A copy is written with no names of its elements, and a shape read so is
marked for the recompute that names it again: what a paste brings waits.
The paste makes it (`Gui::makePasted`), inside its own step: left to the
user's next recompute, a document saved before that asked at its next open
to be recomputed "for migration purpose". Only what was pasted, and what
it needs among itself (`Document::recomputeAlone`): what waited before the
paste waits after it. So do Duplicate Selection and the tree's drop with
copy. `Document.copyObject` from a script stays as it was: a script says
itself when to recompute.

Made always in this process, that would be a recompute around the workers,
which are there for one that is long and for one that may crash (sec 28,
34). A copy has no time of its own and no past; its originals say both
(`Gui::pastedAreForWorkers`, the originals found by the stream's source
document and its ids):

- one original crashed a worker, or is reached by one that did: a
  worker's, however short, and with the workers busy too. Not taken by a
  worker it is not made here: it stays marked, with a warning;
- one original alone took RecomputeEditSeconds (0.5 s) when last made
  (`WorkerRecompute::tookSeconds`): a worker's;
- all of them together took four times that: a worker's;
- else made here. Many short ones between the two are cheaper here: 200
  boxes take 1.4 s made here, and a hand-over costs the window more than
  that (below).

**The hand-over waits for the step.** A command holds the commit of what
it opens to its own end (`App::AutoTransaction` in `Command::_invoke`):
`commitTransaction()` inside the paste closes nothing. The workers' copy
of the document is a version of the log only between steps
(`Document::_snapshotToLog` gives none with a step open); with one open
`WorkerPool::takeCopy` saves the document whole, on this thread, and each
worker opens it whole. Handed over inside the command, a paste of 200
boxes kept the window 4.5 s, 3.8 s of it that save, and every later paste
1.2 s, its worker 3.6 s more to open the copy. `Gui::handPastedOver`
therefore keeps what is a worker's, by object id, and hands it over from
the event loop, once the command is back and its step closed, as the
property editor hands an edit over after closing its own:

- what is undone until then is gone, and not handed over; nothing of a
  document closed until then;
- where a script recomputed meanwhile, nothing waits and nothing is
  handed over;
- called from an event loop that a recompute or an undo pumps, it waits
  for the document to be free;
- a paste that comes before the hand-over -- a macro's next line -- is
  made here by `makePasted()`, as it is with the workers busy.

The worker's result is put in as a recompute after the step of the paste
and goes into that step: one undo for the paste and what was made of it.
With two pastes and no event between them, the first copy's result comes
after the second paste's step and goes into that one; undoing the second
paste leaves the first copy marked again.

**What it costs now** (one box, a lead): the paste of 200 boxes is back in
0.7 s, the hand-over from the loop then takes 1.5 s, 2.5 s for the first;
the worker moves along the log in 0.5 s. Of the hand-over, 0.5 to 1.0 s
is the log's own thread still writing the row of the paste, which the
version waits for, and 0.7 to 0.9 s the version of 200 new objects. An
edit's row is one property, and its hand-over 0.2 to 0.35 s.

**Left open.** Handing over only once the log's thread has written the
row of the paste, asked from the event loop and not waited for, would
take the first of those off the window. Not done: the rule above keeps
the many short ones, which are what makes the row large, out of the
hand-over.

**Not driven by a test.** The tree's drop with copy: the tree refuses a
drop that no drag of its own began.

Tests: `GuiPasteMakesWhatItPasted`, `GuiPasteByWorker`.

## 121. What crashed a worker is not made here by another road (register 1089, 2026-12-25)

What is kept of an object that crashed a worker -- refused on what it reads
now, here and there (sec 34); a worker's first once it is tried again, until
a worker has made it Workers/RiskyClearAfter times (sec 37, 56) -- is kept by
the object's name, per document, and the two hooks of a recompute here ask
by that name (`refuseCrashed`, `handOverRisky`). Two ways led around it:

- **a copy.** It reads what its original read, under another name. Nothing
  was kept of it. A script's `Document.copyObject` and a recompute executed
  the copy in this process; so did a paste with RecomputeEdits off, and a
  paste that no worker took and a recompute here after it;
- **an undo.** The record was dropped with the object deleted. An undo
  brings the same object back, under its id and its name, and the next
  recompute executed it here.

**A copy.** Every copy is made of a stream: `Document::exportObjects()`
writes it and `importObjects()` reads it -- `copyObject()` (so the tree's
drop with copy, a link's copy on change), `importLinks()`, Duplicate
Selection, the clipboard. The stream says, on an object's element, what is
kept of it (`WorkerCrash`, the bits of `WorkerRecompute::crashRecord()`),
and the import, once it is over and its clashes are settled, gives the new
object the same in its own document's record
(`WorkerRecompute::inheritCrashRecord()`): after the import, since an
object's own restore is a change of it, which lifts a refusal. A copy
assigned to a live object is gone, and that object keeps its own.

- the copy of a refused one is refused as it is, in an error that says it
  is a copy of one that crashed a worker. No worker is crashed again to
  learn it;
- changed by hand, it is tried again as its original is: by a worker first;
- it is trusted after RiskyClearAfter makes by a worker of its own: the
  original's count is not the copy's.

The attribute is written by `exportObjects()` alone, never by a save: the
record is this run's and no file a user keeps holds it. None of the callers
of `exportObjects()` writes such a file. A copy pasted in another run of
the program, from a clipboard that outlived the first, carries the record
in: it costs a worker's try, no more.

**An undo.** What is kept of an object deleted is put aside under its id.
The object added again under that id and name -- an undo of the delete, a
redo of the paste that made it -- is known as it was, a refused one in its
error again.

**A copy left its original to be tried again.** `exportObjects()` writes
the id an object is known by onto the original (`carryObjectUid`, the
`_ObjectUUID` property): the document's bookkeeping, in the file and in no
step. The handler that lifts a refusal once the object, or what it reads,
is changed by hand (sec 34) took any write that changes the file, so every
copy lifted its original's refusal. It asks for a write that is in a step
too (`WriteEffect::Undo`).

**Several to be tried again (sec 37).** A recompute asked here that
reaches an object to be tried again is handed to a worker first, and was
handed over once: its worker dead in one such object, that one was refused
and the recompute here executed the others, which no worker had tried. Any
edit of what two crashed objects read did it; a copy beside its original
made it likely. `handOverRisky()` hands the recompute over again for as
long as a try refused one more object and the recompute still reaches one
to be tried: each try leaves one fewer. `Info::handedOver` counts the
recompute once.

**A death at no object.** A worker that dies making such a set, at no
object that is known -- between two objects, in the job's own code, ended
from outside -- was put down to nothing, and the recompute here made the
set itself: the one moment it should not. The objects it reaches that are
to be tried again are not executed here this time (`State::held`): they
stay to be recomputed, in an error that says a worker died over the set
and at which object is not known; the rest is made here; the next
recompute is a worker's to try. Nothing is kept of it past the recompute.

**A job that takes too long.** A recompute handed over that is not back
in its bound is ended, and the object its worker was in is left in the
error that says so (sec 37). What else it reaches that was to be tried
again never came back, made there or not: it is not known to have crashed
again, and is held back in the same way, in an error that says the time
was up before it came back.

As before: with no worker to be had -- the pool not supported, its workers
gone three times before one had the job ("the workers exited") -- the
recompute is made here, as sec 37 says.

**Not kept.** Over a save and an opening nothing is kept, of an original
or of a copy: the record is in memory, by document. A file saved with an
object left in the crash's error opens with it in that error and touched;
the recompute offered at the opening is a worker's.

Tests: `TestWorkerRecompute.testACopyOfWhatCrashedAWorkerIsRefusedAsItIs`,
`testACopyOfWhatIsTriedAgainIsAWorkersFirstUntilMadeWell`,
`testACopyInAnotherDocumentTakesTheCrashWithIt`,
`testWhatCrashedComesBackFromADeleteAsItWas`,
`testWhatNeverCrashedIsCopiedWithNoRecord`,
`testACopyLeavesItsOriginalRefused`,
`testTwoThatCrashedTriedAgainTogetherAreBothAWorkersFirst`,
`testADeathAtNoObjectLeavesWhatCrashedBeforeUnmadeHere`,
`testWhatIsLeftUntriedWhenAHandOverTakesTooLongIsNotMadeHere`,
`testTheChangeThatCrashedUndoneIsTriedAgain`;
`GuiPasteByWorker`.

## 122. Two clocks, kept apart (register 1086, 2026-12-25)

Whether the recompute an edit calls for is a worker's turns on what it is
expected to take HERE (sec 28): at RecomputeEditSeconds or more, a worker's.
The record held one number for each object. A recompute here wrote what the
object took here, its views and all -- the time from the object before it.
A worker's result put in wrote the worker's seconds for its `execute()` over
that. They are two clocks: 200 boxes take 1.4 s here and 0.25 s of
`execute()`, the rest being what this process adds, their views most of it.
So an edit of them went to a worker; after the put-in they were expected to
take nothing; the next edit was made here, the window waiting 1.5 s, which
wrote the long time again; and the one after it went to a worker. Measured:
worker, here, worker.

The record keeps them apart now (`Times` in `WorkerRecompute.cpp`):

- `seconds`: what the object's recompute took in this process when it was
  last made here, and `executeHere`, its `execute()` alone: without what
  its observers took in it (below);
- `worker`: what a worker's `execute()` took, written by a put-in; and
  which of the two is the newer.

**What it would take here** (`expectedSeconds()`, `tookSeconds()`: the
edit's question, a paste's, the wait a hand-over is given): what it took
here, while that is the newest. Made by a worker since: the worker's
`execute()` plus what this process added to its own `execute()` the last
time. That keeps what costs here and not in `execute()` at what it costs
here; an object that got slow is expected to be slow; and one that got fast
is expected to be fast, and is made here again -- kept at what it took when
last made here, it would be a worker's for ever, and never measured here
again.

**What this process adds.** Most of it is inside `execute()`: a view is
brought up to date as each property is written, by the observers of that
write, and a worker has none. `Document::recompute()` stands a
`WorkerRecompute::ObserverClock` around an object's `execute()`, and
`DocumentObject::onChanged()` tells it what the observers of a write took
(`Document::signalChangedObject` and the object's own `signalChanged`; the
outermost write only, one written from inside an observer is in its time
already). `executeHere` is the `execute()` less that. The rest, what comes
between two objects' `execute()`, is in `seconds` as it was. A clock is
read only while an `execute()` is timed, and only once the times are
tracked (`trackTimes()`).

A first version took `execute()` as it was timed, observers and all: in
the window that is nearly all of `seconds`, nothing was left to add, and
eight edits in a row still went worker, here, worker, here.

**What a worker takes over it** (the splits, secs 42, 44): the worker's
own measure where it is the newer, else the `execute()` alone here.

Two edges, each wrong once and right after:

- an object never made here -- pasted and made by a worker, or made by a
  worker at an opening -- counts for the worker's `execute()` alone, less
  than it would take here. Judged short for it, it is made here, and what
  it takes here is known from then;
- an object whose views were not drawn when it was last made here, hidden
  then and shown now: what this process added was small then. The same:
  judged short once, made here, and right after.

An object executed here inside a put-in (the worker left it to this
process) is noted with what its `execute()` took there, observers and all,
as before: the time between two objects is not noted in a put-in, and
what of it was the `execute()` alone is not told apart.

Tests: `TestWorkerRecompute.testWhatAWorkerMadeIsExpectedToTakeHereWhatItTookHere`,
`testWhatCostsHereAfterExecuteIsExpectedToTakeHereWhatItTookHere`,
`testWhatCostsHereAndGotSlowInAWorkerIsExpectedToTakeBoth`,
`testWhatGotFastInAWorkerIsExpectedToBeFastHere`,
`testWhatGotSlowInAWorkerIsExpectedToBeSlowHere`.

## 123. An annotation is made here (register 1135, 2026-12-25)

A 3D annotation beside a part a worker recomputed showed its old number. A
solid 40 long with a width on it, its length set to 60 and made by a
worker: `Nominal` and `EquivalentText` said 60, the drawing in the 3D view
said 40, at the old width, until the annotation was made again. The drawing
(`Presentation`) is made of the rest and is not saved (`Prop_Transient`): a
worker does not send it, and nothing made it here. And the annotation no
longer followed its part: its `Plane` put in was a write like the user's,
which turns `AutoPlace` off -- in the document, so that it stayed.

Where the annotation alone changed, the worker's copy laid it out as it was
opened (`Callout::onDocumentRestored()`): its execute() then changed
nothing, and nothing came back.

`WorkerRecompute::makeHere(type)`: a module says of its own types, as it is
loaded, that they are made in the asking process, as `RecomputeHereTypes`
does by name for the user. PMI says it of `PMI::Annotation`. The worker makes
them too, for what reads them there, and does not send them; here each is
executed in its place in the order of the recompute, on the values put in.

A crash stays the worker's. What the asking process makes itself, for what
reads it, the worker executes first, and it did not say so (`at`, sec 34):
its death there was put down to no object, or to the one before, and the
crashing one was executed here next. It says so now, for whatever is made
here: an annotation, a TechDraw view whose projection is not stored, a type
of `RecomputeHereTypes`. An annotation that crashes a worker is left in an
error and not executed here. One in no annotation set, which nothing reads,
is not executed in the worker: it is made here alone, untried.

A trap for whoever writes the next class: what goes back is what an
execute() CHANGED in the worker's copy. A property that is worked out as a
file opens (`onDocumentRestored()`, a restore's migration) is new in the copy
before the execute() runs, which then changes nothing: the old value stays
here, until a recompute here or the next opening. An old file's Body never
recomputed since it was opened shows it with its looks.

Not taken: sending the drawing with `Prop_WorkerResult` (sec 114). The
write that changes nothing and the plane taken for the user's would each
have wanted a rule of their own, for objects that take a millisecond.

Tests: `PMITests.TestModel.TestByAWorker`.

## 124. What execute() shows and no save writes comes back (register 1137, 2026-12-25)

A property marked `Prop_Transient` is not in a file because the file would
hold it twice or for nothing, not because each process makes it for itself.
Written by an execute() in a worker it was not sent, and here it stayed as
the last recompute here had left it:

- the `Shape` of Draft's array by links, transient so that a file does not
  hold every copy: the base shortened from 10 to 9.5, the array drawn right,
  its Shape the old one (register 1145). So was what read it here next: a
  cut of the array whose tool was then changed was made of the old one, and
  saved; Part's export of the array to STEP, BREP and IGES;
- `ToolShape` of a PartDesign boolean, which its preview shows.

`FailedEdges` and `FailedShape` of a fillet or a chamfer, which edges were left
out, are in no file at all (`Prop_NoPersist`): empty after a worker, so that
the panel had none to mark. They are what execute() leaves beside the design,
and are `Prop_WorkerResult` now (sec 114).

`goesBack()` in `WorkerRecompute.cpp`: what an execute() wrote goes back
unless it is `Prop_NoPersist` (a cache, each process's own) or a name kept for
upstream (`Property::Legacy`). `_GroupTouched` and `_LinkTouched` hold no value
and stay: they are touched to tell that a member changed, which its own
put-in tells. One that the execute() added itself and that is
not saved is not sent: nothing here is told to add it.

Found by opening the documents ten modules' tests leave twice, making the same
edits in one by a worker and in the other here, and comparing every property.

Tests: `TestWorkerRecompute.testWhatExecuteShowsAndNoSaveWritesComesBack`,
`testTheEdgesAChamferFailedAtComeBack`, `testABooleansToolsComeBack`,
`testAnArrayOfLinksHasItsNewShape`.

## 125. What a put-in leaves due is made after it (register 1147, 2026-12-25)

A drawing of an exploded view showed the old part after a worker's
recompute, marked for recompute. Such a view depends on its steps, not on
the parts it shows: an observer of `signalRecomputedObject` asks for what draws
it when its assembly was recomputed (`registerExplodeTrack()`,
docs/AssemblyExplode.md sec 8). A recompute here goes over the whole document,
and executes what is asked for so in the same pass or in its second. A
worker's job is of the objects found due before it, and its put-in is a
recompute of those: the drawing, asked for by that put-in, was in neither.

`apply()` hands over again what its put-in left touched that was not before
and was not of the job: once after each recompute a client asked for, the
client's wait going on. What the job's execute()s asked for in the worker
themselves comes with its result (`due`), and is asked for here. Only of a
recompute of the whole document: one of objects named leaves the rest due
here as well. Two that ask for each other are made once more, and what is due
then stays marked, as after the two passes of a recompute here. It is put in
where any worker's result is: into the step of the change, or, where the user
has begun another meanwhile, into that one; undone with it, what it made is
marked.

Tests: `AssemblyTests.TestExplodedView.TestExplodedViewAtSteps.testDrawnAgainAfterAWorker`,
`TestWorkerRecompute.testWhatAPutInLeavesDueIsMadeAfterItOnce`,
`testWhatIsMadeAfterAPutInGoesWhereAnyResultGoes`.

## 126. The mesh helpers leave the machine its memory (register 1201, 2026-12-26)

A plate of 3000 holes at a deviation of 0.02 and an angle of 2 degrees, and
four shapes more, grew three helpers to 9.0, 5.6 and 5.3 GB beside the
program's 2.6; `systemd-oomd` ended the user's session with it, and the other
programs open in it. The floor there was (`LevelMemoryFloorMB`, a sixteenth of
the memory and 512 MB at least) kept a finer mesh from being started; nothing
looked at what a helper grew to, and neither the pre-mesh nor a view's own build
asked at all.

Measured, one helper alone: memory grows by 0.4 to 0.6 GB a second. A plate of
200 faces at 0.05 mm and 0.1 rad takes 330 MB, one of 326 faces at 0.02 mm and
0.035 rad 3.6 GB in 55 s, one of 1006 faces at 0.05 mm and 0.1 rad 4.1 GB in 62 s:
the size of a request says little of it.

`ServiceWorkers`, so for every caller:

- **While calls are out**, the owners' threads look at the memory: the machine's
  and, on Linux, that of each control group this process is in
  (`Base::availableMemory()`), and each helper's own (`Base::processMemory()`).
  Every second at most, and down to 0.05 s the less there is over the floor. Under
  the floor -- or under twice the floor with the system saying "critically low" --
  the helper that grew the most over its call is ended, then it is looked at again.
  Where the helpers' growth is small another program has the memory, and none is
  ended.
- **Before a call goes out** beside others there must be room for it: 64 MB for a
  small request, 512 MB for one past 64 KB (some 85 faces; less for one of flat faces,
  sec 126.1), and what the others may still take of theirs. Without it the call waits. The only call never does: nothing would make
  the room, and an ordinary part takes little. Nor does one from the application's
  thread or with Python's lock: it goes at once, and the looks are what bounds it.
- **The reply says `noMemory`**, not `died`. So does that of a helper killed from
  outside (SIGKILL: the kernel, for its memory) or out of memory in itself. The
  helpers ask the kernel to be taken before the program (`oom_score_adj`).

`Part::meshShape()` keeps the ask, not the shape: the same deviation and angle or a
finer one is refused at once until there is half as much room again as it had; a
coarser one is made. Before, a helper killed for its memory was taken for one the
shape had crashed, and the shape was refused at every deviation for the rest of the
session. A view shows such a shape at the ladder's coarsest mesh, the report view
says so once a session, and a level's build that was not made is no longer landed
as if it had been (`meshForLevel()` dropped the answer).

Only what is drawn may be coarser than asked: for what somebody asked for see sec
127. A recompute worker is not ended for its memory: it counts in what is taken.
Known besides: OCCT's
mesher takes a failed allocation for a face it could not mesh
(`BRepMesh_BaseMeshAlgo`), so where the system refuses memory rather than
overcommit it, a face can come back without a mesh and nothing says why.

`FC_TEST_HELPER_ROOM_MB` has the helpers live as in a machine with that much free.
Tests: `MeshServiceTest` (`testAMeshThatTakesTheFreeMemoryIsEnded`,
`testLargeMeshesWaitForRoomBesideEachOther`,
`testTheApplicationsThreadDoesNotWaitForRoom`, `testASmallMachineDrawsOrdinaryParts`,
`testWhatIsNoPictureIsNeverCoarser`,
`testAShapeWhoseHelperRanOutOfMemoryIsMadeCoarser`,
`testTheSameAskIsNotMadeAgainAfterItRanOutOfMemory`), `GroupMemoryTest`,
`tests/gui/meshes-keep-to-the-memory.py`, `tests/gui/level-mesh-not-made.py`.

### 126.1 What a flat shape takes (register 1310, 2026-12-28)

With 1.7 GB over the floor, 512 MB a call lets three go out at once. Opening two
documents of many solids of 992 flat faces each on a Mac of 8 GB, 14 to 18 of
the later one's 20 calls waited, and the document behind went ahead of the one
in front in 10 openings of 10; the helpers held 410 MB together.

Measured there (Apple M2, OCCT 8.0.1), one helper by itself: the most it held over
the call, less what it stood at before.

Of a shape with a curved face nothing sent tells it. A plate with 194 round holes,
148 KB sent, takes 64, 173 and 933 MB from coarse to fine; one with 1000, 755 KB,
511 and 1799 MB, and at the finest it was ended at 5.8 GB; `terrain.brep`, 2.5 MB,
919 MB, and at a tenth of that deviation it was ended at 6.1 GB. These stay at
512 MB.

Of flat faces with straight edges alone the mesh takes the same at any deviation
and angle (tried from a view's to a hundredth of it):

| shape | edges | most on a face | sent, KB | held, MB | KB an edge | reckoned, MB |
|---|---:|---:|---:|---:|---:|---:|
| prism of 100 sides | 300 | 100 | 46 | 12 | 41 | 64 |
| prism of 990 sides | 2970 | 990 | 450 | 110 | 38 | 313 |
| star of 990 corners, extruded | 2970 | 990 | 450 | 113 | 39 | 313 |
| 1800 triangles, a face each | 5400 | 3 | 1132 | 138 | 26 | 276 |
| 500 boxes | 6000 | 4 | 2223 | 228 | 39 | 307 |
| prism of 4000 sides | 12000 | 4000 | 1887 | 487 | 42 | 512 |
| 100 prisms of 990 sides | 297000 | 990 | 96830 | 11431 | 39 | 512 |
| comb of 247 teeth, 100 long | 2970 | 990 | 450 | 156 | 54 | 313 |
| the same, 10000 long | 2970 | 990 | 450 | 237 | 82 | 313 |
| one face of needles | 250 | 250 | 40 | 10 | 41 | 64 |
| one face of needles | 500 | 500 | 80 | 41 | 84 | 66 |
| one face of needles | 990 | 990 | 158 | 161 | 167 | 212 |
| two such faces | 1980 | 990 | 437 | 322 | 167 | 262 |
| five such faces | 4950 | 990 | 1094 | 792 | 164 | 414 |

So `Part::meshReserve()` reckons such a shape at 52.5 KB an edge -- the 42 of the
ordinary ones and a quarter more -- and 172 bytes times the square of the edges of
the face that has the most, which is what one face of needles takes while it is
meshed; 64 MB at least, 512 MB at most. A curved face or edge anywhere, or a
surface that is flat but no plane, and it is 512 MB.

It is no bound. A helper meshes several faces at once, and several faces of needles
in one shape take more than is reckoned: 6 of the 49 flat shapes measured, by 1.13
to 1.91 times. The 512 MB were none either (the 100 prisms: 22 times). The room a
call waits for only ever became less, and the looks at the helpers are what bounds
them.

The two documents of above, with 2.0 to 2.3 GB free: 11 to 16 of the 20 calls
waited, and the one in front was filled in first in 6 openings of 6, after 1.65 to
1.83 s where the other took 2.09 to 2.23.

Of a shape so large that it comes to 512 MB no more is looked at than it takes to
come to that: the asking took 0.7 ms for the prism of 990 sides and 1.5 ms for the
100 of them, whose mesh takes 19.6 s.
Python's door is `Part.meshReserve(shape)`. Tests: `MeshServiceTest`
(`testFlatShapesGoBesideEachOther`, `testFlatShapesWaitWhereThereIsNoRoomForBoth`,
`testWhatAMeshIsReckonedToTake`), `tests/gui/hold-per-document.py`.

## 127. What somebody asked for is that, or an error (register 1203, 2026-12-26)

An export, `tessellate()`, a mesh made of a shape and its Inventor text were meshed
in this process, as fine as asked and with nothing to bound it: a sphere of 10 mm at
0.002 mm takes 1 GB, and a file of such parts took the program with it, or the
session. Their mesher now runs in the helpers of secs 65 and 126, by
`Part::meshShapeExactly()`. What is its own beside a view's `meshShape()`:

- **It is as fine as asked, or there is an error**: `Base::MemoryException` where
  there is not the memory, `Base::CADKernelError` where the mesher crashed on the
  shape, `Base::AbortException` where the application is closing. It is not meshed
  here instead then. The triangles are those the mesher makes here, to the last.
- It has no time limit (`MeshTimeout` is a view's), and is tried whatever was
  refused before.
- `ServiceWorkers::Need::Whole`: it waits for room on any thread. The helper that
  grew the most is ended whoever it works for; one of these that was ended beside
  others is made once more when no other is out, and nothing that can wait goes out
  beside it.
- `Mesh.export` writes nothing where one object cannot be meshed, and names it. The
  file that was there stays.

**Python's lock is let go while a helper meshes**, and was not before: another
thread can change or remove the object meanwhile, or close its document. So a caller
meshes a handle of its own and reads nothing of the object after.
`Mesh::Exporter::prepare()` takes all it needs of the document before the first mesh.
No event loop runs meanwhile.

**Meshed here, with nothing to bound it:**

- a shape without a face, or of flat faces and straight edges alone, no face with
  more than 1000: its triangles are of its corners, whatever the deviation. Past that
  the corners take it: 8 MB for a face of 1000, 120 MB for one of 4000, 1.3 GB for
  one of 10000;
- all of them with `MeshInWorker` off, in the browser, and where no helper can be had;
- in a console with no Qt application (sec 113). One made for a tessellation would be
  in the way of the script's own; `FreeCAD.ensureCoreApplication()` called first has
  them made by helpers;
- in a recompute worker, which starts no processes of its own. What it meshes for a
  view of the program (`captureMeshed`) is made there too.

**An export made by a worker** (sec 24), which File > Export of a mesh file is unless
set off, is not among them: the job has helpers of the worker's own
(`ServiceWorkers::setForAnExport()`), one as its shapes are meshed one after another,
ended with the job. Its error is the job's, in the "Export failed" box; the worker
lives. The guards of the program and of the worker each end the largest of their own:
both may end one where one would have done.

A helper ends within a second or so of its parent, the program or that worker, in the
middle of a mesh too (`WorkerPool::endWithTheParent()`, Linux and macOS): it read the
socket's end between two calls only, and went on for as long as its mesh took.

Not of these callers, as their deviation is their own and not the user's: the
projections of TechDraw and Drawing, TechDraw's shaded view, Fluid's cells, Assembly's
contact, a sketch's external geometry, PMI's callouts and their STEP export. Netgen and
Mefisto are meshers of their own.

The mesher's progress object does not do as a brake for those meshed here. On a plate
with 320 round holes it is not asked for 35 s and more: stopped at 300 MB, the mesh
still took 3.6 GB. On a sphere it stops at once, and leaves the triangles made so far
on the shape, which look like a mesh.

A call costs 0.3 to 0.4 ms more than one made here.

Tests: `MeshServiceTest` (`testWhatIsAskedForIsMadeByAHelperToTheLastTriangle`,
`testFlatShapesOfStraightEdgesAreMeshedHere`,
`testAnAskTooFineForTheMemoryIsAnErrorInWords`,
`testAnExportOfManyOneTooFineWritesNothingAndNamesIt`,
`testOneEndedBesideAnotherIsMadeOnceMoreByItself`,
`testItIsNotGivenUpForTheTimeItTakes`, `testACrashInTheMesherIsAnError`,
`testTheObjectGoesWhileItIsMeshed`, `testAProgramThatIsClosingDoesNotMeshOnHere`,
`testWithTheHelpersOffItIsMadeHereAsBefore`,
`testAConsoleWithNoApplicationMeshesHereAndMakesNone`,
`testARecomputeWorkerStartsNoHelpers`, `testAHelperInALongMeshGoesWithItsProgram`),
`TestWorkerExport` (`testAnExportTooFineForTheMemoryIsAnErrorInWords`,
`testAnExportsHelperGoesWithItsWorker`), `tests/gui/export-too-fine.py`.

## 128. An export is of the shape alone (register 1218, 2026-12-27)

The mesher keeps a mesh that is there when that was made for no more than 1.1 times
the deflection asked (`BRepMesh_Deflection::IsConsistent`); the angle is not compared.
So what an export wrote went by what had been meshed before. At 0.05 mm, triangles and
the greatest distance from the true surface, in mm:

| exported | ball of 10 mm | box, edges rounded by 3 mm |
| --- | --- | --- |
| before the view had meshed it | 8000, 0.026 | 9452, 0.003 |
| after the view had | 2554, 0.080 | 956, 0.037 |
| after a finer view | 10106, 0.021 | 3676, 0.008 |
| by a worker, whose copy has no mesh | 8000, 0.026 | 9452, 0.003 |
| by a worker, after an export at 0.002 mm | as that one | as that one |

And the export's own mesh stayed on the document's shape, or was taken from it:
MeshPart's mesher cleaned the shape it was given, and the view's mesh with it.

`Part::meshedCopy()` meshes a copy: the topology, in the same order, over the same
geometry, with no mesh. A face that has a triangulation and no surface keeps that. In
use by `Mesh.export` and Mesh_FromGeometry (`ComplexGeoData::getFaces()` with
`FreshFaces`), `exportStl()` and MeshPart's standard mesher. A refusal for the memory
is noted of the shape itself, for its views.

Not by `tessellate()`: scripts call it again and again on one shape, and the second
call takes no time as it is. Its doc says how to have a fresh mesh.

Cost, plates with round holes at 0.05 mm: the copy takes 1 ms for 54 faces, 30 ms for
1206. No more than that where the view's mesh is coarser than asked, as it was for each
of these. Where a mesh as fine is there already, the meshing: 0.7 s -> 21 s for 1206
faces, with 8 times the triangles.

A mesh made fresh can be more than the deflection off too: up to twice for a ball
(register 1219, the kernel's).

Tests: `MeshServiceTest` (`testAnExportIsTheSameWhateverWasMeshedBefore`,
`testAnExportLeavesNoMeshOnTheShape`, `testAnExportIsWithinItsDeviation`,
`testTwoLinksToOnePartAreMeshedOnce`, `testTheGroupsOfFacesAreTheShapesFaces`),
`TestWorkerExport.testAnExportIsTheSameAfterAFinerOne`,
`tests/gui/export-after-the-view.py`.

## 129. A part's list of what it exports is the window's (register 1286, 2026-12-28)

Which children of an App::Part are in its shape is said by `_ExportChildren`. The
window builds it from what each child's view provider claims. A worker has no view
providers: as its copy was restored, and each time the part was recomputed there, it
built the list anew by the rule of the console program, which takes a link that is not
Global for a claim. A solid a Draft dimension or label links, or a script's object with
a plain link, or the group of its supplemental geometry, was out of its part. A
compound, a cut or a drawing of the part came back from the worker without that solid,
with no message. `Std_Refresh` hands its recompute to a worker by default.

Measured in the window program, a part of one box and one such object, the compound of
the part: 6 faces made here, 0 by the worker. The same with a Draft clone or array, a
binder, a sketch on a face, a datum plane, an App::Link, a mirroring: these have a view
provider that claims as the link says, or link otherwise.

The list in the asking process's document was never wrong, nor what a file holds of it.
The shapes made of the part were, and are saved so: they are right once recomputed.

Now:

- **A worker keeps the list it was sent**, on a new copy and on one moved along the log
  (`GeoFeatureGroupExtension::buildExport`, `sentMembers()`). It holds for the members
  it was made of. A member that something run in the worker puts in is judged there by
  the console's rule; one taken out leaves the list; the others stay as sent.
- **The list sent is up to date.** The window builds it as a member comes in or claims
  another (`Document::handleChildren3D()` after each change asks the group for its
  children, which builds what is due), so members added and a recompute asked for in one
  turn go together.
- **The console program builds its own list as before**: a file's was made by the rule of
  the version that saved it. A plain group (`App::DocumentObjectGroup`) claims its
  members only, there too, as its view provider does.

Left: in the console program, and in one that serves documents without a window, a Draft
dimension or label still takes the solid it links out of the part (register 1287).

Tests: `TestWorkerRecompute.testAWorkerKeepsThePartsListItWasSent`,
`testAMemberAWorkerAddsJoinsTheListItWasSent`,
`PartGroupModeTest.aPlainGroupClaimsItsMembersOnly`, `tests/gui/part-list-by-worker.py`.

## 130. A copy that lacks a file of the document (register 1280, 2026-12-28)

A worker recomputed from a property its copy had left with nothing, and the result was
put in: with `PreferBinary`, a compound of a box came back empty and valid. Why the file
was not there is docs/TransactionLogJournal.md sec 39.18. Whatever the cause is next time, a
worker now says so. `FileBlobManager::takeUnserved()` has the content that restores left
properties without, and which properties; one that had something to stand in for it (a
material card of the library) is not in it, nor is the file's history, which a copy never
has. The worker sends it with `ready`, as `lacks`.

The pool compares it with its own document. Where the document has the content, no job is
made on that copy: another worker would read the same one. The jobs go back `Unfit`, the
recompute is done in this process, and the report view names the property: "a worker's copy
lacks the file of Given.Shape; done in this process". Where the document has no such
content either, the worker goes on: this process would work from the same nothing, and a
document with a file gone is no reason to lose what a worker is there for.

Tests: `TestWorkerRecompute.testACopyLackingAFileOfTheDocumentIsNotWorkedOn`,
`testAFileTheDocumentLacksTooLeavesTheWorkersResult`.

## 131. One helper is woken for one call, and waits by the steady clock (register 1402, 2026-12-29)

`GuiDrainClockStep` was red: a load of 2400 solids read the time of day some 6000 times where
it may 1000 times. Nearly all of them came from the threads of the mesh helpers
(`App/ServiceWorkers.cpp`), for two reasons:

- **Every queued call woke every waiting thread**, one took it and the others went back to
  sleep.
- **Each wait of a helper past those kept has a limit**, `ServiceIdleSeconds`, and where
  libstdc++ is built without `pthread_cond_clockwait`, as conda-forge's is,
  `std::condition_variable::wait_for` makes that a time of day. It reads the clock for it, and
  with the clock set back an idle helper would be kept as much longer.

Now each thread waits on a semaphore of its own. A queued call wakes one (`callOwners()`): a
free one whose helper runs before one whose helper has ended, as sec 100 has it. Qt's
semaphore waits by the steady clock.

Measured in a console, with the shim of `drain-clock-step` counting:

| calls | before | now |
|---|---|---|
| 2400 by 8 threads | 4200 to 4700 reads of the clock | 2 to 3 |
| 1500 one at a time, 20 helpers idle | 54000 reads, 41 switches a call, 2.6 to 2.9 s of processor time here | 1 read, 3 switches a call, 0.9 to 1.0 s |

How long the calls take is the same within what they vary by. Waking one alone was not enough:
2800 to 3100 reads were left of the first row, as each call a helper takes ends a wait.

**What must still hold**, now that nobody else is awake to make it good:

- A thread told to stop, or ending its idle helper, does not take a call with it: it looks at
  the queue before each wait, one that ends its helper is not called while it does, and what
  is queued as all are stopped is answered "the helpers were stopped".
- A changed `ServiceIdleSeconds` or `ServiceWorkersKept` reaches the helpers idle already. The
  next call used to do that by waking them all; now the change itself does
  (`settingsChanged()`), with no call.

Tests: `GuiDrainClockStep`; `MeshServiceTest.testACallWakesOneHelpersThread`,
`testASettingReachesTheHelpersThatAreIdle` (both red before), `testACallIsAnsweredAsItsHelperEndsIdle`;
`ServiceWorkersTest.aCallIsAnsweredWhenTheHelpersAreStopped`.

## 132. A linked file found drops the job made without it (register 1400, 2026-12-30)

Register 1400 made a link's coming apart, as the file it names is closed, and its being found
again, as that is opened, no edit of the document the link is in. It did so by the cause of a
value the file serves late, `WriteCause::DeferredLoad`, which has no effect at all. So the pool
did not hear of it either. Its copy from the time the file was closed, with the link broken, was
taken for the document as it is: a recompute after the file was opened went to a worker (sec 119
has it refused), and what was made without the linked object was put in.

"No edit of the document" and "nothing happened" are two things. `WriteCause::LinkedFile` is the
first: of the effects of an edit it has `Dirty` only, by which the pool and a result that is held
go. Who asks `Document::writeEffects()`, and what each has of it:

| who | effect | a linked file closed or found |
|---|---|---|
| the pool's copy and its jobs | `Dirty` | out of date; a job that reads the link is dropped, by no edit |
| a result held, not put in yet | `Dirty` | dropped, by no edit |
| an object refused because it crashed a worker | `Dirty`, and `Undo` or this cause | tried again if it reads the link |
| the undo stack and the log's rows | `Step`, `Undo` | nothing: undone, it would break a link that is whole |
| the log's stored values | none of `Undo` | serialised afresh by the next version |
| a folder save | `Dirty` | the object's file is written again, as it was |
| the modified mark | `Modified` | nothing |
| an Animation that records | `Key` | nothing |

Marks of touch, the readers in other files, expressions, a cache of played frames, and what is
served to a browser hear of the change itself and do not ask for its effects.

Dropped by no edit, a job is handed over again. That is refused while the linked file is open, as
ever, and the recompute is made in this process. A file that is not the one linked to is an edit,
as before register 1400.

A link's view made late (`LinkView::onLinkedUpdateData()`) stays a `DeferredLoad`. It says that an
object is being read, not that it is another: a copy in the same document has the same value from
the same file, and a document that links to an open one has no copy.

Tests: `TestWorkerRecompute.testAFileFoundDropsTheJobMadeWithoutIt`,
`testAWorkerOpensNoFileTheDocumentLinksTo`; `WriteEffects.aLinkApartOrFoundIsNoEditButIsHeard`;
`tests/gui/late-views-are-no-change.py`.

## 133. What the copy's open made already (register 1357, 2026-12-29)

The line width of a Draft view was changed and a worker recomputed it: the view was up to
date and showed the old drawing. So did a spreadsheet's view after its text size, and a
BIM view after its line width. The copy holds the new setting and the old drawing, and a
page kept up to date draws such views as it is restored. The recompute then drew the same
again, which is no change: `PropertyString::setValue()` tells of none, the Recorder noted
none, and the old value stayed in the asking process. It is not TechDraw's alone: any
object that makes its result in `onDocumentRestored()` as well does it.

What goes back is therefore told by the value the asking process has, not only by what the
recompute changed. That value is the one read into the copy. From the moment the values of
the copy are read (`WorkerRecompute::valuesRead()`, from `Document::afterRestore()`), the
first change of each that is not a recompute's keeps it as it was (`AsRead`). When the
recompute is over, those of an executed object that differ from what was read are sent
with what its execute() wrote (`Recorder::addUntold()`).

- What the open wrote and the recompute put back is as it was read, and is not sent.
- A type that keeps no copy of its value before a change (`Property::copyBeforeChange()`:
  a shape, a file) is sent without a comparison.
- An object in error sends what its execute() wrote, no more.
- An `Input`, which no execute() writes, and a link are left out: what an open mends of
  those is the design's. So is a Python object: a Proxy often sets itself anew as it is
  restored, and the asking process has its own.
- A row of the log, as the copy moves along it, brings the asking process's own new value:
  nothing older is kept of that one.

The open draws what it drew before (sec 39 and the register's 1334 and 1337 rest on it).

Tests: `TestWorkerRecompute.testAViewsOwnSettingChangesItsDrawing`,
`testASheetsViewIsDrawnAnew`, `testWhatAnOpenMadeAlreadyComesBack`,
`testTheDrawingThatComesBackIsInTheRecomputesStep`.

## 134. A file others read is replaced at once (register 1450, 2026-12-30)

On a box under IT monitoring, saves of a document of 0.5 to 0.9 MB, one after the other,
took 10 to 27 s each, and 2 of 28 were refused: "the new file is written, but cannot take
its name". Asked of the files themselves
(`NtQueryInformationFile(FileProcessIdsUsingFileInformation)`), the holder was the monitor
each time and no process of ours. It reads a file just written for ten seconds and more,
and a script with a save's file steps and nothing else meets the same: `.TStd`, `.FCStd`,
`.zip` and `.dat` alike, with 5 s between two saves too, but not at 20 kB.

The monitor opens with every sharing, deletion as well. `MoveFileExW()` refuses to replace
a file anybody has open, shared or not, so the rename waited for the reader (sec 47) and
gave up when that took longer than the budget. Windows has a rename that does what
`rename()` does elsewhere: the readers keep the file they opened, the name is free at
once (`FileRenameInfoEx` with POSIX semantics, Windows 10 1709, NTFS). Now
`FileInfo::renameFile()` asks for that one where the ordinary one is refused and a file
is to be replaced. A reader that shares no deletion is waited for as before, and a file
that may not be written is not replaced.

Tests: `FileRetryTest.aFileItsReadersShareIsReplacedAtOnce`, `aFileNotSharedIsNotReplaced`.
