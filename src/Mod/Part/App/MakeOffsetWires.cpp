// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder)                            *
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
# include <cmath>
# include <map>
# include <numeric>
# include <BRepAdaptor_Curve.hxx>
# include <BRepAlgoAPI_Cut.hxx>
# include <BRepAlgoAPI_Fuse.hxx>
# include <BRepBndLib.hxx>
# include <BRepBuilderAPI_MakeFace.hxx>
# include <BRepExtrema_DistShapeShape.hxx>
# include <BRepGProp.hxx>
# include <BRepTopAdaptor_FClass2d.hxx>
# include <BRep_Builder.hxx>
# include <BRep_Tool.hxx>
# include <Bnd_Box.hxx>
# include <ElSLib.hxx>
# include <GProp_GProps.hxx>
# include <Precision.hxx>
# include <Standard_Failure.hxx>
# include <TopExp.hxx>
# include <TopExp_Explorer.hxx>
# include <TopTools_ListOfShape.hxx>
# include <TopTools_MapOfShape.hxx>
# include <TopoDS.hxx>
# include <TopoDS_Compound.hxx>
# include <TopoDS_Face.hxx>
#endif

#include <Base/Exception.h>

#include "BRepOffsetAPI_MakeOffsetFix.h"
#include "MakeOffsetWires.h"

using namespace Part;

namespace
{

/// What a closed wire bounds in the plane, and whether points lie in it
class Region
{
public:
    Region(const gp_Pln& plane, const TopoDS_Wire& wire)
        : plane(plane)
    {
        // the finite side, whichever way the wire runs
        BRepBuilderAPI_MakeFace mkFace(plane, wire, Standard_True);
        if (!mkFace.IsDone()) {
            THROWM(Base::CADKernelError, "makeOffset2D: a wire bounds no face")
        }
        face = mkFace.Face();
        classifier = std::make_unique<BRepTopAdaptor_FClass2d>(face, Precision::Confusion());
    }

    TopAbs_State state(const gp_Pnt& point) const
    {
        double u {}, v {};
        ElSLib::Parameters(plane, point, u, v);
        return classifier->Perform(gp_Pnt2d(u, v));
    }

    /// Whether all the points that do not lie on the edge lie on one side of it
    bool all(const std::vector<gp_Pnt>& points, TopAbs_State side) const
    {
        bool found = false;
        for (const auto& point : points) {
            const auto is = state(point);
            if (is == TopAbs_ON) {
                continue;
            }
            if (is != side) {
                return false;
            }
            found = true;
        }
        return found;
    }

