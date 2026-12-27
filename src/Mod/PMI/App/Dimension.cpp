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

#include <algorithm>
#include <cctype>
#include <cmath>
#include <Precision.hxx>
#include <regex>
#include <vector>

#include <Bnd_Box.hxx>
#include <BRepBndLib.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRep_Tool.hxx>
#include <GCPnts_AbscissaPoint.hxx>
#include <gp.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>

#include <App/Document.h>
#include <Base/Tools.h>
#include <Base/Unit.h>
#include <Mod/Part/App/PartFeature.h>

#include "Api.h"
#include "Dimension.h"
#include "Drawing.h"
#include "ExactValue.h"
#include "TolerancedFeature.h"
#include "View.h"

using namespace PMI;

const char* Dimension::TypeEnums[] = {"Diameter",
                                      "Radius",
                                      "SphericalDiameter",
                                      "SphericalRadius",
                                      "Width",
                                      "AngularSize",
                                      "Distance",
                                      "Angle",
                                      "CurveLength",
                                      "Depth",
                                      nullptr};

const char* Dimension::AngleSideEnums[] = {"Not set", "Formed", "Supplement", nullptr};

PROPERTY_SOURCE(PMI::Dimension, PMI::Callout)

Dimension::Dimension()
    : Side(this)
    , SecondSide(this)
{
    ADD_PROPERTY_TYPE(Type, (0L), "PMI", App::Prop_None,
                      "A size (Diameter ... AngularSize, CurveLength, Depth) of one feature, or a "
                      "location (Distance, Angle) between two");
    Type.setEnums(TypeEnums);
    PMI_ADD_REFERENCE_SIDE(Side, "References", "ReferenceKind", "ReferenceShape",
                           "SavedGeometry", "SavedNames", "ReferenceCondition",
                           "ReferenceMessage",
                           "The faces, edges or points of the part it measures: of a size the "
                           "feature itself, of a distance or an angle the side it starts "
                           "from. A missing one is kept and shown in red until picked again.");
    PMI_ADD_REFERENCE_SIDE(SecondSide, "SecondReferences", "SecondKind", "SecondShape",
                           "SecondSavedGeometry", "SecondSavedNames", "SecondCondition",
                           "SecondMessage",
                           "The other side of a distance or an angle: the faces, edges or "
                           "points it measures to. Empty for a size.");
    ADD_PROPERTY_TYPE(Features, (nullptr), "PMI",
                      App::PropertyType(App::Prop_Hidden | App::Prop_NoPersist),
                      "Older files only: the Feature objects it was on.");
    ADD_PROPERTY_TYPE(Nominal, (0.0), "PMI", App::Prop_ReadOnly,
                      "Measured from the features on every recompute; as given (read from a "
                      "file) where the model cannot be measured");
    ADD_PROPERTY_TYPE(Upper, (0.0), "PMI", App::Prop_None, "The upper deviation");
    ADD_PROPERTY_TYPE(Lower, (0.0), "PMI", App::Prop_None, "The lower deviation");
    // shown as the drawing gives them (register 724)
    PMI::showExact(Nominal);
    PMI::showExact(Upper);
    PMI::showExact(Lower);
    ADD_PROPERTY_TYPE(Fit, (""), "PMI", App::Prop_None,
                      "An ISO 286 fit instead of the deviations, e.g. H7");
    ADD_PROPERTY_TYPE(Basic, (false), "PMI", App::Prop_None,
                      "A basic (theoretically exact) dimension: no tolerance");
    ADD_PROPERTY_TYPE(Modifiers, (), "PMI", App::Prop_None, "ISO 14405 size modifiers");
    ADD_PROPERTY_TYPE(DecimalPlaces, (-1), "PMI", App::Prop_None,
                      "Decimal places shown; -1 for the set's");
    ADD_PROPERTY_TYPE(Limits, (false), "PMI", App::Prop_None,
                      "The tolerance shown as its limits, 34.8-35.2, not as deviations");
    ADD_PROPERTY_TYPE(Reference, (false), "PMI", App::Prop_None,
                      "A reference dimension, for information: in parentheses, no tolerance");
    ADD_PROPERTY_TYPE(AngleSide, (0L), "PMI", App::Prop_None,
                      "Which angle is measured. Formed: the one the two faces form, such as "
                      "120 at a blunt corner. Supplement: the one beside it, there 60. It "
                      "stays when the model changes.");
    AngleSide.setEnums(AngleSideEnums);
    ADD_PROPERTY_TYPE(NearerSide, (false), "Presentation",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Hidden | App::Prop_Output),
                      "Placed on the side of the part that it is nearer to");
    setUnits();
}

void Dimension::setupObject()
{
    Callout::setupObject();
    NearerSide.setValue(true);
}

void Dimension::placedAgain()
{
    if (!NearerSide.getValue()) {
        NearerSide.setValue(true);
    }
}

const std::vector<std::string>& Dimension::modifierNames()
{
    static const std::vector<std::string> names = {
        "E",  "LP", "LS", "GG", "GX", "GN", "GC", "CC", "CA",  "CV",  "SX",       "SN",
        "SA", "SM", "SD", "SR", "SQ", "ACS", "SCS", "CT", "F", "Between", "UnitBasis"};
    return names;
}

