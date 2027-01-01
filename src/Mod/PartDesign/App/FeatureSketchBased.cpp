/***************************************************************************
 *   Copyright (c) 2010 Juergen Riegel <FreeCAD@juergen-riegel.net>        *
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
# include <algorithm>
# include <Bnd_Box.hxx>
# include <BRep_Builder.hxx>
# include <BRep_Tool.hxx>
# include <BRepAdaptor_Curve.hxx>
# include <BRepAdaptor_Surface.hxx>
# include <BRepBndLib.hxx>
# include <BRepBuilderAPI_Copy.hxx>
# include <BRepBuilderAPI_MakeEdge.hxx>
# include <BRepBuilderAPI_MakeFace.hxx>
# include <BRepBuilderAPI_MakeWire.hxx>
# include <BRepExtrema_DistShapeShape.hxx>
# include <BRepGProp.hxx>
# include <BRepGProp_Face.hxx>
# include <BRepLProp_SLProps.hxx>
# include <BRepProj_Projection.hxx>
# include <Extrema_ExtCC.hxx>
# include <Extrema_POnCurv.hxx>
# include <gp_Circ.hxx>
# include <gp_Pln.hxx>
# include <GProp_GProps.hxx>
# include <ShapeAnalysis.hxx>
# include <Standard_Version.hxx>
# include <TopExp.hxx>
# include <TopExp_Explorer.hxx>
# include <TopoDS_Face.hxx>
# include <TopoDS_Vertex.hxx>
# include <TopoDS_Wire.hxx>
# include <TopTools_IndexedDataMapOfShapeListOfShape.hxx>
# include <TopTools_IndexedMapOfShape.hxx>
#endif

#include <functional>
#include <BRepTools_WireExplorer.hxx>
#include <ElSLib.hxx>
#include <ShapeExtend_WireData.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS.hxx>

#include <App/Document.h>
#include <App/ElementNamingUtils.h>
#include <App/MappedElement.h>
#include <App/ObjectIdentifier.h>
#include <App/OriginFeature.h>
#include <Base/Console.h>
#include <Base/Reader.h>
#include <Mod/Part/App/FaceMakerCheese.h>
#include <Mod/Part/App/Geometry.h>
#include <Mod/Part/App/FeatureOffset.h>
#include <Mod/Part/App/PartParams.h>
#include <Mod/Part/App/TopoShapeOpCode.h>
#include "Body.h"
#include "FeatureSketchBased.h"
#include "DatumLine.h"
#include "DatumPlane.h"


FC_LOG_LEVEL_INIT("PartDesign",true,true);

using namespace PartDesign;

PROPERTY_SOURCE(PartDesign::ProfileBased, PartDesign::FeatureAddSub)

const char* ProfileBased::StartTypesEnums[] = {"Profile plane", "Offset", "Reference", nullptr};

ProfileBased::ProfileBased()
{
    ADD_PROPERTY_TYPE(Profile,(0),"SketchBased", App::Prop_None, "Reference to sketch");
    ADD_PROPERTY_TYPE(ClaimChildren, (false), "Base",App::Prop_Output,"Claim linked object as children");
    ADD_PROPERTY_TYPE(Midplane,(0),"SketchBased", App::Prop_None, "Extrude symmetric to sketch face");
    ADD_PROPERTY_TYPE(Reversed, (0),"SketchBased", App::Prop_None, "Reverse extrusion direction");
    ADD_PROPERTY_TYPE(UpToFace,(0),"SketchBased",(App::PropertyType)(App::Prop_None),"Face where feature will end");
    ADD_PROPERTY_TYPE(UpToShape,(nullptr),"SketchBased",(App::PropertyType)(App::Prop_None),"Faces or shapes where feature will end");
    ADD_PROPERTY_TYPE(AllowMultiFace,(false),"SketchBased", App::Prop_None, "Allow multiple faces in profile");

    ADD_PROPERTY_TYPE(Fit, (0.0), "SketchBased", App::Prop_None, "Shrink or expand the profile for fitting");
    ADD_PROPERTY_TYPE(FitJoin,(long(0)),"SketchBased",App::Prop_None,"Fit join type");
    FitJoin.setEnums(Part::Offset::JoinEnums);

    ADD_PROPERTY_TYPE(InnerFit, (0.0), "SketchBased", App::Prop_None, 
            "Inner tolerance: grows all the holes of the profile by this much on each side,\n"
            "a negative value shrinks them");
    ADD_PROPERTY_TYPE(InnerFitJoin,(long(0)),"SketchBased",App::Prop_None,"How the corners of the profile's holes are made when Inner tolerance grows them");
    InnerFitJoin.setEnums(Part::Offset::JoinEnums);

    ADD_PROPERTY_TYPE(Linearize,(false), "SketchBased", App::Prop_None,
            "Linearize the resulting shape by simplifying linear edge\n"
            "and planar face into line and plane.");

    ADD_PROPERTY_TYPE(_ProfileBasedVersion,(0),"Part Design",(App::PropertyType)(App::Prop_Hidden), 0);
    // (outputs: set when an older file is restored, which is no edit)
    ADD_PROPERTY_TYPE(_FitRule,(0),"Part Design",
                      (App::PropertyType)(App::Prop_Hidden | App::Prop_Output), 0);
    ADD_PROPERTY_TYPE(_FitFlip,(false),"Part Design",
                      (App::PropertyType)(App::Prop_Hidden | App::Prop_Output), 0);
    ADD_PROPERTY_TYPE(_InnerFitRule,(0),"Part Design",
                      (App::PropertyType)(App::Prop_Hidden | App::Prop_Output), 0);
}

short ProfileBased::mustExecute() const
{
    if (Profile.isTouched() ||
        Midplane.isTouched() ||
        Reversed.isTouched() ||
        UpToFace.isTouched())
        return 1;
    return PartDesign::FeatureAddSub::mustExecute();
}

void ProfileBased::setupObject()
{
    FeatureAddSub::setupObject();
    AllowMultiFace.setValue(true);
    Linearize.setValue(Part::PartParams::getLinearizeExtrusionDraft());
    _ProfileBasedVersion.setValue(2);
    _FitRule.setValue(3);
    _InnerFitRule.setValue(1);
}

/// \a shape with each of its faces forward, which is what rule 1 offset
static TopoShape forwardFaces(const TopoShape &shape)
{
    if (shape.isNull())
        return shape;
    if (shape.shapeType(true) == TopAbs_FACE) {
        if (shape.getShape().Orientation() != TopAbs_REVERSED)
            return shape;
        TopoShape res(shape);
        res.setShape(shape.getShape().Oriented(TopAbs_FORWARD), false);
        return res;
    }
    bool any = false;
    std::vector<TopoShape> faces = shape.getSubTopoShapes(TopAbs_FACE);
    for (auto &face : faces) {
        if (face.getShape().Orientation() == TopAbs_REVERSED) {
            face.setShape(face.getShape().Oriented(TopAbs_FORWARD), false);
            any = true;
        }
    }
    if (!any)
        return shape;
    TopoShape res(shape.Tag, shape.Hasher);
    res.makECompound(faces);
    return res;
}

namespace {
double shapeArea(const TopoShape &shape)
{
    GProp_GProps props;
    BRepGProp::SurfaceProperties(shape.getShape(), props);
    return props.Mass();
}

/// The size of \a shape's bounding box, which an offset of a planar face's
/// outer boundary grows or shrinks with the offset, whatever its holes do
double shapeExtent(const TopoShape &shape)
{
    Bnd_Box box;
    BRepBndLib::AddOptimal(shape.getShape(), box, false, false);
    if (box.IsVoid())
        return 0.0;
    double x0, y0, z0, x1, y1, z1;
    box.Get(x0, y0, z0, x1, y1, z1);
    return (x1 - x0) + (y1 - y0) + (z1 - z0);
}

/// The signs that make \a face's offset run as a sketch's does: a positive
/// \a outer grows the outer boundary, a positive \a inner the holes. Which
/// way an offset runs comes of the outer wire's turn about the plane the
/// offset finds -- a circle's own axis, for one -- and a solid's face may
/// have it either way, the same face from one recompute to the next (entry
/// 197). \a res is the offset with the signs found.
void fitSigns(const TopoShape &face, double outer, double inner,
              TopoShape::JoinType join, TopoShape::JoinType innerJoin,
              double &outerSign, double &innerSign, TopoShape &res)
{
    const double tiny = Precision::Confusion();
    outerSign = innerSign = 1.0;
    TopoShape outerOnly = face;
    if (std::abs(outer) > tiny) {
        const double extent = shapeExtent(face);
        outerOnly = face.makEOffsetFace(outer, 0.0, join, innerJoin);
        if ((shapeExtent(outerOnly) - extent) * outer < 0.0) {
            outerSign = -1.0;
            outerOnly = face.makEOffsetFace(-outer, 0.0, join, innerJoin);
        }
    }
    if (std::abs(inner) <= tiny) {
        res = outerOnly;
        return;
    }
    const double area = shapeArea(outerOnly);
    res = face.makEOffsetFace(outerSign * outer, inner, join, innerJoin);
    // a hole grown is less of the face
    if ((shapeArea(res) - area) * inner > 0.0) {
        innerSign = -1.0;
        res = face.makEOffsetFace(outerSign * outer, -inner, join, innerJoin);
    }
}
} // namespace

/// \a shape fitted by \a rule (ProfileBased::_FitRule), the earlier ones as
/// they ran, for a file that has them
static TopoShape fitProfile(const TopoShape &shape, int rule, bool flip,
                            double fit, double innerFit,
                            TopoShape::JoinType join, TopoShape::JoinType innerJoin)
{
    const double sign = flip ? -1.0 : 1.0;
    if (rule == 0)
        return shape.makEOffsetFace(fit, innerFit, join, innerJoin);
    if (rule == 1)
        return forwardFaces(shape).makEOffsetFace(sign * fit, sign * innerFit, join, innerJoin);

    // By the geometry: each face as a sketch's, and a face of a solid too
    TopoShape res;
    double outerSign, innerSign;
    std::vector<TopoShape> faces = shape.getSubTopoShapes(TopAbs_FACE);
    if (faces.size() <= 1) {
        fitSigns(shape, sign * fit, sign * innerFit, join, innerJoin, outerSign, innerSign, res);
        return res;
    }
    // Several: one offset of them all, as before, where they agree; the
    // faces one by one where they do not
    std::vector<TopoShape> fitted;
    bool agree = true;
    double firstOuter = 0.0, firstInner = 0.0;
    for (auto &face : faces) {
        fitSigns(face, sign * fit, sign * innerFit, join, innerJoin, outerSign, innerSign, res);
        fitted.push_back(res);
        if (fitted.size() == 1) {
            firstOuter = outerSign;
            firstInner = innerSign;
        }
        else if (outerSign != firstOuter || innerSign != firstInner)
            agree = false;
    }
    if (agree)
        return shape.makEOffsetFace(firstOuter * sign * fit, firstInner * sign * innerFit,
                                    join, innerJoin);
    return TopoShape(shape.Tag, shape.Hasher).makECompound(fitted, nullptr, false);
}

/// The area an open wire closes with the line between its ends, in \a pln,
/// signed by the way its edges run. The wire's own orientation flag is not
/// read: it does not survive to the revolution (fitOpenWires())
static double chordArea(const TopoShape &wire, const gp_Pln &pln)
{
    const TopoDS_Wire w = TopoDS::Wire(wire.getShape().Oriented(TopAbs_FORWARD));
    std::vector<gp_Pnt> points;
    for (BRepTools_WireExplorer xp(w); xp.More(); xp.Next()) {
        const TopoDS_Edge &edge = xp.Current();
        BRepAdaptor_Curve curve(edge);
        double first = curve.FirstParameter(), last = curve.LastParameter();
        if (edge.Orientation() == TopAbs_REVERSED)
            std::swap(first, last);
        const int count = 64;
        for (int i = 0; i < count; ++i)
            points.push_back(curve.Value(first + (last - first) * i / count));
        points.push_back(curve.Value(last));
    }
    if (points.size() < 3)
        return 0.0;
    double area = 0.0, u0 = 0.0, v0 = 0.0, u1 = 0.0, v1 = 0.0;
    ElSLib::Parameters(pln, points.back(), u0, v0);
    for (const auto &p : points) {
        ElSLib::Parameters(pln, p, u1, v1);
        area += u0 * v1 - u1 * v0;
        u0 = u1;
        v0 = v1;
    }
    return area / 2.0;
}

/// \a open's open wires offset to one side by \a fit, the side told by the
/// geometry: a positive Fit grows the region each wire closes with the line
/// between its ends, as it grows a face (entry 198). Open wires were never
/// fitted before rule 3: the offset's result was dropped.
static TopoShape fitOpenWires(const TopoShape &open, double fit, TopoShape::JoinType join)
{
    gp_Pln pln;
    if (!open.findPlane(pln))
        THROWM(Base::RuntimeError,
               QT_TRANSLATE_NOOP("Exception", "Fit cannot run on an open profile that is not planar"))
    std::vector<TopoShape> fitted;
    for (auto &wire : open.getSubTopoShapes(TopAbs_WIRE)) {
        const double signedArea = chordArea(wire, pln);
        const double area = std::abs(signedArea);
        if (area <= Precision::Confusion())
            THROWM(Base::RuntimeError,
                   QT_TRANSLATE_NOOP("Exception",
                                     "Which way Fit runs on an open profile is told by the area "
                                     "it closes with the line between its ends, and this "
                                     "profile closes none. Set Fit to 0."))
        auto offsetArea = [&](const TopoShape &shape) {
            if (shape.shapeType(true) == TopAbs_WIRE)
                return chordArea(shape, pln);
            double sum = 0.0;
            for (auto &w : shape.getSubTopoShapes(TopAbs_WIRE))
                sum += chordArea(w, pln);
            return sum;
        };
        TopoShape res = wire.makEOffset2D(fit, join, /*fill*/false, /*allowOpenResult*/true);
        if ((std::abs(offsetArea(res)) - area) * fit < 0.0)
            res = wire.makEOffset2D(-fit, join, /*fill*/false, /*allowOpenResult*/true);
        // Running the way the drawn wire ran, which is what a revolution's
        // surface faces by: the offset hands it back either way, and only
        // its edges' own way survives (a reversed wire's flag is dropped on
        // the way to the revolution). The edges flipped, in turn reversed,
        // the names carried over.
        if (res.shapeType(true) == TopAbs_WIRE && offsetArea(res) * signedArea < 0.0) {
            Handle(ShapeExtend_WireData) data = new ShapeExtend_WireData(
                TopoDS::Wire(res.getShape().Oriented(TopAbs_FORWARD)));
            data->Reverse();
            TopoShape reversed(res.Tag, res.Hasher, data->Wire());
            reversed.mapSubElement(res);
            res = reversed;
        }
        fitted.push_back(res);
    }
    return TopoShape(open.Tag, open.Hasher).makECompound(fitted, nullptr, false);
}

