/***************************************************************************
 *   Copyright (c) 2009 Werner Mayer <wmayer[at]users.sourceforge.net>     *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/


#include "PreCompiled.h"

#include <iostream>
#include <mutex>
#include <set>
#include <boost/regex.hpp>

#include <boost/iostreams/copy.hpp>
#include <boost/algorithm/string/predicate.hpp>

#include "PropertyPythonObject.h"
#include "DocumentParams.h"

#include <Base/Base64.h>
#include <Base/PyText.h>
#include <Base/Console.h>
#include <Base/Interpreter.h>
#include <Base/Reader.h>
#include <Base/Type.h>
#include <Base/Writer.h>

#include "DocumentObjectPy.h"
#include "Application.h"
#include "DocumentObject.h"
#include "FeaturePythonHook.h"
#ifdef FC_EXPR_IMAGE_HOST
#include "ExpressionEvaluator.h"
#include "ExpressionGuestProxy.h"
#endif

using namespace App;
using namespace Base;


TYPESYSTEM_SOURCE(App::PropertyPythonObject , App::Property)

PropertyPythonObject::PropertyPythonObject() = default;

PropertyPythonObject::~PropertyPythonObject()
{
    // this is needed because the release of the pickled object may need the
    // GIL. Thus, we grab the GIL and replace the pickled with an empty object
    Base::PyGILStateLocker lock;
    this->object = Py::Object();
}

void PropertyPythonObject::setValue(Py::Object o)
{
    Base::PyGILStateLocker lock;
    aboutToSetValue();
    this->object = o;
    this->unrestored.reset();
    hasSetValue();
}

Py::Object PropertyPythonObject::getValue() const
{
    return object;
}

PyObject *PropertyPythonObject::getPyObject()
{
    return Py::new_reference_to(this->object);
}

void PropertyPythonObject::setPyObject(PyObject * obj)
{
    Base::PyGILStateLocker lock;
    aboutToSetValue();
    this->object = obj;
    this->unrestored.reset();
    hasSetValue();
}

std::string PropertyPythonObject::stateOf(const PropertyContainer& container)
{
    std::string state;
    std::vector<Property*> props;
    container.getPropertyList(props);
    for (auto prop : props) {
        auto py = freecad_dynamic_cast<PropertyPythonObject>(prop);
        // Only what Save writes (PropertyContainer::Save): ViewObject, on
        // every object, is not.
        if (!py || !py->getName() || py->testStatus(Property::Transient)
                || py->testStatus(Property::PropNoPersist) || (py->getType() & Prop_Transient))
            continue;
        state += py->getName();
        state += '\n';
        state += py->toString();
        state += '\n';
    }
    return state;
}

std::string PropertyPythonObject::unrestoredClass() const
{
    if (!unrestored)
        return {};
    if (unrestored->module.empty())
        return "pickle";
    return unrestored->module + "." + unrestored->cls;
}

std::string PropertyPythonObject::restoreError() const
{
    return unrestored ? unrestored->error : std::string();
}

std::string PropertyPythonObject::toString() const
{
    // A Proxy whose class could not be made: what the file said, not None
    if (unrestored)
        return unrestored->value;
    std::string repr;
    Base::PyGILStateLocker lock;
    try {
        Py::Module pickle(PyImport_ImportModule("json"),true);
        if (pickle.isNull())
            throw Py::Exception();
        // asked each time: it used to be read once and kept for the session
        const int indent = static_cast<int>(DocumentParams::getJsonIndent());
        Py::Callable method(pickle.getAttr(std::string("dumps")));
        Py::Object dump;
        if (this->object.hasAttr("dumps")) {
            Py::Tuple args;
            Py::Callable state(this->object.getAttr("dumps"));
            dump = state.apply(args);
        }
        // support add-ons that use the old method names
        else if (this->object.hasAttr("__getstate__")
#if PY_VERSION_HEX >= 0x030b0000
                && this->object.getAttr("__getstate__").hasAttr("__func__")
#endif
                )
        {
            Py::Tuple args;
            Py::Callable state(this->object.getAttr("__getstate__"));
            dump = state.apply(args);
        }
        else if (this->object.hasAttr("__dict__")) {
            dump = this->object.getAttr("__dict__");
        }
        else {
            dump = this->object;
        }

        Py::Tuple args(1);
        args.setItem(0, dump);
        Py::Dict kargs;
        kargs.setItem("indent",Py::Int(indent));
        Py::Object res = method.apply(args,kargs);
        Py::String str(res);
        repr = str.as_std_string("ascii");
    }
    catch (Py::Exception&) {
        Py::String typestr(this->object.type().str());
        Base::Console().Error("PropertyPythonObject::toString(): failed for %s\n", typestr.as_string().c_str());
        Base::PyException e; // extract the Python error text
        e.ReportException();
    }

    return repr;
}

void PropertyPythonObject::fromString(const std::string& repr)
{
    Base::PyGILStateLocker lock;
    try {
        if (repr.empty())
            return;
        Py::Module pickle(PyImport_ImportModule("json"),true);
        if (pickle.isNull())
            throw Py::Exception();
        Py::Callable method(pickle.getAttr(std::string("loads")));
        Py::Tuple args(1);
        args.setItem(0, Py::String(repr));
        Py::Object res = method.apply(args);

        if (this->object.hasAttr("loads")) {
            Py::Tuple args(1);
            args.setItem(0, res);
            Py::Callable state(this->object.getAttr("loads"));
            state.apply(args);
        }
        // support add-ons that use the old method names
        else if (this->object.hasAttr("__setstate__")
#if PY_VERSION_HEX >= 0x030b0000
                && this->object.getAttr("__setstate__").hasAttr("__func__")
#endif
                )
        {
            Py::Tuple args(1);
            args.setItem(0, res);
            Py::Callable state(this->object.getAttr("__setstate__"));
            state.apply(args);
        }
        else if (this->object.hasAttr("__dict__")) {
            if (!res.isNone()) {
                this->object.setAttr("__dict__", res);
            }
        }
        else {
            this->object = res;
        }
    }
    catch (Py::Exception&) {
        Base::PyException e; // extract the Python error text
        e.ReportException();
    }
}

void PropertyPythonObject::loadPickle(const std::string& str)
{
    // find the custom attributes and restore them
    Base::PyGILStateLocker lock;
    try {
        std::string buffer = str;
        boost::regex pickle(R"(S'(\w+)'.+S'(\w+)'\n)");
        boost::match_results<std::string::const_iterator> what;
        std::string::const_iterator start, end;
        start = buffer.begin();
        end = buffer.end();
        while (boost::regex_search(start, end, what, pickle)) {
            std::string key = std::string(what[1].first, what[1].second);
            std::string val = std::string(what[2].first, what[2].second);
            this->object.setAttr(key, Py::String(val));
            buffer = std::string(what[2].second, end);
            start = buffer.begin();
            end = buffer.end();
        }
    }
    catch (Py::Exception&) {
        Base::PyException e; // extract the Python error text
        e.ReportException();
    }
}

std::string PropertyPythonObject::encodeValue(const std::string& str) const
{
    std::string tmp;
    for (char it : str) {
        if (it == '<')
            tmp += "&lt;";
        else if (it == '"')
            tmp += "&quot;";
        else if (it == '&')
            tmp += "&amp;";
        else if (it == '>')
            tmp += "&gt;";
        else if (it == '\n')
            tmp += "\\n";
        else
            tmp += it;
    }

    return tmp;
}

std::string PropertyPythonObject::decodeValue(const std::string& str) const
{
    std::string tmp;
    for (std::string::const_iterator it = str.begin(); it != str.end(); ++it) {
        if (*it == '\\') {
            ++it;
            if (it != str.end() && *it == 'n') {
                tmp += '\n';
            }
        }
        else
            tmp += *it;
    }

    return tmp;
}

void PropertyPythonObject::saveObject(Base::Writer &writer) const
{
    Base::PyGILStateLocker lock;
    try {
        // A detached copy (the transaction log serialises the copy the undo
        // system took, docs/TransactionLogJournal.md sec 24.10) has no container;
        // the attribute alone then says which it was.
        PropertyContainer* parent = this->getContainer();
        if (!parent || parent->isDerivedFrom(Base::Type::fromName("App::DocumentObject"))) {
            if (this->object.hasAttr("__object__")) {
                writer.Stream() << " object=\"yes\"";
            }
        }
        if (!parent || parent->isDerivedFrom(Base::Type::fromName("Gui::ViewProvider"))) {
            if (this->object.hasAttr("__vobject__")) {
                writer.Stream() << " vobject=\"yes\"";
            }
        }
    }
    catch (Py::Exception& e) {
        e.clear();
    }
}

void PropertyPythonObject::restoreObject(Base::XMLReader &reader)
{
    Base::PyGILStateLocker lock;
    try {
        PropertyContainer* parent = this->getContainer();
        if (reader.hasAttribute("object")) {
            if (strcmp(reader.getAttribute("object"),"yes") == 0) {
                Py::Object obj = Py::asObject(parent->getPyObject());
                this->object.setAttr("__object__", obj);
            }
        }
        if (reader.hasAttribute("vobject")) {
            if (strcmp(reader.getAttribute("vobject"),"yes") == 0) {
                Py::Object obj = Py::asObject(parent->getPyObject());
                this->object.setAttr("__vobject__", obj);
            }
        }
    }
    catch (Py::Exception& e) {
        e.clear();
    }
    catch (const Base::Exception& e) {
        Base::Console().Error("%s\n",e.what());
    }
    catch (...) {
        Base::Console().Error("Critical error in PropertyPythonObject::restoreObject\n");
    }
}

void PropertyPythonObject::Save (Base::Writer &writer) const
{
    writer.Stream() << writer.ind() << "<Python ";
    if (unrestored) {
        // As it was read: its module and class (a legacy pickle names them in
        // its text), and the state in the one form every reader takes, an
        // encoded value -- not a file entry, which a pickle is not read from
        const auto& kept = *unrestored;
        if (!kept.module.empty())
            writer.Stream() << " module=\"" << encodeValue(kept.module) << "\""
                            << " class=\"" << encodeValue(kept.cls) << "\"";
        if (kept.object)
            writer.Stream() << " object=\"yes\"";
        if (kept.vobject)
            writer.Stream() << " vobject=\"yes\"";
        if (lostDocFile()) {
            writer.Stream() << " file=\"" << writer.addFile(getFileName(".json"), this) << "\"/>\n";
            return;
        }
        writer.Stream() << " value=\"" << base64_encode(kept.value.c_str(), kept.value.size())
                        << "\" encoded=\"yes\"/>\n";
        return;
    }
    Base::PyGILStateLocker lock;
    try {
        if (this->object.hasAttr("__module__") && this->object.hasAttr("__class__")) {
            Py::String mod(this->object.getAttr("__module__"));
            Py::Object cls(this->object.getAttr("__class__"));
            if (cls.hasAttr("__name__")) {
                Py::String name(cls.getAttr("__name__"));
                writer.Stream() << " module=\"" << (std::string)mod << "\""
                                << " class=\"" << (std::string)name << "\"";
            }
        }
        else {
            writer.Stream() << " json=\"yes\"";
        }
    }
    catch (Py::Exception&) {
        Base::PyException e; // extract the Python error text
        e.ReportException();
    }
    saveObject(writer);

    if (lostDocFile()) {
        // Not what the object has without it: what there is of its file
        writer.Stream() << " file=\"" << writer.addFile(getFileName(".json"), this) << "\"/>\n";
    } else if (writer.getFileVersion() <= 1) {
        std::string json = this->toString();
        writer.Stream() << " value=\"" << base64_encode(json.c_str(),json.size())
                        << "\" encoded=\"yes\"/>\n";
    } else if(writer.isForceXML()) {
        std::string json = this->toString();
        if(json == "null")
            writer.Stream() << " value=\"null\"/>\n";
        else if(json.size()) {
            writer.Stream() << " cdata=\"1\">\n";
            writer.beginCharStream() << '\n' << json << '\n';
            writer.endCharStream() << '\n' << writer.ind() << "</Python>\n";
        } else 
            writer.Stream() << "/>\n";
    } else {
       writer.Stream() << " file=\"" 
           << writer.addFile(getFileName(".json"), this) << "\"/>\n";
    }
}

namespace {
PropertyPythonObject::RestoreFailed& restoreFailedObserver()
{
    static PropertyPythonObject::RestoreFailed observer;
    return observer;
}

// A Proxy's module name comes from the document, so its native import
// is RESTRICTED the way Base::Type::importModule's is (docs/Sandbox.md
// sec 11 item 1, sec 13): a module already loaded, or one that resolves
// into a registered Mod root, for BOTH containers -- a document
// object's Proxy and a view provider's.  Anything else is refused
// before importing and the object is left without a Proxy, logged.

/// Whether \a module is of Python's own library. Most of it is loaded in every
/// session, and none of its classes is an object's Proxy.
bool ofPythonItself(const std::string& module)
{
    PyObject* names = PySys_GetObject("stdlib_module_names");  // borrowed
    if (!names) {
        return false;
    }
    Py::String top(module.substr(0, module.find('.')));
    const int found = PySequence_Contains(names, top.ptr());
    if (found < 0) {
        PyErr_Clear();
    }
    return found > 0;
}

struct Refused
{
    std::mutex mutex;
    std::set<std::string> here;
    std::set<std::string> there;
};

Refused& refusedNames()
{
    static Refused refused;
    return refused;
}

/// Notes whether the class was made of what a file says, or refused
void noteRefused(const std::string& name, bool refused)
{
    auto& names = refusedNames();
    std::lock_guard<std::mutex> lock(names.mutex);
    if (refused) {
        names.here.insert(name);
    }
    else {
        names.here.erase(name);
    }
}

/// What a function of freecad.savednames says of \a args; true where there is
/// no such module, in a program that has its libraries only
bool savedNames(const char* function, const Py::Tuple& args)
{
    PyObject* names = PyImport_ImportModule("freecad.savednames");
    if (!names) {
        PyErr_Clear();
        return true;
    }
    Py::Module mod(names, true);
    return Py::Callable(mod.getAttr(function)).apply(args).isTrue();
}

/// The class \a cls of the module \a name, which is imported for it: a class,
/// and that module's own, or one it passes on from another of the program's or
/// of an addon's. Throws Py::Exception, \a ruled out by what it is, not by an
/// import that failed.
Py::Object proxyClass(const std::string& name, const std::string& cls, bool& ruled)
{
    ruled = true;
    PyObject* mods = PyImport_GetModuleDict();
    if (!mods || !PyDict_GetItemString(mods, name.c_str())) {
        // Not imported for a class it does not have
        if (!savedNames("holds", Py::TupleN(Py::String(name), Py::String(cls)))) {
            throw Py::AttributeError("Module " + name + " has no class " + cls);
        }
    }
    Py::Module module(PyImport_ImportModule(name.c_str()), true);
    if (module.isNull()) {
        ruled = false;
        throw Py::Exception();
    }
    Py::Object found = module.getAttr(cls);
    if (!PyType_Check(found.ptr())) {
        throw Py::TypeError("neither class nor type object");
    }
    if (found.hasAttr("__module__")) {
        const Py::Object said = found.getAttr("__module__");
        const std::string home = said.isString() ? said.as_string() : name;
        const std::string package = name.substr(0, name.find('.'));
        if (home != "__main__" && home.substr(0, home.find('.')) != package
            && (ofPythonItself(home) || !savedNames("ours", Py::TupleN(said)))) {
            throw Py::TypeError(name + "." + cls + " is not a class of that module");
        }
    }
    ruled = false;
    return found;
}

bool proxyModuleAllowed(const App::Property& prop, const char* module, const char* cls)
{
    {
        auto& names = refusedNames();
        std::lock_guard<std::mutex> lock(names.mutex);
        if (names.there.count(std::string(module) + "." + cls)) {
            return false;  // said by the asking process
        }
    }
    if (!ofPythonItself(module) && Base::Type::moduleAllowed(module))
        return true;
    noteRefused(std::string(module) + "." + cls, true);
    const App::PropertyContainer* owner = prop.getContainer();
    std::string who = owner ? owner->getFullName() : std::string("?");
    if (prop.getName())
        who += std::string(".") + prop.getName();
    Base::Console().Error("PropertyPythonObject::Restore: %s names Proxy %s.%s, and '%s' is"
                          " not a FreeCAD module (of Python's own library, or not loaded and"
                          " not under a Mod directory);"
                          " not imported, the object is left without a Proxy, and what the"
                          " file says of it is kept and saved back unchanged\n",
                          who.c_str(), module, cls, module);
    return false;
}
}

std::set<std::string> PropertyPythonObject::refusedClasses()
{
    auto& names = refusedNames();
    std::lock_guard<std::mutex> lock(names.mutex);
    return names.here;
}

void PropertyPythonObject::setRefusedThere(std::set<std::string> classes)
{
    auto& names = refusedNames();
    std::lock_guard<std::mutex> lock(names.mutex);
    names.there = std::move(classes);
}

void PropertyPythonObject::setRestoreFailed(RestoreFailed observer)
{
    restoreFailedObserver() = std::move(observer);
}

void PropertyPythonObject::Restore(Base::XMLReader &reader)
{
    reader.readElement("Python");

    bool load_json=false;
    bool load_pickle=false;
    bool load_failed=false;
    // the failure was a module not there at all (sec 98)
    bool missing=false;
    // a refused Proxy module: no import, and no payload either -- with
    // no object to take it, fromString would make the state itself the
    // value (a plain object's __dict__ as the Proxy)
    bool refused=false;

    std::string buffer;
    if(reader.hasAttribute("value")) {
        buffer = reader.getAttribute("value");
        if (reader.hasAttribute("encoded") &&
            strcmp(reader.getAttribute("encoded"),"yes") == 0) 
        {
            buffer = Base::base64_decode(buffer);
        }
        else {
            buffer = decodeValue(buffer);
        }
    }

    aboutToSetValue();
    this->unrestored.reset();

    // The class tried, for the restore-failed observer
    std::string tried;
    // Not made for what it is, where nothing failed (refusedClasses())
    bool ruled = false;
    // What the import raised, for the log
    std::string why;
    // The class as the file names it, kept if it cannot be made; empty
    // module for a legacy pickle, whose text names it
    std::string keptModule;
    std::string keptClass;
    const std::string original = buffer;
    try {
        Base::PyGILStateLocker lock;
        static boost::regex pickle(R"(^\(i(\w+)\n(\w+)\n)");
        boost::match_results<std::string::const_iterator> what;
        std::string::const_iterator start, end;
        start = buffer.begin();
        end = buffer.end();
        if (reader.hasAttribute("module") && reader.hasAttribute("class")) {
            const char* module = reader.getAttribute("module");
            const char* cls = reader.getAttribute("class");
            keptModule = module;
            keptClass = cls;
            auto* owner = dynamic_cast<App::DocumentObject*>(getContainer());
            if (!proxyModuleAllowed(*this, module, cls)) {
                (void)owner;
                this->object = Py::None();
                refused = true;
            }
            else {
                tried = std::string(module) + "." + cls;
                Py::Object pycls = proxyClass(module, cls, ruled);
                this->object = PyType_GenericAlloc((PyTypeObject*)pycls.ptr(), 0);
                load_json = true;
            }
        }
        else if (boost::regex_search(start, end, what, pickle)) {
            std::string nam = std::string(what[1].first, what[1].second);
            std::string cls = std::string(what[2].first, what[2].second);
            if (!proxyModuleAllowed(*this, nam.c_str(), cls.c_str())) {
                // the legacy pickle name feeds the same check
                this->object = Py::None();
                refused = true;
            }
            else {
                tried = nam + "." + cls;
                // a class, as such a file has it, made as the pickle was
                // read: without its constructor, which wants the object
                Py::Object made = proxyClass(nam, cls, ruled);
                made = Py::Object(PyObject_CallMethod(made.ptr(), "__new__", "O", made.ptr()), true);
                if (made.isNull()) {
                    throw Py::Exception();
                }
                this->object = made;
                load_pickle = true;
                buffer = std::string(what[2].second, end);
            }
        }
        else if (reader.hasAttribute("json")) {
            load_json = true;
        }
        if (!tried.empty()) {
            noteRefused(tried, false);
        }
    }
    catch (Py::Exception&) {
        Base::PyGILStateLocker lock;
        // The class's module, or one it imports, is not there at all: a
        // worker, with the same modules, fails it the same way -- unless it
        // is one the worker stands in for (FreeCADGui, freecad.worker_gui).
        // Any other failure -- the import raising here, as an addon's does
        // in a console with no GUI -- is the worker's to meet for itself
        // (docs/WorkerProcess.md sec 98)
        if (PyErr_ExceptionMatches(PyExc_ModuleNotFoundError)) {
            PyObject* type = nullptr;
            PyObject* value = nullptr;
            PyObject* trace = nullptr;
            PyErr_Fetch(&type, &value, &trace);
            PyErr_NormalizeException(&type, &value, &trace);
            std::string name;
            if (value) {
                PyObject* n = PyObject_GetAttrString(value, "name");
                if (n && PyUnicode_Check(n))
                    name = Base::pyUtf8(n);
                Py_XDECREF(n);
                PyErr_Clear();
            }
            PyErr_Restore(type, value, trace);
            missing = name != "FreeCADGui" && name.rfind("FreeCADGui.", 0) != 0;
        }
        Base::PyException e; // extract the Python error text
        e.ReportException();
        this->object = Py::None();
        load_failed = true;
        if (ruled) {
            noteRefused(tried, true);
        }
        why = e.what();
        if (restoreFailedObserver()) {
            restoreFailedObserver()(*this, tried, e.what());
        }
    }

    // What the file says of a Proxy whose class could not be made -- its
    // module missing, the import raising, or refused -- is kept as read
    // and saved back unchanged: None in its place would be written as the
    // state, and the addon's objects lost for good on the first save of a
    // document opened without it
    const bool keep = load_failed || refused;
    std::shared_ptr<Unrestored> kept;
    if (keep) {
        kept = std::make_shared<Unrestored>();
        kept->module = keptModule;
        kept->cls = keptClass;
        // a legacy pickle: the whole text, which names the class
        kept->value = keptModule.empty() ? original : buffer;
        kept->object = reader.hasAttribute("object")
            && strcmp(reader.getAttribute("object"), "yes") == 0;
        kept->vobject = reader.hasAttribute("vobject")
            && strcmp(reader.getAttribute("vobject"), "yes") == 0;
        // Refused by the module rule, nothing was tried: no error. Kept
        // only where a worker is sure to fail it alike (sec 98)
        if (load_failed && missing) {
            kept->error = why;
        }
    }
    else {
        restoreObject(reader);
    }

    if(reader.getAttributeAsInteger("cdata","")) {
        buffer = reader.readCharacters();
        reader.readEndElement("Python");
        if (kept)
            kept->value = buffer;
    } else if (reader.hasAttribute("file")) {
        // an archive entry nobody registers is skipped by the reader; for
        // a kept Proxy RestoreDocFile keeps the text and makes nothing of it
        std::string file(reader.getAttribute("file"));
        reader.addFile(file.c_str(),this);
    }

    if (kept) {
        this->unrestored = kept;
        if (load_failed) {
            const App::PropertyContainer* owner = getContainer();
            std::string who = owner ? owner->getFullName() : std::string("?");
            if (getName())
                who += std::string(".") + getName();
            Base::Console().Error("PropertyPythonObject::Restore: %s: the class %s could not be"
                                  " made (%s); the object is left without a Proxy, and what the"
                                  " file says of it is kept and saved back unchanged\n",
                                  who.c_str(), unrestoredClass().c_str(), why.c_str());
        }
    }
    else if(!buffer.empty()) {
        if (load_json)
            this->fromString(buffer);
        else if (load_pickle)
            this->loadPickle(buffer);
        else
            // neither a class, nor JSON, nor a pickle: what this reads not
            Base::Console().Error("PropertyPythonObject::Restore: unsupported serialisation: %s\n", buffer.c_str());
    }
    hasSetValue();

}

void PropertyPythonObject::SaveDocFile (Base::Writer &writer) const
{
    writer.Stream() << this->toString();
}

void PropertyPythonObject::docFileNotThere(const Base::LostDocFile &file)
{
    setLostDocFile(file);
}

std::string PropertyPythonObject::lostValueName() const
{
    return "script data";
}

namespace {
/// Whether this is JSON at all. What a script says of what it is given is not
/// asked, nor is any other trouble of reading it: that is no damage of the file
bool isJson(const std::string& text)
{
    Base::PyGILStateLocker lock;
    try {
        Py::Module json(PyImport_ImportModule("json"), true);
        if (json.isNull())
            throw Py::Exception();
        Py::Tuple args(1);
        args.setItem(0, Py::String(text));
        Py::Callable(json.getAttr(std::string("loads"))).apply(args);
        return true;
    }
    catch (Py::Exception& e) {
        // Memory that is gone is no damage of the file
        const bool memory = PyErr_ExceptionMatches(PyExc_MemoryError) != 0;
        const bool damaged = PyErr_ExceptionMatches(PyExc_ValueError) != 0;
        e.clear();
        if (memory)
            throw Base::MemoryException();
        return !damaged;
    }
}
}

void PropertyPythonObject::RestoreDocFile(Base::Reader &reader)
{
    std::stringstream ss;
    reader >> ss.rdbuf();
    if (unrestored) {
        // the state of a Proxy whose class could not be made: kept, not made
        auto kept = std::make_shared<Unrestored>(*unrestored);
        kept->value = ss.str();
        unrestored = kept;
        return;
    }
    // One that is empty is of a script whose state could not be written
    if (!ss.str().empty() && !isJson(ss.str()))
        THROWM(Base::BadFormatError, reader.getFileName() + " in the document is damaged")
    aboutToSetValue();
    this->fromString(ss.str());
    hasSetValue();
}

unsigned int PropertyPythonObject::getMemSize () const
{
    return sizeof(Py::Object);
}

Property *PropertyPythonObject::Copy() const
{
    PropertyPythonObject *p = new PropertyPythonObject();
    Base::PyGILStateLocker lock;
    p->object = this->object;
    p->unrestored = this->unrestored;
    return p;
}

void PropertyPythonObject::Paste(const Property &from)
{
    if (from.is<PropertyPythonObject>()) {
        Base::PyGILStateLocker lock;
        aboutToSetValue();
        this->object = static_cast<const PropertyPythonObject&>(from).object;
        this->unrestored = static_cast<const PropertyPythonObject&>(from).unrestored;
        hasSetValue();
    }
}

bool PropertyPythonObject::isSame(const Property &_other) const
{
    if(!_other.isDerivedFrom(PropertyPythonObject::getClassTypeId()))
        return false;

    const auto &other = static_cast<const PropertyPythonObject &>(_other);
    // Two kept states are the same when they say the same; None is not one
    if (unrestored || other.unrestored)
        return unrestored && other.unrestored && *unrestored == *other.unrestored;
    if(object.ptr() == other.object.ptr())
        return true;
    if(object.isNone() || other.object.isNone())
        return false;
    Base::PyGILStateLocker lock;
    int res = PyObject_RichCompareBool(object.ptr(),other.object.ptr(),Py_EQ);
    if(res == 1)
        return true;
    if(res < 0) 
        PyErr_Clear();
    return false;
}

void PropertyPythonObject::hasSetValue()
{
    // A ProxyExp chain may have resolved a callable out of this very object --
    // a scripted object's Proxy, a spreadsheet cell now holding a lambda -- and
    // no signal reaches the features that linked to it.  One counter for the
    // whole process; the chains compare it and rebuild.  docs/ProxyChain.md 2.4
    ProxyChain::bump();
    Property::hasSetValue();
}
