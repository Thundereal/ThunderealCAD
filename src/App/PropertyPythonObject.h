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


#ifndef APP_PROPERTYPYTHONOBJECT_H
#define APP_PROPERTYPYTHONOBJECT_H

#include <functional>
#include <memory>
#include <set>
#include <string>
#include <CXX/Objects.hxx>

#include "Property.h"


namespace Base {
class Writer;
class XMLReader;
}

namespace App
{

/**
 * PropertyPythonObject is used to manage Py::Object instances as properties.
 * @author Werner Mayer
 */
class AppExport PropertyPythonObject : public Property
{
    TYPESYSTEM_HEADER_WITH_OVERRIDE();

public:
    PropertyPythonObject();
    ~PropertyPythonObject() override;

    void setValue(Py::Object);

    // Dummy set value for ADD_PROPERTY
    void setValue() {}

    Py::Object getValue() const;

    PyObject *getPyObject() override;
    void setPyObject(PyObject *) override;

    /** Use Python's pickle module to save the object */
    void Save (Base::Writer &writer) const override;
    /** Use Python's pickle module to restore the object */
    void Restore(Base::XMLReader &reader) override;
    void SaveDocFile (Base::Writer &writer) const override;
    void RestoreDocFile(Base::Reader &reader) override;
    /// The object of the script is there without what it had stored
    void docFileNotThere(const Base::LostDocFile &file) override;

    unsigned int getMemSize () const override;
    Property *Copy() const override;
    void Paste(const Property &from) override;

    std::string toString() const;

    /** Told of each Python object a restore could not make -- its class not
     * imported, or the import raising -- with the property, the class as
     * `module.class` and the error. A worker's copy is not worked on where
     * one was (docs/WorkerProcess.md sec 72). One observer, empty for none
     */
    using RestoreFailed = std::function<void(const PropertyPythonObject&, const std::string& cls,
                                             const std::string& error)>;
    static void setRestoreFailed(RestoreFailed observer);

    /** The classes this process refused to make of what a file names, each
     * as `module.class`, and has not made since: a view provider's included.
     * A worker is told them with a copy, which holds the text of a refused
     * one: it is refused there too, whatever that process has loaded
     */
    static std::set<std::string> refusedClasses();
    /// In a worker: those the asking process refused
    static void setRefusedThere(std::set<std::string> classes);

    /** What `container`'s Python objects save as, each by its name: the state
     * a proxy keeps outside the property system (dumps(), __getstate__() or
     * its __dict__), which no change of a property records. Empty where it
     * has none. A folder save keeps an object's file only while this is
     * what it last wrote (docs/TransactionLogJournal.md sec 38.21 F1).
     */
    static std::string stateOf(const PropertyContainer& container);
    void fromString(const std::string&);

    bool isSame(const Property &other) const override;

    /** The class a restore could not make, as `module.class` (a legacy pickle
     * names it in its own text: "pickle"), or empty: the Proxy is None, and
     * what the file said of it is kept as read and saved back unchanged, so
     * that a document opened without an addon keeps the addon's objects for
     * when it is there again. Any value set drops it.
     */
    std::string unrestoredClass() const;

    /** What the import of the class raised where a restore could not make
     * it because a module is not there at all (ModuleNotFoundError, the
     * class's module or one it imports) -- or empty: made, refused by the
     * module rule without trying (Base::Type::moduleAllowed), failed in
     * another way, or missing only a module a worker stands in for
     * (FreeCADGui). A worker's copy of the document tries the same import
     * and fails it the same way (docs/WorkerProcess.md sec 93, 98).
     */
    std::string restoreError() const;

    /** Bump the proxy-chain generation, then notify as usual
     *
     * A ProxyExp element's methods may be attributes of this kind -- a Proxy
     * replaced on the linked object, a spreadsheet cell re-typed to a lambda
     * -- and nothing else tells a feature that its chain went stale.
     * docs/ProxyChain.md sec 2.4.
     */
    void hasSetValue() override;

protected:
    std::string lostValueName() const override;

private:
    void saveObject(Base::Writer &writer) const;
    void restoreObject(Base::XMLReader &reader);
    std::string encodeValue(const std::string& str) const;
    std::string decodeValue(const std::string& str) const;
    void loadPickle(const std::string& str);
    Py::Object object;

    /// What the file said of a Proxy whose class could not be made
    struct Unrestored
    {
        std::string module;  ///< empty for a legacy pickle, which names it itself
        std::string cls;
        std::string value;  ///< the state as read: JSON, or the whole pickle
        bool object = false;   ///< the file's object="yes"
        bool vobject = false;  ///< the file's vobject="yes"
        /// What the import raised where a module was not there (sec 98);
        /// empty otherwise. Not part of the value: what the file said is
        std::string error;
        bool operator==(const Unrestored& other) const
        {
            return module == other.module && cls == other.cls && value == other.value
                && object == other.object && vobject == other.vobject;
        }
    };
    /// Shared by the copies the undo system takes: never changed once made
    std::shared_ptr<const Unrestored> unrestored;
};


} // namespace App

#endif // APP_PROPERTYPYTHONOBJECT_H
