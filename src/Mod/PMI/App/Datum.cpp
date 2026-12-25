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
#include <map>
#include <set>

#include <BRep_Builder.hxx>
#include <BRep_Tool.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakePolygon.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepBuilderAPI_MakeWire.hxx>
#include <ElCLib.hxx>
#include <ElSLib.hxx>
#include <GProp_PEquation.hxx>
#include <TColgp_Array1OfPnt.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>
#include <gp_Ax2.hxx>
#include <gp_Ax3.hxx>
#include <gp_Circ.hxx>
#include <gp_Lin.hxx>
#include <gp_Pln.hxx>
#include <gp_Trsf.hxx>
#include <TopLoc_Location.hxx>
#include <TopoDS_Compound.hxx>

#include <App/Document.h>
#include <Mod/Part/App/TopoShape.h>

#include "AnnotationSet.h"
#include "Api.h"
#include "Check.h"
#include "Datum.h"
#include "ExactValue.h"
#include "GeometricTolerance.h"
#include "TolerancedFeature.h"
#include "View.h"

using namespace PMI;

PROPERTY_SOURCE(PMI::Datum, PMI::Callout)

Datum::Datum()
    : Side(this)
{
    ADD_PROPERTY_TYPE(Letter, ("A"), "PMI", App::Prop_None, "The datum's letter");
    PMI_ADD_REFERENCE_SIDE(Side, "References", "ReferenceKind", "ReferenceShape",
                           "SavedGeometry", "SavedNames", "ReferenceCondition",
                           "ReferenceMessage",
                           "The datum feature: the faces of the part the datum is taken from. "
                           "Empty for a datum given by its targets alone. A missing one is "
                           "kept and shown in red until picked again.");
    ADD_PROPERTY_TYPE(Feature, (nullptr), "PMI",
                      App::PropertyType(App::Prop_Hidden | App::Prop_NoPersist),
                      "Older files only: the Feature object it was on.");
    ADD_PROPERTY_TYPE(Targets, (), "PMI", App::Prop_None,
                      "The datum targets establishing it, if any");
    ADD_PROPERTY_TYPE(Shape, (TopoDS_Shape()), "PMI",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Transient),
                      "The simulated datum: a plane, an axis or a point");
}

const ElementReference* Datum::calloutReference() const
{
    return getReference();
}

const ElementReference* Datum::getReference() const
{
    return Side.get();
}

std::vector<DatumTarget*> Datum::getTargets() const
{
    std::vector<DatumTarget*> out;
    for (auto obj : Targets.getValues()) {
        if (auto t = freecad_cast<DatumTarget*>(obj)) {
            out.push_back(t);
        }
    }
    return out;
}

const App::DocumentObject* Datum::solid() const
{
    if (auto s = AnnotationSet::solidOf(getReference())) {
        return s;
    }
    for (auto t : getTargets()) {
        if (auto s = AnnotationSet::solidOf(t->calloutReference())) {
            return s;
        }
    }
    return nullptr;
}

namespace
{
/// Whether it is on something: one only just added has a letter, A, and is
/// no datum yet that anything could cite
bool established(const Datum* datum)
{
    return datum->getReference() || !datum->getTargets().empty();
}

std::vector<Datum*> datumsOf(const AnnotationSet* set)
{
    std::vector<Datum*> out;
    if (set) {
        for (auto obj : set->Group.getValues()) {
            auto datum = freecad_cast<Datum*>(obj);
            if (datum && established(datum)) {
                out.push_back(datum);
            }
        }
    }
    return out;
}

/// A compartment as it was typed, its letters by \a letters: "A-B(M)" with A
/// made C is "C-B(M)"
std::string relettered(const std::string& compartment,
                       const std::map<std::string, std::string>& letters)
{
    const std::size_t end = std::min(compartment.find('('), compartment.size());
    std::string out;
    for (std::size_t i = 0; i < end;) {
        std::size_t j = i;
        while (j < end && std::isupper(static_cast<unsigned char>(compartment[j]))) {
            ++j;
        }
        if (j == i) {
            out += compartment[i++];
            continue;
        }
        const std::string letter = compartment.substr(i, j - i);
        auto it = letters.find(letter);
        out += it == letters.end() ? letter : it->second;
        i = j;
    }
    return out + compartment.substr(end);
}
}  // namespace

