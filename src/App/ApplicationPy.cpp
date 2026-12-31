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

#include <memory>
#include <vector>
#include "SaveTrigger.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <map>
#include <sstream>

#include <Base/Console.h>
#include <Base/PyText.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Interpreter.h>
#include <Base/Parameter.h>
#include <Base/PyWrapParseTupleAndKeywords.h>
#include <Base/Reader.h>
#include <Base/Sequencer.h>
#include <Base/StringUtils.h>
#include <Base/Writer.h>

#include "Application.h"
#include "DocumentPy.h"
#include "DocumentObserverPython.h"
#include "DocumentObjectPy.h"
#include "WriteScope.h"
#include "ParamRegistry.h"
#include "Property.h"
#include "TransactionLog.h"
#include "TransactionMeasure.h"
#include "WorkerPool.h"
#include "WorkerRecompute.h"
#include "LocalSockets.h"
#include "ServiceWorkers.h"
#include "ExpressionSecurityRuntime.h"
#include "FileHistory.h"
#include "LibraryPaths.h"
#include "TransactionStore.h"


//using Base::GetConsole;
using namespace Base;
using namespace App;


//**************************************************************************
// Python stuff

static PyObject *getProgressPy(PyObject *self, PyObject *args);
static PyObject *registerParamPy(PyObject *self, PyObject *args, PyObject *kwd);
static PyObject *listParamsPy(PyObject *self, PyObject *args);
static PyObject *searchObjectsPy(PyObject *self, PyObject *args, PyObject *kwd);
static PyObject *listErrorsPy(PyObject *self, PyObject *args, PyObject *kwd);
static PyObject *getLibraryPathsPy(PyObject *self, PyObject *args);
static PyObject *setLibraryPathPy(PyObject *self, PyObject *args);
static PyObject *removeLibraryPathPy(PyObject *self, PyObject *args);
static PyObject *resolveLibraryPathPy(PyObject *self, PyObject *args);
static PyObject *applyLibraryPathsPy(PyObject *self, PyObject *args);

// Fork-only wrappers, file-local so that Application.h keeps upstream's list.
static PyObject *sCloseReleasedVersions(PyObject *self, PyObject *args);
static PyObject *sDumpSWIG(PyObject *self, PyObject *args);
static PyObject *sMarkTransactionMeasure(PyObject *self, PyObject *args);
static PyObject *sTransactionStoreCommits(PyObject *self, PyObject *args);
static PyObject *sTransactionStoreGraphWalks(PyObject *self, PyObject *args);
static PyObject *sTransactionLogTestSeam(PyObject *self, PyObject *args, PyObject *kwd);
static PyObject *sTransactionLogFlushLiveLogs(PyObject *self, PyObject *args);
static PyObject *sOpenFileVersion(PyObject *self, PyObject *args);
static PyObject *sPopSaveTrigger(PyObject *self, PyObject *args);
static PyObject *sPushSaveTrigger(PyObject *self, PyObject *args);
static PyObject *sRecoverDocument(PyObject *self, PyObject *args);
static PyObject *sSilenceSequencer(PyObject *self, PyObject *args);
static PyObject *sStartTransactionMeasure(PyObject *self, PyObject *args);
static PyObject *sStopTransactionMeasure(PyObject *self, PyObject *args);

// Application methods structure
namespace {
PyObject* workerPoolPy(PyObject* self, PyObject* args);
PyObject* serveWorkerPy(PyObject* self, PyObject* args);
PyObject* setForAnExportPy(PyObject* self, PyObject* args);
PyObject* writeFittedPy(PyObject* self, PyObject* args);
PyObject* serveServicePy(PyObject* self, PyObject* args);
PyObject* socketDirectoryPy(PyObject* self, PyObject* args);
PyObject* workerFakedPy(PyObject* self, PyObject* args);
PyObject* workerViewWritePy(PyObject* self, PyObject* args);
PyObject* propertyValuePy(PyObject* self, PyObject* args);
PyObject* propertyXmlPy(PyObject* self, PyObject* args);
PyObject* isDocumentFilePy(PyObject* self, PyObject* args);
PyObject* documentFilePatternPy(PyObject* self, PyObject* args);
}

namespace App
{
long readersMarkedAcrossFiles();  // DocumentObject.cpp
}

namespace App
{
void seenAcrossFilesCounts(long& states, long& records, long& objects, long& made);  // Document.cpp
}

static PyObject* sSeenAcrossFiles(PyObject* /*self*/, PyObject* args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;
    long states = 0, records = 0, objects = 0, made = 0;
    App::seenAcrossFilesCounts(states, records, objects, made);
    Py::Dict res;
    res.setItem("states", Py::Long(states));
    res.setItem("records", Py::Long(records));
    res.setItem("objects", Py::Long(objects));
    res.setItem("made", Py::Long(made));
    return Py::new_reference_to(res);
}

static PyObject* sReadersMarkedAcrossFiles(PyObject* /*self*/, PyObject* args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;
    return Py::new_reference_to(Py::Long(App::readersMarkedAcrossFiles()));
}

