/***************************************************************************
 *   Copyright (c) 2015 Eivind Kvedalen <eivind@kvedalen.name>             *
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

#include "PropertySheet.h"
// inclusion of the generated files (generated out of PropertySheetPy.xml)
// clang-format off
#include "PropertySheetPy.h"
#include "PropertySheetPy.cpp"
// clang-format on


using namespace Spreadsheet;

namespace {

/// cells["A1"]: past the generated code, which would ask whether the sheet is
/// still there (Base::releasePythonTwin)
PyObject* subscript(PyObject* o, PyObject* key)
{
    auto cells = static_cast<PropertySheetPy*>(o);
    if (!cells->isValid()) {
        PyErr_SetString(PyExc_ReferenceError,
                        "The sheet these cells belong to is deleted");
        return nullptr;
    }
    return cells->getPropertySheetPtr()->getPyValue(key);
}

} // namespace

struct PropertySheetPyInit {

    PyMappingMethods methods;

    PropertySheetPyInit() {
        methods.mp_length = 0;
        methods.mp_ass_subscript = 0;
        methods.mp_subscript = subscript;

        PropertySheetPy::Type.tp_as_mapping = &methods;
    }
};

static PropertySheetPyInit _PropertySheetPyInit;

// returns a string which represents the object e.g. when printed in python
std::string PropertySheetPy::representation() const
{
    return {"<PropertySheet object>"};
}

PyObject* PropertySheetPy::PyMake(struct _typeobject*, PyObject*, PyObject*)  // Python wrapper
{
    // create a new instance of PropertySheetPy and the Twin object
    return new PropertySheetPy(new PropertySheet);
}

// constructor method
int PropertySheetPy::PyInit(PyObject* /*args*/, PyObject* /*kwd*/)
{
    return 0;
}

PyObject* PropertySheetPy::mapping_subscript(PyObject* o, PyObject* key)
{
    return subscript(o, key);
}

PyObject* PropertySheetPy::getCustomAttributes(const char* /*attr*/) const
{
    return nullptr;
}

int PropertySheetPy::setCustomAttributes(const char* /*attr*/, PyObject* /*obj*/)
{
    return 0;
}
