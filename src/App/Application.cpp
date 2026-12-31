/***************************************************************************
 *   Copyright (c) 2002 Jürgen Riegel <juergen.riegel@web.de>              *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This program is free software; you can redistribute it and/or modify  *
 *   it under the terms of the GNU Library General Public License (LGPL)   *
 *   as published by the Free Software Foundation; either version 2 of     *
 *   the License, or (at your option) any later version.                   *
 *   for detail see the LICENCE text file.                                 *
 *                                                                         *
 *   FreeCAD is distributed in the hope that it will be useful,            *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with FreeCAD; if not, write to the Free Software        *
 *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
 *   USA                                                                   *
 *                                                                         *
 ***************************************************************************/

#include "PreCompiled.h"

#ifndef _PreComp_
# if defined(FC_OS_LINUX) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
#  include <unistd.h>
#  include <pwd.h>
#  include <sys/types.h>
# elif defined(__MINGW32__)
#  undef WINVER
#  define WINVER 0x502 // needed for SetDllDirectory
#  include <Windows.h>
# endif
# include <boost/program_options.hpp>
# include <boost/date_time/posix_time/posix_time.hpp>
# include <boost/scope_exit.hpp>
#endif

#ifdef FC_OS_WIN32
# include <Shlobj.h>
# include <codecvt>
#endif
#if defined(_MSC_VER)
#include <Base/CrashWatchdog.h>
#endif

#if defined(FC_OS_BSD)
#include <sys/param.h>
#include <sys/sysctl.h>
#endif

#include <boost/algorithm/string/predicate.hpp>
#include <algorithm>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <iostream>
#include <limits>
#include <system_error>
#include <mutex>
#include <thread>
#include <QTemporaryDir>

#include <atomic>
#include <QCoreApplication>
#include <QDir>
#include <QDirIterator>
#include <QFile>
#include <QFileInfo>
#include <QProcessEnvironment>
#include <QStandardPaths>
#include <QThreadPool>
#include <LibraryVersions.h>

#include <App/ElementAppearancePy.h>
#include <App/MaterialListPy.h>
#include <App/MaterialPy.h>
#include <App/MetadataPy.h>
// FreeCAD Base header
#include <Base/AxisPy.h>
#include <Base/BaseClass.h>
#include <Base/BoundBoxPy.h>
#include <Base/ConsoleObserver.h>
#include <Base/CoordinateSystemPy.h>
#include <Base/Exception.h>
#include <Base/ExceptionFactory.h>
#include <Base/FileInfo.h>
#include <Base/GeometryPyCXX.h>
#include <Base/Interpreter.h>
#include <Base/MatrixPy.h>
#include <Base/QuantityPy.h>
#include <Base/Parameter.h>
#include <Base/Persistence.h>
#include <Base/PlacementPy.h>
#include <Base/PrecisionPy.h>
#include <Base/ProgressIndicatorPy.h>
#include <Base/RotationPy.h>
#include <Base/Tools.h>
#include <Base/Translate.h>
#include <Base/Type.h>
#include <Base/TypePy.h>
#include <Base/UnitPy.h>
#include <Base/UnitsApi.h>
#include <Base/VectorPy.h>

#include "Annotation.h"
#include "Application.h"
#include "ParamRegistry.h"
#include "ServiceWorkers.h"
#include "WorkerPool.h"
#include "ShuttingDown.h"
#include "BrandText.h"
#include "CacheSweep.h"
#include "CrashRecovery.h"
#include "ComplexGeoData.h"
#include "Document.h"
#include "FileHistory.h"
#include "DocumentObjectFileIncluded.h"
#include "DocumentObjectGroup.h"
#include "AuxGroup.h"
#include "DocumentObjectGroupPy.h"
#include "DocumentObserver.h"
#include "DocumentObserver.h"
#include "DocumentParams.h"
#include "UnitsParams.h"
#include "private/DocumentP.h"
#include "TransactionLog.h"
#include "DocumentPy.h"
#include "ExpressionParser.h"
#include "ExpressionEvaluator.h"
#include "ExpressionSecurityRuntime.h"
#ifdef FC_EXPR_IMAGE_HOST
#include "ExpressionImageBridge.h"
#endif
#include "FeatureTest.h"
#include "FeaturePython.h"
#include "GeoFeature.h"
#include "GeoFeatureGroupExtension.h"
#include "SuppressibleExtension.h"
#include "ImagePlane.h"
#include "InventorObject.h"
#include "Link.h"
#include "LinkArray.h"
#include "PatternExtension.h"
#include "LinkBaseExtensionPy.h"
#include "MaterialObject.h"
#include "MeasureDistance.h"
#include "ShaderObject.h"
#include "Datums.h"
#include "Origin.h"
#include "OriginFeature.h"
#include "OriginGroupExtension.h"
#include "OriginGroupExtensionPy.h"
#include "Part.h"
#include "PartPy.h"
#include "Placement.h"
#include "ProgramOptionsUtilities.h"
#include "Property.h"
#include "PropertyContainer.h"
#include "PropertyExpressionEngine.h"
#include "PropertyFile.h"
#include "PropertyHistory.h"
#include "PropertyElementAppearance.h"
#include "PropertyLinks.h"
#include "PropertyPythonObject.h"
#include "SavedView.h"
#include "Animation.h"
#include "StringHasherPy.h"
#include "StringIDPy.h"
#include "TextDocument.h"
#include "VarSet.h"
#include "ExpressionLibrary.h"
#include "Sentence.h"
#include "Transactions.h"
#include "VRMLObject.h"

// If you stumble here, run the target "BuildExtractRevision" on Windows systems
// or the Python script "SubWCRev.py" on Linux based systems which builds
// src/Build/Version.h. Or create your own from src/Build/Version.h.in!
#include <Build/Version.h>
#include "Branding.h"


// scriptings (scripts are built-in but can be overridden by command line option)
#include <App/InitScript.h>
#include <App/TestScript.h>
#include <App/CMakeScript.h>
#include <App/PropertyAppearance.h>

#ifdef _MSC_VER // New handler for Microsoft Visual C++ compiler
# pragma warning( disable : 4535 )
# if !defined(_DEBUG) && defined(HAVE_SEH)
# define FC_SE_TRANSLATOR
# endif

# include <new.h>
# include <eh.h> // VC exception handling
#else // Ansi C/C++ new handler
# include <new>
#endif

FC_LOG_LEVEL_INIT("App", true, true)

using namespace App;
using namespace Base;
using namespace std;
using namespace boost;
using namespace boost::program_options;
using Base::FileInfo;
namespace sp = std::placeholders;

//==========================================================================
// Application
//==========================================================================

Base::Reference<ParameterManager> App::Application::_pcSysParamMngr;
Base::Reference<ParameterManager> App::Application::_pcUserParamMngr;
Base::ConsoleObserverStd  *Application::_pConsoleObserverStd = nullptr;
Base::ConsoleObserverFile *Application::_pConsoleObserverFile = nullptr;

AppExport std::map<std::string, std::string> Application::mConfig;


//**************************************************************************
// Construction and destruction

PyDoc_STRVAR(FreeCAD_doc,
     "The functions in the FreeCAD module allow working with documents.\n"
     "The FreeCAD instance provides a list of references of documents which\n"
     "can be addressed by a string. Hence the document name must be unique.\n"
     "\n"
     "The document has the read-only attribute FileName which points to the\n"
     "file the document should be stored to.\n"
    );

PyDoc_STRVAR(Console_doc,
    "FreeCAD Console module.\n\n"
    "The Console module contains functions to manage log entries, messages,\n"
    "warnings and errors.\n"
    "There are also functions to get/set the status of the observers used as\n"
    "logging interfaces."
    );

PyDoc_STRVAR(Base_doc,
    "The Base module contains the classes for the geometric basics\n"
    "like vector, matrix, bounding box, placement, rotation, axis, ...\n"
    );

// This is called via the PyImport_AppendInittab mechanism called
// during initialization, to make the built-in __FreeCADBase__
// module known to Python.
PyMODINIT_FUNC
init_freecad_base_module(void)
{
    static struct PyModuleDef BaseModuleDef = {
        PyModuleDef_HEAD_INIT,
        "__FreeCADBase__", Base_doc, -1,
        nullptr, nullptr, nullptr, nullptr, nullptr
    };
    return PyModule_Create(&BaseModuleDef);
}

// Set in inside Application
static PyMethodDef* ApplicationMethods = nullptr;

PyMODINIT_FUNC
init_freecad_module(void)
{
    static struct PyModuleDef FreeCADModuleDef = {
        PyModuleDef_HEAD_INIT,
        "FreeCAD", FreeCAD_doc, -1,
        ApplicationMethods,
        nullptr, nullptr, nullptr, nullptr
    };
    return PyModule_Create(&FreeCADModuleDef);
}

PyMODINIT_FUNC
init_image_module()
{
    static struct PyModuleDef ImageModuleDef = {
        PyModuleDef_HEAD_INIT,
        "Image", "", -1,
        nullptr,
        nullptr, nullptr, nullptr, nullptr
    };
    return PyModule_Create(&ImageModuleDef);
}

/// The thread the application was made on; none before that
static std::thread::id _mainThreadId;

bool Application::isMainThread()
{
    return _mainThreadId == std::thread::id() || _mainThreadId == std::this_thread::get_id();
}

const char* Application::noCoreApplicationReason()
{
    return "no Qt application in this process, and one is made only on the main thread: "
           "make the first helper or worker call there, or call "
           "FreeCAD.ensureCoreApplication() there first";
}

bool Application::ensureCoreApplication()
{
    if (QCoreApplication::instance()) {
        return true;
    }
    if (!isMainThread()) {
        static std::once_flag said;
        std::call_once(said, [] {
            Base::Console().error("%s\n", noCoreApplicationReason());
        });
        return false;
    }
    static int argc = 1;
    static char name[] = "ThunderealCmd";
    static char* argv[] = {name, nullptr};
    new QCoreApplication(argc, argv);  // NOLINT: lives as long as the process
    return true;
}

Application::Application(std::map<std::string,std::string> &mConfig)
  : _mConfig(mConfig)
{
    _mainThreadId = std::this_thread::get_id();
    //_hApp = new ApplicationOCC;
    mpcPramManager["System parameter"] = _pcSysParamMngr;
    mpcPramManager["User parameter"] = _pcUserParamMngr;

    // Not saved first (savefirst false): the user's and the system's files
    // were read a moment ago, and saving them here rewrote both at every
    // start -- GUI, console, a test executable -- whether or not anything
    // had changed: on whatever paths the start had, a profile it was not
    // meant to touch among them, and over a file another program was in the
    // middle of saving (2026-11-30). A change is saved where it always was,
    // at the exit and by the preferences.
    RefreshParameterSet(false);
    setupPythonTypes();
}

Application::~Application() = default;

void Application::setupPythonTypes()
{
    // setting up Python binding
    Base::PyGILStateLocker lock;
    PyObject* modules = PyImport_GetModuleDict();

    ApplicationMethods = Application::Methods;
    PyObject* pAppModule = PyImport_ImportModule ("FreeCAD");
    if (!pAppModule) {
        PyErr_Clear();
        pAppModule = init_freecad_module();
        PyDict_SetItemString(modules, "FreeCAD", pAppModule);
    }
    Py::Module(pAppModule).setAttr(std::string("ActiveDocument"),Py::None());

    static struct PyModuleDef ConsoleModuleDef = {
        PyModuleDef_HEAD_INIT,
        "__FreeCADConsole__", Console_doc, -1,
        Base::ConsoleSingleton::Methods,
        nullptr, nullptr, nullptr, nullptr
    };
    PyObject* pConsoleModule = PyModule_Create(&ConsoleModuleDef);

    // fake Image module
    PyObject* imageModule = init_image_module();
    PyDict_SetItemString(modules, "Image", imageModule);

    // introducing additional classes

    // NOTE: To finish the initialization of our own type objects we must
    // call PyType_Ready, otherwise we run into a segmentation fault, later on.
    // This function is responsible for adding inherited slots from a type's base class.
    Base::Interpreter().addType(&Base::VectorPy::Type, pAppModule, "Vector");
    Base::Interpreter().addType(&Base::MatrixPy::Type, pAppModule, "Matrix");
    Base::Interpreter().addType(&Base::BoundBoxPy::Type, pAppModule, "BoundBox");
    Base::Interpreter().addType(&Base::PlacementPy::Type, pAppModule, "Placement");
    Base::Interpreter().addType(&Base::RotationPy::Type, pAppModule, "Rotation");
    Base::Interpreter().addType(&Base::AxisPy::Type, pAppModule, "Axis");

    // Note: Create an own module 'Base' which should provide the python
    // binding classes from the base module. At a later stage we should
    // remove these types from the FreeCAD module.

    PyObject* pBaseModule = PyImport_ImportModule ("__FreeCADBase__");
    if (!pBaseModule) {
        PyErr_Clear();
        pBaseModule = init_freecad_base_module();
        PyDict_SetItemString(modules, "__FreeCADBase__", pBaseModule);
    }

    setupPythonException(pBaseModule);


    // Python types
    Base::Interpreter().addType(&Base::VectorPy          ::Type,pBaseModule,"Vector");
    Base::Interpreter().addType(&Base::MatrixPy          ::Type,pBaseModule,"Matrix");
    Base::Interpreter().addType(&Base::BoundBoxPy        ::Type,pBaseModule,"BoundBox");
    Base::Interpreter().addType(&Base::PlacementPy       ::Type,pBaseModule,"Placement");
    Base::Interpreter().addType(&Base::RotationPy        ::Type,pBaseModule,"Rotation");
    Base::Interpreter().addType(&Base::AxisPy            ::Type,pBaseModule,"Axis");
    Base::Interpreter().addType(&Base::CoordinateSystemPy::Type,pBaseModule,"CoordinateSystem");
    Base::Interpreter().addType(&Base::TypePy            ::Type,pBaseModule,"TypeId");
    Base::Interpreter().addType(&Base::PrecisionPy       ::Type,pBaseModule,"Precision");

    Base::Interpreter().addType(&App::MaterialPy::Type, pAppModule, "Material");
    Base::Interpreter().addType(&App::MaterialListPy::Type, pAppModule, "MaterialList");
    Base::Interpreter().addType(&App::ElementAppearancePy::Type, pAppModule, "ElementAppearance");
    // The class is App::AppearanceList now; the Python type keeps the name
    // fork macros use, and answers to the new one as well.
    Base::Interpreter().addType(&App::MaterialListPy::Type, pAppModule, "AppearanceList");
    Base::Interpreter().addType(&App::MetadataPy::Type, pAppModule, "Metadata");

    Base::Interpreter().addType(&App::StringHasherPy::Type, pAppModule, "StringHasher");
    Base::Interpreter().addType(&App::StringIDPy::Type, pAppModule, "StringID");

    // Add document types
    Base::Interpreter().addType(&App::PropertyContainerPy::Type, pAppModule, "PropertyContainer");
    Base::Interpreter().addType(&App::ExtensionContainerPy::Type, pAppModule, "ExtensionContainer");
    Base::Interpreter().addType(&App::DocumentPy::Type, pAppModule, "Document");
    Base::Interpreter().addType(&App::DocumentObjectPy::Type, pAppModule, "DocumentObject");
    Base::Interpreter().addType(&App::DocumentObjectGroupPy::Type, pAppModule, "DocumentObjectGroup");
    Base::Interpreter().addType(&App::GeoFeaturePy::Type, pAppModule, "GeoFeature");
    Base::Interpreter().addType(&App::PartPy::Type, pAppModule, "Part");

    // Add extension types
    Base::Interpreter().addType(&App::ExtensionPy::Type, pAppModule, "Extension");
    Base::Interpreter().addType(&App::DocumentObjectExtensionPy::Type, pAppModule, "DocumentObjectExtension");
    Base::Interpreter().addType(&App::GroupExtensionPy::Type, pAppModule, "GroupExtension");
    Base::Interpreter().addType(&App::GeoFeatureGroupExtensionPy::Type, pAppModule, "GeoFeatureGroupExtension");
    Base::Interpreter().addType(&App::OriginGroupExtensionPy::Type, pAppModule, "OriginGroupExtension");
    Base::Interpreter().addType(&App::LinkBaseExtensionPy::Type, pAppModule, "LinkBaseExtension");

    //insert Base and Console
    Py_INCREF(pBaseModule);
    PyModule_AddObject(pAppModule, "Base", pBaseModule);
    Py_INCREF(pConsoleModule);
    PyModule_AddObject(pAppModule, "Console", pConsoleModule);

    // Translate module
    PyObject* pTranslateModule = Base::Interpreter().addModule(new Base::Translate);
    Py_INCREF(pTranslateModule);
    PyModule_AddObject(pAppModule, "Qt", pTranslateModule);

    //insert Units module
    static struct PyModuleDef UnitsModuleDef = {
        PyModuleDef_HEAD_INIT,
        "Units", "The Unit API", -1,
        Base::UnitsApi::Methods,
        nullptr, nullptr, nullptr, nullptr
    };
    PyObject* pUnitsModule = PyModule_Create(&UnitsModuleDef);
    Base::Interpreter().addType(&Base::QuantityPy  ::Type,pUnitsModule,"Quantity");
    // make sure to set the 'nb_true_divide' slot
    Base::Interpreter().addType(&Base::UnitPy      ::Type,pUnitsModule,"Unit");

    Py_INCREF(pUnitsModule);
    PyModule_AddObject(pAppModule, "Units", pUnitsModule);

    // expression permission service (grant management)
    ExpressionSecurity::initPyModule(pAppModule);
    ExpressionSandbox::initPyModule(pAppModule);

    Base::ProgressIndicatorPy::init_type();
    Base::Interpreter().addType(Base::ProgressIndicatorPy::type_object(),
        pBaseModule,"ProgressIndicator");

    Base::Vector2dPy::init_type();
    Base::Interpreter().addType(Base::Vector2dPy::type_object(),
        pBaseModule,"Vector2d");
}

void Application::setupPythonException(PyObject* module)
{
    // Define custom Python exception types
    //
    Base::PyExc_FC_GeneralError = PyErr_NewException("Base.FreeCADError", PyExc_RuntimeError, nullptr);
    Py_INCREF(Base::PyExc_FC_GeneralError);
    PyModule_AddObject(module, "FreeCADError", Base::PyExc_FC_GeneralError);

    Base::PyExc_FC_FreeCADAbort = PyErr_NewException("Base.FreeCADAbort", PyExc_BaseException, nullptr);
    Py_INCREF(Base::PyExc_FC_FreeCADAbort);
    PyModule_AddObject(module, "FreeCADAbort", Base::PyExc_FC_FreeCADAbort);

    Base::PyExc_FC_XMLBaseException = PyErr_NewException("Base.XMLBaseException", PyExc_Exception, nullptr);
    Py_INCREF(Base::PyExc_FC_XMLBaseException);
    PyModule_AddObject(module, "XMLBaseException", Base::PyExc_FC_XMLBaseException);

    Base::PyExc_FC_XMLParseException = PyErr_NewException("Base.XMLParseException", Base::PyExc_FC_XMLBaseException, nullptr);
    Py_INCREF(Base::PyExc_FC_XMLParseException);
    PyModule_AddObject(module, "XMLParseException", Base::PyExc_FC_XMLParseException);

    Base::PyExc_FC_XMLAttributeError = PyErr_NewException("Base.XMLAttributeError", Base::PyExc_FC_XMLBaseException, nullptr);
    Py_INCREF(Base::PyExc_FC_XMLAttributeError);
    PyModule_AddObject(module, "XMLAttributeError", Base::PyExc_FC_XMLAttributeError);

    Base::PyExc_FC_UnknownProgramOption = PyErr_NewException("Base.UnknownProgramOption", PyExc_BaseException, nullptr);
    Py_INCREF(Base::PyExc_FC_UnknownProgramOption);
    PyModule_AddObject(module, "UnknownProgramOption", Base::PyExc_FC_UnknownProgramOption);

    Base::PyExc_FC_BadFormatError = PyErr_NewException("Base.BadFormatError", Base::PyExc_FC_GeneralError, nullptr);
    Py_INCREF(Base::PyExc_FC_BadFormatError);
    PyModule_AddObject(module, "BadFormatError", Base::PyExc_FC_BadFormatError);

    Base::PyExc_FC_BadGraphError = PyErr_NewException("Base.BadGraphError", Base::PyExc_FC_GeneralError, nullptr);
    Py_INCREF(Base::PyExc_FC_BadGraphError);
    PyModule_AddObject(module, "BadGraphError", Base::PyExc_FC_BadGraphError);

    Base::PyExc_FC_ExpressionError = PyErr_NewException("Base.ExpressionError", Base::PyExc_FC_GeneralError, nullptr);
    Py_INCREF(Base::PyExc_FC_ExpressionError);
    PyModule_AddObject(module, "ExpressionError", Base::PyExc_FC_ExpressionError);

    Base::PyExc_FC_ParserError = PyErr_NewException("Base.ParserError", Base::PyExc_FC_GeneralError, nullptr);
    Py_INCREF(Base::PyExc_FC_ParserError);
    PyModule_AddObject(module, "ParserError", Base::PyExc_FC_ParserError);

    Base::PyExc_FC_CADKernelError = PyErr_NewException("Base.CADKernelError", Base::PyExc_FC_GeneralError, nullptr);
    Py_INCREF(Base::PyExc_FC_CADKernelError);
    PyModule_AddObject(module, "CADKernelError", Base::PyExc_FC_CADKernelError);

    // Deriving from AttributeError, not from the general error, so that everything
    // already catching the attribute error keeps working unchanged.
    Base::PyExc_FC_PropertyError = PyErr_NewException("Base.PropertyError", PyExc_AttributeError, nullptr);
    Py_INCREF(Base::PyExc_FC_PropertyError);
    PyModule_AddObject(module, "PropertyError", Base::PyExc_FC_PropertyError);
}

//**************************************************************************
// Interface

/// get called by the document when the name is changing
void Application::renameDocument(const char *OldName, const char *NewName)
{
    (void)OldName;
    (void)NewName;
    THROWM(Base::RuntimeError, "Renaming document internal name is no longer allowed!")
}

namespace
{
/// The document being made is for a file about to be read: what is asked of it
/// before that is said once it is (DocumentP::logSaidLater).
bool newForFile = false;
}  // namespace

