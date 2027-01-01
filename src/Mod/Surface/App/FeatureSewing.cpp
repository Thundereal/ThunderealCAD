/***************************************************************************
 *   Copyright (c) 2014 Nathan Miller <Nathan.A.Mill[at]gmail.com>         *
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
#include <algorithm>

#include <BRepBuilderAPI_Sewing.hxx>
#include <BRep_Tool.hxx>
#include <TopExp_Explorer.hxx>
#include <Precision.hxx>
#include <TopoDS.hxx>
#endif

#include <App/Document.h>
#include "FeatureSewing.h"


using namespace Surface;

PROPERTY_SOURCE(Surface::Sewing, Part::Feature)

// Initial values

Sewing::Sewing()
{
    ADD_PROPERTY_TYPE(ShapeList, (nullptr, ""), "Sewing", App::Prop_None, "Input shapes");
    // a thousandth of a millimetre: surfaces built on one curve meet within
    // their fit (a network's is 1e-4 by default), not to Precision::Confusion,
    // and under it a network and a side lofted from its edge stayed apart.
    // A file keeps the tolerance it was saved with.
    ADD_PROPERTY_TYPE(Tolerance,
                      (1e-3),
                      "Sewing",
                      App::Prop_None,
                      "Sewing tolerance: edges closer than this are joined");
    ADD_PROPERTY_TYPE(SewingOption, (true), "Sewing", App::Prop_None, "Sewing option");
    ADD_PROPERTY_TYPE(DegenerateShape,
                      (true),
                      "Sewing",
                      App::Prop_None,
                      "Analysis of degenerated shapes");
    ADD_PROPERTY_TYPE(CutFreeEdges, (true), "Sewing", App::Prop_None, "Cutting of free edges");
    ADD_PROPERTY_TYPE(Nonmanifold, (false), "Sewing", App::Prop_None, "Non-manifold processing");
    ADD_PROPERTY_TYPE(FreeEdges,
                      (0),
                      "Sewing",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Output),
                      "Edges left unsewn: boundaries, or gaps wider than the tolerance");
    ADD_PROPERTY_TYPE(MaxGap,
                      (0.0),
                      "Sewing",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Output),
                      "The largest gap closed: sewing raises an edge's tolerance to it");

    ShapeList.setScope(App::LinkScope::Global);
}

short Sewing::mustExecute() const
{
    if (ShapeList.isTouched() || Tolerance.isTouched() || SewingOption.isTouched()
        || DegenerateShape.isTouched() || CutFreeEdges.isTouched() || Nonmanifold.isTouched()) {
        return 1;
    }
    return 0;
}

App::DocumentObjectExecReturn* Sewing::execute()
{
    // Assign Variables
    double atol = Tolerance.getValue();
    bool opt1 = SewingOption.getValue();
    bool opt2 = DegenerateShape.getValue();
    bool opt3 = CutFreeEdges.getValue();
    bool opt4 = Nonmanifold.getValue();

    try {
        BRepBuilderAPI_Sewing builder(atol, opt1, opt2, opt3, opt4);

        std::vector<Part::TopoShape> sources;
        std::vector<App::PropertyLinkSubList::SubSet> subset = ShapeList.getSubListValues();
        for (const auto& it : subset) {
            // the subset has the documentobject and the element name which belongs to it,
            // in our case for example the cube object and the "Edge1" string
            if (it.first->isDerivedFrom<Part::Feature>()) {
                // we want only the subshape which is linked, with its name
                for (const auto& jt : it.second) {
                    sources.push_back(Part::Feature::getTopoShape(it.first,
                                                                  jt.c_str(),
                                                                  /*needSubElement*/ true));
                    builder.Add(sources.back().getShape());
                }
            }
            else {
                throw Standard_Failure("Shape item not from Part::Feature");
            }
        }

        builder.Perform();  // Perform Sewing

        if (builder.SewedShape().IsNull()) {
            return new App::DocumentObjectExecReturn(
                QT_TRANSLATE_NOOP("Exception", "Resulting shape is null"));
        }
        // Sewing sets a merged edge's tolerance from a coarse sampling of its
        // pcurves, which can fall short of how far they stray, and Part's BOP
        // check then fails the shell (register 744): the result's own edges
        // raised to it, the inputs' left as they are
        std::vector<TopoDS_Shape> inputs;
        for (const auto& source : sources) {
            inputs.push_back(source.getShape());
        }
        Part::TopoShape::fitPCurveTolerances(builder.SewedShape(), inputs);
        Part::TopoShape result(0, getDocument()->getStringHasher());
        this->Shape.setValue(result.makEShape(builder, sources));

        double gap = 0.0;
        for (TopExp_Explorer xp(builder.SewedShape(), TopAbs_EDGE); xp.More(); xp.Next()) {
            gap = std::max(gap, BRep_Tool::Tolerance(TopoDS::Edge(xp.Current())));
        }
        FreeEdges.setValue(builder.NbFreeEdges());
        MaxGap.setValue(gap);
        return StdReturn;
    }
    catch (Standard_Failure& e) {

        return new App::DocumentObjectExecReturn(e.GetMessageString());
    }
}