bool Dimension::isFit(const std::string& fit)
{
    static const std::regex re("^([A-HJKMNPR-Z]|JS|Z[ABC]|[a-hjkmnpr-z]|js|z[abc]|CD|EF|FG|cd|ef|fg)"
                               "(01|0|[1-9]|1[0-8])$");
    return std::regex_match(fit, re);
}

void Dimension::setUnits()
{
    Base::Unit unit = isAngular() ? Base::Unit::Angle : Base::Unit::Length;
    for (App::PropertyQuantity* p : {&Nominal, &Upper, &Lower}) {
        if (p->getUnit() != unit) {
            p->setUnit(unit);
        }
    }
    AngleSide.setStatus(App::Property::Hidden, !isAngular());
}

void Dimension::onChanged(const App::Property* prop)
{
    if (prop == &Type) {
        setUnits();
    }
    // Of other sides, or no angle any more: taken anew
    const bool place = prop == &Features || prop == &Side.References || prop == &Side.Kind
        || prop == &SecondSide.References || prop == &SecondSide.Kind;
    if ((prop == &Type || (place && !resolvingReferences())) && !isRestoring()
        && AngleSide.getValue() != NotSet
        && !(getDocument() && getDocument()->isPerformingTransaction())) {
        // and measured as a new one's
        AngleSide.setValue(NotSet);
        Nominal.setValue(0.0);
    }
    Callout::onChanged(prop);
}

void Dimension::onDocumentRestored()
{
    // A file from before the side was kept: that of the value it has, before
    // the model changes
    restoreReferences();
    bool touched = isTouched();
    try {
        takeSide();
    }
    catch (...) {
    }
    Callout::onDocumentRestored();
    if (!touched) {
        purgeTouched();
    }
}

bool Dimension::sidesOf(const Primitive*& a, const Primitive*& b, TopoDS_Shape* shapes) const
{
    const std::vector<const ElementReference*> feats = references();
    a = b = nullptr;
    if (getType() == Angle && feats.size() == 2) {
        a = &feats[0]->primitive();
        b = &feats[1]->primitive();
        if (shapes) {
            shapes[0] = feats[0]->shape();
            shapes[1] = feats[1]->shape();
        }
    }
    else if (getType() == AngularSize && feats.size() == 1
             && feats[0]->facePrimitives().size() == 2
             && feats[0]->facePrimitives()[0].type != Primitive::Cone) {
        a = &feats[0]->facePrimitives()[0];
        b = &feats[0]->facePrimitives()[1];
        if (shapes) {
            int i = 0;
            for (TopExp_Explorer xp(feats[0]->shape(), TopAbs_FACE);
                 xp.More() && i < 2; xp.Next()) {
                shapes[i++] = xp.Current();
            }
        }
    }
    return a && b;
}

bool Dimension::sides(double& smaller, bool& blunt, std::string& why) const
{
    const Primitive* a = nullptr;
    const Primitive* b = nullptr;
    if (!sidesOf(a, b) || !Geom::angle(*a, *b, smaller, why, &blunt)) {
        return false;
    }
    smaller *= 180.0 / M_PI;
    return true;
}

void Dimension::takeSide()
{
    double smaller = 0.0;
    bool blunt = false;
    std::string why;
    if (!isAngular() || AngleSide.getValue() != NotSet || !sides(smaller, blunt, why)) {
        return;
    }
    // Measured, not edited: a file's graphic stays what is drawn
    Base::StateLocker guard(_placing);
    const double has = Nominal.getValue();
    if (has == 0.0 && ofSolids()) {
        AngleSide.setValue(Formed);
        return;
    }
    // 90 is both: the one they form
    const bool bigger = std::fabs(180.0 - smaller - has) < std::fabs(smaller - has);
    const bool square = 180.0 - 2 * smaller < 1e-6;
    AngleSide.setValue(square || bigger == blunt ? Formed : Supplement);
}

std::vector<const ElementReference*> Dimension::references() const
{
    std::vector<const ElementReference*> res;
    for (auto side : referenceSides()) {
        if (auto f = side->get()) {
            res.push_back(f);
        }
    }
    return res;
}

const ElementReference* Dimension::calloutReference() const
{
    const auto refs = references();
    return refs.empty() ? nullptr : refs.front();
}

bool Dimension::ofSolids() const
{
    for (auto f : references()) {
        for (auto part : f->references().getValues()) {
            auto feat = freecad_cast<Part::Feature*>(part);
            if (!feat || !TopExp_Explorer(feat->Shape.getShape().getShape(), TopAbs_SOLID).More()) {
                return false;
            }
        }
    }
    return true;
}

