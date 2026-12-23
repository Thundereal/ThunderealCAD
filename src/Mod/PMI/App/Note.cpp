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

#include "Note.h"
#include "TolerancedFeature.h"

using namespace PMI;

PROPERTY_SOURCE(PMI::Note, PMI::Callout)

Note::Note()
    : Side(this)
{
    ADD_PROPERTY_TYPE(Text, (), "PMI", App::Prop_None, "The note's lines");
    ADD_PROPERTY_TYPE(Flag, (0), "PMI", App::Prop_None, "A flag note's number; 0 for a plain note");
    PMI_ADD_REFERENCE_SIDE(Side, "References", "ReferenceKind", "ReferenceShape",
                           "SavedGeometry", "SavedNames", "ReferenceCondition",
                           "ReferenceMessage",
                           "The faces, edges or points of the part the note is about; its leader "
                           "points there. Empty for a note about the whole drawing. A missing "
                           "one is kept and shown in red until picked again.");
    ADD_PROPERTY_TYPE(Feature, (nullptr), "PMI",
                      App::PropertyType(App::Prop_Hidden | App::Prop_NoPersist),
                      "Older files only: the Feature object it was on.");
}

const ElementReference* Note::calloutReference() const
{
    return Side.get();
}

App::DocumentObjectExecReturn* Note::execute()
{
    resolveReferences();
    updatePresentation();
    if (!setStateOfReferences()) {
        setState(Ok);
    }
    return App::DocumentObject::StdReturn;
}
