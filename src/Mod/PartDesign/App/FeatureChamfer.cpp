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
# include <BRepAlgo.hxx>
# include <BRepFilletAPI_MakeChamfer.hxx>
# include <TopExp.hxx>
# include <TopoDS.hxx>
# include <TopoDS_Edge.hxx>
# include <TopTools_IndexedDataMapOfShapeListOfShape.hxx>
# include <TopTools_ListOfShape.hxx>
# include <ShapeFix_Shape.hxx>
# include <ShapeFix_ShapeTolerance.hxx>
# include <Standard_Version.hxx>
#endif

#include <set>

#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/ProgramVersion.h>
#include <Base/Reader.h>
#include <App/Document.h>
#include <Base/Tools.h>
#include <Mod/Part/App/OCCTFork.h>
#include <Mod/Part/App/PropertyTopoShape.h>
#include <Mod/Part/App/TopoShape.h>

#include "FeatureChamfer.h"


FC_LOG_LEVEL_INIT("PartDesign",true,true)

using namespace PartDesign;


PROPERTY_SOURCE(PartDesign::Chamfer, PartDesign::DressUp)

const char* ChamferTypeEnums[] = {"Equal distance", "Two distances", "Distance and Angle", nullptr};
const App::PropertyQuantityConstraint::Constraints Chamfer::floatSize = {0.0, FLT_MAX, 0.1};
const App::PropertyAngle::Constraints Chamfer::floatAngle = {0.0, 180.0, 1.0};

static App::DocumentObjectExecReturn *validateParameters(int chamferType, double size, double size2, double angle);

Chamfer::Chamfer()
{
    ADD_PROPERTY_TYPE(ChamferType, (0L), "Chamfer", App::Prop_None, "Type of chamfer");
    ChamferType.setEnums(ChamferTypeEnums);

    ADD_PROPERTY_TYPE(Size, (1.0), "Chamfer", App::Prop_None, "Size of chamfer");
    Size.setUnit(Base::Unit::Length);
    Size.setConstraints(&floatSize);

    ADD_PROPERTY_TYPE(Size2, (1.0), "Chamfer", App::Prop_None, "Second size of chamfer");
    Size2.setUnit(Base::Unit::Length);
    Size2.setConstraints(&floatSize);

    ADD_PROPERTY_TYPE(Angle, (45.0), "Chamfer", App::Prop_None, "Angle of chamfer");
    Angle.setUnit(Base::Unit::Angle);
    Angle.setConstraints(&floatAngle);

    ADD_PROPERTY_TYPE(FlipDirection, (false), "Chamfer", App::Prop_None, "Flip direction");
    ADD_PROPERTY_TYPE(UseAllEdges, (false), "Chamfer", App::Prop_None,
             "Chamfer all edges if true, else use only those edges in Base property.\n"
             "If true, then this overrides any edge changes made to the Base property or in the dialog.\n");

    ADD_PROPERTY_TYPE(RemoveSlivers, (true), "Chamfer", App::Prop_None,
             "Where the chamfer of an edge fails: take out the faces narrower than a quarter of\n"
             "its size at its ends -- most often a step left between two features meant to\n"
             "meet -- their neighbours extended over them, and chamfer again. Kept only when\n"
             "fewer chamfers fail; the faces taken out are reported.");

    ADD_PROPERTY_TYPE(PastFeatures, (true), "Chamfer", App::Prop_None,
             "Where the chamfer of an edge fails, and RemoveSlivers did not help: take out\n"
             "the features near it -- a pocket or a boss within its size of the edge, that\n"
             "its chamfer runs into -- chamfer, and put them back, a pocket then cutting into\n"
             "the chamfer. Kept only when fewer chamfers fail; the faces taken out are reported.");

    ADD_PROPERTY(ChamferInfo,());
    ChamferInfo.connectLinkProperty(Base);

    // Output: a colour changes no shape. A file without it gives every
    // group an automatic colour, as before (docs/HandsOnQueue.md entry 202)
    ADD_PROPERTY_TYPE(GroupColors, (), "Chamfer",
      static_cast<App::PropertyType>(App::Prop_Hidden | App::Prop_Output),
      "The colour of an edge group's handles in the view, by group id ('#rrggbb').\n"
      "A group not listed takes an automatic colour.");
    ADD_PROPERTY_TYPE(_FilletFixLevel, (0), "Chamfer", App::Prop_Hidden,
      "The OCCT fork's fillet fix level the object recomputes at");
    // Output: it follows the shape, and changes none
    ADD_PROPERTY_TYPE(_FirstFaces, (), "Chamfer",
      static_cast<App::PropertyType>(App::Prop_Hidden | App::Prop_Output),
      "The face each edge's first size is measured on, the edge's name to the face's");
    ADD_PROPERTY_TYPE(_Version, (0), "Chamfer", App::Prop_Hidden, 0);

    updateProperties();
}