bool Dimension::angular(Wedge& wedge) const
{
    const Primitive* a = nullptr;
    const Primitive* b = nullptr;
    TopoDS_Shape shapes[2];
    double value = 0.0;
    std::string why;
    if (!isAngular() || !sidesOf(a, b, shapes) || a->type != Primitive::Plane
        || b->type != Primitive::Plane || shapes[0].IsNull() || shapes[1].IsNull()
        || !measure(value, why)) {
        return false;
    }
    const gp_Vec n1(a->dir), n2(b->dir);
    gp_Vec z = n1.Crossed(n2);
    if (z.Magnitude() < 1e-6) {
        return false;
    }
    z.Normalize();
    // The point of both planes nearest the first side's
    const double c = n1.Dot(n2), k = gp_Vec(a->loc, b->loc).Dot(n2);
    wedge.apex = a->loc.Translated((n2 - n1 * c) * (k / (1 - c * c)));
    wedge.axis = gp_Dir(z);
    wedge.angle = value * M_PI / 180.0;
    const gp_Vec normals[2] = {n1, n2};
    wedge.front = wedge.back = 0.0;
    for (int i = 0; i < 2; ++i) {
        gp_Vec leg = z.Crossed(normals[i]);
        double lo = 1e100, hi = -1e100;
        for (TopExp_Explorer xp(shapes[i], TopAbs_VERTEX); xp.More(); xp.Next()) {
            const gp_Vec v(wedge.apex, BRep_Tool::Pnt(TopoDS::Vertex(xp.Current())));
            lo = std::min(lo, v.Dot(leg));
            hi = std::max(hi, v.Dot(leg));
            wedge.front = std::max(wedge.front, v.Dot(z));
            wedge.back = std::min(wedge.back, v.Dot(z));
        }
        if (lo > hi) {
            return false;
        }
        // Along the side, to where most of it is
        if (hi + lo < 0) {
            leg.Reverse();
            std::swap(lo, hi);
            lo = -lo;
            hi = -hi;
        }
        wedge.leg[i] = leg;
        wedge.from[i] = std::max(lo, 0.0);
        wedge.to[i] = hi;
    }
    // The supplement: to the second one's line beyond the apex
    if (std::fabs(wedge.leg[0].Angle(wedge.leg[1]) - wedge.angle) > 1e-6) {
        wedge.leg[1].Reverse();
        wedge.from[1] = wedge.to[1] = 0.0;
    }
    for (auto f : references()) {
        auto part = freecad_cast<Part::Feature*>(f->part());
        Bnd_Box box;
        if (part) {
            BRepBndLib::Add(part->Shape.getShape().getShape(), box);
        }
        if (box.IsVoid()) {
            continue;
        }
        double x0, y0, z0, x1, y1, z1;
        box.Get(x0, y0, z0, x1, y1, z1);
        for (int i = 0; i < 8; ++i) {
            const gp_Vec v(wedge.apex, gp_Pnt(i & 1 ? x1 : x0, i & 2 ? y1 : y0, i & 4 ? z1 : z0));
            wedge.front = std::max(wedge.front, v.Dot(z));
            wedge.back = std::min(wedge.back, v.Dot(z));
        }
    }
    return true;
}

gp_Ax3 Dimension::facing(const gp_Dir& z) const
{
    gp_Ax3 best(gp_Pnt(), gp_Dir(0, 0, 1), gp_Dir(1, 0, 0));
    gp_Ax3 frame;
    if (viewFrame(frame) && frame.Direction().IsParallel(z, 1e-6)) {
        return frame;
    }
    double most = -1;
    for (const gp_Ax3& v : {gp_Ax3(gp_Pnt(), gp_Dir(0, 0, 1), gp_Dir(1, 0, 0)),
                            gp_Ax3(gp_Pnt(), gp_Dir(0, -1, 0), gp_Dir(1, 0, 0)),
                            gp_Ax3(gp_Pnt(), gp_Dir(1, 0, 0), gp_Dir(0, 1, 0))}) {
        const double d = std::fabs(v.Direction().Dot(z));
        if (d > most + 1e-9) {
            most = d;
            best = v;
        }
    }
    if (Reader.getValue().Length() > 0.5) {
        const gp_Dir first = best.Direction().Dot(z) < 0 ? z.Reversed() : z;
        return mainView(chosen({first, first.Reversed()}));
    }
    return best;
}

