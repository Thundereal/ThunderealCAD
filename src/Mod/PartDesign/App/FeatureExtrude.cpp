/***************************************************************************
 *   Copyright (c) 2020 Werner Mayer <wmayer[at]users.sourceforge.net>     *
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
#include <chrono>
#include <functional>
#include <vector>
#ifndef _PreComp_
# include <BOPTools_AlgoTools3D.hxx>
# include <BRepGProp.hxx>
# include <BRepPrimAPI_MakePrism.hxx>
# include <GProp_GProps.hxx>
# include <IntTools_Context.hxx>
# include <gp_Dir.hxx>
# include <Precision.hxx>
# include <Standard_OutOfMemory.hxx>
# include <TopExp.hxx>
# include <TopExp_Explorer.hxx>
# include <TopoDS.hxx>
# include <TopoDS_Compound.hxx>
# include <TopoDS_Face.hxx>
# include <TopoDS_Shape.hxx>
# include <TopTools_IndexedDataMapOfShapeListOfShape.hxx>
# include <TopTools_IndexedMapOfShape.hxx>
#endif

#include <gp_Ax2.hxx>
#include <gp_Pnt.hxx>

#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/MappedElement.h>
#include <App/OriginFeature.h>
#include <Base/Console.h>
#include <Base/Tools.h>
#include <Mod/Part/App/ExtrusionHelper.h>
#include <Mod/Part/App/OCCTFork.h>
#include <Mod/Part/App/PartParams.h>
#include <Mod/Part/App/PropertyTopoShape.h>
#include <Mod/Part/App/TopoShapeOpCode.h>

#include "ExtrudeUntil.h"
#include "FeatureExtrude.h"

FC_LOG_LEVEL_INIT("PartDesign", true, true)

using namespace PartDesign;

PROPERTY_SOURCE_ABSTRACT(PartDesign::FeatureExtrude, PartDesign::ProfileBased)

App::PropertyQuantityConstraint::Constraints FeatureExtrude::signedLengthConstraint = { -DBL_MAX, DBL_MAX, 1.0 };
double FeatureExtrude::maxAngle = 90 - Base::toDegrees<double>(Precision::Angular());
App::PropertyAngle::Constraints FeatureExtrude::floatAngle = { -maxAngle, maxAngle, 1.0 };
const char* FeatureExtrude::SideTypeEnums[] = {"One side", "Two sides", "Symmetric", nullptr};

namespace {

/// Up to more faces than this the prism is not BRepFeat_MakePrism's: a program's
/// main stack of 8 MB holds the kernel's calls for some three thousand only.
constexpr std::size_t manyFaces = 200;
/// So many flat faces do not fill the main stack of 8 MB in LocOpe_BuildShape.
/// The console passed 3120 on Windows and 3280 on macOS, at some 2.5 KB a face;
/// a window has its event loop, a panel and Python on the stack as well
#if defined(FC_OS_WIN32) || defined(FC_OS_MACOSX)
constexpr std::size_t facesForTheStack = 2000;
#else
constexpr std::size_t facesForTheStack = 3000;
#endif

bool isUpToMethod(const std::string &method)
{
    return method == "UpToFirst" || method == "UpToLast"
        || method == "UpToFace" || method == "UpToShape";
}

/// A whole object that is one face: an App::Plane, a datum plane
bool isSingleFaceObject(App::DocumentObject *obj)
{
    if (obj->isDerivedFrom<App::Plane>())
        return true;
    return Part::Feature::getTopoShape(obj).countSubShapes(TopAbs_FACE) == 1;
}

bool isWholeObject(const std::vector<std::string> &subs)
{
    return subs.empty() || (subs.size() == 1 && subs[0].empty());
}

} // anonymous namespace

FeatureExtrude::FeatureExtrude() = default;

void FeatureExtrude::initProperties(const char *group)
{
    ADD_PROPERTY_TYPE(SideType, (0L), group, App::Prop_None,
            "How the extrusion goes from the profile: to one side, to each side\n"
            "by its own type, or symmetric about the profile");
    SideType.setEnums(SideTypeEnums);
    ADD_PROPERTY_TYPE(Type2, (0L), group, App::Prop_None, "Extrusion type of the second side");
    ADD_PROPERTY_TYPE(Length, (10.0), group, App::Prop_None, "Extrusion length");
    ADD_PROPERTY_TYPE(Length2, (10.0), group, App::Prop_None, "Extrusion length in 2nd direction");
    ADD_PROPERTY_TYPE(UseCustomVector, (false), group, App::Prop_None, "Use custom vector for pad direction");
    ADD_PROPERTY_TYPE(Direction, (Base::Vector3d(1.0, 1.0, 1.0)), group, App::Prop_None, "Extrusion direction vector");
    ADD_PROPERTY_TYPE(ReferenceAxis, (nullptr), group, App::Prop_None, "Reference axis of direction");
    ADD_PROPERTY_TYPE(AlongSketchNormal, (true), group, App::Prop_None, "Measure pad length along the sketch normal direction");
    ADD_PROPERTY_TYPE(StartType, (0L), "Start", App::Prop_None, "How to define the start plane");
    StartType.setEnums(StartTypesEnums);
    ADD_PROPERTY_TYPE(StartOffset, (0.0), "Start", App::Prop_None,
                      "How far along the extrusion from the start plane it starts");
    StartOffset.setConstraints(&signedLengthConstraint);
    ADD_PROPERTY_TYPE(StartReference, (nullptr), "Start", App::Prop_None,
                      "Face, plane or sketch the extrusion starts at, with StartType Reference");
    StartOffset.setReadOnly(true);
    StartReference.setReadOnly(true);
    ADD_PROPERTY_TYPE(UpToFace, (nullptr), group, App::Prop_None, "Face where pad will end");
    ADD_PROPERTY_TYPE(UpToShape, (nullptr), group, App::Prop_None, "Faces or shapes where pad will end");
    ADD_PROPERTY_TYPE(Offset, (0.0), group, App::Prop_None, "Offset from face in which pad will end");
    Offset.setConstraints(&signedLengthConstraint);
    ADD_PROPERTY_TYPE(UpToFace2, (nullptr), group, App::Prop_None, "Face where the second side will end");
    ADD_PROPERTY_TYPE(UpToShape2, (nullptr), group, App::Prop_None, "Faces or shapes where the second side will end");
    ADD_PROPERTY_TYPE(Offset2, (0.0), group, App::Prop_None, "Offset from face in which the second side will end");
    Offset2.setConstraints(&signedLengthConstraint);
    ADD_PROPERTY_TYPE(TaperAngle,(0.0), group, App::Prop_None, "Sets the angle of slope (draft) to apply to the sides. The angle is for outward taper; negative value yields inward tapering.");
    TaperAngle.setConstraints(&floatAngle);
    ADD_PROPERTY_TYPE(TaperAngle2, (0.0), group, App::Prop_None, "Alias to TaperAngleRev, for compatibility to upstream");
    TaperAngle2.setConstraints(&floatAngle);

    // Remove the constraints and keep the type to allow to accept negative values
    // https://forum.freecad.org/viewtopic.php?f=3&t=52075&p=448410#p447636
    Length2.setConstraints(nullptr);

    ADD_PROPERTY_TYPE(Offset, (0.0), group, App::Prop_None, "Offset from face in which pad will end");
    static const App::PropertyQuantityConstraint::Constraints signedLengthConstraint = {-DBL_MAX, DBL_MAX, 1.0};
    Offset.setConstraints(&signedLengthConstraint);

    ADD_PROPERTY_TYPE(TaperAngleRev,(0.0), group, App::Prop_None, "Taper angle of reverse part of padding.");
    ADD_PROPERTY_TYPE(TaperInnerAngle,(0.0), group, App::Prop_None, "Taper angle of inner holes.");
    ADD_PROPERTY_TYPE(TaperInnerAngleRev,(0.0), group, App::Prop_None, "Taper angle of the reverse part for inner holes.");
    ADD_PROPERTY_TYPE(AutoTaperInnerAngle,(true), group, App::Prop_None,
            "Automatically set inner taper angle to the negative of (outer) taper angle.\n"
            "If false, then inner taper angle can be set independent of taper angle.");

    ADD_PROPERTY_TYPE(UsePipeForDraft,(false), group, App::Prop_None, "Use pipe (i.e. sweep) operation to create draft angles.");
    ADD_PROPERTY_TYPE(CheckUpToFaceLimits,(true), group, App::Prop_None,
            "When using 'UpToXXXX' method, check whether the sketch shape is within\n"
            "the up-to-face. And remove the up-to-face limitation to make padding/extrusion\n"
            "work. Note that you may want to disable this if the up-to-face is concave.");
}

short FeatureExtrude::mustExecute() const
{
    if (Placement.isTouched() ||
        SideType.isTouched() ||
        Type.isTouched() ||
        Type2.isTouched() ||
        Offset2.isTouched() ||
        UpToFace2.isTouched() ||
        UpToShape2.isTouched() ||
        Length.isTouched() ||
        Length2.isTouched() ||
        TaperAngle.isTouched() ||
        TaperAngle2.isTouched() ||
        UseCustomVector.isTouched() ||
        Direction.isTouched() ||
        ReferenceAxis.isTouched() ||
        AlongSketchNormal.isTouched() ||
        StartType.isTouched() ||
        StartOffset.isTouched() ||
        StartReference.isTouched() ||
        Offset.isTouched() ||
        UpToFace.isTouched() ||
        UpToShape.isTouched())
        return 1;
    return ProfileBased::mustExecute();
}

Base::Vector3d FeatureExtrude::computeDirection(const Base::Vector3d& sketchVector, bool inverse)
{
    Base::Vector3d extrudeDirection;

    if (!UseCustomVector.getValue()) {
        if (!ReferenceAxis.getValue()) {
            // use sketch's normal vector for direction
            extrudeDirection = sketchVector;
            AlongSketchNormal.setReadOnly(true);
        }
        else {
            // update Direction from ReferenceAxis
            App::DocumentObject* pcReferenceAxis = ReferenceAxis.getValue();
            const std::vector<std::string>& subReferenceAxis = ReferenceAxis.getSubValues();
            Base::Vector3d base;
            Base::Vector3d dir;
            getAxis(pcReferenceAxis, subReferenceAxis, base, dir, ForbiddenAxis::NotPerpendicularWithNormal);
            extrudeDirection = inverse ? -dir : dir;
        }
    }
    else {
        // use the given vector
        // if null vector, use sketchVector
        if ((fabs(Direction.getValue().x) < Precision::Confusion())
            && (fabs(Direction.getValue().y) < Precision::Confusion())
            && (fabs(Direction.getValue().z) < Precision::Confusion())) {
            Direction.setValue(sketchVector);
        }
        extrudeDirection = Direction.getValue();
    }

    // disable options of UseCustomVector
    Direction.setReadOnly(!UseCustomVector.getValue());
    ReferenceAxis.setReadOnly(UseCustomVector.getValue());
    // UseCustomVector allows AlongSketchNormal but !UseCustomVector does not forbid it
    if (UseCustomVector.getValue())
        AlongSketchNormal.setReadOnly(false);

    // explicitly set the Direction so that the dialog shows also the used direction
    // if the sketch's normal vector was used
    Direction.setValue(extrudeDirection);
    return extrudeDirection;
}

bool FeatureExtrude::hasTaperedAngle() const
{
    return fabs(TaperAngle.getValue()) > Base::toRadians(Precision::Angular()) ||
           fabs(TaperAngle2.getValue()) > Base::toRadians(Precision::Angular());
}

void FeatureExtrude::generatePrism(TopoShape& prism,
                                   TopoShape sketchTopoShape,
                                   const gp_Dir& dir,
                                   const double L,
                                   const double L2,
                                   const bool twoSides,
                                   const bool midplane,
                                   const bool reversed)
{
    double Ltotal = L;
    double Loffset = 0.;

    if (twoSides) {
        // One prism from -L2 to L, as the old TwoLengths made it, so that its
        // element names stay those of the files that have it
        Ltotal += L2;
        if (reversed)
            Loffset = -L;
        else
            Loffset = -L2;
    } else if (midplane)
        Loffset = -Ltotal/2;

    if (twoSides || midplane) {
        gp_Trsf mov;
        mov.SetTranslation(Loffset * gp_Vec(dir));
        TopLoc_Location loc(mov);
        sketchTopoShape.move(loc);
    } else if (reversed)
        Ltotal *= -1.0;

    // Without taper angle we create a prism because its shells are in every case no B-splines and can therefore
    // be use as support for further features like Pads, Lofts etc. B-spline shells can break certain features,
    // see e.g. https://forum.freecad.org/viewtopic.php?p=560785#p560785
    // It is better not to use BRepFeat_MakePrism here even if we have a support because the
    // resulting shape creates problems with Pocket
    try {
        prism.makEPrism(sketchTopoShape, Ltotal*gp_Vec(dir)); // finite prism
    }catch(Standard_Failure &) {
        THROWM(Base::RuntimeError, "FeatureExtrusion: Length: Could not extrude the sketch!")
    }
}

void FeatureExtrude::updateProperties()
{
    // disable settings that are not valid on the current method
    // disable everything unless we are sure we need it
    std::string sideType(SideType.getValueAsString());
    bool twoSides = sideType == "Two sides";
    bool symmetric = sideType == "Symmetric";

    struct SideFlags {
        bool length = false;
        bool taper = false;
        bool upTo = false;
        bool offset = false;
    };
    auto flagsOf = [](const std::string &method) {
        SideFlags flags;
        if (method == "Length") {
            flags.length = true;
            flags.taper = true;
        }
        else if (method == "ThroughAll")
            flags.taper = true;
        else if (method == "UpToFace" || method == "UpToShape") {
            // One reference edited as either (UpToShape, UpToFace its mirror)
            flags.upTo = true;
            flags.offset = true;
        }
        else if (method == "UpToFirst" || method == "UpToLast")
            flags.offset = true;
        return flags;
    };
    SideFlags side1 = flagsOf(Type.getValueAsString());
    SideFlags side2;
    if (twoSides)
        side2 = flagsOf(Type2.getValueAsString());

    Type2.setReadOnly(!twoSides);
    Length.setReadOnly(!side1.length);
    Length2.setReadOnly(!side2.length);
    AlongSketchNormal.setReadOnly(!side1.length && !side2.length);
    Offset.setReadOnly(!side1.offset);
    Offset2.setReadOnly(!side2.offset);
    TaperAngle.setReadOnly(!side1.taper);
    TaperAngle2.setReadOnly(!side2.taper);
    TaperAngleRev.setReadOnly(!side2.taper);
    TaperInnerAngle.setReadOnly(AutoTaperInnerAngle.getValue());
    TaperInnerAngleRev.setReadOnly(AutoTaperInnerAngle.getValue());
    Reversed.setReadOnly(symmetric);
    UpToFace.setReadOnly(!side1.upTo);
    UpToShape.setReadOnly(!side1.upTo);
    UpToFace2.setReadOnly(!side2.upTo);
    UpToShape2.setReadOnly(!side2.upTo);
}

gp_Dir FeatureExtrude::startDirection(const Base::Vector3d &direction) const
{
    gp_Dir dir(direction.x, direction.y, direction.z);
    if (Reversed.getValue() && strcmp(SideType.getValueAsString(), "Symmetric") != 0)
        dir.Reverse();
    return dir;
}

double FeatureExtrude::startOffset(const TopoShape &profile, const gp_Dir &direction,
                                   const TopLoc_Location &invObjLoc) const
{
    const std::string type = StartType.getValueAsString();
    if (type == "Offset")
        return StartOffset.getValue();
    if (type == "Reference")
        return getStartReferenceOffset(profile, StartReference, direction,
                                       StartOffset.getValue(), invObjLoc);
    return 0.0;
}

double FeatureExtrude::getStartOffset() const
{
    // In global coordinates, where the profile, the reference and the
    // Direction the last recompute stated all are
    if (strcmp(StartType.getValueAsString(), "Profile plane") == 0)
        return 0.0;
    return startOffset(getVerifiedFace(), startDirection(Direction.getValue()),
                       TopLoc_Location());
}

void FeatureExtrude::setupObject()
{
    ProfileBased::setupObject();
    UsePipeForDraft.setValue(Part::PartParams::getUsePipeForExtrusionDraft());
}

App::DocumentObjectExecReturn *FeatureExtrude::buildExtrusion(ExtrudeOptions options)
{
    bool makeface = options.testFlag(ExtrudeOption::MakeFace);
    // bool fuse = options.testFlag(ExtrudeOption::MakeFuse);
    bool legacyPocket = options.testFlag(ExtrudeOption::LegacyPocket);
    bool inverseDirection = options.testFlag(ExtrudeOption::InverseDirection);

    std::string sideType(SideType.getValueAsString());
    bool twoSides = sideType == "Two sides";
    bool symmetric = sideType == "Symmetric";
    std::string method(Type.getValueAsString());
    std::string method2(twoSides ? Type2.getValueAsString() : "");
    bool upTo = isUpToMethod(method) || isUpToMethod(method2);

    // Validate parameters
    double L = method == "Length" ? Length.getValue() : 0.0;
    double L2 = method2 == "Length" ? Length2.getValue() : 0.0;
    if (!twoSides && method == "Length" && L < Precision::Confusion())
        return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception", "Length too small"));
    // Two sides take a negative second length, which cuts into the first
    if (twoSides && method == "Length" && method2 == "Length"
            && std::abs(L + L2) < Precision::Confusion())
        return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception", "Length too small"));

    Part::Feature* obj = nullptr;
    TopoShape sketchshape;
    try {
        obj = getVerifiedObject();
        if (makeface) {
            sketchshape = getVerifiedFace();
        } else {
            std::vector<TopoShape> shapes;
            bool hasEdges = false;
            auto subs = Profile.getSubValues(false);
            if (subs.empty())
                subs.emplace_back("");
            bool failed = false;
            for (auto & sub : subs) {
                if (sub.empty() && subs.size()>1)
                    continue;
                TopoShape shape = Part::Feature::getTopoShape(obj, sub.c_str(), true);
                if (shape.isNull()) {
                    FC_ERR(getFullName() << ": failed to get profile shape "
                                        << obj->getFullName() << "." << sub);
                    failed = true;
                }
                hasEdges = hasEdges || shape.hasSubShape(TopAbs_EDGE);
                shapes.push_back(shape);
            }
            if (failed)
                return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception", "Failed to obtain profile shape"));
            if (hasEdges)
                sketchshape.makEWires(shapes);
            else
                sketchshape.makECompound(shapes, nullptr, false);
        }
    } catch (const Base::Exception& e) {
        return new App::DocumentObjectExecReturn(e.what());
    } catch (const Standard_Failure& e) {
        return new App::DocumentObjectExecReturn(e.GetMessageString());
    }

    // if the Base property has a valid shape, fuse the prism into it
    TopoShape base = getBaseShape(/*silent*/true, /*force*/false, /*checkSolid*/!makeface);
    // A base feature whose shape has no solid comes back null above. Cutting
    // from (or intersecting with) nothing would hand back the tool itself, the
    // pocket as material: refuse instead.
    if (base.isNull() && !NewSolid.getValue() && getBaseObject(/*silent*/true)
            && getAddSubType() != Additive)
        return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception", "Base feature's shape is not a solid"));

    // get the normal vector of the sketch
    Base::Vector3d SketchVector = getProfileNormal();

    try {
        auto invObjLoc = this->positionByPrevious();
        auto invTrsf = invObjLoc.Transformation();

        base.move(invObjLoc);

        Base::Vector3d paddingDirection = computeDirection(SketchVector, inverseDirection);

        // create vector in padding direction with length 1
        gp_Dir dir(paddingDirection.x, paddingDirection.y, paddingDirection.z);

        // The length of a gp_Dir is 1 so the resulting pad would have
        // the length L in the direction of dir. But we want to have its height in the
        // direction of the normal vector.
        // Therefore we must multiply L by the factor that is necessary
        // to make dir as long that its projection to the SketchVector
        // equals the SketchVector.
        // This is the scalar product of both vectors.
        // Since the pad length cannot be negative, the factor must not be negative.

        double factor = fabs(dir * gp_Dir(SketchVector.x, SketchVector.y, SketchVector.z));

        // factor would be zero if vectors are orthogonal
        if (factor < Precision::Confusion()) {
            // For non-solid creation (e.g. pad a line to a face), we should
            // allow orthogonal direction (e.g. the normal of a line is the
            // line, which should be allowed to be extruded in any direction.)
            if (makeface) {
                return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception",
                            "Creation failed because direction is orthogonal to sketch's normal vector"));
            }
        }
        else if (AlongSketchNormal.getValue()) {
            // perform the length correction if not along custom vector
            L = L / factor;
            L2 = L2 / factor;
        }

        // explicitly set the Direction so that the dialog shows also the used direction
        // if the sketch's normal vector was used
        Direction.setValue(paddingDirection);

        dir.Transform(invTrsf);

        if (sketchshape.isNull())
            return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception",
                        "Creating a face from sketch failed"));
        sketchshape.move(invObjLoc);

        // Where it starts (upstream bcc3e296fa): the profile moved along the
        // extrusion, by an offset or to a reference. Everything below builds
        // from the moved profile. Measured: a support face left where the
        // profile was changes nothing, up to a face or the first, pad or
        // pocket.
        const gp_Dir startDir = startDirection(Base::Vector3d(dir.X(), dir.Y(), dir.Z()));
        sketchshape = moveProfileToStart(sketchshape, startDir,
                                         startOffset(sketchshape, startDir, invObjLoc));

        TopoShape prism(0,getDocument()->getStringHasher());

        if (upTo && !twoSides && !symmetric) {
            // Note: This will return an unlimited planar face if support is a datum plane
            TopoShape supportface = getSupportFace();
            supportface.move(invObjLoc);

            if (Reversed.getValue())
                dir.Reverse();

            // Find a valid face or datum plane to extrude up to -- or, up to
            // shape (upstream 309dd6e30d), several faces, or the base when
            // nothing is chosen
            TopoShape upToFace;
            UpToSide side{method, UpToFace, UpToShape, Offset.getValue()};
            SeveralFaces several;
            getUpToShape(upToFace, side, base, sketchshape, invObjLoc, dir, several);

            if (!supportface.hasSubShape(TopAbs_WIRE))
                supportface = TopoShape();
            if (legacyPocket) {
                auto mode = base.isNull() ? TopoShape::PrismMode::None
                                          : TopoShape::PrismMode::CutFromBase;
                prism = makePrismUntil(base, sketchshape, supportface, upToFace, several,
                        dir, mode);
                // DO NOT assign id to the generated prism, because this prism is
                // actually the final result. We obtain the subtracted shape by cut
                // this prism with the original base. Assigning a minus self id here
                // will mess up with preselection highlight. It is enough to re-tag
                // the profile shape above.
                //
                // prism.Tag = -this->getID();

                // And the really expensive way to get the SubShape...
                try {
                    TopoShape result(0,getDocument()->getStringHasher());
                    if (base.isNull())
                        result = prism;
                    else
                        result.makECut({base,prism}, nullptr, FuzzyTolerance.getValue());
                    result = refineShapeIfActive(result);
                    this->AddSubShape.setValue(result);
                }catch(Standard_Failure &) {
                    return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception", "Up to face: Could not get SubShape!"));
                }

                if (NewSolid.getValue())
                    prism = this->AddSubShape.getShape();
                else if (getAddSubType() == Intersecting)
                    prism.makEBoolean(Part::OpCodes::Common, {base, this->AddSubShape.getShape()},
                                      nullptr, FuzzyTolerance.getValue());
                else if (getAddSubType() == Additive)
                    prism = base.makEFuse(this->AddSubShape.getShape(), nullptr,
                                          FuzzyTolerance.getValue());
                else
                    prism = refineShapeIfActive(prism);

                this->Shape.setValue(getSolid(prism));
                return App::DocumentObject::StdReturn;
            }
            prism = makePrismUntil(base, sketchshape, supportface, upToFace, several,
                    dir, TopoShape::PrismMode::None);
        } else if (upTo) {
            // A side up to a shape with another side: each is made on its own
            // and the two combined. Symmetric, the other side is the first
            // one's mirror in the profile plane (upstream a346c266e7).
            TopoShape supportface = getSupportFace();
            supportface.move(invObjLoc);
            if (!supportface.hasSubShape(TopAbs_WIRE))
                supportface = TopoShape();

            gp_Dir dir1 = dir;
            if (Reversed.getValue() && !symmetric)
                dir1.Reverse();

            UpToSide side1{method, UpToFace, UpToShape, Offset.getValue()};
            UpToSide side2{method2, UpToFace2, UpToShape2, Offset2.getValue()};

            // A length on one side and up to a face on the other is one prism,
            // from the end of the length back up to the face (upstream
            // 94750baa6b); two combined leave a seam in the profile plane. It
            // is the same solid wherever the face is -- but only for one given
            // face. The first, the last, or the nearest of several faces are
            // looked for from the profile, and from the moved profile the
            // search may find another (a through all pocket up to a box's top
            // and bottom then cut nothing), so those are still made as two.
            auto untapered = [](double angle, double innerAngle) {
                return std::fabs(angle) < Precision::Angular()
                    && std::fabs(innerAngle) < Precision::Angular();
            };
            auto isLength = [](const std::string &m) {
                return m == "Length" || m == "ThroughAll";
            };
            auto isOneFace = [](const UpToSide &side) {
                return (side.method == "UpToFace" && side.upToFace.getValue())
                    || ((side.method == "UpToFace" || side.method == "UpToShape")
                        && isSingleUpToFace(side.upToShape));
            };
            int lengthSide = 0;
            if (twoSides) {
                if (isLength(method) && isOneFace(side2)
                        && untapered(TaperAngle.getValue(), TaperInnerAngle.getValue()))
                    lengthSide = 1;
                else if (isLength(method2) && isOneFace(side1)
                        && untapered(TaperAngleRev.getValue(), TaperInnerAngleRev.getValue()))
                    lengthSide = 2;
            }
            if (lengthSide) {
                const std::string &lengthMethod = lengthSide == 1 ? method : method2;
                double length = lengthMethod == "ThroughAll" ? getThroughAllLength()
                                                             : (lengthSide == 1 ? L : L2);
                gp_Dir lengthDir = lengthSide == 1 ? dir1 : dir1.Reversed();
                gp_Trsf mov;
                mov.SetTranslation(length * gp_Vec(lengthDir));
                TopoShape moved = sketchshape.makECopy();
                moved.move(TopLoc_Location(mov));
                // The support face is where the profile was, not where it is
                prism = makeSide(lengthSide == 1 ? side2 : side1, base, moved, TopoShape(),
                                 invObjLoc, lengthDir.Reversed(), 0.0, 0.0, 0.0, makeface);
            }
            else {
                std::vector<TopoShape> sides;
                TopoShape prism1 = makeSide(side1, base, sketchshape, supportface, invObjLoc,
                                            dir1, L, TaperAngle.getValue(),
                                            TaperInnerAngle.getValue(), makeface);
                if (!prism1.isNull())
                    sides.push_back(prism1);
                if (symmetric) {
                    if (!prism1.isNull()) {
                        gp_Dir normal(SketchVector.x, SketchVector.y, SketchVector.z);
                        normal.Transform(invTrsf);
                        Base::Vector3d center = sketchshape.getBoundBox().GetCenter();
                        sides.push_back(prism1.makEMirror(
                                    gp_Ax2(gp_Pnt(center.x, center.y, center.z), normal)));
                    }
                }
                else {
                    TopoShape prism2 = makeSide(side2, base, sketchshape, supportface, invObjLoc,
                                                dir1.Reversed(), L2, TaperAngleRev.getValue(),
                                                TaperInnerAngleRev.getValue(), makeface);
                    if (!prism2.isNull())
                        sides.push_back(prism2);
                }
                if (sides.empty())
                    return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception",
                                "No extrusion geometry was generated"));
                // Union less what they share, as a negative length did in the
                // old TwoLengths
                prism = xorSides(sides, getDocument()->getStringHasher(),
                                 Part::OpCodes::Extrude);
            }
        } else {
            // Through all tapers over the through-all length, as the untapered
            // prism in generatePrism() runs. It took Length, so a tapered
            // pocket switched to ThroughAll cut only Length deep (upstream
            // d52260b2f4 lets the taper be set there, too).
            if (method == "ThroughAll")
                L = getThroughAllLength();
            if (method2 == "ThroughAll")
                L2 = getThroughAllLength();

            Part::ExtrusionHelper::Parameters params;
            params.dir = dir;
            params.solid = makeface;
            params.taperAngleFwd = this->TaperAngle.getValue() * M_PI / 180.0;
            params.taperAngleRev = this->TaperAngleRev.getValue() * M_PI / 180.0;
            params.innerTaperAngleFwd = this->TaperInnerAngle.getValue() * M_PI / 180.0;
            params.innerTaperAngleRev = this->TaperInnerAngleRev.getValue() * M_PI / 180.0;
            params.linearize = this->Linearize.getValue();
            if (symmetric) {
                params.lengthFwd = L/2;
                params.lengthRev = L/2;
                if (params.taperAngleRev == 0.0)
                    params.taperAngleRev = params.taperAngleFwd;
            } else {
                params.lengthFwd = L;
                params.lengthRev = L2;
            }
            if (std::fabs(params.taperAngleFwd) >= Precision::Angular()
                    || std::fabs(params.taperAngleRev) >= Precision::Angular()
                    || std::fabs(params.innerTaperAngleFwd) >= Precision::Angular()
                    || std::fabs(params.innerTaperAngleRev) >= Precision::Angular()) {
                if (fabs(params.taperAngleFwd) > M_PI * 0.5 - Precision::Angular()
                        || fabs(params.taperAngleRev) > M_PI * 0.5 - Precision::Angular())
                    return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception",
                            "Magnitude of taper angle matches or exceeds 90 degrees"));
                if (fabs(params.innerTaperAngleFwd) > M_PI * 0.5 - Precision::Angular()
                        || fabs(params.innerTaperAngleRev) > M_PI * 0.5 - Precision::Angular())
                    return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception",
                            "Magnitude of inner taper angle matches or exceeds 90 degrees"));
                if (Reversed.getValue())
                    params.dir.Reverse();
                std::vector<TopoShape> drafts;
                params.usepipe = this->UsePipeForDraft.getValue();
                Part::ExtrusionHelper::makeDraft(params, sketchshape, drafts, getDocument()->getStringHasher());
                if (drafts.empty())
                    return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception", "Padding with draft angle failed"));
                prism.makECompound(drafts, nullptr, false);

            } else
                generatePrism(prism, sketchshape, dir, L, L2, twoSides,
                              symmetric, Reversed.getValue());
        }

        // set the additive shape property for later usage in e.g. pattern
        prism = refineShapeIfActive(prism);
        this->AddSubShape.setValue(prism);
        if (isRecomputePaused())
            return App::DocumentObject::StdReturn;

        this->Shape.setValue(makeBoolean(base, prism));

        // eventually disable some settings that are not valid for the current method
        updateProperties();

        return App::DocumentObject::StdReturn;
    }
    catch (Standard_Failure& e) {
        if (std::string(e.GetMessageString()) == "TopoDS::Face")
            return new App::DocumentObjectExecReturn(QT_TRANSLATE_NOOP("Exception",
                "Could not create face from sketch.\n"
                "Intersecting sketch entities or multiple faces in a sketch are not allowed."));
        else
            return new App::DocumentObjectExecReturn(e.GetMessageString());
    }
    catch (Base::Exception& e) {
        return new App::DocumentObjectExecReturn(e.what());
    }

}