void Chamfer::setupObject()
{
    DressUp::setupObject();
    _Version.setValue(1);
    _FilletFixLevel.setValue(Part::OCCTFilletFixLevelLatest);
}

short Chamfer::mustExecute() const
{
    bool touched = false;

    auto chamferType = ChamferType.getValue();

    switch (chamferType) {
        case 0: // "Equal distance"
            touched = Size.isTouched() || ChamferType.isTouched();
            break;
        case 1: // "Two distances"
            touched = Size.isTouched() || ChamferType.isTouched() || Size2.isTouched();
            break;
        case 2: // "Distance and Angle"
            touched = Size.isTouched() || ChamferType.isTouched() || Angle.isTouched();
            break;
    }

    if (Placement.isTouched() || ChamferInfo.isTouched() || touched)
        return 1;
    return DressUp::mustExecute();
}

App::DocumentObjectExecReturn *Chamfer::execute()
{
    Part::OCCTFilletFixLevel fixLevel(_FilletFixLevel.getValue());
    // NOTE: Normally the Base property and the BaseFeature property should point to the same object.
    // The only difference is that the Base property also stores the edges that are to be chamfered
    Part::TopoShape baseShape;
    try {
        baseShape = getBaseShape();
    } catch (Base::Exception& e) {
        return new App::DocumentObjectExecReturn(e.what());
    }
    baseShape.setTransform(Base::Matrix4D());

    // As many chamfers as can be made: an edge whose reference is gone or
    // whose chamfer fails is left out, the result holds the others', and the
    // feature is in error still (docs/HandsOnQueue.md entry 143)
    std::vector<std::string> missing;
    auto edges = UseAllEdges.getValue() ? baseShape.getSubTopoShapes(TopAbs_EDGE)
                                        : getContinuousEdges(baseShape, &missing);

    if (edges.empty()) {
        setFailedEdges(missing);
        if (auto ret = missingEdgesError("Chamfer not possible", missing))
            return ret;
        return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception", "No edges specified"));
    }

    const int chamferType = ChamferType.getValue();
    const double size = Size.getValue();
    const double size2 = Size2.getValue();
    const double angle = Angle.getValue();
    const bool flipDirection = FlipDirection.getValue();

    auto res = validateParameters(chamferType, size, size2, angle);
    if (res != App::DocumentObject::StdReturn) {
        return res;
    }

    Part::TopoShape::ChamferInfo defaultChamfer;
    defaultChamfer.size = size;
    defaultChamfer.size2 = chamferType == 1 ? size2 : size;
    defaultChamfer.angle = chamferType == 2 ? angle : 0.0;
    defaultChamfer.flip = flipDirection;

    if (migrateFaceRule) {
        migrateFaceRule = false;
        if (chamferType != 0)
            migrateSelectedFaceRule(baseShape, edges);
    }

    std::string name;
    std::vector<Part::TopoShape::ChamferInfo> chamferInfo;
    for (const auto &edge : edges) {
        int idx = baseShape.findShape(edge.getShape());
        name = "Edge";
        name += std::to_string(idx);
        chamferInfo.push_back(defaultChamfer);
        ChamferInfo.getValue(name.c_str(),chamferInfo.back());
    }
    if (chamferType != 0) {
        std::vector<std::string> lost, retaken;
        firstFaces(baseShape, edges, &chamferInfo, _Version.getValue() >= 1, &lost, &retaken);
        for (const auto &edge : retaken)
            Base::Console().message("%s: the first face of %s was taken anew\n",
                                    getFullLabel().c_str(), edge.c_str());
        // Not measured from whichever face comes first instead: where both
        // sizes fit, that is the chamfer the other way round, without a word
        if (!lost.empty()) {
            std::string why = "Chamfer: the face on record as the first is no longer found for";
            for (std::size_t i = 0; i < lost.size(); ++i)
                why += (i ? ", " : " ") + lost[i];
            why += " -- edit the chamfer and confirm it to take the faces as they are";
            return new App::DocumentObjectExecReturn(why);
        }
    }

    this->positionByBaseFeature();
    Part::TopoShape::FilletPartial partial;
    try {
        TopoShape shape(0,getDocument()->getStringHasher());
        shape.makEChamfer(baseShape, edges, chamferInfo, nullptr, &partial);
        if (shape.isNull())
            return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception", "Failed to create chamfer"));

        // Where some fail, tried again with the slivers at them taken out,
        // then with the features near them taken out and put back; each kept
        // when fewer fail (as Fillet::execute())
        TopoShape usedBase = baseShape;
        auto usedEdges = edges;
        for (int pass = 0; pass < 2 && !partial.failed.empty(); ++pass) {
            const bool features = pass == 1;
            if (!(features ? PastFeatures.getValue() : RemoveSlivers.getValue()))
                continue;
            TopoShape freedBase = usedBase;
            auto freedEdges = usedEdges;
            std::vector<TopoDS_Shape> extra;
            std::vector<std::string> taken;
            TopoShape pockets, bosses;
            if (features ? !removeFeatures(freedBase, freedEdges, partial.failed, size, extra,
                                           taken, pockets, bosses)
                         : !removeSlivers(freedBase, freedEdges, partial.failed, size / 4.0,
                                          extra, taken))
                continue;
            try {
                TopoShape retry(0, getDocument()->getStringHasher());
                Part::TopoShape::FilletPartial retryPartial;
                retry.makEChamfer(freedBase, freedEdges, chamferInfo, nullptr, &retryPartial);
                if (features && !retry.isNull())
                    retry = putBackFeatures(retry, pockets, bosses);
                if (!retry.isNull() && retryPartial.failed.size() < partial.failed.size()) {
                    std::string names;
                    for (const auto &name : taken)
                        names += " " + name;
                    if (features)
                        FC_WARN(getFullName() << ": features taken out to chamfer, and put back:"
                                << names);
                    else
                        FC_WARN(getFullName() << ": sliver faces taken out to chamfer:" << names);
                    shape = retry;
                    partial = retryPartial;
                    if (!features) {
                        usedBase = freedBase;
                        usedEdges = freedEdges;
                    }
                }
            }
            catch (Base::Exception &) {
            }
            catch (Standard_Failure &) {
            }
        }

        // The faces of each edge's chamfer, kept for when it fails later; the
        // failed ones' as last made
        std::vector<std::string> failedNames;
        setFailedEdges(baseShape, edges, partial, missing, failedNames);

        TopTools_ListOfShape aLarg;
        aLarg.Append(usedBase.getShape());
        bool failed = false;
        // Checked as it will be kept: a run on copies puts back what it did
        // not change (as Fillet::execute(), entry 160)
        if (!BRepAlgo::IsValid(aLarg, Part::ThawInputs::shareBack(shape.getShape()),
                               Standard_False, Standard_False)) {
            ShapeFix_ShapeTolerance aSFT;
            aSFT.LimitTolerance(shape.getShape(), Precision::Confusion(), Precision::Confusion(), TopAbs_SHAPE);
            // For backward compatibility
            if (FixShape.getValue() == 0) {
                shape.fix();
                if (!BRepAlgo::IsValid(aLarg, Part::ThawInputs::shareBack(shape.getShape()),
                                       Standard_False, Standard_False))
                    failed = true;
            }
        }
        if (!failed) {
            shape = refineShapeIfActive(shape);
            shape = getSolid(shape);
        }
        this->Shape.setValue(shape);
        // An invalid result that a fix "repairs" by dropping faces -- the one
        // above, or the property's own (FixShape) as it takes the value --
        // leaves an open shell: valid, and no solid. Features after it would
        // take it for a missing base -- a Pocket then hands back its own tool.
        if (!failed && baseShape.hasSubShape(TopAbs_SOLID)
                && !Shape.getShape().hasSubShape(TopAbs_SOLID))
            return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception", "Resulting shape is not a solid"));
        if (failed)
            return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception", "Resulting shape is invalid"));
        if (auto ret = failedEdgesError("Chamfer failed on", failedNames))
            return ret;
        return App::DocumentObject::StdReturn;
    }
    catch (Standard_Failure& e) {
        // Refused whole: OCCT says only "command not done"
        if (auto ret = refusedWholeError(
                "Chamfer failed on",
                QT_TRANSLATE_NOOP("Exception",
                    "Each of these chamfers can be made alone, but not all of them together. "
                    "They may run into each other, or meet in a corner that cannot be made. "
                    "Try a smaller size or fewer edges."),
                baseShape, edges, partial, missing))
            return ret;
        return new App::DocumentObjectExecReturn(e.GetMessageString());
    }
}