bool Dimension::layoutAngle(Drawing& d, double h) const
{
    Wedge w;
    gp_Trsf toPlane;
    Part::TopoShape::convertTogpTrsf(Plane.getValue().toMatrix(), toPlane);
    const gp_Vec pz = gp_Vec(0, 0, 1).Transformed(toPlane);
    toPlane.Invert();
    if (!angular(w) || std::fabs(pz.Dot(gp_Vec(w.axis))) < 1 - 1e-6) {
        return false;
    }
    const gp_Pnt apex = w.apex.Transformed(toPlane);
    const double ax = apex.X(), ay = apex.Y();
    // Through the plane's origin, where its value is
    const double r = std::hypot(ax, ay);
    if (r < 0.5 * h) {
        return false;
    }
    _lines = true;
    const double gap = 0.3 * h, beyond = 0.6 * h;
    double at[2];
    for (int i = 0; i < 2; ++i) {
        const gp_Vec leg = w.leg[i].Transformed(toPlane);
        at[i] = std::atan2(leg.Y(), leg.X());
        const double c = std::cos(at[i]), s = std::sin(at[i]);
        auto out = [&](double from, double to) {
            d.line(ax + from * c, ay + from * s, ax + to * c, ay + to * s);
        };
        // From the side to a little past the arc; none where that ends on it
        if (r > w.to[i] + gap) {
            out(w.to[i] + gap, r + beyond);
        }
        else if (r < w.from[i] - gap) {
            out(w.from[i] - gap, std::max(r - beyond, 0.0));
        }
    }
    // Counter-clockwise from one to the other, and on to a value beside them
    double sweep = std::remainder(at[1] - at[0], 2 * M_PI);
    if (sweep < 0) {
        std::swap(at[0], at[1]);
        sweep = -sweep;
    }
    const double value = std::remainder(std::atan2(-ay, -ax) - at[0] - sweep / 2, 2 * M_PI)
        + sweep / 2;
    double first = std::min(0.0, value), last = std::max(sweep, value);
    const bool narrow = r * sweep < 2.5 * h;
    if (narrow) {
        // Too narrow for the arrows: they point in from outside
        first = std::min(first, -2 * h / r);
        last = std::max(last, sweep + 2 * h / r);
    }
    if (last - first < 2 * M_PI - 1e-3) {
        d.arc(ax, ay, r, at[0] + first, at[0] + last);
    }
    else {
        d.circle(ax, ay, r);
    }
    const double out = narrow ? -1 : 1;
    const double a0 = at[0], a1 = at[0] + sweep;
    d.arrow(ax + r * std::cos(a0), ay + r * std::sin(a0), out * std::sin(a0), -out * std::cos(a0),
            h);
    d.arrow(ax + r * std::cos(a1), ay + r * std::sin(a1), -out * std::sin(a1), out * std::cos(a1),
            h);
    // Its value outside the arc, clear of it
    Drawing scratch;
    const double width = label(scratch, h, 0, 0);
    const double ux = -ax / r, uy = -ay / r;
    const double off = 0.5 * h + std::fabs(ux) * width / 2 + std::fabs(uy) * h / 2;
    d.beginUpright();
    label(d, h, ux * off - width / 2, uy * off - h / 2);
    d.endUpright();
    return true;
}

bool Dimension::measure(double& value, std::string& why) const
{
    const std::vector<const ElementReference*> feats = references();
    std::size_t need = isSize() ? 1 : 2;
    if (feats.size() != need) {
        why = isSize() ? "a size dimension needs one toleranced feature"
                       : "a location dimension needs two toleranced features";
        return false;
    }
    const Primitive& p = feats[0]->primitive();
    const auto& faces = feats[0]->facePrimitives();
    // A size is of the faces, whatever the feature derives from them: a
    // hole's diameter is measured on its cylinder, also when the feature
    // is its axis (shared with a position tolerance)
    // The first face of the kind the size is of: a blind hole's feature may
    // hold its drill point's cone too
    const Primitive* found = faces.empty() ? &p : &faces.front();
    Primitive::Type want = Primitive::None;
    switch (getType()) {
        case Diameter:
        case Radius:
            want = Primitive::Cylinder;
            break;
        case SphericalDiameter:
        case SphericalRadius:
            want = Primitive::Sphere;
            break;
        default:
            break;
    }
    auto first = [&](Primitive::Type type) {
        for (auto& f : faces) {
            if (f.type == type) {
                found = &f;
                return true;
            }
        }
        return false;
    };
    if (want != Primitive::None && !first(want) && getType() == Radius) {
        first(Primitive::Torus);
    }
    // A hole's or a boss's edge stands for its size as its cylinder does
    if (want == Primitive::Cylinder && found->type != Primitive::Cylinder
        && found->type != Primitive::Torus) {
        first(Primitive::Circle);
    }
    const Primitive& surface = *found;
    bool blunt = false;
    auto onSide = [&](double smaller) {
        const long side = AngleSide.getValue();
        return side != NotSet && (side == Formed) == blunt ? 180.0 - smaller : smaller;
    };
    switch (getType()) {
        case Radius:
            // A fillet's radius: the tube of its torus
            if (surface.type == Primitive::Torus) {
                value = surface.radius;
                return true;
            }
            [[fallthrough]];
        case Diameter:
            if (surface.type != Primitive::Cylinder && surface.type != Primitive::Circle) {
                why = getType() == Radius
                    ? "a radius needs a cylindrical or toroidal feature, or a circular edge"
                    : "a diameter needs a cylindrical feature or a circular edge";
                return false;
            }
            value = getType() == Diameter ? 2 * surface.radius : surface.radius;
            return true;
        case SphericalDiameter:
        case SphericalRadius:
            if (surface.type != Primitive::Sphere) {
                why = "a spherical size needs a spherical feature";
                return false;
            }
            value = getType() == SphericalDiameter ? 2 * surface.radius : surface.radius;
            return true;
        case Width:
            if (faces.size() == 2 && faces[0].type == Primitive::Plane
                && faces[1].type == Primitive::Plane) {
                // A width is between faces facing apart (a tab) or each
                // other (a slot); two facing the same way are a step, the
                // distance between two features
                if (faces[0].dir.IsEqual(faces[1].dir, 1e-9)) {
                    why = "the two planar faces face the same way: a step, whose height is a "
                          "distance, not a width";
                    return false;
                }
                if (!Geom::distance(faces[0], faces[1], value, why)) {
                    return false;
                }
                // Two faces of one plane (a counterbore's floor, halved) are
                // no width
                if (value > 1e-6) {
                    return true;
                }
            }
            // A pattern of widths ("2X"), a slot
            if (Geom::width(faces, value)) {
                return true;
            }
            why = "a width needs a feature of two parallel planar faces, a pattern of them or "
                  "a slot";
            return false;
        case AngularSize:
            if (surface.type == Primitive::Cone) {
                value = 2 * surface.angle * 180.0 / M_PI;
                return true;
            }
            if (sides(value, blunt, why)) {
                value = onSide(value);
                return true;
            }
            why = "an angular size needs a cone or two planar faces";
            return false;
        case Depth: {
            // On its floor alone: of the bores the floor closes
            bool bored = std::any_of(faces.begin(), faces.end(), [](const Primitive& f) {
                return f.type == Primitive::Cylinder;
            });
            if (bored) {
                return Geom::depth(faces, value, why);
            }
            std::vector<Primitive> all = faces;
            const auto& bores = feats[0]->borePrimitives();
            all.insert(all.end(), bores.begin(), bores.end());
            return Geom::depth(all, value, why);
        }
        case Distance:
            return Geom::distance(p, feats[1]->primitive(), value, why);
        case Angle:
            if (sides(value, blunt, why)) {
                value = onSide(value);
                return true;
            }
            return false;
        case CurveLength: {
            // The edges' length; along faces (a file's curve on them) it is
            // not measured: the value stays as given
            TopoDS_Shape shape = feats[0]->shape();
            if (shape.IsNull() || TopExp_Explorer(shape, TopAbs_FACE).More()
                || !TopExp_Explorer(shape, TopAbs_EDGE).More()) {
                value = Nominal.getValue();
                return true;
            }
            value = 0;
            for (TopExp_Explorer e(shape, TopAbs_EDGE); e.More(); e.Next()) {
                value += GCPnts_AbscissaPoint::Length(BRepAdaptor_Curve(TopoDS::Edge(e.Current())));
            }
            return true;
        }
    }
    return false;
}

