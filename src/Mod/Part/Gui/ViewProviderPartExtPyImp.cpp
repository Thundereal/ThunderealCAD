/****************************************************************************
 *   Copyright (c) 2018 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of the FreeCAD CAx development system.               *
 *                                                                          *
 *   This library is free software; you can redistribute it and/or          *
 *   modify it under the terms of the GNU Library General Public            *
 *   License as published by the Free Software Foundation; either           *
 *   version 2 of the License, or (at your option) any later version.       *
 *                                                                          *
 *   This library  is distributed in the hope that it will be useful,       *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of         *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          *
 *   GNU Library General Public License for more details.                   *
 *                                                                          *
 *   You should have received a copy of the GNU Library General Public      *
 *   License along with this library; see the file COPYING.LIB. If not,     *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,          *
 *   Suite 330, Boston, MA  02111-1307, USA                                 *
 *                                                                          *
 ****************************************************************************/

#include "PreCompiled.h"

#include <App/DocumentPy.h>
#include "PreMesh.h"
#include "MeshLevelSource.h"
#include "ViewProviderExt.h"

// inclusion of the generated files (generated out of ViewProviderPartExtPy.xml)
#include "ViewProviderPartExtPy.h"
#include "ViewProviderPartExtPy.cpp"

using namespace PartGui;

// returns a string which represent the object e.g. when printed in python
std::string ViewProviderPartExtPy::representation(void) const
{
    return std::string("<Part::ViewProvider>");
}

PyObject *ViewProviderPartExtPy::getCustomAttributes(const char* ) const
{
    return 0;
}

int ViewProviderPartExtPy::setCustomAttributes(const char* , PyObject *)
{
    return 0;
}

PyObject *ViewProviderPartExtPy::mapShapeColors(PyObject *args) {
    PyObject *pyDoc = Py_None;
    if(!PyArg_ParseTuple(args, "|O!", &App::DocumentPy::Type,&pyDoc))
        return 0;
    auto vp = getViewProviderPartExtPtr();
    App::Document *doc = 0;
    if(pyDoc!=Py_None)
        doc = static_cast<App::DocumentPy*>(pyDoc)->getDocumentPtr();
    vp->updateColors(doc,true);
    Py_Return;
}

PyObject *ViewProviderPartExtPy::getLevelJobStats(PyObject *args) const
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    const PartGui::LevelJobStats stats = PartGui::levelJobStats();
    Py::Dict dict;
    dict.setItem("started", Py::Long(static_cast<long>(stats.started)));
    dict.setItem("dropped", Py::Long(static_cast<long>(stats.dropped)));
    dict.setItem("refused", Py::Long(static_cast<long>(stats.refused)));
    dict.setItem("adopted", Py::Long(static_cast<long>(stats.adopted)));
    dict.setItem("landed", Py::Long(static_cast<long>(stats.landed)));
    dict.setItem("waiting", Py::Long(static_cast<long>(stats.waiting)));
    return Py::new_reference_to(dict);
}

PyObject *ViewProviderPartExtPy::getDrawnColors(PyObject *args) const {
    if(!PyArg_ParseTuple(args, ""))
        return 0;
    std::map<std::string, std::vector<App::Color>> colors;
    getViewProviderPartExtPtr()->getDrawnColors(colors);
    Py::Dict dict;
    for(const auto &v : colors) {
        Py::List list;
        for(const App::Color &c : v.second) {
            Py::Tuple color(4);
            color.setItem(0, Py::Float(c.r));
            color.setItem(1, Py::Float(c.g));
            color.setItem(2, Py::Float(c.b));
            color.setItem(3, Py::Float(c.a));
            list.append(color);
        }
        dict.setItem(v.first.c_str(), list);
    }
    return Py::new_reference_to(dict);
}

PyObject* ViewProviderPartExtPy::isRebuildPending(PyObject* args) const
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    return Py::new_reference_to(Py::Boolean(getViewProviderPartExtPtr()->isRebuildPending()));
}

PyObject* ViewProviderPartExtPy::getRebuildPendingStage(PyObject* args) const
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    return Py::new_reference_to(
        Py::String(getViewProviderPartExtPtr()->rebuildPendingStage()));
}

PyObject* ViewProviderPartExtPy::getPreMeshPartsWalks(PyObject* args) const
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    return Py::new_reference_to(Py::Long(static_cast<long>(PartGui::preMeshPartsWalks())));
}

PyObject* ViewProviderPartExtPy::leafClaimOrder(PyObject* args)
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    PY_TRY
    {
        const auto order = getViewProviderPartExtPtr()->leafClaimOrder();
        Py::List list;
        for (const auto& [faces, onScreen, instances] : order) {
            list.append(Py::TupleN(Py::Long(faces), Py::Boolean(onScreen), Py::Long(instances)));
        }
        return Py::new_reference_to(list);
    }
    PY_CATCH
}

PyObject *ViewProviderPartExtPy::enableFullSelectionHighlight(PyObject *args) {
    PyObject *face = Py_True;
    PyObject *line = Py_True;
    PyObject *point = Py_True;
    if(!PyArg_ParseTuple(args, "|OOO", &face, &line, &point))
        return 0;

    getViewProviderPartExtPtr()->enableFullSelectionHighlight(
            PyObject_IsTrue(face), PyObject_IsTrue(line), PyObject_IsTrue(point));
    Py_Return;
}

Py::Dict ViewProviderPartExtPy::getElementColors() const {
    auto *vp = getViewProviderPartExtPtr();
    Py::Dict dict;
    for(auto &v : vp->getElementColors()) {
        Py::TupleN color(Py::Float(v.second.r),Py::Float(v.second.g),
                Py::Float(v.second.b),Py::Float(v.second.a));
        dict[Py::String(v.first)] = color;
    }
    return dict;
}

void ViewProviderPartExtPy::setElementColors(Py::Dict dict) {
    auto *vp = getViewProviderPartExtPtr();
    std::map<std::string,App::Color> info;
    // PyDict_Next and not Py::Dict's iterators, which make the list of the
    // keys again at every step
    PyObject *key = nullptr;
    PyObject *value = nullptr;
    Py_ssize_t pos = 0;
    App::PropertyColor prop;
    while(PyDict_Next(dict.ptr(), &pos, &key, &value)) {
        if(!PyUnicode_Check(key))
            throw Py::TypeError("expect the key to be string");
        try {
            prop.setPyObject(value);
        }catch(Base::Exception &e) {
            if(dynamic_cast<Base::TypeError*>(&e))
                throw Py::TypeError(e.what());
            throw Py::RuntimeError(e.what());
        }
        info.emplace(Py::String(key).as_string(),prop.getValue());
    }
    vp->setElementColors(info);
}

Py::String ViewProviderPartExtPy::getShapePropertyName() const {
    return Py::String(getViewProviderPartExtPtr()->getShapePropertyName());
}

void ViewProviderPartExtPy::setShapePropertyName(Py::String name) {
    getViewProviderPartExtPtr()->setShapePropertyName(name.as_string().c_str());
}
