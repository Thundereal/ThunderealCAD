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
#include <cstdio>
#include <cstring>
#include <vector>

#include <Bnd_Box.hxx>
#include <BRepBndLib.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepClass_FaceClassifier.hxx>
#include <BRepTopAdaptor_FClass2d.hxx>
#include <BRepExtrema_DistShapeShape.hxx>
#include <BRepTools.hxx>
#include <ElSLib.hxx>
#include <gp_Pln.hxx>
#include <gp_Pnt2d.hxx>
#include <gp_Trsf.hxx>
#include <BRep_Builder.hxx>
#include <BRep_Tool.hxx>
#include <TopExp_Explorer.hxx>
#include <TopLoc_Location.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>

#include <App/Application.h>
#include <App/Document.h>
#include <Base/Console.h>
#include <Base/Placement.h>
#include <Base/Tools.h>
#include <Mod/Part/App/TopoShape.h>

#include "AnnotationSet.h"
#include "Api.h"
#include "Callout.h"
#include "Geometry.h"
#include "Drawing.h"
#include "Font.h"
#include "TolerancedFeature.h"
#include "View.h"

FC_LOG_LEVEL_INIT("PMI", true, true)

using namespace PMI;

PROPERTY_SOURCE_ABSTRACT(PMI::Callout, PMI::Annotation)

Callout::Callout()
{
    ADD_PROPERTY_TYPE(Plane, (Base::Placement()), "Presentation", App::Prop_None,
                      "The annotation plane: x the reading direction, y up, z toward the reader");
    ADD_PROPERTY_TYPE(TextHeight, (3.5), "Presentation", App::Prop_None,
                      "The capital height of its text");
    ADD_PROPERTY_TYPE(AutoPlace, (true), "Presentation", App::Prop_None,
                      "Place it from its feature; off once it is moved");
    ADD_PROPERTY_TYPE(ShowLeader, (true), "Presentation", App::Prop_None,
                      "A leader to the feature");
    ADD_PROPERTY_TYPE(AttachedTo, (nullptr), "Presentation", App::Prop_None,
                      "Stacked under this callout: its plane, below it, on its leader");
    ADD_PROPERTY_TYPE(Views, (), "Presentation", App::Prop_None,
                      "The PMI views showing it; the first with AnnotationPlane gives its plane");
    ADD_PROPERTY_TYPE(PlacedBy, (std::vector<double>()), "Presentation",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Hidden | App::Prop_Output),
                      "The turn of the PMI view's camera it was last placed by");
    ADD_PROPERTY_TYPE(Presentation, (TopoDS_Shape()), "Presentation",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Transient),
                      "What is drawn: strokes as edges, fills as faces");
    ADD_PROPERTY_TYPE(UprightAt, (), "Presentation",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Transient
                                        | App::Prop_Hidden | App::Prop_Output),
                      "Where the parts of Presentation after the first turn to read upright");
    ADD_PROPERTY_TYPE(EquivalentText, (""), "Presentation",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Output),
                      "The equivalent unicode string (CAx-IF), for checking");
    ADD_PROPERTY_TYPE(ImportedGraphic, (TopoDS_Shape()), "Presentation",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Hidden),
                      "The graphic the file drew");
    ADD_PROPERTY_TYPE(ImportedGraphicType, (""), "Presentation",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Hidden),
                      "The kind of graphic the file named it, written again with it");
    ADD_PROPERTY_TYPE(ImportedGraphicName, (""), "Presentation",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Hidden),
                      "The name the file gave its graphic, written again with it");
    ADD_PROPERTY_TYPE(ImportedPlaceholder, (std::vector<std::string>()), "Presentation",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Hidden),
                      "The annotation placeholder the file gave it, its kind and its name: "
                      "written again");
    ADD_PROPERTY_TYPE(ImportedAsCurves, (false), "Presentation",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Hidden),
                      "The file's graphic was curves, not tessellated: written so again");
    ADD_PROPERTY_TYPE(ImportedHiddenCallout, (false), "Presentation",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Hidden),
                      "The file hid it by its callout, not its graphic: written so again, when "
                      "it is hidden");
    ADD_PROPERTY_TYPE(ImportedWith, (nullptr), "Presentation",
                      App::PropertyType(App::Prop_ReadOnly | App::Prop_Hidden),
                      "The callout whose graphic from the file draws this one too");
    ADD_PROPERTY_TYPE(UseImported, (false), "Presentation", App::Prop_None,
                      "Draw the file's graphic until the callout is edited");
}

