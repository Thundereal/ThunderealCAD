// SPDX-License-Identifier: LGPL-2.1-or-later

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <limits>
#include <memory>
#include <mutex>
#include <numbers>
#include <thread>

#include <BRepAdaptor_Surface.hxx>
#include <BRepAlgoAPI_Cut.hxx>
#include <BRepAlgoAPI_Splitter.hxx>
#include <BRepBuilderAPI_FindPlane.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBndLib.hxx>
#include <BRepBuilderAPI_Copy.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepExtrema_DistShapeShape.hxx>
#include <BRepGProp.hxx>
#include <BRepMesh_IncrementalMesh.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRepTools.hxx>
#include <BRep_Tool.hxx>
#include <BRepPrimAPI_MakePrism.hxx>
#include <Geom_Plane.hxx>
#include <Bnd_Box.hxx>
#include <GProp_GProps.hxx>
#include <GeomLib_IsPlanarSurface.hxx>
#include <Poly_Triangulation.hxx>
#include <ShapeAnalysis_FreeBounds.hxx>
#include <TopExp.hxx>
#include <TopExp_Explorer.hxx>
#include <TopTools_HSequenceOfShape.hxx>
#include <TopTools_IndexedDataMapOfShapeListOfShape.hxx>
#include <TopTools_ListOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Face.hxx>
#include <gp_Ax1.hxx>
#include <gp_Cylinder.hxx>
#include <gp_Mat.hxx>

#include <App/Document.h>
#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Parameter.h>
#include <Base/Rotation.h>
#include <Mod/Part/App/PartFeature.h>
#include <Mod/Part/App/TopoShape.h>

#include "Solver/OpenFoamCase.h"
#include "Solver/Registry.h"
#include "Solver/WallExchange.h"
#include "Study.h"
#ifdef FLUID_WITH_ASSEMBLY
# include <Mod/Assembly/App/AssemblyObject.h>
# include <Mod/Assembly/App/Joint.h>
# include <Mod/Assembly/App/Simulation.h>
# include <Mod/Assembly/App/Solver/Backend.h>
# include <Mod/Assembly/App/Solver/Formula.h>
#endif
#include "StudyPy.h"

using namespace Fluid;

namespace
{
// What the model and the kept results name an object by: its name in the
// study's document, "Document#Object" in another -- a document saved under
// another name still finds its own.
std::string sourceOf(const App::DocumentObject* obj, const App::Document* home)
{
    if (obj->getDocument() == home || !obj->getDocument()) {
        return obj->getNameInDocument();
    }
    return std::string(obj->getDocument()->getName()) + "#" + obj->getNameInDocument();
}

// The object's shape where it stands, which must hold a solid.
// An opening picked by its rim (docs/FluidSimulation.md sec 14.19): the
// edges of one closed flat loop of a part, closed by a lid the study makes
// -- a flat face on the loop, and a solid a tenth of the loop's size thick
// on the side away from the part's faces that meet the rim (a pipe's bore
// meets its end's rim on the pipe's side). face is the lid's, turned to the
// fluid. false when the link names no edges: it is a face, as before.
struct Lid
{
    Part::TopoShape face;
    Part::TopoShape solid;
};

bool lidOf(const App::DocumentObject* asker, const App::PropertyLinkSub& link, Lid& lid)
{
    auto* owner = link.getValue();
    const auto subs = link.getSubValues(false);
    if (!owner || subs.empty()) {
        return false;
    }
    for (const auto& sub : subs) {
        if (!sub.starts_with("Edge")) {
            return false;
        }
    }
    const Part::TopoShape whole = Part::Feature::getTopoShape(owner, nullptr, false);
    Handle(TopTools_HSequenceOfShape) edges = new TopTools_HSequenceOfShape;
    for (const auto& sub : subs) {
        const TopoDS_Shape edge = whole.getSubShape(sub.c_str(), true);
        if (edge.IsNull()) {
            FC_THROWM(Base::ValueError,
                      asker->getFullLabel() << ": " << sub << " of " << owner->getFullLabel()
                                            << " is not an edge of it");
        }
        edges->Append(edge);
    }
    const auto refuse = [&](const char* what) {
        FC_THROWM(Base::ValueError,
                  asker->getFullLabel() << "'s edges of " << owner->getFullLabel() << " " << what
                                        << ": an opening is picked by its rim, one closed flat "
                                           "loop, or by a face of a lid drawn over it");
    };
    Handle(TopTools_HSequenceOfShape) wires;
    ShapeAnalysis_FreeBounds::ConnectEdgesToWires(edges, 1.0e-7, Standard_False, wires);
    if (wires.IsNull() || wires->Length() != 1) {
        refuse("make no one closed flat loop");
    }
    const TopoDS_Wire wire = TopoDS::Wire(wires->Value(1));
    if (!BRep_Tool::IsClosed(wire)) {
        refuse("make no closed flat loop");
    }
    BRepBuilderAPI_FindPlane found(wire, 1.0e-7);
    if (!found.Found()) {
        refuse("make no closed flat loop");
    }
    BRepBuilderAPI_MakeFace made(found.Plane()->Pln(), wire, Standard_True);
    if (!made.IsDone()) {
        refuse("make no closed flat loop");
    }
    TopoDS_Face face = made.Face();
    // its normal, and which side of it the part's faces at the rim lie on
    BRepAdaptor_Surface plane(face);
    gp_Pnt middle;
    gp_Vec du;
    gp_Vec dv;
    plane.D1(0.5 * (plane.FirstUParameter() + plane.LastUParameter()),
             0.5 * (plane.FirstVParameter() + plane.LastVParameter()),
             middle,
             du,
             dv);
    gp_Vec normal = du.Crossed(dv);
    if (face.Orientation() == TopAbs_REVERSED) {
        normal.Reverse();
    }
    normal.Normalize();
    {
        GProp_GProps props;
        BRepGProp::SurfaceProperties(face, props);
        middle = props.CentreOfMass();
    }
    TopTools_IndexedDataMapOfShapeListOfShape meeting;
    TopExp::MapShapesAndAncestors(whole.getShape(), TopAbs_EDGE, TopAbs_FACE, meeting);
    double side = 0.0;
    for (int i = 1; i <= edges->Length(); ++i) {
        const int at = meeting.FindIndex(edges->Value(i));
        if (at == 0) {
            continue;
        }
        for (const auto& met : meeting.FindFromIndex(at)) {
            GProp_GProps props;
            BRepGProp::SurfaceProperties(met, props);
            const double off = gp_Vec(middle, props.CentreOfMass()).Dot(normal);
            // a face in the loop's plane says nothing of the side
            if (std::abs(off) > 1.0e-9) {
                side += off > 0.0 ? props.Mass() : -props.Mass();
            }
        }
    }
    if (side == 0.0) {
        refuse("have no face of the part beside them to tell the fluid's side by");
    }
    // the fluid is on the side the part's faces are: the face turned to
    // it, the lid outward of it
    if (side < 0.0) {
        normal.Reverse();
        face.Reverse();
    }
    Bnd_Box box;
    BRepBndLib::Add(wire, box);
    const double size = std::sqrt(box.SquareExtent());
    BRepPrimAPI_MakePrism prism(face, normal.Reversed() * (0.1 * size));
    if (!prism.IsDone()) {
        refuse("could not be closed by a lid");
    }
    lid.face = Part::TopoShape(face);
    lid.solid = Part::TopoShape(prism.Shape());
    return true;
}

Part::TopoShape solidOf(const App::DocumentObject* obj, const char* role)
{
    Part::TopoShape shape = Part::Feature::getTopoShape(obj);
    if (shape.isNull() || shape.countSubShapes("Solid") == 0) {
        FC_THROWM(Base::ValueError,
                  role << " " << obj->getFullLabel() << " has no solid shape");
    }
    return shape;
}

// mm to m. The triangles are of a copy of the shape: the shape's own are
// the 3D view's, as fine as it last drew them, and a model that took those
// would be another each time they changed -- its results read as stale.
Solver::Surface meshOf(const Part::TopoShape& shape, double accuracy)
{
    std::vector<Base::Vector3d> points;
    std::vector<Data::ComplexGeoData::Facet> facets;
    const Part::TopoShape own(BRepBuilderAPI_Copy(shape.getShape(), false, false).Shape());
    own.getFaces(points, facets, accuracy);
    Solver::Surface surface;
    surface.points.reserve(points.size());
    for (const auto& p : points) {
        surface.points.push_back({p.x * 1.0e-3, p.y * 1.0e-3, p.z * 1.0e-3});
    }
    surface.triangles.reserve(facets.size());
    for (const auto& f : facets) {
        surface.triangles.push_back(
            {static_cast<int>(f.I1), static_cast<int>(f.I2), static_cast<int>(f.I3)});
    }
    return surface;
}

// What a shape of that density weighs and how: mm and kg/mm^3 to the
// model's units.
Solver::MassProps massOf(const Part::TopoShape& shape, double density)
{
    GProp_GProps props;
    BRepGProp::VolumeProperties(shape.getShape(), props);
    // a reversed solid's volume and moments come negative
    const double sign = props.Mass() < 0.0 ? -1.0 : 1.0;
    Solver::MassProps mass;
    mass.mass = sign * props.Mass() * density;
    const gp_Pnt centre = props.CentreOfMass();
    mass.centre = {centre.X() * 1.0e-3, centre.Y() * 1.0e-3, centre.Z() * 1.0e-3};
    // about the centre of mass, per unit density
    const gp_Mat m = props.MatrixOfInertia();
    const double scale = sign * density * 1.0e-6;
    mass.inertia = {m(1, 1) * scale,
                    m(2, 2) * scale,
                    m(3, 3) * scale,
                    m(1, 2) * scale,
                    m(1, 3) * scale,
                    m(2, 3) * scale};
    return mass;
}

// The closed spaces inside the parts: what is left of a box around them
// when they are taken out of it, less the piece that reaches the box.
std::vector<TopoDS_Shape> spacesInside(const std::vector<Part::TopoShape>& parts)
{
    Bnd_Box all;
    TopTools_ListOfShape tools;
    for (const auto& part : parts) {
        BRepBndLib::Add(part.getShape(), all);
        tools.Append(part.getShape());
    }
    std::vector<TopoDS_Shape> spaces;
    if (all.IsVoid()) {
        return spaces;
    }
    double x0 = 0.0, y0 = 0.0, z0 = 0.0, x1 = 0.0, y1 = 0.0, z1 = 0.0;
    all.Get(x0, y0, z0, x1, y1, z1);
    const double margin = 0.1 * std::max({x1 - x0, y1 - y0, z1 - z0, 1.0});
    const gp_Pnt low(x0 - margin, y0 - margin, z0 - margin);
    const gp_Pnt high(x1 + margin, y1 + margin, z1 + margin);
    TopTools_ListOfShape arguments;
    arguments.Append(BRepPrimAPI_MakeBox(low, high).Shape());
    BRepAlgoAPI_Cut cut;
    cut.SetArguments(arguments);
    cut.SetTools(tools);
    cut.Build();
    if (!cut.IsDone()) {
        THROWM(Base::ValueError, "the space inside the walls could not be worked out");
    }
    for (TopExp_Explorer each(cut.Shape(), TopAbs_SOLID); each.More(); each.Next()) {
        Bnd_Box box;
        BRepBndLib::Add(each.Current(), box);
        double a0 = 0.0, b0 = 0.0, c0 = 0.0, a1 = 0.0, b1 = 0.0, c1 = 0.0;
        box.Get(a0, b0, c0, a1, b1, c1);
        // the piece outside the walls is the one the box bounds
        const double reach = 0.5 * margin;
        const bool outside = a0 < low.X() + reach || b0 < low.Y() + reach || c0 < low.Z() + reach
            || a1 > high.X() - reach || b1 > high.Y() - reach || c1 > high.Z() - reach;
        if (!outside) {
            // a copy: its faces are meshed anew, and those the cut left as
            // they were are the walls' own, with the 3D view's triangles
            spaces.push_back(BRepBuilderAPI_Copy(each.Current(), false, false).Shape());
        }
    }
    return spaces;
}

// A face of a space as triangles wound out of the space, mm to m, added to
// the surface under that patch. The space must be meshed already. Returns
// a point inside the face, in mm; false when the face has no triangles.
bool addFace(const TopoDS_Face& face, int patch, Solver::Surface& surface, gp_Pnt& within)
{
    TopLoc_Location location;
    const Handle(Poly_Triangulation) mesh = BRep_Tool::Triangulation(face, location);
    if (mesh.IsNull() || mesh->NbTriangles() == 0) {
        return false;
    }
    const gp_Trsf placed = location.Transformation();
    const int first = static_cast<int>(surface.points.size());
    for (int i = 1; i <= mesh->NbNodes(); ++i) {
        const gp_Pnt p = mesh->Node(i).Transformed(placed);
        surface.points.push_back({p.X() * 1.0e-3, p.Y() * 1.0e-3, p.Z() * 1.0e-3});
    }
    const bool reversed = face.Orientation() == TopAbs_REVERSED;
    double largest = -1.0;
    for (int i = 1; i <= mesh->NbTriangles(); ++i) {
        int a = 0, b = 0, c = 0;
        mesh->Triangle(i).Get(a, b, c);
        if (reversed) {
            std::swap(b, c);
        }
        surface.triangles.push_back({first + a - 1, first + b - 1, first + c - 1});
        surface.patches.push_back(patch);
        const gp_Pnt pa = mesh->Node(a).Transformed(placed);
        const gp_Pnt pb = mesh->Node(b).Transformed(placed);
        const gp_Pnt pc = mesh->Node(c).Transformed(placed);
        const double area = gp_Vec(pa, pb).Crossed(gp_Vec(pa, pc)).Magnitude();
        if (area > largest) {
            largest = area;
            within = gp_Pnt((pa.XYZ() + pb.XYZ() + pc.XYZ()) / 3.0);
        }
    }
    return true;
}

// Which way a flat face looks, from its triangles; false when it has no
// area or is not flat.
bool flatOf(const Solver::Surface& surface, Base::Vector3d& out, bool& hasArea)
{
    out = Base::Vector3d();
    for (const auto& t : surface.triangles) {
        const auto& a = surface.points[static_cast<std::size_t>(t[0])];
        const auto& b = surface.points[static_cast<std::size_t>(t[1])];
        const auto& c = surface.points[static_cast<std::size_t>(t[2])];
        out += (Base::Vector3d(b[0] - a[0], b[1] - a[1], b[2] - a[2]))
                   .Cross(Base::Vector3d(c[0] - a[0], c[1] - a[1], c[2] - a[2]));
    }
    hasArea = out.Length() > 0.0;
    if (!hasArea) {
        return false;
    }
    out.Normalize();
    Solver::Inlet probe;
    probe.surface = surface;
    probe.direction = {out.x, out.y, out.z};
    double area = 0.0;
    double slant = 0.0;
    Solver::Vec3 middle {};
    return Solver::faceOf(probe, area, middle, slant) && slant <= 1.0e-3;
}

Solver::Analysis analysisOf(long chosen)
{
    return chosen == 1 ? Solver::Analysis::Steady
                       : (chosen == 2 ? Solver::Analysis::Unsteady : Solver::Analysis::FreeSurface);
}

const char* statusText(Solver::Status status)
{
    switch (status) {
        case Solver::Status::Ok:
            return "Done";
        case Solver::Status::Unsupported:
            return "Unsupported";
        case Solver::Status::NotFound:
            return "Not found";
        case Solver::Status::Empty:
            return "Nothing to simulate";
        case Solver::Status::Cancelled:
            return "Cancelled";
        default:
            return "Failed";
    }
}

// How fast a turning region or a face that turns goes round, rad/s
// right-handed about its line -- `axis`, a unit vector, through `point`
// (mm), both in the document's coordinates: its Revolutions, or with a
// joint named the joint's (docs/FluidSimulation.md sec 14.37). The joint
// is a Revolute one of an assembly, or the motion giving its speed, an
// Angular one with Control Speed whose formula does not change in time;
// named by itself, the one such motion of it in its document. It turns
// about the same line, within `within` (mm) of it. A motion turns the
// joint's second part against its first; the first turns the other way
// when it is the second that is held to the ground.
double turningOf(const App::DocumentObject* owner,
                 App::DocumentObject* drive,
                 double revolutions,
                 const Base::Vector3d& axis,
                 const Base::Vector3d& point,
                 double within)
{
    if (!drive) {
        return revolutions * 2.0 * std::numbers::pi / 60.0;
    }
#ifndef FLUID_WITH_ASSEMBLY
    (void)axis;
    (void)point;
    (void)within;
    FC_THROWM(Base::ValueError,
              owner->getFullLabel() << " names a joint, and this build has no Assembly "
                                       "module to read it");
#else
    auto* motion = freecad_cast<Assembly::Motion*>(drive);
    auto* joint = freecad_cast<Assembly::Joint*>(motion ? motion->Joint.getValue() : drive);
    if (!joint) {
        FC_THROWM(Base::ValueError,
                  owner->getFullLabel() << "'s Joint is no joint of an assembly, nor a "
                                           "motion of one");
    }
    auto givesSpeed = [](const Assembly::Motion* one) {
        return std::string(one->MotionType.getValueAsString()) == "Angular"
            && std::string(one->Control.getValueAsString()) == "Speed";
    };
    if (motion) {
        if (!givesSpeed(motion)) {
            FC_THROWM(Base::ValueError,
                      owner->getFullLabel()
                          << ": " << motion->getFullLabel()
                          << " gives no turning speed: an Angular motion with Control "
                             "Speed does");
        }
    }
    else {
        int found = 0;
        for (auto* obj : joint->getDocument()->getObjectsOfType<Assembly::Motion>()) {
            if (obj->Joint.getValue() == joint && givesSpeed(obj)) {
                motion = obj;
                ++found;
            }
        }
        if (found != 1) {
            FC_THROWM(Base::ValueError,
                      owner->getFullLabel()
                          << ": " << joint->getFullLabel()
                          << (found == 0 ? " has no motion giving its speed: an Angular "
                                           "motion of it with Control Speed"
                                         : " has more than one motion giving its speed: "
                                           "name the motion meant instead of the joint"));
        }
    }
    if (std::string(joint->JointType.getValueAsString()) != "Revolute") {
        FC_THROWM(Base::ValueError,
                  owner->getFullLabel() << ": " << joint->getFullLabel()
                                        << " is no Revolute joint");
    }
    Assembly::Solver::FormulaError error;
    const auto formula = Assembly::Solver::FormulaTree::parse(motion->Formula.getValue(), &error);
    if (!formula) {
        FC_THROWM(Base::ValueError,
                  owner->getFullLabel() << ": the formula of " << motion->getFullLabel()
                                        << " is not valid: " << error.describe());
    }
    if (formula->dependsOnTime()) {
        FC_THROWM(Base::ValueError,
                  owner->getFullLabel()
                      << ": the speed of " << motion->getFullLabel()
                      << " changes in time, and what turns in the fluid turns at one speed");
    }
    double rate = formula->value(0.0);  // rad/s
    if (!std::isfinite(rate) || rate == 0.0) {
        FC_THROWM(Base::ValueError,
                  owner->getFullLabel() << ": " << motion->getFullLabel()
                                        << " gives no speed: the joint turns, one way or "
                                           "the other");
    }
    auto* assembly = joint->getAssembly();
    if (!assembly) {
        FC_THROWM(Base::ValueError,
                  owner->getFullLabel() << ": " << joint->getFullLabel()
                                        << " is in no assembly");
    }
    auto* first = joint->getComponent(1);
    auto* second = joint->getComponent(2);
    if (second && assembly->isPartGrounded(second) && !(first && assembly->isPartGrounded(first))) {
        rate = -rate;
    }
    const Base::Placement frame = App::GeoFeature::getGlobalPlacement(assembly) * joint->getFrame(1);
    const Base::Vector3d about = frame.getRotation().multVec(Base::Vector3d(0.0, 0.0, 1.0));
    const double same = about.Dot(axis);
    const Base::Vector3d off = frame.getPosition() - point;
    if (std::fabs(same) < 1.0 - 1.0e-6 || (off - axis * off.Dot(axis)).Length() > within) {
        FC_THROWM(Base::ValueError,
                  owner->getFullLabel() << ": " << joint->getFullLabel()
                                        << " turns about another line");
    }
    return same > 0.0 ? rate : -rate;
#endif
}

}  // namespace