Datum* Datum::cited(const AnnotationSet* set, const App::DocumentObject* solid,
                    const std::string& letter)
{
    std::vector<Datum*> own;
    std::vector<Datum*> any;
    for (auto datum : datumsOf(set)) {
        if (datum->citedAs() == letter) {
            any.push_back(datum);
            if (solid && datum->solid() == solid) {
                own.push_back(datum);
            }
        }
    }
    const auto& found = own.empty() ? any : own;
    return found.size() == 1 ? found.front() : nullptr;
}

std::vector<GeometricTolerance*> Datum::citedBy() const
{
    std::vector<GeometricTolerance*> out;
    auto set = getSet();
    if (!set) {
        return out;
    }
    for (auto obj : set->Group.getValues()) {
        auto gt = freecad_cast<GeometricTolerance*>(obj);
        auto frame = gt ? gt->getDatumSystem() : nullptr;
        std::vector<DatumReferenceFrame::Compartment> comps;
        std::string why;
        if (!frame || !frame->parse(comps, why)) {
            continue;
        }
        auto solid = AnnotationSet::solidOf(gt->getReference());
        bool cites = false;
        for (auto& comp : comps) {
            for (auto& letter : comp.datums) {
                cites = cites || (letter == citedAs() && cited(set, solid, letter) == this);
            }
        }
        if (cites) {
            out.push_back(gt);
        }
    }
    return out;
}

bool Datum::canHaveLetter(const std::string& letter, std::string& why) const
{
    auto set = getSet();
    if (!isLegalLetter(letter, set && set->isASME(), why)) {
        return false;
    }
    for (auto other : datumsOf(set)) {
        if (other != this && other->solid() == solid() && other->Letter.getStrValue() == letter) {
            why = "the part has a datum " + letter + " already: "
                + std::string(other->Label.getValue());
            return false;
        }
    }
    return true;
}

void Datum::carryLetters(AnnotationSet* set)
{
    // Those whose letter was changed and can stand. One that is still cited
    // by the letter another takes holds that one up; two that change theirs
    // over go together
    const auto datums = datumsOf(set);
    std::set<Datum*> ready;
    for (auto datum : datums) {
        std::string why;
        if (!datum->_cited.empty() && isLegalLetter(datum->Letter.getStrValue(), false, why)) {
            ready.insert(datum);
        }
    }
    for (bool again = true; again;) {
        again = false;
        for (auto it = ready.begin(); it != ready.end();) {
            Datum* datum = *it;
            const std::string& letter = datum->Letter.getStrValue();
            bool taken = false;
            for (auto other : datums) {
                taken = taken
                    || (other != datum && other->solid() == datum->solid()
                        && (other->Letter.getStrValue() == letter
                            || (!ready.count(other) && other->citedAs() == letter)));
            }
            it = taken ? ready.erase(it) : std::next(it);
            again = again || taken;
        }
    }
    if (ready.empty()) {
        return;
    }

    // What each tolerance cites from now on; a frame no tolerance has, as one
    // on no solid would
    using Texts = std::vector<std::string>;
    std::map<DatumReferenceFrame*, std::map<GeometricTolerance*, Texts>> wanted;
    auto want = [&](DatumReferenceFrame* frame, GeometricTolerance* gt) {
        std::vector<DatumReferenceFrame::Compartment> comps;
        std::string why;
        Texts texts = frame->Compartments.getValues();
        if (frame->parse(comps, why)) {
            auto solid = gt ? AnnotationSet::solidOf(gt->getReference()) : nullptr;
            std::map<std::string, std::string> letters;
            for (auto& comp : comps) {
                for (auto& letter : comp.datums) {
                    auto datum = cited(set, solid, letter);
                    if (datum && ready.count(datum)) {
                        letters[letter] = datum->Letter.getStrValue();
                    }
                }
            }
            for (auto& text : texts) {
                text = relettered(text, letters);
            }
        }
        wanted[frame][gt] = std::move(texts);
    };
    const std::vector<App::DocumentObject*> members = set->Group.getValues();
    for (auto obj : members) {
        auto gt = freecad_cast<GeometricTolerance*>(obj);
        if (auto frame = gt ? gt->getDatumSystem() : nullptr) {
            want(frame, gt);
        }
    }
    for (auto obj : members) {
        auto frame = freecad_cast<DatumReferenceFrame*>(obj);
        if (frame && !wanted.count(frame)) {
            want(frame, nullptr);
        }
    }
    for (auto datum : ready) {
        datum->_cited.clear();
    }

    for (auto& [frame, tolerances] : wanted) {
        const Texts was = frame->Compartments.getValues();
        const Texts& first = tolerances.begin()->second;
        bool one = true;
        for (auto& [gt, texts] : tolerances) {
            one = one && texts == first;
        }
        if (one) {
            if (first != was) {
                frame->Compartments.setValues(first);
            }
        }
        for (auto& [gt, texts] : tolerances) {
            if (!gt || texts == was) {
                continue;
            }
            if (!one) {
                // The tolerances of two solids share it, and only one's datum
                // was given another letter
                gt->DatumSystem.setValue(Api::frame(set, texts));
            }
            // A file's own drawing of it has the old letter
            if (gt->UseImported.getValue()) {
                gt->UseImported.setValue(false);
            }
            gt->touch();
        }
    }
}

