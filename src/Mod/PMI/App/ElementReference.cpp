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
#include <cmath>
#include <set>

#include <BRep_Builder.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepBuilderAPI_Transform.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Iterator.hxx>
#include <gp_Trsf.hxx>
#include <gp_Vec.hxx>

#include <App/Document.h>
#include <App/ElementNamingUtils.h>
#include <App/IndexedName.h>
#include <App/MappedElement.h>
#include <Base/Console.h>
#include <Mod/Part/App/BodyBase.h>
#include <Mod/Part/App/PartFeature.h>
#include <Mod/Part/App/TopoShape.h>

#include "Geometry.h"
#include "ElementReference.h"
#include "TolerancedFeature.h"

FC_LOG_LEVEL_INIT("PMI", true, true)

using namespace PMI;

const char* ElementReference::KindEnums[] = {"Integral",
                                             "Axis",
                                             "CentrePlane",
                                             "CentrePoint",
                                             "Apex",
                                             "Group",
                                             "AllAround",
                                             "Between",
                                             "WholePart",
                                             nullptr};

ElementReference::ElementReference(const App::DocumentObject* holder,
                                   const Properties& properties)
    : _holder(holder)
    , _p(properties)
{}

App::DocumentObject* ElementReference::part() const
{
    const auto& objs = _p.references.getValues();
    return objs.empty() ? nullptr : objs.front();
}

void ElementReference::setState(Annotation::StateValue state, const std::string& message)
{
    if (_p.state.getValue() != state) {
        _p.state.setValue(static_cast<long>(state));
    }
    if (_p.message.getStrValue() != message) {
        _p.message.setValue(message);
    }
}

namespace
{
std::string mappedNameOf(const App::ShadowSub& shadow)
{
    std::string name = Data::newElementName(shadow.first.c_str());
    const char* mapped = Data::isMappedElement(name.c_str());
    return mapped ? std::string(mapped) : std::string();
}

std::string stripMissing(const std::string& sub)
{
    const std::string& prefix = Data::missingPrefix();
    if (sub.compare(0, prefix.size(), prefix) == 0) {
        return sub.substr(prefix.size());
    }
    return sub;
}

/// The type of element a reference names: "Face", "Edge" or "Vertex"
std::string typeOf(const std::string& sub)
{
    Data::IndexedName name(sub.c_str());
    return name ? std::string(name.getType()) : std::string();
}

/// The face, edge or vertex \a sub names on \a obj
Part::TopoShape elementOf(App::DocumentObject* obj, const std::string& sub)
{
    if (!obj || sub.empty() || Data::hasMissingElement(sub.c_str())) {
        return Part::TopoShape();
    }
    try {
        auto shape = Part::Feature::getTopoShape(obj, sub.c_str(), true);
        if (!shape.isNull()) {
            auto t = shape.getShape().ShapeType();
            if (t == TopAbs_FACE || t == TopAbs_EDGE || t == TopAbs_VERTEX) {
                return shape;
            }
        }
    }
    catch (const Base::Exception&) {
    }
    catch (const Standard_Failure&) {
    }
    return Part::TopoShape();
}
/// A solid rolled back -- its tip not its last feature -- is being edited at
/// an earlier step: its faces are not the part's, and nothing is resolved
/// against them (docs/GDandT.md sec 7)
bool rolledBack(const App::DocumentObject* obj)
{
    if (!obj || obj->isDerivedFrom<Part::BodyBase>()) {
        return false;
    }
    auto tip = freecad_cast<App::PropertyLink*>(obj->getPropertyByName("Tip"));
    auto group = freecad_cast<App::PropertyLinkList*>(obj->getPropertyByName("Group"));
    if (!tip || !group || !tip->getValue() || group->getValues().empty()) {
        return false;
    }
    return tip->getValue() != group->getValues().back();
}

/// Whether \a faces are a feature of size (ASME Y14.5 1.3.32), or a pattern
/// of them; \a main the face that stands for it
bool ofSize(const std::vector<Primitive>& faces, std::size_t& main)
{
    main = 0;
    if (faces.empty()) {
        return false;
    }
    const Primitive& first = faces.front();
    if (first.type == Primitive::Cylinder || first.type == Primitive::Sphere) {
        // One surface, or a pattern of them: holes of one size on several
        // axes ("4X"), each a feature of size
        if (std::all_of(faces.begin(), faces.end(), [&](const Primitive& p) {
                return p.type == first.type && std::fabs(p.radius - first.radius) < 1e-6;
            })) {
            return true;
        }
    }
    // A width, a pattern of widths, a slot
    double width = 0;
    if (Geom::width(faces, width)) {
        return true;
    }
    // Holes with bores and sinks, standing for them the smallest
    std::size_t hole = 0;
    if (Geom::holes(faces, hole)) {
        main = hole;
        return true;
    }
    return false;
}
/// What each reference was last resolved to, by its index, in one shape: a
/// reference resolved to nothing is an empty compound in its place, so the
/// ones after it keep theirs (a compound of the shapes alone shifted them)
TopoDS_Shape savedAll(const std::vector<TopoDS_Shape>& shapes)
{
    bool any = false;
    for (auto& s : shapes) {
        any = any || !s.IsNull();
    }
    if (!any) {
        return TopoDS_Shape();
    }
    if (shapes.size() == 1) {
        return shapes.front();
    }
    BRep_Builder builder;
    TopoDS_Compound comp;
    builder.MakeCompound(comp);
    for (auto& s : shapes) {
        if (s.IsNull()) {
            TopoDS_Compound none;
            builder.MakeCompound(none);
            builder.Add(comp, none);
        }
        else {
            builder.Add(comp, s);
        }
    }
    return comp;
}

/// savedAll() read back: one per reference, null for one resolved to nothing
std::vector<TopoDS_Shape> savedEach(const TopoDS_Shape& shape)
{
    std::vector<TopoDS_Shape> res;
    for (auto& s : Geom::members(shape)) {
        res.push_back(s.ShapeType() == TopAbs_COMPOUND && !TopoDS_Iterator(s).More()
                          ? TopoDS_Shape()
                          : s);
    }
    return res;
}

/// The ones that are something
std::vector<TopoDS_Shape> present(std::vector<TopoDS_Shape> shapes)
{
    shapes.erase(std::remove_if(shapes.begin(),
                                shapes.end(),
                                [](const TopoDS_Shape& s) { return s.IsNull(); }),
                 shapes.end());
    return shapes;
}
}  // namespace

