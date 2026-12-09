// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <new>
#include <stdexcept>
#include <string>

#include <CXX/Extensions.hxx>
#include <Base/Exception.h>
#include <Base/Interpreter.h>
#include <Base/PyObjectBase.h>

// A C++ exception must not unwind through CPython (docs/PythonBindings.md).
// PyCXX's dispatchers caught only Py::BaseException; anything else a method
// threw went through the interpreter, past the caller's except. These tests
// throw from each kind of PyCXX dispatcher -- an old-style method
// (Py::PythonExtension), a new-style method (PYCXX_VARARGS_METHOD_DECL), a
// module function (Py::ExtensionModule) and a slot (getattr) -- and from a
// generated binding and the _PY_CATCH macro, whose mapping must not change.

namespace
{

/// The C++ exception throwKind(kind) throws
void throwKind(const std::string& kind)
{
    if (kind == "base") {
        THROWM(Base::ValueError, "base")
    }
    if (kind == "basetype") {
        THROWM(Base::TypeError, "basetype")
    }
    if (kind == "basefile") {
        THROWM(Base::FileException, "basefile", "no-such-file")
    }
    if (kind == "baseruntime") {
        THROWM(Base::RuntimeError, "baseruntime")
    }
    if (kind == "reported") {
        // an exception already reported where it was caught, thrown on
        Base::ValueError e("reported");
        e.setDebugInformation(__FILE__, __LINE__, "throwKind");
        e.setReported(true);
        throw e;
    }
    if (kind == "pyerror") {
        // a Python error come into C++ as Base::PyException, thrown on
        PyObject* globals = PyModule_GetDict(PyImport_AddModule("__main__"));
        PyObject* result =
            PyRun_String("raise KeyError('pyerror')", Py_file_input, globals, globals);
        Py_XDECREF(result);
        throw Base::PyException();
    }
    if (kind == "std") {
        throw std::runtime_error("std");
    }
    if (kind == "py") {
        throw Py::ValueError("py");
    }
    if (kind == "badalloc") {
        throw std::bad_alloc();
    }
    if (kind == "unknown") {
        throw 42;  // NOLINT: an exception of no known type, on purpose
    }
}

std::string kindOf(const Py::Tuple& args)
{
    return Py::String(args[0]).as_std_string();
}

// ---------------------------------------------------------------------
// Old-style: Py::PythonExtension<T>, ExtensionOldType.hxx's handlers, and
// cxx_extensions.cxx's getattr slot

class OldThrower: public Py::PythonExtension<OldThrower>
{
public:
    static void init_type()
    {
        behaviors().name("OldThrower");
        behaviors().supportGetattr();
        behaviors().readyType();
        add_varargs_method("throwKind", &OldThrower::throwKindMethod, "throwKind(kind)");
    }

    Py::Object throwKindMethod(const Py::Tuple& args)
    {
        throwKind(kindOf(args));
        return Py::None();
    }

    Py::Object getattr(const char* name) override
    {
        if (std::string(name) == "boom") {
            THROWM(Base::ValueError, "boom")
        }
        return getattr_methods(name);
    }
};

// ---------------------------------------------------------------------
// New-style: Py::PythonClass<T>, ExtensionType.hxx's method macros

class NewThrower: public Py::PythonClass<NewThrower>
{
public:
    NewThrower(Py::PythonClassInstance* self, Py::Tuple& args, Py::Dict& kwds)
        : Py::PythonClass<NewThrower>(self, args, kwds)
    {}

    static void init_type()
    {
        behaviors().name("NewThrower");
        PYCXX_ADD_VARARGS_METHOD(throwKind, throwKindMethod, "throwKind(kind)");
        behaviors().readyType();
    }

    Py::Object throwKindMethod(const Py::Tuple& args)
    {
        throwKind(kindOf(args));
        return Py::None();
    }
    PYCXX_VARARGS_METHOD_DECL(NewThrower, throwKindMethod)
};

// ---------------------------------------------------------------------
// A module function: Py::ExtensionModule<T>, cxx_extensions.cxx's handlers

class ThrowModule: public Py::ExtensionModule<ThrowModule>
{
public:
    ThrowModule()
        : Py::ExtensionModule<ThrowModule>("pycxxthrow")
    {
        add_varargs_method("throwKind", &ThrowModule::throwKindFunction, "throwKind(kind)");
        initialize("PyCXX exception test module");
    }

