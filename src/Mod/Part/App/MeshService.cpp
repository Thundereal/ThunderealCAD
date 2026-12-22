/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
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
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <mutex>
#include <sstream>
#include <type_traits>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include <BinTools.hxx>
#include <BinTools_LocationSet.hxx>
#include <BinTools_ShapeSet.hxx>
#include <BRep_PointRepresentation.hxx>
#include <BRep_TVertex.hxx>
#include <TopLoc_Datum3D.hxx>
#include <TopoDS_Builder.hxx>
#include <TopoDS_Iterator.hxx>
#include <BRep_Builder.hxx>
#include <BRep_CurveRepresentation.hxx>
#include <BRep_TEdge.hxx>
#include <BRep_TFace.hxx>
#include <BRep_Tool.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepMesh_Context.hxx>
#include <BRepMesh_FaceDiscret.hxx>
#include <BRepMesh_IncrementalMesh.hxx>
#include <BRepMesh_MeshAlgoFactory.hxx>
#include <IMeshTools_MeshAlgoFactory.hxx>
#include <OSD_Environment.hxx>
#include <Standard_Version.hxx>
#if OCC_VERSION_HEX >= 0x070600
#include <BRepMesh_DelabellaMeshAlgoFactory.hxx>
#endif
#include <Poly_Polygon3D.hxx>
#include <Poly_PolygonOnTriangulation.hxx>
#include <Poly_Triangulation.hxx>
#include <Poly_TriangulationParameters.hxx>
#include <TopExp.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Face.hxx>
#include <TopTools_IndexedDataMapOfShapeListOfShape.hxx>
#include <TopTools_IndexedMapOfShape.hxx>

#include <App/Application.h>
#include <App/ServiceWorkers.h>
#include <Base/Console.h>
#include <Base/Parameter.h>

#include "MeshService.h"
#include "OCCTFork.h"
#include "PartParams.h"
#include <App/WorkerParams.h>

FC_LOG_LEVEL_INIT("Part", true, true)

using namespace Part;