Document* Application::newDocument(const char * Name, const char * UserName, bool createView,
                                   bool tempDoc, bool clearTemp)
{
    auto getNameAndLabel = [this](const char * Name, const char * UserName) -> std::tuple<std::string, std::string> {
        bool defaultName = (!Name || Name[0] == '\0');

        // get a valid name anyway!
        if (defaultName) {
            Name = "Unnamed";
        }

        std::string userName;
        if (UserName && UserName[0] != '\0') {
            userName = UserName;
        }
        else {
            userName = defaultName ? QObject::tr("Unnamed").toStdString() : Name;

            // getUniqueName() always hands back a new name, so ask it only when
            // the label is taken; otherwise any other open document renamed
            // this one ("Part" became "Part1" next to an unrelated "Unnamed").
            std::vector<std::string> names;
            names.reserve(DocMap.size());
            bool taken = false;
            for (const auto& pos : DocMap) {
                names.emplace_back(pos.second->Label.getValue());
                if (names.back() == userName) {
                    taken = true;
                }
            }

            if (taken) {
                userName = Base::Tools::getUniqueName(userName, names);
            }
        }

        return std::make_tuple(std::string(Name), userName);
    };

    auto tuple = getNameAndLabel(Name, UserName);
    std::string name = std::get<0>(tuple);
    std::string userName = std::get<1>(tuple);
    name = getUniqueDocumentName(name.c_str(), tempDoc);

    // return the temporary document if it exists
    if (tempDoc) {
        auto it = DocMap.find(name);
        if (it != DocMap.end() && it->second->testStatus(Document::TempDoc)) {
            if (clearTemp)
                it->second->clearDocument();
            return it->second;
        }
    }

    // create the FreeCAD document
    std::unique_ptr<Document> newDoc(new Document(name.c_str()));
    newDoc->setStatus(Document::TempDoc, tempDoc);
    newDoc->d->logSaidLater = newForFile;

    auto oldActiveDoc = _pActiveDoc;
    auto doc = newDoc.release(); // now owned by the Application

    // add the document to the internal list
    DocMap[name] = doc;
    _pActiveDoc = doc;

    //NOLINTBEGIN
    // connect the signals to the application for the new document
    _pActiveDoc->signalBeforeChange.connect(std::bind(&App::Application::slotBeforeChangeDocument, this, sp::_1, sp::_2));
    _pActiveDoc->signalChanged.connect(std::bind(&App::Application::slotChangedDocument, this, sp::_1, sp::_2));
    _pActiveDoc->signalNewObject.connect(std::bind(&App::Application::slotNewObject, this, sp::_1));
    _pActiveDoc->signalDeletedObject.connect(std::bind(&App::Application::slotDeletedObject, this, sp::_1));
    _pActiveDoc->signalBeforeChangeObject.connect(std::bind(&App::Application::slotBeforeChangeObject, this, sp::_1, sp::_2));
    _pActiveDoc->signalChangedObject.connect(std::bind(&App::Application::slotChangedObject, this, sp::_1, sp::_2));
    _pActiveDoc->signalRelabelObject.connect(std::bind(&App::Application::slotRelabelObject, this, sp::_1));
    _pActiveDoc->signalActivatedObject.connect(std::bind(&App::Application::slotActivatedObject, this, sp::_1));
    _pActiveDoc->signalUndo.connect(std::bind(&App::Application::slotUndoDocument, this, sp::_1));
    _pActiveDoc->signalRedo.connect(std::bind(&App::Application::slotRedoDocument, this, sp::_1));
    _pActiveDoc->signalRecomputedObject.connect(std::bind(&App::Application::slotRecomputedObject, this, sp::_1));
    _pActiveDoc->signalRecomputed.connect(std::bind(&App::Application::slotRecomputed, this, sp::_1));
    _pActiveDoc->signalSkipRecompute.connect(std::bind(&App::Application::slotSkipRecompute, this, sp::_1, sp::_2));
    _pActiveDoc->signalBeforeRecompute.connect(std::bind(&App::Application::slotBeforeRecompute, this, sp::_1));
    _pActiveDoc->signalOpenTransaction.connect(std::bind(&App::Application::slotOpenTransaction, this, sp::_1, sp::_2));
    _pActiveDoc->signalCommitTransaction.connect(std::bind(&App::Application::slotCommitTransaction, this, sp::_1));
    _pActiveDoc->signalAbortTransaction.connect(std::bind(&App::Application::slotAbortTransaction, this, sp::_1));
    _pActiveDoc->signalStartSave.connect(std::bind(&App::Application::slotStartSaveDocument, this, sp::_1, sp::_2));
    _pActiveDoc->signalFinishSave.connect(std::bind(&App::Application::slotFinishSaveDocument, this, sp::_1, sp::_2));
    _pActiveDoc->signalChangePropertyEditor.connect(std::bind(&App::Application::slotChangePropertyEditor, this, sp::_1, sp::_2));
    //NOLINTEND

    // make sure that the active document is set in case no GUI is up
    {
        Base::PyGILStateLocker lock;
        Py::Object active(_pActiveDoc->getPyObject(), true);
        Py::Module("FreeCAD").setAttr(std::string("ActiveDocument"), active);
    }

    signalNewDocument(*_pActiveDoc, createView);

    // set the UserName after notifying all observers
    _pActiveDoc->Label.setValue(userName);
    _pActiveDoc->setStatus(Document::Initializing, false);

    // set the old document active again if the new is temporary
    if (tempDoc && oldActiveDoc)
        setActiveDocument(oldActiveDoc);

    // Nothing to empty, but its ids are to start as an emptied one's do and
    // not at random
    if (tempDoc && clearTemp)
        doc->clearDocument();

    return doc;
}

bool Application::closeDocument(const char* name)
{
    map<string,Document*>::iterator pos = DocMap.find( name );
    if (pos == DocMap.end()) // no such document
        return false;

    OperationScope scope;

    Base::ConsoleRefreshDisabler disabler;

    pos->second->commitImplicitTransaction();

    // Trigger observers before removing the document from the internal map.
    // Some observers might rely on this document still being there.
    signalDeleteDocument(*pos->second);
    // Its edit, if it had one, ended with it; a binding left by one that
    // did not end the usual way must not outlive the document
    _boundTransactions.erase(pos->second);
    // Nor is a step listed in it any more (sec 12.2 rule 4)
    if (_inputDocument == pos->second)
        _inputDocument = nullptr;
    if (_activeTransactionListing == pos->second)
        _activeTransactionListing = nullptr;
    if (_lastStep.listing == pos->second)
        _lastStep.listing = nullptr;
    for (auto &v : _boundTransactions) {
        if (v.second.listing == pos->second)
            v.second.listing = nullptr;
    }

    // For exception-safety use a smart pointer
    if (_pActiveDoc == pos->second)
        setActiveDocument(static_cast<Document*>(nullptr));
    std::unique_ptr<Document> delDoc (pos->second);
    DocMap.erase( pos );
    DocFileMap.erase(FileInfo(delDoc->FileName.getValue()).filePath());

    _objCount = -1;

    // Trigger observers after removing the document from the internal map.
    signalDeletedDocument();

    // Closed from inside a slice of the view-side drain that follows its own
    // load (Document::RestoreDrainGuard): an event the slice let through --
    // a script's timer, a macro. The slice is on the stack with this
    // document and its objects in hand, so it is not deleted here. It is
    // out of the application as any closed document is, and whoever holds
    // the guard deletes it once the slice has unwound
    // (Gui::Document::runDeferredRestoreSlice()).
    if (delDoc->testStatus(Document::RestoreDrain))
        delDoc.release();

    return true;
}

void Application::closeAllDocuments()
{
    Base::FlagToggler<bool> flag(_isClosingAll);
    std::map<std::string,Document*>::iterator pos;
    while((pos = DocMap.begin()) != DocMap.end())
        closeDocument(pos->first.c_str());
}

App::Document* Application::getDocument(const char *Name) const
{
    std::map<std::string,Document*>::const_iterator pos;

    pos = DocMap.find(Name);

    if (pos == DocMap.end())
        return nullptr;

    return pos->second;
}

const char * Application::getDocumentName(const App::Document* doc) const
{
    for (const auto & it : DocMap) {
        if (it.second == doc) {
            return it.first.c_str();
        }
    }

    return nullptr;
}

std::vector<App::Document*> Application::getDocuments() const
{
    std::vector<App::Document*> docs;
    for (const auto & it : DocMap)
        docs.push_back(it.second);
    return docs;
}

std::map<std::string, App::Document*> Application::getDocumentMap() const
{
    return DocMap;
}

std::string Application::getUniqueDocumentName(const char *Name, bool tempDoc) const
{
    if (!Name || *Name == '\0')
        return {};
    std::string CleanName = Base::Tools::getIdentifier(Name);

    // name in use?
    std::map<string,Document*>::const_iterator pos;
    pos = DocMap.find(CleanName);

    if (pos == DocMap.end() || (tempDoc && pos->second->testStatus(Document::TempDoc))) {
        // if not, name is OK
        return CleanName;
    }
    else {
        std::vector<std::string> names;
        names.reserve(DocMap.size());
        for (pos = DocMap.begin(); pos != DocMap.end(); ++pos) {
            if (!tempDoc || !pos->second->testStatus(Document::TempDoc))
                names.push_back(pos->first);
        }
        return Base::Tools::getUniqueName(CleanName, names);
    }
}

App::Document *Application::addPendingDocument(const char *FileName, const char *objName, bool allowPartial)
{
    assert(FileName && FileName[0]);
    assert(objName && objName[0]);
    // A worker opens no file its copy links to: it was not open where the copy
    // was made, or there would be none (WorkerPool::Private::copyDirectory),
    // and what is made here must not come of a file not open there
    // (register 1083)
    if (WorkerPool::serving())
        return nullptr;
    if(allowPartial && _allowPartial)
        return nullptr;
    if(!_isRestoring) {
        std::string currentDoc;
        if (_pActiveDoc)
            currentDoc = _pActiveDoc->getName();
        auto doc = openDocumentPrivate(FileName, FileName, nullptr, false, false, {objName});
        if (!currentDoc.empty()) {
            if (auto restoreDocument = getDocument(currentDoc.c_str()))
                setActiveDocument(restoreDocument);
        }
        return doc;
    }
    if(!_docReloadAttempts[FileName].emplace(objName).second)
        return nullptr;
    auto ret =  _pendingDocMap.emplace(FileName,std::vector<std::string>());
    ret.first->second.emplace_back(objName);
    if(ret.second)
        _pendingDocs.emplace_back(ret.first->first.c_str());
    return nullptr;
}

App::Document* Application::openDocumentAsNew(const char* FileName)
{
    if (!FileName || !FileName[0] || _isRestoring)
        return nullptr;
    std::string currentDoc;
    if (_pActiveDoc)
        currentDoc = _pActiveDoc->getName();
    Document* doc = nullptr;
    try {
        doc = openDocumentPrivate(FileName, FileName, nullptr, false, false, {});
    }
    catch (const Base::Exception& e) {
        FC_ERR("cannot open " << FileName << ": " << e.what());
    }
    if (!currentDoc.empty()) {
        if (auto restoreDocument = getDocument(currentDoc.c_str()))
            setActiveDocument(restoreDocument);
    }
    if (!doc)
        return nullptr;
    DocFileMap.erase(FileInfo(doc->FileName.getValue()).filePath());
    {
        Base::FlagToggler<> naming(doc->d->namesItself, false);
        doc->FileName.setValue("");
    }
    return doc;
}

bool Application::isRestoring() const {
    return _isRestoring || Document::isAnyRestoring();
}

bool Application::isClosingAll() const {
    return _isClosingAll;
}

void Application::noteReleasedVersion(const Document& doc)
{
    if (!_releasedHandled)
        _releasedVersions.insert(doc.getName());
}

void Application::setReleasedVersionsHandled(bool handled)
{
    _releasedHandled = handled;
    if (handled)
        _releasedVersions.clear();
}

int Application::closeReleasedVersions()
{
    // Not inside an operation, and not inside itself: a close is an
    // operation, and may release the pins the closed version held.
    if (_releasedVersions.empty() || _operationDepth > 0 || _closingReleased
            || isRestoring() || _isClosingAll || Document::isAnyRecomputing())
        return 0;
    if (DocumentParams::getClosePinnedVersion() != 1) {
        // Ask keeps it, with no one to ask; keep keeps it.
        _releasedVersions.clear();
        return 0;
    }
    Base::FlagToggler<bool> flag(_closingReleased);
    int closed = 0;
    while (!_releasedVersions.empty()) {
        std::set<std::string> names;
        names.swap(_releasedVersions);
        for (const auto& name : names) {
            Document* doc = getDocument(name.c_str());
            if (!doc || !doc->testStatus(Document::FrozenVersion)
                    || !doc->testStatus(Document::OpenedForPin))
                continue;
            // Pinned again since, or linked to some other way.
            auto in = PropertyXLink::getDocumentInList(doc);
            if (!in[doc].empty())
                continue;
            FC_LOG("closing " << name << ": no link pins it any more");
            if (closeDocument(name.c_str()))
                ++closed;
        }
    }
    return closed;
}

OperationScope::OperationScope()
{
    ++GetApplication()._operationDepth;
}

OperationScope::~OperationScope()
{
    auto& app = GetApplication();
    if (--app._operationDepth == 0 && !app._releasedVersions.empty()) {
        try {
            app.closeReleasedVersions();
        }
        catch (Base::Exception& e) {
            e.ReportException();
        }
        catch (...) {
            FC_ERR("closing released versions failed");
        }
    }
}

struct DocTiming {
    FC_DURATION_DECLARE(d1);
    FC_DURATION_DECLARE(d2);
    DocTiming() {
        FC_DURATION_INIT(d1);
        FC_DURATION_INIT(d2);
    }
};

class DocOpenGuard {
public:
    bool &flag;
    fastsignals::signal<void ()> &signal;
    DocOpenGuard(bool &f, fastsignals::signal<void ()> &s)
        :flag(f),signal(s)
    {
        flag = true;
    }
    ~DocOpenGuard() {
        if(flag) {
            flag = false;
            try {
                signal();
            }
            catch (const boost::exception&) {
                // reported by code analyzers
                Base::Console().Warning("~DocOpenGuard: Unexpected boost exception\n");
            }
        }
    }
};

Document* Application::openDocument(const char * FileName, bool createView) {
    std::vector<std::string> filenames(1,FileName);
    auto docs = openDocuments(filenames, nullptr, nullptr, nullptr, createView);
    if(!docs.empty())
        return docs.front();
    return nullptr;
}

void Application::restoreDocument(Document& doc)
{
    if (_isRestoring) {
        // Inside an open: its end is said once, by the open
        doc.revert();
        return;
    }
    // As openDocuments() brackets its files: the program filling the
    // document in, and the end of it said -- also when the read throws
    Document::UserEditSuspend loading;
    DocOpenGuard guard(_isRestoring, signalFinishOpenDocument);
    signalStartOpenDocument();
    doc.revert();
}

Document *Application::getDocumentByPath(const char *path, PathMatchMode checkCanonical) const {
    if(!path || !path[0])
        return nullptr;
    if(DocFileMap.empty()) {
        for(const auto &v : DocMap) {
            const auto &file = v.second->FileName.getStrValue();
            if(!file.empty())
                DocFileMap[FileInfo(file.c_str()).filePath()] = v.second;
        }
    }
    auto it = DocFileMap.find(FileInfo(path).filePath());
    if(it != DocFileMap.end())
        return it->second;

    if (checkCanonical == PathMatchMode::MatchAbsolute)
        return nullptr;

    // A file that is not there is no document's, though one that is open may
    // have had it there: a link to a missing file was given such a document
    if (DocMap.empty() || !QFileInfo::exists(QString::fromUtf8(path)))
        return nullptr;
    const std::string key = FileHistory::pathKey(path);
    for (const auto &v : DocMap) {
        const auto &file = v.second->FileName.getStrValue();
        if (!file.empty() && FileHistory::pathKey(file) == key)
            return v.second;
    }
    return nullptr;
}

std::vector<Document*> Application::openDocuments(const std::vector<std::string> &filenames,
                                                  const std::vector<std::string> *paths,
                                                  const std::vector<std::string> *labels,
                                                  std::vector<std::string> *errs,
                                                  bool createView)
{
    OperationScope scope;   // sec 27.38
    std::vector<Document*> res(filenames.size(), nullptr);
    if (filenames.empty())
        return res;

    if (errs)
        errs->resize(filenames.size());

    // Opening is the program filling documents in, also when a command asked
    // for it. Declared ahead of the open guard, so that what its destructor
    // signals -- the end of the open -- still runs inside this scope.
    Document::UserEditSuspend loading;

    DocOpenGuard guard(_isRestoring, signalFinishOpenDocument);
    _pendingDocs.clear();
    _pendingDocsReopen.clear();
    _pendingDocMap.clear();
    _docReloadAttempts.clear();

    signalStartOpenDocument();

    _allowPartial = !DocumentParams::getNoPartialLoading();

    for (auto &name : filenames)
        _pendingDocs.emplace_back(name.c_str());

    std::map<DocumentT, DocTiming> timings;

    FC_TIME_INIT(t);
    // Two stages that sit outside the per-document restore/postprocess pair
    // and are big enough at scale to be worth naming: attaching external
    // links, and everything the open still does once the documents are back
    // (activation, and whatever the GUI hangs off it).
    FC_DURATION_DECL_INIT2(dLinks, dSort);
    FC_DURATION_DECL_INIT2(dClose, dFinish);

    std::vector<DocumentT> openedDocs;

    // One may be closed under this: the sequence below says how it is going,
    // the progress bar runs events for that, and one of them -- a script's
    // timer, a macro -- closes it. It is let go of here, or it was made the
    // active document, and given to the caller, once it was gone
    // Its place in the result stays, empty and with its error: a caller has
    // lists of its own beside it (DocumentRecovery)
    std::vector<Document*> docs;
    fastsignals::scoped_connection closed = signalDeleteDocument.connect(
        [&res, &docs, errs](const Document& doc) {
            for (std::size_t i = 0; i < res.size(); ++i) {
                if (res[i] == &doc) {
                    res[i] = nullptr;
                    if (errs)
                        (*errs)[i] = "closed while it was being opened";
                }
            }
            std::replace(docs.begin(), docs.end(), const_cast<Document*>(&doc),
                         static_cast<Document*>(nullptr));
        });

    int pass = 0;
    do {
        std::set<App::DocumentT> newDocs;
        for (std::size_t count=0;; ++count) {
            std::string name = std::move(_pendingDocs.front());
            _pendingDocs.pop_front();
            bool isMainDoc = (pass == 0 && count < filenames.size());

            try {
                _objCount = -1;
                std::vector<std::string> objNames;
                if (_allowPartial) {
                    auto it = _pendingDocMap.find(name);
                    if (it != _pendingDocMap.end()) {
                        if(isMainDoc)
                            it->second.clear();
                        else
                            objNames.swap(it->second);
                        _pendingDocMap.erase(it);
                    }
                }

                FC_TIME_INIT(t1);
                DocTiming timing;

                const char *path = name.c_str();
                const char *label = nullptr;
                if (isMainDoc) {
                    if (paths && paths->size()>count)
                        path = (*paths)[count].c_str();

                    if (labels && labels->size()>count)
                        label = (*labels)[count].c_str();
                }

                auto doc = openDocumentPrivate(path, name.c_str(), label, isMainDoc, createView, std::move(objNames));
                FC_DURATION_PLUS(timing.d1,t1);
                if (doc) {
                    timings[doc].d1 += timing.d1;
                    newDocs.emplace(doc);
                }

                if (isMainDoc)
                    res[count] = doc;
                _objCount = -1;
            }
            catch (const Base::Exception &e) {
                e.ReportException();
                if (!errs && isMainDoc)
                    throw;
                if (errs && isMainDoc)
                    (*errs)[count] = e.what();
                else
                    Base::Console().Error("Exception opening file: %s [%s]\n", name.c_str(), e.what());
            }
            catch (const std::exception &e) {
                if (!errs && isMainDoc)
                    throw;
                if (errs && isMainDoc)
                    (*errs)[count] = e.what();
                else
                    Base::Console().Error("Exception opening file: %s [%s]\n", name.c_str(), e.what());
            }
            catch (...) {
                if (errs) {
                    if (isMainDoc)
                        (*errs)[count] = "unknown error";
                }
                else {
                    _pendingDocs.clear();
                    _pendingDocsReopen.clear();
                    _pendingDocMap.clear();
                    throw;
                }
            }

            if (_pendingDocs.empty()) {
                if(_pendingDocsReopen.empty())
                    break;
                _pendingDocs = std::move(_pendingDocsReopen);
                _pendingDocsReopen.clear();
                for(const auto &file : _pendingDocs) {
                    auto doc = getDocumentByPath(file.c_str());
                    if(doc)
                        closeDocument(doc->getName());
                }
            }
        }

        ++pass;
        _pendingDocMap.clear();

        docs.clear();
        docs.reserve(newDocs.size());
        FC_TIME_INIT(tLinks);
        for(const auto &d : newDocs) {
            auto doc = d.getDocument();
            if(!doc)
                continue;
            // Notify PropertyXLink to attach newly opened documents and restore
            // relevant external links
            PropertyXLink::restoreDocument(*doc);
            docs.push_back(doc);
        }
        FC_DURATION_PLUS(dLinks, tLinks);

        FC_TIME_INIT(tSeq);
        Base::SequencerLauncher seq("Postprocessing...", docs.size());

        // After external links has been restored, we can now sort the document
        // according to their dependency order.
        try {
            docs = Document::getDependentDocuments(docs, true);
        } catch (Base::Exception &e) {
            e.ReportException();
        }
        FC_DURATION_PLUS(dSort, tSeq);
        for(auto it=docs.begin(); it!=docs.end();) {
            auto doc = *it;
            if (!doc) {
                it = docs.erase(it);
                continue;
            }

            // It is possible that the newly opened document depends on an existing
            // document, which will be included with the above call to
            // Document::getDependentDocuments(). Make sure to exclude that.
            if(!newDocs.count(doc)) {
                it = docs.erase(it);
                continue;
            }

            // Nor one asked for that was open already, and was not read here:
            // finished once more, it counted as unchanged and as recomputed,
            // and one open in part could be closed to be read again, with the
            // changes it was kept for (register 1420)
            if (!doc->testStatus(Document::Restoring) && !doc->testStatus(Document::VersionDoc)) {
                it = docs.erase(it);
                continue;
            }

            auto &timing = timings[doc];
            FC_TIME_INIT(t1);
            // A version's document was restored when it was opened, whole or
            // in part (Document::openFileVersion): nothing is left to finish.
            if (doc->testStatus(Document::VersionDoc)) {
                openedDocs.emplace_back(doc);
                it = docs.erase(it);
                continue;
            }
            // Finalize document restoring with the correct order
            // One without its file has none to be read again from
            if(doc->afterRestore(true) || !doc->isSaved()) {
                openedDocs.emplace_back(doc);
                it = docs.erase(it);
            } else {
                ++it;
                // Here means this is a partial loaded document, and we need to
                // reload it fully because of touched objects. The reason of
                // reloading a partial document with touched object is because
                // partial document is supposed to be readonly, while a
                // 'touched' object requires recomputation. And an object may
                // become touched during restoring if externally linked
                // document time stamp mismatches with the stamp saved.
                _pendingDocs.emplace_back(doc->FileName.getValue());
                _pendingDocMap.erase(doc->FileName.getValue());
            }
            FC_DURATION_PLUS(timing.d2,t1);
            seq.next();
        }
        // Close the document for reloading
        FC_TIME_INIT(tClose);
        // A copy: each is taken out of the list as it closes
        for(const auto doc : std::vector<Document*>(docs)) {
            if(std::find(docs.begin(), docs.end(), doc) != docs.end() && doc)
                closeDocument(doc->getName());
        }
        FC_DURATION_PLUS(dClose, tClose);

    }while(!_pendingDocs.empty());

    FC_TIME_INIT(tFinish);

    // Set the active document using the first successfully restored main
    // document (i.e. documents explicitly asked for by caller).
    for (auto doc : res) {
        if (doc) {
            setActiveDocument(doc);
            break;
        }
    }
    FC_DURATION_PLUS(dFinish, tFinish);

    for (auto &doc : openedDocs) {
        auto &timing = timings[doc];
        FC_DURATION_LOG(timing.d1, doc.getDocumentName() << " restore");
        FC_DURATION_LOG(timing.d2, doc.getDocumentName() << " postprocess");
    }
    FC_DURATION_LOG(dLinks, "external links");
    FC_DURATION_LOG(dSort, "dependency sort");
    FC_DURATION_LOG(dClose, "reload close");
    FC_DURATION_LOG(dFinish, "activate");
    FC_TIME_LOG(t,"total");
    _isRestoring = false;

    signalFinishOpenDocument();
    return res;
}

