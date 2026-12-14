/***************************************************************************
 *   Copyright (c) 2010 Werner Mayer <wmayer[at]users.sourceforge.net>     *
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
# include <memory>
# include <vector>
# include <Inventor/nodes/SoSeparator.h>
#endif
#include <Gui/ViewProviderBuilder.h>
#include <Mod/Part/App/PartFeature.h>

#include "ViewProviderPython.h"


using namespace PartGui;

PROPERTY_SOURCE(PartGui::ViewProviderCustom, PartGui::ViewProviderPart)

ViewProviderCustom::ViewProviderCustom() = default;

ViewProviderCustom::~ViewProviderCustom()
{
    // The children are this view provider's own (updateData): nothing else
    // knows them, so they go with it
    for (auto& it : propView) {
        delete it.second;
    }
}

void ViewProviderCustom::onChanged(const App::Property* prop)
{
    std::map<const App::Property*, Gui::ViewProvider*>::iterator it;
    for (it = propView.begin(); it != propView.end(); ++it) {
        App::Property* view = it->second->getPropertyByName(prop->getName());
        if (view) {
            App::Property* copy = prop->Copy();
            if (copy) {
                view->Paste(*copy);
                delete copy;
            }
        }
    }
    PartGui::ViewProviderPart::onChanged(prop);
}

void ViewProviderCustom::updateData(const App::Property* prop)
{
    if (prop->isDerivedFrom<App::PropertyComplexGeoData>()) {
        std::map<const App::Property*, Gui::ViewProvider*>::iterator it = propView.find(prop);
        if (it == propView.end()) {
            Gui::ViewProvider* view = Gui::ViewProviderBuilder::create(prop->getTypeId());
            if (view) {
                // A part of this view's drawing, not the object's view: what
                // it changes is no edit of the object -- in no transaction,
                // where its entry outlived an object created and removed in
                // one, and a commit read the dead owner -- and attaching it
                // does not set the object's Visibility from its own
                view->setStatus(Gui::SecondaryView, true);
                if (view->isDerivedFrom<Gui::ViewProviderDocumentObject>()) {
                    static_cast<Gui::ViewProviderDocumentObject*>(view)->attach(this->getObject());
                    static_cast<Gui::ViewProviderDocumentObject*>(view)->setDisplayMode(this->getActiveDisplayMode().c_str());
                }
                // What this view holds now, as onChanged() hands on each
                // change after: one made once a look was given starts from
                // it, not from its kind's defaults (register 418)
                handOn(view, false);
                propView[prop] = view;
                view->updateData(prop);
                this->getRoot()->addChild(view->getRoot());
                it = propView.find(prop);
            }
        }
        else {
            it->second->updateData(prop);
        }
        // A new shape is drawn by the view of it as its kind draws one,
        // and the object's looks follow the new shape's elements: taken
        // again here and handed on, as a view bound to the object takes
        // them in its own update of the shape
        if (it != propView.end() && appearanceStore()) {
            mirrorAppearance();
            handOn(it->second, true);
        }
    }
    else if (auto feat = appearanceStore()) {
        // The object's looks (docs/ShapeAppearanceDesign.md sec 14.6.3):
        // this view is the one bound to them, the views of its drawing are
        // not (appearanceStore()). Taken here, then handed on: not by
        // onChanged() alone, which a look written through ShapeAppearance
        // does not reach -- the list holds it already, and taking it back
        // from the object changes nothing to announce
        if (prop == &feat->ElementAppearance || prop == &feat->MapFaceColor
            || prop == &feat->MapLineColor || prop == &feat->MapPointColor
            || prop == &feat->MapTransparency || prop == &feat->ForceMapColors) {
            PartGui::ViewProviderPart::updateData(prop);
            for (auto& it : propView) {
                handOn(it.second, true);
            }
        }
    }
}

void ViewProviderCustom::handOn(Gui::ViewProvider* view, bool looksOnly)
{
    // The looks, as a view bound to the object's holds them: the colour
    // mapping first, then the faces' list, then ShapeColor and Transparency
    // -- its base under the names a view not bound remakes its colours by
    // (updateColors()), which the list alone does not -- then the edges'
    // and the vertices'
    static const char* const looks[] = {
        "MapFaceColor", "MapLineColor", "MapPointColor", "MapTransparency",
        "ForceMapColors", "ShapeAppearance", "ShapeColor", "Transparency",
        "LineColor", "LineMaterial", "LineColorArray", "PointColor",
        "PointMaterial", "PointColorArray"};
    auto copyOne = [view](App::Property* mineProp) {
        App::Property* theirs = view->getPropertyByName(mineProp->getName());
        if (!theirs || theirs->getTypeId() != mineProp->getTypeId()) {
            return;
        }
        std::unique_ptr<App::Property> copy(mineProp->Copy());
        if (copy) {
            theirs->Paste(*copy);
        }
    };
    if (looksOnly) {
        for (const char* name : looks) {
            if (App::Property* mineProp = getPropertyByName(name)) {
                copyOne(mineProp);
            }
        }
        // Its colour, said again: a view not bound draws its faces anew
        // from it (ViewProviderPartExt::onChanged(ShapeColor)), which the
        // list pasted alone did not make it do, and a colour it holds
        // already pastes as no change. A Part::CustomFeature given red
        // before its shape stayed in the default colour (register 418)
        if (App::Property* colour = view->getPropertyByName("ShapeColor")) {
            colour->touch();
        }
        return;
    }
    std::vector<App::Property*> mine;
    getPropertyList(mine);
    for (auto mineProp : mine) {
        copyOne(mineProp);
    }
}

// -----------------------------------------------------------------------

namespace Gui {
/// @cond DOXERR
PROPERTY_SOURCE_TEMPLATE(PartGui::ViewProviderPython, PartGui::ViewProviderPart)
/// @endcond

// explicit template instantiation
template class PartGuiExport ViewProviderFeaturePythonT<PartGui::ViewProviderPart>;

/// @cond DOXERR
PROPERTY_SOURCE_TEMPLATE(PartGui::ViewProviderCustomPython, PartGui::ViewProviderCustom)
/// @endcond

// explicit template instantiation
template class PartGuiExport ViewProviderFeaturePythonT<PartGui::ViewProviderCustom>;
}