PyMethodDef Application::Methods[] = {
    {"ParamGet",       (PyCFunction) Application::sGetParam, METH_VARARGS,
     "Get parameters by path"},
    {"saveParameter",  (PyCFunction) Application::sSaveParameter, METH_VARARGS,
     "saveParameter(config='User parameter') -> None\n"
     "Save parameter set to file. The default set is 'User parameter'"},
    {"Version",        (PyCFunction) Application::sGetVersion, METH_VARARGS,
     "Print the version to the output."},
    {"ConfigGet",      (PyCFunction) Application::sGetConfig, METH_VARARGS,
     "ConfigGet(string) -- Get the value for the given key."},
    {"ConfigSet",      (PyCFunction) Application::sSetConfig, METH_VARARGS,
     "ConfigSet(string, string) -- Set the given key to the given value."},
    {"ConfigDump",     (PyCFunction) Application::sDumpConfig, METH_VARARGS,
     "Dump the configuration to the output."},
    {"addImportType",  (PyCFunction) Application::sAddImportType, METH_VARARGS,
     "Register filetype for import"},
    {"changeImportModule",  (PyCFunction) Application::sChangeImportModule, METH_VARARGS,
     "Change the import module name of a registered filetype"},
    {"getImportType",  (PyCFunction) Application::sGetImportType, METH_VARARGS,
     "Get the name of the module that can import the filetype"},
    {"addExportType",  (PyCFunction) Application::sAddExportType, METH_VARARGS,
     "Register filetype for export"},
    {"addTranslatableExportType",  (PyCFunction) Application::sAddTranslatableExportType, METH_VARARGS,
     "Register filetype for export from a description and a list of extensions"},
    {"changeExportModule",  (PyCFunction) Application::sChangeExportModule, METH_VARARGS,
     "Change the export module name of a registered filetype"},
    {"getExportType",  (PyCFunction) Application::sGetExportType, METH_VARARGS,
     "Get the name of the module that can export the filetype"},
    {"getResourceDir", (PyCFunction) Application::sGetResourcePath, METH_VARARGS,
     "Get the root directory of all resources"},
    {"getLibraryDir", (PyCFunction) Application::sGetLibraryPath, METH_VARARGS,
     "Get the directory of all extension modules"},
    {"getTempPath", (PyCFunction) Application::sGetTempPath, METH_VARARGS,
     "Get the root directory of cached files"},
    {"getUserCachePath", (PyCFunction) Application::sGetUserCachePath, METH_VARARGS,
     "Get the root path of cached files"},
    {"getUserConfigDir", (PyCFunction) Application::sGetUserConfigPath, METH_VARARGS,
     "Get the root path of user config files"},
    {"getUserAppDataDir", (PyCFunction) Application::sGetUserAppDataPath, METH_VARARGS,
     "Get the root directory of application data"},
    {"getUserMacroDir", (PyCFunction) Application::sGetUserMacroPath, METH_VARARGS,
     "getUserMacroDir(bool=False) -> string"
     "Get the directory of the user's macro directory\n"
     "If parameter is False (the default) it returns the standard path in the"
     "user's home directory, otherwise it returns the user-defined path."},
    {"getHelpDir", (PyCFunction) Application::sGetHelpPath, METH_VARARGS,
     "Get the directory of the documentation"},
    {"getHomePath",    (PyCFunction) Application::sGetHomePath, METH_VARARGS,
     "Get the home path, i.e. the parent directory of the executable"},
    {"ensureCoreApplication", (PyCFunction) Application::sEnsureCoreApplication, METH_VARARGS,
     "ensureCoreApplication() -> bool\n\n"
     "A Qt application for this process, which the workers and the helpers need: the\n"
     "GUI's, or one made here -- only on the main thread. A console script whose\n"
     "first worker or helper use is on a thread of its own calls this on the main\n"
     "thread first. False on another thread with none yet."},

    {"loadFile",       (PyCFunction) Application::sLoadFile, METH_VARARGS,
     "loadFile(string=filename,[string=module]) -> None\n\n"
     "Loads an arbitrary file by delegating to the given Python module:\n"
     "* If no module is given it will be determined by the file extension.\n"
     "* If more than one module can load a file the first one will be taken.\n"
     "* If no module exists to load the file an exception will be raised."},
    {"open",   reinterpret_cast<PyCFunction>(reinterpret_cast<void (*) ()>( Application::sOpenDocument )), METH_VARARGS|METH_KEYWORDS,
     "See openDocument(string)"},
    {"recoverDocument", (PyCFunction) sRecoverDocument, METH_VARARGS,
     "recoverDocument(transientDir) -> object\n"
     "Recover the document of a crashed session from the transaction log left\n"
     "in its transient directory (docs/TransactionLogJournal.md sec 25): a new\n"
     "document, its newest version with the log's tail replayed over it, that\n"
     "takes the log over. The directory is removed once it is done."},
    {"openFileVersion", (PyCFunction) sOpenFileVersion, METH_VARARGS,
     "openFileVersion(path, num, createView=True) -> Document\n"
     "Open version `num` of the file at `path` as a document of its own\n"
     "(docs/TransactionLogJournal.md sec 27.7, 27.13), whether or not the file is\n"
     "open: its history is read straight out of the archive when it is not.\n"
     "A version open already is returned. Raises when the file has no such\n"
     "version, or no history."},
    {"openDocument",   reinterpret_cast<PyCFunction>(reinterpret_cast<void (*) ()>( Application::sOpenDocument )), METH_VARARGS|METH_KEYWORDS,
     "openDocument(filepath,hidden=False) -> object\n"
     "Create a document and load the project file into the document.\n\n"
     "filepath: file path to an existing file. If the file doesn't exist\n"
     "          or the file cannot be loaded an I/O exception is thrown.\n"
     "          In this case the document is kept alive.\n"
     "hidden: whether to hide document 3D view. A macro that goes through many\n"
     "        files opens them hidden: a window that is shown is freed only when\n"
     "        the macro has ended, and some hundreds of them use up what Windows\n"
     "        gives a program."},
//  {"saveDocument",   (PyCFunction) Application::sSaveDocument, METH_VARARGS,
//   "saveDocument(string) -- Save the document to a file."},
//  {"saveDocumentAs", (PyCFunction) Application::sSaveDocumentAs, METH_VARARGS},
    {"pushSaveTrigger", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*) ()>( sPushSaveTrigger )), METH_VARARGS,
     "pushSaveTrigger(name) -- Name who asks for the saves run on this thread, until\n"
     "popSaveTrigger(): a host running code for a client names the client, as the\n"
     "MCP console does (docs/HandsOnQueue.md entry 167)."},
    {"popSaveTrigger", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*) ()>( sPopSaveTrigger )), METH_VARARGS,
     "popSaveTrigger() -- Close the scope pushSaveTrigger() opened."},
    {"newDocument",    reinterpret_cast<PyCFunction>(reinterpret_cast<void (*) ()>( Application::sNewDocument )), METH_VARARGS|METH_KEYWORDS,
     "newDocument(name, label=None, hidden=False, temp=False, clear=True) -> object\n"
     "Create a new document with a given name.\n\n"
     "name: unique document name which is checked automatically.\n"
     "label: optional user changeable label for the document.\n"
     "hidden: whether to hide document 3D view.\n"
     "temp: mark the document as temporary so that it will not be saved. There is\n"
     "      one temporary document of a name: asked for again, it is returned.\n"
     "clear: for a temporary document, whether it comes emptied as clearDocument()\n"
     "       leaves it: nothing in it, its object and string ids starting over, so\n"
     "       what is put into it is numbered the same every time. With False the\n"
     "       one there is returned as it is, and a new one starts its ids at random\n"
     "       as any document does."},
    {"closeDocument",  (PyCFunction) Application::sCloseDocument, METH_VARARGS,
     "closeDocument(string) -> None\n\n"
     "Close the document with a given name."},
    {"closeReleasedVersions", (PyCFunction) sCloseReleasedVersions, METH_VARARGS,
     "closeReleasedVersions() -> int\n\n"
     "Close the pinned versions no link pins any more, now, when the ClosePinnedVersion\n"
     "preference says close. Also done when an operation that released one ends\n"
     "(docs/TransactionLogJournal.md sec 27.38). Returns how many were closed."},
    {"activeDocument", (PyCFunction) Application::sActiveDocument, METH_VARARGS,
     "activeDocument() -> object or None\n\n"
     "Return the active document or None if there is no one."},
    {"setActiveDocument", (PyCFunction) Application::sSetActiveDocument, METH_VARARGS,
     "setActiveDocement(string) -> None\n\n"
     "Set the active document by its name."},
    {"workerPool",     (PyCFunction) workerPoolPy, METH_VARARGS,
     "workerPool(doc) -> the worker processes of the document (docs/WorkerProcess.md)\n"
     "start(), submit(kind, inputs, module, tag), claim(id), state(id), result(id),\n"
     "cancel(tag), stop(reason), poll(ms), wait(seconds), info(). See freecad.worker."},
    {"_writeFitted",   (PyCFunction) writeFittedPy, METH_VARARGS,
     "_writeFitted(obj, name, value): obj.name = value as a view fitting it to the model writes\n"
     "it (WriteCause::ViewFit): for tests of what such a write reaches"},
    {"_serveWorker",   (PyCFunction) serveWorkerPy, METH_VARARGS,
     "_serveWorker() -> exit code: a worker's loop, run by freecad.worker.serve()"},
    {"_setForAnExport", (PyCFunction) setForAnExportPy, METH_VARARGS,
     "_setForAnExport(on): in a worker, whether it makes an export, whose meshes\n"
     "its own helpers make (App::ServiceWorkers::setForAnExport())"},
    {"_serveService",  (PyCFunction) serveServicePy, METH_VARARGS,
     "_serveService() -> exit code: a service helper's loop (App::ServiceWorkers)"},
    {"_socketDirectory", (PyCFunction) socketDirectoryPy, METH_VARARGS,
     "_socketDirectory() -> (folder, why): where the worker pool, its standing worker and\n"
     "the service helpers make their sockets (App::LocalSockets); folder empty, with why,\n"
     "when none could be had, and always on Windows (docs/WorkerProcess.md sec 89)"},
    {"_workerFaked",   (PyCFunction) workerFakedPy, METH_VARARGS,
     "_workerFaked(what): in a worker, the object being executed used `what`, which\n"
     "the worker only stands in for (freecad.worker_gui): made by the asking process"},
    {"_workerViewWrite", (PyCFunction) workerViewWritePy, METH_VARARGS,
     "_workerViewWrite(json): in a worker, what the object being executed did to its\n"
     "view, to be done again to its view provider where the result is put in"},
    {"_propertyValue", (PyCFunction) propertyValuePy, METH_VARARGS,
     "_propertyValue(type, xml) -> value: a saved property's value, its <Property>\n"
     "element read by a property of its type (a view provider's, in a worker)"},
    {"_propertyXml", (PyCFunction) propertyXmlPy, METH_VARARGS,
     "_propertyXml(type, value) -> str: the <Property> element a property of that\n"
     "type saves holding value"},
    {"isDocumentFile", (PyCFunction) isDocumentFilePy, METH_VARARGS,
     "isDocumentFile(path) -> bool\n\n"
     "Whether path names a FreeCAD document file by its extension:\n"
     ".FCStd, or .TStd, this build's own format. Any case."},
    {"documentFilePattern", (PyCFunction) documentFilePatternPy, METH_VARARGS,
     "documentFilePattern() -> str\n\n"
     "The file name pattern of a FreeCAD document for a file dialog's\n"
     "filter, the extension a new document is saved with first:\n"
     "'*.TStd *.FCStd'."},
    {"getDocument",    (PyCFunction) Application::sGetDocument, METH_VARARGS,
     "getDocument(string) -> object\n\n"
     "Get a document by its name or raise an exception\n"
     "if there is no document with the given name."},
    {"listDocuments",  (PyCFunction) Application::sListDocuments, METH_VARARGS,
     "listDocuments(sort=False) -> list\n\n"
     "Return a list of names of all documents, optionally sort in dependency order."},
    {"addDocumentObserver",  (PyCFunction) Application::sAddDocObserver, METH_VARARGS,
     "addDocumentObserver() -> None\n\n"
     "Add an observer to get notified about changes on documents."},
    {"removeDocumentObserver",  (PyCFunction) Application::sRemoveDocObserver, METH_VARARGS,
     "removeDocumentObserver() -> None\n\n"
     "Remove an added document observer."},
    {"setLogLevel",          (PyCFunction) Application::sSetLogLevel, METH_VARARGS,
     "setLogLevel(tag, level) -- Set the log level for a string tag.\n"
     "'level' can either be string 'Log', 'Msg', 'Wrn', 'Error', or an integer value"},
    {"getLogLevel",          (PyCFunction) Application::sGetLogLevel, METH_VARARGS,
     "getLogLevel(tag) -- Get the log level of a string tag"},
    {"checkLinkDepth",       (PyCFunction) Application::sCheckLinkDepth, METH_VARARGS,
     "checkLinkDepth(depth) -- check link recursion depth"},
    {"getLinksTo",       (PyCFunction) Application::sGetLinksTo, METH_VARARGS,
     "getLinksTo(obj,options=0,maxCount=0) -- return the objects linked to 'obj'\n\n"
     "options: 1: recursive, 2: check link array. Options can combine.\n"
     "maxCount: to limit the number of links returned\n"},
    {"getDependentObjects", (PyCFunction) Application::sGetDependentObjects, METH_VARARGS,
     "getDependentObjects(obj|[obj,...], options=0)\n"
     "Return a list of dependent objects including the given objects.\n\n"
     "options: can have the following bit flags,\n"
     "         1: to sort the list in topological order.\n"
     "         2: to exclude dependency of Link type object."},
    {"setActiveTransaction", (PyCFunction) Application::sSetActiveTransaction, METH_VARARGS,
     "setActiveTransaction(name, persist=False) -- setup active transaction with the given name\n\n"
     "name: the transaction name\n"
     "persist(False): by default, if the calling code is inside any invocation of a command, it\n"
     "                will be auto closed once all commands within the current stack exists. To\n"
     "                disable auto closing, set persist=True\n"
     "Returns the transaction ID for the active transaction. An application-wide\n"
     "active transaction causes any document changes to open a transaction with\n"
     "the given name and ID."},
    {"getActiveTransaction", (PyCFunction) Application::sGetActiveTransaction, METH_VARARGS,
     "getActiveTransaction(doc=None) -> (name,id) return the current active transaction name and ID\n\n"
     "With a document: the one a change to it goes in -- its own while it is\n"
     "bound (bindActiveTransaction), else the active document's bound one,\n"
     "else the application's"},
    {"markStepDiscrete", (PyCFunction) Application::sMarkStepDiscrete, METH_VARARGS,
     "markStepDiscrete(id=0) -- keep the step id (0: the active one) an undo step of its own\n\n"
     "For a command whose one gesture makes one thing the user will want to take\n"
     "back alone: the transaction log does not fold it into the step before, as it\n"
     "folds a run of writes of one property within a few seconds, nor a later one\n"
     "into it. Not for a drag, a spin box, a typed value or a script's loop."},
    {"bindActiveTransaction", (PyCFunction) Application::sBindActiveTransaction, METH_VARARGS,
     "bindActiveTransaction(doc) -- the active transaction becomes doc's own while doc is in edit\n\n"
     "A step set while doc is the active document is doc's, and a new active\n"
     "transaction set anywhere else commits no transaction of doc's"},
    {"unbindActiveTransaction", (PyCFunction) Application::sUnbindActiveTransaction, METH_VARARGS,
     "unbindActiveTransaction(doc, abort=False) -- end doc's own active transaction, committing it"},
    {"isActiveTransactionBound", (PyCFunction) Application::sIsActiveTransactionBound, METH_VARARGS,
     "isActiveTransactionBound(doc) -> bool -- whether doc has its own active transaction"},
    {"closeActiveTransaction", (PyCFunction) Application::sCloseActiveTransaction, METH_VARARGS,
     "closeActiveTransaction(abort=False) -- commit or abort current active transaction"},
    {"startTransactionMeasure", (PyCFunction) sStartTransactionMeasure, METH_VARARGS,
     "startTransactionMeasure(csvPath) -- measure what each transaction commit would log\n\n"
     "Phase 0 of docs/TransactionLogJournal.md: every commit serialises the values it would\n"
     "write and appends bytes, hashes, compressed sizes and timings to the CSV."},
    {"stopTransactionMeasure", (PyCFunction) sStopTransactionMeasure, METH_VARARGS,
     "stopTransactionMeasure() -- stop measuring transaction commits"},
    {"markTransactionMeasure", (PyCFunction) sMarkTransactionMeasure, METH_VARARGS,
     "markTransactionMeasure(label) -- write a marker row into the measurement CSV"},
    {"transactionStoreCommits", (PyCFunction) sTransactionStoreCommits, METH_VARARGS,
     "transactionStoreCommits(reset=False) -> int -- SQL transactions committed\n\n"
     "Every transaction the transaction logs' SQLite stores of this process have\n"
     "committed, explicit or a single statement's own; reset sets the count to zero\n"
     "after reading it. For tests: what a write costs in commits, whatever the disk."},
    {"transactionStoreGraphWalks", (PyCFunction) sTransactionStoreGraphWalks, METH_VARARGS,
     "transactionStoreGraphWalks(reset=False) -> int -- reads of all a log holds\n\n"
     "The times the transaction logs' SQLite stores of this process have read the\n"
     "whole graph of what they hold, to free what nothing holds any more; reset\n"
     "sets the count to zero after reading it. For tests: such a read grows with\n"
     "the log, so how often one is made is what an eviction costs, whatever the disk."},
    {"transactionLogTestSeam", (PyCFunction)(void (*)(void)) sTransactionLogTestSeam,
     METH_VARARGS | METH_KEYWORDS,
     "transactionLogTestSeam(failCaptures=None, failObject=None, failProperty=None,\n"
     "                       throwJobs=0, hold=None, sticky=False, skipCaptures=0,\n"
     "                       reset=False) -> dict\n\n"
     "Test seams of the transaction logs' workers; they do nothing unless armed.\n"
     "failCaptures=n: the next n values a worker writes fail as a Save that threw\n"
     "does, after skipCaptures of them went through. throwJobs=n: the next n value\n"
     "jobs throw before they write anything, as a store or disk error does. Both only\n"
     "for failObject's failProperty when given. Arming with failCaptures (0 disarms)\n"
     "clears the lists. hold=True: no worker runs a job until hold=False; a flush that\n"
     "would wait for a held worker releases it and is counted (flushesWhileHeld; reset\n"
     "zeroes it), unless sticky=True. Returns held, sticky, flushesWhileHeld,\n"
     "failCapturesLeft, skipCapturesLeft, throwJobsLeft, failKey, and the captured and\n"
     "failed values by name."},
    {"transactionLogFlushLiveLogs", (PyCFunction) sTransactionLogFlushLiveLogs, METH_VARARGS,
     "transactionLogFlushLiveLogs(seconds=60) -> int\n\n"
     "Write what every live transaction log's worker still has queued, waiting at\n"
     "most `seconds` in all -- what a process ending with documents open does first.\n"
     "Returns the jobs not written by then (0 when all were)."},
    {"_readersMarkedAcrossFiles", (PyCFunction) sReadersMarkedAcrossFiles, METH_VARARGS,
     "_readersMarkedAcrossFiles() -> int\n\n"
     "For testing: how many readers in other files were marked to wait for a\n"
     "recompute, because a value of what they read was written, since the\n"
     "program started."},
    {"_seenAcrossFiles", (PyCFunction) sSeenAcrossFiles, METH_VARARGS,
     "_seenAcrossFiles() -> dict\n\n"
     "For the tests: what is kept of what a document read of other files, by its\n"
     "states (an undo puts a reader back clean only if what it reads there is as\n"
     "it was then): 'states' kept for, the 'records' they share, the 'objects'\n"
     "of other files in those, and the records 'made' since the program started."},
    {"isRestoring", (PyCFunction) Application::sIsRestoring, METH_VARARGS,
     "isRestoring() -> Bool -- Test if the application is opening some document"},
    {"dumpSWIG", (PyCFunction) sDumpSWIG, METH_VARARGS,
     "dumpSWIG() -- Dump SWIG internal types"},
    {"checkAbort", (PyCFunction) Application::sCheckAbort, METH_VARARGS,
     "checkAbort() -- check for user abort in length operation.\n\n"
     "This only works if there is an active sequencer (or ProgressIndicator in Python).\n"
     "There is an active sequencer during document restore and recomputation. User may\n"
     "abort the operation by pressing the ESC key. Once detected, this function will\n"
     "trigger a RuntimeError exception."},
    {"silenceSequencer", (PyCFunction) sSilenceSequencer, METH_VARARGS,
     "silenceSequencer(enable = True : Bool) -- suppress progress sequencer output"},
    {"getProgress", (PyCFunction) getProgressPy, METH_VARARGS,
     "getProgress(maxLevels=5) -> dict\n\n"
     "Snapshot of every running progress sequence, on every thread\n"
     "(Base::SequencerManager::snapshot). Keys:\n"
     "  sequences -- list of dicts with text, progress, total (0 means unknown),\n"
     "               depth (0 is a root), mainThread and blocking; each root is\n"
     "               followed by its nested sequences, at most maxLevels deep\n"
     "  progress, total -- the consolidated numbers the progress bar shows\n"
     "               (total 0 means indeterminate)\n"
     "  roots   -- number of root sequences running in parallel\n"
     "  lead    -- index into sequences of the root the bar names, or None\n"
     "An empty 'sequences' list means nothing is running."},
    {"registerParam", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*) ()>( registerParamPy )), METH_VARARGS|METH_KEYWORDS,
     "registerParam(path, entry, type, default, title='', doc='', name='',\n"
     "              namespace='', context='', proxy='', onChange=False,\n"
     "              minimum=0.0, maximum=0.0, step=0.0, decimals=0,\n"
     "              transparency=False, items=None, translateItems=True) -> bool\n"
     "Describe a setting to the registry the omni search lists settings from,\n"
     "for a setting that no generated C++ class describes. The modules written\n"
     "in Python do this through a definition file, see freecad.params.\n"
     "  path    -- the group, 'User parameter:BaseApp/Preferences/Mod/Foo'\n"
     "  entry   -- the name the value is stored under\n"
     "  type    -- 'Bool', 'Int', 'UInt', 'Hex' (a packed colour), 'Float'\n"
     "             or 'String'\n"
     "  default -- what a reader takes while nothing is stored: a bool, an\n"
     "             int, a float or a str, by type\n"
     "  title, doc -- the short name and the documentation shown\n"
     "  name, namespace, context -- the name it is listed under (the entry\n"
     "             when empty), the module, and the translation context\n"
     "  proxy   -- the editor: 'ComboBox' with items, 'SpinBox' with\n"
     "             minimum, maximum, step and decimals, 'Color' with\n"
     "             transparency, 'File', 'LinePattern', 'ShortcutEdit'\n"
     "  items   -- of a ComboBox: each a text, or (text, tooltip), or\n"
     "             (text, tooltip, data) when the stored value is the data\n"
     "             string instead of the index\n"
     "Registering changes nothing stored. False when the path and entry are\n"
     "described already: the first description stands."},
    {"listParams", (PyCFunction) listParamsPy, METH_VARARGS,
     "listParams(query='') -> list of dict\n"
     "The settings the registry describes, those of the generated C++ classes\n"
     "of the libraries loaded so far and those registered from Python, in the\n"
     "order they were registered. With a query, those whose path, name, title\n"
     "or documentation contain every word of it, whatever the case."},
    {"searchObjects", (PyCFunction)(void(*)(void)) searchObjectsPy, METH_VARARGS | METH_KEYWORDS,
     "searchObjects(query='', document='') -> list of dict\n"
     "The objects whose name, label or type contain every word of the query,\n"
     "whatever the case, in the order of the document. Of one document, by its\n"
     "name, or of every open one. Nothing is changed by asking.\n"
     "  document, name -- FreeCAD.getDocument(document).getObject(name) is it\n"
     "  label, type    -- its label and its type, 'Part::Box'\n"
     "  error          -- what its last recompute failed with, or ''\n"
     "Document.findObjects() takes regular expressions and gives the objects."},
    {"listErrors", (PyCFunction)(void(*)(void)) listErrorsPy, METH_VARARGS | METH_KEYWORDS,
     "listErrors(document='') -> list of dict\n"
     "The objects marked with a recompute error, of one document or of every\n"
     "open one: document, name, label and error, the text of the error."},
    {"getLibraryPaths", (PyCFunction) getLibraryPathsPy, METH_VARARGS,
     "getLibraryPaths() -> dict\n"
     "The library paths of the settings: name -> folder. A link to a file\n"
     "under one is saved as the name and the path under it\n"
     "(docs/LibraryPaths.md)."},
    {"setLibraryPath", (PyCFunction) setLibraryPathPy, METH_VARARGS,
     "setLibraryPath(name, folder) -> dict\n"
     "Set a library path of the settings. Returned is what applyLibraryPaths()\n"
     "would change, document name -> the number of links resolved again. With\n"
     "no Gui the open documents are left as they are; the Gui asks whether to\n"
     "apply the change to them."},
    {"removeLibraryPath", (PyCFunction) removeLibraryPathPy, METH_VARARGS,
     "removeLibraryPath(name) -> dict\n"
     "Remove a library path of the settings; returns as setLibraryPath()."},
    {"resolveLibraryPath", (PyCFunction) resolveLibraryPathPy, METH_VARARGS,
     "resolveLibraryPath(path, doc=None) -> str\n"
     "The full path of '%Name%/file', through the document's folder for the\n"
     "name, then the settings'; empty when neither holds the file. A path that\n"
     "is no such token comes back as it is."},
    {"applyLibraryPaths", (PyCFunction) applyLibraryPathsPy, METH_VARARGS,
     "applyLibraryPaths(doc) -> int\n"
     "Take the settings' folders into the document for the names whose links\n"
     "they resolve differently, as one undo step; returns the number of links\n"
     "resolved again."},
   {nullptr, nullptr, 0, nullptr} /* Sentinel */
};