namespace {
/// \a holes, each a forward wire (splitWires()), run the same way round in
/// \a pln, by which an offset of them all together goes. Of a wire of one
/// edge it reads the curve, a circle's axis, and not the orientation.
void runAlike(std::vector<TopoShape> &holes, const gp_Pln &pln)
{
    const double way = chordArea(holes.front(), pln);
    for (auto &hole : holes) {
        if (chordArea(hole, pln) * way >= 0.0)
            continue;
        if (hole.countSubShapes(TopAbs_EDGE) != 1) {
            hole.setShape(hole.getShape().Reversed(), false);
            continue;
        }
        const TopoDS_Edge edge = TopoDS::Edge(hole.getSubShape(TopAbs_EDGE, 1));
        double first, last;
        Handle(Geom_Curve) curve = BRep_Tool::Curve(edge, first, last);
        if (curve.IsNull())
            continue;
        const TopoDS_Vertex v = TopExp::FirstVertex(edge);
        BRepBuilderAPI_MakeEdge mkEdge(curve->Reversed(), v, v,
                                       curve->ReversedParameter(last),
                                       curve->ReversedParameter(first));
        if (mkEdge.IsDone())
            hole.setShape(BRepBuilderAPI_MakeWire(mkEdge.Edge()).Shape(), false);
    }
}

/// Whether of the holes of \a before, a profile, some grew and others shrank
/// in \a after, the same with \a fit for its holes: told where they are as
/// many, each by the one in the same place
bool holesRunApart(const TopoShape &before, const TopoShape &after, double fit)
{
    auto boxes = [](const TopoShape &shape) {
        std::vector<Bnd_Box> res;
        for (auto &face : shape.getSubTopoShapes(TopAbs_FACE)) {
            std::vector<TopoShape> holes;
            face.splitWires(&holes, TopoShape::ReorientForward);
            for (auto &hole : holes) {
                res.emplace_back();
                BRepBndLib::AddOptimal(hole.getShape(), res.back(), false, false);
            }
        }
        return res;
    };
    auto middle = [](const Bnd_Box &box) {
        return gp_Pnt((box.CornerMin().XYZ() + box.CornerMax().XYZ()) / 2.0);
    };
    const auto was = boxes(before), is = boxes(after);
    if (was.size() < 2 || was.size() != is.size())
        return false;
    bool grew = false, shrank = false;
    for (const auto &box : was) {
        const auto same = std::min_element(is.begin(), is.end(), [&](const auto &a, const auto &b) {
            return middle(a).Distance(middle(box)) < middle(b).Distance(middle(box));
        });
        if (middle(*same).Distance(middle(box)) > std::abs(fit))
            return false;
        (same->SquareExtent() > box.SquareExtent() ? grew : shrank) = true;
    }
    return grew && shrank;
}

/// Whether two of \a holes, wires in one plane, touch, cross or lie in one
/// another
bool meet(const std::vector<TopoShape> &holes)
{
    std::vector<Bnd_Box> boxes;
    std::vector<TopoDS_Shape> faces;
    for (const auto &hole : holes) {
        Bnd_Box box;
        BRepBndLib::Add(hole.getShape(), box);
        for (size_t i = 0; i < boxes.size(); ++i) {
            if (box.IsOut(boxes[i]))
                continue;
            for (size_t j : {i, boxes.size()}) {
                faces.resize(holes.size());
                if (faces[j].IsNull())
                    faces[j] = BRepBuilderAPI_MakeFace(TopoDS::Wire(holes[j].getShape()), true);
            }
            BRepExtrema_DistShapeShape apart(faces[i], faces[boxes.size()]);
            if (!apart.IsDone() || apart.Value() <= Precision::Confusion())
                return true;
        }
        boxes.push_back(box);
    }
    return false;
}

/// The width and the height of \a shape in \a pln
std::pair<double, double> sizeIn(const TopoShape &shape, const gp_Pln &pln)
{
    gp_Trsf toPlane;
    toPlane.SetTransformation(pln.Position());
    Bnd_Box box;
    BRepBndLib::AddOptimal(shape.getShape().Moved(TopLoc_Location(toPlane)), box, false, false);
    if (box.IsVoid())
        return {0.0, 0.0};
    double x0, y0, z0, x1, y1, z1;
    box.Get(x0, y0, z0, x1, y1, z1);
    return {x1 - x0, y1 - y0};
}

/// Holes of the size \a before offset by \a fit, a positive one growing them,
/// by \a offset, which may run the other way: told by the size, which goes by
/// twice the fit at least, and not by the area, for a circle shrunk past its
/// middle comes out larger again. None where neither way is right.
std::vector<TopoShape> offsetRight(
    const std::function<std::vector<TopoShape>(double)> &offset,
    const std::pair<double, double> &before, double fit, const gp_Pln &pln)
{
    for (const double by : {fit, -fit}) {
        std::vector<TopoShape> wires;
        try {
            wires = offset(by);
        }
        catch (const Base::Exception &) {
        }
        catch (const Standard_Failure &) {
        }
        if (wires.empty())
            continue;
        const auto after = sizeIn(TopoShape().makECompound(wires, "", false), pln);
        const double slack = 1e-4 * std::max(1.0, std::abs(fit));
        const double wide = after.first - before.first - 2.0 * fit;
        const double high = after.second - before.second - 2.0 * fit;
        if (fit > 0.0 ? (wide > -slack && high > -slack) : (wide < slack && high < slack))
            return wires;
    }
    return {};
}

/// The outlines of \a holes, wires in \a pln that meet, as one: OCCT's offset
/// of circles that grow into one another has half of it only
std::vector<TopoShape> united(const std::vector<TopoShape> &holes, const gp_Pln &pln,
                              const App::StringHasherRef &hasher)
{
    std::vector<TopoShape> faces;
    for (const auto &hole : holes)
        faces.push_back(TopoShape(0, hasher).makEFace(std::vector<TopoShape>{hole},
                                                      nullptr, nullptr, &pln));
    std::vector<TopoShape> wires;
    const TopoShape all = TopoShape(0, hasher).makEFuse(faces).makERefine();
    for (auto &face : all.getSubTopoShapes(TopAbs_FACE)) {
        TopoShape outer = face.splitWires(&wires, TopoShape::ReorientForward);
        wires.push_back(outer);
    }
    return wires;
}

/// The holes of \a shape's faces fitted, a positive \a fit growing each of
/// them. One by one, since an offset of several at once goes by the way each
/// runs, and grew some as it shrank others (register 1325). Those grown into
/// one another are united; together only where one by itself fails, which a
/// shrunk one does that comes apart. \a closed is given how many of \a count
/// holes a negative one left nothing of.
TopoShape fitHoles(const TopoShape &shape, double fit, TopoShape::JoinType join,
                   int &closed, int &count)
{
    closed = count = 0;
    std::vector<TopoShape> fitted;
    for (auto &face : shape.getSubTopoShapes(TopAbs_FACE)) {
        std::vector<TopoShape> holes;
        TopoShape outer = face.splitWires(&holes, TopoShape::ReorientForward);
        gp_Pln pln;
        if (holes.empty() || outer.isNull() || !face.findPlane(pln)) {
            fitted.push_back(face);
            continue;
        }
        std::vector<TopoShape> wires, left;
        bool together = false;
        count += static_cast<int>(holes.size());
        for (auto &hole : holes) {
            const auto size = sizeIn(hole, pln);
            // no circle of that radius fits between two of its sides
            if (fit < 0.0
                && std::min(size.first, size.second) <= -2.0 * fit + Precision::Confusion())
                continue;
            left.push_back(hole);
            if (together)
                continue;
            const auto found = offsetRight(
                [&](double by) {
                    return hole.makEOffset2D(by, join).getSubTopoShapes(TopAbs_WIRE);
                },
                size, fit, pln);
            if (found.size() != 1) {
                together = true;
                continue;
            }
            wires.push_back(found.front());
        }
        int gone = static_cast<int>(holes.size() - left.size());
        // with none left it is for the offset of them all to say so
        if (together || wires.empty()) {
            if (left.empty()) {
                left = holes;
                gone = 0;
            }
            runAlike(left, pln);
            const TopoShape all = TopoShape(0, shape.Hasher).makECompound(left, "", false);
            auto offset = [&](double by) {
                return all.makEOffset2D(by, join, false, false, true)
                    .getSubTopoShapes(TopAbs_WIRE);
            };
            wires = offsetRight(offset, sizeIn(all, pln), fit, pln);
            if (wires.empty())
                THROWM(Base::CADKernelError,
                       QT_TRANSLATE_NOOP("Exception",
                                         "The holes cannot be offset by the Inner tolerance"))
            // what is left of a hole is within it
            if (fit < 0.0)
                gone += static_cast<int>(std::count_if(
                    left.begin(), left.end(), [&](const TopoShape &hole) {
                        const TopoShape face = TopoShape(0).makEFace(
                            std::vector<TopoShape>{hole}, nullptr, nullptr, &pln);
                        return std::none_of(wires.begin(), wires.end(), [&](const TopoShape &wire) {
                            BRepExtrema_DistShapeShape apart(face.getShape(), wire.getShape());
                            return apart.IsDone() && apart.Value() <= Precision::Confusion();
                        });
                    }));
        }
        else if (fit > 0.0 && meet(wires))
            wires = united(wires, pln, shape.Hasher);
        closed += gone;
        wires.push_back(outer);
        fitted.push_back(TopoShape(0, shape.Hasher).makEFace(wires, nullptr, nullptr, &pln));
    }
    return TopoShape(shape.Tag, shape.Hasher).makECompound(fitted, "", false);
}
} // namespace

