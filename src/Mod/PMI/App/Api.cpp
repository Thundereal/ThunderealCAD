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

#include <cmath>
#include <cstring>
#include <algorithm>
#include <map>
#include <set>

#include <BRepBndLib.hxx>
#include <BRepGProp.hxx>
#include <Bnd_Box.hxx>
#include <GProp_GProps.hxx>
#include <gp_Ax3.hxx>
#include <Standard_Failure.hxx>
#include <TopLoc_Location.hxx>

#include <Base/Exception.h>
#include <App/Sentence.h>

#include <App/Document.h>
#include <App/GeoFeatureGroupExtension.h>
#include <App/WriteScope.h>
#include <App/GroupExtension.h>
#include <App/ElementNamingUtils.h>
#include <Mod/Part/App/BodyBase.h>
#include <Mod/Part/App/PartFeature.h>
#include <Mod/Part/App/TopoShape.h>

#include "AnnotationSet.h"
#include "Api.h"
#include "Callout.h"
#include "Dimension.h"
#include "Datum.h"
#include "GeometricTolerance.h"
#include "Geometry.h"
#include "Note.h"
#include "TolerancedFeature.h"
#include "View.h"

using namespace PMI;

namespace
{
/// The solid bodies of a Body, by type name: PMI does not link PartDesign
std::vector<App::DocumentObject*> solidBodiesOf(Part::BodyBase* body)
{
    std::vector<App::DocumentObject*> res;
    static const Base::Type type = Base::Type::fromName("PartDesign::SolidBody");
    if (!body || type.isBad()) {
        return res;
    }
    for (auto obj : body->Group.getValues()) {
        if (obj && obj->isDerivedFrom(type)) {
            res.push_back(obj);
        }
    }
    return res;
}

/// The same element: a face on the same surface, of the same area and
/// centre; an edge on the same curve, of the same length and centre; a
/// vertex at the same point
bool sameElement(const TopoDS_Shape& a, const TopoDS_Shape& b)
{
    if (a.ShapeType() != b.ShapeType()) {
        return false;
    }
    if (a.ShapeType() == TopAbs_VERTEX) {
        return Geom::sameSurface(Geom::ofElement(a), Geom::ofElement(b), 1e-6, 1e-9);
    }
    Primitive pa0 = Geom::ofElement(a), pb0 = Geom::ofElement(b);
    if (pa0.type != pb0.type
        || (pa0.type != Primitive::None && !Geom::sameSurface(pa0, pb0, 1e-6, 1e-9))) {
        return false;
    }
    GProp_GProps pa, pb;
    if (a.ShapeType() == TopAbs_FACE) {
        BRepGProp::SurfaceProperties(a, pa);
        BRepGProp::SurfaceProperties(b, pb);
    }
    else {
        BRepGProp::LinearProperties(a, pa);
        BRepGProp::LinearProperties(b, pb);
    }
    return std::fabs(pa.Mass() - pb.Mass()) < 1e-6 * std::max(1.0, pa.Mass())
        && pa.CentreOfMass().Distance(pb.CentreOfMass()) < 1e-6;
}

const char* elementType(const TopoDS_Shape& s)
{
    switch (s.ShapeType()) {
        case TopAbs_FACE:
            return "Face";
        case TopAbs_EDGE:
            return "Edge";
        case TopAbs_VERTEX:
            return "Vertex";
        default:
            return nullptr;
    }
}

/// How far down \a subname from \a obj leads to \a part, or to a link to it:
/// the start of the subname, as \a down. False if it does not come by there
bool wayTo(App::DocumentObject* obj, const std::string& subname, const App::DocumentObject* part,
           std::string& down)
{
    std::vector<int> sizes;
    const auto way = obj->getSubObjectList(subname.c_str(), &sizes);
    auto at = std::find_if(way.begin(), way.end(), [part](App::DocumentObject* one) {
        return one && (one == part || one->getLinkedObject(true) == part);
    });
    if (at == way.end()) {
        return false;
    }
    down = subname.substr(0, sizes[at - way.begin()]);
    return true;
}
}  // namespace