    TopoDS_Face face;

private:
    gp_Pln plane;
    std::unique_ptr<BRepTopAdaptor_FClass2d> classifier;
};

/// Points along the edges of a wire
std::vector<gp_Pnt> pointsOf(const TopoDS_Shape& wire)
{
    std::vector<gp_Pnt> points;
    for (TopExp_Explorer xp(wire, TopAbs_EDGE); xp.More(); xp.Next()) {
        const TopoDS_Edge& edge = TopoDS::Edge(xp.Current());
        if (BRep_Tool::Degenerated(edge)) {
            continue;
        }
        BRepAdaptor_Curve curve(edge);
        const double first = curve.FirstParameter();
        const double step = (curve.LastParameter() - first) / 4.0;
        for (int i = 0; i < 4; ++i) {
            points.push_back(curve.Value(first + i * step));
        }
    }
    return points;
}

Bnd_Box boxOf(const TopoDS_Shape& shape)
{
    Bnd_Box box;
    BRepBndLib::Add(shape, box);
    box.Enlarge(Precision::Confusion());
    return box;
}

double distance(const TopoDS_Shape& one, const TopoDS_Shape& other)
{
    BRepExtrema_DistShapeShape apart(one, other);
    return apart.IsDone() ? apart.Value() : 0.0;
}

std::vector<TopoDS_Wire> wiresOf(const TopoDS_Shape& shape)
{
    std::vector<TopoDS_Wire> wires;
    if (!shape.IsNull()) {
        for (TopExp_Explorer xp(shape, TopAbs_WIRE); xp.More(); xp.Next()) {
            wires.push_back(TopoDS::Wire(xp.Current()));
        }
    }
    return wires;
}

bool isClosed(const TopoDS_Wire& wire)
{
    if (BRep_Tool::IsClosed(wire)) {
        return true;
    }
    TopoDS_Vertex first, last;
    TopExp::Vertices(wire, first, last);
    return !first.IsNull() && first.IsSame(last);
}

/// How far from an edge it is asked what is there after a join, and how near
/// another edge it is not asked. Both more than a join's own tolerance.
constexpr double SideBy = 5e-3;
constexpr double SideNear = 2e-3;

/// The radius of a wire that is one circle; of any other, none
double circleRadius(const TopoDS_Wire& wire)
{
    double radius = Precision::Infinite();
    for (TopExp_Explorer xp(wire, TopAbs_EDGE); xp.More(); xp.Next()) {
        BRepAdaptor_Curve curve(TopoDS::Edge(xp.Current()));
        if (curve.GetType() != GeomAbs_Circle || radius < Precision::Infinite()
            || !BRep_Tool::IsClosed(TopoDS::Edge(xp.Current()))) {
            return Precision::Infinite();
        }
        radius = curve.Circle().Radius();
    }
    return radius;
}

/// Points close by each edge of a face, on both sides of it
void sides(const gp_Pln& plane, const TopoDS_Shape& face, std::vector<gp_Pnt2d>& points)
{
    for (TopExp_Explorer xp(face, TopAbs_EDGE); xp.More(); xp.Next()) {
        const TopoDS_Edge& edge = TopoDS::Edge(xp.Current());
        if (BRep_Tool::Degenerated(edge)) {
            continue;
        }
        BRepAdaptor_Curve curve(edge);
        const double first = curve.FirstParameter();
        const double last = curve.LastParameter();
        for (const double at : {0.21, 0.47, 0.83}) {
            gp_Pnt point;
            gp_Vec along;
            curve.D1(first + at * (last - first), point, along);
            gp_Vec across = along.Crossed(plane.Axis().Direction());
            if (across.Magnitude() < Precision::Confusion()) {
                continue;
            }
            across.Normalize();
            for (const double by : {-SideBy, SideBy}) {
                double u {}, v {};
                ElSLib::Parameters(plane, point.Translated(across * by), u, v);
                points.emplace_back(u, v);
            }
        }
    }
}

/// The faces a set of closed wires bounds that neither touch nor cross one
/// another: those in an odd number of others are holes
std::vector<TopoDS_Shape> facesOf(const gp_Pln& plane, const std::vector<TopoDS_Wire>& wires)
{
    std::vector<Region> regions;
    std::vector<std::vector<gp_Pnt>> points;
    for (const auto& wire : wires) {
        regions.emplace_back(plane, wire);
        points.push_back(pointsOf(wire));
    }
    std::vector<int> depth(wires.size(), 0);
    std::vector<int> parent(wires.size(), -1);
    for (size_t i = 0; i < wires.size(); ++i) {
        for (size_t j = 0; j < wires.size(); ++j) {
            depth[i] += i != j && regions[j].all(points[i], TopAbs_IN) ? 1 : 0;
        }
    }
    for (size_t i = 0; i < wires.size(); ++i) {
        for (size_t j = 0; j < wires.size(); ++j) {
            if (i != j && depth[j] == depth[i] - 1 && regions[j].all(points[i], TopAbs_IN)) {
                parent[i] = int(j);
            }
        }
    }
    std::vector<TopoDS_Shape> faces;
    for (size_t i = 0; i < wires.size(); ++i) {
        if (depth[i] % 2) {
            continue;
        }
        TopoDS_Face face = regions[i].face;
        for (size_t j = 0; j < wires.size(); ++j) {
            if (depth[j] % 2 && parent[j] == int(i)) {
                // as it bounds its own face, turned: from outside
                TopExp_Explorer xp(regions[j].face, TopAbs_WIRE);
                BRepBuilderAPI_MakeFace mkFace(face, TopoDS::Wire(xp.Current().Reversed()));
                face = mkFace.Face();
            }
        }
        faces.push_back(face);
    }
    return faces;
}

}  // namespace