Document* Application::openDocumentPrivate(const char * FileName,
        const char *propFileName, const char *label,
        bool isMainDoc, bool createView,
        std::vector<std::string> &&objNames)
{
    // The document loader's chokepoint (F1, docs/Sandbox.md 7.29):
    // openDocument, openDocuments, loadFile and a link's
    // addPendingDocument all funnel here, so a guest that reached any of
    // them -- by name through Gui.runCommand("Std_RecentFiles"), or
    // directly -- is answered once, for the path.  Before the existence
    // check below, which is itself an answer about the host's disk.
    ExpressionSecurity::checkHostPath(ExpressionSecurity::Permission::FsRead,
                                      FileName ? FileName : "");

    // A document of a file named for a version or a branch (docs/
    // TransactionLogJournal.md sec 27.7, 27.23, 27.24): `<file>@v<num>`, the frozen
    // instance a pin shows; `<file>@<branch>@v<num>`, an editable instance
    // at that version; `<file>@<branch>@`, the branch's tip -- whatever
    // document holds the branch, or its head opened as an editable instance.
    {
        FileHistory::NameParts parts;
        if (FileHistory::parseName(FileName ? FileName : "", parts)) {
            // One read in part (sec 35 L8) goes on to openFileVersion(), which
            // reads it again when more of it is asked for, or all of it.
            if (Document* open = getDocumentByPath(FileName)) {
                bool enough = !open->testStatus(Document::PartialDoc);
                if (!enough && !isMainDoc && !objNames.empty()) {
                    enough = true;
                    for (const auto& name : objNames) {
                        auto obj = open->getObject(name.c_str());
                        enough = enough && obj && !obj->testStatus(App::PartialObject);
                    }
                }
                if (enough)
                    return isMainDoc ? open : nullptr;
            }
            std::string reason;
            auto history = FileHistory::openFile(parts.file, &reason);
            if (!history)
                THROWM(Base::FileSystemError, "no history in '" + parts.file + "': " + reason)
            // Asked for by a link resolving (the objects it wants are named):
            // opened for a pin, offered for closing when its pins go (27.30).
            const bool forLinks = !objNames.empty();
            if (DocumentParams::getNoPartialLoading())
                objNames.clear();
            Document* doc = Document::openFileBranch(history, parts.branch, parts.version,
                                                     isMainDoc && createView, objNames);
            if (forLinks && doc->testStatus(Document::FrozenVersion))
                doc->setStatus(Document::OpenedForPin, true);
            // Named as it was asked for: the history knows the file by its
            // canonical path, and a link keys it by the path it reads
            // (PropertyLinks' DocInfo, the spelling given) -- on macOS a
            // file under $TMPDIR is /var/... to the one and /private/var/...
            // to the other, and the link would never find the version
            {
                const std::string named = doc->FileName.getStrValue();
                std::string base = named;
                FileHistory::splitVersion(base);
                if (!base.empty() && base != parts.file
                    && FileHistory::samePath(base, parts.file)) {
                    Base::FlagToggler<> quiet(doc->d->bookkeeping, false);
                    Base::FlagToggler<> naming(doc->d->namesItself, false);
                    doc->FileName.setValue(parts.file + named.substr(base.size()));
                }
            }
            if (!DocFileMap.empty())
                DocFileMap[FileInfo(doc->FileName.getValue()).filePath()] = doc;
            return doc;
        }
    }

    FileInfo File(FileName);

    if (!File.exists()) {
        std::stringstream str;
        str << "File '" << FileName << "' does not exist!";
        // Not followed, only pointed at: a plain Save of a standard-format
        // file writes the current format beside it under the other extension
        // (Document::getSaveFileName), and whatever links the old name --
        // another document, the recent file list -- is left naming it.
        std::string sibling = Document::findSiblingFile(FileName);
        if (!sibling.empty())
            str << " '" << FileInfo(sibling).fileName()
                << "' is beside it -- it may have been saved in another format.";
        THROWM(Base::FileSystemError, str.str().c_str())
    }

    // Before creating a new document we check whether the document is already
    // open, by this path or by another one to the same file: two documents of
    // one file each saved over what the other had changed (register 1100)
    auto doc = getDocumentByPath(File.filePath().c_str(), PathMatchMode::MatchCanonical);
    std::string openAs;
    if(doc) {
        // Not one that is whole and could not find all its links
        // (PartialRestore). It has all its objects, and may have been edited:
        // read again, it was closed for that with no question (register 1377)
        if(doc->testStatus(App::Document::PartialDoc)) {
            // Here means a document is already partially loaded, but the document
            // is requested again, either partial or not. We must check if the
            // document contains the required object

            // Closed, a change in it would be gone, and it cannot be saved as
            // it is: it stays (register 1389)
            const bool changed = doc->isChanged();
            if(isMainDoc) {
                if (changed) {
                    if (doc->testStatus(App::Document::PartialDoc))
                        FC_WARN("'" << doc->Label.getValue() << "' is open in part and has changes, "
                                "so the rest of it is not loaded. To load it, close it and open it "
                                "again");
                    return doc;
                }
                // Main document must be open fully, so close and reopen. By
                // the path it was open by, as one open in full stays: the
                // links into it know it by that, and by another path to the
                // file they were left with nothing (register 1100)
                openAs = doc->FileName.getStrValue();
                closeDocument(doc->getName());
                doc = nullptr;
                if (!openAs.empty() && FileInfo(openAs).exists()) {
                    if (propFileName == FileName)
                        propFileName = openAs.c_str();
                    FileName = openAs.c_str();
                    File.setFile(openAs);
                }
            } else if(_allowPartial) {
                bool reopen = false;
                for(const auto &name : objNames) {
                    auto obj = doc->getObject(name.c_str());
                    if(!obj || obj->testStatus(App::PartialObject)) {
                        if (changed) {
                            FC_WARN("'" << doc->Label.getValue() << "' is open in part and has "
                                    "changes, so '" << name << "' is not loaded from it");
                            return nullptr;
                        }
                        reopen = true;
                        // NOTE: We are about to reload this document with
                        // extra objects. However, it is possible to repeat
                        // this process several times, if it is linked by
                        // multiple documents and each with a different set of
                        // objects. To partially solve this problem, we do not
                        // close and reopen the document immediately here, but
                        // add it to _pendingDocsReopen to delay reloading.
                        for(auto obj : doc->getObjects())
                            objNames.emplace_back(obj->getNameInDocument());
                        _pendingDocMap[doc->FileName.getValue()] = std::move(objNames);
                        break;
                    }
                }
                if(!reopen)
                    return nullptr;
            }

            if(doc) {
                if (changed)
                    return nullptr;
                // by the path it is open by, which its objects are noted under
                _pendingDocsReopen.emplace_back(doc->FileName.getValue());
                return nullptr;
            }
        }

        if(!isMainDoc)
            return nullptr;
        else if(doc)
            return doc;
    }

    std::string name;
    if(propFileName != FileName) {
        FileInfo fi(propFileName);
        name = fi.fileNamePure();
    }else
        name = File.fileNamePure();

    // Use the same name for the internal and user name.
    // The file name is UTF-8 encoded which means that the internal name will be modified
    // to only contain valid ASCII characters but the user name will be kept.
    if(!label)
        label = name.c_str();
    Document* newDoc = nullptr;
    {
        Base::FlagToggler<> forFile(newForFile);
        newDoc = newDocument(name.c_str(),label,isMainDoc && createView);
    }
    newDoc->d->openedInGroup = getInputGroup();

    // Who the document is, not a change to it (docs/TransactionLogJournal.md sec
    // 27.9): outside any transaction, so it joins none that is open, which
    // the restore below would commit in every document (sec 27.15).
    {
        Base::FlagToggler<> quiet(newDoc->d->bookkeeping, false);
        Base::FlagToggler<> naming(newDoc->d->namesItself, false);
        newDoc->FileName.setValue(propFileName==FileName?File.filePath():propFileName);
    }

    try {
        // read the document
        newDoc->restore(File.filePath().c_str(),true,objNames);
        // Before anything looks for the file among the documents: a link does,
        // once all are read (register 1363)
        if (newDoc->testStatus(Document::RestoreError)) {
            newDoc->setIncomplete();
            // (closed below)
            if (!Document::KeepIncomplete::active())
                newDoc->throwIncomplete();
        }
        else if(!DocFileMap.empty())
            DocFileMap[FileInfo(newDoc->FileName.getValue()).filePath()] = newDoc;
        return newDoc;
    }
    // if the project file itself is corrupt then
    // close the document
    catch (const Base::FileException &) {
        closeDocument(newDoc->getName());
        throw;
    }
    catch (const std::ios_base::failure&) {
        closeDocument(newDoc->getName());
        throw;
    }
    // but for any other exceptions leave it open to give the
    // user a chance to fix it: not as the file, which has more in it. Nor
    // where nobody is there to be shown it
    catch (...) {
        if (Document::KeepIncomplete::active())
            newDoc->setIncomplete(
                sentence(QT_TRANSLATE_NOOP("App", "the reading ended with an error")));
        else
            closeDocument(newDoc->getName());
        throw;
    }
}

namespace
{

/// A size to make room for: rounded up
std::string megabytes(std::uintmax_t bytes)
{
    return std::to_string((bytes + 999999) / 1000000) + " MB";
}

/// The room there is: rounded down
std::string megabytesFree(std::uintmax_t bytes)
{
    return bytes < 1000000 ? std::string("less than 1 MB") : std::to_string(bytes / 1000000) + " MB";
}

/// The bytes free where `path` is, or will be; all of them where that is not
/// known, which then says nothing of the disk
std::uintmax_t freeAt(const std::string& path)
{
    std::error_code error;
    const auto space = std::filesystem::space(std::filesystem::u8path(path), error);
    if (error) {
        return std::numeric_limits<std::uintmax_t>::max();
    }
    // libc++ gives -1, its "not known", for no byte at all
    return space.available == static_cast<std::uintmax_t>(-1) ? 0 : space.available;
}

/// `lost` as a sentence has them: each once, the first few by name
std::string named(std::vector<std::string> lost)
{
    std::sort(lost.begin(), lost.end());
    lost.erase(std::unique(lost.begin(), lost.end()), lost.end());
    std::string out;
    const std::size_t shown = std::min<std::size_t>(lost.size(), 10);
    for (std::size_t i = 0; i < shown; ++i) {
        out += (i ? ", " : "") + lost[i];
    }
    if (lost.size() > shown) {
        out += " and " + std::to_string(lost.size() - shown) + " more";
    }
    return out;
}

/// What a recovery that failed says: nothing is lost, and where it is
std::string notRecovered(const std::string& dir, const std::string& why)
{
    std::uintmax_t size = 0;
    std::error_code error;
    for (auto it = std::filesystem::recursive_directory_iterator(
             std::filesystem::u8path(dir), error);
         !error && it != std::filesystem::recursive_directory_iterator(); it.increment(error)) {
        std::error_code none;
        if (it->is_regular_file(none)) {
            const auto bytes = it->file_size(none);
            size += none ? 0 : bytes;
        }
    }
    const std::string app = Application::Config()["ExeName"];
    std::string text = "The session could not be recovered: " + why
        + ". Nothing was lost: all of it is still in the folder '" + dir + "'. ";
    // Its log is copied, and its last saved state written out once
    const std::string cache = Application::getUserCachePath();
    const std::uintmax_t room = freeAt(cache);
    if (room < size + 10000000) {
        text += "The disk with '" + cache + "' has " + megabytesFree(room)
            + " free, and recovering may take up to " + megabytes(size + 10000000)
            + ": make room there first. ";
    }
    return text + app + " offers the session again when it starts next.";
}

/// The rebuilt document on the disk, enough of it to be recovered from its
/// own directory if this process ends now; throws where it cannot be said
void settleRecovered(Document& doc)
{
    auto log = doc.getTransactionLog();
    if (!log) {
        THROWM(Base::RuntimeError, "the recovered document has no history")
    }
    log->flush();
    const std::string dir = doc.TransientDir.getStrValue();
    if (!CrashRecovery::syncStore(log->path())) {
        THROWM(Base::RuntimeError, "its history could not be written to the disk")
    }
    for (const char* sub : {"/history", "/blobs", ""}) {
        CrashRecovery::syncDirectory(dir + sub);
    }
    CrashRecovery::syncDirectory(FileInfo(dir).dirPath());
    CrashRecovery::step("durable");
}

/// What to say of a document recovered but not whole, empty for one that is:
/// what is `lost`, and the attached files there is no room to write out.
std::string notWhole(const Document& doc, const std::string& dir,
                     const std::vector<std::string>& lost, const std::string& held)
{
    std::string text;
    if (!lost.empty()) {
        text = "'" + doc.Label.getStrValue() + "' was recovered, but not all of it. This could "
               "not be read: " + named(lost) + ". The session it comes from is kept in the folder '"
            + dir + "', and is offered again at the next start.";
        if (!held.empty()) {
            text += " " + sentence(
                QT_TRANSLATE_NOOP("App", "It may be in '%1', which cannot be read now: another "
                                  "program may have it open. Close it there, and recover the "
                                  "session again before you save."),
                {held});
        }
    }
    std::vector<std::string> unwritten;
    std::uintmax_t size = 0;
    std::vector<Property*> props;
    for (auto obj : doc.getObjects()) {
        props.clear();
        obj->getPropertyList(props);
        for (auto prop : props) {
            auto file = Base::freecad_dynamic_cast<PropertyFileIncluded>(prop);
            if (file && file->getBlob() && file->getBlob()->inArchive()) {
                size += file->getBlob()->size();
                unwritten.push_back(std::string(obj->getNameInDocument()) + "." + prop->getName());
            }
        }
    }
    const std::string at = doc.TransientDir.getStrValue();
    const std::uintmax_t room = freeAt(at);
    if (!unwritten.empty() && room < size + 1000000) {
        text += (text.empty() ? "'" + doc.Label.getStrValue() + "' was recovered. " : " ")
            + std::to_string(unwritten.size()) + " of its attached files cannot be opened, or not "
              "all of them, until there is room for them: they take " + megabytes(size)
            + ", and the disk with '" + at + "' has " + megabytesFree(room) + " free. They are: "
            + named(unwritten) + ". Make room before you go on working in it.";
    }
    return text;
}

}  // namespace

Document* Application::recoverDocument(const char* transientDir, bool createView)
{
    if (DocumentParams::getTransactionLog() == 0)
        THROWM(Base::RuntimeError, "recovery from the transaction log needs the log on")
    const std::string dir(transientDir);
    if (!FileInfo(dir + "/history/log.db").exists())
        THROWM(Base::FileSystemError, std::string("no transaction log in ") + dir)
    const auto info = CrashRecovery::look(dir);
    if (!info.trouble.empty()) {
        THROWM(Base::RuntimeError, notRecovered(dir, info.trouble))
    }
    std::string name = info.fileName.empty() ? std::string("Recovered")
                                             : FileInfo(info.fileName).fileNamePure();
    const std::string label = info.label.empty() ? name : info.label;
    Document* doc = newDocument(name.c_str(), label.c_str(), createView);
    // The history carries on across the crash (sec 25.3): undo is on for the
    // recovered document whatever a new one gets, so its stacks are rebuilt.
    doc->setUndoMode(1);
    // `dir` is the only place the session is until this document can be
    // recovered from its own directory: read, never emptied, and removed as
    // the last thing (docs/TransactionLogJournal.md sec 25.9, register 857).
    CrashRecovery::setLastNotice({});
    CrashRecovery::Run run;
    const std::string docName = doc->getName();
    std::string why;
    try {
        if (!doc->getTransactionLog()) {
            why = sentence(QT_TRANSLATE_NOOP(
                "App", "the new document could not be given a folder of its own"));
        }
        else if (doc->recoverFromLog(dir)) {
            settleRecovered(*doc);
        }
        else {
            why = sentence(QT_TRANSLATE_NOOP("App", "the report view says why"));
        }
    }
    catch (const Base::Exception& e) {
        why = e.what();
    }
    catch (const std::exception& e) {
        why = e.what();
    }
    catch (...) {
        why = sentence(QT_TRANSLATE_NOOP("App", "an unknown error"));
    }
    if (!why.empty()) {
        const std::string text = notRecovered(dir, why);
        closeDocument(docName.c_str());
        THROWM(Base::RuntimeError, text)
    }
    const std::vector<std::string> lost = run.lost();
    const std::string notice = notWhole(*doc, dir, lost, run.heldFile());
    CrashRecovery::setLastNotice(notice);
    if (!notice.empty()) {
        Base::Console().userWarning(doc->Label.getStrValue(), "%s\n", notice.c_str());
    }
    if (!lost.empty()) {
        CrashRecovery::noteRecovered(dir, lost);
    }
    else {
        CrashRecovery::retire(dir, doc->getFileHistory().directory() + "/blobs");
    }
    return doc;
}

Document* Application::getActiveDocument() const
{
    return _pActiveDoc;
}

void Application::setActiveDocument(Document* pDoc)
{
    _pActiveDoc = pDoc;

    // make sure that the active document is set in case no GUI is up
    if (pDoc) {
        Base::PyGILStateLocker lock;
        Py::Object active(pDoc->getPyObject(), true);
        Py::Module("FreeCAD").setAttr(std::string("ActiveDocument"),active);
    }
    else {
        Base::PyGILStateLocker lock;
        Py::Module("FreeCAD").setAttr(std::string("ActiveDocument"),Py::None());
    }

    if (pDoc)
        signalActiveDocument(*pDoc);
}

void Application::setActiveDocument(const char *Name)
{
    // If no active document is set, resort to a default.
    if (*Name == '\0') {
        _pActiveDoc = nullptr;
        return;
    }

    std::map<std::string,Document*>::iterator pos;
    pos = DocMap.find(Name);

    if (pos != DocMap.end()) {
        setActiveDocument(pos->second);
    }
    else {
        std::stringstream s;
        s << "Try to activate unknown document '" << Name << "'";
        THROWM(Base::RuntimeError, s.str())
    }
}

static int _TransSignalCount;
static bool _TransSignalled;
Application::TransactionSignaller::TransactionSignaller(bool abort, bool signal)
    :abort(abort)
{
    ++_TransSignalCount;
    if(signal && !_TransSignalled) {
        _TransSignalled = true;
        GetApplication().signalBeforeCloseTransaction(abort);
    }
}

Application::TransactionSignaller::~TransactionSignaller() {
    if(--_TransSignalCount == 0 && _TransSignalled) {
        _TransSignalled = false;
        std::string errMsg;
        try {
            GetApplication().signalCloseTransaction(abort);
        }catch(Base::Exception &e) {
            e.ReportException();
            errMsg = e.what();
        }catch(std::exception &e) {
            errMsg = e.what();
        }catch(...) {
            errMsg = "Unknown exception";
        }
        if(errMsg.size()) {
            FC_WARN("Exception on signal close transaction " << errMsg);
            errMsg.clear();
        }
    }
}

std::string Application::getHomePath()
{
    return mConfig["AppHomePath"];
}

std::string Application::getExecutableName()
{
    return mConfig["ExeName"];
}

std::string Application::getTempPath()
{
    return mConfig["AppTempPath"];
}

std::string Application::getTempFileName(const char* FileName)
{
    return Base::FileInfo::getTempFileName(FileName, getTempPath().c_str());
}

std::string Application::getUserCachePath()
{
    return mConfig["UserCachePath"];
}

std::string Application::getUserQtCachePath()
{
    if (mConfig.count("UserCacheMade")) {
        return getUserCachePath();
    }
    return QStandardPaths::writableLocation(QStandardPaths::CacheLocation).toStdString();
}

std::string Application::getUserConfigPath()
{
    return mConfig["UserConfigPath"];
}

std::string Application::getUserAppDataDir()
{
    return mConfig["UserAppData"];
}

std::string Application::getUserMacroDir()
{
    return mConfig["UserMacroPath"];
}

std::string Application::getResourceDir()
{
#ifdef RESOURCEDIR
    // #6892: Conda may inject null characters => remove them
    std::string path = std::string(RESOURCEDIR).c_str();
    path.append("/");
    QDir dir(QString::fromStdString(path));
    if (dir.isAbsolute())
        return path;
    return mConfig["AppHomePath"] + path;
#else
    return mConfig["AppHomePath"];
#endif
}

std::string Application::getLibraryDir()
{
#ifdef LIBRARYDIR
    // #6892: Conda may inject null characters => remove them
    std::string path = std::string(LIBRARYDIR).c_str();
    QDir dir(QString::fromStdString(path));
    if (dir.isAbsolute())
        return path;
    return mConfig["AppHomePath"] + path;
#else
    return mConfig["AppHomePath"] + "lib";
#endif
}

std::string Application::getHelpDir()
{
#ifdef DOCDIR
    // #6892: Conda may inject null characters => remove them
    std::string path = std::string(DOCDIR).c_str();
    path.append("/");
    QDir dir(QString::fromStdString(path));
    if (dir.isAbsolute())
        return path;
    return mConfig["AppHomePath"] + path;
#else
    return mConfig["DocPath"];
#endif
}

int Application::checkLinkDepth(int depth, MessageOption option)
{
    if (_objCount < 0) {
        _objCount = 0;
        for (auto &v : DocMap) {
            _objCount += v.second->countObjects();
        }
    }

    if (depth > _objCount + 2) {
        const char *msg = "Link recursion limit reached. "
                "Please check for cyclic reference.";
        switch (option) {
        case MessageOption::Quiet:
            return 0;
        case MessageOption::Error:
            FC_ERR(msg);
            return 0;
        case MessageOption::Throw:
            THROWM(Base::RuntimeError, msg)
        }
    }

    return _objCount + 2;
}

std::set<DocumentObject *> Application::getLinksTo(
        const DocumentObject *obj, int options, int maxCount) const
{
    std::set<DocumentObject *> links;
    if(!obj) {
        for(auto &v : DocMap) {
            v.second->getLinksTo(links,obj,options,maxCount);
            if(maxCount && (int)links.size()>=maxCount)
                break;
        }
    } else {
        std::set<Document*> docs;
        for(auto o : obj->getInList()) {
            if(o && o->isAttachedToDocument() && docs.insert(o->getDocument()).second) {
                o->getDocument()->getLinksTo(links,obj,options,maxCount);
                if(maxCount && (int)links.size()>=maxCount)
                    break;
            }
        }
    }
    return links;
}

bool Application::hasLinksTo(const DocumentObject *obj) const {
    return !getLinksTo(obj,0,1).empty();
}

ParameterManager & Application::GetSystemParameter()
{
    return *_pcSysParamMngr;
}

ParameterManager & Application::GetUserParameter()
{
    return *_pcUserParamMngr;
}

Base::Reference<ParameterManager> Application::GetParameterSet(const char* sName) const
{
    auto it = mpcPramManager.find(sName);
    if ( it != mpcPramManager.end() )
        return it->second;
    else
        return nullptr;
}

const std::map<std::string,Base::Reference<ParameterManager>> &
Application::GetParameterSetList() const
{
    return mpcPramManager;
}

Base::Reference<ParameterManager> Application::AddParameterSet(std::string &name, const std::string &filename)
{
    Base::Reference<ParameterManager> manager;
    if (filename.empty()) {
        auto it = mpcPramManager.find(name.c_str());
        if ( it == mpcPramManager.end() ) {
            manager = ParameterManager::Create();
            manager->CreateDocument();
            mpcPramManager[name.c_str()] = manager;
        } else
            manager = it->second;
        return manager;
    }

    std::string pathPrefix = getUserAppDataDir();

    QFileInfo fdest;
    std::string basename(name);
    for (int i=1; ;++i) {
        fdest = QFileInfo(QStringLiteral("%1/settings/%2.FCParam").arg(
                    QString::fromUtf8(pathPrefix.c_str()), QString::fromUtf8(name.c_str())));
        if (!fdest.exists() && !mpcPramManager.count(name.c_str()))
            break;
        name = basename + "(" + std::to_string(i) + ")";
    }

    QDir().mkpath(fdest.absolutePath());

    QFileInfo fi(QString::fromUtf8(filename.c_str()));
    QFile::copy(fi.filePath(), fdest.filePath());

    manager = ParameterManager::Create();
    mpcPramManager[name.c_str()] = manager;
    manager->SetSerializer(new ParameterSerializer(
                fdest.canonicalFilePath().toUtf8().constData()));
    try {
        manager->LoadOrCreateDocument();
        manager->SetASCII("Name", name);
        if (!fdest.exists())
            manager->SaveDocument(); // make sure the file exists
    } catch (Base::Exception &e) {
        e.ReportException();
    }
    return manager;
}