bool ElementReference::resolve()
{
    for (auto obj : _p.references.getValues()) {
        if (rolledBack(obj)) {
            FC_LOG(_holder->getFullName() << ": " << obj->getFullName()
                                 << " is rolled back; kept as it was");
            return false;
        }
    }

    const std::vector<App::DocumentObject*> objs = _p.references.getValues();
    if (getKind() == WholePart) {
        // The part as it is: no face is named, so none is lost or remapped
        std::string why;
        std::vector<TopoDS_Shape> faces = wholePart();
        derive(faces, why);
        _p.savedGeometry.setValue(TopoDS_Shape());
        if (!_p.savedNames.getValues().empty()) {
            _p.savedNames.setValues(std::vector<std::string>());
        }
        if (objs.empty() || !objs.front()) {
            setState(Annotation::Broken, "no part referred to");
        }
        else if (faces.empty()) {
            setState(Annotation::Invalid, "the part has no face");
        }
        else {
            setState(Annotation::Ok);
        }
        return true;
    }
    const std::vector<std::string> subs = _p.references.getSubValues(false);
    const std::vector<App::ShadowSub> shadows = _p.references.getShadowSubs();
    const std::vector<std::string> savedNames = _p.savedNames.getValues();
    const std::vector<TopoDS_Shape> savedFaces = savedEach(_p.savedGeometry.getShape().getShape());

    std::vector<App::DocumentObject*> newObjs;
    std::vector<std::string> newSubs;
    std::vector<TopoDS_Shape> faces;
    std::vector<std::string> names;
    std::vector<std::string> remapped;
    std::vector<std::string> broken;
    bool changed = false;

    for (std::size_t i = 0; i < objs.size(); ++i) {
        App::DocumentObject* obj = objs[i];
        const std::string sub = i < subs.size() ? subs[i] : std::string();
        std::string mapped = i < shadows.size() ? mappedNameOf(shadows[i]) : std::string();
        if (mapped.empty() && i < savedNames.size()) {
            mapped = savedNames[i];
        }
        const TopoDS_Shape saved = i < savedFaces.size() ? savedFaces[i] : TopoDS_Shape();
        const std::string label = stripMissing(sub);
        // The kind of element it is: a face is found again as a face, an
        // edge as an edge
        std::string type = typeOf(label);
        if (type.empty() && !saved.IsNull()) {
            type = saved.ShapeType() == TopAbs_EDGE ? "Edge"
                : saved.ShapeType() == TopAbs_VERTEX ? "Vertex" : "Face";
        }
        if (type.empty()) {
            type = "Face";
        }

        auto keep = [&](const std::string& s, const Part::TopoShape& face) {
            newObjs.push_back(obj);
            newSubs.push_back(s);
            faces.push_back(face.getShape());
            std::string name;
            try {
                auto whole = Part::Feature::getTopoShape(obj);
                name = whole.getMappedName(Data::IndexedName(s.c_str())).toString();
            }
            catch (...) {
            }
            names.push_back(name);
        };

        // 1. By name: the element map has kept it
        Part::TopoShape face = elementOf(obj, sub);
        if (!face.isNull()) {
            keep(sub, face);
            // The link resolves a missing name by geometry itself
            // (searchElementCache): a name that changed to one its history
            // does not lead to is a face found by geometry, to look at
            const std::string& now = names.back();
            std::string before = i < savedNames.size() ? savedNames[i] : std::string();
            if (!before.empty() && !now.empty() && now != before) {
                bool related = false;
                for (auto& rel : Part::Feature::getRelatedElements(obj, before.c_str())) {
                    if (rel.index.toString() == sub) {
                        related = true;
                        break;
                    }
                }
                if (!related) {
                    remapped.push_back(label + " (by geometry)");
                }
            }
            continue;
        }

        // 2. By history: the one element made from the one referred to. The
        // naming history tracing it to exactly one element is its name
        // followed (the user, 2026-12-13); none, or several, is no answer.
        std::vector<std::string> found;
        const char* how = "history";
        if (obj && !mapped.empty()) {
            for (auto& rel : Part::Feature::getRelatedElements(obj, mapped.c_str())) {
                std::string s = rel.index.toString();
                if (typeOf(s) == type) {
                    found.push_back(s);
                }
            }
            if (found.size() != 1) {
                found.clear();
            }
        }

        // 3. By geometry: the one element of the part that is the element
        // referred to -- the same shape, not merely on the same surface. A
        // recompute never guesses (the user, 2026-12-13): not a face on the
        // same plane, not one of two copies; otherwise the reference is
        // missing, below.
        if (found.empty() && obj && !saved.IsNull()) {
            how = "geometry";
            std::vector<std::string> exact;
            try {
                Part::Feature::getTopoShape(obj).searchSubShape(Part::TopoShape(saved), &exact);
            }
            catch (const Base::Exception&) {
                exact.clear();
            }
            if (exact.size() == 1 && typeOf(exact.front()) == type) {
                found = std::move(exact);
            }
        }

        std::vector<std::string> took;
        for (auto& s : found) {
            Part::TopoShape f = elementOf(obj, s);
            if (!f.isNull()) {
                keep(s, f);
                took.push_back(s);
            }
        }
        if (!took.empty()) {
            changed = true;
            std::string msg = label + " -> ";
            for (std::size_t k = 0; k < took.size(); ++k) {
                msg += (k ? "+" : "") + took[k];
            }
            remapped.push_back(msg + " (by " + how + ")");
            continue;
        }

        // 4. Missing: kept, as it was, until picked again
        newObjs.push_back(obj);
        newSubs.push_back(sub);
        faces.push_back(saved);
        names.push_back(mapped);
        broken.push_back(label);
    }

    if (changed) {
        // Into the link, so the next recompute finds them by name; the
        // broken ones keep what they had
        _p.references.setValues(newObjs, newSubs);
    }

    std::string why;
    bool derived = derive(present(faces), why);
    // What it was last resolved to, kept for a broken reference
    _p.savedGeometry.setValue(savedAll(faces));
    if (_p.savedNames.getValues() != names) {
        _p.savedNames.setValues(names);
    }

    auto join = [](const std::vector<std::string>& v) {
        std::string s;
        for (auto& x : v) {
            s += (s.empty() ? "" : ", ") + x;
        }
        return s;
    };
    if (objs.empty()) {
        setState(Annotation::Broken, "no faces, edges or points referred to");
    }
    else if (!broken.empty()) {
        setState(Annotation::Broken,
                 "missing: " + join(broken)
                     + " -- no element has its name or the geometry it was made on; "
                       "edit the feature and pick it again");
    }
    else if (!derived) {
        setState(Annotation::Invalid, why);
    }
    else if (!remapped.empty()) {
        setState(Annotation::Remapped, join(remapped));
    }
    else if (getState() != Annotation::Remapped) {
        // A remapped feature stays so until the user says it is right
        setState(Annotation::Ok);
    }
    return true;
}