// The run in its thread: the frames go straight into the archive.
#ifdef FLUID_WITH_ASSEMBLY
namespace
{
// The fluid's run and an Assembly's simulation together
// (docs/FluidSimulation.md sec 12.9): to the Assembly a source of loads on
// its parts, to the fluid's session the mover of its driven walls. The
// Assembly's bodies in mm, mN and mN mm, a load at a body's frame's origin;
// the fluid's walls in SI, a load at the wall's centre.
struct Together: Assembly::AssemblyObject::PartLoads
{
    Solver::WallExchange exchange;
    Assembly::AssemblyObject* assembly = nullptr;
    App::DocumentObject* simulation = nullptr;
    std::vector<App::DocumentObject*> moved;
    std::vector<Solver::Vec3> centres;  // each wall's, at the start, m
    std::vector<Base::Placement> starts;  // each body's frame then
    bool told = false;

    std::vector<App::DocumentObject*> parts() const override
    {
        return moved;
    }
    double longestPiece() const override
    {
        double stretch = 0.0;
        std::string why;
        return const_cast<Solver::WallExchange&>(exchange).longest(stretch, why) ? stretch : 0.0;
    }
    bool piece(double time,
               double length,
               const std::vector<Assembly::Solver::BodyState>& states,
               std::vector<Assembly::Solver::Wrench>& loads,
               std::string& why) override
    {
        if (starts.empty()) {
            for (const auto& state : states) {
                starts.push_back(state.placement);
            }
        }
        std::vector<Solver::WallState> walls(states.size());
        std::vector<Base::Vector3d> arms(states.size());  // origin to centre, mm
        for (std::size_t k = 0; k < states.size(); ++k) {
            // where every point of the body is, from where it was
            const Base::Placement motion = states[k].placement * starts[k].inverse();
            double q[4];
            motion.getRotation().getValue(q[0], q[1], q[2], q[3]);
            const Base::Vector3d shift = motion.getPosition();
            Base::Vector3d centre;
            motion.multVec(Base::Vector3d(centres[k][0], centres[k][1], centres[k][2]) * 1.0e3,
                           centre);
            arms[k] = centre - states[k].placement.getPosition();
            const Base::Vector3d speed =
                states[k].velocity + states[k].angularVelocity.Cross(arms[k]);
            walls[k].motion.translation = {shift.x * 1.0e-3, shift.y * 1.0e-3, shift.z * 1.0e-3};
            walls[k].motion.rotation = {q[0], q[1], q[2], q[3]};
            walls[k].velocity = {speed.x * 1.0e-3, speed.y * 1.0e-3, speed.z * 1.0e-3};
            walls[k].spin = {states[k].angularVelocity.x,
                             states[k].angularVelocity.y,
                             states[k].angularVelocity.z};
        }
        std::vector<Solver::WallLoad> pushed;
        if (!exchange.piece(time, length, walls, pushed, why) || pushed.size() != states.size()) {
            if (why.empty()) {
                why = "the fluid's run gave no loads";
            }
            return false;
        }
        loads.resize(states.size());
        for (std::size_t k = 0; k < states.size(); ++k) {
            // N to mN; N m about the centre to mN mm about the frame's origin
            const Base::Vector3d force(pushed[k].force[0], pushed[k].force[1], pushed[k].force[2]);
            const Base::Vector3d torque(pushed[k].torque[0],
                                        pushed[k].torque[1],
                                        pushed[k].torque[2]);
            loads[k].force = force * 1.0e3;
            loads[k].torque = torque * 1.0e6 + arms[k].Cross(force * 1.0e3);
        }
        return true;
    }
};
}  // namespace
#endif

struct Study::Run: public Solver::FrameSink
{
    void frame(const Solver::Frame& frame) override
    {
        writer->frame(frame);
        count.store(writer->frames());
        time.store(frame.time);
    }
    void sample(double at, const std::vector<double>& values) override
    {
        writer->sample(at, values);
    }
    void energy(const Solver::Energy& energy) override
    {
        writer->energy(energy);
    }
    void residualFields(const std::vector<std::string>& fields,
                        const std::vector<double>& marks) override
    {
        writer->residualFields(fields, marks);
        const std::lock_guard<std::mutex> hold(residualLock);
        live.fields = fields;
        live.marks = marks;
        live.marks.resize(fields.size(), std::numeric_limits<double>::quiet_NaN());
    }
    void residuals(double step, const std::vector<double>& values) override
    {
        writer->residuals(step, values);
        const std::lock_guard<std::mutex> hold(residualLock);
        live.rows.push_back(step);
        for (std::size_t k = 0; k < live.fields.size(); ++k) {
            live.rows.push_back(k < values.size() ? values[k]
                                                  : std::numeric_limits<double>::quiet_NaN());
        }
    }
    bool cancelled() const override
    {
        return cancel.load();
    }
    void body()
    {
        try {
            status = session->prepare(model, why);
            if (status == Solver::Status::Ok) {
                status = session->run(*this, why);
            }
            // a steady flow stops when it has settled: short of its steps
            index.settled = index.steady && status == Solver::Status::Ok
                && writer->lastTime() < model.iterations;
            // an inlet given by its pressure lets in what the flow takes:
            // its Reynolds number is of what came in at the last frame
            if (status == Solver::Status::Ok) {
                const auto last = writer->lastOpenings();
                Solver::Model measured = model;
                bool any = false;
                for (std::size_t i = 0; i < measured.inlets.size() && i < last.size(); ++i) {
                    if (measured.inlets[i].by != Solver::InletBy::Pressure) {
                        continue;
                    }
                    const double area = Solver::patchAreas(measured.domain, i + 2)[i + 1];
                    measured.inlets[i].speed = area > 0.0 ? last[i].flow / area : 0.0;
                    any = true;
                }
                if (any) {
                    index.reynolds = 0.0;
                    for (std::size_t i = 0; i < measured.inlets.size(); ++i) {
                        index.reynolds = std::max(index.reynolds, Solver::reynolds(measured, i));
                    }
                }
            }
            writer->close(index);
        }
        catch (const Base::Exception& e) {
            status = Solver::Status::Failed;
            why = e.what();
        }
        catch (const std::exception& e) {
            status = Solver::Status::Failed;
            why = e.what();
        }
#ifdef FLUID_WITH_ASSEMBLY
        // whatever way it ended: the mechanism may be waiting for it
        if (together) {
            together->exchange.ended(why);
        }
#endif
        done.store(true);
    }

#ifdef FLUID_WITH_ASSEMBLY
    std::unique_ptr<Together> together;
#endif

    std::unique_ptr<Solver::Session> session;
    Solver::Model model;
    std::unique_ptr<ArchiveWriter> writer;
    ResultsIndex index;
    std::string path;
    std::thread thread;
    std::atomic<bool> cancel {false};
    std::atomic<bool> done {false};
    std::atomic<std::size_t> count {0};
    std::atomic<double> time {0.0};
    // what the panel draws as the run goes, under the lock
    mutable std::mutex residualLock;
    Study::Residuals live;
    Solver::Status status = Solver::Status::Failed;
    std::string why;
};

// ================================ Study ================================

PROPERTY_SOURCE_WITH_EXTENSIONS(Fluid::Study, App::DocumentObject)

const char* Study::AnalysisEnums[] = {"Free surface", "Steady flow", "Flow in time", nullptr};
const char* Study::TurbulenceEnums[] = {"Laminar", "k-omega SST", nullptr};

Study::Study()
{
    GroupExtension::initExtension(this);

    ADD_PROPERTY_TYPE(Walls, (nullptr), "Study", App::Prop_None,
                      "The parts the fluid cannot pass");
    ADD_PROPERTY_TYPE(Analysis, (0L), "Study", App::Prop_None,
                      "A liquid under the air, from how it stands at the start; or one "
                      "fluid filling the closed space inside the walls, from its inlets "
                      "to its outlets, as it settles to; or that fluid in that space "
                      "from rest, through time");
    Analysis.setEnums(AnalysisEnums);
    ADD_PROPERTY_TYPE(Slides, (nullptr), "Study", App::Prop_None,
                      "Of a fluid that fills its space: the faces of the walls it slides "
                      "along, held by nothing, and does not pass");
    ADD_PROPERTY_TYPE(Iterations, (2000), "Study", App::Prop_None,
                      "A steady flow's: how many steps it is given to settle in, at most");
    ADD_PROPERTY_TYPE(Turbulence, (0L), "Study", App::Prop_None,
                      "A steady flow's or one's through time: in layers, with no eddies "
                      "modelled; or turbulent, its "
                      "eddies had by their mean effect (Menter's k-omega SST model, the "
                      "walls by wall functions)");
    Turbulence.setEnums(TurbulenceEnums);
    ADD_PROPERTY_TYPE(WallLayers, (false), "Study", App::Prop_None,
                      "A turbulent steady flow's: layers of thin cells at the walls, the "
                      "first a third of a wall unit thick, so that the flow at the wall is "
                      "resolved rather than taken by wall functions -- for walls whose cells "
                      "are too fine for those. The run is some ten times longer");
    ADD_PROPERTY_TYPE(TimeEnd, (1.0), "Study", App::Prop_None, "How long the run is");
    ADD_PROPERTY_TYPE(TimeMost, (0.0), "Study", App::Prop_None,
                      "A flow through time's: past its end the run goes on while a "
                      "monitor still changes -- the flow not yet come to its cycle, or "
                      "to rest -- to this time at most. 0, or not over the end: the run "
                      "ends at its end");
    ADD_PROPERTY_TYPE(OutputInterval, (1.0e-2), "Study", App::Prop_None,
                      "The time between the frames the run keeps");
    ADD_PROPERTY_TYPE(Heat, (false), "Study", App::Prop_None,
                      "Of a fluid that fills its space: its heat is followed -- its "
                      "temperature carried by the flow and conducted. The flow is not "
                      "changed by it: warm fluid does not rise");
    ADD_PROPERTY_TYPE(Temperature, (293.15), "Study", App::Prop_None,
                      "The temperature the fluid has at the start");
    ADD_PROPERTY_TYPE(Conductivity, (598.0), "Study", App::Prop_None,
                      "How well the fluid conducts heat. Water's at 20 C");
    ADD_PROPERTY_TYPE(SpecificHeat, (4182.0e6), "Study", App::Prop_None,
                      "The heat a kilogram of the fluid takes to warm by a kelvin. Water's "
                      "at 20 C");
    ADD_PROPERTY_TYPE(Buoyancy, (false), "Study", App::Prop_None,
                      "Of a study that follows the fluid's heat: its warmth changes its "
                      "weight -- warmer than it starts it is lighter and rises against "
                      "Gravity, cooler it sinks -- and so the flow");
    ADD_PROPERTY_TYPE(Expansion, (2.07e-4), "Study", App::Prop_None,
                      "The share of its volume a kelvin swells the fluid by. Water's at 20 C");
    ADD_PROPERTY_TYPE(Density, (998.2e-9), "Study", App::Prop_None,
                      "The fluid's density, of a study with neither an inlet nor a moving "
                      "wall to say it: one whose fluid is moved by its warmth alone");
    ADD_PROPERTY_TYPE(Viscosity, (1.002e-6), "Study", App::Prop_None,
                      "The fluid's dynamic viscosity, of such a study");
    ADD_PROPERTY_TYPE(Gravity, (Base::Vector3d(0.0, 0.0, -9806.65)), "Study", App::Prop_None,
                      "Gravity, in the document's coordinates, mm/s^2");
    ADD_PROPERTY_TYPE(Resolution, (0.0), "Study", App::Prop_None,
                      "The size of what is to be resolved: the spacing of particles, or the "
                      "base size of cells. 0: a twentieth of the fluid's smallest side");
    ADD_PROPERTY_TYPE(OpenTop, (true), "Study", App::Prop_None,
                      "The space is the box around the walls and the fluid. Its side "
                      "against gravity is open to the air, and what leaves through it is "
                      "gone; or it is closed like the others");
    ADD_PROPERTY_TYPE(OpenSides, (false), "Study", App::Prop_None,
                      "The space's other sides are open as well, the one gravity points "
                      "to with them: what leaves the space anywhere is gone");
    ADD_PROPERTY_TYPE(Mechanism, (nullptr), "Study", App::Prop_None,
                      "An Assembly's simulation the study runs together with: the parts "
                      "the fluid moves are then that mechanism's, moved with its joints "
                      "under the fluid's push");
    ADD_PROPERTY_TYPE(Backend, (""), "Study", App::Prop_None,
                      "The solver the study runs on, by name; empty: the first that can run "
                      "on this machine");
    ADD_PROPERTY_TYPE(Results, (nullptr), "Results", App::Prop_Hidden,
                      "The last run's results, as they are kept in the document");
    ADD_PROPERTY_TYPE(Status, (""), "Results",
                      static_cast<App::PropertyType>(App::Prop_ReadOnly | App::Prop_Output),
                      "How the last run ended");
}