PyObject* Application::sLoadFile(PyObject * /*self*/, PyObject *args)
{
    const char *path;
    const char *doc="";
    const char *mod="";
    if (!PyArg_ParseTuple(args, "s|ss", &path, &doc, &mod))
        return nullptr;
    try {
        Base::FileInfo fi(path);
        if (!fi.exists()) {
            PyErr_Format(PyExc_IOError, "File %s doesn't exist.", path);
            return nullptr;
        }

        std::stringstream str;
        std::string module = mod;
        if (module.empty()) {

            if((fi.isDir() && Base::FileInfo(fi.filePath()+"/Document.xml").exists()) 
                    || fi.fileName() == "Document.xml") 
            {
                if(!fi.isDir()) 
                    fi.setFile(fi.dirPath());
                str << "FreeCAD.openDocument('" << fi.filePath() << "')" << std::endl;
            } else {
                std::string ext = fi.extension();
                std::vector<std::string> modules = GetApplication().getImportModules(ext.c_str());
                if (modules.empty()) {
                    PyErr_Format(PyExc_IOError, "Filetype %s is not supported.", ext.c_str());
                    return nullptr;
                }
                else {
                    module = modules.front();
                }
            }
        }

        if(module.size()) {
            // path could contain characters that need escaping, such as quote signs
            // therefore use its representation in the Python code string
            PyObject *pathObj = PyUnicode_FromString(path);
            PyObject *pathReprObj = PyObject_Repr(pathObj);
            const char *pathRepr = Base::pyUtf8(pathReprObj);

            str << "import " << module << std::endl;
            if (fi.hasExtension("FCStd") || fi.hasExtension("TStd"))
                str << module << ".openDocument(" << pathRepr << ")" << std::endl;
            else
                str << module << ".insert(" << pathRepr << ",'" << doc << "')" << std::endl;

            Py_DECREF(pathObj);
            Py_DECREF(pathReprObj);
        }

        Base::Interpreter().runString(str.str().c_str());
        Py_Return;
    } PY_CATCH
}

static PyObject* sStartTransactionMeasure(PyObject * /*self*/, PyObject *args)
{
    const char *path = nullptr;
    if (!PyArg_ParseTuple(args, "s", &path))
        return nullptr;
    PY_TRY {
        return Py::new_reference_to(Py::Boolean(TransactionMeasure::start(path)));
    } PY_CATCH;
}

static PyObject* sStopTransactionMeasure(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;
    TransactionMeasure::stop();
    Py_Return;
}

static PyObject* sMarkTransactionMeasure(PyObject * /*self*/, PyObject *args)
{
    const char *label = nullptr;
    if (!PyArg_ParseTuple(args, "s", &label))
        return nullptr;
    TransactionMeasure::mark(label);
    Py_Return;
}