bool Callout::isEdit(const App::Property* prop) const
{
    if (!prop || prop->getContainer() != this || resolvingReferences()) {
        return false;
    }
    if (prop == &Plane || prop == &TextHeight || prop == &AttachedTo) {
        return true;
    }
    // What it says: its own properties, not the outputs
    const char* group = prop->getGroup();
    return group && std::strcmp(group, "PMI") == 0
        && !(prop->getType() & (App::Prop_ReadOnly | App::Prop_Output))
        && prop->getName() && std::strcmp(prop->getName(), "Condition") != 0
        && std::strcmp(prop->getName(), "ConditionMessage") != 0;
}

bool Callout::drawnByAnother() const
{
    auto other = freecad_cast<Callout*>(ImportedWith.getValue());
    return other && other != this && UseImported.getValue() && other->UseImported.getValue()
        && !other->ImportedGraphic.getShape().isNull();
}

void Callout::onChanged(const App::Property* prop)
{
    // Its own: where it lands is asked again
    _landing.valid = false;
    // Edited: the callouts after it in its set take their slots by where it
    // lands, and do not depend on it -- so they are told (autoSlot)
    if (!_placing && !resolvingReferences() && !isRestoring() && prop
        && prop->getContainer() == this
        && !(prop->getType() & (App::Prop_ReadOnly | App::Prop_Output)) && getDocument()
        && !getDocument()->testStatus(App::Document::Restoring)
        && !getDocument()->testStatus(App::Document::Recomputing)) {
        touchLaterSlots();
    }
    // An undo or a redo puts back what the callout had: it is no edit and no
    // move of the user's, and what follows from those is in the step itself
    const bool replayed = getDocument() && getDocument()->isPerformingTransaction();
    // Edited: drawn from what it says from now on
    if (UseImported.getValue() && !_placing && !isRestoring() && !replayed && isEdit(prop)) {
        UseImported.setValue(false);
    }
    // A graphic drawing more than one is one: this edited, the one whose
    // graphic drew it is drawn from what it says too
    if (prop == &UseImported && !UseImported.getValue() && !isRestoring()) {
        auto other = freecad_cast<Callout*>(ImportedWith.getValue());
        if (other && other != this && other->UseImported.getValue() && editTakesHost()) {
            other->UseImported.setValue(false);
            other->touch();
        }
    }
    // Moved by the user: from now on where it was put
    if (prop == &Plane && !_placing && !isRestoring() && !replayed && !resolvingReferences()
        && AutoPlace.getValue()) {
        AutoPlace.setValue(false);
    }
    // Placed anew by what was done -- Automatic chosen, put on another
    // element -- it takes the turn of its PMI view again
    if (!_placing && !isRestoring() && !replayed && !resolvingReferences() && getDocument()
        && !getDocument()->testStatus(App::Document::Recomputing)
        && ((prop == &AutoPlace && AutoPlace.getValue())
            || (freecad_cast<App::PropertyLinkSubList*>(prop) && isEdit(prop)))) {
        if (PlacedBy.getSize() == 4) {
            PlacedBy.setValues({0.0});
        }
        placedAgain();
    }
    // Only under another callout, and never in a loop
    if (prop == &AttachedTo && AttachedTo.getValue() && !attachedParent() && !isRestoring()) {
        FC_WARN(getFullName() << " cannot be stacked under "
                              << AttachedTo.getValue()->getFullName()
                              << ": not a callout, or a loop");
        AttachedTo.setValue(nullptr);
    }
    Annotation::onChanged(prop);
}

void Callout::onDocumentRestored()
{
    Annotation::onDocumentRestored();
    bool touched = isTouched();
    // From before PlacedBy, and placed: it stands as its PMI view had it, and
    // opening the document or a recompute turns nothing
    if (!PlacedBy.getSize() && AutoPlace.getValue()
        && !Plane.getValue().isSame(Base::Placement(), 1e-9)) {
        keepPlacedBy();
    }
    try {
        updatePresentation();
    }
    catch (...) {
    }
    if (!touched) {
        purgeTouched();
    }
}

std::u32string Callout::number(double value, int decimals)
{
    char buf[64];
    if (decimals >= 0) {
        std::snprintf(buf, sizeof(buf), "%.*f", decimals, value);
    }
    else {
        std::snprintf(buf, sizeof(buf), "%.6f", value);
        std::string s(buf);
        auto dot = s.find('.');
        if (dot != std::string::npos) {
            while (!s.empty() && s.back() == '0') {
                s.pop_back();
            }
            if (!s.empty() && s.back() == '.') {
                s.pop_back();
            }
        }
        std::snprintf(buf, sizeof(buf), "%s", s.c_str());
    }
    std::string s(buf);
    if (s == "-0") {
        s = "0";
    }
    return std::u32string(s.begin(), s.end());
}