Study::~Study()
{
    if (active) {
        active->cancel.store(true);
        if (active->thread.joinable()) {
            active->thread.join();
        }
    }
}

PyObject* Study::getPyObject()
{
    if (PythonObject.is(Py::_None())) {
        // ref counter is set to 1
        PythonObject = Py::Object(new StudyPy(this), true);
    }
    return Py::new_reference_to(PythonObject);
}

void Study::unsetupObject()
{
    if (active) {
        std::string why;
        cancel();
        finish(why);
    }
    App::DocumentObject::unsetupObject();
}

void Study::onChanged(const App::Property* prop)
{
    if (prop == &Results) {
        reader.reset();
        readerPath.clear();
    }
    App::DocumentObject::onChanged(prop);
}

Solver::Model Study::buildModel() const
{
    Solver::Model model;
    const Base::Vector3d g = Gravity.getValue();
    model.gravity = {g.x * 1.0e-3, g.y * 1.0e-3, g.z * 1.0e-3};
    model.timeEnd = TimeEnd.getValue();
    model.timeMost = TimeMost.getValue();
    model.outputInterval = OutputInterval.getValue();
    // the side gravity points away from most: the top
    const std::size_t axis = std::abs(g.x) >= std::abs(g.y) && std::abs(g.x) >= std::abs(g.z)
        ? 0
        : (std::abs(g.y) >= std::abs(g.z) ? 1 : 2);
    const std::size_t top = 2 * axis + (model.gravity[axis] < 0.0 ? 1 : 0);
    for (std::size_t side = 0; side < 6; ++side) {
        // without gravity no side is the top: they are all the others
        const bool isTop = g.Length() > 0.0 && side == top;
        model.space.open[side] = isTop ? OpenTop.getValue() : OpenSides.getValue();
    }

    // The shapes first: the resolution left to us comes from the fluid's box
    struct Taken
    {
        const App::DocumentObject* source;
        Part::TopoShape shape;
        Solver::Material material;
        double density = 0.0;  // of a part the fluid moves, kg/mm^3
    };
    std::vector<Taken> walls;
    std::vector<Taken> fluids;
    // what comes in: the object that says so, the face, and what it
    // gives -- an inlet's, or a free stream's
    struct Fed
    {
        const App::DocumentObject* source;
        Part::TopoShape face;
        Solver::Inlet given;
        bool reversed = false;
        // when it has a length, the way the fluid comes in, not square to
        // the face: a free stream's that leans across its box
        Base::Vector3d way {0.0, 0.0, 0.0};
    };
    std::vector<Fed> inlets;
    struct Let
    {
        const App::DocumentObject* source;
        Part::TopoShape face;
        double pressure = 0.0;  // Pa
    };
    std::vector<Let> outlets;
    struct Moved
    {
        const MovingWall* source;
        Part::TopoShape face;
    };
    std::vector<Moved> moving;
    std::vector<const TurningRegion*> turning;
    struct Heated
    {
        const HeatedWall* source;
        const App::DocumentObject* part;
        std::vector<TopoDS_Shape> faces;  // none: all of the part
    };
    std::vector<Heated> heated;
    // the walls that are solid parts the heat goes through
    struct Conducting
    {
        const SolidPart* source;
        const App::DocumentObject* part;
        TopoDS_Shape shape;
    };
    std::vector<Conducting> conducting;
    // the fluid's space as a shape, and how fine its flat pieces are, mm
    TopoDS_Shape fluidSpace;
    double fluidFine = 0.0;
    // the heated wall each moving wall's face is one of too (-1: none)
    std::vector<int> alsoHeated;
    // a fluid streaming past the walls: the box the study makes about
    // them, its sides the fluid slides along, and the walls' smallest side
    const FreeStream* stream = nullptr;
    std::vector<Base::BoundBox3d> streamWake;  // where the cells stay finer downstream, mm
    std::vector<TopoDS_Shape> streamSides;
    double streamSmallest = 0.0;
    double streamThickness = 0.0;  // of a flat one: the walls' along that axis, mm
    // one fluid filling the space inside the walls: settled, or through time
    const bool steady = Analysis.getValue() != 0;
    // What fills its space is one fluid, said by each inlet, stream, moving
    // wall and turning region: the first's is the case's (liquidOf), so
    // another's that differs would be left out without a word
    const App::DocumentObject* fluidBy = nullptr;
    Solver::Material fluidGiven;
    const auto oneFluid = [&](const App::DocumentObject* by, const Solver::Material& given) {
        if (!steady) {
            return;
        }
        if (!fluidBy) {
            fluidBy = by;
            fluidGiven = given;
            return;
        }
        const auto differs = [](double one, double other) {
            return std::fabs(one - other) > 1.0e-9 * std::max(std::fabs(one), std::fabs(other));
        };
        if (differs(given.density, fluidGiven.density)
            || differs(given.viscosity, fluidGiven.viscosity)) {
            FC_THROWM(Base::ValueError,
                      by->getFullLabel()
                          << " is of a fluid of another density or viscosity than "
                          << fluidBy->getFullLabel() << "'s: one fluid fills the space");
        }
    };
    model.analysis = analysisOf(Analysis.getValue());
    model.iterations = static_cast<int>(Iterations.getValue());
    model.turbulence = steady && Turbulence.getValue() == 1 ? Solver::Turbulence::KOmegaSST
                                                            : Solver::Turbulence::Laminar;
    model.wallLayers = model.turbulence != Solver::Turbulence::Laminar && WallLayers.getValue();
    // The one face a link names, where it stands.
    const auto faceOf = [](const App::DocumentObject* asker, const App::PropertyLinkSub& link) {
        auto* owner = link.getValue();
        const auto& subs = link.getSubValues();
        if (!owner || subs.size() != 1) {
            FC_THROWM(Base::ValueError, asker->getFullLabel() << " has no face, or several");
        }
        Part::TopoShape face = Part::Feature::getTopoShape(owner, subs.front().c_str(), true);
        if (face.isNull() || face.countSubShapes("Face") != 1) {
            FC_THROWM(Base::ValueError,
                      asker->getFullLabel() << ": " << subs.front() << " of "
                                            << owner->getFullLabel() << " is not a face");
        }
        return face;
    };
    struct Asked
    {
        const Monitor* source;
        const App::DocumentObject* part;
    };
    std::vector<Asked> forces;
    const int pushedMark = 1 << 20;
    const int movingMark = 1 << 21;
    const int heatedMark = 1 << 22;
    const int solidMark = 1 << 23;
    model.heat = steady && Heat.getValue();
    model.buoyancy = model.heat && Buoyancy.getValue();
    model.filling = {Density.getValue() * 1.0e9, Viscosity.getValue() * 1.0e3};
    model.temperature = Temperature.getValue();
    Base::BoundBox3d space;
    double smallest = 0.0;
    for (auto* wall : Walls.getValues()) {
        if (wall) {
            walls.push_back({wall, solidOf(wall, "the wall"), {}});
            space.Add(walls.back().shape.getBoundBox());
        }
    }
    for (auto* child : Group.getValues()) {
        if (steady && (freecad_cast<InitialFluid*>(child) || freecad_cast<FreeBody*>(child))) {
            FC_THROWM(Base::ValueError,
                      child->getFullLabel() << " is of a free surface's study: here "
                                               "the fluid fills the space inside the "
                                               "walls, and moves no part");
        }
        if (auto* fluid = freecad_cast<InitialFluid*>(child)) {
            auto* volume = fluid->Volume.getValue();
            if (!volume) {
                FC_THROWM(Base::ValueError, fluid->getFullLabel() << " has no volume");
            }
            // kg/mm^3 and kg/(mm s), the document's units
            Solver::Material material {fluid->Density.getValue() * 1.0e9,
                                       fluid->Viscosity.getValue() * 1.0e3};
            fluids.push_back({fluid, solidOf(volume, "the fluid volume"), material});
            const Base::BoundBox3d box = fluids.back().shape.getBoundBox();
            space.Add(box);
            const double side = std::min({box.LengthX(), box.LengthY(), box.LengthZ()});
            smallest = smallest == 0.0 ? side : std::min(smallest, side);
        }
        else if (auto* body = freecad_cast<FreeBody*>(child)) {
            auto* part = body->Part.getValue();
            if (!part) {
                FC_THROWM(Base::ValueError, body->getFullLabel() << " has no part");
            }
            for (const auto& wall : walls) {
                if (wall.source == part) {
                    FC_THROWM(Base::ValueError,
                              part->getFullLabel() << " is a wall of the study and "
                                                   << body->getFullLabel()
                                                   << "'s part: it is held, or it is moved");
                }
            }
            if (!(body->Density.getValue() > 0.0)) {
                FC_THROWM(Base::ValueError,
                          body->getFullLabel() << " has no density: what the fluid moves "
                                                  "has to weigh something");
            }
            // named by its part: that is what the results move
            walls.push_back({part, solidOf(part, "the part"), {}, body->Density.getValue()});
            space.Add(walls.back().shape.getBoundBox());
        }
        else if (auto* inlet = freecad_cast<Inlet*>(child)) {
            // a lid the study makes is of a fluid that fills its space: a
            // free surface's inlet is a face of a part
            Lid lid;
            const bool rim = steady && lidOf(inlet, inlet->Face, lid);
            if (rim) {
                walls.push_back({inlet, lid.solid, {}});
                space.Add(lid.solid.getBoundBox());
            }
            Part::TopoShape face = rim ? lid.face : faceOf(inlet, inlet->Face);
            switch (inlet->Given.getValue()) {
                case 1:
                    if (!(inlet->FlowRate.getValue() > 0.0)) {
                        FC_THROWM(Base::ValueError,
                                  inlet->getFullLabel() << " has no flow rate: more than "
                                                           "nothing comes in");
                    }
                    break;
                case 2:
                    if (!steady) {
                        FC_THROWM(Base::ValueError,
                                  inlet->getFullLabel()
                                      << " is given by its pressure: that is of a fluid that "
                                         "fills its space, not of a free surface");
                    }
                    // (a fluid whose warmth changes its weight is drawn in
                    // by that alone: a chimney's draft, sec 14.33)
                    if (!(inlet->Pressure.getValue() > 0.0)
                        && !(Buoyancy.getValue() && inlet->Pressure.getValue() == 0.0)) {
                        FC_THROWM(Base::ValueError,
                                  inlet->getFullLabel()
                                      << " has no pressure: the fluid is pushed in by more "
                                         "than the surroundings'");
                    }
                    break;
                default:
                    if (!(inlet->Velocity.getValue() > 0.0)) {
                        FC_THROWM(Base::ValueError,
                                  inlet->getFullLabel() << " has no speed: the fluid comes in "
                                                           "at more than nothing");
                    }
            }
            Solver::Inlet given;
            given.speed = inlet->Velocity.getValue() * 1.0e-3;
            given.material = {inlet->Density.getValue() * 1.0e9,
                              inlet->Viscosity.getValue() * 1.0e3};
            oneFluid(inlet, given.material);
            given.start = inlet->StartTime.getValue();
            given.end = inlet->EndTime.getValue();
            given.temperature = inlet->Temperature.getValue();
            switch (inlet->Given.getValue()) {
                case 1:
                    given.by = Solver::InletBy::FlowRate;
                    given.flowRate = inlet->FlowRate.getValue() * 1.0e-9;  // m^3/s
                    break;
                case 2:
                    given.by = Solver::InletBy::Pressure;
                    given.pressure = inlet->Pressure.getValue() * 1.0e3;  // Pa
                    // the most it could make, for what needs a speed before
                    // the run
                    given.speed = std::sqrt(2.0 * given.pressure / given.material.density);
                    break;
                default:
                    break;
            }
            inlets.push_back({inlet, face, given, inlet->Reversed.getValue()});
            space.Add(face.getBoundBox());
        }
        else if (auto* outlet = freecad_cast<Outlet*>(child)) {
            if (!steady) {
                FC_THROWM(Base::ValueError,
                          outlet->getFullLabel() << " is of a study whose fluid fills its "
                                                    "space: a free surface's fluid leaves "
                                                    "by the open sides of its space");
            }
            // kPa, the document's unit
            const double pressure = outlet->Pressure.getValue() * 1.0e3;
            Lid lid;
            if (lidOf(outlet, outlet->Face, lid)) {
                walls.push_back({outlet, lid.solid, {}});
                space.Add(lid.solid.getBoundBox());
                outlets.push_back({outlet, lid.face, pressure});
            }
            else {
                outlets.push_back({outlet, faceOf(outlet, outlet->Face), pressure});
            }
        }
        else if (auto* wall = freecad_cast<MovingWall*>(child)) {
            if (!steady) {
                FC_THROWM(Base::ValueError,
                          wall->getFullLabel() << " is of a study whose fluid fills its "
                                                  "space: a free surface's walls stand still");
            }
            if (wall->Turns.getValue()) {
                if (!wall->Joint.getValue() && wall->Revolutions.getValue() == 0.0) {
                    FC_THROWM(Base::ValueError,
                              wall->getFullLabel() << " has no revolutions: the face "
                                                      "turns, one way or the other");
                }
            }
            else if (!(wall->Speed.getValue() > 0.0)) {
                FC_THROWM(Base::ValueError,
                          wall->getFullLabel() << " has no speed: the face moves at more "
                                                  "than nothing");
            }
            moving.push_back({wall, faceOf(wall, wall->Face)});
        }
        else if (auto* region = freecad_cast<TurningRegion*>(child)) {
            if (!steady) {
                FC_THROWM(Base::ValueError,
                          region->getFullLabel() << " is of a study whose fluid fills its "
                                                    "space: a free surface has no turning "
                                                    "region");
            }
            if (Solver::OpenFoam::solvesHeat(model)) {
                FC_THROWM(Base::ValueError,
                          region->getFullLabel()
                              << ": a turning region is not run yet in a flow whose warmth "
                                 "changes the fluid's weight, or whose heat is followed "
                                 "with its eddies modelled");
            }
            if (!region->Region.getValue()) {
                FC_THROWM(Base::ValueError, region->getFullLabel() << " has no part");
            }
            if (!region->Joint.getValue() && region->Revolutions.getValue() == 0.0) {
                FC_THROWM(Base::ValueError,
                          region->getFullLabel() << " has no revolutions: the region turns, "
                                                    "one way or the other");
            }
            turning.push_back(region);
        }
        else if (auto* solid = freecad_cast<SolidPart*>(child)) {
            if (!model.heat) {
                FC_THROWM(Base::ValueError,
                          solid->getFullLabel() << " is of a study that follows the fluid's "
                                                   "heat: of a fluid that fills its space, "
                                                   "with Heat on");
            }
            if (!solid->Part.getValue()) {
                FC_THROWM(Base::ValueError, solid->getFullLabel() << " has no part");
            }
            if (!(solid->Conductivity.getValue() > 0.0)) {
                FC_THROWM(Base::ValueError,
                          solid->getFullLabel() << " conducts no heat: its conductivity "
                                                   "must be more than nothing");
            }
            for (const auto& other : conducting) {
                if (other.part == solid->Part.getValue()) {
                    FC_THROWM(Base::ValueError,
                              other.source->getFullLabel()
                                  << " and " << solid->getFullLabel()
                                  << " are of the same part: "
                                  << other.part->getFullLabel());
                }
            }
            conducting.push_back({solid, solid->Part.getValue(), {}});
        }
        else if (auto* warm = freecad_cast<HeatedWall*>(child)) {
            if (!model.heat) {
                FC_THROWM(Base::ValueError,
                          warm->getFullLabel() << " is of a study that follows the fluid's "
                                                  "heat: of a fluid that fills its space, "
                                                  "with Heat on");
            }
            auto* owner = warm->Faces.getValue();
            if (!owner) {
                FC_THROWM(Base::ValueError, warm->getFullLabel() << " has no part");
            }
            if (warm->Given.getValue() == 0 && !(warm->Temperature.getValue() > 0.0)) {
                FC_THROWM(Base::ValueError,
                          warm->getFullLabel() << " has no temperature: it is held at more "
                                                  "than absolute zero");
            }
            Heated one {warm, owner, {}};
            for (const auto& sub : warm->Faces.getSubValues()) {
                if (sub.empty()) {
                    continue;
                }
                Part::TopoShape face = Part::Feature::getTopoShape(owner, sub.c_str(), true);
                if (face.isNull() || face.countSubShapes("Face") != 1) {
                    FC_THROWM(Base::ValueError,
                              warm->getFullLabel() << ": " << sub << " of "
                                                   << owner->getFullLabel()
                                                   << " is not a face");
                }
                one.faces.push_back(face.getShape());
            }
            // A face two heated walls name would be the first's, and the
            // other's temperature or heat left out without a word
            for (const auto& other : heated) {
                if (other.part != owner) {
                    continue;
                }
                const auto& mine = warm->Faces.getSubValues();
                const auto& theirs = other.source->Faces.getSubValues();
                const bool shared = one.faces.empty() || other.faces.empty()
                    || std::ranges::any_of(mine, [&](const std::string& sub) {
                           return !sub.empty() && std::ranges::count(theirs, sub) > 0;
                       });
                if (shared) {
                    FC_THROWM(Base::ValueError,
                              warm->getFullLabel()
                                  << " and " << other.source->getFullLabel()
                                  << " heat the same face of " << owner->getFullLabel()
                                  << ": a face is heated one way");
                }
            }
            heated.push_back(one);
        }
        else if (auto* given = freecad_cast<FreeStream*>(child)) {
            if (stream) {
                FC_THROWM(Base::ValueError,
                          given->getFullLabel() << " is a second free stream: a study has one");
            }
            stream = given;
        }
        else if (auto* monitor = freecad_cast<Monitor*>(child)) {
            if (monitor->Kind.getValue() == 3) {
                if (!model.heat) {
                    FC_THROWM(Base::ValueError,
                              monitor->getFullLabel()
                                  << " reports a temperature: that is of a study that "
                                     "follows the fluid's heat -- of a fluid that fills "
                                     "its space, with Heat on");
                }
                const Base::Vector3d at = monitor->Point.getValue();
                model.monitors.push_back({sourceOf(monitor, getDocument()),
                                          Solver::MonitorKind::Temperature,
                                          {at.x * 1.0e-3, at.y * 1.0e-3, at.z * 1.0e-3}});
                continue;
            }
            if (monitor->Kind.getValue() == 2 || monitor->Kind.getValue() == 4) {
                const bool torque = monitor->Kind.getValue() == 4;
                if (torque && !steady) {
                    FC_THROWM(Base::ValueError,
                              monitor->getFullLabel()
                                  << " reports a torque: that is of a fluid that fills "
                                     "its space, not of a free surface");
                }
                if (!monitor->Part.getValue()) {
                    FC_THROWM(Base::ValueError,
                              monitor->getFullLabel()
                                  << " has no part to report the "
                                  << (torque ? "torque" : "force") << " on");
                }
                if (!(monitor->Direction.getValue().Length() > 0.0)) {
                    FC_THROWM(Base::ValueError,
                              monitor->getFullLabel()
                                  << (torque ? " has no axis to take the torque about"
                                             : " has no direction to take the force along"));
                }
                // which wall it is, once they all are known
                forces.push_back({monitor, monitor->Part.getValue()});
                model.monitors.push_back({sourceOf(monitor, getDocument()),
                                          torque ? Solver::MonitorKind::Torque
                                                 : Solver::MonitorKind::Force,
                                          {}});
                Base::Vector3d along = monitor->Direction.getValue();
                along.Normalize();
                model.monitors.back().direction = {along.x, along.y, along.z};
                if (torque) {
                    // a point of the axis
                    const Base::Vector3d at = monitor->Point.getValue();
                    model.monitors.back().point = {at.x * 1.0e-3, at.y * 1.0e-3, at.z * 1.0e-3};
                }
                continue;
            }
            const Base::Vector3d p = monitor->Point.getValue();
            model.monitors.push_back({sourceOf(monitor, getDocument()),
                                      monitor->Kind.getValue() == 1 ? Solver::MonitorKind::Pressure
                                                                    : Solver::MonitorKind::Height,
                                      {p.x * 1.0e-3, p.y * 1.0e-3, p.z * 1.0e-3}});
        }
    }
    if (stream) {
        if (!steady) {
            FC_THROWM(Base::ValueError,
                      stream->getFullLabel() << " is of a study whose fluid fills its space: a "
                                                "free surface's fluid is where it is put");
        }
        if (!inlets.empty() || !outlets.empty()) {
            FC_THROWM(Base::ValueError,
                      stream->getFullLabel() << "'s study has openings of its own: a free "
                                                "stream comes in and leaves by the box it "
                                                "makes");
        }
        Base::Vector3d way = stream->Direction.getValue();
        if (!(way.Length() > 0.0)) {
            FC_THROWM(Base::ValueError, stream->getFullLabel() << " has no direction");
        }
        way.Normalize();
        // the axis it streams along most: the box reaches up and down the
        // stream along that one. Leaning across another, the stream comes
        // in by the box's face on that side too and leaves by the one
        // opposite (docs/FluidSimulation.md sec 14.25)
        int axis = 0;
        for (int i = 1; i < 3; ++i) {
            if (std::abs(way[i]) > std::abs(way[axis]) + 1.0e-9) {
                axis = i;
            }
        }
        for (int i = 0; i < 3; ++i) {
            if (std::abs(way[i]) < 1.0e-9) {
                way[i] = 0.0;
            }
        }
        way.Normalize();
        if (!(stream->Speed.getValue() > 0.0)) {
            FC_THROWM(Base::ValueError,
                      stream->getFullLabel() << " has no speed: the fluid streams at more "
                                                "than nothing");
        }
        Base::BoundBox3d past;
        for (const auto& wall : walls) {
            past.Add(wall.shape.getBoundBox());
        }
        if (!past.IsValid()) {
            FC_THROWM(Base::ValueError,
                      stream->getFullLabel() << " has nothing to stream past: the study has no "
                                                "walls");
        }
        // a flow in a plane: the box as thick as the walls along that axis
        // and no thicker, and the walls' size theirs in the plane
        const int flat = static_cast<int>(stream->Flat.getValue()) - 1;
        if (flat >= 0 && way[flat] != 0.0) {
            FC_THROWM(Base::ValueError,
                      stream->getFullLabel() << " is flat along the way it streams: the plane "
                                                "of the flow holds the stream");
        }
        const double lengths[3] = {past.LengthX(), past.LengthY(), past.LengthZ()};
        double size = 0.0;
        streamSmallest = std::numeric_limits<double>::max();
        for (int i = 0; i < 3; ++i) {
            if (i != flat) {
                size = std::max(size, lengths[i]);
                streamSmallest = std::min(streamSmallest, lengths[i]);
            }
        }
        if (flat >= 0 && !(lengths[flat] > 0.0)) {
            FC_THROWM(Base::ValueError,
                      stream->getFullLabel() << "'s walls have no thickness along the axis it "
                                                "is flat along");
        }
        streamThickness = flat >= 0 ? lengths[flat] : 0.0;
        const bool forward = way[axis] > 0.0;
        double lo[3] = {past.MinX, past.MinY, past.MinZ};
        double hi[3] = {past.MaxX, past.MaxY, past.MaxZ};
        for (int i = 0; i < 3; ++i) {
            if (i == flat) {
                continue;
            }
            const double before = i == axis ? stream->Upstream.getValue() : stream->Across.getValue();
            const double after = i == axis ? stream->Downstream.getValue() : stream->Across.getValue();
            lo[i] -= size * (i == axis && !forward ? after : before);
            hi[i] += size * (i == axis && !forward ? before : after);
        }
        if (stream->Wake.getValue() > 0.0) {
            // the wake: the walls' own box, half their size wider to each
            // side and upstream, and so many sizes on downstream; of a flow
            // in a plane all the box's thickness
            double from[3] = {past.MinX, past.MinY, past.MinZ};
            double to[3] = {past.MaxX, past.MaxY, past.MaxZ};
            for (int i = 0; i < 3; ++i) {
                const double after = i == axis ? stream->Wake.getValue() : 0.5;
                from[i] -= size * (i == axis && !forward ? after : 0.5);
                to[i] += size * (i == axis && !forward ? 0.5 : after);
                from[i] = std::max(from[i], lo[i]);
                to[i] = std::min(to[i], hi[i]);
            }
            streamWake.emplace_back(from[0], from[1], from[2], to[0], to[1], to[2]);
            if (std::abs(way[axis]) < 1.0 - 1.0e-9) {
                // leaning: the walls' own box and half a size about it, a
                // size further down the stream each time
                streamWake.clear();
                for (int k = 0; k <= static_cast<int>(std::ceil(stream->Wake.getValue())); ++k) {
                    const double along = std::min<double>(k, stream->Wake.getValue()) * size;
                    double a[3] = {past.MinX, past.MinY, past.MinZ};
                    double b[3] = {past.MaxX, past.MaxY, past.MaxZ};
                    for (int i = 0; i < 3; ++i) {
                        a[i] = std::max(a[i] - 0.5 * size + along * way[i], lo[i]);
                        b[i] = std::min(b[i] + 0.5 * size + along * way[i], hi[i]);
                    }
                    if (a[0] < b[0] && a[1] < b[1] && a[2] < b[2]) {
                        streamWake.emplace_back(a[0], a[1], a[2], b[0], b[1], b[2]);
                    }
                }
            }
        }
        // the box as the inside of a shell a tenth of the walls' size thick:
        // a wall like any other, its inner faces the openings and the sides
        const double thick = 0.1 * size;
        const TopoDS_Shape inner =
            BRepPrimAPI_MakeBox(gp_Pnt(lo[0], lo[1], lo[2]), gp_Pnt(hi[0], hi[1], hi[2])).Shape();
        const TopoDS_Shape outer =
            BRepPrimAPI_MakeBox(gp_Pnt(lo[0] - thick, lo[1] - thick, lo[2] - thick),
                                gp_Pnt(hi[0] + thick, hi[1] + thick, hi[2] + thick))
                .Shape();
        BRepAlgoAPI_Cut hollow(outer, inner);
        if (!hollow.IsDone()) {
            FC_THROWM(Base::RuntimeError, stream->getFullLabel() << "'s box could not be made");
        }
        const Part::TopoShape shell(hollow.Shape());
        walls.push_back({stream, shell, {}});
        space.Add(shell.getBoundBox());
        // the box's inner faces: the stream comes in by those it goes
        // into, leaves by those opposite, and slides along the rest. The
        // faces across the axis it streams along most come first
        std::vector<Part::TopoShape> in(3);
        std::vector<Part::TopoShape> out(3);
        for (TopExp_Explorer each(shell.getShape(), TopAbs_FACE); each.More(); each.Next()) {
            Bnd_Box box;
            BRepBndLib::AddOptimal(each.Current(), box, false, false);
            double b[6];
            box.Get(b[0], b[1], b[2], b[3], b[4], b[5]);
            // the inner faces: within the box on every axis
            bool within = true;
            for (int i = 0; i < 3; ++i) {
                within = within && b[i] > lo[i] - 1.0e-9 && b[3 + i] < hi[i] + 1.0e-9;
            }
            if (!within) {
                continue;
            }
            bool taken = false;
            for (int i = 0; i < 3 && !taken; ++i) {
                if (way[i] == 0.0 || std::abs(b[3 + i] - b[i]) > 1.0e-9) {
                    continue;
                }
                const bool low = std::abs(b[i] - lo[i]) < 1.0e-9;
                ((way[i] > 0.0) == low ? in : out)[static_cast<std::size_t>(i)] =
                    Part::TopoShape(each.Current());
                taken = true;
            }
            if (!taken) {
                streamSides.push_back(each.Current());
            }
        }
        Solver::Inlet given;
        given.speed = stream->Speed.getValue() * 1.0e-3;  // m/s
        given.material = {stream->Density.getValue() * 1.0e9,
                          stream->Viscosity.getValue() * 1.0e3};
        oneFluid(stream, given.material);
        given.length = size * 1.0e-3;
        given.temperature = stream->Temperature.getValue();
        std::size_t open = 0;
        for (int k = 0; k < 3; ++k) {
            const auto i = static_cast<std::size_t>((axis + k) % 3);
            if (way[static_cast<int>(i)] == 0.0) {
                continue;
            }
            if (in[i].isNull() || out[i].isNull()) {
                FC_THROWM(Base::RuntimeError,
                          stream->getFullLabel() << "'s box has not the faces it was made with");
            }
            inlets.push_back({stream, in[i], given, false, way});
            outlets.push_back({stream, out[i], 0.0});
            ++open;
        }
        if (streamSides.size() + 2 * open != 6) {
            FC_THROWM(Base::RuntimeError,
                      stream->getFullLabel() << "'s box has not the faces it was made with");
        }
    }
    if (steady) {
        if (inlets.empty() && moving.empty() && turning.empty()) {
            if (!model.buoyancy) {
                THROWM(Base::ValueError, "a steady flow needs an inlet or a moving wall");
            }
            // or its warmth, which a wall has to give it
            if (heated.empty()) {
                THROWM(Base::ValueError, "a fluid moved by its warmth alone needs a heated wall");
            }
        }
        if (!inlets.empty() && outlets.empty()) {
            THROWM(Base::ValueError, "a steady flow with an inlet needs an outlet");
        }
        // The faces the fluid crosses, the inlets first: a patch each
        std::vector<std::pair<const App::DocumentObject*, TopoDS_Shape>> crossed;
        // and each flat: said here, before a round one is looked for among
        // the space's faces and not found
        const auto flat = [](const Part::TopoShape& face) {
            const TopoDS_Face one = TopoDS::Face(face.getSubShape(TopAbs_FACE, 1));
            return GeomLib_IsPlanarSurface(BRep_Tool::Surface(one), 1.0e-7).IsPlanar();
        };
        for (const auto& fed : inlets) {
            if (!flat(fed.face)) {
                FC_THROWM(Base::ValueError,
                          fed.source->getFullLabel() << "'s face is not flat: the fluid comes "
                                                        "in through a flat face, square to it");
            }
            crossed.emplace_back(fed.source, fed.face.getShape());
        }
        for (const auto& let : outlets) {
            if (!flat(let.face)) {
                FC_THROWM(Base::ValueError,
                          let.source->getFullLabel() << "'s face is not flat: the fluid "
                                                        "leaves through a flat face");
            }
            crossed.emplace_back(let.source, let.face.getShape());
        }
        for (const auto& wall : moving) {
            // (one that turns is round about its axis: looked at with its
            // triangles, below)
            if (!wall.source->Turns.getValue() && !flat(wall.face)) {
                FC_THROWM(Base::ValueError,
                          wall.source->getFullLabel() << "'s face is not flat: a face that "
                                                         "moves along itself is a flat one");
            }
        }
        std::vector<Part::TopoShape> parts;
        for (const auto& wall : walls) {
            parts.push_back(wall.shape);
        }
        std::vector<TopoDS_Shape> spaces = spacesInside(parts);
        const auto smallestOf = [](const std::vector<TopoDS_Shape>& shapes) {
            // the shapes' own box: not padded by their tolerances
            Bnd_Box box;
            for (const auto& shape : shapes) {
                BRepBndLib::AddOptimal(shape, box, false, false);
            }
            if (box.IsVoid()) {
                return 0.0;
            }
            double x0 = 0.0, y0 = 0.0, z0 = 0.0, x1 = 0.0, y1 = 0.0, z1 = 0.0;
            box.Get(x0, y0, z0, x1, y1, z1);
            return std::min({x1 - x0, y1 - y0, z1 - z0});
        };
        // The round faces as flat pieces a hundredth of the resolution off
        // them: a mesh is drawn onto these, and a pipe's pressure drop goes
        // with the fourth power of what they make its radius.
        const auto deflectionOf = [this, stream, streamSmallest](double side) {
            const double asked = Resolution.getValue();
            // of a free stream the walls' size, not the box's
            const double by = stream ? streamSmallest : side;
            return std::max(0.01 * (asked > 0.0 ? asked : by / 20.0), 1.0e-4);
        };
        std::vector<int> spaceOf(crossed.size(), -1);
        // and the space each moving wall's face is of: with no opening, the
        // first one's is the fluid's
        std::vector<int> movedIn(moving.size(), -1);
        alsoHeated.assign(moving.size(), -1);
        // and the space each heated wall has a face of: the first it is found in
        std::vector<int> heatedIn(heated.size(), -1);
        // The faces the fluid slides along, each where it stands
        std::vector<TopoDS_Shape> slid;
        {
            const auto& owners = Slides.getValues();
            const auto& subs = Slides.getSubValues();
            for (std::size_t k = 0; k < owners.size() && k < subs.size(); ++k) {
                Part::TopoShape face = owners[k]
                    ? Part::Feature::getTopoShape(owners[k], subs[k].c_str(), true)
                    : Part::TopoShape();
                if (face.isNull() || face.countSubShapes("Face") != 1) {
                    FC_THROWM(Base::ValueError,
                              "the fluid is to slide along "
                                  << subs[k] << " of "
                                  << (owners[k] ? owners[k]->getFullLabel() : std::string("nothing"))
                                  << ", which is not a face");
                }
                slid.push_back(face.getShape());
            }
        }
        slid.insert(slid.end(), streamSides.begin(), streamSides.end());
        std::vector<bool> slidOnto(slid.size(), false);
        // The walls a force is asked of: the space's faces that are theirs
        // are marked with the wall's place over this, and given their
        // patches once the monitors know their walls
        // The heated walls: the faces named, or the wall's whole shape. A
        // heated face of a wall a force is asked of stays the heated
        // wall's, and the force is summed over it too
        std::vector<std::vector<TopoDS_Shape>> heatedShapes;
        for (const auto& one : heated) {
            const auto wall = std::ranges::find_if(walls, [&](const auto& w) {
                return w.source == one.part;
            });
            if (wall == walls.end()) {
                FC_THROWM(Base::ValueError,
                          one.source->getFullLabel() << "'s part is not one of the study's "
                                                        "walls: "
                                                     << one.part->getFullLabel());
            }
            heatedShapes.push_back(one.faces.empty()
                                       ? std::vector<TopoDS_Shape> {wall->shape.getShape()}
                                       : one.faces);
        }
        for (auto& one : conducting) {
            const auto wall = std::ranges::find_if(walls, [&](const auto& w) {
                return w.source == one.part;
            });
            if (wall == walls.end()) {
                FC_THROWM(Base::ValueError,
                          one.source->getFullLabel() << "'s part is not one of the study's "
                                                        "walls: "
                                                     << one.part->getFullLabel());
            }
            one.shape = wall->shape.getShape();
        }
        for (std::size_t a = 0; a < conducting.size(); ++a) {
            for (std::size_t b = a + 1; b < conducting.size(); ++b) {
                BRepExtrema_DistShapeShape gap(conducting[a].shape, conducting[b].shape);
                if (gap.IsDone() && gap.Value() < 1.0e-6) {
                    FC_THROWM(Base::ValueError,
                              conducting[a].source->getFullLabel()
                                  << " and " << conducting[b].source->getFullLabel()
                                  << " touch: two solid parts that touch are not run yet");
                }
            }
        }
        std::vector<std::size_t> pushed;
        for (const auto& asked : forces) {
            for (std::size_t k = 0; k < walls.size(); ++k) {
                if (walls[k].source == asked.part
                    && std::ranges::find(pushed, k) == pushed.end()) {
                    pushed.push_back(k);
                }
            }
        }
        for (int pass = 0; pass < 2; ++pass) {
            const double deflection = deflectionOf(smallestOf(spaces));
            model.domain = Solver::Surface {};
            std::ranges::fill(spaceOf, -1);
            std::ranges::fill(movedIn, -1);
            slidOnto.assign(slid.size(), false);
            std::vector<Solver::Surface> surfaces(spaces.size());
            for (std::size_t i = 0; i < spaces.size(); ++i) {
                BRepTools::Clean(spaces[i]);
                BRepMesh_IncrementalMesh mesher(spaces[i], deflection, false, 0.2, true);
                for (TopExp_Explorer each(spaces[i], TopAbs_FACE); each.More(); each.Next()) {
                    gp_Pnt within;
                    const std::size_t from = surfaces[i].triangles.size();
                    if (!addFace(TopoDS::Face(each.Current()), 0, surfaces[i], within)) {
                        continue;
                    }
                    const TopoDS_Vertex probe = BRepBuilderAPI_MakeVertex(within);
                    bool isCrossed = false;
                    for (std::size_t k = 0; k < crossed.size(); ++k) {
                        BRepExtrema_DistShapeShape gap(probe, crossed[k].second);
                        if (gap.IsDone() && gap.Value() < 1.0e-6) {
                            for (std::size_t t = from; t < surfaces[i].triangles.size(); ++t) {
                                surfaces[i].patches[t] = static_cast<int>(k) + 1;
                            }
                            spaceOf[k] = static_cast<int>(i);
                            isCrossed = true;
                            break;
                        }
                    }
                    bool isSlid = false;
                    for (std::size_t k = 0; k < slid.size() && !isCrossed; ++k) {
                        BRepExtrema_DistShapeShape gap(probe, slid[k]);
                        if (gap.IsDone() && gap.Value() < 1.0e-6) {
                            for (std::size_t t = from; t < surfaces[i].triangles.size(); ++t) {
                                surfaces[i].patches[t] = static_cast<int>(crossed.size()) + 1;
                            }
                            slidOnto[k] = true;
                            isSlid = true;
                            break;
                        }
                    }
                    bool isMoved = false;
                    for (std::size_t k = 0; k < moving.size() && !isCrossed && !isSlid; ++k) {
                        BRepExtrema_DistShapeShape gap(probe, moving[k].face.getShape());
                        // (a round face's point is off it by what its flat
                        // pieces are, as a heated wall's below)
                        const double off = moving[k].source->Turns.getValue()
                            ? 1.5 * deflection + 1.0e-6
                            : 1.0e-6;
                        if (gap.IsDone() && gap.Value() < off) {
                            for (std::size_t t = from; t < surfaces[i].triangles.size(); ++t) {
                                surfaces[i].patches[t] = movingMark + static_cast<int>(k);
                            }
                            movedIn[k] = static_cast<int>(i);
                            isMoved = true;
                            // a heated wall's as well (a warm shaft that
                            // turns): the face stays the moving wall's,
                            // which then has that wall's heat
                            for (std::size_t h = 0; h < heated.size() && alsoHeated[k] < 0;
                                 ++h) {
                                for (const auto& shape : heatedShapes[h]) {
                                    BRepExtrema_DistShapeShape warm(probe, shape);
                                    if (warm.IsDone()
                                        && warm.Value() < 1.5 * deflection + 1.0e-6) {
                                        alsoHeated[k] = static_cast<int>(h);
                                        if (heatedIn[h] < 0) {
                                            heatedIn[h] = static_cast<int>(i);
                                        }
                                        break;
                                    }
                                }
                            }
                            break;
                        }
                    }
                    // a solid part's the heat goes through: the fluid's
                    // temperature there is found with the part's, and a
                    // heated wall of that part is of its other faces
                    bool isHeated = false;
                    for (std::size_t k = 0;
                         k < conducting.size() && !isCrossed && !isSlid && !isMoved && !isHeated;
                         ++k) {
                        BRepExtrema_DistShapeShape gap(probe, conducting[k].shape);
                        if (gap.IsDone() && gap.Value() < 1.5 * deflection + 1.0e-6) {
                            for (std::size_t t = from; t < surfaces[i].triangles.size(); ++t) {
                                surfaces[i].patches[t] = solidMark + static_cast<int>(k);
                            }
                            isHeated = true;
                        }
                    }
                    // a heated wall's: one of its faces, or with none named
                    // any of its part's. The point is of a flat piece of
                    // the face: on a round wall it is off the wall by what
                    // the pieces are
                    for (std::size_t k = 0;
                         k < heated.size() && !isCrossed && !isSlid && !isMoved && !isHeated;
                         ++k) {
                        for (const auto& shape : heatedShapes[k]) {
                            BRepExtrema_DistShapeShape gap(probe, shape);
                            if (gap.IsDone() && gap.Value() < 1.5 * deflection + 1.0e-6) {
                                for (std::size_t t = from; t < surfaces[i].triangles.size();
                                     ++t) {
                                    surfaces[i].patches[t] = heatedMark + static_cast<int>(k);
                                }
                                if (heatedIn[k] < 0) {
                                    heatedIn[k] = static_cast<int>(i);
                                }
                                isHeated = true;
                                break;
                            }
                        }
                    }
                    for (std::size_t k = 0;
                         k < pushed.size() && !isCrossed && !isSlid && !isMoved && !isHeated;
                         ++k) {
                        BRepExtrema_DistShapeShape gap(probe, walls[pushed[k]].shape.getShape());
                        if (gap.IsDone() && gap.Value() < 1.5 * deflection + 1.0e-6) {
                            for (std::size_t t = from; t < surfaces[i].triangles.size(); ++t) {
                                surfaces[i].patches[t] = pushedMark + static_cast<int>(pushed[k]);
                            }
                            break;
                        }
                    }
                }
            }
            for (std::size_t k = 0; k < crossed.size(); ++k) {
                if (spaceOf[k] < 0) {
                    FC_THROWM(Base::ValueError,
                              crossed[k].first->getFullLabel()
                                  << "'s face does not open onto a closed space inside the "
                                     "walls: an opening without a lid, or a gap, lets the "
                                     "space out");
                }
                if (spaceOf[k] != spaceOf[0]) {
                    FC_THROWM(Base::ValueError,
                              crossed[0].first->getFullLabel()
                                  << " and " << crossed[k].first->getFullLabel()
                                  << " do not open onto the same space");
                }
            }
            for (std::size_t k = 0; k < slid.size(); ++k) {
                if (!slidOnto[k] && k >= Slides.getSubValues().size()) {
                    FC_THROWM(Base::ValueError,
                              stream->getFullLabel()
                                  << "'s box side is no face of the space about the walls");
                }
                if (!slidOnto[k]) {
                    FC_THROWM(Base::ValueError,
                              "the fluid is to slide along "
                                  << Slides.getSubValues()[k] << " of "
                                  << Slides.getValues()[k]->getFullLabel()
                                  << ", which is no face of a closed space inside the walls");
                }
            }
            for (std::size_t k = 0; k < moving.size(); ++k) {
                if (movedIn[k] < 0) {
                    FC_THROWM(Base::ValueError,
                              moving[k].source->getFullLabel()
                                  << "'s face is no face of a closed space inside the walls");
                }
                const int first = crossed.empty() ? movedIn[0] : spaceOf[0];
                if (movedIn[k] != first) {
                    FC_THROWM(Base::ValueError,
                              moving[k].source->getFullLabel()
                                  << "'s face is of another space than the fluid's");
                }
            }
            // The fluid's space: the one its openings are onto, or its
            // moving walls are of -- or, of a fluid moved by its warmth
            // alone, the first heated wall's
            int found = -1;
            if (!crossed.empty()) {
                found = spaceOf[0];
            }
            else if (!moving.empty()) {
                found = movedIn[0];
            }
            else if (!turning.empty()) {
                // or the first turning region is in
                auto* part = turning.front()->Region.getValue();
                const Part::TopoShape swept =
                    part ? Part::Feature::getTopoShape(part) : Part::TopoShape();
                for (std::size_t i = 0; i < spaces.size() && found < 0 && !swept.isNull(); ++i) {
                    BRepExtrema_DistShapeShape gap(spaces[i], swept.getShape());
                    if (gap.IsDone() && gap.Value() < 1.0e-6) {
                        found = static_cast<int>(i);
                    }
                }
                if (found < 0) {
                    FC_THROWM(Base::ValueError,
                              turning.front()->getFullLabel()
                                  << " is in no closed space inside the walls");
                }
            }
            else {
                for (std::size_t k = 0; k < heated.size() && found < 0; ++k) {
                    found = heatedIn[k];
                }
                if (found < 0) {
                    THROWM(Base::ValueError,
                           "no heated wall has a face of a closed space inside the walls");
                }
            }
            const auto which = static_cast<std::size_t>(found);
            model.domain = std::move(surfaces[which]);
            fluidSpace = spaces[which];
            fluidFine = deflection;
            // The spaces the fluid is not in may be smaller: once they are
            // out, the pieces are as fine as the fluid's own space asks
            const std::vector<TopoDS_Shape> filled {spaces[which]};
            const bool same = deflectionOf(smallestOf(filled)) == deflection;
            smallest = smallestOf(filled);
            spaces = filled;
            if (same) {
                break;
            }
        }
    }
    double resolution = Resolution.getValue();  // mm
    if (resolution <= 0.0) {
        // of a free stream the walls' own size: the box is far larger
        resolution = (stream ? streamSmallest : smallest) / 20.0;
    }
    model.resolution = resolution * 1.0e-3;
    if (stream) {
        double far = stream->FarCell.getValue();
        if (streamThickness > 0.0) {
            // a flow in a plane: the box has to be three far cells thick --
            // of the cells the box's faces cut the mesher keeps those whose
            // centres are inside, and with fewer it is left one layer, whose
            // every cell has all its corners on the box's faces and is cut
            // off (docs/FluidSimulation.md sec 14.22). Left to the study,
            // the far cells are as large as that lets them be, up to eight
            // of the resolution
            if (!(far > 0.0)) {
                far = 8.0 * resolution;
                while (far > resolution * 1.5 && streamThickness < 2.5 * far) {
                    far *= 0.5;
                }
            }
            if (streamThickness < 2.5 * far) {
                FC_THROWM(Base::ValueError,
                          stream->getFullLabel()
                              << " is flat, and its walls are " << streamThickness
                              << " mm thick: under three of the cells far from them, " << far
                              << " mm");
            }
        }
        model.farResolution = (far > 0.0 ? far : 8.0 * resolution) * 1.0e-3;
        for (const auto& box : streamWake) {
            const double cell = stream->WakeCell.getValue();
            Solver::Model::Finer wake;
            wake.min = {box.MinX * 1.0e-3, box.MinY * 1.0e-3, box.MinZ * 1.0e-3};
            wake.max = {box.MaxX * 1.0e-3, box.MaxY * 1.0e-3, box.MaxZ * 1.0e-3};
            wake.resolution = (cell > 0.0 ? cell : 2.0 * resolution) * 1.0e-3;
            model.finer.push_back(wake);
        }
    }
    const double accuracy = std::max(resolution * 0.25, 1.0e-3);
    for (const auto& wall : walls) {
        model.walls.emplace_back();
        model.walls.back().source = sourceOf(wall.source, getDocument());
        model.walls.back().surface = meshOf(wall.shape, accuracy);
        if (wall.density > 0.0) {
            // a mechanism's part where the study runs with one
            model.walls.back().motion = Mechanism.getValue() ? Solver::WallMotion::Driven
                                                             : Solver::WallMotion::Free;
            model.walls.back().mass = massOf(wall.shape, wall.density);
        }
    }
    for (const auto& asked : forces) {
        int found = -1;
        for (std::size_t k = 0; k < walls.size(); ++k) {
            if (walls[k].source == asked.part && !(walls[k].density > 0.0)) {
                found = static_cast<int>(k);
            }
        }
        if (found < 0) {
            FC_THROWM(Base::ValueError,
                      asked.source->getFullLabel()
                          << " asks the force on " << asked.part->getFullLabel()
                          << ", which is not one of the study's walls");
        }
        // in a free stream the force's coefficient too: over the area given,
        // or the part's as the stream sees it -- of pieces far finer than
        // the cells', which would leave some 3% of a ball's out
        double reference = 0.0;
        if (stream) {
            const Base::Vector3d way = stream->Direction.getValue();
            double area = asked.source->Area.getValue() * 1.0e-6;  // m^2
            if (!(area > 0.0)) {
                const auto k = static_cast<std::size_t>(found);
                Base::BoundBox3d box = walls[k].shape.getBoundBox();
                const double size = std::max({box.LengthX(), box.LengthY(), box.LengthZ()});
                area = Solver::shadowArea(meshOf(walls[k].shape, size * 2.0e-4),
                                          {way.x, way.y, way.z});
            }
            const double speed = stream->Speed.getValue() * 1.0e-3;       // m/s
            const double density = stream->Density.getValue() * 1.0e9;    // kg/m^3
            reference = 0.5 * density * speed * speed * area;
        }
        for (auto& monitor : model.monitors) {
            if (monitor.source == sourceOf(asked.source, getDocument())) {
                monitor.wall = found;
                // (a torque has no coefficient)
                monitor.reference =
                    monitor.kind == Solver::MonitorKind::Force ? reference : 0.0;
            }
        }
    }
    // the faces marked as a pushed wall's, to that wall's patch: after the
    // openings' and the slid faces', as Solver::forcedPatch has them once
    // the model has its openings
    const std::vector<int> forced = Solver::forcedWalls(model);
    const int afterSlides = static_cast<int>(inlets.size() + outlets.size()) + 2;
    for (auto& patch : model.domain.patches) {
        if (patch >= solidMark) {
            patch = afterSlides + static_cast<int>(forced.size() + moving.size() + heated.size())
                + (patch - solidMark);
        }
        else if (patch >= heatedMark) {
            patch = afterSlides + static_cast<int>(forced.size() + moving.size())
                + (patch - heatedMark);
        }
        else if (patch >= movingMark) {
            patch = afterSlides + static_cast<int>(forced.size()) + (patch - movingMark);
        }
        else if (patch >= pushedMark) {
            const auto which = std::ranges::find(forced, patch - pushedMark) - forced.begin();
            patch = static_cast<std::size_t>(which) < forced.size()
                ? afterSlides + static_cast<int>(which)
                : 0;
        }
    }
    for (const auto& fed : inlets) {
        Solver::Inlet inlet = fed.given;
        inlet.source = sourceOf(fed.source, getDocument());
        inlet.surface = meshOf(fed.face, accuracy);
        // Out of the solid the face is of: the way its triangles face
        Base::Vector3d out;
        for (const auto& t : inlet.surface.triangles) {
            const auto& a = inlet.surface.points[static_cast<std::size_t>(t[0])];
            const auto& b = inlet.surface.points[static_cast<std::size_t>(t[1])];
            const auto& c = inlet.surface.points[static_cast<std::size_t>(t[2])];
            out += (Base::Vector3d(b[0] - a[0], b[1] - a[1], b[2] - a[2]))
                       .Cross(Base::Vector3d(c[0] - a[0], c[1] - a[1], c[2] - a[2]));
        }
        if (!(out.Length() > 0.0)) {
            FC_THROWM(Base::ValueError, fed.source->getFullLabel() << "'s face has no area");
        }
        out.Normalize();
        if (fed.reversed) {
            out = -out;
        }
        inlet.direction = {out.x, out.y, out.z};
        double area = 0.0;
        double slant = 0.0;
        Solver::Vec3 middle {};
        if (!Solver::faceOf(inlet, area, middle, slant) || slant > 1.0e-3) {
            FC_THROWM(Base::ValueError,
                      fed.source->getFullLabel() << "'s face is not flat: the fluid comes "
                                                    "in through a flat face, square to it");
        }
        if (fed.way.Length() > 0.0) {
            inlet.direction = {fed.way.x, fed.way.y, fed.way.z};
        }
        model.inlets.push_back(inlet);
    }
    // a flow rate's speed: over the area of the fluid's own face of it,
    // which the face picked may be wider than
    for (std::size_t i = 0; i < model.inlets.size(); ++i) {
        Solver::Inlet& inlet = model.inlets[i];
        if (inlet.by != Solver::InletBy::FlowRate) {
            continue;
        }
        double area = 0.0;
        if (steady) {
            area = Solver::patchAreas(model.domain, i + 2)[i + 1];
        }
        else {
            double slant = 0.0;
            Solver::Vec3 middle {};
            Solver::faceOf(inlet, area, middle, slant);
        }
        if (!(area > 0.0)) {
            FC_THROWM(Base::ValueError,
                      inlets[i].source->getFullLabel()
                          << "'s face has none of the fluid's space: no speed comes of "
                             "its flow rate");
        }
        inlet.speed = inlet.flowRate / area;
    }
    for (const auto& let : outlets) {
        Solver::Outlet outlet;
        outlet.source = sourceOf(let.source, getDocument());
        outlet.surface = meshOf(let.face, accuracy);
        Base::Vector3d out;
        bool hasArea = false;
        if (!flatOf(outlet.surface, out, hasArea)) {
            FC_THROWM(Base::ValueError,
                      let.source->getFullLabel() << "'s face is not flat: the fluid leaves "
                                                    "through a flat face");
        }
        outlet.pressure = let.pressure;
        model.outlets.push_back(outlet);
    }
    for (const auto& one : heated) {
        Solver::HeatedWall warm;
        warm.source = sourceOf(one.source, getDocument());
        for (const auto& face : one.faces) {
            const Solver::Surface piece = meshOf(Part::TopoShape(face), accuracy);
            const int offset = static_cast<int>(warm.surface.points.size());
            warm.surface.points.insert(warm.surface.points.end(),
                                       piece.points.begin(),
                                       piece.points.end());
            for (const auto& t : piece.triangles) {
                warm.surface.triangles.push_back({t[0] + offset, t[1] + offset, t[2] + offset});
            }
        }
        warm.by = one.source->Given.getValue() == 1 ? Solver::HeatBy::Flux
                                                    : Solver::HeatBy::Temperature;
        warm.temperature = one.source->Temperature.getValue();
        warm.flux = one.source->HeatFlux.getValue();  // kg/s^3, the document's: W/m^2
        for (std::size_t k = 0; k < walls.size(); ++k) {
            if (walls[k].source == one.part) {
                warm.wall = static_cast<int>(k);
            }
        }
        for (std::size_t k = 0; k < conducting.size(); ++k) {
            if (conducting[k].part == one.part) {
                warm.solid = static_cast<int>(k);
            }
        }
        model.heatedWalls.push_back(warm);
    }
    // The solid parts the heat goes through (sec 14.55): each one's faces,
    // cut where the fluid's space ends on them, as flat pieces as fine as
    // the space's own. A face the fluid touches is the space's too; one of
    // a heated wall of the part is that wall's; the rest let no heat
    // through.
    for (std::size_t r = 0; r < conducting.size() && !fluidSpace.IsNull(); ++r) {
        const TopoDS_Shape& fluid = fluidSpace;
        const double fine = fluidFine;
        TopoDS_Shape cut = BRepBuilderAPI_Copy(conducting[r].shape).Shape();
        {
            BRepAlgoAPI_Splitter splitter;
            NCollection_List<TopoDS_Shape> whole;
            NCollection_List<TopoDS_Shape> by;
            whole.Append(cut);
            by.Append(fluid);
            splitter.SetArguments(whole);
            splitter.SetTools(by);
            splitter.Build();
            if (splitter.IsDone() && !splitter.Shape().IsNull()) {
                cut = splitter.Shape();
            }
        }
        BRepTools::Clean(cut);
        BRepMesh_IncrementalMesh mesher(cut, fine, false, 0.2, true);
        Solver::Solid solid;
        solid.source = sourceOf(conducting[r].source, getDocument());
        solid.conductivity = conducting[r].source->Conductivity.getValue() * 1.0e-3;  // W/(m K)
        bool touched = false;
        for (TopExp_Explorer each(cut, TopAbs_FACE); each.More(); each.Next()) {
            gp_Pnt within;
            const std::size_t from = solid.surface.triangles.size();
            if (!addFace(TopoDS::Face(each.Current()), 0, solid.surface, within)) {
                continue;
            }
            const TopoDS_Vertex probe = BRepBuilderAPI_MakeVertex(within);
            int patch = 0;
            BRepExtrema_DistShapeShape gap(probe, fluid);
            if (gap.IsDone() && gap.Value() < 1.5 * fine + 1.0e-6) {
                patch = -1;
                touched = true;
            }
            for (std::size_t k = 0; k < heated.size() && patch == 0; ++k) {
                if (heated[k].part != conducting[r].part) {
                    continue;
                }
                if (heated[k].faces.empty()) {
                    patch = static_cast<int>(k) + 1;
                }
                for (const auto& shape : heated[k].faces) {
                    BRepExtrema_DistShapeShape warm(probe, shape);
                    if (warm.IsDone() && warm.Value() < 1.5 * fine + 1.0e-6) {
                        patch = static_cast<int>(k) + 1;
                    }
                }
            }
            for (std::size_t t = from; t < solid.surface.triangles.size(); ++t) {
                solid.surface.patches[t] = patch;
            }
        }
        if (!touched) {
            FC_THROWM(Base::ValueError,
                      conducting[r].source->getFullLabel()
                          << ": the fluid touches nothing of "
                          << conducting[r].part->getFullLabel());
        }
        model.solids.push_back(std::move(solid));
    }
    for (const auto& wall : moving) {
        Solver::MovingWall moved;
        moved.source = sourceOf(wall.source, getDocument());
        moved.surface = meshOf(wall.face, accuracy);
        moved.material = {wall.source->Density.getValue() * 1.0e9,
                          wall.source->Viscosity.getValue() * 1.0e3};
        oneFluid(wall.source, moved.material);
        if (const auto at = static_cast<std::size_t>(&wall - moving.data());
            at < alsoHeated.size()) {
            moved.heated = alsoHeated[at];
        }
        for (std::size_t k = 0; k < walls.size(); ++k) {
            if (walls[k].source == wall.source->Face.getValue()) {
                moved.wall = static_cast<int>(k);
            }
        }
        if (wall.source->Turns.getValue()) {
            Base::Vector3d axis = wall.source->Axis.getValue();
            if (!(axis.Length() > 1.0e-9)) {
                FC_THROWM(Base::ValueError,
                          wall.source->getFullLabel() << " turns about no axis");
            }
            axis.Normalize();
            const Base::Vector3d centre = wall.source->Centre.getValue() * 1.0e-3;  // m
            // It turns in itself: nowhere towards the fluid or away from
            // it. A face's triangles lie a little off a round face, by a
            // sixth of the angle each spans at most.
            double rim = 0.0;
            for (const auto& t : moved.surface.triangles) {
                Base::Vector3d corner[3];
                for (int i = 0; i < 3; ++i) {
                    const auto& p = moved.surface.points[static_cast<std::size_t>(t[i])];
                    corner[i] = Base::Vector3d(p[0], p[1], p[2]);
                    rim = std::max(rim, axis.Cross(corner[i] - centre).Length());
                }
                Base::Vector3d across = (corner[1] - corner[0]).Cross(corner[2] - corner[0]);
                const Base::Vector3d goes =
                    axis.Cross((corner[0] + corner[1] + corner[2]) / 3.0 - centre);
                if (across.Length() > 0.0 && goes.Length() > 0.0
                    && std::fabs(across.Dot(goes)) > 0.1 * across.Length() * goes.Length()) {
                    FC_THROWM(Base::ValueError,
                              wall.source->getFullLabel()
                                  << "'s face is not round about its axis: a face that "
                                     "turns turns in itself");
                }
            }
            moved.turns = true;
            moved.axis = {axis.x, axis.y, axis.z};
            moved.centre = {centre.x, centre.y, centre.z};
            moved.turning = turningOf(wall.source,
                                      wall.source->Joint.getValue(),
                                      wall.source->Revolutions.getValue(),
                                      axis,
                                      wall.source->Centre.getValue(),
                                      1.0e-3 + 1.0e-4 * rim * 1.0e3);
            moved.rim = rim * std::fabs(moved.turning);
            model.movingWalls.push_back(moved);
            continue;
        }
        Base::Vector3d normal;
        bool hasArea = false;
        if (!flatOf(moved.surface, normal, hasArea) || !hasArea) {
            FC_THROWM(Base::ValueError,
                      wall.source->getFullLabel() << "'s face is not flat: a face that moves "
                                                     "along itself is a flat one");
        }
        // along the face: what of the direction is across it is left out
        Base::Vector3d along = wall.source->Direction.getValue();
        along -= normal * along.Dot(normal);
        if (!(along.Length() > 1.0e-9)) {
            FC_THROWM(Base::ValueError,
                      wall.source->getFullLabel() << "'s direction is square to its face: "
                                                     "it moves along the face");
        }
        along.Normalize();
        along *= wall.source->Speed.getValue() * 1.0e-3;  // m/s
        moved.velocity = {along.x, along.y, along.z};
        model.movingWalls.push_back(moved);
    }
    for (const auto* region : turning) {
        Solver::TurningRegion turned;
        turned.source = sourceOf(region, getDocument());
        turned.material = {region->Density.getValue() * 1.0e9,
                           region->Viscosity.getValue() * 1.0e3};
        oneFluid(region, turned.material);
        auto* part = region->Region.getValue();
        // The part is a cylinder: one round face says its axis and how wide
        // it is, its corners how long, and it fills all of that
        const Part::TopoShape shape = Part::Feature::getTopoShape(part);
        bool round = false;
        gp_Ax1 axis;
        double radius = 0.0;
        if (!shape.isNull()) {
            for (TopExp_Explorer it(shape.getShape(), TopAbs_FACE); it.More(); it.Next()) {
                BRepAdaptor_Surface surface(TopoDS::Face(it.Current()));
                if (surface.GetType() == GeomAbs_Cylinder) {
                    axis = surface.Cylinder().Axis();
                    radius = surface.Cylinder().Radius();
                    round = true;
                    break;
                }
            }
        }
        double low = std::numeric_limits<double>::max();
        double high = std::numeric_limits<double>::lowest();
        if (round) {
            for (TopExp_Explorer it(shape.getShape(), TopAbs_VERTEX); it.More(); it.Next()) {
                const gp_Pnt at = BRep_Tool::Pnt(TopoDS::Vertex(it.Current()));
                const double along = gp_Vec(axis.Location(), at).Dot(gp_Vec(axis.Direction()));
                low = std::min(low, along);
                high = std::max(high, along);
            }
        }
        double volume = 0.0;
        if (round && high > low) {
            GProp_GProps props;
            BRepGProp::VolumeProperties(shape.getShape(), props);
            volume = props.Mass();
        }
        const double whole = std::numbers::pi * radius * radius * (high - low);
        if (!round || !(high > low) || std::fabs(volume - whole) > 1.0e-3 * whole) {
            FC_THROWM(Base::ValueError,
                      region->getFullLabel() << "'s part is not a cylinder: a turning "
                                                "region is a round one about its axis");
        }
        const gp_Pnt from = axis.Location().Translated(low * gp_Vec(axis.Direction()));
        const gp_Pnt to = axis.Location().Translated(high * gp_Vec(axis.Direction()));
        turned.from = {from.X() * 1.0e-3, from.Y() * 1.0e-3, from.Z() * 1.0e-3};  // m
        turned.to = {to.X() * 1.0e-3, to.Y() * 1.0e-3, to.Z() * 1.0e-3};
        turned.radius = radius * 1.0e-3;
        turned.turning = turningOf(region,
                                   region->Joint.getValue(),
                                   region->Revolutions.getValue(),
                                   Base::Vector3d(axis.Direction().X(),
                                                  axis.Direction().Y(),
                                                  axis.Direction().Z()),
                                   Base::Vector3d(from.X(), from.Y(), from.Z()),
                                   1.0e-3 + 1.0e-4 * radius);
        model.turningRegions.push_back(turned);
    }
    for (const auto& fluid : fluids) {
        model.fluids.push_back(
            {sourceOf(fluid.source, getDocument()), meshOf(fluid.shape, accuracy), fluid.material});
    }
    if (space.IsValid()) {
        model.space.min = {space.MinX * 1.0e-3, space.MinY * 1.0e-3, space.MinZ * 1.0e-3};
        model.space.max = {space.MaxX * 1.0e-3, space.MaxY * 1.0e-3, space.MaxZ * 1.0e-3};
    }
    if (steady) {
        // the fluid's own box, not the walls'
        Solver::boxOf(model.domain, model.space.min, model.space.max);
    }
    if (model.heat) {
        // the one fluid's, whatever says its density: W/(m K) and J/(kg K)
        // of the document's mm kg/(s^3 K) and mm^2/(s^2 K)
        const double conductivity = Conductivity.getValue() * 1.0e-3;
        const double specificHeat = SpecificHeat.getValue() * 1.0e-6;
        for (auto& inlet : model.inlets) {
            inlet.material.conductivity = conductivity;
            inlet.material.specificHeat = specificHeat;
        }
        for (auto& wall : model.movingWalls) {
            wall.material.conductivity = conductivity;
            wall.material.specificHeat = specificHeat;
        }
        for (auto& region : model.turningRegions) {
            region.material.conductivity = conductivity;
            region.material.specificHeat = specificHeat;
        }
        model.filling.conductivity = conductivity;
        model.filling.specificHeat = specificHeat;
        // 1/K as the document has it
        const double expansion = Expansion.getValue();
        for (auto& inlet : model.inlets) {
            inlet.material.expansion = expansion;
        }
        for (auto& wall : model.movingWalls) {
            wall.material.expansion = expansion;
        }
        model.filling.expansion = expansion;
    }
    return model;
}