void ProfileBased::onDocumentRestored()
{
    FeatureAddSub::onDocumentRestored();
    const int rule = _FitRule.getValue();
    if (rule < 0 || rule >= 2)
        return;
    // Made by an earlier rule, whose side is the one the file holds: 0, the
    // face as its solid had it (before entry 160), 1, the face forward with
    // _FitFlip read off its orientation flag (160 to 197). Neither tells the
    // side by the geometry: Pocket022 in scanner.FCStd had its reversed
    // face's 0.1 read as a shrink, and an update of the binder under it
    // shrank the pocket (entry 197). The side is that of the earlier rule
    // run on the file's face, which the profile still is before any
    // recompute, and kept by the geometry from here on, whatever the
    // solid's next recompute hands back.
    const bool oldFlip = _FitFlip.getValue();
    _FitRule.setValue(2);
    _FitFlip.setValue(false);
    const double fit = Fit.getValue();
    const double innerFit = InnerFit.getValue();
    const double tiny = Precision::Confusion();
    if (std::abs(fit) <= tiny && std::abs(innerFit) <= tiny)
        return;
    try {
        TopoShape face = getVerifiedFace(/*silent*/true, /*doFit*/false, /*allowOpen*/true);
        if (face.isNull() || !face.hasSubShape(TopAbs_FACE))
            return;
        const auto join = static_cast<TopoShape::JoinType>(FitJoin.getValue());
        const auto innerJoin = static_cast<TopoShape::JoinType>(InnerFitJoin.getValue());
        TopoShape before = fitProfile(face, rule, oldFlip, fit, innerFit, join, innerJoin);
        TopoShape same = fitProfile(face, 2, false, fit, innerFit, join, innerJoin);
        TopoShape flipped = fitProfile(face, 2, true, fit, innerFit, join, innerJoin);

        const double area = shapeArea(before), extent = shapeExtent(before);
        const double areaApart = std::abs(shapeArea(same) - shapeArea(flipped));
        const double extentApart = std::abs(shapeExtent(same) - shapeExtent(flipped));
        if (areaApart <= tiny && extentApart <= tiny)
            return; // either way the same profile
        // How far the file's profile is from \a m, in parts of the distance
        // between the two sides
        auto distance = [&](const TopoShape &m) {
            double d = 0.0;
            if (areaApart > tiny)
                d += std::abs(area - shapeArea(m)) / areaApart;
            if (extentApart > tiny)
                d += std::abs(extent - shapeExtent(m)) / extentApart;
            return d;
        };
        const double toSame = distance(same);
        const double toFlipped = distance(flipped);
        if (toSame < 0.1 && toSame <= toFlipped)
            return;
        if (toFlipped < 0.1) {
            _FitFlip.setValue(true);
            return;
        }
        // Neither: Fit and InnerFit ran different ways there, or faces did.
        // It fails rather than change unseen, until Fit is set again
        // (getVerifiedFace(), onChanged())
        _FitRule.setValue(-1);
        FC_WARN(getFullName() << ": which way its Fit ran cannot be told from its file");
    }
    catch (Base::Exception &) {
        _FitFlip.setValue(oldFlip);
    }
    catch (Standard_Failure &) {
        _FitFlip.setValue(oldFlip);
    }
}

void ProfileBased::Restore(Base::XMLReader &reader)
{
    FeatureAddSub::Restore(reader);
    // A feature of this fork made since 2022-09 has no Placement: it is
    // made where the body is, and its Placement follows its shape. One the
    // file holds with a Placement was made before, when a feature took the
    // Placement of what it was built on, and it keeps taking it. What reads
    // that Placement stays as the file has it -- a sketch on a flat face of
    // the feature picks its X axis among the feature's axes, and in
    // realthunder/FreeCAD#474 a sketch lay a quarter turn from where it was
    // drawn once its pad was made again unplaced, its constraints folding
    // it flat. The version does not tell the two: it is 1 for both.
    restoredPlaced = _ProfileBasedVersion.getValue() > 0
            && !Placement.getValue().isIdentity();
}

bool ProfileBased::isPlacedByPrevious() const
{
    return _ProfileBasedVersion.getValue() <= 0 || restoredPlaced;
}

TopLoc_Location ProfileBased::positionByPrevious(void)
{
    if (!isPlacedByPrevious())
        return TopLoc_Location();
    Part::Feature* feat = getBaseObject(/* silent = */ true);
    if (feat) {
        this->Placement.setValue(feat->Placement.getValue());
    }
    else {
        //no base. Use either Sketch support's placement, or sketch's placement itself.
        Part::Part2DObject* sketch = getVerifiedSketch();
        App::DocumentObject* support = sketch->Support.getValue();
        if (support && support->isDerivedFrom(App::GeoFeature::getClassTypeId())) {
            this->Placement.setValue(static_cast<App::GeoFeature*>(support)->Placement.getValue());
        }
        else {
            this->Placement.setValue(sketch->Placement.getValue());
        }
    }
    return getLocation().Inverted();
}

bool ProfileBased::shouldApplyPlacement()
{
    return isPlacedByPrevious();
}

void ProfileBased::transformPlacement(const Base::Placement& transform)
{
    Part::Feature* feat = getBaseObject(/* silent = */ true);
    if (feat) {
        feat->transformPlacement(transform);
    }
    else {
        Part::Part2DObject* sketch = getVerifiedSketch();
        sketch->transformPlacement(transform);
    }
    positionByPrevious();
}

Part::Part2DObject* ProfileBased::getVerifiedSketch(bool silent) const {
    App::DocumentObject* result = Profile.getValue();
    const char* err = nullptr;

    if (!result) {
        err = "No profile linked at all";
    }
    else {
        if (!result->isDerivedFrom<Part::Part2DObject>()) {
            err = "Linked object is not a Sketch or Part2DObject";
            result = nullptr;
        }
    }

    if (!silent && err) {
        THROWM(Base::RuntimeError, err)
    }

    return static_cast<Part::Part2DObject*>(result);
}

Part::Feature* ProfileBased::getVerifiedObject(bool silent) const {

    App::DocumentObject* result = Profile.getValue();
    const char* err = nullptr;

    if (!result) {
        err = "No object linked";
    }
    else {
        if (!result->isDerivedFrom<Part::Feature>())
            err = "Linked object is not a Sketch, Part2DObject or Feature";
    }

    if (!silent && err) {
        THROWM(Base::RuntimeError, err)
    }

    return static_cast<Part::Feature*>(result);
}

// Why no face came of a profile's wires: with several faces allowed an open
// wire is passed over, and only open ones make none; as one face, any stops it
static bool isOpenProfile(const TopoShape &shape, bool multiFace)
{
    if (shape.isNull())
        return false;
    const auto wires = shape.getSubTopoShapes(TopAbs_WIRE);
    const auto isOpen = [](const TopoShape &wire) { return !wire.isClosed(); };
    return multiFace ? !wires.empty() && std::all_of(wires.begin(), wires.end(), isOpen)
                     : std::any_of(wires.begin(), wires.end(), isOpen);
}