bool Api::solidReference(App::DocumentObject* obj, const std::string& subname,
                         App::DocumentObject*& solid, std::string& face, std::string& why)
{
    solid = nullptr;
    face.clear();
    if (!obj) {
        why = "nothing picked";
        return false;
    }
    App::DocumentObject* owner = nullptr;
    Part::TopoShape picked;
    try {
        picked = Part::Feature::getTopoShape(obj, subname.c_str(), true, nullptr, &owner);
    }
    catch (const Base::Exception& e) {
        why = e.what();
        return false;
    }
    const char* type = picked.isNull() ? nullptr : elementType(picked.getShape());
    if (!type) {
        why = "pick a face, an edge or a vertex";
        return false;
    }
    // A face of a Body's feature: the solid body holding it
    auto body = owner ? Part::BodyBase::findBodyOf(owner) : nullptr;
    if (!body && obj->isDerivedFrom<Part::BodyBase>()) {
        body = static_cast<Part::BodyBase*>(obj);
    }
    std::vector<App::DocumentObject*> candidates;
    if (body) {
        candidates = solidBodiesOf(body);
        if (candidates.empty()) {
            why = "the Body has no solid body yet: recompute it once it holds an annotation set";
            return false;
        }
    }
    else {
        candidates.push_back(owner ? owner : obj);
    }
    // Compared in the same coordinates: the solid body's shape as the pick
    // was taken, both placed the same way. The pick may have come through
    // what the part is in, moved or turned -- an App::Part, an assembly, a
    // link: it is taken from the part down
    std::string down;
    if (App::DocumentObject* part = body ? static_cast<App::DocumentObject*>(body) : owner;
        part && part != obj && wayTo(obj, subname, part, down)) {
        const auto own =
            Part::Feature::getTopoShape(part, subname.substr(down.size()).c_str(), true);
        if (!own.isNull()) {
            picked = own;
        }
    }
    for (auto cand : candidates) {
        Part::TopoShape shape = Part::Feature::getTopoShape(cand);
        if (body) {
            // The pick came through the Body's placement
            shape = Part::Feature::getTopoShape(body, (std::string(cand->getNameInDocument()) + ".").c_str());
        }
        auto elements = Geom::elements(shape.getShape(), type);
        for (std::size_t i = 0; i < elements.size(); ++i) {
            if (sameElement(elements[i], picked.getShape())) {
                solid = cand;
                face = type + std::to_string(i + 1);
                return true;
            }
        }
    }
    why = std::string("the ") + (type[0] == 'F' ? "face" : type[0] == 'E' ? "edge" : "vertex")
        + " is on no solid of the part";
    return false;
}

Base::Placement Api::space(App::DocumentObject* part)
{
    return spaceAt(nullptr, std::string(), part);
}

Base::Placement Api::spaceAt(App::DocumentObject* obj, const std::string& subname,
                             App::DocumentObject* solid)
{
    // A Body is in none itself
    auto body = freecad_cast<Part::BodyBase*>(solid);
    if (!body) {
        body = Part::BodyBase::findBodyOf(solid);
    }
    App::DocumentObject* part = body ? static_cast<App::DocumentObject*>(body) : solid;
    Base::Placement seen;
    std::string down;
    Base::Matrix4D at;
    if (obj && wayTo(obj, subname, part, down)
        && obj->getSubObject(down.c_str(), nullptr, &at, true)) {
        seen = Base::Placement(at);
        if (auto group = App::GeoFeatureGroupExtension::getGroupOfObject(obj)) {
            seen = App::GeoFeature::getGlobalPlacement(group) * seen;
        }
    }
    else {
        seen = App::GeoFeature::getGlobalPlacement(part);
    }
    // A Body's annotations are in it, another shape's beside it
    auto geo = body ? nullptr : freecad_cast<App::GeoFeature*>(part);
    return geo ? seen * geo->Placement.getValue().inverse() : seen;
}

AnnotationSet* Api::getSet(App::DocumentObject* part, bool create)
{
    if (!part || !part->getDocument()) {
        return nullptr;
    }
    // A solid body's set is its Body's
    App::DocumentObject* target = part;
    if (auto body = Part::BodyBase::findBodyOf(part)) {
        if (!part->isDerivedFrom<Part::BodyBase>()) {
            target = body;
        }
    }
    if (auto set = AnnotationSet::find(target)) {
        return set;
    }
    if (!create) {
        return nullptr;
    }
    auto doc = part->getDocument();
    auto set = static_cast<AnnotationSet*>(
        doc->addObject(AnnotationSet::getClassTypeId().getName(), "PMI"));
    if (target->isDerivedFrom<Part::BodyBase>()) {
        if (auto group = target->getExtensionByType<App::GroupExtension>(true)) {
            group->addObject(set);
        }
    }
    else {
        // Beside the shape: in its App::Part, else its plain group, if it has
        // one -- a set outside the Part would link into it out of scope
        auto group = App::GeoFeatureGroupExtension::getGroupOfObject(target);
        if (!group) {
            group = App::GroupExtension::getGroupOfObject(target);
        }
        if (auto ext = group ? group->getExtensionByType<App::GroupExtension>(true) : nullptr) {
            ext->addObject(set);
        }
    }
    set->Part.setValue(target);
    return set;
}