void Datum::onBeforeChange(const App::Property* prop)
{
    if (prop == &Letter && !isRestoring() && _cited.empty() && getSet() && established(this)
        && !(getDocument() && getDocument()->isPerformingTransaction())) {
        _cited = Letter.getStrValue();
    }
    Callout::onBeforeChange(prop);
}

void Datum::onChanged(const App::Property* prop)
{
    // The targets draw the letter: they depend on the datum only through it
    if (prop == &Letter && !isRestoring()) {
        for (auto t : getTargets()) {
            t->touch();
        }
        if (getDocument() && getDocument()->isPerformingTransaction()) {
            // An undo brings back the tolerances' letters itself
            _cited.clear();
        }
        else {
            if (_cited == Letter.getStrValue()) {
                _cited.clear();
            }
            carryLetters(getSet());
        }
    }
    Callout::onChanged(prop);
}

TopoDS_Shape Datum::fromTargets() const
{
    TopoDS_Compound comp;
    BRep_Builder builder;
    builder.MakeCompound(comp);
    // The targets' points: their vertices, and points along their edges --
    // a circle has one vertex, a line two
    std::vector<gp_Pnt> points;
    // Out of the part: the first target's z (sec 10.11)
    gp_Dir out(0, 0, 1);
    bool any = false;
    for (auto t : getTargets()) {
        TopoDS_Shape s = t->Shape.getShape().getShape();
        if (s.IsNull()) {
            continue;
        }
        builder.Add(comp, s);
        if (!any) {
            Base::Vector3d z = t->Target.getValue().getRotation().multVec(Base::Vector3d(0, 0, 1));
            if (z.Length() > 1e-12) {
                out = gp_Dir(z.x, z.y, z.z);
            }
        }
        any = true;
        for (TopExp_Explorer xp(s, TopAbs_VERTEX); xp.More(); xp.Next()) {
            points.push_back(BRep_Tool::Pnt(TopoDS::Vertex(xp.Current())));
        }
        for (TopExp_Explorer xp(s, TopAbs_EDGE); xp.More(); xp.Next()) {
            BRepAdaptor_Curve curve(TopoDS::Edge(xp.Current()));
            const double first = curve.FirstParameter();
            const double last = curve.LastParameter();
            for (int i = 0; i <= 8; ++i) {
                points.push_back(curve.Value(first + (last - first) * i / 8));
            }
        }
    }
    if (!any) {
        return {};
    }
    if (points.empty()) {
        return comp;
    }
    TColgp_Array1OfPnt arr(1, static_cast<int>(points.size()));
    for (std::size_t i = 0; i < points.size(); ++i) {
        arr.SetValue(static_cast<int>(i) + 1, points[i]);
    }
    GProp_PEquation eq(arr, 1e-6);
    if (eq.IsPoint()) {
        return BRepBuilderAPI_MakeVertex(eq.Point()).Shape();
    }
    if (eq.IsLinear()) {
        // The line, from the first target point along it to the last
        const gp_Lin line = eq.Line();
        double lo = 0;
        double hi = 0;
        bool first = true;
        for (auto& p : points) {
            double u = ElCLib::Parameter(line, p);
            lo = first ? u : std::min(lo, u);
            hi = first ? u : std::max(hi, u);
            first = false;
        }
        if (hi - lo > 1e-9) {
            return BRepBuilderAPI_MakeEdge(line, lo, hi).Shape();
        }
        return comp;
    }
    if (eq.IsPlanar()) {
        // The plane, facing out of the part, as far as the targets reach
        gp_Ax3 ax = eq.Plane().Position();
        if (ax.Direction().Dot(out) < 0) {
            // Right-handed still: a plane's normal is D1U x D1V, which an
            // indirect frame (ZReverse) would leave as it was
            ax = gp_Ax3(ax.Location(), ax.Direction().Reversed(), ax.XDirection());
        }
        const gp_Pln plane(ax);
        double u0 = 0;
        double u1 = 0;
        double v0 = 0;
        double v1 = 0;
        bool first = true;
        for (auto& p : points) {
            double u;
            double v;
            ElSLib::Parameters(plane, p, u, v);
            u0 = first ? u : std::min(u0, u);
            u1 = first ? u : std::max(u1, u);
            v0 = first ? v : std::min(v0, v);
            v1 = first ? v : std::max(v1, v);
            first = false;
        }
        if (u1 - u0 > 1e-9 && v1 - v0 > 1e-9) {
            return BRepBuilderAPI_MakeFace(plane, u0, u1, v0, v1).Shape();
        }
    }
    // Targets in no one plane -- stepped, each at its own height, or on
    // opposed faces for a centre plane between them (NIST CTC-02's B) --
    // simulate no plane of their own here: the datum is the targets
    return comp;
}