void Chamfer::handleChangedPropertyType(Base::XMLReader &reader, const char * TypeName, App::Property * prop)
{
    if (prop && strcmp(TypeName,"App::PropertyFloatConstraint") == 0 &&
        strcmp(prop->getTypeId().getName(), "App::PropertyQuantityConstraint") == 0) {
        App::PropertyFloatConstraint p;
        p.Restore(reader);
        static_cast<App::PropertyQuantityConstraint*>(prop)->setValue(p.getValue());
    }
    else {
        DressUp::handleChangedPropertyType(reader, TypeName, prop);
    }
}

void Chamfer::onChanged(const App::Property* prop)
{
    if (prop == &ChamferType) {
        updateProperties();
    }
    else if (prop == &ChamferInfo && isRestoring()) {
        chamferInfoRestored = true;
    }
    else if (prop == &Base && !isRestoring()) {
        dropFirstFacesOfEdgesGone();
    }

    DressUp::onChanged(prop);
}

// An edge taken out of Base takes its entry of _FirstFaces with it, so that
// an edge taken out and put back is chamfered as a new one: its first face
// put on record anew (version 1), or measured from its first (0). Kept when
// the base shape is not there to tell (as it may not be part way through an
// edit): nothing is dropped on a guess.
void Chamfer::dropFirstFacesOfEdgesGone()
{
    auto faces = _FirstFaces.getValues();
    if (faces.empty() || UseAllEdges.getValue())
        return;
    try {
        Part::TopoShape baseShape = getBaseShape(/*silent*/ true);
        if (baseShape.isNull())
            return;
        std::set<std::string> kept;
        for (const auto &sub : Base.getSubValues(/*newStyle*/ false)) {
            const auto name = baseShape.getMappedName(Data::IndexedName(sub.c_str()));
            if (name)
                kept.insert(name.toString());
        }
        bool changed = false;
        for (auto it = faces.begin(); it != faces.end();) {
            if (kept.count(it->first)) {
                ++it;
            }
            else {
                it = faces.erase(it);
                changed = true;
            }
        }
        if (changed)
            _FirstFaces.setValues(std::move(faces));
    }
    catch (const Base::Exception &) {
    }
    catch (const Standard_Failure &) {
    }
}