bool Application::RenameParameterSet(const char *sName, const Base::Reference<ParameterManager> &hManager)
{
    if (!sName || !sName[0] || !hManager
            || hManager == _pcUserParamMngr || hManager == _pcSysParamMngr)
        return false;
    for (auto it = mpcPramManager.begin(); it != mpcPramManager.end(); ++it) {
        if (it->second == hManager) {
            if (it->first != sName) {
                mpcPramManager[sName] = hManager;
                mpcPramManager.erase(it);
                if (hManager->HasSerializer()) {
                    QFileInfo fi(QString::fromUtf8(hManager->GetSerializeFileName().c_str()));
                    QFileInfo fdest(QStringLiteral("%1/%2.FCParam").arg(
                                fi.absolutePath(), QString::fromUtf8(sName)));
                    if (fi.exists())
                        QFile::rename(fi.absoluteFilePath(), fdest.absoluteFilePath());
                    hManager->SetSerializer(new ParameterSerializer(
                                fdest.canonicalFilePath().toUtf8().constData()));
                }
            }
            return true;
        }
    }

    return false;
}

void Application::RemoveParameterSet(const char* sName)
{
    auto it = mpcPramManager.find(sName);
    // Must not delete user or system parameter
    if ( it == mpcPramManager.end() || it->second == _pcUserParamMngr || it->second == _pcSysParamMngr )
        return;
    const auto &path = it->second->GetSerializeFileName();
    if (!path.empty()) {
        Base::FileInfo fi(path);
        fi.deleteFile();
    }
    mpcPramManager.erase(it);
}

void Application::RefreshParameterSet(bool savefirst)
{
    std::map<std::string, Base::Reference<ParameterManager>> tmp;
    for (auto it = mpcPramManager.begin(); it != mpcPramManager.end();) {
        if (savefirst && it->second->HasSerializer())
            it->second->SaveDocument();
        if (it->second != _pcUserParamMngr
                && it->second != _pcSysParamMngr
                && it->second->HasSerializer())
        {
            tmp[it->first] = it->second;
            it = mpcPramManager.erase(it);
        }
        else
            ++it;
    }
    std::vector<std::string> paths;
    paths.push_back(getResourceDir());
    paths.back() += "/settings/";
    paths.push_back(getUserAppDataDir());
    paths.back() += "/settings/";
    for (auto &path : paths) {
        QDir dir(QString::fromUtf8(path.c_str()));
        auto fileNames = dir.entryInfoList(
                QStringList(QStringLiteral("*.FCParam")), QDir::Files, QDir::Name);
        for (auto &file : fileNames) {
            Base::Reference<ParameterManager> manager = ParameterManager::Create();
            manager->SetSerializer(new ParameterSerializer(
                        file.canonicalFilePath().toUtf8().constData()));
            try {
                manager->LoadDocument();
            } catch (Base::Exception &e) {
                e.ReportException();
                continue;
            }
            std::string basename = file.completeBaseName().toUtf8().constData();
            std::ostringstream ss;
            std::string name(basename);
            for (int i=1; mpcPramManager.count(name.c_str()); ++i) {
                ss.str("");
                ss << basename << "(" << setfill('0') << setw(3) << i << ")";
                name = ss.str();
            }
            auto it = tmp.find(name);
            if (it != tmp.end()) {
                manager->copyTo(it->second.get());
                manager = it->second;
            }
            mpcPramManager[name] = manager;
        }
    }
}

Base::Reference<ParameterGrp>  Application::GetParameterGroupByPath(const char* sName)
{
    std::string cName = sName,cTemp;

    std::string::size_type pos = cName.find(':');

    // is there a path separator ?
    if (pos == std::string::npos) {
        THROWM(Base::ValueError, "Application::GetParameterGroupByPath() no parameter set name specified")
    }
    // assigning the parameter set name
    cTemp.assign(cName,0,pos);
    cName.erase(0,pos+1);

    // test if name is valid
    auto It = mpcPramManager.find(cTemp.c_str());
    if (It == mpcPramManager.end())
        THROWM(Base::ValueError, "Application::GetParameterGroupByPath() unknown parameter set name specified")

    return It->second->GetGroup(cName.c_str());
}

void Application::addImportType(const char* Type, const char* ModuleName)
{
    FileTypeItem item;
    item.filter = Type;
    item.module = ModuleName;

    // Extract each filetype from 'Type' literal
    std::string::size_type pos = item.filter.find("*.");
    while ( pos != std::string::npos ) {
        std::string::size_type next = item.filter.find_first_of(" )", pos+1);
        std::string::size_type len = next-pos-2;
        std::string type = item.filter.substr(pos+2,len);
        item.types.push_back(type);
        pos = item.filter.find("*.", next);
    }

    // Due to branding stuff replace "FreeCAD" with the branded application name
    if (strncmp(Type, "FreeCAD", 7) == 0) {
        std::string AppName = Config()["ExeName"];
        AppName += item.filter.substr(7);
        item.filter = AppName;
        // put to the front of the array
        _mImportTypes.insert(_mImportTypes.begin(),item);
    }
    else {
        _mImportTypes.push_back(item);
    }
}

void Application::changeImportModule(const char* Type, const char* OldModuleName, const char* NewModuleName)
{
    for (auto& it : _mImportTypes) {
        if (it.filter == Type && it.module == OldModuleName) {
            it.module = NewModuleName;
            break;
        }
    }
}

std::vector<std::string> Application::getImportModules(const char* Type) const
{
    std::vector<std::string> modules;
    for (const auto & it : _mImportTypes) {
        const std::vector<std::string>& types = it.types;
        for (const auto & jt : types) {
#ifdef __GNUC__
            if (strcasecmp(Type,jt.c_str()) == 0)
#else
            if (_stricmp(Type,jt.c_str()) == 0)
#endif
                modules.push_back(it.module);
        }
    }

    return modules;
}

std::vector<std::string> Application::getImportModules() const
{
    std::vector<std::string> modules;
    for (const auto & it : _mImportTypes)
        modules.push_back(it.module);
    std::sort(modules.begin(), modules.end());
    modules.erase(std::unique(modules.begin(), modules.end()), modules.end());
    return modules;
}

std::vector<std::string> Application::getImportTypes(const char* Module) const
{
    std::vector<std::string> types;
    for (const auto & it : _mImportTypes) {
#ifdef __GNUC__
        if (strcasecmp(Module,it.module.c_str()) == 0)
#else
        if (_stricmp(Module,it.module.c_str()) == 0)
#endif
            types.insert(types.end(), it.types.begin(), it.types.end());
    }

    return types;
}

std::vector<std::string> Application::getImportTypes() const
{
    std::vector<std::string> types;
    for (const auto & it : _mImportTypes) {
        types.insert(types.end(), it.types.begin(), it.types.end());
    }

    std::sort(types.begin(), types.end());
    types.erase(std::unique(types.begin(), types.end()), types.end());

    return types;
}

std::map<std::string, std::string> Application::getImportFilters(const char* Type) const
{
    std::map<std::string, std::string> moduleFilter;
    for (const auto & it : _mImportTypes) {
        const std::vector<std::string>& types = it.types;
        for (const auto & jt : types) {
#ifdef __GNUC__
            if (strcasecmp(Type,jt.c_str()) == 0)
#else
            if (_stricmp(Type,jt.c_str()) == 0)
#endif
                moduleFilter[it.filter] = it.module;
        }
    }

    return moduleFilter;
}

std::map<std::string, std::string> Application::getImportFilters() const
{
    std::map<std::string, std::string> filter;
    for (const auto & it : _mImportTypes) {
        filter[it.filter] = it.module;
    }

    return filter;
}

void Application::addExportType(const char* Type, const char* ModuleName)
{
    FileTypeItem item;
    item.filter = Type;
    item.module = ModuleName;

    // Extract each filetype from 'Type' literal
    std::string::size_type pos = item.filter.find("*.");
    while ( pos != std::string::npos ) {
        std::string::size_type next = item.filter.find_first_of(" )", pos+1);
        std::string::size_type len = next-pos-2;
        std::string type = item.filter.substr(pos+2,len);
        item.types.push_back(type);
        pos = item.filter.find("*.", next);
    }

    // Due to branding stuff replace "FreeCAD" with the branded application name
    if (strncmp(Type, "FreeCAD", 7) == 0) {
        std::string AppName = Config()["ExeName"];
        AppName += item.filter.substr(7);
        item.filter = AppName;
        // put to the front of the array
        _mExportTypes.insert(_mExportTypes.begin(),item);
    }
    else {
        _mExportTypes.push_back(item);
    }
}

void Application::addTranslatableExportType(const std::string& description,
                                            const std::vector<std::string>& extensions,
                                            const std::string& moduleName)
{
    if (extensions.empty()) {
        THROWM(Base::ValueError, "addTranslatableExportType: no extension given");
    }

    std::string filter =
        QCoreApplication::translate("FileFormat", description.c_str()).toStdString();
    filter += " (";
    for (std::size_t i = 0; i < extensions.size(); ++i) {
        if (i) {
            filter += ' ';
        }
        filter += "*.";
        filter += extensions[i];
    }
    filter += ')';

    addExportType(filter.c_str(), moduleName.c_str());
}

void Application::changeExportModule(const char* Type, const char* OldModuleName, const char* NewModuleName)
{
    for (auto& it : _mExportTypes) {
        if (it.filter == Type && it.module == OldModuleName) {
            it.module = NewModuleName;
            break;
        }
    }
}

std::vector<std::string> Application::getExportModules(const char* Type) const
{
    std::vector<std::string> modules;
    for (const auto & it : _mExportTypes) {
        const std::vector<std::string>& types = it.types;
        for (const auto & jt : types) {
#ifdef __GNUC__
            if (strcasecmp(Type,jt.c_str()) == 0)
#else
            if (_stricmp(Type,jt.c_str()) == 0)
#endif
                modules.push_back(it.module);
        }
    }

    return modules;
}

std::vector<std::string> Application::getExportModules() const
{
    std::vector<std::string> modules;
    for (const auto & it : _mExportTypes)
        modules.push_back(it.module);
    std::sort(modules.begin(), modules.end());
    modules.erase(std::unique(modules.begin(), modules.end()), modules.end());
    return modules;
}

std::vector<std::string> Application::getExportTypes(const char* Module) const
{
    std::vector<std::string> types;
    for (const auto & it : _mExportTypes) {
#ifdef __GNUC__
        if (strcasecmp(Module,it.module.c_str()) == 0)
#else
        if (_stricmp(Module,it.module.c_str()) == 0)
#endif
            types.insert(types.end(), it.types.begin(), it.types.end());
    }

    return types;
}

std::vector<std::string> Application::getExportTypes() const
{
    std::vector<std::string> types;
    for (const FileTypeItem& it : _mExportTypes) {
        types.insert(types.end(), it.types.begin(), it.types.end());
    }

    std::sort(types.begin(), types.end());
    types.erase(std::unique(types.begin(), types.end()), types.end());

    return types;
}

std::map<std::string, std::string> Application::getExportFilters(const char* Type) const
{
    std::map<std::string, std::string> moduleFilter;
    for (const auto & it : _mExportTypes) {
        const std::vector<std::string>& types = it.types;
        for (const auto & jt : types) {
#ifdef __GNUC__
            if (strcasecmp(Type,jt.c_str()) == 0)
#else
            if (_stricmp(Type,jt.c_str()) == 0)
#endif
                moduleFilter[it.filter] = it.module;
        }
    }

    return moduleFilter;
}

std::map<std::string, std::string> Application::getExportFilters() const
{
    std::map<std::string, std::string> filter;
    for (const FileTypeItem& it : _mExportTypes) {
        filter[it.filter] = it.module;
    }

    return filter;
}

//**************************************************************************
// signaling
void Application::slotBeforeChangeDocument(const App::Document& doc, const Property& prop)
{
    this->signalBeforeChangeDocument(doc, prop);
}

void Application::slotChangedDocument(const App::Document& doc, const Property& prop)
{
    this->signalChangedDocument(doc, prop);
}

void Application::slotNewObject(const App::DocumentObject&O)
{
    this->signalNewObject(O);
    _objCount = -1;
}

void Application::slotDeletedObject(const App::DocumentObject&O)
{
    this->signalDeletedObject(O);
    _objCount = -1;
}

void Application::slotBeforeChangeObject(const DocumentObject& O, const Property& Prop)
{
    this->signalBeforeChangeObject(O, Prop);
}

void Application::slotChangedObject(const App::DocumentObject&O, const App::Property& P)
{
    this->signalChangedObject(O,P);
}

void Application::slotRelabelObject(const App::DocumentObject&O)
{
    this->signalRelabelObject(O);
}

void Application::slotActivatedObject(const App::DocumentObject&O)
{
    this->signalActivatedObject(O);
}

void Application::slotUndoDocument(const App::Document& d)
{
    this->signalUndoDocument(d);
}

void Application::slotRedoDocument(const App::Document& d)
{
    this->signalRedoDocument(d);
}

void Application::slotRecomputedObject(const DocumentObject& obj)
{
    this->signalObjectRecomputed(obj);
}

void Application::slotRecomputed(const Document& doc)
{
    this->signalRecomputed(doc);
}

void Application::slotSkipRecompute(const Document& doc, const std::vector<DocumentObject*> &objs)
{
    this->signalSkipRecompute(doc, objs);
}

void Application::slotBeforeRecompute(const Document& doc)
{
    this->signalBeforeRecomputeDocument(doc);
}

void Application::slotOpenTransaction(const Document& d, string s)
{
    this->signalOpenTransaction(d, s);
}

void Application::slotCommitTransaction(const Document& d)
{
    this->signalCommitTransaction(d);
}

void Application::slotAbortTransaction(const Document& d)
{
    this->signalAbortTransaction(d);
}

void Application::slotStartSaveDocument(const App::Document& doc, const std::string& filename)
{
    this->signalStartSaveDocument(doc, filename);
}

void Application::slotFinishSaveDocument(const App::Document& doc, const std::string& filename)
{
    DocFileMap.clear();
    this->signalFinishSaveDocument(doc, filename);
}

void Application::slotChangePropertyEditor(const App::Document &doc, const App::Property &prop)
{
    this->signalChangePropertyEditor(doc,prop);
}

//**************************************************************************
// Init, Destruct and singleton

Application * Application::_pcSingleton = nullptr;

int Application::_argc;
char ** Application::_argv;


void Application::cleanupUnits()
{
    try {
        Base::PyGILStateLocker lock;
        Py::Module mod (Py::Module("FreeCAD").getAttr("Units").ptr());

        Py::List attr(mod.dir());
        for (Py::List::iterator it = attr.begin(); it != attr.end(); ++it) {
            mod.delAttr(Py::String(*it));
        }
    }
    catch (Py::Exception& e) {
        Base::PyGILStateLocker lock;
        e.clear();
    }
}

namespace
{
std::atomic<bool> shuttingDown {false};

// The home a Python suite run (-t) made for itself, removed at its end
// (initConfig, register 320). Empty when none was made.
std::string& madeTestHome()
{
    static std::string path;
    return path;
}

void setTestVariable(const char* name, const QString& value)
{
#if defined(FC_OS_WIN32)
    _wputenv_s(QString::fromLatin1(name).toStdWString().c_str(), value.toStdWString().c_str());
#else
    ::setenv(name, value.toUtf8().constData(), 1);
#endif
}
}

bool App::isShuttingDown()
{
    return shuttingDown.load(std::memory_order_relaxed);
}

void Application::destruct()
{
    // What the shared thread pool still runs -- TechDraw's projections and
    // cuts, a recovery file being written -- reads the parameters, writes to
    // the console and may call the interpreter, all let go of below: a
    // script that ended while a view's hidden lines were being found had
    // the process die in ParameterGrp::GetGroup(). It is waited for. What
    // is queued and not begun ends at once (isShuttingDown()); what runs
    // cannot be stopped, a projection being one call into OpenCASCADE. Not
    // for ever: a task that waits for this thread would never be done.
    // With a QCoreApplication -- the GUI -- Qt waited for the pool and
    // deleted it as that went, and there is none left to ask for: only the
    // console, which has no QCoreApplication, gets here with work in it.
    shuttingDown = true;
    // The transaction logs of documents still open written out while their
    // workers live: a recovery reads them, and on Windows the exit handlers
    // that would have (liveLogs) run with every other thread gone
    TransactionLog::flushLiveLogs();
#if defined(_MSC_VER)
    // After a crash, what is left of this exit has 10 s (Base/CrashWatchdog.h):
    // armed after the flush above, whose own limit (60 s) is not cut short.
    // Never after a clean run.
    Base::CrashWatchdog::exiting();
#endif
    // The service helpers ended before what they hold of this process goes
    // (in the GUI they were at aboutToQuit)
    ServiceWorkers::stop();
    // And the worker standing for a pool (docs/WorkerProcess.md sec 69)
    WorkerPool::stopStandby();
    constexpr int mostSeconds = 120;
    QThreadPool* pool = QThreadPool::globalInstance();
    if (pool && !pool->waitForDone(mostSeconds * 1000)) {
        Base::Console().Warning("Application: tasks of the thread pool still ran after %d s "
                                "at exit, and are not waited for\n",
                                mostSeconds);
    }

    if (mConfig["RunMode"] != "Cmd") {
        // saving system parameter
        Base::Console().Log("Saving system parameter...\n");
        _pcSysParamMngr->SaveDocument();
        // saving the User parameter
        Base::Console().Log("Saving system parameter...done\n");
        Base::Console().Log("Saving user parameter...\n");
        _pcUserParamMngr->SaveDocument();
        Base::Console().Log("Saving user parameter...done\n");

        // now save all other parameter files
        auto& paramMgr = _pcSingleton->mpcPramManager;
        for (auto it = paramMgr.begin(); it != paramMgr.end(); ++it) {
            if ((it->second != _pcSysParamMngr) && (it->second != _pcUserParamMngr)) {
                if (it->second->HasSerializer()
                        && !boost::starts_with(it->second->GetSerializeFileName(), getResourceDir())) {
                    Base::Console().Log("Saving %s...\n", it->first.c_str());
                    it->second->SaveDocument();
                    Base::Console().Log("Saving %s...done\n", it->first.c_str());
                }
            }
        }
        paramMgr.clear();
    }

    _pcSysParamMngr = nullptr;
    _pcUserParamMngr = nullptr;

#ifdef FC_DEBUG
    // Do this only in debug mode for memory leak checkers
    cleanupUnits();
#endif

    // not initialized or double destruct!
    assert(_pcSingleton);
    delete _pcSingleton;

    // We must detach from console and delete the observer to save our file
    destructObserver();

    Base::Interpreter().finalize();

    Base::ScriptFactorySingleton::Destruct();
    Base::InterpreterSingleton::Destruct();
    Base::Type::destruct();
    ParameterManager::Terminate();

    // The home of a test run, made at its start: the parameters above were
    // its last writes (a run that crashes leaves it, to be looked at)
    if (!madeTestHome().empty()) {
        QDir(QString::fromUtf8(madeTestHome().c_str())).removeRecursively();
        madeTestHome().clear();
    }
}

void Application::destructObserver()
{
    // RetireObserver rather than DetachObserver + delete: messages are
    // dispatched without holding the observer lock, so a worker thread can be
    // inside SendLog on one of these when we get here. Retiring defers the
    // destruction until no notification is in flight.
    if ( _pConsoleObserverFile ) {
        Base::Console().RetireObserver(_pConsoleObserverFile);
        _pConsoleObserverFile = nullptr;
    }
    if ( _pConsoleObserverStd ) {
        Base::Console().RetireObserver(_pConsoleObserverStd);
        _pConsoleObserverStd = nullptr;
    }
}

/** freecadNewHandler()
 * prints an error message and throws an exception
 */
#ifdef _MSC_VER // New handler for Microsoft Visual C++ compiler
int __cdecl freecadNewHandler(size_t size )
{
    // A bare throw: THROW would allocate the throw site's strings, with
    // the memory already gone.
    throw Base::MemoryException();
    return 0;
}
#else // Ansi C/C++ new handler
static void freecadNewHandler ()
{
    // A bare throw: THROW would allocate the throw site's strings, with
    // the memory already gone.
    throw Base::MemoryException();
}
#endif

#if !defined(_MSC_VER)
#include <unistd.h>
#endif

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <string>
#include <sstream>
#include <thread>

#if HAVE_CONFIG_H
#include <config.h>
#endif // HAVE_CONFIG_H

// Guarded by the same macro as the body of printBacktrace() rather
// than by the OS, and placed after config.h because that is where
// the macro comes from: the configure check
// (cMake/ConfigureChecks.cmake) compiles a real backtrace() call,
// and it succeeds on macOS too, where <execinfo.h> exists but the
// FC_OS_LINUX guard this replaces never let the include through.
#if defined(HAVE_BACKTRACE_SYMBOLS)
#include <execinfo.h>
#include <dlfcn.h>
#include <cxxabi.h>
#endif

#include <Base/CrashLog.h>
#if defined(_MSC_VER)
#include <Base/StackWalker.h>
#endif

namespace {

#if defined(_MSC_VER)
/** The Windows half of printBacktrace().
 *
 * Two deliberate departures from Base::StackWalker's defaults: no
 * SymUseSymSrv, and the module list is silenced. Reaching the Microsoft symbol
 * server from a crash handler can block for minutes, and OnLoadModule
 * otherwise prints a few hundred lines before the first real frame.
 */
class CrashStackWalker: public StackWalker
{
public:
    // Not RetrieveVerbose: that has RetrieveFileVersion, which reads every
    // loaded module's version resource before the first frame
    CrashStackWalker(Base::CrashLog::Entry& entry, size_t skip)
        : StackWalker(RetrieveSymbol | RetrieveLine | RetrieveModuleInfo | SymBuildPath)
        , m_entry(entry)
        , m_skip(skip)
    {}

protected:
    void OnSymInit(LPCSTR, DWORD, LPCSTR) override
    {}
    void OnLoadModule(LPCSTR, LPCSTR, DWORD64, DWORD, DWORD, LPCSTR, LPCSTR, ULONGLONG) override
    {}
    void OnDbgHelpErr(LPCSTR, DWORD, DWORD64) override
    {}

    void OnCallstackEntry(CallstackEntryType eType, CallstackEntry& entry) override
    {
        // Drop the frames belonging to the handler itself, so the numbering
        // matches what the glibc branch prints.
        if (eType != lastEntry && entry.offset != 0 && m_seen++ < m_skip) {
            return;
        }
        StackWalker::OnCallstackEntry(eType, entry);
    }

    void OnOutput(LPCSTR szText) override
    {
        m_entry.line(szText);
    }

private:
    Base::CrashLog::Entry& m_entry;
    size_t m_skip;
    size_t m_seen {0};
};
#endif  // _MSC_VER

}  // namespace

// This function produces a stack backtrace with demangled function & method names.
// It goes to <UserAppData>/crash.log first and to stderr second, on every platform.
void printBacktrace(size_t skip=0, const char* reason=nullptr, bool fault=false)
{
    (void)fault;
    Base::CrashLog::Entry entry(Base::CrashLog::Severity::Fatal,
                                reason ? reason : "");
#if defined HAVE_BACKTRACE_SYMBOLS
    void *callstack[128];
    size_t nMaxFrames = sizeof(callstack) / sizeof(callstack[0]);
    size_t nFrames = backtrace(callstack, nMaxFrames);
    char **symbols = backtrace_symbols(callstack, nFrames);

    for (size_t i = skip; i < nFrames; i++) {
        char *demangled = nullptr;
        int status = -1;
        Dl_info info;
        if (dladdr(callstack[i], &info) && info.dli_sname && info.dli_fname) {
            if (info.dli_sname[0] == '_') {
                demangled = abi::__cxa_demangle(info.dli_sname, nullptr, nullptr, &status);
            }
        }

        std::stringstream str;
        if (status == 0) {
            void* offset = (void*)((char*)callstack[i] - (char*)info.dli_saddr);
            str << "#" << (i-skip) << "  " << callstack[i] << " in " << demangled << " from " << info.dli_fname << "+" << offset << std::endl;
            free(demangled);
        }
        else {
            str << "#" << (i-skip) << "  " << symbols[i] << std::endl;
        }

        // cannot directly print to cerr when using --write-log
        entry.line(str.str());
    }

    free(symbols);
#elif defined(_MSC_VER)
    // Inside a SIGSEGV or SIGFPE handler the CRT keeps the exception that
    // raised it in _pxcptinfoptrs, and that carries the faulting CONTEXT.
    // Walking it gives the frames of the fault; walking our own stack gives
    // only the handler and the CRT's exception filter, which is all an
    // access violation's crash log used to say.
    const CONTEXT* context = nullptr;
    if (fault) {
        if (auto info = static_cast<EXCEPTION_POINTERS*>(_pxcptinfoptrs)) {
            context = info->ContextRecord;
            std::ostringstream why;
            why << "  fault at " << info->ExceptionRecord->ExceptionAddress << std::endl;
            entry.line(why.str());
        }
    }
    // The raw frames first (the unwind tables, nothing loaded), then the
    // symbolised walk, which loads symbols and is what the watchdog's bound
    // may cut short where that is slow (Base/CrashWatchdog.h)
    Base::CrashWatchdog::rawFrames(
        context,
        [](const char* line, void* to) { static_cast<Base::CrashLog::Entry*>(to)->line(line); },
        &entry);
    CrashStackWalker sw(entry, context ? 0 : skip);
    Base::CrashWatchdog::walkStarting(Base::CrashLog::fileNameNoWait());
    sw.ShowCallstack(GetCurrentThread(), context);
    Base::CrashWatchdog::walkDone();
    entry.line("stack complete\n");
#else //HAVE_BACKTRACE_SYMBOLS
    (void)skip;
    entry.line("Cannot print the stacktrace because the C runtime library doesn't provide backtrace or backtrace_symbols\n");
#endif
}