TopoShape ProfileBased::getVerifiedFace(bool silent,
                                        bool doFit,
                                        bool allowOpen,
                                        const App::DocumentObject *profile,
                                        const std::vector<std::string> &_subs) const
{
    auto obj = profile ? profile : Profile.getValue();
    if(!obj || !obj->getNameInDocument()) {
        if(silent)
            return TopoShape();
        THROWM(Base::ValueError, "No profile linked")
    }
    const auto &subs = profile ? _subs : Profile.getSubValues();
    try {
        TopoShape shape;
        if(AllowMultiFace.getValue()) {
            if (subs.empty())
                shape = Part::Feature::getTopoShape(obj);
            else {
                std::vector<TopoShape> shapes;
                for (auto &sub : subs) {
                    auto subshape = Part::Feature::getTopoShape(
                            obj, sub.c_str(), /*needSubElement*/true);
                    if (subshape.isNull()) {
                        if (silent)
                            return TopoShape();
                        FC_THROWM(Base::CADKernelError, "Sub shape not found: " <<
                                obj->getFullName() << "." << sub);
                    }
                    shapes.push_back(subshape);
                }
                shape.makECompound(shapes);
            }
        } else {
            std::string sub;
            if(!obj->getTypeId().isDerivedFrom(Part::Part2DObject::getClassTypeId())) {
                if(!subs.empty())
                    sub = subs[0];
            }
            shape = Part::Feature::getTopoShape(obj,sub.c_str(),!sub.empty());
        }
        if(shape.isNull()) {
            if (silent)
                return shape;
            THROWM(Base::CADKernelError, "Linked shape object is empty")
        }
        TopoShape openshape;
        if(!shape.hasSubShape(TopAbs_FACE)) {
            try {
                if(!shape.hasSubShape(TopAbs_WIRE))
                    shape = shape.makEWires();
                if(shape.hasSubShape(TopAbs_WIRE)) {
                    shape.Hasher = getDocument()->getStringHasher();
                    if (allowOpen) {
                        std::vector<TopoShape> openwires;
                        std::vector<TopoShape> wires;
                        for (auto &wire : shape.getSubTopoShapes(TopAbs_WIRE)) {
                            if (!wire.isClosed())
                                openwires.push_back(wire);
                            else
                                wires.push_back(wire);
                        }
                        if (openwires.size()) {
                            openshape.makECompound(openwires, nullptr, false);
                            if (wires.empty())
                                shape = TopoShape();
                            else
                                shape.makECompound(wires, nullptr, false);
                        }
                    }
                    if (!shape.isNull()) {
                        if (AllowMultiFace.getValue())
                            shape = shape.makEFace(); // default to use FaceMakerBullseye
                        else
                            shape = shape.makEFace(0,"Part::FaceMakerCheese");
                    }
                }
            } catch (const Base::Exception &) {
                if (silent)
                    return TopoShape();
                if (isOpenProfile(shape, AllowMultiFace.getValue()))
                    THROWM(Base::CADKernelError,
                           QT_TRANSLATE_NOOP("Exception", "The profile is not closed."))
                throw;
            } catch (const Standard_Failure &) {
                if (silent)
                    return TopoShape();
                if (isOpenProfile(shape, AllowMultiFace.getValue()))
                    THROWM(Base::CADKernelError,
                           QT_TRANSLATE_NOOP("Exception", "The profile is not closed."))
                throw;
            }
        }
        int count = shape.countSubShapes(TopAbs_FACE);
        if(!count && !allowOpen) {
            if(silent)
                return TopoShape();
            THROWM(Base::CADKernelError, "Cannot make face from profile")
        }

        if (doFit && (std::abs(Fit.getValue()) > Precision::Confusion()
                      || std::abs(InnerFit.getValue()) > Precision::Confusion())) {

            // As a sketch's face: a positive Fit grows the profile, a
            // positive InnerFit its holes, told by the geometry. The offset
            // runs by the outer wire's turn, which a boolean may hand back
            // either way for the very same face -- a recompute that moved a
            // base by 1e-6 gave Hole007's Face56 in scanner.FCStd back the
            // other way, and Pocket040's Fit of -0.5 shrank the profile it
            // had grown (docs/HandsOnQueue.md entries 160, 197). An older
            // feature runs as its file made it (_FitFlip), and one whose
            // side its file could not tell fails until Fit is set again.
            if (_FitRule.getValue() < 0) {
                if (silent)
                    return TopoShape();
                THROWM(Base::RuntimeError,
                       QT_TRANSLATE_NOOP("Exception",
                                         "Which way this feature's Fit runs cannot be told "
                                         "from its file. Change Fit to have it run as now: "
                                         "a positive Fit expands the profile, a negative "
                                         "one shrinks it."))
            }
            if (!shape.isNull()) {
                const auto join = static_cast<Part::TopoShape::JoinType>(FitJoin.getValue());
                const auto innerJoin =
                    static_cast<Part::TopoShape::JoinType>(InnerFitJoin.getValue());
                const bool holes = std::abs(InnerFit.getValue()) > Precision::Confusion();
                const bool alone = holes && _InnerFitRule.getValue() > 0;
                TopoShape fitted = shape;
                if (!alone || std::abs(Fit.getValue()) > Precision::Confusion())
                    fitted = fitProfile(shape, _FitRule.getValue(), _FitFlip.getValue(),
                                        Fit.getValue(), alone ? 0.0 : InnerFit.getValue(),
                                        join, innerJoin);
                else
                    fitted = shape.makERefine();
                if (alone) {
                    int closed = 0, count = 0;
                    fitted = fitHoles(fitted,
                                      _FitFlip.getValue() ? -InnerFit.getValue()
                                                          : InnerFit.getValue(),
                                      innerJoin, closed, count);
                    // not for each who asks for the profile between recomputes
                    if (closed && !silent && isRecomputing())
                        FC_WARN(getFullName() << ": its Inner tolerance of " << InnerFit.getValue()
                                << " mm closes " << closed << " of the " << count
                                << " holes of its profile");
                }
                else if (holes && !silent && holesRunApart(shape, fitted, InnerFit.getValue()))
                    FC_WARN(getFullName() << ": some of its profile's holes grew and others "
                            "shrank by its Inner tolerance, as its file has them; set the "
                            "Inner tolerance again, the same number too, to have all go the same way");
                shape = fitted;
            }
            // the open wires (a revolution's profile) from rule 3 on; an
            // older feature never had them fitted, its file showing them
            // as drawn (entry 198)
            if (!openshape.isNull() && _FitRule.getValue() >= 3
                && std::abs(Fit.getValue()) > Precision::Confusion()) {
                try {
                    openshape = fitOpenWires(
                        openshape, Fit.getValue(),
                        static_cast<Part::TopoShape::JoinType>(FitJoin.getValue()));
                }
                catch (const Base::Exception &) {
                    if (silent)
                        return TopoShape();
                    throw;
                }
            }
        }

        if (!openshape.isNull()) {
            if (shape.isNull())
                shape = openshape;
            else
                shape.makECompound({shape, openshape});
        }
        if(count>1) {
            if(AllowMultiFace.getValue()
                    || allowMultiSolid()
                    || obj->isDerivedFrom(Part::Part2DObject::getClassTypeId()))
                return shape;
            FC_WARN("Found more than one face from profile");
        }
        if (!openshape.isNull())
            return shape;
        if (count)
            return shape.getSubTopoShape(TopAbs_FACE,1);
        return shape;
    }catch (Standard_Failure &) {
        if(silent)
            return TopoShape();
        throw;
    }
}

TopoDS_Shape ProfileBased::getVerifiedFaceOld(bool silent) const {

    App::DocumentObject* result = Profile.getValue();
    const char* err = nullptr;
    std::string _err;

    if (!result) {
        err = "No profile linked";
    }
    else if (AllowMultiFace.getValue()) {
        try {
            auto shape = getProfileShape();
            if (shape.isNull())
                err = "Linked shape object is empty";
            else {
                auto faces = shape.getSubTopoShapes(TopAbs_FACE);
                if (faces.empty()) {
                    if (!shape.hasSubShape(TopAbs_WIRE))
                        shape = shape.makEWires();
                    if (shape.hasSubShape(TopAbs_WIRE))
                        shape = shape.makEFace(nullptr, "Part::FaceMakerBullseye");
                    else
                        err = "Cannot make face from profile";
                }
                else if (faces.size() == 1)
                    shape = faces.front();
                else
                    shape = TopoShape().makECompound(faces);
            }
            if (!err)
                return shape.getShape();
        }
        catch (Standard_Failure& e) {
            _err = e.GetMessageString();
            err = _err.c_str();
        }
    }
    else {
        if (result->isDerivedFrom<Part::Part2DObject>()) {

            auto wires = getProfileWiresOld();
            return Part::FaceMakerCheese::makeFace(wires);
        }
        else if (result->isDerivedFrom<Part::Feature>()) {
            if (Profile.getSubValues().empty())
                err = "Linked object has no subshape specified";
            else {

                const Part::TopoShape& shape = Profile.getValue<Part::Feature*>()->Shape.getShape();
                TopoDS_Shape sub = shape.getSubShape(Profile.getSubValues()[0].c_str());
                if (sub.ShapeType() == TopAbs_FACE)
                    return TopoDS::Face(sub);
                else if (sub.ShapeType() == TopAbs_WIRE) {

                    auto wire = TopoDS::Wire(sub);
                    if (!wire.Closed())
                        err = "Linked wire is not closed";
                    else {
                        BRepBuilderAPI_MakeFace mk(wire);
                        mk.Build();
                        return TopoDS::Face(mk.Shape());
                    }
                }
                else
                    err = "Linked Subshape cannot be used";
            }
        }
        else
            err = "Linked object is neither Sketch, Part2DObject or Part::Feature";
    }

    if (!silent && err) {
        THROWM(Base::RuntimeError, err)
    }

    return TopoDS_Face();
}


TopoShape ProfileBased::getProfileShape() const {
    TopoShape shape;
    const auto &subs = Profile.getSubValues();
    auto profile = Profile.getValue();
    // An empty subname is the whole object, as the commands write it:
    // asked for as a sub-element it came back as the object's first edge
    if (subs.empty() || (subs.size() == 1 && subs.front().empty()))
        shape = Part::Feature::getTopoShape(profile);
    else {
        std::vector<TopoShape> shapes;
        for(auto &sub : subs)
            shapes.push_back(Part::Feature::getTopoShape(
                        profile, sub.c_str(), /* needSubElement */true));
        shape = TopoShape(shape.Tag).makECompound(shapes);
    }
    if(shape.isNull())
        THROWM(Part::NullShapeException, "Linked shape object is empty");
    return shape;
}

std::vector<TopoDS_Wire> ProfileBased::getProfileWiresOld() const {
    std::vector<TopoDS_Wire> result;

    if (!Profile.getValue() || !Profile.getValue()->isDerivedFrom(Part::Feature::getClassTypeId()))
        THROWM(Base::TypeError, "No valid profile linked")

    TopoDS_Shape shape;
    if (Profile.getValue()->isDerivedFrom(Part::Part2DObject::getClassTypeId()))
        shape = Profile.getValue<Part::Part2DObject*>()->Shape.getValue();
    else {
        if (Profile.getSubValues().empty())
            THROWM(Base::ValueError, "No valid subelement linked in Part::Feature")

        shape = Profile.getValue<Part::Feature*>()->Shape.getShape().getSubShape(Profile.getSubValues().front().c_str());
    }

    if (shape.IsNull())
        THROWM(Base::ValueError, "Linked shape object is empty")

    // this is a workaround for an obscure OCC bug which leads to empty tessellations
    // for some faces. Making an explicit copy of the linked shape seems to fix it.
    // The error mostly happens when re-computing the shape but sometimes also for the
    // first time
    BRepBuilderAPI_Copy copy(shape);
    shape = copy.Shape();
    if (shape.IsNull())
        THROWM(Base::ValueError, "Linked shape object is empty")

    TopExp_Explorer ex;
    for (ex.Init(shape, TopAbs_WIRE); ex.More(); ex.Next()) {
        result.push_back(TopoDS::Wire(ex.Current()));
    }
    if (result.empty()) // there can be several wires
        THROWM(Base::ValueError, "Linked shape object is not a wire")

    return result;
}