static PyObject* sTransactionStoreCommits(PyObject * /*self*/, PyObject *args)
{
    PyObject *reset = Py_False;
    if (!PyArg_ParseTuple(args, "|O!", &PyBool_Type, &reset))
        return nullptr;
    return Py::new_reference_to(
        Py::Long(static_cast<long long>(TransactionStore::sqlCommits(Base::asBoolean(reset)))));
}

static PyObject* sTransactionStoreGraphWalks(PyObject * /*self*/, PyObject *args)
{
    PyObject *reset = Py_False;
    if (!PyArg_ParseTuple(args, "|O!", &PyBool_Type, &reset))
        return nullptr;
    return Py::new_reference_to(
        Py::Long(static_cast<long long>(TransactionStore::graphWalks(Base::asBoolean(reset)))));
}

/// "Doc#Obj.Prop" of the live property whose getID() is `key`, in any open
/// document; the key itself where none is (a value of a removed object).
static std::string seamKeyName(int64_t key)
{
    for (auto* doc : GetApplication().getDocuments()) {
        for (auto* obj : doc->getObjects()) {
            std::vector<Property*> props;
            obj->getPropertyList(props);
            for (auto* prop : props) {
                if (static_cast<int64_t>(prop->getID()) == key)
                    return std::string(doc->getName()) + "#" + obj->getNameInDocument() + "."
                        + prop->getName();
            }
        }
        std::vector<Property*> props;
        doc->getPropertyList(props);
        for (auto* prop : props) {
            if (static_cast<int64_t>(prop->getID()) == key)
                return std::string(doc->getName()) + "." + prop->getName();
        }
    }
    return std::to_string(key);
}

static PyObject* sTransactionLogTestSeam(PyObject * /*self*/, PyObject *args, PyObject *kwd)
{
    static const std::array<const char *, 9> kwlist {"failCaptures", "failObject",
                                                     "failProperty", "throwJobs", "hold",
                                                     "sticky", "skipCaptures", "reset", nullptr};
    int failCaptures = -1;
    PyObject *failObject = Py_None;
    const char *failProperty = nullptr;
    int throwJobs = 0;
    PyObject *hold = Py_None;
    PyObject *sticky = Py_False;
    int skipCaptures = 0;
    PyObject *reset = Py_False;
    if (!Base::Wrapped_ParseTupleAndKeywords(args, kwd, "|iOsiOO!iO!", kwlist, &failCaptures,
                                             &failObject, &failProperty, &throwJobs, &hold,
                                             &PyBool_Type, &sticky, &skipCaptures, &PyBool_Type,
                                             &reset))
        return nullptr;
    try {
        if (hold != Py_None)
            transactionLogSeamHold(PyObject_IsTrue(hold) != 0, Base::asBoolean(sticky));
        if (failCaptures >= 0 || throwJobs > 0) {
            // Aimed at one value: the live property's id, the key its
            // commit's value task carries
            int64_t key = 0;
            if (failObject != Py_None || failProperty) {
                if (!PyObject_TypeCheck(failObject, &DocumentObjectPy::Type) || !failProperty)
                    THROWM(Base::TypeError, "failObject takes a document object, with failProperty")
                auto* obj = static_cast<DocumentObjectPy*>(failObject)->getDocumentObjectPtr();
                Property* prop = obj ? obj->getPropertyByName(failProperty) : nullptr;
                if (!prop)
                    THROWM(Base::ValueError, std::string("no property ") + failProperty)
                key = static_cast<int64_t>(prop->getID());
            }
            transactionLogSeamFailCaptures(std::max(0, failCaptures), key, throwJobs,
                                           skipCaptures);
        }
        const TransactionLogSeam s = transactionLogSeam(Base::asBoolean(reset));
        Py::Dict res;
        res.setItem("held", Py::Boolean(s.held));
        res.setItem("sticky", Py::Boolean(s.sticky));
        res.setItem("flushesWhileHeld", Py::Long(s.flushesWhileHeld));
        res.setItem("failCapturesLeft", Py::Long(s.failCapturesLeft));
        res.setItem("skipCapturesLeft", Py::Long(s.skipCapturesLeft));
        res.setItem("throwJobsLeft", Py::Long(s.throwJobsLeft));
        res.setItem("failKey", Py::String(s.failKey ? seamKeyName(s.failKey) : std::string()));
        Py::List captured;
        for (int64_t k : s.capturedKeys)
            captured.append(Py::String(seamKeyName(k)));
        res.setItem("captured", captured);
        Py::List failed;
        for (int64_t k : s.failedKeys)
            failed.append(Py::String(seamKeyName(k)));
        res.setItem("failed", failed);
        return Py::new_reference_to(res);
    } PY_CATCH;
}

static PyObject* sTransactionLogFlushLiveLogs(PyObject * /*self*/, PyObject *args)
{
    double seconds = TransactionLog::flushAtExitSeconds;
    if (!PyArg_ParseTuple(args, "|d", &seconds))
        return nullptr;
    try {
        return Py::new_reference_to(
            Py::Long(static_cast<long long>(TransactionLog::flushLiveLogs(seconds))));
    } PY_CATCH;
}

PyObject* Application::sIsRestoring(PyObject * /*self*/, PyObject *args) {
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;
    return Py::new_reference_to(Py::Boolean(GetApplication().isRestoring()));
}

PyObject* Application::sOpenDocument(PyObject * /*self*/, PyObject *args, PyObject *kwd)
{
    char* Name;
    PyObject *hidden = Py_False;
    static const std::array<const char *, 3> kwlist {"name", "hidden", nullptr};
    if (!Base::Wrapped_ParseTupleAndKeywords(args, kwd, "et|O!", kwlist,
                "utf-8", &Name, &PyBool_Type, &hidden)) {
        return nullptr;
    }
    std::string EncodedName = std::string(Name);
    PyMem_Free(Name);
    try {
        // return new document
        auto doc = GetApplication().openDocument(EncodedName.c_str(), !PyObject_IsTrue(hidden));
        if (!doc) {
            PyErr_Format(Base::PyExc_FC_GeneralError, "'%s' was closed while it was being opened",
                         EncodedName.c_str());
            return nullptr;
        }
        return doc->getPyObject();
    } PY_CATCH
}

static PyObject* sRecoverDocument(PyObject * /*self*/, PyObject *args)
{
    char* dir;
    if (!PyArg_ParseTuple(args, "et", "utf-8", &dir))
        return nullptr;
    std::string path(dir);
    PyMem_Free(dir);
    PY_TRY {
        return GetApplication().recoverDocument(path.c_str())->getPyObject();
    } PY_CATCH
}

static PyObject* sOpenFileVersion(PyObject * /*self*/, PyObject *args)
{
    char* file;
    long long num;
    PyObject* createView = Py_True;
    if (!PyArg_ParseTuple(args, "etL|O!", "utf-8", &file, &num, &PyBool_Type, &createView))
        return nullptr;
    std::string path(file);
    PyMem_Free(file);
    PY_TRY {
        // Reading a host file, as opening it is (docs/Sandbox.md 7.29).
        ExpressionSecurity::checkHostPath(ExpressionSecurity::Permission::FsRead, path);
        std::string reason;
        auto history = FileHistory::openFile(path, &reason);
        if (!history)
            THROWM(Base::FileException, ("no history in " + path + ": " + reason).c_str());
        return Document::openFileVersion(history, num, Base::asBoolean(createView))->getPyObject();
    } PY_CATCH
}

PyObject* Application::sNewDocument(PyObject * /*self*/, PyObject *args, PyObject *kwd)
{
    char *docName = nullptr;
    char *usrName = nullptr;
    PyObject *hidden = Py_False;
    PyObject *temp = Py_False;
    PyObject *clear = Py_True;
    static const std::array<const char *, 6> kwlist {"name", "label", "hidden", "temp", "clear", nullptr};
    if (!Base::Wrapped_ParseTupleAndKeywords(args, kwd, "|etetO!O!O!", kwlist,
                "utf-8", &docName, "utf-8", &usrName, &PyBool_Type, &hidden, &PyBool_Type, &temp,
                &PyBool_Type, &clear)) {
        return nullptr;
    }

    PY_TRY {
        App::Document* doc = GetApplication().newDocument(docName, usrName, !Base::asBoolean(hidden),
                                                          Base::asBoolean(temp), Base::asBoolean(clear));
        PyMem_Free(docName);
        PyMem_Free(usrName);
        return doc->getPyObject();
    }PY_CATCH;
}

PyObject* Application::sSetActiveDocument(PyObject * /*self*/, PyObject *args)
{
    char *pstr = nullptr;
    if (!PyArg_ParseTuple(args, "s", &pstr))
        return nullptr;

    try {
        GetApplication().setActiveDocument(pstr);
    } PY_CATCH
    Py_Return;
}

static PyObject* sCloseReleasedVersions(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;
    PY_TRY {
        return Py::new_reference_to(Py::Long(GetApplication().closeReleasedVersions()));
    } PY_CATCH;
}

PyObject* Application::sCloseDocument(PyObject * /*self*/, PyObject *args)
{
    char *pstr = nullptr;
    if (!PyArg_ParseTuple(args, "s", &pstr))
        return nullptr;

    try {
        Document* doc = GetApplication().getDocument(pstr);
        if (!doc) {
            PyErr_Format(PyExc_NameError, "Unknown document '%s'", pstr);
            return nullptr;
        }
        if (!doc->isClosable()) {
            PyErr_Format(PyExc_RuntimeError, "The document '%s' is not closable for the moment", pstr);
            return nullptr;
        }

        if (!GetApplication().closeDocument(pstr)) {
            PyErr_Format(PyExc_RuntimeError, "Closing the document '%s' failed", pstr);
            return nullptr;
        }
        Py_Return;
    } PY_CATCH
}

// The scopes Python opened on this thread (pushSaveTrigger), closed in order
// by popSaveTrigger -- a save trigger is a C++ scope object, and Python has
// no such thing to hold across the code it runs.
namespace {
thread_local std::vector<std::unique_ptr<App::SaveTrigger>> _pythonSaveTriggers;
}

static PyObject* sPushSaveTrigger(PyObject * /*self*/, PyObject *args)
{
    const char* name = nullptr;
    if (!PyArg_ParseTuple(args, "s", &name))
        return nullptr;
    _pythonSaveTriggers.emplace_back(new App::SaveTrigger(name));
    Py_Return;
}

static PyObject* sPopSaveTrigger(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;
    if (!_pythonSaveTriggers.empty())
        _pythonSaveTriggers.pop_back();
    Py_Return;
}

PyObject* Application::sSaveDocument(PyObject * /*self*/, PyObject *args)
{
    char *pDoc;
    if (!PyArg_ParseTuple(args, "s", &pDoc))
        return nullptr;

    try{
        Document* doc = GetApplication().getDocument(pDoc);
        if ( doc ) {
            if (!doc->save()) {
                PyErr_Format(Base::PyExc_FC_GeneralError, "Cannot save document '%s'", pDoc);
                return nullptr;
            }
        }
        else {
            PyErr_Format(PyExc_NameError, "Unknown document '%s'", pDoc);
            return nullptr;
        }

        Py_Return;
    } PY_CATCH
}