Solver::Status Study::start(std::string& why)
{
    if (active) {
        why = "the study is running already";
        return Solver::Status::Failed;
    }
    const std::string name = Backend.getValue();
    auto* backend = Solver::Registry::instance().select(
        name,
        analysisOf(Analysis.getValue()));
    if (!backend) {
        why = name.empty() ? std::string("no solver that can run on this machine was found")
                           : "there is no solver named " + name;
        Status.setValue(why);
        return Solver::Status::NotFound;
    }
    const auto availability = backend->availability();
    if (!availability.available) {
        why = backend->label() + " cannot run here: " + availability.reason;
        Status.setValue(why);
        return Solver::Status::NotFound;
    }
    auto run = std::make_unique<Run>();
    run->model = buildModel();
    if (run->model.fluids.empty() && run->model.inlets.empty() && run->model.movingWalls.empty()
        && run->model.turningRegions.empty() && !run->model.buoyancy) {
        why = "the study has no fluid";
        Status.setValue(why);
        return Solver::Status::Empty;
    }
    const auto moved = Solver::freeWalls(run->model);
    if (!moved.empty() && !backend->capabilities().freeBodies) {
        why = backend->label() + " cannot move a part by the fluid";
        Status.setValue(std::string(statusText(Solver::Status::Unsupported)) + ": " + why);
        return Solver::Status::Unsupported;
    }
    if (run->model.analysis == Solver::Analysis::Steady && !backend->capabilities().steady) {
        why = backend->label() + " cannot run a steady flow";
        Status.setValue(std::string(statusText(Solver::Status::Unsupported)) + ": " + why);
        return Solver::Status::Unsupported;
    }
    if (run->model.analysis == Solver::Analysis::Unsteady && !backend->capabilities().unsteady) {
        why = backend->label() + " cannot run a flow that fills its space through time";
        Status.setValue(std::string(statusText(Solver::Status::Unsupported)) + ": " + why);
        return Solver::Status::Unsupported;
    }
    const bool driven = Solver::anyDriven(run->model);
    if (driven && !backend->capabilities().drivenWalls) {
        why = backend->label() + " cannot run with a mechanism";
        Status.setValue(std::string(statusText(Solver::Status::Unsupported)) + ": " + why);
        return Solver::Status::Unsupported;
    }
#ifndef FLUID_WITH_ASSEMBLY
    if (driven) {
        why = "this build has no Assembly module to run the mechanism";
        Status.setValue(std::string(statusText(Solver::Status::Unsupported)) + ": " + why);
        return Solver::Status::Unsupported;
    }
#else
    // The Assembly's simulation, the assembly it is of, and what of it the
    // fluid can move: refused here with the reason, rather than by a run
    // that does not start or moves nothing
    Assembly::AssemblyObject* assembly = nullptr;
    if (driven) {
        std::string refused;
        auto* simulation = Mechanism.getValue();
        for (auto* in : simulation->getInListRecursive()) {
            if (auto* found = freecad_cast<Assembly::AssemblyObject*>(in)) {
                assembly = found;
                break;
            }
        }
        if (!assembly) {
            refused = simulation->getFullLabel() + " is not an assembly's simulation";
        }
        else if (auto* kind = freecad_cast<Assembly::Simulation*>(simulation);
                 !kind || std::string(kind->AnalysisType.getValueAsString()) != "Dynamic") {
            // a Kinematic run moves the parts by the joints' motions alone
            refused = std::string(simulation->Label.getValue())
                + " is not a dynamic simulation: the fluid's push moves a mechanism "
                  "only under its forces";
        }
        else {
            for (auto* child : Group.getValues()) {
                auto* body = freecad_cast<FreeBody*>(child);
                auto* part = body ? body->Part.getValue() : nullptr;
                if (!part) {
                    continue;
                }
                if (!assembly->hasObject(part, true)) {
                    refused = std::string(part->Label.getValue()) + " is not a part of "
                        + assembly->Label.getValue() + ", the mechanism's assembly";
                }
                else if (assembly->isPartGrounded(part)) {
                    refused = std::string(part->Label.getValue()) + " is grounded in "
                        + assembly->Label.getValue() + ": nothing moves it";
                }
                if (!refused.empty()) {
                    break;
                }
            }
        }
        if (!refused.empty()) {
            why = refused;
            Status.setValue(std::string(statusText(Solver::Status::Unsupported)) + ": " + why);
            return Solver::Status::Unsupported;
        }
    }
#endif
    // a steady flow's inlets are the flow itself: who runs one has them
    const bool steadyRun = Solver::fillsItsSpace(run->model);
    if (!steadyRun && !run->model.inlets.empty() && !backend->capabilities().inlets) {
        why = backend->label() + " cannot run an inlet";
        Status.setValue(std::string(statusText(Solver::Status::Unsupported)) + ": " + why);
        return Solver::Status::Unsupported;
    }
    for (const auto& monitor : run->model.monitors) {
        if (Solver::ofAWall(monitor.kind) && !backend->capabilities().forces) {
            why = backend->label() + " cannot report the force on a part";
            Status.setValue(std::string(statusText(Solver::Status::Unsupported)) + ": " + why);
            return Solver::Status::Unsupported;
        }
    }
    run->session = backend->createSession();
    run->path = Results.getExchangeTempFile();
    run->writer = std::make_unique<ArchiveWriter>(run->path);
    run->index.backend = backend->name();
    run->index.version = availability.version;
    run->index.kind = steadyRun ? Solver::ResultKind::Fields : backend->capabilities().results;
    run->index.steady = run->model.analysis == Solver::Analysis::Steady;
    run->index.heat = run->model.heat;
    run->index.buoyancy = run->model.buoyancy;
    if (Solver::Material liquid; run->model.buoyancy && Solver::liquidOf(run->model, liquid)) {
        run->index.expansion = liquid.expansion;
    }
    if (run->model.turbulence == Solver::Turbulence::KOmegaSST) {
        run->index.turbulence = "KOmegaSST";
        const Solver::OpenFoam::WallLayers layers =
            Solver::OpenFoam::wallLayers(run->model, run->model.resolution);
        run->index.wallLayers = layers.count;
        run->index.firstLayer = layers.first;
    }
    if (steadyRun) {
        for (std::size_t i = 0; i < run->model.inlets.size(); ++i) {
            run->index.reynolds = std::max(run->index.reynolds, Solver::reynolds(run->model, i));
        }
    }
    if (steadyRun) {
        for (const auto& inlet : run->model.inlets) {
            run->index.openings.push_back({inlet.source, false});
        }
        for (const auto& outlet : run->model.outlets) {
            run->index.openings.push_back({outlet.source, true});
        }
    }
    for (const auto& wall : run->model.heatedWalls) {
        run->index.heatedWalls.push_back(wall.source);
    }
    run->index.signature = Solver::signature(run->model);
    run->index.spacing = run->model.resolution * 1000.0;
    if (run->model.farResolution > run->model.resolution) {
        run->index.farSpacing = run->model.farResolution * 1000.0;
    }
    run->index.fed = !steadyRun && !run->model.inlets.empty();
    for (const auto& monitor : run->model.monitors) {
        run->index.monitors.push_back({monitor.source, monitor.kind, monitor.reference});
    }
    for (std::size_t wall : moved) {
        run->index.bodies.push_back(run->model.walls[wall].source);
    }
#ifdef FLUID_WITH_ASSEMBLY
    if (driven) {
        run->together = std::make_unique<Together>();
        run->together->assembly = assembly;
        run->together->simulation = Mechanism.getValue();
        for (auto* child : Group.getValues()) {
            if (auto* body = freecad_cast<FreeBody*>(child)) {
                run->together->moved.push_back(body->Part.getValue());
            }
        }
        for (std::size_t wall : moved) {
            run->together->centres.push_back(run->model.walls[wall].mass.centre);
        }
        run->session->drive(&run->together->exchange);
    }
#endif
    active = std::move(run);
    Status.setValue("Running");
    active->thread = std::thread([run = active.get()] {
        // The parameters are the main thread's, and this is not it: what the
        // run needs of them its session read when it was made. A read from
        // here is named in the log, and refused where a rig lists this
        // launcher in FC_PARAM_WORKER_STRICT (Base/Parameter.h)
        ParameterWorkerScope scope("FluidRun");
        run->body();
    });
#ifdef FLUID_WITH_ASSEMBLY
    if (active->together) {
        Together& together = *active->together;
        if (together.assembly->startSimulation(together.simulation, &together) != 0) {
            together.exchange.done();
            active->cancel.store(true);
            active->thread.join();
            active.reset();
            why = "the mechanism's simulation could not be started";
            Status.setValue(std::string(statusText(Solver::Status::Failed)) + ": " + why);
            return Solver::Status::Failed;
        }
    }
#endif
    return Solver::Status::Ok;
}