std::vector<TopoShape> ProfileBased::getProfileWires() const {
    // shape copy is a workaround for an obscure OCC bug which leads to empty
    // tessellations for some faces. Making an explicit copy of the linked
    // shape seems to fix it.  The error mostly happens when re-computing the
    // shape but sometimes also for the first time
    auto shape = getProfileShape().makECopy();

    if(shape.hasSubShape(TopAbs_WIRE))
        return shape.getSubTopoShapes(TopAbs_WIRE);

    auto wires = shape.makEWires().getSubTopoShapes(TopAbs_WIRE);
    if(wires.empty())
        THROWM(Part::NullShapeException, "Linked shape object is not a wire");
    return wires;
}

TopoShape ProfileBased::getSupportFace() const {
    TopoShape shape;
    const Part::Part2DObject* sketch = getVerifiedSketch(true);
    if (!sketch)
        shape = getVerifiedFace();
    else if (sketch->MapMode.getValue() == Attacher::mmFlatFace  &&  sketch->Support.getValue()) {
        const auto &Support = sketch->Support;
        App::DocumentObject* ref = Support.getValue();
        shape = Part::Feature::getTopoShape(
                ref, Support.getSubValues().size() ? Support.getSubValues()[0].c_str() : "", true);
    }
    if (shape.shapeType(true) != TopAbs_FACE) {
        if (shape.hasSubShape(TopAbs_FACE))
            shape = shape.getSubTopoShape(TopAbs_FACE, 1);
        else
            shape = TopoShape();
    }
    if (!shape.isNull()) {
        gp_Pln pln;
        if (!shape.findPlane(pln))
            THROWM(Base::TypeError, "No planar support face")
        return shape;
    }
    if (!sketch)
        THROWM(Base::RuntimeError, "No planar support face")
    return Feature::makeShapeFromPlane(sketch);
}

int ProfileBased::getSketchAxisCount() const
{
    Part::Part2DObject* sketch = static_cast<Part::Part2DObject*>(Profile.getValue());
    if (!sketch)
        return -1; // the link to the sketch is lost
    return sketch->getAxisCount();
}

Part::Feature* ProfileBased::getBaseObject(bool silent) const
{
    // Test the base's class feature.
    Part::Feature* rv = Feature::getBaseObject(/* silent = */ true);
    if (rv) {
        return rv;
    }

    // getVerifiedObject() may throw it's own exception if fail
    Part::Feature* obj = getVerifiedObject(silent);

    if (!obj)
        return nullptr;

    if (!obj->isDerivedFrom(Part::Part2DObject::getClassTypeId()))
        return obj;

    //due to former test we know we have a 2d object
    Part::Part2DObject* sketch = getVerifiedSketch(silent);
    const char* err = nullptr;

    App::DocumentObject* spt = sketch->Support.getValue();
    if (spt) {
        auto body = Body::findBodyOf(spt);
        if ((body && body->BaseFeature.getValue() == spt)
                || spt->isDerivedFrom(PartDesign::Feature::getClassTypeId())) {
            rv = static_cast<Part::Feature*>(spt);
        }
        else {
            err = "No base set, sketch support is not Part::Feature";
            // Use the body base feature if we are the first solid feature in the sibling group
            if (body && body->BaseFeature.getValue()) {
                for (auto obj : body->getSiblings(const_cast<ProfileBased*>(this))) {
                    if (body->isSolidFeature(obj)) {
                        if (obj == this) {
                            rv = Base::freecad_dynamic_cast<Part::Feature>(
                                    body->BaseFeature.getValue());
                            if (rv)
                                err = nullptr;
                        }
                        break;
                    }
                }
            }
        }
    }
    else {
        err = "No base set, no sketch support either";
    }

    if (!silent && err) {
        THROWM(Base::RuntimeError, err)
    }

    return rv;
}

void ProfileBased::onBaseFeatureRerouted(App::DocumentObject* oldBase, App::DocumentObject* newBase)
{
    // A sketch has an attachment of its own and is left alone; only a face
    // of the removed feature used directly is relinked.
    relinkToMatchingSubElements(Profile, oldBase, newBase);
    relinkToMatchingSubElements(UpToFace, oldBase, newBase);
}

void ProfileBased::onBeforeChange(const App::Property* prop)
{
    FeatureAddSub::onBeforeChange(prop);

    if (prop != &Fit && prop != &InnerFit)
        return;
    // Set by somebody, to another value or to the one it has, of which
    // onChanged() is not told: not read from a file, undone, or computed
    const auto doc = getDocument();
    if (!doc || isRestoring() || isRecomputing() || doc->isPerformingTransaction()
        || doc->testStatus(App::Document::Importing)
        || doc->testStatus(App::Document::Recomputing)
        || getExpression(App::ObjectIdentifier(*prop)).expression)
        return;
    if (_FitRule.getValue() < 0) {
        // A Fit whose side its file could not tell: it runs by the rule now
        // (onDocumentRestored(), entry 197)
        _FitRule.setValue(2);
        _FitFlip.setValue(false);
        touch();
    }
    if (prop == &InnerFit && _InnerFitRule.getValue() < 1) {
        // All the holes the same way
        _InnerFitRule.setValue(1);
        touch();
    }
}

void ProfileBased::onChanged(const App::Property* prop)
{
    if (prop == &Profile) {
        // if attached to a sketch then mark it as read-only
        this->Placement.setStatus(App::Property::ReadOnly, Profile.getValue() != nullptr);
    }
    else if ((prop == &Fit || prop == &InnerFit) && _FitRule.getValue() < 0
             && !isRestoring() && getDocument()
             && !getDocument()->isPerformingTransaction()) {
        // The same for one an expression gives another value: it fails until
        // then
        _FitRule.setValue(2);
        _FitFlip.setValue(false);
    }

    FeatureAddSub::onChanged(prop);
}


// A reference that is gone, by the name it had: a recompute takes no guess
// for it, it says which and that it is missing; the guess is the panel's,
// on edit (the user, 2026-12-13). Empty for one that is not missing.
static std::string missingReference(const std::string& sub)
{
    if (!Data::hasMissingElement(sub.c_str()))
        return {};
    auto dot = sub.rfind('.');
    std::string name = dot == std::string::npos ? sub : sub.substr(dot + 1);
    return name.substr(Data::missingPrefix().size());
}

void ProfileBased::getUpToFaceFromLinkSub(TopoShape& upToFace,
                                         const App::PropertyLinkSub& refFace)
{
    App::DocumentObject* ref = refFace.getValue();

    if (!ref)
        THROWM(Base::ValueError, "SketchBased: No face selected")

    if (ref->isDerivedFrom<App::Plane>()) {
        upToFace = makeShapeFromPlane(ref);
        return;
    }

    const auto &subs = refFace.getSubValues();
    upToFace = Part::Feature::getTopoShape(ref, subs.size()?subs[0].c_str():nullptr,true);
    if (!upToFace.hasSubShape(TopAbs_FACE)) {
        const std::string missing = subs.size() ? missingReference(subs[0]) : std::string();
        if (!missing.empty())
            FC_THROWM(Base::ValueError, "SketchBased: Up to face: missing reference " << missing);
        THROWM(Base::ValueError, "SketchBased: Up to face: Failed to extract face")
    }
}

double ProfileBased::getStartReferenceOffset(const TopoShape& profileShape,
                                             const App::PropertyLinkSub& reference,
                                             const gp_Dir& direction,
                                             double offset,
                                             const TopLoc_Location& invObjLoc) const
{
    // Upstream starts at the profile until a reference is picked
    if (!reference.getValue())
        return 0.0;

    TopoShape referenceShape = getStartReferenceShape(reference, invObjLoc);

    Base::Vector3d center;
    gp_Pln plane;
    if (referenceShape.findPlane(plane) && profileShape.getCenterOfGravity(center)) {
        const gp_Dir normal = plane.Axis().Direction();
        const double denominator = gp_Vec(direction).Dot(gp_Vec(normal));
        if (std::fabs(denominator) > Precision::Confusion()) {
            const gp_Vec toPlane(gp_Pnt(center.x, center.y, center.z), plane.Location());
            return toPlane.Dot(gp_Vec(normal)) / denominator + offset;
        }
    }

    auto faces = Part::findAllFacesCutBy(referenceShape, profileShape, direction);
    double sign = 1.0;
    if (faces.empty()) {
        faces = Part::findAllFacesCutBy(referenceShape, profileShape, direction.Reversed());
        sign = -1.0;
    }
    if (faces.empty())
        THROWM(Base::ValueError, "SketchBased: Start reference does not intersect the profile direction")

    double distsq = faces.front().distsq;
    for (const auto& face : faces)
        distsq = std::min(distsq, face.distsq);
    return sign * std::sqrt(distsq) + offset;
}

TopoShape ProfileBased::getStartReferenceShape(const App::PropertyLinkSub& reference,
                                               const TopLoc_Location& invObjLoc)
{
    // A datum plane or a sketch is its placement's plane; a sketch's own
    // shape has no face to take
    App::DocumentObject* ref = reference.getValue();
    TopoShape referenceShape;
    if (ref && (ref->isDerivedFrom<App::Plane>() || ref->isDerivedFrom<Part::Part2DObject>()))
        referenceShape = makeShapeFromPlane(ref);
    else
        getUpToFaceFromLinkSub(referenceShape, reference);
    referenceShape.move(invObjLoc);
    return referenceShape;
}

TopoShape ProfileBased::moveProfileToStart(const TopoShape& profileShape,
                                           const gp_Dir& direction,
                                           double offset)
{
    if (std::fabs(offset) < Precision::Confusion())
        return profileShape;
    gp_Trsf transform;
    transform.SetTranslation(gp_Vec(direction) * offset);
    return profileShape.moved(TopLoc_Location(transform));
}

int ProfileBased::getUpToShapeFromLinkSubList(TopoShape& upToShape,
                                              const App::PropertyLinkSubList& refShape)
{
    std::vector<TopoShape> faces;
    for (const auto &subSet : refShape.getSubListValues()) {
        auto ref = subSet.first;
        if (ref->isDerivedFrom<App::Plane>()) {
            faces.push_back(makeShapeFromPlane(ref));
            continue;
        }
        if (!ref->isDerivedFrom<Part::Feature>())
            THROWM(Base::TypeError, "SketchBased: Must be face of a feature")
        const auto &subs = subSet.second;
        if (subs.empty() || subs[0].empty()) {
            for (auto &face : Part::Feature::getTopoShape(ref, nullptr, true).getSubTopoShapes(TopAbs_FACE))
                faces.push_back(face);
            continue;
        }
        for (const auto &sub : subs) {
            auto face = Part::Feature::getTopoShape(ref, sub.c_str(), true);
            if (!face.hasSubShape(TopAbs_FACE)) {
                const std::string missing = missingReference(sub);
                if (!missing.empty())
                    FC_THROWM(Base::ValueError,
                              "SketchBased: Up to shape: missing reference " << missing);
                THROWM(Base::ValueError, "SketchBased: Up to shape: Failed to extract face")
            }
            for (auto &f : face.getSubTopoShapes(TopAbs_FACE))
                faces.push_back(f);
        }
    }
    if (faces.empty())
        THROWM(Base::ValueError, "SketchBased: No face selected")
    upToShape = faces.size() == 1 ? faces.front() : TopoShape().makECompound(faces);
    return static_cast<int>(faces.size());
}

