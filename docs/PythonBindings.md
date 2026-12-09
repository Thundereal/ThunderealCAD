# Python bindings: C++ exceptions at the boundary

A C++ exception must never unwind through CPython. The interpreter's frames
are C: an exception that passes them skips every Python `except` and
`finally` above it, leaves the interpreter's frame and thread state
half-unwound, and is caught -- if at all -- by whatever C++ called into
Python. From a Qt slot that is `GUIApplication::notify`: the slot's `except`
and the lines after it are skipped, "Unhandled Base::Exception caught in
GUIApplication::notify" is logged, and its report of the exception asks the
half-unwound interpreter for its frame -- which crashed with a refused
parameter read under `FC_PARAM_WORKER_STRICT` (SIGSEGV in `PyEval_GetFrame`;
on macOS the Cocoa dispatcher aborts first), and with a missing-file `Import`
happened to survive. In a macro or the console the script just stops, its
`except` never reached.

Each binding therefore turns a C++ exception into a Python one where Python
called it.

## The two kinds of binding

- **Generated** (`FooPy.xml` -> `FooPy.cpp`, `PyObjectBase`): the binding
  templates (`src/Tools/bindings/templates/templateClassPyExport.py`,
  `templateModulePyExport.py`) write a catch ladder of their own into every
  generated method: `Base::Exception` -> its own Python type
  (`getPyExceptionType()`, else `Base.FreeCADError`) with `what()` as a
  string (`e.setPyException()`), `std::exception` ->
  `Base.FreeCADError(what())`, `Py::Exception` passed on (the Python error
  is already set), anything else -> `Base.FreeCADError("Unknown C++
  exception")` unless `DONT_CATCH_CXX_EXCEPTIONS` is defined. Generated
  attribute getters and setters catch `Py::Exception` and anything else
  only, with a text of their own. `Base.FreeCADError` derives from
  `RuntimeError`. Nothing to do by hand.
- **Hand-written, `PY_TRY` / `PY_CATCH`** (`Base/PyObjectBase.h`;
  `PY_CATCH_OCC` in Part): the same ladder, except that a `Base::Exception`
  carries `getPyObject()` -- a dict with the message and `sfile`/`iline` --
  where a generated binding carries the string. That is a known
  inconsistency (below), the templates' "Please sync the following catch
  implementation with PY_CATCH" notwithstanding.
- **PyCXX** (`Py::PythonExtension<T>` types, `Py::PythonClass<T>` types,
  `Py::ExtensionModule<T>` modules, `src/CXX`): PyCXX's dispatchers catch
  its own `Py::BaseException`, and since 2026-12-09 anything else in the
  hook below. A PyCXX method may still catch what it throws (`PY_TRY` /
  `PY_CATCH` in the body, or a wrapper at registration, as `ParameterGrpPy`
  does); one that does not no longer unwinds through the interpreter. What
  the hook raises for a `Base::Exception` is what a generated binding
  raises; what a body's own `PY_CATCH` raises is `PY_CATCH`'s dict.

## ParameterGrpPy (2026-12-09)

`FreeCAD.ParamGet(...)` returns a `ParameterGrpPy`, a PyCXX type; of its 39
methods only `GetGroup` and the observer caught anything. `Import` or
`Insert` of a file that cannot be read threw `Base::FileException` straight
through the interpreter -- the caller's `except` skipped, no line after it
run, measured in FreeCADCmd; in a Qt slot the same, the slot unwound up to
`GUIApplication::notify` (above). The same for a
read refused on a worker scope under `FC_PARAM_WORKER_STRICT`
(`ParameterWorkerScope`, docs/WorkerProcess.md sec 102).