struct Study::WallCache
{
    double spacing = 0.0;
    std::uint64_t signature = 0;
    std::vector<WallPoint> fixed;
    std::vector<std::vector<WallPoint>> moved;  // as a frame's bodies come
};

std::vector<WallPoint> Study::wallPointsAt(const std::vector<Solver::Motion>& bodies,
                                           double spacing) const
{
    std::uint64_t signature = 0;
    try {
        if (const auto* kept = results()) {
            signature = kept->index().signature;
        }
    }
    catch (const Base::Exception&) {
        signature = 0;
    }
    if (!wallCache || wallCache->spacing != spacing || wallCache->signature != signature) {
        auto cache = std::make_shared<WallCache>();
        cache->spacing = spacing;
        cache->signature = signature;
        try {
            const Solver::Model model = buildModel();
            const auto moved = Solver::freeWalls(model);
            for (std::size_t i = 0; i < model.walls.size(); ++i) {
                // the model's metres to the particles' mm
                Solver::Surface surface = model.walls[i].surface;
                for (auto& point : surface.points) {
                    for (double& x : point) {
                        x *= 1000.0;
                    }
                }
                auto points = wallPointsOf(surface, 0.5 * spacing);
                if (std::ranges::find(moved, i) != moved.end()) {
                    cache->moved.push_back(std::move(points));
                }
                else {
                    cache->fixed.insert(cache->fixed.end(), points.begin(), points.end());
                }
            }
        }
        catch (const Base::Exception&) {
            cache->fixed.clear();
            cache->moved.clear();
        }
        wallCache = cache;
    }
    std::vector<WallPoint> points = wallCache->fixed;
    // a frame of another model's run moves other parts: then the fixed
    // walls alone
    if (bodies.size() != wallCache->moved.size()) {
        return points;
    }
    for (std::size_t k = 0; k < bodies.size(); ++k) {
        const Solver::Motion& motion = bodies[k];
        const Base::Rotation turn(motion.rotation[0],
                                  motion.rotation[1],
                                  motion.rotation[2],
                                  motion.rotation[3]);
        for (const WallPoint& point : wallCache->moved[k]) {
            Base::Vector3d at(point.at[0], point.at[1], point.at[2]);
            Base::Vector3d out(point.out[0], point.out[1], point.out[2]);
            at = turn.multVec(at);
            out = turn.multVec(out);
            points.push_back({{at.x + motion.translation[0],
                               at.y + motion.translation[1],
                               at.z + motion.translation[2]},
                              {out.x, out.y, out.z}});
        }
    }
    return points;
}