PyObject* Application::sActiveDocument(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;

    try {
        Document* doc = GetApplication().getActiveDocument();
        if (doc) {
            return doc->getPyObject();
        }
        else {
            Py_INCREF(Py_None);
            return Py_None;
        }
    } PY_CATCH
}

PyObject* Application::sGetDocument(PyObject * /*self*/, PyObject *args)
{
    char *pstr=nullptr;
    if (!PyArg_ParseTuple(args, "s", &pstr))
        return nullptr;

    Document* doc = GetApplication().getDocument(pstr);
    if ( !doc ) {
        PyErr_Format(PyExc_NameError, "Unknown document '%s'", pstr);
        return nullptr;
    }

    return doc->getPyObject();
}

namespace {
PyObject* workerPoolPy(PyObject * /*self*/, PyObject *args)
{
    PyObject* pyDoc = nullptr;
    if (!PyArg_ParseTuple(args, "O!", &DocumentPy::Type, &pyDoc))
        return nullptr;
    PY_TRY {
        return WorkerPool::pyObject(*static_cast<DocumentPy*>(pyDoc)->getDocumentPtr());
    }PY_CATCH;
}

/// Writes `name` of `obj` under WriteCause::ViewFit, as a view provider
/// fitting its object to the model does (ViewProviderDatumPlane::setExtents)
PyObject* writeFittedPy(PyObject * /*self*/, PyObject *args)
{
    PyObject* obj = nullptr;
    const char* name = nullptr;
    PyObject* value = nullptr;
    if (!PyArg_ParseTuple(args, "O!sO", &DocumentObjectPy::Type, &obj, &name, &value))
        return nullptr;
    PY_TRY {
        WriteScope fitted(WriteCause::ViewFit);
        if (PyObject_SetAttrString(obj, name, value) < 0)
            return nullptr;
        Py_Return;
    }PY_CATCH;
}

PyObject* setForAnExportPy(PyObject * /*self*/, PyObject *args)
{
    PyObject* on = nullptr;
    if (!PyArg_ParseTuple(args, "O!", &PyBool_Type, &on))
        return nullptr;
    PY_TRY {
        const bool set = PyObject_IsTrue(on) != 0;
        // Python's lock let go: ending helpers waits for their threads
        Base::PyGILStateRelease release;
        ServiceWorkers::setForAnExport(set);
    }PY_CATCH;
    Py_Return;
}

PyObject* serveWorkerPy(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;
    PY_TRY {
        return Py::new_reference_to(Py::Long(WorkerPool::serve()));
    }PY_CATCH;
}

/// A saved property's type as this process can make it. A view provider's
/// colour and appearance properties are GUI types over App's, which save as
/// App's do: read by those (docs/WorkerProcess.md sec 73)
std::unique_ptr<App::Property> makeSavedProperty(const char* type)
{
    static const std::map<std::string, std::string> gui {
        {"Gui::_PropertyShapeColor", "App::PropertyColor"},
        {"Gui::PropertyShapeColor", "App::PropertyColor"},
        {"PartGui::_PropertyDiffuseColor", "App::PropertyColorList"},
        {"PartGui::PropertyDiffuseColor", "App::PropertyColorList"},
        {"Gui::_PropertyShapeAppearance", "App::PropertyAppearance"},
        {"Gui::PropertyShapeAppearance", "App::PropertyAppearance"},
    };
    std::string name(type ? type : "");
    if (auto it = gui.find(name); it != gui.end()) {
        name = it->second;
    }
    Base::Type t = Base::Type::fromName(name.c_str());
    if (t.isBad() || !t.isDerivedFrom(App::Property::getClassTypeId())) {
        return {};
    }
    return std::unique_ptr<App::Property>(static_cast<App::Property*>(t.createInstance()));
}

PyObject* propertyValuePy(PyObject * /*self*/, PyObject *args)
{
    const char* type = nullptr;
    const char* xml = nullptr;
    if (!PyArg_ParseTuple(args, "ss", &type, &xml))
        return nullptr;
    PY_TRY {
        auto prop = makeSavedProperty(type);
        if (!prop) {
            PyErr_Format(PyExc_ValueError, "no property type %s here", type);
            return nullptr;
        }
        const std::string text(xml);
        if (text.find(" file=\"") != std::string::npos) {
            // Its value is in a file of the archive, which is not here
            PyErr_SetString(PyExc_ValueError, "the value is in a file of its own");
            return nullptr;
        }
        std::istringstream in(text);
        Base::XMLReader reader("property", in);
        reader.readElement("Property");
        prop->Restore(reader);
        return prop->getPyObject();
    }PY_CATCH;
}

// What a FreeCAD document file is, for a module's check of a file name and
// its file dialogs: App::Document's own, never a list of its own (register 473)
PyObject* isDocumentFilePy(PyObject* /*self*/, PyObject* args)
{
    char* path = nullptr;
    if (!PyArg_ParseTuple(args, "et", "utf-8", &path)) {
        return nullptr;
    }
    std::string file(path);
    PyMem_Free(path);
    return Py::new_reference_to(Py::Boolean(Document::isDocumentFile(file)));
}

PyObject* documentFilePatternPy(PyObject* /*self*/, PyObject* args)
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    return Py::new_reference_to(Py::String(Document::documentFilePattern()));
}

PyObject* propertyXmlPy(PyObject * /*self*/, PyObject *args)
{
    const char* type = nullptr;
    PyObject* value = nullptr;
    if (!PyArg_ParseTuple(args, "sO", &type, &value))
        return nullptr;
    PY_TRY {
        auto prop = makeSavedProperty(type);
        if (!prop) {
            PyErr_Format(PyExc_ValueError, "no property type %s here", type);
            return nullptr;
        }
        prop->setPyObject(value);
        Base::StringWriter writer;
        writer.setForceXML(true);
        writer.Stream() << "<Property name=\"value\" type=\"" << type << "\">\n";
        prop->Save(writer);
        writer.Stream() << "</Property>\n";
        return Py::new_reference_to(Py::String(writer.getString()));
    }PY_CATCH;
}

PyObject* workerViewWritePy(PyObject * /*self*/, PyObject *args)
{
    const char* what = nullptr;
    if (!PyArg_ParseTuple(args, "s", &what))
        return nullptr;
    PY_TRY {
        WorkerRecompute::noteViewWrite(what);
        Py_Return;
    }PY_CATCH;
}

PyObject* workerFakedPy(PyObject * /*self*/, PyObject *args)
{
    const char* what = nullptr;
    if (!PyArg_ParseTuple(args, "s", &what))
        return nullptr;
    PY_TRY {
        WorkerRecompute::noteFaked(what);
        Py_Return;
    }PY_CATCH;
}

PyObject* serveServicePy(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;
    PY_TRY {
        return Py::new_reference_to(Py::Long(ServiceWorkers::serve()));
    }PY_CATCH;
}

PyObject* socketDirectoryPy(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;
    PY_TRY {
        std::string why;
        const std::string dir = LocalSockets::directory(&why);
        return Py::new_reference_to(Py::TupleN(Py::String(dir), Py::String(why)));
    }PY_CATCH;
}
}  // namespace

PyObject* Application::sGetParam(PyObject * /*self*/, PyObject *args)
{
    char *pstr=nullptr;
    if (!PyArg_ParseTuple(args, "s", &pstr))
        return nullptr;

    PY_TRY {
        return GetPyObject(GetApplication().GetParameterGroupByPath(pstr));
    }PY_CATCH;
}

PyObject* Application::sSaveParameter(PyObject * /*self*/, PyObject *args)
{
    const char *pstr = "User parameter";
    if (!PyArg_ParseTuple(args, "|s", &pstr))
        return nullptr;

    PY_TRY {
        ParameterManager* param = App::GetApplication().GetParameterSet(pstr);
        if (!param) {
            std::stringstream str;
            str << "No parameter set found with name: " << pstr;
            PyErr_SetString(PyExc_ValueError, str.str().c_str());
            return nullptr;
        }
        else if (!param->HasSerializer()) {
            std::stringstream str;
            str << "Parameter set cannot be serialized: " << pstr;
            PyErr_SetString(PyExc_RuntimeError, str.str().c_str());
            return nullptr;
        }

        param->SaveDocument();
        Py_INCREF(Py_None);
        return Py_None;
    }PY_CATCH;
}


PyObject* Application::sGetConfig(PyObject * /*self*/, PyObject *args)
{
    char *pstr;

    if (!PyArg_ParseTuple(args, "s", &pstr))
        return nullptr;
    const std::map<std::string, std::string>& Map = GetApplication().Config();

    std::map<std::string, std::string>::const_iterator it = Map.find(pstr);
    if (it != Map.end()) {
        return Py_BuildValue("s", it->second.c_str());
    }
    else {
        // do not set an error because this may break existing python code
        return PyUnicode_FromString("");
    }
}

PyObject* Application::sDumpConfig(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;

    PyObject *dict = PyDict_New();
    for (const auto & It : GetApplication()._mConfig) {
        PyDict_SetItemString(dict, It.first.c_str(), PyUnicode_FromString(It.second.c_str()));
    }
    return dict;
}

PyObject* Application::sSetConfig(PyObject * /*self*/, PyObject *args)
{
    char *pstr, *pstr2;

    if (!PyArg_ParseTuple(args, "ss", &pstr, &pstr2))
        return nullptr;

    GetApplication()._mConfig[pstr] = pstr2;

    Py_INCREF(Py_None);
    return Py_None;
}

PyObject* Application::sGetVersion(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;

    Py::List list;
    const std::map<std::string, std::string>& cfg = Application::Config();
    std::map<std::string, std::string>::const_iterator it;

    it = cfg.find("BuildVersionMajor");
    list.append(Py::String(it != cfg.end() ? it->second : ""));

    it = cfg.find("BuildVersionMinor");
    list.append(Py::String(it != cfg.end() ? it->second : ""));

    it = cfg.find("BuildVersionPoint");
    list.append(Py::String(it != cfg.end() ? it->second : ""));

    it = cfg.find("BuildRevision");
    list.append(Py::String(it != cfg.end() ? it->second : ""));

    it = cfg.find("BuildRepositoryURL");
    list.append(Py::String(it != cfg.end() ? it->second : ""));

    it = cfg.find("BuildRevisionDate");
    list.append(Py::String(it != cfg.end() ? it->second : ""));

    it = cfg.find("BuildRevisionBranch");
    if (it != cfg.end())
        list.append(Py::String(it->second));

    it = cfg.find("BuildRevisionHash");
    if (it != cfg.end())
        list.append(Py::String(it->second));

    return Py::new_reference_to(list);
}

PyObject* Application::sAddImportType(PyObject * /*self*/, PyObject *args)
{
    char *psKey,*psMod;

    if (!PyArg_ParseTuple(args, "ss", &psKey,&psMod))
        return nullptr;

    PY_TRY {
        GetApplication().addImportType(psKey,psMod);
        Py_Return;
    } PY_CATCH
}

PyObject* Application::sChangeImportModule(PyObject * /*self*/, PyObject *args)
{
    char *key,*oldMod,*newMod;

    if (!PyArg_ParseTuple(args, "sss", &key,&oldMod,&newMod))
        return nullptr;

    GetApplication().changeImportModule(key,oldMod,newMod);

    Py_Return;
}

