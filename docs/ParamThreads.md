# Parameters read from several threads

The generated parameter classes (`XxxParams`, written by
`src/Tools/params_utils.py` from a `XxxParams.py` table) are read from more
than the main thread: the worker pool's threads, the mesh service, a
worker process's own threads. This note says what is safe, and why.

## 1. What the parameter documents guarantee: nothing

`Base::ParameterGrp` keeps its values in a Xerces DOM and has no lock. A
`GetBool` on a handle while another thread writes any parameter of the same
manager is a data race. A global lock was considered and not taken:
observers run inside a write and call `Get*`/`Set*` again, and a main thread
that waits on a pool thread which wants a parameter would deadlock.

So **a handle read off the main thread remains a race by design.** New code
must not do it; the check that came with register entry 290 forbids literal
parameter reads outside the generated classes.

## 2. What the generated classes guarantee

Each class caches every value of its table, kept current by an observer on
its group: a write, from the class's `set` or from anywhere through the
group, updates the cache on the writing thread.

- **Scalars** (`bool`, `long`, `unsigned long`, `double`) are cached in a
  `std::atomic`. `getX()` returns the value.
- **Strings** (`std::string`, `QString`) are cached under one
  `std::shared_mutex` per class. `getX()` returns a copy, taken under the
  shared lock; the update and `setX()` assign under the exclusive lock.
- A change callback (`onXChanged`, a table entry with `on_change`) runs
  after the value is stored and outside the lock, on the writing thread.
- `getX()` returns by value. It returned `const T &` into the cache before;
  a caller that keeps a reference keeps a copy now.

Reading `getX()` from any thread is therefore safe. Writing from a thread
other than the main one is not: the write goes into the DOM (section 1).

## 3. When a class is made

Making a class reads its whole group from the DOM, so it must not first
happen on a pool thread. Every class registers with `App::ParamRegistry`
when its library loads (`Registrar`), giving the registry a function that
makes it, and the side it belongs to:

- **App side** -- every table whose module is not under a `Gui` folder. Made
  on the main thread in `App::Application::initApplication()`, as soon as
  the application object exists; the parameters were loaded before it.
- **Gui side** -- a table under a `Gui` folder, whose defaults may need the
  GUI (fonts, screens). Made in `Gui::Application`'s constructor, which runs
  after the `QApplication`. A process without a GUI (`FreeCADCmd`, a worker)
  never opens this side; such a class is made on first use, as before.

A library loaded after its side is open (a module imported later) makes its
classes at once, on the thread that loads it -- the main thread, where
modules are imported.

## 4. Regenerating the committed classes

Most `XxxParams.h/.cpp` -- and a few files that take generated code from a
table, `Mod/Spreadsheet/App/Cell.*` and `Mod/Spreadsheet/Gui/SheetTableView.*`
among them -- carry their generated text in place. Regenerate every file
with a `[[[cog` block, **each in its own Python process, run from the
file's own directory** (some blocks import their module from there):

```
R=$PWD
for f in $(git grep -l '\[\[\[cog' -- 'src/*.h' 'src/*.cpp' ':!*.cog.h' ':!*.cog.cpp'); do
    (cd "$(dirname "$f")" && "$R/.conda/run.sh" python -m cogapp -r "$(basename "$f")")
done
```

The `*.cog.h`/`*.cog.cpp` files are left out on purpose: they are templates
that `generate_from_cog()` expands into the build tree (sec 6), and carry no
output of their own. Run `cog -r` over one and it fills the template in
place -- `App/FeaturePythonHookApp.cog.h` gains 66 lines,
`Gui/FeaturePythonHookView.cog.h` 107 -- which is not staleness.

Keep each file's line endings: cog writes LF on Linux and CRLF on Windows,
whatever the file had (`Mod/Part/App/PartFeature.cpp` is CRLF). A check
that compares generated text compares it ignoring line ends.

A table that borrows entries from another takes copies
(`Mod/Part/App/PartParams.py` from `Mod/Part/Gui/PartGuiParams.py`): it
changes them for its own class, and once it changed the shared objects, so
the Gui header cogged after it in the same process lost four change
callbacks. One process per file stays the rule.

The trace comments of the generated code (`// Auto generated code
(Tools/params_utils.py:declare_begin)`) name the file and the function, not the
line: a line number changed every generated file at any edit above it.

The wholly generated `XxxParams.h/.cpp` under `src/Mod` are excluded from
pre-commit's format check (`.pre-commit-config.yaml`): the generator is what
is reviewed and formatted, and formatting its output by hand would be undone
by the next run. The files that mix generated blocks into written code stay
in the check.

**A branch that touches a generated file, rebased across a change of the
generator or of a table, regenerates with the generator it lands on, and
never resolves generated text by hand** -- a conflict in generated text is
settled by taking either side and running the loop above.

## 5. Reading a setting while it changes -- a known hazard

A setter of `ParameterGrp` emits the manager's `signalParamChanged` **first**
and notifies the group's observers after it -- the generated class among
them, whose cache is updated there -- and the group's observers are called
in no fixed order (`Base::Subject` keeps them in a `std::set`). So a
`signalParamChanged` listener that asks a generated getter for the key it
was called for gets the value from before the change, and so may an
observer of the group: the code follows the setting one change late. The
order in `Base` is left as it is -- changing it would move every listener of
the program.

The rule: **a `signalParamChanged` listener never reads a generated getter
for the key it was called for.** Code that follows a change of a class's
settings listens to the class's own signal instead -- `Signal = True` in the
table gives the class `signalParamChanged()`, emitted after its values are
current -- and reads the getters there. `App::WorkerParams` does so: the
worker pool's off switch, the standby worker, the helpers, the status bar's
worker button and the Document preferences page all listen to it, and no
reader of the group names an entry.

## 6. Classes generated at build time

`App::WorkerParams` (`src/App/WorkerParams.py`) is the first class whose
generated text is not committed: `generate_from_cog()` writes
`WorkerParams.h` and `WorkerParams.inl` into the build tree out of
`WorkerParams.cog.h` and `WorkerParams.cog.cpp`, and the committed
`WorkerParams.cpp` includes the `.inl` after the precompiled header, as a
`PyImp.cpp` includes its generated bindings. A new table is written that way;
the committed ones move over time.

The test: `tests/src/App/ParamThreads.cpp` (`ParamThreadsTest.*`).