namespace
{

// A point on a planar face, in its material: the box centre where that is on
// the face, else of a grid over the face the point deepest inside it -- the
// farthest from its edges. The point nearest the centre would do for a plain
// face; for one with a hole in its middle it is on the hole's rim, and the
// leader would point at the hole (docs/GDandT.md sec 6.4).
bool insidePlanarFace(const TopoDS_Face& face, const gp_Pnt& centre, gp_Pnt& target)
{
    BRepAdaptor_Surface surf(face);
    if (surf.GetType() != GeomAbs_Plane) {
        return false;
    }
    const double tol = BRep_Tool::Tolerance(face);
    gp_Pln pln = surf.Plane();
    double u, v;
    ElSLib::Parameters(pln, centre, u, v);
    BRepClass_FaceClassifier cls(face, gp_Pnt2d(u, v), tol);
    if (cls.State() == TopAbs_IN) {
        target = ElSLib::Value(u, v, pln);
        return true;
    }

    std::vector<gp_Pnt> rim;
    for (TopExp_Explorer xp(face, TopAbs_EDGE); xp.More(); xp.Next()) {
        BRepAdaptor_Curve c(TopoDS::Edge(xp.Current()));
        const int n = 32;
        for (int i = 0; i <= n; ++i) {
            rim.push_back(c.Value(c.FirstParameter()
                                  + (c.LastParameter() - c.FirstParameter()) * i / n));
        }
    }
    if (rim.empty()) {
        return false;
    }
    double u0, u1, v0, v1;
    BRepTools::UVBounds(face, u0, u1, v0, v1);
    const int n = 24;
    BRepTopAdaptor_FClass2d in(face, tol);
    double best = -1;
    for (int i = 0; i < n; ++i) {
        for (int j = 0; j < n; ++j) {
            gp_Pnt2d uv(u0 + (u1 - u0) * (i + 0.5) / n, v0 + (v1 - v0) * (j + 0.5) / n);
            if (in.Perform(uv) != TopAbs_IN) {
                continue;
            }
            gp_Pnt p = ElSLib::Value(uv.X(), uv.Y(), pln);
            double d = 1e100;
            for (const auto& r : rim) {
                d = std::min(d, p.SquareDistance(r));
            }
            // Ties go to the point nearer the centre, so a symmetric face
            // gets the same side every time
            bool nearer = p.SquareDistance(centre) < target.SquareDistance(centre);
            if (d > best * (1 + 1e-6) || (d > best * (1 - 1e-6) && nearer)) {
                best = d;
                target = p;
            }
        }
    }
    return best > 0;
}

}  // namespace

bool Callout::calloutTarget(gp_Pnt& target) const
{
    return targetPoint(calloutReference(), target);
}

TopoDS_Shape Callout::mark(double) const
{
    return {};
}