#if (defined(FC_OS_LINUX) || defined(FC_OS_MACOSX)) && defined(HAVE_BACKTRACE_SYMBOLS)
// The frames, first and with nothing that allocates: write(), backtrace()
// (primed at install, its one allocation done) and backtrace_symbols_fd().
// printBacktrace() builds a log entry, fopen()s the file, demangles and
// formats -- all of it malloc -- and a SIGABRT from glibc's heap checks
// ("corrupted double-linked list") is raised with the malloc lock held: the
// handler hung on its first allocation, left an empty crash-*.log and was
// killed by whatever waited (GuiServeLogActsBrowser, 2026-11-04, twice).
void writeRawBacktrace(const char* what)
{
    auto put = [](const char* text) {
        size_t left = std::strlen(text);
        while (left > 0) {
            const ssize_t done = ::write(STDERR_FILENO, text, left);
            if (done <= 0)
                return;
            text += done;
            left -= static_cast<size_t>(done);
        }
    };
    put("\n--- raw backtrace, before anything that allocates ---\n");
    put(what);
    put("\n");
    void* frames[128];
    const int count = backtrace(frames, 128);
    // The bare addresses first: backtrace_symbols_fd() names them through
    // dladdr(), which takes the dynamic loader's lock, and a handler that
    // stopped there once (a TestAssemblyWorkbench crash, 2026-11-29: the
    // log ended at frame #17) left only the frames it had named. Written by
    // hand, as snprintf() is not async-signal-safe
    put("frames:");
    for (int i = 0; i < count; ++i) {
        char hex[2 + 2 * sizeof(void*) + 2];
        auto value = reinterpret_cast<std::uintptr_t>(frames[i]);
        char* end = hex + sizeof(hex);
        char* at = end;
        do {
            *--at = "0123456789abcdef"[value & 0xf];
            value >>= 4;
        } while (value != 0 && at > hex + 2);
        *--at = 'x';
        *--at = '0';
        put(" ");
        ::write(STDERR_FILENO, at, static_cast<size_t>(end - at));
    }
    put("\n");
    backtrace_symbols_fd(frames, count, STDERR_FILENO);
    put("--- end of raw backtrace ---\n");
}
#endif

#if defined(FC_OS_LINUX) || defined(FC_OS_MACOSX)
// For CrashHandlerBound's hung handler alone (segmentation_fault_handler())
static volatile std::sig_atomic_t crashHandlerTestHangs = 0;
#endif

void segmentation_fault_handler(int sig)
{
#if defined(FC_OS_LINUX) || defined(FC_OS_MACOSX)
    // A bound on the whole handler, armed before anything else it does: a
    // crash ends the process even when the handler cannot finish. It writes
    // after a heap corruption -- the symbol lookup takes the loader's lock,
    // printBacktrace() allocates -- and it has hung there, the process left
    // running until whatever waited for it killed it (a TestAssemblyWorkbench
    // crash sat to pytest-split's 1800 s limit, 2026-11-29). alarm() and
    // signal() are async-signal-safe; at SIGALRM's default the process ends
    // ten seconds on, by that signal, whatever the handler is doing.
    std::signal(SIGALRM, SIG_DFL);
    alarm(10);
    // And SIGALRM let through: macOS's abort() blocks every signal but SIGABRT
    // before it raises it, so a crash that comes through abort() -- most of a
    // heap corruption's there, malloc's checks call it -- runs this handler
    // with SIGALRM blocked and the alarm never ends it (mini, 2026-11-30: the
    // hung handler ran past 30 s). glibc's abort() blocks nothing; this is a
    // no-op on Linux. sigprocmask() is async-signal-safe. Nothing else here
    // waits for a signal the same abort() blocks: the handler only writes and
    // ends (_exit(), or raise() at the default on macOS)
    sigset_t alarmOnly;
    sigemptyset(&alarmOnly);
    sigaddset(&alarmOnly, SIGALRM);
    sigprocmask(SIG_UNBLOCK, &alarmOnly, nullptr);
    // The bound's test only (CrashHandlerBound): the handler stops here as
    // it would on a lock it cannot take, so that the alarm is seen to end it.
    // Set where the handlers are installed, from FC_TEST_CRASH_HANDLER_HANGS;
    // a flag, as getenv() is not async-signal-safe. It does nothing else
    if (crashHandlerTestHangs) {
        for (;;) {
            pause();
        }
    }
    // Default the disposition first: this handler ends in abort(), which
    // raises SIGABRT, and a handler still installed for it would recurse
    // instead of dumping.
    std::signal(sig, SIG_DFL);
    const char *what = "Program received signal SIGSEGV, Segmentation fault.";
    switch (sig) {
        case SIGABRT:
            what = "Program received signal SIGABRT, Abnormal termination.";
            break;
        case SIGBUS:
            what = "Program received signal SIGBUS, Bus error.";
            break;
        case SIGTRAP:
            // What a failed assertion in a vendored engine looks like:
            // bx::debugBreak() traps rather than aborting, so that whole
            // class -- every bgfx ASSERT, running out of a handle pool
            // among them -- used to leave no crash log at all.
            what = "Program received signal SIGTRAP, Trace/breakpoint trap.";
            break;
        default:
            break;
    }
#if defined(HAVE_BACKTRACE_SYMBOLS)
    writeRawBacktrace(what);
#endif
    printBacktrace(2, what);
#if defined(FC_OS_MACOSX)
    // Dies of the signal, at its default now: the system's crash report,
    // and the dialog a user knows, as before this handler was installed
    // here (docs/WorkerProcess.md sec 35)
    raise(sig);
#elif defined(FC_DEBUG)
    abort();
#else
    _exit(1);
#endif
#else
    // The watchdog first (Base/CrashWatchdog.h): the dump, written by a thread
    // of its own, and a deadline, before anything here that allocates or
    // takes the loader lock -- printBacktrace() does both. For a SIGSEGV the
    // CRT keeps the fault's EXCEPTION_POINTERS in _pxcptinfoptrs; an abort()
    // has none, and ends with 3 if the deadline has to end it.
    Base::CrashWatchdog::crashed(sig == SIGSEGV ? _pxcptinfoptrs : nullptr,
                                 sig == SIGSEGV ? EXCEPTION_ACCESS_VIOLATION : 3);
    // Re-arm first. signal() resets the disposition to SIG_DFL as the handler is
    // entered, so without this the handler is a one-shot: the first SIGSEGV of a
    // run is reported and every one after it bypasses this function entirely.
    // Measured 2026-08-12 -- the second fault of a session produced no entry at
    // all, and the third came back as a raw access violation from the CRT.
    std::signal(sig, segmentation_fault_handler);

    switch (sig) {
        case SIGSEGV:
            // Record it *before* throwing. The throw unwinds to whoever catches
            // Base::AccessViolation -- in the GUI that is
            // GUIApplication::notify(), which only shows a message box -- and by
            // then every frame that would say where the fault came from is gone.
            // This is the only chance to keep them.
            printBacktrace(2, "Illegal storage access...", true);
            // Done: what follows is the throw, which the process may survive
            Base::CrashWatchdog::handlerDone();
#if !defined(_DEBUG)
            THROWM(Base::AccessViolation, "Illegal storage access! Please save your work under a new file name and restart the application!")
#endif
            break;
        case SIGABRT:
            // Undo the re-arm above for this signal only. This arm throws, and
            // a throw that reaches a noexcept frame calls terminate(), which
            // calls abort(), which raises SIGABRT -- straight back into here.
            // Re-armed, that is an unbounded loop, and since every turn runs
            // printBacktrace() through dbghelp's PDB loading the process grows
            // by hundreds of MB and reads as a HANG rather than a crash. At
            // SIG_DFL the second SIGABRT ends the process the default way,
            // after this one backtrace has been printed. The FC_OS_LINUX
            // branch at the top of this function defaults the disposition for
            // the same reason. SIGSEGV keeps the re-arm: it is thrown as
            // Base::AccessViolation and can be caught and survived, and a
            // later fault in the same session must still be reported.
            std::signal(sig, SIG_DFL);
            printBacktrace(2, "Abnormal program termination...");
            Base::CrashWatchdog::handlerDone();
#if !defined(_DEBUG)
            THROWM(Base::AbnormalProgramTermination, "Break signal occurred")
#endif
            break;
        default:
            printBacktrace(2, "Unknown error occurred...");
            Base::CrashWatchdog::handlerDone();
            break;
    }
#endif // FC_OS_LINUX || FC_OS_MACOSX
}

void unhandled_exception_handler()
{
    std::cerr << "Terminating..." << std::endl;
}

void unexpection_error_handler()
{
    std::cerr << "Unexpected error occurred..." << std::endl;
    // try to throw an exception and give the user chance to save their work
#if !defined(_DEBUG)
    THROWM(Base::AbnormalProgramTermination, "Unexpected error occurred! Please save your work under a new file name and restart the application!")
#else
    terminate();
#endif
}

#if defined(FC_SE_TRANSLATOR) // Microsoft compiler
void my_se_translator_filter(unsigned int code, EXCEPTION_POINTERS* pExp)
{
    switch (code)
    {
    case EXCEPTION_ACCESS_VIOLATION:
        // Better placed than the one in segmentation_fault_handler(): the
        // translator runs during the SEH filter pass, before any unwinding, and
        // it is handed the faulting CONTEXT -- so walk that rather than the
        // handler's own stack.
        {
            std::ostringstream why;
            why << "Access violation at " << pExp->ExceptionRecord->ExceptionAddress;
            Base::CrashLog::Entry entry(Base::CrashLog::Severity::Fatal, why.str());
            CrashStackWalker sw(entry, 0);
            sw.ShowCallstack(GetCurrentThread(), pExp->ContextRecord);
        }
        THROW(Base::AccessViolation);
    case EXCEPTION_FLT_DIVIDE_BY_ZERO:
    case EXCEPTION_INT_DIVIDE_BY_ZERO:
        //throw Base::ZeroDivisionError("Division by zero!");
        Base::Console().Error("SEH exception (%u): Division by zero\n", code);
        return;
    }

    std::stringstream str;
    str << "SEH exception of type: " << code;
    // general C++ SEH exception for things we don't need to handle separately....
    THROWM(Base::RuntimeError, str.str())
}
#endif

void Application::init(int argc, char ** argv)
{
    try {
        // install our own new handler
#ifdef _MSC_VER // Microsoft compiler
        _set_new_handler ( freecadNewHandler ); // Setup new handler
        _set_new_mode( 1 ); // Re-route malloc failures to new handler !
#else   // Ansi compiler
        std::set_new_handler (freecadNewHandler); // ANSI new handler
#endif
        // if an unexpected crash occurs we can install a handler function to
        // write some additional information
#if defined (_MSC_VER) // Microsoft compiler
        std::signal(SIGSEGV,segmentation_fault_handler);
        std::signal(SIGABRT,segmentation_fault_handler);
        std::set_terminate(unhandled_exception_handler);
           ::set_unexpected(unexpection_error_handler);
#elif defined(FC_OS_LINUX) || defined(FC_OS_MACOSX)
        std::signal(SIGSEGV,segmentation_fault_handler);
        std::signal(SIGBUS,segmentation_fault_handler);
        // Not just SIGSEGV: an assertion inside a vendored engine ends the
        // process without touching memory it may not. bgfx traps
        // (bx::debugBreak) and the C library's assert() aborts, and neither
        // wrote a crash log before this -- the shell reported "Trace/
        // breakpoint trap (core dumped)" and that was the whole record.
        std::signal(SIGABRT,segmentation_fault_handler);
        std::signal(SIGTRAP,segmentation_fault_handler);
        // Read here, never in the handler (getenv() is not
        // async-signal-safe): the bound's test, and nothing else
        crashHandlerTestHangs = std::getenv("FC_TEST_CRASH_HANDLER_HANGS") ? 1 : 0;
#if defined(HAVE_BACKTRACE_SYMBOLS)
        {
            // backtrace() loads libgcc on its first call, which allocates:
            // done here, the handler's raw frames need no malloc at all.
            void* prime[1];
            backtrace(prime, 1);
        }
#endif
#endif
#if defined(FC_SE_TRANSLATOR)
        _set_se_translator(my_se_translator_filter);
#endif
        initTypes();

        initConfig(argc,argv);
        // Only now is the user directory known. Anything that crashed before
        // this point already wrote its log to the working directory rather
        // than losing it.
        Base::CrashLog::setDirectory(mConfig["UserAppData"]);
#if defined(_MSC_VER)
        // Where the GUI's crash handler has always put its dump (MainGui.cpp),
        // and now FreeCADCmd's too
        Base::CrashWatchdog::start(mConfig["UserAppData"] + "crash.dmp");
#endif
        initApplication();
    }
    catch (...) {
        // force the log to flush
        destructObserver();
        throw;
    }
}

void Application::initTypes()
{
    // Base types
    Base::Type                      ::init();
    Base::BaseClass                 ::init();
    Base::Exception                 ::init();
    Base::AbortException            ::init();
    Base::Persistence               ::init();

    // Complex data classes
    Data::ComplexGeoData            ::init();
    Data::Segment                   ::init();

    // Properties
    // Note: the order matters
    App::Property                   ::init();
    App::PropertyContainer          ::init();
    App::PropertyLists              ::init();
    App::PropertyBool               ::init();
    App::PropertyBoolList           ::init();
    App::PropertyFloat              ::init();
    App::PropertyFloatList          ::init();
    App::PropertyFloatConstraint    ::init();
    App::PropertyPrecision          ::init();
    App::PropertyQuantity           ::init();
    App::PropertyQuantityConstraint ::init();
    App::PropertyInteger            ::init();
    App::PropertyIntegerConstraint  ::init();
    App::PropertyPercent            ::init();
    App::PropertyEnumeration        ::init();
    App::PropertyIntegerList        ::init();
    App::PropertyIntPairList        ::init();
    App::PropertyIntegerSet         ::init();
    App::PropertyMap                ::init();
    App::PropertyString             ::init();
    App::PropertyPersistentObject   ::init();
    App::PropertyUUID               ::init();
    App::PropertyFont               ::init();
    App::PropertyStringList         ::init();
    App::PropertyLinkBase           ::init();
    App::PropertyLinkListBase       ::init();
    App::PropertyLink               ::init();
    App::PropertyLinkChild          ::init();
    App::PropertyLinkGlobal         ::init();
    App::PropertyLinkHidden         ::init();
    App::PropertyLinkSub            ::init();
    App::PropertyLinkSubChild       ::init();
    App::PropertyLinkSubGlobal      ::init();
    App::PropertyLinkSubHidden      ::init();
    App::PropertyElementAppearance  ::init();
    App::PropertyLinkList           ::init();
    App::PropertyLinkListChild      ::init();
    App::PropertyLinkListGlobal     ::init();
    App::PropertyLinkListHidden     ::init();
    App::PropertyLinkSubList        ::init();
    App::PropertyLinkSubListChild   ::init();
    App::PropertyLinkSubListGlobal  ::init();
    App::PropertyLinkSubListHidden  ::init();
    App::PropertyXLink              ::init();
    App::PropertyXLinkSub           ::init();
    App::PropertyXLinkSubHidden     ::init();
    App::PropertyXLinkSubList       ::init();
    App::PropertyXLinkList          ::init();
    App::PropertyXLinkContainer     ::init();
    App::PropertyMatrix             ::init();
    App::PropertyMatrixList         ::init();
    App::PropertyVector             ::init();
    App::PropertyVectorDistance     ::init();
    App::PropertyPosition           ::init();
    App::PropertyDirection          ::init();
    App::PropertyVectorList         ::init();
    App::PropertyPlacement          ::init();
    App::PropertyPlacementList      ::init();
    App::PropertyPlacementLink      ::init();
    App::PropertyRotation           ::init();
    App::PropertyGeometry           ::init();
    App::PropertyComplexGeoData     ::init();
    App::PropertyColor              ::init();
    App::PropertyColorList          ::init();
    App::PropertyAppearance         ::init();
    App::PropertyAppearanceList       ::init();
    App::PropertySurfaceFinishList  ::init();
    App::PropertySurfaceTextureList ::init();
    App::PropertyPath               ::init();
    App::PropertyFile               ::init();
    App::PropertyFileIncluded       ::init();
    App::PropertyHistory                  ::init();
    App::PropertyStringIncluded     ::init();
    App::PropertyFileIncludedList   ::init();
    App::PropertyPythonObject       ::init();
    App::PropertyExpressionContainer::init();
    App::PropertyExpressionEngine   ::init();
    App::PropertyAnimationTracks    ::init();
    // all know unit properties
    App::PropertyAcceleration               ::init();
    App::PropertyAmountOfSubstance          ::init();
    App::PropertyAngle                      ::init();
    App::PropertyArea                       ::init();
    App::PropertyCompressiveStrength        ::init();
    App::PropertyCurrentDensity             ::init();
    App::PropertyDensity                    ::init();
    App::PropertyDissipationRate            ::init();
    App::PropertyDistance                   ::init();
    App::PropertyDynamicViscosity           ::init();
    App::PropertyElectricalCapacitance      ::init();
    App::PropertyElectricalConductance      ::init();
    App::PropertyElectricalConductivity     ::init();
    App::PropertyElectricalInductance       ::init();
    App::PropertyElectricalResistance       ::init();
    App::PropertyElectricCharge             ::init();
    App::PropertyElectricCurrent            ::init();
    App::PropertyElectricPotential          ::init();
    App::PropertyFrequency                  ::init();
    App::PropertyForce                      ::init();
    App::PropertyHeatFlux                   ::init();
    App::PropertyInverseArea                ::init();
    App::PropertyInverseLength              ::init();
    App::PropertyInverseVolume              ::init();
    App::PropertyKinematicViscosity         ::init();
    App::PropertyLength                     ::init();
    App::PropertyLuminousIntensity          ::init();
    App::PropertyMagneticFieldStrength      ::init();
    App::PropertyMagneticFlux               ::init();
    App::PropertyMagneticFluxDensity        ::init();
    App::PropertyMagnetization              ::init();
    App::PropertyElectromagneticPotential   ::init();
    App::PropertySurfaceChargeDensity       ::init();
    App::PropertyVolumeChargeDensity        ::init();
    App::PropertyMass                       ::init();
    App::PropertyMoment                     ::init();
    App::PropertyPressure                   ::init();
    App::PropertyPower                      ::init();
    App::PropertyShearModulus               ::init();
    App::PropertySpecificEnergy             ::init();
    App::PropertySpecificHeat               ::init();
    App::PropertySpeed                      ::init();
    App::PropertyStiffness                  ::init();
    App::PropertyStiffnessDensity           ::init();
    App::PropertyStress                     ::init();
    App::PropertyTemperature                ::init();
    App::PropertyThermalConductivity        ::init();
    App::PropertyThermalExpansionCoefficient::init();
    App::PropertyThermalTransferCoefficient ::init();
    App::PropertyTime                       ::init();
    App::PropertyUltimateTensileStrength    ::init();
    App::PropertyVacuumPermittivity         ::init();
    App::PropertyVelocity                   ::init();
    App::PropertyVolume                     ::init();
    App::PropertyVolumeFlowRate             ::init();
    App::PropertyVolumetricThermalExpansionCoefficient::init();
    App::PropertyWork                       ::init();
    App::PropertyYieldStrength              ::init();
    App::PropertyYoungsModulus              ::init();

    // Extension classes
    App::Extension                     ::init();
    App::ExtensionContainer            ::init();
    App::DocumentObjectExtension       ::init();
    App::GroupExtension                ::init();
    App::GroupExtensionPython          ::init();
    App::GeoFeatureGroupExtension      ::init();
    App::GeoFeatureGroupExtensionPython::init();
    App::SuppressibleExtension         ::init();
    App::SuppressibleExtensionPython   ::init();
    App::PatternExtension              ::init();
    App::OriginGroupExtension          ::init();
    App::OriginGroupExtensionPython    ::init();
    App::LinkBaseExtension             ::init();
    App::LinkBaseExtensionPython       ::init();
    App::LinkExtension                 ::init();
    App::LinkExtensionPython           ::init();

    // Document classes
    App::TransactionalObject       ::init();
    App::DocumentObject            ::init();
    App::GeoFeature                ::init();

    // Test features
    App::FeatureTest               ::init();
    App::FeatureTestException      ::init();
    App::FeatureTestColumn         ::init();
    App::FeatureTestRow            ::init();
    App::FeatureTestAbsAddress     ::init();
    App::FeatureTestPlacement      ::init();
    App::FeatureTestWorkerResult   ::init();
    App::FeatureTestAttribute      ::init();

    // Feature class
    App::FeaturePython             ::init();
    App::GeometryPython            ::init();
    App::Document                  ::init();
    App::DocumentObjectGroup       ::init();
    App::DocumentObjectGroupPython ::init();
    App::AuxGroup                  ::init();
    App::PartAuxGroup              ::init();
    App::DocumentObjectFileIncluded::init();
    Image::ImagePlane              ::init();
    App::InventorObject            ::init();
    App::VRMLObject                ::init();
    App::Annotation                ::init();
    App::AnnotationLabel           ::init();
    App::MeasureDistance           ::init();
    App::MaterialObject            ::init();
    App::MaterialObjectPython      ::init();
    App::TextDocument              ::init();
    App::VarSet                    ::init();
    App::ExpressionLibrary         ::init();
    App::Placement                 ::init();
    App::PlacementPython           ::init();
    App::DatumElement              ::init();
    App::Plane                     ::init();
    App::Line                      ::init();
    App::Point                     ::init();
    App::LocalCoordinateSystem     ::init();
    App::Part                      ::init();
    App::Origin                    ::init();
    App::Link                      ::init();
    App::LinkPython                ::init();
    App::LinkArray                 ::init();
    App::LinkElement               ::init();
    App::LinkElementPython         ::init();
    App::LinkGroup                 ::init();
    App::LinkGroupPython           ::init();
    // Appearance derives LinkGroup — the shader family inits after Link
    App::ShaderProgram             ::init();
    App::ShaderProgramPython       ::init();
    App::Shader                    ::init();
    App::ShaderPython              ::init();
    App::ShaderBinding                ::init();
    App::ShaderBindingPython          ::init();
    App::SavedView                 ::init();
    App::Animation                 ::init();

    // Expression classes
    App::Expression                ::init();
    App::UnitExpression            ::init();
    App::NumberExpression          ::init();
    App::ConstantExpression        ::init();
    App::OperatorExpression        ::init();
    App::VariableExpression        ::init();
    App::FunctionExpression        ::init();
    App::CallableExpression        ::init();
    App::ConditionalExpression     ::init();
    App::StringExpression          ::init();
    App::RangeExpression           ::init();
    App::PyObjectExpression        ::init();
    App::ListExpression            ::init();
    App::ComprehensionExpression   ::init();
    App::TupleExpression           ::init();
    App::DictExpression            ::init();
    App::AssignmentExpression      ::init();
    App::BaseStatement             ::init();
    App::PseudoStatement           ::init();
    App::JumpStatement             ::init();
    App::IfStatement               ::init();
    App::WhileStatement            ::init();
    App::ForStatement              ::init();
    App::SimpleStatement           ::init();
    App::Statement                 ::init();
    App::LambdaExpression          ::init();
    App::FunctionStatement         ::init();
    App::DelStatement              ::init();
    App::ScopeStatement            ::init();
    App::TryStatement              ::init();
    App::ImportStatement           ::init();
    App::FromStatement             ::init();

    // Topological naming classes
    App::StringHasher              ::init();
    App::StringID                  ::init();

    // register transaction type
    new App::TransactionProducer<TransactionDocumentObject>
            (DocumentObject::getClassTypeId());

    // register exception producer types
    new Base::ExceptionProducer<Base::AbortException>;
    new Base::ExceptionProducer<Base::XMLBaseException>;
    new Base::ExceptionProducer<Base::XMLParseException>;
    new Base::ExceptionProducer<Base::XMLAttributeError>;
    new Base::ExceptionProducer<Base::FileException>;
    new Base::ExceptionProducer<Base::FileSystemError>;
    new Base::ExceptionProducer<Base::BadFormatError>;
    new Base::ExceptionProducer<Base::MemoryException>;
    new Base::ExceptionProducer<Base::AccessViolation>;
    new Base::ExceptionProducer<Base::AbnormalProgramTermination>;
    new Base::ExceptionProducer<Base::UnknownProgramOption>;
    new Base::ExceptionProducer<Base::ProgramInformation>;
    new Base::ExceptionProducer<Base::TypeError>;
    new Base::ExceptionProducer<Base::ValueError>;
    new Base::ExceptionProducer<Base::IndexError>;
    new Base::ExceptionProducer<Base::NameError>;
    new Base::ExceptionProducer<Base::ImportError>;
    new Base::ExceptionProducer<Base::AttributeError>;
    new Base::ExceptionProducer<Base::RuntimeError>;
    new Base::ExceptionProducer<Base::BadGraphError>;
    new Base::ExceptionProducer<Base::NotImplementedError>;
    new Base::ExceptionProducer<Base::ZeroDivisionError>;
    new Base::ExceptionProducer<Base::ReferenceError>;
    new Base::ExceptionProducer<Base::ExpressionError>;
    new Base::ExceptionProducer<Base::ParserError>;
    new Base::ExceptionProducer<Base::UnicodeError>;
    new Base::ExceptionProducer<Base::OverflowError>;
    new Base::ExceptionProducer<Base::UnderflowError>;
    new Base::ExceptionProducer<Base::UnitsMismatchError>;
    new Base::ExceptionProducer<Base::CADKernelError>;
    new Base::ExceptionProducer<Base::RestoreError>;

    // Former names, still resolved so documents and macros written before
    // the rename keep working (Base::Type::addLegacyName). Registered
    // here rather than in each init() because TYPESYSTEM_SOURCE writes
    // that function, and because one list is easier to read than a
    // sentence buried in each class.
    Base::Type::addLegacyName(App::PropertyAppearance::getClassTypeId(),
                              "App::PropertyMaterial");
    Base::Type::addLegacyName(App::PropertyAppearanceList::getClassTypeId(),
                              "App::PropertyMaterialList");
    Base::Type::addLegacyName(App::ShaderBinding::getClassTypeId(), "App::Appearance");
    Base::Type::addLegacyName(App::ShaderBindingPython::getClassTypeId(),
                              "App::AppearancePython");
    Base::Type::addLegacyName(App::DatumElement::getClassTypeId(), "App::OriginFeature");
}