namespace
{
/// Whether \a kind is one and \a solid has \a faces: throws if not. True
/// if it is the whole part
bool checkPlace(App::DocumentObject* solid, const std::vector<std::string>& faces,
                const char* kind)
{
    // A kind that is none would be taken for the first, and made again each
    // time; a face the solid has not is a feature broken from the start
    if (kind) {
        bool known = false;
        for (const char** k = ElementReference::KindEnums; *k; ++k) {
            known = known || std::strcmp(*k, kind) == 0;
        }
        if (!known) {
            THROWM(Base::ValueError, std::string("PMI: no kind of feature '") + kind + "'");
        }
    }
    if (solid) {
        for (auto& face : faces) {
            bool found = false;
            try {
                found = !Part::Feature::getTopoShape(solid, face.c_str(), true).isNull();
            }
            catch (const Base::Exception&) {
            }
            catch (const Standard_Failure&) {
            }
            if (!found) {
                THROWM(Base::ValueError, "PMI: " + std::string(solid->getNameInDocument())
                                             + " has no element '" + face + "'");
            }
        }
    }
    // The whole part names no face; any other kind is of the faces named
    const bool whole = kind && std::strcmp(kind, "WholePart") == 0;
    if (whole && !faces.empty()) {
        THROWM(Base::ValueError, "PMI: a feature that is the whole part names no element");
    }
    return whole;
}
}  // namespace

bool Api::refer(ReferenceSide& side, App::DocumentObject* solid,
                const std::vector<std::string>& faces, const char* kind)
{
    const bool whole = checkPlace(solid, faces, kind);
    if (!solid || (faces.empty() && !whole)) {
        return false;
    }
    if (whole) {
        side.References.setValues({solid}, {std::string()});
    }
    else {
        std::vector<App::DocumentObject*> objs(faces.size(), solid);
        side.References.setValues(objs, faces);
    }
    side.Kind.setValue(kind ? kind : ElementReference::KindEnums[0]);
    return true;
}

int Api::dropUnusedFeatures(App::Document& doc)
{
    // The document's own housekeeping: no step to undo, and nothing to
    // compute again -- an annotation, a set that listed a Feature object and
    // what the set is in are as they were before
    std::set<App::DocumentObject*> touched;
    for (auto obj : doc.getObjects()) {
        if (obj->isTouched()) {
            touched.insert(obj);
        }
    }
    App::WriteScope bookkeeping(App::WriteCause::Bookkeeping);
    // Each annotation takes over what its objects hold, as they hold it
    for (auto obj : doc.getObjectsOfType(Annotation::getClassTypeId())) {
        static_cast<Annotation*>(obj)->adoptLegacyFeatures();
    }
    std::vector<std::string> names;
    for (auto obj : doc.getObjectsOfType(TolerancedFeature::getClassTypeId())) {
        bool used = false;
        for (auto in : obj->getInList()) {
            // A set, a group lists it; anything else is on it
            used = used || !in->hasExtension(App::GroupExtension::getExtensionClassTypeId());
        }
        if (!used && obj->getNameInDocument()) {
            names.emplace_back(obj->getNameInDocument());
        }
    }
    for (auto& name : names) {
        doc.removeObject(name.c_str());
    }
    for (auto obj : doc.getObjects()) {
        if (obj->isTouched() && !touched.count(obj)) {
            obj->purgeTouched();
        }
    }
    return static_cast<int>(names.size());
}

TolerancedFeature* Api::feature(AnnotationSet* set, App::DocumentObject* solid,
                                const std::vector<std::string>& faces, const char* kind)
{
    const bool whole = checkPlace(solid, faces, kind);
    if (!set || !solid || (faces.empty() && !whole)) {
        return nullptr;
    }
    for (auto feat : set->features()) {
        if (feat->reference().refersTo(solid, faces)
            && (!kind || std::string(feat->reference().kindName()) == kind)) {
            return feat;
        }
    }
    auto doc = set->getDocument();
    auto feat = static_cast<TolerancedFeature*>(
        doc->addObject(TolerancedFeature::getClassTypeId().getName(), "Feature"));
    set->addObject(feat);
    if (whole) {
        feat->References.setValues({solid}, {std::string()});
    }
    else {
        std::vector<App::DocumentObject*> objs(faces.size(), solid);
        feat->References.setValues(objs, faces);
    }
    if (kind) {
        feat->Kind.setValue(kind);
    }
    return feat;
}

namespace
{
/// The usual size of lettering for \a height, none larger than \a most. The
/// sizes are some 1.4 times apart: one up to 1.12 times the height is taken,
/// halfway would be 1.18, as text too large is in the way more than small text
double usualSize(double height, double most)
{
    static const double sizes[] = {1.0, 1.4, 1.8, 2.5, 3.5, 5.0, 7.0};
    const double limit = std::min(1.12 * height, most) * (1 + 1e-9);
    const int decade = static_cast<int>(std::floor(std::log10(limit)));
    double best = height;
    for (int d = decade - 1; d <= decade; ++d) {
        for (double size : sizes) {
            const double one = size * std::pow(10.0, d);
            if (one <= limit) {
                best = one;
            }
        }
    }
    // 1.4000000000000001e-1 is 0.14
    return std::stod(std::to_string(best * 1e6)) / 1e6;
}
}  // namespace