namespace
{

constexpr std::uint32_t RequestMagic = 0x4d534832;  // "MSH2": with the flat faces' two flags
constexpr std::uint32_t ReplyMagic = 0x4d535231;    // "MSR1"
constexpr const char* Kind = "part.mesh";

using CurveReps = std::remove_reference_t<decltype(std::declval<BRep_TEdge&>().ChangeCurves())>;
using PointReps = std::remove_reference_t<decltype(std::declval<BRep_TVertex&>().ChangePoints())>;

double now()
{
    using clock = std::chrono::steady_clock;
    return std::chrono::duration<double>(clock::now().time_since_epoch()).count();
}

// Workers/MeshInWorker and MeshTimeout come from App::WorkerParams, whose
// getters are safe from any thread (docs/ParamThreads.md): meshShape runs on
// worker threads too -- a view's mesh levels, the pre-mesher, the scene
// server's level loop -- where the parameters themselves, Xerces' DOM, may
// not be read (a TechDraw projection crashed so, 2026-11-30)

// --- bytes

struct Out
{
    std::string s;
    template<class T>
    void put(T v)
    {
        static_assert(std::is_trivially_copyable_v<T>);
        s.append(reinterpret_cast<const char*>(&v), sizeof(T));
    }
    void bytes(const std::string& b)
    {
        put<std::uint64_t>(b.size());
        s.append(b);
    }
};

struct In
{
    const char* p;
    const char* end;
    explicit In(const std::string& s)
        : p(s.data())
        , end(s.data() + s.size())
    {}
    template<class T>
    T get()
    {
        if (static_cast<std::size_t>(end - p) < sizeof(T)) {
            throw std::runtime_error("the mesh message is short");
        }
        T v;
        std::memcpy(&v, p, sizeof(T));
        p += sizeof(T);
        return v;
    }
    std::string bytes()
    {
        const auto n = get<std::uint64_t>();
        if (static_cast<std::uint64_t>(end - p) < n) {
            throw std::runtime_error("the mesh message is short");
        }
        std::string b(p, static_cast<std::size_t>(n));
        p += n;
        return b;
    }
};

void putParams(Out& o, const IMeshTools_Parameters& m)
{
    o.put<std::int32_t>(static_cast<std::int32_t>(m.MeshAlgo));
    for (double d : {m.Angle, m.Deflection, m.AngleInterior, m.DeflectionInterior, m.MinSize}) {
        o.put(d);
    }
    for (bool b : {m.InParallel, m.Relative, m.InternalVerticesMode, m.ControlSurfaceDeflection,
                   m.EnableControlSurfaceDeflectionAllSurfaces, m.CleanModel, m.AdjustMinSize,
                   m.ForceFaceDeflection, m.AllowQualityDecrease}) {
        o.put<std::uint8_t>(b ? 1 : 0);
    }
}

IMeshTools_Parameters getParams(In& in)
{
    IMeshTools_Parameters m;
    m.MeshAlgo = static_cast<IMeshTools_MeshAlgoType>(in.get<std::int32_t>());
    m.Angle = in.get<double>();
    m.Deflection = in.get<double>();
    m.AngleInterior = in.get<double>();
    m.DeflectionInterior = in.get<double>();
    m.MinSize = in.get<double>();
    bool* flags[] = {&m.InParallel, &m.Relative, &m.InternalVerticesMode,
                     &m.ControlSurfaceDeflection, &m.EnableControlSurfaceDeflectionAllSurfaces,
                     &m.CleanModel, &m.AdjustMinSize, &m.ForceFaceDeflection,
                     &m.AllowQualityDecrease};
    for (bool* f : flags) {
        *f = in.get<std::uint8_t>() != 0;
    }
    return m;
}

/// What the mesher made a triangulation for (Poly_TriangulationParameters):
/// the mesher and a view both judge a resident mesh by it, and BinTools
/// does not keep it
void putMade(Out& o, const Handle(Poly_Triangulation) & t)
{
    const Handle(Poly_TriangulationParameters)& p = t.IsNull() ? nullptr : t->Parameters();
    o.put<std::uint8_t>(p.IsNull() ? 0 : 1);
    if (!p.IsNull()) {
        o.put(p->Deflection());
        o.put(p->Angle());
        o.put(p->MinSize());
    }
}

void getMade(In& in, const Handle(Poly_Triangulation) & t)
{
    if (!in.get<std::uint8_t>()) {
        return;
    }
    const double deflection = in.get<double>();
    const double angle = in.get<double>();
    const double minSize = in.get<double>();
    if (!t.IsNull()) {
        t->Parameters(new Poly_TriangulationParameters(deflection, angle, minSize));
    }
}

void putTriangulation(Out& o, const Handle(Poly_Triangulation) & t)
{
    o.put<std::uint8_t>(t.IsNull() ? 0 : 1);
    if (t.IsNull()) {
        return;
    }
    const int nodes = t->NbNodes();
    const int tris = t->NbTriangles();
    o.put<std::int32_t>(nodes);
    o.put<std::int32_t>(tris);
    putMade(o, t);
    o.put<std::uint8_t>(t->HasUVNodes() ? 1 : 0);
    o.put<std::uint8_t>(t->HasNormals() ? 1 : 0);
    o.put(t->Deflection());
    for (int i = 1; i <= nodes; ++i) {
        const gp_Pnt p = t->Node(i);
        o.put(p.X());
        o.put(p.Y());
        o.put(p.Z());
    }
    if (t->HasUVNodes()) {
        for (int i = 1; i <= nodes; ++i) {
            const gp_Pnt2d uv = t->UVNode(i);
            o.put(uv.X());
            o.put(uv.Y());
        }
    }
    if (t->HasNormals()) {
        for (int i = 1; i <= nodes; ++i) {
            NCollection_Vec3<float> n;
            t->Normal(i, n);
            o.put(n.x());
            o.put(n.y());
            o.put(n.z());
        }
    }
    for (int i = 1; i <= tris; ++i) {
        int a = 0, b = 0, c = 0;
        t->Triangle(i).Get(a, b, c);
        o.put<std::int32_t>(a);
        o.put<std::int32_t>(b);
        o.put<std::int32_t>(c);
    }
}

Handle(Poly_Triangulation) getTriangulation(In& in)
{
    if (!in.get<std::uint8_t>()) {
        return {};
    }
    const int nodes = in.get<std::int32_t>();
    const int tris = in.get<std::int32_t>();
    Handle(Poly_Triangulation) made = new Poly_Triangulation();
    getMade(in, made);
    const bool uv = in.get<std::uint8_t>() != 0;
    const bool normals = in.get<std::uint8_t>() != 0;
    Handle(Poly_Triangulation) t = new Poly_Triangulation(nodes, tris, uv, normals);
    t->Parameters(made->Parameters());
    t->Deflection(in.get<double>());
    for (int i = 1; i <= nodes; ++i) {
        const double x = in.get<double>();
        const double y = in.get<double>();
        const double z = in.get<double>();
        t->SetNode(i, gp_Pnt(x, y, z));
    }
    if (uv) {
        for (int i = 1; i <= nodes; ++i) {
            const double u = in.get<double>();
            const double v = in.get<double>();
            t->SetUVNode(i, gp_Pnt2d(u, v));
        }
    }
    if (normals) {
        for (int i = 1; i <= nodes; ++i) {
            const float x = in.get<float>();
            const float y = in.get<float>();
            const float z = in.get<float>();
            t->SetNormal(i, NCollection_Vec3<float>(x, y, z));
        }
    }
    for (int i = 1; i <= tris; ++i) {
        const int a = in.get<std::int32_t>();
        const int b = in.get<std::int32_t>();
        const int c = in.get<std::int32_t>();
        t->SetTriangle(i, Poly_Triangle(a, b, c));
    }
    return t;
}

void putPolygon(Out& o, const Handle(Poly_PolygonOnTriangulation) & p)
{
    o.put<std::uint8_t>(p.IsNull() ? 0 : 1);
    if (p.IsNull()) {
        return;
    }
    o.put<std::int32_t>(p->NbNodes());
    o.put(p->Deflection());
    o.put<std::uint8_t>(p->HasParameters() ? 1 : 0);
    for (int i = 1; i <= p->NbNodes(); ++i) {
        o.put<std::int32_t>(p->Node(i));
    }
    if (p->HasParameters()) {
        for (int i = 1; i <= p->NbNodes(); ++i) {
            o.put(p->Parameter(i));
        }
    }
}

Handle(Poly_PolygonOnTriangulation) getPolygon(In& in)
{
    if (!in.get<std::uint8_t>()) {
        return {};
    }
    const int n = in.get<std::int32_t>();
    const double deflection = in.get<double>();
    const bool params = in.get<std::uint8_t>() != 0;
    Handle(Poly_PolygonOnTriangulation) p = new Poly_PolygonOnTriangulation(n, params);
    p->Deflection(deflection);
    for (int i = 1; i <= n; ++i) {
        p->SetNode(i, in.get<std::int32_t>());
    }
    if (params) {
        for (int i = 1; i <= n; ++i) {
            p->SetParameter(i, in.get<double>());
        }
    }
    return p;
}

void putPolygon3D(Out& o, const Handle(Poly_Polygon3D) & p)
{
    o.put<std::uint8_t>(p.IsNull() ? 0 : 1);
    if (p.IsNull()) {
        return;
    }
    o.put<std::int32_t>(p->NbNodes());
    o.put(p->Deflection());
    o.put<std::uint8_t>(p->HasParameters() ? 1 : 0);
    for (int i = 1; i <= p->NbNodes(); ++i) {
        const gp_Pnt& q = p->Nodes().Value(i);
        o.put(q.X());
        o.put(q.Y());
        o.put(q.Z());
    }
    if (p->HasParameters()) {
        for (int i = 1; i <= p->NbNodes(); ++i) {
            o.put(p->Parameters().Value(i));
        }
    }
}

Handle(Poly_Polygon3D) getPolygon3D(In& in)
{
    if (!in.get<std::uint8_t>()) {
        return {};
    }
    const int n = in.get<std::int32_t>();
    const double deflection = in.get<double>();
    const bool params = in.get<std::uint8_t>() != 0;
    Handle(Poly_Polygon3D) p = new Poly_Polygon3D(n, params);
    p->Deflection(deflection);
    for (int i = 1; i <= n; ++i) {
        const double x = in.get<double>();
        const double y = in.get<double>();
        const double z = in.get<double>();
        p->ChangeNodes().SetValue(i, gp_Pnt(x, y, z));
    }
    if (params) {
        for (int i = 1; i <= n; ++i) {
            p->ChangeParameters().SetValue(i, in.get<double>());
        }
    }
    return p;
}

// --- the shape's topology, in an order both processes find alike

/// The faces where they are met (TopExp_Explorer's order), the distinct
/// face and edge records in the order they are first met, and the edges of
/// each face where they are met in it. A shape and the one read back from
/// its BinTools form meet them in the same order.
struct Topology
{
    std::vector<TopoDS_Face> faces;
    std::vector<int> faceRecord;  ///< of each face met, its record
    std::vector<Handle(BRep_TFace)> tfaces;
    std::vector<std::vector<int>> metAt;  ///< of each record, where met
    std::vector<TopoDS_Edge> edges;       ///< one place of each edge record
    std::vector<Handle(BRep_TEdge)> tedges;