int FeatureExtrude::getUpToShape(TopoShape &upToShape,
                                 const UpToSide &side,
                                 const TopoShape &base,
                                 const TopoShape &sketchshape,
                                 const TopLoc_Location &invObjLoc,
                                 gp_Dir &dir,
                                 SeveralFaces &several)
{
    int faceCount = 1;
    // UpToFace holds a single face, as it always did; anything else is in
    // UpToShape, which the panel edits for both types
    if (side.method == "UpToFace" && side.upToFace.getValue()) {
        getUpToFaceFromLinkSub(upToShape, side.upToFace);
        upToShape.move(invObjLoc);
    }
    else if (side.method == "UpToFace" || side.method == "UpToShape") {
        if (side.upToShape.getSubListValues().empty()) {
            if (side.method == "UpToFace")
                THROWM(Base::ValueError, "SketchBased: No face selected")
            if (base.isNull())
                THROWM(Base::ValueError,
                       "Extrude: Up to shape: no shape selected, and no base to extrude up to")
            upToShape = base;
            faceCount = 0;
        }
        else {
            faceCount = getUpToShapeFromLinkSubList(upToShape, side.upToShape);
            upToShape.move(invObjLoc);
        }
    }
    if (faceCount == 1) {
        getUpToFace(upToShape, base, sketchshape, side.method, dir);
        addOffsetToFace(upToShape, dir, side.offset);
        return faceCount;
    }
    if (std::fabs(side.offset) > Precision::Confusion())
        THROWM(Base::ValueError, "Extrude: Can only offset one face")
    // Several faces, a whole shape: without the face furthest along the
    // extrusion the shell is open, and the prism stops at the nearest
    // (upstream 8b9f5bdc4f). Given all of them it ran on.
    GProp_GProps props;
    BRepGProp::SurfaceProperties(sketchshape.getShape(), props);
    gp_Pnt start = props.CentreOfMass();
    std::vector<Part::cutFaces> cfaces = Part::findAllFacesCutBy(upToShape, start, dir);
    // The middle of a ring lies in its hole, and may look past the shape
    // through a hole of that: then from a point within the profile
    auto lookFromWithin = [&]() {
        for (const auto &face : sketchshape.getSubShapes(TopAbs_FACE)) {
            gp_Pnt point;
            gp_Pnt2d uv;
            if (!cfaces.empty())
                return;
            if (BOPTools_AlgoTools3D::PointInFace(TopoDS::Face(face), point, uv, new IntTools_Context) != 0)
                continue;
            cfaces = Part::findAllFacesCutBy(upToShape, point, dir);
            if (!cfaces.empty())
                start = point;
        }
    };
    lookFromWithin();
    if (cfaces.empty()) {
        // The shape is behind: extrude towards it, as a single face does in
        // getUpToFace() (upstream 17ac7dab3d). Only looking the other way
        // left the prism running away from it.
        dir.Reverse();
        cfaces = Part::findAllFacesCutBy(upToShape, start, dir);
        lookFromWithin();
        // None that way either, but another part of the profile may meet some
        // the way it was asked for
        const gp_Dir asked = dir.Reversed();
        if (cfaces.empty() && !facesInReach(sketchshape, upToShape, asked).empty())
            dir = asked;
    }
    several.wholeObject = faceCount == 0
        || (side.method == "UpToShape" && isWholeObject(side.upToShape.getSubValues()));
    // Of a solid of many small faces (a mesh made a solid) only what the
    // profile can meet: BRepFeat_MakePrism takes time by faces times faces,
    // and LocOpe_BuildShape a call within a call for each, until the stack is
    // full (1600)
    std::vector<TopoShape> reached;
    if (upToShape.countSubShapes(TopAbs_FACE) > manyFaces)
        reached = facesInReach(sketchshape, upToShape, dir);
    if (cfaces.empty()) {
        if (!reached.empty())
            upToShape = TopoShape().makECompound(reached);
        several.all = upToShape;
        several.tooMany = upToShape.countSubShapes(TopAbs_FACE) > manyFaces;
        return faceCount;
    }

    // Only the faces joined to the nearest one it reaches stop the prism.
    // Faces that do not touch (a box's top and bottom, a plane beyond) are
    // no shell once the far face goes, and the prism ran through all; left
    // in when the prism meets none of them, it failed outright.
    auto nearFace = &cfaces.front();
    for (auto &cface : cfaces) {
        if (cface.distsq < nearFace->distsq)
            nearFace = &cface;
    }
    TopTools_IndexedDataMapOfShapeListOfShape edgeFaces;
    TopExp::MapShapesAndAncestors(upToShape.getShape(), TopAbs_EDGE, TopAbs_FACE, edgeFaces);
    TopTools_IndexedMapOfShape joined;
    joined.Add(nearFace->face.getShape());
    for (int i = 1; i <= joined.Extent(); ++i) {
        for (TopExp_Explorer xp(joined(i), TopAbs_EDGE); xp.More(); xp.Next()) {
            int index = edgeFaces.FindIndex(xp.Current());
            if (index == 0)
                continue;
            for (const auto &face : edgeFaces(index))
                joined.Add(face);
        }
    }

    // Then without the face furthest along the extrusion, or the shell is
    // closed and the prism runs on (upstream 8b9f5bdc4f)
    const Part::cutFaces *farFace = nullptr;
    for (auto &cface : cfaces) {
        if (joined.Contains(cface.face.getShape())
                && (!farFace || cface.distsq > farFace->distsq))
            farFace = &cface;
    }
    std::vector<TopoShape> faces;
    std::vector<TopoShape> all;
    // Joined over the whole shape, and only then what is in reach: in front of
    // a profile of many small parts that is patches which do not touch
    const std::vector<TopoShape> whole = upToShape.getSubTopoShapes(TopAbs_FACE);
    auto isFar = [&](const TopoShape &face) {
        return farFace != nearFace && face.getShape().IsSame(farFace->face.getShape());
    };
    for (auto &face : reached.empty() ? whole : reached) {
        if (!joined.Contains(face.getShape()))
            continue;
        all.push_back(face);
        if (!isFar(face))
            faces.push_back(face);
    }
    // The near and the far face may be the walls of a step, that both stop
    // the prism, or one and the same round face
    several.all.makECompound(all);
    several.tooMany = all.size() > manyFaces;
    several.nearest = nearFace->face;
    if (several.tooMany) {
        std::vector<TopoShape> skin;
        for (auto &face : whole) {
            if (joined.Contains(face.getShape()) && !isFar(face))
                skin.push_back(face);
        }
        several.skin.makECompound(skin);
    }
    // One face left is given as the face: a compound of one face does not
    // stop the prism, which ran through all
    upToShape = faces.size() == 1 ? faces.front() : TopoShape().makECompound(faces);
    return faceCount;
}