int Dimension::count() const
{
    double size = 0.0;
    std::string why;
    const auto type = getType();
    const bool across = type == Diameter || type == SphericalDiameter;
    if ((!across && type != Radius && type != SphericalRadius) || !measure(size, why)) {
        return 1;
    }
    auto ref = calloutReference();
    return ref ? std::max(1, Geom::repeated(ref->facePrimitives(), across ? size / 2 : size)) : 1;
}

TopoDS_Shape Dimension::edge() const
{
    const auto refs = references();
    if (getType() != CurveLength || refs.size() != 1) {
        return TopoDS_Shape();
    }
    auto members = Geom::members(refs.front()->shape());
    return members.size() == 1 && !members.front().IsNull()
            && members.front().ShapeType() == TopAbs_EDGE
        ? members.front()
        : TopoDS_Shape();
}

bool Dimension::isStraight() const
{
    TopoDS_Shape e = edge();
    return !e.IsNull() && Geom::ofEdge(e).type == Primitive::Line;
}

App::DocumentObjectExecReturn* Dimension::execute()
{
    resolveReferences();
    setUnits();
    takeSide();
    double value = 0.0;
    std::string why;
    if (!measure(value, why)) {
        setState(Invalid, why);
        // Drawn as the file draws it still: what the file shows is shown, and
        // written again (CTC-03's thickness over five faces, its graphic lost
        // with it); drawn from what it says, there is nothing to measure
        if (UseImported.getValue() && !ImportedGraphic.getShape().isNull()) {
            updatePresentation();
        }
        return App::DocumentObject::StdReturn;
    }
    // A length of nothing: its features are not what it measures (NIST
    // FTC-09's .03 between two arcs of one circle, CTC-05's an edge to itself,
    // FTC-06's between two faces of one plane). Invalid, it keeps the value
    // it has -- the file's -- and is written with it, not with 0
    if (getType() != Angle && getType() != AngularSize
        && std::fabs(value) < Precision::Confusion()) {
        setState(Invalid, "its features are at no distance from each other");
        if (UseImported.getValue() && !ImportedGraphic.getShape().isNull()) {
            updatePresentation();
        }
        return App::DocumentObject::StdReturn;
    }
    // Measured again: a value that agrees with the one it has (a file's 90 as
    // 90.000000000292) leaves it as it is
    if (std::fabs(Nominal.getValue() - value) > 1e-9 * std::max(1.0, std::fabs(value))) {
        // Given as its limits, the limits stay: its deviations are about the
        // nominal, which a file gives as the middle of them and the model
        // measures elsewhere (10.00-10.05 on a model at 10)
        double shift = Nominal.getValue() - value;
        bool given = Limits.getValue() && Nominal.getValue() != 0.0
            && (Upper.getValue() != 0.0 || Lower.getValue() != 0.0);
        Nominal.setValue(value);
        if (given) {
            Base::StateLocker guard(_placing);
            Upper.setValue(Upper.getValue() + shift);
            Lower.setValue(Lower.getValue() + shift);
        }
    }
    updatePresentation();
    if (!setStateOfReferences()) {
        setState(Ok);
    }
    return App::DocumentObject::StdReturn;
}