namespace {

void parseProgramOptions(int ac, char ** av, const string& exe, variables_map& vm)
{
    // Declare a group of options that will be
    // allowed only on the command line
    options_description generic("Generic options");
    generic.add_options()
    ("version,v", "Prints version string")
    ("verbose", "Prints verbose version string")
    ("help,h", "Prints help message")
    ("console,c", "Starts in console mode")
    ("response-file", value<string>(),"Can be specified with '@name', too")
    ("dump-config", "Dumps configuration")
    ("get-config", value<string>(), "Prints the value of the requested configuration key")
    ("set-config", value< vector<string> >()->multitoken(), "Sets the value of a configuration key")
    ("keep-deprecated-paths", "If set then config files are kept on the old location")
    ;

    // Declare a group of options that will be
    // allowed both on the command line and in
    // the config file
    std::stringstream descr;
    descr << "Writes " << exe << ".log to the user directory.";
    boost::program_options::options_description config("Configuration");
    config.add_options()
    //("write-log,l", value<string>(), "write a log file")
    ("write-log,l", descr.str().c_str())
    ("log-file", value<string>(), "Unlike --write-log this allows logging to an arbitrary file")
    ("user-cfg,u", value<string>(),"User config file to load/save user settings")
    ("system-cfg,s", value<string>(),"System config file to load/save system settings")
    ("run-test,t", value<string>()->implicit_value(""),"Run a given test case (use 0 (zero) to run all tests). If no argument is provided then return list of all available tests.")
    ("module-path,M", value< vector<string> >()->composing(),"Additional module paths")
    ("python-path,P", value< vector<string> >()->composing(),"Additional python paths")
    ("single-instance", "Allow to run a single instance of the application")
    ("pass", value< vector<string> >()->multitoken(), "Ignores the following arguments and pass them through to be used by a script")
    ("grant", value< vector<string> >()->composing(), "Grant an expression permission process-wide, as <permission>[:<target>], e.g. --grant doc.foreign or --grant host.import:numpy")
    ("policy", value<string>(), "Expression permission policy file (grants.json schema) used instead of the user grant store")
    ;


    // Hidden options, will be allowed both on the command line and
    // in the config file, but will not be shown to the user.
    boost::program_options::options_description hidden("Hidden options");
    hidden.add_options()
    ("input-file", boost::program_options::value< vector<string> >(), "input file")
    ("output",     boost::program_options::value<string>(),"output file")
    ("hidden",                                             "don't show the main window")
    // this are to ignore for the window system (QApplication)
    ("style",      boost::program_options::value< string >(), "set the application GUI style")
    ("stylesheet", boost::program_options::value< string >(), "set the application stylesheet")
    ("session",    boost::program_options::value< string >(), "restore the application from an earlier session")
    ("reverse",                                               "set the application's layout direction from right to left")
    ("widgetcount",                                           "print debug messages about widgets")
    ("graphicssystem", boost::program_options::value< string >(), "backend to be used for on-screen widgets and pixmaps")
    ("display",    boost::program_options::value< string >(), "set the X-Server")
    ("geometry ",  boost::program_options::value< string >(), "set the X-Window geometry")
    ("font",       boost::program_options::value< string >(), "set the X-Window font")
    ("fn",         boost::program_options::value< string >(), "set the X-Window font")
    ("background", boost::program_options::value< string >(), "set the X-Window background color")
    ("bg",         boost::program_options::value< string >(), "set the X-Window background color")
    ("foreground", boost::program_options::value< string >(), "set the X-Window foreground color")
    ("fg",         boost::program_options::value< string >(), "set the X-Window foreground color")
    ("button",     boost::program_options::value< string >(), "set the X-Window button color")
    ("btn",        boost::program_options::value< string >(), "set the X-Window button color")
    ("name",       boost::program_options::value< string >(), "set the X-Window name")
    ("title",      boost::program_options::value< string >(), "set the X-Window title")
    ("visual",     boost::program_options::value< string >(), "set the X-Window to color scheme")
    ("ncols",      boost::program_options::value< int    >(), "set the X-Window to color scheme")
    ("cmap",                                                  "set the X-Window to color scheme")
#if defined(FC_OS_MACOSX)
    ("psn",        boost::program_options::value< string >(), "process serial number")
#endif
    ;

    // Ignored options, will be safely ignored. Mostly used by underlying libs.
    //boost::program_options::options_description x11("X11 options");
    //x11.add_options()
    //    ("display",  boost::program_options::value< string >(), "set the X-Server")
    //    ;
    //0000723: improper handling of qt specific command line arguments
    std::vector<std::string> args;
    bool merge=false;
    for (int i=1; i<ac; i++) {
        if (merge) {
            merge = false;
            args.back() += "=";
            args.back() += av[i];
        }
        else {
            args.emplace_back(av[i]);
        }
        if (strcmp(av[i],"-style") == 0) {
            merge = true;
        }
        else if (strcmp(av[i],"-stylesheet") == 0) {
            merge = true;
        }
        else if (strcmp(av[i],"-session") == 0) {
            merge = true;
        }
        else if (strcmp(av[i],"-graphicssystem") == 0) {
            merge = true;
        }
    }

    // 0000659: SIGABRT on startup in boost::program_options (Boost 1.49)
    // Add some text to the constructor
    options_description cmdline_options("Command-line options");
    cmdline_options.add(generic).add(config).add(hidden);

    boost::program_options::options_description config_file_options("Config");
    config_file_options.add(config).add(hidden);

    boost::program_options::options_description visible("Allowed options");
    visible.add(generic).add(config);

    boost::program_options::positional_options_description p;
    p.add("input-file", -1);

    try {
        store( boost::program_options::command_line_parser(args).
               options(cmdline_options).positional(p).extra_parser(Util::customSyntax).run(), vm);

        std::ifstream ifs("FreeCAD.cfg");
        if (ifs)
            store(parse_config_file(ifs, config_file_options), vm);
        notify(vm);
    }
    catch (const std::exception& e) {
        std::stringstream str;
        str << e.what() << endl << endl << visible << endl;
        THROWM(Base::UnknownProgramOption, str.str())
    }
    catch (...) {
        std::stringstream str;
        str << "Wrong or unknown option, bailing out!" << endl << endl << visible << endl;
        THROWM(Base::UnknownProgramOption, str.str())
    }

    if (vm.count("help")) {
        std::stringstream str;
        str << exe << endl << endl;
        str << "For a detailed description see https://www.freecad.org/wiki/Start_up_and_Configuration" << endl<<endl;
        str << "Usage: " << exe << " [options] File1 File2 ..." << endl << endl;
        str << visible << endl;
        THROWM(Base::ProgramInformation, str.str())
    }

    if (vm.count("response-file")) {
        // Load the file and tokenize it
        std::ifstream ifs(vm["response-file"].as<string>().c_str());
        if (!ifs) {
            Base::Console().Error("Could no open the response file\n");
            std::stringstream str;
            str << "Could no open the response file: '"
                << vm["response-file"].as<string>() << "'" << endl;
            THROWM(Base::UnknownProgramOption, str.str())
        }
        // Read the whole file into a string
        stringstream ss;
        ss << ifs.rdbuf();
        // Split the file content
        char_separator<char> sep(" \n\r");
        tokenizer<char_separator<char> > tok(ss.str(), sep);
        vector<string> args;
        copy(tok.begin(), tok.end(), back_inserter(args));
        // Parse the file and store the options
        store( boost::program_options::command_line_parser(args).
               options(cmdline_options).positional(p).extra_parser(Util::customSyntax).run(), vm);
    }
}

void processProgramOptions(const variables_map& vm, std::map<std::string,std::string>& mConfig)
{
    if (vm.count("version")) {
        std::stringstream str;
        str << mConfig["ExeName"] << " " << mConfig["ExeVersion"]
            << " Revision: " << mConfig["BuildRevision"] << std::endl;
        if (vm.count("verbose")) {
            str << "\nLibrary versions:\n";
            str << "boost    " << BOOST_LIB_VERSION << '\n';
            str << "Coin3D   " << fcCoin3dVersion << '\n';
            str << "Eigen3   " << fcEigen3Version << '\n';
#ifdef OCC_VERSION_STRING_EXT
            str << "OCC      " << OCC_VERSION_STRING_EXT << '\n';
#endif
            str << "Qt       " << QT_VERSION_STR << '\n';
            str << "Python   " << PY_VERSION << '\n';
            str << "PySide   " << fcPysideVersion << '\n';
            str << "shiboken " << fcShibokenVersion << '\n';
#ifdef SMESH_VERSION_STR
            str << "SMESH    " << SMESH_VERSION_STR << '\n';
#endif
            str << "VTK      " << fcVtkVersion << '\n';
            str << "xerces-c " << fcXercescVersion << '\n';
        }
        THROWM(Base::ProgramInformation, str.str())
    }

    if (vm.count("module-path")) {
        vector<string> Mods = vm["module-path"].as< vector<string> >();
        string temp;
        for (const auto & It : Mods)
            temp += It + ";";
        temp.erase(temp.end()-1);
        mConfig["AdditionalModulePaths"] = temp;
    }

    if (vm.count("python-path")) {
        vector<string> Paths = vm["python-path"].as< vector<string> >();
        for (const auto & It : Paths)
            Base::Interpreter().addPythonPath(It.c_str());
    }

    if (vm.count("input-file")) {
        vector<string> files(vm["input-file"].as< vector<string> >());
        int OpenFileCount=0;
        for (const auto & It : files) {

            //cout << "Input files are: "
            //     << vm["input-file"].as< vector<string> >() << "\n";

            std::ostringstream temp;
            temp << "OpenFile" << OpenFileCount;
            mConfig[temp.str()] = It;
            OpenFileCount++;
        }
        std::ostringstream buffer;
        buffer << OpenFileCount;
        mConfig["OpenFileCount"] = buffer.str();
    }

    if (vm.count("output")) {
        string file = vm["output"].as<string>();
        mConfig["SaveFile"] = file;
    }

    if (vm.count("hidden")) {
        mConfig["StartHidden"] = "1";
    }

    if (vm.count("write-log")) {
        mConfig["LoggingFile"] = "1";
        //mConfig["LoggingFileName"] = vm["write-log"].as<string>();
        mConfig["LoggingFileName"] = mConfig["UserAppData"] + mConfig["ExeName"] + ".log";
    }

    if (vm.count("log-file")) {
        mConfig["LoggingFile"] = "1";
        mConfig["LoggingFileName"] = vm["log-file"].as<string>();
    }

    if (vm.count("user-cfg")) {
        mConfig["UserParameter"] = vm["user-cfg"].as<string>();
    }

    if (vm.count("system-cfg")) {
        mConfig["SystemParameter"] = vm["system-cfg"].as<string>();
    }

    if (vm.count("grant")) {
        // consumed by ExpressionSecurity::Runtime on first use
        const auto &specs = vm["grant"].as< vector<string> >();
        string joined;
        for (const auto &spec : specs) {
            if (!joined.empty())
                joined += "\n";
            joined += spec;
        }
        mConfig["ExpressionGrants"] = joined;
    }

    if (vm.count("policy"))
        mConfig["ExpressionPolicyFile"] = vm["policy"].as<string>();

    if (vm.count("run-test")) {
        string testCase = vm["run-test"].as<string>();
        if ( "0" == testCase) {
            testCase = "TestApp.All";
        }
        else if (testCase.empty()) {
            testCase = "TestApp.PrintAll";
        }
        mConfig["TestCase"] = testCase;
        mConfig["RunMode"] = "Internal";
        mConfig["ScriptFileName"] = "FreeCADTest";
        //sScriptName = FreeCADTest;
    }

    if (vm.count("single-instance")) {
        mConfig["SingleInstance"] = "1";
    }

    if (vm.count("dump-config")) {
        std::stringstream str;
        for (const auto & it : mConfig) {
            str << it.first << "=" << it.second << std::endl;
        }
        THROWM(Base::ProgramInformation, str.str())
    }

    if (vm.count("get-config")) {
        std::string configKey = vm["get-config"].as<string>();
        std::stringstream str;
        std::map<std::string,std::string>::iterator pos;
        pos = mConfig.find(configKey);
        if (pos != mConfig.end()) {
            str << pos->second;
        }
        str << std::endl;
        THROWM(Base::ProgramInformation, str.str())
    }

    if (vm.count("set-config")) {
        std::vector<std::string> configKeyValue = vm["set-config"].as< std::vector<std::string> >();
        for (const auto& it : configKeyValue) {
            auto pos = it.find('=');
            if (pos != std::string::npos) {
                std::string key = it.substr(0, pos);
                std::string val = it.substr(pos + 1);
                mConfig[key] = val;
            }
        }
    }
}
}


void Application::initConfig(int argc, char ** argv)
{
    // Node types are the registered ones: ours and pivy's all are. A user's
    // own setting stays.
    if (!qEnvironmentVariableIsSet("COIN_NO_SOTYPE_DYNLOAD")
        && qEnvironmentVariableIntValue("COIN_SOTYPE_DYNLOAD") <= 0) {
        qputenv("COIN_NO_SOTYPE_DYNLOAD", "1");
    }

    // find the home path....
    mConfig["AppHomePath"] = FindHomePath(argv[0]);

    // Version of the application extracted from SubWCRef into src/Build/Version.h
    // We only set these keys if not yet defined. Therefore it suffices to search
    // only for 'BuildVersionMajor'.
    if (App::Application::Config().find("BuildVersionMajor") == App::Application::Config().end()) {
        std::stringstream str;
        str << FCVersionMajor
            << "." << FCVersionMinor
            << "." << FCVersionPoint;
        App::Application::Config()["ExeVersion"         ] = str.str();
        App::Application::Config()["BuildVersionMajor"  ] = FCVersionMajor;
        App::Application::Config()["BuildVersionMinor"  ] = FCVersionMinor;
        App::Application::Config()["BuildVersionPoint"  ] = FCVersionPoint;
        App::Application::Config()["BuildVersionSuffix" ] = FCVersionSuffix;
        // The FreeCAD release documents state they were written by
        // (Document.cpp): the one the code derives from, the same as the
        // above unless the product numbers itself.
        App::Application::Config()["BaseVersionMajor"   ] = FCBaseVersionMajor;
        App::Application::Config()["BaseVersionMinor"   ] = FCBaseVersionMinor;
        App::Application::Config()["BuildRevision"      ] = FCRevision;
        App::Application::Config()["BuildRepositoryURL" ] = FCRepositoryURL;
        App::Application::Config()["BuildRevisionDate"  ] = FCRevisionDate;
#if defined(FCRepositoryHash)
        App::Application::Config()["BuildRevisionHash"  ] = FCRepositoryHash;
#endif
#if defined(FCRepositoryBranch)
        App::Application::Config()["BuildRevisionBranch"] = FCRepositoryBranch;
#endif
    }

    _argc = argc;
    _argv = argv;

    // Now it's time to read-in the file branding.xml if it exists
    Branding brand;
    QString binDir = QString::fromUtf8((mConfig["AppHomePath"] + "bin").c_str());
    QFileInfo fi(binDir, QStringLiteral("branding.xml"));
    if (fi.exists() && brand.readFile(fi.absoluteFilePath())) {
        Branding::XmlConfig cfg = brand.getUserDefines();
        for (Branding::XmlConfig::iterator it = cfg.begin(); it != cfg.end(); ++it) {
            App::Application::Config()[it.key()] = it.value();
        }
    }

    variables_map vm;
    {
        BOOST_SCOPE_EXIT_ALL(&) {
            // console-mode needs to be set (if possible) also in case parseProgramOptions
            // throws, as it's needed when reporting such exceptions
            if (vm.count("console")) {
                mConfig["Console"] = "1";
                mConfig["RunMode"] = "Cmd";
            }
        };
        parseProgramOptions(argc, argv, mConfig["ExeName"], vm);
    }

    if (vm.count("keep-deprecated-paths")) {
        mConfig["KeepDeprecatedPaths"] = "1";
    }

    // A Python suite run (-t) given no profile of its own -- no
    // FREECAD_USER_HOME, and not both -u and -s -- read and wrote the
    // account's own user.cfg and system.cfg (register 320, the mini
    // 2026-12-10). It gets a home of its own instead: made here, before the
    // first parameter is read; set in the environment, so that what it
    // starts -- a worker, a console program -- has it too; removed at the
    // end (destruct). A FREECAD_USER_DATA given is kept: it is the caller's.
    // The Test workbench run in a user's own session does not come here.
    // KEEP ALIKE with tests/src/TempGuard.cpp, which gives every C++ test
    // executable the same: a folder named fc-home-... in the temporary
    // folder, FREECAD_USER_HOME, FC_TEST_OWN_HOME=1.
    if (vm.count("run-test") && qEnvironmentVariableIsEmpty("FREECAD_USER_HOME")
        && !(vm.count("user-cfg") && vm.count("system-cfg"))) {
        QTemporaryDir made(QDir::tempPath() + QStringLiteral("/fc-home-XXXXXX"));
        if (!made.isValid()) {
            // rather no run than one on the account's own profile
            THROWM(Base::FileSystemError,
                   "no FREECAD_USER_HOME, and no home of its own could be made for this test "
                   "run in " + QDir::tempPath().toStdString() + ": " + made.errorString().toStdString());
        }
        made.setAutoRemove(false);
        const QString path = QDir::toNativeSeparators(made.path());
        setTestVariable("FREECAD_USER_HOME", path);
        setTestVariable("FC_TEST_OWN_HOME", QStringLiteral("1"));
        madeTestHome() = path.toUtf8().constData();
        std::cout << "no FREECAD_USER_HOME: this test run uses its own profile at "
                  << madeTestHome() << " (removed at the end)" << std::endl;
    }

    // extract home paths
    ExtractUserPath();

    // A start that names its own user.cfg (-u, --user-cfg) is on a made
    // profile as much as one with a made home (see ExtractUserPath).
    if (vm.count("user-cfg")) {
        mConfig["UserHomeMade"] = "1";
    }

#   ifdef FC_DEBUG
    mConfig["Debug"] = "1";
#   else
    mConfig["Debug"] = "0";
#   endif

    if (!Py_IsInitialized()) {
        // init python
        PyImport_AppendInittab ("FreeCAD", init_freecad_module);
        PyImport_AppendInittab ("__FreeCADBase__", init_freecad_base_module);
    }
    else {
        // "import FreeCAD" in a normal Python 3.12 interpreter would raise
        //     Fatal Python error: PyImport_AppendInittab:
        //         PyImport_AppendInittab() may not be called after Py_Initialize()
        //  because the (external) interpreter is already initialized.
        //  Therefore we use a workaround as described in https://stackoverflow.com/a/57019607

        PyObject *sysModules = PyImport_GetModuleDict();

        const char *moduleName = "FreeCAD";
        PyImport_AddModule(moduleName);
        ApplicationMethods = Application::Methods;
        PyObject *pyModule = init_freecad_module();
        PyDict_SetItemString(sysModules, moduleName, pyModule);
        Py_DECREF(pyModule);

        moduleName = "__FreeCADBase__";
        PyImport_AddModule(moduleName);
        pyModule = init_freecad_base_module();
        PyDict_SetItemString(sysModules, moduleName, pyModule);
        Py_DECREF(pyModule);
    }

    const char* pythonpath = Base::Interpreter().init(argc,argv);
    if (pythonpath)
        mConfig["PythonSearchPath"] = pythonpath;
    else
        Base::Console().Warning("Encoding of Python paths failed\n");

    // Handle the options that have impact on the init process
    processProgramOptions(vm, mConfig);

    // Init console ===========================================================
    Base::PyGILStateLocker lock;
    _pConsoleObserverStd = new Base::ConsoleObserverStd();
    Base::Console().AttachObserver(_pConsoleObserverStd);
    if (mConfig["LoggingConsole"] != "1") {
        _pConsoleObserverStd->bMsg = false;
        _pConsoleObserverStd->bLog = false;
        _pConsoleObserverStd->bWrn = false;
        _pConsoleObserverStd->bErr = false;
    }
    if (mConfig["Verbose"] == "Strict")
        Base::Console().UnsetConsoleMode(Base::ConsoleSingleton::Verbose);

    // file logging Init ===========================================================
    if (mConfig["LoggingFile"] == "1") {
        _pConsoleObserverFile = new Base::ConsoleObserverFile(mConfig["LoggingFileName"].c_str());
        Base::Console().AttachObserver(_pConsoleObserverFile);
    }
    else
        _pConsoleObserverFile = nullptr;

    // Banner ===========================================================
    if (!(mConfig["RunMode"] == "Cmd")) {
        // Remove banner if FreeCAD is invoked via the -c command as regular
        // Python interpreter
        if (!(mConfig["Verbose"] == "Strict"))
            Base::Console().Message("%s %s, Libs: %s.%s.%s%sR%s\n%s",
                              mConfig["ExeName"].c_str(),
                              mConfig["ExeVersion"].c_str(),
                              mConfig["BuildVersionMajor"].c_str(),
                              mConfig["BuildVersionMinor"].c_str(),
                              mConfig["BuildVersionPoint"].c_str(),
                              mConfig["BuildVersionSuffix"].c_str(),
                              mConfig["BuildRevision"].c_str(),
                              mConfig["CopyrightInfo"].c_str());
        else
            Base::Console().Message("%s %s, Libs: %s.%s.%s%sR%s\n",
                              mConfig["ExeName"].c_str(),
                              mConfig["ExeVersion"].c_str(),
                              mConfig["BuildVersionMajor"].c_str(),
                              mConfig["BuildVersionMinor"].c_str(),
                              mConfig["BuildVersionPoint"].c_str(),
                              mConfig["BuildVersionSuffix"].c_str(),
                              mConfig["BuildRevision"].c_str());
    }
    LoadParameters();

    auto loglevelParam = _pcUserParamMngr->GetGroup("BaseApp/LogLevels");
    const auto &loglevels = loglevelParam->GetIntMap();
    bool hasDefault = false;
    for (const auto &v : loglevels) {
        if (v.first == "Default") {
#ifndef FC_DEBUG
            if (v.second>=0) {
                hasDefault = true;
                Base::Console().SetDefaultLogLevel(v.second);
            }
#endif
        }
        else if (v.first == "DebugDefault") {
#ifdef FC_DEBUG
            if (v.second>=0) {
                hasDefault = true;
                Base::Console().SetDefaultLogLevel(v.second);
            }
#endif
        }
        else {
            *Base::Console().GetLogLevel(v.first.c_str()) = v.second;
        }
    }

    if (!hasDefault) {
#ifdef FC_DEBUG
        loglevelParam->SetInt("DebugDefault", Base::Console().LogLevel(-1));
#else
        loglevelParam->SetInt("Default", Base::Console().LogLevel(-1));
#endif
    }

    // Change application tmp. directory
    std::string tmpPath = _pcUserParamMngr->GetGroup("BaseApp/Preferences/General")->GetASCII("TempPath");
    Base::FileInfo di(tmpPath);
    if (di.exists() && di.isDir()) {
        mConfig["AppTempPath"] = tmpPath + "/";
    }

    // The most a rename or a delete waits for something that has its file
    // open for a moment -- a file monitor, an antivirus, a slow share
    // (docs/WorkerProcess.md sec 47)
    Base::FileInfo::setRetryLimit(_pcUserParamMngr->GetGroup("BaseApp/Preferences/General")
                                      ->GetFloat("FileRetrySeconds", 10.0));


    // capture python variables
    SaveEnv("PYTHONPATH");
    SaveEnv("PYTHONHOME");
    SaveEnv("TCL_LIBRARY");
    SaveEnv("TCLLIBPATH");

    // capture CasCade variables
    SaveEnv("CSF_MDTVFontDirectory");
    SaveEnv("CSF_MDTVTexturesDirectory");
    SaveEnv("CSF_UnitsDefinition");
    SaveEnv("CSF_UnitsLexicon");
    SaveEnv("CSF_StandardDefaults");
    SaveEnv("CSF_PluginDefaults");
    SaveEnv("CSF_LANGUAGE");
    SaveEnv("CSF_SHMessage");
    SaveEnv("CSF_XCAFDefaults");
    SaveEnv("CSF_GraphicShr");
    SaveEnv("CSF_IGESDefaults");
    SaveEnv("CSF_STEPDefaults");

    // capture path
    SaveEnv("PATH");

    // Save version numbers of the libraries
#ifdef OCC_VERSION_STRING_EXT
    mConfig["OCC_VERSION"] = OCC_VERSION_STRING_EXT;
#endif
    mConfig["BOOST_VERSION"] = BOOST_LIB_VERSION;
    mConfig["PYTHON_VERSION"] = PY_VERSION;
    mConfig["QT_VERSION"] = QT_VERSION_STR;
    mConfig["EIGEN_VERSION"] = fcEigen3Version;
    mConfig["PYSIDE_VERSION"] = fcPysideVersion;
#ifdef SMESH_VERSION_STR
    mConfig["SMESH_VERSION"] = SMESH_VERSION_STR;
#endif
    mConfig["XERCESC_VERSION"] = fcXercescVersion;


    logStatus();
}