void ProfileBased::getUpToFace(TopoShape& upToFace,
                              const TopoShape& support,
                              const TopoShape& sketchshape,
                              const std::string& method,
                              gp_Dir& dir)
{

    if ((method == "UpToLast") || (method == "UpToFirst")) {
        std::vector<Part::cutFaces> cfaces = Part::findAllFacesCutBy(support, sketchshape, dir);
        if (cfaces.empty())
            THROWM(Base::ValueError, "SketchBased: No faces found in this direction")

        // Find nearest/furthest face
        std::vector<Part::cutFaces>::const_iterator it, it_near, it_far;
        it_near = it_far = cfaces.begin();
        for (it = cfaces.begin(); it != cfaces.end(); it++)
            if (it->distsq > it_far->distsq)
                it_far = it;
            else if (it->distsq < it_near->distsq)
                it_near = it;
        upToFace = (method == "UpToLast" ? it_far->face : it_near->face);
    } else if (Part::findAllFacesCutBy(upToFace, sketchshape, dir).empty())
        dir = -dir;

    if (upToFace.shapeType(true) != TopAbs_FACE) {
        if (!upToFace.hasSubShape(TopAbs_FACE))
            THROWM(Base::ValueError, "SketchBased: Up to face: No face found")
        upToFace = upToFace.getSubTopoShape(TopAbs_FACE, 1);
    }

    TopoDS_Face face = TopoDS::Face(upToFace.getShape());

    // Check that the upToFace does not intersect the sketch face and is not
    // parallel to the extrusion direction -- the direction, not the sketch
    // normal: a custom direction may reach a face the sketch is normal to
    BRepAdaptor_Surface adapt(face);

    if (adapt.GetType() == GeomAbs_Plane) {
        if (dir.IsNormal(adapt.Plane().Axis().Direction(), Precision::Confusion()))
            THROWM(Base::ValueError, "SketchBased: Up to face: Must not be parallel to extrusion direction!")
    }

    // We must measure from sketchshape, not supportface, here
    BRepExtrema_DistShapeShape distSS(sketchshape.getShape(), face);
    if (distSS.Value() < Precision::Confusion())
        THROWM(Base::ValueError, "SketchBased: Up to face: Must not intersect sketch!")
}

void ProfileBased::getUpToFace(TopoShape& upToFace,
                               const TopoShape& support,
                               const TopoShape& sketchshape,
                               const std::string& method,
                               const gp_Ax1& axis)
{
    if (method == "UpToLast" || method == "UpToFirst") {
        std::vector<Part::cutFaces> cfaces = Part::findAllFacesCutBy(support, sketchshape, axis);
        if (cfaces.empty())
            THROWM(Base::ValueError, "SketchBased: No faces found in this direction")

        // Find nearest/furthest face along the turn
        auto byArc = [](const Part::cutFaces& a, const Part::cutFaces& b) {
            return a.distsq < b.distsq;
        };
        upToFace = method == "UpToLast" ? std::max_element(cfaces.begin(), cfaces.end(), byArc)->face
                                        : std::min_element(cfaces.begin(), cfaces.end(), byArc)->face;
    }

    if (upToFace.shapeType(true) != TopAbs_FACE) {
        if (!upToFace.hasSubShape(TopAbs_FACE))
            THROWM(Base::ValueError, "SketchBased: Up to face: No face found")
        upToFace = upToFace.getSubTopoShape(TopAbs_FACE, 1);
    }

    // A plane the axis is normal to is never met by the turn
    BRepAdaptor_Surface adapt(TopoDS::Face(upToFace.getShape()));
    if (adapt.GetType() == GeomAbs_Plane
            && axis.Direction().IsParallel(adapt.Plane().Axis().Direction(), Precision::Confusion()))
        THROWM(Base::ValueError, "SketchBased: Up to face: Must not be normal to rotation axis!")
}

TopoShape ProfileBased::xorSides(const std::vector<TopoShape>& sides,
                                 App::StringHasherRef hasher,
                                 const char* op)
{
    if (sides.size() == 1)
        return sides.front();
    TopoShape common(0, hasher);
    try {
        common.makEBoolean(Part::OpCodes::Common, sides);
    } catch (Base::Exception &) {
        common = TopoShape();
    } catch (Standard_Failure &) {
        common = TopoShape();
    }
    TopoShape result(0, hasher);
    if (common.isNull() || !common.hasSubShape(TopAbs_SOLID)) {
        result.makEBoolean(Part::OpCodes::Fuse, sides, op);
        return result;
    }
    TopoShape fused(0, hasher);
    fused.makEBoolean(Part::OpCodes::Fuse, sides);
    result.makEBoolean(Part::OpCodes::Cut, {fused, common}, op);
    return result;
}

void ProfileBased::addOffsetToFace(TopoShape& upToFace, const gp_Dir& dir, double offset)
{
    // Move the face in the extrusion direction
    // TODO: For non-planar faces, we could consider offsetting the surface
    if (fabs(offset) > Precision::Confusion()) {
        gp_Trsf mov;
        mov.SetTranslation(offset * gp_Vec(dir));
        TopLoc_Location loc(mov);
        upToFace.move(loc);
    }
}

double ProfileBased::getThroughAllLength() const
{
    // A hole's profile need not make a face -- a sketch's points, say --
    // and only its extent matters here, so the profile as it is will do
    auto profileshape = getVerifiedFace(/*silent*/ true);
    if (profileshape.isNull())
        profileshape = getProfileShape();
    auto base = getBaseShape();
    // From the geometry: a shown base's mesh would make the length, and the
    // depth a hole writes from it, the GUI's own
    Bnd_Box box;
    BRepBndLib::Add(base.getShape(), box, false);
    BRepBndLib::Add(profileshape.getShape(), box, false);
    box.SetGap(0.0);
    // The diagonal of the bounding box, plus 1%  extra to eliminate risk of
    // co-planar issues, gives a length that is guaranteed to go through all.
    // The result is multiplied by 2 for the guarantee to work also for the midplane option.
    return 2.02 * sqrt(box.SquareExtent());
}

bool ProfileBased::checkWireInsideFace(const TopoDS_Wire& wire, const TopoDS_Face& face,
                                       const gp_Dir& dir) {
    // Project wire onto the face (face, not surface! So limits of face apply)
    // FIXME: The results of BRepProj_Projection do not seem to be very stable. Sometimes they return no result
    // even in the simplest projection case.
    // FIXME: Checking for Closed() is wrong because this has nothing to do with the wire itself being closed
    // But ShapeAnalysis_Wire::CheckClosed() doesn't give correct results either.
    BRepProj_Projection proj(wire, face, dir);
    return (proj.More() && proj.Current().Closed());
}

bool ProfileBased::checkLineCrossesFace(const gp_Lin& line, const TopoDS_Face& face)
{
#if 1
    BRepBuilderAPI_MakeEdge mkEdge(line);
    TopoDS_Wire wire = ShapeAnalysis::OuterWire(face);
    BRepExtrema_DistShapeShape distss(wire, mkEdge.Shape(), Precision::Confusion());
    if (distss.IsDone()) {
        if (distss.Value() > Precision::Confusion())
            return false;
        // build up map vertex->edge
        TopTools_IndexedDataMapOfShapeListOfShape vertex2Edge;
        TopExp::MapShapesAndAncestors(wire, TopAbs_VERTEX, TopAbs_EDGE, vertex2Edge);

        for (Standard_Integer i = 1; i <= distss.NbSolution(); i++) {
            if (distss.PointOnShape1(i).Distance(distss.PointOnShape2(i)) > Precision::Confusion())
                continue;
            BRepExtrema_SupportType type = distss.SupportTypeShape1(i);
            if (type == BRepExtrema_IsOnEdge) {
                TopoDS_Edge edge = TopoDS::Edge(distss.SupportOnShape1(i));
                BRepAdaptor_Curve adapt(edge);
                // create a plane (pnt,dir) that goes through the intersection point and is built of
                // the vectors of the sketch normal and the rotation axis
                gp_Dir normal = BRepAdaptor_Surface(face).Plane().Axis().Direction();
                gp_Dir dir = line.Direction().Crossed(normal);
                gp_Pnt pnt = distss.PointOnShape1(i);

                Standard_Real t;
                distss.ParOnEdgeS1(i, t);
                gp_Pnt p_eps1 = adapt.Value(std::max<double>(adapt.FirstParameter(), t - 10 * Precision::Confusion()));
                gp_Pnt p_eps2 = adapt.Value(std::min<double>(adapt.LastParameter(), t + 10 * Precision::Confusion()));

                // now check if we get a change in the sign of the distances
                Standard_Real dist_p_eps1_pnt = gp_Vec(p_eps1, pnt).Dot(gp_Vec(dir));
                Standard_Real dist_p_eps2_pnt = gp_Vec(p_eps2, pnt).Dot(gp_Vec(dir));
                // distance to the plane must be noticeable
                if (fabs(dist_p_eps1_pnt) > 5 * Precision::Confusion() &&
                    fabs(dist_p_eps2_pnt) > 5 * Precision::Confusion()) {
                    if (dist_p_eps1_pnt * dist_p_eps2_pnt < 0)
                        return true;
                }
            }
            else if (type == BRepExtrema_IsVertex) {
                // for a vertex check the two adjacent edges if there is a change of sign
                TopoDS_Vertex vertex = TopoDS::Vertex(distss.SupportOnShape1(i));
                const TopTools_ListOfShape& edges = vertex2Edge.FindFromKey(vertex);
                if (edges.Extent() == 2) {
                    // create a plane (pnt,dir) that goes through the intersection point and is built of
                    // the vectors of the sketch normal and the rotation axis
                    BRepAdaptor_Surface adapt(face);
                    gp_Dir normal = adapt.Plane().Axis().Direction();
                    gp_Dir dir = line.Direction().Crossed(normal);
                    gp_Pnt pnt = distss.PointOnShape1(i);

                    // from the first edge get a point next to the intersection point
                    const TopoDS_Edge& edge1 = TopoDS::Edge(edges.First());
                    BRepAdaptor_Curve adapt1(edge1);
                    Standard_Real dist1 = adapt1.Value(adapt1.FirstParameter()).SquareDistance(pnt);
                    Standard_Real dist2 = adapt1.Value(adapt1.LastParameter()).SquareDistance(pnt);
                    gp_Pnt p_eps1;
                    if (dist1 < dist2)
                        p_eps1 = adapt1.Value(adapt1.FirstParameter() + 2 * Precision::Confusion());
                    else
                        p_eps1 = adapt1.Value(adapt1.LastParameter() - 2 * Precision::Confusion());

                    // from the second edge get a point next to the intersection point
                    const TopoDS_Edge& edge2 = TopoDS::Edge(edges.Last());
                    BRepAdaptor_Curve adapt2(edge2);
                    Standard_Real dist3 = adapt2.Value(adapt2.FirstParameter()).SquareDistance(pnt);
                    Standard_Real dist4 = adapt2.Value(adapt2.LastParameter()).SquareDistance(pnt);
                    gp_Pnt p_eps2;
                    if (dist3 < dist4)
                        p_eps2 = adapt2.Value(adapt2.FirstParameter() + 2 * Precision::Confusion());
                    else
                        p_eps2 = adapt2.Value(adapt2.LastParameter() - 2 * Precision::Confusion());

                    // now check if we get a change in the sign of the distances
                    Standard_Real dist_p_eps1_pnt = gp_Vec(p_eps1, pnt).Dot(gp_Vec(dir));
                    Standard_Real dist_p_eps2_pnt = gp_Vec(p_eps2, pnt).Dot(gp_Vec(dir));
                    // distance to the plane must be noticeable
                    if (fabs(dist_p_eps1_pnt) > Precision::Confusion() &&
                        fabs(dist_p_eps2_pnt) > Precision::Confusion()) {
                        if (dist_p_eps1_pnt * dist_p_eps2_pnt < 0)
                            return true;
                    }
                }
            }
        }
    }

    return false;
#else
    // This is not as easy as it looks, because a distance of zero might be OK if
    // the axis touches the sketchshape in a linear edge or a vertex
    // Note: This algorithm doesn't catch cases where the sketchshape touches the
    // axis in two or more points
    // Note: And it only works on closed outer wires
    TopoDS_Wire outerWire = ShapeAnalysis::OuterWire(face);
    BRepBuilderAPI_MakeEdge mkEdge(line);
    if (!mkEdge.IsDone())
        THROWM(Base::RuntimeError, "Revolve: Unexpected OCE failure")
    BRepAdaptor_Curve axis(TopoDS::Edge(mkEdge.Shape()));

    TopExp_Explorer ex;
    int intersections = 0;
    std::vector<gp_Pnt> intersectionpoints;

    // Note: We need to look at every edge separately to catch coincident lines
    for (ex.Init(outerWire, TopAbs_EDGE); ex.More(); ex.Next()) {
        BRepAdaptor_Curve edge(TopoDS::Edge(ex.Current()));
        Extrema_ExtCC intersector(axis, edge);

        if (intersector.IsDone()) {
            for (int i = 1; i <= intersector.NbExt(); i++) {

                if (intersector.SquareDistance(i) < Precision::Confusion()) {
                    if (intersector.IsParallel()) {
                        // A line that is coincident with the axis produces three intersections
                        // 1 with the line itself and 2 with the adjacent edges
                        intersections -= 2;
                    }
                    else {
                        Extrema_POnCurv p1, p2;
                        intersector.Points(i, p1, p2);
                        intersectionpoints.push_back(p1.Value());
                        intersections++;
                    }
                }
            }
        }
    }

    // Note: We might check this inside the loop but then we have to rely on TopExp_Explorer
    // returning the wire's edges in adjacent order (because of the coincident line checking)
    if (intersections > 1) {
        // Check that we don't touch the sketchface just in two identical vertices
        if ((intersectionpoints.size() == 2) &&
            (intersectionpoints[0].IsEqual(intersectionpoints[1], Precision::Confusion())))
            return false;
        else
            return true;
    }

    return false;
#endif
}