TopoShape FeatureExtrude::makePrismUntil(const TopoShape &base,
                                         const TopoShape &profile,
                                         const TopoShape &supportface,
                                         const TopoShape &upToShape,
                                         const SeveralFaces &several,
                                         const gp_Dir &dir,
                                         TopoShape::PrismMode mode) const
{
    auto make = [&](const TopoShape &until) {
        TopoShape prism(0, getDocument()->getStringHasher());
        return prism.makEPrismUntil(base, profile, supportface, until, dir, mode,
                                    CheckUpToFaceLimits.getValue());
    };
    if (several.all.isNull())
        return make(upToShape);

    // Up to several faces BRepFeat_MakePrism may give a prism that goes on
    // behind them, or a loose piece of it, and call that done. So it is looked
    // at where the prism ends. If not at the faces, it is made with all of
    // them, then with the nearest alone, then otherwise, and refused last (1597).
    const ExtrusionEnd end(profile, several.all, dir);
    // A way that fails leaves it to the next. Not one that was broken off, or
    // had no memory, nor one that met a frozen input: the feature is made
    // again on copies then (Part::Feature::recompute())
    std::vector<std::string> reasons;
    auto attempt = [&](const std::function<TopoShape()> &way) {
        const unsigned int refused = Part::raisedOCCTLockedShapes();
        auto goesOn = [&](const char *what) {
            FC_LOG("Up to several faces: " << what);
            reasons.emplace_back(what);
            return Part::ThawInputs::active() || Part::raisedOCCTLockedShapes() == refused;
        };
        try {
            TopoShape res = way();
            if (res.isNull())
                reasons.emplace_back("no result that ends at the faces");
            return res;
        }
        catch (const Base::AbortException &) {
            throw;
        }
        catch (const Base::MemoryException &) {
            throw;
        }
        catch (const Standard_OutOfMemory &) {
            throw;
        }
        catch (const Base::Exception &e) {
            if (!goesOn(e.what()))
                throw;
        }
        catch (const Standard_Failure &e) {
            if (!goesOn(e.GetMessageString()))
                throw;
        }
        return TopoShape();
    };
    auto upTo = [&](const TopoShape &until) {
        TopoShape res = make(until);
        const bool right = mode == TopoShape::PrismMode::CutFromBase ? end.isRight(base, res)
                                                                    : end.isRight(res);
        return right ? res : TopoShape();
    };
    // A longer one, cut off by the faces themselves (1598)
    auto split = [&]() {
        const auto &hasher = getDocument()->getStringHasher();
        TopoShape res = extrudeAndSplit(profile, several.all, dir, hasher);
        if (res.isNull() || !end.isRight(res))
            return TopoShape();
        return mode == TopoShape::PrismMode::CutFromBase ? TopoShape(0, hasher).makECut({base, res})
                                                         : res;
    };
    std::vector<std::function<TopoShape()>> ways;
    if (several.tooMany)
        ways = {split, [&]() { return upTo(several.nearest); }};
    else
        ways = {[&]() { return upTo(upToShape); },
                [&]() { return upTo(several.all); },
                [&]() { return upTo(several.nearest); },
                split};

    // No more tries after ten times what the first took, but ten seconds at
    // least and a minute at most
    using Clock = std::chrono::steady_clock;
    const Clock::time_point begin = Clock::now();
    std::chrono::duration<double> limit(0);
    for (const auto &way : ways) {
        const std::chrono::duration<double> gone = Clock::now() - begin;
        if (&way == &ways[1])
            limit = std::clamp(gone * 10, std::chrono::duration<double>(10),
                               std::chrono::duration<double>(60));
        if (&way != &ways[0] && gone > limit)
            break;
        TopoShape prism = attempt(way);
        if (!prism.isNull())
            return prism;
    }
    // The whole skin, for its patches in reach alone do not stop the prism:
    // slow up to very many, but it was right for some
    if (!several.skin.isNull() && several.skin.countSubShapes(TopAbs_FACE) <= facesForTheStack) {
        TopoShape prism = attempt([&]() { return upTo(several.skin); });
        if (!prism.isNull())
            return prism;
    }
    for (std::size_t i = 0; i < reasons.size(); ++i)
        FC_WARN(getFullName() << ": up to several faces, try " << i + 1 << ": " << reasons[i]);
    if (several.wholeObject)
        THROWM(Base::CADKernelError, QT_TRANSLATE_NOOP("Exception",
               "Unable to reach the selected shape, please select faces"))
    THROWM(Base::CADKernelError, QT_TRANSLATE_NOOP("Exception",
           "The result does not end at the selected faces. Select a single face, or faces that cover the whole profile."))
}

