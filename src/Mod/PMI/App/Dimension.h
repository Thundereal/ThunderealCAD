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

#ifndef PMI_DIMENSION_H
#define PMI_DIMENSION_H

#include <gp_Vec.hxx>
#include <TopoDS_Shape.hxx>

#include <App/PropertyLinks.h>
#include <App/PropertyStandard.h>
#include <App/PropertyUnits.h>

#include "Callout.h"
#include "ElementReference.h"

namespace PMI
{

struct Primitive;

/** A size or location dimension, or a basic one (docs/GDandT.md sec 4.4).
 *
 * Nominal is measured from the features' geometry on every recompute, so a
 * dimension cannot disagree with the model; the tolerance is the user's and
 * is never touched. Upstream's PMI_Dimension.
 */
class PMIExport Dimension: public Callout
{
    PROPERTY_HEADER_WITH_OVERRIDE(PMI::Dimension);

public:
    Dimension();

    App::PropertyEnumeration Type;
    /// What it measures: of a size the feature itself, of a distance or an
    /// angle where it starts from, with SecondSide where it goes to
    ReferenceSide Side;
    ReferenceSide SecondSide;
    /// Files from before the sides only: the Feature objects it was on
    App::PropertyLinkList Features;
    App::Property* legacyFeatureProperty() override
    {
        return &Features;
    }
    App::PropertyQuantity Nominal;
    App::PropertyQuantity Upper;
    App::PropertyQuantity Lower;
    /// An ISO 286 fit instead of Upper/Lower, e.g. "H7", "g6"
    App::PropertyString Fit;
    /// A basic dimension (ISO: theoretically exact): no tolerance, boxed
    App::PropertyBool Basic;
    /// ISO 14405 size modifiers: LP, LS, GG, GX, GN, GC, CC, CA, CV, SX, SN,
    /// SA, SM, SD, SR, SQ, ACS, SCS, CT, ... (and E, the envelope)
    App::PropertyStringList Modifiers;
    /// -1: the set's
    App::PropertyInteger DecimalPlaces;
    /// The tolerance given as the limits it allows, 34.8-35.2, not as the
    /// deviations, 35 +-0.2 (ASME Y14.5 limit dimensioning; STEP's range)
    App::PropertyBool Limits;
    /// A reference dimension, for information only: in parentheses, no
    /// tolerance (STEP: a 'dimensional note' that is 'auxiliary')
    App::PropertyBool Reference;
    /// Which of the two angles of its sides an angle measures (AngleSideValue)
    App::PropertyEnumeration AngleSide;
    /// Set down on the side of the part it is nearer to (register 1144).
    /// Off in a file from before, where it stands above or on the left as it
    /// did, until it is placed anew
    App::PropertyBool NearerSide;

    enum AngleSideValue
    {
        /// Not measured yet, or not an angle
        NotSet,
        /// The one they form: 120 at a blunt corner
        Formed,
        /// The one beside it: 60 there
        Supplement,
    };

    enum TypeValue
    {
        Diameter,
        Radius,
        SphericalDiameter,
        SphericalRadius,
        Width,
        AngularSize,
        Distance,
        Angle,
        /// The length along a curve: a size, after the locations to keep
        /// the values saved before it
        CurveLength,
        /// A hole's depth along its axis, to its floor: a size
        Depth,
    };
    TypeValue getType() const
    {
        return static_cast<TypeValue>(Type.getValue());
    }
    bool isSize() const
    {
        return getType() < Distance || getType() >= CurveLength;
    }
    bool isAngular() const
    {
        return getType() == AngularSize || getType() == Angle;
    }

    App::DocumentObjectExecReturn* execute() override;
    /// What it is on: one of a size, two of a distance or an angle
    std::vector<const ElementReference*> references() const;
    const ElementReference* calloutReference() const override;
    void layout(Drawing& d, double h) const override;
    std::u32string equivalentText() const override;
    void onChanged(const App::Property* prop) override;
    void onDocumentRestored() override;
    /// A linear dimension (a width, a distance) lies in a plane along what
    /// it measures, beside the part, its dimension line between extension
    /// lines from the features
    bool autoPlane(double h, gp_Ax3& plane, gp_Pnt& target) const override;
    LeaderStyle leaderStyle() const override
    {
        return _lines ? NoLeader : ArrowLeader;
    }

    /// What a linear dimension measures along (\a dir), from a point of the
    /// first side to one of the second, and the shapes of the two sides;
    /// false if it is not one
    bool linear(gp_Vec& dir, gp_Pnt& p1, gp_Pnt& p2, TopoDS_Shape& s1, TopoDS_Shape& s2) const;