bool Dimension::linear(gp_Vec& dir, gp_Pnt& p1, gp_Pnt& p2, TopoDS_Shape& s1,
                       TopoDS_Shape& s2) const
{
    const std::vector<const ElementReference*> feats = references();
    const double atol = 1e-9;
    if (getType() == Width) {
        if (feats.size() != 1) {
            return false;
        }
        const auto& faces = feats[0]->facePrimitives();
        std::vector<TopoDS_Shape> shapes;
        for (TopExp_Explorer xp(feats[0]->shape(), TopAbs_FACE); xp.More();
             xp.Next()) {
            shapes.push_back(xp.Current());
        }
        if (faces.size() != 2 || shapes.size() != 2 || faces[0].type != Primitive::Plane
            || faces[1].type != Primitive::Plane || !faces[0].dir.IsParallel(faces[1].dir, atol)) {
            return false;
        }
        dir = gp_Vec(faces[0].dir);
        p1 = faces[0].loc;
        p2 = faces[1].loc;
        s1 = shapes[0];
        s2 = shapes[1];
    }
    else if (getType() == Distance) {
        if (feats.size() != 2) {
            return false;
        }
        Primitive a = feats[0]->primitive().reference();
        Primitive b = feats[1]->primitive().reference();
        // Measured across: a plane's normal; between two parallel axes, or
        // an axis and a point, square to the axis; between points, the line
        // joining them
        auto across = [](const Primitive& line, const gp_Pnt& p) {
            gp_Vec v(line.loc, p);
            return v - gp_Vec(line.dir) * v.Dot(gp_Vec(line.dir));
        };
        bool aLine = a.type == Primitive::Line, bLine = b.type == Primitive::Line;
        if (a.type == Primitive::Plane || b.type == Primitive::Plane) {
            const Primitive& pl = a.type == Primitive::Plane ? a : b;
            const Primitive& other = a.type == Primitive::Plane ? b : a;
            if (other.type == Primitive::Plane && !other.dir.IsParallel(pl.dir, atol)) {
                return false;
            }
            if (other.type == Primitive::Line && !other.dir.IsNormal(pl.dir, atol)) {
                return false;
            }
            dir = gp_Vec(pl.dir);
        }
        else if (aLine && bLine) {
            if (!a.dir.IsParallel(b.dir, atol)) {
                return false;
            }
            dir = across(a, b.loc);
        }
        else if (aLine || bLine) {
            dir = aLine ? across(a, b.loc) : across(b, a.loc);
        }
        else {
            dir = gp_Vec(a.loc, b.loc);
        }
        p1 = a.loc;
        p2 = b.loc;
        s1 = feats[0]->shape();
        s2 = feats[1]->shape();
    }
    else if (getType() == CurveLength && isStraight()) {
        // A straight edge's length, from end to end
        std::vector<TopoDS_Shape> ends;
        for (TopExp_Explorer xp(edge(), TopAbs_VERTEX); xp.More(); xp.Next()) {
            ends.push_back(xp.Current());
        }
        if (ends.size() != 2) {
            return false;
        }
        s1 = ends[0];
        s2 = ends[1];
        p1 = BRep_Tool::Pnt(TopoDS::Vertex(s1));
        p2 = BRep_Tool::Pnt(TopoDS::Vertex(s2));
        dir = gp_Vec(p1, p2);
    }
    else {
        return false;
    }
    if (dir.Magnitude() < 1e-9 || s1.IsNull() || s2.IsNull()) {
        return false;
    }
    dir.Normalize();
    return true;
}

