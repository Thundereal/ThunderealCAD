// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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

#include <App/Document.h>

#include "TolerancedFeature.h"

using namespace PMI;

PROPERTY_SOURCE(PMI::TolerancedFeature, PMI::Annotation)

TolerancedFeature::TolerancedFeature()
    : _reference(this, {References, Kind, Shape, SavedGeometry, SavedNames, Condition,
                        ConditionMessage})
{
    ADD_PROPERTY_TYPE(References, (nullptr), "PMI", App::Prop_None,
                      "The faces of the part this feature is");
    // Refers, as the set's Part does: claims nothing
    References.setReferOnly(true);
    ADD_PROPERTY_TYPE(Kind, (0L), "PMI", App::Prop_None,
                      "Integral: the faces; Axis, CentrePlane, CentrePoint, Apex: the exact "
                      "element derived from them; Group: several faces as one; AllAround, "
                      "Between: a restricted feature; WholePart: the part, all its faces, "
                      "none named");
    Kind.setEnums(ElementReference::KindEnums);
    // Shape, IsSize and Condition are not outputs: a dimension or a datum on
    // this feature is recomputed only when one of them changes (with
    // OptimizeRecompute a link sees an object's non-output revision only,
    // docs/InputProperties.md sec 2)
    ADD_PROPERTY_TYPE(Shape, (TopoDS_Shape()), "PMI",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Transient),
                      "The faces, or the element derived from them");
    ADD_PROPERTY_TYPE(SavedGeometry, (TopoDS_Shape()), "PMI",
                      App::PropertyType(App::Prop_Output | App::Prop_ReadOnly | App::Prop_Hidden),
                      "The faces as last resolved");
    ADD_PROPERTY_TYPE(SavedNames, (), "PMI",
                      App::PropertyType(App::Prop_Output | App::Prop_ReadOnly | App::Prop_Hidden),
                      "The faces' mapped names as last resolved");
    ADD_PROPERTY_TYPE(IsSize, (false), "PMI", App::Prop_ReadOnly,
                      "Whether it is a feature of size: a cylinder, a sphere, two opposed planes");
}

const ElementReference* TolerancedFeature::referenceOf(const App::DocumentObject* obj)
{
    auto feature = freecad_cast<const TolerancedFeature*>(obj);
    return feature ? &feature->_reference : nullptr;
}

App::DocumentObjectExecReturn* TolerancedFeature::execute()
{
    if (_reference.resolve() && IsSize.getValue() != _reference.isSize()) {
        IsSize.setValue(_reference.isSize());
    }
    return App::DocumentObject::StdReturn;
}

void TolerancedFeature::onDocumentRestored()
{
    Annotation::onDocumentRestored();
    // Shape is not saved: made again from what was saved, so the check and
    // the dimensions have their geometry before the first recompute
    deriveFromSaved(false);
}

void TolerancedFeature::onChanged(const App::Property* prop)
{
    if (prop == &SavedGeometry && getDocument() && getDocument()->isPerformingTransaction()) {
        setStatus(App::PendingTransactionUpdate, true);
    }
    Annotation::onChanged(prop);
}

void TolerancedFeature::onUndoRedoFinished()
{
    Annotation::onUndoRedoFinished();
    // The part is as it was, and nothing is recomputed for it: a dimension
    // edited next was measured on the faces of the change undone
    deriveFromSaved(true);
}

void TolerancedFeature::deriveFromSaved(bool kept)
{
    bool touched = isTouched();
    _reference.deriveFromSaved(kept);
    if (!kept && IsSize.getValue() != _reference.isSize()) {
        IsSize.setValue(_reference.isSize());
    }
    if (!touched) {
        purgeTouched();
    }
}