Every method is now registered through `ParameterGrpPy::guarded<&method>`:
`Py::BaseException` passed on, a `Base::Exception` raised as a generated
binding raises it (`e.setPyException()`: its own Python type, `str(e)` the
message; since 2026-12-10, before `PY_CATCH`'s dict), then `_PY_CATCH` for
the rest -- the same mapping and the same `DONT_CATCH_CXX_EXCEPTIONS` switch
as a generated binding. The method bodies are unchanged.
(`Export` to a path that cannot be written does not throw: the save says so
in the report and returns.)

Tests: `BaseTests.ParameterTestCase` --
`testImportOfAMissingFileRaisesInPython`,
`testInsertOfAMissingFileRaisesInPython` (the `except` and the line after
it both reached), `testExportToAnUnwritablePathReturns`,
`testAFailedImportShowsItsMessage` (`Import`, `Insert` and
`Manager().Import` of a missing file: `OSError`, `str(e)` the message); and
the GUI test
`GuiParamSlotRaisesInPython` (`tests/gui/param-slot-raises-in-python.py`):
a missing-file `Import` inside a timer's slot, caught there and the line
after it run, `str(e)` the message; one not caught in a slot ends as a
Python traceback, the program running on.

## The PyCXX hook (2026-12-09)

PyCXX's dispatchers -- the functions CPython calls for a PyCXX method or slot
-- caught only `Py::BaseException`. Of the 53 files that register PyCXX
methods (542 methods), 20 files (208 methods) catch nothing in the method
bodies: a `Base::Exception`, a `Standard_Failure` or a `std::exception`
thrown there went through the interpreter as `ParameterGrpPy`'s did.

Every dispatcher now has a `catch (...)` after its `catch (BaseException &)`
that calls `Py::handleUnknownException()` (declared in
`src/CXX/Python3/Extensions.hxx`, defined in `cxx_extensions.cxx`) and
returns the dispatcher's error value. The dispatchers:

- `ExtensionOldType.hxx` (`Py::PythonExtension<T>`): the method handlers
  for no arguments, arguments and keywords;
- `ExtensionType.hxx` (`Py::PythonClass<T>`): `PYCXX_NOARGS_METHOD_DECL`,
  `PYCXX_VARARGS_METHOD_DECL`, `PYCXX_KEYWORDS_METHOD_DECL`, and the type's
  `tp_init`;
- `cxx_extensions.cxx`: the slots -- print, getattr, setattr, getattro,
  setattro, rich compare, repr, str, hash, call, iter, iternext; the
  sequence slots (length, concat, repeat, item, ass_item, inplace concat,
  inplace repeat, contains), the mapping slots (length, subscript,
  ass_subscript), the unary, binary and ternary number slots, buffer get --
  and `Py::ExtensionModule`'s method handlers for no arguments, arguments
  and keywords.

Left as they are: `standard_dealloc` and `buffer_release_handler`. Both
return nothing and have no way to report an error to Python.

`handleUnknownException()` must be called inside a catch block. It calls
the handler set with `Py::setUnknownExceptionHandler()`; with none, or if
the handler sets no Python error, it raises `SystemError("unknown C++
exception")`. There is no switch for it: every build uses the bundled
`src/CXX`, and a build against another PyCXX fails to compile rather than
ship without the hook.

libFreeCADBase sets the handler from a static initialiser in
`Base/PyObjectBase.cpp`, so it is in place as soon as the library is loaded
-- in FreeCAD, in FreeCADCmd, and in a plain Python that imports FreeCAD.
The handler:

1. rethrows `Base::AccessViolation` and `Base::AbnormalProgramTermination`:
   a crash is not turned into a Python exception. They go on to
   `GUIApplication::notify` as before (on Linux the segmentation fault
   handler throws `AccessViolation` too). This rethrow is the hook's own;
   `PY_CATCH` converts them as it always has;
2. tries the converters added with `Base::addPyExceptionConverter()`. Part's
   module init adds one: a `Standard_Failure` becomes `Part.OCCError` with
   the text `PY_CATCH_OCC` gives it (the C++ type name, a space and the
   OCCT message, or "No OCCT Exception Message"). The converters are the
   hook's only; `PY_CATCH` does not use them, so a `Standard_Failure` in a
   `PY_CATCH` body is still `Base.FreeCADError(what())`;
3. where `catch (...)` also catches a structured exception -- Windows,
   Release with `FREECAD_RELEASE_SEH`, built with `/EHa`, which defines
   `FC_CATCH_ALL_SEES_SEH`
   (`cMake/FreeCAD_Helpers/SetGlobalCompilerAndLinkerSettings.cmake`) --
   rethrows an exception of no known type, which may be an access
   violation;
4. raises a `Base::Exception` as a generated binding does:
   `e.setPyException()`, its own Python type with `what()` as a string, so
   `str(e)` is the message (since 2026-12-10; before, the dict below, and
   `str(e)` its repr);
5. calls `Base::setPyExceptionFromCurrent()` for anything else.

`Base::setPyExceptionFromCurrent()` is `_PY_CATCH`'s body, moved into one
function; `_PY_CATCH(R)` is now `catch (...) { setPyExceptionFromCurrent();
R; }`. The mapping is unchanged: the hand-written form above, including
`std::bad_alloc`, which goes through the `std::exception` case to
`Base.FreeCADError("std::bad_alloc")` -- no `MemoryError`.

`DONT_CATCH_CXX_EXCEPTIONS` keeps its meaning. It is defined in
`src/FCConfig.h` under `FC_DEBUG`, i.e. in Debug builds; there
`setPyExceptionFromCurrent()` has no catch for an exception of no known
type and rethrows it, so it escapes from `PY_CATCH` and from the hook as it
always escaped from `PY_CATCH`. `FC_DEBUG` is not defined in RelWithDebInfo
or Release, the builds we test and ship: there the hook converts.

### A known inconsistency

A `Base::Exception` from a generated binding or from the hook raises its
Python type with `what()` as a string; from `PY_CATCH`, with
`getPyObject()`, a dict (`sclassname`, `sErrMsg`, `sfile`, `iline`,
`sfunction`, `swhat`, `btranslatable`, `breported`), so `str(e)` there is
the dict's repr. Making them one would change the value of every
`PY_CATCH` site's exception (877 in `src`), and is not done here.
`ParameterGrpPy`'s wrapper raises a `Base::Exception` as the hook does.

What the string gives up: when Python does not catch the error and it
comes back into C++, `Base::PyException` rebuilds what it can from the
error (`Exception::setPyObject`). From the dict it takes the throw site
and the reported flag; from a string, neither. A `Base::Exception` that
was reported where it was caught and then thrown on, through a generated
binding or the hook, so arrives unreported, and a caller that reports
the `Base::PyException` reports it a second time, as a Python traceback
after the first report. The generated bindings have always done this; the
hook does it since 2026-12-10. The type is kept either way, and
`Base::PyException` itself (a Python error carried through C++) raises
its own Python type with its traceback text, as from a generated binding.

### Tests

`tests/src/Base/PyCxxExceptions.cpp` (`PyCxxExceptions_tests_run`) throws
from a method of each kind -- old-style, new-style, a module function -- and
from a getattr slot. It checks that the Python `except` and the line after it
are reached, and the type and kind of value Python sees. It also checks that
a crash class is rethrown by the hook, and that a generated binding (the
test-only `ThrowTestPy.xml`) and `PY_CATCH` map a `Base::Exception`, a
`std::exception`, a `Py::Exception`, `std::bad_alloc` and an unknown
exception exactly as before, messages included.
`aBaseExceptionFromPyCxxShowsItsMessage`: for `Base::ValueError`,
`Base::TypeError`, `Base::FileException`, `Base::RuntimeError` and a
`Base::PyException`, each PyCXX family raises the type and `str(e)` the
generated binding raises; a slot the same. `whatComesBackIntoCxx`: the
throw site and the reported flag come back from `PY_CATCH`, not from a
generated binding or the hook.

### Local changes to `src/CXX`

The bundled PyCXX is not upstream's as it stands:

- from upstream FreeCAD: the MSVC export macros removed from the iterator
  classes (94f1534350, `Python3/Objects.hxx`); `PyCxx_ssize_t` retyped
  against MSVC warnings (60112e7618, `Config.hxx`); a MinGW/MSYS link fix
  (38b34fb26a, `Python3/Objects.hxx`); the C++20 build fix (a7e4804e52,
  `Python3/Objects.hxx`); descriptor protocol support for extension
  modules (6cb9bdd23a, `Python3/ExtensionType.hxx`); Python 3.12,
  harmonised with upstream PyCXX (a51eac816c, five files);
- ours: the macOS build fix (bee3c549a4, `Python3/Config.hxx`,
  `Python3/Objects.hxx`, `Python3/cxxsupport.cxx`), and the hook above
  (`Python3/Extensions.hxx`, `Python3/cxx_extensions.cxx`,
  `Python3/ExtensionOldType.hxx`, `Python3/ExtensionType.hxx`).

An update of PyCXX from upstream must carry these over.