std::vector<TopoDS_Shape> ElementReference::wholePart() const
{
    std::vector<TopoDS_Shape> faces;
    const auto& objs = _p.references.getValues();
    if (objs.empty() || !objs.front()) {
        return faces;
    }
    try {
        TopoDS_Shape whole = Part::Feature::getTopoShape(objs.front()).getShape();
        if (!whole.IsNull()) {
            for (TopExp_Explorer it(whole, TopAbs_FACE); it.More(); it.Next()) {
                faces.push_back(it.Current());
            }
        }
    }
    catch (const Base::Exception&) {
    }
    catch (const Standard_Failure&) {
    }
    return faces;
}

const std::vector<Primitive>& ElementReference::borePrimitives() const
{
    if (_boresFound) {
        return _bores;
    }
    _boresFound = true;
    _bores.clear();
    // From one copy of the part: each getTopoShape() is a copy of its own,
    // its faces none of another's
    const auto& objs = _p.references.getValues();
    const auto& subs = _p.references.getSubValues();
    if (objs.empty() || !objs.front()) {
        return _bores;
    }
    try {
        auto whole = Part::Feature::getTopoShape(objs.front());
        std::vector<TopoDS_Shape> floors;
        for (std::size_t i = 0; i < objs.size() && i < subs.size(); ++i) {
            if (objs[i] != objs.front() || Data::hasMissingElement(subs[i].c_str())) {
                continue;
            }
            TopoDS_Shape face = whole.getSubShape(subs[i].c_str(), true);
            if (!face.IsNull()) {
                floors.push_back(face);
            }
        }
        _bores = Geom::bores(whole.getShape(), floors);
    }
    catch (const Base::Exception&) {
    }
    catch (const Standard_Failure&) {
    }
    return _bores;
}