TopoShape FeatureExtrude::makeSide(const UpToSide &side,
                                   const TopoShape &base,
                                   const TopoShape &sketchshape,
                                   const TopoShape &supportface,
                                   const TopLoc_Location &invObjLoc,
                                   gp_Dir dir,
                                   double length,
                                   double taperAngle,
                                   double innerTaperAngle,
                                   bool makeface)
{
    TopoShape prism(0,getDocument()->getStringHasher());
    if (isUpToMethod(side.method)) {
        TopoShape upToShape;
        SeveralFaces several;
        getUpToShape(upToShape, side, base, sketchshape, invObjLoc, dir, several);
        prism = makePrismUntil(base, sketchshape, supportface, upToShape, several,
                               dir, TopoShape::PrismMode::None);
        return prism;
    }

    if (side.method == "ThroughAll")
        length = getThroughAllLength();
    // A side of no length adds nothing
    if (std::fabs(length) < Precision::Confusion())
        return TopoShape();

    Part::ExtrusionHelper::Parameters params;
    params.dir = dir;
    params.solid = makeface;
    params.lengthFwd = length;
    params.lengthRev = 0.0;
    params.taperAngleFwd = taperAngle * M_PI / 180.0;
    params.taperAngleRev = 0.0;
    params.innerTaperAngleFwd = innerTaperAngle * M_PI / 180.0;
    params.innerTaperAngleRev = 0.0;
    params.linearize = this->Linearize.getValue();
    if (std::fabs(params.taperAngleFwd) < Precision::Angular()
            && std::fabs(params.innerTaperAngleFwd) < Precision::Angular()) {
        try {
            prism.makEPrism(sketchshape, length * gp_Vec(dir));
        } catch (Standard_Failure &) {
            THROWM(Base::RuntimeError, "FeatureExtrusion: Length: Could not extrude the sketch!")
        }
        return prism;
    }
    if (fabs(params.taperAngleFwd) > M_PI * 0.5 - Precision::Angular())
        THROWM(Base::ValueError, "Magnitude of taper angle matches or exceeds 90 degrees")
    if (fabs(params.innerTaperAngleFwd) > M_PI * 0.5 - Precision::Angular())
        THROWM(Base::ValueError, "Magnitude of inner taper angle matches or exceeds 90 degrees")
    std::vector<TopoShape> drafts;
    params.usepipe = this->UsePipeForDraft.getValue();
    Part::ExtrusionHelper::makeDraft(params, sketchshape, drafts, getDocument()->getStringHasher());
    if (drafts.empty())
        THROWM(Base::RuntimeError, "Padding with draft angle failed")
    prism.makECompound(drafts, nullptr, false);
    return prism;
}