    Py::Object throwKindFunction(const Py::Tuple& args)
    {
        throwKind(kindOf(args));
        return Py::None();
    }
};

// ---------------------------------------------------------------------
// A hand-written binding using the _PY_CATCH macro

PyObject* macroThrowKind(PyObject* /*self*/, PyObject* args)
{
    const char* kind {};
    if (!PyArg_ParseTuple(args, "s", &kind)) {
        return nullptr;
    }
    PY_TRY
    {
        throwKind(kind);
        Py_Return;
    }
    PY_CATCH
}

PyMethodDef macroMethod {"macroThrowKind", macroThrowKind, METH_VARARGS, nullptr};  // NOLINT

}  // namespace

// The generated binding (ThrowTestPy.xml): its hand-written half
#include "ThrowTestPy.h"
#include "ThrowTestPy.cpp"

std::string BaseTest::ThrowTestPy::representation() const
{
    return {"<ThrowTest>"};
}

PyObject* BaseTest::ThrowTestPy::getCustomAttributes(const char* /*attr*/) const
{
    return nullptr;
}

int BaseTest::ThrowTestPy::setCustomAttributes(const char* /*attr*/, PyObject* /*obj*/)
{
    return 0;
}

// The generated binding's own method (ThrowTestPy.xml)
PyObject* BaseTest::ThrowTestPy::throwKind(PyObject* args)
{
    const char* kind {};
    if (!PyArg_ParseTuple(args, "s", &kind)) {
        return nullptr;
    }
    ::throwKind(kind);
    Py_Return;
}

namespace
{

class PyCxxExceptionsTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        if (!Py_IsInitialized()) {
            Py_InitializeEx(0);
        }
        if (!Base::PyExc_FC_GeneralError) {
            // as App's init makes it (Application.cpp)
            Base::PyExc_FC_GeneralError =
                PyErr_NewException("Base.FreeCADError", PyExc_RuntimeError, nullptr);
        }
        OldThrower::init_type();
        NewThrower::init_type();
        static ThrowModule* module = new ThrowModule();  // NOLINT: lives as long as Python

        Py::Dict globals(PyModule_GetDict(PyImport_AddModule("__main__")));
        globals["old"] = Py::asObject(new OldThrower());
        globals["new"] = Py::Callable(NewThrower::type()).apply(Py::Tuple());
        globals["module"] = module->module();
        globals["macroThrowKind"] = Py::asObject(PyCFunction_New(&macroMethod, nullptr));
        globals["generated"] = Py::asObject(new BaseTest::ThrowTestPy(new BaseTest::ThrowTest));
    }

    /** Run `call` under a Python try/except and return what Python saw:
     * "<type>:<kind of value>|after", the line after the except reached --
     * or, if the C++ exception came through the interpreter, a string
     * saying so (no except reached, no line after it).
     */
    static std::string run(const std::string& call)
    {
        std::string code = "seen = ''\n"
                           "try:\n"
                           "    "
            + call
            + "\n"
              "except BaseException as e:\n"
              "    value = e.args[0] if e.args else None\n"
              "    seen = type(e).__name__ + ':' + type(value).__name__\n"
              "seen += '|after'\n";
        PyObject* globals = PyModule_GetDict(PyImport_AddModule("__main__"));
        try {
            PyObject* result = PyRun_String(code.c_str(), Py_file_input, globals, globals);
            if (!result) {
                PyErr_Print();
                return "python error";
            }
            Py_DECREF(result);
        }
        catch (...) {
            return "C++ exception through CPython";
        }
        return Py::String(PyDict_GetItemString(globals, "seen")).as_std_string();
    }
};

// ---------------------------------------------------------------------
// The PyCXX dispatchers: each family converts, the except and the line after
// it reached. A Base::Exception takes a generated binding's form: its own
// Python type, carrying what() (a string)

TEST_F(PyCxxExceptionsTest, anOldStyleMethodRaisesInPython)
{
    EXPECT_EQ(run("old.throwKind('base')"), "ValueError:str|after");
    EXPECT_EQ(run("old.throwKind('std')"), "FreeCADError:str|after");
    EXPECT_EQ(run("old.throwKind('unknown')"), "FreeCADError:str|after");
}

TEST_F(PyCxxExceptionsTest, aNewStyleMethodRaisesInPython)
{
    EXPECT_EQ(run("new.throwKind('base')"), "ValueError:str|after");
    EXPECT_EQ(run("new.throwKind('std')"), "FreeCADError:str|after");
}

