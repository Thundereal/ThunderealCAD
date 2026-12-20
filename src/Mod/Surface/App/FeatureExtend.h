/***************************************************************************
 *   Copyright (c) 2017 Werner Mayer <wmayer[at]users.sourceforge.net>     *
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

#ifndef SURFACE_FEATUREEXTEND_H
#define SURFACE_FEATUREEXTEND_H

#include <App/PropertyLinks.h>
#include <App/PropertyStandard.h>
#include <App/PropertyUnits.h>
#include <Mod/Part/App/FeaturePartSpline.h>
#include <Mod/Surface/SurfaceGlobal.h>

class TopoDS_Edge;
class TopoDS_Face;

namespace Surface
{

class SurfaceExport Extend: public Part::Spline
{
    PROPERTY_HEADER_WITH_OVERRIDE(Surface::Extend);

public:
    Extend();

    App::PropertyLinkSub Face;
    App::PropertyFloatConstraint Tolerance;
    App::PropertyFloatConstraint ExtendUNeg;
    App::PropertyFloatConstraint ExtendUPos;
    App::PropertyBool ExtendUSymetric;
    App::PropertyFloatConstraint ExtendVNeg;
    App::PropertyFloatConstraint ExtendVPos;
    App::PropertyBool ExtendVSymetric;
    App::PropertyIntegerConstraint SampleU;
    App::PropertyIntegerConstraint SampleV;

    /// Per edge (docs/Surface.md sec 5.2): "Face" refits the whole face
    /// larger, as before; "Edges" carries the face on across each of Edges
    App::PropertyEnumeration Mode;
    App::PropertyLinkSubList Edges;
    App::PropertyDistance Length;
    App::PropertyEnumeration Extension;
    /// A face to extend up to, in place of Length
    App::PropertyLinkSub UpTo;

    // recalculate the feature
    App::DocumentObjectExecReturn* execute() override;
    short mustExecute() const override;
    /// returns the type name of the view provider
    const char* getViewProviderName() const override
    {
        return "SurfaceGui::ViewProviderExtend";
    }

    /** Whether Edges mode can carry `face` on across `edge` (docs/Surface.md
     * sec 5.2): the edge lies on one of the four boundaries of the face's
     * whole surface. An edge of a trimmed face that runs inside its surface
     * -- a Filling's, whose surface is larger than the face -- does not, nor
     * does any edge where the surface cannot be had as a B-spline. The test
     * the feature itself makes, for a command to make before it.
     */
    static bool acrossBoundary(const TopoDS_Face& face, const TopoDS_Edge& edge);

protected:
    void onChanged(const App::Property* prop) override;
    void handleChangedPropertyName(Base::XMLReader& reader,
                                   const char* TypeName,
                                   const char* PropName) override;

private:
    App::DocumentObjectExecReturn* extendEdges(const Part::TopoShape& input);

    bool lockOnChangeMutex {false};
};

}  // Namespace Surface

#endif