bool Datum::isLegalLetter(const std::string& letter, bool asme, std::string& why)
{
    if (letter.empty()) {
        why = "a datum needs a letter";
        return false;
    }
    for (char c : letter) {
        if (c < 'A' || c > 'Z') {
            why = "a datum letter is upper case A to Z: '" + letter + "'";
            return false;
        }
        if (asme && (c == 'I' || c == 'O' || c == 'Q')) {
            why = std::string("ASME Y14.5 does not use the letter ") + c;
            return false;
        }
    }
    return true;
}

TopoDS_Shape Datum::simulated() const
{
    auto feat = getReference();
    if (!feat) {
        return getTargets().empty() ? TopoDS_Shape() : fromTargets();
    }
    const Primitive& p = feat->primitive();
    TopoDS_Shape shape;
    switch (p.type) {
        case Primitive::Plane:
            // The plane a datum feature simulator touches: the feature's
            // own (or derived) planar shape stands for it
            shape = feat->shape();
            break;
        case Primitive::Cylinder:
        case Primitive::Cone:
        case Primitive::Circle:
        case Primitive::Line: {
            const TopoDS_Shape fs = feat->shape();
            if (feat->getKind() == ElementReference::Axis) {
                shape = fs;
            }
            else {
                // The axis, as long as the feature
                Primitive axis = p.reference();
                shape = Geom::axisEdge(axis.loc, axis.dir, fs);
            }
            break;
        }
        case Primitive::Sphere:
        case Primitive::Point:
            shape = BRepBuilderAPI_MakeVertex(p.loc).Shape();
            break;
        default:
            break;
    }
    return shape;
}

void Datum::onDocumentRestored()
{
    // Shape is not saved: made again, for a reader before the first
    // recompute
    restoreReferences();
    bool touched = isTouched();
    try {
        Shape.setValue(simulated());
    }
    catch (...) {
    }
    Callout::onDocumentRestored();
    if (!getReference() && !getTargets().empty()
        && !(UseImported.getValue() && !ImportedGraphic.getShape().isNull())) {
        // Established by its targets alone it has no symbol of its own, as
        // in execute(): the one just drawn stood on no feature -- at the
        // origin, until the next recompute took it away (999)
        Presentation.setValue(TopoDS_Shape());
    }
    if (!touched) {
        purgeTouched();
    }
}

