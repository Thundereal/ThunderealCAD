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
#include <algorithm>
#include <cmath>
#include <BRep_Builder.hxx>
#include <TopoDS_Compound.hxx>
#include <BRep_Tool.hxx>
#include <TopExp.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Edge.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS_Iterator.hxx>
#include <BRepGProp.hxx>
#include <GProp_GProps.hxx>
#endif


#include <boost/algorithm/string/predicate.hpp>
#include <BRepTools_History.hxx>
#include <TopTools_ListOfShape.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepExtrema_DistShapeShape.hxx>
#include <Precision.hxx>

#include "FeatureDressUp.h"
#include "Body.h"
#include "FeatureBase.h"
#include <Mod/Part/App/TopoShapeOpCode.h>
#include <Base/Console.h>
#include <App/Document.h>
#include <Base/Exception.h>
#include <Base/Sequencer.h>
#include <App/ElementNamingUtils.h>

FC_LOG_LEVEL_INIT("PartDesign",true,true)

using namespace PartDesign;

namespace PartDesign {


PROPERTY_SOURCE(PartDesign::DressUp, PartDesign::FeatureAddSub)

DressUp::DressUp()
{
    ADD_PROPERTY_TYPE(DressUpShape,(TopoDS_Shape()),"Base",
            (App::PropertyType)(App::Prop_NoPersist|App::Prop_Output), nullptr);

    ADD_PROPERTY(Base,(nullptr));
    Placement.setStatus(App::Property::ReadOnly, true);

    ADD_PROPERTY_TYPE(SupportTransform,(false),"Base", App::Prop_None,
            "Include the base additive/subtractive shape when used in pattern features.\n"
            "If disabled, only the dressed part of the shape is used for patterning.");

    AddSubShape.setStatus(App::Property::Output, true);

    AddSubType.setStatus(App::Property::Hidden, true);
    AddSubType.setStatus(App::Property::ReadOnly, true);

    // Never in a file, and a worker's recompute brings them back
    // (docs/WorkerProcess.md sec 124)
    const auto failedType = static_cast<App::PropertyType>(
        App::Prop_WorkerResult | App::Prop_Output | App::Prop_Hidden | App::Prop_ReadOnly);
    ADD_PROPERTY_TYPE(FailedEdges, (), "Base", failedType,
            "The edges whose dress-up failed in the last recompute, or whose reference is\n"
            "gone: the result holds the others'.");
    ADD_PROPERTY_TYPE(FailedShape, (TopoDS_Shape()), "Base", failedType,
            "The faces the failed edges' dress-ups had when they last were made.");
}

void DressUp::seedMadeFaces(const std::vector<std::string> &names)
{
    // The faces an edge's dress-up has in the result this recompute
    // replaces -- the one the file brought, after a reopen -- for an edge
    // whose faces this session has not made: its reference gone at the
    // first recompute, its fillet face was gone too, where an erroring
    // feature had kept it (docs/HandsOnQueue.md entry 160). A face of the
    // result whose history leads to the edge's name, as the link keeps it,
    // is the edge's.
    TopoShape last = Shape.getShape();
    if (last.isNull() || !last.getElementMapSize())
        return;
    last.setPlacement(Base::Placement());
    const auto shadows = Base.getShadowSubs();
    std::vector<Data::MappedName> faceNames;
    for (const auto &name : names) {
        if (madeFaces.count(name))
            continue;
        std::string mapped;
        for (const auto &v : shadows) {
            if (v.second == name && !v.first.empty()) {
                mapped = Data::newElementName(v.first.c_str());
                break;
            }
        }
        const char *edgeName = mapped.empty() ? nullptr : Data::isMappedElement(mapped.c_str());
        if (!edgeName || !edgeName[0])
            continue;
        if (faceNames.empty()) {
            int count = last.countSubShapes(TopAbs_FACE);
            for (int i = 1; i <= count; ++i)
                faceNames.push_back(last.getMappedName(Data::IndexedName::fromConst("Face", i)));
        }
        BRep_Builder builder;
        TopoDS_Compound comp;
        builder.MakeCompound(comp);
        bool any = false;
        const Data::MappedName edge(edgeName);
        for (std::size_t i = 0; i < faceNames.size(); ++i) {
            if (!faceNames[i])
                continue;
            // The edge is where the face's history ends, or a step on the
            // way: an edge whose name carries the dress-up's own tag, and
            // sources of its own (one a cut made of two), is gone through
            // to its first source (Fillet011 in scanner.FCStd, entry 160)
            Data::MappedName original;
            std::vector<Data::MappedName> history;
            last.getElementHistory(faceNames[i], &original, &history);
            bool hit = original && original == edge;
            for (const auto &step : history)
                hit = hit || step == edge;
            if (hit) {
                builder.Add(comp, last.getSubShape(TopAbs_FACE, static_cast<int>(i) + 1));
                any = true;
            }
        }
        if (any)
            madeFaces[name] = comp;
    }
}

TopoDS_Shape DressUp::getMadeFaces(const std::string &edge) const
{
    auto it = madeFaces.find(edge);
    // a missing one by the name it had when its faces were made
    if (it == madeFaces.end() && boost::starts_with(edge, Data::missingPrefix()))
        it = madeFaces.find(edge.substr(Data::missingPrefix().size()));
    return it == madeFaces.end() ? TopoDS_Shape() : it->second;
}

void DressUp::setFailedEdges(const std::vector<std::string> &names)
{
    seedMadeFaces(names);
    BRep_Builder builder;
    TopoDS_Compound comp;
    builder.MakeCompound(comp);
    bool any = false;
    for (const auto &name : names) {
        auto it = madeFaces.find(name);
        if (it != madeFaces.end() && !it->second.IsNull()) {
            builder.Add(comp, it->second);
            any = true;
        }
    }
    FailedEdges.setValues(names);
    FailedShape.setValue(any ? TopoDS_Shape(comp) : TopoDS_Shape());
}

void DressUp::setFailedEdges(const TopoShape &baseShape, const std::vector<TopoShape> &edges,
                             const Part::TopoShape::FilletPartial &partial,
                             const std::vector<std::string> &missing,
                             std::vector<std::string> &failedNames)
{
    // before the faces made now: those are the edges that did not fail
    seedMadeFaces(missing);
    failedNames = missing;
    for (std::size_t k = 0; k < edges.size(); ++k) {
        int index = baseShape.findShape(edges[k].getShape());
        if (index <= 0)
            continue;
        std::string name = "Edge" + std::to_string(index);
        if (std::find(partial.failed.begin(), partial.failed.end(), static_cast<int>(k))
                != partial.failed.end())
            failedNames.push_back(name);
        else if (k < partial.faces.size() && !partial.faces[k].IsNull())
            madeFaces[name] = partial.faces[k];
    }
    setFailedEdges(failedNames);
}

bool DressUp::removeSlivers(TopoShape &baseShape, std::vector<TopoShape> &edges,
                            const std::vector<int> &failed, double maxWidth,
                            std::vector<TopoDS_Shape> &extra,
                            std::vector<std::string> &removed) const
{
    std::vector<TopoShape> at;
    for (int i : failed) {
        if (i >= 0 && i < static_cast<int>(edges.size()))
            at.push_back(edges[i]);
    }
    TopoShape freed(0, getDocument()->getStringHasher());
    Handle(BRepTools_History) history;
    std::vector<TopoShape> slivers;
    if (!freed.makESliverFree(baseShape, at, maxWidth, &history, &slivers) || history.IsNull())
        return false;
    return adoptRemoval(baseShape, edges, extra, removed, freed, history, slivers);
}

bool DressUp::removeFeatures(TopoShape &baseShape, std::vector<TopoShape> &edges,
                             const std::vector<int> &failed, double reach,
                             std::vector<TopoDS_Shape> &extra,
                             std::vector<std::string> &removed,
                             TopoShape &pockets, TopoShape &bosses) const
{
    std::vector<TopoShape> at;
    for (int i : failed) {
        if (i >= 0 && i < static_cast<int>(edges.size()))
            at.push_back(edges[i]);
    }
    auto hasher = getDocument()->getStringHasher();
    TopoShape freed(0, hasher);
    Handle(BRepTools_History) history;
    std::vector<TopoShape> features;
    TopoShape cutBack(0, hasher), fuseBack(0, hasher);
    if (!freed.makEFeatureFree(baseShape, at, reach, &history, &features, &cutBack, &fuseBack)
            || history.IsNull())
        return false;
    if (!adoptRemoval(baseShape, edges, extra, removed, freed, history, features))
        return false;
    pockets = cutBack;
    bosses = fuseBack;
    return true;
}

TopoShape DressUp::putBackFeatures(const TopoShape &shape, const TopoShape &pockets,
                                   const TopoShape &bosses) const
{
    auto hasher = getDocument()->getStringHasher();
    TopoShape result = shape;
    try {
        if (!pockets.isNull() && pockets.hasSubShape(TopAbs_SOLID))
            result = TopoShape(0, hasher).makEBoolean(Part::OpCodes::Cut, {result, pockets});
        if (!bosses.isNull() && bosses.hasSubShape(TopAbs_SOLID))
            result = TopoShape(0, hasher).makEBoolean(Part::OpCodes::Fuse, {result, bosses});
    }
    catch (Base::Exception &) {
        return TopoShape();
    }
    catch (Standard_Failure &) {
        return TopoShape();
    }
    if (result.isNull() || result.countSubShapes(TopAbs_SOLID) != shape.countSubShapes(TopAbs_SOLID)
            || !TopoShape::isMadeClean(result.getShape(), shape.getShape()))
        return TopoShape();
    return result;
}

bool DressUp::adoptRemoval(TopoShape &baseShape, std::vector<TopoShape> &edges,
                           std::vector<TopoDS_Shape> &extra,
                           std::vector<std::string> &removed, const TopoShape &freed,
                           const Handle(BRepTools_History) &history,
                           const std::vector<TopoShape> &faces)
{
    // A sub-shape of the old base as it is in the new one: itself where the
    // removal left it, null where it went or was split
    auto mapped = [&](const TopoDS_Shape &s) {
        if (s.IsNull() || history->IsRemoved(s))
            return TopoDS_Shape();
        const TopTools_ListOfShape &modified = history->Modified(s);
        if (modified.IsEmpty())
            return s;
        return modified.Extent() == 1 ? modified.First() : TopoDS_Shape();
    };
    std::vector<TopoShape> freedEdges;
    for (const auto &e : edges) {
        TopoDS_Shape edge = mapped(e.getShape());
        if (edge.IsNull() && !history->IsRemoved(e.getShape())) {
            // Split in pieces -- a removal that rebuilds the edge's face can
            // cut it where the faces taken out met it: the piece through its
            // middle. The pieces run on into each other, and a fillet on one
            // takes them all (its contour follows them)
            BRepAdaptor_Curve curve(TopoDS::Edge(e.getShape()));
            BRepBuilderAPI_MakeVertex middle(
                curve.Value(0.5 * (curve.FirstParameter() + curve.LastParameter())));
            double best = Precision::Infinite();
            for (const auto &piece : history->Modified(e.getShape())) {
                if (piece.ShapeType() != TopAbs_EDGE)
                    continue;
                BRepExtrema_DistShapeShape dist(piece, middle.Shape());
                if (dist.IsDone() && dist.Value() < best) {
                    best = dist.Value();
                    edge = piece;
                }
            }
            if (best > Precision::Confusion())
                edge.Nullify();
        }
        if (edge.IsNull() || !freed.findShape(edge))
            return false;
        freedEdges.emplace_back(edge);
    }
    for (auto &s : extra) {
        s = mapped(s);
        if (!s.IsNull() && !freed.findShape(s))
            s.Nullify();
    }

    removed.clear();
    for (const auto &face : faces)
        removed.push_back("Face" + std::to_string(baseShape.findShape(face.getShape())));
    edges = std::move(freedEdges);
    baseShape = freed;
    return true;
}

App::DocumentObjectExecReturn *DressUp::failedEdgesError(const char *what,
                                                         const std::vector<std::string> &names)
{
    if (names.empty())
        return nullptr;
    std::string why = what;
    for (std::size_t i = 0; i < names.size(); ++i) {
        why += i ? ", " : " ";
        why += names[i];
    }
    return new App::DocumentObjectExecReturn(why);
}

App::DocumentObjectExecReturn *DressUp::missingEdgesError(const char *what,
                                                          const std::vector<std::string> &names)
{
    if (names.empty())
        return nullptr;
    // A recompute takes no guess for a reference that is gone, it says
    // which and that it is missing; the guess is the panel's, on edit (the
    // user, 2026-12-13)
    std::string why = what;
    why += names.size() == 1 ? ": missing reference" : ": missing references";
    for (std::size_t i = 0; i < names.size(); ++i) {
        why += i ? ", " : " ";
        const char *name = names[i].c_str();
        if (boost::starts_with(name, Data::missingPrefix()))
            name += Data::missingPrefix().size();
        why += name;
    }
    return new App::DocumentObjectExecReturn(why);
}

App::DocumentObjectExecReturn *DressUp::refusedWholeError(
    const char *what, const char *together, const TopoShape &baseShape,
    const std::vector<TopoShape> &edges, const Part::TopoShape::FilletPartial &partial,
    const std::vector<std::string> &missing)
{
    // A build that is done has the faces of its edges; one that stopped
    // before the edges were tried has no entry for them
    if (partial.faces.size() != edges.size()
            || std::any_of(partial.faces.begin(), partial.faces.end(),
                           [](const TopoDS_Shape &faces) { return !faces.IsNull(); }))
        return nullptr;
    if (partial.failed.empty() && edges.size() < 2)
        return nullptr;
    std::vector<std::string> failedNames;
    setFailedEdges(baseShape, edges, partial, missing, failedNames);
    if (!partial.failed.empty())
        return failedEdgesError(what, failedNames);
    return new App::DocumentObjectExecReturn(together);
}

short DressUp::mustExecute() const
{
    if (Base.getValue() && Base.getValue()->isTouched())
        return 1;
    return PartDesign::FeatureAddSub::mustExecute();
}

void DressUp::positionByBaseFeature()
{
    // The object the shape comes from: BaseFeature in a body, Base's object
    // for a dress-up outside one, whose BaseFeature is null -- its result was
    // left at the origin (upstream 5a47138994, for Thickness).
    Part::Feature *base = getBaseObject(/* silent = */ true);
    if (base)
        this->Placement.setValue(base->Placement.getValue());
}

Part::Feature *DressUp::getBaseObject(bool silent) const
{
    Part::Feature *rv = Feature::getBaseObject(/* silent = */ true);
    if (rv) {
        return rv;
    }

    const char* err = nullptr;
    App::DocumentObject* base = Base.getValue();
    if (base) {
        if(base->isDerivedFrom(Part::Feature::getClassTypeId())) {
            rv = static_cast<Part::Feature*>(base);
        } else {
            err = "Linked object is not a Part object";
        }
    } else {
        err = "No Base object linked";
    }

    if (!silent && err) {
        THROWM(Base::RuntimeError, err)
    }

    return rv;
}

// Whether a reference of Base is a vertex, the old style name 'ref' with or
// without the missing element prefix
static bool isVertexReference(const std::string &ref)
{
    const char *element = Data::findElementName(ref.c_str());
    if (!element)
        return false;
    if (boost::starts_with(element, Data::missingPrefix()))
        element += Data::missingPrefix().size();
    return boost::starts_with(element, "Vertex");
}

std::vector<TopoShape> DressUp::getContinuousEdges(const TopoShape &shape,
                                                   std::vector<std::string> *missing) {
    std::vector<TopoShape> ret;
    std::unordered_set<TopoDS_Shape, Part::ShapeHasher, Part::ShapeHasher> shapeSet;

    auto addEdge = [&](const TopoDS_Shape &subshape, const std::string &ref) {
        if (!shapeSet.insert(subshape).second)
            return;

        auto faces = shape.findAncestorsShapes(subshape, TopAbs_FACE);
        if(faces.size() != 2) {
            FC_WARN(getFullName() << ": skip edge " 
                    << ref << " with less two attaching faces");
            return;
        }
        const TopoDS_Shape& face1 = faces.front();
        const TopoDS_Shape& face2 = faces.back();
        GeomAbs_Shape cont = BRep_Tool::Continuity(TopoDS::Edge(subshape),
                                                    TopoDS::Face(face1),
                                                    TopoDS::Face(face2));
        if (cont != GeomAbs_C0) {
            FC_WARN(getFullName() << ": skip edge "
                    << ref << " that is not C0 continuous");
            return;
        }
        ret.push_back(subshape);
    };

    for(const auto &v : Base.getShadowSubs()) {
        TopoDS_Shape subshape;
        const auto &ref = v.first.size()?v.first:v.second;
        // A vertex names a corner of the fillet (Fillet::Corners), which
        // skips one that has gone itself
        if (isVertexReference(v.second))
            continue;
        subshape = shape.getSubShape(ref.c_str(), true);
        if(subshape.IsNull()) {
            if (missing) {
                missing->push_back(v.second);
                continue;
            }
            FC_THROWM(Base::CADKernelError, "Invalid edge link: " << v.second);
        }

        if (subshape.ShapeType() == TopAbs_EDGE)
            addEdge(subshape, ref);
        // A solid stands for all its edges (upstream f87d968447), as a face
        // or a wire does for its own; a skipped one names its reference
        else if(subshape.ShapeType() == TopAbs_FACE || subshape.ShapeType() == TopAbs_WIRE
                || subshape.ShapeType() == TopAbs_SOLID) {
            for(TopExp_Explorer exp(subshape,TopAbs_EDGE);exp.More();exp.Next())
                addEdge(exp.Current(), ref);
        } else
            FC_WARN(getFullName() << ": skip invalid shape '"
                    << ref << "' with type " << TopoShape::shapeName(subshape.ShapeType()));
    }
    return ret;
}

std::vector<TopoShape> DressUp::getFaces(const TopoShape &shape) {
    std::vector<TopoShape> ret;
    const auto &vals = Base.getSubValues();
    const auto &subs = Base.getShadowSubs();
    size_t i=0;
    for(auto &val : vals) {
        if(!boost::starts_with(val,"Face"))
            continue;
        auto &sub = subs[i++];
        auto &ref = sub.first.size()?sub.first:val;
        TopoShape subshape;
        try {
            subshape = shape.getSubTopoShape(ref.c_str());
        }catch(...)
        {
        }

        if(subshape.isNull()) {
            FC_ERR(getFullName() << ": invalid face reference '" << ref << "'");
            THROWM(Part::NullShapeException, "Invalid Invalid face link");
        }

        if(subshape.shapeType() != TopAbs_FACE) {
            FC_WARN(getFullName() << ": skip invalid shape '"
                    << ref << "' with type " << subshape.shapeName());
            continue;
        }
        ret.push_back(subshape);
    }
    return ret;
}

void DressUp::onChanged(const App::Property* prop)
{
    // the BaseFeature property should track the Base and vice-versa as long as
    // the feature is inside a body (aka BaseFeature is nonzero)
    if (prop == &BaseFeature) {
        if (BaseFeature.getValue()
                && Base.getValue()
                && Base.getValue() != BaseFeature.getValue()) {
            
            auto subs = Base.getSubValues(false);
            auto shadows = Base.getShadowSubs();
            Base.setValue (BaseFeature.getValue(),std::move(subs),std::move(shadows));
        }
    } else if (prop == &Base) {
        // track the vice-versa changes, within the body: a Base outside it
        // made the BaseFeature, the body's chain then running out of it --
        // removing this feature made the outside object the body's Tip, and
        // the next recompute crashed. The body's own base object, picked
        // outside, stands for the FeatureBase that holds it inside.
        auto base = Base.getValue();
        if (BaseFeature.getValue() && base && base != BaseFeature.getValue()) {
            auto body = Body::findBodyOf(this);
            if (!body || body->hasObject(base)) {
                BaseFeature.setValue(base);
            }
            else if (base == body->BaseFeature.getValue()) {
                auto first = body->Group.getValues().empty()
                    ? nullptr : body->Group.getValues().front();
                auto holder = Base::freecad_dynamic_cast<FeatureBase>(first);
                if (holder && holder->BaseFeature.getValue() == base) {
                    // the same sub-elements: the FeatureBase has the base's shape
                    Base.setValue(holder, Base.getSubValues(false));
                }
            }
        }
    } else if (prop == &Shape || prop == &SupportTransform) {
        if (!getDocument()->testStatus(App::Document::Restoring) &&
            !getDocument()->isPerformingTransaction())
        {
            // AddSubShape in DressUp acts as a shape cache. And here we shall
            // invalidate the cache upon changes in Shape. Other features
            // (currently only feature Transformed) shall call getAddSubShape()
            // to rebuild the cache. This allow us to perform expensive
            // calculation of AddSubShape only when necessary.
            AddSubShape.setValue(Part::TopoShape());
        }
    }
    if (prop == &Shape || prop == &AddSubShape) {
        addSubChecked = false;
    }

    Feature::onChanged(prop);

}

void DressUp::onBaseFeatureRerouted(App::DocumentObject* oldBase, App::DocumentObject* newBase)
{
    // Relinked before BaseFeature moves; onChanged() then finds Base already
    // on the new base. Left alone, it would carry the removed feature's
    // element names over, and they resolve to nothing there.
    relinkToMatchingSubElements(Base, oldBase, newBase);
}

FeatureAddSub* DressUp::getAddSubSupport() const
{
    if (!SupportTransform.getValue()) {
        return nullptr;
    }
    // SupportTransform means transform the support together with
    // the dressing. So we need to find the previous support
    // feature (which must be of type FeatureAddSub), and skipping
    // any consecutive DressUp in-between.
    FeatureAddSub* base = nullptr;
    for (const Feature* current = this;; current = base) {
        base = Base::freecad_dynamic_cast<FeatureAddSub>(current->getBaseObject(true));
        if (!base) {
            FC_THROWM(Base::CADKernelError,
                      "Cannot find additive or subtractive support for " << getFullName());
        }
        if (!base->isDerivedFrom(DressUp::getClassTypeId())) {
            break;
        }
    }
    return base;
}

Part::TopoShape DressUp::getAddSubBase(FeatureAddSub* support) const
{
    Part::TopoShape baseShape;
    if (support) {
        baseShape = support->getBaseShape(true);
        baseShape.move(support->getLocation().Inverted());
    }
    else {
        baseShape = getBaseShape();
        baseShape.move(getLocation().Inverted());
    }
    return baseShape;
}

Part::TopoShape DressUp::makeAddSubShape(double tol) const
{
    std::vector<Part::TopoShape> shapes;
    Part::TopoShape shape = Shape.getShape();
    shape.setPlacement(Base::Placement());

    FeatureAddSub* base = getAddSubSupport();
    Part::TopoShape baseShape = getAddSubBase(base);
    if (base) {
        if (base->getAddSubType() == Additive) {
            if (!baseShape.isNull() && baseShape.hasSubShape(TopAbs_SOLID)) {
                shapes.push_back(shape.makECut(baseShape, nullptr, tol));
            }
            else {
                shapes.push_back(shape);
            }
        }
        else {
            BRep_Builder builder;
            TopoDS_Compound comp;
            builder.MakeCompound(comp);
            // push an empty compound to indicate null additive shape
            shapes.emplace_back(comp);
            if (!baseShape.isNull() && baseShape.hasSubShape(TopAbs_SOLID)) {
                shapes.push_back(baseShape.makECut(shape, nullptr, tol));
            }
            else {
                shapes.push_back(shape);
            }
        }
    }
    else {
        shapes.push_back(shape.makECut(baseShape, nullptr, tol));
        shapes.push_back(baseShape.makECut(shape, nullptr, tol));
    }

    // Make a compound to contain both additive and subtractive shape,
    // bceause a dressing (e.g. a fillet) can either be additive or
    // subtractive. And the dressup feature can contain mixture of both.
    return Part::TopoShape().makECompound(shapes);
}

namespace
{
// The volume, summed up from origin: of a scrap that is not quite closed it
// grows with the way there, and a part of 8559 with one 4000 away had 57 too
// much
double volumeOf(const TopoDS_Shape& shape, const gp_Pnt& origin)
{
    if (shape.IsNull()) {
        return 0.0;
    }
    GProp_GProps props(origin);
    BRepGProp::VolumeProperties(shape, props);
    return props.Mass();
}

TopoDS_Shape partOf(const Part::TopoShape& addsub, int index)
{
    TopoDS_Iterator it(addsub.getShape());
    for (; it.More() && index > 0; it.Next()) {
        --index;
    }
    return it.More() ? it.Value() : TopoDS_Shape();
}
}  // namespace

std::string DressUp::checkAddSubShape(const Part::TopoShape& addsub) const
{
    // The result and its base lie on each other but for the dress-up's own
    // faces, and a boolean of two such shapes may take a part for the whole:
    // a mirror of a fillet then made the part a second time, or left nothing
    // of it, and said nothing. Of 1719 fillets of one edge on 23 parts, each
    // cut from its base both ways, 51 were wrong. At 44 of them at most
    // 0.0005 of the part was left by one of the cuts, where the others left
    // all but the fillet; and at 30 of those both cuts gave the whole part,
    // so that the volumes added up. At the other 7 they do not: by more than
    // 1e-6 of the part, which is what they are known to, and by more than a
    // hundredth of what the fillet changes.
    if (addsub.isNull() || addsub.getShape().ShapeType() != TopAbs_COMPOUND) {
        return std::string();
    }
    FeatureAddSub* support = getAddSubSupport();
    const Part::TopoShape base = getAddSubBase(support);
    if (base.isNull() || !base.hasSubShape(TopAbs_SOLID)) {
        return std::string();
    }
    Part::TopoShape shape = Shape.getShape();
    shape.setPlacement(Base::Placement());
    const Base::Vector3d centre = base.getBoundBox().GetCenter();
    const gp_Pnt origin(centre.x, centre.y, centre.z);
    const double before = volumeOf(base.getShape(), origin);
    const double after = volumeOf(shape.getShape(), origin);
    const double smaller = std::min(before, after);
    if (smaller <= 0.0) {
        return std::string();
    }
    const double noise = 1e-6 * std::max(before, after);
    // with the support, one of the two alone is made
    const bool adds = !support || support->getAddSubType() == Additive;
    const bool takes = !support || !adds;
    const double added = adds ? volumeOf(partOf(addsub, 0), origin) : 0.0;
    const double taken = takes ? volumeOf(partOf(addsub, 1), origin) : 0.0;
    if (added < -noise || taken < -noise) {
        return "a boolean gave a shape inside out";
    }
    // what the two shapes have in common, by the one cut and the other
    if (keepsBase()
        && ((adds && after - added < 0.1 * smaller) || (takes && before - taken < 0.1 * smaller))) {
        return "a boolean took nearly the whole part for what the feature changes";
    }
    const double slack = std::max(noise, 0.01 * (added + taken));
    const double excess = added - taken - (after - before);
    if (support ? (adds ? excess < -slack : excess > slack) : std::fabs(excess) > slack) {
        return "what the feature adds and takes away is not its change of volume";
    }
    return std::string();
}

void DressUp::getAddSubShape(std::vector<std::pair<Part::TopoShape, Type> > &addsubshapes)
{
    Part::TopoShape res = AddSubShape.getShape();

    if(res.isNull()) {
        if (!SupportTransform.getValue() && Suppress.getValue()) {
            return;
        }
        try {
            AddSubShape.setValue(makeAddSubShape(0.0));
        } catch (Standard_Failure &e) {
            FC_THROWM(Base::CADKernelError, "Failed to calculate AddSub shape: "
                    << e.GetMessageString());
        }
        res = AddSubShape.getShape();
    }
    splitAddSubShape(res, addsubshapes);
}

void DressUp::getAddSubShape(std::vector<std::pair<Part::TopoShape, Type>>& addsubshapes,
                             bool again,
                             std::string& wrong)
{
    wrong.clear();
    std::vector<std::pair<Part::TopoShape, Type>> first;
    getAddSubShape(first);
    if (AddSubShape.getShape().isNull()) {
        return;  // suppressed
    }
    if (!addSubChecked) {
        try {
            addSubWrong = checkAddSubShape(AddSubShape.getShape());
        }
        catch (Standard_Failure&) {
            addSubWrong.clear();
        }
        catch (Base::Exception&) {
            // no base to look at any more, for shapes the file brought
            addSubWrong.clear();
        }
        addSubAgain = Part::TopoShape();
        addSubTriedAgain = false;
        addSubChecked = true;
    }
    if (again && !addSubWrong.empty() && !addSubTriedAgain) {
        addSubTriedAgain = true;
        // no more than a tenth of the fillet, which a cut would not see then
        const double size = getDressUpSize();
        const double largest = size > 0.0 ? 0.1 * size : 0.01;
        for (double tol : {0.0001, 0.0003, 0.001, 0.003, 0.01, 0.03}) {
            if (tol > largest) {
                break;
            }
            Base::Sequencer().checkAbort();
            try {
                Part::TopoShape res = makeAddSubShape(tol);
                if (checkAddSubShape(res).empty()) {
                    FC_LOG(getFullName() << ": added and removed shapes made with tolerance " << tol
                                         << ", without it " << addSubWrong);
                    addSubAgain = res;
                    break;
                }
            }
            catch (Base::AbortException&) {
                throw;
            }
            catch (Standard_Failure&) {
            }
            catch (Base::Exception&) {
            }
        }
    }
    if (again && !addSubAgain.isNull()) {
        splitAddSubShape(addSubAgain, addsubshapes);
        return;
    }
    wrong = addSubWrong;
    addsubshapes.insert(addsubshapes.end(), first.begin(), first.end());
}

void DressUp::splitAddSubShape(const Part::TopoShape& res,
                               std::vector<std::pair<Part::TopoShape, Type>>& addsubshapes)
{
    if(res.isNull())
        THROWM(Part::NullShapeException, "Null AddSub shape");

    if(res.getShape().ShapeType() != TopAbs_COMPOUND) {
        addsubshapes.emplace_back(res, Additive);
    } else {
        int count = res.countSubShapes(TopAbs_SHAPE);
        if(!count)
            THROWM(Part::NullShapeException, "Null AddSub shape");
        if(count) {
            Part::TopoShape s = res.getSubTopoShape(TopAbs_SHAPE, 1);
            if(!s.isNull() && s.hasSubShape(TopAbs_SOLID))
                addsubshapes.emplace_back(s, Additive);
        }
        if(count > 1) {
            Part::TopoShape s = res.getSubTopoShape(TopAbs_SHAPE, 2);
            if(!s.isNull() && s.hasSubShape(TopAbs_SOLID))
                addsubshapes.emplace_back(s, Subtractive);
        }
    }
}
}