bool Dimension::autoPlane(double h, gp_Ax3& plane, gp_Pnt& target) const
{
    Wedge w;
    if (angular(w)) {
        // Between the two sides, in front of the part; as far from the apex
        // as the middle of what both have, or as its value needs
        const gp_Ax3 view = facing(w.axis);
        gp_Vec z(w.axis);
        double front = w.front;
        if (z.Dot(gp_Vec(view.Direction())) < 0) {
            z.Reverse();
            front = -w.back;
        }
        gp_Vec x(view.XDirection());
        x -= z * x.Dot(z);
        if (x.Magnitude() > 1e-6) {
            Drawing scratch;
            const double width = label(scratch, h, 0, 0);
            const double most = std::max(w.to[0], w.to[1]);
            const double from = std::max(w.from[0], w.from[1]);
            const double to = w.to[1] > 0 ? std::min(w.to[0], w.to[1]) : w.to[0];
            double r = from < to ? (from + to) / 2 : most + 2 * h;
            r = std::max({r, 3 * h, std::min((width + 2 * h) / w.angle, most + 6 * h)});
            gp_Vec middle = w.leg[0] + w.leg[1];
            middle.Normalize();
            target = w.apex.Translated(middle * r + z * (front + 0.05 * h));
            plane = gp_Ax3(target, gp_Dir(z), gp_Dir(x));
            return true;
        }
    }
    gp_Vec x;
    gp_Pnt p1, p2;
    TopoDS_Shape s1, s2;
    if (!linear(x, p1, p2, s1, s2)) {
        return Callout::autoPlane(h, plane, target);
    }
    // The standard view most square to what is measured: top, front, right
    // (z toward the reader), with its right and up
    // -- and of those as square the one its reader has the most of
    std::vector<gp_Dir> square;
    double best = 2;
    for (const auto& v : mainViews()) {
        const double d = std::fabs(gp_Vec(v.Direction()).Dot(x));
        if (d < best - 1e-9) {
            best = d;
            square.clear();
        }
        if (d < best + 1e-9) {
            square.push_back(v.Direction());
        }
    }
    gp_Ax3 view;
    // In a PMI view whose plane holds what is measured: that view
    gp_Ax3 frame;
    if (viewFrame(frame) && std::fabs(gp_Vec(frame.Direction()).Dot(x)) < 1e-6) {
        view = frame;
    }
    else {
        view = mainView(chosen(square, [&](const gp_Dir& z) {
            // Its line, or its value where that is longer, and the value over it
            std::vector<gp_Pnt> res;
            gp_Ax3 at;
            if (beside(mainView(z), h, x, p1, p2, s1, s2, at)) {
                Drawing scratch;
                const double half =
                    std::max(label(scratch, h, 0, 0), std::fabs(gp_Vec(p1, p2).Dot(x))) / 2;
                const gp_Vec right(at.XDirection()), up(at.YDirection());
                for (auto [u, v] : {std::pair(-half, 0.0), std::pair(half, 0.0),
                                    std::pair(half, 2 * h), std::pair(-half, 2 * h)}) {
                    res.push_back(at.Location().Translated(right * u + up * v));
                }
            }
            return res;
        }));
    }
    if (!beside(view, h, x, p1, p2, s1, s2, plane)) {
        return Callout::autoPlane(h, plane, target);
    }
    target = gp_Pnt((p1.XYZ() + p2.XYZ()) / 2);
    return true;
}

bool Dimension::along(gp_Vec& dir, gp_Pnt& p1, gp_Pnt& p2, TopoDS_Shape& s1,
                      TopoDS_Shape& s2) const
{
    Wedge w;
    return !angular(w) && linear(dir, p1, p2, s1, s2);
}

bool Dimension::putOn(App::DocumentObject* part, const std::vector<std::string>& subs, long type,
                      std::string& why)
{
    const auto choices = Api::dimensionsOn(part, subs, why);
    if (choices.empty()) {
        return false;
    }
    const long wanted = type < 0 ? Type.getValue() : type;
    auto it = std::find_if(choices.begin(), choices.end(), [&](const Api::DimensionChoice& c) {
        return c.type == wanted;
    });
    if (it == choices.end()) {
        if (type >= 0) {
            why = "these have no such dimension";
            return false;
        }
        it = choices.begin();
    }
    const Kept was = keptProperties();
    gp_Dir before;
    const bool known = way(before);
    adoptLegacyFeatures();

    const bool angular = isAngular();
    if (Type.getValue() != it->type) {
        Type.setValue(it->type);
    }
    if (isAngular() != angular) {
        Upper.setValue(0.0);
        Lower.setValue(0.0);
        if (!Fit.getStrValue().empty()) {
            Fit.setValue("");
        }
    }
    // Of a size what is taken stays, a hole's axis where a position is on
    // that, if these have one
    std::vector<long> kinds {it->kind};
    if (!it->between && !SecondSide.active()) {
        kinds.insert(kinds.begin(), Side.Kind.getValue());
    }
    std::vector<std::string> first = subs;
    std::vector<std::string> second;
    if (it->between) {
        first = {subs[0]};
        second = {subs[1]};
    }
    for (long kind : kinds) {
        put(Side, part, first, kind);
        put(SecondSide, it->between ? part : nullptr, second, it->secondKind);
        recomputeFeature();
        const bool found = Side.Condition.getValue() == Ok
            && (!it->between || SecondSide.Condition.getValue() == Ok);
        if (found && getState() != Invalid) {
            if (placedAnew(known ? &before : nullptr)) {
                recomputeFeature();
            }
            return true;
        }
        why = !found ? (Side.Condition.getValue() != Ok ? Side : SecondSide).Message.getStrValue()
                     : ConditionMessage.getStrValue();
    }
    putBack(was);
    return false;
}

bool Dimension::suits(std::string& why) const
{
    if (getType() != CurveLength) {
        return true;
    }
    // On a point or a face its value stays as it was given, for a file's
    // length along faces: picked, that would be the number of the edge before
    auto refs = references();
    TopoDS_Shape shape = refs.empty() || !refs.front() ? TopoDS_Shape() : refs.front()->shape();
    if (!shape.IsNull() && !TopExp_Explorer(shape, TopAbs_FACE).More()
        && TopExp_Explorer(shape, TopAbs_EDGE).More()) {
        return true;
    }
    why = "a length is measured along an edge";
    return false;
}

bool Dimension::way(gp_Dir& dir) const
{
    Wedge w;
    if (angular(w)) {
        dir = w.axis;
        return true;
    }
    gp_Vec x;
    gp_Pnt p1, p2;
    TopoDS_Shape s1, s2;
    if (linear(x, p1, p2, s1, s2)) {
        dir = gp_Dir(x);
        return true;
    }
    return Callout::way(dir);
}