Study::Progress Study::progress() const
{
    Progress progress;
    if (active) {
#ifdef FLUID_WITH_ASSEMBLY
        // the mechanism's run over, the fluid's has no more to take
        if (active->together && active->together->assembly->simulationProgress().done) {
            active->together->exchange.done();
        }
#endif
        progress.running = true;
        progress.done = active->done.load();
        progress.time = active->time.load();
        progress.frames = active->count.load();
    }
    return progress;
}

Study::Residuals Study::residuals(std::size_t from) const
{
    Residuals found;
    const auto take = [&](const std::vector<double>& rows) {
        const std::size_t width = found.fields.size() + 1;
        if (from * width < rows.size()) {
            found.rows.assign(rows.begin() + static_cast<std::ptrdiff_t>(from * width), rows.end());
        }
    };
    if (active) {
        const std::lock_guard<std::mutex> hold(active->residualLock);
        found.fields = active->live.fields;
        found.marks = active->live.marks;
        take(active->live.rows);
        return found;
    }
    const auto* kept = results();
    if (kept) {
        found.fields = kept->index().residualFields;
        found.marks = kept->index().residualMarks;
        take(kept->index().residuals);
    }
    return found;
}

void Study::cancel()
{
    if (active) {
        active->cancel.store(true);
#ifdef FLUID_WITH_ASSEMBLY
        if (active->together) {
            active->together->assembly->cancelSimulation();
            active->together->exchange.done();
        }
#endif
    }
}