struct MakeOffsetWires::Item
{
    TopoDS_Wire source;
    std::vector<gp_Pnt> points;
    Bnd_Box box;
    /// What the wire bounds; none for an open one
    std::unique_ptr<Region> region;
    /// The closed wires this one lies in
    std::vector<size_t> in;
    /// In how many: 0 an outline, 1 a hole in it, 2 an island in the hole
    int level = 0;
    /// Its own offset, positive to grow
    double by = 0.0;
    /// An open wire whose offset stays open
    bool beside = false;
    /// An open wire in what grows, covered by that
    bool within = false;
    std::unique_ptr<BRepOffsetAPI_MakeOffsetFix> maker;
    std::vector<TopoDS_Wire> result;

    bool liesIn(size_t other) const
    {
        return std::find(in.begin(), in.end(), other) != in.end();
    }
};

MakeOffsetWires::MakeOffsetWires(const gp_Pln& plane, GeomAbs_JoinType join, bool openResult)
    : myPlane(plane)
    , myJoin(join)
    , myOpenResult(openResult)
{}

MakeOffsetWires::~MakeOffsetWires() = default;

void MakeOffsetWires::addWire(const TopoDS_Wire& wire)
{
    auto item = std::make_unique<Item>();
    item->source = wire;
    item->points = pointsOf(wire);
    item->box = boxOf(wire);
    if (isClosed(wire)) {
        item->region = std::make_unique<Region>(myPlane, wire);
    }
    myItems.push_back(std::move(item));
}

/// Which wires lie in which, and by what each has to be offset for that
void MakeOffsetWires::place(double offset)
{
    for (size_t i = 0; i < myItems.size(); ++i) {
        auto& item = *myItems[i];
        item.in.clear();
        for (size_t j = 0; j < myItems.size(); ++j) {
            const auto& other = *myItems[j];
            if (i != j && other.region && !other.box.IsOut(item.box)
                && other.region->all(item.points, TopAbs_IN)) {
                item.in.push_back(j);
            }
        }
    }
    for (auto& item : myItems) {
        const int depth = int(item->in.size());
        const bool inside = depth % 2 != 0;
        item->level = depth;
        if (item->region) {
            item->by = inside ? -offset : offset;
            continue;
        }
        item->beside = myOpenResult;
        item->by = myOpenResult ? offset : std::abs(offset);
        if (offset > 0.0 && inside) {
            // part of the region it lies in, and grows as that does
            item->level = depth - 1;
            item->within = !item->beside;
        }
    }
}

void MakeOffsetWires::offsetAlone(Item& item)
{
    auto perform = [&](double by) {
        item.maker = std::make_unique<BRepOffsetAPI_MakeOffsetFix>(myJoin, item.beside);
        item.maker->setKeepsAll(true);
        item.maker->AddWire(item.source);
        item.maker->Perform(by);
        item.result = item.maker->IsDone() ? wiresOf(item.maker->Shape())
                                           : std::vector<TopoDS_Wire>();
    };
    if (!item.region) {
        perform(item.by);
        if (item.result.empty()) {
            THROWM(Base::CADKernelError, "makeOffset2D: an open wire cannot be offset")
        }
        return;
    }

    const bool grows = item.by > 0.0;
    if (!grows && circleRadius(item.source) <= -item.by) {
        // a circle shrunk past its middle would come out on the other side
        return;
    }
    auto right = [&]() {
        if (item.result.empty()) {
            return false;
        }
        for (const auto& wire : item.result) {
            // a closed wire that grows may leave an island inside of itself
            // where it closes on itself: that one, too, lies out of it
            if (!item.region->all(pointsOf(wire), grows ? TopAbs_OUT : TopAbs_IN)) {
                return false;
            }
        }
        return true;
    };
    perform(item.by);
    if (!right() && !item.result.empty()) {
        // OCCT tells the side of a wire of one edge by that edge alone
        perform(-item.by);
        if (!right()) {
            item.result.clear();
        }
    }
    if (item.result.empty()) {
        // Is there room for it inside? The widest circle in a region has a
        // radius of at least its area by its length: a wire that has that
        // much left was not offset at all.
        GProp_GProps area, length;
        BRepGProp::SurfaceProperties(item.region->face, area);
        BRepGProp::LinearProperties(item.source, length);
        if (grows || length.Mass() <= 0.0
            || std::abs(item.by) < std::abs(area.Mass()) / length.Mass()) {
            THROWM(Base::CADKernelError, "makeOffset2D: a closed wire cannot be offset by itself")
        }
        return;
    }
}

