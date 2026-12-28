/***************************************************************************
 *   Copyright (c) 2013 Luke Parry <l.parry@warwick.ac.uk>                 *
 *                 2022 WandererFan <wandererfan@gmail.com>                *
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

#include <QStringList>

#include "TechDrawParams.h"
#ifndef _PreComp_
# include <algorithm>
# include <cstdlib>
# include <sstream>

# include <QLocale>
# include <QRegularExpression>
# include <QRegularExpressionMatch>
# include <QString>
# include <QStringList>

# include <TopTools_IndexedMapOfShape.hxx>
# include <Standard_Failure.hxx>
# include <BRep_Tool.hxx>
# include <BRepAdaptor_Curve.hxx>
# include <GCPnts_AbscissaPoint.hxx>
# include <BRepBuilderAPI_MakeEdge.hxx>
# include <BRepBuilderAPI_MakeFace.hxx>
# include <BRepClass_FaceClassifier.hxx>
# include <BRepTools.hxx>
# include <BRepGProp.hxx>
# include <GProp_GProps.hxx>
# include <ShapeAnalysis.hxx>
# include <BRepBuilderAPI_MakeVertex.hxx>
# include <BRepExtrema_DistShapeShape.hxx>
# include <BRepLProp_CLProps.hxx>
# include <GeomAPI_ExtremaCurveCurve.hxx>
# include <gp_Circ.hxx>
# include <gp_Elips.hxx>
# include <gp_Pnt.hxx>
# include <gp_Pnt2d.hxx>
# include <Geom_Plane.hxx>
# include <Geom_Surface.hxx>
# include <Geom2d_Curve.hxx>
# include <Geom2dAPI_ProjectPointOnCurve.hxx>
# include <Precision.hxx>
# include <TopExp.hxx>
# include <TopExp_Explorer.hxx>
# include <TopoDS.hxx>
# include <TopoDS_Edge.hxx>
# include <TopoDS_Shape.hxx>
#endif

#include <QCoreApplication>
#include <regex>

#include <App/Application.h>
#include <App/Document.h>
#include <App/PropertyUnits.h>
#include <App/RecomputeHook.h>
#include <Base/Console.h>
#include <Base/Parameter.h>
#include <Base/Quantity.h>
#include <Base/Matrix.h>
#include <Base/Tools.h>
#include <Base/UnitsApi.h>

#include <Mod/Measure/App/Measurement.h>
#include <Mod/Part/App/Geometry.h>
#include <Mod/Part/App/TopoShape.h>

#include <Mod/TechDraw/App/DrawViewDimensionPy.h> // generated from DrawViewDimensionPy.xml

#include "DrawViewDimension.h"
#include "DimensionFormatter.h"
#include "DrawBrokenView.h"
#include "DrawUtil.h"
#include "DrawViewPart.h"
#include "DrawViewSection.h"
#include "Geometry.h"
#include "GeometryMatcher.h"
#include "GeometryObject.h"
#include "Preferences.h"
#include "ShapeUtils.h"

using namespace TechDraw;
using namespace Part;
using DU = DrawUtil;

// Reasons a dimension fails, said with the element they are about; the
// dimension's kind and view are put round them by execute()'s described()
// (docs/TechDrawErrors.md 3.3)
namespace
{
/// \a text, marked with QT_TRANSLATE_NOOP("TechDraw", ...), translated
std::string translated(const char* text)
{
    return QCoreApplication::translate("TechDraw", text).toStdString();
}

}  // namespace

std::string DrawViewDimension::viewLabelSaid(const App::DocumentObject* view)
{
    if (!view) {
        return {};
    }
    QString label = QString::fromUtf8(view->Label.getValue()).trimmed();
    while (label.endsWith(QStringLiteral(" -"))) {
        label.chop(2);
        label = label.trimmed();
    }
    if (label.isEmpty() || label == QStringLiteral("-")) {
        label = QString::fromLatin1(view->getNameInDocument());
    }
    return label.toStdString();
}

namespace
{
/// \a sub (Edge5, Vertex2) is not in \a view, and what to do: in the form of
/// the other reasons since 2026-12-13, a remedy at the end, the section
/// clause on a section
std::string notInView(const std::string& sub, const App::DocumentObject* view)
{
    const bool section = view && view->isDerivedFrom(DrawViewSection::getClassTypeId());
    return QCoreApplication::translate(
               "TechDraw", "the view has no %1 now. Edit the dimension to pick the element%2.")
        .arg(QString::fromStdString(sub),
             section ? QCoreApplication::translate("TechDraw", ", or put the section plane back")
                     : QString())
        .toStdString();
}

/// \a shape of a 3D reference is not the \a wanted kind
std::string not3d(const ReferenceEntry& ref, TopAbs_ShapeEnum wanted)
{
    const TopoDS_Shape shape = ref.getGeometry();
    QString name = QString::fromStdString(ref.getSubName());
    if (App::DocumentObject* obj = ref.getObject()) {
        name = QString::fromUtf8(obj->Label.getValue()) + QStringLiteral(".") + name;
    }
    if (shape.IsNull()) {
        return QCoreApplication::translate("TechDraw", "the 3D reference %1 has no shape")
            .arg(name)
            .toStdString();
    }
    const char* kinds[] = {"compound", "compsolid", "solid", "shell", "face",
                           "wire", "edge", "vertex", "shape"};
    const QString found = QString::fromLatin1(kinds[std::min<int>(shape.ShapeType(), 8)]);
    if (wanted == TopAbs_EDGE) {
        return QCoreApplication::translate("TechDraw", "the 3D reference %1 is a %2, not an edge")
            .arg(name, found)
            .toStdString();
    }
    return QCoreApplication::translate("TechDraw", "the 3D reference %1 is a %2, not a vertex")
        .arg(name, found)
        .toStdString();
}

std::string notInView(const ReferenceEntry& ref)
{
    return notInView(ref.getSubName(), ref.getObject());
}

/// What is wrong with \a dim's 2D references, or nothing: checkReferences2D()
/// said only that something was ("Dimension object has invalid 2d
/// references")
std::string whyReferences2DInvalid(const DrawViewDimension* dim)
{
    const std::vector<App::DocumentObject*>& objects = dim->References2D.getValues();
    const std::vector<std::string>& subElements = dim->References2D.getSubValues();
    if (objects.empty() || subElements.empty()) {
        return translated(QT_TRANSLATE_NOOP("TechDraw", "it has no references"));
    }
    if (subElements.front().empty() && !dim->References3D.getValues().empty()) {
        return {};
    }
    DrawViewPart* view = dim->getViewPart();
    for (const auto& sub : subElements) {
        if (sub.empty()) {
            return translated(
                QT_TRANSLATE_NOOP("TechDraw", "a reference names no element of the view"));
        }
        int index = -1;
        try {
            index = DrawUtil::getIndexFromName(sub);
        }
        catch (const Base::Exception&) {
            return QCoreApplication::translate("TechDraw", "%1 is not an element name")
                .arg(QString::fromStdString(sub))
                .toStdString();
        }
        const std::string kind = DrawUtil::getGeomTypeFromName(sub);
        if (kind == "Edge" && (!view || !view->getGeomByIndex(index))) {
            return notInView(sub, view);
        }
        if (kind == "Vertex" && (!view || !view->getProjVertexByIndex(index))) {
            return notInView(sub, view);
        }
        if (kind == "Face"
            && (!view || index < 0 || std::size_t(index) >= view->getFaceGeometry().size())) {
            return notInView(sub, view);
        }
    }
    return {};
}
}// namespace

//===========================================================================
// DrawViewDimension
//===========================================================================

PROPERTY_SOURCE(TechDraw::DrawViewDimension, TechDraw::DrawView)

const char* DrawViewDimension::TypeEnums[] = {"Distance",  "DistanceX", "DistanceY",
                                              "DistanceZ", "Radius",    "Diameter",
                                              "Angle",     "Angle3Pt",  "Area",
                                              nullptr};

const char* DrawViewDimension::MeasureTypeEnums[] = {"True", "Projected", nullptr};

// constraint to set the step size to 0.1
static const App::PropertyQuantityConstraint::Constraints ToleranceConstraint = {-DBL_MAX, DBL_MAX,
                                                                                 0.1};
// constraint to force positive values
static const App::PropertyQuantityConstraint::Constraints PositiveConstraint = {0.0, DBL_MAX, 0.1};

DrawViewDimension::DrawViewDimension()
{
    //create the formatter since it will be needed to set default property values
    m_formatter = new DimensionFormatter(this);

    ADD_PROPERTY_TYPE(References2D, (nullptr, nullptr), "", (App::Prop_None),
                      "Projected Geometry References");
    References2D.setScope(App::LinkScope::Global);
    ADD_PROPERTY_TYPE(References3D, (nullptr, nullptr), "", (App::Prop_None),
                      "3D Geometry References");
    References3D.setScope(App::LinkScope::Global);

    ADD_PROPERTY_TYPE(FormatSpec, (getDefaultFormatSpec()), "Format", App::Prop_None,
                      "Dimension format");
    ADD_PROPERTY_TYPE(FormatSpecOverTolerance, (getDefaultFormatSpec(true)), "Format",
                      App::Prop_None, "Dimension overtolerance format");
    ADD_PROPERTY_TYPE(FormatSpecUnderTolerance, (getDefaultFormatSpec(true)), "Format",
                      App::Prop_None, "Dimension undertolerance format");
    ADD_PROPERTY_TYPE(Arbitrary, (false), "Format", App::Prop_None, "Value overridden by user");
    ADD_PROPERTY_TYPE(ArbitraryTolerances, (false), "Format", App::Prop_None,
                      "Tolerance values overridden by user");

    Type.setEnums(TypeEnums);//dimension type: length, radius etc
    ADD_PROPERTY(Type, ((long)0));
    MeasureType.setEnums(MeasureTypeEnums);
    ADD_PROPERTY(MeasureType, ((long)1));//Projected (or True) measurement
    ADD_PROPERTY_TYPE(MeasureAlongEdge, (false), "", App::Prop_None,
                      "For a distance on one edge: its length along the edge, as the length of "
                      "an arc, instead of the straight distance between its ends. With the "
                      "measurement True, the length of the edge in the model. Off: the "
                      "straight distance.");
    ADD_PROPERTY_TYPE(TheoreticalExact, (false), "", App::Prop_None,
                      "If theoretical exact (basic) dimension");
    ADD_PROPERTY_TYPE(EqualTolerance, (true), "", App::Prop_None,
                      "If over- and undertolerance are equal");

    ADD_PROPERTY_TYPE(OverTolerance, (0.0), "", App::Prop_None,
                      "Overtolerance value\nIf 'Equal Tolerance' is true this is also\nthe negated "
                      "value for 'Under Tolerance'");
    OverTolerance.setUnit(Base::Unit::Length);
    OverTolerance.setConstraints(&ToleranceConstraint);
    ADD_PROPERTY_TYPE(UnderTolerance, (0.0), "", App::Prop_None,
                      "Undertolerance value\nIf 'Equal Tolerance' is true it will be replaced\nby "
                      "negative value of 'Over Tolerance'");
    UnderTolerance.setUnit(Base::Unit::Length);
    UnderTolerance.setConstraints(&ToleranceConstraint);
    ADD_PROPERTY_TYPE(Inverted, (false), "", App::Prop_None,
                      "The dimensional value is displayed inverted");
    ADD_PROPERTY_TYPE(Supplement, (false), "PMI", App::Prop_ReadOnly,
                      "On: shows the angle beside the one between the two lines, such as 60 "
                      "instead of 120. A dimension from the 3D model sets this itself.");

    ADD_PROPERTY_TYPE(AngleOverride, (false), "Override", App::Prop_None,
                      "User specified angles");
    ADD_PROPERTY_TYPE(LineAngle, (0.0), "Override", App::Prop_None, "Dimension line angle");
    ADD_PROPERTY_TYPE(ExtensionAngle, (0.0), "Override", App::Prop_None, "Extension line angle");

    ADD_PROPERTY_TYPE(UseActualArea, (true), "Area", App::Prop_None,
                      "On: an area dimension measures the face less its holes. "
                      "Off: everything inside the face's outer boundary, holes included.");
    ADD_PROPERTY_TYPE(UseAreaLeaderPoint, (false), "Area", App::Prop_None,
                      "On: an area dimension's leader ends at Area Leader Point. "
                      "Off: it ends at the middle of the face.");
    ADD_PROPERTY_TYPE(AreaLeaderPoint, (Base::Vector3d(0, 0, 0)), "Area", App::Prop_None,
                      "Where an area dimension's leader ends when Use Area Leader Point is on: "
                      "millimetres on the drawing from the middle of the view, Y pointing down. "
                      "Set by dragging the leader's end while the dimension is selected.");

    ADD_PROPERTY_TYPE(SavedGeometry, ()  ,"References",(App::PropertyType)(App::Prop_None),"Reference Geometry");
    SavedGeometry.setOrderRelevant(true);
    // what a recompute records of the elements its references are on -- also
    // of one the model changed (whyNotVouched()): a result, like the centres
    // below. Put back by an undo, it leaves nothing to recompute.
    SavedGeometry.setStatus(App::Property::Output, true);
    ADD_PROPERTY_TYPE(SavedNames, () ,"References",(App::PropertyType)(App::Prop_None),
                      "Names of the projected elements the 2D references point at");
    SavedNames.setStatus(App::Property::Hidden, true);
    ADD_PROPERTY_TYPE(SavedGeometryCentres, (), "References", (App::PropertyType)(App::Prop_None),
                      "Where the view's source shapes were centred when each item of Saved "
                      "Geometry was recorded, so that geometry can be moved to match when the "
                      "view's centre shifts. Kept by the program, for dimensions on the view's "
                      "2D geometry only.");
    SavedGeometryCentres.setStatus(App::Property::Hidden, true);
    SavedGeometryCentres.setStatus(App::Property::Output, true);
    SavedGeometryCentres.setStatus(App::Property::NoModify, true);
    ADD_PROPERTY_TYPE(MissingReferences, (), "References", (App::PropertyType)(App::Prop_None),
                      "References whose element is not found any more, by its name or by its "
                      "shape, after the view changed. The dimension is not measured and shows "
                      "an error while one is listed: edit the dimension to check a guess or "
                      "to pick the element");
    MissingReferences.setStatus(App::Property::Output, true);
    MissingReferences.setStatus(App::Property::ReadOnly, true);
    // not written from Python either: the recompute's to say
    MissingReferences.setStatus(App::Property::Immutable, true);
    ADD_PROPERTY_TYPE(Source, (nullptr), "PMI", App::Prop_None,
                      "The PMI dimension of the 3D model shown: its tolerance, basic flag and "
                      "decimals are the 3D one's, edited here or there");
    // On the page, of an object inside the part's Body
    Source.setScope(App::LinkScope::Global);

    // hide the DrawView properties that don't apply to Dimensions
    ScaleType.setStatus(App::Property::ReadOnly, true);
    ScaleType.setStatus(App::Property::Hidden, true);
    Scale.setStatus(App::Property::ReadOnly, true);
    Scale.setStatus(App::Property::Hidden, true);
    Rotation.setStatus(App::Property::ReadOnly, true);
    Rotation.setStatus(App::Property::Hidden, true);
    Caption.setStatus(App::Property::Hidden, true);
    LockPosition.setStatus(App::Property::Hidden, true);

    // by default EqualTolerance is true, thus make UnderTolerance read-only
    UnderTolerance.setStatus(App::Property::ReadOnly, true);
    FormatSpecUnderTolerance.setStatus(App::Property::ReadOnly, true);

    measurement = new Measure::Measurement();
    //TODO: should have better initial datumLabel position than (0, 0) in the DVP?? something closer to the object being measured?

    //initialize the descriptive geometry.
    //TODO: should this be more like DVP with a "geometry object"?
    resetLinear();
    resetAngular();
    resetArc();
    resetArea();
    m_hasGeometry = false;
    m_matcher = new GeometryMatcher(this);
    m_referencesCorrect = true;
}

DrawViewDimension::~DrawViewDimension()
{
    delete measurement;
    measurement = nullptr;
    delete m_formatter;
    delete m_matcher;
}

void DrawViewDimension::resetLinear()
{
    m_linearPoints.first(Base::Vector3d(0, 0, 0));
    m_linearPoints.second(Base::Vector3d(0, 0, 0));
}

void DrawViewDimension::resetAngular()
{
    m_anglePoints.first(Base::Vector3d(0, 0, 0));
    m_anglePoints.second(Base::Vector3d(0, 0, 0));
    m_anglePoints.vertex(Base::Vector3d(0, 0, 0));
}

void DrawViewDimension::resetArea()
{
    m_areaPoint = areaPoint();
}

void DrawViewDimension::resetArc()
{
    m_arcPoints.isArc = false;
    m_arcPoints.center = Base::Vector3d(0, 0, 0);
    m_arcPoints.onCurve.first(Base::Vector3d(0, 0, 0));
    m_arcPoints.onCurve.second(Base::Vector3d(0, 0, 0));
    m_arcPoints.arcEnds.first(Base::Vector3d(0, 0, 0));
    m_arcPoints.arcEnds.second(Base::Vector3d(0, 0, 0));
    m_arcPoints.midArc = Base::Vector3d(0, 0, 0);
    m_arcPoints.arcCW = false;
}

void DrawViewDimension::onChanged(const App::Property* prop)
{
    m_measureValid = false;
    if (prop == &References3D) {
        //have to rebuild the Measurement object
        clear3DMeasurements();//Measurement object
        if (!(References3D.getValues()).empty()) {
            setAll3DMeasurement();
        }
    }

    if (isRestoring()) {
        DrawView::onChanged(prop);
        return;
    }

    if (prop == &OverTolerance || prop == &UnderTolerance || prop == &TheoreticalExact) {
        writeToSource(prop);
    }
    else if (prop == &Source) {
        syncFromSource();
    }

    // an undo or redo puts what was saved of the references back itself: saving
    // it again from the references it restores would throw that away -- a
    // Cancel of the edit that took a reference by its name left the file's
    // name recorded over with the element it was left on.  So does a worker's
    // result put in: what its execute() saved comes with the references, and
    // the view here is not yet the one it measured -- its own result is put in
    // after (docs/WorkerProcess.md sec 86)
    const bool undoing = (getDocument() && getDocument()->isPerformingTransaction())
        || App::RecomputeHook::puttingIn();
    if (prop == &References2D) {
        if (!undoing) {
            updateSavedGeometry();
            updateSavedNames();
            // set again -- by the user, or found by the ladder: no longer
            // missing
            if (!MissingReferences.getValues().empty()) {
                MissingReferences.setValues(std::vector<std::string>());
            }
        }
    } else if (prop == &References3D) {
        // remove the old measurement object
        clear3DMeasurements();
        if (!(References3D.getValues()).empty()) {
            // rebuild the Measurement object
            setAll3DMeasurement();
        }
        else if (MeasureType.isValue("True")) {//empty 3dRefs, but True
            MeasureType.touch();               //run MeasureType logic for this case
        }
        if (!undoing) {
            updateSavedGeometry();
        }
        return;
    }
    else if (prop == &Type) {//why??
        FormatSpec.setValue(getDefaultFormatSpec().c_str());

        DimensionType type = static_cast<DimensionType>(Type.getValue());
        if (type == DimensionType::Angle || type == DimensionType::Angle3Pt) {
            OverTolerance.setUnit(Base::Unit::Angle);
            UnderTolerance.setUnit(Base::Unit::Angle);
        }
        else {
            OverTolerance.setUnit(Base::Unit::Length);
            UnderTolerance.setUnit(Base::Unit::Length);
        }
        return;
    }
    else if (prop == &TheoreticalExact) {
        // if TheoreticalExact disable tolerances and set them to zero
        if (TheoreticalExact.getValue()) {
            OverTolerance.setValue(0.0);
            UnderTolerance.setValue(0.0);
            OverTolerance.setReadOnly(true);
            UnderTolerance.setReadOnly(true);
            FormatSpecOverTolerance.setReadOnly(true);
            FormatSpecUnderTolerance.setReadOnly(true);
            ArbitraryTolerances.setValue(false);
            ArbitraryTolerances.setReadOnly(true);
        }
        else {
            OverTolerance.setReadOnly(false);
            FormatSpecOverTolerance.setReadOnly(false);
            ArbitraryTolerances.setReadOnly(false);
            if (!EqualTolerance.getValue()) {
                UnderTolerance.setReadOnly(false);
                FormatSpecUnderTolerance.setReadOnly(false);
            }
        }
        return;
    }
    else if (prop == &EqualTolerance) {
        // if EqualTolerance set negated overtolerance for untertolerance
        // then also the OverTolerance must be positive
        if (EqualTolerance.getValue()) {
            // if OverTolerance is negative or zero, first set it to zero
            if (OverTolerance.getValue() < 0) {
                OverTolerance.setValue(0.0);
            }
            OverTolerance.setConstraints(&PositiveConstraint);
            UnderTolerance.setValue(-1.0 * OverTolerance.getValue());
            UnderTolerance.setUnit(OverTolerance.getUnit());
            UnderTolerance.setReadOnly(true);
            FormatSpecUnderTolerance.setValue(FormatSpecOverTolerance.getValue());
            FormatSpecUnderTolerance.setReadOnly(true);
        }
        else {
            OverTolerance.setConstraints(&ToleranceConstraint);
            if (!TheoreticalExact.getValue()) {
                UnderTolerance.setReadOnly(false);
                FormatSpecUnderTolerance.setReadOnly(false);
            }
        }
        return;
    }
    else if (prop == &OverTolerance) {
        // if EqualTolerance set negated overtolerance for untertolerance
        if (EqualTolerance.getValue()) {
            UnderTolerance.setValue(-1.0 * OverTolerance.getValue());
            UnderTolerance.setUnit(OverTolerance.getUnit());
        }
        return;
    }
    else if (prop == &FormatSpecOverTolerance) {
        if (!ArbitraryTolerances.getValue()) {
            FormatSpecUnderTolerance.setValue(FormatSpecOverTolerance.getValue());
        }
        return;
    }
    else if (prop == &FormatSpecUnderTolerance) {
        if (!ArbitraryTolerances.getValue()) {
            FormatSpecOverTolerance.setValue(FormatSpecUnderTolerance.getValue());
        }
        return;
    }

    DrawView::onChanged(prop);
}

namespace
{
// The precision of a printf-style spec ("%.2f", "R%.3w", "%+.2f") set to n places
std::string withPlaces(const std::string& spec, int n)
{
    static const std::regex re("%([+]?)(\\.[0-9]+)?([a-zA-Z])");
    return std::regex_replace(spec, re, "%$1." + std::to_string(n) + "$3");
}

template<class P>
P* sourceProperty(App::DocumentObject* src, const char* name)
{
    return src ? freecad_cast<P*>(src->getPropertyByName(name)) : nullptr;
}
}  // namespace

void DrawViewDimension::syncFromSource()
{
    App::DocumentObject* src = Source.getValue();
    auto basic = sourceProperty<App::PropertyBool>(src, "Basic");
    auto upper = sourceProperty<App::PropertyQuantity>(src, "Upper");
    auto lower = sourceProperty<App::PropertyQuantity>(src, "Lower");
    if (!basic || !upper || !lower) {
        return;  // none, or not a PMI dimension
    }
    Base::StateLocker guard(m_syncing);
    auto fitProp = sourceProperty<App::PropertyString>(src, "Fit");
    std::string fit = fitProp ? fitProp->getValue() : "";
    auto placesProp = sourceProperty<App::PropertyInteger>(src, "DecimalPlaces");
    int places = placesProp ? placesProp->getValue() : -1;
    if (places < 0) {
        // The set's
        for (App::DocumentObject* in : src->getInList()) {
            if (in->getTypeId().getName() == std::string("PMI::AnnotationSet")) {
                if (auto p = sourceProperty<App::PropertyInteger>(in, "DecimalPlaces")) {
                    places = p->getValue();
                }
                break;
            }
        }
    }

    bool isBasic = basic->getValue();
    if (TheoreticalExact.getValue() != isBasic) {
        TheoreticalExact.setValue(isBasic);
    }
    // A basic dimension has no tolerance, one with a fit shows the fit
    double over = (isBasic || !fit.empty()) ? 0.0 : upper->getValue();
    double under = (isBasic || !fit.empty()) ? 0.0 : lower->getValue();
    bool equal = over > 0.0 && std::abs(over + under) < 1e-12;
    if (EqualTolerance.getValue() != equal) {
        EqualTolerance.setValue(equal);
    }
    if (OverTolerance.getValue() != over) {
        OverTolerance.setValue(over);
    }
    if (!equal && UnderTolerance.getValue() != under) {
        UnderTolerance.setValue(under);
    }

    std::string spec = getDefaultFormatSpec();
    std::string tolSpec = getDefaultFormatSpec(true);
    if (places >= 0) {
        spec = withPlaces(spec, places);
        tolSpec = withPlaces(tolSpec, places);
    }
    if (!fit.empty()) {
        spec += " " + fit;
    }
    // One size for several holes, "4X", as the 3D one says it
    if (auto text = sourceProperty<App::PropertyString>(src, "EquivalentText")) {
        static const std::regex times("^[0-9]+X ");
        std::smatch found;
        const std::string said = text->getStrValue();
        if (std::regex_search(said, found, times)) {
            spec = found.str() + spec;
        }
    }
    if (spec != FormatSpec.getValue()) {
        FormatSpec.setValue(spec);
    }
    if (!ArbitraryTolerances.getValue() && tolSpec != FormatSpecOverTolerance.getValue()) {
        FormatSpecOverTolerance.setValue(tolSpec);
        FormatSpecUnderTolerance.setValue(tolSpec);
    }
}

void DrawViewDimension::writeToSource(const App::Property* prop)
{
    App::DocumentObject* src = Source.getValue();
    if (!src || m_syncing || isRestoring() || src->isRestoring()
        || (getDocument() && getDocument()->isPerformingTransaction())) {
        return;
    }
    auto basic = sourceProperty<App::PropertyBool>(src, "Basic");
    auto upper = sourceProperty<App::PropertyQuantity>(src, "Upper");
    auto lower = sourceProperty<App::PropertyQuantity>(src, "Lower");
    if (!basic || !upper || !lower) {
        return;
    }
    if (prop == &TheoreticalExact) {
        if (basic->getValue() != TheoreticalExact.getValue()) {
            basic->setValue(TheoreticalExact.getValue());
        }
        return;
    }
    if (TheoreticalExact.getValue()) {
        return;  // its zeroed tolerance is not the 3D one's
    }
    // A tolerance typed in replaces a fit
    auto fit = sourceProperty<App::PropertyString>(src, "Fit");
    if (fit && *fit->getValue()) {
        fit->setValue("");
    }
    if (prop == &OverTolerance && upper->getValue() != OverTolerance.getValue()) {
        upper->setValue(OverTolerance.getValue());
    }
    else if (prop == &UnderTolerance && lower->getValue() != UnderTolerance.getValue()) {
        lower->setValue(UnderTolerance.getValue());
    }
}

void DrawViewDimension::Restore(Base::XMLReader& reader)
// Old drawings did not have the equal tolerance options.
// We cannot just introduce it as being set to true because that would e.g. destroy tolerances like +1-2
// Therefore set it to false for existing documents
{
    EqualTolerance.setValue(false);
    DrawView::Restore(reader);
}

void DrawViewDimension::onDocumentRestored()
{
    if (has3DReferences()) {
        setAll3DMeasurement();
    }

    DimensionType type = static_cast<DimensionType>(Type.getValue());
    if (type == DimensionType::Angle || type == DimensionType::Angle3Pt) {
        OverTolerance.setUnit(Base::Unit::Angle);
        UnderTolerance.setUnit(Base::Unit::Angle);
    }
}

void DrawViewDimension::handleChangedPropertyType(Base::XMLReader& reader, const char* TypeName,
                                                  App::Property* prop)
{
    if (prop == &OverTolerance && strcmp(TypeName, "App::PropertyFloat") == 0) {
        App::PropertyFloat v;
        v.Restore(reader);
        OverTolerance.setValue(v.getValue());
    }
    else if (prop == &UnderTolerance && strcmp(TypeName, "App::PropertyFloat") == 0) {
        App::PropertyFloat v;
        v.Restore(reader);
        UnderTolerance.setValue(v.getValue());
    }
    else {
        TechDraw::DrawView::handleChangedPropertyType(reader, TypeName, prop);
    }

    // Over/Undertolerance were further changed from App::PropertyQuantity to App::PropertyQuantityConstraint
    if (prop == &OverTolerance && strcmp(TypeName, "App::PropertyQuantity") == 0) {
        App::PropertyQuantity OverToleranceProperty;
        // restore the PropertyQuantity to be able to set its value
        OverToleranceProperty.Restore(reader);
        OverTolerance.setValue(OverToleranceProperty.getValue());
    }
    else if (prop == &UnderTolerance && strcmp(TypeName, "App::PropertyQuantity") == 0) {
        App::PropertyQuantity UnderToleranceProperty;
        // restore the PropertyQuantity to be able to set its value
        UnderToleranceProperty.Restore(reader);
        UnderTolerance.setValue(UnderToleranceProperty.getValue());
    }
}

short DrawViewDimension::mustExecute() const
{
    if (!isRestoring()) {
        if (References2D.isTouched() || References3D.isTouched() || Type.isTouched()) {
            return true;
        }
    }

    return DrawView::mustExecute();
}

bool DrawViewDimension::waitsForInputs() const
{
    for (auto obj : References2D.getValues()) {
        auto view = dynamic_cast<DrawViewPart*>(obj);
        if (!view || !view->waitingForResult()) {
            continue;
        }
        // An older file's dimension, its saved geometry without the centres
        // it was written under, against a view that still has a drawing --
        // a section cutting again: measured against that drawing first,
        // which gives its entries their centres. Left to the making, it was
        // first measured against the new projection alone, and where that
        // one renumbered the view, nothing matched what it was made on: in
        // error (register 297; a migrated page, eleven dimensions on four
        // sections). Once measured it has its centres, and waits -- and
        // waits after its first measure since the open anyway: an entry
        // whose element is gone keeps no centre, and is not measured again
        // in every recompute for it.
        if (view->hasGeometry() && !m_measuredSinceOpen && hasUncentredEntry()) {
            return false;
        }
        return true;
    }
    return false;
}

App::DocumentObjectExecReturn* DrawViewDimension::execute()
{
//    Base::Console().Message("DVD::execute() - %s\n", getNameInDocument());
    syncFromSource();
    if (!okToProceed()) {
        // A view done projecting with nothing drawn will not recompute this:
        // the dimension would keep the points of what it measured before
        // (docs/TechDrawErrors.md 3.3). One still projecting will.
        DrawViewPart* view = getViewPart();
        if (keepUpdated() && view && (has2DReferences() || has3DReferences())
            && !view->hasGeometry() && !view->waitingForResult()) {
            return new App::DocumentObjectExecReturn(
                QCoreApplication::translate("TechDraw",
                                            "The view \"%1\" has nothing drawn to measure")
                    .arg(QString::fromStdString(viewLabelSaid(view)))
                    .toStdString(),
                this);
        }
        return App::DocumentObject::StdReturn;
    }

    m_measuredSinceOpen = true;
    resetLinear();
    resetAngular();
    resetArc();
    resetArea();

    if (!m_savedGeometryFrameChecked) {
        // execute() also runs while a document is still being restored, before
        // the view has projected anything.  the check has to survive that, or
        // the one migration a document gets is spent on an empty view.
        m_savedGeometryFrameChecked = migrateSavedGeometryFrame();
    }

    // what described() names; read again after the recovery ladder below
    ReferenceVector references = getEffectiveReferences();

    // A failure below is the recompute error the user reads: it says which
    // dimension of which view on which elements, and why, and whether its
    // references were matched again by geometry -- the way a reference ends
    // up on the wrong edge (entry 178: "Invalid selection - Det = 0" said none
    // of it). Translatable (docs/TechDrawErrors.md 3.3).
    // The view and the elements are said here, once: the view's Label
    // quoted, trimmed (viewLabelSaid()); the reasons do not say them again
    // (the user, 2026-12-13). A reason saying an element's shape is not
    // found leaves out that it was matched by its shape (rematched false).
    auto described = [&](const std::string& why, bool rematched = true) {
        QString subs;
        for (const auto& ref : references) {
            if (!ref.getSubName().empty()) {
                subs += (subs.isEmpty() ? QString() : QStringLiteral(", "))
                    + QString::fromStdString(ref.getSubName());
            }
        }
        DrawViewPart* view = getViewPart();
        const QString kind = QString::fromLatin1(Type.getValueAsString());
        const QString label = QString::fromStdString(viewLabelSaid(view));
        const QString reason = why.empty()
            ? QCoreApplication::translate("TechDraw", "the measurement failed")
            : QString::fromStdString(why);
        QString text;
        if (view && !subs.isEmpty()) {
            text = QCoreApplication::translate("TechDraw", "%1 dimension on %2 of \"%3\": %4")
                       .arg(kind, subs, label, reason);
        }
        else if (view) {
            text = QCoreApplication::translate("TechDraw", "%1 dimension on \"%2\": %3")
                       .arg(kind, label, reason);
        }
        else if (!subs.isEmpty()) {
            text = QCoreApplication::translate("TechDraw", "%1 dimension on %2: %3")
                       .arg(kind, subs, reason);
        }
        else {
            text = QCoreApplication::translate("TechDraw", "%1 dimension: %2").arg(kind, reason);
        }
        if (rematched && !m_referencesCorrect && !SavedGeometry.getValues().empty()) {
            text += QCoreApplication::translate(
                "TechDraw", ". Its references were matched again by geometry after the "
                            "view changed: check that they still name the intended elements");
        }
        return new App::DocumentObjectExecReturn(text.toStdString(), this);
    };

    try {
        // the first rung of the recovery ladder: an element that still carries the
        // name the reference was made against, and has its saved geometry, is the
        // element the reference means, whatever number the projection gives it
        // now -- the name tells it from a coincident copy.  the geometry search
        // below is the fallback for a reference this cannot place.
        fixByName();

        // before the comparison: a null entry matches nothing, and the
        // reference it stands for would never be found again by geometry
        if (!isRestoring()) {
            fillNullSavedGeometry();
        }

        const std::vector<TopoShape> savedGeometry = SavedGeometry.getValues();
        if (!savedGeometry.empty()) {
            // we can only correct references if we have saved geometry for comparison
            m_referencesCorrect = compareSavedGeometry();
            if (!m_referencesCorrect) {
                m_referencesCorrect = fixExactMatch();
                if (!m_referencesCorrect) {
                    handleNoExactMatch();
                }
            }
        }

        // a reference neither rung found, whose name is another element's now:
        // the user's to settle.  its saved name is kept for their edit, not
        // recorded over with the element it is left on.
        std::string moved = isRestoring() ? std::string() : whyNameMoved();
        if (!moved.empty()) {
            references = getEffectiveReferences();
            return described(moved);
        }

        // a reference left on an element without its geometry, where the
        // view was renumbered and no name says it is its own: not the user's
        // to guess either, and never measured silently (docs/TechDrawErrors.md 5)
        std::string unverified = isRestoring() ? std::string() : whyNotVouched();
        if (!unverified.empty()) {
            references = getEffectiveReferences();
            return described(unverified, false);
        }

        // record the names of the references we believe in.  that is what gives a
        // document written before names existed something to recover with, and
        // what keeps a reference the ladder just repointed current.
        if (!isRestoring() && m_referencesCorrect) {
            updateSavedNames();
        }
    }
    catch (const Base::Exception& e) {
        // a reference with no geometry fails here first ("Dimension Reference
        // has null geometry"): said with the element it names, where it can be
        // (docs/TechDrawErrors.md 3.3)
        references = getEffectiveReferences();
        std::string why =
            References3D.getValues().empty() ? whyReferences2DInvalid(this) : std::string();
        return described(why.empty() ? std::string(e.what()) : why);
    }
    catch (const Standard_Failure& e) {
        // OCCT's, from the geometry of a reference: no further than this
        // dimension, and said with its kind -- its message is often empty
        // (docs/WorkerProcess.md sec 46)
        references = getEffectiveReferences();
        std::string why = e.ExceptionType();
        if (e.GetMessageString() && *e.GetMessageString()) {
            why += std::string(": ") + e.GetMessageString();
        }
        return described(why);
    }

    //we have either or both valid References3D and References2D
    references = getEffectiveReferences();

    if (References3D.getValues().empty()) {
        std::string why = whyReferences2DInvalid(this);
        if (!why.empty()) {
            Base::Console().Warning("%s has invalid 2D References\n", getNameInDocument());
            return described(why);
        }
    }

    try {
        takeSideOfSource(references);
        measure(references);
    }
    catch (const Base::Exception& e) {
        keepMeasurement();
        return described(e.what());
    }
    catch (const std::exception& e) {
        keepMeasurement();
        return described(e.what());
    }
    keepMeasurement();

    overrideKeepUpdated(false);
    return DrawView::execute();
}

//! A DistanceX or DistanceY of one edge measures that edge's extent along its
//! axis. An edge with none there -- a horizontal edge under a DistanceY --
//! is not what it is to measure: the dimension cannot have been made on it
//! (the tools refuse it), so it was left there, and "0.00" drawn as a
//! measurement hides that (288: a DistanceY kept on a horizontal edge).
//! "None" is within DrawUtil::fpCompare's default tolerance, FLT_EPSILON in
//! the view's units, the one the dimension tools tell a horizontal or a
//! vertical edge by (DimensionValidators.cpp). Two vertices, or two edges,
//! level on the axis are a distance of 0 and stay one.
void DrawViewDimension::noExtentOnAxis(const ReferenceVector& references) const
{
    const bool alongX = Type.isValue("DistanceX");
    if (!alongX && !Type.isValue("DistanceY")) {
        return;
    }
    const Base::Vector3d span = m_linearPoints.first() - m_linearPoints.second();
    if (!DrawUtil::fpCompare(alongX ? span.x : span.y, 0.0)) {
        return;
    }
    const QString sub = references.empty() ? QString()
                                           : QString::fromStdString(references.front().getSubName());
    THROWM(Base::RuntimeError,
           (alongX ? QCoreApplication::translate("TechDraw", "%1 has no extent in X")
                   : QCoreApplication::translate("TechDraw", "%1 has no extent in Y"))
               .arg(sub.isEmpty() ? QCoreApplication::translate("TechDraw", "the edge") : sub)
               .toStdString())
}

//! Two lines are at an angle and at its supplement. A dimension of the 3D model
//! says which of them is meant, and may say the other after a change of the
//! model: the drawing never shows the number the model does not (register 882).
//! Its 3D dimension gone, it keeps the side it had.
void DrawViewDimension::takeSideOfSource(const ReferenceVector& references)
{
    auto nominal = sourceProperty<App::PropertyQuantity>(Source.getValue(), "Nominal");
    if (!nominal || !Type.isValue("Angle") || getRefType() != twoEdge) {
        return;
    }
    anglePoints pts = getAnglePointsTwoEdges(references);
    double drawn = (pts.first() - pts.vertex()).GetAngle(pts.second() - pts.vertex())
        * 180.0 / M_PI;
    if (Supplement.getValue()) {
        drawn = 180.0 - drawn;
    }
    const double wanted = nominal->getValue();
    const bool beside = std::fabs(180.0 - drawn - wanted) + 1e-6 < std::fabs(drawn - wanted);
    if (Supplement.getValue() != beside) {
        Supplement.setValue(beside);
    }
}

//! the points of the references as the view's geometry has them now
void DrawViewDimension::measure(const ReferenceVector& references)
{
    if (Type.isValue("Distance") || Type.isValue("DistanceX") || Type.isValue("DistanceY")) {
        if (getRefType() == oneEdge) {
            m_linearPoints = getPointsOneEdge(references);
            if (m_drawFrom.empty()) {
                // the last drawing is the one made, a distance of 0 and all
                noExtentOnAxis(references);
            }
        }
        else if (getRefType() == twoEdge) {
            m_linearPoints = getPointsTwoEdges(references);
        }
        else if (getRefType() == twoVertex) {
            m_linearPoints = getPointsTwoVerts(references);
        }
        else if (getRefType() == vertexEdge) {
            m_linearPoints = getPointsEdgeVert(references);
        }
        else {
            // it "succeeded" with the points of nothing (docs/TechDrawErrors.md 3.3)
            THROWM(Base::RuntimeError,
                   translated(QT_TRANSLATE_NOOP("TechDraw",
                                                "a distance needs one edge, two edges, two "
                                                "vertices, or an edge and a vertex")))
        }
        m_hasGeometry = true;
    }
    else if (Type.isValue("Radius")) {
        m_arcPoints = getArcParameters(references);
        m_hasGeometry = true;
    }
    else if (Type.isValue("Diameter")) {
        m_arcPoints = getArcParameters(references);
        m_hasGeometry = true;
    }
    else if (Type.isValue("Angle")) {
        if (getRefType() != twoEdge) {
            THROWM(Base::RuntimeError,
                   translated(QT_TRANSLATE_NOOP("TechDraw", "an angle needs two edges")))
        }
        m_anglePoints = getAnglePointsTwoEdges(references);
        m_hasGeometry = true;
    }
    else if (Type.isValue("Angle3Pt")) {
        if (getRefType() != threeVertex) {
            THROWM(Base::RuntimeError,
                   translated(QT_TRANSLATE_NOOP("TechDraw",
                                                "a three point angle needs three vertices")))
        }
        m_anglePoints = getAnglePointsThreeVerts(references);
        m_hasGeometry = true;
    }
    else if (Type.isValue("Area")) {
        if (getRefType() != oneFace) {
            THROWM(Base::RuntimeError,
                   translated(QT_TRANSLATE_NOOP("TechDraw", "an area needs one face")))
        }
        m_areaPoint = getAreaParameters(references);
        m_hasGeometry = true;
    }
}

unsigned long DrawViewDimension::measuredAgainst() const
{
    DrawViewPart* view = getViewPart();
    if (!view) {
        return 0;
    }
    GeometryObjectPtr geometry = view->getGeometryObject(true);
    return geometry ? geometry->stamp() : 0;
}

void DrawViewDimension::keepMeasurement()
{
    m_measuredAgainst = measuredAgainst();
    m_measureValid = true;
}

void DrawViewDimension::measured() const
{
    const unsigned long against = measuredAgainst();
    if (m_measuring || (m_measureValid && against == m_measuredAgainst)) {
        return;
    }
    // a cache of what the properties and the view's geometry say: filling it
    // changes nothing anyone can read differently
    auto self = const_cast<DrawViewDimension*>(this);
    m_measuring = true;
    self->resetLinear();
    self->resetAngular();
    self->resetArc();
    self->m_hasGeometry = false;
    if (against != 0
        && (!References3D.getValues().empty() || (has2DReferences() && checkReferences2D()))) {
        try {
            self->measure(getEffectiveReferences());
        }
        catch (...) {
            // nothing measured: why is execute()'s to say, a reading has no
            // one to say it to
            self->resetLinear();
            self->resetAngular();
            self->resetArc();
            self->m_hasGeometry = false;
        }
    }
    m_measuredAgainst = against;
    m_measureValid = true;
    m_measuring = false;
}

// true if we have enough information to execute, false otherwise
bool DrawViewDimension::okToProceed()
{
    if (!keepUpdated()) {
        return false;
    }
    DrawViewPart* dvp = getViewPart();
    if (!dvp)
        return false;

    if (!has2DReferences() && !has3DReferences()) {
        //no references, can't do anything
        return App::DocumentObject::StdReturn;
    }

    if (!getViewPart()->hasGeometry()) {
        //can't do anything until Source has geometry
        return false;
    }

    return true;
}

bool DrawViewDimension::isMultiValueSchema() const { return m_formatter->isMultiValueSchema(); }

std::string DrawViewDimension::formatValue(qreal value, QString qFormatSpec, int partial,
                                           bool isDim)
{
    return m_formatter->formatValue(value, qFormatSpec, partial, isDim);
}

bool DrawViewDimension::haveTolerance()
{
    //if a numeric tolerance is specified AND
    //tolerances are NOT arbitrary
    if ((!DrawUtil::fpCompare(OverTolerance.getValue(), 0.0)
         || !DrawUtil::fpCompare(UnderTolerance.getValue(), 0.0))
        && !ArbitraryTolerances.getValue()) {
        return true;
    }
    return false;
}

std::string DrawViewDimension::getFormattedToleranceValue(int partial)
{
    return m_formatter->getFormattedToleranceValue(partial);
}

////get over and under tolerances
std::pair<std::string, std::string> DrawViewDimension::getFormattedToleranceValues(int partial)
{
    return m_formatter->getFormattedToleranceValues(partial);
}

////partial = 2 unit only
std::string DrawViewDimension::getFormattedDimensionValue(int partial)
{
    return m_formatter->getFormattedDimensionValue(partial);
}

QStringList DrawViewDimension::getPrefixSuffixSpec(QString fSpec)
{
    return m_formatter->getPrefixSuffixSpec(fSpec);
}

//!NOTE: this returns the Dimension value in internal units (ie mm)!!!!
double DrawViewDimension::getDimValue()
{
    //    Base::Console().Message("DVD::getDimValue()\n");
    measured();
    double result = 0.0;
    if (!has2DReferences() && !has3DReferences()) {
        //nothing to measure
        return result;
    }
    if (!getViewPart()) {
        return result;
    }

    if (!getViewPart()->hasGeometry()) { //happens when loading saved document
        return result;
    }

    if (MeasureType.isValue("True")) {
        // True Values
        if (!measurement->has3DReferences()) {
            Base::Console().Warning("%s - True dimension has no 3D References\n",
                                    getNameInDocument());
            return result;
        }
        if (Type.isValue("Distance") || Type.isValue("DistanceX") || Type.isValue("DistanceY")) {
            result = measurement->length();
        }
        else if (Type.isValue("Radius")) {
            result = measurement->radius();
        }
        else if (Type.isValue("Diameter")) {
            result = 2.0 * measurement->radius();
        }
        else if (Type.isValue("Angle") || Type.isValue("Angle3Pt")) {
            result = measurement->angle();
        }
        else if (Type.isValue("Area")) {
            result = measurement->area();
        }
        else {//tarfu
            THROWM(Base::ValueError, "getDimValue() - Unknown Dimension Type (3)")
        }
    }
    else {
        // Projected Values
        if (!checkReferences2D()) {
            Base::Console().Warning("DVD::getDimValue - %s - 2D references are corrupt (5)\n",
                                    getNameInDocument());
            return result;
        }
        result = projectedValue();
        if (AngleOverride.getValue() && Type.isValue("Distance")) {
            // Drawn axonometric for a dimension of the 3D model: shorter than
            // it is, and the model's one says how long. What a view shows of
            // it at two angles is no measure of anything
            auto nominal = sourceProperty<App::PropertyQuantity>(Source.getValue(), "Nominal");
            if (nominal && nominal->getValue() > 0.0) {
                result = nominal->getValue();
            }
        }
    }

    return signedValue(result);
}

//! the value of the points measured last (m_linearPoints, m_arcPoints,
//! m_anglePoints), in the view's units, before signedValue()
double DrawViewDimension::alongEdgeLength() const
{
    const std::vector<std::string>& subs = References2D.getSubValues();
    if (subs.size() != 1 || DrawUtil::getGeomTypeFromName(subs.front()) != "Edge") {
        return -1.0;
    }
    DrawViewPart* dvp = getViewPart();
    if (!dvp) {
        return -1.0;
    }
    BaseGeomPtr geom = dvp->getGeomByIndex(DrawUtil::getIndexFromName(subs.front()));
    if (!geom) {
        return -1.0;
    }
    try {
        BRepAdaptor_Curve curve(geom->getOCCEdge());
        return GCPnts_AbscissaPoint::Length(curve);
    }
    catch (Standard_Failure&) {
        return -1.0;
    }
}

bool DrawViewDimension::measuresAlongArc() const
{
    if (!MeasureAlongEdge.getValue() || !Type.isValue("Distance")) {
        return false;
    }
    const std::vector<std::string>& subs = References2D.getSubValues();
    DrawViewPart* dvp = getViewPart();
    if (subs.size() != 1 || DrawUtil::getGeomTypeFromName(subs.front()) != "Edge" || !dvp) {
        return false;
    }
    BaseGeomPtr geom = dvp->getGeomByIndex(DrawUtil::getIndexFromName(subs.front()));
    if (!geom || geom->getOCCEdge().IsNull()) {
        return false;
    }
    // a curve's type, not GeometryUtils::isLine: that one reads a B-spline
    // and throws on a circle
    try {
        return BRepAdaptor_Curve(geom->getOCCEdge()).GetType() != GeomAbs_Line;
    }
    catch (Standard_Failure&) {
        return false;
    }
}

double DrawViewDimension::projectedValue()
{
    double result = 0.0;
    if (Type.isValue("Distance") && MeasureAlongEdge.getValue()) {
        // the edge's length along it -- an arc's, swept past 180 deg too --
        // not the chord between its ends (502)
        const double along = alongEdgeLength();
        if (along >= 0.0) {
            return along / getViewPart()->getScale();
        }
    }
    if (Type.isValue("Distance") || Type.isValue("DistanceX") || Type.isValue("DistanceY")) {
        pointPair pts = m_linearPoints;
        auto dbv = dynamic_cast<DrawBrokenView*>(getViewPart());
        if (dbv) {
            // raw pts from view are inverted Y, so we need to un-invert them
            // before mapping.  raw pts are scaled, so we need to unscale them
            // for mapPoint2dFromView, then rescale them for the distance
            // calculation below.
            double scale = getViewPart()->getScale();
            pts.invertY();
            pts.scale(1.0 / scale);
            pts.first(dbv->mapPoint2dFromView(pts.first()));
            pts.second(dbv->mapPoint2dFromView(pts.second()));
            pts.invertY();
            pts.scale(scale);
        }
        Base::Vector3d dimVec = pts.first() - pts.second();
        if (Type.isValue("Distance")) {
            result = dimVec.Length() / getViewPart()->getScale();
        }
        else if (Type.isValue("DistanceX")) {
            result = fabs(dimVec.x) / getViewPart()->getScale();
        }
        else {
            result = fabs(dimVec.y) / getViewPart()->getScale();
        }
    }
    else if (Type.isValue("Radius")) {
        arcPoints pts = m_arcPoints;
        result =
            pts.radius / getViewPart()->getScale();//Projected BaseGeom is scaled for drawing
    }
    else if (Type.isValue("Diameter")) {
        arcPoints pts = m_arcPoints;
        result = (pts.radius * 2.0)
            / getViewPart()->getScale();//Projected BaseGeom is scaled for drawing
    }
    else if (Type.isValue("Angle") || Type.isValue("Angle3Pt")) {//same as case "Angle"?
        anglePoints pts = m_anglePoints;
        Base::Vector3d vertex = pts.vertex();
        Base::Vector3d leg0 = pts.first() - vertex;
        Base::Vector3d leg1 = pts.second() - vertex;
        double legAngle = leg0.GetAngle(leg1) * 180.0 / M_PI;
        result = legAngle;
    }
    else if (Type.isValue("Area")) {
        // getAreaParameters() has taken the view's scale off
        result = UseActualArea.getValue() ? m_areaPoint.actualArea : m_areaPoint.area;
    }
    return result;
}

double DrawViewDimension::signedValue(double value) const
{
    double result = fabs(value);
    if (Inverted.getValue()) {
        if (Type.isValue("Angle") || Type.isValue("Angle3Pt")) {
            result = 360 - result;
        }
        else {
            result = -result;
        }
    }
    return result;
}

std::string DrawViewDimension::formattedValueOf(double value, int partial)
{
    return m_formatter->getFormattedDimensionValue(partial, value);
}

std::string DrawViewDimension::getDrawnText(const std::string& formatSpec)
{
    return drawnTextOf(getDimValue(), formatSpec);
}

std::string DrawViewDimension::drawnTextOf(double value, const std::string& formatSpec)
{
    // prefix, value [unit], suffix; a multi-value schema is not formatted
    const int partial = isMultiValueSchema() ? 0 : 1;
    return m_formatter->getFormattedDimensionValue(
        partial, value, formatSpec.empty() ? FormatSpec.getStrValue() : formatSpec);
}

//! The element reference `iRef` is on: the view's element `index`, or while
//! lastGoodDrawing() measures, the saved geometry of the reference
TechDraw::BaseGeomPtr DrawViewDimension::refEdge(size_t iRef, int index) const
{
    if (m_drawFrom.empty()) {
        return getViewPart()->getGeomByIndex(index);
    }
    if (iRef >= m_drawFrom.size() || m_drawFrom.at(iRef).isNull()
        || m_drawFrom.at(iRef).getShape().ShapeType() != TopAbs_EDGE) {
        return {};
    }
    return BaseGeom::baseFactory(TopoDS::Edge(m_drawFrom.at(iRef).getShape()));
}

TechDraw::VertexPtr DrawViewDimension::refVertex(size_t iRef, int index) const
{
    if (m_drawFrom.empty()) {
        return getViewPart()->getProjVertexByIndex(index);
    }
    if (iRef >= m_drawFrom.size() || m_drawFrom.at(iRef).isNull()
        || m_drawFrom.at(iRef).getShape().ShapeType() != TopAbs_VERTEX) {
        return {};
    }
    const gp_Pnt point = BRep_Tool::Pnt(TopoDS::Vertex(m_drawFrom.at(iRef).getShape()));
    return std::make_shared<TechDraw::Vertex>(DrawUtil::toVector3d(point));
}

void DrawViewDimension::handleChangedPropertyName(Base::XMLReader& reader, const char* TypeName,
                                                  const char* PropName)
{
    if (strcmp(PropName, "KeptByNumber") == 0
        && MissingReferences.getClassTypeId() == Base::Type::fromName(TypeName)) {
        MissingReferences.Restore(reader);
        return;
    }
    DrawView::handleChangedPropertyName(reader, TypeName, PropName);
}

std::map<int, DrawViewDimension::EditGuess> DrawViewDimension::guessesForEdit() const
{
    std::map<int, EditGuess> guesses;
    if (!References3D.getValues().empty()) {
        return guesses;
    }
    // the element carrying its saved name now, its geometry not found: the
    // name's guess (whyNameMoved())
    for (const auto& match : findByName()) {
        guesses[match.index] = {match.now, true};
    }
    // missing: the element at its number, where there is one
    const ReferenceVector references = getReferences2d();
    const std::vector<std::string> marked = MissingReferences.getValues();
    for (size_t i = 0; i < references.size(); i++) {
        const std::string subName = references.at(i).getSubName();
        if (guesses.count(int(i))
            || std::find(marked.begin(), marked.end(), subName) == marked.end()) {
            continue;
        }
        ReferenceEntry at(references.at(i).getObject(), subName);
        if (at.isValid()) {
            guesses[int(i)] = {subName, false};
        }
    }
    return guesses;
}

void DrawViewDimension::setEditGuess(const std::map<int, std::string>& guess)
{
    m_editGuess = guess;
}

bool DrawViewDimension::guessedDrawing(LastDrawing& drawing)
{
    DrawViewPart* view = getViewPart();
    if (m_editGuess.empty() || !view || !view->hasGeometry() || !References3D.getValues().empty()
        || MeasureType.isValue("True") || !has2DReferences()) {
        return false;
    }
    ReferenceVector references = getEffectiveReferences();
    for (const auto& guess : m_editGuess) {
        if (guess.first < 0 || guess.first >= int(references.size())) {
            return false;
        }
        references.at(guess.first).setSubName(guess.second);
    }
    return measureInto(references, {}, drawing);
}

bool DrawViewDimension::lastGoodDrawing(LastDrawing& drawing)
{
    DrawViewPart* view = getViewPart();
    if (!view || !view->hasGeometry() || !References3D.getValues().empty()
        || MeasureType.isValue("True") || !has2DReferences()) {
        return false;
    }
    const ReferenceVector references = getEffectiveReferences();
    const std::vector<Part::TopoShape> saved = savedGeometryHere();
    if (saved.size() != references.size()) {
        return false;
    }
    // SavedGeometry is as ReferenceEntry::asCanonicalTopoShape() makes it:
    // the view's element with its scale and rotation taken off. Put back,
    // it is the element as the view would draw it now.
    const double scale = view->getScale();
    const double rotation = view->Rotation.getValue();
    std::vector<Part::TopoShape> drawFrom;
    for (const auto& entry : saved) {
        if (entry.isNull()) {
            return false;
        }
        TopoDS_Shape shape = entry.getShape();
        if (rotation != 0.0) {
            gp_Ax2 OXYZ;
            shape = ShapeUtils::invertGeometry(shape);
            shape = ShapeUtils::rotateShape(shape, OXYZ, rotation);
            shape = ShapeUtils::invertGeometry(shape);
        }
        drawFrom.emplace_back(ShapeUtils::scaleShape(shape, scale));
    }
    return measureInto(references, std::move(drawFrom), drawing);
}

bool DrawViewDimension::measureInto(const ReferenceVector& references,
                                    std::vector<Part::TopoShape>&& drawFrom, LastDrawing& drawing)
{
    // measured as execute() does, into the caches, which are put back: they
    // stay what the references give
    const pointPair linear = m_linearPoints;
    const arcPoints arc = m_arcPoints;
    const anglePoints angle = m_anglePoints;
    const areaPoint area = m_areaPoint;
    const bool hadGeometry = m_hasGeometry;
    const bool wasMeasuring = m_measuring;
    m_measuring = true;
    m_drawFrom = std::move(drawFrom);
    bool made = false;
    try {
        measure(references);
        drawing.linear = m_linearPoints;
        drawing.arc = m_arcPoints;
        drawing.angle = m_anglePoints;
        drawing.area = m_areaPoint;
        drawing.value = signedValue(projectedValue());
        made = true;
    }
    catch (const Base::Exception&) {
    }
    catch (const Standard_Failure&) {
    }
    catch (const std::exception&) {
    }
    m_drawFrom.clear();
    m_measuring = wasMeasuring;
    m_linearPoints = linear;
    m_arcPoints = arc;
    m_anglePoints = angle;
    m_areaPoint = area;
    m_hasGeometry = hadGeometry;
    return made;
}

pointPair DrawViewDimension::getPointsOneEdge(ReferenceVector references)
{
    //    Base::Console().Message("DVD::getPointsOneEdge()\n");
    App::DocumentObject* refObject = references.front().getObject();
    int iSubelement = DrawUtil::getIndexFromName(references.front().getSubName());
    if (refObject->isDerivedFrom(TechDraw::DrawViewPart::getClassTypeId())
        && !references.at(0).getSubName().empty()) {
        //TODO: Notify if not straight line Edge?
        //this is a 2d object (a DVP + subelements)
        TechDraw::BaseGeomPtr geom = refEdge(0, iSubelement);
        if (!geom) {
            THROWM(Base::RuntimeError, notInView(references.at(0)))
        }
        if (MeasureAlongEdge.getValue() && Type.isValue("Distance")
            && geom->getGeomType() != TechDraw::GeomType::GENERIC) {
            // the length along a curve, drawn between its ends (502, 972)
            return {geom->getStartPoint(), geom->getEndPoint()};
        }
        if (geom->getGeomType() != TechDraw::GeomType::GENERIC) {
            THROWM(Base::RuntimeError,
                   QCoreApplication::translate("TechDraw", "%1 is a %2, not a straight line")
                       .arg(QString::fromStdString(references.at(0).getSubName()),
                            QString::fromStdString(geom->geomTypeName()))
                       .toStdString())
        }
        TechDraw::GenericPtr generic = std::static_pointer_cast<TechDraw::Generic>(geom);
        return {generic->points[0], generic->points[1]};
    }

    //this is a 3d object
    //get the endpoints of the edge in the DVP's coordinates
    Base::Vector3d edgeEnd0, edgeEnd1;
    TopoDS_Shape geometry = references.front().getGeometry(getViewPart());
    if (geometry.IsNull() || geometry.ShapeType() != TopAbs_EDGE) {
        THROWM(Base::RuntimeError, not3d(references.front(), TopAbs_EDGE))
    }
    const TopoDS_Edge& edge = TopoDS::Edge(geometry);
    gp_Pnt gEnd0 = BRep_Tool::Pnt(TopExp::FirstVertex(edge));
    gp_Pnt gEnd1 = BRep_Tool::Pnt(TopExp::LastVertex(edge));

    pointPair pts(DrawUtil::toVector3d(gEnd0), DrawUtil::toVector3d(gEnd1));
    pts.move(getViewPart()->getCurrentCentroid());
    pts.project(getViewPart());
    return pts;
}

pointPair DrawViewDimension::getPointsTwoEdges(ReferenceVector references)
{
    //    Base::Console().Message("DVD::getPointsTwoEdges() - %s\n", getNameInDocument());
    App::DocumentObject* refObject = references.front().getObject();
    int iSubelement0 = DrawUtil::getIndexFromName(references.at(0).getSubName());
    int iSubelement1 = DrawUtil::getIndexFromName(references.at(1).getSubName());
    if (refObject->isDerivedFrom(TechDraw::DrawViewPart::getClassTypeId())
        && !references.at(0).getSubName().empty()) {
        //this is a 2d object (a DVP + subelements)
        TechDraw::BaseGeomPtr geom0 = refEdge(0, iSubelement0);
        TechDraw::BaseGeomPtr geom1 = refEdge(1, iSubelement1);
        if (!geom0 || !geom1) {
            THROWM(Base::RuntimeError, notInView(references.at(geom0 ? 1 : 0)))
        }
        return closestPoints(geom0->getOCCEdge(), geom1->getOCCEdge());
    }

    //this is a 3d object
    TopoDS_Shape geometry0 = references.at(0).getGeometry(getViewPart());
    TopoDS_Shape geometry1 = references.at(1).getGeometry(getViewPart());
    if (geometry0.IsNull() || geometry0.ShapeType() != TopAbs_EDGE) {
        THROWM(Base::RuntimeError, not3d(references.at(0), TopAbs_EDGE))
    }
    if (geometry1.IsNull() || geometry1.ShapeType() != TopAbs_EDGE) {
        THROWM(Base::RuntimeError, not3d(references.at(1), TopAbs_EDGE))
    }

    pointPair pts = closestPoints(geometry0, geometry1);
    pts.move(getViewPart()->getCurrentCentroid());
    pts.project(getViewPart());
    return pts;
}

pointPair DrawViewDimension::getPointsTwoVerts(ReferenceVector references)
{
    //    Base::Console().Message("DVD::getPointsTwoVerts() - %s\n", getNameInDocument());
    App::DocumentObject* refObject = references.front().getObject();
    int iSubelement0 = DrawUtil::getIndexFromName(references.at(0).getSubName());
    int iSubelement1 = DrawUtil::getIndexFromName(references.at(1).getSubName());
    if (refObject->isDerivedFrom(TechDraw::DrawViewPart::getClassTypeId())
        && !references.at(0).getSubName().empty()) {
        //this is a 2d object (a DVP + subelements)
        TechDraw::VertexPtr v0 = refVertex(0, iSubelement0);
        TechDraw::VertexPtr v1 = refVertex(1, iSubelement1);
        if (!v0 || !v1) {
            THROWM(Base::RuntimeError, notInView(references.at(v0 ? 1 : 0)))
        }

        return {v0->point(), v1->point()};
    }

    //this is a 3d object
    TopoDS_Shape geometry0 = references.at(0).getGeometry(getViewPart());
    TopoDS_Shape geometry1 = references.at(1).getGeometry(getViewPart());
    if (geometry0.IsNull() || geometry0.ShapeType() != TopAbs_VERTEX) {
        THROWM(Base::RuntimeError, not3d(references.at(0), TopAbs_VERTEX))
    }
    if (geometry1.IsNull() || geometry1.ShapeType() != TopAbs_VERTEX) {
        THROWM(Base::RuntimeError, not3d(references.at(1), TopAbs_VERTEX))
    }
    const TopoDS_Vertex& vertex0 = TopoDS::Vertex(geometry0);
    const TopoDS_Vertex& vertex1 = TopoDS::Vertex(geometry1);
    gp_Pnt gPoint0 = BRep_Tool::Pnt(vertex0);
    gp_Pnt gPoint1 = BRep_Tool::Pnt(vertex1);

    pointPair pts(DrawUtil::toVector3d(gPoint0), DrawUtil::toVector3d(gPoint1));
    pts.move(getViewPart()->getCurrentCentroid());
    pts.project(getViewPart());
    return pts;
}

pointPair DrawViewDimension::getPointsEdgeVert(ReferenceVector references)
{
    //    Base::Console().Message("DVD::getPointsEdgeVert() - %s\n", getNameInDocument());
    App::DocumentObject* refObject = references.front().getObject();
    int iSubelement0 = DrawUtil::getIndexFromName(references.at(0).getSubName());
    int iSubelement1 = DrawUtil::getIndexFromName(references.at(1).getSubName());
    if (refObject->isDerivedFrom(TechDraw::DrawViewPart::getClassTypeId())
        && !references.at(0).getSubName().empty()) {
        //this is a 2d object (a DVP + subelements)
        TechDraw::BaseGeomPtr edge;
        TechDraw::VertexPtr vertex;
        if (DrawUtil::getGeomTypeFromName(references.at(0).getSubName()) == "Edge") {
            edge = refEdge(0, iSubelement0);
            vertex = refVertex(1, iSubelement1);
        }
        else {
            edge = refEdge(1, iSubelement1);
            vertex = refVertex(0, iSubelement0);
        }
        if (!vertex || !edge) {
            const bool edgeFirst =
                DrawUtil::getGeomTypeFromName(references.at(0).getSubName()) == "Edge";
            // the missing one: the edge if it is, else the vertex
            const size_t missing = edge ? (edgeFirst ? 1 : 0) : (edgeFirst ? 0 : 1);
            THROWM(Base::RuntimeError, notInView(references.at(missing)))
        }

        //get curve from edge
        double start, end; // curve parameters
        const Handle(Geom_Surface) hplane = new Geom_Plane(gp_Ax3());
        auto const occCurve = BRep_Tool::CurveOnPlane(edge->getOCCEdge()
                                                      , hplane
                                                      , TopLoc_Location()
                                                      , start
                                                      , end);
        auto const occPoint = gp_Pnt2d(vertex->x(), vertex->y());
        //project point on curve
        auto projector = Geom2dAPI_ProjectPointOnCurve(occPoint, occCurve);
        if (projector.NbPoints() > 0) {
                auto p1 = Base::Vector3d(vertex->x(), vertex->y(), 0.0);
                auto p2 = Base::Vector3d(projector.NearestPoint().X()
                                         , projector.NearestPoint().Y()
                                         , 0.0);
                pointPair result = pointPair(p1, p2);
                result.setExtensionLine(closestPoints(edge->getOCCEdge(), vertex->getOCCVertex()));
                return result;
        }
        else {
                // unable to project
                return closestPoints(edge->getOCCEdge(), vertex->getOCCVertex());
        }
    }

    //this is a 3d object: a vertex and an edge, in either order (register 604:
    //this took two vertexes, so a model vertex and edge measured nothing)
    TopoDS_Shape geometry0 = references.at(0).getGeometry(getViewPart());
    TopoDS_Shape geometry1 = references.at(1).getGeometry(getViewPart());
    if (geometry0.IsNull()
        || (geometry0.ShapeType() != TopAbs_VERTEX && geometry0.ShapeType() != TopAbs_EDGE)) {
        THROWM(Base::RuntimeError, not3d(references.at(0), TopAbs_VERTEX))
    }
    const TopAbs_ShapeEnum other =
        geometry0.ShapeType() == TopAbs_VERTEX ? TopAbs_EDGE : TopAbs_VERTEX;
    if (geometry1.IsNull() || geometry1.ShapeType() != other) {
        THROWM(Base::RuntimeError, not3d(references.at(1), other))
    }

    pointPair pts = closestPoints(geometry0, geometry1);
    pts.move(getViewPart()->getCurrentCentroid());
    pts.project(getViewPart());
    return pts;
}

arcPoints DrawViewDimension::getArcParameters(ReferenceVector references)
{
    //    Base::Console().Message("DVD::getArcParameters()\n");
    App::DocumentObject* refObject = references.front().getObject();
    int iSubelement = DrawUtil::getIndexFromName(references.front().getSubName());
    if (refObject->isDerivedFrom(TechDraw::DrawViewPart::getClassTypeId())
        && !references.at(0).getSubName().empty()) {
        //this is a 2d object (a DVP + subelements)
        TechDraw::BaseGeomPtr geom = refEdge(0, iSubelement);
        if (!geom) {
            THROWM(Base::RuntimeError, notInView(references.front()))
        }
        return arcPointsFromBaseGeom(refEdge(0, iSubelement));
    }

    //this is a 3d reference
    TopoDS_Shape geometry = references.front().getGeometry(getViewPart());
    if (geometry.IsNull() || geometry.ShapeType() != TopAbs_EDGE) {
        THROWM(Base::RuntimeError, not3d(references.front(), TopAbs_EDGE))
    }
    const TopoDS_Edge& edge = TopoDS::Edge(geometry);
    arcPoints pts = arcPointsFromEdge(edge);
    pts.move(getViewPart()->getCurrentCentroid());
    pts.project(getViewPart());
    return pts;
}

arcPoints DrawViewDimension::arcPointsFromBaseGeom(TechDraw::BaseGeomPtr base)
{
    TechDraw::CirclePtr circle;
    arcPoints pts;
    pts.center = Base::Vector3d(0.0, 0.0, 0.0);
    pts.radius = 0.0;
    if ((base && base->getGeomType() == TechDraw::GeomType::CIRCLE)
        || (base && base->getGeomType() == TechDraw::GeomType::ARCOFCIRCLE)) {
        circle = std::static_pointer_cast<TechDraw::Circle>(base);
        pts.center = Base::Vector3d(circle->center.x, circle->center.y, 0.0);
        pts.radius = circle->radius;
        if (base->getGeomType() == TechDraw::GeomType::ARCOFCIRCLE) {
            TechDraw::AOCPtr aoc = std::static_pointer_cast<TechDraw::AOC>(circle);
            pts.isArc = true;
            pts.onCurve.first(Base::Vector3d(aoc->midPnt.x, aoc->midPnt.y, 0.0));
            pts.midArc = Base::Vector3d(aoc->midPnt.x, aoc->midPnt.y, 0.0);
            pts.arcEnds.first(Base::Vector3d(aoc->startPnt.x, aoc->startPnt.y, 0.0));
            pts.arcEnds.second(Base::Vector3d(aoc->endPnt.x, aoc->endPnt.y, 0.0));
            pts.arcCW = aoc->cw;
        }
        else {
            pts.isArc = false;
            pts.onCurve.first(pts.center
                              + Base::Vector3d(1, 0, 0) * circle->radius);//arbitrary point on edge
            pts.onCurve.second(
                pts.center + Base::Vector3d(-1, 0, 0) * circle->radius);//arbitrary point on edge
        }
    }
    else if ((base && base->getGeomType() == TechDraw::GeomType::ELLIPSE)
             || (base && base->getGeomType() == TechDraw::GeomType::ARCOFELLIPSE)) {
        TechDraw::EllipsePtr ellipse = std::static_pointer_cast<TechDraw::Ellipse>(base);
        if (ellipse->closed()) {
            double r1 = ellipse->minor;
            double r2 = ellipse->major;
            double rAvg = (r1 + r2) / 2.0;
            pts.center = Base::Vector3d(ellipse->center.x, ellipse->center.y, 0.0);
            pts.radius = rAvg;
            pts.isArc = false;
            pts.onCurve.first(pts.center + Base::Vector3d(1, 0, 0) * rAvg);//arbitrary point on edge
            pts.onCurve.second(pts.center
                               + Base::Vector3d(-1, 0, 0) * rAvg);//arbitrary point on edge
        }
        else {
            TechDraw::AOEPtr aoe = std::static_pointer_cast<TechDraw::AOE>(base);
            double r1 = aoe->minor;
            double r2 = aoe->major;
            double rAvg = (r1 + r2) / 2.0;
            pts.isArc = true;
            pts.center = Base::Vector3d(aoe->center.x, aoe->center.y, 0.0);
            pts.radius = rAvg;
            pts.arcEnds.first(Base::Vector3d(aoe->startPnt.x, aoe->startPnt.y, 0.0));
            pts.arcEnds.second(Base::Vector3d(aoe->endPnt.x, aoe->endPnt.y, 0.0));
            pts.midArc = Base::Vector3d(aoe->midPnt.x, aoe->midPnt.y, 0.0);
            pts.arcCW = aoe->cw;
            pts.onCurve.first(Base::Vector3d(aoe->midPnt.x, aoe->midPnt.y, 0.0));//for radius
            //            pts.onCurve.first(pts.center + Base::Vector3d(1, 0,0) * rAvg);   //for diameter
            pts.onCurve.second(pts.center
                               + Base::Vector3d(-1, 0, 0) * rAvg);//arbitrary point on edge
        }
    }
    else if (base && base->getGeomType() == TechDraw::GeomType::BSPLINE) {
        TechDraw::BSplinePtr spline = std::static_pointer_cast<TechDraw::BSpline>(base);
        if (spline->isCircle()) {
            bool arc;
            double rad;
            Base::Vector3d center;
            //bool circ =
            GeometryUtils::getCircleParms(spline->getOCCEdge(), rad, center, arc);
            pts.center = Base::Vector3d(center.x, center.y, 0.0);
            pts.radius = rad;
            pts.arcEnds.first(Base::Vector3d(spline->startPnt.x, spline->startPnt.y, 0.0));
            pts.arcEnds.second(Base::Vector3d(spline->endPnt.x, spline->endPnt.y, 0.0));
            pts.midArc = Base::Vector3d(spline->midPnt.x, spline->midPnt.y, 0.0);
            pts.isArc = arc;
            pts.arcCW = spline->cw;
            if (arc) {
                pts.onCurve.first(Base::Vector3d(spline->midPnt.x, spline->midPnt.y, 0.0));
            }
            else {
                pts.onCurve.first(pts.center
                                  + Base::Vector3d(1, 0, 0) * rad);//arbitrary point on edge
                pts.onCurve.second(pts.center
                                   + Base::Vector3d(-1, 0, 0) * rad);//arbitrary point on edge
            }
        }
        else {
            //fubar - can't have non-circular spline as target of Diameter dimension, but this is already
            //checked, so something has gone badly wrong.
            Base::Console().Error("%s: can not make a Circle from this BSpline edge\n",
                                  getNameInDocument());
            THROWM(Base::RuntimeError, "Bad BSpline geometry for arc dimension")
        }
    }
    else {
        std::stringstream ssMessage;
        ssMessage << getNameInDocument() << " 2d reference is a " << base->geomTypeName();
        THROWM(Base::RuntimeError, ssMessage.str())
    }
    return pts;
}

arcPoints DrawViewDimension::arcPointsFromEdge(TopoDS_Edge occEdge)
{
    arcPoints pts;
    pts.isArc = !BRep_Tool::IsClosed(occEdge);
    pts.arcCW = false;
    BRepAdaptor_Curve adapt(occEdge);
    double pFirst = adapt.FirstParameter();
    double pLast = adapt.LastParameter();
    double pMid = (pFirst + pLast) / 2.0;
    BRepLProp_CLProps props(adapt, pFirst, 0, Precision::Confusion());
    pts.arcEnds.first(DrawUtil::toVector3d(props.Value()));
    props.SetParameter(pLast);
    pts.arcEnds.second(DrawUtil::toVector3d(props.Value()));
    props.SetParameter(pMid);
    pts.onCurve.first(DrawUtil::toVector3d(props.Value()));
    pts.onCurve.second(DrawUtil::toVector3d(props.Value()));
    pts.midArc = DrawUtil::toVector3d(props.Value());

    if (adapt.GetType() == GeomAbs_Circle) {
        gp_Circ circle = adapt.Circle();
        pts.center = DrawUtil::toVector3d(circle.Location());
        pts.radius = circle.Radius();
        if (pts.isArc) {
            //part of circle
            gp_Ax1 axis = circle.Axis();
            gp_Vec startVec = DrawUtil::togp_Vec(pts.arcEnds.first() - pts.center);
            gp_Vec endVec = DrawUtil::togp_Vec(pts.arcEnds.second() - pts.center);
            double angle = startVec.AngleWithRef(endVec, axis.Direction().XYZ());
            pts.arcCW = (angle < 0.0);
        }
        else {
            //full circle
            pts.onCurve.first(pts.center
                              + Base::Vector3d(1, 0, 0) * pts.radius);//arbitrary point on edge
            pts.onCurve.second(pts.center
                               + Base::Vector3d(-1, 0, 0) * pts.radius);//arbitrary point on edge
        }
    }
    else if (adapt.GetType() == GeomAbs_Ellipse) {
        gp_Elips ellipse = adapt.Ellipse();
        pts.center = DrawUtil::toVector3d(ellipse.Location());
        pts.radius = (ellipse.MajorRadius() + ellipse.MinorRadius()) / 2.0;
        if (pts.isArc) {
            //part of ellipse
            gp_Ax1 axis = ellipse.Axis();
            gp_Vec startVec = DrawUtil::togp_Vec(pts.arcEnds.first() - pts.center);
            gp_Vec endVec = DrawUtil::togp_Vec(pts.arcEnds.second() - pts.center);
            double angle = startVec.AngleWithRef(endVec, axis.Direction().XYZ());
            pts.arcCW = (angle < 0.0);
        }
        else {
            //full ellipse
            pts.onCurve.first(pts.center
                              + Base::Vector3d(1, 0, 0) * pts.radius);//arbitrary point on edge
            pts.onCurve.second(pts.center
                               + Base::Vector3d(-1, 0, 0) * pts.radius);//arbitrary point on edge
        }
    }
    else if (adapt.GetType() == GeomAbs_BSplineCurve) {
        // the circle the spline is, from its curvature (register 604: this read
        // the spline's adaptor as a circle, and asCircle gives nothing for a
        // spline of fewer than 5 poles -- a model's spline circle measured 0)
        double radius = 0.0;
        Base::Vector3d center;
        bool isArc = false;
        if (GeometryUtils::getCircleParms(occEdge, radius, center, isArc)) {
            pts.isArc = isArc;
            pts.center = center;
            pts.radius = radius;
            if (pts.isArc) {
                //part of circle: its axis as the curve runs, start to middle
                gp_Vec startVec = DrawUtil::togp_Vec(pts.arcEnds.first() - pts.center);
                gp_Vec midVec = DrawUtil::togp_Vec(pts.midArc - pts.center);
                gp_Vec endVec = DrawUtil::togp_Vec(pts.arcEnds.second() - pts.center);
                gp_Vec axis = startVec.Crossed(midVec);
                double angle = axis.Magnitude() > Precision::Confusion()
                    ? startVec.AngleWithRef(endVec, axis)
                    : 0.0;
                pts.arcCW = (angle < 0.0);
            }
            else {
                //full circle
                pts.onCurve.first(pts.center
                                  + Base::Vector3d(1, 0, 0) * pts.radius);//arbitrary point on edge
                pts.onCurve.second(
                    pts.center + Base::Vector3d(-1, 0, 0) * pts.radius);//arbitrary point on edge
            }
        }
        else {
            THROWM(Base::RuntimeError, "failed to make circle from bspline")
        }
    }
    else {
        THROWM(Base::RuntimeError, "can not get arc points from this edge")
    }

    return pts;
}

anglePoints DrawViewDimension::getAnglePointsTwoEdges(ReferenceVector references)
{
    //Base::Console().Message("DVD::getAnglePointsTwoEdges() - %s\n", getNameInDocument());
    App::DocumentObject* refObject = references.front().getObject();
    int iSubelement0 = DrawUtil::getIndexFromName(references.at(0).getSubName());
    int iSubelement1 = DrawUtil::getIndexFromName(references.at(1).getSubName());
    if (refObject->isDerivedFrom(TechDraw::DrawViewPart::getClassTypeId())
        && !references.at(0).getSubName().empty()) {
        //this is a 2d object (a DVP + subelements)
        TechDraw::BaseGeomPtr geom0 = refEdge(0, iSubelement0);
        TechDraw::BaseGeomPtr geom1 = refEdge(1, iSubelement1);
        if (!geom0 || !geom1) {
            THROWM(Base::RuntimeError, notInView(references.at(geom0 ? 1 : 0)))
        }
        for (size_t i = 0; i < 2; ++i) {
            const TechDraw::BaseGeomPtr& geom = i == 0 ? geom0 : geom1;
            if (geom->getGeomType() != TechDraw::GeomType::GENERIC) {
                THROWM(Base::RuntimeError,
                       QCoreApplication::translate("TechDraw", "%1 is a %2, not a straight line")
                           .arg(QString::fromStdString(references.at(i).getSubName()),
                                QString::fromStdString(geom->geomTypeName()))
                           .toStdString())
            }
        }
        TechDraw::GenericPtr generic0 = std::static_pointer_cast<TechDraw::Generic>(geom0);
        TechDraw::GenericPtr generic1 = std::static_pointer_cast<TechDraw::Generic>(geom1);
        // Parallel legs have no apex: said in words, with the edges, before
        // apparentInter() says "Invalid selection - Det = 0" (entry 178, a
        // dimension whose references were repointed onto parallel edges)
        {
            const Base::Vector3d dir0 = generic0->asVector();
            const Base::Vector3d dir1 = generic1->asVector();
            const double cross = dir0.x * dir1.y - dir0.y * dir1.x;
            if (std::fabs(cross) < 1e-10 * std::max(1.0, dir0.Length() * dir1.Length())) {
                THROWM(Base::ValueError,
                       QCoreApplication::translate(
                           "TechDraw",
                           "the edges %1 and %2 are parallel, so there is no angle between them")
                           .arg(QString::fromStdString(references.at(0).getSubName()),
                                QString::fromStdString(references.at(1).getSubName()))
                           .toStdString())
            }
        }
        Base::Vector3d apex = generic0->apparentInter(generic1);
        Base::Vector3d farPoint0, farPoint1;
        //pick the end of generic0 farthest from the apex
        if ((generic0->getStartPoint() - apex).Length()
            > (generic0->getEndPoint() - apex).Length()) {
            farPoint0 = generic0->getStartPoint();
        }
        else {
            farPoint0 = generic0->getEndPoint();
        }
        //pick the end of generic1 farthest from the apex
        if ((generic1->getStartPoint() - apex).Length()
            > (generic1->getEndPoint() - apex).Length()) {
            farPoint1 = generic1->getStartPoint();
        }
        else {
            farPoint1 = generic1->getEndPoint();
        }
        Base::Vector3d leg0Dir = (generic0->getStartPoint() - generic0->getEndPoint()).Normalize();
        Base::Vector3d leg1Dir = (generic1->getStartPoint() - generic1->getEndPoint()).Normalize();
        if (DrawUtil::fpCompare(fabs(leg0Dir.Dot(leg1Dir)), 1.0)) {
            //legs of the angle are parallel.
            THROWM(Base::RuntimeError, "Can not make angle from parallel edges")
        }
        Base::Vector3d extenPoint0 = farPoint0;//extension line points
        Base::Vector3d extenPoint1 = farPoint1;
        if (DrawUtil::fpCompare(fabs(leg0Dir.Dot(leg1Dir)), 0.0)) {
            //legs of angle are perpendicular farPoints will do
        }
        else {
            //legs of the angle are skew
            //project farthest points onto opposite edge
            Base::Vector3d projFar0OnLeg1 = farPoint0.Perpendicular(apex, leg1Dir);
            Base::Vector3d projFar1OnLeg0 = farPoint1.Perpendicular(apex, leg0Dir);
            if (DrawUtil::isBetween(projFar0OnLeg1, generic1->getStartPoint(),
                                    generic1->getEndPoint())) {
                extenPoint1 = projFar0OnLeg1;
            }
            else if (DrawUtil::isBetween(projFar1OnLeg0, generic0->getStartPoint(),
                                         generic0->getEndPoint())) {
                extenPoint0 = projFar1OnLeg0;
            }
        }

        if (Supplement.getValue()) {
            // Between the first line and the second one's extension past the
            // apex, where its extension line starts
            Base::Vector3d beyond = apex - farPoint1;
            extenPoint1 = apex + beyond.Normalize() * 0.01;
        }

        anglePoints pts;
        pts.first(extenPoint0);
        pts.second(extenPoint1);
        pts.vertex(apex);
        return pts;
    }

    //this is a 3d object
    TopoDS_Shape geometry0 = references.at(0).getGeometry(getViewPart());
    TopoDS_Shape geometry1 = references.at(1).getGeometry(getViewPart());
    if (geometry0.IsNull() || geometry0.ShapeType() != TopAbs_EDGE) {
        THROWM(Base::RuntimeError, not3d(references.at(0), TopAbs_EDGE))
    }
    if (geometry1.IsNull() || geometry1.ShapeType() != TopAbs_EDGE) {
        THROWM(Base::RuntimeError, not3d(references.at(1), TopAbs_EDGE))
    }
    TopoDS_Edge edge0 = TopoDS::Edge(geometry0);
    BRepAdaptor_Curve adapt0(edge0);
    TopoDS_Edge edge1 = TopoDS::Edge(geometry1);
    BRepAdaptor_Curve adapt1(edge1);

    if (adapt0.GetType() != GeomAbs_Line || adapt1.GetType() != GeomAbs_Line) {
        THROWM(Base::RuntimeError, "Geometry for angle dimension must be lines.")
    }
    gp_Pnt gStart0 = BRep_Tool::Pnt(TopExp::FirstVertex(edge0));
    gp_Pnt gEnd0 = BRep_Tool::Pnt(TopExp::LastVertex(edge0));
    gp_Vec gDir0(gEnd0.XYZ() - gStart0.XYZ());
    gp_Pnt gStart1 = BRep_Tool::Pnt(TopExp::FirstVertex(edge1));
    gp_Pnt gEnd1 = BRep_Tool::Pnt(TopExp::LastVertex(edge1));
    gp_Vec gDir1(gEnd1.XYZ() - gStart1.XYZ());
    Base::Vector3d vApex;
    bool haveIntersection = DrawUtil::intersect2Lines3d(
        DrawUtil::toVector3d(gStart0), DrawUtil::toVector3d(gDir0), DrawUtil::toVector3d(gStart1),
        DrawUtil::toVector3d(gDir1), vApex);
    if (!haveIntersection) {
        THROWM(Base::RuntimeError, "Geometry for 3d angle dimension does not intersect")
    }
    gp_Pnt gApex = DrawUtil::togp_Pnt(vApex);

    gp_Pnt gFar0 = gEnd0;
    if (gStart0.Distance(gApex) > gEnd0.Distance(gApex)) {
        gFar0 = gStart0;
    }

    gp_Pnt gFar1 = gEnd1;
    if (gStart1.Distance(gApex) > gEnd1.Distance(gApex)) {
        gFar1 = gStart1;
    }
    anglePoints pts(DrawUtil::toVector3d(gApex), DrawUtil::toVector3d(gFar0),
                    DrawUtil::toVector3d(gFar1));
    pts.move(getViewPart()->getCurrentCentroid());
    pts.project(getViewPart());
    return pts;
}

//TODO: this makes assumptions about the order of references (p - v - p). is this checked somewhere?
namespace
{
//! \a target where it is on the face, else the point of a grid over the
//! face nearest it that is
gp_Pnt pointOnFaceNear(const TopoDS_Face& face, const gp_Pnt& target)
{
    BRepClass_FaceClassifier here(face, target, Precision::Confusion());
    if (here.State() == TopAbs_IN) {
        return target;
    }
    double u0 = 0.0, u1 = 0.0, v0 = 0.0, v1 = 0.0;
    BRepTools::UVBounds(face, u0, u1, v0, v1);
    Handle(Geom_Surface) surface = BRep_Tool::Surface(face);
    if (surface.IsNull()) {
        return target;
    }
    const int cells = 32;
    gp_Pnt best = target;
    double nearest = -1.0;
    for (int i = 1; i < cells; ++i) {
        for (int j = 1; j < cells; ++j) {
            const gp_Pnt2d uv(u0 + (u1 - u0) * i / cells, v0 + (v1 - v0) * j / cells);
            BRepClass_FaceClassifier classifier(face, uv, Precision::Confusion());
            if (classifier.State() != TopAbs_IN) {
                continue;
            }
            const gp_Pnt point = surface->Value(uv.X(), uv.Y());
            const double distance = point.Distance(target);
            if (nearest < 0.0 || distance < nearest) {
                nearest = distance;
                best = point;
            }
        }
    }
    return best;
}

//! the points of a grid over the face that are a margin inside it: on it, and
//! with the points that far from them up, down and to each side and diagonal
//! on it too, so clear of its edges and its holes' (register 591). The margin
//! is a twentieth of the face's smaller side.
std::vector<Base::Vector3d> pointsInsideFace(const TopoDS_Face& face)
{
    std::vector<Base::Vector3d> result;
    double u0 = 0.0, u1 = 0.0, v0 = 0.0, v1 = 0.0;
    BRepTools::UVBounds(face, u0, u1, v0, v1);
    Handle(Geom_Surface) surface = BRep_Tool::Surface(face);
    if (surface.IsNull()) {
        return result;
    }
    const double margin = 0.05 * std::min(u1 - u0, v1 - v0);
    auto on = [&face](double u, double v) {
        BRepClass_FaceClassifier classifier(face, gp_Pnt2d(u, v), Precision::Confusion());
        return classifier.State() == TopAbs_IN;
    };
    const int cells = 32;
    for (int i = 1; i < cells; ++i) {
        for (int j = 1; j < cells; ++j) {
            const double u = u0 + (u1 - u0) * i / cells;
            const double v = v0 + (v1 - v0) * j / cells;
            bool clear = on(u, v);
            for (int du = -1; clear && du <= 1; ++du) {
                for (int dv = -1; clear && dv <= 1; ++dv) {
                    if (du != 0 || dv != 0) {
                        clear = on(u + du * margin, v + dv * margin);
                    }
                }
            }
            if (clear) {
                result.push_back(DrawUtil::toVector3d(surface->Value(u, v)));
            }
        }
    }
    return result;
}

//! the net area of a face, its centre, and the area inside its outer wire
TechDraw::areaPoint areaOfFace(const TopoDS_Face& face)
{
    TechDraw::areaPoint pts;
    GProp_GProps props;
    BRepGProp::SurfaceProperties(face, props);
    pts.actualArea = std::fabs(props.Mass());
    pts.center = DrawUtil::toVector3d(props.CentreOfMass());
    pts.onFace = DrawUtil::toVector3d(pointOnFaceNear(face, props.CentreOfMass()));
    if (!pts.onFace.IsEqual(pts.center, Precision::Confusion())) {
        // the centre is not on the face: the leader's end is chosen among
        // these, on the label's side, as it is drawn
        pts.inside = pointsInsideFace(face);
    }
    pts.area = pts.actualArea;
    const TopoDS_Wire outer = ShapeAnalysis::OuterWire(face);
    if (!outer.IsNull()) {
        BRepBuilderAPI_MakeFace filled(outer, true);
        if (filled.IsDone()) {
            GProp_GProps filledProps;
            BRepGProp::SurfaceProperties(filled.Face(), filledProps);
            pts.area = std::fabs(filledProps.Mass());
        }
    }
    return pts;
}
}// namespace

//! upstream e33c983614, 1de4dc600d and 065315d7a4: the face with its holes,
//! as DrawViewPart::getFaceWithHoles() makes it, and with no holes for the
//! area inside its outline
areaPoint DrawViewDimension::getAreaParameters(ReferenceVector references)
{
    if (references.empty() || !references.front().getObject()) {
        THROWM(Base::RuntimeError,
               translated(QT_TRANSLATE_NOOP("TechDraw", "an area needs one face")))
    }
    const ReferenceEntry& reference = references.front();
    DrawViewPart* view = getViewPart();
    if (reference.is3d()) {
        // the model's own face, unscaled; its centre projected as a point is
        TopoDS_Shape geometry = reference.getGeometry(view);
        if (geometry.IsNull() || geometry.ShapeType() != TopAbs_FACE) {
            THROWM(Base::RuntimeError,
                   translated(QT_TRANSLATE_NOOP("TechDraw", "an area needs one face")))
        }
        areaPoint pts = areaOfFace(TopoDS::Face(geometry));
        pts.center = view->projectPoint(pts.center - view->getCurrentCentroid()) * view->getScale();
        pts.onFace = view->projectPoint(pts.onFace - view->getCurrentCentroid()) * view->getScale();
        for (auto& point : pts.inside) {
            point = view->projectPoint(point - view->getCurrentCentroid()) * view->getScale();
        }
        return pts;
    }

    TopoDS_Face face;
    if (m_drawFrom.empty()) {
        face = view->getFaceWithHoles(reference.getSubName());
    }
    else if (!m_drawFrom.front().isNull()
             && m_drawFrom.front().getShape().ShapeType() == TopAbs_FACE) {
        face = TopoDS::Face(m_drawFrom.front().getShape());
    }
    if (face.IsNull()) {
        THROWM(Base::RuntimeError, notInView(reference))
    }
    // the view's faces are drawn to its scale; the area is the model's
    areaPoint pts = areaOfFace(face);
    const double unscale = view->getScale() * view->getScale();
    pts.area /= unscale;
    pts.actualArea /= unscale;
    return pts;
}

anglePoints DrawViewDimension::getAnglePointsThreeVerts(ReferenceVector references)
{
    //    Base::Console().Message("DVD::getAnglePointsThreeVerts() - %s\n", getNameInDocument());
    if (references.size() < 3) {
        THROWM(Base::RuntimeError, "Not enough references to make angle dimension")
    }
    App::DocumentObject* refObject = references.front().getObject();
    int iSubelement0 = DrawUtil::getIndexFromName(references.at(0).getSubName());
    int iSubelement1 = DrawUtil::getIndexFromName(references.at(1).getSubName());
    int iSubelement2 = DrawUtil::getIndexFromName(references.at(2).getSubName());
    if (refObject->isDerivedFrom(TechDraw::DrawViewPart::getClassTypeId())
        && !references.at(0).getSubName().empty()) {
        //this is a 2d object (a DVP + subelements)
        TechDraw::VertexPtr vert0 = refVertex(0, iSubelement0);
        TechDraw::VertexPtr vert1 = refVertex(1, iSubelement1);
        TechDraw::VertexPtr vert2 = refVertex(2, iSubelement2);
        if (!vert0 || !vert1 || !vert2) {
            THROWM(Base::RuntimeError,
                   notInView(references.at(!vert0 ? 0 : (!vert1 ? 1 : 2))))
        }
        anglePoints pts(vert1->point(), vert0->point(), vert2->point());
        return pts;
    }

    //this is a 3d object
    TopoDS_Shape geometry0 = references.at(0).getGeometry(getViewPart());
    TopoDS_Shape geometry1 = references.at(1).getGeometry(getViewPart());
    TopoDS_Shape geometry2 = references.at(2).getGeometry(getViewPart());
    if (geometry0.IsNull() || geometry1.IsNull() || geometry2.IsNull()
        || geometry0.ShapeType() != TopAbs_VERTEX || geometry1.ShapeType() != TopAbs_VERTEX
        || geometry2.ShapeType() != TopAbs_VERTEX) {
        const TopoDS_Shape* shapes[] = {&geometry0, &geometry1, &geometry2};
        size_t bad = 0;
        while (bad < 2 && !shapes[bad]->IsNull()
               && shapes[bad]->ShapeType() == TopAbs_VERTEX) {
            ++bad;
        }
        THROWM(Base::RuntimeError, not3d(references.at(bad), TopAbs_VERTEX))
    }
    TopoDS_Vertex vertex0 = TopoDS::Vertex(geometry0);
    gp_Pnt point0 = BRep_Tool::Pnt(vertex0);
    TopoDS_Vertex vertex1 = TopoDS::Vertex(geometry1);
    gp_Pnt point1 = BRep_Tool::Pnt(vertex1);
    TopoDS_Vertex vertex2 = TopoDS::Vertex(geometry2);
    gp_Pnt point2 = BRep_Tool::Pnt(vertex2);
    anglePoints pts(DrawUtil::toVector3d(point1), DrawUtil::toVector3d(point0),
                    DrawUtil::toVector3d(point2));
    pts.move(getViewPart()->getCurrentCentroid());
    pts.project(getViewPart());
    return pts;
}

DrawViewPart* DrawViewDimension::getViewPart() const
{
    if (References2D.getValues().empty()) {
        return nullptr;
    }
    return dynamic_cast<TechDraw::DrawViewPart*>(References2D.getValues().at(0));
}

//return the references controlling this dimension. 3d references are used when available
//otherwise 2d references are returned. no checking is performed. Result is pairs of (object, subName)
ReferenceVector DrawViewDimension::getEffectiveReferences() const
{
//    Base::Console().Message("DVD::getEffectiveReferences()\n");
    const std::vector<App::DocumentObject*>& objects3d = References3D.getValues();
    const std::vector<std::string>& subElements3d = References3D.getSubValues();
    const std::vector<App::DocumentObject*>& objects = References2D.getValues();
    const std::vector<std::string>& subElements = References2D.getSubValues();
    ReferenceVector effectiveRefs;
    if (!objects3d.empty()) {
        //use 3d references by preference
        int refCount = objects3d.size();
        for (int i = 0; i < refCount; i++) {
            ReferenceEntry ref(objects3d.at(i), std::string(subElements3d.at(i)));
            effectiveRefs.push_back(ref);
        }
    }
    else {
        //use 2d references if necessary
        int refCount = objects.size();
        for (int i = 0; i < refCount; i++) {
            ReferenceEntry ref(objects.at(i), subElements.at(i));
            effectiveRefs.push_back(ref);
        }
    }
    return effectiveRefs;
}

//return the 2d references as a ReferenceVector
ReferenceVector DrawViewDimension::getReferences2d() const
{
    const std::vector<App::DocumentObject*>& objects = References2D.getValues();
    const std::vector<std::string>& subElements = References2D.getSubValues();
    ReferenceVector refs2d;
    int refCount = objects.size();
    for (int i = 0; i < refCount; i++) {
        ReferenceEntry ref(objects.at(i), subElements.at(i));
        refs2d.push_back(ref);
    }
    return refs2d;
}

//return the 3d references as a ReferenceVector
ReferenceVector DrawViewDimension::getReferences3d() const
{
    const std::vector<App::DocumentObject*>& objects3d = References3D.getValues();
    const std::vector<std::string>& subElements3d = References3D.getSubValues();
    ReferenceVector refs3d;
    int refCount = objects3d.size();
    for (int i = 0; i < refCount; i++) {
        ReferenceEntry ref(objects3d.at(i), subElements3d.at(i));
        refs3d.push_back(ref);
    }
    return refs3d;
}

void DrawViewDimension::replaceReferenceSubElement2d(int iRef, std::string& newSubelement)
{
//    Base::Console().Message("DVD::replaceReferenceSubElement2d(%d, %s)\n", iRef, newSubelement.c_str());
    ReferenceVector refs = getReferences2d();
    refs.at(iRef).setSubName(newSubelement);
    setReferences2d(refs);
}

//! Repoint the references `fixes` names, keeping what is saved of every other
//! one.  A change of the references saves each one's geometry and name as it
//! stands: a reference not found again yet -- the vertex of a dimension whose
//! edge was found by name -- would have the element its stale number names
//! now saved as what it means, and pass every later comparison
//! (docs/WorkerProcess.md sec 46).
void DrawViewDimension::repointReferences(const std::vector<std::pair<int, std::string>>& fixes,
                                          bool is3d)
{
    if (fixes.empty()) {
        return;
    }
    const std::vector<TopoShape> oldGeometry = SavedGeometry.getValues();
    const std::vector<std::string> oldCentres = savedCentres();
    const std::vector<std::string> oldNames = SavedNames.getValues();
    ReferenceVector refs = is3d ? getReferences3d() : getReferences2d();
    std::vector<bool> fixed(refs.size(), false);
    for (auto& fix : fixes) {
        refs.at(fix.first).setSubName(fix.second);
        fixed.at(fix.first) = true;
    }
    if (is3d) {
        setReferences3d(refs);
    }
    else {
        setReferences2d(refs);
    }

    // the saved geometry is of the effective references, one entry each
    // while none is a view alone
    const bool effective = is3d || References3D.getValues().empty();
    std::vector<TopoShape> geometry = SavedGeometry.getValues();
    if (effective && geometry.size() == refs.size() && oldGeometry.size() == refs.size()) {
        // the entries not repointed keep what they were, and the centre
        // they were taken under; the repointed ones were taken now
        std::vector<std::string> centres = savedCentres();
        for (size_t i = 0; i < refs.size(); i++) {
            if (!fixed.at(i)) {
                geometry.at(i) = oldGeometry.at(i);
                centres.at(i) = i < oldCentres.size() ? oldCentres.at(i) : std::string();
            }
        }
        SavedGeometry.setValues(geometry);
        setSavedCentres(centres);
    }
    std::vector<std::string> names = SavedNames.getValues();
    if (!is3d && names.size() == refs.size() && oldNames.size() == refs.size()) {
        for (size_t i = 0; i < refs.size(); i++) {
            if (!fixed.at(i)) {
                names.at(i) = oldNames.at(i);
            }
        }
        if (names != SavedNames.getValues()) {
            SavedNames.setValues(names);
        }
    }
}

void DrawViewDimension::replaceReferenceSubElement3d(int iRef, std::string& newSubelement)
{
    ReferenceVector refs = getReferences3d();
    refs.at(iRef).setSubName(newSubelement);
    setReferences3d(refs);
}

//what configuration of references do we have - Vertex-Vertex, Edge-Vertex, Edge, ...
int DrawViewDimension::getRefType() const
{
    if (isExtentDim()) {
        return RefType::extent;
    }

    ReferenceVector refs = getEffectiveReferences();
    std::vector<std::string> subNames;

    //std::vector<std::string> subNames = getEffectiveSubNames();   //???
    for (auto& ref : refs) {
        if (ref.getSubName().empty()) {
            //skip this one
            continue;
        }
        subNames.push_back(ref.getSubName());
    }

    if (subNames.empty()) {
        //something went wrong, there were no subNames.
        Base::Console().Message("DVD::getRefType - %s - there are no subNames.\n",
                                getNameInDocument());
        return 0;
    }

    return getRefTypeSubElements(subNames);
}

//TODO: Gui/DimensionValidators.cpp has almost the same code
//decide what the reference configuration is by examining the names of the sub elements
int DrawViewDimension::getRefTypeSubElements(const std::vector<std::string>& subElements)
{
    int refType = invalidRef;
    int refEdges = 0, refVertices = 0, refFaces = 0;

    for (const auto& se : subElements) {
        if (DrawUtil::getGeomTypeFromName(se) == "Vertex") {
            refVertices++;
        }
        if (DrawUtil::getGeomTypeFromName(se) == "Edge") {
            refEdges++;
        }
        if (DrawUtil::getGeomTypeFromName(se) == "Face") {
            refFaces++;
        }
    }
    if (refFaces > 0) {
        return (refFaces == 1 && refEdges == 0 && refVertices == 0) ? oneFace : invalidRef;
    }

    if (refEdges == 0 && refVertices == 2) {
        refType = twoVertex;
    }
    if (refEdges == 0 && refVertices == 3) {
        refType = threeVertex;
    }
    if (refEdges == 1 && refVertices == 0) {
        refType = oneEdge;
    }
    if (refEdges == 1 && refVertices == 1) {
        refType = vertexEdge;
    }
    if (refEdges == 2 && refVertices == 0) {
        refType = twoEdge;
    }

    return refType;
}

//! validate 2D references - only checks if the target exists
bool DrawViewDimension::checkReferences2D() const
{
    //    Base::Console().Message("DVD::checkReferences2d() - %s\n", getNameInDocument());
    const std::vector<App::DocumentObject*>& objects = References2D.getValues();
    if (objects.empty()) {
        return false;
    }

    const std::vector<std::string>& subElements = References2D.getSubValues();
    if (subElements.empty()) {
        //must have at least 1 null string entry to balance DVP
        return false;
    }

    if (subElements.front().empty() && !References3D.getValues().empty()) {
        //this is (probably) a dim with 3d refs
        return true;
    }

    for (auto& s : subElements) {
        if (s.empty()) {
            return false;
        }

        int idx = DrawUtil::getIndexFromName(s);
        if (DrawUtil::getGeomTypeFromName(s) == "Edge") {
            TechDraw::BaseGeomPtr geom = getViewPart()->getGeomByIndex(idx);
            if (!geom) {
                return false;
            }
        }
        else if (DrawUtil::getGeomTypeFromName(s) == "Vertex") {
            TechDraw::VertexPtr v = getViewPart()->getProjVertexByIndex(idx);
            if (!v) {
                return false;
            }
        }
        else if (DrawUtil::getGeomTypeFromName(s) == "Face") {
            if (idx < 0 || std::size_t(idx) >= getViewPart()->getFaceGeometry().size()) {
                return false;
            }
        }
    }

    return true;
}

void DrawViewDimension::updateSavedGeometry()
{
//    Base::Console().Message("DVD::updateSavedGeometry() - %s - savedGeometry: %d\n",
//        getNameInDocument(), SavedGeometry.getValues().size());
    ReferenceVector references = getEffectiveReferences();
    if (references.empty()) {
        // no references to save
        return;
    }
    std::vector<TopoShape> newGeometry;
    const std::vector<TopoShape> oldGeometry = SavedGeometry.getValues();
    const std::vector<std::string> oldCentres = savedCentres();
    std::vector<std::string> centres;
    //need to clean up old geometry objects here?

    size_t iOldGeom(0);
    for (auto& entry : references) {
        if (entry.getSubName().empty()) {
            // view only reference has no geometry.
            continue;
        }
        if (entry.isValid()) {
            newGeometry.push_back(entry.asCanonicalTopoShape());
            // taken now: under the view's centre of now
            centres.push_back(centreEntryFor(newGeometry.back()));
        } else {
        // use old geometry entry? null shape? have to put something in the vector
        // so SavedGeometry and references stay in sync.
            if (iOldGeom < oldGeometry.size()) {
                newGeometry.push_back(oldGeometry.at(iOldGeom));
                // kept: with the centre it was taken under, if known
                centres.push_back(iOldGeom < oldCentres.size() ? oldCentres.at(iOldGeom)
                                                               : std::string());
            } else {
                newGeometry.push_back(Part::TopoShape());
                centres.emplace_back();
            }
        }
        iOldGeom++;
    }
    if (!newGeometry.empty()) {
        SavedGeometry.setValues(newGeometry);
        setSavedCentres(centres);
    }
}

//! record the name each 2D reference's projected element carries.  One entry
//! per entry of References2D, empty where the element has no name -- a
//! reference into something that is not a projected view, or a projection with
//! no element map behind it.
void DrawViewDimension::updateSavedNames()
{
    std::vector<std::string> names;
    for (auto& entry : getReferences2d()) {
        auto dvp = dynamic_cast<TechDraw::DrawViewPart*>(entry.getObject());
        if (!dvp || entry.getSubName().empty()) {
            names.emplace_back();
            continue;
        }
        names.push_back(dvp->getGeometryName(entry.getSubName()));
    }

    // while the view has not projected there is nothing to record, and
    // recording nothing would throw away what the document brought with it
    bool anyNamed = std::any_of(names.begin(), names.end(),
                                [](const std::string& name) { return !name.empty(); });
    if (!anyNamed && !SavedNames.getValues().empty()) {
        return;
    }

    if (names != SavedNames.getValues()) {
        SavedNames.setValues(names);
    }
}

//! Each 2D reference whose stored name belongs to a different element now.
//! Nothing here remembers whether it has run: while the view has not
//! projected there is no name to find and the answer is simply none, and the
//! next execute asks again (sec 3.7).
std::vector<DrawViewDimension::NameMatch> DrawViewDimension::findByName() const
{
    std::vector<NameMatch> found;
    const std::vector<std::string> savedNames = SavedNames.getValues();
    if (savedNames.empty()) {
        return found;
    }

    ReferenceVector references = getReferences2d();
    if (references.size() != savedNames.size()) {
        // out of step with the references, so we can not tell which name
        // belongs to which.  updateSavedNames puts them back in step.
        return found;
    }

    for (size_t iRef = 0; iRef < references.size(); iRef++) {
        if (savedNames.at(iRef).empty()) {
            continue;
        }
        auto dvp = dynamic_cast<TechDraw::DrawViewPart*>(references.at(iRef).getObject());
        if (!dvp) {
            continue;
        }
        std::string subName = dvp->getGeometryReference(savedNames.at(iRef));
        if (subName.empty() || subName == references.at(iRef).getSubName()) {
            // nothing carries that name -- leave it to the geometry rungs --
            // or the reference already points where it should
            continue;
        }
        found.push_back({int(iRef), references.at(iRef).getSubName(), subName,
                         hasSavedGeometry(int(iRef), dvp, subName)});
    }
    return found;
}

//! The saved geometry is of the effective references, one entry each; it
//! speaks for the 2D references only while there are no 3D ones.
bool DrawViewDimension::hasSavedGeometry(int iRef, DrawViewPart* dvp,
                                         const std::string& subName) const
{
    if (!References3D.getValues().empty() || !dvp) {
        return false;
    }
    const std::vector<TopoShape> saved = savedGeometryHere();
    if (saved.size() != getReferences2d().size() || iRef < 0 || iRef >= int(saved.size())
        || saved.at(iRef).isNull()) {
        return false;
    }
    ReferenceEntry now(dvp, subName);
    if (!now.isValid()) {
        return false;
    }
    return m_matcher->compareGeometry(saved.at(iRef), now.asCanonicalTopoShape());
}

//! In a recompute a reference is repointed by its name only where the
//! element that carries the name now is also what was saved of it: a name
//! can land on another element altogether -- the line a distance was on
//! named a B-spline after the projection was made again, and the dimension
//! failed ("Edge21 is a BSpline, not a straight line"). The reporter: "the
//! auto reference fix should only be done if geometry search found the match
//! instead of pure naming match". A pure name match is the user's to take,
//! on their edit of the dimension (repointByName()).
bool DrawViewDimension::fixByName()
{
    std::vector<std::pair<int, std::string>> fixes;
    for (auto& match : findByName()) {
        if (match.sameGeometry) {
            fixes.emplace_back(match.index, match.now);
        }
    }

    repointReferences(fixes, false);
    if (!fixes.empty()) {
        Base::Console().Log("%s - %d 2d reference(s) found again by name and geometry\n",
                            getNameInDocument(), int(fixes.size()));
    }

    return !fixes.empty();
}

std::vector<DrawViewDimension::NameMatch> DrawViewDimension::repointByName()
{
    std::vector<NameMatch> moved = findByName();
    std::vector<std::pair<int, std::string>> fixes;
    for (auto& match : moved) {
        fixes.emplace_back(match.index, match.now);
    }
    repointReferences(fixes, false);
    return moved;
}

//! A reference the ladder left where it was, on an element that does not
//! have its saved geometry, while its saved name is another element's now:
//! which of the two it means is not for a recompute to guess. Said, and the
//! dimension left in error until the user's edit takes the name's element or
//! reattaches the reference (TaskDimension).
void DrawViewDimension::noteReferences(DrawViewPart* view, bool faces) const
{
    if (!view || !References3D.getValues().empty()) {
        return;
    }
    ReferenceVector references = getReferences2d();
    const std::vector<TopoShape> saved = savedGeometryHere();
    if (saved.size() != references.size()) {
        return;
    }
    for (size_t i = 0; i < references.size(); i++) {
        if (references.at(i).getObject() != view || saved.at(i).isNull()) {
            continue;
        }
        const std::string subName = references.at(i).getSubName();
        std::string kind;
        try {
            kind = DrawUtil::getGeomTypeFromName(subName);
        }
        catch (const Base::Exception&) {
            continue;
        }
        if ((kind == "Face") != faces) {
            continue;
        }
        // savedGeometryHere(): in the frame of now, centred on the view's
        // centre of now
        view->noteReference(subName,
                            view->geometryKey(saved.at(i).getShape(), view->getOriginalCentroid()));
    }
}

namespace
{
//! what a dimension says of references neither their names nor their
//! geometry find any more (register 449: "the error should say so"), in the
//! words the user approved on 2026-12-13. The dimension's kind, its view and
//! its elements are said before it (described()): with every reference
//! missing the elements are not said again; with some, the missing ones are
//! named.
std::string missingText(const QStringList& subs, int references, bool section)
{
    const QString remedy = section
        ? QCoreApplication::translate("TechDraw", ", or put the section plane back")
        : QString();
    if (subs.size() >= references) {
        return (subs.size() == 1
                    ? QCoreApplication::translate(
                          "TechDraw", "the element it was made on is missing (neither its name "
                                      "nor its shape is found). Edit the dimension to check a "
                                      "guessed element or pick the right one%1.")
                    : QCoreApplication::translate(
                          "TechDraw", "the elements they were made on are missing (neither "
                                      "their names nor their shapes are found). Edit the "
                                      "dimension to check the guessed elements or pick the right "
                                      "ones%1."))
            .arg(remedy)
            .toStdString();
    }
    return (subs.size() == 1
                ? QCoreApplication::translate(
                      "TechDraw", "the element %1 was made on is missing (neither its name nor "
                                  "its shape is found). Edit the dimension to check a guessed "
                                  "element or pick the right one%2.")
                : QCoreApplication::translate(
                      "TechDraw", "the elements %1 were made on are missing (neither their "
                                  "names nor their shapes are found). Edit the dimension to "
                                  "check the guessed elements or pick the right ones%2."))
        .arg(subs.join(QStringLiteral(", ")), remedy)
        .toStdString();
}
}  // namespace

std::string DrawViewDimension::whyNotVouched()
{
    if (!References3D.getValues().empty()) {
        return {};
    }
    ReferenceVector references = getReferences2d();
    const std::vector<TopoShape> saved = savedGeometryHere();
    if (saved.size() != references.size()) {
        return {};
    }
    const std::vector<std::string> names = SavedNames.getValues();
    const std::vector<std::string> marked = MissingReferences.getValues();
    QStringList missing;
    std::vector<std::string> kept;
    bool section = false;
    bool vouched = false;
    for (size_t i = 0; i < references.size(); i++) {
        auto dvp = dynamic_cast<TechDraw::DrawViewPart*>(references.at(i).getObject());
        const std::string subName = references.at(i).getSubName();
        if (!dvp || saved.at(i).isNull() || hasSavedGeometry(int(i), dvp, subName)) {
            // its geometry is where it is: nothing to vouch for, nothing kept
            continue;
        }
        const std::string name = names.size() == references.size() ? names.at(i) : std::string();
        // marked before: missing since, whatever this drawing says -- the
        // view's next drawing is measured against the one it was marked on,
        // and a file saved and opened has nothing to measure against at all
        const bool wasMissing = std::find(marked.begin(), marked.end(), subName) != marked.end();
        if (!wasMissing && dvp->nameVouches(name, subName)
            && !dvp->vouchesByNumberAlone(name, subName)) {
            // found: its saved name follows its element, or the view kept its
            // numbers -- the element the model changed (rule D)
            vouched = true;
            continue;
        }
        // neither its name nor its geometry finds it: missing. Nothing is
        // guessed in a recompute -- not the element at its number, which is
        // what kept 288's "0.00" on a horizontal edge valid -- it is left
        // where it was, in error, not measured, and what is saved of it kept
        // as it was made, for the user's edit to guess from and check
        // (register 449; docs/TechDrawErrors.md 4)
        missing << QString::fromStdString(subName);
        kept.push_back(subName);
        section = section || dvp->isDerivedFrom(DrawViewSection::getClassTypeId());
    }
    // the mark is what is missing now: one that found its geometry again
    // (the plane put back) is not marked any more
    if (kept != marked) {
        MissingReferences.setValues(kept);
    }
    if (!missing.isEmpty()) {
        int named = 0;
        for (const auto& ref : references) {
            named += ref.getSubName().empty() ? 0 : 1;
        }
        return missingText(missing, named, section);
    }
    if (vouched) {
        // the model changed the element it is on: what it is now is what it
        // is found by from here on -- the next making may renumber the view
        updateSavedGeometry();
    }
    return {};
}

//! In the words the user approved on 2026-12-13, after the dimension's kind,
//! its elements and its view (described()): "its name now points to Edge21,
//! and neither Edge16 nor Edge21 has the shape it was made on. Edit the
//! dimension to check Edge21 or pick the right one" -- no "Not repointed",
//! the same kind of line as the "Not measured" the user dropped. With more
//! than one reference, each one moved is named: "the name of Edge16 now
//! points to ...".
std::string DrawViewDimension::whyNameMoved() const
{
    ReferenceVector references = getReferences2d();
    int named = 0;
    for (const auto& ref : references) {
        named += ref.getSubName().empty() ? 0 : 1;
    }
    QStringList moved;
    QStringList now;
    bool section = false;
    for (auto& match : findByName()) {
        auto dvp = dynamic_cast<TechDraw::DrawViewPart*>(references.at(match.index).getObject());
        if (match.sameGeometry || hasSavedGeometry(match.index, dvp, match.was)) {
            continue;
        }
        const QString was = QString::fromStdString(match.was);
        const QString is = QString::fromStdString(match.now);
        moved << (named == 1
                      ? QCoreApplication::translate(
                            "TechDraw", "its name now points to %2, and neither %1 nor %2 has "
                                        "the shape it was made on")
                      : QCoreApplication::translate(
                            "TechDraw", "the name of %1 now points to %2, and neither %1 nor %2 "
                                        "has the shape it was made on"))
                     .arg(was, is);
        now << is;
        section = section || (dvp && dvp->isDerivedFrom(DrawViewSection::getClassTypeId()));
    }
    if (moved.isEmpty()) {
        return {};
    }
    const QString remedy = section
        ? QCoreApplication::translate("TechDraw", ", or put the section plane back")
        : QString();
    return (moved.join(QStringLiteral("; "))
            + (now.size() == 1
                   ? QCoreApplication::translate(
                         "TechDraw", ". Edit the dimension to check %1 or pick the right one%2.")
                   : QCoreApplication::translate(
                         "TechDraw", ". Edit the dimension to check %1 or pick the right ones%2."))
                  .arg(now.join(QStringLiteral(", ")), remedy))
        .toStdString();
}

// routines related to detecting that references no longer point to the same geometry as
// when they were created.
// returns true if the saved geometry is the same as the current reference geometry
// returns false if the saved geometry is different from the the current reference geometry
//! saved reference geometry used to be stored in the view's rotated frame.
//! it is stored unrotated now, so that rotating a view does not make every
//! reference look changed.  a document written by the older code has to be
//! brought forward, and there is no version stamp to test -- so test the
//! frame itself.  an entry that does not match in the canonical frame but
//! does match once the rotation is put back was written by the old code and
//! is rewritten in place.  one that matches canonically is already current,
//! and one that matches neither is a real change for execute() to handle.
bool DrawViewDimension::migrateSavedGeometryFrame()
{
    auto dvp = getViewPart();
    if (!dvp) {
        return false;
    }
    if (dvp->Rotation.getValue() == 0.0) {
        // the two frames coincide, so there is nothing to bring forward
        return true;
    }
    if (dvp->getVertexGeometry().empty() && dvp->getEdgeGeometry().empty()) {
        // the view has not projected yet, so there is nothing to compare against
        return false;
    }

    std::vector<TopoShape> saved = SavedGeometry.getValues();
    if (saved.empty()) {
        // nothing stored, and whatever is stored later is written in the
        // canonical frame by updateSavedGeometry
        return true;
    }

    ReferenceVector references = getEffectiveReferences();
    if (references.size() != saved.size()) {
        // out of step with the references, so we can not tell which entry is
        // which.  leave it for the normal comparison path.
        return true;
    }

    bool migrated {false};
    bool anyChecked {false};
    for (size_t iGeom = 0; iGeom < saved.size(); iGeom++) {
        if (!references.at(iGeom).isValid()) {
            continue;
        }

        anyChecked = true;
        Part::TopoShape canonical = references.at(iGeom).asCanonicalTopoShape();
        if (m_matcher->compareGeometry(saved.at(iGeom), canonical)) {
            // already stored unrotated
            continue;
        }
        if (!m_matcher->compareGeometry(saved.at(iGeom), references.at(iGeom).asTopoShape())) {
            // matches neither frame, so this is a genuine change
            continue;
        }

        saved.at(iGeom) = canonical;
        migrated = true;
    }

    if (migrated) {
        SavedGeometry.setValues(saved);
        Base::Console().Log(
            "%s - saved reference geometry brought into the unrotated frame\n",
            getNameInDocument());
    }

    return anyChecked;
}

bool DrawViewDimension::compareSavedGeometry()
{
//    Base::Console().Message("DVD::compareSavedGeometry() - isRestoring: %d\n", isRestoring());
    // each entry in the frame of now, where its centre is known
    const std::vector<TopoShape> savedGeometry = savedGeometryHere();
    if (savedGeometry.empty()) {
        // no saved geometry, so we have nothing to compare, so we don't know if there has been a change
        // this should return false, since something != nothing
//        Base::Console().("%s has no saved reference geometry!\n", getNameInDocument());
        return false;
    }

    ReferenceVector references = getEffectiveReferences();
    std::vector<Part::TopoShape> referenceGeometry;
    for (auto& entry : references) {
        referenceGeometry.push_back(entry.asCanonicalTopoShape());
    }
    if (savedGeometry.size() != referenceGeometry.size()) {
//        Base::Console().Message("DVD::compareSavedGeometry - geometry sizes have changed\n");
        return false;
    }
    int geometryCount = savedGeometry.size();
    int iGeom = 0;
    for ( ; iGeom < geometryCount; iGeom++) {
        if (savedGeometry.at(iGeom).getTypeId() != referenceGeometry.at(iGeom).getTypeId()) {
//            Base::Console().Message("DVD::compareSavedGeometry - saved geometry (%d) has different type\n", iGeom);
            return false;
        }
    }
    //saved and reference geometry have same count and types
    for (iGeom = 0; iGeom < geometryCount; iGeom++) {
        Part::TopoShape temp = savedGeometry.at(iGeom);
        if (!m_matcher->compareGeometry(temp, referenceGeometry.at(iGeom)) ) {
//            Base::Console().Message("DVD::compareSavedGeometry - saved geometry (%d) does not match current geometry\n", iGeom);
            return false;
        }
    }

    // matched: an entry that had no centre is in the frame of now, and is
    // given its centre
    tagMatchedCentres();
    //free the reference geometry?
    return true;
}

// deal with the situation where references do not point to the same geometry as
// when they were created.
bool DrawViewDimension::fixExactMatch()
{
//    Base::Console().Message("DVD::fixExactMatch() - reference geometry has changed\n");
    if (!Preferences::autoCorrectDimRefs()) {
        return false;
    }
    ReferenceVector references = getEffectiveReferences();
    if (references.empty()) {
        // could not get refs, something is wrong!
        return false;
    }

    if (SavedGeometry.getValues().empty()) {
        // there is no saved geometry, so we can't repair anything.
        return false;
    }
    std::vector< std::pair<int, std::string> > refsToFix2d;
    std::vector< std::pair<int, std::string> > refsToFix3d;
    bool success(true);
    size_t referenceCount = references.size();
    size_t iRef = 0;
    for ( ; iRef < referenceCount; iRef++)  {
        std::string newReference("");
        TopoDS_Shape geomShape = references.at(iRef).getGeometry();
        if (geomShape.IsNull()) {
//            Base::Console().Message("DVD::fixExactMatch - no geometry found for reference: %d\n", iRef);
            return false;
        }
        if (references.at(iRef).is3d()) {
            if (geomShape.ShapeType() == TopAbs_VERTEX) {
                newReference = recoverChangedVertex3d(iRef);
            } else {
                newReference = recoverChangedEdge3d(iRef);
            }
            if (!newReference.empty()) {
                std::pair<int, std::string> toFix(iRef, newReference);
                refsToFix3d.push_back(toFix);
            } else {
                Base::Console().Message("%s - no exact match for changed 3d reference: %d\n", getNameInDocument(), iRef);
                success = false;
            }
        } else {
            if (geomShape.ShapeType() == TopAbs_VERTEX) {
                newReference = recoverChangedVertex2d(iRef);
            } else {
                newReference = recoverChangedEdge2d(iRef);
            }
            if (!newReference.empty()) {
                std::pair<int, std::string> toFix(iRef, newReference);
                refsToFix2d.push_back(toFix);
            } else {
                Base::Console().Message("%s - no exact match for changed 2d reference: %d\n", getNameInDocument(), iRef);
                success = false;
            }
        }
    }

    repointReferences(refsToFix2d, false);
    repointReferences(refsToFix3d, true);

    return success;
}

//! A saved entry is null where its reference was set before its view had drawn
//! the element -- a dimension made in the same recompute as its view, as a
//! script makes them. Nothing filled it later: every recompute compared the
//! null entry with the element, said "no exact match", and accepted the
//! reference as it stood, so it was never found again by its geometry. What
//! the reference names once the view has drawn is what it was made against:
//! there was nothing else (docs/WorkerProcess.md sec 54). The entries stand
//! for the references with a subname, as updateSavedGeometry() makes them.
bool DrawViewDimension::fillNullSavedGeometry()
{
    std::vector<TopoShape> saved = SavedGeometry.getValues();
    if (saved.empty()) {
        return false;
    }
    std::vector<std::size_t> filledAt;
    bool filled = false;
    std::size_t index = 0;
    for (auto& entry : getEffectiveReferences()) {
        if (entry.getSubName().empty()) {
            continue;
        }
        if (index >= saved.size()) {
            break;
        }
        if (saved[index].isNull() && entry.isValid()) {
            TopoShape now = entry.asCanonicalTopoShape();
            if (!now.isNull()) {
                saved[index] = now;
                filledAt.push_back(index);
                filled = true;
            }
        }
        ++index;
    }
    if (filled) {
        std::vector<std::string> centres = savedCentres();
        SavedGeometry.setValues(saved);
        centres.resize(saved.size());
        for (std::size_t at : filledAt) {
            centres.at(at) = centreEntryFor(saved.at(at));
        }
        setSavedCentres(centres);
    }
    return filled;
}

namespace
{
//! what a saved shape is, short: its kind and its box -- enough to tell an
//! entry rewritten without its centre from the one the centre was taken for
std::string shapeFingerprint(const Part::TopoShape& shape)
{
    if (shape.isNull()) {
        return {};
    }
    const Base::BoundBox3d box = shape.getBoundBox();
    std::ostringstream out;
    out.precision(9);
    out << int(shape.getShape().ShapeType()) << ' ' << box.MinX << ' ' << box.MinY << ' '
        << box.MinZ << ' ' << box.MaxX << ' ' << box.MaxY << ' ' << box.MaxZ;
    return out.str();
}

//! a centre entry's centre, if its fingerprint is `shape`'s
bool centreOf(const std::string& entry, const Part::TopoShape& shape, Base::Vector3d& centre)
{
    const auto bar = entry.find(" | ");
    if (bar == std::string::npos || entry.substr(bar + 3) != shapeFingerprint(shape)) {
        return false;
    }
    std::istringstream in(entry.substr(0, bar));
    double x {}, y {}, z {};
    if (!(in >> x >> y >> z)) {
        return false;
    }
    centre = Base::Vector3d(x, y, z);
    return true;
}
}  // namespace

std::string DrawViewDimension::centreEntryFor(const Part::TopoShape& shape) const
{
    auto dvp = getViewPart();
    if (!dvp || !References3D.getValues().empty() || shape.isNull()) {
        return {};
    }
    const Base::Vector3d c = dvp->getOriginalCentroid();
    std::ostringstream out;
    out.precision(10);
    out << c.x << ' ' << c.y << ' ' << c.z << " | " << shapeFingerprint(shape);
    return out.str();
}

std::vector<std::string> DrawViewDimension::savedCentres() const
{
    std::vector<std::string> centres = SavedGeometryCentres.getValues();
    centres.resize(SavedGeometry.getValues().size());
    return centres;
}

bool DrawViewDimension::hasUncentredEntry() const
{
    if (!References3D.getValues().empty()) {
        return false;
    }
    const std::vector<Part::TopoShape> saved = SavedGeometry.getValues();
    const std::vector<std::string> centres = savedCentres();
    for (size_t i = 0; i < saved.size(); i++) {
        Base::Vector3d known;
        if (!saved.at(i).isNull() && !centreOf(centres.at(i), saved.at(i), known)) {
            return true;
        }
    }
    return false;
}

bool DrawViewDimension::needsDrawingOfFile() const
{
    if (!References3D.getValues().empty()) {
        return false;
    }
    const std::vector<std::string> names = SavedNames.getValues();
    if (std::any_of(names.begin(), names.end(),
                    [](const std::string& name) { return !name.empty(); })) {
        return false;
    }
    const std::vector<Part::TopoShape> saved = SavedGeometry.getValues();
    const std::vector<std::string> centres = savedCentres();
    bool any = false;
    for (size_t i = 0; i < saved.size(); i++) {
        Base::Vector3d known;
        if (saved.at(i).isNull()) {
            continue;
        }
        if (centreOf(centres.at(i), saved.at(i), known)) {
            return false;
        }
        any = true;
    }
    return any;
}

void DrawViewDimension::setSavedCentres(const std::vector<std::string>& entries)
{
    if (entries != SavedGeometryCentres.getValues()) {
        // Output and NoModify (the constructor): bookkeeping, not a change
        SavedGeometryCentres.setValues(entries);
    }
}

std::vector<Part::TopoShape> DrawViewDimension::savedGeometryHere() const
{
    std::vector<Part::TopoShape> saved = SavedGeometry.getValues();
    auto dvp = getViewPart();
    if (!dvp || !References3D.getValues().empty()) {
        return saved;
    }
    const std::vector<std::string> centres = savedCentres();
    for (size_t i = 0; i < saved.size(); i++) {
        Base::Vector3d writtenUnder;
        if (saved.at(i).isNull() || !centreOf(centres.at(i), saved.at(i), writtenUnder)) {
            // no centre known: as it stands, in the frame of now
            continue;
        }
        const Base::Vector3d shift = dvp->centringShift(writtenUnder);
        if (shift.Length() < Precision::Confusion()) {
            continue;
        }
        Base::Matrix4D move;
        move.move(shift);
        Part::TopoShape moved = saved.at(i);
        moved.move(move);
        saved.at(i) = moved;
    }
    return saved;
}

void DrawViewDimension::tagMatchedCentres()
{
    const std::vector<Part::TopoShape> saved = SavedGeometry.getValues();
    std::vector<std::string> centres = savedCentres();
    for (size_t i = 0; i < saved.size(); i++) {
        Base::Vector3d known;
        if (!centreOf(centres.at(i), saved.at(i), known)) {
            centres.at(i) = centreEntryFor(saved.at(i));
        }
    }
    setSavedCentres(centres);
}

// deal with situation where the current geometry does not match the saved geometry,
// but we did not find an exact match in the geometry pile
void DrawViewDimension::handleNoExactMatch()
{
//    Base::Console().Message("DVD::handleNoExactMatch()\n");
//    Base::Console().Message("%s - trying to match changed geometry - stage 2\n", getNameInDocument());
    // this is where we insert the clever logic to determine that the changed geometry
    // actually still represents the "front top left" edge.
    // after figuring out the new reference, save the geometry
    // updateSavedGeometry();
    m_referencesCorrect = true;
}

//find an edge in the view that matches the reference entry's type and characteristics
std::string DrawViewDimension::recoverChangedEdge2d(int iReference)
{
//    Base::Console().Message("DVD::recoverChangedEdge2d(ref: %d)\n", iReference);
    double scale = getViewPart()->getScale();
    std::vector<Part::TopoShape> savedAll = savedGeometryHere();
    if (iReference < 0 || iReference >= int(savedAll.size())) {
        return {};
    }
    Part::TopoShape savedGeometryItem = savedAll.at(iReference);
    std::vector<TechDraw::BaseGeomPtr> gEdges = getViewPart()->getEdgeGeometry();
    int iEdge = 0;
    for (auto& edge : gEdges) {
        Part::TopoShape temp =
            ReferenceEntry::unrotateForView(edge->asTopoShape(scale), *getViewPart());
        if (savedGeometryItem.getTypeId() != temp.getTypeId()) {
            // if the typeIds don't match, we can not compare the geometry
//            Base::Console().Message("DVD::recoverChangedEdge2d - types do not match\n");
            iEdge++;
            continue;
        }
        bool isSame = m_matcher->compareGeometry(savedGeometryItem, temp);
//        Base::Console().Message("DVD::recoverChangedEdge2d - iEdge: %d isSame: %d\n", iEdge, isSame);
        if (isSame) {
            return std::string("Edge") + std::to_string(iEdge);
        }
        iEdge++;
    }
    return std::string("");
}

std::string DrawViewDimension::recoverChangedVertex2d(int iReference)
{
//    Base::Console().Message("DVD::recoverChangedVertex2d(%d)\n", iReference);
    double scale = getViewPart()->getScale();
    std::vector<Part::TopoShape> savedAll = savedGeometryHere();
    if (savedAll.empty() ||
        iReference >= int(savedAll.size())) {
            return std::string();
        }
    Part::TopoShape savedGeometryItem = savedAll.at(iReference);
    std::vector<TechDraw::VertexPtr> gVertexAll = getViewPart()->getVertexGeometry();
    int iVertex = 0;
    for (auto& vert : gVertexAll) {
        Part::TopoShape temp =
            ReferenceEntry::unrotateForView(vert->asTopoShape(scale), *getViewPart());
        bool isSame = m_matcher->compareGeometry(savedGeometryItem, temp);
        if (isSame) {
            return std::string("Vertex") + std::to_string(iVertex);
        }
        iVertex++;
    }
    return std::string("");
}

std::string DrawViewDimension::recoverChangedEdge3d(int iReference)
{
//    Base::Console().Message("DVD::recoverChangedEdge3d(%d)\n", iReference);
    std::vector<Part::TopoShape> savedAll = SavedGeometry.getValues();
    ReferenceVector references = getEffectiveReferences();
    if (iReference < 0 || iReference >= int(savedAll.size())
        || iReference >= int(references.size())) {
        return {};
    }
    Part::TopoShape savedGeometryItem = savedAll.at(iReference);
    App::DocumentObject* searchObject = references.at(iReference).getObject();
    Part::TopoShape shape = Part::Feature::getTopoShape(searchObject);
    App::GeoFeature* geoFeat = dynamic_cast<App::GeoFeature*>(searchObject);
    //does a feature in a body get the body's globalPlacement??
    if (geoFeat) {
        shape.setPlacement(geoFeat->globalPlacement());
    }
    //TODO: these TopoShapes will have to be released when we are finished with them
    std::vector<TopoShape> edgesAll = getEdges(shape);
    int iEdge = 1;      //note that edge numbering starts at 1!
    for (auto& edge : edgesAll) {
        bool isSame = m_matcher->compareGeometry(savedGeometryItem, edge);
        if (isSame) {
            return std::string("Edge") + std::to_string(iEdge);
        }
        iEdge++;
    }
    return std::string("");
}

// based on Part::TopoShapePyImp::getShapes. Produces a vector of unique edges within the shape
std::vector<TopoShape> DrawViewDimension::getEdges(const TopoShape& inShape)
{
    std::vector<TopoShape> ret;
    TopTools_IndexedMapOfShape M;
    TopExp_Explorer Ex(inShape.getShape(), TopAbs_EDGE);
    while (Ex.More()) {
        M.Add(Ex.Current());
        Ex.Next();
    }

    for (Standard_Integer k = 1; k <= M.Extent(); k++) {
        const TopoDS_Shape& shape = M(k);
        ret.push_back(TopoShape(shape));
    }

    return ret;
}

// as recoverChangedVertex2d, but 3d references do not need to be unscaled
std::string DrawViewDimension::recoverChangedVertex3d(int iReference)
{
//    Base::Console().Message("DVD::recoverChangedVertex3d(%d)\n", iReference);
    std::vector<Part::TopoShape> savedAll = SavedGeometry.getValues();
    ReferenceVector references = getEffectiveReferences();
    if (iReference < 0 || iReference >= int(savedAll.size())
        || iReference >= int(references.size())) {
        return {};
    }
    Part::TopoShape savedGeometryItem = savedAll.at(iReference);
    App::DocumentObject* searchObject = references.at(iReference).getObject();
    Part::TopoShape shape = Part::Feature::getTopoShape(searchObject);
    App::GeoFeature* geoFeat = dynamic_cast<App::GeoFeature*>(searchObject);
    if (geoFeat) {
        shape.setPlacement(geoFeat->globalPlacement());
    }

    //TODO: these TopoShapes will have to be released when we are finished with them
    std::vector<TopoShape> vertsAll = getVertexes(shape);
    int iVert = 1;      //note that vertex numbering starts at 1!
    for (auto& vert : vertsAll) {
        bool isSame = m_matcher->compareGeometry(savedGeometryItem, vert);
        if (isSame) {
            return std::string("Vertex") + std::to_string(iVert);
        }
        iVert++;
    }
    return std::string("");
}

// based on Part::TopoShapePyImp::getShapes
std::vector<TopoShape> DrawViewDimension::getVertexes(const TopoShape& inShape)
{
    std::vector<TopoShape> ret;
    TopTools_IndexedMapOfShape M;
    TopExp_Explorer Ex(inShape.getShape(), TopAbs_VERTEX);
    while (Ex.More()) {
        M.Add(Ex.Current());
        Ex.Next();
    }

    for (Standard_Integer k = 1; k <= M.Extent(); k++) {
        const TopoDS_Shape& shape = M(k);
        ret.push_back(TopoShape(shape));
    }

    return ret;
}

pointPair DrawViewDimension::closestPoints(TopoDS_Shape s1, TopoDS_Shape s2) const
{
    pointPair result;
    BRepExtrema_DistShapeShape extss(s1, s2);
    if (!extss.IsDone()) {
        THROWM(Base::RuntimeError, "DVD::closestPoints - BRepExtrema_DistShapeShape failed")
    }
    int count = extss.NbSolution();
    if (count != 0) {
        gp_Pnt p = extss.PointOnShape1(1);
        result.first(Base::Vector3d(p.X(), p.Y(), p.Z()));
        p = extss.PointOnShape2(1);
        result.second(Base::Vector3d(p.X(), p.Y(), p.Z()));
    }//TODO: else { explode }

    return result;
}

//set the reference property from a reference vector
void DrawViewDimension::setReferences2d(ReferenceVector refs)
{
//    Base::Console().Message("DVD::setReferences2d(%d)\n", refs.size());
    std::vector<App::DocumentObject*> objects;
    std::vector<std::string> subNames;
    if (objects.size() != subNames.size()) {
        THROWM(Base::IndexError, "DVD::setReferences2d - objects and subNames do not match.")
    }

    for (size_t iRef = 0; iRef < refs.size(); iRef++) {
        objects.push_back(refs.at(iRef).getObject());
        subNames.push_back(refs.at(iRef).getSubName());
    }

    References2D.setValues(objects, subNames);
}

//set the reference property from a reference vector
void DrawViewDimension::setReferences3d(ReferenceVector refs)
{
    if (refs.empty() && !References3D.getValues().empty()) {
        //clear the property of any old links
        References3D.setValue(nullptr, nullptr);
        return;
    }
    std::vector<App::DocumentObject*> objects;
    std::vector<std::string> subNames;
    if (objects.size() != subNames.size()) {
        THROWM(Base::IndexError, "DVD::setReferences3d - objects and subNames do not match.")
    }

    for (size_t iRef = 0; iRef < refs.size(); iRef++) {
        objects.push_back(refs.at(iRef).getObject());
        subNames.push_back(refs.at(iRef).getSubName());
    }

    References3D.setValues(objects, subNames);
}

//!add Dimension 3D references to measurement
void DrawViewDimension::setAll3DMeasurement()
{
    //    Base::Console().Message("DVD::setAll3dMeasurement()\n");
    measurement->clear();
    const std::vector<App::DocumentObject*>& Objs = References3D.getValues();
    const std::vector<std::string>& Subs = References3D.getSubValues();
    int end = Objs.size();
    int i = 0;
    for (; i < end; i++) {
        static_cast<void>(measurement->addReference3D(Objs.at(i), Subs.at(i)));
    }
}

//delete all previous measurements
void DrawViewDimension::clear3DMeasurements()
{
    //set sublinklist to empty?
    measurement->clear();
}

void DrawViewDimension::dumpRefs2D(const char* text) const
{
    Base::Console().Message("DUMP - %s\n", text);
    const std::vector<App::DocumentObject*>& objects = References2D.getValues();
    const std::vector<std::string>& subElements = References2D.getSubValues();
    std::vector<App::DocumentObject*>::const_iterator objIt = objects.begin();
    std::vector<std::string>::const_iterator subIt = subElements.begin();
    int i = 0;
    for (; objIt != objects.end(); objIt++, subIt++, i++) {
        Base::Console().Message("DUMP - ref: %d object: %s subElement: %s\n", i,
                                (*objIt)->getNameInDocument(), (*subIt).c_str());
    }
}

double DrawViewDimension::dist2Segs(Base::Vector3d s1, Base::Vector3d e1, Base::Vector3d s2,
                                    Base::Vector3d e2) const
{
    gp_Pnt start(s1.x, s1.y, 0.0);
    gp_Pnt end(e1.x, e1.y, 0.0);
    TopoDS_Vertex v1 = BRepBuilderAPI_MakeVertex(start);
    TopoDS_Vertex v2 = BRepBuilderAPI_MakeVertex(end);
    BRepBuilderAPI_MakeEdge makeEdge1(v1, v2);
    TopoDS_Edge edge1 = makeEdge1.Edge();

    start = gp_Pnt(s2.x, s2.y, 0.0);
    end = gp_Pnt(e2.x, e2.y, 0.0);
    v1 = BRepBuilderAPI_MakeVertex(start);
    v2 = BRepBuilderAPI_MakeVertex(end);
    BRepBuilderAPI_MakeEdge makeEdge2(v1, v2);
    TopoDS_Edge edge2 = makeEdge2.Edge();

    BRepExtrema_DistShapeShape extss(edge1, edge2);
    if (!extss.IsDone()) {
        THROWM(Base::RuntimeError, "DVD::dist2Segs - BRepExtrema_DistShapeShape failed")
    }
    int count = extss.NbSolution();
    double minDist = 0.0;
    if (count != 0) {
        minDist = extss.Value();
    }//TODO: else { explode }

    return minDist;
}

bool DrawViewDimension::leaderIntersectsArc(Base::Vector3d s, Base::Vector3d pointOnCircle)
{
    bool result = false;
    const std::vector<std::string>& subElements = References2D.getSubValues();
    int idx = DrawUtil::getIndexFromName(subElements[0]);
    TechDraw::BaseGeomPtr base = getViewPart()->getGeomByIndex(idx);
    if (base && base->getGeomType() == TechDraw::GeomType::ARCOFCIRCLE) {
        TechDraw::AOCPtr aoc = std::static_pointer_cast<TechDraw::AOC>(base);
        if (aoc->intersectsArc(s, pointOnCircle)) {
            result = true;
        }
    }
    else if (base && base->getGeomType() == TechDraw::GeomType::BSPLINE) {
        TechDraw::BSplinePtr spline = std::static_pointer_cast<TechDraw::BSpline>(base);
        if (spline->isCircle()) {
            if (spline->intersectsArc(s, pointOnCircle)) {
                result = true;
            }
        }
    }

    return result;
}

void DrawViewDimension::saveArrowPositions(const Base::Vector2d positions[])
{
    if (!positions) {
        m_arrowPositions.first(Base::Vector3d(0.0, 0.0, 0.0));
        m_arrowPositions.second(Base::Vector3d(0.0, 0.0, 0.0));
    }
    else {
        double scale = getViewPart()->getScale();
        m_arrowPositions.first(Base::Vector3d(positions[0].x, positions[0].y, 0.0) / scale);
        m_arrowPositions.second(Base::Vector3d(positions[1].x, positions[1].y, 0.0) / scale);
    }
}

//return position within parent view of dimension arrow heads/dimline endpoints
//note positions are in apparent coord (inverted y).
pointPair DrawViewDimension::getArrowPositions() { return m_arrowPositions; }

bool DrawViewDimension::has2DReferences() const
{
    //    Base::Console().Message("DVD::has2DReferences() - %s\n",getNameInDocument());
    const std::vector<App::DocumentObject*>& objects = References2D.getValues();
    const std::vector<std::string>& subNames = References2D.getSubValues();
    if (objects.empty()) {
        //we don't even have a DVP
        return false;
    }

    if (subNames.front().empty()) {
        //this is ok, as we must have a null string entry to balance DVP in first object position
        return true;
    }

    //we have a reference to a DVP and at least 1 subName entry, so we have 2d references
    return true;
}

//there is no special structure to 3d references, so anything > 0 is good
bool DrawViewDimension::has3DReferences() const { return (References3D.getSize() > 0); }

//has arbitrary or nonzero tolerance
bool DrawViewDimension::hasOverUnderTolerance() const
{
    if (ArbitraryTolerances.getValue() || !DrawUtil::fpCompare(OverTolerance.getValue(), 0.0)
        || !DrawUtil::fpCompare(UnderTolerance.getValue(), 0.0)) {
        return true;
    }
    return false;
}

bool DrawViewDimension::showUnits() const
{
    return Preferences::getPreferenceGroup("Dimensions")->GetBool("ShowUnits", TechDraw::TechDrawParams::defaultShowUnits());
}

bool DrawViewDimension::useDecimals() const { return Preferences::useGlobalDecimals(); }

std::string DrawViewDimension::getPrefixForDimType() const
{
    if (Type.isValue("Radius")) {
        return "R";
    }
    else if (Type.isValue("Diameter")) {
        return std::string(Preferences::getPreferenceGroup("Dimensions")->GetASCII("DiameterSymbol", TechDraw::TechDrawParams::defaultDiameterSymbol().c_str()));// Diameter symbol
    }
    else if (measuresAlongArc()) {
        // the arc's length: the arc symbol, U+25E0 (502)
        return "\xE2\x97\xA0 ";
    }

    return "";
}

std::string DrawViewDimension::getDefaultFormatSpec(bool isToleranceFormat) const
{
    return m_formatter->getDefaultFormatSpec(isToleranceFormat);
}

bool DrawViewDimension::isExtentDim() const
{
    std::string name(getNameInDocument());
    if (name.substr(0, 9) == "DimExtent") {
        return true;
    }
    return false;
}


PyObject* DrawViewDimension::getPyObject()
{
    if (PythonObject.is(Py::_None())) {
        // ref counter is set to 1
        PythonObject = Py::Object(new DrawViewDimensionPy(this), true);
    }
    return Py::new_reference_to(PythonObject);
}
