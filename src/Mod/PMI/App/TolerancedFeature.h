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

#ifndef PMI_TOLERANCEDFEATURE_H
#define PMI_TOLERANCEDFEATURE_H

#include <App/PropertyLinks.h>
#include <App/PropertyStandard.h>
#include <Mod/Part/App/PropertyTopoShape.h>

#include "Annotation.h"
#include "ElementReference.h"

namespace PMI
{

/** The faces annotations are about, as an object of the document they share
 * (docs/GDandT.md sec 4.2). What finds and derives them is its reference().
 */
class PMIExport TolerancedFeature: public Annotation
{
    PROPERTY_HEADER_WITH_OVERRIDE(PMI::TolerancedFeature);

public:
    TolerancedFeature();

    const char* getViewProviderName() const override
    {
        return "PMIGui::ViewProviderFeature";
    }

    App::PropertyLinkSubList References;
    App::PropertyEnumeration Kind;
    /// The faces resolved, or the derived axis / plane / point
    Part::PropertyPartShape Shape;
    /// The faces as last resolved
    Part::PropertyPartShape SavedGeometry;
    /// The mapped names of the faces as last resolved
    App::PropertyStringList SavedNames;
    /// A feature of size: a cylinder, a sphere, two opposed planes
    App::PropertyBool IsSize;

    const ElementReference& reference() const
    {
        return _reference;
    }
    /// The reference of \a obj if it is a toleranced feature, else null
    static const ElementReference* referenceOf(const App::DocumentObject* obj);

    App::DocumentObjectExecReturn* execute() override;

protected:
    void onDocumentRestored() override;
    void onChanged(const App::Property* prop) override;
    void onUndoRedoFinished() override;

private:
    /// The reference made again of what it has saved, as ElementReference::
    /// deriveFromSaved(); IsSize too unless \a kept
    void deriveFromSaved(bool kept);

    ElementReference _reference;
};

}  // namespace PMI

#endif  // PMI_TOLERANCEDFEATURE_H
