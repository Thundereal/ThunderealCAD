/***************************************************************************
 *   Copyright (c) 2022 FreeCAD Developers                                 *
 *   Author: Ajinkya Dahale <dahale.a.p@gmail.com>                         *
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


#include <Gui/Application.h>
#include "Mod/Fem/App/FemConstraint.h"
#include <Mod/Part/App/PartFeature.h>
#include <Mod/Part/Gui/ReferenceHighlighter.h>
#include <Mod/Part/Gui/ViewProvider.h>

#include "TaskFemConstraintOnBoundary.h"
#include "ViewProviderFemConstraintOnBoundary.h"


using namespace FemGui;

PROPERTY_SOURCE(FemGui::ViewProviderFemConstraintOnBoundary, FemGui::ViewProviderFemConstraint)

ViewProviderFemConstraintOnBoundary::ViewProviderFemConstraintOnBoundary() = default;

ViewProviderFemConstraintOnBoundary::~ViewProviderFemConstraintOnBoundary() = default;

namespace
{
PartGui::ViewProviderPart* partView(App::DocumentObject* obj)
{
    return dynamic_cast<PartGui::ViewProviderPart*>(
        Gui::Application::Instance->getViewProvider(obj)
    );
}
}  // namespace

void ViewProviderFemConstraintOnBoundary::highlightReferences(const bool on)
{
    // Drawn in the view, and not written to the part's colours: written there,
    // the tint was a step of Undo's, came back with an Undo of what was picked
    // while the panel was up, and was saved with the document (register 1192)
    for (const auto& part : tinted) {
        if (auto vp = partView(part.getObject())) {
            vp->unsetHighlightedPoints();
            vp->unsetHighlightedEdges();
            vp->unsetHighlightedFaces();
        }
    }
    tinted.clear();

    auto pcConstraint = this->getObject<Fem::Constraint>();
    if (!on || !pcConstraint) {
        return;
    }

    for (const auto& [obj, subs] : pcConstraint->References.getSubListValues()) {
        auto base = dynamic_cast<Part::Feature*>(obj);
        auto vp = partView(obj);
        if (!base || !vp || subs.empty()) {
            continue;
        }

        // The elements are of one kind, as the panels see to it
        auto isKind = [&first = subs[0]](const char* kind) {
            return first.find(kind) != std::string::npos;
        };
        auto highlighter = [&base = *base, vp](const std::vector<Base::Color>& colors) {
            return PartGui::ReferenceHighlighter(
                base.Shape.getValue(),
                colors.empty() ? vp->ShapeAppearance.getDiffuseColor() : colors[0]
            );
        };
        if (isKind("Vertex")) {
            std::vector<Base::Color> colors = vp->PointColorArray.getValues();
            highlighter(colors).getVertexColors(subs, colors);
            vp->setHighlightedPoints(colors);
        }
        else if (isKind("Edge")) {
            std::vector<Base::Color> colors = vp->LineColorArray.getValues();
            highlighter(colors).getEdgeColors(subs, colors);
            vp->setHighlightedEdges(colors);
        }
        else if (isKind("Face")) {
            std::vector<Base::Color> colors = vp->ShapeAppearance.getDiffuseColors();
            highlighter(colors).getFaceColors(subs, colors);
            vp->setHighlightedFaces(colors);
        }
        else {
            continue;
        }
        tinted.insert(App::DocumentObjectT(obj));
    }
}
