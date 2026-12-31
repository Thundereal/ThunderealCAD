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
#include <list>

#include <BOPTools_AlgoTools3D.hxx>
#include <BRepBndLib.hxx>
#include <BRepBuilderAPI_Copy.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepClass3d_SolidClassifier.hxx>
#include <BRepClass_FaceClassifier.hxx>
#include <BRepExtrema_DistShapeShape.hxx>
#include <BRepGProp.hxx>
#include <BRepMesh_IncrementalMesh.hxx>
#include <BRep_Tool.hxx>
#include <Bnd_Box.hxx>
#include <GProp_GProps.hxx>
#include <IntCurvesFace_ShapeIntersector.hxx>
#include <IntTools_Context.hxx>
#include <Poly_Triangulation.hxx>
#include <Precision.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Face.hxx>
#include <gp_Ax3.hxx>
#include <gp_Trsf.hxx>

#include <Mod/Part/App/Tools.h>

#include "ExtrudeUntil.h"

using namespace PartDesign;
using Part::TopoShape;

namespace {

/// Both in proportion to the size of the profile's face
constexpr double clearOfEdges = 1e-3;
constexpr double besideFace = 1e-4;
/// The least sine of the angle between a line and a face it meets
constexpr double notGrazing = 0.05;
/// Lines for the whole profile, and at most for one face of it
constexpr std::size_t linesInAll = 128;
constexpr std::size_t linesPerFace = 64;

struct Triangle {
    gp_XYZ a, b, c;
    double area() const { return (b - a).Crossed(c - a).Modulus() / 2; }
};

double sizeOf(const TopoDS_Shape &shape)
{
    Bnd_Box box;
    BRepBndLib::Add(shape, box, Standard_False);
    return box.IsVoid() ? 0.0 : std::sqrt(box.SquareExtent());
}

double distanceToEdges(const gp_Pnt &point, const TopoShape &face)
{
    TopoShape edges;
    edges.makECompound(face.getSubTopoShapes(TopAbs_EDGE), nullptr, true);
    BRepExtrema_DistShapeShape dist(BRepBuilderAPI_MakeVertex(point).Vertex(), edges.getShape());
    return dist.IsDone() ? dist.Value() : 0.0;
}

/// How many lines each face of the profile gets: one, and the more the larger
/// it is. Of more faces than lines every n-th gets one.
std::vector<std::size_t> shareLines(const std::vector<TopoDS_Shape> &faces)
{
    std::vector<std::size_t> shares(faces.size(), 0);
    if (faces.size() >= linesInAll) {
        for (std::size_t i = 0; i < linesInAll; ++i)
            shares[i * faces.size() / linesInAll] = 1;
        return shares;
    }
    std::vector<double> areas;
    double sum = 0;
    for (const auto &face : faces) {
        GProp_GProps props;
        BRepGProp::SurfaceProperties(face, props);
        areas.push_back(std::fabs(props.Mass()));
        sum += areas.back();
    }
    const double rest = static_cast<double>(linesInAll - faces.size());
    for (std::size_t i = 0; i < faces.size(); ++i) {
        const double more = sum > 0 ? rest * areas[i] / sum : 0;
        shares[i] = std::min(linesPerFace, 1 + static_cast<std::size_t>(more));
    }
    return shares;
}

/// Beyond the faces, wherever the profile is; null for a face without limits
gp_Vec lengthBeyond(const TopoShape &profile, const TopoShape &faces, const gp_Dir &dir)
{
    Bnd_Box box;
    BRepBndLib::Add(profile.getShape(), box, Standard_False);
    BRepBndLib::Add(faces.getShape(), box, Standard_False);
    if (box.IsVoid() || box.IsOpen())
        return gp_Vec();
    return gp_Vec(dir) * (2 * std::sqrt(box.SquareExtent()) + 1);
}

/// Points spread over a face, away from its edges
std::vector<gp_Pnt> pointsWithin(const TopoDS_Shape &shape, double clear, std::size_t count)
{
    std::vector<gp_Pnt> points;
    // a copy without the mesh, which is the view's
    const TopoDS_Face face =
        TopoDS::Face(BRepBuilderAPI_Copy(shape, Standard_True, Standard_False).Shape());
    BRepMesh_IncrementalMesh mesh(face, std::max(clear * 20, Precision::Confusion()), Standard_False, 0.5);
    TopLoc_Location loc;
    Handle(Poly_Triangulation) mesh1 = BRep_Tool::Triangulation(face, loc);
    if (mesh1.IsNull())
        return points;

    std::vector<Triangle> triangles;
    auto smaller = [](const Triangle &l, const Triangle &r) { return l.area() < r.area(); };
    for (int i = 1; i <= mesh1->NbTriangles(); ++i) {
        int a, b, c;
        mesh1->Triangle(i).Get(a, b, c);
        triangles.push_back({mesh1->Node(a).Transformed(loc).XYZ(),
                             mesh1->Node(b).Transformed(loc).XYZ(),
                             mesh1->Node(c).Transformed(loc).XYZ()});
    }
    if (triangles.empty())
        return points;
    const TopoShape whole(face);
    auto add = [&](const gp_XYZ &xyz) {
        const gp_Pnt point(xyz);
        if (BRepClass_FaceClassifier(face, point, Precision::Confusion()).State() == TopAbs_IN
                && distanceToEdges(point, whole) > clear)
            points.push_back(point);
    };
    // In the corners first, for half of them: what reaches past a face that is
    // too narrow is there
    std::sort(triangles.begin(), triangles.end(),
              [](const Triangle &l, const Triangle &r) { return l.area() > r.area(); });
    for (const Triangle &t : triangles) {
        if (points.size() + 3 > count / 2)
            break;
        const gp_XYZ middle = (t.a + t.b + t.c) / 3;
        for (const gp_XYZ &corner : {t.a, t.b, t.c})
            add(corner * 0.9 + middle * 0.1);
    }
    // Then the largest first, each in four until there are enough
    std::make_heap(triangles.begin(), triangles.end(), smaller);
    while (triangles.size() < std::max<std::size_t>(count, 4)) {
        std::pop_heap(triangles.begin(), triangles.end(), smaller);
        const Triangle t = triangles.back();
        triangles.pop_back();
        const gp_XYZ ab = (t.a + t.b) / 2, bc = (t.b + t.c) / 2, ca = (t.c + t.a) / 2;
        for (const Triangle &part : {Triangle {t.a, ab, ca}, Triangle {ab, t.b, bc},
                                     Triangle {ca, bc, t.c}, Triangle {ab, bc, ca}}) {
            triangles.push_back(part);
            std::push_heap(triangles.begin(), triangles.end(), smaller);
        }
    }
    std::sort_heap(triangles.begin(), triangles.end(), smaller);
    for (auto it = triangles.rbegin(); it != triangles.rend() && points.size() < count; ++it)
        add((it->a + it->b + it->c) / 3.0);
    return points;
}

/// Tells of many points whether they lie in a shape's solids
class Solids
{
public:
    explicit Solids(const TopoShape &shape)
    {
        for (const auto &solid : shape.getSubShapes(TopAbs_SOLID)) {
            solids.emplace_back();
            BRepBndLib::Add(solid, solids.back().box, Standard_False);
            solids.back().classifier.Load(solid);
        }
    }