bool ElementReference::derive(const std::vector<TopoDS_Shape>& faces, std::string& why,
                               bool kept)
{
    _boresFound = false;
    _faces.clear();
    for (auto& f : faces) {
        _faces.push_back(Geom::ofElement(f));
    }
    _primitive = Primitive();
    std::size_t main = 0;
    TopoDS_Shape shape = Geom::compound(faces);
    bool size = false;
    bool ok = true;

    if (!_faces.empty()) {
        size = ofSize(_faces, main);
        _primitive = _faces[main];
    }

    switch (getKind()) {
        case Axis: {
            // A counterbored hole's: its hole's
            if (_faces.empty() || (_faces[main].type != Primitive::Cylinder
                                   && _faces[main].type != Primitive::Cone
                                   && _faces[main].type != Primitive::Circle)) {
                why = "an axis needs a cylindrical or conical face, or a circular edge";
                ok = false;
                break;
            }
            _primitive = _faces[main].reference();
            {
                TopoDS_Shape edge =
                    Geom::axisEdge(_primitive.loc, _primitive.dir, Geom::compound(faces));
                if (!edge.IsNull()) {
                    shape = edge;
                }
            }
            break;
        }
        case CentrePlane: {
            if (_faces.size() != 2 || _faces[0].type != Primitive::Plane
                || _faces[1].type != Primitive::Plane
                || !_faces[0].dir.IsParallel(_faces[1].dir, 1e-9)) {
                why = "a centre plane needs two parallel planar faces";
                ok = false;
                break;
            }
            double s = gp_Vec(_faces[0].loc, _faces[1].loc).Dot(gp_Vec(_faces[0].dir));
            gp_Trsf move;
            move.SetTranslation(gp_Vec(_faces[0].dir) * (s / 2));
            shape = BRepBuilderAPI_Transform(faces[0], move, true).Shape();
            _primitive = _faces[0];
            _primitive.loc = _faces[0].loc.Translated(gp_Vec(_faces[0].dir) * (s / 2));
            break;
        }
        case CentrePoint:
        case Apex: {
            Primitive::Type need = getKind() == Apex ? Primitive::Cone : Primitive::Sphere;
            if (_faces.empty()
                || (_faces[0].type != need
                    && !(getKind() == CentrePoint && _faces[0].type == Primitive::Circle))) {
                why = getKind() == Apex
                    ? "an apex needs a conical face"
                    : "a centre point needs a spherical face or a circular edge";
                ok = false;
                break;
            }
            _primitive.type = Primitive::Point;
            _primitive.loc = _faces[0].loc;
            shape = BRepBuilderAPI_MakeVertex(_faces[0].loc).Shape();
            break;
        }
        default:
            break;
    }

    _size = size;
    if (kept) {
        return ok;
    }
    _p.shape.setValue(shape);
    return ok;
}

void ElementReference::deriveFromSaved(bool kept)
{
    std::string why;
    auto saved = getKind() == WholePart ? wholePart()
                                        : present(savedEach(_p.savedGeometry.getShape().getShape()));
    derive(saved, why, kept);
}