bool Callout::targetPoint(const ElementReference* feature, gp_Pnt& target)
{
    if (!feature) {
        return false;
    }
    TopoDS_Shape shape = feature->shape();
    if (shape.IsNull()) {
        return false;
    }
    Bnd_Box box;
    BRepBndLib::Add(shape, box);
    if (box.IsVoid()) {
        return false;
    }
    double x0, y0, z0, x1, y1, z1;
    box.Get(x0, y0, z0, x1, y1, z1);
    gp_Pnt centre((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
    if (shape.ShapeType() == TopAbs_FACE && insidePlanarFace(TopoDS::Face(shape), centre, target)) {
        return true;
    }
    if (shape.ShapeType() == TopAbs_COMPOUND) {
        TopExp_Explorer xp(shape, TopAbs_FACE);
        if (xp.More()) {
            TopoDS_Shape first = xp.Current();
            xp.Next();
            if (!xp.More() && insidePlanarFace(TopoDS::Face(first), centre, target)) {
                return true;
            }
        }
    }
    BRepExtrema_DistShapeShape dist(BRepBuilderAPI_MakeVertex(centre).Vertex(), shape);
    if (dist.IsDone() && dist.NbSolution() > 0) {
        target = dist.PointOnShape2(1);
    }
    else {
        target = centre;
    }
    return true;
}

bool Callout::defaultPlane(const ElementReference* feature, double h, gp_Ax3& plane,
                           gp_Pnt& target)
{
    if (!targetPoint(feature, target)) {
        return false;
    }
    const Primitive& p = feature->primitive();
    const gp_Dir axes[] = {gp::DX(), -gp::DX(), gp::DY(), -gp::DY(), gp::DZ(), -gp::DZ()};
    gp_Dir z = gp::DZ();
    double width = 0;
    const auto& faces = feature->facePrimitives();
    if (faces.size() > 1 && Geom::width(faces, width)) {
        // A slot or a width is read looking along its depth, as a hole is
        // along its axis: from the top, else the front, else the right; a
        // slot's round ends say which way that is. The leader goes to the
        // top of its wall.
        const gp_Dir n = faces.front().dir;
        z = gp::DZ();
        bool found = false;
        for (auto& f : faces) {
            if (f.type == Primitive::Cylinder) {
                z = f.dir;
                found = true;
                break;
            }
        }
        if (!found) {
            for (const gp_Dir& a : {gp::DZ(), -gp::DY(), gp::DX()}) {
                if (a.IsNormal(n, 1e-6)) {
                    z = a;
                    break;
                }
            }
        }
        if (z.Z() < -0.5 || z.Y() > 0.5 || z.X() < -0.5) {
            z.Reverse();
        }
        double far = -1e100;
        const TopoDS_Shape shape = feature->shape();
        for (TopExp_Explorer xp(shape, TopAbs_VERTEX); xp.More(); xp.Next()) {
            far = std::max(far, gp_Vec(BRep_Tool::Pnt(TopoDS::Vertex(xp.Current())).XYZ())
                                    .Dot(gp_Vec(z)));
        }
        if (far > -1e100) {
            double at = gp_Vec(target.XYZ()).Dot(gp_Vec(z));
            target.Translate(gp_Vec(z) * (far - at));
        }
    }
    else if (p.type == Primitive::Plane) {
        z = p.dir;
    }
    else if (p.type == Primitive::Line && feature->getKind() != ElementReference::Axis
             && !faces.empty() && faces.front().type == Primitive::Line) {
        // A line element -- a straight edge -- is read side on, not along
        // itself: from the top, else the front, else the right, the leader
        // to its middle
        for (const gp_Dir& a : {gp::DZ(), -gp::DY(), gp::DX()}) {
            if (a.IsNormal(p.dir, 1e-6)) {
                z = a;
                break;
            }
        }
    }
    else if (p.type == Primitive::Line || p.type == Primitive::Cylinder
             || p.type == Primitive::Circle || feature->getKind() == ElementReference::Axis) {
        // An axis is looked at along itself, from its end toward the
        // reader, and the leader goes to that end -- not to its middle,
        // inside the part. A hole's or a pin's surface the same way: its
        // size is shown where it is a circle (ASME Y14.5 1.8), the leader
        // to its rim
        double best = -1;
        for (auto& a : axes) {
            double d = std::fabs(gp_Vec(a).Dot(gp_Vec(p.dir)));
            if (d > best + 1e-9) {
                best = d;
                z = a;
            }
        }
        z = gp_Vec(z).Dot(gp_Vec(p.dir)) < 0 ? -gp_Vec(z) : gp_Vec(z);
        // Prefer looking down or from the front: a view from below or
        // behind only when the axis says so
        if (z.Z() < -0.5 || z.Y() > 0.5 || z.X() < -0.5) {
            z.Reverse();
        }
        double far = -1e100;
        const TopoDS_Shape shape = feature->shape();
        for (TopExp_Explorer xp(shape, TopAbs_VERTEX); xp.More(); xp.Next()) {
            gp_Pnt v = BRep_Tool::Pnt(TopoDS::Vertex(xp.Current()));
            double d = gp_Vec(v.XYZ()).Dot(gp_Vec(z));
            if (d > far) {
                far = d;
                target = v;
            }
        }
    }
    else {
        // The direction the feature faces at the target, then the standard
        // view looking most squarely along it
        gp_Vec n(0, 0, 1);
        switch (p.type) {
            case Primitive::Cylinder:
            case Primitive::Cone: {
                gp_Vec v(p.loc, target);
                n = v - gp_Vec(p.dir) * v.Dot(gp_Vec(p.dir));
                break;
            }
            case Primitive::Sphere:
                n = gp_Vec(p.loc, target);
                break;
            default:
                break;
        }
        if (n.Magnitude() < 1e-9) {
            n = gp_Vec(0, 0, 1);
        }
        double best = -2;
        for (auto& a : axes) {
            double d = n.Dot(gp_Vec(a)) / n.Magnitude();
            if (d > best) {
                best = d;
                z = a;
            }
        }
    }
    // Up: the world's up where the plane can show it, else its y
    gp_Vec up(0, 0, 1);
    up = up - gp_Vec(z) * up.Dot(gp_Vec(z));
    if (up.Magnitude() < 1e-6) {
        up = gp_Vec(0, 1, 0);
        up = up - gp_Vec(z) * up.Dot(gp_Vec(z));
    }
    gp_Dir y(up);
    gp_Dir x = y.Crossed(z);
    // Off the face a little, and up and to the right of the target
    gp_Pnt origin = target.Translated(gp_Vec(z) * (0.05 * h) + gp_Vec(x) * (3 * h)
                                      + gp_Vec(y) * (2 * h));
    plane = gp_Ax3(origin, z, x);
    return true;
}

Callout* Callout::attachedParent() const
{
    auto parent = freecad_cast<Callout*>(AttachedTo.getValue());
    // A loop is no stack: each would wait on the other
    int depth = 0;
    for (auto c = parent; c; c = freecad_cast<Callout*>(c->AttachedTo.getValue())) {
        if (c == this || ++depth > 64) {
            return nullptr;
        }
    }
    return parent;
}

bool Callout::inView(const View* view) const
{
    for (auto obj : Views.getValues()) {
        if (obj == view) {
            return true;
        }
    }
    return false;
}

View* Callout::planeView() const
{
    for (auto obj : Views.getValues()) {
        auto view = freecad_cast<View*>(obj);
        if (view && view->AnnotationPlane.getValue()) {
            return view;
        }
    }
    return nullptr;
}

bool Callout::autoPlane(double h, gp_Ax3& plane, gp_Pnt& target) const
{
    if (!defaultPlane(calloutReference(), h, plane, target)) {
        return false;
    }
    gp_Ax3 frame;
    if (viewFrame(frame)) {
        // In the view's plane through the target
        return Callout::planeIn(frame, h, plane);
    }
    return true;
}

namespace
{
/// The turn of \a view's camera as PlacedBy keeps it
std::vector<double> cameraTurn(const View* view)
{
    std::vector<double> q(4);
    view->Camera.getValue().getRotation().getValue(q[0], q[1], q[2], q[3]);
    return q;
}
}  // namespace

bool Callout::viewFrame(gp_Ax3& frame) const
{
    const View* view = planeView();
    if (!view) {
        return false;
    }
    frame = view->frame();
    const auto& by = PlacedBy.getValues();
    if (by.size() == 4
        && Base::Rotation(by[0], by[1], by[2], by[3])
               .isSame(view->Camera.getValue().getRotation(), 1e-9)) {
        const Base::Rotation& own = Plane.getValue().getRotation();
        const Base::Vector3d z = own.multVec(Base::Vector3d(0, 0, 1));
        const Base::Vector3d x = own.multVec(Base::Vector3d(1, 0, 0));
        frame = gp_Ax3(frame.Location(), gp_Dir(z.x, z.y, z.z), gp_Dir(x.x, x.y, x.z));
    }
    return true;
}

void Callout::keepPlacedBy()
{
    const View* view = planeView();
    std::vector<double> by = view ? cameraTurn(view) : std::vector<double> {0.0};
    if (PlacedBy.getValues() != by) {
        Base::StateLocker guard(_placing);
        PlacedBy.setValues(by);
    }
}

namespace
{
/// Callouts landing together on parallel planes are stacked, each a slot up
void toSlot(gp_Ax3& ax, int slot, double h)
{
    if (slot != 0) {
        ax.Translate(gp_Vec(ax.YDirection()) * (slot * 3.0 * h));
    }
}

Base::Placement toPlacement(const gp_Ax3& ax)
{
    gp_Trsf trsf;
    trsf.SetTransformation(ax);
    trsf.Invert();
    Base::Matrix4D mat;
    Part::TopoShape::convertToMatrix(trsf, mat);
    return Base::Placement(mat);
}
}  // namespace

bool Callout::standsBelow(const gp_Ax3& plane) const
{
    gp_Ax3 own;
    gp_Pnt target;
    return defaultPlane(calloutReference(), 1.0, own, target)
        && own.Direction().Dot(plane.YDirection()) < -0.5;
}

bool Callout::planeIn(const gp_Ax3& view, double h, gp_Ax3& plane) const
{
    gp_Ax3 own;
    gp_Pnt target;
    if (!defaultPlane(calloutReference(), h, own, target)) {
        return false;
    }
    // Up and to the right of the target, away from the part: on the other
    // side where the feature faces left or down in this plane, by as much as
    // is drawn
    Drawing d;
    layout(d, h);
    const gp_Vec x(view.XDirection()), y(view.YDirection()), z(view.Direction());
    const gp_Vec out(own.Direction());
    const double right = out.Dot(x) < -0.5 ? -(3 * h + std::max(d.xmax, 0.0)) : 3 * h;
    const double up = out.Dot(y) < -0.5 ? -(2 * h + std::max(d.ymax, 0.0)) : 2 * h;
    plane = gp_Ax3(target.Translated(z * (0.05 * h) + x * right + y * up),
                   view.Direction(), view.XDirection());
    return true;
}

bool Callout::placeIn(const gp_Ax3& view, Base::Placement& plane) const
{
    const double h = TextHeight.getValue() > 0 ? TextHeight.getValue() : 3.5;
    gp_Ax3 ax;
    if (attachedParent() || !planeIn(view, h, ax)) {
        return false;
    }
    const int slot = autoSlot(ax, h);
    toSlot(ax, standsBelow(ax) ? -slot : slot, h);
    plane = toPlacement(ax);
    return true;
}

std::vector<Callout::PlaneChoice> Callout::planeChoices() const
{
    std::vector<PlaneChoice> res;
    auto feature = calloutReference();
    gp_Ax3 own;
    gp_Pnt target;
    if (!defaultPlane(feature, 1.0, own, target)) {
        return res;
    }
    auto offer = [&](const char* name, const gp_Ax3& view) {
        Base::Placement plane;
        if (holds(view.Direction()) && placeIn(view, plane)) {
            res.push_back({name, plane});
        }
    };
    if (feature->facePrimitives().size() == 1
        && feature->facePrimitives().front().type == Primitive::Plane) {
        offer("Face", own);
    }
    // Seen from the side the feature faces: a face underneath from below, so
    // that what is on it is not drawn inside the part. It reads upright from
    // either side (UprightAt)
    const struct
    {
        const char* name;
        gp_Dir z, x;
    } mains[] = {{"Top", gp::DZ(), gp::DX()},
                 {"Front", -gp::DY(), gp::DX()},
                 {"Right", gp::DX(), gp::DY()}};
    for (auto& m : mains) {
        const bool behind = gp_Vec(own.Direction()).Dot(gp_Vec(m.z)) < -0.5;
        offer(m.name, behind ? gp_Ax3(gp_Pnt(), -m.z, -m.x) : gp_Ax3(gp_Pnt(), m.z, m.x));
    }
    return res;
}

bool Callout::way(gp_Dir& dir) const
{
    gp_Ax3 plane;
    gp_Pnt target;
    if (!defaultPlane(calloutReference(), 1.0, plane, target)) {
        return false;
    }
    dir = plane.Direction();
    return true;
}

bool Callout::looks() const
{
    auto feature = calloutReference();
    double width = 0;
    return feature && feature->primitive().type == Primitive::Plane
        && !(feature->facePrimitives().size() > 1
             && Geom::width(feature->facePrimitives(), width));
}

bool Callout::placedAnew(const gp_Dir* before)
{
    bool freed = false;
    auto above = freecad_cast<Callout*>(AttachedTo.getValue());
    if (above
        && (Api::ownLines(this)
            || !ElementReference::samePlace(calloutReference(), above->calloutReference()))) {
        // Not on what the one it stood under is on; or one with its own
        // lines, put under another by an older version. The panel puts it
        // back under one that goes along with it
        AttachedTo.setValue(nullptr);
        freed = true;
    }
    // Automatic it is already, and one under another has that one's plane
    if (AutoPlace.getValue() || attachedParent()) {
        return freed;
    }
    gp_Dir now;
    if (fitsPlane()
        && (!before || !way(now)
            || (looks() ? now.IsEqual(*before, 1e-6) : now.IsParallel(*before, 1e-6)))) {
        return freed;
    }
    AutoPlace.setValue(true);
    return true;
}

int Callout::autoSlot(const gp_Ax3& mine, double h) const
{
    auto set = getSet();
    if (!set) {
        return 0;
    }
    int slot = 0;
    for (auto obj : set->Group.getValues()) {
        if (obj == this) {
            break;
        }
        auto other = freecad_cast<Callout*>(obj);
        if (!other || !other->AutoPlace.getValue() || other->attachedParent()) {
            continue;
        }
        double oh = other->TextHeight.getValue() > 0 ? other->TextHeight.getValue() : h;
        // A composite frame's lower segment is its upper's row, no callout
        // landing there of its own
        double below = 0;
        if (other->composedUnder(oh, below)) {
            continue;
        }
        gp_Ax3 ax;
        gp_Pnt t;
        if (!other->landing(oh, ax, t)) {
            continue;
        }
        if (!ax.Direction().IsEqual(mine.Direction(), 1e-6)) {
            continue;
        }
        if (ax.Location().Distance(mine.Location()) < 12.0 * h) {
            ++slot;
        }
    }
    return slot;
}

void Callout::touchLaterSlots() const
{
    auto set = getSet();
    if (!set) {
        return;
    }
    bool after = false;
    for (auto obj : set->Group.getValues()) {
        if (obj == this) {
            after = true;
            continue;
        }
        auto other = freecad_cast<Callout*>(obj);
        if (after && other && other->AutoPlace.getValue() && !other->attachedParent()
            && !other->isTouched()) {
            other->touch();
        }
    }
}

namespace
{
/// A count of the recomputes begun, any document's: a landing kept is of
/// one recompute, not carried into the next
unsigned long recomputes()
{
    static unsigned long count = 0;
    static bool subscribed = []() {
        App::GetApplication().signalBeforeRecomputeDocument.connect(
            [](const App::Document&) { ++count; });
        return true;
    }();
    (void)subscribed;
    return count;
}
}  // namespace

std::vector<TopoDS_Shape> Callout::landingInputs() const
{
    std::vector<TopoDS_Shape> res;
    auto shapeOf = [&](const App::DocumentObject* obj) {
        auto prop = obj ? freecad_cast<Part::PropertyPartShape*>(obj->getPropertyByName("Shape"))
                        : nullptr;
        res.push_back(prop ? prop->getShape().getShape() : TopoDS_Shape());
    };
    for (auto obj : getOutList()) {
        shapeOf(obj);
        // A Feature object of a file from before the sides: its parts
        if (auto feat = TolerancedFeature::referenceOf(obj)) {
            for (auto part : feat->references().getValues()) {
                shapeOf(part);
            }
        }
    }
    return res;
}

bool Callout::landing(double h, gp_Ax3& plane, gp_Pnt& target) const
{
    std::vector<TopoDS_Shape> inputs = landingInputs();
    auto same = [&]() {
        if (!_landing.valid || _landing.h != h || _landing.recompute != recomputes()
            || _landing.inputs.size() != inputs.size()) {
            return false;
        }
        for (std::size_t i = 0; i < inputs.size(); ++i) {
            if (!inputs[i].IsEqual(_landing.inputs[i])) {
                return false;
            }
        }
        return true;
    };
    if (!same()) {
        Landing l;
        l.h = h;
        l.recompute = recomputes();
        l.ok = calloutTarget(l.target) && autoPlane(h, l.plane, l.target);
        l.inputs = std::move(inputs);
        l.valid = true;
        _landing = std::move(l);
    }
    plane = _landing.plane;
    target = _landing.target;
    return _landing.ok;
}

void Callout::updatePresentation()
{
    // The one whose graphic drew it too is edited, drawn from what it says:
    // so is this, not the file's graphic of both under it
    if (UseImported.getValue()) {
        auto other = freecad_cast<Callout*>(ImportedWith.getValue());
        if (other && other != this && !other->UseImported.getValue()) {
            UseImported.setValue(false);
        }
    }
    if (drawnByAnother()) {
        if (UprightAt.getSize()) {
            UprightAt.setValues({});
        }
        if (!Presentation.getShape().isNull()) {
            Presentation.setValue(TopoDS_Shape());
        }
        std::string text = Font::toUtf8(equivalentText());
        if (EquivalentText.getStrValue() != text) {
            EquivalentText.setValue(text);
        }
        return;
    }
    if (UseImported.getValue() && !ImportedGraphic.getShape().isNull()) {
        if (UprightAt.getSize()) {
            UprightAt.setValues({});
        }
        Presentation.setValue(ImportedGraphic.getShape().getShape());
        std::string text = Font::toUtf8(equivalentText());
        if (EquivalentText.getStrValue() != text) {
            EquivalentText.setValue(text);
        }
        return;
    }
    double h = TextHeight.getValue();
    if (h <= 0.0) {
        h = 3.5;
    }
    gp_Pnt target;
    bool hasTarget = calloutTarget(target);

    Callout* parent = attachedParent();
    double below = 0.5 * h;
    bool composed = false;
    if (!parent) {
        parent = composedUnder(h, below);
        composed = parent != nullptr;
    }
    // A composite frame's rows, each 2h, turn as one about the middle of
    // them all: each about its own, seen from below the upper read under its
    // lowers. Its span in this one's drawing, as laid out below
    double stackTop = 0, stackBottom = 0;
    bool stacked = false;
    if (parent) {
        // Under the parent's drawing, left edges in line, in its plane
        double ph = parent->TextHeight.getValue() > 0 ? parent->TextHeight.getValue() : h;
        Drawing above;
        parent->layout(above, ph);
        Base::Placement pla = parent->Plane.getValue();
        {
            Base::StateLocker guard(_placing);
            if (!pla.isSame(Plane.getValue(), 1e-9)) {
                Plane.setValue(pla);
            }
        }
        Drawing mine;
        layout(mine, h);
        if (composed && !above.isEmpty() && !mine.isEmpty()) {
            // Its top is below under the upper's bottom (in the upper's
            // drawing above.ymin - below), the last row 2h each further down
            stacked = true;
            stackTop = mine.ymax + below + (above.ymax - above.ymin);
            stackBottom = mine.ymax + below - 2 * h * composedRows();
        }
        if (!above.isEmpty() && !mine.isEmpty()) {
            pla = pla
                * Base::Placement(Base::Vector3d(above.xmin - mine.xmin,
                                                 above.ymin - below - mine.ymax, 0),
                                  Base::Rotation());
            Base::StateLocker guard(_placing);
            if (!pla.isSame(Plane.getValue(), 1e-9)) {
                Plane.setValue(pla);
            }
        }
    }
    else if (AutoPlace.getValue() && hasTarget) {
        gp_Ax3 ax;
        if (autoPlane(h, ax, target)) {
            // Callouts landing together on parallel planes are stacked, each
            // a slot up, in the set's order -- deterministic, whatever order
            // they recompute in (docs/GDandT.md sec 6.4)
            const int slot = autoSlot(ax, h);
            toSlot(ax, standsBelow(ax) ? -slot : slot, h);
            const Base::Placement pla = toPlacement(ax);
            if (!pla.isSame(Plane.getValue(), 1e-9)) {
                Base::StateLocker guard(_placing);
                Plane.setValue(pla);
            }
            keepPlacedBy();
        }
    }

    Drawing d;
    layout(d, h);
    // A frame, a datum's box, a note turn whole; a dimension marks its value
    d.uprightAll();
    if (!parent && composedRows() > 0 && !d.isEmpty()) {
        // The upper of a composite frame, its lowers under it
        stacked = true;
        stackTop = d.ymax;
        stackBottom = d.ymin - 2 * h * composedRows();
    }
    if (stacked) {
        d.uprightAbout((stackTop + stackBottom) / 2);
    }

    // The leader, in the plane: the target as the plane sees it (a target
    // off the plane is drawn where it projects, CAx-IF sec 8.3)
    Base::Matrix4D toPlane = Plane.getValue().toMatrix();
    toPlane.inverseOrthogonal();
    if (!parent && ShowLeader.getValue() && hasTarget && !d.isEmpty()
        && leaderStyle() != NoLeader) {
        Base::Vector3d t = toPlane * Base::Vector3d(target.X(), target.Y(), target.Z());
        double my = (d.ymin + d.ymax) / 2;
        double mx = (d.xmin + d.xmax) / 2;
        double sx, sy;
        if (leaderStyle() == TriangleLeader) {
            // From the datum box's middle, below or above
            sx = mx;
            sy = t.y < my ? d.ymin : d.ymax;
        }
        else {
            sx = std::fabs(t.x - d.xmin) < std::fabs(t.x - d.xmax) ? d.xmin : d.xmax;
            sy = my;
        }
        double dx = t.x - sx, dy = t.y - sy;
        double len = std::hypot(dx, dy);
        if (len > 1e-9) {
            if (leaderStyle() == TriangleLeader) {
                double s = h;
                double ux = dx / len, uy = dy / len;
                double bx = t.x - ux * s, by = t.y - uy * s;
                double w = s * 0.6;
                d.line(sx, sy, bx, by);
                d.fill({{t.x - uy * w, t.y + ux * w}, {t.x + uy * w, t.y - ux * w}, {bx, by}});
            }
            else if (leaderStyle() == PlainLeader) {
                d.line(sx, sy, t.x, t.y);
            }
            else {
                d.line(sx, sy, t.x, t.y);
                d.arrow(t.x, t.y, dx, dy, h);
            }
        }
    }

    // What stays first, then each part that turns (UprightAt)
    gp_Trsf trsf;
    Part::TopoShape::convertTogpTrsf(Plane.getValue().toMatrix(), trsf);
    TopLoc_Location loc(trsf);
    BRep_Builder builder;
    TopoDS_Compound shape, stays;
    builder.MakeCompound(shape);
    builder.MakeCompound(stays);
    builder.Add(stays, d.rest().Moved(loc));
    TopoDS_Shape onPart = mark(h);
    if (!onPart.IsNull()) {
        builder.Add(stays, onPart);
    }
    builder.Add(shape, stays);
    std::vector<Base::Vector3d> at;
    for (auto& u : d.uprights()) {
        builder.Add(shape, u.shape.Moved(loc));
        at.emplace_back(u.x, u.y, 0.0);
    }
    if (at != UprightAt.getValues()) {
        UprightAt.setValues(at);
    }
    Presentation.setValue(shape);
    std::string text = Font::toUtf8(equivalentText());
    if (EquivalentText.getStrValue() != text) {
        EquivalentText.setValue(text);
    }
}


bool PMI_CalloutLayout(App::DocumentObject* callout,
                       double fontSize,
                       TopoDS_Shape& drawing,
                       double bounds[4])
{
    auto pmi = dynamic_cast<PMI::Callout*>(callout);
    if (!pmi || !bounds) {
        return false;
    }
    PMI::Drawing d;
    pmi->layout(d, fontSize);
    if (d.isEmpty()) {
        return false;
    }
    drawing = d.shape();
    bounds[0] = d.xmin;
    bounds[1] = d.ymin;
    bounds[2] = d.xmax;
    bounds[3] = d.ymax;
    return true;
}