    explicit Topology(const TopoDS_Shape& shape)
    {
        std::unordered_map<const TopoDS_TShape*, int> faceIndex;
        for (TopExp_Explorer ex(shape, TopAbs_FACE); ex.More(); ex.Next()) {
            const TopoDS_Face& f = TopoDS::Face(ex.Current());
            auto [it, fresh] = faceIndex.emplace(f.TShape().get(), static_cast<int>(tfaces.size()));
            if (fresh) {
                tfaces.push_back(Handle(BRep_TFace)::DownCast(f.TShape()));
                metAt.emplace_back();
            }
            metAt[it->second].push_back(static_cast<int>(faces.size()));
            faceRecord.push_back(it->second);
            faces.push_back(f);
        }
        std::unordered_set<const TopoDS_TShape*> seen;
        for (TopExp_Explorer ex(shape, TopAbs_EDGE); ex.More(); ex.Next()) {
            if (seen.insert(ex.Current().TShape().get()).second) {
                edges.push_back(TopoDS::Edge(ex.Current()));
                tedges.push_back(Handle(BRep_TEdge)::DownCast(ex.Current().TShape()));
            }
        }
    }

    static std::vector<TopoDS_Edge> edgesOf(const TopoDS_Face& face)
    {
        std::vector<TopoDS_Edge> res;
        for (TopExp_Explorer ex(face, TopAbs_EDGE); ex.More(); ex.Next()) {
            res.push_back(TopoDS::Edge(ex.Current()));
        }
        return res;
    }
};

Handle(Poly_Polygon3D) ownPolygon3D(const Handle(BRep_TEdge) & edge)
{
    for (CurveReps::Iterator it(edge->Curves()); it.More(); it.Next()) {
        if (it.Value()->IsPolygon3D()) {
            return it.Value()->Polygon3D();
        }
    }
    return {};
}

// --- the shape, its locations exact

static_assert(std::is_trivially_copyable_v<gp_Trsf>);

/** The shape in BinTools' form, and each of its transformations as it is.
 *
 * BinTools writes a location's matrix and reads it back through
 * gp_Trsf::SetValues, which takes the scale out of the determinant and
 * orthogonalizes what is left: a placement's rotation comes back an ulp or
 * so away, and a face meshed under it gets other nodes. So each elementary
 * location of the shape set goes along as the bytes of its gp_Trsf -- this
 * program's on both ends -- and the helper puts every location of the shape
 * it read back together from those.
 */
void writeShape(Out& o, const TopoDS_Shape& shape)
{
    BinTools_ShapeSet set;
    set.SetWithTriangles(true);
    set.SetWithNormals(true);
    set.SetFormatNb(BinTools_FormatVersion_CURRENT);
    set.Add(shape);
    std::ostringstream stream(std::ios::out | std::ios::binary);
    set.Write(stream);
    set.Write(shape, stream);
    o.bytes(stream.str());
    const BinTools_LocationSet& locations = set.Locations();
    o.put<std::uint32_t>(static_cast<std::uint32_t>(locations.NbLocations()));
    for (int i = 1; i <= locations.NbLocations(); ++i) {
        const TopLoc_Location& l = locations.Location(i);
        const bool elementary = !l.IsIdentity() && l.FirstPower() == 1 && l.NextLocation().IsIdentity();
        o.put<std::uint8_t>(elementary ? 1 : 0);
        if (elementary) {
            o.put(l.FirstDatum()->Transformation());
        }
    }
}

class ExactLocations
{
public:
    /// The datums of `set`'s elementary locations made again from `in`
    bool read(In& in, const BinTools_LocationSet& set, std::string& error)
    {
        const auto n = in.get<std::uint32_t>();
        if (static_cast<int>(n) != set.NbLocations()) {
            error = "the locations read here are not the locations sent";
            return false;
        }
        for (int i = 1; i <= set.NbLocations(); ++i) {
            if (!in.get<std::uint8_t>()) {
                continue;
            }
            const gp_Trsf trsf = in.get<gp_Trsf>();
            const TopLoc_Location& l = set.Location(i);
            if (l.IsIdentity() || l.FirstPower() != 1 || !l.NextLocation().IsIdentity()) {
                error = "a location read here is not the elementary one sent";
                return false;
            }
            datums[l.FirstDatum().get()] = new TopLoc_Datum3D(trsf);
        }
        return true;
    }

