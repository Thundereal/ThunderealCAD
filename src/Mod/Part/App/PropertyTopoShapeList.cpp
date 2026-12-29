/***************************************************************************
 *   Copyright (c) 2023 WandererFan <wandererfan@gmail.com>                *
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

#include <BRepBuilderAPI_Copy.hxx>

#include <Base/Console.h>
#include <Base/Reader.h>
#include <Base/Stream.h>
#include <Base/Writer.h>

#include "TopoShapePy.h"

#include "PropertyTopoShapeList.h"

using namespace App;
using namespace Base;
using namespace std;
using namespace Part;


//**************************************************************************
// PropertyTopoShapeList
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TYPESYSTEM_SOURCE(Part::PropertyTopoShapeList, App::PropertyLists)

//**************************************************************************
// Construction/Destruction

PropertyTopoShapeList::PropertyTopoShapeList() = default;

PropertyTopoShapeList::~PropertyTopoShapeList() = default;

void PropertyTopoShapeList::setSize(int newSize)
{
    if (newSize == static_cast<int>(_lValueList.size()))
        return;
    aboutToSetValue();
    _lValueList.resize(newSize);
    hasSetValue();
}

int PropertyTopoShapeList::getSize() const
{
    return static_cast<int>(_lValueList.size());
}

// this version of setValue is for the ADD_PROPERTY_TYPE macro to use when creating a
// new PropertyTopoShapeList.  In other list properties that use pointers (instead of
// references) a nullptr is passed to setValue to initialize the empty list, but we can
// not do that with references.
void PropertyTopoShapeList::setValue()
{
    // aboutToSetValue() and hasSetValue() are called in clear() so don't need
    // to be called here.
    clear();
}

void PropertyTopoShapeList::setValue(const TopoShape &ts)
{
    aboutToSetValue();
    _lValueList.resize(1);
    _lValueList[0] = ts;
    hasSetValue();
}

void PropertyTopoShapeList::setValues(const std::vector<TopoShape>& lValue)
{
    aboutToSetValue();
    _lValueList.resize(lValue.size());
    for (unsigned int i = 0; i < lValue.size(); i++) {
        _lValueList[i] = lValue[i];
    }
    hasSetValue();
}

// clean out the list
void PropertyTopoShapeList::clear()
{
    aboutToSetValue();
    _lValueList.clear();
    _lValueList.resize(0);
    hasSetValue();

}

// populate the lists with the TopoShapes that have now finished restoring
void PropertyTopoShapeList::afterRestore()
{
    if (!_restoring) {
        // Nothing was read for it, as where a document is finished a second
        // time: there is none of it below, and the list is what it was
        App::PropertyLists::afterRestore();
        return;
    }
    _restoring = false;
    auto lost = _lostShapes;
    aboutToSetValue();
    _lValueList.clear();
    for (auto& entry : m_restorePointers) {
        _lValueList.push_back(*entry);
    }
    hasSetValue();

    setLostShapes(std::move(lost));

    m_restorePointers.clear();
    m_restoreFiles.clear();
    App::PropertyLists::afterRestore();
}

void PropertyTopoShapeList::aboutToSetValue()
{
    App::PropertyLists::aboutToSetValue();
    _lostShapes.clear();
}

void PropertyTopoShapeList::setLostShapes(std::map<int, Base::LostDocFile> &&files)
{
    _lostShapes = std::move(files);
    setLostDocFile(_lostShapes.empty() ? Base::LostDocFile() : _lostShapes.begin()->second);
}

void PropertyTopoShapeList::docFileNotThere(const Base::LostDocFile &file)
{
    const int index = restoredIndex(file.name);
    if (index < 0)
        return;
    // What was made of a damaged file is not the shape
    m_restorePointers[index] = std::make_shared<TopoShape>();
    auto lost = _lostShapes;
    lost[index] = file;
    setLostShapes(std::move(lost));
}

void PropertyTopoShapeList::takeLostDocFile(const App::Property &from)
{
    auto other = Base::freecad_dynamic_cast<const PropertyTopoShapeList>(&from);
    setLostShapes(other ? std::map<int, Base::LostDocFile>(other->_lostShapes)
                        : std::map<int, Base::LostDocFile>());
}

PyObject *PropertyTopoShapeList::getPyObject()
{
    PyObject* list = PyList_New(getSize());
    for (int i = 0; i < getSize(); i++)
        PyList_SetItem( list, i, _lValueList[i].getPyObject());
    return list;
}

void PropertyTopoShapeList::setPyObject(PyObject *value)
{
    if (PySequence_Check(value)) {
        Py_ssize_t nSize = PySequence_Size(value);
        std::vector<TopoShape> values;
        values.resize(nSize);

        for (Py_ssize_t i=0; i < nSize; ++i) {
            PyObject* item = PySequence_GetItem(value, i);
            if (!PyObject_TypeCheck(item, &(TopoShapePy::Type))) {
                std::string error = std::string("types in list must be 'Shape', not ");
                error += item->ob_type->tp_name;
                THROWM(Base::TypeError, error)
            }

            values[i] = *static_cast<TopoShapePy*>(item)->getTopoShapePtr();
        }
        setValues(values);
    }
    else if (PyObject_TypeCheck(value, &(TopoShapePy::Type))) {
        TopoShapePy  *pcObject = static_cast<TopoShapePy*>(value);
        setValue(*pcObject->getTopoShapePtr());
   }
    else {
        std::string error = std::string("type must be 'Shape' or list of 'Shape', not ");
        error += value->ob_type->tp_name;
        THROWM(Base::TypeError, error)
    }
}

void PropertyTopoShapeList::Save(Writer &writer) const
{
    writer.Stream() << writer.ind() << "<ShapeList count=\"" << getSize() <<"\">" << endl;
    writer.incInd();
    for (int i = 0; i < getSize(); i++) {
        bool binary = writer.getMode("BinaryBrep");
        writer.Stream() << writer.ind() << "<TopoShape";
        auto lost = _lostShapes.find(i);
        if (lost != _lostShapes.end()) {
            // Not the null shape it reads as: what there is of its file
            writer.Stream() << " file=\""
                            << writer.addLostFile(getFileName(binary ? ".bin" : ".brp"),
                                                  lost->second)
                            << "\"/>\n";
        } else if(!writer.isForceXML()) {
            //See SaveDocFile(), RestoreDocFile()
            // add a filename to the writer's list.  Each file on the list is eventually
            // processed by SaveDocFile().
            std::string ext(".");
            ext += std::to_string(i);
            if (binary) {
                ext += ".bin";
            } else {
                ext += ".brp";
            }
            writer.Stream() << writer.ind() << " file=\""
                            << writer.addWholeFile(getFileName(ext.c_str()).c_str(), this)
                            << "\"/>\n";
        } else if(binary) {
            writer.Stream() << " binary=\"1\">\n";
            _lValueList[i].exportBinary(writer.beginBase64Stream());
            writer.endCharStream() <<  writer.ind() << "</TopoShape>\n";
        } else {
            writer.Stream() << " brep=\"1\">\n";
            _lValueList[i].exportBrep(writer.beginCharStream()<<'\n');
            writer.endCharStream() << '\n' << writer.ind() << "</TopoShape>\n";
        }
    }
    writer.decInd();
    writer.Stream() << writer.ind() << "</ShapeList>" << endl ;
}

void PropertyTopoShapeList::SaveDocFile(Base::Writer &writer) const
{
    Base::FileInfo finfo(writer.getCurrentFileName());
    bool binary = finfo.hasExtension("bin");
    int index = atoi(Base::FileInfo(finfo.fileNamePure()).extension().c_str());
    if (index < 0 || index >= static_cast<int>(_lValueList.size()))
        return;

    const TopoShape &shape = _lValueList[index];
    if (binary) {
        shape.exportBinary(writer.Stream());
    } else {
        shape.exportBrep(writer.Stream());
    }
}

void PropertyTopoShapeList::Restore(Base::XMLReader &reader)
{
    reader.readElement("ShapeList");
    int count = reader.getAttributeAsInteger("count");
    _restoring = true;
    m_restorePointers.clear();      // just in case
    m_restorePointers.reserve(Base::roomFor(count));
    m_restoreFiles.clear();
    _lostShapes.clear();
    for (int i = 0; i < count; i++) {
        auto newShape = std::make_shared<TopoShape>();
        reader.readElement("TopoShape");
        // Asked for rather than read outright: Save() writes `file=` only when
        // the shapes go out as archive members, and a project the writer is
        // carrying inside its XML -- which is every directory project, they
        // set ForceXML -- has the geometry right here instead. Reading the
        // attribute unconditionally threw on exactly those, and the property
        // was then restored empty.
        if (reader.hasAttribute("file")) {
            std::string file (reader.getAttribute("file") );
            if (!file.empty()) {
                reader.addFile(file.c_str(),this);
                // by its own name: a directory project hands the reader the
                // folder it is in too
                m_restoreFiles[Base::FileInfo(file).fileName()] = i;
            }
        } else if(reader.getAttributeAsInteger("binary","")) {
            newShape->importBinary(reader.beginBase64Stream());
        } else if(reader.getAttributeAsInteger("brep","")) {
            newShape->importBrep(reader.beginCharStream());
        }
        m_restorePointers.push_back(newShape);
        // Closes the character stream the two branches above opened, which is
        // what lets the next element be read at all. Harmless on the `file=`
        // form, whose element is self-closing.
        reader.readEndElement("TopoShape");
    }
    reader.readEndElement("ShapeList");
}

int PropertyTopoShapeList::restoredIndex(const std::string& name) const
{
    Base::FileInfo finfo(name);
    // The entry the file was named for in Restore. Not read from the name
    // alone: `<object>.<property>.<index>.<ext>` as Save writes it, but a
    // version of the document read by a worker names each file by its content
    // as well, `<object>.<property>.<index>.<hash>.<ext>`, whose hash the
    // number was read from -- each entry out of range, restored null
    // (docs/WorkerProcess.md sec 46)
    int index = -1;
    auto known = m_restoreFiles.find(finfo.fileName());
    if (known != m_restoreFiles.end()) {
        index = known->second;
    }
    else {
        index = atoi(Base::FileInfo(finfo.fileNamePure()).extension().c_str());
    }
    return index < static_cast<int>(m_restorePointers.size()) ? index : -1;
}

void PropertyTopoShapeList::RestoreDocFile(Base::Reader& reader)
{
    const bool binary = Base::FileInfo(reader.getFileName()).hasExtension("bin");
    const int index = restoredIndex(reader.getFileName());
    if (index < 0)
        return;
    if (binary) {
        m_restorePointers[index]->importBinary(reader);
    } else {
        m_restorePointers[index]->importBrep(reader);
    }
}

App::Property *PropertyTopoShapeList::Copy() const
{
    PropertyTopoShapeList *p = new PropertyTopoShapeList();
    std::vector<TopoShape> copiedShapes;
    for (auto& shape : _lValueList) {
        // a null entry is a value of the list (a TechDraw dimension keeps one
        // for a reference with no geometry), which BRepBuilderAPI_Copy throws
        // Standard_NullObject over (docs/WorkerProcess.md sec 46)
        if (shape.getShape().IsNull()) {
            copiedShapes.emplace_back();
            continue;
        }
        BRepBuilderAPI_Copy copy(shape.getShape());
        copiedShapes.emplace_back(copy.Shape());
    }
    p->setValues(copiedShapes);
    return p;
}

void PropertyTopoShapeList::Paste(const Property &from)
{
    const PropertyTopoShapeList& FromList = dynamic_cast<const PropertyTopoShapeList&>(from);
    setValues(FromList._lValueList);
}

unsigned int PropertyTopoShapeList::getMemSize() const
{
    int size = sizeof(PropertyTopoShapeList);
    for (int i = 0; i < getSize(); i++)
        size += _lValueList[i].getMemSize();
    return size;
}

bool PropertyTopoShapeList::isSame(const App::Property &_other) const
{
    if(!_other.isDerivedFrom(PropertyTopoShapeList::getClassTypeId()))
        return false;
    const auto &other = static_cast<const PropertyTopoShapeList&>(_other);
    if (other.getSize() != getSize())
        return false;
    for (int i=0, count=getSize(); i<count; ++i) {
        if (!_lValueList[i].isSame(other._lValueList[i]))
            return false;
    }
    return true;
}