bool FeatureExtrude::isSingleUpToFace(const App::PropertyLinkSubList &shape)
{
    const auto &objs = shape.getValues();
    if (objs.size() != 1 || !objs.front())
        return false;
    const auto &subs = shape.getSubValues();
    if (!isWholeObject(subs))
        return true;
    return isSingleFaceObject(objs.front());
}

void FeatureExtrude::syncUpToShape(const App::PropertyLinkSub &face, App::PropertyLinkSubList &shape)
{
    auto obj = face.getValue();
    if (!obj) {
        if (shape.getSize())
            shape.setValues(std::vector<App::DocumentObject*>(), std::vector<std::string>());
        return;
    }
    std::vector<std::string> subs = face.getSubValues();
    // UpToFace on a whole object of several faces has always meant its first
    // face (getUpToFace() takes it), where UpToShape means them all
    if (isWholeObject(subs)) {
        shape.setValue(obj, isSingleFaceObject(obj) ? subs : std::vector<std::string> {"Face1"});
        return;
    }
    // With the mapped names: a face that is gone is "?Face5" here and only
    // its mapped name says what it was. Copied without, the mirror was left
    // a name with no history -- and as the mirror is the one the panel edits,
    // the panel found nothing again by name (pd-refound-references.py).
    auto shadows = face.getShadowSubs();
    shape.setValues(std::vector<App::DocumentObject*>(subs.size(), obj), std::move(subs),
                    std::move(shadows));
}