PyObject* Application::sGetImportType(PyObject * /*self*/, PyObject *args)
{
    char*       psKey=nullptr;

    if (!PyArg_ParseTuple(args, "|s", &psKey))
        return nullptr;

    if (psKey) {
        Py::List list;
        std::vector<std::string> modules = GetApplication().getImportModules(psKey);
        for (const auto & it : modules) {
            list.append(Py::String(it));
        }

        return Py::new_reference_to(list);
    }
    else {
        Py::Dict dict;
        std::vector<std::string> types = GetApplication().getImportTypes();
        for (const auto & it : types) {
            std::vector<std::string> modules = GetApplication().getImportModules(it.c_str());
            if (modules.empty()) {
                dict.setItem(it.c_str(), Py::None());
            }
            else if (modules.size() == 1) {
                dict.setItem(it.c_str(), Py::String(modules.front()));
            }
            else {
                Py::List list;
                for (const auto & jt : modules) {
                    list.append(Py::String(jt));
                }
                dict.setItem(it.c_str(), list);
            }
        }

        return Py::new_reference_to(dict);
    }
}

PyObject* Application::sAddExportType(PyObject * /*self*/, PyObject *args)
{
    char *psKey,*psMod;

    if (!PyArg_ParseTuple(args, "ss", &psKey,&psMod))
        return nullptr;

    PY_TRY {
        GetApplication().addExportType(psKey,psMod);
        Py_Return;
    } PY_CATCH
}

PyObject* Application::sAddTranslatableExportType(PyObject * /*self*/, PyObject *args)
{
    char *description {};
    PyObject *pyExtensions {};
    char *moduleName {};
    if (!PyArg_ParseTuple(args, "sOs", &description, &pyExtensions, &moduleName))
        return nullptr;

    if (!PyList_Check(pyExtensions)) {
        PyErr_SetString(PyExc_TypeError, "Expected a list of strings as second argument");
        return nullptr;
    }

    std::vector<std::string> extensions;
    Py_ssize_t count = PyList_Size(pyExtensions);
    for (Py_ssize_t i = 0; i < count; ++i) {
        PyObject *item = PyList_GetItem(pyExtensions, i);
        const char *value = PyUnicode_Check(item) ? PyUnicode_AsUTF8(item) : nullptr;
        if (!value) {
            PyErr_SetString(PyExc_TypeError, "Extensions list elements must be strings");
            return nullptr;
        }
        extensions.emplace_back(value);
    }

    PY_TRY {
        GetApplication().addTranslatableExportType(description, extensions, moduleName);
    } PY_CATCH;

    Py_Return;
}

PyObject* Application::sChangeExportModule(PyObject * /*self*/, PyObject *args)
{
    char *key,*oldMod,*newMod;

    if (!PyArg_ParseTuple(args, "sss", &key,&oldMod,&newMod))
        return nullptr;

    GetApplication().changeExportModule(key,oldMod,newMod);

    Py_Return;
}

PyObject* Application::sGetExportType(PyObject * /*self*/, PyObject *args)
{
    char*       psKey=nullptr;

    if (!PyArg_ParseTuple(args, "|s", &psKey))
        return nullptr;

    if (psKey) {
        Py::List list;
        std::vector<std::string> modules = GetApplication().getExportModules(psKey);
        for (const auto & it : modules) {
            list.append(Py::String(it));
        }

        return Py::new_reference_to(list);
    }
    else {
        Py::Dict dict;
        std::vector<std::string> types = GetApplication().getExportTypes();
        for (const auto & it : types) {
            std::vector<std::string> modules = GetApplication().getExportModules(it.c_str());
            if (modules.empty()) {
                dict.setItem(it.c_str(), Py::None());
            }
            else if (modules.size() == 1) {
                dict.setItem(it.c_str(), Py::String(modules.front()));
            }
            else {
                Py::List list;
                for (const auto & jt : modules) {
                    list.append(Py::String(jt));
                }
                dict.setItem(it.c_str(), list);
            }
        }

        return Py::new_reference_to(dict);
    }
}

PyObject* Application::sGetResourcePath(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;

    Py::String datadir(Application::getResourceDir(),"utf-8");
    return Py::new_reference_to(datadir);
}

PyObject* Application::sGetLibraryPath(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;

    Py::String datadir(Application::getLibraryDir(),"utf-8");
    return Py::new_reference_to(datadir);
}

PyObject* Application::sGetTempPath(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;

    Py::String datadir(Application::getTempPath(),"utf-8");
    return Py::new_reference_to(datadir);
}

PyObject* Application::sGetUserCachePath(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;

    Py::String datadir(Application::getUserCachePath(),"utf-8");
    return Py::new_reference_to(datadir);
}

PyObject* Application::sGetUserConfigPath(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;

    Py::String datadir(Application::getUserConfigPath(),"utf-8");
    return Py::new_reference_to(datadir);
}

PyObject* Application::sGetUserAppDataPath(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;

    Py::String user_data_dir(Application::getUserAppDataDir(),"utf-8");
    return Py::new_reference_to(user_data_dir);
}

PyObject* Application::sGetUserMacroPath(PyObject * /*self*/, PyObject *args)
{
    PyObject *actual = Py_False;
    if (!PyArg_ParseTuple(args, "|O!", &PyBool_Type, &actual))
        return nullptr;

    std::string macroDir = Application::getUserMacroDir();
    if (Base::asBoolean(actual)) {
        // The setting is Gui's MacroParams, which App cannot ask. A path
        // that is stored empty is no path, as it is there.
        std::string path = App::GetApplication().
            GetParameterGroupByPath("User parameter:BaseApp/Preferences/Macro")
            ->GetASCII("MacroPath",macroDir.c_str());
        if (!path.empty()) {
            macroDir = path;
        }
    }

    Py::String user_macro_dir(macroDir,"utf-8");
    return Py::new_reference_to(user_macro_dir);
}

PyObject* Application::sGetHelpPath(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;

    Py::String user_macro_dir(Application::getHelpDir(),"utf-8");
    return Py::new_reference_to(user_macro_dir);
}

PyObject* Application::sEnsureCoreApplication(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;
    return Py::new_reference_to(Py::Boolean(Application::ensureCoreApplication()));
}

PyObject* Application::sGetHomePath(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;

    Py::String homedir(Application::getHomePath(),"utf-8");
    return Py::new_reference_to(homedir);
}

PyObject* Application::sListDocuments(PyObject * /*self*/, PyObject *args)
{
    PyObject *sort = Py_False;
    if (!PyArg_ParseTuple(args, "|O!", &PyBool_Type, &sort))
        return nullptr;
    PY_TRY {
        PyObject *pDict = PyDict_New();
        PyObject *pKey;
        Base::PyObjectBase* pValue;

        std::vector<Document*> docs = GetApplication().getDocuments();;
        if(Base::asBoolean(sort)) {
            Py::List res;
            for (auto doc : Document::getDependentDocuments(docs,true))
                res.append(Py::asObject(doc->getPyObject()));
            return Py::new_reference_to(res);
        }

        for (auto doc : docs) {
            pKey   = PyUnicode_FromString(doc->getName());
            // GetPyObject() increments
            pValue = static_cast<Base::PyObjectBase*>(doc->getPyObject());
            PyDict_SetItem(pDict, pKey, pValue);
            // now we can decrement again as PyDict_SetItem also has incremented
            pValue->DecRef();
        }

        return pDict;
    } PY_CATCH;
}

PyObject* Application::sAddDocObserver(PyObject * /*self*/, PyObject *args)
{
    PyObject* o;
    if (!PyArg_ParseTuple(args, "O",&o))
        return nullptr;
    PY_TRY {
        DocumentObserverPython::addObserver(Py::Object(o));
        Py_Return;
    } PY_CATCH;
}

PyObject* Application::sRemoveDocObserver(PyObject * /*self*/, PyObject *args)
{
    PyObject* o;
    if (!PyArg_ParseTuple(args, "O",&o))
        return nullptr;
    PY_TRY {
        DocumentObserverPython::removeObserver(Py::Object(o));
        Py_Return;
    } PY_CATCH;
}

PyObject *Application::sSetLogLevel(PyObject * /*self*/, PyObject *args)
{
    char *tag;
    PyObject *pcObj;
    if (!PyArg_ParseTuple(args, "sO", &tag, &pcObj))
        return nullptr;
    PY_TRY{
        int l;
        auto hParam = GetApplication().GetParameterGroupByPath("User parameter:BaseApp/LogLevels");
        if (pcObj == Py_None) {
            hParam->RemoveInt(tag);
            Py_Return;
        }
        if (PyUnicode_Check(pcObj)) {
            const char *pstr = Base::pyUtf8(pcObj);
            if(strcmp(pstr,"Log") == 0)
                l = FC_LOGLEVEL_LOG;
            else if(strcmp(pstr,"Warning") == 0)
                l = FC_LOGLEVEL_WARN;
            else if(strcmp(pstr,"Message") == 0)
                l = FC_LOGLEVEL_MSG;
            else if(strcmp(pstr,"Error") == 0)
                l = FC_LOGLEVEL_ERR;
            else if(strcmp(pstr,"Trace") == 0)
                l = FC_LOGLEVEL_TRACE;
            else if(strcmp(pstr,"Default") == 0)
                l = FC_LOGLEVEL_DEFAULT;
            else {
                Py_Error(PyExc_ValueError,
                        "Unknown Log Level (use 'Default', 'Error', 'Warning', 'Message', 'Log', 'Trace' or an integer)");
                return nullptr;
            }
        }else
            l = PyLong_AsLong(pcObj);
        hParam->SetInt(tag,l);
        if(strcmp(tag,"Default") == 0) {
#ifndef FC_DEBUG
            if(l>=0) Base::Console().SetDefaultLogLevel(l);
#endif
        }else if(strcmp(tag,"DebugDefault") == 0) {
#ifdef FC_DEBUG
            if(l>=0) Base::Console().SetDefaultLogLevel(l);
#endif
        }else
            *Base::Console().GetLogLevel(tag) = l;
        Py_INCREF(Py_None);
        return Py_None;
    }PY_CATCH;
}

PyObject *Application::sGetLogLevel(PyObject * /*self*/, PyObject *args)
{
    char *tag;
    if (!PyArg_ParseTuple(args, "s", &tag))
        return nullptr;

    PY_TRY{
        int l = -1;
        if(strcmp(tag,"Default")==0) {
#ifdef FC_DEBUG
            l = _pcUserParamMngr->GetGroup("BaseApp/LogLevels")->GetInt(tag,-1);
#endif
        }else if(strcmp(tag,"DebugDefault")==0) {
#ifndef FC_DEBUG
            l = _pcUserParamMngr->GetGroup("BaseApp/LogLevels")->GetInt(tag,-1);
#endif
        }else{
            int *pl = Base::Console().GetLogLevel(tag,false);
            l = pl?*pl:-1;
        }
        // For performance reason, we only output integer value
        return Py_BuildValue("i",Base::Console().LogLevel(l));
    } PY_CATCH;
}

PyObject *Application::sCheckLinkDepth(PyObject * /*self*/, PyObject *args)
{
    short depth = 0;
    if (!PyArg_ParseTuple(args, "h", &depth))
        return nullptr;

    PY_TRY {
        return Py::new_reference_to(Py::Int(GetApplication().checkLinkDepth(depth, MessageOption::Throw)));
    }PY_CATCH;
}