void Application::SaveEnv(const char* s)
{
    char *c = getenv(s);
    if (c)
        mConfig[s] = c;
}

void Application::initApplication()
{
    // interpreter and Init script ==========================================================
    // register scripts
    new Base::ScriptProducer( "CMakeVariables", CMakeVariables );
    new Base::ScriptProducer( "FreeCADInit",    FreeCADInit    );
    new Base::ScriptProducer( "FreeCADTest",    FreeCADTest    );

    // creating the application
    if (!(mConfig["Verbose"] == "Strict"))
        Base::Console().Log("Create Application\n");
    Application::_pcSingleton = new Application(mConfig);
    // The generated parameter classes of the App side, made here on the
    // main thread before any pool thread can be the first to read one
    // (docs/ParamThreads.md)
    ParamRegistry::openSide(false);
#ifdef FC_EXPR_IMAGE_HOST
    // the expression surface's record on save and open (docs/Sandbox.md
    // 7.17 (b)); it connects application signals, so not before this
    ExpressionSandbox::connectSurfaceRecord();
#endif

    // The module roots a type string in a document may import from
    // (Base::Type::importModule): the same Mod directories FreeCADInit
    // puts on sys.path -- the installation's, the user's, the macro
    // directory's, and --module-path.  Nothing else: a saved
    // "json::Whatever" must not import the stdlib (user ruling
    // 2026-09-05, docs/Sandbox.md 13).
    Base::Type::addModuleRoot(mConfig["AppHomePath"] + "Mod");
    Base::Type::addModuleRoot(getUserAppDataDir() + "Mod");
    Base::Type::addModuleRoot(getUserMacroDir() + "Mod");
    // An installation has the modules' binaries in its library directory,
    // not in Mod/<X> as a build tree has: without these a saved
    // "Spreadsheet::Sheet" was refused in every installed package unless
    // the module happened to be loaded. The files directly in them only.
    Base::Type::addModuleLibDir(mConfig["AppHomePath"] + "lib");
    Base::Type::addModuleLibDir(mConfig["AppHomePath"] + "lib64");
    Base::Type::addModuleLibDir(getLibraryDir());
    {
        const std::string& extra = mConfig["AdditionalModulePaths"];
        std::string::size_type start = 0;
        while (start <= extra.size() && !extra.empty()) {
            std::string::size_type end = extra.find(';', start);
            if (end == std::string::npos)
                end = extra.size();
            if (end > start)
                Base::Type::addModuleRoot(extra.substr(start, end - start));
            start = end + 1;
        }
    }

    // The host CODE chokepoint (F1, docs/Sandbox.md 7.29): every host
    // Python file the interpreter is asked to run is host.exec under
    // whatever sandbox principal is on the scope stack.  Base cannot see
    // this runtime, so it takes the check as a callback; with no
    // principal active -- the user's own click, every startup script --
    // it decides nothing and runFile behaves as it always did.
    Base::Interpreter().setFileGuard([](const char* fileName) {
        ExpressionSecurity::checkHostPath(ExpressionSecurity::Permission::HostExec,
                                          fileName ? fileName : "");
    });

    // set up Unit system default
    Base::UnitsApi::setSchema(static_cast<Base::UnitSystem>(UnitsParams::getUserSchema()));
    Base::UnitsApi::setDecimals(static_cast<int>(UnitsParams::getDecimals()));

    // In case we are using fractional inches, get user setting for min unit
    Base::QuantityFormat::setDefaultDenominator(static_cast<int>(UnitsParams::getFracInch()));

    // The number of decimals and the inch fraction are the same for every
    // document: a change is put in force when it is made, wherever it was
    // made. The unit system depends on the active document, and is
    // Gui::Application's to follow.
    static fastsignals::scoped_connection unitsChanged
        = UnitsParams::signalParamChanged().connect([](const char* name) {
              if (!name) {
                  return;
              }
              if (strcmp(name, "Decimals") == 0) {
                  Base::UnitsApi::setDecimals(static_cast<int>(UnitsParams::getDecimals()));
              }
              else if (strcmp(name, "FracInch") == 0) {
                  Base::QuantityFormat::setDefaultDenominator(
                      static_cast<int>(UnitsParams::getFracInch()));
              }
          });


#if defined (_DEBUG)
    Base::Console().Log("Application is built with debug information\n");
#endif

    // starting the init script
    Base::Console().Log("Run App init script\n");
    try {
        Base::Interpreter().runString(Base::ScriptFactory().ProduceScript("CMakeVariables"));
        Base::Interpreter().runString(Base::ScriptFactory().ProduceScript("FreeCADInit"));
    }
    catch (const Base::Exception& e) {
        e.ReportException();
    }

    // seed randomizer
    srand(time(nullptr));

    // What killed or crashed processes left in the user cache that holds
    // nothing to recover (docs/WorkerProcess.md sec 49)
    CacheSweep::start();

    // Windows without long paths, and a cache folder deep enough that a
    // document's transient folder there cannot hold its history: said once,
    // in the log (a save then says so itself, Document::embedHistory())
    if (const std::size_t limit = Base::FileInfo::shortPathLimit()) {
        // A transient folder's name (Thundereal_Doc_<uuid>_<hash>_<pid>) and
        // the longest file the history makes in it
        constexpr std::size_t needed = 64 + 54;
        const std::string cache = getUserCachePath();
        if (cache.size() + needed > limit) {
            Base::Console().Warning(
                "The folder documents keep their working files in, %s (%d characters), is too "
                "deep for Windows without long paths: their history cannot be saved with them "
                "once its paths pass %d characters. Turn on long paths (the policy 'Enable Win32 "
                "long paths') or use a shorter temporary folder (FREECAD_USER_TEMP).\n",
                cache.c_str(),
                static_cast<int>(cache.size()),
                static_cast<int>(limit));
        }
    }

    // What the service helpers are started by, read on this thread: their
    // calls come on any (docs/WorkerProcess.md sec 77)
    ServiceWorkers::init();
}

std::list<std::string> Application::getCmdLineFiles()
{
    std::list<std::string> files;

    // cycling through all the open files
    unsigned short count = 0;
    count = atoi(mConfig["OpenFileCount"].c_str());
    std::string File;

    for (unsigned short i=0; i<count; i++) {
        // getting file name
        std::ostringstream temp;
        temp << "OpenFile" << i;

        std::string file(mConfig[temp.str()]);
        files.push_back(file);
    }

    return files;
}

std::list<std::string> Application::processFiles(const std::list<std::string>& files)
{
    std::list<std::string> processed;
    Base::Console().Log("Init: Processing command line files\n");
    for (const auto & it : files) {
        Base::FileInfo file(it);

        Base::Console().Log("Init:     Processing file: %s\n",file.filePath().c_str());

        try {
            if (file.hasExtension("fcstd")
                    || file.hasExtension("tstd")
                    || file.hasExtension("std")
                    || file.fileName() == "Document.xml"
                    || (file.isDir() && Base::FileInfo(it + "/Document.xml").exists()))
            {
                // try to open
                Application::_pcSingleton->openDocument(file.filePath().c_str());
                processed.push_back(it);
            }
            else if (file.hasExtension("fcscript") || file.hasExtension("fcmacro")) {
                InvocationScope scope("script");
                Base::Interpreter().runFile(file.filePath().c_str(), true);
                processed.push_back(it);
            }
            else if (file.hasExtension("py")) {
                InvocationScope scope("script");
                try {
                    Base::Interpreter().addPythonPath(file.dirPath().c_str());
                    Base::Interpreter().loadModule(file.fileNamePure().c_str());
                    processed.push_back(it);
                }
                catch (const Base::PyException&) {
                    // if loading the module does not work, try just running the script (run in __main__)
                    Base::Interpreter().runFile(file.filePath().c_str(),true);
                    processed.push_back(it);
                }
            }
            else {
                std::string ext = file.extension();
                std::vector<std::string> mods = App::GetApplication().getImportModules(ext.c_str());
                if (!mods.empty()) {
                    std::string literal = Base::Tools::pythonLiteral(file.filePath());

                    Base::Interpreter().loadModule(mods.front().c_str());
                    Base::Interpreter().runStringArg("import %s",mods.front().c_str());
                    Base::Interpreter().runStringArg("%s.open(%s)",mods.front().c_str(),
                            literal.c_str());
                    processed.push_back(it);
                    Base::Console().Log("Command line open: %s.open(%s)\n",mods.front().c_str(),literal.c_str());
                }
                else if (file.exists()) {
                    Base::Console().Warning("File format not supported: %s \n", file.filePath().c_str());
                }
            }
        }
        catch (const Base::SystemExitException&) {
            throw; // re-throw to main() function
        }
        catch (const Base::Exception& e) {
            Base::Console().Error("Exception while processing file: %s [%s]\n", file.filePath().c_str(), e.what());
        }
        catch (...) {
            Base::Console().Error("Unknown exception while processing file: %s \n", file.filePath().c_str());
        }
    }

    return processed; // successfully processed files
}

void Application::processCmdLineFiles()
{
    // process files passed to command line
    std::list<std::string> files = getCmdLineFiles();
    std::list<std::string> processed = processFiles(files);

    if (files.empty()) {
        if (mConfig["RunMode"] == "Exit")
            mConfig["RunMode"] = "Cmd";
    }
    else if (processed.empty() && files.size() == 1 && mConfig["RunMode"] == "Cmd") {
        // In case we are in console mode and the argument is not a file but Python code
        // then execute it. This is to behave like the standard Python executable.
        Base::FileInfo file(files.front());
        if (!file.exists()) {
            Base::Interpreter().runString(files.front().c_str());
            mConfig["RunMode"] = "Exit";
        }
    }

    const std::map<std::string,std::string>& cfg = Application::Config();
    std::map<std::string,std::string>::const_iterator it = cfg.find("SaveFile");
    if (it != cfg.end()) {
        std::string output = it->second;

        // Note this is the raw path: escaping it here used to leave FileInfo
        // below, and every message in this block, looking at an escaped name.
        Base::FileInfo fi(output);
        std::string ext = fi.extension();
        try {
            std::vector<std::string> mods = App::GetApplication().getExportModules(ext.c_str());
            if (!mods.empty()) {
                Base::Interpreter().loadModule(mods.front().c_str());
                Base::Interpreter().runStringArg("import %s",mods.front().c_str());
                Base::Interpreter().runStringArg("%s.export(App.ActiveDocument.Objects, %s)"
                    ,mods.front().c_str(),Base::Tools::pythonLiteral(output).c_str());
            }
            else {
                Base::Console().Warning("File format not supported: %s \n", output.c_str());
            }
        }
        catch (const Base::Exception& e) {
            Base::Console().Error("Exception while saving to file: %s [%s]\n", output.c_str(), e.what());
        }
        catch (...) {
            Base::Console().Error("Unknown exception while saving to file: %s \n", output.c_str());
        }
    }
}

void Application::runApplication()
{
    // process all files given through command line interface
    processCmdLineFiles();

    if (mConfig["RunMode"] == "Cmd") {
        // Run the commandline interface
        Base::Interpreter().runCommandLine("FreeCAD Console mode");
    }
    else if (mConfig["RunMode"] == "Internal") {
        // A test run has its Qt application from the start, the main
        // thread's: else the first test to call a helper from a thread of
        // its own would decide where it is, for every test after it
        // (docs/WorkerProcess.md sec 113)
        if (!mConfig["TestCase"].empty()) {
            ensureCoreApplication();
        }
        // run internal script
        Base::Console().Log("Running internal script:\n");
        Base::Interpreter().runString(Base::ScriptFactory().ProduceScript(mConfig["ScriptFileName"].c_str()));
    }
    else if (mConfig["RunMode"] == "Exit") {
        // getting out
        Base::Console().Log("Exiting on purpose\n");
    }
    else {
        Base::Console().Log("Unknown Run mode (%d) in main()?!?\n\n", mConfig["RunMode"].c_str());
    }
}

void Application::logStatus()
{
    std::string time_str = boost::posix_time::to_simple_string(
        boost::posix_time::second_clock::local_time());
    Base::Console().Log("Time = %s\n", time_str.c_str());

    for (const auto & It : mConfig) {
        Base::Console().Log("%s = %s\n", It.first.c_str(), It.second.c_str());
    }
}

// The colour parameters an older config means differently: their alpha
// byte was read as a transparency, and since the convention flip
// (Base/Color.h) it is an opacity. Only these two -- every other colour
// preference was edited through ColorButton, which always stored a
// QColor alpha, so its bytes already mean opacity. Converted ONLY when a
// new vendor's config is first seeded from the previous vendor's, in
// LoadParameters() and in migrateUserFiles(): the vendor rename is what
// marks the convention change, so a config that already has the new name
// is already in the new meaning.
static void convertLegacyConfigColours(const std::string &path)
{
    Base::Reference<ParameterManager> mgr = ParameterManager::Create();
    if (mgr->LoadDocument(path.c_str()) != 1)
        return;
    bool changed = false;
    auto flip = [&mgr, &changed](const char *group, const char *name) {
        Base::Reference<ParameterGrp> grp = mgr->GetGroup(group);
        // Stated in the file, not a default: two different presets
        // coming back equal is the only way to tell without a lookup API.
        unsigned long v = grp->GetUnsigned(name, 0);
        if (v != grp->GetUnsigned(name, 1))
            return;
        grp->SetUnsigned(name, (v & ~0xFFUL) | (0xFF - (v & 0xFF)));
        changed = true;
    };
    flip("BaseApp/Preferences/Mod/Part", "DefaultDatumColor");
    flip("BaseApp/Preferences/Mod/PartDesign", "DefaultDatumColor");
    flip("BaseApp/Preferences/Mod/Sketcher/General", "FaceColor");
    if (changed)
        mgr->SaveDocument(path.c_str());
}

void Application::LoadParameters()
{
    // Init parameter sets ===========================================================
    //
    if (!mConfig.count("IssuePage")) {
        mConfig["IssuePage"] = "https://github.com/FreeCAD/FreeCAD/issues";
    }
    auto migrated = mConfig.find("UserFilesMigrated");
    if (migrated != mConfig.end()) {
        Base::Console().Message("%s\n", migrated->second.c_str());
    }

    std::string vendorPrefix;
    if (mConfig.count("VendorCFGPrefix"))
        vendorPrefix = mConfig["VendorCFGPrefix"];

    if (mConfig.find("UserParameter") == mConfig.end()) {
        std::string path = mConfig["UserConfigPath"] + vendorPrefix + "user.cfg";
        if (vendorPrefix.size() && !FileInfo(path).exists()) {
            FileInfo fi(mConfig["UserConfigPath"] + "user.cfg");
            if (fi.exists()) {
                if (fi.copyTo(path.c_str())) {
                    convertLegacyConfigColours(path);
                }
                else {
                    Base::Console().Warning("Your settings could not be copied from '%s' to "
                                            "'%s': this version starts with its defaults\n",
                                            fi.filePath().c_str(), path.c_str());
                }
            }
        }
        mConfig["UserParameter"] = path;
    }
    if (mConfig.find("SystemParameter") == mConfig.end()) {
        std::string path = mConfig["UserConfigPath"] + vendorPrefix + "system.cfg";
        if (vendorPrefix.size() && !FileInfo(path).exists()) {
            FileInfo fi(mConfig["UserConfigPath"] + "system.cfg");
            if (fi.exists() && !fi.copyTo(path.c_str())) {
                Base::Console().Warning("The system settings could not be copied from '%s' to "
                                        "'%s': this version starts with its defaults\n",
                                        fi.filePath().c_str(), path.c_str());
            }
        }
        mConfig["SystemParameter"] = path;
    }


    // create standard parameter sets
    _pcSysParamMngr = ParameterManager::Create();
    _pcSysParamMngr->SetSerializer(new ParameterSerializer(mConfig["SystemParameter"]));

    _pcUserParamMngr = ParameterManager::Create();
    _pcUserParamMngr->SetSerializer(new ParameterSerializer(mConfig["UserParameter"]));

    try {
        if (_pcSysParamMngr->LoadOrCreateDocument() && !(mConfig["Verbose"] == "Strict")) {
            // Configuration file optional when using as Python module
            if (!Py_IsInitialized()) {
                Base::Console().Warning("   Parameter does not exist, writing initial one\n");
                Base::Console().Message("%s", brandText(
                                        "   This warning normally means that FreeCAD is running for the first time\n"
                                        "   or the configuration was deleted or moved. FreeCAD is generating the standard\n"
                                        "   configuration.\n").c_str());
            }
        }
    }
    catch (const Base::Exception& e) {
        // try to proceed with an empty XML document
        Base::Console().Error("%s in file %s.\n"
                              "Continue with an empty configuration.\n",
                              e.what(), mConfig["SystemParameter"].c_str());
        _pcSysParamMngr->CreateDocument();
    }

    try {
        if (_pcUserParamMngr->LoadOrCreateDocument() && !(mConfig["Verbose"] == "Strict")) {
            // The user parameter file doesn't exist. When an alternative parameter file is offered
            // this will be used.
            std::map<std::string, std::string>::iterator it = mConfig.find("UserParameterTemplate");
            if (it != mConfig.end()) {
                QString path = QString::fromUtf8(it->second.c_str());
                if (QDir(path).isRelative()) {
                    QString home = QString::fromUtf8(mConfig["AppHomePath"].c_str());
                    path = QFileInfo(QDir(home), path).absoluteFilePath();
                }
                QFileInfo fi(path);
                if (fi.exists()) {
                    _pcUserParamMngr->LoadDocument(path.toUtf8().constData());
                }
            }

            // Configuration file optional when using as Python module
            if (!Py_IsInitialized()) {
                Base::Console().Warning("   User settings do not exist, writing initial one\n");
                Base::Console().Message("%s", brandText(
                                        "   This warning normally means that FreeCAD is running for the first time\n"
                                        "   or your configuration was deleted or moved. The system defaults\n"
                                        "   will be automatically generated for you.\n").c_str());
            }
        }
    }
    catch (const Base::Exception& e) {
        // try to proceed with an empty XML document
        Base::Console().Error("%s in file %s.\n"
                              "Continue with an empty configuration.\n",
                              e.what(), mConfig["UserParameter"].c_str());
        _pcUserParamMngr->CreateDocument();
    }
}

#if defined(_MSC_VER) && BOOST_VERSION < 108300
    // fix weird error while linking boost (all versions of VC)
    // VS2010: https://forum.freecad.org/viewtopic.php?f=4&t=1886&p=12553&hilit=boost%3A%3Afilesystem%3A%3Aget#p12553
    namespace boost { namespace program_options { std::string arg="arg"; } }
    namespace boost { namespace program_options {
    const unsigned options_description::m_default_line_length = 80;
    } }
#endif

// A helper function to simplify the main part.
template<class T>
ostream& operator<<(ostream& os, const vector<T>& v)
{
    copy(v.begin(), v.end(), ostream_iterator<T>(cout, " "));
    return os;
}

