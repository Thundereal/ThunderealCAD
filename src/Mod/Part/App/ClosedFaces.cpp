// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#ifndef _PreComp_
# include <cstdint>
# include <vector>
# include <Bnd_Box.hxx>
# include <BRepBndLib.hxx>
# include <BRepLib.hxx>
# include <BRep_Builder.hxx>
# include <BRep_Tool.hxx>
# include <Geom_Line.hxx>
# include <Geom_Plane.hxx>
# include <NCollection_DataMap.hxx>
# include <TopExp.hxx>
# include <TopExp_Explorer.hxx>
# include <TopTools_ShapeMapHasher.hxx>
# include <TopoDS.hxx>
# include <TopoDS_Compound.hxx>
# include <TopoDS_Iterator.hxx>
# include <TopoDS_Shell.hxx>
# include <TopoDS_Solid.hxx>
# include <gp_XYZ.hxx>
#endif

#include "ClosedFaces.h"

namespace
{

/// The two uses of an edge: by which face, and which way round
struct EdgeUses
{
    std::size_t face[2] {0, 0};
    bool forward[2] {false, false};
    int count {0};
};

/// An edge as a face has it
struct FaceEdge
{
    std::size_t edge;
    int use;
};

/// Six times the volume within flat faces with straight edges, below zero where
/// they are turned inward. False for faces of another kind.
bool flatVolume(const TopoDS_Shell& shell, double& volume)
{
    volume = 0.0;
    gp_XYZ origin;
    bool begun = false;
    for (TopoDS_Iterator xf(shell); xf.More(); xf.Next()) {
        TopLoc_Location location;
        const auto& surface = BRep_Tool::Surface(TopoDS::Face(xf.Value()), location);
        if (surface.IsNull() || !surface->IsKind(STANDARD_TYPE(Geom_Plane))) {
            return false;
        }
        // Twice the area, as a vector: the sum over the edges, in any order
        gp_XYZ area, corner;
        for (TopExp_Explorer xe(xf.Value(), TopAbs_EDGE); xe.More(); xe.Next()) {
            const TopoDS_Edge& edge = TopoDS::Edge(xe.Current());
            double from {}, to {};
            const auto& curve = BRep_Tool::Curve(edge, location, from, to);
            if (curve.IsNull() || !curve->IsKind(STANDARD_TYPE(Geom_Line))) {
                return false;
            }
            corner = BRep_Tool::Pnt(TopExp::FirstVertex(edge, true)).XYZ();
            if (!begun) {
                origin = corner;
                begun = true;
            }
            corner -= origin;
            area += corner.Crossed(BRep_Tool::Pnt(TopExp::LastVertex(edge, true)).XYZ() - origin);
        }
        volume += corner.Dot(area);
    }
    return true;
}

/// The solid of a closed shell, turned outward. Null where that cannot be told.
TopoDS_Solid outwardSolid(const TopoDS_Shell& shell)
{
    BRep_Builder builder;
    TopoDS_Solid solid;
    builder.MakeSolid(solid);
    double volume {};
    const bool known = flatVolume(shell, volume) && volume != 0.0;
    builder.Add(solid, known && volume < 0.0 ? shell.Reversed() : TopoDS_Shape(shell));
    if (!known && !BRepLib::OrientClosedSolid(solid)) {
        return {};
    }
    return solid;
}

}  // namespace

TopoDS_Shape Part::solidOfClosedFaces(const TopoDS_Shape& shape)
{
    std::vector<TopoDS_Shape> faces;
    std::vector<EdgeUses> edges;
    std::vector<std::vector<FaceEdge>> edgesOf;
    // An edge is the same one whichever way it is turned
    NCollection_DataMap<TopoDS_Shape, std::size_t, TopTools_ShapeMapHasher> numbers;
    for (TopExp_Explorer xf(shape, TopAbs_FACE); xf.More(); xf.Next()) {
        const std::size_t number = faces.size();
        faces.push_back(xf.Current());
        edgesOf.emplace_back();
        for (TopExp_Explorer xe(xf.Current(), TopAbs_EDGE); xe.More(); xe.Next()) {
            const TopoDS_Shape& edge = xe.Current();
            const TopAbs_Orientation way = edge.Orientation();
            if (way == TopAbs_INTERNAL || way == TopAbs_EXTERNAL
                || BRep_Tool::Degenerated(TopoDS::Edge(edge))) {
                continue;
            }
            std::size_t at = edges.size();
            if (const std::size_t* known = numbers.Seek(edge)) {
                at = *known;
            }
            else {
                numbers.Bind(edge, at);
                edges.emplace_back();
            }
            EdgeUses& uses = edges[at];
            if (uses.count == 2) {
                return {};
            }
            uses.face[uses.count] = number;
            uses.forward[uses.count] = way == TopAbs_FORWARD;
            edgesOf[number].push_back({at, uses.count});
            ++uses.count;
        }
    }
    if (faces.empty()) {
        return {};
    }
    for (const EdgeUses& uses : edges) {
        if (uses.count != 2) {
            return {};
        }
    }

    // Two faces are to the same side where they use their edge in opposite ways
    enum : std::uint8_t { Unseen, Kept, Turned };
    std::vector<std::uint8_t> state(faces.size(), Unseen);
    std::vector<TopoDS_Shape> solids;
    std::vector<Bnd_Box> boxes;
    std::vector<std::size_t> group;
    BRep_Builder builder;
    for (std::size_t first = 0; first < faces.size(); ++first) {
        if (state[first] != Unseen) {
            continue;
        }
        group.assign(1, first);
        state[first] = Kept;
        for (std::size_t next = 0; next < group.size(); ++next) {
            const std::size_t face = group[next];
            for (const FaceEdge& of : edgesOf[face]) {
                const EdgeUses& uses = edges[of.edge];
                const std::size_t other = uses.face[1 - of.use];
                const bool alike = uses.forward[0] == uses.forward[1];
                const std::uint8_t wanted = alike == (state[face] == Kept) ? Turned : Kept;
                if (state[other] == Unseen) {
                    state[other] = wanted;
                    group.push_back(other);
                }
                else if (state[other] != wanted) {
                    return {};
                }
            }
        }
        TopoDS_Shell shell;
        builder.MakeShell(shell);
        for (std::size_t face : group) {
            builder.Add(shell, state[face] == Turned ? faces[face].Reversed() : faces[face]);
        }
        shell.Closed(true);
        const TopoDS_Solid solid = outwardSolid(shell);
        if (solid.IsNull()) {
            return {};
        }
        solids.push_back(solid);
    }
    if (solids.size() == 1) {
        return solids.front();
    }

    TopoDS_Compound compound;
    builder.MakeCompound(compound);
    for (const TopoDS_Shape& solid : solids) {
        Bnd_Box box;
        BRepBndLib::Add(solid, box);
        for (const Bnd_Box& other : boxes) {
            if (!box.IsOut(other)) {
                return {};
            }
        }
        boxes.push_back(box);
        builder.Add(compound, solid);
    }
    return compound;
}