double Api::textHeightFor(const App::DocumentObject* part, double divisor)
{
    constexpr double fallback = 3.5;
    auto topo = part ? Part::Feature::getTopoShape(part) : Part::TopoShape();
    if (topo.isNull() || !(divisor > 0)) {
        return fallback;
    }
    // In its own axes: turned in the document it is no larger
    const TopoDS_Shape shape = topo.getShape().Located(TopLoc_Location());
    Bnd_Box box;
    try {
        BRepBndLib::Add(shape, box);
    }
    catch (const Standard_Failure&) {
        return fallback;
    }
    if (box.IsVoid() || box.IsOpen()) {
        return fallback;
    }
    box.SetGap(0.0);
    double x0, y0, z0, x1, y1, z1;
    box.Get(x0, y0, z0, x1, y1, z1);
    double size[] = {x1 - x0, y1 - y0, z1 - z0};
    std::sort(std::begin(size), std::end(size));
    const double diagonal = std::sqrt(size[0] * size[0] + size[1] * size[1] + size[2] * size[2]);
    // An endless one is a plane or a line as large as OCCT makes them
    if (!(diagonal > 1e-6) || diagonal > 1e9) {
        return fallback;
    }
    const double most = size[1] > 1e-6 * diagonal ? size[1] / 4 : diagonal;
    return usualSize(std::min(diagonal / divisor, most), most);
}

double Api::textHeight(AnnotationSet* set, double divisor)
{
    if (!set) {
        return 3.5;
    }
    if (set->TextHeight.getValue() > 0) {
        return set->TextHeight.getValue();
    }
    std::map<double, int> had;
    double height = 0;
    int most = 0;
    for (auto obj : set->Group.getValues()) {
        auto callout = freecad_cast<Callout*>(obj);
        const double h = callout ? callout->TextHeight.getValue() : 0;
        if (h > 0 && ++had[h] >= most) {
            most = had[h];
            height = h;
        }
    }
    if (height <= 0) {
        height = textHeightFor(set->getPart(), divisor);
    }
    set->TextHeight.setValue(height);
    return height;
}

std::string Api::nextDatumLetter(AnnotationSet* set, App::DocumentObject* solid)
{
    std::set<std::string> used;
    if (set) {
        for (auto obj : set->Group.getValues()) {
            if (auto datum = freecad_cast<Datum*>(obj)) {
                if (!solid || datum->solid() == solid) {
                    used.insert(datum->Letter.getStrValue());
                }
            }
        }
    }
    bool asme = set && set->isASME();
    for (char c = 'A'; c <= 'Z'; ++c) {
        if (asme && (c == 'I' || c == 'O' || c == 'Q')) {
            continue;
        }
        std::string s(1, c);
        if (!used.count(s)) {
            return s;
        }
    }
    // Past Z: AA, AB, ... AZ, BA, ... (ASME Y14.5 7.11), without its I, O, Q
    auto legal = [asme](char c) {
        return !(asme && (c == 'I' || c == 'O' || c == 'Q'));
    };
    for (char a = 'A'; a <= 'Z'; ++a) {
        for (char b = 'A'; legal(a) && b <= 'Z'; ++b) {
            std::string s {a, b};
            if (legal(b) && !used.count(s)) {
                return s;
            }
        }
    }
    return std::string();
}

App::DocumentObject* Api::frame(AnnotationSet* set, const std::vector<std::string>& compartments)
{
    if (!set || compartments.empty()) {
        return nullptr;
    }
    auto trim = [](std::string v) {
        v.erase(std::remove(v.begin(), v.end(), ' '), v.end());
        return v;
    };
    std::vector<std::string> want;
    for (auto& c : compartments) {
        want.push_back(trim(c));
    }
    for (auto obj : set->Group.getValues()) {
        if (auto drf = freecad_cast<DatumReferenceFrame*>(obj)) {
            std::vector<std::string> have;
            for (auto& c : drf->Compartments.getValues()) {
                have.push_back(trim(c));
            }
            if (have == want) {
                return drf;
            }
        }
    }
    auto drf = static_cast<DatumReferenceFrame*>(set->getDocument()->addObject(
        DatumReferenceFrame::getClassTypeId().getName(), "DatumSystem"));
    set->addObject(drf);
    drf->Compartments.setValues(want);
    return drf;
}