TEST_F(PyCxxExceptionsTest, aModuleFunctionRaisesInPython)
{
    EXPECT_EQ(run("module.throwKind('base')"), "ValueError:str|after");
    EXPECT_EQ(run("module.throwKind('badalloc')"), "FreeCADError:str|after");
}

TEST_F(PyCxxExceptionsTest, aSlotRaisesInPython)
{
    EXPECT_EQ(run("old.boom"), "ValueError:str|after");
}

// What str(e) and type(e) show for a Base::Exception from a PyCXX method or
// slot: what a generated binding gives for the same exception -- the
// message, not the repr of _PY_CATCH's dict -- and the same Python type
TEST_F(PyCxxExceptionsTest, aBaseExceptionFromPyCxxShowsItsMessage)
{
    const char* code = "def shown(call, kind):\n"
                       "    try:\n"
                       "        call(kind)\n"
                       "    except BaseException as e:\n"
                       "        return type(e).__name__ + ':' + str(e)\n"
                       "    return 'returned'\n"
                       "def boom():\n"
                       "    try:\n"
                       "        old.boom\n"
                       "    except BaseException as e:\n"
                       "        return type(e).__name__ + ':' + str(e)\n"
                       "    return 'returned'\n";
    PyObject* globals = PyModule_GetDict(PyImport_AddModule("__main__"));
    PyObject* result = PyRun_String(code, Py_file_input, globals, globals);
    ASSERT_NE(result, nullptr);
    Py_DECREF(result);
    auto shown = [globals](const char* call, const char* kind) {
        std::string expr = std::string("shown(") + call + ", '" + kind + "')";
        PyObject* value = PyRun_String(expr.c_str(), Py_eval_input, globals, globals);
        if (!value) {
            PyErr_Print();
            return std::string("python error");
        }
        std::string text = Py::String(value).as_std_string();
        Py_DECREF(value);
        return text;
    };
    // the type mapping, as before: four kinds
    EXPECT_EQ(shown("old.throwKind", "base"), "ValueError:base");
    EXPECT_EQ(shown("new.throwKind", "basetype"), "TypeError:basetype");
    EXPECT_EQ(shown("module.throwKind", "basefile").rfind("OSError:", 0), 0U)
        << shown("module.throwKind", "basefile");
    EXPECT_EQ(shown("old.throwKind", "baseruntime"), "RuntimeError:baseruntime");
    // a slot
    PyObject* value = PyRun_String("boom()", Py_eval_input, globals, globals);
    ASSERT_NE(value, nullptr);
    EXPECT_EQ(Py::String(value).as_std_string(), "ValueError:boom");
    Py_DECREF(value);
    // every family shows what the generated binding shows, kind by kind
    for (const char* kind : {"base", "basetype", "basefile", "baseruntime", "pyerror"}) {
        const std::string generated = shown("generated.throwKind", kind);
        EXPECT_EQ(generated.find('{'), std::string::npos) << generated;
        for (const char* call : {"old.throwKind", "new.throwKind", "module.throwKind"}) {
            EXPECT_EQ(shown(call, kind), generated) << call << "('" << kind << "')";
        }
    }
    // a Python error carried through C++ keeps its own type
    EXPECT_EQ(shown("old.throwKind", "pyerror").rfind("KeyError:", 0), 0U)
        << shown("old.throwKind", "pyerror");
}

// What comes back into C++ when Python does not catch it: a Base::PyException
// rebuilt from the Python error. From _PY_CATCH's dict it takes the throw site
// and the reported flag (Exception::setPyObject); from a string, as from a
// generated binding, neither -- so a caller reporting it reports it again
TEST_F(PyCxxExceptionsTest, whatComesBackIntoCxx)
{
    PyObject* globals = PyModule_GetDict(PyImport_AddModule("__main__"));
    auto comesBack = [globals](const std::string& call) {
        PyObject* result = PyRun_String(call.c_str(), Py_file_input, globals, globals);
        if (result) {
            Py_DECREF(result);
            return std::string("returned");
        }
        Base::PyException e;
        return std::string(e.getReported() ? "reported" : "unreported")
            + (e.getLine() > 0 ? ",site" : ",nosite");
    };
    EXPECT_EQ(comesBack("macroThrowKind('reported')"), "reported,site");
    EXPECT_EQ(comesBack("generated.throwKind('reported')"), "unreported,nosite");
    EXPECT_EQ(comesBack("old.throwKind('reported')"), "unreported,nosite");
    EXPECT_EQ(comesBack("module.throwKind('reported')"), "unreported,nosite");
}