    /// `l` with every datum the one sent: rebuilt the way TopLoc chains
    /// them, the datum at the head multiplied on the right
    TopLoc_Location exact(const TopLoc_Location& l)
    {
        if (l.IsIdentity()) {
            return l;
        }
        auto done = memo.find(l);
        if (done != memo.end()) {
            return done->second;
        }
        auto d = datums.find(l.FirstDatum().get());
        if (d == datums.end()) {
            throw std::runtime_error("a location of a datum not sent");
        }
        TopLoc_Location res =
            exact(l.NextLocation()) * TopLoc_Location(d->second).Powered(l.FirstPower());
        // The same chain, datum for datum
        TopLoc_Location a = l;
        TopLoc_Location b = res;
        while (!a.IsIdentity() && !b.IsIdentity()) {
            auto m = datums.find(a.FirstDatum().get());
            if (m == datums.end() || m->second != b.FirstDatum()
                || a.FirstPower() != b.FirstPower()) {
                throw std::runtime_error("a location not made again as it was");
            }
            a = a.NextLocation();
            b = b.NextLocation();
        }
        if (!a.IsIdentity() || !b.IsIdentity()) {
            throw std::runtime_error("a location not made again as it was");
        }
        memo.emplace(l, res);
        return res;
    }

    /// Every location of `shape`, and of what its records hold, made exact
    void apply(TopoDS_Shape& shape)
    {
        std::unordered_set<const TopoDS_TShape*> seen;
        relocate(shape, seen);
        shape.Location(exact(shape.Location()), false);
    }

private:
    void relocate(const TopoDS_Shape& s, std::unordered_set<const TopoDS_TShape*>& seen)
    {
        const Handle(TopoDS_TShape)& ts = s.TShape();
        if (!seen.insert(ts.get()).second) {
            return;
        }
        if (auto face = Handle(BRep_TFace)::DownCast(ts)) {
            face->Location(exact(face->Location()));
        }
        else if (auto edge = Handle(BRep_TEdge)::DownCast(ts)) {
            for (CurveReps::Iterator it(edge->ChangeCurves()); it.More(); it.Next()) {
                it.ChangeValue()->Location(exact(it.Value()->Location()));
            }
        }
        else if (auto vertex = Handle(BRep_TVertex)::DownCast(ts)) {
            for (PointReps::Iterator it(vertex->ChangePoints()); it.More(); it.Next()) {
                it.ChangeValue()->Location(exact(it.Value()->Location()));
            }
        }
        TopoDS_Shape parent;
        parent.TShape(ts);
        std::vector<TopoDS_Shape> children;
        bool located = false;
        for (TopoDS_Iterator it(parent, false, false); it.More(); it.Next()) {
            children.push_back(it.Value());
            located = located || !it.Value().Location().IsIdentity();
        }
        for (auto& c : children) {
            relocate(c, seen);
        }
        if (!located) {
            return;
        }
        const bool wasFree = ts->Free();
        ts->Free(true);
        TopoDS_Builder builder;
        for (auto& c : children) {
            builder.Remove(parent, c);
        }
        for (auto& c : children) {
            builder.Add(parent, c.Located(exact(c.Location()), false));
        }
        ts->Free(wasFree);
    }