void Chamfer::Restore(Base::XMLReader &reader)
{
    chamferInfoRestored = false;
    DressUp::Restore(reader);
    // Upstream before 1.0 read a selected face its own way (upstream
    // 4d712f44c2). Its files have neither a string hasher nor ChamferInfo,
    // which every chamfer this fork writes has -- and the fork writes a 0.22
    // ProgramVersion, so the version alone does not tell.
    migrateFaceRule = !chamferInfoRestored && !reader.HasStringHasher
        && Base::getVersion(reader.ProgramVersion) < Base::Version::v1_0;
}

void Chamfer::onDocumentRestored()
{
    DressUp::onDocumentRestored();
    // Now, while the shapes are those of the file, so that saving the file
    // unrecomputed keeps it; the recompute tries again if this cannot
    if (migrateFaceRule) {
        try {
            auto baseShape = getBaseShape();
            baseShape.setTransform(Base::Matrix4D());
            if (ChamferType.getValue() != 0 && !UseAllEdges.getValue())
                migrateSelectedFaceRule(baseShape, getContinuousEdges(baseShape));
            migrateFaceRule = false;
        }
        catch (const Base::Exception &) {
        }
        catch (const Standard_Failure &) {
        }
    }
    // And, for a chamfer from before version 1, the faces the file's chamfer
    // measured from, which are the first of each edge in the file's shape
    // and may not be in the one made again
    if (_Version.getValue() < 1 && ChamferType.getValue() != 0
            && _FirstFaces.getValues().empty()) {
        try {
            auto baseShape = getBaseShape();
            baseShape.setTransform(Base::Matrix4D());
            firstFaces(baseShape,
                       UseAllEdges.getValue() ? baseShape.getSubTopoShapes(TopAbs_EDGE)
                                              : getContinuousEdges(baseShape),
                       nullptr, true);
        }
        catch (const Base::Exception &) {
        }
        catch (const Standard_Failure &) {
        }
    }
}