std::vector<Api::DimensionChoice> Api::dimensionsOn(App::DocumentObject* part,
                                                    const std::vector<std::string>& subs,
                                                    std::string& why)
{
    std::vector<DimensionChoice> out;
    if (!part || subs.empty()) {
        why = "nothing to measure";
        return out;
    }
    std::vector<Primitive> all;
    for (auto& sub : subs) {
        auto shape = Part::Feature::getTopoShape(part, sub.c_str(), true).getShape();
        if (shape.IsNull()) {
            why = "the part has no " + sub;
            return out;
        }
        all.push_back(Geom::ofElement(shape));
    }
    auto size = [&out](long type) {
        out.push_back({type});
    };
    if (all.size() == 1) {
        // The size its surface has: none for a plane or a point alone. An
        // edge that is no circle has its length, an arc of one its radius
        const bool edge = subs[0].rfind("Edge", 0) == 0;
        switch (all[0].type) {
            case Primitive::Cylinder:
                size(Dimension::Diameter);
                size(Dimension::Radius);
                break;
            case Primitive::Circle:
                size(all[0].open ? Dimension::Radius : Dimension::Diameter);
                size(all[0].open ? Dimension::Diameter : Dimension::Radius);
                break;
            case Primitive::Sphere:
                size(Dimension::SphericalDiameter);
                size(Dimension::SphericalRadius);
                break;
            case Primitive::Torus:
                size(Dimension::Radius);
                break;
            case Primitive::Cone:
                size(Dimension::AngularSize);
                break;
            default:
                break;
        }
        if (edge) {
            size(Dimension::CurveLength);
        }
        if (out.empty()) {
            why = "one face has a size when it is a cylinder, a sphere, a cone or a fillet, "
                  "and an edge its length; a distance is between two elements";
        }
        return out;
    }

    // Holes of one size, "4X" -- of two the distance comes first -- or one
    // hole at more than one of its faces and rims
    const int holes = Geom::equalHoles(all);
    // Arcs, each of a circle of its own: rounded corners, "4X R5". Two of one
    // circle are its rim in halves, a diameter
    const bool arcs = holes == int(all.size())
        && std::all_of(all.begin(), all.end(), [](const Primitive& p) { return p.open; });
    auto round = [&]() {
        size(arcs ? Dimension::Radius : Dimension::Diameter);
        size(arcs ? Dimension::Diameter : Dimension::Radius);
    };
    if (holes == 1 || holes > 2) {
        round();
    }
    // Two faces facing apart, a pattern of such pairs, a slot
    double apart = 0;
    if (out.empty() && Geom::width(all, apart)) {
        size(Dimension::Width);
    }
    if (all.size() == 2 && holes != 1) {
        const auto& a = all[0];
        const auto& b = all[1];
        const bool parallel = a.dir.IsParallel(b.dir, 1e-9) || a.isAxial() || b.isAxial()
            || a.type == Primitive::Point || b.type == Primitive::Point;
        auto kind = [](const Primitive& p) {
            return long(p.type == Primitive::Cylinder ? ElementReference::Axis
                                                      : ElementReference::Integral);
        };
        out.push_back({parallel ? Dimension::Distance : Dimension::Angle, true, kind(a), kind(b)});
    }
    if (holes == 2 && all.size() >= 2) {
        round();
    }
    if (out.empty()) {
        why = std::to_string(all.size())
            + " elements make one dimension when they are holes of the same diameter, arcs of "
              "the same radius, or the faces of a slot; a distance is between two";
    }
    return out;
}

bool Api::ownLines(const Callout* callout)
{
    auto dim = freecad_cast<const Dimension*>(callout);
    return dim
        && (!dim->isSize() || dim->getType() == Dimension::Width
            || (dim->getType() == Dimension::CurveLength && dim->isStraight()));
}

Callout* Api::stackUnder(const Callout* callout)
{
    // Its own lines, or its own point: a linear dimension, a datum target.
    // A width and a straight edge's length are of one feature, as a
    // diameter is, and drawn as a distance is: a second one on the same edge
    // stood under the first, in its plane, also when it was put on an edge
    // that plane does not hold (1142)
    auto apart = [](const Callout* c) {
        auto dim = freecad_cast<const Dimension*>(c);
        return (dim && !dim->isSize()) || c->isDerivedFrom<DatumTarget>();
    };
    if (!callout || apart(callout) || ownLines(callout)) {
        return nullptr;
    }
    auto set = callout->getSet();
    const ElementReference* feature = callout->calloutReference();
    if (!set || !feature) {
        return nullptr;
    }
    Callout* under = nullptr;
    for (auto obj : set->Group.getValues()) {
        auto c = freecad_cast<Callout*>(obj);
        if (!c || c == callout || apart(c)
            || !ElementReference::samePlace(c->calloutReference(), feature)) {
            continue;
        }
        under = c;
    }
    return under;
}

std::vector<const ElementReference*> Api::referencesOf(const Callout* callout)
{
    std::vector<const ElementReference*> out;
    if (auto dim = freecad_cast<const Dimension*>(callout)) {
        out = dim->references();
    }
    else if (callout) {
        if (auto f = callout->calloutReference()) {
            out.push_back(f);
        }
    }
    return out;
}