PyObject *Application::sGetLinksTo(PyObject * /*self*/, PyObject *args)
{
    PyObject *pyobj = Py_None;
    int options = 0;
    short count = 0;
    if (!PyArg_ParseTuple(args, "|Oih",&pyobj,&options, &count))
        return nullptr;

    PY_TRY {
        Base::PyTypeCheck(&pyobj, &DocumentObjectPy::Type, "Expect the first argument of type App.DocumentObject or None");
        DocumentObject *obj = nullptr;
        if (pyobj)
            obj = static_cast<DocumentObjectPy*>(pyobj)->getDocumentObjectPtr();

        auto links = GetApplication().getLinksTo(obj,options,count);
        Py::Tuple ret(links.size());
        int i=0;
        for(auto o : links)
            ret.setItem(i++,Py::Object(o->getPyObject(),true));

        return Py::new_reference_to(ret);
    }
    PY_CATCH;
}

PyObject *Application::sGetDependentObjects(PyObject * /*self*/, PyObject *args)
{
    PyObject *obj;
    int options = 0;
    if (!PyArg_ParseTuple(args, "O|i", &obj,&options))
        return nullptr;

    std::vector<App::DocumentObject*> objs;
    if (PySequence_Check(obj)) {
        Py::Sequence seq(obj);
        for (Py_ssize_t i=0;i<seq.size();++i) {
            if(!PyObject_TypeCheck(seq[i].ptr(),&DocumentObjectPy::Type)) {
                PyErr_SetString(PyExc_TypeError, "Expect element in sequence to be of type document object");
                return nullptr;
            }
            objs.push_back(static_cast<DocumentObjectPy*>(seq[i].ptr())->getDocumentObjectPtr());
        }
    }
    else if(!PyObject_TypeCheck(obj,&DocumentObjectPy::Type)) {
        PyErr_SetString(PyExc_TypeError,
            "Expect first argument to be either a document object or sequence of document objects");
        return nullptr;
    }
    else {
        objs.push_back(static_cast<DocumentObjectPy*>(obj)->getDocumentObjectPtr());
    }

    PY_TRY {
        auto ret = App::Document::getDependencyList(objs,options);

        Py::Tuple tuple(ret.size());
        for(size_t i=0;i<ret.size();++i)
            tuple.setItem(i,Py::Object(ret[i]->getPyObject(),true));
        return Py::new_reference_to(tuple);
    } PY_CATCH;
}


PyObject *Application::sSetActiveTransaction(PyObject * /*self*/, PyObject *args)
{
    char *name;
    PyObject *persist = Py_False;
    if (!PyArg_ParseTuple(args, "s|O!", &name, &PyBool_Type, &persist))
        return nullptr;

    PY_TRY {
        Py::Int ret(GetApplication().setActiveTransaction(name, Base::asBoolean(persist)));
        return Py::new_reference_to(ret);
    }PY_CATCH;
}

PyObject *Application::sGetActiveTransaction(PyObject * /*self*/, PyObject *args)
{
    PyObject *pyDoc = Py_None;
    if (!PyArg_ParseTuple(args, "|O", &pyDoc))
        return nullptr;
    Document *doc = nullptr;
    if (pyDoc != Py_None) {
        if (!PyObject_TypeCheck(pyDoc, &DocumentPy::Type)) {
            PyErr_SetString(PyExc_TypeError, "expected a document or None");
            return nullptr;
        }
        doc = static_cast<DocumentPy*>(pyDoc)->getDocumentPtr();
    }

    PY_TRY {
        int id = 0;
        const char *name = GetApplication().getActiveTransaction(&id, doc);
        if(!name || id<=0)
            Py_Return;
        Py::Tuple ret(2);
        ret.setItem(0,Py::String(name));
        ret.setItem(1,Py::Int(id));
        return Py::new_reference_to(ret);
    }PY_CATCH;
}

PyObject *Application::sMarkStepDiscrete(PyObject * /*self*/, PyObject *args)
{
    int id = 0;
    if (!PyArg_ParseTuple(args, "|i", &id))
        return nullptr;
    PY_TRY {
        GetApplication().markStepDiscrete(id);
        Py_Return;
    }PY_CATCH;
}

PyObject *Application::sBindActiveTransaction(PyObject * /*self*/, PyObject *args)
{
    PyObject *pyDoc;
    if (!PyArg_ParseTuple(args, "O!", &DocumentPy::Type, &pyDoc))
        return nullptr;

    PY_TRY {
        GetApplication().bindActiveTransaction(
            static_cast<DocumentPy*>(pyDoc)->getDocumentPtr());
        Py_Return;
    } PY_CATCH;
}

PyObject *Application::sUnbindActiveTransaction(PyObject * /*self*/, PyObject *args)
{
    PyObject *pyDoc;
    PyObject *abort = Py_False;
    if (!PyArg_ParseTuple(args, "O!|O!", &DocumentPy::Type, &pyDoc, &PyBool_Type, &abort))
        return nullptr;

    PY_TRY {
        GetApplication().unbindActiveTransaction(
            static_cast<DocumentPy*>(pyDoc)->getDocumentPtr(), Base::asBoolean(abort));
        Py_Return;
    } PY_CATCH;
}

PyObject *Application::sIsActiveTransactionBound(PyObject * /*self*/, PyObject *args)
{
    PyObject *pyDoc;
    if (!PyArg_ParseTuple(args, "O!", &DocumentPy::Type, &pyDoc))
        return nullptr;

    PY_TRY {
        return Py::new_reference_to(Py::Boolean(GetApplication().isActiveTransactionBound(
            static_cast<DocumentPy*>(pyDoc)->getDocumentPtr())));
    } PY_CATCH;
}

PyObject *Application::sCloseActiveTransaction(PyObject * /*self*/, PyObject *args)
{
    PyObject *abort = Py_False;
    int id = 0;
    if (!PyArg_ParseTuple(args, "|O!i", &PyBool_Type, &abort,&id))
        return nullptr;

    PY_TRY {
        GetApplication().closeActiveTransaction(Base::asBoolean(abort), id);
        Py_Return;
    } PY_CATCH;
}

PyObject *Application::sCheckAbort(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;

    PY_TRY {
        try {
            Base::Sequencer().checkAbort();
        } catch (Base::AbortException &) {
            throw Py::RuntimeError("user abort");
        }
        Py_Return;
    }PY_CATCH
}

static PyObject* sSilenceSequencer(PyObject * /*self*/, PyObject *args)
{
    PyObject *enable = Py_True;
    if (!PyArg_ParseTuple(args, "|O", &enable))
        return 0;
    static Base::EmptySequencer *emptySequencer;
    if (PyObject_IsTrue(enable)) {
        if (!emptySequencer)
            emptySequencer = new Base::EmptySequencer;
    } else if (emptySequencer) {
        delete emptySequencer;
        emptySequencer = nullptr;
    }
    Py_Return;
}

// File-local rather than an Application::s* member: a declaration in
// Application.h would rebuild nearly everything for one binding.
static PyObject *getProgressPy(PyObject * /*self*/, PyObject *args)
{
    int maxLevels = 5;
    if (!PyArg_ParseTuple(args, "|i", &maxLevels))
        return nullptr;
    PY_TRY {
        // Poll, not push: the same snapshot the progress bar reads, so a
        // script can log what a long load or import is nested inside.
        const auto snap = Base::SequencerManager::snapshot(
                static_cast<size_t>(maxLevels < 1 ? 1 : maxLevels));
        auto count = [](size_t value) {
            return Py::asObject(PyLong_FromSize_t(value));
        };
        Py::List sequences;
        for (const auto &info : snap.sequences) {
            Py::Dict entry;
            entry.setItem("text", Py::String(info.text));
            entry.setItem("progress", count(info.progress));
            entry.setItem("total", count(info.total));
            entry.setItem("depth", count(info.depth));
            entry.setItem("mainThread", Py::Boolean(info.mainThread));
            entry.setItem("blocking", Py::Boolean(info.blocking));
            sequences.append(entry);
        }
        Py::Dict result;
        result.setItem("sequences", sequences);
        result.setItem("progress", count(snap.progress));
        result.setItem("total", count(snap.total));
        result.setItem("roots", count(snap.roots));
        if (snap.lead < snap.sequences.size())
            result.setItem("lead", count(snap.lead));
        else
            result.setItem("lead", Py::None());
        return Py::new_reference_to(result);
    } PY_CATCH
}

// The way into App::ParamRegistry from Python: a module written in Python
// has no generated class whose registrar would describe its settings.
// File-local for the reason getProgressPy is.
static const std::array<const char *, 6> paramTypeNames {
    "Bool", "Int", "UInt", "Hex", "Float", "String"
};

// The default as text ParamRegistry::add() parses, from the Python value a
// reader would pass as its own default. An empty result with an exception
// set when the value is not of the type.
static bool paramDefaultFromPy(ParamInfo::Type type, PyObject *value, std::string &res)
{
    switch (type) {
    case ParamInfo::Bool:
        if (!PyBool_Check(value))
            break;
        res = value == Py_True ? "true" : "false";
        return true;
    case ParamInfo::Int:
    case ParamInfo::UInt:
    case ParamInfo::Hex: {
        if (!PyLong_Check(value) || PyBool_Check(value))
            break;
        Py::String text(PyObject_Str(value), true);
        res = text.as_std_string("utf-8");
        if (type != ParamInfo::Int && res[0] == '-') {
            PyErr_SetString(PyExc_ValueError, "the default of an unsigned setting is negative");
            return false;
        }
        return true;
    }
    case ParamInfo::Float: {
        if (!PyFloat_Check(value) && (!PyLong_Check(value) || PyBool_Check(value)))
            break;
        double v = PyFloat_AsDouble(value);
        if (v == -1.0 && PyErr_Occurred())
            return false;
        res = Base::StringUtils::printDouble('g', 17, v);
        return true;
    }
    case ParamInfo::String:
        if (!PyUnicode_Check(value))
            break;
        res = Py::String(value).as_std_string("utf-8");
        return true;
    }
    PyErr_Format(PyExc_TypeError, "the default of a %s setting cannot be a %s",
                 paramTypeNames[type], Py_TYPE(value)->tp_name);
    return false;
}