    /// IN one of them, OUT of all, or ON where it lies in the skin of one
    TopAbs_State state(const gp_Pnt &point)
    {
        TopAbs_State res = TopAbs_OUT;
        for (auto &solid : solids) {
            if (solid.box.IsOut(point))
                continue;
            auto &classifier = solid.classifier;
            classifier.Perform(point, Precision::Confusion());
            if (classifier.State() == TopAbs_IN)
                return TopAbs_IN;
            if (classifier.State() != TopAbs_OUT)
                res = TopAbs_ON;
        }
        return res;
    }

private:
    struct Solid {
        Bnd_Box box;
        BRepClass3d_SolidClassifier classifier;
    };
    std::list<Solid> solids;
};

/// One line may be mistaken, unless it is the only one
bool isEnough(std::size_t wrong, std::size_t lines)
{
    return wrong >= 2 || (wrong == 1 && lines == 1);
}

/// A face of a piece of the long extrusion: on the profile, at the far end, or
/// neither
enum class Place { Start, FarEnd, Between };

Place placeOf(const TopoDS_Shape &face, const TopoShape &profile, const gp_Vec &length)
{
    gp_Pnt point;
    gp_Pnt2d uv;
    if (BOPTools_AlgoTools3D::PointInFace(TopoDS::Face(face), point, uv, new IntTools_Context) != 0)
        return Place::Between;
    auto isOnProfile = [&](const gp_Pnt &p) {
        BRepExtrema_DistShapeShape dist(BRepBuilderAPI_MakeVertex(p).Vertex(), profile.getShape());
        return dist.IsDone() && dist.Value() < 10 * Precision::Confusion();
    };
    if (isOnProfile(point))
        return Place::Start;
    return isOnProfile(point.Translated(-length)) ? Place::FarEnd : Place::Between;
}

} // anonymous namespace