void FeatureExtrude::syncUpToFace(const App::PropertyLinkSubList &shape,
                                  App::PropertyLinkSub &face,
                                  App::PropertyEnumeration &type)
{
    if (isSingleUpToFace(shape)) {
        // with the mapped names, as syncUpToShape() copies them
        auto shadows = shape.getShadowSubs();
        face.setValue(shape.getValues().front(), shape.getSubValues(), std::move(shadows));
        if (strcmp(type.getValueAsString(), "UpToShape") == 0)
            type.setValue("UpToFace");
        return;
    }
    if (face.getValue())
        face.setValue(nullptr);
    if (shape.getSize() && strcmp(type.getValueAsString(), "UpToFace") == 0)
        type.setValue("UpToShape");
}

void FeatureExtrude::onDocumentRestored()
{
    {
        Base::StateLocker guard(syncingSides);
        if (strcmp(Type.getValueAsString(), "TwoLengths") == 0) {
            Type.setValue("Length");
            Type2.setValue("Length");
            SideType.setValue("Two sides");
        }
        else if (Midplane.getValue() && strcmp(SideType.getValueAsString(), "One side") == 0) {
            // Midplane was read only for the lengths: an up-to feature built
            // one side, whatever it said
            std::string method(Type.getValueAsString());
            if (method == "Length" || method == "ThroughAll")
                SideType.setValue("Symmetric");
        }
        if (strcmp(Type2.getValueAsString(), "TwoLengths") == 0)
            Type2.setValue("Length");
        // Midplane is Symmetric's alias; upstream saves it false
        bool symmetric = strcmp(SideType.getValueAsString(), "Symmetric") == 0;
        if (Midplane.getValue() != symmetric)
            Midplane.setValue(symmetric);
        // A file from before the panel edited UpToShape has its face in UpToFace
        if (UpToFace.getValue() && !UpToShape.getSize())
            syncUpToShape(UpToFace, UpToShape);
        if (UpToFace2.getValue() && !UpToShape2.getSize())
            syncUpToShape(UpToFace2, UpToShape2);
    }
    // Files up to 1141 have the outer taper angles marked read only
    updateProperties();
    ProfileBased::onDocumentRestored();
}