void ProfileBased::remapSupportShape(const TopoDS_Shape & newShape)
{
#if 1
    (void)newShape;
    // Realthunder: with the new topological naming, I don't think this function
    // is necessary. A missing element will cause an explicitly error, and the
    // user will be force to manually select the element. Various editors, such
    // as dress up editors, can perform element guessing when activated.
#else
    TopTools_IndexedMapOfShape faceMap;
    TopExp::MapShapes(newShape, TopAbs_FACE, faceMap);

    // here we must reset the placement otherwise the geometric matching doesn't work
    Part::TopoShape shape = this->Shape.getValue();
    TopoDS_Shape sh = shape.getShape();
    sh.Location(TopLoc_Location());
    shape.setShape(sh,false);

    std::vector<App::DocumentObject*> refs = this->getInList();
    for (auto ref : refs) {
        std::vector<App::Property*> props;
        ref->getPropertyList(props);
        for (auto prop : props) {
            if (!prop->isDerivedFrom(App::PropertyLinkSub::getClassTypeId()))
                continue;
            App::PropertyLinkSub* link = static_cast<App::PropertyLinkSub*>(prop);
            if (link->getValue() != this)
                continue;
            std::vector<std::string> subValues = link->getSubValues();
            std::vector<std::string> newSubValues;

            for (auto & subValue : subValues) {
                std::string shapetype;
                if (subValue.compare(0, 4, "Face") == 0) {
                    shapetype = "Face";
                }
                else if (subValue.compare(0, 4, "Edge") == 0) {
                    shapetype = "Edge";
                }
                else if (subValue.compare(0, 6, "Vertex") == 0) {
                    shapetype = "Vertex";
                }
                else {
                    newSubValues.push_back(subValue);
                    continue;
                }

                bool success = false;
                TopoDS_Shape element;
                try {
                    element = shape.getSubShape(subValue.c_str());
                }
                catch (Standard_Failure&) {
                    // This shape doesn't even exist, so no chance to do some tests
                    newSubValues.push_back(subValue);
                    continue;
                }
                try {
                    // as very first test check if old face and new face are parallel planes
                    TopoDS_Shape newElement = Part::TopoShape(newShape).getSubShape(subValue.c_str());
                    if (isParallelPlane(element, newElement)) {
                        newSubValues.push_back(subValue);
                        success = true;
                    }
                }
                catch (Standard_Failure&) {
                }
                // try an exact matching
                if (!success) {
                    for (int i = 1; i < faceMap.Extent(); i++) {
                        if (isQuasiEqual(element, faceMap.FindKey(i))) {
                            std::stringstream str;
                            str << shapetype << i;
                            newSubValues.push_back(str.str());
                            success = true;
                            break;
                        }
                    }
                }
                // if an exact matching fails then try to compare only the geometries
                if (!success) {
                    for (int i = 1; i < faceMap.Extent(); i++) {
                        if (isEqualGeometry(element, faceMap.FindKey(i))) {
                            std::stringstream str;
                            str << shapetype << i;
                            newSubValues.push_back(str.str());
                            success = true;
                            break;
                        }
                    }
                }

                // the new shape couldn't be found so keep the old sub-name
                if (!success)
                    newSubValues.push_back(subValue);
            }

            if(newSubValues!=subValues)
                link->setValue(this, newSubValues);
        }
    }
#endif
}

namespace PartDesign {
    struct gp_Pnt_Less
    {
        bool operator()(const gp_Pnt& p1,
            const gp_Pnt& p2) const
        {
            if (fabs(p1.X() - p2.X()) > Precision::Confusion())
                return p1.X() < p2.X();
            if (fabs(p1.Y() - p2.Y()) > Precision::Confusion())
                return p1.Y() < p2.Y();
            if (fabs(p1.Z() - p2.Z()) > Precision::Confusion())
                return p1.Z() < p2.Z();
            return false; // points are considered to be equal
        }
    };
}

bool ProfileBased::isQuasiEqual(const TopoDS_Shape & s1, const TopoDS_Shape & s2) const
{
    if (s1.ShapeType() != s2.ShapeType())
        return false;
    TopTools_IndexedMapOfShape map1, map2;
    TopExp::MapShapes(s1, TopAbs_VERTEX, map1);
    TopExp::MapShapes(s2, TopAbs_VERTEX, map2);
    if (map1.Extent() != map2.Extent())
        return false;

    std::vector<gp_Pnt> p1;
    for (int i = 1; i <= map1.Extent(); i++) {
        const TopoDS_Vertex& v = TopoDS::Vertex(map1.FindKey(i));
        p1.push_back(BRep_Tool::Pnt(v));
    }
    std::vector<gp_Pnt> p2;
    for (int i = 1; i <= map2.Extent(); i++) {
        const TopoDS_Vertex& v = TopoDS::Vertex(map2.FindKey(i));
        p2.push_back(BRep_Tool::Pnt(v));
    }

    std::sort(p1.begin(), p1.end(), gp_Pnt_Less());
    std::sort(p2.begin(), p2.end(), gp_Pnt_Less());

    if (p1.size() != p2.size())
        return false;

    std::vector<gp_Pnt>::iterator it = p1.begin(), jt = p2.begin();
    for (; it != p1.end(); ++it, ++jt) {
        if (!(*it).IsEqual(*jt, Precision::Confusion()))
            return false;
    }

    return true;
}

bool ProfileBased::isEqualGeometry(const TopoDS_Shape & s1, const TopoDS_Shape & s2) const
{
    if (s1.ShapeType() == TopAbs_FACE && s2.ShapeType() == TopAbs_FACE) {
        BRepAdaptor_Surface a1(TopoDS::Face(s1));
        BRepAdaptor_Surface a2(TopoDS::Face(s2));
        if (a1.GetType() == GeomAbs_Plane && a2.GetType() == GeomAbs_Plane) {
            gp_Pln p1 = a1.Plane();
            gp_Pln p2 = a2.Plane();
            if (p1.Distance(p2.Location()) < Precision::Confusion()) {
                const gp_Dir& d1 = p1.Axis().Direction();
                const gp_Dir& d2 = p2.Axis().Direction();
                if (d1.IsParallel(d2, Precision::Confusion()))
                    return true;
            }
        }
    }
    else if (s1.ShapeType() == TopAbs_EDGE && s2.ShapeType() == TopAbs_EDGE) {
        // Do nothing here
    }
    else if (s1.ShapeType() == TopAbs_VERTEX && s2.ShapeType() == TopAbs_VERTEX) {
        gp_Pnt p1 = BRep_Tool::Pnt(TopoDS::Vertex(s1));
        gp_Pnt p2 = BRep_Tool::Pnt(TopoDS::Vertex(s2));
        return p1.Distance(p2) < Precision::Confusion();
    }

    return false;
}

bool ProfileBased::isParallelPlane(const TopoDS_Shape & s1, const TopoDS_Shape & s2) const
{
    if (s1.ShapeType() == TopAbs_FACE && s2.ShapeType() == TopAbs_FACE) {
        BRepAdaptor_Surface a1(TopoDS::Face(s1));
        BRepAdaptor_Surface a2(TopoDS::Face(s2));
        if (a1.GetType() == GeomAbs_Plane && a2.GetType() == GeomAbs_Plane) {
            gp_Pln p1 = a1.Plane();
            gp_Pln p2 = a2.Plane();
            const gp_Dir& d1 = p1.Axis().Direction();
            const gp_Dir& d2 = p2.Axis().Direction();
            if (d1.IsParallel(d2, Precision::Confusion()))
                return true;
        }
    }

    return false;
}

