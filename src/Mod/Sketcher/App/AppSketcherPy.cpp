/***************************************************************************
 *   Copyright (c) 2008 Jürgen Riegel <juergen.riegel@web.de>              *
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

#include <App/Application.h>
#include <App/Document.h>
#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/PyObjectBase.h>

#include <Mod/Part/App/GeometryPy.h>

#include "ConstraintPy.h"
#include "SketchDiff.h"
#include "SketchObjectPy.h"
#include "SketchObjectSF.h"


namespace Sketcher
{
class Module: public Py::ExtensionModule<Module>
{
public:
    Module()
        : Py::ExtensionModule<Module>("Sketcher")
    {
        add_varargs_method("open", &Module::open);
        add_varargs_method("insert", &Module::insert);
        add_varargs_method(
            "diffSketch",
            &Module::diffSketch,
            "diffSketch(before, after) -> dict\n"
            "Compares two states of a sketch: which geometry and constraints were added,\n"
            "removed or changed between them, and which are the same. A state is a sketch\n"
            "as it is now, or a tuple (Geometry, Constraints) or (Geometry, Constraints,\n"
            "ExternalGeo) of lists taken from one earlier. Geometry and constraints are\n"
            "matched by their lasting numbers, so deleting one does not make those after\n"
            "it look changed.\n"
            "Returns lists 'geometry', 'external' and 'constraints', one entry for each:\n"
            "'change' ('same', 'added', 'removed' or 'changed'), 'id', its place\n"
            "'before' and 'after' (-1 where it is not there) and, of a changed one, what\n"
            "changed ('what'). 'constraintsByOrder' is True where a state has constraints\n"
            "saved before they had lasting numbers: those are matched by their order.");
        initialize("This module is the Sketcher module.");  // register with Python
    }

    ~Module() override
    {}

private:
    Py::Object open(const Py::Tuple& args)
    {
        char* Name;
        if (!PyArg_ParseTuple(args.ptr(), "et", "utf-8", &Name)) {
            throw Py::Exception();
        }
        std::string EncodedName = std::string(Name);
        PyMem_Free(Name);

        // Base::Console().Log("Open in Part with %s",Name);
        Base::FileInfo file(EncodedName.c_str());

        // extract extension
        if (file.extension().empty()) {
            throw Py::RuntimeError("No file extension");
        }

        throw Py::RuntimeError("Unknown file extension");
        // return Py::None();
    }

    /// One state, as Python gave it: what holds the lists is kept alive
    struct Held
    {
        SketchDiff::State state;
        std::vector<Py::Object> owners;
    };

    static void readGeometry(PyObject* seq, std::vector<const Part::Geometry*>& out,
                             Held& held, const char* what)
    {
        if (!PySequence_Check(seq)) {
            throw Py::TypeError(std::string(what) + " must be a list of geometry");
        }
        Py::Sequence list(seq);
        for (int i = 0; i < static_cast<int>(list.size()); ++i) {
            Py::Object item = list[i];
            if (!PyObject_TypeCheck(item.ptr(), &Part::GeometryPy::Type)) {
                throw Py::TypeError(std::string(what) + " must be a list of geometry");
            }
            out.push_back(static_cast<Part::GeometryPy*>(item.ptr())->getGeometryPtr());
            held.owners.push_back(item);
        }
    }

    static void readState(PyObject* obj, Held& held)
    {
        if (PyObject_TypeCheck(obj, &SketchObjectPy::Type)) {
            auto sketch = static_cast<SketchObjectPy*>(obj)->getSketchObjectPtr();
            held.owners.emplace_back(obj);
            for (auto geo : sketch->Geometry.getValues()) {
                held.state.geometry.push_back(geo);
            }
            for (auto geo : sketch->ExternalGeo.getValues()) {
                held.state.external.push_back(geo);
            }
            for (auto c : sketch->Constraints.getValues()) {
                held.state.constraints.push_back(c);
            }
            return;
        }
        if (!PyTuple_Check(obj) || PyTuple_Size(obj) < 2 || PyTuple_Size(obj) > 3) {
            throw Py::TypeError("a state is a sketch, or a tuple (Geometry, Constraints) or "
                                "(Geometry, Constraints, ExternalGeo)");
        }
        readGeometry(PyTuple_GetItem(obj, 0), held.state.geometry, held, "Geometry");
        PyObject* cons = PyTuple_GetItem(obj, 1);
        if (!PySequence_Check(cons)) {
            throw Py::TypeError("Constraints must be a list of constraints");
        }
        Py::Sequence list(cons);
        for (int i = 0; i < static_cast<int>(list.size()); ++i) {
            Py::Object item = list[i];
            if (!PyObject_TypeCheck(item.ptr(), &ConstraintPy::Type)) {
                throw Py::TypeError("Constraints must be a list of constraints");
            }
            held.state.constraints.push_back(
                static_cast<ConstraintPy*>(item.ptr())->getConstraintPtr());
            held.owners.push_back(item);
        }
        if (PyTuple_Size(obj) == 3) {
            readGeometry(PyTuple_GetItem(obj, 2), held.state.external, held, "ExternalGeo");
        }
    }

    static Py::List items(const std::vector<SketchDiff::Item>& list)
    {
        Py::List out;
        for (const auto& item : list) {
            Py::Dict d;
            d.setItem("change", Py::String(SketchDiff::name(item.change)));
            d.setItem("id", Py::Long(item.id));
            d.setItem("before", Py::Long(item.before));
            d.setItem("after", Py::Long(item.after));
            Py::List what;
            for (const auto& w : item.what) {
                what.append(Py::String(w));
            }
            d.setItem("what", what);
            out.append(d);
        }
        return out;
    }

    Py::Object diffSketch(const Py::Tuple& args)
    {
        PyObject* before {};
        PyObject* after {};
        if (!PyArg_ParseTuple(args.ptr(), "OO", &before, &after)) {
            throw Py::Exception();
        }
        Held a;
        Held b;
        readState(before, a);
        readState(after, b);
        const SketchDiff::Result r = SketchDiff::compare(a.state, b.state);
        Py::Dict out;
        out.setItem("geometry", items(r.geometry));
        out.setItem("external", items(r.external));
        out.setItem("constraints", items(r.constraints));
        out.setItem("constraintsByOrder", Py::Boolean(r.constraintsByOrder));
        out.setItem("geometryByOrder", Py::Boolean(r.geometryByOrder));
        return out;
    }

    Py::Object insert(const Py::Tuple& args)
    {
        char* Name;
        const char* DocName;
        if (!PyArg_ParseTuple(args.ptr(), "ets", "utf-8", &Name, &DocName)) {
            throw Py::Exception();
        }
        std::string EncodedName = std::string(Name);
        PyMem_Free(Name);

        try {
            // Base::Console().Log("Insert in Part with %s",Name);
            Base::FileInfo file(EncodedName.c_str());

            // extract extension
            if (file.extension().empty()) {
                throw Py::RuntimeError("No file extension");
            }

            App::Document* pcDoc = App::GetApplication().getDocument(DocName);
            if (!pcDoc) {
                pcDoc = App::GetApplication().newDocument(DocName);
            }

            if (file.hasExtension("skf")) {
                Sketcher::SketchObjectSF* pcFeature = static_cast<Sketcher::SketchObjectSF*>(
                    pcDoc->addObject("Sketcher::SketchObjectSF", file.fileNamePure().c_str()));
                pcFeature->SketchFlatFile.setValue(EncodedName.c_str());

                pcDoc->recompute();
            }
            else {
                throw Py::RuntimeError("Unknown file extension");
            }
        }
        catch (const Base::Exception& e) {
            throw Py::RuntimeError(e.what());
        }
        return Py::None();
    }
};

/// @cond DOXERR
PyObject* initModule()
{
    return Base::Interpreter().addModule(new Module);
}
/// @endcond

}  // namespace Sketcher