App::DocumentObjectExecReturn* Datum::execute()
{
    resolveReferences();
    auto feat = getReference();
    if (!feat && !getTargets().empty()) {
        // Established by its targets alone: they are drawn, each with its
        // symbol; a datum feature symbol needs a feature to stand on
        Shape.setValue(simulated());
        if (UseImported.getValue() && !ImportedGraphic.getShape().isNull()) {
            updatePresentation();
        }
        else {
            Presentation.setValue(TopoDS_Shape());
        }
        std::string why;
        auto set = getSet();
        if (!isLegalLetter(Letter.getStrValue(), set && set->isASME(), why)) {
            setState(Invalid, why);
        }
        else {
            setState(Ok);
        }
        return App::DocumentObject::StdReturn;
    }
    if (!feat) {
        Shape.setValue(TopoDS_Shape());
        setState(Broken, "no datum feature");
        return App::DocumentObject::StdReturn;
    }
    const Primitive& p = feat->primitive();
    Shape.setValue(simulated());
    updatePresentation();

    std::string why;
    auto set = getSet();
    if (!isLegalLetter(Letter.getStrValue(), set && set->isASME(), why)) {
        setState(Invalid, why);
    }
    else if (feat->getState() == Broken) {
        setStateOfReferences();
    }
    else if (p.type == Primitive::None) {
        setState(Invalid, "a datum feature must be a plane, a cylinder, a cone or a sphere");
    }
    else if (!setStateOfReferences()) {
        setState(Ok);
    }
    return App::DocumentObject::StdReturn;
}

PROPERTY_SOURCE(PMI::DatumReferenceFrame, PMI::Annotation)

DatumReferenceFrame::DatumReferenceFrame()
{
    ADD_PROPERTY_TYPE(Compartments, (), "PMI", App::Prop_None,
                      "Up to three, in order: a datum or a common datum, with modifiers: "
                      "\"A\", \"B(M)\", \"C-D\"");
}

const std::vector<std::string>& DatumReferenceFrame::modifierNames()
{
    // MMR, LMR; free state; basic; projected; translation; point, line, plane
    // (ISO 5459 [PT] [SL] [PL]); any cross section, any longitudinal
    // section; contacting feature; distance variable; diameters
    static const std::vector<std::string> names = {"M",  "L",   "F",  "BSC", "P",  "><", "PT", "SL",
                                                   "PL", "ACS", "ALS", "CF", "DV", "LD", "MD", "PD"};
    return names;
}

namespace
{
std::string trim(const std::string& s)
{
    auto b = s.find_first_not_of(" \t");
    if (b == std::string::npos) {
        return {};
    }
    auto e = s.find_last_not_of(" \t");
    return s.substr(b, e - b + 1);
}

std::vector<std::string> split(const std::string& s, char sep)
{
    std::vector<std::string> res;
    std::string cur;
    for (char c : s) {
        if (c == sep) {
            res.push_back(trim(cur));
            cur.clear();
        }
        else {
            cur += c;
        }
    }
    res.push_back(trim(cur));
    return res;
}
}  // namespace

bool DatumReferenceFrame::parse(std::vector<Compartment>& result, std::string& why) const
{
    result.clear();
    const auto& values = Compartments.getValues();
    if (values.empty()) {
        why = "a datum reference frame needs a primary datum";
        return false;
    }
    if (values.size() > 3) {
        why = "a datum reference frame has at most three compartments";
        return false;
    }
    std::set<std::string> seen;
    for (auto& raw : values) {
        std::string text = trim(raw);
        Compartment comp;
        std::string body = text;
        auto open = text.find('(');
        if (open != std::string::npos) {
            if (text.back() != ')') {
                why = "unclosed modifiers in '" + raw + "'";
                return false;
            }
            body = trim(text.substr(0, open));
            for (auto& m : split(text.substr(open + 1, text.size() - open - 2), ',')) {
                const auto& names = modifierNames();
                if (std::find(names.begin(), names.end(), m) == names.end()) {
                    why = "unknown datum modifier '" + m + "' in '" + raw + "'";
                    return false;
                }
                comp.modifiers.push_back(m);
            }
        }
        for (auto& d : split(body, '-')) {
            std::string dummy;
            if (!Datum::isLegalLetter(d, false, dummy)) {
                why = "'" + raw + "' is not a datum or a common datum (A, A-B)";
                return false;
            }
            if (!seen.insert(d).second) {
                why = "datum " + d + " is in the frame twice";
                return false;
            }
            comp.datums.push_back(d);
        }
        result.push_back(std::move(comp));
    }
    return true;
}