    std::unordered_map<const TopLoc_Datum3D*, Handle(TopLoc_Datum3D)> datums;
    std::unordered_map<TopLoc_Location, TopLoc_Location> memo;
};

/// The shape writeShape() wrote, its locations exact
bool readShape(In& in, TopoDS_Shape& shape, std::string& error)
{
    const std::string bytes = in.bytes();
    std::istringstream stream(bytes, std::ios::in | std::ios::binary);
    BinTools_ShapeSet set;
    set.SetWithTriangles(true);
    set.Read(stream);
    set.ReadSubs(shape, stream, set.NbShapes());
    ExactLocations exact;
    if (!exact.read(in, set.Locations(), error)) {
        return false;
    }
    exact.apply(shape);
    return true;
}

// --- the mesher, here and in a helper

/// Whether a call meshes its flat faces the fast way: FastFlatFaceMeshing of
/// Preferences/Mod/Part (on by default; register 798), unless the method is
/// chosen -- by the caller, or by OCCT's own CSF_MeshAlgo -- or OCCT's fast
/// mesher is one that goes wrong, when the call is the one it always was. Decided by the caller, whose environment that is,
/// and sent to a helper as it stands.
bool flatFaceMeshingFast(const IMeshTools_Parameters& params)
{
    // The setting lives in the application's preferences; a caller with no
    // application (the pre-mesh's own C++ tests, which make none) gets its
    // default -- asking the preferences there reads a null application.
    const bool setting = App::Application::GetARGC() == 0
        ? PartParams::defaultFastFlatFaceMeshing()
        : PartParams::getFastFlatFaceMeshing();
    return setting
        && Part::isOCCTDelabellaExact()
        && params.MeshAlgo == IMeshTools_MeshAlgoType_DEFAULT
        && OSD_Environment("CSF_MeshAlgo").Value().IsEmpty();
}

#if OCC_VERSION_HEX >= 0x070600
/// Each face's meshing method: a flat face by OCCT's Delabella, many times
/// faster on a face of many holes (a plate of 2300: 9.95 s -> 1.42 s, the
/// same count of triangles); every other face by the usual one. `fails` stands
/// for a fast method that fails every flat face: a test's (Part.meshShape)
class FlatFacesFast: public IMeshTools_MeshAlgoFactory
{
public:
    explicit FlatFacesFast(bool fails)
        : fails(fails)
    {}
    Handle(IMeshTools_MeshAlgo) GetAlgo(const GeomAbs_SurfaceType type,
                                        const IMeshTools_Parameters& params) const override
    {
        if (type != GeomAbs_Plane) {
            return usual->GetAlgo(type, params);
        }
        if (fails) {
            return Handle(IMeshTools_MeshAlgo)();  // the face is marked failed
        }
        return flat->GetAlgo(type, params);
    }

private:
    Handle(IMeshTools_MeshAlgoFactory) usual = new BRepMesh_MeshAlgoFactory();
    Handle(IMeshTools_MeshAlgoFactory) flat = new BRepMesh_DelabellaMeshAlgoFactory();
    bool fails;
};
#endif

#if OCC_VERSION_HEX >= 0x070600
/// Whether the triangles of a flat face cover what its own boundary, as it is
/// discretized, encloses: a hole filled in or a triangle missing shows in the
/// area. True where there is nothing to compare: an edge without its polygon.
bool coversItsBoundary(const TopoDS_Face& face, const Handle(Poly_Triangulation)& mesh,
                       const TopLoc_Location& loc, gp_XYZ normal)
{
    if (!loc.IsIdentity()) {
        normal = gp_Dir(normal).Transformed(loc.Transformation().Inverted()).XYZ();
    }
    const gp_XYZ origin = mesh->Node(1).XYZ();
    const auto at = [&](int node) { return mesh->Node(node).XYZ() - origin; };
    double covered = 0.0;
    for (int i = 1; i <= mesh->NbTriangles(); ++i) {
        int a, b, c;
        mesh->Triangle(i).Get(a, b, c);
        const gp_XYZ p = at(a);
        covered += std::abs((at(b) - p).Crossed(at(c) - p).Dot(normal));
    }
    double enclosed = 0.0;
    for (TopExp_Explorer it(face.Oriented(TopAbs_FORWARD), TopAbs_EDGE); it.More(); it.Next()) {
        const TopoDS_Edge& edge = TopoDS::Edge(it.Current());
        const TopAbs_Orientation way = edge.Orientation();
        if (way != TopAbs_FORWARD && way != TopAbs_REVERSED) {
            continue;
        }
        const Handle(Poly_PolygonOnTriangulation) polygon =
            BRep_Tool::PolygonOnTriangulation(edge, mesh, loc);
        if (polygon.IsNull()) {
            return true;
        }
        double part = 0.0;
        gp_XYZ p = at(polygon->Node(1));
        for (int i = 2; i <= polygon->NbNodes(); ++i) {
            const gp_XYZ q = at(polygon->Node(i));
            part += p.Crossed(q).Dot(normal);
            p = q;
        }
        enclosed += way == TopAbs_REVERSED ? -part : part;
    }
    enclosed = std::abs(enclosed);
    return std::abs(covered - enclosed) <= 1e-6 * std::max(covered, enclosed);
}

/// Takes the face's mesh off it and off its edges
void removeMesh(const TopoDS_Face& face, const Handle(Poly_Triangulation)& mesh,
                const TopLoc_Location& loc)
{
    BRep_Builder builder;
    for (TopExp_Explorer it(face, TopAbs_EDGE); it.More(); it.Next()) {
        builder.UpdateEdge(TopoDS::Edge(it.Current()), Handle(Poly_PolygonOnTriangulation)(),
                           mesh, loc);
    }
    builder.UpdateFace(face, Handle(Poly_Triangulation)());
}
#endif

/** BRepMesh_IncrementalMesh(shape, params), with the flat faces meshed the
 * fast way when `flatFast` says so (flatFaceMeshingFast()). The flat faces it
 * leaves without a mesh, or gives one that does not cover them, are meshed the
 * usual way by a second pass, which meshes only the faces without a mesh fit
 * for `params`: those. Returns how many there were. A mesh the shape came with
 * is not looked at.
 */
long incrementalMesh(const TopoDS_Shape& shape, const IMeshTools_Parameters& params,
                     bool flatFast, FlatFault fault)
{
#if OCC_VERSION_HEX >= 0x070600
    if (!flatFast || params.MeshAlgo != IMeshTools_MeshAlgoType_DEFAULT) {
        BRepMesh_IncrementalMesh(shape, params);
        return 0;
    }
    struct Flat
    {
        TopoDS_Face face;
        gp_XYZ normal;
        Handle(Poly_Triangulation) before;
    };
    std::vector<Flat> flats;
    {
        TopTools_IndexedMapOfShape faces;
        TopExp::MapShapes(shape, TopAbs_FACE, faces);
        for (int i = 1; i <= faces.Extent(); ++i) {
            const TopoDS_Face& face = TopoDS::Face(faces(i));
            TopLoc_Location loc;
            if (BRep_Tool::Surface(face, loc).IsNull()) {
                continue;
            }
            const BRepAdaptor_Surface surface(face, Standard_False);
            if (surface.GetType() == GeomAbs_Plane) {
                flats.push_back({face, surface.Plane().Axis().Direction().XYZ(),
                                 BRep_Tool::Triangulation(face, loc)});
            }
        }
    }

    Handle(BRepMesh_Context) context = new BRepMesh_Context(params.MeshAlgo);
    context->SetFaceDiscret(
        new BRepMesh_FaceDiscret(new FlatFacesFast(fault == FlatFault::Fails)));
    BRepMesh_IncrementalMesh mesher;
    mesher.SetShape(shape);
    mesher.ChangeParameters() = params;
    mesher.Perform(context);

    long again = 0;
    for (const Flat& flat : flats) {
        TopLoc_Location loc;
        const Handle(Poly_Triangulation) mesh = BRep_Tool::Triangulation(flat.face, loc);
        if (mesh.IsNull()) {
            ++again;
            continue;
        }
        if (mesh == flat.before || mesh->NbTriangles() == 0) {
            continue;
        }
        if (fault == FlatFault::Short) {
            const int node = mesh->Triangle(1).Value(1);
            mesh->SetTriangle(1, Poly_Triangle(node, node, node));
        }
        if (!coversItsBoundary(flat.face, mesh, loc, flat.normal)) {
            removeMesh(flat.face, mesh, loc);
            ++again;
        }
    }
    if (again > 0) {
        BRepMesh_IncrementalMesh(shape, params);
    }
    return again;
#else
    (void)flatFast;
    (void)fault;
    BRepMesh_IncrementalMesh(shape, params);
    return 0;
#endif
}

// --- the helper's side

bool meshHandler(const std::string& request, std::string& reply, std::string& error)
{
    In in(request);
    if (in.get<std::uint32_t>() != RequestMagic) {
        error = "not a mesh request";
        return false;
    }
    const IMeshTools_Parameters params = getParams(in);
    const bool crash = in.get<std::uint8_t>() != 0;
    const bool flatFast = in.get<std::uint8_t>() != 0;
    const auto flatFault = static_cast<FlatFault>(in.get<std::uint8_t>());
    if (crash) {
        // As a mesher's own crash would: a fault, not an exception
        volatile int* nowhere = nullptr;
        *nowhere = 1;
    }
    TopoDS_Shape shape;
    if (!readShape(in, shape, error)) {
        return false;
    }
    Topology topo(shape);
    // What each face's resident mesh was made for, as it is there
    if (in.get<std::uint32_t>() != topo.tfaces.size()) {
        error = "the shape read here is not the shape sent";
        return false;
    }
    for (auto& f : topo.tfaces) {
        getMade(in, f->ActiveTriangulation());
    }
    std::vector<Handle(Poly_Triangulation)> before;
    for (auto& f : topo.tfaces) {
        before.push_back(f->ActiveTriangulation());
    }
    std::vector<Handle(Poly_Polygon3D)> before3D;
    for (auto& e : topo.tedges) {
        before3D.push_back(ownPolygon3D(e));
    }

    incrementalMesh(shape, params, flatFast, flatFault);

    Out o;
    o.put(ReplyMagic);
    o.put<std::uint32_t>(static_cast<std::uint32_t>(topo.faces.size()));
    o.put<std::uint32_t>(static_cast<std::uint32_t>(topo.tfaces.size()));
    o.put<std::uint32_t>(static_cast<std::uint32_t>(topo.tedges.size()));
    std::vector<std::uint32_t> changed;
    std::unordered_map<const Poly_Triangulation*, int> installed;
    for (std::size_t i = 0; i < topo.tfaces.size(); ++i) {
        const Handle(Poly_Triangulation)& t = topo.tfaces[i]->ActiveTriangulation();
        if (t != before[i]) {
            changed.push_back(static_cast<std::uint32_t>(i));
            if (!t.IsNull()) {
                installed.emplace(t.get(), static_cast<int>(i));
            }
        }
    }
    o.put<std::uint32_t>(static_cast<std::uint32_t>(changed.size()));
    for (auto i : changed) {
        o.put(i);
        putTriangulation(o, topo.tfaces[i]->ActiveTriangulation());
    }
    // The polygons on the new triangulations, each at the place it was put
    // for: the face met at `k` and its edge met at `j` in it, whose
    // locations give the polygon's (BRep_Builder::UpdateEdge)
    Out polygons;
    std::uint32_t count = 0;
    std::unordered_map<int, std::vector<TopoDS_Edge>> edgesAt;
    for (std::size_t e = 0; e < topo.tedges.size(); ++e) {
        for (CurveReps::Iterator it(topo.tedges[e]->Curves()); it.More(); it.Next()) {
            const Handle(BRep_CurveRepresentation)& rep = it.Value();
            if (!rep->IsPolygonOnTriangulation()) {
                continue;
            }
            auto found = installed.find(rep->Triangulation().get());
            if (found == installed.end()) {
                continue;
            }
            int at = -1;
            int nth = -1;
            for (int k : topo.metAt[found->second]) {
                auto& list = edgesAt[k];
                if (list.empty()) {
                    list = Topology::edgesOf(topo.faces[k]);
                }
                for (std::size_t j = 0; j < list.size() && at < 0; ++j) {
                    if (list[j].TShape() == topo.tedges[e]
                        && rep->Location().IsEqual(
                            topo.faces[k].Location().Predivided(list[j].Location()))) {
                        at = k;
                        nth = static_cast<int>(j);
                    }
                }
                if (at >= 0) {
                    break;
                }
            }
            if (at < 0) {
                error = "a polygon of edge " + std::to_string(e) + " is at no place of its face";
                return false;
            }
            polygons.put<std::uint32_t>(static_cast<std::uint32_t>(at));
            polygons.put<std::uint32_t>(static_cast<std::uint32_t>(nth));
            const bool closed = rep->IsPolygonOnClosedTriangulation();
            polygons.put<std::uint8_t>(closed ? 1 : 0);
            putPolygon(polygons, rep->PolygonOnTriangulation());
            if (closed) {
                putPolygon(polygons, rep->PolygonOnTriangulation2());
            }
            ++count;
        }
    }
    o.put(count);
    o.s.append(polygons.s);
    // An edge on no face: its own polygon
    Out own;
    count = 0;
    for (std::size_t e = 0; e < topo.tedges.size(); ++e) {
        const Handle(Poly_Polygon3D) p = ownPolygon3D(topo.tedges[e]);
        if (p == before3D[e]) {
            continue;
        }
        for (CurveReps::Iterator it(topo.tedges[e]->Curves()); it.More(); it.Next()) {
            if (it.Value()->IsPolygon3D() && !it.Value()->Location().IsIdentity()) {
                error = "the polygon of edge " + std::to_string(e) + " is moved";
                return false;
            }
        }
        own.put<std::uint32_t>(static_cast<std::uint32_t>(e));
        putPolygon3D(own, p);
        ++count;
    }
    o.put(count);
    o.s.append(own.s);
    reply = std::move(o.s);
    return true;
}

[[maybe_unused]] const bool registered = (App::ServiceWorkers::registerKind(Kind, meshHandler), true);

// --- the client's side

/// What the client keeps: never destroyed, as a pre-mesh thread can still
/// be meshing while the process exits
struct ClientState
{
    std::mutex lock;
    MeshServiceInfo stats;
    /// Shapes that killed a helper: never sent again, never meshed here
    std::unordered_set<const TopoDS_TShape*> killers;
    std::vector<Handle(TopoDS_TShape)> killersHeld;
    bool saidFallBack = false;
};

ClientState& client()
{
    static ClientState* state = new ClientState;
    return *state;
}

/// What a helper made, written onto `shape` as the mesher writes it
bool apply(const TopoDS_Shape& shape, const std::string& body, std::string& why, long& faces)
{
    In in(body);
    if (in.get<std::uint32_t>() != ReplyMagic) {
        why = "not a mesh reply";
        return false;
    }
    Topology topo(shape);
    const auto met = in.get<std::uint32_t>();
    const auto nfaces = in.get<std::uint32_t>();
    const auto nedges = in.get<std::uint32_t>();
    if (met != topo.faces.size() || nfaces != topo.tfaces.size()
        || nedges != topo.tedges.size()) {
        why = "the shape read there is not the shape here";
        return false;
    }
    BRep_Builder builder;
    std::unordered_set<const Poly_Triangulation*> dropped;
    std::vector<Handle(Poly_Triangulation)> installed(topo.tfaces.size());
    const auto changed = in.get<std::uint32_t>();
    for (std::uint32_t c = 0; c < changed; ++c) {
        const auto i = in.get<std::uint32_t>();
        if (i >= topo.tfaces.size()) {
            why = "a face out of range";
            return false;
        }
        Handle(Poly_Triangulation) t = getTriangulation(in);
        const Handle(BRep_TFace)& tf = topo.tfaces[i];
        {
            OCCTRepresentationLock guard(tf.get());
            for (NCollection_List<Handle(Poly_Triangulation)>::Iterator it(tf->Triangulations());
                 it.More(); it.Next()) {
                dropped.insert(it.Value().get());
            }
        }
        builder.UpdateFace(topo.faces[topo.metAt[i].front()], t);
        installed[i] = t;
        ++faces;
    }
    if (!dropped.empty()) {
        for (auto& e : topo.tedges) {
            OCCTRepresentationLock guard(e.get());
            CurveReps& reps = e->ChangeCurves();
            bool removed = false;
            for (CurveReps::Iterator it(reps); it.More();) {
                if (it.Value()->IsPolygonOnTriangulation()
                    && dropped.count(it.Value()->Triangulation().get())) {
                    reps.Remove(it);
                    removed = true;
                }
                else {
                    it.Next();
                }
            }
            if (removed) {
                e->Modified(true);
            }
        }
    }
    std::unordered_map<std::uint32_t, std::vector<TopoDS_Edge>> edgesAt;
    const auto polygons = in.get<std::uint32_t>();
    for (std::uint32_t c = 0; c < polygons; ++c) {
        const auto k = in.get<std::uint32_t>();
        const auto j = in.get<std::uint32_t>();
        const bool closed = in.get<std::uint8_t>() != 0;
        Handle(Poly_PolygonOnTriangulation) p1 = getPolygon(in);
        Handle(Poly_PolygonOnTriangulation) p2;
        if (closed) {
            p2 = getPolygon(in);
        }
        if (k >= topo.faces.size()) {
            why = "a face out of range";
            return false;
        }
        auto& list = edgesAt[k];
        if (list.empty()) {
            list = Topology::edgesOf(topo.faces[k]);
        }
        const Handle(Poly_Triangulation)& t = installed[topo.faceRecord[k]];
        if (j >= list.size() || t.IsNull()) {
            why = "a polygon at no place here";
            return false;
        }
        if (closed) {
            builder.UpdateEdge(list[j], p1, p2, t, topo.faces[k].Location());
        }
        else {
            builder.UpdateEdge(list[j], p1, t, topo.faces[k].Location());
        }
    }
    const auto own = in.get<std::uint32_t>();
    for (std::uint32_t c = 0; c < own; ++c) {
        const auto e = in.get<std::uint32_t>();
        Handle(Poly_Polygon3D) p = getPolygon3D(in);
        if (e >= topo.edges.size()) {
            why = "an edge out of range";
            return false;
        }
        builder.UpdateEdge(topo.edges[e], p);
    }
    return true;
}

bool meshHere(const TopoDS_Shape& shape, const IMeshTools_Parameters& params, bool flatFast,
              FlatFault flatFault)
{
    const double began = now();
    const long retried = incrementalMesh(shape, params, flatFast, flatFault);
    std::lock_guard<std::mutex> lock(client().lock);
    ++client().stats.here;
    client().stats.flatRetried += retried;
    client().stats.hereSeconds += now() - began;
    return true;
}

}  // namespace