namespace {
// The name of a sub-shape of shape, empty if it has none
std::string nameOf(const Part::TopoShape &shape, const TopoDS_Shape &sub, const char *type)
{
    int index = shape.findShape(sub);
    if (!index)
        return {};
    Data::MappedName name = shape.getMappedName(Data::IndexedName::fromConst(type, index));
    return name ? name.toString() : std::string();
}

// What of a face's name no naming version changes: its own leading tag (the
// part before the first ';'), the tag of the object it comes from, and its
// type. '#1b;:M;FUS;:H6ee:7,F' (naming 16) and '#1b;:H6ee,F' (17) are the
// same face: #1b, 0x6ee, F.
struct NameCore
{
    std::string lead;
    long tag = 0;
    char type = 0;
    bool valid = false;
};

NameCore coreOf(const std::string &name)
{
    NameCore core;
    const auto semi = name.find(';');
    if (semi == std::string::npos || semi == 0)
        return core;
    core.lead = name.substr(0, semi);
    if (Data::MappedName(name).findTagInElementName(&core.tag, nullptr, nullptr, &core.type) < 0)
        return core;
    core.valid = core.tag != 0 && core.type != 0;
    return core;
}

bool sameCore(const NameCore &a, const NameCore &b)
{
    return a.valid && b.valid && a.lead == b.lead && a.tag == b.tag && a.type == b.type;
}
}