std::vector<TopoShape> PartDesign::facesInReach(const TopoShape &profile,
                                                const TopoShape &faces,
                                                const gp_Dir &dir)
{
    const std::vector<TopoShape> all = faces.getSubTopoShapes(TopAbs_FACE);
    const gp_Vec length = lengthBeyond(profile, faces, dir);
    if (length.Magnitude() <= 0)
        return all;
    // Turned so that the extrusion runs along an axis: a slanted one would
    // have a box that holds nearly everything
    gp_Trsf turn;
    turn.SetTransformation(gp_Ax3(gp_Pnt(), dir));
    const TopLoc_Location along(turn);
    std::vector<Bnd_Box> reach;
    for (const auto &part : profile.getSubShapes(TopAbs_FACE)) {
        Bnd_Box box;
        BRepBndLib::Add(part.Moved(along), box, Standard_False);
        gp_Trsf trsf;
        trsf.SetTranslation(gp_Vec(0, 0, length.Magnitude()));
        box.Add(box.Transformed(trsf));
        reach.push_back(box);
    }
    std::vector<TopoShape> met;
    for (const auto &face : all) {
        Bnd_Box own;
        BRepBndLib::Add(face.getShape().Moved(along), own, Standard_False);
        if (std::any_of(reach.begin(), reach.end(),
                        [&](const Bnd_Box &box) { return !own.IsOut(box); }))
            met.push_back(face);
    }
    return met;
}

ExtrusionEnd::ExtrusionEnd(const TopoShape &profile, const TopoShape &faces, const gp_Dir &dir)
{
    const std::vector<TopoDS_Shape> parts = profile.getSubShapes(TopAbs_FACE);
    if (parts.empty())
        return;
    TopoShape met(faces);
    const gp_Vec length = lengthBeyond(profile, faces, dir);
    if (length.Magnitude() > 0) {
        const std::vector<TopoShape> reached =
            PartDesign::facesInReach(profile, faces, dir);
        if (reached.empty())
            return;
        met = TopoShape().makECompound(reached);
    }
    IntCurvesFace_ShapeIntersector section;
    section.Load(met.getShape(), Precision::Confusion());
    const std::vector<std::size_t> shares = shareLines(parts);
    for (std::size_t part = 0; part < parts.size(); ++part) {
        if (shares[part] == 0)
            continue;
        const double size = sizeOf(parts[part]);
        const double clear = std::max(size * clearOfEdges, 10 * Precision::Confusion());
        for (const auto &start : pointsWithin(parts[part], clear, shares[part])) {
            // A face the profile lies on is no end, as findAllFacesCutBy() has it
            section.Perform(gp_Lin(start, dir), std::sqrt(Precision::Confusion()), Precision::Infinite());
            if (!section.IsDone() || section.NbPnt() == 0)
                continue;
            int first = 1;
            for (int i = 2; i <= section.NbPnt(); ++i) {
                if (section.WParameter(i) < section.WParameter(first))
                    first = i;
            }
            if (section.State(first) != TopAbs_IN)
                continue;
            const double way = section.WParameter(first);
            double step = std::min(std::max(size * besideFace, 10 * Precision::Confusion()), way / 2);
            for (int i = 1; i <= section.NbPnt(); ++i) {
                // nothing told where two faces lie on each other
                if (i != first)
                    step = std::min(step, (section.WParameter(i) - way) / 2);
            }
            if (step < 5 * Precision::Confusion())
                continue;
            const TopoDS_Face &hit = section.Face(first);
            gp_Dir normal;
            Standard_Boolean done = Standard_False;
            Part::Tools::getNormal(hit, section.UParameter(first), section.VParameter(first),
                                   Precision::Confusion(), normal, done);
            if (!done || std::fabs(normal.Dot(dir)) < notGrazing)
                continue;
            const gp_Pnt end = start.Translated(gp_Vec(dir) * way);
            if (distanceToEdges(end, TopoShape(hit)) < clear)
                continue;
            // Not a loose piece behind the first face either
            std::vector<double> ways;
            for (int i = 1; i <= section.NbPnt(); ++i)
                ways.push_back(section.WParameter(i));
            std::sort(ways.begin(), ways.end());
            std::vector<double> behind {way + step};
            for (std::size_t i = 1; i < ways.size(); ++i) {
                if (ways[i] - ways[i - 1] > 2 * step)
                    behind.push_back((ways[i] + ways[i - 1]) / 2);
            }
            behind.push_back(ways.back() + step);
            Line line {start.Translated(gp_Vec(dir) * (way - step)), {}};
            for (double w : behind)
                line.behind.push_back(start.Translated(gp_Vec(dir) * w));
            lines.push_back(line);
        }
    }
}