bool Part::meshInWorker()
{
#if defined(__EMSCRIPTEN__)
    return false;  // a build that runs no processes
#else
    // No application (a test's that never made one): no setting, and no
    // program to start a helper with -- meshed here
    if (App::Application::GetARGC() == 0) {
        return false;
    }
    return App::WorkerParams::getMeshInWorker();
#endif
}

bool Part::meshShape(const TopoDS_Shape& shape, const IMeshTools_Parameters& params,
                     const char* what, const TopoDS_Shape* standsFor, MeshWhere where,
                     bool crashForTest, FlatFault flatFaultForTest)
{
    if (shape.IsNull()) {
        return true;
    }
    // Read once a call: the helper is sent what this call meshes with
    const bool flatFast = flatFaceMeshingFast(params);
    const bool worker = where == MeshWhere::Worker
        || (where == MeshWhere::Setting && meshInWorker());
    {
        std::lock_guard<std::mutex> lock(client().lock);
        ++client().stats.calls[what ? what : "a shape"];
    }
    if (!worker) {
        return meshHere(shape, params, flatFast, flatFaultForTest);
    }
    const std::string name = what ? what : "a shape";
    const TopoDS_Shape& key = standsFor && !standsFor->IsNull() ? *standsFor : shape;
    {
        std::lock_guard<std::mutex> lock(client().lock);
        if (client().killers.count(key.TShape().get())) {
            ++client().stats.refused;
            return false;
        }
    }
    const double began = now();
    Out o;
    o.put(RequestMagic);
    putParams(o, params);
    o.put<std::uint8_t>(crashForTest ? 1 : 0);
    o.put<std::uint8_t>(flatFast ? 1 : 0);
    o.put<std::uint8_t>(static_cast<std::uint8_t>(flatFaultForTest));
    {
        writeShape(o, shape);
        const Topology topo(shape);
        o.put<std::uint32_t>(static_cast<std::uint32_t>(topo.tfaces.size()));
        for (auto& f : topo.tfaces) {
            putMade(o, f->ActiveTriangulation());
        }
    }
    const double written = now();
    const double timeout = App::WorkerParams::getMeshTimeout();
    App::ServiceWorkers::Reply reply = App::ServiceWorkers::call(Kind, "Part", o.s, timeout);
    const double replied = now();
    if (!reply.ok) {
        if (reply.stopped) {
            // The helpers were stopped: the application is leaving. Meshed
            // here instead, this would be a thread inside OCCT as the
            // process goes, which is what the waits at the exit are for --
            // and what the bounded ones there stop the helpers to end
            // (PartGui's stopPreMesh, shutdownMeshLevelWorkers). Nothing is
            // wrong with the shape: not counted against it.
            FC_LOG("meshing " << name << ": " << reply.error << "; not meshed");
            return false;
        }
        if (reply.died) {
            FC_ERR("meshing " << name << ": " << reply.error
                              << "; not meshed, and not meshed here either");
            std::lock_guard<std::mutex> lock(client().lock);
            ++client().stats.died;
            if (client().killers.insert(key.TShape().get()).second) {
                client().killersHeld.push_back(key.TShape());
            }
            return false;
        }
        {
            std::lock_guard<std::mutex> lock(client().lock);
            ++client().stats.fellBack;
            if (!client().saidFallBack) {
                client().saidFallBack = true;
                FC_WARN("meshing in a helper: " << reply.error << "; meshed here instead");
            }
        }
        return meshHere(shape, params, flatFast, flatFaultForTest);
    }
    std::string why;
    long faces = 0;
    bool ok = false;
    try {
        ok = apply(shape, reply.body, why, faces);
    }
    // the kernel's own first: from OCCT 8 Standard_Failure is a
    // std::exception, and caught after it the clause was never reached
    // (MSVC C4286, register 367)
    catch (const Standard_Failure& e) {
        why = e.GetMessageString();
    }
    catch (const std::exception& e) {
        why = e.what();
    }
    const double applied = now();
    {
        std::lock_guard<std::mutex> lock(client().lock);
        ++client().stats.worker;
        client().stats.faces += faces;
        client().stats.seconds += applied - began;
        client().stats.write += written - began;
        client().stats.apply += applied - replied;
        client().stats.helper += reply.handler;
        client().stats.started += reply.started;
        client().stats.sent += o.s.size();
        client().stats.received += reply.body.size();
    }
    if (!ok) {
        FC_WARN("meshing " << name << " in a helper: " << why << "; meshed here instead");
        std::lock_guard<std::mutex> lock(client().lock);
        ++client().stats.fellBack;
    }
    return ok ? true : meshHere(shape, params, flatFast, flatFaultForTest);
}