    /// An angle between two planar sides, as it is drawn: in the plane square
    /// to both, about the point their planes meet at
    struct Wedge
    {
        gp_Pnt apex;
        gp_Dir axis;
        /// Along each side from the apex, the second beyond it where the
        /// angle is the one beside
        gp_Vec leg[2];
        /// Where along its leg a side is
        double from[2] = {0.0, 0.0}, to[2] = {0.0, 0.0};
        /// The value, in radians
        double angle = 0.0;
        /// How far the part comes out along the axis, before and after the apex
        double front = 0.0, back = 0.0;
    };
    /// False if it is no angle, or none of two planar sides
    bool angular(Wedge& wedge) const;

    /// Measure the nominal; false with \a why if the features do not have
    /// one of this type. Lengths in mm, angles in degrees.
    bool measure(double& value, std::string& why) const;

    /// How many features the size it gives is of, "4X": the holes, the pins or
    /// the balls of a diameter's or a radius's feature that have it; else 1
    int count() const;
    /// The one edge a CurveLength is of; null for faces, or for several
    TopoDS_Shape edge() const;
    /// Whether that edge is straight
    bool isStraight() const;

    /** Put on the elements \a subs of \a part, more or fewer than it is on
     * now, by the user: both sides at once, and as \a type -- or with -1 as
     * what it is, where they have that, else as what the command would make
     * of them (Api::dimensionsOn()). Its deviations stay, but for a length
     * that becomes an angle or an angle a length: 0.1 mm is no 0.1 deg. False
     * with \a why where it can not be, and nothing is changed then.
     */
    bool putOn(App::DocumentObject* part, const std::vector<std::string>& subs, long type,
               std::string& why);

    static const char* TypeEnums[];
    static const char* AngleSideEnums[];
    static const std::vector<std::string>& modifierNames();
    /// Whether \a fit is an ISO 286 fit: a deviation (A..ZC, a..zc, JS, js)
    /// and a grade (01, 0, 1..18)
    static bool isFit(const std::string& fit);

protected:
    /// A linear one beside the part along what it measures, in \a view
    /// turned about that line to hold it; no other kind has a choice
    bool planeIn(const gp_Ax3& view, double h, gp_Ax3& plane) const override;
    bool standsBelow(const gp_Ax3& plane) const override;
    void setupObject() override;
    void placedAgain() override;
    bool holds(const gp_Dir& z) const override;
    /// A length only along an edge
    bool suits(std::string& why) const override;
    /// The line of a length, the axis of an angle, else as any callout's
    bool way(gp_Dir& dir) const override;
    bool looks() const override
    {
        return false;
    }
    /// Along the plane's x, or in the angle's plane: what layout() draws
    /// lines for. Else it would be a text on a leader
    bool fitsPlane() const override;

private:
    /// What a linear dimension measures along, for the choice of its plane;
    /// false for an angle and for a size on a leader
    bool along(gp_Vec& dir, gp_Pnt& p1, gp_Pnt& p2, TopoDS_Shape& s1, TopoDS_Shape& s2) const;
    /// The plane of a linear dimension along \a x in \a view, turned about x
    /// to hold it: beside the whole part on the view's up side, in front of
    /// it. False where the view looks along x
    bool beside(const gp_Ax3& view, double h, gp_Vec x, const gp_Pnt& p1, const gp_Pnt& p2,
                const TopoDS_Shape& s1, const TopoDS_Shape& s2, gp_Ax3& plane) const;
    void setUnits();
    /// The smaller angle of an angle's two sides, in degrees, and whether the
    /// one they form is its supplement; false if it is of no two sides (a cone)
    bool sides(double& smaller, bool& blunt, std::string& why) const;
    /// The two sides of an angle, and with \a shapes their faces; false if it
    /// has no two
    bool sidesOf(const Primitive*& a, const Primitive*& b, TopoDS_Shape* shapes = nullptr) const;
    /// AngleSide, where it is not set: the side nearer the Nominal it has; for
    /// a new one the angle its faces form, or, of no solid, the smaller
    void takeSide();
    /// Whether its features are all of solids, whose faces have an outside
    bool ofSolids() const;
    bool layoutAngle(Drawing& d, double h) const;
    /// The standard view most square to \a z, or the PMI view it is made in
    /// if that is: a frame of right, up and toward the reader. With a Reader
    /// the one on his side
    gp_Ax3 facing(const gp_Dir& z) const;
    /// Draws the text (and its box, if basic) with the baseline's start at
    /// (x, y); returns its width
    double label(Drawing& d, double h, double x, double y) const;

    /// Whether the last layout drew dimension and extension lines
    mutable bool _lines = false;
};

}  // namespace PMI

#endif  // PMI_DIMENSION_H