static PyObject *registerParamPy(PyObject * /*self*/, PyObject *args, PyObject *kwd)
{
    const char *path = nullptr;
    const char *entry = nullptr;
    const char *type = nullptr;
    PyObject *def = nullptr;
    const char *title = "";
    const char *doc = "";
    const char *name = "";
    const char *nameSpace = "";
    const char *context = "";
    const char *proxy = "";
    PyObject *onChange = Py_False;
    double minimum = 0.0;
    double maximum = 0.0;
    double step = 0.0;
    int decimals = 0;
    PyObject *transparency = Py_False;
    PyObject *items = Py_None;
    PyObject *translateItems = Py_True;
    static const std::array<const char *, 19> kwlist {
        "path", "entry", "type", "default", "title", "doc", "name", "namespace",
        "context", "proxy", "onChange", "minimum", "maximum", "step", "decimals",
        "transparency", "items", "translateItems", nullptr};
    if (!Base::Wrapped_ParseTupleAndKeywords(args, kwd, "sssO|ssssssO!dddiO!OO!", kwlist,
                &path, &entry, &type, &def, &title, &doc, &name, &nameSpace,
                &context, &proxy, &PyBool_Type, &onChange, &minimum, &maximum, &step,
                &decimals, &PyBool_Type, &transparency, &items,
                &PyBool_Type, &translateItems)) {
        return nullptr;
    }

    PY_TRY {
        ParamSpec spec;
        auto it = std::find_if(paramTypeNames.begin(), paramTypeNames.end(),
                               [type](const char *n) { return std::strcmp(n, type) == 0; });
        if (it == paramTypeNames.end()) {
            PyErr_Format(PyExc_ValueError, "unknown setting type '%s'", type);
            return nullptr;
        }
        spec.type = static_cast<ParamInfo::Type>(it - paramTypeNames.begin());
        if (!paramDefaultFromPy(spec.type, def, spec.defaultValue))
            return nullptr;

        // The registry reads a value through the group of the path, and so
        // does every list of settings: a path that names no parameter set
        // would fail there, for all of them, not here.
        spec.path = path;
        spec.entry = entry;
        auto colon = spec.path.find(':');
        if (spec.entry.empty() || colon == std::string::npos || colon + 1 == spec.path.size()
            || !GetApplication().GetParameterSet(spec.path.substr(0, colon).c_str())) {
            PyErr_Format(PyExc_ValueError,
                         "'%s', '%s' is not a group of a parameter set and an entry", path, entry);
            return nullptr;
        }

        spec.title = title;
        spec.doc = doc;
        spec.name = name;
        spec.nameSpace = nameSpace;
        spec.className = context;
        spec.proxy = proxy;
        spec.onChange = PyObject_IsTrue(onChange) != 0;
        spec.minimum = minimum;
        spec.maximum = maximum;
        spec.step = step;
        spec.decimals = decimals;
        spec.transparency = PyObject_IsTrue(transparency) != 0;
        spec.translateItems = PyObject_IsTrue(translateItems) != 0;

        if (items != Py_None) {
            std::size_t withData = 0;
            Py::Sequence seq(items);
            for (Py::Sequence::iterator i = seq.begin(); i != seq.end(); ++i) {
                Py::Object item(*i);
                ParamSpec::Item res;
                if (item.isString()) {
                    res.text = Py::String(item).as_std_string("utf-8");
                }
                else {
                    Py::Sequence parts(item);
                    if (parts.size() < 1 || parts.size() > 3) {
                        PyErr_SetString(PyExc_ValueError,
                                        "an item is a text, (text, tooltip) or (text, tooltip, data)");
                        return nullptr;
                    }
                    res.text = Py::String(parts[0]).as_std_string("utf-8");
                    Py::Object tooltip = parts.size() > 1 ? Py::Object(parts[1]) : Py::None();
                    Py::Object data = parts.size() > 2 ? Py::Object(parts[2]) : Py::None();
                    if (!tooltip.isNone())
                        res.tooltip = Py::String(tooltip).as_std_string("utf-8");
                    if (!data.isNone()) {
                        res.data = Py::String(data).as_std_string("utf-8");
                        ++withData;
                    }
                }
                spec.items.push_back(std::move(res));
            }
            if (withData && withData != spec.items.size()) {
                PyErr_SetString(PyExc_ValueError,
                                "either every item carries the value it stores, or none does");
                return nullptr;
            }
            spec.comboDataIsString = withData != 0;
        }

        return Py::new_reference_to(Py::Boolean(ParamRegistry::instance().add(spec) != nullptr));
    } PY_CATCH
}

namespace
{

/// The documents a search is of: the one named, or every open one. False with
/// the exception set where there is none of that name.
bool searchedDocuments(const char *name, std::vector<Document*> &docs)
{
    if (!name || !name[0]) {
        docs = GetApplication().getDocuments();
        return true;
    }
    if (auto doc = GetApplication().getDocument(name)) {
        docs.push_back(doc);
        return true;
    }
    PyErr_Format(PyExc_NameError, "Unknown document '%s'", name);
    return false;
}

std::string errorOf(const DocumentObject &obj)
{
    return obj.isError() ? obj.getStatusString() : std::string();
}

} // namespace

static PyObject *searchObjectsPy(PyObject * /*self*/, PyObject *args, PyObject *kwd)
{
    const char *query = "";
    const char *name = "";
    static const std::array<const char *, 3> kwlist {"query", "document", nullptr};
    if (!Base::Wrapped_ParseTupleAndKeywords(args, kwd, "|ss", kwlist, &query, &name))
        return nullptr;
    PY_TRY {
        std::vector<Document*> docs;
        if (!searchedDocuments(name, docs))
            return nullptr;
        const auto keys = ParamRegistry::splitKeywords(query);
        Py::List res;
        for (auto doc : docs) {
            for (auto obj : doc->getObjects()) {
                if (!obj || !obj->isAttachedToDocument())
                    continue;
                const std::string objName = obj->getNameInDocument();
                const std::string label = obj->Label.getStrValue();
                const std::string type = obj->getTypeId().getName();
                if (!ParamRegistry::matchKeywords(objName + ' ' + label + ' ' + type, keys))
                    continue;
                Py::Dict row;
                row.setItem("document", Py::String(doc->getName()));
                row.setItem("name", Py::String(objName));
                row.setItem("label", Py::String(label));
                row.setItem("type", Py::String(type));
                row.setItem("error", Py::String(errorOf(*obj)));
                res.append(row);
            }
        }
        return Py::new_reference_to(res);
    } PY_CATCH
}

static PyObject *listErrorsPy(PyObject * /*self*/, PyObject *args, PyObject *kwd)
{
    const char *name = "";
    static const std::array<const char *, 2> kwlist {"document", nullptr};
    if (!Base::Wrapped_ParseTupleAndKeywords(args, kwd, "|s", kwlist, &name))
        return nullptr;
    PY_TRY {
        std::vector<Document*> docs;
        if (!searchedDocuments(name, docs))
            return nullptr;
        Py::List res;
        for (auto doc : docs) {
            for (auto obj : doc->getObjects()) {
                if (!obj || !obj->isAttachedToDocument() || !obj->isError())
                    continue;
                Py::Dict row;
                row.setItem("document", Py::String(doc->getName()));
                row.setItem("name", Py::String(obj->getNameInDocument()));
                row.setItem("label", Py::String(obj->Label.getStrValue()));
                row.setItem("error", Py::String(errorOf(*obj)));
                res.append(row);
            }
        }
        return Py::new_reference_to(res);
    } PY_CATCH
}

static PyObject *listParamsPy(PyObject * /*self*/, PyObject *args)
{
    const char *query = "";
    if (!PyArg_ParseTuple(args, "|s", &query))
        return nullptr;
    PY_TRY {
        Py::List res;
        auto &reg = ParamRegistry::instance();
        for (const ParamInfo *info : reg.search(ParamRegistry::splitKeywords(query))) {
            Py::Dict row;
            row.setItem("path", Py::String(info->path));
            row.setItem("entry", Py::String(info->entry));
            row.setItem("displayPath", Py::String(info->displayPath()));
            row.setItem("name", Py::String(info->name));
            row.setItem("namespace", Py::String(info->nameSpace));
            row.setItem("context", Py::String(info->className));
            row.setItem("type", Py::String(paramTypeNames[info->type]));
            row.setItem("default", Py::String(info->defaultValue));
            row.setItem("title", Py::String(info->title));
            row.setItem("doc", Py::String(info->doc));
            row.setItem("onChange", Py::Boolean(info->onChange));
            row.setItem("proxy", Py::String(info->proxy));
            row.setItem("minimum", Py::Float(info->minimum));
            row.setItem("maximum", Py::Float(info->maximum));
            row.setItem("step", Py::Float(info->step));
            row.setItem("decimals", Py::Long(info->decimals));
            row.setItem("transparency", Py::Boolean(info->transparency));
            row.setItem("translateItems", Py::Boolean(info->translateItems));
            Py::List items;
            for (const auto &item : info->items) {
                Py::Tuple entry(3);
                entry.setItem(0, Py::String(item.text));
                entry.setItem(1, Py::String(item.tooltip));
                if (info->comboDataIsString && item.data)
                    entry.setItem(2, Py::String(item.data));
                else
                    entry.setItem(2, Py::None());
                items.append(entry);
            }
            row.setItem("items", items);
            res.append(row);
        }
        return Py::new_reference_to(res);
    } PY_CATCH
}

static PyObject* sDumpSWIG(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return 0;

    Base::Interpreter().dumpSWIG();
    Py_Return;
}

namespace {

App::Document* libraryDocArg(PyObject* pyDoc)
{
    if (!pyDoc || pyDoc == Py_None)
        return nullptr;
    if (PyObject_TypeCheck(pyDoc, &DocumentPy::Type))
        return static_cast<DocumentPy*>(pyDoc)->getDocumentPtr();
    if (PyUnicode_Check(pyDoc)) {
        if (auto doc = GetApplication().getDocument(Base::pyUtf8(pyDoc)))
            return doc;
        THROWM(Base::ValueError, "No such document");
    }
    THROWM(Base::TypeError, "Expect a document or a document name");
}

PyObject* affectedToPy(const std::vector<LibraryPaths::Affected>& affected)
{
    Py::Dict ret;
    for (auto& v : affected)
        ret.setItem(v.document->getName(), Py::Long(v.links));
    return Py::new_reference_to(ret);
}

} // namespace

static PyObject *getLibraryPathsPy(PyObject * /*self*/, PyObject *args)
{
    if (!PyArg_ParseTuple(args, ""))
        return nullptr;
    PY_TRY {
        Py::Dict ret;
        for (auto& v : LibraryPaths::getSystem())
            ret.setItem(v.first, Py::String(v.second));
        return Py::new_reference_to(ret);
    }
    PY_CATCH;
}

static PyObject *setLibraryPathPy(PyObject * /*self*/, PyObject *args)
{
    const char* name;
    const char* folder;
    if (!PyArg_ParseTuple(args, "ss", &name, &folder))
        return nullptr;
    PY_TRY {
        auto before = LibraryPaths::getSystem();
        LibraryPaths::setSystem(name, folder);
        return affectedToPy(LibraryPaths::changed(before));
    }
    PY_CATCH;
}

static PyObject *removeLibraryPathPy(PyObject * /*self*/, PyObject *args)
{
    const char* name;
    if (!PyArg_ParseTuple(args, "s", &name))
        return nullptr;
    PY_TRY {
        auto before = LibraryPaths::getSystem();
        LibraryPaths::removeSystem(name);
        return affectedToPy(LibraryPaths::changed(before));
    }
    PY_CATCH;
}

static PyObject *resolveLibraryPathPy(PyObject * /*self*/, PyObject *args)
{
    const char* path;
    PyObject* pyDoc = Py_None;
    if (!PyArg_ParseTuple(args, "s|O", &path, &pyDoc))
        return nullptr;
    PY_TRY {
        return Py::new_reference_to(
            Py::String(LibraryPaths::resolveToken(path, libraryDocArg(pyDoc))));
    }
    PY_CATCH;
}

static PyObject *applyLibraryPathsPy(PyObject * /*self*/, PyObject *args)
{
    PyObject* pyDoc;
    if (!PyArg_ParseTuple(args, "O", &pyDoc))
        return nullptr;
    PY_TRY {
        auto doc = libraryDocArg(pyDoc);
        if (!doc)
            THROWM(Base::ValueError, "Expect a document");
        return Py::new_reference_to(Py::Long(LibraryPaths::apply(*doc)));
    }
    PY_CATCH;
}