MeshServiceInfo Part::meshServiceInfo()
{
    std::lock_guard<std::mutex> lock(client().lock);
    return client().stats;
}

// --- the digest

namespace
{

struct Digest
{
    std::uint64_t h = 1469598103934665603ULL;
    void add(const void* p, std::size_t n)
    {
        auto b = static_cast<const unsigned char*>(p);
        for (std::size_t i = 0; i < n; ++i) {
            h = (h ^ b[i]) * 1099511628211ULL;
        }
    }
    template<class T>
    void put(T v)
    {
        add(&v, sizeof(T));
    }
};

}  // namespace

std::string Part::meshDigest(const TopoDS_Shape& shape)
{
    Digest d;
    long faces = 0, triangles = 0, polygons = 0, own = 0;
    for (TopExp_Explorer ex(shape, TopAbs_FACE); ex.More(); ex.Next()) {
        const TopoDS_Face& face = TopoDS::Face(ex.Current());
        TopLoc_Location loc;
        const Handle(Poly_Triangulation)& t = BRep_Tool::Triangulation(face, loc);
        Out o;
        putTriangulation(o, t);
        d.add(o.s.data(), o.s.size());
        if (t.IsNull()) {
            continue;
        }
        ++faces;
        triangles += t->NbTriangles();
        for (TopExp_Explorer ee(face, TopAbs_EDGE); ee.More(); ee.Next()) {
            Out p;
            const Handle(Poly_PolygonOnTriangulation)& poly =
                BRep_Tool::PolygonOnTriangulation(TopoDS::Edge(ee.Current()), t, loc);
            putPolygon(p, poly);
            polygons += poly.IsNull() ? 0 : 1;
            d.add(p.s.data(), p.s.size());
        }
    }
    TopTools_IndexedDataMapOfShapeListOfShape onFaces;
    TopExp::MapShapesAndAncestors(shape, TopAbs_EDGE, TopAbs_FACE, onFaces);
    for (int i = 1; i <= onFaces.Extent(); ++i) {
        if (!onFaces(i).IsEmpty()) {
            continue;
        }
        TopLoc_Location loc;
        const Handle(Poly_Polygon3D)& p = BRep_Tool::Polygon3D(TopoDS::Edge(onFaces.FindKey(i)), loc);
        Out o;
        putPolygon3D(o, p);
        own += p.IsNull() ? 0 : 1;
        d.add(o.s.data(), o.s.size());
    }
    char hex[17];
    std::snprintf(hex, sizeof(hex), "%016llx", static_cast<unsigned long long>(d.h));
    return "faces " + std::to_string(faces) + " triangles " + std::to_string(triangles)
        + " polygons " + std::to_string(polygons) + " free " + std::to_string(own) + " " + hex;
}