namespace {

/*!
 * \brief getUserHome
 * Returns the user's home directory.
 */
QString getUserHome()
{
    QString path;
#if defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_BSD) || defined(FC_OS_MACOSX)
    // Default paths for the user specific stuff
    struct passwd pwd;
    struct passwd *result;
    const std::size_t buflen = 16384;
    std::vector<char> buffer(buflen);
    int error = getpwuid_r(getuid(), &pwd, buffer.data(), buffer.size(), &result);
    Q_UNUSED(error)
    if (!result)
        THROWM(Base::RuntimeError, "Getting HOME path from system failed!")
    path = QString::fromUtf8(result->pw_dir);
#else
    path = QStandardPaths::writableLocation(QStandardPaths::HomeLocation);
#endif

    return path;
}

/*!
 * \brief getOldGenericDataLocation
 * Returns a directory location where persistent data shared across applications can be stored.
 * This method returns the old non-XDG-compliant root path where to store config files and application data.
 */
#if defined(FC_OS_WIN32)
QString getOldGenericDataLocation(QString home)
{
#if defined(FC_OS_WIN32)
    WCHAR szPath[MAX_PATH];
    std::wstring_convert<std::codecvt_utf8_utf16<wchar_t>> converter;
    if (SUCCEEDED(SHGetFolderPathW(NULL, CSIDL_APPDATA, NULL, 0, szPath))) {
        return QString::fromStdString(converter.to_bytes(szPath));
    }
#elif defined(FC_OS_MACOSX)
    QFileInfo fi(home, QStringLiteral("Library/Preferences"));
    home = fi.absoluteFilePath();
#endif

    return home;
}
#endif

/*!
 * \brief getSubDirectories
 * To a given path it adds the sub-directories where to store application specific files.
 */
// The folder name the user's files go under: 'AppDataName' when the build or the
// branding sets one, so a renamed application can keep the folder its users' files
// are already in, else 'ExeName'.
static std::string appDataName(std::map<std::string,std::string>& mConfig)
{
    auto it = mConfig.find("AppDataName");
    if (it != mConfig.end() && !it->second.empty()) {
        return it->second;
    }
    return mConfig["ExeName"];
}

void getSubDirectories(std::map<std::string,std::string>& mConfig, std::vector<std::string>& appData)
{
    // If 'AppDataSkipVendor' is defined, the value of 'ExeVendor' must not be part of
    // the path.
    if (mConfig.find("AppDataSkipVendor") == mConfig.end()) {
        appData.push_back(mConfig["ExeVendor"]);
    }
    appData.push_back(appDataName(mConfig));
}

/*!
 * \brief getOldDataLocation
 * To a given path it adds the sub-directories where to store application specific files.
 * On Linux or BSD a hidden directory (i.e. starting with a dot) is added.
 */
void getOldDataLocation(std::map<std::string,std::string>& mConfig, std::vector<std::string>& appData)
{
    // Actually the name of the directory where the parameters are stored should be the name of
    // the application due to branding reasons.
#if defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_BSD)
    // If 'AppDataSkipVendor' is defined, the value of 'ExeVendor' must not be part of
    // the path.
    if (mConfig.find("AppDataSkipVendor") == mConfig.end()) {
        appData.push_back(std::string(".") + mConfig["ExeVendor"]);
        appData.push_back(appDataName(mConfig));
    } else {
        appData.push_back(std::string(".") + appDataName(mConfig));
    }

#elif defined(FC_OS_MACOSX) || defined(FC_OS_WIN32)
    getSubDirectories(mConfig, appData);
#endif
}

/*!
 * \brief findUserHomePath
 * If the passed path name is not empty it will be returned, otherwise
 * the user home path of the system will be returned.
 */
QString findUserHomePath(const QString& userHome)
{
    if (userHome.isEmpty()) {
        return getUserHome();
    }
    else {
        return userHome;
    }
}

/*!
 * \brief findPath
 * Returns the path where to store application files to.
 * If \a customHome is not empty it will be used, otherwise a path starting from \a stdHome will be used.
 */
boost::filesystem::path findPath(const QString& stdHome, const QString& customHome,
                                 const std::vector<std::string>& paths, bool create)
{
    QString dataPath = customHome;
    if (dataPath.isEmpty()) {
        dataPath = stdHome;
    }

    boost::filesystem::path appData(Base::FileInfo::stringToPath(dataPath.toStdString()));

    // If a custom user home path is given then don't modify it
    if (customHome.isEmpty()) {
        for (const auto& it : paths)
            appData = appData / it;
    }

    // In order to write to our data path, we must create some directories, first.
    if (create && !boost::filesystem::exists(appData) && !Py_IsInitialized()) {
        try {
            boost::filesystem::create_directories(appData);
        } catch (const boost::filesystem::filesystem_error& e) {
            THROWM(Base::FileSystemError, "Could not create directories. Failed with: " + e.code().message())
        }
    }

    return appData;
}

/*!
 * \brief getCustomPaths
 * Returns a tuple of path names where to store config, data and temp. files.
 * The method therefore reads the environment variables:
 * \list
 * \li FREECAD_USER_HOME
 * \li FREECAD_USER_DATA
 * \li FREECAD_USER_TEMP
 * \endlist
 */
std::tuple<QString, QString, QString> getCustomPaths()
{
    QProcessEnvironment env(QProcessEnvironment::systemEnvironment());
    QString userHome = env.value(QStringLiteral("FREECAD_USER_HOME"));
    QString userData = env.value(QStringLiteral("FREECAD_USER_DATA"));
    QString userTemp = env.value(QStringLiteral("FREECAD_USER_TEMP"));

    // A variable that is set says where the user's files are to be kept --
    // FREECAD_USER_HOME above all is set to say "not my real profile". A
    // folder it names that does not exist yet is made; one that cannot be
    // made ends the start, the error naming the variable and the path. Until
    // 2026-11-30 such a path was cleared without a word, and the run read and
    // wrote the real profile: a typo, or a folder not made yet, was enough.
    // An empty variable is "not set".
    auto toNativePath = [](QString& path, const char* name) {
        if (path.isEmpty()) {
            return;
        }
        if (!QDir(path).exists() && !QDir().mkpath(path)) {
            FC_THROWM(Base::FileSystemError,
                      name << " names " << QDir::toNativeSeparators(path).toStdString()
                           << ", which does not exist and cannot be made: refusing to fall "
                              "back to the default profile");
        }
        path = QDir::toNativeSeparators(QDir(path).canonicalPath());
    };

    // verify env. variables
    toNativePath(userHome, "FREECAD_USER_HOME");
    toNativePath(userData, "FREECAD_USER_DATA");
    toNativePath(userTemp, "FREECAD_USER_TEMP");

    // if FREECAD_USER_HOME is set but not FREECAD_USER_DATA
    if (!userHome.isEmpty() && userData.isEmpty()) {
        userData = userHome;
    }

    // if FREECAD_USER_HOME is set but not FREECAD_USER_TEMP
    if (!userHome.isEmpty() && userTemp.isEmpty()) {
        QDir dir(userHome);
        dir.mkdir(QStringLiteral("temp"));
        QFileInfo fi(dir, QStringLiteral("temp"));
        userTemp = fi.absoluteFilePath();
    }

    return {userHome, userData, userTemp};
}

/*!
 * \brief getStandardPaths
 * Returns a tuple of XDG-compliant standard paths names where to store config, data and cached files.
 * The method therefore reads the environment variables:
 * \list
 * \li XDG_CONFIG_HOME
 * \li XDG_DATA_HOME
 * \li XDG_CACHE_HOME
 * \endlist
 */
std::tuple<QString, QString, QString, QString> getStandardPaths()
{
    QString configHome = QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation);
    QString dataHome = QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation);
    QString cacheHome = QStandardPaths::writableLocation(QStandardPaths::GenericCacheLocation);
    QString tempPath = QStandardPaths::writableLocation(QStandardPaths::TempLocation);

    // Keep the old behaviour
#if defined(FC_OS_WIN32)
    configHome = getOldGenericDataLocation(QString());
    dataHome = configHome;

    // On systems with non-7-bit-ASCII application data directories
    // GetTempPathW will return a path in DOS format. This path will be
    // accepted by boost's file_lock class.
    // Since boost 1.76 there is now a version that accepts a wide string.
#if (BOOST_VERSION < 107600)
    tempPath = QString::fromStdString(Base::FileInfo::getTempPath());
    cacheHome = tempPath;
#endif
#endif

    return std::make_tuple(configHome, dataHome, cacheHome, tempPath);
}

/*!
 * \brief copyTree
 * Copies the folder \a from into \a to, leaving every file already there as it
 * is, and the top level entries \a skipTop names out. Links are copied as
 * links. Returns the number of entries that could not be copied.
 */
int copyTree(const QString& from, const QString& to, const std::function<bool(const QString&)>& skipTop)
{
    int failed = 0;
    const QDir source(from);
    QDirIterator it(from, QDir::AllEntries | QDir::NoDotAndDotDot | QDir::Hidden | QDir::System,
                    QDirIterator::Subdirectories);
    while (it.hasNext()) {
        const QString path = it.next();
        const QString rel = source.relativeFilePath(path);
        if (skipTop(rel.section(QLatin1Char('/'), 0, 0))) {
            continue;
        }
        const QFileInfo fi(path);
        const QString target = QDir(to).filePath(rel);
        if (QFileInfo::exists(target) || QFileInfo(target).isSymLink()) {
            continue;
        }
        QDir().mkpath(QFileInfo(target).absolutePath());
        bool ok = true;
        if (fi.isSymLink()) {
            ok = QFile::link(fi.symLinkTarget(), target);
        }
        else if (fi.isDir()) {
            ok = QDir().mkpath(target);
        }
        else {
            ok = QFile::copy(path, target);
        }
        if (!ok) {
            ++failed;
        }
    }
    return failed;
}

/*!
 * \brief replacePathPrefix
 * Points every path in the text file \a file that starts with one of the
 * folders in \a moved at the folder it moved to, in either separator.
 */
void replacePathPrefix(const QString& file, const std::vector<std::pair<QString, QString>>& moved)
{
    QFile f(file);
    if (!f.open(QIODevice::ReadOnly)) {
        return;
    }
    QByteArray text = f.readAll();
    f.close();
    const QByteArray original = text;
    for (const auto& [from, to] : moved) {
        for (const QString& form : {from, QDir::toNativeSeparators(from)}) {
            const QByteArray old = form.toUtf8();
            const QByteArray now = (form == from ? to : QDir::toNativeSeparators(to)).toUtf8();
            qsizetype pos = 0;
            while ((pos = text.indexOf(old, pos)) >= 0) {
                // The whole folder, not one whose name starts with it
                const qsizetype end = pos + old.size();
                const char next = end < text.size() ? text.at(end) : '"';
                if (next == '/' || next == '\\' || next == '"' || next == '<') {
                    text.replace(pos, old.size(), now);
                    pos += now.size();
                }
                else {
                    pos = end;
                }
            }
        }
    }
    if (text != original && f.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
        f.write(text);
    }
}

/*!
 * \brief migrateUserFiles
 * A program that renamed itself finds its users' files under FreeCAD's name.
 * The first time it starts with no settings of its own, it copies them over:
 * the data folder -- macros, add-ons, materials, preference packs -- and the
 * settings, a LinkStage3 release's user.link.cfg before a plain user.cfg, as
 * the one a user of this fork's releases has been using. A path in the
 * settings that pointed into the old folders points into the new ones. The
 * old folders are left as they are, for an upstream FreeCAD still using them,
 * and a note in the new settings folder records the copy, so it is made once.
 * Nothing is copied into a folder the user chose (FREECAD_USER_HOME, ...).
 */
void migrateUserFiles(std::map<std::string, std::string>& mConfig,
                      const QString& configHome,
                      const QString& dataHome,
                      bool keepDeprecatedPaths)
{
    const std::string upstream("FreeCAD");
    if (appDataName(mConfig) == upstream || Py_IsInitialized()) {
        return;
    }
    const QDir newConfig(QString::fromStdString(mConfig["UserConfigPath"]));
    const QDir newData(QString::fromStdString(mConfig["UserAppData"]));
    const QString marker(QStringLiteral("MigratedFrom.txt"));
    if (newConfig.exists(QStringLiteral("user.cfg")) || newConfig.exists(marker)) {
        return;
    }

    std::map<std::string, std::string> old = mConfig;
    old["ExeName"] = upstream;
    old["ExeVendor"] = upstream;
    old.erase("AppDataName");
    std::vector<std::string> subdirs;
    if (keepDeprecatedPaths) {
        getOldDataLocation(old, subdirs);
    }
    else {
        getSubDirectories(old, subdirs);
    }
    auto folder = [&subdirs](const QString& home) {
        return QDir(QString::fromStdString(
            Base::FileInfo::pathToString(findPath(home, QString(), subdirs, false))));
    };
    const QDir oldConfig = folder(configHome);
    const QDir oldData = folder(dataHome);
    if (!oldConfig.exists() && !oldData.exists()) {
        return;
    }

    // The settings are copied below, from the file chosen there; the logs are
    // the old program's.
    int failed = 0;
    if (oldData.exists()) {
        failed += copyTree(oldData.absolutePath(), newData.absolutePath(), [](const QString& name) {
            return name.contains(QLatin1String(".cfg")) || name.endsWith(QLatin1String(".log"))
                || name.endsWith(QLatin1String(".conf"));
        });
    }
    const std::vector<std::pair<QString, QString>> moved {
        {oldData.absolutePath(), newData.absolutePath()},
        {oldConfig.absolutePath(), newConfig.absolutePath()},
    };
    for (const char* name : {"user", "system"}) {
        const QString linkCfg = oldConfig.filePath(QStringLiteral("%1.link.cfg").arg(QLatin1String(name)));
        const QString plainCfg = oldConfig.filePath(QStringLiteral("%1.cfg").arg(QLatin1String(name)));
        const bool fromLink = QFileInfo::exists(linkCfg);
        const QString source = fromLink ? linkCfg : plainCfg;
        if (!QFileInfo::exists(source)) {
            continue;
        }
        const QString target = newConfig.filePath(QStringLiteral("%1.cfg").arg(QLatin1String(name)));
        if (!QFile::copy(source, target)) {
            ++failed;
            continue;
        }
        // A LinkStage3 release wrote the colour convention this build no
        // longer means; an upstream user.cfg may be in either, and is left as
        // this build would read it in place.
        if (fromLink) {
            convertLegacyConfigColours(target.toStdString());
        }
        replacePathPrefix(target, moved);
    }

    QFile note(newConfig.filePath(marker));
    if (note.open(QIODevice::WriteOnly | QIODevice::Text)) {
        note.write(QStringLiteral("Copied on first start from\n%1\n%2\n")
                       .arg(QDir::toNativeSeparators(oldConfig.absolutePath()),
                            QDir::toNativeSeparators(oldData.absolutePath()))
                       .toUtf8());
    }
    // Said once the console is up, in LoadParameters()
    std::ostringstream said;
    said << "Copied the user settings and files from "
         << QDir::toNativeSeparators(oldConfig.absolutePath()).toStdString();
    if (oldData != oldConfig) {
        said << " and " << QDir::toNativeSeparators(oldData.absolutePath()).toStdString();
    }
    if (failed) {
        said << " (" << failed << " could not be copied)";
    }
    mConfig["UserFilesMigrated"] = said.str();
}
}

std::string Application::defaultUserAppDataDir()
{
    std::vector<std::string> subdirs;
    QString dataHome;
    if (mConfig.count("KeepDeprecatedPaths") > 0) {
        dataHome = findUserHomePath(QString());
        getOldDataLocation(mConfig, subdirs);
    }
    else {
        dataHome = std::get<1>(getStandardPaths());
        getSubDirectories(mConfig, subdirs);
    }
    return Base::FileInfo::pathToString(findPath(dataHome, QString(), subdirs, false)) + PATHSEP;
}

void Application::ExtractUserPath()
{
    bool keepDeprecatedPaths = mConfig.count("KeepDeprecatedPaths") > 0;

    // std paths
    mConfig["BinPath"] = mConfig["AppHomePath"] + "bin" + PATHSEP;
    mConfig["DocPath"] = mConfig["AppHomePath"] + "doc" + PATHSEP;

    // this is to support a portable version of FreeCAD
    auto paths = getCustomPaths();
    QString customHome = std::get<0>(paths);
    QString customData = std::get<1>(paths);
    QString customTemp = std::get<2>(paths);

    // get the system standard paths
    auto stdPaths = getStandardPaths();
    QString configHome = std::get<0>(stdPaths);
    QString dataHome = std::get<1>(stdPaths);
    QString cacheHome = std::get<2>(stdPaths);
    QString tempPath = std::get<3>(stdPaths);

    // User home path
    //
    QString homePath = findUserHomePath(customHome);
    mConfig["UserHomePath"] = homePath.toUtf8().data();

    // the old path name to save config and data files
    std::vector<std::string> subdirs;
    if (keepDeprecatedPaths) {
        configHome = homePath;
        dataHome = homePath;
        cacheHome = homePath;
        getOldDataLocation(mConfig, subdirs);
    }
    else {
        getSubDirectories(mConfig, subdirs);
    }

    // User data path
    //
    boost::filesystem::path data = findPath(dataHome, customData, subdirs, true);
    mConfig["UserAppData"] = Base::FileInfo::pathToString(data) + PATHSEP;


    // User config path
    //
    boost::filesystem::path config = findPath(configHome, customHome, subdirs, true);
    mConfig["UserConfigPath"] = Base::FileInfo::pathToString(config) + PATHSEP;

    // Said, so that nothing of a run on a made home reaches for the
    // account's own stores (Gui: the one-time import of the old Qt settings
    // reads Qt's native store only on a start with none of these; -u alone
    // counts as made too, initConfig).
    if (!customHome.isEmpty() || !customData.isEmpty()) {
        mConfig["UserHomeMade"] = "1";
    }


    // User cache path
    //
    std::vector<std::string> cachedirs = subdirs;
    cachedirs.emplace_back("Cache");
    boost::filesystem::path cache = findPath(cacheHome, customTemp, cachedirs, true);
    mConfig["UserCachePath"] = Base::FileInfo::pathToString(cache) + PATHSEP;
    // (said, so that what keeps a cache by Qt's own cache location can go
    // with a made home instead: FREECAD_USER_HOME or FREECAD_USER_TEMP)
    if (!customTemp.isEmpty()) {
        mConfig["UserCacheMade"] = "1";
    }


    // Set application tmp. directory
    //
    std::vector<std::string> empty;
    boost::filesystem::path tmp = findPath(tempPath, customTemp, empty, true);
    mConfig["AppTempPath"] = Base::FileInfo::pathToString(tmp) + PATHSEP;


    // Set the default macro directory
    //
    std::vector<std::string> macrodirs = subdirs;
    macrodirs.emplace_back("Macro");
    boost::filesystem::path macro = findPath(dataHome, customData, macrodirs, true);
    mConfig["UserMacroPath"] = Base::FileInfo::pathToString(macro) + PATHSEP;

    // A renamed program's first start: its users' files are under FreeCAD's
    // name. Not into a folder the user chose.
    if (customHome.isEmpty() && customData.isEmpty()) {
        migrateUserFiles(mConfig, configHome, dataHome, keepDeprecatedPaths);
    }
}

#if defined (FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_BSD)
#include <cstdio>
#include <cstdlib>
#include <sys/param.h>

std::string Application::FindHomePath(const char* sCall)
{
    // We have three ways to start this application either use one of the two executables or
    // import the FreeCAD.so module from a running Python session. In the latter case the
    // Python interpreter is already initialized.
    std::string absPath;
    std::string homePath;
    if (Py_IsInitialized()) {
        // Note: realpath is known to cause a buffer overflow because it
        // expands the given path to an absolute path of unknown length.
        // Even setting PATH_MAX does not necessarily solve the problem
        // for sure but the risk of overflow is rather small.
        char resolved[PATH_MAX];
        char* path = realpath(sCall, resolved);
        if (path)
            absPath = path;
    }
    else {
        // Find the path of the executable. Theoretically, there could occur a
        // race condition when using readlink, but we only use this method to
        // get the absolute path of the executable to compute the actual home
        // path. In the worst case we simply get q wrong path and FreeCAD is not
        // able to load its modules.
        char resolved[PATH_MAX];
#if defined(FC_OS_BSD)
        int mib[4];
        mib[0] = CTL_KERN;
        mib[1] = KERN_PROC;
        mib[2] = KERN_PROC_PATHNAME;
        mib[3] = -1;
        size_t cb = sizeof(resolved);
        sysctl(mib, 4, resolved, &cb, NULL, 0);
        int nchars = strlen(resolved);
#else
        int nchars = readlink("/proc/self/exe", resolved, PATH_MAX);
#endif
        if (nchars < 0 || nchars >= PATH_MAX)
            THROWM(Base::FileSystemError, "Cannot determine the absolute path of the executable")
        resolved[nchars] = '\0'; // enforce null termination
        absPath = resolved;
    }

    // should be an absolute path now
    std::string::size_type pos = absPath.find_last_of("/");
    homePath.assign(absPath,0,pos);
    pos = homePath.find_last_of("/");
    homePath.assign(homePath,0,pos+1);

    return homePath;
}

#elif defined(FC_OS_MACOSX)
#include <mach-o/dyld.h>
#include <string>
#include <cstdlib>
#include <sys/param.h>

std::string Application::FindHomePath(const char* call)
{
    // If Python is initialized at this point, then we're being run from
    // MainPy.cpp, which hopefully rewrote argv[0] to point at the
    // FreeCAD shared library.
    if (!Py_IsInitialized()) {
        uint32_t sz = 0;
        char *buf;

        _NSGetExecutablePath(NULL, &sz); //function only returns "sz" if first arg is to small to hold value
        buf = new char[++sz];

        if (_NSGetExecutablePath(buf, &sz) == 0) {
            char resolved[PATH_MAX];
            char* path = realpath(buf, resolved);
            delete [] buf;

            if (path) {
                std::string Call(resolved), TempHomePath;
                std::string::size_type pos = Call.find_last_of(PATHSEP);
                TempHomePath.assign(Call,0,pos);
                pos = TempHomePath.find_last_of(PATHSEP);
                TempHomePath.assign(TempHomePath,0,pos+1);
                return TempHomePath;
            }
        } else {
            delete [] buf;
        }
    }

    return call;
}

#elif defined (FC_OS_WIN32)
std::string Application::FindHomePath(const char* sCall)
{
    // We have several ways to start this application:
    // * use one of the two executables
    // * import the FreeCAD.pyd module from a running Python session. In this case the
    //   Python interpreter is already initialized.
    // * use a custom dll that links FreeCAD core dlls and that is loaded by its host application
    //   In this case the calling name should be set to FreeCADBase.dll or FreeCADApp.dll in order
    //   to locate the correct home directory
    wchar_t szFileName [MAX_PATH];
    QString dll(QString::fromUtf8(sCall));
    if (Py_IsInitialized() || dll.endsWith(QStringLiteral(".dll"))) {
        GetModuleFileNameW(GetModuleHandleA(sCall),szFileName, MAX_PATH-1);
    }
    else {
        GetModuleFileNameW(0, szFileName, MAX_PATH-1);
    }

    std::wstring Call(szFileName), homePath;
    std::wstring::size_type pos = Call.find_last_of(PATHSEP);
    homePath.assign(Call,0,pos);
    pos = homePath.find_last_of(PATHSEP);
    homePath.assign(homePath,0,pos+1);

    // switch to posix style
    for (std::wstring::iterator it = homePath.begin(); it != homePath.end(); ++it) {
        if (*it == '\\')
            *it = '/';
    }

    // fixes #0001638 to avoid to load DLLs from Windows' system directories before FreeCAD's bin folder
    std::wstring binPath = homePath;
    binPath += L"bin";
    SetDllDirectoryW(binPath.c_str());

    // https://stackoverflow.com/questions/5625884/conversion-of-stdwstring-to-qstring-throws-linker-error
#ifdef _MSC_VER
    QString str = QString::fromUtf16(reinterpret_cast<const ushort *>(homePath.c_str()));
#else
    QString str = QString::fromStdWString(homePath);
#endif
    // convert to utf-8
    return str.toUtf8().data();
}

#else
# error "std::string Application::FindHomePath(const char*) not implemented"
#endif
