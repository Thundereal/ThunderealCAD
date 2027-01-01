/***************************************************************************
 *   Copyright (c) 2002 Jürgen Riegel <juergen.riegel@web.de>              *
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
#ifndef _PreComp_
# include <cstring>
# include <BRepPrimAPI_MakeBox.hxx>
# include <Precision.hxx>
#endif

#include <App/Document.h>
#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/Reader.h>

#include "FeaturePartBox.h"
#include "PrimitiveNames.h"


using namespace Part;

PROPERTY_SOURCE(Part::Box, Part::Primitive)


Box::Box()
{
    ADD_PROPERTY_TYPE(Length,(10.0f),"Box",App::Prop_None,"The length of the box");
    ADD_PROPERTY_TYPE(Width ,(10.0f),"Box",App::Prop_None,"The width of the box");
    ADD_PROPERTY_TYPE(Height,(10.0f),"Box",App::Prop_None,"The height of the box");
}

short Box::mustExecute() const
{
    if (Length.isTouched() ||
        Height.isTouched() ||
        Width.isTouched() )
        return 1;
    return Primitive::mustExecute();
}

App::DocumentObjectExecReturn *Box::execute()
{
    double L = Length.getValue();
    double W = Width.getValue();
    double H = Height.getValue();

    if (L < Precision::Confusion())
        return new App::DocumentObjectExecReturn(
            QT_TRANSLATE_NOOP("Exception", "Length of box too small"));

    if (W < Precision::Confusion())
        return new App::DocumentObjectExecReturn(
            QT_TRANSLATE_NOOP("Exception", "Width of box too small"));

    if (H < Precision::Confusion())
        return new App::DocumentObjectExecReturn(
            QT_TRANSLATE_NOOP("Exception", "Height of box too small"));

    try {
        // Build a box using the dimension attributes
        BRepPrimAPI_MakeBox mkBox(L, W, H);
        TopoDS_Shape ResultShape = mkBox.Shape();
        this->Shape.setValue(PrimitiveNames::named(ResultShape, PrimitiveNames::Kind::Box));
        return Primitive::execute();
    }
    catch (Standard_Failure& e) {
        return new App::DocumentObjectExecReturn(e.GetMessageString());
    }
}

/// The properties a box had in former versions: x, y, z and l, h, w, then an axis and a
/// location. As such a file is read
struct Box::Former
{
    bool location_xyz = false;
    bool location_axis = false;
    bool distance_lhw = false;
    App::PropertyDistance x,y,z;
    App::PropertyDistance l,w,h;
    App::PropertyVector Axis, Location;

    /// The one of that name; null for none
    App::Property* named(const char* name)
    {
        const std::string prop = name;
        if (prop == "l" || prop == "w" || prop == "h") {
            distance_lhw = true;
            // by mistake w was considered as height, and h as width
            return prop == "l" ? &l : prop == "w" ? &h : &w;
        }
        if (prop == "x" || prop == "y" || prop == "z") {
            location_xyz = true;
            return prop == "x" ? &x : prop == "y" ? &y : &z;
        }
        if (prop == "Axis" || prop == "Location") {
            location_axis = true;
            return prop == "Axis" ? &Axis : &Location;
        }
        return nullptr;
    }

    /// Whether the property is of the type that a file names, one from before the types
    /// had the name of their module too
    static bool isOf(const App::Property& prop, const char* TypeName)
    {
        const std::string type = prop.getTypeId().getName();
        return type == TypeName || type == std::string("App::") + TypeName;
    }
};

/**
 * This method was added for backward-compatibility. In former versions
 * of Box we had the properties x,y,z and l,h,w which have changed to
 * Location -- as replacement for x,y and z and Length, Height and Width.
 */
void Box::Restore(Base::XMLReader &reader)
{
    Former former;
    former.Axis.setValue(0.0f,0.0f,1.0f);
    _former = &former;
    struct Reading
    {
        Former*& former;
        ~Reading()
        {
            former = nullptr;
        }
    } reading {_former};
    Primitive::Restore(reader);

    if (former.distance_lhw) {
        this->Length.setValue(former.l.getValue());
        this->Height.setValue(former.h.getValue());
        this->Width.setValue(former.w.getValue());
    }

    Base::Placement plm;
    // for 0.7 releases or earlier
    if (former.location_xyz) {
        plm.setPosition(Base::Vector3d(former.x.getValue(),former.y.getValue(),
                                       former.z.getValue()));
        this->Placement.setValue(this->Placement.getValue() * plm);
        this->Shape.setStatus(App::Property::User1, true); // override the shape's location later on
    }
    // for 0.8 releases
    else if (former.location_axis) {
        Base::Vector3d d = former.Axis.getValue();
        Base::Vector3d p = former.Location.getValue();
        Base::Rotation rot(Base::Vector3d(0.0,0.0,1.0),
                           Base::Vector3d(d.x,d.y,d.z));
        plm.setRotation(rot);
        plm.setPosition(Base::Vector3d(p.x,p.y,p.z));
        this->Placement.setValue(this->Placement.getValue() * plm);
        this->Shape.setStatus(App::Property::User1, true); // override the shape's location later on
    }
}

void Box::handleChangedPropertyName(Base::XMLReader &reader, const char *TypeName,
                                    const char *PropName)
{
    App::Property* prop = _former ? _former->named(PropName) : nullptr;
    if (!prop) {
        Part::Primitive::handleChangedPropertyName(reader, TypeName, PropName);
    }
    else if (Former::isOf(*prop, TypeName)) {
        prop->Restore(reader);
    }
}

void Box::handleChangedPropertyType(Base::XMLReader &reader, const char *TypeName,
                                    App::Property *prop)
{
    // A length was a distance once, in files from before a type had its module's name
    if (_former && std::strcmp(TypeName, "PropertyDistance") == 0
        && (prop == &Length || prop == &Width || prop == &Height)) {
        _former->distance_lhw = true;
        (prop == &Length ? _former->l : prop == &Width ? _former->w : _former->h).Restore(reader);
        return;
    }
    Part::Primitive::handleChangedPropertyType(reader, TypeName, prop);
}

void Box::onChanged(const App::Property* prop)
{
    if (prop == &Length || prop == &Width || prop == &Height) {
        if (!isRestoring()) {
            App::DocumentObjectExecReturn *ret = recompute();
            delete ret;
        }
    }
    else if (prop == &this->Shape) {
        // see Box::Restore
        if (this->Shape.testStatus(App::Property::User1)) {
            this->Shape.setStatus(App::Property::User1, false);
            App::DocumentObjectExecReturn *ret = recompute();
            delete ret;
            return;
        }
    }
    Part::Primitive::onChanged(prop);
}