void FeatureExtrude::handleChangedPropertyName(Base::XMLReader &reader, const char * TypeName, const char *Name)
{
    if (strcmp(TypeName, App::PropertyAngle::getClassTypeId().getName()) == 0) {
        // Deliberately change 'InnerTaperAngle' to TaperAngleInner to identify
        // document from Link branch
        if (strcmp(Name, "InnerTaperAngle") == 0) {
            AutoTaperInnerAngle.setValue(false);
            TaperInnerAngle.Restore(reader);
            return;
        } else if (strcmp(Name, "InnerTaperAngleRev") == 0) {
            AutoTaperInnerAngle.setValue(false);
            TaperInnerAngleRev.Restore(reader);
            return;
        }
    }
    ProfileBased::handleChangedPropertyName(reader, TypeName, Name);
}

void FeatureExtrude::onChanged(const App::Property *prop)
{
    // Keep the aliases in step: Midplane with Symmetric, TwoLengths as two
    // sides, UpToFace with UpToShape. Undo and redo bring back values that
    // were in step already.
    if (!isRestoring() && !syncingSides
            && !(getDocument() && getDocument()->isPerformingTransaction())) {
        Base::StateLocker guard(syncingSides);
        if (prop == &Midplane) {
            if (Midplane.getValue())
                SideType.setValue("Symmetric");
            else if (strcmp(SideType.getValueAsString(), "Symmetric") == 0)
                SideType.setValue("One side");
        }
        else if (prop == &SideType) {
            bool symmetric = strcmp(SideType.getValueAsString(), "Symmetric") == 0;
            if (Midplane.getValue() != symmetric)
                Midplane.setValue(symmetric);
        }
        else if (prop == &Type) {
            if (strcmp(Type.getValueAsString(), "TwoLengths") == 0) {
                Type.setValue("Length");
                Type2.setValue("Length");
                SideType.setValue("Two sides");
                Midplane.setValue(false);
            }
        }
        else if (prop == &Type2) {
            if (strcmp(Type2.getValueAsString(), "TwoLengths") == 0)
                Type2.setValue("Length");
        }
        else if (prop == &UpToFace)
            syncUpToShape(UpToFace, UpToShape);
        else if (prop == &UpToFace2)
            syncUpToShape(UpToFace2, UpToShape2);
        else if (prop == &UpToShape)
            syncUpToFace(UpToShape, UpToFace, Type);
        else if (prop == &UpToShape2)
            syncUpToFace(UpToShape2, UpToFace2, Type2);
    }

    if (prop == &StartType) {
        const std::string type = StartType.getValueAsString();
        StartOffset.setReadOnly(type == "Profile plane");
        StartReference.setReadOnly(type != "Reference");
    }

    if (prop == &TaperAngle
            || prop == &TaperAngleRev
            || prop == &AutoTaperInnerAngle)
    {
        // The inner ones follow; the outer ones are the user's, open by the
        // side they are of (updateProperties())
        const bool follow = AutoTaperInnerAngle.getValue();
        TaperInnerAngle.setReadOnly(follow);
        TaperInnerAngleRev.setReadOnly(follow);
        if (follow) {
            TaperInnerAngle.setValue(-TaperAngle.getValue());
            TaperInnerAngleRev.setValue(-TaperAngleRev.getValue());
        }
    }

    // What the method leaves open, as it is chosen: a worker's recompute runs
    // no execute() here
    if (isAttachedToDocument() && !isRestoring()
            && (prop == &Type || prop == &Type2 || prop == &SideType)) {
        updateProperties();
    }

    if (prop == &TaperAngleRev || prop == &TaperAngle2) {
        if (!prop->testStatus(App::Property::User1)) {
            Base::ObjectStatusLocker<App::Property::Status, App::Property> guard(
                    App::Property::User1, const_cast<App::Property*>(prop));
            if (prop == &TaperAngleRev)
                TaperAngle2.setValue(TaperAngleRev.getValue());
            else
                TaperAngleRev.setValue(TaperAngle2.getValue());
        }
    }
    ProfileBased::onChanged(prop);
}