bool ElementReference::samePlace(const ElementReference* a, const ElementReference* b)
{
    if (a == b) {
        return true;
    }
    if (!a || !b || a->getKind() != b->getKind()) {
        return false;
    }
    auto elements = [](const ElementReference* r) {
        std::set<std::pair<const App::DocumentObject*, std::string>> res;
        const auto& objs = r->_p.references.getValues();
        const auto subs = r->_p.references.getSubValues(false);
        for (std::size_t i = 0; i < objs.size(); ++i) {
            res.emplace(objs[i], i < subs.size() ? stripMissing(subs[i]) : std::string());
        }
        return res;
    };
    return elements(a) == elements(b);
}

const ElementReference* ElementReference::of(const App::DocumentObject* obj, std::size_t side)
{
    if (auto feature = TolerancedFeature::referenceOf(obj)) {
        return side == 0 ? feature : nullptr;
    }
    auto annotation = freecad_cast<const Annotation*>(obj);
    if (!annotation || side >= annotation->referenceSides().size()) {
        return nullptr;
    }
    return annotation->referenceSides()[side]->get();
}

ReferenceSide::ReferenceSide(const App::DocumentObject* holder)
    : reference(holder, {References, Kind, Shape, SavedGeometry, SavedNames, Condition, Message})
{}

const char* ReferenceSide::kindDocumentation()
{
    return "What is taken of the references. Integral: the faces themselves. Axis, "
           "CentrePlane, CentrePoint, Apex: the exact line, plane or point they define. "
           "Group: several faces as one. AllAround, Between: a part of an outline. "
           "WholePart: the whole part, with no face named.";
}

void ReferenceSide::take(const App::PropertyLinkSubList& references,
                         const App::PropertyEnumeration& kind,
                         const Part::PropertyPartShape& savedGeometry,
                         const App::PropertyStringList& savedNames,
                         const App::PropertyEnumeration& condition,
                         const App::PropertyString& message)
{
    if (!References.isSame(references)) {
        References.Paste(references);
    }
    if (Kind.getValue() != kind.getValue()) {
        Kind.setValue(kind.getValue());
    }
    if (!SavedGeometry.getShape().getShape().IsEqual(savedGeometry.getShape().getShape())) {
        // Set, not pasted: a paste keeps the version the names of the other
        // object's shape were saved with, and here they are named anew for
        // this object. Saved with the old version, the next open took the
        // names for out of date and asked for a recompute.
        SavedGeometry.setValue(savedGeometry.getShape());
    }
    if (SavedNames.getValues() != savedNames.getValues()) {
        SavedNames.setValues(savedNames.getValues());
    }
    if (Condition.getValue() != condition.getValue()) {
        Condition.setValue(condition.getValue());
    }
    if (Message.getStrValue() != message.getStrValue()) {
        Message.setValue(message.getStrValue());
    }
    reference.deriveFromSaved(false);
}

void ReferenceSide::clear()
{
    if (!References.getValues().empty()) {
        References.setValues(std::vector<App::DocumentObject*>(), std::vector<std::string>());
    }
    if (Kind.getValue() != ElementReference::Integral) {
        Kind.setValue(static_cast<long>(ElementReference::Integral));
    }
    resolve();
}

void ReferenceSide::resolve()
{
    if (active()) {
        reference.resolve();
        return;
    }
    // On nothing: nothing is missing, and nothing is left of what it was on
    if (!SavedGeometry.getShape().isNull()) {
        SavedGeometry.setValue(TopoDS_Shape());
    }
    if (!SavedNames.getValues().empty()) {
        SavedNames.setValues(std::vector<std::string>());
    }
    if (Condition.getValue() != Annotation::Ok) {
        Condition.setValue(static_cast<long>(Annotation::Ok));
    }
    if (!Message.getStrValue().empty()) {
        Message.setValue("");
    }
    if (!Shape.getShape().isNull() || !reference.facePrimitives().empty()) {
        reference.deriveFromSaved(false);
    }
}

bool ElementReference::refersTo(const App::DocumentObject* part,
                                 const std::vector<std::string>& subs) const
{
    std::set<std::string> want;
    for (auto& s : subs) {
        want.insert(Data::oldElementName(s.c_str()));
    }
    std::set<std::string> have;
    const auto& objs = _p.references.getValues();
    auto mine = _p.references.getSubValues(false);
    if (getKind() == WholePart) {
        return want.empty() && !objs.empty() && objs.front() == part;
    }
    for (std::size_t i = 0; i < objs.size() && i < mine.size(); ++i) {
        if (objs[i] != part) {
            return false;
        }
        have.insert(mine[i]);
    }
    return !want.empty() && want == have;
}