Chamfer::RecordedFace Chamfer::recordedFace(const std::string &recorded,
                                            const std::string &first,
                                            const std::string &last,
                                            bool *byTag)
{
    if (byTag)
        *byTag = false;
    if (recorded == first)
        return RecordedFace::First;
    if (recorded == last)
        return RecordedFace::Last;
    const NameCore core = coreOf(recorded);
    const bool isFirst = sameCore(core, coreOf(first));
    const bool isLast = sameCore(core, coreOf(last));
    if (isFirst == isLast)
        return RecordedFace::Neither;  // neither, or both: no match
    if (byTag)
        *byTag = true;
    return isFirst ? RecordedFace::First : RecordedFace::Last;
}

// A chamfer of two sizes, or of a size and an angle, measures the first on
// "the edge's first face" (the last when flipped), and which of an edge's two
// faces comes first is the order the kernel lists the shape's faces in: an
// accident, not kept through a rebuild. OCCT 8.0.1 lists a pad's faces in
// another order than 7.x did; realthunder/FreeCAD#580's chamfer, 5 and 2 on
// three edges of a pad, was made again with the 5 on the pad's base, where it
// does not fit, and failed -- and where both sizes fit a chamfer comes out
// with them swapped and no error. So the face is kept by name: the first
// time an edge is chamfered its first face is put on record, and from then
// on the first size is on that face, wherever it comes in the list.
// That is a chamfer of version 1. One from before stays as it was: the
// record is made of the file's own shapes as the file is opened
// (onDocumentRestored), which keeps the chamfer the file has, and nothing
// is added to it after -- an edge not on it measures from its first face
// each time, as it did.
// A face on record is found by name, or by its tag where a naming version
// renamed it (recordedFace()), and then the record is put at the face's name
// now, so that the file, saved, carries it. A face on record that is neither
// of the edge's is an error the caller reports (\a lost), not a chamfer
// measured from whichever face comes first: where both sizes fit, that is
// the chamfer the other way round without a word (#580's renaming, before
// this, failed only because the 5 did not fit the base).
// \a info: the flip of each edge, turned where the face on record is the
// edge's last now. \a record: put the first face of an edge with none on
// record. \a lost: the edges whose face on record is not found.
void Chamfer::firstFaces(const Part::TopoShape &baseShape,
                         const std::vector<Part::TopoShape> &edges,
                         std::vector<Part::TopoShape::ChamferInfo> *info,
                         bool record,
                         std::vector<std::string> *lost,
                         std::vector<std::string> *retaken)
{
    auto faces = _FirstFaces.getValues();
    bool changed = false;
    for (std::size_t i = 0; i < edges.size(); ++i) {
        auto ancestors = baseShape.findAncestorsShapes(edges[i].getShape(), TopAbs_FACE);
        if (ancestors.size() < 2)
            continue;
        const std::string edge = nameOf(baseShape, edges[i].getShape(), "Edge");
        const std::string first = nameOf(baseShape, ancestors.front(), "Face");
        const std::string last = nameOf(baseShape, ancestors.back(), "Face");
        if (edge.empty() || first.empty() || last.empty() || first == last)
            continue;
        auto it = faces.find(edge);
        if (it == faces.end()) {
            if (record) {
                faces[edge] = first;
                changed = true;
            }
            continue;
        }
        bool byTag = false;
        switch (recordedFace(it->second, first, last, &byTag)) {
            case RecordedFace::Last:
                if (info && i < info->size())
                    (*info)[i].flip = !(*info)[i].flip;
                if (byTag) {
                    it->second = last;
                    changed = true;
                }
                break;
            case RecordedFace::First:
                if (byTag) {
                    it->second = first;
                    changed = true;
                }
                break;
            case RecordedFace::Neither: {
                const std::string indexed =
                    "Edge" + std::to_string(baseShape.findShape(edges[i].getShape()));
                if (retakeLostFirstFaces) {
                    // the user's act (setRetakeLostFirstFaces()): the faces
                    // as they are now
                    it->second = first;
                    changed = true;
                    if (retaken)
                        retaken->push_back(indexed);
                }
                else if (lost) {
                    lost->push_back(indexed);
                }
                break;
            }
        }
    }
    if (changed)
        _FirstFaces.setValues(std::move(faces));
}