App::DocumentObjectExecReturn* DatumReferenceFrame::execute()
{
    std::vector<Compartment> comps;
    std::string why;
    if (!parse(comps, why)) {
        setState(Invalid, why);
    }
    else {
        setState(Ok);
    }
    return App::DocumentObject::StdReturn;
}

// ---- DatumTarget ----

PROPERTY_SOURCE(PMI::DatumTarget, PMI::Callout)

const char* DatumTarget::TargetTypeEnums[] = {"Point",  "Line",          "Rectangle", "Circle",
                                              "Area",   "CircularCurve", nullptr};

DatumTarget::DatumTarget()
    : Side(this)
{
    ADD_PROPERTY_TYPE(Number, (1), "PMI", App::Prop_None, "The target's number: the 1 of A1");
    ADD_PROPERTY_TYPE(TargetType, (long(Point)), "PMI", App::Prop_None,
                      "A point, a line, a rectangle, a circle, an area (its faces), or a "
                      "circular curve (a circle that is no area)");
    TargetType.setEnums(TargetTypeEnums);
    ADD_PROPERTY_TYPE(Target, (Base::Placement()), "PMI", App::Prop_None,
                      "Where it is: the origin its centre, z out of the part, x along a line "
                      "or a rectangle's length");
    ADD_PROPERTY_TYPE(Length, (0.0), "PMI", App::Prop_None,
                      "A line's length, a rectangle's length, a circle's diameter");
    ADD_PROPERTY_TYPE(Width, (0.0), "PMI", App::Prop_None, "A rectangle's width");
    // shown as the drawing gives them (register 724)
    PMI::showExact(Length);
    PMI::showExact(Width);
    ADD_PROPERTY_TYPE(Movable, (false), "PMI", App::Prop_None,
                      "A movable target: its simulator moves with the feature (ASME)");
    PMI_ADD_REFERENCE_SIDE(Side, "References", "ReferenceKind", "ReferenceShape",
                           "SavedGeometry", "SavedNames", "ReferenceCondition",
                           "ReferenceMessage",
                           "The faces of the part the target lies on; an area target is "
                           "these faces. A missing one is kept and shown in red until picked "
                           "again.");
    ADD_PROPERTY_TYPE(Feature, (nullptr), "PMI",
                      App::PropertyType(App::Prop_Hidden | App::Prop_NoPersist),
                      "Older files only: the Feature object it was on.");
    ADD_PROPERTY_TYPE(Shape, (TopoDS_Shape()), "PMI",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Transient),
                      "The target: a vertex, an edge or a face");
}

const ElementReference* DatumTarget::calloutReference() const
{
    return Side.get();
}

Datum* DatumTarget::getDatum() const
{
    for (auto obj : getInList()) {
        auto d = freecad_cast<Datum*>(obj);
        if (!d) {
            continue;
        }
        const auto& ts = d->Targets.getValues();
        if (std::find(ts.begin(), ts.end(), this) != ts.end()) {
            return d;
        }
    }
    return nullptr;
}

std::string DatumTarget::label() const
{
    auto d = getDatum();
    return (d ? d->Letter.getStrValue() : std::string()) + std::to_string(Number.getValue());
}

bool DatumTarget::hasSize() const
{
    auto t = getTargetType();
    return t == Line || t == Rectangle || t == Circle || t == CircularCurve;
}

bool DatumTarget::calloutTarget(gp_Pnt& target) const
{
    if (getTargetType() == Area) {
        return Callout::calloutTarget(target);
    }
    Base::Vector3d p = Target.getValue().getPosition();
    target = gp_Pnt(p.x, p.y, p.z);
    return true;
}