TEST_F(PyCxxExceptionsTest, aPyCxxExceptionIsPassedOnAsBefore)
{
    EXPECT_EQ(run("old.throwKind('py')"), "ValueError:str|after");
    EXPECT_EQ(run("new.throwKind('py')"), "ValueError:str|after");
    EXPECT_EQ(run("module.throwKind('py')"), "ValueError:str|after");
}

// ---------------------------------------------------------------------
// The mapping that must not move: a generated binding keeps its own ladder
// (a Base::Exception's value a string), _PY_CATCH its (a dict)

TEST_F(PyCxxExceptionsTest, aGeneratedBindingMapsAsBefore)
{
    EXPECT_EQ(run("generated.throwKind('base')"), "ValueError:str|after");
    EXPECT_EQ(run("generated.throwKind('std')"), "FreeCADError:str|after");
    EXPECT_EQ(run("generated.throwKind('py')"), "ValueError:str|after");
    EXPECT_EQ(run("generated.throwKind('badalloc')"), "FreeCADError:str|after");
#ifndef DONT_CATCH_CXX_EXCEPTIONS
    EXPECT_EQ(run("generated.throwKind('unknown')"), "FreeCADError:str|after");
#endif
}

TEST_F(PyCxxExceptionsTest, thePyCatchMacroMapsAsBefore)
{
    EXPECT_EQ(run("macroThrowKind('base')"), "ValueError:dict|after");
    EXPECT_EQ(run("macroThrowKind('std')"), "FreeCADError:str|after");
    EXPECT_EQ(run("macroThrowKind('py')"), "ValueError:str|after");
    EXPECT_EQ(run("macroThrowKind('badalloc')"), "FreeCADError:str|after");
#ifndef DONT_CATCH_CXX_EXCEPTIONS
    EXPECT_EQ(run("macroThrowKind('unknown')"), "FreeCADError:str|after");
#endif
}

// A crash is not swallowed: the hook rethrows the two exceptions a crash
// becomes (the segmentation fault handler throws AccessViolation), to reach
// GUIApplication::notify as before
TEST_F(PyCxxExceptionsTest, aCrashIsRethrownNotConverted)
{
    try {
        throw Base::AccessViolation();
    }
    catch (...) {
        EXPECT_THROW(Py::handleUnknownException(), Base::AccessViolation);
    }
    try {
        throw Base::AbnormalProgramTermination();
    }
    catch (...) {
        EXPECT_THROW(Py::handleUnknownException(), Base::AbnormalProgramTermination);
    }
    EXPECT_FALSE(PyErr_Occurred());
}

TEST_F(PyCxxExceptionsTest, theMessagesAreAsBefore)
{
    const char* code = "msgs = []\n"
                       "for kind in ('std', 'badalloc', 'unknown'):\n"
                       "    for call in (generated.throwKind, macroThrowKind):\n"
                       "        try:\n"
                       "            call(kind)\n"
                       "        except BaseException as e:\n"
                       "            msgs.append(str(e))\n";
    PyObject* globals = PyModule_GetDict(PyImport_AddModule("__main__"));
    PyObject* result = PyRun_String(code, Py_file_input, globals, globals);
    ASSERT_NE(result, nullptr);
    Py_DECREF(result);
    Py::List msgs(PyDict_GetItemString(globals, "msgs"));
    ASSERT_EQ(msgs.size(), 6U);
    EXPECT_EQ(Py::String(msgs[0]).as_std_string(), "std");
    EXPECT_EQ(Py::String(msgs[1]).as_std_string(), "std");
    // what() of std::bad_alloc is the library's own text: "std::bad_alloc"
    // in libstdc++ and libc++, "bad allocation" in MSVC's
    const std::string badAlloc = std::bad_alloc().what();
    EXPECT_EQ(Py::String(msgs[2]).as_std_string(), badAlloc);
    EXPECT_EQ(Py::String(msgs[3]).as_std_string(), badAlloc);
    EXPECT_EQ(Py::String(msgs[4]).as_std_string(), "Unknown C++ exception");
    EXPECT_EQ(Py::String(msgs[5]).as_std_string(), "Unknown C++ exception");
}

}  // namespace