namespace
{
/// The way \a callout faces where it is placed automatically by itself, as
/// it is now; false where it is not: put by hand, or under another
bool autoFacing(const Callout* callout, gp_Dir& z)
{
    gp_Ax3 plane;
    gp_Pnt target;
    const double h = callout->TextHeight.getValue() > 0 ? callout->TextHeight.getValue() : 3.5;
    if (!callout->AutoPlace.getValue() || callout->attachedParent()
        || !callout->autoPlane(h, plane, target)) {
        return false;
    }
    z = plane.Direction();
    return true;
}

/// Whether \a change turns \a callout, automatically placed
template<typename Change>
bool turnedBy(const Callout* callout, Change change)
{
    gp_Dir before, after;
    const bool placed = autoFacing(callout, before);
    change();
    return placed && autoFacing(callout, after) && !after.IsEqual(before, 1e-6);
}
}  // namespace

bool Api::slanted(const View* view)
{
    // By the part's own axes, which for a plain shape that stands turned are
    // not those its annotations are in (View::frame())
    Base::Rotation turn = (view->toOwnPlace() * view->Camera.getValue()).getRotation();
    auto set = view->getSet();
    if (auto part = set ? set->getPart() : nullptr) {
        turn = App::GeoFeature::getGlobalPlacement(part).getRotation().inverse() * turn;
    }
    const Base::Vector3d z = turn.multVec(Base::Vector3d(0, 0, 1));
    return std::max({std::fabs(z.x), std::fabs(z.y), std::fabs(z.z)}) < 1 - 1e-6;
}

std::vector<Callout*> Api::facing(const View* view)
{
    std::vector<Callout*> res;
    auto set = view ? view->getSet() : nullptr;
    if (!set) {
        return res;
    }
    // A camera is a float's worth of precise, and turned by hand to a face
    // it is not
    const gp_Dir z = view->frame().Direction();
    const Base::Vector3d toward(z.X(), z.Y(), z.Z());
    // From a slant: seen from its front, and not nearly from its edge
    const double least = slanted(view) ? 0.1 : 1 - 1e-6;
    for (auto obj : set->Group.getValues()) {
        auto callout = freecad_cast<Callout*>(obj);
        if (callout
            && callout->Plane.getValue().getRotation().multVec(Base::Vector3d(0, 0, 1)) * toward
                > least) {
            res.push_back(callout);
        }
    }
    return res;
}

namespace
{
/// \a callouts, each datum with its targets after it. With \a view, about to
/// come into it: a target brings its datum too, unless that is in there
std::vector<Callout*> withTargets(const std::vector<Callout*>& callouts, const View* view)
{
    std::vector<Callout*> res;
    auto add = [&res](Callout* callout) {
        if (std::find(res.begin(), res.end(), callout) == res.end()) {
            res.push_back(callout);
        }
    };
    for (auto callout : callouts) {
        auto datum = freecad_cast<Datum*>(callout);
        if (auto target = freecad_cast<DatumTarget*>(callout); target && view) {
            datum = target->getDatum();
            if (datum && datum->inView(view)) {
                datum = nullptr;
            }
        }
        if (datum) {
            add(datum);
            for (auto target : datum->getTargets()) {
                add(target);
            }
        }
        add(callout);
    }
    return res;
}
}  // namespace

int Api::show(View* view, const std::vector<Callout*>& callouts)
{
    int count = 0;
    auto set = view ? view->getSet() : nullptr;
    for (auto callout : withTargets(callouts, view)) {
        if (!callout || !set || callout->getSet() != set || callout->inView(view)) {
            continue;
        }
        auto views = callout->Views.getValues();
        views.push_back(view);
        if (turnedBy(callout, [&]() { callout->Views.setValues(views); })) {
            // Not by its automatic position first: the view's switch goes,
            // unless what is in the view already stands by it
            bool needed = false;
            view->AnnotationPlane.setValue(false);
            for (auto obj : view->members()) {
                auto other = freecad_cast<Callout*>(obj);
                needed = needed || (other && other != callout
                    && turnedBy(other, [&]() { view->AnnotationPlane.setValue(true); }));
                view->AnnotationPlane.setValue(false);
            }
            if (needed) {
                view->AnnotationPlane.setValue(true);
                callout->AutoPlace.setValue(false);
            }
        }
        ++count;
    }
    return count;
}

int Api::hide(View* view, const std::vector<Callout*>& callouts)
{
    int count = 0;
    for (auto callout : withTargets(callouts, nullptr)) {
        if (!callout || !view || !callout->inView(view)) {
            continue;
        }
        auto views = callout->Views.getValues();
        views.erase(std::remove(views.begin(), views.end(), view), views.end());
        if (turnedBy(callout, [&]() { callout->Views.setValues(views); })) {
            callout->AutoPlace.setValue(false);
        }
        ++count;
    }
    return count;
}