Solver::Status Study::finish(std::string& why)
{
    if (!active) {
        why = "the study is not running";
        return Solver::Status::Failed;
    }
#ifdef FLUID_WITH_ASSEMBLY
    int mechanism = 0;
    if (active->together) {
        // the mechanism's first: it keeps its frames, and the fluid's run
        // ends where that did
        mechanism = active->together->assembly->finishSimulation();
        active->together->exchange.done();
    }
#endif
    if (active->thread.joinable()) {
        active->thread.join();
    }
#ifdef FLUID_WITH_ASSEMBLY
    if (mechanism != 0 && active->status == Solver::Status::Ok) {
        active->status = Solver::Status::Failed;
        active->why = "the mechanism's simulation failed";
    }
#endif
    const auto run = std::move(active);
    active.reset();
    why = run->why;
    if (run->status == Solver::Status::Ok) {
        Results.setValue(run->path.c_str(), "FluidResults.zip");
        Status.setValue(statusText(run->status));
    }
    else {
        Base::FileInfo(run->path).deleteFile();
        Status.setValue(why.empty() ? std::string(statusText(run->status))
                                    : std::string(statusText(run->status)) + ": " + why);
    }
    return run->status;
}

Solver::Status Study::run(std::string& why)
{
    const auto started = start(why);
    return started == Solver::Status::Ok ? finish(why) : started;
}

