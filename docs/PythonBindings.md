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

- **Generated** (`FooPy.xml` -> `FooPy.cpp`, `PyObjectBase`): the generated
  callbacks wrap each method in `PY_TRY` / `PY_CATCH` (`Base/PyObjectBase.h`):
  `Base::Exception` -> its own Python type (`getPyExceptionType()`, else
  `Base.FreeCADError`) carrying `getPyObject()`, `std::exception` ->
  `Base.FreeCADError(what())`, `Py::Exception` passed on (the Python error
  is already set), anything else -> `Base.FreeCADError("Unknown C++
  exception")` unless `DONT_CATCH_CXX_EXCEPTIONS` is defined.
  `Base.FreeCADError` derives from `RuntimeError`. Nothing to do by hand.
- **PyCXX** (`Py::PythonExtension<T>` types, `Py::ExtensionModule<T>`
  modules, `src/CXX`): PyCXX's dispatchers catch only its own
  `Py::BaseException`. Anything else thrown by a method body goes through
  CPython. A PyCXX method must catch what it can throw -- `PY_TRY` /
  `PY_CATCH` in the body, or a wrapper at registration.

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
`Py::BaseException` passed on, then `_PY_CATCH` itself -- the same mapping
and the same `DONT_CATCH_CXX_EXCEPTIONS` switch as a generated binding. The
method bodies are unchanged.
(`Export` to a path that cannot be written does not throw: the save says so
in the report and returns.)

Tests: `BaseTests.ParameterTestCase` --
`testImportOfAMissingFileRaisesInPython`,
`testInsertOfAMissingFileRaisesInPython` (the `except` and the line after
it both reached), `testExportToAnUnwritablePathReturns`; and the GUI test
`GuiParamSlotRaisesInPython` (`tests/gui/param-slot-raises-in-python.py`):
a missing-file `Import` inside a timer's slot, caught there and the line
after it run; one not caught in a slot ends as a Python traceback, the
program running on.