Datum* Api::moveTargets(const std::vector<DatumTarget*>& targets, Datum* datum, std::string& why)
{
    std::vector<DatumTarget*> moved;
    for (auto target : targets) {
        if (target && std::find(moved.begin(), moved.end(), target) == moved.end()) {
            moved.push_back(target);
        }
    }
    auto set = moved.empty() ? nullptr : moved.front()->getSet();
    if (!set) {
        why = App::sentence(QT_TRANSLATE_NOOP("App", "there is no datum target of a part to move"));
        return nullptr;
    }
    for (auto target : moved) {
        if (target->getSet() != set || (datum && datum->getSet() != set)) {
            why = App::sentence(QT_TRANSLATE_NOOP("App", "a target and its datum are of one part"));
            return nullptr;
        }
        auto from = target->getDatum();
        if (target->isFreezed() || (from && from->isFreezed()) || (datum && datum->isFreezed())) {
            why = App::sentence(QT_TRANSLATE_NOOP("App", "frozen, it is not changed"));
            return nullptr;
        }
    }
    // In the order of their numbers, whichever was picked first
    std::stable_sort(moved.begin(), moved.end(), [](const DatumTarget* a, const DatumTarget* b) {
        return a->Number.getValue() < b->Number.getValue();
    });
    const bool fresh = !datum;
    if (fresh) {
        auto first = moved.front();
        auto solid = AnnotationSet::solidOf(first->calloutReference());
        const std::string letter =
            nextDatumLetter(set, const_cast<App::DocumentObject*>(solid));
        datum = freecad_cast<Datum*>(set->getDocument()->addObject("PMI::Datum", "Datum"));
        if (!datum) {
            why = App::sentence(QT_TRANSLATE_NOOP("App", "no datum could be made"));
            return nullptr;
        }
        set->addObject(datum);
        datum->Letter.setValue(letter);
        datum->TextHeight.setValue(first->TextHeight.getValue());
        datum->Views.setValues(first->Views.getValues());
    }
    std::set<Datum*> left;
    for (auto target : moved) {
        auto from = target->getDatum();
        if (from == datum) {
            continue;
        }
        if (from) {
            auto rest = from->Targets.getValues();
            rest.erase(std::remove(rest.begin(), rest.end(), target), rest.end());
            from->Targets.setValues(rest);
            left.insert(from);
        }
        long last = 0;
        bool taken = false;
        for (auto other : datum->getTargets()) {
            last = std::max(last, other->Number.getValue());
            taken = taken || other->Number.getValue() == target->Number.getValue();
        }
        if (fresh || taken) {
            target->Number.setValue(last + 1);
        }
        auto now = datum->Targets.getValues();
        now.push_back(target);
        datum->Targets.setValues(now);
        // Where the datum is seen, there and nowhere else
        for (auto obj : set->Group.getValues()) {
            auto view = freecad_cast<View*>(obj);
            if (view && datum->inView(view) != target->inView(view)) {
                datum->inView(view) ? show(view, {target}) : hide(view, {target});
            }
        }
        target->touch();
    }
    for (auto from : left) {
        from->touch();
    }
    datum->touch();
    return datum;
}

int Api::lookFrom(View* view, const Base::Placement& camera)
{
    if (!view) {
        return 0;
    }
    std::vector<Callout*> members;
    for (auto obj : view->members()) {
        if (auto callout = freecad_cast<Callout*>(obj)) {
            members.push_back(callout);
        }
    }
    // Which stand by its plane: those that would turn without it
    std::vector<Callout*> bound;
    if (view->AnnotationPlane.getValue()) {
        for (auto callout : members) {
            if (turnedBy(callout, [&]() { view->AnnotationPlane.setValue(false); })) {
                bound.push_back(callout);
            }
            view->AnnotationPlane.setValue(true);
        }
    }
    const Base::Placement was = view->Camera.getValue();
    const bool wasSlanted = slanted(view);
    view->Camera.setValue(camera);
    if (!slanted(view)) {
        if (wasSlanted && !view->AnnotationPlane.getValue()) {
            // As a view made from here has it: what lies on edge to the
            // reader in it is of no use there. One that has its plane by
            // another of its views keeps it, that view the first from now on
            std::vector<std::pair<Callout*, gp_Dir>> stood;
            for (auto callout : members) {
                gp_Dir z;
                if (callout->planeView()) {
                    auto views = callout->Views.getValues();
                    views.erase(std::remove(views.begin(), views.end(), view), views.end());
                    views.push_back(view);
                    if (views != callout->Views.getValues()) {
                        callout->Views.setValues(views);
                    }
                }
                else if (autoFacing(callout, z)) {
                    stood.emplace_back(callout, z);
                }
            }
            view->AnnotationPlane.setValue(true);
            return int(std::count_if(stood.begin(), stood.end(), [](const auto& it) {
                gp_Dir z;
                return autoFacing(it.first, z) && !z.IsEqual(it.second, 1e-6);
            }));
        }
        return was.getRotation().isSame(camera.getRotation(), 1e-9) ? 0 : int(bound.size());
    }
    if (view->AnnotationPlane.getValue()) {
        view->AnnotationPlane.setValue(false);
        for (auto callout : bound) {
            callout->AutoPlace.setValue(false);
        }
    }
    return 0;
}