/// The sets of wires whose offsets have to be joined: those that touch, or lie
/// in one another otherwise than the wires do. Any other wire's is as it is.
std::vector<std::vector<size_t>> MakeOffsetWires::meeting() const
{
    std::vector<size_t> set(myItems.size());
    std::iota(set.begin(), set.end(), 0);
    auto unite = [&](size_t one, size_t other) {
        const auto from = set[one], to = set[other];
        std::replace(set.begin(), set.end(), from, to);
    };

    struct Result
    {
        size_t item;
        TopoDS_Wire wire;
        std::vector<gp_Pnt> points;
        Bnd_Box box;
        std::unique_ptr<Region> region;
    };
    std::vector<Result> results;
    for (size_t i = 0; i < myItems.size(); ++i) {
        const auto& item = *myItems[i];
        if (item.beside) {
            continue;
        }
        if (item.within || item.result.empty()) {
            // covered by what it lies in; or nothing is left of it, neither
            // to have a hole in nor to have an island in
            for (const size_t other : item.in) {
                unite(i, other);
            }
            for (size_t j = 0; j < myItems.size(); ++j) {
                if (!myItems[j]->beside && myItems[j]->liesIn(i)) {
                    unite(i, j);
                }
            }
        }
        for (const auto& wire : item.result) {
            results.push_back({i, wire, pointsOf(wire), boxOf(wire), nullptr});
        }
    }
    auto regionOf = [&](Result& result) -> const Region& {
        if (!result.region) {
            result.region = std::make_unique<Region>(myPlane, result.wire);
        }
        return *result.region;
    };
    for (size_t i = 0; i < results.size(); ++i) {
        for (size_t j = i + 1; j < results.size(); ++j) {
            auto& a = results[i];
            auto& b = results[j];
            if (set[a.item] == set[b.item] || a.box.IsOut(b.box)) {
                continue;
            }
            const auto& itemA = *myItems[a.item];
            const auto& itemB = *myItems[b.item];
            if (distance(a.wire, b.wire) <= Precision::Confusion()
                || regionOf(a).all(b.points, TopAbs_IN) != itemB.liesIn(a.item)
                || regionOf(b).all(a.points, TopAbs_IN) != itemA.liesIn(b.item)) {
                unite(a.item, b.item);
            }
        }
    }

    std::map<size_t, std::vector<size_t>> sets;
    for (size_t i = 0; i < set.size(); ++i) {
        sets[set[i]].push_back(i);
    }
    std::vector<std::vector<size_t>> found;
    for (auto& [name, members] : sets) {
        if (members.size() > 1) {
            found.push_back(std::move(members));
        }
    }
    return found;
}