bool Dimension::fitsPlane() const
{
    gp_Trsf toSet;
    Part::TopoShape::convertTogpTrsf(Plane.getValue().toMatrix(), toSet);
    Wedge w;
    if (angular(w)) {
        return std::fabs(gp_Vec(0, 0, 1).Transformed(toSet).Dot(gp_Vec(w.axis))) > 1 - 1e-6;
    }
    gp_Vec x;
    gp_Pnt p1, p2;
    TopoDS_Shape s1, s2;
    return !linear(x, p1, p2, s1, s2)
        || std::fabs(gp_Vec(1, 0, 0).Transformed(toSet).Dot(x)) > 1 - 1e-6;
}

bool Dimension::holds(const gp_Dir& z) const
{
    // A plane that does not hold the line would show it shortened
    gp_Vec x;
    gp_Pnt p1, p2;
    TopoDS_Shape s1, s2;
    return along(x, p1, p2, s1, s2) && std::fabs(gp_Vec(z).Dot(x)) < 1e-6;
}

bool Dimension::standsBelow(const gp_Ax3& plane) const
{
    // Between its own lines it stands beside the part
    gp_Vec x;
    gp_Pnt p1, p2;
    TopoDS_Shape s1, s2;
    Wedge w;
    if (angular(w)) {
        return false;
    }
    if (linear(x, p1, p2, s1, s2)) {
        // or under it, and then the next one goes further down
        const gp_Pnt mid((p1.XYZ() + p2.XYZ()) / 2);
        return NearerSide.getValue()
            && gp_Vec(mid, plane.Location()).Dot(gp_Vec(plane.YDirection())) < 0;
    }
    return Callout::standsBelow(plane);
}

bool Dimension::planeIn(const gp_Ax3& view, double h, gp_Ax3& plane) const
{
    gp_Vec x;
    gp_Pnt p1, p2;
    TopoDS_Shape s1, s2;
    // Looked at nearly along the line there is no plane of that view
    return along(x, p1, p2, s1, s2) && std::fabs(gp_Vec(view.Direction()).Dot(x)) < 0.98
        && beside(view, h, x, p1, p2, s1, s2, plane);
}

bool Dimension::beside(const gp_Ax3& view, double h, gp_Vec x, const gp_Pnt& p1,
                       const gp_Pnt& p2, const TopoDS_Shape& s1, const TopoDS_Shape& s2,
                       gp_Ax3& plane) const
{
    // Read from the bottom or the right: along the view's right, or up
    double r = x.Dot(gp_Vec(view.XDirection()));
    if (r < -1e-9 || (std::fabs(r) <= 1e-9 && x.Dot(gp_Vec(view.YDirection())) < 0)) {
        x.Reverse();
    }
    const gp_Vec toward(view.Direction());
    gp_Vec z = toward - x * toward.Dot(x);
    if (z.Magnitude() < 1e-9) {
        return false;
    }
    z.Normalize();
    gp_Vec y = z.Crossed(x);
    // Beside the part on the view's up side, in front of both sides
    gp_Pnt mid((p1.XYZ() + p2.XYZ()) / 2);
    double ytop = -1e100, ztop = -1e100, ybottom = 1e100;
    for (const TopoDS_Shape* s : {&s1, &s2}) {
        for (TopExp_Explorer xp(*s, TopAbs_VERTEX); xp.More(); xp.Next()) {
            gp_Vec v(mid, BRep_Tool::Pnt(TopoDS::Vertex(xp.Current())));
            ytop = std::max(ytop, v.Dot(y));
            ybottom = std::min(ybottom, v.Dot(y));
            ztop = std::max(ztop, v.Dot(z));
        }
    }
    const double own[] = {ybottom, ytop};
    // Beside the whole part, not just the faces measured: a distance
    // between two holes' axes would be inside it, and dimensions landing
    // beside the part together are stacked a slot apart (autoSlot)
    for (auto f : references()) {
        const Bnd_Box& box = boxOf(f->part());
        if (box.IsVoid()) {
            continue;
        }
        double x0, y0, z0, x1, y1, z1;
        box.Get(x0, y0, z0, x1, y1, z1);
        for (int i = 0; i < 8; ++i) {
            gp_Vec v(mid, gp_Pnt(i & 1 ? x1 : x0, i & 2 ? y1 : y0, i & 4 ? z1 : z0));
            ytop = std::max(ytop, v.Dot(y));
            ybottom = std::min(ybottom, v.Dot(y));
            ztop = std::max(ztop, v.Dot(z));
        }
    }
    if (ytop < -1e99) {
        ytop = ybottom = ztop = 0;
    }
    // On the other side where that is nearer, the edge on the right on the
    // right; as near to both, up as ever. The value stands above its line, so
    // the line is further off there
    double at = ytop + 2 * h;
    if (NearerSide.getValue() && own[1] > -1e99
        && own[0] - ybottom < ytop - own[1] - Precision::Confusion()) {
        at = ybottom - 3 * h;
    }
    gp_Pnt origin = mid.Translated(y * at + z * (ztop + 0.05 * h));
    plane = gp_Ax3(origin, gp_Dir(z), gp_Dir(x));
    return true;
}