std::vector<Api::Applies> Api::query(const App::DocumentObject* solid, const std::string& face)
{
    std::vector<Applies> out;
    auto set = solid ? AnnotationSet::find(solid) : nullptr;
    if (!set) {
        return out;
    }
    const std::string name = Data::oldElementName(face.c_str());
    auto holds = [&](const ElementReference* f) {
        const auto& objs = f->references().getValues();
        // The whole part holds every face of it
        if (f->getKind() == ElementReference::WholePart) {
            return !objs.empty() && objs.front() == solid;
        }
        auto subs = f->references().getSubValues(false);
        for (std::size_t i = 0; i < objs.size() && i < subs.size(); ++i) {
            if (objs[i] == solid && Data::oldElementName(subs[i].c_str()) == name) {
                return true;
            }
        }
        return false;
    };
    std::set<const Callout*> seen;
    std::set<std::string> letters;
    for (auto obj : set->Group.getValues()) {
        auto c = freecad_cast<Callout*>(obj);
        if (!c) {
            continue;
        }
        for (auto f : referencesOf(c)) {
            if (holds(f)) {
                const bool whole = f->getKind() == ElementReference::WholePart;
                out.push_back({c, whole ? "all over" : "on"});
                seen.insert(c);
                if (auto datum = freecad_cast<Datum*>(c)) {
                    letters.insert(datum->Letter.getStrValue());
                }
                break;
            }
        }
    }
    if (letters.empty()) {
        return out;
    }
    for (auto obj : set->Group.getValues()) {
        auto gt = freecad_cast<GeometricTolerance*>(obj);
        if (!gt || seen.count(gt) || AnnotationSet::solidOf(gt->getReference()) != solid) {
            continue;
        }
        auto drf = gt->getDatumSystem();
        std::vector<DatumReferenceFrame::Compartment> comps;
        std::string why;
        if (!drf || !drf->parse(comps, why)) {
            continue;
        }
        std::string cited;
        for (auto& comp : comps) {
            for (auto& d : comp.datums) {
                if (letters.count(d) && cited.find(d) == std::string::npos) {
                    cited += cited.empty() ? d : ", " + d;
                }
            }
        }
        if (!cited.empty()) {
            out.push_back({gt, "datum " + cited});
        }
    }
    return out;
}

std::vector<Api::FaceCoverage> Api::coverage(const AnnotationSet* set)
{
    std::vector<FaceCoverage> out;
    auto part = set ? set->getPart() : nullptr;
    if (!part) {
        return out;
    }
    std::vector<App::DocumentObject*> solids;
    if (auto body = freecad_cast<Part::BodyBase*>(part)) {
        solids = solidBodiesOf(body);
    }
    else {
        solids.push_back(part);
    }
    // The faces a callout is on, by solid; a solid a callout is all over
    std::map<const App::DocumentObject*, std::set<std::string>> on;
    std::set<const App::DocumentObject*> allOver;
    for (auto obj : set->Group.getValues()) {
        auto c = freecad_cast<Callout*>(obj);
        if (!c) {
            continue;
        }
        for (auto f : referencesOf(c)) {
            const auto& objs = f->references().getValues();
            if (f->getKind() == ElementReference::WholePart) {
                if (!objs.empty()) {
                    allOver.insert(objs.front());
                }
                continue;
            }
            auto subs = f->references().getSubValues(false);
            for (std::size_t i = 0; i < objs.size() && i < subs.size(); ++i) {
                on[objs[i]].insert(Data::oldElementName(subs[i].c_str()));
            }
        }
    }
    const std::string general = set->GeneralTolerance.getStrValue();
    const bool hasGeneral = general.find_first_not_of(" \t") != std::string::npos;
    for (auto solid : solids) {
        unsigned long count = 0;
        try {
            count = Part::Feature::getTopoShape(solid).countSubShapes(TopAbs_FACE);
        }
        catch (const Base::Exception&) {
        }
        catch (const Standard_Failure&) {
        }
        const auto& faces = on[solid];
        for (unsigned long i = 1; i <= count; ++i) {
            std::string face = "Face" + std::to_string(i);
            Coverage how = Coverage::None;
            if (allOver.count(solid) || faces.count(face)) {
                how = Coverage::Annotated;
            }
            else if (hasGeneral) {
                how = Coverage::General;
            }
            out.push_back({solid, std::move(face), how});
        }
    }
    return out;
}