const ArchiveReader* Study::results() const
{
    if (Results.isEmpty()) {
        return nullptr;
    }
    const std::string path = Results.getValue();
    if (!reader || readerPath != path) {
        reader = std::make_unique<ArchiveReader>(path);
        readerPath = path;
    }
    return reader.get();
}

bool Study::isStale() const
{
    const auto* kept = results();
    if (!kept) {
        return false;
    }
    const Solver::Model model = buildModel();
    const std::uint64_t signature = kept->index().signature;
    return signature != Solver::signature(model) && signature != Solver::signature(model, true);
}

// ============================ InitialFluid =============================

PROPERTY_SOURCE(Fluid::InitialFluid, App::DocumentObject)

InitialFluid::InitialFluid()
{
    ADD_PROPERTY_TYPE(Volume, (nullptr), "Fluid", App::Prop_None,
                      "The solid that is full of fluid when the run starts");
    // water at 20 degrees: 998.2 kg/m^3, 1.002 mPa s
    ADD_PROPERTY_TYPE(Density, (998.2e-9), "Fluid", App::Prop_None, "The fluid's density");
    ADD_PROPERTY_TYPE(Viscosity, (1.002e-6), "Fluid", App::Prop_None,
                      "The fluid's dynamic viscosity");
}

// ============================== FreeBody ===============================

PROPERTY_SOURCE(Fluid::FreeBody, App::DocumentObject)

FreeBody::FreeBody()
{
    ADD_PROPERTY_TYPE(Part, (nullptr), "Body", App::Prop_None,
                      "The solid the fluid moves: a wall to it, held by nothing");
    ADD_PROPERTY_TYPE(Density, (0.0), "Body", App::Prop_None,
                      "The solid's density, the same all through");
}

// =============================== Monitor ===============================

PROPERTY_SOURCE(Fluid::Monitor, App::DocumentObject)

const char* Monitor::KindEnums[] = {"Height",      "Pressure", "Force",
                                    "Temperature", "Torque",   nullptr};

Monitor::Monitor()
{
    ADD_PROPERTY_TYPE(Kind, (0L), "Monitor", App::Prop_None,
                      "Height: of the fluid's surface above the point, against gravity. "
                      "Pressure: at the point. Force: the fluid's on the part, along the "
                      "direction. Temperature: at the point, of a study that follows the "
                      "fluid's heat. Torque: the fluid's on the part, about the line "
                      "through the point along the direction, right-handed");
    Kind.setEnums(KindEnums);
    ADD_PROPERTY_TYPE(Point, (Base::Vector3d()), "Monitor", App::Prop_None,
                      "Where, in the document's coordinates");
    ADD_PROPERTY_TYPE(Part, (nullptr), "Monitor", App::Prop_None,
                      "A force: the wall of the study the fluid's force is on");
    ADD_PROPERTY_TYPE(Direction, (Base::Vector3d(0.0, 0.0, 1.0)), "Monitor", App::Prop_None,
                      "A force: the way it is taken along, in the document's coordinates");
    ADD_PROPERTY_TYPE(Area, (0.0), "Monitor", App::Prop_None,
                      "A force in a free stream: the area its coefficient is taken over -- the "
                      "force over half the stream's density by its speed squared by this. 0: "
                      "the part's as the stream sees it");
}

// ============================== HeatedWall ==============================

PROPERTY_SOURCE(Fluid::HeatedWall, App::DocumentObject)

const char* HeatedWall::GivenEnums[] = {"Temperature", "Heat flux", nullptr};

HeatedWall::HeatedWall()
{
    ADD_PROPERTY_TYPE(Faces, (nullptr), "HeatedWall", App::Prop_None,
                      "The faces of a wall of the study that are heated; a part with no "
                      "face named: all of it");
    ADD_PROPERTY_TYPE(Given, (0L), "HeatedWall", App::Prop_None,
                      "What the faces are given by: the temperature they are held at, or "
                      "the heat they give the fluid an area");
    Given.setEnums(GivenEnums);
    ADD_PROPERTY_TYPE(Temperature, (293.15), "HeatedWall", App::Prop_None,
                      "The temperature the faces are held at");
    ADD_PROPERTY_TYPE(HeatFlux, (0.0), "HeatedWall", App::Prop_None,
                      "The heat the faces give the fluid an area; less than nothing takes "
                      "heat from it");
}

// ================================ Outlet ===============================

PROPERTY_SOURCE(Fluid::Outlet, App::DocumentObject)

Outlet::Outlet()
{
    ADD_PROPERTY_TYPE(Face, (nullptr), "Outlet", App::Prop_None,
                      "The flat face the fluid leaves through");
    ADD_PROPERTY_TYPE(Pressure, (0.0), "Outlet", App::Prop_None,
                      "The pressure the face is held at, over the surroundings'");
}

// ============================== FreeStream ==============================

PROPERTY_SOURCE(Fluid::FreeStream, App::DocumentObject)

const char* FreeStream::FlatEnums[] = {"No", "X", "Y", "Z", nullptr};

FreeStream::FreeStream()
{
    ADD_PROPERTY_TYPE(Direction, (Base::Vector3d(1.0, 0.0, 0.0)), "FreeStream", App::Prop_None,
                      "Which way the fluid streams. The box reaches up and down the stream along "
                      "the axis it follows most; where it leans across another, it comes in by "
                      "the box's face on that side too");
    ADD_PROPERTY_TYPE(Speed, (0.0), "FreeStream", App::Prop_None,
                      "How fast the fluid streams, far from the walls");
    ADD_PROPERTY_TYPE(Density, (998.2e-9), "FreeStream", App::Prop_None, "The fluid's density");
    ADD_PROPERTY_TYPE(Viscosity, (1.002e-6), "FreeStream", App::Prop_None,
                      "The fluid's dynamic viscosity");
    ADD_PROPERTY_TYPE(Temperature, (293.15), "FreeStream", App::Prop_None,
                      "The temperature the stream comes at, of a study that follows the "
                      "fluid's heat");
    ADD_PROPERTY_TYPE(Upstream, (5.0), "FreeStream", App::Prop_None,
                      "How far the box reaches upstream of the walls, in their size");
    ADD_PROPERTY_TYPE(Downstream, (15.0), "FreeStream", App::Prop_None,
                      "How far the box reaches downstream of the walls, in their size: "
                      "the wake has to leave it");
    ADD_PROPERTY_TYPE(Across, (5.0), "FreeStream", App::Prop_None,
                      "How far the box reaches to each side of the walls, in their size");
    ADD_PROPERTY_TYPE(FarCell, (0.0), "FreeStream", App::Prop_None,
                      "How large the cells far from the walls are; 0: eight times the "
                      "resolution, the walls' cells");
    ADD_PROPERTY_TYPE(Flat, (0L), "FreeStream", App::Prop_None,
                      "A flow in a plane, as past a long cylinder: along this axis the box is "
                      "only as thick as the walls, and the fluid slides along its two faces "
                      "there. The walls' size is then theirs in the plane");
    Flat.setEnums(FlatEnums);
    ADD_PROPERTY_TYPE(Wake, (0.0), "FreeStream", App::Prop_None,
                      "How far downstream of the walls the cells stay finer than far from "
                      "them, in the walls' size: where the eddies the walls shed are carried. "
                      "0: no further than the walls' own cells reach");
    ADD_PROPERTY_TYPE(WakeCell, (0.0), "FreeStream", App::Prop_None,
                      "How large the cells of the wake are; 0: twice the resolution");
}

// =============================== SolidPart ==============================

PROPERTY_SOURCE(Fluid::SolidPart, App::DocumentObject)

SolidPart::SolidPart()
{
    ADD_PROPERTY_TYPE(Part, (nullptr), "SolidPart", App::Prop_None,
                      "One of the study's walls: the heat goes through it");
    // (steel's, about)
    ADD_PROPERTY_TYPE(Conductivity, (50000.0), "SolidPart", App::Prop_None,
                      "How well the part conducts heat");
}

// ============================= TurningRegion ============================

PROPERTY_SOURCE(Fluid::TurningRegion, App::DocumentObject)

TurningRegion::TurningRegion()
{
    ADD_PROPERTY_TYPE(Region, (nullptr), "TurningRegion", App::Prop_None,
                      "A part drawn as a cylinder: where the region is, and the axis it "
                      "turns about. The walls in it turn with it");
    ADD_PROPERTY_TYPE(Revolutions, (0.0), "TurningRegion", App::Prop_None,
                      "Revolutions a minute, right-handed about the cylinder's axis");
    ADD_PROPERTY_TYPE(Joint, (nullptr), "TurningRegion", App::Prop_None,
                      "A revolute joint of an assembly, or the motion giving its speed: "
                      "the region turns as the joint does, about the same line, and "
                      "Revolutions is not read");
    ADD_PROPERTY_TYPE(Density, (998.2e-9), "TurningRegion", App::Prop_None,
                      "The fluid's density, of a study with no inlet to say it");
    ADD_PROPERTY_TYPE(Viscosity, (1.002e-6), "TurningRegion", App::Prop_None,
                      "The fluid's dynamic viscosity, of a study with no inlet to say it");
}

// ============================== MovingWall ==============================

PROPERTY_SOURCE(Fluid::MovingWall, App::DocumentObject)

MovingWall::MovingWall()
{
    ADD_PROPERTY_TYPE(Face, (nullptr), "MovingWall", App::Prop_None,
                      "The flat face of a wall that moves along itself");
    ADD_PROPERTY_TYPE(Speed, (0.0), "MovingWall", App::Prop_None, "How fast the face moves");
    ADD_PROPERTY_TYPE(Direction, (Base::Vector3d(1.0, 0.0, 0.0)), "MovingWall", App::Prop_None,
                      "Which way, in the document's coordinates: its part across the face "
                      "is left out");
    ADD_PROPERTY_TYPE(Density, (998.2e-9), "MovingWall", App::Prop_None,
                      "The fluid's density, where the study has no inlet to say it");
    ADD_PROPERTY_TYPE(Viscosity, (1.002e-6), "MovingWall", App::Prop_None,
                      "The fluid's dynamic viscosity, where the study has no inlet to say it");
    ADD_PROPERTY_TYPE(Turns, (false), "MovingWall", App::Prop_None,
                      "The face turns in itself about an axis, as a shaft's does, instead "
                      "of moving along itself");
    ADD_PROPERTY_TYPE(Axis, (Base::Vector3d(0.0, 0.0, 1.0)), "MovingWall", App::Prop_None,
                      "The axis a face that turns turns about, in the document's coordinates");
    ADD_PROPERTY_TYPE(Centre, (Base::Vector3d(0.0, 0.0, 0.0)), "MovingWall", App::Prop_None,
                      "A point of the axis, mm");
    ADD_PROPERTY_TYPE(Revolutions, (0.0), "MovingWall", App::Prop_None,
                      "Revolutions a minute of a face that turns, right-handed about the axis");
    ADD_PROPERTY_TYPE(Joint, (nullptr), "MovingWall", App::Prop_None,
                      "A revolute joint of an assembly, or the motion giving its speed: a "
                      "face that turns turns as the joint does, about the same line, and "
                      "Revolutions is not read");
}

// ================================ Inlet ================================

PROPERTY_SOURCE(Fluid::Inlet, App::DocumentObject)

const char* Inlet::GivenEnums[] = {"Speed", "Flow rate", "Pressure", nullptr};

Inlet::Inlet()
{
    ADD_PROPERTY_TYPE(Face, (nullptr), "Inlet", App::Prop_None,
                      "The flat face the fluid comes in through");
    ADD_PROPERTY_TYPE(Given, (0L), "Inlet", App::Prop_None,
                      "What the fluid comes in by: its speed, its flow rate, or -- of a "
                      "fluid that fills its space -- the total pressure at the face, what "
                      "comes in then being what the flow lets in");
    Given.setEnums(GivenEnums);
    ADD_PROPERTY_TYPE(Velocity, (0.0), "Inlet", App::Prop_None,
                      "The fluid's speed through the face, the same all over it");
    ADD_PROPERTY_TYPE(FlowRate, (0.0), "Inlet", App::Prop_None,
                      "What comes in through the face, of an inlet given by its flow "
                      "rate: the same speed all over the face");
    ADD_PROPERTY_TYPE(Pressure, (0.0), "Inlet", App::Prop_None,
                      "The total pressure at the face over the surroundings', of an inlet "
                      "given by its pressure");
    ADD_PROPERTY_TYPE(Reversed, (false), "Inlet", App::Prop_None,
                      "The fluid goes out of the solid the face is of; or the other way");
    ADD_PROPERTY_TYPE(Density, (998.2e-9), "Inlet", App::Prop_None, "The fluid's density");
    ADD_PROPERTY_TYPE(Viscosity, (1.002e-6), "Inlet", App::Prop_None,
                      "The fluid's dynamic viscosity");
    ADD_PROPERTY_TYPE(StartTime, (0.0), "Inlet", App::Prop_None, "From when the fluid comes");
    ADD_PROPERTY_TYPE(EndTime, (0.0), "Inlet", App::Prop_None,
                      "Until when: not after the start, to the run's end");
    ADD_PROPERTY_TYPE(Temperature, (293.15), "Inlet", App::Prop_None,
                      "The temperature the fluid comes in at, of a study that follows its "
                      "heat");
}