bool DatumTarget::autoPlane(double h, gp_Ax3& plane, gp_Pnt& target) const
{
    if (getTargetType() == Area) {
        return Callout::autoPlane(h, plane, target);
    }
    if (!calloutTarget(target)) {
        return false;
    }
    gp_Ax3 f;
    if (viewFrame(f)) {
        // In the view's plane through the target, up and to the right of it
        gp_Vec x(f.XDirection()), y(f.YDirection()), z(f.Direction());
        plane = gp_Ax3(target.Translated(z * (0.05 * h) + x * (3 * h) + y * (2 * h)),
                       f.Direction(), f.XDirection());
        return true;
    }
    // In the plane of the part's surface there, up and to the right
    const Base::Placement& pla = Target.getValue();
    Base::Vector3d z = pla.getRotation().multVec(Base::Vector3d(0, 0, 1));
    Base::Vector3d x = pla.getRotation().multVec(Base::Vector3d(1, 0, 0));
    gp_Dir dz(z.x, z.y, z.z), dx(x.x, x.y, x.z);
    gp_Vec vy = gp_Vec(dz).Crossed(gp_Vec(dx));
    double off = hasSize() ? 0.5 * Length.getValue() : 0.0;
    gp_Pnt o = target.Translated(gp_Vec(dz) * (0.05 * h) + gp_Vec(dx) * (off + 3 * h)
                                 + vy * (off + 3 * h));
    plane = gp_Ax3(o, dz, dx);
    return true;
}

TopoDS_Shape DatumTarget::makeShape() const
{
    const Base::Placement& pla = Target.getValue();
    gp_Trsf trsf;
    Part::TopoShape::convertTogpTrsf(pla.toMatrix(), trsf);
    double len = Length.getValue();
    double wid = Width.getValue();
    TopoDS_Shape s;
    switch (getTargetType()) {
        case Point:
            s = BRepBuilderAPI_MakeVertex(gp_Pnt()).Shape();
            break;
        case Line:
            if (len > 0) {
                s = BRepBuilderAPI_MakeEdge(gp_Pnt(-len / 2, 0, 0), gp_Pnt(len / 2, 0, 0)).Shape();
            }
            break;
        case Rectangle:
            if (len > 0 && wid > 0) {
                BRepBuilderAPI_MakePolygon poly(gp_Pnt(-len / 2, -wid / 2, 0),
                                                gp_Pnt(len / 2, -wid / 2, 0),
                                                gp_Pnt(len / 2, wid / 2, 0),
                                                gp_Pnt(-len / 2, wid / 2, 0), true);
                s = BRepBuilderAPI_MakeFace(poly.Wire(), true).Shape();
            }
            break;
        case Circle:
            if (len > 0) {
                gp_Circ c(gp_Ax2(), len / 2);
                TopoDS_Edge e = BRepBuilderAPI_MakeEdge(c).Edge();
                s = BRepBuilderAPI_MakeFace(BRepBuilderAPI_MakeWire(e).Wire(), true).Shape();
            }
            break;
        case CircularCurve:
            // The circle itself, no face within it
            if (len > 0) {
                s = BRepBuilderAPI_MakeEdge(gp_Circ(gp_Ax2(), len / 2)).Edge();
            }
            break;
        case Area:
            if (auto feat = calloutReference()) {
                return feat->shape();
            }
            return {};
    }
    return s.IsNull() ? s : s.Moved(TopLoc_Location(trsf));
}

void DatumTarget::onDocumentRestored()
{
    // Shape is not saved: made again, as Datum's
    restoreReferences();
    bool touched = isTouched();
    try {
        Shape.setValue(makeShape());
    }
    catch (...) {
    }
    Callout::onDocumentRestored();
    if (!touched) {
        purgeTouched();
    }
}

App::DocumentObjectExecReturn* DatumTarget::execute()
{
    resolveReferences();
    Shape.setValue(makeShape());
    updatePresentation();
    for (auto& issue : Check::object(this)) {
        if (issue.severity == Check::Error) {
            setState(Invalid, issue.message);
            return App::DocumentObject::StdReturn;
        }
    }
    if (!setStateOfReferences()) {
        setState(Ok);
    }
    return App::DocumentObject::StdReturn;
}