/// The wires that bound what the offsets of a set of wires make together, from
/// the outermost inwards: each second level is cut out
std::vector<TopoDS_Shape> MakeOffsetWires::join(const std::vector<size_t>& set)
{
    int outermost = myItems[set.front()]->level;
    std::map<int, TopTools_ListOfShape> levels;
    for (const size_t i : set) {
        const auto& item = *myItems[i];
        outermost = std::min(outermost, item.level);
        if (!item.result.empty()) {
            for (const auto& face : facesOf(myPlane, item.result)) {
                levels[item.level].Append(face);
            }
        }
    }

    std::vector<Handle(BRepTools_History)> histories;
    auto run = [&](BRepAlgoAPI_BooleanOperation& mk,
                   const TopTools_ListOfShape& arguments,
                   const TopTools_ListOfShape& tools,
                   double fuzzy) {
        mk.SetArguments(arguments);
        mk.SetTools(tools);
        mk.SetNonDestructive(Standard_True);
        mk.SetFuzzyValue(fuzzy);
        mk.Build();
        TopTools_ListOfShape faces;
        if (!mk.IsDone() || mk.HasErrors()) {
            return faces;
        }
        // one face where several overlap; its edges are kept as they are
        mk.SimplifyResult(Standard_False, Standard_True);
        histories.push_back(mk.History());
        for (TopExp_Explorer xp(mk.Shape(), TopAbs_FACE); xp.More(); xp.Next()) {
            faces.Append(xp.Current());
        }
        return faces;
    };
    auto make = [&](double fuzzy) {
        histories.clear();
        TopTools_ListOfShape region;
        for (const auto& [level, faces] : levels) {
            if ((level - outermost) % 2) {
                if (!region.IsEmpty()) {
                    BRepAlgoAPI_Cut mkCut;
                    region = run(mkCut, region, faces, fuzzy);
                }
                continue;
            }
            TopTools_ListOfShape tools;
            for (TopTools_ListIteratorOfListOfShape it(faces); it.More(); it.Next()) {
                (region.IsEmpty() ? region : tools).Append(it.Value());
            }
            if (!tools.IsEmpty()) {
                BRepAlgoAPI_Fuse mkFuse;
                region = run(mkFuse, region, tools, fuzzy);
            }
        }
        return region;
    };

    // Asked at points on both sides of each edge that went in, for OCCT's
    // boolean may leave a piece out where two curves nearly touch, and not say
    std::vector<std::pair<int, std::unique_ptr<BRepTopAdaptor_FClass2d>>> parts;
    std::vector<gp_Pnt2d> points;
    for (const auto& [level, faces] : levels) {
        for (TopTools_ListIteratorOfListOfShape it(faces); it.More(); it.Next()) {
            const auto& face = TopoDS::Face(it.Value());
            parts.emplace_back((level - outermost) % 2,
                               std::make_unique<BRepTopAdaptor_FClass2d>(face, SideNear));
            sides(myPlane, face, points);
        }
    }
    auto right = [&](const TopTools_ListOfShape& region) {
        std::vector<std::unique_ptr<BRepTopAdaptor_FClass2d>> made;
        for (TopTools_ListIteratorOfListOfShape it(region); it.More(); it.Next()) {
            made.push_back(std::make_unique<BRepTopAdaptor_FClass2d>(TopoDS::Face(it.Value()),
                                                                     SideNear));
        }
        for (const auto& point : points) {
            bool wanted = false, is = false, onEdge = false;
            for (const auto& [cut, part] : parts) {
                // from the outermost level inwards
                const auto state = part->Perform(point);
                onEdge = onEdge || state == TopAbs_ON;
                if (state == TopAbs_IN) {
                    wanted = !cut;
                }
            }
            for (const auto& face : made) {
                const auto state = face->Perform(point);
                onEdge = onEdge || state == TopAbs_ON;
                is = is || state == TopAbs_IN;
            }
            if (!onEdge && is != wanted) {
                return false;
            }
        }
        return true;
    };
    for (const double fuzzy : {0.0, 1e-5, 1e-4, 1e-3}) {
        const auto region = make(fuzzy);
        if (!right(region)) {
            continue;
        }
        myHistories.insert(myHistories.end(), histories.begin(), histories.end());
        std::vector<TopoDS_Shape> wires;
        for (TopTools_ListIteratorOfListOfShape it(region); it.More(); it.Next()) {
            for (TopExp_Explorer xp(it.Value(), TopAbs_WIRE); xp.More(); xp.Next()) {
                wires.push_back(xp.Current());
            }
        }
        return wires;
    }
    THROWM(Base::CADKernelError, "makeOffset2D: the offsets that meet cannot be joined")
}