void Chamfer::migrateSelectedFaceRule(const Part::TopoShape &baseShape,
                                      const std::vector<Part::TopoShape> &edges)
{
    // For an edge of a selected face, upstream before 1.0 measured Size on
    // the selected face, or on the edge's other face when flipped; for any
    // other edge, on its first face, or its last when flipped. The fork,
    // as upstream since, always does the latter, so an upstream 0.21
    // chamfer made on a face came out with its sizes swapped wherever the
    // selected face is the last. The rule is stated as the flip of each
    // edge it decides differently.
    std::vector<TopoDS_Shape> faces;
    for (const auto &v : Base.getShadowSubs()) {
        const auto &ref = v.first.size() ? v.first : v.second;
        auto subshape = baseShape.getSubShape(ref.c_str(), true);
        if (!subshape.IsNull() && subshape.ShapeType() == TopAbs_FACE)
            faces.push_back(subshape);
    }
    if (faces.empty())
        return;

    const bool flip = FlipDirection.getValue();
    Part::TopoShape::ChamferInfo info;
    info.size = Size.getValue();
    info.size2 = ChamferType.getValue() == 1 ? Size2.getValue() : info.size;
    info.angle = ChamferType.getValue() == 2 ? Angle.getValue() : 0.0;

    auto values = ChamferInfo.getValue();
    int count = 0;
    for (const auto &edge : edges) {
        auto ancestors = baseShape.findAncestorsShapes(edge.getShape(), TopAbs_FACE);
        if (ancestors.size() < 2)
            continue;
        const TopoDS_Shape &first = ancestors.front();
        const TopoDS_Shape &last = ancestors.back();
        const TopoDS_Shape *face = flip ? &last : &first;
        for (const auto &selected : faces) {
            if (last.IsSame(selected))
                face = flip ? &first : &last;
            else if (first.IsSame(selected))
                face = flip ? &last : &first;
        }
        info.flip = !face->IsSame(first);
        if (info.flip == flip)
            continue;
        std::string name("Edge");
        name += std::to_string(baseShape.findShape(edge.getShape()));
        values[name] = info;
        ++count;
    }
    if (!count)
        return;
    ChamferInfo.setValue(std::move(values));
    Base::Console().Warning("%s: %d edge(s) of a chamfer made on a face by FreeCAD before 1.0 "
                            "flipped to keep its sizes where they were.\n",
                            getFullName().c_str(), count);
}

void Chamfer::updateProperties()
{
    auto chamferType = ChamferType.getValue();

    auto disableproperty = [](App::Property * prop, bool on) {
        prop->setStatus(App::Property::ReadOnly, on);
    };

    switch (chamferType) {
    case 0: // "Equal distance"
        disableproperty(&this->Angle, true);
        disableproperty(&this->Size2, true);
        break;
    case 1: // "Two distances"
        disableproperty(&this->Angle, true);
        disableproperty(&this->Size2, false);
        break;
    case 2: // "Distance and Angle"
        disableproperty(&this->Angle, false);
        disableproperty(&this->Size2, true);
        break;
    }
}

static App::DocumentObjectExecReturn *validateParameters(int chamferType, double size, double size2, double angle)
{
    // Size is common to all chamfer types.
    if (size <= 0) {
        return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception", "Size must be greater than zero"));
    }

    switch (chamferType) {
        case 0: // Equal distance
            // Nothing to do.
            break;
        case 1: // Two distances
            if (size2 <= 0) {
                return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception", "Size2 must be greater than zero"));
            }
            break;
        case 2: // Distance and angle
            if (angle <= 0 || angle >= 180.0) {
                return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception", "Angle must be greater than 0 and less than 180"));
            }
            break;
    }

    return App::DocumentObject::StdReturn;
}