bool ExtrusionEnd::isRight(const TopoShape &prism) const
{
    Solids solids(prism);
    std::size_t wrong = 0;
    for (const auto &line : lines) {
        if (solids.state(line.before) == TopAbs_OUT
                || std::any_of(line.behind.begin(), line.behind.end(),
                               [&](const gp_Pnt &p) { return solids.state(p) == TopAbs_IN; }))
            ++wrong;
    }
    return !isEnough(wrong, lines.size());
}

bool ExtrusionEnd::isRight(const TopoShape &base, const TopoShape &result) const
{
    Solids was(base);
    Solids is(result);
    std::size_t wrong = 0;
    for (const auto &line : lines) {
        if ((was.state(line.before) == TopAbs_IN && is.state(line.before) == TopAbs_IN)
                || std::any_of(line.behind.begin(), line.behind.end(), [&](const gp_Pnt &p) {
                       return was.state(p) == TopAbs_IN && is.state(p) == TopAbs_OUT;
                   }))
            ++wrong;
    }
    return !isEnough(wrong, lines.size());
}

TopoShape PartDesign::extrudeAndSplit(const TopoShape &profile,
                                      const TopoShape &faces,
                                      const gp_Dir &dir,
                                      const App::StringHasherRef &hasher)
{
    const gp_Vec length = lengthBeyond(profile, faces, dir);
    if (length.Magnitude() <= 0)
        return TopoShape();
    const TopoShape prism = TopoShape(0, hasher).makEPrism(profile, length);
    std::vector<TopoShape> sources = prism.getSubTopoShapes(TopAbs_SOLID);
    const std::size_t solids = sources.size();
    if (solids == 0)
        return TopoShape();

    // copies, for they may be the base's own
    for (const auto &face : PartDesign::facesInReach(profile, faces, dir))
        sources.push_back(face.makECopy());
    if (sources.size() == solids)
        return TopoShape();

    std::vector<std::vector<TopoShape>> images;
    TopoShape(0, hasher).makEGeneralFuse(sources, images);
    std::vector<TopoShape> pieces;
    for (std::size_t i = 0; i < solids; ++i) {
        if (images[i].empty())
            return TopoShape(); // not cut at all
        for (const auto &image : images[i]) {
            bool stands = false;
            bool ends = true;
            for (TopExp_Explorer xp(image.getShape(), TopAbs_FACE); xp.More(); xp.Next()) {
                if (xp.Current().Orientation() == TopAbs_INTERNAL
                        || xp.Current().Orientation() == TopAbs_EXTERNAL) {
                    ends = false;
                    continue;
                }
                const Place place = placeOf(xp.Current(), profile, length);
                stands = stands || place == Place::Start;
                ends = ends && place != Place::FarEnd;
            }
            if (!stands)
                continue;
            if (!ends)
                return TopoShape();
            pieces.push_back(image);
        }
    }
    if (pieces.empty())
        return TopoShape();
    return pieces.size() == 1 ? pieces.front() : TopoShape(0, hasher).makEFuse(pieces);
}