void MakeOffsetWires::perform(double offset)
{
    NotDone();
    myHistories.clear();
    myOwners.Clear();
    myElements.Clear();
    mySwallowed = 0;

    place(offset);
    for (size_t i = 0; i < myItems.size(); ++i) {
        auto& item = *myItems[i];
        offsetAlone(item);
        for (const auto type : {TopAbs_EDGE, TopAbs_VERTEX}) {
            for (TopExp_Explorer xp(item.source, type); xp.More(); xp.Next()) {
                if (!myOwners.IsBound(xp.Current())) {
                    myOwners.Bind(xp.Current(), TColStd_ListOfInteger());
                }
                auto& owners = myOwners.ChangeFind(xp.Current());
                if (owners.IsEmpty() || owners.Last() != int(i)) {
                    owners.Append(int(i));
                }
            }
        }
    }

    // in the order the wires came in, a set of them where its first did
    std::vector<std::vector<TopoDS_Shape>> parts;
    for (const auto& item : myItems) {
        parts.emplace_back(item->result.begin(), item->result.end());
    }
    for (const auto& set : meeting()) {
        for (const size_t i : set) {
            parts[i].clear();
        }
        parts[set.front()] = join(set);
    }
    std::vector<TopoDS_Shape> wires;
    for (const auto& part : parts) {
        wires.insert(wires.end(), part.begin(), part.end());
    }
    if (wires.empty()) {
        mySwallowed = int(myItems.size());
        return;
    }

    BRep_Builder builder;
    TopoDS_Compound compound;
    builder.MakeCompound(compound);
    for (const auto& wire : wires) {
        builder.Add(compound, wire);
    }
    myShape = compound;
    TopExp::MapShapes(myShape, myElements);
    Done();

    for (const auto& item : myItems) {
        bool left = false;
        for (TopExp_Explorer xp(item->source, TopAbs_EDGE); xp.More() && !left; xp.Next()) {
            left = !Generated(xp.Current()).IsEmpty();
        }
        mySwallowed += left ? 0 : 1;
    }
}

const TopTools_ListOfShape& MakeOffsetWires::Generated(const TopoDS_Shape& shape)
{
    myGenerated.Clear();
    if (!myOwners.IsBound(shape)) {
        return myGenerated;
    }
    TopTools_MapOfShape seen;
    TColStd_ListOfInteger owners = myOwners.Find(shape);
    for (TColStd_ListIteratorOfListOfInteger it(owners); it.More(); it.Next()) {
        const auto& item = *myItems[it.Value()];
        if (item.result.empty()) {
            continue;
        }
        TopTools_ListOfShape now;
        for (TopTools_ListIteratorOfListOfShape is(item.maker->Generated(shape));
             is.More();
             is.Next()) {
            now.Append(is.Value());
        }
        for (const auto& history : myHistories) {
            TopTools_ListOfShape next;
            for (TopTools_ListIteratorOfListOfShape is(now); is.More(); is.Next()) {
                if (history->IsRemoved(is.Value())) {
                    continue;
                }
                const auto& modified = history->Modified(is.Value());
                if (modified.IsEmpty()) {
                    next.Append(is.Value());
                }
                for (TopTools_ListIteratorOfListOfShape m(modified); m.More(); m.Next()) {
                    next.Append(m.Value());
                }
            }
            now = next;
        }
        for (TopTools_ListIteratorOfListOfShape is(now); is.More(); is.Next()) {
            if (myElements.Contains(is.Value()) && seen.Add(is.Value())) {
                myGenerated.Append(is.Value());
            }
        }
    }
    return myGenerated;
}

const TopTools_ListOfShape& MakeOffsetWires::Modified(const TopoDS_Shape&)
{
    static const TopTools_ListOfShape none;
    return none;
}

Standard_Boolean MakeOffsetWires::IsDeleted(const TopoDS_Shape&)
{
    return Standard_False;
}