double ProfileBased::getReversedAngle(const Base::Vector3d & b, const Base::Vector3d & v) const
{
    try {
        Part::Feature* obj = getVerifiedObject();
        TopoShape sketchshape = getVerifiedFace();

        // get centre of gravity of the sketch face
        GProp_GProps props;
        BRepGProp::SurfaceProperties(sketchshape.getShape(), props);
        gp_Pnt cog = props.CentreOfMass();
        Base::Vector3d p_cog(cog.X(), cog.Y(), cog.Z());
        // get direction to cog from its projection on the revolve axis
        Base::Vector3d perp_dir = p_cog - p_cog.Perpendicular(b, v);
        // get cross product of projection direction with revolve axis direction
        Base::Vector3d cross = v % perp_dir;
        // get sketch vector pointing away from support material
        Base::Placement SketchPos = obj->Placement.getValue();
        Base::Rotation SketchOrientation = SketchPos.getRotation();
        Base::Vector3d SketchNormal(0, 0, 1);
        SketchOrientation.multVec(SketchNormal, SketchNormal);

        return SketchNormal * cross;
    }
    catch (...) {
        return Reversed.getValue() ? 1 : 0;
    }
}

void ProfileBased::getAxis(const App::DocumentObject * pcReferenceAxis, const std::vector<std::string> &subReferenceAxis,
                           Base::Vector3d& base, Base::Vector3d& dir, ProfileBased::ForbiddenAxis checkAxis) const
{
    auto verifyAxisFunc = [](ProfileBased::ForbiddenAxis checkAxis, const gp_Pln& sketchplane, const gp_Dir& dir) {
        switch (checkAxis) {
        case ForbiddenAxis::NotPerpendicularWithNormal:
            // If perpendicular to the normal then it's parallel to the plane
            if (sketchplane.Axis().Direction().IsNormal(dir, Precision::Angular()))
                THROWM(Base::ValueError, "Axis must not be parallel to the sketch plane")
            break;
        case ForbiddenAxis::NotParallelWithNormal:
            // If parallel with the normal then it's perpendicular to the plane
            if (sketchplane.Axis().Direction().IsParallel(dir, Precision::Angular()))
                THROWM(Base::ValueError, "Axis must not be perpendicular to the sketch plane")
            break;
        default:
            break;
        }
    };

    dir = Base::Vector3d(0, 0, 0); // If unchanged signals that no valid axis was found
    if (!pcReferenceAxis)
        return;

    Base::Placement SketchPlm = getVerifiedObject()->Placement.getValue();
    Base::Vector3d SketchVector = getProfileNormal();
    Base::Vector3d SketchPos = SketchPlm.getPosition();
    gp_Pln sketchplane(gp_Pnt(SketchPos.x, SketchPos.y, SketchPos.z),
                       gp_Dir(SketchVector.x, SketchVector.y, SketchVector.z));

    // A sketch axis reference (H_Axis/V_Axis/N_Axis/AxisN) is resolved against the
    // referenced sketch itself. It need not be the profile -- the profile may have been
    // changed to something else (e.g. a binder) after the axis was picked, and those
    // sub-element names are not shape sub-elements, so they must not fall through to the
    // shape lookup below.
    if (subReferenceAxis.size() && pcReferenceAxis->isDerivedFrom<Part::Part2DObject>()) {
        auto sketch = static_cast<const Part::Part2DObject*>(pcReferenceAxis);
        bool hasValidAxis = false;
        Base::Axis axis;
        if (subReferenceAxis[0] == "V_Axis") {
            hasValidAxis = true;
            axis = sketch->getAxis(Part::Part2DObject::V_Axis);
        }
        else if (subReferenceAxis[0] == "H_Axis") {
            hasValidAxis = true;
            axis = sketch->getAxis(Part::Part2DObject::H_Axis);
        }
        else if (subReferenceAxis[0] == "N_Axis") {
            hasValidAxis = true;
            axis = sketch->getAxis(Part::Part2DObject::N_Axis);
        }
        else if (subReferenceAxis[0].compare(0, 4, "Axis") == 0) {
            int AxId = std::atoi(subReferenceAxis[0].substr(4, 4000).c_str());
            if (AxId >= 0 && AxId < sketch->getAxisCount()) {
                hasValidAxis = true;
                axis = sketch->getAxis(AxId);
            }
        }
        if (hasValidAxis) {
            axis *= sketch->Placement.getValue();
            base = axis.getBase();
            dir = axis.getDirection();
            return;
        } //else - an edge of the sketch was selected as an axis
    }

    // get reference axis
    if (pcReferenceAxis->isDerivedFrom<PartDesign::Line>()) {
        const PartDesign::Line* line = static_cast<const PartDesign::Line*>(pcReferenceAxis);
        base = line->getBasePoint();
        dir = line->getDirection();

        verifyAxisFunc(checkAxis, sketchplane, gp_Dir(dir.x, dir.y, dir.z));
        return;
    }

    if (pcReferenceAxis->isDerivedFrom<App::Line>()) {
        // Through the line's own base point, and turned with the coordinate
        // system holding it (upstream b3a1fd9676): a line of a moved LCS
        const App::Line* line = static_cast<const App::Line*>(pcReferenceAxis);
        base = line->getBasePoint();
        dir = line->getDirection();

        verifyAxisFunc(checkAxis, sketchplane, gp_Dir(dir.x, dir.y, dir.z));
        return;
    }

    const Part::Feature* refFeature = static_cast<const Part::Feature*>(pcReferenceAxis);
    // Into the body's frame from wherever the reference sits (upstream
    // 03cc6671e3): its own placement alone misplaces a reference outside the
    // body's groups, e.g. one beside a body nested in two Parts
    auto refShape = Part::Feature::getTopoShape(refFeature,
            subReferenceAxis.empty() ? "" : subReferenceAxis[0].c_str(), true,
            nullptr, nullptr, true, false);
    Base::Placement transform = App::GeoFeature::getGlobalPlacement(refFeature);
    if (auto body = Body::findBodyOf(this))
        transform = body->globalPlacement().inverse() * transform;
    refShape.transformShape(transform.toMatrix(), false, true);
    gp_Pln pln;
    if (refShape.findPlane(pln)) {
        auto d = pln.Axis().Direction();
        auto b = pln.Location();
        dir = Base::Vector3d(d.X(), d.Y(), d.Z());
        base = Base::Vector3d(b.X(), b.Y(), b.Z());
    }
    else {
        refShape = refShape.getSubTopoShape(TopAbs_EDGE, 1, true);
        if (!refShape.isLinearEdge(&dir, &base))
            THROWM(Base::TypeError, "Axis reference must be a linear or planar edge")
    }
    verifyAxisFunc(checkAxis, sketchplane, gp_Dir(dir.x, dir.y, dir.z));
}

Base::Vector3d ProfileBased::getProfileNormal() const {

    Base::Vector3d SketchVector(0, 0, 1);
    auto obj = getVerifiedObject(true);
    if (!obj)
        return SketchVector;

    // get the Sketch plane
    if (obj->isDerivedFrom(Part::Part2DObject::getClassTypeId())) {
        Base::Placement SketchPos = obj->Placement.getValue();
        Base::Rotation SketchOrientation = SketchPos.getRotation();
        SketchOrientation.multVec(SketchVector,SketchVector);
        return SketchVector;
    }

    // For newer version, do not do fitting, as it may flip the face normal for
    // some reason. An open wire is a valid profile of a revolution; its
    // plane gives the normal all the same (upstream e38fe196d5)
    TopoShape shape = getVerifiedFace(true, _ProfileBasedVersion.getValue() <= 0, true);

    gp_Pln pln;
    if (shape.findPlane(pln)) {
        gp_Dir dir = pln.Axis().Direction();
        return Base::Vector3d(dir.X(), dir.Y(), dir.Z());
    }

    if (shape.hasSubShape(TopAbs_EDGE)) {
        // Find the first planar face that contains the edge, and return the plane normal
        TopoShape objShape = Part::Feature::getTopoShape(obj);
        for (int idx : objShape.findAncestors(shape.getSubShape(TopAbs_EDGE, 1), TopAbs_FACE)) {
            if (objShape.getSubTopoShape(TopAbs_FACE, idx).findPlane(pln)) {
                gp_Dir dir = pln.Axis().Direction();
                return Base::Vector3d(dir.X(), dir.Y(), dir.Z());
            }
        }
    }

    // If no planar face, try to use the normal of the center of the first face.
    if (shape.hasSubShape(TopAbs_FACE)) {
        TopoDS_Face face = TopoDS::Face(shape.getSubShape(TopAbs_FACE, 1));
        BRepAdaptor_Surface adapt(face);
        double u = adapt.FirstUParameter() + (adapt.LastUParameter() - adapt.FirstUParameter())/2.;
        double v = adapt.FirstVParameter() + (adapt.LastVParameter() - adapt.FirstVParameter())/2.;
        BRepLProp_SLProps prop(adapt,u,v,2,Precision::Confusion());
        if(prop.IsNormalDefined()) {
            gp_Pnt pnt; gp_Vec vec;
            // handles the orientation state of the shape
            BRepGProp_Face(face).Normal(u,v,pnt,vec);
            return Base::Vector3d(vec.X(), vec.Y(), vec.Z());
        }
    }

    if (!shape.hasSubShape(TopAbs_EDGE))
        return SketchVector;

    // If the shape is a line, then return an arbitrary direction that is perpendicular to the line
    auto geom = Part::Geometry::fromShape(shape.getSubShape(TopAbs_EDGE, 1), true);
    auto geomLine = Base::freecad_dynamic_cast<Part::GeomLine>(geom.get());
    if (geomLine) {
        Base::Vector3d dir = geomLine->getDir();
        double x = std::fabs(dir.x);
        double y = std::fabs(dir.y);
        double z = std::fabs(dir.z);
        if (x > y && x > z && x > 1e-7) {
            if (y + z < 1e-7)
                return Base::Vector3d(0, 0, 1);
            dir.x = -(dir.z + dir.y)/dir.x;
        } else if (y > x && y > z && y > 1e-7) {
            if (x + z < 1e-7)
                return Base::Vector3d(0, 0, 1);
            dir.y = -(dir.z + dir.x)/dir.y;
        } else if (z > 1e-7) {
            if (x + y < 1e-7)
                return Base::Vector3d(1, 0, 0);
            dir.z = -(dir.x + dir.y)/dir.z;
        } else
            return SketchVector;
        return dir.Normalize();
    }
    return SketchVector;
}

void ProfileBased::handleChangedPropertyName(Base::XMLReader & reader, const char* TypeName, const char* PropName)
{
    //check if we load the old sketch property
    if ((strcmp("Sketch", PropName) == 0) && (strcmp("App::PropertyLink", TypeName) == 0)) {

        std::vector<std::string> vec;
        // read my element
        reader.readElement("Link");
        // get the value of my attribute
        std::string name = reader.getAttribute("value");

        if (!name.empty()) {
            App::Document* document = getDocument();
            DocumentObject* object = document ? document->getObject(name.c_str()) : nullptr;
            Profile.setValue(object, vec);
        }
        else {
            Profile.setValue(nullptr, vec);
        }
    }
    else {
        PartDesign::FeatureAddSub::handleChangedPropertyName(reader, TypeName, PropName);
    }
}

bool ProfileBased::isElementGenerated(const TopoShape &shape, const Data::MappedName &name) const
{
    return isElementTraced(shape, name);
}

